"use strict";

// 行情总览的说明页和独立溯源页共用指标、合成输入、计算步骤和证据。
function overviewURL(metric) {
  return "#" + metric.feature + "/" + metric.id;
}

function overviewDoc({ref}) {
  return `<a href="../${ref[1]}" target="_blank" rel="noopener">${ref[0]} ↗</a>`;
}

function overviewSteps(feature) {
  return `<ol class="wi-outline">${feature.steps.map(([,title,body]) =>
    `<li><strong>${title}</strong>${body}</li>`).join("")}</ol>`;
}

function overviewTable(label, headings, rows) {
  return `<div class="wi-data"><table aria-label="${label}">
    <thead><tr>${headings.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(([label,...values]) => `<tr><th scope="row">${label}</th>${values.map(v =>
      `<td>${v}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div>`;
}

function overviewRules(title, rules, symbol = "calc") {
  return `<section class="wi-rules"><h2>${icon(symbol)}${title}</h2>
    <dl class="wi-list">${rules.map(([key,value]) => `<dt>${key}</dt><dd>${value}</dd>`).join("")}</dl>
  </section>`;
}

/** 每个读数只列它实际使用的来源，包括跨表输入。 */
function featureSources(inputs) {
  const rows = [...new Set(inputs.map(i=>i.origin))].map(s => [
    s.title,
    s.calls.map(c=>jump(sourceURL(s,"request",c.id),c.name)).join(" "),
    s.policy[0][1]
  ]);
  return overviewTable("数据来源与接口",["资料","接口与示例","范围"],rows);
}

function overviewGuide(route,metric) {
  return featureGuide(route,metric);
}
