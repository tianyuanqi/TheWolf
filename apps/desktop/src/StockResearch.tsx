import { useEffect, useRef, useState, type ReactNode } from "react";
import { FinanceChart, num, PriceChart, Quote, Segments, ValuationMultiple } from "./StockDetailCharts";
import { type Detail, type Research, type Stock } from "./stockLookupClient";
import "./stockResearch.css";

const dimensions = [["product","产品"],["industry","行业"],["region","地区"]] as const;
type RevenueDimension = typeof dimensions[number][0] | "business_segment" | "net_income";
const businessReportNames: Record<string,string>={q1:"一季报",interim:"半年报",q3:"三季报",annual:"年报"};
const f10 = [
  ["market_value","总市值","亿元"],["operating_income_total","营业总收入","亿元"],["parent_holder_net_profit","归母净利润","亿元"],
  ["change_rate_5_days","近5日涨幅","%"],["index_weighted_avg_roe","净资产收益率","%"],["pe_ttm","市盈率 TTM","倍"],
] as const;
const sections = [["overview","走势概览"],["business","经营分析"],["peers","行业对比"],["finance","财务趋势"],["valuation","估值参考"]] as const;

function Business({data, bank}: {data:Research;bank:boolean}) {
  const [dim,setDim]=useState<RevenueDimension>();
  const reports=[...data.business].sort((a,b)=>b.period.localeCompare(a.period));
  const latest=reports[0];
  const labels: (readonly [RevenueDimension,string])[]=[...dimensions];
  if(bank || reports.some(r=>r.lines.some(row=>row.dimension==="business_segment"))) labels.push(["business_segment","业务分部"]);
  if(reports.some(r=>r.net_income_breakdown || r.lines.some(row=>row.dimension==="net_income"))) labels.push(["net_income","净收入"]);
  const rowDimension=(report: Research["business"][number], dimension: string)=>
    report.net_income_breakdown && dimension==="product" ? "net_income" : dimension;
  const newestWithRows=reports.find(report=>report.lines.length);
  const initialDim=labels.find(([key])=>newestWithRows?.lines.some(row=>rowDimension(newestWithRows,row.dimension)===key))?.[0];
  const initialTotal=labels.find(([key])=>key!=="net_income" && latest?.source_totals?.[key]!=null)?.[0];
  const preferredDim=dim??initialDim??initialTotal??"product";
  const activeDim=labels.some(([key])=>key===preferredDim)?preferredDim:"product";
  const chart=reports.map(report=>({
    report,
    rows:report.lines.filter(row=>rowDimension(report,row.dimension)===activeDim),
  })).find(({rows})=>rows.length);
  const report=chart?.report ?? latest;
  const rows=chart?.rows??[];
  const groupTotal=activeDim==="net_income" ? undefined : report?.source_totals?.[activeDim];
  const totalLabel=groupTotal == null ? "营业收入" : (labels.find(([key])=>key===activeDim)?.[1] ?? "")+"收入合计";
  const source=activeDim==="net_income" ? (chart ? "合并利润表" : undefined) :
    activeDim==="business_segment" ? report?.source :
    report?.notes[activeDim] || (report?.source==="麦蕊利润表" ? report.source : undefined);
  const profileReport=reports.find(r=>r.profile?.trim());
  const profile=profileReport?.profile.trim() || "";
  const lead=profile.match(/^[^。！？]*[。！？](?=\s*\S)/)?.[0];
  return <section className="sd-panel" id="sd-business" aria-label="经营分析"><div className="sd-heading"><h2>经营分析</h2>
    <button type="button" disabled title="详细信息暂未开放">更多</button></div>
    {(["annual","interim"] as const).map(k=>data.issues[k] &&
      !(data.issues[k]==="尚缺与本期对应的主业介绍和完整收入构成接口" && reports.some(r=>r.kind===k)) &&
      <p key={k} className="sq-warning">{businessReportNames[k]} · {data.issues[k]}</p>)}
    {profile && profileReport && <>
      {lead ? <details className="sd-profile" key={profileReport.version}><summary title="展开主业介绍">{lead}</summary>
        <p>{profile.slice(lead.length).trim()}</p></details> : <p className="sd-profile">{profile}</p>}
      <small className="sd-caption">主业资料 {profileReport.period}{profileReport.published && ` · ${profileReport.published} 披露`}</small>
    </>}
    {!!reports.length &&
      <div className="sd-heading sd-subheading"><h3>营业收入构成</h3><Segments label="收入构成维度" options={labels} value={activeDim} change={setDim}/></div>
    }
    {report && <>
      <small className="sd-report-date">{chart ? "图表使用" : "营业收入取自"} {report.period.slice(0,4)} {businessReportNames[report.kind]??"财报"} · {report.period}{report.published && ` · ${report.published} 披露`}</small>
      <div className="sd-total"><span>{totalLabel}</span><strong>{num(groupTotal ?? report.total,1e8)}</strong><small>亿元</small></div>
    </>}
    {chart ? <>
      <div className="sd-composition" aria-hidden="true">{rows.map((r,i)=>r.pct!=null && Number(r.pct)>0 &&
        <i key={r.name+i} className={"sd-swatch s"+i%6} style={{width:r.pct+"%"}}/>)}</div>
      {rows.map((r,i)=><div className="sd-revenue-row" key={r.name+i}><span><i className={"sd-swatch s"+i%6}/>{r.name}</span><span>{num(r.amount,1e8)} 亿</span><b>{r.pct!==null?num(r.pct)+"%":"—"}</b></div>)}
      </> :
      <p className="sd-caption">{report ? `本地${labels.find(([key])=>key===activeDim)?.[1]}收入分项暂无数据` : "暂无数据"}</p>}
    <footer className="sd-source">数据来源：{source || chart?.report.source || "—"}</footer>
  </section>;
}

type Peers = NonNullable<Research["peers"]>;
type PeerContext={key:string; industry:Peers|null; returning?:boolean};
export type PeerVisit={stock:Stock; context:PeerContext};

/** 按所选来源批次显示公司、名次及中值。 */
function PeerPanel({peers,issue,stock,metric:key,selectMetric,visit,action,note}: {
  peers:Peers|null; issue:string; stock:Stock; metric:string; selectMetric:(metric:string)=>void;
  visit:(stock:Stock,context:PeerContext)=>void;
  action?:ReactNode;note:string;
}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const batch=peers?.metrics.find(b=>b.key===key);
  const quoteDay=peers?.metrics.find(b=>b.key==="market_value")?.date;
  const financePeriod=peers?.metrics.find(b=>b.key==="operating_income_total")?.date;
  const [,label,unit]=f10.find(m=>m[0]===key)!;
  const source = key==="market_value" ? "同花顺 F10 来源市值" : "同花顺 F10";
  const sourceRows=new Map(batch?.rows.map(r=>[r.id,r]));
  const ranked=(peers?.members??[]).filter(({source_id})=>batch?sourceRows.has(source_id):!peers?.metrics.length)
    .map(({stock,source_id})=>({stock,source_id,row:sourceRows.get(source_id)}))
    .sort((a,b)=>(a.row?.rank??Infinity)-(b.row?.rank??Infinity));
  const top=ranked.slice(0,3), current=ranked.find(r=>r.stock.id===stock.id);
  if(current && !top.includes(current)) top.unshift(current);
  const max=Math.max(1,...ranked.map(r=>Math.abs(Number(r.row?.value??0))),Math.abs(Number(batch?.median??0)));
  function row(name:string,value:string|null|undefined,rank:number|null|undefined,member?:typeof ranked[number]) {
    const text=value==null?"—":num(value,unit==="亿元"?1e8:1)+" "+unit;
    const signed=key==="change_rate_5_days";
    const width=Math.abs(Number(value??0))/max*(signed?50:100)+"%";
    const body=<><small>{rank??"—"}</small><span>{name}</span><span className="sd-peer-track" data-signed={signed} aria-hidden="true">
      {value!=null && <i data-negative={Number(value)<0} style={{width}}/>}</span><b>{text}</b></>;
    if(!member) return <div className="sd-peer-row sd-median">{body}</div>;
    if(!member.stock.name) return <div className="sd-peer-row" key={member.source_id}>{body}</div>;
    return <button className="sd-peer-row" data-current={member.stock.id===stock.id} key={member.source_id} disabled={member.stock.id===stock.id} onClick={()=>{
      dialog.current?.close();visit(member.stock,{key,industry:peers});}}>{body}</button>;
  }
  return <section className="sd-panel" id="sd-peers" aria-label="行业对比"><div className="sd-heading"><h2>行业对比</h2>
    <div className="sd-tools">{action}{ranked.length>0 && <button className="sd-link" onClick={()=>dialog.current?.showModal()}>全部同行 ↗</button>}</div></div>
    <p className="sd-caption">{peers ? <>{peers.path}{ranked.length>0 && <> · {ranked.length} 家</>}</> : issue || "本地暂无同花顺 F10 三级行业名单"}</p>
    {peers && <p className="sd-caption">同行行情 {quoteDay??"待补"} · 同行财务报告期 {financePeriod??"待补"}{issue && " · "+issue}</p>}
    {note && (batch && note.startsWith("行情 · ") ? <details className="sd-caption"><summary>{quoteDay?"同行行情更新未完成":"同行行情待补"}</summary>{note}</details> :
      <p className="sd-caption" role="status">{note}</p>)}
    {peers && <div className="sd-peer-tabs" role="group" aria-label="行业比较指标">{f10.map(([k,n])=><button key={k} aria-pressed={key===k} onClick={()=>selectMetric(k)}>{n}</button>)}</div>}
    {batch ? <>{row("行业中位值",batch.median,null)}{top.map(member=>row(member.stock.name??member.stock.id,member.row?.value,member.row?.rank,member))}</> :
      peers && !note && <p className="sd-empty">{label}尚缺可核对的来源批次</p>}
    <dialog ref={dialog} className="sd-dialog" aria-label="全部同行"><div className="sd-heading"><h2>全部同行</h2><button onClick={()=>dialog.current?.close()}>关闭 ×</button></div>
      <p>{peers?.path} · {source} · {label} · {batch?.date??"指标日期待补"} · {ranked.length} 家
        {!batch && peers && <> · 名单观察日 {peers.observed}</>}
        {batch && <> · 版本 {batch.version.slice(0,12)}</>}</p>
      {ranked.map(member=>row(member.stock.name??member.stock.id,member.row?.value,member.row?.rank,member))}</dialog>
    <footer className="sd-source">数据来源：{peers ? "同花顺F10" : "—"}</footer>
  </section>;
}

function Valuation({value}: {value:Research["valuation"]}) {
  const labels: Record<string,string>={pe:"市盈率 PE-TTM（归母净利润）",pb:"市净率 PB",ps:"市销率 PS-TTM（营业收入）"};
  if(!value.date) return <section className="sd-panel" id="sd-valuation" aria-label="估值参考"><h2>估值参考</h2>
    <p className="sd-empty">缺少估值日的 A 股收盘价，暂无法计算总市值、PE、PB 和 PS。</p></section>;
  return <section className="sd-panel" id="sd-valuation" aria-label="估值参考"><div className="sd-heading"><h2>估值参考</h2><small>估值日 {value.date}</small></div>
    <div className="sd-values">{value.items.map(item=><article key={item.key}>
      <h3 title={item.period}>{labels[item.key]}</h3>
      <div><ValuationMultiple item={item}/></div>
      {item.key !== "pe" && item.base != null &&
        <p>{item.key === "pb" ? "普通股净资产" : "滚动营业收入"}　{num(item.base,1e8)} 亿元</p>}
    </article>)}</div></section>;
}

/** 搜索、本地缓存及下载完成共用相同的五个栏目。 */
export function StockResearch({detail,data,theme,restored,visit,peerAction,peerNote=""}: {
  detail:Detail;data:Research;theme:string;restored?:PeerContext;
  visit:(stock:Stock,context:PeerContext)=>void;
  peerAction?:ReactNode;peerNote?:string;
}) {
  const [section,setSection]=useState("overview");
  const [selectedPeerMetric,setPeerMetric]=useState<string | undefined>(restored?.key);
  useEffect(()=>{
    if(!data)return;
    const observer=new IntersectionObserver(entries=>{const visible=entries.find(e=>e.isIntersecting);if(visible)setSection(visible.target.id.slice(3));},
      {rootMargin:"-3% 0px -70% 0px"});
    for(const [id] of sections){const el=document.getElementById("sd-"+id);if(el)observer.observe(el);}
    return ()=>observer.disconnect();
  },[data]);
  const returnTo=useRef(!!restored?.returning);
  useEffect(()=>{
    if(data && returnTo.current){returnTo.current=false;document.getElementById("sd-peers")?.scrollIntoView({block:"start"});}
  },[data]);
  const priorIndustry = restored?.returning ? restored.industry : null;
  const peers = data.peers ?? (priorIndustry?.members.some(member=>member.stock.id===detail.stock.id) ? priorIndustry : null);
  const firstPeerMetric = f10.find(([key]) => peers?.metrics.some(
    metric => metric.key === key && (metric.valid > 0 || metric.median != null)
  ));
  const peerMetric = selectedPeerMetric ?? firstPeerMetric?.[0] ?? peers?.metrics[0]?.key ?? f10[0][0];
  const bank = !!detail.stock.name?.endsWith("银行") || !!peers?.path.split("/").some(level=>level.trim()==="银行");
  function goToSection(id:string) {
    setSection(id);
    document.getElementById("sd-"+id)?.scrollIntoView({block:"start"});
  }
  return <div className="sd-research"><Quote data={data}/><nav className="sd-nav" aria-label="股票详情栏目">{sections.map(([id,name])=><button key={id} aria-current={id===section?"location":undefined}
    onClick={()=>goToSection(id)}>{name}</button>)}</nav>
    <PriceChart prices={data.prices} theme={theme}/><div className="sd-grid"><Business data={data} bank={bank}/>
      <PeerPanel peers={peers} issue={data.issues.peers} stock={detail.stock} metric={peerMetric} selectMetric={setPeerMetric} visit={visit} action={peerAction} note={peerNote}/></div>
    <FinanceChart bankIndustry={bank} reports={data.finance} theme={theme} issue={data.issues.finance} gaps={data.finance_gaps}/>
    <Valuation value={data.valuation}/></div>;
}
