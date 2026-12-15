"use strict";

// 小图与大图只负责展示，文字、公式和示例结果使用 metric.js 的定点计算。
function spark(source, metric, sample) {
  const values = dataColumn(source, metric.field).values.map(Number);
  const min = Math.min(...values), max = Math.max(...values);
  let marks, color;
  if (metric.period) {
    color = "violet";
    marks = sample.inputs.map((_, j) => {
      const y = 3 + 36 * j / Math.max(1, sample.inputs.length - 1);
      return `<circle cx="8" cy="${y}" r="2.4" fill="currentColor"/>
        <path d="M12 ${y} C42 ${y} 36 21 65 21" fill="none" stroke="currentColor" stroke-width="1.75" opacity=".74"/>`;
    }).join("") + '<path d="M64 21H82" stroke="currentColor" stroke-width="2"/><circle cx="82" cy="21" r="4.4" fill="currentColor"/>';
  } else if (sample.money) {
    color = "teal";
    const step = 90 / values.length;
    marks = values.map((v, j) => {
      const height = 36 * v / max;
      return `<rect x="${4 + j * step}" y="${39 - height}" width="${step * .61}" height="${height}" rx="2.4"
        fill="currentColor" opacity="${j === values.length - 1 ? 1 : .54}"/>`;
    }).join("");
  } else {
    color = "blue";
    const points = values.map((v, j) => [3 + j * 88 / Math.max(1, values.length - 1), 34 - (v-min) * 27 / (max-min || 1)]);
    const line = points.map(pt => pt.join(" ")).join(" L");
    marks = `<path d="M${line} V41 H3Z" opacity=".08" fill="currentColor"/>
      <path d="M${line}" stroke="currentColor" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" fill="none"/>` +
      points.map(([x, y], j) => `<circle cx="${x}" cy="${y}" r="${j === values.length-1 ? 3.3 : 2.2}" fill="currentColor"/>`).join("");
  }
  return `<svg class="wx-spark" aria-hidden="true" viewBox="0 0 96 44" style="--spark:var(--wm-${color})">${marks}</svg>`;
}

function chartBox(source, metric, sample) {
  const title = sample.money ? "指数成交额" : source.title.replace("日 K", " · 日 K");
  const name = metric.field === "close" && !metric.period ? "收" : metric.name;
  const value = name + " " + sample.shown + " " + metric.unit;
  const label = metric.period ? "五日收盘点位" : title;
  return `<figure class="wx-chart"><figcaption><span><b>${label}</b></span><span>${value}</span></figcaption>
    <svg class="wx-pricechart" role="img" aria-label="${label}，${value}，合成示例"></svg></figure>`;
}

/** 只在画图时转成像素所需的数值，按字段名识别原始列，不依赖示例行号。 */
function chartRows(source, metric) {
  const columns = Object.fromEntries(source.fields.map((field, i) => [field.id, i]));
  const rows = metric.period ? source.rows.slice(-metric.period) : source.rows;
  return rows.map(row => ({
    day: dayLabel(row[columns.date]), open: +row[columns.open], high: +row[columns.high],
    low: +row[columns.low], close: +row[columns.close], amount: +row[columns.amount] / 1e8
  }));
}

function chartScale(rows, money, average) {
  if (money) {
    const max = Math.max(...rows.map(r => r.amount));
    const step = 10 ** Math.floor(Math.log10(max)) / 2;
    const upper = Math.ceil(max / step) * step;
    return {low: 0, high: upper * 1.04, levels: [0, upper / 2, upper]};
  }
  const min = Math.min(...rows.map(r => average ? r.close : r.low));
  const max = Math.max(...rows.map(r => average ? r.close : r.high));
  const step = 10 ** Math.floor(Math.log10(max - min || 1));
  const low = Math.floor(min / step) * step - (average ? 0 : step);
  const high = Math.max(low + 3 * step, (Math.floor(max / step) + 1) * step);
  const start = low + step, end = high - step;
  const interval = average ? (end - start) / 2 : Math.floor((high - low) / (3 * step)) * step;
  return {low, high, levels: [start, start + interval, start + 2 * interval]};
}

function chartContent(source, metric, width, height) {
  const sample = sampleOf(source, metric);
  const rows = chartRows(source, metric);
  const {low, high, levels} = chartScale(rows, sample.money, metric.period);
  const left = 40, right = width - 3, bottom = height - 24, top = 6;
  const slot = (right - left) / rows.length, bar = Math.min(slot * .44, 26);
  const y = value => top + (high - value) / (high - low) * (bottom - top);
  const x = i => left + slot * (i + .5);
  const last = rows.length - 1;
  const blue = "var(--wm-blue)", paper = "var(--wm-card)";
  const path = (d, color, weight, dash = false) =>
    `<path d="${d}" fill="none" stroke="${color}" stroke-width="${weight}" ${dash ? 'stroke-dasharray="3.5 3.5"' : ""}/>`;
  const label = (x, y, text, selected, align = "middle") =>
    `<text x="${x}" y="${y}" text-anchor="${align}" class="${selected ? "wx-spot" : ""}">${text}</text>`;
  let out = metric.period ? "" : `<rect x="${x(last)-slot*.44}" y="0" rx="6" width="${slot*.88}"
    height="${bottom+2}" fill="var(--wm-tint)" opacity=".65"/>`;
  for (const value of levels) {
    out += path(`M${left} ${y(value)}H${right}`, "var(--wm-rule)", 1, true);
    out += label(left - 8, y(value) + 4, +value.toFixed(4), false, "end");
  }
  rows.forEach((row, i) => {
    const mid = x(i);
    if (sample.money) {
      const a = y(row.amount);
      out += `<rect x="${mid - bar/2}" y="${a}" width="${bar}" height="${bottom - a}"
        rx="3.5" fill="var(--wm-teal)" opacity="${i === last ? 1 : .56}"/>`;
    } else if (!metric.period) {
      const up = row.close >= row.open;
      const color = i === last ? blue : (up ? "var(--wm-sky)" : "var(--wm-quiet)");
      out += path(`M${mid} ${y(row.high)}V${y(row.low)}`, color, 1.55);
      out += `<rect x="${mid - bar/2}" y="${Math.min(y(row.open), y(row.close))}" width="${bar}"
        height="${Math.max(Math.abs(y(row.open)-y(row.close)), 2)}" fill="${up ? paper : color}"
        stroke="${color}" stroke-width="${i === last ? 2.3 : 1.6}" rx="1.5"/>`;
      if (i === last) out += `<circle cx="${mid+bar/2}" cy="${y(row.close)}" r="4.2" fill="${blue}" stroke="${paper}" stroke-width="1.5"/>`;
    }
    out += label(mid, height-5, row.day, i === last);
  });
  if (metric.period) {
    const mean = y(Number(sample.value));
    out += path(`M${left} ${mean}H${right}`, "var(--wm-violet)", 1.6, true);
    out += path(rows.map((r, i) => `${i ? "L" : "M"}${x(i)} ${y(r.close)}`).join(" "), blue, 2);
    out += rows.map((r, i) => `<circle cx="${x(i)}" cy="${y(r.close)}" r="3.6" stroke="${blue}" fill="${paper}" stroke-width="2"/>`).join("");
  }
  return out;
}

let chartWatch;
function watchChart(metric) {
  chartWatch?.disconnect();
  const svg = $(".wx-pricechart");
  if (!svg) return;
  const source = sourceFor(metric);
  chartWatch = new ResizeObserver(() => {
    if (svg.clientWidth && svg.clientHeight) svg.innerHTML = chartContent(source, metric, svg.clientWidth, svg.clientHeight);
  });
  chartWatch.observe(svg);
}
