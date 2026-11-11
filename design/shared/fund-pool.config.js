/* 离线原型的唯一身份配置。全部序列和披露都是虚构；首期身份按用户指定。
 * 具体代码、名称、分组只允许出现在此配置；成员变动追加版本，不删除旧身份。
 */
(function () {
  'use strict';
  window.WolfFundPoolConfig = {
    initialScenario: 'four-draft',
    members: [
      { id: 'focus', code: '510300', name: '华泰柏瑞沪深300ETF', manager: '华泰柏瑞基金', exchange: '上交所', trackingIndex: '沪深300', group: '核心宽基', enabledAt: '2025-01-02', disabledAt: null, basis: { href: '#evidence-focus', label: '加入依据位置（示例，真实披露待核验）' }, demo: { seed: 571, baseShares: 62e9, baseNav: 4.2, historyDays: 660 } },
      { id: 'draft-50', code: '510050', name: '华夏上证50ETF', manager: '华夏基金', exchange: '上交所', trackingIndex: '上证50', group: '核心宽基', enabledAt: '2025-01-02', disabledAt: null, draft: true, basis: { href: '#evidence-draft-50', label: '草稿 · 虚构持有人报告' }, demo: { seed: 218, baseShares: 28e9, baseNav: 2.7, historyDays: 660, nationalHoldingFactor: .82 } },
      { id: 'draft-500', code: '510500', name: '南方中证500ETF', manager: '南方基金', exchange: '上交所', trackingIndex: '中证500', group: '核心宽基', enabledAt: '2025-01-02', disabledAt: null, draft: true, basis: { href: '#evidence-draft-500', label: '草稿 · 虚构持有人报告' }, demo: { seed: 462, baseShares: 19e9, baseNav: 5.3, historyDays: 660, nationalHoldingFactor: .57 } },
      { id: 'draft-1000', code: '512100', name: '南方中证1000ETF', manager: '南方基金', exchange: '上交所', trackingIndex: '中证1000', group: '核心宽基', enabledAt: '2025-01-02', disabledAt: null, draft: true, basis: { href: '#evidence-draft-1000', label: '草稿 · 虚构持有人报告' }, demo: { seed: 349, baseShares: 12e9, baseNav: 2.2, historyDays: 660, nationalHoldingFactor: .39 } },
      { id: 'sample-a', code: 'SAMPLE-A', name: '示例均衡ETF', manager: '虚构管理人甲', exchange: '模拟交易所', trackingIndex: '示例大盘指数', group: '核心宽基', enabledAt: '2025-01-02', disabledAt: null, basis: { href: '#evidence-sample-a', label: '虚构半年报 · 持有人表' }, demo: { seed: 832, baseShares: 31e9, baseNav: 3.3, historyDays: 660 } },
      { id: 'sample-b', code: 'SAMPLE-B', name: '示例成长ETF', manager: '虚构管理人乙', exchange: '模拟交易所', trackingIndex: '示例成长指数', group: '自主观察组', enabledAt: '2026-10-01', disabledAt: null, basis: { href: '#evidence-sample-b', label: '虚构公告 · 加入依据' }, demo: { seed: 913, baseShares: 9e9, baseNav: 1.8, historyDays: 172 } },
      { id: 'sample-c', code: 'SAMPLE-C', name: '示例价值ETF', manager: '虚构管理人丙', exchange: '模拟交易所', trackingIndex: '示例价值指数', group: '自主观察组', enabledAt: '2025-01-02', disabledAt: '2026-10-01', basis: { href: '#evidence-sample-c', label: '虚构年报 · 持有人表' }, demo: { seed: 114, baseShares: 19e9, baseNav: 2.6, historyDays: 660 } }
    ],
    // 规则参数只为演示状态，不代表校准、确认或正式启用。
    rules: { version: 'DEMO-R1', window: 60, sigma: 2, directionRatio: 2 / 3, minIn: 5e8, minOut: 5e8, streak: 3, historyMinimum: 321, illustrative: true },
    scenarios: [
      { id: 'initial', label: '首期 · 单只观察', description: '用户指定的首期范围；行情与披露均为假数据。', versions: [{ id: 'POOL-1', effectiveAt: '2025-01-02', members: ['focus'], note: '首期单只配置（演示）' }] },
      { id: 'expanded', label: '演示 · 多成员与启停', description: '虚构扩展配置：展示多成员、补历史与停用。未增加真实观察对象。', versions: [{ id: 'POOL-1', effectiveAt: '2025-01-02', members: ['focus', 'sample-a', 'sample-c'], note: '初始示例版本' }, { id: 'POOL-2', effectiveAt: '2026-10-01', members: ['focus', 'sample-a', 'sample-b', 'sample-c'], note: '新增示例成员并停用原成员；旧版保留' }] },
      { id: 'nav-wait', label: '演示 · 净值未齐', description: '已达历史门槛的成员缺当日净值，只能展示部分金额小计。', versions: [{ id: 'POOL-1', effectiveAt: '2025-01-02', members: ['focus', 'sample-a'], note: '缺数演示配置' }], overrides: { 'sample-a': { missingLatestNav: true } } },
      { id: 'history-short', label: '演示 · 历史不足', description: '历史尚未补齐，可以看已有份额，但不计入观察池。', versions: [{ id: 'POOL-1', effectiveAt: '2025-01-02', members: ['focus'], note: '历史准备演示配置' }], overrides: { focus: { historyDays: 180 } } },
      { id: 'parameters', label: '演示 · 参数待确认', description: '未确认阈值时保留数值，不输出观察池异常信号。', versions: [{ id: 'POOL-1', effectiveAt: '2025-01-02', members: ['focus', 'sample-a'], note: '待确认规则演示配置' }], parametersPending: true },
      { id: 'four-draft', label: '草稿 · 四只 ETF', description: '四只 ETF 的行情与持仓均为假数据。点击观察池成员可切换单只明细。', versions: [{ id: 'POOL-DRAFT-4', effectiveAt: '2025-01-02', members: ['focus', 'draft-50', 'draft-500', 'draft-1000'], note: '四只 ETF 的草稿配置' }] }
    ]
  };
}());
