// 单次手动操作只打开指定 F10 文档，其他请求均不属于本次采集。
const {beforeSend, httpFailure, fail} = require('./stock_browser_meter.cjs');
const {join} = require('node:path');
const {homedir} = require('node:os');

async function read(address, limit) {
  const url = new URL(address);
  const routes = {market_value:'quote', change_rate_5_days:'iwencai', pe_ttm:'quote',
    operating_income_total:'finance', parent_holder_net_profit:'finance', index_weighted_avg_roe:'finance'};
  const q = url.searchParams;
  const document = !url.search && (/^\/[0-9]{6}\/(field|event)\.html$/.test(url.pathname) ||
    /^\/mobile\/[0-9]{6}\/fieldn\.html$/.test(url.pathname));
  const metric = url.pathname === '/basicapi/index/industry/detail' && q.size === 3 &&
    /^\d{6}$/.test(q.get('code')) && Object.hasOwn(routes,q.get('index')) && routes[q.get('index')] === q.get('source');
  if(url.origin !== 'https://basic.10jqka.com.cn' || url.username || url.password || url.hash ||
    !(document || metric) || !Number.isSafeInteger(limit) || limit<=0 || limit>8*1024*1024) throw Error('invalid address');
  const {chromium}=require(process.env.WOLF_PLAYWRIGHT_MODULE ||
    join(homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
  const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true,headless:true});
  try {
    const page=await browser.newPage({javaScriptEnabled:false,serviceWorkers:'block'});
    await page.route('**/*',route=>{
      const req=route.request();
      if (req.method()!=='GET' || req.resourceType()!=='document' || req.url()!==address) return route.abort();
      beforeSend();
      return route.continue();
    });
    const res=await page.goto(address,{waitUntil:'domcontentloaded',timeout:25000});
    if(res?.status()!==200 || res.url()!==address) throw httpFailure(res?.status()??0, res?.headers()['retry-after']);
    const bytes=await res.body();
    if(!bytes.length || bytes.length>limit) throw Error('invalid size');
    return bytes;
  } finally { await browser.close(); }
}

read(process.argv[2],Number(process.argv[3])).then(bytes=>process.stdout.write(bytes)).catch(fail);
