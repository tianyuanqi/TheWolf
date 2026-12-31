import type { EChartsType } from "echarts/core";
import { amount, conversion, cumulative, money, shares, type Day, type Member, type Row } from "./flowsView";
import { indices, percent, tone, type Window } from "./overviewView";
import { num, unit } from "./shared";
import type { Model } from "./client";

export type PlotData = {
  days: Day[]; dates: string[]; view: Window; pinned?: string; member?: Member;
  rows: (Row | undefined)[]; layer: string; refIndices: Model["Flows"]["ref_indices"];
};

export const singleLayers: Record<string, string> = {
  flow: "净申赎估算", diff: "可比份额差", turnover: "成交额与20日均线", premium: "折溢价率",
};
const captions: Record<string, string> = {
  flow: "净申赎估算（亿元）", diff: "可比份额差（亿份 · 已剔除折算）",
  turnover: "场内成交额与前 20 日均额线（亿元）", premium: "收盘折溢价率（%）",
};

export function coordinate(v: string | null | undefined, divisor = 1e8) {
  return v == null ? null : Number(v) / divisor;
}

function tick(v: number) {
  if (Math.abs(v) >= 10000) return +(v / 10000).toFixed(1) + "万";
  return String(+v.toPrecision(4));
}

function readout(plot: PlotData, i: number) {
  const row = plot.rows[i], day = plot.days[i];
  if (!day) return "";
  if (plot.member) {
    return [day.date + " · " + plot.member.code,
      "总份额 " + shares(row?.shares) + " · 规模 " + amount(row?.estimated_assets, true),
      "净申赎 " + money(row?.flow_yuan) + " · 成交 " + amount(row?.amount_yuan) + " (" + unit(row?.amt_ratio_20, "x") + ")",
      "收盘 " + num(row?.close, 3) + " · 净值 " + num(row?.unit_nav, 4) + " · 折溢价 " + percent(row?.premium_pct),
      row?.reason ?? conversion(row)].filter(Boolean).join("\n");
  }
  return [day.date + " · 观察池合计",
    `净申赎 ${money(day.flow_yuan)} · 有效 ${day.valid_flow}/${day.total_count} 只`,
    "成交 " + amount(day.amount_yuan) + " · 较20日均 " + unit(day.amt_ratio_20, "x"),
    "占三市 " + unit(day.share_of_market_pct, "%") + " · 全市场 " + amount(day.market_yuan)].join("\n");
}

/** 交易日共轴。缺口交给 ECharts 断开，线和柱的单位仅在坐标转换时缩放。 */
export function options(chart: EChartsType, plot: PlotData) {
  const {days, dates, view, member, rows, pinned, layer, refIndices} = plot;
  const style = getComputedStyle(chart.getDom());
  const color = (name: string) => style.getPropertyValue("--" + name).trim();
  const muted = color("muted"), line = color("line"), accent = color("accent"), gold = color("ma5");
  const neutral = color("bar"), surface = color("surface");
  const body = Math.max(220, chart.getHeight() - 98);
  const top = Math.round(body * .59);
  const grid = [{left: 32, right: 36, top: 20, height: top}, {left: 32, right: 36, top: 48 + top, height: body - top}];
  const pin = pinned ? [{xAxis: pinned, label: {show: false}, lineStyle: {color: accent, type: "solid", width: 1.5, opacity: .85}}] : [];
  const markLine = (extra: object[] = []) => ({symbol: "none", silent: true, data: [...extra, ...pin]});
  const axis = (gridIndex: number, position: string, paint: string, scale = false, pct = false) => ({
    type: "value", gridIndex, position, scale, splitNumber: gridIndex ? 2 : 4,
    splitLine: {show: position === "left", lineStyle: {color: line, type: "dashed", opacity: .5}},
    axisLabel: {color: paint, fontSize: 10, margin: 4, formatter: (v: number) => tick(v) + (pct ? "%" : "")},
    axisPointer: {label: {show: false}},
  });
  const bars = (id: string, name: string, x: number, y: number, data: (number | null)[], colored = false) => ({
    id, name, type: "bar", xAxisIndex: x, yAxisIndex: y, barMaxWidth: 11, markLine: markLine(),
    data: colored ? data.map(v => v == null ? null : {value: v, itemStyle: {color: color(tone(v))}}) : data,
    itemStyle: {color: neutral, opacity: colored ? .85 : .72},
  });
  const curve = (id: string, name: string, x: number, y: number, data: (number | null)[], paint: string) => ({
    id, name, type: "line", xAxisIndex: x, yAxisIndex: y, data, showSymbol: false, connectNulls: false,
    lineStyle: {color: paint, width: id === "single-shares" ? 2 : 1.6}, itemStyle: {color: paint},
  });
  const yAxis = [axis(0, "left", member ? accent : muted, !!member), axis(0, "right", member ? gold : accent, true)];
  const series: object[] = [];
  let upper, lower;
  if (member) {
    upper = member.short_name + " (" + member.sid + ") · 总份额（蓝左 · 亿份）与收盘价（金右 · 元）";
    lower = captions[layer];
    const conversions = rows.flatMap(r => {
      const label = conversion(r);
      return r && label ? [{xAxis: r.date, lineStyle: {type: "dashed", color: gold},
        label: {show: true, formatter: label, position: "insideMiddleTop", rotate: 0, distance: 6,
          fontSize: 10, color: gold, backgroundColor: surface, padding: [1, 4], borderRadius: 2}}] : [];
    });
    series.push({...curve("single-shares", "总份额", 0, 0, rows.map(r => coordinate(r?.shares)), accent),
      markLine: markLine(conversions)}, curve("single-close", "收盘价", 0, 1, rows.map(r => coordinate(r?.close, 1)), gold));
    yAxis.push(axis(1, "left", muted, false, layer === "premium"));
    if (layer === "turnover") {
      series.push(bars("single-amount", "成交额", 1, 2, rows.map(r => coordinate(r?.amount_yuan))),
        curve("single-ma20", "前20日均额", 1, 2, rows.map(r => coordinate(r?.ma20_amount_yuan)), gold));
    } else {
      const field = layer === "diff" ? "comparable_difference" : layer === "premium" ? "premium_pct" : "flow_yuan";
      series.push(bars("single-" + layer, singleLayers[layer], 1, 2,
        rows.map(r => coordinate(r?.[field], layer === "premium" ? 1 : 1e8)), true));
    }
  } else {
    upper = "观察池每日净申赎估算（左 · 亿元）与区间累计（右 · 亿元）";
    series.push(bars("pool-flow", "净申赎估算", 0, 0, days.map(d => coordinate(d.flow_yuan)), true),
      curve("pool-cum", "区间累计", 0, 1, cumulative(days, view), accent));
    if (layer === "turnover-share") {
      lower = "观察池成交额（左 · 亿元）与占三市比重（右 · %）";
      yAxis.push(axis(1, "left", muted), axis(1, "right", gold, false, true));
      series.push(bars("pool-amount", "池成交额", 1, 2, days.map(d => coordinate(d.amount_yuan))),
        curve("pool-share", "占三市比重", 1, 3, days.map(d => coordinate(d.share_of_market_pct, 1)), gold));
    } else {
      const sid = layer.slice(6);
      const values = new Map(refIndices[sid].map(item => [item.date, Number(item.close)]));
      lower = "对照 · " + indices[sid] + " 收盘点位";
      yAxis.push(axis(1, "right", muted, true));
      series.push({...curve("reference", indices[sid], 1, 2, dates.map(d => values.get(d) ?? null), gold), markLine: markLine()});
    }
  }
  return {
    animation: false, backgroundColor: "transparent", textStyle: {fontFamily: style.fontFamily}, grid, series, yAxis,
    title: [upper, lower].map((text, i) => ({text, left: 32, top: grid[i].top - 18,
      textStyle: {color: muted, fontSize: 10, fontWeight: 500, overflow: "truncate", width: chart.getWidth() - 70}})),
    xAxis: grid.map((_, i) => ({
      type: "category", gridIndex: i, data: dates, boundaryGap: true,
      axisLine: {lineStyle: {color: line}}, axisTick: {show: false},
      axisLabel: {show: i === 1, color: muted, fontSize: 10, hideOverlap: true, formatter: (v: string) => v.slice(2).replaceAll("-", "/")},
      axisPointer: {label: {show: !pinned && i === 1, color: surface, backgroundColor: muted}},
    })),
    axisPointer: {show: !pinned, link: [{xAxisIndex: "all"}], lineStyle: {color: muted, type: "dashed", width: 1}},
    tooltip: {show: !pinned, renderMode: "richText", trigger: "axis", triggerOn: "mousemove", confine: true, transitionDuration: 0,
      backgroundColor: surface, borderColor: line, padding: 9, textStyle: {color: color("text"), fontSize: 11, lineHeight: 18},
      formatter: (params: {dataIndex: number}[]) => readout(plot, params[0]?.dataIndex)},
    dataZoom: [{id: "slider", type: "slider", xAxisIndex: [0, 1], filterMode: "filter",
      startValue: view.first, endValue: view.last, bottom: 4, height: 18, left: 32, right: 36,
      borderColor: line, backgroundColor: color("sidebar"), fillerColor: color("accent-soft"),
      handleStyle: {color: surface, borderColor: color("accent-line")}, moveHandleSize: 0,
      showDetail: false, brushSelect: false}],
  };
}
