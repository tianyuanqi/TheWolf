# 当前项目状态

**2026-12-19 · 工3 · 流程简化 P0、P1**　[本地检查入口](../README.md#验证入口)按模块选测并提示兜底，[项目地图](Project-Map/index.html)独立核对。沿用原有开发、验收与独审流程。

**本轮边界**　只改开发工具、测试和文档，测试用合成数据。沿用[业务约束](Business-Constraints.md)和[权限边界](../AGENTS.md#自主边界)，金融口径、来源、工作库和日常服务配置不变。贝特瑞 12-16 追加和 8000 重启各一次的授权已用完，已结束的授权仅供[追溯](#timeline)。

**交付范围**　本人要求落实 P0、P1，不增加管理流程。12 月 19 日授权复查通过后仅提交并推送本轮改动至 GitHub 功能分支 `codex/workflow-p0-p1`，不含合并、部署或后续推送。上轮授权已结束。

<a id="progress"></a>

## 进度与下一步

| 范围 | 已确认的进度 | 下一步或限制 |
|---|---|---|
| 固定5173及流程简化 | [固定入口](../README.md#启动)已验收，[热更新](#hot-reload-20261216)及配套文档自检通过。P0、P1 技术完成（自检通过）。复查已补齐跨模块选测，17 项工具自测、分组去重后 642 个 Python 用例、页面联调与离线地图通过。三市去重前后 996 个不同用例一致 | 日常按改动检查。本轮未跑全量或固定入口，固定入口测试须确认 5173 和 8000 均空闲 |
| 行情总览 | 原图表、[近三年下载与展示](#overview-cache-20261215)已确认 | 增量待本人验收，五年、十年全段及深市早期 1,599 份日报未实测 |
| 大资金动向 | D1—D5 与加载优化原验收保持 | [日值复用](#overview-etf-20261213)、[折算核验](#etf-share-replay-20261216)自检通过，待本人验收。C1、C2 参数待定 |
| ETF持仓设计稿 | `.09` 已定稿并验收，另 7 个定稿模块保持 | `.15` 草稿暂缓，合图撤回，设计只用假数据 |
| 统一存储及加载性能 | 存储、加载和数据目录原验收保持 | [四页及控制台](#four-pages-20261214)未确认的实际更新、手动补缺仍待本人验收 |
| 标的查询 | [北市增量与明细](archive/status-log/2026-12.md#stock-bj-increment-20261216)自检通过，蔚蓝锂芯深交所数据测试已验收 | [个股缺项](#stock-query-open-decisions)和[股票、ETF 正式抽验](#stock-query-etf-current)分开处理 |
| ETF任务看板整理 | 自检通过，未记录用户验收 | 仅在本人点名时改飞书 |
| 原基线、历史清理及Git交付 | [12-17 折算与缺日修复](archive/status-log/2026-12.md#workflow-handoff-20261217)自检通过，[上轮工3](archive/status-log/2026-12.md#workflow-checks-20261218)已合并并推送至 `master` | 旧清理、分支交付授权已结束 |

<a id="open-issues"></a>

## 未关闭问题和执行边界

### 行情总览与运行

- **2027 年交易日历未核准。** 总览现覆盖 2016—2026，旧版 2023—2026。[官方价格](#overview-cache-20261215)校验通过可先保存，补充量额独立处理。来源稳定性、统计范围、深圳精度与同花顺差异[仍待核](Data-Model-V0.1.md#指数精度窗口与量额)。
- [首次退回后](#update-review-20261214)以各项实际复验为准。跨进程或长占用仍可能超时。旧接口停用后的手动补取、实际来源一次补齐及控制台批量更新待本人验证。
- 旧 18881 包和配置保留原位，旧环境方案已取代。Playwright 环境解耦、大模块重构、旧 PDF 入口和依赖整理后置。

<a id="stock-query-open-decisions"></a>
<a id="标的查询确认结果与首批执行清单仅股票2026-11-24"></a>

### 个股与控制台

- 12-16 盘点两股各 15 期，行情、股本、经营分项已齐。贝特瑞缺 8 期扣非归母净利润和 1 期单季基本每股收益，招商银行缺 11 期单季基本每股收益。由本人从 5173 点击下载或更新，按实际返回验收[经营分析](PRD-V0.1.md#stock-query-business-requirements)。
- [蔚蓝锂芯](#stock-manual-capital-20261216)已补 76 天，12-16 行情与股本各一次额度已用完，待本人手动更新。和而泰缺 2025-11-10 至 11-28 的 15 个交易日，补取与用时未验证，中断责任方不明。
- 逐股逐期核对八项读数、行业适用性、实际权益和可比资料。贝特瑞中报是否另列上期地区数待本人决定。平安银行 11-26 普通股类别及同权依据仍缺，独立复核由本人安排。
- <a id="stock-query-on-demand-gaps"></a>全目录按需下载保留[退回结论](archive/status-log/2026-11.md#stock-query-first-download-gap-20261127)。缺停牌依据影响整段行情的问题未关闭。
- <a id="stock-query-filing-extraction-open"></a>平安银行早期补充公告与有效全文、茅台旧版 23 期累计每股经营现金流见[未决项](archive/status-log/2026-11.md#status-stock-nov-issues)。旧读数按当时版本，现行见[财务趋势](PRD-V0.1.md#stock-query-quarter-rules)。
- <a id="招商银行-ah-两地上市对股本和估值的影响"></a><a id="stock-query-cmb-ah-deferred"></a>招商银行 [A、H 股专门补取及跨市场股本核实](archive/status-log/2026-11.md#stock-query-cmb-ah-deferred)仍暂缓，页头按[12-03 规则](PRD-V0.1.md#stock-query-valuation-share-scope)计算。
- <a id="三市手动下载授权与首批验证范围"></a><a id="stock-query-first-download-pilot"></a>目录内沪深北普通 A 股由本人选股点击，限已核实的免费来源及当次观察日。同行、自动更新、试点及 F10 预算分别按[原授权](archive/status-log/2026-11.md#stock-query-first-download-pilot)，估算不作额度。股票目录按北京时间每个自然日更新，停运日不追补。

<a id="stock-query-etf-current"></a>

### 单只 ETF 与大资金动向

- 折算先用本地资料，新增联网补取另批。股东明细保留旧入口、弹窗和资料，机构主表沿用独立报告汇总。旧市场背景留缺，不能用新资料改写旧发布。早期单只历史仍有暂估。
- [单只 ETF 验收按项保留](archive/status-log/2026-12.md#stock-query-etf-current)。510880 长历史份额、相关净值、同币种基准仍有缺口，旧报告和事件看回执。已同意手动更新按产品文件适用期补上证 50、中证 500 人民币价格点位，扩源另批。
- [固定 15 只](tasks/ACCEPTANCE-20261209-stock-etf-availability.md#random-remediation)正常 0、部分可用 5、不通过 10。[另试五只](tasks/ACCEPTANCE-20261209-stock-etf-availability.md#user-baseline-20261210)仅认可本地开发基线。正式复验及金融口径独审由本人安排。

### 美债与来源限制

- 财政部按既定日更追加。FRED 仅核对 11-16 后新增待核日期，每月上限 60 次。12-05 回执未核，旧全历史轮次未完成且停止重试，旧账及失败记录保留。超额备份只列候选。最终用户验收未记录，新增区间、实际跨月和长期可用性待核。
- [62 日缺行及 1994-04-01 缺值](archive/status-log/2026-11.md#status-constraints-202611)沿用本人确认的列示方式，原因不明不补行。H.15 估算和拼接变动保留备注。
- 遵守[来源清单](Data-Sources-V0.1.md#数据源清单)准入与许可。R1c、R4—R7、L1—L3 等仍待核，Tushare 已排除，Baostock 不作候选，R12—R17 暂缓范围不自动恢复。只凭证据或本人决定更新清单，既有调用不扩大授权。

<a id="timeline"></a>
<a id="近期核对及原始决定"></a>

## 历史定位

| 日期 | 当时决定、检查与验收（仅供追溯） |
|---|---|
| 12-16 | <a id="hot-reload-20261216"></a>[热更新](archive/status-log/2026-12.md#hot-reload-20261216) · <a id="stock-manual-capital-20261216"></a>[股本晚到](archive/status-log/2026-12.md#stock-manual-capital-20261216) · <a id="etf-share-replay-20261216"></a>[ETF 折算](archive/status-log/2026-12.md#etf-share-replay-20261216) |
| 12-15 | <a id="stock-current-close-20261215"></a>[当日估值与缺日](archive/status-log/2026-12.md#stock-current-close-20261215) · <a id="overview-cache-20261215"></a>[统一年限及行情清理](archive/status-log/2026-12.md#overview-cache-20261215) |
| 12-15 | <a id="long-index-research-20261215"></a>[长历史和缺日隔离调研](archive/status-log/2026-12.md#long-index-research-20261215) · <a id="overview-exchanges-20261215"></a>[交易所日 K 调研](archive/status-log/2026-12.md#overview-exchanges-20261215) · <a id="overview-szse-day-k-20261215"></a>[深证成指早期选源](archive/status-log/2026-12.md#overview-szse-day-k-20261215) · <a id="overview-cnindex-20261215"></a>[恢复排查、原单等待与完成](archive/status-log/2026-12.md#overview-cnindex-20261215) |
| 12-14 | <a id="overview-recheck-20261214"></a>[复验仍失败及暂停决定](archive/status-log/2026-12.md#overview-recheck-20261214) · <a id="update-review-20261214"></a>[首次退回后的隔离自检](archive/status-log/2026-12.md#update-review-20261214) · <a id="four-pages-20261214"></a>[四页重构与原验收范围](archive/status-log/2026-12.md#four-pages-20261214) |
| 12-13 | <a id="stock-pingan-update-20261213"></a>[平安银行补数超时](archive/status-log/2026-12.md#stock-pingan-update-20261213) · <a id="overview-etf-20261213"></a>[共用 ETF 日值](archive/status-log/2026-12.md#overview-etf-20261213) · <a id="premerge-availability-20261213"></a>[合并前核查和同名开发分支授权](archive/status-log/2026-12.md#premerge-availability-20261213) · <a id="sqlite-contention-20261213"></a>[数据库读写冲突](archive/status-log/2026-12.md#sqlite-contention-20261213) |
| 12-12 | <a id="etf-nav-resume-20261212"></a>[ETF 净值恢复及历史缺项](archive/status-log/2026-12.md#etf-nav-resume-20261212) · <a id="etf-price-change-20261212"></a>[场内涨跌幅](archive/status-log/2026-12.md#etf-price-change-20261212) · <a id="optimization-20261212"></a>[综合优化、回归与后置项](archive/status-log/2026-12.md#optimization-20261212) |
| 12-10 至 12-11 | <a id="usability-20261210"></a>[综合可用性、实测与独审整改](archive/status-log/2026-12.md#usability-20261210) · <a id="download-result-20261211"></a>[启动代理和下载提示](archive/status-log/2026-12.md#download-result-20261211) · <a id="szse-page-network-20261211"></a>[深市近期与归档行情](archive/status-log/2026-12.md#szse-page-network-20261211) |
| 12 月初 | <a id="stock-szse-close-20261201"></a>[深市股本和财务趋势](archive/status-log/2026-12.md#stock-szse-close-20261201) · [股票与 ETF 各阶段](archive/status-log/2026-12.md#status-stock-summary-202612) · [控制台与旧接口](archive/status-log/2026-12.md#status-storage-summary-202612) |
| 11 月 | [正式详情和首批验证](archive/status-log/2026-11.md#status-stock-checklist-20261124) · [三市个股与财务](archive/status-log/2026-11.md#status-stock-nov-implementation) · [首单、目录及旧版实施记录](archive/status-log/2026-11.md#status-stock-summary-202611) · [项目基线](archive/status-log/2026-11.md#status-baseline-202611) |

[11 月历史](archive/status-log/2026-11.md) · [12 月历史](archive/status-log/2026-12.md) · [任务树](Roadmap-Tree.md) · [文档导航](../README.md#文档导航)
