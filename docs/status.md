# 当前项目状态

**2026-12-25 · R4 的 4 项 P1 和 2 项 P2 已离线修复，本人确认独立复审通过。已本地提交，等待本人真实试运行验收。**

本人已于 2026-12-25 正式拍板：趁全新日常库仍为空库，按 [05-全项目全面审查与方案一重构蓝图](../review-artifacts/2026-12-22-TheWolf-改造计划/05-全项目全面审查与方案一重构蓝图-2026-12-25.md) 推进 **R0 → R6**，所有能用麦蕊接口获取的数据优先使用麦蕊。此前历史状态与试运行记录完整归档于 [status.md.txt](archive/rules-20261225/status.md.txt)。

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 状态 | 说明 |
|---|---|---|
| **R0 · 规则与文档瘦身定稿** | **已完成（2026-12-25）** | 已将 14 份旧文档完整归档至 `docs/archive/rules-20261225/`，移除 3 份重复规则文件，消除 7 处冲突（免费一票否决、手写契约、过度防御条款、美债正文残留、PRD 矛盾、旧路线图、僵化设计稿规则），将 8 条工程底线写入 [AGENTS.md](../AGENTS.md#产品与工程底线)，重写麦蕊优先数据源总表与方案 1 架构文档 |
| **R1 · 新关系型 SQLite 底座** | **已完成（独审通过）** | [独立存储模块](../python/src/pmi/store/__init__.py)含 15 张表，结构版本为 2。4 项 P1 和 3 项 P2 已修复，本人确认独立复审通过。19 项[隔离测试](../README.md#验证入口)通过。外网 0 次，未接入旧服务，未触碰旧工作库、验收库或真实证书 |
| **R2 · 麦蕊优先适配器层** | **已完成（独审通过）** | [独立适配器](../python/src/pmi/sources/__init__.py)覆盖 8 类麦蕊主源与保留渠道。首次审查发现越界行与当日缺线影响历史入库、前收字段误读、深市合并前板块遗漏、旧包依赖和错误处理问题。已修复 5 项 P1 与 2 项 P2，本人确认独立复审通过。34 项适配器测试和 19 项存储测试通过。本轮离线修复，新增外部请求 0 次，未接入运行服务 |
| **R3 · 精简版四大业务服务** | **已完成（本人确认独立复审通过）** | [独立服务](../python/src/pmi/services/__init__.py)覆盖四指数与三市、沪深个股、全市场 ETF 与四只核心观察池、数据控制台。19 项存储、34 项适配器、43 项服务测试全部通过，共 96 项。使用临时空库和合成响应，外网 0 次。未接入旧服务 |
| **R4 · 精简 API 与最小前端适配** | **独立复审通过，待本人真实试运行验收** | [FastAPI](../python/src/pmi/web/__init__.py)直接封装 Services，[工作台](../apps/desktop/src/App.tsx)四页已切换，自动生成 25 条路径的 [OpenAPI](../contracts/web.openapi.json) 和 [TS 类型](../apps/desktop/src/web.d.ts)。尚未启动真实试运行 |
| **R5 · 清理退役代码/旧库/美债，推 GitHub** | 待启动 | 经本人确认清单后删除 4 代退役代码、旧工作库与美债数据，全量核验并打标签推送 |
| **R6 · UI 重做** | 后续独立阶段 | 基于干净稳定的 REST API 独立重做桌面界面 |

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 已确认的遗留项与授权边界

- **授权与下一步**。同一分支 `feat/v1-clean-rebuild`，R1 为 `f2185ed`，R2 为 `5acf0bc`，R3 为 `d9f7382`（[复审与结项](archive/status-log/2026-12.md#r3-20261225)）。本人授权本地提交 R4，提交后停下等待本人真实试运行验收。不推送、不合并主分支、不进入 R5。
- **新版入口**。仓库根运行 `npm --prefix apps/desktop start`，前后端固定为 `127.0.0.1:5173` 和 `127.0.0.1:8000`。只使用新目录 `.local-data/thewolf-v1/`。前端仅用一次健康检查，四页不依赖旧接口、旧调度器或旧契约。旧源码与旧库保留原状，回退只需还原本轮代码至 R3，无需迁库。
- **用户操作**。额度按北京时间从 0 自动计数，可在控制台校准本机记录。股票与 ETF 共用“下载数据 / 更新数据”。ETF 公告、定期报告和观察池机构持仓单独“加载报告”。股票只显示一套市值，图表仅在选中停牌日时标记。日常页面已移除盘后开关、整页历史日、观察池快照、股东明细、试运行提示与首次额度核对。
- **失败处理**。任务记录先入库，单线程按提交顺序执行。明细默认收起，明确失败提示原因并可立即重试。重试等待后续分页和 PDF 结束后再结算，重启不自动取数。清单损坏不影响读取缓存，凭据只在准备向麦蕊发送 HTTPS 请求时按别名读取，未发送不计费。
- **首次独审退回的 4 项 P1**。原清单忽略了 `valid_before` 和无匹配的 `current`，现按北京日把首个不可用日期折算成前一可用日，日期冲突或找不到优先文件时整份清单停用。原 Web 测试需要额外包，现直接在进程内调用 ASGI。原退出流程会执行完所有排队任务，现取消排队，已发出的请求处理完即停止，保留进度并标为未完成。原图表切参数会卸载并重置缩放，现同一资源保留图表，单独选日只更新标记线，切换标的立即清空旧数据。
- **首次独审退回的 2 项 P2**。原分红字段 `edate` 缺少中文映射，现显示“股权登记日”。原控制台按名称判断更新资格，遗漏未取目录时的核心 ETF。现[缓存清单](../python/src/pmi/services/console.py)返回 `can_update`，四只核心 ETF 即使没有名称也可单只、历史补缺或批量更新，普通目录外标的仍不放行。
- **本轮[离线检查](../README.md#验证入口)**。四组 unittest 通过 110 项（store 19、sources 34、services 43、[web](../python/tests/test_web.py) 14）。Web 组仅设置 `PYTHONPATH=python/src`，直接用项目虚拟环境运行。`npm run check:web`、前端 `typecheck`、`build`、[浏览器交互](../apps/desktop/scripts/web.test.mjs) `test:web`、`npm run check:docs` 和 `git diff --check` 均通过。[项目地图](Project-Map/index.html)与自动契约已同步。浏览器测试使用本机已有的 Playwright 与 Chrome，未安装依赖。构建保留图表包 543.96 kB 超过默认 500 kB 的提醒。
- **验证边界**。临时空库、合成回包和随机回环端口覆盖查目录、个股、ETF、总览、手动重试、跨日增量与重启复用。外网请求 0 次，未读取真实证书或真实清单，未操作旧工作库、验收库或新日常库，未启动常驻 5173/8000。停机测试通过 FastAPI 退出流程验证在途请求、取消排队与重启续办。未实测固定端口下按 Ctrl+C、真实来源与凭据或长历史首单耗时，未由本人验收。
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
