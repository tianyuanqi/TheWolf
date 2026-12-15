"use strict";

const home = $("#home");
const detail = $("#detail");
const mainNav = $("#sections");
const visit = {home: "#" + routes.keys().next().value, source: sourceURL(sourceList[0]), metric: metricURL(metricList[0])};
let previousView = "";
let previousPart = "";
const singleColumn = matchMedia("(max-width: 790px)");

function goToExplanation() {
  const card = $("#chosen");
  card.focus({preventScroll:true});
  card.scrollIntoView({block:"start"});
}

// 窄屏上下排列时，提供往返选择项与说明的快捷操作，不额外增加浏览历史。
function bindExplanation() {
  const card = $("#chosen");
  if (!card) return;
  card.tabIndex = -1;
  const back = element("button","back-to-path","↑ 返回所选项");
  back.type = "button";
  back.addEventListener("click", () => {
    const selected = $(".workbench a[aria-current]");
    selected.focus({preventScroll:true});
    selected.scrollIntoView({block:"center"});
  });
  card.prepend(back);
}

detail.addEventListener("click", event => {
  const target = event.target.closest(".workbench nav a");
  if (target && target.hash === location.hash && singleColumn.matches) goToExplanation();
});

function showRelated(key) {
  const source = sourceList.find(s => s.feature === key || s.related.includes(key));
  const related = $("#explore");
  related.hidden = !source;
  related.replaceChildren();
  if (!source) return;
  const metrics = metricList.filter(m => m.source === source.id && m.feature === key);
  const links = metrics.map(m => `<a class="jump" href="${metricURL(m)}">追溯${m.name} →</a>`).join("");
  related.innerHTML = `<strong>${source.title}</strong>
    <a class="jump" href="${sourceURL(source)}">数据源详情 →</a>
    <a class="jump" href="${sourceURL(source,"flow")}">采集流程 →</a>${links}`;
}

// 三类页面分别记住本次选择。地址中的 id 只用来匹配清单，禁止把输入的片段直接写入 HTML。
function showSelection() {
  const address = location.hash.slice(1);
  const [section, id, tab, node] = address.split("/");
  const view = ["source","metric"].includes(section) ? section : "home";
  const changed = previousView !== view;
  const route = routes.get(address) ?? routes.values().next().value;
  const active = document.activeElement;
  const focusTarget = detail.contains(active) ? active.getAttribute("href") : "";
  home.hidden = view !== "home";
  detail.hidden = !home.hidden;
  $("#scope").hidden = home.hidden;
  $("#example-note").hidden = !home.hidden;
  let currentPart = "";
  let title = "";
  if (view === "home") {
    visit.home = "#" + route.key;
    showFeature(route);
    title = route.page.name + " · " + route.feature.name;
    const linked = metricList.find(m => m.feature === route.key);
    if (linked) visit.metric = metricURL(linked);
  } else if (view === "source") {
    const source = sourceList.find(s => s.id === id) ?? sourceList[0];
    const part = Object.hasOwn(sourceTabs,tab) ? tab : "request";
    currentPart = part;
    visit.source = location.hash;
    detail.innerHTML = sourceView(source,part,node);
    bindGapDemo();
    title = source.title + " · " + sourceTabs[part];
  } else {
    const metric = metricList.find(m => m.id === id) ?? metricList[0];
    currentPart = metric.id;
    visit.metric = location.hash;
    detail.innerHTML = metricView(metric,tab);
    title = sourceFor(metric).title + " · " + metric.name + "溯源";
  }

  for (const anchor of mainNav.children) {
    const name = anchor.dataset.view;
    if (visit[name]) anchor.setAttribute("href",visit[name]);
    if (name === view) anchor.setAttribute("aria-current","page");
    else anchor.removeAttribute("aria-current");
  }
  document.title = title + " | TheWolf 项目地图";
  if (view !== "home") bindExplanation();

  // 更换节点时保持键盘焦点，窄屏把刚选中的讲解移入视野。
  if (focusTarget) {
    const next = [...detail.querySelectorAll("a")].find(a => a.getAttribute("href") === focusTarget);
    (next || $("#detail-title")).focus({preventScroll:true});
  }
  const explicitNode = view === "source" ? node : view === "metric" && tab !== "display" && tab;
  if (singleColumn.matches && $("#chosen") && explicitNode) goToExplanation();
  else if (previousView && (changed || currentPart !== previousPart)) window.scrollTo(0,0);
  else if (!changed && view !== "home" && $("#chosen")) {
    const card = $("#chosen");
    const box = card.getBoundingClientRect();
    if (box.top > innerHeight * .6 || box.top < -30) card.scrollIntoView({block:"start"});
  }
  previousView = view;
  previousPart = currentPart;
}

showSelection();
window.addEventListener("hashchange",showSelection);
