import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { init } from "echarts/core";
import type { DataZoomComponentOption } from "echarts/components";
import { useDisplay } from "../Workspace";
import type { Model, Period } from "./client";
import { bindChartDateRangeWheel, resolveBound } from "./chartWheel";
import { Sources } from "./shared";
import {
  DEFAULT_PRICE_MA, DEFAULT_SUB_MA, MA_PERIODS, cssVar, ensureIndexVisible, findCustomWindow,
  fmtNum, fmtPct, fmtYi, toNum, tone, windowForDates, type DateWindow, type RangePreset,
} from "./lookupView";

type Props = {
  sid: string;
  chart: Model["Chart"];
  turnoverBars: Model["TurnoverPoint"][];
  anchors: Model["StockAnchors"];
  period: Period;
  loadedPeriod: Period;
  onPeriod: (p: Period) => void;
  focus: string;
  onFocus: (date: string) => void;
  onSaveAnchor: (slot: "low" | "high", date: string | null) => void;
  savingAnchor: boolean;
};

type SubLayer = "turnover" | "amount" | "volume";
type ChartInst = ReturnType<typeof init>;

export function StockChart({
  sid, chart, turnoverBars, anchors, period, loadedPeriod, onPeriod, focus, onFocus, onSaveAnchor, savingAnchor,
}: Props) {
  const { theme } = useDisplay();
  const [range, setRange] = useState<RangePreset>("12");
  const [custom, setCustom] = useState<{ start: string; end: string } | null>(null);
  const [subLayer, setSubLayer] = useState<SubLayer>("turnover");
  const [priceMa, setPriceMa] = useState<number[]>([...DEFAULT_PRICE_MA]);
  const [subMa, setSubMa] = useState<number[]>([...DEFAULT_SUB_MA]);
  const [showTurnMa20, setShowTurnMa20] = useState(true);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [rangeError, setRangeError] = useState("");

  const hostRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<ChartInst | null>(null);

  const paused = Boolean(focus && chart.suspended_on && chart.suspended_on === focus);
  const barByDate = useMemo(() => new Map(chart.bars.map(b => [b.date, b])), [chart.bars]);
  const turnByDate = useMemo(() => new Map(turnoverBars.map(t => [t.date, t])), [turnoverBars]);
  const dates = useMemo(() => {
    const list = chart.bars.map(b => b.date);
    if (paused && focus && !barByDate.has(focus)) {
      list.push(focus);
      list.sort();
    }
    return list;
  }, [chart.bars, paused, focus, barByDate]);

  const hasTradable = useMemo(() => turnoverBars.some(t => t.turnover_pct != null), [turnoverBars]);

  const [visible, setVisible] = useState<DateWindow>(() => windowForDates(dates, "12", null));
  const drawnRef = useRef<DateWindow>(visible);

  // 1. 切换标的/周期/首次有数时重置；2. 新增最新交易日且用户贴着末端浏览时自动前移；3. 用户主动停在历史窗口时保留
  const resetKey = `${sid}:${loadedPeriod}:${dates.length > 0 ? 1 : 0}`;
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

  function moveWindow(next: DateWindow) {
    drawnRef.current = next;
    setVisible(next);
    instRef.current?.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: next.start, endValue: next.end });
  }

  // 锁日变化时清除残留悬停点，并确保选中的日期自动滚入可见区间
  useEffect(() => {
    setHoverIdx(null);
    if (!focus || !dates.length) return;
    const idx = dates.indexOf(focus);
    if (idx < 0) return;
    const next = ensureIndexVisible(drawnRef.current, idx, dates.length);
    if (next.start !== drawnRef.current.start || next.end !== drawnRef.current.end) {
      moveWindow(next);
    }
  }, [focus, dates]);

  const latestRef = useRef({ dates, focus, onFocus });
  latestRef.current = { dates, focus, onFocus };

  // 键盘 ← → 按全部相邻交易日微调锁日并随动视窗，Esc 解锁
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const inField = e.target instanceof HTMLElement && e.target.closest("input, select, textarea");
      if (e.key === "Escape") {
        document.querySelectorAll<HTMLDetailsElement>(".sq-toolbar details[open]").forEach(d => { d.open = false; });
        if (latestRef.current.focus) latestRef.current.onFocus("");
        return;
      }
      if (inField || !latestRef.current.focus || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      const curDates = latestRef.current.dates;
      const idx = curDates.indexOf(latestRef.current.focus);
      if (idx < 0) return;
      e.preventDefault();
      const next = Math.max(0, Math.min(curDates.length - 1, idx + (e.key === "ArrowRight" ? 1 : -1)));
      if (curDates[next]) latestRef.current.onFocus(curDates[next]);
    };
    const onOutsideClick = (e: MouseEvent) => {
      document.querySelectorAll<HTMLDetailsElement>(".sq-toolbar details[open]").forEach(d => {
        if (e.target instanceof Node && !d.contains(e.target)) d.open = false;
      });
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onOutsideClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("click", onOutsideClick);
    };
  }, []);

  const hasData = dates.length > 0;

  // 挂载单一 ECharts 画布实例并在选日/切周期时复用
  useLayoutEffect(() => {
    if (!hasData || !hostRef.current) return;
    const host = hostRef.current;
    const inst = init(host, null, { renderer: "canvas" });
    instRef.current = inst;

    const idxAt = (x: number, y: number) =>
      [0, 1].some(g => inst.containPixel({ gridIndex: g }, [x, y])) ? inst.convertFromPixel({ xAxisIndex: 0 }, x) : -1;

    inst.getZr().on("mousemove", e => {
      if (latestRef.current.focus) return;
      const idx = idxAt(e.offsetX, e.offsetY);
      if (typeof idx === "number" && idx >= 0 && idx < latestRef.current.dates.length) setHoverIdx(idx);
    });
    inst.on("globalout", () => { if (!latestRef.current.focus) setHoverIdx(null); });
    inst.getZr().on("click", e => {
      const idx = idxAt(e.offsetX, e.offsetY);
      const d = typeof idx === "number" ? latestRef.current.dates[idx] : undefined;
      if (!d) return;
      latestRef.current.onFocus(latestRef.current.focus === d ? "" : d);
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
      sliderZonePx: 30, leftPad: 46, rightPad: 26, minSpan: 1,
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

  // 渲染图表配置（只读后端均线、换手与锚点数值）
  useEffect(() => {
    const inst = instRef.current;
    const host = hostRef.current;
    if (!inst || !host || !dates.length) return;

    const upC = cssVar(host, "up"), downC = cssVar(host, "down"), lineC = cssVar(host, "line");
    const mutedC = cssVar(host, "muted"), accentC = cssVar(host, "accent"), ma5C = cssVar(host, "ma5");
    const surfC = cssVar(host, "surface"), accentSoft = cssVar(host, "accent-soft");

    const markLines: Record<string, unknown>[] = [];
    if (focus && dates.includes(focus)) {
      markLines.push({ xAxis: focus, lineStyle: { color: accentC, width: 1.2 }, label: { show: false } });
    }
    const lowClose = toNum(anchors.low_close);
    if (anchors.low_date && lowClose != null) {
      markLines.push({
        yAxis: lowClose,
        lineStyle: { color: accentC, width: 1, type: "dashed" },
        label: {
          show: true, position: "insideStartTop", formatter: `起点 ${lowClose.toFixed(2)}`,
          color: accentC, fontSize: 10, backgroundColor: surfC, padding: [1, 4], borderRadius: 2,
        },
      });
    }
    const highClose = toNum(anchors.high_close);
    if (anchors.high_date && highClose != null) {
      markLines.push({
        yAxis: highClose,
        lineStyle: { color: ma5C, width: 1, type: "dashed" },
        label: {
          show: true, position: "insideEndTop", formatter: `高点 ${highClose.toFixed(2)}`,
          color: ma5C, fontSize: 10, backgroundColor: surfC, padding: [1, 4], borderRadius: 2,
        },
      });
    }

    const subValues = dates.map(d => {
      const b = barByDate.get(d);
      if (!b) return null;
      if (subLayer === "turnover") return toNum(turnByDate.get(d)?.turnover_pct);
      if (subLayer === "amount") {
        const a = toNum(b.amount_yuan);
        return a == null ? null : a / 1e8;
      }
      const v = toNum(b.volume);
      return v == null ? null : v / 1e4;
    });

    const subSeries: Record<string, unknown>[] = [{
      id: "sub-bars", type: "bar", xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 8,
      data: dates.map((d, i) => {
        const v = subValues[i];
        const b = barByDate.get(d);
        if (v == null || !b) return null;
        const up = Number(b.close) >= Number(b.open);
        return { value: Number(v.toFixed(2)), itemStyle: { color: up ? upC : downC, opacity: 0.62 } };
      }),
    }];

    if (subLayer === "turnover" && showTurnMa20 && hasTradable) {
      subSeries.push({
        id: "turn-ma20", type: "line", xAxisIndex: 1, yAxisIndex: 1, showSymbol: false,
        lineStyle: { width: 1.3, type: "dashed", color: cssVar(host, "ma20") },
        data: dates.map(d => {
          const v = toNum(turnByDate.get(d)?.ma20);
          return v == null ? null : Number(v.toFixed(2));
        }),
      });
    } else if (subLayer !== "turnover") {
      subMa.forEach(n => {
        subSeries.push({
          id: `sub-ma-${n}`, type: "line", xAxisIndex: 1, yAxisIndex: 1, showSymbol: false,
          lineStyle: { width: 1.2, color: cssVar(host, `ma${n}`) },
          data: dates.map(d => {
            const b = barByDate.get(d);
            const map = subLayer === "amount" ? b?.amount_averages : b?.volume_averages;
            const raw = toNum(map?.[String(n)]);
            if (raw == null) return null;
            return Number((raw / (subLayer === "amount" ? 1e8 : 1e4)).toFixed(2));
          }),
        });
      });
    }

    inst.setOption({
      animation: false,
      axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: mutedC, type: "dashed", width: 1 } },
      tooltip: { trigger: "axis", showContent: false },
      grid: [
        { top: 10, left: 46, right: 26, height: "54%" },
        { top: "69%", left: 46, right: 26, height: "18%" },
      ],
      xAxis: [
        { type: "category", data: dates, gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
        { type: "category", data: dates, gridIndex: 1, axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
      ],
      yAxis: [
        { type: "value", scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: mutedC, fontSize: 11 }, splitLine: { lineStyle: { color: lineC } } },
        {
          type: "value", scale: true, gridIndex: 1, splitNumber: 2,
          axisLabel: { color: mutedC, fontSize: 11, formatter: (v: number) => subLayer === "turnover" ? `${v}%` : String(v) },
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
      series: [
        {
          id: "candles", type: "candlestick", xAxisIndex: 0, yAxisIndex: 0,
          itemStyle: { color: upC, color0: downC, borderColor: upC, borderColor0: downC },
          markLine: { silent: true, symbol: "none", data: markLines },
          data: dates.map(d => {
            const b = barByDate.get(d);
            return b ? [Number(b.open), Number(b.close), Number(b.low), Number(b.high)] : ["-", "-", "-", "-"];
          }),
        },
        ...priceMa.map(n => ({
          id: `pma-${n}`, type: "line", xAxisIndex: 0, yAxisIndex: 0, showSymbol: false,
          lineStyle: { width: 1.2, color: cssVar(host, `ma${n}`) },
          data: dates.map(d => {
            const v = toNum(barByDate.get(d)?.averages?.[String(n)]);
            return v == null ? null : Number(v.toFixed(2));
          }),
        })),
        ...subSeries,
      ],
    }, { replaceMerge: ["series"] });
  }, [theme, dates, barByDate, turnByDate, focus, anchors, subLayer, priceMa, subMa, showTurnMa20, hasTradable]);

  const applyWindow = (next: DateWindow, nextPreset: RangePreset) => {
    setHoverIdx(null);
    if (focus && (focus < dates[next.start] || focus > dates[next.end])) {
      onFocus("");
      // 解锁会移除临时插入的停牌日，右侧各日的下标随之前移一位。
      if (paused && !barByDate.has(focus) && focus < dates[next.start]) {
        next = { start: next.start - 1, end: next.end - 1 };
      }
    }
    setRange(nextPreset);
    moveWindow(next);
  };

  const returnToLatest = () => {
    onFocus("");
    setHoverIdx(null);
    const { start, end } = drawnRef.current;
    if (end < dates.length - 1) {
      // 解锁后的横轴只含实际 K 线，保持当前缩放跨度和预设。
      const last = chart.bars.length - 1;
      moveWindow({ start: Math.max(0, last - (end - start)), end: last });
    }
  };

  const anchorCount = [anchors.low_date, anchors.high_date].filter(Boolean).length;
  const activeDate = focus || (hoverIdx != null && dates[hoverIdx]) || dates[Math.min(visible.end, dates.length - 1)] || "";
  const activeBar = activeDate ? barByDate.get(activeDate) : undefined;
  const activeTurn = activeDate ? turnByDate.get(activeDate) : undefined;
  const showPaused = Boolean(paused && activeDate === focus);

  const closeClosest = (el: HTMLElement) => {
    const det = el.closest("details");
    if (det) det.open = false;
  };

  return (
    <section id="sec-overview" data-anchor-sec className="sq-card">
      <div className="sq-toolbar">
        <div className="sq-toolbar-left">
          <div className="segmented" role="group" aria-label="K 线周期">
            {([["day", "日 K"], ["week", "周 K"], ["month", "月 K"]] as const).map(([p, label]) => (
              <button key={p} type="button" aria-pressed={period === p}
                onClick={() => { onPeriod(p); onFocus(""); }}>{label}</button>
            ))}
          </div>
          <div className="range-group" role="group" aria-label="图表显示区间">
            {([["1", "1月"], ["3", "3月"], ["6", "6月"], ["12", "1年"]] as const).map(([k, label]) => (
              <button key={k} type="button" aria-pressed={range === k}
                onClick={() => applyWindow(windowForDates(dates, k, null), k)}>{label}</button>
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
                  <span>手动选择个股区间</span>
                  <button type="button" onClick={e => closeClosest(e.currentTarget)}>收起</button>
                </div>
                <div className="popover-date-row">
                  <input type="date" name="start" aria-label="开始日期" min={dates[0]} max={dates.at(-1)}
                    defaultValue={dates[visible.start] ?? ""} key={`s-${dates[visible.start]}`}/>
                  <span>—</span>
                  <input type="date" name="end" aria-label="结束日期" min={dates[0]} max={dates.at(-1)}
                    defaultValue={dates[visible.end] ?? ""} key={`e-${dates[visible.end]}`}/>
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

        <div className="sq-toolbar-right">
          <select className="cockpit-select" aria-label="副图指标" value={subLayer}
            onChange={e => setSubLayer(e.target.value as SubLayer)}>
            <option value="turnover">流通换手率</option>
            <option value="amount">成交额（亿）</option>
            <option value="volume">成交量（万手）</option>
          </select>

          <details className={`tool-popover${anchorCount ? " has-active" : ""}`}>
            <summary>{anchorCount ? `锚点 (${anchorCount}) ▾` : "锚点 ▾"}</summary>
            <div className="tool-popover-panel">
              <div className="popover-head">
                <span>个股基准锚点（单股独立）</span>
                <button type="button" onClick={e => closeClosest(e.currentTarget)}>收起</button>
              </div>
              {([["low", "起点（低点）"], ["high", "高点（顶点）"]] as const).map(([slot, title]) => {
                const d = slot === "low" ? anchors.low_date : anchors.high_date;
                const c = slot === "low" ? anchors.low_close : anchors.high_close;
                const ret = slot === "low" ? anchors.low_return_pct : anchors.high_return_pct;
                return (
                  <div className="anchor-pop-row" key={slot}>
                    <div className="anchor-pop-top">
                      <span className="anchor-pop-title"><i className={`anchor-dot anchor-dot-${slot}`}/>{title}</span>
                      <strong className="numeric">
                        {!d ? "未设置" : c == null ? "无收盘价" : <>收 {fmtNum(c)} · <span className={tone(ret)}>{fmtPct(ret, 1)}</span></>}
                      </strong>
                    </div>
                    <div className="anchor-pop-controls">
                      <input type="date" aria-label={title + "交易日"} disabled={savingAnchor}
                        min={dates[0]} max={dates.at(-1)} value={d ?? ""}
                        onChange={e => { if (!e.target.validity.badInput) onSaveAnchor(slot, e.target.value || null); }}/>
                      <button type="button" className="anchor-pop-clear" disabled={savingAnchor || !d}
                        onClick={() => onSaveAnchor(slot, null)}>清除</button>
                    </div>
                  </div>
                );
              })}
              <p className="popover-hint">按不复权收盘价计算涨跌幅；也可单击 K 线锁日后一键设为起点/高点。</p>
            </div>
          </details>

          <details className="tool-popover">
            <summary>均线设置 ▾</summary>
            <div className="tool-popover-panel wide">
              <div className="popover-head">
                <span>勾选要显示的均线</span>
                <button type="button" onClick={e => closeClosest(e.currentTarget)}>收起</button>
              </div>
              <div className="sq-ma-groups">
                <div className="sq-ma-group">
                  <fieldset>
                    <legend>价格均线</legend>
                    <div className="sq-ma-grid">
                      {MA_PERIODS.map(n => (
                        <label key={n} className={`ma-${n}`}>
                          <input type="checkbox" checked={priceMa.includes(n)} onChange={e =>
                            setPriceMa(prev => e.target.checked ? [...prev, n].sort((a, b) => a - b) : prev.filter(x => x !== n))}/>
                          <i aria-hidden="true"/>MA{n}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                </div>
                <div className="sq-ma-group">
                  <fieldset>
                    <legend>{subLayer === "turnover" ? "换手参考线" : subLayer === "amount" ? "成交额均线" : "成交量均线"}</legend>
                    {subLayer === "turnover" ? (
                      <div className="sq-ma-grid">
                        <label className="ma-20">
                          <input type="checkbox" checked={showTurnMa20} onChange={e => setShowTurnMa20(e.target.checked)}/>
                          <i aria-hidden="true"/>20日均换手
                        </label>
                      </div>
                    ) : (
                      <div className="sq-ma-grid">
                        {MA_PERIODS.map(n => (
                          <label key={n} className={`ma-${n}`}>
                            <input type="checkbox" checked={subMa.includes(n)} onChange={e =>
                              setSubMa(prev => e.target.checked ? [...prev, n].sort((a, b) => a - b) : prev.filter(x => x !== n))}/>
                            <i aria-hidden="true"/>MA{n}
                          </label>
                        ))}
                      </div>
                    )}
                  </fieldset>
                </div>
              </div>
            </div>
          </details>
        </div>
      </div>

      {/* 固定 32px 读数 / 锁定条 */}
      <div className="sq-pin-bar" data-pinned={String(Boolean(focus))} role="status">
        <div className="sq-pin-info numeric">
          {showPaused ? (
            <>
              <span className="pin-tag">● 已锁定 {focus}</span>
              <span className="sq-pill warn">{focus} 停牌</span>
              <span className="muted">不造 K 线、不计入均线与市值</span>
            </>
          ) : activeBar ? (
            <>
              {focus ? <span className="pin-tag">● 已锁定 {activeBar.date}</span> : <strong>{activeBar.date}</strong>}
              <span>
                开 <b>{fmtNum(activeBar.open)}</b> 高 <b>{fmtNum(activeBar.high)}</b> 低 <b>{fmtNum(activeBar.low)}</b>{" "}
                收 <b className={tone(activeBar.change_pct)}>{fmtNum(activeBar.close)}</b>{" "}
                <b className={tone(activeBar.change_pct)}>{fmtPct(activeBar.change_pct)}</b>
              </span>
              <span>额 <b>{fmtYi(activeBar.amount_yuan)}</b></span>
              {activeTurn?.turnover_pct != null && <span>换手 <b>{fmtPct(activeTurn.turnover_pct, 2, false)}</b></span>}
            </>
          ) : focus ? (
            <span className="muted">{focus} 暂无该日数据</span>
          ) : (
            <span className="muted">暂无本地行情数据</span>
          )}
        </div>
        <div className="sq-pin-actions">
          <input type="date" className="sq-pin-date" aria-label="图表选日" title="定位任意交易日"
            value={focus} onChange={e => onFocus(e.target.value)}/>
          <span className="pin-idle-hint">单击锁日</span>
          <button type="button" className="pin-btn pin-only" disabled={savingAnchor || !focus || showPaused}
            onClick={() => focus && onSaveAnchor("low", focus)}>设为起点</button>
          <button type="button" className="pin-btn pin-only" disabled={savingAnchor || !focus || showPaused}
            onClick={() => focus && onSaveAnchor("high", focus)}>设为高点</button>
          <button type="button" className="pin-btn-ghost pin-only" onClick={returnToLatest}>回到最新</button>
        </div>
      </div>

      {/* 均线读数条 */}
      <div className="sq-ma-strip numeric">
        <span className="ma-values">
          {priceMa.map(n => (
            <span key={n} className={`ma-value ma-${n}`}>
              MA{n} {fmtNum(activeBar?.averages?.[String(n)])}
            </span>
          ))}
        </span>
        <span className="ma-values">
          {subLayer === "turnover" ? (
            hasTradable ? (
              <><b>换手</b><span className="ma-value ma-20">20日均 {fmtPct(activeTurn?.ma20, 2, false)}</span></>
            ) : <span className="muted">缺流通股本依据 · 换手留空</span>
          ) : (
            <>
              <b>{subLayer === "amount" ? "成交额(亿)" : "成交量(万手)"}</b>
              {subMa.map(n => {
                const map = subLayer === "amount" ? activeBar?.amount_averages : activeBar?.volume_averages;
                const raw = toNum(map?.[String(n)]);
                const scaled = raw == null ? null : raw / (subLayer === "amount" ? 1e8 : 1e4);
                return <span key={n} className={`ma-value ma-${n}`}>MA{n} {fmtNum(scaled)}</span>;
              })}
            </>
          )}
        </span>
      </div>

      {hasData ? (
        <div className="sq-chart-host" ref={hostRef} role="img" aria-label="K 线"/>
      ) : (
        <div className="sq-empty-inline"><strong>暂无 K 线数据</strong><span>请先下载该股不复权日线</span></div>
      )}

      <div className="sq-chart-foot">
        <span>单击锁定并同步下方估值日 · ← → 微调 · 触控板双指捏合/左右滑或底部滑条调区间</span>
        <span className="numeric">
          {dates.length ? `窗口：${dates[Math.min(visible.start, dates.length - 1)]} 至 ${dates[Math.min(visible.end, dates.length - 1)]}` : "—"}
        </span>
      </div>
      {activeBar && <Sources items={activeBar.inputs}/>}
    </section>
  );
}
