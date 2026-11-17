/** 真实隔离HTTP输出交给正式Client；坏响应反例及写请求不重试。 */
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';
import {webcrypto} from 'node:crypto';
import ts from 'typescript';
const app=path.resolve(import.meta.dirname,'..'),req=createRequire(path.join(app,'src/etfFlowClient.ts'));
const f=JSON.parse(readFileSync(process.env.WOLF_ETF_CLIENT_FIXTURE,'utf8'));
const signal=()=>new AbortController().signal;
const json=value=>JSON.parse(JSON.stringify(value));
const identity=operation=>({operation:'etf.flow.update',request_id:operation.request_id,instance_id:operation.instance_id,
  config_id:operation.config_id,parameters:{plan_id:operation.plan_id,expected_snapshot_id:operation.expected_snapshot_id}});
function harness(){const queue=[],calls=[],cache={};
  function load(name){if(cache[name])return cache[name];const module={exports:{}};
    const source=ts.transpileModule(readFileSync(path.join(app,'src',name+'.ts'),'utf8'),{
      compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,esModuleInterop:true}}).outputText;
    vm.runInNewContext(source,{module,exports:module.exports,URL,URLSearchParams,AbortController,AbortSignal,DOMException,
      structuredClone,crypto:webcrypto,TextEncoder,fetch:async(url,options)=>{calls.push({url,options});assert.ok(queue.length,'没有预定响应');return queue.shift()();},
      require:r=>r.startsWith('./')?load(r.slice(2)):req(r)});return cache[name]=module.exports;
  }
  const m=load('etfFlowClient');
  const response=(body,status=200,config=f.descriptor.config_id)=>new Response(JSON.stringify(body),{status,headers:{
    'Content-Type':'application/json','X-Wolf-Instance':f.ready.instance_id,'X-Wolf-Config':config}});
  return {m,queue,calls,response,connect:async()=>{queue.push(()=>response(f.ready));return m.EtfFlowClient.connect(
    m.parseEtfDescriptor(structuredClone(f.descriptor),f.legacy),f.ready.instance_id,signal());}};
}
const expected={snapshot:f.view.snapshot_id,mode:'current',period:60};
test('实际HTTP按需回算输出通过，旧模式拒绝且C2保留数据不足',()=>{
  const h=harness();const view=h.m.parseEtfView(structuredClone(f.view),expected);
  assert.throws(()=>h.m.parseEtfView(structuredClone(f.view),{...expected,mode:'original'}));
  assert.equal(view.summary.evaluation.c2.state,'insufficient');assert.equal(view.summary.evaluation.amount,'40');
  assert.equal(view.data_status.input_basis,'posthoc_inputs');assert.equal('history' in view,false);
});
test('负数计数、伪零C2、混入未来来源或错日都拒绝',()=>{
  const h=harness();
  for(const mutate of [v=>v.summary.evaluation.valid_count=-1,v=>v.summary.evaluation.c2.positive_ratio='0',
    v=>v.members[0].admission.required_days=320,v=>v.members[0].metrics.date='2026-11-03',
    v=>v.sources[0].retrieved_at='2026-11-06T12:00:00+08:00',v=>v.sources[0].url='https://example.com/untrusted',
    v=>v.summary.evaluation.rule_version='unrelated-rule',v=>v.series[1].date=v.series[0].date]){
    const value=structuredClone(f.view);mutate(value);assert.throws(()=>h.m.parseEtfView(value,expected));
  }
});
test('机构报告新增来源仅接受确切HTTPS域名，拒绝相似域名和凭据',()=>{
  const h=harness();
  for(const host of ['www.chinaamc.com.cn','pdf.dfcfw.com']){
    const value=structuredClone(f.view);value.sources[0].url=`https://${host}/report.pdf`;
    assert.doesNotThrow(()=>h.m.parseEtfView(value,expected));
    for(const url of [`http://${host}/report.pdf`,`https://${host}.example.com/report.pdf`,
      `https://user:password@${host}/report.pdf`,`https://${host}:8443/report.pdf`]){
      const rejected=structuredClone(f.view);rejected.sources[0].url=url;
      assert.throws(()=>h.m.parseEtfView(rejected,expected));
    }
  }
});
test('v2调整依据和完整截止严格校验，旧结构不兜底',()=>{
  const h=harness();
  for(const mutate of [v=>v.schema_version='etf-flow-view-v1',v=>delete v.data_status.complete_amount_through,
    v=>v.data_status.complete_amount_through='2026-11-05',v=>delete v.members[0].series[0].adjustment_detail,
    v=>v.members[0].series.at(-1).adjustment_detail.source_ids=[],
    v=>v.members[0].series.at(-1).adjustment_detail.source_ids=['a'.repeat(64)],
    v=>v.members[0].series.at(-1).adjustment_detail.confirmed_at='2026-11-06T12:00:00+08:00',
    v=>v.members[0].series.at(-1).adjustment_detail.factor='2',
    v=>v.members[0].series.at(-1).adjustment_detail.end='2026-11-03',
    v=>v.members[0].series.at(-1).metrics.adjustment=true]){
    const value=structuredClone(f.view);mutate(value);assert.throws(()=>h.m.parseEtfView(value,expected));
  }
  const old=structuredClone(f.view);old.schema_version='etf-flow-view-v2';
  assert.throws(()=>h.m.parseEtfView(old,expected));
  const descriptor={...f.descriptor,contract_sha256:'a'.repeat(64)};
  assert.throws(()=>h.m.parseEtfDescriptor(descriptor,f.legacy));
  assert.throws(()=>h.m.parseEtfDescriptor({...f.descriptor,contract_version:'3.0.0'},f.legacy));
});
test('当前与固定版本使用真实接口路径及绑定头，全程不写',async()=>{
  const h=harness(),c=await h.connect();h.queue.push(()=>h.response(f.current));await c.current(signal());
  h.queue.push(()=>h.response(f.view));await c.view(f.view.snapshot_id,'current',60,signal());
  assert.equal(h.calls.length,3);assert.ok(h.calls[2].url.endsWith(f.view.snapshot_id+'?mode=current&period=60'));
  assert.ok(h.calls.every(x=>!x.options.body && x.options.credentials==='omit' && x.options.redirect==='error'));
  assert.equal(h.calls[2].options.headers['X-Wolf-Expected-Config'],f.descriptor.config_id);
});
test('ETF成功视图按固定版本缓存；失败、取消和clear后的迟到结果不入缓存',async()=>{
  const h=harness(),c=await h.connect();h.queue.push(()=>h.response(f.view));
  const first=await c.view(f.view.snapshot_id,'current',60,signal());const before=h.calls.length;
  assert.equal(await c.view(f.view.snapshot_id,'current',60,signal()),first);assert.equal(h.calls.length,before);
  c.clearViews();h.queue.push(()=>{throw Error('synthetic unavailable')});await assert.rejects(c.view(f.view.snapshot_id,'current',60,signal()));
  h.queue.push(()=>h.response(f.view));await c.view(f.view.snapshot_id,'current',60,signal());assert.equal(h.calls.length,before+2);
  c.clearViews();let release;const gate=new Promise(resolve=>release=resolve);
  h.queue.push(()=>({ok:true,status:200,headers:h.response({}).headers,json:async()=>{await gate;return f.view}}));
  const late=c.view(f.view.snapshot_id,'current',60,signal());c.clearViews();release();await late;
  h.queue.push(()=>h.response(f.view));await c.view(f.view.snapshot_id,'current',60,signal());assert.equal(h.calls.length,before+4);
  const abort=new AbortController();abort.abort();await assert.rejects(c.view(f.view.snapshot_id,'current',60,abort.signal));
  c.close();await assert.rejects(c.view(f.view.snapshot_id,'current',60,signal()));
});
test('真实原请求结果摘要核验；错误实例或参数不得认领',async()=>{
  const h=harness(),c=await h.connect(),id=identity(f.operation);
  h.queue.push(()=>h.response(f.operation));assert.equal((await c.operation(id,signal())).snapshot_id,f.operation.snapshot_id);
  for(const change of [{operation_key:'a'.repeat(64)},{instance_id:'00000000-0000-4000-8000-000000000099'},
    {expected_snapshot_id:'a'.repeat(64)}]){
    h.queue.push(()=>h.response({...f.operation,...change}));await assert.rejects(c.operation(id,signal()));
  }
});
test('恢复须先本次GET核验，原POST不换请求，终态不保留恢复权限',async()=>{
  const h=harness(),c=await h.connect(),id=identity(f.recovery);
  await assert.rejects(c.startUpdate(id,signal(),true));assert.equal(h.calls.length,1);
  h.queue.push(()=>h.response(f.recovery));const pending=await c.operation(id,signal());assert.equal(pending.recovery_required,true);
  h.queue.push(()=>h.response(f.recovered));assert.equal((await c.startUpdate(id,signal(),true)).state,'interrupted');
  assert.deepEqual(JSON.parse(h.calls.at(-1).options.body),id.parameters);
  assert.equal(h.calls.at(-1).options.headers['X-Wolf-Request-Id'],id.request_id);
  await assert.rejects(c.startUpdate(id,signal(),true));assert.equal(h.calls.filter(x=>x.options.method==='POST').length,1);
});
test('POST断连不自动重发，连接改变及迟到正文均拒绝',async()=>{
  const h=harness(),c=await h.connect();h.queue.push(()=>{throw Error('simulated lost response');});
  await assert.rejects(c.startUpdate(identity(f.operation),signal()));assert.equal(h.calls.filter(x=>x.options.method==='POST').length,1);
  h.queue.push(()=>h.response(f.current,200,'a'.repeat(64)));await assert.rejects(c.current(signal()));assert.equal(c.closed,true);
  const late=harness(),lc=await late.connect(),controller=new AbortController();
  late.queue.push(()=>({ok:true,status:200,headers:late.response({}).headers,json:async()=>{controller.abort();return f.current;}}));
  await assert.rejects(lc.current(controller.signal));
});

test('实际报告明细校验、未知值不冒充零、请求按成员日期修订缓存',async()=>{
  const h=harness(),c=await h.connect(),member=f.view.members[0],summary=member.holder_reports.reports[0];
  const parsed=h.m.parseEtfHolderReport(structuredClone(f.report),f.view,member.id,summary);
  assert.equal(parsed.report.top_ten_shares,'449');assert.equal(parsed.report.national_ratio,'0.3');
  for(const mutate of [r=>r.snapshot_id='a'.repeat(64),r=>r.report.rows[0].subject_id=r.report.rows[1].subject_id,
    r=>r.report.rows[0].change.value='-0.1',r=>r.report.rows[0].classification='unknown',r=>r.report.total_shares='0',
    r=>r.report.top_ten_shares=null,r=>r.report.comparison_reason='previous_report_missing']){
    const bad=structuredClone(f.report);mutate(bad);assert.throws(()=>h.m.parseEtfHolderReport(bad,f.view,member.id,summary));
  }
  h.queue.push(()=>h.response(f.report));await c.holderReport(f.view,member.id,summary.id,signal());const count=h.calls.length;
  assert.ok(h.calls.at(-1).url.endsWith(`/members/${member.id}/reports/${summary.id}?end=${f.view.end}`));
  await c.holderReport(f.view,member.id,summary.id,signal());assert.equal(h.calls.length,count);
  await assert.rejects(c.holderReport(f.view,member.id,'not-in-catalog',signal()));assert.equal(h.calls.length,count);
  c.clearViews();h.queue.push(()=>{throw Error('isolated unavailable')});await assert.rejects(c.holderReport(f.view,member.id,summary.id,signal()));
  h.queue.push(()=>h.response(f.report));await c.holderReport(f.view,member.id,summary.id,signal());
});

test('实际HTTP允许已确认本期排除与跨期身份未知并存，计入身份不足仍拒绝',()=>{
  const h=harness(),member=f.view.members[0],summary=member.holder_reports.reports[0];
  const result=h.m.parseEtfHolderReport(structuredClone(f.report),f.view,member.id,summary);
  const row=result.report.rows.at(-1);
  assert.equal(row.identity_confirmed,false);assert.equal(row.classification,'excluded');
  assert.ok(row.classification_basis);assert.ok(row.classification_source_id);
  assert.equal(row.change.state,'unavailable');assert.equal(result.report.national_ratio,'0.3');
  for(const mutate of [r=>r.classification='included',r=>r.classification='unknown',
    r=>r.classification_basis=null,r=>r.classification_source_id=null,
    r=>r.change={state:'new',value:null,reason:null}]){
    const bad=structuredClone(f.report);mutate(bad.report.rows.at(-1));
    assert.throws(()=>h.m.parseEtfHolderReport(bad,f.view,member.id,summary));
  }
  for(const published of [null,'2026-11-05T09:00:00+08:00']){
    const bad=structuredClone(f.report),source={...bad.report.sources[0],object_id:'f'.repeat(64),published_at:published};
    bad.report.sources.push(source);bad.report.rows.at(-1).classification_source_id=source.object_id;
    assert.throws(()=>h.m.parseEtfHolderReport(bad,f.view,member.id,summary),'未公开或未来排除依据不能支持圆环');
  }
});

test('机构摘要独立、旧明细兼容；60日与新字段坏值拒绝',()=>{
 const h=harness(),valid=structuredClone(f.view),summary=valid.members[0].holder_reports.reports[0];
 const previous=valid.members[0].holder_reports.reports.find(report=>report.report_date<summary.report_date);
 summary.institution={shares:'660',ratio:'0.66',ratio_reason:null,points:'6',points_reason:null,
  change_rate:'0.1',change_reason:null,previous_report_id:previous.id,previous_report_date:previous.report_date,
  previous_label:previous.label,source_id:f.report.report.source_id,locator:'隔离汇总第2页',total_shares:'1000',denominator_basis:'合成同期分母',
  denominator_source_id:f.report.report.source_id,denominator_locator:'合成分母第1页',
  previous:{id:previous.id,label:previous.label,report_date:previous.report_date,published_date:previous.published_date,version:previous.version,
    shares:'600',total_shares:'1000',denominator_basis:'合成同期分母',source_id:previous.institution.denominator_source_id,locator:'合成上期机构汇总',
    denominator_source_id:previous.institution.denominator_source_id,denominator_locator:'合成上期分母'}};
 for(const source of f.report.report.sources)if(!valid.sources.some(s=>s.object_id===source.object_id))valid.sources.push(source);
 assert.equal(h.m.parseEtfView(valid,expected).members[0].holder_reports.reports[0].institution.ratio,'0.66');
 assert.equal(h.m.parseEtfHolderReport(structuredClone(f.report),valid,valid.members[0].id,summary).report.national_ratio,'0.3');
 for(const mutate of [v=>v.members[0].amount_60='NaN',v=>v.members[0].amount_60='1e9',
  v=>v.members[0].holder_reports.reports[0].institution.ratio='1.1',
  v=>v.members[0].holder_reports.reports[0].institution.points='101',
  v=>v.members[0].holder_reports.reports[0].institution.source_id='f'.repeat(64),
  v=>v.members[0].holder_reports.reports[0].institution.previous.id='wrong-revision',
  v=>v.members[0].holder_reports.reports[0].institution.previous=null,
  v=>v.members[0].holder_reports.reports[0].institution.previous.published_date='2099-01-01',
  v=>v.members[0].holder_reports.reports[0].institution.previous.source_id='f'.repeat(64),
  v=>v.members[0].holder_reports.reports[0].institution.total_shares='-1',
  v=>{const i=v.members[0].holder_reports.reports[0].institution;i.total_shares=null;i.denominator_basis=null;},
  v=>v.members[0].holder_reports.reports[0].institution.change_rate='-1.1',
  v=>v.members[0].holder_reports.reports[0].institution.previous_report_date='2099-01-01',
  v=>v.members[0].holder_reports.reports[0].institution.ratio_reason='denominator_invalid']){
  const bad=structuredClone(valid);mutate(bad);assert.throws(()=>h.m.parseEtfView(bad,expected));
 }
 const legacy=structuredClone(f.view);delete legacy.members[0].amount_60;
 for(const report of legacy.members[0].holder_reports.reports)delete report.institution;
 assert.doesNotThrow(()=>h.m.parseEtfView(legacy,expected));
});
