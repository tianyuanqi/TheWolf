# 目标—任务树

本文件为新master范围投影，完整历史树与同记录原表在本地保全。挂树不授权；新增任务沿用AGENTS，并同步原表同记录、回读核验。保留父任务和依赖，不因源码退役改写历史验收。

2026-11-11规则修订：沿用MASTER-BASE／1.1—1.3／工3，父G-DELIVERY；前置为现行规则及本人已确认的三处替换方案，步骤：修订→文档自检→原记录同步。AGENTS三处已完成且自检通过，无需单独验收；原表reczz28WKeLujVeJ写入被自动审批拒绝，理由为缺本次对外写入授权，当前待授权同步、未技术结项。原基线及其他任务结论保持；仅规则和必要记录，不扩展操作权限。[接续记录](tasks/TASK-20261106-master-baseline.md#2026-11-11-接续技术选择与授权说明修订)

2026-11-11新定稿正式开发：ETF-FLOW／工2，沿用reczz28VwbPFdeMp；前置ETF-DESIGN定稿及已验收ETF/SQLite基线。本人已认可技术标准并授权N1方案/独审→N2当前池按需回算→N3持有人服务→N4页面→N5独审及获准真实联调；N1方案独审通过，N2—N4实现及隔离验证完成，L3代码独审需要修改，追加一轮三项修改/定向隔离验证完成，待独立复查，真实联调另批；新版未技术结项/未验收。D-01—D-04已确认，旧验收/轮次保持，不新增切片；已按本人授权安全切至codex/etf-flow／9263586，无须快进，改动完整保留；未提交/合并/推送，后续Git及真实操作另批。见[任务书](tasks/TASK-20261111-etf-flow-design-update.md)；原表rev381为此前交回记录，本次追加授权待同步，旧验收及其他字段保留。

定稿前原型回算（2026-11-11）：ETF-DESIGN／工2，父ETF-FLOW；前置已确认回算需求及移除观察记录后的原型。步骤：固定当前观察池/取消模式切换→定向离线自检→原表同步；仅设计与必要记录，不改正式代码、不删已有数据。当次技术完成（自检通过），原表reczz28XtrZPVmt6 rev375已回读，最新阶段见下方ETF-DESIGN。[任务书](tasks/TASK-20261110-etf-holders-prototype.md#2026-11-11追加原型统一当前观察池回算)

定稿前原型精简（2026-11-11）：ETF-DESIGN／工2，父ETF-FLOW；前置现有原型和已确认历史回算需求。步骤：取消观察记录需求及.12原型→离线自检→原表同步；不改正式代码、不删已有数据，不连带修改原型回看模式。当次技术完成（自检通过），原表reczz28XtrZPVmt6 rev374已回读，原产品验收保持。[任务书](tasks/TASK-20261110-etf-holders-prototype.md#2026-11-11追加取消观察记录模块)

本轮需求调整（2026-11-11）：沿用ETF-FLOW／工2及原记录reczz28VwbPFdeMp，前置为原ETF需求和本人本次确认；步骤为需求修订→文档自检→原表同步。取消当时版本和每日信号永久快照，保留当前观察池历史回算及必要追溯依据；仅改需求与必要任务记录，不改代码/设计，不删除数据，不新增切片。阶段：技术完成（自检通过），无需单独验收；新需求尚未实施，原产品验收保持，原表同记录rev373已回读。[任务书](tasks/TASK-20261107-etf-flow-integration.md#历史回算需求调整2026-11-11仅文档)

2026-11-10接续：ETF-FLOW／工2、STORAGE-BASELINE及OVERVIEW-PERF／2.1已提交9263586并合并本地master；本人现明确授权推送origin/master并附交付说明。前置为已验收且独审通过的同一成果，其他改动保留；已推送9263586，远程与本地master一致；原表同记录推送结果rev361已回读。

- G-DELIVERY：已验收行情总览与前后端分离交付｜阶段：用户验收通过｜分支：master；优化在codex/etf-flow；原验收保持。
  - MASTER-BASE：分支：master；设计恢复及规则修订在codex/etf-flow｜保全历史和未验收改动 → 清理旧实现 → 回归 → 本地基线 → 一次限项代码独审；依赖 G-DELIVERY、BSE、DAILY-LIVE；11-08设计稿恢复与规则核对，沿用1.1—1.3／工3，前置归档保全保持；原阶段：技术完成；完成依据：自检通过，无需单独验收。42文件一致，规则无实质变化，9内容页离线明暗切换通过；原表reczz28WKeLujVeJ收尾rev342已回读。11-11规则修订正文自检通过，原表待授权同步，本次未技术结项。[任务书](tasks/TASK-20261106-master-baseline.md)；推送和删枝单独确认。
  - OVERVIEW-PERF：加载性能｜分支：codex/etf-flow（未提交）｜阶段：用户验收通过｜交付依据：原只读预览已关闭，其后随STORAGE-BASELINE完成只读日常交付｜完成依据：代码完成（L2独审通过）；2026-11-10用户确认通过，本人确认加载时间符合预期｜前置BSE与原独审轮次/失败记录保持，1秒为后续优化目标，未授权恢复采集/定时或Git写。[任务书](tasks/TASK-20261106-overview-load-performance.md)；原表reczz28WIyuGvryK本次验收rev345已回读，父依赖保持。
- ETF-FLOW：大资金动向：首只ETF页面交付与验收｜阶段：进行中（11-11新版）；旧版11-10验收保持｜父：无（02当前目标）｜直接前置：ETF-DESIGN定稿及已验收ETF/SQLite基线｜等：追加一轮三项修改及定向验证完成，待独立复查；真实联调操作另批｜可见：首只份额、净申赎、累计与依据｜分支：codex/etf-flow（未提交）。技术已完成、独审通过，原历史结论保留；复用工2。[任务书][etf-current]
  - ETF-DESIGN：1．确定页面布局与展示内容｜阶段：用户验收通过（11-11本次设计定稿）｜父：ETF-FLOW｜直接前置：无｜可见：四只ETF示例、当前池历史回算、份额与收盘价双轴图、股东明细｜定稿：.01、.06—.10、.13—.15；.11/.12作废｜[定稿包](../design/versions/fund-flows-20261111.zip) · [任务书](tasks/TASK-20261110-etf-holders-prototype.md#2026-11-11设计定稿)｜原表reczz28XtrZPVmt6 rev376已回读。
  - ETF-S1：2．确认首只ETF的数据来源｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-DESIGN｜等：已选来源A；来源覆盖和事件限制保留｜可见：来源、日期、单位和历史覆盖有据可查｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S2：3．保存数据并计算份额与净申赎｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S1｜等：原阻断已关闭；正式阈值尚未确认｜可见：可读取计算结果、版本和缺数说明｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S3：4．把服务结果接到大资金动向页面｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S2｜等：已完成页面接入；产品统一待你验收｜可见：摘要、图表、明细与证据可联动查看｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-S4：5．补齐首只历史并核对真实页面｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S3｜等：历史失败和来源限制保留；后续取数另批｜可见：321日输入已核对，首次真实交付有据可查｜分支：codex/etf-flow（未提交）。[任务书][etf-original]
  - ETF-MIGRATE：6．让已有功能在当前版本正常运行｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-S4、MASTER-BASE｜等：已迁入并通过独审；代码尚未提交｜可见：当前版本能进入ETF页并切回总览｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-DISPLAY：7．补齐单只累计值和图上事件标记｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-MIGRATE｜等：展示修复已完成；随父目标一起验收｜可见：可查单只近5/20日累计及事件、折算依据｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-READY：8．准备只读页面供你检查｜阶段：技术完成｜父：ETF-FLOW｜直接前置：ETF-DISPLAY｜等：等你反馈；页面检查未覆盖真实折算实例｜可见：已审版本可查看，服务已保留供你验收｜分支：codex/etf-flow（未提交）。[任务书][etf-current]
  - ETF-PARAMS：待安排：确认异常提示的正式参数｜阶段：搁置｜父：ETF-FLOW｜直接前置：ETF-S4｜等：等你决定参数及启用范围；本轮不执行｜可见：参数获确认后，按已定口径显示异常提示｜分支：未安排分支。[任务书][etf-original]
  - ETF-EXPAND：待安排：加入后续ETF观察对象｜阶段：搁置｜父：ETF-FLOW｜直接前置：ETF-S4｜等：等你确定名单、生效日及取数额度｜可见：新增对象经确认并补齐历史后参与观察｜分支：未安排分支。[任务书][etf-original]
- STOCK-QUERY：标的查询｜阶段：进行中；未验收，未纳入master｜分支：codex/multi-asset-query（未提交）；原表沿用DEFER-STOCK。

- STORAGE-BASELINE：分支：codex/etf-flow（未提交）｜挂G-DELIVERY→OVERVIEW-PERF，复用切片2.1／工2；前置规则、基准、盘点与方案保持｜阶段：用户验收通过｜交付依据：方案独审→备份→导入→56版本核对→恢复→代码独审→只读日常切换→9项旧读取退役已完成｜完成依据：独审通过；2026-11-10用户确认通过，本人确认加载时间符合预期｜本人限项追加P5/P6复查通过；本轮首页≤2.1秒、日增量≤90秒，原失败及后续目标保留；旧数据/备份保留、不加依赖、不扩功能、不恢复采集/定时。[任务书及报告](tasks/TASK-20261107-storage-read-baseline.md)；原表reczz28WIyuGvryK原技术收尾rev344已回读；本次验收rev345已回读，原记录/父依赖保持。

本轮看板整理（2026-11-10）：挂ETF-FLOW，前置为既有任务书与完成记录；阶段：待你验收，完成依据：文档与表格自检通过。原表66条记录、17列（默认8列）已回读，ETF原记录及10个子任务一致；依赖与历史结论检查见[核对记录](archive/task-board-etf-20261110/verification.md)。只交回检查，不启动产品开发。

[etf-current]: tasks/TASK-20261107-etf-flow-integration.md
[etf-original]: ../../TheWolf-archive/workspace-20261107-hQosix/pending-files/docs/tasks/TASK-20261105-etf-development.md
[etf-design]: ../../TheWolf-archive/workspace-20261107-hQosix/pending-files/docs/tasks/TASK-20261105-etf-prototype.md

本轮Git交付：2026-11-10：本人确认ETF验收通过，并授权ETF大资金动向、存储迁移和加载优化一起提交Git并合并master，暂不推送。沿用ETF-FLOW／工2及STORAGE-BASELINE、OVERVIEW-PERF／2.1；既有独审及前置保持，不新增功能、采集或定时权限。原任务记录本次验收与Git授权rev359已回读；只提交三项功能及必要文档，设计稿与看板整理的其他改动保留。
