"use strict";

// 来源角色和准入由 docs/Data-Sources-V0.1.md 管理。这里记录地图用到的接口、分支和字段。
// rows 为合成的原始数值文本，保持小数位，按 fields 的顺序组成响应。示例不参与产品计算。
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
    "related": ["overview/activity", "overview/averages", "overview/refresh"],
    "title": "上证指数日 K",
    "exchange": "上海证券交易所",
    "code": "000001",
    "instrument": "sse:000001:price",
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
      ["请求范围", `默认 3 年，可配置 5 或 10 年。${sseRequest.unit}完整则 0 次，间有已存日期则拆段，可复用原件的区间跳过。`],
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
        "title": "确认这是所需区间的上证指数",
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
  }
];
