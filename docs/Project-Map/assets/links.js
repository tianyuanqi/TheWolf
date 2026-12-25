"use strict";

// 以文件和可检索的符号定位，避免源码增删几行就把读者引到别处。
const evidenceFiles = {
  webApi: ["web/__init__.py", "def create_app("],
  webLocal: ["web/local.py", "def credential("],
  webHealth: ["web/__init__.py", "def health("],
  webModels: ["web/models.py", "class Health("],
  webClient: ["web/client.ts", "async function request<"],
  webTasks: ["web/Jobs.tsx", "function JobProvider"],
  webOverview: ["web/Overview.tsx", "function Overview("],
  webFlows: ["web/Flows.tsx", "function Flows("],
  webStock: ["web/Stock.tsx", "function Stock("],
  webFund: ["web/Etf.tsx", "function Etf("],
  webLookup: ["web/Lookup.tsx", "function Lookup("],
  webConsole: ["web/Console.tsx", "function Console("],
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
  r3Turnover: ["services/overview.py","def turnover("],
  r3Valuation: ["services/stock.py","def valuations("],
  r3Capital: ["services/stock.py","def _capital("],
  r3Finance: ["services/finance.py","def trends("],
  r3Reports: ["services/__init__.py","def load_reports("],
  r3Daily: ["services/etf.py","def series("],
  r3Pool: ["services/etf.py","def pool("],
  r3Inventory: ["services/console.py","def inventory("],
  r3Quota: ["services/console.py","def balances("],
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
  peerStatus: ["stock_lookup/peer_download.py","def view("],
  peerCheck: ["StockMaterials.tsx","async function readPeer"],
  peerClient: ["stockLookupClient.ts","async peerDownload"],
  localBinding: ["apiClient.ts","async fetchBound"],
  stockProfiles: ["stockLookupClient.ts","profile=stock-business-v1"],
  overviewView: ["storedViews.ts","async overview("],
  overviewRead: ["useStoredOverview.ts","views.overview("],
  overviewMarketView: ["storedViews.ts","async marketOverview("],
  poolContextStore: ["etf_flow/repository.py","context_ref ="],
  stockDayChange: ["price_formulas.py","def change_pct_v1"],
  stockAverage: ["price_formulas.py","def close_sma_v1"],
  stockLinksView: ["stock_lookup/structured_view.py","\"filings\":"],
  fundTotalUI: ["EtfQueryDetail.tsx","total.valid_days"],
  poolContextUI: ["EtfFlowPage.tsx","view.context.market"],
  poolRatios: ["etf_flow/context.py","ratio_20"],
  consoleSelect: ["data_console.py","selection("],
  consoleRead: ["data_console.py","_read_snapshot"],
  consoleDisk: ["data_console.py","measure_storage"],
  consoleInputs: ["data_console_inventory.py","class InventoryInputs"],
  consoleSize: ["data_console_inventory.py","storage_bytes"],
  consoleStocks: ["data_console_inventory.py","stock_materials"],
  consoleFunds: ["data_console_inventory.py","etf_coverage_materials"],
  consoleInventory: ["data_console_inventory.py","inventory("],
  consolePlan: ["data_console.py","_plan_items"],
  consoleStable: ["data_console.py","_planning"],
  consoleWindows: ["data_console.py","_price_windows"],
  stockWindows: ["stock_lookup/price_update.py","price_fill_dates"],
  stockCalendarEvidence: ["stock_lookup/price_update.py","def price_calendar_evidence("],
  consoleExecute: ["data_console.py","def _execute_item("],
  consoleStart: ["data_console.py","def start("],
  consoleRetry: ["data_console.py","_retry_items"],
  consoleResults: ["data_console.py","_public_run"],
  consoleItems: ["data_console.py","_item_key"],
  consoleQueue: ["data_console.py","_execute("],
  consoleMairui: ["data_console.py","_update_finance"],
  consoleDaily: ["data_console.py","_update_stock_price"],
  consoleEtf: ["data_console.py","selected_etf_records"],
  consoleRuns: ["data_console.py","def _runs("],
  quotaLocal: ["stock_lookup/mairui_quota.py","def balance("],
  quotaOld: ["stock_lookup/mairui_quota.py","def legacy_used("],
  quotaKeys: ["stock_lookup/mairui_quota.py","read_certificates("],
  consoleClient: ["dataConsoleClient.ts","async read("],
  consoleSend: ["dataConsoleClient.ts","async start("],
  consolePreview: ["dataConsoleClient.ts","preview("],
  consoleUI: ["DataConsolePage.tsx","function DataConsolePage"],
  consoleListUI: ["DataConsolePage.tsx","const {cached"],
  consoleKindsUI: ["DataConsolePage.tsx","gaps.length"],
  consolePlanUI: ["DataConsolePage.tsx","estimate.estimated"],
  consoleRunUI: ["DataConsolePage.tsx","function RunRecord"],
  consoleQuotaUI: ["DataConsolePage.tsx","certs.map"],
  consoleScopeUI: ["DataConsolePage.tsx","row.earlier"],
  consoleContract: ["openapi.yaml","/api/data-console/preview"],
  poolVersion: ["etf_flow/shared.py","def selection("],
  poolListing: ["etf_flow/shared.py","def _published_listings("],
  poolSplitFacts: ["etf_query/legacy.py","def adjustment_facts("],
  poolDay: ["etf_query/fact_selection.py","def daily_date("],
  fundFallback: ["etf_query/legacy.py","def facts("],
  fundEvidence: ["etf_query/legacy.py","def confirmed_adjustments("],
  fundFactRows: ["etf_query/download.py","def load_fact_rows("],
  fundProfileVersion: ["etf_query/identity.py","def visible_profile("],
  poolData: ["etf_flow/shared.py","def load("],
  poolSources: ["etf_flow/shared.py","_sources"],
  poolRead: ["etf_flow/view.py","def build("],
  poolConfig: ["etf_flow/model.py","required_days"],
  poolEval: ["etf_flow/calculation.py","evaluate("],
  poolMember: ["etf_flow/calculation.py","metrics("],
  poolTotals: ["etf_flow/calculation.py","cumulative("],
  poolReady: ["etf_flow/calculation.py","qualify("],
  poolC1: ["etf_flow/calculation.py","_c1("],
  poolC2: ["etf_flow/calculation.py","_c2("],
  poolContext: ["etf_flow/context.py","capture("],
  poolRuleUI: ["EtfFlowDetails.tsx","conditionState"],
  poolEventUI: ["EtfFlowDetails.tsx","view.events"],
  poolClient: ["etfFlowClient.ts","async view("],
  poolUI: ["EtfFlowPage.tsx","summary.amount_5"],
  poolMemberUI: ["EtfFlowPage.tsx","selected.metrics.shares"],
  poolHolderUI: ["EtfFlowPage.tsx","selectedReport.institution"],
  poolDetailUI: ["EtfHolderDetails.tsx","top_ten"],
  poolHolding: ["etf_flow/institutions.py","calculate_institution"],
  poolFeeder: ["etf_flow/institutions.py","combine_institution_shares"],
  poolTable: ["etf_flow/holders.py","calculate_report"],
  poolEvent: ["etf_flow/evidence.py","def public("],
  poolAdjustment: ["etf_flow/model.py","adjustment_for("],
  poolOriginal: ["etf_flow/repository.py","evidence("],
  poolLegacy: ["etf_flow/sources.py","request_for"],
  poolParse: ["etf_flow/sources.py","def parse("],
  poolBudget: ["etf_flow/budget.py","class Grant"],
  poolTransfer: ["etf_flow/transport.py","def fetch("],
  poolInput: ["storage/facts.py","def input("],
  poolStore: ["storage/etf_store.py","pool_reference("],
  poolSave: ["storage/etf_store.py","put_json"],
  poolReadRows: ["storage/etf_store.py","input_window"],
  poolSaveAdj: ["storage/facts.py","def adjustment("],
  poolAmt: ["etf_flow/repository.py","complete_amount_through"],
  poolEvidence: ["etf_flow/repository.py","def load("],
  fundHolderRows: ["etf_query/reports.py","_holder_table"],
  fundSelect: ["etf_query/view.py","_portfolio_at"],
  fundPortfolioUI: ["EtfQueryDetail.tsx","function Portfolio"],
  fundHolderUI: ["EtfQueryDetail.tsx","function Holders"],
  fundProfileUI: ["EtfQueryDetail.tsx","view.profile"],
  fundPathUI: ["EtfQueryDetail.tsx","perf.periods"],
  fundWindows: ["etf_query/performance.py","calculate("],
  fundIndexIds: ["index_catalog.py","ETF_MANUAL_DAY_K"],
  fundIndex: ["etf_query/official.py","notice_pages"],
  fundIndexRead: ["etf_query/official.py","stored_notice_entries"],
  fundNotices: ["etf_query/share_review.py","index_reviews"],
  fundEvent: ["etf_query/share_review.py","notice_event"],
  fundReview: ["etf_query/share_review.py","review_saved_indexes"],
  fundReviewUI: ["EtfQueryDetail.tsx","FlowEvidence"],
  fundPDF: ["etf_query/reports.py","extract_report"],
  fundProfile: ["etf_query/profile.py","profile_tables"],
  fundBenchmark: ["etf_query/benchmark.py","history("],
  fundAssign: ["etf_query/benchmark.py","assignments"],
  fundPath: ["etf_query/performance.py","performance_window"],
  fundStep: ["etf_query/performance.py","_nav_step"],
  fundDetails: ["etf_query/view.py","project("],
  fundPortfolio: ["etf_query/view.py","_portfolio("],
  fundHolders: ["etf_query/view.py","_holders("],
  fundDocUI: ["EtfQueryDetail.tsx","view.notices"],
  fundSaveBatch: ["etf_query/download.py","save_batch("],
  fundSaveFacts: ["etf_query/download.py","append_facts"],
  fundChanges: ["etf_query/download.py","def daily_changes("],
  fundTask: ["etf_query/official.py","OfficialSources"],
  fundBudget: ["etf_query/official.py","before_send"],
  fundWindow: ["etf_query/history.py","window("],
  fundGaps: ["etf_query/history.py","save_checkpoint"],
  fundSync: ["etf_query/daily.py","sync("],
  fundKline: ["etf_query/daily.py","sh_prices"],
  fundScale: ["etf_query/daily.py","sh_scale"],
  fundShares: ["etf_query/daily.py","sh_share"],
  fundLate: ["etf_query/daily.py","pending_shares"],
  fundSzRows: ["etf_query/szse_daily.py","_sz_records"],
  fundSzOriginal: ["etf_query/szse_daily.py","def restore_sz_price_references("],
  fundSzRange: ["etf_query/szse_daily.py","def _valid_price_range("],
  fundSzBackfill: ["etf_query/szse_daily.py","def saved_sz_price_references("],
  fundSzTable: ["etf_query/szse_daily.py","_sz_rows"],
  fundPriceRef: ["etf_query/performance.py","_price_reference"],
  fundDisplay: ["etf_query/fact_selection.py","display_facts"],
  fundDaily: ["etf_query/performance.py","daily_rows"],
  fundFlowTotals: ["etf_query/performance.py","_flow_totals"],
  fundScope: ["etf_query/view.py","_share_units"],
  fundRead: ["etf_query/view.py","read_view"],
  fundContext: ["etf_query/view.py","prepare_daily"],
  fundConversion: ["etf_query/share_review.py","conversion("],
  fundQuoteUI: ["EtfQueryDetail.tsx","function Quotes"],
  fundShareUI: ["EtfQueryDetail.tsx","raw_change"],
  fundNavUI: ["EtfQueryDetail.tsx","nav_history"],
  fundHistUI: ["EtfQueryChart.tsx","EtfQueryChart"],
  fundManager: ["etf_query/manager.py","nav_pages"],
  fundCompany: ["etf_query/manager.py","SOURCES ="],
  navHuatai: ["etf_query/manager.py","_huatai_rows"],
  navSouthern: ["etf_query/manager.py","_southern_rows"],
  navHarvest: ["etf_query/manager.py","_js_rows"],
  navHX: ["etf_query/manager.py","_hx_rows"],
  navMap: ["etf_query/manager.py","harvest_id"],
  fundPCF: ["etf_query/official.py","pcf_rows"],
  fundSzPCF: ["etf_query/pcf.py","history("],
  fundRates: ["etf_query/performance.py","apply_currencies"],
  fundReports: ["etf_query/reports.py","report"],
  fundFactCheck: ["etf_query/fact_integrity.py","validate"],
  fundReceipt: ["etf_query/receipts.py","sse_page"],
  catalogSh: ["stock_lookup/exchanges.py","sh_catalog"],
  catalogSz: ["stock_lookup/exchanges.py","sz_catalog"],
  catalogBj: ["stock_lookup/daily.py","bse_catalog"],
  catalogCheck: ["stock_lookup/catalog.py","read_catalog"],
  catalogSave: ["stock_lookup/repository.py","refresh("],
  catalogFind: ["stock_lookup/repository.py","search("],
  catalogUI: ["StockLookupPage.tsx","catalog.catalog_count"],
  catalogRead: ["stockLookupClient.ts","catalog("],
  fundCollect: ["etf_query/catalog.py","collect_catalog"],
  fundSave: ["etf_query/catalog.py","publish_catalog"],
  fundSh: ["etf_query/catalog.py","sh_funds"],
  fundSz: ["etf_query/catalog.py","sz_funds"],
  watchList: ["stock_lookup/repository.py","set_favorite"],
  watchVisit: ["stock_lookup/repository.py","record_visit"],
  watchPrices: ["stock_lookup/watch_quotes.py","read_quotes"],
  watchUI: ["StockLookupPage.tsx","favorites?.length"],
  jobStart: ["stock_lookup/structured_service.py","def start("],
  jobPlans: ["stock_lookup/service.py","_plan("],
  jobItems: ["StockMaterials.tsx","part.count"],
  jobStatus: ["stock_lookup/price_update.py","price_status"],
  jobCoverage: ["stock_lookup/download_status.py","set_page_result"],
  jobReasons: ["stock_lookup/download_status.py","finance_notes"],
  jobMaterials: ["stock_lookup/download_status.py","explain_materials"],
  jobRecheck: ["stock_lookup/exchange_capital.py","PUBLICATION_WAITS"],
  etfJob: ["etf_query/download.py","class EtfDownloads"],
  etfMeter: ["etf_query/download.py","request_meter"],
  etfViewUI: ["EtfQueryDetail.tsx","EtfQueryDetail"],
  etfClient: ["stockLookupClient.ts","etfView("],
  filingSh: ["stock_lookup/sse_reports.py","index_url"],
  filingBj: ["stock_lookup/bse_reports.py","index_page"],
  knownTime: ["stock_lookup/financial_dates.py","before_close"],
  finAtClose: ["stock_lookup/finance_results.py","close_reports"],
  finVersion: ["stock_lookup/finance_results.py","publish_results"],
  finCalc: ["stock_lookup/research_finance.py","financial_history"],
  finQuarter: ["stock_lookup/quarter_trend.py","QuarterTrend"],
  finChange: ["stock_lookup/research_finance.py","yoy("],
  finUI: ["StockDetailCharts.tsx","FinanceChart"],
  stockLimit: ["stock_lookup/mairui_quota.py","reserve("],
  finRequest: ["stock_lookup/structured_service.py","api-mairui:"],
  stockDisclosure: ["stock_lookup/structured_service.py","api-links:"],
  bizFlow: ["stock_lookup/business_f10.py","collect("],
  bizReceipt: ["stock_lookup/business_f10.py","receipt("],
  bizUse: ["stock_lookup/business_f10.py","source_report"],
  bizSave: ["stock_lookup/structured_service.py","_refresh_business"],
  bizUI: ["StockResearch.tsx","function Business"],
  peerPage: ["StockResearch.tsx","function PeerPanel"],
  peerInput: ["stock_lookup/f10_source.py","metric_batch"],
  peerMember: ["stock_lookup/f10_source.py","member_table"],
  peerJob: ["stock_lookup/peer_download.py","_metric_inputs"],
  peerStore: ["stock_lookup/peer_quotes.py","publish_quote"],
  peerGroup: ["stock_lookup/peer_download.py","_publish_finance"],
  stockRepo: ["stock_lookup/repository.py","StockRepository"],
  stockNet: ["stock_lookup/sources.py","SourceRequests"],
  stockCheck: ["stock_lookup/sources.py","validate_price_row"],
  stockSzRow: ["stock_lookup/szse.py","price_row("],
  stockShPrice: ["stock_lookup/sse_prices.py","read_sse_prices"],
  stockBjPrice: ["stock_lookup/bse_prices.py","read_bse_prices"],
  stockBjRange: ["stock_lookup/bse_prices.py","price_url"],
  stockShShares: ["stock_lookup/exchange_capital.py","shanghai("],
  stockBjShares: ["stock_lookup/exchange_capital.py","beijing("],
  stockPriceHistory: ["stock_lookup/research_prices.py","price_history"],
  stockMairui: ["stock_lookup/mairui_finance.py","MairuiClient"],
  stockTable: ["stock_lookup/mairui_finance.py","table_rows"],
  stockRelease: ["stock_lookup/mairui_finance.py","finance_editions"],
  stockPrices: ["StockDetailCharts.tsx","r.volume"],
  stockRead: ["stock_lookup/structured_view.py","read_page"],
  stateRead: ["storage/state.py","read("],
  docsRead: ["storage/documents.py","get_many"],
  origPool: ["storage/originals.py","class Originals"],
  policyIndex: ["overview_policy.py","SZSE_RECENT_SESSIONS"],
  indexId: ["index_catalog.py","OVERVIEW_IDS"],
  szOld: ["index_series_contract.py","source_url"],
  earlier: ["activity/dayk.py","_earlier"],
  getActivity: ["activity/dayk.py","history_inputs"],
  marketUrls: ["activity/two_market.py","daily_url"],
  marketSh: ["activity/sources.py","sse_parts"],
  marketSz: ["activity/two_market.py","szse_parts"],
  marketBj: ["activity/three_market.py","original_parts"],
  marketFlow: ["activity/runtime.py","_daily_reports"],
  marketNet: ["activity/fetch.py","DailyStream"],
  marketCache: ["activity/daily_cache.py","remember"],
  marketRows: ["activity/calculations.py","_daily"],
  marketAvg: ["activity/calculations.py","_comparison"],
  marketPerf: ["index_calculations.py","_performance"],
  marketCard: ["ProductionOverview.tsx","daily_change_pct"],
  summaryJob: ["../update_service.py","overview_run"],
  hotReload: ["../hot_reload.py","work.when_idle("],
  pinnedSources: ["../runtime_sources.py","def pinned_sources("],
  summaryUI: ["useOverviewUpdate.tsx","inspect()"],
  summaryClient: ["indexSeriesClient.ts","overviewRun"],
  contractRefresh: ["openapi.yaml","/api/overview-update/run"],
  stockWindow: ["stock_lookup/price_segments.py", "PriceWindow"],
  stockSave: ["stock_lookup/exchange_inputs.py", "ExchangeInputs"],
  stockJob: ["stock_lookup/structured_service.py", "_collect_stock"],
  stockReports: ["stock_lookup/szse.py", "read_szse_prices"],
  stockDirectory: ["stock_lookup/szse.py", "SzseReports"],
  stockRouting: ["szse_archive.py", "ArchiveRoute"],
  stockTransfer: ["stock_lookup/sources.py", "report_connection"],
  stockShares: ["stock_lookup/exchange_capital.py", "shenzhen"],
  stockProgress: ["stock_lookup/price_update.py", "read_price_progress"],
  stockTarget: ["stock_lookup/price_update.py", "def checked_target("],
  stockPage: ["stock_lookup/structured_view.py", "read_page"],
  stockPriceView: ["stock_lookup/structured_view.py","def read_prices("],
  stockList: ["stock_lookup/repository.py", "published_price_tail"],
  stockValuation: ["stock_lookup/research_valuation.py", "valuation"],
  stockFinance: ["stock_lookup/finance_results.py", "published_finance"],
  stockClient: ["stockLookupClient.ts", "research"],
  stockQuote: ["StockDetailCharts.tsx", "Quote"],
  stockCards: ["StockResearch.tsx", "Valuation"],
  window: ["index_history_calendar.py", "overview_window"],
  years: ["history_config.py", "HISTORY_YEARS"],
  manual: ["overview_update.py", "run"],
  gaps: ["index_history_calendar.py", "missing_ranges"],
  plan: ["overview_klines.py", "price_plan"],
  batch: ["after_close.py", "_price_plan"],
  replay: ["index_series_contract.py", "complete_original"],
  activity: ["overview_update.py", "_activity"],
  endpoint: ["overview_klines.py", "endpoint"],
  fetch: ["index_series_fetch.py", "fetch_bounded"],
  transfer: ["index_series_fetch.py", "fetch_once"],
  reserve: ["index_series_fetch.py", "reserve"],
  retry: ["overview_transport.py", "retry_delay"],
  candles: ["overview_klines.py", "candles"],
  quantity: ["overview_klines.py", "quantity"],
  parse: ["index_series_contract.py", "_parse"],
  pending: ["index_series_contract.py", "awaiting_dates"],
  wait: ["overview_update.py", "_wait_for_close"],
  defer: ["index_series_fetch.py", "defer"],
  validate: ["index_series_contract.py", "_point"],
  official: ["index_series_contract.py", "official_rows"],
  publish: ["after_close.py", "update_index_daily"],
  indexStore: ["storage/index_store.py", "publish"],
  snapshots: ["storage/snapshots.py", "price"],
  priceRow: ["storage/facts.py", "price"],
  metricRow: ["storage/facts.py", "metric"],
  bound: ["activity/dayk.py", "bound_rows"],
  normalize: ["activity/facts.py", "fact"],
  activityStore: ["storage/activity_store.py", "publish"],
  readPrice: ["storage/views.py", "price_range"],
  readMetric: ["storage/views.py", "activity_range"],
  select: ["storage/publications.py", "selected_rows"],
  obs: ["storage/observations.py", "observation"],
  provenance: ["storage/observations.py", "provenance"],
  schema: ["storage/schema.py", "CREATE TABLE"],
  series: ["index_calculations.py", "_series"],
  bars: ["index_calculations.py", "_aggregate"],
  bounds: ["periods.py", "period_bounds"],
  periods: ["indexCalculationTypes.ts", "MA_PERIODS"],
  defaultMa: ["ProductionOverview.tsx", "DEFAULT_MA"],
  activitySnapshot: ["storage/snapshots.py", "def activity("],
  component: ["activity/three_market.py", "category="],
  sum: ["activity/calculations.py", "_series"],
  sma: ["price_formulas.py", "close_sma_v1"],
  range: ["storage/ranges.py", "plan"],
  chart: ["OverviewCharts.tsx", "series.rows"],
  format: ["overviewPriceText.ts", "priceText"],
  scale: ["overviewPriceText.ts", "scaledText"],
  loader: ["useStoredOverview.ts", "priceRange"],
  queryPrice: ["storedViews.ts", "priceRange"],
  queryMetric: ["storedViews.ts", "activityRange"],
  apiPrice: ["indexSeriesClient.ts", "storedView"],
  apiMetric: ["activityClient.ts", "storedView"],
  contract: ["openapi.yaml", "/view"]
};

/** 浏览器的实现依据和本地检查使用同一条仓库相对路径。 */
function evidencePath(file) {
  if (file.startsWith("web/") && file.endsWith(".py")) return "python/src/pmi/" + file;
  if (file.startsWith("services/") || file.startsWith("store/") || file.startsWith("sources/")) return "python/src/pmi/" + file;
  const root = file.endsWith(".py") ? "python/src/pmi/market_data/" :
    file.endsWith(".yaml") || file.endsWith(".openapi.json") ? "contracts/" : "apps/desktop/src/";
  return root + file;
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

function displayDate(raw) {
  return raw.slice(0, 4) + "-" + raw.slice(4, 6) + "-" + raw.slice(6);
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
  return `<a class="doc" href="../Data-Sources-V0.1.md#${source.guide || "数据源清单"}" target="_blank" rel="noopener">来源清单 ${Object.values(source.refs).join(" / ")} ↗</a>`;
}

function dataColumn(source, name) {
  const i = source.fields.findIndex(field => field.id === name);
  return {i, field: source.fields[i], values: source.rows.map(row => row[i])};
}

function requestURL(source, rows = source.rows) {
  const params = new URLSearchParams({
    begin: rows[0][0], end: rows.at(-1)[0], period: "day", select: source.fields.map(field => field.id).join(",")
  });
  return source.endpoint + source.code + "?" + params;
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
  if (metric.inputs) return metric.inputs;
  if (sourceFor(metric).queries) return [...new Set(["close", "shares", metric.field])];
  return [metric.field];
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

function endpoint(source) {
  const {origin, pathname} = new URL(source.endpoint + source.code);
  return `<div class="wx-endpoint"><span class="wx-get">${source.method}</span>
    <code>${textHTML(origin)}<wbr><b>${textHTML(pathname)}</b></code></div>`;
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
  const home = route.feature.indexDaily && target?.dailyKey && target.source === source.id
    ? dailyURL(target) : route.feature.guide && target?.feature === route.key ? overviewURL(target) : "#" + route.key;
  const title = metric ? "指标溯源" : "数据源详情";
  const hint = metric ? (metric.date || source.date || displayDate(source.rows.at(-1)[0])) + " " + sampleTag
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
