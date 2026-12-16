/** 实际页面与HTTP，服务时钟由隔离夹具控制，来源响应只含合成数据。 */
import {overviewChecks} from './overview_browser_checks.mjs';
import assert from 'node:assert/strict';
import {readFile,writeFile,rename} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const {chromium}=await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE,'index.mjs')).href);
const root=process.env.WOLF_PERIODIC_ROOT;
const browser=await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE ? {executablePath:process.env.WOLF_BROWSER_EXECUTABLE} : {}),headless:true,proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1'}});
const context=await browser.newContext({viewport:{width:1440,height:1080}}),page=await context.newPage();
const record={checks:[],errors:[],responses:[],external:[],passed:false};
page.on('response',r=>{if(r.url().includes('/api/'))record.responses.push({url:r.url(),status:r.status()})});
page.on('pageerror',e=>record.errors.push(String(e)));
page.on('request',r=>{if(!/^http:\/\/127\.0\.0\.1:\d+\//.test(r.url()))record.external.push(r.url())});
async function control(value){const old=JSON.parse(await readFile(path.join(root,'control.json'),'utf8'));await writeFile(path.join(root,'control.tmp'),JSON.stringify({...old,...value}));await rename(path.join(root,'control.tmp'),path.join(root,'control.json'))}
async function ledger(){return JSON.parse(await readFile(path.join(root,'confirmed-ledger.json'),'utf8'))}
async function settled(day){const deadline=Date.now()+120000;while(Date.now()<deadline){try{const value=await ledger(),batch=value.batches.at(-1);if(batch?.day===day&&batch.state!=='running')return value}catch{}await new Promise(r=>setTimeout(r,150))}throw Error('batch did not settle '+day)}
const {row,table,chart,loaded,waitDetail,waitDate,refresh,silent}=overviewChecks(page);
async function shot(name){await page.evaluate(()=>{let e=document.getElementById('synthetic-label');if(!e){e=document.createElement('div');e.id='synthetic-label';document.body.append(e)}e.textContent='隔离合成数据 · 非实际行情';Object.assign(e.style,{position:'fixed',bottom:'8px',right:'8px',zIndex:'9999',background:'#fff1c2',padding:'8px'})});await page.screenshot({path:path.join(root,name),fullPage:true})}
try{
 await page.clock.install();
 let failedHandshakes=0;
 await page.route('**/api/market-activity/session',route=>{failedHandshakes++;return route.abort()});
 await page.goto(process.env.WOLF_UI_ORIGIN);await loaded();await silent();
 assert.ok(failedHandshakes>0);
 assert.ok(await chart.getAttribute("data-price"));assert.equal(await chart.getAttribute("data-activity"),null);
 await page.unroute('**/api/market-activity/session');
 await control({release:true});let value=await settled('2026-10-30');
 assert.equal(value.days['2026-10-30'].requests,6);assert.equal(value.days['2026-10-30'].bytes,4325376);
 await page.clock.fastForward(31000);
 await waitDate('上证指数','2026-10-29');await waitDetail();
 record.checks.push('managed-start-full-batch-6-requests-4.125MiB','real-http-page-follows-new-prices-and-activity');
 await page.getByLabel('显示数据说明').check();
 assert.match(await page.locator('.activity-details').innerText(),/指数价格采用官方原值/);
 await page.getByLabel('显示数据说明').uncheck();
 record.checks.push('initial-activity-handshake-failure-recovers-get-only-without-reconnect');
 await page.clock.fastForward(360000);await page.waitForTimeout(100);
 assert.equal((await ledger()).attempts.length,6);record.checks.push('past-five-minutes-no-stop-no-repeat-source');
 await control({clock:'2026-10-31T07:00:00',fail_ids:['sse:000001:price']});value=await settled('2026-10-31');
 assert.equal(value.days['2026-10-31'].requests,6);assert.equal(value.months['2026-10'].requests,12);
 await page.clock.fastForward(31000);
 for (const name of ['深证成指','创业板指','科创50']) await waitDate(name,'2026-10-30');
 await loaded();assert.equal(await row('上证指数').getAttribute('data-as-of'),'2026-10-29');
 assert.equal(await row('全市场总成交额').locator('.metric-value').innerText(),'—','两市数据不能补作三市合计');
 assert.equal(await row('沪深两市合计').count(),0);
 await silent();
 record.checks.push('next-day-recomputed-failed-index-keeps-old-independent-indices-publish');
 const before=await table.innerText();
 const failed=page.waitForRequest(r=>r.url().endsWith('/api/storage/versions'));
 await page.route('**/api/storage/versions',route=>route.abort(),{times:1});
 await page.clock.fastForward(31000);await failed;
 await page.locator('#detail-section[data-state=unavailable]').waitFor();
 assert.equal(await page.locator('.metric-table tr[data-as-of]').count(),0);
 await silent();
 await page.clock.fastForward(31000);await loaded();
 assert.equal(await table.innerText(),before);
 record.checks.push('failed-version-clears-and-recovers-get-only');
 await refresh(true);await silent();
 assert.equal((await ledger()).attempts.length,12);record.checks.push('reconnect-does-not-reissue-sources');
 await shot('periodic-main.png');await page.setViewportSize({width:820,height:1000});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await shot('periodic-narrow.png');
 assert.deepEqual(record.errors,[]);assert.deepEqual(record.external,[]);record.passed=true;
}finally{if(!record.passed){await page.screenshot({path:path.join(root,'failure.png'),fullPage:true});await writeFile(path.join(root,'failure.txt'),await page.locator('body').innerText())}await writeFile(path.join(root,'browser-result.json'),JSON.stringify(record,null,2));await context.close();await browser.close()}
