/** 只启动本机 Vite。配置工具只导出公开预期，后端可独立启动或停止。 */
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { readDailyConfig } from './daily_release.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const repo = resolve(root, '../..');
if (Object.keys(process.env).some(key => key.startsWith('WOLF_'))) throw new Error('请使用本机配置，不能叠加 WOLF 环境设置');
const { path, value } = readDailyConfig(process.argv.slice(2), repo);
const descriptions = JSON.parse(execFileSync(value.python,
  ['-B', resolve(repo, 'python/run_backend.py'), '--config', path, '--describe'], { encoding: 'utf8' }));
const dir = mkdtempSync(resolve(tmpdir(), 'wolf-frontend-'));
process.on('exit', () => rmSync(dir, { recursive: true, force: true }));
for (const [name, descriptor] of Object.entries(descriptions)) {
  if (!['', 'INDEX_', 'ACTIVITY_', 'ETF_'].includes(name)) throw new Error('未知的连接配置');
  const file = resolve(dir, name + 'connection.json');
  writeFileSync(file, JSON.stringify(descriptor), { mode: 0o600, flag: 'wx' });
  process.env['WOLF_' + name + 'BROWSER_CONFIG'] = file;
}
process.env.WOLF_DEV_PORT = '5173';
const server = await createServer({ root, configFile: resolve(root, 'vite.config.ts'), configLoader: 'runner' });
await server.listen();
server.printUrls();
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => {
  await server.close();
  process.exit(0);
});
