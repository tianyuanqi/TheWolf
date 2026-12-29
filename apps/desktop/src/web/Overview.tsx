import { useEffect, useMemo, useState } from "react";
import { RefreshIcon, useDisplay } from "../Workspace";
import { api, message, useRead, type Model, type Period } from "./client";
import { Periods } from "./Charts";
import { useJobs } from "./Jobs";
import { Notes, ReadState, Sources } from "./shared";
import { IndexCards, NationalCard, PercentileCard } from "./OverviewCards";
import { OverviewChart } from "./OverviewChart";
import {
  AnchorControls, AverageControls, RangeControls, Readout, useToolbar, type Averages, type Save,
} from "./OverviewControls";
import {
  chartRows, datesFor, indices, monthsBefore, periods, visibleBars,
  type Dates, type Layer, type Pct, type Range,
} from "./overviewView";
import "./overview.css";

type Mode = Pct["effective_mode"];
const invalidDates = "起始日期不能晚于结束日期";

export default function Overview({openFlows}: {openFlows: () => void}) {
  const {revision, sending, run, notify: warn} = useJobs();
  const {navToggle, notesToggle, jobPill, themeToggle} = useDisplay();
  const [period, setPeriod] = useState<Period>("day");
  const [sid, setSid] = useState("000001.SH");
  const [mode, setMode] = useState<Mode>("1y");
  const [custom, setCustom] = useState<Dates>();
  const [saved, setSaved] = useState<Model["Anchors"]>();
  const [pending, setPending] = useState<Model["AnchorInput"]>();
  const selected = mode === "custom" && custom;
  const result = useRead("/api/overview", revision, undefined, {
    period, pct_mode: mode === "custom" && !custom ? "1y" : mode,
    pct_anchor_sid: mode === "anchor" ? sid : null,
    pct_start: selected ? selected.start : null, pct_end: selected ? selected.end : null,
  }, {keepPrevious: true});
  const data = result.data;
  const current = saved ?? data?.anchors;
  const anchors = pending && current ? {...current, sync: pending.sync} : current;
  const end = data?.turnover_percentile.as_of ?? data?.as_of ?? "";
  const dates = custom ?? {start: end && monthsBefore(end, 12), end};
  // 滞后指数补齐时页头日期和取数时间都可能不变，仍须采用新快照重算的收益。
  const indexDates = data && Object.values(data.indices).map(chart => chart.latest_date).join();
  useEffect(() => { setSaved(undefined); }, [data?.updated_at, indexDates]);
  useEffect(() => {
    if (result.query?.pct_mode === "anchor" && result.query.pct_anchor_sid === sid
        && data?.turnover_percentile.effective_mode === "1y") setMode("1y");
  }, [data, sid, result.query]);

  async function save(body: Model["AnchorInput"]) {
    setPending(body);
    try {
      const next = await api.anchors(body);
      setSaved(next);
      if (body.slot === "low" && mode === "anchor") {
        if (!next.items[sid].low_date) setMode("1y");
        else result.reload();
      }
    } catch (error) {
      warn(message(error));
    } finally {
      setPending(undefined);
    }
  }

  function choose(code: string) {
    if (mode === "anchor" && !anchors?.items[code].low_date) setMode("1y");
    setSid(code);
  }

  return <>
    <header className="ov-header">
      <div className="ov-header-left">{navToggle}<h1>行情总览</h1>
        <span className="ov-meta">截至 <time id="as-of">{data?.as_of ?? "—"}</time> 收盘
          {data?.updated_at && <> · 更新 <time id="updated-at">{data.updated_at.slice(5, 16).replace("T", " ")}</time></>}
        </span>
      </div>
      <div className="ov-header-right top-actions">{notesToggle}{jobPill}
        <button className="outline-button" id="update-button" disabled={sending || !data}
          onClick={() => run(api.overview)}><RefreshIcon/>{data?.as_of ? "更新数据" : "下载数据"}</button>
        {themeToggle}
      </div>
    </header>
    <ReadState result={result}/>
    {data && anchors && <Cockpit data={data} sid={sid} choose={choose} anchors={anchors} save={save} saving={!!pending}
      period={result.query?.period ?? "day"} setPeriod={setPeriod} warn={warn}>
      <PercentileCard pct={data.turnover_percentile} mode={mode} hasStart={!!anchors.items[sid].low_date} custom={dates}
        bounds={{start: data.turnover[0]?.date ?? "", end}}
        change={next => {
          if (next === "custom" && dates.end) setCustom(dates);
          setMode(next);
        }}
        apply={range => {
          if (!range.start || !range.end || range.start > range.end) warn(invalidDates);
          else setCustom(range);
        }}/>
      <NationalCard team={data.national_team} openFlows={openFlows}/>
    </Cockpit>}
  </>;
}

type CockpitProps = {
  data: Model["Market"]; sid: string; choose: (sid: string) => void; anchors: Model["Anchors"];
  save: Save; saving: boolean; period: Period; setPeriod: (period: Period) => void;
  warn: (text: string) => void; children: React.ReactNode;
};

function Cockpit({data, sid, choose, anchors, save, saving, period, setPeriod, warn, children}: CockpitProps) {
  const {notes} = useDisplay();
  const [range, setRange] = useState<Range>(12);
  const [layer, setLayer] = useState<Layer>("market-amount");
  const [showTeam, setShowTeam] = useState(true);
  const [pin, setPin] = useState<string>();
  const [hover, setHover] = useState<number | null>(null);
  const [chosen, setChosen] = useState<Averages>({price: [5, 10, 20, 30, 250], mid: [5, 10]});
  const bars = data.indices[sid].bars;
  const rows = useMemo(() => chartRows(data, bars, layer), [data, bars, layer]);
  const available = useMemo(() => ({
    price: periods.filter(n => rows.some(r => r.bar.averages[n] != null)),
    mid: periods.filter(n => rows.some(r => r.averages?.[n] != null)),
  }), [rows]);
  const ma = useMemo(() => ({
    price: available.price.filter(n => chosen.price.includes(n)),
    mid: available.mid.filter(n => chosen.mid.includes(n)),
  }), [available, chosen]);
  const view = useMemo(() => visibleBars(bars, range) ?? {first: 0, last: bars.length - 1}, [bars, range]);
  const dates = datesFor(bars, view);
  const all = datesFor(bars, {first: 0, last: bars.length - 1});
  const preset = typeof range === "number" ? range : null;
  const pinIndex = pin ? bars.findIndex(b => b.from_date <= pin && pin <= b.date) : -1;
  const pinned = pinIndex < 0 ? undefined : bars[pinIndex].date;
  const cursor = pinned ? pinIndex : hover ?? view.last;
  const evidence = notes && rows[cursor] ? [
    ...rows[cursor].bar.inputs,
    ...Object.values(data.turnover.find(d => d.date === rows[cursor].bar.date)?.inputs ?? {}),
  ] : [];
  const volume = layer === "index-volume";
  useToolbar();
  useEffect(() => { setHover(null); }, [bars, view]);
  useEffect(() => {
    function keydown(e: KeyboardEvent) {
      if (e.target instanceof Element && e.target.closest("dialog")) return;
      if (e.key === "Escape") {
        const panel = document.querySelector<HTMLDetailsElement>(".cockpit-toolbar details[open]");
        if (panel) panel.open = false;
        setPin(undefined);
        setHover(null);
      }
      if (!pinned || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      if (e.target instanceof HTMLElement && e.target.closest("input, select")) return;
      e.preventDefault();
      const index = Math.max(view.first, Math.min(view.last, pinIndex + (e.key === "ArrowRight" ? 1 : -1)));
      setPin(bars[index].date);
    }
    document.addEventListener("keydown", keydown);
    return () => document.removeEventListener("keydown", keydown);
  }, [bars, pinned, pinIndex, view]);

  function apply(next: Dates) {
    if (next.start > next.end) warn(invalidDates);
    else if (!next.start || !next.end || !visibleBars(bars, next)) warn("所选区间暂无数据");
    else {
      setRange(next);
      return true;
    }
    return false;
  }

  return <>
    <IndexCards data={data} sid={sid} choose={choose} anchors={anchors} {...dates}
      label={preset ? (preset === 12 ? "1年" : preset + "月") : "区间"}/>
    <div className="cockpit">
      <section className="cockpit-chart-card" id="detail-section" aria-labelledby="detail-title">
        <div className="cockpit-toolbar">
          <div className="cockpit-toolbar-left">
            <div className="cockpit-title"><h2 id="detail-title">{indices[sid]}</h2><code>{sid}</code></div>
            <Periods period={period} change={setPeriod}/>
            <RangeControls preset={preset} dates={dates} all={all} apply={apply} choose={setRange}/>
          </div>
          <div className="cockpit-toolbar-right">
            <select className="cockpit-select" id="mid-layer" aria-label="成交副图指标" value={layer}
              onChange={e => setLayer(e.target.value as Layer)}>
              <option value="market-amount">全市场成交额</option>
              <option value="index-amount">本指数成交额</option>
              <option value="index-volume">本指数成交量</option>
            </select>
            <AnchorControls sid={sid} anchors={anchors} save={save} saving={saving}/>
            <AverageControls period={period} volume={volume} chosen={chosen} available={available} change={setChosen}/>
            <label className="nt-subchart-toggle"><input type="checkbox" id="nt-subchart-toggle" checked={showTeam}
              onChange={e => setShowTeam(e.target.checked)}/>国家队</label>
          </div>
        </div>
        <Readout row={rows[cursor]} pinned={!!pinned} saving={saving} ma={ma} period={period} volume={volume}
          setAnchor={slot => save({sid, slot, date: pinned, sync: anchors.sync})}
          unlock={() => {setPin(undefined); setHover(null);}}/>
        <OverviewChart name={indices[sid]} rows={rows} period={period} view={view} layer={layer} ma={ma}
          teamSize={data.national_team.enabled_count} showTeam={showTeam} pct={data.turnover_percentile}
          anchors={anchors.items[sid]} pinned={pinned} hover={setHover}
          pin={date => {setPin(pinned === date ? undefined : date); setHover(null);}}
          zoom={next => setRange(datesFor(bars, next))}/>
        {bars.length > 0 && <div className="ov-chart-foot">
          <span id="chart-foot-hint">单击图中任意交易日可锁定读数并一键设为起点/高点 · ← → 微调 · 触控板双指捏合/左右滑或底部滑条调区间</span>
          <span className="numeric" id="chart-window-span">当前同期窗口：{dates.start} 至 {dates.end}</span>
        </div>}
      </section>
      <aside className="cockpit-rail" aria-label="最新收盘市场温度与国家队动向">{children}</aside>
    </div>
    <Notes>
      <h3>行情总览 · 数据与交互说明</h3>
      <dl>
        <dt>统一区间与均线</dt><dd>四张指数卡的迷你走势和区间涨跌幅跟随主图。均线含当前周期，价格取收盘点位，量额按周期合计，缺数后重新累计。</dd>
        <dt>单击锁定与稳态右栏</dt><dd>单击锁定，← → 微调，再次单击或按 Esc 解锁。右栏不随光标改变。周、月 K 锁定该周期最后一个已收盘交易日。</dd>
        <dt>图上锚点</dt><dd>以所选日的不复权收盘价为基准计算涨跌幅。无有效收盘价时留空。开启同步后，增改和清除都应用到四条指数。</dd>
        <dt>全市场成交额</dt><dd>沪深北 A 股成交额按日合计，北交所开市前只计沪深。分位为不高于区间最后完整日成交额的样本占比。缺报日不入样本，较 20 日均不含当日。日 K 至少有 5 个有效样本时显示 80% 和 20% 线。</dd>
        <dt>国家队动向</dt><dd>观察池当日有效成员的可比份额差乘以同日人民币净值后相加。折算未核实或缺值的成员不计入。近 5 日、近 20 日和周月柱仅在每天都齐全时显示。</dd>
      </dl>
    </Notes>
    {evidence.length > 0 && <Sources items={evidence}/>}
  </>;
}
