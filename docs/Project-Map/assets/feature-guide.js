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

function featureCover(route, inputs) {
  const {page,group,feature} = route;
  const {title,lead} = feature.guide;
  const category = Object.keys(page.groups).length > 1 ? `<small>${group}</small>` : "";
  const tree = feature.indexDaily ? '<a class="wi-tree" href="#overview/index/structure">查看功能全景</a>' : "";
  return `<section class="wi-cover"><div class="wi-inner">
    ${overviewHeader(route,category+tree)}
    <div class="wi-section"><h2>${icon(feature.icon)}${title}</h2><p>${lead}</p></div>
    <div class="wi-origins">${featureSources(inputs)}</div>
    ${overviewFold(indexRange, '<p>在数据控制台的缓存与额度中选择年限。只影响下次读取和预览，不自动取数或清理历史。</p>' +
      fileLinks(["webConsole","historyYears"]), "wi-settings")}
  </div></section>`;
}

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

function featureGuide(route,metric) {
  const {feature,key} = route;
  const readings = metricList.filter(m => m.feature === key);
  const source = sourceFor(metric);
  const sample = sampleOf(source,metric);
  const inputs = sample.inputs || traceInputs(source,metric);
  const result = textHTML(sample.shown) + (metric.unit.startsWith("%") || !metric.unit ? "" : " ") + metric.unit;
  const equation = metric.equation?.(...inputs.map(i => i.value));
  const drill = (metric.via || []).map(id => {
    const target = metricList.find(m => m.id === id);
    const href = overviewURL(target);
    return jump(href,"查看" + target.name);
  }).join("");
  const picker = featurePicker(readings,metric);
  const keys = [...new Set([...metric.links,...inputs.flatMap(i=>i.call.links)])];
  const details = `${overviewSteps(feature)}<p><strong>${feature.question}</strong>${feature.answer}</p>
    <nav class="wi-more" aria-label="相关资料">${relatedLinks(key)}${overviewDoc(feature)}</nav>${fileLinks(keys)}`;
  return `<article class="wi-day wi-guide wi-feature">
    ${featureCover(route,inputs)}
    <div class="wi-inner">
      <section class="wi-rules">
        <div class="wi-bar"><h2>${icon("calc")}计算规则</h2>${picker}</div>
        <div class="wi-calculation" aria-live="polite">
          <div><strong>${result}</strong><small>合成示例 · ${metric.name}</small></div>
          <div>${textHTML(metric.operation)}${equation ? `<small>${textHTML(equation)} ≈ ${result}</small>` : ""}</div>
        </div>
        ${featureInputs(inputs)}
        <p class="wi-note">${icon("minusCircle")}<span>${textHTML(metric.missing)}</span></p>
        ${drill ? `<div class="wi-links">${drill}</div>` : ""}
      </section>
      ${overviewRules("核对要点",source.policy,"filecheck")}
      <section class="wi-trace">
        <div class="wi-bar"><h2>${icon("trace")}指标溯源</h2><small>${source.title} · ${metric.name}</small></div>
        ${dailyTrace(source,metric,sample,result)}
      </section>
      ${overviewFold("流程说明、相关资料与代码",details,"wi-references")}
    </div>
  </article>`;
}
