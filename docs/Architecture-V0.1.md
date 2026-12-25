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

启用 SQLite **WAL 模式**（R1 隔离验证并发读写与备份一致性后确认），彻底淘汰 40+ 张表、50 个不可变触发器的 `node`/`node_edge`/`document` AST 图存储。所有金融数值保留**十进制文本精度**，所有业务事实行保留 `source`、`version`、`as_of_date`、`published_at`、`fetched_at` 与 `original_id`。

| 分层 | 表名 | 职责与核心字段 |
|---|---|---|
| **基础设施（5 张）** | `store_meta` | 库 ID、schema 版本、创建时间、配置摘要 |
| | `original_object` | 原件留底：脱敏参数、来源、SHA-256、取得时间、压缩正文或文件引用（按内容去重） |
| | `jobs` | **唯一统一任务/子项状态表**：类型、标的、范围、状态、进度、明确失败原因、预计/实发次数、可随时重试标记 |
| | `quota_usage` | 多证书自动账本：`(cert_alias, beijing_date)` 主键、默认从 `0` 自动累加、预扣数、可选人工校准偏移量、有效期元数据（不存密钥） |
| | `user_prefs` | 自选、最近浏览、统一年限（3/5/10 年）、四只核心 ETF 观察池配置、UI 偏好 |
| **目录（2 张）** | `stock_catalog` | `(market, code)` 主键、简称、拼音缩写、上市状态、来源批次、更新时间 |
| | `etf_catalog` | `(market, code)` 主键、麦蕊原名、交易所简称/扩位简称（仅搜索）、管理人、跟踪指数、更新时间 |
| **业务事实（8 张）** | `stock_daily_price` | 个股不复权日 K：开/高/低/收/前收/成交量(手)/成交额(元)/`sf` 停牌标记 + 版本与来源 |
| | `stock_capital` | 股本变动：总股本、流通 A 股、限售股、变动日 `bdrq`、披露日 `plrq` + 版本 |
| | `stock_finance_fact` | 财务四表标准化字段（报告期、披露日、类型、规范列/指标）、分红送转事件及正式披露链接 |
| | `stock_supplement` | 按需补充：F10 经营分析三维分项 + 同花顺行业对比批次快照 |
| | `etf_daily_fact` | **单只 ETF 与大资金动向共用日值表**：场内四价量额、参考价、日终份额、单位/累计净值、规模、折算/分红事件 |
| | `etf_report_fact` | 麦蕊 `jj/jjgk` 基础档案 + 交易所定期报告（重仓、配置、行业、持有人结构）与公告链接 |
| | `index_daily_price` | 四大指数日 K（四价、成交量、成交额）+ 来源与版本 |
| | `market_turnover` | 沪深北三市 A 股成交额日报 + 日期与来源 |

**去重与历史回看**：业务表以 `(实体键, 日期/报告期, 来源, 版本)` 为唯一键。更正追加新版本；最新读数取 `is_current` / 最大版本，历史观察日按 `published_at <= cutoff` 查询当时可知最新版本。盘点覆盖、自选最近收盘与跨股汇总全部只需普通 SQL。

<a id="data-save-read-flow"></a>
<a id="原子发布与恢复"></a>

## 数据保存、读取、任务与额度流

1. **统一写流程**：确认范围 → 查本地已存缺口 → 估算并检查 `quota_usage` → 请求来源适配器 → 校验字段/单位/日期 → 有效响应写入 `original_object` → 短事务写入事实表并更新 `jobs` 状态。
2. **原子性与失败保护**：单次写入使用 SQLite 短事务，确保读取端不见半成品；某个分项失败不影响已成功的其他分项。**明确失败不写当日禁重锁**，用户可随时点击重试且人工重试跳过失败缓存。
3. **默认 `0` 自动记账与多证书切换**：新库无需首次手工核对用量，默认从 `0` 自动累加已用次数（页面标注“本机记录值”，提供可选校准入口）；多证书用尽或到期时按配置顺序自动切换。
4. **纯只读读取**：打开页面、搜索、筛选、预览和历史回看均只读本地库，零外部请求、不隐式建库或加写锁。

<a id="数据控制台"></a>

## 数据控制台与模块边界

- **控制台**：直接通过单 SQL 查询 `stock_catalog` / `etf_catalog` / 事实表 / `jobs` / `quota_usage`，展示已缓存标的、缺口日期或报告期、任务进度与失败原因，提供单只/批量一键更新与失败重试。
- **单只 ETF 与观察池分离**：任意目录 ETF 均可下载已支持的资料；大资金动向观察池独立限定在四只核心 ETF（`510050`/`510300`/`510500`/`512100`），两页共享 `etf_daily_fact`。
- **过渡与退役**：R1–R4 在新目录并行构建并与旧工作库隔离；R4 本人真实试运行验收通过后，在 R5 统一删除 4 代退役代码（PDF 扫描器、旧 v2 爬虫/迁移、停用美债、`handoff` 验收层）及旧库，推送干净 GitHub 基线。

## 历史架构文档归档定位

以下旧书签仅保留用于追溯历史设计，原文均在 [Architecture-V0.1.md.txt](archive/rules-20261225/Architecture-V0.1.md.txt)：

<a id="isolated-workspace"></a><a id="stock-query-peer-data-path"></a><a id="stock-query-structured-db-read"></a><a id="单sqlite迁移实施方案2026-11-08方案独审通过实施中"></a>

- 原 Merkle AST 存储、隔离验收工作区、旧迁移演练与函数级热更新说明见 [归档原文](archive/rules-20261225/Architecture-V0.1.md.txt)。
