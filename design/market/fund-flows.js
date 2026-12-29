/* 大资金动向 · R6 正式离线设计稿（自定义观察池 + 规模排序成员竖栏 + 高纵深同轴主图 + 通顶全年政策大事时间轴 + 折叠核对表） */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const finite = Number.isFinite;

  // ---------- 1. 固定种子随机数与模拟交易日历（2024-01-02 至 2026-12-28） ----------
  function seeded(seed) {
    let v = seed >>> 0;
    return () => {
      v = (Math.imul(v, 1664525) + 1013904223) >>> 0;
      return v / 4294967296;
    };
  }
  function buildCalendar(start, end) {
    const out = [];
    const d = new Date(start + 'T00:00:00Z');
    while (d.toISOString().slice(0, 10) <= end) {
      const wd = d.getUTCDay();
      if (wd !== 0 && wd !== 6) out.push(d.toISOString().slice(0, 10));
      d.setUTCDate(d.getUTCDate() + 1);
    }
    return out;
  }

  const CALENDAR = buildCalendar('2024-01-02', '2026-12-28');
  const AS_OF = CALENDAR[CALENDAR.length - 1]; // 2026-12-28
  const CAL_INDEX = new Map(CALENDAR.map((d, i) => [d, i]));

  const RESCUE_WINDOWS = [
    { start: '2026-04-06', end: '2026-04-14', strength: 1.85, dip: -0.011 },
    { start: '2026-08-17', end: '2026-08-24', strength: 1.45, dip: -0.008 },
    { start: '2026-11-25', end: '2026-12-03', strength: 2.10, dip: -0.006 },
    { start: '2026-12-23', end: '2026-12-28', strength: 1.65, dip: -0.004 }
  ];
  const TRIM_WINDOWS = [
    { start: '2026-09-14', end: '2026-09-25', strength: -1.35, rally: 0.010 },
    { start: '2026-10-19', end: '2026-10-28', strength: -1.10, rally: 0.007 }
  ];
  function waveForDate(date) {
    if (date === AS_OF) return { flow: 2.15, price: -0.008, volMult: 3.10 };
    for (const w of RESCUE_WINDOWS) if (date >= w.start && date <= w.end) return { flow: w.strength, price: w.dip, volMult: 2.35 };
    for (const w of TRIM_WINDOWS) if (date >= w.start && date <= w.end) return { flow: w.strength, price: w.rally, volMult: 1.55 };
    return { flow: 0, price: 0, volMult: 1 };
  }

  // 全市场三市成交额与四大参考指数
  const marketRand = seeded(20261229);
  let marketMomentum = 0;
  const MARKET_TURNOVER = new Map();
  const MARKET_SHOCK = new Map();
  CALENDAR.forEach((date, idx) => {
    const wave = waveForDate(date);
    const shock = (marketRand() - 0.5) * 0.022 + wave.price;
    marketMomentum = marketMomentum * 0.65 + shock;
    const base = 1.08e12 + 0.52e12 * (Math.sin(idx / 52) + 1) / 2;
    const dipShrink = wave.flow > 0 ? 0.84 : wave.flow < 0 ? 1.24 : 1;
    const amt = Math.round(base * dipShrink * (0.86 + marketRand() * 0.30));
    MARKET_TURNOVER.set(date, amt);
    MARKET_SHOCK.set(date, marketMomentum);
  });

  const INDEX_DEFS = [
    { sid: '000001.SH', name: '上证指数', start: 2980, sens: 0.58, seed: 101 },
    { sid: '399001.SZ', name: '深证成指', start: 9400, sens: 0.85, seed: 202 },
    { sid: '399006.SZ', name: '创业板指', start: 1860, sens: 1.08, seed: 303 },
    { sid: '000688.SH', name: '科创 50', start: 840, sens: 1.18, seed: 404 }
  ];
  const INDICES = {};
  INDEX_DEFS.forEach(def => {
    const r = seeded(def.seed);
    let px = def.start;
    const map = new Map();
    CALENDAR.forEach((date, idx) => {
      const anchor = def.start * (1 + 0.00024 * idx + 0.08 * Math.sin(idx / 95));
      const rev = (anchor / px - 1) * 0.02;
      px = Math.max(def.start * 0.5, px * (1 + MARKET_SHOCK.get(date) * def.sens + (r() - 0.5) * 0.009 + rev));
      map.set(date, Number(px.toFixed(2)));
    });
    INDICES[def.sid] = { ...def, closeByDate: map };
  });

  // ---------- 2. 模拟沪深 ETF 目录 ----------
  const CATALOG = [
    { sid: '510300.SH', code: '510300', short: '华泰柏瑞300', name: '华泰柏瑞沪深300ETF', tracking: '沪深300', pinyin: 'HTBRHS300', manager: '华泰柏瑞', seed: 3001, baseShares: 890e8, baseNav: 3.92, baseAmt: 58e8, instPct: 84.8, instPrevPct: 81.9, instChangeRatio: 0.145, cached: true, reportLoaded: true },
    { sid: '510050.SH', code: '510050', short: '华夏上证50', name: '华夏上证50ETF', tracking: '上证50', pinyin: 'HXSZ50', manager: '华夏基金', seed: 5001, baseShares: 520e8, baseNav: 2.68, baseAmt: 32e8, instPct: 76.4, instPrevPct: 74.1, instChangeRatio: 0.092, cached: true, reportLoaded: true },
    { sid: '510500.SH', code: '510500', short: '南方中证500', name: '南方中证500ETF', tracking: '中证500', pinyin: 'NFZZ500', manager: '南方基金', seed: 5002, baseShares: 195e8, baseNav: 5.56, baseAmt: 26e8, instPct: 71.2, instPrevPct: 68.5, instChangeRatio: 0.118, cached: true, reportLoaded: true },
    { sid: '512100.SH', code: '512100', short: '南方中证1000', name: '南方中证1000ETF', tracking: '中证1000', pinyin: 'NFZZ1000', manager: '南方基金', seed: 1001, baseShares: 240e8, baseNav: 2.42, baseAmt: 22e8, instPct: 63.5, instPrevPct: 65.1, instChangeRatio: -0.024, cached: true, reportLoaded: true, conversion: { date: '2026-06-15', ratio: 2 } },

    { sid: '510310.SH', code: '510310', short: '易方达300', name: '易方达沪深300ETF', tracking: '沪深300', pinyin: 'YFDHS300', manager: '易方达', seed: 3002, baseShares: 1180e8, baseNav: 1.94, baseAmt: 24e8, instPct: 88.2, instPrevPct: 86.0, instChangeRatio: 0.132, cached: true, reportLoaded: true },
    { sid: '510330.SH', code: '510330', short: '华夏沪深300', name: '华夏沪深300ETF', tracking: '沪深300', pinyin: 'HXHS300', manager: '华夏基金', seed: 3003, baseShares: 420e8, baseNav: 3.88, baseAmt: 19e8, instPct: 85.1, instPrevPct: 83.4, instChangeRatio: 0.088, cached: true, reportLoaded: true },
    { sid: '159919.SZ', code: '159919', short: '嘉实沪深300', name: '嘉实沪深300ETF', tracking: '沪深300', pinyin: 'JSHS300', manager: '嘉实基金', seed: 3004, baseShares: 390e8, baseNav: 4.01, baseAmt: 17e8, instPct: 82.6, instPrevPct: 81.2, instChangeRatio: 0.064, cached: true, reportLoaded: true },
    { sid: '159845.SZ', code: '159845', short: '华夏中证1000', name: '华夏中证1000ETF', tracking: '中证1000', pinyin: 'HXZZ1000', manager: '华夏基金', seed: 1002, baseShares: 145e8, baseNav: 2.38, baseAmt: 11e8, instPct: 58.9, instPrevPct: 56.2, instChangeRatio: 0.071, cached: true, reportLoaded: false },

    { sid: '512050.SH', code: '512050', short: '华夏A500', name: '华夏中证A500ETF', tracking: '中证A500', pinyin: 'HXZZA500', manager: '华夏基金', seed: 5050, baseShares: 210e8, baseNav: 1.04, baseAmt: 28e8, instPct: 54.3, instPrevPct: 49.8, instChangeRatio: 0.162, cached: false, reportLoaded: false },
    { sid: '588000.SH', code: '588000', short: '华夏科创50', name: '华夏科创50ETF', tracking: '科创50', pinyin: 'HXKC50', manager: '华夏基金', seed: 5880, baseShares: 880e8, baseNav: 0.96, baseAmt: 42e8, instPct: 38.4, instPrevPct: 40.1, instChangeRatio: -0.041, cached: false, reportLoaded: false },
    { sid: '159915.SZ', code: '159915', short: '易方达创业板', name: '易方达创业板ETF', tracking: '创业板指', pinyin: 'YFDCYB', manager: '易方达', seed: 1599, baseShares: 410e8, baseNav: 2.15, baseAmt: 35e8, instPct: 51.6, instPrevPct: 48.9, instChangeRatio: 0.083, cached: false, reportLoaded: false },
    { sid: '510880.SH', code: '510880', short: '华泰柏瑞红利', name: '华泰柏瑞红利ETF', tracking: '上证红利', pinyin: 'HTBRHL', manager: '华泰柏瑞', seed: 5108, baseShares: 76e8, baseNav: 3.12, baseAmt: 8e8, instPct: 46.2, instPrevPct: 44.5, instChangeRatio: 0.052, cached: false, reportLoaded: false },
    { sid: '512480.SH', code: '512480', short: '国联安半导体', name: '国联安半导体ETF', tracking: '中证全指半导体', pinyin: 'GLABDT', manager: '国联安', seed: 5124, baseShares: 265e8, baseNav: 0.94, baseAmt: 19e8, instPct: 29.8, instPrevPct: 31.2, instChangeRatio: -0.036, cached: false, reportLoaded: false },
    { sid: '512880.SH', code: '512880', short: '国泰证券', name: '国泰证券ETF', tracking: '中证全指证券', pinyin: 'GTZQ', manager: '国泰基金', seed: 5128, baseShares: 320e8, baseNav: 1.08, baseAmt: 26e8, instPct: 33.1, instPrevPct: 32.0, instChangeRatio: 0.044, cached: false, reportLoaded: false }
  ];
  const CATALOG_BY_SID = new Map(CATALOG.map(c => [c.sid, c]));

  const ETF_SERIES = new Map();
  CATALOG.forEach(item => {
    const r = seeded(item.seed);
    let shares = item.baseShares;
    let nav = item.baseNav;
    const rows = [];
    const turnoverWin = [];
    let prevShares = null;

    CALENDAR.forEach(date => {
      const wave = waveForDate(date);
      const isCore = item.instPct >= 55;
      const shock = MARKET_SHOCK.get(date) * (item.tracking.includes('1000') || item.tracking.includes('科创') ? 1.05 : 0.72);
      nav = Math.max(0.4, nav * (1 + shock + (r() - 0.5) * 0.009));

      let ratio = 1, convLabel = null;
      if (item.conversion && date === item.conversion.date) {
        ratio = item.conversion.ratio;
        nav = nav / ratio;
        shares = Math.round(shares * ratio);
        convLabel = `已折算 ×${ratio}`;
      }

      const waveBias = isCore ? wave.flow : wave.flow * 0.35;
      const scaleShares = (item.baseAmt * 0.32) / nav;
      const deltaComp = Math.round(scaleShares * ((r() - 0.49) * 0.55 + waveBias * (0.48 + r() * 0.45)));
      shares = Math.max(item.baseShares * 0.45, shares + deltaComp);

      const premium = (waveBias > 0 ? 0.0014 * waveBias : waveBias < 0 ? 0.0008 * waveBias : 0) + (r() - 0.5) * 0.0022;
      const close = Number((nav * (1 + premium)).toFixed(3));
      const unitNav = Number(nav.toFixed(4));
      const premiumPct = Number(((close / unitNav - 1) * 100).toFixed(2));

      const volMult = isCore ? wave.volMult : 1 + (wave.volMult - 1) * 0.35;
      const amountYuan = Math.round(item.baseAmt * volMult * (0.68 + r() * 0.72));
      let ratio20 = null;
      if (turnoverWin.length === 20) {
        const avg20 = turnoverWin.reduce((a, b) => a + b, 0) / 20;
        if (avg20 > 0) ratio20 = Number((amountYuan / avg20).toFixed(2));
      }
      turnoverWin.push(amountYuan);
      if (turnoverWin.length > 20) turnoverWin.shift();

      const rawDiff = prevShares != null ? shares - prevShares : null;
      const compDiff = prevShares != null ? shares - Math.round(prevShares * ratio) : null;
      const flowYuan = compDiff != null ? compDiff * unitNav : null;

      rows.push({
        date, close, unitNav, premiumPct, amountYuan, ratio20, shares,
        rawDiff, compDiff, flowYuan, ratio, convLabel, assetsYuan: shares * unitNav
      });
      prevShares = shares;
    });

    const latestShares = rows[rows.length - 1].shares;
    const instShares = Math.round(latestShares * item.instPct / 100);
    const prevInstShares = Math.round(instShares / (1 + item.instChangeRatio));
    const institution = {
      period: '2026-06-30',
      periodLabel: '2026中报',
      instPct: item.instPct,
      pctDelta: Number((item.instPct - item.instPrevPct).toFixed(2)),
      instShares,
      changeShares: instShares - prevInstShares,
      changeRatioPct: Number((item.instChangeRatio * 100).toFixed(2)),
      url: 'https://www.sse.com.cn/'
    };
    ETF_SERIES.set(item.sid, { rows, byDate: new Map(rows.map(row => [row.date, row])), institution });
  });

  // ---------- 3. 本地持久化（观察池 + 政策大事记） ----------
  const STORE_POOLS = 'thewolf.design.ff2.pools.v1';
  const STORE_EVENTS = 'thewolf.design.ff2.events.v3';

  const DEFAULT_POOLS = {
    homePoolId: 'national_team_core',
    activePoolId: 'national_team_core',
    pools: [
      { id: 'national_team_core', name: '国家队核心宽基', members: ['510050.SH', '510300.SH', '510500.SH', '512100.SH'] },
      { id: 'huijin_wide_8', name: '汇金全口径宽基', members: ['510300.SH', '510310.SH', '510330.SH', '159919.SZ', '510050.SH', '510500.SH', '512100.SH', '159845.SZ'] },
      { id: 'large_cap_anchor', name: '大盘权重护盘', members: ['510050.SH', '510300.SH'] }
    ]
  };

  const DEFAULT_EVENTS = [
    {
      id: 'ev-1224',
      date: '2026-12-24',
      tag: '市场观察',
      starred: false,
      title: '年末缩量回撤中宽基 ETF 集体放量，沪深 300 与中证 1000 同步净申购',
      url: 'https://www.sse.com.cn/',
      note: '全市场成交额缩至近期偏低水位，但头部宽基成交额占三市比重明显抬升至 3% 以上（示例记录）。'
    },
    {
      id: 'ev-1211',
      date: '2026-12-11',
      tag: '政策/会议',
      starred: false,
      title: '重要经济工作会议强调稳住股市楼市，持续畅通中长期资金入市渠道',
      url: 'https://www.gov.cn/',
      note: '政策提出到落地传导需要时间，客观留档便于跨月复盘对照（示例摘录）。'
    },
    {
      id: 'ev-1127',
      date: '2026-11-27',
      tag: '政策/会议',
      starred: true,
      title: '国常会明确国家队稳市场作用，要求优化中央汇金类“平准基金”功能',
      url: 'https://www.gov.cn/',
      note: '明确提出优化中央汇金类“平准基金”功能，事后复盘已点亮 ★ 标星作为关键制度节点（示例摘录）。'
    },
    {
      id: 'ev-1106',
      date: '2026-11-06',
      tag: '市场观察',
      starred: false,
      title: '外部关税预期扰动盘面，沪深 300 宽基尾盘成交额显著放大',
      url: 'https://www.sse.com.cn/',
      note: '盘中回调期间观察到头部宽基放量承接，留档备查（示例记录）。'
    },
    {
      id: 'ev-0912',
      date: '2026-09-12',
      tag: '监管规则',
      starred: true,
      title: '公募信息披露修订落地：不再强制披露基金前十大持有人名单',
      url: 'https://www.csrc.gov.cn/',
      note: '周六休市发布，图上自动顺延标注至 2026-09-14；后续转为“宽基份额 + 半年报机构占比”组合追踪。'
    },
    {
      id: 'ev-0818',
      date: '2026-08-18',
      tag: '汇金/官方',
      starred: true,
      title: '中央汇金公告继续增持交易型开放式指数基金（ETF）并维护平稳运行',
      url: 'https://www.huijin-inv.cn/',
      note: '官方明牌增持表态，复盘标星用于对照后续数周宽基份额走势（示例记录）。'
    },
    {
      id: 'ev-0615',
      date: '2026-06-15',
      tag: '市场观察',
      starred: false,
      title: '中证 1000 ETF 份额折算落地，半年报季临近关注机构底仓变化',
      url: 'https://www.sse.com.cn/',
      note: '对应单只图上折算 ×2 节点，提醒核对可比份额差口径（示例记录）。'
    },
    {
      id: 'ev-0407',
      date: '2026-04-07',
      tag: '政策/会议',
      starred: true,
      title: '多部委联合发声稳定市场预期，类平准资金强化逆周期增持',
      url: 'https://www.gov.cn/',
      note: '大盘急跌窗口内的密集稳市表态，后续数月市场逐步企稳（示例记录）。'
    },
    {
      id: 'ev-0210',
      date: '2026-02-10',
      tag: '政策/会议',
      starred: false,
      title: '年初金融监管部署推动保险、养老等中长期资金加大指数化配置',
      url: 'https://www.gov.cn/',
      note: '年度资金面主线背景记录（示例摘录）。'
    },
    {
      id: 'ev-2025-1022',
      date: '2025-10-22',
      tag: '汇金/官方',
      starred: true,
      title: '2025 年三季度基金报告披露：宽基 ETF 机构持有占比维持历史高位',
      url: 'https://www.sse.com.cn/',
      note: '供跨年切换至 2025 年复盘示例使用。'
    }
  ];

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : structuredClone(fallback);
    } catch { return structuredClone(fallback); }
  }
  function saveJson(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch { /* ignore */ }
  }

  const poolStore = loadJson(STORE_POOLS, DEFAULT_POOLS);
  let eventsStore = loadJson(STORE_EVENTS, DEFAULT_EVENTS);
  const cachedSids = new Set(CATALOG.filter(c => c.cached).map(c => c.sid));
  const reportLoadedSids = new Set(CATALOG.filter(c => c.reportLoaded).map(c => c.sid));

  const state = {
    poolId: poolStore.activePoolId || poolStore.pools[0].id,
    viewMode: 'pool',
    selectedSid: null,
    rangeKey: '12',
    visible: { start: 0, end: CALENDAR.length - 1 },
    poolSubLayer: 'turnover-share',
    singleSubLayer: 'flow',
    eventMarkerMode: 'all', // 'all' | 'starred' | 'none'
    memberTab: 'day', // 'day' | '5' | '20' | '60'
    eventTag: '',
    starOnly: false,
    eventScope: 'year', // 'year' | 'window'
    indexYear: 2026,
    activeMonthYm: null, // 当前滚动停靠/点亮的月份，如 '2026-12'
    scrollSpyLockUntil: 0,
    pinnedDate: null,
    hoverDate: null,
    updatedAt: '12-28 19:12',
    mgrPoolId: null,
    lastDeletedEvent: null
  };

  const activePool = () => poolStore.pools.find(p => p.id === state.poolId) || poolStore.pools[0];

  // ---------- 4. 格式化工具 ----------
  const num = (v, d = 2) => finite(v) ? v.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const tone = v => !finite(v) || Math.abs(v) < 1e-9 ? 'flat' : v > 0 ? 'up' : 'down';
  const signedNum = (v, d = 2) => !finite(v) ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v), d)}`;
  const fmtFlow = v => {
    if (!finite(v)) return '—';
    const abs = Math.abs(v);
    if (abs >= 1e8 || abs === 0) return `${signedNum(v / 1e8, 2)}亿`;
    return `${signedNum(v / 1e4, 1)}万`;
  };
  const fmtFlowCompact = v => {
    if (!finite(v)) return '—';
    const abs = Math.abs(v);
    if (abs >= 1e10) return `${signedNum(v / 1e8, 1)}亿`;
    if (abs >= 1e8 || abs === 0) return `${signedNum(v / 1e8, 2)}亿`;
    return `${signedNum(v / 1e4, 0)}万`;
  };
  const fmtFlowParts = v => {
    if (!finite(v)) return { val: '—', unit: '' };
    const abs = Math.abs(v);
    if (abs >= 1e8 || abs === 0) return { val: signedNum(v / 1e8, 2), unit: '亿' };
    return { val: signedNum(v / 1e4, 1), unit: '万' };
  };
  const fmtScale = v => !finite(v) ? '—' : v >= 1e8 ? `${num(v / 1e8, 0)}亿` : `${num(v / 1e4, 0)}万`;
  const fmtShares = v => !finite(v) ? '—' : Math.abs(v) >= 1e8 ? `${num(v / 1e8, 2)}亿份` : `${num(v / 1e4, 1)}万份`;
  const fmtSignedShares = v => !finite(v) ? '—' : Math.abs(v) >= 1e8 ? `${signedNum(v / 1e8, 2)}亿份` : `${signedNum(v / 1e4, 1)}万份`;
  const fmtAmt = v => !finite(v) ? '—' : v >= 1e12 ? `${num(v / 1e12, 2)}万亿` : v >= 1e8 ? `${num(v / 1e8, 1)}亿` : `${num(v / 1e4, 0)}万`;
  const fmtPct = (v, signed = true) => !finite(v) ? '—' : `${signed ? signedNum(v, 2) : num(v, 2)}%`;

  function monthsBefore(end, count) {
    const d = new Date(end + 'T00:00:00Z');
    const last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - count + 1, 0));
    last.setUTCDate(Math.min(d.getUTCDate(), last.getUTCDate()));
    return last.toISOString().slice(0, 10);
  }
  function rangeForPreset(months) {
    const start = monthsBefore(AS_OF, Number(months));
    const idx = CALENDAR.findIndex(d => d >= start);
    return { start: idx < 0 ? 0 : idx, end: CALENDAR.length - 1 };
  }
  function alignEventToTradingDay(rawDate) {
    if (CAL_INDEX.has(rawDate)) return { tradingDate: rawDate, shifted: false };
    const next = CALENDAR.find(d => d > rawDate);
    return { tradingDate: next || null, shifted: true };
  }

  let toastTimer;
  function toast(msg, { undo = false } = {}) {
    const el = $('toast');
    if (undo) {
      el.innerHTML = `${esc(msg)}<button type="button" class="ff-toast-undo" id="toast-undo-btn">撤销</button>`;
      $('toast-undo-btn').addEventListener('click', () => {
        if (!state.lastDeletedEvent) return;
        eventsStore.push(state.lastDeletedEvent);
        state.lastDeletedEvent = null;
        saveJson(STORE_EVENTS, eventsStore);
        el.hidden = true;
        renderAll();
      });
    } else {
      el.textContent = msg;
    }
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, undo ? 5200 : 3400);
  }

  // ---------- 5. 按基金规模（总市值估算）由大到小排序成员 & 观察池计算 ----------
  function sortedMembers(pool, targetDate = AS_OF) {
    return [...pool.members].sort((a, b) => {
      const ca = cachedSids.has(a) ? ETF_SERIES.get(a)?.byDate.get(targetDate)?.assetsYuan : null;
      const cb = cachedSids.has(b) ? ETF_SERIES.get(b)?.byDate.get(targetDate)?.assetsYuan : null;
      const va = finite(ca) ? ca : -1;
      const vb = finite(cb) ? cb : -1;
      if (vb !== va) return vb - va;
      return a.localeCompare(b);
    });
  }

  function ensureSelectedSid() {
    const list = sortedMembers(activePool());
    if (!list.includes(state.selectedSid)) state.selectedSid = list[0] || null;
    return state.selectedSid;
  }

  function computePoolMetrics(pool) {
    const sids = sortedMembers(pool);
    const totalCount = sids.length;
    const daily = [];
    const poolAmtWin = [];
    const poolShareWin = [];

    CALENDAR.forEach(date => {
      let flowSum = 0, validFlow = 0;
      let amtSum = 0, validAmt = 0;
      let upCount = 0, downCount = 0;

      sids.forEach(sid => {
        if (!cachedSids.has(sid)) return;
        const row = ETF_SERIES.get(sid)?.byDate.get(date);
        if (!row) return;
        if (finite(row.flowYuan)) {
          flowSum += row.flowYuan;
          validFlow++;
          if (row.flowYuan > 0) upCount++;
          else if (row.flowYuan < 0) downCount++;
        }
        if (finite(row.amountYuan)) {
          amtSum += row.amountYuan;
          validAmt++;
        }
      });

      const mktAmt = MARKET_TURNOVER.get(date);
      const completeFlow = totalCount > 0 && validFlow === totalCount;
      const shareOfMarket = validAmt > 0 && finite(mktAmt) && mktAmt > 0 ? (amtSum / mktAmt) * 100 : null;

      let amtRatio20 = null;
      if (poolAmtWin.length === 20 && validAmt > 0) {
        const avg = poolAmtWin.reduce((a, b) => a + b, 0) / 20;
        if (avg > 0) amtRatio20 = amtSum / avg;
      }
      let shareRatio20 = null;
      if (poolShareWin.length === 20 && finite(shareOfMarket)) {
        const avg = poolShareWin.reduce((a, b) => a + b, 0) / 20;
        if (avg > 0) shareRatio20 = shareOfMarket / avg;
      }

      if (validAmt > 0) {
        poolAmtWin.push(amtSum);
        if (poolAmtWin.length > 20) poolAmtWin.shift();
      } else poolAmtWin.length = 0;

      if (finite(shareOfMarket)) {
        poolShareWin.push(shareOfMarket);
        if (poolShareWin.length > 20) poolShareWin.shift();
      } else poolShareWin.length = 0;

      daily.push({
        date,
        flowYuan: validFlow > 0 ? flowSum : null,
        validFlow, totalCount, completeFlow,
        amountYuan: validAmt > 0 ? amtSum : null,
        marketYuan: mktAmt,
        amtRatio20, shareOfMarket, shareRatio20,
        upCount, downCount
      });
    });

    const byDate = new Map(daily.map(d => [d.date, d]));
    const latest = daily[daily.length - 1];

    const poolTotals = {};
    [5, 20, 60].forEach(n => {
      const slice = daily.slice(-n);
      const valid = slice.filter(d => d.completeFlow && finite(d.flowYuan));
      poolTotals[n] = {
        amountYuan: valid.length === n ? valid.reduce((s, d) => s + d.flowYuan, 0) : null,
        validDays: valid.length, targetDays: n
      };
    });

    let streak = 0;
    const sign = latest && finite(latest.flowYuan) && latest.flowYuan !== 0 ? Math.sign(latest.flowYuan) : 0;
    if (sign !== 0) {
      for (let i = daily.length - 1; i >= 0; i--) {
        const d = daily[i];
        if (!d.completeFlow || !finite(d.flowYuan) || Math.sign(d.flowYuan) !== sign) break;
        streak++;
      }
      streak *= sign;
    }

    const memberTotals = new Map();
    let totalPoolAssets = 0;
    sids.forEach(sid => {
      const cached = cachedSids.has(sid);
      const rows = cached ? ETF_SERIES.get(sid).rows : [];
      const lastAssets = cached ? ETF_SERIES.get(sid).byDate.get(AS_OF)?.assetsYuan : null;
      if (finite(lastAssets)) totalPoolAssets += lastAssets;
      const t = {};
      [5, 20, 60].forEach(n => {
        const sl = rows.slice(-n).filter(r => finite(r.flowYuan));
        t[n] = { amountYuan: sl.length === n ? sl.reduce((s, r) => s + r.flowYuan, 0) : null, validDays: sl.length, targetDays: n };
      });
      memberTotals.set(sid, t);
    });

    const instItems = sids.filter(sid => reportLoadedSids.has(sid)).map(sid => ETF_SERIES.get(sid)?.institution).filter(Boolean);
    const instSummary = instItems.length ? {
      loaded: instItems.length, total: totalCount,
      avgPct: instItems.reduce((s, it) => s + it.instPct, 0) / instItems.length,
      minPct: Math.min(...instItems.map(it => it.instPct)),
      maxPct: Math.max(...instItems.map(it => it.instPct)),
      incCount: instItems.filter(it => it.changeShares > 0).length,
      decCount: instItems.filter(it => it.changeShares < 0).length,
      periodLabel: instItems[0].periodLabel
    } : { loaded: 0, total: totalCount };

    return { orderedSids: sids, daily, byDate, latest, poolTotals, streak, memberTotals, totalPoolAssets, instSummary };
  }

  // ---------- 6. 导航与主题 ----------
  function initNav() {
    const pages = [
      ['overview', '行情总览', 'M3 14l5-5 4 3 6-8M15 4h3v3', 'overview.html'],
      ['fund-flows', '大资金动向', 'M4 5v14h16M8 15V9m5 6V5m5 10v-4', 'fund-flows.html'],
      ['stock-query', '标的查询', 'M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0', 'stock-query-sketch.html']
    ];
    const icon = path => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
    $('site-nav').innerHTML = `
      <a class="brand" href="overview.html" aria-label="TheWolf 行情总览">
        <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6z"/><path d="M8 13l8 10 8-10M16 23v5"/></svg>
        <span>THE WOLF<small>个人研究工作台</small></span>
      </a>
      <p class="nav-group">市场研究</p>
      <nav aria-label="市场研究">${pages.map(([id, name, path, href]) =>
        `<a href="${href}"${id === 'fund-flows' ? ' aria-current="page"' : ''}>${icon(path)}<span>${name}</span>${id === 'fund-flows' ? '<i aria-hidden="true"></i>' : ''}</a>`).join('')}</nav>
      <nav class="console-nav" aria-label="工作台"><a href="../workspace/data-console.html">${icon('M3 4h18v16H3zM3 9h18M9 9v11')}<span>数据控制台</span></a></nav>
      <div class="nav-bottom"><span class="status-dot" aria-hidden="true"></span>离线设计稿<span class="nav-version">01</span></div>`;

    const toggle = $('nav-toggle');
    toggle.addEventListener('click', () => {
      const open = document.body.classList.toggle('nav-open');
      toggle.setAttribute('aria-expanded', String(open));
    });
    $('nav-backdrop').addEventListener('click', () => {
      document.body.classList.remove('nav-open');
      toggle.setAttribute('aria-expanded', 'false');
    });

    function applyTheme(theme, push) {
      const dark = theme === 'dark';
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
      $('theme-toggle').setAttribute('aria-pressed', String(dark));
      $('theme-toggle').textContent = dark ? '浅色模式' : '深色模式';
      document.querySelectorAll('a[href$=".html"], a[href*=".html?"]').forEach(a => {
        try {
          const u = new URL(a.getAttribute('href'), location.href);
          if (dark) u.searchParams.set('theme', 'dark'); else u.searchParams.delete('theme');
          a.href = u.href;
        } catch { /* ignore */ }
      });
      if (push) {
        try {
          const u = new URL(location.href);
          if (dark) u.searchParams.set('theme', 'dark'); else u.searchParams.delete('theme');
          history.replaceState(null, '', u.href);
        } catch { /* ignore */ }
        renderAll();
      }
    }
    $('theme-toggle').addEventListener('click', () => {
      applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true);
    });
    applyTheme(new URLSearchParams(location.search).get('theme'), false);
  }

  // ---------- 7. 渲染顶栏、单行指标带、按规模排序宽成员表、月历与大事时间线 ----------
  let currentMetrics = null;
  let chart = null;

  function renderHeader() {
    const pool = activePool();
    $('pool-select').innerHTML = poolStore.pools.map(p =>
      `<option value="${esc(p.id)}"${p.id === pool.id ? ' selected' : ''}>${esc(p.name)} (${p.members.length}只)</option>`
    ).join('');
    $('home-bind-badge').hidden = pool.id !== poolStore.homePoolId;

    const anyCached = pool.members.some(sid => cachedSids.has(sid));
    $('as-of').textContent = anyCached ? AS_OF : '—';
    $('updated-at').textContent = anyCached ? state.updatedAt : '—';
    const hasMissing = pool.members.some(sid => !cachedSids.has(sid));
    $('update-btn-label').textContent = !anyCached ? '下载数据' : hasMissing ? '补齐数据' : '更新数据';
  }

  function sparklineSvg(values, stroke) {
    const clean = values.filter(finite);
    if (clean.length < 2) return '';
    const min = Math.min(...clean), max = Math.max(...clean), span = max - min || 1;
    const pts = clean.map((v, i) => `${(i / (clean.length - 1) * 62 + 2).toFixed(1)},${(16 - (v - min) / span * 13).toFixed(1)}`).join(' ');
    return `<svg class="ff-spark" viewBox="0 0 66 18" aria-hidden="true"><polyline points="${pts}" stroke="${stroke}" stroke-width="1.4" stroke-linejoin="round" fill="none"/></svg>`;
  }

  function renderSummaryStrip(metrics) {
    const d = metrics.latest;
    const fp = fmtFlowParts(d?.flowYuan);
    const dirNote = d && d.validFlow > 0
      ? (d.upCount === d.validFlow ? `${d.upCount}/${d.validFlow} 净申购`
        : d.downCount === d.validFlow ? `${d.downCount}/${d.validFlow} 净赎回`
        : `${d.upCount}申购 / ${d.downCount}赎回`)
      : '—';
    const streakNote = metrics.streak > 0 ? ` · 连续${metrics.streak}日` : metrics.streak < 0 ? ` · 连续${Math.abs(metrics.streak)}日` : '';

    const winSlice = metrics.daily.slice(state.visible.start, state.visible.end + 1);
    const shareSpark = sparklineSvg(winSlice.map(x => x.shareOfMarket), css('accent'));
    const inst = metrics.instSummary;

    $('summary-strip').innerHTML = `
      <div class="ff-sum-cell">
        <div class="ff-sum-head">
          <strong>当日净申赎估算</strong>
          <span class="numeric">有效 ${d ? d.validFlow : 0}/${d ? d.totalCount : 0} 只</span>
        </div>
        <div class="ff-sum-main">
          <strong class="ff-sum-val numeric ${tone(d?.flowYuan)}">${fp.val}<small>${fp.unit}</small></strong>
          <span class="ff-sum-tag numeric"><b class="${tone(d?.flowYuan)}">${dirNote}${streakNote}</b></span>
        </div>
        <div class="ff-sum-sub numeric">
          ${[5, 20, 60].map(n => {
            const t = metrics.poolTotals[n];
            return `<span title="近 ${n} 日有效 ${t.validDays}/${t.targetDays} 日">${n}日 <b class="${tone(t.amountYuan)}">${fmtFlowCompact(t.amountYuan)}</b></span>`;
          }).join('')}
        </div>
      </div>

      <div class="ff-sum-cell">
        <div class="ff-sum-head">
          <strong>池成交额 / 占三市比重</strong>
          ${shareSpark}
        </div>
        <div class="ff-sum-main">
          <strong class="ff-sum-val numeric">${fmtAmt(d?.amountYuan)}</strong>
          <span class="ff-sum-tag numeric">占三市 <b>${finite(d?.shareOfMarket) ? num(d.shareOfMarket) + '%' : '—'}</b>${finite(d?.shareRatio20) ? ` (${num(d.shareRatio20)}x)` : ''}</span>
        </div>
        <div class="ff-sum-sub numeric">
          <span>较20日均 <b>${finite(d?.amtRatio20) ? num(d.amtRatio20) + 'x' : '—'}</b></span>
          <span>全市场 <b>${fmtAmt(d?.marketYuan)}</b></span>
        </div>
      </div>

      <div class="ff-sum-cell">
        <div class="ff-sum-head">
          <strong>定期报告 · 机构占比</strong>
          <span>${inst.loaded > 0 ? inst.periodLabel : '未加载'}</span>
        </div>
        <div class="ff-sum-main">
          <strong class="ff-sum-val numeric">${inst.loaded > 0 ? `${num(inst.avgPct, 1)}<small>%</small>` : '—'}</strong>
          <span class="ff-sum-tag numeric">${inst.loaded > 0 ? `${num(inst.minPct, 0)}%–${num(inst.maxPct, 0)}%` : '—'}</span>
        </div>
        <div class="ff-sum-sub numeric">
          <span>${inst.loaded > 0 ? `<b class="up">${inst.incCount}增</b>/<b class="down">${inst.decCount}减</b>` : '<b>—</b>'}</span>
          <span>已载 <b>${inst.loaded}/${inst.total}</b></span>
        </div>
      </div>
    `;
  }

  function renderMembersRail(metrics) {
    const tab = state.memberTab;
    $('members-count-sub').textContent = `${metrics.orderedSids.length}只`;
    $('member-tab').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mtab === tab)));

    // 顶部固定「观察池合计」按钮
    const poolBtn = $('pool-total-btn');
    const isPoolView = state.viewMode === 'pool';
    poolBtn.classList.toggle('selected', isPoolView);
    poolBtn.setAttribute('aria-pressed', String(isPoolView));
    const latest = metrics.latest;
    const poolVal = tab === 'day' ? latest?.flowYuan
      : tab === 'inst' ? null
      : metrics.poolTotals[Number(tab)]?.amountYuan;
    const poolRightText = tab === 'inst'
      ? (metrics.instSummary.loaded > 0 ? `均 ${num(metrics.instSummary.avgPct, 1)}%` : '—')
      : fmtFlow(poolVal);
    const poolRightCls = tab === 'inst' ? '' : tone(poolVal);
    poolBtn.innerHTML = `
      <span class="ff-pt-row">
        <strong>观察池合计</strong>
        <span class="ff-pt-val numeric ${poolRightCls}">${poolRightText}</span>
      </span>
      <span class="ff-pt-sub numeric">
        <span>总规模 ${fmtScale(metrics.totalPoolAssets)}</span>
        <span>${latest ? `有效 ${latest.validFlow}/${latest.totalCount} 只` : '—'}</span>
      </span>`;

    if (!metrics.orderedSids.length) {
      $('member-rail-list').innerHTML = '<div class="ff-event-empty">暂无成员，点顶栏「管理池子」添加</div>';
      $('member-rail-foot').innerHTML = '';
      return;
    }

    const dupTracking = new Set(), seen = new Set();
    metrics.orderedSids.forEach(sid => {
      const t = CATALOG_BY_SID.get(sid)?.tracking;
      if (t && seen.has(t)) dupTracking.add(t);
      if (t) seen.add(t);
    });

    const rowsData = metrics.orderedSids.map(sid => {
      const meta = CATALOG_BY_SID.get(sid);
      const cached = cachedSids.has(sid);
      const row = cached ? ETF_SERIES.get(sid).byDate.get(AS_OF) : null;
      const flowVal = tab === 'day' ? row?.flowYuan
        : tab === 'inst' ? null
        : metrics.memberTotals.get(sid)?.[Number(tab)]?.amountYuan;
      const totalInfo = (tab === 'day' || tab === 'inst') ? null : metrics.memberTotals.get(sid)?.[Number(tab)];
      const inst = reportLoadedSids.has(sid) ? ETF_SERIES.get(sid).institution : null;
      return { sid, meta, cached, row, flowVal, totalInfo, inst };
    });

    const maxAbs = Math.max(1e8, ...rowsData.map(r => finite(r.flowVal) ? Math.abs(r.flowVal) : 0));

    $('member-rail-list').innerHTML = rowsData.map(it => {
      const selected = state.viewMode === 'single' && state.selectedSid === it.sid;
      const label = dupTracking.has(it.meta.tracking) ? it.meta.short : it.meta.short;
      const scaleText = it.row ? fmtScale(it.row.assetsYuan) : '未下载';

      if (tab === 'inst') {
        const inst = it.inst;
        const barW = inst ? inst.instPct : 0;
        const title = inst
          ? `${it.meta.name} · ${inst.periodLabel} 机构占比 ${num(inst.instPct, 1)}%（较上期 ${signedNum(inst.pctDelta, 1)}pp · 份额 ${fmtPct(inst.changeRatioPct)}）`
          : `${it.meta.name} · 尚未加载定期报告`;
        return `<button type="button" class="ff-mr-item${selected ? ' selected' : ''}" data-select-sid="${esc(it.sid)}" title="${esc(title)}">
          <span class="ff-mr-top">
            <span class="ff-mr-name">${esc(label)}</span>
            <span class="ff-mr-num numeric">${inst ? `${num(inst.instPct, 1)}%` : '—'}</span>
          </span>
          <span class="ff-mr-meta numeric">
            <span class="ff-mr-meta-left">${esc(it.meta.code)} · <span class="ff-mr-scale">${scaleText}</span></span>
            <span>${inst ? `<span class="${tone(inst.changeRatioPct)}">${fmtPct(inst.changeRatioPct)}</span> <a class="ff-inst-link" href="${esc(inst.url)}" target="_blank" rel="noreferrer" data-stop-row title="打开定期报告原文">↗</a>` : '未加载'}</span>
          </span>
          <span class="ff-mr-bar"><i class="fill inst" style="width:${barW}%"></i></span>
        </button>`;
      }

      const pctW = finite(it.flowVal) ? Math.min(50, Math.abs(it.flowVal) / maxAbs * 48) : 0;
      const cls = tone(it.flowVal);
      const isHot = tab === 'day' && finite(it.row?.ratio20) && it.row.ratio20 >= 2.0;
      const rightMeta = !it.cached ? '未下载'
        : isHot ? `<span class="ff-mt-hot">${num(it.row.ratio20, 1)}x</span>`
        : tab === 'day' && it.row ? `<span class="${tone(it.row.premiumPct)}">${fmtPct(it.row.premiumPct)}</span>`
        : it.totalInfo ? `${it.totalInfo.validDays}/${it.totalInfo.targetDays}日` : '—';
      const title = !it.cached ? `${it.meta.name} · 尚未下载本地数据`
        : tab === 'day' ? `${it.meta.name} · 规模 ${scaleText} · 成交额 ${fmtAmt(it.row.amountYuan)}（${it.row.ratio20 ?? '—'}x）· 折溢价 ${fmtPct(it.row.premiumPct)}`
        : `${it.meta.name} · 规模 ${scaleText} · 近 ${tab} 日有效 ${it.totalInfo.validDays}/${it.totalInfo.targetDays} 日`;

      return `<button type="button" class="ff-mr-item${selected ? ' selected' : ''}" data-select-sid="${esc(it.sid)}" title="${esc(title)}">
        <span class="ff-mr-top">
          <span class="ff-mr-name">${esc(label)}</span>
          <span class="ff-mr-num numeric ${cls}">${fmtFlow(it.flowVal)}</span>
        </span>
        <span class="ff-mr-meta numeric">
          <span class="ff-mr-meta-left">${esc(it.meta.code)} · <span class="ff-mr-scale">${scaleText}</span></span>
          <span>${rightMeta}</span>
        </span>
        <span class="ff-mr-bar"><i class="mid"></i>${pctW > 0 ? `<i class="fill ${cls}" style="width:${pctW.toFixed(1)}%"></i>` : ''}</span>
      </button>`;
    }).join('');

    $('member-rail-foot').innerHTML = tab === 'inst'
      ? '<span>26中报 · 含联接归并</span><span>点击切单只图</span>'
      : `<span>${tab === 'day' ? '角标为≥2x放量' : `近${tab}日累计`}</span><span>点击切单只图</span>`;
  }

  // ---------- 8. 右侧通顶：年度 12 个月双向联动索引 + 倒序按月分组时间轴 ----------
  function filteredEvents() {
    const startDate = CALENDAR[state.visible.start];
    const endDate = CALENDAR[state.visible.end];
    const yPrefix = state.indexYear + '-';
    return eventsStore
      .map(ev => ({ ...ev, ...alignEventToTradingDay(ev.date) }))
      .sort((a, b) => b.date.localeCompare(a.date))
      .filter(ev => ev.date.startsWith(yPrefix))
      .filter(ev => !state.eventTag || ev.tag === state.eventTag)
      .filter(ev => !state.starOnly || !!ev.starred)
      .filter(ev => state.eventScope === 'year' || (ev.tradingDate && ev.tradingDate >= startDate && ev.tradingDate <= endDate));
  }

  function setActiveMonthHighlight(ym) {
    if (state.activeMonthYm === ym) return;
    state.activeMonthYm = ym;
    $('month-grid').querySelectorAll('button[data-month-ym]').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.monthYm === ym);
    });
    $('month-filter-hint').textContent = ym ? `当前浏览 ${ym.slice(0, 4)}年${Number(ym.slice(5, 7))}月` : '';
  }

  function groupOffsetInFeed(feed, group) {
    return group.getBoundingClientRect().top - feed.getBoundingClientRect().top + feed.scrollTop;
  }

  function syncActiveMonthFromScroll() {
    if (Date.now() < state.scrollSpyLockUntil) return;
    const feed = $('event-list');
    const groups = [...feed.querySelectorAll('.ff-month-group[data-group-ym]')];
    if (!groups.length) { setActiveMonthHighlight(null); return; }
    // 滑到底部时直接点亮最下方那个月，确保最早的月份也能自然点亮
    const atBottom = feed.scrollHeight - feed.clientHeight - feed.scrollTop <= 14;
    if (atBottom) {
      setActiveMonthHighlight(groups[groups.length - 1].dataset.groupYm);
      return;
    }
    const anchorY = feed.scrollTop + 34;
    let current = groups[0].dataset.groupYm;
    for (const g of groups) {
      if (groupOffsetInFeed(feed, g) <= anchorY) current = g.dataset.groupYm;
      else break;
    }
    setActiveMonthHighlight(current);
  }

  /** 点击某月 → 列表平滑跳转到该月最新（时间上最后）一条记录，同时点亮该月 */
  function scrollToMonth(ym, instant = false) {
    const feed = $('event-list');
    const group = feed.querySelector(`.ff-month-group[data-group-ym="${ym}"]`);
    if (!group) return;
    state.scrollSpyLockUntil = instant ? 0 : Date.now() + 700;
    setActiveMonthHighlight(ym);
    const targetTop = Math.max(0, groupOffsetInFeed(feed, group) - 4);
    if (instant) feed.scrollTop = targetTop;
    else feed.scrollTo({ top: targetTop, behavior: 'smooth' });
    const latestCard = group.querySelector('.ff-event-card');
    if (latestCard && !instant) {
      latestCard.classList.remove('flash');
      void latestCard.offsetWidth;
      latestCard.classList.add('flash');
    }
  }

  function renderYearIndex(list) {
    $('event-tag-filter').querySelectorAll('button[data-tag]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tag === state.eventTag)));
    $('star-only-filter').setAttribute('aria-pressed', String(state.starOnly));
    $('events-scope').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.escope === state.eventScope)));

    const y = state.indexYear;
    $('year-label').textContent = `${y} 年`;

    const monthStats = Array.from({ length: 12 }, () => ({ count: 0, hasStar: false, titles: [] }));
    list.forEach(ev => {
      const mIdx = Number(ev.date.slice(5, 7)) - 1;
      if (mIdx < 0 || mIdx > 11) return;
      monthStats[mIdx].count++;
      if (ev.starred) monthStats[mIdx].hasStar = true;
      monthStats[mIdx].titles.push(`${ev.date}${ev.starred ? ' ★' : ''} ${ev.title}`);
    });

    const firstYm = list[0]?.date.slice(0, 7) || null;
    if (!state.activeMonthYm || !list.some(ev => ev.date.startsWith(state.activeMonthYm))) {
      state.activeMonthYm = firstYm;
    }

    $('month-grid').innerHTML = monthStats.map((st, idx) => {
      const m = idx + 1;
      const ym = `${y}-${String(m).padStart(2, '0')}`;
      const active = state.activeMonthYm === ym;
      const dot = st.hasStar ? '<i class="ff-dot-star"></i>' : st.count > 0 ? '<i class="ff-dot-plain"></i>' : '';
      const tip = st.count ? `${ym}（${st.count} 条，点击跳至该月最新记录）：\n` + st.titles.join('\n') : `${ym} 暂无记录`;
      return `<button type="button" class="ff-month-cell numeric${st.count ? ' has-event' : ' empty'}${st.hasStar ? ' has-star' : ''}${active ? ' active' : ''}" data-month-ym="${ym}"${st.count ? '' : ' disabled'} title="${esc(tip)}">${m}月${dot}</button>`;
    }).join('');
    $('month-filter-hint').textContent = state.activeMonthYm ? `当前浏览 ${state.activeMonthYm.slice(0, 4)}年${Number(state.activeMonthYm.slice(5, 7))}月` : '';
  }

  function renderEventFeed() {
    const feed = $('event-list');
    const prevScrollTop = feed.scrollTop;
    const list = filteredEvents();
    renderYearIndex(list);
    $('events-count-sub').textContent = `${state.indexYear}年 · ${list.length} 条`;

    if (!list.length) {
      feed.innerHTML = `<div class="ff-event-empty">${state.indexYear} 年当前筛选下暂无大事记，点右上角「+ 记大事」记录</div>`;
      return;
    }

    // 按月份倒序分组（12月 → 11月 → … → 1月），月内同样按日期倒序
    const groups = [];
    const byYm = new Map();
    list.forEach(ev => {
      const ym = ev.date.slice(0, 7);
      if (!byYm.has(ym)) {
        const entry = { ym, monthNum: Number(ym.slice(5, 7)), items: [] };
        byYm.set(ym, entry);
        groups.push(entry);
      }
      byYm.get(ym).items.push(ev);
    });

    feed.innerHTML = groups.map(g => `
      <section class="ff-month-group" data-group-ym="${g.ym}" aria-label="${g.ym} 大事记">
        <div class="ff-month-heading numeric">
          <span>${g.monthNum}月</span>
          <small>${g.items.length} 条</small>
          <span class="ff-month-heading-line" aria-hidden="true"></span>
        </div>
        <div class="ff-month-cards">
          ${g.items.map(ev => {
            const active = state.pinnedDate && ev.tradingDate === state.pinnedDate;
            const footLeft = ev.shifted
              ? `<span class="ff-event-offday" title="休市日发布，图上已自动顺延至下个交易日 ${ev.tradingDate || '无'}">休市 · 顺延至 ${ev.tradingDate || '—'}</span>`
              : `<span>${ev.tradingDate ? `对应交易日 ${ev.tradingDate}` : '超出图表日期'}</span>`;
            return `<article class="ff-event-card${ev.starred ? ' starred' : ''}${active ? ' active' : ''}" data-jump-event="${esc(ev.id)}" data-event-ym="${g.ym}">
              <div class="ff-event-top">
                <span class="ff-event-date numeric">${esc(ev.date)}</span>
                ${ev.tag ? `<span class="ff-event-tag">${esc(ev.tag)}</span>` : ''}
                <span class="ff-event-ops">
                  <button type="button" class="ff-icon-btn star-btn${ev.starred ? ' on' : ''}" data-star-event="${esc(ev.id)}" data-stop-row title="${ev.starred ? '取消复盘标星' : '事后复盘标星为关键节点'}" aria-pressed="${!!ev.starred}">${ev.starred ? '★' : '☆'}</button>
                  <button type="button" class="ff-icon-btn" data-edit-event="${esc(ev.id)}" data-stop-row title="编辑此条">编辑</button>
                  <button type="button" class="ff-icon-btn del-btn" data-delete-event="${esc(ev.id)}" data-stop-row title="删除此条记录">删除</button>
                </span>
              </div>
              <div class="ff-event-title">${esc(ev.title)}</div>
              ${ev.note ? `<div class="ff-event-note">${esc(ev.note)}</div>` : ''}
              <div class="ff-event-foot">
                ${footLeft}
                ${ev.url ? `<a class="ff-event-link" href="${esc(ev.url)}" target="_blank" rel="noreferrer" data-stop-row>查看原文 ↗</a>` : '<span>无链接</span>'}
              </div>
            </article>`;
          }).join('')}
        </div>
      </section>
    `).join('');

    feed.scrollTop = Math.min(prevScrollTop, Math.max(0, feed.scrollHeight - feed.clientHeight));
    syncActiveMonthFromScroll();
  }

  // ---------- 9. 底部默认折叠的逐日核对表 ----------
  function renderAuditTable(metrics) {
    const targetDate = state.pinnedDate || AS_OF;
    const poolDay = metrics.byDate.get(targetDate);
    $('audit-date-meta').textContent = state.pinnedDate ? `已锁定 ${targetDate} · 12列原始字段与折算核验` : `最新收盘 ${targetDate} · 12列原始字段与折算核验`;
    $('audit-summary-meta').innerHTML = poolDay
      ? `池净申赎 <strong class="numeric ${tone(poolDay.flowYuan)}">${fmtFlow(poolDay.flowYuan)}</strong> · 有效 ${poolDay.validFlow}/${poolDay.totalCount} 只`
      : '—';

    const ordered = sortedMembers(activePool(), targetDate);
    if (!ordered.length) {
      $('audit-tbody').innerHTML = '<tr><td colspan="12" style="text-align:center;color:var(--muted);padding:16px">当前观察池暂无成员</td></tr>';
      return;
    }

    $('audit-tbody').innerHTML = ordered.map(sid => {
      const meta = CATALOG_BY_SID.get(sid);
      const cached = cachedSids.has(sid);
      const row = cached ? ETF_SERIES.get(sid).byDate.get(targetDate) : null;
      const selected = state.viewMode === 'single' && state.selectedSid === sid;
      const statusHtml = !cached ? '<span style="color:var(--muted)">未下载</span>'
        : row?.convLabel ? `<span class="ff-conv-pill">${esc(row.convLabel)}</span>` : '—';
      const detailUrl = 'stock-query-sketch.html?etf=' + encodeURIComponent(meta.code);

      return `<tr class="${selected ? 'selected' : ''}" data-select-sid="${esc(sid)}">
        <td><div class="ff-audit-name"><strong>${esc(meta.name)}</strong><small class="numeric">${esc(meta.sid)} · ${esc(meta.tracking)}</small></div></td>
        <td class="numeric">${row ? fmtScale(row.assetsYuan) : '—'}</td>
        <td class="numeric">${row ? num(row.close, 3) : '—'}</td>
        <td class="numeric">${row ? num(row.unitNav, 4) : '—'}</td>
        <td class="numeric ${tone(row?.premiumPct)}">${row ? fmtPct(row.premiumPct) : '—'}</td>
        <td class="numeric">${row ? `${fmtAmt(row.amountYuan)} <span style="color:var(--muted)">(${row.ratio20 ? num(row.ratio20, 1) + 'x' : '—'})</span>` : '—'}</td>
        <td class="numeric">${row ? fmtShares(row.shares) : '—'}</td>
        <td class="numeric">${row ? fmtSignedShares(row.rawDiff) : '—'}</td>
        <td class="numeric ${tone(row?.compDiff)}">${row ? fmtSignedShares(row.compDiff) : '—'}</td>
        <td class="numeric ${tone(row?.flowYuan)}" style="font-weight:600">${row ? fmtFlow(row.flowYuan) : '—'}</td>
        <td>${statusHtml}</td>
        <td><a class="ff-row-link" href="${detailUrl}" data-stop-row>详情 ↗</a></td>
      </tr>`;
    }).join('');
  }

  // ---------- 10. 固定 30px 读数条 & 主图 ----------
  function eventsOnTradingDay(date) {
    return eventsStore.filter(ev => alignEventToTradingDay(ev.date).tradingDate === date);
  }

  function renderPinBar(metrics) {
    const date = state.pinnedDate || state.hoverDate || CALENDAR[state.visible.end];
    const bar = $('pin-bar');
    bar.dataset.pinned = String(!!state.pinnedDate);

    const dayEvents = eventsOnTradingDay(date);
    const chip = $('pin-event-chip');
    if (dayEvents.length) {
      chip.hidden = false;
      chip.textContent = dayEvents.length > 1 ? `● ${dayEvents.length}条大事：${dayEvents[0].title}` : `● ${dayEvents[0].title}`;
      chip.dataset.eventDate = date;
      chip.title = dayEvents.map(e => `${e.date} ${e.title}`).join('\n');
    } else chip.hidden = true;

    const head = state.pinnedDate
      ? `<span class="pin-tag">● 已锁定 ${date}</span>`
      : `<span class="pin-date-muted">${date}</span>`;

    if (state.viewMode === 'pool') {
      const d = metrics.byDate.get(date);
      if (!d) { $('pin-info').textContent = '—'; return; }
      $('pin-info').innerHTML = `${head}
        <span>净申赎 <strong class="${tone(d.flowYuan)}">${fmtFlow(d.flowYuan)}</strong></span>
        <span class="muted">${d.validFlow}/${d.totalCount}只</span>
        <span>成交 <strong>${fmtAmt(d.amountYuan)}</strong><span class="muted">(${finite(d.amtRatio20) ? num(d.amtRatio20) + 'x' : '—'})</span></span>
        <span>占三市 <strong>${finite(d.shareOfMarket) ? num(d.shareOfMarket) + '%' : '—'}</strong></span>
        <span class="muted">全市场 ${fmtAmt(d.marketYuan)}</span>`;
    } else {
      const sid = ensureSelectedSid();
      const meta = CATALOG_BY_SID.get(sid);
      const cached = sid && cachedSids.has(sid);
      const row = cached ? ETF_SERIES.get(sid).byDate.get(date) : null;
      if (!row) {
        $('pin-info').innerHTML = `${head} <span>${esc(meta?.name || '—')}</span> <span class="muted">暂无本地日值</span>`;
        return;
      }
      $('pin-info').innerHTML = `${head}
        <span>收 <strong>${num(row.close, 3)}</strong></span>
        <span>折溢价 <strong class="${tone(row.premiumPct)}">${fmtPct(row.premiumPct)}</strong></span>
        <span>份额 <strong>${fmtShares(row.shares)}</strong></span>
        <span>净申赎 <strong class="${tone(row.flowYuan)}">${fmtFlow(row.flowYuan)}</strong></span>
        <span>成交 <strong>${fmtAmt(row.amountYuan)}</strong><span class="muted">(${row.ratio20 ? num(row.ratio20) + 'x' : '—'})</span></span>
        ${row.convLabel ? `<span class="ff-conv-pill">${esc(row.convLabel)}</span>` : ''}`;
    }
  }

  function renderToolbarState() {
    const sid = ensureSelectedSid();
    const meta = sid ? CATALOG_BY_SID.get(sid) : null;
    if (state.viewMode === 'pool') {
      $('chart-active-title').textContent = '观察池合计';
      $('chart-active-sub').textContent = `${activePool().members.length}只`;
    } else {
      $('chart-active-title').textContent = meta ? meta.short : '单只深度';
      $('chart-active-sub').textContent = meta ? meta.code : '';
    }
    $('pool-sub-layer').hidden = state.viewMode !== 'pool';
    $('single-sub-layer').hidden = state.viewMode !== 'single';
    $('range-control').querySelectorAll('button[data-range]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.range === state.rangeKey)));
    $('range-popover').classList.toggle('has-active', state.rangeKey === null);
    $('range-start').min = CALENDAR[0]; $('range-start').max = AS_OF;
    $('range-end').min = CALENDAR[0]; $('range-end').max = AS_OF;
    $('range-start').value = CALENDAR[state.visible.start];
    $('range-end').value = CALENDAR[state.visible.end];
    $('chart-window-span').textContent = `窗口：${CALENDAR[state.visible.start]} 至 ${CALENDAR[state.visible.end]}`;
  }

  function buildEventMarkPoints(valuesForY) {
    if (state.eventMarkerMode === 'none') return [];
    const grouped = new Map();
    eventsStore.forEach(ev => {
      if (state.eventMarkerMode === 'starred' && !ev.starred) return;
      const { tradingDate } = alignEventToTradingDay(ev.date);
      if (!tradingDate) return;
      if (!grouped.has(tradingDate)) grouped.set(tradingDate, []);
      grouped.get(tradingDate).push(ev);
    });
    const pts = [];
    grouped.forEach((evs, date) => {
      const idx = CAL_INDEX.get(date);
      if (idx == null) return;
      const y = valuesForY(idx);
      if (y == null) return;
      const hasStar = evs.some(e => e.starred);
      pts.push({
        coord: [date, y],
        value: hasStar ? '★' : (evs.length > 1 ? String(evs.length) : ''),
        eventDate: date,
        symbol: hasStar ? 'pin' : 'circle',
        symbolSize: hasStar ? 23 : 10,
        itemStyle: hasStar
          ? { color: css('accent'), borderColor: css('surface'), borderWidth: 1.2 }
          : { color: css('surface'), borderColor: css('accent'), borderWidth: 2 },
        label: { show: hasStar || evs.length > 1, color: hasStar ? css('surface') : css('accent'), fontSize: hasStar ? 9 : 8, fontWeight: 600, offset: hasStar ? [0, -1] : [0, 0] }
      });
    });
    return pts;
  }

  function computePoolCumSeries(metrics) {
    const cumSeries = new Array(CALENDAR.length).fill(null);
    let acc = 0, broken = false;
    for (let i = state.visible.start; i <= state.visible.end; i++) {
      const d = metrics.daily[i];
      if (!d.completeFlow || !finite(d.flowYuan)) { broken = true; cumSeries[i] = null; continue; }
      if (broken) { cumSeries[i] = null; continue; }
      acc += d.flowYuan / 1e8;
      cumSeries[i] = Number(acc.toFixed(2));
    }
    return cumSeries;
  }

  function buildChartOptions(metrics) {
    const muted = css('muted'), line = css('line'), surface = css('surface');
    const up = css('up'), down = css('down'), accent = css('accent'), barColor = css('bar'), gold = css('ma5');
    const fontSize = 10;
    const h = (chart && chart.getHeight()) || $('main-chart').clientHeight || 492;
    const body = Math.max(220, h - 98);
    const topH = Math.round(body * 0.59);
    const botH = body - topH;
    const grid = [
      { left: 32, right: 36, top: 20, height: topH },
      { left: 32, right: 36, top: 48 + topH, height: botH }
    ];
    const pinLine = state.pinnedDate
      ? [{ xAxis: state.pinnedDate, label: { show: false }, lineStyle: { color: accent, type: 'solid', width: 1.5, opacity: 0.85 } }]
      : [];
    const zoom = { xAxisIndex: [0, 1], filterMode: 'filter', startValue: state.visible.start, endValue: state.visible.end, minValueSpan: 10 };
    const pointerLabel = { color: surface, backgroundColor: muted };

    let series = [], yAxes = [], titles = [], legendHtml = '', tooltipFmt;

    if (state.viewMode === 'pool') {
      const cumSeries = computePoolCumSeries(metrics);
      const evPoints = buildEventMarkPoints(idx => {
        const d = metrics.daily[idx];
        return finite(d?.flowYuan) ? Number((d.flowYuan / 1e8).toFixed(2)) : 0;
      });

      const sub = state.poolSubLayer;
      let botSubtitle = '', botYAxes = [], botSeries = [];
      if (sub === 'turnover-share') {
        botSubtitle = '观察池成交额（左 · 亿元）与占全市场三市比重（右 · %）';
        botYAxes = [
          { type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } },
          { type: 'value', gridIndex: 1, position: 'right', splitNumber: 2, axisLabel: { color: gold, fontSize, margin: 4, formatter: v => v.toFixed(1) + '%' }, splitLine: { show: false } }
        ];
        botSeries = [
          {
            id: 'pool-amt', name: '池成交额', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, barMaxWidth: 11,
            data: metrics.daily.map(d => finite(d.amountYuan) ? Number((d.amountYuan / 1e8).toFixed(2)) : null),
            itemStyle: { color: barColor, opacity: 0.72 },
            markLine: { symbol: 'none', silent: true, data: pinLine }
          },
          {
            id: 'pool-share', name: '占三市比重', type: 'line', xAxisIndex: 1, yAxisIndex: 3, showSymbol: false, connectNulls: false,
            data: metrics.daily.map(d => finite(d.shareOfMarket) ? Number(d.shareOfMarket.toFixed(2)) : null),
            lineStyle: { color: gold, width: 1.5 }, itemStyle: { color: gold }
          }
        ];
        legendHtml = `<span class="ff-legend-items">
          <span class="ff-legend-item"><i class="ff-swatch" style="background:${up}"></i>净申购</span>
          <span class="ff-legend-item"><i class="ff-swatch" style="background:${down}"></i>净赎回</span>
          <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${accent}"></i>区间累计(右轴·亿)</span>
          <span class="ff-legend-item"><i class="ff-swatch" style="background:${barColor}"></i>池成交额</span>
          <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${gold}"></i>占三市比重(%)</span>
          ${state.eventMarkerMode !== 'none' ? '<span class="ff-legend-item"><i class="ff-swatch-dot"></i>标星/大事</span>' : ''}
        </span><span>缺失不按零计</span>`;
      } else {
        const idxSid = sub.replace('index-', '');
        const idxObj = INDICES[idxSid] || INDICES['000001.SH'];
        botSubtitle = `对照基准：${idxObj.name} 收盘点位（垂直对照越跌越买 / 拉高派发）`;
        botYAxes = [
          { type: 'value', gridIndex: 1, position: 'right', scale: true, splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } }
        ];
        botSeries = [
          {
            id: 'ref-index', name: idxObj.name, type: 'line', xAxisIndex: 1, yAxisIndex: 2, showSymbol: false,
            data: CALENDAR.map(d => idxObj.closeByDate.get(d)),
            lineStyle: { color: gold, width: 1.6 }, itemStyle: { color: gold },
            areaStyle: { color: gold, opacity: 0.08 },
            markLine: { symbol: 'none', silent: true, data: pinLine }
          }
        ];
        legendHtml = `<span class="ff-legend-items">
          <span class="ff-legend-item"><i class="ff-swatch" style="background:${up}"></i>净申购</span>
          <span class="ff-legend-item"><i class="ff-swatch" style="background:${down}"></i>净赎回</span>
          <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${accent}"></i>区间累计(亿)</span>
          <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${gold}"></i>${esc(idxObj.name)}</span>
        </span><span>同轴对照大盘与大资金净申赎节奏</span>`;
      }

      titles = [
        { text: '观察池每日净申赎估算（左 · 亿元）与区间累计（右 · 亿元）', left: 32, top: 2, textStyle: { color: muted, fontSize, fontWeight: 500 } },
        { text: botSubtitle, left: 32, top: grid[1].top - 18, textStyle: { color: muted, fontSize, fontWeight: 500 } }
      ];
      yAxes = [
        { type: 'value', gridIndex: 0, position: 'left', splitNumber: 4, axisLabel: { color: muted, fontSize, margin: 4, formatter: v => (v > 0 ? '+' : '') + v }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.5 } } },
        { type: 'value', gridIndex: 0, position: 'right', splitNumber: 4, axisLabel: { color: accent, fontSize, margin: 4, formatter: v => (v > 0 ? '+' : '') + v }, splitLine: { show: false } },
        ...botYAxes
      ];
      series = [
        {
          id: 'pool-flow', name: '每日净申赎', type: 'bar', xAxisIndex: 0, yAxisIndex: 0, barMaxWidth: 11,
          data: metrics.daily.map(d => finite(d.flowYuan) ? { value: Number((d.flowYuan / 1e8).toFixed(2)), itemStyle: { color: d.flowYuan >= 0 ? up : down, opacity: 0.85 } } : null),
          markLine: { symbol: 'none', silent: true, data: [{ yAxis: 0, label: { show: false }, lineStyle: { color: muted, width: 1, type: 'solid', opacity: 0.55 } }, ...pinLine] },
          markPoint: { data: evPoints }
        },
        {
          id: 'pool-cum', name: '区间累计', type: 'line', xAxisIndex: 0, yAxisIndex: 1, showSymbol: false, connectNulls: false,
          data: cumSeries, lineStyle: { color: accent, width: 1.8 }, itemStyle: { color: accent }
        },
        ...botSeries
      ];
      tooltipFmt = idx => {
        const d = metrics.daily[idx];
        if (!d) return '';
        const evs = eventsOnTradingDay(d.date);
        const evLine = evs.length ? `<br><span style="color:${accent}">● 大事：${esc(evs[0].title)}</span>` : '';
        return `<div style="line-height:1.65"><strong>${d.date}</strong> · 有效 ${d.validFlow}/${d.totalCount} 只<br>
          当日净申赎：<b class="${tone(d.flowYuan)}">${fmtFlow(d.flowYuan)}</b> · 区间累计：<b>${cumSeries[idx] != null ? signedNum(cumSeries[idx]) + '亿' : '—'}</b><br>
          池成交额：<b>${fmtAmt(d.amountYuan)}</b> (${finite(d.amtRatio20) ? num(d.amtRatio20) + 'x' : '—'}) · 占三市：<b>${finite(d.shareOfMarket) ? num(d.shareOfMarket) + '%' : '—'}</b><br>
          全市场成交：<b>${fmtAmt(d.marketYuan)}</b>${evLine}
          <br><span style="color:${muted};font-size:10px">单击锁定此交易日</span></div>`;
      };
    } else {
      const sid = ensureSelectedSid();
      const meta = CATALOG_BY_SID.get(sid);
      const cached = sid && cachedSids.has(sid);
      if (!cached) {
        $('chart-legend').innerHTML = `<span>${esc(meta?.name || '')} 尚未下载本地日值，请点击右上角「更新数据」补齐</span>`;
        return null;
      }
      const rows = ETF_SERIES.get(sid).rows;
      const convLines = rows.filter(r => r.convLabel).map(r => ({
        xAxis: r.date,
        lineStyle: { color: css('warning'), type: 'dashed', width: 1.2 },
        label: { show: true, position: 'insideMiddleTop', rotate: 0, distance: 6, formatter: r.convLabel, color: css('warning'), fontSize: 10, backgroundColor: surface, padding: [1, 4], borderRadius: 2 }
      }));
      const evPoints = buildEventMarkPoints(idx => Number((rows[idx].shares / 1e8).toFixed(2)));

      const sub = state.singleSubLayer;
      let botSubtitle = '', botSeries = [], botYAxes = [];
      if (sub === 'flow') {
        botSubtitle = `${meta.short} · 每日净申赎估算（亿元 · 红申购 / 绿赎回）`;
        botYAxes = [{ type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } }];
        botSeries = [{
          id: 's-flow', name: '净申赎估算', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, barMaxWidth: 11,
          data: rows.map(r => finite(r.flowYuan) ? { value: Number((r.flowYuan / 1e8).toFixed(2)), itemStyle: { color: r.flowYuan >= 0 ? up : down, opacity: 0.85 } } : null),
          markLine: { symbol: 'none', silent: true, data: pinLine }
        }];
      } else if (sub === 'diff') {
        botSubtitle = `${meta.short} · 可比份额差（亿份 · 已剔除折算）`;
        botYAxes = [{ type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } }];
        botSeries = [{
          id: 's-diff', name: '可比份额差', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, barMaxWidth: 11,
          data: rows.map(r => finite(r.compDiff) ? { value: Number((r.compDiff / 1e8).toFixed(2)), itemStyle: { color: r.compDiff >= 0 ? up : down, opacity: 0.85 } } : null),
          markLine: { symbol: 'none', silent: true, data: pinLine }
        }];
      } else if (sub === 'turnover') {
        botSubtitle = `${meta.short} · 场内成交额与 20 日均额线（亿元）`;
        const ma20 = rows.map((_, i) => i < 19 ? null : Number((rows.slice(i - 19, i + 1).reduce((s, r) => s + r.amountYuan, 0) / 20 / 1e8).toFixed(2)));
        botYAxes = [{ type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } }];
        botSeries = [
          { id: 's-amt', name: '成交额', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, barMaxWidth: 11, data: rows.map(r => Number((r.amountYuan / 1e8).toFixed(2))), itemStyle: { color: barColor, opacity: 0.72 }, markLine: { symbol: 'none', silent: true, data: pinLine } },
          { id: 's-ma20', name: '20日均额', type: 'line', xAxisIndex: 1, yAxisIndex: 2, showSymbol: false, data: ma20, lineStyle: { color: gold, width: 1.4 }, itemStyle: { color: gold } }
        ];
      } else {
        botSubtitle = `${meta.short} · 收盘折溢价率（% · 红溢价 / 绿折价）`;
        botYAxes = [{ type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { color: muted, fontSize, margin: 4, formatter: v => v.toFixed(2) + '%' }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.45 } } }];
        botSeries = [{
          id: 's-prem', name: '折溢价率', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, barMaxWidth: 11,
          data: rows.map(r => ({ value: r.premiumPct, itemStyle: { color: r.premiumPct >= 0 ? up : down, opacity: 0.82 } })),
          markLine: { symbol: 'none', silent: true, data: pinLine }
        }];
      }

      titles = [
        { text: `${meta.name} (${meta.sid}) · 总份额（蓝左 · 亿份）与收盘价（金右 · 元）`, left: 32, top: 2, textStyle: { color: muted, fontSize, fontWeight: 500 } },
        { text: botSubtitle, left: 32, top: grid[1].top - 18, textStyle: { color: muted, fontSize, fontWeight: 500 } }
      ];
      yAxes = [
        { type: 'value', gridIndex: 0, position: 'left', scale: true, splitNumber: 4, axisLabel: { color: accent, fontSize, margin: 4 }, splitLine: { lineStyle: { color: line, type: 'dashed', opacity: 0.5 } } },
        { type: 'value', gridIndex: 0, position: 'right', scale: true, splitNumber: 4, axisLabel: { color: gold, fontSize, margin: 4, formatter: v => v.toFixed(2) }, splitLine: { show: false } },
        ...botYAxes
      ];
      series = [
        {
          id: 's-shares', name: '总份额', type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false,
          data: rows.map(r => Number((r.shares / 1e8).toFixed(2))),
          lineStyle: { color: accent, width: 2 }, itemStyle: { color: accent },
          markLine: { symbol: 'none', silent: true, data: [...convLines, ...pinLine] },
          markPoint: { data: evPoints }
        },
        { id: 's-close', name: '收盘价', type: 'line', xAxisIndex: 0, yAxisIndex: 1, showSymbol: false, data: rows.map(r => r.close), lineStyle: { color: gold, width: 1.7 }, itemStyle: { color: gold } },
        ...botSeries
      ];
      legendHtml = `<span class="ff-legend-items">
        <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${accent}"></i>总份额(亿份)</span>
        <span class="ff-legend-item"><i class="ff-swatch-line" style="background:${gold}"></i>收盘价(元)</span>
        ${state.eventMarkerMode !== 'none' ? '<span class="ff-legend-item"><i class="ff-swatch-dot"></i>标星/大事</span>' : ''}
      </span><span>观察“价跌份额涨”背离 · 点「观察池合计」返回</span>`;

      tooltipFmt = idx => {
        const r = rows[idx];
        if (!r) return '';
        const evs = eventsOnTradingDay(r.date);
        const evLine = evs.length ? `<br><span style="color:${accent}">● 大事：${esc(evs[0].title)}</span>` : '';
        return `<div style="line-height:1.65"><strong>${r.date}</strong> · ${esc(meta.short)} (${meta.code})<br>
          总份额：<b>${fmtShares(r.shares)}</b> · 规模：<b>${fmtScale(r.assetsYuan)}</b><br>
          净申赎：<b class="${tone(r.flowYuan)}">${fmtFlow(r.flowYuan)}</b> · 成交：<b>${fmtAmt(r.amountYuan)}</b> (${r.ratio20 ? num(r.ratio20) + 'x' : '—'})<br>
          收盘：<b>${num(r.close, 3)}</b> · 净值：<b>${num(r.unitNav, 4)}</b> · 折溢价：<b class="${tone(r.premiumPct)}">${fmtPct(r.premiumPct)}</b>
          ${r.convLabel ? `<br><span style="color:${css('warning')}">★ ${esc(r.convLabel)}</span>` : ''}${evLine}
          <br><span style="color:${muted};font-size:10px">单击锁定此交易日</span></div>`;
      };
    }

    $('chart-legend').innerHTML = legendHtml;

    return {
      animation: false,
      backgroundColor: 'transparent',
      textStyle: { fontFamily: css('font') },
      grid,
      title: titles,
      xAxis: [0, 1].map(i => ({
        type: 'category', gridIndex: i, data: CALENDAR, boundaryGap: true,
        axisLine: { lineStyle: { color: line } }, axisTick: { show: false },
        axisLabel: { show: i === 1, color: muted, fontSize, hideOverlap: true, formatter: v => v.slice(2).replaceAll('-', '/') },
        axisPointer: { label: { ...pointerLabel, show: !state.pinnedDate && i === 1 } }
      })),
      yAxis: yAxes,
      axisPointer: { show: !state.pinnedDate, link: [{ xAxisIndex: 'all' }], lineStyle: { color: muted, type: 'dashed', width: 1 } },
      tooltip: {
        show: !state.pinnedDate, trigger: 'axis', triggerOn: 'mousemove', confine: true, transitionDuration: 0,
        backgroundColor: surface, borderColor: line, padding: 9, textStyle: { color: css('text'), fontSize: 11 },
        axisPointer: { type: 'cross', crossStyle: { color: muted, width: 1 } },
        formatter: params => {
          const idx = params[0]?.dataIndex;
          if (!Number.isInteger(idx) || state.pinnedDate) return '';
          if (state.hoverDate !== CALENDAR[idx]) {
            state.hoverDate = CALENDAR[idx];
            renderPinBar(currentMetrics);
          }
          return tooltipFmt(idx);
        }
      },
      dataZoom: [
        { ...zoom, id: 'slider', type: 'slider', bottom: 4, height: 18, left: 32, right: 36, borderColor: line, backgroundColor: css('sidebar'), fillerColor: css('accent-soft'), handleStyle: { color: surface, borderColor: css('accent-line') }, moveHandleSize: 0, showDetail: false, brushSelect: false }
      ],
      series
    };
  }

  let unbindChartWheel = null;
  let chartResizeObs = null;

  function bindChartDateRangeWheel(host, chartInst) {
    const sliderZonePx = 28, leftPad = 32, rightPad = 36, minSpanCfg = 10, pinchSensitivity = 0.0045;
    let accumX = 0, lastHorizontalTs = 0, pinch = null, safariGesture = null;
    const resolveBound = (val, pct, fallback) => {
      const last = CALENDAR.length - 1;
      if (typeof val === 'string') { const idx = CAL_INDEX.get(val); if (idx != null) return idx; }
      if (typeof val === 'number' && Number.isFinite(val)) return Math.max(0, Math.min(last, Math.round(val)));
      if (typeof pct === 'number' && Number.isFinite(pct)) return Math.max(0, Math.min(last, Math.round((pct / 100) * last)));
      return fallback;
    };
    const clampWindow = (nextStartFloat, nextSpanFloat, minSpan, last) => {
      const span = Math.max(minSpan, Math.min(last, Math.round(nextSpanFloat)));
      const start = Math.max(0, Math.min(last - span, Math.round(nextStartFloat)));
      return [start, start + span];
    };
    const readCurrent = () => {
      const dz = chartInst.getOption().dataZoom?.[0];
      if (!dz) return null;
      const last = CALENDAR.length - 1;
      const start = resolveBound(dz.startValue, dz.start, 0);
      const end = Math.max(start, resolveBound(dz.endValue, dz.end, last));
      return { start, end, span: end - start, last };
    };
    const onWheel = event => {
      if (CALENDAR.length < 2) return;
      const rect = host.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.width : 1;
      const dx = event.deltaX * scale, dy = event.deltaY * scale;
      const absX = Math.abs(dx), absY = Math.abs(dy);
      const inSliderZone = (event.clientY - rect.top) >= rect.height - sliderZonePx;
      const isPinch = event.ctrlKey && absY > 0;
      // 图表主体上下滚动不改变日期区间，交给页面正常滚屏
      if (!isPinch && !inSliderZone && absY >= absX) return;
      const cur = readCurrent();
      if (!cur) return;
      const { start, end, span, last } = cur;
      const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
      const minSpan = Math.min(minSpanCfg, last);
      const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - leftPad) / plotWidth));
      // 触控板双指捏合/张开：参考同花顺网页版以指针为锚点平滑缩放
      if (isPinch) {
        event.preventDefault();
        const now = event.timeStamp || Date.now();
        if (!pinch || now - pinch.lastTs > 220 || pinch.dispatchedStart !== start || pinch.dispatchedEnd !== end) {
          pinch = { start, end, dispatchedStart: start, dispatchedEnd: end, lastTs: now };
        }
        const curSpan = Math.max(minSpan, pinch.end - pinch.start);
        const clampedDy = Math.max(-120, Math.min(120, dy));
        const nextSpanFloat = Math.max(minSpan, Math.min(last, curSpan * Math.exp(clampedDy * pinchSensitivity)));
        const anchor = pinch.start + curSpan * ratio;
        const nextStartFloat = Math.max(0, Math.min(last - nextSpanFloat, anchor - nextSpanFloat * ratio));
        pinch.start = nextStartFloat;
        pinch.end = nextStartFloat + nextSpanFloat;
        pinch.lastTs = now;
        const [nextStart, nextEnd] = clampWindow(nextStartFloat, nextSpanFloat, minSpan, last);
        if (nextStart === start && nextEnd === end) return;
        pinch.dispatchedStart = nextStart;
        pinch.dispatchedEnd = nextEnd;
        chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
        return;
      }
      // 横向触控板滑动：1:1 平移可见日期区间
      if (absX > absY && absX > 0) {
        event.preventDefault();
        if (span >= last) { accumX = 0; return; }
        const now = event.timeStamp || Date.now();
        if (now - lastHorizontalTs > 180 || (accumX !== 0 && Math.sign(dx) !== Math.sign(accumX))) accumX = 0;
        lastHorizontalTs = now;
        accumX += dx;
        const pxPerBar = Math.max(1.5, plotWidth / Math.max(1, span));
        const shift = Math.trunc(accumX / pxPerBar);
        if (shift === 0) return;
        accumX -= shift * pxPerBar;
        const nextStart = Math.max(0, Math.min(last - span, start + shift));
        const nextEnd = nextStart + span;
        if (nextStart === start) { accumX = 0; return; }
        chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
        return;
      }
      // 底部滑条区域上下滑动：按指针位置缩放日期区间
      if (inSliderZone && absY > 0) {
        event.preventDefault();
        const factor = Math.min(0.28, Math.max(0.08, absY / 360));
        let nextSpan;
        if (dy < 0) {
          if (span <= minSpan) return;
          nextSpan = Math.max(minSpan, Math.min(span - 1, Math.round(span * (1 - factor))));
        } else {
          if (span >= last) return;
          nextSpan = Math.min(last, Math.max(span + 1, Math.round(span * (1 + factor))));
        }
        const anchor = start + span * ratio;
        const nextStart = Math.max(0, Math.min(last - nextSpan, Math.round(anchor - nextSpan * ratio)));
        const nextEnd = nextStart + nextSpan;
        if (nextStart === start && nextEnd === end) return;
        chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
      }
    };
    const onGestureStart = event => {
      if (CALENDAR.length < 2) return;
      const cur = readCurrent();
      if (!cur) return;
      event.preventDefault();
      const rect = host.getBoundingClientRect();
      const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
      const clientX = typeof event.clientX === 'number' ? event.clientX : rect.left + rect.width * 0.5;
      safariGesture = { start: cur.start, end: cur.end, ratio: Math.max(0, Math.min(1, (clientX - rect.left - leftPad) / plotWidth)) };
    };
    const onGestureChange = event => {
      if (!safariGesture || CALENDAR.length < 2) return;
      const cur = readCurrent();
      if (!cur) return;
      event.preventDefault();
      const last = cur.last, minSpan = Math.min(minSpanCfg, last);
      const gestureScale = Math.max(0.2, Math.min(5, event.scale || 1));
      const baseSpan = Math.max(minSpan, safariGesture.end - safariGesture.start);
      const nextSpanFloat = Math.max(minSpan, Math.min(last, baseSpan / gestureScale));
      const anchor = safariGesture.start + baseSpan * safariGesture.ratio;
      const nextStartFloat = Math.max(0, Math.min(last - nextSpanFloat, anchor - nextSpanFloat * safariGesture.ratio));
      const [nextStart, nextEnd] = clampWindow(nextStartFloat, nextSpanFloat, minSpan, last);
      if (nextStart === cur.start && nextEnd === cur.end) return;
      chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: nextStart, endValue: nextEnd });
    };
    const onGestureEnd = event => {
      if (safariGesture) event.preventDefault();
      safariGesture = null;
    };
    host.addEventListener('wheel', onWheel, { passive: false });
    host.addEventListener('gesturestart', onGestureStart, { passive: false });
    host.addEventListener('gesturechange', onGestureChange, { passive: false });
    host.addEventListener('gestureend', onGestureEnd, { passive: false });
    return () => {
      host.removeEventListener('wheel', onWheel);
      host.removeEventListener('gesturestart', onGestureStart);
      host.removeEventListener('gesturechange', onGestureChange);
      host.removeEventListener('gestureend', onGestureEnd);
    };
  }

  function renderChart(metrics) {
    const host = $('main-chart');
    const opt = buildChartOptions(metrics);
    if (!opt) {
      if (unbindChartWheel) { unbindChartWheel(); unbindChartWheel = null; }
      if (chartResizeObs) { chartResizeObs.disconnect(); chartResizeObs = null; }
      if (chart) { chart.dispose(); chart = null; }
      host.classList.add('ff-chart-empty');
      host.textContent = '当前标的尚未下载本地日值，请点击右上角「更新数据」';
      return;
    }
    host.classList.remove('ff-chart-empty');
    if (!chart) {
      host.textContent = '';
      chart = echarts.init(host, null, { renderer: 'canvas' });
      unbindChartWheel = bindChartDateRangeWheel(host, chart);
      chart.on('click', params => {
        if (params.componentType === 'markPoint' && params.data?.eventDate) {
          const dt = params.data.eventDate;
          state.pinnedDate = dt;
          state.hoverDate = null;
          const evs = eventsOnTradingDay(dt);
          const rawYm = (evs[0]?.date || dt).slice(0, 7);
          state.indexYear = Number(rawYm.slice(0, 4));
          renderAll();
          scrollToMonth(rawYm);
          openEventDetail(dt);
        }
      });
      chart.getZr().on('click', e => {
        if (e.target && e.target.parent && e.target.parent.name === 'markPoint') return;
        const pt = [e.offsetX, e.offsetY];
        if (![0, 1].some(gi => chart.containPixel({ gridIndex: gi }, pt))) return;
        const idx = chart.convertFromPixel({ xAxisIndex: 0 }, e.offsetX);
        if (typeof idx === 'number' && CALENDAR[idx]) {
          const clicked = CALENDAR[idx];
          state.pinnedDate = state.pinnedDate === clicked ? null : clicked;
          state.hoverDate = null;
          renderAll();
        }
      });
      chart.on('globalout', () => {
        if (!state.pinnedDate) { state.hoverDate = null; renderPinBar(currentMetrics); }
      });
      let zoomFrame = 0;
      chart.on('datazoom', () => {
        if (zoomFrame) return;
        zoomFrame = requestAnimationFrame(() => {
          zoomFrame = 0;
          const dz = chart.getOption().dataZoom?.[0];
          if (!dz) return;
          const next = { start: Math.max(0, Math.round(dz.startValue)), end: Math.min(CALENDAR.length - 1, Math.round(dz.endValue)) };
          if (next.start === state.visible.start && next.end === state.visible.end) return;
          state.visible = next;
          state.rangeKey = null;
          renderToolbarState();
          renderSummaryStrip(currentMetrics);
          renderEventFeed();
          if (state.viewMode === 'pool') chart.setOption({ series: [{ id: 'pool-cum', data: computePoolCumSeries(currentMetrics) }] });
        });
      });
      chartResizeObs = new ResizeObserver(() => {
        if (!chart) return;
        chart.resize();
        chart.setOption(buildChartOptions(currentMetrics), { notMerge: true });
      });
      chartResizeObs.observe(host);
    }
    chart.setOption(opt, { notMerge: true });
  }

  function renderAll() {
    ensureSelectedSid();
    currentMetrics = computePoolMetrics(activePool());
    renderHeader();
    renderSummaryStrip(currentMetrics);
    renderToolbarState();
    renderPinBar(currentMetrics);
    renderMembersRail(currentMetrics);
    renderEventFeed();
    renderAuditTable(currentMetrics);
    renderChart(currentMetrics);
  }

  // ---------- 11. 弹窗：管理观察池 / 记大事 / 查看大事详情 ----------
  function renderPoolManager() {
    if (!poolStore.pools.some(p => p.id === state.mgrPoolId)) state.mgrPoolId = state.poolId;
    const pool = poolStore.pools.find(p => p.id === state.mgrPoolId) || poolStore.pools[0];
    $('mgr-pool-list').innerHTML = poolStore.pools.map(p => {
      const isHome = p.id === poolStore.homePoolId;
      return `<button type="button" class="ff-mgr-pool-btn${p.id === pool.id ? ' active' : ''}" data-mgr-pool="${esc(p.id)}">
        <strong><span>${esc(p.name)}</span>${isHome ? '<span class="ff-home-pill">首页</span>' : ''}</strong>
        <small>${p.members.length} 只 ETF</small>
      </button>`;
    }).join('');
    $('mgr-edit-name').value = pool.name;
    $('mgr-bind-home').disabled = pool.id === poolStore.homePoolId;
    $('mgr-bind-home').textContent = pool.id === poolStore.homePoolId ? '已设为首页绑定池' : '设为首页绑定池';
    $('mgr-delete-pool').disabled = poolStore.pools.length <= 1;
    $('mgr-selected-count').textContent = String(pool.members.length);

    const q = $('mgr-search').value.trim().toUpperCase();
    const list = CATALOG.filter(c => !q || c.sid.includes(q) || c.name.toUpperCase().includes(q) || c.tracking.toUpperCase().includes(q) || c.pinyin.includes(q));
    $('mgr-catalog-list').innerHTML = list.map(c => {
      const checked = pool.members.includes(c.sid);
      const cached = cachedSids.has(c.sid);
      const assets = cached ? ETF_SERIES.get(c.sid)?.byDate.get(AS_OF)?.assetsYuan : null;
      return `<label class="ff-cat-row">
        <input type="checkbox" data-toggle-sid="${esc(c.sid)}"${checked ? ' checked' : ''}>
        <span class="ff-cat-meta">
          <strong>${esc(c.short)}</strong>
          <span class="numeric">${esc(c.sid)} · ${esc(c.tracking)}${finite(assets) ? ` · 规模 ${fmtScale(assets)}` : ''}</span>
        </span>
        <span class="ff-cat-state${cached ? '' : ' uncached'}">${cached ? '本地已有数据' : '未下载'}</span>
      </label>`;
    }).join('') || '<div class="ff-event-empty">未匹配到沪深 ETF</div>';
  }

  function openEventEditor(evId, presetDate) {
    const ev = evId ? eventsStore.find(e => e.id === evId) : null;
    $('event-dialog-title').textContent = ev ? '编辑政策 / 新闻大事' : '记录政策 / 新闻大事';
    $('ev-id').value = ev?.id || '';
    $('ev-date').value = ev?.date || presetDate || state.pinnedDate || AS_OF;
    $('ev-tag').value = ev?.tag || '政策/会议';
    $('ev-title').value = ev?.title || '';
    $('ev-url').value = ev?.url || '';
    $('ev-note').value = ev?.note || '';
    $('ev-starred').checked = !!ev?.starred;
    $('ev-delete-btn').hidden = !ev;
    $('event-dialog').showModal();
    $('ev-title').focus();
  }

  function deleteEventById(id) {
    const target = eventsStore.find(x => x.id === id);
    if (!target) return;
    state.lastDeletedEvent = target;
    eventsStore = eventsStore.filter(x => x.id !== id);
    saveJson(STORE_EVENTS, eventsStore);
    renderAll();
    toast(`已删除「${target.title.slice(0, 16)}${target.title.length > 16 ? '…' : ''}」`, { undo: true });
  }

  function openEventDetail(tradingDate) {
    const evs = eventsOnTradingDay(tradingDate);
    if (!evs.length) return;
    $('ev-detail-heading').textContent = `${tradingDate} 关联大事（${evs.length} 条）`;
    $('ev-detail-body').innerHTML = evs.map(ev => {
      const shiftedNote = ev.date !== tradingDate ? `（原发布日 ${ev.date} 休市，顺延至本交易日）` : '';
      return `<div style="padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid var(--line)">
        <div class="ff-ev-detail-meta">
          <strong class="numeric">${esc(ev.date)}</strong>
          ${ev.tag ? `<span class="ff-event-tag">${esc(ev.tag)}</span>` : ''}
          <span>${esc(shiftedNote)}</span>
          <span style="margin-left:auto;display:inline-flex;gap:8px;align-items:center">
            <button type="button" class="rail-link" data-star-from-detail="${esc(ev.id)}" style="border:0;padding:0">${ev.starred ? '★ 已标星' : '☆ 标星'}</button>
            <button type="button" class="rail-link" data-edit-from-detail="${esc(ev.id)}" style="border:0;padding:0">编辑</button>
            <button type="button" class="rail-link" data-del-from-detail="${esc(ev.id)}" style="border:0;padding:0;color:var(--up)">删除</button>
          </span>
        </div>
        <h3 class="ff-ev-detail-title">${esc(ev.title)}</h3>
        ${ev.note ? `<p class="ff-ev-detail-note">${esc(ev.note)}</p>` : ''}
        ${ev.url ? `<a class="ff-ev-detail-link" href="${esc(ev.url)}" target="_blank" rel="noreferrer">打开原文链接 ↗ (${esc(ev.url)})</a>` : '<span class="ov-meta">未填写原文链接</span>'}
      </div>`;
    }).join('');
    $('event-detail-dialog').showModal();
  }

  function jumpChartToDate(rawDate) {
    const { tradingDate } = alignEventToTradingDay(rawDate);
    if (!tradingDate) { toast('该日期超出当前图表范围'); return; }
    const idx = CAL_INDEX.get(tradingDate);
    if (idx < state.visible.start || idx > state.visible.end) {
      const span = Math.max(40, state.visible.end - state.visible.start);
      const start = Math.max(0, idx - Math.floor(span / 2));
      const end = Math.min(CALENDAR.length - 1, start + span);
      state.rangeKey = null;
      state.visible = { start, end };
    }
    state.indexYear = Number(rawDate.slice(0, 4));
    state.pinnedDate = tradingDate;
    state.hoverDate = null;
    renderAll();
  }

  function runSimulatedJob(kind) {
    const pool = activePool();
    if (!pool.members.length) { toast('当前观察池暂无成员'); return; }
    const bar = $('job-bar'), txt = $('job-bar-text');
    bar.hidden = false;
    if (kind === 'daily') {
      const missing = pool.members.filter(sid => !cachedSids.has(sid));
      txt.innerHTML = `<strong>更新中</strong>：正在按缺口更新「${esc(pool.name)}」共 ${pool.members.length} 只 ETF 日行情、份额与净值（不含 PDF 报告）…`;
      setTimeout(() => {
        missing.forEach(sid => cachedSids.add(sid));
        state.updatedAt = '12-29 20:30';
        txt.innerHTML = `<strong>已完成</strong>：「${esc(pool.name)}」${missing.length ? `已补入 ${missing.length} 只新成员日值` : '全部成员日值已是最新，0 项缺口'}（示例模拟）。`;
        renderAll();
      }, 650);
    } else {
      const missing = pool.members.filter(sid => !reportLoadedSids.has(sid));
      txt.innerHTML = `<strong>加载报告中</strong>：正在按需获取「${esc(pool.name)}」${pool.members.length} 只 ETF 定期报告与折算公告…`;
      setTimeout(() => {
        missing.forEach(sid => reportLoadedSids.add(sid));
        txt.innerHTML = `<strong>已完成</strong>：「${esc(pool.name)}」已加载 ${pool.members.length}/${pool.members.length} 只定期报告机构持仓（示例模拟）。`;
        renderAll();
      }, 700);
    }
  }

  // ---------- 12. 交互事件绑定 ----------
  function bindEvents() {
    $('pool-select').addEventListener('change', e => {
      state.poolId = e.target.value;
      poolStore.activePoolId = state.poolId;
      saveJson(STORE_POOLS, poolStore);
      state.selectedSid = null;
      renderAll();
    });
    $('notes-toggle').addEventListener('change', e => { $('data-notes').hidden = !e.target.checked; });
    $('update-pool-btn').addEventListener('click', () => runSimulatedJob('daily'));
    $('load-reports-btn').addEventListener('click', () => runSimulatedJob('reports'));
    $('job-bar-close').addEventListener('click', () => { $('job-bar').hidden = true; });

    $('pool-total-btn').addEventListener('click', () => {
      state.viewMode = 'pool';
      renderAll();
    });
    $('range-control').addEventListener('click', e => {
      const btn = e.target.closest('button[data-range]');
      if (!btn) return;
      state.rangeKey = btn.dataset.range;
      state.visible = rangeForPreset(state.rangeKey);
      renderAll();
    });
    $('range-form').addEventListener('submit', e => {
      e.preventDefault();
      const s = $('range-start').value, en = $('range-end').value;
      if (!s || !en || s > en) { toast('起始日期不能晚于结束日期'); return; }
      const first = CALENDAR.findIndex(d => d >= s);
      let last = CALENDAR.length - 1;
      while (last >= 0 && CALENDAR[last] > en) last--;
      if (first < 0 || first > last) { toast('所选区间暂无数据'); return; }
      state.rangeKey = null;
      state.visible = { start: first, end: last };
      $('range-popover').open = false;
      renderAll();
    });
    $('range-all-btn').addEventListener('click', () => {
      state.rangeKey = null;
      state.visible = { start: 0, end: CALENDAR.length - 1 };
      $('range-popover').open = false;
      renderAll();
    });
    document.querySelectorAll('[data-close-popover]').forEach(b => b.addEventListener('click', () => {
      b.closest('details').open = false;
    }));

    $('pool-sub-layer').addEventListener('change', e => { state.poolSubLayer = e.target.value; renderChart(currentMetrics); });
    $('single-sub-layer').addEventListener('change', e => { state.singleSubLayer = e.target.value; renderChart(currentMetrics); });
    $('events-marker-mode').addEventListener('change', e => { state.eventMarkerMode = e.target.value; renderChart(currentMetrics); });
    $('pin-unlock').addEventListener('click', () => { state.pinnedDate = null; state.hoverDate = null; renderAll(); });
    $('pin-event-chip').addEventListener('click', e => { if (e.currentTarget.dataset.eventDate) openEventDetail(e.currentTarget.dataset.eventDate); });

    $('member-tab').addEventListener('click', e => {
      const btn = e.target.closest('button[data-mtab]');
      if (!btn) return;
      state.memberTab = btn.dataset.mtab;
      renderMembersRail(currentMetrics);
    });

    document.addEventListener('click', e => {
      if (e.target.closest('[data-stop-row]')) return;
      const row = e.target.closest('[data-select-sid]');
      if (!row) return;
      state.selectedSid = row.dataset.selectSid;
      state.viewMode = 'single';
      renderAll();
    });

    // 右侧年度 12 个月索引条与全年时间轴双向滚动联动
    $('event-tag-filter').addEventListener('click', e => {
      if (e.target.closest('#star-only-filter')) {
        state.starOnly = !state.starOnly;
        $('event-list').scrollTop = 0;
        renderEventFeed();
        return;
      }
      const btn = e.target.closest('button[data-tag]');
      if (!btn) return;
      state.eventTag = btn.dataset.tag;
      $('event-list').scrollTop = 0;
      renderEventFeed();
    });
    $('events-scope').addEventListener('click', e => {
      const btn = e.target.closest('button[data-escope]');
      if (!btn) return;
      state.eventScope = btn.dataset.escope;
      $('event-list').scrollTop = 0;
      renderEventFeed();
    });
    $('year-prev').addEventListener('click', () => {
      state.indexYear--;
      state.activeMonthYm = null;
      $('event-list').scrollTop = 0;
      renderEventFeed();
    });
    $('year-next').addEventListener('click', () => {
      state.indexYear++;
      state.activeMonthYm = null;
      $('event-list').scrollTop = 0;
      renderEventFeed();
    });
    $('year-latest-btn').addEventListener('click', () => {
      state.indexYear = Number(AS_OF.slice(0, 4));
      state.activeMonthYm = null;
      renderEventFeed();
      $('event-list').scrollTo({ top: 0, behavior: 'smooth' });
    });
    $('month-grid').addEventListener('click', e => {
      const btn = e.target.closest('button[data-month-ym]');
      if (!btn || btn.disabled) return;
      scrollToMonth(btn.dataset.monthYm);
    });
    let feedScrollFrame = 0;
    const unlockSpy = () => { state.scrollSpyLockUntil = 0; };
    $('event-list').addEventListener('wheel', unlockSpy, { passive: true });
    $('event-list').addEventListener('touchstart', unlockSpy, { passive: true });
    $('event-list').addEventListener('pointerdown', unlockSpy, { passive: true });
    $('event-list').addEventListener('scrollend', () => { state.scrollSpyLockUntil = 0; });
    $('event-list').addEventListener('scroll', () => {
      if (feedScrollFrame) return;
      feedScrollFrame = requestAnimationFrame(() => {
        feedScrollFrame = 0;
        syncActiveMonthFromScroll();
      });
    }, { passive: true });
    $('event-list').addEventListener('click', e => {
      const starBtn = e.target.closest('[data-star-event]');
      if (starBtn) {
        const id = starBtn.dataset.starEvent;
        eventsStore = eventsStore.map(x => x.id === id ? { ...x, starred: !x.starred } : x);
        saveJson(STORE_EVENTS, eventsStore);
        renderAll();
        return;
      }
      const delBtn = e.target.closest('[data-delete-event]');
      if (delBtn) { deleteEventById(delBtn.dataset.deleteEvent); return; }
      const editBtn = e.target.closest('[data-edit-event]');
      if (editBtn) { openEventEditor(editBtn.dataset.editEvent); return; }
      if (e.target.closest('a')) return;
      const card = e.target.closest('[data-jump-event]');
      if (!card) return;
      const ev = eventsStore.find(x => x.id === card.dataset.jumpEvent);
      if (ev) jumpChartToDate(ev.date);
    });

    $('rail-add-event').addEventListener('click', () => openEventEditor(null));
    $('event-form').addEventListener('submit', e => {
      e.preventDefault();
      const id = $('ev-id').value, date = $('ev-date').value, title = $('ev-title').value.trim(), url = $('ev-url').value.trim();
      if (!date || !title) { toast('请填写日期与标题'); return; }
      if (url && !/^https?:\/\//i.test(url)) { toast('原文链接须以 http:// 或 https:// 开头'); return; }
      const record = { id: id || 'ev-' + Date.now(), date, tag: $('ev-tag').value, starred: $('ev-starred').checked, title, url, note: $('ev-note').value.trim() };
      if (id) eventsStore = eventsStore.map(x => x.id === id ? record : x);
      else eventsStore.push(record);
      saveJson(STORE_EVENTS, eventsStore);
      state.indexYear = Number(date.slice(0, 4));
      $('event-dialog').close();
      renderAll();
      scrollToMonth(date.slice(0, 7));
      toast(id ? '已更新大事记' : '已记录政策大事并标注到图表');
    });
    $('ev-delete-btn').addEventListener('click', () => {
      const id = $('ev-id').value;
      $('event-dialog').close();
      deleteEventById(id);
    });
    $('ev-detail-body').addEventListener('click', e => {
      const starBtn = e.target.closest('[data-star-from-detail]');
      if (starBtn) {
        const id = starBtn.dataset.starFromDetail;
        eventsStore = eventsStore.map(x => x.id === id ? { ...x, starred: !x.starred } : x);
        saveJson(STORE_EVENTS, eventsStore);
        renderAll();
        if (state.pinnedDate) openEventDetail(state.pinnedDate);
        return;
      }
      const delBtn = e.target.closest('[data-del-from-detail]');
      if (delBtn) {
        $('event-detail-dialog').close();
        deleteEventById(delBtn.dataset.delFromDetail);
        return;
      }
      const btn = e.target.closest('[data-edit-from-detail]');
      if (!btn) return;
      $('event-detail-dialog').close();
      openEventEditor(btn.dataset.editFromDetail);
    });

    // 管理观察池
    $('manage-pools-btn').addEventListener('click', () => {
      state.mgrPoolId = state.poolId;
      $('mgr-search').value = '';
      renderPoolManager();
      $('pool-dialog').showModal();
    });
    $('mgr-pool-list').addEventListener('click', e => {
      const btn = e.target.closest('[data-mgr-pool]');
      if (!btn) return;
      state.mgrPoolId = btn.dataset.mgrPool;
      renderPoolManager();
    });
    $('mgr-new-pool-form').addEventListener('submit', e => {
      e.preventDefault();
      const name = $('mgr-new-pool-name').value.trim();
      if (!name) return;
      const id = 'pool_' + Date.now();
      poolStore.pools.push({ id, name, members: [] });
      state.mgrPoolId = id; state.poolId = id; poolStore.activePoolId = id;
      saveJson(STORE_POOLS, poolStore);
      $('mgr-new-pool-name').value = '';
      renderPoolManager(); renderAll();
      toast(`已新建观察池「${name}」`);
    });
    $('mgr-edit-name').addEventListener('input', e => {
      const pool = poolStore.pools.find(p => p.id === state.mgrPoolId);
      const val = e.target.value.trim();
      if (pool && val) { pool.name = val; saveJson(STORE_POOLS, poolStore); renderPoolManager(); renderHeader(); }
    });
    $('mgr-bind-home').addEventListener('click', () => {
      poolStore.homePoolId = state.mgrPoolId;
      saveJson(STORE_POOLS, poolStore);
      renderPoolManager(); renderHeader();
      toast('已设为「行情总览」首页绑定池');
    });
    $('mgr-delete-pool').addEventListener('click', () => {
      if (poolStore.pools.length <= 1) return;
      const target = poolStore.pools.find(p => p.id === state.mgrPoolId);
      poolStore.pools = poolStore.pools.filter(p => p.id !== state.mgrPoolId);
      if (poolStore.homePoolId === state.mgrPoolId) poolStore.homePoolId = poolStore.pools[0].id;
      if (state.poolId === state.mgrPoolId) { state.poolId = poolStore.pools[0].id; poolStore.activePoolId = state.poolId; }
      state.mgrPoolId = state.poolId;
      saveJson(STORE_POOLS, poolStore);
      renderPoolManager(); renderAll();
      toast(`已删除观察池「${target?.name || ''}」（本地行情数据已保留）`);
    });
    $('mgr-search').addEventListener('input', renderPoolManager);
    $('mgr-refresh-catalog').addEventListener('click', () => toast('示例提示：已同步 14 只模拟沪深 ETF 目录'));
    $('mgr-catalog-list').addEventListener('change', e => {
      const cb = e.target.closest('input[data-toggle-sid]');
      if (!cb) return;
      const pool = poolStore.pools.find(p => p.id === state.mgrPoolId);
      if (!pool) return;
      const sid = cb.dataset.toggleSid;
      if (cb.checked && !pool.members.includes(sid)) pool.members.push(sid);
      if (!cb.checked) pool.members = pool.members.filter(x => x !== sid);
      saveJson(STORE_POOLS, poolStore);
      renderPoolManager(); renderAll();
    });

    document.querySelectorAll('[data-close-dialog]').forEach(b => b.addEventListener('click', () => $(b.dataset.closeDialog).close()));

    document.addEventListener('keydown', e => {
      if (document.querySelector('dialog[open]')) return;
      if (e.key === 'Escape') {
        const pop = document.querySelector('.ff-toolbar details[open]');
        if (pop) pop.open = false;
        if (state.pinnedDate) { state.pinnedDate = null; state.hoverDate = null; renderAll(); }
        return;
      }
      if (!state.pinnedDate || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
      if (e.target instanceof HTMLElement && e.target.closest('input, select, textarea')) return;
      e.preventDefault();
      const idx = CAL_INDEX.get(state.pinnedDate);
      if (idx == null) return;
      const next = Math.max(state.visible.start, Math.min(state.visible.end, idx + (e.key === 'ArrowRight' ? 1 : -1)));
      state.pinnedDate = CALENDAR[next];
      renderAll();
    });
    document.addEventListener('click', e => {
      const pop = document.querySelector('.ff-toolbar details[open]');
      if (pop && !pop.contains(e.target)) pop.open = false;
    });
  }

  // ---------- 13. 启动 ----------
  initNav();
  const qp = new URLSearchParams(location.search);
  if (qp.get('pool') && poolStore.pools.some(p => p.id === qp.get('pool'))) state.poolId = qp.get('pool');
  if (qp.get('view') === 'single') state.viewMode = 'single';
  if (qp.get('sid') && CATALOG_BY_SID.has(qp.get('sid'))) state.selectedSid = qp.get('sid');
  if (qp.get('mtab') && ['day', '5', '20', '60', 'inst'].includes(qp.get('mtab'))) state.memberTab = qp.get('mtab');
  if (qp.get('year') && /^\d{4}$/.test(qp.get('year'))) state.indexYear = Number(qp.get('year'));
  state.visible = rangeForPreset('12');
  bindEvents();
  renderAll();
  if (qp.get('month') && /^\d{4}-\d{2}$/.test(qp.get('month'))) scrollToMonth(qp.get('month'), true);
}());
