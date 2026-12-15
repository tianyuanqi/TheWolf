"use strict";
const $ = selector => document.querySelector(selector);
const pages = $("#pages");
const topics = $("#topics");
const steps = $("#steps");
const branches = $("#branches");
const tree = $(".tree");

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function vector(tag, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

function illustration(icon) {
  const svg = vector("svg", {class: "art", viewBox: "0 0 184 100", "aria-hidden": true});
  svg.append(vector("use", {href: "#" + icon}));
  return svg;
}

function arrow() {
  const svg = vector("svg", {class: "arrow", "aria-hidden": true, stroke: "currentColor", "stroke-width": 1.6});
  svg.append(vector("line", {x1: 1, y1: 7, x2: "98%", y2: 7}));
  const head = vector("svg", {x: "98%", width: 1, height: 14, overflow: "visible"});
  head.append(vector("path", {d: "M-7 2 0 7 -7 12"}));
  svg.append(head);
  return svg;
}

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
let activePage;

function choiceButton(style, label, controls, select) {
  const button = element("button", style);
  button.type = "button";
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-controls", controls);
  button.addEventListener("click", select);
  return button;
}

function renderPages() {
  pages.style.setProperty("--count", catalog.length);
  for (const page of catalog) {
    const button = choiceButton("page", page.name, "topics flow", () => {
      location.hash = lastChosen.get(page.id) || byPage.get(page.id)[0].key;
    });
    button.dataset.page = page.id;
    button.append(illustration(page.art), element("span", "page-name", page.name), element("span", "hint", page.hint));
    pages.append(button);
  }
  $("#scope").textContent = catalog.length + " 个页面 · " + routes.size + " 条路径 · 离线说明，不读取工作库";
}

function renderTopics(page) {
  topics.replaceChildren();
  topics.setAttribute("aria-label", page.name + "的功能");
  for (const button of pages.children) {
    button.setAttribute("aria-pressed", String(button.dataset.page === page.id));
  }
  const rows = new Map();
  for (const {group, key, feature} of byPage.get(page.id)) {
    if (!rows.has(group)) {
      const row = element("div", "topic-row");
      const choices = element("div", "choices");
      choices.setAttribute("role", "group");
      choices.setAttribute("aria-label", group);
      row.append(element("span", "group", group), choices);
      topics.append(row);
      rows.set(group, choices);
    }
    const button = choiceButton("choice", feature.name, "flow", () => { location.hash = key; });
    button.dataset.path = key;
    button.textContent = feature.name;
    rows.get(group).append(button);
  }
}

function renderFlow({page, key, feature}) {
  for (const button of topics.querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.path === key));
  }
  $("#selection").textContent = page.name + " / " + feature.name;
  $("#source").textContent = feature.ref[0];
  $("#source").setAttribute("href", "../" + feature.ref[1]);
  showRelated(key);
  $("#question").textContent = feature.question;
  $("#answer").textContent = feature.answer;
  steps.style.setProperty("--count", feature.steps.length);
  steps.replaceChildren(...feature.steps.map(([icon, title, text], index) => {
    const item = element("li", "step");
    const caption = element("div");
    caption.append(element("h3", "", title), element("p", "hint", text));
    item.append(illustration(icon), caption);
    if (index < feature.steps.length - 1) item.append(arrow());
    return item;
  }));
}

/** 按按钮的实际位置连线。窄屏时把分支移到两列中间，给文字留出空间。 */
function layout() {
  if ($("#home").hidden) return;
  const compact = tree.clientWidth / catalog.length < 160;
  tree.classList.toggle("compact", compact);
  const slot = steps.clientWidth / steps.children.length;
  steps.classList.toggle("stacked", slot < 150);
  steps.style.setProperty("--height", Math.min(106, Math.max(76, slot * .45)) + "px");

  const rect = tree.getBoundingClientRect();
  const center = rect.width / 2;
  const top = $("#tree-heading").getBoundingClientRect().bottom - rect.top + 5;
  const links = [];
  for (const button of pages.children) {
    const box = button.getBoundingClientRect();
    const left = box.left - rect.left;
    const selected = button.dataset.page === activePage;
    const x = compact ? (left < center ? left + box.width : left) : left + box.width / 2;
    const y = compact ? box.top - rect.top + box.height / 2 : box.top - rect.top - 4;
    const bend = compact ? y : top + 14;
    const line = vector("path", {
      d: "M" + center + " " + top + " V" + bend + " H" + x + " V" + y,
      stroke: selected ? "var(--link)" : "var(--rule)", "stroke-width": selected ? 2 : 1.3
    });
    if (selected) links.push(line, vector("circle", {cx:x, cy:y, r:3.2, fill:"var(--link)"}));
    else links.unshift(line);
  }
  branches.replaceChildren(...links);
}

function showFeature(route) {
  lastChosen.set(route.page.id, route.key);
  if (activePage !== route.page.id) {
    activePage = route.page.id;
    renderTopics(route.page);
  }
  renderFlow(route);
  layout();
}

const systemTheme = matchMedia("(prefers-color-scheme: dark)");
function useTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("#theme use").setAttribute("href", dark ? "#sun" : "#moon");
  $("#theme span").textContent = dark ? "浅色模式" : "深色模式";
}
useTheme(systemTheme.matches);
systemTheme.addEventListener("change", event => useTheme(event.matches));
$("#theme").addEventListener("click", () => useTheme(document.documentElement.dataset.theme !== "dark"));
renderPages();

const observer = new ResizeObserver(layout);
observer.observe(tree);
observer.observe(steps);
