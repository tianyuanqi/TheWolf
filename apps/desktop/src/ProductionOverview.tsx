import { useEffect, useState } from "react";
import type { ApiClient } from "./apiClient";
import { OVERVIEW_INDICES, trendBars, monthsBefore, type OverviewIndexId } from "./indexSeriesTypes";
import { FREQUENCIES, FREQUENCY_LABELS, type Frequency } from "./indexCalculationTypes";
import type { ChartWindow } from "./OverviewCharts";
import { ActivityDetails, sourceLabel } from "./ActivityDetails";
import { LEGACY_MARKET, activityPlotValue, type ActivityField } from "./activityTypes";
import { amountText, priceText } from "./overviewPriceText";
import { useOverviewUpdate } from "./useOverviewUpdate";
import { useStoredOverview } from "./useStoredOverview";
import { RefreshIcon, useDisplay } from "./Workspace";
import { AverageSettings, changeText, Sparkline, toggled } from "./ChartControls";

const DEFAULT_MA = [5, 10, 20, 30, 250];
const windows = [["5", "5 日"], ["20", "20 日"], ["60", "60 日"], ["1y", "1 年"]];
const ranges = [["1", "1 月"], ["3", "3 月"], ["6", "6 月"], ["12", "1 年"], ["36", "3 年"], ["all", "全部"]];
const timestamp = new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Shanghai", dateStyle: "short", timeStyle: "medium"});
type Metric = OverviewIndexId | "three-market";

/** 列表和图表绑定同一发布身份。迷你走势只画原始点，不计算收益。 */
export function ProductionOverview({ connectionClient, connectionError, refreshToken = 0, onUpdate }: {
  connectionClient?: ApiClient; refreshToken?: number; onUpdate: (target: string) => void; connectionError?: string;
}) {
  const [charts, setCharts] = useState<typeof import("./OverviewCharts")>();
  useEffect(() => {
    let live = true;
    void import("./OverviewCharts").then(module => { if (live) setCharts(module); }, () => {});
    return () => { live = false; };
  }, []);
  const {theme, notes} = useDisplay();
  const [selected, select] = useState<Metric>(OVERVIEW_INDICES[0].id);
  const [observation, setObservation] = useState("60");
  const [range, setRange] = useState<ChartWindow>({ preset: "12" });
  const [navigating, setNavigating] = useState(false);
  const [frequency, setFrequency] = useState<Frequency>("daily");
  const [maPeriods, setMaPeriods] = useState<number[]>(DEFAULT_MA);
  const [activity, setActivity] = useState<ActivityField>("amount");
  const [activityMA, setActivityMA] = useState({ amount: DEFAULT_MA, volume: DEFAULT_MA, market: DEFAULT_MA });
  const market = selected === "three-market", maKey = market ? "market" : activity;
  const selectedActivityMA = activityMA[maKey];
  const stored = useStoredOverview({ connection: connectionClient, refreshToken, selected, range, frequency,
    ma: maPeriods, field: activity, activityMA: selectedActivityMA });
  const update = useOverviewUpdate(stored.priceClient, stored.reload);
  const { rows, detail } = stored;
  const snapshot = market ? undefined : rows[selected]?.snapshot;
  const price = !market && detail.price?.snapshot_id === snapshot?.snapshot_id ? detail.price : undefined;
  const quantity = market || detail.activity?.price_snapshot_id === snapshot?.snapshot_id ? detail.activity : undefined;
  const definition = OVERVIEW_INDICES.find(item => item.id === selected);
  const name = definition?.name ?? "全市场总成交额";
  const field = market ? "amount" : activity, unit = market ? "日" : FREQUENCY_LABELS[frequency];
  const day = market ? stored.market?.source_coverage.end : snapshot?.source_coverage.end;
  const time = market ? quantity?.sources.map(item => item.completed_at).sort().at(-1) : snapshot?.observed_at;
  const provider = [...new Set((market ? quantity : snapshot)?.sources.map(s => sourceLabel(s.source)))].join(" / ");
  const label = windows.find(([value]) => value === observation)![1];
  const comparison = observation === "1y" ? "year_1" : `day_${observation}` as "day_5" | "day_20" | "day_60";
  const graph = stored.market?.series.rows ?? [];
  const last = graph.at(-1);
  let start = 0;
  if (observation === "1y" && last) {
    const cutoff = monthsBefore(last.end, 12);
    while (start + 1 < graph.length && graph[start + 1].end <= cutoff) start++;
  } else if (last) start = Math.max(0, graph.length - Number(observation) - 1);

  function metric(id: Metric, title: string, code: string, value: string, daily: string | null | undefined,
    performance: string | null | undefined, points: (number | null)[]) {
    const single = changeText(daily), period = changeText(performance), total = id === "three-market";
    return <tr key={id} data-as-of={id === "three-market" ? stored.market?.source_coverage.end : rows[id]?.snapshot?.source_coverage.end}
      data-stale={id !== "three-market" && rows[id]?.stale || undefined} className={selected === id ? "selected" : ""} onClick={() => select(id)}>
      <td><button className="metric-select" aria-pressed={selected === id}>{title}<small>{code}</small></button></td>
      <td className="numeric metric-value">{value}</td>
      <td className={"numeric metric-change " + single.color}>{single.text}{total && <small className="cell-note">较前日成交额</small>}</td>
      <td className={"numeric metric-change " + period.color}>{period.text}{total && <small className="cell-note">较{label}均额</small>}</td>
      <td><Sparkline values={points} color={total ? "bar" : period.color} label={label + (total ? "成交额走势" : "收盘价走势")}/></td>
    </tr>;
  }

  return <>
    <header className="page-heading">
      <div><h1>行情总览</h1><p className="subtitle">数据截至 <time id="as-of">{day ?? "—"}</time> 收盘 <span aria-hidden="true">·</span> A 股市场</p></div>
      <div className="update"><p className="update-time">数据更新时间（北京时间）<br/>
        <time id="updated-at">{time && Number.isFinite(Date.parse(time)) ? timestamp.format(new Date(time)) : "—"}</time></p>
        <button className="outline-button" id="update-button" disabled={!stored.priceClient} aria-expanded={update.visible}
          onClick={update.enabled ? update.open : () => onUpdate(market ? "activity:" + LEGACY_MARKET : "price:" + selected)}>
          <RefreshIcon/>更新数据</button>
      </div>
    </header>
    {update.panel}
    <section data-module="market-overview.01" aria-labelledby="summary-title">
      <div className="section-line"><div className="section-label"><span className="module-number">01</span><span id="summary-title">市场概况</span></div>
        <div className="window-control"><span id="observation-label">观察窗口</span>
          <div className="segmented" id="observation-window" role="group" aria-labelledby="observation-label">
            {windows.map(([value, title]) => <button data-window={value} key={value} aria-pressed={observation === value} onClick={() => setObservation(value)}>{title}</button>)}
          </div>
        </div>
      </div>
      <table className="metric-table"><caption className="sr-only">选择指标查看详情</caption>
        <thead><tr><th>指标 / 代码</th><th>收盘 / 成交额</th><th>较前一日</th><th>{label}涨跌</th><th>{label}走势</th></tr></thead>
        <tbody id="metric-rows">{OVERVIEW_INDICES.map(item => {
          const current = rows[item.id], quote = current?.snapshot;
          return metric(item.id, item.name, item.code, quote ? priceText(quote.summary.close, true) : "—", quote?.summary.daily_change_pct,
            current?.performance?.[comparison]?.value, quote?.bars.length ? trendBars(quote.bars, observation).map(point => Number(point.close)) : []);
        })}
        {metric("three-market", "全市场总成交额", "沪 · 深 · 北 / A 股", amountText(last?.total.value), last?.change_pct.value,
          stored.market?.comparisons?.[comparison]?.comparison.value, graph.slice(start).map(row => activityPlotValue(row.total.value, "amount")))}</tbody>
      </table>
      <p className="table-foot">点击指标查看下方详情 <span aria-hidden="true">·</span> 成交额行的区间比较为「较观察窗口均额变化」</p>
      {notes && <aside className="data-notes"><h3>指标列表</h3><dl>
        <dt>数据</dt><dd>四个指数的日线收盘价和沪深北三市 A 股股票成交额合计。按当时已开市的交易所合计，缺项留空。</dd>
        <dt>公式</dt><dd>指数比较当前收盘和窗口起点的收盘。成交额比较当日金额和前一窗口的平均值，均值不含当日。</dd>
      </dl></aside>}
    </section>
    <section className="chart-section" id="detail-section" aria-busy={navigating || stored.busy || !charts || (!connectionClient && !connectionError)}
      data-state={!connectionClient ? (connectionError ? "offline" : "connecting") : stored.priceClient ? "connected" : stored.busy ? "checking" : "unavailable"}
      data-module={market ? "market-overview.03" : "market-overview.02"} aria-labelledby="detail-title">
      <header className="chart-heading">
        <div className="chart-title"><span className="module-number">{market ? "03" : "02"}</span>
          <h2 id="detail-title">{name}</h2><code>{definition?.code ?? "沪深北合计"}</code></div>
        {!market && <div className="segmented" id="period-control" role="group" aria-label="K 线周期">
          {FREQUENCIES.map(value => <button key={value} aria-pressed={frequency === value} onClick={() => setFrequency(value)}>{FREQUENCY_LABELS[value]} K</button>)}
        </div>}
      </header>
      <div className="chart-controls"><div className="range-group" id="range-control" role="group" aria-label="图表显示范围">
        <span className="control-caption">显示范围</span>
        {ranges.map(([value, title]) => <button key={value} aria-pressed={range.preset === value} onClick={() => setRange({ preset: value })}>{title}</button>)}
      </div>
      <div className="ma-toolbar-actions">
        {!market && <label className="ma-subchart">副图<select aria-label="指数K线副图" value={activity} onChange={event => setActivity(event.target.value as ActivityField)}>
          <option value="amount">成交额</option><option value="volume">成交量 VOL</option></select></label>}
        <div id="overview-ma-settings"><AverageSettings unit={unit} groups={[
          ...(!market ? [{ label: "价格", selected: maPeriods, toggle: (p: number) => setMaPeriods(old => toggled(old, p)),
            enabled: (p: number) => !!price?.series.ma_availability.some(a => a.period === p && a.available) }] : []),
          { label: field === "amount" ? "成交额" : "成交量 VOL", selected: selectedActivityMA,
            toggle: p => setActivityMA(prev => ({ ...prev, [maKey]: toggled(prev[maKey], p) })),
            enabled: p => !!quantity?.series.ma_availability.some(a => a.period === p && a.available) }
        ]}/></div>
      </div></div>
      {charts ? <charts.OverviewChart key={selected} name={name} unit={unit} field={field} market={market}
        price={price} activity={quantity} theme={theme} onNavigating={setNavigating} onRange={setRange}
        ma={maPeriods} activityMA={selectedActivityMA}/> : <div className="ma-chart-frame"><div className="chart-host"/></div>}
      {notes && <aside className="data-notes"><h3>{name}</h3><p>均线按所选日、周或月计算。均线不足时留空，行情来自当前取得的历史版本。</p>
        {snapshot && <p>价格快照 {snapshot.snapshot_id} · 观察 {snapshot.observation_id}</p>}
        {quantity && <ActivityDetails id={market ? LEGACY_MARKET : selected} descriptor={stored.descriptor} view={quantity}/>}
      </aside>}
    </section>
    <footer className="page-footer"><span>数据来源　{provider || "—"}</span><a href="/third-party-licenses.txt" target="_blank" rel="noreferrer">THE WOLF / MARKET RESEARCH</a></footer>
  </>;
}
