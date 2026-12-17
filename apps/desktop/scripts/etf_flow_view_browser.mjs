/** 固定版本、分组、折算原件和显式修订的正式页面回归；零出站。 */
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const {chromium}=await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE,'index.mjs')).href);
const root=process.env.WOLF_ETF_TEST_ROOT,expected=JSON.parse(await readFile(path.join(root,'page-expectations.json'),'utf8'));
const browser=await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE?{executablePath:process.env.WOLF_BROWSER_EXECUTABLE}:{}),headless:true,proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1'}});
const context=await browser.newContext({viewport:{width:1440,height:1050}}),page=await context.newPage();
const result={checks:[],views:[],errors:[],external:[],passed:false};
page.on('pageerror',error=>result.errors.push(String(error)));
page.on('request',r=>{if(!/^http:\/\/127\.0\.0\.1:\d+\//.test(r.url()))result.external.push(r.url());});
const app=page.locator('.etf-app'),section=n=>app.locator(`[data-module="fund-flows.${n}"]`);
const responses=new Map(),identity=v=>JSON.stringify([v.snapshot_id,v.mode,v.period,v.end,v.group_id,v.input_version,v.summary.evaluation?.result_id??null]);
let view,received;
page.on('response',async r=>{if(/\/api\/etf-flow\/snapshots\/[a-f0-9]+\?/.test(r.url())&&r.status()===200){const value=await r.json();responses.set(identity(value),{value,url:r.url(),headers:r.request().headers()});}});
async function read(action){
 await action();await page.waitForFunction(()=>{const a=document.querySelector('.etf-app'),raw=a?.getAttribute('data-view-identity');if(!raw)return false;
 const [,mode,period,end,group]=JSON.parse(raw);return mode==='current'&&a.querySelector('[aria-label="观察日期"]').value===end
 &&a.querySelector('[aria-label="观察分组"]').value===(group??'')&&a.querySelector('[aria-label="图表范围"] button[aria-pressed="true"]').textContent===period+'日';});
 const key=await app.getAttribute('data-view-identity');for(let i=0;i<100&&!responses.has(key);i++)await page.waitForTimeout(10);
 received=responses.get(key);assert.ok(received);view=received.value;
 assert.equal(await app.getByRole('alert').count(),0);
 assert.match(await section('01').innerText(),/按当前观察池回算历史（事后结果）/);
 assert.ok((await section('09').locator('header').innerText()).includes('持有人报告'));
 assert.equal(await app.getByLabel('观察日期',{exact:true}).getAttribute('max'),expected.end);
 assert.ok((await app.locator('.etf-heading').innerText()).includes('观察日 '+view.end.replaceAll('-','.')));
 result.views.push({snapshot:view.snapshot_id,end:view.end,group:view.group_id,input:view.input_version,amount:view.summary.evaluation.amount,complete:view.data_status.complete_amount_through});
}
async function adjustment(factor,tail,proof){
 await page.getByRole('switch',{name:'数据说明',exact:true}).check();const line=app.locator('.etf-extra-notes');await line.getByText(new RegExp(`倍率 ${factor} · 尾差 ${tail.replace('.','\\.')} 份`)).waitFor();
 await line.getByRole('button',{name:new RegExp('查看调整证据 '+proof.slice(0,8))}).click();
 await page.getByRole('dialog').getByText(/测试折算公告倍率和尾差段/).waitFor();await page.keyboard.press('Escape');assert.equal(await line.locator('button:focus').count(),1);
}
try{
 await page.goto(process.env.WOLF_UI_ORIGIN);await page.locator('#detail-section[aria-busy=false][data-state=connected]').waitFor({timeout:30000});
 await read(()=>page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'大资金动向',exact:true}).click());
 assert.equal(view.data_status.complete_amount_through,expected.previous);assert.equal(view.summary.evaluation.amount,'80');
 const group=view.groups.find(g=>g.member_ids.includes(expected.members[0].id));
 await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(group.id));await read(()=>app.getByLabel('观察日期',{exact:true}).fill(expected.previous));
 assert.equal(view.summary.evaluation.amount,'40.0');assert.equal(view.summary.evaluation.valid_count,2);await adjustment('2','0.5',expected.old_proof);
 for(const n of [1,2]){await section('13').locator('.etf-event button').nth(n-1).click();assert.ok((await page.getByRole('dialog').innerText()).includes(`同一公告第${n}段`));await page.keyboard.press('Escape');}
 const marker=section('10').getByRole('button',{name:new RegExp(expected.previous+' · 折算')});await marker.click();
 assert.ok((await section('10').getByRole('region',{name:'图上标记依据',exact:true}).innerText()).includes('尾差 0.5'));
 await section('10').getByRole('button',{name:/查看折算标记证据/}).click();await page.getByRole('dialog').getByText(/服务已核对保存原件的摘要及归属/).waitFor();await page.keyboard.press('Escape');
 result.checks.push('group-date-fixed-inputs-old-adjustment-source','event-distinct-locators-chart-marker-evidence');
 const old=structuredClone(view),oldRequest=received;
 console.log('before-update',JSON.stringify({dialogs:await page.locator('dialog[open]').count(),checks:result.checks}));
 await page.screenshot({path:path.join(root,'before-update.png'),fullPage:true});
 const center=page.locator('#operation-center');
 // 首次打开更新窗口时让模块断线。用户仍可关闭，重新打开不能自动提交。
 const openUpdate=app.getByRole('button',{name:'更新数据',exact:true});
 const dialog=page.getByRole('dialog',{name:'更新数据',exact:true});
 const moduleUrl=url=>/\/OperationCenter(?:-[\w-]+\.js|\.tsx)$/.test(url.pathname);
 let posts=0;
 const countPost=request=>{if(request.method()==='POST') posts++;};
 page.on('request',countPost);
 await page.route(moduleUrl,route=>route.abort('connectionreset'));
 await openUpdate.click();
 await dialog.getByRole('button',{name:'重新加载'}).waitFor({timeout:8000});
 await dialog.getByRole('button',{name:'关闭',exact:true}).click();
 await dialog.waitFor({state:'detached'});
 await page.unroute(moduleUrl);
 await openUpdate.click();
 const confirm=center.getByRole('button',{name:'明确发起新检查',exact:true});
 await confirm.waitFor();
 assert.equal(posts,0);
 page.off('request',countPost);
 result.checks.push('update-dialog-load-recovery-without-submit');
 await Promise.all([
  page.waitForResponse(async r=>/\/api\/etf-flow\/snapshots\/[a-f0-9]+\?/.test(r.url())&&r.status()===200&&(await r.json()).snapshot_id!==old.snapshot_id),
  (async()=>{await confirm.click();console.log('update-submitted');await center.getByText('该请求已精确确认完成；其他未知记录仍保留',{exact:true}).waitFor({timeout:30000});})()
 ]);
 await read(()=>page.keyboard.press('Escape'));
 assert.notEqual(view.snapshot_id,old.snapshot_id);assert.notEqual(view.input_version,old.input_version);assert.equal(view.group_id,group.id);assert.equal(view.summary.evaluation.amount,'50.00');
 await adjustment('3','0.75',expected.new_proof);
 const oldResponse=await context.request.get(oldRequest.url,{headers:oldRequest.headers});assert.equal(oldResponse.status(),200);const retained=await oldResponse.json();
 assert.equal(retained.summary.evaluation.amount,old.summary.evaluation.amount);assert.equal(retained.input_version,old.input_version);assert.deepEqual(retained.members[0].series,old.members[0].series);
 result.checks.push('explicit-update-new-current-version-keeps-group-date','old-published-version-and-adjustment-unchanged');
 await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(''));await read(()=>app.getByLabel('观察日期',{exact:true}).fill(expected.end));
 assert.equal(view.data_status.complete_amount_through,expected.end);assert.equal(view.summary.evaluation.amount,'100.00');
 assert.deepEqual(await section('08').locator('.etf-sync-row b').allInnerTexts(),['3 / 4','0 / 4']);
 assert.ok((await section('14').innerText()).includes(expected.end.replaceAll('-','.')));
 await read(()=>app.getByLabel('观察日期',{exact:true}).fill(expected.first_input));
 assert.equal(view.summary.evaluation.valid_count,0);assert.equal(view.summary.evaluation.amount,null);assert.equal(view.data_status.complete_amount_through,null);
 assert.deepEqual(await section('08').locator('.etf-sync-row b').allInnerTexts(),['— / —','— / —']);
 result.checks.push('late-nav-completeness-c2-zero-denominator-rule','earliest-input-no-previous-share-no-fabricated-zero');
 await read(()=>app.getByLabel('观察日期',{exact:true}).fill(expected.previous));
 await read(()=>app.getByRole('button',{name:'120日',exact:true}).click());
 const reconnected=page.waitForResponse(r=>/\/api\/etf-flow\/snapshots\/[a-f0-9]+\?/.test(r.url())&&r.status()===200);
 await read(async()=>{await page.evaluate(()=>window.dispatchEvent(new Event('online')));await reconnected;});
 assert.equal(view.end,expected.previous);assert.equal(view.data_status.complete_amount_through,expected.previous);
 result.checks.push('data-cutoff-stable-through-history-group-range-update-reconnect');await page.screenshot({path:path.join(root,'etf-view-light.png'),fullPage:true});
 await page.setViewportSize({width:980,height:900});await page.getByRole('button',{name:'深色备选主题',exact:true}).click();await page.screenshot({path:path.join(root,'etf-view-dark-980.png'),fullPage:true});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const requests=(await readFile(path.join(root,'http.jsonl'),'utf8')).trim().split('\n').map(JSON.parse);assert.equal(requests.filter(r=>r.method==='POST').length,1);
 assert.deepEqual(result.errors,[]);assert.deepEqual(result.external,[]);result.passed=true;
}finally{
 if(!result.passed){result.text=await page.locator('body').innerText().catch(()=>'?');await page.screenshot({path:path.join(root,'etf-view-failed.png'),fullPage:true}).catch(()=>{});}
 await context.close();await browser.close();await writeFile(path.join(root,'etf-view-browser.json'),JSON.stringify(result,null,2));
}
