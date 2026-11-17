# TheWolf

个人本地行情研究工具，当前处于本地开发阶段。Python 服务与 React 浏览器分离；`apps/desktop`沿用源码目录名，运行的是浏览器应用。已交付功能及当前增量见[status](docs/status.md)，云端正式运行要求在实际部署前另定。

## 最小必读入口

开始任务先读本节、[协作规则](AGENTS.md)、[当前状态](docs/status.md)。产品和金融变化再读[PRD §1–3](docs/PRD-V0.1.md)、[业务约束](docs/Business-Constraints.md)；涉及外部数据的开发或数据更新先读[取数规范与唯一清单](docs/Data-Sources-V0.1.md#取数规范)。其余按影响读[架构](docs/Architecture-V0.1.md)、[数据模型](docs/Data-Model-V0.1.md)、[编码规范](docs/Coding-Standards.md)、[任务流程](docs/Task-Workflow.md)和[独审规范](docs/Independent-Code-Review-Policy.md)。近期目标见[任务树](docs/Roadmap-Tree.md)。权限统一见[自主边界](AGENTS.md#自主边界)。同一任务中未变的内容不重复通读，历史日志仅在需要追溯时查相关条目。

需求归PRD，架构归Architecture，操作命令归本页；HTTP结构只编辑`contracts/openapi.yaml`，其余生成物禁止手改。审查报告、截图、日志、来源原件、真实数据和机器私有配置只在本地保全，不纳入发布树。源码测试及合成夹具是可复现代码，保留纳管。

| 要查的问题 | 唯一入口 |
|---|---|
| 已保存哪些字段、覆盖什么标的／期间、能否读取 | [数据目录与阅读说明](docs/Data-Model-V0.1.md#data-reading)；覆盖数字带盘点时点，区分已实现、样本和待定 |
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

旧设计稿路径`/market/overview.html`会返回当前入口，并清除同源页面资源缓存，保留操作记录、偏好和Cookie。若Chrome缓存了旧首页和旧页面，输入根地址仍自动跳转，可打开一次`http://127.0.0.1:5173/market/overview.html?entry-reset=1`刷新旧缓存，之后继续使用根地址；无需清理全部浏览器数据。

配置优先使用显式`--config`，否则读取`.local-data/config.json`。已有项目还可从旧`runtime-release.json`取得配置文件位置，或沿用旧`market-overview.json`；这些只是配置来源，不再选择旧源码包或扫描清单。配置只读取一次，端口在内存中统一为5173/8000，私有文件、数据根及金融写权限不被自动改写。无配置时说明缺少什么，不伪造真实数据或静默生成样本。

前后端来自同一工作区；修改后台或启动配置后正常重启，前端修改后刷新5173。结果检查通过即可交付，不再单独切换发布环境。历史包无需搬动或整理即可使用新入口。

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

一次性导入入口为`tools/migrations/import_legacy.py --help`：必须提供已冻结的完整源清单、旧格式恢复核验、对应SHA、备份副本和迁移批次ID；不能用运行中的旧根替代副本。重复同批次只核对，不重复增加事实。逐版本核对、恢复及切换顺序见任务书；旧数据和旧版本本轮保留，未设置自动清理期限。

已验收交付包括行情总览、首只ETF大资金动向、统一SQLite存储和加载优化；2026-11-10本人授权由`codex/etf-flow`一起提交并合并到本地`master`，暂不推送。标的查询继续留在本地保全。旧分支与归档不并入master。本地代码保全不能替代业务数据备份；推送、切换GitHub默认分支、删除旧分支及日常版本切换分别按明确授权执行。
