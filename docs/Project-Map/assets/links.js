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

function information(rows) {
  return `<dl class="info">${rows.map(([label, value]) =>
    `<div><dt>${label}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
}

function selectedLink(href, name, selected, cls = "") {
  return `<a class="${cls}" href="${href}"${selected ? ' aria-current="true"' : ""}>${name}</a>`;
}

function detailHeader(source, feature, title, rowLabel) {
  const route = routes.get(feature);
  return `<div class="detail-heading">
    <div>
      <a class="crumb" href="#${route.key}">← ${route.page.name} / ${route.feature.name}</a>
      <h2 id="detail-title" tabindex="-1">${title}<span class="tag">${rowLabel}</span></h2>
    </div>
    <div class="origin"><span>${source.exchange} · ${source.code}</span>${sourceRef(source)}</div>
  </div>`;
}

function metricLinks(source, field) {
  return metricList.filter(m => m.source === source.id && (!field || m.field === field))
    .map(m => `<a class="jump" href="${metricURL(m)}">追溯${m.name} →</a>`).join("");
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

function figure(icon) {
  return `<svg class="art" aria-hidden="true" viewBox="0 0 184 100"><use href="#${icon}"/></svg>`;
}
