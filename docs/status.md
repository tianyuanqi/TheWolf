# 当前项目状态

**2026-12-25 · R1、R2 已完成（独审通过）。本人确认精简版 R3 独立复审通过。**

本人已于 2026-12-25 正式拍板：趁全新日常库仍为空库，按 [05-全项目全面审查与方案一重构蓝图](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md) 推进 **R0 → R6**，所有能用麦蕊接口获取的数据优先使用麦蕊。此前历史状态与试运行记录完整归档于 [status.md.txt](archive/rules-20261225/status.md.txt)。

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 状态 | 说明 |
|---|---|---|
| **R0 · 规则与文档瘦身定稿** | **已完成（2026-12-25）** | 已将 14 份旧文档完整归档至 `docs/archive/rules-20261225/`，移除 3 份重复规则文件，消除 7 处冲突（免费一票否决、手写契约、过度防御条款、美债正文残留、PRD 矛盾、旧路线图、僵化设计稿规则），将 8 条工程底线写入 [AGENTS.md](../AGENTS.md#产品与工程底线)，重写麦蕊优先数据源总表与方案 1 架构文档 |
| **R1 · 新关系型 SQLite 底座** | **已完成（独审通过）** | [独立存储模块](../python/src/pmi/store/__init__.py)含 15 张表，结构版本为 2。4 项 P1 和 3 项 P2 已修复，本人确认独立复审通过。19 项[隔离测试](../README.md#验证入口)通过。外网 0 次，未接入旧服务，未触碰旧工作库、验收库或真实证书 |
| **R2 · 麦蕊优先适配器层** | **已完成（独审通过）** | [独立适配器](../python/src/pmi/sources/__init__.py)覆盖 8 类麦蕊主源与保留渠道。首次审查发现越界行与当日缺线影响历史入库、前收字段误读、深市合并前板块遗漏、旧包依赖和错误处理问题。已修复 5 项 P1 与 2 项 P2，本人确认独立复审通过。34 项适配器测试和 19 项存储测试通过。本轮离线修复，新增外部请求 0 次，未接入运行服务 |
| **R3 · 精简版四大业务服务** | **已完成（本人确认独立复审通过）** | [独立服务](../python/src/pmi/services/__init__.py)覆盖四指数与三市、沪深个股、全市场 ETF 与四只核心观察池、数据控制台。19 项存储、34 项适配器、43 项服务测试全部通过，共 96 项。使用临时空库和合成响应，外网 0 次。未接入旧服务 |
| **R4 · 精简 API + 最小前端适配 + 真实试运行** | 待启动 | FastAPI/Pydantic 自动导出精简 OpenAPI 与 TS 类型；去掉强制核对用量与 ETF 分项下拉框；本人在固定 5173/8000 真实试运行验收 |
| **R5 · 清理退役代码/旧库/美债，推 GitHub** | 待启动 | 经本人确认清单后删除 4 代退役代码、旧工作库与美债数据，全量核验并打标签推送 |
| **R6 · UI 重做** | 后续独立阶段 | 基于干净稳定的 REST API 独立重做桌面界面 |

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 已确认的遗留项与授权边界

- **精简版 R3 已通过独立复审**。分支 `feat/v1-clean-rebuild` 上 R1 为 `f2185ed`，R2 为 `5acf0bc`。本人授权本地提交 R3 后离线执行 R4，停在 R4 等独立审查，不推送、不合并、不进入 R5。未启动运行服务，未更改现用 API、前端或旧调度器。
- **首次独审退回原因及修复**。深市 ETF 长历史未正确分表，现按基金栏回包保存分界，分界日及以前逐日取，之后每次最多 5 个自然日。重试按原查询条件续缺页，页数不参与匹配。清单按实存覆盖移除旧失败，保留任务记录。目录缺上市日时单独记录覆盖起点，财报过披露截止日才报缺。收益计算裁掉首尾空值并拦截中间断档，报告取正本，未实施送转不影响市值。目录缺拼音时用 GBK 补首字母，批量默认更新 ETF 净值。
- **本轮检查**。[新增 18 项隔离回归](../python/tests/test_services_review.py)与[批量更新测试](../python/tests/test_services.py)覆盖上述问题。`test_store*.py`、`test_sources*.py`、`test_services*.py`、`npm run check:docs` 和 `git diff --check` 均通过。
- **本人确认的[四项精简](PRD-V0.1.md)**。新服务只手动更新，无后台定时或盘后任务。个股仅使用麦蕊收盘与实际生效股本计算一套市值和估值。日常读取最新入库资料，支持图上选日与财报翻期，取消整页历史观察日、快照切换和股东持股明细入口。ETF 日值与档案一键更新，公告与 PDF 由 `load_reports` 单独加载，四只核心 ETF 的机构持仓同样按需获取。
- **验证边界**。已隔离验证空库取目录、下载、失败重试、跨日增量、重启复用和启动回收。未做真实取数、真实证书、页面验收或联网耗时实测。沪市日终份额接口逐日取数，长历史首单耗时未验证。
- **北交所（BJ）个股下载**：暂关，待日线量额口径与接口 403 核清后再评估开放。
- **深市指数早期 546 天量额缺口**。麦蕊已覆盖该段。适配器保留来源原值，单位按手、元解释。回包没有显式单位，尚未独立核对与交易所统计范围是否完全一致。旧服务未切换。
- <a id="treasury-scope-20261224"></a>**美债 10 年/30 年**：定时任务与备份演练均已停用，R1–R4 不接入新库，待 R5 随旧工作库统一退役。
- **R2 最小实测授权（已用完）**。四大指数 `hsindex/history`（`000001.SH`、`000688.SH`、`399001.SZ`、`399006.SZ` 各最多 1 次）+ 1 只代表性 ETF 的 `jj/lskx` 复核（最多 1 次），合计实发 **5 次**麦蕊请求，写临时目录、未重试。除此以外，未经另行指定禁止发起真实外部请求。
- **过渡红线**：R1–R4 期间严禁触碰或删除旧工作库，严禁读取或打印 `.licence` 等真实证书/密钥内容。

<a id="daily-isolated"></a><a id="source-handoff-20261224"></a><a id="stock-query-etf-current"></a><a id="etf-share-replay-20261216"></a><a id="usability-20261210"></a><a id="美债与来源限制"></a><a id="timeline"></a><a id="download-result-20261211"></a><a id="etf-nav-resume-20261212"></a><a id="etf-price-change-20261212"></a><a id="four-pages-20261214"></a><a id="hot-reload-20261216"></a><a id="long-index-research-20261215"></a><a id="optimization-20261212"></a><a id="overview-cache-20261215"></a><a id="overview-cnindex-20261215"></a><a id="overview-etf-20261213"></a><a id="overview-exchanges-20261215"></a><a id="overview-recheck-20261214"></a><a id="overview-szse-day-k-20261215"></a><a id="sqlite-contention-20261213"></a><a id="stock-current-close-20261215"></a><a id="stock-manual-capital-20261216"></a><a id="stock-pingan-update-20261213"></a><a id="stock-query-first-download-pilot"></a><a id="stock-query-on-demand-gaps"></a><a id="stock-szse-close-20261201"></a><a id="szse-page-network-20261211"></a><a id="update-review-20261214"></a><a id="valuation-comparison-20261223"></a>

## 历史记录定位

- 2026-12-25 试运行退回原因分析与方案 1 蓝图：[05-全项目全面审查与方案一重构蓝图-2026-12-25.md](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md)（本机忽略目录）。
- 2026-12-25 R0 改前全部旧状态、T1–T7 隔离记录与 12-24 定向交验记录：[status.md.txt](archive/rules-20261225/status.md.txt)。
- 按月历史结项：[2026-11.md](archive/status-log/2026-11.md) · [2026-12.md](archive/status-log/2026-12.md)。
- 路线图：[Roadmap-Tree.md](Roadmap-Tree.md) · 文档分工：[AGENTS.md](../AGENTS.md#现行文档职责表全仓唯一)。
