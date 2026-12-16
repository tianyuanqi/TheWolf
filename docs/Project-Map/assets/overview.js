"use strict";

// 行情总览的说明页和独立溯源页共用指标、合成输入、计算步骤和证据。
function overviewURL(metric) {
  return "#" + metric.feature + "/" + metric.id;
}

function overviewDoc({ref}) {
  return `<a href="../${ref[1]}" target="_blank" rel="noopener">${ref[0]} ↗</a>`;
}

function overviewSteps(feature) {
  return `<ol class="wi-outline">${feature.steps.map(([,title,body]) =>
    `<li><strong>${title}</strong>${body}</li>`).join("")}</ol>`;
}

function overviewTable(label, headings, rows) {
  return `<div class="wi-data"><table aria-label="${label}">
    <thead><tr>${headings.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(([label,...values]) => `<tr><th scope="row">${label}</th>${values.map(v =>
      `<td>${v}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div>`;
}

function overviewRules(title, rules, symbol = "calc") {
  return `<section class="wi-rules"><h2>${icon(symbol)}${title}</h2>
    <dl class="wi-list">${rules.map(([key,value]) => `<dt>${key}</dt><dd>${value}</dd>`).join("")}</dl>
  </section>`;
}

function periodsGuide(route, metric, sample, picker) {
  const rules = indexPeriodRules;
  const columns = rules.fields.map(([id,how]) => {
    const field = shIndex.fields.find(f => f.id === id);
    const key = field.metric ? ` <small>metric = ${field.metric}</small>` : "";
    return [field.name,`<code>${field.target.replace(".", ".<wbr>")}</code>${key}`,how];
  });
  const money = metric.field === "amount";
  const values = sample.inputs.map(row => row.value ?? row.raw);
  const n = values.length;
  const numbers = money ? values.map(value => inYi(Number(value))) : values;
  // 只为说明展开这组输入，最终显示与舍入统一由指标清单和 sampleOf 提供。
  const sum = sample.sum || numbers.reduce((sum,value) => sum + Number(value),0).toLocaleString("en-US");
  const mean = money ? sample.shown : sample.exact || Number(sample.value).toFixed(4);
  const label = money ? "成交额合计" : "收盘合计";
  const cover = `<div class="wi-section"><h2>${icon("calendar")}从日 K 合成周 K 和月 K</h2>
    <p>${rules.groups}</p></div>
    ${overviewTable("周期与本地字段",["指标","本地日值","周、月 K 取值"],columns)}
    <p class="wi-note">${icon("db")}<span>按 <code>instrument_id</code> 和 <code>trade_date</code> 取同一指数、同一价格版本及配套量额。周 K、月 K 和均线在读取时计算。</span></p>`;
  const body = `<section class="wi-rules">
      <div class="wi-bar"><h2>${icon("average")}均线怎么算</h2>${picker}</div>
      <p class="wi-intro">均线包含当前一期。日 K 的 MA5 看 5 个交易日，周 K 看 5 周，月 K 看 5 个月。</p>
      <div class="wi-calculation" aria-live="polite">
        <div><strong>${sample.shown} ${metric.unit}</strong><small>合成示例 · 日 K ${metric.name}</small></div>
        <div>${numbers.join(" ＋ ")}
          <small>${label} ${sum} ÷ ${n} ≈ ${mean} ${metric.unit}${money ? "（为便于阅读，金额换成亿元列出）" : "（保留 4 位）"}</small></div>
      </div>
      <dl class="wi-list"><dt>价格均线</dt><dd>${rules.price}</dd>
        <dt>量额均线</dt><dd>${rules.activity}</dd>
        <dt>可选期数</dt><dd>默认 ${rules.defaults.join("、")} 期，还可选 ${rules.optional.join("、")} 期。</dd></dl>
    </section>
    ${overviewRules("涨跌幅与缺值",[
      ["周期涨跌幅",rules.change],["周期未完",rules.incomplete],["均线留空",rules.missing]
    ],"minusCircle")}`;
  return {cover,body,links:["readPrice","readMetric","range","bounds","bars","series","sma","sum","periods","defaultMa"]};
}

function turnoverGuide() {
  const total = metricList.find(m => m.id === "market-total");
  const source = sourceFor(total);
  const sample = sampleOf(source,total);
  const format = v => v.toLocaleString("en-US",{maximumFractionDigits:4});
  const amounts = [];
  const rows = source.markets.map(([call,name,key]) => {
    const fields = sample.inputs.filter(x => x.call.id === call);
    const values = fields.map(({field,value})=>field.unit === "元" ? inYi(Number(value)) : Number(value));
    const parts = fields.map(({field},i) =>
      `<a href="${sourceURL(source,"fields",field.id)}">${field.name}</a> ${format(values[i])}`);
    const amount = values.reduce((a,b)=>a+b,0);
    amounts.push(amount);
    return [`<a href="${sourceURL(source,"request",call)}">${name}</a>`,
      parts.join(" ＋ "),fields.map((_,i)=>`<code>${key}:${i}</code>`).join(" "),format(amount)];
  });
  const cover = `<div class="wi-section"><h2>${icon("calc")}当日成交额怎么算</h2>
      <p>${marketRules.sum}。取交易所日报，排除 B 股、基金、债券和回购。</p></div>
    <div class="wi-calculation">
      <div><strong>${sample.shown} ${total.unit}</strong><small>合成示例 · ${source.date}</small></div>
      <div>${amounts.map(format).join(" ＋ ")} = ${format(amounts.reduce((a,b)=>a+b))} 亿元
        <small>${marketRules.amount}</small></div>
    </div>
    <div class="wi-markets">${overviewTable("三市日报分项",["日报","分项<span>（亿元）</span>","本地 metric 示例","小计<span>（亿元）</span>"],rows)}</div>
    <p class="wi-note">${icon("minusCircle")}<span>${total.missing} 指数副图的成交额只属于该指数，不能拿来拼成三市总额。</span></p>`;
  const parts = source.stores.find(s => s.id === "parts");
  const history = source.calls.filter(c => c.id !== "baseline").map(c => {
    const raw = source.fields.filter(f=>f.call===c.id).map(f=>
      `<a href="${sourceURL(source,"fields",f.id)}"><code>${textHTML(f.raw)}</code></a>`);
    return `<p><a href="${sourceURL(source,"request",c.id)}">${c.name}</a>　${c.note}<br>${raw.join("　")}</p>`;
  }).join("");
  const body = overviewRules("本地取数与计算",[
    ["选版本",`按 <code>activity_id</code> 和 <code>observation_id</code> 选定量额版本与观察记录，从当天日文档的 <code>components</code> 取应有分项。`],
    ["找分项",`<a href="${sourceURL(source,"storage",parts.id)}"><code>${parts.table}</code></a>。${parts.locate} 序号只表示排列位置。`],
    ["求合计",`按当天应有的市场和类别，对 <code>daily_metric.value</code> 求和。合计按日现算，页面读取 <code>${total.selector}</code>。`],
    ["历史范围",marketRules.history + overviewFold("各市场的日期分界和原始字段",history)]
  ],"db") + overviewRules("比较与均线",[
    ["涨跌幅",marketRules.compare],["近一年",marketRules.year],
    ["成交额均线",marketRules.ma]
  ],"average");
  return {cover,body,links:["marketSh","marketSz","marketBj","component","activitySnapshot","metricRow","marketRows","marketAvg","marketCard","scale"]};
}

function overviewRun(source, label) {
  const steps = source.flow.map(s => `<li>
    <h3><a href="${sourceURL(source,"flow",s.id)}">${s.name}${icon("chevron")}</a></h3>
    <div>${s.body}${s.branch ? `<p><a href="${sourceURL(source,"flow",s.branch.id)}">${s.branch.name}</a>　${s.branch.body}</p>` : ""}</div>
  </li>`).join("");
  return `<ol class="wi-run" aria-label="${label}步骤">${steps}</ol>`;
}

function refreshGuide(route) {
  const source = sourceForRoute(route.key);
  const cover = `<div class="wi-section"><h2>${icon("refresh")}只补本地缺少的交易日</h2>
    <p>打开行情页只读本地。手动更新时，价格、指数成交量和成交额、三市日报分别查缺。</p>
    <div class="wi-links">${source.calls.map(c=>jump(sourceURL(source,"request",c.id),c.name+"接口")).join("")}
      ${jump(sourceURL(source,"flow","request"),"请求次数试算")}</div></div>`;
  const body = overviewRun(source,route.feature.name) +
    overviewRules("等待、重试和进度",[
      ["临时故障",`断线、超时等按各来源的规则重试原请求。日期、结构或身份校验失败时停止。${jump(sourceURL(shIndex,"flow","retry"),"指数重试")} ${jump(sourceURL(sourceList.find(s=>s.id==="market-daily"),"flow","retry"),"日报重试")}`],
      ...source.policy.filter(([label])=>["收盘数据迟到","查询节奏","重读行情"].includes(label))
    ],"time");
  return {cover,body,links:[...new Set(source.flow.flatMap(s=>[...s.links,...(s.branch?.links || [])]))]};
}

const overviewGuides = {averages:periodsGuide,turnover:turnoverGuide,refresh:refreshGuide};

function overviewGuide(route,metric) {
  const {feature,key} = route;
  if (feature.guide.focus) return featureGuide(route,metric);
  const source = sourceFor(metric);
  const sample = sampleOf(source,metric);
  const result = textHTML(sample.shown) + (metric.unit === "%" ? "" : " ") + metric.unit;
  const label = m => m.dailyKey ? indexHistory.find(x=>x.id===m.source).name + " · " + m.name : m.name;
  const choices = metricList.filter(m => m.feature === key).map(m =>
    `<option value="${overviewURL(m)}"${m === metric ? " selected" : ""}>${label(m)}</option>`);
  const picker = `<select class="wi-picker" aria-label="选择查看的指标">${choices.join("")}</select>`;
  const {cover,body,links} = overviewGuides[feature.id](route,metric,sample,picker);
  const traceTitle = metric.dailyKey ? `<span>${label(metric)}</span>` : `<small>合成示例</small>${picker}`;
  const details = `${overviewSteps(feature)}<p><strong>${feature.question}</strong>${feature.answer}</p>
    <nav class="wi-more" aria-label="相关资料">${relatedLinks(key)}${overviewDoc(feature)}</nav>${fileLinks(links)}`;
  return `<article class="wi-day wi-guide">
    <section class="wi-cover"><div class="wi-inner">${overviewHeader(route)}${cover}</div></section>
    <div class="wi-inner">${body}
      <section class="wi-trace">
        <div class="wi-bar"><h2>${icon("trace")}指标溯源</h2>${traceTitle}</div>
        ${dailyTrace(source,metric,sample,result)}
      </section>
      ${overviewFold("流程说明、相关资料与代码",details,"wi-references")}
    </div>
  </article>`;
}
