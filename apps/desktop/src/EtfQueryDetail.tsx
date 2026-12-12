import { useCallback, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { EtfJob, EtfView, Stock, StockClient } from "./stockLookupClient";
import { errorText, Star } from "./StockMaterials";
import { EtfQueryChart, etfCurrency, etfNumber, etfPct, etfQuantity } from "./EtfQueryChart";
import "./EtfQuery.css";

const tabs = ["行情概览","投资组合","跟踪表现","持有人与公告","基金档案"] as const;
type Notice = EtfView["notices"][number];
type DailyRow = EtfView["rows"][number];
type NavHistory = NonNullable<EtfView["nav_history"]>;
type Props = {id:string; client:StockClient; favorites?:Stock[]; favoriteDisabled:boolean;
  toggle:(stock:Stock)=>void; select:(stock:Stock)=>void; theme:string};
type UpdateFeedback = {kind:"checked" | "partial"} | {kind:"error"; message:string};

const holdingsNote = "尚无本地可核实的组合报告。";
const tone = (value: number | null | undefined) => value == null || value === 0 ? "" : value > 0 ? "m-up" : "m-down";
function signedPoints(v: number | null) {return v == null ? "—" : (v > 0 ? "+" : "") + etfNumber(v) + " 个百分点";}

function Facts({items, profile = false}: {items:[string,ReactNode][]; profile?:boolean}) {
  return <dl className={profile?"eq-profile":"eq-facts"}>{items.map(([title,value])=><div key={title}><dt>{title}</dt><dd>{value}</dd></div>)}</dl>;
}

function OfficialLink({source,label="查看官方原文 ↗"}: {source:string;label?:string}) {
  let url: URL;
  try { url = new URL(source); } catch { return null; }
  const exchangeHost = ["sse.com.cn", "szse.cn"].some(domain => url.hostname === domain || url.hostname.endsWith("." + domain));
  if (!exchangeHost || url.protocol !== "https:" || url.username || url.password) return null;
  return <a className="eq-link" href={url.href} target="_blank" rel="noreferrer">{label}</a>;
}

function DetailDialog({title, close, className="", children}: {
  title:string; close:()=>void; className?:string; children:ReactNode;
}) {
  const ref=useRef<HTMLDialogElement>(null);
  const titleId=useId();
  useEffect(()=>{ const dialog=ref.current!; dialog.showModal(); return ()=>{if(dialog.open)dialog.close();}; },[]);
  function dismiss() {ref.current?.close(); close();}
  return <dialog ref={ref} className={`eq-dialog ${className}`} aria-labelledby={titleId} onCancel={e=>{e.preventDefault();dismiss();}}>
    <header><h2 id={titleId}>{title}</h2><button onClick={dismiss}>关闭</button></header>
    {children}
  </dialog>;
}

function premiumGap(row?: DailyRow) {
  if (!row) return "暂无交易日记录";
  if (row.close == null && row.nav == null) return "缺同日收盘价和单位净值";
  if (row.close == null) return "缺同日场内收盘价";
  if (row.nav == null) return "缺同日单位净值";
  if (!row.trade_currency || !row.nav_currency) return "场内价与净值的计价币种待核";
  if (row.trade_currency !== row.nav_currency) return "场内价与净值币种不同";
  return "同日折溢价资料待核";
}

function sizeGap(row?: DailyRow) {
  if (!row) return "暂无交易日记录";
  if (row.shares == null && row.nav == null) return "缺同日日终份额和单位净值";
  if (row.shares == null) return "缺同日日终份额";
  if (row.nav == null) return "缺同日单位净值";
  if (!row.nav_currency) return "净值计价币种待核";
  return "规模估算资料待核";
}

function Quotes({view, updateChecked}: {view:EtfView; updateChecked:boolean}) {
  const row=view.latest_rows?.quote ?? view.rows.find(r=>r.date===view.trade_date);
  const trade=etfCurrency(row?.trade_currency), nav=etfCurrency(row?.nav_currency);
  const latestNav = view.nav_history?.latest;
  const navRow = latestNav ?? (row?.nav != null ? row : view.rows.filter(r => r.nav != null).at(-1));
  const navUnit = etfCurrency(navRow?.nav_currency);
  let navNote = navRow?.date ?? (row ? "缺同日单位净值" : "暂无交易日记录");
  const missingDay = row?.nav == null ? row?.date : undefined;
  if (updateChecked && view.as_of === view.latest && missingDay) {
    const gap = `本次检查结束，${missingDay} 净值仍待补`;
    navNote = navRow ? `${navRow.date} · ${gap}` : gap;
  } else {
    if (navRow && missingDay) navNote += ` · ${missingDay} 净值待补`;
    if (updateChecked) navNote += view.as_of === view.latest ? " · 本次检查结束" : " · 本次检查结束，当前为历史回看";
  }
  if (missingDay && view.manager_coverage?.fields.find(field=>field.kind==="nav")?.reasons.some(
    reason=>reason.code==="request_failed" && reason.dates.includes(missingDay))) navNote += " · 官网请求失败";
  const priceNote = !row ? "暂无交易日记录" : row.close == null ? "缺同日场内收盘价" :
    row.price_change == null ? row.price_change_note ?? "涨跌幅待核" :
    <span className={tone(row.price_change)}>{etfPct(row.price_change,true)} {row.price_change_note ?? "较可比前收盘"}</span>;
  const turnoverNote = !row ? "暂无交易日记录" : [
    row.amount == null && "缺同日成交额",
    row.volume == null ? "缺同日成交量" : "成交量 "+etfQuantity(row.volume,"份")
  ].filter(Boolean).join(" · ");
  const value = (v:number|null|undefined, digits:number, suffix:string) => <><strong>{etfNumber(v,digits)}</strong>{v!=null && <small>{suffix}</small>}</>;
  function scaled(v:number|null|undefined, unit:string) {
    if(v==null)return value(null,2,"");
    const scale=Math.abs(v)>=1e8?1e8:Math.abs(v)>=1e4?1e4:1;
    return value(v/scale,2,(scale===1e8?"亿":scale===1e4?"万":"")+(unit || "（币种待核）"));
  }
  const cards: [string,ReactNode,ReactNode][]=[
    ["场内收盘价",value(row?.close,3,trade?trade+"/份":"币种待核"),priceNote],
    ["单位净值",value(navRow?.nav,4,navUnit?navUnit+"/份":"币种待核"),navNote],
    ["收盘折溢价率",<><strong>{row?.premium!=null && row.premium>0?"+":""}{etfNumber(row?.premium)}</strong>{row?.premium!=null&&<small>%</small>}</>,row?.premium==null?
      <>{premiumGap(row)}{latestNav?.premium!=null && <small className="eq-prior">{latestNav.date}　{etfPct(latestNav.premium,true)}</small>}</>:
      row.premium>0?"场内溢价":row.premium<0?"场内折价":"与净值相同"],
    ["成交额",scaled(row?.amount,trade),turnoverNote],
    ["基金规模估算",scaled(row?.size,nav),row?.size==null?
      <>{sizeGap(row)}{latestNav?.size!=null && <small className="eq-prior">{latestNav.date}　{etfQuantity(latestNav.size,etfCurrency(latestNav.nav_currency))}</small>}</>:"日终份额 × 单位净值"]
  ];
  return <section className="eq-quotes" aria-label="观察日行情">{cards.map(([title,main,sub])=>
    <div key={title}><span>{title}</span><div>{main}</div><p role={title==="单位净值"?"status":undefined}>{sub}</p></div>)}</section>;
}

function shareChangeGap(row?: DailyRow, previous?: DailyRow) {
  if (!row) return "暂无交易日记录";
  if (row.shares == null) return "缺当日日终份额";
  if (!previous) return "可比前日份额待核";
  if (previous.shares == null) return "缺前一交易日日终份额";
  return "两日份额的折算口径待核";
}

function flowGap(row?: DailyRow, previous?: DailyRow) {
  if (!row) return "暂无交易日记录";
  const reasons = [];
  if (row.change == null) reasons.push(shareChangeGap(row, previous));
  if (row.nav == null) reasons.push("缺同日单位净值");
  else if (!row.nav_currency) reasons.push("净值计价币种待核");
  return reasons.join("；") || "申赎估算资料待核";
}

function totalGap(rows: DailyRow[], days: number) {
  const period = rows.slice(-days);
  if (new Set(period.map(row=>row.nav_currency).filter(Boolean)).size > 1) return "区间内净值币种不同";
  if (period.some(row=>row.nav == null)) return "区间内有交易日缺单位净值";
  if (period.some(row=>!row.nav_currency)) return "区间内有净值币种待核";
  if (period.some(row=>row.change == null)) return "区间内有交易日缺可比份额";
  return "需完整的 "+days+" 个交易日申赎估算";
}

function FlowEvidence({view}: {view:EtfView}) {
  const row=view.latest_rows?.shares ?? view.rows.find(r=>r.date===view.trade_date);
  const previous=view.rows[view.rows.findIndex(r=>r.date===row?.date)-1];
  return <section aria-label="份额与申赎核对"><h3>份额与申赎核对</h3>
    {row?.raw_change!=null && row.change==null && <p>原始份额差未剔除折算影响</p>}
    {row?.change!=null && row.conversion_status==="estimated" && <p>{row.date} 暂按折算比例 1 估算。</p>}
    {row?.flow==null && <p>{row?.date} {row?.flow_issue || row?.change_issue || row?.raw_issue || flowGap(row,previous)}</p>}
    {view.totals.map(total=><details key={total.days}><summary>近 {total.days} 日{total.value!=null && total.valid_days!=null && total.valid_days<total.days ? "小计" : "累计"}{total.valid_days!=null && ` · ${total.valid_days}/${total.days} 日有效`}</summary>
      {total.base_date && <p>基准份额 {total.base_date}</p>}
      {total.start && <p>{total.start} 至 {total.end}</p>}
      {!!total.estimated_dates?.length && <p>按比例 1 估算的交易日　{total.estimated_dates.join("、")}</p>}
      {total.gaps?.map(gap=><p key={gap}>{gap}</p>)}
      {total.valid_days==null && total.value==null && <p>{totalGap(view.rows,total.days)}</p>}
    </details>)}
  </section>;
}

function Flow({view}: {view:EtfView}) {
  const current=view.rows.find(r=>r.date===view.trade_date);
  const shares=view.latest_rows?.shares ?? current;
  const row=view.latest_rows?.flow ?? shares;
  const series=view.rows.slice(-20);
  const comparable = (r: EtfView["rows"][number]) => r.nav_currency && r.nav_currency === row?.nav_currency;
  const maximum=Math.max(1,...series.filter(comparable).map(r=>Math.abs(r.flow??0)));
  const money=etfCurrency(row?.nav_currency);
  const latestNav=view.nav_history?.latest;
  return <article className="eq-card eq-flow"><header><h2>份额与申赎</h2><small>{shares?.date}</small></header>
    <div className="eq-shares"><div><small>日终总份额</small><b>{etfQuantity(shares?.shares,"份")}</b></div>
      <div><small>原始份额差</small><b className={tone(shares?.raw_change)} title={shares?.raw_change!=null?shares.raw_change+" 份":undefined}>{etfQuantity(shares?.raw_change,"份",true)}</b></div>
      <div><small>可比份额差</small><b className={tone(shares?.change)} title={shares?.change!=null?shares.change+" 份":undefined}>{etfQuantity(shares?.change,"份",true)}</b></div></div>
    <small>净申赎估算{row && " · "+row.date}{row?.change!=null && row.conversion_status==="estimated" && " · 暂按比例 1"}</small><div className={"eq-flow-value "+tone(row?.flow)} title={row?.flow!=null?row.flow+" "+money:undefined}>{etfQuantity(row?.flow,money,true)}</div>
    {row?.flow==null && latestNav?.flow!=null && <p className="eq-prior">{latestNav.date} 净申赎估算　{etfQuantity(latestNav.flow,etfCurrency(latestNav.nav_currency),true)}</p>}
    {series.length>0 && <><div className="eq-bars" role="img" aria-label="近20个交易日净申赎估算">{series.map(r=>
      <span key={r.date} title={r.date+"　"+etfQuantity(r.flow,etfCurrency(r.nav_currency),true)}><i className={tone(r.flow)}
        style={r.flow==null || !comparable(r)?undefined:{height:Math.max(1,Math.abs(r.flow)/maximum*20),[r.flow<0?"top":"bottom"]:"50%"}}/></span>)}</div>
      <div className="eq-bar-label"><span>{series[0].date}</span><span>{series.at(-1)!.date}</span></div></>}
    <Facts items={view.totals.map(total=>{
      const partial=total.value!=null && total.valid_days!=null && total.valid_days<total.days;
      const unit=etfCurrency(total.currency??row?.nav_currency);
      const label=partial ? `近 ${total.days} 日小计（${total.valid_days}/${total.days} 日）` : `近 ${total.days} 日累计`;
      return [label,<span title={total.value!=null?total.value+" "+unit:undefined}>{etfQuantity(total.value,unit,true)}
        {total.end && total.end!==view.rows.at(-1)?.date && <small> 截至 {total.end}</small>}
        {total.status==="history_incomplete" ? <small> 上市历史不足</small> : null}
        {!!total.estimated_dates?.length && <small> 含估算</small>}
        {total.latest_complete && <small className="eq-prior">{total.latest_complete.start} 至 {total.latest_complete.end}
         　完整 {total.days} 日 {etfQuantity(total.latest_complete.value,etfCurrency(total.latest_complete.currency),true)}
          {total.latest_complete.estimated && "（含估算）"}</small>}</span>];
    })}/>

  </article>;
}

function NavHistoryDialog({history, changePage, close, readFailure}: {
  history:NavHistory; changePage:(page:number)=>void; close:()=>void; readFailure:ReactNode;
}) {
  return <DetailDialog title="历史净值与估算" className="eq-nav-history" close={close}>
    {readFailure}
    <div className="eq-history-toolbar"><small>截至观察日已存 {history.total} 个净值归属日</small>
      {history.pages>1 && <div className="eq-history-pages" role="group" aria-label="历史净值翻页">
        <button disabled={history.page<=1} onClick={()=>changePage(history.page-1)}>较近日期</button>
        <span>{history.page} / {history.pages}</span>
        <button disabled={history.page>=history.pages} onClick={()=>changePage(history.page+1)}>更早日期</button>
      </div>}</div>
    {history.total===0 ? <p className="eq-muted">截至观察日，本地暂无已公开的单位净值。</p> :
      <div className="eq-table-wrap"><table aria-label="历史单位净值及同日估算"><thead><tr>
        {["净值归属日","单位净值","累计净值","收盘折溢价率","基金规模估算","日终份额","原始份额差","可比份额差","净申赎估算"].map(label=><th scope="col" key={label}>{label}</th>)}
      </tr></thead><tbody>{history.rows.map(r=>{
        const currency=etfCurrency(r.nav_currency) || "（币种待核）";
        return <tr key={r.date}><th scope="row">{r.date}<small>{r.source}</small></th>
          <td>{etfNumber(r.nav,4)} <small>{currency}/份</small></td><td>{etfNumber(r.cumulative_nav,4)}{r.cumulative_nav!=null && <small>{currency}/份</small>}</td>
          <td>{etfPct(r.premium,true)}</td><td>{etfQuantity(r.size,currency)}</td><td>{etfQuantity(r.shares,"份")}</td>
          <td>{etfQuantity(r.raw_change,"份",true)}</td><td>{etfQuantity(r.change,"份",true)}</td>
          <td title={r.flow_issue??undefined}>{etfQuantity(r.flow,currency,true)}
            {r.flow!=null && r.conversion_status==="estimated" && <small> 暂按比例 1</small>}</td></tr>;
      })}</tbody></table></div>}
  </DetailDialog>;
}

function WeightedRows({items,empty}: {items: {name:string;weight:number|null}[];empty:string}) {
  if(!items.length)return <p className="eq-muted">{empty}</p>;
  const scale=Math.max(100,...items.map(i=>i.weight??0));
  return <div className="eq-weights">{items.map((item,i)=><div className="eq-weight" key={item.name+i}>
    <div><span>{item.name}</span><b>{etfPct(item.weight)}</b></div>
    {item.weight!=null && <div className="eq-weight-track" aria-hidden="true"><i style={{width:Math.max(0,item.weight)/scale*100+"%"}}/></div>}
  </div>)}</div>;
}

function ReportSource({report,field,label}: {report:EtfView["portfolio"]|EtfView["holders"];field:string;label:string}) {
  const ref=report?.field_sources?.find(item=>item.field===field);
  return ref ? <p className="eq-caption">{label}采用 {ref.period} 期报告 · {ref.public} 披露 <OfficialLink source={ref.source}/></p> : null;
}

function Portfolio({view,change}: {view:EtfView;change:(v:string)=>void}) {
  const report=view.portfolio;
  const grouped=new Map<string,NonNullable<EtfView["portfolio"]>["positions"]>();
  for(const row of report?.positions??[]) {
    const name=row.group || "前十大重仓股";
    const group=grouped.get(name)??[]; group.push(row);grouped.set(name,group);
  }
  const empty=view.stock_holdings_status==="inapplicable" ? "货币市场基金的股票持仓不适用" : report?.note || holdingsNote;
  return <div className="eq-grid"><article className="eq-card eq-holdings"><header><h2>前十大重仓股</h2>
    {view.periods.length>0 && <select aria-label="投资组合报告期" value={report?.period??""} onChange={e=>change(e.target.value)}>
      {view.periods.map(p=><option key={p}>{p}</option>)}</select>}</header>
    {report && <div className="eq-caption"><span>期末 {report.period} · 披露 {report.public}</span><OfficialLink source={report.source} label="报告原文 ↗"/></div>}
    <ReportSource report={report} field="positions" label="股票持仓"/>
    {grouped.size===0 && <p className="eq-muted">{empty}</p>}
    {Array.from(grouped,([name,positions])=><section key={name}>
      {name!=="前十大重仓股" && <h3>{name}</h3>}
      <table className="eq-holdings-table" aria-label={name}>
        <thead><tr><th scope="col">排名</th><th scope="col">股票名称 / 代码</th><th scope="col">行业</th><th scope="col">占基金净资产</th></tr></thead>
        <tbody>{positions.map((p,i)=><tr key={p.code+i}>
          <td>{p.rank??"—"}</td><td><div className="eq-stock-id"><span>{p.name}</span><small>{p.code}</small></div></td>
          <td>{p.sector||"—"}</td><td>{etfPct(p.weight)}</td>
        </tr>)}</tbody>
      </table>
    </section>)}
    {report?.top_weight!=null && <p className="eq-total">前十大合计 <b>{etfPct(report.top_weight)}</b></p>}
    {grouped.size>0 && report?.note && <p className="eq-foot">{report.note}</p>}
  </article><article className="eq-card"><header><h2>资产配置</h2><small>占基金净资产</small></header>
    <ReportSource report={report} field="assets" label="资产配置"/>
    <WeightedRows items={report?.assets??[]} empty={report?"本期资产配置待补。":holdingsNote}/>
    <h3 className="eq-subtitle">行业分布</h3><ReportSource report={report} field="industries" label="行业分布"/>
    <WeightedRows items={report?.industries??[]} empty={view.stock_holdings_status ? empty : "本期行业分布待补。"}/>
  </article></div>;
}

function Holders({view,open}: {view:EtfView; open:(n:Notice)=>void}) {
  const holder=view.holders;
  return <div className="eq-grid eq-disclosure"><article className="eq-card"><header><h2>份额持有人</h2><small>{holder?.period}</small></header>
    {holder ? <>
      <div className="eq-holder"><div className={"eq-ring"+(holder.institution==null?" eq-ring-empty":"")} style={{"--eq-ring":String(holder.institution??0)+"%"} as CSSProperties}><b>{etfPct(holder.institution)}</b></div>
        <div><strong>机构投资者持有比例</strong><p className="eq-muted">较上期 {signedPoints(holder.points)}</p></div></div>
      <Facts items={[["个人投资者持有比例",etfPct(holder.personal)],["机构持有份额",etfQuantity(holder.shares,"份")],
        ["机构份额较上期",etfPct(holder.change,true)],["报告期末",holder.period],["报告披露日",holder.public]]}/>
      <ReportSource report={holder} field="personal" label="个人持有比例"/>
      <ReportSource report={holder} field="institution" label="机构持有比例"/>
      <ReportSource report={holder} field="shares" label="机构持有份额"/>
      <OfficialLink source={holder.source}/>
    </>:<p className="eq-muted">截至观察日，本地暂无已公开的中报或年报持有人结构。</p>}
  </article><article className="eq-card"><header><h2>基金公告</h2><small>按披露日排列</small></header>
    {view.notices.length===0 && <p className="eq-muted">截至观察日，本地暂无已披露公告。</p>}
    {view.notices.map((n,i)=><button key={n.source+n.title+i} className="eq-notice" onClick={()=>open(n)}><time>{n.public}</time><span>{n.title}</span><i aria-hidden="true">↗</i></button>)}
  </article></div>;
}

function Days({days,change}:{days:number;change:(v:number)=>void}) {
  return <div className="eq-switch eq-days" role="group" aria-label="图表范围">{[20,60,120,250].map(n=>
    <button key={n} aria-pressed={days===n} onClick={()=>change(n)}>{n}日</button>)}</div>;
}

function downloadError(job: EtfJob) {
  if (job.result?.state === "interrupted") return "本次下载已中断，可以点击更新补取。";
  if (job.result?.state === "failed") return job.result.issues?.[0]?.reason || "本次下载未完成，可以点击更新重试。";
  return "";
}

/** 按基金和观察条件读取本地快照，只有显式点击才提交下载。重复或回执不明时沿用原请求标识。 */
export function EtfQueryDetail({id,client,favorites,favoriteDisabled,toggle,select,theme}:Props) {
  const [tab,setTab]=useState(0), [days,setDays]=useState(60), [asOf,setAsOf]=useState(""), [report,setReport]=useState("");
  const [navPage,setNavPage]=useState(1);
  const [historyOpen,setHistoryOpen]=useState(false);
  const [scheduleChoice,setScheduleChoice]=useState<boolean>();
  const [coverageFund,setCoverageFund]=useState<string>();
  const [customDate,setCustomDate]=useState(false);
  const [volume,setVolume]=useState(false);
  const [loaded,setLoaded]=useState<{key:string;view:EtfView}>();
  const [readError,setReadError]=useState(""), [sending,setSending]=useState(false);
  const [updateFeedback,setUpdateFeedback]=useState<UpdateFeedback>();
  const [job,setJob]=useState<EtfJob>(),[reload,setReload]=useState(0),[notice,setNotice]=useState<Notice>();
  const active=useRef(true),posting=useRef(false),uncertainToken=useRef<string|undefined>(undefined);
  const key=JSON.stringify([id,days,asOf,report]);
  const view=loaded?.key===key?loaded.view:undefined;
  const stock=loaded?.view.stock;
  const favIndex=favorites?.findIndex(s=>s.id===id)??-1;
  const polling=useRef(false), watchSubmitted=useRef(false);
  const selectNotice=useCallback((n:Notice)=>setNotice(n),[]);
  useEffect(()=>{active.current=true;return ()=>{active.current=false;};},[]);
  useEffect(()=>{
    const controller=new AbortController();
    const checkSubmitted=watchSubmitted.current;
    let timer:ReturnType<typeof setTimeout> | undefined;
    setReadError(""); setNotice(undefined);
    async function read() {
      try {
        const result=await client.etfView(id,days,asOf,report,controller.signal,navPage);
        if(controller.signal.aborted) return;
        setLoaded({key,view:result}); setJob(result.job); setReadError("");
        if(checkSubmitted && watchSubmitted.current && !result.job.active) {
          watchSubmitted.current=false;
          const message=downloadError(result.job);
          setUpdateFeedback(message?{kind:"error",message}:{kind:result.job.result?.state==="partial"?"partial":"checked"});
        }
        if(result.job.active) timer=setTimeout(read,1200);
      } catch(error) {
        if(controller.signal.aborted) return;
        setReadError(errorText(error));
        if(polling.current) timer=setTimeout(read,2500);
      }
    }
    void read();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[client,id,days,asOf,report,key,reload,navPage]);
  polling.current=Boolean(job?.active || sending);
  async function download() {
    if(posting.current || (job?.active && scheduleChoice === undefined)) return;
    posting.current=true;watchSubmitted.current=false;setSending(true);setUpdateFeedback(undefined);
    const token=uncertainToken.current??crypto.randomUUID();uncertainToken.current=token;
    try {
      const result=await client.etfDownload(id,token,scheduleChoice);
      if(!active.current)return;
      watchSubmitted.current=true;
      uncertainToken.current=undefined;setScheduleChoice(undefined);setJob(result);setReload(v=>v+1);
    } catch(error) {
      if(active.current){setUpdateFeedback({kind:"error",message:"未能确认下载请求。"+errorText(error)});setReload(v=>v+1);}
    } finally {posting.current=false;if(active.current)setSending(false);}
  }
  function observe(value:string) {setAsOf(value);setReport("");setNavPage(1);}
  const currency=etfCurrency(view?.currency??null);
  const managerCoverage=view?.manager_coverage?.fields ?? [];
  // 回执首段是目标日与历史覆盖概览，后续段落保留原始下载记录。旧回执可直接展开。
  const note = job?.note ?? "";
  const receiptStart = !asOf && !sending && !job?.active && job === view?.job ? note.indexOf("\n\n") : -1;
  const summary = receiptStart >= 0 ? note.slice(0,receiptStart) : "";
  const receipt = summary ? note.slice(receiptStart+2) : note;
  const subtitle=view?.profile.filter(x=>["基金类型","跟踪指数","管理人","基金管理人"].includes(x.name) && x.value && !["—","资料待补","不适用"].includes(x.value)).map(x=>x.value);
  const readFailure=readError && <div role="alert" className="sq-error">{readError} <button onClick={()=>setReload(x=>x+1)}>重新读取 ETF 资料</button></div>;
  return <section className="eq" aria-label="ETF 详情">
    <header className="sq-identity"><div><div className="sq-name"><h1>{stock?.name || id.split(".")[0]}</h1><code>{id}</code><span className="sq-tag">{favIndex>=0?"自选":"临时浏览"}</span></div>
      <p className="sq-market">场内 ETF{subtitle?.length?" · "+subtitle.join(" · "):""}</p></div>
      <div className="sq-step">{job && <label className="eq-schedule" title="点击下载或更新后生效。服务运行时补齐这只基金的行情及晚到披露。">
        <input type="checkbox" checked={scheduleChoice??job.after_close??false} disabled={sending||Boolean(uncertainToken.current)}
          onChange={e=>setScheduleChoice(e.target.checked)}/>盘后自动更新</label>}{job && <button className="sq-primary eq-download-action" disabled={sending||(job.active && scheduleChoice===undefined)}
        onClick={download}>{sending?"正在提交":job.active?(scheduleChoice===undefined?"下载中":"保存盘后设置"):uncertainToken.current?"重试下载":job.attempted?"更新数据":"下载数据"}</button>}
        {stock && <Star stock={stock} selected={favIndex>=0} disabled={favoriteDisabled} showLabel toggle={()=>toggle(stock)}/>}
        <button aria-label="上一只自选" disabled={favIndex<=0} onClick={()=>favorites && select(favorites[favIndex-1])}>‹</button>
        <button aria-label="下一只自选" disabled={favIndex<0||favIndex+1>=(favorites?.length??0)} onClick={()=>favorites && select(favorites[favIndex+1])}>›</button></div></header>
    {updateFeedback?.kind==="error" && <p role="alert" className="sq-error">{updateFeedback.message}</p>}
    {updateFeedback?.kind==="partial" && !summary && <p role="status" className="eq-muted">部分资料可用，待补日期和原因见同步记录。</p>}
    {!(historyOpen && view?.nav_history) && readFailure}
    {(view || stock) && <>
      {view && <><Quotes view={view} updateChecked={updateFeedback?.kind==="checked"}/><div className="eq-quote-date">
        {view.nav_history && view.nav_history.total>0 && <button className="eq-link" aria-haspopup="dialog" onClick={()=>setHistoryOpen(true)}>查看历史净值与估算（{view.nav_history.total} 日）</button>}
        {view.trade_date && <span>行情日期 {view.trade_date}</span>}</div></>}
      {summary && <p role="status" className="eq-muted" style={{whiteSpace:"pre-line"}}>{summary}
        {job?.result?.state==="partial" && <><br/>缺项原因见「同步记录与历史覆盖」。</>}</p>}
      {(job?.attempted || managerCoverage.length>0 || Boolean(view?.rows.length)) && <details key={id} className="eq-issues" onToggle={e=>setCoverageFund(e.currentTarget.open?id:undefined)}>
        <summary>同步记录与历史覆盖</summary>
        {coverageFund===id && <>
          {managerCoverage.length>0 && <section aria-label="管理人官网接入情况">
            <h3>管理人官网</h3><Facts items={managerCoverage.map(item=>[item.label,item.summary])}/>
          </section>}
          {job?.attempted && <><h3>{job.active?"本次下载记录":"上次下载记录"}</h3>{receipt.split("\n").map((line,i)=><p key={i}>{line}</p>)}</>}
          {view && <FlowEvidence view={view}/>}
        </>}</details>}
      <div className="eq-tabrow"><div role="tablist" aria-label="ETF 详情栏目" className="eq-tabs">{tabs.map((label,i)=><button id={"eq-tab-"+i} key={label} role="tab"
        aria-selected={tab===i} aria-controls="eq-panel" tabIndex={tab===i?0:-1} onClick={()=>setTab(i)} onKeyDown={e=>{
          if(!["ArrowLeft","ArrowRight","End","Home"].includes(e.key))return;
          e.preventDefault();const next=e.key==="Home"?0:e.key==="End"?tabs.length-1:(i+(e.key==="ArrowLeft"?-1:1)+tabs.length)%tabs.length;
          setTab(next);document.getElementById("eq-tab-"+next)?.focus();
        }}>{label}</button>)}</div>
        <div className="eq-observe">观察日 {customDate ? <>
          <input aria-label="指定观察日" type="date" value={asOf} max={loaded?.view.latest} onChange={e=>{if(e.target.validity.valid)observe(e.target.value);}}/>
          <button className="eq-link" onClick={()=>{setCustomDate(false);observe("");}}>最新</button></> :
          <select aria-label="观察日" value={asOf} onChange={e=>{if(e.target.value==="custom")setCustomDate(true);else observe(e.target.value);}}>
            <option value="">最新</option>{Array.from(new Set([asOf,...(loaded?.view.dates??[])])).filter(Boolean).sort().reverse().map(d=><option key={d}>{d}</option>)}<option value="custom">指定日期…</option></select>}</div></div></>}
    <div role="tabpanel" id="eq-panel" aria-labelledby={"eq-tab-"+tab}>
      {!view && !readError && <p className="eq-muted" role="status">正在读取本地 ETF 资料…</p>}
      {view && <>
        {tab===0 && asOf && !view.nav_history?.total && !view.rows.some(row=>row.nav!=null) && <p className="eq-foot">截至 {asOf} 暂无可用于回看的单位净值。选择「最新」查看当前已存资料。</p>}
        {tab===0 && <div className="eq-grid"><article className="eq-card"><header><h2>价格与净值走势</h2><Days days={days} change={setDays}/></header>
          <EtfQueryChart view={view} theme={theme} volume={volume} changeVolume={setVolume} openNotice={selectNotice}/></article><Flow view={view}/></div>}
        {tab===1 && <Portfolio view={view} change={setReport}/>}
        {tab===2 && <article className="eq-card"><header><h2>基金与基准收益</h2><Days days={days} change={setDays}/></header>
          <div className="eq-track-stats">{(["fund", "benchmark", "difference", "drawdown"] as const).map(metric=>{
            const label = {fund:"区间基金收益", benchmark:"区间基准收益", difference:"收益差", drawdown:"区间最大回撤"}[metric];
            const perf = view.performance, period = perf.periods?.[metric];
            const estimated = metric==="fund" ? perf.fund_estimated : metric==="drawdown" ? perf.drawdown_estimated :
              metric==="difference" && (perf.difference_estimated ?? perf.fund_estimated);
            return <div key={metric}><small>{label}{estimated && " · 估算"}</small>
              <b>{metric==="difference" ? signedPoints(perf.difference) : etfPct(perf[metric],metric!=="drawdown")}</b>
              {period && <small>{period.start} 至 {period.end}</small>}</div>;
          })}</div>
          <EtfQueryChart view={view} theme={theme} tracking openNotice={selectNotice}/></article>}
        {tab===3 && <Holders view={view} open={selectNotice}/>}
        {tab===4 && <article className="eq-card"><header><h2>基金档案</h2>{currency && <small>{currency}</small>}</header><Facts profile items={view.profile.map(p=>[p.name,p.value || "资料待补"])}/></article>}
        {(tab===0||tab===2) && view.rows.length>0 && <p className="eq-foot">{view.rows[0].date} 至 {view.rows.at(-1)!.date} · {view.rows.length} 个交易日{view.rows.length<days?"，历史不足 "+days+" 日":""}</p>}
        {view.issues.length>0 && <details className="eq-issues" open><summary>待补资料</summary><ul>{view.issues.map((issue,i)=><li key={i}>{issue}</li>)}</ul></details>}
      </>}
    </div>
    {historyOpen && view?.nav_history && <NavHistoryDialog history={view.nav_history} changePage={setNavPage}
      close={()=>setHistoryOpen(false)} readFailure={readFailure}/>}
    {notice && <DetailDialog title={notice.title} close={()=>setNotice(undefined)}>
      <Facts items={[["披露日",notice.public],["资料归属日",notice.date || "—"]]}/>
      <OfficialLink source={notice.source}/>
    </DetailDialog>}
  </section>;
}
