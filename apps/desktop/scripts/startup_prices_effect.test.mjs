/** 新发布的固定版本与读取失败恢复；不启动采集，真实观察身份另用SQL夹具核对。 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {delimiter} from 'node:path';
import {harness, IDS} from './overview_hook.harness.mjs';
async function verify(oldVersion,newVersion){
 const h=harness();h.priceVersions.set(IDS[0],oldVersion);try{
  await h.start();assert.equal(h.view.rows[IDS[0]].snapshot.snapshot_id,oldVersion);
  const before=h.calls.length;await h.poll();assert.equal(h.calls.length,before);
  const fail=h.hold('overview',IDS[0]);h.priceVersions.set(IDS[0],newVersion);await h.poll();fail.reject(Error('transient read'));await h.drain();
  assert.equal(h.view.rows[IDS[0]].snapshot,undefined);
  assert.equal(h.view.rows[IDS[0]].performance,undefined);
  assert.ok(h.view.rows[IDS[1]].snapshot);
  const count=h.calls.length;await h.drain();assert.equal(h.calls.length,count,'不得无间隔重试');
  await h.poll();assert.equal(h.view.rows[IDS[0]].snapshot.snapshot_id,newVersion);assert.ok(!h.view.rows[IDS[0]].stale);
  const complete=h.calls.length;await h.poll();assert.equal(h.calls.length,complete);
 }finally{await h.close()}
}
test('新发布概况读取失败清空该行，下一间隔固定同版本恢复且停止重复读取',()=>verify('old','new'));
test('手动检查只读版本，来源身份不变时不重绘，换库或换首次观察时撤下旧概况',async()=>{
 for (const field of ['store','first']) {
  const h=harness();
  try {
   await h.start();
   const calls=h.calls.length, checks=h.checks, first=h.view.rows[IDS[0]].snapshot;
   h.view.reload(); await h.drain();
   assert.equal(h.checks,checks+1);
   assert.equal(h.calls.length,calls);
   assert.equal(h.view.rows[IDS[0]].snapshot,first);
   const hold=h.hold('overview',IDS[0]);
   h.extras[field]='next';
   h.view.reload();await h.drain();
   assert.equal(h.view.rows[IDS[0]]?.snapshot,undefined);
   hold.reject(Error('transient read'));await h.drain();
   assert.equal(h.view.rows[IDS[0]]?.snapshot,undefined);
   await h.poll();
   assert.ok(h.view.rows[IDS[0]]?.snapshot);
   assert.equal(h.pending,1);
  } finally {await h.close()}
 }
});
test('相同发布和首次观察重新读取失败时保留该版本数值',async()=>{
 const h=harness();
 try {
  await h.start();
  const original=h.view.rows[IDS[0]].snapshot;
  const fail=h.hold('overview',IDS[0]);
  await h.change({refreshToken:1});
  fail.reject(Error('transient read'));await h.drain();
  assert.equal(h.view.rows[IDS[0]].snapshot,original);
  assert.equal(h.view.rows[IDS[0]].stale,true);
 } finally {await h.close()}
});
test('真实SQL存储首次/后续观察保持身份，新发布版本读取故障可恢复',async()=>{
 const python=fileURLToPath(new URL('../../../python/.venv/bin/python',import.meta.url));
 const fixture=fileURLToPath(new URL('../../../python/tests/startup_observation_fixture.py',import.meta.url));
 const paths=['../../../python/src','../../../python/tests'].map(p=>fileURLToPath(new URL(p,import.meta.url))).join(delimiter);
 const cases=JSON.parse(execFileSync(python,['-B',fixture],{encoding:'utf8',env:{...process.env,PYTHONPATH:paths,PYTHONDONTWRITEBYTECODE:'1'}}));
 for(const item of Object.values(cases)){assert.equal(item.current.snapshot_id,item.status.snapshot_id);assert.notEqual(item.current.observation_id,item.status.observation_id);assert.equal(item.status.result,'unchanged')}
 await verify(cases.old.current.snapshot_id,cases.new.current.snapshot_id);
});
