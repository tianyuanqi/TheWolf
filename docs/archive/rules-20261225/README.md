# 2026-12-25 R0 规则与文档瘦身前归档

本目录保存 R0 重写前的 14 份原始文档完整快照，以 `.txt` 后缀留存（避免文档检查脚本误扫历史相对路径）。内容仅供追溯，不作为现行开发或验收规则。

| 原文件路径 | 归档文件 | R0 处理 |
|---|---|---|
| `AGENTS.md` | [AGENTS.md.txt](AGENTS.md.txt) | 重写精简，合入 8 条工程底线、交接与独审规则及唯一文档分工表 |
| `README.md` | [README.md.txt](README.md.txt) | 局部更新入口与文档导航 |
| `docs/Business-Constraints.md` | [Business-Constraints.md.txt](Business-Constraints.md.txt) | 删除美债日更与手写 OpenAPI 约束，保留金融与时间约束 |
| `docs/Coding-Standards.md` | [Coding-Standards.md.txt](Coding-Standards.md.txt) | 改为 FastAPI 自动契约与单机实用规范 |
| `docs/Data-Sources-V0.1.md` | [Data-Sources-V0.1.md.txt](Data-Sources-V0.1.md.txt) | 废除免费一票否决，重写为麦蕊优先数据源总表 |
| `docs/Architecture-V0.1.md` | [Architecture-V0.1.md.txt](Architecture-V0.1.md.txt) | 重写为方案 1 关系型 SQLite + 自动契约架构 |
| `docs/PRD-V0.1.md` | [PRD-V0.1.md.txt](PRD-V0.1.md.txt) | 清除验收分项与新旧矛盾段，保留四页现行需求 |
| `docs/Acceptance-Checklist.md` | [Acceptance-Checklist.md.txt](Acceptance-Checklist.md.txt) | 剥离 12-24 临时验收脚本，保留通用 27 项主线 |
| `docs/Roadmap-Tree.md` | [Roadmap-Tree.md.txt](Roadmap-Tree.md.txt) | 更新为 R0–R6 与后续二/三阶段路线 |
| `docs/status.md` | [status.md.txt](status.md.txt) | 切换至方案 1（R0 完成，待启动 R1） |
| `design/README.md` | [design-README.md.txt](design-README.md.txt) | 降级为轻量 UI 约定 |
| `docs/Task-Workflow.md` | [Task-Workflow.md.txt](Task-Workflow.md.txt) | 核心并入 `AGENTS.md`，原文件已移除 |
| `docs/Independent-Code-Review-Policy.md` | [Independent-Code-Review-Policy.md.txt](Independent-Code-Review-Policy.md.txt) | 核心并入 `AGENTS.md`，原文件已移除 |
| `docs/Implementation-Plan-V0.1.md` | [Implementation-Plan-V0.1.md.txt](Implementation-Plan-V0.1.md.txt) | 并入 `docs/Roadmap-Tree.md`，原文件已移除 |
