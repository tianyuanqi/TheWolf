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
  return {field, i, money, places, inputs, last, span, value, shown, sum: fixedDecimal(sum, places)};
}

// 收盘与成交额的小图按样本取值绘制。均线只有最后一天样本齐全，图示五个输入合成一个值。
function previewGraph(source, metric) {
  const values = dataColumn(source, metric.field).values.map(Number);
  const max = Math.max(...values);
  const min = Math.min(...values);
  const points = values.map((v,i) => [7 + i * 15, 31 - (v - min) / (max - min || 1) * 24]);
  let shapes;
  if (metric.period) {
    shapes = points.map((_, i) => `<path opacity=".55" d="M9 ${3+i*8}H19L52 19H65"/>
      <circle fill="currentColor" cx="9" cy="${3+i*8}" r="1.8"/>`).join("") +
      '<circle cx="65" cy="19" r="4" fill="currentColor"/>';
  } else if (metric.field === "amount") {
    shapes = values.map((v,i) => `<rect x="${3 + i * 15}" y="${36 - 32*v/max}" width="9" height="${32*v/max}"
      rx="2" stroke="none" fill="currentColor" opacity="${i === values.length-1 ? 1 : .55}"/>`).join("");
  } else {
    shapes = `<polyline stroke-width="2" points="${points.map(p => p.join(",")).join(" ")}"/>` +
      points.map(([x,y]) => `<circle cx="${x}" cy="${y}" r="2" fill="currentColor"/>`).join("");
  }
  return `<svg class="spark" viewBox="0 0 74 39" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${shapes}</svg>`;
}

function metricPicker(source, metric) {
  const options = metricList.filter(m => m.source === source.id);
  return `<nav class="metric-picks" aria-label="选择指标">${options.map(m => {
    const {shown} = sampleOf(source, m);
    return selectedLink(metricURL(m), `<span><span class="metric-name">${m.name}</span>
        <strong>${shown} <small>${m.unit}</small></strong></span>${previewGraph(source,m)}`, m === metric);
  }).join("")}</nav>`;
}

function inputsTable(sample) {
  return `<div class="inputs" role="group" aria-label="合成原始行与保存值">
    <div><span>交易日</span><span>原始位置</span><span>保存值</span></div>
    ${sample.inputs.map(row => `<div><span>${row.day}</span><code>${row.locator}</code>
      <b>${fixedDecimal(row.scaled,sample.places)}</b></div>`).join("")}
  </div>`;
}

function calculation(metric, sample) {
  const {sum, money, value, last, shown} = sample;
  let expression = last.raw + " 点";
  if (metric.period) expression = `${sum} ÷ ${metric.period} ≈ ${value} 点`;
  if (money) expression = `${value} 元 ÷ 100,000,000`;
  return `<div class="math"><code>${expression}</code>
      <strong>${shown} <small>${metric.unit}</small></strong></div>
    <p>${metric.operation}</p>
    ${metric.period ? inputsTable(sample) : ""}
    <div class="note">${metric.missing}</div>`;
}

function queryExplanation(source, metric, sample) {
  const endpoint = sample.money ? "/api/market-activity/{series_id}/view" : "/api/index-series/{index_id}/view";
  const version = sample.money
    ? "activity_id、observation_id 和绑定的 price_snapshot_id"
    : "snapshot_id 和 observation_id";
  const options = ["detail=range", "frequency=daily", "ma=" + (metric.period || "none")];
  if (sample.money) options.push("field=amount");
  return `<pre class="code-block">GET ${endpoint}</pre>
    <p>${metric.read}</p>
    ${information([
      [sample.money ? "series_id" : "index_id", `<code>${source.instrument}</code>`],
      ["查询示例", `<code>${options.join(" · ")}</code>，另传 start、end 和 formula_version。这里仅选择当前指标。`],
      ["固定版本", version + "。这些标识取自本次页面实际使用的版本。"],
      ["返回字段", `<code>${metric.selector}</code><br>按交易日定位返回行 i，和原始响应的行号分别核对。`],
      ["示例返回", `<code>${sample.value}</code> ${sample.field.unit}`]
    ])}`;
}

function traceSteps(source, metric, sample) {
  const {field, inputs, money, span, last, shown, value, i} = sample;
  const where = money ? "metric = amount" : "price_type = index_points";
  const relation = money
    ? "量额日文档 → metric_projection.row_id → daily_metric.id"
    : "price_projection.row_id → price_row.id";
  const example = metric.period ? "五个交易日的收盘点位" : last.locator + " = " + last.raw;
  const displayLinks = metric.period ? ["chart","format","sma"] : metric.links;
  const blocks = [
    {
      id: "display", icon: money ? "fund-screen" : "price-screen", name: "页面展示",
      short: shown + " " + metric.unit,
      title: metric.place, content: calculation(metric,sample), links: displayLinks
    },
    {
      id: "api", icon: "lookup-screen", name: "本地查询",
      short: metric.selector, title: "从本地接口读取哪一项？",
      content: queryExplanation(source, metric, sample),
      links: money ? ["apiMetric","queryMetric","readMetric","contract"] : ["apiPrice","queryPrice","readPrice","contract"]
    }
  ];
  if (metric.period) blocks.push({
    id: "formula", icon: "calc", name: "后端计算", short: "五日收盘点位的平均值",
    title: "五个输入怎样算出 MA5？",
    content: `<p>${metric.operation}</p>${inputsTable(sample)}
      <div class="math"><code>合计 ${sample.sum} 点 ÷ ${metric.period}</code><strong>${value} 点</strong></div>
      <p>公式版本 <code>${metric.formula}</code>。均线随查询计算，没有单独的 MA5 存储列。</p>`,
    links: ["range","series","sma"]
  });
  blocks.push(
    {
      id: "table", icon: "db", name: "本地数据库", short: field.target,
      title: "SQLite 里存了什么？",
      content: `<p>${relation}</p>${information([
        ["目标字段", `<code>${field.target}</code> · ${field.unit}`],
        ["标的与条件", `<code>${source.instrument}</code><br><code>${where}</code>`],
        ["交易日期", span]
      ])}${inputsTable(sample)}
      <p>${money ? "先锁定量额发布及其绑定的价格版本，再取同日的 amount 行。"
        : "从指定价格版本选择行，同一天有修订时按版本取值。"}${metric.period ? "读取五条原始日线，查询时再求平均。" : ""}</p>
      <a class="jump" href="${sourceURL(source,"storage")}">查看版本和表的关系 →</a>`,
      links: ["schema","select",money ? "metricRow" : "priceRow"]
    },
    {
      id: "evidence", icon: "report", name: "来源依据", short: "获取记录与原始行号",
      title: "如何找回当时的请求？",
      content: `<p>针对这个版本中的${inputs.length === 1 ? "一条记录" : "每一条输入"}，逐行核对获取证据。</p>
        ${information([
          ["数值行", `按 <code>kind = ${money ? "metric" : "price"}</code> 及事实行 id 找 <code>row_provenance</code>。`],
          ["获取记录", "关联 source_observation，结合版本核对来源、获取时间和原件标识。请求地址保存在来源元数据中。"],
          ["原件位置", "按 object_id 核对内容指纹，按 locator 定位至 kline 对应行。实际行号随请求区间而变化。"],
          ["示例位置", example]
        ])}
        <div class="note">这里说明查找方法。实际请求时间、版本号和原件内容须以工作库记录为准。</div>`,
      links: ["provenance","obs",money ? "activityStore" : "indexStore"]
    },
    {
      id: "original", icon: "exchange", name: source.exchange, short: "kline[i][" + i + "] · " + field.id,
      title: "回到交易所的原始列",
      content: `<p>${source.refs[money ? "metric" : "price"]} · ${source.title}。返回数组下标从 0 开始，${field.name}是每行第 ${i+1} 项。</p>
        <pre class="code-block">${source.method} ${textHTML(requestURL(source))}</pre>
        <div class="values">${inputs.map(row => `<code>${row.locator} = ${row.raw} ${field.unit}</code>`).join("")}</div>
        <p>${field.rule}${field.convert}</p>
        <a class="jump" href="${sourceURL(source,"fields",field.id)}">查看字段映射 →</a>`,
      links: ["endpoint","candles",money ? "bound" : "official"]
    }
  );
  return blocks;
}

function metricView(metric, item) {
  const source = sourceFor(metric);
  const sample = sampleOf(source, metric);
  const blocks = traceSteps(source,metric,sample);
  const active = blocks.find(b => b.id === item) ?? blocks[0];
  const next = blocks[blocks.indexOf(active)+1];
  const path = blocks.map(block => selectedLink(metricURL(metric,block.id),
    `${figure(block.icon)}<span><strong>${block.name}</strong><small>${block.short}</small></span>`, block === active, "node")
  ).join(connector("down"));
  return detailHeader(source,metric.feature,source.title,"指标溯源") +
    `<div class="sample-intro"><span>选一个读数，沿着下方路径反查。</span>
      <span class="tag synthetic">合成示例 · ${sample.last.day}</span></div>
    ${metricPicker(source,metric)}
    <div class="workbench trace">
      <nav class="sheet padded" aria-label="指标溯源路径">
        <h3>${metric.name}的来源</h3>
        <div class="trace-path">${path}</div>
      </nav>
      <article id="chosen" class="sheet padded selection-card">
        <div class="eyebrow">${metric.kind} / ${active.name}</div>
        <h3>${active.title}</h3>${active.content}
        <div class="inline-actions">
          ${next ? `<a class="next" href="${metricURL(metric,next.id)}">下一步 · ${next.name} →</a>` : ""}
          <a class="jump" href="${sourceURL(source)}">查看数据源详情 →</a>
        </div>
        ${fileLinks(active.links)}
      </article>
    </div>`;
}
