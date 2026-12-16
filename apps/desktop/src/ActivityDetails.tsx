import { useState } from "react";
import { activityReason, activityPolicyKeys, type ActivityDescriptor, type ActivityId } from "./activityTypes";
import type { ActivityRange } from "./storedViews";

const labels: Record<string, string> = {
  csindex: "中证指数", cnindex: "国证指数", "cnindex-raw": "国证指数", eastmoney: "东方财富",
  sse: "上交所", szse: "深交所", bse: "北交所",
};
export const sourceLabel = (source: string) => labels[source] ?? source;

/** 仅在主动展开数据说明时显示范围。数千条原件引用按需挂载。 */
export function ActivityDetails({ id, descriptor, view }: {
  id: ActivityId; descriptor?: ActivityDescriptor; view: ActivityRange;
}) {
  const [expanded, setExpanded] = useState(false);
  const rules = descriptor?.policy.sources.filter(rule => activityPolicyKeys(id).includes(rule.series)) ?? [];
  const gaps = view.series.rows.filter(row => row.total.value === null);
  return <div className="activity-details">
    <dl>
      <dt>数据</dt><dd>{[...new Set(view.sources.map(s => sourceLabel(s.source)))].join(" / ")}
        {" · "}量额按各日来源原值统计，指数价格采用官方原值。</dd>
      <dt>来源覆盖</dt><dd>{view.source_coverage.start} 至 {view.source_coverage.end} · {view.source_scope}</dd>
      <dt>显示区间</dt><dd>{view.requested_range.start} 至 {view.requested_range.end}</dd>
      {gaps.length > 0 && <><dt>缺失周期</dt><dd>{gaps.map(row =>
        `${row.start} 至 ${row.end}（${activityReason(row.total.reason)}）`).join("、")}</dd></>}
    </dl>
    <details onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary>量额版本与来源原件</summary>
      {expanded && <>
        {rules.map(rule => <p key={rule.series}>{sourceLabel(rule.source)} · {rule.scope}<br/>
          金额原始单位 {rule.amount_unit}，精度 {rule.amount_quantum} {rule.amount_unit}。成交量 {rule.volume_unit ?? "不提供"}。</p>)}
        <p>当前取得的历史版本，来源修订一致性未知。价格与量额均以此版本为准。</p>
        <p>量额版本 {view.activity_id}<br/>价格版本 {view.price_snapshot_id ?? "独立全市场序列"}<br/>
          计算公式 {view.formula_version}<br/>观察 {view.observation_id}</p>
        {view.binding && <p>{view.binding.comparison === "instrument_and_date" ? "价格与量额按指数和交易日对应" :
          view.binding.relation === "same_source_object" ? "价格与量额来自同一原件" : "来自不同原件，已核对可用价格原值一致"}<br/>
          价格原件 {view.binding.price_object_id}<br/>量额原件 {view.binding.activity_object_id}</p>}
        {view.sources.map(source => <p key={source.object_id}>{sourceLabel(source.source)} · {source.url}<br/>
          原件引用 {source.object_id}<br/>获取时间 {source.completed_at}</p>)}
      </>}
    </details>
  </div>;
}
