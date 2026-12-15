"use strict";

const sourceTabs = {request: "接口与示例", flow: "采集流程", fields: "字段与校验", storage: "本地存储"};

function sourceView(source, part, item) {
  const tabs = Object.entries(sourceTabs).map(([id, title]) =>
    selectedLink(sourceURL(source, id), title, id === part)).join("");
  const draw = {request: requestExample, flow: acquisitionFlow, fields: fieldMapping, storage: storageGuide};
  return detailHeader(source, source.feature, source.title, "行情总览 · 手动更新") +
    `<nav class="tabs" aria-label="数据源详情">${tabs}</nav>${draw[part](source, item)}`;
}

function responseText(source) {
  const rows = source.rows.map(row => "    [" + row.slice(0,5).join(", ") +
    ",\n     " + row.slice(5).join(", ") + "]").join(",\n");
  const size = source.rows.length;
  return `{
  "code": "${source.code}",
  "total": ${size}, "begin": 0, "end": ${size},
  "kline": [
${rows}
  ]
}`;
}

function requestExample(source) {
  const base = source.endpoint + source.code;
  const request = requestURL(source);
  const params = new URL(request).searchParams;
  const parameters = [
    ["路径代码", `<code>${source.code}</code> 保留前导零，按上交所指数身份匹配。`],
    ["begin", `<code>${params.get("begin")}</code> 缺段起始交易日`],
    ["end", `<code>${params.get("end")}</code> 缺段最后一个交易日`],
    ["period", `<code>day</code> 日线`],
    ["select", `<code>${params.get("select")}</code>`]
  ];
  return `<article class="sheet padded endpoint">
      ${figure("exchange")}
      <div><div class="endpoint-url"><span class="method">${source.method}</span><code>${base}</code></div>
      <p>按连续缺口取数。同一行提供价格（${source.refs.price}）和成交量额（${source.refs.metric}）。</p></div>
      <a class="jump" href="${sourceURL(source,"flow","cache")}">怎样决定请求次数 →</a>
    </article>
    <div class="pair">
      <article class="sheet padded">
        <h3>请求示例<span class="tag">${source.rows.length} 个交易日</span></h3>
        <pre class="code-block">${source.method} ${textHTML(request)}</pre>
        ${information(parameters)}
        <details><summary>请求头与连接设置</summary>
          <pre class="code-block">${textHTML(Object.entries(source.headers).map(([k,v]) => k + ": " + v).join("\n"))}</pre>
          <p>${source.policy[2][1]}</p>
        </details>
        ${fileLinks(["endpoint","transfer"])}
      </article>
      <article class="sheet padded">
        <h3>返回示例<span class="tag synthetic">合成数据</span></h3>
        <pre class="code-block response">${textHTML(responseText(source))}</pre>
        <p>请求里的 begin、end 是日期。响应里的这两个数表示行区间，差值等于返回行数。每行按 select 的七列排列。</p>
        <div class="inline-actions"><a class="jump" href="${sourceURL(source,"fields","close")}">逐列核对字段 →</a></div>
        <details><summary>如果接口返回 429 会怎样？</summary>
          <pre class="code-block">HTTP 429 Too Many Requests\nRetry-After: 8</pre>
          <p>合成示例中，第一次重试等 8 秒。缺少有效等待值时不自动重发。</p>
          <a class="jump" href="${sourceURL(source,"flow","retry")}">查看异常分支 →</a>
        </details>
        ${fileLinks(["candles","parse"])}
      </article>
    </div>
    <div class="sheet related"><strong>从示例数字反查</strong>${metricLinks(source)}</div>`;
}

function fieldMapping(source, item) {
  const selected = source.fields.find(f => f.id === item) ?? source.fields.find(f => f.id === "close");
  const {i, values} = dataColumn(source, selected.id);
  const sample = source.rows.at(-1);
  const locator = `kline[${source.rows.length - 1}][${i}]`;
  const rows = source.fields.map((field, index) => {
    const label = `<code>[${index}] ${field.id}</code><strong>${field.name}</strong>`;
    const metric = field.metric ? `<small>metric = ${field.metric}</small>` : "";
    return selectedLink(sourceURL(source, "fields", field.id),
      `<span>${label}</span><span>${sample[index]} <small>${field.unit}</small></span>
       <span><code>${field.target}</code>${metric}</span>`, field === selected, "field-row");
  }).join("");
  const code = selected.metric ? ["quantity","normalize","metricRow"] : ["candles","validate","priceRow"];
  return `<div class="workbench">
    <div class="sheet padded">
      <h3>响应字段 → 数据库<span class="tag synthetic">合成示例</span></h3>
      <p>以最后一个交易日 ${displayDate(sample[0])} 为例。点选一行查看校验和换算。</p>
      <nav class="field-grid" aria-label="响应字段">
        <div class="field-row field-head"><span>位置与字段</span><span>原值与单位</span><span>SQLite 表与列</span></div>
        ${rows}
      </nav>
    </div>
    <article class="sheet padded selection-card" id="chosen">
      <div class="eyebrow">${locator}</div>
      <h3>${selected.name} <span class="tag">${selected.id}</span></h3>
      <p class="reading">${values.at(-1)} <small>${selected.unit}</small></p>
      ${information([["校验",selected.rule],["换算",selected.convert],["存储",`<code>${selected.target}</code>` +
        (selected.metric ? `<br>metric = ${selected.metric}` : "")]])}
      <div class="inline-actions">${metricLinks(source,selected.id)}
        <a class="jump" href="${sourceURL(source,"storage")}">查看存储关系 →</a>
      </div>
      ${fileLinks(code)}
    </article>
  </div>
  <article class="sheet padded below"><h3>整份响应还要通过哪些检查？</h3>${information(source.checks)}
    ${fileLinks(["parse","official","bound"])}</article>`;
}

// 连线跟随每一行的网格。正常路径向下，条件分支向右。
function connector(direction) {
  const vertical = direction === "down";
  return `<svg aria-hidden="true" class="connector ${direction}" viewBox="0 0 24 24" preserveAspectRatio="none">
    <path vector-effect="non-scaling-stroke" d="${vertical ? "M12 0V21 M8 16L12 21L16 16" : "M0 12H22 M17 8L22 12L17 16"}"/>
  </svg>`;
}

function flowNode(source, node, active, order) {
  const number = order ? `<span class="node-no">${String(order).padStart(2,"0")}</span>` : "";
  return selectedLink(sourceURL(source,"flow",node.id),
    `${number}<span><strong>${node.name}</strong><small>${node.hint}</small></span>`,
    active === node, order ? "node" : "node branch");
}

function acquisitionFlow(source, item) {
  const nodes = source.flow.flatMap(step => step.branch ? [step,step.branch] : [step]);
  const active = nodes.find(node => node.id === item) ?? nodes.find(node => node.id === "cache");
  const diagram = source.flow.map((step, i) => {
    const side = step.branch ? connector("right") + flowNode(source,step.branch,active) : "";
    return `<div class="flow-row">${flowNode(source,step,active,i+1)}${side}</div>`;
  }).join(`<div class="vertical-edge">${connector("down")}</div>`);
  const sub = active.policyRows ? information(active.policyRows.map(i => source.policy[i])) : "";
  const extra = {
    cache: gapExample(source), request: `<a class="jump" href="${sourceURL(source)}">查看请求示例 →</a>`,
    dates: `<a class="jump" href="${sourceURL(source,"fields","date")}">核对交易日 →</a>`,
    price: `<a class="jump" href="${sourceURL(source,"fields","close")}">核对价格字段 →</a>`,
    activity: `<a class="jump" href="${sourceURL(source,"fields","amount")}">核对量额字段 →</a>`,
    save: `<a class="jump" href="${sourceURL(source,"storage")}">查看存储位置 →</a>`,
    read: `<div class="inline-actions">${metricLinks(source)}</div>`
  };
  return `<div class="workbench acquisition">
    <div class="sheet padded">
      <h3>采集流程图</h3>
      <p>向下看正常步骤，向右看其他结果。点选节点可查处理规则。</p>
      <nav class="pipeline" aria-label="采集步骤与分支">${diagram}</nav>
    </div>
    <article class="sheet padded selection-card" id="chosen">
      <div class="eyebrow">${active.name}</div>
      <h3>${active.title}</h3><p>${active.body}</p>
      ${sub}${extra[active.id] || ""}
      ${fileLinks(active.links)}
    </article>
  </div>
  <article class="sheet padded below"><h3>请求间隔、限制与失败处理</h3>
    <p>下表适用于行情总览手动更新的指数价格请求，其他数据源可能使用不同规则。</p>
    ${information(source.policy)}
    ${fileLinks(["years","reserve","fetch","retry","wait"])}
  </article>`;
}

function gapExample(source) {
  const days = source.rows.map(([day], i) =>
    `<button type="button" aria-pressed="${i !== 2}" data-day="${day}" aria-label="${displayDate(day)} 缺失">
       ${displayDate(day).slice(5)}<small></small></button>`).join("");
  return `<div class="gap-demo">
    <h4>试算请求次数<span class="tag synthetic">合成示例</span></h4>
    <p>点日期切换「已存」和「缺失」。假设没有其他可复用原件，忽略重试。</p>
    <div class="day-picks">${days}</div>
    <div class="day-actions"><button type="button" data-all="true">全部缺失</button>
      <button type="button" data-all="false">全部已存</button></div>
    <output aria-live="polite"></output>
    <p>周末不算交易日。周五与下周一都缺失时，合在一次请求中。</p>
  </div>`;
}

// 仅在示例中的五个交易日上合并连续区间，不接触工作库或远端接口。
function bindGapDemo() {
  const demo = $(".gap-demo");
  if (!demo) return;
  const picks = [...demo.querySelectorAll("[data-day]")];
  function count() {
    const spans = [];
    let lastMissing = false;
    for (const button of picks) {
      const missing = button.getAttribute("aria-pressed") === "true";
      const day = displayDate(button.dataset.day);
      button.querySelector("small").textContent = missing ? "缺失" : "已存";
      if (missing && !lastMissing) spans.push([day]);
      else if (missing) spans.at(-1)[1] = day;
      lastMissing = missing;
    }
    demo.querySelector("output").innerHTML = `<strong>预计 ${spans.length} 次请求</strong>` +
      spans.map(span => `<code>${span.join(" 至 ")}</code>`).join("");
  }
  demo.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.all) picks.forEach(b => b.setAttribute("aria-pressed", button.dataset.all));
    else button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
    count();
  });
  count();
}

function storageGuide(source) {
  const lanes = [
    ["四价", "price", "price_row", "opening · high · low · closing",
     "按 instrument_id、trade_date 和行版本保存。价格发布通过 price_projection.row_id 找到具体记录。原四价另有 source_price_value，按 source_price_binding 关联原件和行号。",
     ["snapshots","priceRow","indexStore"]],
    ["成交量与成交额", "metric", "daily_metric", "metric = volume / amount · value",
     "每个交易日分存两项。量额日文档引用各自的 metric_projection，按 row_id 找值。用 publication_binding 绑定价格版本。不要从指数的 price_row 取量额。",
     ["bound","metricRow","activityStore"]]
  ];
  const panels = lanes.map(([title,key,table,cols,note,links]) => `<article class="sheet padded">
    <h3>${title}<span class="tag">${source.refs[key]}</span></h3>
    <div class="storage-table">${figure("db")}<div><code>${table}</code><small>${cols}</small></div></div>
    <p>${note}</p>
    <div class="inline-actions">${metricLinks(source,key === "price" ? "close" : "amount")}</div>
    ${fileLinks(links)}</article>`).join("");
  return `<div class="pair">${panels}</div>
    <article class="sheet padded below">
      <h3>从版本找到原件</h3>
      <p>同一指数同一天可能有多个版本。先固定页面所用版本与获取记录，再核对事实行。</p>
      ${information([
        ["选定版本", "按 snapshot_id 或 activity_id 选择 publication。读取当前版本可用 current_row，读取历史版本沿 publication_row 和基准版本链解析。"],
        ["找到数值", "核对 instrument_id、trade_date、row_kind。价格取 price_projection，量额通过当日文档找到对应指标的 metric_projection。两者分别指向具体的事实行。"],
        ["关联获取记录", "用 row_provenance 的 kind 和 row_id 关联事实行，用 observation_id 找 source_observation。结合所选版本的获取记录和 object_id 核实来源，不取任意一条同值记录。"],
        ["对回原始响应", "按获取记录的元数据核对请求地址、来源和获取时间。用 original_object 标识库外原件池中的内容，再按 locator 找到 kline 行。可回看范围取决于实际保留的原件。"]
      ])}
      <div class="inline-actions">
        <a class="jump" href="${sourceURL(source,"fields")}">查看七列映射 →</a>
        <a class="jump" href="../Architecture-V0.1.md#data-relationships" target="_blank" rel="noopener">存储映射 ↗</a>
        <a class="jump" href="../Data-Model-V0.1.md#index-data" target="_blank" rel="noopener">指数数据目录 ↗</a>
      </div>
      ${fileLinks(["schema","select","obs","provenance"])}
    </article>`;
}
