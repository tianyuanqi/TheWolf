# 四页功能结构

2026-12-30 修订（R6）。[观察池改造前正文](archive/r6-fund-flows-20261230/Functional-Structure.md.txt) · [启动方法](../README.md#启动) · [产品需求](PRD-V0.1.md) · [验收清单](Acceptance-Checklist.md) · [清理前正文](archive/r5-20261226/Functional-Structure.md.txt)

[工作台](../apps/desktop/src/App.tsx)共用[本地接口](../apps/desktop/src/web/client.ts)和[页头任务胶囊](../apps/desktop/src/web/Jobs.tsx)。打开页面、切换标的和预览不访问外部来源。选中标的会保存最近浏览记录。取目录、下载、更新、加载报告和重试由用户发起。

| 页面 | 可以做什么 | 代码与计算 |
|---|---|---|
| [行情总览](Project-Map/index.html#overview/index) | 四指数卡与日、周、月 K 线同步缩放，锁定日期设锚点。切换量额副图，查看三市成交额分位和国家队动向。一次更新补齐四指数、三市和首页绑定池的 ETF 日值 | [总览页面](../apps/desktop/src/web/Overview.tsx) · [总览服务](../python/src/pmi/services/overview.py) |
| [大资金动向](Project-Map/index.html#fund-flows/flow) | 管理多个观察池，指定一个供首页使用。按规模查看成员，切换池合计与单只走势，锁定日期核对 12 列明细。日值和报告按池更新。全市场共用政策大事时间轴，支持标星、筛选、休市顺延和删除撤销 | [观察池页面](../apps/desktop/src/web/Flows.tsx) · [资金汇总](../python/src/pmi/services/flows.py) · [观察池](../python/src/pmi/services/pools.py) · [大事记](../python/src/pmi/services/events.py) |
| [标的查询](Project-Map/index.html#stock-query/search) | 更新沪深股票与 ETF 目录，按代码、名称或拼音缩写搜索，管理自选，查看最近浏览，下载或更新单只标的 | [查询入口](../apps/desktop/src/web/Lookup.tsx) · [目录服务](../python/src/pmi/services/catalog.py) |
| [数据控制台](Project-Map/index.html#data-console/inventory) | 查覆盖日期、缺口、额度与更新记录。单行更新近期资料，批量或历史补缺先看预览再确认。设置 3、5 或 10 年范围 | [控制台页面](../apps/desktop/src/web/Console.tsx) · [盘点服务](../python/src/pmi/services/console.py) |

## 标的详情

- [个股](../apps/desktop/src/web/Stock.tsx)默认取不复权日线和股本，可选财务四表与分红、经营分析、行业对比。[市值与估值](../python/src/pmi/services/stock.py)和[财务指标](../python/src/pmi/services/finance.py)由本地服务计算。北交所个股下载暂关，三市日报照常包含适用日期的北交所成交额。
- [ETF](../apps/desktop/src/web/Etf.tsx)日常更新场内行情、份额、净值和档案。公告与定期报告独立加载。查询范围覆盖目录内的沪深 ETF，初始观察池含 510050、510300、510500、512100。各池与单只查询共用同一份日值和报告。移出成员或删除观察池保留本地资料。

## 一笔更新怎样完成

1. [本地路由](../python/src/pmi/web/__init__.py)受理后返回记录号。服务按年限、交易日历与已存资料[查缺](../python/src/pmi/services/planning.py)，单个工作线程依次执行。
2. 点页头任务胶囊或进入“数据控制台 → 更新记录”看分项、取消或重试。关闭弹窗后任务继续。运行中取消会等在途请求处理完。主源成功的资料可直接查看。
3. 重启可复用资料与记录，中断任务等手动重试。看不懂空白或失败时，按[排查说明](Troubleshooting.md)查分项原因。

[项目地图](Project-Map/index.html) · [系统架构图](System-Architecture/index.html) · [更新机制](Update-Mechanism/index.html) · [指标对照](Metric-Comparison/index.html)
