/** 用正式接口校验器模拟本地连接。所有响应都来自内存，提交次数和请求号分别核对。 */
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";
import * as validators from "../../../contracts/generated/validators.mjs";

function clientModule(name, clock = setTimeout) {
  const source = readFileSync(new URL("../src/"+name+".ts", import.meta.url), "utf8");
  const js = ts.transpileModule(source, {compilerOptions:{target:ts.ScriptTarget.ES2022, module:ts.ModuleKind.CommonJS}});
  const module = {exports:{}};
  vm.runInNewContext(js.outputText,{
    module, exports:module.exports, TypeError, DOMException, AbortSignal, crypto:{randomUUID}, URLSearchParams,
    setTimeout:clock, clearTimeout,
    require:path=>{assert.equal(path,"../../../contracts/generated/validators.mjs");return validators;},
  });
  return module.exports;
}
const {StockClient, rejected} = clientModule("stockLookupClient", fn=>setTimeout(fn,0));
const {DataConsoleClient} = clientModule("dataConsoleClient");
const issue = (status=409,code="stock_store_unavailable") => Response.json({detail:{code,message:"隔离故障"}},{status});
const snapshot = id => Response.json({
  day:"2026-12-01",disk_bytes:null,disk_at:null,certificates:[],certificate_notice:"",legacy_used:0,assets:[],
  runs:id?[{id,title:"隔离任务",started:"2026-12-01T18:30:00+08:00",certificate:null,
    items:[{asset:"001234.SZ",name:"隔离公司",kind:"price",status:"current",dates:[],note:"",used:0}],
    used:0,active:false,retry:false,waiting:false}]:[],
});
function harness(receive) {
  const calls=[], controller=new AbortController();
  const connection = {
    signal:controller.signal,
    get closed(){return controller.signal.aborted;},
    async fetchBound(path, options) {
      const entry={method:options.method, id:options.headers["X-Wolf-Request-Id"],path};
      calls.push(entry);
      return receive(entry, calls.length);
    },
  };
  return {calls,connection,controller};
}

test("本地目录短时断线和存储繁忙后用原查询恢复，不提交任务",async()=>{
  const {connection,calls} = harness((_,n)=>{
    if (n===1) throw new TypeError("模拟断线");
    if (n===2) return issue();
    return Response.json({items:[],offset:0,total:0,catalog_count:0,complete:true,updated_at:null,issue:null});
  });
  const result = await new StockClient(connection).catalog("隔离",0,connection.signal);
  assert.equal(result.total,0);
  assert.deepEqual(calls.map(c=>c.method),["GET","GET","GET"]);
  assert.equal(new Set(calls.map(c=>c.path)).size,1);
});

test("服务持续不可用时限制重读次数",async()=>{
  const {connection,calls}=harness(()=>issue(503));
  await assert.rejects(new StockClient(connection).recent(connection.signal), e=>!rejected(e));
  assert.equal(calls.length,3);
});

for(const [label,reply] of [
  ["明确业务拒绝",()=>issue(403,"stock_disabled")],
  ["格式校验失败",()=>Response.json({items:"未知"})],
  ["实例不匹配",()=>{throw new Error("本地服务已变化");}],
]) test(label+"不重发列表请求", async()=>{
  const {connection,calls}=harness(reply);
  await assert.rejects(new StockClient(connection).favorites(connection.signal));
  assert.equal(calls.length,1);
});

test("更换搜索或断开连接会立即取消待重读任务",async()=>{
  for(const disconnect of [false,true]) {
    const {connection,calls,controller} = harness(()=>issue());
    const search = new AbortController();
    const {StockClient: Waiting} = clientModule("stockLookupClient", fn=>{
      queueMicrotask(()=>(disconnect?controller:search).abort());
      return setTimeout(fn,2000);
    });
    await assert.rejects(new Waiting(connection).catalog("旧",0,search.signal),{name:"AbortError"});
    assert.equal(calls.length,1);
  }
});

test("ETF 提交只发一次，存储故障与服务异常都不能作为明确拒绝",async()=>{
  for(const status of [409,503]){
    const {connection,calls}=harness(()=>issue(status));
    const token=randomUUID();
    await assert.rejects(new StockClient(connection).etfDownload("510300.SH",token), e=>!rejected(e));
    assert.deepEqual(calls,[{method:"POST",id:token,path:"/api/stocks/510300.SH/etf-download"}]);
  }
});

test("控制台回执不明确时只读核对，只有原编号可确认",async()=>{
  let accepted;
  const {connection,calls}=harness(entry=>{
    if(entry.method==="GET")return snapshot(accepted);
    accepted=entry.id;
    return issue();
  });
  const result=await new DataConsoleClient(connection).start({retry:randomUUID()});
  assert.equal(result.id,accepted);
  assert.deepEqual(calls.map(c=>c.method),["POST","GET"]);
});

test("控制台未查到回执时手动重试沿用同一单号，迟到的匹配回执解除占用",async()=>{
  let current;
  const {connection,calls}=harness(entry=>{
    if(entry.method==="GET")return snapshot(current);
    return issue(503);
  });
  const intent={retry:randomUUID()};
  for(let i=0;i<2;i++) await assert.rejects(new DataConsoleClient(connection).start(intent));
  assert.deepEqual(calls.map(c=>c.method),["POST","GET","POST","GET"]);
  assert.equal(calls[0].id,calls[2].id);
  current=calls[0].id;
  const client=new DataConsoleClient(connection);
  await client.read(connection.signal);
  await assert.rejects(client.start(intent));
  assert.notEqual(calls[5].id,current);
  assert.equal(calls.length,7);
});
