# 当前项目状态

**2026-12-26 · 本人已确认 R4 真实试运行验收和 R5 交付复审通过，授权发布 R5 基线。范围止于 R5，不进入 R6。**

<a id="progress"></a>

## 当前进度与下一步

| 阶段 | 结果与范围 |
|---|---|
| R0–R3 | 协作规则、[关系库](Data-Model-V0.1.md)、[来源适配器](Data-Sources-V0.1.md)及[四页业务服务](Functional-Structure.md)已完成。R1–R3 分别为 `f2185ed`、`5acf0bc`、`d9f7382` |
| R4 | 本人确认试运行验收通过。清理前基点为 `5084411`。深交所节流、按来源暂停和连接复用见[架构正文](Architecture-V0.1.md#data-save-read-flow) |
| R5 | 在 `feat/v1-clean-rebuild` 按 D01–D10 清理 444 个退役文件。保留五份顶层样式、ETF 报告解析依赖 `pdfplumber`、11 个 Python 测试文件和 131 项用例。统一[验证入口](../README.md#验证入口)，同步[地图](Project-Map/index.html)与现行文档 |
| R6 | UI 重做另行启动 |

**离线验证通过**。`npm run check` 已跑完四组单测（19 + 41 + 56 + 15）、26 条接口的契约比对、前端类型检查与构建、四页浏览器回归、文档检查和 Git 差异格式检查。使用本机 Playwright 与 Chrome，单独运行 `npm --prefix apps/desktop run test:web`、`npm run check:docs` 和 `git diff --check` 也通过。图表包仍有 543.96 kB 超过默认 500 kB 的构建提示。

**R5 发布范围**。在 `feat/v1-clean-rebuild` 提交清理结果。核对远端与本地 `master` 同为 `f71fcff` 且标签没有冲突后，非快进合并到 `master`。合并后须通过 `npm run check`，仅将 `master` 和附注标签 `v1.0-clean-baseline` 一起原子推送到 GitHub。保留本地功能分支和归档分支。

## 本轮边界

- 验证只用现有依赖、临时库、合成响应和本机回环端口。联网仅限核对和发布 GitHub 基线。禁止真实取数、联网安装或访问私有资料。R2 的 5 次实测授权已用完。
- 旧工作库、验收库、现行库、证书、本地审查资料与本机启动快捷方式均在清理范围外。保留本地历史归档分支，不改写历史。
- <a id="treasury-scope-20261224"></a>美债 10 年及 30 年代码已退役，定时任务和备份演练已停用。美债历史数据和旧库保留在本机，日后由本人自行处理。

<a id="open-issues"></a>
<a id="stock-query-open-decisions"></a>

## 待核事项

- 北交所个股下载暂关，待日线量额口径和接口 403 核清后再评估。北交所股票日报仍用于三市成交额。
- 深市指数早期 546 日已由麦蕊覆盖。回包未明示量额单位，适配器按手、元解释。与交易所统计范围是否完全一致仍待独立核对。

## 历史与导航

[清理前状态](archive/r5-20261226/status.md.txt) · [深市股票日行情历史报告](archive/r5-20261226/深市股票日行情更新问题报告-2026-12-10.md.txt) · [2026 年 12 月结项](archive/status-log/2026-12.md) · [2026 年 11 月结项](archive/status-log/2026-11.md) · [R0 前状态](archive/rules-20261225/status.md.txt) · [路线图](Roadmap-Tree.md) · [文档分工](../AGENTS.md#现行文档职责表全仓唯一)
