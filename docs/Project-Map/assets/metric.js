"use strict";

const sampleOf = guideSample;
const traceSteps = guideTrace;

function metricPicker(source, metric) {
  const options = metricList.filter(m => m.source === source.id);
  const page = Math.floor(options.indexOf(metric) / 3);
  const visible = options.slice(page * 3, page * 3 + 3);
  const cards = visible.map(m => {
    const sample = sampleOf(source, m);
    const name = `<span>${m.name}<b>${textHTML(sample.shown)}<small>${m.unit}</small></b></span>`;
    const sparkline = guideSpark(m, sample);
    return selectedLink(metricURL(m), name + sparkline, m === metric, "wx-metric");
  });
  const pages = Math.ceil(options.length / 3);
  const move = (shift,name) => `<a href="${metricURL(options[3*((page + shift + pages) % pages)])}"
    title="${name}" aria-label="${name}" class="wm-iconbtn">${icon("right")}</a>`;
  const paging = pages <= 1 ? "" : `<div class="wx-paging">${move(-1,"上一组指标")}
    <span>${page+1} / ${pages}</span>${move(1,"下一组指标")}</div>`;
  return `<nav class="wx-metrics" aria-label="选择溯源指标" style="--metrics:${visible.length}">${cards.join("")}${paging}</nav>`;
}

function metricView(metric, item, cross) {
  const source = sourceFor(metric);
  const sample = sampleOf(source, metric);
  const blocks = traceSteps(source, metric, sample);
  const current = Math.max(0, blocks.findIndex(b => b.id === item));
  const active = blocks[current], next = blocks[current + 1];
  const path = blocks.map((block, i) => {
    const short = ["display","formula"].includes(block.id) ? block.short
      : `<code>${textHTML(block.short).replaceAll(".", ".<wbr>")}</code>`;
    const label = `${glyph(block.icon, block.color)}<span><strong>${block.name}</strong><small>${short}</small></span>${icon("chevron")}`;
    return (i ? vertical(i <= current) : "") + selectedLink(metricURL(metric, block.id), label, i === current, "wx-stage");
  }).join("");
  const plot = `<nav class="wx-timeline" aria-label="从页面到数据源的溯源路径">${path}</nav>`;
  const href = next ? metricURL(metric, next.id) : sourceURL(source, "fields", metric.field);
  const following = `<a class="wx-next" href="${href}">${next ? "继续溯源" : "对应原始字段"}
    <span>${next ? next.name : "查看字段映射"}${icon("right")}</span></a>`;
  const note = ["display","api","formula"].includes(active.id) ? `<p class="wx-muted">${metric.missing}</p>` : "";
  const panel = heading(active.icon, active.color, active.name, tag(active.badge)) +
    active.body() + following + note + references(source, active.links, jump(sourceURL(source), "查看数据源详情"));
  return detailHeader(source, metric, cross || sourceURL(source, "flow")) +
    metricPicker(source, metric) + splitView(plot, panel, "wx-chain");
}
