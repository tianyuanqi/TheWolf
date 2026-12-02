import { useEffect, useRef, useState, type ReactNode } from "react";
import { FinanceChart, num, PriceChart, Quote, Segments } from "./StockDetailCharts";
import { type Detail, type Research, type Stock } from "./stockLookupClient";
import "./stockResearch.css";

const dimensions = [["product","产品"],["industry","行业"],["region","地区"]] as const;
const f10 = [
  ["market_value","总市值","亿元"],["operating_income_total","营业总收入","亿元"],["parent_holder_net_profit","归母净利润","亿元"],
  ["change_rate_5_days","近5日涨幅","%"],["index_weighted_avg_roe","净资产收益率","%"],["pe_ttm","市盈率 TTM","倍"],
] as const;
const sections = [["overview","走势概览"],["business","经营分析"],["peers","行业对比"],["finance","财务趋势"],["valuation","估值参考"]] as const;

function Business({data}: {data:Research}) {
  const [kind,setKind]=useState("interim"), [dim,setDim]=useState<"product"|"industry"|"region">("product");
  const report=data.business.find(r=>r.kind===kind)??data.business.at(-1);
  const rows=report?.lines.filter(r=>r.dimension===dim)??[];
  const labels=report?.net_income_breakdown
    ? dimensions.map(([key,title])=>[key, key==="product" ? "净收入" : title] as const) : dimensions;
  const profile=report?.profile?.trim() || "尚缺本报告期的主业介绍";
  const lead=profile.match(/^[^。！？]*[。！？](?=\s*\S)/)?.[0];
  return <section className="sd-panel" id="sd-business" aria-label="经营分析"><div className="sd-heading"><h2>经营分析</h2>
    {report && <select aria-label="经营分析报告" value={report.kind} onChange={e=>setKind(e.target.value)}>{["annual","interim"].map(k=>{
      const item=data.business.find(r=>r.kind===k);
      return <option key={k} value={k} disabled={!item}>{item?.period.slice(0,4)}{k==="annual"?"年报":"中报"}{!item&&" · 待补"}</option>;
    })}</select>}</div>
    {["annual","interim"].map(k=>data.issues[k as "annual"|"interim"] && <p key={k} className="sq-warning">{k==="annual"?"年报":"中报"} · {data.issues[k as "annual"|"interim"]}</p>)}
    {report && <>{lead ? <details className="sd-profile" key={report.version}><summary title="展开主业介绍">{lead}</summary>
      <p>{profile.slice(lead.length).trim()}</p></details> : <p className="sd-profile">{profile}</p>}
      <small className="sd-report-date">报告期 {report.period} · {report.published} 披露</small>
      <div className="sd-heading sd-subheading"><h3>营业收入构成</h3><Segments label="收入构成维度" options={labels} value={dim} change={setDim}/></div>
      <div className="sd-total"><span>营业收入</span><strong>{num(report.total,1e8)}</strong><small>亿元</small></div>
      {!!rows.length && <div className="sd-composition" aria-hidden="true">{rows.map((r,i)=>r.pct!=null && Number(r.pct)>0 &&
        <i key={r.name} className={"sd-swatch s"+i%6} style={{width:r.pct+"%"}}/>)}</div>}
      {rows.map((r,i)=><div className="sd-revenue-row" key={r.name}><span><i className={"sd-swatch s"+i%6}/>{r.name}</span><span>{num(r.amount,1e8)} 亿</span><b>{r.pct!==null?num(r.pct)+"%":"—"}</b></div>)}
      {(report.notes[dim] || !rows.length) && <p className="sd-caption">{report.notes[dim] || "尚缺该维度的收入明细"}</p>}</>}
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

function Valuation({value,sourcePE,showSourcePE}: {
  value:Research["valuation"]; sourcePE?:string|null; showSourcePE:()=>void;
}) {
  const labels: Record<string,string>={pe:"市盈率 PE-TTM（归母净利润）",pb:"市净率 PB",ps:"市销率 PS-TTM"};
  if(!value.date) return <section className="sd-panel" id="sd-valuation" aria-label="估值参考"><h2>估值参考</h2>
    <p className="sd-empty">缺少估值日的 A 股收盘价，暂无法计算总市值、PE、PB 和 PS。</p></section>;
  return <section className="sd-panel" id="sd-valuation" aria-label="估值参考"><div className="sd-heading"><h2>估值参考</h2><small>按 A 股价格估值 · {value.date??"价格日待补"}</small></div>
    <div className="sd-values">{value.items.map(item=><article key={item.key}><h3 title={item.period}>{labels[item.key]}</h3>
      <div><strong>{num(item.value)}</strong> {item.value!==null?"倍":item.reason.startsWith("不适用")?"不适用":item.reason.includes("为零")||item.reason.includes("为负")?"分母非正":"资料待补"}</div>
      {item.reason && <p>{item.reason}</p>}
      {item.base!=null && <details><summary>{item.key==="pb"?"普通股净资产":item.key==="pe"?"滚动归母净利润":"滚动营业收入"}　{num(item.base,1e8)} 亿元</summary>
        <small>{item.period} · {item.published} 披露</small><p style={{whiteSpace:"pre-line"}}>{item.proof}</p></details>}
      {item.key==="pe" && !item.reason.startsWith("不适用") && sourcePE!=null &&
        <button type="button" className="sd-link" onClick={showSourcePE}>查看 F10 本股 PE-TTM {num(sourcePE)} 倍 ↗</button>}
      <p>行业中位值　{item.peer!=null && num(item.peer)+" 倍 · "}{item.peer_note}</p>
    </article>)}</div>{value.shares!=null && <details className="sd-evidence"><summary>估值股本依据</summary>
      <p>{value.date} 收盘 {num(value.close)} 元 × {Number(value.shares).toLocaleString("zh-CN")} 股</p>
      <p>{value.share_note}</p></details>}</section>;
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
  const sourceId = peers?.members.find(member=>member.stock.id===detail.stock.id)?.source_id;
  const peBatch = peers?.metrics.find(metric=>metric.key==="pe_ttm" && metric.date===data.valuation.date);
  const sourcePE = peBatch?.rows.find(row=>row.id===sourceId)?.value;
  function goToSection(id:string) {
    setSection(id);
    document.getElementById("sd-"+id)?.scrollIntoView({block:"start"});
  }
  return <div className="sd-research"><Quote data={data}/><nav className="sd-nav" aria-label="股票详情栏目">{sections.map(([id,name])=><button key={id} aria-current={id===section?"location":undefined}
    onClick={()=>goToSection(id)}>{name}</button>)}</nav>
    <PriceChart prices={data.prices} theme={theme}/><div className="sd-grid"><Business data={data}/>
      <PeerPanel peers={peers} issue={data.issues.peers} stock={detail.stock} metric={peerMetric} selectMetric={setPeerMetric} visit={visit} action={peerAction} note={peerNote}/></div>
    <FinanceChart bankIndustry={data.peers?.path.split("/")[0].trim() === "银行"} reports={data.finance} theme={theme} issue={data.issues.finance} gaps={data.finance_gaps}/>
    <Valuation value={data.valuation} sourcePE={sourcePE} showSourcePE={()=>{
      setPeerMetric("pe_ttm");
      goToSection("peers");
    }}/></div>;
}
