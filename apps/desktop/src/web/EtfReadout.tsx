import type { Model } from "./client";
import { Change, Link, Sources, num, unit } from "./shared";
import "../etfFlow.css";

export function Totals({member}: {member: Model["EtfDetail"]}) {
  return <div className="web-line">{Object.values(member.totals).map(t =>
    <span key={t.target_days}>近 {t.target_days} 日 <Change value={t.amount_yuan} suffix=" 元"/>　{t.valid_days}/{t.target_days} 天</span>)}</div>;
}

export function Institution({data}: {data: Model["Institution"] | null}) {
  if (!data) return <span className="subtitle">暂无持有人报告</span>;
  const v = data.values;
  return <div>
    <Link url={data.basis}>{data.period} · {data.scope}</Link>
    <p>机构 {unit(v.institution, "%")}　个人 {unit(v.personal, "%")}　联接 {unit(v.feeder_shares, " 份")}（按报告归并）</p>
    <p>总份额 {num(v.total_shares)}　机构份额 {num(v.institution_shares)}　较上期变化 <Change value={data.change_shares} suffix=" 份"/></p>
  </div>;
}

function conversion(row?: Model["Daily"]) {
  if (row?.reason) return row.reason;
  if (row && Object.keys(row.inputs).some(key => key.startsWith("conversion."))) return "已折算 × " + row.ratio;
}

export function FlowReadout({row}: {row?: Model["Daily"]}) {
  if (!row) return null;
  const event = conversion(row);
  return <><p>{row.date}　日终份额 {num(row.shares)}　原始差 {num(row.raw_difference)}
   　可比份额差 {num(row.comparable_difference)}　净申赎估算 <Change value={row.flow_yuan} suffix=" 元"/></p>
    {event && <p className="web-reason">{event}</p>}
    <Sources items={Object.values(row.inputs)}/></>;
}
