# 目标—任务树

记录可交付目标与依赖；保留的历史树见[本月日志](archive/status-log/2026-11.md)。挂树不授权，不为内部步骤增建管理任务。仅目标、依赖或交付里程碑变化时更新。飞书只在本人点名时改。树≤120行，不入默认必读。

2026-11-13固定5173与开发流程简化沿用G-DELIVERY → MASTER-BASE／1.1—1.3／工3，不新增管理任务。范围及当前结果统一见[status](status.md)。

2026-11-11新定稿正式开发：ETF-FLOW／工2，沿用reczz28VwbPFdeMp；前置ETF-DESIGN定稿及已验收ETF/SQLite基线。本人已认可技术标准并授权N1方案/独审→N2当前池按需回算→N3持有人服务→N4页面→N5独审及获准真实联调；N1方案独审通过，N2—N4实现及隔离验证完成，L3代码独审需要修改，追加一轮三项修改/定向隔离验证完成，待独立复查，真实联调另批；新版未技术结项/未验收。D-01—D-04已确认，旧验收/轮次保持，不新增切片；已按本人授权安全切至codex/etf-flow／9263586，无须快进，改动完整保留；未提交/合并/推送，后续Git及真实操作另批。见[任务书](tasks/TASK-20261111-etf-flow-design-update.md)；原表rev381为此前交回记录，本次追加授权待同步，旧验收及其他字段保留。

定稿前原型回算（2026-11-11）：ETF-DESIGN／工2，父ETF-FLOW；前置已确认回算需求及移除观察记录后的原型。步骤：固定当前观察池/取消模式切换→定向离线自检→原表同步；仅设计与必要记录，不改正式代码、不删已有数据。当次技术完成（自检通过），原表reczz28XtrZPVmt6 rev375已回读，最新阶段见下方ETF-DESIGN。[任务书](tasks/TASK-20261110-etf-holders-prototype.md#2026-11-11追加原型统一当前观察池回算)

定稿前原型精简（2026-11-11）：ETF-DESIGN／工2，父ETF-FLOW；前置现有原型和已确认历史回算需求。步骤：取消观察记录需求及.12原型→离线自检→原表同步；不改正式代码、不删已有数据，不连带修改原型回看模式。当次技术完成（自检通过），原表reczz28XtrZPVmt6 rev374已回读，原产品验收保持。[任务书](tasks/TASK-20261110-etf-holders-prototype.md#2026-11-11追加取消观察记录模块)

本轮需求调整（2026-11-11）：沿用ETF-FLOW／工2及原记录reczz28VwbPFdeMp，前置为原ETF需求和本人本次确认；步骤为需求修订→文档自检→原表同步。取消当时版本和每日信号永久快照，保留当前观察池历史回算及必要追溯依据；仅改需求与必要任务记录，不改代码/设计，不删除数据，不新增切片。阶段：技术完成（自检通过），无需单独验收；新需求尚未实施，原产品验收保持，原表同记录rev373已回读。[任务书](tasks/TASK-20261107-etf-flow-integration.md#历史回算需求调整2026-11-11仅文档)

2026-11-10接续：ETF-FLOW／工2、STORAGE-BASELINE及OVERVIEW-PERF／2.1已提交9263586并合并本地master；本人现明确授权推送origin/master并附交付说明。前置为已验收且独审通过的同一成果，其他改动保留；已推送9263586，远程与本地master一致；原表同记录推送结果rev361已回读。

- G-DELIVERY：已验收行情总览与前后端分离交付｜阶段：用户验收通过｜分支：master；优化在codex/etf-flow；原验收保持。
  - MASTER-BASE：仓库基线、设计恢复、启动入口与协作流程｜所属1.1—1.3／工3｜前置G-DELIVERY、BSE、DAILY-LIVE｜可见：用户固定通过5173查看当前工作区，按受影响路径验证交付。固定5173日常启动流程11-17用户验收通过；当前状态见[status](status.md)，原验收与清理结论见[本月日志](archive/status-log/2026-11.md)。
  - OVERVIEW-PERF：加载性能｜分支：codex/etf-flow（未提交）｜阶段：用户验收通过｜交付依据：原只读预览已关闭，其后随STORAGE-BASELINE完成只读日常交付｜完成依据：代码完成（L2独审通过）；2026-11-10用户确认通过，本人确认加载时间符合预期｜前置BSE与原独审轮次/失败记录保持，1秒为后续优化目标，未授权恢复采集/定时或Git写。[任务书](tasks/TASK-20261106-overview-load-performance.md)；原表reczz28WIyuGvryK本次验收rev345已回读，父依赖保持。
- ETF-FLOW：大资金动向新设计｜父：无（02当前目标）｜前置ETF-DESIGN、已验收ETF／SQLite基线｜可见：按定稿展示当前池回算、净申赎、事件与持有人资料。11-12原验收及11-15成员模块验收保持；D1—D5最新增量和加载优化11-17用户验收通过；运行和当前进度见[status](status.md)，经过见[任务书](tasks/TASK-20261111-etf-flow-design-update.md)。
  - ETF-DESIGN：1．确定页面布局与展示内容｜父：ETF-FLOW｜直接前置：无｜可见：四只ETF示例、机构持仓及跨期变化、单只净流入与5/20/60日累计、上下双图；股东明细需求待定、暂缓；示例不授权真实扩池｜最新依据：[11-14定稿包](../design/versions/fund-flows-20261114.zip)；确认及当前状态见[status](status.md)，11-11历史定稿保留。
  - ETF-S1：2．确认首只ETF的数据来源｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-DESIGN｜等：已选来源A；来源覆盖和事件限制保留｜可见：来源、日期、单位和历史覆盖有据可查｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S2：3．保存数据并计算份额与净申赎｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S1｜等：原阻断已关闭；正式阈值尚未确认｜可见：可读取计算结果、版本和缺数说明｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S3：4．把服务结果接到大资金动向页面｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S2｜等：已完成页面接入；产品统一待你验收｜可见：摘要、图表、明细与证据可联动查看｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S4：5．补齐首只历史并核对真实页面｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S3｜等：历史失败和来源限制保留；后续取数另批｜可见：321日输入已核对，首次真实交付有据可查｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-MIGRATE：6．让已有功能在当前版本正常运行｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S4、MASTER-BASE｜等：已迁入并通过独审；代码尚未提交｜可见：当前版本能进入ETF页并切回总览｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-DISPLAY：7．补齐单只累计值和图上事件标记｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-MIGRATE｜等：展示修复已完成；随父目标一起验收｜可见：可查单只近5/20日累计及事件、折算依据｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-READY：8．准备只读页面供你检查｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-DISPLAY｜等：等你反馈；页面检查未覆盖真实折算实例｜可见：已审版本可查看，服务已保留供你验收｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-PARAMS：待安排：确认异常提示的正式参数｜阶段：搁置｜父：ETF-FLOW｜直接前置：ETF-S4｜等：等你决定参数及启用范围；本轮不执行｜可见：参数获确认后，按已定口径显示异常提示｜分支：未安排分支。[任务书][etf-original]
  - ETF-EXPAND：加入后续ETF观察对象｜父：ETF-FLOW｜直接前置：ETF-S4、ETF-DESIGN的本轮范围｜可见：新增对象补齐历史后参与观察；实施沿用[最新开发任务](tasks/TASK-20261111-etf-flow-design-update.md#2026-11-14-开发任务机构指标资金展示与etf接入)，不包含股东明细；本次对象及机构持仓增量见[ETF需求§1](tasks/ETF-Requirements-Draft-20261105.md#10-已确认的观察对象)，当前授权、问题及进度见[status](status.md)。[原阶段记录][etf-original]
- STOCK-QUERY：标的查询｜沿用DEFER-STOCK；[股票需求](PRD-V0.1.md#stock-query-requirements)对应[开发任务与验收范围](tasks/TASK-20261118-stock-query-development.md)｜前置：相应模块定稿、首批对象／期间及金融口径明确、来源满足准入和具体操作授权｜可交付：限定股票范围的搜索、自选、走势、经营分析、财务趋势、行业对比及估值参考，正式页面与数据可追溯。ETF、黄金、石油、美债等其他查询以后再做；原codex/multi-asset-query成果保全，不纳入本基线。既有[10年／30年美债本地存储与接入](tasks/TASK-20261115-treasury-yields-storage.md)保留为数据基础里程碑，前置七品种调研及已验收统一存储，不代表美债查询页获准实施。当前授权、进度及待定问题只见[status](status.md)，挂树不授权开工。
  - 美债日常更新与数据保护｜沿用STOCK-QUERY／DEFER-STOCK｜前置：上述本地接入及本人确认[一页实施计划](tasks/TASK-20261116-treasury-yields-daily-update.md)｜可交付：北京时间08:00本地更新、停机补更、月度FRED核对与60次额度、可恢复备份；不含详情页和其他品种。当前授权及进度只见[status](status.md)。

- STORAGE-BASELINE：分支：codex/etf-flow（未提交）｜挂G-DELIVERY→OVERVIEW-PERF，复用切片2.1／工2；前置规则、基准、盘点与方案保持｜阶段：用户验收通过｜交付依据：方案独审→备份→导入→56版本核对→恢复→代码独审→只读日常切换→9项旧读取退役已完成｜完成依据：独审通过；2026-11-10用户确认通过，本人确认加载时间符合预期｜本人限项追加P5/P6复查通过；本轮首页≤2.1秒、日增量≤90秒，原失败及后续目标保留；旧数据/备份保留、不加依赖、不扩功能、不恢复采集/定时。[任务书及报告](tasks/TASK-20261107-storage-read-baseline.md)；原表reczz28WIyuGvryK原技术收尾rev344已回读；本次验收rev345已回读，原记录/父依赖保持。

本轮看板整理（2026-11-10）：挂ETF-FLOW，前置为既有任务书与完成记录；阶段：待你验收，完成依据：文档与表格自检通过。原表66条记录、17列（默认8列）已回读，ETF原记录及10个子任务一致；依赖与历史结论检查见[核对记录](archive/task-board-etf-20261110/verification.md)。只交回检查，不启动产品开发。

[etf-current]: tasks/TASK-20261107-etf-flow-integration.md
[etf-original]: ../../TheWolf-archive/workspace-20261107-hQosix/pending-files/docs/tasks/TASK-20261105-etf-development.md
[etf-design]: ../../TheWolf-archive/workspace-20261107-hQosix/pending-files/docs/tasks/TASK-20261105-etf-prototype.md

本轮Git交付：2026-11-10：本人确认ETF验收通过，并授权ETF大资金动向、存储迁移和加载优化一起提交Git并合并master，暂不推送。沿用ETF-FLOW／工2及STORAGE-BASELINE、OVERVIEW-PERF／2.1；既有独审及前置保持，不新增功能、采集或定时权限。原任务记录本次验收与Git授权rev359已回读；只提交三项功能及必要文档，设计稿与看板整理的其他改动保留。
