"use strict";

// 以文件和可检索的符号定位，避免源码增删几行就把读者引到别处。
const evidenceFiles = {
  webApi: ["web/__init__.py", "def create_app("],
  webLocal: ["web/local.py", "def credential("],
  webHealth: ["web/__init__.py", "def health("],
  webModels: ["web/models.py", "class Health("],
  webClient: ["web/client.ts", "async function request<"],
  webTasks: ["web/Jobs.tsx", "function JobProvider"],
  webPill: ["web/Jobs.tsx", "function JobStatusPill("],
  webJobDialog: ["web/Jobs.tsx", "function JobDialog("],
  webOverview: ["web/Overview.tsx", "function Overview("],
  webIndexCards: ["web/OverviewCards.tsx", "function IndexCards("],
  webOverviewChart: ["web/OverviewChart.tsx", "function OverviewChart("],
  webAnchors: ["web/OverviewControls.tsx", "function AnchorControls("],
  webPercentile: ["web/OverviewCards.tsx", "function PercentileCard("],
  webNational: ["web/OverviewCards.tsx", "function NationalCard("],
  webFlows: ["web/Flows.tsx", "function Flows("],
  webStock: ["web/Stock.tsx", "function Stock("],
  webStockChart: ["web/StockChart.tsx", "export function StockChart("],
  webStockSections: ["web/StockSections.tsx", "export function StockDividendsCard("],
  webFund: ["web/Etf.tsx", "function Etf("],
  webEtfChart: ["web/EtfChart.tsx", "export function EtfChart("],
  webEtfSections: ["web/EtfSections.tsx", "export function EtfTrackingSection("],
  webLookup: ["web/Lookup.tsx", "function Lookup("],
  webConsole: ["web/Console.tsx", "function Console("],
  webConsoleRecords: ["web/ConsoleRecords.tsx", "export function ConsoleRecords("],
  webConsoleDialogs: ["web/ConsoleDialogs.tsx", "export function PlanDialog("],
  webContract: ["web.openapi.json", "/api/health"],
  webTypes: ["web.d.ts", "export interface paths"],
  r3Update: ["services/__init__.py","def update("],
  r3Batch: ["services/__init__.py","def preview_batch("],
  r3Boundary: ["services/planning.py","def sz_boundary("],
  r3SzGroups: ["sources/exchange.py","def sz_price_requests("],
  r3Due: ["services/common.py","def due_quarters("],
  r3Scope: ["sources/core.py","def request_scope("],
  r3Performance: ["services/etf.py","def performance("],
  r3Plan: ["services/planning.py","def requests_for("],
  r3Retry: ["services/runner.py","def retry("],
  r4Cancel: ["services/runner.py","def cancel("],
  r4Pacing: ["services/runner.py","class _SzsePace:"],
  r4Runner: ["services/runner.py","def _process("],
  r4Notices: ["services/planning.py","def notice_requests("],
  r4Watch: ["services/catalog.py","def watchlist("],
  r3Catalog: ["services/catalog.py","def search("],
  r3Chart: ["services/overview.py","def chart("],
  r6IndexDates: ["services/overview.py","def index_dates("],
  r6Timestamps: ["services/overview.py","def timestamps("],
  r6Market: ["services/overview.py","def market("],
  r3Turnover: ["services/overview.py","def turnover("],
  r6MarketBars: ["services/overview.py","def turnover_bars("],
  r6Percentile: ["services/overview.py","def turnover_percentile("],
  r6Anchors: ["services/overview.py","def anchors("],
  r6Save: ["services/overview.py","def save_anchors("],
  r6Team: ["services/overview.py","def national_team("],
  r6Plan: ["services/__init__.py","def preview_overview("],
  r3Valuation: ["services/stock.py","def valuations("],
  r3Capital: ["services/stock.py","def _capital("],
  stockMetrics: ["services/stock.py","def metrics("],
  stockTurnover: ["services/stock.py","def turnover_series("],
  stockAnchors: ["services/stock.py","def save_anchors("],
  r3Finance: ["services/finance.py","def trends("],
  dividendSummary: ["services/finance.py","def dividend_summary("],
  r3Reports: ["services/__init__.py","def load_reports("],
  r3Daily: ["services/etf.py","def series("],
  etfSummary: ["services/etf.py","def summary("],
  etfPerfRanges: ["services/etf.py","def performance_ranges("],
  poolsForSecurity: ["services/pools.py","def pools_for_security("],
  r3Pool: ["services/flows.py","def workbench("],
  flowTotals: ["services/etf.py","def pool_totals("],
  flowPools: ["services/pools.py","def set_home("],
  flowEvents: ["services/events.py","def _event("],
  flowTurnover: ["services/flows.py","def _aggregate("],
  webPoolManager: ["web/FlowsPoolDialog.tsx","function FlowsPoolDialog("],
  webEvents: ["web/FlowsEventsRail.tsx","function FlowsEventsRail("],
  webFlowChart: ["web/FlowsChart.tsx","function FlowsChart("],
  r3Inventory: ["services/console.py","def inventory("],
  r3Quota: ["services/console.py","def balances("],
  r6ConsoleRecords: ["services/console.py","def records("],
  r6ConsoleDelete: ["services/console.py","def delete_records("],
  sourceHttp: ["sources/core.py","def _response_body("],
  sourceSession: ["sources/core.py","def https_session("],
  sourceManagerTables: ["sources/manager_tables.py","class NavSource:"],
  sourceEtfReports: ["sources/etf_reports.py","def extract_report("],
  sourceRun: ["sources/core.py","def run("],
  sourceIndex: ["sources/mairui.py","def index_history("],
  sourceCatalog: ["sources/mairui.py","def catalog("],
  sourcePrice: ["sources/mairui.py","def stock_history("],
  sourceCapital: ["sources/mairui.py","def capital("],
  sourceFinance: ["sources/mairui.py","def finance("],
  sourceDividends: ["sources/mairui.py","def dividends("],
  sourceNav: ["sources/mairui.py","def nav("],
  sourceProfile: ["sources/mairui.py","def profile("],
  sourceEtfPrice: ["sources/exchange.py","def etf_history("],
  sourceShares: ["sources/exchange.py","def shares("],
  sourceTurnover: ["sources/exchange.py","def turnover("],
  sourceManagers: ["sources/managers.py","def gap("],
  sourceReports: ["sources/disclosures.py","def report("],
  sourceNotices: ["sources/disclosures.py","def notices("],
  sourceConversion: ["sources/disclosures.py","def conversion("],
  sourceBusiness: ["sources/f10.py","def business("],
  sourceIndustry: ["sources/f10.py","def industry("],
  sourcePeers: ["sources/f10.py","def peers("],
  storeSchema: ["store/schema.py","SCHEMA ="],
  storeOriginal: ["store/originals.py","def save_original("],
  storeHistory: ["store/facts.py","def latest("],
  storeJobs: ["store/jobs.py","def retry("],
  storeQuota: ["store/quota.py","def preview("],
  storeSend: ["store/quota.py","def record_send("],
  stockSupplement: ["services/stock.py","def supplements("],
  etfMaterials: ["services/etf.py","def materials("],
  etfRatio: ["services/etf.py","def _ratio("],
  etfTotals: ["services/etf.py","def totals("],
  etfInstitution: ["services/etf.py","def institution("],
  historyYears: ["services/__init__.py","def set_years("]
};

function evidencePath(file) {
  if (file.endsWith(".py")) return "python/src/pmi/" + file;
  if (file.endsWith(".openapi.json")) return "contracts/" + file;
  return "apps/desktop/src/" + file;
}

function fileLinks(keys) {
  return `<div class="evidence"><span>实现依据</span>${keys.map(key => {
    const [file, symbol] = evidenceFiles[key];
    const path = evidencePath(file);
    return `<a href="../../${path}" title="${path} · ${symbol}" target="_blank" rel="noopener">
      ${file} <b>${symbol}</b> ↗</a>`;
  }).join("")}</div>`;
}

function sourceURL(source, part = "request", item = "") {
  return `#source/${source.id}/${part}${item ? "/" + item : ""}`;
}

function metricURL(metric, part = "display") {
  return `#metric/${metric.id}/${part}`;
}

function sourceFor(metric) {
  return sourceList.find(source => source.id === metric.source);
}

function textHTML(input) {
  return String(input).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

function sourceRef(source) {
  if (source.local && source.feature.startsWith("data-console/")) {
    const [label, path] = routes.get(source.feature).feature.ref;
    return `<a class="doc" href="../${path}" target="_blank" rel="noopener">${label} ↗</a>
      <a class="doc" href="../Architecture-V0.1.md#数据控制台" target="_blank" rel="noopener">控制台数据流 ↗</a>`;
  }
  if (source.local) return `<a class="doc" href="../Data-Model-V0.1.md#data-reading" target="_blank" rel="noopener">本地读取规则 ↗</a>`;
  return `<a class="doc" href="../Data-Sources-V0.1.md#${source.guide || "数据源清单"}" target="_blank" rel="noopener">来源清单 ${Object.values(source.refs).join(" / ")} ↗</a>`;
}

// 仅使用清单中的地址和文本拼装站内链接，保留浏览器返回、书签及复制地址的能力。
function selectedLink(href, name, selected, cls = "", attrs = "") {
  return `<a class="${cls}" href="${href}"${selected ? ' aria-current="true"' : ""}${attrs}>${name}</a>`;
}

function jump(href, label) {
  return `<a class="wx-link" href="${href}">${label}${icon("right")}</a>`;
}

// 计算卡片、原始字段的回链和离线搜索共用同一组输入。
function metricFields(metric) {
  return metric.inputs;
}

function allMetricFields(metric) {
  return [...metricFields(metric), ...(metric.also || [])];
}

function metricUsesSource(metric, id) {
  return metric.source === id || allMetricFields(metric).some(ref => ref.startsWith(id + ":"));
}

function metricLinks(source, field) {
  return metricList.filter(m => field ? allMetricFields(m).some(ref =>
    ref.split("@")[0] === (m.source === source.id ? field : source.id + ":" + field)) : m.source === source.id)
    .map(m => jump(metricURL(m), "追溯" + m.name)).join("");
}

function information(rows) {
  return `<dl class="wx-kv">${rows.map(([name, value]) => `<dt>${name}</dt><dd>${value}</dd>`).join("")}</dl>`;
}

function references(source, keys, more = "") {
  return `<div class="wx-references">${fileLinks(keys)}${more}${sourceRef(source)}</div>`;
}

const sampleTag = '<span class="wx-tag wx-sample">合成示例</span>';

function tag(text) {
  return `<span class="wx-tag">${text}</span>`;
}

function heading(key, color, title, action = "") {
  return `<div class="wx-row"><h2>${glyph(key, color)}${title}</h2>${action}</div>`;
}

function section(title, body) {
  return `<div class="wx-div">${title ? `<h3>${title}</h3>` : ""}${body}</div>`;
}

function fold(title, body) {
  return `<details class="wx-fold"><summary>${title}</summary>${body}</details>`;
}

function vertical(active = false) {
  return `<span class="wx-line${active ? " wx-active" : ""}" aria-hidden="true">${icon("chevron")}</span>`;
}

function splitView(plot, panel, kind = "") {
  return `<div class="wx-body ${kind}">
    <div class="wx-plot">${plot}</div>
    <article class="wx-side" tabindex="-1" aria-label="所选项详情">
      <button type="button" class="wx-back wx-link" data-do="back">↑ 返回所选项</button>
      ${panel}
    </article>
  </div>`;
}

/** 两页按当前记录指回功能地图。跳转到另一页时沿用对应数据源的上次选择。 */
function detailHeader(source, metric, cross, origin = null) {
  const route = routes.get(origin?.feature || metric?.feature || source.feature);
  const target = origin || metric || metricList.find(m => m.id === cross.split("/")[1]);
  const home = target?.feature === route.key ? overviewURL(target) : "#" + route.key;
  const title = metric ? "指标溯源" : "数据源详情";
  const hint = metric ? (metric.date || source.date) + " " + sampleTag
    : `${source.exchange}<i></i><em>${source.code}</em>`;
  const label = route.page.name + " / " + route.feature.name;
  return `<header class="wx-banner">
    <button type="button" data-do="expand" aria-controls="directory" aria-label="展开侧栏"
      class="wm-openside wm-iconbtn">${icon("panel")}</button>
    <div class="wm-titles">
      <div class="wx-titleline"><h1 id="detail-title" tabindex="-1">${title}</h1>
        <button type="button" class="wx-switch" aria-haspopup="dialog" data-do="${metric ? "metrics" : "sources"}">
          ${icon("search")}查找${metric ? "指标" : "来源"}</button></div>
      <div class="wx-sub"><a href="${home}" title="回到${label}" aria-label="回到${label}"><b>${source.title}</b></a><i></i>${hint}</div>
    </div>
    <a class="wx-cross" href="${cross}">${icon(metric ? "db" : "trace")}${metric ? "数据源详情" : "指标溯源"}${icon("right")}</a>
  </header>`;
}
