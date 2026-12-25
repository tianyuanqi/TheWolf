# 当前项目状态

**2026-12-25 · 本人确认 R4 深交所节流、单来源熔断与 HTTPS 连接复用已通过独立复审。修复已本地提交，停在 R4。**

本人已于 2026-12-25 正式拍板：趁全新日常库仍为空库，按 [05-全项目全面审查与方案一重构蓝图](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md) 推进 **R0 → R6**，所有能用麦蕊接口获取的数据优先使用麦蕊。此前历史状态与试运行记录完整归档于 [status.md.txt](archive/rules-20261225/status.md.txt)。

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 状态 | 说明 |
|---|---|---|
| **R0 · 规则与文档瘦身定稿** | **已完成（2026-12-25）** | 已将 14 份旧文档完整归档至 `docs/archive/rules-20261225/`，移除 3 份重复规则文件，消除 7 处冲突（免费一票否决、手写契约、过度防御条款、美债正文残留、PRD 矛盾、旧路线图、僵化设计稿规则），将 8 条工程底线写入 [AGENTS.md](../AGENTS.md#产品与工程底线)，重写麦蕊优先数据源总表与方案 1 架构文档 |
| **R1 · 新关系型 SQLite 底座** | **已完成（独审通过）** | [独立存储模块](../python/src/pmi/store/__init__.py)含 15 张表，结构版本为 2。4 项 P1 和 3 项 P2 已修复，本人确认独立复审通过。19 项[隔离测试](../README.md#验证入口)通过。外网 0 次，未接入旧服务，未触碰旧工作库、验收库或真实证书 |
| **R2 · 麦蕊优先适配器层** | **已完成（独审通过）** | [独立适配器](../python/src/pmi/sources/__init__.py)覆盖 8 类麦蕊主源与保留渠道。首次审查发现越界行与当日缺线影响历史入库、前收字段误读、深市合并前板块遗漏、旧包依赖和错误处理问题。已修复 5 项 P1 与 2 项 P2，本人确认独立复审通过。34 项适配器测试和 19 项存储测试通过。本轮离线修复，新增外部请求 0 次，未接入运行服务 |
| **R3 · 精简版四大业务服务** | **已完成（本人确认独立复审通过）** | [独立服务](../python/src/pmi/services/__init__.py)覆盖四指数与三市、沪深个股、全市场 ETF 与四只核心观察池、数据控制台。19 项存储、34 项适配器、43 项服务测试全部通过，共 96 项。使用临时空库和合成响应，外网 0 次。未接入旧服务 |
| **R4 · 精简 API 与最小前端适配** | **本轮防护修复独立复审通过，已本地提交** | [首版](archive/status-log/2026-12.md#r4-20261225)、[首次试运行修复](archive/status-log/2026-12.md#r4-trial-20261225)和[行业页与 ETF 净值重试修复](archive/status-log/2026-12.md#r4-retest-20261225)均已通过独审并本地提交。本轮调整发送节奏、连续失败处理与连接复用，API 仍为 26 条路径 |
| **R5 · 清理退役代码/旧库/美债，推 GitHub** | 待启动 | 经本人确认清单后删除 4 代退役代码、旧工作库与美债数据，全量核验并打标签推送 |
| **R6 · UI 重做** | 后续独立阶段 | 基于干净稳定的 REST API 独立重做桌面界面 |

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 已确认的遗留项与授权边界

- **授权与下一步**。分支 `feat/v1-clean-rebuild`，R1 为 `f2185ed`，R2 为 `5acf0bc`，R3 为 `d9f7382`，R4 首版为 `6a2c162`，首次试运行修复为 `ef329cd`，上轮复验修复为 `af0e2d2`。本人确认本轮防护修复独立复审通过，授权本地提交一次。提交后停在 R4，不推送、不合并、不进入 R5。如需回退，将本轮修改恢复至 `af0e2d2` 即可，无需迁库。
- **新版入口**。仓库根运行 `npm --prefix apps/desktop start`，前后端固定为 `127.0.0.1:5173` 和 `127.0.0.1:8000`，只用新目录 `.local-data/thewolf-v1/`。有关用法与配置见 [README](../README.md)。
- **本人真实复验反馈**。蔚蓝锂芯通过，北交所日报 167/167 通过。深交所 1803 日报前 59 条在 46 秒内通过，第 60 条起出现 `RemoteDisconnected`，程序仍连续尝试了 164 次。原执行器缺少节流与连续失败暂停机制。
- **[任务执行器](../python/src/pmi/services/runner.py)**。单个任务向 `www.szse.cn` 待发超过 45 条时，按请求发起时间至少间隔 1.2 秒。每满 40 条，下一条额外等 8 秒，合计最小间隔 9.2 秒。取消或全局停止会立即唤醒等待。同一 `request.source` 连续 3 次断连、传输截断或返回 HTTP 429、503 后，本次跳过该来源余下请求。父任务显示暂停原因，保留未完成进度，其他来源继续。手动重试按缺口续办。
- **[HTTPS 连接](../python/src/pmi/sources/core.py)**。同一任务内按主机、端口复用完整读完的连接。服务端要求关闭或传输失败即丢弃，任务退出统一关闭，不自动重发。
- **[隔离复现](../python/tests/test_services_overview.py)**。合成三市各 223 个交易日，深市成功 59 次后连续断连 3 次，停在第 62 次，避免再发 161 次。沪、北各完成 223 次。手动重试只补深市剩余 164 天。另验 45 条不节流、跨标的 46 条触发节流、第 40 和 80 条后加时、取消和停机立即唤醒、同主机不同来源隔离，以及[复用与断连清理](../python/tests/test_sources.py)。
- **本轮[离线检查](../README.md#验证入口)**。四组 unittest 共 131 项通过（store 19、sources 41、services 56、web 15）。`npm run check:web`、前端 `typecheck`、`build`、`test:web`、`npm run check:docs` 和 `git diff --check` 均通过。构建仍提示图表包 543.96 kB 超过默认 500 kB。
- **验证边界**。本轮外网请求 0 次。仅用合成回包、模拟连接、临时库和本机回环服务。未读取真实证书或清单，未触碰试运行库、工作库或验收库，未启动常驻服务。官网实际限流阈值及调整后的线上表现尚未验证。
- **北交所（BJ）个股下载**：暂关，待日线量额口径与接口 403 核清后再评估开放。
- **深市指数早期 546 天量额缺口**。麦蕊已覆盖该段。适配器保留来源原值，单位按手、元解释。回包没有显式单位，尚未独立核对与交易所统计范围是否完全一致。
- <a id="treasury-scope-20261224"></a>**美债 10 年/30 年**：定时任务与备份演练均已停用，R1–R4 不接入新库，待 R5 随旧工作库统一退役。
- **R2 最小实测授权（已用完）**。四大指数 `hsindex/history`（`000001.SH`、`000688.SH`、`399001.SZ`、`399006.SZ` 各最多 1 次）+ 1 只代表性 ETF 的 `jj/lskx` 复核（最多 1 次），合计实发 **5 次**麦蕊请求，写临时目录、未重试。除此以外，未经另行指定禁止发起真实外部请求。
- **过渡红线**：R1–R4 期间严禁触碰或删除旧工作库，严禁读取或打印 `.licence` 等真实证书/密钥内容。

<a id="daily-isolated"></a><a id="source-handoff-20261224"></a><a id="stock-query-etf-current"></a><a id="etf-share-replay-20261216"></a><a id="usability-20261210"></a><a id="美债与来源限制"></a><a id="timeline"></a><a id="download-result-20261211"></a><a id="etf-nav-resume-20261212"></a><a id="etf-price-change-20261212"></a><a id="four-pages-20261214"></a><a id="hot-reload-20261216"></a><a id="long-index-research-20261215"></a><a id="optimization-20261212"></a><a id="overview-cache-20261215"></a><a id="overview-cnindex-20261215"></a><a id="overview-etf-20261213"></a><a id="overview-exchanges-20261215"></a><a id="overview-recheck-20261214"></a><a id="overview-szse-day-k-20261215"></a><a id="sqlite-contention-20261213"></a><a id="stock-current-close-20261215"></a><a id="stock-manual-capital-20261216"></a><a id="stock-pingan-update-20261213"></a><a id="stock-query-first-download-pilot"></a><a id="stock-query-on-demand-gaps"></a><a id="stock-szse-close-20261201"></a><a id="szse-page-network-20261211"></a><a id="update-review-20261214"></a><a id="valuation-comparison-20261223"></a>

## 历史记录定位

- 2026-12-25 试运行退回原因分析与方案 1 蓝图：[05-全项目全面审查与方案一重构蓝图-2026-12-25.md](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md)（本机忽略目录）。
- 2026-12-25 R0 改前全部旧状态、T1–T7 隔离记录与 12-24 定向交验记录：[status.md.txt](archive/rules-20261225/status.md.txt)。
- 按月历史结项：[2026-11.md](archive/status-log/2026-11.md) · [2026-12.md](archive/status-log/2026-12.md)。
- 路线图：[Roadmap-Tree.md](Roadmap-Tree.md) · 文档分工：[AGENTS.md](../AGENTS.md#现行文档职责表全仓唯一)。
