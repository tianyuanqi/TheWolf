/* 设计稿的确定性派生计算；正式金融计算仍由可信服务端实现。 */
(function () {
  'use strict';
  const iso = date => date.toISOString().slice(0, 10);
  const utc = value => new Date(value + 'T00:00:00Z');

  /** 按自然月回退并截住月底，不把 250 个交易日冒称一个日历年。 */
  function monthsBefore(value, count) {
    const date = utc(value);
    const day = date.getUTCDate();
    date.setUTCDate(1);
    date.setUTCMonth(date.getUTCMonth() - count);
    const last = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)).getUTCDate();
    date.setUTCDate(Math.min(day, last));
    return iso(date);
  }

  function periodKey(date, period) {
    if (period === 'month') return date.slice(0, 7);
    const monday = utc(date);
    monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7));
    return iso(monday);
  }

  /** 周一至周五/自然月聚合：首开、末收、最高、最低、量额分别合计；不制造缺失 OHLC。 */
  function aggregate(bars, period) {
    if (period === 'day') return bars.map(bar => ({ ...bar, from: bar.date, count: 1 }));
    const result = [];
    let key;
    for (const bar of bars) {
      const nextKey = periodKey(bar.date, period);
      if (key !== nextKey) {
        result.push({ ...bar, from: bar.date, count: 1 });
        key = nextKey;
      } else {
        const last = result[result.length - 1];
        last.date = bar.date;
        last.close = bar.close;
        last.high = Math.max(last.high, bar.high);
        last.low = Math.min(last.low, bar.low);
        last.amount += bar.amount;
        if ('volume' in last || 'volume' in bar) {
          last.volume = Number.isFinite(last.volume) && Number.isFinite(bar.volume) ? last.volume + bar.volume : null;
        }
        last.count += 1;
      }
    }
    return result;
  }

  /** 简单移动平均含当前周期；缺数或样本不足返回 null，不补零或缩短窗口。 */
  function movingAverage(bars, size, field) {
    return bars.map((bar, index) => {
      if (index < size - 1) return null;
      const window = bars.slice(index - size + 1, index + 1).map(item => item[field]);
      if (window.some(value => !Number.isFinite(value))) return null;
      return window.reduce((sum, value) => sum + value, 0) / size;
    });
  }

  /** 比率以小数返回；缺数、非有限输入或零分母不展示伪值。 */
  function change(current, previous) {
    if (!Number.isFinite(current) || !Number.isFinite(previous) || previous === 0) return null;
    return current / previous - 1;
  }

  /** 列表的 1 年为自然年，基准使用模拟日期中不晚于同日的最近一项。 */
  function observation(bars, windowKey) {
    const end = bars.length - 1;
    if (windowKey !== '1y') return { start: Math.max(0, end - Number(windowKey)), end, count: Number(windowKey), enough: end >= Number(windowKey) };
    const target = monthsBefore(bars[end].date, 12);
    let start = -1;
    bars.forEach((bar, index) => { if (bar.date <= target) start = index; });
    return { start: Math.max(0, start), end, count: end - start, enough: start >= 0 };
  }

  /** 指数比较 N 个间隔；成交额均值为此前 N 个模拟交易日，排除当日。 */
  function summary(item, windowKey) {
    const bars = item.bars;
    const bounds = observation(bars, windowKey);
    const latest = bars[bounds.end];
    const previous = bars[bounds.end - 1];
    const isAmount = item.code === 'CN.A.AMOUNT';
    const field = isAmount ? 'amount' : 'close';
    const average = bounds.enough ? bars.slice(bounds.start, bounds.end).reduce((sum, bar) => sum + bar.amount, 0) / bounds.count : null;
    return {
      value: latest[field], daily: change(latest[field], previous?.[field]),
      window: bounds.enough ? change(latest[field], isAmount ? average : bars[bounds.start][field]) : null,
      spark: bars.slice(bounds.start, bounds.end + 1).map(bar => bar[field]), bounds
    };
  }

  /** 快捷范围只选可见数据，MA 始终在全部历史上计算。 */
  function range(bars, key) {
    if (key === 'all') return { start: 0, end: bars.length - 1 };
    const cutoff = monthsBefore(bars[bars.length - 1].date, Number(key));
    const found = bars.findIndex(bar => bar.date >= cutoff);
    return { start: found < 0 ? bars.length - 1 : found, end: bars.length - 1 };
  }

  function extrema(bars, start, end) {
    const available = bars.slice(start, end + 1);
    if (!available.length) return null;
    return {
      high: available.reduce((best, bar) => bar.high > best.high ? bar : best),
      low: available.reduce((best, bar) => bar.low < best.low ? bar : best)
    };
  }

  function incompleteLast(bars, period) {
    if (period === 'day') return false;
    const last = utc(bars[bars.length - 1].date);
    const next = new Date(last);
    do { next.setUTCDate(next.getUTCDate() + 1); } while (next.getUTCDay() === 0 || next.getUTCDay() === 6);
    return periodKey(iso(last), period) === periodKey(iso(next), period);
  }

  window.WolfMarketMath = Object.freeze({ monthsBefore, aggregate, movingAverage, change, observation, summary, range, extrema, incompleteLast });
}());
