import { useEffect, useRef } from "react";
import { init, use } from "echarts/core";
import { MarkPointComponent, TitleComponent, type DataZoomComponentOption } from "echarts/components";
import { useDisplay } from "../Workspace";
import type { Model, Period } from "./client";
import type { Averages } from "./OverviewControls";
import { num } from "./shared";
import { bindChartDateRangeWheel } from "./chartWheel";
import {
  amount, flow, pctLabel, percent, periodUnit, slotNames, slots, tone,
  type ChartRow, type Layer, type Pct, type Window,
} from "./overviewView";

// K 线、柱、均线、缩放和画布由共用 Charts 注册，这里只增加总览的极值和副标题。
use([MarkPointComponent, TitleComponent]);

type Chart = ReturnType<typeof init>;
type Props = {
  name: string; period: Period; rows: ChartRow[]; view: Window; layer: Layer; ma: Averages;
  teamSize: number; showTeam: boolean; pct: Pct; anchors: Model["IndexAnchors"]; pinned?: string;
  pin: (date: string) => void; hover: (index: number | null) => void; zoom: (view: Window) => void;
};

function grids(height: number, team: boolean) {
  const body = Math.max(240, height - 54) - (team ? 51 : 28);
  const top = Math.round(body * (team ? .54 : .68));
  const mid = team ? Math.round(body * .23) : body - top;
  const grid = (y: number, h: number) => ({left: 18, right: 62, top: y, height: h});
  return team
    ? [grid(12, top), grid(38 + top, mid), grid(63 + top + mid, body - top - mid)]
    : [grid(12, top), grid(40 + top, mid)];
}

/** 类目轴可以返回柱下标、日期或百分比。缩放回调按当前序列取整并限制在有效柱内。 */
function zoomWindow(rows: ChartRow[], zoom: DataZoomComponentOption): Window {
  const limit = rows.length - 1;
  function index(value: unknown, percent: number | undefined, fallback: number) {
    if (typeof value === "string") {
      const hit = rows.findIndex(row => row.bar.date === value);
      if (hit >= 0) return hit;
    }
    let position = fallback;
    if (typeof value === "number" && Number.isFinite(value)) position = value;
    else if (percent != null && Number.isFinite(percent)) position = percent / 100 * limit;
    return Math.max(0, Math.min(limit, Math.round(position)));
  }
  const first = index(zoom.startValue, zoom.start, 0);
  const last = index(zoom.endValue, zoom.end, limit);
  return {first, last: Math.max(first, last)};
}

function midAxis(value: number, digits = 0) {
  return value >= 1e4 ? (value / 1e4).toFixed(1) + "万" : num(value, digits);
}

/** 游标锁定和缩放不改变原始数据，极值只在可见柱内寻找。 */
function extrema(rows: ChartRow[], {first, last}: Window) {
  return (["high", "low"] as const).map(field => {
    const high = field === "high";
    let index = first;
    for (let i = first + 1; i <= last; i++) {
      const delta = Number(rows[i].bar[field]) - Number(rows[index].bar[field]);
      if (high ? delta > 0 : delta < 0) index = i;
    }
    const bar = rows[index].bar;
    const x = (index - first) / Math.max(1, last - first);
    return {
      coord: [bar.date, Number(bar[field])],
      label: {position: high ? "top" : "bottom", align: x < .2 ? "left" : x > .8 ? "right" : "center",
        formatter: (high ? "高 " : "低 ") + num(bar[field])},
    };
  });
}

function tooltip(row: ChartRow) {
  const {bar} = row;
  return `<div style="line-height:1.6"><strong>${bar.date}</strong> · 收 <b>${num(bar.close)}</b>
    (<span class="${tone(bar.change_pct)}">${percent(bar.change_pct)}</span>)<br>
    开 ${num(bar.open)} · 高 ${num(bar.high)} · 低 ${num(bar.low)}<br>
    全市场成交：<b>${amount(row.amount)}</b> · 国家队：<b class="${tone(row.flow)}">${flow(row.flow)}</b><br>
    <span style="color:var(--muted);font-size:10px">单击固定此交易日</span></div>`;
}

/** 三幅图共用交易日横轴。缺值直接交给 ECharts 留空，不转换成数值零。 */
function options(chart: Chart, props: Props) {
  const {name, period, rows, view, layer, ma, anchors, pinned, pct, showTeam, teamSize} = props;
  const style = getComputedStyle(chart.getDom());
  const color = (key: string) => style.getPropertyValue("--" + key).trim();
  const muted = color("muted"), line = color("line"), surface = color("surface");
  const up = color("up"), down = color("down"), neutral = color("bar"), accent = color("accent");
  const fontSize = parseFloat(color("text-xxs"));
  const grid = grids(chart.getHeight(), showTeam);
  const dates = rows.map(r => r.bar.date);
  const axes = grid.map((_, i) => i);
  const market = layer === "market-amount", volume = layer === "index-volume";
  const showLines = market && period === "day" && (pct.sample_days ?? 0) >= 5;
  const pin = pinned ? [{xAxis: pinned, label: {show: false}, lineStyle: {color: accent, type: "solid", width: 1.5, opacity: .82}}] : [];
  const pinLines = (data: object[]) => ({symbol: "none", silent: true, data: [...data, ...pin]});
  const reference = (yAxis: number, paint: string, text: string, bottom = false) => ({
    yAxis, lineStyle: {color: paint, type: "dashed", width: 1.1, opacity: .75},
    label: {show: true, position: bottom ? "insideStartBottom" : "insideStartTop",
      formatter: text, color: paint, fontSize: market && text.includes("%") ? 9 : fontSize,
      backgroundColor: surface, padding: [1, 4], borderRadius: 2},
  });
  const anchorLines: object[] = [];
  for (const slot of slots) {
    const date = anchors[`${slot}_date`], close = anchors[`${slot}_close`];
    if (!date || close == null) continue;
    const paint = slot === "low" ? accent : color("ma5");
    anchorLines.push(reference(Number(close), paint, `${slotNames[slot]} ${date} · ${num(close)}`));
    const hit = rows.find(({bar}) => bar.from_date <= date && date <= bar.date);
    if (hit) anchorLines.push({xAxis: hit.bar.date, label: {show: false},
      lineStyle: {color: paint, type: "dotted", width: 1.1, opacity: .5}});
  }
  const quantiles = showLines ? [
    reference(Number(pct.p80_yuan) / 1e8, up, "80%高位 " + amount(pct.p80_yuan)),
    reference(Number(pct.p20_yuan) / 1e8, down, "20%缩量 " + amount(pct.p20_yuan), true),
  ] : [];

  const lines = (which: keyof Averages, axis: number) => ma[which].map(n => ({
    id: which + n, name: `MA${n}${periodUnit[period]}`, type: "line", xAxisIndex: axis, yAxisIndex: axis,
    showSymbol: false, connectNulls: false, silent: true,
    lineStyle: {color: color("ma" + n), width: 1.2},
    data: rows.map(row => {
      const v = axis ? row.averages?.[n] : row.bar.averages[n];
      return v == null ? null : Number(v) / (axis ? row.divisor : 1);
    }),
  }));
  const subtitle = (text: string, i: number) => ({
    text, left: 18, top: grid[i].top - 17, textStyle: {color: muted, fontSize, fontWeight: 500},
  });
  const midTitle = market ? "全市场三市成交额（亿元）" + (showLines ? ` · 虚线为${pctLabel(pct)} 80% / 20%` : "")
    : name + (volume ? ` 成交量（${rows[view.last].unit}）` : " 成交额（亿元）");
  const title = [subtitle(midTitle, 1)];
  if (showTeam) title.push(subtitle(`国家队动向 · ${teamSize} 只宽基 ETF 净申赎估算（亿元 · 红申购 / 绿赎回）`, 2));
  const pointerLabel = {color: surface, backgroundColor: muted};
  const zoom = {xAxisIndex: axes, filterMode: "filter", startValue: view.first, endValue: view.last, minValueSpan: 0};
  return {
    animation: false, backgroundColor: "transparent", textStyle: {fontFamily: style.fontFamily}, grid, title,
    xAxis: axes.map(i => ({
      type: "category", gridIndex: i, data: dates, boundaryGap: true,
      axisLine: {lineStyle: {color: line}}, axisTick: {show: false},
      axisLabel: {show: i === grid.length - 1, color: muted, fontSize, hideOverlap: true,
        alignMinLabel: "left", formatter: (v: string) => v.slice(2).replaceAll("-", "/")},
      axisPointer: {label: {...pointerLabel, show: !pinned && i === grid.length - 1}},
    })),
    yAxis: axes.map(i => ({
      type: "value", gridIndex: i, scale: i === 0, splitNumber: i ? 2 : 4, position: "right",
      boundaryGap: i === 0 ? ["8%", "6%"] : [0, 0],
      axisLine: {show: false}, axisTick: {show: false},
      axisLabel: {color: muted, fontSize, formatter: (v: number) => {
        const digits = Number.isInteger(v) ? 0 : 2;
        if (i === 1) return midAxis(v, digits);
        return (i === 2 && v > 0 ? "+" : "") + num(v, digits);
      }},
      splitLine: {lineStyle: {color: line, type: "dashed", opacity: i ? .4 : .55}},
      axisPointer: {label: {...pointerLabel, show: !pinned, formatter: ({value}: {value: number}) =>
        i === 1 ? midAxis(value) : num(value)}},
    })),
    axisPointer: {show: !pinned, link: [{xAxisIndex: "all"}], lineStyle: {color: muted, type: "dashed", width: 1}},
    tooltip: {
      show: !pinned, trigger: "axis", triggerOn: "mousemove", confine: true, transitionDuration: 0,
      backgroundColor: surface, borderColor: line, padding: 9, textStyle: {color: color("text"), fontSize: 11},
      axisPointer: {type: "cross", crossStyle: {color: muted, width: 1}},
      formatter: (params: {dataIndex: number}[]) => {
        const index = params[0]?.dataIndex;
        if (!rows[index] || pinned) return "";
        props.hover(index);
        return tooltip(rows[index]);
      },
    },
    dataZoom: [
      {...zoom, id: "slider", type: "slider", bottom: 4, height: 18, left: 18, right: 62,
        borderColor: line, backgroundColor: color("sidebar"), fillerColor: color("accent-soft"),
        handleStyle: {color: surface, borderColor: color("accent-line")}, moveHandleSize: 0,
        textStyle: {color: muted, fontSize: 9}, showDetail: false, brushSelect: false},
    ],
    series: [
      {
        id: "candles", name, type: "candlestick", barMaxWidth: 18,
        data: rows.map(({bar: b}) => [b.open, b.close, b.low, b.high].map(Number)),
        itemStyle: {color: up, color0: down, borderColor: up, borderColor0: down, borderColorDoji: color("flat")},
        markPoint: {symbol: "circle", symbolSize: 4, itemStyle: {color: muted}, silent: true,
          label: {color: muted, fontSize, distance: 6}, data: extrema(rows, view)},
        markLine: pinLines(anchorLines),
      },
      ...lines("price", 0),
      {
        id: "mid-bars", type: "bar", xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 18,
        data: rows.map(({bar, mid, divisor}) => mid == null ? null : {
          value: Number(mid) / divisor,
          itemStyle: {color: market ? neutral : color(tone(Number(bar.close) - Number(bar.open))), opacity: market ? .72 : .48},
        }),
        markLine: pinLines(quantiles),
      },
      ...lines("mid", 1),
      ...(showTeam ? [{
        id: "nt-flow", type: "bar", xAxisIndex: 2, yAxisIndex: 2, barMaxWidth: 18,
        data: rows.map(r => r.flow == null ? null : {
          value: Number(r.flow) / 1e8, itemStyle: {color: color(tone(r.flow)), opacity: .85},
        }),
        markLine: pinLines([]),
      }] : []),
    ],
  };
}

/** 空库不初始化。切指数、周期、锁定和缩放只更新已有实例，拖拽时不重建滑条。 */
export function OverviewChart(props: Props) {
  const {theme} = useDisplay();
  const host = useRef<HTMLDivElement>(null);
  const instance = useRef<Chart | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const drawn = useRef<Window>(props.view);
  const {rows, view, pinned, showTeam, ma, anchors, pct, layer, period, name, teamSize} = props;
  const visible = rows.length > 0;

  useEffect(() => {
    if (!visible || !host.current) return;
    const chart = init(host.current, null, {renderer: "canvas"});
    instance.current = chart;
    chart.getZr().on("click", e => {
      const point = [e.offsetX, e.offsetY];
      const current = latest.current;
      if (![0, 1, 2].slice(0, current.showTeam ? 3 : 2).some(gridIndex => chart.containPixel({gridIndex}, point))) return;
      const i = chart.convertFromPixel({xAxisIndex: 0}, e.offsetX);
      if (typeof i === "number" && current.rows[i]) current.pin(current.rows[i].bar.date);
    });
    chart.on("globalout", () => latest.current.hover(null));
    let frame = 0;
    chart.on("datazoom", () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const zoom = (chart.getOption().dataZoom as DataZoomComponentOption[] | undefined)?.[0];
        if (!zoom || !latest.current.rows.length) return;
        const next = zoomWindow(latest.current.rows, zoom);
        if (next.first === drawn.current?.first && next.last === drawn.current?.last) return;
        drawn.current = next;
        latest.current.zoom(next);
      });
    });
    const unbindWheel = bindChartDateRangeWheel(host.current, chart, {
      getDates: () => latest.current.rows.map(r => r.bar.date),
      sliderZonePx: 28,
      leftPad: 18,
      rightPad: 62,
      minSpan: 1,
    });
    const resize = new ResizeObserver(() => {
      const el = chart.getDom();
      if (el.clientWidth === chart.getWidth() && el.clientHeight === chart.getHeight()) return;
      const heightChanged = el.clientHeight !== chart.getHeight();
      chart.resize();
      if (heightChanged) chart.setOption(options(chart, latest.current), {notMerge: true});
    });
    resize.observe(host.current);
    return () => {
      unbindWheel();
      cancelAnimationFrame(frame);
      resize.disconnect();
      chart.dispose();
      instance.current = null;
    };
  }, [visible]);

  useEffect(() => {
    const chart = instance.current;
    if (!chart) return;
    drawn.current = latest.current.view;
    chart.setOption(options(chart, latest.current), {notMerge: true});
  }, [rows, theme, period, name, layer, showTeam, teamSize, ma, anchors, pct, pinned]);

  useEffect(() => {
    const chart = instance.current;
    if (!chart) return;
    if (drawn.current?.first !== view.first || drawn.current?.last !== view.last) {
      chart.dispatchAction({type: "dataZoom", startValue: view.first, endValue: view.last}, {silent: true});
      drawn.current = view;
    }
    chart.setOption({series: [{id: "candles", markPoint: {data: extrema(latest.current.rows, view)}}]});
  }, [view.first, view.last]);

  if (!visible) return <div className="ov-chart-host empty">暂无本地数据</div>;
  return <div className={"ov-chart-host" + (showTeam ? "" : " no-nt")} id="detail-chart"
    ref={host} role="img" aria-label="K 线"/>;
}
