# 当前架构（方案 1 · 关系型干净底座）

2026-12-25 修订（R0）。本文件描述已拍板的方案 1 目标架构（R1–R6 分阶段落地）。旧版 Merkle AST 图存储、15 个 `Accept` profile、自研 AST 热更新与 `handoff` 多路架构完整归档于 [Architecture-V0.1.md.txt](archive/rules-20261225/Architecture-V0.1.md.txt)。

## 总体架构

个人单机本地研究工具，沿用既有技术栈（**Python / FastAPI / SQLite + React / TypeScript / ECharts**），固定本机 `127.0.0.1:8000`（后端）与 `127.0.0.1:5173`（前端）。

- **单一配置与单一握手**：去掉 4 次本地握手与递归父目录 `lstat()` 校验，合并为一个 `GET /api/health`（返回 `instance_id`、`db_id`、`schema_version`、`writable`）。
- **FastAPI + Pydantic 自动精简契约**：废除 10.6 万行手写 `contracts/openapi.yaml` 与 15 个叠加 `Accept: application/json;profile=...` 请求头。由 Pydantic 模型自动导出精简 OpenAPI 与前端 TypeScript 类型，去掉每次本地响应的 JSON Schema 运行时重校验，剥离全部验收态字段。
- **去除过度本机基础设施**：取消 280 行自研 AST `hot_reload.py`，改用标准开发模式热重启；清除对外部 AI 运行时路径（如 `~/.cache/codex-runtimes/...`）的硬编码。
- **数据流与优雅降级**：前端通过公共 Client 调用本地 REST API，不直接读写 SQLite 或原件。采集、校验、计算全部留在本地后端服务；麦蕊主源可用即发布，辅助渠道（公告、定期报告、F10、管理人补缺）失败只记缺因，绝不阻断核心页面。

<a id="data-relationships"></a>

## 全新关系型 SQLite 存储设计（15 张核心表）

新库使用 SQLite **WAL 模式**。[存储入口](../python/src/pmi/store/database.py)只接受显式传入的目录，`initialize(root)` 创建或复用其中的 `thewolf-v1.sqlite3`。只读快照用 `read(root)`，按分项写入用 `write(root)`，在线备份用 SQLite 备份接口。[15 张表定义](../python/src/pmi/store/schema.py)独立于旧库。所有金融数值保留**十进制文本精度**，所有业务事实行保留 `source`、`version`、`as_of_date`、`published_at`、`fetched_at` 与 `original_id`。

| 分层 | 表名 | 职责与核心字段 |
|---|---|---|
| **基础设施（5 张）** | `store_meta` | 库 ID、schema 版本、创建时间、配置摘要 |
| | `original_object` | 原件留底：脱敏参数、来源、SHA-256、取得时间、压缩正文或文件引用（按内容去重） |
| | `jobs` | 主任务与分项共用，记录类型、标的、范围、状态、进度、失败原因、预计与实发次数、最近实发证书别名及重试标记。按 `parent_id` 和 `created_at` 分别建立索引 |
| | `quota_usage` | 多证书自动账本：`(cert_alias, beijing_date)` 主键、默认从 `0` 自动累加、预扣数、可选人工校准偏移量、有效期元数据（不存密钥） |
| | `user_prefs` | 自选、最近浏览、统一年限（3/5/10 年）、四只核心 ETF 观察池配置、UI 偏好 |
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

业务表以 `(实体键, 日期/报告期, 来源, 版本)` 为唯一键。[事实写入与查询](../python/src/pmi/store/facts.py)区分同日不同指标，更正追加版本。优先取披露时间最晚的记录，披露时间相同取版本号最大的一条。全部披露时间未知时，仅无截止时间的查询取最大版本。**历史回看**先排除未知和晚于观察时点的披露，再按同样顺序选版。日期按北京日终解释，精确时刻须带时区。只有披露日时收盘后可见。股本的所属日对应 `bdrq`，披露日对应 `plrq`。

<a id="data-save-read-flow"></a>
<a id="原子发布与恢复"></a>

## 数据保存、读取、任务与额度流

[业务入口](../python/src/pmi/services/__init__.py)显式接收新库目录、发送端和证书元数据。启动回收中断任务，用户手动发起操作时才[查缺](../python/src/pmi/services/planning.py)并[执行](../python/src/pmi/services/runner.py)。无定时调度。每个[来源请求](../python/src/pmi/sources/core.py)独立提交，辅源失败不回滚主源。凭据仅在 HTTPS 发送时按别名注入。`store`、`sources` 和 `services` 均独立于旧市场数据包。[精简前正文](archive/r3-20261225/Architecture-V0.1.md.txt)。

[个股估值](../python/src/pmi/services/stock.py)只用麦蕊不复权收盘与实际生效股本。日常页面读取最新入库数据，仍保留原始披露时间和修订版本。ETF 默认更新只取净值、档案、场内日线、份额和管理人净值补缺。`load_reports` 独立查公告和解析报告，单只和四只核心 ETF 共用[日值与机构持仓计算](../python/src/pmi/services/etf.py)。

单次响应上限为 16 MiB。声明正文长度时核对实收字节数，截断或超限的正文不入池。HTTP 429 和 503 若附有效的 `Retry-After`，任务原因保留建议等待时间，不自动重发。日 K 仅缺当天时，已核实的历史与当天未发布状态一起提交。若故障期间任务状态也无法落库，返回首次失败原因和未写入提示，留给重启恢复处理。

1. 确认范围并查本地缺口后，麦蕊请求在发送前单独提交[额度账本](../python/src/pmi/store/quota.py)的 `record_send`。返回可用证书别名才发送，失败保留计数。其他来源不扣麦蕊额度。外部请求在事务外进行。适配器校验身份、字段、单位、日期并排除异常、残缺及回显凭据的响应后，在同一短事务中保存[原件](../python/src/pmi/store/originals.py)、事实与[任务结果](../python/src/pmi/store/jobs.py)。原件按原始字节的 SHA-256 去重，正文压缩留在库中，重复取得保留各次来源、公开参数与时间。
2. 每项用短事务独立提交。明确失败可当天重试并跳过失败缓存。重试成功或确认无新增时，`refresh_parent` 按各分项最后一次结果重算进度，全部完成后父任务转为成功。单机服务启动时，在领取任务前显式调用 `recover_interrupted`，把中断项标为未完成并释放未发送预扣，保留进度和实发次数，不自动重发。
3. **默认 `0` 自动记账与多证书切换**：新库无需首次手工核对用量，默认从 `0` 自动累加已用次数（页面标注“本机记录值”，提供可选校准入口）；多证书用尽或到期时按配置顺序自动切换。
4. **纯只读读取**。打开页面、搜索、筛选、预览、图上选日和翻看报告期均只读本地库，零外部请求、不隐式建库或加写锁。

<a id="数据控制台"></a>

## 数据控制台与模块边界

- **控制台**通过[单条 SQL](../python/src/pmi/services/console.py)盘点目录、事实、年限与分项结果，再按统一交易日历列出缺日和报告期。额度直接读 `quota_usage`，校准可选。单只和批量手动更新共用队列。
- **单只 ETF 与观察池分离**：任意目录 ETF 均可下载已支持的资料；大资金动向观察池独立限定在四只核心 ETF（`510050`/`510300`/`510500`/`512100`），两页共享 `etf_daily_fact`。
- **过渡与退役**：R1–R4 在新目录并行构建并与旧工作库隔离；R4 本人真实试运行验收通过后，在 R5 统一删除 4 代退役代码（PDF 扫描器、旧 v2 爬虫/迁移、停用美债、`handoff` 验收层）及旧库，推送干净 GitHub 基线。

## 历史架构文档归档定位

以下旧书签仅保留用于追溯历史设计，原文均在 [Architecture-V0.1.md.txt](archive/rules-20261225/Architecture-V0.1.md.txt)：

<a id="isolated-workspace"></a><a id="stock-query-peer-data-path"></a><a id="stock-query-structured-db-read"></a><a id="单sqlite迁移实施方案2026-11-08方案独审通过实施中"></a>

- 原 Merkle AST 存储、隔离验收工作区、旧迁移演练与函数级热更新说明见 [归档原文](archive/rules-20261225/Architecture-V0.1.md.txt)。
