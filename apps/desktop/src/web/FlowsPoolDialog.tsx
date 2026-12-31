import { useState } from "react";
import { ActionDialog } from "../Workspace";
import { api, message, useRead, type Model } from "./client";
import { amount } from "./flowsView";
import { active, useJobs } from "./Jobs";
import { ReadState } from "./shared";

type Pool = Model["FlowPool"];

export function FlowsPoolDialog({data, close}: {data: Model["Flows"]; close: (id: number) => void}) {
  const {revision, sending, current: job, error: jobError, run} = useJobs();
  const [startedHere, setStartedHere] = useState(false);
  // 单独更新 ETF 的目标为 etf，双目录更新为 catalog。受理后继续跟踪同一张任务单。
  const catalogJob = job?.target === "etf" || job?.target === "catalog" ? job : undefined;
  const updating = (startedHere && sending) || active(catalogJob);
  const requestError = startedHere || catalogJob ? jobError : "";
  const catalogError = requestError || (!updating && catalogJob?.reason);
  const catalog = useRead("/api/securities", revision, undefined, {kind: "etf"}, {keepPrevious: true});
  const [pools, setPools] = useState(data.pools);
  const [id, setId] = useState(data.active_pool_id);
  const [draft, setDraft] = useState<string>();
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const current = pools.find(p => p.pool_id === id)!;
  const listed = new Map(catalog.data?.map(item => [item.sid, item]));
  // 空目录时仍可移出和重新勾选已知成员。
  for (const pool of data.pools) {
    for (const sid of pool.members) {
      if (listed.has(sid)) continue;
      const m = data.members.find(member => member.sid === sid);
      listed.set(sid, {kind: "etf", sid, name: m?.name ?? sid, short_name: m?.short_name, pinyin: null, listed: null,
        tracking_index: m?.tracking_index, cached: m?.cached, latest_assets_yuan: m?.latest_assets_yuan});
    }
  }
  const match = query.trim().toUpperCase();
  const filtered = [...listed.values()].filter(item => [item.sid, item.name, item.short_name, item.tracking_index, item.pinyin]
    .some(field => field?.toUpperCase().includes(match)));

  function replace(pool: Pool) {
    setPools(old => old.map(p => p.pool_id === pool.pool_id ? pool : p));
  }
  /** 输入法组合期间只保存本地草稿。切换池、完成或按回车时提交一次名称。 */
  async function act(work: () => void | Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (draft != null && draft.trim() !== current.name) replace(await api.editPool(id, {name: draft}));
      setDraft(undefined);
      await work();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function done() { act(() => close(id)); }
  function toggle(sid: string, checked: boolean) {
    const members = checked ? [...current.members, sid] : current.members.filter(s => s !== sid);
    act(async () => replace(await api.editPool(id, {members})));
  }

  return <ActionDialog label="管理观察池" className="ff-dialog" close={done}>
    <header className="ff-dialog-head">
      <h2>管理观察池</h2><button className="outline-button" disabled={busy} onClick={done}>完成</button>
    </header>
    <div className="ff-dialog-body">
      {error && <p role="alert">{error}</p>}
      <div className="ff-pool-mgr">
        <div className="ff-mgr-left">
          <div className="ff-mgr-pool-list">
            {pools.map(p => <button key={p.pool_id} className={"ff-mgr-pool-btn" + (id === p.pool_id ? " active" : "")}
              aria-pressed={id === p.pool_id} disabled={busy} onClick={() => act(() => setId(p.pool_id))}>
              <strong><span>{p.pool_id === id ? draft ?? p.name : p.name}</span>{p.is_home && <span className="ff-home-pill">首页</span>}</strong>
              <small>{p.members.length} 只 ETF</small>
            </button>)}
          </div>
          <form className="ff-mgr-new" onSubmit={e => {
            e.preventDefault();
            const form = e.currentTarget;
            const name = String(new FormData(form).get("name"));
            act(async () => {
              const pool = await api.newPool({name});
              setPools(old => [...old, pool]);
              setId(pool.pool_id);
              form.reset();
            });
          }}>
            <input name="name" id="mgr-new-pool-name" placeholder="新建观察池名称…" aria-label="新建观察池名称" maxLength={24} required/>
            <button className="popover-primary-btn" disabled={busy}>新建</button>
          </form>
        </div>
        <div className="ff-mgr-right">
          <div className="ff-mgr-top-row">
            <input id="mgr-edit-name" aria-label="观察池名称" maxLength={24} value={draft ?? current.name} disabled={busy}
              onChange={e => setDraft(e.target.value)} onKeyDown={e => {
                if (e.key === "Enter" && !e.nativeEvent.isComposing) act(() => {});
              }}/>
            <button className="outline-button" disabled={busy || current.is_home}
              onClick={() => act(async () => setPools(await api.homePool(id)))}>
              {current.is_home ? "已设为首页绑定池" : "设为首页绑定池"}
            </button>
            <button className="ff-danger-btn" disabled={busy || pools.length === 1} onClick={() => act(async () => {
              const remaining = await api.deletePool(id);
              setPools(remaining);
              setId(remaining[0].pool_id);
            })}>删除此池</button>
          </div>
          <div className="ff-mgr-catalog-head">
            <span>从沪深 ETF 目录勾选成员（<strong>{current.members.length}</strong> 只 · 移出不删本地数据）</span>
            <button className="rail-link" disabled={sending || updating} onClick={() => {
              setStartedHere(true);
              run(() => api.catalog("etf"));
            }}>{updating ? "更新中…" : "更新 ETF 目录"}</button>
          </div>
          {catalogError && <p role="alert">{catalogError}</p>}
          <input type="search" id="mgr-search" className="ff-search-input" value={query} onChange={e => setQuery(e.target.value)}
            aria-label="搜索 ETF" placeholder="搜索代码、ETF 简称、跟踪指数或拼音…"/>
          <ReadState result={catalog}/>
          <div className="ff-catalog-list">{filtered.map(item => <label className="ff-cat-row" key={item.sid}>
            <input type="checkbox" data-toggle-sid={item.sid} checked={current.members.includes(item.sid)}
              disabled={busy} onChange={e => toggle(item.sid, e.target.checked)}/>
            <span className="ff-cat-meta" title={item.name}>
              <strong>{item.short_name ?? item.name}</strong>
              <span className="numeric">{item.sid} · {item.tracking_index ?? "—"}
                {item.latest_assets_yuan != null && " · 规模 " + amount(item.latest_assets_yuan, true)}</span>
            </span>
            <span className="ff-cat-state">{item.cached == null ? "—" : item.cached ? "本地已有数据" : "未下载"}</span>
          </label>)}
            {!filtered.length && catalog.data && <div className="ff-event-empty">未匹配到沪深 ETF</div>}
          </div>
        </div>
      </div>
    </div>
    <footer className="ff-dialog-foot">
      <span className="ov-meta">新增未下载 ETF 不会自动联网，关闭后可按缺口补齐当前池。</span>
      <button className="popover-primary-btn" onClick={done} disabled={busy}>关闭并查看</button>
    </footer>
  </ActionDialog>;
}
