/** P2在真实浏览器直连真实ASGI服务；只有独占临时根中的合成金融资料。 */
import assert from 'node:assert/strict';
import { readFile, writeFile, rename } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE, 'index.mjs')).href);
const origin = process.env.WOLF_UI_ORIGIN, api = process.env.WOLF_API_ORIGIN, output = process.env.WOLF_UI_OUTPUT;
const fixture = JSON.parse(await readFile(process.env.WOLF_SERIES_FIXTURE, 'utf8'));
const browser = await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE ? {executablePath:process.env.WOLF_BROWSER_EXECUTABLE} : {}), ...(process.env.WOLF_BROWSER_EXECUTABLE ? {} : {channel:'chromium'}), headless: true,
  proxy: { server: 'http://127.0.0.1:9', bypass: '127.0.0.1' } });
const context = await browser.newContext({ viewport: { width: 1440, height: 1080 } });
const records = { synthetic_only: true, requests: [], external_attempts: [], page_errors: [], cases: [] };
context.on('request', request => {
  const url = request.url(); records.requests.push({ url, method: request.method() });
  if (!url.startsWith(origin + '/') && !url.startsWith(api + '/')) records.external_attempts.push(url);
});
const page = await context.newPage(); page.on('pageerror', error => records.page_errors.push(error.stack || String(error)));
const displayPrice = value => value == null ? '—' : new Intl.NumberFormat('en-US',{useGrouping:true,minimumFractionDigits:2,maximumFractionDigits:2}).format(Number(value));
const readout = async () => (await page.locator('#chart-readout').innerText()).replaceAll('−','-');
const values = page.locator('.metric-table tbody tr:not(:last-child) .metric-value');
const readAgain = () => page.locator('.sidebar a[aria-current]').click();
const empty = async () => {
  assert.deepEqual(await values.allTextContents(),Array(4).fill('—'));
  assert.equal(await page.locator('#detail-chart[data-price], #detail-chart[data-activity], .sparkline').count(),0);
  assert.equal(await page.getByRole("alert").count(),0);
  assert.doesNotMatch(await page.locator('body').innerText(),/暂无数据|读取失败|指数连接未配置|版本核对失败|正在读取/);
};
const apiCalls = () => records.requests.filter(value => value.url.startsWith(api + '/api/index-series/')).length;
async function waitLoaded() { await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))); await page.locator('#detail-section[data-state="connected"][aria-busy="false"]').waitFor(); }
async function screenshot(name) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.evaluate(() => {
    if (!document.getElementById('synthetic-test-badge')) {
      const badge = document.createElement('div'); badge.id = 'synthetic-test-badge';
      badge.textContent = '隔离合成数据 · 仅用于验证';
      Object.assign(badge.style, { position: 'fixed', right: '12px', bottom: '12px', padding: '5px 10px',
        background: '#fff1c2', color: '#604800', fontSize: '11px', zIndex: '50', border: '1px solid #ddc67b' });
      document.body.append(badge);
    }
  });
  await page.screenshot({ path: path.join(output, name), fullPage: true });
}
let movedIndex;
try {
  const scenario = process.env.WOLF_OVERVIEW_CASE;
  if (scenario === 'empty' || scenario === 'missing-config') {
    await page.goto(origin);
    if (scenario === 'empty') {
      await waitLoaded();
      await empty();
      await screenshot('overview-empty.png');
    } else {
      await page.locator('#detail-section[data-state="unavailable"]').waitFor();
      await empty();
      assert.equal(apiCalls(), 0);
      assert.equal(await page.getByRole('button', { name: /沪深300资料|002245资料/ }).count(),0);
    }
    assert.deepEqual(records.external_attempts, []); assert.deepEqual(records.page_errors, []);
    records.cases.push(scenario); records.passed = true;
  } else {
  await page.goto(origin); await waitLoaded();
  await page.locator('#detail-chart[data-price] canvas').waitFor();
  assert.equal(await page.locator('.metric-table tbody tr').count(), 5);
  for (const [id, label] of [['sse:000001:price', '上证指数'], ['szse:399001:price', '深证成指'],
    ['szse:399006:price', '创业板指'], ['sse:000688:price', '科创50']]) {
    const row = page.locator('.metric-table tr').filter({ has: page.getByRole('button', { name: new RegExp(label) }) });
    assert.ok((await row.innerText()).includes(displayPrice(fixture.views[id].snapshot.summary.close)));
  }
  assert.equal(await page.getByRole('button', { name: '更新数据', exact: true }).isDisabled(), false);
  assert.equal(await page.getByRole('button', { name: '周 K', exact: true }).isDisabled(), false);
  assert.equal(await page.getByRole('button', { name: '月 K', exact: true }).isDisabled(), false);
  await screenshot('overview-light.png'); records.cases.push('four-real-index-snapshots-and-explicit-missing-values');

  const beforeSelection = apiCalls();
  await page.getByRole('button', { name: /深证成指/ }).click(); await waitLoaded();
  await page.getByRole('heading', { name: '深证成指', exact: true }).waitFor();
  await waitLoaded();
  await page.locator('#detail-chart[data-price] canvas').waitFor();
  const count = apiCalls();
  assert.ok(count > beforeSelection, '首次选择需要取得所选范围，概况不能冒充图表');
  assert.ok((await readout()).includes(displayPrice(fixture.views['szse:399001:price'].snapshot.bars.at(-1).close)));
  await page.getByRole('group', { name: '观察窗口', exact: true }).getByRole('button', { name: '5 日', exact: true }).click();
  await page.getByRole('group', { name: '图表显示范围', exact: true }).getByRole('button', { name: '3 月', exact: true }).click(); await waitLoaded();
  const chart = page.getByRole('region', { name: '日K图表', exact: true });
  await chart.focus(); await page.keyboard.press('Home');
  const start = await page.getByLabel('显示区间开始日期', { exact: true }).inputValue();
  assert.ok((await readout()).includes(start));
  const startCalculation = fixture.calculations['szse:399001:price'].daily.rows.find(row => row.end === start);
  assert.ok((await readout()).includes(startCalculation.change_pct.value + '%'));
  assert.ok((await page.locator('#overview-ma-readout').innerText()).includes(displayPrice(startCalculation.ma[7].value)));
  await page.keyboard.press('ArrowRight'); assert.ok(!(await readout()).startsWith(start));
  await page.keyboard.press('End');
  const box = await chart.boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.waitForFunction(last => document.querySelector('#chart-readout > span:first-child').textContent !== last, fixture.views['szse:399001:price'].snapshot.bars.at(-1).trade_date);
  await page.mouse.wheel(0, -420);
  await page.waitForFunction(before => document.querySelector('input[aria-label="显示区间开始日期"]')?.value && document.querySelector('input[aria-label="显示区间开始日期"]').value !== before, start);
  await waitLoaded();
  const zoomStart = await page.getByLabel('显示区间开始日期', { exact: true }).inputValue();
  const rangeRequests = () => records.requests.filter(x=>x.url.includes('detail=range')).length;
  const beforeDrag = rangeRequests();
  await page.mouse.move(box.x + box.width * .5, box.y + box.height * .5); await page.mouse.down();
  await page.mouse.move(box.x + box.width * .65, box.y + box.height * .5, { steps: 7 });
  await page.locator('#detail-section[aria-busy="true"]').waitFor();
  // 按住不放，跨过两层防抖窗口。中间范围不能发请求或清空图表。
  await page.waitForTimeout(350);
  assert.equal(rangeRequests(), beforeDrag);
  assert.ok(await page.locator('#detail-chart[data-price] canvas').count() > 0);
  await page.mouse.move(box.x + box.width * .75, box.y + box.height * .5, { steps: 5 }); await page.mouse.up();
  await page.waitForFunction(before => document.querySelector('input[aria-label="显示区间开始日期"]')?.value && document.querySelector('input[aria-label="显示区间开始日期"]').value !== before, zoomStart);
  await waitLoaded();
  assert.equal(rangeRequests(), beforeDrag + 1, '只读取拖动结束后的范围');
  const full = fixture.views['szse:399001:price'].snapshot.bars;
  const first = full[full.length - 12], last = full.at(-1);
  await page.getByLabel('显示区间开始日期', { exact: true }).fill(first.trade_date);
  await page.getByLabel('显示区间结束日期', { exact: true }).fill(last.trade_date);
  assert.equal(await page.getByLabel('显示区间开始日期', { exact: true }).inputValue(), first.trade_date, '日期草稿不得被迟到拖动覆盖');
  await page.getByRole('button', { name: '应用', exact: true }).click(); await waitLoaded();
  await page.waitForFunction(day => document.querySelector('#chart-readout > span:first-child').textContent >= day, first.trade_date);
  const expectedHigh = full.slice(-12).reduce((a, b) => Number(b.high) > Number(a.high) ? b : a);
  const expectedLow = full.slice(-12).reduce((a, b) => Number(b.low) < Number(a.low) ? b : a);
  const extrema = await page.getByLabel('可见区间高低点').innerText();
  assert.ok(extrema.includes(`${displayPrice(expectedHigh.high)}（${expectedHigh.trade_date}）`));
  assert.ok(extrema.includes(`${displayPrice(expectedLow.low)}（${expectedLow.trade_date}）`));
  await page.getByLabel('显示区间开始日期', { exact: true }).fill('2020-01-01');
  assert.ok(await page.getByRole('button', { name: '应用', exact: true }).isDisabled());
  assert.equal(await page.getByRole('alert').count(),0);
  assert.ok(records.requests.some(x=>x.url.includes('detail=range')), '显示范围由明确范围请求取得'); records.cases.push('switch-window-precision-keyboard-wheel-drag-dates-extrema-explicit-ranges');

  await page.locator('.ma-settings summary').click();
  const panel = page.locator('.ma-settings[open] .ma-settings-panel');
  assert.equal(await panel.locator('input:disabled').count(), 8);
  assert.equal(await panel.locator('input:checked').count(), 5);
  await page.keyboard.press('Escape'); assert.equal(await panel.count(), 0);
  const calculation = fixture.calculations['szse:399001:price'];
  const summaryRow = page.locator('.metric-table tr').filter({ has: page.getByRole('button', { name: /深证成指/ }) });
  for (const [label, key] of [['5 日', 'day_5'], ['20 日', 'day_20'], ['60 日', 'day_60'], ['1 年', 'year_1']]) {
    await page.getByRole('group', { name: '观察窗口', exact: true }).getByRole('button', { name: label, exact: true }).click();
    assert.ok((await summaryRow.locator('td').nth(3).innerText()).replaceAll('−','-').includes(calculation.performance[key].value + '%'));
  }
  await page.getByRole('group', { name: '图表显示范围', exact: true }).getByRole('button', { name: '全部', exact: true }).click(); await waitLoaded();
  for (const [label, frequency, disabled] of [['周', 'weekly', 2], ['月', 'monthly', 4], ['日', 'daily', 0]]) {
    await page.getByRole('button', { name: `${label} K`, exact: true }).click(); await waitLoaded();
    const activeChart = page.getByRole('region', { name: `${label}K图表`, exact: true });
    await activeChart.focus(); await page.keyboard.press('End');
    const last = calculation[frequency].rows.at(-1);
    for (const key of ['open', 'high', 'low', 'close']) assert.ok((await readout()).includes(displayPrice(last[key])));
    assert.ok((await readout()).includes(last.change_pct.value + '%'));
    const maReadout = await page.locator('#overview-ma-readout').innerText();
    assert.ok(maReadout.includes(displayPrice(last.ma[0].value)));
    if (frequency !== 'daily') {
      assert.match(await page.locator('#chart-readout').getAttribute('data-incomplete'), /period_in_progress/);
      assert.match(maReadout, /MA250[周月] —/);
    } else assert.ok(maReadout.includes(displayPrice(last.ma[7].value)));
    await page.locator('.ma-settings summary').click();
    const priceGroup = panel.getByRole('group', { name: '价格均线', exact: true });
    assert.equal(await priceGroup.locator('input:disabled').count(), disabled);
    assert.equal(await priceGroup.getByLabel(`价格 MA250${label}`, { exact: true }).isChecked(), disabled === 0);
    if (disabled) assert.ok(await priceGroup.getByLabel(`价格 MA250${label}`).isDisabled());
    await page.keyboard.press('Escape');
    await activeChart.focus(); await page.keyboard.press('Home');
    assert.match(await page.locator('#overview-ma-readout').innerText(), /MA5[日周月] —/);
    if (frequency === 'monthly') assert.match(await page.locator('#chart-readout').getAttribute('data-incomplete'), /window_start_truncated/);
    await page.keyboard.press('End');
    await screenshot(`overview-${frequency}.png`);
  }
  await page.locator('.ma-settings summary').click();
  await panel.getByRole('group', { name: '价格均线', exact: true }).getByLabel('价格 MA10日', { exact: true }).uncheck(); await waitLoaded();
  assert.doesNotMatch(await page.locator('#overview-ma-readout .ma-readout-row').nth(1).innerText(), /MA10日 /);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /上证指数/ }).click(); await waitLoaded();
  assert.doesNotMatch(await page.locator('#overview-ma-readout .ma-readout-row').nth(1).innerText(), /MA10日 /);
  await page.getByRole('button', { name: /深证成指/ }).click(); await waitLoaded();
  assert.doesNotMatch(await page.locator('#overview-ma-readout .ma-readout-row').nth(1).innerText(), /MA10日 /);
  assert.ok(records.requests.filter(x=>new URL(x.url).pathname.endsWith('/view')).every(x=>new URL(x.url).searchParams.has('snapshot_id')), '内容请求固定版本');
  records.cases.push('all-performance-windows-server-values-daily-weekly-monthly-ma-availability-incomplete-and-preference');
  await page.getByLabel('指数K线副图', { exact: true }).selectOption('volume'); await waitLoaded();
  assert.match(await page.locator('.amount-toolbar').innerText(), /VOL.*万股/);
  await page.locator('.ma-settings summary').click();
  await page.getByRole('heading', { name: '行情总览', exact: true }).click(); assert.equal(await panel.count(), 0);
  await page.getByRole('button', { name: '深色备选主题', exact: true }).click();
  await screenshot('overview-dark.png');
  await page.getByRole('switch', { name: '显示数据说明', exact: true }).check();
  assert.ok((await page.locator('#detail-section .data-notes').innerText()).includes(fixture.views['szse:399001:price'].snapshot.snapshot_id));
  await page.getByRole('button', { name: /全市场总成交额/ }).click(); await waitLoaded();
  await page.getByRole('heading', { name: '全市场总成交额', exact: true, level:2 }).waitFor();
  assert.equal(await page.locator('#detail-chart[data-activity]').count(),0);
  assert.equal(await page.locator('#detail-chart[data-price] canvas').count(), 0);
  await page.getByRole('switch', { name: '显示数据说明', exact: true }).uncheck();
  records.cases.push('folded-eight-ma-vol-unavailable-market-theme-and-provenance');

  await page.getByRole('button', { name: /上证指数/ }).click(); await waitLoaded();
  await page.setViewportSize({ width: 420, height: 900 });
  // ECharts通过ResizeObserver调整画布；等待实际布局完成，仍要求无横向溢出。
  await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth, null, { timeout: 5000 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.waitForFunction(()=>document.querySelector('.sidebar').getBoundingClientRect().right<=0 || getComputedStyle(document.querySelector('.sidebar')).display==='none');
  await page.getByRole('button', { name: '展开或收起导航', exact: true }).click();
  await page.keyboard.press('Escape');
  await page.waitForFunction(()=>document.querySelector('.sidebar').getBoundingClientRect().right<=0 || getComputedStyle(document.querySelector('.sidebar')).display==='none');
  assert.equal(await page.getByRole('button', { name: '展开或收起导航', exact: true }).evaluate(node => document.activeElement === node), true);
  await page.getByRole('button', { name: '展开或收起导航', exact: true }).click();
  await page.getByRole('button', { name: '关闭导航', exact: true }).click();
  await screenshot('overview-420.png');
  await page.setViewportSize({ width: 1440, height: 1080 });
  const priorValues = await values.allTextContents();
  assert.equal(priorValues.length, 4);
  await context.setOffline(true); await readAgain();
  await page.locator('#detail-section[data-state="unavailable"]').waitFor();
  await empty();
  assert.equal(await page.locator('#detail-chart[data-price] canvas').count(),0);
  await screenshot('overview-offline.png');
  await context.setOffline(false); await readAgain(); await waitLoaded();
  assert.deepEqual(await values.allTextContents(), priorValues);
  await page.locator('#detail-chart[data-price] canvas').waitFor();
  records.cases.push('narrow-layout-and-version-failure-clears-and-recovers');

  // 合并视图失败时必须保留同一旧价格/计算，不允许新价格配旧计算或部分成功。
  await page.route('**/api/index-series/*/view?*', route => route.abort('failed'));
  await readAgain(); await waitLoaded();
  assert.deepEqual(await values.allTextContents(), priorValues);
  assert.equal(await page.locator('#detail-chart[data-price] canvas').count(),0);
  assert.equal(await page.locator('.metric-table tr[data-stale]').count(),4);
  assert.doesNotMatch(await page.locator('.metric-table').innerText(),/上次数据|读取失败/);
  await page.unroute('**/api/index-series/*/view?*');
  await readAgain(); await waitLoaded();
  assert.equal(await page.locator('.metric-table tr[data-stale]').count(),0);
  assert.equal(await page.getByRole('button', { name: '周 K', exact: true }).isDisabled(), false);
  records.cases.push('combined-view-failure-keeps-coherent-old-price-and-calculations-and-recovers');

  // 运行中移开已绑定的合成目录应安全报错，不能把资料损坏伪装为空库。
  const original = path.join(process.env.WOLF_SYNTHETIC_DATA, 'facts.sqlite');
  const held = path.join(output, 'held-synthetic-sqlite');
  await rename(original, held); movedIndex = { original, held };
  await page.reload(); await page.locator('#detail-section[data-state="unavailable"], #detail-section[data-state="offline"]').waitFor();
  await empty();
  assert.equal(await page.locator('#detail-chart[data-price] canvas').count(),0);
  await screenshot('overview-invalid.png');
  await rename(held, original); movedIndex = undefined;
  await readAgain(); await waitLoaded();
  await page.locator('#detail-chart[data-price] canvas').waitFor();
  assert.equal(await page.locator('button:not([disabled])').filter({hasText:/沪深300资料|002245资料/}).count(),0);
  assert.equal(await page.getByRole('navigation', {name:'市场研究',exact:true})
    .getByRole('link', {name:'标的查询',exact:true}).isEnabled(), true);
  await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'大资金动向',exact:true}).click();
  await page.locator('#etf-trend').waitFor();
  assert.equal(await page.getByRole("alert").count(),0);
  assert.equal(await page.getByRole('button',{name:'更新数据',exact:true}).count(),0);
  await page.getByRole('link',{name:'行情总览',exact:true}).click();await waitLoaded();
  await page.reload(); await waitLoaded();
  records.cases.push('actual-api-invalid-recovery-and-retired-entries-absent','unconfigured-etf-is-disabled-and-overview-still-works');
  assert.deepEqual(records.external_attempts, []); assert.deepEqual(records.page_errors, []);
  assert.ok(records.requests.every(value => value.method === 'GET'));

  // 单独替换合成配置和总览更新回执。隔离服务的金融写入与出站继续关闭。
  const grant = { version:'overview-periodic-v1',timezone:'Asia/Shanghai',check_time:'07:00',
    daily_requests:80,daily_bytes:33554432,monthly_requests:500,monthly_bytes:536870912,
    charging:'response-limit-no-refund',ledger_version:'overview-periodic-ledger-v1',scope_id:'1'.repeat(64),
    manual:{since:'2026-12-13',first_day:'2026-11-06'} };
  for (const url of [origin+'/__wolf/index-config',api+'/api/index-series/session']) {
    await page.route(url, async route => {
      const response = await route.fetch(), body = await response.json();
      body.policy.periodic = grant;
      await route.fulfill({response,json:body});
    });
  }
  let posts = 0, reads = 0, requestId, finish = false;
  await page.route('**/api/overview-update/run*', async route => {
    const request = route.request(), h = request.headers();
    const headers = {'Access-Control-Allow-Origin':origin, 'Access-Control-Expose-Headers':'X-Wolf-Instance, X-Wolf-Config',
      'X-Wolf-Instance':h['x-wolf-expected-instance'],'X-Wolf-Config':h['x-wolf-expected-config']};
    const post = request.method() === 'POST';
    if (post) { posts++; requestId = h['x-wolf-request-id']; assert.equal(request.postData(),'{}'); }
    else { reads++; assert.equal(new URL(request.url()).searchParams.get('request_id'),requestId); }
    await route.fulfill({status:post ? 202 : 200, headers, json:{
      config_id:headers['X-Wolf-Config'], instance_id:headers['X-Wolf-Instance'], request_id:requestId,
      stage:finish ? '总览核对完成' : '正在核对四指数行情', state:finish ? 'completed' : 'running', results:[] }});
  });
  await page.reload(); await waitLoaded();
  await page.getByRole('button',{name:'更新数据',exact:true}).click();
  await page.getByRole('button',{name:'开始更新',exact:true}).waitFor();
  assert.equal(posts,0);
  assert.doesNotMatch(await page.getByRole('dialog').innerText(), /累计上限|单日最多|每分钟|半小时/);
  await page.getByRole('button',{name:'开始更新',exact:true}).click();
  await page.getByText('正在核对四指数行情',{exact:true}).waitFor();
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable:true, value:true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  const hiddenReads = reads;
  await page.waitForTimeout(3300);
  assert.equal(reads, hiddenReads);
  const resumed=page.waitForResponse(r=>r.url().includes('/api/overview-update/run?') && r.status()===200, {timeout:2500});
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await resumed;
  assert.equal(reads, hiddenReads + 1);
  finish = true;
  const completed=page.waitForResponse(r=>r.url().includes('/api/overview-update/run?') && r.status()===200);
  await page.reload();
  assert.equal((await (await completed).json()).state,'completed');
  assert.equal(await page.getByRole('dialog').count(),0);
  await waitLoaded();
  assert.equal(posts,1); assert.ok(reads >= 2);
  assert.deepEqual(records.page_errors,[]); assert.deepEqual(records.external_attempts,[]);
  records.cases.push('manual-overview-explicit-post-and-reload-get-only');
  records.passed = true;
  }
} catch (error) {
  records.failure = String(error); await page.screenshot({ path: path.join(output, 'failure.png'), fullPage: true }).catch(() => {}); throw error;
} finally {
  if (movedIndex) await rename(movedIndex.held, movedIndex.original);
  await context.setOffline(false); await browser.close();
  records.browser_closed = !browser.isConnected();
  const suffix = process.env.WOLF_OVERVIEW_CASE ? '-' + process.env.WOLF_OVERVIEW_CASE : '';
  await writeFile(path.join(output, 'browser-result' + suffix + '.json'), JSON.stringify(records, null, 2) + '\n');
}
