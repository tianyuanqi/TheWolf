import { useState } from "react";
import { api, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { Notes, ReadState, Segments, num, useAction } from "./shared";
import Stock from "./Stock";
import Etf from "./Etf";
import "../stockLookup.css";

export default function Lookup({initial}: {initial?: Model["Security"]}) {
  const {revision, run, sending} = useJobs();
  const [selected, setSelected] = useState(initial);
  const [tab, setTab] = useState("目录");
  const [q, search] = useState("");
  const [limit, setLimit] = useState(50);
  const {act, error} = useAction();
  const directory = useRead("/api/securities", revision, undefined, {q});
  const favorites = useRead("/api/favorites", revision);
  const recent = useRead("/api/recent", revision);
  const list = tab === "自选" ? favorites : tab === "最近浏览" ? recent : directory;
  const starred = favorites.data?.some(item => item.sid === selected?.sid);
  function visit(item: Model["Security"]) {
    setSelected(item);
    act(async () => { await api.visit(item.sid); recent.reload(); });
  }
  return <div className="sk-workspace">
    <aside className="sk-watchlist">
      <div className="sk-search"><input type="search" placeholder="代码 / 简称 / 拼音" aria-label="搜索股票和 ETF" value={q}
        onChange={e => {search(e.target.value); setTab("目录"); setLimit(50);}}/></div>
      <div className="web-line"><Segments items={["目录", "自选", "最近浏览"]} label="标的列表" value={tab} change={setTab}/></div>
      <button className="outline-button" disabled={sending} onClick={() => run(api.catalog)}>更新目录</button>
      <ReadState result={list}/>
      <div className="sk-list-caption">{list.data?.length ?? 0} 只标的</div>
      {list.data?.slice(0, limit).map(item => <div key={item.sid} className="sk-stock-entry" data-current={item.sid === selected?.sid}>
        <button className="sk-stock-row" onClick={() => visit(item)}>
          <span><b>{item.name}</b><small>{item.sid} · {item.kind === "stock" ? "股票" : "ETF"}</small>
            {item.traded_on && <small>{item.traded_on}　{num(item.close, item.kind === "etf" ? 3 : 2)}</small>}</span>
        </button></div>)}
      {list.data && list.data.length > limit && <button className="outline-button" onClick={() => setLimit(limit + 50)}>显示更多</button>}
    </aside>
    <main id="sk-main" className="web-detail" tabIndex={-1}>
      {error}
      {!selected ? <><h1>标的查询</h1><p>从左侧选择股票或 ETF。首次使用请点击“更新目录”。</p></> :
        <div key={selected.sid}>
          <div className="web-line"><h1>{selected.name}</h1><span>{selected.sid}</span>
            <button className="outline-button" disabled={!favorites.data} onClick={() => act(async () => {
              await api.favorite(selected.sid, !starred); favorites.reload();
            })}>{starred ? "取消自选" : "加入自选"}</button></div>
          <Notes>麦蕊目录 · {selected.kind === "stock" ? "沪深 A 股" : "场内 ETF"}　上市日 {selected.listed ?? "—"}</Notes>
          {selected.kind === "stock" ? <Stock sid={selected.sid}/> : <Etf sid={selected.sid}/>}
        </div>}
    </main>
  </div>;
}
