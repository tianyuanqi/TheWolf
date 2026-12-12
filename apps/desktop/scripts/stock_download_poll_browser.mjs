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
    ? route.fulfill({contentType:'text/html', body:'<main></main>'}) : route.abort());
  await page.goto(url);
  await page.addScriptTag({content:script});
  await page.evaluate(()=>{
    const stock = {id:'000001.SZ', code:'000001', market:'SZ', name:'模拟公司'};
    const base = {stock, enabled:true, plan_id:'visible-plan', materials:[{kind:'prices',state:'missing',period:'模拟区间'}]};
    window.downloads = 0;
    let readOnce = false;
    window.recoverStatus = false;
    window.recoverResearch = false;
    window.mount({id:stock.id, theme:'light', client:{
      async details(id, signal, token, plan) {
        if (token) {
          if (plan !== base.plan_id) throw Error('未使用页面已读的下载范围');
          window.downloads++; return {...base, request_id:token, job_active:true};
        }
        if (!readOnce) { readOnce = true; return base; }
        if (!window.recoverStatus) throw window.unavailable();
        return {...base, as_of:'2026-11-23', request_id:'complete', page_complete:false,
          materials:[{kind:'prices',state:'failed',coverage:'partial',count:1,period:'2026-11-24',note:'模拟归档连接中断'},
            {kind:'finance',state:'ready',coverage:'complete',count:1,period:'2026 年三季报'}],
          reason:'近期行情 · 目标收盘日 2026-11-24 已入库\n历史行情 · 待补 1 个交易日（2026-11-23）'};
      },
      async research() {
        if (window.downloads && !window.recoverResearch) throw window.unavailable();
        const bar = {start:'2026-11-24', end:'2026-11-24', open:'10', high:'11', low:'9', close:'10',
          volume:'1000', amount:'10000', change:null, change_pct:null, ma5:null, ma20:null, coverage:''};
        return {prices:{daily:window.downloads?[bar]:[], weekly:[], monthly:[], version:null, source:'隔离交易所报表',
          note:window.downloads?'已核实 1 天，待补 1 天（2026-11-23）':'上次的行情说明'},
          business:[], peers:null, finance:[], finance_gaps:[], issues:{}, valuation:{date:null, items:[]},
          filings:[{period:'2025', title:'模拟年报', url:'#report'}]};
      },
      async peerDownload() { return {enabled:false, active:false}; },
    }});
  });
  await page.getByText('上次的行情说明').waitFor();
  await page.getByRole('button', {name:'下载数据', exact:true}).click();
  await page.getByRole('button', {name:'重新读取', exact:true}).waitFor();
  assert.ok(await page.getByRole('heading', {name:'模拟公司'}).isVisible(), '状态读取失败时应保留股票详情');
  assert.ok(await page.getByText('上次的行情说明').isVisible(), '资料读取失败时应保留已展示内容');
  await page.evaluate(()=>{ window.recoverStatus = true; });
  const summary = page.getByText(/近期行情 · 目标收盘日 2026-11-24 已入库/);
  await summary.waitFor({timeout:10000});
  assert.match(await summary.innerText(),/\n历史行情 · 待补 1 个交易日/);
  await page.getByRole('button', {name:'重新读取详情', exact:true}).waitFor();
  await page.evaluate(()=>{ window.recoverResearch = true; });
  await page.getByText('已核实 1 天，待补 1 天（2026-11-23）').waitFor({timeout:10000});
  const header = await page.locator('.sq-market').innerText();
  assert.doesNotMatch(header, /个股资料截至 2026-11-23/);
  assert.match(header, /最近个股任务 2026-11-23/);
  await page.getByText('下载明细',{exact:true}).click();
  await page.getByText(/日行情 · 已保存 1 天，覆盖待补/).waitFor();
  await page.getByText(/模拟归档连接中断/).waitFor();
  assert.ok(await page.getByRole('img', {name:'不复权 K 线与成交量，方向键查看相邻交易日'}).isVisible());
  assert.equal(await page.getByRole('alert').count(), 0);
  assert.equal(await page.evaluate(()=>window.downloads), 1);
  console.log('通过：下载中短暂读取失败后恢复，单次提交；已核实的日 K 与待补日期同时可见。');
} finally { await browser.close(); }
