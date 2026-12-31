import { useState } from "react";
import type { Model } from "./client";
import { amount, money, rowAt, type Day, type Member } from "./flowsView";
import { percent, tone } from "./overviewView";
import { num, unit } from "./shared";

const tabs = {day: "当日", "5": "5日", "20": "20日", "60": "60日", inst: "机构"};
const order = ["day", "5", "20", "60", "inst"] as const;
type Tab = typeof order[number];

export function FlowsMemberRail({data, current, selected, select}: {
  data: Model["Flows"]; current?: Day; selected?: string; select: (sid?: string) => void;
}) {
  const [tab, setTab] = useState<Tab>("day");
  const {members, summary} = data;
  const inst = tab === "inst", day = tab === "day";
  const stat = summary.inst_summary;
  const total = day ? current?.flow_yuan : summary.pool_totals[tab]?.amount_yuan;
  const rows = members.map(member => {
    const row = rowAt(member, data.as_of), window = member.totals[tab];
    return {member, row, window, value: day ? row?.flow_yuan : window?.amount_yuan};
  });
  const largest = Math.max(1, ...rows.map(r => Math.abs(Number(r.value ?? 0))));
  return <section className="ff-member-rail" aria-labelledby="members-title">
    <div className="ff-mr-head">
      <h2 id="members-title">观察池成员 <span className="rail-sub">{members.length}只</span></h2>
      <span className="ff-mr-sort" title="日终份额 × 同日单位净值，由大到小">规模 ↓</span>
    </div>
    <button className={"ff-pool-total-btn" + (!selected ? " selected" : "")} id="pool-total-btn"
      aria-pressed={!selected} onClick={() => select()}>
      <span className="ff-pt-row"><strong>观察池合计</strong>
        <span className={"ff-pt-val numeric " + (inst ? "" : tone(total))}>
          {inst ? (stat.loaded ? "均 " + unit(stat.avg_pct, "%", 1) : "—") : money(total)}
        </span></span>
      <span className="ff-pt-sub numeric"><span>总规模 {amount(summary.total_assets_yuan, true)}</span>
        <span>有效 {current?.valid_flow ?? 0}/{members.length} 只</span></span>
    </button>
    <div className="ff-mr-seg" id="member-tab" role="group" aria-label="成员统计窗口">
      {order.map(key => <button key={key} data-mtab={key} aria-pressed={tab === key} onClick={() => setTab(key)}>{tabs[key]}</button>)}
    </div>
    <div className="ff-mr-list" id="member-rail-list">
      {!members.length && <div className="ff-event-empty">暂无成员，点顶栏「管理池子」添加</div>}
      {rows.map(({member, row, window, value}) => {
        const {sid, cached, institution: report} = member;
        const active = sid === selected, pct = report?.values.institution;
        const ratio = row?.amt_ratio_20, hot = ratio != null && Number(ratio) >= 2;
        const tooltip = inst && report ? `${report.period_label} · 较上期 ${unit(report.pct_delta, " 个百分点")} · 份额 ${percent(report.change_ratio_pct)}`
          : `成交额 ${amount(row?.amount_yuan)} · 较20日均 ${unit(ratio, "x")} · 折溢价 ${percent(row?.premium_pct)}`;
        return <div key={sid} className="ff-member-entry">
          <button className={"ff-mr-item" + (active ? " selected" : "")} data-select-sid={sid}
            onClick={() => select(sid)} aria-pressed={active} title={member.name + " · " + tooltip}>
            <span className="ff-mr-top"><span className="ff-mr-name">{member.short_name}</span>
              <span className={"ff-mr-num numeric " + (inst ? "" : tone(value))}>{inst ? unit(pct, "%", 1) : money(value)}</span>
            </span>
            <span className="ff-mr-meta numeric">
              <span className="ff-mr-meta-left">{member.code} · <span className="ff-mr-scale">
                {cached ? amount(member.latest_assets_yuan, true) : "未下载"}</span></span>
              {inst ? <span className={report ? "ff-inst-delta " + tone(report.change_ratio_pct) : ""}>
                {report ? percent(report.change_ratio_pct) : "未加载"}</span> :
                <ValueMeta {...{member, day, hot, ratio, window}} premium={row?.premium_pct}/>}
            </span>
            <span className="ff-mr-bar">
              {inst ? <i className="fill inst" style={{width: (pct ?? 0) + "%"}}/> : <>
                <i className="mid"/>{value != null && <i className={"fill " + tone(value)}
                  style={{width: Math.abs(Number(value)) / largest * 48 + "%"}}/>}
              </>}
            </span>
          </button>
          {inst && report?.basis && /^https?:\/\//i.test(report.basis) && <a className="ff-inst-link" href={report.basis}
            target="_blank" rel="noreferrer" title="打开定期报告原文">↗</a>}
        </div>;
      })}
    </div>
    {!!members.length && <div className="ff-mr-foot">
      <span>{inst ? (stat.period_label ? stat.period_label + " · 含联接归并" : "未加载") : day ? "角标为≥2x放量" : "近" + tab + "日累计"}</span>
      <span>点击切单只图</span>
    </div>}
  </section>;
}

function ValueMeta({member, day, hot, ratio, window, premium}: {
  member: Member; day: boolean; hot: boolean; ratio?: string | null; window: Model["Total"]; premium?: string | null;
}) {
  if (!member.cached) return <span>—</span>;
  if (!day) return <span>{window.valid_days}/{window.target_days}日</span>;
  return hot ? <span className="ff-mt-hot">{num(ratio, 1)}x</span> : <span className={tone(premium)}>{percent(premium)}</span>;
}
