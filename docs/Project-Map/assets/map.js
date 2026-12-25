"use strict";

const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));

/** 从同一页的功能分组派生导航、详情和可直接定位的片段地址。 */
function readFeatures() {
  const catalog = featureList;
  const routes = new Map();
  const byPage = new Map();
  for (const page of catalog) {
    const items = [];
    if (byPage.has(page.id)) throw new Error("页面标识重复 " + page.id);
    for (const [group, features] of Object.entries(page.groups)) {
      for (const feature of features) {
        const key = page.id + "/" + feature.id;
        if (routes.has(key)) throw new Error("路径重复 " + key);
        const route = {key, page, group, feature};
        routes.set(key, route);
        items.push(route);
      }
    }
    if (!items.length) throw new Error("页面没有功能 " + page.name);
    byPage.set(page.id, items);
  }
  return {catalog, routes, byPage};
}

const {catalog, routes, byPage} = readFeatures();
const lastChosen = new Map();

const pageIcons = {"price-screen": "lines", "fund-screen": "flow", "lookup-screen": "search", "table-screen": "console"};

function groupPicker({page, group}) {
  if (Object.keys(page.groups).length === 1) return "";
  const buttons = Object.keys(page.groups).map((name, i) =>
    `<button type="button" data-group="${i}" aria-pressed="${name === group}">${name}</button>`);
  return `<div class="wm-groups" role="group" aria-label="功能分组">${buttons.join("")}</div>`;
}

function directory(route, opened) {
  return catalog.map(page => {
    const current = page === route.page;
    const expanded = current && opened;
    const button = `<button type="button" data-branch="${page.id}" class="wm-sidelink" aria-label="${page.name}"
      title="${page.name} · ${page.hint}" aria-expanded="${expanded}" ${current ? "data-active" : ""}>
      ${icon(pageIcons[page.art])}${page.name}${icon("chevron")}</button>`;
    if (!expanded) return button;
    const options = page.groups[route.group].map(f =>
      selectedLink("#" + page.id + "/" + f.id, f.name, f === route.feature)).join("");
    return button + groupPicker(route) + `<div class="wm-sublist">${options}</div>`;
  }).join("");
}

function pageNodes(route) {
  return catalog.map((page, i) => `<button type="button" class="wm-box wm-page" data-page="${page.id}"
    aria-pressed="${route.page === page}" title="${page.hint}">
    ${glyph(pageIcons[page.art], palette[i % palette.length])}<span>${page.name}</span>
    <span class="wm-n">${byPage.get(page.id).length}</span></button>`).join("");
}

function leafNodes(route) {
  return groupPicker(route) + route.page.groups[route.group].map(f => {
    const chosen = f === route.feature;
    return `<button type="button" class="wm-box wm-leaf" data-leaf="${route.page.id}/${f.id}"
      ${f.name.length > 5 ? "data-wide" : ""} aria-pressed="${chosen}" ${chosen ? 'aria-haspopup="dialog"' : ""}>
      ${icon(f.icon || f.steps[0][0])}${f.name}${chosen ? icon("chevron") : ""}</button>`;
  }).join("");
}

const flowArrow = `<svg class="wm-arrow" aria-hidden="true">
  <line x1="0" y1="6" x2="100%" y2="6" stroke="currentColor" stroke-width="1.35"/>
  <svg x="100%" y="0" width="1" height="12" overflow="visible">
    <path d="M-6 1.5 -1 6 -6 10.5" stroke="currentColor" fill="none" stroke-width="1.45"
      stroke-linecap="round" stroke-linejoin="round"/>
  </svg></svg>`;

function showFeature(route) {
  const {page, group, key, feature} = route;
  lastChosen.set(page.id, key);
  $(".wm-pages").innerHTML = pageNodes(route);
  $(".wm-leaves").innerHTML = leafNodes(route);
  const names = [page.name];
  if (Object.keys(page.groups).length > 1) names.push(group);
  $(".wm-crumb").innerHTML = [...names, `<b>${feature.name}</b>`].join(icon("chevron"));
  $(".wm-stages").style.setProperty("--steps", feature.steps.length);
  $(".wm-stages").innerHTML = feature.steps.map(([kind, title, desc], i) =>
    `<li><button type="button" data-do="detail" aria-haspopup="dialog">
      ${glyph(kind, palette[i % palette.length])}<strong>${title}</strong>
      <small>${desc.split(/(?<=[，、])/).map(part => `<span>${textHTML(part)}</span>`).join("")}</small>
    </button>${i < feature.steps.length - 1 ? flowArrow : ""}</li>`).join("");
  scheduleTree();
}

function sourcesForRoute(key) {
  const metrics = metricList.filter(m => m.feature === key);
  const primary = metrics.find(m => sourceFor(m).feature === key) || metrics[0];
  const ids = new Set(metrics.map(m => m.source));
  const guide = routes.get(key)?.feature.guide;
  if (guide?.focus) {
    for (const [,source] of guide.rows || []) ids.add(source);
    for (const metric of metrics) {
      for (const ref of allMetricFields(metric)) if (ref.includes(":")) ids.add(ref.split(":")[0]);
    }
  }
  return sourceList.filter(s => ids.has(s.id) || s.feature === key || s.related.includes(key))
    .sort((a,b) => Number(b.id === primary?.source) - Number(a.id === primary?.source));
}

function sourceForRoute(key) {
  return sourcesForRoute(key)[0];
}

function relatedLinks(key) {
  return sourcesForRoute(key).map(s => {
    const matches = metricList.filter(m => m.source === s.id && m.feature === key);
    const metrics = matches.map(m=>jump(metricURL(m),"追溯" + m.name)).join("");
    return `<div class="wm-topic">${jump(sourceURL(s),s.title+" · 数据源详情")}
      ${jump(sourceURL(s,"flow"),"采集流程")}${metrics}</div>`;
  }).join("");
}

/** 地图只给出可离线查看的测试文件。这里的链接不决定命令行选测范围。 */
function testFile(name) {
  if (/^test_[a-z0-9_]+\.py$/.test(name)) return "python/tests/" + name;
  if (/^[a-z0-9_]+\.test\.[cm]js$/.test(name)) return "apps/desktop/scripts/" + name;
  throw new Error("无法识别的测试文件 " + name);
}

function acceptanceAnchor(page) {
  return {"overview":"overview", "fund-flows":"flow", "stock-query":"lookup", "data-console":"console"}[page.id];
}

function checkDetails({page, feature}) {
  const related = feature.alsoCheck.map(key => {
    const other = routes.get(key);
    const label = other.page === page ? "" : other.page.name + " · ";
    return jump("#" + key, label + other.feature.name);
  });
  const files = feature.tests.map(name =>
    `<a href="../../${testFile(name)}" target="_blank" rel="noopener">${name} ↗</a>`);
  const [component, endpoints] = localPages[page.id];
  return overviewFold("关联检查", `
    <p>本机接口 · GET /api/health · ${endpoints}</p>
    ${fileLinks(["webHealth","webApi","webModels","webContract","webTypes","webClient",component,"webTasks"])}
    <nav class="wi-links" aria-label="关联页面"><strong>一起核对</strong>${related.join("")}</nav>
    <div class="evidence"><span>本功能测试</span>${files.join("")}</div>
    <div class="wi-links">
      <a href="../Acceptance-Checklist.md#${acceptanceAnchor(page)}" target="_blank" rel="noopener">验收场景 ↗</a>
      <a href="../../README.md#验证入口" target="_blank" rel="noopener">运行方法 ↗</a>
    </div>`, "wi-checks");
}

function featureDetail({page, key, group, feature}) {
  const steps = feature.steps.map(([kind, title, desc], i) => `<li>${glyph(kind, palette[i % palette.length])}
    <div><h3>${title}</h3><p>${desc}</p></div></li>`).join("");
  const parent = Object.keys(page.groups).length > 1 ? page.name + " · " + group : page.name;
  return `<p class="wm-desc">${parent} · ${page.hint}</p>
    <ol class="wm-process">${steps}</ol>
    <details open class="wm-note"><summary>${feature.question}</summary><p>${feature.answer}</p></details>
    <nav class="wm-links" aria-label="相关资料">${relatedLinks(key)}
      <a href="../${feature.ref[1]}" target="_blank" rel="noopener">${feature.ref[0]} ↗</a>
    </nav>`;
}

function projectDocs() {
  return `<p class="wm-desc">仅使用合成示例，不读取工作库，不请求行情接口。</p>
    <nav class="wm-links" aria-label="项目文档">
      <a href="../Functional-Structure.md" target="_blank" rel="noopener">功能结构 ↗</a>
      <a href="../Architecture-V0.1.md" target="_blank" rel="noopener">系统架构 ↗</a>
      <a href="../Data-Sources-V0.1.md" target="_blank" rel="noopener">数据来源 ↗</a>
      <button type="button" data-do="sources">查找数据源 · ${sourceList.length} 组</button>
      <button type="button" data-do="metrics">查找指标 · ${metricList.length} 项</button>
      ${sourceList.map(s => `<div class="wm-topic">${jump(sourceURL(s),s.title)}${sourceRef(s)}</div>`).join("")}
    </nav>`;
}

function openDrawer(route) {
  const drawer = $(".wm-panel");
  $(".wm-paneltop span").textContent = route ? "数据流转" : "THE WOLF";
  $("#wm-panel-name").textContent = route ? route.feature.name : "离线文档";
  $(".wm-explanation").innerHTML = route ? featureDetail(route) : projectDocs();
  drawer.showModal();
  drawer.scrollTop = 0;
}

/** 以实际节点边界连线。小屏把根移到顶部，主干从左侧绕回各页面。 */
function drawTree() {
  const area = $(".wm-tree").getBoundingClientRect();
  if (!area.width) return;
  const point = el => {
    const r = el.getBoundingClientRect();
    return {x: r.left - area.left, y: r.top - area.top + r.height / 2, end: r.right - area.left,
      bottom: r.bottom - area.top, width: r.width};
  };
  const home = point($(".wm-root"));
  const current = point($('.wm-page[aria-pressed="true"]'));
  const small = $("#wolf-atlas").clientWidth <= 525;
  const lines = [], dots = [];
  function edge(from, el, turn = false) {
    const to = point(el);
    const lit = el.getAttribute("aria-pressed") === "true";
    const dx = (to.x - from.end) * .47;
    let d = `M${from.end} ${from.y} C${from.end + dx} ${from.y} ${to.x - dx} ${to.y} ${to.x} ${to.y}`;
    if (turn) {
      const x = from.x + from.width / 2, y = from.bottom;
      d = `M${x} ${y} C${x} ${y + 24} -9 ${y} -9 ${y + 25} V${to.y - 8} Q-9 ${to.y} ${to.x} ${to.y}`;
    }
    lines.push({lit, d});
    dots.push({x: to.x, y: to.y, lit});
  }
  all(".wm-page").forEach(el => edge(home, el, small));
  all(".wm-leaf").forEach(el => edge(current, el));
  dots.push({x: small ? home.x + home.width / 2 : home.end, y: small ? home.bottom : home.y, lit: true, on: true},
    {x: current.end, y: current.y, lit: true, on: true});
  $(".wm-wires").innerHTML = lines.sort((a, b) => Number(a.lit) - Number(b.lit)).map(line =>
    `<path d="${line.d}" class="${line.lit ? "wm-lit" : ""}"/>`).join("") + dots.map(pt =>
    `<circle cx="${pt.x}" cy="${pt.y}" r="${pt.lit ? 4 : 3.15}" class="${pt.on ? "wm-on" : pt.lit ? "wm-lit" : ""}"/>`).join("");
}

let pendingDraw = 0;
function scheduleTree() {
  cancelAnimationFrame(pendingDraw);
  pendingDraw = requestAnimationFrame(drawTree);
}

/** 离线查找只筛选本页文字，输入不会成为 HTML 或外部地址。 */
function openCatalog(metrics) {
  const drawer = $(".wm-panel");
  const title = metrics ? "查找指标" : "查找来源";
  const entries = metrics ? metricList : sourceList;
  const groups = catalog.map(page => {
    const list = entries.filter(e => routes.get(e.feature).page === page).map(e => {
      const s = metrics ? sourceFor(e) : e;
      const {feature} = routes.get(e.feature);
      const label = metrics ? e.name : s.title;
      const note = metrics ? s.title : s.exchange;
      const inputs = metrics ? traceInputs(s,{inputs:allMetricFields(e)}) : s.fields.map(field => ({field,origin:s}));
      const calls = metrics ? new Set(inputs.map(input => input.call)) : s.calls || [];
      const terms = [page.name,feature.name,s.title,s.code,s.exchange,...Object.values(s.refs),
        e.name,e.selector,e.operation,e.api,
        ...inputs.flatMap(({field,origin,store}) => [field.raw,field.name,field.id,field.target,
          origin.title,origin.endpoint,store?.table || origin.stores?.find(t => t.id === field.store)?.table]),
        ...Array.from(calls).flatMap(call => [call?.name,call?.request])].filter(Boolean).join(" ");
      return `<a href="${metrics ? metricURL(e) : sourceURL(e)}" data-terms="${textHTML(terms.toLowerCase())}">
        <strong>${label}</strong><small>${feature.name} · ${note}</small>${icon("right")}</a>`;
    }).join("");
    return `<section><h3>${page.name}</h3>${list}</section>`;
  }).join("");
  $(".wm-paneltop span").textContent = "THE WOLF";
  $("#wm-panel-name").textContent = title;
  $(".wm-explanation").innerHTML = `<div class="wm-finder"><label>${icon("search")}
    <input type="search" aria-label="${title}" placeholder="输入功能、名称、接口、字段或表名" autocomplete="off">
    <output aria-live="polite"></output></label>
    <nav aria-label="${title}结果">${groups}</nav><p hidden>没有匹配项，试试更短的关键词。</p></div>`;
  const input = $(".wm-finder input");
  const filter = () => {
    const words = input.value.trim().toLowerCase().split(/\s+/);
    let count = 0;
    for (const a of all(".wm-finder [data-terms]")) {
      a.hidden = !words.every(word => a.dataset.terms.includes(word));
      if (!a.hidden) count++;
    }
    all(".wm-finder section").forEach(group => group.hidden = !group.querySelector("a:not([hidden])"));
    $(".wm-finder output").textContent = count + " 项";
    $(".wm-finder p").hidden = count !== 0;
    drawer.scrollTop = 0;
  };
  if (!drawer.open) drawer.showModal();
  input.addEventListener("input",filter);
  filter();
  input.focus();
}
