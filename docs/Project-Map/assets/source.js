"use strict";

const sourceTabs = {request: "接口与示例", flow: "采集流程", fields: "字段与校验", storage: "本地存储"};
const tabIcons = {request: "terminal", flow: "trace", fields: "list", storage: "db"};

/** 页签保留各自选中的节点。可直接通过原有的 #source/来源/页签/节点 打开。 */
function sourceView(source, part, item, cross, selected = {}, origin = null) {
  const tabs = Object.entries(sourceTabs).map(([id, title]) =>
    selectedLink(sourceURL(source, id, selected[id]), icon(tabIcons[id]) + title, id === part, "wx-tab")).join("");
  const first = metricList.find(m => m.source === source.id);
  return detailHeader(source, null, cross || metricURL(first), origin) +
    `<nav class="wx-tabs" aria-label="数据源详情">${tabs}</nav>` +
    guideRenderers[part](source, item);
}

function sideway(active) {
  return `<svg class="wx-fork${active ? " wx-active" : ""}" aria-hidden="true" stroke="currentColor" stroke-width="1.4" fill="none">
    <line x1="0" y1="7.5" x2="100%" y2="7.5" stroke-dasharray="3 3"/>
    <circle cx="0" cy="7.5" r="2.8" fill="var(--wm-card)"/>
    <svg x="100%" y="0" width="1" height="15" overflow="visible">
      <path d="M-8 3.5 -3 7.5 -8 11.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg></svg>`;
}

/** 主流程向下，复用、等待和异常处理保持在对应步骤的右侧。 */
function flowMap(source, active) {
  const diagram = source.flow.map((step, i) => {
    const alt = step.branch;
    const selected = step === active;
    const node = selectedLink(sourceURL(source, "flow", step.id),
      icon(step.icon) + step.name + (selected ? icon("chevron") : ""),
      selected, "wx-node", ` title="${step.hint}"`);
    const branch = alt ? sideway(active === alt) + selectedLink(sourceURL(source, "flow", alt.id),
      icon(alt.icon) + alt.name, active === alt, "wx-branch",
      ` title="${alt.hint}" style="--wx-branch:var(--wm-${alt.tone})"`) : "";
    return (i ? vertical(selected) : "") + `<div class="wx-flowrow">${node}${branch}</div>`;
  }).join("");
  return `<nav class="wx-flowlist" aria-label="采集步骤与分支">${diagram}</nav>`;
}
