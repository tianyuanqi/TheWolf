import { useState } from "react";
import { api, useRead, type Model, type Period } from "./client";
import { Periods, Plot, PriceChart } from "./Charts";
import { useJobs } from "./Jobs";
import { Cards, Link, Notes, ReadState, ReportPeriod, Segments, Sources, Table, num, unit } from "./shared";

const indicators: Record<string, string> = {
  revenue: "营业总收入", parent: "归母净利润", adjusted: "扣非归母净利润", roe: "加权 ROE",
  eps: "基本 EPS", cash_per_share: "每股经营现金流", gross_margin: "毛利率", net_margin: "净利率",
};
const peers: Record<string, string> = {
  market_value: "总市值", change_rate_5_days: "近 5 日涨幅", pe_ttm: "PE-TTM", operating_income_total: "累计营收",
  parent_holder_net_profit: "累计归母净利润", index_weighted_avg_roe: "加权 ROE",
};
const dividend: Record<string, string> = {
  send: "派现", give: "送股", change: "转增", cdate: "除权日", edate: "股权登记日", hdate: "红股上市日",
  line: "进度", djr: "登记日", djdate: "登记日",
};

function Finance({data}: {data: Model["StockDetail"]}) {
  const [on, setOn] = useState("");
  const [metric, setMetric] = useState("revenue");
  const current = data.trends.find(t => t.period === on) ?? data.trends.at(-1);
  return <>
    {!current ? <p className="subtitle">暂无财务四表</p> : <>
      <ReportPeriod periods={data.trends.map(t => t.period).reverse()} selected={current.period} change={setOn}/>
      {current.is_latest && "　最新"}　{current.links.map(url => <Link key={url} url={url}>披露原文　</Link>)}
      <Table columns={["指标", "本期", "同比", "缺项原因"]}>
        {Object.entries(current.metrics).map(([key, m]) => <tr key={key}>
          <td><button className="web-link" aria-pressed={key === metric} onClick={() => setMetric(key)}>{indicators[key]}</button></td>
          <td>{unit(m.value, m.unit)}</td><td>{unit(m.yoy, m.yoy_unit)}</td><td>{m.reason ?? m.yoy_reason}</td></tr>)}</Table>
      <Plot label="财务趋势" dates={data.trends.map(t => t.period)} select={setOn} selected={current.period}
        series={[{name: indicators[metric] + "（" + current.metrics[metric].unit + "）", values: data.trends.map(t => t.metrics[metric].value), bar: true}]}/>
      <Sources items={Object.values(current.inputs[current.period] ?? {})}/>
    </>}
    <h2>分红送转</h2>
    <Table columns={["所属日", "项目", "数值或进度", "披露日"]}>
      {data.dividends.map(r => <tr key={r.kind + r.item + r.as_of_date}><td>{r.as_of_date}</td><td>{dividend[r.item] ?? r.item}</td>
        <td>{r.text_value ?? unit(r.value, r.unit ?? "")}</td><td><Link url={r.disclosure_url}>{r.published_at}</Link></td></tr>)}</Table>
  </>;
}

function Business({info}: {info: Model["Supplements"]}) {
  const [on, setOn] = useState("");
  const periods = Object.keys(info.business).sort().reverse();
  const period = info.business[on] ? on : periods[0];
  if (!period) return <p>暂无经营分析</p>;
  const group = info.business[period];
  return <>
    <ReportPeriod periods={periods} selected={period} change={setOn}/>
    <p>{group.introduction?.[0]?.item}</p>
    {Object.entries({product: "产品", industry: "行业", region: "地区"}).map(([key, name]) => {
      const rows = group[key] ?? [];
      return <section key={key}><h2>{name}</h2>
        <Table columns={["分项", "收入（元）", "占比", "来源"]}>{[...new Set(rows.map(r => r.item))].map(item => {
          const cells = rows.filter(r => r.item === item);
          return <tr key={item}><td>{item}</td><td>{num(cells.find(r => r.metric === "income")?.value)}</td>
            <td>{unit(cells.find(r => r.metric === "ratio")?.value, "%")}</td><td>{cells[0].source}</td></tr>;
        })}</Table></section>;
    })}
  </>;
}

function Peers({info}: {info: Model["Supplements"]}) {
  const [metric, setMetric] = useState("market_value");
  const rows = info.peers[metric] ?? [];
  const ranks = new Map(rows.filter(r => r.metric.endsWith(".rank")).map(r => [r.item, r.value]));
  const median = rows.find(r => r.metric.endsWith(".median"));
  return <>
    <h2>{info.industry ?? "暂无行业对比"}　{info.as_of}</h2>
    <details><summary>同行名单（{info.members.length}）</summary>{info.members.join("、")}</details>
    <div className="web-line">
      <select aria-label="同行指标" value={metric} onChange={e => setMetric(e.target.value)}>
        {Object.entries(peers).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      {["market_value", "change_rate_5_days", "pe_ttm"].includes(metric) ? "行情日" : "报告期"} {rows[0]?.report_date ?? "—"}
     　行业中位数 {unit(median?.value, median?.unit ?? "")}
    </div>
    <Table columns={["证券", peers[metric], "原排名"]}>
      {rows.filter(r => r.metric === metric).map(r => <tr key={r.item}><td>{r.item}</td><td>{unit(r.value, r.unit ?? "")}</td>
        <td>{ranks.get(r.item) ?? "—"}</td></tr>)}</Table>
  </>;
}

function Valuation({row}: {row: Model["Valuation"]}) {
  return <>
    <p>估值日 {row.date}　生效总股本 {num(row.capital.shares, 0)} 股　财报期 {row.period ?? "—"}　{row.capital.confirmation}</p>
    <Table columns={["估值", "倍数", "财务分母（元）", "说明"]}>
      {[row.pe_ttm, row.pb, row.ps].map((m, i) => <tr key={i}><td>{["PE-TTM", "PB", "PS"][i]}</td>
        <td>{num(m.value)}</td><td>{num(m.denominator)}</td><td>{m.reason ?? m.estimate}</td></tr>)}</Table>
    <Notes>麦蕊不复权收盘价 × 当日实际生效总股本。事后公告确认仅用于复盘。财务分母取当日收盘时已公开的资料。</Notes>
    <Sources items={[row.price_basis, row.capital.basis, ...Object.values(row.inputs).flatMap(x => Object.values(x))]}/>
  </>;
}

export default function Stock({sid}: {sid: string}) {
  const {revision, run, sending} = useJobs();
  const [options, setOptions] = useState<Model["Options"]>({});
  const [tab, setTab] = useState("走势概览");
  const [period, setPeriod] = useState<Period>("day");
  const [focus, setFocus] = useState("");
  const [mode, setMode] = useState("累计");
  const [annual, setAnnual] = useState(false);
  const result = useRead("/api/stocks/{sid}", revision, sid,
    {period, focus: focus || null, quarter: mode === "单季", annual}, {keepPrevious: true});
  const data = result.data;
  const latest = data?.valuations.at(-1);
  const row = focus ? data?.valuations.find(r => r.date === focus) : latest;
  return <>
    <div className="web-line">
      <button className="web-primary" disabled={!data || sending} onClick={() => run(() => api.update(sid, options))}>
        {data?.cached ? "更新数据" : "下载数据"}</button>
      {(["finance", "business", "peers"] as const).map((key, i) => <label key={key}>
        <input type="checkbox" checked={!!options[key]} onChange={e => setOptions({...options, [key]: e.target.checked})}/>
        {["财务四表与近年分红", "经营分析", "行业对比"][i]}</label>)}
    </div>
    <ReadState result={result}/>
    {data && <>
      <Cards items={[["最近成交日", latest?.date], ["不复权收盘（元）", num(latest?.close)],
        ["总市值（元）", num(latest?.market_cap)], ["PE-TTM", num(latest?.pe_ttm.value)], ["PB", num(latest?.pb.value)], ["PS", num(latest?.ps.value)]]}/>
      <p>{latest?.reason} {latest?.capital.confirmation}</p>
      <div className="web-line"><Segments label="股票详情" items={["走势概览", "财务趋势", "经营分析", "行业对比"]} value={tab} change={setTab}/></div>
      <section className="web-panel">
        {tab === "走势概览" && <>
          <Periods period={period} change={next => {setPeriod(next); setFocus("");}}/>
          <PriceChart stock chart={data.chart} focus={focus} select={setFocus}/>
          <h2>总市值与估值参考（元）</h2>
          {row && <Valuation row={row}/>}
          {latest && <Plot label="逐日总市值" dates={data.valuations.map(v => v.date)} select={date => {setPeriod("day"); setFocus(date);}} selected={focus}
            series={[{name: "总市值（元）", values: data.valuations.map(v => v.market_cap)}]}/>}
        </>}
        {tab === "财务趋势" && <>
          <div className="web-line"><Segments label="财务口径" items={["累计", "单季"]} value={mode} change={setMode}/>
            <label><input type="checkbox" checked={annual} onChange={e => setAnnual(e.target.checked)}/>年度与最新</label></div>
          <Finance data={data}/>
        </>}
        {tab === "经营分析" && <Business info={data.supplements}/>}
        {tab === "行业对比" && <Peers info={data.supplements}/>}
      </section>
    </>}
  </>;
}
