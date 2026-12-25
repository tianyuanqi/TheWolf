import { useEffect, useState } from "react";
import { api, useRead, type Model } from "./client";
import { Job, active, status, useJobs } from "./Jobs";
import { Cards, Notes, ReadState, Segments, Table, num, useAction } from "./shared";

const parts: Record<string, string> = {
  price: "行情", capital: "股本", shares: "日终份额", nav: "单位净值", cumulative_nav: "累计净值",
  profile: "档案", income: "利润表", balance: "资产负债表", cashflow: "现金流量表", pershareindex: "每股指标",
  notice: "公告", dividends: "分红", holders: "持有人", positions: "重仓", industries: "行业", assets: "资产",
};
function beijing(time?: string | null) {
  return time ? new Date(time).toLocaleString("zh-CN", {timeZone: "Asia/Shanghai", hour12: false}) : "—";
}
function Quota() {
  const {revision} = useJobs();
  const result = useRead("/api/balances", revision);
  const {act, error} = useAction();
  return <section className="web-panel">
    <h2>麦蕊额度</h2>
    <ReadState result={result}/>{error}
    {result.data?.length === 0 && <p>没有可用的麦蕊证书配置</p>}
    <Table columns={["证书 / 账号", "每日上限", "今日已用（本机记录值）", "校准偏移", "预计剩余", "状态", "可选操作"]}>
      {result.data?.map(b => <tr key={b.alias}>
        <td>{b.alias} / {b.account}</td><td>{b.daily_limit}</td><td>{b.used}</td><td>{b.adjustment}</td><td>{b.remaining}</td><td>{b.status}</td>
        <td><details><summary>校准用量</summary><form onSubmit={event => {
          event.preventDefault();
          const form = event.currentTarget;
          const used = Number(new FormData(form).get("used"));
          act(async () => {
            await api.calibrate({alias: b.alias, used});
            form.closest("details")?.removeAttribute("open");
            result.reload();
          });
        }}>
          <input aria-label={b.alias + "实际已用"} name="used" type="number" min="0" required placeholder="实际已用"/>
          <button className="outline-button">保存</button></form></details></td>
      </tr>)}</Table>
    <Notes>默认从 0 自动记账。北京时间跨日归零。校准只修正偏移，保留本机实发次数。</Notes>
  </section>;
}

function Plan({item, history, submitted, cancel}: {
  item?: Model["Cache"]; history: boolean; submitted: () => void; cancel: () => void;
}) {
  const {run, sending} = useJobs();
  const [finance, setFinance] = useState(false);
  const [estimate, setEstimate] = useState<Model["Estimate"]>();
  const {act, error} = useAction();
  const scope = {sid: item?.sid, history, finance};
  function preview() {
    act(async () => setEstimate(await api.preview(scope)));
  }
  return <section className="web-panel">
    <div className="web-line"><h2>{item ? item.sid : "全部已缓存标的"} · {history ? "历史补缺" : "日常更新"}</h2>
      {item?.kind !== "etf" && <label><input type="checkbox" checked={finance} disabled={!!estimate}
        onChange={e => setFinance(e.target.checked)}/>包含个股财务</label>}
      {!estimate && <button className="outline-button" onClick={preview}>预览</button>}
      <button className="outline-button" onClick={cancel}>取消</button>
    </div>{error}
    {estimate && <div className="web-line">
      <span>{estimate.count} 只标的　预计麦蕊 {estimate.estimated_requests} 次</span>
      {estimate.balances.map(b => <span key={b.alias}>{b.alias} 余 {b.remaining} 次</span>)}
      <button className="web-primary" disabled={!estimate.count || sending} onClick={async () => {
        const {targets, first, last} = estimate;
        if (await run(() => api.execute({...scope, targets, first, last}))) submitted();
        else setEstimate(undefined);
      }}>确认更新</button>
    </div>}
  </section>;
}

function Inventory({submitted}: {submitted: () => void}) {
  const {revision, sending, run} = useJobs();
  const [q, search] = useState("");
  const [kind, setKind] = useState("全部");
  const [pending, setPending] = useState(false);
  const [limit, setLimit] = useState(50);
  const [plan, setPlan] = useState<{item?: Model["Cache"]; history: boolean}>();
  const result = useRead("/api/inventory", revision, undefined, {
    q, kind: kind === "ETF" ? "etf" : kind === "股票" ? "stock" : null, pending,
  });
  const data = result.data;
  const settings = useRead("/api/settings");
  const {act, error} = useAction();
  return <>
    <Quota/>
    <section className="web-panel">
      <div className="web-line"><h2>缓存清单</h2>
        <span>统一历史年限</span>
        <div className="segmented">{([3, 5, 10] as const).map(n =>
          <button key={n} aria-pressed={settings.data?.years === n} onClick={() => act(async () => {
            await api.years(n); settings.reload(); result.reload(); setPlan(undefined);
          })}>{n} 年</button>)}</div>
        <button className="web-primary" onClick={() => setPlan({history: false})}>批量更新</button>
        <button className="outline-button" onClick={() => setPlan({history: true})}>历史补缺</button>
      </div>
      <ReadState result={settings}/>{error}
      {plan && <Plan key={(plan.item?.sid ?? "") + plan.history} {...plan} submitted={submitted} cancel={() => setPlan(undefined)}/>}
      <ReadState result={result}/>
      {data && <Cards items={[["已缓存股票", data.stocks], ["已缓存 ETF", data.etfs], ["仅有目录", data.catalog_only],
        ["待处理", data.pending], ["用量 / 软上限", num(data.size_bytes / 1e9, 4) + " / " + num(data.soft_limit_bytes == null ? null : data.soft_limit_bytes / 1e9, 0) + " GB"]]}/>}
      <div className="web-line">
        <input type="search" aria-label="搜索缓存" placeholder="代码或简称" value={q} onChange={e => search(e.target.value)}/>
        <Segments label="标的类别" items={["全部", "股票", "ETF"]} value={kind} change={setKind}/>
        <label><input type="checkbox" checked={pending} onChange={e => setPending(e.target.checked)}/>仅待处理</label>
      </div>
      <Table columns={["标的", "覆盖区间", "最近入库（北京）", "缺口", "操作"]}>
        {data?.items.slice(0, limit).map(item => {
          const coverage = Object.entries(item.coverage);
          return <tr key={item.sid}><td>{item.name}　{item.sid}</td>
            <td>{!coverage.length ? "仅有目录" : <details><summary>已缓存 {coverage.length} 项</summary>
              {coverage.map(([key, dates]) => <p key={key}>{parts[key] ?? key}　{dates.join(" 至 ")}</p>)}</details>}</td>
            <td>{beijing(item.last_saved)}</td>
            <td>{!!item.gaps.length && <details><summary>待补 {item.gaps.length} 项</summary>
              {item.gaps.map((g, i) => <p className="web-gap" key={i}>{parts[g.part] ?? g.part} · {status(g.status)} · {g.reason}　{g.dates.join("、")}</p>)}</details>}</td>
            <td>{item.can_update && <div className="web-line">
              <button className="outline-button" disabled={sending} onClick={async () => {
                if (await run(() => api.update(item.sid, {daily: coverage.length > 0}))) submitted();
              }}>{coverage.length ? "更新数据" : "下载数据"}</button>
              <button className="outline-button" onClick={() => {setPlan({item, history: true}); window.scrollTo(0, 0);}}>补缺预览</button>
            </div>}</td>
          </tr>;
        })}</Table>
      {!data?.items.length && <p className="subtitle">暂无匹配标的</p>}
      {data && data.items.length > limit && <button className="outline-button" onClick={() => setLimit(limit + 50)}>显示更多</button>}
    </section>
  </>;
}

function Records() {
  const {revision, current} = useJobs();
  const result = useRead("/api/updates", revision);
  const running = result.data?.some(active);
  useEffect(() => {
    if (!running) return;
    const timer = setTimeout(result.reload, 1500);
    return () => clearTimeout(timer);
  }, [result.data, running]);
  return <section className="web-panel">
    <ReadState result={result}/>
    {result.data?.length === 0 && <p>暂无更新记录</p>}
    {result.data?.map(ticket => <div className="web-record" key={ticket.job_id}>
      <p className="subtitle">{beijing(ticket.created_at)}　{ticket.target}　麦蕊已发送 {ticket.sent_requests} 次</p>
      {current?.job_id === ticket.job_id ? <p>#{ticket.job_id} {status(current.status)} · 见上方当前记录</p> : <Job job={ticket}/>}
    </div>)}
  </section>;
}
export default function Console() {
  const [tab, setTab] = useState("缓存与额度");
  return <main id="dc-main" className="dc-content" tabIndex={-1}>
    <header className="dc-heading"><h1>数据控制台</h1><Segments items={["缓存与额度", "更新记录"]} label="控制台" value={tab} change={setTab}/></header>
    {tab === "更新记录" ? <Records/> : <Inventory submitted={() => {setTab("更新记录"); window.scrollTo(0, 0);}}/>}
  </main>;
}
