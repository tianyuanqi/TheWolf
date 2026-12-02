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
    const base = {stock, enabled:true, materials:[{kind:'prices',state:'missing',period:'模拟区间'}]};
    window.downloads = 0;
    window.recoverStatus = false;
    window.recoverResearch = false;
    window.mount({id:stock.id, theme:'light', client:{
      async details(id, signal, token) {
        if (token) { window.downloads++; return {...base, request_id:token, job_active:true}; }
        if (!window.downloads) return base;
        if (!window.recoverStatus) throw window.unavailable();
        return {...base, request_id:'complete', page_complete:true, reason:'模拟下载结束'};
      },
      async research() {
        if (window.downloads && !window.recoverResearch) throw window.unavailable();
        return {prices:{daily:[], weekly:[], monthly:[], note:window.downloads?'更新后的行情说明':'上次的行情说明'},
          business:[], peers:null, finance:[], finance_gaps:[], issues:{}, valuation:{date:null},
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
  await page.getByText('模拟下载结束').waitFor({timeout:10000});
  await page.getByRole('button', {name:'重新读取详情', exact:true}).waitFor();
  await page.evaluate(()=>{ window.recoverResearch = true; });
  await page.getByText('更新后的行情说明').waitFor({timeout:10000});
  assert.equal(await page.getByRole('alert').count(), 0);
  assert.equal(await page.evaluate(()=>window.downloads), 1);
  console.log('通过：下载后短暂读取失败保留详情，状态和资料分别自动恢复，只提交一次下载。');
} finally { await browser.close(); }
