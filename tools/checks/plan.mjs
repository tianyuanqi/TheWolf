/** 预览和执行共用同一份计划。业务检查只依赖代码路径和实际测试目录。 */
import { ok as requireItem } from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { posix as path } from "node:path";

// 同前缀的测试随目录发现。跨页下载和控制台共用回执、历史补缺和已保存的读数。
const downloads = /^(data_console|etf_(query_|shared|history_sync|manager_nav|price_change|stock_close_update))/;
const stockQueries = /^(stock_(lookup|catalog_|download_status|on_demand|finance_local|research)|szse_price_recovery)/;
const groups = {
  stock: {
    label:"个股", browser:["stock","console"],
    tests:[downloads, /^(stock_|szse_price_recovery|retire_szse_chart|run_log|overview_history)/]
  },
  etf: {
    label:"ETF 与大资金动向", browser:["etf","flow","console","stock"],
    tests:[stockQueries, /^(etf_|sqlite_etf|data_console|overview_history|legacy_restore)/]
  },
  console: {
    label:"数据控制台", browser:["console","stock","etf"],
    tests:[downloads, stockQueries, /^stock_(exchange_reports|filing_extraction|quarter_eps)/]
  },
  overview: {
    label:"行情总览", browser:["overview","bse","console","flow"],
    tests:[downloads, /^(overview_|index_|activity_|market_|bse_|combined_|periodic_|three_market|two_market|stock_lookup)/,
      /^sqlite_(market|storage|ranges|original_sync|writer_runtime)/,
      /^etf_(flow_(calculation|context|view|revision)|notice_replay)/]
  },
  treasury: {
    label:"美债与存储恢复", browser:[],
    tests:[/^treasury_/]
  }
};
export const scopes = ["auto", ...Object.keys(groups), "docs", "fixed", "full"];
const unitPattern = /^test_([a-zA-Z0-9_]+)\.py$/;
const nodePattern = /^[\w.-]+\.test\.[cm]js$/;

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

/** 先认模块目录，再认扁平目录中的文件族。共用实现同时选中各调用方。 */
function modulesFor(name) {
  // 共用的价格、目录和下载入口要覆盖两类标的。
  if (name === "price_formulas.py") return ["overview","stock","etf"];
  if (name === "data_console.py") return ["console","stock","etf"];
  if (/^stock_lookup\/(repository|sources|sse_prices)\.py$/.test(name)) return ["stock","etf"];
  if (name.includes("/")) {
    const dir = name.split("/")[0];
    if (dir === "stock_lookup") return ["stock"];
    if (dir === "etf_query" || dir === "etf_flow") return ["etf"];
    if (dir === "treasury_yields") return ["treasury"];
    if (dir === "activity") return ["overview"];
    return [];
  }
  if (/^(etf_stock_close_update|szse_archive\.py|stockLookup(Page|Client)?\.)/i.test(name)) return ["stock","etf"];
  if (name === "index_catalog.py") return ["overview","etf"];
  if (/^(data_?console|operation_session)/i.test(name)) return ["console"];
  if (/^((use)?etf|sqlite_etf)/i.test(name)) return ["etf"];
  if (/^(stock|szse_price_recovery)/i.test(name)) return ["stock"];
  if (/^(index[_a-z]|activity|overview|periodic|after_close|periods|range_calculations|bse|three_market|two_market|market_activity$)/i.test(name)) return ["overview"];
  if (/^(ProductionOverview|use(Stored)?Overview)/.test(name)) return ["overview"];
  return [];
}

function forFile(plan, file) {
  const {suites, python, node, browser} = plan;
  if (/^(docs|design)\/|\.md$/.test(file)) {
    if (/^docs\/(Project-Map|Metric-Comparison|Update-Mechanism|System-Architecture|guide-assets)\//.test(file)) plan.mapBrowser = true;
    return suites.add("docs");
  }
  if (file === "package.json" || file === ".gitignore" || file.startsWith("tools/checks/")) {
    if (/\/(browser|map|docs)\.mjs$/.test(file)) plan.mapBrowser = true;
    suites.add("docs");
    return suites.add("tools");
  }
  if (/^(\.run\/|\.vscode\/|TheWolf-daily\.command$)/.test(file) ||
      /^python\/(run_backend|src\/pmi\/(hot_reload|managed\w*|runtime_sources))\.py$/.test(file) ||
      /^apps\/desktop\/scripts\/(start_|daily_|frontend|managed|hot_reload|browser_entry_cache)/.test(file)) {
    if (/\/(hot_reload|runtime_sources)\.py$/.test(file)) plan.groups.add("overview");
    return suites.add("startup");
  }
  if (/^(contracts\/|tools\/(contracts|migrations|benchmarks)\/)/.test(file) ||
      /^python\/src\/pmi\/(http_contract\/|market_data\/storage\/|api\.py$|service\.py$)/.test(file) ||
      /^apps\/desktop\/(index\.html|package(-lock)?\.json|vite\.config\.ts|tsconfig\.json)$/.test(file) ||
      /^apps\/desktop\/src\/(App\.tsx|main\.tsx|apiClient\.ts|Workspace\.tsx|styles\.css)$/.test(file)) {
    return suites.add("shared");
  }
  const match = file.match(/^(?:python\/(?:src\/pmi\/(?:market_data\/)?|tests\/)|apps\/desktop\/(?:src|scripts)\/|tools\/)(.+)$/);
  const name = match?.[1] ?? "";
  // 跨组共用的历史起点、金融公式热更新边界和周期额度，按受影响的实现补查。
  if (name === "treasury_yields/model.py") python.add("test_overview_history");
  if (name === "price_formulas.py") python.add("test_hot_reload");
  if (name === "periodic_budget.py") {
    for (const test of ["test_etf_flow_runtime","test_etf_flow_http","test_legacy_restore"]) python.add(test);
  }
  const unit = file.startsWith("python/tests/") && unitPattern.exec(name);
  const isNode = file.startsWith("apps/desktop/scripts/") && nodePattern.test(name);
  const directTest = (unit || isNode) && existsSync(file);
  if (directTest) {
    if (unit) python.add(name.slice(0,-3));
    else node.add(name);
    if (name === "test_hot_reload.py") browser.add("entry");
  }
  const selected = unit && unit[1].startsWith("treasury_") ? ["treasury"] : modulesFor(unit ? unit[1] : name);
  if (selected.length) {
    for (const group of selected) plan.groups.add(group);
  } else if (!directTest) {
    plan.fallback.add(file);
    suites.add("shared");
  }
}

/** 共享代码和未知路径覆盖所有隔离业务组。固定入口只能由 fixed / full 明确选中。 */
export function makePlan(mode, files = []) {
  const plan = {mode, files, groups:new Set(), fallback:new Set(), python:new Set(), node:new Set(),
    suites:new Set(), browser:new Set(), mapBrowser:false, fixed:mode === "fixed" || mode === "full"};
  const {suites, python, node, browser} = plan;
  if (mode === "fixed") return plan;
  if (mode === "docs" || (mode === "auto" && !files.length)) {
    suites.add("docs");
    return plan;
  }
  if (mode === "full") {
    for (const name of ["tools","docs","shared"]) suites.add(name);
    plan.mapBrowser = true;
  } else if (mode === "auto") {
    for (const file of files) forFile(plan, file);
  } else {
    plan.groups.add(mode);
  }
  const shared = suites.has("shared");
  if (shared) {
    for (const group of Object.keys(groups)) plan.groups.add(group);
    suites.add("build");
    suites.add("startup");
  }
  if (suites.has("startup")) {
    python.add("test_b1_managed");
    python.add("test_etf_flow_managed");
    python.add("test_hot_reload");
    browser.add("entry");
  }
  const selected = [...plan.groups].map(group => groups[group]);
  for (const group of selected) for (const name of group.browser) browser.add(name);
  if (selected.some(group => group.browser.length)) {
    suites.add("types");
    suites.add("contracts");
  }
  const patterns = selected.flatMap(group => group.tests);
  if (patterns.length) {
    for (const name of readdirSync("python/tests")) {
      const unit = unitPattern.exec(name);
      if (unit && (shared || patterns.some(pattern => pattern.test(unit[1])))) python.add(name.slice(0,-3));
    }
  }
  // 美债的存储与恢复验证不依赖文件名前缀。缺失时让 unittest 明确报错。
  if (plan.groups.has("treasury")) {
    for (const name of ["test_sqlite_integrity","test_sqlite_original_sync","test_sqlite_import","test_sqlite_writer_runtime"]) python.add(name);
    if (!python.has("test_index_series_runtime")) python.add("test_index_series_runtime.RecoveryTests");
  }
  // unittest 运行整个模块会顺带占用固定端口。固定用例在执行器中单独检查端口后运行。
  if (python.delete("test_b1_managed")) {
    python.add("test_b1_managed.ConfigTests");
    python.add("test_b1_managed.LifecycleTests");
  }
  if (suites.has("types") || suites.has("startup")) {
    for (const name of readdirSync("apps/desktop/scripts")) if (nodePattern.test(name)) node.add(name);
  }
  return plan;
}

/** 区分指定模块、共用代码和无法识别的路径，不把兜底显示成精确命中。 */
export function describe(plan, preview) {
  const lines = [];
  const {mode, suites, fallback, python, node} = plan;
  if (mode === "auto") lines.push(plan.files.length ? "按 " + plan.files.length + " 个路径选择检查" : "未发现改动，仅检查文档和 Git 差异");
  if (fallback.size) {
    lines.push("未识别模块，已兜底检查全部隔离业务组  " + [...fallback].join("、"));
  } else if (suites.has("shared") && mode === "auto") {
    lines.push("涉及共用代码，检查全部隔离业务组");
  }
  if (plan.groups.size) lines.push("检查范围  " + [...plan.groups].map(g => groups[g].label).join(" · "));
  const jobs = [];
  if (plan.fixed) jobs.push("固定入口（需独占 5173 / 8000）");
  if (python.size) jobs.push("Python " + python.size + " 组（模块或测试类）");
  if (node.size) jobs.push("Node " + node.size + " 个文件");
  if (suites.has("types")) jobs.push("类型");
  if (suites.has("contracts")) jobs.push("契约");
  if (suites.has("build")) jobs.push("临时构建");
  const labels = {entry:"启动与重连", stock:"个股", etf:"单只 ETF", console:"数据控制台",
    flow:"大资金动向", overview:"行情总览", bse:"三市与周期更新"};
  if (plan.browser.size) jobs.push("浏览器 " + Object.keys(labels).filter(id => plan.browser.has(id)).map(id => labels[id]).join("、"));
  if (mode === "full" || mode === "auto") jobs.push("Git 差异");
  if (suites.has("tools")) jobs.push("检查工具自测");
  if (suites.has("docs")) jobs.push("独立核对项目地图与本地链接");
  if (plan.mapBrowser) jobs.push("离线地图浏览器检查");
  lines.push("计划执行  " + jobs.join(" · "));
  if (!plan.fixed && python.has("test_b1_managed.LifecycleTests")) lines.push("不占用固定端口，固定入口请单独运行 npm run check:fixed");
  if (preview && python.size) lines.push([...python].sort().join(" "));
  if (preview && node.size) lines.push([...node].sort().join(" "));
  return lines.join("\n");
}
