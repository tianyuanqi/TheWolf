import { useState } from "react";
import { api, useRead, type Period } from "./client";
import { Periods, Plot, PriceChart } from "./Charts";
import { useJobs } from "./Jobs";
import { Cards, Change, Notes, ReadState, Sources, num } from "./shared";

const names: Record<string, string> = {"000001.SH": "上证指数", "000688.SH": "科创 50", "399001.SZ": "深证成指", "399006.SZ": "创业板指"};

export default function Overview() {
  const {revision, sending, run} = useJobs();
  const [period, setPeriod] = useState<Period>("day");
  const [sid, setSid] = useState("000001.SH");
  const [focus, setFocus] = useState("");
  const [on, setOn] = useState("");
  const result = useRead("/api/overview", revision, undefined, {period}, {keepPrevious: true});
  const data = result.data;
  const rows = data?.turnover ?? [];
  const selected = on ? rows.find(r => r.date === on) : rows.at(-1);
  const hasData = data && (Object.values(data.indices).some(c => c.bars.length) || rows.some(r => Object.keys(r.inputs).length));
  return <>
    <header className="page-heading"><div><h1>行情总览</h1><p className="subtitle">A 股市场 · 最近收盘日 {rows.at(-1)?.date}</p></div>
      <button className="web-primary" disabled={sending || !data} onClick={() => run(api.overview)}>{hasData ? "更新数据" : "下载数据"}</button></header>
    <ReadState result={result}/>
    {data && <>
      <div className="section-line"><h2>市场概况</h2><Periods period={period} change={v => {setPeriod(v); setFocus("");}}/></div>
      <table className="metric-table"><thead><tr><th>指数</th><th>实际日期</th><th>收盘点位</th><th>涨跌幅</th></tr></thead>
        <tbody>{Object.entries(data.indices).map(([id, chart]) => {
          const bar = chart.bars.at(-1);
          return <tr key={id} className={sid === id ? "selected" : ""} onClick={() => {setSid(id); setFocus("");}}>
            <td><button className="metric-select" aria-pressed={sid === id}>{names[id]}<small>{id}</small></button></td>
            <td>{bar?.date ?? "—"}</td><td className="numeric metric-value">{num(bar?.close)}</td><td><Change value={bar?.change_pct}/></td></tr>;
        })}</tbody></table>
      <section className="chart-section"><h2>{names[sid]}</h2>
        <PriceChart chart={data.indices[sid]} focus={focus} select={setFocus}/>
        <Notes>麦蕊指数行情。均线按原始收盘点位计算，缺日后重新累计。</Notes>
      </section>
      <section className="chart-section"><h2>三市 A 股成交额 · {selected?.date}</h2>
        <Cards items={[["沪市（元）", num(selected?.amounts.SH)], ["深市（元）", num(selected?.amounts.SZ)],
          ["北市（元）", num(selected?.amounts.BJ)], ["合计（元）", num(selected?.total_yuan)]]}/>
        {rows.some(r => r.total_yuan != null) && <Plot label="三市成交额" dates={rows.map(r => r.date)}
          series={[{name: "成交额（元）", values: rows.map(r => r.total_yuan), bar: true}]} select={setOn} selected={on}/>}
        <Sources items={Object.values(selected?.inputs ?? {})}/>
      </section>
    </>}
  </>;
}
