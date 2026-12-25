# 当前项目状态

**2026-12-25 · 本人确认 R4 首次试运行反馈修复已通过独立审查。三项交易所问题修复与单任务取消已本地提交，等待本人复验。**

本人已于 2026-12-25 正式拍板：趁全新日常库仍为空库，按 [05-全项目全面审查与方案一重构蓝图](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md) 推进 **R0 → R6**，所有能用麦蕊接口获取的数据优先使用麦蕊。此前历史状态与试运行记录完整归档于 [status.md.txt](archive/rules-20261225/status.md.txt)。

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 状态 | 说明 |
|---|---|---|
| **R0 · 规则与文档瘦身定稿** | **已完成（2026-12-25）** | 已将 14 份旧文档完整归档至 `docs/archive/rules-20261225/`，移除 3 份重复规则文件，消除 7 处冲突（免费一票否决、手写契约、过度防御条款、美债正文残留、PRD 矛盾、旧路线图、僵化设计稿规则），将 8 条工程底线写入 [AGENTS.md](../AGENTS.md#产品与工程底线)，重写麦蕊优先数据源总表与方案 1 架构文档 |
| **R1 · 新关系型 SQLite 底座** | **已完成（独审通过）** | [独立存储模块](../python/src/pmi/store/__init__.py)含 15 张表，结构版本为 2。4 项 P1 和 3 项 P2 已修复，本人确认独立复审通过。19 项[隔离测试](../README.md#验证入口)通过。外网 0 次，未接入旧服务，未触碰旧工作库、验收库或真实证书 |
| **R2 · 麦蕊优先适配器层** | **已完成（独审通过）** | [独立适配器](../python/src/pmi/sources/__init__.py)覆盖 8 类麦蕊主源与保留渠道。首次审查发现越界行与当日缺线影响历史入库、前收字段误读、深市合并前板块遗漏、旧包依赖和错误处理问题。已修复 5 项 P1 与 2 项 P2，本人确认独立复审通过。34 项适配器测试和 19 项存储测试通过。本轮离线修复，新增外部请求 0 次，未接入运行服务 |
| **R3 · 精简版四大业务服务** | **已完成（本人确认独立复审通过）** | [独立服务](../python/src/pmi/services/__init__.py)覆盖四指数与三市、沪深个股、全市场 ETF 与四只核心观察池、数据控制台。19 项存储、34 项适配器、43 项服务测试全部通过，共 96 项。使用临时空库和合成响应，外网 0 次。未接入旧服务 |
| **R4 · 精简 API 与最小前端适配** | **首次试运行反馈修复独审通过，待本人复验** | 前一版 [R4 复审通过并本地提交](archive/status-log/2026-12.md#r4-20261225)。本轮同步[后端](../python/src/pmi/web/__init__.py)、[顶部任务条](../apps/desktop/src/web/Jobs.tsx)和[控制台](../apps/desktop/src/web/Console.tsx)。自动生成 26 条路径的 [OpenAPI](../contracts/web.openapi.json) 和 [TS 类型](../apps/desktop/src/web.d.ts) |
| **R5 · 清理退役代码/旧库/美债，推 GitHub** | 待启动 | 经本人确认清单后删除 4 代退役代码、旧工作库与美债数据，全量核验并打标签推送 |
| **R6 · UI 重做** | 后续独立阶段 | 基于干净稳定的 REST API 独立重做桌面界面 |

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 已确认的遗留项与授权边界

- **授权与下一步**。分支 `feat/v1-clean-rebuild`，R1 为 `f2185ed`，R2 为 `5acf0bc`，R3 为 `d9f7382`，R4 首版为 `6a2c162`。本人确认首次试运行反馈修复独立审查通过，授权单独本地提交，随后停在 R4 等待本人复验。不推送、不合并、不进入 R5。回退可恢复到 `6a2c162`，结构版本仍为 2，无需迁库。
- **新版入口**。仓库根运行 `npm --prefix apps/desktop start`，前后端固定为 `127.0.0.1:5173` 和 `127.0.0.1:8000`，只用新目录 `.local-data/thewolf-v1/`。有关用法与配置见 [README](../README.md)。
- **深交所公告**。[annList](../python/src/pmi/sources/disclosures.py) 由每页 100 条改为 50 条。声明总数有效但实收不足时按日期二分，最多 5 层。截断页不入库，保留拆段线索，核对分段合计，重试只续缺页和未覆盖区间。完整旧页和空回执仍复用，沪市仍为每页 100 条。
- **深市日报**。对 2024-01-02 的 `1803_sczm` 只读请求 1 次，返回 200。tab1 的 `recordcount` 为 0 但有数据，`lbmc` 的主板 A 股、主板 B 股和创业板 A 股前有 6 个 `&nbsp;`。原解析先删空白再解实体，类别匹配因此失败。现[先解码再清理空白](../python/src/pmi/sources/exchange.py)，保留原有板块和金额口径。缺失或重复时列出脱敏后的类别。
- **北市日报**。同日 `dailyReport.do` 请求 2 次。原请求返回 302，Location 为 `www.bse.cn/marketStatController/dailyReport.do`，查询串已省略。改用统计页 `https://www.bse.cn/static/statisticdata.html` 作 Referer、`Accept: application/json` 及 `TheWolf/0.1` 后返回 200。正文为 `null([...])`，共 8 行，含 `rq`、`xxzrlx`、`hqcjsl`、`hqcjje`。只核实这组请求头该次可用，不能判定单个头的作用或批量限速。沿用既定股票分类与元单位，未重新核定金融口径。[发送端](../python/src/pmi/sources/core.py)不跟随跳转，不自动重发，302 原因仅显示安全的公开目标信息。
- **单任务取消**。顶部任务条和“数据控制台 → 更新记录”均可取消指定任务。排队立即取消。运行中单独通知当前任务，在途请求保存后停止，其他任务照常执行。记录保留实际用量、进度和“用户手动取消”原因。接口返回 `cancelled` 后可点“重试”，重启仍只续未完成部分。
- **本轮[隔离检查](../README.md#验证入口)**。四组 unittest 全部通过，共 119 项（store 19、sources 37、services 48、[web](../python/tests/test_web.py) 15）。`npm run generate:web`、`npm run check:web`、前端 `typecheck`、`build`、[浏览器交互](../apps/desktop/scripts/web.test.mjs) `test:web`、`npm run check:docs` 与 `git diff --check` 均通过。覆盖旧页复用、截断拆段、总数冲突、断点重试、两处取消入口、其他任务继续执行和重启续办。构建仍有图表包 543.96 kB 超过默认 500 kB 的提醒。
- **验证边界**。本轮仅发出上述 3 次免费官方 GET（深交所 1/2、北交所 2/2）。未跟随跳转、未绕过访问限制。麦蕊 0 次，未读取真实凭据、清单或任何工作库、试运行库、验收库。自动化使用临时库、合成响应与随机回环端口，未启动常驻服务。未实取公告、未进行批量联网测试，修复后尚待本人复验。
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
