import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, copyFileSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const source = fileURLToPath(new URL('.', import.meta.url));

test('三个用户命令均使用统一入口', () => {
  const { scripts } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  for (const name of ['start', 'dev', 'start:fixed']) assert.equal(scripts[name], 'node scripts/start_fixed.mjs');
});

test('统一入口传递固定端口要求，直接使用当前工作区且保留原始配置', t => {
  const root = mkdtempSync('/private/tmp/wolf-entry-');
  t.after(() => rmSync(root, { recursive: true }));
  const scripts = join(root, 'apps/desktop/scripts');
  mkdirSync(scripts, { recursive: true });
  mkdirSync(join(root, '.local-data'), { recursive: true });
  for (const name of ['start_fixed.mjs', 'start_daily.mjs', 'daily_release.mjs']) copyFileSync(join(source, name), join(scripts, name));
  const received = join(root, 'received.json');
  const fake = join(root, 'runtime.mjs');
  writeFileSync(fake, `import {writeFileSync} from 'node:fs';
process.stdin.once('data', data => {
  writeFileSync(${JSON.stringify(received)}, data);
  console.log(JSON.stringify({event:'ready',url:'http://127.0.0.1:5173/#wolf-run=00000000-0000-0000-0000-000000000000'}));
  process.exit(0);
});`);
  const interpreter = join(root, 'python');
  writeFileSync(interpreter, `#!/bin/sh\nexec '${process.execPath}' '${fake}'\n`, { mode: 0o700 });
  const raw = JSON.stringify({ python: interpreter, browser_port: 18881, service_port: 18880 });
  const config = join(root, '.local-data/config.json');
  writeFileSync(config, raw);
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('WOLF_')));
  const result = spawnSync(process.execPath, [join(scripts, 'start_fixed.mjs'), '--no-open'], { env, encoding: 'utf8', timeout: 5000 });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /http:\/\/127\.0\.0\.1:5173\//);
  const payload = JSON.parse(readFileSync(received, 'utf8'));
  assert.equal(payload.fixed_ports, true);
  assert.equal(payload.config, raw);
  assert.equal(readFileSync(config, 'utf8'), raw);
});
