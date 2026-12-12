// 托管入口拒绝环境覆盖。独立测试可沿用原有的本机模块绝对路径。
const { homedir } = require('node:os');
const { join, isAbsolute } = require('node:path');

async function launchChrome(load = require) {
  const location = process.env.WOLF_PLAYWRIGHT_MODULE ||
    join(homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
  let chromium;
  try {
    if (!isAbsolute(location)) throw Error();
    ({chromium} = load(location));
    if (typeof chromium?.launch !== 'function') throw Error();
  } catch {
    throw Error('Playwright unavailable');
  }
  try {
    return await chromium.launch({channel:'chrome', chromiumSandbox:true, headless:true});
  } catch {
    throw Error('Chrome unavailable');
  }
}

module.exports = { launchChrome };
