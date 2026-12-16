/** 页面只观察已保存版本；采集调度与额度仍在后端，禁止页面触发金融更新。 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {harness, IDS} from './overview_hook.harness.mjs';
test('量额握手瞬时失败不立即重试，间隔版本复核后恢复',async()=>{
 const h=harness();h.failConnections(1);try{await h.start();assert.equal(h.view.detail.activity,undefined);assert.match(h.view.connectionNotice,/offline/);
  const count=h.calls.length;await h.drain();assert.equal(h.calls.length,count);await h.poll();assert.ok(h.view.detail.activity);assert.equal(h.view.connectionNotice,undefined);
 }finally{await h.close()}
});
test('范围读取失败后间隔恢复；版本拒绝停止旧展示，断开后迟到连接关闭',async()=>{
 const h=harness();try{await h.start();const failure=h.hold('quantity',IDS[1]);await h.select(IDS[1]);failure.reject(Error('unavailable'));await h.drain();
  assert.equal(h.view.detail.activity,undefined);assert.match(h.view.detail.activityError,/unavailable/);await h.poll();assert.ok(h.view.detail.activity);
  h.failVersions(true);await h.poll();assert.equal(h.view.detail.price,undefined);assert.equal(h.view.detail.activity,undefined);assert.equal(Object.keys(h.view.rows).length,0);
  h.failVersions(false);await h.poll();assert.ok(h.view.detail.activity);
  const late=h.holdConnection();await h.reconnect();await h.change({connection:undefined});late.resolve();await h.drain();assert.equal(h.view.detail.price,undefined);
 }finally{await h.close()}
});

// 运行时使用固定发布版本。价格按首次观察读，量额另按绑定的价格版本或三市日期读。
for (const [field, title] of [
  ["etf","ETF 新发布"],["unlisted","未在概况展示的指数"],["pair","已隐藏的两市合计"],["observation","同一价格快照的新取得记录"]
]) test(title+"的变化不清空总览或重复读取图表", async()=>{
  const h=harness();
  try {
    await h.start();
    const price=h.view.detail.price, quantity=h.view.detail.activity, n=h.calls.length;
    h.extras[field]="changed";
    await h.poll();
    assert.equal(h.checks,2);
    assert.equal(h.calls.length,n);
    assert.equal(h.view.detail.price,price);
    assert.equal(h.view.detail.activity,quantity);
    assert.equal(h.view.busy,false);
  } finally { await h.close(); }
});

for (const [field, title] of [["store","数据根"],["first","首次价格观察"],["anchor","三市成交额日期"]])
test(title+"改变时必须重新核对发布和绑定",async()=>{
  const h=harness();
  try {
    await h.start();
    const previous=h.view.priceClient, n=h.calls.length;
    h.extras[field]="changed";
    await h.poll();
    assert.ok(h.calls.length>n);
    assert.ok(previous.closed);
    assert.notEqual(h.view.priceClient,previous);
    const next=h.calls.length;
    await h.poll();
    assert.equal(h.calls.length,next);
  } finally { await h.close(); }
});

test("量额独立修订只更新当前副图，未选指数在选中时直接使用最新绑定",async()=>{
  const h=harness();
  try {
    await h.start();
    const n=h.calls.length, client=h.view.priceClient, price=h.view.rows[IDS[0]].snapshot;
    h.quantityVersions.set(IDS[1],"new-other");
    await h.poll();
    assert.equal(h.calls.length,n);
    assert.equal(h.view.detail.activity.publication,"a1");
    h.quantityVersions.set(IDS[0],"new-visible");
    await h.poll();
    assert.equal(h.view.priceClient,client);
    assert.equal(h.view.rows[IDS[0]].snapshot,price);
    assert.equal(h.calls.filter(c=>c.kind==="overview").length,4);
    assert.equal(h.view.detail.activity.publication,"new-visible");
    await h.select(IDS[1]);
    assert.equal(h.view.detail.activity.publication,"new-other");
    assert.deepEqual(h.calls.filter(c=>c.kind==="quantity").map(c=>c.id),[IDS[0],IDS[0],IDS[1]]);
    h.quantityVersions.set(IDS[1],null);
    await h.poll();
    assert.equal(h.view.detail.activity,undefined);
    assert.equal(h.view.detail.price.publication,"p1");
    assert.equal(h.view.busy,false);
  } finally { await h.close(); }
});

test("持续浏览超过五分钟仍只检查版本，最新价格发布后更新一次",async()=>{
  const h=harness();
  try {
    await h.start();
    const count=h.calls.length;
    for(let i=0;i<12;i++) await h.poll();
    assert.equal(h.checks,13);
    assert.equal(h.calls.length,count);
    assert.equal(h.pending,1);
    h.priceVersions.set(IDS[0],"late");
    await h.poll();
    assert.equal(h.view.detail.price.publication,"late");
    assert.equal(h.view.rows[IDS[0]].snapshot.snapshot_id,"late");
    const loaded=h.calls.length;
    await h.poll();
    assert.equal(h.calls.length,loaded);
  } finally { await h.close(); }
});

test("后台页到期后暂停读取，回到前台只复核一次并取得最新发布",async()=>{
  const h=harness();
  try {
    await h.start();
    await h.visibility(true);
    h.priceVersions.set(IDS[0],"skipped");
    await h.poll();
    assert.equal(h.checks,1);
    assert.equal(h.pending,1);
    assert.equal(h.view.detail.price.publication,"p1");
    h.priceVersions.set(IDS[0],"current");
    await h.visibility(false);
    await h.visibility(false);
    assert.equal(h.checks,3);
    assert.equal(h.view.detail.price.publication,"current");
    assert.equal(h.pending,1);
    await h.visibility(true);
    await h.poll();
    assert.equal(h.pending,1);
  } finally { await h.close(); }
});

test("启动身份未知或连接未就绪时不读取，不发起采集",async()=>{
  const h=harness();
  try {
    await h.change({connection:undefined});
    assert.equal(h.checks,0);
    assert.equal(h.pending,0);
    assert.deepEqual(h.calls,[]);
  } finally { await h.close(); }
});

test("标签未恢复时的失败重读随卸载取消",async()=>{
  const h=harness();
  try {
    await h.visibility(true);
    h.failVersions(true);
    await h.start();
    await h.poll();
    assert.equal(h.checks,1);
    assert.equal(h.pending,1);
    assert.deepEqual(h.calls,[]);
  } finally { await h.close(); }
  await h.visibility(false);
  assert.equal(h.checks,1);
});

for(const failed of [false,true]) test("旧连接的版本检查迟到"+(failed?"失败":"成功")+"均不影响新连接",async()=>{
  const h=harness();
  try {
    await h.start();
    h.priceVersions.set(IDS[0],"old");
    const late=h.holdVersions();
    await h.poll();
    h.priceVersions.set(IDS[0],"new");
    await h.reconnect();
    const n=h.calls.length;
    if(failed) late.reject(Error("cancelled")); else late.resolve();
    await h.drain();
    assert.equal(h.view.detail.price.publication,"new");
    assert.equal(h.view.connectionNotice,undefined);
    assert.equal(h.pending,1);
    assert.equal(h.calls.length,n);
  } finally { await h.close(); }
});
