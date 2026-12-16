"use strict";

// 每个样例只展现实际存在的一次请求、一次本地读取或一份报告。跨来源计算在指标页组合。
function valueFor(source, key) {
  const field = source.fields.find(f => f.id === key);
  if (!field) throw new Error(source.id + " 缺少字段 " + key);
  if (field.value != null) return field.value;
  return dataColumn(source, key).values.at(-1);
}

function filled(source, text) {
  return text.replace(/\{\{([\w-]+)\}\}/g, (_, key) => valueFor(source, key));
}

function codeBox(value) {
  return `<pre class="wx-pre wx-json">${textHTML(value)}</pre>`;
}

// 只加换行和颜色，避免把原始小数转成浮点数再拼回，丢掉末尾的零。
// 带固定包装的响应也只按文本查看。表格、报告和本地摘录保留原排版。
function responseBox(source, call) {
  const value = filled(source,call.response);
  const wrapped = value.match(/^(\w+\()([\s\S]*)(\);?)$/);
  const raw = (wrapped?.[2] || value).trim();
  if (!/^[\[{]/.test(raw)) return codeBox(value);
  try { JSON.parse(raw); } catch { return codeBox(value); }
  const tokens = raw.match(/"(?:\\.|[^"\\])*"|[{}\[\],:]|[^\s{}\[\],:"]+/g);
  const levels = [];
  const line = () => "\n" + "  ".repeat(levels.filter(Boolean).length);
  const body = tokens.map((part,i) => {
    const next = tokens[i+1];
    if (part === "[" || part === "{") {
      const multiline = part === "{" ? next !== "}" : next === "{" || next === "[";
      levels.push(multiline);
      return part + (multiline ? line() : "");
    }
    if (part === "]" || part === "}") return (levels.pop() ? line() : "") + part;
    if (part === ",") return part + (levels.at(-1) ? line() : " ");
    if (part === ":") return ": ";
    const label = next === ":" ? "wx-key" : "wx-raw";
    return `<span class="${label}">${textHTML(part)}</span>`;
  }).join("");
  const scroll = body.split("\n").length > 15;
  const attrs = scroll ? ' tabindex="0" aria-label="滚动查看返回内容"' : "";
  return `<pre class="wx-pre wx-json${scroll ? " wx-response" : ""}"${attrs}>${textHTML(wrapped?.[1] || "")}${body}${textHTML(wrapped?.[3] || "")}</pre>`;
}

function requestHeaders(request) {
  const local = request.split("\n").filter(line => /^(GET|POST) \/api\//.test(line));
  if (!local.length) return "";
  const headers = [...localRequestHeaders];
  const links = new Set(["localBinding"]);
  if (local.some(line => line.startsWith("POST "))) headers.push("POST · Content-Type: application/json");
  for (const line of local) {
    const action = line.split("?")[0].split("/").at(-1);
    const profile = responseProfiles[action];
    if (!profile || request.includes("profile=" + profile)) continue;
    headers.push(action + " · Accept: application/json;profile=" + profile);
    links.add(action === "preview" ? "consolePreview" : "stockProfiles");
  }
  return fold("本地请求头示例", codeBox(headers.join("\n")) +
    "<p>实例和配置标识来自当前连接。这里只展示占位符，不读取本机配置。</p>" + fileLinks([...links]));
}

function guideLinks(source) {
  return (source.see || []).map(id => {
    const other = sourceList.find(s => s.id === id);
    return jump(sourceURL(other), other.title);
  }).join("");
}

function requestGuide(source, item) {
  const active = source.calls.find(c => c.id === item) || source.calls[0];
  const choices = source.calls.map(c => selectedLink(sourceURL(source, "request", c.id), c.name, c === active, "wx-chip"));
  const fields = source.fields.filter(f => f.call === active.id);
  const fieldLinks = fields.map(f => jump(sourceURL(source, "fields", f.id), f.name)).join("");
  const request = filled(source, active.request);
  const method = request.split(" ")[0];
  const label = source.local ? "本地操作" : "请求示例";
  const strategy = source.queries ? fold("分项请求说明", information(source.queries)) : "";
  return `<div class="wx-doc">
    <nav class="wx-chips" aria-label="选择接口或资料">${choices.join("")}</nav>
    <div class="wx-pair">
      <article class="wx-card">
        ${heading("send","blue",label,tag(method))}
        ${codeBox(request)}${requestHeaders(request)}
        <p>${textHTML(active.note)}</p>
        ${section("范围与频率", information(source.policy.slice(0,2)))}
        <div class="wx-foot">${jump(sourceURL(source,"flow","request"),source.trial ? "试算请求次数" : "查看处理流程")}
          ${jump(sourceURL(source,"flow",source.failure || "retry"),"查看失败处理")}</div>
        ${strategy}${references(source,active.links)}
      </article>
      <article class="wx-card">
        ${heading("terminal","teal",source.local ? "本地结果摘录" : "返回内容摘录",sampleTag)}
        ${responseBox(source, active)}
        <p class="wx-muted">${source.note} 示例只节选定位所需的字段，省略其他行和响应外层。</p>
        ${section("字段与校验",`<div class="wx-foot">${fieldLinks || jump(sourceURL(source,"fields"),"查看字段")}</div>`)}
        ${section("本地存储",`<div class="wx-foot">${[...new Set(fields.map(f=>f.store))].map(key => {
          const store = source.stores.find(t=>t.id === key);
          return jump(sourceURL(source,"storage",key),store.name);
        }).join("") || jump(sourceURL(source, "storage"),"查看存储关系")}</div>`)}
        ${fold("查看完整处理规则",information(source.policy))}
      </article>
    </div>
    <div class="wx-foot"><strong>从示例反查</strong>${metricLinks(source)}</div>
    ${source.see?.length ? `<div class="wx-foot"><strong>相关资料</strong>${guideLinks(source)}</div>` : ""}
  </div>`;
}

/** 仅试算当前说明里的一种请求，不把页数、文件、交易日或额度错误地混为一项。 */
function trialBox(source) {
  const {label, note, cases} = source.trial;
  const buttons = cases.map(([name], i) => `<button type="button" class="wx-chip" data-trial="${i}">${name}</button>`).join("");
  return section("", `<div class="wx-trial">
    <div class="wx-row"><h3>请求次数试算 ${sampleTag}</h3><output class="wx-result" aria-live="polite"></output></div>
    <p>${label}</p><div class="wx-chips" role="group" aria-label="选择试算情形">${buttons}</div>
    <p class="wx-equation"></p><p class="wx-muted">${note}</p></div>`);
}

const trials = new Map();
function bindTrial(source) {
  const demo = $(".wx-trial");
  if (!demo) return;
  const choose = index => {
    trials.set(source.id,index);
    const [, count, detail] = source.trial.cases[index];
    demo.querySelectorAll("button").forEach((b,i) => b.setAttribute("aria-pressed",i === index));
    demo.querySelector("output").innerHTML = `共 <b>${count}</b> 次`;
    demo.querySelector(".wx-equation").textContent = detail;
  };
  demo.addEventListener("click", event => {
    const button = event.target.closest("[data-trial]");
    if (button) choose(Number(button.dataset.trial));
  });
  choose(trials.get(source.id) ?? 0);
}

function guideFlow(source, item) {
  const nodes = source.flow.flatMap(n => n.branch ? [n,n.branch] : [n]);
  const active = nodes.find(n => n.id === item) || nodes.find(n => n.id === "request") || nodes[0];
  const request = active.id === "request";
  const retry = active.id === (source.failure || "retry");
  const wait = source.waits?.map(t => `<b>${t} 秒</b>`).join(icon("right"));
  const demo = source.trial && request ? trialBox(source) : "";
  const other = !request ? jump(sourceURL(source,"flow","request"),source.trial ? "试算请求次数" : "查看操作") : "";
  const panel = heading(active.icon,active.tone || "blue",active.name,
    request ? jump(sourceURL(source), "接口示例") : tag(source.flow.includes(active) ? "主流程" : "处理规则")) +
    `<p>${active.body}</p>${demo}` +
    (retry && wait ? section("短暂故障的等待时间",`<div class="wx-waits">${wait}</div>`) : "") +
    (retry || request ? section("范围、间隔与失败处理", information(source.policy))
      : fold("范围、间隔与失败处理", information(source.policy))) +
    `<div class="wx-foot">${other}${jump(sourceURL(source,"fields"),"核对字段")}
      ${jump(sourceURL(source,"storage"),"查看本地存储")}</div>` +
    (active.id === "read" ? `<div class="wx-foot">${metricLinks(source)}</div>` : "") +
    references(source,active.links, guideLinks(source));
  return splitView(flowMap(source,active),panel);
}

function fieldGuide(source, item) {
  const chosen = source.fields.find(f => f.id === (item || source.initial)) || source.fields[0];
  const call = source.calls.find(c => c.id === chosen.call);
  const store = source.stores.find(t => t.id === chosen.store);
  const fields = source.fields.map(f => {
    const value = textHTML(valueFor(source, f.id));
    const parts = `<span><strong>${f.name}</strong><code>${textHTML(f.raw)}</code></span>
      <span>${value} <small>${f.unit}</small></span>${icon("chevron")}`;
    return selectedLink(sourceURL(source,"fields",f.id),parts,f === chosen,"wx-frow");
  });
  const left = `<nav class="wx-data" aria-label="响应字段">
    <div class="wx-tablehead"><span>字段与位置</span><span>示例原值</span></div>${fields.join("")}</nav>`;
  const right = heading("list","blue",chosen.name,sampleTag) +
    `<div class="wx-fieldval"><b>${textHTML(valueFor(source,chosen.id))} <small>${chosen.unit}</small></b>
      <code>${textHTML(chosen.raw)}</code></div>` +
    section("校验与换算",`<p>${chosen.rule}</p><div class="wx-foot">${jump(sourceURL(source,"request",call.id),call.name)}</div>`) +
    section("本地存储",codeBox(store.table) + `<p>${store.locate}</p>` +
      (chosen.target ? `<p>本地读数 <code>${chosen.target}</code></p>` : "") +
      `<div class="wx-foot">${jump(sourceURL(source,"storage",store.id),"查看存储关系")}${metricLinks(source,chosen.id)}</div>`) +
    fold("返回内容摘录",responseBox(source,call)) +
    references(source,[...new Set([...call.links,...store.links])]);
  return splitView(left,right);
}

function storagePath(source, item) {
  const store = source.stores.find(t => t.id === item) || source.stores[0];
  const choices = source.stores.map(t => selectedLink(sourceURL(source,"storage",t.id),
    `${glyph("db","violet")}<span><strong>${t.name}</strong><small><code>${textHTML(t.table)}</code></small></span>${icon("chevron")}`,
    t === store,"wx-stage")).join("");
  const left = `<nav class="wx-timeline wx-stores" aria-label="本地记录">
    <div class="wx-lane-title">${source.title}</div>${vertical(true)}
    <div class="wx-records">${choices}</div>${vertical(true)}
    <div class="wx-lane-title">${source.local ? "核对范围和操作记录" : "核对版本与来源依据"}</div></nav>`;
  const fields = source.fields.filter(f => f.store === store.id);
  const locate = fields.map(f => [jump(sourceURL(source,"fields",f.id),f.name),`<code>${textHTML(f.raw)}</code>`]);
  const right = heading("db","violet",store.name,tag(store.tag || "SQLite")) + codeBox(store.table) +
    `<p>${store.locate}</p>` + (locate.length ? section("对应字段",information(locate)) : "") +
    section("怎么核对来源",`<p>${source.evidence}</p>`) +
    `<div class="wx-foot">${metricLinks(source)}</div>` +
    (source.storage ? fold("本地记录与读取顺序",information(source.storage)) : "") +
    references(source,store.links,`<a href="../Architecture-V0.1.md#data-relationships" target="_blank" rel="noopener">存储映射 ↗</a>`);
  return splitView(left,right);
}

const guideRenderers = {request:requestGuide, flow:guideFlow, fields:fieldGuide, storage:storagePath};


/** 同一条指标可能同时使用日线、快照、财报或公告。每个输入保留其独立的表和原始位置。 */
function traceInputs(source, metric) {
  return metricFields(metric).map(ref => {
    const [path,back] = ref.split("@");
    const [a,b] = path.split(":");
    const origin = b ? sourceList.find(s => s.id === a) : source;
    const key = b || a;
    const original = origin.fields.find(f => f.id === key);
    const field = back ? {...original,name:dayLabel(origin.rows.at(-1-Number(back))[0])+" "+original.name} : original;
    const store = origin.stores?.find(t => t.id === field.store);
    const call = origin.calls?.find(c => c.id === field.call);
    const position = origin.fields.indexOf(original);
    const row = (origin.rows?.length || 1) - 1 - Number(back || 0);
    return {origin,field,store,call,raw:field.raw || `kline[${row}][${position}]`,
      value:back ? origin.rows[row][position] : valueFor(origin,key)};
  });
}

function guideSample(source, metric) {
  const inputs = traceInputs(source,metric);
  const values = inputs.map(input => input.value);
  const value = metric.compute ? metric.compute(...values.map(Number)) : values[metric.displayInput ?? 0];
  const digits = metric.places;
  const shown = typeof value === "number" || (digits != null && /^-?\d+(\.\d+)?$/.test(value))
    ? new Intl.NumberFormat("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits}).format(value)
    : value;
  const summary = metric.diagram?.(values.map(Number)).map(([name,value,unit]) => ({field:{name,unit},value}));
  return {field:inputs[0].field,inputs,value,shown,summary};
}

// 有可比较的多期数值才画趋势。其他卡片用占比环或输入汇合图，不捏造历史点。
function guideSpark(metric, sample) {
  let marks, color = "teal";
  const values = metric.series?.(sample.inputs.map(v => Number(v.value)));
  if (values?.length > 1) {
    const low = Math.min(...values), range = Math.max(...values) - low || 1;
    const points = values.map((v,i) => [4 + 85 * i / (values.length - 1), 36 - 28 * (v - low) / range]);
    marks = `<path d="M${points.map(p => p.join(" ")).join("L")}" stroke-width="2.4" fill="none" stroke="currentColor"/>` +
      points.map(([x,y]) => `<circle cx="${x}" cy="${y}" r="3" fill="currentColor"/>`).join("");
    color = "blue";
  } else if (metric.share && metric.unit === "%" && sample.value >= 0 && sample.value <= 100) {
    marks = `<circle cx="70" cy="22" r="17" opacity=".15"/><circle cx="70" cy="22" r="17"
      pathLength="100" transform="rotate(-90 70 22)" stroke-dasharray="${sample.value} 100"/>`;
    marks = `<g stroke="currentColor" fill="none" stroke-width="6">${marks}</g>`;
  } else {
    const inputs = sample.summary || sample.inputs;
    const count = inputs.length;
    color = count > 1 ? "violet" : "blue";
    marks = inputs.map((_,i) => {
      const y = count === 1 ? 22 : 5 + i * 34 / (count - 1);
      return `<circle cx="13" cy="${y}" r="3" fill="currentColor"/>
        <path d="M18 ${y} C41 ${y} 39 22 60 22 H78" fill="none" stroke="currentColor" stroke-width="2" opacity=".62"/>`;
    }).join("") + '<circle cx="80" cy="22" r="5" fill="currentColor"/>';
  }
  return `<svg class="wx-spark" aria-hidden="true" viewBox="0 0 96 44" style="--spark:var(--wm-${color})">${marks}</svg>`;
}

function inputRows(inputs) {
  return information(inputs.map(({origin,field,value}) =>
    [jump(sourceURL(origin,"fields",field.id),field.name),`<b>${textHTML(value)}</b> ${field.unit}`]));
}

function guideChart(metric, sample) {
  const inputs = sample.summary || sample.inputs;
  const caption = `<figcaption><span><b>${metric.name}</b></span><span>${textHTML(sample.shown)} ${metric.unit}</span></figcaption>`;
  const count = inputs.length;
  const graph = inputs.map(({field, value},i) => {
    const y = 23 + i * 46;
    const target = count * 23;
    return `<path d="M127 ${y} C158 ${y} 148 ${target} 180 ${target}" stroke="var(--wm-blue)" opacity=".6" stroke-width="1.5" fill="none"/>
      <circle cx="127" cy="${y}" r="2.8" fill="var(--wm-blue)"/>
      <text x="0" y="${y-4}">${textHTML(field.name)}</text>
      <text x="0" y="${y+11}" class="wx-spot">${textHTML(value)} ${field.unit}</text>`;
  }).join("");
  return `<figure class="wx-chart">${caption}<svg class="wx-inputs" role="img" aria-label="${metric.name}的合成输入"
    viewBox="0 0 300 ${46*count}">${graph}
    <rect x="180" y="${count*23-20}" width="119" height="40" rx="8" fill="var(--wm-tint)"/>
    <text class="wx-spot" x="239" y="${count*23+4}" text-anchor="middle">${textHTML(sample.shown)} ${metric.unit}</text>
  </svg></figure>`;
}

function tableTrail(inputs) {
  const stores = new Set(inputs.map(x=>x.store));
  return [...stores].map(store => {
    const {field,origin} = inputs.find(x => x.store === store);
    const table = store?.table || field.target;
    const key = store?.id || (field.metric ? "metric" : "price");
    return codeBox(table) + `<p>${store?.locate || "用发布版本、指数身份与交易日匹配事实行。"}</p>
      <div class="wx-foot">${jump(sourceURL(origin,"storage",key),"查看" + (store?.name || field.name) + "的存储关系")}</div>`;
  }).join("");
}

function originalInputs(inputs) {
  const calls = new Set(inputs.map(x => x.call));
  return [...calls].map(call => {
    const group = inputs.filter(x => x.call === call);
    const origin = group[0].origin;
    const request = call ? filled(origin,call.request) : "GET " + requestURL(origin);
    return codeBox(request) + information(group.map(({field,raw,value}) =>
      [jump(sourceURL(origin,"fields",field.id),field.name),`<code>${textHTML(raw)} = ${textHTML(value)}</code><br>${field.rule}${field.convert ? " " + field.convert : ""}`])) +
      `<div class="wx-foot">${jump(sourceURL(origin,"request",call?.id),"查看" + (call?.name || origin.title) + "示例")}</div>`;
  }).join("");
}

function guideTrace(source, metric, sample) {
  const {inputs,shown} = sample;
  const route = routes.get(metric.feature);
  const first = inputs[0];
  const result = shown + " " + metric.unit;
  const owners = [...new Set(inputs.map(x => x.origin))];
  const links = (key) => [...new Set(inputs.flatMap(x => x[key]?.links || metric.links))];
  const formula = metric.operation;
  const home = route.feature.guide?.focus ? overviewURL(metric) : "#" + route.key;
  const related = (metric.via || []).map(id => {
    const target = metricList.find(m => m.id === id);
    return jump(metricURL(target, target.inputs ? "formula" : "display"),"拆解" + target.name);
  }).join("");
  const drill = related ? `<div class="wx-foot">${related}</div>` : "";
  const steps = [
    ["display","chart","blue","页面展示",result,metric.kind,metric.links, () =>
      `<p>${metric.place || route.page.name + " · " + route.feature.name}。${metric.name}取自以下合成输入。</p>` +
      guideChart(metric,sample) + section("取值方法", `<p>${formula}</p>`) + drill],
    ["api","terminal","teal",source.local ? "本地服务" : "本地查询",metric.selector,metric.api.split(" ")[0],metric.links, () =>
      codeBox(metric.api) + requestHeaders(metric.api) + section("字段位置",codeBox(metric.selector)) +
      `<p>${metric.read || source.read}</p>` + `<div class="wx-foot">${jump(home, "返回" + route.feature.name)}</div>`],
    ["formula","calc","amber",metric.compute ? "计算依据" : "取值与单位",metric.name + " · " + inputs.length + " 项输入",
      "合成示例",metric.links,() => `<p>${formula}</p>${inputRows(inputs)}
        ${section("结果",codeBox((metric.equation ? metric.equation(...inputs.map(x=>x.value)) + " = " : "") + result))}${drill}`],
    ["table","db","violet","本地存储",first.store?.table || first.field.target,first.store?.tag || source.storageTag || "SQLite",links("store"),() =>
      `<p>${metric.storage || "从页面所选范围开始，按下列条件匹配记录。计算结果未必对应一列。"}</p>` + tableTrail(inputs)],
    ["evidence","filecheck","amber",source.local ? "核对依据" : "来源依据",owners.map(s=>s.title).join(" · "),
      "核对顺序",links("store"),() => owners.map(s => `<p>${s.evidence || "按 row_provenance → source_observation → original_object 找到对应版本的原件与行号。"}</p>
        <div class="wx-foot">${jump(sourceURL(s,"flow"),s.title + " · 处理流程")}</div>`).join("")],
    ["original",source.local ? "console" : "exchange","blue",source.local ? "原始记录" : "原始字段",first.raw,
      source.local ? "本机" : "合成示例",links("call"),() => originalInputs(inputs) + drill]
  ];
  return steps.map(([id,icon,color,name,short,badge,links,body])=>({id,icon,color,name,short,badge,links,body}));
}
