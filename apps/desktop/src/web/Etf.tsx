import { useEffect, useRef, useState } from "react";
import { api, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { Notes, ReadState } from "./shared";
import { EtfChart } from "./EtfChart";
import {
  EtfHoldersSection, EtfHoldingsSection, EtfProfileSection, EtfTrackingSection,
} from "./EtfSections";
import { fmtNum, fmtPct, fmtShares, fmtYi, shortDate, toNum, tone } from "./lookupView";

const ANCHORS = [
  ["etf-overview", "行情与申赎"],
  ["etf-holdings", "投资组合"],
  ["etf-tracking", "跟踪表现"],
  ["etf-holders", "持有人与公告"],
  ["etf-profile", "基金档案"],
] as const;

export default function Etf({
  security, starred, favReady, onToggleFav, onCachedChange, onOpenFlows, onJumpHolding,
}: {
  security: Model["Security"];
  starred: boolean;
  favReady: boolean;
  onToggleFav: () => void;
  onCachedChange?: (cached: boolean, hasReports: boolean) => void;
  onOpenFlows: (poolId?: number) => void;
  onJumpHolding: (stockSid: string, stockName: string, context: string) => void;
}) {
  const { sid } = security;
  const { revision, run, sending } = useJobs();
  const [activeAnchor, setActiveAnchor] = useState<string>(ANCHORS[0][0]);
  const anchorLockUntilRef = useRef(0);
  const result = useRead("/api/etfs/{sid}", revision, sid);
  const data = result.data;
  const summary = data?.summary;
  const hasReports = Boolean(data && (Object.keys(data.portfolio).length || Object.keys(data.holders).length || data.notices.length));
  const hasAnyContent = Boolean(summary && (summary.cached || hasReports));

  useEffect(() => {
    if (summary) onCachedChange?.(summary.cached, hasReports);
  }, [summary?.cached, hasReports, onCachedChange]);

  useEffect(() => {
    if (!hasAnyContent) return;
    let raf = 0;
    const sync = () => {
      raf = 0;
      if (Date.now() < anchorLockUntilRef.current) return;
      const items = ANCHORS
        .map(([id]) => ({ id: id as string, el: document.getElementById(id) }))
        .filter((x): x is { id: string; el: HTMLElement } => Boolean(x.el));
      if (!items.length) return;
      const cutoff = 92;
      let chosen = items[0].id;
      for (const { id, el } of items) {
        if (el.getBoundingClientRect().top <= cutoff) chosen = id;
      }
      setActiveAnchor(chosen);
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(sync); };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (raf) cancelAnimationFrame(raf);
    };
  }, [hasAnyContent, sid]);

  const latestReportPeriod = data ? Object.keys(data.portfolio).sort().reverse()[0] : undefined;
  const navCurrency = summary?.latest_nav_currency && summary.latest_nav_currency !== "CNY" ? summary.latest_nav_currency : null;

  return (
    <>
      {/* 顶部身份 + 5 格 ETF 行情与规模指标带 */}
      <div className="sq-identity-card">
        <div className="sq-id-head">
          <div className="sq-id-left">
            <h2>{summary?.name ?? security.name}</h2>
            <span className="sq-id-code">{sid}</span>
            <span className="sq-pill accent">沪深ETF</span>
            {(summary?.tracking_index ?? security.tracking_index) && (
              <span className="sq-pill">跟踪 {summary?.tracking_index ?? security.tracking_index}</span>
            )}
            {summary?.pools.map(p => (
              <button key={p.pool_id} type="button" className="sq-pill accent sq-pill-link"
                onClick={() => onOpenFlows(p.pool_id)}
                title={`前往大资金动向查看「${p.name}」`}>
                {p.name} ↗
              </button>
            ))}
            <button type="button" className="sq-fav-btn" disabled={!favReady} aria-pressed={starred} onClick={onToggleFav}>
              <span aria-hidden="true">{starred ? "★ " : "☆ "}</span>{starred ? "取消自选" : "加入自选"}
            </button>
          </div>
          <div className="sq-id-right numeric">
            <span>上市 {(summary?.listed ?? security.listed) ?? "—"}</span>
            {summary?.cached && (summary.staggered ? (
              <span className="sq-stagger-tag">
                盘后错峰：行情 {shortDate(summary.latest_price_date)} · 净值 {shortDate(summary.latest_nav_date)}
                {summary.latest_shares_date && summary.latest_shares_date !== summary.latest_nav_date
                  ? ` · 份额 ${shortDate(summary.latest_shares_date)}` : ""}
              </span>
            ) : summary.latest_price_date ? (
              <span>· 截至 <time>{summary.latest_price_date}</time> 收盘</span>
            ) : null)}
          </div>
        </div>

        <div className="sq-kpi-strip etf-5 numeric">
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>场内收盘（元）</span>
              <span>{shortDate(summary?.latest_price_date)}</span>
            </div>
            <div className="sq-kpi-main">
              <strong className={`sq-kpi-val hero ${summary?.latest_close != null ? tone(summary.latest_change_pct) : ""}`}>
                {fmtNum(summary?.latest_close, 3)}
              </strong>
              {summary?.latest_change_pct != null && (
                <span className={`sq-kpi-delta ${tone(summary.latest_change_pct)}`}>{fmtPct(summary.latest_change_pct)}</span>
              )}
            </div>
            <div className="sq-kpi-sub">
              {summary?.latest_volume_shares != null ? <>量 <b>{fmtShares(summary.latest_volume_shares)}</b></> : (summary?.cached ? "—" : "尚未下载本地数据")}
            </div>
          </div>

          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>单位净值（{navCurrency ?? "元"}）</span>
              {summary?.staggered && <span className="sq-kpi-date-chip">{shortDate(summary.latest_nav_date)}</span>}
            </div>
            <div className="sq-kpi-main"><strong className="sq-kpi-val">{fmtNum(summary?.latest_unit_nav, 4)}</strong></div>
            <div className="sq-kpi-sub">累计净值 <b>{fmtNum(summary?.latest_cumulative_nav, 4)}</b>{navCurrency ? ` ${navCurrency}` : ""}</div>
          </div>

          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>收盘折溢价率</span>
              {summary?.staggered && <span className="sq-kpi-date-chip">{shortDate(summary.latest_nav_date)}</span>}
            </div>
            <div className="sq-kpi-main">
              <strong className={`sq-kpi-val ${tone(summary?.latest_premium_pct)}`}>{fmtPct(summary?.latest_premium_pct)}</strong>
            </div>
            <div className="sq-kpi-sub">同日价净口径 · {summary?.latest_nav_currency === "CNY" || !summary?.latest_nav_currency ? "人民币" : summary.latest_nav_currency}</div>
          </div>

          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>当日成交额</span>
              <span>{summary?.latest_amt_ratio_20 != null ? `20日均 ${toNum(summary.latest_amt_ratio_20)?.toFixed(1)}x` : ""}</span>
            </div>
            <div className="sq-kpi-main"><strong className="sq-kpi-val">{fmtYi(summary?.latest_amount_yuan)}</strong></div>
            <div className="sq-kpi-sub">
              {summary?.latest_ma20_amount_yuan != null ? <>20日均 <b>{fmtYi(summary.latest_ma20_amount_yuan, 1)}</b></> : (summary?.latest_close != null ? `收 ${fmtNum(summary.latest_close, 3)} 元` : "—")}
            </div>
          </div>

          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>规模估算（{summary?.latest_nav_currency === "CNY" || !summary?.latest_nav_currency ? "人民币" : summary.latest_nav_currency}）</span>
              {summary?.staggered && <span className="sq-kpi-date-chip">{shortDate(summary.latest_nav_date)}</span>}
            </div>
            <div className="sq-kpi-main"><strong className="sq-kpi-val">{fmtYi(summary?.latest_assets_yuan, 1)}</strong></div>
            <div className="sq-kpi-sub">
              {summary?.latest_assets_shares != null
                ? <>日终份额 <b>{fmtShares(summary.latest_assets_shares)}</b></>
                : summary?.latest_shares != null
                  ? <>份额（{shortDate(summary.latest_shares_date)}）<b>{fmtShares(summary.latest_shares)}</b></>
                  : <>日终份额 <b>—</b></>}
            </div>
          </div>
        </div>
      </div>

      <ReadState result={result}/>

      {data && summary && !summary.cached && (
        <section className="sq-uncached-card">
          <div className="sq-uncached-head">
            <div>
              <h3>尚未下载「{summary.name}」{hasAnyContent ? "场内行情、份额与净值" : "本地 ETF 资料"}</h3>
              <p>{hasAnyContent
                ? "已保存的资料可在下方直接查看。点击「下载数据」补齐缺项。"
                : "单只 ETF 下载与观察池完全解耦，与「大资金动向」共用同一份日值表，不重复存储。"}</p>
            </div>
            <button type="button" className="sq-primary-btn" disabled={sending}
              onClick={() => run(() => api.update(sid))}>下载数据</button>
          </div>
          <div className="sq-uncached-grid">
            <div className="sq-uncached-box">
              <label><input type="checkbox" checked disabled/>场内行情、日终份额与净值</label>
              <p>自动计算折溢价率、规模估算与可比净申赎。</p>
            </div>
            <div className="sq-uncached-box">
              <label><input type="checkbox" checked disabled/>基金档案（麦蕊 jj/jjgk）</label>
              <p>定期报告 PDF 在下载后按需点击「加载报告」。</p>
            </div>
          </div>
        </section>
      )}

      {data && summary && hasAnyContent && (
        <>
          <nav className="sq-anchor-nav" aria-label="页内研报板块定位">
            <div className="sq-anchor-links">
              {ANCHORS.map(([id, label]) => (
                <a key={id} href={`#${id}`} className={activeAnchor === id ? "active" : ""}
                  onClick={e => {
                    e.preventDefault();
                    anchorLockUntilRef.current = Date.now() + 950;
                    setActiveAnchor(id);
                    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
                  }}>{label}</a>
              ))}
            </div>
            <div className="sq-anchor-meta numeric">
              {hasReports ? `单页纵览 · 定期报告已载${latestReportPeriod ? `（截至 ${latestReportPeriod}）` : ""}` : "单页纵览 · 定期报告未加载（仅日值可用）"}
            </div>
          </nav>

          <div className="sq-report-flow">
            <EtfChart sid={sid} rows={data.rows} totals={data.totals} summary={summary}/>
            <EtfHoldingsSection
              portfolio={data.portfolio}
              holdingSids={summary.holding_sids}
              onLoadReports={() => run(() => api.reports(sid))}
              sending={sending}
              onJumpHolding={onJumpHolding}
            />
            <EtfTrackingSection perfRanges={data.perf_ranges}/>
            <EtfHoldersSection
              institution={data.institution}
              holders={data.holders}
              notices={data.notices}
              noticeCategories={summary.notice_categories}
              onLoadReports={() => run(() => api.reports(sid))}
              sending={sending}
            />
            <EtfProfileSection sid={sid} profile={data.profile} summary={summary}/>
          </div>
        </>
      )}

      <Notes>
        <h3>标的查询 · 单只 ETF 口径说明</h3>
        <dl>
          <dt>共源日值</dt><dd>与「大资金动向」共用同一份日值表；沪深挂牌 ETF 币种缺失时默认人民币。</dd>
          <dt>错峰发布</dt><dd>盘后场内行情早于日终份额与净值到账时，顶部按各自最新有效日期独立标注，不清空前一日有效份额与申赎。</dd>
          <dt>定期报告</dt><dd>仅在点击「加载报告」后才请求交易所公告并解析 PDF，持有人结构已按报告口径归并联接基金。</dd>
          <dt>跟踪表现</dt><dd>按相邻同币种单位净值估算，折算与每份分红在生效日计入；缺同区间同币种基准时对应项留空。</dd>
        </dl>
      </Notes>
    </>
  );
}
