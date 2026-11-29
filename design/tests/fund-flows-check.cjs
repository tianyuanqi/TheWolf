/* 本测试只读 design 下的隔离假数据，不访问真实金融库，不修改产品配置。 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const design = path.resolve(__dirname, '..');
const sandbox = { window: {} };
for (const file of ['shared/fund-pool.config.js', 'shared/mock-data.js', 'shared/fund-math.js']) vm.runInNewContext(fs.readFileSync(path.join(design, file), 'utf8'), sandbox);
const { WolfFundPoolConfig: config, WolfMock: mock, WolfFundMath: math } = sandbox.window;
const clone = value => JSON.parse(JSON.stringify(value));
const check = (name, fn) => { fn(); console.log('PASS ' + name); };
const modelFor = scenario => math.createModel(config, scenario, mock.fundPools.find(data => data.id === scenario.id));
const firstScenario = config.scenarios[0], firstData = mock.fundPools[0], initial = modelFor(firstScenario);
const initialId = firstScenario.versions[0].members[0];

check('首期配置驱动，单只有金额而 C2 数据不足', () => {
  const result = initial.evaluate(firstData.asOf);
  assert.equal(result.validCount, firstScenario.versions[0].members.length);
  assert(Number.isFinite(result.amount));
  assert.equal(result.c2.status, '数据不足');
  assert.equal(result.signal, '数据不足');
});
check('至少两份不同观察池，无业务代码变更即可增删并改变分组', () => {
  const expanded = config.scenarios.find(item => item.versions.length > 1);
  const model = modelFor(expanded), data = mock.fundPools.find(item => item.id === expanded.id);
  assert(model.evaluate(data.asOf).items.length > initial.evaluate(firstData.asOf).items.length);
  assert(new Set(model.evaluate(data.asOf).items.map(item => item.member.group)).size > 1);
  const variant = clone(config), scenario = clone(expanded);
  const changed = scenario.versions.at(-1).members.find(id => id !== initialId);
  scenario.versions.at(-1).members = [changed];
  const target = variant.members.find(item => item.id === changed);
  target.group = target.group + '（测试配置）';
  const changedModel = math.createModel(variant, scenario, data);
  assert.equal(changedModel.evaluate(data.asOf, 'original', target.group).items.length, 1);
  assert.equal(changedModel.evaluate(data.asOf).items[0].id, changed);
});
check('321个连续输入门槛，320不能进入合计', () => {
  for (const count of [320, 321]) {
    const data = clone(firstData);
    data.funds[0].rows = data.funds[0].rows.slice(-count);
    const result = math.createModel(config, firstScenario, data).evaluate(data.asOf);
    assert.equal(result.validCount, count === 321 ? 1 : 0);
    assert.equal(result.items[0].status, count === 321 ? '有效' : '历史不足');
  }
});
check('日历缺行不跨日差分；折算尾差与同日净值校验', () => {
  const days = ['2026-01-05', '2026-01-06', '2026-01-07'];
  const base = { totalShares: 100, shareFactor: 1, roundingAdjustment: 0, nav: 2 };
  const rows = [{ ...base, date: days[0], navDate: days[0] }, { ...base, totalShares: 211, shareFactor: 2, roundingAdjustment: 1, date: days[1], navDate: days[1] }];
  const result = math.dailyChanges(rows, days);
  assert.equal(result[1].change, 10); assert.equal(result[1].flow, 20); assert.equal(result[2].flow, null);
  const gap = math.dailyChanges([rows[0], { ...rows[1], date: days[2], navDate: days[2] }], days);
  assert.equal(gap[2].change, null);
  rows[1].navDate = days[0]; assert.equal(math.dailyChanges(rows)[1].flow, null);
  rows[1].roundingAdjustment = null; assert.equal(math.dailyChanges(rows)[1].change, null);
});
check('缺净值保留份额，只显示部分金额，累计不补零', () => {
  const scenario = config.scenarios.find(item => Object.values(item.overrides || {}).some(value => value.missingLatestNav));
  const model = modelFor(scenario), data = mock.fundPools.find(item => item.id === scenario.id), result = model.evaluate(data.asOf);
  assert.equal(result.partial, true); assert.equal(result.signal, '数据不足');
  const missing = result.items.find(item => item.status === '等待净值');
  assert(Number.isFinite(missing.row.change)); assert.equal(missing.row.flow, null);
  assert.equal(model.cumulative(data.asOf, 5, 'original', ''), null);
});
check('C1用样本标准差，包含绝对下限；零波动不判定', () => {
  const rules = { window: 3, sigma: 2, minIn: 10, minOut: 10 };
  const positive = math.c1(12, [1, 2, 3], rules);
  assert.equal(positive.mean, 2); assert.equal(positive.sigma, 1); assert.equal(positive.upper, 10); assert.equal(positive.direction, 1);
  assert.equal(math.c1(-12, [1, 2, 3], rules).direction, -1);
  assert.equal(math.c1(20, [2, 2, 2], rules).status, '历史波动不足');
  assert.equal(math.c1(20, [2, null, 2], rules).status, '数据不足');
  const result = initial.evaluate(firstData.asOf), index = firstData.calendar.indexOf(firstData.asOf);
  const before = initial.rows.get(initialId).slice(index - config.rules.window, index).map(row => row.flow);
  assert.equal(result.c1.mean, before.reduce((a, b) => a + b, 0) / config.rules.window);
});
check('C2按有效比例，零变化只进分母；不足2只不可判断', () => {
  assert.equal(math.c2([], 2 / 3).status, '数据不足');
  assert.equal(math.c2([1], 2 / 3).status, '数据不足');
  const zero = math.c2([1, 0, null], 2 / 3);
  assert.equal(zero.count, 2); assert.equal(zero.inRatio, 0.5); assert.equal(zero.inMet, false);
  assert.equal(math.c2([1, 2, 0], 2 / 3).inMet, true);
});
check('当前达标成员可回算准入前历史；历史输入不足仍留空', () => {
  const index = config.rules.window + 5, date = firstData.calendar[index];
  assert(date < initial.readyAt.get(initialId));
  assert.equal(initial.evaluate(date).amount, null);
  const result = initial.evaluate(date, 'current');
  const input = firstData.funds.find(fund => fund.id === initialId).rows;
  const current = input[index], previous = input[index - 1];
  const expected = (current.totalShares - (previous.totalShares * current.shareFactor + current.roundingAdjustment)) * current.nav;
  assert.equal(result.amount, expected);
  assert(result.validIds.includes(initialId));
  const prior = initial.rows.get(initialId).slice(index - config.rules.window, index).map(row => row.flow);
  assert.equal(result.c1.mean, prior.reduce((a, b) => a + b, 0) / config.rules.window);
  assert.equal(initial.evaluate(firstData.calendar[0], 'current').amount, null);
  assert.equal(initial.evaluate(firstData.calendar[config.rules.window - 1], 'current').amount, null);
});
check('停用保留历史；当前重算不改当时记录，不读取未来输入', () => {
  const scenario = config.scenarios.find(item => item.versions.length > 1), model = modelFor(scenario), data = mock.fundPools.find(item => item.id === scenario.id);
  const stop = config.members.find(item => item.disabledAt && scenario.versions[0].members.includes(item.id));
  const date = data.calendar.filter(day => day < stop.disabledAt).at(-1);
  assert(model.evaluate(date).validIds.includes(stop.id));
  assert(!model.evaluate(data.asOf).validIds.includes(stop.id));
  const hash = value => crypto.createHash('sha256').update(JSON.stringify(value)).digest('hex');
  const before = hash(model.originalSignals);
  assert(!model.evaluate(date, 'current').validIds.includes(stop.id));
  assert.equal(model.evaluate(date, 'current').calculatedAt, data.calculatedAt);
  assert.equal(hash(model.originalSignals), before);
  const futureChanged = clone(data);
  futureChanged.funds.forEach(fund => fund.rows.forEach(row => { if (row.date > date) row.totalShares += 1e10; }));
  const recalculated = math.createModel(config, scenario, futureChanged).evaluate(date);
  assert.equal(recalculated.amount, model.evaluate(date).amount);
  assert(Object.isFrozen(model.originalSignals));
});
check('历史不足与参数待确认分别输出', () => {
  const short = config.scenarios.find(item => Object.values(item.overrides || {}).some(value => value.historyDays));
  const pending = config.scenarios.find(item => item.parametersPending);
  assert.equal(modelFor(short).evaluate(firstData.asOf).signal, '历史不足');
  assert.equal(modelFor(short).evaluate(firstData.asOf, 'current').signal, '历史不足');
  assert.equal(modelFor(pending).evaluate(firstData.asOf).signal, '参数待确认');
});
check('身份与分组只存在于配置，页面/计算/测试无具体身份常量', () => {
  const files = ['market/fund-flows.html', 'market/fund-flows.js', 'shared/fund-math.js', 'shared/mock-data.js', 'tests/fund-flows-check.cjs', 'tests/fund-flows-browser.cjs'];
  for (const file of files) {
    const source = fs.readFileSync(path.join(design, file), 'utf8');
    for (const item of config.members) for (const key of ['code', 'name', 'group']) assert(!source.includes(item[key]), `${file} contains configured ${key}`);
  }
});
if (process.argv[2]) {
  check('其他页面原始示例数据逐字段未变', () => {
    const before = { window: {} };
    vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), before);
    for (const key of Object.keys(before.window.WolfMock).filter(key => key !== 'etfs')) assert.equal(JSON.stringify(mock[key]), JSON.stringify(before.window.WolfMock[key]), key);
  });
}

check('机构份额增长但占比下降，前十完整性不限制机构汇总', () => {
  const result = math.institutionComparison({ totalShares: 120, institutionShares: 66, comparable: true, complete: false }, { totalShares: 100, institutionShares: 60, comparable: true });
  assert.equal(result.ratio, .55);
  assert(Math.abs(result.points + 5) < 1e-10);
  assert(Math.abs(result.change - .1) < 1e-10);
});
check('机构报告缺失、上期零份额及不可比不计算增长率；合法零不当缺失', () => {
  const current = { totalShares: 100, institutionShares: 50, comparable: true };
  for (const previous of [undefined, {...current, institutionShares: 0}, {...current, institutionShares: null}, {...current, comparable: false}]) assert.equal(math.institutionComparison(current, previous).change, null);
  assert.equal(math.institutionComparison({...current, institutionShares: null}, current).ratio, null);
  assert.equal(math.institutionComparison({...current, totalShares: 0}, current).ratio, null);
  const zero = math.institutionComparison({...current, institutionShares: 0}, current);
  assert.equal(zero.ratio, 0); assert.equal(zero.change, -1); assert.equal(zero.points, -50);
  const same = math.institutionComparison(current, current);
  assert.equal(same.change, 0); assert.equal(same.points, 0);
});
