"use strict";

// 全部为离线合成摘录。每个字段标出输入位置、单位和写入表，页面读数见 metrics.js。
const sourceList = [];
const indexRange = "默认 3 年，可选 5 或 10 年";
function example(id, name, request, response, note, links) {
  return {id, name, request, response, note, links};
}
function column(id, name, raw, value, unit, call, store, rule) {
  return {id, name, raw, value: String(value), unit, call, store, rule};
}
function record(id, name, table, locate, links) {
  return {id, name, table, locate, links};
}
function step(id, name, icon, body, links, branch) {
  return {id, name, icon, body, links, branch, hint:name};
}
function exception(id, name, body, links, icon = "error", tone = "amber") {
  return {...step(id, name, icon, body, links), tone};
}
function registerSource(data) {
  sourceList.push({related:[], date:"2026-12-14", ...data});
}

// 同一适配器的多次响应可用于一个读数。摘录按字段列示，避免把跨日输入伪装成单次响应。
function source(id, feature, title, exchange, refs, request, table, links, scope, rule, fields, related=[]) {
  const local = exchange === "本机服务";
  const rows = fields.map(([key,label,raw,value,unit,check]) =>
    column(key,label,raw,value,unit,"main","facts",check || rule));
  const excerpt = rows.map(f => f.raw + "　" + f.value + " " + f.unit).join("\n");
  const failure = local ? "查看本地记录与原因，重新读取。需要补数时须手动发起。" :
    "按分项记录失败或尚未发布，保留已核实结果。明确失败可手动重试，先重新检查缺口。";
  const evidence = local ? "按标的、日期或记录号核对本机记录。派生值回查对应输入。" :
    "核对来源、取得时间与 original_id，沿 original_object 查看留底。事实另保留所属日、披露时间和版本。";
  registerSource({id,feature,title,exchange,related,local,refs:{price:refs},code:refs || "本机",read:rule,
    evidence, note:"合成字段示例，可包含不同日期和分项。",
    calls:[example("main",title,request,excerpt,scope,links)],
    fields:rows, stores:[record("facts",title,table,rule,["storeSchema",...links])],
    policy:[["范围",scope],["口径",rule],["异常",failure]],
    flow:[step("request",local ? "读取本机" : "按需请求",local ? "db" : "send",scope,links,
      exception("retry","失败与重试",failure,local ? ["webClient"] : ["r3Retry","storeJobs"])),
      step("check","核对口径","filecheck",rule,links),
      step("read","读取与追溯","chart",evidence,local ? links : ["storeOriginal","storeHistory"])]});
}

const indices = [
  ["sse-dayk","上证指数","000001.SH","R1a / R2a",3200],
  ["szse-dayk","深证成指","399001.SZ","R1b / R1d / R2c",11200],
  ["chinext-dayk","创业板指","399006.SZ","R1b / R1d / R2c",2400],
  ["star-dayk","科创 50","000688.SH","R1a / R2a",1020]
];
for (const [id,name,sid,refs,c] of indices) {
  source(id,"overview/index",name+"日线","麦蕊",refs,"hsindex/history · "+sid,
    "index_daily_price",["sourceIndex","r6IndexDates","r6Timestamps","r3Chart"],"总览手动更新。按交易日缺段请求，科创 50 起点受基日限制。",
    "仅在该指数开高低收齐全时推进收盘日。价格与量额来自同一根日线。核对交易日、四价、手和元。早期深市隐含单位仍待独立核实。",
    [["open","开盘","o",c-4,"点"],["high","最高","h",c+8,"点"],["low","最低","l",c-12,"点"],
      ["close","收盘","c",c,"点"],["volume","成交量","v","580000","手"],["amount","成交额","a","812000000","元"],
      ["on","交易日","t",id==="star-dayk" ? "2026-12-11" : "2026-12-14","","本例有一条指数尚未发布最新日线。"],
      ...[1,2,3,4].map(n=>["prev"+n,"前 "+n+" 期","前 "+n+" 期 c",c-n*2,"点","同一标的连续有效周期的收盘点位。"]),
      ["priorAmount","前四期成交额之和","前四期 a 合计",3200000000,"元"],
      ["priorVolume","前四期成交量之和","前四期 v 合计",2220000,"手"]],
    ["overview/averages","overview/anchors","overview/refresh"]);
}
source("anchor-days","overview/anchors","指数锚点","本机服务","","PUT /api/overview/anchors",
  "user_prefs · index_daily_price",["r6Save","r6IndexDates","r6Anchors","webAnchors"],
  "只保存 overview_anchors 同步开关和各指数起点、高点日期。下例为已选日期的上证指数。",
  "读取和保存后都按各指数自身的最新有效收盘日计算。锚点只取所选日收盘，晚于该指数最新日、非正或缺失时保留日期，涨跌幅留空。",
  [["sync","同步到其他指数","sync","true",""],["low","起点日期","items[000001.SH].low","2026-10-09",""],
   ["high","高点日期","items[000001.SH].high","2026-12-01",""],
   ["lowClose","起点收盘","low_date → close",3000,"点"],["highClose","高点收盘","high_date → close",3400,"点"]],
  ["overview/percentile"]);
source("market-daily","overview/turnover","三市 A 股成交额","沪深北交易所","R3a–c",
  "上交所市场统计 · 深交所 1803 · 北交所股票日报","market_turnover",["sourceTurnover","r3Turnover","r4Pacing"],
  "按市场和缺日逐个请求。深交所同单计划超过 45 条时，发起间隔至少 1.2 秒，每满 40 条加等 8 秒。",
  "沪深亿元换算为元。2021-11-15 起计北市，应有分项缺失则当日合计留空。",
  [["sh","沪市 A 股","TRADE_AMT 或 TX_AMOUNT 合计","5200.25","亿元","按日期选择主板 A 与已开市的科创板。"],
   ["sz","深市 A 股","cjje 合计","6100.50","亿元","主板 A 加创业板 A，2021-04-06 前另计中小板一次。"],
   ["bj","北市 A 股","hqcjje","7310000000","元","仅股票日报 xxzrlx=2。"]],["overview/percentile","overview/refresh"]);

source("market-window","overview/percentile","完整日成交额样本","本机服务","","GET /api/overview",
  "market_turnover",["r3Turnover","r6Market","r6MarketBars","r6Percentile"],
  "合成例取连续五个完整交易日。副图截至最新指数日，无指数时取窗口内最近日报。右栏另取样本内最新完整日。",
  "分位起始日取所选起点和统一年限窗口起点中较晚的一天。缺报日剔出分位样本，但会中断均线和前 20 日比较。真实零值有效。窗口前的预读数据可补足比较基数。",
  [...[980000000000,1200000000000,1080000000000,1060000000000,1137385000000].map((v,i)=>
    ["d"+i,"第 "+(i+1)+" 日合计","turnover["+i+"].total_yuan",v,"元"]),
   ["prior20","前 20 日均额","严格早于所选末日的连续 20 个交易日均额",1100000000000,"元"],
   ["on","最近完整日","turnover_percentile.as_of","2026-12-11",""]],
  ["overview/turnover","overview/averages"]);

source("overview-run","overview/refresh","总览更新回执","本机服务","","POST /api/overview/update",
  "jobs",["webOverview","webTasks","webPill","r6Plan","r4Runner","r4Pacing","sourceSession"],
  "同一队列先补四指数和三市日报，再按首页绑定成员逐只补 ETF 行情、份额、净值和档案。排除目录、公告、PDF 及其他缓存标的。",
  "同来源连续三次断连、传输截断或 HTTP 429、503，暂停本单该来源，其余来源继续。重试只续缺项。",
  [["status","任务状态","status","partial",""],["done","已完成","completed",5,"项"],["total","计划","total",7,"项"]]);

source("catalog","stock-query/search","沪深股票目录","麦蕊","R19a–b","hslt/list","stock_catalog",
  ["sourceCatalog","r3Catalog"],"手动更新目录，股票一次取全表。北交所个股暂关。",
  "保留六位代码、市场、来源名称和批次。缺拼音时生成搜索缩写。",
  [["code","股票代码","dm","000012",""],["name","简称","mc","示例股份",""],["market","市场","jys","SZ",""]]);
source("fund-list","stock-query/search","沪深 ETF 目录","麦蕊","R20a–b","fd/list/etf","etf_catalog",
  ["sourceCatalog","r3Catalog"],"更新目录时单独请求 ETF 全表。","以市场和代码定位，名称按来源原文保存。",
  [["code","基金代码","dm","510300",""],["listed","上市日","ssrq","2012-05-28",""]]);
source("watch","stock-query/search","自选与最近浏览","本机服务","","GET /api/favorites · GET /api/recent",
  "user_prefs · stock_daily_price · etf_daily_fact",["r4Watch","webLookup"],
  "收藏和浏览只更新本机偏好。","按身份关联本地成交记录，显示其实际日期，未有行情则留空。",
  [["close","最近收盘","close","12.00","元"],["date","成交日期","traded_on","2026-12-14",""]]);
source("stock-job","stock-query/download","单只下载与更新","本机服务","","POST /api/securities/{sid}/update",
  "jobs",["webLookup","r3Plan","r4Runner"],
  "个股可选财务、经营分析和行业。ETF 统一更新日值及档案，加载报告为独立操作。",
  "202 表示已受理。按记录号查看最终状态及各分项，失败可重试。",
  [["id","记录号","job_id",12,""],["total","计划分项","total",4,"项"],["state","状态","status","queued",""]]);
source("mairui-stock","stock-query/stock-chart","沪深不复权行情","麦蕊","R4a–b","hsstock/history",
  "stock_daily_price",["sourcePrice","r3Chart","stockMetrics","webStock","webStockChart"],"日线以完整交易日为准，保留窗口内缺日，并预读 250 日支持均线与近 1 年水位。",
  "停牌 sf=1 不造 K 线，近 5/20/60 日与 20 日均额/换手跳过已核实停牌日、遇到真实缺日留空。涨跌额使用来源前收 pc，缺时取 preclose。",
  [["close","收盘","c","12.00","元/股"],["pc","前收","pc","11.80","元/股"],["open","开盘","o","11.90","元/股"],
   ["high","最高","h","12.50","元/股"],["low","最低","l","11.70","元/股"],["volume","成交量","v","30000","手"],
   ["amount","成交额","a","36000000","元"],["sf","停牌标记","sf",0,""]],["stock-query/market-cap","stock-query/valuation"]);
source("stock-anchors","stock-query/stock-chart","个股单股锚点","本机服务","","PUT /api/stocks/{sid}/anchors",
  "user_prefs · stock_daily_price",["stockAnchors","webStock","webStockChart"],
  "按证券身份独立保存起点与高点日期于 user_prefs['stock_anchors']，不跨股票同步。",
  "读取与保存均按该股自身最新有效日收盘计算距起点/高点涨跌幅；若锚点落在停牌日、缺日或晚于最新日则保留日期、涨跌幅留空。",
  [["low","起点日期","anchors.low_date","2026-10-09",""],["high","高点日期","anchors.high_date","2026-12-01",""],
   ["lowClose","起点收盘","anchors.low_close","10.00","元/股"],["highClose","高点收盘","anchors.high_close","13.50","元/股"]]);
source("capital","stock-query/market-cap","股本变动","麦蕊","R5b","hsstock/financial/capital",
  "stock_capital",["sourceCapital","r3Capital","r3Valuation","stockMetrics","stockTurnover"],
  "保留窗口前基准。只取生效日不晚于交易日的最近变动，按公告版本查证。",
  "总股本与流通 A 股单位均为股。披露日和生效日分开保存；缺流通 A 股时流通市值与流通换手留空。",
  [["shares","总股本","zgb","100000000","股"],["tradable","流通 A 股","ysltag","80000000","股"],
   ["effective","生效日","bdrq","2026-12-01",""],["published","披露日","plrq","2026-12-02",""]],["stock-query/valuation"]);
source("business","stock-query/business","经营分析","同花顺 / 东财 F10","R18a","同花顺经营分析 · 东财主营构成按需补缺",
  "stock_supplement",["sourceBusiness","stockSupplement"],"按报告期和产品、行业、地区分别读取。核对原件时沿用入库日期规则，20240630 与 2024-06-30 视为同一期。",
  "按字段标明的单位换算，同花顺 account 与东财 MBI_RATIO 原始占比均为小数，乘 100 转为百分数；抵销/抵消行不输出占比，不同维度不能相加。",
  [["sales","产品收入","MAIN_BUSINESS_INCOME","8600000","元"],["share","收入占比","MBI_RATIO","0.43",""]]);
const peerFields = [
  ["market_value","同行市值",1250000000,"元"],["change_rate_5_days","五日涨跌幅",2.1,"%"],
  ["pe_ttm","同行市盈率",17.5,"倍"],["operating_income_total","同行营业总收入",310000000,"元"],
  ["parent_holder_net_profit","同行归母净利润",84000000,"元"],["index_weighted_avg_roe","同行加权 ROE",8.3,"%"]
];
source("peers","stock-query/peers","三级行业对比","同花顺 F10","R18b","行业成员页 · 同行业六项指标",
  "stock_supplement",["sourceIndustry","sourcePeers","stockSupplement"],
  "按三级行业成员和指标分别取批次。行情和财务的日期含义不同。",
  "核对行业名称、指标版本、排名和中值，失败不以个股本地值补齐。",
  peerFields.map(([key,name,value,unit])=>[key,name,key,value,unit]));
const financialFields = [
  ["revenue","营业总收入","yyzsr",800000000,"元"],["parent","归母净利润","gsmgsyzzdjlr",80000000,"元"],
  ["adjusted","扣非归母净利润","jlrhfcjcx",72000000,"元"],["roe","加权 ROE","jqjzcsyl",8.2,"%"],
  ["cash_per_share","每股经营现金流","mgjyhdxjl",1.05,"元/股"],["eps","基本每股收益","jbmgsy",0.8,"元/股"]
];
source("finance","stock-query/finance","财务四表与分红","麦蕊","P4",
  "hsstock/financial/{income,pershareindex,cashflow,balance} · hscp/jnfh","stock_finance_fact",
  ["sourceFinance","sourceDividends","r3Finance","dividendSummary","r3Valuation"],
  "财务选项按报告期取数据，同时拉取近年分红。示例采用同一已公开年报，单季另取同年三季报。",
  "按指标保留单位和披露时点。仅有日期的财报在披露日收盘后可见；逐日股息率仅计已实施税前现金分红，按报告期槽位 15 个月滚动并对已实施送转做摊薄折算。",
  [...financialFields,["sales","营业收入","yysr",790000000,"元"],["cost","营业成本","yycb",480000000,"元"],
   ["profit","净利润","jlr",83000000,"元"],["equity","合并归母权益","gsmgdqsyhj",960000000,"元"],
   ["q3","三季度累计收入","前三季 yyzsr",580000000,"元"],["prior","上年收入","上年 yyzsr",700000000,"元"],
   ["send","每10股税前派现","send","3.60","元/10股","仅统计已实施派现，不含预案。"],
   ["bonus","每10股送转","give + change","2.0","股/10股","已实施送转在除权日及之后按 1/(1+(送+转)/10) 折算历史派现。"]],
  ["stock-query/valuation"]);
source("filings","stock-query/finance","财报披露索引","沪深交易所","R6c / R7c","交易所公告索引",
  "stock_finance_fact",["sourceNotices","r4Notices","r3Finance"],"财务资料补充正式披露链接，不扫描股票 PDF。",
  "只按对应报告期关联。公告索引失败不阻断已获取的财务趋势。",
  [["date","披露日期","published_at","2026-03-27",""]]);

source("etf-quotes","stock-query/etf-quotes","场内交易","沪深交易所","R21b / R9c–d",
  "上交所 yunhq 日 K · 深交所 1815 现行与归档","etf_daily_fact",["sourceEtfPrice","r3SzGroups","r3Boundary","r3Daily"],
  "沪市按区间，深市现行每段最多五个自然日，按实际返回的归档分界查缺。",
  "核对代码、日期和单位。下列为沪市日 K 节选，深市按表头单位换算，参考价缺失时不补造。",
  [["close","场内收盘","kline[][4]","1.270","元/份"],["volume","成交量","kline[][5]","500000","份"],
   ["amount","成交额","kline[][6]","630000","元"]],["fund-flows/member","overview/refresh"]);
source("etf-nav","stock-query/etf-quotes","单位与累计净值","麦蕊 / 管理人","R21c / R9b",
  "jj/lsjz · 华夏、华泰柏瑞、南方、嘉实按需补缺","etf_daily_fact",["sourceNav","sourceManagers","sourceManagerTables","r3Daily"],
  "按净值归属日优先取麦蕊，管理人只补缺项。单位净值仍缺时，各来源分别取覆盖该日的最新任务。失败原因按麦蕊优先去重展示，无失败且有来源返回未发布时才标为未发布。",
  "单位、累计两列独立选择，检查币种。未披露币种时计算默认人民币，原记录保留缺失。",
  [["unit","单位净值","dwjz","1.2500","元/份"],["cumulative","累计净值","ljjz","1.4800","元/份"],
   ["prior","前期净值","上个交易日 dwjz","1.2400","元/份"],["date","归属日","jzrq","2026-12-14",""]],
  ["stock-query/etf-shares","stock-query/etf-return","fund-flows/member","fund-flows/flow","overview/national-team","overview/refresh"]);
source("etf-shares","stock-query/etf-shares","日终份额","沪深交易所","R21b / R9a",
  "沪市 JJGM_SEARCH_L · 深市 scsj_fund_jjgm","etf_daily_fact",["sourceShares","r3Daily","r3Pool"],
  "沪市按日核对，深市按月分段翻页。示例取沪市相邻两个交易日。",
  "沪市 TOT_VOL 单位为万份，乘以一万。深市按列名换算。连续交易日才可比。",
  [["shares","当日份额","TOT_VOL","1012.50","万份"],["prev","前日份额","上个交易日 TOT_VOL","1000","万份"]],
  ["fund-flows/member","fund-flows/flow","fund-flows/events","overview/national-team","overview/refresh"]);
source("etf-review","fund-flows/events","折算公告","沪深交易所","R11 / R21h",
  "交易所公告目录及折算原文","etf_daily_fact · etf_report_fact",["sourceConversion","sourceNotices","r4Notices","etfRatio"],
  "加载报告时查公告并按需解析正文。区间内已核实的折算只应用一次。",
  "示例取无折算且无疑点的普通区间，倍率为 1。公告待核、反向跳变存疑或比例冲突时倍率留空。",
  [["ratio","区间倍率","rows[].ratio","1","倍"],["date","比较日","rows[].date","2026-12-14",""]],
  ["stock-query/etf-shares","stock-query/etf-return","fund-flows/flow"]);
source("etf-profile","stock-query/etf-profile","ETF 档案","麦蕊","R21a","jj/jjgk",
  "etf_report_fact",["sourceProfile","etfMaterials"],"按基金代码获取档案，逐字段保留来源原文。",
  "档案按取得日存为 profile。比较基准名称不等于可计算的基准行情。",
  [["base","比较基准","bjjz","示例指数收益率",""],["track","跟踪标的","gzbd","示例指数",""],
   ["fee","管理费率","glfv","0.50%",""],["custody","托管费率","tgfl","0.10%",""]],["overview/refresh"]);
source("etf-portfolio","stock-query/etf-portfolio","投资组合","沪深交易所","R21d–f",
  "公告索引 → 正式定期报告 PDF","etf_report_fact",["sourceReports","sourceEtfReports","etfMaterials"],
  "加载报告时核对基金代码、封面报告期和表格。按同一原件读取各期持仓。",
  "按报告期和明细区分持仓、资产配置、行业分布。用净资产换算时必须有同口径分母。",
  [["holding","重仓权重","positions.weight","6.52","%"],["rank","持仓序位","positions.rank","1","名"],
   ["stock","股票占净资产","assets.weight","91.20","%"],["sector","行业占比","industries.weight","22.65","%"]]);
source("etf-holders","stock-query/etf-holders","持有人与公告","沪深交易所","R21g–h / R10a",
  "交易所公告、半年报与年报","etf_report_fact",["sourceNotices","sourceReports","sourceEtfReports","etfInstitution"],
  "沪市公告每页 100 条，深市每页 50 条。深市回包条数不足时可二分日期再检索。",
  "对齐报告期和归并范围。联接已包含时不重复加，缺可比上期保留本期。",
  [["institution","机构占比","institution","65.00","%"],["personal","个人占比","personal","35.00","%"],
   ["shares","机构份额","institution_shares",6500000,"份"],["prior","上期机构份额","上期 institution_shares",6300000,"份"],
   ["period","报告期末","as_of_date","2026-06-30",""],["published","公告日","published_at","2026-08-28",""]],
  ["fund-flows/institution"]);
source("etf-return","stock-query/etf-return","区间表现","本机服务","R21c / R21h","GET /api/etfs/{sid}",
  "etf_daily_fact",["r3Performance","etfPerfRanges","etfSummary","r3Daily","webFund","webEtfSections"],
  "裁去首尾无净值的日期，按相邻交易日连续同币种净值输出近 3 月、6 月、1 年与全部区间累计曲线与水下回撤。示例区间为两个交易日。",
  "折算与分红按生效区间使用。当前详情未传入基准行情，基准和收益差留空。",
  [["dividend","本例无分红","dividend 或 0",0,"元/份"],["reason","基准缺项","performance.reason","缺同区间同币种基准",""]]);
source("pool-flow","fund-flows/flow","观察池汇总","本机服务","R9a–b / R11","GET /api/flows?pool_id=1",
  "etf_daily_fact",["r3Pool","r3Daily","flowTurnover","webFlows"],
  "按所选池的当前成员回算。缺省读取首页绑定池。以下合成例中三只有有效估算，一只缺净值。",
  "只加总选定日可比金额，缺值不算零。成员日值与单只查询共用。",
  [["a","有效成员一","510050.SH · flow_yuan",200000,"元"],["b","有效成员二","510300.SH · flow_yuan",156250,"元"],
   ["c","有效成员三","510500.SH · flow_yuan",-75000,"元"],["count","有效成员数","daily[].valid_flow",3,"只"]],
  ["overview/national-team"]);
source("pool-settings","fund-flows/flow","观察池与首页","本机服务","","POST /api/flow-pools · PATCH / DELETE /api/flow-pools/{pool_id} · PUT /api/flow-pools/{pool_id}/home",
  "flow_pools / flow_pool_members",["flowPools","webPoolManager","webApi"],
  "管理池子复用 GET /api/securities?kind=etf。价格、份额或净值任一已下载即标记为已缓存。规模取份额和单位净值同日齐备的最近一天。更新目录只向 POST /api/catalog/update 提交 ETF 类别，任务期间禁用按钮，失败原因在弹窗内显示。",
  "默认建立国家队核心宽基。保留至少一池和唯一首页。移出成员、删除池均保留事实和手记。",
  [["name","首页池名","name","国家队核心宽基",""],["member","成员标识","code + market","510300.SH",""]],["overview/national-team"]);
source("pool-volume","fund-flows/flow","池成交活跃度","本机服务","","GET /api/flows?pool_id=1 · POST /api/flows/update",
  "etf_daily_fact / market_turnover / index_daily_price",["r3Pool","flowTurnover","webFlowChart"],
  "更新只按当前池补日值。读取时预读 25 个交易日，三市成交额和四大指数仅使用本地记录。",
  "三市完整日才能算比重。两个倍数分别要求此前 20 个交易日连续有效且均值为正。",
  [["amount","池成交额","daily[].amount_yuan",12000000000,"元"],["market","全市场成交额","daily[].market_yuan",1500000000000,"元"],
   ["average","此前 20 日均额","此前池成交额均值",8000000000,"元"],["prior","此前 20 日均比重","此前池比重均值",0.5,"%"]]);
source("pool-reports","fund-flows/institution","机构统计","本机服务","","POST /api/flows/reports · GET /api/flows?pool_id=1",
  "etf_report_fact",["etfInstitution","r3Pool","webFlows"],
  "按当前池手动加载报告，汇总已载成员的最新占比。本例为两份合成报告。",
  "占比按成员等权平均，份额变化要求相邻可比报告。未加载成员不参与均值。",
  [["first","成员甲","institution.values.institution",65,"%"],["second","成员乙","institution.values.institution",75,"%"]]);
source("market-events","fund-flows/events","政策与新闻大事记","本机服务","","GET / POST /api/market-events · PATCH / DELETE /api/market-events/{event_id}",
  "market_events",["flowEvents","webEvents","webApi"],
  "全市场共用，按发布日期、记录号倒序。默认和「最新」定位到最近有记录的年份（years[0]），无记录时用基准收盘年或当年。可按年、类型与复盘标星筛选。",
  "保存原发布日期，服务按交易日历计算标点日期。删除后 5 秒内可重新写入原内容。",
  [["published","发布日期","event_date","2025-01-05",""],["on","对应交易日","trading_date","2025-01-06",""]]);
source("home-window","overview/national-team","首页观察池累计","本机服务","","GET /api/overview",
  "etf_daily_fact",["r3Daily","r3Pool","r6Team"],
  "首页读取 is_home = 1 的观察池。下例为五个交易日全员有效的一周，零金额算有效。",
  "至少一个成员有可比份额差与同日人民币净值时才推进日期。5/20 日累计截至该日。底部柱跟随指数，尾部未发布留空。周、月和 5/20 日须逐日全员有效。",
  [...[200000,-31250,0,75000,281250].map((v,i)=>["d"+i,"第 "+(i+1)+" 日净申赎","全员有效日小计",v,"元"]),
   ["on","最近有效净申赎日","national_team.as_of","2026-12-11",""]]);
source("pool-member","fund-flows/member","成员与单只窗口","本机服务","R9a–d","GET /api/flows · GET /api/etfs/{sid}",
  "etf_daily_fact",["r3Pool","r3Daily","etfTotals","webFlows"],
  "成员按池基准收盘日汇总，锁定日期可核对单日数值。单只详情按所读区间末日汇总。",
  "5、20、60 日按固定交易日窗口累计。零金额算有效，缺日不前移。本例 5 日里缺 1 日。",
  [["amount","五日有效小计","totals.5.amount_yuan",306250,"元"],["valid","有效日数","totals.5.valid_days",4,"日"],
   ["days","窗口日数","totals.5.target_days",5,"日"]],["stock-query/etf-shares"]);

// 控制台只说明项目自己的本地 API、盘点过程和实际记录。预览与发送严格分开。
const consoleGet = "GET /api/inventory";
const consoleScope = "POST /api/updates/preview";
const consoleRunRecord = record("run","更新记录","jobs","任务按 job_id 保存，每项保留原范围、原因和 retry_of。",["r3Retry","storeJobs"]);
const consoleUsage = record("usage","逐证书用量","quota_usage","按证书别名与北京时间自然日记账，校准偏移单列。",["r3Quota","storeQuota"]);
const consoleCache = record("stock","已缓存资料","stock_catalog · etf_catalog · 股票与 ETF 事实表","每类资料按实际入库日期去重。",["r3Inventory","storeSchema"]);
function consoleGuide(id,title,data) {
  registerSource({id,feature:"data-console/"+id,title,code:title,exchange:"本机服务",local:true,refs:{},
    read:"页面通过公共客户端读本地 API。",evidence:"盘点核对实际覆盖，任务按记录号、额度按证书别名与北京日期核对。",
    note:"使用合成数值，只摘录相关字段。",...data});
}
consoleGuide("inventory","缓存清单与本机占用",{
  see:["preview","history","runs","quota","catalog","fund-list"],
  calls:[example("assets","缓存清单",consoleGet,
    '{"stocks":{{stocks}},"etfs":{{funds}},"pending":{{pending}},"catalog_only":1,"size_bytes":{{bytes}},"items":[{"sid":"000001.SZ","can_update":true,"coverage":{"price":["2026-12-01","{{last}}"]},"gaps":[{"part":"price","dates":["2026-12-03","2026-12-11","2026-12-14"]}]}]}',
    "节选一只。can_update 决定操作按钮是否可用。观察池成员 无目录名称也可更新。",["webConsole","r3Inventory"])],
  fields:[
    column("last","已存末日","coverage.price[1]","2026-12-10","","assets","stock","最近入库时间另看 last_saved。"),
    column("stocks","已缓存股票","stocks",1,"只","assets","stock","股票按身份计数。"),
    column("funds","已缓存基金","etfs",1,"只","assets","stock","只计已有资料的基金。"),
    column("all","未筛选清单","items.length",3,"只","assets","stock","含一只仅有目录的标的。"),
    column("pending","待处理标的","pending",1,"只","assets","stock","有 gaps 即计一次。"),
    column("types","待补项目","gaps.length",1,"项","assets","stock","同一类缺三天只算一项。"),
    column("bytes","目录大小","size_bytes",24500000000,"字节","assets","stock","只统计独立目录普通文件。")
  ],stores:[consoleCache],
  policy:[["读取间隔","打开页面和操作后读取。"],["筛选","按简称、代码、类别和缺口筛选，统计数为全部标的。"]],
  flow:[step("request","本地盘点","db","查实际覆盖与尚未解决的失败。",["r3Inventory"],exception("retry","读取出错","保留原因，点击重试读取。",["webClient"])),
    step("check","展开缺口","search","查看缺少的交易日、到期财报和最近失败。",["webConsole","r3Due"])]
});
consoleGuide("preview","更新预览与预计请求",{
  see:["inventory","history","runs","quota"],
  calls:[example("plan","批量预览",consoleScope+'\n{}',
    '{"count":{{assets}},"targets":["000001.SZ","510300.SH"],"estimated_requests":{{estimate}},"balances":[{"remaining":5}]}',
    "股票日线、ETF 净值和档案各一次。交易所不扣麦蕊额度。",["webConsole","r3Batch"])],
  fields:[
    column("assets","涉及标的","count",2,"只","plan","stock","仅纳入有缓存且可更新的标的，包括目录未更新时的观察池成员。"),
    column("items","资料类别示例","按选择和标的类型展开",5,"项","plan","stock","股票行情与 ETF 净值、档案、价格、份额。"),
    column("estimate","预计麦蕊","estimated_requests",3,"次","plan","stock","按实际缺段估算。")
  ],stores:[consoleCache],
  policy:[["范围","单只或全部已缓存标的，个股财务可选。"],["重读","预览不发送、不扣额。"],["版本","确认时重算范围，日期或标的变化需重做预览。"]],
  flow:[step("request","本地估算","calc","仅计算缺口。",["r3Plan","webApi"],exception("retry","范围改变","重新预览。",["webConsole"])),
    step("confirm","确认更新","send","POST /api/updates 保存原范围。",["webClient","r3Batch"])]
});
consoleGuide("history","日常更新和历史补缺",{
  see:["inventory","preview","runs"],
  calls:[example("daily","统一年限","GET /api/settings",'{"years":{{years}}}',"PUT /api/settings 仅修改年限。",["webApi","webConsole"]),
    example("history","历史预览",consoleScope+'\n{"sid":"000001.SZ","history":true}',
      '{"count":1,"first":"2026-12-01","last":"2026-12-14"}',"示例按上市日裁剪历史起点。实际缺日见清单。",["r3Plan","r3Inventory"])],
  fields:[
    column("years","年限","years",3,"年","daily","prefs","可选 3、5、10 年。"),
    column("first","近期首个缺日","缺段起点","2026-12-11","","history","stock","接着已存末日。"),
    column("missing","近期缺日","日常查缺",2,"日","history","stock","本例为 11 日、14 日。"),
    column("full","全部缺日","gaps[].dates.length",3,"日","history","stock","其中 1 日属于更早的历史缺口。")
  ],stores:[consoleCache,record("prefs","统一年限","user_prefs","按 history_years 读取，未设置时为 3 年。",["storeSchema","webConsole"])],
  policy:[["范围","日常只续近期，历史补缺重查整个设置窗口。"],["发送","已齐部分跳过。"],["失败","成功分项可复用。"]],
  flow:[step("request","选历史范围","calendar","按年限和上市日查缺。",["r3Plan"],exception("retry","手动续补","按原范围重查。",["r3Retry"]))]
});
consoleGuide("runs","更新记录、取消与重试",{
  see:["preview","history","quota"],
  calls:[example("record","检索更新记录","GET /api/updates?q=000012&status=attention\nGET /api/updates/{job_id}\nGET /api/updates/{job_id}/details",
      '[{"job_id":12,"title":"批量日常更新 · 2 只标的","status":"partial","completed":{{done}},"total":{{count}},"sent_requests":{{used}},"matched_targets":["000012.SZ"],"reason":"来源连接或读取超时","retryable":{{retry}}}]',
      "支持按股票/ETF 代码、简称、拼音、任务号与状态检索，批量任务自动返回命中的标的列表并在展开时高亮定位。",["webTasks","webPill","webJobDialog","webConsole","webConsoleRecords","r6ConsoleRecords"]),
    example("cancel","取消单笔任务","POST /api/updates/12/cancel",'{"job_id":12,"status":"cancelled","reason":"用户手动取消","retryable":true}',"排队时立即取消。运行中先返回 cancelling，当前请求保存后才能重试。",["webTasks","webConsoleRecords","r4Cancel"]),
    example("retry","重试原范围","POST /api/updates/12/retry",'{"job_id":12,"status":"queued"}',"只续未完成项并绕过失败缓存。",["webClient","r3Retry"]),
    example("remove","安全删除日志","DELETE /api/updates/12\nPOST /api/updates/delete",'{"deleted_ids":[12],"skipped_active_ids":[]}',"仅删除已结束日志，保护进行中任务，保留缓存事实、额度账本与增量检查点。",["webConsoleRecords","webConsoleDialogs","r6ConsoleDelete"])],
  fields:[
    column("done","已完成","completed",2,"项","record","run","已补入或无新增。"),
    column("used","整单实发","sent_requests",3,"次","record","run","包括失败重试。"),
    column("count","分项总数","total",3,"项","record","run","按最后一次尝试。"),
    column("retry","允许重试","retryable","true","","record","run","原单保留失败原因。")
  ],stores:[consoleRunRecord],
  policy:[["轮询","受理后只读任务状态。读取失败时点“重读进度”，不会重发更新。"],
    ["检索","支持按股票/ETF 代码、简称、拼音、任务号与原因穿透检索批量任务子项。"],
    ["删除","仅删除已结束任务日志，进行中任务不可删除；不删本地业务事实与今日额度，并保留公告/股本/起点等增量检查点。"],
    ["完成","已补入或无新增时自动收起胶囊，底部轻提示约 3.5 秒后消失。"],
    ["提醒","尚未发布、仅因未发布而部分完成、已取消显示中性提醒。明确异常显示琥珀色。点开可查原因，关闭提醒保留记录。"],
    ["取消","只有点击取消才停止指定任务，保留进度、数据与实发次数。"],["回执不明","在更新记录查原单，不自动重发。"],
    ["重试","点击重试时绕过失败缓存。"],["退出","停止后不再发下一次请求。已完成的分项保留，未完成和排队任务重启后可手动重试。"]],
  flow:[step("request","提交入队","send","按范围顺序执行。",["webApi","r3Retry"],
    exception("retry","明确失败","保留原因和已成功的分项。",["webTasks","storeJobs"]))]
});
consoleGuide("quota","麦蕊证书与本机额度",{
  see:["preview","runs"],
  calls:[example("day","本机余额","GET /api/balances",
      '[{"alias":"示例甲","daily_limit":{{limit}},"used":{{used}},"adjustment":{{offset}},"reserved":0,"remaining":5},{"alias":"示例乙","daily_limit":{{limitB}},"used":{{usedB}},"remaining":80}]',
      "仅展示别名和账号等元数据。",["webConsole","r3Quota"]),
    example("adjust","可选校准",'POST /api/balances/calibrate\n{"alias":"示例甲","used":497}',
      '[{"alias":"示例甲","adjustment":2,"remaining":3}]',"校准不覆盖本机记录值。",["webApi","storeQuota"])],
  fields:[
    column("limit","上限","daily_limit",500,"次","day","usage","由清单提供。"),
    column("used","今日已用","used",495,"次","day","usage","本机实发次数。"),
    column("reserved","当前预扣","reserved",0,"次","day","usage","实际发送或释放预扣时减少。"),
    column("offset","校准偏移","adjustment",0,"次","day","usage","初始为零。"),
    column("limitB","备用证书上限","daily_limit",100,"次","day","usage","逐证书核对。"),
    column("usedB","备用证书已用","used",20,"次","day","usage","本机实发次数。")
  ],stores:[consoleUsage],
  policy:[["计量","新库从 0 起计。预览、读缓存和非麦蕊请求不扣额。"],["有效期","按北京日期判断。valid_before 减一天即 valid_until。两者冲突或 current 与所有文件名都不匹配时整份清单停用。"],["额度不足","按配置顺序切换，跳过已过期、未生效或余额不足的证书。"]],
  flow:[step("request","发出前读取凭据","send","仅在麦蕊 HTTPS 请求发送前按别名读取，文件缺失不扣额。",["webLocal","storeSend"],
    exception("retry","用量或凭据异常","显示原因，需要时手动重试。",["webTasks","r3Retry"])),
    step("read","按北京时间自然日记账","calc","上限扣除本机记录、校准偏移和预扣，最低为零。",["r3Quota","storeQuota"])]
});
