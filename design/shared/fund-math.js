/* 仅用于离线原型演示。正式计算必须在可信本地服务完成。 */
(function () {
  'use strict';
  const finite = Number.isFinite;
  const positive = value => finite(value) && value > 0;
  const sum = values => values.reduce((total, value) => total + value, 0);
  const freeze = value => {
    if (value && typeof value === 'object' && !Object.isFrozen(value)) {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  };

  function dailyChanges(input, calendar = input.map(row => row.date)) {
    const byDate = new Map(input.map(row => [row.date, row]));
    return calendar.map((date, index) => {
      const row = byDate.get(date) || { date, totalShares: null, nav: null };
      const previous = byDate.get(calendar[index - 1]);
      const valid = previous && positive(row.totalShares) && positive(previous.totalShares)
        && positive(row.shareFactor) && finite(row.roundingAdjustment);
      const base = valid ? previous.totalShares * row.shareFactor + row.roundingAdjustment : null;
      const change = positive(base) ? row.totalShares - base : null;
      const validNav = positive(row.nav) && row.navDate === date;
      const flow = finite(change) && validNav ? change * row.nav : null;
      return { ...row, comparableShares: base, change, rate: finite(change) ? change / base : null,
        flow, premium: validNav && positive(row.close) && row.closeDate === date ? row.close / row.nav - 1 : null,
        turnoverRatio: validNav && positive(row.totalShares) && finite(row.turnover) ? row.turnover / (row.totalShares * row.nav) : null };
    });
  }

  function c1(amount, baseline, rules) {
    if (!finite(amount) || baseline.length !== rules.window || !baseline.every(finite)) return { status: '数据不足', direction: 0, mean: null, sigma: null };
    const mean = sum(baseline) / baseline.length;
    const sigma = Math.sqrt(sum(baseline.map(value => (value - mean) ** 2)) / (baseline.length - 1));
    if (sigma === 0) return { status: '历史波动不足', direction: 0, mean, sigma };
    const upper = Math.max(mean + rules.sigma * sigma, rules.minIn);
    const lower = Math.min(mean - rules.sigma * sigma, -rules.minOut);
    const direction = amount >= upper ? 1 : amount <= lower ? -1 : 0;
    return { status: direction ? '达到示例条件' : '未达示例条件', direction, mean, sigma, upper, lower };
  }

  function c2(changes, threshold) {
    const valid = changes.filter(finite);
    const positiveCount = valid.filter(value => value > 0).length;
    const negativeCount = valid.filter(value => value < 0).length;
    return { status: valid.length < 2 ? '数据不足' : '可计算', count: valid.length, positiveCount, negativeCount,
      inRatio: valid.length >= 2 ? positiveCount / valid.length : null,
      outRatio: valid.length >= 2 ? negativeCount / valid.length : null,
      inMet: valid.length >= 2 && positiveCount / valid.length >= threshold,
      outMet: valid.length >= 2 && negativeCount / valid.length >= threshold };
  }

  function createModel(config, scenario, data) {
    const rules = config.rules;
    const historyMinimum = Math.max(321, rules.historyMinimum, 260 + rules.window + 1);
    const members = new Map(config.members.map(member => [member.id, member]));
    const rows = new Map();
    const readyAt = new Map();
    data.funds.forEach(fund => {
      let run = 0;
      const derived = dailyChanges(fund.rows, data.calendar).map(row => {
        const complete = positive(row.totalShares) && positive(row.nav) && row.navDate === row.date && positive(row.shareFactor) && finite(row.roundingAdjustment);
        run = complete ? run + 1 : 0;
        if (run >= historyMinimum && !readyAt.has(fund.id)) readyAt.set(fund.id, row.date);
        return { ...row, historyCount: run };
      });
      rows.set(fund.id, derived);
    });
    const active = (member, date) => member.enabledAt <= date && (!member.disabledAt || date < member.disabledAt);
    const versionAt = date => scenario.versions.filter(version => version.effectiveAt <= date).at(-1) || null;
    const currentVersion = versionAt(data.asOf);
    const currentCandidates = (currentVersion?.members || []).filter(id => active(members.get(id), data.asOf));
    const currentIds = currentCandidates.filter(id => readyAt.get(id) <= data.asOf);
    const cache = new Map();

    function evaluate(date, mode = 'original', group = '') {
      const key = [date, mode, group].join('|');
      if (cache.has(key)) return cache.get(key);
      const index = data.calendar.indexOf(date);
      const version = mode === 'current' ? currentVersion : versionAt(date);
      const scopeIds = (mode === 'current' ? currentCandidates : (version?.members || []))
        .filter(id => !group || members.get(id).group === group);
      const items = scopeIds.map(id => {
        const member = members.get(id);
        const row = rows.get(id)?.[index] || { date, change: null, flow: null, historyCount: 0 };
        const enabled = mode === 'current' || active(member, date);
        const admitted = readyAt.has(id) && readyAt.get(id) <= (mode === 'current' ? data.asOf : date);
        const window = (rows.get(id) || []).slice(index - rules.window, index + 1);
        let status;
        if (!enabled) status = member.enabledAt > date ? '未启用' : '已停用';
        else if (!admitted) status = '历史不足';
        else if (!finite(row.change)) status = '份额待核验';
        else if (!positive(row.nav) || row.navDate !== date) status = '等待净值';
        else if (window.length !== rules.window + 1 || !window.every(point => finite(point.flow))) status = '规则窗口缺数';
        else status = '有效';
        return { id, member, row, enabled, admitted, status, readyAt: readyAt.get(id) || null };
      });
      const enabled = items.filter(item => item.enabled);
      const valid = enabled.filter(item => item.status === '有效');
      const partial = enabled.some(item => item.admitted && item.status !== '有效');
      const amount = valid.length ? sum(valid.map(item => item.row.flow)) : null;
      const baseline = Array.from({ length: rules.window }, (_, offset) => {
        const i = index - rules.window + offset;
        const values = valid.map(item => rows.get(item.id)?.[i]?.flow);
        return values.length && values.every(finite) ? sum(values) : null;
      });
      const condition1 = c1(amount, baseline, rules);
      const condition2 = c2(valid.map(item => item.row.change), rules.directionRatio);
      let signal = '未触发异常';
      if (scenario.parametersPending) signal = '参数待确认';
      else if (!valid.length) signal = enabled.some(item => item.status === '历史不足') ? '历史不足' : '数据不足';
      else if (partial || condition2.count < 2 || condition1.status === '数据不足') signal = '数据不足';
      else if (condition1.status === '历史波动不足') signal = '暂不判定';
      else if (condition1.direction > 0 && condition2.inMet) signal = '异常净申购';
      else if (condition1.direction < 0 && condition2.outMet) signal = '异常净赎回';
      const result = freeze({ date, mode, group, version: version?.id || '无有效版本', items, enabledCount: enabled.length,
        validIds: valid.map(item => item.id), validCount: valid.length, admittedCount: enabled.filter(item => item.admitted).length,
        amount, partial, c1: condition1, c2: condition2, signal, inputVersion: data.inputVersion,
        ruleVersion: rules.version, calculatedAt: mode === 'current' ? data.calculatedAt : date + ' 19:10:00', historyMinimum });
      cache.set(key, result);
      return result;
    }
    // 演示保存的“当时记录”：先生成后冻结；重算从独立缓存读取，不回写此表。
    const originalSignals = freeze(data.calendar.slice(-260).map(date => evaluate(date)));
    function series(date, count, mode = 'original', group = '') {
      const end = data.calendar.indexOf(date) + 1;
      return data.calendar.slice(Math.max(0, end - count), end).map(day => evaluate(day, mode, group));
    }
    function cumulative(date, count, mode, group) {
      const points = series(date, count, mode, group);
      return points.length === count && points.every(point => finite(point.amount) && !point.partial) ? sum(points.map(point => point.amount)) : null;
    }
    function streak(date, mode, group) {
      const points = series(date, rules.streak, mode, group);
      const last = points.at(-1);
      return points.length === rules.streak && finite(last?.amount) && last.amount !== 0 && points.every(point => !point.partial && Math.sign(point.amount) === Math.sign(last.amount) && point.version === last.version && point.validIds.join() === last.validIds.join()) ? Math.sign(last.amount) * rules.streak : 0;
    }
    return Object.freeze({ evaluate, series, cumulative, streak, rows, readyAt, originalSignals, currentIds, versionAt, historyMinimum });
  }
  // 机构报告比较与日度份额计算分离；不依赖前十名明细完整性。
  function institutionComparison(report, previous) {
    const valid = value => Number.isFinite(value) && value >= 0;
    const ratioOf = value => valid(value?.institutionShares) && Number.isFinite(value?.totalShares) && value.totalShares > 0 && value.institutionShares <= value.totalShares ? value.institutionShares / value.totalShares : null;
    const ratio = ratioOf(report), previousRatio = ratioOf(previous);
    const comparable = report?.comparable && previous?.comparable;
    const points = comparable && Number.isFinite(ratio) && Number.isFinite(previousRatio) ? (ratio - previousRatio) * 100 : null;
    const change = comparable && valid(report?.institutionShares) && Number.isFinite(previous?.institutionShares) && previous.institutionShares > 0 ? report.institutionShares / previous.institutionShares - 1 : null;
    return { ratio, points, change };
  }
  window.WolfFundMath = Object.freeze({ dailyChanges, c1, c2, createModel, institutionComparison });
}());
