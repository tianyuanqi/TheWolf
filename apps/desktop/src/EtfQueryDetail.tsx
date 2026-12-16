import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { EtfJob, EtfView, Stock, StockClient } from "./stockLookupClient";
import { exchanges, InstrumentAction, InstrumentIdentity } from "./InstrumentIdentity";
import { useDisplay, usePageVisible } from "./Workspace";
import { rejected } from "./stockLookupClient";
import { EtfQueryChart, etfCurrency, etfNumber, etfPct, etfQuantity } from "./EtfQueryChart";
import "./EtfQuery.css";

const tabs = ["行情概览","投资组合","跟踪表现","持有人与公告","基金档案"] as const;
type Notice = EtfView["notices"][number];
type DailyRow = EtfView["rows"][number];
type NavHistory = NonNullable<EtfView["nav_history"]>;
type Props = {id:string; client:StockClient; favorites?:Stock[]; favoriteDisabled:boolean;
  toggle:(stock:Stock)=>void; select:(stock:Stock)=>void; theme:string};
const tone = (value: number | null | undefined) => value == null || value === 0 ? "" : value > 0 ? "up" : "down";
/** 交易日可能有几千个。保留原生键盘选择，不让每次报价或图表交互都重建整棵选项树。 */
function ObservationSelect({view, asOf, change}: {view?: EtfView; asOf: string; change: (value: string) => void}) {
  const select = useRef<HTMLSelectElement>(null);
  useLayoutEffect(() => {
    const el = select.current!;
    const options = document.createDocumentFragment();
    const latest = new Option(asOf ? "最新" : view?.latest ?? "—", "");
    latest.title = "最新观察日";
    options.append(latest);
    const dates = new Set(view?.dates);
    if (asOf) dates.add(asOf);
    else if (view?.latest) dates.delete(view.latest);
    for (const day of [...dates].sort().reverse()) options.append(new Option(day, day));
    options.append(new Option("指定日期…", "custom"));
    el.replaceChildren(options);
    el.value = asOf;
  }, [view?.dates, view?.latest, asOf]);
  return <select ref={select} aria-label="观察日" onChange={event => change(event.currentTarget.value)}/>;
}

function signedPoints(v: number | null) {return v == null ? "—" : (v > 0 ? "+" : "") + etfNumber(v) + " 个百分点";}

function Facts({items, profile = false}: {items:[string,ReactNode][]; profile?:boolean}) {
  return <dl className={profile?"eq-profile-grid":"eq-facts"}>{items.map(([title,value])=><div key={title}><dt>{title}</dt><dd>{value}</dd></div>)}</dl>;
}

function OfficialLink({source,label="查看官方原文 ↗"}: {source:string;label?:string}) {
  let url: URL;
  try { url = new URL(source); } catch { return null; }
  const exchangeHost = ["sse.com.cn", "szse.cn"].some(domain => url.hostname === domain || url.hostname.endsWith("." + domain));
  if (!exchangeHost || url.protocol !== "https:" || url.username || url.password) return null;
  return <a className="eq-text-button" href={url.href} target="_blank" rel="noreferrer">{label}</a>;
}

function DetailDialog({title, close, className="", children}: {
  title:string; close:()=>void; className?:string; children:ReactNode;
}) {
  const ref=useRef<HTMLDialogElement>(null);
  const titleId=useId();
  useEffect(()=>{ const dialog=ref.current!; dialog.showModal(); return ()=>{if(dialog.open)dialog.close();}; },[]);
  function dismiss() {ref.current?.close(); close();}
  return <dialog ref={ref} className={`eq-dialog ${className}`} aria-labelledby={titleId} onCancel={e=>{e.preventDefault();dismiss();}}>
    <header className="eq-dialog-head"><h2 id={titleId}>{title}</h2><button className="outline-button" onClick={dismiss}>关闭</button></header>
    {children}
  </dialog>;
}

function Quotes({view, history}: {view: EtfView; history: () => void}) {
  const row = view.latest_rows?.quote ?? view.rows.find(r => r.date === view.trade_date);
  const navRow = view.nav_history?.latest ?? (row?.nav != null ? row : view.rows.filter(r => r.nav != null).at(-1));
  const trade = etfCurrency(row?.trade_currency), navUnit = etfCurrency(navRow?.nav_currency);
  const value = (v: number | null | undefined, digits: number, unit: string, sign = false) =>
    <><strong>{sign && v != null && v > 0 ? "+" : ""}{etfNumber(v,digits)}</strong>{v != null && <small>{unit}</small>}</>;
  function scaled(v: number | null | undefined, unit: string) {
    if (v == null) return value(null,2,"");
    const scale = Math.abs(v) >= 1e8 ? 1e8 : Math.abs(v) >= 1e4 ? 1e4 : 1;
    return value(v / scale, 2, (scale === 1e8 ? "亿" : scale === 1e4 ? "万" : "") + unit);
  }
  const cards: [string, ReactNode, ReactNode][] = [
    ["场内收盘价", value(row?.close, 3, trade), row?.price_change != null ?
      <><span className={tone(row.price_change)}>{etfPct(row.price_change,true)}</span> {row.price_change_note || "较前收盘"}</> : null],
    ["单位净值", value(navRow?.nav, 4, navUnit && navUnit+" / 份"), navRow && (navRow.date === row?.date ? "同一交易日" : navRow.date)],
    ["收盘折溢价率", value(row?.premium, 2, "%", true), row?.premium == null ? null : row.premium > 0 ?
      "场内溢价" : row.premium < 0 ? "场内折价" : "与净值相同"],
    ["成交额", scaled(row?.amount,trade), row?.volume != null ? "成交量 "+etfQuantity(row.volume,"份") : null],
    ["基金规模估算", scaled(row?.size,etfCurrency(row?.nav_currency)), row?.size != null ? "日终份额 × 单位净值" : null],
  ];
  return <div className="eq-quotes" id="eq-quotes" aria-label="观察日行情">
    {cards.map(([title,main,sub]) => <div className="eq-quote" key={title}><span>
      {title === "单位净值" && !!view.nav_history?.total ?
        <button className="eq-nav-button" aria-haspopup="dialog" aria-label="查看历史净值与估算" onClick={history}>{title}</button> : title}
      </span><div>{main}</div><p>{sub}</p></div>)}
  </div>;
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
  const price = view.latest_rows?.quote ?? view.rows.find(r=>r.date===view.trade_date);
  return <section aria-label="份额与申赎核对"><h3>份额与申赎核对</h3>
    {price?.close!=null && !price.trade_currency && <p>场内计价币种待核</p>}
    {price?.nav!=null && !price.nav_currency && <p>净值计价币种待核</p>}
    {price?.trade_currency && price.nav_currency && price.trade_currency !== price.nav_currency &&
      <p>场内价与净值币种不同</p>}
    {price?.price_change==null && price?.price_change_note && <p>{price.price_change_note}</p>}
    {row?.raw_change!=null && <p>原始份额差 {etfQuantity(row.raw_change,"份",true)}</p>}
    {row?.change!=null && <p>可比份额差 {etfQuantity(row.change,"份",true)}</p>}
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
  return <article className="eq-card eq-flow-card">
    <header className="eq-card-head"><h2>份额与申赎</h2><small>估算</small></header>
    <div className="eq-flow-body" id="eq-flow">
      <p className="eq-field-label">当日净申赎估算{row && row.date !== view.trade_date && " · "+row.date}</p>
      <div className={"eq-flow-value "+tone(row?.flow)}>{etfQuantity(row?.flow,money,true)}</div>
      <p className="eq-flow-description">{row?.flow != null && <>
        {row.flow > 0 ? "净申购" : row.flow < 0 ? "净赎回" : "份额无净变化"}
        {row.conversion_status === "estimated" && " · 暂按比例 1"}</>}</p>
      <div className="eq-bars" role="img" aria-label="近 20 个交易日净申赎估算"><div>
        {series.map(r => <i key={r.date} className={tone(r.flow)}
          title={r.date+"　"+etfQuantity(r.flow,etfCurrency(r.nav_currency),true)}
          style={{"--bar-height": (r.flow == null || !comparable(r) ? 0 : Math.max(1,Math.abs(r.flow)/maximum*48))+"%"} as CSSProperties}/>)}
      </div></div>
      <div className="eq-bar-labels"><span>{series.length ? "近 "+series.length+" 个交易日" : "—"}</span>
        <span>{series.at(-1)?.date}</span></div>
      <dl className="eq-flow-totals">{view.totals.map(total => {
        const partial = total.value != null && total.valid_days != null && total.valid_days < total.days;
        const unit = etfCurrency(total.currency ?? row?.nav_currency);
        return <div key={total.days}><dt>近 {total.days} 日{partial ? `小计（${total.valid_days}/${total.days} 日）` : "累计"}
          {total.end && total.end !== view.rows.at(-1)?.date && <small> 截至 {total.end}</small>}
          {!!total.estimated_dates?.length && <small> 含估算</small>}</dt>
          <dd className={tone(total.value)}>{etfQuantity(total.value,unit,true)}</dd></div>;
      })}</dl>
      <div className="eq-share-totals"><div><span>日终总份额{shares && shares.date !== view.trade_date && " · "+shares.date}</span>
        <b>{etfQuantity(shares?.shares,"份")}</b></div>
        <div><span>份额日变化</span><b className={tone(shares?.change)}>{etfQuantity(shares?.change,"份",true)}</b></div>
      </div>
    </div>
  </article>;
}

function NavHistoryDialog({history, changePage, close}: {
  history:NavHistory; changePage:(page:number)=>void; close:()=>void;
}) {
  return <DetailDialog title="历史净值与估算" className="eq-nav-history" close={close}>
    <div className="eq-history-toolbar"><small>截至观察日已存 {history.total} 个净值归属日</small>
      {history.pages>1 && <div className="eq-history-pages" role="group" aria-label="历史净值翻页">
        <button disabled={history.page<=1} onClick={()=>changePage(history.page-1)}>较近日期</button>
        <span>{history.page} / {history.pages}</span>
        <button disabled={history.page>=history.pages} onClick={()=>changePage(history.page+1)}>更早日期</button>
      </div>}</div>
    {history.total>0 && <div className="eq-table-wrap"><table className="eq-table" aria-label="历史单位净值及同日估算"><thead><tr>
        {["净值归属日","单位净值","累计净值","收盘折溢价率","基金规模估算","日终份额","原始份额差","可比份额差","净申赎估算"].map(label=><th scope="col" key={label}>{label}</th>)}
      </tr></thead><tbody>{history.rows.map(r=>{
        const currency=etfCurrency(r.nav_currency);
        return <tr key={r.date}><th scope="row">{r.date}<small>{r.source}</small></th>
          <td>{etfNumber(r.nav,4)} <small>{currency && currency+"/份"}</small></td><td>{etfNumber(r.cumulative_nav,4)}{r.cumulative_nav!=null && <small>{currency && currency+"/份"}</small>}</td>
          <td>{etfPct(r.premium,true)}</td><td>{etfQuantity(r.size,currency)}</td><td>{etfQuantity(r.shares,"份")}</td>
          <td>{etfQuantity(r.raw_change,"份",true)}</td><td>{etfQuantity(r.change,"份",true)}</td>
          <td >{etfQuantity(r.flow,currency,true)}
            {r.flow!=null && r.conversion_status==="estimated" && <small> 暂按比例 1</small>}</td></tr>;
      })}</tbody></table></div>}
  </DetailDialog>;
}

function WeightedRows({items, assets}: {items: {name: string; weight: number | null}[]; assets?: boolean}) {
  const scale = Math.max(100, ...items.map(item => item.weight ?? 0));
  const width = (weight: number | null) => Math.max(0, weight ?? 0) / scale * 100 + "%";
  if (!items.length) return null;
  if (assets) return <>
    <div className="eq-asset-bar" aria-hidden="true">{items.map((item,i) =>
      <i key={i} style={{width:width(item.weight)}}/>)}</div>
    <dl className="eq-asset-list">{items.map((item,i) => <div key={item.name+i}>
      <dt><i/>{item.name}</dt><dd>{etfPct(item.weight)}</dd></div>)}</dl>
  </>;
  return <>{items.map((item,i) => <div className="eq-sector" key={item.name+i}>
    <div><span>{item.name}</span><b>{etfPct(item.weight)}</b></div>
    <div className="eq-sector-track" aria-hidden="true"><i style={{width:width(item.weight)}}/></div>
  </div>)}</>;
}

function ReportSource({report,field,label}: {report:EtfView["portfolio"]|EtfView["holders"];field:string;label:string}) {
  const ref=report?.field_sources?.find(item=>item.field===field);
  return ref ? <p className="eq-table-caption">{label}采用 {ref.period} 期报告 · {ref.public} 披露 <OfficialLink source={ref.source}/></p> : null;
}

function Portfolio({view,change}: {view:EtfView;change:(v:string)=>void}) {
  const {notes} = useDisplay();
  const report=view.portfolio;
  const grouped=new Map<string,NonNullable<EtfView["portfolio"]>["positions"]>();
  for(const row of report?.positions??[]) {
    const name=row.group || "前十大重仓股";
    const group=grouped.get(name)??[]; group.push(row);grouped.set(name,group);
  }
  return <div className="eq-grid"><article className="eq-card"><header className="eq-card-head"><h2>前十大重仓证券</h2>
    {view.periods.length>0 && <select aria-label="投资组合报告期" value={report?.period??""} onChange={e=>change(e.target.value)}>
      {view.periods.map(p=><option key={p}>{p}</option>)}</select>}</header>
    {report && <div className="eq-table-caption"><span>期末 {report.period} · 披露 {report.public}</span><OfficialLink source={report.source} label="报告原文 ↗"/></div>}
    <ReportSource report={report} field="positions" label="股票持仓"/>
    {view.stock_holdings_status==="inapplicable" && <span className="eq-field-label">不适用</span>}
    {Array.from(grouped,([name,positions])=><section key={name}>
      {name!=="前十大重仓股" && <h3>{name}</h3>}
      <table className="eq-table" aria-label={name}>
        <thead><tr><th scope="col">排名</th><th scope="col">证券名称 / 代码</th><th scope="col">行业</th><th scope="col">占基金净资产</th></tr></thead>
        <tbody>{positions.map((p,i)=><tr key={p.code+i}>
          <td className="eq-rank">{p.rank??"—"}</td><td><b>{p.name}</b><small>{p.code}</small></td>
          <td>{p.sector||"—"}</td><td>{etfPct(p.weight)}</td>
        </tr>)}</tbody>
        {report?.top_weight != null && grouped.size === 1 && <tfoot><tr><th colSpan={3}>前十大合计</th>
          <td>{etfPct(report.top_weight)}</td></tr></tfoot>}
      </table>
    </section>)}
    {report?.top_weight != null && grouped.size > 1 && <p className="eq-field-label">前十大合计 {etfPct(report.top_weight)}</p>}
    {notes && report?.note && <aside className="data-notes"><p>{report.note}</p></aside>}
  </article><article className="eq-card"><header className="eq-card-head"><h2>资产配置</h2><small>占基金净资产</small></header>
    <ReportSource report={report} field="assets" label="资产配置"/>
    <WeightedRows items={report?.assets??[]} assets/>
    <h3 className="eq-subhead">行业分布</h3><ReportSource report={report} field="industries" label="行业分布"/>
    <WeightedRows items={report?.industries??[]}/>
  </article></div>;
}

function Holders({view,open}: {view:EtfView; open:(n:Notice)=>void}) {
  const holder=view.holders;
  return <div className="eq-grid eq-disclosure-grid"><article className="eq-card"><header className="eq-card-head"><h2>份额持有人</h2><small>{holder?.period}</small></header>
    {holder && <>
      <div className="eq-holder-center"><div className="eq-ring" style={{"--institution":String(holder.institution??0)+"%"} as CSSProperties}>
        <span>{etfPct(holder.institution)}</span></div>
        <div><h3>机构投资者持有比例</h3><span>较上期 {signedPoints(holder.points)}</span></div></div>
      <Facts items={[["个人投资者持有比例",etfPct(holder.personal)],["机构持有份额",etfQuantity(holder.shares,"份")],
        ["机构份额较上期",etfPct(holder.change,true)],["报告期末",holder.period],["报告披露日",holder.public]]}/>
      <ReportSource report={holder} field="personal" label="个人持有比例"/>
      <ReportSource report={holder} field="institution" label="机构持有比例"/>
      <ReportSource report={holder} field="shares" label="机构持有份额"/>
      <OfficialLink source={holder.source}/>
    </>}
  </article><article className="eq-card"><header className="eq-card-head"><h2>基金公告</h2><small>按披露日排列</small></header>
    {view.notices.map((n,i)=><button key={n.source+n.title+i} className="eq-notice" onClick={()=>open(n)}><time>{n.public}</time><span>{n.title}</span><i aria-hidden="true">↗</i></button>)}
  </article></div>;
}

function Days({days,change}:{days:number;change:(v:number)=>void}) {
  return <div className="eq-ranges" role="group" aria-label="图表范围">{[20,60,120,250].map(n=>
    <button key={n} aria-pressed={days===n} onClick={()=>change(n)}>{n}日</button>)}</div>;
}

/** 价格、净值、组合和公告一起绑定观察日。只有主动点击才提交。 */
export function EtfQueryDetail({id,client,favorites,favoriteDisabled,toggle,select,theme}: Props) {
  const {notes} = useDisplay();
  const visible = usePageVisible();
  const [tab,setTab] = useState(0), [days,setDays] = useState(60), [asOf,setAsOf] = useState(""), [report,setReport] = useState("");
  const [navPage,setNavPage] = useState(1);
  const [historyOpen,setHistoryOpen] = useState(false);
  const [scheduleChoice,setScheduleChoice] = useState<boolean>();
  const [customDate,setCustomDate] = useState(false);
  const [volume,setVolume] = useState(false);
  const [loaded,setLoaded] = useState<{key:string;view:EtfView}>();
  const [sending,setSending] = useState(false);
  const [job,setJob] = useState<EtfJob>(), [reload,setReload] = useState(0), [notice,setNotice] = useState<Notice>();
  const active = useRef(true), posting = useRef(false), uncertainToken = useRef<string | undefined>(undefined);
  const key = JSON.stringify([id,days,asOf,report]);
  const view = loaded?.key === key ? loaded.view : undefined;
  const stock = loaded?.view.stock;
  const selectNotice = useCallback((n: Notice) => setNotice(n), []);
  useEffect(() => {active.current = true; return () => {active.current = false;};}, []);
  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let delay = 1600;
    let first = !loaded || !!loaded.view.reports_pending;
    async function read() {
      if (controller.signal.aborted) return;
      try {
        const result = await client.etfView(id,days,asOf,report,controller.signal,navPage,first);
        first = false;
        if (controller.signal.aborted) return;
        setLoaded({key,view:result});
        if (!posting.current) setJob(result.job);
        if (result.reports_pending) {
          // 旧报告核对留在下一次只读请求。按整个版本替换，避免跨日期或跨基金拼接。
          timer = setTimeout(read, 0);
        } else if (result.job.active) {
          timer = setTimeout(read, delay);
          delay = Math.min(8000, Math.round(delay * 1.5));
        }
      } catch (error) {
        if (controller.signal.aborted || rejected(error)) return;
        timer = setTimeout(read,delay);
        delay = Math.min(15000, delay * 2);
      }
    }
    queueMicrotask(read);
    return () => {controller.abort();clearTimeout(timer);};
  }, [client,id,days,asOf,report,key,reload,navPage,visible]);
  useEffect(() => { setNotice(undefined); }, [client,key,reload,navPage]);

  async function download() {
    if (posting.current || (job?.active && scheduleChoice === undefined)) return;
    posting.current = true;
    setSending(true);
    const token = uncertainToken.current ?? crypto.randomUUID();
    uncertainToken.current = token;
    try {
      const result = await client.etfDownload(id,token,scheduleChoice);
      if (!active.current) return;
      uncertainToken.current = undefined;
      setScheduleChoice(undefined);
      setJob(result);
    } catch (error) {
      if (rejected(error)) uncertainToken.current = undefined;
    } finally {
      posting.current = false;
      if (active.current) {setSending(false);setReload(v => v + 1);}
    }
  }
  function observe(value: string) {setAsOf(value);setReport("");setNavPage(1);setHistoryOpen(false);}
  const profile = loaded?.view.profile ?? [];
  const field = (names: string[]) => profile.find(item => names.includes(item.name) && item.value &&
    !["—","资料待补","不适用"].includes(item.value))?.value;
  const index = field(["跟踪指数"]);
  const subtitle = [field(["基金类型"]) || "场内 ETF", stock && exchanges[stock.market], index && "跟踪指数 "+index,
    field(["管理人","基金管理人"])].filter(Boolean).join(" · ");
  const currency = etfCurrency(view?.currency);
  const managerCoverage = view?.manager_coverage?.fields ?? [];
  const busy = sending || (job?.active && scheduleChoice === undefined);
  const action = sending ? "正在提交" : job?.active ? scheduleChoice === undefined ? "下载中" : "保存盘后设置"
    : job?.attempted ? "更新数据" : "下载数据";
  return <>
    {job && <InstrumentAction>
      <button className="outline-button" disabled={busy} onClick={download}>{action}</button>
    </InstrumentAction>}
    {stock && <InstrumentIdentity stock={stock} subtitle={subtitle} favorites={favorites}
      favoriteDisabled={favoriteDisabled} select={select} toggle={toggle}/>}
    <section className="eq-detail" id="sk-etf-detail" aria-label="ETF 详情">
      {view && <Quotes view={view} history={() => setHistoryOpen(true)}/>}
      {notes && job && <aside className="data-notes">
        <h3>行情与折溢价</h3>
        <p>行情日期 {view?.trade_date ?? "—"}。折溢价和规模只使用同日、可比的价格和净值。</p>
        <label className="switch-label"><input type="checkbox" checked={scheduleChoice ?? job.after_close ?? false}
          disabled={sending || Boolean(uncertainToken.current)} onChange={event => setScheduleChoice(event.target.checked)}/>
          盘后自动更新</label>
        <p>点击下载或更新后保存本只基金的设置。</p>
        <details><summary>同步记录与历史覆盖</summary>
          {!!managerCoverage.length && <section aria-label="管理人官网接入情况">
            <h3>管理人官网</h3><Facts items={managerCoverage.map(item => [item.label,item.summary])}/>
          </section>}
          {job.attempted && <><h3>{job.active ? "本次下载记录" : "上次下载记录"}</h3>
            {job.note?.split("\n").map((line,i) => <p key={i}>{line}</p>)}</>}
          {view && <FlowEvidence view={view}/>}
        </details>
      </aside>}
      <div className="eq-tabrow"><div role="tablist" aria-label="ETF 详情栏目" className="eq-tabs">
        {tabs.map((label,i) => <button id={"eq-tab-"+i} key={label} role="tab"
          aria-selected={tab === i} aria-controls="eq-panel" tabIndex={tab === i ? 0 : -1} onClick={() => setTab(i)} onKeyDown={e => {
            if (!["ArrowLeft","ArrowRight","End","Home"].includes(e.key)) return;
            e.preventDefault();
            const next = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowLeft" ? -1 : 1) + tabs.length) % tabs.length;
            setTab(next);document.getElementById("eq-tab-"+next)?.focus();
          }}>{label}</button>)}</div>
        <div className="eq-date">观察日 {customDate ? <>
          <input aria-label="指定观察日" type="date" value={asOf} max={loaded?.view.latest}
            onChange={e => {if (e.target.validity.valid) observe(e.target.value);}}/>
          <button className="eq-text-button" onClick={() => {setCustomDate(false);observe("");}}>最新</button></> :
          <ObservationSelect view={loaded?.view} asOf={asOf}
            change={value => {if (value === "custom") setCustomDate(true); else observe(value);}}/>}</div>
      </div>
      <div role="tabpanel" id="eq-panel" aria-labelledby={"eq-tab-"+tab}>
        {view && <>
          {tab === 0 && <div className="eq-grid">
            <article className="eq-card eq-price-card"><header className="eq-card-head">
              <h2>价格与净值走势</h2><Days days={days} change={setDays}/></header>
              <EtfQueryChart view={view} theme={theme} volume={volume} changeVolume={setVolume} openNotice={selectNotice}/>
            </article><Flow view={view}/>
          </div>}
          {tab === 1 && <Portfolio view={view} change={setReport}/>}
          {tab === 2 && <article className="eq-card"><header className="eq-card-head">
            <h2>基金与基准收益</h2><Days days={days} change={setDays}/></header>
            <div className="eq-track-stats">{(["fund", "benchmark", "difference", "drawdown"] as const).map(metric => {
              const label = {fund:"区间基金收益", benchmark:"区间基准收益", difference:"收益差", drawdown:"区间最大回撤"}[metric];
              const perf = view.performance, period = perf.periods?.[metric];
              const estimated = metric === "fund" ? perf.fund_estimated : metric === "drawdown" ? perf.drawdown_estimated :
                metric === "difference" && (perf.difference_estimated ?? perf.fund_estimated);
              return <div key={metric}><span>{label}{estimated && " · 估算"}</span>
                <b>{metric === "difference" ? signedPoints(perf.difference) : etfPct(perf[metric],metric !== "drawdown")}</b>
                {period && <small>{period.start} 至 {period.end}</small>}</div>;
            })}</div>
            <EtfQueryChart view={view} theme={theme} tracking openNotice={selectNotice}/></article>}
          {tab === 3 && <Holders view={view} open={selectNotice}/>}
          {tab === 4 && <article className="eq-card"><header className="eq-card-head">
            <h2>基金档案</h2>{currency && <small>{currency}</small>}</header>
            <Facts profile items={view.profile.map(p => [p.name,p.value && p.value !== "资料待补" ? p.value : "—"])}/>
          </article>}
        </>}
      </div>
      {historyOpen && view?.nav_history && <NavHistoryDialog history={view.nav_history} changePage={setNavPage} close={() => setHistoryOpen(false)}/>}
      {notice && <DetailDialog title={notice.title} close={() => setNotice(undefined)}>
        <Facts items={[["披露日",notice.public],["资料归属日",notice.date || "—"]]}/>
        <OfficialLink source={notice.source}/>
      </DetailDialog>}
    </section>
  </>;
}
