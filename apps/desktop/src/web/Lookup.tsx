import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RefreshIcon, useDisplay } from "../Workspace";
import { api, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { ReadState, useAction } from "./shared";
import Stock from "./Stock";
import Etf from "./Etf";
import { fmtNum, fmtPct, shortDate, tone } from "./lookupView";
import "./lookup.css";

type RailTab = "favorites" | "recent" | "catalog";
type KindFilter = "all" | "stock" | "etf";
type ReturnFrame = { item: Model["Security"]; context: string };

export default function Lookup({
  initial, openFlows,
}: {
  initial?: Model["Security"];
  openFlows: (poolId?: number) => void;
}) {
  const { navToggle, notesToggle, themeToggle, jobPill } = useDisplay();
  const { revision, run, sending } = useJobs();
  const [selected, setSelected] = useState<Model["Security"] | undefined>(initial);
  const [returnFrame, setReturnFrame] = useState<ReturnFrame | null>(null);
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [railTab, setRailTab] = useState<RailTab>("catalog");
  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(50);
  const [stockOpts, setStockOpts] = useState<Model["Options"]>({});
  const [detailCached, setDetailCached] = useState<boolean>(false);
  const [etfHasReports, setEtfHasReports] = useState<boolean>(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const { act, error } = useAction();

  const hasQuery = Boolean(q.trim());
  const catalogAll = useRead("/api/securities", revision);
  const searchResult = useRead("/api/securities", revision, undefined, { q }, { enabled: hasQuery });
  const favorites = useRead("/api/favorites", revision);
  const recent = useRead("/api/recent", revision);

  useEffect(() => {
    if (initial) setSelected(initial);
  }, [initial?.sid]);

  // 快捷键 / 聚焦左侧搜索框
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/") return;
      const inField = e.target instanceof HTMLElement && e.target.closest("input, select, textarea");
      if (inField) return;
      e.preventDefault();
      setRailCollapsed(false);
      setTimeout(() => searchRef.current?.focus(), 0);
    };
    const onOutside = (e: MouseEvent) => {
      document.querySelectorAll<HTMLDetailsElement>(".sq-header details[open]").forEach(d => {
        if (e.target instanceof Node && !d.contains(e.target)) d.open = false;
      });
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onOutside);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("click", onOutside);
    };
  }, []);

  const activeListResult = hasQuery ? searchResult : railTab === "favorites" ? favorites : railTab === "recent" ? recent : catalogAll;
  const filteredList = useMemo(() => {
    const raw = activeListResult.data ?? [];
    if (kindFilter === "all") return raw;
    return raw.filter(item => item.kind === kindFilter);
  }, [activeListResult.data, kindFilter]);

  const favSet = useMemo(() => new Set((favorites.data ?? []).map(f => f.sid)), [favorites.data]);
  const starred = Boolean(selected && favSet.has(selected.sid));

  const visit = useCallback((item: Model["Security"], { keepReturn = false } = {}) => {
    if (!keepReturn) setReturnFrame(null);
    setSelected(item);
    setDetailCached(Boolean(item.cached));
    setEtfHasReports(false);
    act(async () => { await api.visit(item.sid); recent.reload(); });
    window.scrollTo({ top: 0 });
  }, [act, recent]);

  const jumpToStock = useCallback((targetSid: string, targetName: string, context: string) => {
    if (!selected || targetSid === selected.sid) return;
    const hit = catalogAll.data?.find(x => x.sid === targetSid)
      ?? favorites.data?.find(x => x.sid === targetSid)
      ?? { kind: "stock", sid: targetSid, name: targetName, pinyin: null, listed: null };
    setReturnFrame({ item: selected, context });
    visit(hit, { keepReturn: true });
  }, [selected, catalogAll.data, favorites.data, visit]);

  const toggleFav = useCallback((itemSid: string) => {
    act(async () => {
      await api.favorite(itemSid, !favSet.has(itemSid));
      favorites.reload();
    });
  }, [act, favSet, favorites]);

  const handleStockCached = useCallback((c: boolean) => setDetailCached(c), []);
  const handleEtfCached = useCallback((c: boolean, reports: boolean) => {
    setDetailCached(c);
    setEtfHasReports(reports);
  }, []);

  const totalCatalog = catalogAll.data?.length ?? 0;
  const cachedInList = filteredList.filter(i => i.cached).length;
  const optCount = [stockOpts.finance, stockOpts.business, stockOpts.peers].filter(Boolean).length;

  return (
    <>
      {/* 紧凑单行顶栏（与行情总览、大资金动向统一，任务胶囊原位零位移） */}
      <header className="sq-header">
        <div className="sq-header-left">
          {navToggle}
          <button type="button" className="sq-icon-square" aria-expanded={!railCollapsed}
            aria-controls="sq-rail" title={railCollapsed ? "展开左侧标的栏" : "收起左侧标的栏"}
            onClick={() => setRailCollapsed(v => !v)}>
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <rect x="2.5" y="3.5" width="15" height="13" rx="1.5"/><path d="M7.5 3.5v13"/>
            </svg>
          </button>
          <h1>标的查询</h1>
          <span className="sq-meta numeric">
            沪深目录{totalCatalog ? ` · ${totalCatalog} 只` : " · 尚未同步"}
          </span>
        </div>

        <div className="sq-header-right top-actions">
          {jobPill}
          {notesToggle}
          {selected && detailCached && (
            <div className="sq-primary-ops">
              {selected.kind === "stock" ? (
                <>
                  <details className={`tool-popover${optCount ? " has-active" : ""}`}>
                    <summary title="可选随主更新一并补齐的补充资料">范围{optCount ? ` (+${optCount})` : ""} ▾</summary>
                    <div className="tool-popover-panel">
                      <div className="popover-head">
                        <span>本次更新包含范围</span>
                        <button type="button" onClick={e => { const d = e.currentTarget.closest("details"); if (d) d.open = false; }}>收起</button>
                      </div>
                      <div className="sq-scope-list">
                        <label className="sq-scope-item is-fixed">
                          <input type="checkbox" checked disabled/>
                          <div><strong>不复权日线 + 股本变动（默认）</strong><small>不复权日 K、成交量额与总股本/流通 A 股</small></div>
                        </label>
                        <label className="sq-scope-item">
                          <input type="checkbox" checked={Boolean(stockOpts.finance)}
                            onChange={e => setStockOpts({ ...stockOpts, finance: e.target.checked })}/>
                          <div><strong>财务四表与近年分红</strong><small>利润/资产负债/现金流/每股指标与分红</small></div>
                        </label>
                        <label className="sq-scope-item">
                          <input type="checkbox" checked={Boolean(stockOpts.business)}
                            onChange={e => setStockOpts({ ...stockOpts, business: e.target.checked })}/>
                          <div><strong>经营分析（F10 辅源）</strong><small>主业介绍与产品/行业/地区三维收入构成</small></div>
                        </label>
                        <label className="sq-scope-item">
                          <input type="checkbox" checked={Boolean(stockOpts.peers)}
                            onChange={e => setStockOpts({ ...stockOpts, peers: e.target.checked })}/>
                          <div><strong>行业对比（同花顺辅源）</strong><small>三级行业同行名单、六项指标排名与中位数</small></div>
                        </label>
                      </div>
                      <p className="popover-hint">按缺口拉取，已齐区间零请求；辅源失败不阻断日线与估值。</p>
                    </div>
                  </details>
                  <button type="button" className="outline-button" disabled={sending}
                    onClick={() => run(() => api.update(selected.sid, stockOpts))}>
                    <RefreshIcon/>更新数据
                  </button>
                </>
              ) : (
                <>
                  <button type="button" className="outline-button" disabled={sending}
                    onClick={() => run(() => api.reports(selected.sid))}>
                    {etfHasReports ? "刷新报告" : "加载报告"}
                  </button>
                  <button type="button" className="outline-button" disabled={sending}
                    onClick={() => run(() => api.update(selected.sid))}>
                    <RefreshIcon/>更新数据
                  </button>
                </>
              )}
            </div>
          )}
          {themeToggle}
        </div>
      </header>

      {/* 双栏主体：可收起 212px 窄左栏 + 右侧单页纵览研报区 */}
      <div className={`sq-workspace${railCollapsed ? " rail-collapsed" : ""}`}>
        <aside className="sq-rail" id="sq-rail" aria-label="标的搜索、自选与目录">
          <label className="sq-search">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>
            </svg>
            <input ref={searchRef} type="search" placeholder="代码 / 简称 / 拼音 ( / )" autoComplete="off"
              aria-label="搜索股票和 ETF" value={q}
              onChange={e => { setQ(e.target.value); setRailTab("catalog"); setLimit(50); }}/>
            {q && (
              <button type="button" className="sq-search-clear" aria-label="清空搜索"
                onClick={() => { setQ(""); searchRef.current?.focus(); }}>×</button>
            )}
          </label>

          <div className="sq-rail-seg" role="group" aria-label="标的列表">
            <button type="button" aria-pressed={railTab === "favorites"}
              onClick={() => { setRailTab("favorites"); setQ(""); setLimit(50); }}>
              自选<span aria-hidden="true"> {favorites.data?.length ?? 0}</span>
            </button>
            <button type="button" aria-pressed={railTab === "recent"}
              onClick={() => { setRailTab("recent"); setQ(""); setLimit(50); }}>最近浏览</button>
            <button type="button" aria-pressed={railTab === "catalog"}
              onClick={() => { setRailTab("catalog"); setLimit(50); }}>目录</button>
          </div>

          <div className="sq-rail-subrow">
            <div className="sq-kind-pills" role="group" aria-label="标的类型筛选">
              {([["all", "全部"], ["stock", "股票"], ["etf", "ETF"]] as const).map(([k, l]) => (
                <button key={k} type="button" aria-pressed={kindFilter === k}
                  onClick={() => { setKindFilter(k); setLimit(50); }}>{l}</button>
              ))}
            </div>
            <button type="button" className="sq-mini-link" disabled={sending} title="手动同步麦蕊沪深股票与 ETF 目录"
              onClick={() => run(() => api.catalog())}>更新目录</button>
          </div>

          <div className="sq-list-head numeric">
            <span>{q.trim() ? `匹配 ${filteredList.length}` : ({ favorites: "自选标的", recent: "最近浏览", catalog: `沪深目录 (${filteredList.length})` }[railTab])}</span>
            <span>收盘 / 涨跌</span>
          </div>

          <ReadState result={activeListResult}/>

          <div className="sq-rail-list" role="listbox" aria-label="标的列表">
            {!filteredList.length && activeListResult.data ? (
              <div className="sq-rail-empty">
                {q.trim() ? "未找到匹配标的" : railTab === "catalog" ? "暂无目录，请点「更新目录」" : "暂无标的"}
              </div>
            ) : (
              filteredList.slice(0, limit).map(item => {
                const isSelected = item.sid === selected?.sid;
                const isFav = favSet.has(item.sid);
                const digits = item.kind === "etf" ? 3 : 2;
                return (
                  <div key={item.sid} className={`sq-rail-entry${isSelected ? " selected" : ""}`}
                    role="option" aria-selected={isSelected}>
                    <button type="button" className="sq-rail-row" onClick={() => visit(item)}>
                      <div className="sq-rail-line1">
                        <span className="sq-rail-name" title={item.name}>
                          <i className={`sq-cache-dot${item.cached ? "" : " off"}`}/>
                          <span>{item.short_name || item.name}</span>
                        </span>
                        <span className="sq-rail-price numeric">
                          {item.close != null ? fmtNum(item.close, digits) : "—"}
                        </span>
                      </div>
                      <div className="sq-rail-line2 numeric">
                        <span className="sq-rail-code">
                          {item.sid.slice(0, 6)}
                          <i className={`sq-kind-tag${item.kind === "etf" ? " etf" : ""}`}>{item.kind === "etf" ? "E" : "股"}</i>
                          {item.traded_on && (
                            <span className="sq-rail-date" title={`最新收盘 ${item.traded_on}`}>
                              {shortDate(item.traded_on)}
                              <span className="sq-sr-only"> {item.traded_on}</span>
                            </span>
                          )}
                        </span>
                        {item.cached ? (
                          <span className={`sq-rail-chg ${tone(item.change_pct)}`}>
                            {item.change_pct != null ? fmtPct(item.change_pct, 2) : "—"}
                          </span>
                        ) : <span className="sq-rail-uncached">未下载</span>}
                      </div>
                    </button>
                    <button type="button" className="sq-rail-star" disabled={!favorites.data}
                      aria-pressed={isFav} title={isFav ? "取消自选" : "加入自选"}
                      onClick={() => toggleFav(item.sid)}>
                      {isFav ? "★" : "☆"}
                    </button>
                  </div>
                );
              })
            )}
            {filteredList.length > limit && (
              <button type="button" className="outline-button sq-rail-more" onClick={() => setLimit(n => n + 50)}>
                显示更多（余 {filteredList.length - limit} 只）
              </button>
            )}
          </div>

          <div className="sq-rail-foot numeric">
            <span>● 已缓存 {cachedInList}</span>
            <span>○ 未下载 {Math.max(0, filteredList.length - cachedInList)}</span>
          </div>
        </aside>

        <section id="sk-main" className="sq-detail" tabIndex={-1} aria-label="标的详情">
          {error}
          {returnFrame && returnFrame.item.sid !== selected?.sid && (
            <div className="sq-return-bar">
              <button type="button" className="sq-return-btn" onClick={() => {
                const target = returnFrame.item;
                setReturnFrame(null);
                visit(target);
              }}>
                ← 返回 {returnFrame.item.short_name || returnFrame.item.name} ({returnFrame.item.sid})
              </button>
              <span className="sq-meta">{returnFrame.context}</span>
            </div>
          )}

          {!selected ? (
            <section className="sq-uncached-card">
              <div className="sq-uncached-head">
                <div>
                  <h3>从左侧选择沪深股票或 ETF</h3>
                  <p>支持按代码、简称、拼音缩写或 ETF 跟踪指数搜索；首次使用请先点击左侧「更新目录」同步麦蕊沪深全市场目录。</p>
                </div>
              </div>
            </section>
          ) : selected.kind === "stock" ? (
            <Stock
              key={selected.sid}
              security={selected}
              starred={starred}
              favReady={Boolean(favorites.data)}
              onToggleFav={() => toggleFav(selected.sid)}
              options={stockOpts}
              setOptions={setStockOpts}
              onCachedChange={handleStockCached}
              onJumpPeer={jumpToStock}
            />
          ) : (
            <Etf
              key={selected.sid}
              security={selected}
              starred={starred}
              favReady={Boolean(favorites.data)}
              onToggleFav={() => toggleFav(selected.sid)}
              onCachedChange={handleEtfCached}
              onOpenFlows={openFlows}
              onJumpHolding={jumpToStock}
            />
          )}
        </section>
      </div>
    </>
  );
}
