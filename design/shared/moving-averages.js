/* 原型共用均线：只消费固定输入，不生成行情、不连接网络。 */
(function () {
  'use strict';
  const periods = Object.freeze([5, 10, 20, 30, 60, 120, 180, 250]);
  const defaults = Object.freeze([5, 10, 20, 30, 250]);
  const activities = Object.freeze({
    volume: Object.freeze({ label: '成交量 VOL', unit: '万股', divisor: 1e4 }),
    amount: Object.freeze({ label: '成交额', unit: '亿元', divisor: 1e8 })
  });
  const cache = new WeakMap();
  const color = n => getComputedStyle(document.documentElement).getPropertyValue('--ma' + n).trim();

  /** 均线含当前周期；严格需要N个连续有效值，缺数不补零。先算完整历史再取显示区间。 */
  function values(bars, field, n) {
    if (!cache.has(bars)) cache.set(bars, new Map());
    const byField = cache.get(bars), key = field + ':' + n;
    if (!byField.has(key)) byField.set(key, window.WolfMarketMath.movingAverage(bars, n, field));
    return byField.get(key);
  }

  /** 同一组八档选项，单位显式跟随日/周/月周期；不足时保留选项并灰显。 */
  function controls(chosen, count, kind, unit = '日') {
    const label = kind === 'price' ? '价格' : kind === 'volume' ? '成交量 VOL' : '成交额';
    return periods.map(n => `<label class="ma-${n}${count < n ? ' disabled' : ''}" title="${count < n ? `样本不足：需要${n}个${unit}周期` : `含当前周期的${n}${unit}简单移动平均`}"><input type="checkbox" data-ma="${n}" data-kind="${kind}" aria-label="${label} MA${n}${unit}" ${chosen.has(n) && count >= n ? 'checked' : ''} ${count < n ? 'disabled' : ''}><i aria-hidden="true"></i>MA${n}${unit}</label>`).join('');
  }

  /** 共用折叠入口；组名与容器ID由页面固定配置，勾选状态仍由各图维护。 */
  function settings(groups) {
    return `<details class="ma-settings"><summary>均线设置<span class="ma-settings-chevron" aria-hidden="true"></span></summary><div class="ma-settings-panel"><div class="ma-settings-heading"><span>勾选要显示的均线</span><button type="button" data-ma-close>收起</button></div><div class="ma-settings-groups">${groups.map(group => `<fieldset><legend>${group.label}</legend><div class="ma-controls" id="${group.id}"></div></fieldset>`).join('')}</div></div></details>`;
  }

  // 折叠只改变面板显示，不重置勾选；原生details支持Enter/空格，补充Esc和外部关闭。
  function closeSettings(panel, restoreFocus = false) {
    panel.open = false;
    if (restoreFocus) panel.querySelector('summary').focus({ preventScroll: true });
  }
  // 量价页有并排侧栏，入口不一定靠近窗口右缘；将浮层限制在可见窗口内。
  function positionSettings(panel) {
    const content = panel.querySelector('.ma-settings-panel');
    content.style.setProperty('--ma-panel-shift', '0px');
    const box = content.getBoundingClientRect();
    const inset = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--space-4'));
    const shift = Math.max(inset - box.left, Math.min(0, document.documentElement.clientWidth - inset - box.right));
    content.style.setProperty('--ma-panel-shift', shift + 'px');
  }
  document.addEventListener('toggle', event => {
    if (event.target.matches('.ma-settings') && event.target.open) positionSettings(event.target);
  }, true);
  window.addEventListener('resize', () => {
    document.querySelectorAll('.ma-settings[open]').forEach(positionSettings);
  });
  document.addEventListener('click', event => {
    const close = event.target.closest('[data-ma-close]');
    if (close) closeSettings(close.closest('.ma-settings'), true);
    document.querySelectorAll('.ma-settings[open]').forEach(panel => {
      if (!panel.contains(event.target)) closeSettings(panel);
    });
  });
  document.addEventListener('keydown', event => {
    const panel = event.target.closest('.ma-settings[open]');
    if (event.key === 'Escape' && panel) {
      event.preventDefault();
      closeSettings(panel, true);
    }
  });
  document.addEventListener('focusin', event => {
    document.querySelectorAll('.ma-settings[open]').forEach(panel => {
      if (!panel.contains(event.target)) closeSettings(panel);
    });
  });

  /** 返回同图叠加的线，颜色跨页面固定；成交量/额分别换算，不与价格共用量纲。 */
  function series(bars, chosen, field, options = {}) {
    const { start = 0, end = bars.length, divisor = 1, axis = 0, prefix = field, unit = '日' } = options;
    return periods.filter(n => chosen.has(n) && bars.length >= n).map(n => ({
      id: prefix + '-ma-' + n, name: `${field === 'amount' ? '成交额 ' : field === 'volume' ? 'VOL ' : ''}MA${n}${unit}`,
      type: 'line', xAxisIndex: axis, yAxisIndex: axis, showSymbol: false, connectNulls: false,
      data: values(bars, field, n).slice(start, end).map(v => v === null ? null : v / divisor),
      lineStyle: { color: color(n), width: 1.2 }, itemStyle: { color: color(n) }, silent: true
    }));
  }

  /** 图内小字与光标日期一致；关闭的线不显示读数，缺值显示破折号。 */
  function readout(bars, index, chosen, field, divisor = 1, unit = '日') {
    return periods.filter(n => chosen.has(n)).map(n => {
      const value = values(bars, field, n)[index];
      const text = Number.isFinite(value) ? (value / divisor).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—';
      return `<span class="ma-value ma-${n}" data-ma-value="${n}">MA${n}${unit} ${text}</span>`;
    }).join('');
  }
  window.WolfMA = Object.freeze({ periods, defaults, activities, controls, settings, series, values, readout });
}());
