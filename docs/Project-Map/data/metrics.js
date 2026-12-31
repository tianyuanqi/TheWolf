"use strict";

// 这里只复算明示的合成输入。真实金额、比例和期限由本地服务计算，数值随响应原样保留。
const metricList = [];
function readings(source, feature, api, links, rows) {
  for (const [id,name,selector,keys,unit,operation,missing,compute,places=2,options={}] of rows) {
    const inputs = keys.split(" ");
    metricList.push({id,name,source,feature,api,links,selector,inputs,unit,operation,missing,compute,places,
      field:inputs[0],kind:compute ? "派生计算" : "读取原值", ...options});
  }
}

const overviewApi = "GET /api/overview";
const stockApi = "GET /api/stocks/{sid}";
const fundApi = "GET /api/etfs/{sid}";
const flowApi = "GET /api/flows?pool_id=1";
const gap = "缺项留空，不能用零或其他日期替代。";
const priceLinks = ["r6IndexDates","r3Chart","webIndexCards","webOverviewChart","sourceIndex"];
for (const [src,name,sid] of indices) {
  const prefix = src.split("-")[0];
  const path = "indices[" + sid + "].bars[].";
  const quote = ["close","open","high","low","volume","amount"];
  readings(src,"overview/index",overviewApi,priceLinks,[
    ...quote.map((key,i)=>[
      prefix==="sse" && ["close","amount"].includes(key) ? key : prefix+"-"+key,
      name+" · "+["收盘","开盘","最高","最低","成交量","成交额"][i],
      path+(key==="amount" ? "amount_yuan" : key),key,["点","点","点","点","手","元"][i],
      "取选中周期的"+["最后收盘","首次开盘","最高点","最低点","同单位成交量合计","成交额合计"][i]+"。",gap,null,i>=4 ? 0 : 2]),
    [prefix+"-date",name+" · 最新收盘日","indices["+sid+"].latest_date","on","",
      "窗口内该指数开高低收齐全的最后一天，周月线也算到这一天。","无有效日线时留空。",null,null],
    [prefix+"-daily",name+" · 卡片日涨跌幅","indices["+sid+"].day_change_pct","close prev1","%",
      "本指数最新日收盘与紧邻前一交易日的收盘比较，切换周月线仍按日计算。","缺前一交易日时留空。",(c,p)=>(c-p)*100/p],
    [prefix+"-change",name+" · 涨跌幅",path+"change_pct","close prev1","%",
      "本期收盘相对前一连续周期收盘的变化。","首期或缺前一周期时留空。",(c,p)=>(c/p-1)*100],
    [prefix+"-range",name+" · 区间涨跌幅","indices["+sid+"].daily_closes 或日 K bars","close prev4","%",
      "按主图可见起止日取同版日线，末日收盘相对首日收盘计算。示例为五个交易日。",
      "不足两个点时涨跌幅和迷你线留空。",(c,p)=>(c-p)*100/p]
  ]);
  readings(src,"overview/averages",overviewApi,priceLinks,[
    [prefix==="sse" ? "ma5" : prefix+"-ma5",name+" · MA5",path+"averages.5",
      "close prev1 prev2 prev3 prev4","点","取最近五个连续有效周期收盘的算术平均。可选 5、10、20、30、60、120、180、250 期。",
      "周期缺线则重新累计。样本不足留空。",(...v)=>v.reduce((a,b)=>a+b)/5,2,{series:v=>v.slice().reverse()}],
    [prefix+"-amount-ma5",name+" · 成交额 MA5",path+"amount_averages.5","amount priorAmount","元",
      "本期与此前四期成交额之和除以五。","缺金额或缺周期后重新累计。",(a,p)=>(a+p)/5],
    [prefix+"-volume-ma5",name+" · 成交量 MA5",path+"volume_averages.5","volume priorVolume","万手",
      "本期与此前四期同单位成交量之和除以五。接口保留原单位，副图显示时再除以一万，本例从手换算为万手。","缺量、缺周期或单位改变后重新累计。",(a,p)=>(a+p)/5/1e4]
  ]);
}
readings("sse-dayk","overview/index",overviewApi,["r6IndexDates","r6Timestamps","webOverview"],[
  ["header-date","页头收盘日","as_of","on szse-dayk:on chinext-dayk:on star-dayk:on","",
    "取四指数中最新的收盘日。本例前三条均为 12 月 14 日，科创 50 仅到 12 月 11 日。更新时间另取指数、三市日报和首页 ETF 日值的最近取得时间。",
    "没有有效指数日线时留空。",null,null]
]);
readings("anchor-days","overview/anchors",overviewApi,["r6IndexDates","r6Anchors","r6Save","webAnchors","webIndexCards"],[
  ...["low","high"].map((slot,i)=>["anchor-"+slot,"距"+(i?"高点":"起点")+"涨跌幅",
    "anchors.items[000001.SH]."+slot+"_return_pct",slot+"Close sse-dayk:close","%",
    "该指数最新有效日收盘减去所选日收盘，再除以所选日收盘并乘 100。仅使用对应日期的最新版本。",
    "未设日期、无有效收盘或基数非正时留空。",(base,c)=>(c-base)*100/base,2,{via:["close"]}]),
  ["anchor-sync","同步到其他指数","anchors.sync","sync","","开启时设定或清除同步四指数的同一槽位。","偏好缺省时开启，两日期均为空。",null,null]
]);
readings("market-daily","overview/turnover",overviewApi,["r3Turnover","sourceTurnover","webOverview"],[
  ["market-total","三市成交额","turnover[].total_yuan","sh sz bj","元","沪深以亿元计，先乘一亿，再加北市元金额。","应有分项缺失时合计为空。",(a,b,c)=>(a+b)*1e8+c,0],
  ...["SH","SZ","BJ"].map((m,i)=>["market-"+m.toLowerCase(),["沪市","深市","北市"][i]+"成交额",
    "turnover[].amounts."+m,m.toLowerCase(),"元",i===2?"取股票日报元金额。":"所需板块合计乘一亿。",gap,i===2?null:v=>v*1e8,0])
]);
const fiveDays = "d0 d1 d2 d3 d4";
const sumDays = (...values) => values.reduce((a,b)=>a+b,0);
const meanDays = (...values) => sumDays(...values)/values.length;
readings("market-window","overview/turnover",overviewApi,["r3Turnover","r6MarketBars","webOverviewChart"],[
  ["market-week","全市场周成交额","turnover_bars[].amount_yuan",fiveDays,"元",
    "本例一周五个交易日的完整成交额求和，月线按月内交易日处理。","任一交易日缺报则整个周期留空。",sumDays,0,{via:["market-total"]}]
]);
readings("market-window","overview/averages",overviewApi,["r6MarketBars","webOverviewChart"],[
  ["market-ma5","全市场成交额 MA5","turnover_bars[].amount_averages.5",fiveDays,"元",
    "本例按日计算最近五个连续完整周期的平均成交额。","缺一个周期即从头累计。",meanDays,2,{via:["market-total"]}]
]);
const noSample = "无完整日时样本数为零，读数留空。";
readings("market-window","overview/percentile",overviewApi,["r6Market","r6Percentile","webPercentile","webOverviewChart"],[
  ["market-date","分位卡收盘日","turnover_percentile.as_of","on","",
    "按样本区间内应有市场全部齐备的最近交易日标注，独立于页头收盘日。",noSample,null,null],
  ["market-rank","当日成交额分位","turnover_percentile.percentile",fiveDays,"%",
    "区间内小于等于最新完整日成交额的样本数除以完整样本数，再乘 100。",noSample,
    (...v)=>v.filter(x=>x<=v.at(-1)).length*100/v.length,1,{via:["market-total"]}],
  ...[80,20].map(p=>["market-p"+p,p+"% 水位线","turnover_percentile.p"+p+"_yuan",fiveDays,"元",
    "样本升序排列，从第 0 项起取（样本数减一）乘 "+p+"% 后向下取整的位置。",noSample,
    (...v)=>v.sort((a,b)=>a-b)[Math.floor((v.length-1)*p/100)],0]),
  ["market-mean","区间均额","turnover_percentile.avg_yuan",fiveDays,"元","完整日成交额之和除以有效样本数。",noSample,meanDays],
  ...["max","min"].map((key,i)=>["market-"+key,i?"区间最低":"区间最高","turnover_percentile."+key+"_yuan",fiveDays,"元",
    "在完整日样本中取极值，同额取较近交易日。",noSample,Math[key],0]),
  ["market-ratio","较前 20 日均","turnover_percentile.ratio_20d","d4 prior20","倍",
    "最新完整日成交额除以前 20 个连续交易日的均额，不含当日。","不足 20 日、有缺报或均额非正时留空。",(a,b)=>a/b]
]);
readings("pool-flow","overview/national-team",overviewApi,["flowPools","r3Daily","r6Team","webNational"],[
  ["home-day","当日净申赎估算","national_team.day_yuan","a b c","元","截至最近有净申赎估算的交易日，合计当日有效成员的可比份额差乘同日人民币单位净值。",
    "无有效成员时留空。",sumDays,2,{via:["member-day"]}],
  ["home-valid","当日有效成员数","national_team.valid_count","count","只","逐只检查有效金额，零金额计入。","无有效成员时为零。",null,0]
]);
readings("home-window","overview/national-team",overviewApi,["r6Team","webNational","webOverviewChart"],[
  ["home-date","国家队卡收盘日","national_team.as_of","on","",
    "取至少一只成员净申赎有效的最近交易日，零金额有效。仅有场内价格时日期不前移。","窗口内没有有效净申赎时留空。",null,null],
  ["home-five","近 5 日净申赎","national_team.totals.5.amount_yuan",fiveDays,"元","截至国家队卡标注日，连续五个交易日须逐日全员有效，20 日同理。",
    "缺日时留空，保留有效天数。",sumDays,2,{via:["home-day"]}],
  ["home-week","周净申赎柱","national_team.daily[].amount_yuan",fiveDays,"元","本例为一周五个交易日。周月按日历汇总，日线取有效成员小计。",
    "周月内缺一日或有成员不可比时留空。",sumDays,2,{via:["home-day"]}]
]);
readings("overview-run","overview/refresh","GET /api/updates/{job_id}",["r6Plan","webTasks","webPill","webJobDialog","r4Runner","r4Cancel"],[
  ["run-state","任务状态","status","status","","按受理记录号查看。本例部分完成，点页头胶囊查看原因和未完成分项。","回执不明时先查更新记录。",null,null],
  ["updated-days","已完成分项","completed","done","项","以已完成分项计数，不代表交易日数。","暂停的剩余请求未完成。",null,0]
]);

readings("catalog","stock-query/search","GET /api/securities",["r3Catalog","webLookup"],[
  ["stock-code","股票代码","[].sid","code","","证券身份由六位代码与市场组成。这里展示代码部分。","无目录时可先更新目录。",null,null]
]);
readings("fund-list","stock-query/search","GET /api/securities",["r3Catalog","webLookup"],[
  ["fund-code","ETF 代码","[].sid","code","","按基金类别、交易所和代码定位。这里展示代码部分。",gap,null,null]
]);
readings("watch","stock-query/search","GET /api/favorites",["r4Watch","webLookup"],[
  ["watch-date","自选成交日","[].traded_on","date","","读取本地可用收盘对应的交易日。",gap,null,null],
  ["watch-close","自选收盘","[].close","close","元","按身份取已存收盘并核对日期。",gap]
]);
readings("stock-job","stock-query/download","POST /api/securities/{sid}/update",["r3Plan","webTasks"],[
  ["job-part","计划分项","total","total","项","日线、股本和可选资料按缺口规划。","请求量随实际缺口变化。",null,0],
  ["job-saved","受理状态","status","state","","排队后通过记录号查看进度。","未完成不等于明确失败。",null,null]
]);
readings("mairui-stock","stock-query/stock-chart",stockApi,["r3Chart","sourcePrice","stockMetrics","webStock","webStockChart"],[
  ...["close","open","high","low","volume","amount","pc"].map((key,i)=>[
    "stock-"+key,["不复权收盘","开盘","最高","最低","成交量","成交额","来源前收"][i],
    "chart.bars[]."+({amount:"amount_yuan",pc:"previous_close"}[key]||key),key,
    i===4?"手":i===5?"元":"元/股","取所选沪深股票的对应日线字段。","停牌不造 K 线，缺日中断连续窗口。"]),
  ["stock-change","个股涨跌额","chart.bars[].change","close pc","元/股","收盘减来源前收。",gap,(c,p)=>c-p],
  ["stock-pct","个股涨跌幅","chart.bars[].change_pct","close pc","%","涨跌额除以有效前收再乘 100。",gap,(c,p)=>(c/p-1)*100]
]);
readings("stock-anchors","stock-query/stock-chart",stockApi,["stockAnchors","webStock","webStockChart"],[
  ["stock-anchor-low","个股距起点涨跌幅","anchors.low_return_pct","lowClose mairui-stock:close","%",
    "个股最新有效日收盘减去该股自设起点日收盘，再除以起点日收盘并乘 100。高点同理，按单股独立保存。",
    "未设锚点、锚点落在停牌/缺日或晚于最新日时留空。",(base,c)=>(c-base)*100/base,2,{via:["stock-close"]}]
]);
readings("capital","stock-query/market-cap",stockApi,["r3Capital","r3Valuation","stockMetrics","stockTurnover","webStock"],[
  ["stock-cap","总市值","valuations[].market_cap","shares mairui-stock:close","元","生效总股本乘当日不复权收盘价。","股本缺失、冲突或送转疑点未解时留空。",(n,p)=>n*p,0],
  ["stock-float-cap","流通市值","metrics.float_market_cap","tradable mairui-stock:close","元","生效流通 A 股乘当日不复权收盘价。","缺流通 A 股依据时留空不补零。",(n,p)=>n*p,0],
  ["stock-turnover","流通换手率","metrics.turnover_pct","tradable mairui-stock:volume","%","当日成交量（手乘 100 股）除以生效流通 A 股再乘 100。",
    "缺流通 A 股或流通股本非正时留空不补零。",(t,v)=>(v*100)/t*100],
  ["stock-shares","总股本","valuations[].capital.shares","shares","股","按生效日取最近变动，核对公告版。",gap,null,0],
  ["stock-effective","股本生效日","valuations[].capital.basis.date","effective","","披露日晚于或等于行情日时另标事后确认。",gap,null,null]
]);
readings("business","stock-query/business",stockApi,["sourceBusiness","stockSupplement","webStock","webStockSections"],[
  ["business-income","分项收入","supplements.business[期末].product[].value","sales","元","同一期同一维度按同一来源选取。本例展示东财补缺字段。",gap,null,0],
  ["business-share","收入占比","supplements.business[期末].product[].value","share","%","同花顺 account 与东财 MBI_RATIO 的小数乘 100 转为百分数。旧记录只在分项存值与对应原件的小数一致时换算，已转换的小占比不重复放大。抵销/抵消行不输出占比，三个维度不相加。",gap,v=>v*100]
]);
readings("peers","stock-query/peers",stockApi,["sourcePeers","stockSupplement","webStock"],
  peerFields.map(([key,name,,unit])=>["peer-"+key,name,"supplements.peers."+key+"[].value",key,unit,
    "核对同一三级行业及本指标最近批次，按来源日期和单位读取。","同行缺项不以本地估值补齐。"]));
const financialLinks = ["sourceFinance","r3Finance","webStock"];
readings("finance","stock-query/finance",stockApi,financialLinks,[
  ...financialFields.map(([key,name,,,unit])=>["finance-"+key,name,"trends[].metrics."+key+".value",key,unit,
    "本例按年报取原值。报告期与披露日分开核对。","单季每股指标和 ROE 缺直接依据时留空。"]),
  ["finance-gross","毛利率","trends[].metrics.gross_margin.value","sales cost","%","营业收入减成本后除以营业收入。","银行业不适用。",(s,c)=>(s-c)*100/s],
  ["finance-net","净利率","trends[].metrics.net_margin.value","profit sales","%","净利润除以营业收入。","分母为零留空。",(p,s)=>p*100/s],
  ["finance-quarter","第四季度营业总收入","trends[].metrics.revenue.value","revenue q3","元","全年累计减同年前三季累计。","缺同年上期值则留空。",(a,b)=>a-b,0,{api:stockApi+"?quarter=true"}],
  ["finance-yoy","营业总收入同比","trends[].metrics.revenue.yoy","revenue prior","%","与上年同期比较，比例类同比另按百分点计。","上年金额非正时留原因。",(a,b)=>(a/b-1)*100]
]);
readings("filings","stock-query/finance",stockApi,["sourceNotices","r3Finance"],[
  ["filing-day","披露日","trends[].inputs[报告期][指标].published_at","date","","以对应披露版本核对时间，正式链接另见 trends[].links。","缺披露时间的值不能用于历史估值。",null,null]
]);
readings("finance","stock-query/valuation",stockApi,["r3Valuation","r3Capital","dividendSummary","webStock","webStockSections"],[
  ...[["pe","PE-TTM","pe_ttm","parent","四季归母净利润"],["pb","PB","pb","equity","期末普通股权益"],
    ["ps","PS","ps","sales","四季营业收入"]].map(([id,name,key,input,base])=>[
    "stock-"+id,name,"valuations[]."+key+".value",input+" capital:shares mairui-stock:close","倍",
    "按已公开年报举例，总市值除以"+base+"。"+(id==="pb"?"本例以合并归母权益近似，须查看估算说明。":"非年末按上年全年加本期累计减上年同期。"),
    "分母缺失、非正或股本不可用时留原因。",(b,n,p)=>n*p/b,2,{via:["stock-cap"]}]),
  ["stock-dividend-yield","逐日股息率","dividend_summary.yield_series[].yield_pct","send bonus mairui-stock:close","%",
    "仅统计已实施税前现金分红，按报告期槽位 15 个月滚动汇总；在已实施送转除权后按 1/(1+(送+转)/10) 折算前期派现，转每股除以当日不复权收盘价并乘 100。",
    "未下载分红或无已实施派现时留空不补零；曾派现后连续停派超 15 个月归零。",(s,b,c)=>(s/(1+b/10))/10/c*100,2,{via:["stock-close"]}]
]);

readings("etf-quotes","stock-query/etf-quotes",fundApi,["sourceEtfPrice","r3Daily","etfSummary","poolsForSecurity","webFund","webEtfChart"],[
  ["fund-close","场内收盘","rows[].close","close","元/份","读取交易所场内收盘。",gap,null,3],
  ["fund-premium","折溢价率","rows[].premium_pct","close etf-nav:unit","%","场内收盘除以当日单位净值，减一转百分比。","净值缺失或币种不同留空。",(c,n)=>(c/n-1)*100],
  ["fund-volume","成交量","rows[].volume_shares","volume","份","按原始单位换算至份。",gap,null,0],
  ["fund-turnover","成交额","rows[].amount_yuan","amount","元","按交易所成交额转元。",gap,null,0]
]);
readings("etf-nav","stock-query/etf-quotes",fundApi,["sourceNav","sourceManagers","r3Daily","etfSummary","webFund","webEtfChart"],[
  ["fund-nav","单位净值","rows[].unit_nav","unit","元/份","按归属日选取，麦蕊优先。示例为人民币。主图只画最新有效净值的币种，人民币与收盘价共用左轴，外币使用独立右轴。","缺值或币种不同处断线，不换汇。",null,4],
  ["fund-cumulative","累计净值","rows[].cumulative_nav","cumulative","元/份","独立选同币种的累计列。",gap,null,4],
  ["fund-size","估算规模","rows[].estimated_assets","unit etf-shares:shares","元","同日单位净值乘总份额。示例为人民币，沪市万份转份。",gap,(n,s)=>n*s*10000]
]);
const flowInputs = "shares prev etf-review:ratio etf-nav:unit";
const estimateFlow = (now,prev,ratio,nav)=>(now-prev*ratio)*10000*nav;
const unavailable = "缺相邻份额、折算存疑或缺可用人民币净值时不输出申赎金额。";
readings("etf-shares","stock-query/etf-shares",fundApi,["sourceShares","etfRatio","r3Daily","webFund"],[
  ["fund-flow","单日净申赎估算","rows[].flow_yuan",flowInputs,"元","今日份额减去前日份额乘倍率，再乘当日单位净值。万份先转份。",unavailable,estimateFlow],
  ["fund-shares","日终份额","rows[].shares","shares","份","沪市原值乘一万。",gap,v=>v*10000,0],
  ["fund-raw","原始份额差","rows[].raw_difference","shares prev","份","两个相邻交易日的份额之差，不做折算调整。",gap,(n,p)=>(n-p)*10000,0],
  ["fund-change","可比份额差","rows[].comparable_difference","shares prev etf-review:ratio","份","当日份额减前日份额乘已核倍率。","折算存疑时保留原始份额差。",(n,p,r)=>(n-p*r)*10000,0]
]);
readings("market-events","fund-flows/events","GET /api/market-events",["flowEvents","webEvents"],[
  ["event-trading-date","图上对应交易日","events[].trading_date","on","","交易日按当日标记，休市顺延到下一交易日。","日历未覆盖时保留原记录，图上不标点。",null,null],
  ["event-published","原始发布日期","events[].event_date","published","","年度索引与倒序卡片使用原始日期。","必填日期。",null,null]
]);
readings("etf-review","fund-flows/events",flowApi,["etfRatio","sourceConversion","r3Pool"],[
  ["pool-factor","折算倍率","members[].rows[].ratio","ratio","倍","核对相邻交易日之间的全部生效折算。同日比例冲突时不取值。",unavailable],
  ["pool-adjusted","可比前份额","members[].rows[].inputs.previous_shares","ratio etf-shares:prev","份","按前份额依据复算，前日份额乘生效倍率，作为比较基准。","缺前日或倍率时无法比较。",(r,n)=>n*10000*r,0]
]);
readings("etf-portfolio","stock-query/etf-portfolio",fundApi,["sourceReports","sourceEtfReports","etfMaterials","webFund"],
  [["holding","重仓权重","%"],["rank","重仓序位","名"],["stock","股票占净资产","%"],["sector","行业占比","%"]]
    .map(([field,name,unit])=>["fund-"+field,name,"portfolio[报告期][].value",field,unit,
      "按报告期、明细类型和 metric 选择原件内的对应行。","缺报告不阻断行情。"]));
readings("etf-return","stock-query/etf-return",fundApi,["r3Performance","etfPerfRanges","webFund","webEtfSections"],[
  ["fund-return","基金区间收益","performance.fund_pct","dividend etf-nav:unit etf-nav:prior etf-review:ratio","%",
    "示例为相邻两日。期末净值乘折算倍率，加每份分红，再除以前期净值。多日按增长因子连乘。","中途缺日、币种冲突或倍率缺失时留空。",(d,n,p,r)=>((n*r+d)/p-1)*100],
  ["fund-drawdown","最大回撤","performance.max_drawdown_pct","dividend etf-nav:unit etf-nav:prior etf-review:ratio","%",
    "逐日比较累计净值路径与此前高点，取最大回撤幅度。此例只有一期。",gap,(d,n,p,r)=>Math.max(0,1-(n*r+d)/p)*100],
  ["base-reason","基准缺项原因","performance.reason","reason","","核对同区间同币种基准，缺失时只显示可计算的基金表现。","基准收益和差值留空。",null,null]
]);
readings("etf-holders","stock-query/etf-holders",fundApi,["sourceReports","etfInstitution","webFund"],[
  ["fund-institution","机构持有占比","institution.values.institution","institution","%","读取同报告期核实归并后的机构占比。",gap],
  ["fund-personal","个人持有占比","institution.values.personal","personal","%","按该期个人份额范围核对。",gap],
  ["fund-held","机构持有份额","institution.values.institution_shares","shares","份","核对联接份额是否已计入。",gap,null,0],
  ["fund-held-change","机构份额增减","institution.change_shares","shares prior","份","本期机构份额减相邻可比上期份额。",gap,(a,b)=>a-b,0],
  ["fund-period","报告期末","institution.period","period","","核对中报或年报。",gap,null,null],
  ["fund-notice-day","公告日期","notices[].published_at","published","","以公告发布时间为准。",gap,null,null]
]);
readings("etf-profile","stock-query/etf-profile",fundApi,["sourceProfile","etfMaterials","webFund"],
  [["base-name","比较基准","bjjz","base"],["tracking","跟踪标的","gzbd","track"],["management","管理费率","glfv","fee"],
   ["custody","托管费率","tgfl","custody"]].map(([id,name,key,input])=>["fund-"+id,name,"profile."+key+".text_value",input,"",
     "按取得时的档案读取原文。",gap,null,null]));
readings("pool-flow","fund-flows/flow",flowApi,["r3Pool","webFlows"],[
  ["pool-day","当日有效小计","daily[].flow_yuan","a b c","元","加总选中日的有效成员金额。示例第四只缺净值。","全部缺失时合计为空。",(a,b,c)=>a+b+c,2,{via:["member-day"]}],
  ["pool-valid","有效成员","daily[].valid_flow","count","只","当日有有效估算的成员数。","缺资料的成员不计入。",null,0]
]);
readings("pool-settings","fund-flows/flow",flowApi,["flowPools","webPoolManager"],[
  ["pool-name","首页绑定池","pools[is_home].name","name","","首页与缺省打开的大资金动向读取唯一绑定池。","删除首页池时按排序与编号回退。",null,null],
  ["pool-member-id","成员标识","pools[].members[]","member","","市场与六位代码组合。同一池内去重。","允许空池。",null,null]
]);
readings("pool-volume","fund-flows/flow",flowApi,["flowTurnover","webFlowChart"],[
  ["pool-share","占三市比重","daily[].share_of_market_pct","amount market","%","当日池成交额除以同日沪深北三市 A 股成交额。","缺市或分母非正时留空。",(a,b)=>a/b*100],
  ["pool-ratio","较前 20 日均额","daily[].amt_ratio_20","amount average","倍","池成交额除以此前 20 个交易日均额，不含当日。","样本不足或均额非正时留空。",(a,b)=>a/b],
  ["pool-share-ratio","较前 20 日均比重","daily[].share_ratio_20","amount market prior","倍","当日比重除以前 20 个交易日平均比重。","样本不足或分母非正时倍数留空，摘要只显示当日比重。",(a,b,c)=>a/b*100/c,2,{via:["pool-share"]}]
]);
readings("home-window","fund-flows/flow",flowApi,["r3Pool","flowTotals","webFlows"],[
  ["pool-five","近 5 日池净申赎","summary.pool_totals.5.amount_yuan",fiveDays,"元","与首页共用全员全日有效规则，20、60 日同理。","不完整时留空，保留有效天数。",sumDays,2,{via:["pool-day"]}]
]);
readings("pool-reports","fund-flows/institution",flowApi,["r3Pool","webFlows"],[
  ["pool-mean","平均机构占比","summary.inst_summary.avg_pct","first second","%","对所有已载成员的机构占比等权平均。","没有已载成员时留空。",(a,b)=>(a+b)/2]
]);
readings("etf-holders","fund-flows/institution",flowApi,["etfInstitution","r3Pool","webFlows"],[
  ["pool-institution","成员机构占比","members[].institution.values.institution","institution","%","同一成员与单只共享报告。",gap],
  ["pool-institution-delta","机构份额变化","members[].institution.change_shares","shares prior","份","本期减可比上期。","缺上期或范围不一致留空。",(a,b)=>a-b,0]
]);
readings("etf-shares","fund-flows/member",flowApi,["r3Daily","r3Pool","webFlows"],[
  ["member-shares","成员份额","members[].rows[].shares","shares","份","同日份额共用单只日值。",gap,v=>v*10000,0],
  ["member-day","成员单日估算","members[].rows[].flow_yuan",flowInputs,"元","与单只页共用相邻日可比差及同日净值。",unavailable,estimateFlow,2,{via:["fund-flow"]}]
]);
for (const [source,key,name,field,unit] of [["etf-quotes","close","收盘","close","元/份"],
  ["etf-nav","unit","净值","unit_nav","元/份"],["etf-quotes","amount","成交额","amount_yuan","元"]]) {
  readings(source,"fund-flows/member",flowApi,["r3Daily","r3Pool","webFlows"],[
    ["member-"+key,"成员"+name,"members[].rows[]."+field,key,unit,"按成员和所选交易日直接查日值。",gap,null,4]
  ]);
}
for (const pool of [false,true]) {
  const path = (pool ? "members[]." : "") + "totals.5.";
  readings("pool-member",pool ? "fund-flows/member" : "stock-query/etf-shares",pool ? flowApi : fundApi,
    ["etfTotals","r3Pool",pool ? "webFlows" : "webFund"],[
      [pool?"member-days-5":"fund-total-5","五日有效小计",path+"amount_yuan","amount","元","按固定 5 日窗口累加有效金额，20、60 日同理。","全缺时留空。"],
      [pool?"member-valid-5":"fund-valid-5","五日有效天数",path+"valid_days","valid","日","实际零金额计有效日。","缺失不前移窗口。",null,0]
    ]);
}

// 控制台的浏览、预览与实际发送分开计数。下列字段全部来自合成的本机响应。
const pendingInventory = "仅有目录的记录不算已缓存。";
readings("inventory","data-console/inventory",consoleGet,["webConsole","r3Inventory"],[
  ["stock-cached","已缓存股票","stocks","stocks","只","按已有实际覆盖的股票身份去重。",pendingInventory,null,0],
  ["etf-cached","已缓存 ETF","etfs","funds","只","按已有实际覆盖的基金身份去重。",pendingInventory,null,0],
  ["catalog-only","仅有目录","catalog_only","all stocks funds","只","整份标的列表减去已缓存标的。",pendingInventory,(n,s,f)=>n-s-f,0],
  ["inventory-pending","待处理标的","pending","pending","只","每只标的有尚未解决的失败或缺项即计一次。",pendingInventory,null,0],
  ["material-count","待补项目","items[].gaps.length","types","项","展开查看每类缺日和原因。","一类资料可缺多个交易日。",null,0],
  ["cache-through","行情缓存末日","items[].coverage.price[1]","last","","取实际存有行情的最后日期。","仅有目录时无行情。",null,null],
  ["disk-total","本地数据占用","size_bytes","bytes","GB","新库目录字节数除以十亿，150 GB 为软上限。","未完成盘点时留空。",b=>b/1e9,4]
]);
readings("preview","data-console/preview",consoleScope,["webConsole","r3Batch","r3Plan"],[
  ["preview-assets","涉及标的","count","assets","只","已缓存且 can_update 为真的标的。观察池成员无目录名称时仍按代码纳入。","未缓存标的不进入批量。",null,0],
  ["preview-cost","预计麦蕊请求","estimated_requests","estimate","次","缺段和分表对应的麦蕊请求数相加。","预览不扣额。",null,0],
  ["preview-items","资料种类示例","按标的类型说明","items","项","示例按来源分别列出。","实际根据缺口发出请求。",null,0],
  ["preview-balance","本次证书可用","balances[].remaining","estimate quota:limit quota:used","次","本例无校准和预扣。","无可用证书时相应来源暂停。",(_,limit,used)=>Math.max(0,limit-used),0]
]);
const missingWindow = "排除有依据的上市前日期和停牌日。";
readings("history","data-console/history",consoleGet,["webConsole","r3Plan","r3Inventory"],[
  ["history-daily","近期待补","近期缺段","missing","日","接续已存末日后的缺口。",missingWindow,null,0],
  ["history-early","更早待补","更早缺段","full missing","日","完整缺口减去近期缺口。",missingWindow,(all,n)=>all-n,0],
  ["history-all","历史待补","items[].gaps[].dates.length","full","日","按统一年限统计未覆盖日期。",missingWindow,null,0],
  ["history-start","日常起点","近期首个缺日","first inventory:last","","从已存末日向后接续。",missingWindow,null,null],
  ["history-years","统一年限","years","years","年","四页共用 3、5、10 年。","设置不触发更新。",null,0,{api:"GET /api/settings"}]
]);
readings("runs","data-console/runs","GET /api/updates",["webTasks","r4Cancel","r3Retry","storeJobs"],[
  ["run-processed","已完成项目","completed","done","项","每项只看最后一次尝试。","失败、暂停及因来源暂停跳过的请求均不算完成。",null,0],
  ["run-usage","本单麦蕊用量","sent_requests","used","次","逐项累加本单实际发送次数。","含失败和重试。",null,0],
  ["run-items","分项总数","total","count","项","按实际任务进度读取。","分页或补充项可改变总数。来源暂停时保留计划总数。",null,0],
  ["run-retry","可重试","retryable","retry","","按原范围重查，明确失败可立即重试。取消中等待当前请求保存，取消、停机中断或来源暂停后均可续办。","重试时清零连续断连计数，不重发已完成分项。",null,null]
]);
const localBalance = (limit,used)=>Math.max(0,limit-used);
const noCertificate = "本机没有当天记录时按已用 0 次计算。";
readings("quota","data-console/quota","GET /api/balances",["storeQuota","storeSend","webConsole","webLocal"],[
  ["quota-limit","每日上限","daily_limit","limit","次","按证书单独计算。",noCertificate,null,0],
  ["quota-used","今日已用（本机记录值）","used","used","次","按别名和北京时间自然日累计。",noCertificate,null,0],
  ["quota-remaining","预计剩余","remaining","limit used offset","次","上限扣除实发、校准偏移与预扣。例中预扣为零。",noCertificate,(a,b,c)=>Math.max(0,a-b-c),0],
  ["quota-adjustment","校准偏移","adjustment","offset","次","可选校准值减去本机实际发送次数。","未校准时为零。",null,0],
  ["quota-total","合计预计剩余","Σ remaining","limit used limitB usedB","次","两张有效证书分别核算。本例校准和预扣均为 0。",noCertificate,(a,b,c,d)=>localBalance(a,b)+localBalance(c,d),0],
  ["quota-reserved","发送前预扣","reserved","reserved","次","发送前临时占用，实际发送时转为实发。","未发送的预扣在回收时释放。",null,0]
]);
