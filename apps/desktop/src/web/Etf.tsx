import { useState } from "react";
import { api, useRead, type Model } from "./client";
import { Plot } from "./Charts";
import { FlowReadout, Institution, Totals } from "./EtfReadout";
import { useJobs } from "./Jobs";
import { Cards, Link, Notes, ReadState, ReportPeriod, Table, num, unit } from "./shared";
import "../EtfQuery.css";

const profile: Record<string, string> = {
  qc: "全称", jc: "简称", lx: "类型", pub: "成立日", gm: "规模", glr: "管理人", tgr: "托管人",
  glfv: "管理费率", tgfl: "托管费率", bjjz: "比较基准", gzbd: "跟踪标的", ljfh: "累计分红",
};
const metrics: Record<string, string> = {
  institution: "归并后机构占比", personal: "个人占比", total_shares: "总份额", personal_shares: "个人份额",
  institution_shares: "归并后机构份额", feeder_shares: "联接基金份额", reported_institution: "报告机构占比",
  reported_institution_shares: "报告机构份额", reported_feeder: "联接基金占比",
};
function Reports({groups, holders = false}: {groups: Record<string, Model["Report"][]>; holders?: boolean}) {
  const [on, setOn] = useState("");
  const periods = Object.keys(groups).sort().reverse();
  const period = groups[on] ? on : periods[0];
  if (!period) return <p className="subtitle">暂无已入库报告</p>;
  const rows = groups[period];
  return <>
    <ReportPeriod periods={periods} selected={period} change={setOn}/>　<Link url={rows[0].disclosure_url}>报告原文</Link>
    {holders ? <Table columns={["项目", "报告数值", "份额口径"]}>{rows.map(r =>
      <tr key={r.item + r.metric}><td>{metrics[r.metric] ?? r.metric}</td><td>{unit(r.value, r.unit ?? "")}</td><td>{r.item}</td></tr>)}</Table> :
      Object.entries({positions: "前十大重仓", assets: "资产配置", industries: "行业分布"}).map(([key, name]) => {
        const batch = rows.filter(r => r.kind === key);
        return <section key={key}><h2>{name}</h2>
          <Table columns={["名称", "排名", "金额（元）", "占净资产"]}>
            {[...new Set(batch.map(r => r.item))].map(item => {
              const get = (metric: string) => batch.find(r => r.item === item && r.metric === metric);
              return <tr key={item}><td><Link url={get("weight")?.disclosure_url}>{get("name")?.text_value ?? item}</Link></td>
                <td>{get("rank")?.value}</td><td>{num(get("amount")?.value)}</td><td>{unit(get("weight")?.value, "%")}</td></tr>;
            })}</Table></section>;
      })}
  </>;
}

export default function Etf({sid}: {sid: string}) {
  const {revision, run, sending} = useJobs();
  const [tab, setTab] = useState("行情概览");
  const [on, setOn] = useState("");
  const result = useRead("/api/etfs/{sid}", revision, sid);
  const data = result.data;
  const rows = data?.rows ?? [];
  const row = on ? rows.find(r => r.date === on) : rows.at(-1);
  const performance = data?.performance;
  const cached = data && (Object.keys(data.profile).length || rows.some(r => r.unit_nav != null || r.shares != null || r.close != null));
  const quotes = [
    ["场内收盘", num(row?.close, 3)], ["单位净值", num(row?.unit_nav, 4)], ["折溢价率", unit(row?.premium_pct, "%")],
    ["成交额（元）", num(row?.amount_yuan)], ["规模估算（" + (row?.nav_currency ?? "—") + "）", num(row?.estimated_assets)],
  ];
  return <>
    <div className="web-line">
      <button className="web-primary" disabled={!data || sending} onClick={() => run(() => api.update(sid))}>{cached ? "更新数据" : "下载数据"}</button>
      <button className="outline-button" disabled={sending} onClick={() => run(() => api.reports(sid))}>加载报告</button>
    </div>
    <ReadState result={result}/>
    {data && <div className="eq-detail">
      <div className="eq-quotes">{quotes.map(([name, value]) => <div className="eq-quote" key={name}><span>{name}</span><div><strong>{value}</strong></div></div>)}</div>
      <div className="eq-tabrow"><div className="eq-tabs" role="tablist">
        {["行情概览", "投资组合", "跟踪表现", "持有人与公告", "基金档案"].map(k => <button role="tab" aria-selected={tab === k}
          key={k} onClick={() => setTab(k)}>{k}</button>)}</div><span className="subtitle">{row?.date}</span></div>
      <section className="eq-card">
        {tab === "行情概览" && <>
          <div className="web-line"><h2>场内价格与净值</h2>
            {on && <button className="outline-button" onClick={() => setOn("")}>回到最新</button>}</div>
          {cached && <Plot dates={rows.map(r => r.date)} label="ETF 走势" selected={on} select={setOn} series={[
            {name: "收盘", values: rows.map(r => r.close)}, {name: "单位净值", values: rows.map(r => r.unit_nav), color: "#bc8b36"},
          ]}/>}
          <FlowReadout row={row}/>
          <h2>截至 {rows.at(-1)?.date} 的累计净申赎估算</h2><Totals member={data}/>
          <Notes>场内价与净值使用同日数据。沪深 ETF 未披露币种时按人民币展示。</Notes>
        </>}
        {tab === "投资组合" && <Reports groups={data.portfolio}/>}
        {tab === "跟踪表现" && <>
          <Cards items={[["基金收益", unit(performance?.fund_pct, "%")], ["基准收益", unit(performance?.benchmark_pct, "%")],
            ["收益差", unit(performance?.difference_pct, " 个百分点")], ["最大回撤", unit(performance?.max_drawdown_pct, "%")]]}/>
          <p>{performance?.reason}</p><Notes>按同币种相邻单位净值估算，分红按除息日近似再投资。</Notes>
        </>}
        {tab === "持有人与公告" && <>
          <Institution data={data.institution}/><Reports groups={data.holders} holders/>
          <h2>公告</h2>{data.notices.map(n => <p key={n.disclosure_url + n.item}>{n.published_at}　
            <Link url={n.disclosure_url}>{n.text_value}</Link></p>)}
        </>}
        {tab === "基金档案" && <dl className="eq-facts">{Object.entries(data.profile).map(([key, r]) =>
          <div key={key}><dt>{profile[key] ?? key}</dt><dd>{r.text_value}</dd></div>)}</dl>}
      </section>
    </div>}
  </>;
}
