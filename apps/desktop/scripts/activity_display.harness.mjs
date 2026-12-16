/** 合成量额真实HTTP/UI；不放行外网，不给生产页面写入测试数据。 */
import {overviewChecks} from './overview_browser_checks.mjs';
import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const {chromium}=await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE,'index.mjs')).href);
const fixture=JSON.parse(await readFile(process.env.WOLF_ACTIVITY_FIXTURE,'utf8'));
const browser=await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE ? {executablePath:process.env.WOLF_BROWSER_EXECUTABLE} : {}),channel:'chromium',headless:true,proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1'}});
const record={errors:[],external:[],checks:[],passed:false};
const context=await browser.newContext({viewport:{width:1440,height:1080}}),page=await context.newPage();
const requests=[];
page.on('pageerror',e=>record.errors.push(String(e)));
page.on('request',r=>{requests.push(r);if(!/^http:\/\/127\.0\.0\.1:\d+\//.test(r.url()))record.external.push(r.url());});
const {chart,readout,activity,date:cursor,averages,loaded:waitLoaded,waitDetail,refresh,silent} = overviewChecks(page);
const activityRead=()=>readout.innerText();
const waitCursorSync=()=>page.waitForFunction(()=>document.querySelector('#chart-readout .numeric')?.textContent===document.querySelector('#overview-ma-readout b')?.textContent);
async function screenshot(name){
  await page.evaluate(()=>{const b=document.createElement('div');b.textContent='隔离合成数据 · 仅验证展示';Object.assign(b.style,{position:'fixed',bottom:'8px',right:'8px',background:'#fff1c2',color:'#604800',zIndex:9999});document.body.append(b);});
  await page.screenshot({path:path.join(process.env.WOLF_UI_OUTPUT,name),fullPage:true});
}
try{
  const began=Date.now(); await page.goto(process.env.WOLF_UI_ORIGIN);await waitLoaded();record.initial_load_ms=Date.now()-began;
  await page.locator('#detail-chart[data-activity] canvas').waitFor();
  assert.equal(await activity.innerText(),'1.23 亿元');
  assert.equal(await page.getByRole('button',{name:'更新数据',exact:true}).isDisabled(),false);
  assert.equal(await page.locator('.metric-table tbody tr').count(),5);
  await screenshot('p3-light.png');
  const beforeRange=requests.length;
  await page.getByLabel('指数K线副图',{exact:true}).selectOption('volume');await waitDetail();
  assert.match(await activityRead(),/VOL/);assert.equal(await activity.innerText(),'0.00 万股');
  assert.match(await averages.innerText(),/0\.8/);
  await page.locator('.ma-settings summary').click();
  const field=page.locator('fieldset').filter({has:page.locator('legend').filter({hasText:'成交量 VOL'})});
  assert.equal(await field.locator('input').count(),8);await field.getByLabel('成交量 VOL MA5日',{exact:true}).uncheck();
  await page.keyboard.press('Escape');
  await page.getByLabel('指数K线副图',{exact:true}).selectOption('amount');await waitDetail();
  assert.match(await averages.innerText(),/MA5/);
  await page.getByLabel('指数K线副图',{exact:true}).selectOption('volume');await waitDetail();
  assert.doesNotMatch(await averages.innerText(),/MA5日/);
  await page.getByRole('button',{name:'周 K',exact:true}).click();await waitDetail();assert.match(await page.locator('.amount-toolbar').innerText(),/周周期合计/);
  await page.getByRole('button',{name:'月 K',exact:true}).click();await waitDetail();assert.match(await page.locator('.amount-toolbar').innerText(),/月周期合计/);
  await page.locator('.ma-settings summary').click();
  assert.equal(await field.getByLabel('成交量 VOL MA60月',{exact:true}).isDisabled(),true);assert.doesNotMatch(await field.innerText(),/有效样本不足/);await page.keyboard.press('Escape');
  await page.getByRole('button',{name:'日 K',exact:true}).click();await waitDetail();
  await page.getByRole('region',{name:'日K图表',exact:true}).focus();await page.keyboard.press('Home');
  const date=(await cursor.innerText());assert.ok((await activityRead()).startsWith(date));
  await page.getByRole('group',{name:'图表显示范围',exact:true}).getByRole('button',{name:'1 月',exact:true}).click();await waitDetail();
  await waitCursorSync();
  assert.ok((await activityRead()).startsWith(await cursor.innerText()),'缩放排除旧游标后，价格与量额仍须选择同一可见日期');
  await chart.focus();await page.keyboard.press('ArrowRight');
  await waitCursorSync();
  assert.ok((await activityRead()).startsWith(await cursor.innerText()));
  for(const name of ['深证成指','创业板指','科创50']){await page.getByRole('button',{name:new RegExp(name)}).click();await waitDetail();assert.match(await activityRead(),/万股/);}
  await page.getByRole('button',{name:/全市场总成交额/}).click();await waitDetail();
  assert.match(await page.locator('.amount-toolbar').innerText(),/全市场成交额/);
  await page.getByRole('region',{name:'全市场成交额图表',exact:true}).focus();await page.keyboard.press('End');
  assert.equal(await activity.innerText(),'6.00 亿元');
  const marketRow=page.locator('.metric-table tbody tr').last();assert.equal(await marketRow.locator('.metric-value').innerText(),'6.00 亿');
  assert.match(await marketRow.innerText(),/—/);
  for(let i=0;i<3;i++) await page.keyboard.press('ArrowLeft');
  assert.equal(await activity.innerText(),'—');
  await page.getByLabel('显示数据说明').check();
  const info=page.locator('.activity-details');
  assert.match(await info.innerText(),/北交所/);
  await info.locator('summary').click(); await info.getByText(/来源修订一致性未知/).waitFor();
  assert.match(await info.innerText(),/bse/);
  await page.getByLabel('显示数据说明').uncheck();
  await page.getByRole('group',{name:'图表显示范围',exact:true}).getByRole('button',{name:'3 月',exact:true}).click();await waitDetail();
  const rangeReads=requests.slice(beforeRange).filter(r=>r.url().includes('/view?')&&new URL(r.url()).searchParams.get('detail')!=='overview');
  assert.ok(rangeReads.length>0);assert.ok(rangeReads.every(r=>new URL(r.url()).searchParams.has('start')&&new URL(r.url()).searchParams.has('end')));
  await screenshot('p3-market.png');
  await page.getByRole('button',{name:'深色备选主题',exact:true}).click();await screenshot('p3-dark.png');
  await page.setViewportSize({width:820,height:1000});await screenshot('p3-narrow.png');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.setViewportSize({width:1440,height:1080});
  record.checks.push('four-index-and-market-real-http','independent-eight-ma-preferences','daily-weekly-monthly','zero-not-missing','missing-market-no-partial-total','linked-cursor','fixed-version-date-range-requests','metadata-themes-narrow');
  // 模拟收到撤回错误；清除既有值，无旧有效量额兜底。
  await page.route('**/api/market-activity/cn-a-turnover/view?*',async route=>{
    const response=await route.fetch();await route.fulfill({response,status:409,body:JSON.stringify({detail:{code:'source_withdrawn',message:'synthetic withdrawal'}})});
  });
  await refresh();
  assert.equal(await chart.getAttribute('data-activity'),null);
  assert.equal(await marketRow.locator('.metric-value').innerText(),'—');await silent();
  await page.unroute('**/api/market-activity/cn-a-turnover/view?*');
  // 结构正确但量额属于别的价格，不能展示。
  await page.route('**/api/market-activity/sse%3A000001%3Aprice/view?*',async route=>{
    const response=await route.fetch();const data=await response.json();data.price_snapshot_id='0'.repeat(64);await route.fulfill({response,json:data});
  });
  await page.getByRole('button',{name:/上证指数/}).click();await refresh();
  assert.equal(await chart.getAttribute('data-activity'),null);assert.ok(await chart.getAttribute('data-price'));await silent();
  record.checks.push('withdrawn-clears-old-values','cross-price-current-rejected');
  await page.unroute('**/api/market-activity/sse%3A000001%3Aprice/view?*');
  await page.getByRole('button',{name:'周 K',exact:true}).click();await waitDetail();
  await page.route('**/api/index-series/**/view?*',route=>new URL(route.request().url()).searchParams.get('frequency')==='weekly'?route.abort():route.continue());
  await refresh();
  assert.equal(await chart.getAttribute('data-activity'),null);assert.equal(await chart.getAttribute('data-price'),null);
  await silent();
  await page.getByRole('button',{name:'日 K',exact:true}).click();await waitDetail();await page.locator('#detail-chart[data-activity] canvas').waitFor();
  assert.match(await activityRead(),/万股/);
  record.checks.push('missing-weekly-price-does-not-use-daily-price-colors');
  assert.equal(requests.some(r=>r.method()==='POST'),false);
  assert.deepEqual(record.errors,[]);assert.deepEqual(record.external,[]);record.passed=true;
}catch(error){record.failure=String(error);record.body=await page.locator("body").innerText();record.requests=requests.map(r=>({url:r.url(),method:r.method()}));await page.screenshot({path:path.join(process.env.WOLF_UI_OUTPUT,"failure.png"),fullPage:true});throw error;}finally{await browser.close();await writeFile(path.join(process.env.WOLF_UI_OUTPUT,'browser-result.json'),JSON.stringify(record,null,2)+'\n');}
