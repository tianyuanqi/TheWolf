"use strict";

// 来源角色和准入由 docs/Data-Sources-V0.1.md 管理。这里记录地图用到的接口、分支和字段。
// rows 为合成的原始数值文本，保持小数位，按 fields 的顺序组成响应。示例不参与产品计算。
// 静态说明只记录项目默认值和允许值，不读个人配置。
const storeStage = "【方案 1 新底座（R3 接入）】";
const indexYears = {initial:3, alternatives:[5,10]};
const indexRange = `默认近 ${indexYears.initial} 年，可配置为 ${indexYears.alternatives.join(" 年或 ")} 年`;
const indexWindow = "按点击当天的上海日期向前推相应的自然年数，闰日退到当年二月底。从范围内首个可用交易日起算，科创 50 最早从基日 2019-12-31 开始。交易日 15:00 起可含当天，其余时间截至最近已收盘的交易日。";
// 采集节点的简表、重试时间轴与完整规则共用这些值，时间单位为秒。
const sseRequest = {
  unit: "单次请求一个指数的一段连续缺失交易日。",
  pace: "按计划依次执行，没有额外的同站固定等待",
  connect: 7, read: 24, total: 45, body: "1 MiB", rows: 366 * 10,
  waits: [0.5, 1.5, 3], maxRetryAfter: 30, exampleRetryAfter: 8
};

const sourceList = [
  {
    "id": "sse-dayk",
    "feature": "overview/index",
    "related": ["overview/averages", "overview/refresh"],
    "title": "上证指数日 K",
    "exchange": "上海证券交易所",
    download: {recent: {name: "上交所日 K"}},
    "code": "000001",
    "instrument": "sse:000001:price",
    read: "用指数身份、交易日和已选发布版本定位。价格与量额分别请求本地视图，量额还要匹配所绑定的价格版本。",
    "refs": {"price": "R1a", "metric": "R2a"},
    "method": "GET",
    "endpoint": "https://yunhq.sse.com.cn:32042/v1/sh1/dayk/",
    "headers": {
      "User-Agent": "TheWolf-index-series/2",
      "Accept": "application/json, */*; q=0.1",
      "Accept-Encoding": "identity",
      "Referer": "https://www.sse.com.cn/market/price/trends/"
    },
    "rows": [
      ["20261208", "3995.1032", "4012.6500", "3982.1380", "4006.2389", "285300000", "398450000000"],
      ["20261209", "4006.0100", "4014.0200", "3986.4290", "3998.1712", "271800000", "374200000000"],
      ["20261210", "3997.8630", "4027.3560", "3991.4310", "4018.9517", "302700000", "432170000000"],
      ["20261211", "4015.6210", "4034.8511", "4009.0821", "4025.4061", "311400000", "451280000000"],
      ["20261214", "4000.12", "4050.36", "3980.25", "4032.5678", "325600000", "485600000000"]
    ],
    "fields": [
      {
        "id": "date", "name": "交易日", "unit": "日期",
        "rule": "8 位有效日期。按交易日升序，无重复、无越界，逐日比对本次应有的交易日。",
        "convert": "YYYYMMDD 转为 YYYY-MM-DD，按上海交易日归属。",
        "target": "price_row.trade_date · daily_metric.trade_date"
      },
      {
        "id": "open", "name": "开盘", "unit": "点",
        "rule": "正数，最低点 ≤ 开盘点 ≤ 最高点。",
        "convert": "以 4 位小数保存，页面文字显示 2 位。",
        "target": "price_row.opening"
      },
      {
        "id": "high", "name": "最高", "unit": "点",
        "rule": "正数，至少达到开盘、收盘两者中较大的值。",
        "convert": "以 4 位小数保存，页面文字显示 2 位。",
        "target": "price_row.high"
      },
      {
        "id": "low", "name": "最低", "unit": "点",
        "rule": "正数，至多等于开盘、收盘两者中较小的值。",
        "convert": "以 4 位小数保存，页面文字显示 2 位。",
        "target": "price_row.low"
      },
      {
        "id": "close", "name": "收盘", "unit": "点",
        "rule": "正数，最低点 ≤ 收盘点 ≤ 最高点。",
        "convert": "以 4 位小数保存。均线使用保存值，页面文字显示 2 位。",
        "target": "price_row.closing"
      },
      {
        "id": "volume", "name": "成交量", "unit": "手",
        "rule": "正整数手。按原件、交易日和四价与价格版本核对。",
        "convert": "手数乘 100 存为股，副图以万股显示。",
        "target": "daily_metric.value", "metric": "volume"
      },
      {
        "id": "amount", "name": "成交额", "unit": "元",
        "rule": "正数，能准确表示到分。按原件、交易日和四价与价格版本核对。",
        "convert": "保留元与分。副图除以 100,000,000，以亿元显示。",
        "target": "daily_metric.value", "metric": "amount"
      }
    ],
    "checks": [
      ["响应结构", "UTF-8 JSON 对象，拒绝重复键。code 必须是匹配的字符串。total、begin、end 为不超过 10 位的非负整数文本或相应数字，end − begin 等于行数，end 不大于 total。"],
      ["日线与日历", "kline 是数组，每行恰好 7 列。核对日期格式、顺序、唯一性和交易日覆盖。空表、缺尾日与中间缺日走不同分支。"],
      ["价格精度", "四价必须是正十进制数，不超过 10¹²，能精确表示到小数点后 4 位。开盘、收盘均在最低与最高点之间。价格不依赖第三方对照结果。"],
      ["量额校验", "解析日 K 时就检查手数与金额，异常会阻止新价格发布。价格发布后，量额再次使用同一原件，核对来源、地址、行位置、交易日与四价，再换算和保存。"]
    ],
    "request": sseRequest,
    "policy": [
      ["请求范围", `首次下载和日常更新共用上交所日 K，按缺口调整起止日期。${indexRange}。${sseRequest.unit}完整则 0 次，间有已存日期则拆段，可复用原件的区间跳过。`],
      ["频率与上限", `总览手动更新的指数价格请求${sseRequest.pace}，也没有累计或每日请求次数上限。普通路径的 5 秒同站等待不套用于此处。`],
      ["响应与时限", `连接 ${sseRequest.connect} 秒，读取 ${sseRequest.read} 秒，单次传输总时限 ${sseRequest.total} 秒。正文最多 ${sseRequest.body}，恰达上限要有匹配的 Content-Length。拒绝重定向、压缩正文及长度不符的响应。`],
      ["本地行数限制", `解析时最多接收 ${sseRequest.rows.toLocaleString("en-US")} 行（366 × 10）。这里描述本地检查，交易所单次承诺的最大行数未知。`],
      ["可以重试", `断连、超时、空正文、传输不完整等临时故障，以及 HTTP 408、500、502、503、504。原请求最多再试 ${sseRequest.waits.length} 次，基础等待依次为 ${sseRequest.waits.join("、")} 秒。`],
      ["上游限流", `HTTP 429 需要可解析的 Retry-After。等待值在 0～${sseRequest.maxRetryAfter} 秒时，取它与本轮基础等待的较大值。超限停止短重试，访问被拒、证书问题、内容校验失败也不走该重试。`],
      ["仅缺目标收盘日", "响应结构正确且只缺目标窗口的最后一日，释放写锁，先做独立项目。依次等 10、30、120、300、900、1,800 秒，之后每 1,800 秒复查，最迟到目标日次日北京时间 10:00。服务停止即退出。"],
      ["其他缺日", "有效空表或只返回连续前缀，若仍缺多个尾日则走短重试。中间断档、乱序、重复或越界都不能作为完整区间发布。校验失败时保留原有效版本。"]
    ],
    "flow": [
      {
        "id": "window", "name": "确定目标交易日", "icon": "calendar", "hint": "点击时冻结范围",
        "title": "这次要补到哪一天？",
        "body": "在行情总览确认「开始更新」时冻结时间和配置年限。上海时间交易日 15:00 起可纳入当天，盘中或休市时取最近已收盘的交易日。等待期间不自动滚到另一天。",
        "links": ["window","years","manual"]
      },
      {
        "id": "cache", "name": "核对本地缺口", "icon": "search", "hint": "已发布日值与可复用原件",
        "title": "先查本地，再决定发几次请求",
        "body": "按交易日历查已有价格，把连续缺日合并。每段先检查是否有同地址、同区间且能完整重放的原件。只有剩余缺段才向上交所发请求。下方可试着改变缺日。",
        "links": ["gaps","plan","batch"],
        "branch": {
          "id": "reuse", "name": "无需联网", "icon": "skip", "tone": "teal", "hint": "已齐或能复用",
          "title": "这项价格请求可省略",
          "body": "目标区间已完整发布时直接复用。若只是原件齐全，仍要重放、校验并按需发布。价格齐全时也要独立检查配套量额是否完整。",
          "links": ["batch","replay","activity"]
        }
      },
      {
        "id": "request", "name": "请求交易所日 K", "icon": "send", "hint": "一段缺口对应一次 GET",
        "title": "只请求尚未覆盖的区间",
        "body": "把起止交易日和七个字段写入地址。每次出站前记录尝试，随后校验 HTTP 状态、响应长度与传输完整性。超限或内容异常不能当成有效行情。",
        "links": ["endpoint","fetch","transfer"],
        "branch": {
          "id": "retry", "name": "传输失败", "icon": "refresh", "tone": "amber", "hint": "重试或停止",
          "title": "临时故障只重试原请求",
          "body": "短暂断连和合规的限流响应按等待表重试。达到次数上限、重定向、证书或访问权限异常时停止，记录失败原因，保留原有发布。不会自行更换数据源。",
          "links": ["retry","fetch","transfer"], "policyRows": [2,4,5]
        }
      },
      {
        "id": "dates", "name": "检查交易日覆盖", "icon": "filecheck", "hint": "身份、顺序与完整性",
        "title": "确认这是所需区间的目标指数",
        "body": "核对请求地址、指数代码、返回结构及每行日期。区分尚未发布的尾日与不应出现的重复、乱序或意外日期。传输成功不等于数据可用。",
        "links": ["candles","parse","pending"],
        "branch": {
          "id": "late", "name": "收盘日迟到", "icon": "time", "tone": "amber", "hint": "放锁后再查",
          "title": "只缺最后一天时，稍后复查",
          "body": "仅在手动总览、本次目标收盘日符合条件时进入等待。其他指数已取得的原件可留存，四指数价格暂不切换。复查先重新评估缺口，再取仍缺的内容。",
          "links": ["wait","manual","defer"], "policyRows": [6,7]
        }
      },
      {
        "id": "price", "name": "校验价格与量额", "icon": "check", "hint": "四价关系、手数、金额",
        "title": "校验原值后再进入发布流程",
        "body": "上交所每条日 K 都要检查正整数手、正金额及分位精度，再核对价格格式、正值、精度及高低关系。任一项不合格都不能发布新价格。保留原始值和行号。",
        "links": ["quantity","validate","parse","official"],
        "branch": {
          "id": "reject", "name": "数据异常", "icon": "error", "tone": "amber", "hint": "拒绝异常版本",
          "title": "数据有误时保留旧版",
          "body": "代码不符、日期乱序或中间缺日、精度超限、价格关系错误等均不能发布。保留旧有效版本和可用依据，记录失败，不能拿零值代替。",
          "links": ["parse","official","publish"]
        }
      },
      {
        "id": "save", "name": "保存价格与依据", "icon": "db", "hint": "四个指数统一发布",
        "title": "四个指数共同通过才切换价格",
        "body": "行情总览核对四个指数，在同一事务内发布通过的价格更新。把日期、四价、版本、来源及原件位置关联。某一项价格失败时，不能把另一项单独切换成本轮新价格。",
        "links": ["publish","indexStore","snapshots"]
      },
      {
        "id": "activity", "name": "独立核对量额", "icon": "bars", "hint": "原件、单位与价格版本",
        "title": "同一份响应，量额分开保存",
        "body": "复用上交所原件，按日期和行位置比对原四价。手数换成股，金额以元保存。量额发布绑定对应价格版本，读取时必须匹配。",
        "links": ["bound","normalize","activityStore"],
        "branch": {
          "id": "partial", "name": "量额缺失", "icon": "minusCircle", "tone": "violet", "hint": "保留有效价格",
          "title": "价格已发布时，量额失败不会撤销价格",
          "body": "如果量额校验、绑定或保存没有完成，不能借用其他版本、市场合计或零值。已有的有效价格可以读取，配套量额仍需补齐。",
          "links": ["activity","bound","activityStore"]
        }
      },
      {
        "id": "read", "name": "页面重读本地版本", "icon": "chart", "hint": "价格、成交额与均线",
        "title": "页面怎样拿到最终读数？",
        "body": "页面先确定发布版本，再按可见区间和计算所需的历史读取。日 K 和均线走价格接口，成交额走量额接口。刷新只读取原任务及已有数据，不自动再提交一单。",
        "links": ["loader","readPrice","readMetric"]
      }
    ]
  },
  {
    id: "szse-stock", feature: "stock-query/stock-chart", title: "深市个股收盘与估值",
    related: ["stock-query/market-cap", "stock-query/finance", "stock-query/valuation",
              "stock-query/search", "stock-query/download", "data-console/history"],
    exchange: "深交所 · 麦蕊", code: "合成样例", refs: {price:"R4a", capital:"R5b", filings:"R6c / R7c", finance:"P4"},
    guide: "stock-report-routing",
    queries: [
      ["日行情 R4a", "GET www.szse.cn/api/report/ShowReport/data。股票栏 tab1 按证券和日期取数。现行表 1815_stock_snapshot 每次最多五个自然日，归档表 1815_stock 逐日请求。"],
      ["总股数 R5b", "GET www.szse.cn/api/report/index/stockKeyIndexGeneralization。secCode 为所选股票代码，lastDate 必须与实际收盘日相同。"],
      ["公告 R6c / R7c", "POST www.szse.cn/api/disc/announcement/annList。stock 指定公司，seDate 限定披露区间，pageSize 为 50，pageNum 从 1 开始。"],
      ["财报 P4", "读取登记的利润表、资产负债表及相关资料。按公司、报告期和披露版本选取财务分母。公告目录只提供披露与版本依据。"]
    ],
    // 合并展示不同响应的相应原值，最后三列为合成年报金额。不是一份交易所响应。
    rows: [["20261214", "10.00", "3.00", "150000000", "1000000000", "600000000"]],
    fields: [
      {id:"date", name:"收盘日", raw:"jyrq · lastDate", unit:"日期", rule:"交易日历、代码和目标日一致，排除有依据的停牌。", target:"prices.daily[].end"},
      {id:"close", name:"收盘价", raw:"ss", unit:"元", rule:"核对四价关系、成交和日期。cjgs 万股、cjje 万元，各乘 10,000 换成股和元。", target:"valuation.close"},
      {id:"shares", name:"总股本", raw:"now_zgb", unit:"亿股", rule:"乘 100,000,000 换为正整数股。不得跨日期挪用快照。", target:"valuation.shares"},
      {id:"parent", name:"归母净利润", raw:"gsmgsyzzdjlr", unit:"元", rule:"核对连续四季的合并归母净利润。合成年报覆盖完整四季。", target:"pe.base"},
      {id:"equity", name:"普通股净资产", raw:"gsmgdqsyhj", unit:"元", rule:"核对期末普通股权益。示例中归母权益全部属于普通股。", target:"pb.base"},
      {id:"sales", name:"营业收入", raw:"yysr", unit:"元", rule:"核对最近连续四季营业收入，不能混入其他收入科目。", target:"ps.base"}
    ],
    storage: [
      ["price-segment", "保存当前证券与口径的已核实日线、目标日和原件引用。"],
      ["price-gap", "保留目标区间未齐的日期及对应底版。新订单未取得目标日收盘时，从新到旧核对同股同口径分段的原目标日和成交行，跳过普通补入的历史行。"],
      ["api-prices", "整段核对后切换发布版。当前分段不会覆盖旧版，回看只读已发布行情。"],
      ["api-total-shares", "按证券与实际交易日保存交易所合计，保留来源凭据。"],
      ["api-finance", "按报告版本保存财务输入。历史回看只选当时可知的版本。"]
    ],
    flow: [
      {id:"recent", name:"最新行情优先", icon:"candle", hint:"仅补计划内缺日",
       body:"按配置年限、上市日与交易日历查缺。先核最近缺段，收到目标日就保存，当前页可先读新收盘。", links:["stockWindow","stockSave"]},
      {id:"today", name:"核实同日股本", icon:"bars", hint:"目标日先算市值",
       body:"同一只股票、同一日的收盘价与交易所总股数齐备，直接计算当日市值。个股整页手动下载接着核对财务资料。", links:["stockJob","stockShares"],
       branch:{id:"different", name:"股本日期不符", icon:"calendar", tone:"amber", hint:"不借用旧快照",
         body:"保留已核实的报价，旧日股数不能用于当天市值。股本日期落后时，个股页留待手动补缺，数据控制台按原批次复查。",links:["stockShares","stockJob","consoleQueue"]}},
      {id:"filings", name:"财务与公告", icon:"report", hint:"分别核对分母及目录",
       body:"公告按每页 50 条比对页码、总数、末页行数、公司和重复项。确有截断时才分日期核对合计。PE、PB、PS 各用自己的分母。", links:["stockDirectory","stockReports","stockValuation"]},
      {id:"archive", name:"查明归档分界", icon:"history", hint:"分界转移时重排缺日",
       body:"现行表未提供分界时，优先查本次缺口里最近的归档日。用已核实回执的分界重排查错表或暂缓的日期。跨界整段被拒时，两侧分开补。", links:["stockReports","stockRouting"],
       branch:{id:"limits", name:"断连与限流", icon:"refresh", tone:"amber", hint:"同一主机串行",
         body:"单笔行情任务复用直连 HTTPS。连接或空闲读最多 10 秒，累计传输时限 90 秒。临时故障按 0.5、1、2、4 秒退避，实际重发计数。遵守服务端限流及暂停要求。",links:["stockTransfer","stockSave"]}},
      {id:"published", name:"核齐历史后发布", icon:"db", hint:"保留可回看的已发布版本",
       body:"当前图表和自选截至最近核实的目标日，市值配同日股本。缺日打断前收与均线，历史回看只用发布版。",links:["stockProgress","stockTarget","stockPriceView","stockPage","stockList"]}
    ]
  }
];

// 只列本机业务请求的占位值，项目地图既不读取本机配置，也不会连接服务。
const localRequestHeaders = [
  "X-Wolf-Client: 1",
  "X-Wolf-Expected-Instance: {本次连接的实例标识}",
  "X-Wolf-Expected-Config: {配置标识}"
];
const responseProfiles = {
  "etf-query":"etf-estimates-v3",
  "etf-download":"etf-estimates-v2",
  research:"stock-business-v1",
  details:"stock-structured-v1",
  download:"stock-structured-v1",
  preview:"console-scope-v1"
};

// 多来源功能按「独立请求 → 取到的字段 → 本地记录」登记。call 和 store 只引用本组标识。
// {{字段}} 从同一条合成输入插值，原始摘录和溯源卡片共用数值，绝不执行请求。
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

/** 时间表示这组例子的观察日。报告期、实际披露日和交易日仍在各自的字段里标明。 */
function registerSource(data) {
  const source = {related:[], date:"2026-12-14", guide:"数据源清单", ...data};
  sourceList.push(source);
  return source;
}


// 科创 50 与上证指数共用七列契约和发布规则。起算日与合成读数单列。
const shIndex = sourceList.find(s => s.id === "sse-dayk");
registerSource({...shIndex, id:"star-dayk", title:"科创 50 日 K", code:"000688", instrument:"sse:000688:price",
  policy:[...shIndex.policy,["可用起点","日历最早从 2019-12-31 基日开始。2020-07-23 之前的回溯值不代表当时盘中可见。"]],
  flow:shIndex.flow.map(n=>n.id !== "window" ? n : {...n,body:n.body+" 科创 50 从配置的基日 2019-12-31 起算，更早日期不算缺口。", links:[...n.links,"policyIndex"]}),
  rows:[
    ["20261208","1200.0000","1218.0000","1195.0000","1210.0000","23000000","51000000000"],
    ["20261209","1209.0000","1222.0000","1205.0000","1218.2000","24000000","56000000000"],
    ["20261210","1218.5000","1219.0000","1189.0000","1202.1000","18500000","45000000000"],
    ["20261211","1203.1000","1236.0000","1200.0000","1228.7000","24500000","59000000000"],
    ["20261214","1232.5000","1249.1000","1228.0000","1240.1234","26700000","61900000000"]
  ]
});

const indexEvidence = "按 publication 选定价格或量额版本。由价格或指标投影的 row_id 沿 row_provenance → source_observation → original_object 核对原件指纹、地址与行号。量额还要核对 publication_binding 指向的价格版。";
const indexStorage = [
  record("price","指数四价","price_projection.row_id → price_row","限定 instrument_id 和 trade_date，取 opening、high、low、closing。原始精度另见 source_price_value 和 source_price_binding。"+storeStage+"四指数均读 hsindex/history，按代码、市场、日期与来源写 index_daily_price。盘中剔除未收盘行，仅缺今日时保留历史并标明尚未发布。",["priceRow","snapshots","indexStore","sourceIndex"]),
  record("metric","指数成交量额","metric_projection.row_id → daily_metric.value","按指数、交易日和 metric = volume / amount 分行。手乘 100 为股，金额以元保留到分。按被选量额版本的整份日文档定位，不能借用其他价格版本。",["metricRow","activityStore","bound"])
];

// 近期与历史都可能在同一次更新中请求。call 对应下方接口示例，首单沿用相同分界。
const szRecentDays = 180;
const szDownload = {
  recent: {name:"深交所日 K", call:"recent"},
  history: {name:"国证指数", call:"history"},
  extra: {name:"东方财富", call:"extra"}
};
const indexGapNote = `只补缺日。深市近 ${szRecentDays} 个交易日用深交所，更早的价格用国证指数，成交量和成交额用东方财富。`;

for (const [id,code,name,english,base,lots] of [
  ["szse-dayk","399001","深证成指","Shenzhen Index",12500,285000000],
  ["chinext-dayk","399006","创业板指","ChiNext",2600,97000000]
]) {
  const points = [base-25, base+18, base-8, base-10, base];
  const open = base-5, high = base+12, low = base-18;
  const amount = lots*1500;
  registerSource({
    id, code, title:name+"日 K", feature:"overview/index", related:shIndex.related, instrument:"szse:"+code+":price",
    exchange:"深交所 · 国证", download:szDownload, refs:{recent:"R1d",history:"R1b",activity:"R2c"},
    read:shIndex.read, evidence:indexEvidence, stores:indexStorage, initial:"close",
    note:"近期与早期分段示例。旧版 R2b 成分量额不填补现行日 K。",
    calls:[
      example("recent","深交所 · 近期","GET https://www.szse.cn/api/market/ssjjhq/getHistoryData?cycleType=32&marketId=1&code="+code,
        JSON.stringify({code:"0",data:{code,name,picupdata:points.map((c,i)=>{
          const day=["08","09","10","11","14"][i];
          return ["2026-12-"+day,c-5,c,c-18,c+12,0,0,lots,amount];
        }),picdowndata:points.map((_,i)=>["2026-12-"+["08","09","10","11","14"][i],lots])}}).replaceAll("],[","],\n  ["),
        "只传周期、市场和代码。Referer 为深交所趋势页，带 X-Requested-With。没有起止日期参数。只截取本次缺口内的行。",["endpoint","transfer","candles"]),
      example("history","国证 · 早期价格","GET https://hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat?indexCode="+code+"&startDate=2025-12-15&endDate=2025-12-15&frequency=day",
        `{"code":200,"message":"","total":1,"data":{"indexCode":"${code}","indexName":"${name}","indexEName":"${english}",
"item":["timestamp","current","high","open","low","close","chg","percent","amount","volume","avg"],
"data":[["2025-12-15",${base-100},${base-89},${base-105},${base-119},{{old}},0,0,0,0,0]]}}`,
        "按连续缺日指定首尾。核对中英文名、11 列顺序、总数和倒序日期。取第 4、3、5、6 列作为开、高、低、收。",["szOld","parse"]),
      example("extra","东方财富 · 早期量额","GET https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=0."+code+"&fields1=f1,f2,f3,f4,f5&fields2=f51,f52,f53,f54,f55,f56,f57,f58&klt=101&fqt=0&beg=20251215&end=20251215",
        `{"rc":0,"data":{"code":"${code}","market":0,"name":"${name}","decimal":2,
"klines":["2025-12-15,${base-105},${base-100},${base-89},${base-119},{{oldvol}},{{oldamt}},0"]}}`,
        "仅补旧日成交量额。按日检查 8 个逗号分隔字段，F56、F57 分别为手、元。该响应的价格不参与官方价格发布。",["earlier","getActivity"])
    ],
    fields:[
      column("date","交易日","picupdata[i][0]","2026-12-14","","recent","price","必须与 picdowndata[i][0] 同日。按请求范围过滤，核对交易日和升序覆盖，剔除范围外盘中行。"),
      ...[["open","开盘",1,open],["high","最高",4,high],["low","最低",3,low],["close","收盘",2,base]].map(([k,label,i,v])=>
        column(k,label,"picupdata[i]["+i+"]",v,"点","recent","price","深交所四价须为正数且能精确到两位，最低 ≤ 开盘和收盘 ≤ 最高。按统一四位点值保存。")),
      ...[1,2,3,4].map(n=>column("prev"+n,"前"+n+"日收盘","picupdata[i−"+n+"][2]",points[4-n],"点","recent","price","由上海时区交易日历找前一条有效收盘，不能按自然日减。均线按实际周期取样。")),
      column("volume","成交量","picupdata[i][7]",lots,"手","recent","metric","对应下图 picdowndata[i][1] 必须等值。按十进制读科学计数，整手为正，乘 100 存股。"),
      column("amount","成交额","picupdata[i][8]",amount,"元","recent","metric","必须为正且精确到分。不能与市场全部 A 股成交额混用。"),
      column("old","早期收盘","data.data[i][5]",base-100+".1234","点","history","price","国证按四位点值保存，先检查行结构与倒序，转为交易日升序后逐日核对。"),
      column("oldvol","早期成交量","data.klines[i] · F56",lots-2000000,"手","extra","metric","校验代码、市场、名称、decimal 和精确日期覆盖。正整手转为股。"),
      column("oldamt","早期成交额","data.klines[i] · F57",amount-3000000000,"元","extra","metric","仅绑定国证价格覆盖的旧日。元精确到分，失败可留缺。")
    ].map(field => {
      // 两市共用本地日线字段。早期收盘和前序交易日也写入对应交易日的收盘列。
      const history = {old:"close", oldvol:"volume", oldamt:"amount"};
      const key = field.id.startsWith("prev") ? "close" : history[field.id] || field.id;
      return {...field, target:shIndex.fields.find(f => f.id === key).target};
    }),
    policy:[
      ["单次范围",`首次下载和日常更新都按缺日取数。${indexRange}。目标窗口末 ${szRecentDays} 个交易日用深交所。更早的区间按连续缺日请求国证价格，东方财富量额另查。`],
      ["请求间隔","同一指数的滚动响应单轮复用。手动价格通道串行，无额外固定间隔。深交所上、下图行数相等，最多 1,000 行。"],
      ...[2,4,5,6,7].map(i=>shIndex.policy[i])
    ],waits:sseRequest.waits,
    trial:{label:"单指数首次补缺，假定没有可重放的原件",cases:[
      ["近期散缺",1,`末 ${szRecentDays} 个交易日内哪怕缺 3 段，也共用一次滚动响应。`],
      ["早晚皆缺",5,"近期 1 次 + 早期 2 段国证价格 + 同两段东方财富量额。"],
      ["只缺旧量额",1,"早期价格齐全，仅一段连续旧日量额未齐。"],["全部已齐",0,"无需向外请求。"]
    ],note:"按首轮成功计，不含重试、其他指数或市场日报。"},
    flow:[
      step("window","切分历史窗口","calendar",`手动更新时固定收盘日和年限，${indexRange}。按交易日切成早期、近期，再分别核对已发布日期。`,["plan","policyIndex","window","years"]),
      step("request","按来源取缺段","send","近期每个代码取一份滚动日 K，早期价格按国证连续缺段。能完整重放的原件优先复用。",["batch","replay","fetch"],
        exception("retry","传输失败","只对可恢复错误按下列等待重发。证书、身份、拒绝访问或结构错误停止，不切换为第三方价格。",["retry","fetch"],"refresh")),
      step("check","逐日核对四价","check","滚动表每行 9 列，核对代码、简称、上下图日期、手数与金额。国证须校验字段表头。两段均对照交易日历。",["parse","candles","official"],
        exception("late","尾日迟到","若只缺目标末日，先继续独立任务，放锁后按等待表复查。中间断档、乱序或重复拒绝发布。",["wait","pending"],"time")),
      step("save","四指数一起发布","db","四个指数价格都通过后统一切换，保留来源精度和每行的原件定位。",["publish","indexStore"]),
      step("volume","单独补齐量额","bars","近期从相同的交易所原件重放，早期仅向东方财富取日期、成交手数和成交额。",["bound","earlier","normalize"],
        exception("partial","旧日缺项","旧日量额失败只记录缺项。官方价格可用，不借用国证成分量额，也不视为零。",["getActivity","activity"],"minusCircle","violet")),
      step("read","按版本读取","chart","价格、量额与均线按同一代码、交易日与绑定的发布版本读取。",["readPrice","readMetric","chart"])
    ]
  });
}


// 同一观察窗口下，指数比较两个收盘点位，市场比较当日额与此前均额。
const lookbacks = [
  ["day_5","5 日","2026-12-07"],["day_20","20 日","2026-11-16"],
  ["day_60","60 日","2026-09-11"],["year_1","近一年","2025-12-12"]
];
const overviewPriceQuery = id => "GET /api/index-series/"+encodeURIComponent(id)+"/view?snapshot_id={价格版本}&observation_id={首次观察}&formula_version={价格公式版本}&detail=overview";
const overviewAmountQuery = "GET /api/market-activity/cn-a-turnover/view?activity_id={量额版本}&observation_id={观察版本}&formula_version={量额公式版本}&anchor_date={日历锚点}&detail=overview";
const indexHistory = [
  ["sse-dayk","上证指数",[4000,3960,3900,3800]],["star-dayk","科创 50",[1200,1210,1150,1250]],
  ["szse-dayk","深证成指",[12370,12450,12000,11980]],["chinext-dayk","创业板指",[2610,2550,2450,2400]]
].map(([id,name,bases]) => ({id,name,bases,source:sourceList.find(s=>s.id===id)}));
const windowKey = (id,i) => id.split("-")[0]+"-base"+i;
registerSource({
  id:"overview-window",feature:"overview/index",title:"四指数 · 观察窗口",local:true,exchange:"本地总览",code:"日线比较",
  refs:{sh:"R1a",sz:"R1d / R1b"},see:[...indexHistory.map(x=>x.id),"market-daily"],
  note:"基准日和最新日属于同一价格版本。窗口日数按交易日计算，近一年按日历回退。",
  read:"总览为每个指数读取同版摘要和区间涨跌，切换观察窗口时直接选择已有结果。图上游标指向的某一天与首屏最新点位分开。",
  evidence:"按选中价格版本和首次观察标识，核对两日各自的 price_row、原始精度与逐行来源。早期深市基准可能取经核准的国证历史值。",
  calls:indexHistory.map(({id,name,source}) => example(id,name,overviewPriceQuery(source.instrument),
    "已发布日线 · 日期与收盘点位摘录\n"+lookbacks.map(([,label,date],i)=>date+"　"+label+"基准　{{"+windowKey(id,i)+"}}").reverse().join("\n")+
    "\n2026-12-14　最新收盘　"+(source.rows?.at(-1)[4] || source.fields.find(f=>f.id==="close").value),
    "摘录的是计算输入。页面读取 performance 下对应窗口的 value。首屏可见的小图即使只画部分日线，计算仍保留所需历史。",["overviewView","marketPerf","marketCard"])),
  fields:indexHistory.flatMap(({id,name,bases})=>lookbacks.map(([key,label,date],i)=>
    column(windowKey(id,i),name+" "+label+"基准","performance."+key+".input_ref → "+date+" close",bases[i],"点",id,"price",
      (key==="year_1"?"去年同日 2025-12-14 是周日，回退至此前最近的交易日。":"以收盘序列往前移 "+key.slice(4)+" 个交易日。")+"核对基准和当日的指数身份、价格版本、精度及原始行。"))),
  stores:[indexStorage[0]],
  trial:{label:"只统计本次总览读取向外部行情站发送的请求。",cases:[["打开首屏",0,"从本地已保存版本读取。"],["切换窗口",0,"选择同一批结果中的另一项，无需重新获取价格。"]],note:"需要新行情时另走按缺项更新。"},
  policy:[["一次读取","每个已保存的指数按版本取一次概况，含各窗口读数。命中本机缓存时复用。"],
    ["请求间隔","选择窗口不发送外部请求。行情更新的取数节奏和重试分市场处理。"],
    ["日期","5／20／60 日比较需要 6／21／61 个收盘样本。近一年取上年同月同日或此前最近交易日，闰日按上年当月天数截断。"]],
  flow:[
    step("select","确定价格版本","calendar","按指数身份选已保存价格版，校验首次观察和覆盖区间。",["overviewView","marketCard"]),
    step("request","取首屏摘要","db","用同一版总览结果提供收盘、单日与区间涨跌。图表缩放不会改变这组窗口。",["overviewView","apiPrice"],
      exception("retry","版本无效","丢弃归属不一致的结果，显示未保存或读取失败。不能从其他指数或版本凑样本。",["overviewView","overviewRead"])),
    step("base","选基准收盘","calendar","交易日窗口向前数指定期数。自然年窗口只往前找，不能借目标日之后的价格。",["marketPerf"],
      exception("short","历史不足","日数不足返回 insufficient_samples，一年前没有基准则为 missing_year_baseline。",["marketPerf"],"minusCircle","violet")),
    step("read","计算并展示","chart","最终收盘除以基准收盘，减一后乘一百，结果四舍五入到两位百分数。",["marketPerf","stockDayChange","marketCard"])
  ]
});

registerSource({
  id:"market-daily",title:"沪深北 A 股日报",feature:"overview/turnover",related:["overview/refresh"],
  exchange:"沪深北交易所",code:"cn-a-turnover",refs:{sh:"R3a",sz:"R3b",bj:"R3c"},
  markets:[["sh","沪市","sse"],["sz","深市","szse"],["bj","北市","bse"]],
  note:"三个市场分别核对。沪市旧表只演示历史分界，不与新表同日相加。",
  read:"本地 series_id = cn-a-turnover，取同一 activity_id 与 observation_id。按日期选行后汇总分项，不能拿某一指数的量额替代。",
  evidence:indexEvidence.replace("量额还要核对 publication_binding 指向的价格版。","三市合计独立于指数价格。按市场、日期及 locator 找回各自日报，核对原始分项和单位。"),
  calls:[
    example("sh","上交所 · 新表","GET https://query.sse.com.cn/commonQuery.do?sqlId=COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C&PRODUCT_CODE=01,02,03,11,17&type=inParams&SEARCH_DATE=2026-12-14",
      '{"result":[{"TRADE_DATE":"20261214","PRODUCT_CODE":"01","TRADE_AMT":"{{main}}"},\n{"TRADE_DATE":"20261214","PRODUCT_CODE":"03","TRADE_AMT":"{{star}}"}]}',
      "2021-12-27 起使用。按 TRADE_DATE 匹配，01 与 03 各一次，其他产品不进入合计。",["marketUrls","marketSh"]),
    example("old","上交所 · 旧表","GET https://query.sse.com.cn/commonQuery.do?searchDate=2021-12-24&sqlId=COMMON_SSE_SJ_GPSJ_CJGK_DAYCJGK_C&stockType=90",
      '{"result":[{"CAL_DATE":"2021-12-24","PRODUCT_TYPE":"1","TX_AMOUNT":"{{old}}"},\n{"CAL_DATE":"2021-12-24","PRODUCT_TYPE":"48","TX_AMOUNT":"{{oldstar}}"}]}',
      "截至 2021-12-24。校验每条 CAL_DATE 的日期部分，2019-07-22 起才要求 48。",["marketSh"]),
    example("sz","深交所","GET https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=1803_sczm&TABKEY=tab1&txtQueryDate=2026-12-14",
      '[{"metadata":{"catalogid":"1803_sczm","tabkey":"tab1","subname":"2026-12-14","cols":{"lbmc":"证券类别","cjje":"成交金额<br>(亿元)"}},"data":[{"lbmc":"主板A股","cjje":"{{szmain}}"},{"lbmc":"创业板A股","cjje":"{{growth}}"}]}]',
      "按元数据核对表、页签、日期和列名。2021-04-06 前加中小板，早期创业板也可能名为「创业板」。",["marketUrls","marketSz"]),
    example("bj","北交所","GET https://www.bse.cn/marketStatController/dailyReport.do?HQJSRQ=20261214",
      'null([{"rq":"20261214","xxzrlx":"2","hqcjje":"{{bj}}"}])',
      "只剥离固定 null(...) 外壳。校验全表日期、记录条数和唯一主记录。2021-11-15 之前不要求北市。",["marketBj"]),
    example("baseline","区间基线",overviewAmountQuery,
      '前五个交易日合计（元，依次列出）\n{{d5}} · {{d4}} · {{d3}} · {{d2}} · {{d1}}\n此前第 6～20 日各 {{p15}} 元\n第 21～60 日各 {{p40}} 元\n第 61～242 日各 {{p182}} 元',
      "前五日逐日列出，更早的交易日按相同金额分段简写。按项目日历，2025-12-12 至 2026-12-11 共 242 个交易日。页面读取对应窗口的比较值。",["marketRows","marketAvg"])
  ],
  fields:[
    ...[["main","沪市主板 A","01","5100.00"],["star","科创板","03","900.00"]].map(([id,name,k,v])=>
      column(id,name,"PRODUCT_CODE="+k+" · TRADE_AMT",v,"亿元","sh","parts","当日分项唯一，最多精确至 0.01 亿元。乘一亿后保存元。")),
    column("old","旧表主板","PRODUCT_TYPE=1 · TX_AMOUNT","3200.00","亿元","old","parts","检查旧版日期和类别，精度与新表相同。"),
    column("oldstar","旧表科创板","PRODUCT_TYPE=48 · TX_AMOUNT","500.00","亿元","old","parts","仅在科创板开市后计入，避免把开市前当成缺日。"),
    ...[["szmain","主板A股","4300.00"],["growth","创业板A股","2500.00"]].map(([id,name,v])=>
      column(id,name,"lbmc="+name+" · cjje",v,"亿元","sz","parts","先还原类别文字，再核对唯一性、千分位和两位小数。乘一亿转元。合并前另有中小板。")),
    column("bj","北市股票","xxzrlx=2 · hqcjje","12000000000.00","元","bj","parts","要求 rq 匹配，非负、最多到分。缺主记录或值为空按缺项处理，多条主记录拒绝。"),
    ...[[15,"第 6～20 日",12000],[40,"第 21～60 日",11500],[182,"第 61～242 日",11000]].map(([n,label,amount])=>
      column("p"+n,label+"每日额","daily → total.value",String(amount*1e8),"元","baseline","parts","以同一市场范围逐日核齐，示例该段 "+n+" 个交易日金额相同，不按自然日折算。")),
    ...[1,2,3,4,5].map(n=>column("d"+n,"前"+n+"日合计","components → total.value",String((13000+(3-n)*100)*1e8),"元","baseline","parts","使用该日应有市场的全部分项。仅在查询时汇总，选基准时排除观察日。"))
  ],
  stores:[
    record("parts","市场分项","metric_projection.row_id → daily_metric.id","instrument_id = cn-a-turnover。按 trade_date 取同日分项，metric 为市场加序号，例如 sse:0。按日文档的 locator 核对类别。daily_metric.value 已统一为元，unit 记录单位，空值看 missing_reason。"+storeStage+"沪深按 A 股板块将亿元换为元，2021-04-06 前深市还需计入中小板。北市只读股票日报，按市场分别存 market_turnover。",["activityStore","activitySnapshot","metricRow","marketRows","sourceTurnover"]),
    record("resume","已核实断点","state.revision → document → original_object","activity 域的 overview-daily/市场/交易日 保存尚可重放的原件引用。发布前复核 URL、指纹、日期与分项。断点不等于已发布的合计。",["marketCache","stateRead","origPool"]),
    record("version","日文档与发布","publication → publication_row → document","同日所有应有分项都可用时才提供完整合计。由选定 activity_id 读取相应版本，比较与全市场合计随查询计算。",["select","marketAvg","readMetric"])
  ],
  policy:[
    ["单次范围","一站一天一份。按实际日历剔除已完成和可复用资料，站内从新到旧串行，站间可并行。"],
    ["请求间隔","单日不预等。连续两次日请求起点通常至少相隔 0.35 秒。深市待取超过 45 份时改为 1.2 秒，每 40 份后下一次留 8 秒。"],
    ["传输","单份最多 64 KiB。多日复用连接时连接 7 秒、读 20 秒，单日独立连接超时 15 秒，传输时限 60 秒。"],
    ["重试","单日或合法空表短试 0.5、1.5、3 秒。批量连接故障可再等 30、120、300、900、1,800 秒。429 需可解析 Retry-After，单次通道上限 30 秒，批量 1,800 秒，取与基础等待的较大值。"],
    ["停止","日期错误、类别重复、拒绝访问或结构不符直接失败。目标日仍未发布才进入收盘等待，历史空报不能当作有效零值。"]
  ],
  trial:{label:"全部市场当日应开，扣除已核实断点",cases:[
    ["整周都缺",15,"5 个交易日 × 3 站 = 15 份。"],["缺两市一天",2,"两站各查 1 次。"],["北市开市前",2,"1 个沪深交易日 × 2 站。"],["全已核实",0,"只读本地发布或重放断点。"]
  ],note:"站间并行会缩短等待，不减少请求数。此处不计重试。"},
  flow:[
    step("window","按市场展开日历","calendar","交易日按市场计算，早于北市开市日的合计仅含沪深，沪深内部还需按制度变更日拆分。",["marketBj","marketRows"]),
    step("cache","核对缺少的日报","search","先查已发布的日期和可重放断点。同一站、同一天、同一地址的原件需再次校验。",["marketFlow","marketCache"],
      exception("reuse","本地复用","校验过的原件直接重放，损坏的断点不能视为已完成。",["marketCache"],"skip","teal")),
    step("request","分站逐日请求","send","各站独立排队。每站只给一份日报安排一次首发，优先最近缺日。北市日常更新不再每次预等一分钟。",["marketNet","marketFlow"],
      exception("retry","断线或空表","只重发原站原日。合法空表走短重试，批量断线有延长等待。某站失败时已核实的其他日期可留作断点。",["retry","marketNet"],"refresh")),
    step("check","匹配日期和类别","check","解析沪市新旧表、深市类别和北市唯一主记录。排除 B 股、基金、债券与回购。",["marketSh","marketSz","marketBj"],
      exception("late","末日迟到",shIndex.policy[6][1],["wait","marketFlow"],"time")),
    step("save","分项转元并留证","db","沪深亿元乘一亿，北市为元。保存定位符、来源及原件，校验通过才发布。",["normalize","marketCache","activityStore"]),
    step("read","汇总和比较","chart","应有分项齐全才按元相加。按所选观察区间计算此前均值，观察日不参加基线。",["marketRows","marketAvg","marketCard"],
      exception("missing","分项未齐","不能用指数成交额或零补齐；当日无完整值还会影响包含该日的比较窗口。",["marketRows","marketAvg"],"minusCircle","violet"))
  ]
});

registerSource({
  id:"overview-run",feature:"overview/refresh",title:"总览按缺项更新",exchange:"本机服务",code:"更新进度",
  refs:{index:"R1a / R1b / R1d",volume:"R2a / R2c",market:"R3a–c"},local:true,storageTag:"本机",
  see:["sse-dayk","star-dayk","szse-dayk","chinext-dayk","market-daily"],
  read:"按本次请求号查同一运行实例与配置，核对 state、stage 和 results。轮询不会再提交更新。",
  evidence:"外层总览进度在服务进程里。各项已发布版本、原件和三市日报断点才是重启后可核对的持久资料。重启后没有原进度时保留未知，不能凭最新行情推断原单成功。",
  note:"请求号和进度均为示意，未触发任何更新。",
  calls:[
    example("start","确认更新","POST /api/overview-update/run\nX-Wolf-Request-Id: {{id}}\n{}",
      '{"request_id":"{{id}}","state":"running","stage":"正在检查本地数据","results":[]}',
      "用户点击后在当前标签页先保留请求号。此处节选关联条件，真实操作还会核对实例与配置。",["summaryClient","summaryJob"]),
    example("progress","查询原单","GET /api/overview-update/run?request_id={{id}}",
      '{"state":"{{state}}","stage":"正在核对上证指数量额","results":[{"name":"四指数行情","state":"success","updated_dates":["2026-12-11","2026-12-14"],"message":"补齐 {{count}} 个交易日，2026-12-11 至 2026-12-14"}]}',
      "四指数行情作为一个结果项，另有四项指数量额和一项三市成交额。任务进行中可以先返回已结束分项。",["manual","summaryUI"])
  ],
  fields:[
    column("count","补齐交易日","results[].updated_dates",2,"日","progress","prices","示例只计四指数价格结果中的更新日期数。不是四倍的行数，也不是外部请求次数。"),
    column("state","任务状态","state","running","","progress","session","先验 request_id、instance_id 与 config_id。找不到当前实例的关联记录会返回 unknown，不能当作失败后自动重发。"),
    column("id","请求号","request_id","demo-overview","","start","session","同一身份的重复提交沿用首份回执，有另一单在运行时拒绝新单。")
  ],
  stores:[
    {...record("session","原单进度","当前标签页请求号 → 服务进程 _rows","刷新页面只查原单。普通查询和展示等任务结束后才热更新，保留实例和进度。金融计算、下载、清洗和写库沿用启动时的代码。进度只在内存中，重启服务后可能查不到。",["summaryUI","summaryJob","hotReload","pinnedSources"]),tag:"内存"},
    record("prices","补齐日期的依据","publication_row · price_row.trade_date","按更新计划与实际发布版核对四指数日期。量额另有 daily_metric，日报断点在 activity 域 state，不能用数据库总行数反推一次请求的进度。",["publish","marketCache","activityStore"])
  ],
  policy:[
    ["提交与查询","确认只发一次本地 POST。原单查询走 GET，8 秒超时，外部请求按各来源缺口另计。"],
    ["查询节奏","进度变化后 0.8 秒，未变时翻倍。展开最高 3 秒，收起 5～30 秒。页面隐藏时暂停轮询，查询异常 5 秒后再查。"],
    ["收盘数据迟到",shIndex.policy[6][1]],["结果不明","只查原号。服务停止后，重新确认更新才能按新计划重查未完成部分。"],
    ["重读行情","进度没有变化就不重复绘制。运行中已返回至少 5 个结果且至少 1 项更新成功时，提前重读一次。任务明确结束后再读取已保存的行情。"]
  ],
  trial:{label:"只计算本地提交和查询",cases:[["提交后查两次",3,"1 次提交 + 2 次查询。"],["只看一次",1,"只发一次原单查询。"],["隐藏中",0,"暂停轮询，已受理任务仍可运行。"]],note:"不代表交易所请求数，各站另有试算。"},
  flow:[
    step("request","手动开始更新","send","点击「开始更新」后，当前标签页记住请求号，只提交一次。服务检查写入范围、实例和配置。同一请求号沿用原回执，同时只运行一个总览任务。",["summaryJob","summaryUI"],
      exception("retry","回执不明","刷新页面只用原请求号查询进度，不会重复提交。服务重启后若查不到进度，先重读本地数据，再手动发起新任务。",["summaryClient","summaryJob"])),
    step("window","确定交易日范围","calendar",`${indexRange}。${indexWindow} 本次任务的截止日不随等待时间推移。`,["window","years","policyIndex"]),
    step("cache","逐日查缺","search","对照交易日历，分别检查四个指数的价格、配套量额和各市场日报。先跳过已完整发布的日期，再校验能重放的原件和日报断点。全部齐备时无需向外部请求。",["gaps","batch","replay","marketCache"]),
    step("price","补四指数价格","candle",`沪市每个指数按连续缺日分段请求。深市近 ${szRecentDays} 个交易日内，同一指数一轮共用一份深交所响应，更早的缺段向国证指数请求。四个指数全部通过校验才一起发布新价格。`,["plan","manual","publish"],
      exception("late","价格未齐","仅目标收盘日迟到时释放写锁，先查独立的三市日报，稍后再查缺日。价格更新失败则保留旧版，跳过四项指数量额，三市日报仍可单独核对。",["manual","wait"],"time")),
    step("activity","核对成交量和成交额","bars","价格补齐或本来就齐时，逐个指数核对交易日和价格版本。沪市与深市近期复用日 K 原件，深市早期国证价格对应的缺失量额才向东方财富补取。缺值保留为空，已发布的价格仍可查看。",["activity","bound","earlier"]),
    step("market","补三市日报","exchange","只查各市场仍缺的交易日。各站可同时下载，同一站从新到旧逐日请求。已核实的日报保留断点，下次可复用。当天应有分项全部齐全才显示合计。",["marketFlow","marketCache","marketRows"]),
    step("read","重读本地结果","chart","分别记录四指数行情、四项指数量额和三市成交额的结果。「补齐交易日」只数价格补齐的不同日期。任一分项失败时提示未全部更新，其他已保存结果仍可使用。",["summaryJob","summaryUI","loader"])
  ]
});


// 个股通用资料以 stock-lookup-v1 域的键寻址。键名与物理表名分栏展示。
const stockWaits = [0.5,1,2,4];
const stockFailures = [
  ["短暂失败","共用 SourceRequests 的调用最多 5 次发送（含首发）。临时网络故障按 0.5、1、2、4 秒退避。手动单日目标收盘的合法空表与网络错误共用次数。"],
  ["限流和暂停","429 缺有效等待值或服务端要求超过 30 秒时暂停该站。连续 5 次连接失败会暂停对应通道，冷却 8 秒后按规则限次探测。错码、错日、字段异常不能当作网络失败补发。"]
];
const stockTransport = "同一主机串行，普通成功请求无额外固定间隔。直连默认连接或空闲读 10 秒，总传输时限 90 秒。";
const stockProof = "在 state 里用 domain_id = stock-lookup-v1 和业务键找 revision，再按 document.id 及 node / node_edge 还原资料。用版本内的来源引用核对地址、证券、期间与指纹。有关联的原件可由 document_original、original_object 核对，原件内容在库外。";
function stockRecord(id,name,key,locate,links) {
  return record(id,name,"state.key = "+key+" → document",locate,[...links,"stockRepo","stateRead"]);
}
const priceRecords = [
  stockRecord("price","已核实日线","price-segment:{证券}:{口径}:…","按实际成交日定位 rows[].date 和 open / high / low / close / volume / amount。price-gap:{证券} 另记未齐日期和底版。当前页可合并通过校验的分段。",["stockWindow","stockProgress"]),
  stockRecord("history","已发布历史","api-prices:{证券}","整段核齐后切换。回看限已发布口径，不拿当前新分段填以前的页面。日、周、月图和均线随查询生成。",["stockPriceHistory","stockPage"]),
  stockRecord("capital","交易所总股数","api-total-shares:{证券}:{日期}","核对股票和实际收盘日后取 shares（股）。保留来源精度。不能把流通股、旧股本或市值倒推值替代当日合计。",["stockValuation","stockShares"])
];
const financialStore = stockRecord("fin","财报版本","api-finance:{证券}","按公司、报告期和披露版选合并资料，字段分别记值、期间和依据。api-links:{证券} 提供报告公示链接。估值与单季拆分在读取时完成。",["stockFinance","stockRelease"]);
const stockReadRule = "GET 查询只读本地。按实际交易日取不复权有效收盘，当前页和自选优先已核实的最新目标日成交，后续订单失败也保留该日收盘。回看只用发布版及观察时点已公开的资料。";
const moneyFields = [
  ["open","开盘","ks","jrkp","9.90"],["high","最高","zg","drzd","10.30"],["low","最低","zd","drzx","9.60"],
  ["close","收盘价","ss","jrsp","10.00"],["volume","成交量","cjgs","cjl","2600000"],["amount","成交额","cjje","cjje","26260000"]
];
const priceRules = [
  "四价均为正，最低 ≤ 开盘和收盘 ≤ 最高。按未复权原价计算。",
  "成交量必须非负，换算后为整数股。只有有成交的日线参与走势和收盘选择。",
  "金额非负，按元保存。停牌和意外缺口分开处理。"
];
const priceProblem = exception("retry","暂停或重试","按实际发出的请求计数。临时断连仅重发同一请求，错误响应不得发布。保留已核实分段和原版本。",["stockNet","stockSave"],"refresh");

// 按市场复用合成序列，短片段只需前收，均线使用完整窗口。
function addStockHistory(source, sid) {
  const days = ["11-17","11-18","11-19","11-20","11-23","11-24","11-25","11-26","11-27","11-30",
    "12-01","12-02","12-03","12-04","12-07","12-08","12-09","12-10","12-11","12-14"];
  const keys = [...Array(15).fill("earlier"),"ago4","ago3","ago2","prev","close"];
  const rows = days.map((day,i) => '  {"end":"2026-'+day+'","close":"{{'+keys[i]+'}}"}');
  source.calls.push(example("series","连续收盘","GET /api/stocks/"+sid+"/research",
    '{"prices":{"daily":[\n'+rows.join(",\n")+'\n]}}',
    "本地读取同一证券、同一口径的 20 根有效日线，合成序列前 15 个收盘价相同。对应交易所字段见本组行情示例。每个价格独立核验。",
    ["stockPriceHistory","stockDayChange","stockAverage"]));
  const raw = source.fields.find(f=>f.id==="close").raw;
  for (const [id,name,position,value] of [
    ["prev","前收盘价","18","10.30"],["ago2","12-10 收盘","17","10.20"],["ago3","12-09 收盘","16","10.10"],
    ["ago4","12-08 收盘","15","9.80"],["earlier","前段每次收盘","0…14","10.00"]
  ]) source.fields.push(column(id,name,"prices.daily["+position+"].close",value,"元","series","price",
    "原字段为 "+raw+"。只累计成交量为正的有效记录。遇到意外缺日会重新积累样本，停牌与数据缺口分开判断。"));
}
// 保留目录、页数、查询回显和单位，能独立重放深交所两种报表的校验。
function stockReportSample(catalog, date, values) {
  const conditions = {txtDMorJC:"000001",txtBeginDate:date,txtHistoryMaxDate:"2024-12-31"};
  if (catalog==="1815_stock_snapshot") conditions.txtEndDate = date;
  return JSON.stringify([{
    metadata:{catalogid:catalog,tabkey:"tab1",recordcount:1,pageno:1,pagecount:1,
      cols:{jyrq:"交易日期",zqdm:"证券代码",ks:"开盘",zg:"最高",zd:"最低",ss:"今收",cjgs:"成交量(万股)",cjje:"成交金额(万元)"},
      conditions:Object.entries(conditions).map(([name,defaultValue])=>({name,defaultValue})),footer:"所有交易方式合计"},
    data:[{zqdm:conditions.txtDMorJC,jyrq:date,...values}]
  }]);
}
const stockSZ = sourceList.find(s=>s.id==="szse-stock");
const sza = "GET https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=";
const szb = "&TABKEY=tab1&txtDMorJC=000001&txtBeginDate=";
function reportCall(table,name,fields,notes) {
  return example(table,name,"GET https://api.mairuiapi.com/hsstock/financial/"+table+"/000001.SZ/{本地证书}?st=20250101&et=20251231",
    '[{"jzrq":"2025-12-31","plrq":"2026-03-25",'+fields+'}]', notes,["stockMairui","stockTable"]);
}
Object.assign(stockSZ,{
  date:"2026-12-14",initial:"close",waits:stockWaits,read:stockReadRule, evidence:stockProof, stores:[...priceRecords,financialStore],
  note:"同一证券的独立输入。年报取同一合成报告期。证书位置只用占位符。",
  see:["sse-stock","bse-stock","finance","filings"],
  calls:[
    example("price","现行行情",sza+"1815_stock_snapshot"+szb+"2026-12-14&txtEndDate=2026-12-14",
      stockReportSample("1815_stock_snapshot","2026-12-14",{ks:"{{open}}",zg:"{{high}}",zd:"{{low}}",ss:"{{close}}",cjgs:"{{volume}}",cjje:"{{amount}}"}),
      "现行表股票栏。核对回显条件、字段单位与归档日，查询范围最多五个自然日。量额为所有交易方式合计。",["stockReports","stockSzRow"]),
    example("archive","逐日归档",sza+"1815_stock"+szb+"2023-12-18",
      stockReportSample("1815_stock","2023-12-18",{ks:"8.80",zg:"9.00",zd:"8.50",ss:"{{past}}",cjgs:"150.00",cjje:"1320.00"}),
      "假设此日位于归档区。一次只传开始日，不带 txtEndDate。真实分界以官网回显为准。",["stockRouting","stockReports"]),
    example("shares","股本快照","GET https://www.szse.cn/api/report/index/stockKeyIndexGeneralization?secCode=000001",
      '{"code":"0","lastDate":"2026-12-14","data":[{"secCode":"000001","now_zgb":"{{shares}}"}]}',
      "仅接受唯一一条当前证券的 now_zgb。lastDate 早于目标收盘日时，个股页记为未完成。只有数据控制台在当日且次数允许时按 5、15、30、60 分钟复查。",["stockShares","stockJob","jobRecheck"]),
    reportCall("income","利润表",'"gsmgsyzzdjlr":{{parent}},"yysr":{{sales}}',"归母净利润和营业收入来自利润表。此例直接使用完整年报。"),
    reportCall("balance","资产负债表",'"gsmgdqsyhj":{{equity}}',"期末归母权益需核清普通股权益范围。例中无其他权益工具。")
  ],
  policy:[
    ["一次多少","现行表每段最多五个自然日，归档表按天。股本按一股一日核对，财报按公司、报表和期间分开取。"],
    ["间隔与时限",stockTransport+" 单股股本发送次数上限 5。"],
    ...stockFailures,["财务与公告","利润表、资产负债表按麦蕊通道逐次计数。深市公司公告每页 50 条，不套用 ETF 页长。"]
  ],
  trial:{label:"仅试算行情，分界已核实，无重试或可重放原件",cases:[
    ["现行五日",1,"同一现行表、连续五个自然日内的一段缺口。"],["归档五日",5,"归档区五个缺少的交易日逐日取。"],
    ["跨分界",3,"现行一段 + 归档两日，共三次。"],["均可复用",0,"复核已存分段和原件。"]
  ],note:"不含股本、公告与财务。分界移动时要按已核实的回执重排。"}
});
stockSZ.fields.forEach((f,i)=>{
  f.call = ["price","price","shares","income","balance","income"][i];
  f.store = ["price","price","capital","fin","fin","fin"][i];
  f.value = i ? stockSZ.rows[0][i] : "2026-12-14";
});
stockSZ.fields.push(...moneyFields.filter(([key])=>key!=="close").map(([k,name,raw,,v])=>{
  const qty = k==="volume" || k==="amount";
  return column(k,name,raw,qty ? (+v/1e4).toFixed(2) : v,qty ? (k==="volume" ? "万股" : "万元") : "元","price","price",
    qty ? "仅保留原表两位精度。乘 10,000 还原为股或元。"+priceRules[k==="volume" ? 1 : 2] : priceRules[0]);
}),column("past","归档收盘","ss","8.90","元","archive","history","按回显边界确认交易日在归档范围，原件校验后才可接续。"));
addStockHistory(stockSZ, "000001.SZ");
stockSZ.flow.splice(1,0,step("request","选择交易所报表","send","优先重放同口径原件，先看分界是否有效。现行表和归档表分别安排请求。旧图表量额不能续接当前报表。",["stockReports","stockRouting"],priceProblem));


for (const sh of [true,false]) {
  const code = sh ? "600000" : "920001";
  const pLink = sh ? "stockShPrice" : "stockBjPrice";
  const cLink = sh ? "stockShShares" : "stockBjShares";
  const priceCall = sh ? example("price","上交所日 K",
    "GET https://yunhq.sse.com.cn:32042/v1/sh1/dayk/"+code+"?begin=20261214&end=20261214&period=day&select=date,open,high,low,close,volume,amount",
    `{"code":"${code}","begin":0,"end":1,"total":1,"kline":[[20261214,{{open}},{{high}},{{low}},{{close}},{{volume}},{{amount}}]]}`,
    "按连续缺段传首尾日。按该股日 K 的股和元读取。这里不能套用沪市指数的手数规则，日 K 量额与所有交易方式合计是否一致仍待核。",[pLink,"stockWindow"])
    : example("price","北交所日 K",
      "GET https://www.bse.cn/companyEchartsController/getKLine/list/"+code+".do?begin=20261214&end=20261214&type=dayKline&xxfcbj=2&callback=wolfBars",
      `wolfBars({"status":0,"data":[{"jsrq":"20261214","zqdm":"${code}","jrkp":{{open}},"drzd":{{high}},"drzx":{{low}},"jrsp":{{close}},"cjl":{{volume}},"cjje":{{amount}}}]})`,
      "首次用 begin=0、end=-1。示例为续补一天的响应节选，北交所可能同时返回历史。核验固定回调、证券及换码关系后，按 jsrq 只选允许补入的缺日。",["stockBjRange",pLink,"stockWindow"]);
  const capCall = sh ? example("shares","上交所股本结构",
    "GET https://query.sse.com.cn/commonQuery.do?sqlId=COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GBJG_C&isPagination=false&COMPANY_CODE="+code,
    `{"result":[{"COMPANY_CODE":"${code}","TRADE_DATE":"20261214","TOTAL_DOMESTIC_VOL":"{{shares}}"}]}`,
    "result 须唯一，证券与 TRADE_DATE 相符。取境内上市股票合计，排除境外 H 股。B 股与存托凭证都明确为零时才有旧接口的 A 股小计。",[cLink])
    : example("shares","北交所证券信息",
      "GET https://www.bse.cn/nqxxController/nqxxInfo.do?xxzqdm="+code+"&xxfcbj%5B%5D=2&callback=wolfInfo",
      `wolfInfo([{"xxzqdm":"${code}","xxjsrq":"20261214","xxzgb":{{shares}}}])`,
      "仅接受 wolfInfo(...) 包裹。去除单独的旧代码标识后，必须剩一条证券记录，且 xxjsrq 与收盘日相符。",[cLink]);
  const news = sh ? "按缺口从新到旧取数。对同一地址去重，连续分段失败达到 3 次会止住该轮尝试。"
    : "首次取整段。后续复用同口径分段和原件，仍缺时按最近一段缺日传首尾日期。用一份响应核对本次所有获准缺日，已存行情不覆盖。";
  const stockMarket = registerSource({
    id:sh?"sse-stock":"bse-stock",feature:"stock-query/stock-chart",related:["stock-query/market-cap","stock-query/valuation","stock-query/download","data-console/history"],
    title:sh?"沪市个股日 K 与股本":"北市个股日 K 与股本",exchange:sh?"上海证券交易所":"北京证券交易所",code,
    refs:{price:sh?"R4b":"R4c",shares:"R5b"},guide:"stock-three-year-price-sources",note:"代码仅说明市场格式，数值均为独立合成输入。",
    read:stockReadRule,evidence:stockProof,waits:stockWaits,initial:"close",see:["szse-stock","finance","stock-job"],
    calls:[priceCall,capCall],
    fields:[
      column("date","收盘日",sh?"kline[i][0]":"jsrq","20261214","","price","price","解析八位日期，核对目标范围与升序，拒绝重复。停牌与缺日分别判断。"),
      ...moneyFields.map(([key,name,,bj,value],i)=>column(key,name,sh?"kline[i]["+(i+1)+"]":bj,value,i===4?"股":"元","price","price",priceRules[Math.max(0,i-3)])),
      column("shares","总股本",sh?"TOTAL_DOMESTIC_VOL":"xxzgb",sh?"35000":"250000000",sh?"万股":"股","shares","capital",
        (sh?"万股乘 10,000。":"直接以股读取。")+"要求正整数，与同股当日未复权收盘相乘。")
    ],
    stores:priceRecords,policy:[["单次范围",news+" 单份行情最多 2 MiB，股本一次一只。"],["请求间隔",stockTransport],...stockFailures],
    trial:{label:"只计行情，不含股本、换码、公告与重试",cases:sh?
      [["一段缺日",1,"一段连续缺口。"],["间隔两段",2,"两段分别传首尾日。"],["可复用",0,"已存同口径记录。"]]:
      [["首次取数",1,"一份全段日 K。"],["重放可补",0,"已有原件可核验。"],["已有仍缺",1,"请求最近缺段，返回后仍未核实的交易日继续标缺。"],["已齐",0,"无须重新请求。"]],
      note:news},
    flow:[
      step("window","冻结行情范围","calendar","按交易所、上市日、停牌依据和配置年限查缺。不能以缺行推断停牌。",["stockWindow",pLink]),
      step("request","取得日 K","send",news,[pLink,"stockSave"],priceProblem),
      step("check","校验日线","check",priceCall.note+" 确认身份、四价关系和量额后才接收。",[pLink,"stockCheck"],
        exception("partial","仍有缺日","保留分段和缺口记录。当前页能用新收盘；未齐的周月周期不汇总，缺日会打断前收与均线。",["stockProgress","stockPriceHistory"],"minusCircle","violet")),
      step("capital","匹配股本","bars",capCall.note,[cLink,"stockValuation"],
        exception("different","快照错日","该日总市值与估值缺失，已有报价可独立读取。",[cLink,"stockValuation"])),
      step("save","保存分段与版本","db","先登记价格分段及原件位置，核齐后切换发布版。历史视图只读对应发布。",["stockProgress","stockPage"]),
      step("read","计算页面读数","chart","市值用同日收盘乘以同日股数。PE、PB、PS 的财报分母分别查证，同行表口径另列。",["stockValuation","stockQuote","stockCards"])
    ]
  });
  addStockHistory(stockMarket,code+(sh?".SH":".BJ"));
}

registerSource({
  id:"business",feature:"stock-query/business",title:"经营分析 · 收入构成",exchange:"同花顺与东方财富",code:"F10",
  refs:{business:"经营分析 · 12-02"},guide:"stock-query-business-sources",initial:"income",read:"按证券选最近可用的季报、中报、三季报或年报，再选产品、行业或地区。同一维度整组使用同一来源。",
  note:"例中主来源给出产品，已配置的补充来源提供缺少的地区。两者不按行相加。",
  evidence:"先查 api-f10-business 里相应报告的 sources、receipts 和 report.version。按维度找来源、URL、period、observed、original_sha256，再对照 api-f10-response:{证券}:{地址摘要}:{指纹} 的 body，核对原单位和占比。",waits:stockWaits,
  calls:[
    example("ths","同花顺 · 主来源","GET https://basic.10jqka.com.cn/basicapi/operate/index/v1/product_index_query/?code=000001&market=33&type=stock&account=1&timeField=date&analysisTypes=product,area,industry&sortIndex=income&currency=CNY&level=1&expands=product_introduction&locale=zh_CN&date=2026-06-30",
      '{"status_code":0,"data":[{"analysis_type":"product","time_operate_index_item_list":[{"time":"2026-06-30","index_total_list":[{"index_id":"income","index_total":"{{total}}","index_unit":"万元"}],"product_index_item_list":[{"level":1,"product_name":"{{product}}","index_analysis_list":[{"index_id":"income","index_value":"{{income}}","index_unit":"万元","index_currency":"CNY","account":"{{ratio}}"}]}]}]}]}',
      "沪、深、北市场参数分别为 17、33、151。一次查一家的一期，三种维度同取。",["bizFlow","bizReceipt"]),
    example("em","东方财富 · 补维度","GET https://emweb.securities.eastmoney.com/PC_HSF10/BusinessAnalysis/PageAjax?code=SZ000001",
      '{"zygcfx":[{"SECUCODE":"000001.SZ","SECURITY_CODE":"000001","REPORT_DATE":"2026-06-30","MAINOP_TYPE":"3","ITEM_NAME":"示例地区","MAIN_BUSINESS_INCOME":{{region}},"MBI_RATIO":{{share}}}]}',
      "已配置时每轮共用一次。1、2、3 对应行业、产品、地区；先核证券双代码及报告期。",["bizReceipt","bizFlow"])
  ],
  fields:[
    column("product","一级分项","product_name","示例产品","","ths","lines","识别 product、industry、area。只接收一级分项，名称去空白且长度合规。"),
    column("income","分项收入","income.index_value",36000,"万元","ths","lines","只认人民币的元、万元、亿元，移 0、4、8 位转为元。"),
    column("ratio","产品占比","income.account","0.60","","ths","lines","原始比例乘 100 为百分数。抵销或抵消行不显示占比，空值不从金额反推。"),
    column("total","维度合计","index_total_list → index_total",60000,"万元","ths","lines","按该维度自身单位换为元。只有总数时不捏造分项。"),
    column("region","地区收入","MAIN_BUSINESS_INCOME",120000000,"元","em","receipt","仅补主来源本次缺失的维度，核对报告期、股票、分类和分项名称。"),
    column("share","地区占比","MBI_RATIO","0.2","","em","receipt","占比为小数，转百分数。不能跨批用产品总数重算。")
  ],
  policy:[["范围","四类最新报告期按新到旧处理，每期同花顺一份。若已配置，东方财富每轮共用一份；同类早期报告补查另计。"],
    ["间隔与时限","同主机串行。经营接口总传输限 15 秒，正文及解压后各最多 2 MiB。"],...stockFailures],
  trial:{label:"本次需核对的报告期，假设无旧期补查",cases:[["主源四期",4,"仅同花顺，逐期 1 份。"],["双来源四期",5,"4 份同花顺 + 1 份共用的东方财富。"],["浏览已存",0,"查询本地已经保存的资料。"]],note:"只算经营接口，不含重试和公告。"},
  stores:[
    stockRecord("lines","收入分项","api-f10-business:{证券}","按报告类型、period 和维度读 report.lines 的 name、amount、pct。合计独立保留在 source_totals。",["bizSave","bizUse"]),
    stockRecord("receipt","原件与维度","api-f10-response:{证券}:{地址摘要}:{指纹}","响应正文保存为 body。业务记录中的 receipts 逐来源保留 URL、时间、指纹及分项。核对 sources 的维度归属后再追索对应记录。",["bizReceipt","bizSave"])
  ],
  flow:[
    step("period","选报告期","calendar","按截至日排最近的年度、半年度、第一和第三季度报告期。仅浏览时直接读本地。",["bizFlow","bizSave"]),
    step("request","分期请求收入","send","同花顺查一级收入，已配置的东方财富共用一份多期返回。",["bizFlow","bizReceipt"],priceProblem),
    step("check","核对期间和单位","check","仅保留目标期、目标公司与明确币种单位的收入。分项金额和原始占比分开保留。",["bizReceipt"],
      exception("alternate","维度缺少","当前主来源有整组就采用，缺的维度再看备用响应或同股同期间的旧依据。分项不能跨来源拼接。",["bizUse","bizFlow"],"skip","teal")),
    step("save","按报告版保存","db","同类本期无分项时可检查较早同类报告，保留实际报告期，不把旧值记为新期。",["bizSave","bizFlow"]),
    step("read","分维度展示","pie","金额换成亿元，占比按来源比例。银行业务分部和净收入适用独立规则，不能套用普通制造业分组。",["bizUI","bizUse"])
  ]
});

const peerNames = ["示例公司","示例乙","示例丙","示例丁","示例戊"];
const peerCode = index => String(index+1).padStart(6,"0");
const peerTable = `<title>示例公司(000001) · 行业分类</title>
<p class="threecate">示例一级--示例二级--{{sector}}（共 5 家）</p>
<a targ="hy3_1">2026-09-30</a>
<table id="hy3_table_1">
${peerNames.map((name,i)=>"<tr><td>"+peerCode(i)+"</td><td>"+name+"</td></tr>").join("\n")}
</table>`;
function peerResponse(key,channel,unit,value) {
  const median = key==="pe_ttm"?"{{median}}":Number((value*.9).toFixed(4));
  const values = ["{{"+key+"}}",Number((value*1.25).toFixed(4)),median,Number((value*.8).toFixed(4)),Number((value*.7).toFixed(4))];
  const detail = peerNames.map((name,i) => ({code:peerCode(i),market_id:33,name,value:values[i],rank:i ? (i===1 ? 1 : i+1) : "{{rank}}"}));
  const that = channel==="finance" ? {id:"2026-09-30"} : {name:"2026-12-14"};
  const rank = {index:{key,unit},version:{that},that:detail[0],industry:{name:"{{sector}}",market_id:33,
    code:"DEMO",total:detail.length,median_value:median},detail};
  return JSON.stringify({status_code:0,data:{rank}}).replace(/"({{(?!sector)[\w_]+}})"/g,"$1");
}
const peerFields = [
  ["market_value","总市值","quote","元",4500000000],
  ["change_rate_5_days","近 5 日涨幅","iwencai","%",3.25],
  ["pe_ttm","市盈率 TTM","quote","倍",18],
  ["operating_income_total","营业总收入","finance","元",1200000000],
  ["parent_holder_net_profit","归母净利润","finance","元",85000000],
  ["index_weighted_avg_roe","加权 ROE","finance","%",7.65]
];
registerSource({
  id:"peers",feature:"stock-query/peers",related:["stock-query/valuation"],title:"行业对比 · 六项指标",
  exchange:"同花顺 F10",code:"三级行业",refs:{members:"R18a",values:"R18b"},guide:"个股行业对比已确认的f10来源与方案",
  note:"同一代表股、同一三级行业的示意。排名和中位数保留原值。",
  read:"按 peers.path 选三级行业，按 metrics[].key 定位指标，再用成员的 source_id 对齐数据行。行情取交易日，财务取报告期。",waits:stockWaits,
  evidence:"先锁定行业及名单版本和批次日期。行情在 stock_peer_quote_current 的 batch 与 source_files 按 fingerprint 核对；财务按 f10-finance 的 sources 和 document_original 核对，不用当天新名单解释旧批次。",
  calls:[
    example("members","三级行业名单","GET https://basic.10jqka.com.cn/000001/field.html",
      peerTable,
      "按代表股核实页面标题及三级行业表。名称、行业、表期与目录身份分别留存。",["peerMember","peerJob"]),
    ...peerFields.map(([key,name,channel,unit,value])=>example(key,name,"GET https://basic.10jqka.com.cn/basicapi/index/industry/detail?code=000001&index="+key+"&source="+channel,
      peerResponse(key,channel,unit,value),
      "按代表股和一个指标返回整个行业。示例保留 5 名成员，rank.that 与明细本股的读数和排名必须一致。",["peerInput","peerJob"])),
    example("job","同行任务状态","POST /api/stocks/000001.SZ/peer-download\nX-Wolf-Request-Id: demo-peer-1\n{}\nGET /api/stocks/000001.SZ/peer-status",
      '{"requested_id":"000001.SZ","as_of":"2026-12-14","enabled":true,"active":{{active}},"note":"正在获取同花顺 F10 同行数据","request_id":"demo-peer-1"}',
      "点击获取时提交一次。页面可见时读取本地状态，任务进行中每隔 1.6 秒再查，结束后刷新资料。轮询只查本地，不计作同花顺请求。",["peerCheck","peerClient","peerStatus"])
  ],
  fields:[
    column("sector","三级行业","field.html → 成员表","示例行业","","members","members","公司归属由行业页核准，比较时还要按实际指标批次核成员。"),
    ...peerFields.map(([key,name,channel,unit,v])=>column(key,name,"rank.detail[].value",v,unit,key,channel==="finance"?"finance":"quote",
      "匹配 index.key = "+key+"。核对单位、公司、市场、行业和"+(channel==="finance"?"报告期。":"行情日。")+"缺值和名次保留来源状态，不能用自算数替换。")),
    column("rank","来源名次","rank.detail[].rank",2,"名","pe_ttm","quote","成员代码唯一，本股排名与 rank.that 一致。不要对部分成员重排。"),
    column("median","行业中位值","rank.industry.median_value",16.5,"倍","pe_ttm","quote","取该批次原中值，保留负 PE；只展示前几名不改变基准。"),
    column("active","同行任务进行中","active",true,"","job","task","先核对 requested_id。只有状态为 loading 且未过期才算进行中。enabled 决定能否发起，active 只说明任务状态，不能据此判定资料齐全。")
  ],
  policy:[["范围","每次取一份成员页或一个指标的行业全表。三项行情和三项财务分批保存，符合条件可复用同业资料。"],
    ["频率","同站串行，读取器单份上限 8 MiB。已有名单满足条件且核对距今不超过 7 天可复用；主动刷新或名单变化另核。"],...stockFailures],
  trial:{label:"首次获取同一只代表股的完整行业资料",cases:[["全缺",7,"名单 1 份 + 行情 3 份 + 财务 3 份。"],["只补行情",3,"名单和财务已核实，仅补 3 项当日行情。"],["均复用",0,"不需要另取行业输入。"]],note:"不含重试和本股独立财报。"},
  stores:[
    stockRecord("members","行业与名单","f10-industry:{证券} → f10-members:{行业}","按三级行业定位成员名单、来源与观察日。",["peerMember","peerJob"]),
    record("quote","盘后行情组","stock_peer_quote_input → stock_peer_quote_current","待齐输入和最近完整组区分存放。按 industry、trade_date、fingerprint 选 batch，核对 source_files。",["peerStore","peerJob"]),
    stockRecord("finance","财务组","f10-finance:{行业}","按行业找到同报告期的完整三指标版本及名单引用，逐指标保留原值、名次和中位值。",["peerGroup","peerJob"]),
    stockRecord("task","同行任务","f10-download:{证券}:{截至日}","已知行业时先查 f10-task:{行业} 指向的任务。同一有效任务或同一请求号复用已有结果，状态过期时提示可补取。",["peerStatus","peerClient"])
  ],
  flow:[
    step("members","选择行业代表股","search","先核行业路径与成员名单。同行业多只股票可以复用同一份完整批次。",["peerMember","peerJob"],
      exception("poll","状态暂时读不到","正在跟踪任务，或读取失败且未明确拒绝时，2 秒后重读状态。读取失败不自动重发下载，离开页面后停止轮询。",["peerCheck","peerClient"],"time","violet")),
    step("request","逐指标取整表","send","行情包括总市值、近五日涨幅与 PE TTM；财务包括营业总收入、归母净利润和加权 ROE。",["peerJob","peerInput"],priceProblem),
    step("check","同批三项对齐","check","核对代表股、公司集合、行业标识、行数、日期与单位。行情同交易日，财务同报告期。",["peerInput","peerJob"],
      exception("partial","一项未齐","本组不切换为不完整批次。其他已核实的组可以继续用，页面注明各自日期。",["peerGroup","peerStore"],"minusCircle","violet")),
    step("save","按行业切换批次","db","核对名单版没有变化。行情与财务分别提交，保留名次和中位数的同批来源。",["peerStore","peerGroup"]),
    step("read","查看名次与中值","chart","选择指标显示本股与同行。PE 同行参考还要校验可比期间和行情日。这里的市值不能替代个股页头的计算。",["peerPage","stockValuation"])
  ]
});

const filingStore = stockRecord("links","正式披露链接","api-links:{证券}","按期末、报告类别、公开日、来源链接识别修订。链接和正式披露时点用于核实报告，不自动给出财务数值。",["stockDisclosure","stockPage"]);
registerSource({
  id:"filings",feature:"stock-query/finance",related:["stock-query/download","stock-query/valuation"],title:"上市公司公告与披露日",exchange:"沪深北交易所",
  code:"报告目录",refs:{filings:"R6c / R6d · 公司公告"},guide:"stock-report-routing",waits:stockWaits,see:["finance","stock-job"],
  read:"从 research 的 filings 按报告期和版本读取披露链接。已取得的财务字段与披露链接需要分别验证。",
  note:"不同市场各举一条。公告路径使用示意文件名，不含真实原件。",
  evidence:"核对证券、期间、披露日或时间、标题和正式公告地址。交易所目录、披露文件和财务分表各有独立身份，不能用目录行数代替财务覆盖。",stores:[filingStore,financialStore],
  calls:[
    example("sz","深市公司公告",'POST https://www.szse.cn/api/disc/announcement/annList\n{"stock":["000001"],"seDate":["2026-03-01","2026-03-31"],"channelCode":["listedNotice_disc"],"pageSize":50,"pageNum":1}',
      '{"pageNum":1,"pageSize":50,"announceCount":1,"data":[{"secCode":["000001"],"secName":["示例公司"],"publishTime":"{{public}} 18:00:00","title":"{{title}}","attachPath":"disc/finalpage/2026-03-25/demo.pdf"}]}',
      "从 1 开始。secCode 与 secName 同长，目标代码只能出现一次；只接收时间范围内的公告。",["stockDirectory","stockDisclosure"]),
    example("sh","沪市公司公告","GET https://query.sse.com.cn/security/stock/queryCompanyBulletin.do?isPagination=true&pageHelp.pageSize=25&pageHelp.pageNo=1&pageHelp.beginPage=1&pageHelp.endPage=1&pageHelp.cacheSize=1&productId=600000&securityType=0101,120100,020100,020200,120200&reportType2=ALL&reportType=ALL&keyWord=报告&beginDate=2026-03-01&endDate=2026-03-31&jsonCallBack=wolfStockReports",
      '{"SECURITY_CODE":"600000","SECURITY_NAME":"示例公司","SSEDATE":"{{shdate}}","TITLE":"2025年年度报告","URL":"/示例报告.pdf"}',
      "按 pageHelp 核实页码、页长、总数、页数与实际行数。仅使用核准地址下的链接。",["filingSh"]),
    example("bj","北市公司公告","GET https://www.bse.cn/disclosureInfoController/companyAnnouncement.do?disclosureType[]=5&disclosureSubtype[]=&xxfcbj[]=2&isNewThree=1&companyCd=920001&startTime=2026-03-01&endTime=2026-03-31&keyword=报告&page=0&sortfield=xxssdq&sorttype=asc&callback=wolfReports",
      'wolfReports([{"status":0,"listInfo":{"size":20,"number":0,"totalElements":1,"totalPages":1,"content":[{"companyCd":"920001","publishDate":"{{bjdate}}","disclosureTitle":"2025年年度报告"}]}}])',
      "另传重复的 needFields[] 指定公司、标题、地址、发布日期和扩展名等列。北市请求页码从 0 开始。",["filingBj"])
  ],
  fields:[
    column("public","深市披露日","publishTime","2026-03-25","","sz","links","保留有效时分秒。例中 18 点晚于当日收盘，回看当天收盘不能视为已知。只有日期时不推定具体时刻。"),
    column("title","报告标题","title","2025年年度报告","","sz","links","区分正式报告、摘要和更正，并匹配报告期、发行人与附件。"),
    column("shdate","沪市披露日","SSEDATE","2026-03-26","","sh","links","校验 SECURITY_CODE、名称、披露区间、标题和 URL。"),
    column("bjdate","北市披露日","publishDate","2026-03-27","","bj","links","核对公司代码、名称、标题、文件类型和官方路径，换码按同一证券处理。")
  ],
  policy:[["每页多少","沪市 25 条、深市公司 50 条、北市 20 条。首个请求取得总数，再核对每一页。ETF 公告另有适配器。"],
    ["间隔与上限",stockTransport+" 公告索引每份上限 2 MiB。"],...stockFailures,
    ["深市截断","只在总数可核且页行数被截断等条件满足时拆不重叠日期段，递归深度上限 5。单日仍截断不能认定完整。"]],
  trial:{label:"同一公司、同一区间有 101 条公告",cases:[["沪市",5,"101 ÷ 25 向上取整。"],["深市",3,"101 ÷ 50 向上取整。"],["北市",6,"101 ÷ 20 向上取整，页码 0～5。"]],note:"不含分段重查、重试、详情附件或麦蕊请求。"},
  flow:[
    step("window","限定公司和期间","calendar","按市场、代码和本次截至时间确定披露区间。先检查可复用目录与更正记录。",["stockDisclosure","filingSh"]),
    step("request","分页取公告","send","首末页都核实公司、页码、条数、总数及重复项。北市页码和沪深起点不同。",["filingSh","stockDirectory","filingBj"],priceProblem),
    step("review","匹配报告与原件","filecheck","按标题识别期末和报告类型，核对附件域与公开日。深市存在精确时间时还核对是否晚于本次点击。",["stockDirectory","filingSh"],
      exception("short","目录截断","合规的深市退回可按日期细分；合并后必须对回原总数，不能把半页记成完整公告历史。",["stockDirectory"])),
    step("save","按披露版保存","db","记录链接和期末。同一期更正另留版本，冲突单元待核，不回填到更正以前的观察日。",["stockDisclosure","finAtClose"]),
    step("read","选当时可知版","time","历史收盘按披露依据和版本日志筛选，当前与回看结果可以不同。",["knownTime","finAtClose","stockPage"])
  ]
});

registerSource({
  id:"finance",feature:"stock-query/finance",related:["stock-query/valuation","stock-query/download","data-console/preview","data-console/quota"],
  title:"财务分表与单季指标",exchange:"麦蕊 · 公司披露",code:"P4",refs:{statements:"P4",links:"R6c / R6d"},
  guide:"stock-query-mairui-field-audit",see:["filings","szse-stock","quota"],initial:"revenue",waits:stockWaits,
  note:"普通企业合成例。证书仅为占位符。年报金额以元计，每股与比率另列。",
  read:"以 finance[].period 选期，在 metrics[] 中按 key 取 value、quarter 或 yoy。后端先锁定报告版本，再按年、半年或季度展示。按截至收盘回看只用当时可知的资料。",
  evidence:"从 api-finance-results 的当前或历史指针找相应结果，再对照 api-finance 中的字段依据、披露版本、api-links 公告和 api-mairui 分表窗口。响应只留筛选过的必要字段，不能从这些记录还原完整外部报文。",
  calls:[
    reportCall("income","利润表",'"yyzsr":{{revenue}},"yysr":{{sales}},"yycb":{{cost}},"jlr":{{net}},"gsmgsyzzdjlr":{{parent}},"jlrhfcjcx":{{adjusted}},"jbmgsy":{{eps}}',"沪深使用 hsstock 路径，北市使用 bj。st 和 et 为查询首尾，响应 jzrq 为报告期，plrq 为披露日。"),
    reportCall("pershareindex","每股指标",'"jqjzcsyl":{{roe}},"jbmgsy":{{eps}},"mgjyhdxjl":{{cps}},"xsmlv":35,"xsjlv":26',"百分比与元/股分别记录。同版 EPS 还要和利润表核对。"),
    reportCall("cashflow","现金流量表",'"jyhdcsdxjlxj":{{cash}}',"按本期累计读取经营活动现金净额，必要时核查流入、流出。"),
    reportCall("balance","资产负债表",'"gsmgdqsyhj":{{equity}},"zczj":1800000000,"fzhj":800000000',"期末存量，不对四季求和。估值需另核普通股权益。"),
    example("capital","股本变动","GET https://api.mairuiapi.com/hsstock/financial/capital/000001.SZ/{本地证书}?st=20241231&et=20251231",
      '[{"bdrq":"2025-12-31","plrq":"2026-03-25","zgb":{{shares}},"xsltgf":0,"ysltag":300000000}]',
      "变动日用 bdrq。最早期初可能追至上年末。只作财务期间的股数依据，市值使用交易所当日股本。",["stockTable","stockRelease"]),
    example("dividends","分红与送转","GET https://api.mairuiapi.com/hscp/jnfh/000001/{本地证书}",
      '[{"sdate":"2025-12-31","give":0,"change":0,"send":0}]',
      "沪深使用六位代码，不传分表日期参数。北市不发此请求。保留实施日、除权及送转等必要信息供每股口径检查。",["stockMairui","stockRelease"]),
    example("previous","前期与同比","GET https://api.mairuiapi.com/hsstock/financial/income/000001.SZ/{本地证书}?st=20240101&et=20251231",
      '[{"jzrq":"2025-09-30","plrq":"2025-10-28","yyzsr":{{q3}}},\n{"jzrq":"2024-12-31","plrq":"2025-03-25","yyzsr":{{prior}}}]',
      "分期记录可以来自同一份较长响应，也可来自先前保存的窗口，不代表每一个指标另发一笔。",["stockTable","finChange"])
  ],
  fields:[
    ...[["revenue","营业总收入","yyzsr",600000000],["sales","营业收入","yysr",600000000],["cost","营业成本","yycb",390000000],
      ["net","净利润","jlr",156000000],["parent","归母净利润","gsmgsyzzdjlr",150000000],["adjusted","扣非归母","jlrhfcjcx",133000000]].map(([id,name,raw,v])=>
      column(id,name,raw,v,"元","income","fin","匹配合并口径、币种、报告期和披露版本。保留累计值，负值不能改零。营业总收入、营业收入和净利润、归母净利润分别取列。")),
    column("eps","基本 EPS","jbmgsy","0.5000","元/股","pershareindex","fin","同版两表在披露精度内一致取更细值，冲突时标记。单季要核加权股数和送转。"),
    column("roe","加权 ROE","jqjzcsyl","15.20","%","pershareindex","fin","使用本期累计加权口径。不能用期末净资产简单倒算。"),
    column("cps","每股经营现金流","mgjyhdxjl","0.4000","元/股","pershareindex","fin","有效且不早于现金流依据的直接披露优先，否则检查累计经营现金流净额与同期股数。"),
    column("cash","经营净现金流","jyhdcsdxjlxj",120000000,"元","cashflow","input","核对累计期间和可比性。单季现金流先核累计差，不能直接差分两个每股值。"),
    column("equity","归母权益","gsmgdqsyhj",1000000000,"元","balance","fin","核对其他权益工具。可扣除时计算普通股权益，允许近似时标估算；缺少必要依据时 PB 单独留空。"),
    column("shares","期末股数","zgb",300000000,"股","capital","input","按变动时点与公开日匹配。核对股数范围和冲突，不能替代加权股数。"),
    column("q3","前三季度累计","yyzsr · 2025Q3",405000000,"元","previous","result","同一年、同一可比口径。年报减前三季度才得到第四季度。"),
    column("prior","上年同期","yyzsr · 2024年",500000000,"元","previous","result","比较相同期间和口径。若有可用的重述值，按版本与披露限制处理。")
  ],
  stores:[
    stockRecord("input","已筛选分表","api-mairui:{证券}:{表名}","windows 复用已核实内容，核对请求范围、检查时间、被拒行及更正标识。",["finRequest","stockMairui"]),
    financialStore,filingStore,
    stockRecord("result","可读计算版本","api-finance-results:{证券} → api-finance-result:{证券}:{版本}","按 current 或 closes 读结果。api-finance-observations 保存可知时间的依据。与旧期比较时不跨不可比版本。",["finVersion","finAtClose","stockFinance"])
  ],
  policy:[["一次多少","一证券、一分表、一个日期范围。沪深五张财务表加一项分红；北市不走该分红接口。按缺表、已保存窗口和更正线索缩小范围。"],
    ["频率与计数","同站串行，超时 45 秒、最多 8 MiB。每次实际发送前登记，即使失败或重试也占额度。禁止重定向。"],...stockFailures,
    ["预览范围","超出预览允许的分表或更早起点时提示重新预览。客户证书不会写进地图、示例或地址链接。"]],
  trial:{label:"一只股票，分表各取一段且首次成功",cases:[
    ["沪深全缺",6,"利润、每股、现金流、股本、资产负债各一次，另有分红一次。"],["北市全缺",5,"五张分表，没有分红请求。"],["仅补利润表",1,"只补一表。"],["均可复用",0,"不再发麦蕊请求。"]
  ],note:"仅计麦蕊分表，其他网站的公告、价格与同行请求不占这项额度。"},
  flow:[
    step("window","按表查缺与更正","search","先检查保存的时间窗和更正线索，核对本次预览允许的范围。",["finRequest","stockDisclosure"]),
    step("request","逐表取数记账","send","每次出站前登记所选证书的用量。日期查询和分红端点分别处理。",["stockMairui","stockLimit"],
      exception("retry","失败或额度不足",storeStage+"每次重发再计数。全部证书不足时暂停。正文超出 16 MiB 或截断不入池，429 和 503 显示有效的 Retry-After。",["storeSend","stockNet","sourceRun","sourceHttp"],"refresh")),
    step("version","匹配披露版本","calendar","用 jzrq（股本用 bdrq）、plrq 和来源披露链接选版，核对更正和字段冲突。",["stockTable","stockRelease"],
      exception("missing","时间未核","缺公开时间不能证明过去已知。保留当前可用字段，历史按观察时点选合法版本。",["finAtClose","knownTime"],"time")),
    step("save","保存可比输入","db","累计金额、期末存量和比率分别保存。相同期次的修订需要独立判断。",["finRequest","finVersion"]),
    step("derive","算累计与单季","calc","同口径累计金额可用相邻期相减。单季 ROE、EPS 和每股现金流有独立的分子分母规则。银行不适用指标单列。",["finCalc","finQuarter"],
      exception("base","不可比较","金额同比要求上年同期为正且口径可比。比率比较用百分点；分母不合规时单项留缺。",["finChange","finCalc"])),
    step("read","趋势与估值","chart","财务图按报告期筛选，估值按收盘日选当时可用分母。前三季累计不能直接冒充完整年度。",["finUI","stockValuation","stockFinance"])
  ]
});

// 目录、个人列表与下载是三个动作。目录的原件在当日取数目录，搜索只读已发布版本。
const catalogRecord = stockRecord("list","三市股票目录","catalog","按 stocks[].id 查代码、名称、市场，aliases 保留经核实的换码。catalog-day 记检查日，catalog-issue 记故障，不能据此推断目录成功日。",["catalogSave"]);
const fundListRecord = stockRecord("funds","沪深 ETF 目录","etf-catalog","funds[].id 由交易代码和市场组成。核对 as_of、updated_at、counts 以及原表指纹 sha256。单只日值与定期报告另存。",["fundSave"]);
const catalogPolicy = "沪深共用目录读取器，无固定翻页间隔。连接 6 秒、读取 25 秒，不跟随重定向，每份限 12 MiB。已保存的同批响应可离线重放。";
const catalogRetry = "状态非 200、超限、空响应、缺页或总数对不上就停下当前采集。目录读取没有套用个股行情的五次发送策略。保留此前完整目录。";
const catalogEvidence = "按 stock-lookup-v1 域和目录键在 state 找当前 revision，再从 document 还原名单。用来源日期、文件名和指纹比对当批本地原件。搜索接口返回的总数是读取时统计值。";
registerSource({
  id:"catalog",feature:"stock-query/search",title:"沪深北股票目录",exchange:"沪深北交易所",code:"普通 A 股",
  refs:{sh:"R19a",sz:"R19b",bj:"R19c"},guide:"stock-query-catalog-sources",see:["fund-list","watch","stock-job"],
  note:"示例以小型合成目录表示核对方法，返回只列代表行。",evidence:catalogEvidence,
  read:"本地按代码、名称、可用拼音、ETF 别名或指数检索。精确、前缀、包含依次排列，同级按身份排序。每页最多 80 项，total 统计全部命中。",
  calls:[
    example("sh","沪市名单","GET https://query.sse.com.cn/sseQuery/commonQuery.do\nsqlId=COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L\nSTOCK_TYPE=1&COMPANY_STATUS=2,4,5,7,8\nisPagination=true&pageHelp.pageSize=10000&pageHelp.pageNo=1",
      '{"pageHelp":{"pageNo":1,"total":2},"result":[{"A_STOCK_CODE":"{{shCode}}","SEC_NAME_CN":"示例甲","STOCK_TYPE":"1"}]}',
      "主板 1、科创板 8 分开，同页指定 beginPage 和 endPage。用同地址的 COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C 统计中 01、03 两板的 LIST_NUM 逐一核数。",["catalogSh"]),
    example("sz","深市名单","GET https://www.szse.cn/api/report/ShowReport?CATALOGID=1110&TABKEY=tab1&SHOWTYPE=xlsx",
      "板块 ｜ A股代码 ｜ A股简称\n主板 ｜ {{szCode}} ｜ 示例乙","先取 /data 的 JSON 元数据，再查 1803_sczm 同日报表，对照两板 zqsl 和总数 recordcount。",["catalogSz"]),
    example("bj","北市名单","GET https://www.bse.cn/nq/listedcompany.html\n浏览器按页面「下一页」逐页读取",
      "证券代码 ｜ 证券简称\n{{bjCode}} ｜ 示例丙","取网页可见表格。核对页码、升序代码及末页，最多 120 页，整次浏览器采集限时 300 秒。",["catalogBj"]),
    example("list","本地搜索","GET /api/stocks/catalog?query=示例&offset=0&include_etf=1",
      '{"catalog_count":{{count}},"etf_count":4,"total":{{hits}},"offset":0,"items":[{"id":"{{szCode}}.SZ","name":"示例乙"}]}',
      "搜索词只筛命中数。换页时核对目录时间、基金日期与总数，避免拼接两个版本。",["catalogFind","catalogUI"])
  ],
  fields:[
    column("shCode","沪市代码","result[].A_STOCK_CODE","600001","","sh","list","按类型和代码段核实，保留简称。科创板挂牌统计包含存托凭证，合成普通 A 股名单时排除。"),
    column("szCode","深市代码","A股代码","002001","","sz","list","数值格补足六位，逐行核对 A 股简称和板块。兼发 B 股只收 A 股。"),
    column("bjCode","北市代码","可见行第 1 列","920001","","bj","list","每个非末页 20 行，末页 1 至 20 行，代码不可重复或倒序。旧码退出须有可核依据。"),
    column("count","A 股数量","len(catalog.stocks)","6","只","list","list","合成批次中三市各 2 只通过核验的普通 A 股。按当前合并名单计数。"),
    column("hits","搜索命中","len(hits)","3","项","list","list","对股票、ETF 和已保存别名逐项匹配，同一标的只进结果一次，分页前计数。")
  ],stores:[catalogRecord,fundListRecord],
  policy:[["频率","项目运行时按北京时间自然日检查，含周末。当天首次启动或连续运行跨日触发，停运日期不追补。"],["单次范围",catalogPolicy],["失败",catalogRetry]],
  trial:{label:"只算沪深股票目录的新请求，假设沪市两板各一页。",cases:[["首次",6,"沪市统计 1 + 名单 2，深市元数据 1 + 统计 1 + 导出 1。"],["已存沪市",3,"同批沪市资料完整，深市仍需 3 份。"],["只搜索",0,"只读本地目录，不触发目录维护。"]],note:"北市按浏览器可见页核对，页面资源请求不等于页数。"},
  flow:[
    step("window","核对本地观察日","calendar","先取得当日锁，辨别检查日与各所统计日。日内重复搜索不启动整批采集。",["catalogBj","catalogSave"]),
    step("request","分别取三所名单","send","上交所每板每页最多请求 10,000 行，最多查 32 页。深市按导出整表核数，北市在正常网页上顺序翻页。",["catalogSh","catalogSz","catalogBj"],exception("retry","缺页或访问失败",catalogRetry,["catalogBj","catalogSave"])),
    step("check","核对品种和数量","check","合并前检查来源域名、观察日、板块、页数、证券类型及唯一身份。仅在同证券同简称时复用已知拼音。",["catalogCheck","catalogSave"],exception("alias","北市换码","新旧代码需有已生效的官方对照，拒绝一对多、冲突和循环。旧自选、书签和资料按最终身份关联。",["catalogSave"],"history","violet")),
    step("save","三市同批发布","db","同日三市齐全才替换目录并清除故障。失败时保存原因，首次无完整目录时保留覆盖不足提示。",["catalogSave"]),
    step("read","搜索并稳定分页","search","服务返回整批股票数、可选的 ETF 数、命中数和当前页。输入框匹配名称时忽略排版空白。",["catalogFind","catalogRead","catalogUI"])
  ]
});

registerSource({
  id:"fund-list",feature:"stock-query/search",related:["stock-query/etf-profile"],title:"沪深 ETF 目录",exchange:"上交所 · 深交所",code:"交易代码",
  refs:{sh:"R20a",sz:"R20b"},guide:"stock-query-etf-catalog-sources",see:["catalog","watch","etf-profile"],
  note:"两市均以合成身份演示，名单与交易日值分开维护。",evidence:catalogEvidence,
  read:"本地 include_etf=1 时按基金目录身份加入搜索，保留上市日、公开别名及可用的指数信息。资料覆盖情况另查单只详情。",
  calls:[
    example("sh","沪市 FUND_LIST","GET https://query.sse.com.cn/commonSoaQuery.do\nsqlId=FUND_LIST&fundType=00&isPagination=true\nsubClass=01,02,03,04,05,06,07,08,09,31,32,33,34,35,36,37,38\npageHelp.pageSize=1000&pageHelp.pageNo=1",
      '{"sqlId":"FUND_LIST","result":[{"fundCode":"{{code}}","fundType":"00","subClass":"03","fundAbbr":"示例ETF","listingDate":"{{listed}}","INDEX_CODE":"000300"}]}',
      "逐页核对全部已登记子类。上交所 commonQuery.do 的 COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C、PRODUCT_CODE=13 提供统计日和挂牌总数。",["fundCollect","fundSh"]),
    example("sz","深市两表互核","GET https://www.szse.cn/api/report/ShowReport?CATALOGID=fund_etf&TABKEY=tab1&SHOWTYPE=xlsx\n另取 CATALOGID=1000_lf 的全基金表",
      "证券代码 ｜ 证券简称 ｜ 拟合指数 ｜ 基金管理人\n{{sz}} ｜ 示例基金 ｜ {{index}} ｜ 示例管理人\n基金代码 ｜ 基金类别 ｜ 上市日期\n{{sz}} ｜ ETF ｜ 2018-09-10",
      "两份导出均先核对 /data 元数据，另查同一统计日 1803_sczm 的 ETF 项 zqsl。",["fundCollect","fundSz"]),
    example("list","本地名单","GET /api/stocks/catalog?query=&offset=0&include_etf=1",
      '{"etf_count":{{count}},"etf_as_of":"2026-12-14","etf_complete":true}',"模拟两市各两只挂牌 ETF。",["catalogFind","fundSave"])
  ],fields:[
    column("code","沪市交易代码","result[].fundCode","510300","","sh","funds","六位代码加 .SH。检查 fundType、subClass、基金简称及代码唯一性，另存扩位简称、管理人和指数。"),
    column("listed","上市日期","result[].listingDate","2020-05-08","","sh","funds","晚于同一统计日才挂牌的记录不计入本期。区分上市日期与基金成立日。"),
    column("sz","深市交易代码","证券代码 ↔ 基金代码","159919","","sz","funds","加 .SZ。全基金表的 ETF 子集必须与专表代码完全一致，简称和管理人也须吻合。"),
    column("index","拟合指数代码","拟合指数","000300","","sz","funds","保留代码和前导零，指数名称缺少时不猜测。它本身不提供基准收益序列。"),
    column("count","ETF 数量","len(etf-catalog.funds)","4","只","list","funds","按两市核对后的上市名单合计，无论是否下载过单只详情。")
  ],stores:[fundListRecord],
  policy:[["触发","显式采集或离线重放当批目录。未设置单独的每日 ETF 名单调度，单只详情下载另行发起。"],["传输",catalogPolicy],["失败",catalogRetry]],
  trial:{label:"两市完整新取，按上交所实际返回的分页总数计算。",cases:[["沪市 1 页",7,"沪市统计和名单共 2，深市两份元数据、两份导出和一份统计共 5。"],["沪市 2 页",8,"沪市名单多一页，多一次。"],["本地重放",0,"从同批文件读取，不下载基金详情。"]],note:"沪市首张计入总页数，超过 24 页停止。"},
  flow:[
    step("window","以沪市统计日为准","calendar","先读沪市 ETF 挂牌统计，深市两表名单日期须相同，且介于统计日与观察日之间。",["fundCollect","fundSz"]),
    step("request","取得分类统计和名单","send","沪市每页申请 1,000 条。深市抓取专表和全表及各自元数据，按相同统计日交叉核对。",["fundCollect"],exception("retry","响应或页数异常",catalogRetry,["fundCollect"])),
    step("check","比对身份和上市日","check","两市分别核对列表总行数、去重身份和截至统计日的挂牌数量。",["fundSh","fundSz"],exception("conflict","名单不一致","代码集合、日期、简称、管理人或同日统计冲突时不发布。不能从跟踪指数反推另一只基金的身份。",["fundSz"])),
    step("save","两所一起发布","db","完成全部检查后在一个事务内写入。指纹相同不重复切换，旧日期不能覆盖新名单。",["fundSave"]),
    step("read","与股票目录合并查找","search","搜索项可含指数代码和本地已知别名。打开详情时再按交易代码定位基金。",["catalogFind","catalogUI"])
  ]
});

registerSource({
  id:"watch",feature:"stock-query/search",title:"自选、最近浏览与列表行情",exchange:"本机服务",code:"个人列表",local:true,
  refs:{catalog:"R19a–c / R20a–b"},guide:"stock-query-catalog-sources",see:["catalog","fund-list","szse-stock","etf-quotes"],
  read:"只在本地读列表和最新行情。先按目录校对身份，保留收藏先后顺序。没有下载过日值时仍能收藏。",
  note:"示例展示本地操作的输入和响应，不会收藏标的或写入记录。",evidence:stockProof,
  calls:[
    example("favorite","我的自选","POST /api/stocks/000001.SZ/favorite?include_etf=1\nX-Wolf-Request-Id: demo-stock-1\n{\"selected\":true}\nGET /api/stocks/favorites?include_etf=1",
      '{"items":[{"id":"{{sid}}"},{"id":"{{sid2}}"}]}',"增加或移除一只。返回完整列表，合成示例另有一只基金。保存操作带独立请求标识。",["watchList","watchUI"]),
    example("visit","最近浏览","POST /api/stocks/000001.SZ/visit?include_etf=1\nX-Wolf-Request-Id: demo-stock-2\n{}\nGET /api/stocks/recent?include_etf=1",
      '{"items":[{"id":"{{visit}}"}]}',"主动打开时将该标的移至最前，旧请求重放不会重新置顶。",["watchVisit"]),
    example("quote","本地行情","GET /api/stocks/quotes?ids=000001.SZ&quick=1",
      '{"items":[{"id":"{{sid}}","date":"2026-12-14","close":"{{close}}","change_pct":"{{pct}}"}]}',
      "示例证券已有核实日线。列表行情优先读可用尾段，ETF 另查对应基金事实和参考价。",["watchPrices","stockList"])
  ],
  fields:[
    column("sid","自选身份","items[].id","000001.SZ","","favorite","mine","按市场与代码选中唯一身份。读时映射已确认换码、去重，保留原加入时间。"),
    column("sid2","自选基金","items[1].id","510300.SH","","favorite","mine","列表请求包含 ETF 时，按基金目录核对身份，与股票合并展示。"),
    column("visit","最近标的","items[0].id","000001.SZ","","visit","visits","按主动打开顺序去重，最多 10 只。查询本身不写访问记录。"),
    column("close","列表最新价","items[].close","10.00","元","quote","price","用 id 和实际收盘日定位最后一根有效行情。列表不能从另一市场同码标的借价格。"),
    column("pct","列表涨跌幅","items[].change_pct","-2.91","%","quote","price","示例前收 10.30 元，本期 10.00 元。前收不连续时保留空值。")
  ],stores:[
    stockRecord("mine","收藏","favorites","依次读 stock 和 added_at。按 request:{请求标识} 核对操作意图，重复同一操作不会再加一行。",["watchList"]),
    stockRecord("visits","访问顺序","recent","按身份去重，再按主动打开时间返回前十。旧请求重放时直接返回最新列表。",["watchVisit"]),
    priceRecords[0],priceRecords[1]
  ],
  policy:[["每次","一条收藏或访问意图。批量列表行情每组 1 至 20 个互异身份。"],["外部请求","0 次。个人操作独立于行情下载，不触发自动采集。"],["失败","失败后复查当前列表。一个请求标识不能用于另一只证券或不同意图。"]],
  trial:{label:"只统计外部行情请求。",cases:[["收藏",0,"本地写个人记录。"],["看 40 只",0,"最多 20 只一组，分两组本地查询，无外部取数。"]],note:"目录维护与主动下载分别计算。"},
  flow:[
    step("identity","确认目录身份","search","只按目录内代码加市场查找，先合并已确认的历史换码。",["catalogFind","watchList"]),
    step("request","读写个人列表","send","收藏和主动打开各有自己的请求标识。已经处理的同一意图直接返回现有结果。",["watchList","watchVisit"],exception("retry","状态不确定","先重读自选。请求标识已用于其他操作时报冲突，不能把取消收藏当成旧的加入操作。",["watchList","watchUI"])),
    step("save","保存顺序和回执","db","访问记录和收藏记录分开保存。收藏时间不会因再次浏览改变。",["watchList","watchVisit"]),
    step("read","按行匹配本地行情","chart","只把响应中属于本次身份集合的行情显示在对应行。无数据时保留空价，仍可打开详情。",["watchPrices","catalogRead"])
  ]
});

registerSource({
  id:"stock-job",feature:"stock-query/download",title:"单只下载与更新记录",exchange:"本机任务",code:"股票 · ETF",local:true,
  refs:{price:"R4a–c / R5b",fund:"R21a–h"},guide:"stock-query-manual-catalog-sources",
  see:["szse-stock","sse-stock","bse-stock","finance","business","peers","etf-quotes","etf-review"],
  note:"这里展示提交与查询差别。样例不会实际开启下载或盘后更新。",evidence:stockProof,
  read:"先取详情和计划。提交标识区分一次操作，轮询仅查本地状态。下载明细分开显示已存的数量、范围、失败原因和可重试项。",
  calls:[
    example("start","个股任务","GET /api/stocks/000001.SZ/details\nPOST /api/stocks/000001.SZ/download\nX-Wolf-Request-Id: demo-stock-3\n{\"plan_id\":\"{刚取得的计划标识}\"}",
      '{"requested_id":"000001.SZ","job_active":true,"history_years":{{years}}}',"这里按合成配置演示年限。重试指定资料时可提交 report_kind，如 finance、annual、interim 或补查目录 finance_index。",["jobPlans","jobStart","jobItems"]),
    example("status","个股明细","GET /api/stocks/000001.SZ/details",
      '{"job_active":false,"page_complete":false,"materials":[{"kind":"prices","state":"failed","coverage":"partial","count":{{rows}},"note":"交易所未返回 2026-12-14 的有效行情"},{"kind":"finance","state":"ready","coverage":"partial","count":3,"note":"基本每股收益（单季） · 2026 年三季度 · 股本变动记录不一致"}]}',
      "明细节选。count 是已保存的交易日数或报告期数。coverage 表示资料是否齐全，note 说明缺项，reason 另列行情覆盖、同行、经营来源或估值问题。",["jobStatus","jobMaterials","jobReasons","jobItems"]),
    example("fund","ETF 任务","POST /api/stocks/510300.SH/etf-download\nX-Wolf-Request-Id: demo-stock-4\n{\"after_close\":true}\nGET /api/stocks/510300.SH/etf-query?days=60&nav_page=1",
      '{"job":{"active":false,"after_close":{{enabled}},"result":{"state":"updated","saved":{{saved}}}}}',
      "after_close 是单只盘后设置，提交时才保存。不传时沿用已有设置。示例取查询结果的 job 节选。",["etfClient","etfJob"])
  ],fields:[
    column("years","计划年限","history_years",10,"年","start","plan","按当地配置和最近已收盘日确定窗口，上市较晚的标的受实际可用范围约束。"),
    column("rows","已存日线","materials[kind=prices].count",18,"个交易日","status","price","本例统计同一底版下已核实的 18 根行情，存在缺日。条件不符时不能拿旧进度顶替。"),
    column("enabled","盘后设置","job.after_close","true","","fund","fund","逐基金保存，需同时满足任务已登记、服务运行和到达检查时段。"),
    column("saved","本单新增","job.result.saved",4,"条","fund","fund","统计各批次实际新增记录。重复事实未新增，已齐也可返回 current。")
  ],
  stores:[
    stockRecord("plan","股票计划和分项","api-job:{证券}","以 request_id 核对任务、时效和分项进度。exchange-usage:{证券}:{观察日} 记录对应发送计数。窗口年限另读本地配置。",["jobStart","jobPlans","years"]),
    priceRecords[0],priceRecords[1],
    stockRecord("fund","基金下载与设置","etf-job:{基金}","同步结果含状态、已存条数和问题。etf-scheduled 维护登记名单。etf_query_usage 按 fund、request、host 记录发送数，日值在 etf_query_fact。",["etfJob","etfMeter"])
  ],
  policy:[["提交","每个请求标识对应一项意图，核对计划时效和在途任务。后续分项分别查缺，单据数不能当成外部请求数。"],["盘后时段","已登记 ETF 按北京时间 09:30、23:30 检查，交易日另有 18:00。跨过多个时段仅取最近时段，控制台占用或有在途任务时跳过。"],["股本晚到","个股页拿到旧日期股本就记为未完成，其他资料处理完即结束。稍后手动更新补缺。临时网络故障仍按原规则重试。"],["基金中断","已开启盘后且未停机时，中断或指定可重试问题约 30 分钟后可重查。其他问题按状态保留原因。"]],
  trial:{label:"个股页一次更新中，向交易所请求股本的次数。",cases:[["已复用",0,"可复用已核实的同日股本。"],["首次成功",1,"返回目标日股本，核实后保存。"],["日期落后",1,"首次返回旧日期，留下缺项，本单不再查询股本。"],["断线后恢复",2,"首次断线，短暂等待后重试一次并成功。"]],note:"不含其他资料请求。稍后手动更新另算一单。"},
  flow:[
    step("plan","先确认范围与身份","calendar","个股按目录、交易日、许可计划和本地覆盖定范围。单只基金另按设置和已存事实判断是否启动。",["jobPlans","jobStart","etfJob"]),
    step("request","提交一次，分项取数","send","普通手动整页单先找目标收盘，尽早核实当日股本和财务分母，再补早期行情。有限次旧计划优先保留行情额度。ETF 按缺口分批送出。",["stockJob","etfJob"],exception("retry","中断或资料未齐","先查原单。保留成功分项，按网络、尚未发布、校验或本地保存原因判断重试。中断记录不能冒充已完成。",["jobStart","etfJob"],"refresh")),
    step("check","各分项独立核对","check","有效分段可供当前查看，历史整段核齐再发布。经营、公告、财报及同行分别记录结果。基金记录逐批核验。",["stockJob","jobStatus","etfJob"],exception("late","总股数晚到","保留已核实资料，旧日期股本不入账。其余分项处理完即结束，稍后手动点击「更新数据」补缺。",["stockShares","stockJob"],"refresh","violet")),
    step("save","保存任务与已核实资料","db","保存时再次核对任务归属。股票进度与发布版分开，基金任务记录按基金与请求标识更新。",["jobStart","stockProgress","etfMeter"]),
    step("read","展示覆盖与未完成原因","chart","个股按本地发布结果重核覆盖。年报和半年报核对当期收入分项。财务缺项按报告期和指标计数，区分累计与单季并列明原因，行业不适用项不计。ETF 详情按最后一次任务读同步记录，盘后开关以已保存设置为准。",["jobCoverage","jobMaterials","jobReasons","jobItems","etfViewUI","etfJob"])
  ]
});

// 单只基金。事实的归属日、最早可见日与本机实际取得时刻分别保存。
const fundRead = "按交易代码和市场读本地 etf-query，as_of 限制观察时点。先筛可见版本，按资料的归属日拼接。quick 首屏可能还在整理报告，精确读数核对完整结果。";
const fundEvidence = "先查 etf_query_fact 的 fund、kind、as_of、public_day 和 ordinal。payload 留原值，source 和 fingerprint 识别依据和版本。有关联原件时用 original_id → original_object.id 核对正文。etf_query_acquisition 用同一 ordinal 记实际 fetched_at，不能把取得时间当成资料的归属日。";
const fundWait = "同主机串行，成功请求无统一固定间隔。常规外部响应上限 4 MiB，PDF 20 MiB。按来源、地址和参数判重，以实发计数。";
const fundRetry = [
  ["短暂错误","共用 SourceRequests，临时故障按 0.5、1、2、4 秒退避，含首发最多 5 次。网络重试同样记录发送。遵守服务端限流和暂停要求。"],
  ["续传","保留已存记录，按来源、种类和缺口续传。手动和盘后时段的复查不同，不能把一个来源的失败当成所有栏目都失败。"]
];
const fundMonth = "按月和渠道核对回执。连续失败 3 次的渠道暂缓，手动单在其他栏目后可探测未尝试区间，盘后单不启动本轮追加探测。被要求停用的渠道不继续。";
const fundSend = ["fundTask","fundBudget","stockNet"];
const fundPoint = step("window","固定基金与目标日期","calendar","以北京时间点击时刻和交易日历找最近收盘日。每个新任务按当前配置年限回推，与成立日取较晚者。旧任务重放沿用原范围，场内行情与份额还受上市日约束。盘中不提前取当天收盘。",["fundWindow","fundTask"]);
const fundSegments = record("receipt","月份与缺口","etf_query_segment · etf_query_gap","按 fund、feed、first 核对 last、checked_at，disclosed 与 pending 分别记录已披露内容和待核字段。空档不补成零。",["fundGaps","fundSync"]);
function fundFact(id,name,kind,detail,links) {
  return record(id,name,"etf_query_fact · kind = "+kind,detail,[...links,"fundSaveFacts","fundSaveBatch"]);
}
function fundSource(data) {
  return registerSource({guide:"stock-query-etf-detail-sources",read:fundRead,evidence:fundEvidence,waits:stockWaits,
    note:"代码用于说明市场和字段，日期、金额及报告行均为合成示例。", ...data});
}
const fundSzUrl = "GET https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=";
const fundShUrl = "GET https://query.sse.com.cn/commonQuery.do?sqlId=";
const fundShPage = "&isPagination=true&pageHelp.pageSize=100&pageHelp.pageNo=1&pageHelp.beginPage=1&pageHelp.endPage=1&pageHelp.cacheSize=1";
const fundShNotices = fundShUrl+"COMMON_PL_JJXX_JJGG_L&SECURITY_CODE=510300&TITLE=&ORG_BULLETIN_TYPE=&OTHER_TYPE=";
const fundShPrice = fundFact("sh","沪市日 K","kline","按场内交易日读 open、high、low、close、volume、amount 和 trade_currency。只取本基金完整日 K。此前批次里的其他成交字段不混入。",["fundKline","fundDisplay"]);
const fundSzPrice = fundFact("sz","深市日行情","daily","按交易日取价格、量、额与可用的 price_reference。每次更正收盘都重新确认参考价。按可知日和入库顺序选定收盘。补读前收或复核旧补写时，原件的基金、日期与收盘都要匹配。手动补缺只查当前收盘及其后同一版本的行情原件，包括仅存成交量的记录。补读沿用下载时的高低价校验。只有行情通过校验，才按该版原件可知日使用前收。tab2 的归档界线与股票栏 tab1 独立核实。",["fundSzRows","consoleEtf","fundSzOriginal","fundSzRange","fundSzBackfill","stockRouting"]);
fundSource({
  id:"etf-quotes",feature:"stock-query/etf-quotes",related:["stock-query/download","data-console/history"],
  title:"ETF 场内行情",exchange:"上交所 · 深交所",code:"日 K / tab2",refs:{price:"R21b"},initial:"close",
  see:["etf-nav","etf-shares","etf-review","stock-job"],
  calls:[
    example("sh","沪市日 K","GET https://yunhq.sse.com.cn:32042/v1/sh1/dayk/510300?begin=20261211&end=20261214&period=day&select=date,open,high,low,close,volume,amount",
      '{"code":"510300","begin":0,"end":2,"total":2,"kline":[\n [20261211,3.970,4.020,3.950,{{prior}},23000000,92100000],\n [{{date}},{{open}},{{high}},{{low}},{{close}},{{volume}},{{amount}}]\n]}',
      "dayk 的量为份、额为元。早期清单中另一成交渠道 TRADE_VOL / TRADE_AMT 的万倍换算不适用于本接口。",["fundKline","stockShPrice","fundDisplay"]),
    ...["1815_stock_snapshot","1815_stock"].map((table,i)=>example(i?"archive":"sz",i?"深市归档":"深市现行",
      fundSzUrl+table+"&PAGENO=1&TABKEY=tab2&txtDMorJC=159919&txtBeginDate="+(i?"2019-07-08":"2026-12-14&txtEndDate=2026-12-14"),
      "基金代码 ｜ 交易日期 ｜ 开盘 ｜ 最高 ｜ 最低 ｜ 今收 ｜ 前收 ｜ 成交量(万份) ｜ 成交额(万元)\n159919 ｜ "+
        (i?"2019-07-08 ｜ 2.00 ｜ 2.05 ｜ 1.99 ｜ {{archive}} ｜ 2.00 ｜ 60 ｜ 122":"2026-12-14 ｜ {{szOpen}} ｜ {{szHigh}} ｜ {{szLow}} ｜ {{szClose}} ｜ {{reference}} ｜ {{szVolume}} ｜ {{szAmount}}"),
      "这里按返回 JSON 的 metadata.cols 还原表头。"+(i?"归档逐日取，只传起日。":"基金取 tab2，现行一次最多覆盖五个自然日。")+"分界以官网当次有效依据为准。",["fundSzRows","fundSzTable","stockRouting"]))
  ],
  fields:[
    column("date","交易日","kline[][0]","20261214","","sh","sh","代码一致、日期递增且落在请求窗口、上市后和已收盘交易日内。"),
    ...[["open","开盘","3.990"],["high","最高","4.080"],["low","最低","3.970"],["close","收盘","4.040"]].map(([id,name,n],i)=>
      column(id,name,"kline[]["+(i+1)+"]",n,"元","sh","sh","原始未复权价格。最低价为正且不高于开收，最高价不低于开收，七列须可解析。")),
    column("prior","上日收盘","kline[0][4]","4.000","元","sh","sh","同一基金前一交易日有效收盘。无交易所参考价时，还需币种一致，并核实相邻日间无影响价格的分红或折算。"),
    column("volume","成交量","kline[][5]",30000000,"份","sh","sh","非负，保留份数。"),
    column("amount","成交额","kline[][6]",120600000,"元","sh","sh","非负，保留人民币元。"),
    ...[["szOpen","开盘","2.490"],["szHigh","最高","2.540"],["szLow","最低","2.480"],["szClose","今收","2.525"],["reference","前收","2.500"]].map(([id,label,n])=>
      column(id,"深市"+label,"data[] → "+label,n,"元","sz","sz","先按表头匹配，正值才可用。高低价关系冲突时四价一起剔除。参考价必须来自本证券本交易日。")),
    column("szVolume","深市成交量","成交量(万份)",800,"万份","sz","sz","万份乘一万，若表头为份则按原值。单位无法核实不入库。"),
    column("szAmount","深市成交额","成交额(万元)",2010,"万元","sz","sz","万元乘一万，若表头为元则按原值。"),
    column("archive","归档收盘","1815_stock · 今收","2.030","元","archive","sz","先核对归档分界和代码日期，再沿用现行表价格规则。")
  ],stores:[fundShPrice,fundSzPrice,fundSegments],
  policy:[["沪市","首次全窗口先发一次，保存有效行，再倒序按连续缺口分组，每批最多 60 个交易日。后续从缺口开始。"],["深市","按月查缺，现行每组最多 5 个自然日、归档按日，每个查询按实际分页校验，最多 400 页。"],["间隔",fundWait],...fundRetry,["区间失败",fundMonth]],
  trial:{label:"只算行情数据，假设单页足够、没有重试或换表。",cases:[["沪市首次齐全",1,"先取整段，返回覆盖全部应有日。"],["沪市缺 121 日",3,"已存底版连续缺 121 个交易日，分为 60、60、1。"],["深市归档缺 3 日",3,"三天分别取基金栏。"],["都已核实",0,"复用本地完整记录。"]],note:"实际次数还受多个独立缺口、官网分界、分页和重试影响。"},
  flow:[
    fundPoint,step("request","按市场和缺日分组","send","沪市优先发布整段有效行情。深市按月比对交易日与已存字段，根据基金栏界线选表。两市取数均受本单范围限制。",["fundSync","fundSzRows"],exception("retry","失败留待续传","沪市日 K 遇到确定的来源错误可提前停。连续失败 3 次时，盘后单停止，手动单可继续尚未尝试的区间，再失败则停。"+fundMonth,["fundSync",...fundSend],"refresh")),
    step("check","核交易日和量额单位","check","沪市检查 begin、end、total 与行数。深市核表头、基金身份、分页总数、日期重叠、币种和单位；单位不明的字段不收。",["fundKline","fundSzRows","fundSzTable"],exception("reroute","深市查错表","按官方界线把待查日期重新分组。原件内已有参考价时可本地复查，不用股票栏数据。",["stockRouting","fundSzRows"],"history","violet")),
    step("save","分批保留原件和日值","db","沪市存 kline，深市存 daily。深市收盘更正时，新版明示的前收即使数值相同也随收盘保存。旧补写的前收若与收盘错配，更新和入库去重都跳过该字段。新版再次确认同一数值时仍可保存。",["fundSaveBatch","fundSzOriginal","fundChanges","fundSaveFacts","fundSync"]),
    step("read","读取场内价和同日净值","chart","页面的最新净值可能晚于或早于报价日，折溢价必须使用报价日的同币种单位净值。涨跌优先依据与所选收盘匹配的交易所参考价。",["fundContext","fundPriceRef","fundDaily","fundQuoteUI"])
  ]
});

const fundManagerRecord = fundFact("nav","管理人净值","manager_nav","as_of 取净值归属日，public_day 受首次观察约束。payload 分别留 nav、cumulative_nav 和已披露币种。不能用累计净值给净申赎计价。",["fundManager","fundDisplay"]);
const fundExchangeNav = fundFact("exchange","交易所净值","exchange_nav / daily","深市 1833 对应 exchange_nav，沪市申赎清单中前一交易日的净值可进入 daily。按净值日对齐，另看可见日，不按下载日平移。",["fundSzRows","fundPCF"]);
fundSource({
  id:"etf-nav",feature:"stock-query/etf-quotes",related:["stock-query/etf-shares","stock-query/etf-return","fund-flows/flow"],
  title:"单位净值与累计净值",exchange:"基金管理人 · 交易所",code:"净值 / PCF",refs:{source:"R21c"},initial:"nav",
  see:["etf-quotes","etf-shares","etf-profile","etf-return"],
  note:"各页签代表不同产品或渠道。示例中的产品内部编号为合成值，不可用交易代码推测。",
  calls:[
    example("ht","华泰柏瑞","GET https://www.huatai-pb.com/common-web/chart/fundnettable/getFundNetTableJson\nfundcode=510300&from=2026-12-11&to=2026-12-14&pages=1-31&siteId={官网站点标识}",
      '{"isHb":false,"currentPage":1,"totalCount":2,"totalPage":1,"dataList":[\n {"fundcode":"510300","date":"2026-12-11","netvalue":{{prior}},"totalnetvalue":4.21},\n {"fundcode":"510300","date":"2026-12-14","netvalue":{{nav}},"totalnetvalue":{{cumulative}}}\n]}',
      "以 510300 为例。检查非货币基金、产品、页码和本段总数，最多 31 个归属日。",["navHuatai","fundCompany"]),
    example("south","南方","POST https://www.nffund.com/nfwebApi/fund/newValueList\nfundCode=510500&curPage=1&pageSize=31&startDate=20261214&endDate=20261214",
      '{"code":"ETS-5BP00000","data":{"jjjzList":{"pageNum":1,"pageSize":31,"size":1,"total":300,"isLastPage":true,"hasNextPage":false,"list":[{"fundCode":"510500","fdate":"20261214","fdate_ex":"2026-12-14","fundNav":{{south}},"ljfundNav":{{southTotal}}}]}}}',
      "total 可能是成立以来的总数。本段以 size、末页和无下一页为准。",["navSouthern","fundCompany"]),
    example("hx","华夏","POST https://fund.chinaamc.com/product/fundLishijingzhi.do\nfundcode=510050&beginDate=2026-12-14&endDate=2026-12-14&pageIndex=1",
      `<input id="fundcode" value="510050">
<input id="beginDate" value="2026-12-14">
<input id="endDate" value="2026-12-14">
<!-- let totalPage = '1', let currentPage = '1' -->
<table id="hoverBox1"><tr><th>净值日期</th><th>单位净值</th><th>累计净值</th></tr></table>
<table id="hoverBox1_1"><tr><td>2026-12-14</td><td>{{hx}}</td><td>{{hxTotal}}</td></tr></table>`,
      "核对页面隐藏的产品、起止日、currentPage、totalPage 和表头。非末页 20 行，一个月段至多两页。",["navHX","fundManager"]),
    example("js","嘉实","GET https://www.jsfund.cn/main/fund/159919/fundAnn.shtml\nPOST https://www.jsfund.cn/servlet/json\nfuncNo=741012&product_id={{product}}&type=1&start_date=2026-12-14&end_date=2026-12-14&curtpage=1&numperpage=20",
      '{"error_no":"0","results":[{"totalRows":1,"numPerPage":20,"totalPages":1,"currentPage":1,"data":[{"product_id":"{{product}}","fundcode":"159919","nav_date":"2026-12-14","relate_price":{{js}},"cumulative_net":{{jsTotal}},"money_type":""}]}]}',
      "先核对产品页代码及内部编号并复用映射。无映射、页面读取失败、返回了不同产品分别记录。",["navMap","navHarvest","fundManager"]),
    example("sz","深市净值",fundSzUrl+"1833&PAGENO=1&TABKEY=tab1&txtDmorjc=159919&txtKsrq=2026-12-14&txtZzrq=2026-12-14",
      "基金代码 ｜ 净值日期 ｜ 单位净值(元) ｜ 披露日期\n159919 ｜ 2026-12-14 ｜ {{exchange}} ｜ 2026-12-14",
      "按列名解析，日期和证券唯一。披露日须在归属日和观察日之间，没有公布日时用本地首次观察约束。",["fundSzRows","fundDisplay"]),
    example("shpcf","沪市申赎清单",fundShUrl+"COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C&FUNDID2=510300&isPagination=false",
      '{"sqlId":"COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C","result":[{"TRADE_CODE":"510300","TRADING_DAY":"20261214","PRE_TRADING_DAY":"20261211","NAV":"￥{{pcf}}"}]}',
      "当前清单只说明其明确列出的净值归属日。先核对已存原件和币种依据，不能推断历史每天都有清单。",["fundPCF","fundTask"]),
    example("szpcf","深市申赎清单",fundSzUrl+"sgshqd&TABKEY=tab1&PAGENO=1&txtJCorDH=159919&txtStart=2026-12-01&txtEnd=2026-12-14\nGET https://reportdocs.static.szse.cn/files/text/etf/ETF15991920261214.txt",
      "申购赎回清单\n基金代码：159919\n（2026-12-14）\n2026-12-11日 信息内容\n基金份额净值：{{szpcf}} 元",
      "普通单只同步先按月核对索引，最多 31 条、2 页。核实 jjdm 链接、文件名、基金代码、清单日与前一净值日后解析文件。",["fundSzPCF","fundTask"])
  ],
  fields:[
    column("nav","单位净值","dataList[].netvalue","4.0000","元/份","ht","nav","按 date 取正数，拒绝百分数字段。币种依次核对原始披露、当时档案和本地查询规则。"),
    column("prior","前日净值","dataList[0].netvalue","3.9600","元/份","ht","nav","上个交易日记录，须为同份额类别、同币种且在观察日可见。"),
    column("cumulative","累计净值","dataList[].totalnetvalue","4.2500","元/份","ht","nav","保存管理人披露值，不用它直接替代含分红再投资的总回报路径。"),
    ...[["south","南方","fundNav","ljfundNav","5.2300","5.6200"],["hx","华夏","单位净值","累计净值","2.8800","3.0100"],["js","嘉实","relate_price","cumulative_net","2.5000","2.6800"]].flatMap(([id,name,key,total,v,t])=>[
      column(id,name+"单位净值",key,v,"元/份",id,"nav","核对所选产品和本月归属日，按正值保存。缺失不以收盘价或盘中参考净值代替。"),
      column(id+"Total",name+"累计净值",total,t,"元/份",id,"nav","与单位净值分别检查，缺列或占位符单列为缺口。")
    ]),
    column("product","产品编号","产品页 product_id","123456","","js","mapping","同一产品页必须唯一指向目标代码，内部编号应为数字。已存对应关系不符时重新核对。"),
    column("exchange","交易所单位净值","1833 · 单位净值(元)","2.5000","元/份","sz","exchange","同归属日有可用的管理人正式净值时择优使用管理人记录，币种冲突不能静默采用默认。"),
    column("pcf","沪市清单净值","NAV / PRE_TRADING_DAY","3.9600","元/份","shpcf","exchange","按前一净值日入值，不能提前到清单发布前可见。更正值按首次发现更正的时点约束。"),
    column("szpcf","深市清单净值","前日信息内容 · 基金份额净值","2.4800","元/份","szpcf","pcf","只认唯一、正的每份净值。不要误用最小申购赎回单位的净值。")
  ],
  stores:[fundManagerRecord,fundExchangeNav,fundFact("pcf","深市清单","pcf","as_of 为清单日期，payload.nav_date 才是对应净值日。原件变更保留新公开版本。",["fundSzPCF","fundDisplay"]),
    stockRecord("mapping","产品映射","etf-product:{基金}","保留已核实的产品编号和产品页原件。只对该管理人与份额有效。",["navMap","fundSaveBatch"]),fundSegments],
  policy:[["管理人","每次同一个自然月内、最多 31 个日期。华夏、嘉实每页 20 条，华泰柏瑞和南方按 31 条请求；校验各自的总量与末页。"],["交易所","深市 1833 按月分页。沪市当前清单每基金一次，深市历史清单查月度索引后按缺失文件取。"+fundWait],...fundRetry,["来源失败",fundMonth]],
  trial:{label:"以嘉实某月 22 条有效记录为例，只计产品确认和管理人净值。",cases:[["首次",3,"核对产品 1 次，加 20 条和 2 条两页。"],["已有映射",2,"可复用产品映射，两页。"],["本地已齐",0,"回执和字段都满足要求。"]],note:"若映射变化或空表需要复核，实际发送另计。"},
  flow:[
    step("window","先核实管理人与产品","search","按目录定位管理人、代码和份额类别。管理人官网渠道仅适用于相应产品。货币基金及未接入产品保留说明。",["fundCompany","fundSync"],exception("mapping","映射缺失或失效","嘉实先从产品页核实内部编号。缓存编号错配或空回执时复查原页，只有映射真的变化才按新编号重查。",["fundSync","navMap"],"refresh","violet")),
    step("request","按归属月取净值","send","先重用已存原件和月回执，分页读取未核实区间。深市另查交易所净值，清单以自身可用范围为限。",["fundManager","fundSync","fundTask"],exception("retry","缺页或失败","重复日期、分页总量变化、产品不一致或单位无效时保留缺口。"+fundMonth,["fundManager","fundGaps",...fundSend],"refresh")),
    step("check","分清归属日与披露日","calendar","管理人历史表的日期是净值归属日。清单上的前日净值只能在清单可见后使用。检查各项正值、原币和披露状态。",["fundManager","fundPCF","fundSzPCF"],exception("currency","币种不明确","沪深 ETF 缺少币种时按查询日可用的档案补充，仍缺时用项目确认的人民币默认。明确冲突的净值币种留空。默认值不回写原件。",["fundRates","fundDisplay"])),
    step("save","分别留存原值和回执","db","净值和累计净值可独立有值。新披露或更正保留版本、原件、归属日和可见日。",["fundSaveBatch","fundGaps"]),
    step("read","按观察日选择可见版本","chart","正式管理人净值优先于深市 1833，两者都缺时可使用同日可见的清单等证据。单位净值显示最新归属日，折溢价另核收盘当日。",["fundDisplay","fundQuoteUI","fundNavUI"])
  ]
});

const fundSharesRecord = fundFact("share","挂牌份额","daily","payload.shares 存份数。以 fund、as_of 取当天和上一交易日，核对 share_scope 和 share_unit。旧行只在对应交易所地址和证券身份明确时还原范围。",["fundScope","fundDaily"]);
const shareDayQuery = "COMMON_SSE_ZQPZ_ETFZL_ETFJBXX_JJGM_SEARCH_L";
function shareDay(id,name,date,key) {
  return example(id,name,fundShUrl+shareDayQuery+"&SEC_CODE=510300&STAT_DATE="+date+"&isPagination=false",
    '{"sqlId":"'+shareDayQuery+'","result":[{"SEC_CODE":"510300","STAT_DATE":"'+date+'","TOT_VOL":"{{'+key+'}}"}]}',
    "同一只基金和一个统计日，结果至多一行。万份转份，不能用规模金额、成交量或另一只同指数基金的份额代替。",["fundShares","fundLate"]);
}
fundSource({
  id:"etf-shares",feature:"stock-query/etf-shares",related:["stock-query/etf-quotes","fund-flows/flow","fund-flows/member"],
  title:"ETF 份额与申赎估算",exchange:"上交所 · 深交所",code:"挂牌份额",refs:{daily:"R21b",nav:"R21c",events:"R21h"},
  see:["etf-nav","etf-review","etf-quotes","pool-flow"],
  calls:[
    shareDay("today","沪市当日","2026-12-14","shares"),shareDay("prior","沪市前日","2026-12-11","prior"),
    example("sz","深市份额",fundSzUrl+"scsj_fund_jjgm&PAGENO=1&TABKEY=tab1&jjlb=ETF&txtDm=159919&txtStart=2026-12-11&txtEnd=2026-12-14",
      "基金代码 ｜ 统计日期 ｜ 基金份额(万份)\n159919 ｜ 2026-12-14 ｜ {{sz}}\n159919 ｜ 2026-12-11 ｜ {{szPrior}}",
      "按月内缺少的日期段查询。用元数据解释表头，除万份外也识别标明为份的列。",["fundSzRows","fundLate"]),
    example("scale","沪市披露规模",fundShUrl+"COMMON_JJZWZ_JJLB_JJXQ_JJGM_CKLSGM_L&FUND_CODE=510300&START_DATE=20261201&END_DATE=20261214"+fundShPage,
      '{"sqlId":"COMMON_JJZWZ_JJLB_JJXQ_JJGM_CKLSGM_L","pageHelp":{"pageNo":1,"pageSize":100,"total":1},"result":[{"FUND_CODE":"510300","TRADE_DATE":"20261214","SCALE":"{{scale}}"}]}',
      "按月查历史规模，原表 SCALE 为人民币亿元。该值单独留存。报价卡里的估算规模由份额与单位净值计算。",["fundScale","fundReceipt"]),
    example("totals","日值与区间","GET /api/stocks/510300.SH/etf-query?days=60&nav_page=1",
      "本地 rows[].flow · 人民币元\n前 55 个交易日各 {{earlier}}\n12-08　{{earlier}}\n12-09　null（缺同日净值）\n12-10　{{zero}}\n12-11　{{friday}}\n12-14　{{monday}}",
      "观察窗口前已有可比的基准份额。合成示例中的 59 个可用日都是同一挂牌口径、同一币种，只有一天缺净值。前段等额日值用一行缩写，实际服务逐日求和。",["fundFlowTotals","fundTotalUI","fundDaily"])
  ],fields:[
    column("shares","当日总份额","result[].TOT_VOL","10200","万份","today","share","核实 SEC_CODE、STAT_DATE 及非负数，乘一万，保留挂牌份额口径。"),
    column("prior","前日总份额","上一交易日 TOT_VOL","10000","万份","prior","share","前一交易日由交易日历给出。周一可以对应上周五，遇到缺日不能继续往前找替代。"),
    column("sz","深市当日份额","基金份额(万份)","8200","万份","sz","share","核对类别 ETF、代码、日期、字段单位和各页完整性，万份转份。"),
    column("szPrior","深市前日份额","上一交易日 基金份额(万份)","8250","万份","sz","share","相邻日的单位和统计范围要一致。"),
    column("earlier","前段每日金额","rows[i].flow",400000,"元","totals","share","示例前 56 天各有一笔同额估算。每个有效日都要有相邻可比份额和当日净值。"),
    column("zero","12-10 金额","rows[i].flow",0,"元","totals","share","两日份额可比且没有变化，净值已取得。金额为零也计入有效日。"),
    column("friday","12-11 金额","rows[i].flow",1980000,"元","totals","share","可比份额增加 50 万份，乘同日单位净值 3.96 元。"),
    column("monday","12-14 金额","rows[i].flow",8000000,"元","totals","share","增加 200 万份乘当日单位净值 4 元。可回到当日净申赎估算逐项复核。"),
    column("gap","缺失日期数","rows[i].flow == null",1,"日","totals","share","12-09 缺单位净值，无法算当天金额。份额可用，12-10 仍可比较。"),
    column("scale","披露规模","SCALE","4.08","亿元","scale","scale","核实 FUND_CODE、TRADE_DATE、日期唯一与范围，乘一亿存人民币元。规模不反推份额。")
  ],stores:[fundSharesRecord,fundFact("scale","披露规模","daily","payload.reported_size_cny 是来源原值的单位换算。页面 size 在本地另算。",["fundScale","fundDaily"]),fundSegments],
  policy:[["每次","沪市一基金一统计日。深市按月内缺口分段和分页，手动跨日查询若仅当天未出可单查当天。"],["间隔",fundWait],...fundRetry,["空表","手动单只同步、目标为当天且单日请求合法空表时才可短暂复查。错码错日走校验失败，盘后单没有这项空表复查。"],["按月",fundMonth]],
  trial:{label:"仅算一只基金三天连续份额缺口，深市假设同月一页可容纳。",cases:[["沪市",3,"一个统计日一次。"],["深市",1,"同一个连续缺口一次。"],["深市只差今天",2,"先取一段，合法结果只缺今天，再查今天一次。"],["已齐",0,"按交易日和已存份额跳过。"]],note:"额外页面、网络重试、当日合法空表的复查、净值和公告另计。"},
  flow:[
    fundPoint,step("request","补日终份额缺口","send","只按单只记录逐月、逐交易日和字段查缺。旧池已有同日同值时，首次取得的单只份额仍要保存。沪市逐日、深市按段再分页。名为「规模」的列还要分清单位是份还是金额。",["fundFactRows","fundSync","fundShares","fundSzRows"],exception("retry","当日尚未发布","合法空表仅在符合条件的单日当日手动单复查。其他日期继续留缺，不能填零。"+fundMonth,["fundLate","fundSync",...fundSend],"refresh")),
    step("check","匹配前一交易日和折算","check","原始差等于当日份额减前一交易日份额。比较前先核对两日的挂牌类别、统计范围和单位，再按已知折算比例调整前日基数。单只详情和下载回执按实际份额日期核对凭据。普通区间和单日折算分开读取，普通日证明不能覆盖实际倍率及尾差。",["fundScope","fundDaily","fundConversion","fundEvidence","poolSplitFacts"],exception("uncertain","未确认或疑似折算","普通无疑点时单只页允许暂按 1 估算并标注。只有计划、比例冲突、疑似反向跳变等情况保留缺口。观察池只用已核实口径。",["fundConversion","fundReviewUI"])),
    step("save","保留原值和依据","db","份额、净值、公告范围和事件原件各有版本。估算申赎金额是本地计算值。",["fundSaveBatch","fundGaps"]),
    step("read","计算日值与区间小计","calc","可比份额差乘当日原始单位净值。5、20、60 日分别核算，完整 n 日需 n+1 个份额基点。单只页只合计币种、范围一致的有效日，标明小计、有效天数和估算日。真实零值计入。",["fundFlowTotals","fundDaily","fundShareUI"])
  ]
});

const fundIndexRecord = fundFact("index","公告条目","notice","按 fund、public_day、source 对应发布日期、原题和正文地址。目录页能证明某条公告出现，完整区间另看分页回执。",["fundIndexRead","fundContext"]);
const fundDocument = stockRecord("documents","已解析的产品文件","etf-documents:{基金}","按 URL 取原件编号 doc、公开日和文件信息。另核对具体事实行 original_id 与解析版本。已存文件可重放。",["fundSaveBatch","fundTask"]);
const fundReviewRecord = fundFact("review","公告核验范围","share_review","payload 记录 start、end、basis、status、page、pages、total、version 等。按版本核全页和原件，结合未决起点、未知公告日期与更正，区别已查零条和没有查询。",["fundNotices","fundReview"]);
const fundEventRecord = fundFact("event","折算和分红","event","as_of 为生效日。payload 记录类型、比例或每份分红和更正关系。经核实的取消只影响指定安排。",["fundEvent","fundContext"]);
const fundReportPath = "https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-08-28/510300_20260828_DEMO.pdf";
fundSource({
  id:"etf-review",feature:"stock-query/etf-shares",related:["stock-query/etf-holders","stock-query/etf-return","fund-flows/events"],
  title:"基金公告与折算核验",exchange:"上交所 · 深交所",code:"公告回执",refs:{disclosure:"R21h"},initial:"total",
  see:["etf-shares","etf-holders","etf-return","pool-events"],
  note:"目录、空回执与拆分正文分别演示不同情形。文件名和内容为合成示例。",
  calls:[
    example("sh","沪市目录",fundShNotices+"&START_DATE=2026-08-01&END_DATE=2026-08-31&type=inParams"+fundShPage,
      '{"sqlId":"COMMON_PL_JJXX_JJGG_L","pageHelp":{"pageNo":1,"pageSize":100,"total":1,"pageCount":1},"result":[{"SECURITY_CODE":"510300","SSEDATE":"{{public}}","TITLE":"示例基金2026年中期报告","URL":"'+fundReportPath+'"}]}',
      "按披露日查询，原题和地址用于定位报告。核对查询标识、证券、各页总数和交易所公告路径。",["fundIndex","fundReceipt"]),
    example("sz","深市目录","POST https://www.szse.cn/api/disc/announcement/annList\n"+'{"stock":["159919"],"channelCode":["etfNotice_disc"],"seDate":["2026-08-01","2026-08-31"],"pageNum":1,"pageSize":100}',
      '{"pageNum":1,"pageSize":100,"announceCount":1,"data":[{"secCode":["159919"],"publishTime":"{{szDate}} 09:00:00","title":"示例基金中期报告","attachPath":"/disc/finalpage/2026-08-27/demo.pdf"}]}',
      "基金频道每页 100 条，与股票公告频道的每页 50 条分开。核准 attachPath 后定位深市正文。",["fundIndex","fundIndexRead"]),
    example("empty","已查零条",fundShNotices+"&START_DATE=2026-12-12&END_DATE=2026-12-14&type=inParams"+fundShPage,
      '{"sqlId":"COMMON_PL_JJXX_JJGG_L","pageHelp":{"pageNo":1,"pageSize":100,"total":{{total}},"pageCount":0},"result":[]}',
      "若回执完整、无更正或待决事件，本例相邻份额可按普通日比例 1 比较。仅有空数组或缺页不能证明已查无事件。",["fundIndex","fundNotices","fundConversion"]),
    example("split","折算结果","GET https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-09-15/510300_20260915_DEMO.pdf",
      "关于示例证券投资基金份额折算结果的公告\n基金代码：510300\n折算生效日：2026年9月14日\n每一份原基金份额折算为{{factor}}份",
      "另一独立事件样例。下载链接来自已核对的目录，比例是每份旧份额换得的新份额。",["fundEvent","fundNotices"])
  ],
  fields:[
    column("public","沪市披露日","SSEDATE","2026-08-28","","sh","index","核准证券代码、标题、URL 和查询区间。报告期末可能早于披露日。"),
    column("szDate","深市披露日","publishTime[:10]","2026-08-27","","sz","index","secCode 必须恰好包含一次目标代码。按交易所公告地址规则还原 PDF。"),
    column("total","公告总数","pageHelp.total","0","条","empty","review","完整回执显示零条才可作为该范围的证据。不能仅凭本地没有公告就认定未折算。"),
    column("factor","实际折算比例","正文 · 每一份原份额折算为","2","倍","split","event","检查基金、事件类型、生效日、换算方向和唯一正比例。计划、最小申赎单位调整不能视为实际折算。")
  ],stores:[fundIndexRecord,fundReviewRecord,fundEventRecord,fundSegments],
  policy:[["按披露日","按自然月查目录，近期公告优先。两市每页 100 条，沪市总数不超过 100,000，深市不超过 30,000。正文另按需读取。"],["传输",fundWait],...fundRetry,["本地复查","只复核已存页与原件，不会自动发网络请求。需要新增原件时由下载流程处理。"]],
  trial:{label:"一个月的完整目录加需要新读的原件。",cases:[["明确为零条",1,"查询第一页，核实总数为 0 并保存回执。"],["125 条，缺 2 份",4,"两页目录再取两份正文。"],["本地复核",0,"重放已存的分页和原件。"]],note:"同一篇公告不重复取用，失败重发另计。"},
  flow:[
    step("window","按市场定位公告窗口","calendar","确认证券、披露日区间和已保存页。当天查过的最后一日可能还有新披露，续查要覆盖。",["fundTask","fundIndex"]),
    step("request","读齐目录与相关正文","send","逐页核证券、日期、条数和链接，保留完整零条页。抽取相应的定期报告、产品文件、折算及分红正文。",["fundIndex","fundNotices"],exception("retry","页不全或文件失败","保留已存页、待取文件和未决区间。已核实的零条页可以使用，读取失败或缺页不能视作零条。",["fundNotices","fundTask","stockNet"],"refresh")),
    step("check","比对计划、结果和更正","check","按生效日匹配实际结果。取消和更正先核对原安排。相邻份额之间多日发生事件时按生效日连乘，每个生效日只接受唯一正比例。",["fundEvent","fundConversion","fundContext"],exception("risk","疑点留空","折算计划未落地、日期不明、比例冲突或反向跳变待查时不算。反向跳变检查同时看净值变动至少 25%、份额变化方向相反，二者比值乘积距 1 不超过 15%。",["fundDaily","fundConversion"])),
    step("save","绑定回执和事件原件","db","同一个区间、版本的全套分页与原件一起核对。保留普通区间、未决原因、分红复核状态及已更正的事件。",["fundNotices","fundSaveBatch"]),
    step("read","区分已核实与暂估","calc","单只页缺少普通日证据但无已知风险时可标暂按 1 估算。观察池还需完整核实。份额和净值反向跳变待核时，普通日证明不能消除疑点，回执不增加已核实天数。后见资料不得提前成为历史当时可见事实。",["fundReview","fundConversion","fundReviewUI"])
  ]
});

// 同一份基金文件可以供多个页面读取，目录、正文、原值、页面各自定位。
const fundReportPolicy = [["每次","优先解析已存原件。两市均按月查公告目录、每页 100 条，从核实的链接按需逐份下载正文。"],["传输",fundWait],...fundRetry,
  ["文件未齐","能确认的字段可先用。已登记但未取得的文件单独保留，不能把漏取报告当作当期没有披露。"]];
const reportTrial = {label:"按一个公告区间和本页需要的正文计数。",cases:[
  ["已有正文",0,"所需原件已存，直接重新解析。"],["一页和一份",2,"公告目录一页，加一份正文。"],["两份均缺",3,"同一页中有两份待下载正文，目录只算一次。"]
],note:"不包括其他月份和失败重试。页数和 PDF 内的表格数分别统计。"};
function reportSteps(inspect,issue,read,links) {
  return [
    step("window","按观察日查披露目录","calendar","选择对应交易所、基金和披露日期区间，按当时可见的目录查原件。报告期和公告日期分开，按版本确认生效范围。",["fundIndex","fundTask"]),
    step("request","复用原件或按链接下载","send","先看已存文件和解析版本，再取登记目录里的缺失正文。同一文件可能同时产生档案、持有人和组合等多类记录。",["fundTask","fundSaveBatch"],exception("retry","目录或正文未齐","缺页、正文失效、证券身份不明或解析错误时保留待补原因。能从本机原件恢复的部分不重新取数。",["fundTask","fundGaps",...fundSend],"refresh")),
    step("check","核对原文与口径","check",inspect,links,exception("gap","字段无法核准",issue,links)),
    step("save","保存原件、页码和版本","db","按基金、资料类别和归属日保留口径与可见日。原件和结构化字段分别追踪。文件中不同页可提供不同字段。",["fundSaveBatch","fundSaveFacts",...links.slice(0,1)]),
    step("read","按可见资料展示", "chart",read,links)
  ];
}
const fundProfileRecord = fundFact("profile","产品档案","profile","按字段核对 as_of、public_day 与 source 中的页码。产品资料概要按披露日生效，报告还要看报告期。目录只补它能证明的挂牌信息。",["fundProfile","fundContext"]);
fundSource({
  id:"etf-profile",feature:"stock-query/etf-profile",title:"基金档案与费率",exchange:"基金产品资料概要",code:"产品文件",refs:{identity:"R21a",catalog:"R20a / R20b"},
  see:["fund-list","etf-review","etf-return","etf-nav"],initial:"management",
  calls:[
    example("summary","产品资料概要","GET https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-06-15/510300_20260615_DEMO.pdf",
      "基金代码 510300　基金全称 示例证券投资基金\n基金合同生效日 {{established}}\n基金管理人 {{manager}}\n基金份额计价币种 {{currency}}\n标的指数 沪深300指数\n业绩比较基准 {{benchmark}}\n基金运作相关费用（年费率）\n管理费 {{management}}%　托管费 {{custody}}%",
      "公告索引选中本基金的产品资料概要，标题和 PDF 均为合成。只取有唯一依据的费率和基准。",["fundProfile","fundIndex"]),
    example("listing","目录档案","GET /api/stocks/510300.SH/etf-query?days=60&nav_page=1",
      '{"profile":[{"name":"交易代码","value":"510300"},{"name":"上市日","value":"{{listed}}"}]}',
      "本例上市日期来自挂牌目录。市场和代码共同确认档案身份，其他基金即使跟踪同一指数也不能共用。",["fundSh","fundContext","fundDetails"])
  ],
  fields:[
    column("management","管理费率","基金运作相关费用 · 管理费","0.15","%/年","summary","profile","取唯一确定年费率的百分数值。分档、浮动、优惠或互相冲突时不取单一费率。"),
    column("custody","托管费率","托管费","0.05","%/年","summary","profile","与管理费独立核对。不能把成本合计、申购费或销售服务费当托管费。"),
    column("established","成立日","基金合同生效日","2020-04-20","","summary","profile","核实产品身份，保留合同生效日。它与上市日分别限制资料和场内交易范围。"),
    column("manager","基金管理人","基金管理人","示例管理人","","summary","profile","示例展示标签位置。管理人变更按文件版本生效，净值接入另看适配关系。"),
    column("currency","净值币种","基金份额计价币种","人民币","","summary","profile","净值和场内交易币种分别识别。冲突需要核对，默认币种仅在查询时使用。"),
    column("benchmark","比较基准","业绩比较基准","沪深300指数收益率","","summary","profile","按原文匹配唯一指数。只写标的指数时必须回到同份文件解读，不能从基金简称猜测。"),
    column("listed","上市日","listed_on → profile[上市日]","2020-05-08","","listing","funds","目录统计日不能晚于观察日。上市前不产生场内价格。")
  ],stores:[fundProfileRecord,fundListRecord,fundDocument],
  policy:fundReportPolicy,trial:reportTrial,
  flow:reportSteps("核对产品代码、名称、生效日、管理人、币种、基准和费用表。按字段留原文和页码，不采用其他基金的费率。",
    "无法定位本基金时不抽取。费率的条件或分档不明确时单项留空。基准名称可展示但不表示已有正式行情。",
    "按不晚于观察日的资料逐字段取适用日期和公开版本，年费率补百分号，资料待补显示占位。",["fundProfile","fundContext","fundProfileUI"])
});

const fundPortfolioRecord = fundFact("portfolio","投资组合","portfolio","payload.positions 记组别、序位、证券、权重与页面依据，assets 保留金额和原比例，industries 保留行业权重。rank_verified 决定能否汇总。",["fundPDF","fundPortfolio"]);
fundSource({
  id:"etf-portfolio",feature:"stock-query/etf-portfolio",title:"重仓股、资产与行业",exchange:"基金定期报告",code:"报告期末",refs:{position:"R21d",asset:"R21e",industry:"R21f"},
  see:["etf-holders","etf-review","etf-profile"],initial:"weight",
  note:"合成例中基金只持有三只股票，三行合计与股票公允价值一致，允许核实完整排名。",
  calls:[
    example("positions","股票持仓","GET "+fundReportPath,
      "报告期末 2026-06-30 · 所有股票投资明细\n排名 ｜ 代码 ｜ 名称 ｜ 公允价值(元) ｜ 占基金净资产\n{{rank}} ｜ 600001 ｜ 示例甲 ｜ {{value}} ｜ {{weight}}%\n2 ｜ 002001 ｜ 示例乙 ｜ 120000000 ｜ {{second}}%\n3 ｜ 600002 ｜ 示例丙 ｜ 80000000 ｜ {{third}}%",
      "从基金公告目录取得报告。示例是同一合成报告的不同章节，翻看其他表格无需再请求。",["fundIndex","fundPDF"]),
    example("assets","资产配置","GET "+fundReportPath,
      "期末基金资产净值 {{net}} 元\n期末基金总资产 410000000 元\n类别 ｜ 金额(元) ｜ 占基金总资产比例\n股票 ｜ {{stock}} ｜ {{raw}}%\n银行存款和结算备付金合计 ｜ {{cash}} ｜ 12.20%",
      "报告原表列出的是占总资产比例。页面依据相同期间、相同口径的净资产重算。",["fundPDF","fundPortfolio"]),
    example("sector","行业分布","GET "+fundReportPath,
      "按行业分类的股票投资组合\n代码 ｜ 行业 ｜ 公允价值(元) ｜ 占基金净资产比例\nC ｜ 制造业 ｜ 240000000 ｜ {{sector}}%\nI ｜ 信息技术服务 ｜ 120000000 ｜ 30.00%",
      "保留报告的分类和分组。展示各行原占比，按权重降序排列。",["fundPDF","fundPortfolio"])
  ],
  fields:[
    column("rank","持仓排名","股票投资明细 · 序号","1","名","positions","portfolio","同一组序号不能重复，核实跨页连续性和原组别。分组前十不自动转为全基金前十。"),
    column("value","股票公允价值","持仓明细 · 公允价值",160000000,"元","positions","portfolio","按表头核清元或万元。核齐所有分组并与股票投资金额一致后才能按金额重排。"),
    ...[["weight","第一名权重","40.00"],["second","第二名权重","30.00"],["third","第三名权重","20.00"]].map(([id,name,n])=>column(id,name,"股票明细 · 占基金净资产比例",n,"%","positions","portfolio","核对股票、组别、原排名和非负权重。完整持仓可按同一证券合并后以公允价值除以净资产重新排序。")),
    column("net","期末净资产","基金资产净值",400000000,"元","assets","portfolio","必须与金额同一报告期且为正。这是重算分母，原始依据在报告，页面使用已计算的 weight。"),
    column("stock","股票资产","资产组合 · 股票",360000000,"元","assets","portfolio","先按金额单位归一，再除以净资产。与完整证券持仓金额合计对照。"),
    column("cash","现金类资产","银行存款和结算备付金合计",50000000,"元","assets","portfolio","只用所列类别金额，不用一减股票占比估计剩余资产。"),
    column("raw","原表比例","占基金总资产比例","87.80","%","assets","portfolio","原表分母为总资产，保留在 raw_weight 中。本例页面上股票占净资产 90%。"),
    column("sector","制造业占比","行业分布 · 占基金净资产比例","60.00","%","sector","portfolio","读取该行原比例。区分指数、积极和不同市场的组别，同名行业不自动合并。")
  ],stores:[fundPortfolioRecord,fundDocument,fundIndexRecord],
  policy:fundReportPolicy,trial:reportTrial,
  flow:reportSteps("识别报告期、份额代码、章节、金额单位和列头。完整股票明细与投资金额对平后才能合并同证券、重排前十。资产金额改按净资产作分母。",
    "重复排名剔除受影响组。只给部分组别时保留原组和披露排名，不硬凑前十。明确无股票、货币基金不适用和报告缺失分别处理。",
    "只用观察时点已披露的报告。最新视图的分项可另取较早有值的报告并标出处，指定报告期不跨期挪用。行业按占比降序展示。",["fundPDF","fundSelect","fundPortfolioUI"])
});

const fundHolderRecord = fundFact("holders","份额持有人结构","holders","按基金、期末、公开版本和份额口径取 institution、institution_shares、personal。原始列另留 reported_institution、reported_institution_shares、feeder_shares、personal_shares 及可核实的 total_shares。",["fundHolderRows","fundHolders"]);
fundSource({
  id:"etf-holders",feature:"stock-query/etf-holders",related:["fund-flows/institution"],title:"基金持有人结构",exchange:"中期报告 · 年度报告",code:"期末份额",
  refs:{holders:"R21g",notices:"R21h"},initial:"institution",see:["etf-review","etf-portfolio","pool-holders"],
  calls:[
    example("now","本期中报","GET "+fundReportPath,
      "报告期末 {{period}}　基金总份额 {{total}} 份\n机构投资者 {{institution}} 份（{{reported}}%）\n个人投资者 {{personal}} 份（{{personalRate}}%）\n联接基金 {{feeder}} 份（10.00%）",
      "同一份额范围，本例机构、个人及联接三列相加正好是总份额，联接单列。取全体持有人结构，不取前十大持有人推算。",["fundIndex","fundHolderRows"]),
    example("old","上期年报","GET https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-03-27/510300_20260327_DEMO.pdf",
      "报告期末 2025-12-31　基金总份额 {{before}} 份\n机构投资者 {{old}} 份（60.00%）\n个人投资者 36000000 份（40.00%）",
      "示例选取同一份额、同一范围的相邻上期，上一期的机构栏已包含应计部分。",["fundHolderRows","fundHolders"])
  ],fields:[
    column("period","报告期末","报告期末","2026-06-30","","now","holders","按真正披露日判断能否看到本期。本例 8 月 28 日披露 6 月 30 日的结构。"),
    column("total","报告总份额","期末基金份额总额",100000000,"份","now","holders","确认同范围且为正。若多类别只能识别挂牌类别，不能把全基金总份额拿来作个别类别分母。"),
    column("institution","机构原份额","机构投资者 · 持有份额",55000000,"份","now","holders","核数量、比例与分母是否相符，依列序识别机构和个人，另查联接是否已在内。"),
    column("reported","原报机构比例","机构投资者 · 占总份额比例","55.00","%","now","holders","原列保留。比例差容限取 0.011 个百分点和披露末位半个单位中的较大值。"),
    column("personal","个人份额","个人投资者 · 持有份额",35000000,"份","now","holders","与报告个人比例、总数核对，不能把前十大之外的人一律归为个人。"),
    column("personalRate","个人占比","个人投资者 · 占总份额比例","35.00","%","now","holders","直接保留披露比例。若不能核对总数，要看原列本身是否可用。"),
    column("feeder","联接基金","联接基金 · 持有份额",10000000,"份","now","holders","仅在确认独立列示时加到机构。若原机构已含联接，不重复相加。两种解释都不能证实时留缺。"),
    column("before","上期总份额","上期末基金份额总额",90000000,"份","old","holders","本期中报的上期取上年末。年报的上期取同年中报。"),
    column("old","上期机构份额","上期机构投资者 · 持有份额",54000000,"份","old","holders","要求相同统计范围或有明确的可比说明。百分比变化需要上期份额为正。")
  ],stores:[fundHolderRecord,fundDocument,fundIndexRecord],
  policy:fundReportPolicy,trial:reportTrial,
  flow:reportSteps("按中报、年报选期，核对同一份额类别、单位、机构和个人各自比例以及联接包含关系。机构占比与机构份额是两个指标。",
    "没有可比上期时只展示本期。分母不一致、联接是否已包含无法确认时不强行归并，也不拿当天市场份额当报告分母。",
    "本期机构占比减上期是百分点变化，机构份额与上期相比才是增长百分比。缺字段时同范围历史值需标出原报告，不能直接代入本期变化。",["fundHolderRows","fundHolders","fundHolderUI"])
});

fundSource({
  id:"etf-return",feature:"stock-query/etf-return",title:"基金收益和比较基准",exchange:"产品文件 · 上交所",code:"区间收益",refs:{nav:"R21c",benchmark:"R21h"},
  see:["etf-profile","etf-nav","etf-review"],initial:"end",
  note:"用三个交易日的合成路径演示窗口算法。页面可选 20、60、120、250 日，实际日期看各卡标注。",
  calls:[
    example("benchmark","基准日 K","GET https://yunhq.sse.com.cn:32042/v1/sh1/dayk/000300?begin=20261210&end=20261214&period=day&select=date,open,high,low,close,volume,amount",
      '{"code":"000300","begin":0,"end":3,"total":3,"kline":[\n [20261210,3980,4030,3950,{{start}},30000000,16000000000],\n [20261211,4000,4030,3910,{{mid}},33000000,17000000000],\n [20261214,3970,4080,3960,{{end}},34000000,18000000000]\n]}',
      "本例同份产品资料明确披露沪深 300 指数收益率。这里取比较基准点位，交易标的仍是 510300.SH。",["fundAssign","fundBenchmark","fundIndexIds"]),
    example("nav","基金净值路径","GET https://www.huatai-pb.com/common-web/chart/fundnettable/getFundNetTableJson\nfundcode=510300&from=2026-12-10&to=2026-12-14&pages=1-31&siteId={官网站点标识}",
      '{"isHb":false,"currentPage":1,"totalCount":3,"totalPage":1,"dataList":[{"fundcode":"510300","date":"2026-12-10","netvalue":{{firstNav}}},{"fundcode":"510300","date":"2026-12-11","netvalue":{{lowNav}}},{"fundcode":"510300","date":"2026-12-14","netvalue":{{lastNav}}}]}',
      "演示完整无分红、无折算且币种相同的一小段。遇到真实分红和折算需要分别核对，不直接拿累计净值相除。",["navHuatai","fundStep","fundPath"])
  ],fields:[
    ...[["start","起点","4000"],["mid","中间日","3960"],["end","终点","4060"]].map(([id,title,v],i)=>column(id,title+"点位","kline["+i+"][4]",v,"点","benchmark","base","核对唯一有效的基准定义、交易日、同币种正点位。不能把 ETF 份额价格当指数点位。")),
    ...[["firstNav","起点","4.0500"],["lowNav","中间日","3.9600"],["lastNav","终点","4.0000"]].map(([id,title,v],i)=>column(id,title+"净值","dataList["+i+"].netvalue",v,"元/份","nav","nav","使用同基金同币种的单位净值，逐日核对折算、分红与再投资；有口径一致的总回报指数时优先使用。"))
  ],stores:[fundFact("base","比较基准点位","daily","payload.benchmark 保存正收盘点位，benchmark_id 留指数身份，benchmark_currency 为适用币种。区间收益、收益差和回撤由查询层计算。",["fundBenchmark","fundWindows"]),fundManagerRecord,fundProfileRecord,fundEventRecord],
  policy:[["取数范围","由已披露的比较基准和实际允许的行情清单决定。连续缺失交易日倒序分组，同一指数每组首尾相差不超过 90 个自然日。"],["传输",fundWait],...fundRetry,["暂缓","基准批次连续失败 3 次或遇 401、403、429 时停止余下窗口，留下待续传原因。"]],
  trial:{label:"只计算比较基准日 K，基金净值与产品文件另计。",cases:[["同一段",1,"同一基准，一段连续缺日，日期跨度未超限。"],["分两段",2,"中间已有合格记录，前后分开。"],["未接入",0,"基准不在对应可用清单，记录缺口，不换成相近指数。"]],note:"手动可补范围可能大于盘后范围。已齐点位会复用。"},
  flow:[
    step("identity","从文件确认基准","book","从同份产品资料或定期报告识别比较基准，按披露可见性和生效区间分配交易日。文件只写标的指数时只在同一文件内解读。",["fundAssign","fundProfile"],exception("unknown","口径不唯一","复合基准、同日定义冲突或行情未接入时提示缺失。仅手动范围可用时标记需要手动更新。",["fundBenchmark","fundIndexIds"])),
    step("request","只取明确缺失的点位","send","先查已存点位、币种及指数身份，将缺失区间按基准和交易日切分。单只普通更新与手动扩展范围分别校验。",["fundBenchmark","fundTask"],exception("retry","基准请求失败","短重试后仍无结果则保留缺口。连续失败三批或指定的拒绝、限流状态暂缓余下窗口，不影响基金自身已有数据。",["fundBenchmark","stockNet"],"refresh")),
    step("check","核对逐日再投资路径","check","有合格总回报序列时按同币种序列归一。否则逐日用今日净值 × 折算比例 ×（1 + 每份分红 ÷ 再投资净值）÷ 前日净值连乘。无分红时括号为 1。",["fundStep","fundPath"],exception("event","分红或折算不确定","核实除息日、币种和再投资依据。符合普通当日再投资条件时可用当天净值并标估算。延期、同日折算与分红顺序不明、固定净值缺分配依据时留缺。",["fundStep","fundConversion"])),
    step("save","保存日值和身份","db","独立保留各自的净值、基准与事件依据。取数时保留版本，不固定存储每个可选周期的收益率。",["fundSaveBatch","fundBenchmark"]),
    step("read","逐项核对卡片区间","chart","以首日归一为 1，逐日跟踪峰值。仅完整路径可给最大回撤。各卡片可分开查找最近可用区间，收益差必须用同一窗口、可比币种，不能直接相减不同日期的两张卡。",["fundWindows","fundPath","fundPathUI"])
  ]
});

// 观察池当前视图复用成员日值。旧批次仍按自身的输入、计量和授权规则核对。
const poolQuery = "GET /api/etf-flow/snapshots/{snapshot_id}?mode=current&period=60&end=2026-12-14&daily_revision={日值版本}";
const poolReadRule = "先按 /api/etf-flow/current 取得已发布版本。按 snapshot_id、分组、日期和可用的 daily_revision 查本地，窗口可选 20、60、120、260 日。按当前观察池事后回算，不能当作当时已知的判断。";
const poolSnapshot = record("pool","观察池版本","current_publication → publication → document","domain_id = etf，subject = etf-flow。若仅保留名单元数据，按 state 的 etf / pool-metadata 查原快照。按配置、规则、准入和证据引用还原，未自动变更成员。",["poolStore","poolEvidence","poolVersion"]);
const poolMemberRecord = record("daily","当前成员日值","etf_query_fact · fund + as_of","按观察池交易所和代码映射为基金身份。查各可见版本的 kind、payload、public_day 与 original_id。成员的 daily_sources 给出实际使用的字段、渠道、可见日和引用。",["poolData","poolSources","fundDisplay"]);
const poolAdjustmentRecord = record("factor","已确认普通区间与折算","adjustment → document · source_ids","按 member_id、start、end、kind 和 confirmed_at 核对 factor、tail 及来源对象。已切换的沪市成员按有份额的日期单独复用已确认折算凭据，不带入旧份额。倍率或尾差冲突时金额留缺。",["poolAdjustment","poolSplitFacts","poolSaveAdj","poolData"]);
const poolOriginals = "沿观察池发布清单的 configuration_ref、admission_refs 和证据版本追到具体成员。报告、事件及折算以各自来源编号和定位查 original_object，保留披露和确认时间。共用的行情原件另按 etf_query_fact.original_id 核查。";
const poolReadPolicy = [["每次","取得本地版本后按快照查一次所选范围。更改日期、分组或周期重新读对应结果，缓存须与日值版本一致。"],["外部请求","0 次。复用日值时只刷新本地数据。正式行情下载、旧批次授权与本地查询分开。"],["版本变化","日值版本、成员配置或规则不符时停止拼接，重新读取当前版本。没有资料的日期保留缺失。"]];
const poolTrial = {label:"这里只统计观察池查看动作对外发送的请求。",cases:[["切换周期",0,"按本地版本取图表。"],["刷新本地数据",0,"重读当前日值与依据，不启动单只更新。"],["复查依据",0,"按来源编号在本地核对已保存原件。"]],note:"实际补数另见单只 ETF 下载。"};
function poolGuide(data) {
  return registerSource({guide:"etf-inputs",local:true,policy:poolReadPolicy,trial:poolTrial,read:poolReadRule,evidence:poolOriginals,
    exchange:"本地观察池",note:"示例成员、数值和版本均为合成数据，不能据此判断真实资金方向。",...data});
}
const poolVersionStep = step("window","锁定名单与日值版本","calendar","按成员核对覆盖期、上市日、交易日与可知日。当前目录缺少成员时按固定名单的交易所和代码定位，不依赖自选或浏览记录。档案也缺上市日时，核对发布中的上市日凭据。净值按归属日判断，上市前净值不能触发切换或重建覆盖。非负份额、正净值或有效收盘可触发切换，沪市只认日 K 收盘。仅有档案、公告或基准时沿用原发布，已清空的行情不恢复。成员事实序号与指纹、目录版本和公告覆盖共同决定版本。历史更正同样会使缓存失效。",["poolVersion","fundProfileVersion","poolListing","poolDay","poolStore"]);
const poolRequest = step("request","同一版本读取成员日值","db","在同一读事务核对成员身份与版本，释放读锁后校验。切换前可展示原发布，切换后单只详情和观察池只读单只日值。旧池晚到的份额不能补缺或覆盖新值。观察池也不另建行情副本。",["poolVersion","poolData","fundFallback","fundRead","poolClient"],exception("retry","版本冲突或缺值","版本变更重新读当前快照。资料不足保留当日缺口和原因，不沿用前一日，不自动触发网络取数。",["poolData","poolRead"],"refresh"));
poolGuide({
  id:"pool-member",feature:"fund-flows/member",related:["fund-flows/flow"],title:"单只走势与净流入",code:"成员日值",
  refs:{daily:"R21b / R21c",adjust:"R11 / R21h"},see:["etf-shares","etf-nav","etf-quotes","pool-events","pool-flow","pool-context","pool-batch"],
  calls:[
    example("day","成员读数",poolQuery,
      '{"members":[{"code":"510300","metrics":{"date":"2026-12-14","shares":"{{shares}}","comparable_previous":"{{prior}}","delta":"2000000","nav":"{{nav}}","amount":"{{amount}}","turnover":"{{turnover}}","close":"{{close}}"}}]}',
      "本例来自同一只基金、同一币种的 12 月 11 日和 14 日。小数和金额在接口中按字符串保留精度。",["poolMember","poolRead","poolClient"]),
    example("adjust","普通日依据","本地 读取该成员的已确认普通区间并比对共用日值",
      '{"kind":"normal","factor":"{{ratio}}","tail":"{{tail}}","start":"2026-12-11","end":"2026-12-14"}',
      "当前示例属于已核准的普通区间，换算倍率 1，尾差 0。确有折算时必须另核逐日证据。",["poolData","poolAdjustment"]),
    example("series","区间累计",poolQuery,
      "members[i].series[].metrics.amount\n合成窗口内连续 60 个交易日，每日 {{amount}} 元，含观察日。",
      "这是资料齐全的独立情形，用等额序列演示累计。与单只页缺一个净值的示例分开。实际逐日独立估算，不能用最后一天的值乘天数。",["poolTotals","poolRead"])
  ],
  fields:[
    column("shares","当日份额","members[].metrics.shares",102000000,"份","day","daily","从对应日期 shares 读取。观察池和单只页按同一市场、同一代码定位。"),
    column("prior","可比前份额","metrics.comparable_previous",100000000,"份","day","daily","前一交易日份额乘倍率再加尾差。对照共享日值确认倍率一致。分母为零时无变化率。"),
    column("nav","同日单位净值","metrics.nav","4.0000","元/份","day","daily","只取同日人民币单位净值。净值缺失不一定影响份额日变化。"),
    column("amount","单日估算","series[].metrics.amount",8000000,"元","series","daily","按每日可比的份额增减乘对应净值。真实零也占一天。"),
    column("turnover","成交额","metrics.turnover",120600000,"元","day","daily","来自本基金有效成交金额。成交额不等于资金净流入。"),
    column("close","场内价","metrics.close","4.040","元","day","daily","取同日人民币报价，与净值各自保留，不用成交价给申赎计价。"),
    column("ratio","普通日倍率","adjustment.factor",1,"倍","adjust","factor","只复用观察池已确认的普通区间，疑似事件和未决事项优先核实。"),
    column("tail","普通日尾差","adjustment.tail",0,"份","adjust","factor","本例已确认无尾差。真实折算按证据调整，不把未知默认成零。")
  ],stores:[poolMemberRecord,poolAdjustmentRecord,poolSnapshot],
  flow:[poolVersionStep,poolRequest,
    step("check","校准相邻日份额","check","共用日值需 conversion_status 为 verified。存在调整时核对前日份额 × 倍率，再加核实尾差。无调整时只允许已核实、可比差等于原始差的普通日。反向跳变未查明时不计金额。",["poolMember","poolData","fundConversion"],exception("wait","未确认或缺净值","无份额、无前一交易日、折算未核实、调整后为负、缺人民币净值分别提示。暂按比例 1 的单只读数不能当成已核实。",["poolMember"])),
    step("compute","计算金额和成交占比","calc","当日份额减可比前份额，再乘单位净值。成交占比另用成交额除以日终份额与净值之积。无法区分机构与个人。",["poolMember"]),
    step("read","单只逐日与累计","chart","观察池单只按最近 5、20、60 个实际交易日求和，缺任何一日金额就不报完整累计。它与单只查询页标出的部分小计口径不同。",["poolTotals","poolMemberUI"])
  ]
});
poolGuide({
  id:"pool-flow",feature:"fund-flows/flow",title:"观察池净申赎与有效成员",code:"当日 · 5 日 · 20 日",
  refs:{inputs:"R21b / R21c",confirmed:"R11 / R21h"},see:["pool-member","pool-events","pool-holders","pool-batch","etf-shares"],
  calls:[
    example("day","当日汇总",poolQuery,
      '{"summary":{"evaluation":{"active_count":{{active}},"ready_count":{{ready}},"valid_count":{{valid}},"partial":false,"amount":"{{today}}"}},"members":[\n'+
      ["first","second","third","fourth"].map(key=>' {"metrics":{"amount":"{{'+key+'}}"}}').join(",\n")+"\n]}",
      "四个合成成员均满足准入、今日金额和此前 60 日基线要求。只有本轮有效的成员进入当天合计。",["poolEval","poolRead"]),
    example("history","历史累计",poolQuery.replace("period=60","period=20"),
      "series[].evaluation.amount · 单位元\n前 15 个交易日各 {{early}}\n随后 4 个交易日各 {{recent}}\n观察日 {{today}}",
      "示例按相同值分段缩写。服务逐日合计，没有把重复记录合并存成天数。每个交易日仍独立核对成员与缺口。",["poolTotals","poolRead"]),
    example("rules","规则与覆盖","GET /api/etf-flow/current\n"+poolQuery,
      '{"summary":{"evaluation":{"c2":{"positive_count":{{up}},"negative_count":{{down}},"denominator":{{valid}}}}},"rule":{"window":{{window}}}}',
      "以四只有效成员演示方向分母。零变化只计入分母。参数未确认时不能输出满足条件的结论。",["poolC1","poolC2","poolRuleUI"])
  ],
  fields:[
    ...[["first","成员甲",8000000],["second","成员乙",-2000000],["third","成员丙",4000000],["fourth","成员丁",0]].map(([key,name,v])=>column(key,name+"金额","members[].metrics.amount",v,"元","day","daily","按 valid_ids 核实资格后计入。原始路径为相邻份额、折算依据和同日净值，成员甲可展开核对。")),
    column("today","全池当日额","summary.evaluation.amount",10000000,"元","day","daily","先以原始精度合计，页面按亿元显示。没有有效成员时留空。"),
    column("active","启用成员","active_count",4,"只","day","pool","按当前观察池、所选分组和本次选择时刻核对启用含当日、停用不含当日。"),
    column("ready","已准入","ready_count",4,"只","day","pool","须有满足准备窗和确认时点的准入依据。准备窗为 max(321, 260 + 规则窗口 + 1) 个交易日。"),
    column("valid","有效成员","valid_count",4,"只","day","daily","已准入且当天及此前完整基线金额均可用。有效数少于已准入数才标 partial，和启用数另作对比。"),
    column("early","前段每日金额","series[0…14].evaluation.amount",4000000,"元","history","daily","示例 15 天均为完整合计。每个日期按当次规则判断。"),
    column("recent","近段每日金额","series[15…18].evaluation.amount",5000000,"元","history","daily","示例上四个交易日金额相同。不能跳过缺日选前面一行。"),
    column("up","净申购只数","c2.positive_count",2,"只","rules","daily","按有效成员可比份额差大于零计数。"),
    column("down","净赎回只数","c2.negative_count",1,"只","rules","daily","按可比份额差小于零计数。真实零不计入任一方向。"),
    column("window","基线天数","rule.window",60,"日","rules","pool","观察日前的交易日数，不含当天。按本次有效名单回算同一批成员的日合计。")
  ],stores:[poolSnapshot,poolMemberRecord,poolAdjustmentRecord],
  flow:[poolVersionStep,poolRequest,
    step("admit","筛启用与已准入成员","list","配置决定启用范围。新准入要在连续准备窗核对日份额、净值和调整依据。共用日值时沿用已发布的准入记录。",["poolReady","poolConfig","poolEval"],exception("missing","当日或基线不完整","本日金额缺失或此前 60 个交易日有缺口，排除该成员并说明。有效数少于已准入数时只给部分小计，不能用于完整累计。",["poolEval","poolTotals"])),
    step("rules","核对金额与方向条件","calc","C1 用此前同一有效名单逐日金额的均值和样本标准差。净申购界取均值加 k 倍标准差与最低额的较大值，净赎回界取均值减 k 倍标准差与负最低额的较小值。C2 按份额变化方向计数。",["poolC1","poolC2"],exception("pending","条件尚不能判断","零波动、少于两只有效成员、缺覆盖等按条件分别判断不足。当前参数待确认，不能把未判断写成未触发，示例不设阈值。",["poolRuleUI","poolC1","poolC2"],"minusCircle","violet")),
    step("read","当日、区间与完整覆盖","chart","近 5 日、20 日须逐个实际交易日都有完整合计。图上从窗口起累计的线遇到缺日或部分小计即中断。最近完整金额覆盖日并不承诺更早日期全齐。",["poolRead","poolTotals","poolAmt","poolUI"])
  ]
});

const poolReportRecord = record("reports","固定报告与来源","event · holder_reports → document","按当前证据版本、报告 id 和 previous_report_id 还原两期固定修订版。机构、分母、分类和主体身份分别保留原件引用，不默认同一份来源。",["poolSave","poolEvidence","poolHolding","poolTable"]);
const poolEvidencePath = "GET /api/etf-flow/snapshots/{snapshot_id}/evidence/{object_id}";
poolGuide({
  id:"pool-holders",feature:"fund-flows/institution",title:"机构汇总与十大持有人",exchange:"本地报告原件",code:"固定证据版本",
  refs:{official:"R10a",manager:"R10b",reprint:"R10c"},see:["etf-holders","etf-review","pool-events"],
  note:"使用两期合成报告，演示固定证据、原值与披露日。既有批次的指定原件不代表以后所有报告均已接入。",
  calls:[
    example("summary","机构原值",poolQuery,
      '{"institution":{"shares":"{{shares}}","total_shares":"{{total}}","ratio":"0.65","previous":{"shares":"{{previous}}","total_shares":"{{oldTotal}}"}}}',
      "成员的 holder_reports.reports 取已公开的固定报告。示例分母为同范围的报告期末份额，上一期由报告编号明确关联。",["poolRead","poolHolding"]),
    example("proof","原件定位",poolEvidencePath,
      "合成报告 · 2026 年中报 · 份额持有人结构\n机构栏 {{reported}} 份，联接单列 {{extra}} 份\n脚注明确机构原列不含联接，期末合计 {{total}} 份",
      "R10a 为已存交易所报告，R10b 为指定华夏官网原件，R10c 为指定转载渠道原件。核对来源编号、地址和表格页码。转载渠道不算独立披露。",["poolOriginal","poolFeeder"]),
    example("detail","持有人明细","GET /api/etf-flow/snapshots/{snapshot_id}/members/{member_id}/reports/{report_id}?end=2026-12-14&daily_revision={日值版本}",
      '{"report":{"completeness":"complete","rows":[{"name":"示例主体","shares":"{{top}}","ratio":"0.10"}],"top_ten_shares":"{{ten}}"}}',
      "合成完整十行中第一名 1,000 万份，其他九名各 200 万份。明细只节选第一行。",["poolTable","poolClient","poolDetailUI"])
  ],
  fields:[
    column("shares","机构合计","institution.shares",65000000,"份","summary","reports","原报告机构栏加明确单列且不含在机构栏内的联接基金持份。只用已披露且核验通过的汇总。"),
    column("total","期末总份额","institution.total_shares",100000000,"份","summary","reports","同一期末同一类别，必须为正并核查独立的 denominator_source_id 和 denominator_locator。"),
    column("reported","原机构栏","机构投资者 · 持有份额",55000000,"份","proof","reports","已含联接的机构栏直接使用。以脚注或明确的归并依据为准，不能用比例差倒推。"),
    column("extra","联接单列","联接基金 · 持有份额",10000000,"份","proof","reports","只在 separately_excluded 时另加。关系未核实、缺必要原值时不能强行归并。"),
    column("previous","上期机构合计","institution.previous.shares",54000000,"份","summary","reports","检查固定上期版本、公开日和可比性，不能取最新查到的相似报告替换。"),
    column("oldTotal","上期分母","institution.previous.total_shares",90000000,"份","summary","reports","上期占比使用上期自己的分母。变化率另用上期机构份额为基数。"),
    column("top","第一名持有","report.rows[0].shares",10000000,"份","detail","reports","单一持有人按主体编号核对身份。新进、无可比、上期为零分别处理。"),
    column("ten","十大合计","report.top_ten_shares",28000000,"份","detail","reports","只在名单完整时逐行求和。身份归类另核，不能用这一合计替代全部机构持有。")
  ],stores:[poolReportRecord,poolSnapshot],
  flow:[
    step("window","筛选当时已公开的报告","calendar","按观察日排除尚未公开的报告及来源，选择默认或指定版本。机构汇总和明细分别核实。",["poolHolding","poolTable"]),
    step("request","读取固定原件与明细","report","按成员、报告和证据编号定位本地来源。四只 2025 年报及 510300 的 2026 中报沿用 R10a，510050 的该期中报来自 R10b，510500、512100 来自 R10c。",["poolOriginal","poolRead"],exception("retry","原件或身份不符","缺失、未披露、未核实和当时尚不可见各自保留原因。浏览不重新下载，也不从其他渠道随意替换。",["poolHolding","poolEvidence"])),
    step("check","分别核实机构和十大","check","机构比例按归并后份额和同期分母计算。十大持有人明细靠主体身份、分类证据和表格完整性核对。",["poolFeeder","poolTable"],exception("partial","无法跨期比较","上一期必须是指定编号且当时可见。更正不能自动顶替，主体身份未确认时明细不比较。上期为零不报增幅。",["poolHolding","poolTable"])),
    step("read","分开显示比例和增长","pie","机构圆环显示本期占比，右列显示机构份额增长率。两期占比相减才是百分点。十大合计和环比分开读取。",["poolHolderUI","poolDetailUI","poolHolding"])
  ]
});

poolGuide({
  id:"pool-events",feature:"fund-flows/events",related:["fund-flows/member","fund-flows/flow"],title:"事件时间与份额折算",code:"确认记录",
  refs:{normal:"R11",notice:"R21h"},see:["etf-review","pool-member","pool-flow"],
  note:"用一个独立的合成拆分演示。它与普通交易日示例分开，不代表任何基金实际发生过拆分。",
  calls:[
    example("change","调整证据",poolQuery.replace("2026-12-14","2026-09-14"),
      '{"adjustment_detail":{"kind":"adjustment","start":"{{occurred}}","end":"{{occurred}}","factor":"{{factor}}","tail":"{{tail}}","confirmed_at":"2026-09-16T09:00:00+08:00"}}',
      "按本次计算选取时刻查询已经确认的调整。确认日晚于发生日时属于事后回算，不能用于冒充事前判断。",["poolAdjustment","poolRead"]),
    example("event","披露事件",poolQuery,
      '{"events":[{"occurred_start":"{{occurred}}","occurred_end":"{{occurred}}","published_date":"{{public}}","marker_kind":"occurrence","marker_date":"{{occurred}}"}]}',
      "事件日期、披露日期、实际取得和确认时刻分别保留。只有在相应观察日已知的证据可进入当时的事件列表。",["poolEvent","poolEventUI"]),
    example("verify","核验相邻份额",poolEvidencePath,
      "合成依据摘录\n前交易日 {{prior}} 份，拆分比例 {{factor}}，已核尾差 {{tail}} 份\n本日 {{current}} 份",
      "固定调整需有正式依据、区间和已确认倍率及尾差。共用日值还要比对 R21h 完整公告回执与正文。",["poolData","poolOriginal","poolMember"])
  ],fields:[
    column("occurred","发生日","events[].occurred_start","2026-09-14","","event","events","有发生日优先用作图上标记位置，不表示当日已知。"),
    column("public","披露日","events[].published_date","2026-09-15","","event","events","公开日未知时以来源取得日作为已知日并标明公开日未知，不能伪造公告日。"),
    column("factor","折算倍率","adjustment_detail.factor","2","倍","change","factor","核对折算是否实际实施、方向和生效日期。共用日值计算使用的倍率要能与确认记录相互印证。"),
    column("tail","确认尾差","adjustment_detail.tail","5","份","change","factor","可比前份额在乘倍率后再加尾差。尾差可以影响真实变化，不能忽略或自行估计。"),
    column("prior","前交易日","前日 shares",1000000,"份","verify","daily","同一只基金、同一统计范围的上一个实际交易日。"),
    column("current","当日总份额","当日 shares",2000105,"份","verify","daily","扣除可比前份额后本例仅增加 100 份，拆分增加的账面份数不算申购。")
  ],stores:[poolAdjustmentRecord,record("events","披露与事件","event · events / disclosures → document","以事件编号和证据版本查发生范围、披露日期与来源编号。source_id 关联该原件，不能借用无关公告。",["poolSave","poolEvent","poolOriginal"]),poolMemberRecord,fundReviewRecord,fundEventRecord],
  flow:[
    step("window","分清四种时间","calendar","发生日决定图上位置。披露日决定何时公开。原件取得日和核验确认日分别说明本机何时获知、何时确认。",["poolEvent","poolAdjustment"]),
    step("request","核对本地证据","filecheck","先复用已确认的普通区间。缺口重放完整的公告分页，逐条核对原件和事件生效日。完整零条回执也可核普通日。",["poolData","fundReview","fundNotices"],exception("retry","缺页、原件或结果","本次只查本地。缺文件不联网，只有安排、未知比例、冲突或高风险跳变时保留未核实，不能用暂估日进入合计。",["fundConversion","poolMember"])),
    step("check","核实倍率和尾差","check","有真实折算时先核倍率与相邻日换算一致，再把确认尾差加入可比前份额。普通区间仅确认没有折算造成的变化。",["poolMember","poolAdjustment"],exception("later","较晚公开","比所选日期更晚才可知的事件不进入当时公开列表。后来核实的金额可以进入事后回算，必须保留时间和依据。",["poolEvent","poolRead"],"time","violet")),
    step("read","区分事件标记和计算","chart","有发生日按发生日画标记，否则用公告或已知日期。只有核实的份额调整进入计算，分红、最小申赎单位变更和一般公告不能直接当折算。",["poolEventUI","poolEvent","poolRead"])
  ]
});

const poolBatchRecord = record("batch","归档批次字段","input_assembly → input_field → document","按已发布的输入引用、成员和交易日查 metric 对应的 field_document。经 row_provenance 和 source_observation 回查 original_object，严格区分归档输入与单只共用日值。",["poolInput","poolSave","poolReadRows","provenance"]);
const poolOldQuote = "COMMON_SSE_CP_GPJCTPZ_GPLB_CJGK_MRGK_C";
poolGuide({
  id:"pool-batch",feature:"fund-flows/member",title:"观察池已发布批次原件",exchange:"上交所 · 东方财富",code:"历史输入",local:false,
  refs:{shares:"R9a",nav:"R9b",close:"R9c",volume:"R9d"},see:["pool-member","etf-quotes","etf-nav"],
  note:"这里只解读原批次的来源和授权方式。当前共用日值的观察池不会因浏览或刷新重新发出这些请求。",
  calls:[
    example("shares","份额日统计",fundShUrl+shareDayQuery+"&isPagination=false&SEC_CODE=510300&STAT_DATE=2026-12-14",
      '{"sqlId":"'+shareDayQuery+'","result":[{"SEC_CODE":"510300","STAT_DATE":"2026-12-14","TOT_VOL":"{{shares}}"}]}',"单一成员、单日，原值单位为万份。",["poolLegacy","poolParse"]),
    example("nav","单位净值小页","GET https://api.fund.eastmoney.com/f10/lsjz?fundCode=510300&pageIndex=1&pageSize=20&startDate=2026-12-14&endDate=2026-12-14",
      '{"ErrCode":0,"PageIndex":1,"PageSize":20,"TotalCount":1,"Data":{"LSJZList":[{"FSRQ":"2026-12-14","DWJZ":"{{nav}}"}]}}',
      "渠道转述的已存单位净值，原发布方未逐日核实。身份通过受控请求参数绑定，不能标成管理人直连。",["poolLegacy","poolParse"]),
    example("quote","成交日统计",fundShUrl+poolOldQuote+"&SEC_CODE=510300&TX_DATE=2026-12-14&isPagination=false",
      '{"sqlId":"'+poolOldQuote+'","result":[{"SEC_CODE":"510300","TX_DATE":"20261214","DATE_TYPE":"D","CLOSE_PRICE":"{{close}}","TRADE_VOL":"{{volume}}","TRADE_AMT":"{{amount}}"}]}',
      "这是已发布批次里的收盘与成交资料，不是完整四价日 K。",["poolLegacy","poolParse"])
  ],fields:[
    column("shares","日终份额","TOT_VOL","10200.00","万份","shares","batch","字段最多两位小数，非负，万份乘一万。"),
    column("nav","单位净值","Data.LSJZList[].DWJZ","4.0000","元/份","nav","batch","核 FSRQ、降序、交易日及每页唯一性。原值正数至多四位小数，不能取 LJJZ。"),
    column("close","未复权收盘","CLOSE_PRICE","4.040","元","quote","batch","正数至多三位小数。DATE_TYPE 为 D，代码和日统计日期核准。"),
    column("volume","成交量","TRADE_VOL","3000.00","万份","quote","batch","保留来源精度，万份乘一万，不能套用其他渠道的手数口径。"),
    column("amount","成交额","TRADE_AMT","12060.00","万元","quote","batch","金额至多两位小数，万元乘一万。缺辅助行情不等同于份额和净值失效。")
  ],stores:[poolBatchRecord,poolSnapshot],
  policy:[["每次","份额、成交每成员每日各一次，净值按缺口首尾之间的交易日数每 20 条一页。只说明既有范围，不产生新授权。"],["间隔与限额","授权逐项给定成员、日期、次数、总字节、单份上限与到期时间。上笔关闭后至少间隔 3 秒，按配置执行。单份至多 8 MiB，超时最多 30 秒。"],["失败","出站前计额，失败不退，不自动重试。保留已取得原件和账本，停止该批。"]],
  trial:{label:"复算既有计划规模，假设一个成员、此前均无输入且单独按此段规划。",cases:[["1 个交易日",3,"份额 1 + 成交 1 + 净值 1。"],["21 个交易日",44,"份额 21 + 成交 21 + 净值 2。"],["已有批次",0,"只看已发布输入和原件。"]],note:"实际操作仍受既有范围、缺口和独立授权约束。"},
  flow:[
    step("plan","核批次授权与缺项","calendar","仅描述受控批次读取。先核成员、日期、域名、余额、字节数与时效，重启不会恢复额度。",["poolBudget","poolLegacy"]),
    step("request","串行取得原始响应","send","发送前持久记录本次占额，关闭后按约定等待。份额和成交逐日，净值按 20 条小页核对。",["poolTransfer","poolLegacy"],exception("retry","失败停止该批","失败留痕，额度不返还，没有自动重发。存在未结算请求或时钟异常不能直接继续。",["poolBudget","poolTransfer"])),
    step("check","核身份、单位和页数","check","原件指纹、日期、证券、精度和分页均核实后才能进入本批。合法空成交表可保留辅助缺口，净值缺日不补零。",["poolParse"]),
    step("save","保留原件和分字段依据","db","输入行和分字段资料分别索引，发布时绑定证据与规则。切换当前引用前检查上一版本。",["poolSave","poolInput","poolEvidence"]),
    step("read","仅追查对应批次","history","当前页优先读共用的单只资料。核对历史输入必须跟随其实际版本，不把旧渠道挂到新数上。",["poolData","poolSources"])
  ]
});

// 控制台只说明项目自己的本地 API、盘点过程和实际记录。预览与发送严格分开。
const consoleGet = "GET /api/data-console";
const consoleAccept = "\nAccept: application/json;profile=" + responseProfiles.preview;
const consoleScope = "GET /api/data-console/preview?kinds=price,shares,finance&price_scope=daily";
const consoleUsage = record("usage","逐证书用量","quota_usage · cert_alias + beijing_date",storeStage+"按别名与北京时间日期保存已用、预扣、可选校准偏移、限额及有效期。缺行时已用为 0，只读预览不开账。",["storeSchema","storeQuota","storeSend"]);
const consoleLegacy = stockRecord("legacy","旧接口的预留","mairui-used:{北京时间日期}","仅用于解释旧接口的合成例。新库按证书记录 reserved，不导入旧账。",["quotaOld"]);
const consoleRunRecord = record("run","原任务","jobs · job_id",storeStage+"主任务和分项共用一张表。保留类型、标的、范围、进度、预计和实发次数、最近实发证书别名及失败原因。",["storeSchema","storeJobs"]);
const consoleItemRecord = record("item","任务分项","jobs · parent_id / retry_of",storeStage+"按 parent_id 找分项。retry_of 连接每次尝试，父任务按各分项最后一次结果重算进度。",["storeJobs"]);
const consoleReadRule = "页面只读本机服务。盘点先锁定同一批版本和已有任务，释放读锁后核对覆盖。合成示例不访问实际目录、证书文件或工作库。";
const consoleProof = storeStage+"八张事实表按所属日、来源和版本定位，original_id 关联按内容去重的 original_object。历史回看按披露时间优先选版，取得时间另存。";
const consolePoll = "前台可见时，任务更新间隔从 1.6 秒起，无变化逐步延长，最长 15 秒。空闲时每 15 秒读，磁盘未就绪时每 3 秒读，读取失败约 5 秒后再查。";
function consoleGuide(id,title,code,data) {
  return registerSource({id,feature:"data-console/"+id,title,code,exchange:"本机服务",local:true,refs:{},
    read:consoleReadRule,evidence:consoleProof,note:"接口样例取自旧页面的合成数据。方案 1 的独立关系库尚未接入页面。",...data});
}
const inventoryStore = record("stock","个股缓存","stock_catalog · stock_daily_price · stock_capital · stock_finance_fact · stock_supplement",storeStage+"麦蕊目录按市场后缀或 jys 识别沪深，跳过北市。日线 pc 存为前收，sf 标记停牌。股本按生效日、四表按报告期筛选。缺报告期的分红按事件单列。行业明细以本股在内的实收成员为准。",["storeSchema","storeHistory","storeOriginal","sourceCatalog","sourcePrice","sourceCapital","sourceFinance","sourceDividends","sourceBusiness","sourcePeers","sourceNotices"]);
const inventoryFund = record("fund","ETF 缓存","etf_catalog · etf_daily_fact · etf_report_fact",storeStage+"单只 ETF 和观察池共用日值。麦蕊提供原名和档案，净值按 st、et 请求，币种未披露时留空。管理人只补净值缺项。行情及份额由两所提供，定期报告和折算单独核实。",["storeSchema","storeHistory","sourceCatalog","sourceProfile","sourceNav","sourceManagers","sourceManagerTables","sourceEtfPrice","sourceShares","sourceReports","sourceEtfReports","sourceConversion"]);
const consoleFix = step("window","固定本次盘点范围","db","在同一读事务固定目录、任务、用量和资料版本，以及 ETF 事实追加序号上限和月回执。旧池可以证明本地有缓存，不能证明单只资料已齐。",["consoleInputs","consoleRead"]);
consoleGuide("inventory","缓存清单与本机占用","本地盘点",{
  see:["preview","history","runs","quota","catalog","fund-list"],
  calls:[
    example("assets","清单盘点",consoleGet+"?quick=1\n"+consoleGet,
      '{"assets":[{"id":"000001.SZ","kind":"stock","cached":true,"materials":{"price":{"first":"{{start}}","last":"{{last}}","gaps":["2026-12-03","2026-12-11","2026-12-14"],"issue":""}}},{"id":"510300.SH","kind":"etf","cached":true},{"id":"600001.SH","kind":"stock","cached":false}]}',
      "示例共三只，股票和基金各缓存一只，另一只仅有目录。第一只只有日行情这一类有缺口。quick 暂存清单不能代表总数。",["consoleRead","consoleInputs","consoleInventory","consoleKindsUI"]),
    example("disk","本地占用",consoleGet,
      '{"disk_bytes":{{bytes}},"disk_at":"2026-12-14T17:00:00+08:00"}',
      "服务盘点工作库、目录缓存及配置的来源等目录。此读数对应最近盘点时间，页面不会通过浏览器扫盘。",["consoleDisk","consoleSize","consoleUI"])
  ],
  fields:[
    column("start","缓存起日","materials.price.first","2026-12-01","","assets","stock","该类已观测日期去重后取最早日。首尾范围并不表示中间连续。"),
    column("last","缓存末日","materials.price.last","2026-12-10","","assets","stock","取实际存有对应资料的最后日期。saved_at 表示入库时间，两者不可互换。"),
    column("stocks","已缓存股票","assets[].cached && kind=stock",1,"只","assets","stock","按有缓存的股票身份去重。只收录到目录但没有本地资料的不算。"),
    column("funds","已缓存基金","assets[].cached && kind=etf",1,"只","assets","fund","按基金身份计数。完整性异常时保留已缓存状态并提示需要核查。"),
    column("all","目录标的数","assets.length",3,"只","assets","stock","仅整份盘点完成后使用。按股票与 ETF 合并后的身份列表计数。"),
    column("pending","待处理标的","assets.filter(cached AND pending)",1,"只","assets","stock","有任一资料的 gaps 非空或 issue 有值就计该标的一次。"),
    column("types","待补项数","materials 中有 gaps 或 issue 的类别",1,"项","assets","stock","按资料类别数。例中同一类日行情缺 3 天，只显示待补 1 项。另有额度暂停或更新失败时优先提示相应状态。"),
    column("bytes","文件总量","disk_bytes",24500000000,"字节","disk","disk","普通文件累计字节，略过符号链接，按设备号和文件身份去重。目录重叠或硬链接不重复计数。")
  ],stores:[inventoryStore,inventoryFund,{...record("disk","最近磁盘盘点","DataConsole.disk / disk_at","服务内存中的最近盘点结果。文件大小来自已配置目录的实际文件，数据库中没有一列保存显示的 GB 数。",["consoleSize","consoleDisk"]),tag:"本机文件"}],
  policy:[["请求范围","初次允许 quick=1，尚未就绪可先显示最多四条已核实的缓存，接着读完整清单。列表每页 50 行，筛选不改变全量计数。"],["读取间隔",consolePoll],["超时","清单请求最长 90 秒。盘点、筛选、展开缺口都不请求真实行情。"]],
  trial:{label:"统计本地页面打开后的外部取数。",cases:[["首次盘点",0,"先看 quick，再读完整清单。"],["筛选或展开",0,"浏览器过滤本地结果。"]],note:"本地服务读取和外部行情请求分开计数。"},
  flow:[consoleFix,
    step("request","先读已核实的首批","send","完整清单未就绪时，inventory_pending 表示需要接着读取。总计和批量操作等完整结果返回后启用。",["consoleClient","consoleRead","consoleListUI"],exception("retry","读取中断","可见状态下读取失败稍后再查。磁盘尚未盘点成功的读数留空。不能从几条先返回的行推算全量。",["consoleUI","consoleDisk"],"refresh")),
    step("check","按资料类型分别找缺口","check","股票核行情、同日股本和已知披露期。现行股票行情只统计同口径的发布日值和实存分段。补缺记录可提供经核实的上市和停牌凭据，不能单独补足日值。旧格式只有日值时按实际保存区间盘点。ETF 日行情检查四价量额，份额按交易日，净值参考实际披露回执及目标日，组合查已知报告。",["consoleStocks","stockCalendarEvidence","consoleFunds"],exception("unknown","日历或原件待核","只限制依赖未核日历或异常原件的项目，保留可用缓存和错误原因。不能用当前时间推算应披露的所有报告。",["consoleFunds","consoleSelect"])),
    step("disk","读取最近磁盘占用","db","服务按配置盘点普通文件，排除重复项。显示十进制 GB 和相对 150 GB 软上限的进度，不触发清理。",["consoleDisk","consoleSize","consoleUI"]),
    step("read","显示数量和待补明细","list","至少有一种已存资料才进入缓存口径。待处理按标的，待补按资料种类，展开后按实际缺日或报告期查看。",["consoleInventory","consoleKindsUI","consoleListUI"])
  ]
});

consoleGuide("preview","更新预览与预计请求","预览范围",{
  see:["inventory","history","quota","runs","finance"],initial:"estimate",
  calls:[
    example("plan","批量预览",consoleScope+consoleAccept,
      '{"assets":{{assets}},"items":{{items}},"estimated":{{estimate}},"legacy_used":2,"certificate":{"alias":"示例甲","remaining":5},"preview_id":"{预览标识}"}',
      "假设已缓存一只股票和一只 ETF。选择行情、份额、股票财报。两只标的各两项，股票剩三张分表。只预览不会取数。",["consolePreview","consolePlan","consoleContract"]),
    example("tables","分表估算","GET /api/data-console/preview?asset=000001.SZ&kinds=finance&price_scope=daily"+consoleAccept,
      '{"scope_notes":["示例甲 000001.SZ · 财报截至 2026-12-14 · 利润表自 2025-01-01、资产负债表自 2025-01-01、现金流量表自 2025-01-01"],"estimated":{{tables}}}',
      "本例仅余利润表、资产负债表与现金流量表。每张待取分表按一次估算。真正发出的失败和重试可能增加用量。",["consolePlan","finRequest"])
  ],
  fields:[
    column("assets","涉及标的","assets",2,"只","plan","scope","从已缓存且适用的标的与资料组合里，按标的身份去重。清单搜索和筛选不缩小批量范围。"),
    column("items","涉及资料","items",4,"项","plan","scope","股票选中行情与财报，ETF 选中行情与份额。预览项数表示选择的组合数，并非外部请求数。"),
    column("estimate","预计麦蕊","estimated",3,"次","plan","finance","逐只计算财报尚需的允许分表数。股票行情、基金资料、公告等不计入预计麦蕊请求。"),
    column("tables","待取分表","scope_notes / allowed_tables",3,"张","tables","finance","看剩余可执行的利润表、股本、资产负债、现金流、每股指标、分红。跳过已核实的完成分表，保留修订窗口。"),
    column("preview","范围凭据","preview_id","示例占位","","plan","scope","由本地服务根据标的、资料、范围、证书、估计量和版本等生成，只为确认范围。不是可自由更改的执行参数。")
  ],stores:[
    {...record("scope","即时预览","DataConsole._plan_items → preview_id","本机即时生成，预览不创建任务也不扣额。先对目录和资料版本核查，提交时再比对，只有受理才按请求号保存记录。",["consoleSelect","consolePlan","consoleStable"]),tag:"即时计算"},
    stockRecord("finance","分表状态","api-mairui:{证券}:… · console-item:{请求号}:{证券}:finance","结合已存分表及已完成项，按披露更正和计划限制生成 allowed_tables 与起点。",["finRequest","consolePlan"]),consoleUsage
  ],
  policy:[["范围","单只默认选择适用资料，批量默认行情和份额。可以加选财报、净值、持仓。仅有目录的标的不进入批量。已从当前挂牌目录移除的 ETF 保留本地缓存，在预览里标明跳过。"],["重读","勾选改变时重新预览。服务忙、存储暂不可用或临时读取错误时从 1.6 秒起翻倍等待，最多 15 秒。预览超时 180 秒。"],["版本","最终事务核对 data_version。变化时重算盘点一次，再变化则提示稍后重读。"]],
  trial:{label:"试算计划中预计麦蕊请求数，预览本身消耗为 0。",cases:[["只选行情",0,"没有麦蕊财报分表。"],["三张待取",3,"一只股票尚有三张分表，其他项目不计麦蕊。"],["已完成两张",1,"同样的计划只剩一张待取。"]],note:"次数只用于估算。失败重试按实际发送另计。"},
  flow:[consoleFix,
    step("request","按勾选生成本地预览","send","按缓存和适用的资料筛选。跳过已移出挂牌目录的 ETF，用 scope_notes 说明原因，其余标的照常办理。检查依赖的日历和完整性后，选择标的与资料组合，计算日常或历史范围。",["consoleSelect","consolePreview","consolePlan"],exception("retry","盘点并发变化","先在事务外完成昂贵的覆盖检查。最终核对期间若有其他连接提交，重算盘点一次。仍在变化则停止并要求重读。",["consoleStable","consoleUI"],"refresh")),
    step("calculate","按剩余分表估算","calc","标的按身份去重，资料按组合计，麦蕊只计财报允许的剩余分表。预览不扣额。",["consolePlan","finRequest"]),
    step("confirm","受理前再核原范围","filecheck","逐项复核日期、缺日、财报版本、基金范围、所选证书和预计量。只有符合原预览才可进入更新队列。",["consoleStart","consoleStable"],exception("expired","预览失效","范围或证书变化时重新显示明细，不能沿用旧预览或自动扩大范围。没有合适资料项时不能开始。",["consoleStart","consolePlanUI"])),
    step("read","区分估计和实际使用","chart","页面分别列标的数、预估麦蕊次数与该证书可用量。旧账另预留；余量不够只影响相关财报，其他来源独立更新。",["consolePlanUI","stockLimit"])
  ]
});

const scopePath = "GET /api/data-console/preview?asset=000001.SZ&kinds=price&price_scope=";
consoleGuide("history","日常补缺与补齐历史","行情窗口",{
  see:["preview","runs","szse-stock","sse-stock","bse-stock","etf-quotes","etf-shares"],initial:"missing",
  calls:[
    example("daily","日常预览",scopePath+"daily"+consoleAccept,
      '{"price_windows":[{"asset":"000001.SZ","kind":"price","first":"{{first}}","last":"{{end}}","missing":["2026-12-11","2026-12-14"],"earlier":{{early}}}]}',
      "合成股票最近已存 12 月 10 日。这次窗口从次日开始，较早的 12 月 3 日仍缺，先单列。",["consoleWindows","stockWindows"]),
    example("history","历史预览",scopePath+"history"+consoleAccept,
      '{"price_windows":[{"asset":"000001.SZ","kind":"price","first":"{{begin}}","last":"{{end}}","missing":["2026-12-03","2026-12-11","2026-12-14"],"earlier":0}]}',
      "本例假定上市依据将起点限制在 12 月 1 日。这里只切换预览范围，并未开始下载。",["consoleWindows","stockWindows","consoleScopeUI"]),
    example("filled","本单结果",consoleGet,
      '{"runs":[{"items":[{"kind":"price","status":"updated","dates":["2026-12-11","2026-12-14"],"reused":{{reused}}}]}]}',
      "这里选择了日常窗口并已核齐，窗口内无需复用。较早仍有缺日时整段历史可能尚未发布。",["consoleDaily","consoleResults"])
  ],
  fields:[
    column("first","日常起点","price_windows[].first","2026-12-11","","daily","price","同口径有效分段和已存行情决定接续点。旧口径可提供最近日期，不能代替现行日值。没有记录时按目标收盘日。"),
    column("end","目标收盘日","price_windows[].last","2026-12-14","","daily","price","按北京时间与对应市场交易日历定位最近已收盘交易日。"),
    column("missing","本次待补","price_windows[].missing.length",2,"日","daily","price","仅统计确认的窗口内应有但未核实的交易日，不把周末算作缺日。"),
    column("early","更早待补","price_windows[].earlier",1,"日","daily","price","完整可查历史缺口数减去本次选定缺日数，不能在日常任务中自动扩大范围。"),
    column("begin","历史起点","price_windows[].first","2026-12-01","","history","price","配置年限与已核实上市起点取较晚值。ETF 还需结合成立和上市日期。"),
    column("full","全部缺日","history → missing.length",3,"日","history","price","全集按实际交易日去掉有依据的停牌，再扣掉已核实的同口径行与分段。"),
    column("reused","复用天数","runs[].items[].reused",0,"日","filled","item","按本次窗口内可复用的有效日期计。dates 单独记实际新补日期，不能以任务项数替代。")
  ],stores:[priceRecords[0],priceRecords[1],priceRecords[2],inventoryFund,consoleItemRecord],
  policy:[["范围","daily 只接续近期，history 单独选择和预览。控制台的行情与份额范围分别记录，不能扩大到预览之外。"],["发送","预览不访问外部。建单后各市场按原渠道分批，不设新的统一间隔。沪市按适配器的窗口，深市股票用 tab1、基金用 tab2，份额另取。"],["失败","日历、原件或口径不明时保留已核实内容，记录待补原因。先保存已核实行，缺少当日股本单独等待。"]],
  trial:{label:"假设本例深市股票日期都在现行表，缺口互相独立且各自一页。只计日行情。",cases:[["只看预览",0,"仅在本机计算窗口。"],["日常",1,"12 月 11 日至 14 日可在五个自然日内一次查完。"],["补齐历史",2,"再单独取 12 月 3 日的早期缺口。"]],note:"示例不含查分界、分页、股本、失败重试。各所规则见对应资料。"},
  flow:[consoleFix,
    step("request","按范围生成缺日表","calendar","股票从发布、同来源首个分段和本版补缺记录核对上市日及停牌凭据。只出现在旧回执或未完成记录里的日期仍待补。基金日线和份额各按单只覆盖。日常模式下基金的上一条若仍缺字段，从该日重新核对。",["consoleWindows","stockWindows","stockCalendarEvidence","fundFactRows"],exception("retry","日历或版本无法核对","跳过受影响项并保留说明。预览前后的日期、缺口或证书发生实质变化时不能使用旧计划。",["consoleSelect","consoleStable"])),
    step("check","只在确认日期内补取","check","按原口径排除已核实日期、上市前和有证据的停牌。控制台 ETF 分开保存净值、持仓与行情。深市行情有有效前收时一并保存，缺前收不重复下载。",["consoleDaily","consoleEtf","stockWindows"],exception("capital","当日股本待发布","优先保存有效行情。已确认同一证券的股本暂时落后时，同批先办其他资料，再按当日允许的时间单独复查股本。",["jobRecheck","consoleQueue","consoleDaily"],"time","violet")),
    step("save","分段保存，核齐发布","db","股票分段和价格发布版独立。历史尚有空档时可以已完成本次计划内的日期。ETF 将有效事实和覆盖回执按批保留。",["stockProgress","consoleDaily","fundSaveBatch"]),
    step("read","分别列实补和复用","list","本单结果以实际保存日期和复用量为准。先前遗漏的交易日继续保留在清单中，不能用本单成功证明全部历史已齐。",["consoleResults","consoleScopeUI","consoleRunUI"])
  ]
});

const postConsole = "POST /api/data-console/update\nX-Wolf-Request-Id: {本次请求号}\n";
consoleGuide("runs","更新记录和可重试项","任务状态",{
  see:["preview","history","quota","stock-job"],initial:"used",
  calls:[
    example("start","提交更新",postConsole+'{"asset":"000001.SZ","kinds":["price","finance"],"price_scope":"daily","preview_id":"{预览标识}"}',
      '{"id":"{本次请求号}"}',"受理后先返回对应号，再查 GET 读取实际进度。受理不代表取数已经完成。",["consoleSend","consoleStart"]),
    example("record","更新记录",consoleGet,
      '{"runs":[{"active":false,"used":{{used}},"retry":true,"items":[\n {"kind":"price","status":"updated","used":0,"dates":["2026-12-11","2026-12-14"]},\n {"kind":"finance","status":"failed","used":{{finance}},"dates":[]}\n]}]}',
      "两类资料均已结束处理。日线保存成功，财报未完成，三次发送照常记账。示例原证书仍有可用量且原范围可还原。",["consoleRuns","consoleResults","consoleRunUI"]),
    example("retry","重试未完成项",postConsole+'{"retry":"{原任务号}"}',
      '{"id":"{重试这次操作的新请求号}"}',"明确选择的重试是新任务，引用原任务号。原提交不确定时先用同号查回，不当作新重试。",["consoleRetry","consoleStart","consoleSend"])
  ],fields:[
    column("id","任务编号","id","合成请求号","","start","run","同请求号和相同意图返回原回执。不同意图复用同号会报冲突。"),
    column("used","整单实际用量","runs[].used",3,"次","record","item","按本单每一项 used 求和，包括失败和重新发送。不是所有交易所外部请求数。"),
    column("finance","财报实发","items[kind=finance].used",3,"次","record","item","每次实际发送前，在账本和对应项目中记一次。"),
    column("count","资料总项数","runs[].items.length",2,"项","record","item","同一标的的日行情和财报算两项，不按行情日期数或财报张数分项。"),
    column("queued","未结束项","status 为 queued / running",0,"项","record","item","排队和执行中尚未结束。已补入、无新增、失败、额度暂停都计入已处理。"),
    column("dates","本单已补","items[kind=price].dates.length",2,"日","record","item","按该项真实写入的交易日期统计，复用数量另算。"),
    column("retry","可重试","runs[].retry","true","","retry","run","仅原单中仍未解决、可执行且后续没有替代任务的项目。回执不明或计划不可还原不能直接重试。")
  ],stores:[consoleRunRecord,consoleItemRecord,consoleUsage],
  policy:[["每次","一次提交一个已确认意图，单批队列顺序办理行情、份额、净值和其他资料。各渠道保持原请求限制。"],["轮询",consolePoll],["回执不明","提交最长 180 秒。先按原号读记录，不因连接中断换号重发；原意图相同的再次提交沿用原号。"],["股本等待","同批滞后的合规股本共用 5、15、30、60 分钟等候，限当日和剩余次数。等待时不重复发送其他分项。"]],
  trial:{label:"只数本地订单新建次数。",cases:[["首次受理",1,"创建一笔任务，分两项办理。"],["同号查回",0,"找到原回执，不产生新单。"],["重试失败项",1,"新单只引用仍可重试的原失败项。"]],note:"实际对外发送按分项另计。"},
  flow:[
    step("window","核实请求与预览","filecheck","查原请求，再核执行范围。若已有其他任务或范围不符，不能并行重建同一批。受理后保存订单与各分项。",["consoleStart","consoleItems"],exception("uncertain","回执未确认","客户端先查任务记录。写入结果未知时保留原请求号，先核对原单，不能无条件更换请求号。",["consoleSend","consoleClient"])),
    step("request","排队逐项执行","send",storeStage+"主任务和分项统一入队。明确失败、未发布、未完成与待确认分别记录。重启恢复时释放未发送的预扣并保留已完成进度。",["storeJobs","storeSchema"],exception("retry","只重试未完成项",storeStage+"明确失败随时可手动重试，保留原范围并绕过失败缓存。分项重试成功后重算父任务进度。",["storeJobs"],"refresh")),
    step("save","保存分项实际结果","db","记录新增日期、已核实并复用的数量、分项状态、失败原因和实发用量。额度暂停只影响对应麦蕊分项。",["consoleItems","consoleMairui"],exception("stop","任务中断","重开服务后，原排队项标明尚未发送，执行中项标记结果待核。旧任务无足够范围明细时需重新预览。",["consoleRuns","consoleRetry"])),
    step("read","汇总已处理和实际次数","list","更新中只表示还有排队或执行中的项目。已处理数量包含失败、暂停，整批是否还有未完成项需看各项状态。",["consoleResults","consoleRunUI"])
  ]
});

consoleGuide("quota","麦蕊证书与本机额度","北京时间",{
  see:["finance","preview","runs"],initial:"used",
  calls:[
    example("day","今日证书用量",consoleGet,
      '{"day":"2026-12-14","certificates":[\n {"alias":"示例甲","account":"示例账号","current":true,"limit":{{limit}},"used":{{used}},"remaining":5},\n {"alias":"示例乙","account":"其他示例","current":false,"limit":{{limitB}},"used":{{usedB}},"remaining":80}\n],"legacy_used":{{legacy}}}',
      "别名、账号、限额和次数均为虚构示例。不读取真实配置，不在地图中展示证书内容。今日剩余量是本机估计。",["consoleRead","quotaLocal","quotaOld"]),
    example("reserve","发送前检查","本地 同一写事务核对本次证书与北京时间账日",
      "示例甲　上限 {{limit}}，已用 {{used}}，旧账 {{legacy}}\n若仍可发，本次预记 1 次；若达到上限，本项暂停。",
      "只有实际财报请求才走发送计数。预览和读本机缓存不触发。证书原文只由本机服务读取。",["stockLimit","consoleMairui","finRequest"])
  ],fields:[
    column("limit","当前证书上限","certificates[0].limit",500,"次","day","config","按本地配置和证书身份取得，示例上限不能推广到所有证书。"),
    column("used","当前证书已用","certificates[0].used",495,"次","day","usage","每次发送前按北京时间账日和证书核对额度并计一次，发送失败不退，重试再次占用。"),
    column("legacy","旧账用量","legacy_used",2,"次","reserve","legacy","无法归属到具体证书的旧日总账，当天单列并在发送前预留，不重复列入各证书明细。"),
    column("limitB","另一证书上限","certificates[1].limit",100,"次","day","config","各证书上限分别展示，合计不代表某个任务能跨证书使用。"),
    column("usedB","另一证书已用","certificates[1].used",20,"次","day","usage","只统计该身份在本机本项目当日的发送计数。")
  ],stores:[{...record("config","额度定义","本机私有配置 → Certificate.limit","由服务校验证书配置及身份，页面仅收到展示信息。当前证书与原订单证书可以不同。",["quotaKeys","quotaLocal"]),tag:"本机配置"},consoleUsage,consoleLegacy,consoleItemRecord],
  policy:[["计量","新库按北京时间自然日与证书别名从 0 自动计数，校准可选。预览与读取缓存不扣额。"],["发送",stockTransport],...stockFailures,["额度不足","新库按配置顺序跳过用尽、未生效或过期证书。全部不可用时只暂停该来源。"]],
  waits:stockWaits,
  trial:{label:"示例甲显示还剩 5 次，另有 2 次旧账需要预留。",cases:[["只预览",0,"本次不发出请求。"],["首次失败后成功",2,"实际首发和重试各计一次。"],["需要四张表",3,"假设每表首发都成功，能再发送 3 次，第四项因预留旧账暂停。"]],note:"同一证书若还供其他工具使用，远端服务的实际剩余可能更低。"},
  flow:[
    step("identity","识别本次证书","filecheck",storeStage+"按顺序检查证书有效期与本机剩余次数，账本不接收密钥。",["storeQuota"]),
    step("request","发出前核额度并记账","send",storeStage+"在同一事务把一次预扣转为已用，更新实发次数并把本次证书别名写入 jobs.cert_alias。",["storeSend"],exception("retry","发送失败或额度暂停",storeStage+"已发送的请求失败不退，重发再计一次。未发出的预扣可以释放。",["storeSend","storeJobs"],"refresh")),
    step("save","按证书和日期保存","db",storeStage+"北京时间零点后使用新日期，保留旧日期的记录。",["storeSchema","storeQuota"]),
    step("read","读取本机预计余量","calc",storeStage+"有效证书按每日上限减去本机已用、校准偏移和预扣，最低为 0。",["storeQuota"])
  ]
});

// 观察池发布时冻结的市场背景。它只供阅读，既不回补成员日值，也不改变估算。
poolGuide({
  id:"pool-context",feature:"fund-flows/member",title:"跟踪指数与市场背景",code:"发布时快照",
  refs:{index:"R1a / R1b / R1d",market:"R3a–c"},see:["pool-member","overview-window","market-daily"],
  note:"合成示例单独选择跟踪上证指数的成员。示例中的指数与市场只提供背景。",
  evidence:"按观察池版本的 context_ref 找到固定文档，再用 snapshot_id 或 activity_id、公式版本和计算时间还原对应价格或日报。标记为 posthoc_context，只适合事后回看。",
  calls:[
    example("index","跟踪指数",poolQuery,
      '{"context":{"indices":[{"index_id":"sse:000001:price","date":"2026-12-14","return_1":"{{one}}","return_5":"{{five}}","input_basis":"posthoc_context"}]}}',
      "按该成员配置的 index_id 匹配。合成基准在 12-07 和 12-11，另可核对日 K 的原始行。",
      ["poolContextUI","poolContext","marketPerf"]),
    example("market","市场成交额",poolQuery,
      '{"context":{"market":{"date":"2026-12-14","scope_label":"沪深北","turnover":"{{turnover}}","ratio_20":"{{multiple}}","input_basis":"posthoc_context"}}}',
      "此例使用沪深北全市场日报。同一口径先求此前 20 日均额，背景卡显示倍数。总览的「较前 20 日均额」用百分比表示变化。",["poolContextUI","poolRatios","marketAvg"]),
    example("base","背景计算输入","本地 按已发布版本读取同日价格、市场成交额及历史基准",
      "已选指数收盘　{{end}} 点\n此前 20 日市场日均额　{{mean}} 元",
      "按指数和市场实际版本读取。日均额由前 20 个交易日合计计算，观察日自身不参加。",["poolContext","poolRatios","poolContextStore"])
  ],fields:[
    column("end","观察日收盘","daily.rows[i].close",shIndex.rows.at(-1)[4],"点","base","price","核对选中成员的指数身份、观察日、价格快照和计算版本。"),
    column("one","指数当日涨跌","indices[].return_1","0.18","%","index","context","读取固定日线 change_pct.value。不能拿基金场内涨跌幅补指数。"),
    column("five","指数五日涨跌","indices[].return_5","0.81","%","index","context","当前收盘与往前五个交易日收盘比较。没有足够前置样本时为空。"),
    column("turnover","市场当日额","market.turnover",1292000000000,"元","market","context","同一观察日先找已有沪深北合计。不可用时才可展示明确标为沪深的两市口径。"),
    column("multiple","前 20 日均额倍数","market.ratio_20","1.05469387755102040816326530612244897959183673469","倍","market","context","使用未舍入的元金额相除。源结果保留高精度，页面显示两位。"),
    column("mean","前 20 日均额","此前 20 个 total.value 的均值",1225000000000,"元","base","market","用同范围、同一版本的 20 个完整合计。少一天或基线为零时无倍数。")
  ],stores:[
    record("context","发布时背景","publication → document · context_ref","按日期和指数身份选 context.rows。记录 input_basis、calculated_at 和输入版本。没有对应日不能借最新背景。",["poolContextStore","poolContext","poolRead"]),
    indexStorage[0],
    record("market","市场成交额输入","metric_projection → daily_metric.value","按 series_id、activity_id 与交易日核对所有应有分项。按元合计及计算均额，倍数随背景保存。",["activityStore","marketRows","poolRatios"])
  ],flow:[
    step("plan","对齐观察池配置","calendar","读取发布时所选成员的指数配置，展开截至发布观察日的 260 个交易日。",["poolContext","poolConfig"]),
    step("request","复用已有计算","db","按指数身份读取已有价格版和计算版本。按市场可用范围读取成交额，不启动下载。",["poolContext","poolRatios"],
      exception("retry","缺背景数据","允许保留部分结果或标为不可用。未登记的指数、资料缺失或读取失败不阻止 ETF 发布，不影响成员申赎额。",["poolContext","poolRead"],"minusCircle")),
    step("calculate","算区间与倍数","calc","指数比较当日和前一日、前五日收盘。市场取当日成交额和前 20 日均额的比值。",["stockDayChange","poolRatios"],
      exception("scope","只有沪深两市","同日优先沪深北。回退到沪深时保留范围标签和独立版本，均额也按两市计算。",["poolRatios","poolContextUI"],"bars","violet")),
    step("save","冻结背景文档","filecheck","发布清单记录 context_ref，保留选取时刻和逐行输入版本。后续市场数据的更新不会重写旧背景。",["poolContextStore","poolContext"]),
    step("read","按观察日选行","chart","按分组筛选成员的指数。页面分别显示跟踪指数涨跌、市场成交额和与前 20 日均额相比的倍数。",["poolContextUI","poolRead"])
  ]
});
