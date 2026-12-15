"use strict";

// 以文件和可检索的符号定位，避免源码增删几行就把读者引到别处。
const evidenceFiles = {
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

function fileLinks(keys) {
  return `<div class="evidence"><span>实现依据</span>${keys.map(key => {
    const [file, symbol] = evidenceFiles[key];
    const root = file.endsWith(".py") ? "python/src/pmi/market_data/" :
      file.endsWith(".yaml") ? "contracts/" : "apps/desktop/src/";
    return `<a href="../../${root}${file}" title="${root}${file} · ${symbol}" target="_blank" rel="noopener">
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
  return `<a class="doc" href="../Data-Sources-V0.1.md#数据源清单" target="_blank" rel="noopener">来源清单 ${Object.values(source.refs).join(" / ")} ↗</a>`;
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

function metricLinks(source, field) {
  return metricList.filter(m => m.source === source.id && (!field || m.field === field))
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
function detailHeader(source, metric, cross) {
  const route = routes.get(metric ? metric.feature : source.feature);
  const title = metric ? "指标溯源" : "数据源详情";
  const hint = metric ? displayDate(source.rows.at(-1)[0]) + " " + sampleTag
    : `${source.exchange}<i></i><em>${source.code}</em>`;
  const label = route.page.name + " / " + route.feature.name;
  return `<header class="wx-banner">
    <button type="button" data-do="expand" aria-controls="directory" aria-label="展开侧栏"
      class="wm-openside wm-iconbtn">${icon("panel")}</button>
    <div class="wm-titles">
      <h1 id="detail-title" tabindex="-1">${title}</h1>
      <div class="wx-sub"><a href="#${route.key}" title="回到${label}" aria-label="回到${label}"><b>${source.title}</b></a><i></i>${hint}</div>
    </div>
    <a class="wx-cross" href="${cross}">${icon(metric ? "db" : "trace")}${metric ? "数据源详情" : "指标溯源"}${icon("right")}</a>
  </header>`;
}
