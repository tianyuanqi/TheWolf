# 四个页面的功能验收清单

按本次改动从[影响范围](#impact)选相关行。每行从左到右先试正常情况，再试资料不齐、切换或失败。这里只列预期，实际执行结果与本人验收见[当前状态](status.md)。

**检查前**按 [README 验证入口](../README.md#验证入口)确认隔离目录、合成输入和已有依赖。表中的发送、重试、跨日、超时、错报和保存失败均用模拟来源、可控时钟或隔离库复现。日常页面核对沿用固定入口和已有授权，不对工作库试错或用真实下载按钮做回归。

**检查后**核对实际改动和未恢复项。只处理本次自有临时资源。必要时在原任务记录注明场景、预期和实测差异、已检查范围及仍未验证的部分。没有执行的场景留作未查，技术自检与用户验收分别记录。

[行情总览](#overview) · [大资金动向](#flow) · [标的查询](#lookup) · [数据控制台](#console) · [公共操作](#shared) · [改动影响](#impact)

<a id="overview"></a>
## 行情总览

| 功能 | 正常操作与预期 | 边界情况与预期 |
|---|---|---|
| [指数日 K](Project-Map/index.html#overview/index) | 依次查看上证指数、科创 50、深证成指、创业板指。选择历史日核对开高低收，切换成交量和成交额核对同日、单位和版本 | 让深市早期补充量额缺失。合格价格仍可显示，量额留缺。快速切换后不串用上一指数或日期 |
| [周期与均线](Project-Map/index.html#overview/averages) | 用连续交易日切换日、周、月及均线周期。检查周期边界、收盘取样和显示精度 | 仅给四个有效日时日 MA5 留缺。遇休市按交易日对齐，切窗口不能让旧版本的均线覆盖新图 |
| [三市成交额](Project-Map/index.html#overview/turnover) | 给同日沪深北各分项，统一单位后核对日合计及比较窗口。另查北交所开市前的适用范围 | 抽走开市后一项应有数据，完整合计留缺。零成交与缺报分开，不能拿指数副图成交额补齐 |
| [按缺项更新](Project-Map/index.html#overview/refresh) | 分别模拟空库、已齐、间隔缺日。确认只提交一次，已齐不发外部请求，缺口按实际日历拆分 | 覆盖收盘前后、周末、不同年限和可用起点。错日或异常四价不覆盖有效版本。只缺最后一日时其他项先办，同单等待到截止或补齐 |
| [进度和中断](Project-Map/index.html#source/overview-run/flow) | 收起进度、刷新后查询原单。核对任务终态和重读后的交易日 | 等待期间模拟停止后端。旧单停止，重新确认时按已存范围补缺，已核日报不重复发送 |

针对性检查可查 [窗口与历史](../python/tests/test_overview_history.py)、[手动更新](../python/tests/test_overview_manual.py)、[迟到与中断](../python/tests/test_overview_pending.py)、[三市合计](../python/tests/test_three_market.py)及[页面检查](../python/tests/market_overview_smoke.py)。

<a id="flow"></a>
## 大资金动向

| 功能 | 正常操作与预期 | 边界情况与预期 |
|---|---|---|
| [净申赎估算](Project-Map/index.html#fund-flows/flow) | 变更观察日、分组和窗口。按当日成员、可比份额差与同日人民币净值复算，核对启用数、有效数、当日和区间金额 | 缺前日份额、净值或基线时核对排除原因。部分小计标明范围，无有效值留缺，完整区间不能用小计拼接 |
| [单只走势](Project-Map/index.html#fund-flows/member) | 选择成员并切换上下图，核对份额、收盘、成交额与有效日净流入。对齐同基金同一天的单只详情 | 有份额但未能核对净值时金额留缺。成员变更、切日期、切分组均不得混入旧选择的返回 |
| [事件与折算](Project-Map/index.html#fund-flows/events) | 分别给普通日依据、已确认折算及适用尾差。核对事件标记、证据和调整后前份额 | 制造折算冲突或回执不完整。保留待核原因，不能把份额机械增加解释为新增申购。单只暂估不直接进入全池 |
| [机构持仓](Project-Map/index.html#fund-flows/institution) | 同报告期检查机构、个人、联接脚注和总份额。核对持有比例、份额增长与占比变动的单位 | 联接已包含时不重复加。缺可比上期时变化项留缺，机构持有比例不能用来推断当日机构交易 |
| [背景与版本](Project-Map/index.html#source/pool-context/flow) | 在给定发布版本下核对指数、市场范围和基准窗口。C1、C2 按既有配置展示 | 历史背景缺项不能阻断已可核对的申赎。只有沪深时按两市标记并使用同范围，后续行情更新不能改写旧背景 |

参考[观察池计算](../python/tests/test_etf_flow_calculation.py)、[共享日值](../python/tests/test_etf_shared.py)、[事件原件复核](../python/tests/test_etf_notice_replay.py)、[机构汇总](../python/tests/test_etf_institutions.py)及[版本切换](../python/tests/etf_flow_view_smoke.py)。窗口与确认程度的区别见[指标对照](Metric-Comparison/index.html#five)。

<a id="lookup"></a>
## 标的查询

### 共用操作与个股

| 功能 | 正常操作与预期 | 边界情况与预期 |
|---|---|---|
| [搜索与自选](Project-Map/index.html#stock-query/search) | 按名称、代码找股票和 ETF，切换自选和最近浏览。核对同码不同市场的身份，查看列表行实际日期 | 只给目录不给行情时可识别标的并提示缺资料。收藏、查看和预览不发外部取数请求 |
| [下载与更新](Project-Map/index.html#stock-query/download) | 对照首次窗口、后续缺日和已存分项，检查切换页面后进度仍归原标的。展开明细核对缺失日期、报告期、累计或单季指标和原因 | 重复操作、断网、错码或保存失败时保留原回执和已核实分项。已补齐和行业不适用的项目不再报缺。查看明细不能重发原单 |
| [个股市值](Project-Map/index.html#stock-query/market-cap) | 分别准备沪深北的万股、亿股和股三种输入。合成收盘 10 元、3 亿股，预期总市值 30 亿元 | 当日收盘配昨日股本，市值留缺。个股页完成其余项后保留未完成。历史有缺口但当日两项齐备时仍可计算 |
| [走势概览](Project-Map/index.html#stock-query/stock-chart) | 核对不复权收盘、前收、涨跌、量额与均线，切换周期后核对实际范围 | 模拟上市首日、停牌或缺前收，保留缺项说明。历史日期不能借用当前报价 |
| [经营分析](Project-Map/index.html#stock-query/business) | 按报告期切产品和地区，对照来源合计、金额单位和构成比 | 分项缺失时保留可用合计与缺口。不同维度不能并入同一总数 |
| [行业对比](Project-Map/index.html#stock-query/peers) | 核对同行同批次、同日或同报告期的原始指标、排名和中位数 | 缺同行批次时不以本地个股值顶替。负 PE 保留该来源的表达，不能沿用个股页的显示判断 |
| [财务趋势](Project-Map/index.html#stock-query/finance) | 检查累计值、可比单季和同比。更改观察日后只读取当时已公开的资料 | 缺前一期或期间不可比时派生值留缺，不能把累计 ROE 直接相减。报告期末不能用作披露日 |
| [估值参考](Project-Map/index.html#stock-query/valuation) | 用同日未舍入市值和可用财务分母核对 PE、PB、PS | 覆盖利润为负、为零、分母缺失。区别亏损、利润为零和资料不足，不能从 F10 补入本地计算结果 |

参考[股票目录](../python/tests/test_stock_catalog_daily.py)、[单股场景](../python/tests/test_stock_structured_page.py)、[股本](../python/tests/test_stock_share_capital.py)、[季度数据](../python/tests/test_stock_quarter_eps.py)及[单股进度](../apps/desktop/scripts/stock_download_poll_browser.mjs)。

### 单只 ETF

| 功能 | 正常操作与预期 | 边界情况与预期 |
|---|---|---|
| [行情概览](Project-Map/index.html#stock-query/etf-quotes) | 对照场内成交价、净值归属日、折溢价与规模。标注行情日及披露时点 | 当日净值未出时不借旧净值算当日折溢价。成立日、上市日不同，净值和场内行情的起点分开 |
| [份额与申赎](Project-Map/index.html#stock-query/etf-shares) | 对照相邻交易日份额、公告依据、折算、同日净值和 5／20／60 日有效天数 | 给缺日、暂估日、有效零值三种情况。核对小计、有效天数及原因，不能用零填缺 |
| [ETF 持仓](Project-Map/index.html#stock-query/etf-portfolio) | 按报告期检查持仓、排名、行业和资产比例，核对分母是净资产还是总资产 | 缺报告或适用分母时留缺。使用早期披露资料时保留实际期间 |
| [跟踪表现](Project-Map/index.html#stock-query/etf-return) | 核对基金、基准和收益差的起止日、币种和身份 | 缺基准、公告未核或不可比时相应结果留缺，不能将两张不同期间的卡片直接相减 |
| [持有人与公告](Project-Map/index.html#stock-query/etf-holders) | 核对持有人比例、比较期、公告日期及原件定位 | 脚注不清、上期不可比或未披露时，保留原报告信息和缺项状态 |
| [基金档案](Project-Map/index.html#stock-query/etf-profile) | 核对成立、上市、费率和跟踪关系，确认字段来源 | 字段局部缺失不影响其他已核资料，不用另一只同类基金的字段补空 |
| [盘后更新](Update-Mechanism/index.html#etf) | 在隔离配置登记单只基金，模拟交易日、休市和跨时段重启。核对只执行最近到期时段 | 同单运行中取消登记，当前下载继续，后续自动重试停止。未登记基金和忙碌中的任务不能重复发单 |

参考[目录](../python/tests/test_etf_query_catalog.py)、[单只下载](../python/tests/test_etf_query_download.py)、[份额与申赎](../python/tests/test_etf_query_share_flow.py)、[单只视图](../python/tests/test_etf_query_view.py)及[浏览器夹具](../apps/desktop/scripts/etf_query_browser.mjs)。

<a id="console"></a>
## 数据控制台

| 功能 | 正常操作与预期 | 边界情况与预期 |
|---|---|---|
| [缓存清单](Project-Map/index.html#data-console/inventory) | 先看快速结果，再等完整列表。切筛选、翻页、核对总数及实际覆盖 | 只有目录、磁盘暂不可读、版本变化时分别提示。不能把首屏几行当成全部 |
| [更新预览](Project-Map/index.html#data-console/preview) | 单只和批量分别勾选资料，核对标的数、资料项和预计发送数。预览不应外发 | 预览后改变本地版本，提交前重新核对范围。无适用项不提交，批量不包含仅有目录的标的 |
| [历史补缺](Project-Map/index.html#data-console/history) | 同一资料准备近期和早期缺口，分别预览日常补缺、补齐历史 | 日常任务不得顺带扩大到更早区间。日历不明、原件不可复用时保留缺口及原因 |
| [更新记录与重试](Project-Map/index.html#data-console/runs) | 检查一次确认、分项保存与原号查询。模拟股本迟到，其他资料可先保存 | 超时只查原单。股本等待不重复发送其他项。到达当日或次数限制就停止。重试只选原单允许重试的未完成资料 |
| [麦蕊额度](Project-Map/index.html#data-console/quota) | 同一模拟证书在个股和控制台各发一笔，核对同日累计。覆盖重试、缓存命中、跨日和旧账预留 | 失败重试计数，命中本地不计数。额度不足时不自动换证，其他来源仍可处理。页面和日志不得出现证书内容 |

参考[控制台逻辑](../python/tests/test_data_console.py)、[控制台页面](../python/tests/data_console_smoke.py)及[更新规则](Update-Mechanism/index.html#console)。

<a id="shared"></a>
## 公共操作

- **切换和刷新**。在请求尚未返回时来回切换页面、标的、周期和日期。只允许当前选择的响应更新对应区域。原任务回执和已保存结果能重新找到。
- **显示与操作**。检查宽窗和窄窗、明暗主题、收起与展开、键盘操作、图表提示及滚动。主要数字、单位、日期、缺项原因与关键按钮应可见可达。
- **只读和更新**。仅查看资料时核对没有由该动作引起的外部采集。单独辨认已配置的后台调度。模拟失败时，查看旧数据、最新尝试和缺项是否都能区分。
- **日志与证据**。用请求号对齐阶段、发送、校验、保存与终态。模拟来源晚到时核对实际返回日。避免把密钥、原始正文和私人路径复制进验收材料。
- **文档**。影响功能、字段、来源、计算或流程时，从[项目地图](Project-Map/index.html)打开受影响功能，顺着指标找到本地字段与来源，核对路径、异常分支和链接。按影响复查更新机制、对照和架构图。

<a id="impact"></a>
## 改动后还要看哪些地方

| 本次改变 | 从哪里开始 | 顺带核对的范围 |
|---|---|---|
| 指数日 K、日历、历史年限 | 总览的首次、增量、休市和中断 | 均线、量额版本、三市窗口、观察池背景。统一年限变更再查单股、ETF 起点和控制台历史预览 |
| 股票日行情或股本 | 走势和市值 | 估值、自选列表、行情缺口、控制台股本等待。核对同行原值独立保留 |
| 财报或披露时间 | 财务趋势和估值 | 回看日期、单季计算、下载分项、证书用量和公告定位 |
| ETF 份额、净值、折算 | 单只申赎与事件 | 池中成员与全池合计、有效日、基金规模、折溢价、跟踪表现、同步覆盖和控制台 |
| ETF 持有人、机构或联接脚注 | 报告期和持有人 | 观察池机构占比、机构份额增长、占比变化及缺上期处理 |
| 提交、重试、限额 | 预览和原单结果 | 单只下载、批次占用、轮询恢复、失败计数、来源时限和日志 |
| 公用接口、存储或页面加载 | 受影响的真实调用者 | 版本选择、旧结果、读写隔离、快速切页与重启后的只读重连。按影响核对契约和四页入口 |

具体命令统一查 [README 验证入口](../README.md#验证入口)。异常按[排查指南](Troubleshooting.md)定位。需要独立检查的情形沿用[独审规范](Independent-Code-Review-Policy.md)。
