import { useEffect, useRef, useState } from "react";
import { exchanges, InstrumentAction, InstrumentIdentity } from "./InstrumentIdentity";
import { Quote } from "./StockDetailCharts";
import { useDisplay, usePageVisible } from "./Workspace";
import { StockResearch, type PeerVisit } from "./StockResearch";
import { type Detail, type Kind, type PeerDownload, type ReportAction, type Research, type Stock, rejected, StockClient } from "./stockLookupClient";

const titles: Record<Kind,string> = { prices: "日行情", finance: "财务资料", annual: "年报", interim: "半年报", capital: "交易所总股数" };
const states = { missing: "尚未下载", downloading: "下载中", checking: "整理与校验中", ready: "已就绪", failed: "未完成" };
const active = (detail: Detail) => detail.job_active || detail.materials.some(p => p.state === "downloading" || p.state === "checking");
const readRetryMs = 2000;

function MaterialStatus({part}: {part: Detail["materials"][number]}) {
  const partial = part.coverage === "partial";
  const state = partial && part.state === "ready" ? "部分待补" : states[part.state];
  const unit = part.kind === "finance" ? "期" : "个交易日";
  const ready = part.state === "ready" && !partial;
  return <>
    <span className="sk-material-state">{titles[part.kind]} · {state}</span>{" "}
    {part.count > 0 && (part.kind === "prices" || part.kind === "finance") &&
      <span>已保存 {part.count} {unit}</span>}
    {part.kind === "capital" && <span>{part.period}</span>}
    {part.note && (ready ? <span> {part.note}</span> :
      part.note.split("\n").map((line, i) => line && <p key={i}>{line}</p>))}
  </>;
}

/** 每只股票独立挂载。切股会取消本页的读取，后台任务仍归原股票。 */
export function StockMaterials({id, client, favorites, toggle, favoriteDisabled, select, theme, restored, visit}: {
  id: string; client: StockClient; favorites?: Stock[];
  theme: string; restored?: PeerVisit["context"]; visit: (stock:Stock, context:PeerVisit["context"], origin:Stock)=>void;
  toggle: (stock: Stock) => void; favoriteDisabled: boolean; select: (stock: Stock) => void;
}) {
  const visible = usePageVisible();
  const [detail, setDetail] = useState<Detail>();
  const [open, setOpen] = useState(false);
  const {notes} = useDisplay();
  const [refresh, setRefresh] = useState(0);
  const [sending, setSending] = useState(false);
  const [research, setResearch] = useState<Research>();
  const initialRead = useRef<Promise<Research | undefined> | undefined>(undefined);
  const [peerJob,setPeerJob]=useState<PeerDownload>();
  const [peerCheck, setPeerCheck] = useState(0);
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
    if (!visible) return;
    const controller=new AbortController();
    let timer:number|undefined;
    let watching = false;
    async function readPeer() {
      try {
        const job=await client.peerDownload(id,controller.signal);
        if(controller.signal.aborted) return;
        if (job.request_id && job.request_id === peerToken.current) peerToken.current = undefined;
        setPeerJob(job);
        if (job.active) {
          watching = true;
          timer = window.setTimeout(readPeer, 1600);
        } else if (watching) setRefresh(v => v + 1);
      } catch (e) {
        if (!controller.signal.aborted && (watching || !rejected(e)))
          timer = window.setTimeout(readPeer, readRetryMs);
      }
    }
    queueMicrotask(() => { if (!controller.signal.aborted) void readPeer(); });
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, client, peerCheck, visible]);
  async function fetchPeers() {
    const signal=lifetime.current?.signal;
    if(!signal || peerPosting.current) return;
    peerPosting.current=true;
    refreshedIndustry.current=true;
    setPeerSending(true);
    peerToken.current??=crypto.randomUUID();
    try {
      const job=await client.peerDownload(id,signal,peerToken.current);
      if(signal.aborted) return;
      peerToken.current=undefined; setPeerJob(job);
      if(!job.active) setRefresh(v=>v+1);
    } catch (error) {
      if (rejected(error)) peerToken.current = undefined;
    }
    finally {
      peerPosting.current = false;
      if (!signal.aborted) { setPeerSending(false); setPeerCheck(x => x + 1); }
    }
  }
  useEffect(() => {
    if (version === undefined || !visible) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function read() {
      try {
        const first = initialRead.current;
        initialRead.current = undefined;
        const ready = await first;
        if (controller.signal.aborted) return;
        const data = ready ?? await client.research(id, controller.signal);
        if (!controller.signal.aborted) setResearch(data);
      } catch (error) {
        if (!controller.signal.aborted && !rejected(error))
          timer = window.setTimeout(read, readRetryMs);
      }
    }
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, id, version, refresh, visible]);

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    // 详情和本地走势并行读。切股或开始写入时丢弃首读，绝不在另一只股票上复用。
    queueMicrotask(() => {
      if (!controller.signal.aborted && !document.hidden)
        initialRead.current = client.research(id, controller.signal).catch(() => undefined);
    });
    return () => { controller.abort(); initialRead.current = undefined; };
  }, [client, id]);

  useEffect(() => {
    if (!visible) { initialRead.current = undefined; return; }
    const controller = new AbortController();
    const ticket = ++generation.current;
    let signature = "", interval = 1600;
    let timer: number | undefined;
    const read = async () => {
      if (controller.signal.aborted || ticket !== generation.current) return;
      try {
        const data = await client.details(id, controller.signal);
        if (controller.signal.aborted || ticket !== generation.current) return;
        if (data.request_id && data.request_id === pending.current?.id) pending.current = undefined;
        if (active(data)) {
          initialRead.current = undefined;
          const current = JSON.stringify(data);
          interval = current === signature ? Math.min(10000, interval * 2) : 1600;
          timer = window.setTimeout(read, interval);
          if (current === signature) return;
          signature = current;
        }
        setDetail(data);
      } catch (error) {
        if (!controller.signal.aborted && ticket === generation.current && !rejected(error))
          timer = window.setTimeout(read, readRetryMs);
      }
    };
    queueMicrotask(read);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, client, refresh, visible]);

  async function download(kind?: ReportAction) {
    const signal = lifetime.current?.signal;
    if (!signal || posting.current) return;
    posting.current = true;
    ++generation.current;
    if (!pending.current || pending.current.kind !== kind) pending.current = {id: crypto.randomUUID(), kind};
    const requestId = pending.current.id;
    initialRead.current = undefined;
    setSending(true);
    const submit = async (current: Detail | undefined) => {
      signal.throwIfAborted();
      const plan = kind && kind !== "finance_index" ? current?.local_plan_id : current?.plan_id;
      return client.details(id, signal, requestId, plan, kind);
    };
    try {
      const data = await submit(detail);
      if (signal.aborted) return;
      pending.current = undefined;
      refreshedIndustry.current = true;
      setDetail(data);
    } catch (e) {
      // 服务明确拒绝才放弃原单号。超时等不明回执只查任务，不自动重发。
      if (rejected(e)) pending.current = undefined;
    }
    finally {
      posting.current = false;
      if (!signal.aborted) { setSending(false); setRefresh(x => x + 1); setPeerCheck(x => x + 1); }
    }
  }

  if (!detail) return null;
  const parts = detail.materials;
  const busy = sending || active(detail);
  const saved = !!research && !!(research.prices.daily.length || research.business.length || research.finance.length ||
    research.peers || research.filings?.length || research.valuation.shares);
  const showPlan = open || (research && !saved);
  const label = busy ? (parts.some(p => p.state === "checking") ? "整理与校验中" : "下载中")
    : detail.request_id || saved ? "更新数据" : "下载数据";
  const phase = busy ? "active" : saved ? (detail.page_complete ? "complete" : "partial") : detail.request_id ? "failed" : "none";
  const heading = {active:label, none:"尚未下载数据", partial:"部分资料已就绪", complete:"本地资料已就绪", failed:"下载失败"}[phase];
  const scope = (kind: Kind) => parts.find(p => p.kind === kind)?.period.split("（")[0] ?? "—";
  const peerAction = peerJob?.enabled && <button type="button" className="sk-text-button"
    disabled={peerSending || peerJob.active || busy} onClick={fetchPeers}>
    {peerSending || peerJob.active ? "正在获取同行资料" : research?.peers?.metrics.length === 6 ? "更新同行资料" : "获取同行资料"}</button>;
  return <>
    {(saved || !research) && <InstrumentAction><button className="outline-button" aria-expanded={open}
      aria-controls="sk-download" onClick={() => setOpen(value => !value)}>{open ? "收起" : label}</button></InstrumentAction>}
    <InstrumentIdentity stock={detail.stock} favorites={favorites} favoriteDisabled={favoriteDisabled} toggle={toggle} select={select}
      subtitle={[research?.peers?.path, exchanges[detail.stock.market], "人民币"].filter(Boolean).join(" · ")}>
      {research && <Quote data={research}/>}
    </InstrumentIdentity>
    {showPlan && <section id="sk-download" className="sk-panel sk-download" aria-labelledby="sk-download-title" data-phase={phase}>
      <header className="sk-download-header">
        <h2 id="sk-download-title" aria-live="polite" aria-atomic="true" tabIndex={-1}>{heading}</h2>
      </header>
      <dl className="sk-download-scopes">
        <div><dt>日行情</dt><dd>{detail.history_years ? `近 ${detail.history_years} 年，` : ""}含成交量、成交额</dd><dd className="sk-download-period" id="sk-scope-prices">{scope("prices")}</dd></div>
        <div><dt>财务资料</dt><dd>{detail.history_years ? `近 ${detail.history_years} 个` : ""}完整年度及本年已披露各期</dd><dd className="sk-download-period" id="sk-scope-finance">{scope("finance")}</dd></div>
        <div><dt>经营分析</dt><dd>最新一份年报和最新一份中报</dd><dd className="sk-download-period" id="sk-scope-business">{scope("annual")}、{scope("interim")}</dd></div>
      </dl>
      <div className="sk-download-actions">
        <details className="sk-download-message" id="sk-download-message"><summary>下载明细</summary>
          <ul aria-label="资料校验进度">{parts.map(part => <li key={part.kind}
            data-pending={part.coverage === "partial" || part.state === "failed"}>
            <MaterialStatus part={part}/>
            {detail.local_plan_id && part.coverage === "partial" && (part.kind === "annual" || part.kind === "interim" || part.kind === "finance") &&
              <button className="sk-text-button" type="button" disabled={busy}
                onClick={() => { if (part.kind === "annual" || part.kind === "interim" || part.kind === "finance") void download(part.kind); }}>
                从本地原件补提{titles[part.kind]}</button>}
            {detail.local_plan_id && part.kind === "finance" && !!part.periods_to_check?.length &&
              <button className="sk-text-button" type="button" disabled={!detail.enabled || busy}
                onClick={() => void download("finance_index")}>补查缺失报告期</button>}
          </li>)}</ul>
          {detail.reason && <p className="sk-download-reason">{detail.reason}</p>}
          {!saved && peerAction}
        </details>
        <button id="sk-download-action" className="outline-button" disabled={!detail.enabled || busy} onClick={() => void download()}>{label}</button>
      </div>
    </section>}
    {notes && !!research?.filings?.length && <aside className="data-notes">
      <details><summary>财报披露链接（{research.filings.length}）</summary>
        <ul>{research.filings.map(filing => <li key={filing.url + filing.period}>
          <a href={filing.url} target="_blank" rel="noreferrer">{filing.title}</a> · {filing.published} 披露
        </li>)}</ul></details>
    </aside>}
    {saved && research && <StockResearch detail={detail} data={research} theme={theme}
      peerAction={peerAction} visit={(stock, context) => visit(stock, context, detail.stock)}
      restored={refreshedIndustry.current && restored ? {...restored, industry: null} : restored}/>}
  </>;
}
