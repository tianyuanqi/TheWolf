import { useEffect, useMemo, useRef, useState } from 'react';
import type { ApiClient } from './apiClient';
import { etfConnectionDescriptor, indexConnectionDescriptor } from './browserHost';
import { IndexSeriesClient } from './indexSeriesClient';
import { StoredViews, type Version } from './storedViews';
import { EtfFlowClient, etfReason, type EtfCurrent, type EtfView, type EtfPeriod } from './etfFlowClient';
import { EtfFlowChart, type EtfChartMarker } from './EtfFlowChart';
import { EtfConditions, EtfConfiguration, EtfEvents, EtfEvidenceDialog } from './EtfFlowDetails';
import { etfDate, etfReportPeriod, etfViewNumber as etfNumber, etfViewSigned as etfSignedNumber, etfViewTone, etfScaled, etfScaledText, etfState, etfTime } from './etfFlowDisplay';
import { EtfHolderDialog, EtfHoldingRing } from './EtfHolderDetails';
import type { Theme } from './OverviewCharts';
import './overview.css';
import './etfFlow.css';

type Query = { period: EtfPeriod; end: string; group: string };
function EtfRangeControls({period, select}: {period:EtfPeriod; select:(period:EtfPeriod)=>void}) {
  return <div className="m-segmented" role="group" aria-label="图表范围">{([20,60,120,260] as const).map(value=><button key={value} aria-pressed={period===value} onClick={()=>select(value)}>{value}日</button>)}</div>;
}

type Loaded = { key: string; view?: EtfView; error?: string };
const failure = (error: unknown) => error instanceof TypeError ? '本地服务连接不可用，请重新连接。' : error instanceof Error ? error.message : 'ETF读取失败';

/** 连接只来自受控宿主；查询按固定快照与完整选择归属，取消及迟到结果不得覆盖新选择。 */
export function useEtfData(legacy: ApiClient | undefined, refresh: number, query: Query) {
  const [connection, setConnection] = useState<{ owner: ApiClient; client?: EtfFlowClient; versions?: StoredViews; error?: string }>();
  const [state, setState] = useState<{ client: EtfFlowClient; current?: EtfCurrent; published?: Version | null; error?: string }>();
  const [loaded, setLoaded] = useState<Loaded>();
  const [retry, setRetry] = useState(0);
  const [viewRetry, setViewRetry] = useState(0);
  const viewFailed = useRef(false);
  useEffect(() => {
    if (!legacy) return;
    const abort = new AbortController(); let owned: EtfFlowClient | undefined, versionClient: IndexSeriesClient | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setConnection({ owner: legacy });
    void (async () => {
      const descriptor = await etfConnectionDescriptor(legacy.expected, abort.signal);
      if (!descriptor) throw new Error('未配置大资金动向服务');
      const next = await EtfFlowClient.connect(descriptor, legacy.instance, abort.signal);
      if (abort.signal.aborted) { next.close(); return; }
      owned = next;
      const expected = await indexConnectionDescriptor(legacy.expected, abort.signal);
      if (!expected) throw new Error('未配置本地版本连接');
      versionClient = await IndexSeriesClient.connect(expected, legacy.instance, abort.signal);
      if (abort.signal.aborted) { versionClient.close(); return; }
      setConnection({ owner: legacy, client: next, versions: new StoredViews(versionClient) });
    })().catch(error => {
      if (abort.signal.aborted) return;
      owned?.close(); versionClient?.close(); setConnection({ owner: legacy, error: failure(error) });
      timer = setTimeout(() => { if (!abort.signal.aborted) setRetry(value => value + 1); }, 30000);
    });
    return () => { abort.abort(); if (timer) clearTimeout(timer); owned?.close(); versionClient?.close(); };
  }, [legacy, retry]);
  const active = connection?.owner === legacy ? connection : undefined;
  const client = active?.client;
  const versions = active?.versions;
  useEffect(() => {
    if (!client || !versions) return;
    const abort = new AbortController(); setState({ client });
    let timer: ReturnType<typeof setTimeout> | undefined, last: string | undefined;
    const inspect = async () => {
      try {
        const version = await versions.versions(abort.signal);
        const identity = JSON.stringify([version.store_id, version.etf]);
        if (identity !== last) {
          // 计划/额度是显式状态读取；正常轮询只取得SQL版本，不重复装配计划。
          const current = await client.current(abort.signal);
          // current是计划/现行目录；期间有新发布，也只按先前固定的发布ID读取图表。
          if (!abort.signal.aborted) { client.clearViews(); last = identity; setState({ client, current, published: version.etf }); }
        }
        if (!abort.signal.aborted && viewFailed.current) { client.clearViews(); viewFailed.current = false; setViewRetry(value => value + 1); }
      } catch (error) {
        last = undefined; client.clearViews();
        if (!abort.signal.aborted) setState({ client, error: failure(error) });
      }
      if (!abort.signal.aborted) timer = setTimeout(inspect, 30000);
    };
    void inspect();
    return () => { abort.abort(); if (timer) clearTimeout(timer); };
  }, [client, versions, refresh]);
  const currentState = state?.client === client ? state : undefined;
  const current = currentState?.current;
  const snapshot = currentState?.published?.publication_id;
  const key = JSON.stringify([client?.instance, client?.expected.config_id, snapshot, query, viewRetry]);
  useEffect(() => {
    if (!client || !snapshot) return;
    const abort = new AbortController(); setLoaded({ key }); viewFailed.current = false;
    void client.view(snapshot, 'current', query.period, abort.signal, query.end || undefined, query.group || undefined)
      .then(view => {
        if (!abort.signal.aborted) setLoaded({ key, view });
      })
      .catch(error => { if (!abort.signal.aborted) { viewFailed.current = true; setLoaded({ key, error: failure(error) }); } });
    return () => abort.abort();
  }, [client, snapshot, key, query.period, query.end, query.group]);
  const result = snapshot && loaded?.key === key ? loaded : undefined;
  return { client, current, snapshot, lastDate: currentState?.published?.source_coverage.end,
    view: current ? result?.view : undefined, error: active?.error ?? currentState?.error ?? result?.error };
}

/** 已认可的ETF页面：真实服务结果驱动全部分组、成员、时间版本和证据，不提供样例后备。 */
export function EtfFlowPage({ legacyClient, connectionError, reconnect, navigate, refreshToken, onUpdate }: {
  legacyClient?: ApiClient; connectionError?: string; reconnect: () => void; navigate: (page: string) => void;
  refreshToken: number; onUpdate: (target: string) => void;
}) {
  const [theme, setTheme] = useState<Theme>('light');
  const [notes, setNotes] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const navToggle = useRef<HTMLButtonElement>(null);
  const [reload, setReload] = useState(0);
  const [query, setQuery] = useState<Query>({ period: 60, end: '', group: '' });
  const [memberId, setMemberId] = useState('');
  const [singleMode, setSingleMode] = useState<'delta' | 'turnover'>('delta');
  const [dialog, setDialog] = useState<{ type: 'configuration' } | { type: 'evidence'; id: string } | { type: 'holders' }>();
  const { client, current, snapshot, lastDate, view, error } = useEtfData(legacyClient, refreshToken + reload, query);
  const [navigation, setNavigation] = useState<{client:EtfFlowClient; snapshot:string; groups:EtfView['groups']}>();
  useEffect(()=>{if(view && client)setNavigation({client,snapshot:view.snapshot_id,groups:view.groups});},[view,client]);
  const availableGroups = view?.groups ?? (navigation && navigation.client===client && navigation.snapshot===snapshot ? navigation.groups : []);
  const visibleError = connectionError ?? error;
  const selected = view?.members.find(member => member.id === memberId) ?? view?.members[0];
  const modeLabel = '按当前观察池回算历史（事后结果）';
  const [reports, setReports] = useState<{owner?: EtfView; selected: Record<string,string>}>({selected:{}});
  const reportFor = (member: EtfView['members'][number]) => member.holder_reports.reports.find(report =>
    report.id === (reports.owner === view ? reports.selected[member.id] : undefined))
    ?? member.holder_reports.reports.find(report => report.id === member.holder_reports.default_report_id);
  const selectedReport = selected ? reportFor(selected) : undefined;
  // 选择变更时关闭旧快照弹窗，避免旧证据挂到新日期或新服务。
  useEffect(() => setDialog(undefined), [view, client]);
  const aggregatePoints = useMemo(() => view?.series.map(point => ({ date: point.date,
    bar: point.evaluation?.amount ?? null, line: point.cumulative,
    readout: <><span>{point.evaluation?.partial ? '部分小计' : '净申赎'} <strong className={`numeric ${etfViewTone(point.evaluation?.amount,1e8)}`}>{etfSignedNumber(point.evaluation?.amount, 1e8)}</strong> 亿元</span>
      {point.evaluation && <span>有效 {point.evaluation.valid_count}/{point.evaluation.active_count} · {point.evaluation.pool_version}</span>}</> })) ?? [], [view]);
  const singlePoints = useMemo(() => selected?.series.map(point => ({ date: point.metrics.date,
    bar: point.metrics[singleMode], line: point.metrics.shares, price: point.metrics.close, delta: point.metrics.delta, amount: point.metrics.amount, turnover: point.metrics.turnover,
    readout: <><span>总份额 <b className="numeric">{etfNumber(point.metrics.shares, 1e8)}</b> 亿份</span>
      <span>收盘价 <b className="numeric etf-price-value">{etfNumber(point.metrics.close)}</b> 元</span>
      <span>{singleMode === 'delta' ? '增减' : '成交额'} <b className={`numeric ${singleMode === 'delta' ? etfScaled(point.metrics.delta,'份').tone : ''}`}>{singleMode === 'delta' ? etfScaledText(point.metrics.delta,'份') : etfNumber(point.metrics.turnover, 1e8)}</b> {singleMode === 'delta' ? '' : '亿元'}</span></> })) ?? [], [selected, singleMode]);
  const evaluation = view?.summary.evaluation;
  // 只使用当前固定投影的标注日期及所选成员，不从当前配置或其他快照补事件。
  const singleMarkers = useMemo<EtfChartMarker[]>(() => {
    if (!view || !selected) return [];
    const adjustments = selected.series.flatMap(point => {
      const detail = point.adjustment_detail;
      if (!detail || detail.kind !== 'adjustment' || detail.start !== point.metrics.date) return [];
      return [{ id: `adjustment:${point.metrics.date}`, date: detail.start, label: '折算', detail: <>
        <p>核验倍率 {detail.factor} · 尾差 {detail.tail} 份</p>
        <p>{detail.confirmation} · 确认 {etfTime(detail.confirmed_at)}（北京时间）</p>
        {detail.source_ids.map(id => <button key={id} onClick={() => setDialog({ type: 'evidence', id })}>查看折算标记证据 {id.slice(0, 8)}</button>)}
      </> }];
    });
    const events = view.events.filter(event => event.member_ids.includes(selected.id)).map(event => ({
      id: `event:${event.id}`, date: event.marker_date,
      description: `${event.description} · ${event.locator}`,
      label: (event.marker_kind === 'occurrence' ? '事件' : event.publication_unknown ? '已知时间（公开日未知）' : '公告')
        + (event.knowledge === 'later_comparison' ? ' · 事后对照' : ''),
      detail: <><p>{event.description}</p>
        <p>发生区间 {event.occurred_start ?? '未知'} 至 {event.occurred_end ?? '未知'} · 公告日 {event.published_date ?? '未知'}</p>
        {event.knowledge === 'later_comparison' && <p className="m-warning">后来资料，仅作事后对照；评估日当时不可知。</p>}
        {event.publication_unknown && <p>公开日未知；服务提供的已知时间 {event.known_date}，不冒充公告日。</p>}
        <p>事件定位：{event.locator}</p>
        <button onClick={() => setDialog({ type: 'evidence', id: event.source_id })}>查看标记事件证据</button>
      </>,
    }));
    return [...adjustments, ...events];
  }, [view, selected]);
  const changeQuery = (next: Partial<Query>) => setQuery(previous => ({ ...previous, ...next }));
  return <div className={`etf-app ${navOpen ? 'm-nav-open' : ''}`} data-theme={theme}
    data-view-identity={view ? JSON.stringify([view.snapshot_id, view.mode, view.period, view.end, view.group_id,
      view.input_version, view.summary.evaluation?.result_id ?? null]) : undefined}
    onKeyDown={event => { if (event.key === 'Escape' && navOpen) { setNavOpen(false); navToggle.current?.focus(); } }}>
    <a href="#etf-main" className="m-skip" onClick={event => { event.preventDefault(); document.getElementById('etf-main')?.focus(); }}>跳到页面内容</a>
    <aside className="m-sidebar" id="etf-navigation" aria-label="全站导航">
      <div className="m-brand"><svg className="m-brand-mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6zM8 13l8 10 8-10M16 23v5" /></svg><span>THE WOLF<small>个人研究工作台</small></span></div>
      <p className="m-nav-group">市场研究</p><nav aria-label="市场研究">
        <button onClick={() => navigate('overview')}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 14l5-5 4 3 6-8M15 4h3v3"/></svg><span>行情总览</span></button>
        <button aria-current="page" onClick={() => setNavOpen(false)}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v14h16M8 15V9m5 6V5m5 10v-4"/></svg><span>大资金动向</span><i aria-hidden="true"/></button>
        {[
          ['量价分析','M4 17V9m5 8V4m5 13v-6m5 6V7'],['题材概念','M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z'],
          ['标的查询','M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0'],['大事新闻','M5 4h14v16H5zM8 8h8M8 12h8M8 16h5']
        ].map(([name,icon]) => <button disabled key={name}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon}/></svg><span>{name}</span></button>)}
      </nav><div className="m-nav-bottom"><span className="status-dot" aria-hidden="true"/>本地研究工作台</div>
    </aside>
    {navOpen && <button className="m-backdrop" aria-label="关闭导航" onClick={() => setNavOpen(false)} />}
    <main id="etf-main" className="m-main" tabIndex={-1}>
      <div className="m-topbar"><div className="m-breadcrumb"><button ref={navToggle} className="m-mobile-toggle" aria-expanded={navOpen} aria-controls="etf-navigation" aria-label="展开或收起导航" onClick={() => setNavOpen(value => !value)}>☰</button>市场研究<span>/</span><strong>大资金动向</strong></div>
        <div className="m-top-actions"><label className="switch-label"><input role="switch" type="checkbox" checked={notes} onChange={event => setNotes(event.target.checked)} />数据说明</label>
          <button className="outline-button" aria-pressed={theme === 'dark'} aria-label="深色备选主题" onClick={() => setTheme(value => value === 'light' ? 'dark' : 'light')}>{theme === 'light' ? '深色模式' : '浅色模式'}</button></div></div>
      <header className="m-heading etf-heading"><div><p className="etf-eyebrow">ETF 份额监测</p><h1>大资金动向</h1>
        <p className="subtitle">{view ? `${view.group_id ? view.groups.find(group => group.id === view.group_id)?.name : '全部分组'} · ${view.summary.evaluation?.active_count ?? '—'} 只启用 ETF · 观察日 ${etfDate(view.end)}` : '—'}</p></div>
        <button className="outline-button" disabled={!client} onClick={() => onUpdate('etf.flow.update')}>更新数据</button></header>
      <div className={view && !visibleError && !notes ? 'm-sr-only' : 'etf-live-status'}>
        <p role={visibleError ? 'alert' : 'status'}>{visibleError ?? (!current ? '正在连接并读取观察池…' : !snapshot ? '尚无已发布数据，请完成获准的历史初始化与更新。' : !view ? '正在读取固定版本…' : `已读取 ${view.end} · 当前观察池 · 事后回算`)}</p>
        {(notes || visibleError || !view) && <div><button className="outline-button" disabled={!client} onClick={() => { changeQuery({}); setReload(value => value + 1); }}>重新读取</button><button className="outline-button" onClick={reconnect}>重新连接</button></div>}
      </div>
      {query.group && visibleError && <button className="outline-button" onClick={() => changeQuery({ group: '' })}>清除分组筛选</button>}
      <section className="etf-scope" aria-label="观察范围" data-module="fund-flows.01">
        <div className="etf-toolbar">
          <label className="etf-field">观察分组<select aria-label="观察分组" value={query.group} disabled={!snapshot} onChange={event => changeQuery({ group: event.target.value })}>
            <option value="">全部分组</option>{availableGroups.map(group => <option key={group.id} value={group.id}>{group.name}</option>)}</select></label>
          <label className="etf-field">观察日期<input aria-label="观察日期" type="date" value={query.end || lastDate || ''} max={lastDate}
            disabled={!snapshot} onChange={event => changeQuery({ end: event.target.value })} /></label>
          {view && <div className="etf-version"><span className="etf-tag">{view.pool_version}</span><span>{modeLabel}</span></div>}
        </div><p className="etf-boundary"><span aria-hidden="true">ⓘ</span> 份额变化估算 ETF 净申赎，不能直接识别国家队买卖。</p>
      </section>
      {!view && snapshot && <section className="etf-panel etf-loading"><header className="etf-panel-head"><h2>净申赎趋势</h2><EtfRangeControls period={query.period} select={period=>changeQuery({period})}/></header><p>{visibleError ? '读取失败，请重新读取。' : '正在读取所选范围…'}</p></section>}
      {view && current && <>
        <section className="etf-metrics" aria-label="净申赎摘要" data-module="fund-flows.06">
          {[[evaluation?.partial ? '部分成员金额小计' : '当日净申赎估算', evaluation?.amount, !evaluation?.valid_count ? '暂无可参与合计的成员' : evaluation.partial ? '关键数据未齐，不代表完整观察池' : '份额日变化 × 同日单位净值'],
            ['近 5 日累计', view.summary.amount_5, '逐日估算额相加'], ['近 20 日累计', view.summary.amount_20, '按当前观察池回算历史']].map(([label, amount, note]) => <div className="etf-metric" key={label}>
              <span>{label}</span><p className={`etf-metric-value numeric ${etfViewTone(amount,1e8)}`}>{etfSignedNumber(amount, 1e8)}<span>亿元</span></p><small>{note}</small></div>)}
          <div className="etf-metric etf-coverage"><span>有效 / 启用 ETF</span><p className="etf-metric-value numeric">{evaluation?.valid_count ?? '—'}<span className="etf-denominator">/ {evaluation?.active_count ?? '—'}</span><span>只</span></p><small>{evaluation ? evaluation.active_count - evaluation.valid_count ? `${evaluation.active_count - evaluation.valid_count} 只未参与 · 原因见成员表` : '必需输入齐备 · 同步条件另判' : '—'}</small></div>
        </section>
        <div className="etf-main-grid"><section className="etf-panel" data-module="fund-flows.07" aria-labelledby="etf-trend">
          <header className="etf-panel-head"><div><h2 id="etf-trend">净申赎趋势</h2><p className="etf-muted">{etfDate(view.series[0]?.date)} — {etfDate(view.end)} · {modeLabel}</p></div>
            <EtfRangeControls period={query.period} select={period=>changeQuery({period})}/></header>
          <div className="etf-chart-legend"><span><i className="etf-swatch etf-positive" />净申购</span><span><i className="etf-swatch etf-negative" />净赎回</span><span><i className="etf-line-key" />区间累计（右轴）</span><span className="etf-unit">亿元</span></div>
          <EtfFlowChart points={aggregatePoints} theme={theme} label="每日净申赎及区间累计" barLabel="亿元" lineLabel="累计亿元" />
          <p className="etf-chart-note">柱：每日净申赎估算。线：所示区间累计；遇缺口中断。悬停或用 ← → 查看。</p>
        </section><EtfConditions view={view} /></div>
        <div className="etf-detail-grid etf-member-detail-grid"><section className="etf-panel" data-module="fund-flows.10" aria-labelledby="etf-single">
          <header className="etf-panel-head"><div><p className="etf-eyebrow">单只明细</p><h2 id="etf-single">{selected?.name ?? '暂无成员'}</h2><p className="etf-muted">{selected ? `${selected.code} · ${selected.exchange} · ${selected.manager}` : '—'}</p></div>
            <div className="m-segmented" role="group" aria-label="单只图表副图"><button aria-pressed={singleMode === 'delta'} onClick={() => setSingleMode('delta')}>份额增减</button><button aria-pressed={singleMode === 'turnover'} onClick={() => setSingleMode('turnover')}>成交额</button></div></header>
          {selected && <><div className="etf-single-metrics">
            <div><span>总份额</span><strong className="numeric">{etfNumber(selected.metrics.shares, 1e8)}<small>亿份</small></strong></div>
            <div><span>份额日变化</span><strong className={`numeric ${etfScaled(selected.metrics.delta,'份').tone}`}>{etfScaled(selected.metrics.delta,'份').text}<small>{etfScaled(selected.metrics.delta,'份').unit}</small></strong></div>
            <div><span>同日单位净值</span><strong className="numeric">{etfNumber(selected.metrics.nav)}<small>元</small></strong></div>
            <div title="份额变化 × 同日净值的净申赎估算"><span>资金净流入</span><strong className={`numeric ${etfScaled(selected.metrics.amount,'元').tone}`}>{etfScaled(selected.metrics.amount,'元').text}<small>{etfScaled(selected.metrics.amount,'元').unit}</small></strong></div>
          </div>
            <EtfFlowChart subhead={<><span>{singleMode === 'delta' ? '份额增减' : '成交额'}</span><div className="etf-single-flow-totals">{([5,20,60] as const).map(days=>{
              const value=selected[`amount_${days}`];
              return <span key={days} data-flow-days={days} title={`截至${etfDate(view.end)}，含当日最近${days}个交易日净申赎估算；缺失不补零`}><span>{days}日净流入</span><b className={`numeric ${etfScaled(value,'元').tone}`}>{etfScaledText(value,'元')}</b></span>;
            })}</div></>} points={singlePoints} theme={theme} single neutralBars={singleMode === 'turnover'} label="所选ETF总份额、收盘价和副图" barLabel={singleMode === 'delta' ? '增减亿份' : '成交亿元'} lineLabel="总亿份" markers={singleMarkers}
              readoutAction={<button className="outline-button etf-holders-open" aria-haspopup="dialog" disabled={!selectedReport} title={selectedReport ? undefined : etfReason(selected.holder_reports.reason)} onClick={() => setDialog({type:'holders'})}>股东持股明细</button>} />
            <div className="etf-context">
              <span><b>{selected.tracking_index}</b> 当日 <em className={etfViewTone(view.context.indices.find(index => index.index_id === selected.index_id)?.return_1)}>{view.context.indices.find(index => index.index_id === selected.index_id)?.return_1 == null ? '—' : etfSignedNumber(view.context.indices.find(index => index.index_id === selected.index_id)?.return_1) + '%'}</em> / 5日 <em className={etfViewTone(view.context.indices.find(index => index.index_id === selected.index_id)?.return_5)}>{view.context.indices.find(index => index.index_id === selected.index_id)?.return_5 == null ? '—' : etfSignedNumber(view.context.indices.find(index => index.index_id === selected.index_id)?.return_5) + '%'}</em></span>
              <span>{view.context.market?.scope_label ?? '市场'}成交额 {view.context.market ? etfNumber(view.context.market.turnover, 1e12) + '万亿元' : '—'} · 前20日均值 {etfNumber(view.context.market?.ratio_20)} 倍</span>
              <span>成交额占基金净资产比例 {selected.metrics.turnover_ratio == null ? '—' : etfNumber(selected.metrics.turnover_ratio, .01) + '%'}</span>
            </div></>}
        </section><section className="etf-panel etf-member-panel" data-module="fund-flows.09" aria-labelledby="etf-members">
          <header className="etf-panel-head"><div><h2 id="etf-members">观察池成员</h2><p className="etf-muted">{view.members.length} 条配置 · 持有人报告</p></div><button className="outline-button" onClick={() => setDialog({ type: 'configuration' })}>查看配置与版本 ↗</button></header>
          <div className="etf-table-scroll" role="region" tabIndex={0} aria-label="观察池成员表，窄窗口可横向滚动"><table className="etf-table"><thead><tr>
            <th>ETF / 跟踪指数</th><th className="etf-holding-heading">机构持仓占比</th><th>机构份额变化（较上期）</th></tr></thead>
            <tbody>{view.members.map(member => <tr key={member.id} className={selected?.id === member.id ? 'selected' : ''} onClick={() => setMemberId(member.id)}>
              <th scope="row"><button className="etf-member-button" aria-pressed={selected?.id === member.id} onClick={() => setMemberId(member.id)}><span>{member.name}</span><small><span className="numeric">{member.code}</span> · {member.tracking_index}</small></button></th>
              <td className="etf-holding-cell"><EtfHoldingRing report={reportFor(member)} /></td><td className="etf-institution-change" title={etfReason(reportFor(member)?.institution?.change_reason)}>
                <strong className={`numeric ${etfViewTone(reportFor(member)?.institution?.change_rate,.01)}`}>{reportFor(member)?.institution?.change_rate == null ? '—' : etfSignedNumber(reportFor(member)?.institution?.change_rate,.01)+'%'}</strong>
                <small>{!reportFor(member) ? '暂无已公开报告' : reportFor(member)?.institution?.change_rate == null ? '无法比较' : '机构持有份额'}</small>
                <div className="etf-report-period" title={`${reportFor(member)?.report_date ?? '—'} 对比 ${reportFor(member)?.institution?.previous_report_date ?? '—'}`}>{etfReportPeriod(reportFor(member)?.label)}<br/>对比 {etfReportPeriod(reportFor(member)?.institution?.previous_label ?? '无可比上期')}</div>
              </td>
            </tr>)}</tbody></table></div>
          <p className="etf-table-note">报告期末持有情况，非实时仓位。占比与份额变化可不同向；缺失不按零计算。</p>
          <p className="etf-table-note">{evaluation?.exclusions.length ? '未参与：' + evaluation.exclusions.map(item => `${view.members.find(m => m.id === item.member_id)?.name ?? item.member_id}（${etfReason(item.reason)}）`).join('；') + '。' : '合计仅包含当次有效成员；停用不删除，加入必须由用户确认。'}</p>
        </section></div>
        <EtfEvents view={view} member={selected} evidence={id => setDialog({ type: 'evidence', id })} />
        <section className="etf-data-strip" data-module="fund-flows.14" aria-label="数据与版本状态">
          <div><span><strong>数据</strong>{etfDate(view.end)}</span><span><strong>完整金额覆盖</strong>{etfDate(view.data_status.complete_amount_through)}</span>
            <span><strong>观察池</strong>{view.pool_version}</span><span><strong>规则</strong>{view.rule_version}</span>
            <span><strong>计算</strong>{etfTime(view.calculated_at)}（北京时间）</span><span>{modeLabel}</span></div>
        </section>
        {notes && <aside className="data-notes etf-extra-notes" aria-label="数据说明"><h2>数据说明</h2>
          <p>可比前日份额＝前日份额×核验折算倍率＋确认尾差；净申赎估算＝可比份额变化×同日单位净值。</p>
          <p>固定当前观察池、规则和已选输入版本回算；资料可能后来取得或修订，不代表历史当时可知或已经发布的信号。</p>
          {current.configuration_pending && <p>当前配置尚未发布：{etfReason(current.configuration_reason)}</p>}
          {current.blocked_reason && <p>更新状态：{etfReason(current.blocked_reason)}</p>}
          <p className="etf-digest">固定快照 {view.snapshot_id} · 输入 {view.input_version} · 输入选定 {etfTime(view.selection_at)}</p>
          {selected && <><h3>单只数据与依据</h3><p>{selected.reason && etfReason(selected.reason)}</p>
            <p>{selected.admission ? `历史准备记录：${selected.admission.start} 至 ${selected.admission.end}，${selected.admission.required_days} 个连续交易日；首次达标 ${etfTime(selected.admission.first_qualified_at)}（北京时间）。` : '历史不足'}</p>
            {selected.series.filter(point => point.metrics.date === view.end).map(point => <div key={point.metrics.date}>
              {point.adjustment_detail && <><p>{point.adjustment_detail.kind === 'adjustment' ? '折算依据' : '已核验普通份额'}：倍率 {point.adjustment_detail.factor} · 尾差 {point.adjustment_detail.tail} 份</p>
                <p>{point.adjustment_detail.confirmation} · {etfTime(point.adjustment_detail.confirmed_at)}</p>
                {point.adjustment_detail.source_ids.map(id => <button className="outline-button" key={id} onClick={() => setDialog({type:'evidence',id})}>查看调整证据 {id.slice(0,8)}</button>)}</>}
              {point.metrics.reason && <p>{etfReason(point.metrics.reason)}</p>}
              {point.source_ids.map(id => <button className="outline-button" key={id} onClick={() => setDialog({type:'evidence',id})}>来源 {id.slice(0,8)}</button>)}
            </div>)}</>}
          {selected && <section aria-label="机构报告原值与来源"><h3>机构报告原值与来源 · {selected.name}</h3>
            {!selectedReport ? <p>暂无已公开报告</p> : <>
              <p>比较期严格使用该报告关联的上期版本；同一期更正版不替换已有比较依据。</p>
              {[{...selectedReport,...selectedReport.institution},...(selectedReport.institution?.previous ? [selectedReport.institution.previous] : [])].map((report,index) =>
                <article className="etf-record" key={report.id} data-report-id={report.id}>
                  <strong>{index===0?'所选报告':'本次比较使用的上期版本'} · {report.label} · 期末 {etfDate(report.report_date)} · 公开 {etfDate(report.published_date)}</strong>
                  <p>报告版本 {report.version} · 报告ID {report.id}</p>
                  <p>全部机构持有份额 <span className="numeric" title={`未舍入原值：${report.shares ?? '缺失'} 份`}>{etfNumber(report.shares)}</span> 份；
                    同期基金总份额 <span className="numeric" title={`未舍入原值：${report.total_shares ?? '缺失'} 份`}>{etfNumber(report.total_shares)}</span> 份。</p>
                  <p>分母口径：{report.denominator_basis ?? '未提供'}。</p>
                  <p>机构汇总定位：{report.locator ?? '未提供'} {report.source_id && <button className="outline-button" onClick={() => setDialog({type:'evidence',id:report.source_id!})}>核对机构汇总证据</button>}</p>
                  <p>分母定位：{report.denominator_locator ?? '未提供'} {report.denominator_source_id && <button className="outline-button" onClick={() => setDialog({type:'evidence',id:report.denominator_source_id!})}>核对报告分母证据</button>}</p>
                </article>)}
              {!selectedReport.institution?.previous && <p>无已公开的关联上期，无法比较。</p>}
              {selectedReport.institution?.ratio_reason && <p>占比：{etfReason(selectedReport.institution.ratio_reason)}</p>}
            </>}
          </section>}
          <h3>输入版本及来源时点</h3>{view.sources.map((source,index) => <p key={index}>{source.publisher} / {source.channel} · {source.locator} · 获取 {etfTime(source.retrieved_at)} · 公开 {etfTime(source.published_at)} <button className="outline-button" onClick={() => setDialog({type:'evidence',id:source.object_id})}>核对证据</button></p>)}
        </aside>}
      </>}
      <footer className="m-footer"><span>本地已保存数据</span><span>THE WOLF / MARKET RESEARCH</span></footer>
    </main>
    {dialog?.type === 'holders' && view && client && selected && selectedReport && <EtfHolderDialog client={client} view={view} member={selected} reportId={selectedReport.id}
      select={id => setReports(previous => ({owner:view, selected:{...(previous.owner === view ? previous.selected : {}), [selected.id]:id}}))} close={() => setDialog(undefined)} />}
    {dialog?.type === 'configuration' && view && current && <EtfConfiguration view={view} current={current} close={() => setDialog(undefined)} />}
    {dialog?.type === 'evidence' && view && client && <EtfEvidenceDialog key={dialog.id} client={client} view={view} sourceId={dialog.id} close={() => setDialog(undefined)} />}
  </div>;
}
