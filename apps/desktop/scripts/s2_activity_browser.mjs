/** S2隔离托管页面：启动后自动出数，不点击更新、不接真实来源。 */
import {overviewChecks} from './overview_browser_checks.mjs';
import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE, 'index.mjs')).href);
const root = process.env.WOLF_S2_ROOT;
const browser = await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE ? {executablePath:process.env.WOLF_BROWSER_EXECUTABLE} : {}), headless: true, proxy: { server: 'http://127.0.0.1:9', bypass: '127.0.0.1' } });
const context = await browser.newContext({ viewport: { width: 1440, height: 1080 } });
const page = await context.newPage();
const record = { checks: [], errors: [], external: [], requests: [], passed: false };
page.on('pageerror', error => record.errors.push(String(error)));
page.on('request', request => {
  record.requests.push({ method: request.method(), url: request.url() });
  if (!/^http:\/\/127\.0\.0\.1:\d+\//.test(request.url())) record.external.push(request.url());
});
const {row,chart,readout,activity,loaded,waitDetail,refresh,silent} = overviewChecks(page);
let twoMarket;
page.on('response',async response=>{
  if (response.url().endsWith('/api/storage/versions') && response.status()===200) {
    const data=await response.json().catch(()=>null);
    twoMarket=data?.markets.find(r=>r.series_id==='cn-a-turnover-sse-szse')?.activity;
  }
});
async function shot(name) {
  await page.evaluate(() => {
    if (!document.querySelector('#synthetic-label')) {
      const label = document.createElement('div'); label.id = 'synthetic-label'; label.textContent = '隔离合成数据 · 非实际行情';
      Object.assign(label.style, { position: 'fixed', bottom: '8px', right: '8px', zIndex: '9999', background: '#fff1c2', padding: '8px' }); document.body.append(label);
    }
  });
  await page.screenshot({ path: path.join(root, name), fullPage: true });
}
try {
  await page.goto(process.env.WOLF_UI_ORIGIN); await loaded();
  assert.equal(await page.locator('.metric-table tbody tr').count(),5);
  await writeFile(path.join(root,'release'),'release synthetic responses');
  await page.locator('#detail-chart[data-activity] canvas').waitFor({timeout:180000});
  assert.equal(await activity.innerText(),'1.23 亿元');
  await page.getByLabel('显示数据说明').check();
  const source=page.locator('.activity-details');
  assert.match(await source.innerText(),/未经双源核验/);
  assert.match(await source.innerText(),/中证指数/);
  assert.match(await source.innerText(),/2026-10-27/);
  record.checks.push('managed-entry-auto-index-values-no-update-click','single-source-label-source-date');
  await page.getByLabel('指数K线副图').selectOption('volume');await waitDetail();
  assert.equal(await activity.innerText(),'0.00 万股');
  await page.locator('.ma-settings summary').click();
  assert.equal(await page.locator('fieldset').last().locator('input').count(),8);
  await page.keyboard.press('Escape');
  for(const name of ['深证成指','创业板指','科创50']) {
    await row(name).getByRole('button').click();await waitDetail();
    assert.match(await source.innerText(),/未经双源核验/);
    assert.equal(await activity.innerText(),'0.00 万股');
  }
  await page.getByLabel('显示数据说明').uncheck();
  record.checks.push('four-indices-vol-amount-eight-ma-real-http');
  // 仅有两市发布时，三市行必须保持空白。另由服务测试核对两市合计的数值和缺报。
  for(let i=0;i<180&&!twoMarket;i++) await page.waitForTimeout(1000);
  assert.ok(twoMarket?.source_coverage.end > '2026-10-27');
  assert.equal(await row('沪深两市合计').count(),0);
  assert.equal(await row('全市场总成交额').locator('.metric-value').innerText(),'—');
  await row('全市场总成交额').getByRole('button').click();await loaded();await silent();
  assert.equal(await chart.getAttribute('data-activity'),null);
  await shot('s2-market.png');
  record.checks.push('market-anchor-independent-of-old-prices','two-market-does-not-replace-three');
  const count=()=>record.requests.filter(r=>r.url.includes('/view?')).length;
  const previous=count();
  await page.waitForTimeout(6500);
  assert.equal(count(),previous,'同量额版本不重复读范围');
  record.checks.push('stable-version-no-repeat-snapshot');
  await page.setViewportSize({width:820,height:1000});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await shot('s2-narrow.png');await page.setViewportSize({width:1440,height:1080});
  await row('上证指数').getByRole('button').click();
  await page.getByLabel('指数K线副图').selectOption('amount');
  for (const unit of ['周','月','日']) {
    await page.getByRole('button',{name:unit+' K',exact:true}).click();await waitDetail();
    assert.ok((await page.locator('.amount-toolbar').innerText()).includes(unit+'周期合计'));
  }
  await page.locator('#theme-toggle').click();await shot('s2-index-dark.png');
  await page.reload();await waitDetail();
  assert.match(await readout.innerText(),/1\.23/);
  const target=url=>decodeURIComponent(url.pathname)==='/api/market-activity/sse:000001:price/view';
  let aborted=false;
  await page.route(target,async route=>{aborted=true;await route.abort('connectionfailed')},{times:1});
  await refresh();assert.equal(aborted,true);
  assert.ok(await chart.getAttribute('data-price'));
  assert.equal(await chart.getAttribute('data-activity'),null);
  await silent();
  let release, held;
  const waiting=new Promise(resolve=>{held=resolve;});
  const blocked=new Promise(resolve=>{release=resolve;});
  await page.route(target,async route=>{
    const response=await route.fetch();held();await blocked;
    await route.fulfill({response}).catch(()=>{});
  },{times:1});
  await page.locator('.sidebar a[aria-current]').click();
  await Promise.race([waiting,page.waitForTimeout(40000).then(()=>{throw Error('未命中迟到响应')})]);
  await refresh(true);release();await waitDetail();
  assert.match(await readout.innerText(),/1\.23/);
  record.checks.push('price-survives-activity-failure','late-old-client-response-ignored-after-reconnect');
  await refresh(true);await waitDetail();
  record.checks.push('daily-weekly-monthly-dark-narrow-reload-reconnect');
  assert.equal(record.requests.some(r => r.method === 'POST'), false);
  assert.deepEqual(record.errors, []); assert.deepEqual(record.external, []); record.passed = true;
} catch (error) {
  record.failure = String(error); record.body = await page.locator('body').innerText(); await shot('s2-failure.png'); throw error;
} finally {
  await browser.close(); await writeFile(path.join(root, 'browser-result.json'), JSON.stringify(record, null, 2));
}
