/** 由 test_hot_reload 在临时副本运行。只修改合成库对应的前端源码。 */
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { readFile, realpath, writeFile } from 'node:fs/promises';
import { request } from 'node:http';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const src = await realpath(fileURLToPath(new URL('../src/', import.meta.url)));
assert.match(src, /^\/private\/tmp\/wolf-b1-life-[^/]+\/repo\/apps\/desktop\/src$/);
const origin = process.argv[2];
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);

// Vite 的连通性探测也要遵守宿主的精确同源与禁止转发要求。
async function rejectedUpgrade(headers) {
  await new Promise((resolve, reject) => {
    const probe = request(origin, { headers: {
      Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13',
      'Sec-WebSocket-Key': randomBytes(16).toString('base64'), 'Sec-WebSocket-Protocol': 'vite-ping', ...headers,
    } });
    probe.setTimeout(3000, () => probe.destroy(new Error('热更新连接检查超时')));
    probe.once('upgrade', (_, socket) => { socket.destroy(); reject(new Error('无效来源不应建立热更新连接')); });
    probe.once('response', reply => { reply.resume(); reply.statusCode === 403 ? resolve() : reject(new Error('未拒绝升级请求')); });
    probe.once('error', error => error.code === 'ECONNRESET' ? resolve() : reject(error));
    probe.end();
  });
}

await rejectedUpgrade({ Origin: 'https://example.invalid' });
await rejectedUpgrade({ Origin: origin, 'X-Forwarded-Host': 'example.invalid' });
await rejectedUpgrade({});
const { chromium } = await import(pathToFileURL(join(process.env.WOLF_PLAYWRIGHT_MODULE, 'index.mjs')).href);
const browser = await chromium.launch({ executablePath: process.env.WOLF_BROWSER_EXECUTABLE,
  chromiumSandbox: true, proxy: { server: 'http://127.0.0.1:9', bypass: '127.0.0.1' } });
try {
  const page = await browser.newPage({ serviceWorkers: 'block' });
  const errors = [], writes = [], connections = [];
  page.setDefaultTimeout(10000);
  page.on('pageerror', error => errors.push(error.name));
  page.on('request', request => { if (request.method() === 'POST') writes.push(request.method()); });
  page.on('websocket', socket => connections.push(new URL(socket.url()).host));
  await page.goto(origin);
  await page.locator('#update-button:enabled').waitFor();
  await page.locator('#theme-toggle').click();
  await page.locator('button[data-window="20"]').click();
  const initial = page.url();
  const navigation = await page.evaluate(() => performance.timeOrigin);
  const component = join(src, 'ProductionOverview.tsx'), css = join(src, 'styles.css');
  const original = await readFile(component, 'utf8');
  const changed = original.replace('<h1>行情总览</h1>', '<h1>临时热更新检查</h1>');
  assert.notEqual(changed, original);
  await writeFile(component, changed);
  await page.getByRole('heading', { name: '临时热更新检查' }).waitFor();
  await writeFile(css, '\nh1 { --wolf-check: ready }\n', { flag: 'a' });
  await page.waitForFunction(() => getComputedStyle(document.querySelector('h1')).getPropertyValue('--wolf-check').trim() === 'ready');
  await writeFile(component, original);
  await page.getByRole('heading', { name: '行情总览', exact: true }).waitFor();
  assert.equal(await page.evaluate(() => performance.timeOrigin), navigation);
  assert.equal(await page.locator('#theme-toggle').getAttribute('aria-pressed'), 'true');
  assert.equal(await page.locator('button[data-window="20"]').getAttribute('aria-pressed'), 'true');
  assert.equal(page.url(), initial);
  assert.deepEqual(connections, [new URL(origin).host]);
  assert.deepEqual(writes, []);
  assert.deepEqual(errors, []);
  console.log('React 和 CSS 已热更新，保留主题、观察窗口及原连接，没有重载页面或提交更新。');
} finally {
  await browser.close();
}
