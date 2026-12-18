/** 按实际改动或指定功能组合检查。这里不启动服务，不执行测试。 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { posix as path } from "node:path";
import { featureIndex, requireItem } from "./map.mjs";

export const scopes = ["auto", "stock", "etf", "overview", "console", "docs", "fixed", "full"];
const areas = ["stock", "etf", "overview", "console"];
const unitPattern = /^test_[a-zA-Z0-9_]+\.py$/;
const nodePattern = /^[\w.-]+\.test\.[cm]js$/;
// 三市更新依赖托管启动和周期任务。常规总览联调只检查本地读取，不能代替这一组。
const threeMarketPaths = new Set([
  "apps/desktop/scripts/bse_browser.mjs", "python/tests/bse_smoke.py", "python/tests/periodic_fixture.py",
  "python/src/pmi/periodic_scheduler.py", "python/src/pmi/market_data/periodic_budget.py",
  "python/src/pmi/market_data/periodic_runtime.py", "python/src/pmi/market_data/activity/three_market.py"
]);
const groupTests = {
  stock: /^test_(stock_|szse_price_recovery|etf_stock_close_update)/,
  etf: /^test_(etf_|sqlite_etf)/,
  overview: /^test_(overview_|index_|activity_|market_|bse_|combined_|periodic_|three_market|two_market)/,
  console: /^test_(data_console|etf_stock_close_update|stock_download_status|etf_shared)/,
  treasury: /^test_treasury_/
};

/** 手写路径只能模拟影响，不能覆盖真正执行时从 Git 取得的改动。 */
export function options([mode = "auto", ...args]) {
  requireItem(scopes.includes(mode), "未知检查范围");
  const files = [];
  let preview = false, base;
  while (args.length) {
    const arg = args.shift();
    if (arg === "--plan") preview = true;
    else if (arg === "--base" && !base && args[0] && !args[0].startsWith("-")) base = args.shift();
    else if (arg && !arg.startsWith("-")) {
      const name = path.normalize(arg);
      requireItem(!path.isAbsolute(name) && !/^(\.\.?($|\/)|\.local-)/.test(name), "请提供仓库内的相对路径");
      files.push(name);
    }
    else throw new Error("参数无效。支持 --plan 或 --base <本地提交>");
  }
  requireItem(!base || mode === "auto", "--base 只用于自动选择检查");
  requireItem(!files.length || (preview && mode === "auto" && !base), "指定示例路径只能用于 check -- --plan 路径");
  return {mode, preview, base, files};
}

/** 分开读取两层差异，保留暂存后反向修改、删除和重命名的旧路径。不拉取远端。 */
export function changes(base, cwd = process.cwd()) {
  const git = (...args) => execFileSync("git", ["--no-optional-locks", ...args],
    {cwd, encoding:"utf8", maxBuffer:16 * 1024 * 1024, env:{...process.env, GIT_NO_LAZY_FETCH:"1"}});
  const diff = (...args) => git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", ...args, "--");
  let ref;
  if (base) {
    ref = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").trim();
    requireItem(/^[0-9a-f]{40,64}$/.test(ref), "基线必须是本地提交");
  }
  const paths = [diff(), diff("--cached"), git("ls-files", "--others", "--exclude-standard", "-z")];
  if (ref) paths.push(diff(ref, "HEAD"));
  return {ref, files:[...new Set(paths.flatMap(s => s.split("\0")).filter(Boolean))].sort()};
}

function inArea(key, group) {
  if (group === "overview") return key.startsWith("overview/");
  if (group === "console") return key.startsWith("data-console/");
  if (["stock-query/search","stock-query/download"].includes(key)) return group === "stock" || group === "etf";
  if (group === "etf") return /^(fund-flows\/|stock-query\/etf-)/.test(key);
  return group === "stock" && key.startsWith("stock-query/") && !key.startsWith("stock-query/etf-");
}

function areasOf(file) {
  // 桌面端首页文件承载四个页面，不能因文件名以 index 开头只检查行情总览。
  if (file === "apps/desktop/index.html") return [];
  if (file.endsWith("/price_formulas.py")) return ["overview", "stock", "etf"];
  if (/\/(szse_archive\.py|[Ss]tockLookup(Page|Client)?\.(tsx?|css))$/.test(file)) return ["stock", "etf"];
  if (/\/treasury_yields\//.test(file)) return ["treasury"];
  if (/\/data_?console/i.test(file)) return ["console"];
  if (/\/(use)?etf/i.test(file)) return ["etf"];
  if (/\/stock/i.test(file)) return ["stock"];
  if (/\/(index|activity|overview|periodic|after_close|periods|range_calculations|productionoverview|use(stored)?overview|bse)/i.test(file)) return ["overview"];
  return [];
}

function forFile(plan, file, mapped) {
  const {groups, suites, python, node, browser} = plan;
  if (threeMarketPaths.has(file)) browser.add("bse");
  if (/^(docs|design)\/|\.md$/.test(file)) {
    if (/^docs\/(Project-Map|Metric-Comparison|Update-Mechanism|System-Architecture|guide-assets)\//.test(file)) browser.add("map");
    return;
  }
  if (file === "package.json" || file.startsWith("tools/checks/")) {
    if (file === "tools/checks/browser.mjs") browser.add("map");
    return suites.add("tools");
  }
  const name = path.basename(file);
  if (file.startsWith("python/tests/") && unitPattern.test(name) && existsSync(file)) {
    python.add(name);
    if (name === "test_hot_reload.py") browser.add("entry");
    return;
  }
  if (file.startsWith("apps/desktop/scripts/") && nodePattern.test(name) && existsSync(file)) {
    node.add(name);
    return;
  }
  if (/^(contracts\/|tools\/contracts\/|python\/src\/pmi\/http_contract\/)/.test(file)) {
    suites.add("contracts");
    suites.add("build");
    return suites.add("shared");
  }
  if (/^(\.run\/|\.vscode\/|TheWolf-daily\.command|python\/(run_backend|src\/pmi\/(hot_reload|managed\w*|runtime_sources))\.py|apps\/desktop\/scripts\/(start_|daily_|frontend|managed|hot_reload|browser_entry_cache))/.test(file)) {
    suites.add("startup");
    browser.add("entry");
    return;
  }
  if (!/^(apps\/desktop\/|python\/|tools\/)/.test(file)) return;
  if (file.startsWith("apps/desktop/")) suites.add("types");
  const selected = areasOf(file);
  if (selected.length) {
    for (const group of selected) {
      groups.add(group);
      if (!mapped) plan.unmapped.add(group);
    }
  } else {
    // 全局入口、通用存储、共享夹具等可能影响多个调用方，不能当作纯文档放过。
    suites.add("shared");
    if (/\/(api|http_|service|storage\/)|apps\/desktop\//.test(file)) suites.add("contracts");
    if (file.startsWith("apps/desktop/")) suites.add("build");
  }
}

/** 选中直接引用和一层关联功能。按模块去重，固定入口只能由 fixed / full 明确选中。 */
export function makePlan(map, mode, files = []) {
  const plan = {mode, files, groups:new Set(), unmapped:new Set(), direct:new Set(), related:new Set(),
    python:new Set(), node:new Set(), suites:new Set(), browser:new Set(), fixed:mode === "fixed" || mode === "full"};
  if (mode === "fixed" || mode === "docs") return plan;
  const {groups, suites, direct, related, python, node, browser} = plan;
  if (mode === "full") {
    for (const name of ["tools","shared","contracts","build","startup"]) suites.add(name);
    browser.add("map");
    browser.add("bse");
  } else if (mode === "auto") {
    const index = featureIndex(map);
    for (const file of files) {
      for (const key of index.get(file) ?? []) direct.add(key);
      forFile(plan, file, index.has(file));
    }
  } else {
    groups.add(mode);
    plan.unmapped.add(mode);
    if (mode === "overview") browser.add("bse");
  }
  if (suites.has("shared")) {
    for (const group of areas) groups.add(group);
    browser.add("entry");
  }
  if (suites.has("startup")) {
    python.add("test_b1_managed.py");
    python.add("test_hot_reload.py");
    browser.add("entry");
  }
  for (const key of map.routes.keys()) {
    if (suites.has("shared") || [...plan.unmapped].some(area => inArea(key, area))) direct.add(key);
  }
  for (const key of direct) {
    for (const other of map.routes.get(key).feature.alsoCheck) if (!direct.has(other)) related.add(other);
  }
  for (const key of [...direct,...related]) {
    for (const name of map.routes.get(key).feature.tests) {
      map.testFile(name);
      (name.endsWith(".py") ? python : node).add(name);
    }
  }
  for (const name of readdirSync("python/tests")) {
    if (unitPattern.test(name) && (suites.has("shared") || [...groups].some(g => groupTests[g].test(name)))) python.add(name);
  }
  if (areas.some(group => groups.has(group))) {
    suites.add("types");
    suites.add("contracts");
    for (const group of areas) if (groups.has(group)) browser.add(group);
    for (const key of direct) {
      if (key.startsWith("fund-flows/")) browser.add("flow");
      if (key.startsWith("stock-query/etf-")) browser.add("etf");
    }
    if ([...direct,...related].some(k => k.startsWith("data-console/"))) browser.add("console");
  }
  if (suites.has("build")) suites.add("types");
  if (suites.has("types") || suites.has("startup") || suites.has("shared")) {
    for (const name of readdirSync("apps/desktop/scripts")) if (nodePattern.test(name)) node.add(name);
  }
  return plan;
}

/** 真实固定端口用例不进入自动、按功能或普通生命周期检查。 */
export function pythonModules(plan) {
  return [...plan.python].sort().flatMap(name => name === "test_b1_managed.py"
    ? ["test_b1_managed.ConfigTests", "test_b1_managed.LifecycleTests"] : [name.slice(0,-3)]);
}

/** 运行和预览共用同一份计划，预览另列可定位的测试模块。 */
export function describe(plan, map, preview) {
  const lines = [];
  const names = keys => [...map.byPage.values()].map(items => {
    const selected = items.filter(r => keys.has(r.key));
    return selected.length && selected[0].page.name + "（" + selected.map(r => r.feature.name).join("、") + "）";
  }).filter(Boolean).join(" · ");
  if (plan.mode === "auto") lines.push(plan.files.length ? `按 ${plan.files.length} 个路径选择检查` : "未发现改动，仅检查文档和 Git 差异");
  if (plan.direct.size) lines.push("直接涉及  " + names(plan.direct));
  if (plan.related.size) lines.push("一起核对  " + names(plan.related));
  if (plan.direct.size) {
    const docs = new Set(["docs/Acceptance-Checklist.md#impact", "docs/Project-Map/index.html"]);
    for (const key of [...plan.direct, ...plan.related]) docs.add("docs/" + map.routes.get(key).feature.ref[1].split("#")[0]);
    lines.push("对照文档  " + [...docs].join(" · "));
  }
  const jobs = [];
  if (plan.mode !== "fixed") jobs.push("项目地图与本地链接");
  if (plan.suites.has("tools")) jobs.push("检查工具自测");
  if (plan.fixed) jobs.push("固定入口（需独占 5173 / 8000）");
  if (plan.python.size) jobs.push("Python " + plan.python.size + " 个模块");
  if (plan.node.size) jobs.push("Node " + plan.node.size + " 个文件");
  if (plan.suites.has("types")) jobs.push("类型");
  if (plan.suites.has("contracts")) jobs.push("契约");
  if (plan.suites.has("build")) jobs.push("临时构建");
  const labels = {map:"离线地图", entry:"启动与重连", stock:"个股", etf:"单只 ETF", console:"数据控制台",
    flow:"大资金动向", overview:"行情总览", bse:"三市与周期更新"};
  if (plan.browser.size) jobs.push("浏览器 " + [...plan.browser].map(id => labels[id]).join("、"));
  if (plan.mode === "full" || plan.mode === "auto") jobs.push("Git 差异");
  lines.push("计划执行  " + jobs.join(" · "));
  if (!plan.fixed && plan.python.has("test_b1_managed.py")) lines.push("固定端口用例未选中，检查此入口请单独运行 npm run check:fixed");
  if (preview && plan.python.size) lines.push(pythonModules(plan).join(" "));
  if (preview && plan.node.size) lines.push([...plan.node].sort().join(" "));
  return lines.join("\n");
}
