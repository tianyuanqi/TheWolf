import type { Model, Period } from "./client";
import { num } from "./shared";

export type Bar = Model["IndexBar"];
export type Pct = Model["TurnoverPercentile"];
export type Slot = NonNullable<Model["AnchorInput"]["slot"]>;
export type Dates = {start: string; end: string};
export type Range = number | Dates;
export type Window = {first: number; last: number};
export type Layer = "market-amount" | "index-amount" | "index-volume";
export const indices: Record<string, string> = {
  "000001.SH": "上证指数", "399001.SZ": "深证成指", "399006.SZ": "创业板指", "000688.SH": "科创 50",
};
export const periodUnit: Record<Period, string> = {day: "日", week: "周", month: "月"};
export const periods = [5, 10, 20, 30, 60, 120, 180, 250];
export const slots = ["low", "high"] as const;
export const slotNames = {low: "起点", high: "高点"};

type Value = string | number | null | undefined;
export function tone(value: Value) {
  if (value == null || Number(value) === 0) return "flat";
  return Number(value) > 0 ? "up" : "down";
}

function signed(value: number) {
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return sign + num(Math.abs(value));
}

export function percent(value: Value) {
  return value == null ? "—" : signed(Number(value)) + "%";
}

export function flow(value: Value, suffix = "亿") {
  return value == null ? "—" : signed(Number(value) / 1e8) + suffix;
}

export function amount(value: Value) {
  if (value == null) return "—";
  return Number(value) >= 1e12 ? num(Number(value) / 1e12) + " 万亿" : num(Number(value) / 1e8, 0) + " 亿";
}

export function pctLabel(pct: Pct) {
  if (pct.effective_mode === "3y") return "近3年分位";
  if (pct.effective_mode === "1y") return "近1年分位";
  return pct.start ? "自" + pct.start.slice(2) + "起分位" : "—";
}

/** 回退自然月时限于目标月的最后一天，避免月底溢出。 */
export function monthsBefore(end: string, count: number) {
  const d = new Date(end + "T00:00:00Z");
  const last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - count + 1, 0));
  last.setUTCDate(Math.min(d.getUTCDate(), last.getUTCDate()));
  return last.toISOString().slice(0, 10);
}

/** 视口以完整柱为单位，周月柱覆盖的日线从 from_date 算起。 */
export function visibleBars(bars: Bar[], range: Range): Window | null {
  if (!bars.length) return null;
  let last = bars.length - 1;
  const start = typeof range === "number" ? monthsBefore(bars[last].date, range) : range.start;
  const first = bars.findIndex(b => b.date >= start);
  if (typeof range !== "number") {
    while (last >= 0 && bars[last].from_date > range.end) last--;
  }
  return first < 0 || first > last ? null : {first, last};
}

export function datesFor(bars: Bar[], view: Window): Dates {
  return {start: bars[view.first]?.from_date ?? "", end: bars[view.last]?.date ?? ""};
}

/** 副图按交易日与指数相接，不能按数组下标拼接缺日或较晚上市的指数。 */
export function chartRows(data: Model["Market"], bars: Bar[], layer: Layer) {
  const daily = new Map(data.turnover.map(d => [d.date, d.total_yuan]));
  const market = new Map(data.turnover_bars.map(d => [d.date, d]));
  const team = new Map(data.national_team.daily.map(d => [d.date, d.amount_yuan]));
  return bars.map(bar => {
    const mid = layer === "market-amount" ? market.get(bar.date) : bar;
    const volume = layer === "index-volume";
    const shares = bar.volume_unit === "股";
    return {
      bar, amount: daily.get(bar.date), flow: team.get(bar.date),
      mid: volume ? bar.volume : mid?.amount_yuan,
      averages: volume ? bar.volume_averages : mid?.amount_averages,
      divisor: volume ? 1e4 : 1e8,
      unit: volume ? (shares ? "万股" : "万手") : "亿",
    };
  });
}
export type ChartRow = ReturnType<typeof chartRows>[number];
