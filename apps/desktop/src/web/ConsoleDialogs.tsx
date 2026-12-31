import { useEffect, useState } from "react";
import { ActionDialog } from "../Workspace";
import { api, message, type Model } from "./client";
import { useJobs } from "./Jobs";
import { partLabel, statusInfo } from "./consoleView";

export function StatusBadge({status, label}: {status: string; label?: string}) {
  const info = statusInfo(status);
  return <span className={"dc-status-badge tone-" + info.tone}>
    <i aria-hidden="true"/>{label ?? info.label}
  </span>;
}

export function GapsDialog({item, close, jumpRecords, openPreview}: {
  item: Model["Cache"];
  close: () => void;
  jumpRecords: (sid: string) => void;
  openPreview: (item: Model["Cache"]) => void;
}) {
  return <ActionDialog label="待补资料明细" className="dc-dialog" close={close}>
    <div className="dc-dialog-head">
      <div>
        <p className="dc-dialog-eyebrow">{item.name ?? item.sid} · {item.sid}</p>
        <h2>待补资料明细</h2>
      </div>
      <button type="button" className="outline-button" onClick={close}>关闭</button>
    </div>
    <div className="dc-dialog-body">
      {!item.gaps.length
        ? <p className="dc-meta">该标的当前已无已知缺口。</p>
        : <div className="dc-gap-list">
          {item.gaps.map((g, idx) => <div className="dc-gap-card" key={`${g.part}-${idx}`}>
            <div className="dc-gap-card-head">
              <strong>{partLabel(g.part)}</strong>
              <StatusBadge status={g.status}/>
            </div>
            <div className="dc-meta">{g.reason}</div>
            {g.dates.length > 0 && <div className="dc-gap-dates numeric">
              {g.dates.slice(0, 24).map(d => <span className="dc-gap-date-tag" key={d}>{d}</span>)}
              {g.dates.length > 24 && <span className="dc-gap-date-tag">…共 {g.dates.length} 项</span>}
            </div>}
          </div>)}
        </div>}
    </div>
    <div className="dc-dialog-foot">
      <span className="dc-meta">查看缺口仅读本地库 · 补齐时自动按缺口拉取</span>
      <div className="dc-dialog-actions">
        <button type="button" className="outline-button" onClick={() => { close(); jumpRecords(item.sid); }}>查历史记录</button>
        {item.can_update && item.gaps.length > 0 &&
          <button type="button" className="dc-primary-btn" onClick={() => { close(); openPreview(item); }}>补缺预览</button>}
      </div>
    </div>
  </ActionDialog>;
}

export function PlanDialog({item, history, years, close, submitted}: {
  item?: Model["Cache"];
  history: boolean;
  years: number;
  close: () => void;
  submitted: () => void;
}) {
  const {run, sending} = useJobs();
  const [finance, setFinance] = useState(false);
  const [estimate, setEstimate] = useState<Model["Estimate"]>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  const scope = {sid: item?.sid, history, finance};

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    api.preview({sid: item?.sid, history, finance}).then(
      res => { if (live) { setEstimate(res); setLoading(false); } },
      err => { if (live) { setEstimate(undefined); setError(message(err)); setLoading(false); } },
    );
    return () => { live = false; };
  }, [item?.sid, history, finance, attempt]);

  const totalRem = estimate ? estimate.balances.reduce((s, b) => s + b.remaining, 0) : 0;
  const shortfall = estimate != null && estimate.estimated_requests > totalRem;
  const cached = Boolean(item && Object.keys(item.coverage).length > 0);
  const heading = item
    ? `${cached ? (history ? "历史补缺预览" : "单只更新预览") : "首次下载预览"} · ${item.name ?? item.sid} (${item.sid})`
    : (history ? `批量历史补缺（近 ${years} 年）` : "批量日常更新 · 全部已缓存标的");

  return <ActionDialog label="更新预览" className="dc-dialog" close={close}>
    <div className="dc-dialog-head">
      <div>
        <p className="dc-dialog-eyebrow">更新预览（只读估算 · 计 0 次额度）</p>
        <h2>{heading}</h2>
      </div>
      <button type="button" className="outline-button" onClick={close}>关闭</button>
    </div>
    <div className="dc-dialog-body">
      {item?.kind !== "etf" && <label className="dc-plan-option">
        <input type="checkbox" checked={finance} disabled={loading || sending}
          onChange={e => setFinance(e.target.checked)}/>
        <span>
          <strong>同时检查并补齐个股财务四表与近年分红</strong>
          <small>默认仅更新日行情、股本与 ETF 份额/净值；定期报告 PDF 仍在对应页面按需加载。</small>
        </span>
      </label>}

      {error && <div className="dc-callout is-warn" role="alert">
        {error} <button type="button" className="dc-text-btn" onClick={() => setAttempt(n => n + 1)}>重新预览</button>
      </div>}

      {loading && <p className="dc-meta">正在只读测算缺口与预计请求次数…</p>}

      {estimate && !loading && <>
        <div className="dc-est-grid numeric">
          <div className="dc-est-box">
            <span>涉及标的</span>
            <strong>{estimate.count} 只</strong>
            <small>{estimate.first && estimate.last ? `${estimate.first} ~ ${estimate.last}` : (history ? `窗口：近 ${years} 年` : "近期缺日续更")}</small>
          </div>
          <div className={"dc-est-box" + (shortfall ? " is-warn" : "")}>
            <span>预计麦蕊请求</span>
            <strong>{estimate.estimated_requests} 次</strong>
            <small>已齐区间自动跳过</small>
          </div>
          <div className="dc-est-box">
            <span>今日可用总余量</span>
            <strong>{totalRem} 次</strong>
            <small>{estimate.balances.length
              ? estimate.balances.map(b => `${b.alias} 余 ${b.remaining}`).join(" · ")
              : "未配置麦蕊证书"}</small>
          </div>
        </div>
        <div className={"dc-callout" + (shortfall || !estimate.count ? " is-warn" : "")}>
          {!estimate.count
            ? "当前无可更新的已缓存标的。"
            : shortfall
              ? "预计请求超出当前所有证书剩余额度：用尽后麦蕊分项将自动暂停，非麦蕊来源照常执行。"
              : "预览过程完全只读，不扣减任何额度。确认后将按缺口依次执行，可在页头胶囊或更新记录中随时取消。"}
        </div>
      </>}
    </div>
    <div className="dc-dialog-foot">
      <span className="dc-meta">确认后进入单队列顺序执行</span>
      <div className="dc-dialog-actions">
        <button type="button" className="outline-button" onClick={close}>取消</button>
        <button type="button" className="dc-primary-btn"
          disabled={!estimate || !estimate.count || loading || sending}
          onClick={async () => {
            if (!estimate) return;
            const {targets, first, last} = estimate;
            const ok = await run(() => api.execute({...scope, targets, first, last}));
            if (ok) {
              close();
              submitted();
            } else {
              setAttempt(n => n + 1);
            }
          }}>确认更新</button>
      </div>
    </div>
  </ActionDialog>;
}

export function DeleteRecordsDialog({ids, label, busy, error, close, confirm}: {
  ids: number[];
  label: string;
  busy: boolean;
  error: string;
  close: () => void;
  confirm: () => void;
}) {
  return <ActionDialog label="确认删除更新记录" className="dc-dialog dc-dialog-narrow" close={close}>
    <div className="dc-dialog-head">
      <div>
        <p className="dc-dialog-eyebrow">删除更新日志确认</p>
        <h2>确认删除 {ids.length} 条更新记录？</h2>
      </div>
      <button type="button" className="outline-button" onClick={close} disabled={busy}>取消</button>
    </div>
    <div className="dc-dialog-body">
      <p style={{fontSize: 13, color: "var(--text)"}}>
        即将移除：<strong>{label}</strong>（共 <span className="numeric">{ids.length}</span> 条，任务号{" "}
        <span className="numeric">{ids.slice(0, 5).map(id => `#${id}`).join("、")}{ids.length > 5 ? " 等" : ""}</span>）。
      </p>
      <div className="dc-callout">
        <strong>数据安全边界：</strong>删除操作仅移除更新日志与分项记录；<strong>不会删除</strong>本地已缓存的行情/财务/ETF 数据，也<strong>不会改动</strong>今日麦蕊额度统计。进行中的任务受保护不会被删除。
      </div>
      {error && <div className="dc-callout is-warn" role="alert">{error}</div>}
    </div>
    <div className="dc-dialog-foot">
      <span className="dc-meta">不影响已缓存数据与今日额度</span>
      <div className="dc-dialog-actions">
        <button type="button" className="outline-button" onClick={close} disabled={busy}>保留记录</button>
        <button type="button" className="dc-warn-btn" disabled={busy || !ids.length} onClick={confirm}>
          {busy ? "正在删除…" : "确认删除"}
        </button>
      </div>
    </div>
  </ActionDialog>;
}
