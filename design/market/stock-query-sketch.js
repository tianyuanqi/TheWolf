/* 离线标的查询。个股与 ETF 共用选择、自选、最近浏览和页头。 */
(function () {
  'use strict';
  const data = window.WolfStockSketch, math = window.WolfMarketMath;
  const $ = id => document.getElementById(id);
  const escape = value => String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
  const number = value => Number.isFinite(value) ? value.toFixed(2) : '—';
  const signed = value => Number.isFinite(value) ? (value > 0 ? '+' : '') + number(value) : '—';
  const tone = value => !Number.isFinite(value) || value === 0 ? 'flat' : value > 0 ? 'up' : 'down';
  const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const demo = data.downloadDemo;
  const etfs = window.WolfEtfSketch.funds.map(fund => ({
    id: 'ETF-' + fund.member.code, code: fund.member.code, name: fund.member.name, fund
  }));
  const catalog = [...data.companies, demo.stock, ...etfs];
  const address = new URLSearchParams(location.search);
  const demoStoreKey = 'wolf.design.stock-query.download-demo.v1';
  const download = { saved: 'none', phase: 'idle', report: 'interim' };
  const phaseLabels = { downloading: '下载中', checking: '整理与校验中' };
  const downloadLabels = { none: '尚未下载数据', partial: '部分资料已就绪', complete: '本地资料已就绪', failed: '下载失败' };
  try {
    const saved = localStorage.getItem(demoStoreKey);
    if (['complete', 'partial', 'failed'].includes(saved)) download.saved = saved;
  } catch { /* 浏览器限制文件存储时，仅在本页保留演示状态。 */ }
  if (download.saved === 'partial') download.report = 'annual';
  const favoriteStoreKey = 'wolf.design.stock-query.favorites.v1';
  const favorite = { items: [], ready: false, busy: null, message: '', error: false, retry: null };
  loadFavorites();
  const recentStoreKey = 'wolf.design.stock-query.recent.v1';
  const recent = { ids: [], warning: '' };
  loadRecent();
  const etfLink = address.has('etf');
  const requested = address.get(etfLink ? 'etf' : 'stock');
  const linked = etfLink
    ? (requested === '' ? etfs[0] : etfs.find(item => item.code === requested || item.id === requested))
    : catalog.find(item => !item.fund && (item.id === requested || item.code === requested));
  const navigation = performance.getEntriesByType('navigation')[0];
  const restoring = navigation?.type === 'reload' || navigation?.type === 'back_forward' || history.state?.stockSketchSelection === true;
  const explicitSelection = requested !== null && (!restoring || !linked || (etfLink && !defaultInstrument()));
  const state = {
    id: explicitSelection ? linked?.id : defaultInstrument(),
    unknownInstrument: explicitSelection && !linked ? requested : null,
    searching: requested !== null || !favorite.items.length,
    period: 'day', months: '12', business: 'product', peer: 'cap', financePeriod: 'latest', financeQuarterly: false,
    finance: 'revenue', ma: new Set([5, 20]), stack: [], scroll: new Map(), cursor: 0
  };
  function instrument(id = state.id) {
    if (id === demo.stock.id && (download.saved === 'complete' || download.saved === 'partial')) return demo.details;
    return catalog.find(item => item.id === id);
  }
  function quoteRows(item) { return item?.fund?.rows ?? item?.bars; }
  function defaultInstrument() {
    if (!favorite.ready) return;
    const candidates = [...favorite.items.map(item => item.instrumentId), ...recent.ids];
    return candidates.find(id => quoteRows(instrument(id))?.length);
  }
  function loadRecent() {
    try {
      const ids = JSON.parse(localStorage.getItem(recentStoreKey) || '[]');
      if (!Array.isArray(ids)) throw new Error('最近浏览格式无效');
      recent.ids = [...new Set(ids)].filter(id => catalog.some(item => item.id === id)).slice(0, 10);
      recent.warning = '';
    } catch {
      recent.warning = '最近浏览暂时只能在当前页面记录。';
    }
  }
  function rememberVisit(id) {
    if (!recent.warning) loadRecent();
    recent.ids = [id, ...recent.ids.filter(previous => previous !== id)].slice(0, 10);
    if (recent.warning) return;
    try { localStorage.setItem(recentStoreKey, JSON.stringify(recent.ids)); }
    catch { recent.warning = '最近浏览暂时只能在当前页面记录。'; }
  }
  const lastBar = item => quoteRows(item).at(-1);
  const percentChange = (current, previous) => { const value = math.change(current, previous); return value === null ? null : value * 100; };
  const change = item => percentChange(lastBar(item).close, quoteRows(item).at(-2)?.close);
  const peerBatchFor = item => data.peerBatch.members.some(row => row.id === item.id) ? data.peerBatch : null;
  const safeDivide = (a, b) => Number.isFinite(a) && Number.isFinite(b) && b > 0 ? a / b : null;
  const marketCap = item => Number.isFinite(item.shares) && item.sharesAsOf === lastBar(item).date ? lastBar(item).close * item.shares : null;
  const peerMetrics = [
    { id: 'cap', name: '总市值', unit: '亿元', period: data.peerBatch.priceDate },
    { id: 'revenue', name: '营业总收入', unit: '亿元', period: data.peerBatch.financePeriod },
    { id: 'profit', name: '归母净利润', unit: '亿元', period: data.peerBatch.financePeriod },
    { id: 'change', name: '近5日涨幅', unit: '%', period: data.peerBatch.priceDate },
    { id: 'roe', name: '净资产收益率', unit: '%', period: data.peerBatch.financePeriod },
    { id: 'pe', name: '市盈率 TTM', unit: '倍', period: data.peerBatch.priceDate + ' · TTM 截至 ' + data.peerBatch.pePeriodEnd }
  ];
  const financeMetrics = [
    { id: 'revenue', name: '营业总收入', unit: '亿元' }, { id: 'profit', name: '归母净利润', unit: '亿元' },
    { id: 'recurringProfit', name: '扣非归母净利润', unit: '亿元' }, { id: 'roe', name: '加权净资产收益率', unit: '%', ratio: true },
    { id: 'netMargin', name: '销售净利率', unit: '%', ratio: true }, { id: 'grossMargin', name: '销售毛利率', unit: '%', ratio: true },
    { id: 'operatingCashPerShare', name: '每股经营现金流', unit: '元' }, { id: 'eps', name: '每股收益', unit: '元' }
  ];
  const priceChart = echarts.init($('sk-price-chart'));
  const financeChart = echarts.init($('sk-finance-chart'));
  let priceRows = [];

  function legacyEtfIds() {
    let previous = [];
    try { previous = JSON.parse(localStorage.getItem('thewolf.design.etf-query.favorites.v1') || '[]'); }
    catch { /* 仍可读取统一列表及旧入口传来的有效编号。 */ }
    const transferred = (address.get('legacyEtfFavorites') || '').split(',');
    return [...new Set([...(Array.isArray(previous) ? previous : []), ...transferred])].reverse()
      .map(oldId => etfs.find(item => item.fund.member.id === oldId)?.id).filter(Boolean);
  }
  /** 保留个股记录格式；旧 ETF 原型未保存加入时间，按原顺序并入一次。 */
  function readFavoriteRecord() {
    const raw = localStorage.getItem(favoriteStoreKey);
    const saved = raw === null ? { version: 1, items: [...data.watchlist] } : JSON.parse(raw);
    if (saved?.version !== 1 || !Array.isArray(saved.items)) throw new Error('收藏格式无效');
    const ids = new Set();
    const items = saved.items.map(item => {
      const entry = catalog.find(candidate => candidate.id === item?.instrumentId);
      const hasTime = typeof item?.addedAt === 'string' && Number.isFinite(Date.parse(item.addedAt));
      if (!entry || ids.has(entry.id) || !(hasTime || (entry.fund && item.addedAt === null))) throw new Error('收藏记录无效');
      ids.add(item.instrumentId);
      return { instrumentId: item.instrumentId, addedAt: item.addedAt };
    });
    const record = { ...saved, items };
    if (!record.legacyEtfsMerged) {
      const legacy = legacyEtfIds();
      if (legacy.length) {
        items.push(...legacy.filter(id => !ids.has(id)).map(instrumentId => ({instrumentId, addedAt: null})));
        record.legacyEtfsMerged = true;
        try { localStorage.setItem(favoriteStoreKey, JSON.stringify(record)); }
        catch { /* 保留可读记录，下次保存时一起写入。 */ }
      }
    }
    return record;
  }
  /** 读取失败保留内存记录供恢复，但界面不得把它冒充当前已加载的自选。 */
  function loadFavorites() {
    try {
      favorite.items = readFavoriteRecord().items;
      favorite.ready = true;
      favorite.error = false;
      favorite.message = '';
    } catch (error) {
      favorite.ready = false;
      favorite.error = true;
      favorite.message = '自选读取失败，已有收藏未被改动。请重试。';
    }
    favorite.retry = null;
  }
  const favoriteIds = () => favorite.ready ? favorite.items.map(item => item.instrumentId) : [];
  const isFavorite = id => favorite.ready && favorite.items.some(item => item.instrumentId === id);
  const starIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.3.9-4.55 4.45 1.07 6.3L12 17.4l-5.62 2.95 1.07-6.3L2.9 9.6l6.3-.9z"/></svg>';
  function favoriteButton(item, compact = false) {
    const selected = isFavorite(item.id), busy = favorite.busy === item.id;
    const action = selected ? '取消自选' : '加入自选';
    const label = busy ? '保存中…' : !favorite.ready ? '自选未加载' : selected ? '已自选' : '加入自选';
    return `<button type="button" class="sk-favorite${compact ? ' sk-favorite-icon' : ''}" data-favorite="${item.id}"${favorite.ready ? ` aria-pressed="${selected}"` : ''} aria-label="${escape(item.name)}：${favorite.ready ? action : '自选未加载'}" title="${favorite.ready ? action : '请先重试加载自选'}"${!favorite.ready || favorite.busy ? ' disabled' : ''}${busy ? ' aria-busy="true"' : ''}>${starIcon}${compact ? '' : `<span>${label}</span>`}</button>`;
  }
  function renderFavoriteFeedback() {
    $('sk-favorite-feedback').hidden = !favorite.message;
    $('sk-favorite-feedback').classList.toggle('sk-favorite-error', favorite.error);
    $('sk-favorite-message').textContent = favorite.message;
    $('sk-favorite-retry').hidden = !favorite.error;
    $('sk-favorite-retry').disabled = Boolean(favorite.busy);
  }
  /** 收藏只更新列表与身份区，不重画行情；重建按钮后保留键盘焦点。 */
  function renderFavoriteViews(previousFocus = null) {
    const active = document.activeElement;
    const focusedId = active?.dataset.favorite || (active === document.body ? previousFocus?.id : null);
    const region = active?.dataset.favorite ? (active.closest('#sk-identity') ? 'sk-identity' : 'sk-watch-rows') : previousFocus?.region;
    renderWatchlist();
    if (instrument()) renderIdentity();
    if (focusedId) {
      const target = $(region).querySelector(`[data-favorite="${focusedId}"]`);
      const fallback = $('sk-identity').querySelector(`[data-favorite="${focusedId}"]`) || $('sk-watch-heading');
      (target || fallback).focus({ preventScroll: true });
    }
  }
  /** 保存成功才提交界面状态；重试复用原意图，避免把“加入”误作“取消”。 */
  function saveFavorite(id, adding = !isFavorite(id)) {
    if (!favorite.ready || favorite.busy || !instrument(id)) return;
    const active = document.activeElement;
    const previousFocus = active?.dataset.favorite ? { id: active.dataset.favorite, region: active.closest('#sk-identity') ? 'sk-identity' : 'sk-watch-rows' } : null;
    favorite.busy = id;
    favorite.error = false;
    favorite.retry = null;
    favorite.message = `正在保存${instrument(id).name}的自选…`;
    renderFavoriteViews();
    // 先让浏览器绘制忙碌状态；不模拟网络请求或人为延迟。
    requestAnimationFrame(() => requestAnimationFrame(() => {
      try {
        const record = readFavoriteRecord();
        const latest = record.items;
        const existing = latest.some(item => item.instrumentId === id);
        const next = adding ? (existing ? latest : [{ instrumentId: id, addedAt: new Date().toISOString() }, ...latest]) : latest.filter(item => item.instrumentId !== id);
        localStorage.setItem(favoriteStoreKey, JSON.stringify({ ...record, items: next }));
        favorite.items = next;
        favorite.message = '';
      } catch (error) {
        favorite.error = true;
        favorite.retry = { id, adding };
        favorite.message = '保存失败，自选未改变。请重试。';
      }
      favorite.busy = null;
      renderFavoriteViews(previousFocus);
    }));
  }

  /** 百分比指标比较百分点，其余只在上期为正时计算同长度报告期同比。 */
  function growth(current, previous, metric) {
    if (!Number.isFinite(current) || !Number.isFinite(previous)) return null;
    return metric.ratio ? current - previous : previous > 0 ? (current / previous - 1) * 100 : null;
  }
  function growthText(row, metric) {
    const previous = row.previous?.[metric.id];
    const delta = growth(row[metric.id], previous, metric);
    if (delta !== null) return signed(delta) + (metric.ratio ? ' 个百分点' : '%');
    if (!Number.isFinite(row[metric.id])) return '缺少本期值';
    if (!Number.isFinite(previous)) return '缺少可比上年同期值';
    return previous === 0 ? '上年同期为零' : '上年同期为负';
  }
  function updatePressed(container, key, value) {
    $(container).querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset[key] === value)));
  }
  function renderWatchlist() {
    const term = $('sk-search').value.trim().toLowerCase();
    const items = state.searching ? catalog.filter(item => [
      item.id, item.code, item.name, item.fund?.member.trackingIndex, item.fund?.member.manager
    ].some(text => text?.toLowerCase().includes(term))) : favoriteIds().map(instrument);
    $('sk-watch-count').textContent = favorite.ready ? favorite.items.length : '—';
    $('sk-catalog-count').textContent = catalog.length;
    $('sk-watch-heading').setAttribute('aria-pressed', String(!state.searching));
    $('sk-show-catalog').setAttribute('aria-pressed', String(state.searching));
    $('sk-list-caption').innerHTML = state.searching && term ? `<span>搜索结果 · ${items.length}</span>`
      : `<span>${state.searching ? '名称 / 代码' : '按加入时间'}</span><span>最新价 / 涨跌幅</span>`;
    let empty = '<div class="sk-empty sk-watch-empty"><span class="sk-empty-star" aria-hidden="true">☆</span><strong>还没有自选</strong><p>收藏感兴趣的标的，<br>下次从这里继续查看。</p><button class="outline-button" data-find-stock>查找标的</button></div>';
    if (!favorite.ready && !state.searching) empty = '<div class="sk-empty sk-watch-empty"><strong>自选暂不可用</strong><p>请重试加载已有收藏。</p></div>';
    if (state.searching) empty = '<div class="sk-empty sk-watch-empty"><strong>没有匹配的标的</strong><p>试试其他名称或示例代码。</p></div>';
    $('sk-watch-rows').innerHTML = items.length ? items.map(entry => {
      const item = instrument(entry.id);
      const quote = quoteRows(item)?.length
        ? `<span class="sk-row-price ${tone(change(item))}" title="${lastBar(item).date} 收盘"><b>${lastBar(item).close.toFixed(item.fund ? 3 : 2)}</b><small>${signed(change(item))}%</small></span>`
        : `<small class="sk-pending-quote">${phaseLabels[download.phase] || (download.saved === 'failed' ? '下载失败' : '尚未下载')}</small>`;
      return `<div class="sk-stock-entry"${state.id === item.id ? ' data-current="true"' : ''}><button class="sk-stock-row" data-stock="${item.id}" aria-pressed="${state.id === item.id}" title="查看${escape(item.name)}"><span><b${item.fund ? ' class="sk-fund-name"' : ''}>${escape(item.name)}</b><small class="sk-row-meta"><span>${escape(item.code || item.id)}</span><span>${item.fund ? 'ETF' : '个股'}</span></small></span>${quote}</button>${favoriteButton(item, true)}</div>`;
    }).join('') : empty;
    $('sk-search-status').textContent = state.searching ? `${items.length}个匹配标的` : favorite.ready ? `${items.length}个自选标的` : '自选读取失败';
    $('sk-recent-rows').innerHTML = recent.ids.map(id => `<button data-stock="${id}"${id === state.id ? ' aria-current="true"' : ''}><b>${escape(instrument(id).name)}</b><span>${id === state.id ? '当前' : '↗'}</span></button>`).join('');
    $('sk-recent-warning').textContent = recent.warning;
    $('sk-recent-warning').hidden = !recent.warning;
    $('sk-recent-rows').parentElement.hidden = !recent.ids.length && !recent.warning;
    renderFavoriteFeedback();
  }
  function renderIdentity() {
    const item = instrument();
    const ids = favoriteIds(), index = ids.indexOf(state.id);
    let subtitle = item.sector
      ? `<p class="sk-identity-subtitle">${escape(item.sector)}${item.industry !== item.sector ? ' <span> / </span> ' + escape(item.industry) : ''} <span> · </span> ${escape(item.headquarters)} <span> · </span> 人民币</p>`
      : '';
    if (item.fund) {
      const { exchange, trackingIndex, manager } = item.fund.member;
      subtitle = `<p class="sk-identity-subtitle">股票型 · 宽基 ETF <span> · </span> ${escape(exchange)} <span> · </span> 跟踪指数 ${escape(trackingIndex)} <span> · </span> ${escape(manager)}</p>`;
    }
    let quote = '';
    if (item.bars) {
      const bar = lastBar(item), daily = change(item), delta = bar.close - item.bars.at(-2).close;
      const facts = item.id === demo.stock.id
        ? [['开盘价', number(bar.open)], ['成交量', number(bar.volume / 1e4) + ' 万股']]
        : [['总市值', marketCap(item) === null ? '资料待补' : number(marketCap(item)) + ' 亿'], ['市盈率 TTM', number(safeDivide(marketCap(item), item.valuation.ordinaryProfitTTM)) + ' 倍']];
      facts.splice(1, 0, ['成交额', number(bar.amount / 1e8) + ' 亿'], ['最高 / 最低', number(bar.high) + ' / ' + number(bar.low)]);
      quote = `<div class="sk-quote-strip"><div><div class="sk-quote-main ${tone(daily)}"><strong>${number(bar.close)}</strong><span>${signed(delta)}<br>${signed(daily)}%</span></div><p class="sk-quote-date">${bar.date} · 收盘价变动 · 虚构行情</p></div><dl class="sk-quote-facts">${facts.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl></div>`;
    }
    $('sk-identity').innerHTML = `<div class="sk-identity-top"><div><div class="sk-name-line"><h1>${escape(item.name)}</h1><code>${escape(item.code || item.id)}</code><span class="sk-tag">${!favorite.ready ? '自选未加载' : index >= 0 ? '自选' : '临时浏览'}</span></div>${subtitle}</div><div class="sk-identity-actions">${favoriteButton(item)}<div class="sk-stock-step"><button data-step="-1" aria-label="上一只自选"${index <= 0 ? ' disabled' : ''}>‹</button><button data-step="1" aria-label="下一只自选"${index < 0 || index === ids.length - 1 ? ' disabled' : ''}>›</button></div></div></div>${quote}`;
    $('sk-data-note').textContent = item.missingNote || '';
    $('sk-data-note').hidden = !item.missingNote;
    $('sk-return').hidden = !state.stack.length;
    if (state.stack.length) $('sk-back').textContent = `← 返回 ${instrument(state.stack.at(-1)).name}`;
    document.title = `${item.name} · 标的查询 · TheWolf`;
  }
  function renderPriceReadout(index) {
    state.cursor = Math.max(0, Math.min(priceRows.length - 1, index));
    const row = priceRows[state.cursor];
    if (row) $('sk-price-readout').textContent = `${row.date}　开 ${number(row.open)}　高 ${number(row.high)}　低 ${number(row.low)}　收 ${number(row.close)}`;
  }
  function chartTheme() {
    return { animation: false, textStyle: { fontFamily: css('font'), color: css('text') }, backgroundColor: 'transparent' };
  }
  function drawPrice() {
    const rows = math.aggregate(instrument().bars, state.period), bounds = math.range(rows, state.months);
    priceRows = rows.slice(bounds.start, bounds.end + 1);
    const axis = { axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: css('muted'), fontSize: 10 } };
    const dateLabels = priceRows.map(row => row.date);
    priceChart.setOption({ ...chartTheme(), grid: [{ left: 8, right: 52, top: 14, height: '65%' }, { left: 8, right: 52, top: '76%', height: '15%' }],
      tooltip: { trigger: 'axis', confine: true, backgroundColor: css('surface'), borderColor: css('line'), textStyle: { color: css('text'), fontSize: 12 },
        formatter: points => { const row = priceRows[points[0]?.dataIndex]; return row ? `${escape(row.date)}<br>开 ${number(row.open)}　高 ${number(row.high)}<br>低 ${number(row.low)}　收 ${number(row.close)}<br>成交量 ${number(row.volume / 1e4)} 万股` : ''; } },
      axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: css('bar'), type: 'dashed' } },
      xAxis: [{ ...axis, type: 'category', data: dateLabels, boundaryGap: true, axisLabel: { show: false } }, { ...axis, gridIndex: 1, type: 'category', data: dateLabels, boundaryGap: true, axisLabel: { color: css('muted'), fontSize: 10, hideOverlap: true, showMinLabel: false,
        interval: state.months === '3' ? 'auto' : (i, value) => i > 0 && value.slice(0, 7) !== dateLabels[i - 1].slice(0, 7) && (state.months !== '36' || Number(value.slice(5, 7)) % 3 === 1),
        formatter: value => state.months === '3' ? value.slice(5) : value.slice(5, 7) === '01' ? value.slice(0, 4) : value.slice(5, 7) + '月' } }],
      yAxis: [{ ...axis, type: 'value', scale: true, position: 'right', splitNumber: 4, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } }, { ...axis, type: 'value', gridIndex: 1, position: 'right', splitNumber: 2, splitLine: { show: false }, axisLabel: { color: css('muted'), fontSize: 10, formatter: value => number(value) } }],
      series: [{ name: '不复权价格', type: 'candlestick', data: priceRows.map(row => [row.open, row.close, row.low, row.high]), itemStyle: { color: css('up'), color0: css('down'), borderColor: css('up'), borderColor0: css('down') } },
        ...[5, 20].filter(size => state.ma.has(size)).map(size => ({ name: 'MA' + size, type: 'line', data: math.movingAverage(rows, size, 'close').slice(bounds.start), showSymbol: false, connectNulls: false, lineStyle: { width: 1.25, color: css('ma' + size) }, itemStyle: { color: css('ma' + size) } })),
        { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: priceRows.map(row => ({ value: row.volume / 1e4, itemStyle: { color: css(row.close >= row.open ? 'up' : 'down'), opacity: .48 } })) }]
    }, true);
    const period = { day: '日K', week: '周K', month: '月K' }[state.period];
    const lastDate = priceRows.at(-1).date;
    $('sk-price-note').textContent = `${priceRows[0].date} — ${lastDate} · ${period}${math.incompleteLast(rows, state.period) ? ' · 未完周期截至 ' + lastDate : ''}`;
    renderPriceReadout(priceRows.length - 1);
  }
  function renderBusiness() {
    const item = instrument();
    const isDemo = item.id === demo.stock.id;
    const report = isDemo ? demo.reports[download.report] : null;
    const revenue = report?.revenue ?? item.businessRevenue ?? item.annual.at(-1).revenue;
    const amounts = (report || item.business)[state.business];
    const rows = amounts.map(([label, amount]) => ({ label, amount, percent: revenue > 0 ? amount / revenue * 100 : null }));
    const period = report?.label || item.businessPeriod || '2025年度';
    const publishedAt = report?.publishedAt || item.businessPublishedAt || item.reportPublishedAt;
    const picker = $('sk-demo-report');
    picker.hidden = !isDemo;
    if (isDemo) {
      const missing = download.saved === 'partial';
      picker.options[0].textContent = demo.reports.annual.label;
      picker.options[1].textContent = demo.reports.interim.label + (missing ? ' · 待补' : '');
      picker.options[1].disabled = missing;
      picker.value = download.report;
    }
    $('sk-business-period').hidden = isDemo;
    $('sk-business-period').textContent = period;
    document.querySelector('[data-business="product"]').textContent = item.bank ? '净收入' : '产品';
    $('sk-company-profile').innerHTML = `<p class="sk-company-description">${escape(item.description)}</p><div class="sk-company-facts"><span>成立 ${item.founded.slice(0, 4)}</span><span>上市 ${item.listed.slice(0, 4)}</span><span>${escape(item.headquarters)}</span><span>${escape(item.sector)}</span></div>`;
    const coverage = rows.reduce((sum, row) => sum + row.percent, 0);
    const note = item.businessNote || '示例完整构成';
    $('sk-business-content').innerHTML = `<div class="sk-revenue-total"><span>营业收入</span><strong>${number(revenue)}</strong><span>亿元</span></div>` + (rows.length
      ? `<div class="sk-composition-bar" aria-hidden="true">${rows.filter(row => row.percent !== null).map(row => `<span style="width:${row.percent}%"></span>`).join('')}</div>${rows.map(({ label, percent, amount }, i) => `<div class="sk-business-row"><span><i class="sk-business-dot-${i}"></i>${escape(label)}</span><span>${number(amount)} 亿</span><b>${percent === null ? '缺少适用分母' : number(percent) + '%'}</b></div>`).join('')}`
      : '<p class="sk-empty">暂无该维度的收入拆分</p>') + `<p class="sk-business-source">${period} · 披露于 ${publishedAt} · ${escape(note)}${revenue > 0 && rows.length && coverage < 99.99 ? ' · 已披露 ' + number(coverage) + '%，其余未分拆' : ''}</p>`;
  }
  function peerRows(batch) {
    const metric = peerMetrics.find(item => item.id === state.peer);
    const rows = batch.members.map(member => {
      const [rank, value] = member[metric.id];
      return { item: instrument(member.id), rank, value };
    }).sort((a, b) => a.rank - b.rank);
    return { metric, rows, midpoint: batch.median[metric.id], max: Math.max(1, ...rows.map(row => Math.abs(row.value || 0))) };
  }
  function peerRow(row, metric, max, isMedian = false) {
    const value = row.value, current = row.item?.id === state.id, signedMetric = metric.id === 'change';
    const width = Number.isFinite(value) ? Math.abs(value) / max * (signedMetric ? 50 : 100) : 0;
    const label = isMedian ? '行业中位值' : row.item.name;
    const tag = isMedian ? 'div' : 'button';
    const barClass = signedMetric ? ` sk-peer-${tone(value)}` : '';
    return `<${tag} class="sk-peer-row${current ? ' sk-peer-current' : ''}${isMedian ? ' sk-peer-median' : ''}"${isMedian ? '' : ` data-peer-stock="${row.item.id}"${current ? ' aria-current="true"' : ''}`}><span>${isMedian ? '—' : row.rank ?? '—'}</span><span>${escape(label)}</span><span class="sk-peer-track${signedMetric ? ' sk-peer-signed' : ''}"><i class="sk-peer-bar${barClass}" style="width:${width}%;${signedMetric ? (value < 0 ? 'right:50%' : 'left:50%') : ''}"></i></span><strong class="${signedMetric ? tone(value) : ''}">${signedMetric ? signed(value) : number(value)}${metric.unit}</strong></${tag}>`;
  }
  function renderPeers() {
    const batch = peerBatchFor(instrument());
    $('sk-all-peers').disabled = !batch;
    $('sk-peer-tabs').hidden = !batch;
    if (!batch) {
      $('sk-peers-caption').textContent = instrument().industry;
      $('sk-peer-rows').innerHTML = '<p class="sk-empty">该行业暂无可比较的同行示例</p>';
      $('sk-peer-note').textContent = '不将其他行业的公司混入排行，也不以单家公司代表行业中位值。';
      $('sk-dialog-rows').innerHTML = '';
      return;
    }
    const { metric, rows, midpoint, max } = peerRows(batch);
    $('sk-peers-caption').textContent = `${batch.industryPath.join(' / ')} · ${rows.length} 家虚构公司 · ${metric.period}`;
    $('sk-peer-tabs').innerHTML = peerMetrics.map(item => `<button data-peer="${item.id}" aria-pressed="${state.peer === item.id}">${item.name}</button>`).join('');
    const visible = rows.slice(0, 3), current = rows.find(row => row.item.id === state.id);
    if (!visible.includes(current)) visible.unshift(current);
    $('sk-peer-rows').innerHTML = peerRow({ value: midpoint }, metric, max, true) + visible.map(row => peerRow(row, metric, max)).join('');
    $('sk-peer-note').textContent = metric.id === 'pe' ? '按数值降序 · 高市盈率不表示更优 · 点击公司查看详情' : '当前公司与行业前三名 · 按指标降序 · 点击公司查看详情';
    $('sk-dialog-title').textContent = `${instrument().industry} · 全部同行`;
    $('sk-dialog-caption').textContent = `${metric.name} · ${metric.period} · 按数值降序`;
    $('sk-dialog-rows').innerHTML = rows.map(row => peerRow(row, metric, max)).join('');
  }
  const quarterNames = ['一季度', '二季度', '三季度', '四季度'];
  const quarterOpacity = [1, .75, .55, .35];
  const reportQuarter = row => row.period.endsWith('H1') ? 2 : 4;
  const reportLabel = row => `${row.period.slice(0, 4)} ${reportQuarter(row) === 4 ? '年报' : '半年报'}`;

  /** 每年取所选报告，始终升序；同比基期按上一年相同报告长度定位，不用相邻柱代替。 */
  function financeRows() {
    const reports = [...instrument().annual, ...instrument().interim];
    const sorted = reports.toSorted((a, b) => Number(a.period.slice(0, 4)) - Number(b.period.slice(0, 4)) || reportQuarter(a) - reportQuarter(b));
    const selected = state.financePeriod === 'latest'
      ? [...new Map(sorted.map(row => [row.period.slice(0, 4), row])).values()]
      : sorted.filter(row => reportQuarter(row) === (state.financePeriod === 'annual' ? 4 : 2));
    return selected.map(row => {
      const year = Number(row.period.slice(0, 4));
      const previousPeriod = String(year - 1) + (reportQuarter(row) === 2 ? 'H1' : '');
      return { ...row, previous: reports.find(report => report.period === previousPeriod),
        quarters: quarterNames.map((_, q) => q < reportQuarter(row) ? instrument().quarterly?.find(report => report.year === year && report.quarter === q + 1) : null) };
    });
  }
  function financeTooltip(row, metric) {
    if (!row) return '';
    const delta = growth(row[metric.id], row.previous?.[metric.id], metric);
    const deltaText = growthText(row, metric);
    const line = (name, value, key, valueTone = '') => `<div class="sk-finance-tooltip-row"><span><i class="sk-finance-key ${key}"></i>${escape(name)}</span><b class="${valueTone}">${escape(value)}</b></div>`;
    const valueText = value => Number.isFinite(value) ? number(value) + ' ' + metric.unit : '—';
    const valueLabel = state.financeQuarterly ? (reportQuarter(row) === 4 ? '年度' : '当期累计') : metric.name;
    return `<div class="sk-finance-tooltip"><strong>${reportLabel(row)}</strong>${state.financeQuarterly ? `<p>${escape(metric.name)} · ${metric.unit}</p>` : ''}`
      + line('同比', deltaText, 'sk-finance-key-yoy', tone(delta))
      + line(valueLabel, valueText(row[metric.id]), state.financeQuarterly ? 'sk-finance-key-annual' : '')
      + (state.financeQuarterly ? quarterNames.map((name, q) => line(name, valueText(row.quarters[q]?.[metric.id]), 'sk-finance-key-q' + (q + 1))).join('') : '') + '</div>';
  }
  function renderFinance() {
    const rows = financeRows(), latest = rows.at(-1), interim = reportQuarter(latest) === 2;
    const metrics = financeMetrics.map(metric => ({ ...metric, name: metric.id === 'roe' && interim && instrument().bank ? '年化普通股加权ROE' : metric.name }));
    const metric = metrics.find(item => item.id === state.finance);
    $('sk-finance-metrics').innerHTML = metrics.map(item => {
      const delta = growth(latest[item.id], latest.previous?.[item.id], item);
      return `<button class="sk-finance-metric" data-finance="${item.id}" aria-pressed="${item.id === state.finance}"><span>${item.name}</span><strong>${number(latest[item.id])}<small>${item.unit}</small></strong><em class="${tone(delta)}">同比 ${growthText(latest, item)}</em></button>`;
    }).join('');
    $('sk-finance-caption').textContent = `指标卡：${reportLabel(latest)} · 按年度排列`;
    $('sk-finance-title').textContent = `${metric.name} · ${metric.unit}${metric.id === 'roe' && interim ? '（' + (instrument().interimRoeScope || '半年，未年化') + '）' : ''}`;
    const key = (label, className) => `<span><i class="sk-finance-key ${className}"></i>${label}</span>`;
    const annualLabel = rows.some(row => reportQuarter(row) < 4) ? '年度 / 当期累计' : '年度';
    $('sk-finance-legend').innerHTML = key(annualLabel, state.financeQuarterly ? 'sk-finance-key-annual' : '')
      + (state.financeQuarterly ? quarterNames.map((name, q) => key(name, 'sk-finance-key-q' + (q + 1))).join('') : '')
      + key(metric.ratio ? '同比（百分点）' : '同比', 'sk-finance-key-yoy');
    if (!rows.some(row => Number.isFinite(row[metric.id]))) $('sk-finance-legend').textContent = '该指标暂无示例数据';
    $('sk-finance-dates').textContent = `${reportLabel(rows[0])} — ${reportLabel(latest)} · 最新披露 ${latest.publishedAt}`;
    $('sk-finance-table').innerHTML = `<table><thead><tr><th>指标 / 单位</th>${rows.map(row => `<th>${reportLabel(row)}</th>`).join('')}</tr></thead><tbody>${metrics.map(item => `<tr><th>${item.name}（${item.unit}）</th>${rows.map(row => `<td>${number(row[item.id])}</td>`).join('')}</tr>`).join('')}<tr><th>披露日期</th>${rows.map(row => `<td>${row.publishedAt}</td>`).join('')}</tr></tbody></table>`;
    const axis = { axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: css('muted'), fontSize: 10 }, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } };
    const categories = rows.map(row => reportLabel(row).replace(' ', '\n'));
    const categoryAxis = { ...axis, type: 'category', data: categories, boundaryGap: true, splitLine: { show: false }, axisLabel: { ...axis.axisLabel, interval: 0, lineHeight: 14 } };
    financeChart.setOption({ ...chartTheme(), grid: { left: 45, right: 52, top: 36, bottom: 40 },
      tooltip: { trigger: 'axis', confine: true, backgroundColor: css('surface'), borderColor: css('line'), textStyle: { color: css('text'), fontSize: 12 },
        axisPointer: { type: 'line', lineStyle: { color: css('bar'), width: 1 } },
        formatter: points => financeTooltip(rows[points[0]?.dataIndex], metric) },
      axisPointer: { link: [{ xAxisIndex: 'all' }] },
      // 两个同范围类目轴让浅色宽柱和四个窄柱居中叠放，共用同一数值轴。
      xAxis: [categoryAxis, { ...categoryAxis, show: false }],
      yAxis: [{ ...axis, type: 'value', name: metric.unit, nameTextStyle: { color: css('muted'), fontSize: 10 } }, { ...axis, type: 'value', name: metric.ratio ? '百分点' : '%', nameTextStyle: { color: css('muted'), fontSize: 10 }, splitLine: { show: false } }],
      series: [{ name: annualLabel, type: 'bar', data: rows.map(row => row[metric.id]), barWidth: state.financeQuarterly ? '76%' : '56%', barMaxWidth: state.financeQuarterly ? 90 : 54,
        itemStyle: state.financeQuarterly ? { color: css('accent-soft'), borderColor: css('accent-line'), borderWidth: 1 } : { color: css('accent'), opacity: .75, borderRadius: [3, 3, 0, 0] },
        label: { show: true, position: 'top', color: css('muted'), fontSize: 10, formatter: point => number(point.value) }, labelLayout: { hideOverlap: true }, z: 1 },
        ...(state.financeQuarterly ? quarterNames.map((name, q) => ({ name, type: 'bar', xAxisIndex: 1, data: rows.map(row => row.quarters[q]?.[metric.id] ?? null),
          barWidth: '14%', barMaxWidth: 16, barGap: '20%', itemStyle: { color: css('accent'), opacity: quarterOpacity[q] }, z: 2 })) : []),
        { name: '同比', type: 'line', yAxisIndex: 1, data: rows.map(row => growth(row[metric.id], row.previous?.[metric.id], metric)), connectNulls: false, symbol: 'circle', symbolSize: 6, lineStyle: { color: css('ma5'), width: 2 }, itemStyle: { color: css('ma5') }, z: 3 }]
    }, true);
  }
  function renderValuation() {
    const item = instrument(), valuation = item.valuation, day = lastBar(item).date;
    const amount = valuation.asOf === day && valuation.publishedAt <= day ? marketCap(item) : null;
    const batch = peerBatchFor(item);
    const peComparable = batch && batch.priceDate === day && batch.pePeriodEnd === valuation.periodEnd && batch.comparableOrdinaryProfitTTM;
    const fields = [
      { name: '市盈率 PE-TTM', base: valuation.ordinaryProfitTTM, label: '普通股利润', peer: peComparable ? batch.median.pe : null },
      { name: '市净率 PB', base: valuation.ordinaryEquity, label: '普通股净资产' },
      { name: '市销率 PS-TTM', base: valuation.revenueTTM, label: '营业收入' }
    ];
    $('sk-valuation-period').textContent = `按 A 股价格估值 · ${day}`;
    $('sk-valuation-note').textContent = `${valuation.period} · 披露于 ${valuation.publishedAt}`
      + (peComparable ? ` · PE 同行参考来自${batch.source} · ${batch.priceDate} · ${batch.members.length} 家` : '');
    $('sk-valuation-content').innerHTML = fields.map(field => {
      const value = safeDivide(amount, field.base);
      let unit = value === null ? '资料待补' : '倍';
      if (Number.isFinite(field.base) && field.base <= 0) unit = field.label + (field.base === 0 ? '为零' : '为负');
      const reference = Number.isFinite(field.peer) ? '行业中位值 ' + number(field.peer) + ' 倍' : '暂无可比资料';
      return `<div class="sk-valuation-item"><p>${field.name}</p><div><strong>${number(value)}</strong><small>${unit}</small></div><p>${reference}</p></div>`;
    }).join('');
  }
  function saveDemoResult(result) {
    download.saved = result;
    try {
      if (result === 'none') localStorage.removeItem(demoStoreKey);
      else localStorage.setItem(demoStoreKey, result);
    } catch { /* 当前页面仍可完成演示。 */ }
  }

  function renderDownload() {
    const busy = download.phase !== 'idle';
    const partial = download.saved === 'partial';
    const ready = download.saved === 'complete';
    const title = phaseLabels[download.phase] || downloadLabels[download.saved];
    $('sk-download-title').textContent = title;
    $('sk-download').dataset.phase = busy ? download.phase : download.saved;
    $('sk-scope-prices').textContent = demo.periods.prices;
    $('sk-scope-finance').textContent = demo.periods.finance;
    $('sk-scope-business').textContent = partial
      ? demo.reports.annual.label + '已就绪，' + demo.reports.interim.label + '待补'
      : demo.reports.annual.label + '、' + demo.reports.interim.label;
    const action = $('sk-download-action');
    action.hidden = ready;
    action.disabled = busy;
    const actionLabels = { none: '下载数据', partial: '重试中报', failed: '重试下载' };
    action.textContent = busy ? title : (actionLabels[download.saved] || '下载数据');
    $('sk-demo-outcome').disabled = busy;
    $('sk-demo-reset').hidden = busy || download.saved === 'none';
    let message = '仅下载这只股票的资料，可在本地再次查看。';
    if (busy) {
      const target = partial ? demo.reports.interim.label + '的经营分析资料' : '所选股票的三类资料';
      message = download.phase === 'downloading' ? '正在下载' + target + '。' : '正在整理并校验' + target + '。';
    } else if (partial) {
      message = demo.reports.interim.label + '的经营分析资料下载失败。行情、财务和' + demo.reports.annual.label + '可在下方查看。';
    } else if (download.saved === 'failed') {
      message = '模拟来源超时。日行情、财务资料以及经营分析所需的年报和中报都未下载成功。';
    } else if (ready) {
      message = '行情、财务和两期经营分析均已就绪。';
    }
    $('sk-download-message').textContent = message;
  }

  function showDemoPhase(phase) {
    download.phase = phase;
    const rowStatus = $('sk-watch-rows').querySelector('.sk-pending-quote');
    if (rowStatus) rowStatus.textContent = phaseLabels[phase];
    if (state.id === demo.stock.id) renderDownload();
  }

  async function runDemoDownload() {
    if (state.id !== demo.stock.id || download.phase !== 'idle' || download.saved === 'complete') return;
    const result = download.saved === 'none' ? $('sk-demo-outcome').value : 'complete';
    // 只模拟两个可见阶段。切股后仍为原标的完成任务，重试期间保留已就绪资料。
    showDemoPhase('downloading');
    await new Promise(resolve => setTimeout(resolve, 1200));
    showDemoPhase('checking');
    await new Promise(resolve => setTimeout(resolve, 1200));
    saveDemoResult(result);
    download.report = result === 'complete' ? 'interim' : 'annual';
    download.phase = 'idle';
    if (state.id === demo.stock.id) render();
    else renderWatchlist();
  }

  function resetDemo() {
    if (download.phase !== 'idle') return;
    saveDemoResult('none');
    download.report = 'interim';
    render();
  }

  function render() {
    renderWatchlist();
    const list = $('sk-watch-rows');
    const selectedRow = list.querySelector('[data-current="true"]');
    if (selectedRow) {
      const visible = list.getBoundingClientRect(), row = selectedRow.getBoundingClientRect();
      if (row.top < visible.top) list.scrollTop += row.top - visible.top;
      else if (row.bottom > visible.bottom) list.scrollTop += row.bottom - visible.bottom;
    }
    const item = instrument();
    const isDemo = item?.id === demo.stock.id;
    const hasDetails = Boolean(item?.bars);
    const fund = item?.fund || null;
    $('sk-main').classList.toggle('sk-demo-active', isDemo);
    $('sk-unavailable').hidden = Boolean(item);
    $('sk-current').hidden = !item;
    $('sk-overview').hidden = !item || Boolean(fund);
    $('sk-etf-detail').hidden = !fund;
    window.WolfEtfDetail.select(fund);
    $('sk-download').hidden = !isDemo;
    document.querySelector('.sk-section-nav').hidden = !hasDetails;
    document.querySelector('.sk-price-panel').hidden = !hasDetails;
    document.querySelector('.sk-research-grid').hidden = !hasDetails;
    $('sk-finance').hidden = !hasDetails;
    $('sk-peers').hidden = !hasDetails || isDemo;
    $('sk-valuation').hidden = !hasDetails || isDemo;
    document.querySelector('.sk-footer').hidden = !item || Boolean(fund);
    if (!item) {
      const unknown = state.unknownInstrument !== null;
      const title = unknown ? '未找到对应标的' : '选择一个标的';
      $('sk-unavailable-title').textContent = title;
      $('sk-unavailable-message').textContent = unknown ? `本地草图中没有标的“${state.unknownInstrument}”。` : '从左侧搜索或自选中选择一只个股或 ETF。';
      document.title = title + ' · TheWolf';
      return;
    }
    renderIdentity();
    if (isDemo) renderDownload();
    if (!hasDetails) return;
    drawPrice();
    renderBusiness();
    renderFinance();
    if (!isDemo) { renderPeers(); renderValuation(); }
  }
  function updateAddress() {
    const url = new URL(location.href);
    url.searchParams.delete('stock');
    url.searchParams.delete('etf');
    url.searchParams.delete('legacyEtfFavorites');
    const item = instrument();
    if (item?.fund) url.searchParams.set('etf', item.code);
    else if (item) url.searchParams.set('stock', item.id);
    try { history.replaceState({ ...history.state, stockSketchSelection: true }, '', url.href); }
    catch (error) { if (error.name !== 'SecurityError') throw error; }
  }
  /** 同行浏览用内存返回栈；每只股票各自保留滚动位置，切换不会改变自选名单。 */
  function select(id, origin = 'direct') {
    if (!id || !instrument(id)) return;
    rememberVisit(id);
    if (id === state.id) { renderWatchlist(); return; }
    state.scroll.set(state.id, window.scrollY);
    if (origin === 'peer') state.stack.push(state.id);
    else if (origin !== 'back') state.stack = [];
    state.id = id;
    state.unknownInstrument = null;
    updateAddress();
    render();
    requestAnimationFrame(() => { window.scrollTo({ top: state.scroll.get(id) || 0, behavior: 'instant' }); });
  }
  function showSearch() {
    state.searching = true;
    renderWatchlist();
  }
  function showWatchlist(openDefault = false) {
    state.searching = false;
    $('sk-search').value = '';
    if (openDefault) {
      state.id = defaultInstrument();
      state.unknownInstrument = null;
      state.stack = [];
      updateAddress();
      render();
    } else {
      renderWatchlist();
    }
    $('sk-watch-heading').focus({ preventScroll: true });
  }
  $('sk-search').addEventListener('focus', showSearch);
  $('sk-search').addEventListener('input', showSearch);
  $('sk-show-catalog').addEventListener('click', () => { $('sk-search').value = ''; showSearch(); });
  $('sk-search').addEventListener('keydown', event => {
    if (event.isComposing) return;
    if (event.key === 'Escape') { event.preventDefault(); showWatchlist(); }
    if (event.key === 'Enter' || event.key === 'ArrowDown') {
      const first = $('sk-watch-rows').querySelector('[data-stock]');
      if (!first) return;
      event.preventDefault();
      if (event.key === 'Enter') select(first.dataset.stock);
      else first.focus();
    }
  });
  $('sk-open-download-demo').addEventListener('click', () => {
    $('sk-search').value = demo.stock.name;
    showSearch();
    state.scroll.delete(demo.stock.id);
    select(demo.stock.id);
    $('sk-download-title').focus({ preventScroll: true });
    $('sk-current').scrollIntoView({ block: 'start' });
  });
  $('sk-demo-outcome').value = download.saved === 'none' ? 'complete' : download.saved;
  $('sk-demo-outcome').addEventListener('change', resetDemo);
  $('sk-demo-reset').addEventListener('click', resetDemo);
  $('sk-download-action').addEventListener('click', runDemoDownload);
  $('sk-demo-report').addEventListener('change', event => {
    download.report = event.target.value;
    renderBusiness();
  });
  $('sk-favorite-retry').addEventListener('click', () => {
    if (favorite.retry) saveFavorite(favorite.retry.id, favorite.retry.adding);
    else { loadFavorites(); renderFavoriteViews(); }
  });
  window.addEventListener('storage', event => {
    if (event.key === recentStoreKey || event.key === null) {
      loadRecent();
      renderWatchlist();
    }
    if (event.key !== favoriteStoreKey && event.key !== null) return;
    loadFavorites();
    renderFavoriteViews();
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.favorite) { saveFavorite(button.dataset.favorite); return; }
    if (button.hasAttribute('data-find-stock')) { showSearch(); $('sk-search').focus(); return; }
    if (button.hasAttribute('data-watch-home')) { showWatchlist(true); return; }
    if (button.dataset.stock) select(button.dataset.stock);
    if (button.dataset.peerStock) { $('sk-peers-dialog').close(); select(button.dataset.peerStock, 'peer'); }
    if (button.dataset.step) { const ids = favoriteIds(); select(ids[ids.indexOf(state.id) + Number(button.dataset.step)]); }
    if (button.dataset.period) { state.period = button.dataset.period; updatePressed('sk-periods', 'period', state.period); drawPrice(); }
    if (button.dataset.months) { state.months = button.dataset.months; updatePressed('sk-ranges', 'months', state.months); drawPrice(); }
    if (button.dataset.business) { state.business = button.dataset.business; updatePressed('sk-business-tabs', 'business', state.business); renderBusiness(); }
    if (button.dataset.peer) { state.peer = button.dataset.peer; renderPeers(); }
    if (button.dataset.finance) { state.finance = button.dataset.finance; renderFinance(); }
  });
  $('sk-back').addEventListener('click', () => { const id = state.stack.pop(); if (id) select(id, 'back'); });
  $('sk-all-peers').addEventListener('click', () => $('sk-peers-dialog').showModal());
  $('sk-close-dialog').addEventListener('click', () => $('sk-peers-dialog').close());
  $('sk-notes-toggle').addEventListener('change', event => document.querySelectorAll('.data-notes').forEach(node => { node.hidden = !event.target.checked; }));
  $('sk-finance-quarterly').addEventListener('change', event => { state.financeQuarterly = event.target.checked; renderFinance(); });
  $('sk-finance-period').addEventListener('change', event => { state.financePeriod = event.target.value; renderFinance(); });
  document.querySelectorAll('[data-ma]').forEach(input => input.addEventListener('change', () => { const size = Number(input.dataset.ma); if (input.checked) state.ma.add(size); else state.ma.delete(size); drawPrice(); }));
  priceChart.on('updateAxisPointer', event => { const point = event.axesInfo?.[0]; if (point && Number.isFinite(Number(point.value))) renderPriceReadout(Number(point.value)); });
  $('sk-price-chart').addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const index = event.key === 'Home' ? 0 : event.key === 'End' ? priceRows.length - 1 : state.cursor + (event.key === 'ArrowLeft' ? -1 : 1);
    renderPriceReadout(index); priceChart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: state.cursor });
  });
  document.querySelectorAll('.sk-section-nav a').forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    const target = link.hash === '#sk-overview' ? $('sk-current') : document.querySelector(link.hash);
    target.scrollIntoView({ behavior: 'instant', block: 'start' });
  }));
  const sectionObserver = new IntersectionObserver(entries => {
    const entry = entries.find(item => item.isIntersecting); if (!entry) return;
    document.querySelectorAll('.sk-section-nav a').forEach(link => { if (link.getAttribute('href') === '#' + entry.target.id) link.setAttribute('aria-current', 'location'); else link.removeAttribute('aria-current'); });
  }, { rootMargin: '-5% 0px -70% 0px' });
  ['sk-overview', 'sk-business', 'sk-peers', 'sk-finance', 'sk-valuation'].forEach(id => sectionObserver.observe($(id)));
  const resizeObserver = new ResizeObserver(() => { priceChart.resize(); financeChart.resize(); });
  resizeObserver.observe($('sk-price-chart')); resizeObserver.observe($('sk-finance-chart'));
  document.addEventListener('wolf-theme-change', () => { if (instrument()?.bars) { drawPrice(); renderFinance(); } });
  if (requested !== null && !state.unknownInstrument && (address.has('legacyEtfFavorites') || requested !== (instrument()?.fund ? instrument().code : state.id))) updateAddress();
  render();
}());
