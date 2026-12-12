const test = require('node:test');
const assert = require('node:assert/strict');
const { launchChrome } = require('../../../tools/stock_browser_runtime.cjs');

test('采集只使用既有 Playwright 和带沙箱的 Chrome，可区分运行条件缺失', async () => {
  await assert.rejects(launchChrome(() => {throw Error('unavailable')}), /Playwright/);
  const browser = {chromium:{launch:async options=>{
    assert.deepEqual(options,{channel:'chrome',chromiumSandbox:true,headless:true});
    return 'ready';
  }}};
  assert.equal(await launchChrome(() => browser), 'ready');
  await assert.rejects(launchChrome(()=>({chromium:{launch:async()=>{throw Error('no browser')}}})), /Chrome/);
});
