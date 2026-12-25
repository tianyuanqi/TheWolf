"use strict";

// 有可比较的多期数值才画趋势。其他卡片用占比环或输入汇合图，不捏造历史点。
function guideSpark(metric, sample) {
  let marks, color = "teal";
  const values = metric.series?.(sample.inputs.map(v => Number(v.value)));
  if (values?.length > 1) {
    const low = Math.min(...values), range = Math.max(...values) - low || 1;
    const points = values.map((v,i) => [4 + 85 * i / (values.length - 1), 36 - 28 * (v - low) / range]);
    marks = `<path d="M${points.map(p => p.join(" ")).join("L")}" stroke-width="2.4" fill="none" stroke="currentColor"/>` +
      points.map(([x,y]) => `<circle cx="${x}" cy="${y}" r="3" fill="currentColor"/>`).join("");
    color = "blue";
  } else if (metric.share && metric.unit === "%" && sample.value >= 0 && sample.value <= 100) {
    marks = `<circle cx="70" cy="22" r="17" opacity=".15"/><circle cx="70" cy="22" r="17"
      pathLength="100" transform="rotate(-90 70 22)" stroke-dasharray="${sample.value} 100"/>`;
    marks = `<g stroke="currentColor" fill="none" stroke-width="6">${marks}</g>`;
  } else {
    const inputs = sample.summary || sample.inputs;
    const count = inputs.length;
    color = count > 1 ? "violet" : "blue";
    marks = inputs.map((_,i) => {
      const y = count === 1 ? 22 : 5 + i * 34 / (count - 1);
      return `<circle cx="13" cy="${y}" r="3" fill="currentColor"/>
        <path d="M18 ${y} C41 ${y} 39 22 60 22 H78" fill="none" stroke="currentColor" stroke-width="2" opacity=".62"/>`;
    }).join("") + '<circle cx="80" cy="22" r="5" fill="currentColor"/>';
  }
  return `<svg class="wx-spark" aria-hidden="true" viewBox="0 0 96 44" style="--spark:var(--wm-${color})">${marks}</svg>`;
}

function guideChart(metric, sample) {
  const inputs = sample.summary || sample.inputs;
  const caption = `<figcaption><span><b>${metric.name}</b></span><span>${textHTML(sample.shown)} ${metric.unit}</span></figcaption>`;
  const count = inputs.length;
  const graph = inputs.map(({field, value},i) => {
    const y = 23 + i * 46;
    const target = count * 23;
    return `<path d="M127 ${y} C158 ${y} 148 ${target} 180 ${target}" stroke="var(--wm-blue)" opacity=".6" stroke-width="1.5" fill="none"/>
      <circle cx="127" cy="${y}" r="2.8" fill="var(--wm-blue)"/>
      <text x="0" y="${y-4}">${textHTML(field.name)}</text>
      <text x="0" y="${y+11}" class="wx-spot">${textHTML(value)} ${field.unit}</text>`;
  }).join("");
  return `<figure class="wx-chart">${caption}<svg class="wx-inputs" role="img" aria-label="${metric.name}的合成输入"
    viewBox="0 0 300 ${46*count}">${graph}
    <rect x="180" y="${count*23-20}" width="119" height="40" rx="8" fill="var(--wm-tint)"/>
    <text class="wx-spot" x="239" y="${count*23+4}" text-anchor="middle">${textHTML(sample.shown)} ${metric.unit}</text>
  </svg></figure>`;
}
