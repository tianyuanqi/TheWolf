"use strict";

// 只演示清单里的正数合成样本。以整数表示万分之一点或一分，避免 JS 浮点误差。
// 实际数据的计算和校验均由本地服务完成，文档没有行情输入和网络请求。
function scaledInteger(text, places) {
  const [whole, decimals = ""] = text.split(".");
  if (decimals.length > places) throw new Error("示例原值超出允许精度");
  return BigInt(whole + decimals.padEnd(places, "0"));
}

function fixedDecimal(value, places, grouped = false) {
  const digits = value.toString().padStart(places + 1, "0");
  const whole = digits.slice(0, -places);
  return (grouped ? whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") : whole) + "." + digits.slice(-places);
}

function halfUp(value, divisor) {
  return (value * 2n + divisor) / (divisor * 2n);
}

/** 从同一组 kline 行取原值，同时生成原始行定位、存储示例和显示文字。 */
function sampleOf(source, metric) {
  if (metric.inputs) return guideSample(source,metric);
  if (source.queries) {
    const value = id => dataColumn(source, id).values.at(-1);
    const price = scaledInteger(value("close"), 2), shares = scaledInteger(value("shares"), 8);
    const cents = price * shares;
    const isCap = metric.field === "shares";
    const divisor = isCap ? 100000000n : BigInt(value(metric.field));
    return {field: dataColumn(source, metric.field).field, price: value("close"), shares: shares.toString(),
      cap: fixedDecimal(cents, 2, true), base: isCap ? null : divisor.toString(),
      shown: fixedDecimal(halfUp(cents, divisor), 2, true)};
  }
  const {field, i, values} = dataColumn(source, metric.field);
  const money = field.metric === "amount";
  const places = money ? 2 : 4;
  const inputs = values.map((v, pos) => ({
    day: displayDate(source.rows[pos][0]), raw: v, scaled: scaledInteger(v, places),
    locator: `kline[${pos}][${i}]`
  })).slice(-(metric.period || 1));
  const sum = inputs.reduce((n, row) => n + row.scaled, 0n);
  const base = halfUp(sum, BigInt(inputs.length));
  const value = fixedDecimal(base, places);
  const shown = fixedDecimal(halfUp(base, money ? 100000000n : 100n), 2, true);
  const last = inputs.at(-1);
  const span = inputs.length > 1 ? inputs[0].day + " 至 " + last.day : last.day;
  return {field, i, money, places, inputs, last, span, value, shown, sum: fixedDecimal(sum, places, true),
    exact: fixedDecimal(base, places, true)};
}

function metricPicker(source, metric) {
  const options = metricList.filter(m => m.source === source.id);
  const page = Math.floor(options.indexOf(metric) / 3);
  const visible = options.slice(page * 3, page * 3 + 3);
  const cards = visible.map(m => {
    const sample = sampleOf(source, m);
    const name = `<span>${m.name}<b>${textHTML(sample.shown)}<small>${m.unit}</small></b></span>`;
    const sparkline = m.inputs ? guideSpark(m,sample) : source.queries ? guideSpark(m,{inputs:[sample.price,sample.shares,sample.base].filter(Boolean)}) : spark(source, m, sample);
    return selectedLink(metricURL(m), name + sparkline, m === metric, "wx-metric");
  });
  const pages = Math.ceil(options.length / 3);
  const move = (shift,name) => `<a href="${metricURL(options[3*((page + shift + pages) % pages)])}"
    title="${name}" aria-label="${name}" class="wm-iconbtn">${icon("right")}</a>`;
  const paging = pages <= 1 ? "" : `<div class="wx-paging">${move(-1,"上一组指标")}
    <span>${page+1} / ${pages}</span>${move(1,"下一组指标")}</div>`;
  return `<nav class="wx-metrics" aria-label="选择溯源指标" style="--metrics:${visible.length}">${cards.join("")}${paging}</nav>`;
}

function inputsTable(sample) {
  const unit = sample.field.unit;
  return `<table class="wx-matrix" aria-label="合成原始行与保存值">
    <thead><tr><th>交易日</th><th>原始位置</th><th>保存值（${unit}）</th></tr></thead>
    <tbody>${sample.inputs.map(row => `<tr><td>${row.day}</td><td><code>${row.locator}</code></td>
      <td>${fixedDecimal(row.scaled,sample.places)}</td></tr>`).join("")}</tbody>
  </table>`;
}

function transform(from, a, to, b, unit) {
  return `<div class="wx-calc"><span><small>${from}</small><b>${a}</b></span>${icon("right")}
    <span><small>${to}</small><b>${b} <i>${unit}</i></b></span></div>`;
}

function displayReading(source, metric, sample) {
  let caption = "显示精度", start = "原始收盘点位", raw = sample.exact, extra = "";
  if (sample.money) {
    caption = "单位换算";
    start = "本地金额（元）";
    raw = sample.value;
    extra = `<p class="wx-muted">${raw} 元 ÷ 100,000,000 = ${sample.shown} ${metric.unit}</p>`;
  } else if (metric.period) {
    caption = "均线读数";
    start = "后端均值（点）";
    extra = `<p class="wx-muted">蓝线是每日收盘点位，紫色虚线是所选日的 ${metric.name}。</p>
      ${fold("查看合成样本与计算公式", formula(metric, sample))}`;
  }
  return `<p class="wx-muted">读数来自${metric.place}。</p>${chartBox(source, metric, sample)}
    ${section(caption, transform(start, raw, "页面显示", sample.shown, metric.unit) +
      `<p class="wx-muted">${metric.operation}</p>` + extra)}`;
}

function formula(metric, sample) {
  const total = sample.sum + " ÷ " + metric.period;
  return `<p>${metric.operation}</p>${inputsTable(sample)}
    ${transform("合计 ÷ " + metric.period, total, "均值", sample.exact, metric.unit)}
    <p class="wx-muted">公式版本 <code>${metric.formula}</code>。均线随查询计算，没有单独的 ${metric.name} 存储列。</p>`;
}

function indexViewEndpoint(money) {
  return money ? "/api/market-activity/{series_id}/view" : "/api/index-series/{index_id}/view";
}

function queryExplanation(source, metric, sample) {
  const endpoint = indexViewEndpoint(sample.money);
  const version = sample.money
    ? "activity_id、observation_id 和绑定的 price_snapshot_id"
    : "snapshot_id 和 observation_id";
  const options = ["detail=range", "frequency=daily", "ma=" + (metric.period || "none")];
  if (sample.money) options.push("field=" + sample.field.metric);
  const conditions = information([
    [sample.money ? "series_id" : "index_id", `<code>${source.instrument}</code>`],
    ["取值区间", sample.span],
    ["查询示例", `<code>${options.join(" · ")}</code>，另传 start、end 和 formula_version。这里仅选择当前指标。`],
    ["固定版本", version + "。这些标识取自本次页面实际使用的版本。"]
  ]);
  const result = `<pre class="wx-pre">${metric.selector} = ${sample.value} ${sample.field.unit}</pre>
    <p class="wx-muted">按交易日定位返回行 i，和原始响应的行号分别核对。</p>`;
  return `<p>${metric.read}</p><div class="wx-endpoint"><span class="wx-get">GET</span><code>${endpoint}</code></div>
    ${requestHeaders("GET " + endpoint)}${section("查询条件", conditions)}${section("返回值", result)}`;
}

function storedReading(source, metric, sample) {
  const {money, field, span} = sample;
  const relation = money ? "量额日文档 → metric_projection.row_id → daily_metric.id" : "price_projection.row_id → price_row.id";
  const note = money ? "先锁定量额发布及其绑定的价格版本，再取同日的 amount 行。"
    : "从指定价格版本选择行，同一天有修订时按版本取值。";
  const target = information([
    ["目标字段", `<code>${field.target}</code> · ${field.unit}`],
    ["标的", `<code>${source.instrument}</code>`],
    ["条件", `<code>${money ? "metric = " + field.metric : "price_type = index_points"}</code>`],
    ["交易日期", span]
  ]);
  return `<p>${note}${metric.period ? "读取五条原始日线，查询时再求平均。" : ""}</p>
    <pre class="wx-pre">${relation}</pre>${target}${section("样例记录", inputsTable(sample))}
    <div class="wx-foot">${jump(sourceURL(source, "storage", money ? "metric" : "price"), "查看版本和表的关系")}</div>`;
}

function evidenceTrail(sample) {
  const steps = [
    ["row_provenance", `按 <code>kind = ${sample.money ? "metric" : "price"}</code> 及事实行 id 找来源关系。`],
    ["source_observation", "用 observation_id 关联获取记录，结合版本核对来源、获取时间和原件标识。请求地址保存在来源元数据中。"],
    ["original_object", "按 object_id 核对内容指纹，按 locator 定位至 kline 对应行。实际行号随请求区间而变化。"]
  ];
  const records = steps.map(([title, text], i) =>
    `<li><span>${i + 1}</span><div><strong>${title}</strong><p>${text}</p></div></li>`).join("");
  return `<p>针对这个版本中的${sample.inputs.length === 1 ? "一条记录" : "每一条输入"}，逐行核对获取证据。</p>
    <ol class="wx-rawpath">${records}</ol>${section("示例位置", inputsTable(sample))}
    <p class="wx-muted">这里说明查找方法。实际请求时间、版本号和原件内容须以工作库记录为准。此处只展示合成样例。</p>`;
}

function originalColumn(source, sample) {
  const {field, i, inputs} = sample;
  const values = inputs.map(row => `${row.locator} = ${row.raw} ${field.unit}`).join("\n");
  return `<p>${source.title}。返回数组下标从 0 开始，${field.name}是每行第 ${i+1} 项。</p>
    ${endpoint(source)}<pre class="wx-pre">${values}</pre>
    ${section("原始字段", information([["字段", `<code>${field.id}</code>`],["校验",field.rule],["转换",field.convert]]))}
    ${fold("完整请求地址", `<pre class="wx-pre">${source.method} ${textHTML(requestURL(source))}</pre>`)}
    <div class="wx-foot">${jump(sourceURL(source),"查看请求和返回示例")}</div>`;
}

/** 溯源步骤由指标类型和来源列决定。原始值与单位换算无需经过后端均线计算。 */
function stockTrace(source, metric, sample) {
  const cap = sample.price + " 元 × " + sample.shares + " 股 = " + sample.cap + " 元";
  const inputs = traceInputs(source,metric);
  const extra = {
    display:()=>guideChart(metric,{...sample,inputs}),
    api:()=>codeBox(stockApi+"\n"+metric.selector) + requestHeaders(stockApi),
    formula:()=>inputRows(inputs),
    table:()=>tableTrail(inputs),
    original:()=>originalInputs(inputs)
  };
  const steps = [
    ["display","chart","blue","页面展示",sample.shown + " " + metric.unit,metric.kind,
      "个股页头与估值参考读取同一次本地计算结果。显示时保留两位小数。",metric.links],
    ["api","terminal","teal","本地查询",metric.selector,"GET",
      "读取所选股票的 research。报价和市值对齐实际收盘日，历史回看只选已发布行情及当时可知的报告。",["stockClient","stockPage"]],
    ["formula","calc","amber","计算依据",metric.operation,"合成示例",
      cap + (sample.base ? "。用该市值除以 "+sample.base+" 元，得到 "+sample.shown+" 倍。" : "。换算后为 "+sample.shown+" 亿元。"),metric.links],
    ["table","db","violet","本地记录","price-segment · api-total-shares","SQLite",
      "同股同日匹配已核实日线和交易所总股数。历史缺口单列，估值分母取对应财报版本。",["stockProgress","stockPage"]],
    ["evidence","filecheck","teal","来源依据","state → document","版本",source.evidence,["stateRead","stockRepo","stockRelease"]],
    ["original","exchange","blue","来源字段",sample.field.raw,metric.field === "shares" ? "R4a / R5b" : "P4",
      "收盘价取 ss，总股数取同日 now_zgb。"+sample.field.rule,["stockShares","stockReports","stockFinance"]]
  ];
  return steps.map(([id,icon,color,name,short,badge,body,links]) =>
    ({id,icon,color,name,short,badge,links,body:()=>`<p>${body}</p>` + (extra[id]?.() || "")}));
}

function traceSteps(source, metric, sample) {
  if (metric.inputs) return guideTrace(source,metric,sample);
  if (source.queries) return stockTrace(source, metric, sample);
  const {field, money, shown, i} = sample;
  const blocks = [
    {
      id: "display", icon: money ? "bars" : "chart", color: "blue", name: "页面展示",
      short: shown + " " + metric.unit, badge: metric.kind,
      body: () => displayReading(source, metric, sample),
      links: metric.period ? ["chart","format","sma"] : metric.links
    },
    {
      id: "api", icon: "terminal", color: "teal", name: "本地查询",
      short: metric.selector, badge: "GET", body: () => queryExplanation(source, metric, sample),
      links: money ? ["apiMetric","queryMetric","readMetric","contract"] : ["apiPrice","queryPrice","readPrice","contract"]
    }
  ];
  if (metric.period) blocks.push({
    id: "formula", icon: "calc", color: "amber", name: "后端计算", badge: metric.period + " 个交易日",
    short: metric.period + " 个交易日的收盘均值", body: () => formula(metric, sample),
    links: metric.links.filter(key => key !== "chart")
  });
  blocks.push(
    {
      id: "table", icon: "db", color: "violet", name: "本地数据库", short: field.target, badge: "SQLite",
      body: () => storedReading(source, metric, sample), links: ["schema","select",money ? "metricRow" : "priceRow"]
    },
    {
      id: "evidence", icon: "filecheck", color: "amber", name: "来源依据", short: "row_provenance",
      badge: "来源记录", body: () => evidenceTrail(sample),
      links: ["provenance","obs",money ? "activityStore" : "indexStore"]
    },
    {
      id: "original", icon: "exchange", color: "blue", name: source.exchange, short: `kline[i][${i}] · ${field.id}`,
      badge: source.refs[money ? "metric" : "price"], body: () => originalColumn(source, sample),
      links: ["endpoint","candles",money ? "bound" : "official"]
    }
  );
  return blocks;
}

function metricView(metric, item, cross) {
  const source = sourceFor(metric);
  const sample = sampleOf(source, metric);
  const blocks = traceSteps(source, metric, sample);
  const current = Math.max(0, blocks.findIndex(b => b.id === item));
  const active = blocks[current], next = blocks[current + 1];
  const path = blocks.map((block, i) => {
    const short = ["display","formula"].includes(block.id) ? block.short
      : `<code>${textHTML(block.short).replaceAll(".", ".<wbr>")}</code>`;
    const label = `${glyph(block.icon, block.color)}<span><strong>${block.name}</strong><small>${short}</small></span>${icon("chevron")}`;
    return (i ? vertical(i <= current) : "") + selectedLink(metricURL(metric, block.id), label, i === current, "wx-stage");
  }).join("");
  const plot = `<nav class="wx-timeline" aria-label="从页面到数据源的溯源路径">${path}</nav>`;
  const href = next ? metricURL(metric, next.id) : sourceURL(source, "fields", metric.field);
  const following = `<a class="wx-next" href="${href}">${next ? "继续溯源" : "对应原始字段"}
    <span>${next ? next.name : "查看字段映射"}${icon("right")}</span></a>`;
  const note = ["display","api","formula"].includes(active.id) ? `<p class="wx-muted">${metric.missing}</p>` : "";
  const panel = heading(active.icon, active.color, active.name, tag(active.badge)) +
    active.body() + following + note + references(source, active.links, jump(sourceURL(source), "查看数据源详情"));
  return detailHeader(source, metric, cross || sourceURL(source, "flow")) +
    metricPicker(source, metric) + splitView(plot, panel, "wx-chain");
}
