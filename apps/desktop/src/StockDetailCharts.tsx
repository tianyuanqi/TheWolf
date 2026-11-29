import { useEffect, useMemo, useRef, useState } from "react";
import { init, use, type EChartsCoreOption, type EChartsType } from "echarts/core";
import { CandlestickChart, LineChart, BarChart } from "echarts/charts";
import { GridComponent, AxisPointerComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { monthsBefore } from "./indexSeriesTypes";
import type { Candle, FinancialReport, Research } from "./stockLookupClient";

use([CandlestickChart, LineChart, BarChart, GridComponent, AxisPointerComponent, TooltipComponent, CanvasRenderer]);

export function num(value: string | null | undefined, scale = 1, digits = 2) {
  return value == null ? "—" : (Number(value) / scale).toLocaleString("zh-CN", {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
const signed = (v: string | null) => v == null ? "—" : (Number(v) > 0 ? "+" : "") + num(v);
const seriesNumber = (value: string | null | undefined, scale = 1) => value == null ? null : Number(value) / scale;

/** 使用纯文本提示框，并随图容器及主题重新测量。保留键盘读数。 */
function Chart({option, label, height, onIndex, index, theme}: {
  option: (color: (name: string) => string) => EChartsCoreOption; label: string; height: number;
  onIndex?: (i: number) => void; index?: number; theme: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  useEffect(() => {
    const el = host.current!;
    const instance = init(el);
    chart.current = instance;
    const style = getComputedStyle(el);
    instance.setOption(option(name => style.getPropertyValue(name).trim()));
    instance.on("updateAxisPointer", (event: unknown) => {
      const i = (event as {axesInfo?: {value?: number}[]}).axesInfo?.[0]?.value;
      if (typeof i === "number") onIndex?.(i);
    });
    const observer = new ResizeObserver(() => instance.resize()); observer.observe(el);
    return () => { observer.disconnect(); instance.dispose(); chart.current = null; };
  }, [option, theme, onIndex]);
  return <div ref={host} role="img" aria-label={label} tabIndex={0} style={{height}} onKeyDown={e => {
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
  el.className="sd-chart-tooltip"; el.style.whiteSpace="pre-line"; el.textContent=text;
  return el;
}
function candleText(r: Candle) {
  return r.end + "　开 " + num(r.open) + "　高 " + num(r.high) + "　低 " + num(r.low) + "　收 " + num(r.close);
}
export function Quote({data}: {data: Research}) {
  const r = data.prices.daily.at(-1);
  if (!r) return null;
  const val = data.valuation;
  const tone = Number(r.change) > 0 ? "m-up" : Number(r.change) < 0 ? "m-down" : "";
  return <div className="sd-quote"><div><div className={"sd-last "+tone}><strong>{num(r.close)}</strong><span>{signed(r.change)}<br/>{signed(r.change_pct)}%</span></div>
    <p className="sd-quote-date">{r.end} · 收盘价变动</p></div><dl>
    <div><dt>A 股总市值</dt><dd title={val.a_share_note}>{val.a_share_cap != null ? num(val.a_share_cap,1e8)+" 亿元" : "资料待补"}</dd><small>{val.a_share_note}</small></div>
    <div><dt>成交额</dt><dd>{num(r.amount,1e8)} 亿</dd>{data.prices.note && <small>{data.prices.note}</small>}</div><div><dt>最高 / 最低</dt><dd>{num(r.high)} / {num(r.low)}</dd></div>
    <div><dt>市盈率 TTM</dt><dd>{val.items[0]?.value != null ? num(val.items[0].value)+" 倍" : "资料待补"}</dd>{val.items[0]?.reason && <small>{val.items[0].reason}</small>}</div>
  </dl></div>;
}

export function Segments<T extends string>({label, options, value, change}: {
  label: string; options: readonly (readonly [T,string])[]; value: T; change: (value:T) => void;
}) {
  return <div className="sd-segments" role="group" aria-label={label}>{options.map(([key,text]) =>
    <button key={key} aria-pressed={value===key} onClick={() => change(key)}>{text}</button>)}</div>;
}

export function PriceChart({prices, theme}: {prices: Research["prices"]; theme: string}) {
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
    const axis = {axisTick:{show:false},axisLine:{show:false},axisLabel:{color:color("--m-muted"),fontSize:10}};
    const tickInterval = (months: number) => range === "3" ? "auto" : (i: number, day: string) =>
      i > 0 && day.slice(0,7) !== dates[i-1].slice(0,7) && (Number(day.slice(5,7))-1) % months === 0;
    const desktopTicks = tickInterval(range === "36" ? 3 : 1);
    const narrowTicks = tickInterval(range === "36" ? 6 : 3);
    return {animation:false, grid:[{left:8,right:52,top:14,height:"65%"},{left:8,right:52,top:"76%",height:"15%"}],
      tooltip:{trigger:"axis",confine:true,renderMode:"html",backgroundColor:color("--m-surface"),borderColor:color("--m-line"),textStyle:{color:color("--m-text"),fontSize:12},formatter:(params:{dataIndex:number}[]) => {
        const r=rows[params[0].dataIndex];
        return chartTip([candleText(r),"成交量 "+num(r.volume,1e4)+" 万股　成交额 "+num(r.amount,1e8)+" 亿元",
          ...(ma5?["MA5 "+num(r.ma5)]:[]),...(ma20?["MA20 "+num(r.ma20)]:[]),...(r.coverage?[r.coverage]:[])].join("\n"));
      }},axisPointer:{link:[{xAxisIndex:"all"}]},
      xAxis:[{...axis,type:"category",data:dates,axisLabel:{show:false}},{...axis,type:"category",gridIndex:1,data:dates,axisLabel:{...axis.axisLabel,hideOverlap:true,showMinLabel:false,
        interval:desktopTicks,
        formatter:(day:string)=>range==="3"?day.slice(5):day.slice(5,7)==="01"?day.slice(0,4):day.slice(5,7)+"月"}}],
      media:[
        {query:{maxWidth:480},option:{xAxis:[{}, {axisLabel:{interval:narrowTicks}}]}},
        {option:{xAxis:[{}, {axisLabel:{interval:desktopTicks}}]}},
      ],
      yAxis:[{...axis,type:"value",scale:true,position:"right",splitNumber:4,splitLine:{lineStyle:{type:"dashed",color:color("--m-line")}}},
        {...axis,type:"value",gridIndex:1,position:"right",splitNumber:2,splitLine:{show:false}}],
      series:[{name:"不复权",type:"candlestick",data:rows.map(r => [r.open,r.close,r.low,r.high].map(Number)),itemStyle:{
        color:color("--m-up"),color0:color("--m-down"),borderColor:color("--m-up"),borderColor0:color("--m-down")}},
        ...(["ma5","ma20"] as const).filter(k=>k==="ma5"?ma5:ma20).map(k=>({name:k.toUpperCase(),type:"line",showSymbol:false,
          data:rows.map(r=>seriesNumber(r[k])),lineStyle:{width:1.3,color:color("--"+k)}})),
        {name:"成交量",type:"bar",xAxisIndex:1,yAxisIndex:1,data:rows.map(r=>({value:Number(r.volume)/1e4,
          itemStyle:{color:color(Number(r.close)>=Number(r.open)?"--m-up":"--m-down"),opacity:.55}}))}]};
  },[rows,ma5,ma20,range]);
  const r = rows[cursor] ?? rows.at(-1);
  return <section className="sd-panel sd-price" id="sd-overview" aria-label="走势概览">
    <div className="sd-heading"><h2>价格走势</h2>{prices.daily.length > 0 && <div className="sd-tools">
      <Segments label="价格周期" options={[[ "daily","日K"],["weekly","周K"],["monthly","月K"]]} value={period} change={p=>{setPeriod(p);setCursor(-1);}}/>
      <Segments label="价格范围" options={[["3","3个月"],["12","1年"],["36","3年"]]} value={range} change={v=>{setRange(v);setCursor(-1);}}/></div>}</div>
    {r ? <><div className="sd-heading sd-meta"><span>{candleText(r)}</span><div className="sd-tools">
      <label><input type="checkbox" checked={ma5} onChange={e=>set5(e.target.checked)}/> <i className="sd-ma5"/>MA5</label>
      <label><input type="checkbox" checked={ma20} onChange={e=>set20(e.target.checked)}/> <i className="sd-ma20"/>MA20</label><small>不复权 · 元</small></div></div>
      <Chart option={option} label="不复权 K 线与成交量，方向键查看相邻交易日" height={208} theme={theme} onIndex={setCursor} index={cursor<0?rows.length-1:cursor}/>
      <details className="sd-price-source"><summary aria-label="行情来源与读数" title="行情来源与读数"><span>成交量 · 万股</span><span>{rows[0].start} — {rows.at(-1)!.end} · {rows.length} 根{rows.at(-1)!.coverage&&" · "+rows.at(-1)!.coverage}</span></summary>
        <p>{prices.source} · 版本 {prices.version?.slice(0,12)}{prices.note && <> · {prices.note}</>}<br/>{r.start} 至 {r.end} · 成交 {r.volume} 股，{r.amount} 元 · MA5 {r.ma5??"样本不足"} · MA20 {r.ma20??"样本不足"}</p></details>
    </> : <p className="sd-empty">{prices.note || "暂缺有成交的不复权行情"}</p>}</section>;
}

const metrics = [
  ["revenue","营业总收入","亿元"],["parent","归母净利润","亿元"],["adjusted","扣非归母净利润","亿元"],["roe","加权平均净资产收益率","%"],
  ["net_margin","销售净利率","%"],["gross_margin","销售毛利率","%"],["cash_ps","每股经营现金流","元/股"],["eps","基本每股收益","元/股"],
] as const;
const quarterNames=["一季度","二季度","三季度","四季度"];
const qNumber=(r:FinancialReport)=>Number(r.period.slice(5,7))/3;
const reportName=(r:FinancialReport)=>r.period.slice(0,4)+" "+["一季报","半年报","三季报","年报"][qNumber(r)-1];

export function FinanceChart({reports, theme, issue, gaps=[], bankIndustry}: {
  reports: FinancialReport[]; theme:string; issue:string; bankIndustry:boolean; gaps?: {period:string;reason:string}[];
}) {
  const [selected,setKey]=useState<string>(), [filter,setFilter]=useState("latest"), [quarters,setQuarters]=useState(false);
  const [cursor,setCursor]=useState(-1);
  const rows=useMemo(()=>{
    const group=new Map<string, FinancialReport>();
    reports.forEach(r=>{if(filter==="latest" || qNumber(r)===(filter==="annual"?4:2)) group.set(r.period.slice(0,4),r);});
    return [...group.values()];
  },[reports,filter]);
  const latest=rows.at(-1);
  const grouped=new Map<string,string[]>();
  for(const gap of gaps) grouped.set(gap.reason,[...(grouped.get(gap.reason)??[]),gap.period]);
  const covered=new Set([...reports.map(r=>r.period),...gaps.map(g=>g.period)]).size;
  const key=selected ?? latest?.metrics.find(m=>m.value!=null)?.key ??
    metrics.find(([k])=>rows.some(r=>r.metrics.some(m=>m.key===k && m.value!=null)))?.[0] ?? "revenue";
  const [,name,unit]=metrics.find(m=>m[0]===key)!;
  const bankGrossMargin = bankIndustry || reports.some(report => report.metrics.some(metric =>
    metric.key === "gross_margin" && metric.reason.startsWith("不适用") && metric.reason.includes("银行")
  ));
  const grossMarginNotice = "该指标暂无数据";
  const hideGrossTrend = bankGrossMargin && key === "gross_margin";
  const scale=unit==="亿元"?1e8:1;
  const digits=unit==="元/股"?4:2;
  const formatted=(value:string|null|undefined) => num(value,scale,digits);
  const columns=useMemo(()=>rows.map(r=>{
    const v=r.metrics.find(v=>v.key===key)!;
    const qs=quarterNames.map((_,i)=>{
      if (i>=qNumber(r)) return {value:null,reason:"该报告尚未覆盖",proof:""};
      if (r.quarter_series) {
        if (i+1===qNumber(r)) return {value:v.quarter,reason:v.quarter_reason,proof:v.quarter_proof};
        const q=r.quarter_series.find(f=>f.quarter===i+1&&f.key===key);
        return {value:q?.value??null,reason:q?.reason??"资料待补",proof:q?.proof??""};
      }
      const fromReport=key === "cash_ps" ? undefined : r.reported_quarters.find(f=>f.quarter===i+1&&f.key===key);
      const q=reports.find(other=>other.period.slice(0,4)===r.period.slice(0,4)&&qNumber(other)===i+1 && other.published<=r.published)?.metrics.find(v=>v.key===key);
      return fromReport ? {value:fromReport.value,reason:"",proof:fromReport.proof} : {value:q?.quarter??null,reason:q?.quarter_reason??"资料待补",proof:q?.quarter_proof??""};
    });
    return {label:reportName(r),v,qs};
  }),[key,rows,reports]);
  const tooltip=(i:number) => {
    const c=columns[i]; if (!c) return "";
    const y=c.v.yoy==null?"— · "+c.v.yoy_reason:signed(c.v.yoy)+(unit==="%"?" 个百分点":"%");
    return [c.label, (quarters?"年度 / 当期累计":name)+"　"+(c.v.value==null?c.v.reason:formatted(c.v.value)+" "+unit),
      ...(quarters?c.qs.map((q,i)=>quarterNames[i]+"　"+(q.value==null?"— · "+q.reason:formatted(q.value)+" "+unit)):[]),"同比　"+y].join("\n");
  };
  const option=(color:(name:string)=>string)=>{
    const axis={axisTick:{show:false},axisLine:{show:false},axisLabel:{color:color("--m-muted"),fontSize:10},splitLine:{lineStyle:{type:"dashed",color:color("--m-line")}}};
    const x={...axis,type:"category",data:columns.map(c=>c.label.replace(" ","\n")),splitLine:{show:false},axisLabel:{...axis.axisLabel,interval:0}};
    return {animation:false,grid:{left:40,right:44,top:32,bottom:40},tooltip:{trigger:"axis",renderMode:"html",confine:true,backgroundColor:color("--m-surface"),borderColor:color("--m-line"),textStyle:{color:color("--m-text"),fontSize:12},formatter:(p:{dataIndex:number}[])=>chartTip(tooltip(p[0]?.dataIndex))},
      xAxis:[x,{...x,show:false}],yAxis:[{...axis,type:"value",name:unit},{...axis,type:"value",name:unit==="%"?"百分点":"%",splitLine:{show:false}}],
      series:[{type:"bar",name:"年度 / 当期累计",data:columns.map(c=>seriesNumber(c.v.value,scale)),barWidth:quarters?"76%":"54%",barMaxWidth:quarters?90:54,
        itemStyle:{color:color(quarters?"--m-soft":"--m-accent"),borderColor:color("--m-accent"),borderWidth:quarters?1:0,opacity:quarters?.9:.75}},
        ...(quarters?quarterNames.map((n,i)=>({type:"bar",name:n,xAxisIndex:1,barWidth:"13%",barMaxWidth:16,data:columns.map(c=>seriesNumber(c.qs[i].value,scale)),
          itemStyle:{color:color("--m-accent"),opacity:1-i*.2},z:3})):[]),
        {type:"line",name:"同比",yAxisIndex:1,data:columns.map(c=>seriesNumber(c.v.yoy)),lineStyle:{color:color("--ma5")},itemStyle:{color:color("--ma5")},symbolSize:6}]};
  };
  // 悬浮只改变游标；不重新初始化图表或丢失提示框。
  const stableOption=useMemo(()=>option,[columns,quarters,unit,name,scale]);
  return <section className="sd-panel" id="sd-finance" aria-label="财务趋势"><div className="sd-heading"><div><h2>财务趋势</h2>
    <small>{latest && reportName(latest)+" · 按年度排列"}</small></div><div className="sd-tools"><label><input type="checkbox" checked={quarters} onChange={e=>setQuarters(e.target.checked)}/> 单季度</label>
      <select aria-label="财务报告周期" value={filter} onChange={e=>{setFilter(e.target.value);setCursor(-1);}}><option value="latest">最新</option><option value="annual">年度</option><option value="interim">半年</option></select></div></div>
    {(issue || gaps.length > 0) && <details className="sd-evidence"><summary>{gaps.length
      ? `已读取 ${reports.length}/${covered} 期财报，${gaps.length} 期待核` : "财务资料核对说明"}</summary>
      {Array.from(grouped,([reason,periods])=><p key={reason}>{reason}（{periods.join("、")}）</p>)}
      {issue && !gaps.length && <p>{issue}</p>}</details>}
    {latest ? <><div className="sd-finance-body"><div className="sd-metrics">{metrics.map(([k,label,u])=>{
      const v=latest.metrics.find(r=>r.key===k)!;
      if (bankGrossMargin && k === "gross_margin") return <button key={k} aria-pressed={key===k} onClick={()=>setKey(k)}>
        <span>{label}</span><small>{grossMarginNotice}</small></button>;
      return <button key={k} aria-pressed={key===k} onClick={()=>setKey(k)}><span>{label}</span><strong>{num(v.value,u==="亿元"?1e8:1,u==="元/股"?4:2)}<small> {u}</small></strong>
        <small title={v.value==null?v.reason:v.yoy_reason}>{v.value==null?"待核，见财务明细":v.yoy==null?"同比待核":"同比 "+signed(v.yoy)+(u==="%"?" 个百分点":"%")}</small></button>;
    })}</div><div className="sd-fin-chart"><div className="sd-heading"><h3>{name}{!hideGrossTrend && " · "+unit}</h3>
      {!hideGrossTrend && <div className="sd-fin-legend"><span><i className={quarters?"sd-cumulative":""}/>年度 / 当期累计</span>
        {quarters && quarterNames.map((n,i)=><span key={n}><i style={{opacity:1-i*.2}}/>{n}</span>)}
        <span><i className="sd-yoy"/>同比</span></div>}</div>
      {hideGrossTrend ? <p className="sd-empty">{grossMarginNotice}</p> : columns.some(c=>c.v.value!=null || c.v.yoy!=null || (quarters && c.qs.some(q=>q.value!=null)))
        ? <Chart option={stableOption} label={name+"年度趋势与同比，方向键查看报告明细"} height={270} theme={theme} onIndex={setCursor} index={cursor<0?columns.length-1:cursor}/>
        : <p className="sd-empty">{name}在所选报告期内暂无可绘制的数值。{columns.at(-1)?.v.reason}</p>}
      </div></div>
      <details className="sd-evidence"><summary>查看财务明细 <small>{rows[0].period} — {latest.period}</small></summary><div className="sd-table-wrap"><table><thead><tr><th>报告期</th>{rows.map(r=><th key={r.period}>{reportName(r)}</th>)}</tr></thead>
        <tbody>{metrics.map(([k,label,u])=><tr key={k}><th>{label}（{u}）</th>{rows.map(r=>{const v=r.metrics.find(v=>v.key===k)!;return <td key={r.period} title={v.proof}>{bankGrossMargin && k==="gross_margin" ? grossMarginNotice : v.value==null?v.reason:num(v.value,u==="亿元"?1e8:1,u==="元/股"?4:2)}</td>;})}</tr>)}
        <tr><th>披露日期</th>{rows.map(r=><td key={r.period}>{r.published}</td>)}</tr></tbody></table></div>
        {!hideGrossTrend && <div className="sd-proofs">{columns.map((c,i)=><details key={c.label}><summary>{c.label} · {name}来源</summary><p>{c.v.value??"—"} {unit==="亿元"?"元":unit} · {c.v.proof||c.v.reason}</p>
          <p>数据版本 {rows[i].version?.slice(0,16)??"见已存财务资料"}</p>{quarters && c.qs.map((q,i)=><p key={i}>{quarterNames[i]} · {q.value==null?"—":formatted(q.value)+" "+unit} · {q.proof||q.reason}</p>)}</details>)}</div>}</details></> : <p className="sd-empty">此筛选尚无已核验的报告期</p>}
  </section>;
}
