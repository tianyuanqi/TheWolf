import { useDisplay, usePageVisible } from "./Workspace";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ApiClient } from "./apiClient";
import { ConsoleError, DataConsoleClient, type ConsoleAsset, type ConsoleCoverage, type ConsoleKind, type ConsolePreview,
  type ConsoleRun, type ConsoleSnapshot } from "./dataConsoleClient";

const labels: Record<ConsoleKind, string> = {
  price: "日行情", finance: "股票财报", shares: "ETF 份额", nav: "ETF 净值", holdings: "ETF 持仓",
};
const statuses = {
  queued: "排队中", running: "更新中", updated: "已补入", current: "无新增", failed: "失败", paused: "额度暂停",
};
const filters = { cached: "已缓存", stock: "股票", etf: "ETF", catalog: "仅有目录" };
const fixedDate = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const pageSize = 50;
type Plan = { changed?: boolean; id: string | null; name: string; kinds: ConsoleKind[]; scope: "daily" | "history" };
type Filter = keyof typeof filters;
function Symbols() {
  return (  <svg width="0" height="0" className="dc-symbols" aria-hidden="true" focusable="false">
    <defs>
      <symbol id="dc-database" viewBox="0 0 24 24"><ellipse cx="12" cy="5.5" rx="8.5" ry="3.5"/><path d="M3.5 5.5v13c0 2 3.8 3.5 8.5 3.5s8.5-1.5 8.5-3.5v-13M3.5 12c0 2 3.8 3.5 8.5 3.5s8.5-1.5 8.5-3.5"/></symbol>
      <symbol id="dc-pulse" viewBox="0 0 24 24"><path d="M2 12h5l3-8 4 16 3-8h5"/></symbol>
      <symbol id="dc-refresh" viewBox="0 0 24 24"><path d="M20 8a8 8 0 0 0-14-3L3 8m0-5v5h5m-4 8a8 8 0 0 0 14 3l3-3m0 5v-5h-5"/></symbol>
      <symbol id="dc-calendar" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/></symbol>
      <symbol id="dc-search-icon" viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></symbol>
      <symbol id="dc-stock-icon" viewBox="0 0 24 24"><path d="M3 20h18M6 15v-4m5 5V8m5 4V4m4 5V6"/></symbol>
      <symbol id="dc-etf-icon" viewBox="0 0 24 24"><path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/></symbol>
      <symbol id="dc-arrow" viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></symbol>
    </defs>
  </svg>);
}
function Icon({name}: {name: string}) {
  return <svg aria-hidden="true"><use href={"#dc-" + name}/></svg>;
}
function Flag({label, warn}: {label: string; warn?: boolean}) {
  return <span className={"dc-flag" + (warn ? " dc-warn" : "")}><i aria-hidden="true"/>{label}</span>;
}

function parts(asset: ConsoleAsset) {
  return Object.entries(asset.materials).filter(([, part]) => part != null) as [ConsoleKind, ConsoleCoverage][];
}
const pending = (asset: ConsoleAsset) => parts(asset).some(([, part]) => part.gaps.length || part.issue);
const kindName = (asset: ConsoleAsset) => asset.kind === "etf" ? "ETF" : "股票";
const stamped = (value: string | null) => value ? fixedDate.format(new Date(value)) : "—";
const reportName: Record<string, string> = { "03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报" };

function dateLabel(kind: ConsoleKind, day: string) {
  const report = (kind === "finance" || kind === "holdings") && reportName[day.slice(5)];
  return report ? day.slice(0, 4) + " " + report : day;
}
function coverage(kind: ConsoleKind, part?: ConsoleCoverage) {
  if (!part?.first || !part.last) return "—";
  const first = dateLabel(kind, part.first);
  return part.first === part.last ? first : first + " — " + dateLabel(kind, part.last);
}

function Modal({ title, subtitle, wide, close, children }: {
  title: string; subtitle?: string; wide?: boolean; close: () => void; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (ref.current && !ref.current.open) ref.current.showModal(); }, []);
  return <dialog className="dc-dialog" id={wide ? "dc-gaps" : "dc-plan"} ref={ref} onClose={close} aria-labelledby="dc-dialog-title">
    <header className="dc-dialog-head"><div>{subtitle && <p>{subtitle}</p>}<h2 id="dc-dialog-title">{title}</h2></div>
      <button className="dc-close" onClick={() => ref.current?.close()} aria-label="关闭">×</button></header>
    {children}
  </dialog>;
}

function CoverageDialog({ asset, close }: { asset: ConsoleAsset; close: () => void }) {
  const missing = parts(asset).filter(([, part]) => part.gaps.length || part.issue);
  return <Modal title="待补资料明细" subtitle={asset.name + " · " + asset.id} wide close={close}>
    {missing.length ? <table className="dc-gap-table"><thead><tr><th>缺少的资料</th><th>缺少的日期或报告期</th></tr></thead>
      <tbody>{missing.map(([kind, part]) => <tr key={kind}><th scope="row">{labels[kind]}{part.issue && <small>{part.issue}</small>}</th>
        <td><ul>{part.gaps.map(day => <li key={day}>{dateLabel(kind, day)}
          {dateLabel(kind, day) !== day && <small>期末 <time dateTime={day}>{day}</time></small>}</li>)}</ul></td></tr>)}</tbody></table>
      : <p role="status">这只标的的资料已补齐</p>}
  </Modal>;
}

function Quota({ data }: { data?: ConsoleSnapshot }) {
  const {notes} = useDisplay();
  const certs = data?.certificates ?? [];
  const total = certs.reduce((acc, row) => ({
    limit: acc.limit + row.limit, used: acc.used + row.used, remaining: acc.remaining + row.remaining,
  }), { limit: 0, used: 0, remaining: 0 });
  return <section className="dc-card dc-quota-card" data-module="data-console.02">
    <div className="dc-card-head"><h2><Icon name="pulse"/>麦蕊证书额度</h2><span>今日 · 单位为次</span></div>
    <table className="dc-cert-table" aria-label="每张麦蕊证书的今日额度">
      <thead><tr><th scope="col">证书 / 所属账号</th><th scope="col">每日上限</th><th scope="col">今日已用</th><th scope="col">预计剩余</th></tr></thead>
      <tbody>{certs.map((row, index) => <tr key={index}><th scope="row"><strong>{row.alias}</strong>
        {row.current && <span className="dc-cert-current">当前</span>}<small>{row.account}</small></th>
        <td>{row.limit}</td><td>{row.used}</td><td><b>{row.remaining}</b></td></tr>)}</tbody>
      {certs.length > 0 && <tfoot><tr><th scope="row">各证书合计</th>
        {[total.limit,total.used,total.remaining].map((n,i) => <td key={i}>{n.toLocaleString("zh-CN")}</td>)}</tr></tfoot>}
    </table>
    <p className="dc-quota-foot">按北京时间统计本机发送次数，含失败和重试。</p>
    {notes && <aside className="data-notes dc-notes"><h3>证书额度</h3>
      <p>按证书分别记账。其他程序使用同一证书时，服务商实际余量可能更少。</p>
      {!!data?.legacy_used && <p>今日另有 {data.legacy_used} 次旧账用量，发送前预留相应额度。</p>}
    </aside>}
  </section>;
}

function RunRecord({ run, expanded, toggle, retry, busy }: {
  run: ConsoleRun; expanded: boolean; toggle: () => void; retry: () => void; busy: boolean;
}) {
  const done = run.items.filter(item => item.status !== "queued" && item.status !== "running").length;
  const warn = run.items.some(item => ["failed", "paused"].includes(item.status));
  return <article className="dc-run">
    <button type="button" className="dc-run-head" aria-expanded={expanded} onClick={toggle}>
      <span className="dc-chevron"><Icon name="arrow"/></span>
      <span><strong>{run.title}</strong><small>{stamped(run.started)} 发起</small></span>
      <span className="dc-run-count">{run.items.length} 项资料 · 麦蕊 {run.used} 次</span>
      <Flag warn={warn} label={run.active ? "更新中" : warn ? "有未完成项" : "已完成"}/>
    </button>
    {expanded && <div className="dc-run-detail">
      <div className="dc-run-meter"><span>已处理 {done} / {run.items.length} 项</span>
        <progress max={run.items.length} value={done} aria-label="本次更新进度"/>
        {run.certificate && <span>麦蕊证书 · {run.certificate.account} / {run.certificate.alias}</span>}
        {run.retry && <button className="dc-row-action" disabled={busy} onClick={retry}>只重试未完成项</button>}
      </div>
      <ul className="dc-task-list">{run.items.map(item => <li key={item.asset + item.kind}>
        <span>{item.name}<small>{labels[item.kind]}</small></span>
        <span className="dc-task-note">{item.dates.length > 0 && "已补 " + item.dates.map(day => dateLabel(item.kind, day)).join("、")}
          {item.reused ? <small>复用已核实行情 {item.reused} 日</small> : null}
          {item.note && <small>{item.note}</small>}</span>
        <span>麦蕊 {item.used} 次</span><Flag label={statuses[item.status]} warn={["failed","paused"].includes(item.status)}/>
      </li>)}</ul>
    </div>}
  </article>;
}

export function DataConsolePage({ connection }: { connection?: ApiClient }) {
  const client = useMemo(() => connection && new DataConsoleClient(connection), [connection]);
  const {notes} = useDisplay();
  const visible = usePageVisible();
  const [data, setData] = useState<ConsoleSnapshot>();
  const [view, setView] = useState<"assets" | "runs">("assets");
  const [filter, setFilter] = useState<Filter>("cached");
  const [search, setSearch] = useState("");
  const [onlyPending, setOnlyPending] = useState(false);
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState("");
  const [openedRun, setOpenedRun] = useState("");
  const [gapId, setGapId] = useState("");
  const [plan, setPlan] = useState<Plan>();
  const [estimate, setEstimate] = useState<ConsolePreview>();
  const changed = plan?.changed;
  const [scopeOpen, setScopeOpen] = useState(false);
  const submitting = useRef(false);
  const [sending, setSending] = useState(false);
  const [reload, setReload] = useState(0);
  const complete = data && !data.inventory_pending;
  const polling = Boolean(data?.inventory_pending || data?.runs.some(run => run.active));

  useEffect(() => {
    if (!client || !visible) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let opening = reload === 0;
    let progress = "", interval = 1600;
    async function read() {
      try {
        const next = await client!.read(controller.signal, opening);
        if (controller.signal.aborted) return;
        opening = false;
        setData(next);
        if (next.inventory_pending) {
          // 只展示实际核实的行，计数和更新等整份清单核对完再启用。
          timer = setTimeout(read, 0);
          return;
        }
        const running = next.runs.find(run => run.active);
        // 交易所尚未发布时可等很久，任务没有变化就逐步减少重复读取整份清单的频率。
        const current = running ? JSON.stringify(running) : "";
        interval = running && current === progress ? Math.min(interval * 2, 15000) : 1600;
        progress = current;
        timer = setTimeout(read, running ? interval : next.disk_bytes === null ? 3000 : 15000);
      } catch {
        if (controller.signal.aborted) return;
        timer = setTimeout(read, 5000);
      }
    }
    queueMicrotask(() => { if (!controller.signal.aborted) void read(); });
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, reload, visible]);

  useEffect(() => {
    setEstimate(undefined);
    if (!client || !plan?.kinds.length) return;
    const controller = new AbortController();
    const {id, kinds, scope} = plan;
    let timer: ReturnType<typeof setTimeout>;
    let delay = 1600;
    const preview = async () => {
      try {
        const value = await client.preview(id, kinds, scope, controller.signal);
        if (!controller.signal.aborted) setEstimate(value);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ConsoleError && !["stock_store_unavailable", "console_busy"].includes(error.code)) return;
        timer = setTimeout(preview, delay);
        delay = Math.min(15000, delay * 2);
      }
    };
    void preview();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, plan]);

  const start = async (retry?: string) => {
    if (!client || submitting.current || polling) return;
    const intent = retry ? { retry } : plan && estimate?.items ? { asset: plan.id, kinds: plan.kinds, price_scope: plan.scope, preview_id: estimate.preview_id } : null;
    if (!intent) return;
    submitting.current = true;
    setSending(true);
    try {
      const result = await client.start(intent);
      setPlan(undefined);
      setOpenedRun(result.id);
      setView("runs");
    } catch (reason) {
      if (!retry && plan && estimate && reason instanceof ConsoleError && reason.code === "console_plan_changed") {
        setEstimate(undefined);
        // 沿用同一个可取消的预览流程，关闭后不再写回，新范围必须重新确认。
        setPlan(current => current === plan ? {...plan, changed: true} : current);
      } else if (!(reason instanceof ConsoleError)) {
        // 回执不明时只读更新记录。绝不因超时自动重新发单。
        setPlan(undefined);
        setView("runs");
      }
    } finally {
      submitting.current = false;
      setSending(false);
      setReload(value => value + 1);
    }
  };

  const openPlan = (asset?: ConsoleAsset) => {
    const kinds: ConsoleKind[] = !asset ? ["price", "shares"] : asset.kind === "stock" ? ["price", "finance"] : ["price", "shares", "nav", "holdings"];
    setScopeOpen(notes);
    setPlan({ id: asset?.id ?? null, name: asset ? "更新" + asset.name : "更新全部已缓存标的", kinds, scope: "daily" });
  };
  const chooseFilter = (value: Filter) => {
    if (value === "catalog") setOnlyPending(false);
    setFilter(value); setPage(0); setView("assets");
  };
  const assets = data?.assets ?? [];
  const runs = data?.runs ?? [];
  const latestItems = useMemo(() => {
    const result = new Map<string, string>();
    for (const run of runs) for (const item of run.items) {
      const key = item.asset + "/" + item.kind;
      if (!result.has(key)) result.set(key, item.status);
    }
    return result;
  }, [runs]);
  const {cached, stocks, funds, attention} = useMemo(() => {
    const cached = assets.filter(asset => asset.cached);
    const stocks = cached.filter(asset => asset.kind === "stock").length;
    return {cached, stocks, funds: cached.length - stocks, attention: cached.filter(pending).length};
  }, [assets]);
  const shown = useMemo(() => {
    const term = search.trim().toLowerCase();
    return (filter === "catalog" ? assets.filter(asset => !asset.cached) : cached)
      .filter(asset => (filter !== "stock" && filter !== "etf" || filter === asset.kind)
        && (!onlyPending || pending(asset)) && (!term || (asset.id + " " + asset.name).toLowerCase().includes(term)));
  }, [assets, cached, filter, onlyPending, search]);
  const currentPage = Math.min(page, Math.max(0, Math.ceil(shown.length / pageSize) - 1));
  const gapAsset = assets.find(asset => asset.id === gapId);
  const gb = data?.disk_bytes == null ? null : data.disk_bytes / 1_000_000_000;
  const selectedAsset = assets.find(asset => asset.id === plan?.id);
  const descriptions: Record<ConsoleKind, string> = {
    price: selectedAsset?.kind === "stock" ? "按缺少的交易日补齐" : "日行情、ETF 份额按缺少的交易日补齐",
    shares: "按缺少的交易日补齐", finance: "核对麦蕊报表，已完成的补缺项跳过",
    nav: "只补缺少的净值日期", holdings: "按已披露的报告期补齐",
  };
  const planOptions: { name: string; kinds: ConsoleKind[] }[] = [
    { name: selectedAsset?.kind === "stock" ? "日行情" : "行情和份额", kinds: selectedAsset?.kind === "stock" ? ["price"] : ["price", "shares"] },
    ...(selectedAsset?.kind !== "etf" ? [{ name: labels.finance, kinds: ["finance" as const] }] : []),
    ...(selectedAsset?.kind !== "stock" ? (["nav", "holdings"] as const).map(kind => ({ name: labels[kind], kinds: [kind] })) : []),
  ];
  const showScope = scopeOpen || changed || plan?.scope === "history";
  // 只选行情和份额时，日期另列，范围说明只包含跳过的标的。
  const showSkipped = estimate?.items === 0 || plan?.kinds.every(kind => kind === "price" || kind === "shares");
  const shortfall = !!estimate?.estimated && (!estimate.certificate || estimate.estimated > estimate.certificate.remaining - estimate.legacy_used);
  return <main className="dc-content" id="dc-main" tabIndex={-1} aria-busy={!complete}>
    <Symbols/>
    <div className="dc-heading"><div><h1>数据控制台</h1><p className="dc-date">
      <Icon name="calendar"/><span>{data?.day.replaceAll("-", ".") ?? "—"}</span><span>北京时间</span></p></div>
      <button className="dc-primary" id="dc-batch" disabled={!cached.length || polling || sending} onClick={() => openPlan()}>
        <Icon name="refresh"/>更新全部已缓存标的</button>
    </div>
    <div className="dc-cards">
      <section className="dc-card dc-inventory-card" data-module="data-console.01">
        <div className="dc-card-head"><h2><Icon name="database"/>本地缓存</h2>
          <button className="dc-text-link" id="dc-catalog-link" disabled={!complete} onClick={() => chooseFilter("catalog")}>仅有目录 <span>{complete ? assets.length - cached.length : "—"}</span> 只 ›</button>
        </div>
        <div className="dc-counts">{[["已缓存股票", stocks], ["已缓存 ETF", funds], ["待处理标的", attention]]
          .map(([label, count]) => <div key={label}><span>{label}</span><p><b>{complete ? count : "—"}</b><small>只</small></p></div>)}</div>
        <div className="dc-storage"><div><span>本地数据占用</span><strong>{gb === null ? "—" : gb.toFixed(1)} / 150 GB</strong></div>
          <progress max={150} value={gb ?? 0} aria-label="本地数据占用，相对软上限"/></div>
        {notes && <aside className="data-notes dc-notes"><h3>缓存概况</h3>
          <p>至少有一类资料入库才计入已缓存。待处理按有缺口或有未解决更新失败的标的计数。</p>
          {data?.disk_at && <p>最近盘点 {stamped(data.disk_at)}，包含工作库、目录缓存及已配置来源目录。</p>}</aside>}
      </section>
      <Quota data={data}/>
    </div>
    <div className="dc-workbench" id="dc-workbench">
      <div className="dc-view-switch" role="group" aria-label="控制台视图">
        <button aria-pressed={view === "assets"} onClick={() => setView("assets")}>缓存清单</button>
        <button aria-pressed={view === "runs"} disabled={!complete} onClick={() => setView("runs")}>更新记录 <span>{complete ? runs.length : "—"}</span></button>
      </div>
      {view === "assets" ? <section id="dc-assets-panel" data-module="data-console.03" aria-label="标的缓存清单">
        <div className="dc-toolbar"><div className="segmented" role="group" aria-label="清单范围">
          {(Object.keys(filters) as Filter[]).map(key => <button key={key} aria-pressed={filter === key} onClick={() => chooseFilter(key)}>{filters[key]}</button>)}</div>
          <div className="dc-search-tools"><label className="dc-check"><input type="checkbox" disabled={filter === "catalog"} checked={onlyPending}
            onChange={event => { setOnlyPending(event.target.checked); setPage(0); }}/>只看待处理</label>
            <label className="dc-search"><Icon name="search-icon"/><input id="dc-search" type="search" value={search} aria-label="搜索名称或代码"
              placeholder="搜索名称或代码" autoComplete="off" onChange={event => { setSearch(event.target.value); setPage(0); }}/></label>
          </div>
        </div>
        <div className="dc-table-wrap"><table className="dc-table" aria-label="缓存标的与实际覆盖">
          <thead><tr><th>标的名称 / 代码</th><th>日行情缓存区间</th><th>资料状态</th><th>最近成功入库</th><th>操作</th></tr></thead>
          <tbody id="dc-rows">{shown.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map(asset => {
            const missing = parts(asset).filter(([, part]) => part.gaps.length || part.issue);
            const state = missing.some(([,part]) => part.paused) ? "额度暂停"
              : missing.some(([kind]) => latestItems.get(asset.id + "/" + kind) === "failed") ? "更新失败"
              : "待补 " + missing.length + " 项";
            const open = expanded === asset.id, price = asset.materials.price;
            return <Fragment key={asset.id}>
              <tr className={open ? "dc-selected" : ""}>
                <td><button className="dc-asset" onClick={() => setExpanded(open ? "" : asset.id)} aria-expanded={open}>
                  <span className={"dc-type-icon" + (asset.kind === "etf" ? " dc-fund" : "")}><Icon name={asset.kind + "-icon"}/></span>
                  <span><strong>{asset.name}</strong><small>{kindName(asset)} · {asset.id}</small></span>
                  <span className="dc-chevron"><Icon name="arrow"/></span></button></td>
                <td className="dc-range">{price?.first && price.last ?
                  <><time>{price.first}</time><span className="dc-dash">—</span><time>{price.last}</time></> : "—"}</td>
                <td>{missing.length ? <button className="dc-flag dc-warn dc-gap-trigger" aria-haspopup="dialog" onClick={() => setGapId(asset.id)}
                  aria-label={state + "，查看" + asset.name + "的待补明细"}><i aria-hidden="true"/>{state}<Icon name="arrow"/></button>
                  : asset.cached ? <Flag label="已齐备"/> : <span className="dc-flag dc-neutral"><i aria-hidden="true"/>仅有目录</span>}</td>
                <td className="dc-time">{stamped(asset.saved_at)}</td>
                <td>{asset.cached ? <button className="dc-row-action" aria-label={"更新" + asset.name} disabled={polling || sending}
                  onClick={() => openPlan(asset)}>更新</button> : "—"}</td>
              </tr>
              {open && parts(asset).length > 0 && <tr className="dc-detail-row"><td colSpan={5}>
                <dl className="dc-materials">{parts(asset).map(([kind, part]) => <div key={kind}>
                  <dt>{labels[kind]}</dt><dd>{coverage(kind, part)}</dd>
                  <dd className={part.gaps.length || part.issue ? "dc-issue" : "dc-muted"}>
                    {part.gaps.length ? "待补 " + part.gaps.length + (kind === "finance" || kind === "holdings" ? " 期" : " 日") : part.issue ? "—" : part.count ? "覆盖完整" : "—"}
                  </dd></div>)}</dl>
              </td></tr>}
            </Fragment>;
          })}</tbody>
        </table></div>
        {complete && !shown.length && (search || onlyPending) && <div className="dc-empty"><strong>没有匹配的标的</strong>
          <button className="dc-text-link" onClick={() => { setSearch(""); setOnlyPending(false); chooseFilter("cached"); }}>清除筛选</button></div>}
        <div className="dc-table-foot"><span>共 {complete ? shown.length : "—"} 只 · {filter === "catalog" ? "仅有目录的标的单独统计" : "点击标的名称查看各类资料的覆盖和缺口"}</span>
          {shown.length > pageSize && <div><button className="dc-text-link" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>上一页</button>
            <button className="dc-text-link" disabled={(currentPage + 1) * pageSize >= shown.length} onClick={() => setPage(currentPage + 1)}>下一页</button></div>}
        </div>
      </section> : <section id="dc-runs-panel" data-module="data-console.05" aria-label="更新记录与重试">
        <div className="dc-runs-intro"><h2>最近更新</h2><span>按发起时间倒序</span></div>
        {runs.map(run => <RunRecord key={run.id} run={run} expanded={openedRun === run.id}
          toggle={() => setOpenedRun(openedRun === run.id ? "" : run.id)} retry={() => void start(run.id)} busy={sending || polling}/>)}
      </section>}
    </div>
      {gapAsset && <CoverageDialog asset={gapAsset} close={() => setGapId("")}/>}
      {plan && <Modal title={plan.name} subtitle="更新预览" close={() => { setPlan(undefined); setEstimate(undefined); }}>
        <form onSubmit={event => { event.preventDefault(); void start(); }}>
          <fieldset className="dc-options"><legend>更新哪些资料</legend>
            {planOptions.map(({ name, kinds }) => {
              const id = "dc-kind-" + kinds[0];
              return <div key={id} className="dc-option">
                <input id={id} type="checkbox" disabled={sending} checked={kinds.every(kind => plan.kinds.includes(kind))}
                  onChange={event => { const checked = event.target.checked; setEstimate(undefined);
                    setPlan({ ...plan, changed: false, kinds: checked ? [...new Set([...plan.kinds, ...kinds])] : plan.kinds.filter(kind => !kinds.includes(kind)) });
                  }}/>
                <span><label htmlFor={id}><strong>{name}</strong></label>
                  <small><button className="dc-scope" type="button" aria-expanded={showScope}
                    aria-label={kinds[0] === "price" ? "行情日期范围和缺口" : name + "范围"}
                    onClick={() => setScopeOpen(!scopeOpen)}>{descriptions[kinds[0]]}</button></small></span>
              </div>;
            })}
          </fieldset>
          {showScope && plan.kinds.some(kind => kind === "price" || kind === "shares") && <fieldset className="dc-options">
            <legend>行情补缺范围</legend>
            {([["daily", "日常补缺"], ["history", "补齐历史"]] as const).map(([scope, label]) =>
              <label key={scope} className="dc-option"><input type="radio" name="price-scope" disabled={sending}
                checked={plan.scope === scope} onChange={() => { setEstimate(undefined); setPlan({ ...plan, changed: false, scope }); }}/>
                <span><strong>{label}</strong></span></label>)}
          </fieldset>}
          {showScope && estimate?.price_windows?.length ? <details className="dc-plan-note" open={Boolean(plan.id || changed)}>
            <summary>行情日期范围和缺口</summary>
            <ul>{estimate.price_windows.map(row => <li key={row.asset + row.kind}>
              {row.name} · {labels[row.kind]} · {row.first}{row.first === row.last ? "" : " 至 " + row.last}
              <strong> · 本次待补 {row.missing.length} 日</strong>
              {row.earlier > 0 && <span> · 更早待补 {row.earlier} 日</span>}
              {plan.id && row.missing.length <= 10 && row.missing.length > 0 && <small>{row.missing.join("、")}</small>}
            </li>)}</ul>
          </details> : null}
          {(showScope || showSkipped) && !!estimate?.scope_notes?.length &&
            <details className="dc-plan-note" open={Boolean(plan.id || changed || showSkipped)}>
            <summary>更新范围与跳过说明</summary>
            <ul>{estimate.scope_notes.map(line => <li key={line}>{line}</li>)}</ul>
          </details>}
          <div className="dc-estimate" aria-live="polite">
            {estimate?.estimated ? <p className="dc-plan-source">本次麦蕊证书 <strong>
              {estimate.certificate ? estimate.certificate.account + " / " + estimate.certificate.alias : "—"}</strong></p> : null}
            <div><span>涉及标的</span><b>{estimate ? estimate.assets + " 只" : "—"}</b></div>
            <div><span>预计麦蕊请求</span><b>{estimate ? estimate.estimated + " 次" : "—"}</b></div>
            <div><span>该证书可用</span><b>{estimate?.estimated && estimate.certificate ? estimate.certificate.remaining + " 次" : "—"}</b></div>
          </div>
          <p className={"dc-plan-note" + (shortfall || changed ? " dc-shortfall" : "")}>
            {changed && estimate && "预览范围已变化，请核对本次明细。"}
            {shortfall ? estimate?.certificate ? "预计请求超过本次证书的余量。用完后暂停麦蕊项目，其他来源继续更新。"
              : "尚未配置更新用的麦蕊证书。其他来源仍可更新。"
              : estimate?.items === 0 ? "当前选择没有可更新的资料。"
              : !changed && estimate ? plan.id ? "只更新当前标的。已齐备的行情直接复用。" : "按勾选的资料更新适用的已缓存标的。清单筛选只影响查看。" : null}
          </p>
          <div className="dc-dialog-actions">
            <button type="button" className="outline-button" disabled={sending} onClick={() => setPlan(undefined)}>取消</button>
            <button type="submit" className="dc-primary" disabled={!estimate?.items || sending || polling}>开始更新</button></div>
        </form>
      </Modal>}
  </main>;
}
