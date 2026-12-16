"use strict";

// 行、接口和溯源均从原清单读取。片段地址只接受清单内的指标。
const dailyMetrics = metricList.filter(m => m.dailyKey);
function dailyCall(source, metric) {
  return source.fields.find(field => field.id === metric.field).call;
}

function dailyChoice(source, key, call) {
  // 从历史接口返回时选择该接口真正提供的指标，避免把早期量额带回近期价格。
  const choices = dailyMetrics.filter(m => m.source === source.id &&
    (!call || dailyCall(source,m) === call));
  return choices.find(m => m.dailyKey === key) || choices.find(m => m.dailyKey === "change") || choices[0];
}

function dailyURL(metric, structure = false) {
  return "#" + sourceFor(metric).feature + "/" + (structure ? "structure/" : "") + metric.id;
}

function overviewHeader({page,feature}, extra = "") {
  return `<header class="wi-bar">
    <button type="button" data-do="expand" aria-controls="directory" aria-label="展开侧栏"
      class="wm-openside wm-iconbtn">${icon("panel")}</button>
    <h1 id="detail-title" tabindex="-1"><span>${page.name}${icon("chevron")}</span>${feature.name}</h1>
    ${extra}
  </header>`;
}

function overviewFold(title, content, cls = "") {
  return `<details class="wi-fold ${cls}"><summary>${title}${icon("chevron")}</summary>
    <div>${content}</div></details>`;
}

function dailyTable(metric) {
  const rows = indexHistory.map(({name, source}) => {
    const {download, code} = source;
    const selected = source.id === metric.source;
    const target = dailyChoice(source, metric.dailyKey);
    const choose = selectedLink(dailyURL(target), `<b>${name}</b><small>${code}</small>`, selected, "wi-name");
    const link = (item, stage) => `<a href="${sourceURL(source,"request",item.call)}"
      aria-label="${name} · ${stage} · ${item.name}">${item.name}</a>`;
    const first = Object.values(download).map(item => link(item,"首次下载"));
    return `<tr><th scope="row">${choose}</th>
      <td><div>${first.join('<i aria-hidden="true">+</i>')}</div></td>
      <td>${link(download.recent, "日常更新")}</td></tr>`;
  }).join("");
  const settings = overviewFold(`<span>首次下载范围　<strong>${indexRange}</strong></span>`,
    `<p>在 <code>history_config.py</code> 修改 <code>HISTORY_YEARS</code>，重启后端生效。各页面共用这项设置，已保存的原件仍可重放。</p>
    <p>${indexWindow} 后续更新只补范围内的缺项。实际下载耗时取决于缺口、响应和重试。</p>
    ${fileLinks(["years","window","policyIndex"])}`, "wi-settings");
  return `<div class="wi-bar wi-requests"><h2>${icon("send")}数据请求接口</h2>${settings}</div>
    <div class="wi-sheet"><table aria-label="指数日 K 的数据来源">
    <thead><tr><th scope="col">指数</th><th scope="col">首次下载</th><th scope="col">日常更新</th></tr></thead>
    <tbody>${rows}</tbody>
    </table></div>
    <p class="wi-note">${icon("history")}<span><strong>历史补缺</strong>${indexGapNote}</span></p>`;
}

function dailyActivity(feature, source, metric) {
  const {activity} = feature;
  const links = ["volume","amount","oldvol","oldamt"].map(key =>
    dailyMetrics.find(m => m.source === source.id && m.dailyKey === key)).filter(Boolean).map(m =>
    selectedLink(dailyURL(m), m.name, m === metric, "wi-quick")).join("");
  const storage = overviewFold("成交量和成交额如何保存？", `<p>沪市及深市近期的日 K 同时返回四价、成交量和成交额。手数乘 100 转成股，金额以元保存。两项按 <code>metric = volume / amount</code> 分行存入 <code>daily_metric.value</code>。</p>
      <p><strong>${feature.question}</strong>${feature.answer}</p>
      <p><strong>${activity.question}</strong>${activity.answer}</p>
      ${overviewSteps(activity)}
      <div class="wi-links">${jump(sourceURL(source,"storage","metric"),"量额存储关系")}${overviewDoc(activity)}</div>`);
  return `<div class="wi-activity"><span>${icon(activity.icon)}指数副图</span>${links}${storage}</div>`;
}

function dailyPicker(source, metric) {
  const choices = dailyMetrics.filter(m => m.source === source.id);
  const options = list => list.map(m =>
    `<option value="${dailyURL(m)}"${m === metric ? " selected" : ""}>${m.name}</option>`).join("");
  const recent = choices.filter(m => dailyCall(source,m) === source.download.recent.call);
  const early = choices.filter(m => !recent.includes(m));
  const menu = early.length
    ? `<optgroup label="最近 ${szRecentDays} 个交易日">${options(recent)}</optgroup>
       <optgroup label="更早的交易日">${options(early)}</optgroup>` : options(recent);
  return `<select class="wi-picker" aria-label="选择查看的指标">${menu}</select>`;
}

// 将原指标页的计算依据放在页面读数下，原件证据放在本地存储下。保留完整说明和代码链接。
function dailyTrace(source, metric, sample, result) {
  const blocks = traceSteps(source, metric, sample);
  const inputs = traceInputs(source,metric);
  const input = inputs[0];
  const provider = Object.values(source.download || {}).find(item => item.call === input.call?.id);
  const api = metric.api || (source.queries ? stockApi : "GET " + indexViewEndpoint(sample.money));
  const code = value => `<code>${textHTML(value)}</code>`;
  const original = provider ? provider.name + " · " + code(input.raw)
    : [...new Set(inputs.map(row => row.call?.name || row.origin.title))].join("、");
  const storage = routes.get(metric.feature).feature.guide?.focus
    ? [...new Set(inputs.map(row => row.store?.table || row.field.target))].map(code).join("、")
    : code(input.field.target || input.store.table);
  const rows = [
    ["display","页面展示",code(metric.selector.split(" · ")[0]) + " → " + result,"formula"],
    ["api","本地接口",code(api.split("?")[0])],
    ["table",source.local ? "本地记录" : "本地存储",storage,"evidence"],
    ["original",source.local ? "原始记录" : "原始来源",original]
  ];
  return rows.map(([id, label, short, extra]) => {
    const step = blocks.find(b => b.id === id);
    const secondary = blocks.find(b => b.id === extra);
    const body = step.body() + (secondary ? fold(secondary.name, secondary.body() + fileLinks(secondary.links)) : "");
    return `<details class="wi-step" data-step="${id}">
      <summary>${glyph(step.icon,step.color)}<strong>${label}</strong><span>${short}</span>${icon("chevron")}</summary>
      <div class="wx-card">${body}${references(source,step.links,jump(metricURL(metric,id),"在指标页查看"))}</div>
    </details>`;
  }).join("");
}

function dailyView(route, metric) {
  const source = sourceFor(metric);
  const sample = sampleOf(source,metric);
  const index = indexHistory.find(row => row.source === source);
  const date = metric.date || source.date || displayDate(source.rows.at(-1)[0]);
  const value = (metric.unit === "%" && Number(sample.value) > 0 ? "+" : "") + sample.shown;
  const result = textHTML(value) + (metric.unit === "%" ? "" : " ") + metric.unit;
  const equation = metric.equation?.(...sample.inputs.map(input => input.value));
  return `<article class="wi-day">
    <section class="wi-cover">
      <div class="wi-inner">
        ${overviewHeader(route, `<small>已接入 ${indexHistory.length} 个指数</small>
          <a class="wi-tree" href="${dailyURL(metric,true)}">${icon("tree")}全局结构</a>`)}
        ${dailyTable(metric)}
      </div>
    </section>
    <div class="wi-inner">
      <section class="wi-rules">
        <div class="wi-bar"><h2>${icon("calc")}计算规则</h2><span>${index.name}</span>${dailyPicker(source,metric)}</div>
        <div class="wi-calculation" aria-live="polite">
          <div><strong>${result}</strong><small>合成示例 · ${date}</small></div>
          <div>${metric.operation}${equation ? `<small>${textHTML(equation)} ≈ ${result}</small>` : ""}</div>
        </div>
        <p class="wi-note">${icon("minusCircle")}<span>${metric.missing}</span></p>
        ${dailyActivity(route.feature,source,metric)}
      </section>
      <section class="wi-trace">
        <div class="wi-bar"><h2>${icon("trace")}指标溯源</h2><small>${index.name} · ${metric.name}</small></div>
        ${dailyTrace(source,metric,sample,result)}
      </section>
    </div>
  </article>`;
}
