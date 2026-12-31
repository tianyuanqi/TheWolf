import { useEffect, useRef, useState } from "react";
import { init, use } from "echarts/core";
import { CandlestickChart, BarChart, LineChart } from "echarts/charts";
import { GridComponent, DataZoomComponent, TooltipComponent, MarkLineComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useDisplay } from "../Workspace";
import type { Model, Period } from "./client";
import { Change, Sources, num } from "./shared";
import { bindChartDateRangeWheel } from "./chartWheel";

use([CandlestickChart, BarChart, LineChart, GridComponent, DataZoomComponent, TooltipComponent, MarkLineComponent, CanvasRenderer]);

type Values = (string | null)[];
type Series = {name: string; values: Values; color?: string; bar?: boolean};
type PlotProps = {
  dates: string[]; series: Series[]; candles?: Model["Bar"][]; label: string;
  select?: (date: string) => void; selected?: string;
};

/** 只把数值转换成绘图坐标，所有计算和缺口判断均使用后端结果。 */
export function Plot({dates, series, candles, label, select, selected}: PlotProps) {
  const el = useRef<HTMLDivElement>(null);
  const {theme} = useDisplay();
  const instance = useRef<ReturnType<typeof init> | null>(null);
  const previous = useRef<{content: string; selected?: string} | null>(null);
  const cursor = useRef({dates, select});
  cursor.current = {dates, select};
  const visible = dates.length > 0;

  useEffect(() => {
    if (!el.current) return;
    const chart = init(el.current);
    instance.current = chart;
    chart.getZr().on("click", event => {
      const point = [event.offsetX, event.offsetY];
      if (!chart.containPixel({gridIndex: 0}, point)) return;
      const index = chart.convertFromPixel({xAxisIndex: 0}, event.offsetX);
      const {dates, select} = cursor.current;
      if (typeof index === "number" && dates[index]) select?.(dates[index]);
    });
    const unbindWheel = bindChartDateRangeWheel(el.current, chart, {
      getDates: () => cursor.current.dates,
      sliderZonePx: 36,
      leftPad: 40,
      rightPad: 26,
      minSpan: 1,
    });
    const resize = new ResizeObserver(() => chart.resize());
    resize.observe(el.current);
    return () => {
      unbindWheel();
      resize.disconnect();
      chart.dispose();
      instance.current = null;
      previous.current = null;
    };
  }, [visible]);

  useEffect(() => {
    const chart = instance.current;
    if (!chart || !el.current) return;
    const css = getComputedStyle(el.current);
    const color = (key: string) => css.getPropertyValue("--" + key).trim();
    const markLine = {silent: true, symbol: "none", label: {show: false}, lineStyle: {color: color("accent")},
      data: selected && dates.includes(selected) ? [{xAxis: selected}] : []};
    // 选日回包会重建数组。只比较绘图用的日期和数值，排除原件等无关字段。
    const prices = candles?.map(b => [b.date, b.open, b.close, b.low, b.high]);
    const content = JSON.stringify([theme, label, dates, prices, series]);
    if (previous.current?.content === content) {
      if (previous.current.selected !== selected) {
        chart.setOption({series: [{id: "main", markLine}]});
        previous.current.selected = selected;
      }
      return;
    }
    const trades = new Map(candles?.map(bar => [bar.date, bar]));
    const plots = series.map((line, i) => ({
      id: !candles && !i ? "main" : line.name,
      type: line.bar ? "bar" : "line", name: line.name, showSymbol: false,
      markLine: !candles && !i ? markLine : undefined, lineStyle: {width: 1.6},
      itemStyle: {color: line.color ?? color("accent")},
      data: line.values.map(n => n == null ? "-" : Number(n)),
    }));
    chart.setOption({
      animation: false, grid: {top: 18, right: 26, bottom: 68, left: 12, containLabel: true},
      tooltip: {trigger: "axis", renderMode: "richText", confine: true, axisPointer: {type: "cross"}},
      xAxis: {type: "category", data: dates, axisLabel: {color: color("muted")}, axisLine: {lineStyle: {color: color("line")}}},
      yAxis: {type: "value", scale: true, axisLabel: {color: color("muted")}, splitLine: {lineStyle: {color: color("line")}}},
      // 仅初始化时设置显示范围，之后沿用用户的缩放；禁用主图上下滚轮缩放，仅允许触控板左右滑或底部滑条调整。
      ...(!previous.current && {dataZoom: [{id: "slider", type: "slider", bottom: 8, height: 20,
        startValue: Math.max(0, dates.length - 120), end: 100, brushSelect: false}]}),
      series: candles ? [{
        id: "main", type: "candlestick", name: label, markLine,
        itemStyle: {color: color("up"), color0: color("down"), borderColor: color("up"), borderColor0: color("down")},
        data: dates.map(d => {
          const row = trades.get(d);
          return row ? [row.open, row.close, row.low, row.high].map(Number) : ["-", "-", "-", "-"];
        }),
      }, ...plots] : plots,
    }, {replaceMerge: ["series"]});
    previous.current = {content, selected};
  }, [theme, candles, dates, series, selected, label]);
  return visible ? <div className="web-plot" ref={el} aria-label={label} role="img"/> : <p className="subtitle">暂无本地数据</p>;
}

export function Periods({period, change}: {period: Period; change: (p: Period) => void}) {
  return <div className="segmented" role="group" aria-label="K 线周期">
    {(["day", "week", "month"] as const).map((id, i) =>
      <button key={id} aria-pressed={period === id} onClick={() => change(id)}>{["日", "周", "月"][i]} K</button>)}</div>;
}

const periods = [5, 10, 20, 30, 60, 120, 180, 250];
const palette = ["#ba8629", "#b179bb", "#4c83c6", "#639d71", "#9874af", "#b87148", "#50868d", "#78889a"];

export function PriceChart({chart, focus, select, stock = false}: {
  chart: Model["Chart"]; focus: string; select: (date: string) => void; stock?: boolean;
}) {
  const [ma, setMa] = useState([5, 10, 20, 30, 250]);
  const row = focus ? chart.bars.find(b => b.date === focus) : chart.bars.at(-1);
  const bars = new Map(chart.bars.map(b => [b.date, b]));
  const paused = chart.suspended_on && chart.suspended_on === focus;
  const dates = [...bars.keys()];
  if (paused) dates.push(focus);
  dates.sort();
  const series = periods.flatMap((n, i) => ma.includes(n) ? [{
    name: "MA" + n, color: palette[i], values: dates.map(date => bars.get(date)?.averages[n] ?? null),
  }] : []);
  return <div>
    <div className="web-line">
      {stock && <label>图表选日　<input type="date" value={focus} onChange={e => select(e.target.value)}/></label>}
      {focus && <button className="outline-button" onClick={() => select("")}>回到最新</button>}
      {paused ? <strong className="web-reason">{focus} 停牌</strong> : row ?
        <><b>{row.date}</b> 开 {num(row.open)}　高 {num(row.high)}　低 {num(row.low)}　收 {num(row.close)}
         　前收 {num(row.previous_close)}　涨跌 <Change value={row.change} suffix=""/> <Change value={row.change_pct}/>
         　成交量 {num(row.volume, 0)} {row.volume_unit}　成交额 {num(row.amount_yuan)} 元</> :
        focus && <span>{focus} 暂无该日数据</span>}
    </div>
    <div className="web-line">{periods.map((n, i) => <label key={n} style={{color: palette[i]}}>
      <input type="checkbox" checked={ma.includes(n)} onChange={() => setMa(ma.includes(n) ? ma.filter(k => k !== n) : [...ma, n])}/>
      MA{n} {ma.includes(n) && num(row?.averages[n])}</label>)}</div>
    <Plot dates={dates} label="K 线" candles={chart.bars} series={series} select={select} selected={focus}/>
    {row && <Sources items={row.inputs}/>}
  </div>;
}
