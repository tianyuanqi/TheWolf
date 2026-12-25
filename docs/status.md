# 当前项目状态

**2026-12-25 · 本人确认同花顺行业页与 ETF 净值重试两项修复已通过独立复审。修复已本地提交，停在 R4。**

本人已于 2026-12-25 正式拍板：趁全新日常库仍为空库，按 [05-全项目全面审查与方案一重构蓝图](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md) 推进 **R0 → R6**，所有能用麦蕊接口获取的数据优先使用麦蕊。此前历史状态与试运行记录完整归档于 [status.md.txt](archive/rules-20261225/status.md.txt)。

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 状态 | 说明 |
|---|---|---|
| **R0 · 规则与文档瘦身定稿** | **已完成（2026-12-25）** | 已将 14 份旧文档完整归档至 `docs/archive/rules-20261225/`，移除 3 份重复规则文件，消除 7 处冲突（免费一票否决、手写契约、过度防御条款、美债正文残留、PRD 矛盾、旧路线图、僵化设计稿规则），将 8 条工程底线写入 [AGENTS.md](../AGENTS.md#产品与工程底线)，重写麦蕊优先数据源总表与方案 1 架构文档 |
| **R1 · 新关系型 SQLite 底座** | **已完成（独审通过）** | [独立存储模块](../python/src/pmi/store/__init__.py)含 15 张表，结构版本为 2。4 项 P1 和 3 项 P2 已修复，本人确认独立复审通过。19 项[隔离测试](../README.md#验证入口)通过。外网 0 次，未接入旧服务，未触碰旧工作库、验收库或真实证书 |
| **R2 · 麦蕊优先适配器层** | **已完成（独审通过）** | [独立适配器](../python/src/pmi/sources/__init__.py)覆盖 8 类麦蕊主源与保留渠道。首次审查发现越界行与当日缺线影响历史入库、前收字段误读、深市合并前板块遗漏、旧包依赖和错误处理问题。已修复 5 项 P1 与 2 项 P2，本人确认独立复审通过。34 项适配器测试和 19 项存储测试通过。本轮离线修复，新增外部请求 0 次，未接入运行服务 |
| **R3 · 精简版四大业务服务** | **已完成（本人确认独立复审通过）** | [独立服务](../python/src/pmi/services/__init__.py)覆盖四指数与三市、沪深个股、全市场 ETF 与四只核心观察池、数据控制台。19 项存储、34 项适配器、43 项服务测试全部通过，共 96 项。使用临时空库和合成响应，外网 0 次。未接入旧服务 |
| **R4 · 精简 API 与最小前端适配** | **两项复验修复独立复审通过，已本地提交** | [R4 首版](archive/status-log/2026-12.md#r4-20261225)及[首次试运行修复](archive/status-log/2026-12.md#r4-trial-20261225)已经本人确认独审通过并本地提交。本轮仅修改行业页读取、通用 gzip 解压和 ETF 重试查缺，API 仍为 26 条路径 |
| **R5 · 清理退役代码/旧库/美债，推 GitHub** | 待启动 | 经本人确认清单后删除 4 代退役代码、旧工作库与美债数据，全量核验并打标签推送 |
| **R6 · UI 重做** | 后续独立阶段 | 基于干净稳定的 REST API 独立重做桌面界面 |

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 已确认的遗留项与授权边界

- **授权与下一步**。分支 `feat/v1-clean-rebuild`，R1 为 `f2185ed`，R2 为 `5acf0bc`，R3 为 `d9f7382`，R4 首版为 `6a2c162`，首次试运行修复为 `ef329cd`。本人确认两项复验修复独立复审通过，授权本地提交一次。提交后停在 R4，不推送、不合并、不进入 R5。回退可恢复到 `ef329cd`，无需迁库。
- **新版入口**。仓库根运行 `npm --prefix apps/desktop start`，前后端固定为 `127.0.0.1:5173` 和 `127.0.0.1:8000`，只用新目录 `.local-data/thewolf-v1/`。有关用法与配置见 [README](../README.md)。
- **同花顺行业对比**。[行业页和指标请求的 Referer](../python/src/pmi/sources/f10.py) 统一为 `/{code}/field.html`。先以 UTF-8 解码并移除 BOM，失败后回退 GB18030，兼容 GBK。[HTTPS 读取](../python/src/pmi/sources/core.py)仍请求 identity。收到 gzip 时按传输字节核对 Content-Length，再限量解压。压缩正文和解压结果均不得超过 16 MiB，截断、损坏或超限时不入库。
- **ETF 净值重试**。原先只要缺少麦蕊原值，重试就会重新请求已由管理人补齐的日期。现按[原失败范围](../python/src/pmi/services/runner.py)逐日[核对两项净值](../python/src/pmi/services/planning.py)。主辅源合计已齐时直接复用，不再扣额度。只对仍缺单位或累计净值的日期分段请求。保留原失败记录、来源与实际用量。
- **本轮[离线检查](../README.md#验证入口)**。四组 unittest 共 122 项全部通过（store 19、sources 39、services 49、web 15）。覆盖行业页编码与 Referer、gzip 限量解压和损坏响应、重启后已齐零重发及不连续缺日。另用合成 gzip 验证解压至 16 MiB 可读，多 1 字节即拒收。`npm run check:web`、前端 `typecheck`、`build`、`test:web`、`npm run check:docs` 和 `git diff --check` 均通过。构建仍有图表包 543.96 kB 超过默认 500 kB 的提醒。
- **验证边界**。本轮外网请求 0 次，全部使用合成回包、临时库和隔离回环服务。未读取真实凭据、清单或试运行库、工作库、验收库，未启动常驻服务。未联网验证同花顺现网页面或实际基金回包。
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
