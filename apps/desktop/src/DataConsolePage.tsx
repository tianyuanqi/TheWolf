import { DataConsoleNavigation } from "./DataConsoleNavigation";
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
const fixedDate = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
const pageSize = 50;
type Plan = { id: string | null; name: string; kinds: ConsoleKind[]; scope: "daily" | "history" };
type Filter = keyof typeof filters;
type Navigate = (page: string) => void;

function parts(asset: ConsoleAsset) {
  return Object.entries(asset.materials) as [ConsoleKind, ConsoleCoverage][];
}
const pending = (asset: ConsoleAsset) => parts(asset).some(([, part]) => part.gaps.length || part.issue);
const kindName = (asset: ConsoleAsset) => asset.kind === "etf" ? "ETF" : "股票";
const stamped = (value: string | null) => value ? fixedDate.format(new Date(value)).replaceAll("/", "-") : "—";
const errorText = (value: unknown) => value instanceof Error ? value.message : "本地资料暂不可读";
const reportName: Record<string, string> = { "03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报" };

function dateLabel(kind: ConsoleKind, day: string, showEnd = false) {
  const report = (kind === "finance" || kind === "holdings") && reportName[day.slice(5)];
  return report ? day.slice(0, 4) + " " + report + (showEnd ? "（期末 " + day + "）" : "") : day;
}
function coverage(kind: ConsoleKind, part?: ConsoleCoverage) {
  if (!part?.first || !part.last) return "—";
  const first = dateLabel(kind, part.first);
  return part.first === part.last ? first : first + " 至 " + dateLabel(kind, part.last);
}

function Modal({ title, subtitle, wide, close, children }: {
  title: string; subtitle?: string; wide?: boolean; close: () => void; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (ref.current && !ref.current.open) ref.current.showModal(); }, []);
  return <dialog className={"dc-dialog" + (wide ? " dc-wide" : "")} ref={ref} onClose={close} aria-labelledby="dc-dialog-title">
    <header className="dc-dialog-head"><div>{subtitle && <p>{subtitle}</p>}<h2 id="dc-dialog-title">{title}</h2></div>
      <button onClick={() => ref.current?.close()} aria-label="关闭">×</button></header>
    {children}
  </dialog>;
}

function CoverageDialog({ asset, close }: { asset: ConsoleAsset; close: () => void }) {
  const missing = parts(asset).filter(([, part]) => part.gaps.length || part.issue);
  return <Modal title="待补资料明细" subtitle={asset.name + " · " + asset.id} wide close={close}>
    {missing.length ? <table className="dc-gap-table"><thead><tr><th>缺少的资料</th><th>缺少的日期或报告期</th></tr></thead>
      <tbody>{missing.map(([kind, part]) => <tr key={kind}><th scope="row">{labels[kind]}</th>
        <td>{part.gaps.map(day => dateLabel(kind, day, true)).join("、")}{part.issue && <p>{part.issue}</p>}</td></tr>)}</tbody></table>
      : <p role="status">这只标的的资料已补齐</p>}
  </Modal>;
}

function Quota({ data }: { data: ConsoleSnapshot }) {
  const total = data.certificates.reduce((acc, row) => ({
    limit: acc.limit + row.limit, used: acc.used + row.used, remaining: acc.remaining + row.remaining,
  }), { limit: 0, used: 0, remaining: 0 });
  return <section className="dc-card dc-quota"><header><h2>麦蕊证书额度</h2><small>今日 · 单位为次</small></header>
    {data.certificates.length ? <table aria-label="麦蕊逐证书额度">
      <thead><tr><th scope="col">证书 / 所属账号</th><th scope="col">每日上限</th><th scope="col">今日已用</th><th scope="col">预计剩余</th></tr></thead>
      <tbody>{data.certificates.map((row, index) => <tr key={index}><th scope="row">{row.alias}
        {row.current && <span className="dc-current">当前</span>}<small>{row.account}</small></th>
        <td>{row.limit}</td><td>{row.used}</td><td>{row.remaining}</td></tr>)}</tbody>
      <tfoot><tr><th scope="row">各证书合计</th><td>{total.limit}</td><td>{total.used}</td><td>{total.remaining}</td></tr></tfoot>
    </table> : <p className="dc-no-cert">{data.certificate_notice || "尚未配置麦蕊证书"}</p>}
    <p className="dc-foot">按北京时间统计本机发送次数，含失败和重试。其他程序使用同一证书时，服务商实际余量可能更少。</p>
    {data.legacy_used > 0 && <p className="dc-foot">今日另有 {data.legacy_used} 次旧账用量未能归属，执行时会为这部分用量预留额度。</p>}
  </section>;
}

function RunRecord({ run, expanded, toggle, retry, busy }: {
  run: ConsoleRun; expanded: boolean; toggle: () => void; retry: () => void; busy: boolean;
}) {
  const done = run.items.filter(item => item.status !== "queued" && item.status !== "running").length;
  return <article className="dc-run">
    <button type="button" className="dc-run-head" aria-expanded={expanded} onClick={toggle}>
      <span aria-hidden="true">{expanded ? "⌄" : "›"}</span><span><strong>{run.title}</strong><small>{stamped(run.started)}</small></span>
      <span className="dc-run-count">{done} / {run.items.length} 项</span></button>
    {expanded && <div className="dc-run-detail">
      <div className="dc-run-meter"><progress max={run.items.length} value={done} aria-label="更新进度" />
        <span>麦蕊 {run.used} 次</span>{run.certificate && <span>{run.certificate.account} / {run.certificate.alias}</span>}
        {run.retry && <button className="dc-link" disabled={busy} onClick={retry}>只重试未完成项</button>}
      </div>
      {run.waiting && <p className="m-warning">该证书余量暂不可用，剩余报表待处理。</p>}
      <ul className="dc-task-list">{run.items.map(item => <li key={item.asset + item.kind}>
        <span><strong>{item.name}</strong><small>{item.asset} · {labels[item.kind]}</small></span>
        <span>{item.dates.length > 0 && "已补 " + item.dates.map(day => dateLabel(item.kind, day)).join("、")}
          {item.reused ? <small>复用已核实行情 {item.reused} 日</small> : null}
          {item.note && <small>{item.note}</small>}</span>
        <span>麦蕊 {item.used} 次</span><span className={"dc-flag " + (["failed", "paused"].includes(item.status) ? "dc-warn" : "")}>{statuses[item.status]}</span>
      </li>)}</ul>
    </div>}
  </article>;
}

export function DataConsolePage({ connection, navigate, error, reconnect }: {
  connection?: ApiClient; navigate: Navigate; error?: string; reconnect: () => void;
}) {
  const client = useMemo(() => connection && new DataConsoleClient(connection), [connection]);
  const [dark, setDark] = useState(false);
  const [nav, setNav] = useState(false);
  const [notes, setNotes] = useState(false);
  const [data, setData] = useState<ConsoleSnapshot>();
  const [problem, setProblem] = useState("");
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
  const [previewError, setPreviewError] = useState("");
  const [sending, setSending] = useState(false);
  const [reload, setReload] = useState(0);
  const polling = Boolean(data?.runs.some(run => run.active));

  useEffect(() => {
    if (!client) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const next = await client!.read(controller.signal);
        if (controller.signal.aborted) return;
        setData(next);
        setProblem("");
        const delay = next.runs.some(run => run.active) ? 1600 : next.disk_bytes === null ? 3000 : 15000;
        timer = setTimeout(read, delay);
      } catch (reason) {
        if (controller.signal.aborted) return;
        setProblem(errorText(reason));
        timer = setTimeout(read, 5000);
      }
    }
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, reload]);

  useEffect(() => {
    setEstimate(undefined);
    setPreviewError("");
    if (!client || !plan) return;
    const controller = new AbortController();
    void client.preview(plan.id, plan.kinds, plan.scope, controller.signal).then(value => {
      if (!controller.signal.aborted) setEstimate(value);
    }).catch(reason => {
      if (!controller.signal.aborted) setPreviewError(errorText(reason));
    });
    return () => controller.abort();
  }, [client, plan]);

  const start = async (retry?: string) => {
    if (!client || sending) return;
    const intent = retry ? { retry } : plan && estimate?.items ? { asset: plan.id, kinds: plan.kinds, price_scope: plan.scope, preview_id: estimate.preview_id } : null;
    if (!intent) return;
    setSending(true);
    setPreviewError("");
    setProblem("");
    try {
      const result = await client.start(intent);
      setPlan(undefined);
      setOpenedRun(result.id);
      setView("runs");
    } catch (reason) {
      if (retry) setProblem(errorText(reason));
      else if (plan && estimate && reason instanceof ConsoleError && reason.code === "console_plan_changed") {
        setEstimate(undefined);
        try {
          const next = await client.preview(plan.id, plan.kinds, plan.scope, new AbortController().signal);
          setEstimate(next);
          setPreviewError("范围已变化。原预览 " + estimate.assets + " 只、" + estimate.estimated
            + " 次，已重新核对，请查看新明细后再确认。");
        } catch (error) { setPreviewError(errorText(error)); }
      } else setPreviewError(errorText(reason));
    } finally {
      setSending(false);
      if (retry) setReload(value => value + 1);
    }
    if (!retry) setReload(value => value + 1);
  };

  const openPlan = (asset?: ConsoleAsset) => {
    const kinds: ConsoleKind[] = !asset ? ["price", "shares"] : asset.kind === "stock" ? ["price", "finance"] : ["price", "shares", "nav", "holdings"];
    setPlan({ id: asset?.id ?? null, name: asset ? "更新 " + asset.name : "更新全部已缓存标的", kinds, scope: "daily" });
  };
  const chooseFilter = (value: Filter) => {
    if (value === "catalog") setOnlyPending(false);
    setFilter(value); setPage(0); setView("assets");
  };
  const assets = data?.assets ?? [];
  const shown = assets.filter(asset => (filter === "catalog" ? !asset.cached : asset.cached)
    && (filter !== "stock" && filter !== "etf" || filter === asset.kind)
    && (!onlyPending || pending(asset))
    && (asset.id.toLowerCase().includes(search.trim().toLowerCase()) || asset.name.toLowerCase().includes(search.trim().toLowerCase())));
  const currentPage = Math.min(page, Math.max(0, Math.ceil(shown.length / pageSize) - 1));
  const gapAsset = assets.find(asset => asset.id === gapId);
  const gb = data?.disk_bytes == null ? null : data.disk_bytes / 1_000_000_000;
  const go = (target: string) => { setNav(false); navigate(target); };
  const selectedAsset = assets.find(asset => asset.id === plan?.id);
  const planOptions: { name: string; kinds: ConsoleKind[] }[] = [
    { name: selectedAsset?.kind === "stock" ? "日行情" : "行情和份额", kinds: selectedAsset?.kind === "stock" ? ["price"] : ["price", "shares"] },
    ...(selectedAsset?.kind !== "etf" ? [{ name: labels.finance, kinds: ["finance" as const] }] : []),
    ...(selectedAsset?.kind !== "stock" ? (["nav", "holdings"] as const).map(kind => ({ name: labels[kind], kinds: [kind] })) : []),
  ];
  return <div className={"overview-app dc-app" + (nav ? " m-nav-open" : "")} data-theme={dark ? "dark" : "light"}>
    <aside className="m-sidebar" id="dc-navigation" aria-label="全站导航">
      <div className="m-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6zM8 13l8 10 8-10M16 23v5"/></svg><span>THE WOLF<small>个人研究工作台</small></span></div>
      <p className="m-nav-group">市场研究</p><nav aria-label="市场研究">
        <button onClick={() => go("overview")}>行情总览</button>
        <button onClick={() => go("fund-flows")}>大资金动向</button>
        <button disabled>量价分析</button><button disabled>题材概念</button>
        <button onClick={() => go("stock-query")}>标的查询</button><button disabled>大事新闻</button>
      </nav><DataConsoleNavigation navigate={go} current />
    </aside>
    {nav && <button className="m-backdrop" aria-label="关闭导航" onClick={() => setNav(false)} />}
    <main className="m-main dc-main">
      <div className="m-topbar"><div className="m-breadcrumb"><button className="m-mobile-toggle" aria-label="展开导航"
        aria-expanded={nav} aria-controls="dc-navigation" onClick={() => setNav(!nav)}>☰</button>工作台<span>/</span><strong>数据控制台</strong></div>
        <div className="m-top-actions"><label><input type="checkbox" checked={notes} onChange={event => setNotes(event.target.checked)}/>数据说明</label>
          <button aria-pressed={dark} onClick={() => setDark(!dark)}>{dark ? "浅色模式" : "深色模式"}</button></div></div>
      <header className="m-heading"><div><h1>数据控制台</h1><p className="m-muted">{data?.day || "—"} · 北京时间</p></div>
        <button className="dc-primary" disabled={!assets.some(asset => asset.cached) || polling || sending}
          onClick={() => openPlan()}>更新全部已缓存标的</button></header>
      {(problem || error) && <p role="alert" className="m-warning">{problem || error} <button onClick={error ? reconnect : () => setReload(value => value + 1)}>重新读取</button></p>}
      {!data && !problem && !error && <p role="status">正在读取本地资料…</p>}
      {data && <>
        <div className="dc-cards"><section className="dc-card"><header><h2>本地缓存</h2>
          <button className="dc-link" onClick={() => chooseFilter("catalog")}>仅有目录 {assets.filter(a => !a.cached).length} 只 ›</button></header>
          <div className="dc-counts">{[
            ["已缓存股票", assets.filter(a => a.cached && a.kind === "stock").length],
            ["已缓存 ETF", assets.filter(a => a.cached && a.kind === "etf").length],
            ["待处理标的", assets.filter(a => a.cached && pending(a)).length],
          ].map(([label, count]) => <div key={label}><span>{label}</span><p><b>{count}</b> <small>只</small></p></div>)}</div>
          <div className="dc-storage"><div><span>已配置数据目录逻辑大小</span><strong>{gb === null ? "待盘点" : gb.toFixed(1) + " GB"} / 150 GB 软上限</strong></div>
            {gb !== null && <progress max={150} value={gb} aria-label="已配置数据目录逻辑大小，相对软上限"/>}
            {data.disk_at && <small>盘点于 {stamped(data.disk_at)} · 工作库、目录缓存及已配置来源目录</small>}</div>
        </section><Quota data={data} /></div>
        {notes && <p className="dc-notes">缓存统计以已保存资料为准。有缺项或更新问题的标的只数一次。日行情区间取实存首末交易日，缺口点开查看。</p>}
        <section className="dc-workbench">
          <div className="dc-view" role="group" aria-label="控制台视图">
            <button aria-pressed={view === "assets"} onClick={() => setView("assets")}>缓存清单</button>
            <button aria-pressed={view === "runs"} onClick={() => setView("runs")}>更新记录 {data.runs.length > 0 && <small>{data.runs.length}</small>}</button>
          </div>
          {view === "assets" ? <>
            <div className="dc-toolbar"><div className="m-segmented" role="group" aria-label="清单范围">
              {(Object.keys(filters) as Filter[]).map(key => <button key={key} aria-pressed={filter === key} onClick={() => chooseFilter(key)}>{filters[key]}</button>)}</div>
              <div className="dc-search"><label><input type="checkbox" disabled={filter === "catalog"} checked={onlyPending}
                onChange={event => { setOnlyPending(event.target.checked); setPage(0); }}/>只看待处理</label>
                <input type="search" value={search} aria-label="搜索名称或代码" placeholder="搜索名称或代码"
                  onChange={event => { setSearch(event.target.value); setPage(0); }}/></div></div>
            <div className="dc-scroll"><table className="dc-table" aria-label="缓存标的与实际覆盖">
              <thead><tr><th>标的名称 / 代码</th><th>日行情缓存区间</th><th>资料状态</th><th>最近成功入库</th><th>操作</th></tr></thead>
              <tbody>{shown.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map(asset => {
                const issues = parts(asset).filter(([, part]) => part.issue);
                const gaps = parts(asset).filter(([, part]) => part.gaps.length || part.issue).length;
                const state = !asset.cached ? (issues.length ? "尚未入库" : "仅有目录") : issues.some(([, part]) => part.paused) ? "额度暂停"
                  : issues.length ? "资料待核" : gaps ? "待补 " + gaps + " 项" : "已缓存";
                return <Fragment key={asset.id}><tr><td><button className="dc-asset" onClick={() => setExpanded(expanded === asset.id ? "" : asset.id)}
                  aria-expanded={expanded === asset.id}><span aria-hidden="true">{expanded === asset.id ? "⌄" : "›"}</span>
                  <span><strong>{asset.name}</strong><small>{asset.id} · {kindName(asset)}</small></span></button></td>
                  <td className="dc-range">{coverage("price", asset.materials.price)}</td>
                  <td>{gaps ? <button className="dc-flag dc-warn" onClick={() => setGapId(asset.id)}
                    aria-label={issues.length ? state + " · 待补 " + gaps + " 项" : state}>{state}{issues.length > 0 && " · 待补 " + gaps + " 项"}</button>
                    : <span className={"dc-flag" + (issues.length ? " dc-warn" : "")}>{state}</span>}</td>
                  <td>{stamped(asset.saved_at)}</td><td>{asset.cached
                    ? <button className="dc-link" disabled={polling || sending} onClick={() => openPlan(asset)}>更新</button> : "—"}</td></tr>
                  {expanded === asset.id && <tr className="dc-detail-row"><td colSpan={5}>
                    {asset.cached || issues.length > 0 ? <dl>{(asset.kind === "stock" ? ["price", "finance"] as const : ["price", "shares", "nav", "holdings"] as const).map(kind => (
                      <div key={kind}><dt>{labels[kind]}</dt><dd>{coverage(kind, asset.materials[kind])}</dd><dd>
                        {asset.materials[kind]?.gaps.length ? "待补 " + asset.materials[kind]?.gaps.length + (kind === "finance" || kind === "holdings" ? " 期" : " 日") : ""}
                        {asset.materials[kind]?.issue && <p className="m-warning">{asset.materials[kind]?.issue}</p>}</dd></div>))}</dl> : "尚无已入库资料"}
                  </td></tr>}
                </Fragment>;
              })}</tbody></table></div>
            {shown.length === 0 && <div className="dc-empty">没有匹配的标的 <button className="dc-link"
              onClick={() => { setSearch(""); setOnlyPending(false); chooseFilter("cached"); }}>清除筛选</button></div>}
            <footer className="dc-pagination"><span role="status">显示 {shown.length ? currentPage * pageSize + 1 : 0}–{Math.min(shown.length, (currentPage + 1) * pageSize)} / {shown.length} 只</span>
              {shown.length > pageSize && <div><button disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>上一页</button>
                <button disabled={(currentPage + 1) * pageSize >= shown.length} onClick={() => setPage(currentPage + 1)}>下一页</button></div>}</footer>
          </> : <><header className="dc-runs-head"><h2>最近更新</h2><small>按发起时间倒序</small></header>
            {data.runs.length === 0 && <p className="dc-empty">暂无更新记录</p>}
            {data.runs.map(run => <RunRecord key={run.id} run={run} expanded={openedRun === run.id}
              toggle={() => setOpenedRun(openedRun === run.id ? "" : run.id)} retry={() => void start(run.id)} busy={sending || polling}/>)}</>}
        </section>
      </>}
      {gapAsset && <CoverageDialog asset={gapAsset} close={() => setGapId("")}/>}
      {plan && <Modal title={plan.name} subtitle="更新预览" close={() => setPlan(undefined)}>
        <form onSubmit={event => { event.preventDefault(); void start(); }}>
          <fieldset className="dc-options"><legend>更新哪些资料</legend>
            {planOptions.map(option => <label key={option.name}><input type="checkbox" disabled={sending}
              checked={option.kinds.every(kind => plan.kinds.includes(kind))}
              onChange={event => { const checked = event.target.checked; setEstimate(undefined);
                setPlan({ ...plan, kinds: checked ? [...new Set([...plan.kinds, ...option.kinds])] : plan.kinds.filter(kind => !option.kinds.includes(kind)) }); }}/>{option.name}</label>)}
          </fieldset>
          {plan.kinds.some(kind => kind === "price" || kind === "shares") && <fieldset className="dc-options">
            <legend>行情补缺范围</legend>
            {([["daily", "日常补缺"], ["history", "补齐历史"]] as const).map(([scope, label]) =>
              <label key={scope}><input type="radio" name="price-scope" disabled={sending}
                checked={plan.scope === scope} onChange={() => { setEstimate(undefined); setPlan({ ...plan, scope }); }}/>
                {label}</label>)}
          </fieldset>}
          {estimate?.price_windows?.length ? <details className="dc-price-plan" open={Boolean(plan.id)}>
            <summary>行情日期范围和缺口</summary>
            <ul>{estimate.price_windows.map(row => <li key={row.asset + row.kind}>
              {row.name} · {labels[row.kind]} · {row.first}{row.first === row.last ? "" : " 至 " + row.last}
              <strong> · 本次待补 {row.missing.length} 日</strong>
              {row.earlier > 0 && <span> · 更早待补 {row.earlier} 日</span>}
              {plan.id && row.missing.length <= 10 && row.missing.length > 0 && <small>{row.missing.join("、")}</small>}
            </li>)}</ul>
          </details> : null}
          {!!estimate?.scope_notes?.length && <details className="dc-price-plan" open={Boolean(plan.id || previewError)}>
            <summary>财报、净值和持仓范围</summary>
            <ul>{estimate.scope_notes.map(line => <li key={line}>{line}</li>)}</ul>
          </details>}
          {estimate && !estimate.items && <p role="status">暂无可执行项目，请核对所选资料和交易日历。</p>}
          <div className="dc-estimate" aria-live="polite">
            {estimate?.estimated ? <p>本次麦蕊证书 <strong>{estimate.certificate ? estimate.certificate.account + " / " + estimate.certificate.alias : "尚未配置"}</strong></p> : null}
            <dl><div><dt>涉及标的</dt><dd>{estimate ? estimate.assets + " 只" : "—"}</dd></div>
              <div><dt>预计麦蕊请求</dt><dd>{estimate ? estimate.estimated + " 次" : "—"}</dd></div>
              <div><dt>该证书可用</dt><dd>{estimate?.certificate ? estimate.certificate.remaining + " 次" : "—"}</dd></div></dl>
          </div>
          {estimate?.certificate && estimate.estimated > estimate.certificate.remaining - estimate.legacy_used &&
            <p className="m-warning" role="status">本次证书可用额度不足。执行时会暂停超出额度的麦蕊项目，其他来源继续。</p>}
          {estimate?.estimated && !estimate.certificate ? <p className="m-warning">本机缺少已配置的麦蕊证书。</p> : null}
          {previewError && <p className="m-warning" role="alert">{previewError}</p>}
          <div className="dc-actions"><button type="button" disabled={sending} onClick={() => setPlan(undefined)}>取消</button>
            <button type="submit" className="dc-primary" disabled={!estimate?.items || sending}>{sending ? "正在提交…" : "开始更新"}</button></div>
        </form>
      </Modal>}
    </main></div>;
}
