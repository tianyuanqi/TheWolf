import { use } from "echarts/core";
import { BarChart, CandlestickChart, LineChart, ScatterChart } from "echarts/charts";
import { AxisPointerComponent, DataZoomComponent, GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

use([CandlestickChart, BarChart, LineChart, ScatterChart, GridComponent, DataZoomComponent, TooltipComponent, AxisPointerComponent, MarkLineComponent, CanvasRenderer]);

export const MA_PERIODS = [5, 10, 20, 30, 60, 120, 180, 250] as const;
export const DEFAULT_PRICE_MA = [5, 10, 20, 30, 250] as const;
export const DEFAULT_SUB_MA = [5, 10] as const;

export type DateWindow = { start: number; end: number };
export type RangePreset = "1" | "3" | "6" | "12" | "all" | "custom";

export function toNum(v?: string | number | null): number | null {
  if (v == null || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function tone(v?: string | number | null): "up" | "down" | "flat" {
  const n = toNum(v);
  if (n == null || Math.abs(n) < 1e-9) return "flat";
  return n > 0 ? "up" : "down";
}

export function signPrefix(v?: string | number | null): string {
  const n = toNum(v);
  return n != null && n > 0 ? "+" : "";
}

export function fmtNum(v?: string | number | null, digits = 2): string {
  const n = toNum(v);
  if (n == null) return "—";
  return n.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtPct(v?: string | number | null, digits = 2, signed = true): string {
  const n = toNum(v);
  if (n == null) return "—";
  return `${signed && n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
}

export function fmtYi(yuan?: string | number | null, digits = 2, signed = false): string {
  const n = toNum(yuan);
  if (n == null) return "—";
  const abs = Math.abs(n);
  const s = signed && n > 0 ? "+" : "";
  if (abs >= 1e12) return `${s}${(n / 1e12).toFixed(2)} 万亿`;
  if (abs >= 1e8) return `${s}${(n / 1e8).toFixed(digits)} 亿`;
  if (abs >= 1e4) return `${s}${(n / 1e4).toFixed(1)} 万`;
  return `${s}${n.toFixed(0)} 元`;
}

export function fmtShares(shares?: string | number | null, signed = false): string {
  const n = toNum(shares);
  if (n == null) return "—";
  const abs = Math.abs(n);
  const s = signed && n > 0 ? "+" : "";
  if (abs >= 1e8) return `${s}${(n / 1e8).toFixed(2)} 亿份`;
  if (abs >= 1e4) return `${s}${(n / 1e4).toFixed(0)} 万份`;
  return `${s}${n.toFixed(0)} 份`;
}

export function fmtStockShares(shares?: string | number | null): string {
  const n = toNum(shares);
  if (n == null) return "—";
  if (Math.abs(n) >= 1e8) return `${(n / 1e8).toFixed(2)} 亿股`;
  if (Math.abs(n) >= 1e4) return `${(n / 1e4).toFixed(0)} 万股`;
  return `${n.toFixed(0)} 股`;
}

export function fmtLotsShort(lots?: string | number | null): string {
  const n = toNum(lots);
  if (n == null) return "—";
  if (Math.abs(n) >= 1e4) return `${(n / 1e4).toFixed(1)}万手`;
  return `${n.toFixed(0)}手`;
}

export function shortDate(d?: string | null): string {
  return d ? d.slice(5, 10) : "—";
}

export function boardName(sid: string): string {
  const code = sid.slice(0, 6);
  if (code.startsWith("688") || code.startsWith("689")) return "科创板";
  if (code.startsWith("300") || code.startsWith("301")) return "创业板";
  return sid.endsWith(".SH") ? "沪市主板" : "深市主板";
}

export function periodLabel(period: string): string {
  const mmdd = period.slice(5, 10);
  const map: Record<string, string> = { "03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报" };
  return map[mmdd] ? period.slice(0, 4) + map[mmdd] : period;
}

export function monthsBefore(dateStr: string, months: number): string {
  const d = new Date(dateStr + "T00:00:00Z");
  d.setUTCMonth(d.getUTCMonth() - months);
  return d.toISOString().slice(0, 10);
}

export function findCustomWindow(dates: readonly string[], start: string, end: string): DateWindow | null {
  if (!dates.length || !start || !end || start > end) return null;
  const s = dates.findIndex(d => d >= start);
  if (s < 0 || dates[s] > end) return null;
  let e = s;
  for (let i = dates.length - 1; i >= s; i--) {
    if (dates[i] <= end) { e = i; break; }
  }
  return { start: s, end: e };
}

export function ensureIndexVisible(win: DateWindow, idx: number, total: number): DateWindow {
  if (total <= 0 || idx < 0 || idx >= total) return win;
  const curStart = Math.max(0, Math.min(win.start, total - 1));
  const curEnd = Math.max(curStart, Math.min(win.end, total - 1));
  if (idx >= curStart && idx <= curEnd) return { start: curStart, end: curEnd };
  const span = Math.max(curEnd - curStart, 0);
  if (idx < curStart) {
    const start = Math.max(0, idx - Math.min(5, Math.floor(span / 4)));
    return { start, end: Math.min(total - 1, start + span) };
  }
  const end = Math.min(total - 1, idx + Math.min(5, Math.floor(span / 4)));
  return { start: Math.max(0, end - span), end };
}

export function windowForDates(dates: readonly string[], preset: RangePreset, custom?: { start: string; end: string } | null): DateWindow {
  const last = dates.length - 1;
  if (last < 0) return { start: 0, end: 0 };
  if (preset === "all") return { start: 0, end: last };
  if (preset === "custom" && custom) {
    return findCustomWindow(dates, custom.start, custom.end) ?? { start: 0, end: last };
  }
  const months = Number(preset);
  if (!Number.isFinite(months)) return { start: 0, end: last };
  const floor = monthsBefore(dates[last], months);
  const idx = dates.findIndex(d => d >= floor);
  return { start: idx < 0 ? 0 : idx, end: last };
}

export function cssVar(el: HTMLElement | null, name: string): string {
  const target = el ?? document.documentElement;
  return getComputedStyle(target).getPropertyValue("--" + name).trim();
}
