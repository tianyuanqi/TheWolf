"use strict";

const sourceTabs = {request: "接口与示例", flow: "采集流程", fields: "字段与校验", storage: "本地存储"};
const tabIcons = {request: "terminal", flow: "trace", fields: "list", storage: "db"};

/** 页签保留各自选中的节点。可直接通过原有的 #source/来源/页签/节点 打开。 */
function sourceView(source, part, item, cross, selected = {}, origin = null) {
  const tabs = Object.entries(sourceTabs).map(([id, title]) =>
    selectedLink(sourceURL(source, id, selected[id]), icon(tabIcons[id]) + title, id === part, "wx-tab")).join("");
  const draw = {request: requestExample, flow: acquisitionFlow, fields: fieldMapping, storage: storageGuide};
  const first = metricList.find(m => m.source === source.id);
  return detailHeader(source, null, cross || metricURL(first), origin) +
    `<nav class="wx-tabs" aria-label="数据源详情">${tabs}</nav>` +
    (source.calls ? guideRenderers : draw)[part](source, item);
}

/** 合成样例保留原始数字文本，避免 JSON 往返丢失尾数。高亮只改变标记。 */
function responseText(source, highlight = false) {
  const size = source.rows.length;
  const rows = source.rows.map((row, i) => {
    const cells = row.map((value, j) => {
      if (highlight && source.fields[j].id === "date") return `<span class="wx-raw">${value}</span>`;
      if (highlight && i === size - 1 && source.fields[j].id === "close") return `<mark>${value}</mark>`;
      return value;
    });
    return "    [" + cells.slice(0, 4).join(", ") + ",\n     " + cells.slice(4).join(", ") + "]";
  }).join(",\n");
  const raw = `{
  "code": "${source.code}",
  "total": ${size}, "begin": 0, "end": ${size},
  "kline": [
${rows}
  ]
}`;
  return highlight ? raw.replace(/"(\w+)"(?=:)/g, '<span class="wx-key">"$1"</span>') : raw;
}

function rateExample(source) {
  const {exampleRetryAfter, waits} = source.request;
  return `<pre class="wx-pre">HTTP 429 Too Many Requests\nRetry-After: ${exampleRetryAfter}</pre>
    <p>合成示例中，第一次重试等 ${Math.max(waits[0], exampleRetryAfter)} 秒。缺少有效等待值时不自动重发。</p>`;
}

function requestExample(source) {
  const request = new URL(requestURL(source));
  const params = request.searchParams;
  const readable = source.method + " " + request.pathname + [...params].map(([key, value], i) =>
    `<span class="wx-query-line">${i ? "&amp;" : "?"}<b>${key}</b>=${textHTML(value).replaceAll(",", ",<wbr>")}</span>`
  ).join("");
  const headers = Object.entries(source.headers).map(([k, v]) => k + ": " + v).join("\n");
  const parameters = [
    ["路径代码", `<code>${source.code}</code> 保留前导零，按上交所指数身份匹配。`],
    ["begin", `<code>${params.get("begin")}</code> · 缺段起始交易日`],
    ["end", `<code>${params.get("end")}</code> · 缺段最后一个交易日`],
    ["period", `<code>${params.get("period")}</code> · 日线`],
    ["select", `<code>${params.get("select").split(",").join(", ")}</code>`]
  ];
  const complete = `<pre class="wx-pre">${source.method} ${textHTML(request.href)}</pre>
    <pre class="wx-pre">${textHTML(headers)}</pre><p>${source.policy[2][1]}</p>`;
  return `<div class="wx-doc">
    ${endpoint(source)}
    <div class="wx-pair">
      <article class="wx-card">
        ${heading("send", "blue", "请求示例", tag(source.rows.length + " 个交易日"))}
        <pre class="wx-pre wx-json">${readable}</pre>
        <p>${source.policy[0][1]}</p>
        ${section("请求参数", information(parameters))}
        ${fold("完整请求地址与请求头", complete)}
        <div class="wx-foot">${jump(sourceURL(source,"flow","cache"), "试算请求次数")}</div>
        ${references(source, ["endpoint","transfer"])}
      </article>
      <article class="wx-card">
        ${heading("terminal", "teal", "返回示例", sampleTag)}
        <pre class="wx-pre wx-json">${responseText(source, true)}</pre>
        <p class="wx-muted">请求里的 begin、end 是日期。响应里的这两个数表示行区间，差值等于返回行数。每行按 select 的七列排列。</p>
        <div class="wx-foot">${jump(sourceURL(source,"fields","close"), "逐列核对字段")}
          ${jump(sourceURL(source,"flow","retry"), "查看失败处理")}</div>
        ${fold("如果接口返回 429 会怎样？", rateExample(source))}
        ${references(source, ["candles","parse"])}
      </article>
    </div>
    <div class="wx-foot">行情总览 · 手动更新按连续缺口取数。同一行提供价格（${source.refs.price}）和成交量额（${source.refs.metric}）。</div>
    <div class="wx-foot"><strong>从示例数字反查</strong>${metricLinks(source)}</div>
  </div>`;
}

function fieldMapping(source, item) {
  const selected = source.fields.find(f => f.id === item) ?? dataColumn(source, "close").field;
  const {i} = dataColumn(source, selected.id);
  const sample = source.rows.at(-1);
  const last = source.rows.length - 1;
  const locator = `kline[${last}][${i}]`;
  const date = displayDate(sample[0]);
  const rows = source.fields.map((field, index) => {
    const label = `<span><strong>${field.name}</strong><code>[${index}] ${field.id}</code></span>
      <span>${sample[index]} <small>${field.unit}</small></span>${icon("chevron")}`;
    return selectedLink(sourceURL(source, "fields", field.id), label, field === selected, "wx-frow");
  }).join("");
  const table = `<nav class="wx-data" aria-label="响应字段">
    <div class="wx-tablehead"><span>字段与位置</span><span>原始值 · ${date}</span></div>${rows}</nav>`;
  const code = selected.metric ? ["quantity","normalize","metricRow"] : ["candles","validate","priceRow"];
  const mapping = selected.target + (selected.metric ? "\nmetric = " + selected.metric : "");
  const storage = `<pre class="wx-pre">${mapping}</pre>
    <div class="wx-foot">${jump(sourceURL(source,"storage",selected.metric ? "metric" : "price"),"查看存储关系")}
      ${metricLinks(source, selected.id)}</div>`;
  const overview = information(source.fields.map(f => [f.name,
    `<code>${f.target}${f.metric ? " · metric = " + f.metric : ""}</code>`]));
  const checks = information(source.checks) + references(source, ["parse","official","bound"]);
  const panel = `${heading("list","blue",selected.name + " · " + selected.id, sampleTag)}
    <div class="wx-fieldval"><b>${i ? sample[i] : date} <small>${i ? selected.unit : ""}</small></b><code>${locator}</code></div>
    ${section("字段校验", `<p>${selected.rule}</p>`)}
    ${section("单位与精度", `<p>${selected.convert}</p>`)}
    ${section("本地存储", storage)}
    ${fold("整份响应的校验规则", checks)}
    ${fold("七列字段与 SQLite 表的对应关系", overview)}
    ${references(source, code)}`;
  return splitView(table, panel);
}

const missingBySource = new Map();

/** 只对合成样本的交易日求连续缺口。相邻两个交易日可以跨周末。 */
function gapRanges(gaps) {
  const ranges = [];
  gaps.forEach((missing, i) => {
    if (!missing) return;
    if (gaps[i - 1]) ranges.at(-1)[1] = i;
    else ranges.push([i, i]);
  });
  return ranges;
}

function dayLabel(raw) {
  return raw.slice(4, 6) + "/" + raw.slice(6);
}

function gapExample(source) {
  const {rows} = source;
  if (!missingBySource.has(source.id)) missingBySource.set(source.id, rows.map((_, i) => i !== Math.floor(rows.length / 2)));
  const gaps = missingBySource.get(source.id);
  const days = rows.map(([day], i) => `<button type="button" class="wx-day" data-day="${i}"
    aria-label="${displayDate(day)} 缺失" aria-pressed="${gaps[i]}">${dayLabel(day)}<small></small></button>`);
  return section("", `<div class="gap-demo">
    <div class="wx-row"><h3>请求次数试算 ${sampleTag}</h3><output class="wx-result" aria-live="polite"></output></div>
    <div class="wx-days" style="--days:${rows.length}" role="group" aria-label="点按日期切换是否缺失">${days.join("")}</div>
    <div class="wx-day-actions"><p class="wx-muted">点选日期切换状态。假设无可复用原件，不计重试。</p>
      <button type="button" class="wx-link" data-all="true">全部缺失</button>
      <button type="button" class="wx-link" data-all="false">全部已存</button>
    </div>
  </div>`);
}

function bindGapDemo(source) {
  const demo = $(".gap-demo");
  if (!demo) return;
  const gaps = missingBySource.get(source.id);
  const picks = all(".gap-demo [data-day]");
  function count() {
    picks.forEach((button, i) => {
      button.setAttribute("aria-pressed", gaps[i]);
      button.querySelector("small").textContent = gaps[i] ? "缺失" : "已存";
    });
    const ranges = gapRanges(gaps);
    const braces = ranges.map(([a, b], i) => {
      const dates = a === b ? [a] : [a, b];
      const span = dates.map(pos => displayDate(source.rows[pos][0])).join(" 至 ");
      return `<div class="wx-bracket" style="grid-row:2;grid-column:${a+1} / ${b+2}" title="${span}">
        <svg viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true">
          <path d="M1 0V1Q1 7 6 7H45Q50 7 50 14Q50 7 55 7H94Q99 7 99 1V0"
            vector-effect="non-scaling-stroke" fill="none" stroke="currentColor" stroke-width="1.15"/>
        </svg>请求 ${i+1}</div>`;
    });
    demo.querySelector("output").innerHTML = `共 <b>${ranges.length}</b> 次`;
    all(".wx-bracket").forEach(el => el.remove());
    demo.querySelector(".wx-days").insertAdjacentHTML("beforeend", braces.join(""));
    demo.closest(".wx-side").querySelector(".wx-ranges").innerHTML = ranges.map(([a, b], i) =>
      `<p>请求 ${i+1} · ${displayDate(source.rows[a][0])}${a === b ? "" : " 至 " + displayDate(source.rows[b][0])}</p>`
    ).join("") || "<p>全部已存，这段价格无需请求。</p>";
  }
  demo.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.all) gaps.fill(button.dataset.all === "true");
    else gaps[button.dataset.day] = !gaps[button.dataset.day];
    count();
  });
  count();
}

function sideway(active) {
  return `<svg class="wx-fork${active ? " wx-active" : ""}" aria-hidden="true" stroke="currentColor" stroke-width="1.4" fill="none">
    <line x1="0" y1="7.5" x2="100%" y2="7.5" stroke-dasharray="3 3"/>
    <circle cx="0" cy="7.5" r="2.8" fill="var(--wm-card)"/>
    <svg x="100%" y="0" width="1" height="15" overflow="visible">
      <path d="M-8 3.5 -3 7.5 -8 11.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg></svg>`;
}

/** 主流程向下，复用、等待和异常处理保持在对应步骤的右侧。 */
function flowMap(source, active) {
  const diagram = source.flow.map((step, i) => {
    const alt = step.branch;
    const selected = step === active;
    const node = selectedLink(sourceURL(source, "flow", step.id),
      icon(step.icon) + step.name + (selected ? icon("chevron") : ""),
      selected, "wx-node", ` title="${step.hint}"`);
    const branch = alt ? sideway(active === alt) + selectedLink(sourceURL(source, "flow", alt.id),
      icon(alt.icon) + alt.name, active === alt, "wx-branch",
      ` title="${alt.hint}" style="--wx-branch:var(--wm-${alt.tone})"`) : "";
    return (i ? vertical(selected) : "") + `<div class="wx-flowrow">${node}${branch}</div>`;
  }).join("");
  return `<nav class="wx-flowlist" aria-label="采集步骤与分支">${diagram}</nav>`;
}

function flowSummary(source, active) {
  const request = source.request;
  const strategy = information([
    ["请求间隔", request.pace],
    ["超时时间", `连接 ${request.connect} 秒，读取 ${request.read} 秒，单次最多 ${request.total} 秒`],
    ["接收上限", `本地最多接收 ${request.rows.toLocaleString("en-US")} 行，正文最多 ${request.body}`],
    ["临时故障", `原请求最多重试 ${request.waits.length} 次`]
  ]);
  return `<p>${request.unit}</p>${endpoint(source)}${gapExample(source)}
    ${section("请求策略", strategy)}
    <div class="wx-foot">${jump(sourceURL(source,"flow","retry"),"查看重试与限流规则")}</div>
    ${fold(active.title, `<p>${active.body}</p>`)}`;
}

function retryGuide(source, active) {
  const waits = source.request.waits.map(n => `<b>${n} 秒</b>`).join(icon("right"));
  const [transfer, retry, limited] = active.policyRows.map(i => source.policy[i]);
  return section("短重试等待时间", `<div class="wx-waits">${waits}</div><p>${retry[1]}</p>`) +
    section(limited[0], `<p>${limited[1]}</p>`) +
    `<div class="wx-pad"><h3>HTTP 429 · 合成示例</h3>${rateExample(source)}</div>` +
    fold(transfer[0], `<p>${transfer[1]}</p>`);
}

function flowDetail(source, active) {
  const flow = (id, text) => jump(sourceURL(source,"flow",id), text);
  const field = (id, text) => jump(sourceURL(source,"fields",id), text);
  const foot = links => `<div class="wx-foot">${links}</div>`;
  const metric = metricList.find(m => m.source === source.id && m.field === "amount");
  const extra = {
    window: () => section("回溯范围", `<p>${source.policy[0][1]}</p>`) + foot(flow("cache","核对本地缺口")),
    cache: () => gapExample(source) + section("取数范围", `<p>${source.policy[0][1]}</p>`) + foot(flow("reuse","何时无需联网")),
    reuse: () => foot(flow("cache","试算请求次数")),
    retry: () => retryGuide(source, active) + foot(flow("request","返回请求步骤")),
    dates: () => section("交易日校验", `<p>${dataColumn(source,"date").field.rule}</p>`) +
      section(source.policy[7][0], `<p>${source.policy[7][1]}</p>`) + foot(field("date","核对交易日字段")),
    late: () => section("复查时间", information(active.policyRows.map(i => source.policy[i]))) +
      foot(flow("dates","返回交易日检查")),
    price: () => source.checks.slice(2).map(([title, text]) => section(title, `<p>${text}</p>`)).join("") +
      foot(field("close","核对价格字段")),
    reject: () => foot(jump(sourceURL(source,"fields"), "查看字段与校验") + flow("retry","哪些情况可以重试")),
    save: () => section("保存位置", information([
      ["价格表", "<code>price_row</code>"], ["版本关联", "<code>price_projection.row_id</code>"],
      ["原始四价", "<code>source_price_value</code>"]
    ])) + foot(jump(sourceURL(source,"storage"),"查看本地存储")),
    activity: () => section("量额转换", information(source.fields.filter(f => f.metric)
      .map(f => [f.name, f.convert + `<br><code>${f.target} · metric = ${f.metric}</code>`]))) +
      foot(field("amount","核对量额字段")),
    partial: () => metric ? section("缺失时的显示", `<p>${metric.missing}</p>`) + foot(metricLinks(source,metric.field)) : "",
    read: () => foot(metricLinks(source))
  };
  if (active.id === "request") return flowSummary(source, active);
  return `<p>${active.body}</p>${extra[active.id]?.() || ""}`;
}

function acquisitionFlow(source, item) {
  const nodes = source.flow.flatMap(step => step.branch ? [step, step.branch] : [step]);
  const active = nodes.find(n => n.id === item) ?? nodes.find(n => n.id === "request") ?? nodes[0];
  const action = active.id === "request" ? jump(sourceURL(source),"接口示例")
    : tag(source.flow.includes(active) ? "主流程" : "处理规则");
  const title = heading(active.icon, active.tone || "blue", active.name, action);
  const ranges = ["cache","request"].includes(active.id) ? fold("本次试算的请求区间",
    '<div class="wx-ranges"></div><p>周末不算交易日。周五与下周一都缺失时，合在一次请求中。</p>') : "";
  const policy = fold("请求间隔、限制与失败处理",
    `<p>下表适用于行情总览手动更新的指数价格请求，其他数据源可能使用不同规则。</p>
      ${information(source.policy)}${references(source, ["years","reserve","fetch","retry","wait"])}`);
  const note = active.id === "request" ? "" : `<p class="wx-muted">${active.title}</p>`;
  const panel = title + note + flowDetail(source, active) + ranges + policy + references(source, active.links);
  return splitView(flowMap(source, active), panel);
}

function storageGuide(source, item) {
  const lanes = [
    ["指数四价", "price", "price_row", "opening · high · low · closing",
     "按 instrument_id、trade_date 和行版本保存。价格发布通过 price_projection.row_id 找到具体记录。原四价另有 source_price_value，按 source_price_binding 关联原件和行号。",
     ["snapshots","priceRow","indexStore"]],
    ["成交量与成交额", "metric", "daily_metric", "metric = volume / amount · value",
     "每个交易日分存两项。量额日文档引用各自的 metric_projection，按 row_id 找值。用 publication_binding 绑定价格版本。不要从指数的 price_row 取量额。",
     ["bound","metricRow","activityStore"]]
  ];
  const selected = lanes.find(lane => lane[1] === item) || lanes[0];
  const [title, key, table, cols, note, links] = selected;
  const price = key === "price";
  const field = dataColumn(source, price ? "close" : "amount").field;
  const fork = `<svg class="wx-split" viewBox="0 0 100 42" preserveAspectRatio="none" aria-hidden="true">
    <path d="M50 0 C50 25 24 16 24 42 M50 0 C50 25 76 16 76 42"
      vector-effect="non-scaling-stroke" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>`;
  const choices = lanes.map(([, category, name]) => {
    const isPrice = category === "price";
    const label = isPrice ? glyph("candle","blue") + "指数四价" : glyph("bars","teal") + "成交量额";
    return selectedLink(sourceURL(source, "storage", category), label + `<code>${name}</code>`, category === key);
  });
  const plot = `<nav class="wx-rel" aria-label="存储关系">
    <div>选定发布版本<code>publication</code></div>${fork}
    <div>${choices.join("")}</div>${fork.replace("wx-split","wx-split flip")}
    <div>行级来源<code>row_provenance</code></div>${vertical()}
    <div>获取记录<code>source_observation</code></div>${vertical()}
    <div>原件标识<code>original_object</code></div>
  </nav>`;
  const facts = information([
    ["标的", `<code>${source.instrument}</code>`],
    ["交易日", displayDate(source.rows.at(-1)[0]) + " " + sampleTag],
    ["示例列", `<code>${field.target}</code>`],
    ["版本", `<code>${price ? "snapshot_id" : "activity_id"}</code>`]
  ]);
  const lookup = `<p>同一指数同一天可能有多个版本。先固定页面所用版本与获取记录，再核对事实行。</p>
    ${information([
        ["选定版本", "按 snapshot_id 或 activity_id 选择 publication。读取当前版本可用 current_row，读取历史版本沿 publication_row 和基准版本链解析。"],
        ["找到数值", "核对 instrument_id、trade_date、row_kind。价格取 price_projection，量额通过当日文档找到对应指标的 metric_projection。两者分别指向具体的事实行。"],
        ["关联获取记录", "用 row_provenance 的 kind 和 row_id 关联事实行，用 observation_id 找 source_observation。结合所选版本的获取记录和 object_id 核实来源，不取任意一条同值记录。"],
        ["对回原始响应", "按获取记录的元数据核对请求地址、来源和获取时间。用 original_object 标识库外原件池中的内容，再按 locator 找到 kline 行。可回看范围取决于实际保留的原件。"]
      ])}
    ${references(source, ["schema","select","obs","provenance"])}`;
  const docs = `<a href="../Architecture-V0.1.md#data-relationships" target="_blank" rel="noopener">存储映射 ↗</a>
        <a href="../Data-Model-V0.1.md#index-data" target="_blank" rel="noopener">指数数据目录 ↗</a>`;
  const panel = `${heading("db","violet",title,tag(source.refs[key]))}
    <pre class="wx-pre">${table}\n${cols}</pre>
    <p>${note}</p>
    ${section("定位事实行", facts)}
    ${section("回到原件", '<p class="wx-muted">用事实行的类型和行号找到来源关系，再用 observation_id 关联获取记录。核对版本与 object_id 后，按 locator 找回 kline 中的原始行。</p>')}
    <div class="wx-foot">${jump(sourceURL(source,"fields",field.id),"查看七列映射")}${metricLinks(source,field.id)}</div>
    ${fold("从版本找到原件", lookup)}
    ${references(source, links, docs)}`;
  return splitView(plot, panel);
}
