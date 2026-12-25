"use strict";

// feature 是地图路径，source 为接口 id，field 指向原始列。相同字段可支持多个指标。
// 指数与个股使用各自来源的合成行，不读取本机工作库。
const metricList = [
  {
    "id": "close", "name": "收盘点位", "kind": "原始值",
    "feature": "overview/index", "source": "sse-dayk", "field": "close",
    "place": "指数日 K 图上方的「收」", "unit": "点",
    "selector": "series.rows[i].close",
    "read": "按选中交易日读取同一价格版本的收盘点位。对齐该行的 end 日期，不能用顶部概况的最新值替换历史日。",
    "operation": "取当日收盘点位，显示时四舍五入到两位。绘图、比较和后续计算仍用原精度。",
    "missing": "缺少当天有效价格时没有可用读数，不借前一日的收盘点位。",
    "links": ["chart","format","readPrice"]
  },
  {
    "id": "amount", "name": "成交额", "kind": "单位换算",
    "feature": "overview/index", "source": "sse-dayk", "field": "amount",
    "place": "指数副图切换到「成交额」后的当日读数", "unit": "亿元",
    "selector": "series.rows[i].total.value",
    "read": "取同一交易日、同一指数及对应价格版本的量额。日线的 total 只覆盖当天，沪深北市场合计使用另一套数据。"+storeStage+"指数 a 按元存为 amount_yuan，v 按手记录并保留来源。三市成交额分别来自交易所日报。",
    "operation": "后端返回单位为元的十进制金额。前端移八位小数点换成亿元，最后四舍五入到两位。",
    "missing": "量额缺失、版本不匹配或日期未对齐时不能显示该值。价格仍可能可用。",
    "links": ["chart","scale","sum","sourceIndex","sourceTurnover"]
  },
  {
    "id": "ma5", "name": "MA5", "kind": "派生计算",
    "feature": "overview/averages", "source": "sse-dayk", "field": "close",
    "place": "日 K 主图的价格均线 MA5", "unit": "点",
    "selector": "series.rows[i].ma[].value", "period": 5,
    "formula": "close-sma-half-up-4-v1",
    "read": "按 parameters.period = \"5\" 找均线，并用 input_ref 核对取值区间。即使只看最后一天，后端也会读取所需的前四个交易日。",
    "operation": "含当天在内的五个连续交易日，先对同一价格版本的原精度收盘点位求平均。后端按四舍五入保留四位，前端文字再保留两位。",
    "missing": "样本不足时返回空值和 insufficient_samples，界面留空或显示缺值符号。周 K、月 K 按周、月取样。",
    "links": ["chart","series","sma","range"]
  },
  {
    id:"stock-cap", name:"总市值", kind:"同日计算", unit:"亿元",
    feature:"stock-query/market-cap", source:"szse-stock", field:"shares", selector:"valuation.cap",
    operation:"不复权收盘价 × 交易所总股数。沪市 TOTAL_DOMESTIC_VOL 按万股、深市 now_zgb 按亿股、北市 xxzgb 按股换算。页面才换为亿元。",
    missing:"收盘与股数须同股同日，不能借用旧快照。历史缺日不阻止当天计算。",
    equation:(price,shares)=>price+" 元 × "+shares+" 亿股",
    links:["stockShares","stockValuation","stockQuote"]
  },
  ...[
    ["pe","市盈率 TTM","parent","近四季归母净利润","归母净利润为负显示亏损，为零显示利润为零。"],
    ["pb","市净率","equity","期末普通股净资产","净资产非正时不计算倍数。"],
    ["ps","市销率 TTM","sales","近四季营业收入","收入非正时不计算倍数。"]
  ].map(([key,name,field,base,rule])=>({
    id:"stock-"+key, name, field, kind:"估值计算", unit:"倍", feature:"stock-query/valuation", source:"szse-stock",
    equation:(price,shares,base)=>price+" × "+shares+" × 100000000 ÷ "+base,
    selector:"valuation.items[key="+key+"].value", operation:"当日未舍入总市值 ÷ "+base+"。",
    missing:"缺少总市值或"+base+"时，本项留空。"+rule, links:["stockValuation","stockFinance","stockCards"]
  }))
];

// 一个读数可以引用多份响应。跨来源的字段写成「来源 id:字段 id」，默认取本来源。
// 上交所日线可用「字段 id@前移天数」引用同一份样例的历史行。via 指向可继续拆解的指标。
// 表达式只演示已登记的合成数字，不参与产品计算。直接展示的文本保留原样。
function readings(source, feature, api, links, rows) {
  for (const [id,name,selector,keys,unit,operation,missing,compute,places=2,options={}] of rows) {
    const inputs = keys.split(" ");
    metricList.push({id,name,source,feature,api,links,selector,inputs,unit,operation,missing,compute,places,
      field:inputs[0].split("@")[0],kind:compute ? "派生计算" : "读取原值", ...options});
  }
}

// 总览。沪市两指数的精度、格式化和主链路一致，示例行、代码与书签独立。
const rangeQuery = "&detail=range&start={起日}&end={止日}&frequency=daily&ma={周期列表或none}";
const percentChange = (current, previous) => (current / previous - 1) * 100;
const dailyVolume = lots => lots / 100;
const inYi = yuan => yuan / 1e8;
const average = (...values) => values.reduce((a,b)=>a+b,0)/values.length;
// 读取本地日值后现算。字段名、单位与原始列沿用指数日 K 清单。
const indexPeriodRules = {
  defaults:[5,10,20,30,250], optional:[60,120,180],
  groups:"按交易日排好日 K。周 K 按周一至周日分组，月 K 按自然月分组，只计算组内的交易日。",
  fields:[
    ["open","首个交易日的开盘点位"],["high","各日最高点中的最大值"],
    ["low","各日最低点中的最小值"],["close","最后一个交易日的收盘点位"],
    ["volume","各日成交股数之和"],["amount","各日成交金额之和（元）"]
  ],
  price:"连续 N 期的收盘点位之和 ÷ N。用原始精度计算，后端四舍五入到 4 位，页面显示 2 位。",
  activity:"先算每一期的成交量或成交额合计，再取连续 N 期的平均值。例如周 K 的成交量 MA5 等于最近 5 周的总股数除以 5。",
  change:"（本期收盘 ÷ 上期收盘 − 1）× 100%。缺少有效的上期收盘时留空。",
  incomplete:"起始周期被截断、本周或本月尚未结束、交易日历未知时，标记为不完整。",
  missing:"连续可用的期数不足时均线留空。历史周期须有期末收盘，最新一期可用最近收盘。量额缺一天，或周、月交易日历未知时，当期相应合计和用到它的均线都留空。"
};
const exchangeIndex = indexHistory.map(x=>x.id);
const starMetrics = metricList.filter(m=>m.source === "sse-dayk").map(m=>({...m,id:"star-"+m.id,source:"star-dayk"}));
metricList.push(...starMetrics);
for (const key of exchangeIndex) {
  const isSh = key === "sse-dayk" || key === "star-dayk";
  const instrument = indexHistory.find(x=>x.id === key).source.instrument;
  const indexApi = overviewPriceQuery(instrument).replace("&detail=overview",rangeQuery);
  const activityApi = "GET /api/market-activity/"+encodeURIComponent(instrument)+
    "/view?activity_id={量额版本}&observation_id={观察版本}&price_snapshot_id={绑定的价格版本}&formula_version={量额公式版本}"+rangeQuery;
  const prefix = key.replace("-dayk","") + "-";
  const missing = "缺少选定版本的有效行就留空，不能跨日或借另一指数。";
  const absent = "量额缺失或绑定不一致则留空，不能以整个市场合计替代。";
  const recent = isSh ? ["close@1","close@2","close@3","close@4"] : ["prev1","prev2","prev3","prev4"];
  const priceRead = ["chart","readPrice","series","format"];
  const amountRead = ["chart","readMetric","sum","scale"];
  if (!isSh) {
    readings(key,"overview/index",indexApi,priceRead,[
      [prefix+"close","收盘点位","series.rows[i].close","close","点","按 end 匹配当日，取深交所收盘。绘图按原精度，文字保留两位。",missing]
    ]);
    readings(key,"overview/index",activityApi+"&field=amount",amountRead,[
      [prefix+"amount","成交额","series.rows[i].total.value · amount","amount","亿元","当日成交额按元保存，文字除以一亿。",absent,inYi]
    ]);
    readings(key,"overview/averages",indexApi,["series","sma","chart"],[
      [prefix+"ma5","MA5","series.rows[i].ma[].value","prev4 prev3 prev2 prev1 close","点","含当日的连续五期原精度收盘均值，后端四位、显示两位。周月线以各期末收盘取样。","不足五期返回空值。",average,2,{series:xs=>xs}]
    ]);
  }
  readings(key,"overview/index",activityApi+"&field=volume",amountRead,[
    [prefix+"volume","成交量","series.rows[i].total.value · volume","volume","万股","原始手数 × 100 存为股。页面按股数除以 10,000 显示，合起来等同手数除以 100。",absent,dailyVolume]
  ]);
  readings(key,"overview/index",indexApi,priceRead,[
    [prefix+"change","单日涨跌幅","summary.daily_change_pct · series.rows[i].change_pct.value","close "+recent[0],"%","（当日收盘 ÷ 前一交易日收盘 − 1）× 100%。顶部取最新，图上取选中日。","首日无前收时留空。",percentChange,2,
      {series:xs=>xs.reverse(),equation:(now,prev)=>`（${now} ÷ ${prev} − 1）× 100%`}],
    ...[["open","开盘","第一条开盘"],["high","最高","全部日最高点中的最大值"],["low","最低","全部日最低点中的最小值"]].map(([id,name,desc])=>
      [prefix+id,name,"series.rows[i]."+id,id,"点","日 K 按交易日读原值。切换周或月时取本周期"+desc+"，收盘取末行。首尾周期可能不完整。",missing])
  ]);
  if (isSh) {
    readings(key,"overview/averages",activityApi+"&field=amount",amountRead,[
      [prefix+"amtma","成交额 MA5","series.rows[i].ma[].value · amount","amount@4 amount@3 amount@2 amount@1 amount","亿元","先求每期成交额之和，再对连续五期求均值。按元算完才转亿元。","缺期、期内缺值或样本不足时不连线。",(...a)=>inYi(average(...a)),2,{series:xs=>xs}]
    ]);
  } else {
    const date = {date:"2025-12-15"};
    readings(key,"overview/index",indexApi,["parse","readPrice","chart"],[
      [prefix+"historic","早期收盘","series.rows[i].close","old","点","国证四位原值进入价格版本，仅显示时保留两位。",missing,null,2,date]
    ]);
    readings(key,"overview/index",activityApi+"&field={amount或volume}",["earlier","readMetric","chart"],[
      [prefix+"oldamt","早期成交额","series.rows[i].total.value · amount","oldamt","亿元","旧服务取 F57，除以一亿。"+storeStage+"按麦蕊 a 的元金额保留原值。",absent,inYi,2,date],
      [prefix+"oldvol","早期成交量","series.rows[i].total.value · volume","oldvol","万股","旧服务取 F56，乘 100 转股后显示万股。"+storeStage+"麦蕊 v 按手存储并标记单位。",absent,dailyVolume,2,date]
    ]);
  }
  // 跨指数切换保留所选读数。上证早期书签没有指数前缀，继续使用原 id。
  for (const m of metricList.filter(m=>m.source === key)) m.dailyKey = m.id.replace(prefix, "");
}

for (const {id,name,source} of indexHistory) {
  const prefix = id.split("-")[0];
  readings("overview-window","overview/index",overviewPriceQuery(source.instrument),
    ["marketCard","overviewView","marketPerf","stockDayChange"],lookbacks.map(([key,label,date],i)=>[
      prefix+"-"+key,name+" "+label+"涨跌","performance."+key+".value",windowKey(id,i)+" "+id+":close","%",
      "比较 2026-12-14 与 "+date+" 的收盘点位。"+(key==="year_1"?"去年同日不是交易日，回退至 12-12。":"从当日向前移 "+key.slice(4)+" 个交易日。")+
      "（最新收盘 ÷ 基准收盘 − 1）× 100。用原精度计算到最后，定为两位小数。",
      "找不到同一版本的完整基准时留空，不能用区间内第一根可见 K 线代替。",
      (base,now)=>percentChange(now,base),2,
      {via:[id==="sse-dayk"?"close":prefix+"-close"],equation:(base,now)=>"("+now+" ÷ "+base+" − 1) × 100"}
    ]));
}

const marketApi = overviewAmountQuery;
const marketRules = {
  sum:"同一交易日的沪市 A 股成交额 ＋ 深市 A 股成交额 ＋ 北交所股票成交额",
  amount:"沪深日报以亿元计，入库前乘 1 亿。北交所直接用元。相加时用本地的元值，最后才换算为亿元或万亿元。",
  history:"北交所自 2021-11-15 起计入。此前只合计沪深。沪市新旧表按日期二选一，深市在 2021-04-06 前另含中小板，中小企业板为同一分项。",
  ma:"取含当天的连续 N 个交易日合计求平均，任一天缺值或期数不足时留空。三市成交额只按日计算。",
  compare:"（当日合计 ÷ 基准金额 − 1）× 100%。日变化与前一交易日相比。5 日、20 日、60 日和近一年与此前日均额相比，均不含当天。",
  year:"近一年从去年同日算到前一交易日。闰日对齐二月底，遇非交易日回退到此前最近一个交易日。区间内缺值或基准为零，比较结果留空。"
};
const marketSum = (sh,star,sz,growth,bj) => sh+star+sz+growth+inYi(bj);
const components = "main star szmain growth bj";
const missingMarket = "缺少任一应有分项时不能显示完整合计。北市开市前的两市范围按当时日历核定。";
readings("market-daily","overview/turnover",marketApi,["marketRows","marketAvg","marketCard","scale"],[
  ["market-total","全市场总成交额","series.rows[i].total.value",components,"万亿元",
    "主板 A、科创板、深市主板 A、创业板 A 按亿元转元，再加北市元值。示例总数已到万亿，页面除以一万亿。不到万亿时以亿显示。",missingMarket,(...v)=>marketSum(...v)/1e4],
  ["market-day","成交额日变化","series.rows[i].change_pct.value",components+" d1","%",
    "用当日未舍入总额除以前一日总额，减 1 后乘 100。不能先用图上两位文字计算。","无前一日、缺少分项或基数为零时留空。",(...v)=>percentChange(marketSum(...v),inYi(v[5]))],
  ...lookbacks.map(([key,label],i) => {
    // 窗口越长越多用一段合成历史。图先显示两边的金额，计算依据保留逐项输入。
    const counts = [15,40,182].slice(0,i);
    const n = 5 + counts.reduce((a,b)=>a+b,0);
    const baseline = values => {
      const recent = values.slice(5,10).reduce((a,b)=>a+b,0);
      const earlier = counts.reduce((sum,count,j)=>sum+count*values[10+j],0);
      return inYi((recent+earlier)/n);
    };
    const diagram = values => [
      ["当日总成交额",marketSum(...values),"亿元"],
      ["前 "+n+" 个交易日均额",baseline(values).toFixed(4),"亿元"]
    ];
    return [i===0?"market-mean":"market-"+key,"较"+(key==="year_1"?"":"前 ")+label+"均额","comparisons."+key+".comparison.value",
      [components,"d1 d2 d3 d4 d5",...counts.map(c=>"p"+c)].join(" "),"%","（当日总额 ÷ 此前 "+n+" 个交易日的日均额 − 1）× 100。"+
      (key==="year_1"?"近一年示例自 2025-12-12 至 2026-12-11，实际天数按日历变化。":"观察日不进入均值。")+
      (i?"计算依据按相同金额分段列出输入，实际逐日求和。":"保留原始精度，最终百分比取两位。"),
      "缺少基准、缺任何一天的应有分项或基线为零都不能比较。",
      (...v)=>percentChange(marketSum(...v),baseline(v)),2,
      {diagram,via:["market-total"],links:["marketCard","overviewMarketView","marketAvg","marketRows"]}];
  })
]);
readings("overview-run","overview/refresh","GET /api/overview-update/run?request_id=demo-overview",["summaryUI","summaryJob","manual"],[
  ["updated-days","补齐交易日","results[].message · updated_dates","count","日","取四指数行情结果的更新日期列表长度。示例有两个不同交易日，可用各自的价格版本核对。","未完成时看阶段说明，不把空结果数组当成整个窗口都已保存。",null,0],
  ["run-state","运行状态","state","state","","由本机任务回执读取，页面显示对应进度。","无关联记录返回 unknown，保留待核。",null,null]
]);


const stockApi = "GET /api/stocks/{stock_id}/research";
const stockValLinks = ["stockQuote","stockValuation","stockClient"];
const priceMissing = "缺少相应日线不能借其他日期。意外缺日打断涨跌、前收和均线，含缺日的周月线暂不汇总。";
for (const [id,market,scale] of [["szse-stock","深市",1e8],["sse-stock","沪市",1e4],["bse-stock","北市",1]]) {
  const sz = id === "szse-stock";
  const prefix = id+"-";
  const stockUnit = n => sz ? n*1e4 : n;
  const priceLinks = ["stockPriceHistory","stockPrices","stockClient"];
  if (id === "bse-stock") priceLinks.unshift("stockBjRange","stockBjPrice");
  readings(id,"stock-query/stock-chart",stockApi,priceLinks,[
    ...[["close","收盘价"],["open","开盘价"],["high","最高价"],["low","最低价"]].map(([key,name])=>
      [prefix+key,name,"prices.daily[i]."+key,key,"元","按交易日读取"+market+"不复权"+name+"。周月聚合取首开、最高、最低、末收。MA5 与 MA20 按所选周期从连续收盘计算。",priceMissing]),
    [prefix+"volume","成交量","prices.daily[i].volume","volume","万股",(sz?"原单位为万股，入库先乘一万。":"源字段为股。")+"图上显示股数除以一万。",priceMissing,v=>stockUnit(v)/1e4],
    [prefix+"amount","成交额","prices.daily[i].amount","amount","亿元",(sz?"原单位为万元，入库先乘一万。":"原单位为元。")+"页面按元除以一亿。"+(id==="sse-stock"?"上交所日 K 全日成交合计范围待核。":""),priceMissing,v=>inYi(stockUnit(v))]
  ]);
  const trend = ["stockQuote","stockPrices","stockPriceHistory","stockDayChange","stockAverage"];
  const half = "按选中周期的有效收盘价计算，包含当前周期。只在最后一步四舍五入到四位，图上显示两位。";
  const recent = "ago4 ago3 ago2 prev close";
  const lastFive = values => values.slice(-5);
  readings(id,"stock-query/stock-chart",stockApi,trend,[
    [prefix+"change","涨跌额","prices.daily[i].change","close prev","元","当日不复权收盘减去上一根有效日线收盘。正值为上涨，负值为下跌。",priceMissing,(a,b)=>a-b,2,{equation:(a,b)=>a+" − "+b}],
    [prefix+"pct","涨跌幅","prices.daily[i].change_pct","close prev","%","以相邻有效日线计算（本次收盘 ÷ 上次收盘 − 1）× 100，最后四舍五入到两位。",priceMissing,percentChange,2,{equation:(a,b)=>"("+a+" ÷ "+b+" − 1) × 100"}],
    [prefix+"ma5","MA5","prices.daily[i].ma5",recent,"元","最近 5 个收盘价相加后除以 5。"+half,priceMissing,average,2,
      {via:[prefix+"close"],series:lastFive,equation:(...v)=>"("+v.join(" + ")+") ÷ 5"}],
    [prefix+"ma20","MA20","prices.daily[i].ma20","earlier "+recent,"元","最近 20 个收盘价相加后除以 20。示例将相同的前 15 个价格合并展示，均线仍按 20 期计算。"+half,
      priceMissing,(first,...v)=>(first*15+v.reduce((a,b)=>a+b,0))/20,2,
      {via:[prefix+"close"],series:([first,...v])=>[...Array(15).fill(first),...v],equation:(first,...v)=>"("+first+" × 15 + "+v.join(" + ")+") ÷ 20"}]
  ]);
  const cap = ["shares","close"];
  const rule = "先把交易所公布总数换为整数股，再乘实际收盘日的不复权收盘，显示时除以一亿。";
  const missing = "股本与收盘日不一致时不计算市值，不能借用旧快照。";
  readings(id,"stock-query/market-cap",stockApi,stockValLinks,[
    ...sz ? [] : [[prefix+"cap","总市值","valuation.cap",cap.join(" "),"亿元",rule,missing,(s,p)=>inYi(s*scale*p),2,
      {equation:(s,p)=>s+(scale===1 ? "" : " × "+scale)+" × "+p+" ÷ 100000000"}]],
    [prefix+"shares","计价股数","valuation.shares","shares","亿股","按本次实际股本单位换为股，示例按亿股列示。境内外合并范围以交易所指定字段为准。",missing,s=>inYi(s*scale)]
  ]);
}

readings("business","stock-query/business",stockApi,["bizUI","bizUse","bizSave"],[
  ["business-income","分项收入","business[].lines[].amount","income","亿元","按该维度的币种和单位换成元，再除以一亿显示。示例万元除以一万。","金额不合格的行不能进入图表。",v=>v/1e4,2,{equation:v=>v+" ÷ 10000"}],
  ["business-share","分项占比","business[].lines[].pct","ratio","%","将收入占比字段 account 的小数值乘一百。不能用屏幕上已舍入的金额倒算。","抵销行或占比缺失不画正占比条。",v=>v*100,2,{share:true}],
  ["business-total","维度合计","business[].source_totals.product","total","亿元","用来源的该维度合计，按元转为亿元展示。","分项缺失时仍可能有合计。",v=>v/1e4],
  ["region-amount","地区收入","business[].lines[dimension=region].amount","region","亿元","本例该整组取自补充来源，金额从元转为亿元。","缺少地区维度时保留空白。",inYi],
  ["region-share","地区占比","business[].lines[dimension=region].pct","share","%","使用同组的 MBI_RATIO 乘 100。","不拿产品占比代替。",v=>v*100,2,{share:true}]
]);
readings("peers","stock-query/peers",stockApi,["peerPage","peerInput","peerJob"],[
  ...peerFields.map(([key,name,channel,unit])=>["peer-"+key,name,"peers.metrics[key="+key+"].rows[].value",key,
    unit==="元"?"亿元":unit, "保留 F10 同行批次原值，按"+(channel==="finance"?"同一报告期":"同一行情日")+"匹配。"+(unit==="元"?"显示时除以一亿。":"不在本地按个股财报重算。"),
    "来源缺值时留空，不能以本股估值页字段覆盖。",unit==="元"?inYi:null,2,
    unit==="元"?{equation:v=>v+" ÷ 100000000"}:{}]),
  ["peer-rank","来源名次","peers.metrics[].rows[].rank","rank","名","取本股在来源全表的名次，示例选 PE TTM。","无名次时不分配名次。",null,0],
  ["peer-median","行业中位值","peers.metrics[].median","median","倍","取同一行业同日同指标来源中值，PE 负值按原值保留。","没有可比批次或中值时不提供估值参考。"]
]);

// 财报链接与报表数值各自定位。日期展示与历史可知截止分开。
readings("finance","stock-query/finance",stockApi,["finUI","finCalc","stockRelease","stockFinance"],[
  ...[["revenue","营业总收入"],["parent","归母净利润"],["adjusted","扣非归母"]].map(([key,name])=>
    ["finance-"+key,name,"finance[].metrics[key="+key+"].value",key,"亿元","按选中报告期间取合并累计值，元除以一亿。单季度另查同口径期间。","缺字段或版本不一致时保留缺口。",inYi]),
  ["finance-roe","加权 ROE","finance[].metrics[key=roe].value","roe","%","读取报告期加权平均净资产收益率。同比使用本期减上年同期，单位是百分点。","单季另核可比分母，不能用两个累计 ROE 相减。"],
  ["finance-gross","毛利率","finance[].metrics[key=gross_margin].value","sales cost","%","（营业收入 − 营业成本）÷ 营业收入 × 100。按所选累计或单季的同口径输入。","营业收入为零或字段缺少时留缺，银行等不适用时另标。",(sales,cost)=>(sales-cost)/sales*100],
  ["finance-net","净利率","finance[].metrics[key=net_margin].value","net sales","%","合并净利润 ÷ 营业收入 × 100，分子含少数股东损益。","缺少本期分子分母或收入为零时不算。",(profit,sales)=>profit/sales*100],
  ["finance-cash","每股经营现金流","finance[].metrics[key=cash_ps].value","cps cash shares","元/股","本例采用可用的直接披露值。用同期现金净额 ÷ 期末股数也得到相同数值。单季口径单独核算。","直接披露不能用且无有效股数时留空。",null,4],
  ["finance-eps","基本每股收益","finance[].metrics[key=eps].value","eps","元/股","本期累计 EPS 取披露值，冲突另核。单季检查报告、期间加权股数与送转影响。","资料不足不以期末股数套算，符合估算条件才标估算。",null,4],
  ["finance-quarter","第四季度收入","finance[].metrics[key=revenue].quarter","revenue q3","亿元","同一年度全年营业总收入减前三季度累计，再除以一亿。","缺前一期或不可比时保留原因。",(a,b)=>inYi(a-b),2,
    {equation:(a,b)=>"("+a+" − "+b+") ÷ 100000000"}],
  ["finance-yoy","收入同比","finance[].metrics[key=revenue].yoy","revenue prior","%","（本期 − 上年同期）÷ 上年同期 × 100。报表筛选不改变同比参照期。","上年同期为零、为负或任一期间缺资料时不算。",percentChange]
]);
readings("filings","stock-query/finance",stockApi,["stockDirectory","stockDisclosure","stockLinksView"],[
  ["filing-day","披露日","filings[].published","public","",storeStage+"回看先筛选观察时点已披露的记录，优先取披露时间最晚的版本，时间相同才比较版本号。报告期和取得时刻单独保存。","只知日期时收盘后才可用。披露日未知时不纳入历史回看。",null,null,{links:["storeHistory","storeOriginal"]}]
]);

const listApi = "GET /api/stocks/catalog?query=示例&offset=0&include_etf=1";
const noCatalog = "目录尚未齐全要看覆盖说明。请求失败时保留最近完整名单和成功日期。";
readings("catalog","stock-query/search",listApi,["catalogUI","catalogRead","catalogFind"],[
  ["all-symbols","全部标的","catalog_count + (etf_count ?? 0)","count fund-list:count","只","已发布的普通 A 股数加已发布的 ETF 数，和输入框当前的过滤词无关。",noCatalog,(a,b)=>a+b,0,{equation:(a,b)=>a+" + "+b}],
  ["search-hits","搜索结果","total","hits","项","计数命中的全部身份。即使只显示第一页，total 仍含后续页面的命中。",noCatalog,null,0],
  ["stock-code","股票代码","items[].code","szCode","","按所在市场取目录代码，原样保留六位。不能先转数值再展示。",noCatalog,null,null]
]);
readings("fund-list","stock-query/search",listApi,["catalogFind","fundSave","catalogUI"],[
  ["catalog-funds","ETF 目录数","etf_count","count","只","取两市已发布基金数，这是「全部标的」里基金部分的输入。",noCatalog,null,0,{place:"全部标的 · ETF 组成"}],
  ["fund-code","ETF 代码","items[].code","code","","查场内交易代码。上市日与简称用于核对挂牌身份。","缺少目录身份时不能靠指数代码推算。",null,null]
]);
readings("watch","stock-query/search","GET /api/stocks/favorites?include_etf=1",["watchUI","watchList"],[
  ["favorites","我的自选","items.length","sid sid2","只","合成示例中一只股票和一只 ETF 都已收藏。实际读取对收藏项按当前身份去重，再取数组长度。","未读到列表先显示占位，已确认空列表才是零。",(...items)=>items.length,0],
  ["watch-pct","列表涨跌幅","items[id].change_pct","pct szse-stock:close szse-stock:prev","%","按列表返回行的实际交易日核对。合成示例用深市股票当日收盘与前收算出涨跌幅，列表直接显示返回值。"+storeStage+"麦蕊日 K 的 pc 为来源前收，个股保留在 previous_close，指数保留在原件中。","缺少连续前收、参考价不明或身份错配时不能计算。",null,2,
    {api:"GET /api/stocks/quotes?ids=000001.SZ&quick=1",via:["szse-stock-pct"],links:["watchPrices","stockList","stockDayChange"]}],
  ["watch-close","列表最新价","items[id].close","close szse-stock:close","元","列表按身份取最近已核实的收盘。新一单只补到中间的历史行时，保留最近已核实的目标日和收盘价。","未下载或未核实的行情保留空缺。",null,2,{api:"GET /api/stocks/quotes?ids=000001.SZ&quick=1",links:["watchPrices","stockTarget","stockPriceView","stockList","catalogUI"]}]
]);

const etfApi = "GET /api/stocks/{stock_id}/etf-query?days=60&nav_page=1";
readings("stock-job","stock-query/download","GET /api/stocks/{stock_id}/details",["jobItems","jobStatus","stockJob"],[
  ["job-part","已保存交易日数","materials[kind=prices].count","rows","个交易日","按有效日线计数。北市响应可能覆盖整段，只有本次获准的有效缺日才会新增。财务资料按已存报告期数显示。","下载明细列出未核实的日期。财务缺期和指标缺值分别说明，累计与单季都缺的同一指标每期只计一次。",null,0,{links:["jobStatus","jobCoverage","jobReasons","jobItems"]}],
  ["job-years","计划年限","history_years","years","年","按本机历史范围生成本单说明。日线回溯和完整财年加本年已披露期间各按自己的日期划分。","计划缺失时保留可用范围提示。",null,0],
  ["job-saved","基金新增","job.result.saved","saved","条","按本单实际新增汇总，和全部已存条数区分。同步记录的文案和结果来自同次任务。","中断且结果无条数时只保留状态，不填零。",null,0,{api:etfApi,links:["etfJob","etfViewUI","etfClient"]}],
  ["job-auto","基金盘后更新","job.after_close","enabled","","开关打开并实际提交后登记该基金。仅切换页面开关还未保存。","提交结果不确定时先查原任务。",null,null,{api:etfApi,links:["etfJob","etfViewUI","etfClient"]}]
]);

// ETF 行情和份额。跨来源引用使用「来源:字段」，同一字段只在 sources.js 里写一次合成原值。
const fundQuotePath = ["fundQuoteUI","fundDaily","fundPriceRef","etfClient"];
const fundFlowPath = ["fundShareUI","fundScope","fundConversion","fundDaily"];
const noQuote = "只显示已核实的记录。缺少当天行情时不能借别日收盘或用净值补齐。";
const noPremium = "收盘和单位净值必须同一交易日、同币种，净值为正。即使能看最新净值，也不一定能算当日折溢价。";
const noFlow = "缺前一交易日、单位或挂牌范围不一致、未决事件或折算比例冲突时保留缺口。净值还要同日同币种。";
const toYiFromWan = v => v / 1e4;
const sameDayFlow = (today,prior,nav) => (today-prior)*nav;
readings("etf-quotes","stock-query/etf-quotes",etfApi,fundQuotePath,[
  ["fund-close","场内收盘价","latest_rows.quote.close","close","元","沪市取同日完整日 K 的 close，页面保留三位小数。",noQuote,null,3],
  ["fund-price-change","场内涨跌幅","latest_rows.quote.price_change","close prior etf-review:total","%","优先取当日交易所参考价。本例已核实中间没有分红或折算，使用同币种前收。（收盘 ÷ 前收 − 1）× 100。第三项是区间完整公告回执，参与核验。","事件待核、缺前收或币种不可比时不借用旧价。",percentChange],
  ["fund-premium","收盘折溢价率","latest_rows.quote.premium","close etf-nav:nav","%","（场内收盘价 ÷ 当日每份净值 − 1）× 100。正值为溢价，负值为折价。",noPremium,percentChange,2,{equation:(a,b)=>"("+a+" ÷ "+b+" − 1) × 100"}],
  ["fund-size","基金规模估算","latest_rows.quote.size","close etf-shares:shares etf-nav:nav","亿元","按报价日定位同日份额与净值。估算规模 = 万份数 × 一万 × 单位净值，元转亿元。收盘价只定位日期，不参与乘法。","缺日终份额、净值、币种或份额范围则不计算。",(_,shares,nav)=>toYiFromWan(shares*nav)],
  ["fund-volume","成交量","latest_rows.quote.volume","volume","万份","沪市日 K 的成交量是份，本例按万份显示。",noQuote,v=>v/1e4],
  ["fund-turnover","成交额","latest_rows.quote.amount","amount","亿元","沪市日 K 的成交额是元。本例达到一亿，以亿元显示。",noQuote,inYi],
  ...[["open","开盘"],["high","最高"],["low","最低"]].map(([key,name])=>["fund-"+key,name+"价","rows[i]."+key,key,"元/份","取沪市场内日 K 的"+name+"价，图中与同日净值分列。",noQuote,null,3,{links:["fundHistUI","fundKline"]}]),
  ["fund-sz-close","深市收盘价","latest_rows.quote.close","szClose","元","取所选深市基金栏「今收」，现行和归档分表选取。",noQuote,null,3],
  ["fund-sz-rise","深市涨跌幅","latest_rows.quote.price_change","szClose reference","%","（收盘 ÷ 交易所当日参考价 − 1）× 100，优先使用原表的有效前收。","除息日收盘从 1.98 更正到 1.97，缺参考价时涨幅留空。与 1.97 匹配且通过高低价校验的原表再次确认 1.80，才从该版可知日起显示 9.44%。",percentChange],
  ["fund-sz-premium","深市折溢价率","latest_rows.quote.premium","szClose etf-nav:js","%","同日同币种收盘价与管理人净值之比减一转为百分数。",noPremium,percentChange],
  ["fund-sz-volume","深市成交量","rows[i].volume","szVolume","万份","本表万份先还原为份。示例在图中再次按万份缩放。",noQuote],
  ["fund-sz-amount","深市成交额","rows[i].amount","szAmount","万元","本表万元先还原为元，再按页面量级显示。",noQuote]
]);
readings("etf-nav","stock-query/etf-quotes",etfApi,["fundNavUI","fundDisplay","fundContext"],[
  ["fund-nav","单位净值","nav_history.latest.nav","nav","元/份","按观察日选可用的最近净值。与报价日不同，页面会单独注明日期。","原值须为正，盘中参考净值不能代替正式日终净值。",null,4],
  ["fund-cumulative","累计净值","nav_history.rows[i].cumulative_nav","cumulative","元/份","直接读管理人累计净值，不能由价格或当日申赎推算。","该列没有披露时留空。",null,4],
  ...[["js","嘉实"],["hx","华夏"],["south","南方"],["pcf","沪市清单"],["szpcf","深市清单"],["exchange","深市交易所"]].map(([key,name])=>
    ["fund-nav-"+key,name+"净值","nav_history.rows[i].nav",key,"元/份","仅在当日选中"+name+"记录时，按净值归属日显示每份原始净值。清单日和净值归属日分开。","正式管理人优先，其次深市 1833。清单等补充记录须可见且同一份额。",null,4])
]);
readings("etf-shares","stock-query/etf-shares",etfApi,fundFlowPath,[
  ["fund-flow","当日净申赎估算","latest_rows.flow.flow","shares prior etf-nav:nav etf-review:total","万元","（当日万份数 − 前日万份数 × 折算比例）× 当日每份净值。本例完整回执无事项且无风险，比例为 1。单只页允许暂估的日期会另标。疑似折算的反向跳变不能按普通日倍率 1 计算。",noFlow,sameDayFlow,2,{equation:(s,p,n)=>"("+s+" − "+p+" × 1) × "+n}],
  ["fund-shares","日终总份额","latest_rows.shares.shares","shares","亿份","上交所 TOT_VOL 乘一万转为份，再按量级显示为亿份。","切换后只用单只份额，旧池数据不能补缺或覆盖新值。当天没有记录就显示资料日期或缺失，不能当作零。",toYiFromWan],
  ["fund-raw","原始份额差","latest_rows.shares.raw_change","shares prior","万份","同单位同范围的当日份额减去前一交易日份额，尚未消除折算影响。","缺相邻份额或范围待核时留空。",(s,p)=>s-p],
  ["fund-change","可比份额差","latest_rows.shares.change","shares prior etf-review:total","万份","先把前日份额按实际折算比例换成今日口径，再从今日份额扣除。本例完整零条回执、无其他异常，比例取 1。",noFlow,(s,p)=>s-p],
  ["fund-sz-flow","深市单日估算","rows[i].flow","sz szPrior etf-nav:js","万元","示例为无疑点且暂按比例 1 估算的日期。份额差为负表示估算净赎回。",noFlow,sameDayFlow],
  ...[5,20,60].flatMap(n => {
    const partial = "当前窗口前已有基准份额。12-09 缺同日净值，其他日期币种和挂牌范围一致。零值有效，缺失不填零。";
    const options = {links:["fundTotalUI","fundFlowTotals","fundDaily"],via:["fund-flow"]};
    return [
      ["fund-total-"+n,"近 "+n+" 日小计","totals[days="+n+"].value","earlier zero friday monday","万元",
        "按交易日合计有效日。示例前 "+(n-4)+" 个交易日各有同额净申购。"+partial,
        "少于 "+n+" 天标为小计，有暂估日另标。不同币种、份额口径冲突或零个有效日都不能相加。最近完整区间另列日期。",
        (a,b,c,d)=>((n-4)*a+b+c+d)/1e4,2,{...options,equation:(a,b,c,d)=>"("+a+" × "+(n-4)+" + "+b+" + "+c+" + "+d+") ÷ 10000"}],
      ["fund-valid-"+n,"近 "+n+" 日有效","totals[days="+n+"].valid_days","gap","日",
        "统计 "+n+" 个交易日中有可用估算金额的日期数。"+partial,
        "上市历史不足或缺少基准日仍要提示。天数齐全还需核对币种和统计范围。",gap=>n-gap,0,
        {...options,equation:gap=>n+" − "+gap,via:["fund-total-"+n]}]
    ];
  }),
  ["fund-reported","披露规模","rows[i].reported_size_cny","scale","亿元","上交所原表 SCALE（亿元）转为人民币元存储，走势图再按量级展示。和报价卡里的估算规模区分。","原表缺少时不从估算结果反向补写。",null,2,{place:"ETF 行情概览 · 图表读数",feature:"stock-query/etf-quotes",links:["fundHistUI","fundDaily","fundScale"]}]
]);
readings("etf-review","stock-query/etf-holders",etfApi,["fundIndex","fundContext","fundDocUI"],[
  ["fund-notice-day","公告披露日","notices[i].public","public","","按交易所披露时间排列。报告期末、生效日与公告可见日用途不同。","缺少能核准的原件地址或身份时保留待查结果。",null,null],
  ["fund-sz-notice-day","深市公告日","notices[i].public","szDate","","匹配 ETF 公告频道股票代码，取 publishTime 的日期。","不借用报告期末替代。",null,null]
]);

const fundReportMissing = "缺少对应披露或无法核实范围时留空。引用较早报告补项时需标明原报告期和披露日。";
const fundPart = (amount,total) => amount/total*100;
const institutionRate = (amount,extra,total) => fundPart(amount+extra,total);
const institutionEquation = (amount,extra,total) => "("+amount+" + "+extra+") ÷ "+total+" × 100";
const compareHolders = "变化要求紧邻上期且口径可比，不按天数找大致六个月前的其他报告。";
readings("etf-profile","stock-query/etf-profile",etfApi,["fundProfileUI","fundProfile","fundContext"],[
  ["fund-management","管理费率","profile[管理费率 / 年].value","management","%/年","取费用表管理费原百分数，不再乘一百或按天折算。遇到费率条件需回原文核对。",fundReportMissing],
  ["fund-custody","托管费率","profile[托管费率 / 年].value","custody","%/年","独立读取适用于本基金的年托管费率。",fundReportMissing],
  ["fund-established","成立日","profile[成立日].value","established","","取基金合同生效日。",fundReportMissing,null,null],
  ["fund-listed","上市日","profile[上市日].value","listed fund-list:listed","","按当时可见的上市日期，示例来自交易所挂牌目录。",fundReportMissing,null,null],
  ["fund-base-name","比较基准","profile[业绩比较基准].value","benchmark","","显示文件原文，点位是否有来源还需在跟踪表现中单独核对。",fundReportMissing,null,null],
  ["fund-currency","计价货币","profile[计价货币].value","currency","","优先取档案中明确的计价币种，跨期按适用资料处理。","若没有可用原值，按项目规则显示已核实净值币种或人民币默认提示。冲突另标。",null,null]
]);
readings("etf-portfolio","stock-query/etf-portfolio",etfApi,["fundPortfolioUI","fundPDF","fundPortfolio","fundSelect"],[
  ["fund-holding","重仓股权重","portfolio.positions[i].weight","value net","%","本例完整持仓金额已核齐，统一按个股公允价值 ÷ 基金净资产 × 100 计算。若仅按原分组展示，则读该组原披露权重。",fundReportMissing,fundPart,2,
    {share:true,equation:(v,net)=>v+" ÷ "+net+" × 100"}],
  ["fund-rank","持仓排名","portfolio.positions[i].rank","rank","名","原组内按披露排名。可重排的完整组合并同一证券的金额，再按公允价值降序取前十。","重复组内序号或持仓不完整不能混排。",null,0],
  ["fund-top","前十大合计","portfolio.top_weight","weight second third","%","本例全基金仅三项且已核齐，三项都计入。只对已核准的全基金排名、至多 10 项且权重齐全时求和。","原组前十与积极投资前五不直接拼成全基金前十。",(...v)=>v.reduce((a,b)=>a+b,0),2,{share:true}],
  ["fund-stock-weight","股票配置","portfolio.assets[股票].weight","stock net raw","%","期末股票金额 ÷ 期末基金净资产 × 100。第三项是报告里以总资产为分母的对照值，不参与计算。",fundReportMissing,fundPart,2,{share:true,equation:(v,t)=>v+" ÷ "+t+" × 100"}],
  ["fund-cash-weight","存款与备付金","portfolio.assets[i].weight","cash net","%","该类金额 ÷ 同期净资产 × 100。资产合计以净资产为分母时可能超过 100%。",fundReportMissing,fundPart,2,{share:true}],
  ["fund-sector","行业分布","portfolio.industries[i].weight","sector","%","取报告中该行业占基金净资产的比例，保留原分组，不按股票市值二次归一。",fundReportMissing,null,2,{share:true}]
]);
readings("etf-holders","stock-query/etf-holders",etfApi,["fundHolderUI","fundHolderRows","fundHolders"],[
  ["fund-institution","机构持有比例","holders.institution","institution feeder total","%","本例联接单列，机构合计 = 原机构 + 联接。机构合计 ÷ 同口径总份额 × 100。已含联接则不再加。",fundReportMissing,institutionRate,2,{share:true,equation:institutionEquation}],
  ["fund-personal","个人持有比例","holders.personal","personalRate personal total","%","取个人投资者的原披露比例，再用对应份额和总份额交叉核对。",fundReportMissing,null,2,{share:true}],
  ["fund-held","机构持有份额","holders.shares","institution feeder","万份","本例联接独立于机构列，先相加再按万份展示。","无法核实联接包含关系时不能直接相加。",(a,b)=>(a+b)/1e4],
  ["fund-points","占比较上期","holders.points","institution feeder total old before","个百分点","本期机构比例减上期机构比例。示例分别按两期自己的总份额计算。",compareHolders,(a,b,t,o,p)=>institutionRate(a,b,t)-fundPart(o,p)],
  ["fund-held-change","机构份额变化","holders.change","institution feeder old","%","（本期机构合计 ÷ 可比上期机构份额 − 1）× 100。",compareHolders+"上期为零时不计算。",(a,b,o)=>percentChange(a+b,o)],
  ["fund-period","报告期末","holders.period","period","","取中报或年报期末，回看时还须检查实际公开日。",fundReportMissing,null,null],
  ["fund-public","报告披露日","holders.public","period etf-review:public","","先按报告期定位中报，再取配对的交易所披露日。",fundReportMissing,null,null,{displayInput:1}]
]);
const returnWindow = "本例用三天简化路径，假设无分红或折算。先检查卡片自己的区间，实际查询按选择的窗口计算。";
const noWindow = "资料缺少时可独立查最近可用的完整窗口并标注日期。没有可用区间则留空。";
function maximumLoss(...values) {
  let peak = values[0];
  return Math.max(...values.map(v => {
    peak = Math.max(peak,v);
    return 100*(1-v/peak);
  }));
}
readings("etf-return","stock-query/etf-return",etfApi,["fundPathUI","fundWindows","fundPath","fundStep"],[
  ["fund-return","区间基金收益","performance.fund","firstNav lowNav lastNav","%",returnWindow+"以首日为 1，按同币种净值逐日连乘收益因子，扣除 1 后转百分数。需要分红再投资或折算时另核当日比例。",noWindow,(a,b,c)=>(b/a*c/b-1)*100,2,{series:values=>values}],
  ["base-return","区间基准收益","performance.benchmark","start mid end etf-profile:benchmark","%","同一基准，末日收盘点位 ÷ 首日点位减一转百分数。文件原文用于核对基准身份。","口径切换、币种冲突或缺首尾点位时不能拼接。"+noWindow,(a,b,c)=>percentChange(c,a),2,{series:values=>values.slice(0,3),links:["fundPathUI","fundAssign","fundBenchmark","fundWindows"]}],
  ["fund-minus-base","收益差","performance.difference","firstNav lowNav lastNav start end","个百分点","同一日期区间的基金收益率减去可比基准收益率。"+returnWindow,"缺任一项或币种不可比时留空，不能直接减去两个不同日期的卡片。",(a,b,c,d,e)=>(b/a*c/b-1)*100-percentChange(e,d),2,
    {via:["fund-return","base-return"],equation:(a,b,c,d,e)=>"("+b+" ÷ "+a+" × "+c+" ÷ "+b+" − "+e+" ÷ "+d+") × 100"}],
  ["fund-drawdown","最大回撤","performance.drawdown","firstNav lowNav lastNav","%","在完整的总回报路径上逐日找此前峰值，取 1 − 当日值 ÷ 峰值的最大百分数。本例无特殊事件，净值路径与回报路径成比例。","中间缺日导致总回报路径中断时不能只用首尾估算。"+noWindow,maximumLoss,2,{series:values=>values}]
]);

// 观察池沿用各成员的日值。已发布批次和当前按成员共用的字段分别展示。
const flowApi = "GET /api/etf-flow/snapshots/{snapshot_id}?mode=current&period=60&end={观察日}&daily_revision={日值版本}";
const flowLinks = ["poolMemberUI","poolMember","poolData","poolClient"];
const noPool = "部分小计必须标示。没有有效成员时无合计，不能用未核实的单只暂估金额填零。";
const noPoolDay = "缺前一交易日份额、同日人民币净值、已确认调整或适用尾差时，金额留缺。已确认的折算凭据可单独复用，旧行情不能补缺。";
const noPoolTotal = "任一天没有估算额或只有部分成员小计，完整区间不显示金额。";
readings("pool-flow","fund-flows/flow",flowApi,["poolUI","poolRead","poolEval","poolTotals"],[
  ["pool-day","当日净申赎估算","summary.evaluation.amount","first second third fourth","亿元","按原始精度累加本日有效成员的金额，再换算为亿元。单只金额由已核实的可比份额差和同日人民币净值得到。",noPool,(...v)=>inYi(v.reduce((a,b)=>a+b,0)),2,{via:["member-day","pool-valid"],equation:(...v)=>"("+v.join(" + ").replaceAll("+ -","− ")+") ÷ 100000000"}],
  ["pool-five","近 5 日累计","summary.amount_5","recent today","亿元","含观察日的五个实际交易日完整金额相加。合成序列上四个交易日金额相等。",noPoolTotal,(a,b)=>inYi(4*a+b),2,{via:["pool-day"],equation:(a,b)=>"("+a+" × 4 + "+b+") ÷ 100000000"}],
  ["pool-twenty","近 20 日累计","summary.amount_20","early recent today","亿元","按当前观察池逐日回算，共 20 天。示例前 15 日各一笔相同金额，随后 4 日金额相同，加今天一笔。",noPoolTotal,(a,b,c)=>inYi(a*15+b*4+c),2,{via:["pool-day"]}],
  ["pool-valid","有效 ETF","summary.evaluation.valid_count","valid ready active","只","通过启用、准入、当天估算额与此前 60 个交易日基线检查的成员数。","启用数、已准入数和有效数分别显示，未参与成员保留原因。",null,0],
  ["pool-active","启用 ETF","summary.evaluation.active_count","active","只","按所选分组和当前版本的启用区间统计。停用日不含在内。","按已发布名单的交易所和代码定位，目录变化和取消自选不改变池内身份。停用不删除成员历史。",null,0],
  ["pool-out","未参与","active_count − valid_count","active valid","只","启用成员数减去本日有效成员数。是否部分小计另与已准入数比较。","未取得有效评估时不猜测。",(a,b)=>a-b,0],
  ["pool-baseline","基线长度","rule.window","window","日","读取当前规则的窗口。C1 采用同一有效成员集的此前逐日合计，不含当天。","样本不足、标准差为零或未确认参数时不报已触发信号。",null,0,{links:["poolC1","poolRuleUI","poolConfig"]}],
  ...[["up","增加","positive"],["down","减少","negative"]].map(([id,name,key])=>["pool-"+id,name+"占比","summary.evaluation.c2."+key+"_ratio",id+" valid","%","份额"+name+"的有效只数 ÷ 有效成员总数 × 100。零变化只进分母，结果决定方向条宽度。","有效成员少于两只不计算比例，未确认阈值不输出同步判断。",fundPart,2,{share:true,links:["poolC2","poolRuleUI"]}])
]);
readings("pool-member","fund-flows/member",flowApi,flowLinks,[
  ["member-day","资金净流入","members[i].metrics.amount","ratio tail etf-shares:shares etf-shares:prior etf-nav:nav","万元","（今日份额 − 前日份额 × 确认倍率 − 尾差）× 当日单位净值。示例份额原单位为万份，尾差单位为份。这是净申赎估算，不能推断投资者身份。",noPoolDay,(factor,tail,a,b,n)=>(a-b*factor-tail/1e4)*n,2,
    {equation:(f,t,a,b,n)=>"("+a+" − "+b+" × "+f+" − "+t+" ÷ 10000) × "+n}],
  ["member-delta","份额日变化","members[i].metrics.delta","ratio tail etf-shares:shares etf-shares:prior","万份","当日份额减去调整后的可比前份额。无事件时仍需普通日依据。","倍率和共享日值冲突时保留缺口。",(factor,tail,a,b)=>a-b*factor-tail/1e4],
  ["member-shares","总份额","members[i].metrics.shares","shares etf-shares:shares","亿份","共用单只资料中已转成份的 shares 除以一亿。示例第二项是万份原值。","切换后原发布的份额不能补缺或覆盖单只日值。也不从其他成员或其他日期填补。",inYi],
  ["member-nav","同日单位净值","members[i].metrics.nav","nav etf-nav:nav","元","只用同日人民币单位净值，保留来源精度参与计算。","无同日可用净值时不能用场内价。"],
  ["member-close","单只收盘价","members[i].series[j].metrics.close","close etf-quotes:close","元","按所选成员和游标日期读取场内报价。","缺对应日期报价时图表读取为空。"],
  ["member-amount","单只成交额","members[i].series[j].metrics.turnover","turnover etf-quotes:amount","亿元","页面成交额副图按元除以一亿。","不替换为净申赎金额。",inYi],
  ["member-ratio","成交额占净资产","members[i].metrics.turnover_ratio","turnover shares nav","%","成交额 ÷（当日份额 × 同日单位净值）× 100。","分母必须为正，同日资料缺项不计算。",(a,b,c)=>fundPart(a,b*c),2,{via:["member-amount","member-shares","member-nav"]}],
  ...[5,20,60].map(n=>["member-days-"+n,n+" 日净流入","members[i].amount_"+n,"amount",n===5?"万元":"亿元",
    "含观察日逐日汇总 "+n+" 个实际交易日的成员金额。本合成示例每日金额相同，实际按各日值相加。",
    "单只累计期间缺任何一天金额都留空，和全池有效名单筛选分别处理。",v=>v*n/(n===5?1e4:1e8),2,{via:["member-day"],links:["poolTotals","poolMemberUI","poolRead"]}])
]);
readings("pool-holders","fund-flows/institution",flowApi,["poolHolderUI","poolHolding","poolFeeder","poolRead"],[
  ["pool-institution","机构持仓占比","members[].holder_reports.reports[].institution.ratio","reported extra total","%","示例脚注明确联接单列未包含。机构原列加联接，再除以同口径期末总份额。接口返回小数比值，圆环转为百分数。","缺机构汇总、关系待核或分母非正则留缺。",institutionRate,0,{share:true,equation:institutionEquation}],
  ["pool-institution-delta","机构份额变化","institution.change_rate","shares previous","%","（本期机构持有份额 ÷ 指定上期的机构份额 − 1）× 100。","上期为零、未公开或不可比时保留具体原因。",percentChange],
  ["pool-institution-points","占比变动","institution.points","shares total previous oldTotal","个百分点","本期、上期分别除以各自的同口径总份额，两期占比相减。","单独核对两个分母，不能用当前日份额反推。",(a,b,c,d)=>fundPart(a,b)-fundPart(c,d)],
  ["pool-institution-shares","机构持有份额","institution.shares","reported extra","份","按固定证据的归并关系计算。本例单列且未含，故相加。","关系不明确时不合并。",(a,b)=>a+b,0]
]);
const poolReportApi = "GET /api/etf-flow/snapshots/{snapshot_id}/members/{member_id}/reports/{report_id}?end={观察日}&daily_revision={日值版本}";
readings("pool-holders","fund-flows/institution",poolReportApi,["poolDetailUI","poolTable","poolClient"],[
  ["pool-top-total","十大持有人合计","report.top_ten_shares","ten","份","把完整报告的十行持有份额按原值相加。例中第一名 1,000 万份，其余九名各 200 万份。","明细不完整时不得输出合计。",null,0],
  ["pool-top-share","合计持仓占比","report.top_ten_ratio","ten total","%","十大持有人合计除以报告期末同范围总份额。","名单不完整或分母无效则留缺。",fundPart,2,{share:true}],
  ["pool-top-one","明细持有比例","report.rows[i].ratio","top total","%","该主体的原值份额除以同期总份额。主体分类、身份和环比另核实。","分母为零时留缺。",fundPart,2,{share:true}]
]);
readings("pool-events","fund-flows/events",flowApi,["poolMemberUI","poolEventUI","poolAdjustment","poolMember"],[
  ["pool-factor","核验倍率","members[].series[].adjustment_detail.factor","factor etf-review:factor","倍","按确认记录取倍率。示例用同一事件原件交叉核对每份原份额换成几份。","只有计划或比例冲突时不采用。"],
  ["pool-tail","折算尾差","adjustment_detail.tail","tail","份","按实际核实的尾差修正前日换算值。","尾差不能从份额变化倒推。",null,0],
  ["pool-adjusted","折算后净变化","members[].metrics.delta","current prior factor tail","份","当日 −（前一日 × 折算倍率 + 尾差）。示例展示未缩放份数，发生日晚于可用证据时按对应时点选择版本。","共用日值和调整依据必须相符。",(s,p,f,t)=>s-p*f-t,0,{equation:(s,p,f,t)=>s+" − ("+p+" × "+f+" + "+t+")"}],
  ["pool-mark","事件标记日","events[].marker_date","occurred public","","发生日已知时标在该日，资料晚披露只作事后核对。","无发生日则按公告日，公开日未知时标注已知时间。",null,null]
]);
readings("pool-batch","fund-flows/member",flowApi.split("&daily_revision")[0],["poolLegacy","poolParse","poolReadRows","poolMember"],[
  ...[["close","历史收盘","元",null],["nav","历史单位净值","元/份",null],["shares","历史日终份额","亿份",toYiFromWan],["amount","历史成交额","亿元",toYiFromWan]].map(([key,name,unit,fn])=>[
    "legacy-"+key,name,"members[].metrics."+(key==="amount"?"turnover":key),key,unit,
    "仅对仍由已发布批次提供输入的成员，按该版本字段和单位还原。"+(fn?"本例原值以万计，换成亿显示。":"原值直接参与计算。"),
    "仅有档案、公告或上市前净值时保留原发布。采用共用日值后，缺项不能借用旧值或旧来源。",fn,key==="nav"?4:key==="close"?3:2,{place:"既有批次 · 单只输入"}])
]);

// 控制台的浏览、预览与实际发送分开计数。下列字段全部来自合成的本机响应。
const localSnapshot = "GET /api/data-console";
const pendingInventory = "清单尚未完整返回时不显示最终计数。仅有目录的记录不算已缓存。";
readings("inventory","data-console/inventory",localSnapshot,["consoleListUI","consoleInventory","consoleRead"],[
  ["stock-cached","已缓存股票","assets.filter(cached && stock).length","stocks","只","先取 cached 为真的标的，再按 kind = stock 计数。",pendingInventory,null,0],
  ["etf-cached","已缓存 ETF","assets.filter(cached && etf).length","funds","只","已缓存总只数减去已缓存股票数，等同于按已缓存 ETF 去重计数。",pendingInventory,null,0],
  ["catalog-only","仅有目录","assets.length − cached.length","all stocks funds","只","整份标的列表数量减去已缓存股票和基金数量。",pendingInventory,(n,s,f)=>n-s-f,0],
  ["inventory-pending","待处理标的","cached.filter(pending).length","pending","只","每只已缓存标的，只要任一资料种类有缺日、缺期或问题就计一次。",pendingInventory,null,0],
  ["material-count","待补项目","materials → missing.length","types","项","同一标的按资料种类统计 gaps 或 issue 有值的项目。例中缺三天行情，只算一个种类。","额度暂停和最近更新失败会优先展示相应状态。",null,0,{links:["consoleKindsUI","consoleStocks","consoleFunds"]}],
  ["cache-through","行情缓存末日","assets[].materials.price.last","last","","取已观测日期的最大值。现行股票行情取同口径发布和分段中的实存日期，旧回执和未完成记录不能单独推进末日。入库时间另列。","中间缺日要展开明细，只有目录时没有覆盖区间。",null,null],
  ["disk-total","本地数据占用","disk_bytes / 1 000 000 000","bytes","GB","本机最近盘点的字节数除以十亿，保留一位小数。150 GB 是软上限，用于显示占用比例。","未完成盘点时显示占位，不能当作零占用。",b=>b/1e9,1,{links:["consoleUI","consoleDisk","consoleSize"]}]
]);
readings("preview","data-console/preview",consoleScope,["consolePlanUI","consoleSelect","consolePlan","consolePreview"],[
  ["preview-assets","涉及标的","assets","assets","只","只对本次已选择且适用的标的去重。本例一只股票和一只 ETF 共两只。","清单筛选不决定批量范围。跳过已移出挂牌目录的 ETF。没有可执行项时不能提交。",null,0],
  ["preview-cost","预计麦蕊请求","estimated","tables","次","各只股票尚需请求的财务分表数相加，本例三张表。按计划估算，预览自身 0 次，实际重发另算。","未选财报或无剩余表时为零。没有证书不能办理相应请求。",null,0],
  ["preview-items","资料项数","items","items","项","每只标的每种适用资料一项。两只各有两项，区别于两只标的和三次估算。","范围改变时重新预览。",null,0],
  ["preview-balance","本次证书可用","certificate.remaining","estimate quota:limit quota:used","次","有麦蕊估算且存在当前证书时，取上限减本机已用、下限为零。是否不足另比较预留旧账后的余量。","预计无需该来源或证书缺失时留空。",(_,limit,used)=>Math.max(0,limit-used),0]
]);
const missingWindow = "排除有依据的上市前日期和停牌日。交易日历或本地完整性未核准时不把待核项目算成已齐备。";
readings("history","data-console/history",scopePath+"daily",["consoleScopeUI","consoleWindows","stockWindows"],[
  ["history-daily","本次待补","price_windows[].missing.length","missing","日","取确认的日常范围内缺失的交易日期数组长度。本例 12 月 11 日和 14 日共两日。",missingWindow,null,0],
  ["history-early","更早待补","price_windows[].earlier","full missing","日","同一盘点时刻、同一资料的历史缺口总数减本次缺口数。更早的日期不会随本次提交自动补取。",missingWindow,(all,n)=>all-n,0],
  ["history-all","历史待补","price_windows[].missing.length","full","日","另选补齐历史后，按所选资料的完整窗口统计未覆盖日期。股票只在旧回执或未完成记录中出现的日值仍待补。",missingWindow,null,0,{api:scopePath+"history"}],
  ["history-start","日常起点","price_windows[].first","first inventory:last","","本例股票按已存末日接续，起点不得晚于目标收盘日，也不能越过已核实的历史起点。",missingWindow,null,null],
  ["history-reuse","复用已核实行情","runs[].items[].reused","reused","日","按本次核对的窗口统计有效复用量。原观察池的展示值不抵扣单只资料缺口。零表示本例无需复用，页面只在大于零时显示该行。","未执行的计划不能从预计数推断已复用天数。",null,0,{api:localSnapshot,links:["consoleRunUI","consoleDaily","consoleResults"]}]
]);
readings("runs","data-console/runs",localSnapshot,["consoleRunUI","consoleRuns","consoleResults"],[
  ["run-processed","已处理项目","runs[].items → 非 queued / running 数","count queued","项","资料总项数减去排队中、更新中的项目数。已处理包含失败或暂停。","中断时核实原结果，不能将处理结束等同于全部成功。",(n,q)=>n-q,0,{equation:(n,q)=>n+" − "+q}],
  ["run-usage","本单麦蕊用量","runs[].used","finance","次","逐项累加 used。示例财报用 3 次，行情不用麦蕊。包括实际发出的失败和重试。","不取预览估计，也不把别的任务用量加进来。",null,0],
  ["run-items","资料总数","runs[].items.length","count","项","按任务保存的各标的和资料组合计数，原订单与后续重试单分别列示。","未确认受理时先按原号查询。",null,0],
  ["run-dates","已补交易日","runs[].items[].dates","dates","日","更新记录列出真正补入的日期。财报或持仓对应报告期。","无新增或已复用不生成虚构的补入日期。",null,0],
  ["run-retry","可重试","runs[].retry","retry","",storeStage+"按 jobs.retryable 标记可重试分项，明确失败当天可重试。新编号关联原记录并跳过失败缓存。","结果不明时先确认，已经成功的项不重试。",null,null,{links:["storeJobs","consoleRunUI"]}]
]);
const localBalance = (limit,used)=>Math.max(0,limit-used);
const noCertificate = "本机没有当天记录时按已用 0 次计算。服务商余额还可能受其他程序影响。";
readings("quota","data-console/quota",localSnapshot,["storeQuota","storeSend","consoleQuotaUI"],[
  ["quota-limit","每日上限","certificates[i].limit","limit","次","取该证书在本机配置的每日上限，不按合计数给单张证书分配。",noCertificate,null,0],
  ["quota-used","今日已用","certificates[i].used","used","次","新库按 cert_alias 和 beijing_date 累计 used。每次实际发送计一次，校准偏移 adjustment 单列。",noCertificate,null,0],
  ["quota-remaining","预计剩余","certificates[i].remaining","limit used","次","有效证书取 max(0, 每日上限 − 已用 − 校准偏移 − 预扣)。本例新库校准偏移和预扣均为 0。",noCertificate,localBalance,0,{equation:(limit,used)=>"max(0, "+limit+" − "+used+")"}],
  ["quota-legacy","旧账用量","legacy_used","legacy","次","仅旧接口样例使用该字段。新库没有旧账预留或首次核对要求。","新库按证书分别预扣。",null,0,{links:["quotaOld"]}],
  ["quota-total","合计预计剩余","Σ certificates[i].remaining","limit used limitB usedB","次","本例两张证书都有效，校准和预扣均为 0。按各自剩余相加，发送时按配置顺序自动切换。",noCertificate,(a,b,c,d)=>localBalance(a,b)+localBalance(c,d),0],
  ["quota-reserved","发送前可用量","certificate.remaining − legacy_used","limit used legacy","次","旧接口例子扣 2 次旧账后可发 3 次。新库只扣该证书自己的实际用量、校准偏移和未发送预扣。","遇到到期或额度用尽的证书，新库自动选择下一张。",(a,b,c)=>Math.max(0,a-b-c),0,{api:consoleScope,kind:"旧接口示例",links:["storeQuota","stockLimit"]}]
]);

readings("pool-context","fund-flows/member",flowApi,["poolContextUI","poolContext","poolContextStore"],[
  ["context-one","跟踪指数当日涨跌","context.indices[].return_1","one end sse-dayk:close@1","%",
    "读取成员对应指数在快照中的单日涨跌。此例选择上证指数，以当日收盘和前收复核。","未取得同日背景不能借另一只指数。",null,2,{via:["sse-change"]}],
  ["context-five","跟踪指数五日涨跌","context.indices[].return_5","five end overview-window:sse-base0","%",
    "按同版收盘向前移五个交易日，计算相对涨跌。背景保存两位百分数。","样本不足不补零。",null,2,{via:["sse-day_5"]}],
  ["context-market","背景市场成交额","context.market.turnover","turnover","万亿元",
    "本例为沪深北。取背景的元金额除以一万亿，页面同时展示市场范围。","两市口径单独标明。无同日市场结果则空缺。",v=>v/1e12,2,{via:["market-total"]}],
  ["context-mean","成交额相对均值","context.market.ratio_20","turnover mean","倍",
    "当日成交额 ÷ 此前 20 个交易日的日均额。直接显示倍数，1 倍即与均值相等。","前置 20 日不全或均额为零则为空。",(a,b)=>a/b,2,
    {via:["market-day_20"],also:["multiple"],equation:(a,b)=>a+" ÷ "+b,links:["poolRatios","poolContextUI","marketRows"]}]
]);
