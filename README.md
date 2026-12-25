# TheWolf

个人本地行情研究工具，处于本地开发阶段。Python 提供本地服务，`apps/desktop` 是 React 浏览器应用。云端部署要求在实际部署前另定。

[启动](#启动) · [验证改动](#验证入口) · [异常排查](docs/Troubleshooting.md) · [本机日志](#本机日志) · [文档导航](#文档导航) · [当前状态](docs/status.md)

## 最小必读入口

- 开工先看[协作规则与 8 条工程底线](AGENTS.md)和[当前状态](docs/status.md)。按[自主边界](AGENTS.md#自主边界)执行，推送、合并主分支和删分支均须本人明确授权。
- 涉及产品或金融行为，查 [PRD](docs/PRD-V0.1.md) 和[业务约束](docs/Business-Constraints.md)。涉及外部数据，查[麦蕊优先数据源总表](docs/Data-Sources-V0.1.md#数据源清单)。
- 方案 1 阶段由本地 FastAPI/Pydantic 定义接口并自动导出精简 OpenAPI 与 TS 类型，禁止手改生成物；旧版手写契约与历史规则快照见[归档说明](docs/archive/rules-20261225/README.md)。源码与合成夹具纳入版本管理，审查报告、截图、日志、原件、真实数据和私有配置仅在本地保全。

<a id="固定验收与日常入口"></a>

## 启动

> [精简版 R3 服务](python/src/pmi/services/__init__.py)只接受手动操作，ETF 报告由 `load_reports` 单独加载。本阶段尚未切换 API 和前端。以下启动命令、页面及定时行为描述的是旧运行服务，离线验证 R3 只用[隔离测试](#验证入口)。

### 本地数据与环境

- 使用已有 Node 22.12+、`apps/desktop/node_modules` 和 `python/.venv`。前后端使用同一份[本机私有配置](#启动配置和旧入口)，只监听 `127.0.0.1`。日常、开发与验收共用当前工作区的一套服务，已启动时直接打开 [5173 首页](http://127.0.0.1:5173/)。
- 后端沿用已确认的维护和定时任务，启动可能写入数据。指数、量额和 ETF 共用 SQLite 工作库与原件池。普通开发和验收不复制工作库、不制作发布包。数据保护见[业务约束 §5](docs/Business-Constraints.md#5-数据保留与恢复)。

### 单独启动和一起启动

| 想启动的部分 | 在仓库根目录执行 | 启动结果 |
|---|---|---|
| 一起启动 | `npm --prefix apps/desktop start` | 后端使用 8000，就绪后自动打开 5173 |
| 仅后端 | `npm --prefix apps/desktop run backend` | 在 8000 提供 API。也可用 `python/.venv/bin/python -B python/run_backend.py` |
| 仅前端 | `npm --prefix apps/desktop run frontend` | 打开 [5173](http://127.0.0.1:5173/)。启动时调用一次 Python 导出公开连接参数，不会启动后端或执行下载 |

单独启动用两个终端，顺序不限。后端就绪后页面自动连接并读取本地资料。按 `Ctrl+C` 停止本次启动的服务，分开启动时两个终端各按一次。切换方式前只停自己启动的服务，端口冲突时不改号、不接管未知进程。

[行情总览](http://127.0.0.1:5173/) · [大资金动向](http://127.0.0.1:5173/?page=fund-flows) · [标的查询](http://127.0.0.1:5173/?page=stock-query) · [数据控制台](http://127.0.0.1:5173/?page=data-console) · [IDE 与启动选项](#启动配置和旧入口) · [热更新](#热更新)

## 验证入口

用 `npm run check -- --plan` 预览分组、兜底原因和检查项，不跑测试、不碰端口。实际检查在仓库根目录运行下表命令。

| 需要检查什么 | 命令 |
|---|---|
| 当前改动，包括暂存、未暂存、删除、改名前后和未忽略的新文件 | **`npm run check`** |
| 连同本地某次提交之后到 HEAD 的改动 | `npm run check -- --base HEAD~1`，可将 `HEAD~1` 换成本地提交号 |
| 只查文档、本地链接和地图关联，不启动浏览器 | `npm run check:docs` |
| 方案 1 独立关系库、原件、任务与额度（仅临时合成库） | `PYTHONPATH=python/src python/.venv/bin/python -B -S -m unittest discover -s python/tests -p 'test_store*.py' -v` |
| 方案 1 来源适配器（临时库、合成回包，不发外部请求） | `PYTHONPATH=python/src python/.venv/bin/python -B -m unittest discover -s python/tests -p 'test_sources*.py' -v` |
| 精简版 R3 独立业务服务（手动更新、独立报告、临时空库、合成回包） | `PYTHONPATH=python/src python/.venv/bin/python -B -m unittest discover -s python/tests -p 'test_services*.py' -v` |
| 个股，或单只 ETF 与大资金动向 | `npm run check:stock` 或 `npm run check:etf` |
| 行情总览（含三市和周期更新），或数据控制台 | `npm run check:overview` 或 `npm run check:console` |
| 美债及其依赖的存储完整性、原件同步、导入、写入与恢复 | `npm run check:treasury` |
| 固定入口的启动、退出和端口冲突 | `npm run check:fixed` |
| 确需全量核验时，含固定入口、全部单测、契约、临时构建和页面联调 | `npm run check:full` |

- [自动选测](tools/checks/plan.mjs)按目录和文件名选整组，补查跨模块调用者并去重。全局入口、共享存储或无法识别的路径会跑全部隔离业务组和临时构建。未识别时列出路径和兜底原因。手动选组只跑指定组。
- 地图不参与选测。涉及文档、地图或检查工具时，另查地图与链接，检查失败仍会报错退出。改动离线地图或其检查器时还会打开四份图文。纯 Markdown 或无改动时只查文档和 Git 差异。
- **统一检查中只有 `check:fixed` 与 `check:full` 短时占用 5173 和 8000。** 两个端口都须空闲，冲突或无法确认时直接报错，不关闭已有服务。其余联调用临时端口。
- 按需使用已有 Python 3.12、前端与契约工具、Playwright 和 Chrome。根目录无需装依赖。测试使用合成数据，不执行真实采集、工作库维护或发布。失败返回非零状态，若保留临时目录会显示位置。

用 `npm run check -- --plan python/src/pmi/market_data/etf_query/share_review.py` 可预览 ETF 折算的检查范围。指定路径只用于模拟。选组不能代替[业务约束](docs/Business-Constraints.md)、[影响核对](docs/Acceptance-Checklist.md#impact)、适用的独审和本人验收。排查失败见[单项检查](#单项检查)。

## 文档导航

以下 HTML 可在本地直接打开。保留 `docs/` 相对目录，配套页面共用 `guide-assets/` 和地图资源。示例均为合成数据，实际配置、额度余额和覆盖进度以本机为准。

| 要查的问题 | 建议入口 |
|---|---|
| 页面数字从哪里来 | [项目地图](docs/Project-Map/index.html) · [指数日 K](docs/Project-Map/index.html#overview/index) · [采集流程](docs/Project-Map/index.html#source/sse-dayk/flow) · [收盘点位溯源](docs/Project-Map/index.html#metric/close/display) |
| 何时更新，失败后等多久 | [数据更新机制](docs/Update-Mechanism/index.html)涵盖首次下载、补缺、重试、额度与停机 |
| 有收盘没市值、申赎留空或更新卡住 | [异常排查](docs/Troubleshooting.md)按症状找原因，结合[本机日志](#本机日志)核对原单 |
| 两个页面的同名指标为什么不同 | [指标口径对照](docs/Metric-Comparison/index.html)并排比较来源、计算、缺项和字段，也可[自选两项](docs/Metric-Comparison/index.html#custom) |
| 页面、服务和任务怎么衔接 | [系统架构图](docs/System-Architecture/index.html) · [数据库关系](docs/System-Architecture/index.html#database) · [任务执行](docs/System-Architecture/index.html#task) · [架构正文](docs/Architecture-V0.1.md#data-relationships) |
| 改动后查哪些页面 | [四页验收清单](docs/Acceptance-Checklist.md) · [影响范围](docs/Acceptance-Checklist.md#impact) · [验证入口](#验证入口) |
| 已保存哪些字段和期间 | [数据模型](docs/Data-Model-V0.1.md) · [历史盘点与读取条件](docs/Data-Model-V0.1.md#data-reading) |
| 哪些功能已有页面，哪些只有后台或设计稿 | [功能结构](docs/Functional-Structure.md) · [产品数据依赖](docs/PRD-V0.1.md#feature-data-dependencies) |
| 来源是否准入，当前授权到哪一步 | [来源唯一清单](docs/Data-Sources-V0.1.md#数据源清单) · [进度与未关闭问题](docs/status.md#open-issues) |
| 如何启动、排错或对照设计稿 | [热更新](#热更新) · [配置示例](#启动配置和旧入口) · [页面与设计稿对照](#页面与设计稿对照) |
| 如何更新本地资料 | [历史年限](#配置历史下载年限) · [总览更新](#行情总览手动更新) · [盘后补数](#指数日-k-盘后补数) · [股票和 ETF](#标的查询) · [数据控制台](#数据控制台与麦蕊证书) |
| 如何维护美债或恢复数据 | 美债已停用待 R5 退役（旧说明：[美债日更](#美债日常更新) · [历史导入](#美债本地接入与手动增量)）· [备份与恢复](#基线与恢复) |
| 如何开发、交接与查旧规则 | [架构](docs/Architecture-V0.1.md) · [路线图](docs/Roadmap-Tree.md) · [编码规范](docs/Coding-Standards.md) · [协作规则/独审/交接](AGENTS.md) · [2026-12-25 规则归档](docs/archive/rules-20261225/README.md) |

地图维护按[协作规则](AGENTS.md#默认做法)执行。[功能](docs/Project-Map/data/features.js)里的 `tests`、`alsoCheck` 仅供查阅。更改编号或规则时，对照[来源](docs/Project-Map/data/sources.js)、[指标](docs/Project-Map/data/metrics.js)和[实现依据](docs/Project-Map/assets/links.js)，核对相关验收场景、指标对照、更新时间、异常和架构关系。

## 运行与排错

### 本机日志

后端每行记录一个 JSON 事件。默认位置见下方命令，自定义配置时使用配置文件同级的 `logs` 目录。日志用 UTC，页面用北京时间。日志文件约 5 MiB 轮换，保留当前和此前 4 份。不保存原文、证书、完整地址或私有配置。

- 实时查看用 `tail -f .local-data/logs/backend.log`，按标的查历史用 `grep -h '000001.SZ' .local-data/logs/backend.log*`。
- 先按标的和操作时间查 `request`，[找到同一笔操作](docs/Troubleshooting.md#evidence)。`service.start`、`service.configured`、`service.stop` 记录服务起止与装配，`job.start`、`job.end` 记录任务起止。
- [返回成功却缺数据](docs/Troubleshooting.md#save)时核对 `count` 和 `reported`。`activity.resumed` 是复用的日报数，`prices.reused` 的 `count` 是按当次规则复核后复用的原件数。[进度不动](docs/Troubleshooting.md#waiting)时区分发送前登记、短重试和收盘数据迟到。

### 热更新

- **前端**默认热更新 `apps/desktop/src` 中的 React 和 CSS。能局部替换时保留选择和输入，入口变化可能整页刷新。
- **后端**仅热更新[清单内的查询和展示函数](python/src/pmi/hot_reload.py)。当前请求、下载和后台检查结束后切换，刷新页面即可读到新结果。
- **金融计算、下载、清洗与写库禁止热更新。** 延迟加载、新进程和混改文件均沿用启动版。清单外函数、增删函数、参数、导入或常量变更要先在隔离环境验证，再等任务结束重启后端。联启时重启整个项目。重启不会验证公式或数据。
- 热更新程序本身变化时重启对应服务。私有配置、[历史年限](#配置历史下载年限)或接口契约生成物变更后重启两端，再进 [5173 首页](http://127.0.0.1:5173/)。
- 没生效时看后端窗口或[日志](#本机日志)。`reload.ready` 表示就绪，`reload.waiting` 等空闲，`reload.applied` 已加载，`reload.restart_required` 需重启，`reload.deferred` 保留旧版。语法错误修好后再保存，结构变化按窗口提示处理。

### 启动配置和旧入口

配置优先使用显式 `--config`，默认读取 `.local-data/config.json`。下方示例不授予写权限。缺少配置时报告原因，不自行建库或生成样本。

<details><summary>IDE、启动选项、代理与旧入口</summary>

- **VS Code** 打开项目根目录，选择「终端 → 运行任务」，运行 [任务列表](.vscode/tasks.json) 中相应的 TheWolf 任务。
- **IntelliJ IDEA / PyCharm** 已启用 Node.js 和 npm 支持时，打开项目根目录，在运行配置中选择 [前端](.run/TheWolf-frontend.run.xml)、[后端](.run/TheWolf-backend.run.xml) 或 [联启](.run/TheWolf-start.run.xml)。也可在 [package.json](apps/desktop/package.json) 的 `scripts` 旁点击运行。Python 调试时选 `python/.venv/bin/python` 为解释器，直接运行 [run_backend.py](python/run_backend.py)。
- `npm --prefix apps/desktop start -- --no-open` 联启但不自动打开页面。`dev` 和 `start:fixed` 继续指向联启入口。
- 本机已有 `TheWolf-daily.command` 时也可双击联启。该快捷方式不随仓库分发。后端默认读取 macOS 代理。切换网络或 VPN 后如需重启，先在原窗口按 `Ctrl+C`。要继承终端设置的代理和例外地址，用 `npm --prefix apps/desktop start -- --inherit-proxy`，已有快捷方式也可在该终端运行 `./TheWolf-daily.command --inherit-proxy`。
- 兼容旧 `runtime-release.json` 指向的配置或 `market-overview.json`。配置只读一次，在内存中统一使用 5173 和 8000，不改写私有文件、数据根或金融写权限。直接运行工作区，不要求搬动旧包或扫描 `.local-releases/`。旧连接描述在重启后失效，HTTP 契约与生成物仍须匹配，端口变化不改变 SQLite 结构或金融规则。
- 旧地址 `/market/overview.html` 返回当前入口，清除同源页面资源缓存，保留操作记录、偏好和 Cookie。若 Chrome 仍自动跳转，可打开一次[重置旧首页缓存](http://127.0.0.1:5173/market/overview.html?entry-reset=1)，之后继续使用根地址，无需清理全部浏览器数据。

</details>

<details><summary>显式指定私有配置，示例未启用金融写入、采集或周期更新</summary>

配置只存本机，路径须为规范绝对路径。`data_root` 指向已导入并核验的统一 SQLite 目录，`activity.root` 和 `etf_flow.root` 如有配置须指向同一目录。`runtime_base` 须在仓库和数据根之外，私有目录权限 700。服务不会自行建库或转换旧格式。

```json
{
  "python": "/absolute/project/python/.venv/bin/python",
  "data_root": "/absolute/private/market-store",
  "runtime_base": "/absolute/private/runtime",
  "service_port": 8000,
  "browser_port": 5173
}
```

- 联启并打开页面用 `npm --prefix apps/desktop start -- --config /absolute/private/config.json`。
- 只联启用 `npm --prefix apps/desktop start -- --config /absolute/private/config.json --no-open`。

托管入口核对配置，生成基础连接、指数和可选量额、ETF 描述。只管理自己启动的进程，退出后核对本次端口释放。价格写权限、启动集合、请求和字节预算、量额根与周期额度必须显式配置，见 [managed_config.py](python/src/pmi/managed_config.py) 及服务 `--help`。未授权不得启写。周期账本缺失或损坏时拒绝启动，不自动建账、重置或修复。

ETF 默认未配置。仅为已有获准资料将下例的 `etf_flow` 字段加入上面的基础配置。配置与证据文件须独立存在并通过冻结校验。此段只读，不初始化历史、不取数、不自动恢复。观察池和证据结构见 [ETF 需求](docs/tasks/ETF-Requirements-Draft-20261105.md)、[模型](python/src/pmi/market_data/etf_flow/model.py)和[证据](python/src/pmi/market_data/etf_flow/evidence.py)。隔离测试使用合成夹具。

```json
{
  "etf_flow": {
    "root": "/absolute/private/market-store",
    "configuration": "/absolute/private/etf-pool.json",
    "evidence": "/absolute/private/etf-evidence.json",
    "grant": null, "write_enabled": false, "refresh_revision": null
  }
}
```

独立进程用 `--etf-root`、`--etf-configuration`、`--etf-evidence` 生成 `describe-etf-config`，宿主用 `WOLF_ETF_BROWSER_CONFIG` 读取公开描述，不能以 API 响应代替预期配置。查询、扩展数据范围和金融写入分别遵守[自主边界](AGENTS.md#自主边界)。

</details>

## 单项检查

从仓库根目录按需定位单项失败。依赖见 [Python](python/requirements.lock)、[前端](apps/desktop/package-lock.json)、[契约 Python](tools/contracts/requirements.lock) 和[契约 Node](tools/contracts/package-lock.json) 锁文件，不自动安装。

<details><summary>Python 全量发现、启动与热更新、前端类型和契约检查</summary>

**以下两条命令都会运行 `FixedEntryTests`，须先确认 5173 和 8000 均空闲。** 按需选用其中一条。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest discover -s python/tests
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_b1_managed
```

其余生命周期检查使用临时端口。热更新检查用源码副本验证查询、展示与受保护代码的版本。设置[浏览器环境](#开发与隔离检查入口)后也核对 React 和 CSS。

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_hot_reload
node --test apps/desktop/scripts/daily_release.test.mjs apps/desktop/scripts/start_daily.test.mjs apps/desktop/scripts/start_fixed.test.mjs
node --test apps/desktop/scripts/*.test.mjs apps/desktop/scripts/*.test.cjs
node apps/desktop/node_modules/typescript/bin/tsc --noEmit -p apps/desktop/tsconfig.json
PYTHONPATH="python/src:python/.venv/lib/python3.12/site-packages" tools/contracts/.venv/bin/python -B tools/contracts/check_browser.py
tools/contracts/.venv/bin/python -B tools/contracts/generate.py --check
git diff --check
```
</details>

### 开发与隔离检查入口

- 日常启动用固定端口。隔离测试用 `start_daily.mjs --config … --no-open`、专用合成配置和临时端口，固定入口专项测试除外。
- 浏览器检查使用已有 Playwright 和 Chrome，禁止下载或真实取数。导出 `WOLF_PLAYWRIGHT_MODULE` 指向模块绝对目录，可用 `WOLF_BROWSER_EXECUTABLE` 指定 Chrome 可执行文件。`.harness.mjs` 需先由对应 Python 命令生成夹具。只在本次独占临时目录生成合成数据，输出子目录须尚不存在。保全必要证据后只清理本次自有资源，核对进程、端口和临时文件已恢复。

<details><summary>临时构建、首页缓存、行情总览、股票、ETF 与数据控制台</summary>

- 使用 `WOLF_CHECK_ROOT` 前先在同一终端执行第一行。三市检查另用 `WOLF_BSE_CHECK`。隔离检查不证明真实来源可用。
- 观察池用例 `single` 核对空数据与显式发布，`four`、`expanded`、`states` 核对不同配置、历史与缺失状态。版本切换还查首次加载失败后可关闭、重开，确认前没有提交。各页的正常与失败预期见[验收清单](docs/Acceptance-Checklist.md)。

```bash
WOLF_CHECK_ROOT="$(mktemp -d /private/tmp/wolf-master-check-XXXXXX)"
WOLF_VITE_CACHE="$WOLF_CHECK_ROOT/vite-cache" node apps/desktop/node_modules/vite/bin/vite.js build apps/desktop --config apps/desktop/vite.config.ts --configLoader runner --outDir "$WOLF_CHECK_ROOT/build"
# 首页缓存、断线恢复、四指数与三市周期更新
node apps/desktop/scripts/browser_entry_cache.mjs
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/stored_view_fixture.py "$WOLF_CHECK_ROOT/stored-views.json"
WOLF_STORED_FIXTURE="$WOLF_CHECK_ROOT/stored-views.json" node apps/desktop/scripts/stored_views.harness.mjs
WOLF_TEST_ROOT="$WOLF_CHECK_ROOT" PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/market_overview_smoke.py
WOLF_BSE_CHECK="$(mktemp -d /private/tmp/wolf-bse-smoke-XXXXXX)"
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/bse_smoke.py "$WOLF_BSE_CHECK"
# 首次下载、缺日续传、保存失败及盘后模块顺序
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_index_close_update.py
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_etf_stock_close_update.py
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_stock_structured_page test_etf_stock_close_update
# 单只 ETF、下载进度与观察池日值切换
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_etf_query_catalog test_etf_history_sync test_etf_query_download test_etf_manager_nav test_etf_query_events test_etf_query_share_flow test_etf_query_view test_etf_price_change test_etf_shared
node apps/desktop/scripts/etf_query_browser.mjs
node apps/desktop/scripts/stock_download_poll_browser.mjs
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_client_fixture.py "$WOLF_CHECK_ROOT/etf-client.json"
WOLF_ETF_CLIENT_FIXTURE="$WOLF_CHECK_ROOT/etf-client.json" node --test apps/desktop/scripts/etf_flow_client.harness.mjs
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_page_smoke.py "$WOLF_CHECK_ROOT/etf-single" single
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_view_smoke.py "$WOLF_CHECK_ROOT/etf-revisions"
# 数据控制台、首单页面、股本迟到和日志
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_data_console
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/data_console_smoke.py
```
</details>

### 页面与设计稿对照

下列命令只读已运行的 5173 页面与 8000 接口。沿用[浏览器环境](#开发与隔离检查入口)，将参数换成已指定工作库有资料的股票和 ETF 代码，无需下载。脚本对照[总览](design/market/overview.html)、[大资金动向](design/market/fund-flows.html)、[标的查询](design/market/stock-query-sketch.html)和[数据控制台](design/workspace/data-console.html)四份设计稿，比较浅深主题、四种宽度下的计算样式和固定区域尺寸，跳过样例文案与行情数值。

`node apps/desktop/scripts/design_parity.mjs 002245.SZ 510500`

## 行情与资料更新

以下操作可能联网、消耗额度或写入工作库。真实取数和写入按[已确认范围](docs/status.md)执行。有预览时展开核对日期与缺项，补齐历史需另选，范围变化时重新核对。关闭页面不会取消已受理的后台任务。开发验证用[隔离测试](#开发与隔离检查入口)。

### 配置历史下载年限

[history_config.py](python/src/pmi/market_data/history_config.py) 的 `HISTORY_YEARS` 默认为 `3`，只接受整数 `3`、`5` 或 `10`。切换后重启前后端，联启时重启整个项目，再刷新页面手动更新。改年限不会在启动时触发行情下载或删除历史版本。成立较晚的从成立日起算，见[统一取数规则](docs/PRD-V0.1.md#history-years)。

### 行情总览手动更新

- 在[行情总览](http://127.0.0.1:5173/)点「更新数据」，核对日期后点一次「开始更新」。空库先保存四指数，再补量额和沪深北 A 股日报。已有资料只补缺项，三市日报分站并行。官方价格通过本地校验后即可保存，深市早期量额单独补取，补充来源故障不阻止价格入库。
- 总览手动更新没有累计和单日次数限制，北交所无需固定预等一分钟。该规则仅适用于总览手动入口，不扩大已有取数授权。短暂断线或空表可在同一单内复查。收起进度不影响任务，刷新后按原编号查询。
- 若官方行情只缺目标收盘日，保持后端运行。三市成交额等独立项目先处理，缺项按原日期复查，最晚在收盘日次日北京时间 10:00 做最后一轮。实际到达时间取决于来源。关闭后端会停止本单，重启后需手动更新，已核准的同区间原件可复用。

### 指数日 K 盘后补数

以下命令会实际补数。限已单独配置指数写入权限的工作库，沿用该入口原有来源和额度。默认更新已启用的总览指数，任一指数未通过，整批保留原行情。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.after_close --config .local-data/config.json
```

命令打印交易日及结果。`success` 表示已补，`no_new_data` 表示已齐，`failed` 附失败原因。加 `--module etf_shares` 或 `--module stock_daily` 可单独补 ETF 份额或已下载股票日 K，`--module all` 依次运行指数、ETF、个股并分别打印结果。

- **ETF** 按交易日补原观察池份额。上市日可用已有基金报告或凭据文件的 `listings`（身份 `member_id`、上市日 `listed_on`、原件 `source_id`）。已有份额可证明覆盖窗口起点时直接复用。否则查不到上市日就保留原份额并说明原因。
- **个股** 首次按[统一年限](#配置历史下载年限)取日 K，新股从已核实的上市日起算。沪深按缺日续传，深市用深交所「证券历史行情」股票栏，旧日 K 量额另存。北市首次截取官方历史，核实前只列后续缺日。其他已补齐的股票仍会保存。见[三市行情来源](docs/Data-Sources-V0.1.md#stock-three-year-price-sources)。

### 标的查询

- 在「市场研究 → 标的查询」按代码、名称或已有拼音缩写选股。任一项本地资料可展示时即可打开五模块详情。无缓存点「下载数据」，有缓存点右上角「更新数据」，核对范围后在下载区确认。保存后自动刷新，平时打开只读本地。
- 个股每次点击按北京时间确定最近收盘日。同日且目标收盘日相同的未完成任务继续补缺。首单与更新直接保存 F10 收入明细。「我的自选」先按添加倒序找有缓存的公司，再查最近浏览。主动点选的最近十家公司保存在本地。见[自选与浏览](docs/PRD-V0.1.md#stock-query-favorites-requirements)。
- 单只 ETF 可从[沪市 510050](http://127.0.0.1:5173/?etf=510050) 或[深市 159919](http://127.0.0.1:5173/?etf=159919) 进入。点「下载数据」或「更新数据」入库。首次遵循[统一年限](#配置历史下载年限)，成立较晚的从成立日起取净值，场内日 K 和交易份额不早于上市日。在「数据说明 → 同步记录与历史覆盖」查看实际日期和缺项。见[字段与来源](docs/Data-Sources-V0.1.md#stock-query-etf-detail-sources)。

<details><summary>旧运行服务的单只 ETF 设置和两市目录</summary>

在「数据说明」勾选「盘后自动更新」后下载或更新。取消勾选再点更新即可停用。下载中可改选并点「保存盘后设置」，当前下载继续，取消后不再自动重试。服务按北京时间交易日 18:00、每日 23:30 和 09:30 检查，唤醒或开机后按记录追补。已登记基金请求或保存失败时，在 30 分钟重试期满后的定时检查补缺，也可手动更新。断网仍能读本地资料。见[验收用例](docs/tasks/TASK-20261118-stock-query-development.md#stock-query-etf-acceptance)。

沪深 ETF 目录按次导入，搜索页标明批次日期。用两所同批原件离线核对统计日、挂牌日期、分页和数量。`--collect` 会联网并将原件写入新目录，`--config` 会把通过核对的批次发布到本地库，分别需要取数和入库授权。见[两市目录来源](docs/Data-Sources-V0.1.md#stock-query-etf-catalog-sources)。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.etf_query.catalog --evidence "/path/to/etf-catalog-evidence"
```
</details>

<details><summary>股票目录日更、按需下载范围与财务来源配置</summary>

- **目录日更**用 `stock_catalog_daily_root` 指向工作库外的已有目录，保存每日来源文件与核对结果。后端启动及跨日调用 [update_stock_catalog](python/src/pmi/market_data/stock_lookup/daily.py)，北京时间同一自然日不重复联网，三市全部通过才更新正式搜索。随服务停止，无需另设定时任务。移除配置并重启可停用，已存数据仍可查。见[股票目录来源](docs/Data-Sources-V0.1.md#stock-query-catalog-sources)。
- **单股按需下载**另用 `stock_query.source_root`。旧 `stock_query.daily_at` 只核对备好的同日三市文件，不能和正式取数同时启用。
- 在 `stock_query.source_root/markets/manual.json` 登记 `{"markets":["SH","SZ","BJ"]}` 后，普通 A 股按 `stock_query.hosts` 使用[所属市场官网](docs/Data-Sources-V0.1.md#stock-query-manual-catalog-sources)。搜索和预览只读本地，本人点击下载才查询该股。新任务固定最近收盘日及财报披露截止时间。移除市场可关闭其通用入口，不影响已登记的单股。
- **财务更新**使用[已获准的字段和来源](docs/Data-Sources-V0.1.md#stock-query-free-supplement)，沪深分红实施事件另存。同股、同日、同目标的未完成任务复用已核分表。同步时发布当前与历史收盘测算，五个模块共用工作库。估值使用本地未复权收盘和当日核准股数。下载明细可查正式公告链接。见[更新与更正规则](docs/PRD-V0.1.md#stock-query-valuation-periods)和[实测缺口](docs/status.md#stock-query-open-decisions)。
- 个股 F10、交易所浏览器读取和北交所官网逐页目录共用 `tools/stock_browser_runtime.cjs`。托管启动拒绝继承 `WOLF_` 覆盖，使用已有 Node、用户目录下的 `.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright` 与本机 Chrome。运行条件缺失时只提示受影响的来源，不自动安装。
- 首次仅导入沪深两市时，用[本地导入工具](tools/migrations/seed_sh_sz_catalog.py)，不启用日更。按同一资料日期提供前两份文件，`--sh-count`、`--sz-count` 分别填写经交易所统计核对的普通 A 股数。运行 `PYTHONPATH=python/src python/.venv/bin/python tools/migrations/seed_sh_sz_catalog.py --help` 查看参数。已有其他目录批次时工具拒绝覆盖。

</details>

### 数据控制台与麦蕊证书

从[固定页面](http://127.0.0.1:5173/?page=data-console)或侧栏「工作台 → 数据控制台」进入。已核准的免费证书按北京时间自然日每天最多 500 次，发送前本地记账，失败和重试也计数。文件仅属主可读写，权限设为 600。

- 单证书使用股票私有来源目录的 `mairui.licence`，仅限获准正式保存的证书。
- 多证书在同一目录放置 `mairui-certificates.json` 和各自的 `.licence` 文件，每份仅存对应的原始证书。文件名、别名、账号标识和上限按实际获准配置填写。

<details><summary>多证书私有配置示例</summary>

```json
{
  "current": "a1.licence",
  "certificates": [
    {"file": "a1.licence", "alias": "证书 A1", "account": "账号 A", "limit": 500},
    {"file": "a2.licence", "alias": "证书 A2", "account": "账号 A", "limit": 500}
  ]
}
```
</details>

## 美债日常更新

仅限财政部 10 年和 30 年名义平价收益率。路径均为占位符，真实初始化、清理、联网和调度须在[已授权范围](docs/status.md#美债与来源限制)内。开发使用[美债隔离检查](#验证入口)。原件和备份政策见[业务约束 §5](docs/Business-Constraints.md#5-数据保留与恢复)。

已有配置时可用 `daily-status` 只读查看账本、额度和备份清理候选。候选不会自动删除。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-status --config /absolute/private/treasury-daily-config.json
```

<details><summary>日更条件、FRED 核对与每月额度</summary>

新配置默认禁用。首次原件清理完成、显式配置 `enabled: true` 且使用 `daily-run --apply` 后，才可能联网和追加。日更为北京时间每天 08:00，FRED 核对为每月 5 日 08:00，不受宿主时区影响。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-run --config /absolute/private/treasury-daily-config.json --apply
```

- 首次切换按已入库末日建立 `fred_incremental.baseline`，只用于防止重复请求，不代表核对通过。按序列保留进度和缺失日期。FRED 只查截至上月末新增待核的日期，无新增不请求。超时由同一代理在次日北京时间 08:00 只补未完成部分，继续超时则顺延。两源及失败、重试共用每月 60 次额度，每资源每轮最多两次。
- 用 `daily-status` 查看 `fred_incremental`、最近结果 `fred_reports`、历史 `fred_round_reports` 和额度等待月份 `fred_wait_month`。切换前全历史失败记录保留，旧报告的重试时间不再触发请求。新增报告的 `next_retry_at` 仍受额度限制。不得删除进度或另开账本重置边界。

</details>

<details><summary>首次启用涉及初始化和真实原件清理，须按具体授权执行</summary>

先只读生成清单。输出文件须在工作库和旧下载目录之外且尚不存在。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-inventory --root /absolute/private/market-store --downloads /absolute/private/treasury-downloads --output /absolute/private/treasury-cleanup-inventory.json
```

运行目录须为已创建的独立空目录，备份父目录也须存在，二者与工作库互不重叠。日历沿用已核来源的 `日期: {status, source}` 记录，不能把待核日期写成休市。初始化绑定工作库与唯一运行账本并生成禁用配置，不得换目录重置额度。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-prepare --root /absolute/private/market-store --state /absolute/private/treasury-daily-state --backup-parent /absolute/private/treasury-backups --calendar /absolute/private/treasury-calendar.json --output /absolute/private/treasury-daily-config.json --apply
```

清理须使用本次具体清单的 `sha256` 替换 `CONFIRMED_INVENTORY_SHA256`，不能使用历史候选清单。文件或库变化会停止。先自动完成备份和恢复检查，再把最新文件转入原件池，按清单移除旧字节和重复副本，记录保留。新的日常备份不含美债原件，其他领域原件仍覆盖。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-cleanup --config /absolute/private/treasury-daily-config.json --inventory /absolute/private/treasury-cleanup-inventory.json --confirm-sha256 CONFIRMED_INVENTORY_SHA256 --apply
```
</details>

<details><summary>macOS 代理文件、注册、查看与停用</summary>

下列命令只生成可审阅的登录代理文件，不安装、不加载。`RunAtLoad` 和 60 秒轮询只判断本地任务是否到期。未到期且没有中断清理或每周恢复欠账时，不扫描全库、不取写租约、不联网、不逐次记录空轮询。关机、未登录或断网不保证准点，恢复后合并补一次。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-launchd --config /absolute/private/treasury-daily-config.json --output /absolute/private/local.thewolf.treasury-daily.plist
```

已获真实启用授权后，将文件存至本人 `Library/LaunchAgents/local.thewolf.treasury-daily.plist`，注册时换成实际绝对路径。

| 操作 | 仅执行对应命令 |
|---|---|
| 注册到当前登录用户 | `launchctl bootstrap "gui/$(id -u)" /absolute/user/Library/LaunchAgents/local.thewolf.treasury-daily.plist` |
| 查看注册、运行次数和退出码 | `launchctl print "gui/$(id -u)/local.thewolf.treasury-daily"` |
| 先设 `enabled: false` 再卸载 | `launchctl bootout "gui/$(id -u)/local.thewolf.treasury-daily"` |

间歇任务显示 `not running` 仍可在下一间隔触发。设 `enabled: false` 停止联网和写入，既有事实仍可读。保留数据与额度账，不得删除或回退账本。备份或恢复未完成、提交结果不确定时，保留现场核对，不清零重跑。

</details>

## 美债本地接入与手动增量

历史工具仅供获准的回补、手动增量与显式修订。[日常更新](#美债日常更新)不走旧工具。旧任务账已用满并封存（110/110 次），不得另建空账或挪用日更月账。旧工具要求原 `requests.json` 和对应原件，已清理的原件不能重放。

<details><summary>历史工具的写入条件、备份、修订与 FRED 资料</summary>

从仓库根运行。路径换成已明确的私有目录，报告须在数据库目录之外且尚不存在。日期为历史示例，以[具体授权](docs/status.md)为准。首次回补使用已下载的完整原件清单，不重新联网。写入须有同批完整验收报告和已存在的独立备份父目录。

- 写入新事实前自动备份并实际恢复核验。工作库与备份基线一致后才原子提交，备份后有其他改动则停止。
- 首次回补须有 `passed=true` 的验收报告，样本、FRED、日历、独审均通过，日期和原件指纹一致。验收标志须有实际检查和本人已明确批准的例外支持，不能为通过而直接改标志。例外保留适用日期、本人决定和未验证项，不能算作证据已核实。
- 旧值修订仅在本人逐条明确决定后用本地 `import --decisions` 追加版本，差异报告不构成授权。

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli import --downloads /absolute/private/treasury-downloads --root /absolute/private/market-store --files /absolute/private/treasury-downloads/backfill-files.json --end 2026-11-13 --output /absolute/private/treasury-import-result.json --acceptance /absolute/private/treasury-downloads/acceptance.json --apply --backup-parent /absolute/private/treasury-backups
```

首次回补后手动更新时，用 `--end` 指定获准的美国观察日期上限。逐月下载末条所在月至指定月的月表，跨月时即使本月为空也查上月。只追加末条之后的新行，旧行差异记入报告的 `differences`，不自动采纳。无新数据时返回 `no_new_data`。省略 `--apply` 和 `--backup-parent` 仅下载、核对并预览，仍消耗请求额度。

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli update --downloads /absolute/private/treasury-downloads --root /absolute/private/market-store --end 2026-11-13 --output /absolute/private/treasury-update-result.json --apply --backup-parent /absolute/private/treasury-backups
```

FRED 官方接口仅提供核对资料，不写数据库。下载后仍须按历史验收要求完成全段对账。私有配置文件仅本人可读写，字段为 `fred_api_key`。密钥不放在命令行或聊天里。

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli fred-check --downloads /absolute/private/treasury-downloads --fred-config /absolute/private/treasury-private.json --end 2026-11-13 --output /absolute/private/treasury-fred-files.json
```
</details>

## 基线与恢复

服务保留金融发布校验和定期完整性检查。备份或恢复仅在确需且已获授权时执行，普通开发、增量接入无需重复复制整库。已删除的旧归档不能用于恢复，代码保全不能替代必要的数据备份。

<details><summary>备份、恢复到新目录、隔离解除与一次性导入</summary>

路径须明确，目标与报告必须尚不存在，报告位于数据根之外。备份工具使用 SQLite 备份 API，核对登记原件与逐表、逐字段指纹。

```bash
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/backup_sqlite.py --source /absolute/private/market-store --target /absolute/private/new-backup --output /absolute/private/backup-report.json
```

实际恢复或验证恢复机制时，恢复到另一个新目录。完成全量检查和受影响页面的只读验证，不能覆盖运行中的库，也不因已有备份就自动创建恢复副本。

```bash
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/backup_sqlite.py --source /absolute/private/new-backup --target /absolute/private/new-restored --output /absolute/private/restore-report.json
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/check_sqlite.py --root /absolute/private/new-restored --kind full --output /absolute/private/full-check-report.json
```

服务运行时每 24 小时检查结构，每 7 天完整核验，均只访问本地资料。过期、失败或热 journal 会停止金融读取，不自动修复或清空隔离状态。明确修复或恢复后，在完整检查命令追加 `--release-quarantine` 解除持久隔离，再重启匹配服务释放内存隔离。结构检查不能解封。检查会追加维护记录，不能当作只读盘点。

一次性导入参数见 `tools/migrations/import_legacy.py --help`。必须提供已冻结的完整源清单、旧格式恢复核验、对应 SHA、备份副本和迁移批次 ID。不能使用运行中的旧根或已清理目录。重复同批次只核对，不重复增加事实。日常入口不调用该工具。逐版本核对、恢复范围见[存储任务书](docs/tasks/TASK-20261107-storage-read-baseline.md)。当前工作库与固定版本不随旧目录清理删除，未设自动清理期限。

</details>
