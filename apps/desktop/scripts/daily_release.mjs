/** 读取本机启动配置；旧发布指向仅用于找到已有配置，不再选择或扫描源码包。 */
import { existsSync, readFileSync, lstatSync, realpathSync, openSync, closeSync, constants } from 'node:fs';
import { isAbsolute, resolve } from 'node:path';

function savedConfig(repo) {
  const local = resolve(repo, '.local-data/config.json');
  if (existsSync(local)) return local;
  const pointer = resolve(repo, '.local-data/daily/runtime-release.json');
  if (existsSync(pointer)) return JSON.parse(readFileSync(pointer, 'utf8')).config;
  const previous = resolve(repo, '.local-data/daily/market-overview.json');
  if (existsSync(previous)) return previous;
  throw new Error('尚未设置本机数据配置。请使用 --config /绝对路径/config.json 启动，或将配置保存到 .local-data/config.json。');
}

/** 配置只读一次，将原始文本交给 Python 校验；不改写权限、数据位置或私有文件。 */
export function readDailyConfig(args, repo) {
  const explicit = args[0] === '--config';
  const rest = explicit ? args.slice(2) : args;
  if ((!explicit && !repo) || (explicit && !args[1])
      || rest.some(flag => flag !== '--no-open' && !(repo && flag === '--inherit-proxy'))
      || new Set(rest).size !== rest.length) {
    throw new Error('用法：npm start -- [--config /绝对路径/config.json] [--no-open]' + (repo ? ' [--inherit-proxy]' : ''));
  }
  const path = explicit ? args[1] : savedConfig(repo);
  if (typeof path !== 'string' || !isAbsolute(path) || resolve(path) !== path
      || realpathSync(path) !== path || !lstatSync(path).isFile()) {
    throw new Error('配置必须是规范绝对路径的普通文件');
  }
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW);
  let bytes;
  try { bytes = readFileSync(fd); } finally { closeSync(fd); }
  if (bytes.byteLength > 65536) throw new Error('本机配置过大');
  const raw = bytes.toString('utf8');
  return { path, raw, value: JSON.parse(raw), noOpen: rest.includes('--no-open'), inheritProxy: rest.includes('--inherit-proxy') };
}
