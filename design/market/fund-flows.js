(function () {
  'use strict';
  const config = window.WolfFundPoolConfig;
  const pools = window.WolfMock.fundPools;
  const math = window.WolfFundMath;
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
  // 主表只显示年份和报告类型；原型简称按同一展示格式展开，原报告标签保持。
  const reportPeriod = label => label?.match(/\d{4}年(?:年度|中期|半年度|第[一二三四]季度)报告/)?.[0]
    ?? label?.replace(/^(\d{4})年中报$/, '$1年中期报告').replace(/^(\d{4})年报$/, '$1年年度报告') ?? '—';
  const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const finite = Number.isFinite;
  const tone = value => !finite(value) || value === 0 ? 'flat' : value > 0 ? 'up' : 'down';
  const number = (value, digits = 2) => finite(value) ? value.toFixed(digits) : '—';
  const signed = (value, digits = 2) => finite(value) ? (value > 0 ? '+' : value < 0 ? '−' : '') + Math.abs(value).toFixed(digits) : '—';
  const amount = value => signed(finite(value) ? value / 1e8 : null);
  // 单位按原始份额的绝对值选择，换单位不改变图表数据及计算精度。
  const scaledChange = (value, suffix) => {
    const large = finite(value) && Math.abs(value) >= 1e8;
    return { value: signed(finite(value) ? value / (large ? 1e8 : 1e4) : null), unit: finite(value) ? (large ? '亿' : '万') + suffix : '' };
  };
  const shareChange = value => scaledChange(value, '份');
  const cashChange = value => scaledChange(value, '元');
  const cashChangeText = value => { const display = cashChange(value); return display.value + (display.unit ? ' ' + display.unit : ''); };
  const shareChangeText = value => { const display = shareChange(value); return display.value + (display.unit ? ' ' + display.unit : ''); };
  const unsignedAmount = value => number(finite(value) ? value / 1e8 : null);
  const pct = value => finite(value) ? signed(value * 100) + '%' : '—';
  const dateText = value => (value || '').replaceAll('-', '.');
  const member = id => config.members.find(item => item.id === id);
  const models = new Map();
  const replayMode = 'current';
  const state = { scenario: config.initialScenario, date: pools.find(pool => pool.id === config.initialScenario).asOf, group: '', days: 60, fund: null, singleView: 'shares' };
  const charts = { aggregate: echarts.init($('aggregate-chart')), single: echarts.init($('single-chart')) };
  let aggregatePoints = [], singlePoints = [], aggregateCursor = 0, singleCursor = 0;
  let lastDialogTrigger = null;
  const holdingPeriods = new Map();
  let holdersFundId = null;
  const holdingKey = fund => state.scenario + ':' + fund.id;
  const holdingReports = fund => (fund.holderReports || []).filter(report => report.publishedAt <= state.date);
  const holdingReport = fund => {
    const reports = holdingReports(fund);
    return reports.find(report => report.id === holdingPeriods.get(holdingKey(fund))) || reports[0];
  };
  const holdingSum = report => report?.complete && report.rows.every(row => finite(row.shares)) ? report.rows.reduce((sum, row) => sum + row.shares, 0) : null;
  const holdingRatio = (shares, report) => finite(shares) && report?.totalShares > 0 ? shares / report.totalShares : null;
  const institutionRatio = report => math.institutionComparison(report).ratio;
  const compactPercent = value => finite(value) ? number(value * 100) + '%' : '—';
  const holdingShares = value => !finite(value) ? '—' : value >= 1e8 ? number(value / 1e8) + '亿' : value >= 1e4 ? number(value / 1e4) + '万' : number(value);
  function institutionComparison(fund) {
    const report = holdingReport(fund);
    const previous = holdingReports(fund).find(item => item.id === report?.previousId);
    return { report, previous, ...math.institutionComparison(report, previous) };
  }
  function holdingCell(fund) {
    const { report, ratio, points: rawPoints } = institutionComparison(fund);
    const points = finite(rawPoints) ? Number(rawPoints.toFixed(2)) : null;
    const percentage = finite(ratio) ? Math.round(ratio * 100) + '%' : '—';
    return `<td class="flow-holding-cell"><div class="flow-holding-content"><div class="flow-holding-ring" role="img" aria-label="机构持仓占比 ${percentage}${report ? '，' + esc(report.label) : '，暂无披露'}"><svg viewBox="0 0 64 64" aria-hidden="true"><circle class="flow-ring-track" cx="32" cy="32" r="27"/><circle class="flow-ring-value" cx="32" cy="32" r="27" pathLength="100" stroke-dasharray="${finite(ratio) ? ratio * 100 : 0} 100"/></svg><strong class="numeric">${percentage}</strong></div><div class="flow-holding-delta"><span>较上期</span><strong class="numeric ${tone(points)}">${finite(points) ? signed(points) : '—'}</strong><span>${finite(points) ? '个百分点' : '无法比较'}</span></div></div></td>`;
  }
  function institutionChangeCell(fund) {
    const { report, previous, change: rawChange } = institutionComparison(fund);
    const change = finite(rawChange) ? Number((rawChange * 100).toFixed(2)) / 100 : null;
    return `<td class="flow-institution-change"><strong class="numeric ${tone(change)}">${finite(change) ? pct(change) : '—'}</strong><small>${!report ? '暂无已公开报告' : !finite(change) ? '无法比较' : '机构持有份额'}</small><div class="flow-report-period" title="${esc(report?.reportAt ?? '—')} 对比 ${esc(previous?.reportAt ?? '—')}">${esc(reportPeriod(report?.label))}<br>对比 ${previous ? esc(reportPeriod(previous.label)) : '无可比上期'}</div></td>`;
  }
  function holdingChange(current, previous, comparable) {
    if (!comparable || !finite(current) || !finite(previous) || previous <= 0) return '<span class="flat">无法比较</span>';
    if (current === previous) return '<span class="flat">不变</span>';
    const change = current / previous - 1;
    return `<span class="${tone(change)}">${change > 0 ? '增持' : '减持'} ${pct(change)}</span>`;
  }
  function renderHolders() {
    const fund = context().data.funds.find(item => item.id === holdersFundId);
    const report = holdingReport(fund), reports = holdingReports(fund);
    if (!report) return;
    const previous = reports.find(item => item.id === report.previousId);
    const comparable = report.comparable && previous?.comparable;
    const total = holdingSum(report), previousTotal = holdingSum(previous), totalRatio = holdingRatio(total, report);
    $('holders-fund').textContent = `${member(fund.id).name} · ${member(fund.id).code} · 十大持有人`;
    $('holders-period').innerHTML = reports.map(item => `<option value="${esc(item.id)}">${esc(item.label)} · ${item.reportAt}</option>`).join('');
    $('holders-period').value = report.id;
    $('holders-publication').textContent = `披露日 ${dateText(report.publishedAt)}`;
    $('holders-summary').innerHTML = `<div><span>十大持有人合计</span><strong class="numeric" title="${number(total)}份">${holdingShares(total)}<small>份</small></strong></div><div><span>合计持仓占比</span><strong class="numeric">${finite(totalRatio) ? number(totalRatio * 100) + '<small>%</small>' : '—'}</strong></div><div><span>持有份额环比</span><strong class="numeric flow-holders-change">${!comparable || !finite(previousTotal) || previousTotal <= 0 || !finite(total) ? '<span class="flat">无法比较</span>' : total === previousTotal ? '<span class="flat">不变</span>' : `<span class="${tone(total - previousTotal)}">${pct(total / previousTotal - 1)}</span>`}</strong></div>`;
    $('holders-rows').innerHTML = report.rows.map(row => {
      const prior = previous?.rows.find(item => item.id === row.id);
      const change = !prior && previous?.complete && comparable ? '<span class="flat" title="新进入前十大，不代表首次买入">新进</span>' : holdingChange(row.shares, prior?.shares, comparable);
      const ratio = holdingRatio(row.shares, report);
      return `<tr><th scope="row"><span class="flow-holder-name">${esc(row.name)}</span>${row.nationalTeam ? '<span class="flow-national-tag">国家队</span>' : ''}</th><td class="numeric" title="${number(row.shares)}份">${holdingShares(row.shares)}</td><td class="numeric">${finite(ratio) ? number(ratio * 100) + '%' : '—'}</td><td class="numeric">${change}</td></tr>`;
    }).join('');
    $('holders-footnote').innerHTML = `<p>${previous ? `比较期：${esc(previous.label)}（${previous.reportAt}）；环比按持有份额计算。` : '缺少上一可比披露期，环比无法比较。'}</p><p>“新进”仅指新进入前十大；合计环比可能包含名单变化。</p>`;
    $('holders-institution').innerHTML = `<strong>机构持仓占比 ${compactPercent(institutionRatio(report))}</strong><span>机构持有 ${holdingShares(report.institutionShares)}份 · ${esc(report.institutionSource)}</span>`;
    $('holders-source').textContent = `${report.source} · ${report.version}。占比分母：${report.denominator}，${finite(report.totalShares) ? number(report.totalShares) + '份' : '缺失'}；报告期末 ${report.reportAt}。`;
    syncNotes();
  }
  function openHolders(id) {
    holdersFundId = id;
    renderHolders();
    $('holders-dialog').showModal();
    $('holders-period').focus();
  }
  function context() {
    const scenario = config.scenarios.find(item => item.id === state.scenario);
    const data = pools.find(item => item.id === state.scenario);
    if (!models.has(scenario.id)) models.set(scenario.id, math.createModel(config, scenario, data));
    const model = models.get(scenario.id);
    return { scenario, data, model, result: model.evaluate(state.date, replayMode, state.group) };
  }
  function setMetric(id, value) {
    const element = $(id);
    element.className = 'flow-metric-value numeric ' + tone(value);
    element.innerHTML = `${amount(value)}<span>亿元</span>`;
  }
  function visibleFunds() {
    return context().data.funds.filter(fund => !state.group || member(fund.id).group === state.group);
  }
  function fillControls(resetGroup = false) {
    const { data } = context();
    const groups = [...new Set(data.funds.map(fund => member(fund.id).group))];
    if (resetGroup || !groups.includes(state.group)) state.group = '';
    $('group').innerHTML = '<option value="">全部分组</option>' + groups.map(group => `<option value="${esc(group)}">${esc(group)}</option>`).join('');
    $('group').value = state.group;
    $('observation-date').min = data.calendar.at(-260);
    $('observation-date').max = data.asOf;
    $('observation-date').value = state.date;
    if (!visibleFunds().some(fund => fund.id === state.fund)) state.fund = visibleFunds()[0]?.id || null;
  }
  function render() {
    const { scenario, data, model, result } = context();
    if (!visibleFunds().some(fund => fund.id === state.fund)) state.fund = visibleFunds()[0]?.id || null;
    $('pool-subtitle').textContent = `${state.group || '全部分组'} · ${result.enabledCount} 只启用 ETF · 观察日 ${dateText(state.date)}`;
    $('scenario-description').textContent = ' ' + scenario.description;
    $('version-badge').textContent = result.version;
    $('mode-description').textContent = '按当前观察池回算历史（事后结果）';
    document.querySelectorAll('[data-days]').forEach(button => button.setAttribute('aria-pressed', String(Number(button.dataset.days) === state.days)));
    $('day-label').textContent = result.partial ? '部分成员金额小计' : '当日净申赎估算';
    setMetric('metric-day', result.amount);
    setMetric('metric-five', model.cumulative(state.date, 5, replayMode, state.group));
    setMetric('metric-twenty', model.cumulative(state.date, 20, replayMode, state.group));
    $('metric-day-note').textContent = !result.validCount ? '暂无可参与合计的成员' : result.partial ? '关键数据未齐，不代表完整观察池' : '份额日变化 × 同日单位净值';
    $('metric-twenty-note').textContent = '按当前观察池回算历史';
    $('metric-coverage').innerHTML = `${result.validCount}<span class="flow-denominator">/ ${result.enabledCount}</span><span>只</span>`;
    $('coverage-note').textContent = result.enabledCount - result.validCount ? `${result.enabledCount - result.validCount} 只未参与 · 原因见成员表` : '必需输入齐备 · 同步条件另判';
    renderConditions(result, model, scenario);
    renderMembers(result);
    renderAggregate();
    renderDetails();
    const complete = model.series(state.date, 260, replayMode, state.group).filter(point => finite(point.amount) && !point.partial).at(-1);
    $('data-status').innerHTML = `<span><strong>数据与版本</strong> ${esc(data.source)}</span><span>输入归属 ${dateText(state.date)} · ${esc(data.inputVersion)}</span><span>完整金额覆盖至 ${complete ? dateText(complete.date) : '尚未齐备'}</span><span>模拟计算 ${esc(result.calculatedAt)}（北京时间）</span><span>规则 ${esc(result.ruleVersion)} · 按当前观察池回算历史（事后结果）</span>`;
    syncNotes();
  }
  function renderConditions(result, model, scenario) {
    const { c1, c2 } = result;
    let why = result.partial ? '已准备成员缺关键输入，暂不作完整观察池判断。' : result.validCount < 2 ? '有效成员不足 2 只，同步条件无法判断；单只数据仍可查看。' : 'C1 与 C2 需在同一方向同时成立。';
    if (scenario.parametersPending) why = '阈值尚未确认，先显示数据与条件说明。';
    if (result.signal === '历史不足') why = `至少需要 ${result.historyMinimum} 个连续交易日的必需输入，补齐前不计入合计。`;
    const streak = model.streak(state.date, replayMode, state.group);
    $('signal-summary').innerHTML = `<div class="flow-signal"><span class="flow-signal-label">${esc(result.signal)}${result.signal.startsWith('异常') ? '<small>示例</small>' : ''}</span><p>${esc(why)}</p></div>`;
    $('condition-content').innerHTML = `<div class="flow-condition"><div class="flow-condition-title"><span class="flow-condition-id">C1</span><strong>净申赎量级</strong><span class="flow-condition-state">${scenario.parametersPending ? '参数待确认' : esc(c1.status)}</span></div><p>当日 <b class="numeric ${tone(result.amount)}">${amount(result.amount)}</b> 亿元</p><div class="flow-condition-values"><span>净申购门槛 <b class="numeric">${amount(c1.upper)}</b></span><span>净赎回门槛 <b class="numeric">${amount(c1.lower)}</b></span></div><small>此前 ${config.rules.window} 日，同一成员集 · 门槛单位：亿元</small></div>
      <div class="flow-condition"><div class="flow-condition-title"><span class="flow-condition-id">C2</span><strong>有效成员同步</strong><span id="c2-status" class="flow-condition-state">${c2.count < 2 ? '数据不足' : scenario.parametersPending ? '参数待确认' : c2.inMet ? '净申购同步' : c2.outMet ? '净赎回同步' : '未达同步比例'}</span></div><div class="flow-sync-row"><span>增加 <b class="numeric">${c2.positiveCount} / ${c2.count}</b></span><span>减少 <b class="numeric">${c2.negativeCount} / ${c2.count}</b></span></div><div class="flow-sync-track" aria-hidden="true"><span class="flow-sync-in" style="width:${c2.count >= 2 ? c2.positiveCount / c2.count * 100 : 0}%"></span><span class="flow-sync-out" style="width:${c2.count >= 2 ? c2.negativeCount / c2.count * 100 : 0}%"></span></div><small>${c2.count < 2 ? '至少 2 只有效成员才计算同步比例' : `同向达到 ${number(config.rules.directionRatio * 100)}% 才成立；零变化只计分母`}</small></div>
      <div class="flow-streak">${streak ? `连续 ${Math.abs(streak)} 日净${streak > 0 ? '申购' : '赎回'}（方向描述）` : `连续 ${config.rules.streak} 日同向：未满足或数据不足`}</div>`;
  }
  function statusFor(id, result) {
    const found = result.items.find(item => item.id === id);
    if (found) return found;
    const item = member(id);
    const { model, data } = context();
    const row = model.rows.get(id)?.[data.calendar.indexOf(state.date)] || {};
    const date = data.asOf;
    const status = item.disabledAt && date >= item.disabledAt ? '已停用' : item.enabledAt > date ? '未启用' : '历史不足';
    return { id, member: item, row, status, enabled: false };
  }
  function renderMembers(result) {
    const funds = visibleFunds();
    $('members-subtitle').textContent = `${funds.length} 条配置 · 持有人报告示例`;
    $('member-rows').innerHTML = funds.map(fund => {
      const item = statusFor(fund.id, result), meta = item.member;
      return `<tr data-member-id="${esc(fund.id)}" ${fund.id === state.fund ? 'class="selected"' : ''}><th scope="row"><button class="flow-member-button" data-fund="${esc(fund.id)}" aria-pressed="${fund.id === state.fund}"><span>${esc(meta.name)}</span><small><span class="numeric">${esc(meta.code)}</span> · ${esc(meta.trackingIndex)}${meta.draft ? ' · 草稿' : ''}</small></button></th>${holdingCell(fund)}${institutionChangeCell(fund)}</tr>`;
    }).join('');
    $('members-holding-note').textContent = '报告期末持有情况，非实时仓位。占比与份额变化可不同向；缺失不按零计算。';
    const excluded = result.items.filter(item => item.enabled && item.status !== '有效');
    $('exclusions').textContent = excluded.length ? '未参与：' + excluded.map(item => `${item.member.name}（${item.status}）`).join('；') + '。' : '合计仅包含当次有效成员；停用不删除，加入必须由用户确认。';
  }
  function chartBase() {
    const font = css('font'), label = { color: css('muted'), fontFamily: font, fontSize: parseFloat(css('text-xs')) };
    return { label, options: { animation: false, textStyle: { fontFamily: font }, tooltip: { trigger: 'axis', confine: true, backgroundColor: css('surface'), borderColor: css('line'), textStyle: { color: css('text'), fontSize: parseFloat(css('text-sm')) } } } };
  }
  function aggregateReadout(index) {
    aggregateCursor = Math.max(0, Math.min(aggregatePoints.length - 1, index));
    const point = aggregatePoints[aggregateCursor];
    if (!point) return;
    $('aggregate-readout').innerHTML = `<time class="numeric">${dateText(point.date)}</time><span>${point.partial ? '部分小计' : '净申赎'} <strong class="numeric ${tone(point.amount)}">${amount(point.amount)}</strong> 亿元</span><span>有效 ${point.validCount}/${point.enabledCount} · ${esc(point.version)}</span>`;
  }
  function renderAggregate() {
    const { model } = context();
    aggregatePoints = model.series(state.date, state.days, replayMode, state.group);
    const { label, options } = chartBase();
    let total = 0, complete = true;
    const cumulative = aggregatePoints.map(point => {
      if (!finite(point.amount) || point.partial) complete = false;
      if (!complete) return null;
      total += point.amount;
      return total / 1e8;
    });
    $('trend-subtitle').textContent = `${dateText(aggregatePoints[0]?.date)} — ${dateText(state.date)} · 按当前观察池回算历史（事后结果）`;
    $('trend-footnote').textContent = '柱：每日净申赎估算。线：所示区间累计；遇缺口中断。悬停或用 ← → 查看。';
    charts.aggregate.setOption({ ...options, grid: { left: 48, right: 48, top: 16, bottom: 28 },
      xAxis: { type: 'category', data: aggregatePoints.map(point => point.date), axisTick: { show: false }, axisLine: { lineStyle: { color: css('line') } }, axisLabel: { ...label, hideOverlap: true, formatter: value => value.slice(5).replace('-', '/') } },
      yAxis: [0, 1].map(axis => ({ type: 'value', position: axis ? 'right' : 'left', splitNumber: 4, axisLabel: { ...label, formatter: value => number(value) }, splitLine: { show: !axis, lineStyle: { color: css('line'), type: 'dashed' } } })),
      tooltip: { ...options.tooltip, formatter: params => {
        const point = aggregatePoints[params[0]?.dataIndex];
        return point ? `${dateText(point.date)} · ${esc(point.version)}<br>${point.partial ? '部分小计' : '净申赎'}：${amount(point.amount)} 亿元<br>有效成员：${point.validCount} / ${point.enabledCount}<br>区间累计：${number(cumulative[params[0].dataIndex])} 亿元` : '';
      } },
      series: [{ name: '每日净申赎', type: 'bar', barMaxWidth: 10, data: aggregatePoints.map(point => ({ value: finite(point.amount) ? point.amount / 1e8 : null, itemStyle: { color: css(tone(point.amount)) } })), markLine: { silent: true, symbol: 'none', label: { show: false }, data: [{ yAxis: 0 }], lineStyle: { color: css('subtle'), width: 1, type: 'solid' } } },
        { name: '区间累计', type: 'line', yAxisIndex: 1, data: cumulative, showSymbol: false, connectNulls: false, lineStyle: { color: css('accent'), width: 2 }, itemStyle: { color: css('accent') } }],
      graphic: aggregatePoints.some(point => finite(point.amount)) ? [] : [{ type: 'text', left: 'center', top: 'middle', style: { text: '历史或输入不足 · 暂无可用合计', fill: css('muted'), font: `${parseFloat(css('text-md'))}px ${css('font')}` } }]
    }, { notMerge: true });
    aggregateReadout(aggregatePoints.length - 1);
  }
  const sameDayClose = point => point.closeDate === point.date && finite(point.close) && point.close > 0 ? point.close : null;
  function singleReadout(index) {
    singleCursor = Math.max(0, Math.min(singlePoints.length - 1, index));
    const row = singlePoints[singleCursor];
    if (!row) return;
    $('single-readout').innerHTML = `<time class="numeric">${dateText(row.date)}</time><span>总份额 <b class="numeric">${unsignedAmount(row.totalShares)}</b> 亿份</span><span>收盘价 <b class="numeric flow-price-value">${number(sameDayClose(row))}</b> 元</span><span>${state.singleView === 'shares' ? `增减 <b class="numeric ${tone(row.change)}">${shareChangeText(row.change)}</b>` : `成交额 <b class="numeric">${unsignedAmount(row.turnover)}</b> 亿元`}</span>`;
  }
  function renderDetails() {
    const { model, data } = context();
    const meta = member(state.fund), fund = data.funds.find(item => item.id === state.fund);
    const holdersOpen = $('holders-open');
    holdersOpen.disabled = !fund || !holdingReport(fund);
    holdersOpen.setAttribute('aria-label', meta ? `查看${meta.name}股东持股明细` : '股东持股明细');
    if (!meta || !fund) return;
    const all = model.rows.get(state.fund), end = data.calendar.indexOf(state.date) + 1;
    singlePoints = all.slice(Math.max(0, end - state.days), end);
    const row = all[end - 1];
    $('single-title').textContent = meta.name;
    $('single-subtitle').textContent = `${meta.code} · ${meta.exchange} · ${meta.manager}`;
    $('single-metrics').innerHTML = `<div><span>总份额</span><strong class="numeric">${unsignedAmount(row.totalShares)}<small>亿份</small></strong></div><div><span>份额日变化</span><strong class="numeric ${tone(row.change)}">${shareChange(row.change).value}<small>${shareChange(row.change).unit}</small></strong></div><div><span>同日单位净值</span><strong class="numeric">${finite(row.nav) ? number(row.nav) : '等待净值'}<small>${finite(row.nav) ? '元' : ''}</small></strong></div>`;
    const dailyCash = cashChange(row.flow);
    $('single-metrics').insertAdjacentHTML('beforeend', `<div title="份额变化 × 同日净值的净申赎估算"><span>资金净流入</span><strong class="numeric ${tone(row.flow)}">${dailyCash.value}<small>${dailyCash.unit}</small></strong></div>`);
    // 使用完整交易日序列，60日累计不受图表选20日窗口的影响。
    $('single-flow-totals').innerHTML = [5, 20, 60].map(days => {
      const rows = all.slice(Math.max(0, end - days), end);
      const total = rows.length === days && rows.every(point => finite(point.flow)) ? rows.reduce((sum, point) => sum + point.flow, 0) : null;
      return `<span data-flow-days="${days}" title="截至${dateText(state.date)}，含当日的最近${days}个交易日净申赎估算；缺少任一天有效输入则不计算"><span>${days}日净流入</span><b class="numeric ${tone(total)}">${cashChangeText(total)}</b></span>`;
    }).join('');
    $('single-subchart-title').textContent = state.singleView === 'shares' ? '份额增减' : '成交额';
    document.querySelectorAll('[data-view]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.view === state.singleView)));
    const { label, options } = chartBase();
    const shareView = state.singleView === 'shares';
    const shareColor = css('accent'), priceColor = css('flow-price');
    const closes = singlePoints.map(sameDayClose);
    const axisGrid = { show: true, lineStyle: { color: css('line'), type: 'dashed' } };
    const captionFont = `${label.fontSize}px ${css('font')}`;
    charts.single.setOption({ ...options, grid: [{ left: 76, right: 48, top: 22, height: 121 }, { left: 76, right: 48, top: 206, bottom: 24 }],
      xAxis: [0, 1].map(index => ({ type: 'category', gridIndex: index, data: singlePoints.map(point => point.date), axisTick: { show: false }, axisLine: { show: !!index, lineStyle: { color: css('line') } }, axisLabel: { ...label, show: !!index, hideOverlap: true, formatter: value => value.slice(5).replace('-', '/') } })),
      yAxis: [
        { type: 'value', gridIndex: 0, position: 'left', scale: true, splitNumber: 2, axisLabel: { ...label, color: shareColor, formatter: value => number(value) }, splitLine: axisGrid },
        { type: 'value', gridIndex: 1, position: 'left', splitNumber: 2, axisLabel: { ...label, formatter: value => shareView ? shareChangeText(value * 1e8).replace('份', '') : number(value) }, splitLine: axisGrid },
        { type: 'value', gridIndex: 0, position: 'right', scale: true, splitNumber: 2, minInterval: 0.01, show: closes.some(finite), axisLabel: { ...label, color: priceColor, formatter: value => number(value) }, splitLine: { show: false } }
      ],
      axisPointer: { link: [{ xAxisIndex: 'all' }] },
      graphic: [
        { type: 'text', top: 0, left: 0, style: { text: '总份额 · 亿份', fill: shareColor, font: captionFont } },
        { type: 'text', top: 0, right: 0, style: { text: '收盘价 · 元', fill: priceColor, font: captionFont } }
      ],
      tooltip: { ...options.tooltip, formatter: params => {
        // 两个网格的系列可能同时触发；按唯一日期记录渲染，不拼接系列默认提示。
        const point = singlePoints[params[0]?.dataIndex];
        if (!point) return '';
        const fields = [
          ['总份额', unsignedAmount(point.totalShares) + ' 亿份', ''],
          ['份额增减', shareChangeText(point.change), tone(point.change)],
          ['申购净流入（估算）', cashChangeText(point.flow), tone(point.flow)],
          ['收盘价', number(sameDayClose(point)) + ' 元', 'flow-price-value'],
          ['成交额', unsignedAmount(point.turnover) + ' 亿元', '']
        ];
        return `<div class="flow-single-tooltip"><time class="numeric">${dateText(point.date)}</time>${fields.map(([name, value, color]) => `<div class="flow-tooltip-row"><span>${name}</span><strong class="numeric ${color}">${value}</strong></div>`).join('')}<small>份额变化 × 同日净值；负值为净赎回</small></div>`;
      } },
      series: [
        { name: '总份额', type: 'line', data: singlePoints.map(point => finite(point.totalShares) ? point.totalShares / 1e8 : null), showSymbol: false, connectNulls: false, lineStyle: { color: shareColor, width: 2 }, itemStyle: { color: shareColor } },
        { name: shareView ? '份额增减' : '成交额', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 9, data: singlePoints.map(point => { const value = shareView ? point.change : point.turnover; return { value: finite(value) ? value / 1e8 : null, itemStyle: { color: css(shareView ? tone(value) : 'bar') } }; }) },
        { name: '收盘价', type: 'line', yAxisIndex: 2, data: closes, showSymbol: false, connectNulls: false, lineStyle: { color: priceColor, width: 2 }, itemStyle: { color: priceColor } }
      ]
    }, { notMerge: true });
    singleReadout(singlePoints.length - 1);
    const marketWindow = all.slice(end - 21, end - 1);
    const marketMean = marketWindow.length === 20 && marketWindow.every(point => finite(point.marketAmount)) ? marketWindow.reduce((total, point) => total + point.marketAmount, 0) / 20 : null;
    const indexWindow = all.slice(end - 5, end);
    const indexFive = indexWindow.length === 5 && indexWindow.every(point => finite(point.indexChange)) ? indexWindow.reduce((total, point) => total * (1 + point.indexChange), 1) - 1 : null;
    $('market-context').innerHTML = `<span><b>${esc(meta.trackingIndex)}</b> 当日 <em class="${tone(row.indexChange)}">${pct(row.indexChange)}</em> / 5日 <em class="${tone(indexFive)}">${pct(indexFive)}</em></span><span>${esc(row.marketScope || '市场')}成交额 ${finite(row.marketAmount) ? number(row.marketAmount / 1e12) + '万亿元' : '—'} · 前20日均值 ${positiveRatio(row.marketAmount, marketMean)} 倍</span><span>成交额占基金净资产比例 ${finite(row.turnoverRatio) ? number(row.turnoverRatio * 100) + '%' : '—'}</span>`;
    renderEvents(fund);
  }
  function positiveRatio(numerator, denominator) { return finite(numerator) && finite(denominator) && denominator > 0 ? number(numerator / denominator) : '—'; }
  function renderEvents(fund) {
    const events = fund.events.filter(event => event.publishedAt <= state.date);
    $('event-content').innerHTML = events.length ? events.map(event => `<article class="flow-event"><div class="flow-event-date numeric">${dateText(event.publishedAt)}<small>公告 / 披露日</small></div><div><button class="flow-text-button" data-event="${esc(event.id)}">${esc(event.title)} ↗</button><p>${esc(event.scope)}</p><small>${event.date ? '发生 / 所属日 ' + dateText(event.date) : '发生日期未知'}</small></div></article>`).join('') : '<p class="flow-empty">该观察日尚无已公开的示例事件</p>';
  }
  function openDialog(title, content, trigger) {
    lastDialogTrigger = trigger || document.activeElement;
    $('dialog-title').textContent = title;
    $('dialog-content').innerHTML = content;
    $('detail-dialog').showModal();
    $('dialog-close').focus();
  }
  function openConfig() {
    const { scenario, data, model } = context();
    const fields = [['代码', 'code'], ['名称', 'name'], ['管理人', 'manager'], ['交易所', 'exchange'], ['跟踪指数', 'trackingIndex'], ['所属分组', 'group'], ['启用日期（含）', 'enabledAt'], ['停用日期（不含）', 'disabledAt']];
    openDialog('观察池配置与版本', `<p class="flow-dialog-intro">${esc(scenario.description)} 加入需用户确认；停用只设日期，不删除历史。本面板只展示配置。</p><h3>版本记录</h3><div class="flow-version-list">${scenario.versions.map(version => `<p><strong>${esc(version.id)}</strong> · 生效 ${dateText(version.effectiveAt)}<small>${esc(version.note)} · ${version.members.length} 条保留配置 · 用户确认记录：原型演示</small></p>`).join('')}</div><p class="flow-dialog-intro">当前重算成员 ${model.currentIds.length} 只；固定当前已准备的启用成员，历史输入截至所选日，原结果不变。</p>${data.funds.map(fund => { const item = member(fund.id); return `<section class="flow-config-entry"><h3>${esc(item.name)}</h3><dl>${fields.map(([label, key]) => `<dt>${label}</dt><dd>${esc(item[key] || '未设置')}</dd>`).join('')}<dt>加入依据</dt><dd><button class="flow-text-button" data-evidence="${esc(item.id)}">${esc(item.basis.label)} ↗</button><small>${esc(item.basis.href)} · 示例定位，非真实原文</small></dd></dl></section>`; }).join('')}`);
  }
  function evidenceDialog(id, eventId) {
    const fund = context().data.funds.find(item => item.id === id);
    if (!fund) return;
    const evidence = fund.evidence;
    const event = eventId ? fund.events.find(item => item.id === eventId) : null;
    const title = event ? event.title : evidence.title;
    const publishedAt = event ? event.publishedAt : evidence.publishedAt;
    const content = publishedAt > state.date ? `<p class="flow-dialog-intro">未在观察日公开。此示例资料于 ${dateText(publishedAt)} 发布，晚于所选观察日 ${dateText(state.date)}，不展示内容，也不用于当时判断。</p>` : `<span class="sample-label">虚构示例 · 无真实原件</span><p class="flow-dialog-intro">${esc(event ? event.text : evidence.text)}</p><dl class="flow-evidence-fields"><dt>涉及范围</dt><dd>${esc(event ? event.scope : member(id).name)}</dd><dt>${event ? '发生 / 所属日' : '报告期末'}</dt><dd>${esc(event ? event.date || '未知；图上按公告日展示' : evidence.reportAt)}</dd><dt>发布时间</dt><dd>${esc(event ? event.publishedAt : evidence.publishedAt)}</dd><dt>来源定位</dt><dd>${esc(evidence.location)}</dd><dt>示例资料版本</dt><dd>DEMO-D1</dd></dl><p class="flow-dialog-intro">正式材料应使用可核对的原文链接和页码；加入观察池需用户确认，不能从报告自动加入。</p>`;
    if ($('detail-dialog').open) { $('dialog-title').textContent = title; $('dialog-content').innerHTML = content; }
    else openDialog(title, content);
  }
  function syncNotes() { document.querySelectorAll('.data-notes').forEach(element => { element.hidden = !$('notes-toggle').checked; }); }
  function keyboardChart(event, which) {
    const points = which === 'aggregate' ? aggregatePoints : singlePoints;
    const cursor = which === 'aggregate' ? aggregateCursor : singleCursor;
    const moves = { ArrowLeft: cursor - 1, ArrowRight: cursor + 1, Home: 0, End: points.length - 1 };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const index = Math.max(0, Math.min(points.length - 1, moves[event.key]));
    (which === 'aggregate' ? aggregateReadout : singleReadout)(index);
    charts[which].dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: index });
  }
  $('scenario').innerHTML = config.scenarios.map(scenario => `<option value="${esc(scenario.id)}">${esc(scenario.label)}</option>`).join('');
  $('scenario').value = state.scenario;
  $('scenario').addEventListener('change', event => { state.scenario = event.target.value; state.date = context().data.asOf; fillControls(true); render(); });
  $('group').addEventListener('change', event => { state.group = event.target.value; render(); });
  $('observation-date').addEventListener('change', event => {
    const { data } = context();
    const valid = data.calendar.filter(date => date >= data.calendar.at(-260) && date <= event.target.value);
    if (!valid.length || event.target.value > data.asOf) { $('date-feedback').textContent = '请选择示例数据覆盖范围内的日期。'; $('date-feedback').hidden = false; event.target.value = state.date; return; }
    state.date = valid.at(-1);
    $('date-feedback').hidden = state.date === event.target.value;
    $('date-feedback').textContent = `所选日无示例记录，已使用前一模拟交易日 ${dateText(state.date)}。`;
    event.target.value = state.date;
    render();
  });
  $('range').addEventListener('click', event => { const button = event.target.closest('[data-days]'); if (button) { state.days = Number(button.dataset.days); render(); } });
  $('single-view').addEventListener('click', event => { const button = event.target.closest('[data-view]'); if (button) { state.singleView = button.dataset.view; renderDetails(); } });
  $('member-rows').addEventListener('click', event => {
    const row = event.target.closest('[data-member-id]');
    if (!row) return;
    state.fund = row.dataset.memberId;
    renderMembers(context().result);
    renderDetails();
    $('member-rows').querySelector('.selected [data-fund]')?.focus({ preventScroll: true });
  });
  document.addEventListener('click', event => {
    const evidence = event.target.closest('[data-evidence]');
    if (evidence) evidenceDialog(evidence.dataset.evidence);
    const entry = event.target.closest('[data-event]');
    if (entry) evidenceDialog(state.fund, entry.dataset.event);
  });
  $('config-open').addEventListener('click', openConfig);
  $('holders-open').addEventListener('click', () => openHolders(state.fund));
  $('holders-period').addEventListener('change', event => {
    const fund = context().data.funds.find(item => item.id === holdersFundId);
    holdingPeriods.set(holdingKey(fund), event.target.value);
    renderHolders();
    renderMembers(context().result);
  });
  $('holders-close').addEventListener('click', () => $('holders-dialog').close());
  $('holders-dialog').addEventListener('close', () => $('holders-open').focus({ preventScroll: true }));
  $('dialog-close').addEventListener('click', () => $('detail-dialog').close());
  $('detail-dialog').addEventListener('close', () => lastDialogTrigger?.focus({ preventScroll: true }));
  $('notes-toggle').addEventListener('change', syncNotes);
  $('aggregate-chart').addEventListener('keydown', event => keyboardChart(event, 'aggregate'));
  $('single-chart').addEventListener('keydown', event => keyboardChart(event, 'single'));
  charts.aggregate.on('updateAxisPointer', event => { const index = event.axesInfo?.[0]?.value; if (Number.isInteger(index)) aggregateReadout(index); });
  charts.single.on('updateAxisPointer', event => { const index = event.axesInfo?.[0]?.value; if (Number.isInteger(index)) singleReadout(index); });
  document.addEventListener('wolf-theme-change', () => { renderAggregate(); renderDetails(); });
  new ResizeObserver(() => Object.values(charts).forEach(chart => chart.resize())).observe($('main'));
  fillControls();
  render();
}());
