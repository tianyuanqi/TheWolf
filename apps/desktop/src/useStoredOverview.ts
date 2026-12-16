import { useEffect, useRef, useState } from "react";
import type { ApiClient } from "./apiClient";
import { indexConnectionDescriptor, activityConnectionDescriptor } from "./browserHost";
import { IndexSeriesClient } from "./indexSeriesClient";
import { ActivityClient } from "./activityClient";
import { OVERVIEW_INDICES, type OverviewIndexId } from "./indexSeriesTypes";
import { LEGACY_MARKET, type ActivityField, type ActivityDescriptor } from "./activityTypes";
import type { Frequency } from "./indexCalculationTypes";
import type { ChartWindow } from "./OverviewCharts";
import { StoredViews, requestedRange, type Versions, type PriceOverview, type PriceRange, type ActivityRange, type MarketOverview } from "./storedViews";

export type StoredRow = { identity?: string; snapshot?: PriceOverview; performance?: PriceOverview["performance"]; loading: boolean; stale?: boolean; error?: string; empty?: boolean };
export type StoredRows = Partial<Record<OverviewIndexId, StoredRow>>;
type Connected = { owner: string; views: StoredViews; versions: Versions; quantities: Promise<StoredViews | undefined> };
const message = (error: unknown) => error instanceof Error ? error.message : "本地资料暂不可用";

function priceIdentity(value: Versions, id: OverviewIndexId) {
  const price = value.indices.find(row => row.index_id === id)?.price;
  return price ? JSON.stringify([value.store_id, id, price.publication_id, price.first_observation_id,
    price.source_coverage.start, price.source_coverage.end]) : undefined;
}

// 同一固定概况短暂重读失败可以保留，换库、换版本或换范围必须立即撤下旧数值。
function retainMatching(rows: StoredRows, versions: Versions) {
  const retained: StoredRows = {};
  for (const { id } of OVERVIEW_INDICES) {
    const row = rows[id];
    if (row?.identity && row.identity === priceIdentity(versions, id)) retained[id] = row;
  }
  return retained;
}

// 版本接口也提供 ETF、其他指数和两市旧序列。只让总览实际使用的版本触发更新。
// 价格查询绑定首次观察。相同快照后续再次取得时，其原有数据和原件不变。
function visibleVersions(value: Versions) {
  const indices = OVERVIEW_INDICES.map(({id}) => value.indices.find(row => row.index_id === id));
  const market = value.markets.find(row => row.series_id === LEGACY_MARKET)?.activity;
  const prices = OVERVIEW_INDICES.map(({id}) => priceIdentity(value, id));
  return {
    summary: JSON.stringify([value.store_id, prices, market]),
    quantities: JSON.stringify(indices.map(row => row?.activity)),
  };
}

/** 版本元数据、概况与范围各自有代次；迟到结果不能跨连接、范围或固定绑定。 */
export function useStoredOverview({ connection, refreshToken, selected, range, frequency, ma, field, activityMA }: {
  connection?: ApiClient; refreshToken: number; selected: OverviewIndexId | "three-market";
  range: ChartWindow; frequency: Frequency; ma: number[]; field: ActivityField; activityMA: number[];
}) {
  const owner = `${connection?.expected.config_id ?? ""}:${connection?.instance ?? ""}`;
  const [reload, setReload] = useState(0);
  const [connected, setConnected] = useState<Connected>();
  const [rows, setRows] = useState<StoredRows>({});
  const [market, setMarket] = useState<MarketOverview>();
  // 读取失败保留在会话状态，供恢复与诊断使用，不渲染为用户提示。
  const [failures, setFailures] = useState<{ connectionNotice?: string; marketError?: string }>({});
  const [busy, setBusy] = useState(true);
  const generation = useRef(0);
  const priorOwner = useRef("");
  const inspectNow = useRef<(() => void) | null>(null);
  const detailFailed = useRef(false);
  const [detail, setDetail] = useState<{ owner: string; key: string; loading: boolean; price?: PriceRange; activity?: ActivityRange; descriptor?: ActivityDescriptor; priceError?: string; activityError?: string }>({ owner: "", key: "", loading: false });

  useEffect(() => {
    const current = ++generation.current, controller = new AbortController();
    detailFailed.current = false;
    setFailures({});
    let price: IndexSeriesClient | undefined, activity: ActivityClient | undefined, poll: ReturnType<typeof setTimeout> | undefined;
    setConnected(undefined); setMarket(undefined); setBusy(Boolean(connection));
    if (priorOwner.current !== owner) { setRows({}); priorOwner.current = owner; }
    else setRows(old => Object.fromEntries(Object.entries(old).map(([id, row]) => [id, { ...row, stale: Boolean(row.snapshot), loading: true }])));
    if (!connection) return () => controller.abort();
    const live = () => !controller.signal.aborted && !connection.closed && current === generation.current;
    // 已经到达复查时间而标签页不可见时暂停，回到前台只查一次，不累积周期请求。
    let pending: (() => void) | undefined;
    function resume() {
      if (document.hidden || !pending) return;
      const read = pending;
      pending = undefined;
      document.removeEventListener("visibilitychange", resume);
      if (!connection?.closed && current === generation.current) read();
    }
    function schedule(read: () => void) {
      poll = setTimeout(() => {
        pending = read;
        if (document.hidden) document.addEventListener("visibilitychange", resume);
        else resume();
      }, 30000);
    }
    void (async () => {
      const expected = await indexConnectionDescriptor(connection.expected, controller.signal);
      if (!expected) throw new Error("指数连接未配置");
      let contentFailed = false;
      const connectionFailed = (error: unknown) => {
        contentFailed = true;
        if (live()) setFailures(old => ({ ...old, connectionNotice: message(error) }));
        return undefined;
      };
      // 两个握手分别校验同一个本地实例。量额未返回时，价格概况和所选 K 线继续读取。
      const activityReady = (async () => {
        const descriptor = await activityConnectionDescriptor(expected, controller.signal);
        if (!descriptor || !live()) return;
        activity = await ActivityClient.connect(descriptor, connection.instance, controller.signal);
        if (!live()) { activity.close(); return; }
        return activity;
      })().catch(connectionFailed);
      price = await IndexSeriesClient.connect(expected, connection.instance, controller.signal);
      if (!live()) { price.close(); return; }
      const views = new StoredViews(price);
      const versions = await views.versions(controller.signal);
      if (!live()) return;
      const quantities = activityReady.then(client => client && live() ? views.forActivity(client) : undefined)
        .catch(connectionFailed);
      setRows(old => retainMatching(old, versions));
      setConnected({ owner, views, versions, quantities });
      await Promise.all([
        ...OVERVIEW_INDICES.map(async item => {
          const version = versions.indices.find(value => value.index_id === item.id)?.price;
          if (!version) { if (live()) setRows(old => ({ ...old, [item.id]: { loading: false, empty: true, error: "尚无已保存价格" } })); return; }
          try {
            const snapshot = await views.overview(item.id, version, controller.signal);
            if (live()) setRows(old => ({ ...old, [item.id]: { identity: priceIdentity(versions, item.id), snapshot, performance: snapshot.performance, loading: false } }));
          } catch (error) { contentFailed = true; if (live()) setRows(old => ({ ...old, [item.id]: { ...old[item.id], loading: false, stale: Boolean(old[item.id]?.snapshot), error: message(error) } })); }
        }),
        (async () => {
          const version = versions.markets.find(value => value.series_id === LEGACY_MARKET)?.activity;
          const reader = await quantities;
          if (!version || !reader || !live()) return;
          try { const value = await reader.marketOverview(LEGACY_MARKET, version, controller.signal); if (live()) setMarket(value); }
          catch (error) {
            contentFailed = true;
            if (live()) setFailures(old => ({ ...old, marketError: message(error) }));
          }
        })(),
      ]);
      if (!live()) return;
      setBusy(false);
      // 正常定期只查ID；先前连接/概况失败至少间隔30秒后重读，同版本成功内容不重复读取。
      let observed = visibleVersions(versions);
      let pollFailed = false, inspection = 0;
      const inspect = async () => {
        if (!live()) return;
        const check = ++inspection;
        try {
          const next = await views.versions(controller.signal);
          if (!live() || check !== inspection) return;
          const version = visibleVersions(next);
          if (pollFailed || contentFailed || detailFailed.current || version.summary !== observed.summary) {
            setRows(old => retainMatching(old, next));
            views.clear();
            setReload(value => value + 1);
            return;
          }
          if (version.quantities !== observed.quantities) {
            // 更新当前可选择的量额版本。未选指数的副图更新不清空正在浏览的图和表格。
            observed = version;
            setConnected({ owner, views, versions: next, quantities });
          }
        } catch (error) {
          if (!live() || check !== inspection) return;
          views.clear(); pollFailed = true;
          if (live()) {
            setConnected(undefined); setRows({}); setMarket(undefined);
            setFailures({ connectionNotice: message(error) });
          }
        }
        if (live()) schedule(inspect);
      };
      // 手动更新结束也先核对版本。数据已经齐全时保留正在查看的图和光标位置。
      inspectNow.current = () => {
        if (poll) clearTimeout(poll);
        pending = undefined;
        void inspect();
      };
      schedule(inspect);
    })().catch(error => {
      if (!live()) return;
      setFailures({ connectionNotice: message(error) });
      // 描述、握手及第一次版本检查与后续轮询采用同一失败边界。
      setConnected(undefined); setRows({}); setMarket(undefined); setBusy(false);
      controller.abort(); price?.close(); activity?.close();
      schedule(() => setReload(value => value + 1));
    });
    return () => {
      controller.abort();
      inspectNow.current = null;
      if (poll) clearTimeout(poll);
      pending = undefined;
      document.removeEventListener("visibilitychange", resume);
      price?.close();
      activity?.close();
    };
  }, [connection, owner, reload, refreshToken]);

  const marketSelected = selected === "three-market", id = marketSelected ? LEGACY_MARKET : selected;
  const index = connected?.versions.indices.find(item => item.index_id === id);
  const version = index?.price;
  const quantity = marketSelected ? connected?.versions.markets.find(item => item.series_id === id)?.activity : index?.activity;
  const key = JSON.stringify([owner, selected, range, frequency, ma, field, activityMA,
    connected?.versions.store_id, version?.publication_id, version?.first_observation_id, version?.source_coverage, quantity]);
  useEffect(() => {
    const controller = new AbortController();
    if (!connected || connected.owner !== owner) return () => controller.abort();
    setDetail({ owner, key, loading: true });
    const timer = setTimeout(() => { void (async () => {
      const result: typeof detail = { owner, key, loading: false };
      await Promise.all([
        (async () => {
          if (marketSelected) return;
          if (!version) { result.priceError = "尚无已保存价格"; return; }
          try {
            result.price = await connected.views.priceRange(selected, version, requestedRange(version.source_coverage, range), frequency, ma, controller.signal);
            // 量额另行核对。这里只发布已经验证的价格，绝不提前拼上尚未对齐的另一条响应。
            if (!controller.signal.aborted && !result.activity && quantity && !result.activityError) {
              setDetail({ owner, key, loading: true, price: result.price });
            }
          }
          catch (error) { result.priceError = message(error); if (!controller.signal.aborted) detailFailed.current = true; }
        })(),
        (async () => {
          const reader = quantity && await connected.quantities;
          if (controller.signal.aborted) return;
          if (!quantity || !reader?.activity) { result.activityError = "尚无与固定价格或日期匹配的量额"; return; }
          if (!marketSelected && quantity.binding !== version?.publication_id) { result.activityError = "量额与固定价格版本不匹配"; return; }
          result.descriptor = reader.activity.expected;
          try { result.activity = await reader.activityRange(id, quantity, requestedRange(quantity.source_coverage, range), marketSelected ? "amount" : field,
            marketSelected ? "daily" : frequency, activityMA, controller.signal); }
          catch (error) { result.activityError = message(error); if (!controller.signal.aborted) detailFailed.current = true; }
        })(),
      ]);
      if (!marketSelected && !result.price && result.activity) {
        result.activity = undefined; result.activityError = "当前周期价格计算未取得，量额暂不显示";
      }
      if (result.price && result.activity && (result.price.calendar_version !== result.activity.calendar_version
          || JSON.stringify(result.price.requested_range) !== JSON.stringify(result.activity.requested_range)
          || result.price.series.rows.length !== result.activity.series.rows.length
          || result.price.series.rows.some((row, i) => row.start !== result.activity!.series.rows[i].start || row.end !== result.activity!.series.rows[i].end))) {
        result.activity = undefined; result.activityError = "价格与量额的固定日期、日历或周期不一致";
      }
      if (!controller.signal.aborted) setDetail(result);
    })(); }, range.preset === "custom" ? 100 : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [connected?.views, connected?.quantities, key]);
  const selectedDetail = detail.owner === owner && detail.key === key ? detail : { loading: Boolean(connected), price: undefined, activity: undefined, descriptor: undefined, priceError: undefined, activityError: undefined };
  return { rows, market, ...failures, priceClient: connected?.owner === owner ? connected.views.price : undefined,
    detail: selectedDetail, descriptor: selectedDetail.descriptor, busy: busy || selectedDetail.loading,
    reload: () => {
      if (inspectNow.current) inspectNow.current();
      else setReload(value => value + 1);
    } };
}
