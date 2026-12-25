# 当前范围与后续

范围与依赖见[目标树](Roadmap-Tree.md)，授权、进度、验收结论及未关闭问题统一见[当前状态](status.md)。

- **现有范围**涵盖行情总览、大资金动向、统一 SQLite 存储、加载优化和[标的查询](PRD-V0.1.md#stock-query-requirements)。个股支持结构化下载，沪深场内 ETF 在同一页面提供目录搜索、单只详情、历史下载和增量更新。
- **保留的历史记录**包括[个股版本](archive/status-log/2026-11.md#status-stock-nov-implementation)、[固定 15 只抽验](tasks/ACCEPTANCE-20261209-stock-etf-availability.md#random-remediation)和[另试五只的本地开发基线](tasks/ACCEPTANCE-20261209-stock-etf-availability.md#user-baseline-20261210)。后者不改变原抽验结论。
- **后续范围**中的黄金、石油、美债等其他品种查询页另行安排。长期指标、估值、AI、桌面分发等规划不构成开工授权。

沿用原编号追溯工作。1.1—1.3 的旧专用实现已退役，2.1 关联行情总览，工1 为前后端分离，工2 为数据和运行基础，工3 沿用原编号维护启动入口与协作流程，原生客户端已退出范围。[旧运行目录、备份与未选中发布包的清理记录](archive/status-log/2026-11.md#project-legacy-cleanup-20261112)保留，现役测试、工具和设计稿继续使用。
