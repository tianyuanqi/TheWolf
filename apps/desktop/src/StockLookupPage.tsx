import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient } from "./apiClient";
import { type Catalog, type Stock, StockClient } from "./stockLookupClient";
import { errorText, Star, StockMaterials, stockName } from "./StockMaterials";
import type { PeerVisit } from "./StockResearch";
import "./overview.css";
import "./stockLookup.css";

type Intent = { stock: Stock; selected: boolean; token: string };

function bookmarkStock() {
  const id = new URLSearchParams(location.hash.slice(1)).get("stock");
  return id && history.state?.stockWorkspace !== id ? id : "";
}

function addressStock(id: string) {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.has("wolf-run")) params.delete("stock-query");
  params.set("page", "stock-query");
  if (id) params.set("stock", id); else params.delete("stock");
  // 同页刷新按自选和浏览顺序恢复。复制到新窗口的证券链接仍能直达该股。
  history.replaceState({...history.state, stockWorkspace: id}, "", "#" + params);
}

function Workspace({client, scope, theme, homeRequest}: {client: StockClient; scope: string; theme: string; homeRequest:number}) {
  const [bookmark] = useState(bookmarkStock);
  const [selected, setSelected] = useState(bookmark);
  const [restoring, setRestoring] = useState(!bookmark);
  const [defaultError, setDefaultError] = useState("");
  const [peerStack,setPeerStack]=useState<PeerVisit[]>([]);
  const [restored,setRestored]=useState<PeerVisit["context"]>();
  const [recent, setRecent] = useState<Stock[]>([]);
  const [recentError, setRecentError] = useState("");
  const [favorites, setFavorites] = useState<Stock[]>();
  const [favError, setFavError] = useState("");
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState<Intent>();
  const [searching, setSearching] = useState(false);
  const [watchOpen, setWatchOpen] = useState(false);
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [catalog, setCatalog] = useState<(Catalog & {query:string})>();
  const [catalogError, setCatalogError] = useState("");
  const [catalogRetry, setCatalogRetry] = useState(0);
  const [searchBusy, setSearchBusy] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  const composing = useRef(false);
  const lifetime = useRef<AbortController | undefined>(undefined);
  const syncing = useRef<BroadcastChannel | undefined>(undefined);
  const favGeneration = useRef(0);
  const locked = useRef(false);
  const restoreRequest = useRef<AbortController | undefined>(undefined);
  const recentGeneration = useRef(0);
  const visits = useRef<{id:string; token:string}[]>([]);
  const visitWork = useRef<Promise<void> | undefined>(undefined);

  const readFavorites = useCallback(async () => {
    const signal = lifetime.current?.signal;
    if (!signal || locked.current) return;
    const ticket = ++favGeneration.current;
    try {
      const data = await client.favorites(signal);
      if (signal.aborted || ticket !== favGeneration.current) return;
      setFavorites(data.items); setFavError("");
    } catch (e) { if (!signal.aborted && ticket === favGeneration.current) setFavError(errorText(e)); }
  }, [client]);
  const readRecent = useCallback(async () => {
    const signal = lifetime.current?.signal;
    if (!signal || visits.current.length) return;
    const ticket = ++recentGeneration.current;
    try {
      const data = await client.recent(signal);
      if (!signal.aborted && ticket === recentGeneration.current) { setRecent(data.items); setRecentError(""); }
    } catch (e) { if (!signal.aborted && ticket === recentGeneration.current) setRecentError(errorText(e)); }
  }, [client]);
  function saveVisits() {
    const signal = lifetime.current?.signal;
    if (!signal || visitWork.current || !visits.current.length) return;
    ++recentGeneration.current;
    visitWork.current = (async () => {
      try {
        // 同页连选按点击顺序保存。若回执丢失，沿用原标识重试后再处理下一次点选。
        while (visits.current.length) {
          const {id, token} = visits.current[0];
          const data = await client.recordVisit(id, token);
          visits.current.shift();
          if (!signal.aborted) {
            setRecent(data.items); setRecentError(""); syncing.current?.postMessage("recent");
          }
        }
      } catch (e) { if (!signal.aborted) setRecentError(errorText(e)); }
      finally { visitWork.current = undefined; }
    })();
  }
  const restoreDefault = useCallback(async () => {
    restoreRequest.current?.abort();
    const controller = new AbortController();
    restoreRequest.current = controller;
    setDefaultError(""); setRestoring(true); setSelected(""); setPeerStack([]); setRestored(undefined);
    try {
      await visitWork.current;
      if (controller.signal.aborted) return;
      const {stock} = await client.defaultStock(controller.signal);
      if (!controller.signal.aborted) {
        const id = stock?.id ?? "";
        addressStock(id); setSelected(id);
      }
    } catch (e) { if (!controller.signal.aborted) setDefaultError(errorText(e)); }
    finally { if (!controller.signal.aborted) setRestoring(false); }
  }, [client]);
  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    const channel = new BroadcastChannel("wolf-stock-favorites-" + scope);
    syncing.current = channel;
    channel.onmessage = event => { if (event.data === "recent") void readRecent(); else void readFavorites(); };
    const sync = () => { void readFavorites(); void readRecent(); };
    const visible = () => { if (!document.hidden) sync(); };
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", visible);
    sync();
    return () => { controller.abort(); channel.close(); window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", visible); };
  }, [scope, readFavorites, readRecent]);
  useEffect(() => {
    if (homeRequest || !bookmark) {
      setSearching(false); setInput(""); setQuery(""); setOffset(0);
      void restoreDefault();
    }
    return () => restoreRequest.current?.abort();
  }, [bookmark, homeRequest, restoreDefault]);

  // 目录随库读取。输入法合成结束才变更 query，过期响应不能替换新搜索。
  useEffect(() => {
    const controller = new AbortController();
    setSearchBusy(true); setCatalogError("");
    const timer = window.setTimeout(async () => {
      try {
        const page = await client.catalog(query, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (offset && catalog && (catalog.updated_at !== page.updated_at || catalog.total !== page.total)) {
          setOffset(0); return;
        }
        setCatalog(previous => ({...page, query, items: offset && previous?.query === query
          ? [...previous.items.slice(0, offset), ...page.items] : page.items}));
      } catch (e) { if (!controller.signal.aborted) setCatalogError(errorText(e)); }
      finally { if (!controller.signal.aborted) setSearchBusy(false); }
    }, query ? 80 : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [query, offset, client, catalogRetry]);

  async function writeFavorite(intent: Intent) {
    const signal = lifetime.current?.signal;
    if (!signal || locked.current) return;
    locked.current = true; ++favGeneration.current;
    setSaving(true); setFailed(undefined);
    try {
      const data = await client.favorite(intent.stock.id, intent.selected, intent.token, signal);
      if (signal.aborted) return;
      setFavorites(data.items); setFavError(""); syncing.current?.postMessage("changed");
    } catch (e) { if (!signal.aborted) { setFailed(intent); setFavError(errorText(e)); } }
    finally { locked.current = false; if (!signal.aborted) setSaving(false); }
  }
  const isFavorite = (id: string) => !!favorites?.some(s => s.id === id);
  const toggle = (stock: Stock) => void writeFavorite({stock, selected: !isFavorite(stock.id), token: crypto.randomUUID()});
  function select(stock: Stock) {
    setPeerStack([]); setRestored(undefined); activeOpen(stock);
  }
  function visit(stock: Stock, context: PeerVisit["context"], origin: Stock) {
    setPeerStack(previous=>[...previous,{stock:origin,context}]);
    setRestored({...context,returning:false}); activeOpen(stock); window.scrollTo(0,0);
  }
  function backToPeer() {
    const origin=peerStack.at(-1);
    if (!origin) return;
    setPeerStack(prev=>prev.slice(0,-1)); setRestored({...origin.context,returning:true});
    addressStock(origin.stock.id); setSelected(origin.stock.id); setWatchOpen(false);
  }
  function activeOpen(stock: Stock) {
    restoreRequest.current?.abort(); setRestoring(false); setDefaultError("");
    visits.current.push({id: stock.id, token: crypto.randomUUID()}); saveVisits();
    addressStock(stock.id); setSelected(stock.id); setWatchOpen(false);
  }
  function find() { setSearching(true); box.current?.focus(); }
  function changeQuery(text: string) { setQuery(text.trim()); setOffset(0); }
  function home() { setInput(""); changeQuery(""); setSearching(false); box.current?.blur(); }
  const data = catalog?.query === query ? catalog : undefined;
  const rows = searching ? data?.items : favorites;
  const favoriteDisabled = !favorites || saving || !!favError || !!failed;
  return <div className="sq-workspace">
    <aside className="sq-watch" aria-label="自选与最近浏览" data-open={!selected || watchOpen}>
      {selected && <button className="sq-watch-toggle" aria-expanded={watchOpen} aria-controls="sq-watch-body" onClick={()=>setWatchOpen(v=>!v)}>
        自选与搜索 <span aria-hidden="true">{watchOpen?"▴":"▾"}</span></button>}
      <div id="sq-watch-body">
      <div className="sq-section-title"><h2>我的自选 <small>{favorites ? favorites.length + " 只" : "—"}</small></h2>
        <button className="sq-plus" onClick={find} aria-label="查找并添加自选">＋</button></div>
      <label className="sq-search"><svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/></svg>
        <input ref={box} type="search" maxLength={160} aria-label="搜索股票" placeholder="代码 / 名称 / 拼音缩写" value={input}
          onFocus={() => setSearching(true)} onCompositionStart={() => { composing.current=true; }}
          onCompositionEnd={e => {composing.current=false; changeQuery(e.currentTarget.value);}}
          onChange={e => {setInput(e.target.value); if (!composing.current) changeQuery(e.target.value);}}
          onKeyDown={e => {if (e.key==="Escape" && !composing.current) {e.preventDefault(); home();}}}/></label>
      <div className="sq-caption"><span>{searching ? (query ? "搜索结果" : "可搜索目录") + (data ? " · " + data.total : "") : "按加入时间"}</span>
        {searching && <button className="sq-link" onClick={()=>{home(); void restoreDefault();}}>返回自选</button>}</div>
      {catalogError && <div role="alert" className="sq-error">目录读取失败。{catalogError} <button onClick={() => setCatalogRetry(x => x+1)}>重试读取目录</button></div>}
      {rows?.map(stock => <div className={"sq-row" + (stock.id === selected ? " sq-current" : "")} key={stock.id}>
        <button onClick={() => select(stock)} className="sq-security" aria-current={stock.id === selected ? "true" : undefined}>
          <strong>{stockName(stock)}</strong><small>{stock.id}{query && stock.pinyin?.toLowerCase().includes(query.toLowerCase()) ? " · " + stock.pinyin.toUpperCase() : ""}</small></button>
        <Star stock={stock} selected={isFavorite(stock.id)} disabled={favoriteDisabled} toggle={() => toggle(stock)}/></div>)}
      {!searching && favorites?.length === 0 && !favError && <div className="sq-empty"><span aria-hidden="true">☆</span><h3>还没有自选</h3>
        <p>收藏感兴趣的股票，下次从这里继续查看。</p><button onClick={find}>查找标的</button></div>}
      {searching && !searchBusy && !catalogError && data?.total === 0 && <div className="sq-empty"><h3>当前目录没有匹配的股票</h3><p>可尝试代码、名称或拼音缩写的部分内容。</p></div>}
      {searching && searchBusy && <p role="status" className="sq-subtle">正在读取目录…</p>}
      {searching && data && data.items.length < data.total && <button disabled={searchBusy} onClick={() => setOffset(data.items.length)}>加载更多</button>}
      {(favError || failed) && <div className="sq-error" role="alert">{failed ? "自选保存结果待核对。" : "自选读取失败。"}{favError}
        <button disabled={saving} onClick={() => failed ? void writeFavorite(failed) : void readFavorites()}>{failed ? "重试保存自选" : "重试读取自选"}</button></div>}
      {!favorites && !favError && !searching && <p className="sq-subtle">正在读取自选…</p>}
      {recentError && <div className="sq-error" role="alert">最近浏览{visits.current.length ? "保存" : "读取"}失败。{recentError}
        <button onClick={()=>visits.current.length ? saveVisits() : void readRecent()}>重试最近浏览</button></div>}
      {recent.length>0 && <div className="sq-recent"><h3>最近浏览</h3>{recent.map(stock => <button key={stock.id} onClick={() => select(stock)}>{stockName(stock)}{stock.id===selected && <small>当前</small>}</button>)}</div>}
      {catalog && <footer className="sq-coverage"><strong>{catalog.complete ? "沪深北 A 股目录" : "本地目录覆盖不完整"}</strong>
        <p>{catalog.catalog_count} 只可检索 · {catalog.updated_at ? "最近更新 " + new Date(catalog.updated_at).toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai"}) : "尚无全量更新记录"}</p>{catalog.issue && <p className="sq-warning">{catalog.issue}</p>}</footer>}</div>
    </aside>
    <div className="sq-content">{peerStack.length>0 && <button className="sd-link" onClick={backToPeer}>← 返回 {stockName(peerStack.at(-1)!.stock)}</button>}{selected ? <StockMaterials key={selected} id={selected} client={client}
      favorites={favorites} favoriteDisabled={favoriteDisabled} toggle={toggle} select={select} theme={theme} restored={restored} visit={visit}/>
      : restoring ? <p className="sq-subtle" role="status">正在读取默认展示的股票…</p>
      : defaultError ? <div className="sq-error" role="alert">默认选股读取失败。{defaultError} <button onClick={restoreDefault}>重试默认选股</button></div>
      : <div className="sq-intro"><svg aria-hidden="true" viewBox="0 0 52 52"><circle cx="22" cy="22" r="13"/><path d="m32 32 10 10M15 24l5-5 4 3 5-7"/></svg>
        <h1>选择一只股票</h1><p>从自选列表选择，或输入代码、名称、拼音缩写查找标的。</p><button onClick={find}>搜索股票</button></div>}</div>
  </div>;
}

export function StockLookupPage({connection,error,reconnect,navigate}: {connection?: ApiClient; error?: string; reconnect: () => void; navigate: (page: string) => void}) {
  const client = useMemo(() => connection && new StockClient(connection), [connection]);
  const [nav, setNav] = useState(false);
  const [homeRequest, setHomeRequest] = useState(0);
  const [dark, setDark] = useState(false);
  return <div className={"overview-app stock-app" + (nav ? " m-nav-open" : "")} data-theme={dark?"dark":"light"}>
    <aside className="m-sidebar" id="stock-navigation" aria-label="全站导航">
      <div className="m-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6zM8 13l8 10 8-10M16 23v5"/></svg><span>THE WOLF<small>个人研究工作台</small></span></div>
      <p className="m-nav-group">市场研究</p><nav aria-label="市场研究">{[
        ["行情总览","overview","M3 14l5-5 4 3 6-8M15 4h3v3"],["大资金动向","fund-flows","M4 5v14h16M8 15V9m5 6V5m5 10v-4"],
        ["量价分析","","M4 17V9m5 8V4m5 13v-6m5 6V7"],["题材概念","","M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"],
        ["标的查询","stock-query","M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0"],["大事新闻","","M5 4h14v16H5zM8 8h8M8 12h8M8 16h5"],
      ].map(([label,page,icon]) => <button key={label} disabled={!page} aria-current={page==="stock-query"?"page":undefined}
        onClick={() => {setNav(false); if (page==="stock-query") setHomeRequest(n=>n+1); else navigate(page);}}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon}/></svg>{label}</button>)}</nav>
      <div className="m-nav-bottom"><span>●</span> 本地研究工作台</div></aside>
    {nav && <button className="m-backdrop" aria-label="关闭导航" onClick={() => setNav(false)}/>}
    <main className="m-main"><div className="m-topbar"><div className="m-breadcrumb"><button className="m-mobile-toggle" aria-label="展开导航" aria-expanded={nav} aria-controls="stock-navigation" onClick={() => setNav(!nav)}>☰</button>市场研究<span>/</span><strong>标的查询</strong></div>
      <button aria-pressed={dark} onClick={() => setDark(!dark)}>{dark?"浅色模式":"深色模式"}</button></div>
      {client && connection ? <Workspace client={client} scope={connection.expected.data_scope_id} theme={dark?"dark":"light"} homeRequest={homeRequest}/> : <div role="status" className="sq-placeholder">{error || "正在连接本地资料库…"} {error && <button onClick={reconnect}>重新连接</button>}</div>}
    </main></div>;
}
