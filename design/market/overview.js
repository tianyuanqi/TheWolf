(function () {
  'use strict';
  const data = window.WolfMock;
  const math = window.WolfMarketMath;
  const ma = window.WolfMA;
  const $ = id => document.getElementById(id);
  $('overview-ma-settings').innerHTML = ma.settings([{ id: 'price-ma-controls', label: '价格均线' }, { id: 'activity-ma-controls', label: '成交额均线' }]);
  const items = [...data.indices, data.market];
  const state = {
    selected: data.indices[0].code, observation: '60', period: 'day', rangeKey: '12', activity: 'amount',
    priceMA: new Set(ma.defaults), amountMA: new Set(ma.defaults), volumeMA: new Set(ma.defaults), marketMA: new Set(ma.defaults),
    bars: [], visible: { start: 0, end: 0 }, customDates: null, cursor: 0
  };
  let chart;
  let toastTimer;
  const selected = () => items.find(item => item.code === state.selected);
  const isAmount = () => state.selected === data.market.code;
  const activity = () => {
    const field = isAmount() ? 'amount' : state.activity;
    return { field, ...ma.activities[field], chosen: isAmount() ? state.marketMA : state[field + 'MA'] };
  };
  const activityValue = bar => { const a = activity(); return Number.isFinite(bar[a.field]) && bar[a.field] >= 0 ? bar[a.field] / a.divisor : null; };
  const periodLabel = () => ({ day: '日', week: '周', month: '月' })[state.period];
  const number = value => Number.isFinite(value) ? value.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—';
  const signClass = value => !Number.isFinite(value) || Math.abs(value) < 0.00005 ? 'flat' : value > 0 ? 'up' : 'down';
  const percent = value => !Number.isFinite(value) ? '—' : `${Math.abs(value) < 0.00005 ? '' : value > 0 ? '+' : '−'}${Math.abs(value * 100).toFixed(2)}%`;
  const amount = value => !Number.isFinite(value) ? '—' : value >= 1e12 ? `${number(value / 1e12)} 万亿` : `${number(value / 1e8)} 亿`;
  const windowName = () => state.observation === '1y' ? '1 年' : `${state.observation} 日`;
  const fontSize = token => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--text-' + token));
  const color = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim();
  const announce = message => {
    $('toast').textContent = message;
    $('toast').hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4500);
  };

  /** 迷你走势使用与区间涨跌完全相同的 N＋1 端点序列。 */
  function sparkline(values, trend, market) {
    const min = Math.min(...values);
    const max = Math.max(...values);
    const height = max - min || 1;
    const points = values.map((value, index) => `${(index / Math.max(1, values.length - 1) * 116 + 2).toFixed(2)},${(29 - (value - min) / height * 25).toFixed(2)}`).join(' ');
    const tint = market ? 'bar' : signClass(trend);
    return `<svg class="sparkline" viewBox="0 0 120 32" role="img" aria-label="${windowName()}${market ? '成交额' : '收盘价'}走势"><path d="M2 29H118" stroke="${color('line')}" fill="none"/><polyline points="${points}" stroke="${color(tint)}" stroke-width="1.5" stroke-linejoin="round" fill="none" vector-effect="non-scaling-stroke"/></svg>`;
  }

  function renderRows() {
    $('window-column').textContent = `${windowName()}涨跌`;
    $('spark-column').textContent = `${windowName()}走势`;
    $('metric-rows').innerHTML = items.map(item => {
      const info = math.summary(item, state.observation);
      const market = item === data.market;
      const active = item.code === state.selected;
      return `<tr${active ? ' class="selected"' : ''} data-code="${item.code}">
        <td><button class="metric-select" aria-pressed="${active}" data-select="${item.code}">${item.name}<small>${market ? '沪 · 深 · 北 / A 股' : item.code}</small></button></td>
        <td class="numeric metric-value">${market ? amount(info.value) : number(info.value)}</td>
        <td class="numeric metric-change ${signClass(info.daily)}">${percent(info.daily)}${market ? '<small class="cell-note">较前日成交额</small>' : ''}</td>
        <td class="numeric metric-change ${signClass(info.window)}">${percent(info.window)}${market ? `<small class="cell-note">较${windowName()}均额</small>` : ''}</td>
        <td>${sparkline(info.spark, info.window, market)}</td></tr>`;
    }).join('');
  }

  function setPressed(container, attribute, value) {
    $(container).querySelectorAll('button').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset[attribute] === value));
    });
  }

  function renderMAControls() {
    const unit = isAmount() ? '日' : periodLabel(), a = activity();
    $('index-activity-label').hidden = isAmount();
    $('index-activity').value = a.field;
    $('amount-caption').textContent = isAmount() ? '全市场成交额 · 亿元' : `${selected().name} · ${a.label} · ${periodLabel()}周期合计 · ${a.unit}`;
    $('activity-ma-controls').closest('fieldset').querySelector('legend').textContent = a.label + '均线';
    $('price-ma-controls').closest('fieldset').hidden = isAmount();
    $('price-ma-controls').innerHTML = isAmount() ? '' : ma.controls(state.priceMA, state.bars.length, 'price', unit);
    $('activity-ma-controls').innerHTML = ma.controls(a.chosen, state.bars.length, a.field, unit);
  }

  /** 光标读数和工具提示共用当前周期数据；周/月涨跌比较上一周期收盘。 */
  function readout(index) {
    const bar = state.bars[index];
    if (!bar) return '';
    state.cursor = index;
    const previous = state.bars[index - 1], a = activity();
    const field = isAmount() ? 'amount' : 'close';
    const change = math.change(bar[field], previous?.[field]);
    const date = state.period !== 'day' && !isAmount() ? `${bar.from} — ${bar.date}` : bar.date;
    const values = isAmount() ? '' : `<span>开 <strong class="numeric">${number(bar.open)}</strong></span><span>高 <strong class="numeric">${number(bar.high)}</strong></span><span>低 <strong class="numeric">${number(bar.low)}</strong></span><span>收 <strong class="numeric">${number(bar.close)}</strong></span>`;
    const html = `<span class="numeric">${date}</span>${values}<span class="${signClass(change)}">${percent(change)}</span><span>${a.label} <strong class="numeric">${isAmount() ? amount(bar.amount) + '元' : number(activityValue(bar)) + ' ' + a.unit}</strong></span>`;
    $('chart-readout').innerHTML = html + (!isAmount() ? '<span class="legend-candle">实心 K · 红收&gt;开 / 绿收&lt;开</span>' : '');
    const unit = isAmount() ? '日' : periodLabel();
    $('overview-ma-readout').innerHTML = `<div class="ma-readout-row"><b>${date}</b></div>${isAmount() ? '' : `<div class="ma-readout-row"><b>价格</b>${ma.readout(state.bars, index, state.priceMA, 'close', 1, unit)}</div>`}<div class="ma-readout-row"><b>${a.label}（${a.unit}）</b>${ma.readout(state.bars, index, a.chosen, a.field, a.divisor, unit)}</div>`;
    return html;
  }

  function rangeForCurrentBars() {
    if (state.rangeKey) return math.range(state.bars, state.rangeKey);
    const dates = state.customDates;
    if (!dates) return math.range(state.bars, '12');
    let start = state.bars.findIndex(bar => bar.date >= dates.start);
    let end = state.bars.findLastIndex(bar => bar.date <= dates.end);
    start = Math.max(0, start);
    end = Math.max(start, end);
    return { start, end };
  }

  function syncRangeFields() {
    const first = state.bars[0].date;
    const last = state.bars[state.bars.length - 1].date;
    for (const id of ['range-start', 'range-end']) {
      $(id).min = first;
      $(id).max = last;
    }
    $('range-start').value = state.bars[state.visible.start].date;
    $('range-end').value = state.bars[state.visible.end].date;
    setPressed('range-control', 'range', state.rangeKey);
  }

  function extremaMarks() {
    const extremes = math.extrema(state.bars, state.visible.start, state.visible.end);
    if (!extremes) return [];
    const alignment = bar => {
      const index = state.bars.findIndex(item => item.date === bar.date);
      const position = (index - state.visible.start) / Math.max(1, state.visible.end - state.visible.start);
      return position < 0.2 ? 'left' : position > 0.8 ? 'right' : 'center';
    };
    return [
      { name: '区间最高', coord: [extremes.high.date, extremes.high.high], value: extremes.high.high, label: { position: 'top', align: alignment(extremes.high), formatter: '高 ' + number(extremes.high.high) } },
      { name: '区间最低', coord: [extremes.low.date, extremes.low.low], value: extremes.low.low, label: { position: 'bottom', align: alignment(extremes.low), formatter: '低 ' + number(extremes.low.low) } }
    ];
  }

  function markPointOption() {
    return { symbol: 'circle', symbolSize: 4, itemStyle: { color: color('muted') }, label: { color: color('muted'), fontSize: fontSize('xxs'), distance: 7 }, data: extremaMarks(), silent: true };
  }

  function seriesOptions() {
    const bars = state.bars;
    const market = isAmount();
    const series = [];
    if (!market) {
      series.push({ id: 'candles', name: selected().name, type: 'candlestick', data: bars.map(bar => [bar.open, bar.close, bar.low, bar.high]), itemStyle: { color: color('up'), color0: color('down'), borderColor: color('up'), borderColor0: color('down'), borderColorDoji: color('flat'), borderWidth: 1 }, barMaxWidth: 20, markPoint: markPointOption() });
      series.push(...ma.series(bars, state.priceMA, 'close', { prefix: 'price', unit: periodLabel() }));
    }
    const activityAxis = market ? 0 : 1, a = activity();
    series.push({ id: a.field, name: a.label, type: 'bar', xAxisIndex: activityAxis, yAxisIndex: activityAxis, barMaxWidth: market ? 24 : 18,
      data: bars.map(bar => ({ value: activityValue(bar), itemStyle: { color: color(market ? 'bar' : bar.close === bar.open ? 'flat' : bar.close > bar.open ? 'up' : 'down'), opacity: market ? 0.85 : 0.52 } })) });
    series.push(...ma.series(bars, a.chosen, a.field, { prefix: a.field, axis: activityAxis, divisor: a.divisor, unit: market ? '日' : periodLabel() }));
    return series;
  }

  function axisOptions() {
    const market = isAmount();
    const xAxis = [0, ...(market ? [] : [1])].map((gridIndex, index) => ({
      type: 'category', gridIndex, data: state.bars.map(bar => bar.date), boundaryGap: true,
      axisLine: { show: true, lineStyle: { color: color('line') } }, axisTick: { show: false },
      axisLabel: { show: market || index === 1, color: color('muted'), fontSize: fontSize('xxs'), hideOverlap: true, formatter: value => value.slice(2).replaceAll('-', '/') },
      splitLine: { show: false }, axisPointer: { label: { show: true, color: color('surface'), backgroundColor: color('muted') } }
    }));
    const yAxis = [0, ...(market ? [] : [1])].map((gridIndex, index) => ({
      type: 'value', gridIndex, scale: !market && index === 0, splitNumber: index === 1 ? 2 : 4, position: 'right',
      name: !market && index === 1 ? `${activity().label}（${activity().unit}）` : '', nameTextStyle: { color: color('muted'), fontSize: fontSize('xxs') },
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: color('muted'), fontSize: fontSize('xxs'), formatter: value => value.toLocaleString('zh-CN', { maximumFractionDigits: 0 }) },
      splitLine: { show: true, lineStyle: { color: color('line'), type: 'dashed', opacity: 0.6 } },
      axisPointer: { label: { color: color('surface'), backgroundColor: color('muted'), formatter: params => number(params.value) } }
    }));
    return { xAxis, yAxis };
  }

  function drawChart() {
    if (!window.echarts) {
      $('chart-notice').textContent = '本地图表库未能读取，请保留完整 design 文件夹后重试。';
      return;
    }
    const market = isAmount();
    if (!chart) chart = echarts.init($('detail-chart'), null, { renderer: 'canvas' });
    readout(Math.max(state.visible.start, Math.min(state.visible.end, state.cursor)));
    const top = $('overview-ma-readout').offsetHeight + 24;
    const height = $('detail-chart').clientHeight;
    const priceHeight = Math.max(100, (height - top - 120) * .7);
    const axes = axisOptions();
    const xAxisIndex = market ? [0] : [0, 1];
    chart.setOption({
      animation: false, backgroundColor: 'transparent', textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      aria: { enabled: false },
      grid: market ? [{ left: 8, right: 66, top, bottom: 78 }] : [{ left: 8, right: 66, top, height: priceHeight }, { left: 8, right: 66, top: top + priceHeight + 42, bottom: 78 }],
      ...axes, axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: color('muted'), type: 'dashed', width: 1 } },
      tooltip: { trigger: 'axis', triggerOn: 'mousemove|click', confine: true, transitionDuration: 0, backgroundColor: color('surface'), borderColor: color('line'), padding: 12,
        textStyle: { color: color('text'), fontSize: fontSize('sm') }, axisPointer: { type: 'cross', crossStyle: { color: color('muted'), width: 1 } },
        formatter: parameters => {
          const found = parameters.find(param => param.seriesId === 'candles' || param.seriesId === activity().field);
          if (!found) return '';
          return `<div class="chart-meta tooltip-values">${readout(found.dataIndex)}</div>`;
        }
      },
      dataZoom: [
        { id: 'slider', type: 'slider', xAxisIndex, filterMode: 'filter', bottom: 5, height: 24, left: 8, right: 66,
          startValue: state.visible.start, endValue: state.visible.end, minValueSpan: 1,
          borderColor: color('line'), backgroundColor: color('sidebar'), fillerColor: color('accent-soft'),
          handleStyle: { color: color('surface'), borderColor: color('accent-line') }, moveHandleSize: 0,
          emphasis: { handleStyle: { borderColor: color('accent') } },
          dataBackground: { lineStyle: { color: color('bar') }, areaStyle: { color: color('bar'), opacity: 0.12 } },
          selectedDataBackground: { lineStyle: { color: color('accent') }, areaStyle: { color: color('accent'), opacity: 0.12 } },
          textStyle: { color: color('muted'), fontSize: fontSize('xxs') }, showDetail: false, brushSelect: false },
        { id: 'inside', type: 'inside', xAxisIndex, filterMode: 'filter', startValue: state.visible.start, endValue: state.visible.end, minValueSpan: 1, zoomOnMouseWheel: true, moveOnMouseMove: true, preventDefaultMouseMove: true }
      ],
      series: seriesOptions()
    }, { notMerge: true });
    chart.off('datazoom');
    chart.on('datazoom', onZoom);
    readout(state.cursor);
  }

  function onZoom() {
    const zoom = chart.getOption().dataZoom[0];
    const last = state.bars.length - 1;
    const decode = (value, fraction) => typeof value === 'number' ? Math.round(value) : typeof value === 'string' ? state.bars.findIndex(bar => bar.date === value) : Math.round(fraction / 100 * last);
    const start = Math.max(0, Math.min(last, decode(zoom.startValue, zoom.start)));
    const end = Math.max(start, Math.min(last, decode(zoom.endValue, zoom.end)));
    state.visible = { start, end };
    state.rangeKey = null;
    state.customDates = { start: state.bars[start].date, end: state.bars[end].date };
    syncRangeFields();
    if (!isAmount()) chart.setOption({ series: [{ id: 'candles', markPoint: markPointOption() }] });
  }

  function renderDetail() {
    const item = selected();
    state.bars = isAmount() ? item.bars : math.aggregate(item.bars, state.period);
    state.visible = rangeForCurrentBars();
    state.cursor = state.visible.end;
    $('detail-title').textContent = item.name;
    $('detail-code').textContent = isAmount() ? '沪深北合计' : item.code;
    $('detail-number').textContent = isAmount() ? '03' : '02';
    $('detail-section').dataset.module = isAmount() ? 'market-overview.03' : 'market-overview.02';
    $('period-control').hidden = isAmount();
    const partial = !isAmount() && math.incompleteLast(state.bars, state.period);
    const unavailable = !isAmount() ? ma.periods.filter(size => state.bars.length < size) : [];
    $('chart-notice').textContent = [partial ? `最后一根${periodLabel()} K 未完整，仅汇总截至 ${data.asOf} 的模拟数据。` : '', unavailable.length ? `MA${unavailable.join('、MA')} 样本不足，已灰显。` : ''].filter(Boolean).join(' ');
    renderMAControls();
    setPressed('period-control', 'period', state.period);
    syncRangeFields();
    drawChart();
  }

  $('as-of').textContent = data.asOf;
  $('as-of').dateTime = data.asOf;
  $('updated-at').textContent = data.updatedAt;
  $('updated-at').dateTime = data.updatedAt.replace(' ', 'T') + '+08:00';
  $('update-button').addEventListener('click', () => announce('此处将触发数据更新任务'));
  $('notes-toggle').addEventListener('change', event => {
    document.querySelectorAll('.data-notes').forEach(note => { note.hidden = !event.target.checked; });
  });
  $('metric-rows').addEventListener('click', event => {
    const row = event.target.closest('tr[data-code]');
    if (!row) return;
    const preserveFocus = event.target.closest('button');
    state.selected = row.dataset.code;
    renderRows();
    renderDetail();
    if (preserveFocus) document.querySelector(`[data-select="${state.selected}"]`).focus();
  });
  $('observation-window').addEventListener('click', event => {
    const button = event.target.closest('[data-window]');
    if (!button) return;
    state.observation = button.dataset.window;
    setPressed('observation-window', 'window', state.observation);
    renderRows();
  });
  $('period-control').addEventListener('click', event => {
    const button = event.target.closest('[data-period]');
    if (!button) return;
    state.period = button.dataset.period;
    renderDetail();
  });
  $('range-control').addEventListener('click', event => {
    const button = event.target.closest('[data-range]');
    if (!button) return;
    state.rangeKey = button.dataset.range;
    state.customDates = null;
    renderDetail();
  });
  function onMAChange(event) {
    const input = event.target.closest('[data-ma]');
    if (!input) return;
    const active = input.dataset.kind === 'price' ? state.priceMA : activity().chosen;
    const size = Number(input.dataset.ma);
    if (input.checked) active.add(size); else active.delete(size);
    drawChart();
  }
  $('price-ma-controls').addEventListener('change', onMAChange);
  $('activity-ma-controls').addEventListener('change', onMAChange);
  $('index-activity').addEventListener('change', event => { state.activity = event.target.value; renderMAControls(); drawChart(); });
  $('apply-range').addEventListener('click', () => {
    const start = $('range-start').value;
    const end = $('range-end').value;
    const first = state.bars.findIndex(bar => bar.date >= start);
    const last = state.bars.findLastIndex(bar => bar.date <= end);
    if (!start || !end || start > end || first < 0 || last < first) {
      announce('所选区间没有模拟数据，请检查起止日期。');
      return;
    }
    state.rangeKey = null;
    state.customDates = { start, end };
    renderDetail();
  });
  $('detail-chart').addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    let index = state.cursor;
    if (event.key === 'ArrowLeft') index -= 1;
    if (event.key === 'ArrowRight') index += 1;
    if (event.key === 'Home') index = state.visible.start;
    if (event.key === 'End') index = state.visible.end;
    index = Math.max(state.visible.start, Math.min(state.visible.end, index));
    $('chart-readout').setAttribute('aria-live', 'polite');
    readout(index);
    chart?.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: index });
  });
  $('detail-chart').addEventListener('pointermove', () => $('chart-readout').setAttribute('aria-live', 'off'));
  new ResizeObserver(() => { if (chart) { chart.resize(); drawChart(); } }).observe($('detail-chart'));
  document.addEventListener('wolf-theme-change', () => { renderRows(); drawChart(); });
  renderRows();
  renderDetail();
}());
