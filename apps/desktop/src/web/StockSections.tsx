import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { init } from "echarts/core";
import type { DataZoomComponentOption } from "echarts/components";
import { useDisplay } from "../Workspace";
import type { Model } from "./client";
import { bindChartDateRangeWheel, resolveBound } from "./chartWheel";
import { Link, Sources } from "./shared";
import {
  cssVar, fmtNum, fmtPct, fmtStockShares, fmtYi, periodLabel, shortDate, signPrefix, toNum, tone,
  windowForDates,
} from "./lookupView";

const FIN_DEFS = [
  ["revenue", "营业总收入", true],
  ["parent", "归母净利润", true],
  ["adjusted", "扣非归母净利润", true],
  ["roe", "净资产收益率", false],
  ["eps", "每股收益", false],
  ["cash_per_share", "每股经营现金流", false],
  ["gross_margin", "毛利率", false],
  ["net_margin", "净利率", false],
] as const;

const PEER_METRICS = [
  ["market_value", "总市值", "yi", false, "行情日"],
  ["operating_income_total", "营收", "yi", false, "报告期"],
  ["parent_holder_net_profit", "归母", "yi", true, "报告期"],
  ["change_rate_5_days", "5日涨跌", "pct", true, "行情日"],
  ["index_weighted_avg_roe", "净资产收益率", "pct", true, "报告期"],
  ["pe_ttm", "PE", "x", false, "行情日"],
] as const;

const RAW_DIV_LABELS: Record<string, string> = {
  send: "派现", give: "送股", change: "转增", cdate: "除权日",
  edate: "股权登记日", hdate: "红股上市日", line: "进度", djr: "登记日", djdate: "登记日",
};

function escHtml(input: string): string {
  return input.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

// ---------- 1. 经营分析（F10 辅源） ----------
export function StockBusinessCard({
  supplements, onFetch, sending,
}: {
  supplements: Model["Supplements"]; onFetch: () => void; sending: boolean;
}) {
  const periods = useMemo(() => Object.keys(supplements.business).sort().reverse(), [supplements.business]);
  const [period, setPeriod] = useState("");
  const [dim, setDim] = useState<"product" | "industry" | "region">("product");
  const activePeriod = supplements.business[period] ? period : periods[0];

  if (!activePeriod) {
    return (
      <section id="sec-business" data-anchor-sec className="sq-card">
        <div className="sq-card-head"><h3>经营分析</h3><span className="sq-meta">辅源 F10</span></div>
        <div className="sq-empty-inline">
          <strong>尚未获取经营分析</strong>
          <span>缺失不影响日线与估值，可随时按需补充</span>
          <button type="button" className="outline-button" disabled={sending} onClick={onFetch}
            style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>按需获取经营分析</button>
        </div>
      </section>
    );
  }

  const group = supplements.business[activePeriod];
  const intro = group.introduction?.[0]?.item;
  const rawRows = group[dim] ?? [];
  const items = [...new Set(rawRows.map(r => r.item))].map(name => {
    const cells = rawRows.filter(r => r.item === name);
    const income = toNum(cells.find(r => r.metric === "income")?.value);
    const ratio = toNum(cells.find(r => r.metric === "ratio")?.value);
    const source = cells[0]?.source ?? "";
    return { name, income, ratio, source };
  }).sort((a, b) => (b.income ?? b.ratio ?? -1e18) - (a.income ?? a.ratio ?? -1e18));

  const total = items.reduce((acc, r) => acc + (r.income ?? 0), 0);
  const hasIncome = items.some(r => r.income != null);
  const palette = ["var(--accent)", "var(--ma20)", "var(--ma5)", "var(--bar)", "var(--ma60)"];

  return (
    <section id="sec-business" data-anchor-sec className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>经营分析</h3>
          <span className="sq-meta">{items[0]?.source === "eastmoney.business" ? "东财 F10" : "同花顺 F10"}</span>
        </div>
        <select className="cockpit-select" aria-label="经营分析报告期" value={activePeriod}
          onChange={e => setPeriod(e.target.value)} style={{ height: 25, minHeight: 25, fontSize: 12 }}>
          {periods.map(p => <option key={p} value={p}>{periodLabel(p)}</option>)}
        </select>
      </div>

      {intro ? <p className="sq-prose" title={intro}>{intro}</p>
        : <p className="sq-meta" style={{ marginBottom: 4 }}>当期未返回主业简介文本</p>}

      <div className="sq-biz-bar">
        <span className="sq-meta numeric">收入构成{hasIncome ? <> · <strong>{fmtYi(total)}</strong></> : ""}</span>
        <div className="segmented" role="group" aria-label="收入维度">
          {([["product", "产品"], ["industry", "行业"], ["region", "地区"]] as const).map(([k, l]) => (
            <button key={k} type="button" aria-pressed={dim === k} onClick={() => setDim(k)}>{l}</button>
          ))}
        </div>
      </div>

      {items.length ? (
        <>
          <div className="sq-stack-bar">
            {items.map((r, i) => (
              <span key={r.name} style={{ width: `${Math.max(0, r.ratio ?? 0)}%`, background: palette[i % palette.length] }}
                title={`${r.name} ${r.ratio != null ? r.ratio.toFixed(1) + "%" : ""}`}/>
            ))}
          </div>
          <div className="sq-comp-rows numeric">
            {items.map((r, i) => (
              <div className="sq-comp-row" key={r.name}>
                <div className="sq-comp-name">
                  <i className="sq-comp-dot" style={{ background: palette[i % palette.length] }}/>
                  <span title={r.name}>{r.name}</span>
                </div>
                <div className="sq-bar-track">
                  <i style={{ width: `${Math.max(0, Math.min(100, r.ratio ?? 0))}%`, background: palette[i % palette.length] }}/>
                </div>
                <span className="sq-comp-amt">{fmtYi(r.income)}</span>
                <span className="sq-comp-pct">{r.ratio != null ? `${r.ratio.toFixed(1)}%` : "—"}</span>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="sq-empty-inline" style={{ padding: "14px 8px" }}><span>该报告期暂无此维度分项</span></div>
      )}
    </section>
  );
}

// ---------- 2. 行业对比（同花顺三级行业辅源） ----------
export function StockPeersCard({
  sid, supplements, onFetch, sending, onJumpPeer,
}: {
  sid: string; supplements: Model["Supplements"]; onFetch: () => void; sending: boolean;
  onJumpPeer: (peerSid: string, peerName: string, context: string) => void;
}) {
  const [metric, setMetric] = useState<string>("market_value");
  const [showAll, setShowAll] = useState(false);

  if (!supplements.industry && !Object.keys(supplements.peers).length) {
    return (
      <section id="sec-peers" data-anchor-sec className="sq-card">
        <div className="sq-card-head"><h3>行业对比</h3><span className="sq-meta">同花顺辅源</span></div>
        <div className="sq-empty-inline">
          <strong>尚未获取行业对比</strong>
          <span>不以本地个股值顶替缺失批次，可随时按需获取</span>
          <button type="button" className="outline-button" disabled={sending} onClick={onFetch}
            style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>按需获取行业对比</button>
        </div>
      </section>
    );
  }

  const def = PEER_METRICS.find(m => m[0] === metric) ?? PEER_METRICS[0];
  const [, metricLabel, fmt, signed, dateKind] = def;
  const batch = supplements.peers[metric] ?? [];
  const ranks = new Map(batch.filter(r => r.metric.endsWith(".rank")).map(r => [r.item, toNum(r.value)]));
  const medianRow = batch.find(r => r.metric.endsWith(".median"));
  const median = toNum(medianRow?.value);
  const reportDate = batch[0]?.report_date;
  const peerNames = supplements.peer_names ?? {};

  const rows = batch
    .filter(r => r.metric === metric)
    .map(r => ({
      sid: r.item,
      name: peerNames[r.item] || r.item,
      inCatalog: Boolean(peerNames[r.item]),
      value: toNum(r.value),
      rank: ranks.get(r.item) ?? null,
      current: r.item === sid,
    }))
    .sort((a, b) => (a.rank ?? 99999) - (b.rank ?? 99999) || (b.value ?? -1e18) - (a.value ?? -1e18));

  const vals = rows.map(r => r.value).filter((v): v is number => v != null);
  const maxAbs = Math.max(...vals.map(Math.abs), median != null ? Math.abs(median) : 0, 1);
  const useSignedBar = signed || vals.some(v => v < 0) || (median != null && median < 0);

  let shown = showAll ? rows : rows.slice(0, 5);
  if (!showAll && !shown.some(r => r.current)) {
    const cur = rows.find(r => r.current);
    if (cur) shown = [...rows.slice(0, 4), cur];
  }

  const fmtVal = (v: number | null) => {
    if (v == null) return "—";
    if (fmt === "yi") return fmtYi(v);
    if (fmt === "pct") return fmtPct(v, 2, signed && metric === "change_rate_5_days");
    return `${v.toFixed(1)}x`;
  };

  const renderBar = (v: number | null) => {
    if (v == null) return <div className="sq-peer-track"/>;
    if (useSignedBar) {
      const w = Math.min(50, Math.abs(v) / maxAbs * 50);
      return (
        <div className="sq-peer-track signed">
          <i className={`sq-peer-fill ${v >= 0 ? "up" : "down"}`}
            style={v >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }}/>
        </div>
      );
    }
    return (
      <div className="sq-peer-track">
        <i className="sq-peer-fill" style={{ left: 0, width: `${Math.max(2, Math.min(100, v / maxAbs * 100))}%` }}/>
      </div>
    );
  };

  const shortIndustry = supplements.industry?.split(" / ").at(-1) ?? supplements.industry ?? "行业对比";

  return (
    <section id="sec-peers" data-anchor-sec className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>行业对比</h3>
          <span className="sq-meta" title={supplements.industry ?? undefined}>
            {shortIndustry}{rows.length ? ` · ${rows.length}家` : ""}
          </span>
        </div>
        <div className="sq-card-head-right">
          <span className="sq-meta numeric">{dateKind} {reportDate ? shortDate(reportDate) : "—"}</span>
          {rows.length > 5 && (
            <button type="button" className="sq-link-btn" style={{ fontSize: 12 }} onClick={() => setShowAll(v => !v)}>
              {showAll ? "收起" : `全部${rows.length}家`}
            </button>
          )}
        </div>
      </div>

      <div className="sq-peer-tabs" role="group" aria-label="行业对比指标">
        {PEER_METRICS.map(([k, l]) => (
          <button key={k} type="button" aria-pressed={k === metric} onClick={() => setMetric(k)}>{l}</button>
        ))}
      </div>

      {rows.length === 0 ? (
        <div className="sq-empty-inline">
          <strong>{Object.keys(supplements.peers).length ? `暂未获取到「${metricLabel}」同行批次` : "暂未获取到同行指标数据"}</strong>
          <span>已识别所属三级行业，可点右上角任务胶囊查看上次失败原因或重试</span>
          <button type="button" className="outline-button" disabled={sending} onClick={onFetch}
            style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>重新获取行业对比</button>
        </div>
      ) : (
        <div className="sq-peer-list numeric">
          <div className="sq-peer-row median">
            <span className="sq-peer-rank">中位</span>
            <span className="sq-peer-name"><strong>行业中位数</strong></span>
            {renderBar(median)}
            <span className="sq-peer-val">{fmtVal(median)}</span>
            <span/>
          </div>
          {shown.map(r => {
            const canJump = r.inCatalog && !r.current;
            const cells = (
              <>
                <span className="sq-peer-rank">{r.rank != null ? `#${r.rank}` : "—"}</span>
                <span className="sq-peer-name" title={`${r.name} ${r.sid}`}>
                  <strong>{r.name}</strong>{!r.current && r.inCatalog ? <small>{r.sid.slice(0, 6)}</small> : null}
                </span>
                {renderBar(r.value)}
                <span className={`sq-peer-val ${signed && r.value != null ? tone(r.value) : ""}`}>{fmtVal(r.value)}</span>
                <span className="sq-peer-jump">{canJump ? "查看→" : ""}</span>
              </>
            );
            return canJump ? (
              <button key={r.sid} type="button" className="sq-peer-row clickable"
                onClick={() => onJumpPeer(r.sid, r.name, `行业对比 · ${shortIndustry}`)}>
                {cells}
              </button>
            ) : (
              <div key={r.sid} className={`sq-peer-row${r.current ? " current" : ""}`}>{cells}</div>
            );
          })}
        </div>
      )}
    </section>
  );
}

// ---------- 3. 财务趋势（2×4 指标卡 + 柱线复合图 + 折叠多期明细表） ----------
export function StockFinanceCard({
  trends, quarter, loadedQuarter, loading, onQuarter, annual, onAnnual, onFetch, sending,
}: {
  trends: Model["Trend"][]; quarter: boolean; loadedQuarter: boolean; loading?: boolean;
  onQuarter: (q: boolean) => void;
  annual: boolean; onAnnual: (a: boolean) => void; onFetch: () => void; sending: boolean;
}) {
  const { theme } = useDisplay();
  const [selectedPeriod, setSelectedPeriod] = useState("");
  const [metric, setMetric] = useState<string>("revenue");
  const chartRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);

  const current = trends.find(t => t.period === selectedPeriod) ?? trends.at(-1);
  const activeDef = FIN_DEFS.find(d => d[0] === metric) ?? FIN_DEFS[0];

  useLayoutEffect(() => {
    if (!current || !chartRef.current) return;
    const host = chartRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    return () => { ro.disconnect(); inst.dispose(); instRef.current = null; };
  }, [Boolean(current)]);

  useEffect(() => {
    const inst = instRef.current;
    const host = chartRef.current;
    if (!inst || !host || !current) return;
    const isAmt = activeDef[2];
    const mInfo = current.metrics[metric];
    const accentC = cssVar(host, "accent"), accentLine = cssVar(host, "accent-line");
    const ma5C = cssVar(host, "ma5"), mutedC = cssVar(host, "muted"), lineC = cssVar(host, "line");

    inst.setOption({
      animation: false,
      tooltip: { trigger: "axis", confine: true },
      grid: { top: 32, right: 44, bottom: 24, left: 50 },
      xAxis: {
        type: "category", data: trends.map(t => periodLabel(t.period)),
        axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } },
      },
      yAxis: [
        {
          type: "value", name: isAmt ? "亿元" : (mInfo?.unit ?? ""), nameGap: 10,
          nameTextStyle: { color: mutedC, fontSize: 11 }, axisLabel: { color: mutedC, fontSize: 11 },
          splitLine: { lineStyle: { color: lineC } },
        },
        {
          type: "value", name: mInfo?.yoy_unit === "百分点" ? "pct" : "同比%", nameGap: 10,
          nameTextStyle: { color: mutedC, fontSize: 11 }, axisLabel: { color: mutedC, fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: activeDef[1], type: "bar", barMaxWidth: 24, yAxisIndex: 0,
          data: trends.map(t => {
            const raw = toNum(t.metrics[metric]?.value);
            if (raw == null) return null;
            return {
              value: Number((isAmt ? raw / 1e8 : raw).toFixed(2)),
              itemStyle: { color: t.period === current.period ? accentC : accentLine, borderRadius: [2, 2, 0, 0] },
            };
          }),
        },
        {
          name: "同比", type: "line", yAxisIndex: 1, symbol: "circle", symbolSize: 4,
          lineStyle: { width: 1.6, color: ma5C }, itemStyle: { color: ma5C },
          data: trends.map(t => {
            const y = toNum(t.metrics[metric]?.yoy);
            return y == null ? null : Number(y.toFixed(2));
          }),
        },
      ],
    }, { notMerge: true });

    inst.off("click");
    inst.on("click", p => {
      const hit = trends[p.dataIndex];
      if (hit) setSelectedPeriod(hit.period);
    });
  }, [theme, trends, current, metric, activeDef]);

  if (!current) {
    return (
      <section id="sec-finance" data-anchor-sec className="sq-card">
        <div className="sq-card-head"><h3>财务趋势</h3><span className="sq-meta">麦蕊财务四表</span></div>
        <div className="sq-empty-inline">
          <strong>尚未下载财务四表</strong>
          <span>支持 8 项核心指标、单季拆分与同比趋势</span>
          <button type="button" className="outline-button" disabled={sending} onClick={onFetch}
            style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>按需下载财务资料</button>
        </div>
      </section>
    );
  }

  return (
    <section id="sec-finance" data-anchor-sec className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>财务趋势</h3>
          <div className="segmented" role="group" aria-label="财务口径">
            <button type="button" aria-pressed={!quarter} onClick={() => onQuarter(false)}
              style={{ minHeight: 24, padding: "0 9px", fontSize: 12 }}>累计</button>
            <button type="button" aria-pressed={quarter} onClick={() => onQuarter(true)}
              style={{ minHeight: 24, padding: "0 9px", fontSize: 12 }}>单季</button>
          </div>
          <label className="sq-check-label">
            <input type="checkbox" checked={annual} onChange={e => onAnnual(e.target.checked)}/>
            仅年度与最新
          </label>
          <select className="cockpit-select" aria-label="财务报告期" value={current.period}
            onChange={e => setSelectedPeriod(e.target.value)} style={{ height: 26, minHeight: 26, fontSize: 12 }}>
            {[...trends].reverse().map(t => (
              <option key={t.period} value={t.period}>{periodLabel(t.period)}{t.is_latest ? "（最新）" : ""}</option>
            ))}
          </select>
        </div>
        <div className="sq-card-head-right sq-meta numeric">
          {current.published_at && <span>披露 {current.published_at}</span>}
          {current.links.map((url, idx) => (
            <Link key={url} url={url}>披露原文{current.links.length > 1 ? idx + 1 : ""} ↗</Link>
          ))}
        </div>
      </div>

      <div className="sq-fin-grid">
        <div className="sq-fin-cards numeric">
          {FIN_DEFS.map(([k, label, isAmt]) => {
            const m = current.metrics[k];
            const val = toNum(m?.value);
            const yoy = toNum(m?.yoy);
            return (
              <button key={k} type="button" className="sq-fin-card" aria-pressed={metric === k}
                onClick={() => setMetric(k)}>
                <span className="sq-fin-card-name">
                  <span>{label}</span>
                  {m?.reason && <span>{m.reason === "银行业不适用" ? "不适用" : "留空"}</span>}
                </span>
                <strong className="sq-fin-card-val">
                  {val == null ? "—" : isAmt ? fmtYi(val) : <>{fmtNum(val)}<small>{m?.unit}</small></>}
                </strong>
                {yoy != null ? (
                  <span className={`sq-fin-card-yoy ${tone(yoy)}`}>
                    同比 {signPrefix(yoy)}{yoy.toFixed(2)}{m?.yoy_unit === "百分点" ? " pct" : "%"}
                  </span>
                ) : (
                  <span className="sq-fin-card-yoy">{m?.reason || m?.yoy_reason || "同比 —"}</span>
                )}
              </button>
            );
          })}
        </div>

        <div className="sq-fin-chart-box">
          <div className="sq-card-head" style={{ marginBottom: 0 }}>
            <strong style={{ fontSize: "var(--text-sm)" }}>
              {activeDef[1]}（{loadedQuarter ? "单季" : "累计"}）{loading ? " · 切换中…" : ""}
            </strong>
            <span className="sq-meta" style={{ fontSize: 11.5 }}>柱：本期值 · 线：同比 · 点击柱切报告期</span>
          </div>
          <div className="sq-fin-chart" ref={chartRef} role="img" aria-label="财务趋势"/>
        </div>
      </div>

      <details className="sq-fold">
        <summary>
          <span className="sq-fold-left"><span className="sq-caret">▶</span>展开多期财务明细表</span>
          <span className="sq-meta numeric">共 {trends.length} 期 · 单位：亿元 / % / 元/股</span>
        </summary>
        <div className="sq-fold-body">
          <div className="sq-table-wrap">
            <table className="sq-table numeric">
              <thead>
                <tr><th>报告期</th>{FIN_DEFS.map(([, l]) => <th key={l}>{l}</th>)}</tr>
              </thead>
              <tbody>
                {[...trends].reverse().map(t => (
                  <tr key={t.period} className={t.period === current.period ? "selected" : ""}
                    onClick={() => setSelectedPeriod(t.period)} style={{ cursor: "pointer" }}>
                    <td><strong>{periodLabel(t.period)}</strong></td>
                    {FIN_DEFS.map(([k, , isAmt]) => {
                      const v = toNum(t.metrics[k]?.value);
                      return <td key={k}>{v == null ? "—" : (isAmt ? (v / 1e8).toFixed(2) : v.toFixed(2))}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </details>

      <Sources items={Object.values(current.inputs[current.period] ?? {})}/>
    </section>
  );
}

// ---------- 4. 估值参考与股本依据（明细 | 历史轨迹） ----------
export function StockValuationCard({
  valuations, focus, paused, onPickDate,
}: {
  valuations: Model["Valuation"][]; focus: string; paused?: boolean; onPickDate: (date: string) => void;
}) {
  const { theme } = useDisplay();
  const [view, setView] = useState<"detail" | "trend">("detail");
  const [metric, setMetric] = useState<"market_cap" | "pe_ttm" | "pb" | "ps">("market_cap");
  const chartRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);

  // 仅在未锁定时默认最新交易日；锁定停牌日或缺日时绝不偷偷跳回最新交易日
  const row = focus ? valuations.find(v => v.date === focus) : valuations.at(-1);
  const slice = useMemo(() => valuations.slice(-250), [valuations]);
  const unitLbl = metric === "market_cap" ? "亿" : "x";

  const seriesVals = useMemo(() => slice.map(v => {
    const raw = metric === "market_cap" ? toNum(v.market_cap) : toNum(v[metric].value);
    if (raw == null) return null;
    return Number((metric === "market_cap" ? raw / 1e8 : raw).toFixed(2));
  }), [slice, metric]);

  const sortedStats = useMemo(() => {
    const valid = seriesVals.filter((v): v is number => v != null).sort((a, b) => a - b);
    if (!valid.length) return null;
    const mid = Math.floor(valid.length / 2);
    const med = valid.length % 2 === 1 ? valid[mid] : (valid[mid - 1] + valid[mid]) / 2;
    return { min: valid[0], med, max: valid[valid.length - 1] };
  }, [seriesVals]);

  useLayoutEffect(() => {
    if (view !== "trend" || !slice.length || !chartRef.current) return;
    const host = chartRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    return () => { ro.disconnect(); inst.dispose(); instRef.current = null; };
  }, [view, slice.length > 0]);

  useEffect(() => {
    const inst = instRef.current;
    const host = chartRef.current;
    if (view !== "trend" || !inst || !host || !slice.length) return;
    const accentC = cssVar(host, "accent"), mutedC = cssVar(host, "muted"), lineC = cssVar(host, "line");
    inst.setOption({
      animation: false,
      grid: { top: 8, right: 8, bottom: 18, left: 44 },
      tooltip: {
        trigger: "axis", confine: true,
        valueFormatter: (v: unknown) => (typeof v === "number" ? `${v.toFixed(2)}${unitLbl}` : "—"),
      },
      xAxis: {
        type: "category", data: slice.map(x => x.date),
        axisLabel: { color: mutedC, fontSize: 9.5, formatter: (v: string) => v.slice(2, 7) },
        axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false },
      },
      yAxis: {
        type: "value", scale: true, splitNumber: 3,
        axisLabel: { color: mutedC, fontSize: 9.5 }, splitLine: { lineStyle: { color: lineC, type: "dashed" } },
      },
      series: [{
        type: "line", showSymbol: false, lineStyle: { width: 1.5, color: accentC },
        areaStyle: { color: accentC, opacity: 0.1 }, data: seriesVals,
      }],
    }, { notMerge: true });
    inst.off("click");
    inst.on("click", p => {
      const hit = slice[p.dataIndex];
      if (hit) onPickDate(hit.date);
    });
  }, [theme, view, slice, seriesVals, unitLbl, onPickDate]);

  return (
    <section id="sec-valuation" className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>估值参考与股本依据</h3>
          {focus ? (
            <>
              <span className="sq-meta numeric">已锁定 {focus}</span>
              {paused && <span className="sq-pill warn">停牌</span>}
            </>
          ) : row ? (
            <span className="sq-meta numeric">最新 {row.date}</span>
          ) : null}
          {row?.capital.confirmation && <span className="sq-pill warn">{row.capital.confirmation}</span>}
        </div>
        <div className="sq-mini-seg" role="group" aria-label="估值展示切换">
          <button type="button" aria-pressed={view === "detail"} onClick={() => setView("detail")}>明细</button>
          <button type="button" aria-pressed={view === "trend"} onClick={() => setView("trend")}>历史轨迹</button>
        </div>
      </div>

      {view === "detail" && !row ? (
        focus ? (
          <>
            <div className="sq-val-grid numeric">
              {["PE-TTM", "PB", "PS-TTM"].map(lbl => (
                <div className="sq-val-box" key={lbl}>
                  <span>{lbl}</span>
                  <strong>—</strong>
                  <small>{paused ? `${focus} 停牌，不计算估值` : `${focus} 缺当日行情`}</small>
                </div>
              ))}
            </div>
            <div className="sq-val-facts numeric">
              <div><span>当日总市值</span><strong>—</strong></div>
              <div><span>状态说明</span><strong>{paused ? `${focus} 停牌，不计算当日市值与估值` : `${focus} 暂无当日行情与估值记录`}</strong></div>
            </div>
          </>
        ) : <div className="sq-empty-inline"><span>暂无估值与股本记录</span></div>
      ) : view === "detail" && row ? (
        <>
          <div className="sq-val-grid numeric">
            <div className="sq-val-box">
              <span>PE-TTM</span>
              <strong>{row.pe_ttm.value != null ? `${fmtNum(row.pe_ttm.value)}x` : "—"}</strong>
              <small>{row.pe_ttm.reason ?? `分母 ${fmtYi(row.pe_ttm.denominator, 1)}`}</small>
            </div>
            <div className="sq-val-box">
              <span>PB</span>
              <strong>{row.pb.value != null ? `${fmtNum(row.pb.value)}x` : "—"}</strong>
              <small>{row.pb.reason ?? row.pb.estimate ?? `分母 ${fmtYi(row.pb.denominator, 1)}`}</small>
            </div>
            <div className="sq-val-box">
              <span>PS-TTM</span>
              <strong>{row.ps.value != null ? `${fmtNum(row.ps.value)}x` : "—"}</strong>
              <small>{row.ps.reason ?? `分母 ${fmtYi(row.ps.denominator, 1)}`}</small>
            </div>
          </div>
          <div className="sq-val-facts numeric">
            <div><span>当日总市值</span><strong>{fmtYi(row.market_cap)}</strong></div>
            <div><span>适用财报期</span><strong>{row.period ?? "—"}</strong></div>
            <div>
              <span>生效总股本{row.capital.basis?.date ? `（${shortDate(row.capital.basis.date)}）` : ""}</span>
              <strong>{row.capital.shares != null ? fmtStockShares(row.capital.shares) : (row.capital.reason ?? "—")}</strong>
            </div>
            <div>
              <span>流通 A 股</span>
              <strong>{row.capital.tradable_shares != null ? fmtStockShares(row.capital.tradable_shares) : "— 缺依据"}</strong>
            </div>
          </div>
          <Sources items={[row.price_basis, row.capital.basis, ...Object.values(row.inputs).flatMap(x => Object.values(x))]}/>
        </>
      ) : (
        <>
          <div className="sq-card-head" style={{ marginBottom: 2 }}>
            <div className="sq-mini-seg">
              {([["market_cap", "总市值"], ["pe_ttm", "PE"], ["pb", "PB"], ["ps", "PS"]] as const).map(([k, l]) => (
                <button key={k} type="button" aria-pressed={metric === k} onClick={() => setMetric(k)}>{l}</button>
              ))}
            </div>
            <span className="sq-meta numeric">
              {sortedStats
                ? `近1年 低 ${sortedStats.min.toFixed(1)}${unitLbl} · 中位 ${sortedStats.med.toFixed(1)}${unitLbl} · 高 ${sortedStats.max.toFixed(1)}${unitLbl}`
                : "近1年无有效样本"}
            </span>
          </div>
          <div className="sq-val-mini-chart" ref={chartRef} role="img" aria-label="估值历史轨迹"/>
        </>
      )}
    </section>
  );
}

// ---------- 5. 逐日股息率折线图 + 分红送转方案列表切换 ----------
export function StockDividendsCard({
  summary, rawDividends,
}: {
  summary?: Model["DividendSummary"] | null;
  rawDividends: Model["Dividend"][];
}) {
  const { theme } = useDisplay();
  const [view, setView] = useState<"yield" | "plans">("yield");
  const chartRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);

  const plans = summary?.plans ?? [];
  const series = summary?.yield_series ?? [];
  const dates = useMemo(() => series.map(s => s.date), [series]);
  const [win, setWin] = useState<{ start: number; end: number }>(() => windowForDates(dates, "24" as never, null));
  const drawnRef = useRef(win);
  const datesRef = useRef(dates);
  datesRef.current = dates;

  useEffect(() => {
    if (!dates.length) return;
    const floor = dates.at(-1)!;
    const d = new Date(floor + "T00:00:00Z");
    d.setUTCMonth(d.getUTCMonth() - 24);
    const startStr = d.toISOString().slice(0, 10);
    const idx = dates.findIndex(x => x >= startStr);
    const next = { start: idx < 0 ? 0 : idx, end: dates.length - 1 };
    drawnRef.current = next;
    setWin(next);
  }, [dates.length, dates[0], dates.at(-1)]);

  const hasChart = view === "yield" && series.length > 0;

  useLayoutEffect(() => {
    if (!hasChart || !chartRef.current) return;
    const host = chartRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;
    let frame = 0;
    inst.on("datazoom", () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const dz = (inst.getOption().dataZoom as DataZoomComponentOption[] | undefined)?.[0];
        const cur = datesRef.current;
        if (!dz || !cur.length) return;
        const s = resolveBound(dz.startValue, dz.start, cur, 0);
        const e = Math.max(s, resolveBound(dz.endValue, dz.end, cur, cur.length - 1));
        if (s === drawnRef.current.start && e === drawnRef.current.end) return;
        drawnRef.current = { start: s, end: e };
        setWin(drawnRef.current);
      });
    });
    const unbind = bindChartDateRangeWheel(host, inst, {
      getDates: () => datesRef.current,
      sliderZonePx: 32, leftPad: 46, rightPad: 16, minSpan: 10,
    });
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    return () => {
      unbind();
      ro.disconnect();
      cancelAnimationFrame(frame);
      inst.dispose();
      instRef.current = null;
    };
  }, [hasChart]);

  useEffect(() => {
    const inst = instRef.current;
    const host = chartRef.current;
    if (!hasChart || !inst || !host) return;
    const accentC = cssVar(host, "accent"), lineC = cssVar(host, "line"), mutedC = cssVar(host, "muted");
    const surfC = cssVar(host, "surface"), sidebarC = cssVar(host, "sidebar");
    const isDark = theme === "dark";
    const exColor = "#d97736";

    const seriesByDate = new Map(series.map(s => [s.date, s]));
    const exPoints = series
      .filter(s => s.ex_events && s.ex_events.length > 0)
      .map(s => ({ value: [s.date, Number(Number(s.yield_pct).toFixed(2))], events: s.ex_events }));

    inst.setOption({
      animation: false,
      tooltip: {
        trigger: "axis", confine: true,
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params as Array<{ axisValue?: string; seriesIndex?: number; dataIndex?: number }> : [];
          const axisDate = list[0]?.axisValue;
          const lineItem = list.find(p => p.seriesIndex === 0);
          const pt = (axisDate ? seriesByDate.get(axisDate) : undefined)
            ?? (lineItem?.dataIndex != null ? series[lineItem.dataIndex] : undefined);
          if (!pt) return "";
          let html = `<b>${escHtml(pt.date)}</b><br/>股息率：<b>${escHtml(fmtNum(pt.yield_pct))}%</b><br/>当日收盘：${escHtml(fmtNum(pt.close))} 元 · 滚动派现 ${escHtml(fmtNum(pt.rolling_send_per_10))} 元/10股`;
          if (pt.ex_events?.length) {
            const postponed = pt.ex_events.some(ev => ev.includes("顺延"));
            const prefix = postponed ? "● 除权除息顺延标记 · " : "● 除权除息日 · ";
            html += `<br/><span style="color:${exColor};font-weight:600;">${prefix}${escHtml(pt.ex_events.join("、"))}</span>`;
          }
          return html;
        },
      },
      grid: { top: 10, right: 16, bottom: 54, left: 46 },
      xAxis: {
        type: "category", data: dates, boundaryGap: false,
        axisLabel: { color: mutedC, fontSize: 10.5 },
        axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false },
      },
      yAxis: {
        type: "value", scale: true, splitNumber: 4,
        min: (v: { min: number; max: number }) => (v.min === v.max ? 0 : undefined),
        axisLabel: { color: mutedC, fontSize: 10.5, formatter: (v: number) => `${Number(v).toFixed(1)}%` },
        splitLine: { lineStyle: { color: lineC, type: "dashed" } },
      },
      dataZoom: [{
        type: "slider", bottom: 4, height: 22,
        startValue: Math.min(drawnRef.current.start, dates.length - 1),
        endValue: Math.min(drawnRef.current.end, dates.length - 1),
        showDetail: false, showDataShadow: true, moveHandleSize: 0,
        brushSelect: false, backgroundColor: sidebarC, borderColor: lineC,
        fillerColor: isDark ? "rgba(90, 169, 230, 0.22)" : "rgba(58, 79, 140, 0.14)",
        dataBackground: {
          lineStyle: { color: accentC, opacity: 0.32, width: 1 },
          areaStyle: { color: accentC, opacity: 0.12 },
        },
        selectedDataBackground: {
          lineStyle: { color: accentC, opacity: 0.65, width: 1 },
          areaStyle: { color: accentC, opacity: 0.22 },
        },
        handleIcon: "path://M-3,-9 L3,-9 Q5,-9 5,-7 L5,7 Q5,9 3,9 L-3,9 Q-5,9 -5,7 L-5,-7 Q-5,-9 -3,-9 Z",
        handleSize: "100%",
        handleStyle: { color: surfC, borderColor: accentC, borderWidth: 1.4, shadowBlur: 2, shadowColor: "rgba(0,0,0,0.14)" },
      }],
      series: [
        {
          name: "股息率", type: "line", showSymbol: false, smooth: false,
          lineStyle: { width: 1.65, color: accentC }, itemStyle: { color: accentC },
          data: series.map(s => Number(Number(s.yield_pct).toFixed(2))),
        },
        {
          name: "除权除息日", type: "scatter", z: 5, symbol: "circle", symbolSize: 8,
          itemStyle: { color: exColor, borderColor: surfC, borderWidth: 1.5 },
          data: exPoints,
        },
      ],
    }, { notMerge: true });
  }, [theme, hasChart, series, dates]);

  const planCount = plans.length || rawDividends.length;

  return (
    <section id="sec-dividends" className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>股息率</h3>
          <span className="sq-meta numeric">按当日收盘价逐日计算</span>
        </div>
        <div className="sq-mini-seg" role="group" aria-label="股息率与分红送转切换">
          <button type="button" aria-pressed={view === "yield"} onClick={() => setView("yield")}>股息率走势</button>
          <button type="button" aria-pressed={view === "plans"} onClick={() => setView("plans")}>
            分红送转{planCount ? ` (${planCount})` : ""}
          </button>
        </div>
      </div>

      {view === "yield" ? (
        series.length ? (
          <>
            <div className="sq-div-summary numeric">
              <span className="sq-div-summary-main">
                <span>当前股息率</span>
                <strong>{summary?.latest_yield_pct != null ? `${fmtNum(summary.latest_yield_pct)}%` : "—"}</strong>
                <span className="sq-meta">
                  滚动派现 {summary?.latest_rolling_send_per_10 != null ? `${fmtNum(summary.latest_rolling_send_per_10)}元/10股` : "—"}
                </span>
              </span>
              <span className="sq-div-legend">
                <span><i className="sq-div-line-key"/>股息率</span>
                <span><i className="sq-div-dot-key"/>除权除息日</span>
              </span>
            </div>
            <div className="sq-div-chart" ref={chartRef} role="img" aria-label="逐日股息率折线图"/>
            <div className="sq-div-foot numeric">
              <span>按当日不复权收盘价计算 · 仅统计已实施税前现金分红（不含未实施预案）</span>
              <span>{dates[Math.min(win.start, dates.length - 1)]} 至 {dates[Math.min(win.end, dates.length - 1)]}</span>
            </div>
          </>
        ) : (
          <div className="sq-empty-inline">
            <strong>暂无逐日股息率数据</strong>
            <span>需具备不复权日线与财务分红资料</span>
          </div>
        )
      ) : plans.length ? (
        <div className="sq-table-wrap">
          <table className="sq-table numeric">
            <thead>
              <tr><th>所属期</th><th>每10股派现</th><th>送转</th><th>登记日</th><th>除权日</th><th>进度</th><th>披露</th></tr>
            </thead>
            <tbody>
              {plans.map(r => {
                const bonusParts = [
                  toNum(r.give_per_10) ? `送${fmtNum(r.give_per_10, 1)}股` : "",
                  toNum(r.change_per_10) ? `转${fmtNum(r.change_per_10, 1)}股` : "",
                ].filter(Boolean);
                return (
                  <tr key={r.key}>
                    <td><strong>{r.period_label}</strong></td>
                    <td>{r.send_per_10 != null ? `${fmtNum(r.send_per_10)} 元` : "—"}</td>
                    <td>{bonusParts.length ? bonusParts.join(" ") : "—"}</td>
                    <td>{shortDate(r.reg_date)}</td>
                    <td>{shortDate(r.ex_date)}</td>
                    <td><span className={`sq-pill${r.implemented ? " accent" : ""}`}>{r.status ?? (r.implemented ? "已实施" : "—")}</span></td>
                    <td>
                      {r.disclosure_url
                        ? <Link url={r.disclosure_url}>{shortDate(r.published_at)} ↗</Link>
                        : shortDate(r.published_at)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : rawDividends.length ? (
        <div className="sq-table-wrap">
          <table className="sq-table numeric">
            <thead><tr><th>所属日</th><th>项目</th><th>数值或进度</th><th>披露日</th></tr></thead>
            <tbody>
              {rawDividends.map(r => (
                <tr key={r.kind + r.item + r.as_of_date}>
                  <td>{r.as_of_date}</td>
                  <td>{RAW_DIV_LABELS[r.item] ?? r.item}</td>
                  <td>{r.text_value ?? (r.value != null ? `${fmtNum(r.value)}${r.unit ?? ""}` : "—")}</td>
                  <td><Link url={r.disclosure_url}>{r.published_at ?? "—"}</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="sq-empty-inline">
          <strong>暂无分红送转记录</strong>
          <span>请勾选「财务四表与近年分红」后更新</span>
        </div>
      )}
    </section>
  );
}
