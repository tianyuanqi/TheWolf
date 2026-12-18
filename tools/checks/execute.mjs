/** 串行复用已有检查。只为当前命令创建临时输出，不接管用户的服务或本机配置。 */
import { ok as requireItem } from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { accessSync, constants, existsSync, mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { homedir } from "node:os";
import { isAbsolute, join } from "node:path";

const py = "python/.venv/bin/python";
const contractPy = "tools/contracts/.venv/bin/python";
const desktop = "apps/desktop";
const scripts = desktop + "/scripts/";
const tsc = desktop + "/node_modules/typescript/bin/tsc";
const vite = desktop + "/node_modules/vite/bin/vite.js";

/** 清除业务配置、凭据、夹具输出及解释器覆盖。仅浏览器步骤读取既有模块和可执行路径。 */
export function environment(source, browser) {
  const env = {PYTHONPATH:"python/src:python/tests", PYTHONDONTWRITEBYTECODE:"1", PYTHONNOUSERSITE:"1",
    GIT_NO_LAZY_FETCH:"1", NO_PROXY:"127.0.0.1,localhost,::1"};
  for (const key of ["PATH","HOME","LANG","LC_ALL","TZ","USER","LOGNAME"]) if (source[key]) env[key] = source[key];
  if (browser) {
    env.WOLF_PLAYWRIGHT_MODULE = source.WOLF_PLAYWRIGHT_MODULE ||
      join(homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright");
    env.WOLF_BROWSER_EXECUTABLE = source.WOLF_BROWSER_EXECUTABLE ||
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  }
  return env;
}

/** 只在显式检查固定入口时短暂试绑回环端口。冲突和权限不足均须报错。 */
export async function requireFree(port) {
  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once("error", error => reject(new Error(
      `固定端口 ${port} ${error.code === "EADDRINUSE" ? "正在使用" : "无法检查 " + error.code}。未停止现有服务，固定入口未验证。`)));
    server.listen({host:"127.0.0.1", port, exclusive:true}, () => server.close(resolve));
  });
}

function executable(file, label) {
  try { accessSync(file, constants.X_OK); }
  catch { throw new Error("缺少可执行的 " + label + "，请核对 README 中的已有环境。不会自动安装。"); }
}

function preflight(plan, env) {
  if (plan.fixed || plan.python.size) executable(py, "Python 3.12 虚拟环境");
  if (plan.fixed || plan.suites.has("types") || plan.browser.has("entry")) {
    requireItem(existsSync(tsc) && existsSync(vite), "缺少前端已有依赖，请核对 apps/desktop/node_modules。");
  }
  if (plan.suites.has("contracts")) {
    executable(contractPy, "契约工具虚拟环境");
    requireItem(existsSync("tools/contracts/node_modules/ajv"), "缺少契约生成工具依赖。");
  }
  if (plan.browser.size) checkBrowser(env);
}

function checkBrowser(env) {
  requireItem(isAbsolute(env.WOLF_PLAYWRIGHT_MODULE) && existsSync(join(env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")),
    "缺少已安装的 Playwright，请核对 WOLF_PLAYWRIGHT_MODULE。");
  requireItem(isAbsolute(env.WOLF_BROWSER_EXECUTABLE), "WOLF_BROWSER_EXECUTABLE 必须是绝对路径");
  executable(env.WOLF_BROWSER_EXECUTABLE, "Chrome（WOLF_BROWSER_EXECUTABLE）");
}

function run(label, command, args, env) {
  console.log("\n› " + label);
  const result = spawnSync(command, args, {stdio:"inherit", env});
  if (result.error) throw result.error;
  requireItem(result.status === 0, `${label} 未通过（${result.signal ?? result.status}），后续步骤未执行。`);
}

/** 在自己新建的目录中运行已有夹具。绑定路径由本次调用生成，拒绝继承其他检查的目录。 */
function temporary(prefix, task) {
  const root = mkdtempSync("/private/tmp/" + prefix);
  try { task(root); }
  catch (error) {
    // 保留失败现场，避免覆盖诊断，或清理尚未证实已退出的测试进程使用的目录。
    console.error("检查失败，保留本次临时目录供定位  " + root);
    throw error;
  }
  rmSync(root, {recursive:true, force:true});
}

function browserChecks(plan, env, root) {
  const has = name => plan.browser.has(name);
  const node = (label, file) => run(label, process.execPath, [scripts + file], env);
  const smoke = (label, file, ...args) => run(label, py, ["-B", "python/tests/" + file, ...args], env);
  if (has("entry")) node("入口缓存和断线恢复", "browser_entry_cache.mjs");
  if (has("stock")) node("股票下载进度", "stock_download_poll_browser.mjs");
  if (has("etf")) node("单只 ETF", "etf_query_browser.mjs");
  if (has("console")) smoke("数据控制台", "data_console_smoke.py");
  if (has("flow")) {
    const fixture = join(root, "etf-client.json");
    smoke("生成观察池客户端夹具", "etf_flow_client_fixture.py", fixture);
    run("观察池客户端", process.execPath, ["--test", scripts + "etf_flow_client.harness.mjs"],
      {...env, WOLF_ETF_CLIENT_FIXTURE:fixture});
    const cases = plan.suites.has("shared") ? ["single", "four", "expanded", "states"] : ["single"];
    for (const name of cases) smoke("观察池页面 " + name, "etf_flow_page_smoke.py", join(root, "etf-" + name), name);
    smoke("观察池版本切换", "etf_flow_view_smoke.py", join(root, "etf-revisions"));
  }
  if (has("overview")) {
    const fixture = join(root, "stored-views.json");
    smoke("生成读取夹具", "stored_view_fixture.py", fixture);
    run("本地读取客户端", process.execPath, [scripts + "stored_views.harness.mjs"], {...env, WOLF_STORED_FIXTURE:fixture});
    run("行情总览", py, ["-B", "python/tests/market_overview_smoke.py"], {...env, WOLF_TEST_ROOT:root});
  }
  if (has("bse")) temporary("wolf-bse-smoke-", dir => smoke("三市和托管启动", "bse_smoke.py", dir));
}

/** 先核对所需环境，再串行执行选中的步骤。任何失败都终止本次检查。 */
export async function execute(plan, ref) {
  const env = environment(process.env, plan.browser.size > 0);
  const {suites, mode} = plan;
  preflight(plan, env);
  if (plan.fixed) {
    for (const port of [5173,8000]) await requireFree(port);
    run("固定入口，仅使用临时配置", py, ["-B","-m","unittest","test_b1_managed.FixedEntryTests"], environment(process.env, false));
  }
  if (plan.python.size) run("隔离 Python 测试", py, ["-B","-m","unittest",...[...plan.python].sort()], env);
  if (plan.node.size) run("前端与启动脚本", process.execPath,
    ["--test","--test-reporter=dot", ...[...plan.node].sort().map(name => scripts + name)], env);
  if (suites.has("types")) run("TypeScript", process.execPath, [tsc,"--noEmit","-p",desktop + "/tsconfig.json"], env);
  if (suites.has("contracts")) {
    run("浏览器契约和实际路由", contractPy, ["-B","tools/contracts/check_browser.py"],
      {...env, PYTHONPATH:"python/src:python/.venv/lib/python3.12/site-packages"});
    run("只核对契约生成物", contractPy, ["-B","tools/contracts/generate.py","--check"], env);
  }
  if (plan.browser.size || suites.has("build")) temporary("wolf-check-", root => {
    if (suites.has("build")) run("临时前端构建", process.execPath, [vite,"build",desktop,"--config",
      desktop + "/vite.config.ts","--configLoader","runner","--outDir",join(root,"build")],
      {...env, WOLF_VITE_CACHE:join(root,"vite-cache")});
    browserChecks(plan, env, root);
  });
  if (mode === "auto" || mode === "full") {
    const diff = (...args) => run("Git 差异 " + args.join(" "), "git", ["diff","--no-ext-diff","--check",...args,"--"], env);
    diff();
    diff("--cached");
    if (ref) diff(ref, "HEAD");
  }
  // 业务组和预览不读取地图。混合改动先执行代码检查，文档错误仍单独报错。
  if (suites.has("tools")) run("检查工具回归", process.execPath, ["--test","tools/checks/checks.test.mjs"], env);
  if (suites.has("docs")) {
    console.log("\n› 项目地图与本地链接");
    const {checkDocs} = await import("./docs.mjs");
    console.log("文档核对通过  " + checkDocs(plan.files));
    if (plan.mapBrowser) {
      const browserEnv = environment(process.env, true);
      checkBrowser(browserEnv);
      run("离线地图与关联检查", process.execPath, ["tools/checks/browser.mjs"], browserEnv);
    }
  }
}
