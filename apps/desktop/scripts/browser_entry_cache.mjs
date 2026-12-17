/** 隔离 Chrome 回归：旧首页缓存、分页面断连恢复及浏览器记录保留。 */
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { createServer as createViteServer } from '../node_modules/vite/dist/node/index.js';

const appRoot = fileURLToPath(new URL('../', import.meta.url));
const root = await mkdtemp('/private/tmp/wolf-entry-cache-');
const generation = JSON.parse(await readFile(new URL('../../../contracts/generated/manifest.json', import.meta.url), 'utf8'));
const legacyIndex = await readFile(new URL('../../../design/index.html', import.meta.url), 'utf8');
const savedEnv = { ...process.env };
let legacy = true, vite, browser, descriptor;
let unavailableModule;
const hits = [], errors = [], external = [];
const server = createServer((request, response) => {
  hits.push(request.url);
  if (legacy && ['/', '/market/overview.html'].includes(request.url)) {
    response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'max-age=3600' });
    response.end(request.url === '/' ? legacyIndex : '<h1>隔离旧设计稿缓存</h1>');
  } else if (request.url.split('?')[0] === unavailableModule) {
    response.writeHead(503, { 'Cache-Control': 'no-store' });
    response.end();
  } else if (request.url === '/api/session/ready') {
    const { endpoint, connection_mode, run_id, expected_instance_id, ...expected } = descriptor;
    response.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store',
      'X-Wolf-Instance': expected_instance_id, 'X-Wolf-Config': expected.config_id });
    response.end(JSON.stringify({ ...expected, status: 'ready', instance_id: expected_instance_id }));
  } else if (vite) vite.middlewares(request, response);
  else { response.writeHead(404); response.end(); }
});

try {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port, origin = `http://127.0.0.1:${port}`;
  descriptor = { endpoint: origin, service_id: 'thewolf-local-service', service_version: '0.1.0',
    contract_version: '4.0.0', contract_sha256: generation.source_sha256, identity_format: 'wolf-config-v2',
    data_scope_id: 'a'.repeat(64), config_id: 'b'.repeat(64), connection_mode: 'managed',
    run_id: '11111111-1111-4111-8111-111111111111', expected_instance_id: '22222222-2222-4222-8222-222222222222' };
  const configPath = join(root, 'connection.json');
  await writeFile(configPath, JSON.stringify(descriptor));
  for (const key of Object.keys(process.env)) if (key.startsWith('WOLF_')) delete process.env[key];
  Object.assign(process.env, { WOLF_DEV_PORT: String(port), WOLF_BROWSER_CONFIG: configPath, WOLF_VITE_CACHE: join(root, 'vite-cache') });
  vite = await createViteServer({ root: appRoot, configFile: join(appRoot, 'vite.config.ts'),
    configLoader: 'runner', server: { middlewareMode: true, ws: { server } } });
  const { chromium } = await import(pathToFileURL(join(savedEnv.WOLF_PLAYWRIGHT_MODULE, 'index.mjs')).href);
  browser = await chromium.launch({ headless: true, executablePath: savedEnv.WOLF_BROWSER_EXECUTABLE,
    proxy: { server: 'http://127.0.0.1:9', bypass: '127.0.0.1' } });
  const context = await browser.newContext({ serviceWorkers: 'block' });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(String(error)));
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.origin !== origin || request.method() !== 'GET') external.push(request.url());
  });
  // 不使用Playwright路由拦截，否则浏览器HTTP缓存会被禁用，无法复现本问题。
  await page.goto(origin);
  await page.getByText('隔离旧设计稿缓存', { exact: true }).waitFor();
  await page.evaluate(() => {
    localStorage.setItem('entry-cache-preference', 'keep');
    sessionStorage.setItem('entry-cache-operation', 'keep');
    document.cookie = 'entry-cache-cookie=keep; Path=/';
  });
  await page.goto('about:blank');
  legacy = false;
  const before = hits.length;
  await page.goto(origin);
  await page.getByText('隔离旧设计稿缓存', { exact: true }).waitFor();
  assert.equal(hits.slice(before).filter(path => ['/', '/market/overview.html'].includes(path)).length, 0,
    '切换服务后仍从真实HTTP缓存自动跳回旧页，未请求新首页');
  console.log('已复现：输入根地址后，缓存旧首页自动跳到旧设计稿。');

  async function assertCurrentEntry() {
    await page.locator('#detail-section[data-state="unavailable"][aria-busy=false]').waitFor();
    assert.equal(await page.getByRole('heading', { name: '行情总览', exact: true }).count(), 1);
    assert.equal(await page.locator('#update-button').isDisabled(), true);
    assert.equal(await page.getByText(/指数连接未配置|隔离旧设计稿缓存/).count(), 0);
    assert.ok(hits.includes('/__wolf/index-config'));
  }
  const recovery = await context.request.get(origin + '/market/overview.html?entry-reset=test', { maxRedirects: 0 });
  assert.equal(recovery.status(), 302, '旧路径应重定向到当前入口');
  assert.equal(recovery.headers().location, '/');
  assert.equal(recovery.headers()['clear-site-data'], '"cache"');
  assert.equal(recovery.headers()['cache-control'], 'no-store');
  await page.goto(origin + '/market/overview.html?entry-reset=test');
  await assertCurrentEntry();
  assert.equal(new URL(page.url()).pathname, '/');
  assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('wolf-run'), descriptor.run_id);
  assert.deepEqual(await page.evaluate(() => [localStorage.getItem('entry-cache-preference'),
    sessionStorage.getItem('entry-cache-operation'), document.cookie]), ['keep', 'keep', 'entry-cache-cookie=keep']);
  assert.ok(await page.evaluate(() => document.styleSheets.length > 0));
  await page.goto('about:blank');
  await page.goto(origin);
  await assertCurrentEntry();
  assert.equal(new URL(page.url()).pathname, '/');
  await page.goto(origin + '/market/overview.html');
  await assertCurrentEntry();
  assert.equal(new URL(page.url()).pathname, '/');

  // 让同一个文档经历首次加载失败、恢复和再次进入。恢复不能丢掉工作区或重发写请求。
  const navigate = id => page.locator(`#site-nav a[href="/?page=${id}"]`).click();
  const retry = page.getByRole('alert').getByRole('button', { name: '重新加载' });
  await page.locator('#theme-toggle').click();
  const entries = () => hits.filter(path => path === '/').length;
  const originalEntries = entries();
  for (const [name, id, selector, action] of [
    ['StockLookupPage', 'stock-query', '#sk-main', 'return'],
    ['DataConsolePage', 'data-console', '#dc-main', 'retry'],
    ['EtfFlowPage', 'fund-flows', '.etf-app', 'online'],
  ]) {
    unavailableModule = '/src/' + name + '.tsx';
    await navigate(id);
    await retry.waitFor({ timeout: 5000 });
    assert.equal(await page.locator(selector).count(), 0);
    unavailableModule = undefined;
    if (action === 'return') {
      await navigate('overview');
      await assertCurrentEntry();
      await navigate(id);
    } else if (action === 'retry') await retry.click();
    else await page.evaluate(() => window.dispatchEvent(new Event('online')));
    await page.locator(selector).waitFor({ timeout: 8000 });
    assert.equal(await retry.count(), 0);
    assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
    assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('wolf-run'), descriptor.run_id);
  }
  assert.equal(entries(), originalEntries);
  assert.equal(await page.evaluate(() => sessionStorage.getItem('entry-cache-operation')), 'keep');
  console.log('通过：模块首次断连后，可切页返回、点击重新加载或恢复联网重试。');

  const stale = '#wolf-run=33333333-3333-4333-8333-333333333333&wolf-instance=' + descriptor.expected_instance_id;
  const earlier = hits.length;
  await page.goto(origin + '/market/overview.html' + stale);
  await page.locator('#detail-section[data-state="offline"]').waitFor();
  assert.equal(await page.getByText(/托管运行身份不符/).count(), 0);
  assert.equal(hits.slice(earlier).some(url => url.startsWith('/api/')), false, '旧身份不能发起服务请求');
  assert.equal(new URL(page.url()).hash, stale, '旧会话身份不因路径兼容而被覆盖');
  for (const headers of [{ Origin: 'http://example.invalid' }, { 'X-Forwarded-Host': 'example.invalid' }]) {
    const rejected = await context.request.get(origin + '/market/overview.html', { headers, maxRedirects: 0 });
    assert.equal(rejected.status(), 403);
    assert.equal(rejected.headers()['clear-site-data'], undefined);
  }
  const post = await context.request.post(origin + '/market/overview.html', { maxRedirects: 0 });
  assert.equal(post.status(), 405);
  assert.equal(post.headers()['clear-site-data'], undefined);
  const head = await context.request.head(origin + '/market/overview.html', { maxRedirects: 0 });
  assert.equal(head.status(), 302);
  assert.equal((await head.body()).length, 0);
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('通过：旧缓存恢复、再次直接进入、旧路径跳转、样式、浏览器记录保留、旧身份拒绝及请求边界。');
} finally {
  if (browser) await browser.close();
  if (vite) await vite.close();
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
  for (const key of Object.keys(process.env)) if (key.startsWith('WOLF_')) delete process.env[key];
  for (const [key, value] of Object.entries(savedEnv)) if (key.startsWith('WOLF_')) process.env[key] = value;
  await rm(root, { recursive: true, force: true });
}
