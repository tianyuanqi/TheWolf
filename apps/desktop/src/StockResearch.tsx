import { useEffect, useRef, useState, type ReactNode } from "react";
import { FinanceChart, num, PriceChart, Segments, ValuationMultiple } from "./StockDetailCharts";
import { useDisplay } from "./Workspace";
import { type Detail, type Research, type Stock } from "./stockLookupClient";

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
  const {notes}=useDisplay();
  return <section className="sk-panel" id="sk-business" aria-label="经营分析">
    <div className="sk-section-heading"><h2>经营分析</h2>
      <span className="sk-period-label">{report && report.period.slice(0,4)+(businessReportNames[report.kind]??"财报")}</span></div>
    {profile && profileReport && <div id="sk-company-profile">
      {lead ? <details className="sk-company-description" key={profileReport.version}><summary>{lead}</summary>
        <p>{profile.slice(lead.length).trim()}</p></details> : <p className="sk-company-description">{profile}</p>}
      <div className="sk-company-facts"><span>{profileReport.period}</span>
        {profileReport.published && <span>{profileReport.published} 披露</span>}</div>
    </div>}
    <div className="sk-subheading"><h3>营业收入构成</h3>
      <Segments label="收入构成维度" options={labels} value={activeDim} change={setDim}/></div>
    <div id="sk-business-content">
      <div className="sk-revenue-total"><span>{totalLabel}</span><strong>{num(groupTotal ?? report?.total,1e8)}</strong><span>亿元</span></div>
      {rows.length > 0 && <div className="sk-composition-bar" aria-hidden="true">
        {rows.map((r,i)=>r.pct!=null && Number(r.pct)>0 &&
          <span key={r.name+i} className={"sk-business-dot-"+i%3} style={{width:r.pct+"%"}}/>)}</div>}
      {rows.map((r,i)=><div className="sk-business-row" key={r.name+i}>
        <span><i className={"sk-business-dot-"+i%3}/>{r.name}</span>
        <span>{r.amount == null ? "—" : num(r.amount,1e8)+" 亿"}</span><b>{r.pct!=null?num(r.pct)+"%":"—"}</b></div>)}
      {report && <p className="sk-business-source">{[report.period,report.published && "披露于 "+report.published,
        source || chart?.report.source].filter(Boolean).join(" · ")}</p>}
    </div>
    {notes && <aside className="data-notes"><h3>经营分析</h3>
      <p>每个维度读取最近一期有分项数据的报告。日期、收入合计与分项随维度一起切换。</p></aside>}
  </section>;
}

type Peers = NonNullable<Research["peers"]>;
type PeerContext={key:string; industry:Peers|null; returning?:boolean};
export type PeerVisit={stock:Stock; context:PeerContext};

/** 按所选来源批次显示公司、名次及中值。 */
function PeerPanel({peers,stock,metric:key,selectMetric,visit,action}: {
  peers:Peers|null; stock:Stock; metric:string; selectMetric:(metric:string)=>void;
  visit:(stock:Stock,context:PeerContext)=>void;
  action?:ReactNode;
}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const batch=peers?.metrics.find(b=>b.key===key);
  const {notes}=useDisplay();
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
    const current = member?.stock.id === stock.id;
    const body = <><span>{rank ?? "—"}</span><span>{name}</span>
      <span className={"sk-peer-track" + (signed ? " sk-peer-signed" : "")} aria-hidden="true">
        {value != null && <i className={"sk-peer-bar" + (signed ? Number(value) < 0 ? " sk-peer-down" : " sk-peer-up" : "")}
          style={{width, ...(signed ? Number(value) < 0 ? {right:"50%"} : {left:"50%"} : {})}}/>}
      </span><strong>{text}</strong></>;
    if (!member) return <div className="sk-peer-row sk-peer-median">{body}</div>;
    if (!member.stock.name || current) return <div className={"sk-peer-row" + (current ? " sk-peer-current" : "")}
      key={member.source_id} aria-current={current || undefined}>{body}</div>;
    return <button className="sk-peer-row" key={member.source_id} onClick={() => {
      dialog.current?.close();
      visit(member.stock, {key, industry: peers});
    }}>{body}</button>;
  }
  const caption = [peers?.path, ranked.length ? ranked.length + " 家" : null, batch?.date].filter(Boolean).join(" · ");
  return <section className="sk-panel" id="sk-peers" aria-label="行业对比">
    <div className="sk-section-heading"><h2>行业对比</h2>
      <button className="sk-text-button" disabled={!ranked.length} onClick={() => dialog.current?.showModal()}>全部同行 ↗</button></div>
    <p className="sk-peers-caption">{caption}</p>
    <div className="sk-peer-tabs" role="group" aria-label="行业比较指标">
      {f10.map(([k,n]) => <button key={k} aria-pressed={key === k} onClick={() => selectMetric(k)}>{n}</button>)}
    </div>
    {batch && <div className="sk-peer-table">{row("行业中位值",batch.median,null)}
      {top.map(member => row(member.stock.name??member.stock.id,member.row?.value,member.row?.rank,member))}</div>}
    {batch && <p id="sk-peer-note" className="sk-footnote">{source} · {key === "pe_ttm" ? "按数值降序" : "当前公司与行业前三名"}</p>}
    <dialog ref={dialog} className="sk-dialog" aria-label="全部同行">
      <header><div><h2>全部同行</h2><p>{caption} · {source} · {label}</p></div>
        <button className="outline-button" onClick={()=>dialog.current?.close()}>关闭 ×</button></header>
      {ranked.map(member => row(member.stock.name??member.stock.id,member.row?.value,member.row?.rank,member))}
    </dialog>
    {notes && <aside className="data-notes"><h3>行业对比</h3>
      <p>{source}{batch && " · 版本 "+batch.version.slice(0,12)}{peers?.observed && " · 名单观察日 "+peers.observed}</p>
      {action}</aside>}
  </section>;
}

function Valuation({value}: {value:Research["valuation"]}) {
  const {notes} = useDisplay();
  const labels: Record<string,string>={pe:"市盈率 PE-TTM（归母净利润）",pb:"市净率 PB",ps:"市销率 PS-TTM（营业收入）"};
  return <section className="sk-panel" id="sk-valuation" aria-label="估值参考">
    <div className="sk-section-heading"><h2>估值参考</h2>
      <span className="sk-period-label">{value.date && "按 A 股价格估值 · "+value.date}</span>
    </div>
    <div className="sk-valuation-grid">{Object.entries(labels).map(([key, label]) => {
      const item = value.items.find(item => item.key === key);
      return <div className="sk-valuation-item" key={key}>
        <p>{label}</p>
        <div>{item?.value != null ? <><strong>{num(item.value)}</strong><small>倍</small></>
          : <strong><ValuationMultiple item={item}/></strong>}</div>
        <p>{item?.base != null && <>{key === "pe" ? "滚动归母净利润" : key === "ps" ? "滚动营业收入" :
          item.proof?.includes("以同期合并归母净资产近似") ? "归母净资产（估算分母）" : "普通股净资产"}　{num(item.base,1e8)} 亿元</>}</p>
      </div>;
    })}</div>
    {notes && <aside className="data-notes"><h3>估值参考</h3>
      <p>按同日交易所总股数与不复权 A 股收盘价计算总市值。PE、PB、PS 分别核对各自的分母。</p>
      {value.items.map(item => item.published && <p key={item.key}>{labels[item.key]} · {item.period} · {item.published} 披露</p>)}
    </aside>}
  </section>;
}

/** 搜索、本地缓存及下载完成共用相同的五个栏目。 */
export function StockResearch({detail,data,theme,restored,visit,peerAction}: {
  detail:Detail;data:Research;theme:string;restored?:PeerContext;
  visit:(stock:Stock,context:PeerContext)=>void;
  peerAction?:ReactNode;
}) {
  const [section,setSection]=useState("overview");
  const [selectedPeerMetric,setPeerMetric]=useState<string | undefined>(restored?.key);
  useEffect(()=>{
    if(!data)return;
    const observer=new IntersectionObserver(entries=>{const visible=entries.find(e=>e.isIntersecting);if(visible)setSection(visible.target.id.slice(3));},
      {rootMargin:"-3% 0px -70% 0px"});
    for(const [id] of sections){const el=document.getElementById("sk-"+id);if(el)observer.observe(el);}
    return ()=>observer.disconnect();
  },[data]);
  const returnTo=useRef(!!restored?.returning);
  useEffect(()=>{
    if(data && returnTo.current){returnTo.current=false;document.getElementById("sk-peers")?.scrollIntoView({block:"start"});}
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
    document.getElementById("sk-"+id)?.scrollIntoView({block:"start"});
  }
  return <>
    <section id="sk-overview" className="sk-overview" aria-label="走势概览">
      <nav className="sk-section-nav" aria-label="股票详情栏目">
        {sections.map(([id,name]) => <a key={id} href={"#sk-"+id} aria-current={id === section ? "location" : undefined}
          onClick={event => {event.preventDefault();goToSection(id);}}>{name}</a>)}
      </nav>
      <PriceChart prices={data.prices} theme={theme}/>
    </section>
    <div className="sk-research-grid">
      <Business data={data} bank={bank}/>
      <PeerPanel peers={peers} stock={detail.stock} metric={peerMetric} selectMetric={setPeerMetric} visit={visit} action={peerAction}/>
    </div>
    <FinanceChart bankIndustry={bank} reports={data.finance} theme={theme}/>
    <Valuation value={data.valuation}/>
    <footer className="sk-footer"><span>THE WOLF / 股票研究</span></footer>
  </>;
}
