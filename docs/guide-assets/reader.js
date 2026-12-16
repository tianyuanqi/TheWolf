"use strict";

// 三份离线说明共用地图的颜色和图标。不读取运行配置，不连接应用服务。
const reader = (() => {
  const root = document.querySelector("#wolf-atlas");
  const pages = [
    ["Update-Mechanism","更新机制","time"],
    ["Metric-Comparison","指标对照","calc"],
    ["System-Architecture","系统架构","tree"]
  ];
  const esc = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;")
    .replaceAll(">","&gt;").replaceAll('"',"&quot;");
  // 只把手动选择的配色传给配套页面，直接打开文件时无需浏览器存储权限。
  const requested = new URLSearchParams(location.search).get("theme");
  let preference = ["dark","light"].includes(requested) ? requested : "";
  const themed = path => preference && pages.some(([id])=>path.startsWith("../"+id+"/index.html"))
    ? path.replace(/index\.html(?:\?theme=(?:dark|light))?/, "index.html?theme="+preference) : path;
  const link = (path, name) => `<a href="${esc(themed(path))}">${esc(name)}${icon("right")}</a>`;
  const map = (address,name) => link("../Project-Map/index.html#" + address,name);
  const get = selector => root.querySelector(selector);
  const tabs = pages.map(([path,label,symbol])=>
    `<a href="../${path}/index.html"${path === root.dataset.doc ? ' aria-current="page"' : ""}>${icon(symbol)}${label}</a>`).join("");
  get(".reader-top").innerHTML = `<div class="reader-bar">
    <a class="reader-brand" href="../Project-Map/index.html" aria-label="THE WOLF 项目地图">${icon("wolf")}THE WOLF</a>
    <nav aria-label="项目文档">${tabs}</nav>
    <a href="../Project-Map/index.html" class="reader-map">${icon("book")}项目地图</a>
    <button type="button" class="reader-theme"></button></div>`;
  get(".reader-foot").innerHTML = `<div class="reader-bar"><span>${icon("book")} 离线文档</span>
    ${link("../Troubleshooting.md","异常排查")}${link("../Acceptance-Checklist.md","功能验收")}
    ${link("../../README.md","项目说明")}</div>`;
  const theme = get(".reader-theme");
  const media = matchMedia("(prefers-color-scheme: dark)");
  function apply(dark) {
    document.documentElement.style.colorScheme = dark ? "dark" : "light";
    if (preference) root.querySelectorAll("a[href^='../']").forEach(a=>{
      const path = a.getAttribute("href");
      if (themed(path) !== path) a.setAttribute("href",themed(path));
    });
    theme.innerHTML = icon(dark ? "sun" : "moon");
    theme.title = dark ? "切换浅色模式" : "切换深色模式";
    theme.setAttribute("aria-label",theme.title);
  }
  apply(preference ? preference === "dark" : media.matches);
  theme.onclick = () => {
    preference = document.documentElement.style.colorScheme === "dark" ? "light" : "dark";
    apply(preference === "dark");
  };
  media.addEventListener("change",e => { if (!preference) apply(e.matches); });
  return {get,esc,link,map};
})();
