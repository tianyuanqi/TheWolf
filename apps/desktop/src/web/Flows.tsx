import { useState } from "react";
import { api, useRead, type Model } from "./client";
import { Plot } from "./Charts";
import { useJobs } from "./Jobs";
import { Change, Link, Notes, ReadState, Segments, Sources, Table, num, unit } from "./shared";
import "../etfFlow.css";

export function Totals({member}: {member: Model["Member"]}) {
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

const fields = {"净申赎估算（元）": "flow_yuan", "份额（份）": "shares", "收盘（元）": "close", "成交额（元）": "amount_yuan"} as const;
export default function Flows() {
  const {revision, sending, run} = useJobs();
  const [sid, setSid] = useState("");
  const [focus, setFocus] = useState("");
  const [metric, setMetric] = useState<keyof typeof fields>("净申赎估算（元）");
  const result = useRead("/api/flows", revision, undefined, {focus: focus || null}, {keepPrevious: true});
  const data = result.data;
  const members = Object.entries(data?.members ?? {});
  const selected = sid || members[0]?.[0];
  const member = data?.members[selected];
  const rows = member?.rows ?? [];
  // 新的合计返回前，表头日期和表格仍与上次合计对应。
  const on = result.query?.focus || rows.at(-1)?.date;
  const cached = members.some(([, m]) => m.rows.some(r => r.close != null || r.shares != null || r.unit_nav != null));
  return <>
    <header className="page-heading etf-heading">
      <div><h1>大资金动向</h1><p className="subtitle">四只核心 ETF · 份额与净申赎估算</p></div>
      <button className="web-primary" disabled={!data || sending} onClick={() => run(api.flows)}>{cached ? "更新数据" : "下载数据"}</button>
    </header>
    <ReadState result={result}/>
    {data && member && <>
      <section className="etf-panel">
        <h2>{on}　净申赎估算小计 <Change value={data.amount_yuan} suffix=" 元"/>　有效 {data.valid_members}/4 只</h2>
        <Table columns={["ETF", "收盘", "单位净值", "日终份额", "可比份额差", "净申赎估算（元）", "折算"]}>
          {members.map(([id, m]) => {
            const row = m.rows.find(r => r.date === on);
            return <tr key={id}><td><button className="web-link" aria-pressed={selected === id} onClick={() => setSid(id)}>{id}</button></td>
              <td>{num(row?.close, 3)}</td><td>{num(row?.unit_nav, 4)}</td><td>{num(row?.shares)}</td>
              <td>{num(row?.comparable_difference)}</td><td><Change value={row?.flow_yuan} suffix=""/></td>
              <td>{conversion(row) ?? "—"}</td></tr>;
          })}</Table>
        <Notes>仅合计有可比份额差和同日人民币单位净值的成员。净申赎估算无法区分机构与个人。</Notes>
      </section>
      <section className="etf-panel">
        <div className="web-line"><h2>{selected}</h2><Segments items={Object.keys(fields) as (keyof typeof fields)[]} value={metric} change={setMetric} label="单只走势"/>
          {focus && <button className="outline-button" onClick={() => setFocus("")}>回到最新</button>}</div>
        <Totals member={member}/>
        {cached && <Plot key={selected} dates={rows.map(r => r.date)} label={metric} series={[{name: metric, values: rows.map(r => r[fields[metric]]), bar: fields[metric] === "flow_yuan"}]}
          selected={focus} select={setFocus}/>}
        <FlowReadout row={rows.find(r => r.date === on)}/>
      </section>
      <section className="etf-panel"><div className="section-line"><h2>机构持仓</h2>
        <button className="outline-button" disabled={sending} onClick={() => run(api.poolReports)}>加载报告</button></div>
        {members.map(([id, m]) => <div className="web-line" key={id}><strong>{id}</strong><Institution data={m.institution}/></div>)}
      </section>
    </>}
  </>;
}
