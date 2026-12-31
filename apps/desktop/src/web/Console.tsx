import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RefreshIcon, useDisplay } from "../Workspace";
import { api, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { Notes, ReadState, useAction } from "./shared";
import { GapsDialog, PlanDialog, StatusBadge } from "./ConsoleDialogs";
import { ConsoleRecords } from "./ConsoleRecords";
import {
  beijingStamp, beijingToday, certTone, coverageChips,
  formatStorageGB, highlightText, partLabel,
} from "./consoleView";
import "./console.css";

type TabKey = "inventory" | "records";
type InvScope = "cached" | "stock" | "etf" | "catalog";
type OpenSecurity = (item: Model["Security"]) => void;

function QuotaCard() {
  const {revision, notify} = useJobs();
  const result = useRead("/api/balances", revision, undefined, undefined, {keepPrevious: true});
  const {act, error} = useAction();
  const cardRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const closeOutside = (e: MouseEvent) => {
      cardRef.current?.querySelectorAll("details.dc-popover[open]").forEach(d => {
        if (!d.contains(e.target as Node)) (d as HTMLDetailsElement).open = false;
      });
    };
    document.addEventListener("click", closeOutside);
    return () => document.removeEventListener("click", closeOutside);
  }, []);

  const balances = result.data ?? [];
  const totalLimit = balances.reduce((s, b) => s + b.daily_limit, 0);
  const totalRem = balances.reduce((s, b) => s + b.remaining, 0);

  return <article className="dc-card" ref={cardRef}>
    <div className="dc-card-head">
      <div className="dc-card-title">
        <h2>麦蕊证书额度</h2>
        <span className="dc-meta">默认从 0 自动记账 · 跨日归零</span>
      </div>
      {balances.length > 0 && <div className="dc-quota-total numeric">
        今日预计总余量 <strong>{totalRem}</strong> / {totalLimit} 次
      </div>}
    </div>
    <ReadState result={result}/>{error}
    {result.data && !balances.length && <div className="dc-cert-empty">
      尚未配置麦蕊证书，可在本地配置接入后重启生效；非麦蕊来源仍可使用
    </div>}
    {balances.length > 0 && <div className="dc-cert-wrap">
      <table className="dc-table dc-cert-table" aria-label="麦蕊证书今日用量与预计余量">
        <thead>
          <tr>
            <th className="text-left">证书 / 账号</th>
            <th className="text-left">状态</th>
            <th>今日已用 / 上限</th>
            <th>预计剩余</th>
            <th>校准</th>
          </tr>
        </thead>
        <tbody>
          {balances.map(b => {
            const effectiveUsed = Math.max(0, b.used + b.adjustment);
            const pct = b.daily_limit > 0 ? Math.min(100, Math.round(effectiveUsed / b.daily_limit * 100)) : 0;
            const nearFull = pct >= 85 || b.remaining === 0;
            return <tr key={b.alias}>
              <td className="text-left">
                <div className="dc-cert-name">
                  <strong>{b.alias}</strong>
                  <small>{b.account ?? "本地配置证书"}</small>
                </div>
              </td>
              <td className="text-left">
                <span className={"dc-status-badge tone-" + certTone(b.status)}>
                  <i aria-hidden="true"/>{b.status}
                </span>
              </td>
              <td>
                <div className="dc-quota-usage-cell">
                  <span className="dc-quota-usage-nums numeric">
                    <strong>{effectiveUsed}</strong> / {b.daily_limit}
                    {b.adjustment !== 0 && <span className="dc-offset-tag" title="含手动校准偏移">
                      偏{b.adjustment > 0 ? "+" : ""}{b.adjustment}
                    </span>}
                  </span>
                  <div className={"dc-quota-mini-bar" + (nearFull ? " is-warn" : "")} aria-hidden="true">
                    <i style={{width: `${pct}%`}}/>
                  </div>
                </div>
              </td>
              <td className="numeric">
                <span className={"dc-quota-rem" + (b.remaining === 0 ? " is-zero" : "")}>{b.remaining}</span>
              </td>
              <td>
                <details className="dc-popover dc-cal-popover">
                  <summary>校准</summary>
                  <form className="dc-popover-panel" onSubmit={e => {
                    e.preventDefault();
                    const form = e.currentTarget;
                    const used = Number(new FormData(form).get("used"));
                    if (!Number.isFinite(used) || used < 0) return;
                    act(async () => {
                      await api.calibrate({alias: b.alias, used: Math.round(used)});
                      form.closest("details")?.removeAttribute("open");
                      result.reload();
                      notify(`已校准 ${b.alias} 今日已用为 ${Math.round(used)} 次`);
                    });
                  }}>
                    <div className="dc-popover-head">
                      <span>校准 {b.alias} 今日已用</span>
                      <button type="button" onClick={e => e.currentTarget.closest("details")?.removeAttribute("open")}>收起</button>
                    </div>
                    <div className="dc-cal-kv numeric">
                      <div>本机实发次数<strong>{b.used} 次</strong></div>
                      <div>当前校准偏移<strong>{b.adjustment >= 0 ? "+" : ""}{b.adjustment} 次</strong></div>
                    </div>
                    <p className="dc-popover-hint">若同证书在账外被其他程序调用，可填写实际已用次数，仅修正偏移，保留本机实发记录。</p>
                    <div className="dc-cal-input-row">
                      <input
                        aria-label={b.alias + "实际已用"}
                        name="used"
                        type="number"
                        min={0}
                        required
                        defaultValue={effectiveUsed}
                        key={b.alias + "-" + effectiveUsed}
                        placeholder="实际已用"
                      />
                      <span className="dc-meta">次</span>
                    </div>
                    <div className="dc-popover-actions">
                      <button type="button" className="outline-button" onClick={e => {
                        const detailsEl = e.currentTarget.closest("details");
                        act(async () => {
                          await api.calibrate({alias: b.alias, used: b.used});
                          detailsEl?.removeAttribute("open");
                          result.reload();
                          notify(`已恢复 ${b.alias} 自动计数（偏移归零）`);
                        });
                      }}>清零偏移</button>
                      <button type="submit" className="dc-primary-btn">保存校准</button>
                    </div>
                  </form>
                </details>
              </td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>}
  </article>;
}

function ExpandedCoverage({item, years, jumpRecords, openSecurity, onDownload, busy}: {
  item: Model["Cache"];
  years: number;
  jumpRecords: (sid: string) => void;
  openSecurity?: OpenSecurity;
  onDownload: (item: Model["Cache"]) => void;
  busy: boolean;
}) {
  const entries = Object.entries(item.coverage);
  const gapMap = new Map(item.gaps.map(g => [g.part, g]));
  if (!entries.length) {
    return <div className="dc-expand-box">
      <div className="dc-expand-head">
        <span><strong>{item.name ?? item.sid} ({item.sid})</strong> 仅有全市场目录索引，尚未下载任何行情或财报。</span>
        {item.can_update && <button type="button" className="dc-op-btn is-primary" disabled={busy}
          onClick={() => onDownload(item)}>一键下载数据</button>}
      </div>
    </div>;
  }
  const allParts = [...new Set([...entries.map(([k]) => k), ...item.gaps.map(g => g.part)])];
  return <div className="dc-expand-box">
    <div className="dc-expand-head">
      <span>
        <strong>{item.name ?? item.sid} ({item.sid})</strong> · 共 {entries.length} 类资料入库 · 最近更新 {beijingStamp(item.last_saved)}
      </span>
      <div className="dc-row-ops">
        <button type="button" className="dc-text-btn" onClick={() => jumpRecords(item.sid)}>查看该标的更新记录 →</button>
        {openSecurity && (item.kind === "stock" || item.kind === "etf") &&
          <button type="button" className="dc-text-btn" onClick={() => openSecurity({
            sid: item.sid, kind: item.kind, name: item.name ?? item.sid, pinyin: null, listed: null,
          })}>前往标的查询 ↗</button>}
      </div>
    </div>
    <div className="dc-coverage-grid">
      {allParts.map(part => {
        const span = item.coverage[part];
        const gap = gapMap.get(part);
        return <div className={"dc-cov-item" + (gap ? " is-warn" : "")} key={part}>
          <div className="dc-cov-top">
            <strong>{partLabel(part)}</strong>
            {gap ? <StatusBadge status={gap.status}/> : <span className="dc-meta">完整</span>}
          </div>
          <div className="dc-cov-range numeric">{span ? span.join(" — ") : "尚未入库"}</div>
          <div className="dc-cov-note">
            {gap
              ? `${gap.reason}${gap.dates.length ? `（${gap.dates.slice(0, 4).join("、")}${gap.dates.length > 4 ? ` 等 ${gap.dates.length} 项` : ""}）` : ""}`
              : `已覆盖近 ${years} 年适用区间`}
          </div>
        </div>;
      })}
    </div>
  </div>;
}

export default function Console({openSecurity}: {openSecurity?: OpenSecurity}) {
  const {navToggle, notesToggle, themeToggle, jobPill} = useDisplay();
  const {revision, sending, run, notify} = useJobs();
  const {act, error: settingsError} = useAction();

  const [tab, setTab] = useState<TabKey>("inventory");
  const [invScope, setInvScope] = useState<InvScope>("cached");
  const [invPendingOnly, setInvPendingOnly] = useState(false);
  const [invQuery, setInvQuery] = useState("");
  const [invLimit, setInvLimit] = useState(50);
  const [invExpanded, setInvExpanded] = useState<string | null>(null);

  const [recQuery, setRecQuery] = useState("");
  const [recMeta, setRecMeta] = useState({total: 0, active: 0});

  const [gapsSid, setGapsSid] = useState<string | null>(null);
  const [plan, setPlan] = useState<{item?: Model["Cache"]; history: boolean} | null>(null);
  const [consoleRev, setConsoleRev] = useState(0);

  const invSearchRef = useRef<HTMLInputElement>(null);
  const recSearchRef = useRef<HTMLInputElement>(null);

  const settings = useRead("/api/settings");
  const years = settings.data?.years ?? 3;

  const invResult = useRead("/api/inventory", revision + consoleRev, undefined, {
    q: invQuery,
    kind: invScope === "etf" ? "etf" : invScope === "stock" ? "stock" : null,
    pending: invScope === "catalog" ? false : invPendingOnly,
  }, {keepPrevious: true});
  const invData = invResult.data;
  const gapsItem = useMemo(
    () => (gapsSid ? invData?.items.find(i => i.sid === gapsSid) ?? null : null),
    [gapsSid, invData?.items],
  );

  // 初始读取一次记录总数，让「更新记录」标签徽标在首次进入页面时即准确显示，切换时不闪回旧值。
  const initRecords = useRead("/api/updates", revision + consoleRev, undefined, undefined, {enabled: tab === "inventory"});
  const recTotalBadge = tab === "records" ? recMeta.total : (initRecords.data?.length ?? recMeta.total);
  const recActiveBadge = tab === "records"
    ? recMeta.active
    : (initRecords.data?.filter(r => r.status === "queued" || r.status === "running" || r.status === "cancelling").length ?? recMeta.active);

  const onRecMetaChange = useCallback((meta: {total: number; active: number}) => {
    setRecMeta(prev => prev.total === meta.total && prev.active === meta.active ? prev : meta);
  }, []);

  // 快捷键 `/` 聚焦当前面板搜索框。
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;
      const inField = e.target instanceof HTMLElement && e.target.closest("input, select, textarea");
      if (e.key === "/" && !inField) {
        e.preventDefault();
        (tab === "records" ? recSearchRef.current : invSearchRef.current)?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [tab]);

  const visibleInvItems = useMemo(() => {
    const raw = invData?.items ?? [];
    if (invScope === "catalog") return raw.filter(i => !Object.keys(i.coverage).length);
    return raw.filter(i => Object.keys(i.coverage).length > 0);
  }, [invData?.items, invScope]);

  const cachedTotal = (invData?.stocks ?? 0) + (invData?.etfs ?? 0);
  const softLimit = invData?.soft_limit_bytes ?? 150_000_000_000;
  const storagePct = invData ? Math.min(100, (invData.size_bytes / softLimit) * 100) : 0;

  function jumpToRecords(sid: string) {
    setRecQuery(sid);
    setTab("records");
    setTimeout(() => recSearchRef.current?.focus(), 0);
  }

  function quickFilter(target: "stock" | "etf" | "pending" | "catalog") {
    setTab("inventory");
    setInvLimit(50);
    if (target === "pending") {
      setInvScope("cached");
      setInvPendingOnly(prev => !prev);
    } else {
      setInvScope(target);
      setInvPendingOnly(false);
    }
  }

  async function triggerSingleUpdate(item: Model["Cache"]) {
    const hasCoverage = Object.keys(item.coverage).length > 0;
    const ok = await run(() => api.update(item.sid, {daily: hasCoverage}));
    if (!ok) return;
  }

  return <>
    <header className="dc-header">
      <div className="dc-header-left">
        {navToggle}
        <h1>数据控制台</h1>
        <div className="dc-years-wrap" title="全站四页统一的历史覆盖窗口（不早于标的上市日或成立日）">
          <span className="dc-years-label">历史年限</span>
          <div className="dc-mini-seg" role="group" aria-label="统一历史年限">
            {([3, 5, 10] as const).map(n => <button key={n} type="button" aria-pressed={years === n}
              onClick={() => act(async () => {
                await api.years(n);
                settings.reload();
                invResult.reload();
                setPlan(null);
                notify(`已切换全站统一历史窗口为近 ${n} 年`);
              })}>{n} 年</button>)}
          </div>
        </div>
        <span className="dc-meta numeric">北京时间 {beijingToday()}</span>
      </div>

      <div className="dc-header-right top-actions">
        {jobPill}
        {notesToggle}
        <div className="dc-primary-ops">
          <button type="button" className="outline-button" disabled={sending}
            onClick={() => setPlan({history: true})}>历史补缺</button>
          <button type="button" className="dc-primary-btn" disabled={sending}
            onClick={() => setPlan({history: false})}><RefreshIcon/>批量更新</button>
        </div>
        {themeToggle}
      </div>
    </header>

    <ReadState result={settings}/>{settingsError}

    <section className="dc-overview-grid" aria-label="本地缓存与麦蕊额度概览">
      <article className="dc-card">
        <div className="dc-card-head">
          <div className="dc-card-title">
            <h2>本地缓存概况</h2>
            <span className="dc-meta">点击指标快捷筛选清单</span>
          </div>
          <button type="button" className="dc-text-btn" disabled={sending}
            title="手动从麦蕊同步沪深全市场股票与 ETF 目录"
            onClick={() => run(() => api.catalog())}>↻ 更新目录</button>
        </div>

        <div className="dc-kpi-strip">
          <button type="button"
            className={"dc-kpi-cell" + (tab === "inventory" && invScope === "stock" && !invPendingOnly ? " is-active" : "")}
            onClick={() => quickFilter("stock")}>
            <span className="dc-kpi-label">已缓存股票</span>
            <strong className="dc-kpi-value numeric">{invData ? invData.stocks : "—"}</strong>
            <span className="dc-kpi-sub">含行情/股本/财报</span>
          </button>
          <button type="button"
            className={"dc-kpi-cell" + (tab === "inventory" && invScope === "etf" && !invPendingOnly ? " is-active" : "")}
            onClick={() => quickFilter("etf")}>
            <span className="dc-kpi-label">已缓存 ETF</span>
            <strong className="dc-kpi-value numeric">{invData ? invData.etfs : "—"}</strong>
            <span className="dc-kpi-sub">行情/份额/净值共源</span>
          </button>
          <button type="button"
            className={"dc-kpi-cell" + (tab === "inventory" && invPendingOnly && invScope !== "catalog" ? " is-active" : "")}
            onClick={() => quickFilter("pending")}>
            <span className="dc-kpi-label">待处理标的</span>
            <strong className={"dc-kpi-value numeric" + ((invData?.pending ?? 0) > 0 ? " is-warn" : "")}>
              {invData ? invData.pending : "—"}
            </strong>
            <span className="dc-kpi-sub">缺日或近期异常</span>
          </button>
          <button type="button"
            className={"dc-kpi-cell" + (tab === "inventory" && invScope === "catalog" ? " is-active" : "")}
            onClick={() => quickFilter("catalog")}>
            <span className="dc-kpi-label">仅有目录</span>
            <strong className="dc-kpi-value numeric">
              {invData ? invData.catalog_only.toLocaleString("zh-CN") : "—"}
            </strong>
            <span className="dc-kpi-sub">检索可见 · 零占额</span>
          </button>
        </div>

        <div className="dc-storage-row">
          <div className="dc-storage-meta">
            <span>本地数据目录占用</span>
            <span className="numeric">
              <strong>{invData ? formatStorageGB(invData.size_bytes) : "—"}</strong>
              {" / "}
              {Math.round(softLimit / 1e9)} GB 软上限（{storagePct.toFixed(1)}%）
            </span>
          </div>
          <div className={"dc-bar-track" + (storagePct >= 80 ? " is-warn" : "")} aria-hidden="true">
            <i style={{width: `${Math.max(storagePct, invData?.size_bytes ? 0.6 : 0)}%`}}/>
          </div>
        </div>
      </article>

      <QuotaCard/>
    </section>

    <section className="dc-workbench" aria-label="缓存清单与更新记录工作区">
      <div className="dc-tab-bar">
        <div className="dc-tabs" role="tablist" aria-label="控制台主视图">
          <button type="button" role="tab" aria-selected={tab === "inventory"} onClick={() => setTab("inventory")}>
            缓存清单 <span className="dc-tab-count numeric">{cachedTotal}</span>
          </button>
          <button type="button" role="tab" aria-selected={tab === "records"} onClick={() => setTab("records")}>
            {recActiveBadge > 0 && <span className="dc-live-dot" aria-hidden="true"/>}
            更新记录 <span className="dc-tab-count numeric">{recTotalBadge}</span>
          </button>
        </div>
        <div className="dc-tab-hint">
          {tab === "inventory"
            ? "点击标的行展开资料覆盖矩阵，点击「记录」直达该标的历史更新"
            : "支持按股票/ETF 代码检索（含批量任务子项命中）；删除仅清除日志，不删缓存与额度"}
        </div>
      </div>

      {tab === "inventory" ? <>
        <div className="dc-toolbar">
          <div className="dc-toolbar-left">
            <div className="segmented" role="group" aria-label="标的类别">
              {([
                ["cached", "全部已缓存"],
                ["stock", "股票"],
                ["etf", "ETF"],
                ["catalog", "仅有目录"],
              ] as const).map(([key, label]) => <button key={key} type="button" aria-pressed={invScope === key}
                onClick={() => { setInvScope(key); if (key === "catalog") setInvPendingOnly(false); setInvLimit(50); }}>
                {label}
              </button>)}
            </div>
            <button type="button" className="dc-filter-pill"
              disabled={invScope === "catalog"}
              aria-pressed={invScope !== "catalog" && invPendingOnly}
              onClick={() => { setInvPendingOnly(v => !v); setInvLimit(50); }}>
              <i className="dc-pill-dot warn" aria-hidden="true"/>仅看待处理 <span className="numeric">{invData?.pending ?? 0}</span>
            </button>
          </div>
          <div className="dc-toolbar-right">
            <label className="dc-search-box">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/></svg>
              <input
                ref={invSearchRef}
                type="search"
                aria-label="搜索缓存"
                placeholder="搜索代码或简称 ( / )"
                value={invQuery}
                onChange={e => { setInvQuery(e.target.value); setInvLimit(50); }}
              />
              {invQuery && <button type="button" className="dc-search-clear" aria-label="清空搜索"
                onClick={() => { setInvQuery(""); invSearchRef.current?.focus(); }}>×</button>}
            </label>
          </div>
        </div>

        <ReadState result={invResult}/>

        <div className="dc-table-wrap">
          <table className="dc-table" aria-label="本地缓存清单">
            <thead>
              <tr>
                <th className="text-left" style={{width: "24%"}}>标的</th>
                <th className="text-left" style={{width: "19%"}}>日行情区间</th>
                <th className="text-left" style={{width: "23%"}}>已缓存资料</th>
                <th className="text-left" style={{width: "12%"}}>最近入库（北京）</th>
                <th className="text-left" style={{width: "10%"}}>状态 / 缺口</th>
                <th style={{width: "12%"}}>操作</th>
              </tr>
            </thead>
            <tbody>
              {visibleInvItems.slice(0, invLimit).map(item => {
                const open = invExpanded === item.sid;
                const hasCoverage = Object.keys(item.coverage).length > 0;
                const priceSpan = item.coverage.price;
                const chips = coverageChips(item);
                return <Fragment key={item.sid}>
                  <tr className={"dc-main-row" + (open ? " is-expanded" : "")}>
                    <td className="text-left">
                      <button type="button" className="dc-sec-btn" aria-expanded={open}
                        onClick={() => setInvExpanded(open ? null : item.sid)}>
                        <span className="dc-caret" aria-hidden="true">▸</span>
                        <span className="dc-sec-main">
                          <span className="dc-sec-top">
                            <strong>{highlightText(item.name ?? item.sid, invQuery)}</strong>
                            <span className={"dc-kind-tag" + (item.kind === "etf" ? " is-etf" : "")}>
                              {item.kind === "etf" ? "ETF" : "个股"}
                            </span>
                          </span>
                          <span className="dc-sec-code numeric">{highlightText(item.sid, invQuery)}</span>
                        </span>
                      </button>
                    </td>
                    <td className="text-left numeric">
                      {priceSpan ? priceSpan.join(" — ") : <span className="dc-meta">—</span>}
                    </td>
                    <td className="text-left">
                      {!chips.length
                        ? <span className="dc-meta">尚未下载资料</span>
                        : <div className="dc-parts-chips">
                          {chips.map(c => <span key={c.label} className={"dc-part-chip" + (c.warn ? " is-warn" : "")}>{c.label}</span>)}
                        </div>}
                    </td>
                    <td className="text-left numeric">{beijingStamp(item.last_saved)}</td>
                    <td className="text-left">
                      {!hasCoverage
                        ? <span className="dc-status-badge tone-muted"><i aria-hidden="true"/>仅有目录</span>
                        : item.gaps.length
                          ? <button type="button" className="dc-status-badge tone-warn"
                            aria-haspopup="dialog"
                            onClick={() => setGapsSid(item.sid)}>
                            <i aria-hidden="true"/>待补 {item.gaps.length} 项 ›
                          </button>
                          : <span className="dc-status-badge tone-ok"><i aria-hidden="true"/>已齐备</span>}
                    </td>
                    <td>
                      {item.can_update ? <div className="dc-row-ops">
                        <button type="button" className={"dc-op-btn" + (hasCoverage ? "" : " is-primary")}
                          disabled={sending}
                          onClick={() => triggerSingleUpdate(item)}>
                          {hasCoverage ? "更新" : "下载"}
                        </button>
                        <button type="button" className="dc-op-btn" disabled={sending}
                          onClick={() => setPlan({item, history: true})}>补缺</button>
                        {hasCoverage && <button type="button" className="dc-op-btn is-ghost"
                          title={`在更新记录中按代码 ${item.sid} 检索`}
                          onClick={() => jumpToRecords(item.sid)}>记录</button>}
                      </div> : <span className="dc-meta">—</span>}
                    </td>
                  </tr>
                  {open && <tr className="dc-expand-row">
                    <td colSpan={6}>
                      <ExpandedCoverage
                        item={item}
                        years={years}
                        jumpRecords={jumpToRecords}
                        openSecurity={openSecurity}
                        onDownload={triggerSingleUpdate}
                        busy={sending}
                      />
                    </td>
                  </tr>}
                </Fragment>;
              })}
            </tbody>
          </table>
        </div>

        {invData && !visibleInvItems.length && <div className="dc-empty">
          <strong>暂无匹配标的</strong>
          <p className="dc-meta">
            {invScope === "catalog"
              ? "尚未同步目录或没有匹配的未下载标的"
              : cachedTotal === 0
                ? "当前尚无已缓存标的，可点上方「更新目录」或在「标的查询 / 行情总览」首次下载"
                : "可尝试清空搜索词或切换类别筛选"}
          </p>
          <div className="dc-row-ops">
            {(invQuery || invPendingOnly || invScope !== "cached") &&
              <button type="button" className="outline-button" onClick={() => {
                setInvQuery(""); setInvPendingOnly(false); setInvScope("cached");
              }}>清除筛选</button>}
            {invScope !== "catalog" && cachedTotal === 0 && invData.catalog_only > 0 &&
              <button type="button" className="outline-button" onClick={() => {
                setInvScope("catalog"); setInvPendingOnly(false);
              }}>查看仅有目录（{invData.catalog_only.toLocaleString("zh-CN")} 只）</button>}
          </div>
        </div>}

        {visibleInvItems.length > invLimit && <div className="dc-load-more">
          <button type="button" className="outline-button" onClick={() => setInvLimit(n => n + 50)}>
            显示更多（剩余 {visibleInvItems.length - invLimit} 只）
          </button>
        </div>}

        <div className="dc-table-foot">
          <span className="numeric">
            {invScope === "catalog"
              ? `显示 ${Math.min(invLimit, visibleInvItems.length)} / ${visibleInvItems.length} 只仅有目录标的`
              : `显示 ${Math.min(invLimit, visibleInvItems.length)} / ${visibleInvItems.length} 只已缓存标的`}
          </span>
          <span>数据目录只读盘点 · 点击行展开分项覆盖详情</span>
        </div>
      </> : <ConsoleRecords
        query={recQuery}
        setQuery={setRecQuery}
        searchInputRef={recSearchRef}
        onMetaChange={onRecMetaChange}
        onDeleted={() => setConsoleRev(n => n + 1)}
      />}
    </section>

    <Notes>
      <h3>数据控制台口径与边界说明</h3>
      <dl>
        <dt>统一年限</dt>
        <dd>3 / 5 / 10 年为全站四页共用历史覆盖窗口；实际起点不早于标的上市日、成立日或交易所开市日，起点之前不报缺。</dd>
        <dt>麦蕊额度</dt>
        <dd>新库默认从 0 自动记账，按北京时间跨自然日归零。界面仅展示证书别名、账号和计数，绝不展示密钥。如存在账外使用，可通过行内「校准」修正偏移量，本机实发记录仍完整保留。</dd>
        <dt>更新与重试</dt>
        <dd>日常更新优先补近期缺日，历史补缺与批量更新均先预览涉及标的数、预计麦蕊次数与余量再确认（预览计 0 次）。明确失败不锁当天，手动重试绕过失败缓存并仅续未完成项。</dd>
        <dt>检索与删除</dt>
        <dd>更新记录支持按股票/ETF 代码、简称、任务号与原因检索，批量任务会自动匹配子分项中包含该代码的记录并支持只看命中分项。删除记录仅移除历史日志，绝不删除已缓存的行情/财务数据，也不回滚或修改今日已用额度；排队中/更新中/取消中的任务不可删除。</dd>
      </dl>
    </Notes>

    {gapsItem && <GapsDialog
      item={gapsItem}
      close={() => setGapsSid(null)}
      jumpRecords={jumpToRecords}
      openPreview={item => setPlan({item, history: true})}
    />}

    {plan && <PlanDialog
      item={plan.item}
      history={plan.history}
      years={years}
      close={() => setPlan(null)}
      submitted={() => { setTab("records"); window.scrollTo(0, 0); }}
    />}
  </>;
}
