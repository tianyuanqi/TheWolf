/** 新托管入口的前置拒绝：不启动桌面、不接触真实根或安装环境。 */
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,mkdirSync,copyFileSync,readFileSync,writeFileSync,symlinkSync,rmSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const source=fileURLToPath(new URL('.',import.meta.url));
function run(variant){
 const root=mkdtempSync('/private/tmp/wolf-entry-reject-');
 try{
  const scripts=root+'/apps/desktop/scripts';mkdirSync(scripts,{recursive:true});
  for(const name of ['start_daily.mjs','daily_release.mjs'])copyFileSync(source+name,scripts+'/'+name);
  const launcher=scripts+'/start_daily.mjs';
  const config=root+'/config.json';writeFileSync(config,JSON.stringify({python:'/usr/bin/false'}));
  const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('WOLF_')));
  let args=['--config',config,'--no-open'];
  if(variant==='missing')args=[];
  if(variant==='extra')args.push('--index-write');
  if(variant==='environment')env.WOLF_SERVICE_PORT='9';
  if(variant==='link'){symlinkSync(config,root+'/link.json');args[1]=root+'/link.json';}
  if(variant==='large')writeFileSync(config,' '.repeat(65537));
  return spawnSync(process.execPath,[launcher,...args],{env,encoding:'utf8',timeout:10000});
 }finally{rmSync(root,{recursive:true});}
}
for(const [variant,pattern]of [['missing',/用法/],['extra',/用法/],['environment',/拒绝继承WOLF/],['link',/普通文件/],['large',/配置过大/],['failed',/启动未完成/]]){
 test(variant+'拒绝且不打印可用入口',()=>{const result=run(variant);assert.notEqual(result.status,0);assert.match(result.stderr,pattern);assert.doesNotMatch(result.stdout,/行情总览：/);if(variant==='failed'){assert.match(result.stderr,/已核验本次自有进程组退出/);assert.match(result.stderr,/未取得本次运行目录身份/);}});
}

test('日常入口默认跟随系统，显式开关沿用调用方的代理', {skip:process.platform !== 'darwin'}, () => {
  const root = mkdtempSync('/private/tmp/wolf-entry-proxy-');
  try {
    const probe = root + '/probe', config = root + '/config.json', capture = root + '/result.json';
    writeFileSync(config, JSON.stringify({python:probe}));
    writeFileSync(probe, `#!/usr/bin/env python3
import json, os, sys, urllib.request as request
sys.stdin.readline()
result = {"env": request.getproxies_environment(), "effective_system": request.getproxies() == request.getproxies_macosx_sysconf(),
          "trust": os.environ.get("SSL_CERT_FILE")}
with open(${JSON.stringify(capture)}, "w") as out:
    json.dump(result, out)
`, {mode:0o700});
    const base = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
      !key.startsWith('WOLF_') && !key.toLowerCase().endsWith('_proxy')));
    const proxy = 'http://local-probe.invalid:7890', bypass = 'localhost,127.0.0.1';
    const settings = {HTTP_PROXY:proxy, https_proxy:proxy, All_Proxy:proxy, NO_PROXY:bypass, ftp_proxy:proxy};
    function launch(variables, flags = []) {
      const entry = fileURLToPath(new URL('../../../TheWolf-daily.command', import.meta.url));
      const result = spawnSync(entry, ['--config',config,'--no-open',...flags],
        {env:{...base,...variables,SSL_CERT_FILE:'/test-ca.pem'}, encoding:'utf8', timeout:10000});
      assert.equal(result.status,0,result.stderr);
      return JSON.parse(readFileSync(capture,'utf8'));
    }
    for (const input of [settings, {no_proxy:bypass}]) {
      assert.deepEqual(launch(input), {env:{},effective_system:true,trust:'/test-ca.pem'});
    }
    const explicit = launch(settings,['--inherit-proxy']);
    assert.deepEqual(explicit.env,{http:proxy,https:proxy,all:proxy,no:bypass,ftp:proxy});
    assert.equal(explicit.trust,'/test-ca.pem');
  } finally { rmSync(root,{recursive:true}); }
});
