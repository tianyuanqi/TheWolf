/** 新定稿正式页与真实回环服务；拦截仅延迟/中断请求，不替换金融响应。 */
import assert from 'node:assert/strict';
import {readFile, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {compareEtfDesign} from './etf_flow_design_check.mjs';
import {pathToFileURL} from 'node:url';
const {chromium}=await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE,'index.mjs')).href);
const root=process.env.WOLF_ETF_TEST_ROOT;
const expected=JSON.parse(await readFile(path.join(root,'page-expectations.json'),'utf8'));
const browser=await chromium.launch({...(process.env.WOLF_BROWSER_EXECUTABLE?{executablePath:process.env.WOLF_BROWSER_EXECUTABLE}:{}),headless:true,proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1'}});
const context=await browser.newContext({viewport:{width:1600,height:1050}}),page=await context.newPage();
const result={case:expected.case,checks:[],errors:[],external:[],views:[],reports:[],passed:false};
page.on('pageerror',e=>result.errors.push(String(e)));
page.on('request',r=>{if(!/^http:\/\/127\.0\.0\.1:\d+\//.test(r.url()))result.external.push(r.url());});
const identity=v=>JSON.stringify([v.snapshot_id,v.mode,v.period,v.end,v.group_id,v.input_version,v.summary.evaluation?.result_id??null]);
const responses=new Map();
const loadingRequests=[];
page.on('request',r=>{if(/\/api\/(etf-flow|storage\/versions)/.test(r.url()))loadingRequests.push(r.url());});
page.on('response',async r=>{
 if(r.status()!==200)return;
 if(/\/api\/etf-flow\/snapshots\/[a-f0-9]+\?/.test(r.url())){const v=await r.json();responses.set(identity(v),v);result.views.push({end:v.end,period:v.period,group:v.group_id,input:v.input_version,amount:v.summary.evaluation?.amount,complete:v.data_status.complete_amount_through});}
 if(/\/members\/[^/]+\/reports\//.test(r.url()))result.reports.push(await r.json());
});
const app=page.locator('.etf-app'),section=n=>app.locator(`[data-module="fund-flows.${n}"]`),center=page.locator('#operation-center');
let view;
async function loaded(){
 const rendered=await page.waitForFunction(()=>{const a=document.querySelector('.etf-app'),raw=a?.getAttribute('data-view-identity');if(!raw)return false;
 const [,mode,period,end,group]=JSON.parse(raw);return mode==='current'&&a.querySelector('[aria-label="观察日期"]').value===end
 &&a.querySelector('[aria-label="观察分组"]').value===(group??'')&&a.querySelector('[aria-label="图表范围"] button[aria-pressed="true"]').textContent===period+'日'&&raw;});
 const key=await rendered.jsonValue();await rendered.dispose();
 for(let i=0;i<100&&!responses.has(key);i++)await page.waitForTimeout(10);
 view=responses.get(key);assert.ok(view,'渲染必须匹配已收到的真实服务结果');
 assert.equal(await app.getByRole('alert').count(),0);
 assert.match(await section('01').innerText(),/按当前观察池回算历史（事后结果）/);
 assert.ok((await section('09').locator('header').innerText()).includes('持有人报告'));
 assert.ok((await app.locator('.etf-heading').innerText()).includes('观察日 '+view.end.replaceAll('-','.')));return view;
}
async function read(action){await action();return loaded();}
async function reload(){
 const response=page.waitForResponse(r=>/\/api\/etf-flow\/snapshots\/[a-f0-9]+\?/.test(r.url())&&r.status()===200);
 await page.evaluate(()=>window.dispatchEvent(new Event("online")));
 const received=await (await response).json();
 await page.waitForFunction(key=>document.querySelector('.etf-app')?.getAttribute('data-view-identity')===key,identity(received));
 return loaded();
}
async function ringCentered(){
 const measures=await section('09').locator('.etf-ring-disc').evaluateAll(discs=>discs.map(d=>{
  const svg=d.querySelector('svg').getBoundingClientRect(),label=d.querySelector('.etf-ring-label');
  const range=document.createRange();range.selectNodeContents(label);const text=range.getBoundingClientRect();
  return {dx:Math.abs(text.x+text.width/2-svg.x-svg.width/2),dy:Math.abs(text.y+text.height/2-svg.y-svg.height/2),width:text.width,diameter:svg.width};
 }));assert.ok(measures.length);for(const m of measures){assert.ok(m.dx<1&&m.dy<1,JSON.stringify(m));assert.ok(m.width<m.diameter*.78,JSON.stringify(m));}
}
async function reportLoaded(){await page.locator('dialog .etf-holder-summary').waitFor();}
async function activeReport(){const id=await page.getByLabel('持有人报告期',{exact:true}).inputValue();const response=result.reports.findLast(item=>item.report.id===id&&item.observation_date===view.end);assert.ok(response,'报告必须匹配当前选择及实际HTTP缓存');return response.report;}
async function posts(){return (await readFile(path.join(root,'http.jsonl'),'utf8')).trim().split('\n').map(JSON.parse).filter(r=>r.method==='POST').length;}
try{
 await page.goto(process.env.WOLF_UI_ORIGIN);await page.locator('#detail-section[aria-busy=false][data-state=connected]').waitFor({timeout:30000});
 if(expected.case==='four'){
  const overview=page.locator('.main');assert.equal(await overview.locator('.metric-table tbody tr').count(),5);
  const saved=await overview.locator('.metric-table tbody tr:not(:last-child) .metric-value').allTextContents();
  assert.equal(saved.length,4);assert.ok(saved.every(s=>s!=="—"));
  for(let i=0;i<4;i++){
    await overview.locator('.metric-table tbody tr').nth(i).getByRole('button').click();
    await overview.locator('#detail-section[aria-busy=false] #detail-chart[data-price] canvas').first().waitFor();
    assert.ok((await overview.locator('#chart-readout').innerText()).includes('收'));
  }
  result.checks.push('overview-four-indices-and-three-market-total-preserved');
 }
 let releaseStatus,seeStatus;
 const statusHeld=new Promise(resolve=>releaseStatus=resolve),statusSeen=new Promise(resolve=>seeStatus=resolve);
 const delayStatus=async route=>{seeStatus();await statusHeld;await route.continue().catch(()=>{});};
 if(expected.case==='four')await page.route('**/api/etf-flow/current',delayStatus);
 await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'大资金动向',exact:true}).click();
 if(expected.case==='single'){
  await page.locator('.etf-app[data-state=empty]').waitFor();
  assert.doesNotMatch(await app.innerText(),/尚无已发布|请完成|重新读取|本地已保存数据/);
  await page.getByRole('switch',{name:'数据说明',exact:true}).check();
  assert.equal(await app.locator('canvas').count(),0);assert.equal(await posts(),0);
  await app.getByRole('button',{name:'更新数据',exact:true}).click();await center.getByRole('button',{name:'明确发起新检查',exact:true}).click();
  await center.getByText('该请求已精确确认完成；其他未知记录仍保留',{exact:true}).waitFor({timeout:30000});
  await page.keyboard.press("Escape");
  await page.getByRole('switch',{name:'数据说明',exact:true}).uncheck();
  result.checks.push('empty-no-fallback-explicit-update-through-operation-center');
 }
 await loaded();assert.equal(view.period,60);assert.equal(await section('09').locator('tbody tr').count(),expected.expected_count);
 if(expected.case==='four'){
  assert.ok(!loadingRequests.some(url=>url.endsWith('/api/etf-flow/current')),'查看图表无需计算更新计划');
  await app.getByRole('button',{name:'查看配置与版本 ↗',exact:true}).click();
  await statusSeen;
  assert.doesNotMatch(await page.getByRole('dialog').innerText(),/正在读取|加载中/);
  assert.ok((await page.getByRole('dialog').innerText()).includes(view.pool.version));
  const statusDone=page.waitForResponse(r=>r.url().endsWith('/api/etf-flow/current')&&r.status()===200);
  releaseStatus();await statusDone;await page.unroute('**/api/etf-flow/current',delayStatus);
  await page.getByRole('dialog').getByRole('heading',{name:/现行完整目录 ·/}).waitFor();await page.keyboard.press('Escape');
  const expensive=()=>loadingRequests.filter(url=>/\/etf-flow\/(session|current|snapshots\/)/.test(url));
  const before=expensive().length;
  await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'行情总览',exact:true}).click();
  await page.locator('#detail-section[aria-busy=false][data-state=connected]').waitFor();
  let releaseVersion,seeVersion;
  const versionHeld=new Promise(resolve=>releaseVersion=resolve),versionSeen=new Promise(resolve=>seeVersion=resolve);
  const delayVersion=async route=>{seeVersion();await versionHeld;await route.continue().catch(()=>{});};
  await page.route('**/api/storage/versions?etf_daily=1',delayVersion);
  await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'大资金动向',exact:true}).click();
  await versionSeen;assert.equal(await app.locator('canvas').count(),0,'缓存必须先通过当前版本核对');
  releaseVersion();await loaded();await page.unroute('**/api/storage/versions?etf_daily=1',delayVersion);
  assert.deepEqual(expensive().slice(before),[],'切页核对版本后复用连接、图表，不请求更新计划');
  result.checks.push('chart-visible-before-update-plan','return-checks-version-reuses-session-view');
  const abortStatus=route=>route.abort('failed');
  await page.route('**/api/etf-flow/current',abortStatus);
  const planFailed=page.waitForEvent("requestfailed",r=>r.url().endsWith("/api/etf-flow/current"));
  await app.getByRole('button',{name:'查看配置与版本 ↗',exact:true}).click();
  await planFailed;
  assert.equal(await app.locator('canvas').count(),2,'更新状态失败不得撤下已核对的固定图表');
  assert.equal(await page.getByRole('dialog').getByRole('alert').count(),0);
  assert.ok((await page.getByRole('dialog').innerText()).includes(view.pool.version));await page.keyboard.press('Escape');
  await page.unroute('**/api/etf-flow/current',abortStatus);
  await app.getByRole('button',{name:'查看配置与版本 ↗',exact:true}).click();
  await page.getByRole('dialog').getByRole('heading',{name:/现行完整目录 ·/}).waitFor();await page.keyboard.press('Escape');
  await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'行情总览',exact:true}).click();
  await page.locator('#detail-section[aria-busy=false][data-state=connected]').waitFor();
  const abortVersion=route=>route.abort('failed');await page.route('**/api/storage/versions?etf_daily=1',abortVersion);
  await page.getByRole('navigation',{name:'市场研究',exact:true}).getByRole('link',{name:'大资金动向',exact:true}).click();
  await page.locator('.etf-app[data-state=unavailable]').waitFor();
  assert.equal(await app.getByRole("alert").count(),0);
  assert.equal(await app.locator('canvas').count(),0,'版本核对失败不得展示缓存');
  await page.unroute('**/api/storage/versions?etf_daily=1',abortVersion);await reload();
  await page.getByRole('switch',{name:'数据说明',exact:true}).uncheck();
  result.checks.push('plan-failure-keeps-fixed-view-and-recovers','version-failure-hides-cache-and-recovers');
 }
 assert.equal(await section('09').locator('thead th').count(),3);assert.equal(await section('10').locator('.etf-single-metrics > div').count(),4);
 for(const text of ['总份额','份额日变化','单位净值'])assert.ok((await section('10').locator('.etf-single-metrics').innerText()).includes(text));
 const selected=()=>view.members.find(member=>member.id===sectionMemberId)??view.members[0];
 let sectionMemberId=view.members[0].id;
 const scaled=(value,unit)=>{if(value==null)return '—';const big=value.replace(/^-/,'').split('.')[0].length>=9;const n=Number((Number(value)/(big?1e8:1e4)).toFixed(2));return (n>0?'+':n<0?'−':'')+Math.abs(n).toFixed(2)+' '+(big?'亿':'万')+unit;};
 async function financialDisplay(){
  const member=selected();
  assert.equal(await section('10').locator('.etf-single-metrics > div').count(),4);
  assert.equal((await section('10').locator('.etf-single-metrics > div').last().locator('strong').innerText()).replace(/\s/g,''),scaled(member.metrics.amount,'元').replace(/\s/g,''));
  for(const days of [5,20,60])assert.equal(await section('10').locator(`[data-flow-days="${days}"] b`).innerText(),scaled(member[`amount_${days}`],'元'));
  for(const y of [65,235]){
   const chart=section('10').locator('.etf-single-chart');await chart.scrollIntoViewIfNeeded();const rect=await chart.boundingBox();
   await page.mouse.move(rect.x+76+(rect.width-124)*.45,rect.y+y);
   const tip=section('10').locator('.etf-chart-tooltip');await tip.waitFor({state:'visible'});
   const date=(await tip.locator('time').innerText()).replaceAll('.','-');
   const point=member.series.find(item=>item.metrics.date===date)?.metrics;assert.ok(point,'tooltip date belongs to selected member');
   assert.deepEqual(await tip.locator('.etf-tooltip-row > span').allTextContents(),['总份额','份额增减','申购净流入（估算）','收盘价','成交额']);
   const values=await tip.locator('.etf-tooltip-row strong').allTextContents();
   assert.equal(values[1],scaled(point.delta,'份'));assert.equal(values[2],scaled(point.amount,'元'));
   assert.equal(values[3],point.close==null?'— 元':Number(point.close).toFixed(2)+' 元');
  }
  await page.mouse.move(0,0);
 }
 await financialDisplay();
 await page.getByRole('switch',{name:'数据说明',exact:true}).check();
 const institutionFacts=app.getByRole('region',{name:'机构报告原值与来源',exact:true}).locator('article').first();
 const institution=view.members[0].holder_reports.reports[0].institution;
 assert.equal(await institutionFacts.locator('[title^="未舍入原值"]').first().getAttribute('title'),`未舍入原值：${institution.shares} 份`);
 assert.equal(await institutionFacts.locator('[title^="未舍入原值"]').last().getAttribute('title'),`未舍入原值：${institution.total_shares} 份`);
 assert.notEqual(institution.source_id,institution.denominator_source_id);
 for(const [label,id] of [['核对机构汇总证据',institution.source_id],['核对报告分母证据',institution.denominator_source_id]]){
  const trigger=institutionFacts.getByRole('button',{name:label,exact:true});await trigger.click();
  await page.getByText(/服务已核对保存原件的摘要及归属/).waitFor();
  assert.ok((await page.locator('dialog .etf-digest').innerText()).includes(id));
  await page.keyboard.press('Escape');assert.ok(await trigger.evaluate(el=>el===document.activeElement));
 }
 const previousFacts=app.getByRole('region',{name:'机构报告原值与来源',exact:true}).locator('article').nth(1);
 assert.equal(await previousFacts.getAttribute('data-report-id'),institution.previous_report_id);
 assert.equal(await previousFacts.locator('[title^="未舍入原值"]').first().getAttribute('title'),'未舍入原值：600 份');
 assert.equal(view.members[0].holder_reports.reports[1].institution.shares,'700');
 assert.equal(institution.change_rate,'0.1');
 const previousProof=previousFacts.getByRole('button',{name:'核对机构汇总证据',exact:true});await previousProof.click();
 await page.getByText(/服务已核对保存原件的摘要及归属/).waitFor();
 assert.ok((await page.locator('dialog .etf-digest').innerText()).includes(institution.previous.source_id));
 await page.keyboard.press('Escape');
 await page.getByRole('switch',{name:'数据说明',exact:true}).uncheck();
 result.checks.push('actual-linked-previous-600-preserved-despite-visible-revised-700');
 result.checks.push('institution-raw-numerator-denominator-independent-evidence-and-focus-without-holder-dialog');
 assert.deepEqual(await section('09').locator('thead th').allTextContents(),['ETF / 跟踪指数','机构持仓占比','机构份额变化（较上期）']);
 result.checks.push('institution-headings-single-four-metrics-5-20-60-and-real-mouse-two-grids-tooltip');

 for(const n of ['11','12'])assert.equal(await section(n).count(),0);assert.equal(await app.getByRole('button',{name:'当时版本',exact:true}).count(),0);
 const left=await section('10').boundingBox(),right=await section('09').boundingBox();assert.ok(left.x<right.x&&Math.abs(left.y-right.y)<2);
 assert.equal(view.summary.evaluation.amount,({single:'40',four:'160',expanded:'200',states:'40'})[expected.case]);
 if(expected.case==='single'){
  assert.equal(view.data_status.parameters_confirmed,false);
  assert.equal(await section('08').locator('.etf-tag').innerText(),'—');
  assert.equal(view.summary.evaluation.valid_count,1);
 }
 const c=view.summary.evaluation.c2;assert.equal(await section('08').locator('.etf-sync-row b').first().innerText(),`${c.positive_count??'—'} / ${c.denominator??'—'}`);assert.equal(await section('08').locator('.etf-sync-row b').last().innerText(),`${c.negative_count??'—'} / ${c.denominator??'—'}`);
 assert.equal(view.data_status.complete_amount_through,expected.case==='states'?expected.previous:expected.end);
 result.checks.push('default-60-four-metrics-three-columns-left-chart-right-table','retired-modules-absent','pool-amount-c2-complete-cutoff');
 const totalsBefore=view.members.map(m=>[m.id,m.amount_5,m.amount_20,m.amount_60]);
 for(const days of [20,120,260,60]){await read(()=>app.getByRole('button',{name:`${days}日`,exact:true}).click());assert.equal(view.period,days);
  assert.deepEqual(view.members.map(m=>[m.id,m.amount_5,m.amount_20,m.amount_60]),totalsBefore);}
 for(const member of expected.members){
  await section('09').getByRole('button',{name:new RegExp(member.name)}).click();
  await section('10').getByRole('heading',{name:member.name,exact:true}).waitFor();
  sectionMemberId=member.id;await financialDisplay();
 }
 await section('09').getByRole('button',{name:new RegExp(expected.members[0].name)}).click();sectionMemberId=expected.members[0].id;
 result.checks.push('every-configured-member-selected-cumulative-independent-of-20-day-chart-and-hover');
 const groups=await app.getByLabel('观察分组',{exact:true}).locator('option').evaluateAll(a=>a.map(o=>({value:o.value,text:o.textContent})));
 assert.equal(groups.length,1+new Set(expected.members.map(m=>m.group)).size);
 await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(groups[1].value));
 assert.equal(view.members.length,expected.members.filter(m=>m.group===groups[1].text).length);
 await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(''));
 const last=expected.members.at(-1);await section('09').getByRole('button',{name:new RegExp(last.name)}).click();
 await section('10').getByRole('heading',{name:last.name,exact:true}).waitFor();
 await section('10').getByRole('button',{name:'成交额',exact:true}).click();assert.equal(await section('10').getByRole('button',{name:'成交额',exact:true}).getAttribute('aria-pressed'),'true');
 await section('09').getByRole('button',{name:new RegExp(expected.members[0].name)}).click();
 const chart=section('10').getByRole('region');await chart.focus();await page.keyboard.press('Home');assert.notEqual(await section('10').locator('.etf-readout time').getAttribute('datetime'),expected.end);
 await page.keyboard.press('End');assert.equal(await section('10').locator('.etf-readout time').getAttribute('datetime'),expected.end);
 assert.ok((await section('10').locator('.etf-readout').innerText()).includes('收盘价'));await page.getByRole('switch',{name:'数据说明',exact:true}).check();assert.ok((await app.locator('.etf-extra-notes').innerText()).includes('已核验普通份额'));await page.getByRole('switch',{name:'数据说明',exact:true}).uncheck();
 const config=app.getByRole('button',{name:'查看配置与版本 ↗',exact:true});await config.click();
 for(const m of expected.members)for(const value of [m.name,m.code,m.manager,m.exchange,m.tracking_index,m.group,m.enabled_date,m.basis.locator])assert.ok((await page.getByRole('dialog').innerText()).includes(value));
 await page.keyboard.press('Escape');assert.ok(await config.evaluate(e=>e===document.activeElement));
 result.checks.push('all-periods-and-configuration-groups','member-and-subchart-linked-keyboard-readout','configuration-fields-and-focus');
 const open=section('10').getByRole('button',{name:'股东持股明细',exact:true});assert.equal(await app.getByRole('button',{name:'股东持股明细',exact:true}).count(),1);
 const reportStart=result.reports.length;assert.equal(reportStart,0,'弹窗前不取逐行明细');
 let reportRelease,reportHit;const reportHeld=new Promise(r=>reportRelease=r),reportArrived=new Promise(r=>reportHit=r);
 const latestId=view.members[0].holder_reports.default_report_id;
 const reportDelay=async route=>{if(route.request().url().includes('/reports/'+latestId+'?')){reportHit();await reportHeld;}await route.continue().catch(()=>{});};
 await page.route('**/api/etf-flow/snapshots/*/members/*/reports/*?*',reportDelay);await open.click();await reportArrived;
 assert.doesNotMatch(await page.locator('dialog').innerText(),/正在读取|加载中/);
 assert.equal(await page.locator('dialog .etf-holder-table').count(),0);
 const earlyChoices=await page.getByLabel('持有人报告期',{exact:true}).locator('option').evaluateAll(a=>a.map(o=>o.value));
 await page.getByLabel('持有人报告期',{exact:true}).selectOption(earlyChoices[1]);await reportLoaded();
 assert.equal((await activeReport()).top_ten_shares,'358');reportRelease();await page.unroute('**/api/etf-flow/snapshots/*/members/*/reports/*?*',reportDelay);
 assert.equal(await page.getByLabel('持有人报告期',{exact:true}).inputValue(),earlyChoices[1]);assert.ok((await page.locator('dialog .etf-holder-summary').innerText()).includes('358.00'));
 await page.getByLabel('持有人报告期',{exact:true}).selectOption(earlyChoices[0]);await reportLoaded();
 result.checks.push('report-loading-no-old-rows-cancel-late-period-ownership');
 assert.equal(await page.locator('dialog .etf-holder-table tbody tr').count(),10);
 assert.equal((await activeReport()).national_ratio,'0.3');assert.ok((await section('09').locator('tbody tr').first().innerText()).includes('66%'));
 const firstReport=(await activeReport());assert.equal(firstReport.top_ten_shares,'449');assert.equal(firstReport.rows[0].change.value,'1.2');
 const excluded=firstReport.rows.at(-1);assert.equal(excluded.classification,'excluded');assert.equal(excluded.identity_confirmed,false);
 assert.ok(excluded.classification_basis);assert.equal(excluded.change.state,'unavailable');
 assert.ok((await page.locator('dialog .etf-holder-table tbody tr').last().innerText()).includes('无法比较'));
 result.checks.push('confirmed-exclusion-retains-ring-and-basis-with-unconfirmed-cross-period-identity');
 const reportSelect=page.getByLabel('持有人报告期',{exact:true});const choices=await reportSelect.locator('option').evaluateAll(a=>a.map(o=>o.value));assert.equal(choices.length,2);
 await reportSelect.selectOption(choices[1]);await reportLoaded();assert.equal((await activeReport()).top_ten_shares,'358');
 assert.ok((await section('09').locator('tbody tr').first().innerText()).includes('70%'));
 await reportSelect.selectOption(choices[0]);await reportLoaded();
 await page.locator('dialog').getByText('来源与统计说明',{exact:true}).click();
 const proof=page.locator('dialog').getByRole('button',{name:'核对报告证据',exact:true}).first();await proof.click();
 await page.getByText(/服务已核对保存原件的摘要及归属/).waitFor();assert.equal(await page.locator('dialog[open]').count(),2);
 await page.keyboard.press('Escape');assert.equal(await page.locator('dialog[open]').count(),1);assert.ok(await proof.evaluate(e=>e===document.activeElement));
 await page.screenshot({path:path.join(root,'etf-holders-light.png'),fullPage:true});await page.keyboard.press('Escape');assert.ok(await open.evaluate(e=>e===document.activeElement));
 result.checks.push('on-demand-report-detail-exact-values-and-ring-linked','report-raw-source-nested-dialog-and-focus');
 await read(()=>app.getByLabel('观察日期',{exact:true}).fill('2026-09-01'));await open.click();await reportLoaded();
 assert.equal((await activeReport()).national_ratio,'0.28');assert.equal((await activeReport()).top_ten_shares,'429');
 await page.keyboard.press('Escape');await read(()=>app.getByLabel('观察日期',{exact:true}).fill('2026-03-30'));
 assert.ok(await open.isDisabled());assert.equal(await section('09').locator('.etf-ring-label').first().innerText(),'—');assert.equal(view.members[0].holder_reports.reason,'no_public_report');
 await read(()=>app.getByLabel('观察日期',{exact:true}).fill(expected.end));
 result.checks.push('future-correction-hidden','no-public-report-disabled');
 if(expected.case==='single'){
  await reload();
  const abortReport=route=>route.abort('failed');await page.route('**/api/etf-flow/snapshots/*/members/*/reports/*?*',abortReport);
  const reportFailed=page.waitForEvent('requestfailed',r=>r.url().includes('/reports/'));
  await open.click();await reportFailed;
  assert.equal(await page.locator('dialog').getByRole('alert').count(),0);
  assert.equal(await page.locator('dialog .etf-holder-table').count(),0);
  await page.unroute('**/api/etf-flow/snapshots/*/members/*/reports/*?*',abortReport);
  await reportLoaded();await page.keyboard.press('Escape');
  result.checks.push('report-error-no-fallback-auto-read-recovery');
 }
 if(expected.case==='states'){
  assert.equal(view.members[0].metrics.close,null);assert.ok((await section('10').locator('.etf-readout').innerText()).includes('收盘价 — 元'));
  result.checks.push('missing-close-break-and-dash-no-price-fallback');
  assert.equal(await section('09').locator('.etf-ring-label').nth(2).innerText(),'60%'); // 主体分类未知不阻断全部机构
  assert.equal(await section('09').locator('.etf-ring-label').nth(3).innerText(),'—'); // 分母缺失
  assert.equal(await section('09').locator('.etf-ring-label').nth(4).innerText(),'66%'); // 前十缺失不阻断机构汇总
  for(const text of ['具名前十名资料未齐全','圆环仅为报告前十名','排除情况以所选日服务结果为准'])assert.ok(!(await section('09').innerText()).includes(text));
  const unready=groups.find(g=>g.text===expected.members.at(-1).group);await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(unready.value));
  assert.equal(view.summary.evaluation.valid_count,0);assert.equal(view.data_status.complete_amount_through,null);assert.ok((await section('08').innerText()).includes('数据不足'));
  await read(()=>app.getByLabel('观察分组',{exact:true}).selectOption(''));result.checks.push('unknown-classification-missing-denominator-partial-report-zero-valid');
 }
 if(expected.case==='four'){await section('10').getByRole('button',{name:'份额增减',exact:true}).click();await compareEtfDesign(page,root,view);}
 await ringCentered();await page.screenshot({path:path.join(root,'etf-page-light.png'),fullPage:true});
 await page.getByRole('button',{name:'深色备选主题',exact:true}).click();await page.getByRole('switch',{name:'数据说明',exact:true}).check();
 await page.setViewportSize({width:980,height:900});await ringCentered();await page.screenshot({path:path.join(root,'etf-page-dark-980.png'),fullPage:true});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.setViewportSize({width:760,height:900});await ringCentered();await open.click();await reportLoaded();await page.screenshot({path:path.join(root,'etf-holders-dark-760.png'),fullPage:true});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.keyboard.press('Escape');
 result.checks.push('light-dark-980-760-dialog-no-document-overflow','ring-percentage-centered-inside-ring','fixed-data-cutoff-independent-of-observation-range-group');
 // 新范围未缓存：延迟旧请求，后选范围胜出；迟到响应不得倒灌。
 let release,hit;const held=new Promise(r=>release=r),arrived=new Promise(r=>hit=r);
 const handler=async route=>{if(route.request().url().includes('period=20')){hit();await held;}await route.continue().catch(()=>{});};
 await reload();
 await page.route('**/api/etf-flow/snapshots/*?*',handler);await app.getByRole('button',{name:'20日',exact:true}).click();await arrived;
 await page.locator('.etf-app[data-state=loading]').waitFor();
 assert.equal(await app.locator('canvas').count(),0);
 await read(()=>app.getByRole('button',{name:'120日',exact:true}).click());
 release();await page.unroute('**/api/etf-flow/snapshots/*?*',handler);assert.equal(view.period,120);
 const abort=route=>route.abort('failed');await page.route('**/api/etf-flow/snapshots/*?*',abort);
 await page.evaluate(()=>window.dispatchEvent(new Event("online")));
 await page.locator('.etf-app[data-state=unavailable]').waitFor();
 assert.equal(await app.getByRole('alert').count(),0);
 assert.equal(await app.locator('canvas').count(),0);
 await page.unroute('**/api/etf-flow/snapshots/*?*',abort);await reload();
 result.checks.push('loading-error-no-fallback-cancel-late-range-explicit-recovery');
 assert.equal(await posts(),expected.case==='single'?1:0);assert.deepEqual(result.errors,[]);assert.deepEqual(result.external,[]);result.passed=true;
}finally{
 if(!result.passed){result.text=await page.locator('body').innerText().catch(()=>'?');await page.screenshot({path:path.join(root,'etf-page-failed.png'),fullPage:true}).catch(()=>{});}
 await context.close();await browser.close();await writeFile(path.join(root,'etf-page-browser.json'),JSON.stringify(result,null,2));
}
