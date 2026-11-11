/* 量价设计稿的可复算展示逻辑；正式金融计算须由可信服务端执行。 */
(function () {
  'use strict';
  const finite = Number.isFinite;

  /** 当日成分范围分布；缺失、停牌不进入涨跌分母，完整性单独保留。 */
  function breadthSummary(row) {
    if (!row) return null;
    const fields = ['total', 'advancing', 'declining', 'unchanged', 'suspended', 'missing'];
    if (fields.some(key => !Number.isInteger(row[key]) || row[key] < 0)) return null;
    const valid = row.advancing + row.declining + row.unchanged;
    if (valid + row.suspended + row.missing !== row.total) return null;
    return { ...row, valid, share: valid > 0 ? row.advancing / valid : null };
  }

  /** 固定前20个观测日均额不含当日；缺数不跳过，零基准不计算倍数。 */
  function series(bars, breadth) {
    const byDate = new Map(breadth.map(row => [row.date, row]));
    return bars.map((bar, index) => {
      const previous = bars[index - 1];
      const base = bars.slice(Math.max(0, index - 20), index).map(row => row.amount);
      const baseline = base.length === 20 && base.every(value => finite(value) && value >= 0)
        ? base.reduce((sum, value) => sum + value, 0) / 20 : null;
      const daily = finite(bar.close) && bar.close > 0 && finite(previous?.close) && previous.close > 0
        ? bar.close / previous.close - 1 : null;
      const ratio = finite(bar.amount) && bar.amount >= 0 && finite(baseline) && baseline > 0
        ? bar.amount / baseline : null;
      return { ...bar, daily, baseline, ratio, breadth: breadthSummary(byDate.get(bar.date)) };
    });
  }

  /** 只描述当日方向与相对均额；1倍是算术基准，不是交易信号或经验阈值。 */
  function relation(row) {
    if (!finite(row.daily) || !finite(row.ratio)) return { label: '数据不足', price: '涨跌待确认', activity: '成交基准不足' };
    const price = row.daily > 0 ? '价升' : row.daily < 0 ? '价跌' : '价平';
    const activity = row.ratio > 1 ? '成交高于均额' : row.ratio < 1 ? '成交低于均额' : '成交等于均额';
    return { label: price + ' · ' + activity, price, activity };
  }

  window.WolfVolumePriceMath = Object.freeze({ series, breadthSummary, relation });
}());
