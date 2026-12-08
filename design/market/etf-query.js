/* 离线设计稿。原始数据由 shared/mock-data.js 提供。 */
(function () {
  'use strict';
  const { $, number, pct, tone } = window.WolfUI;
  const data = window.WolfEtfSketch;
  const math = window.WolfFundMath;
  const pane = $('sk-etf-detail');
  const tabs = [...pane.querySelectorAll('[role="tab"]')];
  const derived = new Map(data.funds.map(fund => [fund.member.id, math.dailyChanges(fund.rows)]));
  let fund = null;
  let observation = data.asOf;
  let active = 'overview';
  let days = 60;
  let activity = 'turnover';
  let reportEnd = '';
  let readIndex = -1;
  let chart = null;
  let chartRows = [];
  const finite = Number.isFinite;
  const sum = values => values.reduce((total, value) => total + value, 0);
  const ratio = (value, base) => finite(value) && finite(base) && base > 0 ? value / base - 1 : null;
  const withUnit = (value, unit, digits = 2) => finite(value) ? number(value, digits) + ' ' + unit : '—';
  const signed = (value, digits = 2) => finite(value) ? (value > 0 ? '+' : value < 0 ? '−' : '') + number(Math.abs(value), digits) : '—';
  function money(value, showSign = false) {
    if (!finite(value)) return '—';
    const large = Math.abs(value) >= 1e8;
    const quantity = value / (large ? 1e8 : 1e4);
    return (showSign ? signed(quantity) : number(quantity)) + (large ? ' 亿元' : ' 万元');
  }
  const visibleRows = () => derived.get(fund.member.id).filter(row => row.date <= observation);
  const portfolios = () => fund.portfolios.filter(report => report.publicDate <= observation);
  const notices = () => fund.notices.filter(notice => notice.publicDate <= observation).sort((a, b) => b.publicDate.localeCompare(a.publicDate));
  const currentReport = () => portfolios().find(report => report.periodEnd === reportEnd) || portfolios().at(-1);

  function renderQuotes(rows) {
    const last = rows.at(-1);
    const change = ratio(last.close, rows.at(-2)?.close);
    const validNav = finite(last.nav) && last.navDate === last.date;
    const size = validNav ? last.totalShares * last.nav : null;
    const pending = validNav ? '' : '缺同日净值';
    const quotes = [
      ['场内收盘价', number(last.close, 3), '元', '<span class="' + tone(change) + '">' + pct(change) + '</span> 较前收盘'],
      ['单位净值', number(last.nav, 4), validNav ? '元 / 份' : '', pending || '同一交易日'],
      ['收盘折溢价率', finite(last.premium) ? signed(last.premium * 100) : '—', finite(last.premium) ? '%' : '', pending || (last.premium > 0 ? '场内溢价' : last.premium < 0 ? '场内折价' : '与净值相同')],
      ['成交额', number(last.turnover / 1e8), '亿元', '成交量 ' + withUnit(last.volume / 1e8, '亿份')],
      ['基金规模估算', finite(size) ? number(size / 1e8) : '—', finite(size) ? '亿元' : '', pending || '日终份额 × 单位净值']
    ];
    $('eq-quotes').innerHTML = quotes.map(([label, value, unit, detail]) => `<div class="eq-quote"><span>${label}</span><div><strong>${value}</strong><small>${unit}</small></div><p>${detail}</p></div>`).join('');
  }
  function renderFlow(rows) {
    const last = rows.at(-1);
    const last20 = rows.slice(-20);
    const scale = Math.max(1, ...last20.filter(row => finite(row.flow)).map(row => Math.abs(row.flow)));
    const bars = last20.map(row => {
      const height = finite(row.flow) ? Math.max(1, Math.abs(row.flow) / scale * 48) : 0;
      return `<i class="${tone(row.flow)}" style="--bar-height:${height}%" title="${row.date}　${money(row.flow, true)}"></i>`;
    }).join('');
    const totals = [5, 20, 60].map(count => {
      const window = rows.slice(-count);
      const amount = window.length === count && window.every(row => finite(row.flow)) ? sum(window.map(row => row.flow)) : null;
      return `<div><dt>近 ${count} 日累计</dt><dd class="${tone(amount)}">${money(amount, true)}</dd></div>`;
    }).join('');
    $('eq-flow').innerHTML = `<p class="eq-field-label">当日净申赎估算</p><div class="eq-flow-value ${tone(last.flow)}">${money(last.flow, true)}</div>
      <p class="eq-flow-description">${finite(last.flow) ? (last.flow > 0 ? '净申购' : last.flow < 0 ? '净赎回' : '份额无净变化') : '缺同日净值'}</p>
      <div class="eq-bars" role="img" aria-label="近 20 个交易日净申赎估算"><div>${bars}</div></div>
      <div class="eq-bar-labels"><span>近 20 个交易日</span><span>今日</span></div>
      <dl class="eq-flow-totals">${totals}</dl><div class="eq-share-totals"><div><span>日终总份额</span><b>${withUnit(last.totalShares / 1e8, '亿份')}</b></div><div><span>份额日变化</span><b class="${tone(last.change)}">${finite(last.change) ? signed(last.change / 1e8) + ' 亿份' : '—'}</b></div></div>`;
  }
  function renderHoldings() {
    const available = portfolios();
    const report = currentReport();
    $('eq-report').innerHTML = available.slice().reverse().map(item => `<option value="${item.periodEnd}">${item.label}</option>`).join('');
    $('eq-report').value = report.periodEnd;
    $('eq-report-date').textContent = '期末 ' + report.periodEnd + '　·　披露 ' + report.publicDate;
    $('eq-positions').innerHTML = report.positions.map((item, index) => `<tr><td class="eq-rank">${String(index + 1).padStart(2, '0')}</td><td><b>${item.name}</b><small>${item.code}</small></td><td>${item.sector}</td><td>${number(item.weight)}%</td></tr>`).join('');
    $('eq-position-total').innerHTML = `<tr><th colspan="3">前十大合计</th><td>${number(sum(report.positions.map(item => item.weight)))}%</td></tr>`;
    $('eq-allocation').innerHTML = `<div class="eq-asset-bar" aria-hidden="true">${report.assets.map(item => `<i style="width:${item.weight}%"></i>`).join('')}</div>
      <dl class="eq-asset-list">${report.assets.map(item => `<div><dt><i></i>${item.name}</dt><dd>${number(item.weight)}%</dd></div>`).join('')}</dl>`;
    $('eq-industries').innerHTML = report.industries.map(item => `<div class="eq-sector"><div><span>${item.name}</span><b>${number(item.weight)}%</b></div><div class="eq-sector-track"><i style="width:${item.weight}%"></i></div></div>`).join('');
  }
  function renderDisclosures() {
    const available = fund.holderReports.filter(report => report.publishedAt <= observation);
    const report = available[0];
    const comparison = math.institutionComparison(report, available.find(item => item.id === report.previousId));
    $('eq-holder-period').textContent = report.label;
    $('eq-holder-summary').innerHTML = `<div class="eq-holder-center"><div class="eq-ring" style="--institution:${comparison.ratio * 100}%"><span>${number(comparison.ratio * 100, 1)}<small>%</small></span></div>
      <div><h3>机构持有占比</h3><span>较上期 <b class="${tone(comparison.points)}">${signed(comparison.points)} 个百分点</b></span></div></div>
      <dl class="eq-facts"><div><dt>机构持有份额</dt><dd>${withUnit(report.institutionShares / 1e8, '亿份')}</dd></div><div><dt>机构份额较上期</dt><dd class="${tone(comparison.change)}">${pct(comparison.change)}</dd></div>
      <div><dt>报告期末</dt><dd>${report.reportAt}</dd></div><div><dt>报告披露日</dt><dd>${report.publishedAt}</dd></div></dl>`;
    $('eq-notices').innerHTML = notices().map((notice, index) => `<button type="button" class="eq-notice" data-notice="${index}"><time>${notice.publicDate}</time><span><b>${notice.title}</b><small>${notice.dateLabel}　${notice.date}</small></span><i aria-hidden="true">↗</i></button>`).join('');
  }
  function showNotice(notice) {
    if (!notice) return;
    $('eq-dialog-title').textContent = notice.title;
    $('eq-dialog-body').innerHTML = `<p class="eq-document-fund">${fund.member.name} · ${fund.member.code}</p><dl class="eq-facts"><div><dt>披露日</dt><dd>${notice.publicDate}</dd></div><div><dt>${notice.dateLabel}</dt><dd>${notice.date}</dd></div><div><dt>资料位置</dt><dd>${notice.location}</dd></div></dl><p>${notice.excerpt}</p>`;
    $('eq-dialog').showModal();
  }
  function renderProfile() {
    const {member, profile} = fund;
    const fields = [
      ['基金名称', member.name], ['交易代码', member.code], ['上市市场', member.exchange], ['基金管理人', member.manager],
      ['基金类型', '股票型 · 宽基 ETF'], ['跟踪指数', member.trackingIndex], ['指数覆盖', profile.scope], ['计价货币', '人民币'],
      ['成立日', profile.established], ['上市日', profile.listed], ['管理费率 / 年', number(profile.fee) + '%'], ['托管费率 / 年', number(profile.custody) + '%']
    ];
    $('eq-profile-fields').innerHTML = fields.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join('');
  }

  function prepareTracking(rows) {
    const first = rows[0];
    const points = rows.map(row => ({ ...row, fundReturn: ratio(row.nav, first.nav), benchmarkReturn: ratio(row.benchmark, first.benchmark) }));
    const last = points.at(-1);
    let peak = 0;
    let drawdown = 0;
    for (const row of points) {
      if (!finite(row.nav)) { drawdown = null; break; }
      peak = Math.max(peak, row.nav);
      drawdown = Math.max(drawdown, 1 - row.nav / peak);
    }
    const diff = finite(last.fundReturn) && finite(last.benchmarkReturn) ? (last.fundReturn - last.benchmarkReturn) * 100 : null;
    const stats = [
      ['区间基金收益', pct(last.fundReturn), tone(last.fundReturn)],
      ['区间基准收益', pct(last.benchmarkReturn), tone(last.benchmarkReturn)],
      ['收益差', finite(diff) ? signed(diff) + ' 个百分点' : '—', tone(diff)],
      ['区间最大回撤', finite(drawdown) ? number(drawdown * 100) + '%' : '—', '']
    ];
    $('eq-track-stats').innerHTML = stats.map(([label, value, color]) => `<div><span>${label}</span><b class="${color}">${value}</b></div>`).join('');
    $('eq-benchmark-name').textContent = fund.member.trackingIndex + '示例基准';
    return points;
  }
  function reading(row) {
    if (active === 'tracking') return [['基金', pct(row.fundReturn)], ['基准', pct(row.benchmarkReturn)]];
    const amount = activity === 'turnover';
    return [['收盘', withUnit(row.close, '元', 3)], ['净值', withUnit(row.nav, '元', 4)],
      [amount ? '成交额' : '成交量', withUnit(row[activity] / 1e8, amount ? '亿元' : '亿份')]];
  }
  function readPoint(index) {
    if (!chartRows[index]) return;
    readIndex = index;
    const row = chartRows[index];
    const id = active === 'tracking' ? 'eq-track-readout' : 'eq-price-readout';
    $(id).textContent = row.date + '　' + reading(row).map(([label, value]) => label + ' ' + value).join('　');
  }
  function chartSettings(rows, tracking, element) {
    const style = getComputedStyle(document.documentElement);
    const color = key => style.getPropertyValue(key).trim();
    const blue = color('--ma20'), gold = color('--ma5'), muted = color('--muted'), line = color('--line');
    const slim = element.clientWidth < 480;
    const dates = rows.map(row => row.date);
    const axisLabel = { color: muted, fontSize: 10, hideOverlap: true };
    const category = {
      type: 'category', data: dates, boundaryGap: false, axisLine: {lineStyle: {color: line}}, axisTick: {show: false},
      axisLabel: {...axisLabel, showMinLabel: true, showMaxLabel: true, interval: Math.max(0, Math.round(rows.length / (slim ? 4 : 7)) - 1), formatter: date => date.slice(5).replace('-', '/')},
      axisPointer: { label: {show: false}, lineStyle: {color: muted, type: 'dashed'} }
    };
    const yAxis = {
      type: 'value', scale: true, splitNumber: 4, boundaryGap: ['8%', '12%'], axisLine: {show: false}, axisTick: {show: false},
      axisLabel: {...axisLabel, formatter: value => tracking ? number(value, 1) + '%' : number(value, 2)}, splitLine: { lineStyle: {color: line, type: 'dashed'} }
    };
    const prices = rows.map(row => tracking ? (finite(row.fundReturn) ? row.fundReturn * 100 : null) : row.close);
    const comparison = rows.map(row => tracking ? (finite(row.benchmarkReturn) ? row.benchmarkReturn * 100 : null) : row.nav);
    const marks = tracking ? [] : notices().flatMap((notice, index) => {
      const row = rows.find(item => item.date === notice.publicDate);
      return row ? [{ name: notice.title, noticeIndex: index, coord: [row.date, row.close], value: notice.kind === '分红公告' ? '息' : '报' }] : [];
    });
    const series = [
      {name: tracking ? '基金净值收益' : '场内收盘价', type: 'line', data: prices, showSymbol: false, itemStyle: {color: blue}, lineStyle: {width: 2.5},
        areaStyle: {color: {type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{offset: 0, color: blue}, {offset: 1, color: color('--surface')}]}, opacity: .13},
        markPoint: {symbol: 'circle', symbolSize: 17, symbolOffset: [0, -11], itemStyle: {color: color('--surface'), borderColor: blue, borderWidth: 1},
          label: {formatter: '{c}', color: blue, fontSize: 10}, data: marks}},
      {name: tracking ? '基准收益' : '单位净值', type: 'line', data: comparison, showSymbol: false, connectNulls: false,
        itemStyle: {color: gold}, lineStyle: {color: gold, type: 'dashed', width: 1.5}}
    ];
    if (!tracking) series.push({name: activity === 'turnover' ? '成交额' : '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1,
      data: rows.map(row => row[activity] / 1e8), barMaxWidth: 13, itemStyle: {color: color('--bar'), opacity: .82, borderRadius: [1, 1, 0, 0]}});
    const gridBase = {left: slim ? 40 : 46, right: slim ? 16 : 23};
    return {
      animation: false, textStyle: {fontFamily: style.getPropertyValue('--font'), color: color('--text')},
      grid: tracking ? {...gridBase, top: 17, bottom: 32} : [{...gridBase, top: 18, height: '50%'}, {...gridBase, top: '68%', bottom: 28}],
      xAxis: tracking ? category : [{...category, axisLabel: {show: false}}, {...category, gridIndex: 1}],
      yAxis: tracking ? yAxis : [yAxis, {type: 'value', gridIndex: 1, splitNumber: 2, splitLine: {show: false},
        name: activity === 'turnover' ? '亿元' : '亿份', nameGap: 4, nameTextStyle: {fontSize: 10, color: muted},
        axisLabel: {...axisLabel, formatter: value => number(value, value % 1 ? 1 : 0)}, axisLine: {show: false}, axisTick: {show: false}}],
      axisPointer: {link: [{xAxisIndex: 'all'}]}, series,
      tooltip: {trigger: 'axis', confine: true, transitionDuration: 0, backgroundColor: color('--surface'), borderColor: line, textStyle: {color: color('--text'), fontSize: 12},
        formatter: params => {
          const point = params.find(item => Number.isInteger(item.dataIndex));
          if (!point || !rows[point.dataIndex]) return '';
          const row = rows[point.dataIndex];
          return '<b>' + row.date + '</b><br>' + reading(row).map(([label, value]) => label + '　' + value).join('<br>');
        }}
    };
  }
  function drawChart(rows) {
    const tracking = active === 'tracking';
    const element = $(tracking ? 'eq-track-chart' : 'eq-price-chart');
    chartRows = tracking ? prepareTracking(rows.slice(-days)) : rows.slice(-days);
    if (chart && chart.getDom() !== element) { chart.dispose(); chart = null; }
    if (!chart) {
      chart = window.echarts.init(element, null, {renderer: 'svg'});
      chart.on('updateAxisPointer', event => {
        const position = event.axesInfo?.find(info => info.axisDim === 'x')?.value;
        const index = typeof position === 'string' ? chartRows.findIndex(row => row.date === position) : position;
        if (Number.isInteger(index)) readPoint(index);
      });
      chart.on('click', event => {
        if (event.componentType === 'markPoint') showNotice(notices()[event.data.noticeIndex]);
      });
    }
    chart.setOption(chartSettings(chartRows, tracking, element), true);
    readPoint(chartRows.length - 1);
  }
  function render() {
    const rows = visibleRows();
    renderQuotes(rows);
    for (const tab of tabs) {
      const selected = tab.id === 'tab-' + active;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
      $(tab.getAttribute('aria-controls')).hidden = !selected;
    }
    pane.querySelectorAll('[data-days]').forEach(button => button.setAttribute('aria-pressed', String(Number(button.dataset.days) === days)));
    pane.querySelectorAll('[data-activity]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.activity === activity)));
    if (active === 'overview') renderFlow(rows);
    if (active === 'overview' || active === 'tracking') { drawChart(rows); return; }
    if (chart) { chart.dispose(); chart = null; }
    if (active === 'holdings') renderHoldings();
    if (active === 'holders') renderDisclosures();
    if (active === 'profile') renderProfile();
  }
  function selectTab(tab, focus = false) {
    active = tab.id.slice(4);
    render();
    if (focus) tab.focus();
  }
  pane.querySelectorAll('[data-ranges]').forEach(group => {
    group.innerHTML = [20, 60, 120, 250].map(count => `<button type="button" data-days="${count}">${count}日</button>`).join('');
  });
  $('eq-date').innerHTML = data.observations.map(date => `<option>${date}</option>`).join('');
  $('eq-date').addEventListener('change', event => { observation = event.target.value; reportEnd = ''; render(); });
  $('eq-report').addEventListener('change', event => { reportEnd = event.target.value; renderHoldings(); });
  $('eq-report-detail').addEventListener('click', () => showNotice(notices().find(notice => notice.kind === '定期报告' && notice.date === currentReport().periodEnd)));
  $('eq-dialog-close').addEventListener('click', () => $('eq-dialog').close());
  pane.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.matches('[role="tab"]')) selectTab(button);
    if (button.hasAttribute('data-days')) { days = Number(button.dataset.days); render(); }
    if (button.hasAttribute('data-activity')) { activity = button.dataset.activity; render(); }
    if (button.hasAttribute('data-notice')) showNotice(notices()[Number(button.dataset.notice)]);
  });
  pane.querySelector('[role="tablist"]').addEventListener('keydown', event => {
    const index = tabs.indexOf(event.target);
    if (index < 0) return;
    const next = {ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length, Home: 0, End: tabs.length - 1}[event.key];
    if (next !== undefined) { event.preventDefault(); selectTab(tabs[next], true); }
  });
  for (const id of ['eq-price-chart', 'eq-track-chart']) {
    $(id).addEventListener('keydown', event => {
      const index = {ArrowLeft: Math.max(0, readIndex - 1), ArrowRight: Math.min(chartRows.length - 1, readIndex + 1), Home: 0, End: chartRows.length - 1}[event.key];
      if (index === undefined) return;
      event.preventDefault();
      readPoint(index);
      chart.dispatchAction({type: 'showTip', seriesIndex: 0, dataIndex: index});
    });
  }
  document.addEventListener('wolf-theme-change', () => { if (fund) render(); });
  const observer = new ResizeObserver(entries => {
    if (chart && entries.some(entry => entry.target === chart.getDom() && entry.contentRect.width > 0)) chart.resize();
  });
  observer.observe($('eq-price-chart'));
  observer.observe($('eq-track-chart'));
  // 共用列表决定选中标的。切离 ETF 时释放图表，避免在隐藏区域重新计算尺寸。
  window.WolfEtfDetail = {
    select(next) {
      if (next === fund) return;
      const entering = !fund;
      fund = next;
      reportEnd = '';
      if (fund) {
        if (entering) active = 'overview';
        render();
      } else if (chart) {
        chart.dispose();
        chart = null;
      }
    }
  };
}());
