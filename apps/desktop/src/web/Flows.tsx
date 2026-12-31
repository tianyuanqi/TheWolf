import { useEffect, useMemo, useState } from "react";
import { RefreshIcon, useDisplay } from "../Workspace";
import { api, useRead, type Model } from "./client";
import { useJobs } from "./Jobs";
import { Notes, ReadState, num, unit } from "./shared";
import { percent, tone, type Range } from "./overviewView";
import { amount, conversion, money, rowAt, shares, span, windowFor, type Day, type Member } from "./flowsView";
import { FlowsChart } from "./FlowsChart";
import { FlowsMemberRail } from "./FlowsMemberRail";
import { FlowsEventsRail } from "./FlowsEventsRail";
import { FlowsPoolDialog } from "./FlowsPoolDialog";
import "./overview.css";
import "./flows.css";

type OpenEtf = (item: Model["Security"]) => void;

export default function Flows({openEtf, initialPoolId}: {openEtf: OpenEtf; initialPoolId?: number}) {
  const {navToggle, notesToggle, themeToggle, jobPill} = useDisplay();
  const {revision, sending, run} = useJobs();
  const [poolId, setPoolId] = useState<number | undefined>(initialPoolId);
  useEffect(() => {
    if (initialPoolId != null) setPoolId(initialPoolId);
  }, [initialPoolId]);
  const [manage, setManage] = useState(false);
  const [sid, setSid] = useState<string>();
  const result = useRead("/api/flows", revision, undefined, {pool_id: poolId}, {keepPrevious: true});
  const data = result.data;
  const active = data?.pools.find(p => p.pool_id === data.active_pool_id);
  const cached = data?.members.filter(m => m.cached).length ?? 0;
  const label = !cached ? "下载数据" : cached < (data?.members.length ?? 0) ? "补齐数据" : "更新数据";
  const disabled = !active?.members.length || sending || (poolId != null && poolId !== active.pool_id);
  function changePool(id: number) {
    setPoolId(id);
    if (id !== active?.pool_id) setSid(undefined);
  }

  return <>
    <header className="ff-header">
      <div className="ff-header-left">{navToggle}<h1>大资金动向</h1>
        <div className="ff-pool-bar">
          <select className="ff-pool-select" id="pool-select" aria-label="切换观察池" value={poolId ?? active?.pool_id ?? ""}
            title={active?.name} onChange={e => changePool(Number(e.target.value))}>
            {data?.pools.map(p => <option key={p.pool_id} value={p.pool_id}>{p.name} ({p.members.length}只)</option>)}
          </select>
          {active?.is_home && <span className="ff-home-pill" title="行情总览的国家队动向绑定此观察池">首页绑定</span>}
          <button className="outline-button" disabled={!active} onClick={() => setManage(true)}>管理池子</button>
        </div>
        <span className="ov-meta">截至 <time id="as-of">{data?.as_of ?? "—"}</time> 收盘 · 更新 <time id="updated-at">
          {data?.updated_at?.slice(5, 16).replace("T", " ") ?? "—"}</time></span>
      </div>
      <div className="ff-header-right top-actions">
        {jobPill}{notesToggle}
        <button className="outline-button" disabled={disabled}
          onClick={() => active && run(() => api.poolReports(active.pool_id))}>加载报告</button>
        <button id="update-pool-btn" className="outline-button" disabled={disabled}
          onClick={() => active && run(() => api.flows(active.pool_id))}><RefreshIcon/>{label}</button>
        {themeToggle}
      </div>
    </header>
    <ReadState result={result}/>
    {data && <Workbench data={data} member={data.members.find(m => m.sid === sid)} select={setSid} openEtf={openEtf}/>}
    {manage && data && <FlowsPoolDialog data={data} close={id => {
      setManage(false);
      changePool(id);
      if (id === poolId) result.reload();
    }}/>}
  </>;
}

function Workbench({data, member, select, openEtf}: {
  data: Model["Flows"]; member?: Member; select: (sid?: string) => void; openEtf: OpenEtf;
}) {
  const {notify} = useJobs();
  const events = useRead("/api/market-events");
  const [range, setRange] = useState<Range>(12);
  const [pinned, pin] = useState<string>();
  const [detail, setDetail] = useState<string>();
  const dates = useMemo(() => data.daily.map(d => d.date), [data.daily]);
  const view = windowFor(dates, range) ?? {first: 0, last: dates.length - 1};
  const visible = span(dates, view);
  const current = data.daily.find(d => d.date === data.as_of);

  // 切池或切单只时保留有对应日值的锁定日。图上主动定位到缺口仍然显示缺值。
  useEffect(() => {
    pin(date => {
      if (!date) return;
      const rows = member ? [member] : data.members;
      return rows.some(m => {
        const row = rowAt(m, date);
        return row && (row.close != null || row.shares != null || row.unit_nav != null || row.amount_yuan != null);
      }) ? date : undefined;
    });
  }, [member, data]);

  function locate(date: string | null) {
    const index = date ? dates.indexOf(date) : -1;
    if (index < 0 || !current || (member && !member.cached)) {
      notify("该日期超出当前图表范围");
      return;
    }
    if (index < view.first || index > view.last) {
      const width = view.last - view.first;
      const first = Math.min(dates.length - 1 - width, Math.max(0, index - Math.floor(width / 2)));
      setRange(span(dates, {first, last: first + width}));
    }
    pin(dates[index]);
  }

  return <>
    <div className="ff-workspace">
      <div className="ff-left-area">
        <Summary data={data} current={current} window={data.daily.slice(view.first, view.last + 1)}/>
        <div className="ff-core-split">
          <FlowsMemberRail data={data} current={current} selected={member?.sid} select={select}/>
          <FlowsChart {...{data, dates, view, visible, range, setRange, member, pinned, pin, locate}}
            events={events.data?.events} openDetail={date => {locate(date); setDetail(date);}}/>
        </div>
      </div>
      <FlowsEventsRail result={events} {...{visible, pinned, locate, detail, setDetail}} asOf={data.as_of}/>
    </div>
    <Audit data={data} pinned={pinned} selected={member?.sid} select={select} openEtf={openEtf}/>
    <Notes>
      <h3>大资金动向 · 数据口径与交互说明</h3>
      <dl>
        <dt>净申赎估算</dt><dd>可比份额差 = 当日份额 − 前一交易日份额 × 适用折算比例。净申赎估算 = 可比份额差 × 同日人民币单位净值。折算未核实、缺净值或前日份额时留空。无法直接区分机构与个人买卖。</dd>
        <dt>规模与排序</dt><dd>规模按日终份额 × 同日单位净值估算。历史序列按当前成员回算。单只累计注明有效日数，池累计要求窗口内全员全日有效，图区间累计从可见首日算到首个缺口前。</dd>
        <dt>活跃度与占比</dt><dd>池成交额占三市比重 = 有效成员成交额之和 ÷ 同日沪深北三市 A 股成交额。倍数与此前 20 个交易日的均值比较，缺市或样本不足时对应指标留空。</dd>
        <dt>机构持仓</dt><dd>中报、年报中的机构份额按报告口径归并联接基金，包含各类机构。展示已载成员最新机构占比的等权均值和范围，份额增减与同口径上期比较。</dd>
        <dt>政策大事记</dt><dd>所有观察池共用。列表保留发布日期，休市日记录标注到下个交易日。可在复盘时点亮 ★。</dd>
        <dt>图表手势</dt><dd>上下滚动页面，双指捏合或张开围绕指针缩放，左右滑动平移。也可在底部滑条上拖动或滚动。</dd>
      </dl>
    </Notes>
  </>;
}

function Spark({days}: {days: Day[]}) {
  const values = days.flatMap(d => d.share_of_market_pct == null ? [] : [Number(d.share_of_market_pct)]);
  if (values.length < 2) return null;
  const min = Math.min(...values), delta = Math.max(...values) - min || 1;
  const path = days.map((d, i) => {
    if (d.share_of_market_pct == null) return "";
    const command = days[i - 1]?.share_of_market_pct == null ? "M" : "L";
    return command + (i * 62 / (days.length - 1) + 2).toFixed(1) + "," + (16 - (Number(d.share_of_market_pct) - min) / delta * 13).toFixed(1);
  }).join(" ");
  return <svg className="ff-spark" viewBox="0 0 66 18" aria-hidden="true">
    <path d={path} stroke="var(--accent)" fill="none" strokeWidth="1.4" strokeLinejoin="round"/>
  </svg>;
}

function Summary({data, current: d, window}: {data: Model["Flows"]; current?: Day; window: Day[]}) {
  const {streak, pool_totals: totals, inst_summary: inst} = data.summary;
  let direction = "—";
  if (d?.valid_flow) {
    direction = d.up_count === d.valid_flow ? `${d.up_count}/${d.valid_flow} 净申购`
      : d.down_count === d.valid_flow ? `${d.down_count}/${d.valid_flow} 净赎回` : `${d.up_count}申购 / ${d.down_count}赎回`;
    if (streak) direction += " · 连续" + Math.abs(streak) + "日";
  }
  return <section className="ff-summary-strip" id="summary-strip" aria-label="观察池核心摘要">
    <div className="ff-sum-cell">
      <div className="ff-sum-head"><strong>当日净申赎估算</strong><span>有效 {d?.valid_flow ?? 0}/{data.members.length} 只</span></div>
      <div className="ff-sum-main">
        <strong className={"ff-sum-val numeric " + tone(d?.flow_yuan)}>{money(d?.flow_yuan)}</strong>
        <span className="ff-sum-tag numeric" title={direction}><b className={tone(d?.flow_yuan)}>{direction}</b></span>
      </div>
      <div className="ff-sum-sub numeric">{Object.values(totals).map(t =>
        <span key={t.target_days} title={`有效 ${t.valid_days}/${t.target_days} 日`}>{t.target_days}日 <b className={tone(t.amount_yuan)}>{money(t.amount_yuan, true)}</b></span>)}</div>
    </div>
    <div className="ff-sum-cell">
      <div className="ff-sum-head"><strong>池成交额 / 占三市比重</strong><Spark days={window}/></div>
      <div className="ff-sum-main">
        <strong className="ff-sum-val numeric">{amount(d?.amount_yuan)}</strong>
        <span className="ff-sum-tag numeric">占三市 <b>{unit(d?.share_of_market_pct, "%")}</b>
          {d?.share_ratio_20 != null && " (" + unit(d.share_ratio_20, "x") + ")"}</span>
      </div>
      <div className="ff-sum-sub numeric">
        <span>较20日均 <b>{unit(d?.amt_ratio_20, "x")}</b></span><span>全市场 <b>{amount(d?.market_yuan)}</b></span>
      </div>
    </div>
    <div className="ff-sum-cell">
      <div className="ff-sum-head"><strong>定期报告 · 机构占比</strong><span>{inst.period_label ?? "未加载"}</span></div>
      <div className="ff-sum-main">
        <strong className="ff-sum-val numeric">{unit(inst.avg_pct, "%", 1)}</strong>
        <span className="ff-sum-tag numeric">{inst.loaded ? unit(inst.min_pct, "%", 0) + "–" + unit(inst.max_pct, "%", 0) : "—"}</span>
      </div>
      <div className="ff-sum-sub numeric">
        <span>{inst.loaded ? <><b className="up">{inst.inc_count}增</b>/<b className="down">{inst.dec_count}减</b></> : "—"}</span>
        <span>已载 <b>{inst.loaded}/{inst.total}</b></span>
      </div>
    </div>
  </section>;
}

const columns = ["ETF / 跟踪指数", "基金规模", "收盘", "单位净值", "折溢价", "成交额 (较20日均)", "日终份额",
  "原始份额差", "可比份额差", "净申赎估算", "折算 / 状态", "操作"];
function Audit({data, pinned, selected, select, openEtf}: {
  data: Model["Flows"]; pinned?: string; selected?: string; select: (sid: string) => void; openEtf: OpenEtf;
}) {
  const date = pinned ?? data.as_of;
  const current = data.daily.find(d => d.date === date);
  const ordered = data.members.map(m => ({m, row: rowAt(m, date)})).sort((a, b) =>
    Number(b.row?.estimated_assets ?? -1) - Number(a.row?.estimated_assets ?? -1) || Number(b.m.cached) - Number(a.m.cached));
  return <details className="ff-audit-details" id="audit-details">
    <summary className="ff-audit-summary">
      <span className="ff-audit-summary-left"><span className="ff-caret" aria-hidden="true">▶</span>展开当日成员明细核对表
        <span className="ov-meta" id="audit-date-meta">{pinned ? "已锁定" : "最新收盘"} {date ?? "—"} · 12列原始字段与折算核验</span>
      </span>
      <span className="ov-meta" id="audit-summary-meta">{current ? <>池净申赎 <strong className={tone(current.flow_yuan)}>
        {money(current.flow_yuan)}</strong> · 有效 {current.valid_flow}/{current.total_count} 只</> : "—"}</span>
    </summary>
    <div className="ff-audit-body"><div className="ff-table-wrap">
      <table className="ff-audit-table numeric"><thead><tr>{columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
        <tbody id="audit-tbody">
          {!ordered.length && <tr><td colSpan={12}>—</td></tr>}
          {ordered.map(({m, row}) => {
            const status = row?.reason ?? conversion(row);
            return <tr key={m.sid} data-select-sid={m.sid} className={selected === m.sid ? "selected" : ""} onClick={() => select(m.sid)}>
              <td><div className="ff-audit-name"><strong>{m.name}</strong><small>{m.sid} · {m.tracking_index ?? "—"}</small></div></td>
              <td>{amount(row?.estimated_assets, true)}</td><td>{num(row?.close, 3)}</td><td>{num(row?.unit_nav, 4)}</td>
              <td className={tone(row?.premium_pct)}>{percent(row?.premium_pct)}</td>
              <td>{amount(row?.amount_yuan)} {row?.amount_yuan != null && <span className="ov-meta">({unit(row.amt_ratio_20, "x", 1)})</span>}</td>
              <td>{shares(row?.shares)}</td><td>{shares(row?.raw_difference, true)}</td><td>{shares(row?.comparable_difference, true)}</td>
              <td><strong className={tone(row?.flow_yuan)}>{money(row?.flow_yuan)}</strong></td>
              <td>{!m.cached ? "未下载" : status ? <span className="ff-conv-pill">{status}</span> : "—"}</td>
              <td><a href="/?page=stock-query" className="ff-row-link" onClick={e => {
                e.stopPropagation();
                e.preventDefault();
                openEtf({sid: m.sid, name: m.name, kind: "etf", pinyin: null, listed: null});
              }}>单只详情 ↗</a></td>
            </tr>;
          })}
        </tbody>
      </table>
    </div></div>
  </details>;
}
