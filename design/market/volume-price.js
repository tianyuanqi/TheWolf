(function () {
  'use strict';
  const mock = window.WolfMock;
  const math = window.WolfVolumePriceMath;
  const ma = window.WolfMA;
  const $ = id => document.getElementById(id);
  $('vp-ma-settings').innerHTML = ma.settings([{ id: 'vp-price-ma', label: '价格均线' }, { id: 'vp-amount-ma', label: '成交额均线' }]);
  const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const size = name => parseFloat(css('text-' + name));
  const number = (value, digits = 2) => Number.isFinite(value)
    ? value.toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits }) : '—';
  const signed = value => Number.isFinite(value) ? `${value > 0 ? '+' : value < 0 ? '−' : ''}${number(Math.abs(value) * 100)}%` : '—';
  const percent = value => Number.isFinite(value) ? number(value * 100) + '%' : '—';
  const tone = value => !Number.isFinite(value) || value === 0 ? 'flat' : value > 0 ? 'up' : 'down';
  const amount = value => Number.isFinite(value) ? number(value / 1e8) : '—';
  const multiple = value => Number.isFinite(value) ? number(value) + ' 倍' : '—';
  const indices = mock.indices.map(item => ({
    ...item,
    rows: math.series(item.bars, mock.volumePrice.scopes.find(scope => scope.code === item.code).breadth)
  }));
  const state = { code: indices[0].code, days: 250, date: mock.asOf, page: 0, priceMA: new Set(ma.defaults), amountMA: new Set(ma.defaults) };
  const selected = () => indices.find(item => item.code === state.code);
  const visible = () => selected().rows.slice(-state.days);
  const observed = () => selected().rows.find(row => row.date === state.date);
  let chart;

  $('as-of').textContent = mock.asOf;
  $('as-of').dateTime = mock.asOf;
  $('updated-at').textContent = mock.updatedAt;
  $('updated-at').dateTime = mock.updatedAt.replace(' ', 'T') + '+08:00';
  $('vp-indices').innerHTML = indices.map(item => `<button class="vp-index-tab" data-code="${item.code}" aria-pressed="${item.code === state.code}"><strong>${item.name}</strong><small class="numeric">${item.code}</small></button>`).join('');

  function renderMetrics(row) {
    $('vp-observed-date').textContent = row.date;
    $('vp-observed-date').dateTime = row.date;
    $('vp-current-label').textContent = row.date === mock.asOf ? '最新' : '历史观察';
    $('vp-reset').disabled = row.date === mock.asOf;
    $('vp-scope-name').textContent = selected().name;
    const known = row.breadth?.missing > 0;
    const fields = [
      ['指数收盘', number(row.close), '点', `<strong class="${tone(row.daily)}">${signed(row.daily)}</strong> 较前一日`],
      ['当日成交额', amount(row.amount), '亿元', `前20日均额 ${amount(row.baseline)} 亿元`],
      ['成交相对强度', number(row.ratio), '倍', Number.isFinite(row.ratio) ? `较前20日均额 ${signed(row.ratio - 1)}` : '完整20日基准不足'],
      [known ? '上涨占比 · 已知样本' : '成分股上涨占比', Number.isFinite(row.breadth?.share) ? number(row.breadth.share * 100) : '—', '%', row.breadth ? `${number(row.breadth.advancing, 0)} / ${number(row.breadth.valid, 0)} 家有效样本${known ? ' · 有缺数' : ''}` : '当日成分分布缺失']
    ];
    $('vp-metrics').innerHTML = fields.map(([label, value, unit, detail]) => `<div class="vp-metric"><p class="vp-metric-label">${label}</p><p class="vp-metric-value numeric">${value}<small>${value === '—' ? '' : unit}</small></p><p class="vp-metric-detail">${detail}</p></div>`).join('');
  }

  /** 摘要直接引用同日计算值；不根据图形生成未验证的金融判断。 */
  function renderInsight(row) {
    const relation = math.relation(row);
    $('vp-relation').textContent = relation.label;
    const amountDifference = Number.isFinite(row.ratio) ? Math.abs(row.ratio - 1) : null;
    const activityCopy = row.ratio > 1 ? '高' : row.ratio < 1 ? '低' : '相等';
    $('vp-relation-copy').textContent = Number.isFinite(row.ratio)
      ? `成交额为前20日均额的 ${number(row.ratio)} 倍${row.ratio === 1 ? '，与基准相等。' : `，比基准${activityCopy} ${percent(amountDifference)}。`}`
      : '当前数据不足以比较成交活跃度。';
    const facts = [
      ['价格方向', `${selected().name}当日${row.daily > 0 ? '上涨' : row.daily < 0 ? '下跌' : row.daily === 0 ? '持平' : '涨跌未知'} ${Number.isFinite(row.daily) ? percent(Math.abs(row.daily)) : ''}。`],
      ['成交活跃度', `${relation.activity}。基准不含观察日，不随显示窗口变化。`],
      ['上涨参与面', row.breadth && Number.isFinite(row.breadth.share)
        ? `${row.breadth.missing ? '已知样本中，' : ''}${number(row.breadth.advancing, 0)} 家上涨，占有效样本 ${percent(row.breadth.share)}。`
        : '当日缺少可判断涨跌的有效样本。']
    ];
    $('vp-observations').innerHTML = facts.map(([title, copy], index) => `<div class="vp-observation"><span class="numeric">0${index + 1}</span><div><strong>${title}</strong><p>${copy}</p></div></div>`).join('');
  }

  function renderBreadth(row) {
    const breadth = row.breadth;
    if (!breadth || !breadth.valid) {
      $('vp-breadth-content').innerHTML = '<p class="vp-coverage">当日暂无有效成分股涨跌分布，无法计算上涨占比。</p>';
      return;
    }
    const groups = [['上涨', breadth.advancing, 'up'], ['下跌', breadth.declining, 'down'], ['平盘', breadth.unchanged, 'flat']];
    const bars = groups.map(([label, value, color]) => `<span class="vp-bg-${color}" style="flex-grow:${value};${value === 0 ? 'display:none' : ''}" title="${label} ${value} 家"></span>`).join('');
    $('vp-breadth-content').innerHTML = `
      <div class="vp-breadth-head"><p class="vp-breadth-number numeric">${percent(breadth.share)}<small>${breadth.missing ? '已知样本上涨' : '成分股上涨'}</small></p><span class="vp-breadth-total">${row.date.slice(5)} · ${number(breadth.total, 0)} 家模拟成分</span></div>
      <div class="vp-breadth-bar" role="img" aria-label="上涨${breadth.advancing}家，下跌${breadth.declining}家，平盘${breadth.unchanged}家；分母${breadth.valid}家">${bars}</div>
      <div class="vp-breadth-legend">${groups.map(([label, value, color]) => `<div><p><i class="vp-bg-${color}" aria-hidden="true"></i>${label}</p><strong class="numeric ${color}">${number(value, 0)}</strong></div>`).join('')}</div>
      <p class="vp-coverage${breadth.missing ? ' vp-incomplete' : ''}">有效 ${number(breadth.valid, 0)} 家 · 停牌 ${breadth.suspended} 家 · 缺失 ${breadth.missing} 家${breadth.missing ? '<br>存在缺数，当前比例仅代表已知样本。' : ''}</p>`;
  }

  function renderTable() {
    const rows = visible().slice().reverse();
    const start = state.page * 5;
    $('vp-history-body').innerHTML = rows.slice(start, start + 5).map(row => `<tr aria-selected="${row.date === state.date}"><td><button class="numeric" data-date="${row.date}" aria-label="查看${row.date}的量价数据" aria-pressed="${row.date === state.date}">${row.date}</button></td><td class="numeric ${tone(row.daily)}">${signed(row.daily)}</td><td class="numeric">${amount(row.amount)}</td><td class="numeric">${multiple(row.ratio)}</td><td class="numeric" title="${row.breadth?.missing ? '成分分布有缺数，仅代表已知样本' : '上涨家数除以有效样本'}">${percent(row.breadth?.share)}${row.breadth?.missing ? '*' : ''}</td></tr>`).join('');
    $('vp-page-info').textContent = `${start + 1}—${Math.min(start + 5, rows.length)} / ${rows.length} 日 · * 为已知样本`;
    $('vp-prev').disabled = state.page === 0;
    $('vp-next').disabled = start + 5 >= rows.length;
  }

  function renderReadout(row) {
    $('vp-chart-readout').innerHTML = `<span class="numeric">${row.date}</span><span>收盘 <strong class="numeric">${number(row.close)}</strong></span><span>成交额 <strong class="numeric">${amount(row.amount)} 亿</strong></span><span>相对均额 <strong class="numeric">${multiple(row.ratio)}</strong></span>`;
  }


  function renderMAReadout(date) {
    const bars = selected().bars, index = bars.findIndex(row => row.date === date);
    $('vp-ma-readout').innerHTML = `<div class="ma-readout-row"><b>${date} · 光标均线</b></div><div class="ma-readout-row"><b>价格（点）</b>${ma.readout(bars, index, state.priceMA, 'close')}</div><div class="ma-readout-row"><b>成交额（亿元）</b>${ma.readout(bars, index, state.amountMA, 'amount', 1e8)}</div>`;
  }

  function selectionMark() {
    return { silent: true, symbol: 'none', label: { show: false }, lineStyle: { color: css('accent'), type: 'dashed', opacity: .65, width: 1 }, data: [{ xAxis: state.date }] };
  }

  /** 两图严格共用日期；价格MA含当日，成交基准排除当日。 */
  function chartOptions() {
    const rows = visible();
    const axisLabel = { color: css('muted'), fontSize: size('xxs'), hideOverlap: true };
    const splitLine = { lineStyle: { color: css('line'), type: 'dashed' } };
    const series = [
      { id: 'vp-price', name: '收盘', type: 'line', data: rows.map(row => row.close), showSymbol: false, connectNulls: false, lineStyle: { color: css('accent'), width: 2 }, itemStyle: { color: css('accent') }, markLine: selectionMark() },
      { id: 'vp-amount', name: '成交额', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 14, data: rows.map(row => ({ value: Number.isFinite(row.amount) ? row.amount / 1e8 : null, itemStyle: { color: css(tone(row.daily)), opacity: .65 } })), markLine: selectionMark() },
      { id: 'vp-baseline', name: '前20日均额', type: 'line', xAxisIndex: 1, yAxisIndex: 1, data: rows.map(row => Number.isFinite(row.baseline) ? row.baseline / 1e8 : null), showSymbol: false, connectNulls: false, lineStyle: { color: css('muted'), type: 'dashed', width: 1.5 }, itemStyle: { color: css('muted') } }
    ];
    const start = selected().bars.length - rows.length;
    series.push(...ma.series(selected().bars, state.priceMA, 'close', { start, prefix: 'vp-price' }));
    series.push(...ma.series(selected().bars, state.amountMA, 'amount', { start, prefix: 'vp-amount', axis: 1, divisor: 1e8 }));
    const top = $('vp-ma-readout').offsetHeight + 22;
    const height = $('vp-chart').clientHeight;
    const priceHeight = Math.max(90, (height - top - 90) * .63);
    const amountTop = top + priceHeight + 32;
    return {
      animation: false, textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      grid: [{ left: 20, right: 57, top, height: priceHeight }, { left: 20, right: 57, top: amountTop, bottom: 28 }],
      xAxis: [0, 1].map(gridIndex => ({ type: 'category', gridIndex, data: rows.map(row => row.date), boundaryGap: true, axisTick: { show: false }, axisLine: { show: gridIndex === 1, lineStyle: { color: css('line') } }, axisLabel: { ...axisLabel, show: gridIndex === 1, formatter: value => value.slice(5).replace('-', '/') } })),
      yAxis: [0, 1].map(gridIndex => ({ type: 'value', gridIndex, scale: gridIndex === 0, min: gridIndex === 1 ? 0 : undefined, position: 'right', splitNumber: gridIndex === 0 ? 3 : 2, axisLabel: { ...axisLabel, formatter: value => number(value, 0) }, splitLine })),
      graphic: [{ type: 'text', left: 20, top: amountTop - 20, style: { text: '┄ 固定前20日均额基准（不含当日）', fill: css('muted'), fontSize: size('xxs') } }],
      axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: css('muted'), type: 'dashed' } },
      tooltip: { trigger: 'axis', confine: true, transitionDuration: 0, backgroundColor: css('surface'), borderColor: css('line'), textStyle: { color: css('text'), fontSize: size('sm') }, axisPointer: { type: 'line' }, formatter: params => {
        const row = rows[params[0]?.dataIndex];
        if (!row) return '';
        renderMAReadout(row.date);
        return `<div class="tooltip-values"><strong>${row.date}</strong><span>收盘 ${number(row.close)} 点 · ${signed(row.daily)}</span><span>成交额 ${amount(row.amount)} 亿元</span><span>前20日均额 ${amount(row.baseline)} 亿元</span><span>相对均额 ${multiple(row.ratio)}</span><span class="vp-small-note">点击设为观察日</span></div>`;
      } }, series
    };
  }

  function drawChart() {
    if (!window.echarts) {
      $('vp-chart-notice').textContent = '本地图表库未能读取，请保留完整 design 文件夹。下方逐日表仍可查看。';
      return;
    }
    if (!chart) {
      chart = echarts.init($('vp-chart'), null, { renderer: 'canvas' });
      chart.getZr().on('click', event => {
        const point = [event.offsetX, event.offsetY];
        const grid = chart.containPixel({ gridIndex: 0 }, point) ? 0 : chart.containPixel({ gridIndex: 1 }, point) ? 1 : null;
        if (grid === null) return;
        const index = Math.round(chart.convertFromPixel({ xAxisIndex: grid }, event.offsetX));
        const row = visible()[index];
        if (row) selectDate(row.date);
      });
    }
    $('vp-price-ma').innerHTML = ma.controls(state.priceMA, selected().bars.length, 'price');
    $('vp-amount-ma').innerHTML = ma.controls(state.amountMA, selected().bars.length, 'amount');
    renderMAReadout(state.date);
    chart.setOption(chartOptions(), { notMerge: true });
  }

  function renderDay() {
    const row = observed();
    renderMetrics(row);
    renderInsight(row);
    renderBreadth(row);
    renderReadout(row);
    renderMAReadout(row.date);
    renderTable();
    if (chart) chart.setOption({ series: [{ id: 'vp-price', markLine: selectionMark() }, { id: 'vp-amount', markLine: selectionMark() }] });
  }

  function selectDate(date) {
    if (!visible().some(row => row.date === date)) return;
    state.date = date;
    state.page = Math.floor(visible().slice().reverse().findIndex(row => row.date === date) / 5);
    renderDay();
  }

  function renderAll() {
    const rows = visible();
    if (!rows.some(row => row.date === state.date)) state.date = rows.at(-1).date;
    state.page = Math.floor(rows.slice().reverse().findIndex(row => row.date === state.date) / 5);
    $('vp-visible-range').textContent = `${rows[0].date.replaceAll('-', '.')} — ${rows.at(-1).date.replaceAll('-', '.')}`;
    $('vp-indices').querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.code === state.code)));
    $('vp-range').querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(Number(button.dataset.days) === state.days)));
    renderDay();
    drawChart();
  }

  $('vp-indices').addEventListener('click', event => {
    const button = event.target.closest('[data-code]');
    if (!button) return;
    state.code = button.dataset.code;
    renderAll();
  });
  $('vp-range').addEventListener('click', event => {
    const button = event.target.closest('[data-days]');
    if (!button) return;
    state.days = Number(button.dataset.days);
    renderAll();
  });
  ['vp-price-ma', 'vp-amount-ma'].forEach(id => $(id).addEventListener('change', event => {
    const input = event.target.closest('[data-ma]'); if (!input) return;
    const chosen = input.dataset.kind === 'price' ? state.priceMA : state.amountMA;
    if (input.checked) chosen.add(Number(input.dataset.ma)); else chosen.delete(Number(input.dataset.ma));
    drawChart(); $(id).querySelector(`[data-ma="${input.dataset.ma}"]`)?.focus({ preventScroll: true });
  }));
  $('vp-history-body').addEventListener('click', event => {
    const button = event.target.closest('[data-date]');
    if (!button) return;
    selectDate(button.dataset.date);
    $('vp-history-body').querySelector(`[data-date="${state.date}"]`).focus({ preventScroll: true });
  });
  $('vp-prev').addEventListener('click', () => { state.page = Math.max(0, state.page - 1); renderTable(); });
  $('vp-next').addEventListener('click', () => { state.page = Math.min(Math.ceil(visible().length / 5) - 1, state.page + 1); renderTable(); });
  $('vp-reset').addEventListener('click', () => selectDate(mock.asOf));
  $('vp-chart').addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const rows = visible();
    let index = rows.findIndex(row => row.date === state.date);
    if (event.key === 'Home') index = 0;
    else if (event.key === 'End') index = rows.length - 1;
    else index += event.key === 'ArrowLeft' ? -1 : 1;
    selectDate(rows[Math.max(0, Math.min(rows.length - 1, index))].date);
  });
  $('notes-toggle').addEventListener('change', event => {
    document.querySelectorAll('.data-notes').forEach(note => { note.hidden = !event.target.checked; });
    chart?.resize();
  });
  $('guide-open').addEventListener('click', () => $('vp-guide').showModal());
  $('guide-close').addEventListener('click', () => $('vp-guide').close());
  document.addEventListener('wolf-theme-change', drawChart);
  new ResizeObserver(() => { if (chart) { chart.resize(); drawChart(); } }).observe($('vp-chart'));
  renderAll();
}());
