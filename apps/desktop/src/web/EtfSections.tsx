import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { init } from "echarts/core";
import { useDisplay } from "../Workspace";
import type { Model } from "./client";
import { Link } from "./shared";
import {
  cssVar, fmtNum, fmtPct, fmtShares, fmtYi, periodLabel, signPrefix, toNum, tone,
} from "./lookupView";

const PROFILE_LABELS: [string, string][] = [
  ["qc", "基金全称"], ["jc", "基金简称"], ["lx", "基金类型"], ["pub", "成立日"],
  ["gm", "报告规模"], ["glr", "基金管理人"], ["tgr", "基金托管人"], ["glfv", "管理费率"],
  ["tgfl", "托管费率"], ["bjjz", "业绩比较基准"], ["gzbd", "跟踪标的"], ["ljfh", "累计分红"],
];

// ---------- 1. 投资组合（前十大重仓 + 资产配置与行业分布） ----------
export function EtfHoldingsSection({
  portfolio, holdingSids, onLoadReports, sending, onJumpHolding,
}: {
  portfolio: Record<string, Model["Report"][]>;
  holdingSids: Record<string, string>;
  onLoadReports: () => void;
  sending: boolean;
  onJumpHolding: (stockSid: string, stockName: string, context: string) => void;
}) {
  const periods = useMemo(() => Object.keys(portfolio).sort().reverse(), [portfolio]);
  const [period, setPeriod] = useState("");
  const activePeriod = portfolio[period] ? period : periods[0];

  if (!activePeriod) {
    return (
      <div id="etf-holdings" data-anchor-sec className="sq-two-col holdings">
        <section className="sq-card" style={{ gridColumn: "1 / -1" }}>
          <div className="sq-card-head"><h3>投资组合</h3><span className="sq-meta">定期报告 PDF 需按需加载</span></div>
          <div className="sq-empty-inline">
            <strong>尚未加载定期报告</strong>
            <span>前十大重仓、资产配置与行业分布不阻断日行情展示</span>
            <button type="button" className="outline-button" disabled={sending} onClick={onLoadReports}
              style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>按需加载定期报告</button>
          </div>
        </section>
      </div>
    );
  }

  const batch = portfolio[activePeriod];
  const pubDate = batch[0]?.published_at?.slice(0, 10);
  const docUrl = batch[0]?.disclosure_url;

  const posBatch = batch.filter(r => r.kind === "positions");
  const positions = [...new Set(posBatch.map(r => r.item))].map(item => {
    const get = (metric: string) => posBatch.find(r => r.item === item && r.metric === metric);
    const [group, codePart] = item.includes("/") ? item.split("/") : ["", item];
    const code = codePart || item;
    return {
      key: item, group, code,
      name: get("name")?.text_value ?? code,
      rank: toNum(get("rank")?.value),
      amount: toNum(get("amount")?.value),
      weight: toNum(get("weight")?.value),
      sid: holdingSids[code],
    };
  }).sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999));

  const multiGroup = new Set(positions.map(p => p.group).filter(Boolean)).size > 1;
  const topSum = positions.reduce((acc, p) => acc + (p.weight ?? 0), 0);

  const assetBatch = batch.filter(r => r.kind === "assets");
  const assets = [...new Set(assetBatch.map(r => r.item))].map(item => ({
    name: item,
    amount: toNum(assetBatch.find(r => r.item === item && r.metric === "amount")?.value),
    weight: toNum(assetBatch.find(r => r.item === item && r.metric === "weight")?.value),
  })).sort((a, b) => (b.weight ?? -1) - (a.weight ?? -1));

  const indBatch = batch.filter(r => r.kind === "industries");
  const industries = [...new Set(indBatch.map(r => r.item))].map(item => ({
    name: item,
    weight: toNum(indBatch.find(r => r.item === item && r.metric === "weight")?.value),
  })).sort((a, b) => (b.weight ?? -1) - (a.weight ?? -1));

  const palette = ["var(--accent)", "var(--ma5)", "var(--bar)", "var(--ma20)"];

  return (
    <div id="etf-holdings" data-anchor-sec className="sq-two-col holdings">
      <section className="sq-card">
        <div className="sq-card-head">
          <div className="sq-card-head-left">
            <h3>前十大重仓证券</h3>
            {pubDate && <span className="sq-meta numeric">披露 {pubDate}</span>}
          </div>
          <div className="sq-card-head-right">
            <select className="cockpit-select" aria-label="投资组合报告期" value={activePeriod}
              onChange={e => setPeriod(e.target.value)} style={{ height: 25, minHeight: 25, fontSize: 12 }}>
              {periods.map(p => <option key={p} value={p}>{periodLabel(p)}</option>)}
            </select>
            {docUrl && <Link url={docUrl}>原文 ↗</Link>}
          </div>
        </div>
        {positions.length ? (
          <div className="sq-table-wrap">
            <table className="sq-table numeric">
              <thead>
                <tr><th>排名</th><th className="text-left">证券名称 / 代码</th><th>持仓市值</th><th>占净资产</th></tr>
              </thead>
              <tbody>
                {positions.map(p => (
                  <tr key={p.key}>
                    <td style={{ color: "var(--subtle)" }}>{p.rank != null ? `#${p.rank}` : "—"}</td>
                    <td className="text-left">
                      {p.sid ? (
                        <button type="button" className="sq-link-btn"
                          onClick={() => onJumpHolding(p.sid!, p.name, `重仓证券 · ${periodLabel(activePeriod)}`)}>
                          {p.name}
                        </button>
                      ) : <strong>{p.name}</strong>}
                      <span className="sq-meta" style={{ marginLeft: 5 }}>{p.code}</span>
                      {multiGroup && p.group && <span className="sq-pill" style={{ marginLeft: 5 }}>{p.group}</span>}
                    </td>
                    <td>{fmtYi(p.amount)}</td>
                    <td><strong>{p.weight != null ? `${p.weight.toFixed(2)}%` : "—"}</strong></td>
                  </tr>
                ))}
              </tbody>
              {positions.some(p => p.weight != null) && (
                <tfoot><tr><td colSpan={3}>列表重仓合计</td><td>{topSum.toFixed(2)}%</td></tr></tfoot>
              )}
            </table>
          </div>
        ) : <div className="sq-empty-inline"><span>当期报告未披露股票重仓</span></div>}
      </section>

      <section className="sq-card">
        <div className="sq-card-head">
          <h3>资产配置与行业分布</h3>
          <span className="sq-meta">占基金净资产</span>
        </div>
        {assets.length > 0 && (
          <>
            <div className="sq-stack-bar">
              {assets.map((a, i) => (
                <span key={a.name} style={{ width: `${Math.max(0, a.weight ?? 0)}%`, background: palette[i % palette.length] }}/>
              ))}
            </div>
            <div className="sq-mini-facts numeric" style={{ borderTop: 0, paddingTop: 0, marginTop: 0, marginBottom: 8 }}>
              {assets.map((a, i) => (
                <div key={a.name}>
                  <span>
                    <i className="sq-comp-dot" style={{ display: "inline-block", background: palette[i % palette.length], marginRight: 5 }}/>
                    {a.name}
                  </span>
                  <strong>{fmtYi(a.amount)} · {a.weight != null ? `${a.weight.toFixed(2)}%` : "—"}</strong>
                </div>
              ))}
            </div>
          </>
        )}
        {industries.length > 0 ? (
          <div className="sq-comp-rows numeric" style={{ paddingTop: 7, borderTop: "var(--border-width) solid var(--line)" }}>
            {industries.map(ind => (
              <div key={ind.name} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5 }}>
                  <span>{ind.name}</span>
                  <strong>{ind.weight != null ? `${ind.weight.toFixed(2)}%` : "—"}</strong>
                </div>
                <div className="sq-bar-track">
                  <i style={{ width: `${Math.max(0, Math.min(100, ind.weight ?? 0))}%`, background: "var(--accent)" }}/>
                </div>
              </div>
            ))}
          </div>
        ) : !assets.length && <div className="sq-empty-inline"><span>当期报告未披露资产配置与行业分布</span></div>}
      </section>
    </div>
  );
}

// ---------- 2. 跟踪表现与回撤（后端 Decimal 区间曲线） ----------
export function EtfTrackingSection({ perfRanges }: { perfRanges: Record<string, Model["PerformanceRange"]> }) {
  const { theme } = useDisplay();
  const [rangeKey, setRangeKey] = useState<"3m" | "6m" | "1y" | "all">("1y");
  const chartRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);

  const cur = perfRanges[rangeKey] ?? perfRanges.all;
  const pts = cur?.points ?? [];
  const perf = cur?.performance;

  useLayoutEffect(() => {
    if (!pts.length || !chartRef.current) return;
    const host = chartRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    return () => { ro.disconnect(); inst.dispose(); instRef.current = null; };
  }, [pts.length > 0]);

  useEffect(() => {
    const inst = instRef.current;
    const host = chartRef.current;
    if (!inst || !host || !pts.length) return;
    const accentC = cssVar(host, "accent"), downC = cssVar(host, "down");
    const mutedC = cssVar(host, "muted"), lineC = cssVar(host, "line");

    inst.setOption({
      animation: false,
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      tooltip: { trigger: "axis", confine: true },
      grid: [
        { top: 12, left: 46, right: 12, height: "52%" },
        { top: "70%", left: 46, right: 12, height: "20%" },
      ],
      xAxis: [
        { type: "category", data: pts.map(p => p.date), gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: lineC } } },
        { type: "category", data: pts.map(p => p.date), gridIndex: 1, axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } } },
      ],
      yAxis: [
        { type: "value", gridIndex: 0, splitNumber: 3, axisLabel: { color: mutedC, fontSize: 11, formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: lineC } } },
        { type: "value", max: 0, gridIndex: 1, splitNumber: 2, axisLabel: { color: mutedC, fontSize: 11, formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: lineC, type: "dashed" } } },
      ],
      series: [
        {
          name: "基金累计收益(%)", type: "line", xAxisIndex: 0, yAxisIndex: 0, showSymbol: false,
          lineStyle: { width: 1.6, color: accentC }, areaStyle: { color: accentC, opacity: 0.08 },
          data: pts.map(p => Number(Number(p.return_pct).toFixed(2))),
        },
        {
          name: "动态回撤(%)", type: "line", xAxisIndex: 1, yAxisIndex: 1, showSymbol: false,
          lineStyle: { width: 1.2, color: downC }, areaStyle: { color: downC, opacity: 0.18 },
          data: pts.map(p => Number(Number(p.drawdown_pct).toFixed(2))),
        },
      ],
    }, { notMerge: true });
  }, [theme, pts]);

  const ddVal = toNum(perf?.max_drawdown_pct);

  return (
    <section id="etf-tracking" data-anchor-sec className="sq-card">
      <div className="sq-card-head">
        <div className="sq-card-head-left">
          <h3>跟踪表现与回撤</h3>
          <span className="sq-meta numeric">
            {cur?.start && cur?.end ? `${cur.start} 至 ${cur.end} · 单位净值估算` : "单位净值估算"}
          </span>
        </div>
        <div className="segmented" role="group" aria-label="跟踪表现区间">
          {([["3m", "3月"], ["6m", "6月"], ["1y", "1年"], ["all", "全部"]] as const).map(([k, l]) => (
            <button key={k} type="button" aria-pressed={rangeKey === k} onClick={() => setRangeKey(k)}
              style={{ minHeight: 24, padding: "0 9px", fontSize: 12 }}>{l}</button>
          ))}
        </div>
      </div>

      <div className="sq-track-kpis numeric">
        <div className="sq-track-kpi">
          <span>基金累计收益</span>
          <strong className={tone(perf?.fund_pct)}>{fmtPct(perf?.fund_pct)}</strong>
          <small>{perf?.fund_pct != null ? "含折算与分红近似再投资" : (perf?.reason ?? "缺连续净值")}</small>
        </div>
        <div className="sq-track-kpi">
          <span>跟踪基准收益</span>
          <strong>{fmtPct(perf?.benchmark_pct)}</strong>
          <small>{perf?.benchmark_pct != null ? "同区间同币种基准" : "暂缺同区间基准行情"}</small>
        </div>
        <div className="sq-track-kpi">
          <span>区间收益差</span>
          <strong>{perf?.difference_pct != null ? `${signPrefix(perf.difference_pct)}${fmtNum(perf.difference_pct)} pct` : "—"}</strong>
          <small>{perf?.difference_pct != null ? "基金 − 基准" : (perf?.reason ?? "缺同区间同币种基准")}</small>
        </div>
        <div className="sq-track-kpi">
          <span>区间最大回撤</span>
          <strong className={ddVal != null && ddVal > 0 ? "down" : ""}>
            {ddVal != null ? (ddVal === 0 ? "0.00%" : `-${ddVal.toFixed(2)}%`) : "—"}
          </strong>
          <small>{ddVal != null ? "无中间断档交易日" : (perf?.reason ?? "缺连续净值")}</small>
        </div>
      </div>

      {pts.length ? (
        <div className="sq-track-chart" ref={chartRef} role="img" aria-label="基金累计收益与回撤"/>
      ) : (
        <div className="sq-empty-inline"><span>{perf?.reason ?? "该区间暂无连续同币种净值可绘制"}</span></div>
      )}
    </section>
  );
}

// ---------- 3. 持有人与公告 ----------
export function EtfHoldersSection({
  institution, holders, notices, noticeCategories, onLoadReports, sending,
}: {
  institution?: Model["Institution"] | null;
  holders: Record<string, Model["Report"][]>;
  notices: Model["Report"][];
  noticeCategories: Record<string, string>;
  onLoadReports: () => void;
  sending: boolean;
}) {
  const { theme } = useDisplay();
  const [filter, setFilter] = useState<"all" | "report" | "event">("all");
  const chartRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);

  const hist = useMemo(() => {
    const scope = institution?.scope;
    return Object.keys(holders)
      .filter(p => p.endsWith("06-30") || p.endsWith("12-31"))
      .sort()
      .map(p => {
        const batch = holders[p];
        const row = (scope ? batch.find(r => r.metric === "institution" && r.item === scope) : undefined)
          ?? batch.find(r => r.metric === "institution");
        return { period: p, label: periodLabel(p), pct: toNum(row?.value) };
      })
      .filter((h): h is { period: string; label: string; pct: number } => h.pct != null);
  }, [holders, institution?.scope]);

  useLayoutEffect(() => {
    if (!hist.length || !chartRef.current) return;
    const host = chartRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    return () => { ro.disconnect(); inst.dispose(); instRef.current = null; };
  }, [hist.length > 0]);

  useEffect(() => {
    const inst = instRef.current;
    const host = chartRef.current;
    if (!inst || !host || !hist.length) return;
    const accentC = cssVar(host, "accent"), mutedC = cssVar(host, "muted"), lineC = cssVar(host, "line");
    inst.setOption({
      animation: false,
      tooltip: { trigger: "axis", confine: true, valueFormatter: (v: unknown) => `${v}%` },
      grid: { top: 12, right: 12, bottom: 22, left: 38 },
      xAxis: { type: "category", data: hist.map(h => h.label), axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } } },
      yAxis: { type: "value", min: 0, max: 100, interval: 25, axisLabel: { color: mutedC, fontSize: 11, formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: lineC, type: "dashed" } } },
      series: [{ type: "bar", barMaxWidth: 24, itemStyle: { color: accentC, borderRadius: [2, 2, 0, 0] }, data: hist.map(h => Number(h.pct.toFixed(2))) }],
    }, { notMerge: true });
  }, [theme, hist]);

  if (!institution && !notices.length) {
    return (
      <div id="etf-holders" data-anchor-sec className="sq-two-col holders">
        <section className="sq-card" style={{ gridColumn: "1 / -1" }}>
          <div className="sq-card-head"><h3>持有人与公告</h3></div>
          <div className="sq-empty-inline">
            <strong>尚未加载持有人结构与公告索引</strong>
            <button type="button" className="outline-button" disabled={sending} onClick={onLoadReports}
              style={{ minHeight: 26, fontSize: 12, marginTop: 4 }}>按需加载定期报告</button>
          </div>
        </section>
      </div>
    );
  }

  const instPct = toNum(institution?.values?.institution);
  const personalPct = toNum(institution?.values?.personal);
  const instShares = toNum(institution?.values?.institution_shares);
  const pctDelta = toNum(institution?.pct_delta);
  const sharesDelta = toNum(institution?.change_shares);

  const filteredNotices = filter === "all" ? notices : notices.filter(n => {
    const cat = n.disclosure_url ? noticeCategories[n.disclosure_url] : "other";
    return cat === filter;
  });

  return (
    <div id="etf-holders" data-anchor-sec className="sq-two-col holders">
      <section className="sq-card">
        <div className="sq-card-head">
          <h3>份额持有人结构（已归并联接基金）</h3>
          <span className="sq-meta">{institution?.period_label ?? "—"}</span>
        </div>
        {institution && instPct != null ? (
          <>
            <div className="sq-holder-hero numeric">
              <div className="sq-ring" style={{ ["--pct" as string]: `${instPct}%` }}>
                <span>{instPct.toFixed(1)}%</span>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <strong style={{ fontSize: "var(--text-md)" }}>
                  机构占比 {instPct.toFixed(1)}%{personalPct != null ? `（个人 ${personalPct.toFixed(1)}%）` : ""}
                </strong>
                <span className="sq-meta">
                  较上期 <b className={tone(pctDelta)}>{pctDelta != null ? `${signPrefix(pctDelta)}${pctDelta.toFixed(1)} pct` : "—"}</b>
                  {" · "}机构份额 <strong>{fmtShares(instShares)}</strong>
                </span>
                <span className="sq-meta">
                  份额变化 <b className={tone(sharesDelta)}>{fmtShares(sharesDelta, true)}</b>
                  {institution.basis && <> · <Link url={institution.basis}>报告原文 ↗</Link></>}
                </span>
              </div>
            </div>
            {hist.length > 0 && <div className="sq-holder-chart" ref={chartRef} role="img" aria-label="机构持仓占比趋势"/>}
          </>
        ) : <div className="sq-empty-inline"><span>暂无已入库中报/年报持有人结构</span></div>}
      </section>

      <section className="sq-card">
        <div className="sq-card-head">
          <h3>基金公告</h3>
          <div className="sq-kind-pills" role="group" aria-label="公告分类筛选">
            {([["all", "全部"], ["report", "定期报告"], ["event", "折算与分红"]] as const).map(([k, l]) => (
              <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>
            ))}
          </div>
        </div>
        {filteredNotices.length ? (
          <div className="sq-notice-list">
            {filteredNotices.map(n => {
              const cat = n.disclosure_url ? noticeCategories[n.disclosure_url] : "other";
              const tag = cat === "report" ? "定期报告" : cat === "event" ? "折算/分红" : "公告";
              return (
                <div className="sq-notice-item" key={(n.disclosure_url ?? "") + n.item + n.as_of_date}>
                  <div className="sq-notice-main">
                    <span className="sq-notice-date numeric">{n.published_at?.slice(0, 10) ?? n.as_of_date}</span>
                    <span className={`sq-pill${cat === "event" ? " warn" : ""}`}>{tag}</span>
                    <span className="sq-notice-title">{n.text_value ?? n.item}</span>
                  </div>
                  {n.disclosure_url && <Link url={n.disclosure_url}>原文 ↗</Link>}
                </div>
              );
            })}
          </div>
        ) : <div className="sq-empty-inline"><span>该分类下暂无公告</span></div>}
      </section>
    </div>
  );
}

// ---------- 4. 基金档案 ----------
export function EtfProfileSection({
  sid, profile, summary,
}: {
  sid: string; profile: Record<string, Model["Report"]>; summary: Model["EtfSummary"];
}) {
  const rows: [string, string][] = PROFILE_LABELS
    .filter(([k]) => profile[k]?.text_value)
    .map(([k, label]) => [label, profile[k].text_value!]);

  if (!rows.length) {
    rows.push(
      ["基金全称", summary.name],
      ["证券代码", sid],
      ["跟踪标的", summary.tracking_index ?? "—"],
      ["上市日", summary.listed ?? "—"],
    );
  }
  rows.push(["所属观察池", summary.pools.length ? summary.pools.map(p => p.name).join("、") : "未入池"]);

  return (
    <section id="etf-profile" data-anchor-sec className="sq-card">
      <div className="sq-card-head">
        <h3>基金档案</h3>
        <span className="sq-meta">来源：麦蕊 jj/jjgk</span>
      </div>
      <dl className="sq-profile-grid numeric">
        {rows.map(([k, v]) => (
          <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
        ))}
      </dl>
    </section>
  );
}
