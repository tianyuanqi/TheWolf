import { useDisplay } from "./Workspace";
import { Star, stockName } from "./InstrumentIdentity";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient } from "./apiClient";
import { type Catalog, type ListQuote, type Stock, StockClient } from "./stockLookupClient";
import { StockMaterials } from "./StockMaterials";
import { EtfQueryDetail } from "./EtfQueryDetail";
import type { PeerVisit } from "./StockResearch";
import "./stockLookup.css";

type Intent = { stock: Stock; selected: boolean; token: string };

function RowPrice({ quote, fund }: { quote?: ListQuote; fund: boolean }) {
  const pct = quote?.change_pct == null ? null : Number(quote.change_pct);
  const tone = !pct ? " flat" : pct > 0 ? " up" : " down";
  return <span className={"sk-row-price" + tone} title={quote && quote.date + " 收盘"}>
    <b>{quote ? Number(quote.close).toFixed(fund ? 3 : 2) : "—"}</b>
    <small>{pct == null ? "—" : (pct > 0 ? "+" : "") + pct.toFixed(2) + "%"}</small>
  </span>;
}

function bookmarkStock() {
  const params = new URLSearchParams(location.hash.slice(1));
  const etf = params.get("etf");
  if (etf && /^\d{6}(?:\.(?:SH|SZ))?$/.test(etf)) return {id: etf, etf: true};
  const stock = params.get("stock");
  return stock && history.state?.stockWorkspace !== stock ? {id: stock, etf: false} : undefined;
}

function addressStock(id: string, etf = false) {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.has("wolf-run")) params.delete("stock-query");
  params.set("page", "stock-query");
  params.delete("stock"); params.delete("etf");
  if (id) params.set(etf ? "etf" : "stock", id);
  // 同页刷新按自选和浏览顺序恢复。复制到新窗口的证券链接仍能直达该股。
  history.replaceState({...history.state, stockWorkspace: id}, "", "#" + params);
}

export function StockLookupPage({ connection, homeRequest }: { connection?: ApiClient; homeRequest: number }) {
  const [quotes, setQuotes] = useState<Record<string, ListQuote>>({});
  const revisions = useRef(new Map<string, number>());
  const client = useMemo(() => connection && new StockClient(connection, quote => {
    revisions.current.set(quote.id, (revisions.current.get(quote.id) ?? 0) + 1);
    setQuotes(prior => {
      const last = prior[quote.id];
      if (last && last.date === quote.date && last.close === quote.close && last.change_pct === quote.change_pct) return prior;
      return { ...prior, [quote.id]: quote };
    });
  }), [connection]);
  const scope = connection?.expected.data_scope_id;
  const {theme, notes} = useDisplay();
  const [bookmark] = useState(bookmarkStock);
  const bareEtf = bookmark?.etf && bookmark.id.length === 6;
  const [selected, setSelected] = useState(bareEtf ? "" : bookmark?.id ?? "");
  const selectedNow = useRef(selected);
  useEffect(() => { selectedNow.current = selected; }, [selected]);
  const [selectedEtf, setSelectedEtf] = useState(bookmark?.etf === true);
  const [peerStack,setPeerStack]=useState<PeerVisit[]>([]);
  const [restored,setRestored]=useState<PeerVisit["context"]>();
  const [recent, setRecent] = useState<Stock[]>([]);
  const [favorites, setFavorites] = useState<Stock[]>();
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState<Intent>();
  const [searching, setSearching] = useState(false);
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [catalog, setCatalog] = useState<(Catalog & {query:string})>();
  const [searchBusy, setSearchBusy] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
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
    if (!client || !signal || locked.current) return;
    const ticket = ++favGeneration.current;
    try {
      const data = await client.favorites(signal);
      if (signal.aborted || ticket !== favGeneration.current) return;
      setFavorites(data.items);
    } catch { /* 聚焦页面时再读，保留上次成功的清单。 */ }
  }, [client]);
  const readRecent = useCallback(async () => {
    const signal = lifetime.current?.signal;
    if (!client || !signal || visits.current.length) return;
    const ticket = ++recentGeneration.current;
    try {
      const data = await client.recent(signal);
      if (!signal.aborted && ticket === recentGeneration.current) { setRecent(data.items); }
    } catch { /* 保留浏览顺序。 */ }
  }, [client]);
  function saveVisits() {
    const signal = lifetime.current?.signal;
    if (!client || !signal || visitWork.current || !visits.current.length) return;
    ++recentGeneration.current;
    visitWork.current = (async () => {
      try {
        // 同页连选按点击顺序保存。若回执丢失，沿用原标识重试后再处理下一次点选。
        while (visits.current.length) {
          const {id, token} = visits.current[0];
          const data = await client.recordVisit(id, token);
          visits.current.shift();
          if (!signal.aborted) {
            setRecent(data.items); syncing.current?.postMessage("recent");
          }
        }
      } catch { /* 下次主动点选时沿用待确认的原请求号。 */ }
      finally { visitWork.current = undefined; }
    })();
  }
  const restoreDefault = useCallback(async () => {
    restoreRequest.current?.abort();
    const controller = new AbortController();
    restoreRequest.current = controller;
    if (!client) return;
    setPeerStack([]); setRestored(undefined);
    try {
      await visitWork.current;
      if (controller.signal.aborted) return;
      const {stock} = await client.defaultStock(controller.signal);
      if (!controller.signal.aborted) {
        const id = stock?.id ?? "";
        setSelectedEtf(stock?.kind === "etf");
        addressStock(id, stock?.kind === "etf"); setSelected(id);
        if (!id) setSearching(true);
      }
    } catch { /* 可从自选或目录重新选择。 */ }
  }, [client]);
  useEffect(() => {
    if (!scope) return;
    const controller = new AbortController();
    lifetime.current = controller;
    const channel = new BroadcastChannel("wolf-stock-favorites-" + scope);
    syncing.current = channel;
    channel.onmessage = event => { if (event.data === "recent") void readRecent(); else void readFavorites(); };
    const sync = () => { void readFavorites(); void readRecent(); };
    const visible = () => { if (!document.hidden) sync(); };
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", visible);
    queueMicrotask(() => { if (!controller.signal.aborted) sync(); });
    return () => { controller.abort(); channel.close(); window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", visible); };
  }, [scope, readFavorites, readRecent]);
  useEffect(() => {
    if (!client) return;
    if (homeRequest || !bookmark) {
      setSearching(false); setInput(""); setQuery(""); setOffset(0);
      void restoreDefault();
    } else if (bareEtf) {
      const controller = new AbortController();
      restoreRequest.current = controller;
      queueMicrotask(() => {
        if (controller.signal.aborted) return;
        void client.catalog(bookmark.id, 0, controller.signal).then(page => {
          if (controller.signal.aborted) return;
          setCatalog({ ...page, query: bookmark.id });
          const matches = page.items.filter(item => item.kind === "etf" && item.code === bookmark.id);
          if (matches.length === 1) {
            setSelected(matches[0].id); setSelectedEtf(true); addressStock(matches[0].id, true);
          } else {
            setSearching(true); setQuery(bookmark.id); setInput(bookmark.id);
          }
        }).catch(() => { if (!controller.signal.aborted) setSearching(true); });
      });
    }
    return () => restoreRequest.current?.abort();
  }, [bookmark, bareEtf, homeRequest, restoreDefault, client]);

  // 六位 ETF 链接的精确匹配已经包含目录总数。用户打开完整目录时才需要首页的 80 条记录。
  const skipCatalog = bareEtf && !homeRequest && !searching;
  // 目录随库读取。输入法合成结束才变更 query，过期响应不能替换新搜索。
  useEffect(() => {
    const controller = new AbortController();
    if (!client || skipCatalog) return;
    if (!offset) list.current?.scrollTo(0, 0);
    setSearchBusy(true);
    const read = async () => {
      try {
        const page = await client.catalog(query, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (offset && catalog && (catalog.updated_at !== page.updated_at || catalog.etf_as_of !== page.etf_as_of || catalog.total !== page.total)) {
          setOffset(0); return;
        }
        setCatalog(previous => ({...page, query, items: offset && previous?.query === query
          ? [...previous.items.slice(0, offset), ...page.items] : page.items}));
      } catch { /* 保留已有目录，查询失败不伪造空结果。 */ }
      finally { if (!controller.signal.aborted) setSearchBusy(false); }
    };
    const timer = window.setTimeout(() => void read(), query ? 80 : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [query, offset, client, skipCatalog]);

  async function writeFavorite(intent: Intent) {
    const signal = lifetime.current?.signal;
    if (!client || !signal || locked.current) return;
    locked.current = true; const ticket = ++favGeneration.current;
    setSaving(true); setFailed(undefined);
    try {
      const data = await client.favorite(intent.stock.id, intent.selected, intent.token, signal);
      if (signal.aborted) return;
      setFavorites(data.items); syncing.current?.postMessage("changed");
    } catch (e) { if (!signal.aborted) { setFailed(intent); void client.favorites(signal).then(data => {
      if (!signal.aborted && !locked.current && ticket === favGeneration.current) setFavorites(data.items);
    }).catch(() => {}); } }
    finally { locked.current = false; if (!signal.aborted) setSaving(false); }
  }
  const isFavorite = (id: string) => !!favorites?.some(s => s.id === id);
  const toggle = (stock: Stock) => {
    const selected = !isFavorite(stock.id);
    const retry = failed?.stock.id === stock.id && selected === failed.selected;
    void writeFavorite(retry ? failed : {stock, selected, token: crypto.randomUUID()});
  };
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
    addressStock(origin.stock.id); setSelectedEtf(false); setSelected(origin.stock.id);
  }
  function activeOpen(stock: Stock) {
    restoreRequest.current?.abort();
    visits.current.push({id: stock.id, token: crypto.randomUUID()}); saveVisits();
    addressStock(stock.id, stock.kind === "etf"); setSelectedEtf(stock.kind === "etf"); setSelected(stock.id);
  }
  function changeQuery(text: string) { setQuery(text.trim()); setOffset(0); }
  function mode(all: boolean) {
    setInput(""); changeQuery(""); setSearching(all);
    if (!all) void restoreDefault();
    else box.current?.focus();
  }
  const data = catalog?.query === query ? catalog : undefined;
  const rows = searching ? data?.items : favorites;
  useEffect(() => {
    if (!rows?.length || !client || !list.current) return;
    const controller = new AbortController();
    const pending = new Set<string>();
    const verify = new Set<string>();
    let verifyTimer: number | undefined;
    const funds = new Set(rows.filter(stock => stock.kind === "etf").map(stock => stock.id));
    async function read(ids: string[], quick: boolean) {
      if (!client) return;
      const before = new Map(ids.map(id => [id, revisions.current.get(id)]));
      const records = await client.quotes(ids, controller.signal, quick);
      if (controller.signal.aborted) return;
      setQuotes(prior => {
        const next = { ...prior };
        for (const id of ids) {
          // 当前标的如果已有更晚返回的详情，慢批次不能覆盖它。
          if (before.get(id) !== revisions.current.get(id)) continue;
          const row = records.find(item => item.id === id);
          if (row) next[id] = row;
          else delete next[id];
        }
        return next;
      });
      if (quick) {
        for (const row of records) {
          if (funds.has(row.id) && row.id !== selectedNow.current && row.change_pct == null) verify.add(row.id);
        }
        // 切页和连续输入期间让详情优先。停止浏览的列表不会留下旧报告解析任务。
        if (verify.size && verifyTimer == null) verifyTimer = window.setTimeout(() => {
          verifyTimer = undefined;
          verify.delete(selectedNow.current);
          void drain(verify);
        }, 1200);
      }
    }
    const active = new Set<Set<string>>();
    async function drain(queue: Set<string>) {
      if (active.has(queue)) return;
      active.add(queue);
      while (!controller.signal.aborted && queue.size) {
        const ids = Array.from(queue).slice(0, 20);
        for (const id of ids) queue.delete(id);
        try { await read(ids, queue === pending); }
        catch { /* 失败不干扰目录、其他批次或右侧详情。 */ }
      }
      active.delete(queue);
    }
    const visible = new IntersectionObserver(entries => {
      for (const item of entries) {
        if (!item.isIntersecting) continue;
        const id = (item.target as HTMLElement).dataset.stock!;
        visible.unobserve(item.target);
        if (id !== selectedNow.current || (funds.has(id) && !revisions.current.has(id))) pending.add(id);
      }
      void drain(pending);
    });
    list.current.querySelectorAll("[data-stock]").forEach(item => visible.observe(item));
    return () => { controller.abort(); clearTimeout(verifyTimer); visible.disconnect(); };
  }, [client, rows]);
  const favoriteDisabled = !favorites || saving;
  const count = catalog && catalog.catalog_count + (catalog.etf_count ?? 0);
  const more = searching && data && data.items.length < data.total;
  useEffect(() => {
    const last = list.current?.lastElementChild;
    if (!more || !data || searchBusy || !last) return;
    const tail = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) setOffset(data.items.length);
    });
    tail.observe(last);
    return () => tail.disconnect();
  }, [data, more, searchBusy]);
  const actions = { favorites, favoriteDisabled, toggle, select };
  return <div className="sk-workspace">
    <aside className="sk-watchlist" aria-label="标的目录、自选与最近浏览" data-module="stock-query-sketch.01">
      <div className="sk-segments sk-list-modes" role="group" aria-label="标的列表范围">
        <button type="button" id="sk-watch-heading" aria-pressed={!searching} onClick={() => mode(false)}>
          我的自选 <span>{favorites?.length ?? "—"}</span></button>
        <button type="button" id="sk-show-catalog" aria-pressed={searching} onClick={() => mode(true)}>
          全部标的 <span>{count ?? "—"}</span></button>
      </div>
      <label className="sk-search"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/></svg>
        <input ref={box} id="sk-search" type="search" maxLength={160} aria-label="搜索个股或 ETF" autoComplete="off" placeholder="名称 / 代码 / 指数" value={input}
          onFocus={() => setSearching(true)} onCompositionStart={() => { composing.current = true; }}
          onCompositionEnd={e => { composing.current = false; changeQuery(e.currentTarget.value); }}
          onChange={e => { setInput(e.target.value); setSearching(true); if (!composing.current) changeQuery(e.target.value); }}
          onKeyDown={e => {
            if (composing.current) return;
            if (e.key === "Escape") { e.preventDefault(); box.current?.blur(); mode(false); }
            if (e.key === "Enter") list.current?.querySelector<HTMLButtonElement>(".sk-stock-row")?.focus();
          }}/>
      </label>
      <div className="sk-list-caption" id="sk-list-caption">
        {searching && query ? <span>搜索结果 · {data?.total ?? "—"}</span>
          : <><span>{searching ? "名称 / 代码" : "按加入时间"}</span><span>最新价 / 涨跌幅</span></>}
      </div>
      <div id="sk-watch-rows" ref={list}>
        {rows?.map(stock => <div className="sk-stock-entry" key={stock.id} data-current={stock.id === selected}>
          <button onClick={() => select(stock)} data-stock={stock.id} className="sk-stock-row" aria-pressed={stock.id === selected}>
            <span><b className={stock.kind === "etf" ? "sk-fund-name" : undefined}>{stockName(stock)}</b>
              <small className="sk-row-meta"><span>{stock.code}</span><span>{stock.kind === "etf" ? "ETF" : "个股"}</span></small></span>
            <RowPrice quote={quotes[stock.id]} fund={stock.kind === "etf"}/>
          </button>
          <Star stock={stock} selected={isFavorite(stock.id)} disabled={favoriteDisabled} toggle={() => toggle(stock)}/>
        </div>)}
      </div>
      {recent.length > 0 && <div className="sk-recent"><h3>最近浏览</h3>
        <div id="sk-recent-rows">{recent.map(stock => <button key={stock.id} aria-current={stock.id === selected || undefined}
          onClick={() => select(stock)}><b>{stockName(stock)}</b><span>{stock.id === selected ? "当前" : "↗"}</span></button>)}</div>
      </div>}
      {notes && <aside className="data-notes"><h3>自选与浏览</h3>
        <dl><dt>搜索</dt><dd>在本地目录按代码、名称、拼音缩写、指数或基金管理人查找。</dd>
          <dt>自选</dt><dd>按加入时间倒序排列。最近浏览保留主动查看的 10 只标的。</dd></dl></aside>}
    </aside>
    <main className="sk-content" id="sk-main" tabIndex={-1}>
      {peerStack.length > 0 && <div className="sk-return"><button onClick={backToPeer}>← 返回 {stockName(peerStack.at(-1)!.stock)}</button><span>同行浏览</span></div>}
      {selected && client && (selectedEtf ?
        <EtfQueryDetail key={selected} id={selected} client={client} {...actions} theme={theme}/> :
        <StockMaterials key={selected} id={selected} client={client} {...actions} theme={theme} restored={restored} visit={visit}/>)}
    </main>
  </div>;
}
