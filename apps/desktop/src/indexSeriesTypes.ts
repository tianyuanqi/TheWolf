import type { components } from "../../../contracts/generated/http";
import { IndexSeriesView as validView } from "../../../contracts/generated/validators.mjs";

export const OVERVIEW_INDICES = [
  { id: "sse:000001:price", code: "000001.SH", name: "上证指数", decimals: 2, provider: "csindex" },
  { id: "szse:399001:price", code: "399001.SZ", name: "深证成指", decimals: 4, provider: "cnindex" },
  { id: "szse:399006:price", code: "399006.SZ", name: "创业板指", decimals: 4, provider: "cnindex" },
  { id: "sse:000688:price", code: "000688.SH", name: "科创50", decimals: 2, provider: "csindex" },
] as const;
export type OverviewIndexId = typeof OVERVIEW_INDICES[number]["id"];
export type SeriesSnapshot = components["schemas"]["IndexSeriesSnapshot"];
export type SeriesBar = components["schemas"]["IndexSeriesBar"];

const DAYK_POLICY = "index-official-daily-v3";

/** 新发布绑定交易所日 K 规则，旧版的原始精度和身份要求保持不变。 */
export function priceDefinition(id: OverviewIndexId, policy: string) {
  const registered = OVERVIEW_INDICES.find(item => item.id === id)!;
  const dayk = policy === DAYK_POLICY;
  const provider = dayk ? (id.startsWith("sse:") ? "sse" : "szse") : registered.provider;
  return { ...registered, dayk, provider, decimals: dayk ? 4 : registered.decimals,
    official: (name: string) => name === provider || (provider === "szse" && name === "cnindex") };
}

export function validVerification(verification: SeriesSnapshot["verification"], definition: ReturnType<typeof priceDefinition>) {
  if (verification.primary_source !== definition.provider) return false;
  if (definition.dayk) return verification.mode === "official_only" && verification.result === "locally_validated"
    && verification.comparison_rounding === null && verification.comparison_decimals === null && verification.verification_source === null;
  return verification.mode === (definition.decimals === 2 ? "exact" : "rounding_aware")
    && verification.result === "matched" && verification.verification_source === "eastmoney" && verification.comparison_decimals === 2
    && verification.comparison_rounding === (definition.decimals === 2 ? null : "ROUND_HALF_UP");
}

/** 十进制价格原值的精确比较，仅用于校验与选择展示标签，不生成金融结果。 */
export function comparePrice(left: string, right: string): number {
  const scaled = (value: string) => { const [whole, fraction = ""] = value.split("."); return BigInt(whole + fraction.padEnd(4, "0")); };
  const a = scaled(left), b = scaled(right);
  return a < b ? -1 : a > b ? 1 : 0;
}

/** 日期是否合法由ISO往返验证；不在浏览器补交易日历。 */
export function validDay(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value))
    && new Date(value + "T00:00:00Z").toISOString().slice(0, 10) === value;
}

/** 结构之后核对指数、快照引用、精度及行归属，旧CSI包装不冒充四指数历史资料。 */
export function parseSeriesView(value: unknown, indexId: OverviewIndexId): SeriesSnapshot {
  if (!validView(value) || value.format !== "v2" || value.index_id !== indexId) throw new Error("指数视图契约或归属不符");
  const snapshot = value.snapshot;
  const definition = priceDefinition(indexId, snapshot.source_policy_version);
  const { bars, calendar_dates: dates, summary, window: range, evidence, retrieval } = snapshot;
  if (snapshot.instrument.id !== indexId || snapshot.instrument.code !== definition.code.slice(0, 6)
      || snapshot.instrument.name !== definition.name || snapshot.instrument.provider !== definition.provider
      || snapshot.storage_decimals !== definition.decimals || retrieval.index_id !== indexId
      || retrieval.snapshot_id !== snapshot.snapshot_id || bars.length !== dates.length
      || range.actual_count !== bars.length || range.expected_count !== bars.length
      || range.start !== dates[0] || range.end !== dates.at(-1)
      || range.natural_start > range.start || range.anchor_date < range.end
      || snapshot.completion_basis.exclude_anchor_day !== (range.version === "three-natural-years-before-shanghai-day-v1" || range.version === "overview-before-shanghai-day-v2")
      || definition.dayk !== range.version.startsWith("overview-")
      || !validVerification(snapshot.verification, definition)
      || (snapshot.completion_basis.exclude_anchor_day && range.anchor_date === range.end)
      || ![range.natural_start, range.anchor_date, range.start, range.end].every(validDay)) throw new Error("指数范围、精度或快照归属不符");
  const point = new RegExp(`^[0-9]+\\.[0-9]{${definition.decimals}}$`);
  const evidenceIds = new Map(evidence.map(item => [item.object_id, item.source]));
  if (evidenceIds.size !== evidence.length
      || new Set(retrieval.sources.map(item => item.object_id)).size !== evidenceIds.size
      || retrieval.sources.length !== evidence.length
      || retrieval.sources.some((item, i) => evidence[i].object_id !== item.object_id || evidenceIds.get(item.object_id) !== item.source)) throw new Error("指数来源引用不符");
  for (const [i, bar] of bars.entries()) {
    if (!validDay(bar.trade_date) || bar.trade_date !== dates[i] || (i > 0 && bar.trade_date <= dates[i - 1])
        || ![bar.open, bar.high, bar.low, bar.close].every(price => point.test(price) && Number.isFinite(Number(price)) && Number(price) > 0)
        || comparePrice(bar.low, bar.open) > 0 || comparePrice(bar.low, bar.close) > 0
        || comparePrice(bar.high, bar.open) < 0 || comparePrice(bar.high, bar.close) < 0
        || bar.evidence_refs.length !== (definition.dayk ? 1 : 2)
        || new Set(bar.evidence_refs.map(item => item.object_id)).size !== bar.evidence_refs.length
        || !bar.evidence_refs.some(item => definition.official(item.source))
        || (!definition.dayk && !bar.evidence_refs.some(item => item.source === "eastmoney"))
        || bar.evidence_refs.some(item => evidenceIds.get(item.object_id) !== item.source)) throw new Error("指数日线与固定日历不符");
  }
  if (summary.trade_date !== range.end || summary.close !== bars.at(-1)!.close) throw new Error("指数摘要与日线不符");
  return snapshot;
}

/** 从可见行选择既有high／low及日期；并列时保留最早一行。 */
export function visibleExtrema<T extends Pick<SeriesBar, "high" | "low" | "trade_date">>(bars: readonly T[], start: number, end: number) {
  let high = bars[start], low = bars[start];
  for (let i = start + 1; i <= end; i++) {
    if (comparePrice(bars[i].high, high.high) > 0) high = bars[i];
    if (comparePrice(bars[i].low, low.low) < 0) low = bars[i];
  }
  return { high, low };
}

/** 日历月份只用于裁剪显示范围；月末回退钳至目标月最后一天。 */
export function monthsBefore(day: string, months: number): string {
  const date = new Date(day + "T00:00:00Z");
  const target = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - months, 1));
  const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  target.setUTCDate(Math.min(date.getUTCDate(), last));
  return target.toISOString().slice(0, 10);
}

/** 观察窗口仅选取已有收盘点；区间收益由固定快照计算接口提供。 */
export function trendBars<T extends Pick<SeriesBar, "trade_date" | "close">>(bars: T[], window: string): T[] {
  if (window !== "1y") return bars.slice(-Number(window) - 1);
  const boundary = monthsBefore(bars.at(-1)!.trade_date, 12);
  let index = bars.length - 1;
  while (index >= 0 && bars[index].trade_date > boundary) index--;
  return bars.slice(Math.max(index, 0));
}
