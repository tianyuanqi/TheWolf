import { lazy, Suspense, useEffect, useState } from "react";
import { ApiClient } from "./apiClient";
import { connectionDescriptor, stockQueryEntry } from "./browserHost";
import { OperationCenter } from "./OperationCenter";
import { ProductionOverview } from "./ProductionOverview";
import { useEtfData, type EtfQuery } from "./useEtfData";

function loadFailed() {
  return { default: () => <p role="alert">页面模块加载失败。<button onClick={() => location.reload()}>重新加载页面</button></p> };
}

const EtfFlowPage = lazy(() => import("./EtfFlowPage").then(m => ({ default: m.EtfFlowPage }), loadFailed));
const StockLookupPage = lazy(() => import("./StockLookupPage").then(m => ({ default: m.StockLookupPage }), loadFailed));
const DataConsolePage = lazy(() => import("./DataConsolePage").then(m => ({ default: m.DataConsolePage }), loadFailed));

type Page = "overview" | "fund-flows" | "stock-query" | "data-console";
function pageName(value: string): Page {
  return value === "fund-flows" || value === "stock-query" || value === "data-console" ? value : "overview";
}
function requestedPage(): Page {
  if (stockQueryEntry()) return "stock-query";
  if (!location.hash && location.search === "?page=data-console") return "data-console";
  const fragment = new URLSearchParams(location.hash.slice(1));
  return pageName(fragment.get("page") ?? location.hash.slice(1));
}

/** 总览与ETF入口；实例变化时卸载连接及所有相关读取。 */
export function App() {
  const [page, setPage] = useState<Page>(requestedPage);
  const [client, setClient] = useState<ApiClient>();
  const [error, setError] = useState<string>();
  const [refresh, setRefresh] = useState(0);
  const [requested, setRequested] = useState<string>();
  const [attempt, setAttempt] = useState(0);
  const [etfQuery, setEtfQuery] = useState<EtfQuery>({ period: 60, end: '', group: '' });
  const [etfReload, setEtfReload] = useState(0);
  const etfData = useEtfData(client, refresh + etfReload, etfQuery, page === 'fund-flows');
  useEffect(() => {
    const changed = () => { setPage(requestedPage()); setAttempt(value => value + 1); };
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let connected: ApiClient | undefined;
    setClient(undefined); setError(undefined);
    void connectionDescriptor(controller.signal)
      .then(expected => ApiClient.connect(expected, controller.signal))
      .then(next => {
        if (controller.signal.aborted) { next.close(); return; }
        connected = next; setClient(next);
        // 握手成功后仅归一化页面名称，不改受控运行身份。
        const fragment = new URLSearchParams(location.hash.slice(1));
        if (fragment.has("wolf-run")) { fragment.set("page", requestedPage()); history.replaceState(history.state, "", "#" + fragment); }
        else if (location.hash && !fragment.has("stock") && !fragment.has("etf")) history.replaceState(null, "", "#" + requestedPage());
      }).catch(reason => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "本地服务未就绪");
      });
    return () => { controller.abort(); connected?.close(); };
  }, [attempt]);
  const navigate = (target: string) => {
    const next = pageName(target);
    const fragment = new URLSearchParams(location.hash.slice(1));
    if (next !== "stock-query") { fragment.delete("stock"); fragment.delete("etf"); }
    if (fragment.has("wolf-run")) { fragment.set("page", next); history.replaceState(null, "", "#" + fragment); }
    else history.replaceState(null, "", "#" + next);
    setPage(next);
  };
  const onUpdate = (target: string) => { setRequested(undefined); queueMicrotask(() => setRequested(target)); };
  const reconnect = () => setAttempt(value => value + 1);
  return <>
    <OperationCenter client={client} requested={requested} onPublished={() => setRefresh(value => value + 1)} reconnect={reconnect} />
    <Suspense fallback={<p role="status">正在打开页面…</p>}>
    {page === "data-console" ? <DataConsolePage key={client?.instance ?? "connecting"} connection={client}
      error={error} reconnect={reconnect} navigate={navigate} /> : page === "stock-query" ? <StockLookupPage key={client?.instance ?? "connecting"} connection={client}
      error={error} reconnect={reconnect} navigate={navigate} /> : page === "fund-flows" ? <EtfFlowPage data={etfData} query={etfQuery} changeQuery={next => setEtfQuery(previous => ({ ...previous, ...next }))}
      reload={() => setEtfReload(value => value + 1)} connectionError={error} reconnect={reconnect} navigate={navigate} onUpdate={onUpdate} />
    : <ProductionOverview navigate={navigate} connectionClient={client} refreshToken={refresh} onUpdate={onUpdate} connectionError={error} reconnect={reconnect} />}
    </Suspense>
  </>;
}
