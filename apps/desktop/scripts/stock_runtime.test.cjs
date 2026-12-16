const test = require('node:test');
const assert = require('node:assert/strict');
const { launchChrome } = require('../../../tools/stock_browser_runtime.cjs');
const { isBeijingDayK } = require('../../../tools/stock_exchange_read.cjs');

test('北市日 K 只接收首单参数和有效的补缺区间', () => {
  const base = 'https://www.bse.cn/companyEchartsController/getKLine/list/920234.do';
  const query = (begin,end) => new URL(base + '?begin=' + begin + '&end=' + end + '&type=dayKline&xxfcbj=2&callback=wolfBars');
  for (const dates of [[0,-1],[20261125,20261125],[20240229,20240301]]) {
    assert.ok(isBeijingDayK(query(...dates)));
  }
  for (const dates of [[0,20261125],[20261125,-1],[20260229,20260301],[20261126,20261125],['',''],[1,2]]) {
    assert.equal(isBeijingDayK(query(...dates)),false);
  }
  const url = query(20261125,20261125);
  for (const other of [url + '&end=20261125', url.href.replace('wolfBars','custom'), url.href.replace('www.bse.cn','example.invalid'),
    url.href.replace('dayKline','weekKline'), url.href.replace('920234','9202340')]) {
    assert.equal(isBeijingDayK(new URL(other)),false);
  }
});

test('采集只使用既有 Playwright 和带沙箱的 Chrome，可区分运行条件缺失', async () => {
  await assert.rejects(launchChrome(() => {throw Error('unavailable')}), /Playwright/);
  const browser = {chromium:{launch:async options=>{
    assert.deepEqual(options,{channel:'chrome',chromiumSandbox:true,headless:true});
    return 'ready';
  }}};
  assert.equal(await launchChrome(() => browser), 'ready');
  await assert.rejects(launchChrome(()=>({chromium:{launch:async()=>{throw Error('no browser')}}})), /Chrome/);
});
