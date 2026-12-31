import { useEffect, useRef, useState } from "react";
import { api, useRead, type Model, type Period } from "./client";
import { useJobs } from "./Jobs";
import { Notes, ReadState, useAction } from "./shared";
import { StockChart } from "./StockChart";
import {
  StockBusinessCard, StockDividendsCard, StockFinanceCard, StockPeersCard, StockValuationCard,
} from "./StockSections";
import { boardName, fmtLotsShort, fmtNum, fmtPct, fmtYi, toNum, tone } from "./lookupView";

const ANCHORS = [
  ["sec-overview", "走势概览"],
  ["sec-business", "经营分析"],
  ["sec-peers", "行业对比"],
  ["sec-finance", "财务趋势"],
  ["sec-val-div", "估值与股息"],
] as const;

export default function Stock({
  security, starred, favReady, onToggleFav, options, setOptions, onCachedChange, onJumpPeer,
}: {
  security: Model["Security"];
  starred: boolean;
  favReady: boolean;
  onToggleFav: () => void;
  options: Model["Options"];
  setOptions: (next: Model["Options"]) => void;
  onCachedChange?: (cached: boolean) => void;
  onJumpPeer: (peerSid: string, peerName: string, context: string) => void;
}) {
  const { sid } = security;
  const { revision, run, sending } = useJobs();
  const [period, setPeriod] = useState<Period>("day");
  const [focus, setFocus] = useState("");
  const [quarter, setQuarter] = useState(false);
  const [annual, setAnnual] = useState(false);
  const [activeAnchor, setActiveAnchor] = useState<string>(ANCHORS[0][0]);
  const [savingAnchor, setSavingAnchor] = useState(false);
  const [localAnchors, setLocalAnchors] = useState<Model["StockAnchors"] | null>(null);
  const anchorLockUntilRef = useRef(0);
  const { act, error: actionError } = useAction();

  const result = useRead("/api/stocks/{sid}", revision, sid,
    { period, focus: focus || null, quarter, annual }, { keepPrevious: true });
  const data = result.data;
  const loadedPeriod = (result.query?.period as Period | undefined) ?? period;
  const loadedQuarter = Boolean(result.query?.quarter);
  const loadedAnnual = Boolean(result.query?.annual);
  const financePending = Boolean(data && (loadedQuarter !== quarter || loadedAnnual !== annual));
  const hasAnyContent = Boolean(data && (
    data.cached
    || data.trends.length > 0
    || data.dividends.length > 0
    || Object.keys(data.supplements.business).length > 0
    || Boolean(data.supplements.industry)
    || Object.keys(data.supplements.peers).length > 0
  ));

  useEffect(() => {
    setLocalAnchors(null);
  }, [sid, data?.anchors]);

  useEffect(() => {
    if (data) onCachedChange?.(data.cached);
  }, [data?.cached, onCachedChange]);

  // 吸顶页内锚点滚动高亮：检查全部板块位置并在点击跳转期间锁住目标，避免并排或页尾板块抢高亮
  useEffect(() => {
    if (!hasAnyContent) return;
    let raf = 0;
    const sync = () => {
      raf = 0;
      if (Date.now() < anchorLockUntilRef.current) return;
      const items = ANCHORS
        .map(([id]) => ({ id: id as string, el: document.getElementById(id) }))
        .filter((x): x is { id: string; el: HTMLElement } => Boolean(x.el));
      if (!items.length) return;
      const cutoff = 92;
      let chosen = items[0].id;
      for (const { id, el } of items) {
        if (el.getBoundingClientRect().top <= cutoff) chosen = id;
      }
      setActiveAnchor(chosen);
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(sync); };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (raf) cancelAnimationFrame(raf);
    };
  }, [hasAnyContent, sid]);

  const anchors = localAnchors ?? data?.anchors ?? {};
  const m = data?.metrics;
  const shortIndustry = data?.supplements.industry?.split(" / ").at(-1) ?? data?.supplements.industry;

  async function saveAnchor(slot: "low" | "high", date: string | null) {
    setSavingAnchor(true);
    try {
      await act(async () => {
        const updated = await api.stockAnchors(sid, { slot, date });
        setLocalAnchors(updated);
      });
    } finally {
      setSavingAnchor(false);
    }
  }

  const yrPos = toNum(m?.year_position_pct);
  const hasAnyAnchor = Boolean(anchors.low_date || anchors.high_date);
  const hasLatest = Boolean(m?.latest_date);

  return (
    <>
      {actionError}
      {/* 顶部身份 + 6 格高频看盘指标带（组合 A） */}
      <div className="sq-identity-card">
        <div className="sq-id-head">
          <div className="sq-id-left">
            <h2>{data?.security.name ?? security.name}</h2>
            <span className="sq-id-code">{sid}</span>
            <span className="sq-pill">{boardName(sid)}</span>
            {shortIndustry && <span className="sq-pill" title={data?.supplements.industry ?? undefined}>{shortIndustry}</span>}
            <button type="button" className="sq-fav-btn" disabled={!favReady} aria-pressed={starred} onClick={onToggleFav}>
              <span aria-hidden="true">{starred ? "★ " : "☆ "}</span>{starred ? "取消自选" : "加入自选"}
            </button>
          </div>
          <div className="sq-id-right numeric">
            <span>上市 {(data?.security.listed ?? security.listed) ?? "—"}</span>
            {m?.latest_date && <span>· 截至 <time>{m.latest_date}</time> 收盘</span>}
          </div>
        </div>

        <div className="sq-kpi-strip numeric">
          {/* 1. 不复权收盘 + 振幅 + 日高低 */}
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>不复权收盘（元）</span>
              <span>{m?.amp_pct != null ? `振幅 ${toNum(m.amp_pct)?.toFixed(1)}%` : "—"}</span>
            </div>
            <div className="sq-kpi-main">
              <strong className={`sq-kpi-val hero ${hasLatest ? tone(m?.change_pct) : ""}`}>
                {hasLatest ? fmtNum(m?.close) : "—"}
              </strong>
              {hasLatest && m?.change_pct != null && (
                <span className={`sq-kpi-delta ${tone(m.change_pct)}`}>{fmtPct(m.change_pct)}</span>
              )}
            </div>
            <div className="sq-kpi-sub">
              {hasLatest ? <>高 <b>{fmtNum(m?.high)}</b> · 低 <b>{fmtNum(m?.low)}</b></> : (data?.cached ? "暂无有效收盘" : "尚未下载本地行情")}
            </div>
          </div>

          {/* 2. 总市值 + 流通占比 + 流通市值 */}
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>总市值</span>
              {m?.capital_confirmation
                ? <span className="sq-kpi-date-chip">{m.capital_confirmation === "事后公告确认" ? "事后确认" : m.capital_confirmation}</span>
                : m?.float_ratio_pct != null ? <span>流通 {toNum(m.float_ratio_pct)?.toFixed(0)}%</span> : null}
            </div>
            <div className="sq-kpi-main">
              <strong className="sq-kpi-val" title={m?.market_cap != null ? `${fmtNum(m.market_cap)} 元` : (m?.capital_reason ?? undefined)}>
                {hasLatest ? fmtYi(m?.market_cap) : "—"}
              </strong>
            </div>
            <div className="sq-kpi-sub">
              {hasLatest ? (m?.float_market_cap != null ? <>流通 <b>{fmtYi(m.float_market_cap)}</b></> : "缺流通股本 · 留空") : "—"}
            </div>
          </div>

          {/* 3. 当日成交额 + 20日均倍数 + 手数 */}
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>当日成交额</span>
              <span>{m?.amount_ratio_20d != null ? `20日均 ${toNum(m.amount_ratio_20d)?.toFixed(1)}x` : ""}</span>
            </div>
            <div className="sq-kpi-main">
              <strong className="sq-kpi-val">{hasLatest ? fmtYi(m?.amount_yuan) : "—"}</strong>
            </div>
            <div className="sq-kpi-sub">
              {hasLatest ? <>均 <b>{m?.amount_ma20 != null ? fmtYi(m.amount_ma20, 1).replace(" ", "") : "—"}</b> · {fmtLotsShort(m?.volume_lots)}</> : "—"}
            </div>
          </div>

          {/* 4. 流通换手率 + 20日均倍数 + 5日累计 */}
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>流通换手率</span>
              <span>{m?.turnover_ratio_20d != null ? `20日均 ${toNum(m.turnover_ratio_20d)?.toFixed(1)}x` : ""}</span>
            </div>
            <div className="sq-kpi-main">
              <strong className="sq-kpi-val">{hasLatest && m?.turnover_pct != null ? fmtPct(m.turnover_pct, 2, false) : "—"}</strong>
            </div>
            <div className="sq-kpi-sub">
              {hasLatest ? (m?.turnover_pct != null
                ? <>均 <b>{m.turnover_ma20 != null ? fmtPct(m.turnover_ma20, 2, false) : "—"}</b> · 5日 <b>{m.turnover_sum_5d != null ? fmtPct(m.turnover_sum_5d, 1, false) : "—"}</b></>
                : "缺流通股本 · 留空") : "—"}
            </div>
          </div>

          {/* 5. 近 20 日涨跌 + 含除权提示 + 5日/60日 */}
          <div className="sq-kpi-cell">
            <div className="sq-kpi-label">
              <span>近 20 日涨跌</span>
              {m?.has_recent_ex_dividend
                ? <span className="sq-kpi-date-chip" title="近 60 个交易日内包含已实施除权除息日，当前按不复权收盘价计算">含除权</span>
                : <span>不复权</span>}
            </div>
            <div className="sq-kpi-main">
              <strong className={`sq-kpi-val ${tone(m?.return_20d_pct)}`}>{fmtPct(m?.return_20d_pct)}</strong>
            </div>
            <div className="sq-kpi-sub">
              {hasLatest ? <>5日 <b className={tone(m?.return_5d_pct)}>{fmtPct(m?.return_5d_pct, 1)}</b> · 60日 <b className={tone(m?.return_60d_pct)}>{fmtPct(m?.return_60d_pct, 1)}</b></> : "—"}
            </div>
          </div>

          {/* 6. 图上锚点 / 近 1 年价格水位 */}
          <div className="sq-kpi-cell">
            {!hasLatest ? (
              <>
                <div className="sq-kpi-label"><span>锚点与价格水位</span></div>
                <div className="sq-kpi-main"><strong className="sq-kpi-val">—</strong></div>
                <div className="sq-kpi-sub">尚未下载本地行情</div>
              </>
            ) : hasAnyAnchor ? (
              <>
                <div className="sq-kpi-label">
                  <span>图上锚点</span>
                  <span>1年水位 {yrPos != null ? `${yrPos.toFixed(0)}%` : "—"}</span>
                </div>
                <div className="sq-kpi-main">
                  <span className="sq-anchor-pair">
                    <span>起<b className={tone(anchors.low_return_pct)}>{fmtPct(anchors.low_return_pct, 1)}</b></span>
                    <span>高<b className={tone(anchors.high_return_pct)}>{fmtPct(anchors.high_return_pct, 1)}</b></span>
                  </span>
                </div>
                <div className="sq-kpi-sub">1年高 <b>{fmtNum(m?.year_high)}</b> · 低 <b>{fmtNum(m?.year_low)}</b></div>
              </>
            ) : (
              <>
                <div className="sq-kpi-label"><span>近 1 年价格水位</span><span>未设锚点</span></div>
                <div className="sq-kpi-main">
                  <div className="sq-pos-inline">
                    <strong className="sq-kpi-val">{yrPos != null ? `${yrPos.toFixed(0)}%` : "—"}</strong>
                    <div className="sq-pos-track" title="当前收盘在近 1 年高低点中的位置">
                      <i className="sq-pos-fill" style={{ width: `${yrPos ?? 0}%` }}/>
                      {yrPos != null && <i className="sq-pos-dot" style={{ left: `${yrPos}%` }}/>}
                    </div>
                  </div>
                </div>
                <div className="sq-kpi-sub">1年高 <b>{fmtNum(m?.year_high)}</b> · 低 <b>{fmtNum(m?.year_low)}</b></div>
              </>
            )}
          </div>
        </div>
      </div>

      <ReadState result={result}/>

      {data && !data.cached && (
        <section className="sq-uncached-card">
          <div className="sq-uncached-head">
            <div>
              <h3>尚未下载「{data.security.name}」{hasAnyContent ? "不复权日线与股本" : "本地研究资料"}</h3>
              <p>{hasAnyContent
                ? "已保存的资料可在下方直接查看。点击「下载数据」补齐缺项。"
                : "默认下载不复权日线与股本变动，勾选补充资料后一并按缺口补齐；已齐区间零重复请求。"}</p>
            </div>
            <button type="button" className="sq-primary-btn" disabled={sending}
              onClick={() => run(() => api.update(sid, options))}>下载数据</button>
          </div>
          <div className="sq-uncached-grid">
            <div className="sq-uncached-box">
              <label><input type="checkbox" checked disabled/>不复权日线 + 股本变动（默认）</label>
              <p>含四价、量额、总股本与流通 A 股。</p>
            </div>
            <div className="sq-uncached-box">
              <label>
                <input type="checkbox" checked={Boolean(options.finance)}
                  onChange={e => setOptions({ ...options, finance: e.target.checked })}/>
                财务四表与近年分红
              </label>
              <p>支持单季拆分、同比趋势、逐日股息率与分红方案。</p>
            </div>
            <div className="sq-uncached-box">
              <label>
                <input type="checkbox" checked={Boolean(options.business)}
                  onChange={e => setOptions({ ...options, business: e.target.checked })}/>
                经营分析（辅源 F10）
              </label>
              <p>主业介绍与产品/行业/地区三维收入构成。</p>
            </div>
            <div className="sq-uncached-box">
              <label>
                <input type="checkbox" checked={Boolean(options.peers)}
                  onChange={e => setOptions({ ...options, peers: e.target.checked })}/>
                行业对比（辅源同花顺）
              </label>
              <p>三级行业同行名单、六项指标对比与中位数。</p>
            </div>
          </div>
          <div className="sq-uncached-foot">
            <span className="sq-meta">后台队列执行，下载期间可照常切换浏览其他标的。</span>
          </div>
        </section>
      )}

      {data && hasAnyContent && (
        <>
          <nav className="sq-anchor-nav" aria-label="页内研报板块定位">
            <div className="sq-anchor-links">
              {ANCHORS.map(([id, label]) => (
                <a key={id} href={`#${id}`} className={activeAnchor === id ? "active" : ""}
                  onClick={e => {
                    e.preventDefault();
                    anchorLockUntilRef.current = Date.now() + 950;
                    setActiveAnchor(id);
                    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
                  }}>{label}</a>
              ))}
            </div>
            <div className="sq-anchor-meta numeric">单页纵览 · 不复权 · 量(手)/额(元)</div>
          </nav>

          <div className="sq-report-flow">
            <StockChart
              sid={sid}
              chart={data.chart}
              turnoverBars={data.turnover_bars}
              anchors={anchors}
              period={period}
              loadedPeriod={loadedPeriod}
              onPeriod={setPeriod}
              focus={focus}
              onFocus={setFocus}
              onSaveAnchor={saveAnchor}
              savingAnchor={savingAnchor}
            />

            <div className="sq-two-col">
              <StockBusinessCard supplements={data.supplements} sending={sending}
                onFetch={() => run(() => api.update(sid, { business: true }))}/>
              <StockPeersCard sid={sid} supplements={data.supplements} sending={sending}
                onFetch={() => run(() => api.update(sid, { peers: true }))} onJumpPeer={onJumpPeer}/>
            </div>

            <StockFinanceCard
              trends={data.trends}
              quarter={quarter}
              loadedQuarter={loadedQuarter}
              loading={financePending}
              onQuarter={setQuarter}
              annual={annual}
              onAnnual={setAnnual}
              sending={sending}
              onFetch={() => run(() => api.update(sid, { finance: true }))}
            />

            <div id="sec-val-div" data-anchor-sec className="sq-two-col val-div">
              <StockValuationCard valuations={data.valuations} focus={focus}
                paused={Boolean(focus && data.chart.suspended_on === focus)}
                onPickDate={d => { setPeriod("day"); setFocus(d); }}/>
              <StockDividendsCard summary={data.dividend_summary} rawDividends={data.dividends}/>
            </div>
          </div>
        </>
      )}

      <Notes>
        <h3>标的查询 · 个股数据口径与交互说明</h3>
        <dl>
          <dt>单页纵览</dt><dd>走势概览、经营分析、行业对比、财务趋势与估值股息在同一页面连续展开，顶部吸顶锚点可快速定位。</dd>
          <dt>停牌与换手</dt><dd>已核实停牌日不造 K 线、不计入均线与市值，仅定位到停牌当天时提示。流通换手率缺流通股本依据时留空不补零。</dd>
          <dt>总市值与估值</dt><dd>麦蕊不复权收盘价 × 当日实际生效总股本，财务分母取收盘时已公开财报，事后公告确认仅用于复盘。</dd>
          <dt>逐日股息率</dt><dd>仅统计已实施税前现金分红（不含预案），按报告期槽位（15 个月过期）滚动汇总，并在已实施送转除权后按比例折算前期派现，除以当日不复权收盘价。</dd>
        </dl>
      </Notes>
    </>
  );
}
