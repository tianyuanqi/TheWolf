import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { usePageVisible } from "../Workspace";
import { api, message, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { ReadState } from "./shared";
import { DeleteRecordsDialog, StatusBadge } from "./ConsoleDialogs";
import {
  beijingStamp, durationText, formatScope, formatSource,
  highlightText, isActiveStatus, isAttentionStatus,
} from "./consoleView";

type Rec = Model["UpdateRecord"];
type StatusFilter = "all" | "active" | "attention" | "succeeded" | "no_change" | "not_published" | "cancelled";
type SubMode = "hit" | "all" | "attention";

function mergeLive(rec: Rec, current?: Model["Receipt"]): Rec {
  if (!current || current.job_id !== rec.job_id) return rec;
  return {
    ...rec,
    status: current.status,
    completed: current.completed,
    total: current.total,
    sent_requests: current.sent_requests,
    reason: current.reason,
    retryable: current.retryable,
    updated_at: current.updated_at,
  };
}

function RecordSubItems({rec, query}: {rec: Rec; query: string}) {
  const detailKey = `${rec.status}:${rec.completed}:${rec.sent_requests}:${rec.updated_at}`;
  const detail = useRead("/api/updates/{job_id}/details", detailKey, rec.job_id);
  const q = query.trim();
  const qLower = q.toLowerCase();
  const matchedSet = useMemo(() => new Set(rec.matched_targets ?? []), [rec.matched_targets]);

  const rows = detail.data ?? [];
  const isHitRow = (row: Model["JobDetail"]) => {
    if (!qLower) return false;
    if (matchedSet.has(row.target)) return true;
    const [partName, srcName] = formatSource(row.kind);
    return `${row.target} ${row.target_name ?? ""} ${row.kind} ${partName} ${srcName} ${row.reason ?? ""}`.toLowerCase().includes(qLower);
  };

  const hitRows = useMemo(() => (qLower ? rows.filter(isHitRow) : []), [rows, qLower, matchedSet]);
  const attnRows = useMemo(
    () => rows.filter(r => isAttentionStatus(r.status) || r.status === "not_published"),
    [rows],
  );
  const hasHitFilter = Boolean(qLower && hitRows.length > 0 && hitRows.length < rows.length);
  const [mode, setMode] = useState<SubMode>(hasHitFilter ? "hit" : "all");

  useEffect(() => {
    setMode(hasHitFilter ? "hit" : "all");
  }, [qLower, hasHitFilter]);

  const shown = mode === "hit" && hasHitFilter ? hitRows : mode === "attention" ? attnRows : rows;

  return <div className="dc-expand-box">
    <div className="dc-sub-bar">
      <div className="dc-sub-meta numeric">
        <span>任务 <strong>#{rec.job_id}</strong></span>
        <span>发起 <strong>{beijingStamp(rec.created_at)}</strong></span>
        <span>耗时 <strong>{durationText(rec.created_at, rec.updated_at, isActiveStatus(rec.status))}</strong></span>
        <span>证书 <strong>{rec.cert_aliases.length ? rec.cert_aliases.join(" / ") : "非麦蕊 / 零耗额"}</strong></span>
        <span>预计 / 实发 <strong>{rec.estimated_requests} / {rec.sent_requests} 次</strong></span>
      </div>
      {rows.length > 0 && <div className="dc-mini-seg" role="group" aria-label="子分项筛选">
        {hasHitFilter && <button type="button" aria-pressed={mode === "hit"} onClick={() => setMode("hit")}>
          仅命中 ({hitRows.length})
        </button>}
        <button type="button" aria-pressed={mode === "all"} onClick={() => setMode("all")}>
          全部分项 ({rows.length})
        </button>
        {attnRows.length > 0 && <button type="button" aria-pressed={mode === "attention"} onClick={() => setMode("attention")}>
          仅异常/未发布 ({attnRows.length})
        </button>}
      </div>}
    </div>
    <ReadState result={detail}/>
    {detail.data && !rows.length && <p className="dc-meta">该任务暂无分项执行明细（排队未开始或本地已齐备零请求）。</p>}
    {rows.length > 0 && <div className="dc-sub-table-wrap">
      <table className="dc-sub-table" aria-label={`任务 #${rec.job_id} 分项明细`}>
        <thead>
          <tr>
            <th>标的</th>
            <th>资料项 / 来源</th>
            <th>请求范围</th>
            <th>状态</th>
            <th>说明 / 原因</th>
            <th className="num">麦蕊 / 证书</th>
          </tr>
        </thead>
        <tbody>
          {shown.map(row => {
            const [partName, srcName] = formatSource(row.kind);
            const hit = isHitRow(row);
            return <tr key={row.job_id} className={hit ? "is-hit-row" : undefined}>
              <td className="numeric">
                <strong>{highlightText(row.target, q)}</strong>
                {row.target_name && <> <span className="dc-meta">{highlightText(row.target_name, q)}</span></>}
              </td>
              <td title={row.kind}>
                {partName}{srcName ? <span className="dc-meta"> · {srcName}</span> : null}
                {row.retry_of != null && <span className="dc-meta"> · 重试 #{row.retry_of}</span>}
              </td>
              <td className="numeric" title={row.scope}>{formatScope(row.scope)}</td>
              <td><StatusBadge status={row.status}/></td>
              <td className={"dc-sub-reason" + (isAttentionStatus(row.status) ? " is-warn" : "")}>
                {highlightText(row.reason || "—", q)}
              </td>
              <td className="num numeric">{row.sent_requests} 次 · {row.cert_alias ?? "—"}</td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>}
  </div>;
}

export function ConsoleRecords({
  query,
  setQuery,
  searchInputRef,
  onMetaChange,
  onDeleted,
}: {
  query: string;
  setQuery: (next: string) => void;
  searchInputRef: React.RefObject<HTMLInputElement | null>;
  onMetaChange: (meta: {total: number; active: number}) => void;
  onDeleted: () => void;
}) {
  const {revision, current, sending, run, notify, dismiss} = useJobs();
  const pageVisible = usePageVisible();
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set());
  const [selected, setSelected] = useState<Set<number>>(() => new Set());
  const [confirmRowId, setConfirmRowId] = useState<number | null>(null);
  const [deleteModal, setDeleteModal] = useState<{ids: number[]; label: string} | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const cleanupRef = useRef<HTMLDetailsElement>(null);

  const trimmed = query.trim();
  const allResult = useRead("/api/updates", revision, undefined, undefined, {keepPrevious: true});
  const searchResult = useRead(
    "/api/updates",
    revision,
    undefined,
    {q: trimmed},
    {keepPrevious: true, enabled: trimmed.length > 0},
  );
  const activeResult = trimmed ? searchResult : allResult;

  const allRecords = useMemo(
    () => (allResult.data ?? []).map(r => mergeLive(r, current)),
    [allResult.data, current],
  );
  const searchedRecords = useMemo(
    () => (activeResult.data ?? []).map(r => mergeLive(r, current)),
    [activeResult.data, current],
  );

  const hasRunning = allRecords.some(r => isActiveStatus(r.status));
  useEffect(() => {
    if (!allResult.data) return;
    onMetaChange({total: allRecords.length, active: allRecords.filter(r => isActiveStatus(r.status)).length});
  }, [allResult.data, allRecords, onMetaChange]);

  useEffect(() => {
    if (!hasRunning || !pageVisible) return;
    const timer = setTimeout(() => {
      allResult.reload();
      if (trimmed) searchResult.reload();
    }, 1500);
    return () => clearTimeout(timer);
  }, [hasRunning, pageVisible, allResult.data, trimmed]);

  // 搜索具体股票代码时自动展开首条命中的批量/多标的记录，方便直接查看命中分项。
  useEffect(() => {
    if (trimmed.length < 4 || !searchResult.data) return;
    const hitBatch = searchResult.data.find(r => (r.matched_targets?.length ?? 0) > 0 && r.targets.length > 1);
    if (hitBatch) {
      setExpanded(prev => prev.has(hitBatch.job_id) ? prev : new Set(prev).add(hitBatch.job_id));
    }
  }, [trimmed, searchResult.data]);

  // 移除已不存在或变为进行中的勾选。
  useEffect(() => {
    const deletable = new Set(allRecords.filter(r => !isActiveStatus(r.status)).map(r => r.job_id));
    setSelected(prev => {
      const next = new Set([...prev].filter(id => deletable.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [allRecords]);

  // 点击外部或按 Esc 关闭清理浮层 / 行内删除确认。
  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (cleanupRef.current?.open && !cleanupRef.current.contains(e.target as Node)) {
        cleanupRef.current.open = false;
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (cleanupRef.current) cleanupRef.current.open = false;
        setConfirmRowId(null);
      }
    };
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const visible = useMemo(() => searchedRecords.filter(rec => {
    if (statusFilter === "all") return true;
    if (statusFilter === "active") return isActiveStatus(rec.status);
    if (statusFilter === "attention") return isAttentionStatus(rec.status);
    return rec.status === statusFilter;
  }), [searchedRecords, statusFilter]);

  const activeCount = useMemo(() => allRecords.filter(r => isActiveStatus(r.status)).length, [allRecords]);
  const attentionCount = useMemo(() => allRecords.filter(r => isAttentionStatus(r.status)).length, [allRecords]);
  useEffect(() => {
    if (statusFilter === "active" && activeCount === 0) setStatusFilter("all");
  }, [statusFilter, activeCount]);
  const batchHitCount = useMemo(
    () => (trimmed ? visible.filter(r => (r.matched_targets?.length ?? 0) > 0 && r.targets.length > 1).length : 0),
    [trimmed, visible],
  );

  const visibleDeletable = useMemo(() => visible.filter(r => !isActiveStatus(r.status)), [visible]);
  const allChecked = visibleDeletable.length > 0 && visibleDeletable.every(r => selected.has(r.job_id));
  const someChecked = visibleDeletable.some(r => selected.has(r.job_id));
  const selectAllRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = !allChecked && someChecked;
  }, [allChecked, someChecked]);

  const cleanupPresets = useMemo(() => {
    const noChangeIds = allRecords.filter(r => r.status === "no_change").map(r => r.job_id);
    const cancelledIds = allRecords.filter(r => r.status === "cancelled").map(r => r.job_id);
    const doneIds = allRecords.filter(r => r.status === "succeeded" || r.status === "no_change").map(r => r.job_id);
    const visibleIds = visibleDeletable.map(r => r.job_id);
    return [
      {key: "no_change", label: "清理「无新增」记录", ids: noChangeIds},
      {key: "cancelled", label: "清理「已取消」记录", ids: cancelledIds},
      {key: "done", label: "清理全部「已完成（已补入/无新增）」", ids: doneIds},
      {
        key: "visible",
        label: trimmed || statusFilter !== "all" ? "清理当前筛选出的已结束记录" : "清理全部已结束记录",
        ids: visibleIds,
      },
    ];
  }, [allRecords, visibleDeletable, trimmed, statusFilter]);

  async function doDelete(ids: number[], single = false) {
    if (!ids.length || deleting) return;
    setDeleting(true);
    setDeleteError("");
    try {
      const res = single && ids.length === 1
        ? await api.deleteRecord(ids[0])
        : await api.deleteRecords(ids);
      const removed = new Set(res.deleted_ids);
      if (current && removed.has(current.job_id)) dismiss();
      setSelected(prev => new Set([...prev].filter(id => !removed.has(id))));
      setExpanded(prev => new Set([...prev].filter(id => !removed.has(id))));
      setConfirmRowId(null);
      setDeleteModal(null);
      allResult.reload();
      if (trimmed) searchResult.reload();
      onDeleted();
      const skipped = res.skipped_active_ids?.length ?? 0;
      notify(skipped
        ? `已删除 ${res.deleted_ids.length} 条更新日志，另有 ${skipped} 条进行中任务受保护未删除`
        : `已删除 ${res.deleted_ids.length} 条更新日志（本地缓存与额度未受影响）`);
    } catch (e) {
      const msg = message(e);
      setDeleteError(msg);
      if (single) notify(msg);
    } finally {
      setDeleting(false);
    }
  }

  function toggleExpand(jobId: number) {
    setExpanded(prev => {
      const next = new Set(prev);
      if (next.has(jobId)) next.delete(jobId); else next.add(jobId);
      return next;
    });
  }

  function renderTargetCell(rec: Rec) {
    const sids = rec.targets;
    const matched = rec.matched_targets ?? [];
    const names = rec.target_names ?? {};
    let chips;
    if (trimmed && matched.length > 0 && sids.length > 1) {
      chips = <>
        {matched.slice(0, 3).map(code => <span className="dc-code-chip is-hit numeric" key={code}>
          命中 {code}{names[code] ? ` ${names[code]}` : ""}
        </span>)}
        {matched.length > 3 && <span className="dc-code-chip is-hit numeric">+{matched.length - 3}</span>}
      </>;
    } else if (sids.length === 1) {
      const code = sids[0];
      chips = <span className={"dc-code-chip numeric" + (matched.includes(code) ? " is-hit" : "")}>
        {highlightText(code, trimmed)}
      </span>;
    } else if (sids.length > 1) {
      chips = <>
        {sids.slice(0, 3).map(code => <span className="dc-code-chip numeric" key={code}>{code}</span>)}
        {sids.length > 3 && <span className="dc-code-chip numeric">等 {sids.length} 只</span>}
      </>;
    } else {
      chips = <span className="dc-code-chip">{highlightText(rec.target, trimmed)}</span>;
    }
    return <div className="dc-target-cell">
      <div className="dc-target-title">{highlightText(rec.title, trimmed)}</div>
      <div className="dc-target-chips">{chips}</div>
    </div>;
  }

  return <>
    <div className="dc-toolbar">
      <div className="dc-toolbar-left">
        <label className="dc-search-box dc-rec-search">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/></svg>
          <input
            ref={searchInputRef}
            type="search"
            aria-label="搜索更新记录"
            placeholder="搜索代码 / 简称 / 任务号 / 原因（如 000012、510300）"
            value={query}
            onChange={e => { setQuery(e.target.value); setConfirmRowId(null); }}
          />
          {query && <button type="button" className="dc-search-clear" aria-label="清空记录搜索"
            onClick={() => { setQuery(""); searchInputRef.current?.focus(); }}>×</button>}
        </label>

        <div className="dc-status-chips" role="group" aria-label="按状态筛选更新记录">
          <button type="button" data-rec-status="all" aria-pressed={statusFilter === "all"} onClick={() => setStatusFilter("all")}>全部</button>
          {activeCount > 0 && <button type="button" data-rec-status="active" aria-pressed={statusFilter === "active"} onClick={() => setStatusFilter("active")}>
            进行中 <span className="numeric">{activeCount}</span>
          </button>}
          <button type="button" data-rec-status="attention" aria-pressed={statusFilter === "attention"} onClick={() => setStatusFilter("attention")}>
            需关注 <span className="numeric">{attentionCount}</span>
          </button>
          <button type="button" data-rec-status="succeeded" aria-pressed={statusFilter === "succeeded"} onClick={() => setStatusFilter("succeeded")}>已补入</button>
          <button type="button" data-rec-status="no_change" aria-pressed={statusFilter === "no_change"} onClick={() => setStatusFilter("no_change")}>无新增</button>
          <button type="button" data-rec-status="not_published" aria-pressed={statusFilter === "not_published"} onClick={() => setStatusFilter("not_published")}>尚未发布</button>
          <button type="button" data-rec-status="cancelled" aria-pressed={statusFilter === "cancelled"} onClick={() => setStatusFilter("cancelled")}>已取消</button>
        </div>
      </div>

      <div className="dc-toolbar-right">
        <details className="dc-popover" ref={cleanupRef}>
          <summary title="按状态批量清理已结束的更新日志">清理记录 ▾</summary>
          <div className="dc-popover-panel dc-cleanup-panel">
            <div className="dc-popover-head">
              <span>批量清理更新日志</span>
              <button type="button" onClick={() => { if (cleanupRef.current) cleanupRef.current.open = false; }}>收起</button>
            </div>
            <p className="dc-popover-hint">仅移除已结束的任务日志，不会删除本地已缓存数据，也不会改动今日麦蕊额度。</p>
            <div className="dc-cleanup-list">
              {cleanupPresets.map(p => <button key={p.key} type="button" className="dc-cleanup-item"
                disabled={!p.ids.length}
                onClick={() => {
                  if (cleanupRef.current) cleanupRef.current.open = false;
                  setDeleteError("");
                  setDeleteModal({ids: p.ids, label: p.label});
                }}>
                <span>{p.label}</span>
                <small className="numeric">{p.ids.length} 条</small>
              </button>)}
            </div>
          </div>
        </details>
      </div>
    </div>

    {selected.size > 0 && <div className="dc-batch-bar">
      <div className="dc-batch-left">
        <strong>已选择 <span className="numeric">{selected.size}</span> 条更新记录</strong>
        <span className="dc-meta">删除仅清除更新日志，本地缓存数据与今日已用额度均保持不变</span>
      </div>
      <div className="dc-batch-actions">
        <button type="button" className="outline-button" onClick={() => setSelected(new Set())}>取消选择</button>
        <button type="button" className="dc-warn-btn" onClick={() => {
          setDeleteError("");
          setDeleteModal({ids: [...selected], label: "勾选的更新记录"});
        }}>批量删除所选</button>
      </div>
    </div>}

    {trimmed && <div className="dc-search-banner">
      <span>
        按关键词 <strong>“{trimmed}”</strong> 匹配到 <strong>{visible.length}</strong> 条更新记录
        {batchHitCount > 0 && <>（含 <strong>{batchHitCount}</strong> 条批量/组合任务内命中的子分项，展开后默认只看命中项）</>}
      </span>
      <button type="button" className="dc-text-btn" onClick={() => { setQuery(""); searchInputRef.current?.focus(); }}>清空搜索</button>
    </div>}

    <ReadState result={activeResult}/>

    <div className="dc-table-wrap">
      <table className="dc-table" aria-label="更新记录列表">
        <thead>
          <tr>
            <th className="dc-col-check">
              <input
                ref={selectAllRef}
                type="checkbox"
                aria-label="全选当前可见的可删除记录"
                disabled={!visibleDeletable.length}
                checked={allChecked}
                onChange={e => {
                  if (e.target.checked) {
                    setSelected(prev => new Set([...prev, ...visibleDeletable.map(r => r.job_id)]));
                  } else {
                    const visIds = new Set(visibleDeletable.map(r => r.job_id));
                    setSelected(prev => new Set([...prev].filter(id => !visIds.has(id))));
                  }
                }}
              />
            </th>
            <th className="text-left" style={{width: "15%"}}>任务 / 时间（北京）</th>
            <th className="text-left" style={{width: "24%"}}>更新对象</th>
            <th className="text-left" style={{width: "11%"}}>状态</th>
            <th className="text-left" style={{width: "14%"}}>进度 / 麦蕊</th>
            <th className="text-left" style={{width: "21%"}}>摘要 / 原因</th>
            <th style={{width: "15%"}}>操作</th>
          </tr>
        </thead>
        <tbody>
          {visible.map(rec => {
            const active = isActiveStatus(rec.status);
            const open = expanded.has(rec.job_id);
            const checked = selected.has(rec.job_id);
            const confirming = confirmRowId === rec.job_id && !active;
            const pct = rec.total > 0 ? Math.min(100, Math.round(rec.completed / rec.total * 100)) : 0;
            const warnProg = isAttentionStatus(rec.status);
            return <Fragment key={rec.job_id}>
              <tr className={"dc-main-row" + (open ? " is-expanded" : "") + (checked ? " is-selected" : "")} data-record-id={rec.job_id}>
                <td className="dc-col-check">
                  <input
                    type="checkbox"
                    aria-label={`选择任务 #${rec.job_id}`}
                    disabled={active}
                    title={active ? "进行中任务不可选中删除" : undefined}
                    checked={checked}
                    onChange={e => {
                      setSelected(prev => {
                        const next = new Set(prev);
                        if (e.target.checked) next.add(rec.job_id); else next.delete(rec.job_id);
                        return next;
                      });
                    }}
                  />
                </td>
                <td className="text-left">
                  <button type="button" className="dc-job-id-btn" aria-expanded={open} onClick={() => toggleExpand(rec.job_id)}>
                    <span className="dc-caret" aria-hidden="true">▸</span>
                    <span className="dc-job-id-stack numeric">
                      <strong>{highlightText(`#${rec.job_id}`, trimmed)}</strong>
                      <small>{beijingStamp(rec.created_at)}</small>
                    </span>
                  </button>
                </td>
                <td className="text-left">{renderTargetCell(rec)}</td>
                <td className="text-left"><StatusBadge status={rec.status}/></td>
                <td className="text-left">
                  <div className="dc-prog-cell numeric">
                    <div className="dc-prog-top">
                      <strong>{rec.completed}/{rec.total} 项</strong>
                      <span>麦蕊 {rec.sent_requests} 次</span>
                    </div>
                    <div className={"dc-prog-bar" + (warnProg ? " is-warn" : "")} aria-hidden="true">
                      <i style={{width: `${pct}%`}}/>
                    </div>
                  </div>
                </td>
                <td className={"text-left dc-reason-cell" + (warnProg ? " is-warn" : "")} title={rec.reason ?? undefined}>
                  {highlightText(rec.reason || "—", trimmed)}
                </td>
                <td>
                  <div className="dc-row-ops">
                    {confirming ? <>
                      <button type="button" className="dc-op-btn is-del-confirm" disabled={deleting}
                        onClick={() => doDelete([rec.job_id], true)}>确认删除</button>
                      <button type="button" className="dc-op-btn is-ghost" disabled={deleting}
                        onClick={() => setConfirmRowId(null)}>取消</button>
                    </> : <>
                      {(rec.status === "queued" || rec.status === "running") &&
                        <button type="button" className="dc-op-btn" disabled={sending}
                          onClick={() => run(() => api.cancel(rec.job_id))}>取消</button>}
                      {rec.retryable && !active &&
                        <button type="button" className="dc-op-btn is-primary" disabled={sending}
                          onClick={() => run(() => api.retry(rec.job_id))}>重试</button>}
                      <button type="button" className="dc-op-btn is-ghost" aria-expanded={open}
                        onClick={() => toggleExpand(rec.job_id)}>{open ? "收起" : "明细"}</button>
                      <button type="button" className="dc-op-btn is-ghost is-del"
                        disabled={active || deleting}
                        title={active ? "排队中或运行中的任务请先取消后再删除" : "仅删除此条更新日志，不删本地缓存与额度"}
                        onClick={() => setConfirmRowId(rec.job_id)}>删除</button>
                    </>}
                  </div>
                </td>
              </tr>
              {open && <tr className="dc-expand-row">
                <td colSpan={7}><RecordSubItems rec={rec} query={trimmed}/></td>
              </tr>}
            </Fragment>;
          })}
        </tbody>
      </table>
    </div>

    {activeResult.data && !visible.length && <div className="dc-empty">
      <strong>{allRecords.length ? "没有匹配的更新记录" : "暂无更新记录"}</strong>
      <p className="dc-meta">
        {allRecords.length
          ? "试试输入 6 位股票/ETF 代码、简称或任务号，或切换状态筛选"
          : "发起首次目录同步、下载或更新后，记录会按发起时间倒序显示在此"}
      </p>
      {(trimmed || statusFilter !== "all") && <button type="button" className="outline-button" onClick={() => {
        setQuery("");
        setStatusFilter("all");
      }}>重置筛选</button>}
    </div>}

    <div className="dc-table-foot">
      <span className="numeric">显示 {visible.length} / 共 {allRecords.length} 条更新记录</span>
      <span>支持按代码命中批量任务内的对应分项 · 运行中任务不可删除</span>
    </div>

    {deleteModal && <DeleteRecordsDialog
      ids={deleteModal.ids}
      label={deleteModal.label}
      busy={deleting}
      error={deleteError}
      close={() => !deleting && setDeleteModal(null)}
      confirm={() => doDelete(deleteModal.ids, false)}
    />}
  </>;
}
