import type { EChartsType } from "echarts/core";
import type { DataZoomComponentOption } from "echarts/components";

export type ChartWheelConfig = {
  getDates: () => readonly string[];
  sliderZonePx?: number;
  leftPad?: number;
  rightPad?: number;
  minSpan?: number;
};

type SafariGestureEvent = Event & { scale?: number; clientX?: number };

export function resolveBound(value: unknown, percent: unknown, dates: readonly string[], fallback: number): number {
  const last = dates.length - 1;
  if (typeof value === "string") {
    const idx = dates.indexOf(value);
    if (idx >= 0) return idx;
  }
  if (typeof value === "number" && Number.isFinite(value)) return Math.max(0, Math.min(last, Math.round(value)));
  if (typeof percent === "number" && Number.isFinite(percent)) return Math.max(0, Math.min(last, Math.round((percent / 100) * last)));
  return fallback;
}

function clampWindow(nextStartFloat: number, nextSpanFloat: number, minSpan: number, last: number): [number, number] {
  const span = Math.max(minSpan, Math.min(last, Math.round(nextSpanFloat)));
  const start = Math.max(0, Math.min(last - span, Math.round(nextStartFloat)));
  return [start, start + span];
}

/**
 * 全局图表日期区间交互：
 * - 图表主体上下滑动鼠标/触控板：不改变日期区间，交还浏览器正常滚动页面；
 * - 触控板双指捏合/张开（Chrome/Edge/Firefox 的 ctrlKey 滚轮与 Safari gesture 事件）：以指针横坐标为锚点平滑缩放日期区间；
 * - 左右滑动触控板（横向滚轮）：按像素 1:1 平移日期区间，并阻止触发浏览器前进/后退；
 * - 鼠标在底部滑条区域滑动/滚轮（及拖拽滑条手柄）：缩放或平移日期区间。
 */
export function bindChartDateRangeWheel(host: HTMLElement, chart: EChartsType, config: ChartWheelConfig): () => void {
  const sliderZonePx = config.sliderZonePx ?? 28;
  const leftPad = config.leftPad ?? 18;
  const rightPad = config.rightPad ?? 50;
  // 参考同花顺网页版指针锚定缩放节奏，并保留连续浮点累积让 macOS 触控板轻捏顺滑无死区
  const pinchSensitivity = 0.0045;
  let accumX = 0;
  let lastHorizontalTs = 0;
  let pinch: { start: number; end: number; dispatchedStart: number; dispatchedEnd: number; lastTs: number } | null = null;
  let safariGesture: { start: number; end: number; ratio: number } | null = null;

  const readCurrent = (dates: readonly string[]) => {
    const dz = (chart.getOption().dataZoom as DataZoomComponentOption[] | undefined)?.[0];
    if (!dz) return null;
    const last = dates.length - 1;
    const start = resolveBound(dz.startValue, dz.start, dates, 0);
    const end = Math.max(start, resolveBound(dz.endValue, dz.end, dates, last));
    return { start, end, span: end - start, last };
  };

  const onWheel = (event: WheelEvent) => {
    const dates = config.getDates();
    if (dates.length < 2) return;
    const rect = host.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.width : 1;
    const dx = event.deltaX * scale;
    const dy = event.deltaY * scale;
    const absX = Math.abs(dx);
    const absY = Math.abs(dy);
    const offsetY = event.clientY - rect.top;
    const inSliderZone = offsetY >= rect.height - sliderZonePx;
    const isPinch = event.ctrlKey && absY > 0;

    // 1. 图表主体区域的普通上下滚动：绝不改变日期区间，交给页面正常滚屏
    if (!isPinch && !inSliderZone && absY >= absX) return;

    const cur = readCurrent(dates);
    if (!cur) return;
    const { start, end, span, last } = cur;
    const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
    const minSpan = Math.min(config.minSpan ?? 1, last);
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - leftPad) / plotWidth));

    // 2. 触控板双指捏合/张开（macOS Chrome/Edge/Firefox 触发 ctrlKey + wheel）
    if (isPinch) {
      event.preventDefault();
      const now = event.timeStamp || Date.now();
      if (!pinch || now - pinch.lastTs > 220 || pinch.dispatchedStart !== start || pinch.dispatchedEnd !== end) {
        pinch = { start, end, dispatchedStart: start, dispatchedEnd: end, lastTs: now };
      }
      const curSpan = Math.max(minSpan, pinch.end - pinch.start);
      const clampedDy = Math.max(-120, Math.min(120, dy));
      const nextSpanFloat = Math.max(minSpan, Math.min(last, curSpan * Math.exp(clampedDy * pinchSensitivity)));
      const anchor = pinch.start + curSpan * ratio;
      const nextStartFloat = Math.max(0, Math.min(last - nextSpanFloat, anchor - nextSpanFloat * ratio));
      pinch.start = nextStartFloat;
      pinch.end = nextStartFloat + nextSpanFloat;
      pinch.lastTs = now;
      const [nextStart, nextEnd] = clampWindow(nextStartFloat, nextSpanFloat, minSpan, last);
      if (nextStart === start && nextEnd === end) return;
      pinch.dispatchedStart = nextStart;
      pinch.dispatchedEnd = nextEnd;
      chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
      return;
    }

    // 3. 横向触控板滑动：1:1 平移可见日期区间
    if (absX > absY && absX > 0) {
      event.preventDefault();
      if (span >= last) {
        accumX = 0;
        return;
      }
      const now = event.timeStamp || Date.now();
      if (now - lastHorizontalTs > 180 || (accumX !== 0 && Math.sign(dx) !== Math.sign(accumX))) {
        accumX = 0;
      }
      lastHorizontalTs = now;
      accumX += dx;
      const pxPerBar = Math.max(1.5, plotWidth / Math.max(1, span));
      const shift = Math.trunc(accumX / pxPerBar);
      if (shift === 0) return;
      accumX -= shift * pxPerBar;
      const nextStart = Math.max(0, Math.min(last - span, start + shift));
      const nextEnd = nextStart + span;
      if (nextStart === start) {
        accumX = 0;
        return;
      }
      chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
      return;
    }

    // 4. 鼠标位于底部滑条区域上下滑动：按指针位置缩放可见日期区间
    if (inSliderZone && absY > 0) {
      event.preventDefault();
      const factor = Math.min(0.28, Math.max(0.08, absY / 360));
      let nextSpan: number;
      if (dy < 0) {
        if (span <= minSpan) return;
        nextSpan = Math.max(minSpan, Math.min(span - 1, Math.round(span * (1 - factor))));
      } else {
        if (span >= last) return;
        nextSpan = Math.min(last, Math.max(span + 1, Math.round(span * (1 + factor))));
      }
      const anchor = start + span * ratio;
      const nextStart = Math.max(0, Math.min(last - nextSpan, Math.round(anchor - nextSpan * ratio)));
      const nextEnd = nextStart + nextSpan;
      if (nextStart === start && nextEnd === end) return;
      chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
    }
  };

  // Safari 原生触控板双指捏合/张开（gesturestart / gesturechange / gestureend）
  const onGestureStart = (event: SafariGestureEvent) => {
    const dates = config.getDates();
    if (dates.length < 2) return;
    const cur = readCurrent(dates);
    if (!cur) return;
    event.preventDefault();
    const rect = host.getBoundingClientRect();
    const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
    const clientX = typeof event.clientX === "number" ? event.clientX : rect.left + rect.width * 0.5;
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left - leftPad) / plotWidth));
    safariGesture = { start: cur.start, end: cur.end, ratio };
  };

  const onGestureChange = (event: SafariGestureEvent) => {
    if (!safariGesture) return;
    const dates = config.getDates();
    if (dates.length < 2) return;
    const cur = readCurrent(dates);
    if (!cur) return;
    event.preventDefault();
    const last = cur.last;
    const minSpan = Math.min(config.minSpan ?? 1, last);
    const gestureScale = Math.max(0.2, Math.min(5, event.scale ?? 1));
    const baseSpan = Math.max(minSpan, safariGesture.end - safariGesture.start);
    const nextSpanFloat = Math.max(minSpan, Math.min(last, baseSpan / gestureScale));
    const anchor = safariGesture.start + baseSpan * safariGesture.ratio;
    const nextStartFloat = Math.max(0, Math.min(last - nextSpanFloat, anchor - nextSpanFloat * safariGesture.ratio));
    const [nextStart, nextEnd] = clampWindow(nextStartFloat, nextSpanFloat, minSpan, last);
    if (nextStart === cur.start && nextEnd === cur.end) return;
    chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
  };

  const onGestureEnd = (event: SafariGestureEvent) => {
    if (safariGesture) event.preventDefault();
    safariGesture = null;
  };

  host.addEventListener("wheel", onWheel, { passive: false });
  host.addEventListener("gesturestart", onGestureStart, { passive: false });
  host.addEventListener("gesturechange", onGestureChange, { passive: false });
  host.addEventListener("gestureend", onGestureEnd, { passive: false });
  return () => {
    host.removeEventListener("wheel", onWheel);
    host.removeEventListener("gesturestart", onGestureStart);
    host.removeEventListener("gesturechange", onGestureChange);
    host.removeEventListener("gestureend", onGestureEnd);
  };
}
