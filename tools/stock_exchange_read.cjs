// Use ordinary Chrome on the exchange's own site. No persistent profile, background quotes or bulk search.
const { launchChrome } = require('./stock_browser_runtime.cjs');
const {beforeSend, httpFailure, fail} = require('./stock_browser_meter.cjs');

/** 北交所首单使用图表默认区间。补缺只允许严格的起止交易日期格式和固定日 K 参数。 */
function isBeijingDayK(url) {
  const params = url.searchParams;
  if (url.origin !== 'https://www.bse.cn' || !/^\/companyEchartsController\/getKLine\/list\/\d{6}\.do$/.test(url.pathname) ||
      params.size !== 5 || params.get('type') !== 'dayKline' || params.get('xxfcbj') !== '2' ||
      params.get('callback') !== 'wolfBars') return false;
  const begin = params.get('begin'), end = params.get('end');
  if (begin === '0' && end === '-1') return true;
  const validDay = value => {
    if (!/^20\d{6}$/.test(value)) return false;
    const iso = value.slice(0,4) + '-' + value.slice(4,6) + '-' + value.slice(6);
    const day = new Date(iso);
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0,10) === iso;
  };
  return validDay(begin) && validDay(end) && begin <= end;
}

async function readShanghai(page, address, limit) {
  const client = await page.context().newCDPSession(page);
  await client.send('Fetch.enable', {patterns: [
    {urlPattern: '*', requestStage: 'Request'}, {urlPattern: address, requestStage: 'Response'},
  ]});
  let timer;
  try {
    return await new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(Error('document timeout')), 35000);
      client.on('Fetch.requestPaused', async event => {
        const {requestId, request, responseStatusCode, responseHeaders = []} = event;
        try {
          if (request.url !== address || request.method !== 'GET') {
            await client.send('Fetch.failRequest', {requestId, errorReason: 'BlockedByClient'});
            return;
          }
          if (responseStatusCode >= 300) {
            await client.send('Fetch.failRequest', {requestId, errorReason: 'Aborted'});
            reject(httpFailure(responseStatusCode, responseHeaders.find(h=>h.name.toLowerCase()==='retry-after')?.value));
            return;
          }
          const isPdf = responseHeaders.some(h => h.name.toLowerCase() === 'content-type' && /^application\/pdf\b/i.test(h.value));
          if (responseStatusCode !== 200 || !isPdf) {
            if (responseStatusCode === undefined) beforeSend();
            await client.send('Fetch.continueRequest', {requestId});
            return;
          }
          // Read the original response once, before Chrome hands it to its built-in PDF viewer.
          const {stream} = await client.send('Fetch.takeResponseBodyAsStream', {requestId});
          const chunks = [];
          let size = 0;
          try {
            while (true) {
              const part = await client.send('IO.read', {handle: stream, size: 65536});
              const chunk = Buffer.from(part.data, part.base64Encoded ? 'base64' : 'utf8');
              size += chunk.length;
              if (size > limit) throw Error('oversized response');
              chunks.push(chunk);
              if (part.eof) break;
            }
          } finally {
            await client.send('IO.close', {handle: stream});
            await client.send('Fetch.failRequest', {requestId, errorReason: 'Aborted'});
          }
          resolve(Buffer.concat(chunks));
        } catch (error) { reject(error); }
      });
      page.goto(address, {waitUntil: 'commit', timeout: 20000}).catch(error => {
        if (!error.message.includes('net::ERR_ABORTED')) reject(error);
      });
    });
  } finally { clearTimeout(timer); await client.detach(); }
}
async function readReport(address, limit) {
  const url = new URL(address);
  const origin = 'https://www.bse.cn';
  const landing = origin + '/about_neeq/legal_disclaimer.html';
  const allowed = ['/disclosureInfoController/companyAnnouncement.do', '/service/code_mapping.html'];
  const sse = url.origin === 'https://static.sse.com.cn' && !url.search &&
    /^\/disclosure\/listedinfo\/announcement\/[\w./-]+\.pdf$/i.test(url.pathname);
  const bars = isBeijingDayK(url);
  const capital = url.origin === origin && url.pathname === '/nqxxController/nqxxInfo.do' &&
    url.searchParams.size === 3 && /^\d{6}$/.test(url.searchParams.get('xxzqdm')) &&
    url.searchParams.get('xxfcbj[]') === '2' && url.searchParams.get('callback') === 'wolfInfo';
  const bse = url.origin === origin && (bars || capital || allowed.includes(url.pathname) ||
    /^\/disclosure\/20\d{2}\/20\d{2}-\d{2}-\d{2}\/[\w-]+\.pdf$/i.test(url.pathname));
  if ((!sse && !bse) || url.username || url.password || url.hash ||
      !Number.isSafeInteger(limit) || limit < 1 || limit > 32 * 1024 * 1024) throw Error('invalid request');
  const browser = await launchChrome();
  try {
    const target = capital ? origin + url.pathname + '?callback=wolfInfo' : address;
    const form = capital ? new URLSearchParams({'xxzqdm':url.searchParams.get('xxzqdm'),'xxfcbj[]':'2'}).toString() : null;
    const page = await browser.newPage({serviceWorkers: 'block'});
    if (sse) {
      return await readShanghai(page, address, limit);
    } else {
      await page.route('**/*', route => {
        const request = route.request();
        const entry = request.resourceType() === 'document' && request.url() === landing && request.method() === 'GET';
        const data = request.resourceType() === 'fetch' && request.url() === target &&
          (form ? request.method() === 'POST' && request.postData() === form : request.method() === 'GET');
        if (!entry && !data) return route.abort();
        beforeSend();
        return route.continue();
      });
      const entry = await page.goto(landing, {waitUntil: 'domcontentloaded', timeout: 15000});
      if (!entry?.ok() || page.url() !== landing) throw httpFailure(entry?.status() || 503, entry?.headers()['retry-after']);
    }
    const data = await page.evaluate(async ({target, form, limit}) => {
      const response = await fetch(target, {redirect: 'error', signal: AbortSignal.timeout(35000),
        ...(form ? {method:'POST', body:new URLSearchParams(form)} : {})});
      if (!response.ok) return {status: response.status, retry: response.headers.get('retry-after')};
      const reader = response.body.getReader();
      const chunks = [];
      let size = 0;
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > limit) { await reader.cancel(); throw Error('oversized response'); }
        chunks.push(value);
      }
      const content = await new Promise((resolve, reject) => {
        const file = new FileReader();
        file.onload = () => resolve(file.result.split(',')[1]);
        file.onerror = reject;
        file.readAsDataURL(new Blob(chunks));
      });
      return {content};
    }, {target, form, limit});
    if (data.status) throw httpFailure(data.status, data.retry);
    return Buffer.from(data.content, 'base64');
  } finally { await browser.close(); }
}

module.exports = {isBeijingDayK};

if (require.main === module) {
  readReport(process.argv[2], Number(process.argv[3]))
    .then(bytes => process.stdout.write(bytes))
    .catch(fail);
}
