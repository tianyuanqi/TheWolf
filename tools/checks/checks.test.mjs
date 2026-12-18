/** 只修改内存中的地图副本和本次独占的临时 Git 仓库。 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";
import test from "node:test";
import { checkAcceptance, linkChecker } from "./docs.mjs";
import { environment, requireFree } from "./execute.mjs";
import { checkMap, loadMap, mapFile, localFile, read } from "./map.mjs";
import { changes, describe, makePlan, options, pythonModules, scopes } from "./plan.mjs";

const map = loadMap();
const auto = (...files) => makePlan(map, "auto", files);

test("暂存、反向修改、改名两端、未跟踪和基线提交都能识别，忽略文件不进入计划", t => {
  const root = mkdtempSync("/private/tmp/wolf-check-git-");
  t.after(() => rmSync(root, {recursive:true, force:true}));
  const git = (...args) => execFileSync("git", args, {cwd:root, env:{PATH:process.env.PATH, HOME:root,
    GIT_CONFIG_NOSYSTEM:"1", GIT_CONFIG_GLOBAL:"/dev/null", GIT_TERMINAL_PROMPT:"0"}});
  const write = (name, body) => writeFileSync(join(root, name), body);
  const commit = () => git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture");
  git("init", "-q", "--template=", "-b", "fixture");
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
  assert.equal(options(["auto","--plan","docs/status.md"]).preview, true);
  for (const args of [["auto","--live"], ["auto","file.py"], ["docs","--base","HEAD"], ["auto","--base","--help"],
    ["auto","--plan","/outside"], ["auto","--plan","../outside"], ["auto","--plan",".local-data/config.json"]]) {
    assert.throws(() => options(args));
  }
  assert.throws(() => map.testFile("../../other.py"));
  assert.throws(() => localFile(".local-data/test.md"));
  assert.throws(() => localFile("../other"));
});

test("纯文档和工具改动不选择金融测试、构建和固定端口", () => {
  for (const p of [auto(),auto("docs/status.md"),auto("README.md","tools/checks/run.mjs"),makePlan(map,"docs")]) {
    assert.equal(p.python.size + p.node.size + p.browser.size, 0);
    assert.equal(p.fixed, false);
    assert.ok(!p.suites.has("build"));
  }
  assert.deepEqual([...auto("docs/Project-Map/data/features.js").browser], ["map"]);
  assert.deepEqual([...auto("tools/checks/browser.mjs").browser], ["map"]);
});

test("ETF 折算能从源码找到详情、观察池和控制台的实际测试及验收文档", () => {
  const p = auto("python/src/pmi/market_data/etf_query/share_review.py");
  assert.ok(p.direct.has("stock-query/etf-shares"));
  assert.ok(p.direct.has("fund-flows/events"));
  assert.ok(p.related.has("data-console/runs"));
  for (const name of ["test_etf_query_share_flow","test_etf_shared","test_data_console"]) {
    assert.equal(pythonModules(p).filter(m => m === name).length, 1);
  }
  assert.match(describe(p, map, true), /Acceptance-Checklist.md/);
  assert.ok(!p.python.has("test_treasury_daily.py"));
});

test("股票、ETF、控制台、总览分别选组，新增未登记的业务文件能回退到对应范围", () => {
  const cases = [["stock", "test_stock_quarter_eps"],["etf", "test_etf_query_catalog"],
    ["console","test_data_console"],["overview","test_overview_manual"]];
  for (const [scope, name] of cases) {
    const plan = makePlan(map, scope);
    assert.ok(pythonModules(plan).includes(name));
    assert.ok(plan.browser.has(scope));
  }
  const file = "python/src/pmi/market_data/stock_lookup/new_module.py";
  assert.ok(auto(file).direct.has("stock-query/valuation"));
  assert.ok(auto("apps/desktop/src/new.ts").suites.has("shared"));
  assert.ok(auto("contracts/openapi.yaml").suites.has("contracts"));
  assert.ok(auto("python/src/pmi/market_data/treasury_yields/daily.py").python.has("test_treasury_daily.py"));
});

test("共用公式、深市归档和首页按实际调用者检查，固定端口保持关闭", () => {
  const common = auto("python/src/pmi/market_data/price_formulas.py");
  for (const id of ["stock","etf","flow","overview"]) assert.ok(common.browser.has(id));
  for (const path of ["python/src/pmi/market_data/szse_archive.py", "apps/desktop/src/StockLookupPage.tsx"]) {
    const plan = auto(path);
    assert.ok(plan.groups.has("stock") && plan.groups.has("etf"));
    assert.equal(plan.fixed, false);
  }
  assert.equal(auto("apps/desktop/index.html").direct.size, map.routes.size);
});

test("从详情动态生成的请求头和周期说明也能反查到使用它们的功能", () => {
  const client = auto("apps/desktop/src/stockLookupClient.ts");
  for (const name of ["business","etf-portfolio","etf-holders","etf-profile"]) {
    assert.ok(client.direct.has("stock-query/" + name), name);
  }
  const periods = auto("python/src/pmi/market_data/periods.py");
  assert.ok(periods.direct.has("overview/averages") && !periods.unmapped.has("overview"));
});

test("总览组和三市联调自身的改动包含托管三市回放，不占用固定端口", () => {
  assert.ok(makePlan(map, "overview").browser.has("bse"));
  for (const path of ["apps/desktop/scripts/bse_browser.mjs", "python/tests/bse_smoke.py",
    "python/src/pmi/periodic_scheduler.py", "python/src/pmi/market_data/activity/three_market.py"]) {
    const plan = auto(path);
    assert.ok(plan.browser.has("bse") && plan.browser.has("overview"), path);
    assert.equal(plan.fixed, false);
  }
  assert.ok(!auto("docs/status.md").browser.has("bse"));
});

test("公共和启动改动保留生命周期测试，只有明确指定 full 或 fixed 才占用固定端口", () => {
  for (const name of scopes) assert.equal(makePlan(map,name).fixed, ["fixed","full"].includes(name));
  for (const file of ["python/tests/test_b1_managed.py","python/src/pmi/hot_reload.py","apps/desktop/src/App.tsx"]) {
    const plan = auto(file);
    const modules = pythonModules(plan);
    assert.ok(modules.includes("test_b1_managed.LifecycleTests"));
    assert.ok(!modules.includes("test_b1_managed") && !modules.includes("test_b1_managed.FixedEntryTests"));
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
  bad(m => m.sourceList[0].refs.price = "R999a", /来源清单/);
  bad(m => m.sourceList[1].fields[0].store = "missing", /存储/);
  bad(m => m.metricList.push(m.metricList[0]), /指标 编号/);
  bad(m => m.metricList[0].field = "missing", /主字段/);
  bad(m => m.metricList.find(x=>x.id==="fund-flow").inputs.push("etf-nav:wrong"), /溯源失败/);
  bad(m => m.routes.get("overview/index").feature.alsoCheck.push("bad/link"), /关联路径/);
  bad(m => m.routes.get("overview/index").feature.tests = ["test_not_present.py"], /本地路径缺失/);
});
