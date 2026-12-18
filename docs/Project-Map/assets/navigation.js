"use strict";

const frame = $(".wm-frame");
const spread = $(".wx-area");
const drawer = $(".wm-panel");
const tree = $(".wm-tree");
const narrow = matchMedia("(max-width: 707px)");
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const firstRoute = routes.values().next().value;
const visit = {
  home: "#" + firstRoute.key,
  source: sourceURL(sourceList[0], "flow"),
  metric: metricURL(metricList[0])
};
const selectedTabs = new Map();
let current, zoom = 100, opened = true;

function useTheme(dark) {
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
  all(".wm-theme").forEach(button => {
    button.innerHTML = icon(dark ? "sun" : "moon");
    button.setAttribute("aria-label", dark ? "切换浅色模式" : "切换深色模式");
  });
}

function setZoom(value) {
  if ($(".wm-canvas").hidden) return;
  const maximum = $(".wm-field").clientWidth < 555 ? 105 : 115;
  zoom = Math.min(maximum, Math.max(90, value));
  tree.style.setProperty("--wm-scale", $("#wolf-atlas").clientWidth <= 525 ? 1 : zoom / 100);
  $(".wm-percentage").textContent = zoom + "%";
  $('[data-do="minus"]').disabled = zoom <= 90;
  $('[data-do="plus"]').disabled = zoom >= maximum;
  scheduleTree();
}

function focusMap(on) {
  frame.classList.toggle("wm-max", on);
  $(".wm-focus").innerHTML = icon(on ? "unfit" : "focus");
  $(".wm-focus").setAttribute("aria-label", on ? "退出专注看图" : "专注看图");
  setZoom(zoom);
}

function mobileDirectory(on) {
  frame.classList.toggle("wm-mobile-open", on);
  $(".wm-main").inert = $(".wm-mobilehead").inert = on;
  if (on) $('[data-do="collapse"]').focus({preventScroll:true});
}

function sideBar(on) {
  if (on || !narrow.matches) frame.classList.toggle("wm-no-side", !on);
  mobileDirectory(on && narrow.matches);
  if (!on) {
    const button = all('[data-do="expand"]').find(el => el.getClientRects().length);
    button?.focus({preventScroll:true});
  } else $('[data-do="collapse"]').focus({preventScroll:true});
  setZoom(zoom);
}

/** 地址只用于标识匹配。输出的链接和内容来自清单，不能把传入的片段直接写到 HTML。 */
function selection(address) {
  const [view, id, tab, node] = address.split("/");
  if (view === "source") {
    const source = sourceList.find(s => s.id === id) ?? sourceList[0];
    const part = Object.hasOwn(sourceTabs, tab) ? tab : "flow";
    const valid = {
      request: source.calls?.map(c => c.id) || [], fields: source.fields.map(f => f.id),
      storage: source.stores?.map(t => t.id) || ["price","metric"],
      flow: source.flow.flatMap(step => step.branch ? [step.id, step.branch.id] : [step.id])
    };
    const item = valid[part].includes(node) ? node : "";
    return {view, source, part, item, route: routes.get(source.feature), title: source.title + " · " + sourceTabs[part]};
  }
  if (view === "metric") {
    const metric = metricList.find(m => m.id === id) ?? metricList[0];
    const source = sourceFor(metric);
    const steps = traceSteps(source, metric, sampleOf(source, metric));
    const item = steps.find(step => step.id === tab)?.id ?? "display";
    return {view, metric, source, item, route: routes.get(metric.feature), title: source.title + " · " + metric.name + "溯源"};
  }
  // 旧的指数量额书签落到日 K 的成交量读数，不再单独占用目录和全景节点。
  const activity = byPage.get(view)?.find(r => r.feature.activity && r.feature.activity.id === id);
  const route = activity ?? routes.get(view + "/" + id) ?? firstRoute;
  const structure = route.feature.indexDaily && tab === "structure";
  const daily = route.feature.indexDaily && (dailyMetrics.find(m => m.id === (structure ? node : tab))
    || dailyChoice(indexHistory[0].source, activity ? "volume" : "change"));
  const readings = route.feature.guide && metricList.filter(m => m.feature === route.key);
  const guideMetric = readings && (readings.find(m => m.id === tab)
    || readings.find(m => m.id === route.feature.guide.focus) || readings[0]);
  return {view: "home", route, daily, guideMetric, structure, title: route.page.name + " · " + route.feature.name};
}

function renderContent({view, route, source, part, item, metric, daily, guideMetric, structure}) {
  const reading = daily || guideMetric;
  const linkedSource = source ?? (reading ? sourceFor(reading) : sourceForRoute(route.key));
  const lastMetric = metricList.find(m => m.id === visit.metric.split("/")[1]);
  const lastSource = visit.source.split("/")[1];
  // 从公式查看第二个来源（如折溢价所用的净值）时，保留原指标及其已选步骤。
  const returning = metric && metric === lastMetric && metricUsesSource(metric, lastSource);
  if (linkedSource && lastSource !== linkedSource.id && !returning) visit.source = sourceURL(linkedSource, "flow");
  const targetMetric = metricList.find(m => m.source === linkedSource?.id && m.feature === route.key)
    ?? metricList.find(m => m.source === linkedSource?.id);
  if (view === "source" && targetMetric && (!lastMetric || !metricUsesSource(lastMetric, linkedSource.id))) {
    visit.metric = metricURL(targetMetric);
  }
  // 同一来源可服务多项功能。保留进入时的功能，从全局搜索切到无关资料时则定位到新功能。
  const previous = selection(visit.home.slice(1));
  const fromFeature = view === "source" && sourcesForRoute(previous.route.key).includes(source);
  if (!fromFeature) visit.home = "#" + route.key;
  if (view === "source" && source.download && previous.daily && lastMetric?.dailyKey) {
    const choice = dailyChoice(source, lastMetric.dailyKey, part === "request" ? item : "");
    visit.home = dailyURL(choice);
    if (lastMetric !== choice) visit.metric = metricURL(choice);
  }
  if (metric?.dailyKey && route.feature.indexDaily) visit.home = dailyURL(metric);
  if (daily) {
    visit.home = dailyURL(daily);
    visit.metric = metricURL(daily);
    visit.source = sourceURL(linkedSource, "request", dailyCall(linkedSource,daily));
  }
  if (guideMetric || (metric && route.feature.guide)) visit.home = overviewURL(guideMetric || metric);
  if (guideMetric) {
    visit.metric = metricURL(guideMetric);
    if (route.feature.guide.focus) {
      const input = traceInputs(linkedSource,guideMetric).find(i => i.origin === linkedSource);
      visit.source = sourceURL(linkedSource,"request",input?.call?.id);
    }
  }
  if (view === "home" && reading && !structure) {
    lastChosen.set(route.page.id,route.key);
    const expanded = previous.route === route ? all(".wi-step[open]").map(step=>step.dataset.step) : [];
    spread.innerHTML = daily ? dailyView(route,daily) : overviewGuide(route,guideMetric);
    all(".wi-step").forEach(step => step.open = expanded.includes(step.dataset.step));
    $(".wi-picker").addEventListener("change", e => { location.hash = e.target.value; });
  } else if (view === "home" && structure) {
    const back = $(".wi-return");
    back.hidden = false;
    back.href = visit.home;
    back.textContent = "返回" + route.feature.name;
    spread.replaceChildren();
    showFeature(route);
    setZoom(zoom);
  } else if (view === "home") {
    // 只登记了功能、尚无指标的条目也可以直接阅读原有步骤和关联文档。
    lastChosen.set(route.page.id,route.key);
    if (targetMetric) visit.metric = metricURL(targetMetric);
    spread.innerHTML = featureOutline(route);
  } else if (view === "source") {
    visit.source = sourceURL(source, part, item);
    const tabs = selectedTabs.get(source.id) ?? {};
    tabs[part] = item;
    selectedTabs.set(source.id, tabs);
    const origin = fromFeature && previous.route.feature.guide?.focus ? previous.guideMetric : null;
    spread.innerHTML = sourceView(source, part, item, visit.metric, tabs, origin);
    bindGapDemo(source);
    bindTrial(source);
  } else {
    visit.metric = metricURL(metric, item);
    spread.innerHTML = metricView(metric, item, visit.source);
  }
  if (view === "home" && !structure) {
    spread.querySelector(".wi-day > .wi-inner").insertAdjacentHTML("beforeend", checkDetails(route));
  }
  watchChart(metric || reading);
  for (const a of all("[data-view]")) {
    a.setAttribute("href", visit[a.dataset.view]);
    if (a.dataset.view === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

function goToExplanation() {
  const panel = $(".wx-side");
  if (!panel) return;
  panel.scrollTop = 0;
  panel.focus({preventScroll:true});
  panel.scrollIntoView({block:"start"});
}

function returnToSelection() {
  const selected = $('.wx-plot a[aria-current="true"]');
  selected?.focus({preventScroll:true});
  selected?.scrollIntoView({block:"center"});
}

// 重画路径会替换按钮和链接。先记录焦点所在区域，再找新节点，避免键盘从页面开头重新遍历。
function restoreFocus(active, inTree, inDetail) {
  let target;
  if (active.matches(".wi-picker")) {
    target = $(".wi-picker");
  } else if (active.matches(".wi-tree")) {
    target = $(".wi-return");
  } else if (active.matches(".wi-return")) {
    target = $(".wi-tree");
  } else if (inDetail) {
    const href = active.getAttribute("href");
    const matches = all(".wx-area a").filter(a => a.getAttribute("href") === href);
    target = matches.find(a => a.className === active.className) || matches[0] || $("#detail-title");
  } else if (active.closest(".wm-sublist")) {
    target = $('.wm-sublist a[aria-current="true"]');
  } else if (active.dataset.branch || active.dataset.page) {
    target = active.dataset.page ? $('.wm-page[aria-pressed="true"]') : $(".wm-sidelink[data-active]");
  } else if (active.dataset.leaf) {
    target = $('.wm-leaf[aria-pressed="true"]');
  } else if (active.dataset.group) {
    const parent = inTree ? ".wm-leaves" : ".wm-side";
    target = $(parent + ' .wm-groups [aria-pressed="true"]');
  }
  target?.focus({preventScroll:true});
}

function showSelection() {
  const before = current;
  const active = document.activeElement;
  const inTree = active.closest(".wm-tree");
  const inDirectory = active.closest(".wm-directory");
  const inDetail = active.closest(".wx-area");
  const plotTop = $(".wx-plot")?.scrollTop || 0;
  current = selection(location.hash.slice(1));
  const {view, route, title, part, item, daily, structure} = current;
  const home = view === "home";
  const showTree = home && structure;
  const changed = before?.view !== view;
  if (drawer.open) drawer.close();
  if (!showTree && frame.classList.contains("wm-max")) focusMap(false);
  if (changed || before?.route !== route) opened = true;
  frame.classList.toggle("wx-detail", !home);
  $(".wm-canvas").hidden = $(".wm-flow").hidden = !showTree;
  spread.hidden = showTree;
  $(".wm-catalog").innerHTML = directory(route, opened);
  renderContent(current);
  document.title = title + " | TheWolf 项目地图";

  if (inDetail || inTree || inDirectory || active.matches(".wi-return")) restoreFocus(active, inTree, inDetail);
  // 重新渲染后恢复同一组列表的滚动位置，深链接进入时也要看得见选中行。
  const plot = $(".wx-plot");
  if (plot && spread.clientWidth > 630) {
    if (!changed && before?.source === current.source && before?.part === part) plot.scrollTop = plotTop;
    const selected = plot.querySelector('a[aria-current="true"]');
    if (selected && plot.scrollHeight > plot.clientHeight) {
      const row = selected.getBoundingClientRect(), bounds = plot.getBoundingClientRect();
      if (row.top < bounds.top || row.bottom > bounds.bottom) {
        plot.scrollTop += row.top - bounds.top - (bounds.height - row.height) / 2;
      }
    }
  }
  const node = view === "source" ? item : view === "metric" && item !== "display";
  if (!home && part !== "request" && node && spread.clientWidth <= 630) goToExplanation();
  else if (changed || before?.part !== part || before?.metric !== current.metric ||
      before?.route !== route || before?.structure !== structure) window.scrollTo(0,0);
  else if (!home && $(".wx-side")?.getBoundingClientRect().top < 0) $(".wx-side").scrollIntoView({block:"start"});
}

function chooseFeature(button) {
  const {branch, page, group, leaf} = button.dataset;
  const route = current.route;
  let key;
  if (branch || page) {
    const id = branch || page;
    if (id === route.page.id && current.view === "home") {
      opened = !branch || !opened;
      $(".wm-catalog").innerHTML = directory(route, opened);
      if (branch) $(".wm-sidelink[data-active]").focus({preventScroll:true});
      return;
    }
    key = lastChosen.get(id) || byPage.get(id)[0].key;
  } else if (group !== undefined) {
    const name = Object.keys(route.page.groups)[+group];
    key = route.page.id + "/" + route.page.groups[name][0].id;
  } else if (leaf) {
    if (route.key === leaf) return openDrawer(route);
    key = leaf;
  }
  if (!key) return;
  if (key === route.key && current.view === "home") {
    opened = true;
    $(".wm-catalog").innerHTML = directory(route, opened);
  } else location.hash = key;
}

function handleLink(event, anchor) {
  if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
  if (anchor.closest(".wm-side,.wm-panel")) mobileDirectory(false);
  if (!anchor.getAttribute("href").startsWith("#")) return;
  if (drawer.open) drawer.close();
  if (anchor.hash !== location.hash) return;
  event.preventDefault();
  if (anchor.closest(".wx-plot") && spread.clientWidth <= 630) goToExplanation();
  else if (anchor.closest(".wx-plot")) $(".wx-side").scrollTop = 0;
  else if (anchor.matches("[data-view],.wx-metric,.wx-tab")) window.scrollTo(0,0);
}

const commands = {
  collapse: () => sideBar(false),
  expand: () => sideBar(true),
  focus: () => focusMap(!frame.classList.contains("wm-max")),
  plus: () => setZoom(zoom + 5),
  minus: () => setZoom(zoom - 5),
  reset: () => setZoom(100),
  theme: () => useTheme(document.documentElement.style.colorScheme !== "dark"),
  detail: () => openDrawer(current.route),
  docs: () => openDrawer(),
  sources: () => openCatalog(false),
  metrics: () => openCatalog(true),
  dismiss: () => drawer.close(),
  back: returnToSelection
};

document.addEventListener("click", event => {
  const target = event.target;
  if (target === drawer && event.clientX < drawer.getBoundingClientRect().left) return drawer.close();
  if (frame.classList.contains("wm-mobile-open") && !target.closest(".wm-side,.wm-panel")) return sideBar(false);
  const anchor = target.closest("a");
  if (anchor) return handleLink(event, anchor);
  const button = target.closest("button");
  if (!button) return;
  if (button.dataset.do) commands[button.dataset.do]();
  else if (button.closest(".wm-tree,.wm-directory")) chooseFeature(button);
});

document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || drawer.open) return;
  if (frame.classList.contains("wm-mobile-open")) sideBar(false);
  else if (frame.classList.contains("wm-max")) focusMap(false);
});

all("[data-wm-symbol]").forEach(el => {
  const svg = icon(el.dataset.wmSymbol);
  if (el.tagName === "BUTTON") el.innerHTML = svg;
  else el.outerHTML = svg;
});
$("#scope").innerHTML = `${catalog.length} 个页面<i></i>${routes.size} 条路径`;
useTheme(systemTheme.matches);
systemTheme.addEventListener("change", event => useTheme(event.matches));
showSelection();
window.addEventListener("hashchange", showSelection);
new ResizeObserver(() => {
  if (narrow.matches && frame.classList.contains("wm-max")) focusMap(false);
  if (!narrow.matches) mobileDirectory(false);
  setZoom(zoom);
}).observe($("#wolf-atlas"));
new ResizeObserver(scheduleTree).observe(tree);
document.fonts?.ready.then(scheduleTree);
