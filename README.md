# TheWolf

个人本地行情研究工具，当前处于本地开发阶段。Python 服务与 React 浏览器分离；`apps/desktop`沿用源码目录名，运行的是浏览器应用。已交付功能及当前增量见[status](docs/status.md)，云端正式运行要求在实际部署前另定。

## 最小必读入口

开始任务先读本节、[协作规则](AGENTS.md)、[当前状态](docs/status.md)。产品和金融变化再读[PRD §1–3](docs/PRD-V0.1.md)、[业务约束](docs/Business-Constraints.md)；涉及外部数据的开发或数据更新先读[取数规范与唯一清单](docs/Data-Sources-V0.1.md#取数规范)。其余按影响读[架构](docs/Architecture-V0.1.md)、[数据模型](docs/Data-Model-V0.1.md)、[编码规范](docs/Coding-Standards.md)、[任务流程](docs/Task-Workflow.md)和[独审规范](docs/Independent-Code-Review-Policy.md)。近期目标见[任务树](docs/Roadmap-Tree.md)。权限统一见[自主边界](AGENTS.md#自主边界)。同一任务中未变的内容不重复通读，历史日志仅在需要追溯时查相关条目。

需求归PRD，架构归Architecture，操作命令归本页；HTTP结构只编辑`contracts/openapi.yaml`，其余生成物禁止手改。审查报告、截图、日志、来源原件、真实数据和机器私有配置只在本地保全，不纳入发布树。源码测试及合成夹具是可复现代码，保留纳管。

| 要查的问题 | 唯一入口 |
|---|---|
| 各页面能做什么，数据如何到达页面 | 双击[项目地图](docs/Project-Map/index.html)，离线查看功能全景与数据流转。从上证指数日 K 可查[接口与采集流程](docs/Project-Map/index.html#source/sse-dayk/request)和[指标溯源](docs/Project-Map/index.html#metric/close/display)。请保留同目录的 `assets/` 和 `data/`。 |
| 已保存哪些字段、覆盖什么标的／期间、能否读取 | [数据目录与阅读说明](docs/Data-Model-V0.1.md#data-reading)；覆盖数字带盘点时点，区分已实现、样本和待定 |
| 哪些功能已有页面、哪些只有后台 | [功能结构](docs/Functional-Structure.md) |
| 数据如何关联、存在哪里、由谁校验 | [架构的数据关系与存储映射](docs/Architecture-V0.1.md#data-relationships) |
| 某个功能还缺什么数据 | [PRD数据依赖](docs/PRD-V0.1.md#feature-data-dependencies)，引用数据目录项，不再抄字段定义 |
| 数据来自哪里、是否准入及允许怎样获取 | [来源唯一清单](docs/Data-Sources-V0.1.md#数据源清单)；任务授权、进度和验收仍查status |

## 验证入口

从仓库根执行，按本次新增及受影响路径选择以下命令；此处是检查入口，不要求每个任务全部运行。纯文档改动只查受影响条款、链接和差异；已有有效代码检查可复用。需已有 Python 3.12、Node 22.12+及锁文件对应依赖，不自动安装。项目服务依赖见`python/requirements.lock`；契约工具分别使用`tools/contracts/requirements.lock`和同目录`package-lock.json`，前端依赖见`apps/desktop/package-lock.json`。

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

ETF迁入的合成验证沿用上述已有环境。`WOLF_CHECK_ROOT`须为本次独占目录，smoke的输出子目录必须尚不存在；`single`覆盖空数据及显式发布，`four`、`expanded`、`states`覆盖不同配置、历史与缺失状态。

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
# 沿用上文已有浏览器环境变量；独占临时端口与合成连接，复现并检查旧首页缓存恢复：
node apps/desktop/scripts/browser_entry_cache.mjs
```

单只 ETF 查询可用以下隔离检查复验目录、历史回填、净值、份额申赎和详情页。第二条命令沿用上文的 Playwright 和浏览器环境变量，以内存夹具打开正式组件。

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_etf_query_catalog test_etf_history_sync test_etf_query_download test_etf_manager_nav test_etf_query_events test_etf_query_share_flow test_etf_query_view test_etf_price_change
node apps/desktop/scripts/etf_query_browser.mjs
node apps/desktop/scripts/stock_download_poll_browser.mjs
```

数据控制台沿用上面的 Playwright 和 Chrome 环境变量。检查使用隔离库及模拟来源，端口自动分配。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_data_console
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python/src:python/tests python/.venv/bin/python -B python/tests/data_console_smoke.py
```

## 启动

### 本地数据与环境

用户始终通过 **http://127.0.0.1:5173/** 访问，后台固定8000。日常使用、开发查看和验收共用这一入口，运行当前工作区代码。只保留一套面向用户的服务。自动化隔离测试可以使用临时端口，测试结束关闭。

沿用已确认的一份本地工作库，指数、量额、ETF共用SQLite，原件保留在原件池。不因代码修改、启动或验收复制数据库；普通开发不制作备份、源码发布包或切换清单。实际数据删除、迁移和覆盖的保护要求见[业务约束§5](docs/Business-Constraints.md#5-数据保留与恢复)。

### 固定验收与日常入口

双击仓库根目录的`TheWolf-daily.command`，或执行：

```bash
npm --prefix apps/desktop start
# 使用同一入口，不另开环境：
npm --prefix apps/desktop run dev
# 仅启动，不自动打开浏览器：
npm --prefix apps/desktop start -- --no-open
```

`start`、`dev`、`start:fixed`均启动当前工作区并固定使用5173/8000；已有`TheWolf-daily.command`只需指向此工作区的`apps/desktop/scripts/start_fixed.mjs`。启动成功后自动打开5173，Ctrl+C关闭本次前后端。端口占用会给出明确错误，不自动改号、不接管未知进程；已有正确实例时直接使用页面。

日常启动默认让后端读取 macOS 的网络代理设置。切换网络或 VPN 后，如需重开后端，在原启动窗口按 Ctrl+C，再双击 `TheWolf-daily.command`。如果这次特意在终端设置了代理和例外地址，从该终端运行 `./TheWolf-daily.command --inherit-proxy` 即可沿用这些变量。

旧设计稿路径`/market/overview.html`会返回当前入口，并清除同源页面资源缓存，保留操作记录、偏好和Cookie。若Chrome缓存了旧首页和旧页面，输入根地址仍自动跳转，可打开一次`http://127.0.0.1:5173/market/overview.html?entry-reset=1`刷新旧缓存，之后继续使用根地址；无需清理全部浏览器数据。

配置优先使用显式`--config`，否则读取`.local-data/config.json`。已有项目还可从旧`runtime-release.json`取得配置文件位置，或沿用旧`market-overview.json`；这些只是配置来源，不再选择旧源码包或扫描清单。配置只读取一次，端口在内存中统一为5173/8000，私有文件、数据根及金融写权限不被自动改写。无配置时说明缺少什么，不伪造真实数据或静默生成样本。

前后端来自同一工作区；修改后台或启动配置后正常重启，前端修改后刷新5173。结果检查通过即可交付，不再单独切换发布环境。历史包无需搬动或整理即可使用新入口。

### 指数日 K 盘后补数

从项目根目录执行下面一行，可以在临时库验证首次备齐三年、平时只补缺日、重复运行、来源不一致和保存失败。测试会打印每项的中文说明，结束时清理自己生成的假数据。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_index_close_update.py
```

手动补工作库时，使用项目已有的指数写入配置和请求额度。下列入口一次更新已启用的总览指数，结束后打印补到的交易日、结果和失败原因。`success` 表示已补数据，`no_new_data` 表示本地已齐，`failed` 会给出原因。有任何一个指数未通过，整批保留更新前的行情。普通打开页面读取本地行情。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.after_close --config .local-data/config.json
```

ETF 份额和已下载股票的日 K 共用同一条命令。加 `--module etf_shares` 或 `--module stock_daily` 可单独运行。加 `--module all` 会依次运行指数、ETF、个股，并分别打印结果。该命令手动运行一次，按本地配置使用原有来源和额度。

上述命令按交易日给原 ETF 观察池补份额。程序可以从已有的基金报告里核对上市日，也支持原 ETF 凭据文件中的 `listings`（基金身份 `member_id`、上市日 `listed_on` 和原件 `source_id`）。如果库里已能证明该基金在三年窗口开始时就有份额，直接用这段历史。除此以外，上市日查不到时会保留原份额并说明原因。

每只股票第一次备齐近三年，新股从已核实的上市日起算。打开图表直接读本地。手动更新时，沪市和深市只请求缺少的交易日，中途退出后可接着补。深市使用深交所「证券历史行情」的股票栏，旧日 K 的量额单独保留。北市首次从官方日 K 截取所需历史，核实前只能列出后续缺日。同批已补齐的其他股票仍会保存。[三市行情来源](docs/Data-Sources-V0.1.md#stock-three-year-price-sources)

下面一行用临时库模拟首次下载、漏掉中间一天、中断后续传和失败保留旧图，也会检查 ETF 份额和三个模块的执行顺序。运行结束看到 `OK` 即通过。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B python/tests/test_etf_stock_close_update.py
```

### 标的查询

在 5173 的“市场研究 → 标的查询”中按代码、名称或已有拼音缩写点选公司。有任一项可展示的本地资料即可打开五模块详情。点击「下载数据」「重试」或「更新数据」会请求当前股票的数据并在保存后刷新页面。经营分析在首单及每次更新时直接保存 F10 收入明细，普通打开读取本地。每次点击按北京时间确定最近已收盘交易日。当天且目标收盘日相同的未完成任务继续补缺。打开“我的自选”时先按添加倒序找有缓存的公司，再查最近浏览。主动点选的最近十家公司保存在同一套本地系统中。[股票目录来源规则](docs/Data-Sources-V0.1.md#stock-query-catalog-sources) · [自选与浏览](docs/PRD-V0.1.md#stock-query-favorites-requirements)

普通 A 股目录通过私有配置 `stock_catalog_daily_root` 指定与工作库分开的已有目录，用于保存每日来源文件和核对结果。启动 5173/8000 时，后台调用 [update_stock_catalog](python/src/pmi/market_data/stock_lookup/daily.py)；同一北京时间自然日不会重复联网。项目一直开启时跨日检查，关闭时随服务停止；不需要 Codex 自动化或系统定时任务。北市读取使用本机已有的 Node、Chrome 和 Playwright，逐页读取官网股票列表。三市全部通过后才更新正式搜索。停用方法：移除该配置项并重启项目，已存数据仍可查。

沪深 ETF 全量目录按次导入，搜索页标明所用批次的日期。已有两所同批目录原件时，把下例路径换成原件所在目录即可离线核对挂牌日期、分页和数量。工具输出统计日和两市各自的数量。

```bash
PYTHONPATH=python/src python/.venv/bin/python -B -m pmi.market_data.etf_query.catalog --evidence "/path/to/etf-catalog-evidence"
```

同一工具的 `--collect` 会访问交易所并把原件写入指定的新目录，`--config` 会把核对成功的批次发布到指定配置的本地库。两项分别用于获准的取数和入库操作。[两市目录来源](docs/Data-Sources-V0.1.md#stock-query-etf-catalog-sources)

在「标的查询」里选择任一只沪深场内 ETF，点击「下载数据」开始入库。已有缓存时点「更新数据」。可从[沪市 510050](http://127.0.0.1:5173/?etf=510050) 或[深市 159919](http://127.0.0.1:5173/?etf=159919) 直接进入。首次下载以成立以来或近十年为目标，沪市日 K 保存可取得的全部上市历史。展开「同步记录与历史覆盖」可查看实际日期和仍待补的字段。[字段与来源](docs/Data-Sources-V0.1.md#stock-query-etf-detail-sources)

如需这只基金每天更新，先勾选「盘后自动更新」，再点下载或更新。服务运行时在北京时间交易日 18:00、每日 23:30 和 09:30 检查。电脑关机或休眠几天后，下次启动会按已有记录追补。取消勾选再点更新即可停止后续自动更新。下载中可直接改选并点「保存盘后设置」，当前下载继续，取消后不再自动重试。断网期间仍可浏览本地数据。已登记基金遇到请求或保存失败后，服务会在 30 分钟重试期满后的定时检查中补缺，也可手动点击「更新数据」。[验收用例](docs/tasks/TASK-20261118-stock-query-development.md#stock-query-etf-acceptance)

单股资料的可选配置 `stock_query.source_root` 与上述目录日更分开。旧的 `stock_query.daily_at` 只检查预先准备的同日三市文件，不能和正式项目的取数方法同时启用。

在 `stock_query.source_root/markets/manual.json` 登记 `{"markets":["SH","SZ","BJ"]}` 后，当前目录内的普通 A 股可共用所属交易所的按需下载入口。服务沿用 `stock_query.hosts` 中对应的官网主机。搜索和预览读取本地，用户点击下载相关按钮后才查询这只股票。新任务分别固定最近收盘日和财报披露截止时间。要关闭某个市场的通用入口，从该文件移除对应市场即可，既有单股登记仍可独立使用。[单股手动下载来源](docs/Data-Sources-V0.1.md#stock-query-manual-catalog-sources)

个股详情使用交易所日行情及正式披露链接。已核准正式保存的麦蕊证书可配置于私有来源根目录的 `mairui.licence`，仅属主可读写。个股下载按财务窗口选取利润、每股、现金流、期末股本和资产负债表所需列；沪深分红实施事件另存。当前及收盘回看的财务测算在同步时发布。同一证券同日同目标的未完成任务复用已核分表。主动更新与更正重查按[产品规则](docs/PRD-V0.1.md#stock-query-valuation-periods)执行。服务在发送前按北京时间自然日在本地记账，每天最多 500 次，失败和重试也计数。五模块读取同一工作库，估值使用本地未复权收盘和该日核准股数。下载明细可打开已取得的正式公告链接。[可用字段与正式使用条件](docs/Data-Sources-V0.1.md#stock-query-free-supplement) · [当前实测](docs/status.md#stock-query-open-decisions)

首次仅导入沪深两市时，使用[本地导入工具](tools/migrations/seed_sh_sz_catalog.py)，不启用日更。按同一资料日期提供前两份文件，`--sh-count`、`--sz-count` 分别填写经交易所统计核对的普通A股数。参数说明：`PYTHONPATH=python/src python/.venv/bin/python tools/migrations/seed_sh_sz_catalog.py --help`。已有其他目录批次时工具拒绝覆盖。

结构化个股下载的隔离检查可从仓库根运行：

```bash
PYTHONPATH=python/src:python/tests python/.venv/bin/python -B -m unittest test_stock_structured_page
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
