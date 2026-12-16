import { useEffect, useMemo, useRef, useState } from 'react';
import { usePageVisible } from './Workspace';
import type { ApiClient } from './apiClient';
import { etfConnectionDescriptor, indexConnectionDescriptor } from './browserHost';
import { IndexSeriesClient } from './indexSeriesClient';
import { StoredViews, type Version } from './storedViews';
import { EtfFlowClient, type EtfCurrent, type EtfView, type EtfPeriod } from './etfFlowClient';

export type EtfQuery = { period: EtfPeriod; end: string; group: string };
type Loaded = { client: EtfFlowClient; key: string; view?: EtfView; error?: string };
const failure = (error: unknown) => error instanceof TypeError ? '本地服务连接不可用，请重新连接。' : error instanceof Error ? error.message : 'ETF读取失败';

/** 由App持有有界缓存；每次进入先核对发布，固定图表先读，用户查看配置时才计算动态计划。 */
export function useEtfData(legacy: ApiClient | undefined, refresh: number, query: EtfQuery, active: boolean) {
  const polling = usePageVisible() && active;
  const [started, setStarted] = useState(false);
  const [connection, setConnection] = useState<{ owner: ApiClient; client?: EtfFlowClient; versions?: StoredViews; error?: string }>();
  const [published, setPublished] = useState<{ access: object; version?: Version | null; identity?: string; error?: string }>();
  const [watchPlan, setWatchPlan] = useState(false);
  const [status, setStatus] = useState<{ client: EtfFlowClient; key: string; current?: EtfCurrent; error?: string }>();
  const [statusRequest, setStatusRequest] = useState<{ client: EtfFlowClient; key: string; publication: object }>();
  const [loaded, setLoaded] = useState<Loaded>();
  const [retry, setRetry] = useState(0);
  const [viewRetry, setViewRetry] = useState(0);
  const last = useRef<{ client: EtfFlowClient; identity: string; refresh: number } | undefined>(undefined);
  const viewFailed = useRef(false);
  useEffect(() => { if (active) setStarted(true); }, [active]);
  useEffect(() => {
    if (!legacy || !started) return;
    const abort = new AbortController(); let owned: EtfFlowClient | undefined, versionClient: IndexSeriesClient | undefined;
    setConnection({ owner: legacy });
    void (async () => {
      const [descriptor, expected] = await Promise.all([
        etfConnectionDescriptor(legacy.expected, abort.signal),
        indexConnectionDescriptor(legacy.expected, abort.signal),
      ]);
      if (abort.signal.aborted) return;
      if (!descriptor || !expected) throw new Error('未配置本地版本连接');
      const [etf, index] = await Promise.allSettled([
        EtfFlowClient.connect(descriptor, legacy.instance, abort.signal),
        IndexSeriesClient.connect(expected, legacy.instance, abort.signal),
      ]);
      if (etf.status === 'fulfilled') owned = etf.value;
      if (index.status === 'fulfilled') versionClient = index.value;
      if (abort.signal.aborted) { owned?.close(); versionClient?.close(); return; }
      if (etf.status === 'rejected') throw etf.reason;
      if (index.status === 'rejected') throw index.reason;
      setConnection({ owner: legacy, client: etf.value, versions: new StoredViews(index.value) });
    })().catch(error => {
      if (abort.signal.aborted) return;
      owned?.close(); versionClient?.close(); setConnection({ owner: legacy, error: failure(error) });
    });
    return () => {
      abort.abort(); owned?.close(); versionClient?.close();
      last.current = undefined;
    };
  }, [legacy, retry, started]);
  const connectionState = connection?.owner === legacy ? connection : undefined;
  const client = connectionState?.client, versions = connectionState?.versions;
  useEffect(() => {
    if (!polling || !connectionState?.error) return;
    const timer = setTimeout(() => setRetry(value => value + 1), 30000);
    return () => clearTimeout(timer);
  }, [polling, connectionState]);
  // 切页期间保留缓存，但重新进入的首帧不能把未核对版本的旧结果当作当前结果。
  const access = useMemo(() => ({}), [client, versions, refresh, active]);
  useEffect(() => {
    if (!client || !versions || !polling) return;
    const abort = new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
    const inspect = async () => {
      try {
        const version = await versions.versions(abort.signal, true);
        if (abort.signal.aborted) return;
        const identity = JSON.stringify([version.store_id, version.etf]);
        if (last.current?.client !== client || last.current.identity !== identity || last.current.refresh !== refresh) {
          client.clearViews();
          setLoaded(undefined); setStatus(undefined); setStatusRequest(undefined);
          last.current = { client, identity, refresh };
        }
        setPublished({ access, version: version.etf, identity });
        if (viewFailed.current) { client.clearViews(); viewFailed.current = false; setViewRetry(value => value + 1); }
      } catch (error) {
        if (abort.signal.aborted) return;
        last.current = undefined; client.clearViews();
        setLoaded(undefined); setStatus(undefined); setStatusRequest(undefined);
        setPublished({ access, error: failure(error) });
      }
      if (!abort.signal.aborted) timer = setTimeout(inspect, 30000);
    };
    void inspect();
    return () => { abort.abort(); if (timer) clearTimeout(timer); };
  }, [client, versions, refresh, polling, access]);
  const publication = active && published?.access === access ? published : undefined;
  const snapshot = publication?.version?.publication_id;
  const key = JSON.stringify([client?.instance, client?.expected.config_id, publication?.identity, query, viewRetry, refresh]);
  useEffect(() => {
    if (!client || !snapshot || !active) return;
    if (loaded?.client === client && loaded.key === key && loaded.view) return;
    const abort = new AbortController(); setLoaded({ client, key }); viewFailed.current = false;
    void client.view(snapshot, 'current', query.period, abort.signal, query.end || undefined, query.group || undefined, publication?.version?.daily_revision)
      .then(view => { if (!abort.signal.aborted) setLoaded({ client, key, view }); })
      .catch(error => { if (!abort.signal.aborted) { viewFailed.current = true; setLoaded({ client, key, error: failure(error) }); } });
    return () => abort.abort();
  }, [client, snapshot, active, key, query.period, query.end, query.group]);
  const result = snapshot && loaded?.client === client && loaded?.key === key ? loaded : undefined;
  const statusKey = publication?.identity === undefined ? undefined
    : JSON.stringify([client?.instance, client?.expected.config_id, publication.identity, refresh]);
  const readStatus = !!(result?.view || result?.error || publication?.version === null);
  useEffect(() => {
    if (!watchPlan) {
      setStatusRequest(undefined);
      setStatus(undefined);
      return;
    }
    if (!client || !statusKey || !readStatus || !publication) return;
    setStatusRequest(previous => previous?.publication === publication
      ? previous : { client, key: statusKey, publication });
  }, [client, watchPlan, statusKey, readStatus, publication]);
  useEffect(() => {
    if (!watchPlan || !client || !active || statusRequest?.client !== client || statusRequest.publication !== publication) return;
    const { key } = statusRequest;
    const abort = new AbortController();
    void client.current(abort.signal).then(current => {
      if (!abort.signal.aborted) setStatus({ client, key, current });
    }).catch(error => {
      if (!abort.signal.aborted) setStatus({ client, key, error: failure(error) });
    });
    return () => abort.abort();
  }, [client, active, statusRequest, publication, watchPlan]);
  const currentStatus = statusKey && status?.client === client && status?.key === statusKey ? status : undefined;
  return { client, setWatchPlan, current: currentStatus?.current, currentError: currentStatus?.error,
    snapshot, published: publication?.version, lastDate: result?.view?.daily_end ?? publication?.version?.source_coverage.end,
    view: client?.closed ? undefined : result?.view,
    error: connectionState?.error ?? publication?.error ?? (client?.closed ? 'ETF连接已失效，请重新连接。' : result?.error) };
}

export type EtfData = ReturnType<typeof useEtfData>;
