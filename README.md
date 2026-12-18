# TheWolf

个人本地行情研究工具，当前处于本地开发阶段。Python 服务与 React 浏览器分离；`apps/desktop`沿用源码目录名，运行的是浏览器应用。已交付功能及当前增量见[status](docs/status.md)，云端正式运行要求在实际部署前另定。

## 最小必读入口

遵守[协作规则](AGENTS.md)，按任务核对[当前状态](docs/status.md)。产品和金融变化再读[PRD §1–3](docs/PRD-V0.1.md)、[业务约束](docs/Business-Constraints.md)。涉及外部数据的开发或数据更新先读[取数规范与唯一清单](docs/Data-Sources-V0.1.md#取数规范)。按影响查[架构](docs/Architecture-V0.1.md)、[数据模型与字段](docs/Data-Model-V0.1.md)、[编码规范](docs/Coding-Standards.md)、[任务流程](docs/Task-Workflow.md)和[独审规范](docs/Independent-Code-Review-Policy.md)。目标和依赖查[任务树](docs/Roadmap-Tree.md)，权限查[自主边界](AGENTS.md#自主边界)。需要追溯时才查历史。

需求归PRD，架构归Architecture，操作命令归本页；HTTP结构只编辑`contracts/openapi.yaml`，其余生成物禁止手改。审查报告、截图、日志、来源原件、真实数据和机器私有配置只在本地保全，不纳入发布树。源码测试及合成夹具是可复现代码，保留纳管。

## 文档导航

本地直接打开下表的 HTML 即可看图，无需启动服务。保留 `docs/` 内各文档的相对位置，三份配套页面共用 `guide-assets/` 和项目地图的样式、图标或清单。图中示例只用合成数据，实机配置、余额和覆盖进度以本机为准。

| 要查的问题 | 建议入口 |
|---|---|
| 某个功能如何工作，页面数字从哪里来 | [项目地图](docs/Project-Map/index.html)按页面查看功能说明和数据流程。例如从[指数日 K](docs/Project-Map/index.html#overview/index)查[接口与采集流程](docs/Project-Map/index.html#source/sse-dayk/flow)和[收盘点位溯源](docs/Project-Map/index.html#metric/close/display) |
| 何时更新，哪些需要手动点，失败后等多久 | [数据更新机制](docs/Update-Mechanism/index.html)按时间和资料查首次下载、日常补缺、重试、额度和停机处理 |
| 有收盘没市值、申赎留空或更新卡住 | [异常排查](docs/Troubleshooting.md)按症状找原因，结合[本机日志](#本机日志)核对原单 |
| 两个页面的同名指标为什么不同 | [指标口径对照](docs/Metric-Comparison/index.html)并排比较来源、计算、缺项和字段，也可[自选两项](docs/Metric-Comparison/index.html#custom) |
| 页面、服务、数据库和任务怎么衔接 | [系统架构图](docs/System-Architecture/index.html) · [数据库关系](docs/System-Architecture/index.html#database) · [任务执行](docs/System-Architecture/index.html#task) · [架构正文](docs/Architecture-V0.1.md#data-relationships) |
| 改动后要验证哪些页面 | [四页验收清单](docs/Acceptance-Checklist.md)及[影响范围](docs/Acceptance-Checklist.md#impact)，实际命令见[验证入口](#验证入口) |
| 已保存哪些字段，覆盖什么标的和期间 | [数据模型与字段](docs/Data-Model-V0.1.md#data-reading)，查看带日期的历史盘点与当前读取条件 |
| 哪些功能已有页面，哪些只有后台或设计稿 | [功能结构](docs/Functional-Structure.md) · [产品数据依赖](docs/PRD-V0.1.md#feature-data-dependencies) |
| 来源是否准入，当前授权到哪一步 | [来源唯一清单](docs/Data-Sources-V0.1.md#数据源清单) · [进度与未关闭问题](docs/status.md#open-issues) |

维护时，功能入口、接口与指标分别沿用 [features.js](docs/Project-Map/data/features.js)、[sources.js](docs/Project-Map/data/sources.js)、[metrics.js](docs/Project-Map/data/metrics.js)。功能详情的「关联检查」和下方命令共用 `tests`（本功能测试文件）与 `alsoCheck`（一起核对的功能路径）。源码定位沿用[实现依据](docs/Project-Map/assets/links.js)，功能与[验收场景](docs/Acceptance-Checklist.md)相互链接。对照页引用指标编号，更新页复用来源策略。修改编号或规则时同步检查对应的对照组合、时间说明、异常场景和架构关系。历史任务记录按[项目状态](docs/status.md#timeline)的索引追溯。

从 [启动指引](#启动) 查看前后端单独启动、联启和 IDE 入口。保存代码后的行为见 [热更新](#热更新)，排查时看 [本机日志](#本机日志)。

### 配置历史下载年限

在 [history_config.py](python/src/pmi/market_data/history_config.py) 只改 `HISTORY_YEARS = 3`，允许整数 `3`、`5` 或 `10`。保存后重启后端。联启时重启整个项目，单独运行前端时也重启开发服务器以重新读取连接配置。刷新浏览器后手动更新，不会在启动时为这项设置下载行情。

在[行情总览](http://127.0.0.1:5173/)点「更新数据」再点「开始更新」。空库会先保存四指数，再补量额和沪深北 A 股日报。已有数据只补缺口，三市日报分站并行。首次可能需等待较久，收起进度后任务继续。若中断，重启后重新点更新会复用已核准的原件。切换年限不会删除历史版本。详见[统一取数规则](docs/PRD-V0.1.md#history-years)。

## 验证入口

在仓库根目录执行。平时用 **`npm run check`**，想先看范围就加 `-- --plan`。预览只列出受影响的功能、文档和检查项，不跑测试、不碰端口。

| 需要检查什么 | 命令 |
|---|---|
| 当前改动，含暂存、未暂存、删除、改名两端和未忽略的新文件 | `npm run check` |
| 连同本地某次提交之后到 HEAD 的改动 | `npm run check -- --base HEAD~1`，可将 `HEAD~1` 换成本地提交号 |
| 只查文档、本地链接、地图中的来源、指标、源码和测试关联，不启动浏览器 | `npm run check:docs` |
| 个股，或单只 ETF 与大资金动向 | `npm run check:stock` 或 `npm run check:etf` |
| 行情总览（含三市和周期更新），或数据控制台 | `npm run check:overview` 或 `npm run check:console` |
| 只测固定入口启动、退出和端口冲突 | `npm run check:fixed` |
| 确需全量核验时，含固定入口、全部单测、契约、临时构建和页面联调 | `npm run check:full` |

例如，想知道改 ETF 折算会牵涉哪些页面，可用 `npm run check -- --plan python/src/pmi/market_data/etf_query/share_review.py`。指定路径只供模拟，实际运行以 Git 改动或上表选组为准。

- 自动检查按[项目地图](docs/Project-Map/index.html#stock-query/etf-shares)查直接影响和一层关联，合并去重。新业务文件按所属模块补查，共用代码扩大范围。改离线地图时还会在浏览器打开四份图文。纯 Markdown 或无改动时只核对文档和 Git 差异。已有有效检查可复用。
- **只有 `check:fixed` 和 `check:full` 短时占用 5173、8000**。两端口必须空闲，冲突或无法确认时直接报错，不关闭已有服务。其余联调使用临时端口。自动分组不能替代[业务约束](docs/Business-Constraints.md)、[影响核对](docs/Acceptance-Checklist.md#impact)、适用的独审和本人验收。
- 使用已有 Node 22.12+。按所选范围使用已有 Python 3.12、前端、契约工具和本机 Playwright、Chrome。无需在根目录安装依赖。测试使用合成数据，不执行真实采集、工作库维护或发布。失败返回非零状态，若保留临时目录会显示位置。

<details>
<summary>排查单项失败时可直接执行的原有命令和环境说明</summary>

下方命令从仓库根执行。项目服务依赖见 `python/requirements.lock`，契约工具使用 `tools/contracts/requirements.lock` 和同目录 `package-lock.json`，前端依赖见 `apps/desktop/package-lock.json`。不自动安装。**直接运行 Python 全量发现或整个 `test_b1_managed` 也会用到固定端口，需事先确认 5173、8000 空闲。**

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest discover -s python/tests
node --test apps/desktop/scripts/*.test.mjs apps/desktop/scripts/*.test.cjs
node apps/desktop/node_modules/typescript/bin/tsc --noEmit -p apps/desktop/tsconfig.json
PYTHONPATH="python/src:python/.venv/lib/python3.12/site-packages" tools/contracts/.venv/bin/python -B tools/contracts/check_browser.py
tools/contracts/.venv/bin/python -B tools/contracts/generate.py --check
git diff --check
```

构建输出放到本次独占目录：

```bash
WOLF_CHECK_ROOT="$(mktemp -d /private/tmp/wolf-master-check-XXXXXX)"
WOLF_VITE_CACHE="$WOLF_CHECK_ROOT/vite-cache" node apps/desktop/node_modules/vite/bin/vite.js build apps/desktop --config apps/desktop/vite.config.ts --configLoader runner --outDir "$WOLF_CHECK_ROOT/build"
```

个股 F10、交易所浏览器读取和北交所目录共用 `tools/stock_browser_runtime.cjs`。托管启动拒绝继承 `WOLF_` 覆盖，使用已有 Node、用户目录下的 `.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright` 与本机 Chrome。运行条件缺失时只提示受影响的来源，不自动安装。

实际页面检查使用已有 Playwright 和浏览器，禁止下载或真实取数。将`WOLF_PLAYWRIGHT_MODULE`指向已有模块绝对目录；可用`WOLF_BROWSER_EXECUTABLE`指定已有 Chrome 可执行文件。测试仅在专有临时根生成合成数据，结束核验自有进程、端口与文件恢复。`.harness.mjs`由对应 Python 入口提供夹具，不能直接按单元测试运行。

```bash
WOLF_TEST_ROOT="$WOLF_CHECK_ROOT" PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/market_overview_smoke.py
WOLF_BSE_CHECK="$(mktemp -d /private/tmp/wolf-bse-smoke-XXXXXX)"
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/bse_smoke.py "$WOLF_BSE_CHECK"
```

第一项覆盖四指数、图表、窄窗、错误恢复与跨根隔离；第二项覆盖沪深北、托管启动和周期更新。环境变量需导出给子进程。检查结果与截图留在本次临时根，必要证据另行本地保全后才清理。通过不代表新一轮真实来源采集或日常配置迁移已完成。文档核对链接和授权含义是否与现行规则一致。

ETF迁入的合成验证沿用上述已有环境。`WOLF_CHECK_ROOT`须为本次独占目录，smoke的输出子目录必须尚不存在；`single`覆盖空数据及显式发布，`four`、`expanded`、`states`覆盖不同配置、历史与缺失状态。历史版本回放还检查更新窗口初次加载失败后可关闭、重新打开，确认前没有提交。

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_client_fixture.py "$WOLF_CHECK_ROOT/etf-client.json"
WOLF_ETF_CLIENT_FIXTURE="$WOLF_CHECK_ROOT/etf-client.json" node --test apps/desktop/scripts/etf_flow_client.harness.mjs
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_page_smoke.py "$WOLF_CHECK_ROOT/etf-single" single
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/etf_flow_view_smoke.py "$WOLF_CHECK_ROOT/etf-revisions"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/stored_view_fixture.py "$WOLF_CHECK_ROOT/stored-views.json"
WOLF_STORED_FIXTURE="$WOLF_CHECK_ROOT/stored-views.json" node apps/desktop/scripts/stored_views.harness.mjs
```

启动相关改动使用以下定向检查。配置测试只用合成数据；`FixedEntryTests`短时占用5173/8000，运行前确认这两个端口空闲，结束自动清理。其余生命周期测试使用临时端口。

```bash
node --test apps/desktop/scripts/daily_release.test.mjs apps/desktop/scripts/start_daily.test.mjs apps/desktop/scripts/start_fixed.test.mjs
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_b1_managed
# 用临时端口和源码副本验证查询、展示可更新，金融公式、延迟导入及子进程沿用启动版本。设置上文的浏览器环境变量后也核对 React 和 CSS。
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_hot_reload
# 用上文浏览器环境和独立临时端口检查旧首页缓存，以及首次断线后切页、重新加载和联网恢复
node apps/desktop/scripts/browser_entry_cache.mjs
```

单只 ETF 查询可用以下隔离检查复验目录、历史回填、净值、份额申赎、详情页和观察池日值切换。观察池用例还检查旧份额隔离、折算与尾差，以及目录移除成员后取消自选的情况。份额与净值反向跳变时，同时核对详情、观察池与下载回执。第二条命令沿用上文的 Playwright 和浏览器环境变量，以内存夹具打开正式组件。

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_etf_query_catalog test_etf_history_sync test_etf_query_download test_etf_manager_nav test_etf_query_events test_etf_query_share_flow test_etf_query_view test_etf_price_change test_etf_shared
node apps/desktop/scripts/etf_query_browser.mjs
node apps/desktop/scripts/stock_download_poll_browser.mjs
```

数据控制台沿用上面的 Playwright 和 Chrome 环境变量。检查使用隔离库及模拟来源，端口自动分配。单元测试核对深市 ETF 参考价保存、更正后再次确认同一参考价、旧原件补读及自选与详情的一致性。浏览器测试包括未下载股票的三栏设计对比，以及一次提交后行情先到、切换页面、迟发股本自动补齐和日志核对。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_data_console
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/data_console_smoke.py
```

</details>

<a id="固定验收与日常入口"></a>

## 启动

### 本地数据与环境

用户始终通过 **http://127.0.0.1:5173/** 访问，后台固定8000。日常使用、开发查看和验收共用这一入口，运行当前工作区代码。只保留一套面向用户的服务。自动化隔离测试可以使用临时端口，测试结束关闭。

沿用已确认的一份本地工作库，指数、量额、ETF共用SQLite，原件保留在原件池。不因代码修改、启动或验收复制数据库；普通开发不制作备份、源码发布包或切换清单。实际数据删除、迁移和覆盖的保护要求见[业务约束§5](docs/Business-Constraints.md#5-数据保留与恢复)。

### 单独启动和一起启动

在仓库根目录运行。使用已有的 Node、`apps/desktop/node_modules`、`python/.venv` 和 `.local-data/config.json`。前后端使用同一份私有配置，分别监听 `127.0.0.1` 的 5173 和 8000。已有同一项目实例时直接打开 [行情总览](http://127.0.0.1:5173/)。

| 想启动的部分 | 在 IDE 终端执行 | 启动结果 |
|---|---|---|
| 仅后端 | `npm --prefix apps/desktop run backend` | 在 8000 提供 API。也可用 `python/.venv/bin/python -B python/run_backend.py` |
| 仅前端 | `npm --prefix apps/desktop run frontend` | 打开 [5173](http://127.0.0.1:5173/)。启动时调用一次 Python 导出公开连接参数，不会启动后端或执行下载 |
| 一起启动 | `npm --prefix apps/desktop start` | 也可双击根目录的 `TheWolf-daily.command`。就绪后自动打开 5173 |

单独启动时开两个终端，顺序不限。后端还没就绪时界面保留原有结构，连接成功后读取本地内容。后端沿用已有的维护和已配置的定时任务。分开启动时分别按 Ctrl+C，联启时在联启窗口按一次 Ctrl+C。切换方式前先停掉本次已开的服务。端口被占用时不会改号或接管未知进程。

- **VS Code** 打开项目根目录，选择「终端 → 运行任务」，运行 [任务列表](.vscode/tasks.json) 中相应的 TheWolf 任务。
- **IntelliJ IDEA / PyCharm** 已启用 Node.js 和 npm 支持时，打开项目根目录，在运行配置中选择 [前端](.run/TheWolf-frontend.run.xml)、[后端](.run/TheWolf-backend.run.xml) 或 [联启](.run/TheWolf-start.run.xml)。也可在 [package.json](apps/desktop/package.json) 的 `scripts` 旁点击运行。Python 调试时选 `python/.venv/bin/python` 为解释器，直接运行 [run_backend.py](python/run_backend.py)。
- `npm --prefix apps/desktop start -- --no-open` 联启但不自动打开页面。`dev` 和 `start:fixed` 继续指向联启入口。

四个页面可从侧边栏进入，也可直接打开 [行情总览](http://127.0.0.1:5173/)、[大资金动向](http://127.0.0.1:5173/?page=fund-flows)、[标的查询](http://127.0.0.1:5173/?page=stock-query)、[数据控制台](http://127.0.0.1:5173/?page=data-console)。预览中的资料说明可以展开日期和缺项，补齐历史需另选。范围有变化时重新核对后再确认。关闭页面不取消已受理的后台任务。

在以上两端已启动且本地有股票与 ETF 数据时，可用已有 Playwright 对照这四份 HTML。按[验证入口](#验证入口)设置模块和浏览器路径后，从仓库根运行以下命令，将参数换成本地有资料的股票、ETF 代码。检查只允许读本地页面与 API，比较浅深主题、四种宽度下的计算样式和固定区域尺寸。样例文案和行情数值不参与比较。

```bash
node apps/desktop/scripts/design_parity.mjs 002245.SZ 510500
```

### 热更新

上面的分开启动和联启默认开启热更新，PyCharm、VS Code 和双击启动沿用相同设置。升级热更新程序本身时，需重启对应服务一次。

- **前端**保存 `apps/desktop/src` 下的 React 组件和 CSS 后，已打开的页面自动更新。组件结构允许时保留选中项和输入状态。修改入口或无法局部替换的模块时，Vite 可能自动刷新整页。
- **后端只允许部分普通查询和展示热更新**，例如指数目录排序、股票与 ETF 搜索、自选和最近浏览列表、任务状态展示。具体见 [`_READ_ONLY` 函数清单](python/src/pmi/hot_reload.py)。服务等当前请求、下载和后台检查结束后再切换，下一次请求使用新代码。刷新页面即可重读，无需点「更新数据」。
- **金融计算、数据下载、清洗和数据库写入禁止热更新**。这些代码沿用后端启动时的版本，包括稍后才加载的行情模块和新开的下载、解析进程。清单外的函数、增删函数、改参数、改模块导入或常量也要重启。同一文件混改了展示和受保护的代码时，两者都保留原版。请先在隔离环境验证，等任务结束后手动重启后端。联启时重启联启入口。重启不会自动验证公式或数据。
- **没生效时**查看后端运行窗口或 [本机日志](#本机日志)。`reload.ready` 表示监听就绪，`reload.waiting` 表示等待空闲，`reload.applied` 表示已加载。`reload.restart_required` 提示文件在清单外。`reload.deferred` 表示保留上一版，语法错误修好再保存即可，新增调用、运算或结构变化等以窗口提示为准。

修改私有配置、[历史下载年限](#配置历史下载年限) 或重新生成接口契约后，仍需重启两端，并从 [5173 首页](http://127.0.0.1:5173/) 重新进入。

### 本机日志

后端把每条事件写为一行 JSON。默认在 `.local-data/logs/backend.log`，自定义配置时位于该配置文件同级的 `logs` 目录。单文件约 5 MiB 后轮换，保留当前和此前 4 个文件。时间记录 UTC，行情日和界面时间按北京时间。日志含运行阶段、请求号、标的、实际发送次数的逐次记录、校验结果、耗时和错误类别，不保存原文、证书、完整地址或私有配置。

```bash
tail -f .local-data/logs/backend.log
grep -h '000001.SZ' .local-data/logs/backend.log*
```

先按标的或更新记录的时间找到对应的 `request`，再用这个请求号串起同一次操作的事件。`service.start`、`service.configured`、`service.stop` 表示服务进程的开始、装配和退出。`job.start`、`job.end` 记录工作过程。异常时核对 `code`、`exception`、`stage` 和调用位置。来源仍给出旧日期时，`reported` 记录实际返回日。`source.failed` 记录来源故障，`stage` 区分连接和读取，`status` 记录可用的 HTTP 状态。`source.retry` 的 `wait_ms` 给出下次尝试前的等待。`source.pending`、`validation.issue` 和 `activity.incomplete` 可定位空表和缺失日期。`activity.resumed` 记录复用的日报数。网络中断或收到旧日数据均不会用示例值填充。

指数更新时，`source.send` 的 `wait_ms` 记录发送前的本地预登记耗时。若 `source.failed` 同时有 `status=200` 和 `code=source_not_ready`，来源已回复，`count` 是实际返回的交易日数，非空时 `reported` 是最后一日。`overview.wait` 记录本单稍后复查的项目及等待毫秒数，`prices.reused` 表示已按当次来源规则重新核对并复用本地原件，`count` 为复用份数。

### 启动配置和旧入口

日常启动默认让后端读取 macOS 的网络代理设置。切换网络或 VPN 后，如需重开后端，在原启动窗口按 Ctrl+C，再双击 `TheWolf-daily.command`。如果这次特意在终端设置了代理和例外地址，从该终端运行 `./TheWolf-daily.command --inherit-proxy` 即可沿用这些变量。

旧设计稿路径`/market/overview.html`会返回当前入口，并清除同源页面资源缓存，保留操作记录、偏好和Cookie。若Chrome缓存了旧首页和旧页面，输入根地址仍自动跳转，可打开一次`http://127.0.0.1:5173/market/overview.html?entry-reset=1`刷新旧缓存，之后继续使用根地址；无需清理全部浏览器数据。

配置优先使用显式`--config`，否则读取`.local-data/config.json`。已有项目还可从旧`runtime-release.json`取得配置文件位置，或沿用旧`market-overview.json`；这些只是配置来源，不再选择旧源码包或扫描清单。配置只读取一次，端口在内存中统一为5173/8000，私有文件、数据根及金融写权限不被自动改写。无配置时说明缺少什么，不伪造真实数据或静默生成样本。

前后端来自同一工作区，修改代码见 [热更新](#热更新)。结果检查通过即可交付，不再单独切换发布环境。历史包无需搬动或整理即可使用新入口。

### 行情总览手动更新

在[行情总览](http://127.0.0.1:5173/)点「更新数据」，核对日期范围后点一次「开始更新」。后台只补缺项，可收起进度。刷新后会按原编号继续查询。总览手动更新取消累计和单日次数限制，北交所不再每次预等一分钟。短暂断线或空表可在同一单内复查。官方价格通过本地校验后保存。深市早期的成交量和成交额单独补取，补充来源故障不会阻止官方价格入库。配置中原手动次数字段无需修改，前后端一并重启后生效。

如果官方行情只缺目标收盘日，保持后端运行即可。三市成交额等独立项目先处理，后台按原日期复查缺项，最晚在收盘日次日北京时间 10:00 进行最后一轮。这个时间是本地等待上限，实际到达时间取决于来源。收起进度或刷新页面不影响任务。关闭后端会停止本单，再次启动后需手动点击更新，之前已通过复核的同区间原件可继续使用。

### 指数日 K 盘后补数

从项目根目录执行下面一行，可以在临时库验证首次备齐默认三年、平时只补缺日、重复运行、官方四价异常和保存失败。测试会打印每项的中文说明，结束时清理自己生成的假数据。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_index_close_update.py
```

下列命令行入口只适用于已单独配置指数写入权限的工作库，沿用该入口原有额度。一次更新已启用的总览指数，结束后打印补到的交易日、结果和失败原因。`success` 表示已补数据，`no_new_data` 表示本地已齐，`failed` 会给出原因。有任何一个指数未通过，整批保留更新前的行情。普通打开页面读取本地行情。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.after_close --config .local-data/config.json
```

ETF 份额和已下载股票的日 K 共用同一条命令。加 `--module etf_shares` 或 `--module stock_daily` 可单独运行。加 `--module all` 会依次运行指数、ETF、个股，并分别打印结果。该命令手动运行一次，按本地配置使用原有来源和额度。

上述命令按交易日给原 ETF 观察池补份额。程序可以从已有的基金报告里核对上市日，也支持原 ETF 凭据文件中的 `listings`（基金身份 `member_id`、上市日 `listed_on` 和原件 `source_id`）。如果库里已能证明该基金在所配置的历史窗口开始时就有份额，直接用这段历史。除此以外，上市日查不到时会保留原份额并说明原因。

每只股票首次下载按[统一年限](#配置历史下载年限)取日行情，新股从已核实的上市日起算。打开图表直接读本地。手动更新时，沪市和深市只请求缺少的交易日，中途退出后可接着补。深市使用深交所「证券历史行情」的股票栏，旧日 K 的量额单独保留。北市首次从官方日 K 截取所需历史，核实前只能列出后续缺日。同批已补齐的其他股票仍会保存。[三市行情来源](docs/Data-Sources-V0.1.md#stock-three-year-price-sources)

下面一行用临时库模拟首次下载、漏掉中间一天、中断后续传和失败保留旧图，也会检查 ETF 份额和三个模块的执行顺序。运行结束看到 `OK` 即通过。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_etf_stock_close_update.py
```

### 标的查询

在 5173 的“市场研究 → 标的查询”中按代码、名称或已有拼音缩写点选公司。有任一项可展示的本地资料即可打开五模块详情。未下载时直接点击「下载数据」。已有缓存时点击右上方「更新数据」展开下载区，核对范围并点击区内更新按钮，资料保存后自动刷新。经营分析在首单及每次更新时直接保存 F10 收入明细，普通打开读取本地。每次点击按北京时间确定最近已收盘交易日。当天且目标收盘日相同的未完成任务继续补缺。打开“我的自选”时先按添加倒序找有缓存的公司，再查最近浏览。主动点选的最近十家公司保存在同一套本地系统中。[股票目录来源规则](docs/Data-Sources-V0.1.md#stock-query-catalog-sources) · [自选与浏览](docs/PRD-V0.1.md#stock-query-favorites-requirements)

普通 A 股目录通过私有配置 `stock_catalog_daily_root` 指定与工作库分开的已有目录，用于保存每日来源文件和核对结果。启动 5173/8000 时，后台调用 [update_stock_catalog](python/src/pmi/market_data/stock_lookup/daily.py)；同一北京时间自然日不会重复联网。项目一直开启时跨日检查，关闭时随服务停止；不需要 Codex 自动化或系统定时任务。北市读取使用本机已有的 Node、Chrome 和 Playwright，逐页读取官网股票列表。三市全部通过后才更新正式搜索。停用方法：移除该配置项并重启项目，已存数据仍可查。

沪深 ETF 全量目录按次导入，搜索页标明所用批次的日期。已有两所同批目录原件时，把下例路径换成原件所在目录即可离线核对挂牌日期、分页和数量。工具输出统计日和两市各自的数量。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.etf_query.catalog --evidence "/path/to/etf-catalog-evidence"
```

同一工具的 `--collect` 会访问交易所并把原件写入指定的新目录，`--config` 会把核对成功的批次发布到指定配置的本地库。两项分别用于获准的取数和入库操作。[两市目录来源](docs/Data-Sources-V0.1.md#stock-query-etf-catalog-sources)

在「标的查询」里选择任一只沪深场内 ETF，点击「下载数据」开始入库。已有缓存时点「更新数据」。可从[沪市 510050](http://127.0.0.1:5173/?etf=510050) 或[深市 159919](http://127.0.0.1:5173/?etf=159919) 直接进入。首次下载遵循[统一年限](#配置历史下载年限)。成立较晚的基金从成立日起取净值，场内日 K 和交易份额不早于上市日。打开顶部「数据说明」，展开「同步记录与历史覆盖」可查看实际日期和仍待补的字段。[字段与来源](docs/Data-Sources-V0.1.md#stock-query-etf-detail-sources)

如需这只基金每天更新，先打开顶部「数据说明」，勾选「盘后自动更新」，再点下载或更新。服务运行时在北京时间交易日 18:00、每日 23:30 和 09:30 检查。电脑关机或休眠几天后，下次启动会按已有记录追补。取消勾选再点更新即可停止后续自动更新。下载中可直接改选并点「保存盘后设置」，当前下载继续，取消后不再自动重试。断网期间仍可浏览本地数据。已登记基金遇到请求或保存失败后，服务会在 30 分钟重试期满后的定时检查中补缺，也可手动点击「更新数据」。[验收用例](docs/tasks/TASK-20261118-stock-query-development.md#stock-query-etf-acceptance)

单股资料的可选配置 `stock_query.source_root` 与上述目录日更分开。旧的 `stock_query.daily_at` 只检查预先准备的同日三市文件，不能和正式项目的取数方法同时启用。

在 `stock_query.source_root/markets/manual.json` 登记 `{"markets":["SH","SZ","BJ"]}` 后，当前目录内的普通 A 股可共用所属交易所的按需下载入口。服务沿用 `stock_query.hosts` 中对应的官网主机。搜索和预览读取本地，用户点击下载相关按钮后才查询这只股票。新任务分别固定最近收盘日和财报披露截止时间。要关闭某个市场的通用入口，从该文件移除对应市场即可，既有单股登记仍可独立使用。[单股手动下载来源](docs/Data-Sources-V0.1.md#stock-query-manual-catalog-sources)

个股详情使用交易所日行情及正式披露链接。已核准正式保存的麦蕊证书可配置于私有来源根目录的 `mairui.licence`，仅属主可读写。个股下载按财务窗口选取利润、每股、现金流、期末股本和资产负债表所需列；沪深分红实施事件另存。当前及收盘回看的财务测算在同步时发布。同一证券同日同目标的未完成任务复用已核分表。主动更新与更正重查按[产品规则](docs/PRD-V0.1.md#stock-query-valuation-periods)执行。服务在发送前按北京时间自然日在本地记账，每天最多 500 次，失败和重试也计数。五模块读取同一工作库，估值使用本地未复权收盘和该日核准股数。下载明细可打开已取得的正式公告链接。[可用字段与正式使用条件](docs/Data-Sources-V0.1.md#stock-query-free-supplement) · [当前实测](docs/status.md#stock-query-open-decisions)

首次仅导入沪深两市时，使用[本地导入工具](tools/migrations/seed_sh_sz_catalog.py)，不启用日更。按同一资料日期提供前两份文件，`--sh-count`、`--sz-count` 分别填写经交易所统计核对的普通A股数。参数说明：`PYTHONPATH=python/src python/.venv/bin/python tools/migrations/seed_sh_sz_catalog.py --help`。已有其他目录批次时工具拒绝覆盖。

从仓库根运行以下隔离检查，核对个股分段收盘、后续订单失败、同日股本和历史回看。旧来源、下载回执与未完成记录共存时，对照控制台清单、日常预览和历史预览中的缺日。

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_stock_structured_page test_etf_stock_close_update
```

### 数据控制台与麦蕊证书

从[固定页面](http://127.0.0.1:5173/?page=data-console)或侧栏「工作台 → 数据控制台」进入。单证书继续读取股票来源目录的原私有 `mairui.licence`。使用多张证书时，在同一目录放置 `mairui-certificates.json` 和对应的 `.licence` 文件，文件权限设为 600。配置示例里的文件名、别名、账号标识和上限按实际配置填写，每个证书文件仅存对应的原始证书。

```json
{
  "current": "a1.licence",
  "certificates": [
    {"file": "a1.licence", "alias": "证书 A1", "account": "账号 A", "limit": 500},
    {"file": "a2.licence", "alias": "证书 A2", "account": "账号 A", "limit": 500}
  ]
}
```

### 开发与隔离检查入口

首次配置可显式启动：

```bash
npm --prefix apps/desktop start -- --config /absolute/private/config.json
```

隔离自动化测试使用`start_daily.mjs --config … --no-open`及专用合成配置，允许临时端口；它不是用户启动入口。不要让测试实例占用用户入口，固定端口专项测试除外。

使用已有依赖，不将私有配置放进仓库。服务与浏览器均仅监听`127.0.0.1`。路径须为规范绝对路径；`data_root`指向已导入并核验的统一SQLite目录，可选量额`activity.root`与ETF`etf_flow.root`必须使用同一目录。`runtime_base`位于仓库和数据根之外，私有目录权限700。此示例没有金融写权限、没有启动采集、没有周期更新；服务不会自行建库或转换旧格式。

```json
{
  "python": "/absolute/project/python/.venv/bin/python",
  "data_root": "/absolute/private/market-store",
  "runtime_base": "/absolute/private/runtime",
  "service_port": 8000,
  "browser_port": 5173
}
```

```bash
npm --prefix apps/desktop start -- --config /absolute/private/config.json
# 仅启动、由使用者自行打开输出的本机地址：
npm --prefix apps/desktop start -- --config /absolute/private/config.json --no-open
```

托管入口校验配置并生成基础连接、指数、可选量额/ETF描述；只管理自己启动的进程。退出终端后检查本次端口释放。价格写权限、启动集合、请求/字节预算、量额根和周期额度必须显式配置；完整字段约束见`python/src/pmi/managed_config.py`及服务`--help`，未授权不得从示例推导启写。周期账本不存在或损坏时拒绝启动，不自动建账、重置或修复。

ETF默认未配置。已有获准ETF资料需在托管配置中显式增加下列可选对象；`root`与`data_root`相同，配置和证据文件须独立存在并通过冻结校验。此段只读，不初始化历史、不取数、不自动恢复。观察池和证据结构见ETF需求附件及`etf_flow/model.py`、`evidence.py`；隔离测试由源码夹具生成完整假配置，无需真实配置。

```json
"etf_flow": {
  "root": "/absolute/private/market-store",
  "configuration": "/absolute/private/etf-pool.json",
  "evidence": "/absolute/private/etf-evidence.json",
  "grant": null,
  "write_enabled": false,
  "refresh_revision": null
}
```

独立进程模式使用相同`--etf-root`、`--etf-configuration`、`--etf-evidence`参数生成`describe-etf-config`，宿主通过`WOLF_ETF_BROWSER_CONFIG`读取该公开描述。不能以API响应代替预期配置；查询已指定工作库、启用新数据范围及金融写入按[自主边界](AGENTS.md#自主边界)区分处理。

## 美债本地接入与手动增量

只服务10年、30年财政部名义平价收益率。此节保留历史导入及显式修订工具；新增日常运行使用[下节入口](#美债日常更新)，不从旧命令另开额度账。以下示例从仓库根目录运行，路径须换成已明确的私有目录；所有输出报告必须在数据库目录之外且尚不存在。真实操作范围以[status](docs/status.md)为准。

首次回补复用已下载的完整原件清单，不重新联网；写入同时要求同批原件的完整验收报告，以及已存在的独立备份父目录：

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli import --downloads /absolute/private/treasury-downloads --root /absolute/private/market-store --files /absolute/private/treasury-downloads/backfill-files.json --end 2026-11-13 --output /absolute/private/treasury-import-result.json --acceptance /absolute/private/treasury-downloads/acceptance.json --apply --backup-parent /absolute/private/treasury-backups
```

首次回补完成后手动更新，`--end`指定获准的美国观察日期上限。下载从各序列末条所在月到指定月的月表，跨月本月为空也检查上月；只写末条之后的新行，旧行差异放在报告的`differences`，不自动采纳。没有新数据时正常返回`no_new_data`。省略`--apply`与`--backup-parent`可仅下载、核对并预览；预览也消耗请求额度。

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli update --downloads /absolute/private/treasury-downloads --root /absolute/private/market-store --end 2026-11-13 --output /absolute/private/treasury-update-result.json --apply --backup-parent /absolute/private/treasury-backups
```

旧工具要求原`requests.json`及其原件，不能另建空账本绕过旧累计上限；既有110/110次任务账封存，不再用该下载入口启动日更。按新策略清理过的历史原件不能用于旧工具重放。实际需重新回补或修订时仍先明确具体授权，不修改旧额度或把日更月账移给旧工具。

有新事实的写入先自动备份并实际恢复核验，再确认工作库与备份基线一致后原子提交；备份后若其他工作改变了库则本次停止。首次回补验收报告须为`passed=true`，且样本、FRED、日历、独审各项通过并匹配日期和原件指纹。验收标志必须由实际检查和本人已明确批准的例外支持，不能为通过而直接改标志；例外清单保留适用日期、本人决定和仍未验证内容，不等于证据已核实。旧值修订只在本人明确逐条决定后用本地`import --decisions`追加版本，不能把差异报告直接当授权。

FRED官方接口只取得核对资料，不写数据库；得到文件后仍须完成全段对账，不把下载成功当对账通过。私有配置文件权限须仅本人可读写，字段为`fred_api_key`，密钥不放在命令行或聊天里：

```bash
PYTHONPATH=python/src PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli fred-check --downloads /absolute/private/treasury-downloads --fred-config /absolute/private/treasury-private.json --end 2026-11-13 --output /absolute/private/treasury-fred-files.json
```

## 美债日常更新

新入口默认禁用，只有显式配置`enabled: true`及`daily-run --apply`才可能联网和追加；首次原件清理未完成也会拒绝运行。每天08:00及每月5日08:00用北京时间计算，不受宿主时区影响；原件／备份政策见[业务约束§5](docs/Business-Constraints.md#5-数据保留与恢复)。以下路径均为占位符，真实初始化、首次清理及调度启用必须在status的授权范围内；开发测试不执行这些真实动作。

先只读生成具体清单，输出须位于工作库和旧下载目录之外且尚不存在：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-inventory --root /absolute/private/market-store --downloads /absolute/private/treasury-downloads --output /absolute/private/treasury-cleanup-inventory.json
```

运行目录须是已创建的独立空目录，备份父目录也须存在且与工作库／运行目录互不重叠；日历沿用已核来源的`日期: {status, source}`记录，不能把待核日期写成休市。初始化会绑定工作库与唯一运行账本并生成禁用配置；不能换目录重置额度。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-prepare --root /absolute/private/market-store --state /absolute/private/treasury-daily-state --backup-parent /absolute/private/treasury-backups --calendar /absolute/private/treasury-calendar.json --output /absolute/private/treasury-daily-config.json --apply
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-cleanup --config /absolute/private/treasury-daily-config.json --inventory /absolute/private/treasury-cleanup-inventory.json --confirm-sha256 CONFIRMED_INVENTORY_SHA256 --apply
```

`CONFIRMED_INVENTORY_SHA256`为具体清单内的`sha256`，不能使用历史候选清单；文件或库已变化会停止。清理前自动完成备份／恢复检查，再把最新文件转入原件池，按清单移除旧字节和重复副本；记录保留。新日常备份明确不含美债原件，其他领域原件仍覆盖。`daily-status`只读账本和候选备份清理列表；候选不会自动删除。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-status --config /absolute/private/treasury-daily-config.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-run --config /absolute/private/treasury-daily-config.json --apply
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.treasury_yields.cli daily-launchd --config /absolute/private/treasury-daily-config.json --output /absolute/private/local.thewolf.treasury-daily.plist
```

最后一条只生成可审阅的macOS登录代理文件，不安装、不加载；`RunAtLoad`和60秒轮询只用于本地判断到期。未到期且无中断清理／周恢复欠账时不扫描全库、不取写租约、不联网、不逐次记录空轮询。关机、未登录或断网不保证准点，恢复后合并补一次。配置设回`enabled: false`可停联网／写入，既有历史事实继续读；不要删除或回退运行账本。备份／恢复未完成、提交结果不确定时先保留现场核对，不清零状态重跑。

日常FRED只请求新增待核日期：首次切换按当前已入库末日建立`fred_incremental.baseline`，这是免重复边界，不是新的核对通过记录；以后按序列保存进度及缺失日期。每月5日核对截至上月末的新增，无新增则不请求；超时由同一代理在次日北京时间08:00只补未完成部分，继续超时则顺延。两源及失败、重试共用每月60次额度，每资源每轮最多两次。`daily-status`可查边界与进度`fred_incremental`、月度最近结果`fred_reports`、各轮历史`fred_round_reports`及额度等待月份`fred_wait_month`。切换前的全历史失败记录原样保留，旧报告中的重试时间不再触发请求；新增范围报告的`next_retry_at`仍受额度限制。不要删除进度以重新初始化边界，原手动历史验收工具不作日更入口。

已获真实启用授权后，把生成的plist保存到本人`Library/LaunchAgents/local.thewolf.treasury-daily.plist`，再注册到当前登录用户。下列路径须换成该文件的实际绝对路径；`print`可确认注册、运行次数和最近退出码，间歇任务完成后显示`not running`仍可在下一间隔触发。停用时先将本任务配置`enabled`设为false，再卸载代理，保留额度账和数据。

```bash
launchctl bootstrap "gui/$(id -u)" /absolute/user/Library/LaunchAgents/local.thewolf.treasury-daily.plist
launchctl print "gui/$(id -u)/local.thewolf.treasury-daily"
# 仅在要停用日更时执行：
launchctl bootout "gui/$(id -u)/local.thewolf.treasury-daily"
```

定向合成验证不联网、不接触工作库，结束清理自有临时根：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_treasury_daily test_treasury_yields test_sqlite_integrity test_sqlite_original_sync test_sqlite_import test_sqlite_writer_runtime test_index_series_runtime.RecoveryTests
```

## 基线与恢复

当前启动直接运行工作区，不再创建或核验`.local-releases/`源码包。旧包及旧配置保留原位，不作为新入口的前置步骤；当前运行情况见[status](docs/status.md)。HTTP协议与生成物仍须匹配，业务SQLite结构及金融规则不因端口调整而变化。服务保留已有金融发布校验和定期完整性检查，旧连接描述在重启后失效。

以下命令只在本次确需且已授权备份或恢复时使用，不是每次开发、增量接入的必跑流程。路径须明确，目标与报告须尚不存在，报告在数据根之外。现有备份工具使用SQLite备份API并核对登记原件及逐表／逐字段指纹；工具自身验证保持，不为同一任务重复制造整库副本。

```bash
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/backup_sqlite.py --source /absolute/private/market-store --target /absolute/private/new-backup --output /absolute/private/backup-report.json
```

实际恢复或验证恢复机制时，再恢复到另一新目录，完成全量检查及受影响的只读页面验证；不能覆盖运行中的库，不因已有备份就自动创建恢复副本：

```bash
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/backup_sqlite.py --source /absolute/private/new-backup --target /absolute/private/new-restored --output /absolute/private/restore-report.json
PYTHONDONTWRITEBYTECODE=1 python/.venv/bin/python -B tools/migrations/check_sqlite.py --root /absolute/private/new-restored --kind full --output /absolute/private/full-check-report.json
```

服务存活时每24小时检查结构、每7天完整核验，均只访问本地资料。过期、失败或热journal会停止金融读取；不自动修复或清空隔离状态。明确修复/恢复后，使用完整检查命令追加`--release-quarantine`解除持久隔离，再重启匹配服务以释放内存隔离；结构检查不能解封。检查命令会追加维护记录，不能当作严格只读盘点命令。

一次性导入入口为`tools/migrations/import_legacy.py --help`：必须提供已冻结的完整源清单、旧格式恢复核验、对应SHA、备份副本和迁移批次ID；不能用运行中的旧根替代副本。重复同批次只核对，不重复增加事实。该工具及其隔离测试仍保留，现行日常入口不调用它；已清理的旧目录不能再用作导入源。逐版本核对、恢复及当时保留范围见任务书；当前工作库及其固定版本不随旧目录清理删除，未设置自动清理期限。

已验收基线包括行情总览、原首只ETF大资金动向、统一SQLite存储和加载优化；2026-11-10已按明确授权提交、合并并推送9263586至origin/master，新版ETF交付状态另见status。个股的本地版本及正式验收进度见[当前状态](docs/status.md#stock-query-open-decisions)；已删除的旧归档不再作为恢复来源。本地代码保全不代替必要的数据备份；后续推送、切换GitHub默认分支、删除旧分支按明确授权执行。
