"use strict";

// 功能说明只负责组合清单。请求、流程、合成读数和溯源与独立详情页共用。
function guideSource(id) {
  return sourceList.find(source => source.id === id);
}

function featurePicker(readings, metric, rows) {
  const groups = [...new Set(readings.map(m => m.source))];
  const options = groups.map(id => {
    const choices = readings.filter(m => m.source === id).map(m => {
      // 多个市场有同名读数，收起下拉框后仍要看得出是哪一市。
      const repeated = readings.some(other => other !== m && other.name === m.name);
      const label = repeated ? rows?.find(([,source]) => source === id)?.[0] : "";
      return `<option value="${overviewURL(m)}"${m === metric ? " selected" : ""}>${label ? label+" · " : ""}${m.name}</option>`;
    }).join("");
    return groups.length === 1 ? choices : `<optgroup label="${guideSource(id).title}">${choices}</optgroup>`;
  }).join("");
  return `<select class="wi-picker" aria-label="选择查看的指标">${options}</select>`;
}

function featureSources(guide, readings, metric) {
  if (!guide.rows) {
    const source = guideSource(guide.process);
    return `<div class="wi-links">${source.calls.map(call =>
      jump(sourceURL(source,"request",call.id),call.name)).join("")}
      ${jump(sourceURL(source,"flow","request"),"请求次数试算")}</div>`;
  }
  const markets = readings.filter(m => m.name === metric.name);
  const rows = guide.rows.map(([label,id,calls,note]) => {
    const source = guideSource(id);
    const target = markets.length > 1 && markets.find(m => m.source === id);
    const name = target ? selectedLink(overviewURL(target),label,target === metric,"wi-market") : label;
    const links = calls.map(key => {
      const call = source.calls.find(c => c.id === key);
      return `<a href="${sourceURL(source,"request",key)}" aria-label="${label} · ${call.name}">${call.name}</a>`;
    });
    return [name,`<div class="wi-calls">${links.join("")}</div>`,note];
  });
  return `<div class="wi-origins">${overviewTable("数据来源与接口",["资料","接口与示例","取值说明"],rows)}</div>`;
}

function featureRange(label) {
  return overviewFold(`<span>${label}　<strong>${indexRange}</strong></span>`,
    `<p>在 <code>history_config.py</code> 修改 <code>HISTORY_YEARS</code>，重启后端生效。首次下载和补齐历史按配置年限、上市或成立时间、可用交易日和本次范围查缺。年限不代表已下载完整。</p>${fileLinks(["years"])}`,
    "wi-settings");
}

function featureCover(route, readings, metric) {
  const {page,group,feature} = route;
  const guide = feature.guide;
  const category = Object.keys(page.groups).length > 1 ? `<small>${group}</small>` : "";
  const heading = guide.title || "数据来源与接口";
  return `<section class="wi-cover"><div class="wi-inner">
      ${overviewHeader(route,category)}
      <div class="wi-section">
        <div class="wi-bar wi-requests"><h2>${icon(guide.process ? feature.icon : "send")}${heading}</h2>
          ${guide.years ? featureRange(guide.years) : ""}</div>
        <p>${guide.lead}</p>
      </div>
      ${featureSources(guide,readings,metric)}
    </div></section>`;
}

// 一项计算可能跨来源，按输入自身的来源生成字段与存储链接，保留原单位。
function featureInputs(inputs) {
  const location = ({origin,field,store}) => {
    const key = store?.id || (field.metric ? "metric" : "price");
    return `<a href="${sourceURL(origin,"storage",key)}"><code>${textHTML(store?.table || field.target)}</code></a>`;
  };
  const shared = inputs.length > 1 && inputs[0].store && inputs.every(row => row.store === inputs[0].store);
  const rows = inputs.map(input => {
    const {origin,field,raw,value} = input;
    const name = `<a href="${sourceURL(origin,"fields",field.id)}">${field.name}</a>`;
    const columns = [name,`<code>${textHTML(raw)}</code>`];
    if (!shared) columns.push(location(input));
    return [...columns,`${textHTML(value)} ${field.unit}`];
  });
  const headings = ["输入项","字段或取值路径"];
  if (!shared) headings.push("本地存储与定位");
  // 挂牌日、列表行情等会从两个来源引用同一张表，保留两边各自的存储关系入口。
  const other = shared ? [...new Set(inputs.map(row => row.origin))].slice(1).map(source =>
    `　<a href="${sourceURL(source,"storage",inputs[0].store.id)}">${source.title}的存储关系</a>`).join("") : "";
  const storage = shared ? `<p class="wi-note">${icon("db")}<span><strong>本地存储与定位</strong>${location(inputs[0])}${other}</span></p>` : "";
  return `<div class="wi-inputs">${overviewTable("计算用到的字段和本地记录",[...headings,"合成输入"],rows)}${storage}</div>`;
}

function featureRules(guide, selected) {
  if (!guide.rules) return "";
  const variant = guide.rulesBySource?.[selected.id];
  const source = variant ? selected : guideSource(guide.rules[1]);
  const [title,...keys] = variant || [guide.rules[0],...guide.rules.slice(2)];
  const rules = keys.map(key => {
    const step = source.flow.find(s => s.id === key);
    const link = s => `<a href="${sourceURL(source,"flow",s.id)}">${s.name}</a>`;
    return [link(step), step.body + (step.branch ? `<p>${link(step.branch)}　${step.branch.body}</p>` : "")];
  });
  return overviewRules(title,rules,"filecheck");
}

function featureProcess(feature) {
  const guide = feature.guide;
  if (!guide.process) return "";
  const source = guideSource(guide.process);
  const policies = source.policy.filter(([name]) => guide.policies?.includes(name));
  return overviewRun(source,feature.name) + (policies.length ? overviewRules("执行与异常处理",policies,"time") : "");
}

function featureOutline(route) {
  return `<article class="wi-day wi-guide">
    <section class="wi-cover"><div class="wi-inner">${overviewHeader(route)}</div></section>
    <div class="wi-inner">${featureDetail(route)}</div>
  </article>`;
}

function featureGuide(route,metric) {
  const {feature,key} = route;
  const guide = feature.guide;
  const readings = metricList.filter(m => m.feature === key);
  const source = sourceFor(metric);
  const sample = sampleOf(source,metric);
  const inputs = sample.inputs || traceInputs(source,metric);
  const result = textHTML(sample.shown) + (metric.unit.startsWith("%") || !metric.unit ? "" : " ") + metric.unit;
  const equation = metric.equation?.(...inputs.map(i => i.value));
  const drill = (metric.via || []).map(id => {
    const target = metricList.find(m => m.id === id);
    const href = target.dailyKey ? dailyURL(target) : routes.get(target.feature).feature.guide
      ? overviewURL(target) : metricURL(target,"formula");
    return jump(href,"查看" + target.name);
  }).join("");
  const picker = featurePicker(readings,metric,guide.rows);
  const steps = guide.process ? guideSource(guide.process).flow : [];
  const keys = [...new Set([...metric.links,...steps.flatMap(s => [...s.links,...(s.branch?.links || [])])])];
  const details = `${overviewSteps(feature)}<p><strong>${feature.question}</strong>${feature.answer}</p>
    <nav class="wi-more" aria-label="相关资料">${relatedLinks(key)}${overviewDoc(feature)}</nav>${fileLinks(keys)}`;
  return `<article class="wi-day wi-guide wi-feature">
    ${featureCover(route,readings,metric)}
    <div class="wi-inner">
      ${featureProcess(feature)}
      <section class="wi-rules">
        <div class="wi-bar"><h2>${icon("calc")}${guide.process ? "读数与字段" : "计算规则"}</h2>${picker}</div>
        <div class="wi-calculation" aria-live="polite">
          <div><strong>${result}</strong><small>合成示例 · ${metric.name}</small></div>
          <div>${textHTML(metric.operation)}${equation ? `<small>${textHTML(equation)} ≈ ${result}</small>` : ""}</div>
        </div>
        ${featureInputs(inputs)}
        <p class="wi-note">${icon("minusCircle")}<span>${textHTML(metric.missing)}</span></p>
        ${drill ? `<div class="wi-links">${drill}</div>` : ""}
      </section>
      ${featureRules(guide,source)}
      <section class="wi-trace">
        <div class="wi-bar"><h2>${icon("trace")}指标溯源</h2><small>${source.title} · ${metric.name}</small></div>
        ${dailyTrace(source,metric,sample,result)}
      </section>
      ${overviewFold("流程说明、相关资料与代码",details,"wi-references")}
    </div>
  </article>`;
}
