import { useEffect, useMemo, useRef, useState } from "react";
import { init, use, type EChartsType } from "echarts/core";
import { CandlestickChart, LineChart, BarChart } from "echarts/charts";
import { GridComponent, AxisPointerComponent, DataZoomComponent, MarkPointComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { validDay, visibleExtrema, comparePrice } from "./indexSeriesTypes";
import { activityPlotValue, activityUnit, type ActivityField } from "./activityTypes";
import type { PriceRange, ActivityRange } from "./storedViews";
import { amountText, priceText, scaledText } from "./overviewPriceText";
import { changeText } from "./ChartControls";

use([CandlestickChart, LineChart, BarChart, GridComponent, AxisPointerComponent, DataZoomComponent,
  MarkPointComponent, TooltipComponent, CanvasRenderer]);
export type Theme = "light" | "dark";
export type ChartWindow = { preset: string; start?: string; end?: string };
type Props = {
  name: string; unit: string; field: ActivityField; market: boolean; price?: PriceRange; activity?: ActivityRange;
  theme: Theme; onNavigating: (active: boolean) => void; onRange: (next: ChartWindow) => void; ma: number[]; activityMA: number[];
};
type Average = { parameters: { period: string }; value: string | null };
const average = (values: Average[] | undefined, period: number) => values?.find(v => v.parameters.period === String(period))?.value;
const digits = (value?: string | null) => value == null ? "—" : priceText(value, true);

/** 价格和量额共享同一坐标系、光标和选区。导航日期可以超出已返回的数值，缺值不补零。 */
export function OverviewChart({ name, unit, field, market, price, activity, theme, onNavigating, onRange, ma, activityMA }: Props) {
  const view = market ? activity : price;
  const host = useRef<HTMLDivElement>(null), legend = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | undefined>(undefined);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const pendingRange = useRef<ChartWindow | null>(null);
  const title = field === "volume" ? "成交量 VOL" : "成交额";
  const measure = activityUnit(field), scale = field === "amount" ? 8 : 4;
  const dates = view?.navigation_periods;
  const rows = view?.series.rows;
  const first = rows?.[0]?.start ?? view?.requested_range.start ?? "";
  const last = rows?.at(-1)?.end ?? view?.requested_range.end ?? "";
  const [selection, setSelection] = useState("");
  const [start, setStart] = useState(first), [end, setEnd] = useState(last);
  const [tooltip, setTooltip] = useState<{left: number; top: number}>();
  const index = useMemo(() => new Map(rows?.map((row, n) => [row.end, n])), [rows]);
  const selected = index.get(selection) ?? ((rows?.length ?? 0) - 1);
  const bar = price?.series.rows[selected], volume = activity?.series.rows[selected];
  const active = bar ?? volume;
  const bars = useMemo(() => price?.series.rows.map(row => ({ ...row, trade_date: row.end })), [price]);
  const extrema = useMemo(() => bars?.length ? visibleExtrema(bars, 0, bars.length - 1) : undefined, [bars]);
  const date = active ? unit === "日" ? active.end : `${active.start} — ${active.end}` : "—";
  const change = changeText(active?.change_pct.value);
  const total = volume?.total.value;
  const label = total == null ? "—" : market ? amountText(total) + "元" : scaledText(total, scale) + " " + measure;
  const cancelZoom = () => {
    clearTimeout(timer.current);
    if (pendingRange.current) {
      pendingRange.current = null;
      onNavigating(false);
    }
  };
  useEffect(() => {
    setStart(first); setEnd(last); setSelection(""); setTooltip(undefined);
  }, [first, last, view]);
  useEffect(() => {
    const el = host.current!;
    const instance = init(el, undefined, {renderer:"canvas"});
    chart.current = instance;
    const observer = new ResizeObserver(() => {
      if (instance.isDisposed()) return;
      if (el.clientWidth !== instance.getWidth() || el.clientHeight !== instance.getHeight()) instance.resize();
    });
    observer.observe(el);
    return () => { observer.disconnect(); cancelZoom(); instance.dispose(); chart.current = undefined; };
  }, []);

  useEffect(() => {
    const instance = chart.current!;
    if (!dates?.length || !rows?.length) { instance.clear(); return; }
    const root = getComputedStyle(document.documentElement);
    const color = (key: string) => root.getPropertyValue("--" + key).trim();
    const muted = color("muted"), line = color("line"), surface = color("surface");
    const axes = market ? [0] : [0, 1], activityAxis = market ? 0 : 1;
    const axisDates = dates.map(period => period.end);
    const aligned = axisDates.map(day => index.get(day));
    const activityRows = activity?.series.rows;
    const series: object[] = [];
    function averages(periods: number[], axis: number, isPrice: boolean) {
      for (const period of periods) {
        const stroke = color("ma" + period);
        series.push({ id: (isPrice ? "price" : field) + "-ma-" + period, type: "line", xAxisIndex: axis, yAxisIndex: axis,
          showSymbol: false, connectNulls: false, silent: true, lineStyle: { color: stroke, width: 1.2 }, itemStyle: { color: stroke },
          data: aligned.map(i => {
            if (i == null) return null;
            const value = average((isPrice ? bars?.[i] : activityRows?.[i])?.ma, period);
            return value == null ? null : isPrice ? Number(value) : activityPlotValue(value, field);
          }) });
      }
    }
    if (bars && extrema) {
      const {high, low} = extrema;
      const align = (candle: typeof high) => {
        const ratio = bars.indexOf(candle) / Math.max(1, bars.length - 1);
        return ratio < .2 ? "left" : ratio > .8 ? "right" : "center";
      };
      series.push({ id: "price", name, type: "candlestick", barMaxWidth: 20,
        itemStyle: { color: color("up"), color0: color("down"), borderColor: color("up"), borderColor0: color("down"),
          borderColorDoji: color("flat"), borderWidth: 1 },
        data: aligned.map(i => i == null ? [null, null, null, null] : [bars[i].open, bars[i].close, bars[i].low, bars[i].high].map(Number)),
        markPoint: { symbol: "circle", symbolSize: 4, silent: true, itemStyle: {color: muted},
          label: {color: muted, fontSize: 10, distance: 7}, data: [
            { coord: [high.end, Number(high.high)], label: {position: "top", align: align(high), formatter: "高 " + digits(high.high)} },
            { coord: [low.end, Number(low.low)], label: {position: "bottom", align: align(low), formatter: "低 " + digits(low.low)} }
          ] } });
      averages(ma, 0, true);
    }
    if (activityRows?.length) {
      series.push({ id: field, name: title, type: "bar", xAxisIndex: activityAxis, yAxisIndex: activityAxis, barMaxWidth: market ? 24 : 18,
        data: aligned.map(i => {
          if (i == null) return null;
          const candle = bars?.[i], direction = candle ? comparePrice(candle.close, candle.open) : 0;
          return { value: activityPlotValue(activityRows[i].total.value, field),
            itemStyle: { color: color(market ? "bar" : direction > 0 ? "up" : direction < 0 ? "down" : "flat"), opacity: market ? .85 : .52 } };
        }) });
      averages(activityMA, activityAxis, false);
    }
    const top = legend.current!.offsetHeight + 24;
    const height = Math.max(100, (instance.getHeight() - top - 120) * .7);
    const zoom = { xAxisIndex: axes, filterMode: "filter", minValueSpan: 0,
      startValue: axisDates.indexOf(rows[0].end), endValue: axisDates.indexOf(rows.at(-1)!.end) };
    const pointer = { label: {show: true, color: surface, backgroundColor: muted} };
    instance.setOption({
      animation: false, backgroundColor: "transparent", textStyle: {fontFamily: getComputedStyle(document.body).fontFamily},
      grid: market ? [{left:8, right:66, top, bottom:78}] : [{left:8, right:66, top, height}, {left:8, right:66, top:top+height+42, bottom:78}],
      xAxis: axes.map(gridIndex => ({ type:"category", gridIndex, data:axisDates, boundaryGap:true,
        axisLabel: {show:market || gridIndex===1, color:muted, fontSize:10, hideOverlap:true, formatter:(value:string)=>value.slice(2).replaceAll("-","/")},
        axisLine:{lineStyle:{color:line}}, axisTick:{show:false}, axisPointer:pointer })),
      yAxis: axes.map(gridIndex => ({ type:"value", gridIndex, scale:!market && !gridIndex, splitNumber:gridIndex ? 2 : 4,
        position:"right", name:gridIndex ? `${title}（${measure}）` : "", nameTextStyle:{color:muted, fontSize:10},
        axisLabel:{color:muted, fontSize:10, formatter:(value:number)=>value.toLocaleString("zh-CN",{maximumFractionDigits:0})},
        splitLine:{lineStyle:{color:line,type:"dashed",opacity:.6}}, axisPointer:pointer })),
      axisPointer:{link:[{xAxisIndex:"all"}],lineStyle:{color:muted,type:"dashed",width:1}},
      tooltip:{trigger:"axis", showContent:false, axisPointer:{type:"cross", crossStyle:{color:muted,width:1}}},
      dataZoom: [
        {...zoom, type:"slider", bottom:5, height:24, left:8, right:66, borderColor:line, backgroundColor:color("sidebar"),
          fillerColor:color("accent-soft"), handleStyle:{color:surface,borderColor:color("accent-line")}, moveHandleSize:0,
          emphasis:{handleStyle:{borderColor:color("accent")}}, showDetail:false, brushSelect:false,
          dataBackground:{lineStyle:{color:color("bar")},areaStyle:{color:color("bar"),opacity:.12}},
          selectedDataBackground:{lineStyle:{color:color("accent")},areaStyle:{color:color("accent"),opacity:.12}}},
        {...zoom, type:"inside", zoomOnMouseWheel:true,moveOnMouseMove:true,preventDefaultMouseMove:true}
      ], series
    }, {notMerge:true});
    // 滚轮后的连续拖动共用最后一个范围。按住指针期间不发请求，避免中途重绘清掉选区。
    const el = host.current!;
    let dragging = false;
    const scheduleRange = () => {
      clearTimeout(timer.current);
      if (dragging || !pendingRange.current) return;
      timer.current = setTimeout(() => {
        const next = pendingRange.current;
        cancelZoom();
        if (next) onRange(next);
      }, 120);
    };
    const press = () => { dragging = true; clearTimeout(timer.current); };
    const release = () => {
      if (!dragging) return;
      dragging = false;
      scheduleRange();
    };
    const navigate = () => {
      const zoom = (instance.getOption() as {dataZoom: {startValue:number; endValue:number}[]}).dataZoom[0];
      const a = dates[Math.round(zoom.startValue)], b = dates[Math.round(zoom.endValue)];
      if (!a || !b) return;
      setStart(a.start); setEnd(b.end);
      pendingRange.current = {preset:"custom", start:a.start, end:b.end};
      onNavigating(true);
      scheduleRange();
    };
    const point = (event: unknown) => {
      const axes = (event as {axesInfo?:{axisDim?:string; value?:number}[]}).axesInfo;
      const i = axes?.find(axis => axis.axisDim === "x")?.value;
      if (i != null && aligned[i] != null) setSelection(axisDates[i]);
    };
    instance.on("datazoom", navigate); instance.on("updateAxisPointer", point);
    el.addEventListener("pointerdown", press, true);
    window.addEventListener("pointerup", release, true);
    window.addEventListener("pointercancel", release, true);
    window.addEventListener("blur", release);
    return () => {
      el.removeEventListener("pointerdown", press, true);
      window.removeEventListener("pointerup", release, true);
      window.removeEventListener("pointercancel", release, true);
      window.removeEventListener("blur", release);
      cancelZoom();
      if (!instance.isDisposed()) {
        instance.off("datazoom", navigate);
        instance.off("updateAxisPointer", point);
      }
    };
  }, [dates, rows, bars, extrema, activity, theme, onNavigating, onRange, ma, activityMA, index, market, field, measure, title, name]);

  function readAverages(periods: number[], data: Average[] | undefined, isPrice = false) {
    return periods.map(period => {
      const value = average(data, period);
      return <span className={"ma-value ma-" + period} key={period}>MA{period}{unit} {isPrice ? digits(value) : scaledText(value, scale)}</span>;
    });
  }
  const meta = <><span className="numeric">{date}</span>
    {!market && <><span>开 <strong className="numeric">{digits(bar?.open)}</strong></span>
      <span>高 <strong className="numeric">{digits(bar?.high)}</strong></span><span>低 <strong className="numeric">{digits(bar?.low)}</strong></span>
      <span>收 <strong className="numeric">{digits(bar?.close)}</strong></span></>}
    <span className={change.color}>{change.text}</span><span>{title} <strong className="numeric">{label}</strong></span></>;
  const coverage = view?.source_coverage;
  return <>
    <div className="chart-meta" id="chart-readout" data-incomplete={bar?.incomplete_reasons.join(" ") || undefined}>{meta}{!market && <span className="legend-candle">实心 K · 红收&gt;开 / 绿收&lt;开</span>}</div>
    <div className="amount-toolbar"><span>{market ? "全市场成交额 · 亿元" : `${name} · ${title} · ${unit}周期合计 · ${measure}`}</span></div>
    <div className="ma-chart-frame">
      <div className="ma-on-chart" id="overview-ma-readout" ref={legend}>
        <div className="ma-readout-row"><b>{date}</b></div>
        {!market && <div className="ma-readout-row"><b>价格</b>{readAverages(ma, bar?.ma, true)}</div>}
        <div className="ma-readout-row"><b>{title}（{measure}）</b>{readAverages(activityMA, volume?.ma)}</div>
      </div>
      {extrema && <span id="chart-extrema" className="sr-only" aria-label="可见区间高低点">
        高 {digits(extrema.high.high)}（{extrema.high.end}）　低 {digits(extrema.low.low)}（{extrema.low.end}）</span>}
      <div className="chart-host" id="detail-chart" ref={host} role="region" tabIndex={0}
        data-price={price?.snapshot_id} data-activity={activity?.activity_id}
        aria-describedby={extrema ? "chart-readout chart-extrema chart-help" : "chart-readout chart-help"}
        aria-label={market ? "全市场成交额图表" : unit + "K图表"} onKeyDown={event => {
          if (!rows?.length || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
          event.preventDefault();
          const i = event.key === "Home" ? 0 : event.key === "End" ? rows.length - 1 : Math.min(rows.length-1, Math.max(0, selected + (event.key === "ArrowLeft" ? -1 : 1)));
          setSelection(rows[i].end);
          chart.current?.dispatchAction({type:"showTip", seriesIndex:0, dataIndex:dates?.findIndex(d => d.end === rows[i].end)});
        }}
        onPointerLeave={() => setTooltip(undefined)} onPointerMove={event => {
          if (!active) return;
          const rect = event.currentTarget.getBoundingClientRect();
          const x = event.clientX - rect.left, y = event.clientY - rect.top;
          setTooltip(y < rect.height - 65 && y > 70 ? {left: x + 190 < rect.width ? x + 16 : Math.max(0, x - 190), top: Math.min(y, rect.height - 200)} : undefined);
        }}/>
      {tooltip && active && <div className="chart-meta tooltip-values chart-tooltip" style={tooltip} aria-hidden="true">{meta}</div>}
    </div>
    <div className="chart-bottom"><p id="chart-help">滚轮缩放 · 拖动底部选区 <span aria-hidden="true">/</span> 聚焦图表后 ← → 查看数据</p>
      <div className="keyboard-range"><label htmlFor="range-start">区间</label>
        <input type="date" id="range-start" aria-label="显示区间开始日期" min={coverage?.start} max={coverage?.end} value={start}
          onChange={event => { cancelZoom(); setStart(event.target.value); }}/><span>—</span>
        <input type="date" id="range-end" aria-label="显示区间结束日期" min={coverage?.start} max={coverage?.end} value={end}
          onChange={event => { cancelZoom(); setEnd(event.target.value); }}/>
        <button className="outline-button" disabled={!coverage || !validDay(start) || !validDay(end) || start > end || start < coverage.start || end > coverage.end}
          onClick={() => { cancelZoom(); onRange({preset:"custom",start,end}); }}>应用</button>
      </div>
    </div>
  </>;
}
