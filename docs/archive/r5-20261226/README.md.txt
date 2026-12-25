# TheWolf

个人本地行情研究工具，处于本地开发阶段。Python 提供本地服务，`apps/desktop` 是 React 浏览器应用。云端部署要求在实际部署前另定。

[启动](#启动) · [验证改动](#验证入口) · [异常排查](#运行与排错) · [本机日志](#本机日志) · [文档导航](#文档导航) · [当前状态](docs/status.md)

## 最小必读入口

- 开工先看[协作规则与 8 条工程底线](AGENTS.md)和[当前状态](docs/status.md)。按[自主边界](AGENTS.md#自主边界)执行，推送、合并主分支和删分支均须本人明确授权。
- 涉及产品或金融行为，查 [PRD](docs/PRD-V0.1.md) 和[业务约束](docs/Business-Constraints.md)。涉及外部数据，查[麦蕊优先数据源总表](docs/Data-Sources-V0.1.md#数据源清单)。
- 方案 1 阶段由本地 FastAPI/Pydantic 定义接口并自动导出精简 OpenAPI 与 TS 类型，禁止手改生成物；旧版手写契约与历史规则快照见[归档说明](docs/archive/rules-20261225/README.md)。源码与合成夹具纳入版本管理，审查报告、截图、日志、原件、真实数据和私有配置仅在本地保全。

<a id="固定验收与日常入口"></a>

## 启动

### 单独启动和一起启动

1. 在仓库根目录运行 `npm --prefix apps/desktop start`。使用已有 Node 22.12+、`apps/desktop/node_modules`、Python 3.11+ 和 `python/.venv`。
2. 等两个服务就绪，打开 [行情总览](http://127.0.0.1:5173/)。首次启动会创建独立的空库，四页均可打开，无需校准额度。仅浏览、搜索或预览不会联网。
3. 在这个终端按 `Ctrl+C` 停止两个服务。已发出的单次请求会先结束并保存结果，随后停止，排队任务不会开始。重启后可在“更新记录”里重试未完成项。端口被占用时不改端口，也不接管已有进程。

也可分两个终端启动。先运行 `npm --prefix apps/desktop run backend`（[后端入口](python/run_web.py)，固定 `127.0.0.1:8000`），再运行 `npm --prefix apps/desktop run frontend`（固定 `127.0.0.1:5173`）。[工作台](apps/desktop/src/App.tsx)通过同源 `/api/` 访问后端。唯一的连接检查为 [GET /api/health](http://127.0.0.1:8000/api/health)，返回本次启动 ID、数据库 ID、结构版本与可写状态。

### 启动配置和旧入口

新版只创建或复用仓库下的 `.local-data/thewolf-v1/thewolf-v1.sqlite3`。不加载旧应用配置，不扫描、迁移或清理其他数据库。重启保留自选、最近浏览、额度、资料和更新记录。中断任务标为未完成，等待手动重试。

`start`、`start:fixed` 和 `dev` 均使用[新版启动脚本](apps/desktop/scripts/start_web.mjs)。旧 Python 入口、旧接口和旧验证命令只供历史追溯，见[切换前说明](docs/archive/r4-20261225/README.md.txt)。

## 行情与资料更新

<a id="指数日-k-盘后补数"></a>

### 行情总览手动更新

[行情总览](http://127.0.0.1:5173/)手动更新四个指数与沪深北三市成交额。[大资金动向](http://127.0.0.1:5173/?page=fund-flows)独立更新四只核心 ETF，机构持仓点“加载报告”。没有定时更新或启动补跑。

### 标的查询

在[标的查询](http://127.0.0.1:5173/?page=stock-query)点“更新目录”，按代码、名称或拼音缩写选择股票或 ETF，再点“下载数据”或“更新数据”。个股可同时勾选财务、经营分析和行业对比。ETF 公告与定期报告单独点“加载报告”。只有主动取目录、下载、更新、加载报告或重试才会向数据源发请求。离线检查使用下方的合成测试。

### 数据控制台与麦蕊证书

[数据控制台](http://127.0.0.1:5173/?page=data-console)可查覆盖区间、缺日和更新记录。单行“更新数据”接续近期数据，历史缺口可单独预览。已缓存的四只核心 ETF 在未更新目录时也能按代码单只或批量更新。批量预览显示范围、预计麦蕊次数与剩余额度，确认时复查缺口。失败时展开明细或点“重试”，已成功的分项保留。

要停一笔更新，在顶部任务条或“数据控制台 → 更新记录”点该笔的“取消”。排队任务立即停止，运行中的任务等当前请求保存后停止。看到“已取消”后可点“重试”续办。已保存的数据、进度和实发次数都会保留。

- [本机配置读取](python/src/pmi/web/local.py)只在启动时加载 `.local-data/stock-materials/mairui-certificates.json` 的清单信息。`certificates` 数组每项含文件名 `file`、别名 `alias`、账号标识 `account` 和每日上限 `limit`。`current` 可选，填写时必须匹配其中一个 `file`。优先使用该证书，到期或额度用完时按清单顺序切换。
- 有效期按北京时间计算，日期格式为 `YYYY-MM-DD`。`valid_from` 是首个可用日，`valid_until` 是最后一个可用日，均含当日。`valid_before` 是首个不可用日，当天零点起停用，按前一天折算为 `valid_until`。例如 `valid_before=2026-12-26` 与 `valid_until=2026-12-25` 等价。两者同时填写必须一致。若日期冲突或 `current` 无匹配项，整份清单停用，麦蕊请求不发送，更新记录说明原因。
- 凭据只放在同目录、仅文件所有者可读写的对应 `.licence` 普通文件中。发送麦蕊 HTTPS 请求前才按别名读入内存。清单缺失或错误时仍可读本地数据，凭据不可用时不发送、不扣额。清单变化后重启后端。
- 用量按北京时间从 0 自动起算。“校准用量”可选，只修正当日偏移，保留本机实发次数。不得把真实配置、证书、数据或日志纳入 Git。

### 配置历史下载年限

在“数据控制台 → 缓存与额度”选择 3、5 或 10 年。默认 3 年，四页共用。修改后下次读取和预览采用新范围，不自动下载或删除历史。

## 验证入口

从仓库根目录运行。以下测试只使用临时库和合成回包，不需要启动固定端口或配置真实证书。

```sh
PYTHONPATH=python/src python/.venv/bin/python -B -S -m unittest discover -s python/tests -p 'test_store*.py'
PYTHONPATH=python/src python/.venv/bin/python -B -m unittest discover -s python/tests -p 'test_sources*.py'
PYTHONPATH=python/src python/.venv/bin/python -B -m unittest discover -s python/tests -p 'test_services*.py'
PYTHONPATH=python/src python/.venv/bin/python -B -m unittest discover -s python/tests -p 'test_web*.py'
npm run check:web
npm --prefix apps/desktop run typecheck
npm --prefix apps/desktop run build
npm --prefix apps/desktop run test:web
npm run check:docs
git diff --check
```

- [Web 单测](python/tests/test_web.py)在进程内通过 ASGI 调用 FastAPI，执行启动和退出流程。直接使用项目虚拟环境，无需监听端口或额外配置。
- [浏览器测试](apps/desktop/scripts/web.test.mjs)使用上一步构建的页面、[临时后端](python/tests/web_browser.py)与随机回环端口。使用已有 Playwright 和 Chromium，若位于项目外，分别用 `WOLF_PLAYWRIGHT_MODULE` 指定含 `index.mjs` 的 Playwright 包目录，用 `WOLF_BROWSER_EXECUTABLE` 指定本机 Chrome 可执行文件。
- 修改 [Web 路由](python/src/pmi/web/__init__.py)或[响应模型](python/src/pmi/web/models.py)后运行 `npm run generate:web`。用仓库已有的 `tools/contracts/node_modules` 生成 [OpenAPI](contracts/web.openapi.json) 和 [TypeScript 类型](apps/desktop/src/web.d.ts)。`npm run check:web` 只比对，不改文件。

## 运行与排错

### 本机日志

启动和端口错误看启动终端。更新失败看“数据控制台 → 更新记录 → 查看明细”，按记录号查看原因、范围和实发次数。服务未连上时先检查后端是否就绪，再点“重试”重读页面。

### 热更新

前端使用 Vite 的开发热更新。后端改动等当前更新结束后重启生效。没有 AST 热替换。

<a id="美债日常更新"></a>

## 文档导航

[项目地图](docs/Project-Map/index.html) · [产品需求](docs/PRD-V0.1.md) · [架构](docs/Architecture-V0.1.md) · [来源](docs/Data-Sources-V0.1.md) · [业务约束](docs/Business-Constraints.md) · [验收清单](docs/Acceptance-Checklist.md) · [编码规范](docs/Coding-Standards.md) · [路线图](docs/Roadmap-Tree.md) · [当前进度与授权](docs/status.md#progress)

美债与旧盘后任务已停用，历史说明见[切换前文档](docs/archive/r4-20261225/README.md.txt)。现行命令以上述入口为准。
