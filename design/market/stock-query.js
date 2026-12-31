/* 标的查询 · R6 单页纵览紧凑研报风离线交互设计稿
 * 个股与 ETF 统一采用「一页纵览到底 + 吸顶页内锚点」流式研报布局，零 Tab 切页损耗。
 * 纯本地虚构/示例数据，断网双击 HTML 即可完整体验。
 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const finite = Number.isFinite;

  // ---------- 1. 工具与研报格式化 ----------
  function seeded(seed) {
    let v = seed >>> 0;
    return () => { v = (Math.imul(v, 1664525) + 1013904223) >>> 0; return v / 4294967296; };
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
  const MA_PERIODS = [5, 10, 20, 30, 60, 120, 180, 250];

  const tone = v => (!finite(v) || Math.abs(v) < 1e-9) ? 'flat' : v > 0 ? 'up' : 'down';
  const signPrefix = v => (finite(v) && v > 0 ? '+' : '');
  const fmtNum = (v, d = 2) => finite(v) ? v.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const fmtPct = (v, d = 2, signed = true) => finite(v) ? `${signed && v > 0 ? '+' : ''}${v.toFixed(d)}%` : '—';
  const fmtYi = (yuan, d = 2, signed = false) => {
    if (!finite(yuan)) return '—';
    const abs = Math.abs(yuan);
    const s = signed && yuan > 0 ? '+' : '';
    if (abs >= 1e12) return `${s}${(yuan / 1e12).toFixed(2)} 万亿`;
    if (abs >= 1e8) return `${s}${(yuan / 1e8).toFixed(d)} 亿`;
    if (abs >= 1e4) return `${s}${(yuan / 1e4).toFixed(1)} 万`;
    return `${s}${yuan.toFixed(0)} 元`;
  };
  const fmtShares = (shares, signed = false) => {
    if (!finite(shares)) return '—';
    const abs = Math.abs(shares);
    const s = signed && shares > 0 ? '+' : '';
    if (abs >= 1e8) return `${s}${(shares / 1e8).toFixed(2)} 亿份`;
    if (abs >= 1e4) return `${s}${(shares / 1e4).toFixed(0)} 万份`;
    return `${s}${shares.toFixed(0)} 份`;
  };
  const fmtStockShares = shares => {
    if (!finite(shares)) return '—';
    return Math.abs(shares) >= 1e8 ? `${(shares / 1e8).toFixed(2)} 亿股` : `${(shares / 1e4).toFixed(0)} 万股`;
  };
  const shortDate = d => d ? d.slice(5) : '—';
  function monthsBefore(dateStr, months) {
    const d = new Date(dateStr + 'T00:00:00Z');
    d.setUTCMonth(d.getUTCMonth() - months);
    return d.toISOString().slice(0, 10);
  }

  // ---------- 2. 模拟证券目录（6 只虚构沪深 A 股 + 5 只示例 ETF） ----------
  const SECURITIES = [
    {
      sid: '688901.SH', code: '688901', kind: 'stock', name: '云岚电芯', pinyin: 'YLDX',
      listed: '2020-07-22', industry: '电池与储能系统', regionTag: '江苏 · 常州', seed: 8901,
      cached: true, hasFinance: true, hasBusiness: true, hasPeers: true,
      basePrice: 21.8, totalShares: 18.44e8, tradableShares: 15.12e8,
      capitalDate: '2025-11-18', capitalConfirm: null,
      suspendedDay: '2026-08-19',
      defaultAnchors: { low: '2026-04-08', high: '2026-10-22' },
      isBank: false, lossRecent: false,
      intro: '公司专注于高安全磷酸铁锂储能电芯及工商业液冷储能系统研发制造，面向电网侧调频、新能源配储与海外户储客户提供电芯—模组—系统一体化交付。',
      facts: ['科创板', '海外收入 31.4%', '磷酸铁锂储能电芯']
    },
    {
      sid: '002918.SZ', code: '002918', kind: 'stock', name: '海辰精密', pinyin: 'HCJM',
      listed: '2018-03-15', industry: '精密制造设备', regionTag: '广东 · 深圳', seed: 2918,
      cached: true, hasFinance: true, hasBusiness: true, hasPeers: true,
      basePrice: 14.6, totalShares: 9.86e8, tradableShares: 8.22e8,
      capitalDate: '2026-12-10', capitalConfirm: '事后公告确认',
      suspendedDay: null,
      defaultAnchors: { low: '2026-02-06', high: null },
      isBank: false, lossRecent: true,
      intro: '公司深耕新能源与消费电子高速模切、视觉检测及精密装配整线设备，向半导体先进封装贴片设备延伸，处于研发投入高峰与订单切换期。',
      facts: ['深市主板', '近四季亏损（PE 留空）', '2026-12-10 股权激励行权']
    },
    {
      sid: '601988.SH', code: '601988', kind: 'stock', name: '东海银行', pinyin: 'DHYH',
      listed: '2011-08-18', industry: '股份制商业银行', regionTag: '上海', seed: 1988,
      cached: true, hasFinance: true, hasBusiness: true, hasPeers: true,
      basePrice: 6.45, totalShares: 215.6e8, tradableShares: 198.4e8,
      capitalDate: '2023-06-12', capitalConfirm: null,
      suspendedDay: null,
      defaultAnchors: { low: null, high: null },
      isBank: true, lossRecent: false,
      intro: '全国性股份制商业银行，围绕长三角与粤港澳制造业产业链开展公司金融、供应链票据与财富管理业务，净息差与资产质量稳健。',
      facts: ['沪市主板', '银行业毛利率不适用示例']
    },
    {
      sid: '300882.SZ', code: '300882', kind: 'stock', name: '澄川装备', pinyin: 'CCZB',
      listed: '2020-09-10', industry: '工业自动化', regionTag: '浙江 · 杭州', seed: 3882,
      cached: true, hasFinance: true, hasBusiness: false, hasPeers: false,
      basePrice: 31.2, totalShares: 4.15e8, tradableShares: null,
      capitalDate: '2024-05-20', capitalConfirm: null,
      suspendedDay: null,
      defaultAnchors: { low: null, high: null },
      isBank: false, lossRecent: false,
      intro: '公司主营伺服驱动、工业机器人控制器及产线视觉闭环软件，覆盖汽车焊装与通用机床自动化升级场景。',
      facts: ['创业板', '缺流通股本（换手留空）', '辅源未载可就地补齐']
    },
    {
      sid: '603612.SH', code: '603612', kind: 'stock', name: '星澜光学', pinyin: 'XLGX',
      listed: '2019-11-05', industry: '电池与储能系统', regionTag: '福建 · 厦门', seed: 3612,
      cached: true, hasFinance: true, hasBusiness: true, hasPeers: true,
      basePrice: 18.9, totalShares: 6.40e8, tradableShares: 5.58e8,
      capitalDate: '2025-07-04', capitalConfirm: null,
      suspendedDay: null,
      defaultAnchors: { low: null, high: null },
      isBank: false, lossRecent: false,
      intro: '公司主营储能温控光学传感模块、电芯极片高速在线视觉检测系统与特种光学镀膜器件，与头部电芯厂深度协同。',
      facts: ['沪市主板', '电池与储能系统同行']
    },
    {
      sid: '002965.SZ', code: '002965', kind: 'stock', name: '栖川储能', pinyin: 'QCCN',
      listed: '2021-06-28', industry: '电池与储能系统', regionTag: '安徽 · 合肥', seed: 2965,
      cached: false, hasFinance: false, hasBusiness: false, hasPeers: false,
      basePrice: 24.5, totalShares: 5.20e8, tradableShares: 4.10e8,
      capitalDate: '2025-03-11', capitalConfirm: null,
      suspendedDay: null,
      defaultAnchors: { low: null, high: null },
      isBank: false, lossRecent: false,
      intro: '公司主营大功率组串式储能变流器（PCS）与构网型微电网能量管理系统，产品批量应用于西北风光大基地。',
      facts: ['深市主板', '未下载示例']
    },

    // --- 5 只示例 ETF ---
    {
      sid: '510300.SH', code: '510300', kind: 'etf', name: '华泰柏瑞沪深300ETF', shortName: '华泰柏瑞300', pinyin: 'HTBRHS300',
      listed: '2012-05-28', tracking: '沪深300', manager: '华泰柏瑞基金', custodian: '工商银行',
      mgmtFee: '0.15%', custFee: '0.05%', pools: ['国家队核心宽基'],
      seed: 5103, cached: true, reportLoaded: true, staggered: false,
      baseNav: 3.86, baseShares: 890e8, baseAmt: 56e8, conversion: null,
      instHistory: [
        { p: '2024中报', pct: 74.2, shares: 542e8 },
        { p: '2024年报', pct: 78.6, shares: 640e8 },
        { p: '2025中报', pct: 81.9, shares: 718e8 },
        { p: '2025年报', pct: 83.4, shares: 748e8 },
        { p: '2026中报', pct: 84.8, shares: 782e8 }
      ]
    },
    {
      sid: '512100.SH', code: '512100', kind: 'etf', name: '南方中证1000ETF', shortName: '南方中证1000', pinyin: 'NFZZ1000',
      listed: '2016-11-04', tracking: '中证1000', manager: '南方基金', custodian: '招商银行',
      mgmtFee: '0.15%', custFee: '0.05%', pools: ['国家队核心宽基'],
      seed: 5121, cached: true, reportLoaded: true, staggered: true,
      baseNav: 2.48, baseShares: 240e8, baseAmt: 23e8, conversion: { date: '2026-06-15', ratio: 2 },
      instHistory: [
        { p: '2024中报', pct: 55.1, shares: 112e8 },
        { p: '2024年报', pct: 61.8, shares: 145e8 },
        { p: '2025中报', pct: 65.1, shares: 158e8 },
        { p: '2025年报', pct: 64.2, shares: 155e8 },
        { p: '2026中报', pct: 63.5, shares: 152e8 }
      ]
    },
    {
      sid: '510050.SH', code: '510050', kind: 'etf', name: '华夏上证50ETF', shortName: '华夏上证50', pinyin: 'HXSZ50',
      listed: '2005-02-23', tracking: '上证50', manager: '华夏基金', custodian: '工商银行',
      mgmtFee: '0.15%', custFee: '0.05%', pools: ['国家队核心宽基'],
      seed: 5100, cached: true, reportLoaded: true, staggered: false,
      baseNav: 2.66, baseShares: 520e8, baseAmt: 31e8, conversion: null,
      instHistory: [
        { p: '2024中报', pct: 69.8, shares: 345e8 },
        { p: '2024年报', pct: 72.4, shares: 372e8 },
        { p: '2025中报', pct: 74.1, shares: 386e8 },
        { p: '2025年报', pct: 75.3, shares: 394e8 },
        { p: '2026中报', pct: 76.4, shares: 405e8 }
      ]
    },
    {
      sid: '159915.SZ', code: '159915', kind: 'etf', name: '易方达创业板ETF', shortName: '易方达创业板', pinyin: 'YFDCYB',
      listed: '2011-12-09', tracking: '创业板指', manager: '易方达基金', custodian: '工商银行',
      mgmtFee: '0.15%', custFee: '0.05%', pools: [],
      seed: 1599, cached: true, reportLoaded: false, staggered: false,
      baseNav: 2.14, baseShares: 410e8, baseAmt: 34e8, conversion: null,
      instHistory: [
        { p: '2025年报', pct: 48.9, shares: 196e8 },
        { p: '2026中报', pct: 51.6, shares: 212e8 }
      ]
    },
    {
      sid: '588000.SH', code: '588000', kind: 'etf', name: '华夏科创50ETF', shortName: '华夏科创50', pinyin: 'HXKC50',
      listed: '2020-11-16', tracking: '科创50', manager: '华夏基金', custodian: '招商银行',
      mgmtFee: '0.15%', custFee: '0.05%', pools: [],
      seed: 5880, cached: false, reportLoaded: false, staggered: false,
      baseNav: 0.96, baseShares: 880e8, baseAmt: 42e8, conversion: null,
      instHistory: [
        { p: '2025年报', pct: 40.1, shares: 348e8 },
        { p: '2026中报', pct: 38.4, shares: 336e8 }
      ]
    }
  ];
  const SEC_MAP = new Map(SECURITIES.map(s => [s.sid, s]));

  // ---------- 3. 确定性合成数据 ----------
  const STOCK_DATA = new Map();
  const ETF_DATA = new Map();

  function computeMA(values, periods, skipFlags = null) {
    const out = {};
    periods.forEach(p => { out[p] = new Array(values.length).fill(null); });
    const win = [];
    for (let i = 0; i < values.length; i++) {
      if (skipFlags && skipFlags[i]) continue;
      const v = values[i];
      if (!finite(v)) { win.length = 0; continue; }
      win.push(v);
      for (const p of periods) {
        if (win.length >= p) {
          let sum = 0;
          for (let k = win.length - p; k < win.length; k++) sum += win[k];
          out[p][i] = sum / p;
        }
      }
    }
    return out;
  }

  function buildStockDataset(sec) {
    const r = seeded(sec.seed);
    let px = sec.basePrice;
    const daily = [];
    const turnoverWin = [];
    const amtWin = [];
    const baseRevYi = sec.isBank ? 420 : sec.sid === '688901.SH' ? 242.9 : sec.sid === '002918.SZ' ? 68.4 : 112.5;
    const baseProfitYi = sec.lossRecent ? -3.85 : sec.isBank ? 136.4 : sec.sid === '688901.SH' ? 24.47 : 11.2;
    const equityYi = sec.isBank ? 1420 : sec.sid === '688901.SH' ? 160.0 : sec.sid === '002918.SZ' ? 42.6 : 68.5;

    CALENDAR.forEach((date, i) => {
      if (sec.suspendedDay === date) {
        daily.push({
          date, suspended: true, open: null, high: null, low: null, close: null,
          prevClose: px, change: null, changePct: null, volumeLots: 0, amountYuan: 0,
          turnoverPct: null, turnoverMa20: null, turnoverRatio20: null,
          marketCap: null, pe: null, pb: null, ps: null
        });
        return;
      }
      const prevClose = px;
      const wave = Math.sin(i / 64 + sec.seed % 7) * 0.0042 + (i > 540 && i < 670 ? 0.0022 : 0) - (i > 685 && i < 715 ? 0.0026 : 0);
      const ret = (r() - 0.492) * 0.044 + wave;
      const open = Math.max(1.2, prevClose * (1 + (r() - 0.5) * 0.015));
      const close = Math.max(1.2, prevClose * (1 + ret));
      const high = Math.max(open, close) * (1 + r() * 0.022);
      const low = Math.min(open, close) * (1 - r() * 0.022);
      px = close;

      const hotBurst = (Math.abs(ret) > 0.028 || (i > 665 && i < 685)) ? 1.85 : 1;
      const turnRaw = (sec.isBank ? 0.42 : 2.15) * hotBurst * (0.55 + r() * 1.15);
      const volShares = sec.tradableShares ? Math.round(sec.tradableShares * (turnRaw / 100)) : Math.round(sec.totalShares * 0.012 * (0.6 + r()));
      const volumeLots = Math.round(volShares / 100);
      const amountYuan = Math.round(volShares * ((open + close + high + low) / 4));

      let amtMa20 = null, amtRatio20 = null;
      if (amtWin.length >= 20) {
        amtMa20 = amtWin.slice(-20).reduce((a, b) => a + b, 0) / 20;
        amtRatio20 = amtMa20 > 0 ? amountYuan / amtMa20 : null;
      }
      amtWin.push(amountYuan);

      let turnoverPct = null, turnoverMa20 = null, turnoverRatio20 = null, turnoverSum5 = null;
      if (sec.tradableShares && sec.tradableShares > 0) {
        turnoverPct = (volumeLots * 100) / sec.tradableShares * 100;
        if (turnoverWin.length >= 20) {
          const avg20 = turnoverWin.slice(-20).reduce((a, b) => a + b, 0) / 20;
          turnoverMa20 = avg20;
          turnoverRatio20 = avg20 > 0 ? turnoverPct / avg20 : null;
        }
        turnoverWin.push(turnoverPct);
        if (turnoverWin.length >= 5) {
          turnoverSum5 = turnoverWin.slice(-5).reduce((a, b) => a + b, 0);
        }
      }

      const marketCap = close * sec.totalShares;
      const floatCap = sec.tradableShares ? close * sec.tradableShares : null;
      const floatRatioPct = sec.tradableShares ? (sec.tradableShares / sec.totalShares) * 100 : null;
      const ampPct = prevClose > 0 ? Number(((high - low) / prevClose * 100).toFixed(2)) : null;
      const drift = Math.max(0.65, 1 + (i - CALENDAR.length) * 0.00025);
      const revTtm = baseRevYi * 1e8 * drift;
      const profTtm = baseProfitYi * 1e8 * drift;
      const eq = equityYi * 1e8 * Math.max(0.72, 1 + (i - CALENDAR.length) * 0.00018);

      daily.push({
        date, suspended: false,
        open: Number(open.toFixed(2)), high: Number(high.toFixed(2)),
        low: Number(low.toFixed(2)), close: Number(close.toFixed(2)),
        prevClose: Number(prevClose.toFixed(2)),
        change: Number((close - prevClose).toFixed(2)),
        changePct: Number(((close - prevClose) / prevClose * 100).toFixed(2)),
        ampPct,
        volumeLots, amountYuan,
        amtMa20, amtRatio20: amtRatio20 != null ? Number(amtRatio20.toFixed(2)) : null,
        turnoverPct: turnoverPct != null ? Number(turnoverPct.toFixed(2)) : null,
        turnoverMa20: turnoverMa20 != null ? Number(turnoverMa20.toFixed(2)) : null,
        turnoverRatio20: turnoverRatio20 != null ? Number(turnoverRatio20.toFixed(2)) : null,
        turnoverSum5: turnoverSum5 != null ? Number(turnoverSum5.toFixed(1)) : null,
        marketCap, floatCap, floatRatioPct,
        pe: profTtm > 0 ? Number((marketCap / profTtm).toFixed(2)) : null,
        peDenom: profTtm, peReason: profTtm <= 0 ? '近四季亏损' : null,
        pb: eq > 0 ? Number((marketCap / eq).toFixed(2)) : null, pbDenom: eq,
        ps: revTtm > 0 ? Number((marketCap / revTtm).toFixed(2)) : null, psDenom: revTtm,
        reportPeriod: i > 690 ? '2026-09-30' : i > 640 ? '2026-06-30' : '2025-12-31'
      });
    });

    const reportPeriods = [
      '2023-12-31', '2024-03-31', '2024-06-30', '2024-09-30', '2024-12-31',
      '2025-03-31', '2025-06-30', '2025-09-30', '2025-12-31',
      '2026-03-31', '2026-06-30', '2026-09-30'
    ];
    const qW = { '03-31': 0.22, '06-30': 0.47, '09-30': 0.73, '12-31': 1.0 };
    const sW = { '03-31': 0.22, '06-30': 0.25, '09-30': 0.26, '12-31': 0.27 };
    const lblMap = { '03-31': '一季报', '06-30': '中报', '09-30': '三季报', '12-31': '年报' };
    const trends = reportPeriods.map((period, idx) => {
      const mmdd = period.slice(5);
      const yrIdx = Number(period.slice(0, 4)) - 2023;
      const g = Math.pow(sec.lossRecent ? 0.96 : 1.16, yrIdx) * (0.95 + (idx % 3) * 0.03);
      const revCum = baseRevYi * 1e8 * g * qW[mmdd];
      const revQ = baseRevYi * 1e8 * g * sW[mmdd];
      const profCum = (sec.lossRecent && period >= '2025-12-31' ? -1.4 : Math.abs(baseProfitYi)) * 1e8 * g * qW[mmdd];
      const profQ = (sec.lossRecent && period >= '2025-12-31' ? -0.9 : Math.abs(baseProfitYi)) * 1e8 * g * sW[mmdd];
      const gm = sec.isBank ? null : 24.8 + (idx % 4) * 0.9 + yrIdx * 0.6;
      const nm = sec.lossRecent && period >= '2025-12-31' ? -4.2 : (profCum / revCum) * 100;
      const roe = sec.lossRecent && period >= '2025-12-31' ? -3.1 : (11.4 + yrIdx * 1.1) * qW[mmdd];
      const eps = profCum / sec.totalShares;
      const yoy = sec.lossRecent ? -14.2 : (12.8 + (idx % 4) * 3.1);
      return {
        period, label: period.slice(0, 4) + lblMap[mmdd],
        isAnnual: mmdd === '12-31', isLatest: period === '2026-09-30',
        publishedAt: mmdd === '12-31' ? `${Number(period.slice(0, 4)) + 1}-04-18` : `${period.slice(0, 4)}-${String(Number(period.slice(5, 7)) + 1).padStart(2, '0')}-24`,
        cum: {
          revenue: { v: revCum, unit: '元', yoy, yoyUnit: '%' },
          parent: { v: profCum, unit: '元', yoy: sec.lossRecent ? null : yoy + 5.7, yoyUnit: '%', yoyReason: sec.lossRecent ? '上年基数为负' : null },
          adjusted: { v: profCum * 0.91, unit: '元', yoy: sec.lossRecent ? null : yoy + 4.3, yoyUnit: '%', yoyReason: sec.lossRecent ? '上年基数为负' : null },
          roe: { v: roe, unit: '%', yoy: sec.lossRecent ? -4.8 : 1.42, yoyUnit: '百分点' },
          eps: { v: eps, unit: '元/股', yoy: sec.lossRecent ? null : yoy + 5.1, yoyUnit: '%', yoyReason: sec.lossRecent ? '上年基数为负' : null },
          cash_per_share: { v: eps * 1.24, unit: '元/股', yoy: yoy + 2.6, yoyUnit: '%' },
          gross_margin: { v: gm, unit: '%', reason: sec.isBank ? '银行业不适用' : null, yoy: sec.isBank ? null : 0.85, yoyUnit: '百分点' },
          net_margin: { v: nm, unit: '%', yoy: sec.lossRecent ? -6.1 : 0.64, yoyUnit: '百分点' }
        },
        qtr: {
          revenue: { v: revQ, unit: '元', yoy: yoy + 1.2, yoyUnit: '%' },
          parent: { v: profQ, unit: '元', yoy: sec.lossRecent ? null : yoy + 6.4, yoyUnit: '%', yoyReason: sec.lossRecent ? '上年基数为负' : null },
          adjusted: { v: profQ * 0.90, unit: '元', yoy: sec.lossRecent ? null : yoy + 5.2, yoyUnit: '%', yoyReason: sec.lossRecent ? '上年基数为负' : null },
          roe: { v: mmdd === '03-31' ? roe : null, unit: '%', reason: mmdd === '03-31' ? null : '缺单季直报值', yoy: null, yoyUnit: '百分点' },
          eps: { v: mmdd === '03-31' ? eps : null, unit: '元/股', reason: mmdd === '03-31' ? null : '缺单季直报值', yoy: null, yoyUnit: '%' },
          cash_per_share: { v: mmdd === '03-31' ? eps * 1.24 : null, unit: '元/股', reason: mmdd === '03-31' ? null : '缺单季直报值', yoy: null, yoyUnit: '%' },
          gross_margin: { v: gm != null ? gm + 0.3 : null, unit: '%', reason: sec.isBank ? '银行业不适用' : null, yoy: sec.isBank ? null : 0.92, yoyUnit: '百分点' },
          net_margin: { v: nm, unit: '%', yoy: sec.lossRecent ? -5.8 : 0.71, yoyUnit: '百分点' }
        }
      };
    });

    const dividends = sec.isBank ? [
      { year: '2026', period: '2026中报', sendVal: 1.50, send: '1.50 元', give: '—', change: '—', regDate: '2026-10-16', exDate: '2026-10-19', status: '已实施', pubDate: '2026-10-10' },
      { year: '2025', period: '2025年报', sendVal: 3.20, send: '3.20 元', give: '—', change: '—', regDate: '2026-06-19', exDate: '2026-06-22', status: '已实施', pubDate: '2026-06-12' },
      { year: '2025', period: '2025中报', sendVal: 1.45, send: '1.45 元', give: '—', change: '—', regDate: '2025-10-16', exDate: '2025-10-17', status: '已实施', pubDate: '2025-10-10' },
      { year: '2024', period: '2024年报', sendVal: 4.40, send: '4.40 元', give: '—', change: '—', regDate: '2025-06-19', exDate: '2025-06-20', status: '已实施', pubDate: '2025-06-13' },
      { year: '2023', period: '2023年报', sendVal: 4.10, send: '4.10 元', give: '—', change: '—', regDate: '2024-06-17', exDate: '2024-06-18', status: '已实施', pubDate: '2024-06-11' },
      { year: '2022', period: '2022年报', sendVal: 3.80, send: '3.80 元', give: '—', change: '—', regDate: '2023-06-14', exDate: '2023-06-15', status: '已实施', pubDate: '2023-06-08' }
    ] : sec.lossRecent ? [
      { year: '2024', period: '2024年报', sendVal: 1.20, send: '1.20 元', give: '—', change: '—', regDate: '2025-05-23', exDate: '2025-05-26', status: '已实施', pubDate: '2025-05-16' },
      { year: '2023', period: '2023年报', sendVal: 1.80, send: '1.80 元', give: '—', change: '—', regDate: '2024-05-23', exDate: '2024-05-24', status: '已实施', pubDate: '2024-05-17' },
      { year: '2022', period: '2022年报', sendVal: 1.50, send: '1.50 元', give: '—', change: '—', regDate: '2023-05-19', exDate: '2023-05-22', status: '已实施', pubDate: '2023-05-15' }
    ] : [
      { year: '2026', period: '2026中报', sendVal: 1.80, send: '1.80 元', give: '—', change: '—', regDate: '2026-09-22', exDate: '2026-09-23', status: '已实施', pubDate: '2026-09-16' },
      { year: '2025', period: '2025年报', sendVal: 4.50, send: '4.50 元', give: '—', change: '2.0股', regDate: '2026-05-29', exDate: '2026-06-01', status: '已实施', pubDate: '2026-05-22' },
      { year: '2024', period: '2024年报', sendVal: 3.60, send: '3.60 元', give: '—', change: '—', regDate: '2025-05-28', exDate: '2025-05-29', status: '已实施', pubDate: '2025-05-21' },
      { year: '2023', period: '2023年报', sendVal: 2.90, send: '2.90 元', give: '—', change: '—', regDate: '2024-05-24', exDate: '2024-05-27', status: '已实施', pubDate: '2024-05-20' },
      { year: '2022', period: '2022年报', sendVal: 2.10, send: '2.10 元', give: '—', change: '—', regDate: '2023-05-24', exDate: '2023-05-25', status: '已实施', pubDate: '2023-05-18' }
    ];

    const business = {
      '2026-06-30': {
        label: '2026中报',
        product: sec.isBank ? [
          { name: '利息净收入', income: 146.2e8, ratio: 71.4 },
          { name: '手续费及佣金净收入', income: 39.8e8, ratio: 19.4 },
          { name: '投资与公允价值变动收益', income: 18.8e8, ratio: 9.2 }
        ] : [
          { name: '大储液冷系统及电芯', income: 68.4e8, ratio: 54.2 },
          { name: '工商业分布式储能', income: 32.1e8, ratio: 25.4 },
          { name: '户用储能及电池模组', income: 19.5e8, ratio: 15.5 },
          { name: '其他主营与运维服务', income: 6.2e8, ratio: 4.9 }
        ],
        industry: [
          { name: '新能源电力与储能', income: 108.6e8, ratio: 86.1 },
          { name: '工业节能与微电网', income: 13.8e8, ratio: 10.9 },
          { name: '其他行业', income: 3.8e8, ratio: 3.0 }
        ],
        region: [
          { name: '中国大陆', income: 86.6e8, ratio: 68.6 },
          { name: '欧洲及中东', income: 25.8e8, ratio: 20.4 },
          { name: '北美及亚太其他', income: 13.8e8, ratio: 11.0 }
        ]
      },
      '2025-12-31': {
        label: '2025年报',
        product: [
          { name: '大储液冷系统及电芯', income: 121.5e8, ratio: 51.8 },
          { name: '工商业分布式储能', income: 61.2e8, ratio: 26.1 },
          { name: '户用储能及电池模组', income: 39.8e8, ratio: 17.0 },
          { name: '其他主营与运维服务', income: 12.0e8, ratio: 5.1 }
        ],
        industry: [
          { name: '新能源电力与储能', income: 199.8e8, ratio: 85.2 },
          { name: '工业节能与微电网', income: 26.5e8, ratio: 11.3 },
          { name: '其他行业', income: 8.2e8, ratio: 3.5 }
        ],
        region: [
          { name: '中国大陆', income: 168.4e8, ratio: 71.8 },
          { name: '欧洲及中东', income: 43.2e8, ratio: 18.4 },
          { name: '北美及亚太其他', income: 22.9e8, ratio: 9.8 }
        ]
      }
    };

    const lastValid = daily.findLast(d => !d.suspended);
    const peerList = [
      { name: sec.name, sid: sec.sid, current: true, market_value: lastValid.marketCap, change_rate_5_days: 3.42, operating_income_total: 186.4e8, parent_holder_net_profit: sec.lossRecent ? -2.9e8 : 18.9e8, index_weighted_avg_roe: sec.lossRecent ? -2.4 : 11.8, pe_ttm: lastValid.pe },
      { name: '远景能源科技', sid: null, market_value: 842.0e8, change_rate_5_days: 5.18, operating_income_total: 312.5e8, parent_holder_net_profit: 34.6e8, index_weighted_avg_roe: 14.2, pe_ttm: 23.6 },
      { name: '明曜电池', sid: null, market_value: 396.5e8, change_rate_5_days: -3.24, operating_income_total: 158.0e8, parent_holder_net_profit: 14.2e8, index_weighted_avg_roe: 10.4, pe_ttm: 27.8 },
      { name: '昆仑新材', sid: null, market_value: 268.2e8, change_rate_5_days: 0.94, operating_income_total: 118.6e8, parent_holder_net_profit: 9.8e8, index_weighted_avg_roe: 7.8, pe_ttm: 28.4 },
      { name: '海辰精密', sid: '002918.SZ', market_value: 152.0e8, change_rate_5_days: -4.12, operating_income_total: 49.5e8, parent_holder_net_profit: -1.8e8, index_weighted_avg_roe: -1.9, pe_ttm: null },
      { name: '星澜光学', sid: '603612.SH', market_value: 142.8e8, change_rate_5_days: -1.86, operating_income_total: 64.2e8, parent_holder_net_profit: 7.4e8, index_weighted_avg_roe: 9.6, pe_ttm: 19.2 },
      { name: '栖川储能', sid: '002965.SZ', market_value: 127.4e8, change_rate_5_days: 2.15, operating_income_total: 52.8e8, parent_holder_net_profit: 5.1e8, index_weighted_avg_roe: 8.9, pe_ttm: 25.1 }
    ].filter((p, idx, arr) => arr.findIndex(x => x.name === p.name) === idx);

    return { daily, trends, dividends, business, peerList, peerAsOf: AS_OF, peerMedianPe: 25.1 };
  }

  function buildEtfDataset(sec) {
    const r = seeded(sec.seed);
    let nav = sec.baseNav, shares = sec.baseShares;
    const rows = [], amtWin = [];

    CALENDAR.forEach((date, i) => {
      const prevShares = shares;
      const shock = Math.sin(i / 58 + sec.seed % 5) * 0.003 + (r() - 0.494) * 0.022;
      let ratio = 1, convNote = null;
      if (sec.conversion && date === sec.conversion.date) {
        ratio = sec.conversion.ratio; nav /= ratio; shares *= ratio; convNote = `已折算 ×${ratio}`;
      } else {
        nav = Math.max(0.5, nav * (1 + shock));
      }
      const flowBias = (i > 680 ? 0.0035 : 0) + (r() - 0.485) * 0.011;
      const nextShares = Math.round(Math.max(10e8, shares * (1 + flowBias)) / 1e6) * 1e6;
      const rawDiff = i === 0 ? null : nextShares - prevShares;
      const compDiff = i === 0 ? null : nextShares - prevShares * ratio;
      shares = nextShares;

      const premiumPct = (r() - 0.49) * 0.42;
      const close = Number((nav * (1 + premiumPct / 100)).toFixed(3));
      const amountYuan = Math.round(sec.baseAmt * (0.55 + r() * 1.45) * (Math.abs(flowBias) > 0.006 ? 1.6 : 1));
      const volumeShares = Math.round(amountYuan / close);
      const amtRatio20 = amtWin.length >= 20 ? amountYuan / (amtWin.slice(-20).reduce((a, b) => a + b, 0) / 20) : null;
      amtWin.push(amountYuan);

      const isStag = sec.staggered && date === AS_OF;
      const dayNav = isStag ? null : Number(nav.toFixed(4));
      const dayCumNav = isStag ? null : Number((nav * 1.10).toFixed(4));
      const dayShares = isStag ? null : shares;
      const dayCompDiff = isStag ? null : compDiff;
      const dayFlow = (isStag || dayCompDiff == null) ? null : dayCompDiff * dayNav;
      const prevClose = rows.length ? rows[rows.length - 1].close : close;

      rows.push({
        date, close,
        changePct: rows.length ? Number(((close - prevClose) / prevClose * 100).toFixed(2)) : 0,
        unitNav: dayNav, cumNav: dayCumNav,
        premiumPct: isStag ? null : Number(((close / dayNav - 1) * 100).toFixed(2)),
        amountYuan, volumeShares,
        amtRatio20: amtRatio20 != null ? Number(amtRatio20.toFixed(2)) : null,
        shares: dayShares, rawDiff: isStag ? null : rawDiff, compDiff: dayCompDiff,
        flowYuan: dayFlow, assetsYuan: isStag ? null : dayShares * dayNav,
        ratio, convNote, dividend: date === '2026-01-16' ? 0.045 : null
      });
    });

    const portfolio = {
      '2026-09-30': {
        label: '2026三季报', publishedAt: '2026-10-26',
        positions: [
          { rank: 1, name: '云岚电芯', sid: '688901.SH', code: '688901', amount: 184.2e8, weight: 6.42 },
          { rank: 2, name: '东海银行', sid: '601988.SH', code: '601988', amount: 142.6e8, weight: 4.97 },
          { rank: 3, name: '贵州茅台（示例）', sid: null, code: '600519', amount: 128.4e8, weight: 4.48 },
          { rank: 4, name: '宁德时代（示例）', sid: null, code: '300750', amount: 109.5e8, weight: 3.82 },
          { rank: 5, name: '中国平安（示例）', sid: null, code: '601318', amount: 88.2e8, weight: 3.08 },
          { rank: 6, name: '招商银行（示例）', sid: null, code: '600036', amount: 79.6e8, weight: 2.78 },
          { rank: 7, name: '星澜光学', sid: '603612.SH', code: '603612', amount: 64.5e8, weight: 2.25 },
          { rank: 8, name: '紫金矿业（示例）', sid: null, code: '601899', amount: 58.1e8, weight: 2.03 },
          { rank: 9, name: '美的集团（示例）', sid: null, code: '000333', amount: 53.9e8, weight: 1.88 },
          { rank: 10, name: '海辰精密', sid: '002918.SZ', code: '002918', amount: 46.8e8, weight: 1.63 }
        ],
        assets: [
          { name: '权益投资（股票）', amount: 2831.4e8, weight: 98.72 },
          { name: '银行存款与结算备付金', amount: 29.8e8, weight: 1.04 },
          { name: '其他资产', amount: 6.9e8, weight: 0.24 }
        ],
        industries: [
          { name: '制造业', weight: 54.62 },
          { name: '金融业', weight: 22.84 },
          { name: '信息传输、软件和信息技术服务业', weight: 8.45 },
          { name: '电力、热力、燃气及水生产和供应业', weight: 4.18 },
          { name: '采矿业', weight: 3.92 },
          { name: '交通运输、仓储和邮政业', weight: 2.74 },
          { name: '其他行业合计', weight: 1.97 }
        ]
      },
      '2026-06-30': {
        label: '2026中报', publishedAt: '2026-08-29',
        positions: [
          { rank: 1, name: '云岚电芯', sid: '688901.SH', code: '688901', amount: 162.8e8, weight: 6.08 },
          { rank: 2, name: '东海银行', sid: '601988.SH', code: '601988', amount: 138.2e8, weight: 5.16 },
          { rank: 3, name: '贵州茅台（示例）', sid: null, code: '600519', amount: 121.0e8, weight: 4.52 },
          { rank: 4, name: '宁德时代（示例）', sid: null, code: '300750', amount: 102.4e8, weight: 3.83 },
          { rank: 5, name: '中国平安（示例）', sid: null, code: '601318', amount: 85.1e8, weight: 3.18 },
          { rank: 6, name: '招商银行（示例）', sid: null, code: '600036', amount: 74.2e8, weight: 2.77 },
          { rank: 7, name: '星澜光学', sid: '603612.SH', code: '603612', amount: 59.4e8, weight: 2.22 },
          { rank: 8, name: '紫金矿业（示例）', sid: null, code: '601899', amount: 54.0e8, weight: 2.02 },
          { rank: 9, name: '美的集团（示例）', sid: null, code: '000333', amount: 50.8e8, weight: 1.90 },
          { rank: 10, name: '澄川装备', sid: '300882.SZ', code: '300882', amount: 42.1e8, weight: 1.57 }
        ],
        assets: [
          { name: '权益投资（股票）', amount: 2639.0e8, weight: 98.58 },
          { name: '银行存款与结算备付金', amount: 31.2e8, weight: 1.17 },
          { name: '其他资产', amount: 6.7e8, weight: 0.25 }
        ],
        industries: [
          { name: '制造业', weight: 53.80 },
          { name: '金融业', weight: 23.45 },
          { name: '信息传输、软件和信息技术服务业', weight: 8.12 },
          { name: '电力、热力、燃气及水生产和供应业', weight: 4.30 },
          { name: '采矿业', weight: 4.01 },
          { name: '交通运输、仓储和邮政业', weight: 2.86 },
          { name: '其他行业合计', weight: 2.04 }
        ]
      }
    };

    const notices = [
      { date: '2026-10-26', category: 'report', tag: '定期报告', title: `${sec.name} 2026 年第三季度报告` },
      { date: '2026-08-29', category: 'report', tag: '定期报告', title: `${sec.name} 2026 年中期报告` },
      ...(sec.conversion ? [{ date: '2026-06-16', category: 'event', tag: '折算公告', title: `${sec.name} 基金份额折算结果公告（1 份拆分为 ${sec.conversion.ratio} 份，生效日 ${sec.conversion.date}）` }] : []),
      { date: '2026-04-22', category: 'report', tag: '定期报告', title: `${sec.name} 2026 年第一季度报告` },
      { date: '2026-03-30', category: 'report', tag: '定期报告', title: `${sec.name} 2025 年年度报告` },
      { date: '2026-01-12', category: 'event', tag: '分红公告', title: `${sec.name} 2026 年度第一次收益分配公告（每 10 份派现 0.45 元）` },
      { date: '2025-11-18', category: 'other', tag: '例行更新', title: `${sec.name} 招募说明书及基金产品资料概要更新` }
    ];
    return { rows, portfolio, notices };
  }

  SECURITIES.forEach(s => {
    if (s.kind === 'stock') STOCK_DATA.set(s.sid, buildStockDataset(s));
    else ETF_DATA.set(s.sid, buildEtfDataset(s));
  });

  function aggregateBars(daily, period) {
    if (period === 'day') return daily.map(d => ({ ...d, fromDate: d.date }));
    const keyOf = dateStr => {
      if (period === 'month') return dateStr.slice(0, 7);
      const d = new Date(dateStr + 'T00:00:00Z');
      const day = d.getUTCDay() || 7;
      d.setUTCDate(d.getUTCDate() + 4 - day);
      const ys = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
      return `${d.getUTCFullYear()}-W${String(Math.ceil((((d - ys) / 86400000) + 1) / 7)).padStart(2, '0')}`;
    };
    const groups = new Map();
    daily.forEach(d => {
      if (d.suspended) return;
      const k = keyOf(d.date);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(d);
    });
    const out = [];
    let prevClose = null;
    groups.forEach(list => {
      const first = list[0], last = list[list.length - 1];
      const base = prevClose ?? first.prevClose;
      prevClose = last.close;
      out.push({
        ...last, fromDate: first.date, open: first.open,
        high: Math.max(...list.map(x => x.high)), low: Math.min(...list.map(x => x.low)),
        prevClose: base, change: Number((last.close - base).toFixed(2)),
        changePct: base > 0 ? Number(((last.close - base) / base * 100).toFixed(2)) : null,
        volumeLots: list.reduce((a, b) => a + (b.volumeLots || 0), 0),
        amountYuan: list.reduce((a, b) => a + (b.amountYuan || 0), 0),
        turnoverPct: list.every(x => finite(x.turnoverPct)) ? Number(list.reduce((a, b) => a + b.turnoverPct, 0).toFixed(2)) : null
      });
    });
    return out;
  }

  // ---------- 4. 全局状态与分区图表实例管理 ----------
  const state = {
    railCollapsed: false,
    railTab: 'favorites',
    railKind: 'all',
    query: '',
    favorites: ['688901.SH', '510300.SH', '512100.SH', '002918.SZ', '601988.SH', '300882.SZ', '603612.SH', '510050.SH'],
    recent: ['688901.SH', '510300.SH', '512100.SH', '300882.SZ'],
    selectedSid: '688901.SH',
    returnStack: null,

    // 个股各区状态
    stockPeriod: 'day', stockRange: '12', stockCustom: null, stockVisible: null,
    stockSubLayer: 'turnover', stockPriceMa: [5, 10, 20, 30, 250], stockMidMa: [5, 10], stockShowTurnMa20: true,
    stockPinned: null,
    anchorsBySid: {},
    stockDownloadOpts: { finance: true, business: true, peers: false },
    bizPeriod: '2026-06-30', bizDim: 'product',
    peerMetric: 'market_value', peerShowAll: false,
    finMode: 'cum', finAnnualOnly: false, finPeriod: '2026-09-30', finMetric: 'revenue',
    valView: 'detail', // detail | trend
    valTrendMetric: 'marketCap', // marketCap | pe | pb | ps
    divView: 'yield', // yield | plans

    // ETF 各区状态
    etfMainMode: 'price-nav', etfSubLayer: 'flow', etfRange: '12', etfCustom: null, etfVisible: null,
    etfPinned: null,
    etfPortfolioPeriod: '2026-09-30',
    etfTrackRange: '12',
    etfNoticeFilter: 'all',

    job: null
  };
  SECURITIES.forEach(s => { if (s.kind === 'stock') state.anchorsBySid[s.sid] = { ...(s.defaultAnchors || { low: null, high: null }) }; });

  // 按 key 独立管理 ECharts，局部重绘单个板块不破坏滚动位置和其他图表
  const chartRegistry = new Map();
  function registerChart(key, entry) {
    disposeChart(key);
    chartRegistry.set(key, entry);
  }
  function disposeChart(key) {
    const old = chartRegistry.get(key);
    if (!old) return;
    try { old.cleanup?.(); } catch { /* ignore */ }
    try { old.ro?.disconnect(); } catch { /* ignore */ }
    try { old.inst?.dispose(); } catch { /* ignore */ }
    chartRegistry.delete(key);
  }
  function disposeAllCharts() {
    [...chartRegistry.keys()].forEach(disposeChart);
  }

  let scrollSpyObs = null;
  function setupScrollSpy(anchors) {
    if (scrollSpyObs) { scrollSpyObs.disconnect(); scrollSpyObs = null; }
    const setCurrent = id => {
      $('anchor-links').querySelectorAll('a').forEach(a => {
        if (a.dataset.target === id) a.setAttribute('aria-current', 'location');
        else a.removeAttribute('aria-current');
      });
    };
    const targets = anchors.map(([id]) => $(id)).filter(Boolean);
    if (!targets.length) return;
    setCurrent(anchors[0][0]);
    scrollSpyObs = new IntersectionObserver(entries => {
      const vis = entries.filter(e => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (vis.length) setCurrent(vis[0].target.id);
    }, { rootMargin: '-42px 0px -65% 0px', threshold: 0 });
    targets.forEach(t => scrollSpyObs.observe(t));
  }

  let toastTimer = null;
  function toast(text) {
    const el = $('toast');
    el.textContent = text;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3400);
  }

  // ---------- 5. 导航与深浅主题 ----------
  function initNav() {
    const pages = [
      ['overview', '行情总览', 'M3 14l5-5 4 3 6-8M15 4h3v3', 'overview.html'],
      ['fund-flows', '大资金动向', 'M4 5v14h16M8 15V9m5 6V5m5 10v-4', 'fund-flows.html'],
      ['stock-query', '标的查询', 'M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0', 'stock-query.html']
    ];
    const icon = path => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
    $('site-nav').innerHTML = `
      <a class="brand" href="overview.html" aria-label="TheWolf 行情总览">
        <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6z"/><path d="M8 13l8 10 8-10M16 23v5"/></svg>
        <span>THE WOLF<small>个人研究工作台</small></span>
      </a>
      <p class="nav-group">市场研究</p>
      <nav aria-label="市场研究">${pages.map(([id, name, path, href]) =>
        `<a href="${href}"${id === 'stock-query' ? ' aria-current="page"' : ''}>${icon(path)}<span>${name}</span>${id === 'stock-query' ? '<i aria-hidden="true"></i>' : ''}</a>`).join('')}</nav>
      <nav class="console-nav" aria-label="工作台"><a href="../workspace/data-console.html">${icon('M3 4h18v16H3zM3 9h18M9 9v11')}<span>数据控制台</span></a></nav>
      <div class="nav-bottom"><span class="status-dot" aria-hidden="true"></span>R6 正式设计稿<span class="nav-version">01</span></div>`;

    const navToggle = $('nav-toggle');
    navToggle.addEventListener('click', () => {
      const open = document.body.classList.toggle('nav-open');
      navToggle.setAttribute('aria-expanded', String(open));
    });
    $('nav-backdrop').addEventListener('click', () => {
      document.body.classList.remove('nav-open');
      navToggle.setAttribute('aria-expanded', 'false');
    });

    function applyTheme(theme, push) {
      const dark = theme === 'dark';
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
      $('theme-toggle').setAttribute('aria-pressed', String(dark));
      $('theme-toggle').textContent = dark ? '浅色模式' : '深色模式';
      document.querySelectorAll('#site-nav a[href]').forEach(link => {
        const href = link.getAttribute('href');
        if (!href || href.startsWith('#')) return;
        try {
          const url = new URL(href, location.href);
          if (url.pathname.endsWith('.html')) {
            if (dark) url.searchParams.set('theme', 'dark'); else url.searchParams.delete('theme');
            link.href = url.href;
          }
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
    $('theme-toggle').addEventListener('click', () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true));
    applyTheme(new URLSearchParams(location.search).get('theme'), false);
  }

  // ---------- 6. 全站统一触控板图表手势 ----------
  function bindChartWheel(host, chartInst, getDates, { sliderZonePx = 28, leftPad = 48, rightPad = 24, minSpan = 10 } = {}) {
    let accumX = 0, lastHorizTs = 0, pinch = null, safari = null;
    const readCurrent = () => {
      const dates = getDates();
      const dz = chartInst.getOption()?.dataZoom?.[0];
      if (!dz || dates.length < 2) return null;
      const last = dates.length - 1;
      const start = finite(dz.startValue) ? dz.startValue : Math.round((dz.start ?? 0) / 100 * last);
      const end = finite(dz.endValue) ? dz.endValue : Math.round((dz.end ?? 100) / 100 * last);
      return { start: Math.max(0, Math.min(last, start)), end: Math.max(0, Math.min(last, end)), last };
    };
    const clamp = (sf, spanF, minS, last) => {
      const sp = Math.max(minS, Math.min(last, Math.round(spanF)));
      const s = Math.max(0, Math.min(last - sp, Math.round(sf)));
      return [s, s + sp];
    };
    const onWheel = event => {
      const cur = readCurrent();
      if (!cur) return;
      const { start, end, last } = cur;
      const span = Math.max(1, end - start), minS = Math.min(minSpan, last);
      const rect = host.getBoundingClientRect();
      const plotW = Math.max(120, rect.width - leftPad - rightPad);
      const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - leftPad) / plotW));
      const inSlider = (rect.bottom - event.clientY) <= sliderZonePx;
      const dx = event.deltaX || 0, dy = event.deltaY || 0;
      const absX = Math.abs(dx), absY = Math.abs(dy);

      if (event.ctrlKey && absY > 0) {
        event.preventDefault();
        const now = event.timeStamp || Date.now();
        if (!pinch || now - pinch.ts > 220 || start !== pinch.ds || end !== pinch.de) pinch = { start, end, ds: start, de: end, ts: now };
        const factor = Math.exp(Math.max(-40, Math.min(40, dy)) * 0.012);
        const curSpan = Math.max(minS, pinch.end - pinch.start);
        const nextSpan = Math.max(minS, Math.min(last, curSpan * factor));
        const anchor = pinch.start + curSpan * ratio;
        const nsf = Math.max(0, Math.min(last - nextSpan, anchor - nextSpan * ratio));
        pinch.start = nsf; pinch.end = nsf + nextSpan; pinch.ts = now;
        const [ns, ne] = clamp(nsf, nextSpan, minS, last);
        if (ns !== start || ne !== end) { pinch.ds = ns; pinch.de = ne; chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: ns, endValue: ne }); }
        return;
      }
      if (absX > absY && absX > 0) {
        event.preventDefault();
        if (span >= last) { accumX = 0; return; }
        const now = event.timeStamp || Date.now();
        if (now - lastHorizTs > 180 || (accumX !== 0 && Math.sign(dx) !== Math.sign(accumX))) accumX = 0;
        lastHorizTs = now; accumX += dx;
        const pxPerBar = Math.max(1.5, plotW / Math.max(1, span));
        const shift = Math.trunc(accumX / pxPerBar);
        if (!shift) return;
        accumX -= shift * pxPerBar;
        const ns = Math.max(0, Math.min(last - span, start + shift));
        if (ns !== start) chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: ns, endValue: ns + span });
        return;
      }
      if (inSlider && absY > 0) {
        event.preventDefault();
        const f = Math.min(0.28, Math.max(0.08, absY / 360));
        const nextSpan = dy < 0 ? Math.max(minS, Math.round(span * (1 - f))) : Math.min(last, Math.round(span * (1 + f)));
        const anchor = start + span * ratio;
        const ns = Math.max(0, Math.min(last - nextSpan, Math.round(anchor - nextSpan * ratio)));
        if (ns !== start || ns + nextSpan !== end) chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: ns, endValue: ns + nextSpan });
      }
    };
    const onGStart = e => {
      const cur = readCurrent(); if (!cur) return;
      e.preventDefault();
      const rect = host.getBoundingClientRect();
      const plotW = Math.max(120, rect.width - leftPad - rightPad);
      const cx = typeof e.clientX === 'number' ? e.clientX : rect.left + rect.width * 0.5;
      safari = { start: cur.start, end: cur.end, ratio: Math.max(0, Math.min(1, (cx - rect.left - leftPad) / plotW)) };
    };
    const onGChange = e => {
      if (!safari) return;
      const cur = readCurrent(); if (!cur) return;
      e.preventDefault();
      const minS = Math.min(minSpan, cur.last), base = Math.max(minS, safari.end - safari.start);
      const next = Math.max(minS, Math.min(cur.last, base / Math.max(0.2, Math.min(5, e.scale || 1))));
      const anchor = safari.start + base * safari.ratio;
      const [ns, ne] = clamp(anchor - next * safari.ratio, next, minS, cur.last);
      if (ns !== cur.start || ne !== cur.end) chartInst.dispatchAction({ type: 'dataZoom', dataZoomIndex: 0, startValue: ns, endValue: ne });
    };
    const onGEnd = e => { if (safari) e.preventDefault(); safari = null; };
    host.addEventListener('wheel', onWheel, { passive: false });
    host.addEventListener('gesturestart', onGStart, { passive: false });
    host.addEventListener('gesturechange', onGChange, { passive: false });
    host.addEventListener('gestureend', onGEnd, { passive: false });
    return () => {
      host.removeEventListener('wheel', onWheel);
      host.removeEventListener('gesturestart', onGStart);
      host.removeEventListener('gesturechange', onGChange);
      host.removeEventListener('gestureend', onGEnd);
    };
  }

  // ---------- 7. 摘要计算与任务模拟 ----------
  function latestQuote(sec) {
    if (!sec.cached) return { close: null, changePct: null, date: null };
    if (sec.kind === 'stock') {
      const d = STOCK_DATA.get(sec.sid).daily.findLast(x => !x.suspended);
      return { close: d.close, changePct: d.changePct, date: d.date };
    }
    const last = ETF_DATA.get(sec.sid).rows.at(-1);
    return { close: last.close, changePct: last.changePct, date: last.date };
  }

  function latestEtfSnapshot(sec) {
    const rows = ETF_DATA.get(sec.sid).rows;
    const priceRow = rows.findLast(r => finite(r.close));
    const navRow = rows.findLast(r => finite(r.unitNav));
    const flowRow = rows.findLast(r => finite(r.flowYuan));
    const sumWin = n => {
      const slice = rows.slice(0, rows.indexOf(flowRow) + 1).slice(-n);
      const valid = slice.filter(x => finite(x.flowYuan));
      return { amount: valid.length ? valid.reduce((a, b) => a + b.flowYuan, 0) : null, valid: valid.length, target: n };
    };
    return { priceRow, navRow, flowRow, staggered: priceRow && navRow && priceRow.date !== navRow.date, totals: [5, 20, 60].map(sumWin) };
  }

  function windowForDates(dates, preset, custom) {
    const last = dates.length - 1;
    if (last < 0) return { start: 0, end: 0 };
    if (preset === 'custom' && custom) {
      let s = dates.findIndex(d => d >= custom.start); if (s < 0) s = 0;
      let e = last; for (let i = last; i >= 0; i--) { if (dates[i] <= custom.end) { e = i; break; } }
      return s <= e ? { start: s, end: e } : { start: 0, end: last };
    }
    if (preset === 'all') return { start: 0, end: last };
    const idx = dates.findIndex(d => d >= monthsBefore(dates[last], Number(preset) || 12));
    return { start: idx < 0 ? 0 : idx, end: last };
  }

  let jobTimer = null;
  function runSimulatedJob({ title, items, onComplete, allowPartial = false }) {
    clearTimeout(jobTimer);
    state.job = { status: 'running', title, done: 0, total: items.length, items: items.map(it => ({ ...it, status: 'queued', reason: '' })) };
    renderJobPill();
    let step = 0;
    const tick = () => {
      if (!state.job || state.job.status !== 'running') return;
      if (step < state.job.items.length) {
        const cur = state.job.items[step];
        cur.status = (allowPartial && step === state.job.items.length - 1) ? 'failed' : 'succeeded';
        cur.reason = cur.status === 'failed' ? '辅助渠道响应超时（主源行情已保存，可随时手动重试）' : '已按缺口补入';
        state.job.done = ++step;
        renderJobPill();
        jobTimer = setTimeout(tick, 300);
      } else {
        onComplete?.();
        if (state.job.items.some(x => x.status === 'failed')) { state.job.status = 'partial'; renderJobPill(); }
        else { state.job = null; renderJobPill(); toast(`${title}：已完成`); }
        renderAll();
      }
    };
    jobTimer = setTimeout(tick, 200);
  }

  function renderJobPill() {
    const pill = $('job-pill'), job = state.job;
    if (!job) { pill.hidden = true; return; }
    pill.hidden = false;
    pill.className = 'sq-job-pill ' + (job.status === 'running' ? 'is-active' : 'is-warn');
    $('job-pill-open').textContent = job.status === 'running' ? `${job.title} ${job.done}/${job.total}` : `${job.title} · 部分完成`;
    $('job-pill-action').textContent = job.status === 'running' ? '取消' : '重试';
  }

  function openJobDialog() {
    const job = state.job; if (!job) return;
    $('job-dialog-title').textContent = `${job.title} · 任务明细`;
    $('job-dialog-body').innerHTML = `<div class="sq-table-wrap"><table class="sq-table">
      <thead><tr><th>分项</th><th>状态</th><th class="text-left">说明</th></tr></thead>
      <tbody>${job.items.map(it => `<tr><td><strong>${esc(it.name)}</strong></td>
        <td>${it.status === 'succeeded' ? '已补入' : it.status === 'failed' ? '<span class="sq-pill warn">失败</span>' : '排队中'}</td>
        <td class="text-left" style="white-space:normal;">${esc(it.reason || '等待执行')}</td></tr>`).join('')}</tbody></table></div>`;
    $('job-dialog-actions').innerHTML = job.status === 'running'
      ? `<button type="button" class="outline-button" id="dlg-job-cancel">取消任务</button>`
      : `<button type="button" class="sq-primary-btn" id="dlg-job-retry">手动重试失败项</button><button type="button" class="outline-button" id="dlg-job-dismiss">关闭提醒</button>`;
    $('dlg-job-cancel')?.addEventListener('click', () => { clearTimeout(jobTimer); state.job = null; $('job-dialog').close(); renderJobPill(); toast('已取消任务'); });
    $('dlg-job-retry')?.addEventListener('click', () => { const retryItems = job.items.filter(x => x.status === 'failed'); $('job-dialog').close(); runSimulatedJob({ title: `重试 · ${job.title}`, items: retryItems }); });
    $('dlg-job-dismiss')?.addEventListener('click', () => { state.job = null; $('job-dialog').close(); renderJobPill(); });
    $('job-dialog').showModal();
  }

  // ---------- 8. 顶栏与 198px 左侧标的栏 ----------
  function renderHeader() {
    const cachedCount = SECURITIES.filter(s => s.cached).length;
    $('header-catalog-meta').innerHTML = `沪深目录 · 已缓存 <strong>${cachedCount}</strong> / 示例 ${SECURITIES.length} 只 · 截至 <time>${AS_OF}</time> 收盘`;
    const sec = SEC_MAP.get(state.selectedSid);
    const ops = $('header-security-ops');
    const refreshSvg = `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M16 7A6 6 0 1 0 16 13M16 3v4h-4"/></svg>`;

    if (sec.kind === 'stock') {
      const optCount = Object.values(state.stockDownloadOpts).filter(Boolean).length;
      ops.innerHTML = `
        <details class="tool-popover${optCount ? ' has-active' : ''}" id="stock-scope-popover">
          <summary title="可选随主更新一并补齐的补充资料">范围${optCount ? ` (+${optCount})` : ''} ▾</summary>
          <div class="tool-popover-panel">
            <div class="popover-head"><span>本次更新包含范围</span><button type="button" data-close-pop>收起</button></div>
            <div class="sq-scope-list">
              <label class="sq-scope-item is-fixed"><input type="checkbox" checked disabled><div><strong>不复权日线 + 股本变动（默认）</strong><small>近 3 年日 K、停牌标记与总股本/流通 A 股</small></div></label>
              <label class="sq-scope-item"><input type="checkbox" data-dl-opt="finance"${state.stockDownloadOpts.finance ? ' checked' : ''}><div><strong>财务四表与近年分红</strong><small>利润/资产负债/现金流/每股指标与披露原文</small></div></label>
              <label class="sq-scope-item"><input type="checkbox" data-dl-opt="business"${state.stockDownloadOpts.business ? ' checked' : ''}><div><strong>经营分析（F10 辅源）</strong><small>主业介绍与产品/行业/地区三维收入构成</small></div></label>
              <label class="sq-scope-item"><input type="checkbox" data-dl-opt="peers"${state.stockDownloadOpts.peers ? ' checked' : ''}><div><strong>行业对比（同花顺辅源）</strong><small>三级行业同行名单、六项指标排名与中位数</small></div></label>
            </div>
            <p class="popover-hint">按缺口拉取，已齐区间零请求；辅源失败不阻断日线与估值。</p>
          </div>
        </details>
        <button type="button" id="primary-update-btn" class="${sec.cached ? 'outline-button' : 'sq-primary-btn'}">${refreshSvg}${sec.cached ? '更新数据' : '下载数据'}</button>`;
    } else {
      ops.innerHTML = `
        <button type="button" id="etf-reports-btn" class="outline-button">${sec.reportLoaded ? '刷新报告' : '加载报告'}</button>
        <button type="button" id="primary-update-btn" class="${sec.cached ? 'outline-button' : 'sq-primary-btn'}">${refreshSvg}${sec.cached ? '更新数据' : '下载数据'}</button>`;
    }

    $('primary-update-btn').addEventListener('click', () => triggerSecurityUpdate(sec));
    $('etf-reports-btn')?.addEventListener('click', () => triggerEtfReports(sec));
    ops.querySelectorAll('input[data-dl-opt]').forEach(cb => cb.addEventListener('change', () => { state.stockDownloadOpts[cb.dataset.dlOpt] = cb.checked; renderHeader(); }));
    ops.querySelectorAll('[data-close-pop]').forEach(b => b.addEventListener('click', () => { b.closest('details').open = false; }));
  }

  function triggerSecurityUpdate(sec) {
    if (sec.kind === 'stock') {
      const items = [{ name: `${sec.name} · 不复权日线与股本` }];
      if (state.stockDownloadOpts.finance) items.push({ name: '财务四表与近年分红' });
      if (state.stockDownloadOpts.business) items.push({ name: '经营分析（F10）' });
      if (state.stockDownloadOpts.peers) items.push({ name: '行业对比（同花顺）' });
      runSimulatedJob({
        title: `${sec.cached ? '更新' : '下载'} ${sec.name}`, items,
        onComplete: () => {
          sec.cached = true;
          if (state.stockDownloadOpts.finance) sec.hasFinance = true;
          if (state.stockDownloadOpts.business) sec.hasBusiness = true;
          if (state.stockDownloadOpts.peers) sec.hasPeers = true;
        }
      });
    } else {
      runSimulatedJob({
        title: `${sec.cached ? '更新' : '下载'} ${sec.shortName || sec.name}`,
        items: [{ name: '场内日 K 与日终份额' }, { name: '单位/累计净值（麦蕊）' }, { name: '基金档案（jj/jjgk）' }],
        onComplete: () => { sec.cached = true; }
      });
    }
  }
  function triggerEtfReports(sec) {
    runSimulatedJob({
      title: `加载报告 · ${sec.shortName || sec.name}`,
      items: [{ name: '交易所公告索引与折算核验' }, { name: '持有人结构解析' }, { name: '前十大重仓与行业分布' }],
      onComplete: () => { sec.reportLoaded = true; }
    });
  }

  function renderRail() {
    $('sq-workspace').classList.toggle('rail-collapsed', state.railCollapsed);
    $('rail-toggle').setAttribute('aria-expanded', String(!state.railCollapsed));
    $('fav-count').textContent = String(state.favorites.length);
    $('sq-search-clear').hidden = !state.query;
    document.querySelectorAll('#rail-list-tabs button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.ltab === state.railTab)));
    document.querySelectorAll('#rail-kind-filter button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.kind === state.railKind)));

    const q = state.query.trim().toUpperCase();
    let list = q
      ? SECURITIES.filter(s => s.sid.toUpperCase().includes(q) || s.name.toUpperCase().includes(q) || (s.pinyin && s.pinyin.toUpperCase().includes(q)) || (s.tracking && s.tracking.toUpperCase().includes(q)))
      : state.railTab === 'favorites' ? state.favorites.map(id => SEC_MAP.get(id)).filter(Boolean)
      : state.railTab === 'recent' ? state.recent.map(id => SEC_MAP.get(id)).filter(Boolean)
      : [...SECURITIES];
    if (state.railKind !== 'all') list = list.filter(s => s.kind === state.railKind);

    $('rail-list-caption').textContent = q ? `匹配 ${list.length}` : ({ favorites: '自选标的', recent: '最近浏览', catalog: '沪深目录' }[state.railTab]);
    const host = $('rail-list');
    host.innerHTML = !list.length
      ? `<div class="sq-rail-empty">${q ? '未找到匹配标的' : '暂无标的'}</div>`
      : list.map(s => {
        const quote = latestQuote(s), fav = state.favorites.includes(s.sid), selected = s.sid === state.selectedSid;
        return `<div class="sq-rail-entry${selected ? ' selected' : ''}" role="option" aria-selected="${selected}">
          <button type="button" class="sq-rail-row" data-select-sid="${s.sid}">
            <div class="sq-rail-line1">
              <span class="sq-rail-name" title="${esc(s.name)}"><i class="sq-cache-dot${s.cached ? '' : ' off'}"></i><span>${esc(s.shortName || s.name)}</span></span>
              <span class="sq-rail-price numeric">${s.cached ? fmtNum(quote.close, s.kind === 'etf' ? 3 : 2) : '—'}</span>
            </div>
            <div class="sq-rail-line2 numeric">
              <span class="sq-rail-code">${s.code}<i class="sq-kind-tag${s.kind === 'etf' ? ' etf' : ''}">${s.kind === 'etf' ? 'E' : '股'}</i></span>
              ${s.cached ? `<span class="sq-rail-chg ${tone(quote.changePct)}">${fmtPct(quote.changePct, 2)}</span>` : `<span class="sq-rail-uncached">未下载</span>`}
            </div>
          </button>
          <button type="button" class="sq-rail-star" data-fav-sid="${s.sid}" aria-pressed="${fav}" title="${fav ? '取消自选' : '加入自选'}">${fav ? '★' : '☆'}</button>
        </div>`;
      }).join('');
    const cCount = list.filter(s => s.cached).length;
    $('rail-foot').innerHTML = `<span>● 已缓存 ${cCount}</span><span>○ 未下载 ${list.length - cCount}</span>`;
  }

  // ---------- 9. 顶部身份 + 超紧凑 6 格（个股）/ 5 格（ETF）行情带 ----------
  function renderIdentity(sec) {
    const retBar = $('return-bar');
    if (state.returnStack && state.returnStack.sid !== sec.sid) {
      retBar.hidden = false;
      $('return-btn').textContent = `← 返回 ${state.returnStack.name} (${state.returnStack.sid})`;
      $('return-context').textContent = state.returnStack.context;
    } else {
      retBar.hidden = true;
    }
    const fav = state.favorites.includes(sec.sid);

    if (sec.kind === 'stock') {
      const ds = STOCK_DATA.get(sec.sid);
      const validDaily = sec.cached ? ds.daily.filter(x => !x.suspended) : [];
      const last = validDaily.at(-1) || null;
      const anchors = state.anchorsBySid[sec.sid] || {};

      const trailingRet = n => {
        if (validDaily.length <= n) return null;
        const base = validDaily[validDaily.length - 1 - n].close;
        return base > 0 ? ((last.close - base) / base) * 100 : null;
      };
      const ret5 = last ? trailingRet(5) : null;
      const ret20 = last ? trailingRet(20) : null;
      const ret60 = last ? trailingRet(60) : null;
      const d60Start = validDaily.length > 60 ? validDaily[validDaily.length - 61].date : null;
      const hasExDiv60 = !!(d60Start && ds.dividends.some(dv => dv.exDate >= d60Start && dv.exDate <= last.date));

      const yrSlice = validDaily.slice(-250);
      const yrHigh = yrSlice.length ? Math.max(...yrSlice.map(x => x.high)) : null;
      const yrLow = yrSlice.length ? Math.min(...yrSlice.map(x => x.low)) : null;
      const yrPos = (last && finite(yrHigh) && finite(yrLow) && yrHigh > yrLow)
        ? Math.max(0, Math.min(100, ((last.close - yrLow) / (yrHigh - yrLow)) * 100)) : null;

      const anchorDelta = slot => {
        const d = anchors[slot]; if (!d || !last) return null;
        const b = ds.daily.find(x => x.date === d && !x.suspended);
        return b && b.close > 0 ? ((last.close - b.close) / b.close) * 100 : null;
      };
      const lowDelta = anchorDelta('low'), highDelta = anchorDelta('high');
      const hasAnyAnchor = !!(anchors.low || anchors.high);

      const posCellHtml = !last
        ? `<div class="sq-kpi-label"><span>锚点与价格水位</span></div>
           <div class="sq-kpi-main"><strong class="sq-kpi-val">—</strong></div>
           <div class="sq-kpi-sub">尚未下载本地行情</div>`
        : hasAnyAnchor
        ? `<div class="sq-kpi-label"><span>图上锚点</span><span>1年水位 ${finite(yrPos) ? yrPos.toFixed(0) + '%' : '—'}</span></div>
           <div class="sq-kpi-main">
             <span class="sq-anchor-pair">
               <span>起<b class="${tone(lowDelta)}">${finite(lowDelta) ? fmtPct(lowDelta, 1) : '—'}</b></span>
               <span>高<b class="${tone(highDelta)}">${finite(highDelta) ? fmtPct(highDelta, 1) : '—'}</b></span>
             </span>
           </div>
           <div class="sq-kpi-sub">1年高 <b>${fmtNum(yrHigh)}</b> · 低 <b>${fmtNum(yrLow)}</b></div>`
        : `<div class="sq-kpi-label"><span>近 1 年价格水位</span><span>未设锚点</span></div>
           <div class="sq-kpi-main">
             <div class="sq-pos-inline">
               <strong class="sq-kpi-val">${finite(yrPos) ? yrPos.toFixed(0) + '%' : '—'}</strong>
               <div class="sq-pos-track" title="当前收盘在近 1 年高低点中的位置">
                 <i class="sq-pos-fill" style="width:${yrPos ?? 0}%"></i>
                 <i class="sq-pos-dot" style="left:${yrPos ?? 0}%"></i>
               </div>
             </div>
           </div>
           <div class="sq-kpi-sub">1年高 <b>${fmtNum(yrHigh)}</b> · 低 <b>${fmtNum(yrLow)}</b></div>`;

      const fmtLotsShort = lots => !finite(lots) ? '—' : lots >= 1e4 ? `${(lots / 1e4).toFixed(1)}万手` : `${lots}手`;

      const boardTag = sec.code.startsWith('688') ? '科创板' : sec.code.startsWith('300') || sec.code.startsWith('301') ? '创业板' : sec.sid.endsWith('.SH') ? '沪市主板' : '深市主板';
      $('identity-card').innerHTML = `
        <div class="sq-id-head">
          <div class="sq-id-left">
            <h2>${esc(sec.name)}</h2>
            <span class="sq-id-code">${sec.sid}</span>
            <span class="sq-pill">${boardTag}</span>
            ${sec.hasPeers && sec.industry ? `<span class="sq-pill">${esc(sec.industry)}</span>` : ''}
            <button type="button" class="sq-fav-btn" id="detail-fav-btn" aria-pressed="${fav}">${fav ? '★ 已自选' : '☆ 加自选'}</button>
          </div>
          <div class="sq-id-right numeric">
            <span>上市 ${sec.listed || '—'}</span>
            ${last ? `<span>· 截至 <time>${last.date}</time> 收盘</span>` : ''}
          </div>
        </div>
        <div class="sq-kpi-strip numeric">
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>不复权收盘（元）</span><span>${last?.ampPct != null ? `振幅 ${last.ampPct.toFixed(1)}%` : '—'}</span></div>
            <div class="sq-kpi-main">
              <strong class="sq-kpi-val hero ${last ? tone(last.changePct) : ''}">${last ? fmtNum(last.close) : '—'}</strong>
              ${last ? `<span class="sq-kpi-delta ${tone(last.changePct)}">${fmtPct(last.changePct)}</span>` : ''}
            </div>
            <div class="sq-kpi-sub">${last ? `高 <b>${fmtNum(last.high)}</b> · 低 <b>${fmtNum(last.low)}</b>` : '尚未下载本地行情'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>总市值</span>${sec.capitalConfirm ? `<span class="sq-kpi-date-chip">事后确认</span>` : (last && finite(last.floatRatioPct) ? `<span>流通 ${last.floatRatioPct.toFixed(0)}%</span>` : '')}</div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${last ? fmtYi(last.marketCap) : '—'}</strong></div>
            <div class="sq-kpi-sub">${last ? (finite(last.floatCap) ? `流通 <b>${fmtYi(last.floatCap)}</b>` : '缺流通股本 · 留空') : '—'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>当日成交额</span><span>${last?.amtRatio20 ? `20日均 ${last.amtRatio20.toFixed(1)}x` : ''}</span></div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${last ? fmtYi(last.amountYuan) : '—'}</strong></div>
            <div class="sq-kpi-sub">${last ? `均 <b>${fmtYi(last.amtMa20, 1).replace(' ', '')}</b> · ${fmtLotsShort(last.volumeLots)}` : '—'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>流通换手率</span><span>${last?.turnoverRatio20 ? `20日均 ${last.turnoverRatio20.toFixed(1)}x` : ''}</span></div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${last && finite(last.turnoverPct) ? `${last.turnoverPct.toFixed(2)}%` : '—'}</strong></div>
            <div class="sq-kpi-sub">${last ? (finite(last.turnoverPct) ? `均 <b>${last.turnoverMa20?.toFixed(2) ?? '—'}%</b> · 5日 <b>${last.turnoverSum5?.toFixed(1) ?? '—'}%</b>` : '缺流通股本 · 留空') : '—'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>近 20 日涨跌</span>${hasExDiv60 ? `<span class="sq-kpi-date-chip" title="近 60 个交易日内包含除权除息日，当前按不复权收盘价计算">含除权</span>` : `<span>不复权</span>`}</div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val ${tone(ret20)}">${fmtPct(ret20)}</strong></div>
            <div class="sq-kpi-sub">${last ? `5日 <b class="${tone(ret5)}">${fmtPct(ret5, 1)}</b> · 60日 <b class="${tone(ret60)}">${fmtPct(ret60, 1)}</b>` : '—'}</div>
          </div>
          <div class="sq-kpi-cell">${posCellHtml}</div>
        </div>`;
    } else {
      const snap = sec.cached ? latestEtfSnapshot(sec) : null;
      const pRow = snap?.priceRow, nRow = snap?.navRow, fRow = snap?.flowRow, stag = snap?.staggered;
      const poolBadges = (sec.pools || []).map(p => `<a class="sq-pill accent sq-pill-link" href="fund-flows.html?view=single&sid=${encodeURIComponent(sec.sid)}">${esc(p)} ↗</a>`).join('');
      $('identity-card').innerHTML = `
        <div class="sq-id-head">
          <div class="sq-id-left">
            <h2>${esc(sec.name)}</h2>
            <span class="sq-id-code">${sec.sid}</span>
            <span class="sq-pill accent">沪深ETF</span>
            <span class="sq-pill">跟踪 ${esc(sec.tracking)}</span>
            ${poolBadges}
            <button type="button" class="sq-fav-btn" id="detail-fav-btn" aria-pressed="${fav}">${fav ? '★ 已自选' : '☆ 加自选'}</button>
          </div>
          <div class="sq-id-right numeric">
            <span>上市 ${sec.listed}</span>
            ${sec.cached ? (stag
              ? `<span class="sq-stagger-tag">盘后错峰：行情 ${shortDate(pRow.date)} · 净值/份额 ${shortDate(nRow.date)}</span>`
              : `<span>· 截至 <time>${pRow.date}</time> 收盘</span>`) : ''}
          </div>
        </div>
        <div class="sq-kpi-strip etf-5 numeric">
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>场内收盘（元）</span><span>${pRow ? shortDate(pRow.date) : '—'}</span></div>
            <div class="sq-kpi-main">
              <strong class="sq-kpi-val hero ${pRow ? tone(pRow.changePct) : ''}">${pRow ? fmtNum(pRow.close, 3) : '—'}</strong>
              ${pRow ? `<span class="sq-kpi-delta ${tone(pRow.changePct)}">${fmtPct(pRow.changePct)}</span>` : ''}
            </div>
            <div class="sq-kpi-sub">${pRow ? `量 <b>${fmtShares(pRow.volumeShares)}</b>` : '尚未下载本地数据'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>单位净值（元）</span>${stag ? `<span class="sq-kpi-date-chip">${shortDate(nRow.date)}</span>` : ''}</div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${nRow ? fmtNum(nRow.unitNav, 4) : '—'}</strong></div>
            <div class="sq-kpi-sub">累计净值 <b>${nRow ? fmtNum(nRow.cumNav, 4) : '—'}</b></div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>收盘折溢价率</span>${stag ? `<span class="sq-kpi-date-chip">${shortDate(nRow.date)}</span>` : ''}</div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val ${nRow ? tone(nRow.premiumPct) : ''}">${nRow ? fmtPct(nRow.premiumPct) : '—'}</strong></div>
            <div class="sq-kpi-sub">同日价净口径 · 人民币</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>当日成交额</span><span>${pRow?.amtRatio20 ? `20日均 ${pRow.amtRatio20.toFixed(1)}x` : ''}</span></div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${pRow ? fmtYi(pRow.amountYuan) : '—'}</strong></div>
            <div class="sq-kpi-sub">${pRow ? `收 ${fmtNum(pRow.close, 3)} 元` : '—'}</div>
          </div>
          <div class="sq-kpi-cell">
            <div class="sq-kpi-label"><span>规模估算（人民币）</span>${stag ? `<span class="sq-kpi-date-chip">${shortDate(nRow.date)}</span>` : ''}</div>
            <div class="sq-kpi-main"><strong class="sq-kpi-val">${nRow ? fmtYi(nRow.assetsYuan, 1) : '—'}</strong></div>
            <div class="sq-kpi-sub">${fRow ? `日终份额 <b>${fmtShares(fRow.shares)}</b>` : '—'}</div>
          </div>
        </div>`;
    }
    $('detail-fav-btn').addEventListener('click', () => toggleFavorite(sec.sid));
  }

  // ---------- 10. 未下载引导卡 ----------
  function renderUncached(sec) {
    const box = $('uncached-card');
    if (sec.cached) { box.hidden = true; $('detail-body').hidden = false; return; }
    box.hidden = false; $('detail-body').hidden = true;
    if (sec.kind === 'stock') {
      box.innerHTML = `
        <div class="sq-uncached-head">
          <div><h3>尚未下载「${esc(sec.name)}」本地研究资料</h3>
            <p>默认下载近 3 年不复权日线与股本，勾选补充资料后一并按缺口补齐；已齐区间零重复请求。</p></div>
          <button type="button" class="sq-primary-btn" id="uncached-dl-btn">一键下载数据</button>
        </div>
        <div class="sq-uncached-grid">
          <div class="sq-uncached-box"><label><input type="checkbox" checked disabled>不复权日线 + 股本变动（默认）</label><p>含四价、量额、停牌标记、总股本与流通 A 股。</p></div>
          <div class="sq-uncached-box"><label><input type="checkbox" data-uc-opt="finance"${state.stockDownloadOpts.finance ? ' checked' : ''}>财务四表与近年分红</label><p>支持单季拆分、同比趋势与按方案聚合分红。</p></div>
          <div class="sq-uncached-box"><label><input type="checkbox" data-uc-opt="business"${state.stockDownloadOpts.business ? ' checked' : ''}>经营分析（辅源 F10）</label><p>主业介绍与产品/行业/地区三维收入构成。</p></div>
          <div class="sq-uncached-box"><label><input type="checkbox" data-uc-opt="peers"${state.stockDownloadOpts.peers ? ' checked' : ''}>行业对比（辅源同花顺）</label><p>三级行业同行名单、六项对比指标与中位数。</p></div>
        </div>
        <div class="sq-uncached-foot">
          <span class="sq-meta">后台队列执行，下载期间可照常切换浏览其他标的。</span>
          <button type="button" class="outline-button" id="uncached-partial-demo">演示：辅源部分失败与重试</button>
        </div>`;
      box.querySelectorAll('input[data-uc-opt]').forEach(cb => cb.addEventListener('change', () => { state.stockDownloadOpts[cb.dataset.ucOpt] = cb.checked; renderHeader(); }));
      $('uncached-dl-btn').addEventListener('click', () => triggerSecurityUpdate(sec));
      $('uncached-partial-demo').addEventListener('click', () => runSimulatedJob({
        title: `下载 ${sec.name}`, allowPartial: true,
        items: [{ name: `${sec.name} · 日线与股本` }, { name: '财务四表与分红' }, { name: '经营分析（F10）' }],
        onComplete: () => { sec.cached = true; sec.hasFinance = true; }
      }));
    } else {
      box.innerHTML = `
        <div class="sq-uncached-head">
          <div><h3>尚未下载「${esc(sec.name)}」本地 ETF 资料</h3>
            <p>单只 ETF 下载与观察池完全解耦，与「大资金动向」共用同一份日值表，不重复存储。</p></div>
          <button type="button" class="sq-primary-btn" id="uncached-dl-btn">一键下载数据</button>
        </div>
        <div class="sq-uncached-grid">
          <div class="sq-uncached-box"><label><input type="checkbox" checked disabled>场内行情、日终份额与净值</label><p>自动计算折溢价率、规模估算与可比净申赎。</p></div>
          <div class="sq-uncached-box"><label><input type="checkbox" checked disabled>基金档案（jj/jjgk）</label><p>定期报告 PDF 在下载后按需点击「加载报告」。</p></div>
        </div>`;
      $('uncached-dl-btn').addEventListener('click', () => triggerSecurityUpdate(sec));
    }
  }

  // ---------- 11. 个股单页纵览研报流（4 大板块一页通读，零 Tab 隐藏） ----------
  function renderStockSinglePage(sec) {
    const anchors = [
      ['sec-overview', '走势概览'],
      ['sec-business', '经营分析'],
      ['sec-peers', '行业对比'],
      ['sec-finance', '财务趋势'],
      ['sec-val-div', '估值与股息']
    ];
    $('anchor-links').innerHTML = anchors.map(([id, lbl]) => `<a href="#${id}" data-target="${id}">${lbl}</a>`).join('');
    $('anchor-meta').textContent = '单页纵览 · 不复权 · 量(手)/额(元)';

    $('report-flow').innerHTML = `
      <section id="sec-overview" data-anchor-sec class="sq-card"></section>
      <div class="sq-two-col">
        <section id="sec-business" data-anchor-sec class="sq-card"></section>
        <section id="sec-peers" data-anchor-sec class="sq-card"></section>
      </div>
      <section id="sec-finance" data-anchor-sec class="sq-card"></section>
      <div id="sec-val-div" data-anchor-sec class="sq-two-col val-div">
        <section id="sec-valuation" class="sq-card"></section>
        <section id="sec-dividends" class="sq-card"></section>
      </div>`;

    bindAnchorClicks();
    setupScrollSpy(anchors);
    renderStockChartSection(sec);
    renderStockBusinessSection(sec);
    renderStockPeersSection(sec);
    renderStockFinanceSection(sec);
    renderStockValuationSection(sec);
    renderStockDividendsSection(sec);
  }

  function bindAnchorClicks() {
    $('anchor-links').querySelectorAll('a').forEach(a => {
      a.addEventListener('click', e => {
        e.preventDefault();
        const target = $(a.dataset.target);
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });
  }

  // 11.1 个股走势主图（无冗余标题行，直接单行工具栏 + 26px 锁日条 + 292px 双层同轴图）
  function renderStockChartSection(sec) {
    const ds = STOCK_DATA.get(sec.sid);
    const bars = aggregateBars(ds.daily, state.stockPeriod);
    const dates = bars.map(b => b.date);
    const skipSusp = bars.map(b => !!b.suspended);
    const closeMAs = computeMA(bars.map(b => b.close), MA_PERIODS, skipSusp);
    const midValues = state.stockSubLayer === 'turnover' ? bars.map(b => b.turnoverPct)
      : state.stockSubLayer === 'amount' ? bars.map(b => finite(b.amountYuan) ? b.amountYuan / 1e8 : null)
      : bars.map(b => finite(b.volumeLots) ? b.volumeLots / 1e4 : null);
    const midMAs = computeMA(midValues, state.stockSubLayer === 'turnover' ? [20] : MA_PERIODS, skipSusp);

    if (!state.stockVisible || state.stockVisible.end >= dates.length) {
      state.stockVisible = windowForDates(dates, state.stockRange, state.stockCustom);
    }
    const anchors = state.anchorsBySid[sec.sid] || { low: null, high: null };
    const anchorCount = [anchors.low, anchors.high].filter(Boolean).length;
    const lastValid = bars.findLast(b => !b.suspended);

    const anchorRow = (slot, title) => {
      const d = anchors[slot], b = d ? ds.daily.find(x => x.date === d && !x.suspended) : null;
      const pct = b && lastValid ? (lastValid.close - b.close) / b.close * 100 : null;
      return `<div class="anchor-pop-row">
        <div class="anchor-pop-top"><span class="anchor-pop-title"><i class="anchor-dot anchor-dot-${slot}"></i>${title}</span>
          <strong class="numeric">${!d ? '未设置' : b ? `收 ${fmtNum(b.close)} · <span class="${tone(pct)}">${fmtPct(pct, 1)}</span>` : '无收盘'}</strong></div>
        <div class="anchor-pop-controls">
          <input type="date" data-anchor-input="${slot}" min="${dates[0]}" max="${dates.at(-1)}" value="${d || ''}">
          <button type="button" class="anchor-pop-clear" data-anchor-clear="${slot}"${d ? '' : ' disabled'}>清除</button>
        </div></div>`;
    };

    const el = $('sec-overview');
    el.innerHTML = `
      <div class="sq-toolbar">
        <div class="sq-toolbar-left">
          <div class="segmented" id="sk-period-seg" role="group" aria-label="K线周期">
            <button type="button" data-p="day" aria-pressed="${state.stockPeriod === 'day'}">日K</button>
            <button type="button" data-p="week" aria-pressed="${state.stockPeriod === 'week'}">周K</button>
            <button type="button" data-p="month" aria-pressed="${state.stockPeriod === 'month'}">月K</button>
          </div>
          <div class="range-group" id="sk-range-grp" role="group" aria-label="区间">
            ${[['1', '1月'], ['3', '3月'], ['6', '6月'], ['12', '1年']].map(([k, l]) =>
              `<button type="button" data-r="${k}" aria-pressed="${state.stockRange === k}">${l}</button>`).join('')}
            <details class="tool-popover${state.stockRange === 'custom' || state.stockRange === 'all' ? ' has-active' : ''}" id="sk-range-pop">
              <summary>自选 ▾</summary>
              <form class="tool-popover-panel align-left" id="sk-range-form" novalidate>
                <div class="popover-head"><span>手动选择个股区间</span><button type="button" data-close-pop>收起</button></div>
                <div class="popover-date-row">
                  <input type="date" id="sk-r-start" min="${dates[0]}" max="${dates.at(-1)}" value="${dates[state.stockVisible.start]}">
                  <span>—</span>
                  <input type="date" id="sk-r-end" min="${dates[0]}" max="${dates.at(-1)}" value="${dates[state.stockVisible.end]}">
                </div>
                <div class="popover-actions"><button type="button" class="outline-button" id="sk-r-all">全部历史</button><button type="submit" class="popover-primary-btn">应用区间</button></div>
              </form>
            </details>
          </div>
        </div>
        <div class="sq-toolbar-right">
          <select class="cockpit-select" id="sk-sub-select" aria-label="副图指标">
            <option value="turnover"${state.stockSubLayer === 'turnover' ? ' selected' : ''}>流通换手率</option>
            <option value="amount"${state.stockSubLayer === 'amount' ? ' selected' : ''}>成交额（亿）</option>
            <option value="volume"${state.stockSubLayer === 'volume' ? ' selected' : ''}>成交量（万手）</option>
          </select>
          <details class="tool-popover${anchorCount ? ' has-active' : ''}" id="sk-anchor-pop">
            <summary>${anchorCount ? `锚点 (${anchorCount}) ▾` : '锚点 ▾'}</summary>
            <div class="tool-popover-panel">
              <div class="popover-head"><span>个股基准锚点（单股独立）</span><button type="button" data-close-pop>收起</button></div>
              ${anchorRow('low', '起点（低点）')}${anchorRow('high', '高点（顶点）')}
              <p class="popover-hint">按不复权收盘价计算涨跌幅；也可单击 K 线锁日后一键设为起点/高点。</p>
            </div>
          </details>
          <details class="tool-popover" id="sk-ma-pop">
            <summary>均线设置 ▾</summary>
            <div class="tool-popover-panel wide">
              <div class="popover-head"><span>勾选要显示的均线</span><button type="button" data-close-pop>收起</button></div>
              <div class="sq-ma-groups">
                <div class="sq-ma-group"><fieldset><legend>价格均线</legend><div class="sq-ma-grid">
                  ${MA_PERIODS.map(n => `<label class="ma-${n}"><input type="checkbox" data-pma="${n}"${state.stockPriceMa.includes(n) ? ' checked' : ''}><i aria-hidden="true"></i>MA${n}</label>`).join('')}
                </div></fieldset></div>
                <div class="sq-ma-group"><fieldset><legend>${state.stockSubLayer === 'turnover' ? '换手参考线' : state.stockSubLayer === 'amount' ? '成交额均线' : '成交量均线'}</legend>
                  ${state.stockSubLayer === 'turnover'
                    ? `<div class="sq-ma-grid"><label class="ma-20"><input type="checkbox" id="sk-turn-ma20"${state.stockShowTurnMa20 ? ' checked' : ''}><i aria-hidden="true"></i>20日均换手</label></div>`
                    : `<div class="sq-ma-grid">${MA_PERIODS.map(n => `<label class="ma-${n}"><input type="checkbox" data-mma="${n}"${state.stockMidMa.includes(n) ? ' checked' : ''}><i aria-hidden="true"></i>MA${n}</label>`).join('')}</div>`}
                </fieldset></div>
              </div>
            </div>
          </details>
        </div>
      </div>

      <div class="sq-pin-bar" id="sk-pin-bar" data-pinned="${!!state.stockPinned}" role="status">
        <div class="sq-pin-info numeric" id="sk-pin-info"></div>
        <div class="sq-pin-actions">
          <span class="pin-idle-hint">单击 K 线锁定交易日</span>
          <button type="button" class="pin-btn pin-only" id="sk-pin-low">设为起点</button>
          <button type="button" class="pin-btn pin-only" id="sk-pin-high">设为高点</button>
          <button type="button" class="pin-btn-ghost pin-only" id="sk-pin-unlock">解锁 (Esc)</button>
        </div>
      </div>
      <div class="sq-ma-strip numeric" id="sk-ma-strip"></div>
      <div class="sq-chart-host" id="sk-main-chart" role="img" aria-label="个股不复权K线与副图"></div>
      <div class="sq-chart-foot">
        <span>单击锁定并同步下方估值日 · ← → 微调 · 触控板双指捏合/左右滑或底部滑条调区间</span>
        <span class="numeric" id="sk-win-span">窗口：${dates[state.stockVisible.start]} 至 ${dates[state.stockVisible.end]}</span>
      </div>`;

    const updateReadout = idx => {
      const i = finite(idx) && bars[idx] ? idx : state.stockVisible.end;
      const b = bars[i]; if (!b) return;
      const pinned = !!state.stockPinned;
      $('sk-pin-bar').dataset.pinned = String(pinned);
      $('sk-pin-info').innerHTML = b.suspended
        ? `${pinned ? `<span class="pin-tag">● 已锁定 ${b.date}</span>` : `<strong>${b.date}</strong>`}<span class="sq-pill warn">当日停牌</span><span class="muted">不造 K 线、不计入均线与市值</span>`
        : `${pinned ? `<span class="pin-tag">● 已锁定 ${b.date}</span>` : `<strong>${b.date}</strong>`}
           <span>开 <b>${fmtNum(b.open)}</b> 高 <b>${fmtNum(b.high)}</b> 低 <b>${fmtNum(b.low)}</b> 收 <b class="${tone(b.changePct)}">${fmtNum(b.close)}</b> <b class="${tone(b.changePct)}">${fmtPct(b.changePct)}</b></span>
           <span>额 <b>${fmtYi(b.amountYuan)}</b></span>
           ${finite(b.turnoverPct) ? `<span>换手 <b>${b.turnoverPct.toFixed(2)}%</b></span>` : ''}`;
      const pMa = state.stockPriceMa.map(n => `<span class="ma-value ma-${n}">MA${n} ${finite(closeMAs[n][i]) ? fmtNum(closeMAs[n][i]) : '—'}</span>`).join('');
      const mMa = state.stockSubLayer === 'turnover'
        ? (sec.tradableShares ? `<b>换手</b><span class="ma-value ma-20">20日均 ${finite(midMAs[20][i]) ? midMAs[20][i].toFixed(2) + '%' : '—'}</span>` : `<span class="muted">缺流通股本依据 · 换手留空</span>`)
        : `<b>${state.stockSubLayer === 'amount' ? '成交额(亿)' : '成交量(万手)'}</b>` + state.stockMidMa.map(n => `<span class="ma-value ma-${n}">MA${n} ${finite(midMAs[n][i]) ? fmtNum(midMAs[n][i]) : '—'}</span>`).join('');
      $('sk-ma-strip').innerHTML = `<span class="ma-values">${pMa}</span><span class="ma-values">${mMa}</span>`;
    };

    const host = $('sk-main-chart');
    const inst = echarts.init(host, null, { renderer: 'canvas' });
    const upC = css('up'), downC = css('down'), lineC = css('line'), mutedC = css('muted'), accentC = css('accent'), ma5C = css('ma5');
    const markLines = [];
    if (state.stockPinned && dates.includes(state.stockPinned)) markLines.push({ xAxis: state.stockPinned, lineStyle: { color: accentC, width: 1.2 }, label: { show: false } });
    if (anchors.low) {
      const ab = ds.daily.find(x => x.date === anchors.low && !x.suspended);
      if (ab) markLines.push({ yAxis: ab.close, lineStyle: { color: accentC, width: 1, type: 'dashed' }, label: { show: true, position: 'insideStartTop', formatter: `起点 ${ab.close.toFixed(2)}`, color: accentC, fontSize: 10, backgroundColor: css('surface'), padding: [1, 4], borderRadius: 2 } });
    }
    if (anchors.high) {
      const ab = ds.daily.find(x => x.date === anchors.high && !x.suspended);
      if (ab) markLines.push({ yAxis: ab.close, lineStyle: { color: ma5C, width: 1, type: 'dashed' }, label: { show: true, position: 'insideEndTop', formatter: `高点 ${ab.close.toFixed(2)}`, color: ma5C, fontSize: 10, backgroundColor: css('surface'), padding: [1, 4], borderRadius: 2 } });
    }

    const subSeries = [{
      type: 'bar', xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 8,
      data: bars.map((b, idx) => finite(midValues[idx]) ? { value: Number(midValues[idx].toFixed(2)), itemStyle: { color: b.close >= b.open ? upC : downC, opacity: 0.62 } } : null)
    }];
    if (state.stockSubLayer === 'turnover' && state.stockShowTurnMa20 && sec.tradableShares) {
      subSeries.push({ type: 'line', xAxisIndex: 1, yAxisIndex: 1, showSymbol: false, lineStyle: { width: 1.3, type: 'dashed', color: css('ma20') }, data: midMAs[20].map(v => finite(v) ? Number(v.toFixed(2)) : null) });
    } else if (state.stockSubLayer !== 'turnover') {
      state.stockMidMa.forEach(n => subSeries.push({ type: 'line', xAxisIndex: 1, yAxisIndex: 1, showSymbol: false, lineStyle: { width: 1.2, color: css('ma' + n) }, data: midMAs[n].map(v => finite(v) ? Number(v.toFixed(2)) : null) }));
    }

    inst.setOption({
      animation: false,
      axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: mutedC, type: 'dashed', width: 1 } },
      tooltip: { trigger: 'axis', showContent: false },
      grid: [{ top: 10, left: 46, right: 26, height: '54%' }, { top: '69%', left: 46, right: 26, height: '18%' }],
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
        { type: 'category', data: dates, gridIndex: 1, axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } }
      ],
      yAxis: [
        { type: 'value', scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: mutedC, fontSize: 11 }, splitLine: { lineStyle: { color: lineC } } },
        { type: 'value', scale: true, gridIndex: 1, splitNumber: 2, axisLabel: { color: mutedC, fontSize: 11, formatter: v => state.stockSubLayer === 'turnover' ? `${v}%` : v }, splitLine: { lineStyle: { color: lineC, type: 'dashed' } } }
      ],
      dataZoom: [{
        type: 'slider', xAxisIndex: [0, 1], bottom: 3, height: 18,
        startValue: state.stockVisible.start, endValue: state.stockVisible.end,
        brushSelect: false, borderColor: lineC, fillerColor: css('accent-soft'),
        handleStyle: { color: accentC, borderColor: accentC }, textStyle: { color: mutedC, fontSize: 10 }
      }],
      series: [
        { id: 'candles', type: 'candlestick', xAxisIndex: 0, yAxisIndex: 0, itemStyle: { color: upC, color0: downC, borderColor: upC, borderColor0: downC }, markLine: { silent: true, symbol: 'none', data: markLines }, data: bars.map(b => b.suspended ? ['-', '-', '-', '-'] : [b.open, b.close, b.low, b.high]) },
        ...state.stockPriceMa.map(n => ({ type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.2, color: css('ma' + n) }, data: closeMAs[n].map(v => finite(v) ? Number(v.toFixed(2)) : null) })),
        ...subSeries
      ]
    });

    const idxAt = (x, y) => [0, 1].some(g => inst.containPixel({ gridIndex: g }, [x, y])) ? inst.convertFromPixel({ xAxisIndex: 0 }, x) : -1;
    inst.getZr().on('mousemove', e => { if (!state.stockPinned) { const idx = idxAt(e.offsetX, e.offsetY); if (idx >= 0 && idx < dates.length) updateReadout(idx); } });
    inst.on('globalout', () => { if (!state.stockPinned) updateReadout(state.stockVisible.end); });
    inst.getZr().on('click', e => {
      const idx = idxAt(e.offsetX, e.offsetY);
      if (idx >= 0 && dates[idx]) {
        state.stockPinned = state.stockPinned === dates[idx] ? null : dates[idx];
        renderStockChartSection(sec);
        renderStockValuationSection(sec);
      }
    });
    inst.on('datazoom', () => {
      const dz = inst.getOption().dataZoom[0];
      const s = finite(dz.startValue) ? dz.startValue : Math.round((dz.start / 100) * (dates.length - 1));
      const e = finite(dz.endValue) ? dz.endValue : Math.round((dz.end / 100) * (dates.length - 1));
      state.stockVisible = { start: Math.max(0, s), end: Math.min(dates.length - 1, e) };
      state.stockRange = 'custom';
      $('sk-win-span').textContent = `窗口：${dates[state.stockVisible.start]} 至 ${dates[state.stockVisible.end]}`;
      if (!state.stockPinned) updateReadout(state.stockVisible.end);
    });

    const unbindWheel = bindChartWheel(host, inst, () => dates);
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    registerChart('stock-main', { inst, ro, cleanup: unbindWheel });
    updateReadout(state.stockPinned ? dates.indexOf(state.stockPinned) : state.stockVisible.end);

    $('sk-period-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.stockPeriod = b.dataset.p; state.stockPinned = null; state.stockVisible = null; renderStockChartSection(sec); }));
    $('sk-range-grp').querySelectorAll('button[data-r]').forEach(b => b.addEventListener('click', () => { state.stockRange = b.dataset.r; state.stockVisible = windowForDates(dates, state.stockRange, null); renderStockChartSection(sec); }));
    $('sk-r-all').addEventListener('click', () => { state.stockRange = 'all'; state.stockVisible = { start: 0, end: dates.length - 1 }; renderStockChartSection(sec); });
    $('sk-range-form').addEventListener('submit', e => {
      e.preventDefault();
      const s = $('sk-r-start').value, end = $('sk-r-end').value;
      if (!s || !end || s > end) { toast('起始日期不能晚于结束日期'); return; }
      state.stockRange = 'custom'; state.stockCustom = { start: s, end }; state.stockVisible = windowForDates(dates, 'custom', state.stockCustom); renderStockChartSection(sec);
    });
    $('sk-sub-select').addEventListener('change', e => { state.stockSubLayer = e.target.value; renderStockChartSection(sec); });
    el.querySelectorAll('input[data-pma]').forEach(cb => cb.addEventListener('change', () => { const n = Number(cb.dataset.pma); state.stockPriceMa = cb.checked ? [...state.stockPriceMa, n].sort((a, b) => a - b) : state.stockPriceMa.filter(x => x !== n); renderStockChartSection(sec); }));
    el.querySelectorAll('input[data-mma]').forEach(cb => cb.addEventListener('change', () => { const n = Number(cb.dataset.mma); state.stockMidMa = cb.checked ? [...state.stockMidMa, n].sort((a, b) => a - b) : state.stockMidMa.filter(x => x !== n); renderStockChartSection(sec); }));
    $('sk-turn-ma20')?.addEventListener('change', e => { state.stockShowTurnMa20 = e.target.checked; renderStockChartSection(sec); });
    el.querySelectorAll('input[data-anchor-input]').forEach(inp => inp.addEventListener('change', () => { state.anchorsBySid[sec.sid][inp.dataset.anchorInput] = inp.value || null; renderIdentity(sec); renderStockChartSection(sec); }));
    el.querySelectorAll('button[data-anchor-clear]').forEach(btn => btn.addEventListener('click', () => { state.anchorsBySid[sec.sid][btn.dataset.anchorClear] = null; renderIdentity(sec); renderStockChartSection(sec); }));
    $('sk-pin-low').addEventListener('click', () => { if (!state.stockPinned) return; state.anchorsBySid[sec.sid].low = state.stockPinned; toast(`已设 ${state.stockPinned} 为起点`); renderIdentity(sec); renderStockChartSection(sec); });
    $('sk-pin-high').addEventListener('click', () => { if (!state.stockPinned) return; state.anchorsBySid[sec.sid].high = state.stockPinned; toast(`已设 ${state.stockPinned} 为高点`); renderIdentity(sec); renderStockChartSection(sec); });
    $('sk-pin-unlock').addEventListener('click', () => { state.stockPinned = null; renderStockChartSection(sec); renderStockValuationSection(sec); });
    el.querySelectorAll('[data-close-pop]').forEach(b => b.addEventListener('click', () => { b.closest('details').open = false; }));
  }

  // 11.2 经营分析（左卡：紧凑 2 行简介 + 合并单行营收构成栏）
  function renderStockBusinessSection(sec) {
    const el = $('sec-business');
    if (!sec.hasBusiness) {
      el.innerHTML = `<div class="sq-card-head"><h3>经营分析</h3><span class="sq-meta">辅源 F10</span></div>
        <div class="sq-empty-inline"><strong>尚未获取经营分析</strong><span>缺失不影响日线与估值，可随时按需补充</span>
        <button type="button" class="outline-button" id="fetch-biz-btn" style="min-height:25px;font-size:11px;margin-top:4px;">按需获取经营分析</button></div>`;
      $('fetch-biz-btn').addEventListener('click', () => runSimulatedJob({ title: `经营分析 · ${sec.name}`, items: [{ name: 'F10 三维收入构成' }], onComplete: () => { sec.hasBusiness = true; } }));
      return;
    }
    const ds = STOCK_DATA.get(sec.sid);
    const periods = Object.keys(ds.business).sort().reverse();
    const curKey = ds.business[state.bizPeriod] ? state.bizPeriod : periods[0];
    state.bizPeriod = curKey;
    const grp = ds.business[curKey];
    const rows = grp[state.bizDim] || [];
    const total = rows.reduce((a, b) => a + b.income, 0);
    const palette = [css('accent'), css('ma20'), css('ma5'), css('bar')];

    el.innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left"><h3>经营分析</h3><span class="sq-meta">F10</span></div>
        <select class="cockpit-select" id="biz-period-sel" aria-label="经营分析报告期" style="height:25px;min-height:25px;font-size:12px;">
          ${periods.map(p => `<option value="${p}"${p === curKey ? ' selected' : ''}>${ds.business[p].label}</option>`).join('')}
        </select>
      </div>
      <p class="sq-prose" title="${esc(sec.intro)}">${esc(sec.intro)}</p>
      <div class="sq-biz-bar" style="margin-top:9px;">
        <span class="sq-meta numeric">收入构成 · <strong>${fmtYi(total)}</strong></span>
        <div class="segmented" id="biz-dim-seg" role="group" aria-label="收入维度">
          <button type="button" data-dim="product" aria-pressed="${state.bizDim === 'product'}">产品</button>
          <button type="button" data-dim="industry" aria-pressed="${state.bizDim === 'industry'}">行业</button>
          <button type="button" data-dim="region" aria-pressed="${state.bizDim === 'region'}">地区</button>
        </div>
      </div>
      <div class="sq-stack-bar">${rows.map((r, i) => `<span style="width:${r.ratio}%;background:${palette[i % palette.length]}" title="${esc(r.name)} ${r.ratio}%"></span>`).join('')}</div>
      <div class="sq-comp-rows numeric">
        ${rows.map((r, i) => `<div class="sq-comp-row">
          <div class="sq-comp-name"><i class="sq-comp-dot" style="background:${palette[i % palette.length]}"></i><span title="${esc(r.name)}">${esc(r.name)}</span></div>
          <div class="sq-bar-track"><i style="width:${r.ratio}%;background:${palette[i % palette.length]}"></i></div>
          <span class="sq-comp-amt">${fmtYi(r.income)}</span>
          <span class="sq-comp-pct">${r.ratio.toFixed(1)}%</span>
        </div>`).join('')}
      </div>`;

    $('biz-period-sel').addEventListener('change', e => { state.bizPeriod = e.target.value; renderStockBusinessSection(sec); });
    $('biz-dim-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.bizDim = b.dataset.dim; renderStockBusinessSection(sec); }));
  }

  // 11.3 行业对比（右卡：单行 6 指标胶囊 + 行业中位 + 直接展示前 5 家）
  function renderStockPeersSection(sec) {
    const el = $('sec-peers');
    if (!sec.hasPeers) {
      el.innerHTML = `<div class="sq-card-head"><h3>行业对比</h3><span class="sq-meta">同花顺辅源</span></div>
        <div class="sq-empty-inline"><strong>尚未获取行业对比</strong><span>不以本地个股值顶替缺失批次，可随时按需获取</span>
        <button type="button" class="outline-button" id="fetch-peer-btn" style="min-height:25px;font-size:11px;margin-top:4px;">按需获取行业对比</button></div>`;
      $('fetch-peer-btn').addEventListener('click', () => runSimulatedJob({ title: `行业对比 · ${sec.name}`, items: [{ name: '同花顺三级行业同行快照' }], onComplete: () => { sec.hasPeers = true; } }));
      return;
    }
    const ds = STOCK_DATA.get(sec.sid);
    const metrics = [
      ['market_value', '总市值', 'yi', false, '行情日'],
      ['operating_income_total', '营收', 'yi', false, '报告期'],
      ['parent_holder_net_profit', '归母', 'yi', true, '报告期'],
      ['change_rate_5_days', '5日涨跌', 'pct', true, '行情日'],
      ['index_weighted_avg_roe', '净资产收益率', 'pct', true, '报告期'],
      ['pe_ttm', 'PE', 'x', false, '行情日']
    ];
    const [key, , fmt, signed, dateKind] = metrics.find(m => m[0] === state.peerMetric) || metrics[0];
    const sortedAll = [...ds.peerList].sort((a, b) => (b[key] ?? -1e18) - (a[key] ?? -1e18));
    const vals = sortedAll.map(r => r[key]).filter(finite).sort((a, b) => a - b);
    const median = vals.length ? vals[Math.floor(vals.length / 2)] : null;
    const maxAbs = Math.max(...vals.map(Math.abs), 1);

    let shown = state.peerShowAll ? sortedAll : sortedAll.slice(0, 5);
    if (!state.peerShowAll && !shown.some(r => r.current)) {
      const curRow = sortedAll.find(r => r.current);
      if (curRow) shown = [...sortedAll.slice(0, 4), curRow];
    }
    const fmtVal = v => !finite(v) ? '—' : fmt === 'yi' ? fmtYi(v) : fmt === 'pct' ? fmtPct(v, 2, signed && key === 'change_rate_5_days') : `${v.toFixed(1)}x`;
    const barHtml = v => {
      if (!finite(v)) return `<div class="sq-peer-track"></div>`;
      if (signed) {
        const w = Math.min(50, Math.abs(v) / maxAbs * 50);
        return `<div class="sq-peer-track signed"><i class="sq-peer-fill ${v >= 0 ? 'up' : 'down'}" style="${v >= 0 ? 'left:50%' : 'right:50%'};width:${w}%"></i></div>`;
      }
      return `<div class="sq-peer-track"><i class="sq-peer-fill" style="left:0;width:${Math.max(2, Math.min(100, v / maxAbs * 100))}%"></i></div>`;
    };

    el.innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left"><h3>行业对比</h3><span class="sq-meta">${esc(sec.industry)} · ${sortedAll.length}家</span></div>
        <div class="sq-card-head-right">
          <span class="sq-meta numeric">${dateKind} ${dateKind === '行情日' ? shortDate(ds.peerAsOf) : '26Q3'}</span>
          <button type="button" class="sq-link-btn" id="peer-toggle-all" style="font-size:12px;">${state.peerShowAll ? '收起' : `全部${sortedAll.length}家`}</button>
        </div>
      </div>
      <div class="sq-peer-tabs" id="peer-metric-tabs">
        ${metrics.map(([k, l]) => `<button type="button" data-pm="${k}" aria-pressed="${k === key}">${l}</button>`).join('')}
      </div>
      <div class="sq-peer-list numeric">
        <div class="sq-peer-row median">
          <span class="sq-peer-rank">中位</span>
          <span class="sq-peer-name"><strong>行业中位数</strong></span>
          ${barHtml(median)}<span class="sq-peer-val">${fmtVal(median)}</span><span></span>
        </div>
        ${shown.map(r => {
          const rank = sortedAll.indexOf(r) + 1;
          const canJump = r.sid && !r.current && SEC_MAP.has(r.sid);
          return `<div class="sq-peer-row${r.current ? ' current' : ''}${canJump ? ' clickable' : ''}" ${canJump ? `data-jump-sid="${r.sid}"` : ''}>
            <span class="sq-peer-rank">#${rank}</span>
            <span class="sq-peer-name" title="${esc(r.name)}"><strong>${esc(r.name)}</strong>${r.current ? '' : `<small>${r.sid ? r.sid.slice(0, 6) : ''}</small>`}</span>
            ${barHtml(r[key])}
            <span class="sq-peer-val ${signed && finite(r[key]) ? tone(r[key]) : ''}">${fmtVal(r[key])}</span>
            <span class="sq-peer-jump">${canJump ? '查看→' : ''}</span>
          </div>`;
        }).join('')}
      </div>`;

    $('peer-metric-tabs').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.peerMetric = b.dataset.pm; renderStockPeersSection(sec); }));
    $('peer-toggle-all').addEventListener('click', () => { state.peerShowAll = !state.peerShowAll; renderStockPeersSection(sec); });
    el.querySelectorAll('[data-jump-sid]').forEach(row => row.addEventListener('click', () => jumpToSecurity(row.dataset.jumpSid, { sid: sec.sid, name: sec.name, context: `行业对比 · ${sec.industry}` })));
  }

  // 11.4 财务趋势（单行头部 + 紧缩 2×4 指标卡 + 222px 等高柱线复合图 + 折叠明细）
  function renderStockFinanceSection(sec) {
    const el = $('sec-finance');
    if (!sec.hasFinance) {
      el.innerHTML = `<div class="sq-card-head"><h3>财务趋势</h3></div>
        <div class="sq-empty-inline"><strong>尚未下载财务四表</strong>
        <button type="button" class="outline-button" id="fetch-fin-btn" style="min-height:25px;font-size:11px;">按需下载财务资料</button></div>`;
      $('fetch-fin-btn').addEventListener('click', () => runSimulatedJob({ title: `财务四表 · ${sec.name}`, items: [{ name: '麦蕊财务四表与分红' }], onComplete: () => { sec.hasFinance = true; } }));
      return;
    }
    const ds = STOCK_DATA.get(sec.sid);
    const list = state.finAnnualOnly ? ds.trends.filter(t => t.isAnnual || t.isLatest) : ds.trends;
    const current = list.find(t => t.period === state.finPeriod) || list.at(-1);
    state.finPeriod = current.period;
    const bag = current[state.finMode];
    const defs = [
      ['revenue', '营业总收入', true], ['parent', '归母净利润', true],
      ['adjusted', '扣非归母净利润', true], ['roe', '净资产收益率', false],
      ['eps', '每股收益', false], ['cash_per_share', '每股经营现金流', false],
      ['gross_margin', '毛利率', false], ['net_margin', '净利率', false]
    ];
    const activeDef = defs.find(d => d[0] === state.finMetric) || defs[0];

    el.innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left">
          <h3>财务趋势</h3>
          <div class="segmented" id="fin-mode-seg" role="group" aria-label="财务口径">
            <button type="button" data-fm="cum" aria-pressed="${state.finMode === 'cum'}" style="min-height:24px;padding:0 9px;font-size:12px;">累计</button>
            <button type="button" data-fm="qtr" aria-pressed="${state.finMode === 'qtr'}" style="min-height:24px;padding:0 9px;font-size:12px;">单季</button>
          </div>
          <label class="sq-check-label"><input type="checkbox" id="fin-annual-cb"${state.finAnnualOnly ? ' checked' : ''}>仅年度与最新</label>
          <select class="cockpit-select" id="fin-period-sel" aria-label="财务报告期" style="height:26px;min-height:26px;font-size:12px;">
            ${[...list].reverse().map(t => `<option value="${t.period}"${t.period === current.period ? ' selected' : ''}>${t.label}${t.isLatest ? '（最新）' : ''}</option>`).join('')}
          </select>
        </div>
        <div class="sq-card-head-right sq-meta numeric">
          <span>披露 ${current.publishedAt}</span>
          <button type="button" class="sq-link-btn" id="fin-doc-demo">披露原文 ↗</button>
        </div>
      </div>

      <div class="sq-fin-grid">
        <div class="sq-fin-cards numeric" id="fin-cards">
          ${defs.map(([k, label, isAmt]) => {
            const m = bag[k];
            const valStr = !finite(m.v) ? '—' : isAmt ? fmtYi(m.v) : `${fmtNum(m.v)}<small>${m.unit}</small>`;
            const yoyStr = finite(m.yoy)
              ? `<span class="sq-fin-card-yoy ${tone(m.yoy)}">同比 ${signPrefix(m.yoy)}${m.yoy.toFixed(2)}${m.yoyUnit === '百分点' ? ' pct' : '%'}</span>`
              : `<span class="sq-fin-card-yoy">${esc(m.reason || m.yoyReason || '同比 —')}</span>`;
            return `<button type="button" class="sq-fin-card" data-fmetric="${k}" aria-pressed="${state.finMetric === k}">
              <span class="sq-fin-card-name"><span>${label}</span>${m.reason ? `<span>${m.reason === '银行业不适用' ? '不适用' : '留空'}</span>` : ''}</span>
              <strong class="sq-fin-card-val">${valStr}</strong>${yoyStr}</button>`;
          }).join('')}
        </div>

        <div class="sq-fin-chart-box">
          <div class="sq-card-head" style="margin-bottom:0;">
            <strong style="font-size:var(--text-sm);">${activeDef[1]}（${state.finMode === 'cum' ? '累计' : '单季'}）</strong>
            <span class="sq-meta" style="font-size:11.5px;">柱：本期值 · 线：同比 · 点击柱切报告期</span>
          </div>
          <div class="sq-fin-chart" id="fin-combo-chart"></div>
        </div>
      </div>

      <details class="sq-fold">
        <summary><span class="sq-fold-left"><span class="sq-caret">▶</span>展开多期财务明细表</span><span class="sq-meta numeric">共 ${list.length} 期 · 单位：亿元 / % / 元/股</span></summary>
        <div class="sq-fold-body"><div class="sq-table-wrap"><table class="sq-table numeric">
          <thead><tr><th>报告期</th>${defs.map(([, l]) => `<th>${l}</th>`).join('')}</tr></thead>
          <tbody>${[...list].reverse().map(t => `<tr class="${t.period === current.period ? 'selected' : ''}"><td><strong>${t.label}</strong></td>
            ${defs.map(([k, , isAmt]) => `<td>${finite(t[state.finMode][k].v) ? (isAmt ? (t[state.finMode][k].v / 1e8).toFixed(2) : t[state.finMode][k].v.toFixed(2)) : '—'}</td>`).join('')}</tr>`).join('')}</tbody>
        </table></div></div>
      </details>`;

    const host = $('fin-combo-chart');
    const inst = echarts.init(host, null, { renderer: 'canvas' });
    const isAmt = activeDef[2];
    inst.setOption({
      animation: false, tooltip: { trigger: 'axis', confine: true },
      grid: { top: 32, right: 44, bottom: 24, left: 48 },
      xAxis: { type: 'category', data: list.map(t => t.label), axisLabel: { color: css('muted'), fontSize: 11 }, axisLine: { lineStyle: { color: css('line') } } },
      yAxis: [
        { type: 'value', name: isAmt ? '亿元' : bag[state.finMetric].unit, nameGap: 10, nameTextStyle: { color: css('muted'), fontSize: 11 }, axisLabel: { color: css('muted'), fontSize: 11 }, splitLine: { lineStyle: { color: css('line') } } },
        { type: 'value', name: bag[state.finMetric].yoyUnit === '百分点' ? 'pct' : '同比%', nameGap: 10, nameTextStyle: { color: css('muted'), fontSize: 11 }, axisLabel: { color: css('muted'), fontSize: 11 }, splitLine: { show: false } }
      ],
      series: [
        { name: activeDef[1], type: 'bar', barMaxWidth: 24, yAxisIndex: 0, data: list.map(t => finite(t[state.finMode][state.finMetric].v) ? { value: Number((isAmt ? t[state.finMode][state.finMetric].v / 1e8 : t[state.finMode][state.finMetric].v).toFixed(2)), itemStyle: { color: t.period === current.period ? css('accent') : css('accent-line'), borderRadius: [2, 2, 0, 0] } } : null) },
        { name: '同比', type: 'line', yAxisIndex: 1, symbol: 'circle', symbolSize: 4, lineStyle: { width: 1.6, color: css('ma5') }, itemStyle: { color: css('ma5') }, data: list.map(t => finite(t[state.finMode][state.finMetric].yoy) ? Number(t[state.finMode][state.finMetric].yoy.toFixed(2)) : null) }
      ]
    });
    inst.on('click', p => { const t = list[p.dataIndex]; if (t) { state.finPeriod = t.period; renderStockFinanceSection(sec); } });
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    registerChart('stock-fin', { inst, ro });

    $('fin-mode-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.finMode = b.dataset.fm; renderStockFinanceSection(sec); }));
    $('fin-annual-cb').addEventListener('change', e => { state.finAnnualOnly = e.target.checked; renderStockFinanceSection(sec); });
    $('fin-period-sel').addEventListener('change', e => { state.finPeriod = e.target.value; renderStockFinanceSection(sec); });
    $('fin-cards').querySelectorAll('button[data-fmetric]').forEach(b => b.addEventListener('click', () => { state.finMetric = b.dataset.fmetric; renderStockFinanceSection(sec); }));
    $('fin-doc-demo').addEventListener('click', () => toast(`示例提示：打开 ${current.label} 交易所 PDF 原文`));
  }

  // 11.5 底部双栏左：估值参考与股本依据（可原地切「明细 | 历史轨迹」，零额外高度）
  function renderStockValuationSection(sec) {
    const el = $('sec-valuation');
    const ds = STOCK_DATA.get(sec.sid);
    const target = (state.stockPinned ? ds.daily.find(x => x.date === state.stockPinned && !x.suspended) : null) || ds.daily.findLast(x => !x.suspended);

    el.innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left">
          <h3>估值参考与股本依据</h3>
          <span class="sq-meta numeric">${state.stockPinned ? '已锁定' : '最新'} ${target.date}</span>
          ${sec.capitalConfirm ? `<span class="sq-pill warn">${sec.capitalConfirm}</span>` : ''}
        </div>
        <div class="sq-mini-seg" id="val-view-seg" role="group" aria-label="估值展示切换">
          <button type="button" data-vv="detail" aria-pressed="${state.valView === 'detail'}">明细</button>
          <button type="button" data-vv="trend" aria-pressed="${state.valView === 'trend'}">历史轨迹</button>
        </div>
      </div>
      <div id="val-body"></div>`;

    $('val-view-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.valView = b.dataset.vv; renderStockValuationSection(sec); }));

    if (state.valView === 'detail') {
      disposeChart('stock-val');
      $('val-body').innerHTML = `
        <div class="sq-val-grid numeric">
          <div class="sq-val-box"><span>PE-TTM</span><strong>${finite(target.pe) ? fmtNum(target.pe) + 'x' : '—'}</strong><small>${target.peReason || `分母 ${fmtYi(target.peDenom, 1)}`}</small></div>
          <div class="sq-val-box"><span>PB</span><strong>${finite(target.pb) ? fmtNum(target.pb) + 'x' : '—'}</strong><small>分母 ${fmtYi(target.pbDenom, 1)}</small></div>
          <div class="sq-val-box"><span>PS-TTM</span><strong>${finite(target.ps) ? fmtNum(target.ps) + 'x' : '—'}</strong><small>分母 ${fmtYi(target.psDenom, 1)}</small></div>
        </div>
        <div class="sq-val-facts numeric">
          <div><span>当日总市值</span><strong>${fmtYi(target.marketCap)}</strong></div>
          <div><span>适用财报期</span><strong>${target.reportPeriod}</strong></div>
          <div><span>生效总股本（${shortDate(sec.capitalDate)}）</span><strong>${fmtStockShares(sec.totalShares)}</strong></div>
          <div><span>流通 A 股</span><strong>${sec.tradableShares ? fmtStockShares(sec.tradableShares) : '— 缺依据'}</strong></div>
        </div>`;
    } else {
      const mKey = state.valTrendMetric;
      const slice = ds.daily.filter(x => !x.suspended).slice(-250);
      const unitLbl = mKey === 'marketCap' ? '亿' : 'x';
      const vals = slice.map(x => mKey === 'marketCap' ? x.marketCap / 1e8 : x[mKey]).filter(finite).sort((a, b) => a - b);
      const medV = vals[Math.floor(vals.length / 2)];
      $('val-body').innerHTML = `
        <div class="sq-card-head" style="margin-bottom:2px;">
          <div class="sq-mini-seg" id="val-m-seg">
            ${[['marketCap', '总市值'], ['pe', 'PE'], ['pb', 'PB'], ['ps', 'PS']].map(([k, l]) =>
              `<button type="button" data-vm="${k}" aria-pressed="${mKey === k}">${l}</button>`).join('')}
          </div>
          <span class="sq-meta numeric">近1年 低 ${finite(vals[0]) ? fmtNum(vals[0], 1) + unitLbl : '—'} · 中位 ${finite(medV) ? fmtNum(medV, 1) + unitLbl : '—'} · 高 ${finite(vals.at(-1)) ? fmtNum(vals.at(-1), 1) + unitLbl : '—'}</span>
        </div>
        <div class="sq-val-mini-chart" id="val-trend-chart"></div>`;
      $('val-m-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.valTrendMetric = b.dataset.vm; renderStockValuationSection(sec); }));
      const host = $('val-trend-chart');
      const inst = echarts.init(host, null, { renderer: 'canvas' });
      inst.setOption({
        animation: false,
        grid: { top: 8, right: 8, bottom: 18, left: 42 },
        tooltip: { trigger: 'axis', confine: true, valueFormatter: v => finite(v) ? `${v.toFixed(2)}${unitLbl}` : '—' },
        xAxis: { type: 'category', data: slice.map(x => x.date), axisLabel: { color: css('muted'), fontSize: 9, formatter: v => v.slice(2, 7) }, axisLine: { lineStyle: { color: css('line') } }, axisTick: { show: false } },
        yAxis: { type: 'value', scale: true, splitNumber: 3, axisLabel: { color: css('muted'), fontSize: 9 }, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } },
        series: [{ type: 'line', showSymbol: false, lineStyle: { width: 1.5, color: css('accent') }, areaStyle: { color: css('accent'), opacity: 0.1 }, data: slice.map(x => { const v = mKey === 'marketCap' ? x.marketCap / 1e8 : x[mKey]; return finite(v) ? Number(v.toFixed(2)) : null; }) }]
      });
      const ro = new ResizeObserver(() => inst.resize());
      ro.observe(host);
      registerChart('stock-val', { inst, ro });
    }
  }

  // 11.6 底部双栏右：每日股息率折线图（带除权除息日标点 + 底部日期时间轴） + 分红送转方案列表切换
  function renderStockDividendsSection(sec) {
    const ds = STOCK_DATA.get(sec.sid);
    const el = $('sec-dividends');
    const validDays = ds.daily.filter(x => !x.suspended && finite(x.close) && x.close > 0);
    const implemented = ds.dividends
      .filter(d => d.status === '已实施' && d.sendVal > 0)
      .slice()
      .sort((a, b) => a.exDate.localeCompare(b.exDate));
    const slotOf = period => (
      period.includes('年报') ? 'annual'
        : period.includes('中报') ? 'interim'
          : period.includes('一季报') ? 'q1'
            : period.includes('三季报') ? 'q3'
              : `other:${period}`
    );
    const exByDate = new Map();
    implemented.forEach(d => {
      const hit = validDays.find(day => day.date >= d.exDate);
      if (hit) exByDate.set(hit.date, d);
    });

    // 逐日按当日不复权收盘价计算滚动股息率：
    // 按报告期槽位（年报/中报/季报）取截至当日最近一次已实施分红，设 15 个月过期阈值（避免年报除权日顺延数天产生跌零毛刺，同时对连续停派个股正常归零）
    const series = validDays.map(day => {
      const regularFloor = monthsBefore(day.date, 15);
      const otherFloor = monthsBefore(day.date, 12);
      const activeBySlot = new Map();
      implemented.forEach(d => {
        if (d.exDate > day.date) return;
        const slot = slotOf(d.period);
        const floor = slot.startsWith('other:') ? otherFloor : regularFloor;
        if (d.exDate <= floor) return;
        activeBySlot.set(slot, d);
      });
      let send10 = 0;
      activeBySlot.forEach(d => { send10 += d.sendVal; });
      const yieldPct = Number(((send10 / 10) / day.close * 100).toFixed(2));
      return { date: day.date, close: day.close, send10: Number(send10.toFixed(2)), yieldPct, exPlan: exByDate.get(day.date) || null };
    });
    const latest = series.at(-1);
    const dates = series.map(s => s.date);
    const exPoints = series
      .filter(s => s.exPlan)
      .map(s => ({ value: [s.date, s.yieldPct], plan: s.exPlan, close: s.close }));

    el.innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left">
          <h3>股息率</h3>
          <span class="sq-meta numeric">按当日收盘价逐日计算</span>
        </div>
        <div class="sq-mini-seg" id="div-view-seg" role="group" aria-label="股息率与分红送转切换">
          <button type="button" data-dv="yield" aria-pressed="${state.divView === 'yield'}">股息率走势</button>
          <button type="button" data-dv="plans" aria-pressed="${state.divView === 'plans'}">分红送转 (${ds.dividends.length})</button>
        </div>
      </div>
      <div id="div-body"></div>`;

    $('div-view-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
      state.divView = b.dataset.dv;
      renderStockDividendsSection(sec);
    }));

    if (state.divView === 'yield') {
      const defaultWin = windowForDates(dates, '24', null);
      $('div-body').innerHTML = `
        <div class="sq-div-summary numeric">
          <span class="sq-div-summary-main">
            <span>当前股息率</span>
            <strong>${latest ? latest.yieldPct.toFixed(2) + '%' : '—'}</strong>
            <span class="sq-meta">滚动派现 ${latest ? latest.send10.toFixed(2) : '—'}元/10股</span>
          </span>
          <span class="sq-div-legend">
            <span><i class="sq-div-line-key"></i>股息率</span>
            <span><i class="sq-div-dot-key"></i>除权除息日</span>
          </span>
        </div>
        <div class="sq-div-chart" id="div-yield-chart" role="img" aria-label="逐日股息率折线图与除权除息日标点"></div>
        <div class="sq-div-foot numeric">
          <span>按当日不复权收盘价计算 · 仅统计已实施税前现金分红（不含未实施预案）</span>
          <span id="div-win-span">${dates[defaultWin.start]} 至 ${dates[defaultWin.end]}</span>
        </div>`;

      const host = $('div-yield-chart');
      const inst = echarts.init(host, null, { renderer: 'canvas' });
      const accentC = css('accent'), lineC = css('line'), mutedC = css('muted'), surfC = css('surface'), sidebarC = css('sidebar');
      const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
      const exColor = '#d97736';

      inst.setOption({
        animation: false,
        tooltip: {
          trigger: 'axis', confine: true,
          formatter: params => {
            const idx = params[0]?.dataIndex;
            const pt = series[idx];
            if (!pt) return '';
            let html = `<b>${pt.date}</b><br/>股息率：<b>${pt.yieldPct.toFixed(2)}%</b><br/>当日收盘：${fmtNum(pt.close)} 元 · 滚动派现 ${pt.send10.toFixed(2)} 元/10股`;
            if (pt.exPlan) html += `<br/><span style="color:${exColor};font-weight:600;">● 除权除息日 · ${pt.exPlan.period}（每10股派 ${pt.exPlan.send}）</span>`;
            return html;
          }
        },
        grid: { top: 10, right: 16, bottom: 54, left: 46 },
        xAxis: {
          type: 'category', data: dates, boundaryGap: false,
          axisLabel: { color: mutedC, fontSize: 10.5 },
          axisLine: { lineStyle: { color: lineC } },
          axisTick: { show: false }
        },
        yAxis: {
          type: 'value', scale: true, splitNumber: 4,
          min: v => (v.min === v.max ? 0 : undefined),
          axisLabel: { color: mutedC, fontSize: 10.5, formatter: v => `${Number(v).toFixed(1)}%` },
          splitLine: { lineStyle: { color: lineC, type: 'dashed' } }
        },
        dataZoom: [{
          type: 'slider', bottom: 4, height: 22,
          startValue: defaultWin.start, endValue: defaultWin.end,
          showDetail: false, showDataShadow: true, moveHandleSize: 0,
          brushSelect: false, backgroundColor: sidebarC, borderColor: lineC,
          fillerColor: isDark ? 'rgba(123, 160, 212, 0.24)' : 'rgba(30, 58, 95, 0.14)',
          dataBackground: {
            lineStyle: { color: accentC, opacity: 0.32, width: 1 },
            areaStyle: { color: accentC, opacity: 0.12 }
          },
          selectedDataBackground: {
            lineStyle: { color: accentC, opacity: 0.65, width: 1 },
            areaStyle: { color: accentC, opacity: 0.22 }
          },
          handleIcon: 'path://M-3,-9 L3,-9 Q5,-9 5,-7 L5,7 Q5,9 3,9 L-3,9 Q-5,9 -5,7 L-5,-7 Q-5,-9 -3,-9 Z',
          handleSize: '100%',
          handleStyle: { color: surfC, borderColor: accentC, borderWidth: 1.4, shadowBlur: 2, shadowColor: 'rgba(0,0,0,0.14)' }
        }],
        series: [
          {
            name: '股息率', type: 'line', showSymbol: false, smooth: false,
            lineStyle: { width: 1.65, color: accentC },
            itemStyle: { color: accentC },
            data: series.map(s => s.yieldPct)
          },
          {
            name: '除权除息日', type: 'scatter', z: 5,
            symbol: 'circle', symbolSize: 8,
            itemStyle: { color: exColor, borderColor: surfC, borderWidth: 1.5 },
            data: exPoints
          }
        ]
      });

      inst.on('datazoom', () => {
        const dz = inst.getOption().dataZoom[0];
        const s = finite(dz.startValue) ? dz.startValue : Math.round((dz.start / 100) * (dates.length - 1));
        const e = finite(dz.endValue) ? dz.endValue : Math.round((dz.end / 100) * (dates.length - 1));
        const spanEl = $('div-win-span');
        if (spanEl) spanEl.textContent = `${dates[Math.max(0, s)]} 至 ${dates[Math.min(dates.length - 1, e)]}`;
      });

      const unbindWheel = bindChartWheel(host, inst, () => dates, { sliderZonePx: 32, leftPad: 46, rightPad: 16, minSpan: 20 });
      const ro = new ResizeObserver(() => inst.resize());
      ro.observe(host);
      registerChart('stock-div', { inst, ro, cleanup: unbindWheel });
    } else {
      disposeChart('stock-div');
      $('div-body').innerHTML = `
        <div class="sq-table-wrap"><table class="sq-table numeric">
          <thead><tr><th>所属期</th><th>每10股派现</th><th>送转</th><th>登记日</th><th>除权日</th><th>进度</th><th>披露</th></tr></thead>
          <tbody>${ds.dividends.map(r => `<tr>
            <td><strong>${r.period}</strong></td><td>${r.send}</td><td>${r.change !== '—' ? `转${r.change}` : r.give}</td>
            <td>${shortDate(r.regDate)}</td><td>${shortDate(r.exDate)}</td>
            <td><span class="sq-pill accent">${r.status}</span></td>
            <td>${shortDate(r.pubDate)}</td>
          </tr>`).join('')}</tbody>
        </table></div>`;
      el.querySelectorAll('[data-div]').forEach(b => b.addEventListener('click', () => toast(`示例提示：打开 ${b.dataset.div} 分红实施公告原文`)));
    }
  }

  // ---------- 12. 单只 ETF 单页纵览研报流（与个股同构，5 大板块一页通读） ----------
  function renderEtfSinglePage(sec) {
    const anchors = [
      ['etf-overview', '行情与申赎'],
      ['etf-holdings', '投资组合'],
      ['etf-tracking', '跟踪表现'],
      ['etf-holders', '持有人与公告'],
      ['etf-profile', '基金档案']
    ];
    $('anchor-links').innerHTML = anchors.map(([id, lbl]) => `<a href="#${id}" data-target="${id}">${lbl}</a>`).join('');
    $('anchor-meta').textContent = sec.reportLoaded ? '单页纵览 · 定期报告已载（截至 2026三季报）' : '单页纵览 · 定期报告未加载（仅日值可用）';

    $('report-flow').innerHTML = `
      <div id="etf-overview" data-anchor-sec>
        <div class="sq-two-col etf-top">
          <section id="etf-chart-sec" class="sq-card"></section>
          <section id="etf-flow-sec" class="sq-card"></section>
        </div>
        <div id="etf-audit-sec"></div>
      </div>
      <div id="etf-holdings" data-anchor-sec class="sq-two-col holdings"></div>
      <section id="etf-tracking" data-anchor-sec class="sq-card"></section>
      <div id="etf-holders" data-anchor-sec class="sq-two-col holders"></div>
      <section id="etf-profile" data-anchor-sec class="sq-card"></section>`;

    bindAnchorClicks();
    setupScrollSpy(anchors);
    renderEtfChartAndFlow(sec);
    renderEtfHoldingsSection(sec);
    renderEtfTrackingSection(sec);
    renderEtfHoldersSection(sec);
    renderEtfProfileSection(sec);
  }

  function renderEtfChartAndFlow(sec) {
    const ds = ETF_DATA.get(sec.sid), rows = ds.rows, dates = rows.map(r => r.date);
    const snap = latestEtfSnapshot(sec);
    if (!state.etfVisible || state.etfVisible.end >= dates.length) state.etfVisible = windowForDates(dates, state.etfRange, state.etfCustom);

    const chartSec = $('etf-chart-sec');
    chartSec.innerHTML = `
      <div class="sq-toolbar">
        <div class="sq-toolbar-left">
          <div class="segmented" id="etf-mode-seg" role="group" aria-label="主图模式">
            <button type="button" data-em="price-nav" aria-pressed="${state.etfMainMode === 'price-nav'}">价格与净值</button>
            <button type="button" data-em="shares-price" aria-pressed="${state.etfMainMode === 'shares-price'}">份额与价格背离</button>
          </div>
          <div class="range-group" id="etf-range-grp" role="group" aria-label="显示区间">
            ${[['1', '1月'], ['3', '3月'], ['6', '6月'], ['12', '1年']].map(([k, l]) =>
              `<button type="button" data-r="${k}" aria-pressed="${state.etfRange === k}">${l}</button>`).join('')}
            <details class="tool-popover${state.etfRange === 'custom' || state.etfRange === 'all' ? ' has-active' : ''}" id="etf-range-pop">
              <summary>自选 ▾</summary>
              <form class="tool-popover-panel align-left" id="etf-range-form" novalidate>
                <div class="popover-head"><span>手动选择区间</span><button type="button" data-close-pop>收起</button></div>
                <div class="popover-date-row">
                  <input type="date" id="etf-r-start" min="${dates[0]}" max="${dates.at(-1)}" value="${dates[state.etfVisible.start]}">
                  <span>—</span>
                  <input type="date" id="etf-r-end" min="${dates[0]}" max="${dates.at(-1)}" value="${dates[state.etfVisible.end]}">
                </div>
                <div class="popover-actions"><button type="button" class="outline-button" id="etf-r-all">全部历史</button><button type="submit" class="popover-primary-btn">应用区间</button></div>
              </form>
            </details>
          </div>
        </div>
        <select class="cockpit-select" id="etf-sub-select" aria-label="ETF副图">
          <option value="flow"${state.etfSubLayer === 'flow' ? ' selected' : ''}>净申赎估算</option>
          <option value="diff"${state.etfSubLayer === 'diff' ? ' selected' : ''}>可比份额差</option>
          <option value="turnover"${state.etfSubLayer === 'turnover' ? ' selected' : ''}>成交额与20日均</option>
          <option value="premium"${state.etfSubLayer === 'premium' ? ' selected' : ''}>收盘折溢价率</option>
        </select>
      </div>
      <div class="sq-pin-bar" id="etf-pin-bar" data-pinned="${!!state.etfPinned}" role="status">
        <div class="sq-pin-info numeric" id="etf-pin-info"></div>
        <div class="sq-pin-actions"><span class="pin-idle-hint">单击锁定交易日</span><button type="button" class="pin-btn-ghost pin-only" id="etf-pin-unlock">解锁 (Esc)</button></div>
      </div>
      <div class="sq-ma-strip">
        <span class="ma-values">
          ${state.etfMainMode === 'price-nav'
            ? `<span><i class="sq-legend-swatch" style="background:var(--accent)"></i>场内收盘</span><span><i class="sq-legend-swatch dashed" style="color:var(--ma5)"></i>单位净值</span>`
            : `<span><i class="sq-legend-swatch" style="background:var(--accent)"></i>总份额(左轴·亿份)</span><span><i class="sq-legend-swatch" style="background:var(--ma5)"></i>收盘价(右轴)</span>`}
          ${sec.conversion ? `<span class="sq-pill warn">折算 ${sec.conversion.date} ×${sec.conversion.ratio}</span>` : ''}
        </span>
        <span class="numeric">副图：${{ flow: '每日净申赎(亿)', diff: '可比份额差(亿份)', turnover: '成交额与20日均(亿)', premium: '折溢价率(%)' }[state.etfSubLayer]}</span>
      </div>
      <div class="sq-chart-host etf-tall" id="etf-main-chart" role="img" aria-label="ETF双层主图"></div>
      <div class="sq-chart-foot">
        <span>单击锁定并同步下方核对表 · ← → 微调 · 触控板双指捏合/左右滑调区间</span>
        <span class="numeric" id="etf-win-span">窗口：${dates[state.etfVisible.start]} 至 ${dates[state.etfVisible.end]}</span>
      </div>`;

    // 右侧稳态份额与申赎卡
    const recent10 = rows.filter(r => finite(r.flowYuan)).slice(-10);
    const max10 = Math.max(...recent10.map(r => Math.abs(r.flowYuan)), 1);
    $('etf-flow-sec').innerHTML = `
      <div class="sq-card-head">
        <h3>份额与净申赎估算</h3>
        <span class="sq-meta numeric">${snap.flowRow ? snap.flowRow.date : '—'}</span>
      </div>
      <div class="sq-flow-hero numeric">
        <strong class="${tone(snap.flowRow?.flowYuan)}">${fmtYi(snap.flowRow?.flowYuan, 2, true)}</strong>
        <span class="sq-meta">${snap.flowRow?.flowYuan > 0 ? '当日净申购' : '当日净赎回'}</span>
      </div>
      <div class="sq-flow-boxes numeric">
        ${snap.totals.map(t => `<div class="sq-flow-box"><span>近 ${t.target} 日</span><strong class="${tone(t.amount)}">${fmtYi(t.amount, 1, true)}</strong><small>${t.valid}/${t.target}日</small></div>`).join('')}
      </div>
      <div class="sq-meta" style="font-size:11px;">近 10 个有效交易日净申赎</div>
      <div class="sq-flow-bars">${recent10.map(r => `<i class="${tone(r.flowYuan)}" style="--h:${Math.max(6, Math.round(Math.abs(r.flowYuan) / max10 * 48))}%" title="${r.date}: ${fmtYi(r.flowYuan, 2, true)}"></i>`).join('')}</div>
      <div class="sq-mini-facts numeric">
        <div><span>日终总份额</span><strong>${fmtShares(snap.flowRow?.shares)}</strong></div>
        <div><span>可比份额差</span><strong class="${tone(snap.flowRow?.compDiff)}">${fmtShares(snap.flowRow?.compDiff, true)}</strong></div>
        <div><span>折算核验</span><strong>${sec.conversion ? `${sec.conversion.date} 已核实 ×${sec.conversion.ratio}` : '无待核折算'}</strong></div>
        <div><span>行情 / 净值最新日</span><strong>${shortDate(snap.priceRow?.date)} / ${shortDate(snap.navRow?.date)}</strong></div>
      </div>`;

    // 底部折叠逐日核对表
    const auditRows = [...rows].reverse().slice(0, 25);
    $('etf-audit-sec').innerHTML = `
      <details class="sq-fold">
        <summary><span class="sq-fold-left"><span class="sq-caret">▶</span>展开逐日原始核对表<span class="sq-meta numeric">最近 25 个交易日 · 点击任意行锁定图表</span></span>
          <span class="sq-meta numeric">最新有效申赎 <strong class="${tone(snap.flowRow?.flowYuan)}">${fmtYi(snap.flowRow?.flowYuan, 2, true)}</strong></span></summary>
        <div class="sq-fold-body"><div class="sq-table-wrap"><table class="sq-table numeric">
          <thead><tr><th>交易日</th><th>收盘</th><th>单位净值</th><th>折溢价</th><th>成交额</th><th>规模估算</th><th>日终份额</th><th>可比份额差</th><th>净申赎估算</th><th>状态</th></tr></thead>
          <tbody>${auditRows.map(r => `<tr data-lock-date="${r.date}" class="${state.etfPinned === r.date ? 'selected' : ''}" style="cursor:pointer;">
            <td><strong>${r.date}</strong></td><td>${fmtNum(r.close, 3)}</td><td>${fmtNum(r.unitNav, 4)}</td>
            <td class="${tone(r.premiumPct)}">${fmtPct(r.premiumPct)}</td><td>${fmtYi(r.amountYuan)}</td><td>${fmtYi(r.assetsYuan, 1)}</td>
            <td>${fmtShares(r.shares)}</td><td class="${tone(r.compDiff)}">${fmtShares(r.compDiff, true)}</td>
            <td class="${tone(r.flowYuan)}"><strong>${fmtYi(r.flowYuan, 2, true)}</strong></td>
            <td>${r.convNote ? `<span class="sq-pill warn">${r.convNote}</span>` : r.unitNav == null ? '<span class="sq-pill">净值未发布</span>' : '—'}</td>
          </tr>`).join('')}</tbody></table></div></div>
      </details>`;

    const updateReadout = idx => {
      const i = finite(idx) && rows[idx] ? idx : state.etfVisible.end;
      const r = rows[i]; if (!r) return;
      $('etf-pin-bar').dataset.pinned = String(!!state.etfPinned);
      $('etf-pin-info').innerHTML = `${state.etfPinned ? `<span class="pin-tag">● 已锁定 ${r.date}</span>` : `<strong>${r.date}</strong>`}
        <span>收 <b>${fmtNum(r.close, 3)}</b></span><span>净值 <b>${fmtNum(r.unitNav, 4)}</b></span>
        <span>折溢价 <b class="${tone(r.premiumPct)}">${fmtPct(r.premiumPct)}</b></span>
        <span>份额 <b>${fmtShares(r.shares)}</b></span><span>申赎 <b class="${tone(r.flowYuan)}">${fmtYi(r.flowYuan, 2, true)}</b></span>
        ${r.convNote ? `<span class="sq-pill warn">${r.convNote}</span>` : ''}`;
    };

    const host = $('etf-main-chart');
    const inst = echarts.init(host, null, { renderer: 'canvas' });
    const upC = css('up'), downC = css('down'), lineC = css('line'), mutedC = css('muted'), accentC = css('accent'), ma5C = css('ma5');
    const markLines = [];
    if (state.etfPinned && dates.includes(state.etfPinned)) markLines.push({ xAxis: state.etfPinned, lineStyle: { color: accentC, width: 1.2 }, label: { show: false } });
    if (sec.conversion && dates.includes(sec.conversion.date)) {
      markLines.push({ xAxis: sec.conversion.date, lineStyle: { color: css('warning'), width: 1.2, type: 'dashed' }, label: { show: true, position: 'end', rotate: 0, align: 'center', distance: 4, formatter: `已折算 ×${sec.conversion.ratio}`, color: css('warning'), fontSize: 10, backgroundColor: css('warning-bg'), padding: [2, 6], borderRadius: 3 } });
    }
    const upperY = state.etfMainMode === 'price-nav'
      ? [{ type: 'value', scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: mutedC, fontSize: 11 }, splitLine: { lineStyle: { color: lineC } } }]
      : [
          { type: 'value', scale: true, gridIndex: 0, splitNumber: 4, axisLabel: { color: accentC, fontSize: 11, formatter: v => `${v}亿` }, splitLine: { lineStyle: { color: lineC } } },
          { type: 'value', scale: true, gridIndex: 0, splitNumber: 4, position: 'right', axisLabel: { color: ma5C, fontSize: 11 }, splitLine: { show: false } }
        ];
    const upperS = state.etfMainMode === 'price-nav'
      ? [
          { type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.7, color: accentC }, markLine: { silent: true, symbol: 'none', data: markLines }, data: rows.map(r => r.close) },
          { type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.4, type: 'dashed', color: ma5C }, data: rows.map(r => r.unitNav) }
        ]
      : [
          { type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.7, color: accentC }, areaStyle: { color: accentC, opacity: 0.08 }, markLine: { silent: true, symbol: 'none', data: markLines }, data: rows.map(r => finite(r.shares) ? Number((r.shares / 1e8).toFixed(2)) : null) },
          { type: 'line', xAxisIndex: 0, yAxisIndex: 1, showSymbol: false, lineStyle: { width: 1.5, color: ma5C }, data: rows.map(r => r.close) }
        ];
    const subIdx = upperY.length;
    const amt20 = computeMA(rows.map(r => r.amountYuan / 1e8), [20])[20];
    const lowerS = (state.etfSubLayer === 'flow' || state.etfSubLayer === 'diff')
      ? [{ type: 'bar', xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8, data: rows.map(r => { const v = state.etfSubLayer === 'flow' ? (finite(r.flowYuan) ? r.flowYuan / 1e8 : null) : (finite(r.compDiff) ? r.compDiff / 1e8 : null); return finite(v) ? { value: Number(v.toFixed(2)), itemStyle: { color: v >= 0 ? upC : downC, opacity: 0.78 } } : null; }) }]
      : state.etfSubLayer === 'turnover'
      ? [{ type: 'bar', xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8, itemStyle: { color: css('bar'), opacity: 0.65 }, data: rows.map(r => Number((r.amountYuan / 1e8).toFixed(2))) }, { type: 'line', xAxisIndex: 1, yAxisIndex: subIdx, showSymbol: false, lineStyle: { width: 1.3, color: ma5C }, data: amt20.map(v => finite(v) ? Number(v.toFixed(2)) : null) }]
      : [{ type: 'bar', xAxisIndex: 1, yAxisIndex: subIdx, barMaxWidth: 8, data: rows.map(r => finite(r.premiumPct) ? { value: r.premiumPct, itemStyle: { color: r.premiumPct >= 0 ? upC : downC, opacity: 0.72 } } : null) }];

    inst.setOption({
      animation: false,
      axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: mutedC, type: 'dashed', width: 1 } },
      tooltip: { trigger: 'axis', showContent: false },
      grid: [{ top: 22, left: 48, right: state.etfMainMode === 'shares-price' ? 44 : 26, height: '52%' }, { top: '69%', left: 48, right: state.etfMainMode === 'shares-price' ? 44 : 26, height: '18%' }],
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } },
        { type: 'category', data: dates, gridIndex: 1, axisLabel: { color: mutedC, fontSize: 11 }, axisLine: { lineStyle: { color: lineC } }, axisTick: { show: false } }
      ],
      yAxis: [...upperY, { type: 'value', scale: true, gridIndex: 1, splitNumber: 2, axisLabel: { color: mutedC, fontSize: 11, formatter: v => state.etfSubLayer === 'premium' ? `${v}%` : v }, splitLine: { lineStyle: { color: lineC, type: 'dashed' } } }],
      dataZoom: [{ type: 'slider', xAxisIndex: [0, 1], bottom: 3, height: 18, startValue: state.etfVisible.start, endValue: state.etfVisible.end, brushSelect: false, borderColor: lineC, fillerColor: css('accent-soft'), handleStyle: { color: accentC, borderColor: accentC }, textStyle: { color: mutedC, fontSize: 10 } }],
      series: [...upperS, ...lowerS]
    });

    const idxAt = (x, y) => [0, 1].some(g => inst.containPixel({ gridIndex: g }, [x, y])) ? inst.convertFromPixel({ xAxisIndex: 0 }, x) : -1;
    inst.getZr().on('mousemove', e => { if (!state.etfPinned) { const idx = idxAt(e.offsetX, e.offsetY); if (idx >= 0 && idx < dates.length) updateReadout(idx); } });
    inst.on('globalout', () => { if (!state.etfPinned) updateReadout(state.etfVisible.end); });
    inst.getZr().on('click', e => { const idx = idxAt(e.offsetX, e.offsetY); if (idx >= 0 && dates[idx]) { state.etfPinned = state.etfPinned === dates[idx] ? null : dates[idx]; renderEtfChartAndFlow(sec); } });
    inst.on('datazoom', () => {
      const dz = inst.getOption().dataZoom[0];
      const s = finite(dz.startValue) ? dz.startValue : Math.round((dz.start / 100) * (dates.length - 1));
      const e = finite(dz.endValue) ? dz.endValue : Math.round((dz.end / 100) * (dates.length - 1));
      state.etfVisible = { start: Math.max(0, s), end: Math.min(dates.length - 1, e) }; state.etfRange = 'custom';
      $('etf-win-span').textContent = `窗口：${dates[state.etfVisible.start]} 至 ${dates[state.etfVisible.end]}`;
      if (!state.etfPinned) updateReadout(state.etfVisible.end);
    });
    const unbindWheel = bindChartWheel(host, inst, () => dates);
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    registerChart('etf-main', { inst, ro, cleanup: unbindWheel });
    updateReadout(state.etfPinned ? dates.indexOf(state.etfPinned) : state.etfVisible.end);

    $('etf-mode-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.etfMainMode = b.dataset.em; renderEtfChartAndFlow(sec); }));
    $('etf-sub-select').addEventListener('change', e => { state.etfSubLayer = e.target.value; renderEtfChartAndFlow(sec); });
    $('etf-range-grp').querySelectorAll('button[data-r]').forEach(b => b.addEventListener('click', () => { state.etfRange = b.dataset.r; state.etfVisible = windowForDates(dates, state.etfRange, null); renderEtfChartAndFlow(sec); }));
    $('etf-r-all').addEventListener('click', () => { state.etfRange = 'all'; state.etfVisible = { start: 0, end: dates.length - 1 }; renderEtfChartAndFlow(sec); });
    $('etf-range-form').addEventListener('submit', e => { e.preventDefault(); const s = $('etf-r-start').value, end = $('etf-r-end').value; if (!s || !end || s > end) { toast('起始日期不能晚于结束日期'); return; } state.etfRange = 'custom'; state.etfCustom = { start: s, end }; state.etfVisible = windowForDates(dates, 'custom', state.etfCustom); renderEtfChartAndFlow(sec); });
    $('etf-pin-unlock').addEventListener('click', () => { state.etfPinned = null; renderEtfChartAndFlow(sec); });
    $('etf-audit-sec').querySelectorAll('[data-lock-date]').forEach(tr => tr.addEventListener('click', () => { state.etfPinned = tr.dataset.lockDate; renderEtfChartAndFlow(sec); }));
    chartSec.querySelectorAll('[data-close-pop]').forEach(b => b.addEventListener('click', () => { b.closest('details').open = false; }));
  }

  function renderEtfHoldingsSection(sec) {
    const wrap = $('etf-holdings');
    if (!sec.reportLoaded) {
      wrap.innerHTML = `<section class="sq-card" style="grid-column:1/-1;"><div class="sq-card-head"><h3>投资组合</h3><span class="sq-meta">定期报告 PDF 需按需加载</span></div>
        <div class="sq-empty-inline"><strong>尚未加载定期报告</strong><span>前十大重仓、资产配置与行业分布不阻断日行情展示</span>
        <button type="button" class="outline-button" id="load-rep-h" style="min-height:25px;font-size:11px;margin-top:4px;">按需加载定期报告</button></div></section>`;
      $('load-rep-h').addEventListener('click', () => triggerEtfReports(sec));
      return;
    }
    const ds = ETF_DATA.get(sec.sid);
    const periods = Object.keys(ds.portfolio).sort().reverse();
    const curKey = ds.portfolio[state.etfPortfolioPeriod] ? state.etfPortfolioPeriod : periods[0];
    state.etfPortfolioPeriod = curKey;
    const grp = ds.portfolio[curKey];
    const top10Sum = grp.positions.reduce((a, b) => a + b.weight, 0);
    const palette = [css('accent'), css('ma5'), css('bar')];

    wrap.innerHTML = `
      <section class="sq-card">
        <div class="sq-card-head">
          <div class="sq-card-head-left"><h3>前十大重仓证券</h3><span class="sq-meta numeric">披露 ${grp.publishedAt}</span></div>
          <div class="sq-card-head-right">
            <select class="cockpit-select" id="etf-port-period" style="height:25px;min-height:25px;font-size:12px;">
              ${periods.map(p => `<option value="${p}"${p === curKey ? ' selected' : ''}>${ds.portfolio[p].label}</option>`).join('')}
            </select>
            <button type="button" class="sq-link-btn" id="etf-port-doc" style="font-size:12px;">原文 ↗</button>
          </div>
        </div>
        <div class="sq-table-wrap"><table class="sq-table numeric">
          <thead><tr><th>排名</th><th class="text-left">证券名称 / 代码</th><th>持仓市值</th><th>占净资产</th></tr></thead>
          <tbody>${grp.positions.map(p => `<tr><td style="color:var(--subtle);">#${p.rank}</td>
            <td class="text-left">${p.sid && SEC_MAP.has(p.sid) ? `<button type="button" class="sq-link-btn" data-jump-hold="${p.sid}">${esc(p.name)}</button>` : `<strong>${esc(p.name)}</strong>`}<span class="sq-meta" style="margin-left:5px;">${p.code}</span></td>
            <td>${fmtYi(p.amount)}</td><td><strong>${p.weight.toFixed(2)}%</strong></td></tr>`).join('')}</tbody>
          <tfoot><tr><td colspan="3">前十大重仓合计</td><td>${top10Sum.toFixed(2)}%</td></tr></tfoot>
        </table></div>
      </section>
      <section class="sq-card">
        <div class="sq-card-head"><h3>资产配置与行业分布</h3><span class="sq-meta">占基金净资产</span></div>
        <div class="sq-stack-bar">${grp.assets.map((a, i) => `<span style="width:${a.weight}%;background:${palette[i % palette.length]}"></span>`).join('')}</div>
        <div class="sq-mini-facts numeric" style="border-top:0;padding-top:0;margin-top:0;margin-bottom:8px;">
          ${grp.assets.map((a, i) => `<div><span><i class="sq-comp-dot" style="display:inline-block;background:${palette[i % palette.length]};margin-right:5px;"></i>${esc(a.name)}</span><strong>${fmtYi(a.amount)} · ${a.weight.toFixed(2)}%</strong></div>`).join('')}
        </div>
        <div class="sq-comp-rows numeric" style="padding-top:7px;border-top:var(--border-width) solid var(--line);">
          ${grp.industries.map(ind => `<div style="display:flex;flex-direction:column;gap:2px;">
            <div style="display:flex;justify-content:space-between;font-size:12.5px;"><span>${esc(ind.name)}</span><strong>${ind.weight.toFixed(2)}%</strong></div>
            <div class="sq-bar-track"><i style="width:${Math.min(100, ind.weight)}%;background:var(--accent)"></i></div></div>`).join('')}
        </div>
      </section>`;

    $('etf-port-period').addEventListener('change', e => { state.etfPortfolioPeriod = e.target.value; renderEtfHoldingsSection(sec); });
    $('etf-port-doc').addEventListener('click', () => toast(`示例提示：打开 ${grp.label} 交易所 PDF 原文`));
    wrap.querySelectorAll('[data-jump-hold]').forEach(b => b.addEventListener('click', () => jumpToSecurity(b.dataset.jumpHold, { sid: sec.sid, name: sec.shortName || sec.name, context: `重仓证券 · ${grp.label}` })));
  }

  function renderEtfTrackingSection(sec) {
    const ds = ETF_DATA.get(sec.sid);
    const valid = ds.rows.filter(r => finite(r.unitNav));
    const win = windowForDates(valid.map(r => r.date), state.etfTrackRange, null);
    const slice = valid.slice(win.start, win.end + 1);
    let wealth = 1, peak = 1, maxDD = 0;
    const retS = [], ddS = [];
    slice.forEach((r, i) => {
      if (i > 0) wealth *= (r.unitNav * r.ratio + (r.dividend || 0)) / slice[i - 1].unitNav;
      peak = Math.max(peak, wealth);
      const dd = (wealth / peak - 1) * 100;
      maxDD = Math.min(maxDD, dd);
      retS.push(Number(((wealth - 1) * 100).toFixed(2)));
      ddS.push(Number(dd.toFixed(2)));
    });
    const fundRet = retS.at(-1);

    $('etf-tracking').innerHTML = `
      <div class="sq-card-head">
        <div class="sq-card-head-left"><h3>跟踪表现与回撤</h3><span class="sq-meta numeric">${slice[0]?.date} 至 ${slice.at(-1)?.date} · 单位净值估算</span></div>
        <div class="segmented" id="track-range-seg" role="group">
          ${[['3', '3月'], ['6', '6月'], ['12', '1年'], ['all', '全部']].map(([k, l]) =>
            `<button type="button" data-tr="${k}" aria-pressed="${state.etfTrackRange === k}" style="min-height:24px;padding:0 9px;font-size:12px;">${l}</button>`).join('')}
        </div>
      </div>
      <div class="sq-track-kpis numeric">
        <div class="sq-track-kpi"><span>基金累计收益</span><strong class="${tone(fundRet)}">${fmtPct(fundRet)}</strong><small>含折算与分红近似再投资</small></div>
        <div class="sq-track-kpi"><span>跟踪基准收益</span><strong>—</strong><small>暂缺同区间基准行情</small></div>
        <div class="sq-track-kpi"><span>区间收益差</span><strong>—</strong><small>缺同区间同币种基准</small></div>
        <div class="sq-track-kpi"><span>区间最大回撤</span><strong class="down">${maxDD.toFixed(2)}%</strong><small>无中间断档交易日</small></div>
      </div>
      <div class="sq-track-chart" id="etf-track-chart"></div>`;

    const host = $('etf-track-chart');
    const inst = echarts.init(host, null, { renderer: 'canvas' });
    inst.setOption({
      animation: false, axisPointer: { link: [{ xAxisIndex: 'all' }] }, tooltip: { trigger: 'axis', confine: true },
      grid: [{ top: 12, left: 44, right: 12, height: '52%' }, { top: '70%', left: 44, right: 12, height: '20%' }],
      xAxis: [
        { type: 'category', data: slice.map(r => r.date), gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: css('line') } } },
        { type: 'category', data: slice.map(r => r.date), gridIndex: 1, axisLabel: { color: css('muted'), fontSize: 11 }, axisLine: { lineStyle: { color: css('line') } } }
      ],
      yAxis: [
        { type: 'value', gridIndex: 0, splitNumber: 3, axisLabel: { color: css('muted'), fontSize: 11, formatter: v => `${v}%` }, splitLine: { lineStyle: { color: css('line') } } },
        { type: 'value', max: 0, gridIndex: 1, splitNumber: 2, axisLabel: { color: css('muted'), fontSize: 11, formatter: v => `${v}%` }, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } }
      ],
      series: [
        { name: '基金累计收益(%)', type: 'line', xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, lineStyle: { width: 1.6, color: css('accent') }, areaStyle: { color: css('accent'), opacity: 0.08 }, data: retS },
        { name: '动态回撤(%)', type: 'line', xAxisIndex: 1, yAxisIndex: 1, showSymbol: false, lineStyle: { width: 1.2, color: css('down') }, areaStyle: { color: css('down'), opacity: 0.18 }, data: ddS }
      ]
    });
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    registerChart('etf-track', { inst, ro });
    $('track-range-seg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.etfTrackRange = b.dataset.tr; renderEtfTrackingSection(sec); }));
  }

  function renderEtfHoldersSection(sec) {
    const wrap = $('etf-holders');
    if (!sec.reportLoaded) {
      disposeChart('etf-holders');
      wrap.innerHTML = `<section class="sq-card" style="grid-column:1/-1;"><div class="sq-card-head"><h3>持有人与公告</h3></div>
        <div class="sq-empty-inline"><strong>尚未加载持有人结构与公告索引</strong>
        <button type="button" class="outline-button" id="load-rep-hol" style="min-height:25px;font-size:11px;margin-top:4px;">按需加载定期报告</button></div></section>`;
      $('load-rep-hol').addEventListener('click', () => triggerEtfReports(sec));
      return;
    }
    const ds = ETF_DATA.get(sec.sid), hist = sec.instHistory;
    const latest = hist.at(-1), prev = hist.length > 1 ? hist.at(-2) : null;
    const pctDelta = prev ? latest.pct - prev.pct : null, sharesDelta = prev ? latest.shares - prev.shares : null;
    const notices = state.etfNoticeFilter === 'all' ? ds.notices : ds.notices.filter(n => n.category === state.etfNoticeFilter);

    wrap.innerHTML = `
      <section class="sq-card">
        <div class="sq-card-head"><h3>份额持有人结构（已归并联接基金）</h3><span class="sq-meta">${latest.p}</span></div>
        <div class="sq-holder-hero numeric">
          <div class="sq-ring" style="--pct:${latest.pct}%"><span>${latest.pct.toFixed(1)}%</span></div>
          <div style="display:flex;flex-direction:column;gap:2px;">
            <strong style="font-size:var(--text-md);">机构占比 ${latest.pct.toFixed(1)}%（个人 ${(100 - latest.pct).toFixed(1)}%）</strong>
            <span class="sq-meta">较上期 <b class="${tone(pctDelta)}">${pctDelta != null ? `${signPrefix(pctDelta)}${pctDelta.toFixed(1)} pct` : '—'}</b> · 机构份额 <strong>${fmtShares(latest.shares)}</strong></span>
            <span class="sq-meta">份额变化 <b class="${tone(sharesDelta)}">${fmtShares(sharesDelta, true)}</b></span>
          </div>
        </div>
        <div class="sq-holder-chart" id="etf-holder-chart"></div>
      </section>
      <section class="sq-card">
        <div class="sq-card-head">
          <h3>基金公告</h3>
          <div class="sq-kind-pills" id="notice-filter-pills">
            ${[['all', '全部'], ['report', '定期报告'], ['event', '折算与分红']].map(([k, l]) =>
              `<button type="button" data-nf="${k}" aria-pressed="${state.etfNoticeFilter === k}">${l}</button>`).join('')}
          </div>
        </div>
        <div class="sq-notice-list">${notices.map(n => `<div class="sq-notice-item">
          <div class="sq-notice-main"><span class="sq-notice-date numeric">${n.date}</span><span class="sq-pill${n.category === 'event' ? ' warn' : ''}">${n.tag}</span><span class="sq-notice-title">${esc(n.title)}</span></div>
          <button type="button" class="sq-link-btn" data-notice="${esc(n.title)}" style="font-size:12px;white-space:nowrap;">原文 ↗</button>
        </div>`).join('')}</div>
      </section>`;

    const host = $('etf-holder-chart');
    const inst = echarts.init(host, null, { renderer: 'canvas' });
    inst.setOption({
      animation: false, tooltip: { trigger: 'axis', confine: true, valueFormatter: v => `${v}%` },
      grid: { top: 12, right: 12, bottom: 22, left: 38 },
      xAxis: { type: 'category', data: hist.map(h => h.p), axisLabel: { color: css('muted'), fontSize: 11 }, axisLine: { lineStyle: { color: css('line') } } },
      yAxis: { type: 'value', min: 0, max: 100, interval: 25, axisLabel: { color: css('muted'), fontSize: 11, formatter: v => `${v}%` }, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } },
      series: [{ type: 'bar', barMaxWidth: 24, itemStyle: { color: css('accent'), borderRadius: [2, 2, 0, 0] }, data: hist.map(h => h.pct) }]
    });
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(host);
    registerChart('etf-holders', { inst, ro });

    $('notice-filter-pills').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.etfNoticeFilter = b.dataset.nf; renderEtfHoldersSection(sec); }));
    wrap.querySelectorAll('[data-notice]').forEach(b => b.addEventListener('click', () => toast(`示例提示：打开公告「${b.dataset.notice}」`)));
  }

  function renderEtfProfileSection(sec) {
    const snap = latestEtfSnapshot(sec);
    const fields = [
      ['基金全称', sec.name], ['证券代码', sec.sid], ['跟踪标的', sec.tracking], ['成立 / 上市日', sec.listed], ['最新规模估算', fmtYi(snap.navRow?.assetsYuan, 1)],
      ['基金管理人', sec.manager], ['基金托管人', sec.custodian], ['管理 / 托管费', `${sec.mgmtFee} + ${sec.custFee}`], ['所属观察池', sec.pools?.length ? sec.pools.join('、') : '未入池'], ['累计分红', '0.4250 元/份']
    ];
    $('etf-profile').innerHTML = `
      <div class="sq-card-head"><h3>基金档案</h3><span class="sq-meta">来源：麦蕊 jj/jjgk</span></div>
      <dl class="sq-profile-grid numeric">${fields.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`;
  }

  // ---------- 13. 数据说明、总渲染与切换 ----------
  function renderNotes(sec) {
    const box = $('data-notes');
    box.hidden = !$('notes-toggle').checked;
    if (box.hidden) return;
    box.innerHTML = sec.kind === 'stock'
      ? `<h3>标的查询 · 个股数据口径与交互说明</h3><dl>
          <dt>单页纵览</dt><dd>走势概览、经营分析、行业对比、财务趋势、估值与分红在同一研报页内纵向展开，顶部吸顶锚点可快速跳转。</dd>
          <dt>停牌与换手</dt><dd>已核实停牌日不造 K 线、不打断连续均线，仅定位当天提示。流通 A 股换手率缺股本依据时留空不补零。</dd>
          <dt>总市值与估值</dt><dd>不复权收盘价 × 当日生效总股本，财务分母取收盘时已公开财报，事后公告确认股本仅用于历史复盘。</dd></dl>`
      : `<h3>标的查询 · 单只 ETF 口径说明</h3><dl>
          <dt>共源日值</dt><dd>与「大资金动向」共用 etf_daily_fact，盘后场内行情先到时净值、折溢价与规模保留上一有效日并轻标日期，不清空页面。</dd>
          <dt>份额与折算</dt><dd>净申赎估算 = 可比份额差 × 同日人民币净值；已核实折算日在主图以垂直虚线标注。</dd></dl>`;
  }

  function renderDetail() {
    disposeAllCharts();
    const sec = SEC_MAP.get(state.selectedSid);
    renderHeader();
    renderIdentity(sec);
    renderUncached(sec);
    if (sec.cached) {
      if (sec.kind === 'stock') renderStockSinglePage(sec);
      else renderEtfSinglePage(sec);
    }
    renderNotes(sec);
  }

  function renderAll() {
    renderRail();
    renderJobPill();
    renderDetail();
  }

  function selectSecurity(sid, { keepReturn = false } = {}) {
    if (!SEC_MAP.has(sid)) return;
    if (!keepReturn) state.returnStack = null;
    state.selectedSid = sid;
    state.recent = [sid, ...state.recent.filter(x => x !== sid)].slice(0, 12);
    state.stockPinned = null; state.stockVisible = null; state.peerShowAll = false;
    state.etfPinned = null; state.etfVisible = null;
    renderAll();
    window.scrollTo({ top: 0 });
  }
  function jumpToSecurity(sid, fromInfo) { state.returnStack = fromInfo; selectSecurity(sid, { keepReturn: true }); }
  function toggleFavorite(sid) {
    state.favorites = state.favorites.includes(sid) ? state.favorites.filter(x => x !== sid) : [sid, ...state.favorites];
    renderRail();
    if (state.selectedSid === sid) renderIdentity(SEC_MAP.get(sid));
  }

  function bindEvents() {
    $('rail-toggle').addEventListener('click', () => {
      state.railCollapsed = !state.railCollapsed;
      renderRail();
      setTimeout(() => chartRegistry.forEach(c => c.inst?.resize()), 30);
    });
    $('sq-search').addEventListener('input', e => { state.query = e.target.value; renderRail(); });
    $('sq-search-clear').addEventListener('click', () => { state.query = ''; $('sq-search').value = ''; $('sq-search').focus(); renderRail(); });
    $('rail-list-tabs').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.railTab = b.dataset.ltab; renderRail(); }));
    $('rail-kind-filter').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { state.railKind = b.dataset.kind; renderRail(); }));
    $('refresh-catalog-btn').addEventListener('click', () => runSimulatedJob({ title: '更新沪深目录', items: [{ name: '麦蕊 A 股目录' }, { name: '麦蕊 ETF 目录' }] }));
    $('rail-list').addEventListener('click', e => {
      const star = e.target.closest('button[data-fav-sid]');
      if (star) { toggleFavorite(star.dataset.favSid); return; }
      const row = e.target.closest('button[data-select-sid]');
      if (row) selectSecurity(row.dataset.selectSid);
    });
    $('return-btn').addEventListener('click', () => { if (!state.returnStack) return; const t = state.returnStack.sid; state.returnStack = null; selectSecurity(t); });
    $('notes-toggle').addEventListener('change', () => renderNotes(SEC_MAP.get(state.selectedSid)));
    $('job-pill-open').addEventListener('click', openJobDialog);
    $('job-pill-action').addEventListener('click', () => {
      if (!state.job) return;
      if (state.job.status === 'running') { clearTimeout(jobTimer); state.job = null; renderJobPill(); toast('已取消任务'); }
      else runSimulatedJob({ title: `重试 · ${state.job.title}`, items: state.job.items.filter(x => x.status === 'failed') });
    });
    document.querySelectorAll('[data-close-dialog]').forEach(b => b.addEventListener('click', () => $(b.dataset.closeDialog).close()));
    document.addEventListener('click', e => document.querySelectorAll('details.tool-popover[open]').forEach(d => { if (!d.contains(e.target)) d.open = false; }));
    document.addEventListener('keydown', e => {
      if (document.querySelector('dialog[open]')) return;
      const inField = e.target instanceof HTMLElement && e.target.closest('input, select, textarea');
      if (e.key === '/' && !inField) { e.preventDefault(); if (state.railCollapsed) { state.railCollapsed = false; renderRail(); } $('sq-search').focus(); return; }
      if (e.key === 'Escape') {
        document.querySelectorAll('details.tool-popover[open]').forEach(d => { d.open = false; });
        const sec = SEC_MAP.get(state.selectedSid);
        if (sec.kind === 'stock' && state.stockPinned) { state.stockPinned = null; renderStockChartSection(sec); renderStockValuationSection(sec); }
        if (sec.kind === 'etf' && state.etfPinned) { state.etfPinned = null; renderEtfChartAndFlow(sec); }
        return;
      }
      if (inField || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
      const sec = SEC_MAP.get(state.selectedSid);
      if (sec.kind === 'stock' && state.stockPinned) {
        e.preventDefault();
        const dates = aggregateBars(STOCK_DATA.get(sec.sid).daily, state.stockPeriod).map(b => b.date);
        const cur = dates.indexOf(state.stockPinned);
        if (cur >= 0) {
          state.stockPinned = dates[Math.max(state.stockVisible.start, Math.min(state.stockVisible.end, cur + (e.key === 'ArrowRight' ? 1 : -1)))];
          renderStockChartSection(sec); renderStockValuationSection(sec);
        }
      } else if (sec.kind === 'etf' && state.etfPinned) {
        e.preventDefault();
        const dates = ETF_DATA.get(sec.sid).rows.map(r => r.date);
        const cur = dates.indexOf(state.etfPinned);
        if (cur >= 0) {
          state.etfPinned = dates[Math.max(state.etfVisible.start, Math.min(state.etfVisible.end, cur + (e.key === 'ArrowRight' ? 1 : -1)))];
          renderEtfChartAndFlow(sec);
        }
      }
    });
  }

  initNav();
  const qp = new URLSearchParams(location.search);
  const findByQuery = (raw, kind) => {
    if (!raw) return null;
    const key = raw.trim().toUpperCase();
    return SECURITIES.find(s => (!kind || s.kind === kind) && (s.sid.toUpperCase() === key || s.code === key))?.sid || null;
  };
  const initSid = findByQuery(qp.get('sid'))
    || (qp.has('etf') ? (findByQuery(qp.get('etf'), 'etf') || SECURITIES.find(s => s.kind === 'etf')?.sid) : null)
    || findByQuery(qp.get('stock'), 'stock');
  if (initSid && SEC_MAP.has(initSid)) state.selectedSid = initSid;
  if (qp.get('div') === 'plans' || qp.get('div') === 'yield') state.divView = qp.get('div');
  bindEvents();
  renderAll();
}());
