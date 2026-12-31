import { memo } from "react";
import type { Model } from "./client";
import { num } from "./shared";
import {
  amount, flow, indices, pctLabel, percent, slotNames, slots, tone,
  type Dates, type Pct,
} from "./overviewView";

function Sparkline({values, change}: {values: number[]; change: number | null}) {
  if (values.length < 2) return null;
  const min = Math.min(...values), span = Math.max(...values) - min || 1;
  const points = values.map((v, i) => {
    const x = i / (values.length - 1) * 74 + 2, y = 20 - (v - min) / span * 17;
    return x.toFixed(1) + "," + y.toFixed(1);
  });
  return <svg className={"idx-spark " + tone(change)} viewBox="0 0 78 22" aria-hidden="true">
    <polyline points={points.join(" ")} stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" fill="none"/>
  </svg>;
}

/** 仅可见区间的迷你图和涨幅在浏览器切片。最新收盘、日涨跌与两个锚点不随视口漂移。 */
export const IndexCards = memo(function IndexCards({data, anchors, sid, choose, start, end, label}: Dates & {
  data: Model["Market"]; anchors: Model["Anchors"]; sid: string; choose: (id: string) => void; label: string;
}) {
  return <section aria-label="四指数横向定位" className="idx-cards" id="index-cards">
    {Object.entries(indices).map(([code, name]) => {
      const chart = data.indices[code];
      const daily = chart.daily_closes ?? chart.bars;
      const latest = daily.at(-1);
      const values = daily.filter(b => b.date >= start && b.date <= end).map(b => Number(b.close));
      const change = values.length >= 2 && values[0] > 0 ? (values[values.length - 1] - values[0]) * 100 / values[0] : null;
      const anchor = anchors.items[code];
      return <button key={code} className={"idx-card" + (sid === code ? " selected" : "")}
        data-code={code} aria-pressed={sid === code} onClick={() => choose(code)}>
        <span className="idx-card-top">
          <span className="idx-name-block"><span className="idx-name">{name}</span><span className="idx-code numeric">{code}</span>
            {chart.latest_date && data.as_of && chart.latest_date !== data.as_of &&
              <span className="idx-date numeric" title={`截至 ${chart.latest_date} 收盘`}>{chart.latest_date.slice(5)}</span>}
          </span>
          <Sparkline values={values} change={change}/>
        </span>
        <span className="idx-card-mid">
          <strong className="idx-close numeric">{num(latest?.close)}</strong>
          <span className={"idx-chg numeric " + tone(chart.day_change_pct)}>{percent(chart.day_change_pct)}</span>
          <span className="idx-win-chg numeric" title={start && `与主图同期：${start} 至 ${end}`}>
            {change != null && label + " "}<b className={tone(change)}>{percent(change)}</b>
          </span>
        </span>
        <span className="idx-card-anchors numeric">{slots.map(slot => {
          const date = anchor[`${slot}_date`], value = anchor[`${slot}_return_pct`];
          const title = !date ? "未设置" : anchor[`${slot}_close`] == null ? "该日期无有效收盘价" : date;
          return <span key={slot} title={title}>距{slotNames[slot]} <b className={tone(value)}>{percent(value)}</b></span>;
        })}</span>
      </button>;
    })}
  </section>;
});

const modes = [["1y", "1年"], ["3y", "3年"], ["anchor", "自起点"], ["custom", "自选"]] as const;

export function PercentileCard({pct, mode, custom, bounds, hasStart, change, apply}: {
  pct: Pct; mode: Pct["effective_mode"]; custom: Dates; bounds: Dates; hasStart: boolean;
  change: (mode: Pct["effective_mode"]) => void; apply: (dates: Dates) => void;
}) {
  const rank = pct.percentile == null ? null : Number(pct.percentile);
  const position = (rank ?? 0) + "%";
  const high = rank != null && rank >= 80, low = rank != null && rank <= 20;
  const tag = high ? "放量高位 ≥80%" : low ? "缩量低位 ≤20%" : "常态 20%–80%";
  return <section className="rail-card" aria-labelledby="pct-title">
    <div className="rail-head">
      <div className="pct-heading">
        <h2 className="rail-title" id="pct-title">全市场成交额分位</h2>
        <span className="rail-sub" id="pct-asof-tag">{pct.as_of ? pct.as_of + " 收盘" : "—"}</span>
      </div>
      <div className="rail-seg" id="pct-mode" role="group" aria-label="成交额分位统计区间">
        {modes.map(([id, label]) => <button key={id} data-pct={id} disabled={id === "anchor" && !hasStart}
          aria-pressed={mode === id} onClick={() => change(id)}>{label}</button>)}
      </div>
    </div>
    {mode === "custom" && <form key={custom.start + custom.end} className="pct-custom-bar" id="pct-custom-bar" noValidate onSubmit={e => {
      e.preventDefault();
      const values = new FormData(e.currentTarget);
      apply({start: String(values.get("start")), end: String(values.get("end"))});
    }}>
      <input type="date" id="pct-start" name="start" aria-label="分位起始日期" min={bounds.start} max={bounds.end} defaultValue={custom.start}/>
      <span>—</span>
      <input type="date" id="pct-end" name="end" aria-label="分位结束日期" min={bounds.start} max={bounds.end} defaultValue={custom.end}/>
      <button className="rail-mini-btn" id="pct-apply">应用</button>
    </form>}
    <div className="pct-hero">
      <div title={pct.as_of ?? undefined}>
        <strong className="pct-value numeric" id="pct-value">{rank == null ? "—" : rank.toFixed(1) + "%"}</strong>
        <span className="pct-unit" id="pct-range-short">{pctLabel(pct)}</span>
      </div>
      <span className={"pct-tag" + (high ? " pct-tag-high" : low ? " pct-tag-low" : "")}
        id="pct-tag">{rank == null ? "无完整样本" : tag}</span>
    </div>
    <div className="pct-track-wrap" aria-hidden="true">
      <div className="pct-track">
        <div className="pct-fill" style={{width: position}}/>
        {[20, 50, 80].map(p => <span key={p} className="pct-tick" style={{left: p + "%"}}/>)}
        <div className="pct-marker" style={{left: position}}/>
      </div>
      <div className="pct-scale numeric"><span>0% 缩量</span><span>20%</span><span>50%</span><span>80%</span><span>100% 天量</span></div>
    </div>
    <dl className="pct-mini-grid">
      <div><dt>当日 / 较20日均</dt><dd className="numeric"><b id="pct-today">{amount(pct.today_yuan)}</b>
        <span id="pct-ratio20">{pct.ratio_20d == null ? "—" : num(pct.ratio_20d) + "x"}</span></dd></div>
      <div><dt>区间均额 / 样本</dt><dd className="numeric"><b id="pct-avg">{amount(pct.avg_yuan)}</b>
        <span id="pct-window-days">{pct.sample_days ? pct.sample_days + "日" : "—"}</span></dd></div>
      <div><dt>最高 · 80%线 <span id="pct-p80">{amount(pct.p80_yuan)}</span></dt><dd className="numeric">
        <b>{amount(pct.max_yuan)}</b><span>{pct.max_date?.slice(2) ?? "—"}</span></dd></div>
      <div><dt>最低 · 20%线 <span id="pct-p20">{amount(pct.p20_yuan)}</span></dt><dd className="numeric">
        <b>{amount(pct.min_yuan)}</b><span>{pct.min_date?.slice(2) ?? "—"}</span></dd></div>
    </dl>
  </section>;
}

function Net({id, label, value, total}: {id: string; label: string; value: string | null; total?: Model["Total"]}) {
  return <div className="nt-box" title={total && `有效 ${total.valid_days}/${total.target_days} 日`}>
    <span>{label}</span>
    <strong id={id} className={"numeric " + tone(value)}>{value == null ? "—" : <>{flow(value, "")}<small>亿</small></>}</strong>
  </div>;
}

export const NationalCard = memo(function NationalCard({team, openFlows}: {team: Model["NationalTeam"]; openFlows: () => void}) {
  const count = team.member_count;
  const rows = team.members.slice(0, 4).map(m => ({
    code: m.sid.slice(0, 6), label: m.tracking_index, title: m.name + " · " + m.status, value: m.flow_yuan,
  }));
  if (count > 4) rows.push({code: "", label: `其余 ${count - 4} 只合计`, title: "", value: team.other_yuan});
  const max = Math.max(1e8, ...rows.map(r => Math.abs(Number(r.value))));
  return <section className="rail-card rail-card-grow" aria-labelledby="nt-title">
    <div className="rail-head">
      <h2 className="rail-title" id="nt-title">国家队动向 <span className="rail-sub" id="nt-asof-tag">
        {team.as_of ? team.as_of + " 收盘" : "—"}</span></h2>
      <a className="rail-link" href="/?page=fund-flows" onClick={e => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
        e.preventDefault(); openFlows();
      }}>大资金明细 ↗</a>
    </div>
    <div className="nt-strip">
      <Net id="nt-day" label="当日净申赎" value={team.day_yuan}/>
      {[5, 20].map(n => <Net key={n} id={`nt-${n}d`} label={`近 ${n} 日`}
        value={team.totals[n].amount_yuan} total={team.totals[n]}/>)}
    </div>
    <div className="nt-members">
      <div className="nt-member-head">
        <span title={team.pool_name}>{count > 4 ? `当日绝对变动前 4 只（共 ${count} 只）` : `${count} 只 ETF 当日拆解`}</span>
        <span>净赎回 ← 0 → 净申购</span>
      </div>
      <div id="nt-member-rows">{rows.map(r =>
        <div className="nt-member-row" key={r.code}>
          <span className="nt-m-name" title={r.title}>{r.label}<small className="numeric">{r.code}</small></span>
          <span className="nt-m-track"><i className="nt-m-mid"/>
            {r.value != null && Number(r.value) !== 0 && <i className={"nt-m-bar " + tone(r.value)}
              style={{width: Math.abs(Number(r.value)) / max * 48 + "%"}}/>}
          </span>
          <span className={"nt-m-val numeric " + tone(r.value)}>{flow(r.value)}</span>
        </div>)}</div>
    </div>
    <div className="nt-foot-note">
      <span>有效 <strong className="numeric" id="nt-valid">{team.valid_count}/{count} 只</strong></span>
      <span>份额×净值估算，非实际披露买卖</span>
    </div>
  </section>;
});
