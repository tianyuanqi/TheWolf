/* 行情总览驾驶舱：四指数卡与主图统一区间 + 固定高度单击锁定 + 锚点/自选下拉 + 成交额分位与国家队动向稳态双卡 */
(function () {
  'use strict';
  const data = window.WolfMock;
  const math = window.WolfMarketMath;
  const ma = window.WolfMA;
  const fundConfig = window.WolfFundPoolConfig;
  const fundMath = window.WolfFundMath;
  const $ = id => document.getElementById(id);

  $('overview-ma-settings').innerHTML = ma.settings([
    { id: 'price-ma-controls', label: '价格均线' },
    { id: 'activity-ma-controls', label: '成交额均线' }
  ]);

  // 国家队动向：首页固定绑定单个指定观察池（默认 4 只宽基核心池），中远期多池扩展互不干扰
  const fourScenario = fundConfig.scenarios.find(s => s.id === fundConfig.initialScenario);
  const fourData = data.fundPools.find(p => p.id === fourScenario.id);
  const fundModel = fundMath.createModel(fundConfig, fourScenario, fourData);
  const ntEvalByDate = new Map();
  fourData.calendar.forEach(date => { ntEvalByDate.set(date, fundModel.evaluate(date, 'current', '')); });

  const marketByDate = new Map(data.market.bars.map((bar, idx) => [bar.date, { ...bar, idx }]));
  const indices = data.indices;

  const ANCHOR_STORE_KEY = 'thewolf.design.overview.anchors.v1';
  function buildDefaultAnchors() {
    const base = indices[0];
    const r = math.range(base.bars, '12');
    const slice = base.bars.slice(r.start, r.end + 1);
    const lowBar = slice.reduce((a, b) => b.close < a.close ? b : a);
    const highBar = slice.reduce((a, b) => b.close > a.close ? b : a);
    const out = {};
    indices.forEach(idx => { out[idx.code] = { low: lowBar.date, high: highBar.date }; });
    return out;
  }
  function loadAnchors() {
    try {
      const raw = localStorage.getItem(ANCHOR_STORE_KEY);
      if (!raw) return buildDefaultAnchors();
      const parsed = JSON.parse(raw);
      const out = {};
      indices.forEach(idx => {
        const e = parsed?.[idx.code];
        out[idx.code] = {
          low: typeof e?.low === 'string' ? e.low : null,
          high: typeof e?.high === 'string' ? e.high : null
        };
      });
      return out;
    } catch { return buildDefaultAnchors(); }
  }
  function saveAnchors() {
    try { localStorage.setItem(ANCHOR_STORE_KEY, JSON.stringify(state.anchors)); } catch { /* 忽略 file:// 限制 */ }
  }

  const state = {
    selected: indices[0].code,
    period: 'day',
    rangeKey: '12', // '1' | '3' | '6' | '12' | null (自选/缩放)
    midLayer: 'market-amount',
    showNtSubchart: true,
    syncAnchors: true,
    anchors: loadAnchors(),
    pinnedDate: null,
    pctMode: '1y',
    pctCustom: { start: math.monthsBefore(data.asOf, 12), end: data.asOf },
    priceMA: new Set([5, 10, 20, 30, 250]),
    midMA: new Set([5, 10]),
    bars: [],
    visible: { start: 0, end: 0 },
    customDates: null,
    cursor: 0
  };

  let chart;
  let toastTimer;

  const selectedIndex = () => indices.find(i => i.code === state.selected) || indices[0];
  const periodLabel = () => ({ day: '日', week: '周', month: '月' })[state.period];
  const number = (v, d = 2) => Number.isFinite(v) ? v.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const signClass = v => !Number.isFinite(v) || Math.abs(v) < 0.00005 ? 'flat' : v > 0 ? 'up' : 'down';
  const percent = v => !Number.isFinite(v) ? '—' : `${Math.abs(v) < 0.00005 ? '' : v > 0 ? '+' : '−'}${Math.abs(v * 100).toFixed(2)}%`;
  const signedYi = v => !Number.isFinite(v) ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${number(Math.abs(v) / 1e8)}`;
  const amountText = v => !Number.isFinite(v) ? '—' : v >= 1e12 ? `${number(v / 1e12)} 万亿` : `${number(v / 1e8, 0)} 亿`;
  const fontSize = token => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--text-' + token));
  const color = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const announce = msg => {
    $('toast').textContent = msg;
    $('toast').hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3800);
  };
  const setPressed = (id, attr, val) => {
    $(id).querySelectorAll('button[data-' + attr + ']').forEach(b => b.setAttribute('aria-pressed', String(b.dataset[attr] === val)));
  };

  function indexCloseOn(code, date) {
    if (!date) return null;
    const idx = indices.find(i => i.code === code);
    const bar = idx?.bars.find(b => b.date === date);
    return bar && Number.isFinite(bar.close) && bar.close > 0 ? bar.close : null;
  }

  /** 当前主图显示区间的精确起止日及短标签（顶部四张指数卡共享同一窗口）。 */
  function activeVisibleDates() {
    const startBar = state.bars[state.visible.start] || state.bars[0];
    const endBar = state.bars[state.visible.end] || state.bars.at(-1);
    const startDate = startBar?.from || startBar?.date || data.indices[0].bars[0].date;
    const endDate = endBar?.date || data.asOf;
    const presetNames = { '1': '1月', '3': '3月', '6': '6月', '12': '1年' };
    const label = state.rangeKey ? presetNames[state.rangeKey] : '区间';
    return { startDate, endDate, label };
  }

  // ---------- 四指数横向定位卡 ----------
  function sparkline(values, trend) {
    if (values.length < 2) return '';
    const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
    const pts = values.map((v, i) => `${(i / Math.max(1, values.length - 1) * 74 + 2).toFixed(1)},${(20 - (v - min) / span * 17).toFixed(1)}`).join(' ');
    return `<svg class="idx-spark" viewBox="0 0 78 22" aria-hidden="true"><polyline points="${pts}" stroke="${color(signClass(trend))}" stroke-width="1.5" stroke-linejoin="round" fill="none"/></svg>`;
  }

  function renderIndexCards() {
    const win = activeVisibleDates();
    $('index-cards').innerHTML = indices.map(item => {
      const latest = item.bars.at(-1);
      const prev = item.bars.at(-2);
      const daily = math.change(latest?.close, prev?.close);
      const slice = item.bars.filter(b => b.date >= win.startDate && b.date <= win.endDate);
      const winChg = slice.length >= 2 ? math.change(slice.at(-1).close, slice[0].close) : null;
      const sparkVals = slice.map(b => b.close);

      const active = item.code === state.selected;
      const anc = state.anchors[item.code] || {};
      const lowC = indexCloseOn(item.code, anc.low);
      const highC = indexCloseOn(item.code, anc.high);
      const lowRet = Number.isFinite(latest?.close) && Number.isFinite(lowC) ? (latest.close - lowC) / lowC : null;
      const highRet = Number.isFinite(latest?.close) && Number.isFinite(highC) ? (latest.close - highC) / highC : null;

      return `<button type="button" class="idx-card${active ? ' selected' : ''}" data-code="${item.code}" aria-pressed="${active}">
        <div class="idx-card-top">
          <div class="idx-name-block"><span class="idx-name">${item.name}</span><span class="idx-code numeric">${item.code}</span></div>
          ${sparkline(sparkVals, winChg)}
        </div>
        <div class="idx-card-mid">
          <strong class="idx-close numeric">${number(latest?.close)}</strong>
          <span class="idx-chg numeric ${signClass(daily)}">${percent(daily)}</span>
          <span class="idx-win-chg numeric" title="与主图同期：${win.startDate} 至 ${win.endDate}">${win.label} <b class="${signClass(winChg)}">${percent(winChg)}</b></span>
        </div>
        <div class="idx-card-anchors numeric">
          <span>距起点 <b class="${signClass(lowRet)}">${percent(lowRet)}</b></span>
          <span>距高点 <b class="${signClass(highRet)}">${percent(highRet)}</b></span>
        </div>
      </button>`;
    }).join('');
  }

  // ---------- 全市场成交额历史分位（稳态最新收盘） ----------
  function computePercentileWindow() {
    const all = data.market.bars;
    const endDate = state.pctMode === 'custom' ? state.pctCustom.end : data.asOf;
    let startDate, shortLabel;
    if (state.pctMode === '1y') {
      startDate = math.monthsBefore(endDate, 12);
      shortLabel = '近1年分位';
    } else if (state.pctMode === '3y') {
      startDate = math.monthsBefore(endDate, 36);
      shortLabel = '近3年分位';
    } else if (state.pctMode === 'anchor') {
      const lowDate = state.anchors[state.selected]?.low;
      if (lowDate && lowDate <= endDate) {
        startDate = lowDate;
        shortLabel = `自${lowDate.slice(2)}起分位`;
      } else {
        startDate = math.monthsBefore(endDate, 12);
        shortLabel = '近1年分位';
      }
    } else {
      startDate = state.pctCustom.start;
      shortLabel = `${startDate.slice(2)}起分位`;
    }
    const sample = all.filter(b => b.date >= startDate && b.date <= endDate && Number.isFinite(b.amount));
    const current = sample.at(-1);
    if (!sample.length || !current) return { shortLabel, sample: [], current: null };
    const sorted = sample.map(b => b.amount).sort((a, b) => a - b);
    const quantile = q => sorted[Math.max(0, Math.min(sorted.length - 1, Math.floor((sorted.length - 1) * q)))];
    const p20 = quantile(0.20), p80 = quantile(0.80);
    const maxBar = sample.reduce((a, b) => b.amount > a.amount ? b : a);
    const minBar = sample.reduce((a, b) => b.amount < a.amount ? b : a);
    const avg = sample.reduce((s, b) => s + b.amount, 0) / sample.length;
    const pct = (sample.filter(b => b.amount <= current.amount).length / sample.length) * 100;
    const curIdx = marketByDate.get(current.date)?.idx ?? -1;
    let ratio20 = null;
    if (curIdx >= 20) {
      const prev20 = all.slice(curIdx - 20, curIdx);
      if (prev20.every(b => Number.isFinite(b.amount))) {
        const avg20 = prev20.reduce((s, b) => s + b.amount, 0) / 20;
        if (avg20 > 0) ratio20 = current.amount / avg20;
      }
    }
    return { startDate, endDate, shortLabel, sample, current, pct, p20, p80, maxBar, minBar, avg, ratio20 };
  }

  function renderPercentileCard() {
    setPressed('pct-mode', 'pct', state.pctMode);
    const anchorLow = state.anchors[state.selected]?.low;
    $('pct-from-anchor').disabled = !anchorLow;
    $('pct-custom-bar').hidden = state.pctMode !== 'custom';
    const first = data.market.bars[0].date, last = data.market.bars.at(-1).date;
    $('pct-start').min = first; $('pct-start').max = last;
    $('pct-end').min = first; $('pct-end').max = last;
    $('pct-start').value = state.pctCustom.start;
    $('pct-end').value = state.pctCustom.end;

    const info = computePercentileWindow();
    $('pct-range-short').textContent = info.shortLabel;
    if (!info.current) {
      $('pct-value').textContent = '—';
      $('pct-tag').textContent = '无完整样本';
      $('pct-fill').style.width = '0%';
      $('pct-marker').style.left = '0%';
      return info;
    }
    $('pct-value').textContent = `${info.pct.toFixed(1)}%`;
    const tag = $('pct-tag');
    if (info.pct >= 80) { tag.textContent = '放量高位 ≥80%'; tag.className = 'pct-tag pct-tag-high'; }
    else if (info.pct <= 20) { tag.textContent = '缩量低位 ≤20%'; tag.className = 'pct-tag pct-tag-low'; }
    else { tag.textContent = '常态 20%–80%'; tag.className = 'pct-tag'; }
    const clamped = Math.max(0, Math.min(100, info.pct));
    $('pct-fill').style.width = `${clamped}%`;
    $('pct-marker').style.left = `${clamped}%`;
    $('pct-today').textContent = amountText(info.current.amount);
    $('pct-ratio20').textContent = info.ratio20 ? `${info.ratio20.toFixed(2)}x` : '—';
    $('pct-avg').textContent = amountText(info.avg);
    $('pct-window-days').textContent = `${info.sample.length}日`;
    $('pct-p80').textContent = amountText(info.p80);
    $('pct-p20').textContent = amountText(info.p20);
    $('pct-max').textContent = amountText(info.maxBar.amount);
    $('pct-max-date').textContent = info.maxBar.date.slice(2);
    $('pct-min').textContent = amountText(info.minBar.amount);
    $('pct-min-date').textContent = info.minBar.date.slice(2);
    return info;
  }

  // ---------- 国家队动向卡（稳态最新收盘；超 4 只时展示前 4 只 + 其余合计防撑爆首屏） ----------
  function renderNationalTeamCard() {
    const latestDate = fourData.asOf;
    const ev = ntEvalByDate.get(latestDate);
    const c5 = fundModel.cumulative(latestDate, 5, 'current', '');
    const c20 = fundModel.cumulative(latestDate, 20, 'current', '');
    $('nt-asof-tag').textContent = `${latestDate} 收盘`;

    const fill = (id, val) => {
      const el = $(id);
      el.className = `numeric ${signClass(val)}`;
      el.innerHTML = Number.isFinite(val) ? `${signedYi(val)}<small>亿</small>` : '—';
    };
    fill('nt-day', ev?.amount);
    fill('nt-5d', c5);
    fill('nt-20d', c20);
    $('nt-valid').textContent = ev ? `${ev.validCount}/${ev.enabledCount} 只` : '—';

    const allItems = ev?.items || [];
    $('nt-member-head-label').textContent = allItems.length > 4
      ? `当日绝对变动前 4 只（共 ${allItems.length} 只）`
      : `${allItems.length} 只宽基 ETF 当日拆解`;
    const rows = allItems.length > 4
      ? [...allItems].sort((a, b) => Math.abs(b.row?.flow || 0) - Math.abs(a.row?.flow || 0))
      : allItems;
    const topItems = rows.slice(0, 4);
    const restItems = rows.slice(4);
    const restValid = restItems.filter(it => it.status === '有效' && Number.isFinite(it.row?.flow));
    const restFlow = restItems.length && restValid.length === restItems.length
      ? restValid.reduce((s, it) => s + it.row.flow, 0)
      : null;
    const maxAbs = Math.max(
      1e8,
      ...topItems.map(it => Math.abs(it.row?.flow || 0)),
      Number.isFinite(restFlow) ? Math.abs(restFlow) : 0
    );

    const renderRow = (labelHtml, title, flow) => {
      const pctW = Number.isFinite(flow) ? Math.min(50, (Math.abs(flow) / maxAbs) * 48) : 0;
      const cls = signClass(flow);
      return `<div class="nt-member-row">
        <span class="nt-m-name" title="${title}">${labelHtml}</span>
        <span class="nt-m-track"><i class="nt-m-mid"></i>${pctW > 0 ? `<i class="nt-m-bar ${cls}" style="width:${pctW.toFixed(1)}%"></i>` : ''}</span>
        <span class="nt-m-val numeric ${cls}">${Number.isFinite(flow) ? `${signedYi(flow)}亿` : '—'}</span>
      </div>`;
    };

    const html = topItems.map(it => renderRow(
      `${it.member.trackingIndex}<small class="numeric">${it.member.code}</small>`,
      it.member.name,
      it.status === '有效' ? it.row.flow : null
    ));
    if (restItems.length) {
      html.push(renderRow(`其余 ${restItems.length} 只合计`, `其余 ${restItems.length} 只观察池 ETF 合计`, restFlow));
    }
    $('nt-member-rows').innerHTML = html.join('');
  }

  // ---------- 锚点下拉面板 & 固定高度读数/锁定条 ----------
  function applyAnchorChange(slot, dateOrNull) {
    const targets = state.syncAnchors ? indices.map(i => i.code) : [state.selected];
    targets.forEach(code => {
      if (!state.anchors[code]) state.anchors[code] = { low: null, high: null };
      state.anchors[code][slot] = dateOrNull;
    });
    saveAnchors();
    renderIndexCards();
    renderAnchorPopover();
    renderPercentileCard();
    drawChart();
    const slotName = slot === 'low' ? '起点' : '高点';
    if (dateOrNull) {
      announce(state.syncAnchors
        ? `已将 ${dateOrNull} 设为「${slotName}」并同步四条指数（各取当日收盘价）。`
        : `已将 ${dateOrNull} 设为 ${selectedIndex().name} 的「${slotName}」。`);
    } else {
      announce(state.syncAnchors ? `已清除四条指数的「${slotName}」。` : `已清除 ${selectedIndex().name} 的「${slotName}」。`);
    }
  }

  function renderAnchorPopover() {
    const code = state.selected;
    const entry = state.anchors[code] || { low: null, high: null };
    const latestClose = selectedIndex().bars.at(-1)?.close;
    const first = selectedIndex().bars[0].date, last = selectedIndex().bars.at(-1).date;
    $('anchor-sync-all').checked = state.syncAnchors;

    const count = (entry.low ? 1 : 0) + (entry.high ? 1 : 0);
    $('anchor-summary-label').textContent = count ? `锚点 (${count}) ▾` : '锚点 ▾';
    $('anchor-popover').classList.toggle('has-active', count > 0);

    for (const slot of ['low', 'high']) {
      const date = entry[slot];
      const baseClose = indexCloseOn(code, date);
      const ret = Number.isFinite(latestClose) && Number.isFinite(baseClose) ? (latestClose - baseClose) / baseClose : null;
      const inp = $('pop-' + slot + '-date');
      inp.min = first; inp.max = last; inp.value = date || '';
      const retEl = $('pop-' + slot + '-return');
      retEl.textContent = date ? (baseClose ? `收 ${number(baseClose)} · ${percent(ret)}` : '无收盘价') : '未设置';
      retEl.className = `numeric ${signClass(ret)}`;
      $('pop-' + slot + '-clear').disabled = !date;
    }
  }

  function pinnedBarIndex() {
    if (!state.pinnedDate) return -1;
    let idx = state.bars.findIndex(b => b.date === state.pinnedDate);
    if (idx < 0 && state.period !== 'day') idx = state.bars.findIndex(b => b.from <= state.pinnedDate && state.pinnedDate <= b.date);
    return idx;
  }

  function renderPinBar(hoverIdx) {
    const pIdx = pinnedBarIndex();
    const isPinned = pIdx >= 0;
    const idx = isPinned ? pIdx : (Number.isInteger(hoverIdx) ? hoverIdx : state.cursor);
    const safeIdx = Math.max(0, Math.min(state.bars.length - 1, idx));
    const bar = state.bars[safeIdx];
    $('pin-bar').dataset.pinned = isPinned ? 'true' : 'false';
    if (!bar) return;
    const prev = state.bars[safeIdx - 1];
    const chg = math.change(bar.close, prev?.close);
    const mkt = marketByDate.get(bar.date);
    const nt = ntValueForBar(bar);
    const head = isPinned
      ? `<span class="pin-tag">● 已锁定 ${bar.date}</span>`
      : `<span class="pin-date-muted">${bar.date}</span>`;
    $('pin-bar-info').innerHTML = `
      ${head}
      <span>收 <strong>${number(bar.close)}</strong> <b class="${signClass(chg)}">${percent(chg)}</b></span>
      <span>全市场 <strong>${mkt ? amountText(mkt.amount) : '—'}</strong></span>
      <span>国家队 <strong class="${signClass(nt?.amount)}">${nt ? signedYi(nt.amount) + '亿' : '—'}</strong></span>`;
  }

  function renderMaStrip(index) {
    const pIdx = pinnedBarIndex();
    const idx = pIdx >= 0 ? pIdx : Math.max(0, Math.min(state.bars.length - 1, index));
    const bar = state.bars[idx];
    if (!bar) return;
    state.cursor = idx;
    renderPinBar(idx);
    const unit = periodLabel();
    const midField = state.midLayer === 'index-volume' ? 'volume' : 'amount';
    const midDiv = state.midLayer === 'index-volume' ? 1e4 : 1e8;
    const midUnit = state.midLayer === 'index-volume' ? '万股' : '亿';
    const midBars = getMidBars();
    $('overview-ma-readout').innerHTML = `
      <span class="ma-values">${ma.readout(state.bars, idx, state.priceMA, 'close', 1, unit)}</span>
      <span class="ma-values"><b>${state.midLayer === 'index-volume' ? '成交量' : '成交额'}(${midUnit})</b> ${ma.readout(midBars, idx, state.midMA, midField, midDiv, unit)}</span>`;
  }

  // ---------- 三联主图 ----------
  function getMidBars() {
    if (state.midLayer !== 'market-amount') return state.bars;
    return math.aggregate(data.market.bars, state.period);
  }

  function ntValueForBar(bar) {
    if (state.period === 'day') {
      const ev = ntEvalByDate.get(bar.date);
      return ev && Number.isFinite(ev.amount) ? { value: ev.amount / 1e8, amount: ev.amount, validCount: ev.validCount, enabledCount: ev.enabledCount } : null;
    }
    const days = data.market.bars.filter(d => d.date >= bar.from && d.date <= bar.date).map(d => d.date);
    if (!days.length) return null;
    const evs = days.map(d => ntEvalByDate.get(d));
    if (evs.some(e => !e || e.partial || !Number.isFinite(e.amount))) return null;
    const total = evs.reduce((s, e) => s + e.amount, 0);
    return { value: total / 1e8, amount: total, validCount: evs.at(-1).validCount, enabledCount: evs.at(-1).enabledCount };
  }

  function renderMAControls() {
    const unit = periodLabel();
    $('nt-subchart-toggle').checked = state.showNtSubchart;
    $('detail-chart').classList.toggle('no-nt', !state.showNtSubchart);
    $('price-ma-controls').innerHTML = ma.controls(state.priceMA, state.bars.length, 'price', unit);
    const midKind = state.midLayer === 'index-volume' ? 'volume' : 'amount';
    const activityLegend = $('activity-ma-controls')?.closest('fieldset')?.querySelector('legend');
    if (activityLegend) activityLegend.textContent = midKind === 'volume' ? '成交量均线' : '成交额均线';
    $('activity-ma-controls').innerHTML = ma.controls(state.midMA, state.bars.length, midKind, unit);
  }

  function rangeForCurrentBars() {
    if (state.rangeKey) return math.range(state.bars, state.rangeKey);
    if (!state.customDates) return math.range(state.bars, '12');
    let start = state.bars.findIndex(b => b.date >= state.customDates.start);
    let end = state.bars.findLastIndex(b => b.date <= state.customDates.end);
    start = Math.max(0, start);
    end = Math.max(start, end);
    return { start, end };
  }

  function syncRangeFields() {
    const first = state.bars[0].date, last = state.bars.at(-1).date;
    for (const id of ['range-start', 'range-end']) { $(id).min = first; $(id).max = last; }
    const sDate = state.bars[state.visible.start].date;
    const eDate = state.bars[state.visible.end].date;
    $('range-start').value = sDate;
    $('range-end').value = eDate;
    setPressed('range-control', 'range', state.rangeKey);
    const isCustom = !state.rangeKey;
    $('range-popover').classList.toggle('has-active', isCustom);
    $('range-custom-label').textContent = '自选 ▾';
    $('range-custom-label').title = isCustom ? `当前自选区间：${sDate} 至 ${eDate}` : '手动选择图表起止日期';
    $('chart-window-span').textContent = `当前同期窗口：${sDate} 至 ${eDate}`;
  }

  function anchorAndPinLines() {
    const entry = state.anchors[state.selected] || {};
    const lines = [];
    const barDates = new Set(state.bars.map(b => b.date));
    const addAnchor = (slot, label, lineColor) => {
      const date = entry[slot];
      const baseClose = indexCloseOn(state.selected, date);
      if (!date || !baseClose) return;
      lines.push({
        yAxis: baseClose,
        lineStyle: { color: lineColor, type: 'dashed', width: 1.15, opacity: 0.78 },
        label: {
          show: true, position: 'insideStartTop',
          formatter: `${label} ${date} · ${number(baseClose)}`,
          color: lineColor, fontSize: fontSize('xxs'),
          backgroundColor: color('surface'), padding: [1, 5], borderRadius: 2
        }
      });
      let xDate = barDates.has(date) ? date : null;
      if (!xDate && state.period !== 'day') {
        const hit = state.bars.find(b => b.from <= date && date <= b.date);
        if (hit) xDate = hit.date;
      }
      if (xDate) lines.push({ xAxis: xDate, lineStyle: { color: lineColor, type: 'dotted', width: 1.1, opacity: 0.5 }, label: { show: false } });
    };
    addAnchor('low', '起点', color('accent'));
    addAnchor('high', '高点', color('ma5'));

    const pIdx = pinnedBarIndex();
    if (pIdx >= 0) {
      const pDate = state.bars[pIdx].date;
      lines.push({
        xAxis: pDate,
        lineStyle: { color: color('accent'), type: 'solid', width: 1.5, opacity: 0.85 },
        label: { show: false }
      });
    }
    return lines;
  }

  function pinnedVerticalLineOnly() {
    const pIdx = pinnedBarIndex();
    if (pIdx < 0) return [];
    return [{ xAxis: state.bars[pIdx].date, lineStyle: { color: color('accent'), type: 'solid', width: 1.4, opacity: 0.75 }, label: { show: false } }];
  }

  function extremaMarks() {
    const ex = math.extrema(state.bars, state.visible.start, state.visible.end);
    if (!ex) return [];
    const align = bar => {
      const i = state.bars.findIndex(b => b.date === bar.date);
      const p = (i - state.visible.start) / Math.max(1, state.visible.end - state.visible.start);
      return p < 0.2 ? 'left' : p > 0.8 ? 'right' : 'center';
    };
    return [
      { name: '最高', coord: [ex.high.date, ex.high.high], label: { position: 'top', align: align(ex.high), formatter: '高 ' + number(ex.high.high) } },
      { name: '最低', coord: [ex.low.date, ex.low.low], label: { position: 'bottom', align: align(ex.low), formatter: '低 ' + number(ex.low.low) } }
    ];
  }

  function bindChartDateRangeWheel(host, chartInst, getDates, cfg) {
    const sliderZonePx = cfg.sliderZonePx ?? 28;
    const leftPad = cfg.leftPad ?? 18;
    const rightPad = cfg.rightPad ?? 62;
    const minSpanCfg = cfg.minSpan ?? 1;
    const pinchSensitivity = 0.0045;
    let accumX = 0;
    let lastHorizontalTs = 0;
    let pinch = null;
    let safariGesture = null;
    const resolveBound = (val, pct, dates, fallback) => {
      const last = dates.length - 1;
      if (typeof val === 'string') { const idx = dates.indexOf(val); if (idx >= 0) return idx; }
      if (typeof val === 'number' && Number.isFinite(val)) return Math.max(0, Math.min(last, Math.round(val)));
      if (typeof pct === 'number' && Number.isFinite(pct)) return Math.max(0, Math.min(last, Math.round((pct / 100) * last)));
      return fallback;
    };
    const clampWindow = (nextStartFloat, nextSpanFloat, minSpan, last) => {
      const span = Math.max(minSpan, Math.min(last, Math.round(nextSpanFloat)));
      const start = Math.max(0, Math.min(last - span, Math.round(nextStartFloat)));
      return [start, start + span];
    };
    const readCurrent = dates => {
      const dz = chartInst.getOption().dataZoom?.[0];
      if (!dz) return null;
      const last = dates.length - 1;
      const start = resolveBound(dz.startValue, dz.start, dates, 0);
      const end = Math.max(start, resolveBound(dz.endValue, dz.end, dates, last));
      return { start, end, span: end - start, last };
    };
    host.addEventListener('wheel', event => {
      const dates = getDates();
      if (!dates || dates.length < 2) return;
      const rect = host.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.width : 1;
      const dx = event.deltaX * scale, dy = event.deltaY * scale;
      const absX = Math.abs(dx), absY = Math.abs(dy);
      const inSliderZone = (event.clientY - rect.top) >= rect.height - sliderZonePx;
      const isPinch = event.ctrlKey && absY > 0;
      if (!isPinch && !inSliderZone && absY >= absX) return;
      const cur = readCurrent(dates);
      if (!cur) return;
      const { start, end, span, last } = cur;
      const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
      const minSpan = Math.min(minSpanCfg, last);
      const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - leftPad) / plotWidth));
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
    }, { passive: false });
    host.addEventListener('gesturestart', event => {
      const dates = getDates();
      if (!dates || dates.length < 2) return;
      const cur = readCurrent(dates);
      if (!cur) return;
      event.preventDefault();
      const rect = host.getBoundingClientRect();
      const plotWidth = Math.max(120, rect.width - leftPad - rightPad);
      const clientX = typeof event.clientX === 'number' ? event.clientX : rect.left + rect.width * 0.5;
      safariGesture = { start: cur.start, end: cur.end, ratio: Math.max(0, Math.min(1, (clientX - rect.left - leftPad) / plotWidth)) };
    }, { passive: false });
    host.addEventListener('gesturechange', event => {
      if (!safariGesture) return;
      const dates = getDates();
      if (!dates || dates.length < 2) return;
      const cur = readCurrent(dates);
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
    }, { passive: false });
    host.addEventListener('gestureend', event => {
      if (safariGesture) event.preventDefault();
      safariGesture = null;
    }, { passive: false });
  }

  function drawChart() {
    if (!window.echarts) return;
    if (!chart) {
      const host = $('detail-chart');
      chart = echarts.init(host, null, { renderer: 'canvas' });
      bindChartDateRangeWheel(host, chart, () => state.bars.map(b => b.date), { sliderZonePx: 28, leftPad: 18, rightPad: 62, minSpan: 1 });
    }
    chart.resize();

    const showNt = state.showNtSubchart;
    const totalH = $('detail-chart').clientHeight;
    const top = 12, bottom = 42;
    const avail = Math.max(240, totalH - top - bottom);
    let grids;
    if (showNt) {
      const gap1 = 26, gap2 = 25;
      const body = avail - gap1 - gap2;
      const h0 = Math.round(body * 0.54);
      const h1 = Math.round(body * 0.23);
      const h2 = Math.max(60, body - h0 - h1);
      grids = [
        { left: 18, right: 62, top, height: h0 },
        { left: 18, right: 62, top: top + h0 + gap1, height: h1 },
        { left: 18, right: 62, top: top + h0 + gap1 + h1 + gap2, height: h2 }
      ];
    } else {
      const gap1 = 28;
      const body = avail - gap1;
      const h0 = Math.round(body * 0.68);
      grids = [
        { left: 18, right: 62, top, height: h0 },
        { left: 18, right: 62, top: top + h0 + gap1, height: Math.max(68, body - h0) }
      ];
    }

    const lastGrid = grids.length - 1;
    const dates = state.bars.map(b => b.date);
    const midBars = getMidBars();
    const isMktAmt = state.midLayer === 'market-amount';
    const isVol = state.midLayer === 'index-volume';
    const midField = isVol ? 'volume' : 'amount';
    const midDiv = isVol ? 1e4 : 1e8;
    const pctInfo = isMktAmt && state.period === 'day' ? computePercentileWindow() : null;
    const pinVLine = pinnedVerticalLineOnly();

    const xAxis = grids.map((_, idx) => ({
      type: 'category', gridIndex: idx, data: dates, boundaryGap: true,
      axisLine: { show: true, lineStyle: { color: color('line') } },
      axisTick: { show: false },
      axisLabel: { show: idx === lastGrid, color: color('muted'), fontSize: fontSize('xxs'), hideOverlap: true, alignMinLabel: 'left', formatter: v => v.slice(2).replaceAll('-', '/') },
      splitLine: { show: false },
      axisPointer: { label: { show: idx === lastGrid && !state.pinnedDate, color: color('surface'), backgroundColor: color('muted') } }
    }));

    const yAxis = [
      {
        type: 'value', gridIndex: 0, scale: true, splitNumber: 4, position: 'right',
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: color('muted'), fontSize: fontSize('xxs'), formatter: v => v.toLocaleString('zh-CN', { maximumFractionDigits: 0 }) },
        splitLine: { show: true, lineStyle: { color: color('line'), type: 'dashed', opacity: 0.55 } },
        axisPointer: { label: { show: !state.pinnedDate, color: color('surface'), backgroundColor: color('muted'), formatter: p => number(p.value) } }
      },
      {
        type: 'value', gridIndex: 1, scale: false, splitNumber: 2, position: 'right',
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: color('muted'), fontSize: fontSize('xxs'), formatter: v => isMktAmt && v >= 10000 ? (v / 10000).toFixed(1) + '万' : v.toLocaleString('zh-CN', { maximumFractionDigits: 0 }) },
        splitLine: { show: true, lineStyle: { color: color('line'), type: 'dashed', opacity: 0.4 } },
        axisPointer: { label: { show: !state.pinnedDate, color: color('surface'), backgroundColor: color('muted'), formatter: p => number(p.value, 0) } }
      }
    ];

    const midMarkLines = [
      ...(pctInfo?.p80 && pctInfo?.p20 ? [
        {
          yAxis: Number((pctInfo.p80 / 1e8).toFixed(2)),
          lineStyle: { color: color('up'), type: 'dashed', width: 1.1, opacity: 0.72 },
          label: { show: true, position: 'insideStartTop', formatter: `80%高位 ${amountText(pctInfo.p80)}`, color: color('up'), fontSize: 9, backgroundColor: color('surface'), padding: [1, 4], borderRadius: 2 }
        },
        {
          yAxis: Number((pctInfo.p20 / 1e8).toFixed(2)),
          lineStyle: { color: color('down'), type: 'dashed', width: 1.1, opacity: 0.72 },
          label: { show: true, position: 'insideStartBottom', formatter: `20%缩量 ${amountText(pctInfo.p20)}`, color: color('down'), fontSize: 9, backgroundColor: color('surface'), padding: [1, 4], borderRadius: 2 }
        }
      ] : []),
      ...pinVLine
    ];

    const series = [
      {
        id: 'candles', name: selectedIndex().name, type: 'candlestick', xAxisIndex: 0, yAxisIndex: 0,
        data: state.bars.map(b => [b.open, b.close, b.low, b.high]),
        itemStyle: { color: color('up'), color0: color('down'), borderColor: color('up'), borderColor0: color('down'), borderColorDoji: color('flat'), borderWidth: 1 },
        barMaxWidth: 18,
        markPoint: { symbol: 'circle', symbolSize: 4, itemStyle: { color: color('muted') }, label: { color: color('muted'), fontSize: fontSize('xxs'), distance: 6 }, data: extremaMarks(), silent: true },
        markLine: { symbol: 'none', silent: true, data: anchorAndPinLines() }
      },
      ...ma.series(state.bars, state.priceMA, 'close', { prefix: 'price', unit: periodLabel() }),
      {
        id: 'mid-bars', name: isMktAmt ? '全市场成交额' : isVol ? '成交量' : '指数成交额',
        type: 'bar', xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 18,
        data: midBars.map((b, i) => {
          const val = Number.isFinite(b[midField]) ? Number((b[midField] / midDiv).toFixed(2)) : null;
          const idxBar = state.bars[i];
          const barColor = isMktAmt ? color('bar') : color(idxBar.close > idxBar.open ? 'up' : idxBar.close < idxBar.open ? 'down' : 'flat');
          return { value: val, itemStyle: { color: barColor, opacity: isMktAmt ? 0.72 : 0.48 } };
        }),
        markLine: midMarkLines.length ? { symbol: 'none', silent: true, data: midMarkLines } : undefined
      },
      ...ma.series(midBars, state.midMA, midField, { prefix: 'mid', axis: 1, divisor: midDiv, unit: periodLabel() })
    ];

    const subTitles = [
      {
        text: isMktAmt
          ? `全市场三市成交额（亿元）${pctInfo ? ` · 虚线为${pctInfo.shortLabel} 80% / 20%` : ''}`
          : isVol ? `${selectedIndex().name} 成交量（万股）` : `${selectedIndex().name} 成交额（亿元）`,
        left: 18, top: grids[1].top - 17,
        textStyle: { color: color('muted'), fontSize: fontSize('xxs'), fontWeight: 500 }
      }
    ];

    if (showNt) {
      yAxis.push({
        type: 'value', gridIndex: 2, scale: false, splitNumber: 2, position: 'right',
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: color('muted'), fontSize: fontSize('xxs'), formatter: v => (v > 0 ? '+' : '') + v.toFixed(0) },
        splitLine: { show: true, lineStyle: { color: color('line'), type: 'dashed', opacity: 0.4 } },
        axisPointer: { label: { show: !state.pinnedDate, color: color('surface'), backgroundColor: color('muted'), formatter: p => (p.value > 0 ? '+' : '') + number(p.value) } }
      });
      series.push({
        id: 'nt-flow', name: '国家队动向', type: 'bar', xAxisIndex: 2, yAxisIndex: 2, barMaxWidth: 18,
        data: state.bars.map(b => {
          const rec = ntValueForBar(b);
          if (!rec) return null;
          return { value: Number(rec.value.toFixed(2)), itemStyle: { color: color(rec.value > 0 ? 'up' : rec.value < 0 ? 'down' : 'flat'), opacity: 0.85 } };
        }),
        markLine: pinVLine.length ? { symbol: 'none', silent: true, data: pinVLine } : undefined
      });
      subTitles.push({
        text: '国家队动向 · 4 只宽基 ETF 净申赎估算（亿元 · 红申购 / 绿赎回）',
        left: 18, top: grids[2].top - 17,
        textStyle: { color: color('muted'), fontSize: fontSize('xxs'), fontWeight: 500 }
      });
    }

    const xAxisIndex = grids.map((_, i) => i);
    chart.setOption({
      animation: false, backgroundColor: 'transparent',
      textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      aria: { enabled: false },
      title: subTitles,
      grid: grids, xAxis, yAxis,
      axisPointer: { show: !state.pinnedDate, link: [{ xAxisIndex: 'all' }], lineStyle: { color: color('muted'), type: 'dashed', width: 1 } },
      tooltip: {
        show: !state.pinnedDate,
        trigger: 'axis', triggerOn: 'mousemove', confine: true, transitionDuration: 0,
        backgroundColor: color('surface'), borderColor: color('line'), padding: 9,
        textStyle: { color: color('text'), fontSize: 11 },
        axisPointer: { type: 'cross', crossStyle: { color: color('muted'), width: 1 } },
        formatter: params => {
          const found = params.find(p => p.seriesId === 'candles' || p.seriesId === 'mid-bars' || p.seriesId === 'nt-flow');
          if (!found) return '';
          const idx = found.dataIndex;
          const b = state.bars[idx];
          if (!b) return '';
          renderMaStrip(idx);
          const chg = math.change(b.close, state.bars[idx - 1]?.close);
          const mkt = marketByDate.get(b.date);
          const nt = ntValueForBar(b);
          return `<div style="line-height:1.6;">
            <strong>${b.date}</strong> · 收 <b>${number(b.close)}</b> (<span class="${signClass(chg)}">${percent(chg)}</span>)<br>
            开 ${number(b.open)} · 高 ${number(b.high)} · 低 ${number(b.low)}<br>
            全市场成交：<b>${mkt ? amountText(mkt.amount) : '—'}</b> · 国家队：<b class="${signClass(nt?.amount)}">${nt ? signedYi(nt.amount) + '亿' : '—'}</b><br>
            <span style="color:var(--muted);font-size:10px;">单击固定此交易日</span>
          </div>`;
        }
      },
      dataZoom: [
        {
          id: 'slider', type: 'slider', xAxisIndex, filterMode: 'filter', bottom: 4, height: 18, left: 18, right: 62,
          startValue: state.visible.start, endValue: state.visible.end, minValueSpan: 1,
          borderColor: color('line'), backgroundColor: color('sidebar'), fillerColor: color('accent-soft'),
          handleStyle: { color: color('surface'), borderColor: color('accent-line') }, moveHandleSize: 0,
          textStyle: { color: color('muted'), fontSize: 9 }, showDetail: false, brushSelect: false
        }
      ],
      series
    }, { notMerge: true });

    chart.off('datazoom');
    chart.on('datazoom', () => {
      const z = chart.getOption().dataZoom[0];
      const last = state.bars.length - 1;
      const decode = (v, f) => typeof v === 'number' ? Math.round(v) : typeof v === 'string' ? state.bars.findIndex(b => b.date === v) : Math.round(f / 100 * last);
      const start = Math.max(0, Math.min(last, decode(z.startValue, z.start)));
      const end = Math.max(start, Math.min(last, decode(z.endValue, z.end)));
      state.visible = { start, end };
      state.rangeKey = null;
      state.customDates = { start: state.bars[start].date, end: state.bars[end].date };
      syncRangeFields();
      renderIndexCards();
      chart.setOption({ series: [{ id: 'candles', markPoint: { data: extremaMarks() } }] });
    });

    chart.off('globalout');
    chart.on('globalout', () => {
      if (!state.pinnedDate) renderMaStrip(state.visible.end);
    });

    const zr = chart.getZr();
    zr.off('click');
    zr.on('click', event => {
      const px = [event.offsetX, event.offsetY];
      if (!grids.some((_, gi) => chart.containPixel({ gridIndex: gi }, px))) return;
      const coord = chart.convertFromPixel({ seriesIndex: 0 }, px);
      if (!Array.isArray(coord) || !Number.isFinite(coord[0])) return;
      const idx = Math.max(0, Math.min(state.bars.length - 1, Math.round(coord[0])));
      const clickedDate = state.bars[idx]?.date;
      if (!clickedDate) return;
      state.pinnedDate = state.pinnedDate === clickedDate ? null : clickedDate;
      renderPinBar();
      renderMaStrip(idx);
      drawChart();
    });
  }

  function renderDetail() {
    const item = selectedIndex();
    state.bars = math.aggregate(item.bars, state.period);
    state.visible = rangeForCurrentBars();
    state.cursor = state.visible.end;
    $('detail-title').textContent = item.name;
    $('detail-code').textContent = item.code;
    renderMAControls();
    renderAnchorPopover();
    renderPinBar();
    setPressed('period-control', 'period', state.period);
    syncRangeFields();
    renderIndexCards();
    drawChart();
    renderMaStrip(state.cursor);
  }

  // ---------- 浮层统一关闭与事件绑定 ----------
  document.addEventListener('click', e => {
    const closeBtn = e.target.closest('[data-close-popover]');
    if (closeBtn) closeBtn.closest('details').open = false;
    document.querySelectorAll('.tool-popover[open]').forEach(el => {
      if (!el.contains(e.target)) el.open = false;
    });
  });

  $('as-of').textContent = data.asOf;
  $('updated-at').textContent = data.updatedAt.slice(5, 16);
  $('update-button').addEventListener('click', () => announce('静态设计稿不联网；正式版此处触发行情总览更新。'));
  $('notes-toggle').addEventListener('change', e => {
    document.querySelectorAll('.data-notes').forEach(n => { n.hidden = !e.target.checked; });
  });

  $('index-cards').addEventListener('click', e => {
    const card = e.target.closest('.idx-card[data-code]');
    if (!card) return;
    state.selected = card.dataset.code;
    renderDetail();
  });

  $('pct-mode').addEventListener('click', e => {
    const btn = e.target.closest('[data-pct]');
    if (!btn || btn.disabled) return;
    state.pctMode = btn.dataset.pct;
    renderPercentileCard();
    drawChart();
  });
  $('pct-apply').addEventListener('click', () => {
    const s = $('pct-start').value, e = $('pct-end').value;
    if (!s || !e || s > e) { announce('起始日期不能晚于结束日期。'); return; }
    state.pctCustom = { start: s, end: e };
    renderPercentileCard();
    drawChart();
  });

  $('pin-set-low').addEventListener('click', () => { if (state.pinnedDate) applyAnchorChange('low', state.pinnedDate); });
  $('pin-set-high').addEventListener('click', () => { if (state.pinnedDate) applyAnchorChange('high', state.pinnedDate); });
  $('pin-clear').addEventListener('click', () => {
    state.pinnedDate = null;
    renderPinBar();
    renderMaStrip(state.visible.end);
    drawChart();
  });

  const snapToTradingDay = date => {
    if (!date) return null;
    const bars = selectedIndex().bars;
    const hit = bars.find(b => b.date >= date) || bars.at(-1);
    return hit?.date || null;
  };
  $('pop-low-date').addEventListener('change', e => applyAnchorChange('low', snapToTradingDay(e.target.value)));
  $('pop-high-date').addEventListener('change', e => applyAnchorChange('high', snapToTradingDay(e.target.value)));
  $('pop-low-clear').addEventListener('click', () => applyAnchorChange('low', null));
  $('pop-high-clear').addEventListener('click', () => applyAnchorChange('high', null));
  $('anchor-sync-all').addEventListener('change', e => {
    state.syncAnchors = e.target.checked;
    announce(state.syncAnchors ? '已开启：锚点修改将同步到四条指数。' : '已关闭同步：仅修改当前指数锚点。');
  });

  $('period-control').addEventListener('click', e => {
    const btn = e.target.closest('[data-period]');
    if (!btn) return;
    state.period = btn.dataset.period;
    renderDetail();
  });
  $('range-control').addEventListener('click', e => {
    const btn = e.target.closest('button[data-range]');
    if (!btn) return;
    state.rangeKey = btn.dataset.range;
    state.customDates = null;
    $('range-popover').open = false;
    renderDetail();
  });
  $('apply-range').addEventListener('click', () => {
    const s = $('range-start').value, e = $('range-end').value;
    const f = state.bars.findIndex(b => b.date >= s), l = state.bars.findLastIndex(b => b.date <= e);
    if (!s || !e || s > e || f < 0 || l < f) { announce('所选区间没有模拟数据。'); return; }
    state.rangeKey = null;
    state.customDates = { start: s, end: e };
    $('range-popover').open = false;
    renderDetail();
  });
  $('range-all-btn').addEventListener('click', () => {
    state.rangeKey = null;
    state.customDates = { start: state.bars[0].date, end: state.bars.at(-1).date };
    $('range-popover').open = false;
    renderDetail();
  });

  $('mid-layer').addEventListener('change', e => {
    state.midLayer = e.target.value;
    renderMAControls();
    drawChart();
    renderMaStrip(state.cursor);
  });
  $('nt-subchart-toggle').addEventListener('change', e => {
    state.showNtSubchart = e.target.checked;
    renderMAControls();
    requestAnimationFrame(() => drawChart());
  });
  function onMAChange(e) {
    const input = e.target.closest('[data-ma]');
    if (!input) return;
    const set = input.dataset.kind === 'price' ? state.priceMA : state.midMA;
    const n = Number(input.dataset.ma);
    if (input.checked) set.add(n); else set.delete(n);
    drawChart();
    renderMaStrip(state.cursor);
  }
  $('price-ma-controls').addEventListener('change', onMAChange);
  $('activity-ma-controls').addEventListener('change', onMAChange);

  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      document.querySelectorAll('.tool-popover[open]').forEach(el => { el.open = false; });
      if (state.pinnedDate) {
        state.pinnedDate = null;
        renderPinBar();
        renderMaStrip(state.visible.end);
        drawChart();
      }
      return;
    }
    if (state.pinnedDate && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      const cur = pinnedBarIndex();
      if (cur < 0) return;
      e.preventDefault();
      const next = Math.max(state.visible.start, Math.min(state.visible.end, cur + (e.key === 'ArrowRight' ? 1 : -1)));
      state.pinnedDate = state.bars[next].date;
      renderPinBar();
      renderMaStrip(next);
      drawChart();
    }
  });

  new ResizeObserver(() => { if (chart) drawChart(); }).observe($('detail-chart'));
  document.addEventListener('wolf-theme-change', () => { renderIndexCards(); drawChart(); });

  renderPercentileCard();
  renderNationalTeamCard();
  renderDetail();
}());
