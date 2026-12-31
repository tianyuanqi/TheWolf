"use strict";

// 页面、离线说明和验收表共用功能路径。关联测试只供查看，统一命令运行全部现行组。
const localPages = {
  overview: ["webOverview","GET /api/overview · PUT /api/overview/anchors · POST /api/overview/update"],
  "fund-flows": ["webFlows","GET /api/flows · POST /api/flows/update · POST /api/flows/reports"],
  "stock-query": ["webLookup","POST /api/catalog/update · GET /api/securities · /api/favorites · /api/recent · GET /api/stocks/{sid} · PUT /api/stocks/{sid}/anchors · GET /api/etfs/{sid} · POST /api/securities/{sid}/update · POST /api/etfs/{sid}/reports"],
  "data-console": ["webConsole","/api/inventory · /api/balances · /api/balances/calibrate · /api/settings · /api/updates/preview · GET/POST /api/updates · DELETE /api/updates/{job_id} · POST /api/updates/delete · /api/updates/{job_id}/details · /api/updates/{job_id}/cancel · /api/updates/{job_id}/retry"]
};

const featureList = [
  { id:"overview", name:"行情总览", art:"price-screen", hint:"看四指数、成交额分位和国家队动向", groups:{
      "行情":[
        {
          id:"index", name:"指数日 K", icon:"candle", indexDaily:true,
          guide:{focus:"close", title:"四指数共用麦蕊日线", lead:"每条指数取自身开高低收齐全的最新交易日。页头取四者中最晚的日期，滞后的卡片在代码旁标月日。迷你走势和区间涨跌随主图缩放。"},
          steps:[["db","本地依据","index_daily_price"],["filecheck","核对","分指数核对最新有效收盘日"],["candle","结果","按各自收盘日显示日涨跌和周期线"]],
          question:"今天的日线还没到，周月线怎么办？", answer:"周月线只算到该指数已发布的最后一天。历史缺日仍会中断连续窗口。日涨跌始终与紧邻的前一交易日比，缺前收时留空。",
          ref:["指数日 K · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/averages","overview/anchors","overview/turnover","overview/refresh"]
        },
        {
          id:"averages", name:"周期与均线", icon:"average",
          guide:{focus:"ma5", title:"周期线与八档均线", lead:"按交易日、周或月分组。价格默认 5/10/20/30/250 期，成交额和成交量默认 5/10 期。成交量柱和均线按原始单位显示为万手或万股。"},
          steps:[["db","本地依据","指数日线和三市日报"],["filecheck","核对","按交易日历分组"],["average","结果","逐项计算连续均线"]],
          question:"为什么有价格均线却没有量额均线？", answer:"量额分别累计，缺值或成交量单位变化只重算受影响的一项。可预读窗口前最多 250 个本地交易日，样本不足时对应选项禁用。",
          ref:["周期与均线 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/index","overview/turnover"]
        },
        {
          id:"anchors", name:"图上锚点", icon:"calendar",
          guide:{focus:"anchor-low", title:"起点与高点", lead:"单击锁定后设置锚点，也可直接选日期。周、月线锁定该周期末交易日，参考线落在包含锚点日的周期。"},
          steps:[["db","本地依据","user_prefs · overview_anchors"],["calendar","核对","查所选日和各指数自身最新收盘价"],["chart","结果","计算距起点与高点涨跌幅"]],
          question:"同步开关会覆盖已有日期吗？", answer:"单独切换不会改日期。默认同步，设置或清除只作用于所选槽位。关闭同步后只改当前指数。首次没有预填日期。",
          ref:["图上锚点 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/index","overview/percentile"]
        },
        {
          id:"turnover", name:"三市成交额", icon:"pie",
          guide:{focus:"market-total", title:"沪深北交易所日报", lead:"按同一交易日汇总 A 股成交额，各市原始单位分开核对。"},
          steps:[["db","本地依据","market_turnover"],["filecheck","核对","换算为元"],["pie","结果","按开市范围求和"]],
          question:"少一份日报怎么办？", answer:"副图截至页头指数日。应有日报未齐，当日及包含这一天的周月合计留空。北交所开市前只合计沪深。",
          ref:["三市成交额 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_sources.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/averages","overview/percentile","overview/refresh"]
        },
        {
          id:"percentile", name:"成交额分位", icon:"chart",
          guide:{focus:"market-rank", title:"全市场成交额历史分位", lead:"卡头标明区间内最近一个三市齐全的收盘日。近 1 年、近 3 年、自起点和自选均按日统计。指数先后到达、缩放和锁定不改变取样规则。"},
          steps:[["db","本地依据","market_turnover"],["calendar","核对","按窗口选取完整交易日"],["chart","结果","计算分位、均额、极值和倍数"]],
          question:"为什么没有 80% 和 20% 线？", answer:"两条线只在日 K 的全市场成交额副图且样本至少 5 天时绘制。未设起点或起点晚于最新完整日时，自起点查询回到近 1 年。",
          ref:["成交额分位 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/anchors","overview/turnover"]
        },
        {
          id:"national-team", name:"国家队动向", icon:"flow",
          guide:{focus:"home-day", title:"首页绑定观察池", lead:"右栏和同轴柱读取大资金动向中设为首页的观察池。右栏标出最近至少一只有效净申赎的交易日。须有可比份额差和同日人民币净值，仅场内价到账时保留此前的日期和读数。底部同轴柱在未发布日留空。"},
          steps:[["db","本地依据","etf_daily_fact"],["filecheck","核对","逐日核对成员有效性"],["flow","结果","当日小计和完整窗口累计"]],
          question:"为什么当日有金额，近 5 日却空着？", answer:"单日可显示有效成员小计。近 5/20 日和周月柱须逐日全员有效。成员超过 4 只时按当日绝对变动列前 4 只，其余合计。",
          ref:["国家队动向 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_web.py","web.test.mjs"],
          alsoCheck:["fund-flows/flow","fund-flows/member","overview/refresh"]
        },
        {
          id:"refresh", name:"按缺项更新", icon:"refresh",
          guide:{focus:"run-state", title:"总览一键更新", lead:"同一任务先补四指数和三市，再补首页绑定池的 ETF 行情、份额、净值与档案。不查目录、公告或 PDF，不续更其他缓存标的。"},
          steps:[["db","本地依据","jobs"],["filecheck","核对","确认更新范围"],["refresh","结果","页头看进度，点开查看分项"]],
          question:"一个来源连续断连会怎样？", answer:"达到暂停条件后跳过该来源本单余下请求，继续其他来源。手动重试按缺口续办。",
          ref:["按缺项更新 · 验收场景","Acceptance-Checklist.md#overview"],
          tests:["test_services_overview.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/index","overview/turnover","overview/national-team","data-console/runs","data-console/history"]
        }
      ]
  }},
  { id:"fund-flows", name:"大资金动向", art:"fund-screen", hint:"自定义观察池，核对资金和政策大事", groups:{
      "观察池":[
        {
          id:"flow", name:"净申赎估算", icon:"flow",
          guide:{focus:"pool-day", title:"观察池与首页绑定", lead:"在管理池子中从本地 ETF 目录选成员。首页跟随绑定池，本页按所选池回算净申赎、成交额与三市比重。下载与报告只更新当前池。"},
          steps:[["db","本地依据","flow_pools 与 flow_pool_members"],["filecheck","核对","逐日核对份额、净值和折算"],["flow","结果","有效小计、占比和放量倍数"]],
          question:"为什么有效成员少于池内只数？", answer:"缺相邻份额、净值或可靠折算依据时，成员金额为空。全部缺失时合计也留空。",
          ref:["净申赎估算 · 验收场景","Acceptance-Checklist.md#flow"],
          tests:["test_store_flows.py","test_services_flows.py","test_web.py","web.test.mjs"],
          alsoCheck:["overview/national-team","overview/refresh","fund-flows/member","fund-flows/events","stock-query/etf-shares"]
        },
        {
          id:"institution", name:"机构持仓", icon:"pie",
          guide:{focus:"pool-mean", title:"中报与年报", lead:"当前池单独加载报告。顶部显示已加载成员最新占比的等权均值与范围，成员栏按可比报告期展示机构份额变化。"},
          steps:[["db","本地依据","etf_report_fact"],["filecheck","核对","核对机构和联接范围"],["pie","结果","比较相邻半年"]],
          question:"联接基金需要再加一次吗？", answer:"已包含时只计一次。仅在报告数据支持单列归并时追加，口径不明保留原披露。",
          ref:["机构持仓 · 验收场景","Acceptance-Checklist.md#flow"],
          tests:["test_services_etf.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/etf-holders"]
        },
        {
          id:"member", name:"单只走势", icon:"lines",
          guide:{focus:"member-shares", title:"单只与观察池共用日值", lead:"按收盘日规模降序排列，未下载成员排末尾。选择成员对照份额与收盘价，锁定日期后展开 12 列核对表，或跳转单只详情。"},
          steps:[["db","本地依据","etf_daily_fact"],["filecheck","核对","定位成员和日期"],["lines","结果","查看日值与窗口"]],
          question:"切换日期会下载数据吗？", answer:"只读取本地历史。读数条和核对表跟随锁定日，顶部与成员栏仍按基准收盘日统计。",
          ref:["单只走势 · 验收场景","Acceptance-Checklist.md#flow"],
          tests:["test_services_etf.py","test_web.py","web.test.mjs"],
          alsoCheck:["fund-flows/flow","fund-flows/events","stock-query/etf-quotes","stock-query/etf-shares"]
        },
        {
          id:"events", name:"事件与折算", icon:"calendar",
          guide:{focus:"event-trading-date", title:"政策大事与份额折算", lead:"各池共用手工大事记。可按年月、类型、标星及图区间定位。休市日发布的记录保留原日期并在下个交易日标点，删除后 5 秒内可撤销。"},
          steps:[["db","本地依据","market_events 与 etf_daily_fact"],["filecheck","核对","发布日期与折算生效日分开"],["calendar","结果","图上标点与可比份额差"]],
          question:"份额翻倍就是净申购吗？", answer:"折算可能同时改变份额和净值。疑点未解决时保留原始差，净申赎金额留空。",
          ref:["事件与折算 · 验收场景","Acceptance-Checklist.md#flow"],
          tests:["test_services_etf.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["fund-flows/flow","fund-flows/member","stock-query/etf-shares","data-console/runs"]
        }
      ]
  }},
  { id:"stock-query", name:"标的查询", art:"lookup-screen", hint:"研究单只股票和 ETF", groups:{
      "个股":[
        {
          id:"market-cap", name:"个股市值", icon:"bars",
          guide:{focus:"stock-cap", title:"麦蕊日线、流通市值与换手率", lead:"按实际生效日匹配总股本与流通 A 股，计算总市值、流通市值与流通换手率。同日或晚公告显示事后确认。"},
          steps:[["db","本地依据","stock_capital"],["filecheck","核对","选取生效总股本与流通 A 股"],["bars","结果","计算市值、流通占比与换手率"]],
          question:"有收盘价为什么仍缺市值或换手率？", answer:"缺有效总股本、股数冲突或送转尚未反映时总市值留空；缺流通 A 股时流通市值与流通换手静默留空，不补零。",
          ref:["个股市值 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services_stock.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/valuation","stock-query/stock-chart","stock-query/search","data-console/preview"]
        },
        {
          id:"stock-chart", name:"走势概览", icon:"lines",
          guide:{focus:"stock-close", title:"沪深个股不复权走势与单股锚点", lead:"按市场、代码和交易日取日线，涨跌按来源前收计算。可查看 6 格高频指标、设置单股锚点、切换均线。锁日同步估值卡。「回到最新」保留缩放跨度并移至最新收盘日。切换预设或自选区间只解除图外锁日。"},
          steps:[["db","本地依据","stock_daily_price · user_prefs"],["filecheck","核对","核对停牌、缺口和单股锚点"],["lines","结果","显示 K 线、副图与阶段涨跌"]],
          question:"停牌日会补一条 K 线或中断 20 日统计吗？", answer:"仅定位到停牌日时显示标记，不造 K 线也不取零价；已核实停牌日跳过不算缺失，真实缺日会令对应 5/20/60 日与 20 日均指标留空。",
          ref:["走势概览 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_stock.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/market-cap","stock-query/valuation","stock-query/search","data-console/inventory","data-console/history"]
        },
        {
          id:"business", name:"经营分析", icon:"pie",
          guide:{focus:"business-income", title:"按报告期核对经营分项", lead:"同花顺 F10 提供产品、行业、地区三种拆分，东财按需补缺。旧版占比逐项对照原件，确认未转成百分数时仅在读取时换算。"},
          steps:[["db","本地依据","stock_supplement"],["filecheck","核对","核对维度和单位"],["pie","结果","按报告期展示"]],
          question:"能把三个维度加在一起吗？", answer:"各维度从不同角度描述同一业务。缺一项不影响已有分项或主行情。",
          ref:["经营分析 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_stock.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/download"]
        },
        {
          id:"peers", name:"行业对比", icon:"flow",
          guide:{focus:"peer-market_value", title:"同花顺三级行业", lead:"六项指标各自保留同行批次、原排名和行业中值。"},
          steps:[["db","本地依据","stock_supplement"],["filecheck","核对","核对成员及批次"],["flow","结果","展示同行指标"]],
          question:"同行市值为何与个股页不同？", answer:"同行使用来源批次和行情日，个股按本地行情与股本复算。两处缺值不能互补。",
          ref:["行业对比 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_stock.py","test_sources_supplements.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/valuation","stock-query/download"]
        },
        {
          id:"finance", name:"财务趋势", icon:"chart",
          guide:{focus:"finance-revenue", title:"四张财务表与披露索引", lead:"按报告期看八项指标。累计、单季与同比各有计算条件。"},
          steps:[["db","本地依据","stock_finance_fact"],["filecheck","核对","区分报告期与披露日"],["chart","结果","查看趋势与依据"]],
          question:"能用两期累计 ROE 相减吗？", answer:"不能。单季金额可按同年相邻累计差计算，比例与每股值需满足各自条件。",
          ref:["财务趋势 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services_stock.py","test_sources.py","test_sources_supplements.py","test_store.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/valuation","stock-query/download","data-console/inventory","data-console/quota"]
        },
        {
          id:"valuation", name:"估值参考", icon:"calc",
          guide:{focus:"stock-pe", title:"估值复盘与逐日股息率", lead:"估值按收盘时刻已公开报表复盘，同卡支持历史轨迹切换；股息率仅计已实施税前派现，按报告期槽位 15 个月滚动并折算送转摊薄。"},
          steps:[["db","本地依据","stock_finance_fact"],["filecheck","核对","筛选已公开报表与已实施分红"],["calc","结果","计算 PE/PB/PS 与逐日股息率"]],
          question:"分红预案或送转除权会影响股息率吗？", answer:"未实施预案仅在分红送转列表展示，绝不计入股息率；已实施送转除权后，历史派现按 1/(1+(送+转)/10) 折算以对齐除权后不复权收盘价。",
          ref:["估值参考 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_stock.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/market-cap","stock-query/finance","stock-query/peers"]
        }
      ],
      "ETF":[
        {
          id:"etf-quotes", name:"行情概览", icon:"candle",
          guide:{focus:"fund-close", title:"场内行情与净值", lead:"交易所价格、份额与麦蕊净值独立保存。管理人按需补缺。多币种净值只绘最新有效币种，其他币种处断线，读数和核对表保留每日原值。"},
          steps:[["db","本地依据","etf_daily_fact"],["filecheck","核对","对齐日期与币种"],["candle","结果","计算折溢价与规模"]],
          question:"净值迟到会影响行情吗？", answer:"已取得的收盘和份额可单独查看。折溢价要求同日同币种净值。缺日有来源失败时，核对表优先显示失败原因。切换区间时，落在图外的锁日自动解除。",
          ref:["行情概览 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services_etf.py","test_sources.py","test_sources_supplements.py","test_store.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/search","stock-query/etf-shares","stock-query/etf-return","fund-flows/member","data-console/history"]
        },
        {
          id:"etf-shares", name:"份额与申赎", icon:"flow",
          guide:{focus:"fund-flow", title:"相邻交易日份额", lead:"先查看原始份额差，再核对变动期间的折算依据和单位净值。"},
          steps:[["db","本地依据","etf_daily_fact"],["filecheck","核对","计算可比份额差"],["flow","结果","乘同日单位净值"]],
          question:"窗口里缺一天怎么办？", answer:"近 5、20、60 日只累计有效金额并显示有效天数。没有有效金额时留空。",
          ref:["份额与申赎 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_etf.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/etf-quotes","stock-query/etf-return","stock-query/download","fund-flows/flow","fund-flows/member","fund-flows/events","data-console/inventory","data-console/history","data-console/runs"]
        },
        {
          id:"etf-portfolio", name:"ETF 持仓", icon:"pie",
          guide:{focus:"fund-holding", title:"定期报告投资组合", lead:"在单只 ETF 页面单独加载报告，核对重仓、配置和行业分布。"},
          steps:[["db","本地依据","etf_report_fact"],["filecheck","核对","定位报告期与表格"],["pie","结果","按分母核对占比"]],
          question:"不同分母的占比能直接比较吗？", answer:"要对齐报告期和净资产口径，缺少换算依据时保留缺项。",
          ref:["ETF 持仓 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_etf.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/etf-holders","stock-query/download"]
        },
        {
          id:"etf-return", name:"跟踪表现", icon:"lines",
          guide:{focus:"fund-return", title:"多区间收益、累计曲线与回撤", lead:"单页展示近 3 月、近 6 月、近 1 年与全部区间累计收益曲线、动态水下回撤图及最大回撤。区间内相邻净值连续且币种一致时连乘。"},
          steps:[["db","本地依据","etf_daily_fact"],["filecheck","核对","核对净值、分红与折算事件"],["lines","结果","计算多区间累计收益与回撤"]],
          question:"有基金收益为何没有收益差？", answer:"缺同区间、同币种的基准输入时，基准和差值留空。首尾空值可裁去，中间缺日不能跨过。",
          ref:["跟踪表现 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services_etf.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/etf-quotes","stock-query/etf-shares"]
        },
        {
          id:"etf-holders", name:"持有人与公告", icon:"report",
          guide:{focus:"fund-institution", title:"持有人与公告", lead:"单独加载交易所公告及适用报告，保留公告时间与正式链接。"},
          steps:[["db","本地依据","etf_report_fact"],["filecheck","核对","核对期末与披露时间"],["report","结果","比较机构及个人份额"]],
          question:"为何找不到上一期变化？", answer:"须有可比的相邻中报或年报，且归并范围一致。缺失时只看本期。",
          ref:["持有人与公告 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_etf.py","test_web.py","web.test.mjs"],
          alsoCheck:["fund-flows/institution","fund-flows/events"]
        },
        {
          id:"etf-profile", name:"基金档案", icon:"book",
          guide:{focus:"fund-base-name", title:"麦蕊基金档案", lead:"档案按取得日保存，费率和跟踪标的保留来源文字。"},
          steps:[["db","本地依据","etf_report_fact"],["filecheck","核对","核对基金身份"],["book","结果","展示档案字段"]],
          question:"档案规模能补每日份额吗？", answer:"档案是取得时的快照，日终份额另从交易所核对。",
          ref:["基金档案 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_etf.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/search","stock-query/download","data-console/history"]
        }
      ],
      "共用":[
        {
          id:"search", name:"搜索与自选", icon:"search",
          guide:{focus:"stock-code", title:"沪深股票与 ETF 目录", lead:"主动更新两份目录。代码、名称或拼音搜索和收藏使用本地记录。"},
          steps:[["db","本地依据","user_prefs"],["filecheck","核对","按市场和代码定位"],["search","结果","保存自选与最近浏览"]],
          question:"取消自选会清理历史吗？", answer:"只更改自选记录，已存资料和观察池均保留。",
          ref:["搜索与自选 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/download","stock-query/etf-quotes","data-console/preview"]
        },
        {
          id:"download", name:"下载与更新", icon:"download",
          guide:{focus:"job-part", title:"一键下载与更新", lead:"个股默认取日线和股本，可选财务、经营、行业。ETF 报告另行加载。"},
          steps:[["db","本地依据","jobs"],["filecheck","核对","按标的规划缺口"],["download","结果","记录各项结果"]],
          question:"为什么会部分完成？", answer:"每项独立核验和保存。失败可看原因并重试。只有补充资料时，引导卡列明缺少的行情或日值，已保存的资料可直接在下方查看。",
          ref:["下载与更新 · 验收场景","Acceptance-Checklist.md#lookup"],
          tests:["test_services_review.py","test_services.py","test_sources.py","test_sources_supplements.py","test_web.py","web.test.mjs"],
          alsoCheck:["stock-query/search","data-console/preview","data-console/history","data-console/runs","data-console/quota"]
        }
      ]
  }},
  { id:"data-console", name:"数据控制台", art:"table-screen", hint:"查看本地缓存和更新进度", groups:{
      "资料管理":[
        {
          id:"preview", name:"更新预览", icon:"search",
          guide:{focus:"preview-cost", title:"批量与单只预览", lead:"先核对标的、日期、预计麦蕊次数及余额，确认时重查。"},
          steps:[["db","本地依据","jobs"],["filecheck","核对","估算缺段"],["search","结果","确认后才入队"]],
          question:"为什么需要重新预览？", answer:"标的或日期范围改变时要重新确认。只预览不扣额度。",
          ref:["更新预览 · 验收场景","Acceptance-Checklist.md#console"],
          tests:["test_services.py","test_web.py","web.test.mjs"],
          alsoCheck:["data-console/inventory","data-console/history","data-console/runs","data-console/quota","stock-query/download"]
        },
        {
          id:"inventory", name:"缓存清单", icon:"db",
          guide:{focus:"stock-cached", title:"缓存与缺口", lead:"按库存事实统计股票、ETF、仅有目录及待处理标的。"},
          steps:[["db","本地依据","stock_catalog / etf_catalog"],["filecheck","核对","核对实际覆盖"],["db","结果","按分项查看缺日"]],
          question:"只有目录算已缓存吗？", answer:"不计入行情缓存。已缓存的池成员没有目录名称时仍可按代码更新。",
          ref:["缓存清单 · 验收场景","Acceptance-Checklist.md#console"],
          tests:["test_services_review.py","test_services.py","test_store.py","test_web.py","web.test.mjs"],
          alsoCheck:["data-console/preview","data-console/history","stock-query/download"]
        },
        {
          id:"history", name:"历史补缺", icon:"history",
          guide:{focus:"history-years", title:"近期与历史范围", lead:"四页共用默认 3 年，可选 5 或 10 年。修改年限只写偏好。"},
          steps:[["db","本地依据","user_prefs"],["filecheck","核对","按年限核对交易日"],["history","结果","预览历史补缺"]],
          question:"日常更新为何没有补齐早期缺口？", answer:"近期更新接续已存末日，历史缺口另行预览。缩短年限不会清理已存资料。",
          ref:["历史补缺 · 验收场景","Acceptance-Checklist.md#console"],
          tests:["test_services.py","test_web.py","web.test.mjs"],
          alsoCheck:["data-console/preview","data-console/inventory","stock-query/stock-chart","stock-query/etf-shares"]
        },
        {
          id:"runs", name:"更新记录、取消与重试", icon:"refresh",
          guide:{focus:"run-retry", title:"任务检索、重试与安全删除", lead:"四页任务状态统一显示在页头原位胶囊。更新记录支持按股票/ETF 代码穿透搜索（含批量任务子项命中高亮）与状态筛选，支持单条两步删除、多选批量删除与按状态清理；删除仅移除日志，保留本地缓存、今日额度与增量查缺检查点，进行中任务不可删除。"},
          steps:[["db","本地依据","jobs"],["filecheck","核对","检索命中与状态保护"],["refresh","结果","重试续办或安全删日志"]],
          question:"删除更新记录会删本地缓存或重置额度吗？", answer:"不会。删除只移除已结束的更新日志，本地业务事实、今日已用额度及公告/股本/起点等增量检查点均完整保留，运行中任务受保护不可删除。",
          ref:["更新记录、取消与重试 · 验收场景","Acceptance-Checklist.md#console"],
          tests:["test_services_review.py","test_services.py","test_store_jobs.py","test_sources.py","test_web.py","web.test.mjs"],
          alsoCheck:["data-console/preview","data-console/quota","stock-query/download"]
        },
        {
          id:"quota", name:"麦蕊额度", icon:"calc",
          guide:{focus:"quota-remaining", title:"额度从零自动计数", lead:"按证书别名和北京日期累计，余额扣除实发、校准偏移和预扣。"},
          steps:[["db","本地依据","quota_usage"],["filecheck","核对","检查有效期与余额"],["calc","结果","按实际发送记账"]],
          question:"必须手动填用量吗？", answer:"无需填写。校准只调整当日偏移，不覆盖实发次数。预览和读取缓存不扣额。",
          ref:["麦蕊额度 · 验收场景","Acceptance-Checklist.md#console"],
          tests:["test_services.py","test_sources.py","test_store_jobs.py","test_web.py","web.test.mjs"],
          alsoCheck:["data-console/preview","data-console/runs","stock-query/finance"]
        }
      ]
  }},
];
