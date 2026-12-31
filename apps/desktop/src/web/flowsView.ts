import type { Model } from "./client";
import { monthsBefore, type Dates, type Range, type Window } from "./overviewView";
import { num } from "./shared";

export type Member = Model["FlowMember"];
export type Day = Model["PoolDaily"];
export type Row = Model["FlowMemberDaily"];
export type MarketEvent = Model["MarketEvent"];
type Value = string | null | undefined;

/** 展示按数量级换单位，缺值和实际零值分开。 */
function signed(value: number, digits: number) {
  return (value > 0 ? "+" : value < 0 ? "−" : "") + num(Math.abs(value), digits);
}

export function money(value: Value, compact = false) {
  if (value == null) return "—";
  const v = Number(value), abs = Math.abs(v);
  if (abs >= 1e8 || !abs) return signed(v / 1e8, compact && abs >= 1e10 ? 1 : 2) + "亿";
  if (abs < 1000) return signed(v, 2) + "元";
  return signed(v / 1e4, compact && abs >= 1e4 ? 0 : 1) + "万";
}

export function amount(value: Value, assets = false) {
  if (value == null) return "—";
  const v = Number(value);
  if (v >= 1e12 && !assets) return num(v / 1e12) + "万亿";
  if (v >= 1e8) return num(v / 1e8, assets ? 0 : 1) + "亿";
  return v >= 1e4 ? num(v / 1e4, 0) + "万" : num(v, 0) + "元";
}

export function shares(value: Value, change = false) {
  if (value == null) return "—";
  const v = Number(value), abs = Math.abs(v), format = change ? signed : num;
  if (abs >= 1e8) return format(v / 1e8, 2) + "亿份";
  return abs >= 1e4 ? format(v / 1e4, 1) + "万份" : format(v, 0) + "份";
}

export function conversion(row?: Row) {
  if (row?.ratio && Object.keys(row.inputs).some(k => k.startsWith("conversion."))) {
    return "已折算 ×" + row.ratio;
  }
}

export function rowAt(member: Member, date?: string | null) {
  return date ? member.rows.find(r => r.date === date) : undefined;
}

export function windowFor(dates: string[], range: Range): Window | null {
  if (!dates.length) return null;
  let last = dates.length - 1;
  const start = typeof range === "number" ? monthsBefore(dates[last], range) : range.start;
  const first = dates.findIndex(d => d >= start);
  if (typeof range !== "number") while (last >= 0 && dates[last] > range.end) last--;
  return first < 0 || first > last ? null : {first, last};
}

export function span(dates: string[], view: Window): Dates {
  return {start: dates[view.first] ?? "", end: dates[view.last] ?? ""};
}

/** 从视口首日累加。遇到首个不完整日后，后续点也没有同一起点的可比累计值。 */
export function cumulative(days: Day[], view: Window) {
  const values = new Array<number | null>(days.length).fill(null);
  let sum = 0;
  for (let i = view.first; i <= view.last; i++) {
    const day = days[i];
    if (!day.complete_flow || day.flow_yuan == null) break;
    sum += Number(day.flow_yuan);
    values[i] = sum / 1e8;
  }
  return values;
}
