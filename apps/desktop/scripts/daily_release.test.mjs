import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { readDailyConfig } from './daily_release.mjs';

function fixture(t) {
  const root = mkdtempSync('/private/tmp/wolf-config-');
  t.after(() => rmSync(root, { recursive: true }));
  mkdirSync(join(root, '.local-data/daily'), { recursive: true });
  return root;
}

test('默认配置优先，启动不读取或扫描旧源码包', t => {
  const root = fixture(t), path = join(root, '.local-data/config.json');
  writeFileSync(path, JSON.stringify({ python: '/usr/bin/false', browser_port: 18881, label: 'current' }));
  writeFileSync(join(root, '.local-data/daily/runtime-release.json'), '无效的旧指向');
  const before = readFileSync(path, 'utf8');
  const config = readDailyConfig(['--no-open'], root);
  assert.equal(config.path, path);
  assert.equal(config.noOpen, true);
  assert.equal(config.raw, before);
  assert.equal(readFileSync(path, 'utf8'), before);
  writeFileSync(path, '{}');
  assert.equal(config.raw, before, '使用已经读取的配置，不随文件再次变化');
});

test('兼容旧配置位置，只取配置，不依赖旧包或摘要', t => {
  const root = fixture(t), path = join(root, 'private.json');
  writeFileSync(path, JSON.stringify({ python: '/usr/bin/false' }));
  writeFileSync(join(root, '.local-data/daily/runtime-release.json'), JSON.stringify({
    config: path, release: '/不存在的旧包', manifest_sha256: '不再使用', config_sha256: '不再使用'
  }));
  assert.equal(readDailyConfig([], root).path, path);
  rmSync(join(root, '.local-data/daily/runtime-release.json'));
  writeFileSync(join(root, '.local-data/daily/market-overview.json'), '{}');
  assert.equal(readDailyConfig([], root).value.constructor, Object);
});

test('显式配置优先；缺配置和额外端口选项给出可理解的错误', t => {
  const root = fixture(t), path = join(root, 'test.json');
  assert.throws(() => readDailyConfig([], root), /尚未设置本机数据配置/);
  writeFileSync(path, '{}');
  writeFileSync(join(root, '.local-data/config.json'), '损坏的其他配置');
  assert.equal(readDailyConfig(['--config', path], root).path, path);
  for (const args of [['--port', '5174'], ['--no-open', '--no-open'], ['--config']]) {
    assert.throws(() => readDailyConfig(args, root), /用法/);
  }
});
