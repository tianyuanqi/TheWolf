import { useEffect, useMemo, useRef, useState } from "react";
import { init, use, type EChartsCoreOption, type EChartsType } from "echarts/core";
import { CandlestickChart, LineChart, BarChart } from "echarts/charts";
import { GridComponent, AxisPointerComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useDisplay } from "./Workspace";
import { monthsBefore } from "./indexSeriesTypes";
import type { Candle, FinancialReport, Research } from "./stockLookupClient";

use([CandlestickChart, LineChart, BarChart, GridComponent, AxisPointerComponent, TooltipComponent, CanvasRenderer]);

export function num(value: string | null | undefined, scale = 1, digits = 2) {
  return value == null ? "—" : (Number(value) / scale).toLocaleString("zh-CN", {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
const signed = (v: string | null) => v == null ? "—" : (Number(v) > 0 ? "+" : "") + num(v);
const seriesNumber = (value: string | null | undefined, scale = 1) => value == null ? null : Number(value) / scale;

/** 使用纯文本提示框，并随图容器及主题重新测量。保留键盘读数。 */
function Chart({option, label, className, onIndex, index, theme}: {
  option: (color: (name: string) => string) => EChartsCoreOption; label: string; className: string;
  onIndex?: (i: number) => void; index?: number; theme: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  useEffect(() => {
    const el = host.current!;
    const instance = init(el);
    chart.current = instance;
    instance.on("updateAxisPointer", (event: unknown) => {
      const i = (event as {axesInfo?: {value?: number}[]}).axesInfo?.[0]?.value;
      if (typeof i === "number") onIndex?.(i);
    });
    const observer = new ResizeObserver(() => {
      if (instance.isDisposed()) return;
      if (el.clientWidth && (el.clientWidth !== instance.getWidth() || el.clientHeight !== instance.getHeight())) instance.resize();
    });
    observer.observe(el);
    return () => { observer.disconnect(); instance.dispose(); chart.current = null; };
  }, [onIndex]);
  useEffect(() => {
    const style = getComputedStyle(host.current!);
    chart.current?.setOption({textStyle: {fontFamily: style.getPropertyValue("--font"), color: style.getPropertyValue("--text")},
      ...option(name => style.getPropertyValue(name).trim())}, { notMerge: true });
  }, [option, theme]);
  return <div ref={host} id={className} className={className} role="img" aria-label={label} tabIndex={0} onKeyDown={e => {
    const size = (chart.current?.getOption().xAxis as {data: string[]}[] | undefined)?.[0]?.data.length ?? 0;
    if (!size || !["Home","End","ArrowLeft","ArrowRight"].includes(e.key)) return;
    e.preventDefault();
    let i = (index ?? size-1) + (e.key === "ArrowRight" ? 1 : -1);
    if (e.key === "Home") i = 0;
    if (e.key === "End") i = size-1;
    i = Math.max(0, Math.min(size-1,i)); onIndex?.(i);
    const series = chart.current?.getOption().series as {data?: unknown[]}[] | undefined;
    const available = series?.findIndex(s => s.data?.[i] != null) ?? -1;
    if (available >= 0) chart.current?.dispatchAction({type:"showTip",seriesIndex:available,dataIndex:i});
  }}/>;
}

function chartTip(text: string) {
  const el=document.createElement("div");
  el.className="sk-finance-tooltip"; el.style.whiteSpace="pre-line"; el.textContent=text;
  return el;
}
function candleText(r: Candle) {
  return r.end + "　开 " + num(r.open) + "　高 " + num(r.high) + "　低 " + num(r.low) + "　收 " + num(r.close);
}
/** 页头和估值卡共用服务端给出的倍数或缺项状态。 */
export function ValuationMultiple({item}: {item?: Research["valuation"]["items"][number]}) {
  if (item?.value != null) return <>{num(item.value)} 倍</>;
  const reason = item?.reason ?? "";
  if (reason.startsWith("不适用")) return <>不适用</>;
  if (item?.key === "pe") {
    if (reason === "归母净利润为负") return <strong className="down">亏损</strong>;
    if (reason === "归母净利润为零") return <>利润为零</>;
  } else if (reason.includes("为零") || reason.includes("为负")) {
    return <>分母非正</>;
  }
  return <>—</>;
}

export function Quote({data}: {data: Research}) {
  const r = data.prices.daily.at(-1);
  if (!r) return null;
  const val = data.valuation;
  const pe = val.items.find(item => item.key === "pe");
  const tone = Number(r.change) > 0 ? "up" : Number(r.change) < 0 ? "down" : "flat";
  return <div className="sk-quote-strip"><div><div className={"sk-quote-main "+tone}><strong>{num(r.close)}</strong><span>{signed(r.change)}<br/>{r.change_pct == null ? "—" : signed(r.change_pct) + "%"}</span></div>
    <p className="sk-quote-date">{r.end} · 收盘价变动</p></div><dl className="sk-quote-facts">
    <div><dt>总市值</dt><dd>{val.cap != null ? num(val.cap,1e8)+" 亿元" : "—"}</dd></div>
    <div><dt>成交额</dt><dd>{num(r.amount,1e8)} 亿</dd></div><div><dt>最高 / 最低</dt><dd>{num(r.high)} / {num(r.low)}</dd></div>
    <div><dt>市盈率 TTM</dt><dd><ValuationMultiple item={pe}/></dd></div>
  </dl></div>;
}

export function Segments<T extends string>({label, options, value, change}: {
  label: string; options: readonly (readonly [T,string])[]; value: T; change: (value:T) => void;
}) {
  return <div className="sk-segments" role="group" aria-label={label}>{options.map(([key,text]) =>
    <button key={key} aria-pressed={value===key} onClick={() => change(key)}>{text}</button>)}</div>;
}

export function PriceChart({prices, theme}: {prices: Research["prices"]; theme: string}) {
  const {notes} = useDisplay();
  const [period, setPeriod] = useState<"daily"|"weekly"|"monthly">("daily");
  const [range,setRange] = useState("12");
  const [ma5,set5] = useState(true), [ma20,set20] = useState(true);
  const [cursor,setCursor] = useState(-1);
  const rows = useMemo(() => {
    const bars = prices[period], last = bars.at(-1);
    return last ? bars.filter(row => row.end >= monthsBefore(last.end,Number(range))) : [];
  }, [prices,period,range]);
  const option = useMemo(() => (color: (name:string)=>string) => {
    const dates = rows.map(r => r.end);
    const axis = {axisTick:{show:false},axisLine:{show:false},axisLabel:{color:color("--muted"),fontSize:10}};
    const tickInterval = (months: number) => range === "3" ? "auto" : (i: number, day: string) =>
      i > 0 && day.slice(0,7) !== dates[i-1].slice(0,7) && (Number(day.slice(5,7))-1) % months === 0;
    const desktopTicks = tickInterval(range === "36" ? 3 : 1);
    const narrowTicks = tickInterval(range === "36" ? 6 : 3);
    return {animation:false, grid:[{left:8,right:52,top:14,height:"65%"},{left:8,right:52,top:"76%",height:"15%"}],
      tooltip:{trigger:"axis",confine:true,renderMode:"html",backgroundColor:color("--surface"),borderColor:color("--line"),textStyle:{color:color("--text"),fontSize:12},formatter:(params:{dataIndex:number}[]) => {
        const r=rows[params[0]?.dataIndex];
        if (!r) return "";
        return chartTip([candleText(r),"成交量 "+num(r.volume,1e4)+" 万股　成交额 "+num(r.amount,1e8)+" 亿元",
          ...(ma5?["MA5 "+num(r.ma5)]:[]),...(ma20?["MA20 "+num(r.ma20)]:[]),...(r.coverage?[r.coverage]:[])].join("\n"));
      }},axisPointer:{link:[{xAxisIndex:"all"}],lineStyle:{color:color("--bar"),type:"dashed"}},
      xAxis:[{...axis,type:"category",data:dates,axisLabel:{show:false}},{...axis,type:"category",gridIndex:1,data:dates,axisLabel:{...axis.axisLabel,hideOverlap:true,showMinLabel:false,
        interval:desktopTicks,
        formatter:(day:string)=>range==="3"?day.slice(5):day.slice(5,7)==="01"?day.slice(0,4):day.slice(5,7)+"月"}}],
      media:[
        {query:{maxWidth:480},option:{xAxis:[{}, {axisLabel:{interval:narrowTicks}}]}},
        {option:{xAxis:[{}, {axisLabel:{interval:desktopTicks}}]}},
      ],
      yAxis:[{...axis,type:"value",scale:true,position:"right",splitNumber:4,splitLine:{lineStyle:{type:"dashed",color:color("--line")}}},
        {...axis,type:"value",gridIndex:1,position:"right",splitNumber:2,splitLine:{show:false}}],
      series:[{name:"不复权",type:"candlestick",data:rows.map(r => [r.open,r.close,r.low,r.high].map(Number)),itemStyle:{
        color:color("--up"),color0:color("--down"),borderColor:color("--up"),borderColor0:color("--down")}},
        ...(["ma5","ma20"] as const).filter(k=>k==="ma5"?ma5:ma20).map(k=>({name:k.toUpperCase(),type:"line",showSymbol:false,
          data:rows.map(r=>seriesNumber(r[k])),connectNulls:false,lineStyle:{width:1.25,color:color("--"+k)},itemStyle:{color:color("--"+k)}})),
        {name:"成交量",type:"bar",xAxisIndex:1,yAxisIndex:1,data:rows.map(r=>({value:Number(r.volume)/1e4,
          itemStyle:{color:color(Number(r.close)>=Number(r.open)?"--up":"--down"),opacity:.48}}))}]};
  },[rows,ma5,ma20,range]);
  const r = rows[cursor] ?? rows.at(-1);
  const end = rows.at(-1);
  return <div className="sk-price-panel">
    <div className="sk-section-heading"><h2>价格走势</h2><div className="sk-chart-tools">
      <Segments label="价格周期" options={[[ "daily","日K"],["weekly","周K"],["monthly","月K"]]} value={period} change={p=>{setPeriod(p);setCursor(-1);}}/>
      <span className="sk-divider"/>
      <Segments label="价格范围" options={[["3","3个月"],["12","1年"],["36","3年"]]} value={range} change={v=>{setRange(v);setCursor(-1);}}/></div></div>
    <div className="sk-price-meta"><span id="sk-price-readout">{r ? candleText(r) : "—"}</span><div className="sk-ma-controls">
      <label><input type="checkbox" checked={ma5} onChange={e=>set5(e.target.checked)}/><i className="sk-ma5"/>MA5</label>
      <label><input type="checkbox" checked={ma20} onChange={e=>set20(e.target.checked)}/><i className="sk-ma20"/>MA20</label>
      <span>不复权 · 元</span></div></div>
    {r ? <Chart option={option} label="不复权 K 线与成交量，方向键查看相邻交易日" className="sk-price-chart"
      theme={theme} onIndex={setCursor} index={cursor < 0 ? rows.length - 1 : cursor}/> : <div className="sk-price-chart"/>}
    <div className="sk-chart-footer"><span>成交量 · 万股</span>
      <span id="sk-price-note">{end && <>{rows[0].start} — {end.end} · {({daily:"日K",weekly:"周K",monthly:"月K"})[period]}
        {end.coverage && " · " + end.coverage}</>}</span></div>
    {notes && r && <aside className="data-notes"><h3>行情来源与读数</h3>
      <p>{prices.source}{prices.version && <> · 版本 {prices.version.slice(0,12)}</>}</p>
      <p>{r.start} 至 {r.end} · 成交 {r.volume} 股，{r.amount} 元 · MA5 {r.ma5 ?? "—"} · MA20 {r.ma20 ?? "—"}</p>
    </aside>}
  </div>;
}

const metrics = [
  ["revenue","营业总收入","亿元"],["parent","归母净利润","亿元"],["adjusted","扣非归母净利润","亿元"],["roe","加权平均净资产收益率","%"],
  ["net_margin","销售净利率","%"],["gross_margin","销售毛利率","%"],["cash_ps","每股经营现金流","元/股"],["eps","基本每股收益","元/股"],
] as const;
const quarterNames=["一季度","二季度","三季度","四季度"];
const qNumber=(r:FinancialReport)=>Number(r.period.slice(5,7))/3;
const reportName=(r:FinancialReport)=>r.period.slice(0,4)+" "+["一季报","半年报","三季报","年报"][qNumber(r)-1];
const grossMarginNotice = "该行业不适用";

export function FinanceChart({reports, theme, bankIndustry}: {
  reports: FinancialReport[]; theme:string; bankIndustry:boolean;
}) {
  const [selected,setKey]=useState<string>(), [filter,setFilter]=useState("latest"), [quarters,setQuarters]=useState(false);
  const [cursor,setCursor]=useState(-1);
  const rows=useMemo(()=>{
    const group=new Map<string, FinancialReport>();
    reports.forEach(r=>{if(filter==="latest" || qNumber(r)===(filter==="annual"?4:2)) group.set(r.period.slice(0,4),r);});
    return [...group.values()];
  },[reports,filter]);
  const latest=rows.at(-1);
  const key=selected ?? latest?.metrics.find(m=>m.value!=null && metrics.some(([k]) => k === m.key))?.key ??
    metrics.find(([k])=>rows.some(r=>r.metrics.some(m=>m.key===k && m.value!=null)))?.[0] ?? "revenue";
  const [,name,unit]=metrics.find(m=>m[0]===key)!;
  const grossMetric = latest?.metrics.find(metric=>metric.key==="gross_margin");
  const grossMarginInapplicable = (metric?: FinancialReport["metrics"][number]) =>
    bankIndustry || !!metric?.reason.startsWith("不适用");
  const hideGrossTrend = key === "gross_margin" && grossMarginInapplicable(grossMetric);
  const scale=unit==="亿元"?1e8:1;
  const digits=unit==="元/股"?4:2;
  const formatted=(value:string|null|undefined) => num(value,scale,digits);
  const columns=useMemo(()=>rows.filter(r => r.metrics.some(v => v.key === key)).map(r=>{
    const v=r.metrics.find(v=>v.key===key)!;
    const qs=quarterNames.map((_,i)=>{
      if (i>=qNumber(r)) return {value:null,reason:"该报告尚未覆盖"};
      if (r.quarter_series) {
        if (i+1===qNumber(r)) return {value:v.quarter,reason:v.quarter_reason,method:v.quarter_method};
        const q=r.quarter_series.find(f=>f.quarter===i+1&&f.key===key);
        return {value:q?.value??null,reason:q?.reason??"资料待补",method:q?.method};
      }
      const fromReport=key === "cash_ps" ? undefined : r.reported_quarters.find(f=>f.quarter===i+1&&f.key===key);
      const q=reports.find(other=>other.period.slice(0,4)===r.period.slice(0,4)&&qNumber(other)===i+1 && other.published<=r.published)?.metrics.find(v=>v.key===key);
      return fromReport ? {value:fromReport.value,reason:"",method:(key==="roe" || key==="eps")?"披露":undefined}
        : {value:q?.quarter??null,reason:q?.quarter_reason??"资料待补",method:q?.quarter_method};
    });
    return {label:reportName(r),v,qs};
  }),[key,rows,reports]);
  const tooltip=(i:number) => {
    const c=columns[i]; if (!c) return "";
    const y=c.v.yoy==null?"—":signed(c.v.yoy)+(unit==="%"?" 个百分点":"%");
    return [c.label, (quarters?"年度 / 当期累计":name)+"　"+(c.v.value==null?"—":formatted(c.v.value)+" "+unit),
      ...(quarters?c.qs.map((q,i)=>quarterNames[i]+"　"+(q.value==null?"—":formatted(q.value)+" "+unit+(q.method?" · "+q.method:""))):[]),"同比　"+y].join("\n");
  };
  const option=(color:(name:string)=>string)=>{
    const axis={axisTick:{show:false},axisLine:{show:false},axisLabel:{color:color("--muted"),fontSize:10},splitLine:{lineStyle:{type:"dashed",color:color("--line")}}};
    const x={...axis,type:"category",data:columns.map(c=>c.label.replace(" ","\n")),splitLine:{show:false},axisLabel:{...axis.axisLabel,interval:0}};
    return {animation:false,grid:{left:40,right:44,top:32,bottom:40},tooltip:{trigger:"axis",renderMode:"html",confine:true,backgroundColor:color("--surface"),borderColor:color("--line"),textStyle:{color:color("--text"),fontSize:12},formatter:(p:{dataIndex:number}[])=>chartTip(tooltip(p[0]?.dataIndex))},
      xAxis:[x,{...x,show:false}],yAxis:[{...axis,type:"value",name:unit},{...axis,type:"value",name:unit==="%"?"百分点":"%",splitLine:{show:false}}],
      series:[{type:"bar",name:"年度 / 当期累计",data:columns.map(c=>seriesNumber(c.v.value,scale)),barWidth:quarters?"76%":"54%",barMaxWidth:quarters?90:54,
        itemStyle:{color:color(quarters?"--accent-soft":"--accent"),borderColor:color("--accent"),borderWidth:quarters?1:0,opacity:quarters?.9:.75}},
        ...(quarters?quarterNames.map((n,i)=>({type:"bar",name:n,xAxisIndex:1,barWidth:"13%",barMaxWidth:16,data:columns.map(c=>{
          const q=c.qs[i], value=seriesNumber(q.value,scale);
          return q.method==="估算" ? {value,itemStyle:{color:color("--surface"),borderType:"dashed",borderWidth:1.5,borderColor:color("--accent")}} : value;
        }),
          itemStyle:{color:color("--accent"),opacity:1-i*.2},z:3})):[]),
        {type:"line",name:"同比",yAxisIndex:1,data:columns.map(c=>seriesNumber(c.v.yoy)),lineStyle:{color:color("--ma5")},itemStyle:{color:color("--ma5")},symbolSize:6}]};
  };
  // 悬浮只改变游标；不重新初始化图表或丢失提示框。
  const stableOption=useMemo(()=>option,[columns,quarters,unit,name,scale]);
  const plot = !hideGrossTrend && columns.some(c => c.v.value != null || c.v.yoy != null ||
    (quarters && c.qs.some(q => q.value != null)));
  return <section className="sk-panel sk-finance" id="sk-finance" aria-label="财务趋势">
    <div className="sk-section-heading">
      <div><h2>财务趋势</h2><p className="sk-footnote">{latest && <time dateTime={latest.period}>{reportName(latest)}</time>}</p></div>
      <div className="sk-finance-controls"><label className="sk-quarter-toggle">
        <input type="checkbox" checked={quarters} onChange={e => setQuarters(e.target.checked)}/>单季度</label>
        <select aria-label="财务报告周期" value={filter} onChange={e => {setFilter(e.target.value);setCursor(-1);}}>
          <option value="latest">最新</option><option value="annual">年度</option><option value="interim">半年</option>
        </select>
      </div>
    </div>
    <div className="sk-finance-metrics">{metrics.map(([k,label,u]) => {
      const v = latest?.metrics.find(r => r.key === k);
      const na = k === "gross_margin" && grossMarginInapplicable(v);
      return <button className="sk-finance-metric" key={k} aria-pressed={key === k} onClick={() => setKey(k)}>
        <span>{label}</span>
        {na ? <strong><small>{grossMarginNotice}</small></strong> :
          <><strong>{num(v?.value, u === "亿元" ? 1e8 : 1, u === "元/股" ? 4 : 2)}{v?.value != null && <small>{u}</small>}</strong>
            <em className={Number(v?.yoy) > 0 ? "up" : Number(v?.yoy) < 0 ? "down" : "flat"}>
              {v?.yoy != null ? "同比 " + signed(v.yoy) + (u === "%" ? " 个百分点" : "%") : "—"}</em></>}
      </button>;
    })}</div>
    <div className="sk-finance-chart-heading"><h3>{name}{!hideGrossTrend && " · " + unit}</h3>
      {key === "parent" && latest?.ttm_parent != null &&
        <span className="sk-period-label">滚动归母净利润　<strong>{num(latest.ttm_parent,1e8)} 亿元</strong></span>}
      {plot && <div className="sk-finance-legend">
        <span><i className={"sk-finance-key" + (quarters ? " sk-finance-key-annual" : "")}/>年度 / 当期累计</span>
        {quarters && quarterNames.map((n,i) => <span key={n}><i className={"sk-finance-key sk-finance-key-q" + (i+1)}/>{n}</span>)}
        {quarters && columns.some(c => c.qs.some(q => q.method === "估算")) &&
          <span><i className="sk-finance-key sk-finance-key-annual" style={{borderStyle:"dashed"}}/>估算</span>}
        <span><i className="sk-finance-key sk-finance-key-yoy"/>同比</span>
      </div>}
    </div>
    {plot ? <Chart option={stableOption} label={name+"年度趋势与同比，方向键查看报告明细"} className="sk-finance-chart"
      theme={theme} onIndex={setCursor} index={cursor < 0 ? columns.length - 1 : cursor}/> : <div className="sk-finance-chart"/>}
    {latest && <details className="sk-finance-details"><summary>查看财务明细 <span>{rows[0].period} — {latest.period}</span></summary>
      <div className="sk-table-wrap"><table><thead><tr><th>指标 / 单位</th>{rows.map(r => <th key={r.period}>{reportName(r)}</th>)}</tr></thead>
        <tbody>{metrics.map(([k,label,u]) => <tr key={k}><th>{label}（{u}）</th>{rows.map(r => {
          const v = r.metrics.find(metric => metric.key === k);
          return <td key={r.period}>{k === "gross_margin" && grossMarginInapplicable(v) ? grossMarginNotice :
            num(v?.value,u === "亿元" ? 1e8 : 1,u === "元/股" ? 4 : 2)}</td>;
        })}</tr>)}
        {quarters && !hideGrossTrend && quarterNames.map((quarter,i) => <tr key={quarter}>
          <th>{name} · {quarter}（{unit}）</th>{rows.map(row => {
            const q = columns.find(col => col.label === reportName(row))?.qs[i];
            return <td key={row.period}>{formatted(q?.value)}{q?.value != null && q.method && " · " + q.method}</td>;
          })}</tr>)}
        <tr><th>披露日期</th>{rows.map(r => <td key={r.period}>{r.disclosure === "未核对" ? "—" : r.published || "—"}</td>)}</tr>
        </tbody></table></div>
    </details>}
  </section>;
}
