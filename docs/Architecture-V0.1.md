# 当前架构（方案 1 · 关系型干净底座）

2026-12-31 修订（R6 · 数据控制台记录检索与安全删除）。[数据控制台重做前正文](archive/r6-data-console-20261231/Architecture-V0.1.md.txt) · [观察池改造前正文](archive/r6-fund-flows-20261230/Architecture-V0.1.md.txt) · [清理前正文](archive/r5-20261226/Architecture-V0.1.md.txt) · [请求节流前正文](archive/r4-throttle-20261225/Architecture-V0.1.md.txt) · [首次试运行前正文](archive/r4-trial-20261225/Architecture-V0.1.md.txt) · [接入 Web 前的正文](archive/r4-20261225/Architecture-V0.1.md.txt) · [旧架构归档](archive/rules-20261225/Architecture-V0.1.md.txt)。

## 总体架构

TheWolf 在本机运行。React、TypeScript 和 ECharts 负责展示。FastAPI 直接调用 [Services](../python/src/pmi/services/__init__.py)，由本地服务完成取数、校验、计算和 SQLite 读写。主源结果分项保存，公告、报告、F10 或管理人补缺失败时，已有主源资料仍可查看。

- [启动脚本](../apps/desktop/scripts/start_web.mjs)管理两个进程。[后端](../python/run_web.py)先绑定 `127.0.0.1:8000`，成功后才初始化新库、回收中断任务。[Vite](../apps/desktop/vite.config.ts)固定监听 `127.0.0.1:5173`，代理同源 `/api/`。后端限定本机 Host 和浏览器来源。前端使用 Vite 热更新，后端手动重启。
- [本机入口](../python/src/pmi/web/local.py)只使用 `.local-data/thewolf-v1/`，不读取旧库配置。启动读取证书清单元数据。仅当明确请求即将发往麦蕊 HTTPS 地址时，才按当次选定的别名读取对应凭据。文件不可用时释放预扣，记录原因，保留其他资料的访问。详见[本机配置](../README.md#数据控制台与麦蕊证书)。
- [工作台](../apps/desktop/src/App.tsx)用一次 `GET /api/health` 读取 `instance_id`、`db_id`、`schema_version`、`writable`。四页共用[本机客户端](../apps/desktop/src/web/client.ts)，无版本请求头、旧契约校验或特殊验收载荷。浏览器不直接访问库和原件。
- [FastAPI 路由](../python/src/pmi/web/__init__.py)以[输入与输出模型](../python/src/pmi/web/models.py)和服务已有的数据类定义契约，十进制数以字符串输出。[自动导出](../tools/contracts/web.mjs)生成 [OpenAPI](../contracts/web.openapi.json) 和 [TS 类型](../apps/desktop/src/web.d.ts)。导出只构造路由，不启动服务器、不初始化数据库、不读取本机清单。[统一检查](../README.md#验证入口)比对生成结果。
- 读取覆盖总览、观察池、统一搜索、自选与最近浏览、股票与 ETF 详情、缓存缺口、余额、设置和更新记录。写入偏好、可选校准和设置不取数。手动下载、更新、加载报告或重试先持久化任务范围，返回 HTTP 202 和记录号。批量与历史补缺在确认时复查标的范围及起止日期，执行时再查实际缺口。
- 单个工作线程按顺序执行已提交的任务，无后台调度器。[页头任务胶囊及明细弹窗](../apps/desktop/src/web/Jobs.tsx)与[控制台](../apps/desktop/src/web/Console.tsx)通过 `POST /api/updates/{job_id}/cancel` 取消指定父单。排队时立即取消，旧队列按记录号和入队时间跳过失效项。运行中单独设置该任务的 `Event`，在途请求落库后停止后续分页、报告和其他分项。接口先返回 `cancelling`，结束后返回 `cancelled`，此时可重试。
- 主动取消保留 `incomplete` 与固定原因“用户手动取消”，重试只续原范围内未完成项。服务退出使用全局停止信号，排队和中断任务标为未完成。意外退出由下次启动回收，不自动发送。

<a id="data-relationships"></a>

## 关系型 SQLite 存储（版本 3，共 18 张表）

新库使用 SQLite **WAL 模式**。[存储入口](../python/src/pmi/store/database.py)只接受显式传入的目录，`initialize(root)` 创建或复用其中的 `thewolf-v1.sqlite3`。只读快照用 `read(root)`，按分项写入用 `write(root)`，在线备份用 SQLite 备份接口。[18 张表定义](../python/src/pmi/store/schema.py)独立于旧库。所有金融数值保留**十进制文本精度**，所有业务事实行保留 `source`、`version`、`as_of_date`、`published_at`、`fetched_at` 与 `original_id`。

| 分层 | 表名 | 职责与核心字段 |
|---|---|---|
| **基础设施（5 张）** | `store_meta` | 库 ID、schema 版本、创建时间、配置摘要 |
| | `original_object` | 原件留底：脱敏参数、来源、SHA-256、取得时间、压缩正文（按内容去重） |
| | `jobs` | 主任务与分项共用，记录类型、标的、范围、状态、进度、失败原因、预计与实发次数、最近实发证书别名及重试标记。按 `parent_id` 和 `created_at` 分别建立索引 |
| | `quota_usage` | 多证书自动账本：`(cert_alias, beijing_date)` 主键、默认从 `0` 自动累加、预扣数、可选人工校准偏移量、有效期元数据（不存密钥） |
| | `user_prefs` | 自选、最近浏览、统一年限（3/5/10 年）、总览各指数锚点日期与同步开关 |
| **观察池和大事记（3 张）** | `flow_pools` | 池名唯一，部分唯一索引限制只有一个 `is_home = 1`。变更首页和删除绑定池后回退都在单事务中完成 |
| | `flow_pool_members` | 主键为池、市场和代码。删除池只级联删除所属成员关系，行情与报告继续保留 |
| | `market_events` | 全市场共用的手工记录，按发布日期、记录号倒序，保存分类、标题、网址、备注与复盘标星 |
| **目录（2 张）** | `stock_catalog` | `(market, code)` 主键、简称、拼音缩写、上市状态、来源批次、更新时间 |
| | `etf_catalog` | `(market, code)` 主键、麦蕊原名、交易所简称/扩位简称（仅搜索）、管理人、跟踪指数、更新时间 |
| **业务事实（8 张）** | `stock_daily_price` | 个股不复权日 K：开/高/低/收/前收/成交量(手)/成交额(元)/`sf` 停牌标记 + 版本与来源 |
| | `stock_capital` | 股本变动：总股本、流通 A 股、限售股、变动日 `bdrq`、披露日 `plrq` + 版本 |
| | `stock_finance_fact` | 财务四表指标、分红送转事件及正式披露链接。数值存 `value`，登记日、除权日、进度等文本存 `text_value` |
| | `stock_supplement` | 按需补充：F10 经营分析三维分项 + 同花顺行业对比批次快照 |
| | `etf_daily_fact` | 单只 ETF 与大资金动向共用场内四价量额、参考价、日终份额、单位/累计净值、规模和折算/分红事件。来源未披露币种时 `currency` 存 NULL，保留与明确披露 CNY 的区别 |
| | `etf_report_fact` | 麦蕊 `jj/jjgk` 基础档案 + 交易所定期报告（重仓、配置、行业、持有人结构）与公告链接 |
| | `index_daily_price` | 四大指数日 K（四价、成交量、成交额）+ 来源与版本 |
| | `market_turnover` | 沪深北三市 A 股成交额日报 + 日期与来源 |

新库直接创建版本 3，并初始化首页绑定池「国家队核心宽基」。已有版本 2 库在同一事务内增加三张表及索引、初始化默认池和四只成员、写入版本号。原有 15 张表定义与业务数据不变。失败时回滚，重启不重复建池，详见[升级规则](Data-Model-V0.1.md#flow-pools-schema)。

业务事实表以 `(实体键, 日期/报告期, 来源, 版本)` 为唯一键。[事实写入与查询](../python/src/pmi/store/facts.py)区分同日不同指标，更正追加版本。优先取披露时间最晚的记录，披露时间相同取版本号最大的一条。全部披露时间未知时，仅无截止时间的查询取最大版本。**历史回看**先排除未知和晚于观察时点的披露，再按同样顺序选版。日期按北京日终解释，精确时刻须带时区。只有披露日时收盘后可见。股本的所属日对应 `bdrq`，披露日对应 `plrq`。

<a id="data-save-read-flow"></a>
<a id="原子发布与恢复"></a>

## 数据保存、读取、任务与额度流

[业务入口](../python/src/pmi/services/__init__.py)显式接收新库目录、发送端和证书元数据。启动回收中断任务，用户手动发起操作时才[查缺](../python/src/pmi/services/planning.py)并[执行](../python/src/pmi/services/runner.py)。无定时调度。每个[来源请求](../python/src/pmi/sources/core.py)独立提交，辅源失败不回滚主源。凭据仅在 HTTPS 发送时按别名注入。[精简前正文](archive/r3-20261225/Architecture-V0.1.md.txt)。

[个股估值](../python/src/pmi/services/stock.py)只用麦蕊不复权收盘与实际生效股本。日常页面读取最新入库数据，仍保留原始披露时间和修订版本。ETF 默认更新只取净值、档案、场内日线、份额和管理人净值补缺。`load_reports` 独立查公告和解析报告，单只和各观察池共用[日值与机构持仓计算](../python/src/pmi/services/etf.py)。

单次响应上限为 16 MiB。声明正文长度时核对实收字节数，截断或超限的正文不入池。HTTP 429 和 503 若附有效的 `Retry-After`，分项原因保留建议等待时间，不自动重发。日 K 仅缺当天时，已核实的历史与当天未发布状态一起提交。若故障期间任务状态也无法落库，返回首次失败原因和未写入提示，留给重启恢复处理。

- **深交所节流**。[执行器](../python/src/pmi/services/runner.py)按整笔任务统计发往 `www.szse.cn` 的请求，跳过已完成项，后续发现的分页和拆段也计入。计划超过 45 条时，同主机相邻请求的发送起点至少相隔 1.2 秒。每发满 40 条，下一条再加 8 秒，即最小间隔 9.2 秒。已消耗时间按单调时钟扣除。等待在写事务外进行，取消单笔或全局停机均能立即唤醒，不再领取下一分项。
- **按来源暂停**。在一次执行内按 `request.source` 分别计数。同来源连续 3 次断连、响应传输截断或返回 HTTP 429、503 时，跳过该来源剩余请求，其他来源继续。同来源成功或遇到其他类型结果时连续次数归零。父任务提示暂停原因并可手动重试。重试重新计数，只续未完成范围。
- **连接复用**。单个工作线程在一笔任务内按主机和端口复用标准库 HTTPS 连接。只复用已完整读取且服务端允许保持的连接。断连或传输异常时丢弃，当前请求不重发。任务完成、取消或异常退出时关闭所有剩余连接。

深市股票与 ETF 的 [annList](../python/src/pmi/sources/disclosures.py) 每页 50 条，沪市仍为 100 条。深市页码、页长和总数有效但行数不足时，按自然日二分，最多 5 层。只记拆段边界和声明总数，截短的行不入库。复用完整页和空回执，核对分段合计与分页总数。单日仍截断、达到上限或总数冲突时保留失败原因，等待人工重试。

深市 1803 日报先解码 HTML 实体再清理板块名空白。北交所日报使用统计页 Referer、JSON Accept 和 TheWolf 客户端标识。两者均只直连一次。HTTP 302 不跟随，仅对公开来源保留已知的主机与路径，隐藏查询参数和未知路径。板块匹配异常只显示简短类别名或代码。

1. 确认范围并查本地缺口后，麦蕊请求在发送前单独提交[额度账本](../python/src/pmi/store/quota.py)的 `record_send`。返回可用证书别名才发送，失败保留计数。其他来源不扣麦蕊额度。外部请求在事务外进行。适配器校验身份、字段、单位、日期并排除异常、残缺及回显凭据的响应后，在同一短事务中保存[原件](../python/src/pmi/store/originals.py)、事实与[任务结果](../python/src/pmi/store/jobs.py)。原件按原始字节的 SHA-256 去重，正文压缩留在库中，重复取得保留各次来源、公开参数与时间。
2. 每项用短事务独立提交。明确失败可当天重试并跳过失败缓存。执行中只展示已完成的分项数，待后续分页与公告发现的 PDF 也处理完毕，才按各分项最后一次结果结算整单。单机服务启动时，在领取任务前显式调用 `recover_interrupted`，把中断项标为未完成并释放未发送预扣，保留进度和实发次数，不自动重发。
3. **默认 `0` 自动记账与多证书切换**：新库无需首次手工核对用量，默认从 `0` 自动累加已用次数（页面标注“本机记录值”，提供可选校准入口）；多证书用尽或到期时按配置顺序自动切换。
4. **只读查询**。搜索、筛选、预览、图上选日和翻看报告期均只读本地库，无外部请求。选中标的会单独写入最近浏览记录。

<a id="数据控制台"></a>

## 数据控制台与模块边界

- **控制台**通过[单条 SQL](../python/src/pmi/services/console.py)盘点目录、事实、年限与分项结果，再按统一交易日历列出缺日和报告期。额度直接读 `quota_usage`，校准可选。单只和批量手动更新共用队列。`GET /api/updates` 支持 `q`（按股票/ETF 代码、简称、拼音、任务号、状态与原因穿透检索父单及子分项，返回 `matched_targets` 与名称映射）与 `status` 筛选；`DELETE /api/updates/{job_id}` 与 `POST /api/updates/delete` 在单事务内安全删除已结束日志：拒绝/跳过排队中、运行中、取消中或持有预扣的任务，剥离保留 `available_from`、`archive_date` 与已成功核对的公告/股本/分红/档案/报告检查点，绝不修改业务事实表与 `quota_usage`，保持 `v3` 表结构不变。
- **观察池与首页**。[池管理](../python/src/pmi/services/pools.py)通过 `/api/flow-pools` 维护成员和唯一首页。至少保留一池，允许空池。勾选成员不取数，手动更新 ETF 目录沿用 `/api/catalog/update` 并传 `kind="etf"`。总览卡片、同轴柱和更新名单读取首页绑定池。大资金动向的日值与定期报告按所选池分别提交。控制台按 `can_update` 允许已缓存的池成员无目录更新。
- **资金与持仓**。[观察池读服务](../python/src/pmi/services/flows.py)按当前名单回算日序，预读 25 个交易日。净申赎取最近至少一只有效的收盘日，池累计仅在全员全日有效时给值。三市比重和四大指数只查本地。机构占比对已加载成员等权平均。
- **政策与新闻**。[大事记服务](../python/src/pmi/services/events.py)在 `/api/market-events` 单独读写，不绑定观察池。原发布日期保留，图上按本地交易日历顺延。删除后前端可在 5 秒内用原内容重新创建。
- **数据边界**。旧服务、手写契约、旧验收脚本和美债代码已退役。旧工作库、验收库与美债历史数据保留在本机。ETF 定期报告仍用 `pdfplumber` 按需解析。[系统架构图](System-Architecture/index.html) · [数据模型](Data-Model-V0.1.md)

## 历史架构文档归档定位

以下旧书签仅保留用于追溯历史设计，原文均在 [Architecture-V0.1.md.txt](archive/rules-20261225/Architecture-V0.1.md.txt)：

<a id="isolated-workspace"></a><a id="stock-query-peer-data-path"></a><a id="stock-query-structured-db-read"></a><a id="单sqlite迁移实施方案2026-11-08方案独审通过实施中"></a>

- 原 Merkle AST 存储、隔离验收工作区、旧迁移演练与函数级热更新说明见 [归档原文](archive/rules-20261225/Architecture-V0.1.md.txt)。
