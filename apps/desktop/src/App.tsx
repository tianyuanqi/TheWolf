import { lazy, Suspense, useEffect, useState, type ComponentType } from "react";
import { ApiClient, type ConnectionDescriptor } from "./apiClient";
import { connectionDescriptor, stockQueryEntry } from "./browserHost";
import { ActionDialog, Workspace, type Page } from "./Workspace";
import { ProductionOverview } from "./ProductionOverview";
import { useEtfData, type EtfQuery } from "./useEtfData";

function LoadError({ retry }: { retry: () => void }) {
  useEffect(() => {
    window.addEventListener("online", retry);
    return () => window.removeEventListener("online", retry);
  }, [retry]);
  return <div className="module-load" role="alert">
    <span>页面加载失败，请检查本地前端服务。</span>
    <button type="button" className="outline-button" onClick={retry}>重新加载</button>
  </div>;
}

/** lazy 会记住第一次导入的结果。每次进入和重试都单独加载组件，不重放用户操作。 */
function loadOnDemand<Props extends object>(load: () => Promise<ComponentType<Props>>) {
  return function OnDemand(props: Props) {
    const [Content, setContent] = useState(create);
    function create(): ComponentType<Props> {
      return lazy(async () => {
        try { return { default: await load() }; }
        catch { return { default: () => <LoadError retry={() => setContent(create)} /> }; }
      });
    }
    return <Suspense fallback={<div className="module-load" role="status">正在加载…</div>}>
      <Content {...props} />
    </Suspense>;
  };
}

const OperationCenter = loadOnDemand(async () => (await import("./OperationCenter")).OperationCenter);
const EtfFlowPage = loadOnDemand(async () => (await import("./EtfFlowPage")).EtfFlowPage);
const StockLookupPage = loadOnDemand(async () => (await import("./StockLookupPage")).StockLookupPage);
const DataConsolePage = loadOnDemand(async () => (await import("./DataConsolePage")).DataConsolePage);

function pageName(value: string): Page {
  return value === "fund-flows" || value === "stock-query" || value === "data-console" ? value : "overview";
}
function requestedPage(): Page {
  if (stockQueryEntry()) return "stock-query";
  if (!location.hash) return pageName(new URLSearchParams(location.search).get("page") ?? "");
  const fragment = new URLSearchParams(location.hash.slice(1));
  return pageName(fragment.get("page") ?? location.hash.slice(1));
}

/** 总览与ETF入口；实例变化时卸载连接及所有相关读取。 */
export function App() {
  const [page, setPage] = useState<Page>(requestedPage);
  const [client, setClient] = useState<ApiClient>();
  const [error, setError] = useState<string>();
  const [refresh, setRefresh] = useState(0);
  const [homeRequest, setHomeRequest] = useState(0);
  const [requested, setRequested] = useState<string>();
  const [attempt, setAttempt] = useState(0);
  const [etfQuery, setEtfQuery] = useState<EtfQuery>({ period: 60, end: '', group: '' });
  const [etfReload, setEtfReload] = useState(0);
  const etfData = useEtfData(client, refresh + etfReload, etfQuery, page === 'fund-flows');
  useEffect(() => {
    const changed = () => { setPage(requestedPage()); setAttempt(value => value + 1); };
    const reconnect = () => setAttempt(value => value + 1);
    window.addEventListener("hashchange", changed);
    window.addEventListener("online", reconnect);
    return () => {
      window.removeEventListener("hashchange", changed);
      window.removeEventListener("online", reconnect);
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let connected: ApiClient | undefined;
    setClient(undefined); setError(undefined);
    let timer: ReturnType<typeof setTimeout>;
    let delay = 500, lastCheck = 0, checking = false;
    let verified: ConnectionDescriptor | undefined;
    async function connect() {
      if (controller.signal.aborted || checking) return;
      checking = true;
      clearTimeout(timer);
      try {
        // 单独运行的后端可能从 IDE 重启。只向原端点核对原配置，托管入口依旧锁定本次实例。
        const expected = verified ?? await connectionDescriptor(controller.signal);
        const next = await ApiClient.connect(expected, controller.signal);
        if (controller.signal.aborted) { next.close(); return; }
        verified = expected;
        delay = 500;
        if (expected.connection_mode !== "managed") timer = setTimeout(probe, 15000);
        if (connected?.instance === next.instance) { next.close(); return; }
        connected?.close();
        connected = next;
        setError(undefined);
        setClient(next);
        const fragment = new URLSearchParams(location.hash.slice(1));
        if (fragment.has("wolf-run")) { fragment.set("page", requestedPage()); history.replaceState(history.state, "", "#" + fragment); }
        else if (location.hash && !fragment.has("stock") && !fragment.has("etf")) history.replaceState(null, "", "/#" + requestedPage());
      } catch (reason) {
        // 允许先启动前端。重新核对原连接身份，不自动重提用户操作。
        if (controller.signal.aborted) return;
        connected?.close();
        connected = undefined;
        setClient(undefined);
        setError(reason instanceof Error ? reason.message : "本地服务未就绪");
        timer = setTimeout(connect, delay);
        delay = Math.min(5000, delay * 2);
      } finally {
        lastCheck = performance.now();
        checking = false;
      }
    }
    function probe() {
      if (document.visibilityState === "visible" && verified?.connection_mode !== "managed"
          && performance.now() - lastCheck > 1000) void connect();
    }
    document.addEventListener("visibilitychange", probe);
    window.addEventListener("focus", probe);
    queueMicrotask(connect);
    return () => {
      document.removeEventListener("visibilitychange", probe);
      window.removeEventListener("focus", probe);
      clearTimeout(timer);
      controller.abort();
      connected?.close();
    };
  }, [attempt]);
  const navigate = (target: string) => {
    const next = pageName(target);
    if (page === next && next === "overview") setRefresh(value => value + 1);
    setHomeRequest(index => next === "stock-query" && page === next ? index + 1 : 0);
    const fragment = new URLSearchParams(location.hash.slice(1));
    if (next !== "stock-query") { fragment.delete("stock"); fragment.delete("etf"); }
    if (fragment.has("wolf-run")) { fragment.set("page", next); history.replaceState(null, "", "#" + fragment); }
    else history.replaceState(null, "", "/#" + next);
    setPage(next);
  };
  const onUpdate = (target: string) => { setRequested(target); };
  const reconnect = () => setAttempt(value => value + 1);
  return <Workspace page={page} navigate={navigate}>
    {requested && <ActionDialog label="更新数据" close={() => setRequested(undefined)}>
      <button className="outline-button action-close" onClick={() => setRequested(undefined)}>关闭</button>
      <OperationCenter client={client} requested={requested} onPublished={() => setRefresh(value => value + 1)} reconnect={reconnect} />
    </ActionDialog>}
    {page === "data-console" ? <DataConsolePage key={client?.instance ?? "connecting"} connection={client} /> : page === "stock-query" ? <StockLookupPage key={client?.instance ?? "connecting"} connection={client}
      homeRequest={homeRequest} /> : page === "fund-flows" ? <EtfFlowPage data={etfData} query={etfQuery} changeQuery={next => setEtfQuery(previous => ({ ...previous, ...next }))}
      reload={() => setEtfReload(value => value + 1)} onUpdate={onUpdate} />
    : <ProductionOverview connectionClient={client} refreshToken={refresh} onUpdate={onUpdate} connectionError={error} />}
  </Workspace>;
}
