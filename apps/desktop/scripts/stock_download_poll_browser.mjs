/** 在浏览器里回放下载期间本地读取失败，所有业务请求只走内存。 */
import assert from 'node:assert/strict';
import {fileURLToPath, pathToFileURL} from 'node:url';
import path from 'node:path';
import {build} from 'vite';
import react from '@vitejs/plugin-react';

const root = fileURLToPath(new URL('../', import.meta.url));
const entry = path.join(root, 'scripts/stock-poll-fixture.js');
const fixture = `
  import {createElement} from 'react';
  import {createRoot} from 'react-dom/client';
  import {StockMaterials} from '../src/StockMaterials';
  import {StockApiError} from '../src/stockLookupClient';
  window.unavailable = () => new StockApiError('stock_store_unavailable', '本地资料库暂不可用');
  window.mount = props => createRoot(document.querySelector('main')).render(createElement(StockMaterials, props));
`;
const bundle = await build({root, configFile:false, logLevel:'error', plugins:[react(), {
  name:'stock-poll-fixture', resolveId:id=>id===entry ? entry : null, load:id=>id===entry ? fixture : null,
}], define:{'process.env.NODE_ENV':'"production"'}, build:{write:false, lib:{entry, formats:['iife'], name:'StockPoll', cssFileName:'fixture'}}});
const script = [bundle].flat().flatMap(result=>result.output).find(item=>item.type==='chunk').code;
const {chromium} = await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE, 'index.mjs')).href);
const browser = await chromium.launch({executablePath:process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox:true});
try {
  const page = await browser.newPage();
  const url = 'http://127.0.0.1:5173/stock-poll-fixture';
  await page.route('**/*', route=>route.request().url()===url
    ? route.fulfill({contentType:'text/html', body:'<header id="sk-top-action"></header><main style="width:780px"></main><style>.sk-price-chart{height:260px;width:700px}</style>'}) : route.abort());
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.setDefaultTimeout(10000);
  await page.goto(url);
  await page.addScriptTag({content:script});
  await page.evaluate(()=>{
    const stock = {id:'000001.SZ', code:'000001', market:'SZ', name:'模拟公司'};
    const base = {stock, enabled:true, plan_id:'visible-plan', materials:[{kind:'prices',state:'missing',period:'模拟区间'}]};
    window.downloads = 0;
    window.tokens = [];
    window.lookups = 0;
    window.failures = {details:0, research:0};
    let readOnce = false;
    window.recoverStatus = false;
    window.recoverResearch = false;
    window.mount({id:stock.id, theme:'light', client:{
      async details(id, signal, token, plan) {
        if (token) {
          if (plan !== base.plan_id) throw Error('未使用页面已读的下载范围');
          window.downloads++;
          window.tokens.push(token);
          if (window.downloads > 1) throw window.unavailable();
          return {...base, request_id:token, job_active:true};
        }
        if (!readOnce) { readOnce = true; return base; }
        if (!window.recoverStatus) {window.failures.details++;throw window.unavailable();}
        window.lookups++;
        return {...base, as_of:'2026-11-23', request_id:window.tokens.length > 2 ? window.tokens.at(-1) : 'complete', page_complete:false,
          materials:[{kind:'prices',state:'failed',coverage:'partial',count:1,period:'2026-11-24',note:'模拟归档连接中断'},
            {kind:'finance',state:'ready',coverage:'partial',count:3,period:'2026 年三季报',
              note:'1 项指标待补（同一报告期的同一指标计一次）\n基本每股收益（单季） · 2026 年三季度 · 股本变动记录不一致'},
            {kind:'annual',state:'ready',coverage:'complete',count:1,period:'2025-12-31',note:'已保存 F10 收入分项'}],
          reason:'近期行情 · 目标收盘日 2026-11-24 已入库\n历史行情 · 待补 1 个交易日（2026-11-23）'};
      },
      async research() {
        if (window.downloads && !window.recoverResearch) {window.failures.research++;throw window.unavailable();}
        const bar = {start:'2026-11-24', end:'2026-11-24', open:'10', high:'11', low:'9', close:'10',
          volume:'1000', amount:'10000', change:null, change_pct:null, ma5:null, ma20:null, coverage:''};
        return {prices:{daily:window.downloads?[bar]:[{...bar,start:'2026-11-20',end:'2026-11-20',close:'9.75'}], weekly:[], monthly:[], version:null, source:'隔离交易所报表',
          note:window.downloads?'已核实 1 天，待补 1 天（2026-11-23）':'上次的行情说明'},
          business:[], peers:null, finance:[], finance_gaps:[], issues:{}, valuation:{date:null, items:[]},
          filings:[{period:'2025', title:'模拟年报', url:'#report'}]};
      },
      async peerDownload() { return {enabled:false, active:false}; },
    }});
  });
  const quote=page.locator(".sk-quote-main strong");
  await quote.filter({hasText:"9.75"}).waitFor();
  await page.locator('#sk-top-action button').click();
  await page.locator('#sk-download-action').click();
  await page.waitForFunction(()=>window.failures.details && window.failures.research);
  assert.equal(await page.locator('#sk-download-action').isDisabled(),true);
  assert.equal(await page.getByRole('heading', {name:'模拟公司'}).isVisible(),true);
  assert.equal(await quote.innerText(),'9.75');
  assert.equal(await page.getByText(/读取失败|重新读取|上次的行情说明|模拟归档连接中断/).count(),0);
  // 在后台任务尚未完成时隐藏标签页。跨过一次重试窗口，再回来只读最新状态。
  const hiddenFailures = await page.evaluate(()=>{
    Object.defineProperty(document, "hidden", {configurable:true, value:true});
    document.dispatchEvent(new Event("visibilitychange"));
    window.recoverStatus = true;
    return {...window.failures};
  });
  await page.waitForTimeout(2200);
  assert.deepEqual(await page.evaluate(()=>window.failures),hiddenFailures);
  assert.equal(await page.evaluate(()=>window.lookups),0);
  await page.evaluate(()=>{
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.locator('#sk-download-action:enabled').waitFor();
  assert.equal(await quote.innerText(),'9.75', '行情读取还未恢复时保留原有报价');
  assert.match(await page.locator(".sk-quote-date").innerText(),/2026-11-20/);
  await page.evaluate(()=>{ window.recoverResearch = true; });
  await quote.filter({hasText:"10.00"}).waitFor();
  assert.match(await page.locator(".sk-quote-date").innerText(),/2026-11-24/);
  assert.doesNotMatch(await page.locator('.sk-identity').innerText(),/2026-11-23/);
  const details = page.locator('#sk-download-message');
  const toggle = details.locator('summary');
  assert.equal(await details.getByText('模拟归档连接中断').isVisible(),false);
  await toggle.click();
  await details.getByText('日行情 · 未完成').waitFor();
  await details.getByText('已保存 1 个交易日').waitFor();
  await details.getByText('模拟归档连接中断').waitFor();
  await details.getByText(/历史行情 · 待补 1 个交易日（2026-11-23）/).waitFor();
  const pending = details.locator('li[data-pending="true"]');
  assert.equal(await pending.count(),2);
  await pending.getByText('财务资料 · 部分待补').waitFor();
  await pending.getByText('已保存 3 期').waitFor();
  await pending.getByText(/1 项指标待补/).waitFor();
  await pending.getByText('基本每股收益（单季） · 2026 年三季度 · 股本变动记录不一致').waitFor();
  await details.locator('li[data-pending="false"]').getByText('年报 · 已就绪').waitFor();
  await toggle.click();
  assert.equal(await details.getByText('模拟归档连接中断').isVisible(),false);
  assert.ok(await page.getByRole('img', {name:'不复权 K 线与成交量，方向键查看相邻交易日'}).isVisible());
  assert.deepEqual(errors,[]);
  assert.equal(await page.getByRole('alert').count(), 0);
  assert.equal(await page.evaluate(()=>window.downloads), 1);
  for (const count of [2,3,4]) {
    await page.locator('#sk-download-action').click();
    await page.waitForFunction(n => window.lookups >= n, count);
    assert.equal(await page.evaluate(()=>window.downloads),count);
  }
  const submitted = await page.evaluate(()=>window.tokens);
  assert.notEqual(submitted[0], submitted[1]);
  assert.equal(submitted[1], submitted[2], '提交不明且读不到原单时，手动重试沿用原单号');
  assert.notEqual(submitted[2], submitted[3], '确认原单已完成后下次手动更新必须换号');
  assert.deepEqual(errors,[]);
  console.log('通过：下载期间单次提交，读数恢复后自动换到新收盘。展开下载明细可见各项状态、缺日、缺失指标与原因。');

  // 一单内分三次取得当日资料。模拟旧日仍在后台补齐，直到最后一步才结束任务。
  await page.goto(url);
  await page.addScriptTag({content:script});
  await page.evaluate(()=>{
    const stock = {id:'001234.SZ', code:'001234', market:'SZ', name:'合成公司'};
    window.phase = 0;
    window.submitted = 0;
    window.mount({id:stock.id, theme:'light', client:{
      async details(id, signal, token) {
        if (token) { window.submitted++; window.phase=1; }
        const n=window.phase;
        const material=(kind,ready)=>({kind, period:'合成区间', count:ready?1:0,
          state:ready?'ready':n?'downloading':'missing'});
        return {stock, enabled:true, plan_id:'synthetic', request_id:n?'one-job':null, job_active:!!n && n<4,
          materials:[{...material('prices',n===4),count:n?3:0},material('capital',n>=2),material('finance',n>=3)]};
      },
      async peerDownload() { return {enabled:false,active:false}; },
      async research() {
        const bar = {start:'2026-12-01',end:'2026-12-01',close:'10',open:'10',high:'11',low:'9',volume:'1000',
          amount:'10000',change:null,change_pct:null,ma5:null,ma20:null,coverage:''};
        const n=window.phase;
        return {prices:{daily:n?[bar]:[],weekly:[],monthly:[],source:'合成报表',version:n===4?'done':null},
          business:[], peers:null, finance:[], finance_gaps:[], issues:{}, filings:[],
          valuation:{date:n?bar.end:null,cap:n>=2?'3000000000':null,items:n>=3?[{key:'pe',value:'30',base:'100000000'}]:[]}};
      }
    }});
  });
  await page.locator('#sk-download-action').click();
  await quote.filter({hasText:'10.00'}).waitFor();
  const facts=page.locator('.sk-quote-facts dd');
  assert.equal(await facts.first().innerText(),'—');
  await page.evaluate(()=>{window.phase=2;});
  await facts.first().filter({hasText:'30.00 亿元'}).waitFor();
  assert.equal(await facts.last().innerText(),'—');
  await page.evaluate(()=>{window.phase=3;});
  await facts.last().filter({hasText:'30.00 倍'}).waitFor();
  assert.equal(await page.locator('#sk-valuation .sk-valuation-item strong').first().innerText(),'30.00');
  await page.locator('#sk-top-action button').click();
  assert.equal(await page.locator('#sk-download-action').isDisabled(),true);
  await page.evaluate(()=>{window.phase=4;});
  await page.locator('#sk-download-action:enabled').waitFor();
  assert.equal(await page.evaluate(()=>window.submitted),1);
  assert.equal(await page.getByRole('alert').count(),0);
  assert.deepEqual(errors,[]);
  console.log('隔离下载只提交一次。历史补齐前已依次显示当日收盘价、总市值与 PE。');
} finally { await browser.close(); }
