/* 仅供离线 UI 设计：固定种子的合成行情，绝非真实金融事实。 */
(function () {
  'use strict';
  const asOf = '2026-10-23';
  const source = '示例数据';
  const round = (value, digits = 2) => Number(value.toFixed(digits));

  /** 固定种子；不使用当前时间，刷新和跨页面读取保持一致。 */
  function seeded(seed) {
    let value = seed >>> 0;
    return function () {
      value = (Math.imul(value, 1664525) + 1013904223) >>> 0;
      return value / 4294967296;
    };
  }

  /** 仅模拟工作日，不声称覆盖中国交易所的法定休市日历。 */
  function datesBetween(start, end) {
    const result = [];
    const date = new Date(start + 'T00:00:00Z');
    while (date.toISOString().slice(0, 10) <= end) {
      if (date.getUTCDay() !== 0 && date.getUTCDay() !== 6) {
        result.push(date.toISOString().slice(0, 10));
      }
      date.setUTCDate(date.getUTCDate() + 1);
    }
    return result;
  }

  const dates = datesBetween('2022-10-03', asOf);
  const random = seeded(20261026);
  let movement = 0;
  const common = dates.map((date, index) => {
    const shock = (random() - 0.5) * 0.026;
    movement = movement * 0.7 + shock;
    const wave = (Math.sin(index / 43) + 1) / 2;
    const activity = Math.min(1, 0.45 * wave + Math.abs(movement) * 20 + random() * 0.24);
    const amount = Math.round((8000 + activity * 12000) * 1e8);
    const sh = Math.round(amount * (0.43 + random() * 0.04));
    const bj = Math.round(amount * (0.017 + random() * 0.015));
    return { date, shock: movement, amount, sh, sz: amount - sh - bj, bj };
  });

  const definitions = [
    { code: '000001.SH', name: '上证指数', start: 3150, share: 0.36, seed: 101, sensitivity: 0.56 },
    { code: '399001.SZ', name: '深证成指', start: 10300, share: 0.27, seed: 202, sensitivity: 0.85 },
    { code: '399006.SZ', name: '创业板指', start: 2150, share: 0.13, seed: 303, sensitivity: 1.08 },
    { code: '000688.SH', name: '科创 50', start: 950, share: 0.075, seed: 404, sensitivity: 1.22 }
  ];

  const indices = definitions.map(definition => {
    const rand = seeded(definition.seed);
    let previous = definition.start;
    const bars = common.map((day, index) => {
      const anchor = definition.start * (1 + 0.00011 * index + 0.07 * Math.sin(index / 115));
      const reversion = (anchor / previous - 1) * 0.025;
      const open = round(previous * (1 + (rand() - 0.5) * 0.007));
      const close = round(previous * (1 + day.shock * definition.sensitivity + (rand() - 0.5) * 0.012 + reversion));
      const high = round(Math.max(open, close) * (1 + rand() * 0.012));
      const low = round(Math.min(open, close) * (1 - rand() * 0.012));
      const volatility = Math.abs(close / previous - 1);
      const amount = Math.round(day.amount * definition.share * Math.min(1.35, 0.82 + rand() * 0.2 + volatility * 8));
      previous = close;
      return { date: day.date, open, high, low, close, amount };
    });
    return { code: definition.code, name: definition.name, source, asOf, unit: '点', amountUnit: '元', bars };
  });

  const market = {
    code: 'CN.A.AMOUNT', name: '全市场总成交额', source, asOf, unit: '元',
    scope: '沪深北三市 A 股股票成交额合计（模拟）',
    bars: common.map(({ date, amount, sh, sz, bj }) => ({ date, amount, sh, sz, bj }))
  };

  // ETF 使用独立种子，不改变既有行情总览的合成序列。单位均为份。
  // ETF 原始示例只在加载独立观察池配置的页面生成；其他页面数据不变。
  const fundPools = window.WolfFundPoolConfig ? (() => {
    const config = window.WolfFundPoolConfig;
    const calendar = dates.slice(-660);
    const scenarios = typeof document !== 'undefined' && document.body?.dataset.sketch === 'stock-query-v1'
      ? config.scenarios.filter(scenario => scenario.id === config.initialScenario) : config.scenarios;
    return scenarios.map(scenario => {
      const memberIds = [...new Set(scenario.versions.flatMap(version => version.members))];
      const funds = memberIds.map(id => {
        const member = config.members.find(item => item.id === id);
        const settings = { ...member.demo, ...(scenario.overrides?.[id] || {}) };
        const rand = seeded(settings.seed);
        let shares = settings.baseShares;
        let nav = settings.baseNav;
        const sampleDates = calendar.slice(-settings.historyDays);
        const rows = sampleDates.map((date, index) => {
          const remaining = sampleDates.length - index;
          const change = Math.round(((rand() - 0.48) * 0.9 + Math.sin(index / 15) * 0.14 + (remaining <= 3 ? 1.25 : 0)) * 1e8);
          shares += change;
          nav *= 1 + (rand() - 0.47) * 0.012;
          const close = nav * (1 + (rand() - 0.5) * 0.002);
          return { date, totalShares: shares, shareFactor: 1, roundingAdjustment: 0, nav: settings.missingLatestNav && remaining === 1 ? null : round(nav, 4), navDate: date, close: round(close, 4), closeDate: date, turnover: Math.round((0.6 + rand() * 1.7) * 1e9), indexChange: (rand() - 0.45) * 0.025, indexFiveDay: (rand() - 0.4) * 0.06, marketAmount: Math.round((0.8 + rand() * 0.6) * 1e12), marketRelative: round(0.85 + rand() * 0.55, 2), marketScope: '沪深', publishedAt: date + ' 19:00:00', fetchedAt: date + ' 19:05:00', inputVersion: 'DEMO-I1' };
        });
        // 独立虚构持有人快照，原始输入仅在假数据源定义。
        const anchor = rows.find(row => row.date === '2026-06-30')?.totalShares || settings.baseShares;
        const nationalHoldingFactor = settings.nationalHoldingFactor ?? 1;
        const identities = [
          ['official-b', '示例中央投资机构乙（虚构）', true],
          ['official-a', '示例机构主体甲（虚构）', true],
          ['ins-a', '示例人寿保险甲－传统账户', false],
          ['ins-b', '示例人寿保险乙－分红账户', false],
          ['sec-a', '示例证券投资机构', false],
          ['ins-c', '示例养老保险丙－自有资金', false],
          ['ins-d', '示例人寿保险丁－分红账户', false],
          ['settlement', '示例结算机构', false],
          ['trust', '示例国际信托－集合计划', false],
          ['fund', '示例稳健配置基金', false],
          ['old-a', '示例投资机构戊', false],
          ['old-b', '示例投资机构己', false]
        ];
        const reportDefinitions = [
          { id: '2025-H1', label: '2025年中报', reportAt: '2025-06-30', publishedAt: '2025-08-28', previousId: null, weights: [30, 18.2, 4.8, 5.4, 1.2, null, null, 1, 1.1, .8, .6, .5] },
          { id: '2025-FY', label: '2025年报', reportAt: '2025-12-31', publishedAt: '2026-03-30', previousId: '2025-H1', weights: [35, 18.2, 4, 5, 1.4, null, null, 1.2, 1.1, .8, .6, .5] },
          { id: '2026-H1', label: '2026年中报', reportAt: '2026-06-30', publishedAt: '2026-08-28', previousId: '2025-FY', weights: [51.8, 18.2, 3.2, 2.4, 2.1, 1.9, 1.6, 1.3, 1.1, .8, null, null] }
        ];
        // 全部机构汇总独立于具名前十；各期假比例是原始示例输入。
        const institutionRatios = [[.76, .84, .90], [.85, .83, .78], [.70, .652, .65], [.55, .55, .55]][config.members.indexOf(member) % 4];
        const holderReports = reportDefinitions.map((def, reportIndex) => ({
          id: def.id, label: def.label, reportAt: def.reportAt, publishedAt: def.publishedAt,
          previousId: def.previousId, complete: true, comparable: true, version: 'DEMO-H1',
          totalShares: rows.find(row => row.date === def.reportAt)?.totalShares || settings.baseShares,
          institutionShares: Math.round((rows.find(row => row.date === def.reportAt)?.totalShares || settings.baseShares) * institutionRatios[reportIndex]),
          institutionSource: '虚构基金报告 · 期末基金份额持有人结构 · 全部机构投资者（无真实原件）',
          denominator: '该报告期末基金总份额', source: '虚构基金报告 · 前十名基金份额持有人表（无真实原件）',
          rows: identities.flatMap(([holderId, name, nationalTeam], index) => def.weights[index] === null ? [] : [{
            id: holderId, name, nationalTeam,
            shares: Math.round(anchor * def.weights[index] / 100 * (nationalTeam ? nationalHoldingFactor : 1))
          }]).sort((a, b) => b.shares - a.shares)
        })).reverse();
        const evidenceId = member.basis.href.slice(1);
        return { id, rows, holderReports, evidence: { id: evidenceId, title: member.name + ' · 持有人披露示例', reportAt: '2026-06-30', publishedAt: '2026-08-28', location: '示例半年报 · 持有人表（无真实原件）', holder: '示例机构主体甲（虚构）', heldShares: Math.round((rows.find(row => row.date === '2026-06-30')?.totalShares || 0) * 0.182 * nationalHoldingFactor), holdingRatio: 0.182 * nationalHoldingFactor, text: '这是一份用于核对页面布局的虚构资料，没有真实持有人或持仓事实。正式使用时应保存持有人原名、报告期末、披露时间、原文链接和页码。披露持仓不能直接归因到某天的净申赎。' }, events: [{ id: 'notice-' + id, date: null, publishedAt: '2026-10-16', title: '增持相关公告（虚构示例）', scope: '只说明产品类别，未指明单只基金', text: '发生日期未知，按公告日展示；不能据此认定所选基金发生了具名主体交易。' }, { id: 'report-' + id, date: '2026-06-30', publishedAt: '2026-08-28', title: '半年持有人报告（虚构示例）', scope: member.name, text: '持仓所属日与公开日分开。报告发布前的历史回看不可使用该披露。' }] };
      });
      return { id: scenario.id, calendar, funds, source: '全部为虚构示例', inputVersion: 'DEMO-I1', asOf, calculatedAt: asOf + ' 19:10:00', calendarNote: '模拟工作日：跳过周末，未扣除法定休市日。正式版本须使用核实的交易日历。' };
    });
  })() : [];

  // 量价页独立模拟成分股分布；不改写已定稿行情的价格和成交额。
  // 家数仅为布局样本，不是这些指数的真实成分数量或历史成员。
  const volumePrice = {
    source, version: 'volume-price-demo-20261028',
    scopes: indices.map((item, scopeIndex) => {
      const rand = seeded(28100 + scopeIndex);
      const total = [2200, 500, 100, 50][scopeIndex];
      return {
        code: item.code, scope: '所选指数成分范围（模拟）',
        breadth: item.bars.map((bar, index) => {
          const change = index ? bar.close / item.bars[index - 1].close - 1 : 0;
          const suspended = Math.floor(rand() * Math.max(1, total * 0.004));
          const missing = index % 97 === 0 || (scopeIndex === 2 && index === item.bars.length - 1) ? 2 : 0;
          const unchanged = Math.floor(rand() * Math.max(1, total * 0.025));
          const valid = total - suspended - missing;
          const fraction = Math.max(0.13, Math.min(0.87, 0.5 + change * 16 + (rand() - 0.5) * 0.27));
          const advancing = Math.round((valid - unchanged) * fraction);
          return { date: bar.date, total, advancing, declining: valid - unchanged - advancing, unchanged, suspended, missing };
        })
      };
    })
  };

  // 七页草稿共用的虚构研究场景；证券代码 DEMO-* 不对应真实证券。
  const stockDefinitions = [
    { id: 'S1', code: 'DEMO-01', name: '澄川装备', sector: '工业设备（示例）', business: '为工业设备提供精密零部件，收入主要来自存量客户的更新需求。', start: 24, end: 42.6, seed: 8101, themeIds: ['G1'], tags: ['持仓', '正在研究'], revenue: [21, 24, 28, 15], profit: [1.8, 2.1, 2.5, 1.35], cash: [1.6, 2.3, 2.4, 1.1], epsTTM: 2.1, bookPerShare: 13.2 },
    { id: 'S2', code: 'DEMO-02', name: '衡远材料', sector: '工业材料（示例）', business: '生产耐用工业材料，研究重点是产能利用率、客户验证与现金回收。', start: 43, end: 28.4, seed: 8102, themeIds: ['G1'], tags: ['持仓', '重点观察'], revenue: [32, 31, 30, 14], profit: [3, 2.2, 1.6, .65], cash: [2.6, 1.7, 1.2, .4], epsTTM: 1.2, bookPerShare: 15.1 },
    { id: 'S3', code: 'DEMO-03', name: '云岚温控', sector: '汽车零部件（示例）', business: '现有收入来自汽车温控。服务器散热处于样品验证阶段，相关订单与收入尚未披露。', start: 22, end: 67.2, seed: 8103, themeIds: ['G2'], tags: ['研究过', '暂不参与'], revenue: [18, 19, 20, 9.8], profit: [1.5, 1.4, 1.2, .45], cash: [1.1, .9, .8, null], epsTTM: .9, bookPerShare: 8.6 }
  ];
  const stocks = stockDefinitions.map(def => {
    const rand = seeded(def.seed);
    let previous = def.start;
    const bars = dates.map((date, i) => {
      const t = i / (dates.length - 1);
      const close = i === dates.length - 1 ? def.end : round(def.start + (def.end - def.start) * t + Math.sin(t * 22) * 2.3 + Math.sin(t * 71) * .6 + (rand() - .5) * .8);
      const open = round(previous * (1 + (rand() - .5) * .008));
      const high = round(Math.max(open, close) * (1 + rand() * .012));
      const low = round(Math.min(open, close) * (1 - rand() * .012));
      previous = close;
      return { date, open, high, low, close, amount: Math.round((.8 + rand() * 2.4) * 1e8) };
    });
    const periods = ['2023年度', '2024年度', '2025年度', '2026上半年'];
    const publications = ['2024-03-28', '2025-03-27', '2026-03-26', '2026-08-21'];
    return { id: def.id, code: def.code, name: def.name, sector: def.sector, business: def.business, themeIds: def.themeIds, tags: def.tags,
      source, asOf, unit: '元', amountUnit: '元', adjustment: '不复权；示例期间无拆股、送转或分红事件，仅表达价格变化', bars,
      financials: periods.map((period, i) => ({ period, publishedAt: publications[i], revenue: def.revenue[i] * 1e8, profit: def.profit[i] * 1e8, operatingCash: def.cash[i] === null ? null : def.cash[i] * 1e8, evidenceId: 'D' + def.id.slice(1) })),
      valuation: { asOf, epsTTM: def.epsTTM, bookPerShare: def.bookPerShare, publishedAt: '2026-08-21', period: '截至2026-06-30的最近12个月／期末净资产', evidenceId: 'D' + def.id.slice(1) }
    };
  });
  // 新增个股VOL样本，原始单位为股；独立种子不改变既有价格、金额或其他页面数据。
  // 这里只构造与示例金额/高低价相容的合成股数，不是实际取数或缺失成交量的回填算法。
  stocks.forEach((stock, index) => {
    const rand = seeded(29100 + index);
    stock.volumeUnit = '股';
    stock.bars.forEach(bar => {
      const min = Math.ceil(bar.amount / bar.high), max = Math.floor(bar.amount / bar.low);
      bar.volume = min + Math.floor(rand() * (max - min + 1));
    });
  });
  // 指数VOL表示对应成分范围的成交股数合计，不能拿指数点位反推股数。
  // 独立合成序列只供切换演示；四指数范围重叠，不能相加作为全市场。
  indices.forEach((item, index) => {
    const rand = seeded(29200 + index);
    item.volumeUnit = '股';
    item.volumeScope = '所选指数成分股成交股数合计（模拟）';
    item.bars.forEach(bar => { bar.volume = Math.round((.6 + rand() * .8) * [180, 140, 32, 18][index] * 1e8); });
  });
  const themes = [
    { id: 'G1', name: '设备更新与国产替代', summary: '观察需求能否转化为订单、盈利和现金回收。', stance: '持续研究', reason: '优先研究可核对的主营需求，愿意等待经营数据逐期验证。', stockIds: ['S1', 'S2'], thesisIds: ['T1', 'T2'], links: [
      { stockId: 'S1', stage: '已有收入', business: '精密零部件', evidenceId: 'D1', claim: '2026上半年收入15亿元；更新需求贡献没有单独披露。', gap: '不能把全部收入增长归因于设备更新。' },
      { stockId: 'S2', stage: '客户验证', business: '耐用工业材料', evidenceId: 'D2', claim: '新材料仍处客户验证阶段；存量业务利润承压。', gap: '新增订单、利用率改善的时间尚不明确。' }
    ] },
    { id: 'G2', name: '服务器散热', summary: '分清技术可能性、样品验证与实际收入。', stance: '暂不参与', reason: '现有主营与热门叙事有距离，订单和收入证据不足，不符合我的研究偏好。', stockIds: ['S3'], thesisIds: ['T3'], links: [
      { stockId: 'S3', stage: '样品验证', business: '汽车温控', evidenceId: 'D3C', claim: '有样品验证，未披露服务器散热批量订单与收入。', gap: '验证进度、客户及商业转化均待核对。' }
    ] }
  ];
  const documents = stocks.map(s => ({
    id: 'D' + s.id.slice(1), title: s.name + '财务与业务摘要（虚构）', publisher: s.name + '（虚构公司）', kind: '公司披露示例',
    publishedAt: '2026-08-21', acquiredAt: '2026-08-22', period: '2023—2025年度及2026上半年', version: 'demo-v1', location: '示例资料 · 第2页财务表、第3页业务说明',
    excerpt: s.business + ' 财务示例：' + s.financials.map(f => `${f.period}，收入${round(f.revenue / 1e8)}亿元、利润${round(f.profit / 1e8)}亿元、经营现金流${f.operatingCash === null ? '未披露' : round(f.operatingCash / 1e8) + '亿元'}`).join('；') + `。${s.valuation.period}，每股收益${s.valuation.epsTTM}元，每股净资产${s.valuation.bookPerShare}元。`,
    supports: '支持表内经营数值；不能据此证明未来收益或给出合理买入价格。'
  }));
  documents.push(
    { id: 'D1O', title: '澄川装备当时的半年资料（虚构）', publisher: '澄川装备（虚构公司）', kind: '历史披露示例', publishedAt: '2024-08-20', acquiredAt: '2024-10-22', period: '2024上半年', version: 'demo-original', location: '示例资料 · 第1页第2段', excerpt: '原有客户更新订单增加，回款速度仍待全年观察。', supports: '支持当时的研究起点；不包含后来披露信息。' },
    { id: 'D2O', title: '衡远材料当时的业务资料（虚构）', publisher: '衡远材料（虚构公司）', kind: '历史披露示例', publishedAt: '2025-03-27', acquiredAt: '2025-04-09', period: '2024年度', version: 'demo-original', location: '示例资料 · 第1页第3段', excerpt: '新材料正在验证，2024年度收入31亿元、利润2.2亿元。', supports: '验证阶段不是订单承诺；当时尚无量产时间表。' },
    { id: 'D3C', title: '服务器散热业务说明（虚构）', publisher: '云岚温控（虚构公司）', kind: '公司说明示例', publishedAt: '2026-10-21', acquiredAt: '2026-10-22', period: '截至2026-10-21', version: 'demo-v1', location: '示例资料 · 第1页第2段', excerpt: '服务器散热产品正在样品验证。目前尚未披露批量订单或收入。', supports: '支持“正在验证”；不支持“已取得大额订单”。' },
    { id: 'D3M', title: '网传大额订单消息（虚构）', publisher: '示例自媒体甲', kind: '第三方转述', publishedAt: '2026-10-20', acquiredAt: '2026-10-22', period: '未说明', version: 'demo-v1', location: '示例帖文 · 第1段', excerpt: '据未具名人士称，云岚温控已拿到服务器散热大额订单。', supports: '未给出原始材料；转述不能独立证明订单存在。' },
    { id: 'D3R', title: '订单消息转引（虚构）', publisher: '示例资讯乙', kind: '转载', publishedAt: '2026-10-20', acquiredAt: '2026-10-22', period: '未说明', version: 'demo-v1', originId: 'D3M', location: '示例文章 · 第1段', excerpt: '转引示例自媒体甲关于大额订单的说法。', supports: '与D3M同源，不算第二条独立证据。' }
  );
  const theses = [
    { id: 'T1', stockId: 'S1', title: '更新需求能否变成持续回款', createdAt: '2024-10-23', provenance: '当时记录', original: '我看好老客户的设备更新需求，但收入增长必须最终带来现金回收。', horizon: '2—3年', decision: '继续持有', decisionReason: '订单方向尚可，继续核对经营现金流与利润是否同步。', reviewAt: '2026-11-06', reconsider: '若连续两次报告中回款持续弱于利润，需要重新检查客户与订单质量。', confidence: '有条件看好',
      hypotheses: [{ text: '更新需求能形成可持续订单', support: 'D1O', counter: '原资料未分拆更新需求收入，贡献仍未知。', watch: '后续披露中订单及客户需求的变化' }, { text: '利润增长能够转化为经营现金流', support: 'D1O', counter: '单期现金流可能受回款节奏影响，需连续核对。', watch: '利润与经营现金流的多期变化' }],
      versions: [{ date: '2024-10-23', decision: '买入', note: '以更新需求与回款改善作为观察方向，保留未知。' }, { date: '2026-08-24', decision: '继续持有', note: '新增半年资料；未将全部收入增长解释为更新需求兑现。' }]
    },
    { id: 'T2', stockId: 'S2', title: '等待新材料商业化是否仍有依据', createdAt: '2025-04-18', provenance: '事后补记', original: '最初买入时期待新材料放量，现在需要重新核对等待的依据。此段是事后回忆，不是买入当天的记录。', horizon: '1—3年', decision: '继续研究', decisionReason: '经营与回款走弱，先补订单和验证进度，不用持有时间代替证据。', reviewAt: '2026-10-20', reconsider: '若新增订单仍无证据，且经营现金持续走弱，重新评估原判断。', confidence: '存在疑问',
      hypotheses: [{ text: '验证能够在持有期内转为实际订单', support: 'D2O', counter: '没有可确认的量产时间表。', watch: '新增订单、验证阶段与客户披露' }, { text: '存量业务能够支持等待新业务的成本', support: 'D2O', counter: '利润和现金回收承压。', watch: '财报中的利润、经营现金流与资金需求' }],
      versions: [{ date: '2025-04-18', decision: '补记理由', note: '原买入时无完整记录，不能还原当时全部想法。' }, { date: '2026-08-25', decision: '继续研究', note: '盈利与现金回收走弱，需要重新核对。' }]
    },
    { id: 'T3', stockId: 'S3', title: '不因散热叙事改变自己的原则', createdAt: '2026-10-22', provenance: '当时记录', original: '汽车温控业务有基础，不等于服务器散热已形成收入。我不愿仅凭热门叙事参与。', horizon: '1—3年', decision: '不买', decisionReason: '等可核对的批量订单或收入出现，再考虑是否值得研究。', reviewAt: '2026-12-01', reconsider: '公司披露可核对的订单或收入后，再评估业务与估值。', confidence: '证据不足',
      hypotheses: [{ text: '服务器散热能成为实质业务', support: 'D3C', counter: '当前只到样品验证阶段，订单说法未获原始材料支持。', watch: '正式披露的业务收入与订单' }],
      versions: [{ date: '2026-10-22', decision: '不买', note: '公司说明与转述冲突，先保持个人原则。' }]
    }
  ];
  const events = [
    { id: 'E1', stockId: 'S3', themeId: 'G2', date: '2026-10-21', publishedAt: '2026-10-21', title: '散热订单说法与公司说明不一致', summary: '同一事件的两篇转述来自同源，公司材料只说明处于样品验证。', status: '存在冲突', type: '业务进展', documentIds: ['D3C', 'D3M', 'D3R'], thesisId: 'T3', interpretation: '个人解读：当前证据不足以把验证等同于订单，暂不改变不参与的决定。', question: '后续是否披露批量订单、收入或明确的验证结果？' },
    { id: 'E2', stockId: 'S2', themeId: 'G1', date: '2026-08-21', publishedAt: '2026-08-21', title: '半年经营数据需要重新核对', summary: '最新半年资料披露利润与经营现金流，需与原假设一起复核。', status: '有原始材料', type: '经营披露', documentIds: ['D2'], thesisId: 'T2', interpretation: '个人解读：等待新业务的同时，存量业务承压，继续研究的依据需要补充。', question: '下次资料能否说明验证进度和现金回收变化？' },
    { id: 'E3', stockId: 'S1', themeId: 'G1', date: '2026-08-21', publishedAt: '2026-08-21', title: '更新需求与回款需要分开检查', summary: '收入与利润已有数据，但更新需求贡献没有单列，不能直接验证全部原理由。', status: '有原始材料', type: '经营披露', documentIds: ['D1'], thesisId: 'T1', interpretation: '个人解读：价格上涨和收入增加不等于所有假设已经成立，继续核对现金回收。', question: '收入增长来自哪些业务，回款能否持续？' }
  ];
  const portfolio = { asOf, currency: 'CNY', cash: 80000, positions: [
    { stockId: 'S1', quantity: 2000, unitCost: 31, firstBoughtAt: '2024-10-23', thesisId: 'T1' },
    { stockId: 'S2', quantity: 3000, unitCost: 38, firstBoughtAt: '2025-04-10', thesisId: 'T2' }
  ] };
  const reviews = [
    { id: 'R2', thesisId: 'T2', due: '2026-10-20', trigger: '到期复核 · 经营资料已更新', status: '待复核', prior: '继续等待客户验证，尚无明确订单。', current: '最新披露仍没有量产时间表，利润与现金回收承压。', outcome: '原假设被削弱', evidenceIds: ['D2'], question: '需要哪些新证据，才能继续支持等待？', conclusion: '' },
    { id: 'R1', thesisId: 'T1', due: '2026-11-06', trigger: '例行复核', status: '待复核', prior: '期待更新需求带来订单和回款。', current: '收入与利润增长；更新需求的独立贡献仍未披露，现金回收继续观察。', outcome: '部分支持，仍有未知', evidenceIds: ['D1'], question: '这次盈利有多少与原判断有关，目前能证明到哪一步？', conclusion: '' },
    { id: 'R3', thesisId: 'T3', due: '2026-12-01', trigger: '手工关注 · 消息存在冲突', status: '待复核', prior: '样品验证与实际收入分开判断。', current: '公司说明仅支持样品验证，转述中的大额订单缺少原始材料。', outcome: '商业化尚无证据', evidenceIds: ['D3C', 'D3M'], question: '是否出现足够证据，值得重新开始研究？', conclusion: '' }
  ];


  // 查询页专用的固定虚构档案。复用原有三只证券，不改其他页面的任何原始数值。
  const bankRand = seeded(45004);
  let bankClose = 18;
  const bankBars = dates.map(date => {
    const open = round(bankClose), close = round(open * (1 + (bankRand() - .49) * .018));
    const high = round(Math.max(open, close) * 1.008), low = round(Math.min(open, close) * .992);
    const volume = Math.round((1 + bankRand()) * 1e7);
    bankClose = close;
    return { date, open, close, high, low, volume, amount: Math.round(volume * (open + close) / 2) };
  });
  const queryBank = { id: 'S4', code: 'DEMO-04', name: '澄海银行', sector: '银行（示例）',
    business: '面向个人和企业提供存贷款、支付结算与财富管理服务。', themeIds: [], tags: ['银行样本'],
    source, asOf, unit: '元', amountUnit: '元', volumeUnit: '股', bars: bankBars,
    adjustment: '不复权；虚构价格序列，不表示含分红回报',
    financials: ['2023年度', '2024年度', '2025年度', '2026上半年'].map((period, i) => ({ period,
      publishedAt: ['2024-03-28', '2025-03-27', '2026-03-26', '2026-08-21'][i],
      revenue: [820, 850, 900, 470][i] * 1e8, profit: [240, 250, 270, 140][i] * 1e8,
      operatingCash: [300, 280, 360, 220][i] * 1e8, evidenceId: 'DSQ4' })),
    valuation: { asOf, epsTTM: 2.6, bookPerShare: 27.8, publishedAt: '2026-08-21',
      period: '截至2026-06-30的最近12个月／期末净资产', evidenceId: 'DSQ4' } };
  const stockQuery = {
    stocks: [...stocks, queryBank],
    aliases: { S1: ['chengchuan', 'cczb'], S2: ['hengyuan', 'hycl'], S3: ['yunlan', 'ylwk'], S4: ['chenghai', 'ch yh', 'chyh'] },
    indexAliases: [['shangzheng', 'szzs'], ['shenzheng', 'szcz'], ['chuangyeban', 'cyb'], ['kechuang', 'kc50']],
    registeredIndices: [
      { id: '000300.SH', code: '000300.SH', name: '沪深300', unit: '点', bars: [], asOf: null },
      { id: '000852.SH', code: '000852.SH', name: '中证1000', unit: '点', bars: [], asOf: null }
    ],
    profiles: {
      S1: { kind: 'industrial', market: '深市 · 虚构证券', founded: '2001', listed: '2012', employees: 6200,
        controller: '示例创始人甲', roe: 9.8, roeScope: '2026上半年 · 期间加权ROE',
        grossMargin: 26.5, debtRatio: 38.2, totalShares: 4e8, floatShares: 3.5e8,
        businesses: [{ name: '精密零部件', revenue: 9.3e8, cost: 6.7e8 }, { name: '自动化模块', revenue: 4.5e8, cost: 3.4e8 }, { name: '其他业务', revenue: 1.2e8, cost: .9e8 }],
        businessDenominator: 15e8, businessScope: '全部营业收入 · 产品维度',
        regions: [{ name: '境内', revenue: 11e8 }, { name: '境外', revenue: 4e8 }],
        holderCount: 32600, previousHolderCount: 34800, holderScope: '截至2026-06-30，前十大股东披露范围',
        holders: [{ name: '示例创始人甲', shares: 1.3e8, institution: false }, { name: '示例产业集团', shares: .6e8, institution: true }, { name: '示例基金甲', shares: .28e8, institution: true }],
        dividendState: '未取得实施公告', repurchaseState: '来源缺失', riskState: '阈值待确认' },
      S2: { kind: 'cyclical', market: '沪市 · 虚构证券', founded: '1998', listed: '2008', employees: 9800,
        controller: '示例产业集团乙', roe: 3.1, roeScope: '2026上半年 · 期间加权ROE',
        grossMargin: 11.2, debtRatio: 51.6, totalShares: 6e8, floatShares: 5.7e8,
        businesses: [{ name: '耐用材料', revenue: 7.2e8, cost: 6.2e8 }, { name: '功能材料', revenue: 2.8e8, cost: 2.1e8 }],
        businessDenominator: 14e8, businessScope: '已披露产品收入；未覆盖全部公司收入',
        regions: [{ name: '境内', revenue: 11e8 }, { name: '境外', revenue: 3e8 }],
        segments: [{ name: '材料制造', revenue: 12e8 }, { name: '贸易配送', revenue: 8e8 }, { name: '内部抵销', revenue: -6e8 }],
        holderCount: 68400, previousHolderCount: 63000, holderScope: '截至2026-06-30，前十大股东披露范围',
        holders: [{ name: '示例产业集团乙', shares: 2.6e8, institution: true }, { name: '示例投资基金乙', shares: .42e8, institution: true }],
        dividendState: '未取得实施公告', repurchaseState: '来源缺失', riskState: '阈值待确认' },
      S3: { kind: 'industrial', market: '深市 · 虚构证券', founded: '2007', listed: '2017', employees: null,
        controller: '示例创始人丙', roe: 4.7, roeScope: '2026上半年 · 期间加权ROE',
        grossMargin: null, debtRatio: 42.3, totalShares: 5e8, floatShares: 4.1e8,
        businesses: [{ name: '汽车温控', revenue: 9.8e8, cost: null }], businessDenominator: 9.8e8,
        businessScope: '全部营业收入 · 产品维度；服务器散热收入未披露', regions: [],
        holderCount: null, previousHolderCount: null, holderScope: '所选报告股东资料缺失', holders: [],
        dividendState: '未取得实施公告', repurchaseState: '来源缺失', riskState: '资料不足' },
      S4: { kind: 'bank', market: '沪市 · 虚构证券', founded: '1996', listed: '2011', employees: 18600,
        controller: '无实际控制人（虚构披露）', roe: 12.6, roeScope: '2026上半年 · 年化普通股加权ROE',
        grossMargin: null, debtRatio: null, totalShares: 110e8, floatShares: 85e8,
        businesses: [{ name: '利息净收入', revenue: 300e8, cost: null }, { name: '手续费及佣金净收入', revenue: 110e8, cost: null }, { name: '其他净收入', revenue: 60e8, cost: null }],
        businessDenominator: 470e8, businessScope: '全部营业收入 · 净收入构成', regions: [],
        holderCount: 146000, previousHolderCount: 151000, holderScope: '截至2026-06-30，前十大股东披露范围',
        holders: [{ name: '示例控股集团丁', shares: 30e8, institution: true }, { name: '示例保险机构戊', shares: 8e8, institution: true }],
        dividendState: '实施公告待适配', repurchaseState: '来源缺失', riskState: '阈值待确认' }
    },
    events: [
      { stockId: 'S1', date: '2026-08-21', title: '半年经营报告（虚构）', kind: '定期报告', effectiveAt: '2026-06-30', state: '已披露', evidenceId: 'D1' },
      { stockId: 'S2', date: '2026-08-21', title: '半年业务及分部报告（虚构）', kind: '定期报告', effectiveAt: '2026-06-30', state: '已披露', evidenceId: 'D2' },
      { stockId: 'S3', date: '2026-10-21', title: '散热业务进展说明（虚构）', kind: '业务进展', effectiveAt: null, state: '样品验证', evidenceId: 'D3C' },
      { stockId: 'S4', date: '2026-08-21', title: '半年经营报告（虚构）', kind: '定期报告', effectiveAt: '2026-06-30', state: '已披露', evidenceId: 'DSQ4' }
    ]
  };
  documents.push({ id: 'DSQ4', title: '澄海银行半年财务摘要（虚构）', publisher: '澄海银行（虚构公司）',
    kind: '银行披露示例', publishedAt: '2026-08-21', acquiredAt: '2026-08-22', period: '2026上半年',
    version: 'demo-bank-v1', location: '示例第2页指标、第3页收入构成',
    excerpt: '营业收入470亿元，其中利息净收入300亿元、手续费及佣金净收入110亿元、其他净收入60亿元。年化普通股加权ROE为12.6%。全部为虚构示例。',
    supports: '演示银行净收入构成及年化ROE，不能套用制造业毛利率。' });

  function freeze(value) {
    Object.values(value).forEach(child => {
      if (child && typeof child === 'object') freeze(child);
    });
    return Object.freeze(value);
  }

  window.WolfMock = freeze({
    source, asOf, updatedAt: '2026-10-23 18:30:00', timezone: 'Asia/Shanghai',
    calendarNote: '模拟工作日，跳过周末，未扣除法定休市日。', indices, market, fundPools, volumePrice, stocks, themes, documents, theses, events, portfolio, reviews, stockQuery
  });

  // ETF 查询专用的虚构组合、参考基准和档案。沿用原型观察池身份及行情，独立展示缺净值情形。
  if (typeof document !== 'undefined' && document.body?.dataset.sketch === 'stock-query-v1' && window.WolfFundPoolConfig) {
    const config = window.WolfFundPoolConfig;
    const pool = fundPools.find(item => item.id === config.initialScenario);
    const profiles = {
      focus: { scope: '沪深两市大盘股票', established: '2014-04-16', listed: '2014-05-12', fee: .15, custody: .05, equity: 97.2, start: 0, weight: 1 },
      'draft-50': { scope: '沪市代表性大盘股票', established: '2013-09-12', listed: '2013-10-08', fee: .20, custody: .05, equity: 96.7, start: 3, weight: 1.28 },
      'draft-500': { scope: '沪深两市中盘股票', established: '2017-03-08', listed: '2017-03-27', fee: .30, custody: .08, equity: 95.9, start: 7, weight: .68 },
      'draft-1000': { scope: '沪深两市小盘股票', established: '2019-06-18', listed: '2019-07-09', fee: .20, custody: .06, equity: 96.4, start: 10, weight: .45, pendingNav: true }
    };
    const sectors = ['金融', '信息技术', '工业', '消费', '医药', '能源'];
    const securities = [
      ['云衡银行', 0], ['澜山科技', 1], ['星河通信', 1], ['临江消费', 3], ['远川能源', 5],
      ['江岚医药', 4], ['明浦智造', 2], ['辰光电力', 2], ['川宁保险', 0], ['锦原食品', 3],
      ['青汐电子', 1], ['望岳交通', 2], ['南枝生物', 4], ['明川机械', 2], ['云泽材料', 5], ['北岸商贸', 3]
    ];
    const reportDates = [
      ['2025 年报', '2025-12-31', '2026-03-30'],
      ['2026 中报', '2026-06-30', '2026-08-28'],
      ['2026 三季报', '2026-09-30', '2026-10-21']
    ];
    function samplePortfolio(profile, period) {
      const [label, periodEnd, publicDate] = reportDates[period];
      const weights = [7.45, 5.86, 5.12, 4.61, 3.87, 3.52, 3.06, 2.83, 2.48, 2.21];
      const positions = weights.map((base, rank) => {
        const index = (profile.start + period + rank) % securities.length;
        const [name, sector] = securities[index];
        return { name, code: 'D' + String(index + 1).padStart(3, '0'), sector: sectors[sector],
          weight: round(base * profile.weight + .12 * Math.sin(period + rank)) };
      }).sort((a, b) => b.weight - a.weight);
      const equity = round(profile.equity - (2 - period) * .35);
      const otherEquity = equity - positions.reduce((sum, item) => sum + item.weight, 0);
      const sectorMix = [26, 23, 17, 14, 12, 8];
      const industries = sectors.map((name, index) => ({
        name, weight: positions.filter(item => item.sector === name).reduce((sum, item) => sum + item.weight, 0)
          + otherEquity * sectorMix[(index + profile.start) % sectors.length] / 100
      })).sort((a, b) => b.weight - a.weight);
      return { label, periodEnd, publicDate, positions, industries,
        assets: [{ name: '股票', weight: equity }, { name: '债券', weight: 1.2 }, { name: '现金及其他', weight: round(100 - equity - 1.2) }] };
    }
    const funds = pool.funds.map(fund => {
      const member = config.members.find(item => item.id === fund.id);
      const profile = profiles[fund.id];
      const random = seeded(member.demo.seed + 1202);
      let benchmark = 1000;
      const rows = fund.rows.map((row, index) => {
        if (index) benchmark *= row.nav / fund.rows[index - 1].nav * (1.000015 + (random() - .5) * .0014);
        const volume = Math.round(row.turnover / (row.close * (1 + (random() - .5) * .006)));
        return { ...row, nav: profile.pendingNav && row.date === asOf ? null : row.nav, volume, benchmark: round(benchmark, 4) };
      });
      const portfolios = reportDates.map((_, index) => samplePortfolio(profile, index));
      const notices = portfolios.map(report => ({ title: report.label + '投资组合报告', kind: '定期报告',
        publicDate: report.publicDate, dateLabel: '报告期末', date: report.periodEnd,
        excerpt: '报告列示期末资产配置、股票行业分布及前十大重仓证券。', location: '投资组合报告 · 资产组合及股票投资明细' }));
      notices.push({ title: '基金分红公告', kind: '分红公告', publicDate: '2026-10-13', dateLabel: '除息日', date: '2026-10-26',
        excerpt: '每份基金份额拟分配现金 0.03 元。除息日在本次演示行情之后。', location: '收益分配公告 · 分配方案' });
      return { member, profile, rows, portfolios, notices, holderReports: fund.holderReports };
    });
    window.WolfEtfSketch = freeze({ asOf, observations: [asOf, '2026-10-16', '2026-08-27'], funds });
  }
}());

/* 股票研究布局草图：独立命名空间，所有身份、分类、价格和财务均为虚构。
 * 不修改既有 WolfMock，不接入真实名单；此组数据只供 stock-query-sketch.html 使用。 */
(function () {
  'use strict';
  if (typeof document !== 'undefined' && document.body?.dataset.sketch !== 'stock-query-v1') return;
  const asOf = '2026-11-13';
  const round = value => Math.round(value * 100) / 100;
  const dates = [];
  for (const day = new Date('2023-01-02T00:00:00Z'); day.toISOString().slice(0, 10) <= asOf; day.setUTCDate(day.getUTCDate() + 1)) {
    if (day.getUTCDay() !== 0 && day.getUTCDay() !== 6) dates.push(day.toISOString().slice(0, 10));
  }
  const seeds = [
    ['DEMO-101', '云岚电芯', 38.46, 15.6, 286.4, 24.8, 13.7, 181.02],
    ['DEMO-102', '海岫能源', 92.35, 58.2, 2150.6, 216.5, 22.4, 966.52],
    ['DEMO-103', '长风电池', 56.82, 28.4, 1260.8, 89.6, 17.8, 503.37],
    ['DEMO-104', '澄野储能', 24.71, 34.6, 428.2, 31.5, 14.6, 215.75],
    ['DEMO-105', '星渡电芯', 18.63, 25.2, 192.6, 10.8, 9.3, 116.13],
    ['DEMO-106', '远川电池', 31.25, 12.8, 168.3, 13.6, 11.2, 121.43],
    ['DEMO-107', '晴峦新能源', 12.86, 24.6, 136.4, 7.2, 7.8, 92.31],
    ['DEMO-108', '青屿储能', 46.53, 18.4, 362.8, 28.4, 16.1, 176.40]
  ];
  // 八家虚构公司只有同权在外 A 股（亿股），归母利润全归普通股，期末普通股权益和报告金额均为亿元。
  function makeSketchCompany([id, name, price, shares, revenue, profit, roe, ordinaryEquity], index) {
    let seed = 20261116 + index * 719;
    const random = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
    let close = price * .52;
    const bars = dates.map((date, i) => {
      const open = close * (1 + (random() - .5) * .016);
      close = open * (1 + .00055 + Math.sin(i * .037 + index) * .003 + (random() - .5) * .035);
      const volume = Math.round((14000000 + random() * 42000000) * (1 + index * .12));
      return { date, open, close, high: Math.max(open, close) * (1.003 + random() * .018), low: Math.min(open, close) * (.997 - random() * .018), volume };
    });
    const factor = price / bars.at(-1).close;
    bars.forEach(bar => {
      for (const field of ['open', 'close', 'high', 'low']) bar[field] = round(bar[field] * factor);
      bar.amount = Math.round((bar.open + bar.close) / 2 * bar.volume);
    });
    const annual = [2021, 2022, 2023, 2024, 2025].map((year, i) => {
      const scale = [.48, .64, .76, .87, 1][i];
      const rev = round(revenue * scale);
      const net = round(profit * [.34, .53, .68, .83, 1][i]);
      return { period: String(year), publishedAt: `${year + 1}-04-20`, revenue: rev, profit: net, consolidatedProfit: round(net * 1.06),
        recurringProfit: round(net * (.83 + i * .015)), roe: round(roe * (.72 + i * .07)),
        netMargin: round(round(net * 1.06) / rev * 100), grossMargin: round(18.5 + index * .7 + i * .85),
        operatingCashPerShare: round(net / shares * (1.18 + i * .04)), eps: round(net / shares) };
    });
    const interim = [2022, 2023, 2024, 2025, 2026].map((year, i) => {
      const rev = round(revenue * [.28, .35, .41, .48, .57][i]);
      const net = round(profit * [.22, .29, .36, .44, .55][i]);
      return { period: `${year}H1`, publishedAt: `${year}-08-20`, revenue: rev, profit: net, consolidatedProfit: round(net * 1.06),
        recurringProfit: round(net * .89), roe: round(roe * (.32 + i * .045)),
        netMargin: round(round(net * 1.06) / rev * 100), grossMargin: round(19 + index * .7 + i * .9),
        operatingCashPerShare: round(net / shares * 1.28), eps: round(net / shares) };
    });
    // 单季度仅为设计夹具：金额保持与原年度／半年样本加总一致，不改动旧报告。
    // 比例值单独造样本；这里的分配参数不是正式财务计算规则。
    const quarterly = [];
    for (const year of [2021, 2022, 2023, 2024, 2025, 2026]) {
      const full = annual.find(row => row.period === String(year));
      const half = interim.find(row => row.period === `${year}H1`);
      const quarters = Array.from({ length: full ? 4 : 2 }, (_, q) => ({
        year, quarter: q + 1, period: `${year}Q${q + 1}`,
        publishedAt: q === 3 ? full.publishedAt : `${year}-${['04-28', '08-20', '10-28'][q]}`
      }));
      for (const field of ['revenue', 'profit', 'consolidatedProfit', 'recurringProfit', 'operatingCashPerShare', 'eps']) {
        const firstHalf = half ? half[field] : round(full[field] * .46);
        quarters[0][field] = round(firstHalf * .43);
        quarters[1][field] = round(firstHalf - quarters[0][field]);
        if (full) {
          const secondHalf = round(full[field] - firstHalf);
          quarters[2][field] = round(secondHalf * .47);
          quarters[3][field] = round(secondHalf - quarters[2][field]);
        }
      }
      quarters.forEach((row, q) => {
        row.netMargin = round(row.consolidatedProfit / row.revenue * 100);
        row.grossMargin = round(17.8 + index * .7 + (year - 2021) * .85 + q * .45);
        row.roe = round(roe * (.15 + (year - 2021) * .015 + q * .018));
      });
      quarterly.push(...quarters);
    }
    const lastFour = quarterly.slice(-4);
    const ttm = field => round(lastFour.reduce((sum, quarter) => sum + quarter[field], 0));
    // 生成虚构原表的金额。页面只读取这些原值；三维度各自与同期报告总额比较。
    const amounts = parts => parts.map(([label, weight]) => [label, revenue * weight / 100]);
    return { id, name, industry: '电池', sector: '电气设备', currency: 'CNY', price, shares, sharesAsOf: asOf,
      description: ['面向动力与储能场景，研发、生产和销售锂离子电池及电池系统。', '以动力电池和储能系统为核心，业务覆盖电芯、模组与系统集成。', '为乘用车与商用车提供动力电池，同时布局工商业储能。'][index % 3],
      founded: `${2003 + index}-06-18`, listed: `${2010 + index}-09-16`, headquarters: ['江苏 · 苏州', '福建 · 宁德', '广东 · 惠州', '浙江 · 杭州'][index % 4],
      bars, annual, interim, quarterly, report: '2025年报', reportPublishedAt: '2026-04-20',
      business: {
        product: amounts([['动力电池', 63 - index], ['储能电池', 29 + index], ['其他业务', 8]]),
        industry: amounts([['汽车制造', 57 - index], ['电力与储能', 35 + index], ['其他行业', 8]]),
        region: amounts([['中国大陆', 68 - index], ['欧洲', 18 + index], ['其他地区', 14]])
      },
      valuation: { asOf, period: '截至2026中报', periodEnd: '2026-06-30', publishedAt: interim.at(-1).publishedAt,
        ordinaryProfitTTM: ttm('profit'), ordinaryEquity: ordinaryEquity ?? null, revenueTTM: ttm('revenue') }
    };
  }
  const companies = seeds.map(makeSketchCompany);
  // 其他设计页的链接复用原身份和示例，仅转换展示单位，不补造缺项。
  const query = window.WolfMock.stockQuery;
  const linkedCompanies = query.stocks.map(stock => {
    const profile = query.profiles[stock.id];
    const reports = stock.financials.map(row => {
      const interim = row.period.includes('半年');
      return {
        period: row.period.slice(0, 4) + (interim ? 'H1' : ''), publishedAt: row.publishedAt,
        revenue: row.revenue / 1e8, profit: row.profit / 1e8,
        recurringProfit: null, netMargin: null, eps: null, operatingCashPerShare: null,
        roe: interim ? profile.roe : null, grossMargin: interim ? profile.grossMargin : null
      };
    });
    const amounts = rows => rows.map(row => [row.name, row.revenue / 1e8]);
    return {
      id: stock.id, code: stock.code, name: stock.name, sector: stock.sector, industry: stock.sector,
      currency: 'CNY', description: stock.business, founded: profile.founded, listed: profile.listed,
      headquarters: '地区未提供', bars: stock.bars, shares: null,
      annual: reports.filter(row => !row.period.endsWith('H1')), interim: reports.filter(row => row.period.endsWith('H1')),
      interimRoeScope: profile.roeScope, bank: profile.kind === 'bank',
      business: { product: amounts(profile.businesses), industry: [], region: amounts(profile.regions) },
      businessRevenue: profile.businessDenominator / 1e8, businessPeriod: '2026上半年',
      businessNote: profile.businessScope, businessPublishedAt: stock.financials.at(-1).publishedAt,
      valuation: { ...stock.valuation, bps: stock.valuation.bookPerShare, revenueTTM: null },
      missingNote: '未提供同日股本、部分财务指标和同行样本；缺项不补算。'
    };
  });
  // 目录身份与待下载的离线夹具分开。这个示例只提供行情、财务及两期经营分析。
  const demoStock = { id: 'DEMO-109', name: '栖川储能', code: 'DEMO-109' };
  const demoDate = '2026-08-28', demoStart = '2023-08-29';
  const sample = makeSketchCompany([demoStock.id, demoStock.name, 27.5, 8, 120, 9.2, 11.4], seeds.length);
  const downloadDemo = {
    stock: demoStock,
    details: {
      ...demoStock, industry: '储能设备', sector: '电气设备', headquarters: '浙江 · 湖州',
      description: '研发、生产并销售储能系统和电池模组。', founded: '2009-06-18', listed: '2018-09-17',
      bars: sample.bars.filter(bar => bar.date >= demoStart && bar.date <= demoDate),
      annual: sample.annual, interim: sample.interim, quarterly: sample.quarterly
    },
    periods: {
      prices: demoStart + ' 至 ' + demoDate, finance: '2021—2025 年度，2026 年一季报及中报'
    },
    // 金额均为虚构的报告原值，单位亿元，各维度与同一期营业收入分别比较。
    reports: {
      annual: { label: '2025年报', publishedAt: '2026-04-20', revenue: 120,
        product: [['储能系统', 84], ['电池模组', 30], ['其他业务', 6]],
        industry: [['电力储能', 78], ['工商业储能', 42]], region: [['境内', 96], ['境外', 24]] },
      interim: { label: '2026年中报', publishedAt: '2026-08-20', revenue: 68.4,
        product: [['储能系统', 49.2], ['电池模组', 16.8], ['其他业务', 2.4]],
        industry: [['电力储能', 42.4], ['工商业储能', 26]], region: [['境内', 54], ['境外', 14.4]] }
    }
  };
  // 模拟已保存的同行来源列表。[来源名次, 来源值] 和行业中值独立保存在假数据中。
  const peerBatch = {
    source: '虚构行业批次', industryPath: ['示例制造业', '电气设备', '电池'],
    priceDate: asOf, financePeriod: '2025年报', pePeriodEnd: '2026-06-30', comparableOrdinaryProfitTTM: true,
    median: { cap: 727.47, change: 1.01, revenue: 324.60, profit: 26.60, roe: 14.15, pe: 25.47 },
    members: [
      { id: 'DEMO-101', cap: [5,599.98], change: [7,-0.47], revenue: [5,286.40], profit: [5,24.80], roe: [5,13.70], pe: [7,21.79] },
      { id: 'DEMO-102', cap: [1,5374.77], change: [1,4.91], revenue: [1,2150.60], profit: [1,216.50], roe: [1,22.40], pe: [6,22.37] },
      { id: 'DEMO-103', cap: [2,1613.69], change: [5,0.76], revenue: [2,1260.80], profit: [2,89.60], roe: [2,17.80], pe: [8,16.22] },
      { id: 'DEMO-104', cap: [4,854.97], change: [2,2.32], revenue: [3,428.20], profit: [3,31.50], roe: [4,14.60], pe: [5,24.45] },
      { id: 'DEMO-105', cap: [6,469.48], change: [4,1.25], revenue: [6,192.60], profit: [7,10.80], roe: [7,9.30], pe: [2,39.16] },
      { id: 'DEMO-106', cap: [7,400.00], change: [8,-2.47], revenue: [7,168.30], profit: [6,13.60], roe: [6,11.20], pe: [4,26.49] },
      { id: 'DEMO-107', cap: [8,316.36], change: [6,0.23], revenue: [8,136.40], profit: [8,7.20], roe: [8,7.80], pe: [1,39.59] },
      { id: 'DEMO-108', cap: [3,856.15], change: [3,1.97], revenue: [4,362.80], profit: [4,28.40], roe: [3,16.10], pe: [3,27.16] }
    ]
  };
  const data = { asOf, downloadDemo, peerBatch, source: '虚构样本与既有共用示例', classification: '演示分类，不代表任何真实分类体系',
    calendarNote: '模拟工作日，仅跳过周末；不代表真实交易日历。',
    watchlist: [], companies: [...companies, ...linkedCompanies] };
  function freeze(value) {
    Object.values(value).forEach(child => { if (child && typeof child === 'object') freeze(child); });
    return Object.freeze(value);
  }
  window.WolfStockSketch = freeze(data);
}());

/* 数据控制台的离线盘点。日期、身份、来源反馈和次数均为固定的虚构输入。 */
(function () {
  'use strict';
  if (typeof document === 'undefined' || document.body?.dataset.page !== 'data-console') return;
  const day = '2026-12-03';
  const reportEnd = '2026 三季报';
  const start = '2023-12-04';
  const clock = time => day + 'T' + time + ':00+08:00';
  const daily = (first, changes = {}) => ({ first, last: day, gaps: [], ...changes });
  const reports = (first, changes = {}) => ({ first, last: reportEnd, gaps: [], ...changes });

  function stock(code, name, first, savedAt, changes = {}) {
    return { code, name, type: 'stock', savedAt, materials: {
      price: daily(first), finance: reports('2021 一季报'), ...changes
    } };
  }
  function fund(code, name, first, savedAt, changes = {}) {
    return { code, name, type: 'etf', savedAt, materials: {
      price: daily(first), shares: daily(first), nav: daily(first), holdings: reports('2023 年报'), ...changes
    } };
  }
  window.WolfConsoleSketch = {
    day, clockAt: clock('18:40'), storageGB: 18.6, softLimitGB: 150,
    mairui: {
      updateCertificateId: 'demo-a1',
      certificates: [
        { id: 'demo-a1', account: '账号 A', name: '证书 A1', limit: 500, used: 476 },
        { id: 'demo-a2', account: '账号 A', name: '证书 A2', limit: 500, used: 128 },
        { id: 'demo-b1', account: '账号 B', name: '证书 B1', limit: 500, used: 500 }
      ]
    },
    reportPeriodEnds: { [reportEnd]: '2026-09-30' },
    materials: {
      price: { label: '日行情', group: 'market', target: day },
      shares: { label: 'ETF 份额', group: 'market', target: day },
      finance: { label: '股票财报', group: 'finance', target: reportEnd, calls: 6 },
      nav: { label: 'ETF 净值', group: 'nav', target: day },
      holdings: { label: 'ETF 持仓', group: 'holdings', target: reportEnd }
    },
    assets: [
      stock('DEMO-101', '云岚电芯', start, clock('17:42'), {
        price: daily(start, { gaps: ['2026-12-01'] })
      }),
      fund('FUND-301', '岚川宽基ETF', start, clock('17:36'), {
        nav: daily(start, { last: '2026-12-02', gaps: [day] })
      }),
      stock('DEMO-103', '长风电池', start, clock('17:08'), {
        finance: reports('2021 一季报', { last: '2026 中报', gaps: [reportEnd], remainingCalls: 2,
          issue: '麦蕊请求超时，尚有两张表待核对', issueRun: 'opening-finance' })
      }),
      stock('DEMO-102', '海岫能源', '2024-04-12', clock('17:38')),
      fund('FUND-302', '远川红利ETF', start, clock('17:36')),
      stock('DEMO-104', '澄野储能', start, '2026-12-02T17:31:00+08:00', {
        price: daily(start, { last: '2026-12-02', gaps: ['2026-11-30', day] })
      }),
      fund('FUND-303', '临江科技ETF', '2025-05-12', clock('17:36'), {
        shares: daily('2025-05-12', { last: '2026-12-02', gaps: [day], failNext: '份额来源暂未返回 12 月 3 日的数据' }),
        holdings: reports('2025 中报', { last: '2026 中报', gaps: [reportEnd] })
      }),
      stock('DEMO-105', '星渡电芯', '2025-08-18', clock('17:42'), { finance: reports('2025 三季报') }),
      { code: 'DEMO-109', name: '栖川储能', type: 'stock', materials: {} },
      { code: 'FUND-304', name: '明浦制造ETF', type: 'etf', materials: {} }
    ],
    history: [
      { id: 'opening-finance', title: '单只更新 · 长风电池', certificateId: 'demo-a1', at: clock('17:48'), doneAt: clock('17:49'),
        tasks: [{ code: 'DEMO-103', kind: 'finance', status: 'failed', used: 1, note: '麦蕊请求超时，仍有两张表待核对。' }] },
      { id: 'opening-price', title: '单只更新 · 星渡电芯', at: clock('17:41'), doneAt: clock('17:42'),
        tasks: [{ code: 'DEMO-105', kind: 'price', status: 'updated', used: 0, note: '补入 12 月 3 日的日行情。' }] }
    ]
  };
}());
