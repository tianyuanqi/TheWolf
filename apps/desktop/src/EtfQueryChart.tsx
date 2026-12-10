import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { init, use, type EChartsType } from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { AxisPointerComponent, GridComponent, MarkPointComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EtfView } from "./stockLookupClient";

use([BarChart, LineChart, AxisPointerComponent, GridComponent, MarkPointComponent, TooltipComponent, CanvasRenderer]);

type Row = EtfView["rows"][number];
type Notice = EtfView["notices"][number];
export const etfNumber = (v: number | null | undefined, digits = 2) => v == null ? "—" : v.toLocaleString("zh-CN", {minimumFractionDigits:digits, maximumFractionDigits:digits});
export function etfPct(v: number | null | undefined, signed = false) {
  return v == null ? "—" : (signed && v > 0 ? "+" : "") + etfNumber(v) + "%";
}

export function etfCurrency(currency?: string | null) {
  const names: Record<string, string> = {CNY: "元", USD: "美元", HKD: "港元"};
  return currency ? names[currency] ?? currency : "";
}

export function etfQuantity(v: number | null | undefined, unit: string, signed = false) {
  if (v == null) return "—";
  const magnitude = Math.abs(v);
  const scale = magnitude >= 1e8 ? 1e8 : magnitude >= 1e4 ? 1e4 : 1;
  return (signed && v > 0 ? "+" : "") + etfNumber(v / scale) + " " + (scale === 1e8 ? "亿" : scale === 1e4 ? "万" : "") + unit;
}

function readings(row: Row, tracking: boolean, volume: boolean) {
  if (tracking) return ["基金 " + etfPct(row.fund_return) + (row.return_estimated ? "（估算）" : ""), "基准 " + etfPct(row.benchmark_return)];
  const trade = etfCurrency(row.trade_currency), nav = etfCurrency(row.nav_currency);
  const perShare = (v: number | null | undefined, digits: number, unit: string) => v == null ? "—" :
    etfNumber(v, digits) + (unit ? " " + unit + "/份" : "（币种待核）");
  const prices = row.open != null || row.high != null || row.low != null ?
    ["开盘 " + perShare(row.open,3,trade), "最高 " + perShare(row.high,3,trade), "最低 " + perShare(row.low,3,trade)] : [];
  return [...prices, "收盘 " + perShare(row.close, 3, trade), "单位净值 " + perShare(row.nav, 4, nav),
    ...(row.cumulative_nav != null ? ["累计净值 " + perShare(row.cumulative_nav,4,nav)] : []),
    ...(row.reported_size_cny != null ? ["上交所披露规模 " + etfQuantity(row.reported_size_cny, "元")] : []),
    volume ? "成交量 " + etfQuantity(row.volume,"份") : "成交额 " + etfQuantity(row.amount,trade || "（币种待核）")];
}

/** 同一价格轴只叠加可对齐的金额。遇到币种变化时保留原日期和逐日原值。 */
function priceSeries(rows: Row[]) {
  const lastTrade = rows.filter(row => row.close != null || row.amount != null).at(-1);
  const lastNav = rows.filter(row => row.nav != null).at(-1);
  const currency = lastTrade ? lastTrade.trade_currency ?? null : lastNav?.nav_currency ?? null;
  const tradeMatches = (row: Row) => (row.trade_currency ?? null) === currency;
  const navMatches = (row: Row) => Boolean(currency) && row.nav_currency === currency &&
    (row.close == null && row.amount == null || tradeMatches(row));
  return {
    currency,
    close: rows.map(row => tradeMatches(row) ? row.close : null),
    amount: rows.map(row => tradeMatches(row) && row.amount != null ? row.amount / 1e8 : null),
    nav: rows.map(row => navMatches(row) ? row.nav : null),
    navHidden: rows.some(row => row.nav != null && !navMatches(row)),
    tradeHidden: rows.some(row => (row.close != null || row.amount != null) && !tradeMatches(row))
  };
}

/** 图表只读服务端给出的价格、收益和交易日。空值保留缺口，鼠标与键盘共用日期读数。 */
export function EtfQueryChart({view, theme, tracking = false, volume = false, changeVolume, openNotice}: {
  view: EtfView; theme: string; tracking?: boolean; volume?: boolean; changeVolume?: (volume: boolean) => void; openNotice: (notice: Notice) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  const [index, setIndex] = useState(-1);
  const rows = view.rows;
  const pricesByCurrency = useMemo(() => priceSeries(rows), [rows]);
  const unit = etfCurrency(pricesByCurrency.currency);
  const showNav = pricesByCurrency.nav.some(value => value != null);
  const selected = index >= 0 && index < rows.length ? index : rows.length - 1;
  const visible = rows[selected];
  const noticesAtPoint = visible ? view.notices.filter(n => n.public === visible.date) : [];
  const hasChart = tracking ? rows.some(r => r.fund_return != null || r.benchmark_return != null) :
    showNav || pricesByCurrency.close.some(value => value != null) ||
    (volume ? rows.some(r => r.volume != null) : pricesByCurrency.amount.some(value => value != null));
  useEffect(() => {
    if (!host.current || !hasChart) return;
    const instance = init(host.current);
    chart.current = instance;
    const styles = getComputedStyle(host.current);
    const color = (name: string) => styles.getPropertyValue(name).trim();
    const muted = color("--m-muted"), line = color("--m-line"), blue = color("--ma20"), gold = color("--ma5");
    const dates = rows.map(row=>row.date);
    const category = {type:"category", data:dates, axisLabel:{color:muted,fontSize:10, hideOverlap:true,
      formatter:(date:string)=>date.slice(5)}, axisTick:{show:false}, axisLine:{lineStyle:{color:line}},
      axisPointer:{label:{show:false}}, boundaryGap:false};
    const vertical = {type:"value", scale:true, splitNumber:4, axisLabel:{color:muted, fontSize:10,
      formatter:(v:number)=>tracking ? etfNumber(v,1)+"%" : etfNumber(v,2)}, splitLine:{lineStyle:{color:line, type:"dashed"}}};
    const prices = tracking ? rows.map(r => r.fund_return) : pricesByCurrency.close;
    const comparison = tracking ? rows.map(r => r.benchmark_return) : pricesByCurrency.nav;
    const noticeByDate = new Map<string, Notice>();
    for (const notice of view.notices) if (!noticeByDate.has(notice.public)) noticeByDate.set(notice.public, notice);
    const marks = rows.flatMap((r,i)=>noticeByDate.has(r.date) && prices[i] != null
      ? [{name:r.date, coord:[r.date, prices[i]], value:"公"}] : []);
    const primary = {name:tracking?"基金收益":"场内收盘价", type:"line", data:prices, showSymbol:rows.length===1,
      connectNulls:false, symbolSize:4, lineStyle:{width:2.4}, itemStyle:{color:blue}, areaStyle:{color:blue,opacity:.065},
      markPoint:{symbol:"circle",symbolSize:16,symbolOffset:[0,-10], itemStyle:{color:color("--m-surface"),borderColor:blue},
        label:{formatter:"{c}",color:blue,fontSize:9},data:marks}};
    const secondary = {name:tracking?"基准收益":"单位净值", type:"line", data:comparison, showSymbol:!tracking || rows.length===1,
      connectNulls:false, symbolSize:4, lineStyle:{width:1.6,type:"dashed"},itemStyle:{color:gold}};
    const amount = {name:volume?"成交量":"成交额",type:"bar",xAxisIndex:1,yAxisIndex:1,
      data:volume ? rows.map(r=>r.volume==null?null:r.volume/1e8) : pricesByCurrency.amount,barMaxWidth:12,itemStyle:{color:color("--sq-bar")}};
    const grid = {left:55,right:15};
    instance.setOption({
      animation:false, grid:tracking?{...grid,top:16,bottom:28}:[{...grid,top:16,height:"46%"},{...grid,top:"67%",bottom:28}],
      tooltip:{trigger:"axis",confine:true,renderMode:"richText",formatter:(list: {dataIndex:number}[])=>{
        const r=rows[list[0]?.dataIndex];return r ? [r.date,...readings(r,tracking,volume)].join("\n") : "";
      }},
      xAxis:tracking ? category : [{...category,axisLabel:{show:false}},{...category,gridIndex:1}],
      yAxis:tracking ? vertical : [vertical,{type:"value",gridIndex:1,splitNumber:2,name:volume?"亿份":unit?"亿"+unit:"亿（币种待核）",
        nameTextStyle:{color:muted,fontSize:10},nameGap:4,axisLabel:{color:muted,fontSize:10},splitLine:{show:false}}],
      axisPointer:{link:[{xAxisIndex:"all"}]},series:tracking?[primary,secondary]:showNav?[primary,secondary,amount]:[primary,amount]
    });
    instance.on("updateAxisPointer", (event:unknown)=>{
      const pos=(event as {axesInfo?:{value?:number|string}[]}).axesInfo?.[0]?.value;
      if(typeof pos==="number") setIndex(pos);
      if(typeof pos==="string") setIndex(dates.indexOf(pos));
    });
    instance.on("click",(event:unknown)=>{
      const mark=event as {componentType?:string; name?:string};
      const notice=mark.name && noticeByDate.get(mark.name);
      if(mark.componentType==="markPoint" && notice) openNotice(notice);
    });
    const observer = new ResizeObserver(()=>instance.resize());
    observer.observe(host.current);
    return ()=>{ observer.disconnect(); instance.dispose(); chart.current=null; };
  },[rows,view.notices,hasChart,tracking,volume,unit,theme,openNotice,pricesByCurrency,showNav]);
  useEffect(()=>setIndex(-1),[rows]);
  const stepDate = (e: KeyboardEvent<HTMLElement>) => {
    if (!rows.length || !["ArrowLeft","ArrowRight","Home","End"].includes(e.key)) return;
    e.preventDefault();
    const i=e.key==="Home"?0:e.key==="End"?rows.length-1:Math.max(0,Math.min(rows.length-1,selected+(e.key==="ArrowLeft"?-1:1)));
    setIndex(i); chart.current?.dispatchAction({type:"showTip",seriesIndex:0,dataIndex:i});
  };
  return <>
    <div className="eq-legend"><span><i/>{tracking?"基金净值收益":"场内收盘价"}</span>
      {(tracking || showNav) && <span><i className="eq-dashed"/>{tracking?view.benchmark_name||"业绩比较基准":"单位净值"}</span>}
      <small>{tracking?"区间起点为 0%":unit?unit+" / 份":hasChart?"场内计价币种待核":""}</small></div>
    {!tracking && pricesByCurrency.navHidden && <p className="eq-foot">部分净值的币种与场内价格不同或待核，可在逐日读数中查看原值。</p>}
    {!tracking && pricesByCurrency.tradeHidden && <p className="eq-foot">场内币种发生变化，其他币种的原值见逐日读数。</p>}
    {hasChart ? <div className={tracking?"eq-chart eq-trackchart":"eq-chart"} ref={host} role="img" tabIndex={0}
      aria-label={tracking?"基金与基准同区间收益，方向键逐日查看":showNav?"场内收盘价、单位净值与成交图，方向键逐日查看":"场内价格与成交图，方向键查看逐日原值"} onKeyDown={stepDate}/> :
      <p className="eq-chart-empty" tabIndex={rows.length?0:undefined} onKeyDown={stepDate}>{tracking?"所选区间暂无可绘制的收益数据。":
        rows.length?"所选区间暂无可绘制的行情。可用方向键查看逐日原值。":"所选区间暂无行情数据。"}</p>}
    <div className="eq-chart-tail">
      {!tracking && <div className="eq-switch" role="group" aria-label="成交副图">{["成交额","成交量"].map((v,i)=>
        <button key={v} aria-pressed={volume===Boolean(i)} onClick={()=>changeVolume?.(Boolean(i))}>{v}</button>)}</div>}
      {visible && <span>{visible.date}　{readings(visible,tracking,volume).join("　")}</span>}
      {noticesAtPoint.map(n=><button className="eq-link" key={n.source+n.title} onClick={()=>openNotice(n)}>{n.title} ↗</button>)}
    </div>
  </>;
}
