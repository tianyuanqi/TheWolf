import { useEffect, useRef, useState } from "react";
import { StockResearch, type PeerVisit } from "./StockResearch";
import { type Detail, type Kind, type PeerDownload, type ReportAction, type Research, type Stock, StockApiError, StockClient } from "./stockLookupClient";

const titles: Record<Kind,string> = { prices: "日行情", finance: "财务资料", annual: "年报", interim: "半年报", capital: "交易所总股数" };
const states = { missing: "尚未下载", downloading: "下载中", checking: "整理与校验中", ready: "已就绪", failed: "未完成" };
const active = (detail: Detail) => detail.job_active || detail.materials.some(p => p.state === "downloading" || p.state === "checking");
export const storeUnavailable = (e: unknown) => e instanceof StockApiError && e.code === "stock_store_unavailable";
const readRetryMs = 2000;
export const stockName = (s: Stock) => s.name ?? s.code;
export const errorText = (e: unknown) => e instanceof Error ? e.message : "读取失败，请重试";

export function Star({stock, selected, disabled, toggle, showLabel=false}: {stock: Stock; selected: boolean; disabled: boolean; toggle: () => void; showLabel?:boolean}) {
  const label = (selected ? "取消自选 " : "加入自选 ") + stockName(stock);
  return <button className="sq-star" type="button" aria-pressed={selected} aria-label={label} title={label}
    disabled={disabled} onClick={toggle}><span aria-hidden="true">{selected ? "★" : "☆"}</span>{showLabel && (selected ? "已自选" : "加入自选")}</button>;
}

/** 每只股票独立挂载。切股会取消本页的读取，后台任务仍归原股票。 */
export function StockMaterials({id, client, favorites, toggle, favoriteDisabled, select, theme, restored, visit}: {
  id: string; client: StockClient; favorites?: Stock[];
  theme: string; restored?: PeerVisit["context"]; visit: (stock:Stock, context:PeerVisit["context"], origin:Stock)=>void;
  toggle: (stock: Stock) => void; favoriteDisabled: boolean; select: (stock: Stock) => void;
}) {
  const [detail, setDetail] = useState<Detail>();
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [sending, setSending] = useState(false);
  const [research, setResearch] = useState<Research>();
  const [loadedVersion, setLoadedVersion] = useState<string>();
  const [readError, setReadError] = useState("");
  const [peerJob,setPeerJob]=useState<PeerDownload>();
  const [peerError,setPeerError]=useState("");
  const [peerSending,setPeerSending]=useState(false);
  const peerPosting=useRef(false);
  const refreshedIndustry=useRef(false);
  const peerToken=useRef<string | undefined>(undefined);
  const lifetime = useRef<AbortController | undefined>(undefined);
  const pending = useRef<{id: string; kind?: ReportAction} | undefined>(undefined);
  const generation = useRef(0);
  const posting = useRef(false);
  // 读取本地投影也覆盖只有行业资料的公司。轮询同一分项版本时复用已经显示的详情。
  const version = detail && [detail.request_id, detail.job_active, detail.page_complete, ...detail.materials.map(
    p=>[p.kind,p.object_id,p.count,p.state,p.note,p.coverage].join("/"))].join("|");
  useEffect(()=>{
    const controller=new AbortController();
    let timer:number|undefined;
    async function readPeer() {
      try {
        const job=await client.peerDownload(id,controller.signal);
        if(controller.signal.aborted) return;
        setPeerJob(job);
        if(job.active) timer=window.setTimeout(readPeer,1000);
        else if(peerJob?.active) setRefresh(v=>v+1);
      } catch(e) { if(!controller.signal.aborted) setPeerError(errorText(e)); }
    }
    void readPeer();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[id,client,detail?.request_id,detail?.job_active,peerJob?.active,peerJob?.request_id]);
  async function fetchPeers() {
    const signal=lifetime.current?.signal;
    if(!signal || peerPosting.current) return;
    peerPosting.current=true;
    refreshedIndustry.current=true;
    setPeerSending(true); setPeerError("");
    peerToken.current??=crypto.randomUUID();
    try {
      const job=await client.peerDownload(id,signal,peerToken.current);
      if(signal.aborted) return;
      peerToken.current=undefined; setPeerJob(job);
      if(!job.active) setRefresh(v=>v+1);
    } catch(e) {if(!signal.aborted) setPeerError(errorText(e));}
    finally {peerPosting.current=false;if(!signal.aborted) setPeerSending(false);}
  }
  useEffect(() => {
    if (version === undefined) return;
    const controller = new AbortController();
    let timer: number | undefined;
    setReadError("");
    async function read() {
      try {
        const data = await client.research(id, controller.signal);
        if (controller.signal.aborted) return;
        setResearch(data); setLoadedVersion(version); setReadError("");
      } catch (e) {
        if (controller.signal.aborted) return;
        if (storeUnavailable(e)) {
          setReadError("本地资料库暂不可用，正在自动重新读取详情。");
          timer = window.setTimeout(read, readRetryMs);
        } else {
          setReadError(errorText(e));
          if (e instanceof TypeError) timer = window.setTimeout(read, readRetryMs);
        }
      }
    }
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, id, version, refresh]);
  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    return () => controller.abort();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const readGeneration = ++generation.current;
    let timer: number | undefined;
    const read = async () => {
      if (readGeneration !== generation.current) return;
      try {
        const data = await client.details(id, controller.signal);
        if (controller.signal.aborted || readGeneration !== generation.current) return;
        setDetail(data); setError("");
        if (active(data)) timer = window.setTimeout(read, 500);
      } catch (e) {
        if (!controller.signal.aborted && readGeneration === generation.current) {
          if (storeUnavailable(e)) {
            setError("本地资料库暂不可用，正在自动重新读取下载状态。");
            timer = window.setTimeout(read, readRetryMs);
          } else {
            setError(errorText(e));
            if (e instanceof TypeError) timer = window.setTimeout(read, readRetryMs);
          }
        }
      }
    };
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, client, refresh]);

  async function download(kind?: ReportAction) {
    const signal = lifetime.current?.signal;
    if (!signal || posting.current) return;
    posting.current = true;
    ++generation.current;
    if (!pending.current || pending.current.kind !== kind) pending.current = {id: crypto.randomUUID(), kind};
    const requestId = pending.current.id;
    setSending(true); setError("");
    const submit = async (current: Detail | undefined) => {
      signal.throwIfAborted();
      const plan = kind && kind !== "finance_index" ? current?.local_plan_id : current?.plan_id;
      return client.details(id, signal, requestId, plan, kind);
    };
    try {
      const data = await submit(detail).catch(async e => {
        if (!kind && !signal.aborted && e instanceof StockApiError && e.code === "stock_plan_changed") {
          pending.current = undefined;
          const updated = await client.details(id, signal);
          if (!signal.aborted) setDetail(updated);
          throw new Error("下载范围已变化，请核对最新日期和资料范围后重新确认。");
        }
        throw e;
      });
      if (signal.aborted) return;
      pending.current = undefined;
      refreshedIndustry.current = true;
      setDetail(data); setRefresh(x => x + 1);
    } catch (e) { if (!signal.aborted) setError(errorText(e)); }
    finally { posting.current = false; if (!signal.aborted) setSending(false); }
  }
  const problem = error && <div className="sq-error" role="alert">{error} <button onClick={() => setRefresh(x => x + 1)}>重新读取</button></div>;
  if (!detail) return <div className="sq-placeholder">{problem || <p role="status">正在读取 {id}…</p>}</div>;
  const index = favorites?.findIndex(s => s.id === detail.stock.id) ?? -1;
  const parts = detail.materials;
  const capital = parts.find(p => p.kind === "capital");
  const shares = capital?.values?.find(v => v.label === "交易所总股数" && v.unit === "股");
  const ready = parts.filter(p => p.state === "ready");
  const failed = parts.filter(p => p.state === "failed");
  const busy = sending || active(detail);
  const partial = parts.filter(p => p.coverage === "partial");
  const savedPrices = parts.some(p => p.kind === "prices" && (p.count ?? 0) > 0);
  const allReady = ready.length === parts.length && !partial.length;
  const cached = !!research && !!(research.prices.daily.length || research.business.length || research.finance.length || research.peers || research.filings?.length);
  const peerAction=peerJob?.enabled && <button type="button" className="sd-link" disabled={peerSending||peerJob.active}
    onClick={fetchPeers}>{peerSending||peerJob.active?"正在获取同行资料":research?.peers?.metrics.length===6?"更新同行资料":peerJob.request_id?"补取同行资料":"获取同行资料"}</button>;
  const peerNote=peerError||peerJob?.note||"";
  const state = busy ? (parts.some(p => p.state === "checking") ? "整理与校验中" : "下载中")
    : detail.page_complete && !readError && loadedVersion === version && cached ? "下载成功"
    : cached || savedPrices ? "部分资料已就绪" : failed.length ? "下载未完成" : allReady ? "正在读取本地数据" : "尚未下载数据";
  const action = parts.some(p => p.kind === "prices" && p.state === "missing") ? "下载数据"
    : failed.length === parts.length ? "重试下载" : failed.length === 1 ? "重试" + titles[failed[0].kind] : failed.length ? "重试未完成项" : partial.length ? "补查未完成项" : "下载数据";
  const previous = favorites && index > 0 ? favorites[index - 1] : undefined;
  const next = favorites?.length && index >= 0 && index < favorites.length-1 ? favorites[index+1] : undefined;
  return <>
    <header className="sq-identity">
      <div><div className="sq-name"><h1>{stockName(detail.stock)}</h1><code>{detail.stock.id}</code>
        <span className="sq-tag">{favorites ? index < 0 ? "临时浏览" : "自选" : "正在读取自选"}</span></div>
        <p className="sq-market">{({SH:"上海证券交易所", SZ:"深圳证券交易所", BJ:"北京证券交易所"})[detail.stock.market]}
          {detail.request_id && detail.as_of && <> · 最近个股任务 {detail.as_of}</>}</p></div>
      <div className="sq-step"><Star stock={detail.stock} selected={index >= 0} disabled={favoriteDisabled} toggle={() => toggle(detail.stock)} showLabel/>
        <button aria-label="上一只自选" title="上一只自选" disabled={!previous} onClick={() => previous && select(previous)}>‹</button>
        <button aria-label="下一只自选" title="下一只自选" disabled={!next} onClick={() => next && select(next)}>›</button></div>
    </header>
    {problem}
    {readError && <div className="sq-error" role="alert">详情读取失败。{readError} <button onClick={()=>setRefresh(x=>x+1)}>重新读取详情</button></div>}
    {!research && !readError && <p role="status">正在读取本地详情…</p>}
    {research && !research.finance.length && <p className="sq-warning">尚无本地财务数据。可在本页「单只股票按需下载」中下载。</p>}
    {cached && research && <StockResearch detail={detail} data={research} theme={theme}
      peerAction={peerAction} peerNote={peerNote}
      visit={(stock, context) => visit(stock, context, detail.stock)}
      restored={refreshedIndustry.current && restored ? {...restored,industry:null} : restored}/>}
    {research && <section className="sq-panel" aria-label="单只股票按需下载">
      <div className="sq-section-title"><h2 aria-live="polite">{state}</h2><small>截至 {detail.as_of}</small></div>
      <dl className="sq-scope">
        <div><dt>日 K</dt><dd>近 3 年，上市不足三年从上市日开始，含成交量、成交额</dd><dd>{parts.find(p => p.kind === "prices")?.period.split("（")[0]}</dd></div>
        {capital && <div><dt>{titles.capital}</dt><dd>{capital.period}{shares && ` · ${shares.value} 股`}</dd></div>}
        <div><dt>财务资料</dt><dd>近 5 个完整年度及本年已披露各期</dd><dd>{parts.find(p => p.kind === "finance")?.period}</dd></div>
        <div><dt>经营分析</dt><dd>一季报、半年报、三季报和年报</dd><dd>各维度显示最新有数据的报告</dd></div>
      </dl>
      {!!research.filings?.length && <details><summary>财报披露链接（{research.filings.length}）</summary>
        <ul>{research.filings.map(filing=><li key={filing.url+filing.period}>
          <a href={filing.url} target="_blank" rel="noreferrer">{filing.title}</a> · {filing.published} 披露
        </li>)}</ul></details>}
      {(detail.request_id || parts.some(p=>p.note)) && <details><summary>下载明细</summary><ul className="sq-progress" aria-label="资料校验进度">{parts.map(part=><li key={part.kind}>
        {titles[part.kind]} · {part.kind === "prices" && part.state === "failed" && part.coverage === "partial" && (part.count ?? 0) > 0
          ? `已保存 ${part.count} 天，覆盖待补` : part.state === "ready" && part.coverage === "partial" ? "部分就绪" : states[part.state]}{part.note && <small>{part.period} · {part.note}</small>}
        {detail.local_plan_id && part.coverage === "partial" && (part.kind === "annual" || part.kind === "interim" || part.kind === "finance") &&
          <button className="sd-link" type="button" disabled={!detail.local_plan_id || busy}
            onClick={() => { if (part.kind === "annual" || part.kind === "interim" || part.kind === "finance") void download(part.kind); }}>
            从本地原件补提{titles[part.kind]}</button>}
        {detail.local_plan_id && part.kind === "finance" && !!part.periods_to_check?.length &&
          <button className="sd-link" type="button" disabled={!detail.enabled || busy}
            onClick={()=>void download("finance_index")}>补查缺失报告期</button>}
      </li>)}</ul></details>}
      <div className="sq-action"><p style={{whiteSpace:"pre-line"}}>{detail.reason || (ready.length ? "已取得的资料可直接查看。" : "只下载当前股票的上述资料。")}</p>
        <button className="sq-primary" disabled={!detail.enabled || busy} onClick={()=>void download()}>{busy ? state : detail.request_id ? "更新数据" : action}</button></div>
    </section>}
    {research && !cached && peerAction && <section className="sd-panel" aria-label="行业对比"><h2>行业对比</h2>{peerAction}<p role="status">{peerNote}</p>
      <footer className="sd-source">数据来源：—</footer></section>}
  </>;
}
