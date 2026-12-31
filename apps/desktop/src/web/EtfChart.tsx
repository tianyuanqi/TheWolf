import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { init } from "echarts/core";
import type { DataZoomComponentOption } from "echarts/components";
import { useDisplay } from "../Workspace";
import type { Model } from "./client";
import { bindChartDateRangeWheel, resolveBound } from "./chartWheel";
import {
  cssVar, ensureIndexVisible, findCustomWindow, fmtNum, fmtPct, fmtShares, fmtYi, shortDate,
  toNum, tone, windowForDates, type DateWindow, type RangePreset,
} from "./lookupView";

type Props = {
  sid: string;
  rows: Model["Daily"][];
  totals: Record<string, Model["Total"]>;
  summary: Model["EtfSummary"];
};

type MainMode = "price-nav" | "shares-price";
type SubLayer = "flow" | "diff" | "turnover" | "premium";

export function EtfChart({ sid, rows, totals, summary }: Props) {
  const { theme } = useDisplay();
  const [mainMode, setMainMode] = useState<MainMode>("price-nav");
  const [subLayer, setSubLayer] = useState<SubLayer>("flow");
  const [range, setRange] = useState<RangePreset>("12");
  const [custom, setCustom] = useState<{ start: string; end: string } | null>(null);
  const [pinned, setPinned] = useState("");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [rangeError, setRangeError] = useState("");

  const hostRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ReturnType<typeof init> | null>(null);
  const dates = useMemo(() => rows.map(r => r.date), [rows]);
  const navPlot = useMemo(() => {
    const values = rows.map(r => toNum(r.unit_nav));
    const currencies = rows.flatMap((r, i) => values[i] == null ? [] : [r.nav_currency || "CNY"]);
    const currency = summary.latest_nav_currency || currencies.at(-1) || "CNY";
    const comparable = values.map((v, i) => (rows[i].nav_currency || "CNY") === currency ? v : null);
    // 不跨币种连线。左右都没有可比净值的单日用圆点保留。
    const data = comparable.map((value, i) =>
      value != null && comparable[i - 1] == null && comparable[i + 1] == null ? { value, symbol: "circle" } : value);
    return { currency, mixed: new Set(currencies).size > 1, rightAxis: currency !== "CNY", data };
  }, [rows, summary.latest_nav_currency]);
  const [visible, setVisible] = useState<DateWindow>(() => windowForDates(dates, "12", null));
  const drawnRef = useRef<DateWindow>(visible);
  const resetKey = `${sid}:${dates.length > 0 ? 1 : 0}`;
  const prevResetRef = useRef("");
  const prevTailRef = useRef({ len: dates.length, last: dates.at(-1) ?? "" });

  useEffect(() => {
    const lastDate = dates.at(-1) ?? "";
    const prev = prevTailRef.current;
    if (prevResetRef.current !== resetKey) {
      prevResetRef.current = resetKey;
      const next = windowForDates(dates, range, custom);
      drawnRef.current = next;
      setVisible(next);
      setPinned("");
    } else if (dates.length > 0) {
      const wasAtTail = prev.len > 0 && drawnRef.current.end >= prev.len - 1;
      if (range !== "custom" && wasAtTail && (lastDate !== prev.last || dates.length > prev.len)) {
        const next = windowForDates(dates, range, custom);
        drawnRef.current = next;
        setVisible(next);
      } else if (drawnRef.current.end >= dates.length) {
        const clamped = { start: Math.min(drawnRef.current.start, dates.length - 1), end: dates.length - 1 };
        drawnRef.current = clamped;
        setVisible(clamped);
      }
    }
    prevTailRef.current = { len: dates.length, last: lastDate };
  }, [resetKey, dates.length, dates.at(-1)]);

  useEffect(() => {
    setHoverIdx(null);
    if (!pinned || !dates.length) return;
    const idx = dates.indexOf(pinned);
    if (idx < 0) return;
    const next = ensureIndexVisible(drawnRef.current, idx, dates.length);
    if (next.start !== drawnRef.current.start || next.end !== drawnRef.current.end) {
      drawnRef.current = next;
      setVisible(next);
      if (instRef.current) {
        instRef.current.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: next.start, endValue: next.end });
      }
    }
  }, [pinned, dates]);

  const latestRef = useRef({ dates, pinned });
  latestRef.current = { dates, pinned };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const inField = e.target instanceof HTMLElement && e.target.closest("input, select, textarea");
      if (e.key === "Escape") {
        document.querySelectorAll<HTMLDetailsElement>(".sq-toolbar details[open]").forEach(d => { d.open = false; });
        if (latestRef.current.pinned) setPinned("");
        return;
      }
      if (inField || !latestRef.current.pinned || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      const curDates = latestRef.current.dates;
      const idx = curDates.indexOf(latestRef.current.pinned);
      if (idx < 0) return;
      e.preventDefault();
      const next = Math.max(0, Math.min(curDates.length - 1, idx + (e.key === "ArrowRight" ? 1 : -1)));
      if (curDates[next]) setPinned(curDates[next]);
    };
    const onOutside = (e: MouseEvent) => {
      document.querySelectorAll<HTMLDetailsElement>(".sq-toolbar details[open]").forEach(d => {
        if (e.target instanceof Node && !d.contains(e.target)) d.open = false;
      });
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onOutside);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("click", onOutside);
    };
  }, []);

  const hasData = dates.length > 0;

  useLayoutEffect(() => {
    if (!hasData || !hostRef.current) return;
    const host = hostRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;

    const idxAt = (x: number, y: number) =>
      [0, 1].some(g => inst.containPixel({ gridIndex: g }, [x, y])) ? inst.convertFromPixel({ xAxisIndex: 0 }, x) : -1;

    inst.getZr().on("mousemove", e => {
      if (latestRef.current.pinned) return;
      const idx = idxAt(e.offsetX, e.offsetY);
      if (typeof idx === "number" && idx >= 0 && idx < latestRef.current.dates.length) setHoverIdx(idx);
    });
    inst.on("globalout", () => { if (!latestRef.current.pinned) setHoverIdx(null); });
    inst.getZr().on("click", e => {
      const idx = idxAt(e.offsetX, e.offsetY);
      const d = typeof idx === "number" ? latestRef.current.dates[idx] : undefined;
      if (!d) return;
      setPinned(prev => prev === d ? "" : d);
    });
    let frame = 0;
    inst.on("datazoom", () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const dz = (inst.getOption().dataZoom as DataZoomComponentOption[] | undefined)?.[0];
        const curDates = latestRef.current.dates;
        if (!dz || !curDates.length) return;
        const s = resolveBound(dz.startValue, dz.start, curDates, 0);
        const e = Math.max(s, resolveBound(dz.endValue, dz.end, curDates, curDates.length - 1));
        if (s === drawnRef.current.start && e === drawnRef.current.end) return;
        drawnRef.current = { start: s, end: e };
        setVisible(drawnRef.current);
        setRange("custom");
      });
    });

    const unbind = bindChartDateRangeWheel(host, inst, {
      getDates: () => latestRef.current.dates,
      sliderZonePx: 30, leftPad: 48, rightPad: 44, minSpan: 1,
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
  }, [hasData]);

  useEffect(() => {
    const inst = instRef.current;
    const host = hostRef.current;
    if (!inst || !host || !dates.length) return;

    const upC = cssVar(host, "up"), downC = cssVar(host, "down"), lineC = cssVar(host, "line");
    const mutedC = cssVar(host, "muted"), accentC = cssVar(host, "accent"), ma5C = cssVar(host, "ma5");
    const warnC = cssVar(host, "warning"), warnBg = cssVar(host, "warning-bg"), barC = cssVar(host, "bar");
    const accentSoft = cssVar(host, "accent-soft");

    const markLines: Record<string, unknown>[] = [];
    if (pinned && dates.includes(pinned)) {
      markLines.push({ xAxis: pinned, lineStyle: { color: accentC, width: 1.2 }, label: { show: false } });
    }
    summary.conversions.forEach(c => {
      if (dates.includes(c.date)) {
        markLines.push({
          xAxis: c.date,
          lineStyle: { color: warnC, width: 1.2, type: "dashed" },
          label: {
            show: true, position: "end", rotate: 0, align: "center", distance: 4,
            formatter: `已折算 ×${c.ratio}`, color: warnC, fontSize: 10,
            backgroundColor: warnBg, padding: [2, 6], borderRadius: 3,
          },
        });
      }
    });

    const splitUpperAxis = mainMode === "shares-price" || navPlot.rightAxis;

    const upperY = mainMode === "price-nav"
      ? (navPlot.rightAxis
        ? [
            { type: "value", scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: accentC, fontSize: 11 }, splitLine: { lineStyle: { color: lineC } } },
            { type: "value", scale: true, gridIndex: 0, splitNumber: 4, position: "right", axisLabel: { color: ma5C, fontSize: 11, formatter: (v: number) => `${v}` }, splitLine: { show: false } },
          ]
        : [{ type: "value", scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: mutedC, fontSize: 11 }, splitLine: { lineStyle: { color: lineC } } }])
      : [
          { type: "value", scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: accentC, fontSize: 11, formatter: (v: number) => `${v}亿` }, splitLine: { lineStyle: { color: lineC } } },
          { type: "value", scale: true, gridIndex: 0, splitNumber: 4, position: "right", axisLabel: { color: ma5C, fontSize: 11 }, splitLine: { show: false } },
        ];

    const upperS = mainMode === "price-nav"
      ? [
          { id: "u-close", type: "line", xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.7, color: accentC }, markLine: { silent: true, symbol: "none", data: markLines }, data: rows.map(r => toNum(r.close)) },
          {
            id: "u-nav", type: "line", xAxisIndex: 0, yAxisIndex: navPlot.rightAxis ? 1 : 0,
            data: navPlot.data, connectNulls: false, showAllSymbol: true, symbol: "none", symbolSize: 5,
            itemStyle: { color: ma5C }, lineStyle: { width: 1.4, type: "dashed", color: ma5C },
          },
        ]
      : [
          { id: "u-shares", type: "line", xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.7, color: accentC }, areaStyle: { color: accentC, opacity: 0.08 }, markLine: { silent: true, symbol: "none", data: markLines }, data: rows.map(r => { const s = toNum(r.shares); return s == null ? null : Number((s / 1e8).toFixed(2)); }) },
          { id: "u-price", type: "line", xAxisIndex: 0, yAxisIndex: 1, showSymbol: false, lineStyle: { width: 1.5, color: ma5C }, data: rows.map(r => toNum(r.close)) },
        ];

    const subIdx = upperY.length;
    const lowerS = (subLayer === "flow" || subLayer === "diff")
      ? [{
          id: "l-bar", type: "bar", xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8,
          data: rows.map(r => {
            const raw = subLayer === "flow" ? toNum(r.flow_yuan) : toNum(r.comparable_difference);
            if (raw == null) return null;
            const v = Number((raw / 1e8).toFixed(2));
            return { value: v, itemStyle: { color: v >= 0 ? upC : downC, opacity: 0.78 } };
          }),
        }]
      : subLayer === "turnover"
      ? [
          { id: "l-amt", type: "bar", xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8, itemStyle: { color: barC, opacity: 0.65 }, data: rows.map(r => { const a = toNum(r.amount_yuan); return a == null ? null : Number((a / 1e8).toFixed(2)); }) },
          { id: "l-amt-ma", type: "line", xAxisIndex: 1, yAxisIndex: subIdx, showSymbol: false, lineStyle: { width: 1.3, color: ma5C }, data: summary.amount_ma20.map(v => { const n = toNum(v); return n == null ? null : Number((n / 1e8).toFixed(2)); }) },
        ]
      : [{
          id: "l-prem", type: "bar", xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8,
          data: rows.map(r => {
            const p = toNum(r.premium_pct);
            return p == null ? null : { value: Number(p.toFixed(2)), itemStyle: { color: p >= 0 ? upC : downC, opacity: 0.72 } };
          }),
        }];

    inst.setOption({
      animation: false,
      axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: mutedC, type: "dashed", width: 1 } },
      tooltip: { trigger: "axis", showContent: false },
      grid: [
        { top: 22, left: 48, right: splitUpperAxis ? 48 : 26, height: "52%" },
        { top: "69%", left: 48, right: splitUpperAxis ? 48 : 26, height: "18%" },
      ],
      xAxis: [
        { type: "category", data: dates, gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
        { type: "category", data: dates, gridIndex: 1, axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
      ],
      yAxis: [
        ...upperY,
        {
          type: "value", scale: true, gridIndex: 1, splitNumber: 2,
          axisLabel: { color: mutedC, fontSize: 11, formatter: (v: number) => subLayer === "premium" ? `${v}%` : String(v) },
          splitLine: { lineStyle: { color: lineC, type: "dashed" } },
        },
      ],
      dataZoom: [{
        type: "slider", xAxisIndex: [0, 1], bottom: 3, height: 18,
        startValue: Math.min(drawnRef.current.start, dates.length - 1),
        endValue: Math.min(drawnRef.current.end, dates.length - 1),
        brushSelect: false, borderColor: lineC, fillerColor: accentSoft,
        handleStyle: { color: accentC, borderColor: accentC }, textStyle: { color: mutedC, fontSize: 10 },
      }],
      series: [...upperS, ...lowerS],
    }, { replaceMerge: ["series", "yAxis"] });
  }, [theme, rows, dates, pinned, mainMode, subLayer, summary.conversions, summary.amount_ma20, navPlot]);

  const applyWindow = (next: DateWindow, nextPreset: RangePreset) => {
    setHoverIdx(null);
    if (pinned && (pinned < dates[next.start] || pinned > dates[next.end])) setPinned("");
    drawnRef.current = next;
    setVisible(next);
    setRange(nextPreset);
    if (instRef.current) {
      instRef.current.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: next.start, endValue: next.end });
    }
  };

  const closeClosest = (el: HTMLElement) => {
    const det = el.closest("details");
    if (det) det.open = false;
  };

  const activeIdx = pinned ? dates.indexOf(pinned) : (hoverIdx != null ? hoverIdx : Math.min(visible.end, rows.length - 1));
  const activeRow = activeIdx >= 0 ? rows[activeIdx] : rows.at(-1);

  const formatNav = (row: Model["Daily"]) => {
    const currency = row.nav_currency || "CNY";
    const showCurrency = row.unit_nav != null && (navPlot.mixed || currency !== "CNY");
    return fmtNum(row.unit_nav, 4) + (showCurrency ? ` ${currency}` : "");
  };

  const recent10 = useMemo(() => rows.filter(r => toNum(r.flow_yuan) != null).slice(-10), [rows]);
  const max10 = useMemo(() => Math.max(...recent10.map(r => Math.abs(toNum(r.flow_yuan) ?? 0)), 1), [recent10]);
  const auditRows = useMemo(() => [...rows].reverse().slice(0, 25), [rows]);

  const flowVal = toNum(summary.latest_flow_yuan);
  const subLabels: Record<SubLayer, string> = {
    flow: "每日净申赎(亿)", diff: "可比份额差(亿份)", turnover: "成交额与20日均(亿)", premium: "折溢价率(%)",
  };

  return (
    <div id="etf-overview" data-anchor-sec>
      <div className="sq-two-col etf-top">
        <section className="sq-card">
          <div className="sq-toolbar">
            <div className="sq-toolbar-left">
              <div className="segmented" role="group" aria-label="ETF 主图模式">
                <button type="button" aria-pressed={mainMode === "price-nav"} onClick={() => setMainMode("price-nav")}>价格与净值</button>
                <button type="button" aria-pressed={mainMode === "shares-price"} onClick={() => setMainMode("shares-price")}>份额与价格背离</button>
              </div>
              <div className="range-group" role="group" aria-label="ETF 显示区间">
                {([["1", "1月"], ["3", "3月"], ["6", "6月"], ["12", "1年"]] as const).map(([k, l]) => (
                  <button key={k} type="button" aria-pressed={range === k}
                    onClick={() => applyWindow(windowForDates(dates, k, null), k)}>{l}</button>
                ))}
                <details className={`tool-popover${range === "custom" || range === "all" ? " has-active" : ""}`}>
                  <summary>自选 ▾</summary>
                  <form className="tool-popover-panel align-left" noValidate onSubmit={e => {
                    e.preventDefault();
                    const fd = new FormData(e.currentTarget);
                    const s = String(fd.get("start") || ""), end = String(fd.get("end") || "");
                    if (!s || !end || s > end) { setRangeError("起始日期不能晚于结束日期"); return; }
                    const hit = findCustomWindow(dates, s, end);
                    if (!hit) { setRangeError("所选日期区间内无有效交易日"); return; }
                    setRangeError("");
                    setCustom({ start: s, end });
                    applyWindow(hit, "custom");
                    closeClosest(e.currentTarget);
                  }}>
                    <div className="popover-head">
                      <span>手动选择区间</span>
                      <button type="button" onClick={e => closeClosest(e.currentTarget)}>收起</button>
                    </div>
                    <div className="popover-date-row">
                      <input type="date" name="start" aria-label="开始日期" min={dates[0]} max={dates.at(-1)}
                        defaultValue={dates[visible.start] ?? ""} key={`es-${dates[visible.start]}`}/>
                      <span>—</span>
                      <input type="date" name="end" aria-label="结束日期" min={dates[0]} max={dates.at(-1)}
                        defaultValue={dates[visible.end] ?? ""} key={`ee-${dates[visible.end]}`}/>
                    </div>
                    {rangeError && <span className="sq-meta" style={{ color: "var(--warning)" }}>{rangeError}</span>}
                    <div className="popover-actions">
                      <button type="button" className="outline-button" onClick={e => {
                        setRangeError("");
                        applyWindow({ start: 0, end: Math.max(0, dates.length - 1) }, "all");
                        closeClosest(e.currentTarget);
                      }}>全部历史</button>
                      <button type="submit" className="popover-primary-btn">应用区间</button>
                    </div>
                  </form>
                </details>
              </div>
            </div>
            <select className="cockpit-select" aria-label="ETF 副图指标" value={subLayer}
              onChange={e => setSubLayer(e.target.value as SubLayer)}>
              <option value="flow">净申赎估算</option>
              <option value="diff">可比份额差</option>
              <option value="turnover">成交额与20日均</option>
              <option value="premium">收盘折溢价率</option>
            </select>
          </div>

          <div className="sq-pin-bar" data-pinned={String(Boolean(pinned))} role="status">
            <div className="sq-pin-info numeric">
              {activeRow ? (
                <>
                  {pinned ? <span className="pin-tag">● 已锁定 {activeRow.date}</span> : <strong>{activeRow.date}</strong>}
                  <span>收 <b>{fmtNum(activeRow.close, 3)}</b></span>
                  <span>净值 <b>{formatNav(activeRow)}</b></span>
                  <span>折溢价 <b className={tone(activeRow.premium_pct)}>{fmtPct(activeRow.premium_pct)}</b></span>
                  <span>份额 <b>{fmtShares(activeRow.shares)}</b></span>
                  <span>申赎 <b className={tone(activeRow.flow_yuan)}>{fmtYi(activeRow.flow_yuan, 2, true)}</b></span>
                  {activeRow.ratio != null && toNum(activeRow.ratio) !== 1 && <span className="sq-pill warn">已折算 ×{activeRow.ratio}</span>}
                </>
              ) : <span className="muted">暂无 ETF 日值数据</span>}
            </div>
            <div className="sq-pin-actions">
              <span className="pin-idle-hint">单击锁定交易日</span>
              <button type="button" className="pin-btn-ghost pin-only" onClick={() => setPinned("")}>解锁 (Esc)</button>
            </div>
          </div>

          <div className="sq-ma-strip">
            <span className="ma-values">
              {mainMode === "price-nav" ? (
                <>
                  <span><i className="sq-legend-swatch" style={{ background: "var(--accent)" }}/>场内收盘（元{navPlot.rightAxis ? "·左轴" : ""}）</span>
                  <span><i className="sq-legend-swatch dashed" style={{ color: "var(--ma5)" }}/>单位净值{navPlot.rightAxis ? `（${navPlot.currency}·右轴独立标尺）` : ""}</span>
                  {navPlot.mixed && <span className="sq-pill warn">含多币种净值 · 仅绘 {navPlot.currency}，原值见核对表</span>}
                </>
              ) : (
                <>
                  <span><i className="sq-legend-swatch" style={{ background: "var(--accent)" }}/>总份额(左轴·亿份)</span>
                  <span><i className="sq-legend-swatch" style={{ background: "var(--ma5)" }}/>收盘价(右轴)</span>
                </>
              )}
              {summary.conversions.map(c => (
                <span key={c.date} className="sq-pill warn">折算 {c.date} ×{c.ratio}</span>
              ))}
            </span>
            <span className="numeric">副图：{subLabels[subLayer]}</span>
          </div>

          {hasData ? (
            <div className="sq-chart-host etf-tall" ref={hostRef} role="img" aria-label="ETF 走势"/>
          ) : (
            <div className="sq-empty-inline"><strong>暂无 ETF 日值</strong></div>
          )}

          <div className="sq-chart-foot">
            <span>单击锁定并同步下方核对表 · ← → 微调 · 触控板双指捏合/左右滑调区间</span>
            <span className="numeric">
              {dates.length ? `窗口：${dates[Math.min(visible.start, dates.length - 1)]} 至 ${dates[Math.min(visible.end, dates.length - 1)]}` : "—"}
            </span>
          </div>
        </section>

        {/* 右侧稳态份额与申赎估算卡 */}
        <section className="sq-card">
          <div className="sq-card-head">
            <h3>份额与净申赎估算</h3>
            <span className="sq-meta numeric">{summary.latest_flow_date ?? "—"}</span>
          </div>
          <div className="sq-flow-hero numeric">
            <strong className={tone(summary.latest_flow_yuan)}>{fmtYi(summary.latest_flow_yuan, 2, true)}</strong>
            <span className="sq-meta">
              {flowVal == null ? "暂无有效申赎" : flowVal > 0 ? "当日净申购" : flowVal < 0 ? "当日净赎回" : "当日持平"}
            </span>
          </div>
          <div className="sq-flow-boxes numeric">
            {[5, 20, 60].map(n => {
              const t = totals[String(n)];
              return (
                <div className="sq-flow-box" key={n}>
                  <span>近 {n} 日</span>
                  <strong className={tone(t?.amount_yuan)}>{fmtYi(t?.amount_yuan, 1, true)}</strong>
                  <small>{t ? `${t.valid_days}/${t.target_days}日` : `0/${n}日`}</small>
                </div>
              );
            })}
          </div>
          <div className="sq-meta" style={{ fontSize: 11 }}>近 10 个有效交易日净申赎</div>
          <div className="sq-flow-bars">
            {recent10.map(r => {
              const val = toNum(r.flow_yuan) ?? 0;
              const h = Math.max(6, Math.round(Math.abs(val) / max10 * 48));
              return (
                <i key={r.date} className={tone(val)} style={{ ["--h" as string]: `${h}%` }}
                  title={`${r.date}: ${fmtYi(val, 2, true)}`}/>
              );
            })}
          </div>
          <div className="sq-mini-facts numeric">
            <div>
              <span>日终总份额</span>
              <strong>{fmtShares(summary.latest_flow_shares ?? summary.latest_shares)}</strong>
            </div>
            <div><span>可比份额差</span><strong className={tone(summary.latest_comp_diff)}>{fmtShares(summary.latest_comp_diff, true)}</strong></div>
            {summary.latest_comp_diff == null && summary.latest_raw_diff != null && (
              <div><span>原始份额差</span><strong className={tone(summary.latest_raw_diff)}>{fmtShares(summary.latest_raw_diff, true)}</strong></div>
            )}
            <div>
              <span>折算核验</span>
              <strong>
                {summary.latest_reason
                  ? <span className="sq-pill warn">{summary.latest_reason}</span>
                  : summary.conversions.length
                    ? `${summary.conversions.at(-1)!.date} 已核实 ×${summary.conversions.at(-1)!.ratio}`
                    : "无待核折算"}
              </strong>
            </div>
            <div>
              <span>行情 / 净值最新日</span>
              <strong>{shortDate(summary.latest_price_date)} / {shortDate(summary.latest_nav_date)}</strong>
            </div>
          </div>
        </section>
      </div>

      {/* 底部默认折叠逐日原始核对表 */}
      <details className="sq-fold">
        <summary>
          <span className="sq-fold-left">
            <span className="sq-caret">▶</span>展开逐日原始核对表
            <span className="sq-meta numeric">最近 {auditRows.length} 个交易日 · 点击任意行锁定图表</span>
          </span>
          <span className="sq-meta numeric">
            最新有效申赎 <strong className={tone(summary.latest_flow_yuan)}>{fmtYi(summary.latest_flow_yuan, 2, true)}</strong>
          </span>
        </summary>
        <div className="sq-fold-body">
          <div className="sq-table-wrap">
            <table className="sq-table numeric">
              <thead>
                <tr>
                  <th>交易日</th><th>收盘</th><th>单位净值</th><th>折溢价</th><th>成交额</th>
                  <th>规模估算</th><th>日终份额</th><th>原始份额差</th><th>可比份额差</th><th>净申赎估算</th><th>状态</th>
                </tr>
              </thead>
              <tbody>
                {auditRows.map(r => {
                  const navErr = summary.nav_errors?.[r.date];
                  const navUnpub = summary.nav_unpublished?.includes(r.date);
                  return (
                    <tr key={r.date} className={pinned === r.date ? "selected" : ""} style={{ cursor: "pointer" }}
                      onClick={() => setPinned(prev => prev === r.date ? "" : r.date)}>
                      <td><strong>{r.date}</strong></td>
                      <td>{fmtNum(r.close, 3)}</td>
                      <td>{formatNav(r)}</td>
                      <td className={tone(r.premium_pct)}>{fmtPct(r.premium_pct)}</td>
                      <td>{fmtYi(r.amount_yuan)}</td>
                      <td>{fmtYi(r.estimated_assets, 1)}</td>
                      <td>{fmtShares(r.shares)}</td>
                      <td className={tone(r.raw_difference)}>{fmtShares(r.raw_difference, true)}</td>
                      <td className={tone(r.comparable_difference)}>{fmtShares(r.comparable_difference, true)}</td>
                      <td className={tone(r.flow_yuan)}><strong>{fmtYi(r.flow_yuan, 2, true)}</strong></td>
                      <td>
                        {r.ratio != null && toNum(r.ratio) !== 1 ? <span className="sq-pill warn">已折算 ×{r.ratio}</span>
                          : r.reason ? <span className="sq-pill warn">{r.reason}</span>
                          : r.unit_nav == null
                            ? (navErr ? <span className="sq-pill warn">{navErr}</span>
                              : navUnpub ? <span className="sq-pill">净值未发布</span>
                              : <span className="sq-pill">缺净值</span>)
                            : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </details>
    </div>
  );
}
