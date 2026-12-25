"use strict";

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

function dailyTrace(source, metric, sample, result) {
  const blocks = traceSteps(source, metric, sample);
  const inputs = traceInputs(source,metric);
  const api = metric.api;
  const code = value => `<code>${textHTML(value)}</code>`;
  const original = [...new Set(inputs.map(row => row.call.name))].join("、");
  const storage = [...new Set(inputs.map(row => row.store.table))].map(code).join("、");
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
