import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { init, use } from "echarts/core";
import { TitleComponent, type DataZoomComponentOption } from "echarts/components";
import "./Charts";
import { useDisplay } from "../Workspace";
import { useJobs } from "./Jobs";
import type { Model } from "./client";
import { bindChartDateRangeWheel, resolveBound } from "./chartWheel";
import { RangeControls, useToolbar } from "./OverviewControls";
import { indices, percent, tone, type Dates, type Range, type Window } from "./overviewView";
import { amount, conversion, cumulative, money, shares, span, windowFor, type MarketEvent, type Member } from "./flowsView";
import { coordinate, options, singleLayers, type PlotData } from "./flowsChartOptions";
import { num, unit } from "./shared";

use([TitleComponent]);

type Props = {
  data: Model["Flows"]; member?: Member; dates: string[]; view: Window; visible: Dates;
  range: Range; setRange: (range: Range) => void; pinned?: string; pin: (date?: string) => void;
  locate: (date: string) => void; events?: MarketEvent[]; openDetail: (date: string) => void;
};
type Chart = ReturnType<typeof init>;
type CanvasProps = PlotData & {
  select: (date: string) => void; hover: (date?: string) => void; zoom: (view: Window) => void;
  markers: Map<string, MarketEvent[]>; openDetail: (date: string) => void;
};

/** 标点直接使用图表坐标，按交易日合并。用按钮保留键盘操作及原始发布日期提示。 */
function placeMarkers(chart: Chart, plot: PlotData, overlay: HTMLDivElement) {
  for (const marker of overlay.querySelectorAll<HTMLElement>("[data-event-date]")) {
    const date = marker.dataset.eventDate!;
    const i = plot.dates.indexOf(date);
    const value = coordinate(plot.member ? plot.rows[i]?.shares : plot.days[i]?.flow_yuan);
    const x = chart.convertToPixel({xAxisIndex: 0}, date);
    const y = value == null ? 32 : chart.convertToPixel({yAxisIndex: 0}, value);
    marker.style.left = x + "px";
    marker.style.top = Math.max(29, y) + "px";
  }
}

/** 只在有日值时挂载一次画布，切换成员、主题和锁定状态沿用实例。 */
function Canvas(props: CanvasProps) {
  const {theme} = useDisplay();
  const host = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const instance = useRef<Chart | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const {days, dates, member, pinned, layer, view, markers, openDetail} = props;
  const drawn = useRef(view);

  // 离开页面时在 DOM 移除前断开尺寸监听，避免旧回调再定位已卸载的标点。
  useLayoutEffect(() => {
    const element = host.current!;
    const chart = init(element, null, {renderer: "canvas"});
    instance.current = chart;
    const at = (x: number, y: number) => {
      if (![0, 1].some(gridIndex => chart.containPixel({gridIndex}, [x, y]))) return;
      const index = chart.convertFromPixel({xAxisIndex: 0}, x);
      return latest.current.dates[index];
    };
    chart.getZr().on("click", e => {
      const date = at(e.offsetX, e.offsetY);
      if (date) latest.current.select(date);
    });
    chart.getZr().on("mousemove", e => {
      if (!latest.current.pinned) latest.current.hover(at(e.offsetX, e.offsetY));
    });
    chart.on("globalout", () => latest.current.hover());
    let frame = 0;
    chart.on("datazoom", () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const zoom = (chart.getOption().dataZoom as DataZoomComponentOption[])[0];
        const {dates, zoom: update} = latest.current;
        const first = resolveBound(zoom.startValue, zoom.start, dates, 0);
        const last = resolveBound(zoom.endValue, zoom.end, dates, dates.length - 1);
        if (first === drawn.current.first && last === drawn.current.last) return;
        drawn.current = {first, last};
        update(drawn.current);
      });
    });
    const unbind = bindChartDateRangeWheel(element, chart, {
      getDates: () => latest.current.dates, sliderZonePx: 28, leftPad: 32, rightPad: 36, minSpan: 10,
    });
    const resize = new ResizeObserver(() => {
      if (chart.getHeight() === element.clientHeight && chart.getWidth() === element.clientWidth) return;
      chart.resize();
      chart.setOption(options(chart, latest.current), {notMerge: true});
      placeMarkers(chart, latest.current, overlay.current!);
    });
    resize.observe(element);
    return () => {
      unbind();
      resize.disconnect();
      cancelAnimationFrame(frame);
      chart.dispose();
      instance.current = null;
    };
  }, []);

  // 工作台在布局阶段切换主题，随后读取新主题颜色。
  useEffect(() => {
    const chart = instance.current!;
    drawn.current = latest.current.view;
    chart.setOption(options(chart, latest.current), {notMerge: true});
  }, [days, theme, member, layer, pinned]);
  useEffect(() => {
    const chart = instance.current!;
    if (drawn.current.first !== view.first || drawn.current.last !== view.last) {
      chart.dispatchAction({type: "dataZoom", startValue: view.first, endValue: view.last}, {silent: true});
      drawn.current = view;
    }
    // 滑条与手势只更新窗口累计线，不重置图表和拖动中的手柄。
    if (!member) chart.setOption({series: [{id: "pool-cum", data: cumulative(days, view)}]});
  }, [view.first, view.last]);
  useEffect(() => {
    placeMarkers(instance.current!, latest.current, overlay.current!);
  }, [days, theme, member, layer, pinned, view.first, view.last, markers]);

  return <div className="ff-chart-host">
    <div id="main-chart" ref={host} role="img" aria-label="大资金动向主图"/>
    <div className="ff-markers" ref={overlay}>
      {[...markers].map(([date, items]) => {
        const index = dates.indexOf(date);
        if (index < view.first || index > view.last) return null;
        const starred = items.some(e => e.starred);
        return <button className={"ff-marker" + (starred ? " starred" : "")} key={date} data-event-date={date}
          aria-label={date + " 关联大事"} title={items.map(e => e.event_date + " " + e.title).join("\n")}
          onClick={() => openDetail(date)}>{starred ? "★" : items.length > 1 ? items.length : ""}</button>;
      })}
    </div>
  </div>;
}

function Readout({plot, index, events, unlock, show}: {
  plot: PlotData; index: number; events?: MarketEvent[]; unlock: () => void; show: (date: string) => void;
}) {
  const {member, pinned} = plot;
  const d = plot.days[index], row = plot.rows[index];
  const info = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = info.current!;
    // 单只、折算标记和大事胶囊可能同日出现，先留足操作区，再按所需宽度收紧读数。
    function fit() {
      el.style.removeProperty("zoom");
      if (el.scrollWidth > el.clientWidth) el.style.zoom = String((el.clientWidth - 4) / el.scrollWidth);
    }
    fit();
    const resize = new ResizeObserver(fit);
    resize.observe(el.parentElement!);
    return () => resize.disconnect();
  }, [d, row, pinned, events]);
  const ratio = member ? row?.amt_ratio_20 : d?.amt_ratio_20;
  const turnover = <span>成交 <b>{amount(member ? row?.amount_yuan : d?.amount_yuan)}</b><span className="muted">({unit(ratio, "x")})</span></span>;
  const net = member ? row?.flow_yuan : d?.flow_yuan;
  const flow = <span>净申赎 <b className={tone(net)}>{money(net)}</b></span>;
  return <div className="ff-pin-bar" id="pin-bar" role="status" data-pinned={!!pinned}>
    <div className="ff-pin-info numeric" id="pin-info" ref={info}>
      {!d ? "—" : <>
        <span className={pinned ? "pin-tag" : "pin-date-muted"}>{pinned && "● 已锁定 "}{d.date}</span>
        {member ? <>
          <span>收 <b>{num(row?.close, 3)}</b></span><span>折溢价 <b className={tone(row?.premium_pct)}>{percent(row?.premium_pct)}</b></span>
          <span>份额 <b>{shares(row?.shares)}</b></span>{flow}{turnover}
          {conversion(row) && <span className="ff-conv-pill" title={conversion(row)}>已折算</span>}
        </> : <>
          {flow}<span className="muted">{d.valid_flow}/{d.total_count}只</span>{turnover}
          <span>占三市 <b>{unit(d.share_of_market_pct, "%")}</b></span><span className="muted">全市场 {amount(d.market_yuan)}</span>
        </>}
      </>}
    </div>
    <div className="ff-pin-actions">
      {events?.length && d && <button className="ff-pin-event-chip" title={events.map(e => e.event_date + " " + e.title).join("\n")}
        onClick={() => show(d.date)}>● {events.length > 1 ? events.length + "条大事" : events[0].title}</button>}
      {pinned ? <button className="pin-btn-ghost" onClick={unlock}>解锁</button> : <span className="pin-idle-hint">单击锁定</span>}
    </div>
  </div>;
}

function Legend({member, layer, marks}: {member?: Member; layer: string; marks: boolean}) {
  const swatch = (name: string, paint: string, bar = false) => <span className="ff-legend-item">
    <i className={bar ? "ff-swatch" : "ff-swatch-line"} style={{background: "var(--" + paint + ")"}}/>{name}</span>;
  return <div className="ff-legend-strip" id="chart-legend">
    <span className="ff-legend-items">
      {member ? <>{swatch("总份额(亿份)", "accent")}{swatch("收盘价(元)", "ma5")}</> : <>
        {swatch("净申购", "up", true)}{swatch("净赎回", "down", true)}{swatch("区间累计(右轴·亿)", "accent")}
        {layer === "turnover-share" ? <>{swatch("池成交额", "bar", true)}{swatch("占三市比重(%)", "ma5")}</>
          : swatch(indices[layer.slice(6)], "ma5")}
      </>}
      {marks && <span className="ff-legend-item"><i className="ff-swatch-dot"/>标星/大事</span>}
    </span>
    <span>{member ? "观察“价跌份额涨”背离 · 点「观察池合计」返回" : "缺失不按零计"}</span>
  </div>;
}

export function FlowsChart({data, member, dates, view, visible, range, setRange, pinned, pin, locate, events, openDetail}: Props) {
  const {notify} = useJobs();
  const [poolLayer, setPoolLayer] = useState("turnover-share");
  const [singleLayer, setSingleLayer] = useState("flow");
  const [mode, setMode] = useState("all");
  const [hovered, hover] = useState<string>();
  useToolbar();
  const rows = useMemo(() => {
    const byDate = new Map(member?.rows.map(row => [row.date, row]));
    return dates.map(date => byDate.get(date));
  }, [member, dates]);
  const markers = useMemo(() => {
    const grouped = new Map<string, MarketEvent[]>();
    for (const item of events ?? []) {
      if (!item.trading_date || mode === "none" || (mode === "starred" && !item.starred)) continue;
      if (!grouped.has(item.trading_date)) grouped.set(item.trading_date, []);
      grouped.get(item.trading_date)!.push(item);
    }
    return grouped;
  }, [mode, events]);
  const layer = member ? singleLayer : poolLayer;
  const plot = {days: data.daily, dates, member, view, pinned, rows, layer, refIndices: data.ref_indices};
  const empty = !data.as_of || (member && !member.cached);
  const date = pinned ?? hovered ?? (data.as_of && data.as_of >= visible.start && data.as_of <= visible.end ? data.as_of : visible.end);
  function changeRange(next: Range) {
    const window = windowFor(dates, next);
    if (pinned && (!window || pinned < dates[window.first] || pinned > dates[window.last])) pin();
    hover(undefined);
    setRange(next);
  }
  function apply(next: Dates) {
    if (next.start && next.end && next.start > next.end) {
      notify("起始日期不能晚于结束日期");
      return false;
    }
    const window = next.start && next.end && windowFor(dates, next);
    if (!window || empty || !data.daily.slice(window.first, window.last + 1).some((day, i) => {
      const row = rows[window.first + i];
      return member ? row && (row.close != null || row.shares != null || row.unit_nav != null || row.amount_yuan != null)
        : day.amount_yuan != null || day.flow_yuan != null || day.date === data.as_of;
    })) {
      notify("所选区间暂无数据");
      return false;
    }
    changeRange(next);
    return true;
  }
  function unlock() { pin(); hover(undefined); }
  useEffect(() => {
    function keydown(e: KeyboardEvent) {
      if (document.querySelector("dialog[open]")) return;
      if (e.key === "Escape") {
        const pop = document.querySelector<HTMLDetailsElement>(".ff-toolbar details[open]");
        if (pop) pop.open = false;
        else unlock();
        return;
      }
      if (!pinned || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      if (e.target instanceof HTMLElement && e.target.closest("input,select,textarea")) return;
      e.preventDefault();
      const index = dates.indexOf(pinned) + (e.key === "ArrowRight" ? 1 : -1);
      if (dates[index]) locate(dates[index]);
    }
    document.addEventListener("keydown", keydown);
    return () => document.removeEventListener("keydown", keydown);
  }, [pinned, dates, locate]);

  return <section className="ff-chart-card" aria-labelledby="chart-active-title">
    <div className="ff-toolbar cockpit-toolbar">
      <div className="ff-toolbar-left">
        <div className="ff-active-title">
          <h2 id="chart-active-title" title={member?.name}>{member?.short_name ?? "观察池合计"}</h2>
          <small className="numeric">{member?.code ?? data.members.length + "只"}</small>
        </div>
        <RangeControls preset={typeof range === "number" ? range : null} dates={empty ? {start: "", end: ""} : visible}
          all={span(dates, {first: 0, last: dates.length - 1})} apply={apply} choose={changeRange}/>
      </div>
      <div className="ff-toolbar-right">
        {member ? <select className="cockpit-select" aria-label="单只副图指标" value={singleLayer} onChange={e => setSingleLayer(e.target.value)}>
          {Object.entries(singleLayers).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select> : <select className="cockpit-select" aria-label="观察池副图指标" value={poolLayer} onChange={e => setPoolLayer(e.target.value)}>
          <option value="turnover-share">池成交额与占三市比重</option>
          {Object.entries(indices).map(([sid, name]) => <option key={sid} value={"index-" + sid}>对照 · {name}</option>)}
        </select>}
        <select className="cockpit-select" aria-label="图上大事记标点显示方式" value={mode} onChange={e => setMode(e.target.value)}>
          <option value="all">标点：全部大事</option><option value="starred">标点：仅标星</option><option value="none">标点：隐藏</option>
        </select>
      </div>
    </div>
    <Readout plot={plot} index={empty ? -1 : dates.indexOf(date)} events={markers.get(date)} unlock={unlock} show={openDetail}/>
    <Legend member={member} layer={layer} marks={mode !== "none"}/>
    {empty ? <div className="ff-chart-host ff-chart-empty">
      {member && !member.cached ? "当前标的尚未下载本地日值，请点击右上角「更新数据」" : "暂无本地数据"}
    </div> : <Canvas {...plot} {...{markers, openDetail, hover}} select={d => {pin(d === pinned ? undefined : d); hover(undefined);}}
      zoom={next => changeRange(span(dates, next))}/>}
    <div className="ov-chart-foot">
      <span>单击锁定 · ← → 微调 · 触控板双指捏合/左右滑或底部滑条调区间</span>
      <span className="numeric" id="chart-window-span">{empty ? "—" : `窗口：${visible.start} 至 ${visible.end}`}</span>
    </div>
  </section>;
}
