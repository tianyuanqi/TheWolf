/* 数据控制台 · R6 研报风离线交互设计稿
 * 纯本地虚构示例数据，不联网、不读取真实数据库。
 * 重点演示：
 * 1. R6 高密度克制研报风整体布局（与行情总览、大资金动向、标的查询完全一致）
 * 2. 缓存清单展开覆盖矩阵、缺口明细弹窗、单只/批量预览、证书用量校准浮层
 * 3. 更新记录按股票/ETF代码搜索（含穿透命中批量任务与子项高亮过滤）
 * 4. 更新记录单条两步安全删除、多选批量删除与按状态预设清理（运行中任务保护）
 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const PART_LABELS = {
    price: '日行情',
    capital: '股本变动',
    income: '利润表',
    balance: '资产负债表',
    cashflow: '现金流量表',
    pershareindex: '每股指标',
    dividends: '近年分红',
    business: '经营分析',
    peers: '行业对比',
    shares: '日终份额',
    nav: '单位净值',
    cumulative_nav: '累计净值',
    profile: '基金档案',
    reports: '定期报告',
    notices: '公告索引',
    catalog: '市场目录',
    index_price: '指数日线',
    turnover: '三市成交额'
  };

  const STATUS_META = {
    queued:        { label: '排队中',     tone: 'active', active: true },
    running:       { label: '更新中',     tone: 'active', active: true },
    cancelling:    { label: '取消中',     tone: 'active', active: true },
    succeeded:     { label: '已补入',     tone: 'ok',     active: false },
    no_change:     { label: '无新增',     tone: 'muted',  active: false },
    partial:       { label: '部分完成',   tone: 'warn',   active: false, attention: true },
    failed:        { label: '失败',       tone: 'warn',   active: false, attention: true },
    quota_paused:  { label: '额度暂停',   tone: 'warn',   active: false, attention: true },
    not_published: { label: '尚未发布',   tone: 'muted',  active: false },
    incomplete:    { label: '未完成',     tone: 'warn',   active: false, attention: true },
    cancelled:     { label: '已取消',     tone: 'muted',  active: false },
    unconfirmed:   { label: '结果待确认', tone: 'warn',   active: false, attention: true }
  };

  const isActiveStatus = st => Boolean(STATUS_META[st]?.active);
  const isAttentionStatus = st => Boolean(STATUS_META[st]?.attention);

  function statusBadge(st, extraLabel) {
    const meta = STATUS_META[st] || { label: st, tone: 'muted' };
    return `<span class="dc-status-badge tone-${meta.tone}"><i aria-hidden="true"></i>${esc(extraLabel || meta.label)}</span>`;
  }

  function highlight(text, q) {
    const raw = String(text ?? '');
    if (!q) return esc(raw);
    const idx = raw.toLowerCase().indexOf(q.toLowerCase());
    if (idx < 0) return esc(raw);
    return esc(raw.slice(0, idx)) + `<mark class="dc-hl">${esc(raw.slice(idx, idx + q.length))}</mark>` + esc(raw.slice(idx + q.length));
  }

  // ---------- 1. 模拟数据 ----------
  const CERTIFICATES = [
    { alias: '主证-A', account: 'mairui_main@local', daily_limit: 300, local_used: 158, adjustment: 0, expired: false },
    { alias: '备证-B', account: 'mairui_backup@local', daily_limit: 200, local_used: 0, adjustment: 0, expired: false }
  ];

  const INVENTORY_ITEMS = [
    {
      sid: '688901.SH', code: '688901', kind: 'stock', name: '云岚电芯', pinyin: 'YLDX', cached: true,
      last_saved: '2026-12-30 18:16',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        capital: ['2020-07-22', '2025-11-18'],
        income: ['2023-12-31', '2026-09-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30'],
        dividends: ['2022-05-18', '2026-09-23'],
        business: ['2024-12-31', '2026-06-30'],
        peers: ['2026-12-30', '2026-12-30']
      },
      gaps: []
    },
    {
      sid: '002918.SZ', code: '002918', kind: 'stock', name: '海辰精密', pinyin: 'HCJM', cached: true,
      last_saved: '2026-12-29 17:42',
      coverage: {
        price: ['2024-01-02', '2026-12-29'],
        capital: ['2018-03-15', '2026-12-10'],
        income: ['2023-12-31', '2026-06-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30'],
        dividends: ['2022-05-15', '2025-05-26']
      },
      gaps: [
        { part: 'price', status: 'incomplete', reason: '缺少最新 1 个交易日行情', dates: ['2026-12-30'] },
        { part: 'income', status: 'failed', reason: '麦蕊利润表接口连接超时，可随时重试', dates: ['2026-09-30'] }
      ]
    },
    {
      sid: '601988.SH', code: '601988', kind: 'stock', name: '东海银行', pinyin: 'DHYH', cached: true,
      last_saved: '2026-12-30 18:16',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        capital: ['2011-08-18', '2023-06-12'],
        income: ['2023-12-31', '2026-09-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30'],
        dividends: ['2022-06-08', '2026-10-19']
      },
      gaps: []
    },
    {
      sid: '300882.SZ', code: '300882', kind: 'stock', name: '澄川装备', pinyin: 'CCZB', cached: true,
      last_saved: '2026-12-30 15:40',
      coverage: {
        price: ['2024-01-02', '2026-12-30']
      },
      gaps: [
        { part: 'capital', status: 'quota_paused', reason: '主证-A 当时额度暂停，待补股本变动表', dates: ['2024-01-02 ~ 2026-12-30'] }
      ]
    },
    {
      sid: '603612.SH', code: '603612', kind: 'stock', name: '星澜光学', pinyin: 'XLGX', cached: true,
      last_saved: '2026-12-30 18:16',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        capital: ['2019-11-05', '2025-07-04'],
        income: ['2023-12-31', '2026-09-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30'],
        business: ['2025-12-31', '2026-06-30']
      },
      gaps: []
    },
    {
      sid: '600519.SH', code: '600519', kind: 'stock', name: '黔山老窖', pinyin: 'QSLJ', cached: true,
      last_saved: '2026-12-30 18:16',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        capital: ['2015-07-17', '2025-06-20'],
        income: ['2023-12-31', '2026-09-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30'],
        dividends: ['2022-06-30', '2026-12-18'],
        business: ['2024-12-31', '2026-06-30'],
        peers: ['2026-12-30', '2026-12-30']
      },
      gaps: []
    },
    {
      sid: '000858.SZ', code: '000858', kind: 'stock', name: '宜宾醇酿', pinyin: 'YBCN', cached: true,
      last_saved: '2026-12-26 17:10',
      coverage: {
        price: ['2024-01-02', '2026-12-26'],
        capital: ['2018-04-12', '2024-06-15']
      },
      gaps: [
        { part: 'price', status: 'incomplete', reason: '缺少近 2 个交易日行情', dates: ['2026-12-29', '2026-12-30'] }
      ]
    },
    {
      sid: '300750.SZ', code: '300750', kind: 'stock', name: '宁海新能', pinyin: 'NHXN', cached: true,
      last_saved: '2026-12-30 18:16',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        capital: ['2018-06-11', '2026-05-14'],
        income: ['2023-12-31', '2026-09-30'],
        balance: ['2023-12-31', '2026-09-30'],
        cashflow: ['2023-12-31', '2026-09-30'],
        pershareindex: ['2023-12-31', '2026-09-30']
      },
      gaps: []
    },
    {
      sid: '510300.SH', code: '510300', kind: 'etf', name: '华泰柏瑞沪深300ETF', pinyin: 'HTBRHS300', cached: true,
      last_saved: '2026-12-30 19:22',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        shares: ['2024-01-02', '2026-12-30'],
        nav: ['2024-01-02', '2026-12-30'],
        cumulative_nav: ['2024-01-02', '2026-12-30'],
        profile: ['2026-12-30', '2026-12-30'],
        reports: ['2024-06-30', '2026-09-30']
      },
      gaps: []
    },
    {
      sid: '510050.SH', code: '510050', kind: 'etf', name: '华夏上证50ETF', pinyin: 'HXSZ50', cached: true,
      last_saved: '2026-12-30 19:22',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        shares: ['2024-01-02', '2026-12-30'],
        nav: ['2024-01-02', '2026-12-30'],
        cumulative_nav: ['2024-01-02', '2026-12-30'],
        profile: ['2026-12-30', '2026-12-30'],
        reports: ['2024-06-30', '2026-09-30']
      },
      gaps: []
    },
    {
      sid: '510500.SH', code: '510500', kind: 'etf', name: '南方中证500ETF', pinyin: 'NFZZ500', cached: true,
      last_saved: '2026-12-30 19:05',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        shares: ['2024-01-02', '2026-12-30'],
        nav: ['2024-01-02', '2026-12-29'],
        cumulative_nav: ['2024-01-02', '2026-12-29'],
        profile: ['2026-12-30', '2026-12-30']
      },
      gaps: [
        { part: 'nav', status: 'not_published', reason: '2026-12-30 单位净值盘后尚未发布', dates: ['2026-12-30'] }
      ]
    },
    {
      sid: '512100.SH', code: '512100', kind: 'etf', name: '南方中证1000ETF', pinyin: 'NFZZ1000', cached: true,
      last_saved: '2026-12-30 19:22',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        shares: ['2024-01-02', '2026-12-30'],
        nav: ['2024-01-02', '2026-12-30'],
        cumulative_nav: ['2024-01-02', '2026-12-30'],
        profile: ['2026-12-30', '2026-12-30']
      },
      gaps: []
    },
    {
      sid: '510310.SH', code: '510310', kind: 'etf', name: '易方达沪深300ETF', pinyin: 'YFDHS300', cached: true,
      last_saved: '2026-12-30 19:18',
      coverage: {
        price: ['2024-01-02', '2026-12-30'],
        shares: ['2024-01-02', '2026-12-30'],
        nav: ['2024-01-02', '2026-12-30'],
        cumulative_nav: ['2024-01-02', '2026-12-30'],
        profile: ['2026-12-30', '2026-12-30']
      },
      gaps: [
        { part: 'nav', status: 'incomplete', reason: '麦蕊上游漏数 3 日，管理人官网补缺暂未接入', dates: ['2026-09-14', '2026-09-15', '2026-09-16'] }
      ]
    },
    // 仅有目录示例（代表全市场目录中尚未下载的标的）
    { sid: '002965.SZ', code: '002965', kind: 'stock', name: '栖川储能', pinyin: 'QCCN', cached: false, last_saved: null, coverage: {}, gaps: [] },
    { sid: '688041.SH', code: '688041', kind: 'stock', name: '瀚海算力', pinyin: 'HHSL', cached: false, last_saved: null, coverage: {}, gaps: [] },
    { sid: '588000.SH', code: '588000', kind: 'etf', name: '华夏科创50ETF', pinyin: 'HXKC50', cached: false, last_saved: null, coverage: {}, gaps: [] },
    { sid: '159915.SZ', code: '159915', kind: 'etf', name: '易方达创业板ETF', pinyin: 'YFDCYB', cached: false, last_saved: null, coverage: {}, gaps: [] }
  ];

  const EXTRA_CATALOG_ONLY_COUNT = 5338; // 示例汇总展示全市场目录规模

  const SEC_MAP = new Map(INVENTORY_ITEMS.map(item => [item.sid, item]));

  let nextJobId = 119;
  const RECORDS = [
    {
      job_id: 118,
      title: '批量日常更新 · 11 只标的',
      target: 'batch',
      status: 'partial',
      completed: 11,
      total: 13,
      estimated_requests: 10,
      sent_requests: 9,
      cert_alias: '主证-A',
      reason: '002918.SZ 利润表连接超时；510500.SH 单位净值尚未发布',
      retryable: true,
      created_at: '2026-12-31 14:22',
      duration: '18s',
      details: [
        { id: 1181, target: '688901.SH', name: '云岚电芯', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入 1 个交易日', sent: 1, cert: '主证-A' },
        { id: 1182, target: '002918.SZ', name: '海辰精密', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'failed', reason: '麦蕊接口连接超时（已保留其余已完成项，可重试）', sent: 1, cert: '主证-A' },
        { id: 1183, target: '002918.SZ', name: '海辰精密', part: 'income', source: '麦蕊利润表', range: '2026-09-30', status: 'failed', reason: '读取响应超时，未写入半成品', sent: 1, cert: '主证-A' },
        { id: 1184, target: '601988.SH', name: '东海银行', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入 1 个交易日', sent: 1, cert: '主证-A' },
        { id: 1185, target: '600519.SH', name: '黔山老窖', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入 1 个交易日', sent: 1, cert: '主证-A' },
        { id: 1186, target: '300750.SZ', name: '宁海新能', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入 1 个交易日', sent: 1, cert: '主证-A' },
        { id: 1187, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入单位与累计净值', sent: 1, cert: '主证-A' },
        { id: 1188, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入日终总份额', sent: 0, cert: '—' },
        { id: 1189, target: '510050.SH', name: '华夏上证50ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30 ~ 2026-12-30', status: 'succeeded', reason: '已补入单位与累计净值', sent: 1, cert: '主证-A' },
        { id: 1190, target: '510500.SH', name: '南方中证500ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30 ~ 2026-12-30', status: 'not_published', reason: '2026-12-30 单位净值盘后尚未发布', sent: 1, cert: '主证-A' },
        { id: 1191, target: '512100.SH', name: '南方中证1000ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入日终总份额', sent: 0, cert: '—' },
        { id: 1192, target: '603612.SH', name: '星澜光学', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'no_change', reason: '本地已覆盖至最新交易日', sent: 0, cert: '—' },
        { id: 1193, target: '510310.SH', name: '易方达沪深300ETF', part: 'price', source: '上交所日线', range: '2026-12-30', status: 'succeeded', reason: '已补入场内日行情', sent: 0, cert: '—' }
      ]
    },
    {
      job_id: 117,
      title: '单只更新 · 海辰精密',
      target: '002918.SZ',
      status: 'failed',
      completed: 0,
      total: 2,
      estimated_requests: 2,
      sent_requests: 2,
      cert_alias: '主证-A',
      reason: '麦蕊接口连接超时（远程主机关闭连接），手动重试将绕过失败缓存',
      retryable: true,
      created_at: '2026-12-31 11:08',
      duration: '11s',
      details: [
        { id: 1171, target: '002918.SZ', name: '海辰精密', part: 'price', source: '麦蕊日线', range: '2026-12-30 ~ 2026-12-30', status: 'failed', reason: 'TLS 握手超时，可立即重试', sent: 1, cert: '主证-A' },
        { id: 1172, target: '002918.SZ', name: '海辰精密', part: 'income', source: '麦蕊利润表', range: '2026-09-30', status: 'failed', reason: '远程主机关闭连接，可立即重试', sent: 1, cert: '主证-A' }
      ]
    },
    {
      job_id: 116,
      title: '单只更新 · 南方中证500ETF',
      target: '510500.SH',
      status: 'not_published',
      completed: 0,
      total: 1,
      estimated_requests: 1,
      sent_requests: 1,
      cert_alias: '主证-A',
      reason: '2026-12-30 单位净值盘后尚未发布（约 18:30 后陆续更新）',
      retryable: true,
      created_at: '2026-12-30 16:45',
      duration: '2s',
      details: [
        { id: 1161, target: '510500.SH', name: '南方中证500ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30 ~ 2026-12-30', status: 'not_published', reason: '来源暂无所请求区间的数据', sent: 1, cert: '主证-A' }
      ]
    },
    {
      job_id: 115,
      title: '观察池更新 · 国家队核心宽基 (4 只)',
      target: 'pool:国家队核心宽基',
      status: 'succeeded',
      completed: 8,
      total: 8,
      estimated_requests: 4,
      sent_requests: 4,
      cert_alias: '主证-A',
      reason: '4 只宽基 ETF 日行情、份额与净值均已补齐',
      retryable: false,
      created_at: '2026-12-30 19:22',
      duration: '9s',
      details: [
        { id: 1151, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' },
        { id: 1152, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1153, target: '510050.SH', name: '华夏上证50ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' },
        { id: 1154, target: '510050.SH', name: '华夏上证50ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1155, target: '510500.SH', name: '南方中证500ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' },
        { id: 1156, target: '510500.SH', name: '南方中证500ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-29', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1157, target: '512100.SH', name: '南方中证1000ETF', part: 'shares', source: '上交所份额', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' },
        { id: 1158, target: '512100.SH', name: '南方中证1000ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' }
      ]
    },
    {
      job_id: 114,
      title: '历史补缺 · 澄川装备',
      target: '300882.SZ',
      status: 'quota_paused',
      completed: 1,
      total: 2,
      estimated_requests: 2,
      sent_requests: 1,
      cert_alias: '主证-A',
      reason: '主证-A 额度暂停，剩余 1 项股本变动表待续办',
      retryable: true,
      created_at: '2026-12-30 15:40',
      duration: '5s',
      details: [
        { id: 1141, target: '300882.SZ', name: '澄川装备', part: 'price', source: '麦蕊日线', range: '2024-01-02 ~ 2026-12-30', status: 'succeeded', reason: '已补入 726 个交易日', sent: 1, cert: '主证-A' },
        { id: 1142, target: '300882.SZ', name: '澄川装备', part: 'capital', source: '麦蕊股本变动', range: '2024-01-02 ~ 2026-12-30', status: 'quota_paused', reason: '当前证书额度不足，可点重试自动切至备证-B', sent: 0, cert: '主证-A' }
      ]
    },
    {
      job_id: 113,
      title: '行情总览 · 指数 / 三市 / 绑定池',
      target: 'overview',
      status: 'succeeded',
      completed: 7,
      total: 7,
      estimated_requests: 4,
      sent_requests: 4,
      cert_alias: '主证-A',
      reason: '四大指数日 K、沪深北三市成交额与绑定池日值均已更新',
      retryable: false,
      created_at: '2026-12-30 18:05',
      duration: '8s',
      details: [
        { id: 1131, target: '000001.SH', name: '上证指数', part: 'index_price', source: '麦蕊指数', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1132, target: '399001.SZ', name: '深证成指', part: 'index_price', source: '麦蕊指数', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1133, target: '399006.SZ', name: '创业板指', part: 'index_price', source: '麦蕊指数', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1134, target: '000688.SH', name: '科创50', part: 'index_price', source: '麦蕊指数', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 1, cert: '主证-A' },
        { id: 1135, target: 'SH/SZ/BJ', name: '沪深北三市成交额', part: 'turnover', source: '三所日报', range: '2026-12-30', status: 'succeeded', reason: '三市齐全', sent: 0, cert: '—' },
        { id: 1136, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'price', source: '上交所日线', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' },
        { id: 1137, target: '510050.SH', name: '华夏上证50ETF', part: 'price', source: '上交所日线', range: '2026-12-30', status: 'succeeded', reason: '已补入', sent: 0, cert: '—' }
      ]
    },
    {
      job_id: 112,
      title: '单只更新 · 云岚电芯',
      target: '688901.SH',
      status: 'no_change',
      completed: 2,
      total: 2,
      estimated_requests: 0,
      sent_requests: 0,
      cert_alias: null,
      reason: '本地已覆盖至最新交易日，复用缓存（计 0 次额度）',
      retryable: false,
      created_at: '2026-12-30 18:30',
      duration: '1s',
      details: [
        { id: 1121, target: '688901.SH', name: '云岚电芯', part: 'price', source: '麦蕊日线', range: '2026-12-30', status: 'no_change', reason: '本地已齐备', sent: 0, cert: '—' },
        { id: 1122, target: '688901.SH', name: '云岚电芯', part: 'capital', source: '麦蕊股本变动', range: '2026-12-30', status: 'no_change', reason: '本地已齐备', sent: 0, cert: '—' }
      ]
    },
    {
      job_id: 111,
      title: '单只下载 · 海辰精密（含财务）',
      target: '002918.SZ',
      status: 'cancelled',
      completed: 2,
      total: 5,
      estimated_requests: 5,
      sent_requests: 2,
      cert_alias: '主证-A',
      reason: '用户手动取消（已保存前 2 项并保留断点，可随时重试续办）',
      retryable: true,
      created_at: '2026-12-29 17:42',
      duration: '6s',
      details: [
        { id: 1111, target: '002918.SZ', name: '海辰精密', part: 'price', source: '麦蕊日线', range: '2024-01-02 ~ 2026-12-29', status: 'succeeded', reason: '已补入 725 个交易日', sent: 1, cert: '主证-A' },
        { id: 1112, target: '002918.SZ', name: '海辰精密', part: 'capital', source: '麦蕊股本变动', range: '2024-01-02 ~ 2026-12-29', status: 'succeeded', reason: '已补入 12 条股本变动', sent: 1, cert: '主证-A' },
        { id: 1113, target: '002918.SZ', name: '海辰精密', part: 'balance', source: '麦蕊资产负债表', range: '2024-03-31 ~ 2026-09-30', status: 'cancelled', reason: '用户手动取消，未发起请求', sent: 0, cert: '—' }
      ]
    },
    {
      job_id: 110,
      title: '定期报告加载 · 华泰柏瑞沪深300ETF',
      target: '510300.SH',
      status: 'succeeded',
      completed: 3,
      total: 3,
      estimated_requests: 0,
      sent_requests: 0,
      cert_alias: null,
      reason: '完成上交所公告检索与 2026 中报/三季报 PDF 解析',
      retryable: false,
      created_at: '2026-12-28 21:14',
      duration: '14s',
      details: [
        { id: 1101, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'notices', source: '上交所公告', range: '2024-01-01 ~ 2026-12-28', status: 'succeeded', reason: '入库 48 条正式公告索引', sent: 0, cert: '—' },
        { id: 1102, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'reports', source: '定期报告 PDF', range: '2026-06-30 中报', status: 'succeeded', reason: '提取前十大重仓与机构占比', sent: 0, cert: '—' },
        { id: 1103, target: '510300.SH', name: '华泰柏瑞沪深300ETF', part: 'reports', source: '定期报告 PDF', range: '2026-09-30 三季报', status: 'succeeded', reason: '提取前十大重仓与资产配置', sent: 0, cert: '—' }
      ]
    },
    {
      job_id: 109,
      title: '沪深全市场目录同步',
      target: 'catalog',
      status: 'succeeded',
      completed: 2,
      total: 2,
      estimated_requests: 2,
      sent_requests: 2,
      cert_alias: '主证-A',
      reason: '同步 A 股 5,355 只、ETF 1,012 只',
      retryable: false,
      created_at: '2026-12-28 09:12',
      duration: '3s',
      details: [
        { id: 1091, target: 'stock', name: '沪深普通 A 股目录', part: 'catalog', source: '麦蕊目录', range: '全市场', status: 'succeeded', reason: '新增 4 只新股', sent: 1, cert: '主证-A' },
        { id: 1092, target: 'etf', name: '沪深全市场 ETF 目录', part: 'catalog', source: '麦蕊目录', range: '全市场', status: 'succeeded', reason: '新增 2 只 ETF', sent: 1, cert: '主证-A' }
      ]
    },
    {
      job_id: 108,
      title: '历史补缺 · 易方达沪深300ETF',
      target: '510310.SH',
      status: 'partial',
      completed: 3,
      total: 4,
      estimated_requests: 1,
      sent_requests: 1,
      cert_alias: '主证-A',
      reason: '麦蕊上游漏数 3 日净值，其余行情/份额/档案已齐备',
      retryable: true,
      created_at: '2026-12-27 20:05',
      duration: '7s',
      details: [
        { id: 1081, target: '510310.SH', name: '易方达沪深300ETF', part: 'price', source: '上交所日线', range: '2024-01-02 ~ 2026-12-27', status: 'succeeded', reason: '覆盖完整', sent: 0, cert: '—' },
        { id: 1082, target: '510310.SH', name: '易方达沪深300ETF', part: 'shares', source: '上交所份额', range: '2024-01-02 ~ 2026-12-27', status: 'succeeded', reason: '覆盖完整', sent: 0, cert: '—' },
        { id: 1083, target: '510310.SH', name: '易方达沪深300ETF', part: 'profile', source: '麦蕊档案', range: '2026-12-27', status: 'succeeded', reason: '已入库', sent: 1, cert: '主证-A' },
        { id: 1084, target: '510310.SH', name: '易方达沪深300ETF', part: 'nav', source: '麦蕊净值', range: '2026-09-14 ~ 2026-09-16', status: 'incomplete', reason: '麦蕊上游漏数 3 日；管理人官网补缺暂未接入', sent: 0, cert: '—' }
      ]
    }
  ];

  // ---------- 2. 页面状态 ----------
  const state = {
    years: 3,
    tab: 'inventory', // 'inventory' | 'records'
    invKind: 'cached', // 'cached' | 'stock' | 'etf' | 'catalog'
    invPendingOnly: false,
    invQuery: '',
    invExpandedSid: null,

    recQuery: '',
    recStatus: 'all', // 'all' | 'active' | 'attention' | 'succeeded' | 'no_change' | 'not_published' | 'cancelled'
    recExpandedIds: new Set(),
    recChildFilter: new Map(), // job_id -> 'all' | 'attention' | 'hit'
    recSelectedIds: new Set(),
    recConfirmDeleteId: null,

    activeJobId: null,
    pillJobId: 118, // 初始演示原位胶囊（可关闭，也可启动实时模拟任务）
    planContext: null,
    pendingDeleteIds: []
  };

  let simTimer = null;
  let toastTimer = null;

  function toast(msg) {
    const el = $('dc-toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
  }

  // ---------- 3. R6 统一四页侧栏与深浅主题 ----------
  function initNav() {
    const pages = [
      ['overview', '行情总览', 'M3 14l5-5 4 3 6-8M15 4h3v3', '../market/overview.html'],
      ['fund-flows', '大资金动向', 'M4 5v14h16M8 15V9m5 6V5m5 10v-4', '../market/fund-flows.html'],
      ['stock-query', '标的查询', 'M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0', '../market/stock-query.html']
    ];
    const icon = path => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
    $('site-nav').innerHTML = `
      <a class="brand" href="../market/overview.html" aria-label="TheWolf 行情总览">
        <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6z"/><path d="M8 13l8 10 8-10M16 23v5"/></svg>
        <span>THE WOLF<small>个人研究工作台</small></span>
      </a>
      <p class="nav-group">市场研究</p>
      <nav aria-label="市场研究">${pages.map(([, name, path, href]) =>
        `<a href="${href}">${icon(path)}<span>${name}</span></a>`).join('')}</nav>
      <nav class="console-nav" aria-label="工作台">
        <a href="data-console.html" aria-current="page">${icon('M3 4h18v16H3zM3 9h18M9 9v11')}<span>数据控制台</span><i aria-hidden="true"></i></a>
      </nav>
      <div class="nav-bottom"><span class="status-dot" aria-hidden="true"></span>R6 正式设计稿<span class="nav-version">01</span></div>`;

    const navToggle = $('nav-toggle');
    navToggle.addEventListener('click', () => {
      const open = document.body.classList.toggle('nav-open');
      navToggle.setAttribute('aria-expanded', String(open));
    });
    $('nav-backdrop').addEventListener('click', () => {
      document.body.classList.remove('nav-open');
      navToggle.setAttribute('aria-expanded', 'false');
    });

    function applyTheme(theme, push) {
      const dark = theme === 'dark';
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
      $('theme-toggle').setAttribute('aria-pressed', String(dark));
      $('theme-toggle').textContent = dark ? '浅色模式' : '深色模式';
      document.querySelectorAll('#site-nav a[href]').forEach(link => {
        const href = link.getAttribute('href');
        if (!href || href.startsWith('#')) return;
        try {
          const url = new URL(href, location.href);
          if (url.pathname.endsWith('.html')) {
            if (dark) url.searchParams.set('theme', 'dark'); else url.searchParams.delete('theme');
            link.href = url.href;
          }
        } catch { /* ignore */ }
      });
      if (push) {
        try {
          const u = new URL(location.href);
          if (dark) u.searchParams.set('theme', 'dark'); else u.searchParams.delete('theme');
          history.replaceState(null, '', u.href);
        } catch { /* ignore */ }
      }
    }
    $('theme-toggle').addEventListener('click', () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true));
    applyTheme(new URLSearchParams(location.search).get('theme'), false);
  }

  // ---------- 4. 额度计算与渲染 ----------
  function certStats(c) {
    const effectiveUsed = Math.max(0, c.local_used + c.adjustment);
    const remaining = Math.max(0, c.daily_limit - effectiveUsed);
    const pct = c.daily_limit > 0 ? Math.min(100, Math.round(effectiveUsed / c.daily_limit * 100)) : 0;
    return { effectiveUsed, remaining, pct };
  }

  function renderQuota() {
    let activeAssigned = false;
    let totalLimit = 0;
    let totalRem = 0;
    const rows = CERTIFICATES.map(c => {
      const { effectiveUsed, remaining, pct } = certStats(c);
      totalLimit += c.daily_limit;
      totalRem += remaining;
      let stLabel = '备用';
      let stTone = 'muted';
      if (c.expired) { stLabel = '已到期'; stTone = 'muted'; }
      else if (remaining === 0) { stLabel = '额度用尽'; stTone = 'warn'; }
      else if (!activeAssigned) { stLabel = '当前'; stTone = 'ok'; activeAssigned = true; }
      const nearFull = pct >= 85 || remaining === 0;
      return `<tr>
        <td class="text-left">
          <div class="dc-cert-name">
            <strong>${esc(c.alias)}</strong>
            <small>${esc(c.account)}</small>
          </div>
        </td>
        <td class="text-left"><span class="dc-status-badge tone-${stTone}"><i aria-hidden="true"></i>${stLabel}</span></td>
        <td>
          <div class="dc-quota-usage-cell">
            <span class="dc-quota-usage-nums numeric"><strong>${effectiveUsed}</strong> / ${c.daily_limit}${c.adjustment !== 0 ? `<span class="dc-offset-tag" title="含手动校准偏移">偏${c.adjustment > 0 ? '+' : ''}${c.adjustment}</span>` : ''}</span>
            <div class="dc-quota-mini-bar ${nearFull ? 'is-warn' : ''}" aria-hidden="true"><i style="width:${pct}%"></i></div>
          </div>
        </td>
        <td class="numeric"><span class="dc-quota-rem ${remaining === 0 ? 'is-zero' : ''}">${remaining}</span></td>
        <td>
          <details class="tool-popover dc-cal-popover">
            <summary>校准</summary>
            <form class="tool-popover-panel" data-cal-form="${esc(c.alias)}">
              <div class="popover-head">
                <span>校准 ${esc(c.alias)} 今日已用</span>
                <button type="button" data-close-popover>收起</button>
              </div>
              <div class="dc-cal-kv numeric">
                <div>本机实发次数<strong>${c.local_used} 次</strong></div>
                <div>当前校准偏移<strong>${c.adjustment >= 0 ? '+' : ''}${c.adjustment} 次</strong></div>
              </div>
              <p class="popover-hint">若同证书在账外被其他程序调用，可填写服务商后台显示的实际已用次数，仅修正偏移。</p>
              <div class="dc-cal-input-row">
                <input type="number" name="actual_used" min="0" max="99999" required value="${effectiveUsed}" aria-label="${esc(c.alias)}实际已用次数">
                <span class="dc-meta">次</span>
              </div>
              <div class="popover-actions">
                <button type="button" class="outline-button" data-cal-reset="${esc(c.alias)}">清零偏移</button>
                <button type="submit" class="dc-primary-btn">保存校准</button>
              </div>
            </form>
          </details>
        </td>
      </tr>`;
    }).join('');
    $('cert-tbody').innerHTML = rows;
    $('quota-total-summary').innerHTML = `今日预计总余量 <strong>${totalRem}</strong> / ${totalLimit} 次`;
  }

  // ---------- 5. 缓存概况与清单 ----------
  function renderOverviewKpis() {
    const cached = INVENTORY_ITEMS.filter(x => x.cached);
    const stocks = cached.filter(x => x.kind === 'stock').length;
    const etfs = cached.filter(x => x.kind === 'etf').length;
    const pending = cached.filter(x => x.gaps.length > 0).length;
    const catalogOnly = INVENTORY_ITEMS.filter(x => !x.cached).length + EXTRA_CATALOG_ONLY_COUNT;

    $('kpi-stocks').textContent = stocks;
    $('kpi-etfs').textContent = etfs;
    $('kpi-pending').textContent = pending;
    $('kpi-pending').classList.toggle('is-warn', pending > 0);
    $('kpi-catalog').textContent = catalogOnly.toLocaleString('zh-CN');
    $('tab-inventory-count').textContent = cached.length;
    $('inv-pending-badge').textContent = pending;

    document.querySelectorAll('#cache-kpis .dc-kpi-cell').forEach(btn => {
      const f = btn.dataset.quickFilter;
      const active = state.tab === 'inventory' && (
        (f === 'pending' && state.invPendingOnly && state.invKind !== 'catalog') ||
        (f !== 'pending' && !state.invPendingOnly && state.invKind === f)
      );
      btn.classList.toggle('is-active', active);
    });
  }

  function compactCoverageChips(item) {
    const keys = Object.keys(item.coverage);
    if (!keys.length) return '<span class="dc-meta">尚未下载资料</span>';
    const gapParts = new Set(item.gaps.map(g => g.part));
    const chips = [];
    if (item.kind === 'stock') {
      if (item.coverage.price) chips.push({ label: '行情', warn: gapParts.has('price') });
      if (item.coverage.capital) chips.push({ label: '股本', warn: gapParts.has('capital') });
      else if (gapParts.has('capital')) chips.push({ label: '股本(缺)', warn: true });
      const finCount = ['income', 'balance', 'cashflow', 'pershareindex'].filter(k => item.coverage[k]).length;
      if (finCount) {
        const finWarn = ['income', 'balance', 'cashflow', 'pershareindex'].some(k => gapParts.has(k));
        chips.push({ label: `财报${finCount}表`, warn: finWarn });
      }
      if (item.coverage.dividends) chips.push({ label: '分红', warn: gapParts.has('dividends') });
      if (item.coverage.business) chips.push({ label: '经营', warn: false });
      if (item.coverage.peers) chips.push({ label: '同行', warn: false });
    } else {
      if (item.coverage.price) chips.push({ label: '行情', warn: gapParts.has('price') });
      if (item.coverage.shares) chips.push({ label: '份额', warn: gapParts.has('shares') });
      if (item.coverage.nav) chips.push({ label: '净值', warn: gapParts.has('nav') });
      if (item.coverage.profile) chips.push({ label: '档案', warn: false });
      if (item.coverage.reports) chips.push({ label: '定期报告', warn: false });
    }
    return `<div class="dc-parts-chips">${chips.map(c =>
      `<span class="dc-part-chip ${c.warn ? 'is-warn' : ''}">${esc(c.label)}</span>`).join('')}</div>`;
  }

  function renderExpandedCoverage(item) {
    const entries = Object.entries(item.coverage);
    const gapByPart = new Map(item.gaps.map(g => [g.part, g]));
    if (!entries.length) {
      return `<div class="dc-expand-box">
        <div class="dc-expand-head">
          <span><strong>${esc(item.name)} (${esc(item.sid)})</strong> 仅有全市场目录索引，尚未下载任何行情或财报。</span>
          <button type="button" class="dc-op-btn is-primary" data-inv-update="${esc(item.sid)}">一键下载数据</button>
        </div>
      </div>`;
    }
    const allParts = new Set([...entries.map(([k]) => k), ...item.gaps.map(g => g.part)]);
    const cards = [...allParts].map(part => {
      const span = item.coverage[part];
      const gap = gapByPart.get(part);
      return `<div class="dc-cov-item ${gap ? 'is-warn' : ''}">
        <div class="dc-cov-top">
          <strong>${esc(PART_LABELS[part] || part)}</strong>
          ${gap ? statusBadge(gap.status) : '<span class="dc-meta">完整</span>'}
        </div>
        <div class="dc-cov-range numeric">${span ? `${esc(span[0])} — ${esc(span[1])}` : '尚未入库'}</div>
        <div class="dc-cov-note">${gap ? `${esc(gap.reason)}${gap.dates.length ? `（${esc(gap.dates.join('、'))}）` : ''}` : `已覆盖近 ${state.years} 年适用区间`}</div>
      </div>`;
    }).join('');
    return `<div class="dc-expand-box">
      <div class="dc-expand-head">
        <span><strong>${esc(item.name)} (${esc(item.sid)})</strong> · 共 ${entries.length} 类资料入库 · 最近更新 ${esc(item.last_saved || '—')}</span>
        <div class="dc-row-ops">
          <button type="button" class="dc-text-btn" data-jump-record="${esc(item.sid)}">查看该标的更新记录 →</button>
          <a class="dc-text-btn" href="../market/stock-query.html?sid=${encodeURIComponent(item.sid)}">前往标的查询 ↗</a>
        </div>
      </div>
      <div class="dc-coverage-grid">${cards}</div>
    </div>`;
  }

  function renderInventory() {
    const q = state.invQuery.trim().toLowerCase();
    const isCatalogView = state.invKind === 'catalog';
    $('inv-pending-toggle').disabled = isCatalogView;
    $('inv-pending-toggle').setAttribute('aria-pressed', String(!isCatalogView && state.invPendingOnly));
    $('inv-search-clear').hidden = !state.invQuery;

    document.querySelectorAll('#inv-kind-seg button').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.invKind === state.invKind));
    });

    const filtered = INVENTORY_ITEMS.filter(item => {
      if (isCatalogView) { if (item.cached) return false; }
      else {
        if (!item.cached) return false;
        if (state.invKind === 'stock' && item.kind !== 'stock') return false;
        if (state.invKind === 'etf' && item.kind !== 'etf') return false;
        if (state.invPendingOnly && item.gaps.length === 0) return false;
      }
      if (!q) return true;
      return `${item.sid} ${item.code} ${item.name} ${item.pinyin}`.toLowerCase().includes(q);
    });

    const busy = state.activeJobId !== null;
    $('inv-tbody').innerHTML = filtered.map(item => {
      const open = state.invExpandedSid === item.sid;
      const priceSpan = item.coverage.price;
      const statusHtml = !item.cached
        ? '<span class="dc-status-badge tone-muted"><i aria-hidden="true"></i>仅有目录</span>'
        : item.gaps.length
          ? `<button type="button" class="dc-status-badge tone-warn" data-open-gaps="${esc(item.sid)}" aria-haspopup="dialog"><i aria-hidden="true"></i>待补 ${item.gaps.length} 项 ›</button>`
          : '<span class="dc-status-badge tone-ok"><i aria-hidden="true"></i>已齐备</span>';

      return `<tr class="dc-main-row ${open ? 'is-expanded' : ''}" data-inv-row="${esc(item.sid)}">
        <td class="text-left">
          <button type="button" class="dc-sec-btn" data-inv-expand="${esc(item.sid)}" aria-expanded="${open}">
            <span class="dc-caret" aria-hidden="true">▸</span>
            <span class="dc-sec-main">
              <span class="dc-sec-top">
                <strong>${highlight(item.name, state.invQuery.trim())}</strong>
                <span class="dc-kind-tag ${item.kind === 'etf' ? 'is-etf' : ''}">${item.kind === 'etf' ? 'ETF' : '个股'}</span>
              </span>
              <span class="dc-sec-code numeric">${highlight(item.sid, state.invQuery.trim())}</span>
            </span>
          </button>
        </td>
        <td class="text-left numeric">${priceSpan ? `${esc(priceSpan[0])} — ${esc(priceSpan[1])}` : '<span class="dc-meta">—</span>'}</td>
        <td class="text-left">${compactCoverageChips(item)}</td>
        <td class="text-left numeric">${item.last_saved ? esc(item.last_saved) : '<span class="dc-meta">—</span>'}</td>
        <td class="text-left">${statusHtml}</td>
        <td>
          <div class="dc-row-ops">
            <button type="button" class="dc-op-btn ${item.cached ? '' : 'is-primary'}" data-inv-update="${esc(item.sid)}" ${busy ? 'disabled' : ''}>${item.cached ? '更新' : '下载'}</button>
            <button type="button" class="dc-op-btn" data-inv-preview="${esc(item.sid)}" ${busy ? 'disabled' : ''}>补缺</button>
            ${item.cached ? `<button type="button" class="dc-op-btn is-ghost" data-jump-record="${esc(item.sid)}" title="在更新记录中按代码 ${esc(item.sid)} 检索">记录</button>` : ''}
          </div>
        </td>
      </tr>${open ? `<tr class="dc-expand-row"><td colspan="6">${renderExpandedCoverage(item)}</td></tr>` : ''}`;
    }).join('');

    $('inv-empty').hidden = filtered.length > 0;
    const totalInBucket = isCatalogView
      ? INVENTORY_ITEMS.filter(x => !x.cached).length + EXTRA_CATALOG_ONLY_COUNT
      : INVENTORY_ITEMS.filter(x => x.cached).length;
    $('inv-foot-count').textContent = isCatalogView
      ? `示例展示 ${filtered.length} 只（全市场仅有目录共 ${totalInBucket.toLocaleString('zh-CN')} 只）`
      : `显示 ${filtered.length} / ${totalInBucket} 只已缓存标的`;
  }

  // ---------- 6. 更新记录：按代码搜索 + 状态筛选 + 单条/批量删除 ----------
  function detailMatchesQuery(d, q) {
    if (!q) return false;
    return `${d.target} ${d.name || ''} ${PART_LABELS[d.part] || d.part} ${d.source || ''} ${d.reason || ''}`.toLowerCase().includes(q);
  }

  function recordMatchInfo(rec, rawQuery) {
    const q = rawQuery.trim().toLowerCase();
    if (!q) return { matched: true, hitDetails: [], hitCodes: [] };
    const cleanId = q.startsWith('#') ? q.slice(1) : q;
    const hitDetails = rec.details.filter(d => detailMatchesQuery(d, q));
    const hitCodes = [...new Set(hitDetails.map(d => d.target))];
    const parentHit = String(rec.job_id) === cleanId
      || (`#${rec.job_id}`).includes(q)
      || `${rec.title} ${rec.target} ${rec.reason || ''} ${rec.cert_alias || ''}`.toLowerCase().includes(q);
    return { matched: parentHit || hitDetails.length > 0, hitDetails, hitCodes };
  }

  function visibleRecords() {
    const q = state.recQuery.trim();
    return RECORDS.map(rec => ({ rec, match: recordMatchInfo(rec, q) }))
      .filter(({ rec, match }) => {
        if (!match.matched) return false;
        if (state.recStatus === 'all') return true;
        if (state.recStatus === 'active') return isActiveStatus(rec.status);
        if (state.recStatus === 'attention') return isAttentionStatus(rec.status);
        return rec.status === state.recStatus;
      });
  }

  function renderCleanupMenu(visibleList) {
    const noChangeIds = RECORDS.filter(r => r.status === 'no_change').map(r => r.job_id);
    const doneIds = RECORDS.filter(r => r.status === 'succeeded' || r.status === 'no_change').map(r => r.job_id);
    const cancelledIds = RECORDS.filter(r => r.status === 'cancelled').map(r => r.job_id);
    const visibleDeletableIds = visibleList.map(x => x.rec).filter(r => !isActiveStatus(r.status)).map(r => r.job_id);

    const presets = [
      { key: 'no_change', label: '清理「无新增」记录', ids: noChangeIds },
      { key: 'cancelled', label: '清理「已取消」记录', ids: cancelledIds },
      { key: 'done', label: '清理全部「已完成（已补入/无新增）」', ids: doneIds },
      { key: 'visible', label: state.recQuery.trim() || state.recStatus !== 'all' ? '清理当前筛选出的已结束记录' : '清理全部已结束记录', ids: visibleDeletableIds }
    ];
    $('rec-cleanup-options').innerHTML = presets.map(p =>
      `<button type="button" class="dc-cleanup-item" data-cleanup-preset="${p.key}" data-cleanup-ids="${p.ids.join(',')}" ${p.ids.length ? '' : 'disabled'}>
        <span>${esc(p.label)}</span>
        <small class="numeric">${p.ids.length} 条</small>
      </button>`).join('');
  }

  function renderTargetSummary(rec, hitCodes, rawQ) {
    const uniqueTargets = [...new Set(rec.details.map(d => d.target).filter(t => /^\d{6}\.(SH|SZ)$/.test(t)))];
    let chipsHtml = '';
    if (hitCodes.length && uniqueTargets.length > 1) {
      chipsHtml = hitCodes.slice(0, 3).map(code => {
        const sec = SEC_MAP.get(code);
        return `<span class="dc-code-chip is-hit numeric">命中 ${esc(code)}${sec ? ` ${esc(sec.name)}` : ''}</span>`;
      }).join('') + (hitCodes.length > 3 ? `<span class="dc-code-chip is-hit numeric">+${hitCodes.length - 3}</span>` : '');
    } else if (uniqueTargets.length === 1) {
      const code = uniqueTargets[0];
      const isHit = hitCodes.includes(code);
      chipsHtml = `<span class="dc-code-chip ${isHit ? 'is-hit' : ''} numeric">${highlight(code, rawQ)}</span>`;
    } else if (uniqueTargets.length > 1) {
      const shown = uniqueTargets.slice(0, 3);
      chipsHtml = shown.map(code => `<span class="dc-code-chip numeric">${esc(code)}</span>`).join('')
        + (uniqueTargets.length > 3 ? `<span class="dc-code-chip numeric">等 ${uniqueTargets.length} 只</span>` : '');
    } else {
      chipsHtml = `<span class="dc-code-chip">${esc(rec.target)}</span>`;
    }
    return `<div class="dc-target-cell">
      <div class="dc-target-title">${highlight(rec.title, rawQ)}</div>
      <div class="dc-target-chips">${chipsHtml}</div>
    </div>`;
  }

  function renderExpandedSubItems(rec, match, rawQ) {
    const hasHitFilter = rawQ && match.hitDetails.length > 0 && match.hitDetails.length < rec.details.length;
    let mode = state.recChildFilter.get(rec.job_id);
    if (!mode) mode = hasHitFilter ? 'hit' : 'all';
    if (mode === 'hit' && !hasHitFilter) mode = 'all';

    const attnCount = rec.details.filter(d => isAttentionStatus(d.status) || d.status === 'not_published').length;
    let rows = rec.details;
    if (mode === 'hit') rows = match.hitDetails;
    else if (mode === 'attention') rows = rec.details.filter(d => isAttentionStatus(d.status) || d.status === 'not_published');

    const hitSet = new Set(match.hitDetails.map(d => d.id));
    return `<div class="dc-expand-box">
      <div class="dc-sub-bar">
        <div class="dc-sub-meta numeric">
          <span>任务 <strong>#${rec.job_id}</strong></span>
          <span>发起 <strong>${esc(rec.created_at)}</strong></span>
          <span>耗时 <strong>${esc(rec.duration || '—')}</strong></span>
          <span>证书 <strong>${esc(rec.cert_alias || '非麦蕊 / 零耗额')}</strong></span>
          <span>预计 / 实发 <strong>${rec.estimated_requests} / ${rec.sent_requests} 次</strong></span>
        </div>
        <div class="dc-mini-seg" role="group" aria-label="子分项筛选">
          ${hasHitFilter ? `<button type="button" data-sub-filter="${rec.job_id}:hit" aria-pressed="${mode === 'hit'}">仅命中 (${match.hitDetails.length})</button>` : ''}
          <button type="button" data-sub-filter="${rec.job_id}:all" aria-pressed="${mode === 'all'}">全部分项 (${rec.details.length})</button>
          ${attnCount > 0 ? `<button type="button" data-sub-filter="${rec.job_id}:attention" aria-pressed="${mode === 'attention'}">仅异常/未发布 (${attnCount})</button>` : ''}
        </div>
      </div>
      <div class="dc-sub-table-wrap">
        <table class="dc-sub-table" aria-label="任务 #${rec.job_id} 分项明细">
          <thead>
            <tr>
              <th>标的</th>
              <th>资料项 / 来源</th>
              <th>请求范围</th>
              <th>状态</th>
              <th>说明 / 原因</th>
              <th class="num">麦蕊 / 证书</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(d => `<tr class="${hitSet.has(d.id) && rawQ ? 'is-hit-row' : ''}">
              <td class="numeric"><strong>${highlight(d.target, rawQ)}</strong> ${d.name ? `<span class="dc-meta">${highlight(d.name, rawQ)}</span>` : ''}</td>
              <td>${esc(PART_LABELS[d.part] || d.part)} <span class="dc-meta">· ${esc(d.source)}</span></td>
              <td class="numeric">${esc(d.range)}</td>
              <td>${statusBadge(d.status)}</td>
              <td class="dc-sub-reason ${isAttentionStatus(d.status) ? 'is-warn' : ''}">${highlight(d.reason || '—', rawQ)}</td>
              <td class="num numeric">${d.sent} 次 · ${esc(d.cert || '—')}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
  }

  function renderRecords() {
    const rawQ = state.recQuery.trim();
    $('rec-search-clear').hidden = !state.recQuery;

    // 清理已不存在或不可删除的勾选
    const existingDeletable = new Set(RECORDS.filter(r => !isActiveStatus(r.status)).map(r => r.job_id));
    for (const id of [...state.recSelectedIds]) {
      if (!existingDeletable.has(id)) state.recSelectedIds.delete(id);
    }

    const activeCount = RECORDS.filter(r => isActiveStatus(r.status)).length;
    const attentionCount = RECORDS.filter(r => isAttentionStatus(r.status)).length;
    $('tab-records-count').textContent = RECORDS.length;
    $('tab-live-dot').hidden = activeCount === 0;
    $('chip-active').hidden = activeCount === 0;
    $('chip-active').querySelector('span').textContent = activeCount;
    $('chip-attention-count').textContent = attentionCount;

    document.querySelectorAll('#rec-status-chips button').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.recStatus === state.recStatus));
    });

    const list = visibleRecords();
    renderCleanupMenu(list);

    // 股票代码搜索命中提示条
    if (rawQ) {
      const batchHits = list.filter(x => {
        const distinctCodes = new Set(x.rec.details.map(d => d.target));
        return x.match.hitDetails.length > 0 && distinctCodes.size > 1;
      }).length;
      $('rec-search-banner').hidden = false;
      $('rec-search-banner-text').innerHTML = `按关键词 <strong>“${esc(rawQ)}”</strong> 匹配到 <strong>${list.length}</strong> 条更新记录`
        + (batchHits ? `（含 <strong>${batchHits}</strong> 条批量/组合任务内命中的子分项，展开后默认只看命中项）` : '');
    } else {
      $('rec-search-banner').hidden = true;
    }

    // 批量勾选条
    const selectedCount = state.recSelectedIds.size;
    $('rec-batch-bar').hidden = selectedCount === 0;
    $('rec-selected-count').textContent = selectedCount;

    const visibleDeletable = list.map(x => x.rec).filter(r => !isActiveStatus(r.status));
    const allChecked = visibleDeletable.length > 0 && visibleDeletable.every(r => state.recSelectedIds.has(r.job_id));
    const someChecked = visibleDeletable.some(r => state.recSelectedIds.has(r.job_id));
    const selectAllEl = $('rec-select-all');
    selectAllEl.disabled = visibleDeletable.length === 0;
    selectAllEl.checked = allChecked;
    selectAllEl.indeterminate = !allChecked && someChecked;

    const busy = state.activeJobId !== null;
    $('rec-tbody').innerHTML = list.map(({ rec, match }) => {
      const active = isActiveStatus(rec.status);
      const checked = state.recSelectedIds.has(rec.job_id);
      const open = state.recExpandedIds.has(rec.job_id);
      const confirming = state.recConfirmDeleteId === rec.job_id;
      const pct = rec.total > 0 ? Math.round(rec.completed / rec.total * 100) : 0;
      const warnProg = isAttentionStatus(rec.status);

      let opsHtml = '';
      if (confirming && !active) {
        opsHtml = `<button type="button" class="dc-op-btn is-del-confirm" data-rec-del-confirm="${rec.job_id}">确认删除</button>
          <button type="button" class="dc-op-btn is-ghost" data-rec-del-cancel="${rec.job_id}">取消</button>`;
      } else {
        if (rec.status === 'running' || rec.status === 'queued') {
          opsHtml += `<button type="button" class="dc-op-btn" data-rec-cancel="${rec.job_id}">取消</button>`;
        }
        if (rec.retryable && !active) {
          opsHtml += `<button type="button" class="dc-op-btn is-primary" data-rec-retry="${rec.job_id}" ${busy ? 'disabled' : ''}>重试</button>`;
        }
        opsHtml += `<button type="button" class="dc-op-btn is-ghost" data-rec-expand="${rec.job_id}">${open ? '收起' : '明细'}</button>`;
        opsHtml += `<button type="button" class="dc-op-btn is-ghost is-del" data-rec-del="${rec.job_id}" ${active ? 'disabled title="运行中或排队中的任务请先取消后再删除"' : 'title="仅删除此条更新日志，不删本地缓存与额度"'}>删除</button>`;
      }

      return `<tr class="dc-main-row ${open ? 'is-expanded' : ''} ${checked ? 'is-selected' : ''}">
        <td class="dc-col-check">
          <input type="checkbox" data-rec-check="${rec.job_id}" ${checked ? 'checked' : ''} ${active ? 'disabled title="进行中任务不可选中删除"' : ''} aria-label="选择任务 #${rec.job_id}">
        </td>
        <td class="text-left">
          <button type="button" class="dc-job-id-btn" data-rec-expand="${rec.job_id}" aria-expanded="${open}">
            <span class="dc-caret" aria-hidden="true">▸</span>
            <span class="dc-job-id-stack numeric">
              <strong>#${rec.job_id}</strong>
              <small>${esc(rec.created_at)}</small>
            </span>
          </button>
        </td>
        <td class="text-left">${renderTargetSummary(rec, match.hitCodes, rawQ)}</td>
        <td class="text-left">${statusBadge(rec.status)}</td>
        <td class="text-left">
          <div class="dc-prog-cell numeric">
            <div class="dc-prog-top">
              <strong>${rec.completed}/${rec.total} 项</strong>
              <span>麦蕊 ${rec.sent_requests} 次</span>
            </div>
            <div class="dc-prog-bar ${warnProg ? 'is-warn' : ''}" aria-hidden="true"><i style="width:${pct}%"></i></div>
          </div>
        </td>
        <td class="text-left dc-reason-cell ${isAttentionStatus(rec.status) ? 'is-warn' : ''}" title="${esc(rec.reason || '')}">${highlight(rec.reason || '—', rawQ)}</td>
        <td><div class="dc-row-ops">${opsHtml}</div></td>
      </tr>${open ? `<tr class="dc-expand-row"><td colspan="7">${renderExpandedSubItems(rec, match, rawQ)}</td></tr>` : ''}`;
    }).join('');

    $('rec-empty').hidden = list.length > 0;
    $('rec-foot-count').textContent = `显示 ${list.length} / 共 ${RECORDS.length} 条更新记录`;
  }

  // ---------- 7. 页头原位任务胶囊 & 实时模拟执行 ----------
  function renderJobPill() {
    const pill = $('job-pill');
    const job = RECORDS.find(r => r.job_id === state.pillJobId);
    if (!job) { pill.hidden = true; return; }
    const active = isActiveStatus(job.status);
    const meta = STATUS_META[job.status] || { label: job.status, tone: 'muted' };
    pill.hidden = false;
    pill.className = 'dc-job-pill ' + (active ? 'is-active' : meta.tone === 'warn' ? 'is-warn' : 'is-muted');
    $('job-pill-open').textContent = active
      ? `#${job.job_id} ${meta.label} ${job.completed}/${job.total}`
      : `#${job.job_id} ${meta.label} · 详情`;
    const actionBtn = $('job-pill-action');
    const closeBtn = $('job-pill-dismiss');
    if (job.status === 'running' || job.status === 'queued') {
      actionBtn.hidden = false;
      actionBtn.textContent = '取消';
      closeBtn.hidden = true;
    } else if (job.retryable) {
      actionBtn.hidden = false;
      actionBtn.textContent = '重试';
      closeBtn.hidden = false;
    } else {
      actionBtn.hidden = true;
      closeBtn.hidden = false;
    }
    $('btn-batch-daily').disabled = state.activeJobId !== null;
    $('btn-batch-history').disabled = state.activeJobId !== null;
  }

  function openJobDialog(jobId) {
    const job = RECORDS.find(r => r.job_id === (jobId ?? state.pillJobId));
    if (!job) return;
    $('job-dialog-eyebrow').textContent = `${job.created_at} 发起 · 证书：${job.cert_alias || '非麦蕊'}`;
    $('job-dialog-title').textContent = `#${job.job_id} ${STATUS_META[job.status]?.label || job.status} · ${job.title}`;
    $('job-dialog-body').innerHTML = `
      ${job.reason ? `<div class="dc-callout ${isAttentionStatus(job.status) ? 'is-warn' : ''}">${esc(job.reason)}</div>` : ''}
      <div class="dc-sub-meta numeric">
        <span>已完成 <strong>${job.completed} / ${job.total} 项</strong></span>
        <span>麦蕊实发 <strong>${job.sent_requests} 次</strong></span>
      </div>
      <div class="dc-sub-table-wrap">
        <table class="dc-sub-table">
          <thead><tr><th>标的</th><th>资料项</th><th>范围</th><th>状态</th><th>说明</th><th class="num">麦蕊</th></tr></thead>
          <tbody>${job.details.map(d => `<tr>
            <td class="numeric"><strong>${esc(d.target)}</strong> ${d.name ? `<span class="dc-meta">${esc(d.name)}</span>` : ''}</td>
            <td>${esc(PART_LABELS[d.part] || d.part)}</td>
            <td class="numeric">${esc(d.range)}</td>
            <td>${statusBadge(d.status)}</td>
            <td class="dc-sub-reason ${isAttentionStatus(d.status) ? 'is-warn' : ''}">${esc(d.reason || '—')}</td>
            <td class="num numeric">${d.sent} 次</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>`;
    const actions = [];
    if (job.status === 'running' || job.status === 'queued') {
      actions.push(`<button type="button" class="outline-button" data-dialog-cancel-job="${job.job_id}">取消任务</button>`);
    }
    if (job.retryable && !isActiveStatus(job.status)) {
      actions.push(`<button type="button" class="dc-primary-btn" data-dialog-retry-job="${job.job_id}">重试未完成项</button>`);
    }
    actions.push(`<button type="button" class="outline-button" data-dialog-goto-rec="${job.job_id}">在记录中定位</button>`);
    $('job-dialog-actions').innerHTML = actions.join('');
    if (!$('dc-job-dialog').open) $('dc-job-dialog').showModal();
  }

  function startSimulatedJob({ title, target, items, switchTab = false }) {
    if (state.activeJobId !== null) return;
    const jobId = nextJobId++;
    const now = '2026-12-31 15:18';
    const job = {
      job_id: jobId,
      title,
      target,
      status: 'running',
      completed: 0,
      total: items.length,
      estimated_requests: items.reduce((s, x) => s + (x.cost || 0), 0),
      sent_requests: 0,
      cert_alias: items.some(x => x.cost > 0) ? '主证-A' : null,
      reason: '正在按缺口顺序拉取并校验落库…',
      retryable: false,
      created_at: now,
      duration: '进行中',
      details: items.map((x, idx) => ({
        id: jobId * 100 + idx + 1,
        target: x.target,
        name: x.name,
        part: x.part,
        source: x.source,
        range: x.range,
        status: 'queued',
        reason: '排队等待执行',
        sent: 0,
        cert: x.cost > 0 ? '主证-A' : '—',
        cost: x.cost || 0,
        sid: x.sid || null
      }))
    };
    RECORDS.unshift(job);
    state.activeJobId = jobId;
    state.pillJobId = jobId;
    state.recExpandedIds.add(jobId);
    if (switchTab) switchView('records');
    renderAll();

    let cursor = 0;
    const step = () => {
      if (job.status === 'cancelling') {
        job.status = 'cancelled';
        job.reason = '用户手动取消（保留已完成项与断点，可随时重试）';
        job.retryable = true;
        job.duration = `${Math.max(1, cursor * 2)}s`;
        job.details.forEach(d => {
          if (d.status === 'queued' || d.status === 'running') {
            d.status = 'cancelled';
            d.reason = '用户手动取消';
          }
        });
        state.activeJobId = null;
        renderAll();
        if ($('dc-job-dialog').open) openJobDialog(job.job_id);
        toast(`#${job.job_id} 已手动取消`);
        return;
      }
      if (cursor >= job.details.length) {
        job.status = 'succeeded';
        job.reason = `已完成全部 ${job.total} 项检查与补入`;
        job.duration = `${Math.max(2, job.total * 2)}s`;
        state.activeJobId = null;
        state.pillJobId = null; // 成功后原位胶囊自动收起，并弹 3.5s 轻提示
        renderAll();
        if ($('dc-job-dialog').open) $('dc-job-dialog').close();
        toast(`#${job.job_id} 已补入最新数据`);
        return;
      }
      const d = job.details[cursor];
      d.status = 'running';
      d.reason = '正在请求并校验落库…';
      renderAll();
      if ($('dc-job-dialog').open) openJobDialog(job.job_id);

      simTimer = setTimeout(() => {
        if (d.cost > 0) {
          const cert = CERTIFICATES.find(c => certStats(c).remaining > 0) || CERTIFICATES[0];
          cert.local_used += d.cost;
          d.sent = d.cost;
          d.cert = cert.alias;
          job.sent_requests += d.cost;
        }
        d.status = 'succeeded';
        d.reason = '已补入最新数据';
        // 同步消除对应标的模拟缺口
        if (d.sid && SEC_MAP.has(d.sid)) {
          const sec = SEC_MAP.get(d.sid);
          sec.cached = true;
          sec.last_saved = '2026-12-31 15:18';
          if (d.part === 'price') sec.coverage.price = [sec.coverage.price?.[0] || '2024-01-02', '2026-12-30'];
          if (d.part === 'capital') sec.coverage.capital = ['2020-09-10', '2026-12-30'];
          if (d.part === 'income') sec.coverage.income = ['2023-12-31', '2026-09-30'];
          if (d.part === 'nav') sec.coverage.nav = [sec.coverage.nav?.[0] || '2024-01-02', '2026-12-30'];
          sec.gaps = sec.gaps.filter(g => g.part !== d.part);
        }
        job.completed += 1;
        cursor += 1;
        renderAll();
        if ($('dc-job-dialog').open) openJobDialog(job.job_id);
        simTimer = setTimeout(step, 380);
      }, 520);
    };
    simTimer = setTimeout(step, 260);
  }

  function cancelActiveJob(jobId) {
    const job = RECORDS.find(r => r.job_id === jobId);
    if (!job || (job.status !== 'running' && job.status !== 'queued')) return;
    job.status = 'cancelling';
    job.reason = '正在等待当前在途请求保存后停止…';
    renderAll();
    if ($('dc-job-dialog').open) openJobDialog(job.job_id);
  }

  function retryRecord(jobId) {
    const orig = RECORDS.find(r => r.job_id === jobId);
    if (!orig || !orig.retryable || state.activeJobId !== null) return;
    const retryItems = orig.details
      .filter(d => d.status !== 'succeeded' && d.status !== 'no_change')
      .map(d => ({
        target: d.target,
        name: d.name,
        part: d.part,
        source: d.source,
        range: d.range,
        cost: d.source.includes('麦蕊') ? 1 : 0,
        sid: SEC_MAP.has(d.target) ? d.target : null
      }));
    if (!retryItems.length) return;
    orig.retryable = false;
    startSimulatedJob({
      title: `重试 #${orig.job_id} · ${orig.title}`,
      target: orig.target,
      items: retryItems,
      switchTab: true
    });
  }

  // ---------- 8. 缺口明细弹窗 & 更新预览弹窗 & 删除确认弹窗 ----------
  function openGapsDialog(sid) {
    const item = SEC_MAP.get(sid);
    if (!item) return;
    $('dc-gaps-dialog').dataset.sid = sid;
    $('gaps-dialog-owner').textContent = `${item.name} · ${item.sid}`;
    $('gaps-dialog-body').innerHTML = item.gaps.length
      ? `<div class="dc-gap-list">${item.gaps.map(g => `<div class="dc-gap-card">
          <div class="dc-gap-card-head">
            <strong>${esc(PART_LABELS[g.part] || g.part)}</strong>
            ${statusBadge(g.status)}
          </div>
          <div class="dc-meta">${esc(g.reason)}</div>
          ${g.dates.length ? `<div class="dc-gap-dates numeric">${g.dates.map(d => `<span class="dc-gap-date-tag">${esc(d)}</span>`).join('')}</div>` : ''}
        </div>`).join('')}</div>`
      : '<p class="dc-meta">该标的当前已无已知缺口。</p>';
    $('gaps-open-preview').hidden = item.gaps.length === 0;
    $('dc-gaps-dialog').showModal();
  }

  function openPlanDialog({ sid = null, history = false }) {
    state.planContext = { sid, history, includeFinance: false };
    renderPlanDialog();
    $('dc-plan-dialog').showModal();
  }

  function renderPlanDialog() {
    const ctx = state.planContext;
    if (!ctx) return;
    const targetSec = ctx.sid ? SEC_MAP.get(ctx.sid) : null;
    const targets = targetSec ? [targetSec] : INVENTORY_ITEMS.filter(x => x.cached);
    const showFinanceOpt = !targetSec || targetSec.kind === 'stock';
    const estCalls = targets.reduce((sum, sec) => {
      let c = sec.gaps.length ? Math.max(1, sec.gaps.length) : (ctx.history ? 1 : 0);
      if (sec.kind === 'stock' && ctx.includeFinance) c += 2;
      if (!sec.cached) c = ctx.includeFinance ? 6 : 2;
      return sum + c;
    }, 0);
    const totalRem = CERTIFICATES.reduce((s, c) => s + certStats(c).remaining, 0);
    const shortfall = estCalls > totalRem;

    $('plan-dialog-title').textContent = targetSec
      ? `${targetSec.cached ? (ctx.history ? '历史补缺预览' : '单只更新预览') : '首次下载预览'} · ${targetSec.name} (${targetSec.sid})`
      : (ctx.history ? `批量历史补缺（近 ${state.years} 年）` : '批量日常更新 · 全部已缓存标的');

    $('plan-dialog-body').innerHTML = `
      ${showFinanceOpt ? `<label class="dc-plan-option">
        <input type="checkbox" id="plan-finance-check" ${ctx.includeFinance ? 'checked' : ''}>
        <span>
          <strong>同时检查并补齐个股财务四表与近年分红</strong>
          <small>默认仅更新日行情、股本与 ETF 份额/净值；定期报告 PDF 仍在对应页面按需加载。</small>
        </span>
      </label>` : ''}
      <div class="dc-est-grid numeric">
        <div class="dc-est-box">
          <span>涉及标的</span>
          <strong>${targets.length} 只</strong>
          <small>${ctx.history ? `窗口：近 ${state.years} 年` : '近期缺日续更'}</small>
        </div>
        <div class="dc-est-box ${shortfall ? 'is-warn' : ''}">
          <span>预计麦蕊请求</span>
          <strong>${estCalls} 次</strong>
          <small>已齐区间自动跳过</small>
        </div>
        <div class="dc-est-box">
          <span>今日可用总余量</span>
          <strong>${totalRem} 次</strong>
          <small>${CERTIFICATES.map(c => `${c.alias} 余 ${certStats(c).remaining}`).join(' · ')}</small>
        </div>
      </div>
      <div class="dc-callout ${shortfall ? 'is-warn' : ''}">
        ${shortfall
          ? '预计请求超出当前所有证书剩余额度：用尽后麦蕊分项将自动标记为「额度暂停」，非麦蕊来源照常执行。'
          : '预览过程完全只读，不扣减任何额度。确认后将按缺口依次执行，可在页头任务胶囊或更新记录中随时取消。'}
      </div>`;
    $('plan-confirm-btn').disabled = state.activeJobId !== null;
  }

  function openDeleteConfirmDialog(ids, label) {
    const deletable = ids.filter(id => {
      const rec = RECORDS.find(r => r.job_id === id);
      return rec && !isActiveStatus(rec.status);
    });
    if (!deletable.length) { toast('没有可删除的已结束记录'); return; }
    state.pendingDeleteIds = deletable;
    $('delete-dialog-title').textContent = `确认删除 ${deletable.length} 条更新记录？`;
    $('delete-dialog-body').innerHTML = `
      <p style="margin:0;font-size:13px;color:var(--text);">即将移除：<strong>${esc(label)}</strong>（共 <span class="numeric">${deletable.length}</span> 条，任务号 ${deletable.slice(0, 5).map(id => `#${id}`).join('、')}${deletable.length > 5 ? ' 等' : ''}）。</p>
      <div class="dc-callout">
        <strong>数据安全边界：</strong>删除操作仅移除更新日志与分项记录；<strong>不会删除</strong>本地已缓存的行情/财务/ETF 数据，也<strong>不会改动</strong>今日麦蕊额度统计。进行中的任务受保护不会被删除。
      </div>`;
    $('dc-delete-dialog').showModal();
  }

  function executeDeleteRecords(ids) {
    const set = new Set(ids);
    let removed = 0;
    for (let i = RECORDS.length - 1; i >= 0; i--) {
      if (set.has(RECORDS[i].job_id) && !isActiveStatus(RECORDS[i].status)) {
        const id = RECORDS[i].job_id;
        RECORDS.splice(i, 1);
        state.recSelectedIds.delete(id);
        state.recExpandedIds.delete(id);
        if (state.pillJobId === id) state.pillJobId = null;
        removed += 1;
      }
    }
    state.recConfirmDeleteId = null;
    state.pendingDeleteIds = [];
    renderAll();
    toast(`已删除 ${removed} 条更新日志（本地缓存与额度未受影响）`);
  }

  // ---------- 9. 视图切换与总渲染 ----------
  function switchView(tab) {
    state.tab = tab;
    $('panel-inventory').hidden = tab !== 'inventory';
    $('panel-records').hidden = tab !== 'records';
    $('tab-inventory').setAttribute('aria-selected', String(tab === 'inventory'));
    $('tab-records').setAttribute('aria-selected', String(tab === 'records'));
    $('tab-context-hint').textContent = tab === 'inventory'
      ? '点击标的行展开资料覆盖矩阵，点击「查记录」直达该标的历史更新'
      : '支持按股票/ETF 代码检索（含批量任务子项命中）；删除仅清除日志，不删缓存与额度';
    renderOverviewKpis();
  }

  function renderAll() {
    renderOverviewKpis();
    renderQuota();
    renderInventory();
    renderRecords();
    renderJobPill();
  }

  // ---------- 10. 事件绑定 ----------
  function bindEvents() {
    // 历史年限
    $('years-control').addEventListener('click', e => {
      const btn = e.target.closest('button[data-years]');
      if (!btn) return;
      state.years = Number(btn.dataset.years);
      $('years-control').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.years) === state.years)));
      renderInventory();
      toast(`已切换全站统一历史窗口为近 ${state.years} 年`);
    });

    // 数据说明开关
    $('notes-toggle').addEventListener('change', e => {
      $('dc-data-notes').hidden = !e.target.checked;
    });

    // 顶栏主操作
    $('btn-batch-daily').addEventListener('click', () => openPlanDialog({ history: false }));
    $('btn-batch-history').addEventListener('click', () => openPlanDialog({ history: true }));
    $('btn-sync-catalog').addEventListener('click', () => {
      startSimulatedJob({
        title: '沪深全市场目录同步',
        target: 'catalog',
        items: [
          { target: 'stock', name: '沪深普通 A 股目录', part: 'catalog', source: '麦蕊目录', range: '全市场', cost: 1 },
          { target: 'etf', name: '沪深全市场 ETF 目录', part: 'catalog', source: '麦蕊目录', range: '全市场', cost: 1 }
        ],
        switchTab: false
      });
    });

    // KPI 快捷筛选
    $('cache-kpis').addEventListener('click', e => {
      const btn = e.target.closest('button[data-quick-filter]');
      if (!btn) return;
      const f = btn.dataset.quickFilter;
      switchView('inventory');
      if (f === 'pending') {
        state.invKind = 'cached';
        state.invPendingOnly = !state.invPendingOnly;
      } else {
        state.invKind = f;
        state.invPendingOnly = false;
      }
      renderOverviewKpis();
      renderInventory();
    });

    // Tab 切换
    $('tab-inventory').addEventListener('click', () => switchView('inventory'));
    $('tab-records').addEventListener('click', () => switchView('records'));

    // 证书校准提交与重置（事件委托）
    $('cert-tbody').addEventListener('submit', e => {
      const form = e.target.closest('form[data-cal-form]');
      if (!form) return;
      e.preventDefault();
      const alias = form.dataset.calForm;
      const cert = CERTIFICATES.find(c => c.alias === alias);
      if (!cert) return;
      const actualUsed = Number(new FormData(form).get('actual_used'));
      if (!Number.isFinite(actualUsed) || actualUsed < 0) return;
      cert.adjustment = Math.round(actualUsed) - cert.local_used;
      form.closest('details').open = false;
      renderQuota();
      toast(`已校准 ${alias} 今日已用为 ${Math.round(actualUsed)} 次（偏移 ${cert.adjustment >= 0 ? '+' : ''}${cert.adjustment}）`);
    });
    $('cert-tbody').addEventListener('click', e => {
      const reset = e.target.closest('button[data-cal-reset]');
      if (reset) {
        const cert = CERTIFICATES.find(c => c.alias === reset.dataset.calReset);
        if (cert) {
          cert.adjustment = 0;
          reset.closest('details').open = false;
          renderQuota();
          toast(`已恢复 ${cert.alias} 自动计数（偏移归零）`);
        }
        return;
      }
      const closePop = e.target.closest('[data-close-popover]');
      if (closePop) closePop.closest('details').open = false;
    });

    // 缓存清单筛选与搜索
    $('inv-kind-seg').addEventListener('click', e => {
      const btn = e.target.closest('button[data-inv-kind]');
      if (!btn) return;
      state.invKind = btn.dataset.invKind;
      if (state.invKind === 'catalog') state.invPendingOnly = false;
      renderOverviewKpis();
      renderInventory();
    });
    $('inv-pending-toggle').addEventListener('click', () => {
      state.invPendingOnly = !state.invPendingOnly;
      renderOverviewKpis();
      renderInventory();
    });
    $('inv-search').addEventListener('input', e => { state.invQuery = e.target.value; renderInventory(); });
    $('inv-search-clear').addEventListener('click', () => { state.invQuery = ''; $('inv-search').value = ''; $('inv-search').focus(); renderInventory(); });
    $('inv-reset-btn').addEventListener('click', () => {
      state.invKind = 'cached'; state.invPendingOnly = false; state.invQuery = ''; $('inv-search').value = '';
      renderOverviewKpis(); renderInventory();
    });

    // 缓存清单行操作
    $('inv-tbody').addEventListener('click', e => {
      const exp = e.target.closest('[data-inv-expand]');
      if (exp) {
        const sid = exp.dataset.invExpand;
        state.invExpandedSid = state.invExpandedSid === sid ? null : sid;
        renderInventory();
        return;
      }
      const gapBtn = e.target.closest('[data-open-gaps]');
      if (gapBtn) { openGapsDialog(gapBtn.dataset.openGaps); return; }

      const previewBtn = e.target.closest('[data-inv-preview]');
      if (previewBtn) { openPlanDialog({ sid: previewBtn.dataset.invPreview, history: true }); return; }

      const updBtn = e.target.closest('[data-inv-update]');
      if (updBtn) {
        const sec = SEC_MAP.get(updBtn.dataset.invUpdate);
        if (!sec) return;
        const parts = sec.gaps.length
          ? sec.gaps.map(g => ({ target: sec.sid, name: sec.name, part: g.part, source: g.part === 'shares' ? '交易所份额' : '麦蕊', range: g.dates.join('、') || '近期', cost: g.part === 'shares' ? 0 : 1, sid: sec.sid }))
          : [{ target: sec.sid, name: sec.name, part: 'price', source: sec.kind === 'etf' ? '交易所日线' : '麦蕊日线', range: '2026-12-30', cost: sec.kind === 'etf' ? 0 : 1, sid: sec.sid }];
        startSimulatedJob({
          title: `${sec.cached ? '单只更新' : '首次下载'} · ${sec.name}`,
          target: sec.sid,
          items: parts,
          switchTab: false
        });
        return;
      }

      const jumpBtn = e.target.closest('[data-jump-record]');
      if (jumpBtn) {
        const sid = jumpBtn.dataset.jumpRecord;
        state.recQuery = sid;
        state.recStatus = 'all';
        $('rec-search').value = sid;
        // 自动展开命中的记录，直接定位子项
        RECORDS.forEach(r => {
          if (recordMatchInfo(r, sid).matched) {
            state.recExpandedIds.add(r.job_id);
            state.recChildFilter.delete(r.job_id);
          }
        });
        switchView('records');
        renderRecords();
        $('rec-search').focus();
      }
    });

    // 更新记录搜索、状态筛选、清理预设
    $('rec-search').addEventListener('input', e => {
      state.recQuery = e.target.value;
      state.recConfirmDeleteId = null;
      const q = state.recQuery.trim();
      if (q.length >= 4) {
        // 搜索具体股票代码时，自动展开首条命中的批量记录以便直看子分项
        const hitBatch = RECORDS.find(r => r.details.length > 1 && recordMatchInfo(r, q).hitDetails.length > 0);
        if (hitBatch) {
          state.recExpandedIds.add(hitBatch.job_id);
          state.recChildFilter.set(hitBatch.job_id, 'hit');
        }
      }
      renderRecords();
    });
    const clearRecSearch = () => {
      state.recQuery = '';
      $('rec-search').value = '';
      state.recChildFilter.clear();
      renderRecords();
      $('rec-search').focus();
    };
    $('rec-search-clear').addEventListener('click', clearRecSearch);
    $('rec-search-banner-clear').addEventListener('click', clearRecSearch);

    $('rec-status-chips').addEventListener('click', e => {
      const btn = e.target.closest('button[data-rec-status]');
      if (!btn) return;
      state.recStatus = btn.dataset.recStatus;
      state.recConfirmDeleteId = null;
      renderRecords();
    });
    $('rec-reset-btn').addEventListener('click', () => {
      state.recQuery = '';
      state.recStatus = 'all';
      $('rec-search').value = '';
      state.recChildFilter.clear();
      renderRecords();
    });

    $('rec-cleanup-popover').addEventListener('click', e => {
      const closePop = e.target.closest('[data-close-popover]');
      if (closePop) { $('rec-cleanup-popover').open = false; return; }
      const item = e.target.closest('button[data-cleanup-preset]');
      if (!item || item.disabled) return;
      const ids = item.dataset.cleanupIds.split(',').map(Number).filter(Boolean);
      const label = item.querySelector('span').textContent;
      $('rec-cleanup-popover').open = false;
      openDeleteConfirmDialog(ids, label);
    });

    // 全选 / 批量删除
    $('rec-select-all').addEventListener('change', e => {
      const deletable = visibleRecords().map(x => x.rec).filter(r => !isActiveStatus(r.status));
      if (e.target.checked) deletable.forEach(r => state.recSelectedIds.add(r.job_id));
      else deletable.forEach(r => state.recSelectedIds.delete(r.job_id));
      renderRecords();
    });
    $('rec-clear-selection').addEventListener('click', () => { state.recSelectedIds.clear(); renderRecords(); });
    $('rec-delete-selected').addEventListener('click', () => {
      openDeleteConfirmDialog([...state.recSelectedIds], '勾选的更新记录');
    });

    // 更新记录行内事件（展开、勾选、重试、取消、单条两步删除、子分项筛选）
    $('rec-tbody').addEventListener('change', e => {
      const cb = e.target.closest('input[data-rec-check]');
      if (!cb) return;
      const id = Number(cb.dataset.recCheck);
      if (cb.checked) state.recSelectedIds.add(id);
      else state.recSelectedIds.delete(id);
      renderRecords();
    });

    $('rec-tbody').addEventListener('click', e => {
      const subBtn = e.target.closest('button[data-sub-filter]');
      if (subBtn) {
        const [idStr, mode] = subBtn.dataset.subFilter.split(':');
        state.recChildFilter.set(Number(idStr), mode);
        renderRecords();
        return;
      }
      const exp = e.target.closest('[data-rec-expand]');
      if (exp) {
        const id = Number(exp.dataset.recExpand);
        if (state.recExpandedIds.has(id)) state.recExpandedIds.delete(id);
        else state.recExpandedIds.add(id);
        renderRecords();
        return;
      }
      const cancelBtn = e.target.closest('[data-rec-cancel]');
      if (cancelBtn) { cancelActiveJob(Number(cancelBtn.dataset.recCancel)); return; }

      const retryBtn = e.target.closest('[data-rec-retry]');
      if (retryBtn) { retryRecord(Number(retryBtn.dataset.recRetry)); return; }

      const delBtn = e.target.closest('[data-rec-del]');
      if (delBtn && !delBtn.disabled) {
        state.recConfirmDeleteId = Number(delBtn.dataset.recDel);
        renderRecords();
        return;
      }
      const delCancel = e.target.closest('[data-rec-del-cancel]');
      if (delCancel) {
        state.recConfirmDeleteId = null;
        renderRecords();
        return;
      }
      const delConfirm = e.target.closest('[data-rec-del-confirm]');
      if (delConfirm) {
        executeDeleteRecords([Number(delConfirm.dataset.recDelConfirm)]);
      }
    });

    // 弹窗内部交互
    $('gaps-jump-records').addEventListener('click', () => {
      const sid = $('dc-gaps-dialog').dataset.sid;
      $('dc-gaps-dialog').close();
      if (!sid) return;
      state.recQuery = sid;
      state.recStatus = 'all';
      $('rec-search').value = sid;
      switchView('records');
      renderRecords();
    });
    $('gaps-open-preview').addEventListener('click', () => {
      const sid = $('dc-gaps-dialog').dataset.sid;
      $('dc-gaps-dialog').close();
      if (sid) openPlanDialog({ sid, history: true });
    });

    $('plan-dialog-body').addEventListener('change', e => {
      if (e.target.id === 'plan-finance-check' && state.planContext) {
        state.planContext.includeFinance = e.target.checked;
        renderPlanDialog();
      }
    });
    $('plan-confirm-btn').addEventListener('click', () => {
      const ctx = state.planContext;
      if (!ctx) return;
      $('dc-plan-dialog').close();
      const targetSec = ctx.sid ? SEC_MAP.get(ctx.sid) : null;
      const items = targetSec
        ? [
            { target: targetSec.sid, name: targetSec.name, part: 'price', source: targetSec.kind === 'etf' ? '交易所日线' : '麦蕊日线', range: ctx.history ? `近 ${state.years} 年缺口` : '2026-12-30', cost: targetSec.kind === 'etf' ? 0 : 1, sid: targetSec.sid },
            ...(ctx.includeFinance && targetSec.kind === 'stock'
              ? [{ target: targetSec.sid, name: targetSec.name, part: 'income', source: '麦蕊利润表', range: '2026-09-30', cost: 1, sid: targetSec.sid }]
              : [])
          ]
        : [
            { target: '002918.SZ', name: '海辰精密', part: 'price', source: '麦蕊日线', range: '2026-12-30', cost: 1, sid: '002918.SZ' },
            { target: '000858.SZ', name: '宜宾醇酿', part: 'price', source: '麦蕊日线', range: '2026-12-29 ~ 12-30', cost: 1, sid: '000858.SZ' },
            { target: '300882.SZ', name: '澄川装备', part: 'capital', source: '麦蕊股本变动', range: '2024-01-02 ~ 2026-12-30', cost: 1, sid: '300882.SZ' },
            { target: '510500.SH', name: '南方中证500ETF', part: 'nav', source: '麦蕊净值', range: '2026-12-30', cost: 1, sid: '510500.SH' }
          ];
      startSimulatedJob({
        title: targetSec ? `${ctx.history ? '历史补缺' : '单只更新'} · ${targetSec.name}` : (ctx.history ? `批量历史补缺（近 ${state.years} 年）` : '批量日常更新'),
        target: targetSec ? targetSec.sid : 'batch',
        items,
        switchTab: true
      });
    });

    $('delete-confirm-btn').addEventListener('click', () => {
      const ids = [...state.pendingDeleteIds];
      $('dc-delete-dialog').close();
      executeDeleteRecords(ids);
    });

    // 页头任务胶囊
    $('job-pill-open').addEventListener('click', () => openJobDialog(state.pillJobId));
    $('job-pill-action').addEventListener('click', () => {
      const job = RECORDS.find(r => r.job_id === state.pillJobId);
      if (!job) return;
      if (job.status === 'running' || job.status === 'queued') cancelActiveJob(job.job_id);
      else if (job.retryable) retryRecord(job.job_id);
    });
    $('job-pill-dismiss').addEventListener('click', () => {
      state.pillJobId = null;
      renderJobPill();
    });
    $('job-dialog-actions').addEventListener('click', e => {
      const c = e.target.closest('[data-dialog-cancel-job]');
      if (c) { cancelActiveJob(Number(c.dataset.dialogCancelJob)); return; }
      const r = e.target.closest('[data-dialog-retry-job]');
      if (r) { $('dc-job-dialog').close(); retryRecord(Number(r.dataset.dialogRetryJob)); return; }
      const g = e.target.closest('[data-dialog-goto-rec]');
      if (g) {
        const id = Number(g.dataset.dialogGotoRec);
        $('dc-job-dialog').close();
        state.recQuery = `#${id}`;
        state.recStatus = 'all';
        $('rec-search').value = `#${id}`;
        state.recExpandedIds.add(id);
        switchView('records');
        renderRecords();
      }
    });

    document.querySelectorAll('[data-close-dialog]').forEach(btn => {
      btn.addEventListener('click', () => $(btn.dataset.closeDialog).close());
    });

    // 点击外部关闭浮层
    document.addEventListener('click', e => {
      document.querySelectorAll('details.tool-popover[open]').forEach(d => {
        if (!d.contains(e.target)) d.open = false;
      });
    });

    // 快捷键 `/` 聚焦当前面板搜索框，`Esc` 关闭浮层/取消单条删除确认
    document.addEventListener('keydown', e => {
      if (document.querySelector('dialog[open]')) return;
      const inField = e.target instanceof HTMLElement && e.target.closest('input, select, textarea');
      if (e.key === '/' && !inField) {
        e.preventDefault();
        (state.tab === 'records' ? $('rec-search') : $('inv-search')).focus();
      } else if (e.key === 'Escape') {
        document.querySelectorAll('details.tool-popover[open]').forEach(d => { d.open = false; });
        if (state.recConfirmDeleteId !== null) {
          state.recConfirmDeleteId = null;
          renderRecords();
        }
      }
    });
  }

  initNav();
  bindEvents();
  const qp = new URLSearchParams(location.search);
  if (qp.get('tab') === 'records') switchView('records');
  if (qp.get('q')) {
    state.recQuery = qp.get('q');
    $('rec-search').value = state.recQuery;
    const hitBatch = RECORDS.find(r => new Set(r.details.map(d => d.target)).size > 1 && recordMatchInfo(r, state.recQuery).hitDetails.length > 0);
    if (hitBatch) {
      state.recExpandedIds.add(hitBatch.job_id);
      state.recChildFilter.set(hitBatch.job_id, 'hit');
    }
    switchView('records');
  }
  renderAll();
}());
