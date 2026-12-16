/** 实际ETF hook：版本轮询不替代计划身份，失败和迟到请求不跨连接。 */
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import ts from 'typescript';

function harness(){
  const slots=[],effects=[],pending=[],timers=new Map(),calls=[];
  let hook=0,queued=false,mounted=true,serial=0,result,version='p1',currentVersion='p1',versionFailure=false,viewFailure=false,hold;
  let daily,visible=true,active=true,legacy={expected:{config_id:'base'},instance:'instance-1'},refresh=0,query={period:20,end:'',group:''};
  const drain=async()=>{for(let i=0;i<150;i++)await Promise.resolve()};
  const schedule=()=>{if(!queued&&mounted){queued=true;queueMicrotask(()=>{queued=false;if(mounted)render()})}};
  const react={useMemo:(fn,deps)=>{const n=hook++,old=slots[n];if(!old||deps.some((v,i)=>v!==old.deps[i]))slots[n]={deps,value:fn()};return slots[n].value},useState:initial=>{const n=hook++;if(!(n in slots))slots[n]=initial;return[slots[n],value=>{const next=typeof value==='function'?value(slots[n]):value;if(!Object.is(next,slots[n])){slots[n]=next;schedule()}}]},
    useRef:initial=>{const n=hook++;return slots[n]??={current:initial}},useEffect:(fn,deps)=>{const n=hook++,old=effects[n];if(!old||deps.some((v,i)=>v!==old.deps[i])){effects[n]={deps,cleanup:old?.cleanup};pending.push([n,fn])}}};
  class Index{static async connect(){return new Index()}close(){}}
  class Etf{
    expected={config_id:'etf'};constructor(instance){this.instance=instance}static async connect(_,instance){return new Etf(instance)}close(){}clearViews(){calls.push('clear')}
    async current(){calls.push('current');return{snapshot_id:currentVersion}}
    async view(snapshot,mode,period,signal,end,group,revision){calls.push('view:'+snapshot+':'+period);const gate=hold;hold=undefined;if(gate)await gate.promise;if(viewFailure)throw Error('view unavailable');return{snapshot_id:snapshot,input_version:revision,daily_end:revision?'2026-12-11':undefined,summary:{evaluation:null}}}
  }
  class Versions{async versions(){calls.push('versions');if(versionFailure)throw Error('version unavailable');return{store_id:'store',etf:version?{publication_id:version,daily_revision:daily,source_coverage:{start:'2026-01-05',end:version==='p1'?'2026-11-03':'2026-11-04'}}:null}}}
  const imports={react,'./Workspace':{usePageVisible:()=>visible},'./browserHost':{etfConnectionDescriptor:async()=>({}),indexConnectionDescriptor:async()=>({})},
    './indexSeriesClient':{IndexSeriesClient:Index},'./storedViews':{StoredViews:Versions},'./etfFlowClient':{EtfFlowClient:Etf},
    'react/jsx-runtime':{},'./EtfFlowChart':{},'./EtfFlowDetails':{},'./EtfHolderDetails':{},'./etfFlowDisplay':{},'./etfFlow.css':{}};
  const module={exports:{}};
  const source=readFileSync(new URL('../src/useEtfData.ts',import.meta.url),'utf8');
  vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText,
    {module,exports:module.exports,require:name=>{assert.ok(name in imports,name);return imports[name]},AbortController,Error,TypeError,JSON,
      setTimeout:(fn,ms)=>{assert.equal(ms,30000);const id=++serial;timers.set(id,fn);return id},clearTimeout:id=>timers.delete(id)});
  function render(){hook=0;result=module.exports.useEtfData(legacy,refresh,query,active);for(const[n,fn]of pending.splice(0)){effects[n].cleanup?.();effects[n].cleanup=fn()}}
  return{calls,drain,show:async v=>{visible=v;render();await drain()},activate:async v=>{active=v;render();await drain()},timers,get result(){return result},start:async(watchPlan=true)=>{render();if(watchPlan)result.setWatchPlan(true);await drain()},failVersions:v=>{versionFailure=v},failView:v=>{viewFailure=v},
    append:v=>{daily=v},publish:v=>{version=v;currentVersion=v},mismatch:()=>{currentVersion='raced'},hold:()=>{let resolve;const promise=new Promise(r=>resolve=r);hold={promise};return resolve},
    poll:async()=>{const entry=[...timers][0];assert.ok(entry);timers.delete(entry[0]);await entry[1]();await drain()},
    refresh:async()=>{refresh++;render();await drain()},select:async period=>{query={...query,period};render();await drain()},
    reconnect:async()=>{legacy={...legacy,instance:'instance-2'};render();await drain()},
    close:async()=>{mounted=false;for(const effect of effects)effect?.cleanup?.();await drain();assert.equal(timers.size,0)}};
}

test('只读图表不生成更新计划，关闭配置后停止刷新计划',async()=>{
  const h=harness();try{
    await h.start(false);await h.poll();assert.equal(h.result.view.snapshot_id,'p1');
    assert.equal(h.calls.includes('current'),false);
    h.result.setWatchPlan(true);await h.drain();assert.equal(h.result.current.snapshot_id,'p1');
    h.result.setWatchPlan(false);await h.drain();await h.poll();
    assert.equal(h.result.current,undefined);assert.equal(h.calls.filter(key=>key==='current').length,1);
  }finally{await h.close()}
});

test('ETF同发布只更新动态计划，固定窗口复用',async()=>{
  const h=harness();try{await h.start();assert.equal(h.result.view.snapshot_id,'p1');const count=h.calls.length;h.mismatch();await h.poll();assert.deepEqual(h.calls.slice(count),['versions','current']);assert.equal(h.result.current.snapshot_id,'raced');
    h.publish('p2');await h.poll();assert.equal(h.result.view.snapshot_id,'p2');assert.equal(h.result.lastDate,'2026-11-04');assert.equal(h.calls.filter(x=>x==='current').length,3);
    const plans=h.calls.filter(x=>x==='current').length;await h.select(60);assert.equal(h.calls.at(-1),'view:p2:60');assert.equal(h.calls.filter(x=>x==='current').length,plans);assert.equal(h.result.lastDate,'2026-11-04');
  }finally{await h.close()}
});
test('ETF冷启动及刷新版本失败清内容，同版本恢复不复用失败；计划竞态不拼接',async()=>{
  const h=harness();try{h.failVersions(true);await h.start();assert.equal(h.result.current,undefined);assert.equal(h.calls.filter(x=>x==='current').length,0);
    h.failVersions(false);await h.poll();assert.equal(h.result.view.snapshot_id,'p1');h.failVersions(true);await h.refresh();assert.equal(h.result.view,undefined);
    h.failVersions(false);await h.poll();assert.equal(h.result.view.snapshot_id,'p1');h.mismatch();await h.refresh();assert.equal(h.result.view.snapshot_id,'p1');assert.equal(h.result.current.snapshot_id,'raced');assert.equal(h.result.lastDate,'2026-11-03');assert.ok(!h.calls.some(x=>x.startsWith('view:raced')));
    h.publish('p2');await h.poll();assert.equal(h.result.view.snapshot_id,'p2');assert.equal(h.result.lastDate,'2026-11-04');
  }finally{await h.close()}
});
test('ETF窗口失败下次轮询重试；旧连接迟到结果不覆盖新固定版本',async()=>{
  const h=harness();let release;try{h.failView(true);await h.start();assert.equal(h.result.view,undefined);h.failView(false);await h.poll();assert.equal(h.result.view.snapshot_id,'p1');
    release=h.hold();await h.select(60);h.publish('p2');await h.reconnect();release();await h.drain();assert.equal(h.result.view.snapshot_id,'p2');assert.equal(h.result.lastDate,'2026-11-04');
  }finally{release?.();await h.close()}
});

test('隐藏停止本地查询，显示后先查版本并复用同一张图',async()=>{
  const h=harness();try{
    await h.start();
    const chart = h.result.view;
    const count = h.calls.length;
    await h.show(false);
    assert.equal(h.timers.size,0);
    assert.equal(h.calls.length,count);
    await h.show(true);
    assert.deepEqual(h.calls.slice(count),['versions','current']);
    assert.equal(h.result.view,chart);
    await h.show(false);h.publish('p2');await h.show(true);
    assert.equal(h.result.view.snapshot_id,'p2');
    assert.equal(h.result.current.snapshot_id,'p2');
    assert.equal(h.timers.size,1);
  }finally{await h.close()}
});

test('离开停止轮询，回来重新核对同版本计划',async()=>{
  const h=harness();try{
    await h.start();await h.activate(false);assert.equal(h.timers.size,0);h.mismatch();
    await h.activate(true);assert.equal(h.result.current.snapshot_id,'raced');assert.equal(h.result.view.snapshot_id,'p1');
  }finally{await h.close()}
});

test('单只 ETF 补录后沿用原观察池，刷新共同日值和日期上限',async()=>{
  const h=harness();try{
    await h.start();h.append('new-daily');await h.poll();
    assert.equal(h.result.view.snapshot_id,'p1');assert.equal(h.result.view.input_version,'new-daily');
    assert.equal(h.result.lastDate,'2026-12-11');
    await h.poll();assert.equal(h.calls.filter(item=>item==='view:p1:20').length,2);
  }finally{await h.close()}
});
