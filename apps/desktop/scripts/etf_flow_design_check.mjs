/** 与本地设计的真实DOM样式直接比较；输入均为隔离合成数据。 */
import assert from 'node:assert/strict';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
/** 仅临时原型副本：把实际服务的同一合成显示输入交给原型渲染；金融算法另由领域测试验证。 */
function installComparisonInput(view) {
 const n=value=>value==null?null:Number(value);
 const ids=view.members.map(m=>m.id);
 const members=view.members.map(m=>({...m,trackingIndex:m.tracking_index,enabledAt:m.enabled_date,disabledAt:m.disabled_date}));
 const scenario={id:'same-input',label:'同一合成输入',description:'隔离服务显示输入',versions:[{id:view.pool_version,members:ids,effectiveAt:view.end}]};
 const rows=new Map(view.members.map(m=>[m.id,m.series.map(({metrics:p})=>({date:p.date,totalShares:n(p.shares),nav:n(p.nav),navDate:p.date,
  close:n(p.close),closeDate:p.date,change:n(p.delta),flow:n(p.amount),turnover:n(p.turnover),turnoverRatio:n(p.turnover_ratio)}))]));
 const data={id:scenario.id,asOf:view.end,calendar:view.series.map(p=>p.date),source:'同一隔离服务合成输入',inputVersion:view.input_version,
  funds:view.members.map(m=>({id:m.id,rows:rows.get(m.id),events:[],holderReports:m.holder_reports.reports.map(r=>({
   id:r.id,label:r.label,reportAt:r.report_date,publishedAt:r.published_date,previousId:r.institution?.previous_report_id,
   displayInstitution:r.institution})),evidence:{}}))};
 const evaluation=p=>({date:p.date,amount:n(p.amount),partial:p.partial,validCount:p.valid_count,enabledCount:view.summary.evaluation.enabled_count,
  version:view.pool_version,ruleVersion:view.rule.version,calculatedAt:view.selection_at,signal:'未触发异常',historyMinimum:321,
  c1:{status:'可计算',upper:n(p.c1?.upper),lower:n(p.c1?.lower)},
  c2:{count:p.c2?.denominator,positiveCount:p.c2?.positive_count,negativeCount:p.c2?.negative_count},
  items:members.map(member=>({id:member.id,member,enabled:true,status:'有效',row:rows.get(member.id).at(-1)}))});
 const series=view.series.map(p=>evaluation({...p.evaluation,date:p.date}));
 window.WolfFundPoolConfig={initialScenario:scenario.id,scenarios:[scenario],members,rules:{window:view.rule.window,
  directionRatio:n(view.rule.direction_ratio),streak:view.rule.streak_days}};
 window.WolfMock={fundPools:[data]};
 window.WolfFundMath={createModel:()=>({rows,evaluate:()=>evaluation({...view.summary.evaluation,date:view.end}),series:()=>series,
  cumulative:(date,days)=>series.slice(-days).length===days?series.slice(-days).reduce((sum,p)=>sum+p.amount,0):null,
  streak:()=>0,currentIds:ids}),institutionComparison:report=>({ratio:n(report?.displayInstitution?.ratio),
   points:n(report?.displayInstitution?.points),change:n(report?.displayInstitution?.change_rate)})};
}
export async function compareEtfDesign(page, output, view) {
 const reference=await page.context().newPage();
 const result={passed:false,comparisons:[],differences:[]};
 const pairs=[
  ['main','.main','.main',['backgroundColor','paddingLeft','paddingRight','marginLeft']],
  ['heading','h1','h1',['fontFamily','fontSize','fontWeight','letterSpacing','lineHeight','color']],
  ['subtitle','.subtitle','.subtitle',['fontSize','color','lineHeight']],
  ['topbar','.topbar','.topbar',['marginBottom','minHeight','columnGap']],
  ['notes-switch','.switch-label','.switch-label',['fontSize','color','columnGap']],
  ['scope','.etf-scope','.flow-scope',['marginBottom']],
  ['field','.etf-field select','.flow-field select',['fontFamily','fontSize','minHeight','paddingLeft','borderRadius','backgroundColor']],
  ['boundary','.etf-boundary','.flow-boundary',['fontSize','marginTop','color']],
  ['metrics','.etf-metrics','.flow-metrics',['backgroundColor','borderColor','borderRadius','gridTemplateColumns']],
  ['metric','.etf-metric','.flow-metric',['paddingTop','paddingLeft','paddingRight']],
  ['metric-value','.etf-metric-value','.flow-metric-value',['fontFamily','fontSize','fontWeight','lineHeight','letterSpacing']],
  ['metric-unit','.etf-metric-value > span','.flow-metric-value > span',['fontSize','fontWeight','marginLeft','color']],
  ['main-grid','.etf-main-grid','.flow-main-grid',['gridTemplateColumns','columnGap','marginBottom']],
  ['panel','.etf-panel','.flow-panel',['paddingTop','paddingLeft','borderRadius','backgroundColor','borderColor']],
  ['panel-title','.etf-panel-head h2','.flow-panel-head h2',['fontSize','fontWeight','lineHeight']],
  ['range','.segmented','.segmented',['paddingTop','columnGap','borderColor','backgroundColor']],
  ['range-button','.segmented button[aria-pressed="true"]','.segmented button[aria-pressed="true"]',['fontSize','paddingLeft','minHeight','fontWeight','backgroundColor']],
  ['legend','.etf-chart-legend','.flow-chart-legend',['fontSize','color','columnGap']],
  ['chart','.etf-chart','.flow-chart',['height','marginTop']],
  ['readout','.etf-readout','.flow-readout',['fontSize','color','columnGap','paddingTop','minHeight']],
  ['readout-time','.etf-readout time','.flow-readout time',['fontFamily','letterSpacing','fontSize','color']],
  ['signal','.etf-signal-label','.flow-signal-label',['fontSize','fontWeight','lineHeight','color']],
  ['condition-title','.etf-condition-title','.flow-condition-title',['fontSize','columnGap','marginBottom']],
  ['detail-grid','.etf-member-detail-grid','.flow-member-detail-grid',['gridTemplateColumns','columnGap']],
  ['single-grid','.etf-single-metrics','.flow-single-metrics',['gridTemplateColumns','columnGap']],
  ['single-subhead','.etf-single-subhead','.flow-single-subhead',['fontSize','top','columnGap']],
  ['institution-points','.etf-holding-delta > strong','.flow-holding-delta > strong',['fontSize','fontWeight']],
  ['institution-rate','.etf-institution-change > strong','.flow-institution-change > strong',['fontSize','fontWeight']],
  ['single-value','.etf-single-metrics strong','.flow-single-metrics strong',['fontFamily','fontSize','fontWeight']],
  ['single-chart','.etf-single-chart','.flow-single-chart',['height']],
  ['member-heading','.etf-holding-heading','.flow-holding-heading',['textAlign','width','fontSize']],
  ['ring','.etf-holding-ring','.flow-holding-ring',['width','height']],
  ['ring-value','.etf-ring-value','.flow-ring-value',['stroke','strokeWidth']],
  ['ring-label','.etf-ring-label','.flow-holding-ring strong',['fontFamily','fontSize','fontWeight','letterSpacing','color']],
  ['member-note','.etf-table-note','.flow-table-note',['fontSize','marginTop','color']],
  ['selected-row','.etf-table tr.selected','.flow-table tr.selected',['backgroundColor']],
  ['selected-border','.etf-table tr.selected th','.flow-table tr.selected th',['boxShadow']],
  ['member-name','.etf-member-button > span','.flow-member-button > span',['fontSize','fontWeight','color']],
  ['context','.etf-context','.flow-context',['display','fontSize','color','rowGap','paddingTop','marginTop']],
  ['versions','.etf-data-strip','.flow-data-strip',['fontSize','paddingLeft','color']],
  ['footer','.page-footer','.page-footer',['fontSize','marginTop','paddingTop','color']]
 ];
 const style=async(locator,props)=>locator.first().evaluate((el,keys)=>{const s=getComputedStyle(el);return Object.fromEntries(keys.map(k=>[k,s[k]]));},props);
 async function compare(pairs,label){
  for(const [name,actual,expected,props] of pairs){
   const a=await style(page.locator(actual),props),e=await style(reference.locator(expected),props);
   result.comparisons.push({label,name,actual:a,expected:e});
   for(const property of props)if(a[property]!==e[property])result.differences.push({label,name,property,actual:a[property],expected:e[property]});
  }
 }
 try{
  const frozen=path.join(output,'design-check');
  await mkdir(frozen,{recursive:true});
  await mkdir(path.join(frozen,'design/market'),{recursive:true});
  const htmlPath=path.join(frozen,'design/market/fund-flows.html');
  await writeFile(path.join(frozen,'design/market/fund-flows.js'), await readFile('design/market/fund-flows.js'));
  await writeFile(path.join(frozen,'design/market/same-input.js'),'('+installComparisonInput.toString()+')('+JSON.stringify(view)+');');
  await writeFile(htmlPath,(await readFile('design/market/fund-flows.html','utf8')).replaceAll('../shared/',pathToFileURL(path.resolve('design/shared')).href+'/').replace('<script defer src="fund-flows.js">','<script defer src="same-input.js"></script><script defer src="fund-flows.js">'));
  result.input={snapshot:view.snapshot_id,end:view.end,period:view.period,members:view.members.map(m=>m.id)};
  await reference.goto(pathToFileURL(htmlPath).href);
  await reference.locator('.flow-holding-ring').first().waitFor();
  assert.deepEqual(await page.locator('.etf-ring-label').allTextContents(),await reference.locator('.flow-holding-ring strong').allTextContents());
  assert.deepEqual(await page.locator('.etf-institution-change > strong').allTextContents(),await reference.locator('.flow-institution-change > strong').allTextContents());
  assert.equal(await reference.locator('.flow-single-metrics > div').count(),4);
  for(const theme of ['light','dark']){
   for(const width of [1600,980,760]){
    await page.setViewportSize({width,height:1050});await reference.setViewportSize({width,height:1050});
    if(await page.locator('html').getAttribute('data-theme')!==theme)await page.getByRole('button',{name:'深色备选主题',exact:true}).click();
    if(await reference.locator('html').getAttribute('data-theme')!==theme)await reference.getByRole('button',{name:'深色备选主题',exact:true}).click();
    await page.getByRole('switch',{name:'数据说明',exact:true}).uncheck();
    await compare(pairs,`${theme}-${width}`);
    await page.screenshot({path:path.join(output,`design-actual-${theme}-${width}.png`),fullPage:true});
    await reference.screenshot({path:path.join(output,`design-reference-${theme}-${width}.png`),fullPage:true});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   // .15需求待定：仅在既有页面回归中核对功能兼容，不与新定稿比较样式。
  }
  assert.deepEqual(result.differences,[],'正式页面必须与当前设计稿样式一致');result.passed=true;
 }finally{await reference.close();await writeFile(path.join(output,'etf-design-browser.json'),JSON.stringify(result,null,2));}
}
