"use strict";

// 功能说明、全局结构和数据流转共用的清单。页面 id 对应 Workspace，功能 id 在页内唯一，改名保留 id。
// guide.focus 是默认指标。rows 各行为资料、来源 id、请求 id 列表和用途。接口与计算取自来源和指标清单。
// rules 引用标题、来源 id 及流程节点。rulesBySource 按所选来源替换标题和节点。
// process 按来源展开业务步骤，policies 指定需一并展示的规则。
// icon 是可选节点图标，省略时取第一步的图形。steps 依次为插图、环节名称、说明。ref 的路径从 docs/ 起算。
// tests 和 alsoCheck 供读者查阅测试与关联功能。命令行按代码模块独立选测。

// 对照《功能结构》的当前观察池。仅说明已有映射，估算示例不使用真实基金读数。
const poolShareRow = ["相邻日份额", "etf-shares", ["today", "prior"],
  "当前四只 ETF 均在沪市挂牌。按同一基金、同一份额类别读取相邻两个交易日的日终份额。"];
const poolNavRow = ["单位净值", "etf-nav", ["ht", "hx", "south"],
  "510300 对应华泰柏瑞，510050 对应华夏，510500 和 512100 对应南方。按归属日对齐人民币净值。"];

const featureList = [
  {
    "id": "overview", "name": "行情总览", "art": "price-screen", "hint": "看指数走势和市场成交额",
    "groups": {
      "行情": [
        {
          "id": "index", "name": "指数日 K", "icon": "candle", "indexDaily": true,
          "tests": ["test_sources.py", "test_overview_history.py", "test_index_close_update.py", "test_index_series_contract.py", "overview_price_text.test.cjs"],
          "alsoCheck": ["overview/averages", "overview/turnover", "overview/refresh", "fund-flows/member"],
          "steps": [
            ["exchange", "官方日行情", "沪深交易所，深市早期用国证"],
            ["check", "本地校验", "核对指数、交易日、四价和单位"],
            ["db", "四指数一起发布", "保留原始精度与历史版本"],
            ["price-screen", "指数走势", "按选定版本读取日 K"]
          ],
          "question": "有指数点位，为什么成交额可能还空着？",
          "answer": "四指数官方价格通过校验后可以先保存。深市早期成交量和成交额另行补取，缺少这些数据时仍可查看点位。",
          "ref": ["产品需求 §2", "PRD-V0.1.md#2-当前交付范围"],
          "activity": {
            "id": "activity", "name": "指数量额", "icon": "bars",
            "steps": [
              ["exchange", "指数日行情", "深市早期量额由东方财富补充"],
              ["check", "校验数值", "核对指数、日期及成交量额单位"],
              ["db", "绑定价格版本", "保留对应的量额与原始依据"],
              ["fund-screen", "指数副图", "切换成交量或成交额"]
            ],
            "question": "能用整个市场的成交额补指数副图吗？",
            "answer": "两者统计范围不同。副图只使用对应指数、交易日和价格版本的量额，缺项时保留空值。",
            "ref": ["系统架构 · 总览手动更新", "Architecture-V0.1.md#data-save-read-flow"]
          }
        },
        {
          "id": "averages", "name": "周期与均线", "icon": "average", "guide": true,
          "tests": ["test_index_calculations.py", "test_index_activity.py", "overview_selection.test.mjs"],
          "alsoCheck": ["overview/index"],
          "steps": [
            ["db", "本地指数日线", "固定价格版本与可见区间"],
            ["calendar", "选择周期", "按交易日、周或月分组"],
            ["calc", "本地服务计算", "按所选周期取收盘价算均线"],
            ["price-screen", "指数 K 线图", "叠加所选均线"]
          ],
          "question": "切到月 K 后为什么有的均线消失了？",
          "answer": "月 K 的均线按月计数。某条均线需要的月份超过可用历史时，这条线对应的读数留空。",
          "ref": ["产品需求 §2–3", "PRD-V0.1.md#2-当前交付范围"]
        },
        {
          "id": "turnover", "name": "三市成交额", "icon": "pie", "guide": true,
          "tests": ["test_sources_supplements.py", "test_three_market.py", "test_market_activity.py", "test_two_market.py"],
          "alsoCheck": ["overview/refresh", "fund-flows/member"],
          "steps": [
            ["exchange", "沪深北交易所", "分别取得各市场的日报"],
            ["check", "核实 A 股分项", "按交易日检查市场范围与单位"],
            ["db", "保存核实进度", "保留各市场已核实的日期"],
            ["fund-screen", "全市场成交额", "汇总当日应覆盖的市场"]
          ],
          "question": "某个市场的日报迟到怎么办？",
          "answer": "保留已核实的分项。应有的分项缺失时不报完整合计，也不把缺项算成零。北交所开市前只合计沪深。",
          "ref": ["数据模型 §7.1", "Data-Model-V0.1.md#market-data"]
        },
        {
          "id": "refresh", "name": "按缺项更新", "icon": "refresh", "guide": true,
          "tests": ["test_overview_manual.py", "test_overview_pending.py", "test_overview_history.py", "periodic_effect.test.mjs"],
          "alsoCheck": ["overview/index", "overview/turnover", "data-console/history"],
          "steps": [
            ["calendar", "确定目标窗口", "点击时的最近收盘日和配置年限"],
            ["db", "检查本地覆盖", "按已发布日值与可复用原件查缺"],
            ["check", "按缺口取数", "分别核对指数价格、量额和日报"],
            ["table-screen", "更新进度", "保存成功的资料并重读本地"]
          ],
          "question": "刷新页面会再发一次更新吗？",
          "answer": "刷新只查询原任务。首次加载页面代码失败时，重新加载、切页返回或恢复联网都不会重发更新。普通查询和展示的热更新会等任务结束，保留原单进度。金融计算、下载、清洗和写库沿用启动时的代码。若后端停止，重启后需重新发起更新，已核实的资料可以复用。配置年限决定取数范围，实际覆盖还取决于来源。",
          "ref": ["产品需求 §2", "PRD-V0.1.md#2-当前交付范围"]
        }
      ]
    }
  },
  {
    "id": "fund-flows", "name": "大资金动向", "art": "fund-screen", "hint": "观察 ETF 份额与机构持仓",
    "groups": {
      "观察池": [
        {
          "id": "flow", "name": "净申赎估算", "icon": "flow",
          "tests": ["test_sources_supplements.py", "test_etf_flow_calculation.py", "test_etf_flow_context.py", "test_etf_shared.py", "etf_display.test.mjs"],
          "alsoCheck": ["fund-flows/member", "fund-flows/events", "stock-query/etf-shares"],
          "guide": {
            "focus": "pool-day",
            "lead": "只有档案、公告或上市前净值时，观察池保留原发布。覆盖期内，上市日及以后有可见的有效份额、净值或收盘时，单只详情和观察池都只用该基金的单只日值，旧池份额不能补缺或覆盖新值。名单按交易所和代码固定，不依赖当前目录或自选。先把可比份额增减乘以同日单位净值，再加总当天符合条件的成员。净申赎估算无法区分机构和个人。",
            "rows": [
              poolShareRow,
              poolNavRow,
              ["折算依据", "pool-events", ["change", "verify"], "用已核实的倍率和尾差换算前日份额，排除拆分本身的影响。"],
              ["单只金额", "pool-member", ["day"], "当日份额减去可比前日份额，再按当日单位净值计价。"],
              ["观察池合计", "pool-flow", ["day", "history", "rules"], "锁定当前名单和日值版本后回算。部分小计不能当作完整累计。"]
            ],
            "rules": ["哪些成员计入合计", "pool-flow", "admit", "read", "rules"]
          },
          "steps": [
            ["db", "共用 ETF 日值", "按市场和代码读取相邻份额、同日净值"],
            ["check", "核对可比份额", "复用已确认区间，缺口查本地公告"],
            ["calc", "估算申赎金额", "份额变化按同日单位净值计价"],
            ["fund-screen", "净申赎趋势", "按当前观察池回算日值与累计"]
          ],
          "question": "有当天的份额和净值，为什么仍可能不计入合计？",
          "answer": "观察池还要核对前一交易日的份额、折算依据和此前 60 个交易日的基线。缺项不能当成零，也不能把单只页暂按比例 1 的估算当成已核实。净申赎金额无法区分机构和个人。",
          "ref": ["ETF 需求 §3", "tasks/ETF-Requirements-Draft-20261105.md#3-计算口径"]
        },
        {
          "id": "institution", "name": "机构持仓", "icon": "pie",
          "tests": ["test_sources_supplements.py", "test_etf_institutions.py", "test_etf_holders.py"],
          "alsoCheck": ["stock-query/etf-holders"],
          "guide": {
            "focus": "pool-institution",
            "lead": "圆环看期末机构持有的比例，变化栏看机构份额的增减。两期占比相减用百分点，按份额计算的增长率用百分比。",
            "rows": [
              ["机构汇总", "pool-holders", ["summary", "proof"], "观察池只用已核实的固定报告原件。按观察日选已公开的中报或年报，查机构份额和同范围总份额。"],
              ["联接基金", "etf-holders", ["now", "old"], "对照单只 ETF 的报告示例核对脚注。只有明确单列且未计入机构合计时才加一次。"],
              ["前十大持有人", "pool-holders", ["detail"], "按持有人身份和分类证据读明细，不用十大合计推算全部机构。"]
            ],
            "rules": ["报告版本与跨期比较", "pool-holders", "request", "check"]
          },
          "steps": [
            ["report", "基金定期报告", "中报和年报的持有人结构"],
            ["db", "保存报告版本", "区分报告期末和实际公开日"],
            ["calc", "计算机构占比", "用同口径的机构份额和总份额"],
            ["donut-screen", "观察池成员", "期末占比和较上期份额变化"]
          ],
          "question": "为什么不用前十大持有人推算？",
          "answer": "机构占比取报告里全部机构投资者的汇总。前十大名单无法覆盖全部机构，报告里的份额也只对应报告期末。",
          "ref": ["ETF 需求 §2.3", "tasks/ETF-Requirements-Draft-20261105.md#23-持有人报告圆环与股东明细"]
        },
        {
          "id": "member", "name": "单只走势", "icon": "lines",
          "tests": ["test_etf_shared.py", "test_etf_flow_view.py", "test_etf_flow_revision.py"],
          "alsoCheck": ["fund-flows/flow", "fund-flows/events", "stock-query/etf-quotes", "stock-query/etf-shares"],
          "guide": {
            "focus": "member-day",
            "lead": "按所选成员和观察日对齐份额、净值与场内行情。走势可看 20、60、120 或 260 个交易日，区间净流入另按 5、20、60 日累计。",
            "rows": [
              poolShareRow,
              poolNavRow,
              ["场内成交", "etf-quotes", ["sh"], "收盘价和成交额用上交所行情。成交占比的分母是日终份额 × 净值。"],
              ["成员与区间", "pool-member", ["day", "adjust", "series"], "按本地同一版本读取。缺日不拿历史批次的旧行情填空。"],
              ["市场背景", "pool-context", ["index", "market"], "发布时固定跟踪指数和市场成交额版本。背景缺失不影响净申赎。"]
            ],
            "rules": ["怎样判断一段走势是否完整", "pool-member", "check", "read"],
            "rulesBySource": {
              "pool-batch": ["旧批次如何核对", "check", "save", "read"],
              "pool-context": ["指数与市场数据怎样比较", "request", "calculate", "save"]
            }
          },
          "steps": [
            ["table-screen", "选择观察池成员", "确定基金、观察日和区间"],
            ["db", "读取本地日值", "按市场与代码复用同源 ETF 资料"],
            ["check", "对齐交易日", "按日期匹配价格、份额和事件"],
            ["price-screen", "份额与收盘价", "对照份额增减或成交额"]
          ],
          "question": "走势中断能理解为份额没变吗？",
          "answer": "只有拿到可比的相邻份额，才能确定变化是否为零。缺记录的日期不能当成零变化。",
          "ref": ["ETF 需求 §6", "tasks/ETF-Requirements-Draft-20261105.md#6-页面与设计稿"]
        },
        {
          "id": "events", "name": "事件与折算", "icon": "calendar",
          "tests": ["test_sources_supplements.py", "test_etf_notice_replay.py", "test_etf_shared.py", "etf_markers.test.mjs"],
          "alsoCheck": ["fund-flows/flow", "fund-flows/member", "stock-query/etf-shares", "data-console/runs"],
          "guide": {
            "focus": "pool-adjusted",
            "process": "pool-events",
            "title": "怎样核实一笔份额折算",
            "lead": "按发生日画事件标记，按公开日判断当时能否看到。只有生效日、倍率和尾差都核实后，才调整前一交易日的份额。",
            "rows": [
              ["公告覆盖", "etf-review", ["sh", "sz", "empty", "split"], "复查本地公告分页、零条回执和折算结果原件。"],
              ["折算与标记", "pool-events", ["change", "event", "verify"], "分开记录发生、披露、取得和核验时间。"]
            ]
          },
          "steps": [
            ["report", "本地折算依据", "已确认的普通区间、公告回执与原件"],
            ["calendar", "区分事件日期", "发生日、公开日与折算生效日"],
            ["check", "核对公告与事件", "核对基金、披露日、标题及事件正文"],
            ["fund-screen", "图上事件标记", "查看折算依据和事件详情"]
          ],
          "question": "份额折算怎样影响净申赎？",
          "answer": "例如 1 份拆成 2 份，份额数翻倍本身没有带来申购。观察池复用 R11 已确认的普通区间，缺口用 R21h 完整公告回执逐条核对原件。明确查完且为零条的区间也有效。拆分计划尚无结果、比例冲突或份额与净值反向跳变待核时，普通日证明不能补上缺口。后来公开的证据只用于事后回算。",
          "ref": ["ETF 需求 §2.4", "tasks/ETF-Requirements-Draft-20261105.md#24-事件时间线"]
        }
      ]
    }
  },
  {
    "id": "stock-query", "name": "标的查询", "art": "lookup-screen", "hint": "研究单只股票和 ETF",
    "groups": {
      "个股": [
        {
          "id": "market-cap", "name": "个股市值", "icon": "bars",
          "tests": ["test_sources.py", "test_stock_share_capital.py", "test_stock_szse_closing_capital.py", "test_stock_structured_page.py"],
          "alsoCheck": ["stock-query/valuation", "stock-query/stock-chart", "stock-query/search", "data-console/preview"],
          "guide": {
            "focus": "stock-cap",
            "lead": "总市值 = 当天不复权收盘价 × 同一只股票当天的交易所总股数。先统一成股和元，最后换算为亿元。",
            "rows": [
              ["沪市", "sse-stock", ["price", "shares"], "总股数取 TOTAL_DOMESTIC_VOL（万股），乘 10,000 转为股。境外 H 股不计入。"],
              ["深市", "szse-stock", ["price", "shares"], "收盘取 ss，总股数取 now_zgb（亿股），乘 1 亿转为股。"],
              ["北市", "bse-stock", ["price", "shares"], "总股数取 xxzgb（股），核对 xxjsrq 与收盘日。旧代码须先核实证券身份。"]
            ],
            "rules": ["什么时候能显示市值", "szse-stock", "recent", "today"],
            "rulesBySource": {
              "sse-stock": ["沪市股本与行情日期", "capital", "save"],
              "bse-stock": ["北市股本与行情日期", "capital", "save"]
            }
          },
          "steps": [
            ["exchange", "所属交易所", "收盘行情与交易所总股数"],
            ["check", "核对股票与日期", "目标日有成交，股数与收盘同日"],
            ["calc", "先算当日市值", "不复权收盘价乘以总股数"],
            ["lookup-screen", "个股页头", "总市值按亿元展示"]
          ],
          "question": "为什么有收盘价却没有总市值？",
          "answer": "当天的收盘价和交易所总股数都核实后，就能算出总市值。更早的行情可以继续补。其他日期的股数不能代替当天的股数。",
          "ref": ["产品需求 §5.5 · 总市值", "PRD-V0.1.md#stock-query-a-price-cap"]
        },
        {
          "id": "stock-chart", "name": "走势概览", "icon": "lines",
          "tests": ["test_sources.py", "test_etf_stock_close_update.py", "test_stock_research.py", "test_szse_price_recovery.py"],
          "alsoCheck": ["stock-query/market-cap", "stock-query/valuation", "stock-query/search", "data-console/inventory", "data-console/history"],
          "guide": {
            "focus": "szse-stock-close",
            "years": "首次下载范围",
            "lead": "从本地不复权日线取开、高、低、收和量额，按所选周期合并。先显示已核实的最新收盘，整段历史核齐后再发布。",
            "rows": [
              ["沪市", "sse-stock", ["price", "series"], "首次按日期范围取日 K。更新按连续缺段从新到旧取，成交量单位为股。"],
              ["深市", "szse-stock", ["price", "archive", "series"], "先查股票栏的归档分界。现行表每段最多 5 个自然日，归档表按日，更新只补缺口。"],
              ["北市", "bse-stock", ["price", "series"], "首次截取允许的日期。更新先复用原件，仍缺时传最近一段缺日的首尾日期。即使返回整段，也只追加本次允许的缺日。"]
            ],
            "rules": ["深市归档和历史发布", "szse-stock", "archive", "published"],
            "rulesBySource": {
              "sse-stock": ["沪市取数和历史发布", "request", "check", "save"],
              "bse-stock": ["北市取数和历史发布", "request", "check", "save"]
            }
          },
          "steps": [
            ["exchange", "交易所日行情", "沪深北按所属市场取数"],
            ["check", "核对日线", "证券、交易日、价格和量额"],
            ["db", "先保存目标日", "当前页先读分段，回看用发布版"],
            ["price-screen", "未复权走势", "日、周、月 K 线与均线"]
          ],
          "question": "缺了上个月的一天，会影响今天的报价吗？",
          "answer": "新一单只拿到中间几天的历史行情时，个股和自选仍显示最近核实的收盘及其日期。补到的行情留给续传。历史回看只读发布版。缺日会打断前收变动和均线。含缺日的周、月暂不汇总，整段历史核齐后再发布。",
          "ref": ["产品需求 §5.2 · 个股行情", "PRD-V0.1.md#stock-query-price-update"]
        },
        {
          "id": "business", "name": "经营分析", "icon": "pie",
          "tests": ["test_sources_supplements.py", "test_stock_business_f10.py", "test_stock_structured_page.py"],
          "alsoCheck": ["stock-query/download"],
          "guide": {
            "focus": "business-income",
            "lead": "按公司、报告期和产品、行业或地区查收入构成。金额用报表单位换算，占比取来源原值。",
            "rows": [
              ["主要来源", "business", ["ths"], "同花顺 F10 按期取一级收入分项，分别保存金额和占比。"],
              ["缺少维度", "business", ["em"], "已配置时复用东方财富的多期返回，只补缺少的维度，同一维度不拼接两家分项。"]
            ],
            "rules": ["不同报告期怎样取值", "business", "check", "save", "read"]
          },
          "steps": [
            ["report", "同花顺 F10", "收入分项、金额与占比"],
            ["check", "核对归属", "核实公司和报告期"],
            ["db", "保存原值", "保留来源与响应版本"],
            ["donut-screen", "经营分析", "按产品、行业或地区查看"]
          ],
          "question": "每次打开个股都会重新下载经营分项吗？",
          "answer": "普通浏览读取本地资料。首次下载、主动更新或重试相关资料时才请求经营分项，已有分项可以独立展示。",
          "ref": ["产品需求 §5.4", "PRD-V0.1.md#stock-query-business-requirements"]
        },
        {
          "id": "peers", "name": "行业对比", "icon": "flow",
          "tests": ["test_sources_supplements.py", "test_stock_research.py", "test_stock_structured_page.py", "test_stock_on_demand.py"],
          "alsoCheck": ["stock-query/valuation", "stock-query/download"],
          "guide": {
            "focus": "peer-market_value",
            "lead": "用同花顺 F10 的三级行业名单和六张指标表做对比。行情看同一交易日，财务看同一报告期。名次和中位数也取对应批次的原值。",
            "rows": [
              ["同行范围", "peers", ["members", "job"], "核对本股、三级行业和成员。同行业可以复用已核实的完整批次。"],
              ["行情指标", "peers", ["market_value", "change_rate_5_days", "pe_ttm"], "保留来源的行情日期和数值。这里的市值与个股页头的本地计算分开。"],
              ["财务指标", "peers", ["operating_income_total", "parent_holder_net_profit", "index_weighted_avg_roe"], "保留财务表的原报告期、单位和范围，不与其他期的同行拼表。"]
            ],
            "rules": ["有一张表没取全怎么办", "peers", "check", "save"]
          },
          "steps": [
            ["report", "同花顺 F10", "三级行业、成员与六项指标"],
            ["check", "核对同行范围", "检查本股、成员和数据日期"],
            ["db", "按行业保存", "行情与财务各自保留完整批次"],
            ["table-screen", "行业对比", "查看原值、名次和中位数"]
          ],
          "question": "同行表里的市值为什么和个股页头不一样？",
          "answer": "同行表保留 F10 的原值和行情日。页头按本地未复权收盘价和同日股数计算，两处使用的日期和依据可能不同。",
          "ref": ["产品需求 §5.6", "PRD-V0.1.md#stock-query-peer-requirements"]
        },
        {
          "id": "finance", "name": "财务趋势", "icon": "chart",
          "tests": ["test_sources.py", "test_sources_supplements.py", "test_store.py", "test_stock_finance_local.py", "test_stock_quarter_eps.py", "test_stock_exchange_reports.py", "test_stock_filing_extraction.py"],
          "alsoCheck": ["stock-query/valuation", "stock-query/download", "data-console/inventory", "data-console/quota"],
          "guide": {
            "focus": "finance-quarter",
            "lead": "先按报告期选当时可用的版本。累计金额可以相减得到单季值，同比对照上年同期。每股指标和收益率要分别核对分子、分母。",
            "rows": [
              ["麦蕊财务分表", "finance", ["income", "pershareindex", "cashflow", "balance"], "按公司、报表和期间查缺，保留报告原值与更正版本。"],
              ["股本和送转", "finance", ["capital", "dividends"], "用财务期间的股本及送转信息核对每股口径。北市不发分红请求。"],
              ["披露日期", "filings", ["sh", "sz", "bj"], "回看历史收盘，只选当时已公开的报告。没有核定披露日的值只供当前查看。"],
              ["单季度与同比", "finance", ["previous"], "从本地找同口径的前一期累计值和上年同期值，按所选指标计算。"]
            ],
            "rules": ["怎么选版本和比较期", "finance", "version", "derive"],
            "rulesBySource": {
              "filings": ["披露日与更正版本", "review", "save", "read"]
            }
          },
          "steps": [
            ["report", "麦蕊财务报表", "财务字段、报告期与披露日"],
            ["db", "本地分版保存", "公告按页核实，原值按报告分版"],
            ["calendar", "按观察时间选版", "区分当前视图与历史收盘"],
            ["fund-screen", "财务趋势", "各期指标、单季度与同比"]
          ],
          "question": "缺少披露日期会影响什么？",
          "answer": "缺少披露日期的值只用于当前视图。回看过去某个收盘日时，系统无法确认当时是否已经披露。",
          "ref": ["产品需求 §5.5 · 财务趋势", "PRD-V0.1.md#stock-query-finance-trend-source"]
        },
        {
          "id": "valuation", "name": "估值参考", "icon": "calc",
          "tests": ["test_stock_research.py", "test_stock_structured_page.py"],
          "alsoCheck": ["stock-query/market-cap", "stock-query/finance", "stock-query/peers"],
          "guide": {
            "focus": "stock-pe",
            "lead": "PE、PB、PS 共用同一天未舍入的总市值，各自除以对应的财务分母。切换指标可以查看各项输入和缺值原因。",
            "rows": [
              ["总市值", "szse-stock", ["price", "shares"], "示例用深市同日收盘和总股数。沪、深、北分别使用所属交易所的行情和股本。"],
              ["PE 和 PS", "finance", ["income", "previous"], "PE 取近四季归母净利润，PS 取近四季营业收入。核对四季期间和口径。"],
              ["PB", "finance", ["balance"], "取对应报告期末普通股净资产。净资产不大于零时不计算。"],
              ["可见版本", "filings", ["sh", "sz", "bj"], "根据披露时间选择当时能用的财务版本。单项分母缺失只影响这一项。"]
            ],
            "rules": ["财务版本和估值期间", "finance", "version", "read"]
          },
          "steps": [
            ["db", "当日市值与财报", "使用未舍入市值和对应报告版本"],
            ["calendar", "核对期间", "利润、收入取近四季，净资产取期末"],
            ["calc", "逐项检查分母", "归母净利润、普通股净资产、收入"],
            ["lookup-screen", "估值参考", "查看 PE、PB、PS 及其依据"]
          ],
          "question": "一项估值缺资料，会影响其他倍数吗？",
          "answer": "三项共用总市值，分别检查各自的财务分母。总市值可用时，单项分母缺失只影响依赖它的倍数。",
          "ref": ["产品需求 §5.5 · 估值期间", "PRD-V0.1.md#stock-query-valuation-periods"]
        }
      ],
      "ETF": [
        {
          "id": "etf-quotes", "name": "行情概览", "icon": "candle",
          "tests": ["test_sources.py", "test_sources_supplements.py", "test_store.py", "test_etf_price_change.py", "test_etf_query_view.py", "test_etf_manager_nav.py"],
          "alsoCheck": ["stock-query/search", "stock-query/etf-shares", "stock-query/etf-return", "fund-flows/member", "data-console/history"],
          "guide": {
            "focus": "fund-premium",
            "years": "新任务下载范围",
            "lead": "收盘来自交易所，净值按基金和归属日查找。计算折溢价时，两者必须是同一天、同一币种和可比单位。",
            "rows": [
              ["沪市场内价", "etf-quotes", ["sh"], "首次按全窗口请求，保存有效行，再倒序补连续缺口，每批最多 60 个交易日。后续只查缺口。"],
              ["深市场内价", "etf-quotes", ["sz", "archive"], "按月查缺，核对基金栏的归档分界。现行每组最多 5 个自然日，归档按日。单只与控制台均保留本版收盘对应的前收。更正收盘后旧前收失效。新原表再次确认同一前收且行情通过校验时，从该版可知日起使用。"],
              ["单位净值", "etf-nav", ["ht", "south", "hx", "js", "sz"], "按产品映射优先用管理人正式净值，其次查看深交所净值。"],
              ["净值补充", "etf-nav", ["shpcf", "szpcf"], "前两项均缺时，核实当时可见的申赎清单中前一净值日和对应数值。"],
              ["基金规模", "etf-shares", ["today", "sz", "scale"], "同日份额 × 单位净值得到估算规模。上交所披露的规模单列。"]
            ],
            "rules": ["净值日期和币种怎样对齐", "etf-nav", "check", "read"],
            "rulesBySource": {
              "etf-shares": ["规模的归属日与依据", "window", "save"]
            }
          },
          "steps": [
            ["exchange", "行情与基金资料", "交易所行情、份额与已核准的净值"],
            ["db", "分日保存", "区分数据归属日和可知日"],
            ["check", "对齐同日输入", "核对交易日、币种与份额单位"],
            ["price-screen", "价格与净值走势", "收盘价、折溢价与规模估算"]
          ],
          "question": "为什么已有收盘价，折溢价还没显示？",
          "answer": "同日净值可能稍后才公开。只有收盘价和净值日期、币种及单位可比时才能计算折溢价。",
          "ref": ["产品需求 §5.9", "PRD-V0.1.md#stock-query-etf-page"]
        },
        {
          "id": "etf-shares", "name": "份额与申赎", "icon": "flow",
          "tests": ["test_sources_supplements.py", "test_etf_query_share_flow.py", "test_etf_shared.py", "test_etf_query_download.py"],
          "alsoCheck": ["stock-query/etf-quotes", "stock-query/etf-return", "stock-query/download", "fund-flows/flow", "fund-flows/member", "fund-flows/events", "data-console/inventory", "data-console/history", "data-console/runs"],
          "guide": {
            "focus": "fund-flow",
            "lead": "先把前一交易日的份额换算到今天的口径，再用今天的份额减去它，乘以同日单位净值。正数表示估算净申购，负数表示估算净赎回。",
            "rows": [
              ["日终份额", "etf-shares", ["today", "prior", "sz"], "沪市逐只逐日取，深市按月内缺口分段分页。核对披露单位，旧池份额不算单只已下载。"],
              ["折算核验", "etf-review", ["sh", "sz", "empty", "split"], "先核对结果原件和生效日。反向跳变待核时保留原始差，金额留空，回执不算已核实。复查本地资料不会自动补取。"],
              ["申赎计价", "etf-nav", ["ht", "south", "hx", "js", "sz"], "取对应基金同日未舍入的每份净值，核对币种和份额类别。"],
              ["区间累计", "etf-shares", ["totals"], "按 5、20、60 个交易日汇总，标明有效天数和暂估日期。"]
            ],
            "rules": ["什么时候可以暂估或只列小计", "etf-shares", "check", "read"]
          },
          "steps": [
            ["db", "单只 ETF 日值", "取同一挂牌份额及净值"],
            ["check", "核对折算依据", "更新时一起检查份额、净值和公告覆盖"],
            ["calc", "估算单日金额", "可比份额差按同日净值计价"],
            ["fund-screen", "份额与申赎", "列示区间小计与有效天数"]
          ],
          "question": "为什么区间小计有时只包含部分日期？",
          "answer": "只汇总币种和份额范围一致、资料足够的日期。缺日不计入，真实零值计入。同步记录区分已核实和暂按比例 1 估算的日期。复查本地公告不会发起补取。",
          "ref": ["产品需求 §5.9 · 份额与申赎", "PRD-V0.1.md#stock-query-etf-share-flow"]
        },
        {
          "id": "etf-portfolio", "name": "ETF 持仓", "icon": "pie",
          "tests": ["test_sources_supplements.py", "test_etf_query_view.py", "test_etf_query_download.py"],
          "alsoCheck": ["stock-query/etf-holders", "stock-query/download"],
          "guide": {
            "focus": "fund-holding",
            "lead": "先看所选观察日能读到哪份报告，再核对报告期末的持仓。重仓股、资产配置和行业分布分别取表，保留原件页码。",
            "rows": [
              ["可见报告", "etf-review", ["sh", "sz"], "按交易所、基金和披露日查公告目录，核对定期报告的版本。"],
              ["股票明细", "etf-portfolio", ["positions"], "完整明细对平后按同一证券合并，用公允价值除以净资产。只有分组时保留原排名。"],
              ["资产和行业", "etf-portfolio", ["assets", "sector"], "资产金额按基金净资产算比例，行业按披露口径和占比展示。"]
            ],
            "rules": ["持仓不完整时怎么展示", "etf-portfolio", "check", "read"]
          },
          "steps": [
            ["report", "基金定期报告", "交易所披露的报告与持仓表"],
            ["db", "本地存档", "关联报告期、披露日和版本"],
            ["calendar", "按观察日选版", "只用当时已公开的报告"],
            ["table-screen", "投资组合", "重仓证券、行业和资产配置"]
          ],
          "question": "为什么持仓日期和行情日期不同？",
          "answer": "持仓对应报告期末，行情对应交易日。回看某日时，只使用截至那天已公开的报告。",
          "ref": ["产品需求 §5.8 · 定期报告", "PRD-V0.1.md#stock-query-etf-periodic-reports"]
        },
        {
          "id": "etf-return", "name": "跟踪表现", "icon": "lines",
          "tests": ["test_etf_query_view.py", "test_etf_manager_nav.py", "test_etf_query_events.py"],
          "alsoCheck": ["stock-query/etf-quotes", "stock-query/etf-shares"],
          "guide": {
            "focus": "fund-minus-base",
            "lead": "按 20、60、120 或 250 个交易日查看。基金收益率减去同一段时间、可比币种的基准收益率，得到收益差，单位为百分点。",
            "rows": [
              ["基准名称", "etf-profile", ["summary"], "从已披露的产品资料或定期报告确认基准和生效范围。不能凭基金名称猜指数。"],
              ["基准收益", "etf-return", ["benchmark"], "先读已存点位，只补确认缺失的日期。起止日点位决定同一窗口的基准收益。"],
              ["基金收益", "etf-return", ["nav"], "读取同币种总回报序列或逐日核对单位净值、分红再投资和折算。"],
              ["分红和折算", "etf-review", ["sh", "sz", "split"], "从公告核对除息、折算实施日和再投资条件。无法确认的日期留缺。"]
            ],
            "rules": ["收益路径与最大回撤", "etf-return", "check", "read"]
          },
          "steps": [
            ["db", "净值与基准资料", "含分红、折算和基金文件"],
            ["check", "核对可比区间", "检查期间、币种与约定基准"],
            ["calc", "本地计算", "分别计算基金与基准的收益"],
            ["fund-screen", "跟踪表现", "收益、收益差与最大回撤"]
          ],
          "question": "缺少基准时还能看基金收益吗？",
          "answer": "基金自身资料足够时仍可展示收益。基准收益与收益差需要可比的基准数据，最大回撤还需要完整的收益路径。",
          "ref": ["产品需求 §5.9 · 基金与基准", "PRD-V0.1.md#stock-query-etf-reinvested-return"]
        },
        {
          "id": "etf-holders", "name": "持有人与公告", "icon": "report",
          "tests": ["test_etf_query_events.py", "test_etf_query_view.py", "test_etf_holders.py"],
          "alsoCheck": ["fund-flows/institution", "fund-flows/events"],
          "guide": {
            "focus": "fund-institution",
            "lead": "按观察日找已经公开的中报和年报，比较同一份额类别。机构占比看本期，机构份额增长和占比变化各自对照上期。",
            "rows": [
              ["公告日期", "etf-review", ["sh", "sz"], "看交易所的实际披露日。报告期末只表示持有数量对应哪一天。"],
              ["本期结构", "etf-holders", ["now"], "核对机构、个人、联接基金和总份额。已计入机构栏的联接份额不再相加。"],
              ["上期对比", "etf-holders", ["old"], "只比较相同范围和单位。报告类型和日期随选择变化，示例用中报对上期年报。"]
            ],
            "rules": ["核对范围与缺失项", "etf-holders", "check", "read"],
            "rulesBySource": {
              "etf-review": ["核实公告日期与版本", "window", "request", "save"]
            }
          },
          "steps": [
            ["report", "持有人报告与公告", "基金中报、年报和披露材料"],
            ["calendar", "核对披露时间", "按观察日筛选可见的版本"],
            ["check", "匹配可比期", "区分机构与个人持有份额"],
            ["table-screen", "持有人与公告", "查看占比、期际变化及公告"]
          ],
          "question": "只有本期报告时能看到什么？",
          "answer": "可以查看本期已披露的持有人结构。与上期的变化需要口径可比的上一期报告。",
          "ref": ["产品需求 §5.9", "PRD-V0.1.md#stock-query-etf-page"]
        },
        {
          "id": "etf-profile", "name": "基金档案", "icon": "book",
          "tests": ["test_sources.py", "test_etf_query_catalog.py", "test_etf_history_sync.py", "test_etf_query_view.py"],
          "alsoCheck": ["stock-query/search", "stock-query/download", "data-console/history"],
          "guide": {
            "focus": "fund-management",
            "lead": "用交易所和交易代码确定基金身份，再按观察日逐项选取已公开且适用的档案。成立日、上市日和费率各有自己的依据。",
            "rows": [
              ["基金身份", "fund-list", ["sh", "sz"], "用沪、深场内 ETF 目录核对挂牌代码、名称和市场。"],
              ["成立与上市", "etf-profile", ["summary", "listing"], "成立日取合同生效日，上市日取当时可见的挂牌资料。"],
              ["费率与基准", "etf-profile", ["summary"], "查本基金产品资料的费用表、计价币种和比较基准，保留原文、页码及版本。"]
            ],
            "rules": ["档案版本怎样选", "etf-profile", "window", "save"]
          },
          "steps": [
            ["report", "ETF 目录与基金资料", "基金名称、挂牌市场与产品文件"],
            ["check", "核实产品身份", "区分交易代码和申赎代码"],
            ["db", "读取基金档案", "核对观察日适用的资料"],
            ["lookup-screen", "基金档案页签", "管理人、费率和适用的跟踪指数"]
          ],
          "question": "跟踪同一指数的 ETF 可以共用档案吗？",
          "answer": "每只基金按交易所和交易代码识别。成立日、管理人和费率等资料分别取自该基金的依据。",
          "ref": ["产品需求 §5.7", "PRD-V0.1.md#stock-query-etf-catalog"]
        }
      ],
      "共用": [
        {
          "id": "search", "name": "搜索与自选", "icon": "search",
          "tests": ["test_sources.py", "test_stock_lookup.py", "test_stock_catalog_daily.py", "test_stock_catalog_manual.py", "test_etf_query_catalog.py"],
          "alsoCheck": ["stock-query/download", "stock-query/etf-quotes", "data-console/preview"],
          "guide": {
            "focus": "all-symbols",
            "process": "watch",
            "title": "从搜索到加入自选",
            "lead": "搜索只查本地已发布的股票和 ETF 目录。收藏、最近浏览和列表行情分开记录。没有下载日线也可以加入自选。",
            "rows": [
              ["股票目录", "catalog", ["sh", "sz", "bj", "list"], "按市场和代码识别普通 A 股。搜索时按代码或名称匹配。"],
              ["ETF 目录", "fund-list", ["sh", "sz", "list"], "核对沪深场内 ETF 名单。只统计已发布的目录记录。"],
              ["自选和浏览", "watch", ["favorite", "visit", "quote"], "每组查 1 至 20 个不同标的的本地行情。缺价格只留空，不触发下载。"]
            ]
          },
          "steps": [
            ["db", "本地标的目录", "沪深北普通 A 股与沪深场内 ETF"],
            ["lookup-screen", "搜索与选择", "按代码或名称匹配证券身份"],
            ["table-screen", "自选与最近浏览", "按操作保留本机记录"],
            ["price-screen", "读取已有资料", "自选与详情共用已核实的收盘日"]
          ],
          "question": "把标的加入自选会自动下载行情吗？",
          "answer": "收藏只保存自选记录。已有资料从本地读取，首次获取详情需要单独发起下载。",
          "ref": ["产品需求 §5.3", "PRD-V0.1.md#stock-query-favorites-requirements"]
        },
        {
          "id": "download", "name": "下载与更新", "icon": "download",
          "tests": ["test_sources.py", "test_sources_supplements.py", "test_stock_download_status.py", "test_stock_on_demand.py", "test_etf_query_download.py", "operation_session.test.mjs"],
          "alsoCheck": ["stock-query/search", "data-console/preview", "data-console/history", "data-console/runs", "data-console/quota"],
          "guide": {
            "focus": "job-part",
            "process": "stock-job",
            "years": "首次下载范围",
            "title": "单只标的如何下载和续传",
            "lead": "先核对这只股票或 ETF 的身份、可取范围和本地缺项。个股优先取最近的收盘、股本与估值资料，ETF 按缺项分批取数。查询进度不会再提交一单。",
            "policies": ["盘后时段", "股本晚到", "基金中断"]
          },
          "steps": [
            ["lookup-screen", "选定一只标的", "确认本次下载或更新范围"],
            ["calendar", "确定资料期间", "结合交易日、上市日和披露时间"],
            ["check", "按来源核对", "股本日期落后时留待手动补缺"],
            ["db", "分项保存", "重新核对覆盖，明细列出缺项和原因"]
          ],
          "question": "某一类资料没下载成功，其他资料还能看吗？",
          "answer": "已通过校验的分项可以先看。个股优先核实最近的行情、股本和估值资料，再补较早缺日。展开「下载明细」可查缺日、报告期、缺少累计值或单季值的指标及原因。收入分项已保存的年报和半年报标为就绪。股本日期落后时，其他资料处理完就结束，稍后可手动更新。",
          "ref": ["产品需求 §5.2、§5.8", "PRD-V0.1.md#stock-query-requirements"]
        }
      ]
    }
  },
  {
    "id": "data-console", "name": "数据控制台", "art": "table-screen", "hint": "查看本地缓存和更新进度",
    "groups": {
      "资料管理": [
        {
          "id": "preview", "name": "更新预览", "icon": "search",
          "tests": ["test_data_console.py", "test_etf_stock_close_update.py"],
          "alsoCheck": ["data-console/inventory", "data-console/history", "data-console/runs", "data-console/quota", "stock-query/download"],
          "guide": {
            "focus": "preview-cost",
            "process": "preview",
            "title": "从勾选资料到确认范围",
            "lead": "预览只查本地。已移出挂牌目录的 ETF 保留缓存并标明跳过。按其余标的和所选资料找缺口，再逐只累加还需请求的麦蕊分表数。预览本身不消耗额度，实际次数还要看重试和复用。",
            "policies": ["范围", "重读", "版本"]
          },
          "steps": [
            ["db", "本机工作库", "读取缓存、任务和证书额度"],
            ["calendar", "检查缺项", "找出缺少的交易日和报告期"],
            ["calc", "按所选范围估算", "预计麦蕊请求次数"],
            ["table-screen", "更新预览", "列出标的、资料范围和证书"]
          ],
          "question": "只看预览会消耗额度吗？",
          "answer": "预览只查本地资料，不扣额度。实际发出的麦蕊请求才计数，失败和重试也算。清单筛选只影响查看，批量更新前请核对预览范围。",
          "ref": ["产品需求 §7.3", "PRD-V0.1.md#73-手动更新与任务记录"]
        },
        {
          "id": "inventory", "name": "缓存清单", "icon": "db",
          "tests": ["test_store.py", "test_data_console.py", "test_etf_stock_close_update.py", "test_etf_shared.py"],
          "alsoCheck": ["data-console/preview", "data-console/history", "stock-query/download"],
          "guide": {
            "focus": "material-count",
            "process": "inventory",
            "title": "本地缓存怎样盘点",
            "lead": "先区分已有缓存和仅有目录的标的，再按资料种类查覆盖日期与报告期。股票旧回执和未完成记录中的日期不能代替现行口径的发布行情或已存分段。同一类行情缺了多天仍算一个待补项，具体日期看明细。",
            "policies": ["读取间隔", "超时"]
          },
          "steps": [
            ["db", "本地资料", "区分仅有目录和已有缓存"],
            ["check", "盘点实际覆盖", "按资料种类检查日期与报告期"],
            ["calendar", "整理缺口", "排除未披露和不适用的项目"],
            ["table-screen", "缓存清单", "查看覆盖区间、缺日与缺期"]
          ],
          "question": "「待补 1 项」就只缺一天吗？",
          "answer": "待补项按资料种类计数。一类日行情缺了多个交易日，仍只算一项。旧格式仅保存日值时，清单显示已有区间内的缺口，完整窗口请看历史预览。",
          "ref": ["产品需求 §7.1", "PRD-V0.1.md#71-缓存清单与待补明细"]
        },
        {
          "id": "history", "name": "历史补缺", "icon": "history",
          "tests": ["test_etf_stock_close_update.py", "test_etf_history_sync.py", "test_data_console.py"],
          "alsoCheck": ["data-console/preview", "data-console/inventory", "stock-query/stock-chart", "stock-query/etf-shares"],
          "guide": {
            "focus": "history-all",
            "process": "history",
            "years": "补齐历史范围",
            "title": "日常补缺和补齐历史",
            "lead": "日常更新接着近期已存资料向后补。新股即使只保存了分段，也核对上市和停牌凭据。更早的缺口单列，选择「补齐历史」并确认预览后才处理。已有同口径原件可先重放，实补和复用分别统计。",
            "policies": ["范围", "发送", "失败"]
          },
          "steps": [
            ["calendar", "确定历史范围", "按配置年限和实际上市日查缺"],
            ["check", "确认更新预览", "单独选择补齐历史，核对缺日"],
            ["db", "分段保存", "复用同口径资料，保留核实进度"],
            ["table-screen", "更新记录", "查看实补日期与剩余缺项"]
          ],
          "question": "日常更新会把早期缺口一起补上吗？",
          "answer": "日常补缺从近期已存行情接续。更早的缺日单列，需要另外选择「补齐历史」并核对预览。",
          "ref": ["产品需求 §7.3 · 补缺范围", "PRD-V0.1.md#daily-price-fill"]
        },
        {
          "id": "runs", "name": "更新记录与重试", "icon": "refresh",
          "tests": ["test_store_jobs.py", "test_sources.py", "test_data_console.py", "test_stock_download_status.py", "operation_session.test.mjs"],
          "alsoCheck": ["data-console/preview", "data-console/quota", "stock-query/download"],
          "guide": {
            "focus": "run-processed",
            "process": "runs",
            "title": "如何确认进度和重试范围",
            "lead": "【方案 1 新底座（R3 接入）】明确失败保留原因，当天即可按原范围重试未完成项并跳过失败缓存。每项只按最后一次尝试计进度，全部完成后父任务转为成功。",
            "policies": ["轮询", "回执不明", "股本等待"]
          },
          "steps": [
            ["db", "原任务记录", "保留原请求号、范围和分项结果"],
            ["check", "核实未完成项", "排除已补齐的项目和已移出目录的 ETF"],
            ["calendar", "核对可重试范围", "保留原范围，按顺序选择有效且有余量的证书"],
            ["table-screen", "更新记录", "按标的查看进度、结果和用量"]
          ],
          "question": "网络中断后，是否需要再提交一次？",
          "answer": "先按原请求号查结果。发送或保存结果不明时要先核对，只有确认仍未完成且可以执行的项目才重试。",
          "ref": ["产品需求 §7.3", "PRD-V0.1.md#73-手动更新与任务记录"]
        },
        {
          "id": "quota", "name": "麦蕊额度", "icon": "calc",
          "tests": ["test_sources.py", "test_store_jobs.py", "test_data_console.py", "test_stock_finance_local.py"],
          "alsoCheck": ["data-console/preview", "data-console/runs", "stock-query/finance"],
          "guide": {
            "focus": "quota-remaining",
            "process": "quota",
            "title": "按证书自动统计每天的用量",
            "lead": "【方案 1 新底座（R3 接入）】按北京时间自然日从 0 开始计数，手动校准可选。发出失败和重发各计一次。预览和复用本地资料不扣额度。证书用尽或到期时自动换到下一张。",
            "policies": ["计量", "额度不足"]
          },
          "steps": [
            ["check", "识别本次证书", "只用别名、限额和有效期"],
            ["db", "按证书记账", "按北京时间自然日逐次登记"],
            ["calc", "估算剩余额度", "扣除本机用量、校准偏移和未发送预扣"],
            ["table-screen", "今日证书额度", "分别查看各张证书的用量"]
          ],
          "question": "为什么显示的是预计剩余？",
          "answer": "本机只掌握本项目的请求记录。同一张证书如果也供其他程序使用，服务商的实际余量可能更少。",
          "ref": ["产品需求 §7.2", "PRD-V0.1.md#72-麦蕊额度按证书查看"]
        }
      ]
    }
  }
];
