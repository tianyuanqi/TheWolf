# 数据模型与存储读取规则

<a id="data-reading"></a>

## 1. 阅读说明

本目录于 2026-11-18 整理，2026-12-16 按现有实现补充读取路径。**表中注明时点的存量数字来自原盘点**。本轮只核对代码和文档，未读取工作库或请求行情。当前覆盖请按标的、日期和资料种类在页面核对。

| 想知道什么 | 从这里开始 |
|---|---|
| 一个数字用了哪些原始字段 | [项目地图](Project-Map/index.html) · [指标口径对照](Metric-Comparison/index.html) |
| 同一个标的为什么有多条记录 | [表间关系](System-Architecture/index.html#database) · [读取规则](#common-data-rules) |
| 股票、ETF、指数如何读取 | [正式个股](#stock-current-data) · [单只 ETF 与观察池](#etf-query-data) · [四指数现行与历史版本](#index-data) |
| 一次更新补了什么 | [控制台记录](#console-data) · [更新机制](Update-Mechanism/index.html) · [异常排查](Troubleshooting.md) |

| 本文标记 | 表示什么 | 不代表什么 |
|---|---|---|
| 已实现（限定范围） | 有现存保存／计算／读取实现；逐项注明已交付对象与覆盖 | 任意标的、全部历史、后续来源或新页面均已可用 |
| 样本／历史保全 | 保存过固定资料或旧版本，可按原身份核对 | 已正式准入、存在当前发布或已获用户验收 |
| 已确认要求、待实现 | 用户已确认相关业务要求，当前实现尚不齐备 | 取数、开发或迁移已授权 |
| 待定／未见已实现 | 缺具体口径或本次依据未发现结构化实现 | 数据不存在于任何原件，也不是自动新增的开发任务 |

这些是文档中的实现说明，**不是另一套来源状态**。来源四种状态及条件只在[来源清单](Data-Sources-V0.1.md#数据源清单)维护；当前授权、进度和待处理行动只见[status](status.md)，用户验收沿用其历史记录。

先查[目录总览](#data-catalog)，再查具体字段的含义、粒度、时间、保存位置、读取与限制。目录ID如`stock.market_cap`仅用于文档引用，不是新增表列、接口字段或程序枚举；同一项的字段定义只在对应章节维护。表内`stocks[].groups[capital].fields[market_cap]`等是解码后的业务路径，方括号表示按ID／key选项，不是SQLite列名。

每项数据须能区分原件已保存、结构化已保存、已发布可读三个事实。源码有适配器不证明库中有值；原件存在不证明已经提取；字段有值不消除来源与时间限制。覆盖记录分别注明标的、日期／报告期、有效日期数与版本数；起止日不证明中间连续，历史事实行数不等于当前有效日期数。后续只随受影响的数据接入或模型变化更新对应项，并保留盘点时点；本目录不维护任务进度。

<a id="common-data-rules"></a>

## 2. 通用数据规则

### 身份、时间和字段载体

| 项目 | 当前规则与定位 |
|---|---|
| 标的身份 | `instrument.id`连接事实；`kind/exchange/code/name`是基础登记。上一轮盘点发现股票及ETF部分登记列为空，资料另在股票包或ETF配置中；目前不是完整的统一证券主数据。公司与上市证券的独立关系未由此表自动实现。 |
| 日度事实 | 价格粒度为标的＋日期＋行版本；日指标为标的＋日期＋指标＋行版本。`row_version`固定数值、单位等内容；投影另保留来源等元数据，发布固定具体投影。 |
| 所属日期／期间 | 交易日期、报告期末、事件发生／生效日分别解释；美债`trade_date`为美国当地观察日。周期累计值不改称单季度值，观察日股本不自动成为历史生效股本。 |
| 公布、取得、确认和版本 | `source_observation`保存公布／取得信息；股票样本`Source`、ETF报告和证据另带对应日期、确认及版本。报告期末不等于公开日，取得时间不能补造未知公布时间，后来取得的历史不证明当时可知。 |
| 精度与缺失 | 数值事实使用十进制TEXT，计算用Decimal，来源原精度与展示舍入分开。`daily_metric`空值必须带`missing_reason`；ETF当前输入也可能直接缺少某项字段。股票`Fact.state`区分`verified/source_only/source_missing/not_disclosed/not_applicable/not_adapted`，旧标签不构成本轮重验。 |
| 股票资料字段 | 样本`Fact`含`key/label/value/unit/period/source_id/basis/state`；来源含`id/publisher/url/retrieved_at/published_at/period/locator/media_type`。旧公布时间空字符串仍表示未知，不补时刻；非价格字段保存在文档内容图中。 |
| ETF日指标来源 | `Source`含`object_id/publisher/channel/url/retrieved_at/published_at/locator/original_unit/precision`；每项输入另有归属日与规范单位。原件、来源观察和行版本不是同一个身份。 |
| 派生结果 | 保存／查询原值与保存计算结果分开。目录注明输入、公式代码和限制；新ETF展示现算与受保护的旧信号／档案并存，不将当前重算称为过去的结论。 |

物理列、键和约束以[SQL定义](../python/src/pmi/market_data/storage/schema.py)为准；关系与校验分工见[架构数据关系](Architecture-V0.1.md#data-relationships)。来源与保留的统一边界见[业务约束](Business-Constraints.md)。美债原件释放是已确认的特例，事实仍有来源身份不代表旧原件仍可回读。

以下11条及迁移段落保留原定稿；其中“本轮”指当时迁移，不能覆盖后续已确认的美债更新／保留决定。

### 存储与读取规则（一页版，2026-11-07定稿）

以下是用户确认的目标规则，数据库选择已确认为单个SQLite；已完成导入核对、恢复和只读日常切换，旧运行读取已退役；迁移时保留的旧目录已按11-12授权清理，当前SQLite、库外原件及固定引用保持，范围见[清理记录](archive/status-log/2026-11.md#project-legacy-cleanup-20261112)；2026-11-10本人已验收通过并确认加载时间符合预期。本人已于11-08批准按方案实施，方案独审已通过，实施与最终验证门槛见[任务书](tasks/TASK-20261107-storage-read-baseline.md)。先覆盖关注池，结构按全市场可扩展设计；基准规模为6000股票＋1500ETF、各2500日，不代表已准入这些来源或拥有这些历史。

1. **行情按行入库。** 事实主键为标的身份＋交易日期＋行版本；JSON可存元数据，不再承载行情数值快照。发布版本引用行版本，不能以每次发布复制多年事实来实现版本。
2. **十进制原精度。** 价格、成交额保留官方精度、单位及不复权原值。SQLite用十进制TEXT，后端用Decimal；禁止转REAL或浮点运算。缺失、撤回、不支持与真实零分开，原精度不得被展示舍入覆盖。
3. **原件按内容去重。** 原始响应、PDF以内容指纹寻址，同字节只存一份；数据库保存来源、获取时间、指纹与引用。相同内容的多次获取保留各自观察记录。
4. **修订只追加变化行。** 新发布仅追加变化事实及必要引用/元数据，旧行不可覆盖。每行可直接或经固定外键追溯来源、发布时间、获取时间、版本；未知发布时间明确为空，不用获取时间补造。回溯取得不等于历史当时可知。
5. **复权另存。** 分红送转等事件及因子独立带来源和版本；前后复权按指定事件/因子版本由后端按需计算，不作为来源事实或覆盖不复权价格。
6. **ETF日指标独立。** 份额、净值等按标的＋日期＋指标＋版本保存，各自绑定来源、单位、时间与缺失状态；一项更正不连带改写其他指标。分析仍须显式选定固定输入组合。
7. **页面只读库。** 在一致只读事务内固定发布版本，按标的和日期范围取有效行；不读原件、不重放旧JSON快照。旧报告固定版本仍可解析；仅“查看证据”读取获准的原件并核验指纹/归属。
8. **校验前移。** 来源、身份、精度、完整性、时间和发布一致性在写入/发布边界完成，失败不得发布；普通读取不再逐文件重验。另设定期完整性检查并记录结果，损坏明确报错/隔离，不能静默修复；接口权限和参数检查仍保留。
9. **按需返回、按版本缓存。** 图表只取所需范围及计算必需的前置窗口，不附带多年全量历史和原件。响应带固定版本；轻量检查是否更新，缓存键含数据范围、输入版本、公式、参数和复权口径，防止串用。
10. **派生结果现算。** 涨跌幅、均线、周月K由后端基于固定输入现算，用有上限的进程内缓存；已引用的历史信号/计算依据继续保留，不用现算结果冒充过去的结论。
11. **单写者与保留。** 仅后端更新任务批量写入并原子发布；操作账本、旧版本分活动与历史管理，超期压缩/归档，保留指纹目录和可恢复引用。未结束操作、未核销额度、被报告引用的原件/输入及笔记不自动清理；本轮保持原数据与旧版本，恢复步骤见架构；清理周期尚未批准，不自动压缩、归档或删除。

2026-11 迁移阶段采用一次性脚本导入，按对象核对条数、内容指纹及引用关系，验证备份恢复后删除旧读取路径；不做兼容层、不长期保留双存储。当时删除旧读取代码并保留旧数据；其后旧目录清理按本人11-12明确授权执行，不能由此删除当前库内历史版本。当时先做方案独审，备份、核对、恢复与代码独审通过后切换。迁移期间采集和定时更新保持关闭。现行任务条件见[更新机制](Update-Mechanism/index.html)。阶段性能门槛归[PRD §3](PRD-V0.1.md#3-可观察结果与边界)，数据库测试不能替代首页端到端验收。

### 指数与个股口径

本节于2026-11-16从来源清单归并既有字段定义与限制，不改变金融口径或来源准入。来源选择、来源状态及取数流程统一见[取数规范与唯一清单](Data-Sources-V0.1.md#数据源清单)；本节只解释字段和计算限制，实际授权与当前行动归status。当时保留的样本源码位于`codex/multi-asset-query`工作区的`stock_query/types.py`、`model.py`及`writer.py`，当时未提交，不能只按当时的分支 HEAD 重现。正式个股查询另见[现行读取路径](#stock-current-data)。

<a id="data-catalog"></a>

## 3. 数据目录总览

下表保留 2026-11-18 整理前的盘点快照。表内“当前发布”指该次盘点选中的版本。后续功能见[正式个股](#stock-current-data)、[单只 ETF](#etf-query-data)、[指数](#index-data)和[控制台](#console-data)。

| 数据域／入口 | 实际保存与覆盖快照 | 读取和实现边界 | 来源行 |
|---|---|---|---|
| [个股](#stock-data) | 蔚蓝锂芯002245.SZ、招商银行600036.SH、宝钢股份600019.SH；两份股票资料包；各727个行情日期，2023-11-06—2026-11-05；非价格范围见分项 | **样本／历史保全**：两包`unaccepted`，盘点时旧股票资料包无正式发布；库内某标的包含其他历史行版本，不能按行数算覆盖。原股票功能未验收 | R4—R7b |
| [ETF](#etf-data) | 510300五项日指标328日，2025-07-09—2026-11-13；510050／510500／512100各321日，2025-07-18—2026-11-13；四只两期机构汇总及旧报告版本 | **已实现（限定范围）**：大资金动向固定发布；1291个标的日期组合不等于1291个市场日期。12 月单只 ETF 查询另见[§5.7](#etf-query-data) | R9a—R11；新增持有人明细限制见R12 |
| [指数](#index-data) | 六指数历史价格；四个总览指数全库日期2023-10-30—2026-11-05，盘点当前发布为2023-11-06—2026-11-05；沪深300／中证1000保存至2026-10-28 | 四个总览指数**已实现**；另外两者是有历史事实、当前完整交付依据仍待核，不能由旧发布或适配登记提升来源状态；成分／权重另列缺口 | R1a—R2b |
| [市场成交额](#market-data) | 沪深北分项及旧沪深两市分项；三市盘点当前覆盖2023-11-06—2026-11-05 | **已实现（限定范围）**：按固定市场范围读取，三市与两市不能互换补缺 | R3a—R3c |
| [美债](#treasury-data) | 10年／30年各9224个观察日期，1990-01-02—2026-11-16；30年含994条停发空值；已知缺行另列 | **已实现（本地事实／日更）**：无正式详情页；保留原验收及待核边界，不按盘点重新认定来源长期可用 | R8a—R8b |
| [其他品种](#deferred-data) | 既有少量调研／样本资料 | **暂缓范围的历史资料**；本次未发现工作库正式事实输入，不据调研建立新身份或启用来源 | R13—R17 |

来源行均指[唯一清单](Data-Sources-V0.1.md#数据源清单)，上表不复制其状态和许可条件。原11-16美债首批18,446条是当批交付数字，后续日更与本次引用的盘点数字分别保留，不能改写原批结论。

<a id="stock-data"></a>

## 4. 个股数据

<a id="stock-current-data"></a>

### 正式页面读取路径

当前标的查询通过 [StockRepository](../python/src/pmi/market_data/stock_lookup/repository.py) 读取工作库。股票资料按 `state` 的域和键选中 `revision`，再从 `document` 还原。下表用键名前缀帮助找记录，完整选择条件见[个股读取器](../python/src/pmi/market_data/stock_lookup/structured_view.py)。

| 页面内容 | 本地定位 | 选取条件 |
|---|---|---|
| 搜索、自选和最近浏览 | `catalog`、`favorites`、`recent` | 核对市场与证券身份。目录入选、个人收藏和已下载资料分开 |
| 日行情和量额 | `api-prices`、`price-segment`、`price-gap` | 按证券、行情口径与交易日选已发布结果或可用分段。现行 `price-gap` 记录未完成进度，同版同口径的上市及停牌凭据可核对日历，摘要或旧回执中的日期不能代替行情分段 |
| 当日股本与市值 | `api-total-shares:{证券}:{日期}` 和同日未复权收盘 | 按交易所原始单位换为股。已核实的当日可以独立使用，不能从上一日补股本。见[市值溯源](Project-Map/index.html#metric/stock-cap/display) |
| 财务与估值 | `api-mairui`、`api-finance`、`api-finance-observations`、`api-finance-results`、`api-links` | 核对报告期、披露时间和输入版本。收盘回看使用当时可知的材料，行业表的来源值单列 |
| 经营与行业 | `api-f10-business`、`api-business` 和[同行共享资料](Architecture-V0.1.md#stock-query-peer-data-path) | 分项按报告期、维度取值。行业对比按行业和行情日或报告期选批次，不用个股页重算值替换 |

[个股存储说明](Architecture-V0.1.md#stock-query-structured-db-read) · [市值对照](Metric-Comparison/index.html#cap) · [当前来源](Data-Sources-V0.1.md#stock-query-page-sources)

### 固定资料包的历史口径

以下原始盘点属于三只固定样本。字段与粒度按现有资料包整理，不把它们提升为已确认的正式股票查询口径。盘点时保留的股票类型／计算／写入代码在`codex/multi-asset-query`工作区的`python/src/pmi/market_data/stock_query/{types,model,writer}.py`，未提交文件不能只凭分支HEAD复现；本工作区可核对[历史导入器的stock方法](../tools/migrations/import_legacy.py)、[事实适配](../python/src/pmi/market_data/storage/facts.py)及[文档解码](../python/src/pmi/market_data/storage/documents.py)。不复制另一工作区源码或恢复页面。

旧资料包非价格字段的保存位置默认是`document → node/node_edge → stocks[]`，按固定资料包ID解码。包内`source_id`关联该包`sources[]`，不宣称每个非价格字段都已独立进入`row_provenance`。下面各表共同继承这些来源、版本和读取限制。

### 4.1 基本资料与身份

| 目录ID | 已存字段与含义 | 粒度、覆盖及缺口 |
|---|---|---|
| `stock.identity` | `id/name/currency/description`及`limitations`；`price_source_id`指行情来源 | 每只股票／资料包版本；简介为当时来源自述，只有2026-11-06取得的概况。`instrument`仅作身份索引；不能推定公司历史、更名、上市状态、拼音已齐备。全市场搜索另读统一库中 stock-lookup-v1 的 catalog 版本，保存交易所、代码、简称、观察日期和三市校验输入的指纹；不以三只样本推算覆盖 |
| `stock.profile_reference` | `groups[profile-source].fields[profile-reference]`，附来源引用 | 当前为有引用的`source_missing`，不是有值的概况事实；不将空值补成描述或数值 |

### 4.2 行情与量额

| 目录ID | 业务字段 → 实际保存 | 单位与粒度 | 读取与限制 |
|---|---|---|---|
| `stock.price` | `date/open/high/low/close` → `price_row.trade_date/opening/high/low/closing`，经`price_projection`还原 | 每股人民币元、不复权、2位；股票＋交易日＋版本 | 此处为历史样本映射。正式个股使用 `api-prices` 已发布行情、`price-segment` 分段和 `price-gap` 待补记录，按同口径区分已存与已发布 |
| `stock.volume`、`stock.amount` | `volume/amount` → `price_row.volume/amount` | 股／元；同一日行情行 | 来源换算与范围见下方既有口径；不能与ETF份额、指数点混用 |

### 4.3 市值、股本与来源估值

`valuation.date` 是估值实际使用的收盘日。当前页可用已核实的目标日成交，新订单的计划日期和仅作为历史补入的更晚日期都不能替代该成交日。历史回看只用已发布行情。未核实目标日的分段行情仅供参考，市值和倍数留空。若目标日收盘与同日股本均已核实，更早日期有缺口不阻断当天市值计算。沪深北个股的结构化详情中，`valuation.shares` 为交易所公布的该证券当日总股数（股）。页头 `valuation.cap` 为该股数乘同日未复权收盘价（元），PE、PB、PS 共用这个未舍入金额。`share_note` 和 `cap_note` 记录来源或缺项。原接口的可选 `a_share_cap` 和 `a_share_note` 仍只表达有独立 A 股数量依据的市值。行业表的市值、排名和中值读同花顺 F10 批次。[页头市值定义](PRD-V0.1.md#stock-query-a-price-cap) · [股本依据](Data-Sources-V0.1.md#stock-query-exchange-total-shares)

下列四项为 2026-11-05 的来源样本，保存于 `groups[capital].fields[]`，粒度为股票、来源观察日与资料包版本，标记为 `source_only`。来源依据为 R5。

| 目录ID | 字段key | 含义／单位 | 主要限制 |
|---|---|---|---|
| `stock.market_cap` | `market_cap` | 总市值／元 | 保存来源口径；A/H股本范围仍待核，不足以支持历史市值曲线 |
| `stock.total_shares` | `total_shares` | 总股本／股 | 观察日记录不是完整历史生效股本 |
| `stock.float_shares` | `float_shares` | A股流通股本／股 | 不等于自由流通股 |
| `stock.pb_source` | `pb_source` | 来源PB-MRQ／倍 | 与本地派生值区分，不能用舍入后BPS强行核对 |

### 4.4 财务报告

保存于`groups[finance-报告期末].fields[]`，按股票＋报告期＋资料版本区分。除ROE外，以下五项有2025-09-30、2025-12-31、2026-06-30、2026-09-30四期；保留`source_only`，来源R6a。`period`是报告期末，累计与期末含义分别如下。

| 目录ID | 实际key前缀 | 数值含义／单位 |
|---|---|---|
| `stock.revenue` | `revenue-` | 累计营业收入／元 |
| `stock.parent_profit` | `profit-` | 累计归母净利润／元 |
| `stock.operating_cashflow` | `cashflow-` | 合并累计经营现金流／元，与归母口径不同 |
| `stock.eps` | `eps-` | 累计基本每股收益／元每股 |
| `stock.bps` | `bps-` | 期末每股净资产／元每股 |
| `stock.roe` | `roe-` | 仅2026三季样本；保留报告期间加权／银行年化普通股口径及原`verified`标签，单位%；来源R6b，不推定其余三期有值 |

上述样本仅覆盖表内字段及所列期间。扣非利润、销售净利率／毛利率、每股经营现金流及完整单季度序列的实际覆盖仍需逐项核对。[三项金额的单季度取值规则](PRD-V0.1.md#stock-query-quarter-amounts)见财务趋势需求。历史当时可知的财务版本不足，不能据这些样本计算历史估值分位。

### 4.5 主营业务与分部

`stock.business`保存于`business[]`：`name`原分类名、`revenue`收入、`denominator`同口径分母、`scope`范围说明、`period`期间、`source_id`来源。收入和分母样本已换算元，币种关联股票资料；按股票＋报告期间＋分类项目＋资料版本解释。三个样本均为2026上半年，分别有4／3／6条已列项目；不把项目数或合计当作完整三维度披露证明。来源R7a。

**结构化个股页（12-02）。** `api-f10-business:<证券>` 按报告类型保存当前可展示的接口版本，关联返回的报告期、来源和原始响应指纹。收入明细中 `amount` 为人民币元，接口原始占比小数在展示数据中换算成百分数。可选的 `source_totals` 按维度提供接口合计。旧样本与对应财报版本继续可读。[经营分析规则](PRD-V0.1.md#stock-query-business-requirements)

### 4.6 股东与持股

| 目录ID | 已存字段与位置 | 覆盖与限制 |
|---|---|---|
| `stock.holders` | `groups[holders]`，`holder-1`至`holder-10`：披露姓名为label，股数为value，报告期／来源随Fact保存 | 三只2026-09-30期末各10条样本；编号是该报告行标识，不是跨期稳定主体ID。名义持有人不穿透成机构合计 |
| `stock.holder_counts` | `groups[holder-counts]`中的`holder-count`；招商银行另有`holder-count-a/holder-count-h` | 期末户数／户；银行总数含A＋H，不解释为每日人数 |
| `stock.institution_holding` | 保留计算模型中`not_adapted`缺失说明 | 机构分类、去重及分母未适配，不输出机构比例；来源R7a不因此扩围 |

### 4.7 分红与资本事件

现行单股下载使用 `api-finance:<证券>` 保存版本化披露值，`api-finance-observations:<证券>` 追加同版回执变化和观察时刻。测算指针 `api-finance-results:<证券>` 分别引用当前与历史收盘结果。测算内容保留规则、公式、输入版本、单季、TTM 和计算时间。分红事件与现金及股数折算覆盖分别存于 `api-dividends:<证券>`。本地已核实的来源补列沿用 `verified-finance/<证券>.json`。其中 `statement_columns` 的每项指定证券、报告期、实际所属期、披露日、正式链接、表名、列名、合并范围、币种、科目、单位和数值，区分当期、比较列和直接单季。分红凭据 `distribution_coverage` 分现金（`cash`）和股数折算（`adjustments`），每类注明证券、A 股、人民币、起止日期、公开日、来源及明确的 `complete: true`；有时分的用 `published_time`。完整清单的每项保存事件 ID、除息／生效日、实施来源及每十股税前现金或股数折算因子。清单也可按报告期与除息日定位本地麦蕊实施金额。只有日期范围或空列表仍属覆盖待补。

以下为原有固定样本的模型。

`stock.dividends`位于`groups[dividend-inputs]`：`dividend-cash-除息日`保存已实施普通股税前每股现金（元/股），`share-factor-日期`保存样本股数折算（股/原股）；`dividend-coverage`及`adjustment-coverage`是有范围的覆盖依据，不是金额。宝钢另有`distribution-eligible-shares`。`events[]`含`id/title/kind/state/published_at/occurred_at/description/source_id`，在样本中承载分红公告／实施事件；详细登记、除息、发放信息可能在原文或描述中，不宣称均已成为独立数据库列。

实施目录自2025-01-01，已核现金及折算范围沿用下方既有口径；来源R7a。`stock.capital_events`中的完整回购、融资及价格复权因子历史仍未适配，已有股数折算不能替代。新事件粒度及独立字段按具体需求确定，不在本次文档整理预定表结构。

### 4.8 板块关系、收藏与派生结果

| 目录ID | 当前形态 | 复用或待定边界 |
|---|---|---|
| `stock.sector_membership` | 股票详情读取已保存的 F10 三级路径、指定表成员及来源版本。首个实际批次为蔚蓝锂芯所属的锂电池行业 | 沿[行业需求](PRD-V0.1.md#stock-query-peer-requirements)及[确认版架构](Architecture-V0.1.md#stock-query-peer-data-path)；观察时间不冒充历史生效日，分部收入／原型同行不替代F10成员 |
| `stock.peer_comparison` | 按行业读同一版本的 F10 来源值、名次和中值。锂电池行业已保存 2026-11-20 行情，电池化学品行业已保存 2026-11-26 行情，两行业的财务组均为 2026-09-30。各批次保留来源有效家数和缺值 | 公司指标与行业批次分别保存，行情日与报告期分开，固定成员及指标版本；字段和历史取样边界只见[来源R18b](Data-Sources-V0.1.md#stock-query-peer-sources)，不自动覆盖财务趋势八项或单季度 |
| `stock.favorites` | 正式股票和 ETF 自选保存在 SQLite 的 stock-lookup-v1 域，favorites 与 recent 分开保存 | 浏览器存储仅用于早期原型。正式保存边界见[收藏需求](PRD-V0.1.md#stock-query-favorites-requirements) |
| `stock.valuation` | 结构化详情以实际收盘日的同股股数计算市值。当前趋势与 PE、PB、PS 分母引用 `api-finance-results` 的同一当前版本，历史使用对应收盘可知版本。缺分母逐项标明。补充利润分配依据绑定原报告版本与公开日 | 派生倍数按[正式估值口径](PRD-V0.1.md#stock-query-valuation-periods)逐卡处理，旧样本留存原版本 |

### 个股字段及派生口径

以下记录三只已有样本的含义及局限，不把`source_only`升为已验证。价格已按行关联来源，非价格资料仍在不可变文档中；`Fact`保留期间、单位、口径与状态，`Source`保留URL及原件定位。主库迁移未将全部财务变成`daily_metric`；未知公布时刻为空，旧类型空字符串也不由获取时间补造。

| 字段组 | 既有口径与限制 |
|---|---|
| 日四价、量额 | 不复权人民币价格保留2位；东财日K用`klt=101/fqt=0`，成交手数×100为股，成交额为元；停牌不凭缺行推定，完整复权与资本事件历史未准入。 |
| 市值、股本、PB | `RPT_VALUEANALYSIS_DET`为供应商观察日记录，不是历史生效股本；总市值按A股价格及总股本算，多市场股份范围待核，招商银行A/H范围须分别确认。流通股不等于自由流通股；PB为来源倍数，不能以舍入后BPS强行核对，银行普通股净资产范围另核。 |
| 财务原值 | `RPT_F10_FINANCE_MAINFINADATA`：营业收入`TOTALOPERATEREVE`、归母利润`PARENTNETPROFIT`为元、报告累计值；基本每股收益`EPSJB`为累计元/股，`BPS`为期末元/股。`xjllbAjaxNew`的`NETCASH_OPERATE`为合并累计经营现金流，范围不同于归母利润。四期仍为来源口径，不宣称已逐项与报告核完。 |
| ROE、主营／分部 | ROE沿用报告的期间加权原口径，不把银行和非银行期间说明混用。分部收入换算为元，银行用净收入构成；分母须同报告、期间和维度，保留抵销及部分覆盖，不跨维度相加。最大已列示业务占比只对已列项目计算，不推断未披露排名。 |
| 股东资料 | 十大股东为披露期末股数，名义持有人不穿透为机构合计；户数为期末普通股户数，招商银行总数含A＋H，分列户数不是每日人数。机构持仓分类、去重和分母未适配，`not_adapted`不输出比例。 |
| 分红与股数折算 | 只纳入已实施普通股税前每股现金，排除优先股与仅计划；方案、登记、除息、发放日分开。蔚蓝锂芯股数折算为股/原股，不等于完整价格复权因子；宝钢2026-06-18参与分配股本扣回购专户，但不据此摊薄实际每股获配现金。目录缺记录不等于无事件，覆盖标记只证明固定样本范围。 |
| 公司概况、提示 | 概况是公司／来源自述，`profile-reference`为有引用的`source_missing`项，不伪造数值。利润／现金流正负和实施状态提示继承输入证据，不是综合评级；未触发提示不表示安全。 |
| 股息率、PE／PS | 过去12个月股息率按除息日纳入已实施税前现金，折算至估值日每股，除该日不复权收盘；缺实施或折算覆盖则不计算。PE／PS为市值÷相应TTM，当前样本固定2025全年＋2026前三季−2025前三季；PE分母非正不适用，输入仍为来源口径。没有历史财务可知版本，不计算历史时点估值／分位。 |

Tushare已因积分门槛排除；以下仅保留此前的口径比较记录，未改变现有字段或公式。其[daily说明](https://tushare.pro/document/2?doc_id=27)的量为手、额为千元，停牌不出行，昨收／涨跌幅使用除权昨收，另有盘后量额；不能因四价同名就宣称量额范围完全一致。[daily_basic说明](https://tushare.pro/document/2?doc_id=32)的股本为万股、市值为万元，股息率的报告期筛选与本项目不同，不可直接代替本地股息率；银行权益口径、历史事件与上游独立性当时未核实，随本源排除不再作为准入待办。此前仅查说明，没有请求数据。

已有样本覆盖定位：日线截至2026-11-05，估值仅该观察点；财务四期见来源清单。三只最新季报均为2026三季，公布日依次10-26、10-31、10-28；中报公布日依次08-18、08-29、08-22；实施目录自2025-01-01，已核现金最早依次2026-05-21、01-16、06-25。公司概况只有2026-11-06取得的当时记录，不是历史档案。原样本`verified`是既存证据状态，无统一独立核对时间戳，不能当作本轮重验或用户验收。

周／月四价按自然周／月聚合首开、最高、最低、末收，未结束周期标明；均线为相应周期收盘算术平均，量额先求周期和再求相应均量／均额，样本不足或输入缺失保持空。相邻周期涨跌幅用上一适用周期收盘；5／20／60日用相应交易日基准，近一年用一年前对应日之前最近交易日，不是年初以来。均继承固定输入版本和来源状态，不额外获得历史或许可证据；沪深300、中证1000有价格登记不代表完整走势功能已接入。公式继续以[价格公式](../python/src/pmi/market_data/price_formulas.py)、[指数计算](../python/src/pmi/market_data/index_calculations.py)、[范围计算](../python/src/pmi/market_data/range_calculations.py)、[量额计算](../python/src/pmi/market_data/activity/calculations.py)及保留个股`model.py`为准。

<a id="etf-data"></a>

## 5. ETF数据

§5.1—5.6 记录大资金动向的固定发布和历史盘点，§5.7 记录单只 ETF 资料和共用日值选取。大资金动向的金融规则归[ETF需求](tasks/ETF-Requirements-Draft-20261105.md)。写入定位为[Store.put_json／publish](../python/src/pmi/market_data/storage/etf_store.py)，字段类型见[model](../python/src/pmi/market_data/etf_flow/model.py)。普通读取经 `input_window`、[Repository](../python/src/pmi/market_data/etf_flow/repository.py)及[view](../python/src/pmi/market_data/etf_flow/view.py)。接口结构见[OpenAPI](../contracts/openapi.yaml)。

### 5.1 基本资料与跟踪关系

`etf.identity`随不可变配置／观察池版本保存：`Member.id/code/name/manager/exchange/tracking_index/index_id/group/enabled_date/disabled_date/basis`。`basis`保留URL、报告日期、公开日及定位；池版本另有生效日、确认时间、确认记录与变更说明。`index_id`可空；文本跟踪指数不证明已接入该指数行情或成分数据。`instrument`四只ETF在盘点时代码／名称／交易所列为空，不能只查此表生成完整基金目录。

<a id="etf-daily-data"></a>

### 5.2 日度份额、净值、价格和量额

下表五项属于固定发布的**已实现（限定覆盖）**范围。该路径的每项按ETF＋基金交易日＋指标＋行版本保存在`daily_metric`，`metric_projection`保留字段元数据；`input_assembly/input_field`固定同日输入组合。输入字段含`value/date/unit/source`，各项来源独立，不借相邻日或其他指标补缺。

| 目录ID／metric | 数值含义与规范单位 | 来源原精度／换算 | 来源行 |
|---|---|---|---|
| `etf.shares`／`shares` | 日终总份额／份 | 0.01万份原值乘10000，不制造更细来源精度 | R9a |
| `etf.nav`／`nav` | 归属日单位净值／元每份 | 4位；不替换为累计或前日净值 | R9b |
| `etf.close`／`close` | 未复权收盘／元每份 | 3位；当前只接收盘，不推定开高低齐备 | R9c |
| `etf.volume`／`volume` | 成交量／份 | 0.01万份乘10000 | R9d |
| `etf.turnover`／`turnover` | 成交额／元 | 0.01万元乘10000；不等于净流入 | R9d |

覆盖及缺口见[目录总览](#data-catalog)。当前输入解析器允许缺少某项字段，不用0生成完整输入；通用指标表支持空值原因不代表ETF解析器接受任意空值。来源公布／取得时间、原单位及精度随字段元数据和来源观察保留，未知公布时间保持空。份额变化与净申赎估算通过固定输入现算，不是投资组合调仓事实。

<a id="etf-holder-data"></a>

### 5.3 ETF持有人及机构汇总

`etf.holder_report`表示“谁持有ETF份额”。报告通过`event(kind=holder_reports)`索引，正文在`document/node/node_edge`中；按基金＋报告期＋明确修订ID保存，**不是按日持仓表**。字段及校验实现见[HolderReport／ReportHolder](../python/src/pmi/market_data/etf_flow/holders.py)和[InstitutionHolding](../python/src/pmi/market_data/etf_flow/institutions.py)。

| 字段组／目录ID | 已存字段 | 含义、单位及边界 |
|---|---|---|
| 报告身份 | `id/member_id/label/report_date/published_date/version/source_id/locator` | 报告期末与该版公开日分开，未知公开日不可选择为已知信息 |
| 分母与完整性 | `total_shares/denominator_basis/completeness` | 同期份额／份；完整性指明细披露，不从日度份额推断报告分母 |
| 历史关系 | `previous_report_id/supersedes/comparable/comparability_basis` | 指定比较报告版本及同一期更正；上期缺失或不可比时不擅换另一版 |
| `etf.holder_rows` | `rows[].subject_id/name/shares/identity_confirmed/identity_basis/identity_source_id/classification/classification_basis/classification_source_id` | 主体、披露原名、持有份额／份及身份／归类证据；未确认不按姓名猜分类 |
| `etf.institution` | `institution.shares/status/source_id/locator/comparable/comparability_basis` | 全部机构汇总／份及独立证据；报告机构栏与联接栏的包含关系按原件核对，不从前十或国家队推断，不把归并前各项都称作独立数据库列 |

**覆盖快照：** 四只均有2025年报与2026中报机构汇总，来源R10a—R10c；库内12个报告文档版本包含510300旧报告及同一期修订，不能按12计算独立报告期数。510300保留2024年报、2025中报、2025年报的部分旧十大资料；2026中报及其余三只本批报告没有已保存的完整十大行，空明细不表示无人持有。旧`disclosures`与国家队解释保留；`.15`新增明细范围继续按R12暂缓。

读取由固定ETF发布、成员、观察日及报告修订ID共同限定。主view提供摘要／目录，现有`etfFlowHolderReport`接口按需读明细；比例与变化由后端计算，旧接口不因目录整理改变。

### 5.4 ETF投资组合持仓

`etf.portfolio_positions` 是 11-18 盘点中“ETF 持有哪些证券”的目录项。当时四只 ETF 的大资金动向只接入了持有人等资料，投资组合列为缺口。12 月接入的单只 ETF 查询可按观察日和报告期读取已披露重仓、资产配置及行业分布。报告只披露部分持仓时保留原分组和范围。[标的查询中的组合事实](#etf-query-data)

### 5.5 折算、分红及其他事件

`etf.adjustments`使用`adjustment`及文档元数据：`member_id/kind/start/end/factor/tail/source_ids/confirmed_at/confirmation`。普通区间或调整日、倍率与尾差分别有证据；未知不填倍率1或尾差0，来源R11，仅覆盖已交付窗口。

`etf.events`保存`id/member_ids/subjects/occurred_start/occurred_end/published_date/description/source_id/locator`，由`event(kind=events)`索引，正文仍在文档中。发生日、公开日与确认时间分开；不是完整基金资本事件数据库。原始响应／报告仍按既有保留政策处理。

### 5.6 派生计算及市场背景

`etf.flow`的份额变化、净申赎估算、5／20／60日累计以及`etf.institution`占比／比较，依赖固定日指标、折算、配置、报告及同口径分母，公式见[calculation](../python/src/pmi/market_data/etf_flow/calculation.py)、[institutions](../python/src/pmi/market_data/etf_flow/institutions.py)及需求附件，不新增一份来源定义。新view按范围现算；旧信号与重算档案作为历史依据保留，不能把全部结果称为永久日度事实。

市场背景复用[context](../python/src/pmi/market_data/etf_flow/context.py)中的固定指数／市场版本；日值与背景可有不同截止日。原盘点中的 11-13 仅指当次 ETF 日度资料。异常阈值待确认的原结论保持，目录不赋予默认参数。

<a id="etf-query-data"></a>

### 5.7 标的查询中的沪深场内 ETF

全市场目录 `etf-catalog` 保存核对日期、完整性和按交易所区分的基金代码、简称、上市日期及来源提供的别名。搜索同时使用本地基金档案里已知的基金全称。自选和最近浏览沿用股票的本地记录。

用户首次点击单只基金的下载按钮后，查询服务可在 `etf_query_fact` 追加日值、权益事件、投资组合、持有人结构、公告及基金档案。每笔记录区分基金、数据归属日或报告期、可知日、来源、字段值及版本，并关联取得的原件。行情按字段补缺。深市场内行情的 `price_reference` 保存原表有效前收，缺少该可选字段不会触发重复下载。收盘更正时，前版参考价失效。新版明示同一参考价也随新收盘保存。详情和自选按可知日及追加序号选定收盘。旧记录漏存前收或曾单独补写时，核对该条[本地原件](../python/src/pmi/market_data/etf_query/szse_daily.py)的基金、日期和收盘，匹配后才采用前收，沿用原可知日，读取时不回写。手动补缺只检查当前收盘及其后同一版本的行情原件，包括去重后仅存成交量等字段的记录。补读与下载使用同一套高低价检查，不能用未通过检查的行情恢复前收。以提供前收的原件可知日为准。更新和入库去重都排除收盘错配的旧补写，保留其余字段和原指纹链。定期报告可从所选观察日回看当时可见的版本。报告保留资产金额和权重的分母、持仓披露范围以及机构与个人各自的披露依据。复算结果由本地服务生成。[接入字段和覆盖](Data-Sources-V0.1.md#stock-query-etf-detail-sources) · [查询实现](../python/src/pmi/market_data/etf_query/view.py)

单只 ETF 的沪市日 K、管理人净值、交易所单位净值和深市申赎清单使用独立记录类型。`etf_query_acquisition` 关联实际取得时间，旧资料沿用各自已存的凭据。`etf_query_segment` 按基金、来源和分段起点保存核对时间及已见日期键，`etf_query_gap` 记录该段仍缺的字段和日期。每段最后一批与该段进度在同一事务发布。事实按原值及版本去重，原始响应沿用统一原件池。来源没有公布披露日期时，首次取得日期作为保守的可知日。

查询响应按日给出折算核验或估算状态、收益估算标记和缺项原因。各累计窗口记录有效天数、目标天数、估算日期、可合计币种及实际区间。报告对现金分配和份额折算的证据分别保存。小计及收益曲线随观察日读取本地版本重新计算。[计算口径](PRD-V0.1.md#stock-query-etf-share-flow)

[单只事实表](../python/src/pmi/market_data/etf_query/download.py)以 `ordinal` 为主键，`fund` 与 `fingerprint` 组合唯一。按 `kind` 区分事实，`as_of` 与 `public_day` 分别表示资料归属日和可知日。读数还要核对 `source`、`payload` 和可用的 `original_id`。例如份额、净值和公告证据可来自不同记录。

[观察池读取器](../python/src/pmi/market_data/etf_flow/shared.py)能复用单只基金资料。成员身份按发布名单的交易所和代码确定。选择时按可见的目录和档案核对上市日。目录缺少该成员且档案没有上市日时，读发布凭据 `listings`，不用启用日代替。上市前净值保留在单只事实表中，不触发切换，也不计入清空后重建的覆盖范围。单只详情与观察池采用相同切换条件。切换前原发布可供展示，切换后两页只用单只日值。原发布仍提供准入、普通日与折算凭据。普通日标记与具体折算倍率分开读取，前者不能覆盖后者，也不能排除疑似折算。查缺、去重及下载明细只统计单只表中的事实。计算时还要核对成员范围、实际交易日、普通日或折算依据、同日净值和输入版本。`share_review` 等记录与可复核的本地回执提供核验依据。单只查询中标注的暂估值不能直接充当观察池的已核日值。对照[单日申赎](Metric-Comparison/index.html#flow)和[区间有效性](Metric-Comparison/index.html#five)。

<a id="index-data"></a>

## 6. 指数数据

| 目录ID | 保存与读取 | 当前覆盖及边界 |
|---|---|---|
| `index.identity` | [index_catalog](../python/src/pmi/market_data/index_catalog.py)登记身份／别名，`instrument`关联事实 | 六个登记身份不等于六个完整功能；盘点覆盖见总览，现行和历史来源见 R1a、R1b、R1c、R1d |
| `index.price` | 四价在`price_row`，投影和固定发布关联；[index_store.publish](../python/src/pmi/market_data/storage/index_store.py)保存，[Views.price_range／price_overview](../python/src/pmi/market_data/storage/views.py)读取 | 指数点、原精度及价格类型`index_points`；四个总览指数已交付，另两者完整交付依据待核 |
| `index.volume`、`index.amount` | `daily_metric(metric=volume/amount)`，量额日文档组合指标引用；[activity_store](../python/src/pmi/market_data/storage/activity_store.py)保存，[Views.activity_range](../python/src/pmi/market_data/storage/views.py)读取 | 股／元；四个总览指数量额，盘点全库日期2023-10-31—2026-11-05；绑定指定价格发布，现行与历史来源见 R2a、R2b、R2c |
| `index.derived` | 周月K、涨跌幅、均线等按固定原始输入现算 | 周期、样本不足及舍入继承原规则；响应结构见OpenAPI的`indexSeriesView`等入口 |
| `index.constituents` | 未见已接入的成分证券、权重及调整历史 | 价格存在不证明成分关系齐备；未来成分有效期间与公开时间须分别明确，不用当前成员代替历史 |

### 指数精度、窗口与量额

- 六个身份沿用[指数登记](../python/src/pmi/market_data/index_catalog.py)：`csi:000300:price`、`csi:000852:price`、`sse:000001:price`、`sse:000688:price`、`szse:399001:price`、`szse:399006:price`。名称与代码只解析已登记别名，不靠代码前缀推断市场。中证1000的`000852/399852`依据[官方编制方案检索正文](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/20231208175402-000852_Index_Methodology_cn.pdf)，未取得PDF二进制，不记为已归档原件。

**现行总览。** 价格与量额使用各自的版本标识 `index-official-daily-v3`、`activity-exchange-dayk-v3`。先查标的、日期和版本，再选来源。四个指数的价格按官方数据进行本地校验，价格发布无需再等待第二个来源逐笔比对。量额与价格版本绑定，补充量额失败可保留已核实的价格。

| 对象与区间 | 价格 | 成交量与成交额 |
|---|---|---|
| 上证指数、科创 50 | 上交所日 K，保留 4 位价格原精度 | 复用交易所日 K 的量额 |
| 深证成指、创业板指，目标窗口末 180 个交易日 | 深交所日 K，保留 2 位价格原精度 | 复用深交所对应的量额 |
| 深市两指数，更早的交易日 | 国证日线，保留 4 位价格原精度 | 另取对应指数的东方财富日 K 量额。国证成分量额属于旧口径，不能补进这列 |

- **下载范围。** 默认近 3 年，可配置 5 年或 10 年。以点击时的上海日期向前推相应自然年，闰日退至当年 2 月末。科创 50 不早于 2019-12-31。手动更新可从交易日 15:00 起纳入当日，之前或休市时截至最近收盘日。周期检查排除当天。首次与日常按同一窗口规则判断缺日，已完整的区间无需重取。
- **日历和版本。** 沪深历史日历为 `cn-indices-sse-szse-2016-2026-v2`，三市历史日历为 `cn-markets-sse-szse-bse-2016-2026-v2`。记录实际交易日、窗口和可用起点。配置年限不能扩大已核日历范围。缺日、重复、越界或四价不合格时保留原有效价格版，目标收盘日未发布时按[更新规则](Update-Mechanism/index.html#index)复查。
- **单位。** 计算用原精度，价格一般显示两位。日 K 量额按原始单位换算，手数乘 100 存为股，金额统一为元。保留来源、行定位、单位、缺项原因与价格版本。价格登记中的 `amount=unavailable` 只描述该登记，不否定独立量额记录。
- **定位。** [历史范围](../python/src/pmi/market_data/index_history_calendar.py) · [版本和切分常量](../python/src/pmi/market_data/overview_policy.py) · [日 K 适配](../python/src/pmi/market_data/overview_klines.py) · [三市日历](../python/src/pmi/market_data/activity/three_market.py) · [量额单位](../python/src/pmi/market_data/activity/facts.py) · [来源限制](Data-Sources-V0.1.md#数据源清单)

**历史重放。** 保留旧版三年窗口及当时的来源证据。旧沪深与三市日历分别为 `cn-indices-sse-szse-2023-2026-v1`、`cn-markets-sse-szse-bse-2023-2026-v1`。旧窗口有排除锚点日和纳入已收盘当日两种版本，按原记录解释。

- 旧版价格按实际下载段关联两份原件和行号。中证四价保留 2 位与东财逐项精确比较。深市国证原价保留 4 位，只在核对时用 Decimal `ROUND_HALF_UP` 舍入到 2 位比较，无额外容差。不能据此独立确认第 3、4 位或推断东财未披露的精度。旧版不符时保留原值、比较值并拒绝发布。
- 旧量额按[原值规则及绑定](../python/src/pmi/market_data/activity/model.py)取中证 `tradingVol/tradingValue`、国证 `volume/amount`。国证旧日线仅接受省略 frequency 或显式 day，逐行核实日期、身份和量价绑定。旧资料沿用自己的版本和来源结论。

- 全市场分项：上海固定01主板A＋03科创板；深圳固定`1803_sczm` JSON的主板A＋创业板A，均保留0.01亿元。本人已接受深圳JSON与旧XLSX换算可差0.01亿元，统一JSON，不拼XLSX。北交所只取唯一`xxzrlx=2`股票日报主记录的`hqcjje`元原值、最多分精度，`rq`须匹配，仅剥离固定null包装；日期不符、异常或空日报不产生有效值，不叠加分类、不用北证50替代。
- 合计以 Decimal 对同日应有分项求和。2021-11-15 北市开市前按当时沪深范围，开市后按沪深北应有分项计算。旧沪深系列始终标明不含北交所。缺应有分项时不出完整合计。来源日期、统计范围与 G1—G4 历史限制保留，包括稳定性、覆盖、精度、绑定、交易方式和独立核对边界。

现行总览手动更新的外部传输、单次上限与重试见[总览传输](../python/src/pmi/market_data/overview_transport.py)。各入口预算见[更新机制](Update-Mechanism/index.html)。版本校验与历史证据另受[价格适配](../python/src/pmi/market_data/index_series_contract.py)、[价格取数边界](../python/src/pmi/market_data/index_series_fetch.py)、[量额原值适配](../python/src/pmi/market_data/activity/sources.py)及[量额取数边界](../python/src/pmi/market_data/activity/fetch.py)约束，本次未修改。旧新浪个股／中证腾讯专用切片已退役，不因历史`retired-*`记录恢复现役。

<a id="market-data"></a>

## 7. 市场统计与美债数据

### 7.1 市场成交额

`market.amount`按市场系列＋交易日＋分项指标＋版本保存于`daily_metric`，规范单位元。`cn-a-turnover`包含`sse:0/sse:1/szse:0/szse:1/bse:0`；旧`cn-a-turnover-sse-szse`仅含沪深四分项。上海分项为主板A／科创板，深圳为主板A／创业板A，北交所为股票日报唯一主记录；编号与含义由[activity事实适配](../python/src/pmi/market_data/activity/facts.py)绑定，不按显示顺序自行解释。

来源R3a—R3c，覆盖见总览。保存／读取复用`activity_store`及`Views.market_overview/activity_range`；合计是同日有效分项的确定性计算，缺分项不计算、不拼另一市场范围。明细单位精度及单源限制沿用[指数精度、窗口与量额](#指数精度窗口与量额)。

<a id="treasury-data"></a>

### 7.2 美债收益率

`treasury.yield`为两期限的日度名义平价收益率，来源R8a—R8b；保存入口为[treasury_yields/store.py的TreasuryStore.ingest](../python/src/pmi/market_data/treasury_yields/store.py)，只读装配为同文件`current`，不是已交付的HTTP详情页。独立日更入口及命令见README，调度状态只在status维护。

覆盖引用总览；994条停发空值与62日原因待核缺行分别保留，1994-04-01另有已知上午交易但来源缺值，不能用范围端点证明无缺口。原11-16接入核对结论、11-17新增日期FRED规则及旧失败记录分别沿用，不借本次盘点作新的逐值核验。旧原件释放后的可追溯身份与原件可回读能力不同，保留规则只见[业务约束§5](Business-Constraints.md#5-数据保留与恢复)。以下为原字段决定，未改变其金融含义。

### 美债指标复用（2026-11-15）

不新增表或列。`instrument`仅登记`UST:PAR:10Y`、`UST:PAR:30Y`两条`indicator`；`daily_metric`使用`metric=nominal_par_yield`、`unit=percent_per_annum`，`trade_date`在本领域表示美国当地观察日，`value`保存两位十进制百分数原值（7.94%存`7.94`）。收益率不生成开高低收、成交量或成交额。

缺失原因用现有`daily_metric.missing_reason`：`series_discontinued`表示30年停发，`source_missing`表示原表单项缺值；空值与零分开。行版本用`daily_metric.row_version`；来源通过`daily_metric.id → row_provenance.row_id → source_observation.id`关联，取得时间用`source_observation.retrieved_at`，未知发布时间保持空。来源字段元数据保存`calendar_id=US-TREASURY-OBSERVATIONS`、口径版本、`America/New_York`、日粒度、原件指纹与原行定位；它标识本领域口径，不能代替完整休市证据。现有指标投影及发布引用固定行版本，旧值和旧证据保留。

完整财政部原表进入原件池及文档登记，其他期限不生成事实。已确认休市不造行；未知缺行单列待核，不补值。原表两期限均空时，除已核实的休市占位外停止整批解析，先核实该日原因。

对照其余五品种：现有指标事实可承载数值型序列，价格事实独立承载适用的四价，来源、日期、时间和版本无需重建。未来应按各自已确认口径选用事实类型；本次没有为这些品种增加身份、字段或代码，也没有修改现有价格表。

<a id="deferred-data"></a>

### 7.3 其他暂缓品种

黄金T+D、白银T+D、布伦特原油、DXY、美元／离岸人民币仅引用[来源清单R13—R17](Data-Sources-V0.1.md#已有七品种调研中继续暂缓的范围)及其历史调研。样本中有字段、通用表能承载数值，都不能证明已经形成工作库正式事实、选定主源或获准开发。暂缓内容不预建完整字段表，不恢复查询页范围。

以下迁移对照继续保留原历史结论，不作为本次新增实施或清理清单。

<a id="console-data"></a>

## 8. 数据控制台的记录

[盘点](../python/src/pmi/market_data/data_console_inventory.py)读取各证券现有事实和缺项。预览按选中范围估算，不能用计划数替代实际结果。控制台的键通过 `state.revision` 指向文档，具体键由[执行模块](../python/src/pmi/market_data/data_console.py)和[本机额度账本](../python/src/pmi/market_data/stock_lookup/mairui_quota.py)解释。

| 记录 | 本地定位 | 读取时注意 |
|---|---|---|
| 更新单 | `console-run:{请求号}` | 按原号查确认范围与本次结果，重试有自己的处理记录 |
| 分项 | `console-item:{请求号}:{标的}:{资料种类}` | 新分项用 `asset_kind` 固定受理时的股票或 ETF 身份，`kind` 记录资料种类。执行与重试核对当前目录。看分项状态、缺日期、已补日期与原因。已处理包含失败或暂停 |
| 本机计数 | `mairui-certificate:{证书标识}:{北京时间日期}` | 单股和批量共用。已用包含失败及重试，页面只展示非敏感标识 |
| 未归属用量 | `mairui-used:{北京时间日期}` | 单独列出旧账，发出请求前预留，不能从单张证书展示余额直接判断能否发送 |

[额度对照](Metric-Comparison/index.html#quota) · [历史补缺](Project-Map/index.html#data-console/history) · [更新记录](Project-Map/index.html#data-console/runs)

## 与迁移前设计逐条核对

| 条 | 迁移前设计与冲突 | 本轮实施选择 |
|---|---|---|
| 1 | 冲突：价格SQLite只登记快照/观察/指针等，数值在对象JSON；量额数值也在JSON。 | 增加行级事实表；旧快照ID转为可解析的版本/行引用，不复制数值。 |
| 2 | 十进制原精度与现规则一致；股票不复权事实尚非当前指数交付内容。 | 保留现有精度，扩展时登记价格类型/单位；不能从本规则推导已批准股票来源。 |
| 3 | 方向一致但实现分散：指数、量额、ETF各有对象根，跨根未统一去重。 | 导入时按字节指纹去重，原ID/来源/观察时点映射保留；原件与事实库分开备份。 |
| 4 | 冲突：价格/量额按窗口保存整份快照；ETF输入对象可去重，但每次仍生成完整输入引用清单及重算档案。 | 追加变化行＋紧凑发布记录；观察记录独立追加，未变化数值不随发布复制；保留旧版输入身份。 |
| 5 | 当前指数价格无个股复权模型；ETF已有调整证据，不能当作完整股票事件模型。 | 迁移既有调整证据；股票事件/因子作为独立结构，来源和可知时间仍需准入验证。 |
| 6 | 冲突：ETF以Input对象聚合份额/净值等字段，未按独立指标表存储。 | 拆为带各自来源/版本的指标行，原输入组合及信号引用可追溯。 |
| 7 | 直接冲突：价格`_read_snapshot/_read_receipt`、量额`Store.fixed`及运行层、ETF`Repository.load`读取并验证原件/对象。 | 页面查询改为固定版本SQL；证据端点单独读原件；保留只读不建库、不恢复、不联网的边界。 |
| 8 | 直接冲突：迁移前[架构](Architecture-V0.1.md)要求每次重读证据并核验来源重放，不缓存证据有效性。 | 迁移时将保证改为发布时验证＋定期完整性检查；存在检查间隔内损坏未被提前发现的窗口，读取错误仍须报告。 |
| 9 | 部分冲突：现有概况/详情与紧凑响应仍返回完整快照，无所需日期范围的行查询。 | 后续调整服务/前端和唯一HTTP契约；缓存按版本及全部语义参数区分，参数边界不由浏览器决定。 |
| 10 | 总览现算和进程缓存已部分一致；ETF原信号/重算档案属于研究依据。 | 沿用确定性公式与缓存上限；不借此删除ETF原信号、固定输入或已保存历史结论。 |
| 11 | 已有后端排他写、账本与恢复边界；统一压缩/归档策略未落地。 | 给活动/历史对象设保留目录、可恢复归档和容量预警，不能靠清空额度账本或删除引用对象腾空间。 |

2026-11 迁移验收时的产品范围为固定三年指数窗口和当时的 ETF 能力。十年与全市场当时用于压力模型。现行可配置历史范围见[指数数据](#index-data)。工作区已采用统一SQL读取，现行HTTP契约为4.0.0；候选库导入、逐版本核对和恢复副本检查已完成；性能、适用独审、只读日常切换及旧读取退役已完成，2026-11-10本人已验收通过并确认加载时间符合预期，具体边界及原失败记录见任务书。[架构迁移方案](Architecture-V0.1.md#单sqlite迁移实施方案2026-11-08方案独审通过实施中)固定恢复身份、范围读取和完整性检查，HTTP结构只编辑[OpenAPI](../contracts/openapi.yaml)。金融与保留红线见[业务约束](Business-Constraints.md)，数量盘点及进度见[本次任务](tasks/TASK-20261107-storage-read-baseline.md)。
