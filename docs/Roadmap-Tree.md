# 目标—任务树

记录可交付目标与依赖；保留的历史树见[本月日志](archive/status-log/2026-11.md)。挂树不授权，不为内部步骤增建管理任务。仅目标、依赖或交付里程碑变化时更新。飞书只在本人点名时改。树≤120行，不入默认必读。

2026-11-13固定5173与开发流程简化沿用G-DELIVERY → MASTER-BASE／1.1—1.3／工3，不新增管理任务。范围及当前结果统一见[status](status.md)。

当前授权和未关闭问题统一见[status](status.md)。本次移出的旧阶段原文保存在[本月日志](archive/status-log/2026-11.md)“本地规则简化前的当前记录归档”节，历史验收、失败及原表回读结论不变。

- G-DELIVERY：已验收行情总览与前后端分离交付｜阶段：用户验收通过｜分支：master；新增开发在codex/etf-flow，原验收保持。
  - MASTER-BASE：仓库基线、设计恢复、启动入口与协作流程｜所属1.1—1.3／工3｜前置G-DELIVERY、BSE、DAILY-LIVE｜可见：用户固定通过5173查看当前工作区，按受影响路径验证交付。固定5173日常启动流程11-17用户验收通过；当前状态见[status](status.md)，原验收与清理结论见[本月日志](archive/status-log/2026-11.md)。
  - OVERVIEW-PERF：加载性能｜阶段：技术完成（L2独审通过）、11-10用户验收通过｜前置BSE｜原成果已随9263586基线交付，分支master；1秒为后续方向。旧问题及审查结论保持，原表rev345。[任务书](tasks/TASK-20261106-overview-load-performance.md)
- ETF-FLOW：大资金动向新设计｜父：无（02当前目标）｜前置ETF-DESIGN、已验收ETF／SQLite基线｜可见：按定稿展示当前池回算、净申赎、事件与持有人资料。11-12原验收及11-15成员模块验收保持；D1—D5最新增量和加载优化11-17用户验收通过；运行和当前进度见[status](status.md)，经过见[任务书](tasks/TASK-20261111-etf-flow-design-update.md)。
  - ETF-DESIGN：1．确定页面布局与展示内容｜父：ETF-FLOW｜直接前置：无｜可见：四只ETF示例、机构持仓及跨期变化、单只净流入与5/20/60日累计、上下双图；股东明细需求待定、暂缓；示例不授权真实扩池｜最新依据：[11-14定稿包](../design/versions/fund-flows-20261114.zip)；确认及当前状态见[status](status.md)，11-11历史定稿保留。
  - ETF-S1：2．确认首只ETF的数据来源｜阶段：原阶段技术完成｜父：ETF-FLOW｜直接前置：ETF-DESIGN｜可见：来源、日期、单位和历史覆盖有据可查；已选来源A，原限制保持｜原成果已随11-10基线交付，分支master。[阶段记录][etf-original]
  - ETF-S2：3．保存数据并计算份额与净申赎｜阶段：原阶段技术完成｜父：ETF-FLOW｜直接前置：ETF-S1｜可见：计算结果、版本和缺数说明；正式阈值仍待确认｜原成果已随11-10基线交付，分支master。[阶段记录][etf-original]
  - ETF-S3：4．把服务结果接到大资金动向页面｜阶段：原阶段技术完成，随原首只11-10验收通过｜父：ETF-FLOW｜直接前置：ETF-S2｜可见：摘要、图表、明细与证据联动｜分支master；新设计交付见父任务。[阶段记录][etf-original]
  - ETF-S4：5．补齐首只历史并核对真实页面｜阶段：原阶段技术完成｜父：ETF-FLOW｜直接前置：ETF-S3｜可见：321日输入及原真实页面已核对；来源限制保持，后续取数另批｜原成果已随11-10基线交付，分支master。[阶段记录][etf-original]
  - ETF-MIGRATE：6．让已有功能在当前版本正常运行｜阶段：技术完成，随原首只11-10验收通过｜父：ETF-FLOW｜直接前置：ETF-S4、MASTER-BASE｜可见：进入ETF页并切回总览｜原成果已随9263586交付，分支master。[任务书][etf-current]
  - ETF-DISPLAY：7．补齐单只累计值和图上事件标记｜阶段：技术完成，随原首只11-10验收通过｜父：ETF-FLOW｜直接前置：ETF-MIGRATE｜可见：5／20日累计、事件和折算依据｜原成果已随9263586交付，分支master。[任务书][etf-current]
  - ETF-READY：8．准备只读页面供你检查｜阶段：原首只11-10已验收，旧临时预览已结束｜父：ETF-FLOW｜直接前置：ETF-DISPLAY｜可见：原已审页面；未覆盖真实折算实例的限制保持｜分支master；当前新版入口见父任务。[任务书][etf-current]
  - ETF-PARAMS：待安排：确认异常提示的正式参数｜阶段：搁置｜父：ETF-FLOW｜直接前置：ETF-S4｜等：本人决定参数及启用范围｜可见：按已定口径显示异常提示｜分支未安排，本轮不执行。[阶段记录][etf-original]
  - ETF-EXPAND：加入后续ETF观察对象｜父：ETF-FLOW｜直接前置：ETF-S4、ETF-DESIGN的本轮范围｜可见：新增对象补齐历史后参与观察；实施沿用[最新开发任务](tasks/TASK-20261111-etf-flow-design-update.md#2026-11-14-开发任务机构指标资金展示与etf接入)，不包含股东明细；本次对象及机构持仓增量见[ETF需求§1](tasks/ETF-Requirements-Draft-20261105.md#10-已确认的观察对象)，当前授权、问题及进度见[status](status.md)。[原阶段记录][etf-original]
- STOCK-QUERY：标的查询｜沿用DEFER-STOCK；[股票需求](PRD-V0.1.md#stock-query-requirements)对应[开发任务与验收范围](tasks/TASK-20261118-stock-query-development.md)｜前置：相应模块定稿、首批对象／期间及金融口径明确、来源满足准入和具体操作授权｜可交付：限定股票范围的搜索、自选、走势、经营分析、财务趋势、行业对比及估值参考，正式页面与数据可追溯。ETF 范围含[全量目录搜索](PRD-V0.1.md#stock-query-etf-catalog)及[单只手动下载与增量更新](PRD-V0.1.md#stock-query-etf-download)；黄金、石油、美债等其他品种查询另行安排；原codex/multi-asset-query成果保全，不纳入本基线。既有[10年／30年美债本地存储与接入](tasks/TASK-20261115-treasury-yields-storage.md)保留为数据基础里程碑，前置七品种调研及已验收统一存储，不代表美债查询页获准实施。当前授权、进度及待定问题只见[status](status.md)，挂树不授权开工。
  - 美债日常更新与数据保护｜沿用STOCK-QUERY／DEFER-STOCK｜前置：上述本地接入及本人确认[一页实施计划](tasks/TASK-20261116-treasury-yields-daily-update.md)｜可交付：北京时间08:00本地更新、停机补更、月度FRED核对与60次额度、可恢复备份；不含详情页和其他品种。当前授权及进度只见[status](status.md)。
- STORAGE-BASELINE：统一存储与读取｜父G-DELIVERY→OVERVIEW-PERF，复用2.1／工2｜阶段：技术完成（独审通过）、11-10用户验收通过｜前置原方案／盘点／基准保持｜备份、导入、56版本核对、恢复、切换及旧读取退役已完成，原成果已随9263586交付，分支master。首页≤2.1秒、增量≤90秒，原失败／限制等历史结论保留，旧归档已按11-12授权删除；原表rev345。[任务书](tasks/TASK-20261107-storage-read-baseline.md)

ETF看板整理仍待用户验收：11-10已完成原记录及10个既有步骤／待定事项的依赖和分支整理，自检通过，原表66条记录17列回读一致。[核对记录](archive/task-board-etf-20261110/verification.md)。本次仅更新本地当前投影，外部同步待明确授权。

[etf-current]: tasks/TASK-20261107-etf-flow-integration.md
[etf-original]: tasks/TASK-20261107-etf-flow-integration.md#看板整理2026-11-10
