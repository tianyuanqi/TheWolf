/** 只修改内存中的地图副本和本次独占的临时 Git 仓库。 */
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";
import test from "node:test";
import { checkAcceptance, linkChecker } from "./docs.mjs";
import { environment, requireFree } from "./execute.mjs";
import { checkMap, loadMap, mapFile, localFile, read } from "./map.mjs";
import { changes, describe, makePlan, options, scopes } from "./plan.mjs";

const map = loadMap();
const auto = (...files) => makePlan("auto", files);

function temporaryRepo(t) {
  const root = mkdtempSync("/private/tmp/wolf-check-git-");
  t.after(() => rmSync(root, {recursive:true, force:true}));
  const env = {PATH:process.env.PATH, HOME:root,
    GIT_CONFIG_NOSYSTEM:"1", GIT_CONFIG_GLOBAL:"/dev/null", GIT_TERMINAL_PROMPT:"0"};
  const git = (...args) => execFileSync("git", args, {cwd:root, env});
  git("init", "-q", "--template=", "-b", "fixture");
  return {root, env, git};
}

test("暂存、反向修改、改名两端、未跟踪和基线提交都能识别，忽略文件不进入计划", t => {
  const {root, git} = temporaryRepo(t);
  const write = (name, body) => writeFileSync(join(root, name), body);
  const commit = () => git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture");
  write(".gitignore", "ignored\n");
  write("before.py", "a\n");
  write("中文 文件.md", "b\n");
  git("add", ".");
  commit();
  write("committed.py", "d\n");
  git("add", ".");
  commit();
  write("中文 文件.md", "c\n");
  renameSync(join(root,"before.py"), join(root,"after.py"));
  git("add", ".");
  write("中文 文件.md", "b\n");
  write("new.py","e\n");
  write("ignored","本地占位");
  const expected = ["after.py","before.py","new.py","中文 文件.md"];
  assert.deepEqual(changes(null, root).files, expected);
  assert.deepEqual(changes("HEAD~1", root).files, [...expected, "committed.py"].sort());
});

test("模拟路径仅供预览，不把任意参数当成运行指令", () => {
  const scripts = JSON.parse(read("package.json")).scripts;
  for (const group of scopes) {
    const key = group === "auto" ? "check" : "check:" + group;
    assert.equal(scripts[key], "node tools/checks/run.mjs " + group);
  }
  assert.equal(options(["auto","--plan","docs/status.md"]).preview, true);
  for (const args of [["auto","--live"], ["auto","file.py"], ["docs","--base","HEAD"], ["auto","--base","--help"],
    ["auto","--plan","/outside"], ["auto","--plan","../outside"], ["auto","--plan",".local-data/config.json"]]) {
    assert.throws(() => options(args));
  }
  assert.throws(() => map.testFile("../../other.py"));
  assert.throws(() => localFile(".local-data/test.md"));
  assert.throws(() => localFile("../other"));
});

test("纯文档和工具改动不选择金融测试、构建和固定端口，地图浏览器只按需打开", () => {
  for (const p of [auto(),auto("docs/status.md"),auto("README.md","tools/checks/run.mjs"),makePlan("docs")]) {
    assert.equal(p.python.size + p.node.size + p.browser.size, 0);
    assert.equal(p.fixed || p.mapBrowser, false);
    assert.ok(p.suites.has("docs") && !p.suites.has("build"));
  }
  assert.ok(auto("docs/Project-Map/data/features.js").mapBrowser);
  assert.ok(auto("tools/checks/browser.mjs").mapBrowser);
});

test("临时仓库没有地图也能预览并执行代码检查，混合改动单独报出文档失败", t => {
  const {root, env} = temporaryRepo(t);
  for (const dir of [".git/info","tools/checks","apps/desktop/scripts","python/tests"]) mkdirSync(join(root,dir), {recursive:true});
  for (const name of ["run","execute","plan","docs","map"]) {
    const file = "tools/checks/" + name + ".mjs";
    copyFileSync(file, join(root,file));
  }
  writeFileSync(join(root,".git/info/exclude"), "tools/\n");
  writeFileSync(join(root,"apps/desktop/scripts/example.test.mjs"),
    "import {appendFileSync} from 'node:fs'; appendFileSync('tools/ran', 'ok');\n");
  const run = (...args) => spawnSync(process.execPath, ["tools/checks/run.mjs", ...args], {cwd:root, env, encoding:"utf8"});
  const preview = run("auto","--plan","apps/desktop/src/activityClient.ts");
  assert.equal(preview.status, 0, preview.stderr);
  assert.match(preview.stdout, /行情总览/);
  const result = run("auto");
  assert.equal(result.status, 0, result.stderr);
  assert.equal(read(join(root,"tools/ran")), "ok");
  writeFileSync(join(root,"README.md"), "# 测试\n");
  const mixed = run("auto");
  assert.equal(read(join(root,"tools/ran")), "okok");
  assert.equal(mixed.status, 1);
  assert.match(mixed.stderr, /Project-Map/);
  assert.equal(run("docs").status, 1);
});

test("美债目录和指定组保留全部七项，混合改动不重复执行恢复用例", () => {
  const expected = ["test_treasury_daily","test_treasury_yields","test_sqlite_integrity","test_sqlite_original_sync",
    "test_sqlite_import","test_sqlite_writer_runtime","test_index_series_runtime.RecoveryTests"];
  const dir = "python/src/pmi/market_data/treasury_yields/";
  for (const p of [makePlan("treasury"),auto(dir+"cli.py"),auto(dir+"daily.py"),auto(dir+"new.py")]) {
    for (const name of expected) assert.ok(p.python.has(name), name);
    assert.equal(p.fixed || p.mapBrowser || p.suites.has("docs"), false);
    assert.equal(p.browser.size + p.node.size, 0);
    assert.ok(!p.python.has("test_index_series_runtime"));
  }
  for (const file of ["python/tests/test_index_series_runtime.py","apps/desktop/src/ProductionOverview.tsx"]) {
    const p = auto(dir+"daily_cli.py", file);
    assert.ok(p.python.has("test_index_series_runtime") && !p.python.has("test_index_series_runtime.RecoveryTests"));
  }
});

test("按模块选择整组，保留旧的跨模块检查，不读取地图里的关联清单", () => {
  const cases = [
    ["stock","stock_lookup/new.py",["test_stock_quarter_eps","test_etf_query_catalog","test_data_console"]],
    ["etf","etf_query/share_review.py",["test_etf_query_share_flow","test_etf_shared","test_data_console","test_stock_lookup"]],
    ["console","data_console_inventory.py",["test_data_console","test_stock_research","test_etf_stock_close_update"]],
    ["overview","activity/fetch.py",["test_overview_manual","test_etf_shared","test_etf_flow_view","test_etf_flow_revision"]]
  ];
  for (const [scope, file, required] of cases) {
    const p = auto("python/src/pmi/market_data/" + file);
    const group = makePlan(scope);
    assert.deepEqual(p.python, group.python);
    assert.deepEqual(p.browser, group.browser);
    for (const name of required) assert.ok(p.python.has(name), scope + " " + name);
    assert.ok(p.browser.has(scope) && p.browser.has("console"));
    assert.ok(!p.suites.has("docs") && !p.python.has("test_treasury_daily"));
  }
  const prices = auto("apps/desktop/src/activityClient.ts");
  assert.deepEqual(prices.python, makePlan("overview").python);
  assert.ok(auto("python/src/pmi/market_data/data_console.py").browser.has("flow"));
  assert.ok(auto("python/tests/test_etf_stock_close_update.py").python.has("test_stock_share_capital"));
});

test("跨模块的历史区间、数据落库、来源日志、额度和热更新不能漏选", () => {
  const cases = [
    ["index_series_contract.py", ["test_sqlite_market","test_sqlite_storage","test_sqlite_ranges","test_sqlite_original_sync"]],
    ["index_series_update.py", ["test_sqlite_writer_runtime"]],
    ["index_history_calendar.py", ["test_stock_lookup"]],
    ["periodic_budget.py", ["test_etf_flow_runtime","test_etf_flow_http","test_legacy_restore"]],
    ["stock_lookup/repository.py", ["test_retire_szse_chart","test_run_log"]],
    ["etf_flow/budget.py", ["test_legacy_restore"]],
    ["price_formulas.py", ["test_hot_reload"]],
    ["treasury_yields/model.py", ["test_overview_history"]],
    ["etf_query/history.py", ["test_overview_history"]],
    ["stock_lookup/sources.py", ["test_overview_history"]]
  ];
  for (const [source, tests] of cases) {
    const p = auto("python/src/pmi/market_data/" + source);
    assert.equal(p.suites.has("shared"), false, source);
    for (const test of tests) assert.ok(p.python.has(test), source + " → " + test);
  }
  assert.ok(auto("python/src/pmi/managed_config.py").python.has("test_etf_flow_managed"));
});

test("未知目录和混合改动明示兜底，覆盖所有隔离业务组，不自动运行固定入口", () => {
  const all = makePlan("full");
  for (const file of ["scripts/new_component.py","python/src/pmi/unknown.py","apps/desktop/src/new.ts",
    "python/src/pmi/market_data/stock_other/new.py","other/new.sh"]) {
    for (const p of [auto(file),auto("README.md","python/src/pmi/market_data/stock_lookup/new.py",file)]) {
      assert.ok(p.fallback.has(file));
      assert.deepEqual(p.python, all.python);
      assert.deepEqual(p.browser, all.browser);
      assert.deepEqual(p.node, all.node);
      for (const name of ["build","types","contracts","startup"]) assert.ok(p.suites.has(name));
      assert.equal(p.fixed || p.mapBrowser, false);
      for (const preview of [true,false]) {
        const message = describe(p, preview);
        assert.match(message, /未识别模块.*兜底/);
        assert.ok(message.includes(file));
        assert.doesNotMatch(message, /直接涉及|需独占/);
      }
    }
  }
});

test("共用公式、深市归档、查询页和公共入口检查实际调用者", () => {
  const common = auto("python/src/pmi/market_data/price_formulas.py");
  for (const id of ["stock","etf","flow","overview"]) assert.ok(common.browser.has(id));
  for (const path of ["python/src/pmi/market_data/szse_archive.py", "apps/desktop/src/StockLookupPage.tsx",
    "apps/desktop/src/stockLookupClient.ts","python/src/pmi/market_data/stock_lookup/repository.py"]) {
    const plan = auto(path);
    assert.ok(plan.groups.has("stock") && plan.groups.has("etf"));
  }
  for (const file of ["apps/desktop/index.html","python/src/pmi/market_data/storage/etf_store.py","contracts/openapi.yaml"]) {
    const plan = auto(file);
    assert.ok(plan.suites.has("shared") && plan.suites.has("contracts"));
    assert.equal(plan.fallback.size, 0);
    assert.equal(plan.fixed, false);
    assert.match(describe(plan, false), /共用代码/);
  }
});

test("地图保留动态请求头和周期说明的源码链接", () => {
  for (const name of ["business","etf-portfolio","etf-holders","etf-profile"]) {
    const metrics = map.metricList.filter(m => m.feature === "stock-query/" + name);
    assert.ok(metrics.some(metric => {
      const source = map.sourceList.find(s => s.id === metric.source);
      return map.traceSteps(source, metric, map.sampleOf(source, metric)).some(step => step.body().includes("stockLookupClient.ts"));
    }), name);
  }
  const route = map.routes.get("overview/averages");
  const readings = map.metricList.filter(m => m.feature === "overview/averages");
  assert.ok(readings.some(m => map.overviewGuide(route,m).includes("periods.py")));
});

test("总览组和三市联调自身的改动包含托管三市回放，不占用固定端口", () => {
  assert.ok(makePlan("overview").browser.has("bse"));
  for (const path of ["apps/desktop/scripts/bse_browser.mjs", "python/tests/bse_smoke.py",
    "python/src/pmi/periodic_scheduler.py", "python/src/pmi/market_data/activity/three_market.py"]) {
    const plan = auto(path);
    assert.ok(plan.browser.has("bse") && plan.browser.has("overview"), path);
    assert.equal(plan.fixed, false);
  }
  assert.ok(!auto("docs/status.md").browser.has("bse"));
});

test("公共和启动改动保留生命周期测试，只有明确指定 full 或 fixed 才占用固定端口", () => {
  for (const name of scopes) assert.equal(makePlan(name).fixed, ["fixed","full"].includes(name));
  for (const file of ["python/tests/test_b1_managed.py","python/src/pmi/hot_reload.py","apps/desktop/src/App.tsx"]) {
    const plan = auto(file);
    assert.ok(plan.python.has("test_b1_managed.LifecycleTests") && plan.python.has("test_b1_managed.ConfigTests"));
    assert.ok(!plan.python.has("test_b1_managed") && !plan.python.has("test_b1_managed.FixedEntryTests"));
    assert.equal(plan.fixed, false);
  }
});

test("端口被占用时拒绝检查并保留原监听者", async t => {
  const server = createServer();
  await new Promise((resolve, reject) => server.on("error", reject).listen(0, "127.0.0.1", resolve));
  t.after(() => server.close());
  await assert.rejects(requireFree(server.address().port), /正在使用/);
  assert.ok(server.listening);
});

test("不继承业务配置、数据目录、夹具输出、凭据和解释器选项", () => {
  const unsafe = {WOLF_COMBINED_FIXTURE:"unsafe",WOLF_BROWSER_CONFIG:"unsafe",WOLF_PLAYWRIGHT_MODULE:"/mock",
    TOKEN:"unsafe", PYTHONPATH:"unsafe", NODE_OPTIONS:"unsafe", TMPDIR:"unsafe",WOLF_VITE_CACHE:"unsafe"};
  const env = environment(unsafe, false);
  assert.ok(!Object.values(env).includes("unsafe"));
  assert.equal(env.WOLF_PLAYWRIGHT_MODULE, undefined);
  assert.equal(environment(unsafe,true).WOLF_PLAYWRIGHT_MODULE, "/mock");
});

test("本地书签只接受存在的片段，私有证据和外部地址均不打开", () => {
  const link = linkChecker();
  assert.equal(link("README.md","docs/status.md#progress"), true);
  assert.equal(link("README.md","https://example.invalid"), false);
  assert.equal(link("docs/status.md","../.local-data/never-read.md"), false);
  assert.throws(() => link("README.md","docs/status.md#unknown"), /书签/);
  assert.throws(() => link(mapFile,"#source/invalid/flow",new Set()), /书签/);
});

test("验收表可额外列出来源细项，逐功能缺行、串页或重名错链会报错", () => {
  const text = read("docs/Acceptance-Checklist.md");
  checkAcceptance(map, text);
  assert.throws(() => checkAcceptance(map, text.replace(/^\| .*#stock-query\/etf-shares\).*$/m, "")), /缺少功能/);
  assert.throws(() => checkAcceptance(map, text.replace('id="console"', 'id="lookup"')), /功能不符/);
  assert.throws(() => checkAcceptance(map, text.replace("#overview/index)", "#overview/refresh)")), /功能不符/);
});

test("错误的源码位置、来源、字段、指标和功能关联不能被默认页面掩盖", () => {
  const bad = (mutate, expected) => {
    const copy = loadMap();
    mutate(copy);
    assert.throws(() => checkMap(copy, linkChecker()), expected);
  };
  bad(m => m.evidenceFiles.chart[1] = "symbol_that_is_not_here", /源码引用失效/);
  bad(m => m.sourceList[0].links = ["missing_code_link"], /未知源码标识/);
  bad(m => m.sourceList[0].refs.price = "R999a", /来源清单/);
  bad(m => m.sourceList[1].fields[0].store = "missing", /存储/);
  bad(m => m.metricList.push(m.metricList[0]), /指标 编号/);
  bad(m => m.metricList[0].field = "missing", /主字段/);
  bad(m => m.metricList.find(x=>x.id==="fund-flow").inputs.push("etf-nav:wrong"), /溯源失败/);
  bad(m => m.routes.get("overview/index").feature.alsoCheck.push("bad/link"), /关联路径/);
  bad(m => m.routes.get("overview/index").feature.tests = ["test_not_present.py"], /本地路径缺失/);
});
