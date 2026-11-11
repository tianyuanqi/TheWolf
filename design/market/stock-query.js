/* 标的查询草稿：所有原始值来自统一假数据，真实来源尚未接入。 */
(function () {
  'use strict';
  const ui = window.WolfUI, ma = window.WolfMA, math = window.WolfMarketMath;
  const { $, data, escape: e, number: n } = ui, q = data.stockQuery;
  const universe = [
    ...q.stocks.map(s => ({ ...s, type: 'stock', aliases: q.aliases[s.id] })),
    ...data.indices.map((s, i) => ({ ...s, id: s.code, type: 'index', aliases: q.indexAliases[i] })),
    ...q.registeredIndices.map(s => ({ ...s, type: 'index', aliases: [] }))
  ];
  const state = { id: ui.selectedId('stock', universe), type: 'all', tab: 'overview', months: '36',
    period: 'day', activity: 'volume', price: new Set(ma.defaults), volume: new Set(ma.defaults), amount: new Set(ma.defaults), cursor: 0 };
  const stock = () => universe.find(s => s.id === state.id);
  const profile = () => q.profiles[state.id];
  const seriesRows = () => math.aggregate(stock().bars, state.period);
  const periodName = () => ({ day: '日', week: '周', month: '月' })[state.period];
  const css = token => getComputedStyle(document.documentElement).getPropertyValue('--' + token).trim();
  const activity = () => ({ field: state.activity, ...ma.activities[state.activity], chosen: state[state.activity] });
  const activityValue = bar => Number.isFinite(bar[state.activity]) && bar[state.activity] >= 0 ? bar[state.activity] / activity().divisor : null;
  const ev = (label = '资料与口径') => `<button class="r-inline-button" data-query-evidence>${e(label)} ↗</button>`;
  const empty = (title, why) => `<div class="sq-empty"><span class="r-eyebrow">资料状态</span><h3>${e(title)}</h3><p>${e(why)}</p></div>`;
  const metric = (label, value, note) => `<div class="sq-metric"><p class="r-small">${e(label)}</p><strong>${e(value)}</strong><p class="r-small">${e(note)}</p></div>`;
  let chart, observer;

  $('stock-identity').innerHTML = `<div class="sq-search-row"><label class="sq-search"><span class="sr-only">搜索标的</span><input id="stock-search" type="search" placeholder="搜索名称、代码或拼音" autocomplete="off" aria-controls="stock-results"></label><label class="sr-only" for="query-type">资产类别</label><select id="query-type"><option value="all">股票与指数</option><option value="stock">股票</option><option value="index">指数</option></select><span class="r-small">仅查询本地名单</span></div><div id="stock-results" class="sq-results" aria-label="搜索结果"></div><p id="query-count" class="sr-only" role="status"></p><div id="stock-profile"></div><div id="stock-summary" class="sq-summary"></div>`;
  $('stock-history').innerHTML = `<div id="chart-unavailable" hidden></div><div id="chart-available"><div class="sq-chart-toolbar"><div class="segmented" id="stock-periods" role="group" aria-label="K线周期"><button data-period="day" aria-pressed="true">日K</button><button data-period="week" aria-pressed="false">周K</button><button data-period="month" aria-pressed="false">月K</button></div><div class="segmented" id="stock-ranges" role="group" aria-label="股价显示范围"><button data-months="12" aria-pressed="false">1年</button><button data-months="36" aria-pressed="true">3年</button></div><span class="r-pill" id="stock-adjustment">不复权</span><div class="ma-toolbar-actions"><label class="r-small">观察日 <input type="date" id="stock-date" aria-label="选择股价观察日期"></label><label class="ma-subchart">副图<select id="stock-activity" aria-label="个股K线副图"><option value="volume">成交量 VOL</option><option value="amount">成交额</option></select></label>${ma.settings([{ id: 'stock-price-ma', label: '价格均线' }, { id: 'stock-activity-ma', label: '成交量均线' }])}</div></div><div class="ma-chart-frame"><div id="stock-ma-readout" class="ma-readout" aria-live="off"></div><div id="stock-chart" class="r-chart" tabindex="0" role="img" aria-label="价格与量额图；左右方向键切换日期，Home和End跳到首尾"></div></div><p id="stock-chart-note" class="r-small"></p><div id="stock-chart-events" class="r-action"></div><div id="stock-performance" class="sq-summary"></div><p class="r-disclosure">历史价格只描述价格变化。复权和行业基准尚未核验时，不显示长期回报、相对行业表现或历史换手率。</p></div>`;

  function renderSearch() {
    const term = $('stock-search').value.trim().toLowerCase();
    const found = universe.filter(s => (state.type === 'all' || s.type === state.type) && [s.name, s.code, ...(s.aliases || [])].some(v => v.toLowerCase().includes(term)));
    $('stock-results').innerHTML = found.length ? found.map(s => `<button class="sq-result" data-stock="${e(s.id)}" aria-pressed="${s.id === state.id}"><span><b>${e(s.name)}</b><small>${e(s.code)}</small></span><span class="sq-result-type">${s.type === 'stock' ? '股票 · CNY' : '指数 · 点'}${s.bars.length ? '' : ' · 仅身份'}</span></button>`).join('') : '<p class="r-empty">本地名单中没有匹配结果。输入更短的名称或代码；搜索不会自动采集新标的。</p>';
    $('query-count').textContent = `${found.length}个结果，请明确选择标的`;
  }

  function renderProfile() {
    const s = stock(), p = profile(), last = s.bars.at(-1), previous = s.bars.at(-2);
    const change = math.change(last?.close, previous?.close);
    $('stock-profile').innerHTML = `<div class="sq-identity"><div><p class="r-eyebrow">${s.type === 'stock' ? e(p.market) + ' / CNY' : '指数 / 点位'}</p><h2>${e(s.name)} <span>${e(s.code)}</span></h2><p class="r-muted">${e(s.business || (s.bars.length ? '价格指数 · 复用行情总览的四指数基础能力' : '已登记身份，尚无已准入的完整查询数据'))}</p></div><div class="sq-quote"><p class="r-small">${last ? e(last.date) + ' 收盘 · 示例' : '暂无已保存行情'}</p><strong>${last ? n(last.close) : '—'} <small>${e(s.unit)}</small></strong><p class="${ui.tone(change)}">${ui.pct(change)} <span class="r-small">较前日</span></p></div></div>`;
    if (!p) {
      $('stock-summary').innerHTML = metric('查询能力', s.bars.length ? '基础走势' : '仅注册身份', '公司主营、财务和股东指标不适用于指数') + metric('行情口径', '价格指数', '不含现金分红再投资') + metric('可用周期', s.bars.length ? '日 / 周 / 月' : '尚未准入', '不把注册身份等同于完整数据') + metric('来源状态', '合成示例', '正式查询仅复用已交付数据');
      return;
    }
    const largest = [...p.businesses].sort((a, b) => b.revenue - a.revenue)[0];
    const institution = p.holders.filter(h => h.institution).reduce((total, h) => total + h.shares, 0);
    $('stock-summary').innerHTML = metric('已披露最大业务', largest.name, p.businessScope) + metric('披露机构持仓（节选）', p.holders.length ? n(institution / p.totalShares * 100) + '%' : '资料缺失', '2026-06-30 · 仅本表可识别机构 / 同日总股本') + metric('加权 ROE', n(p.roe) + '%', p.roeScope) + metric('过去12个月股息率', '待核验', '缺少完整实施事件与已确认统计口径');
  }

  function renderTabs() {
    const tabs = stock().type === 'index' ? [['chart', '走势']] : [['overview', '概况与主营'], ['chart', '走势'], ['finance', '财务与估值'], ['capital', '分红融资'], ['holders', '股本股东'], ['research', '公告与研究'], ['risk', '核对事项']];
    if (!tabs.some(([id]) => id === state.tab)) state.tab = tabs[0][0];
    $('query-tabs').innerHTML = tabs.map(([id, name]) => `<button id="tab-${id}" role="tab" aria-controls="panel-${id}" aria-selected="${state.tab === id}" tabindex="${state.tab === id ? 0 : -1}" data-tab="${id}">${name}</button>`).join('');
    document.querySelectorAll('.sq-panel').forEach(panel => { panel.hidden = panel.id !== 'panel-' + state.tab; });
    if (state.tab === 'chart') requestAnimationFrame(() => { chart?.resize(); draw(); });
  }

  function renderBusiness() {
    const s = stock(), p = profile();
    if (!p) return;
    const total = p.businesses.reduce((sum, row) => sum + row.revenue, 0);
    const row = (item, denominator) => `<div class="sq-business-row"><div><b>${e(item.name)}</b><span>${n(item.revenue / 1e8)} 亿元 <strong>${n(item.revenue / denominator * 100)}%</strong></span></div><div class="sq-track"><i style="width:${Math.max(0, Math.min(100, item.revenue / denominator * 100))}%"></i></div></div>`;
    $('stock-business').innerHTML = `<div class="sq-columns"><article class="r-card"><p class="r-eyebrow">COMPANY PROFILE</p><h3>这家公司做什么</h3><p class="sq-lead">${e(s.business)}</p><dl class="sq-facts"><dt>行业分类</dt><dd>${e(s.sector)} · 示例分类</dd><dt>成立 / 上市</dt><dd>${e(p.founded)} / ${e(p.listed)}</dd><dt>实际控制人</dt><dd>${e(p.controller)}</dd><dt>员工人数</dt><dd>${p.employees === null ? '未披露' : n(p.employees, 0) + ' 人'}</dd><dt>资料期间</dt><dd>2026上半年 · 2026-08-21披露</dd></dl>${ev()}</article><article class="r-card"><div class="r-section-head"><div><p class="r-eyebrow">REVENUE COMPOSITION</p><h3>${p.kind === 'bank' ? '净收入来自哪里' : '主营业务构成'}</h3></div><span class="r-pill">2026上半年</span></div><p class="r-small">${e(p.businessScope)} · 分母 ${n(p.businessDenominator / 1e8)} 亿元</p>${p.businesses.map(item => row(item, p.businessDenominator)).join('')}<p class="r-disclosure">${total < p.businessDenominator ? '已披露项目合计占公司收入 ' + n(total / p.businessDenominator * 100) + '%；其余未分拆，不能当作零或补足100%。' : '同一维度占比；不与其他维度重复相加。'}${p.kind === 'bank' ? ' 银行按净收入分类，毛利率不适用。' : ''}</p>${ev('查看主营依据')}</article></div>${p.segments ? `<article class="r-card sq-extra"><h3>分部收入与内部抵销</h3><div class="sq-summary">${p.segments.map(item => metric(item.name, n(item.revenue / 1e8) + ' 亿元', item.revenue < 0 ? '抵销项，不能绘制为普通占比' : '分部收入，含内部交易')).join('')}</div><p class="r-small">合并收入 ${n(p.segments.reduce((sum, v) => sum + v.revenue, 0) / 1e8)} 亿元。分部数字不可直接作为公司收入占比。</p></article>` : ''}${p.regions.length ? `<article class="r-card sq-extra"><h3>地区维度</h3><div class="sq-columns">${p.regions.map(item => `<div>${row(item, p.businessDenominator)}</div>`).join('')}</div><p class="r-small">地区和产品分别构成同一收入总额，不跨维度相加。</p></article>` : ''}`;
  }

  function renderFinancials() {
    const s = stock(), p = profile();
    if (!p) return;
    const v = s.valuation, close = s.bars.at(-1).close;
    const pe = v.epsTTM > 0 ? close / v.epsTTM : null, pb = v.bookPerShare > 0 ? close / v.bookPerShare : null;
    $('stock-financials').innerHTML = `<div class="sq-summary">${metric('PE-TTM', pe === null ? '不适用' : n(pe) + ' 倍', '原价 / TTM每股收益')}${metric('PB', pb === null ? '不适用' : n(pb) + ' 倍', '原价 / 最新每股净资产')}${metric('毛利率', p.kind === 'bank' ? '不适用' : p.grossMargin === null ? '未披露' : n(p.grossMargin) + '%', p.kind === 'bank' ? '银行净收入结构' : '2026上半年 · 示例披露')}${metric('加权ROE', n(p.roe) + '%', p.roeScope)}</div><p class="r-disclosure">估值截至 ${v.asOf}；分母 ${e(v.period)}，公开于 ${v.publishedAt}。前复权价格不用于估值。${ev('查看输入与来源')}</p><div class="r-table-wrap"><table class="r-table"><caption>经营数据 · 金额：亿元 · 当前取得的报告版本</caption><thead><tr><th>报告期间</th><th class="r-numeric">营业收入</th><th class="r-numeric">归母净利润</th><th class="r-numeric">合并经营现金流</th><th>公开日期</th></tr></thead><tbody>${s.financials.map(f => `<tr><td>${e(f.period)}${f.period.includes('半年') ? '<small>累计半年，不与全年直接同比</small>' : ''}</td><td class="r-numeric">${n(f.revenue / 1e8)}</td><td class="r-numeric">${n(f.profit / 1e8)}</td><td class="r-numeric">${f.operatingCash === null ? '—<small>未披露</small>' : n(f.operatingCash / 1e8)}</td><td>${e(f.publishedAt)}</td></tr>`).join('')}</tbody></table></div><div class="sq-columns sq-extra"><article class="r-card"><h3>盈利与现金回收</h3><p>同一报告期并排观察利润与现金流，先核合并范围和一次性项目。现金流与利润的单一比值不能证明利润真实性。</p>${p.kind === 'bank' ? '<p class="r-callout">银行现金流受存贷款业务影响，不套用制造业回款判断。</p>' : '<p class="r-small">缺少匹配分母时保留未知，不把缺失现金流当作0。</p>'}</article><article class="r-card"><h3>历史估值分位</h3><p class="sq-state">尚无可验证的历史时点版本</p><p>当前最新修订财务数据不能反填过去。取得当时可知的财务、股本与价格版本后再计算。</p></article></div>`;
  }

  function renderCapital() {
    const p = profile(); if (!p) return;
    $('stock-capital').innerHTML = `<div class="sq-columns"><article class="r-card"><p class="r-eyebrow">DIVIDENDS</p><h3>现金分红</h3>${empty(p.dividendState, '未核验的计划不计入已实施分红。股息率保留未知。')}<dl class="sq-facts"><dt>公告日期</dt><dd>待核验</dd><dt>股权登记日</dt><dd>待核验</dd><dt>除权除息日</dt><dd>待核验</dd><dt>现金支付日</dt><dd>待核验，不能用除息日代替</dd></dl></article><article class="r-card"><p class="r-eyebrow">BUYBACKS & FINANCING</p><h3>回购与融资</h3>${empty(p.repurchaseState, '没有取得记录不等于没有回购。计划额度、累计实施和实际到账须分别核对。')}<p class="r-small">目前无可核验的融资到账资料，不将计划募资额显示为已到账。</p></article></div>`;
  }

  function renderHolders() {
    const s = stock(), p = profile(); if (!p) return;
    $('stock-holders').innerHTML = `<div class="sq-summary">${metric('期末总股本', n(p.totalShares / 1e8) + ' 亿股', '2026-06-30 · 不代替当日生效股本')}${metric('期末流通股本', n(p.floatShares / 1e8) + ' 亿股', '不等于自由流通股本')}${metric('股东户数', p.holderCount === null ? '资料缺失' : n(p.holderCount, 0) + ' 户', '2026-06-30')}${metric('较上期户数变化', p.holderCount === null ? '资料缺失' : ui.pct(math.change(p.holderCount, p.previousHolderCount)), '上期2026-03-31 · 相同统计范围')}</div><article class="r-card sq-extra"><h3>已披露股东 · 节选</h3><p class="r-small">${e(p.holderScope)}，仅为布局示例，不是完整十大股东名单。</p>${p.holders.length ? `<div class="r-table-wrap"><table class="r-table"><thead><tr><th>股东主体</th><th>分类</th><th class="r-numeric">持股数（亿股）</th><th class="r-numeric">占总股本</th></tr></thead><tbody>${p.holders.map(h => `<tr><td>${e(h.name)}</td><td>${h.institution ? '机构（示例识别）' : '自然人'}</td><td class="r-numeric">${n(h.shares / 1e8)}</td><td class="r-numeric">${n(h.shares / p.totalShares * 100)}%</td></tr>`).join('')}</tbody></table></div>` : empty('资料缺失', '不能由空名单推断机构持仓为0。')}${ev('查看股东口径')}</article><article class="r-card sq-extra"><h3>行业与题材</h3>${ui.pills([s.sector, ...s.themeIds.map(id => data.themes.find(t => t.id === id).name)])}<p>行业归属与概念标签是不同信息。是否形成订单或营业收入，需回到公司正式披露。</p><p class="r-small">当前没有同口径行业基准和历史分类版本，相对行业表现尚不可用。</p></article>`;
  }

  function renderRelated() {
    const s = stock(); if (!profile()) return;
    const theses = data.theses.filter(t => t.stockId === s.id);
    $('stock-research').innerHTML = `<div class="sq-columns"><article class="r-card"><h3>公告与事件</h3><div class="r-filter"><label>公告类型<select id="query-event-filter"><option value="all">全部类型</option><option value="定期报告">定期报告</option><option value="业务进展">业务进展</option></select></label></div><div id="query-events"></div></article><article class="r-card"><p class="r-eyebrow">MY RESEARCH</p><h3>保留当时的判断</h3><p class="r-small">链接至既有研究原型；正式持久记录功能尚未交付。</p>${theses.length ? theses.map(t => `<div class="sq-thesis"><p class="r-small">${e(t.createdAt)} · ${e(t.provenance)}</p><h4>${e(t.title)}</h4><blockquote>${e(t.original)}</blockquote>${ui.link('thesis', '打开原始论点 →', { thesis: t.id })}</div>`).join('') : empty('尚无关联研究记录', '此处保留既有研究模型的关联入口，不另建临时保存系统。')}</article></div>`;
    $('query-event-filter').addEventListener('change', renderEvents); renderEvents();
  }
  function renderEvents() {
    const type = $('query-event-filter').value;
    const events = q.events.filter(v => v.stockId === state.id && (type === 'all' || v.kind === type));
    $('query-events').innerHTML = events.length ? events.map(v => `<div class="sq-event"><p class="r-small">公开 ${e(v.date)} · ${e(v.kind)} · ${e(v.state)}</p><h4>${e(v.title)}</h4><p>所属 / 发生日：${v.effectiveAt || '未说明；不放到价格事件点'}</p>${ui.evidence(v.evidenceId)}</div>`).join('') : empty('没有匹配的示例公告', '这是当前本地筛选结果，不代表公司从未发布此类公告。');
  }

  function renderRisk() {
    const p = profile(); if (!p) return;
    $('stock-risk').innerHTML = `<p class="r-disclosure">这是待核对资料清单。阈值尚未确认的规则不产生风险等级，也不输出买卖建议。</p><div class="sq-columns"><article class="r-card"><h3>财务预警</h3><p class="sq-state">${e(p.riskState)}</p><p>需固定适用行业、窗口、分母、阈值和缺值规则。任何“未触发”都不等于安全。</p></article><article class="r-card"><h3>行情与比较</h3><p class="sq-state">复权与行业基准待核验</p><p>长期回报、相对强弱、回撤和波动率需要先确认价格口径与对齐日历。</p></article><article class="r-card"><h3>持仓覆盖</h3><p class="sq-state">仅已披露子集</p><p>机构分类、股本生效日和完整覆盖未齐备前，不发布全机构持股比例。</p></article><article class="r-card"><h3>资料版本</h3><p class="sq-state">当前取得版本</p><p>历史报告期不等于历史当时可知版本。更正记录和原始资料均需保留。</p></article></div>`;
  }
  function bounds() { return math.range(seriesRows(), state.months); }
  function renderReadout(index) {
    const bars = seriesRows(), b = bounds(), a = activity();
    state.cursor = Math.max(b.start, Math.min(b.end, index));
    const row = bars[state.cursor];
    $('stock-date').value = row.date;
    $('stock-ma-readout').innerHTML = `<div class="ma-readout-row"><b>${row.date} · ${periodName()}K（${e(stock().unit)}）</b><span>开 ${n(row.open)} 高 ${n(row.high)} 低 ${n(row.low)} 收 ${n(row.close)}</span></div><div class="ma-readout-row"><b>价格</b>${ma.readout(bars, state.cursor, state.price, 'close')}</div><div class="ma-readout-row"><b>${a.label}（${a.unit}）</b><span>${n(activityValue(row))}</span>${ma.readout(bars, state.cursor, a.chosen, a.field, a.divisor)}</div>`;
  }

  /** 同一股价历史支撑K线、均线、日期读数；改变显示范围不会重置计算基准。 */
  function draw() {
    const available = stock().bars.length > 0;
    $('chart-available').hidden = !available;
    $('chart-unavailable').hidden = available;
    if (!available) { $('chart-unavailable').innerHTML = empty('该指数仅登记了身份', '完整价格与计算尚未准入，不能把未取得的数据当作0。'); return; }
    if (state.tab !== 'chart') return;
    $('stock-periods').querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.period === state.period)));
    $('stock-adjustment').textContent = stock().type === 'index' ? '价格指数 · 不复权' : '不复权 · 示例';
    const bars = seriesRows(), b = bounds(), rows = bars.slice(b.start, b.end + 1), a = activity();
    $('stock-price-ma').innerHTML = ma.controls(state.price, bars.length, 'price');
    $('stock-activity-ma').innerHTML = ma.controls(a.chosen, bars.length, a.field);
    $('stock-activity-ma').closest('fieldset').querySelector('legend').textContent = a.label + '均线';
    $('stock-activity').value = a.field;
    $('stock-date').min = rows[0].date; $('stock-date').max = rows.at(-1).date;
    $('stock-ranges').querySelectorAll('button').forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.months === state.months)));
    renderReadout(state.cursor);
    if (!window.echarts) { $('stock-chart-note').textContent = '本地图表库未能读取，请保留完整design文件夹。'; return; }
    if (!chart) { chart = echarts.init($('stock-chart')); observer = new ResizeObserver(() => { if (state.tab === 'chart') { chart.resize(); draw(); } }); observer.observe($('stock-chart')); }
    const top = $('stock-ma-readout').offsetHeight + 24;
    const height = $('stock-chart').clientHeight, priceHeight = Math.max(110, (height - top - 85) * .68), activityTop = top + priceHeight + 42;
    const chartEvents = data.events.filter(v => v.stockId === state.id && rows.some(r => r.date === v.date));
    const axisLabel = { color: css('muted'), fontSize: parseFloat(css('text-xs')), hideOverlap: true };
    chart.setOption({ animation: false, textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      grid: [{ left: 8, right: 60, top, height: priceHeight }, { left: 8, right: 60, top: activityTop, bottom: 28 }],
      xAxis: [0, 1].map(gridIndex => ({ type: 'category', gridIndex, data: rows.map(r => r.date), boundaryGap: true, axisLine: { lineStyle: { color: css('line') } }, axisTick: { show: false }, axisLabel: { ...axisLabel, show: gridIndex === 1, alignMinLabel: 'left', alignMaxLabel: 'right', formatter: v => v.slice(2) } })),
      yAxis: [0, 1].map(gridIndex => ({ type: 'value', gridIndex, scale: gridIndex === 0, min: gridIndex === 1 ? 0 : undefined, position: 'right', name: gridIndex === 1 ? `${a.label}（${a.unit}）` : '', nameTextStyle: { color: css('muted'), fontSize: parseFloat(css('text-xs')) }, splitNumber: gridIndex === 0 ? 4 : 2, axisLabel, splitLine: { lineStyle: { color: css('line'), type: 'dashed' } } })),
      axisPointer: { link: [{ xAxisIndex: 'all' }] }, tooltip: { trigger: 'axis', confine: true, backgroundColor: css('surface'), borderColor: css('line'), textStyle: { color: css('text'), fontSize: parseFloat(css('text-xs')) }, axisPointer: { type: 'cross' }, formatter: params => {
        const index = params[0]?.dataIndex; if (index === undefined) return ''; renderReadout(b.start + index);
        const r = rows[index]; return `${r.date}<br>收盘 ${n(r.close)} ${e(stock().unit)}<br>${a.label} ${n(activityValue(r))} ${a.unit}`;
      } },
      series: [{ id: 'stock-candles', name: periodName() + 'K', type: 'candlestick', data: rows.map(r => [r.open, r.close, r.low, r.high]), itemStyle: { color: css('up'), color0: css('down'), borderColor: css('up'), borderColor0: css('down'), borderColorDoji: css('flat') }, markPoint: { symbol: 'circle', symbolSize: 8, itemStyle: { color: css('accent') }, label: { color: css('muted'), fontSize: parseFloat(css('text-xxs')), position: 'top', formatter: '{b}' }, data: chartEvents.map((v, i) => ({ name: '事件' + (i + 1), coord: [v.date, rows.find(r => r.date === v.date).high] })) } },
        ...ma.series(bars, state.price, 'close', { start: b.start, end: b.end + 1, prefix: 'stock-price' }),
        { id: 'stock-' + a.field, name: a.label, type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: rows.map(r => ({ value: activityValue(r), itemStyle: { color: css(r.close === r.open ? 'flat' : r.close > r.open ? 'up' : 'down'), opacity: .45 } })) },
        ...ma.series(bars, a.chosen, a.field, { start: b.start, end: b.end + 1, axis: 1, divisor: a.divisor, prefix: 'stock-' + a.field })]
    }, { notMerge: true });
    $('stock-chart-note').textContent = `${rows[0].date} — ${rows.at(-1).date} · ${stock().adjustment || '价格指数示例'}。${state.period === 'day' ? '' : '末个周/月周期可能尚未结束；MA按所选周期计算，样本不足不补值。'}`;
    renderPerformance();
    $('stock-chart-events').innerHTML = chartEvents.map((v, i) => ui.link('news', `事件${i + 1} · ${v.date} · ${v.title}`, { event: v.id })).join('');
  }

  function renderPerformance() {
    const daily = stock().bars, last = daily.at(-1), cutoff = math.monthsBefore(last.date, 12);
    const yearBase = daily.findLast(row => row.date < last.date.slice(0, 4) + '-01-01');
    const annualBase = daily.findLast(row => row.date <= cutoff);
    $('stock-performance').innerHTML = metric('年内原价变化', ui.pct(math.change(last.close, yearBase?.close)), `基准 ${yearBase?.date || '缺失'} · 非投资回报`) + metric('近一年原价变化', ui.pct(math.change(last.close, annualBase?.close)), `基准 ${annualBase?.date || '缺失'} · 自然年`) + metric('当日成交量', n(last.volume / 1e4) + ' 万股', stock().type === 'index' ? '该指数成分范围，不跨指数相加' : '原始单位股，展示除以一万') + metric('当日成交额', n(last.amount / 1e8) + ' 亿元', '原始单位元，展示除以一亿');
  }

  function showEvidence() {
    const s = stock(), p = profile();
    $('evidence-content').innerHTML = `<p class="r-small">虚构资料 · 仅供页面验证</p><h3>${e(s.name)} · 当前档案依据</h3><dl class="r-doc-meta"><dt>期间 / 公开</dt><dd>2026上半年 / 2026-08-21</dd><dt>获取 / 版本</dt><dd>2026-08-22 / query-demo-v1</dd><dt>定位</dt><dd>统一假数据stockQuery.profiles.${e(s.id)}；不存在真实原件</dd><dt>主营分母</dt><dd>${n(p.businessDenominator / 1e8)}亿元，${e(p.businessScope)}</dd><dt>ROE口径</dt><dd>${e(p.roeScope)}，${n(p.roe)}%</dd><dt>机构范围</dt><dd>前十大披露节选中的已识别机构 / 2026-06-30总股本；不是全部机构</dd></dl><p class="r-disclosure">资料、金融事实与个人判断分开。正式版需给出原件、具体页码、来源时间和不可变版本；缺少证据不自动补值。</p>`;
    $('evidence-dialog').showModal();
  }

  function renderAll() {
    state.cursor = seriesRows().length - 1;
    renderSearch(); renderProfile(); renderBusiness(); renderFinancials(); renderCapital(); renderHolders(); renderRelated(); renderRisk(); renderTabs();
  }
  $('stock-search').addEventListener('input', renderSearch);
  $('query-type').addEventListener('change', event => { state.type = event.target.value; renderSearch(); });
  $('stock-results').addEventListener('click', event => {
    const button = event.target.closest('[data-stock]'); if (!button) return;
    state.id = button.dataset.stock; state.activity = stock().type === 'index' ? 'amount' : 'volume';
    renderAll(); $('stock-results').querySelector(`[data-stock="${state.id}"]`)?.focus({ preventScroll: true });
  });
  $('stock-results').addEventListener('keydown', event => {
    if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
    const buttons = [...$('stock-results').querySelectorAll('button')], i = buttons.indexOf(document.activeElement);
    if (i < 0) return; event.preventDefault(); buttons[(i + (event.key === 'ArrowDown' ? 1 : buttons.length - 1)) % buttons.length]?.focus();
  });
  $('query-tabs').addEventListener('click', event => { const button = event.target.closest('[data-tab]'); if (!button) return; state.tab = button.dataset.tab; renderTabs(); $('tab-' + state.tab).focus({ preventScroll: true }); });
  $('query-tabs').addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    const buttons = [...$('query-tabs').querySelectorAll('button')], i = buttons.findIndex(button => button.dataset.tab === state.tab);
    const index = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (i + (event.key === 'ArrowRight' ? 1 : buttons.length - 1)) % buttons.length;
    event.preventDefault(); state.tab = buttons[index].dataset.tab; renderTabs(); $('tab-' + state.tab).focus();
  });
  $('stock-ranges').addEventListener('click', event => { const b = event.target.closest('[data-months]'); if (!b) return; state.months = b.dataset.months; draw(); });
  $('stock-periods').addEventListener('click', event => { const b = event.target.closest('[data-period]'); if (!b) return; state.period = b.dataset.period; state.cursor = seriesRows().length - 1; draw(); });
  ['stock-price-ma', 'stock-activity-ma'].forEach(id => $(id).addEventListener('change', event => { const input = event.target.closest('[data-ma]'); if (!input) return; const chosen = input.dataset.kind === 'price' ? state.price : activity().chosen; if (input.checked) chosen.add(Number(input.dataset.ma)); else chosen.delete(Number(input.dataset.ma)); draw(); $(id).querySelector(`[data-ma="${input.dataset.ma}"]`)?.focus({ preventScroll: true }); }));
  $('stock-activity').addEventListener('change', event => { state.activity = event.target.value; draw(); });
  $('stock-date').addEventListener('change', event => { const b = bounds(); const index = seriesRows().findLastIndex(row => row.date <= event.target.value); renderReadout(Math.max(b.start, Math.min(b.end, index))); });
  $('stock-chart').addEventListener('keydown', event => { if (!['Home', 'End', 'ArrowLeft', 'ArrowRight'].includes(event.key)) return; event.preventDefault(); const b = bounds(); const index = event.key === 'Home' ? b.start : event.key === 'End' ? b.end : state.cursor + (event.key === 'ArrowLeft' ? -1 : 1); renderReadout(index); chart?.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: state.cursor - b.start }); });
  document.addEventListener('click', event => { if (event.target.closest('[data-query-evidence]')) showEvidence(); });
  document.addEventListener('wolf-theme-change', () => { renderProfile(); draw(); });
  renderAll();
}());
