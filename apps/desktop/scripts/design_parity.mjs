/** 用同一浏览器比对本地 HTML 原型与页面。只读取计算样式，不把原型数据引入应用。 */
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {pathToFileURL} from "node:url";

const shared = [
  "body", ".sidebar", ".brand", ".brand-mark", ".brand small", ".nav-group",
  ".sidebar nav a[aria-current=page]", ".sidebar nav a[aria-current=page] svg",
  ".topbar", ".breadcrumbs", ".breadcrumbs strong", ".top-actions",
  ".switch-label", ".switch-label input", "#theme-toggle",
];
const query = [
  ".sk-shell", ".sk-workspace", ".sk-watchlist", ".sk-segments", ".sk-list-modes button[aria-pressed=true]", ".sk-list-modes button[aria-pressed=false]",
  ".sk-search", ".sk-search input", "#sk-watch-rows", ".sk-stock-entry", ".sk-stock-row", ".sk-row-meta", ".sk-row-price",
  ".sk-content", ".sk-identity", ".sk-identity-top", ".sk-name-line", ".sk-name-line h1",
  ".sk-name-line code", ".sk-tag", ".sk-identity-subtitle", ".sk-identity-actions", ".sk-favorite", ".sk-identity-actions .sk-favorite", ".sk-stock-step",
];
const layouts = {
  overview: ["market/overview", "", "#detail-chart canvas", [
    ".main", ".page-heading", "h1", ".subtitle", ".update", ".update-time", "#update-button",
    ".section-line", ".section-label", ".module-number", ".window-control", "#observation-window",
    "#observation-window button", "#observation-window [aria-pressed=true]", ".metric-table",
    ".metric-table th", ".metric-table td", ".metric-select", ".metric-value", ".cell-note", ".table-foot",
    ".chart-section", ".chart-heading", ".chart-title", ".chart-controls", ".range-group", ".range-group button",
    ".ma-toolbar-actions", ".ma-subchart", ".ma-subchart select", ".ma-settings", ".ma-settings summary", ".ma-settings-chevron", ".ma-controls", ".ma-chart-frame",
    ".chart-host", ".chart-bottom", ".keyboard-range", ".page-footer",
  ]],
  flow: ["market/fund-flows", "", ".etf-app[data-state=ready] .etf-table td", [
    ".main", ".page-heading", "h1", ".subtitle",
    ...["scope","toolbar","metrics","metric","metric-value","main-grid","panel","panel-head",
      "panel-head h2","chart","chart-legend","chart-note","condition-panel","rule-note","detail-grid","table","table th","table td","field","field select",
      "single-chart","single-metrics","single-subhead","single-flow-totals","single-readout","holders-open","context",
      "member-panel","table-note","data-strip"]
      .map(s => [".etf-"+s,".flow-"+s]),
  ]],
  // 由隔离控制台测试传入一只只有目录的股票，工作库不要求预先准备空标的。
  download: ["market/stock-query-sketch", "?stock=DEMO-109", "#sk-download-title", [
    "#sk-download", ".sk-download-header", "#sk-download-title", ".sk-download-scopes", ".sk-download-scopes dt",
    ".sk-download-scopes dd", "#sk-scope-prices", "#sk-scope-finance", "#sk-scope-business", ".sk-download-actions",
    ".sk-download-message", "#sk-download-action",
  ]],
  stock: ["market/stock-query-sketch", "?stock=DEMO-101", ".sk-price-chart canvas", [
    ...query, ".sk-quote-strip", ".sk-quote-main", ".sk-quote-main strong", ".sk-quote-date", ".sk-quote-facts", ".sk-section-nav",
    "#sk-business", ".sk-price-panel", ".sk-section-heading", ".sk-section-heading h2", ".sk-chart-tools",
    ".sk-price-meta", ".sk-price-chart", ".sk-chart-footer", ".sk-finance", ".sk-finance-controls",
    ".sk-finance-metrics", ".sk-finance-chart", ".sk-research-grid", ".sk-valuation-grid", ".sk-footer",
    ".sk-subheading", ".sk-revenue-total", ".sk-peer-tabs", ".sk-valuation-item", ".sk-section-nav a",
  ]],
  etf: ["market/stock-query-sketch", "?etf=", ".eq-price-card canvas", [
    ...query, ".eq-detail", ".eq-quotes", ".eq-quote", ".eq-quote span", ".eq-quote strong", ".eq-quote small",
    ".eq-tabrow", ".eq-tabs", ".eq-tabs button", ".eq-date", ".eq-date select", ".eq-grid", ".eq-card",
    ".eq-card-head", ".eq-card-head h2", ".eq-price-card", ".eq-ranges", ".eq-legend", ".eq-flow-card",
    ".eq-flow-body", ".eq-flow-totals", ".eq-flow-description", ".eq-price-chart", ".eq-chart-tail",
    ".eq-segments", ".eq-segments button", ".eq-ranges button", ".eq-legend small",
  ]],
  console: ["workspace/data-console", "", "#dc-main[aria-busy=false] #dc-rows tr", [
    ".main", ".dc-content", ".dc-heading", "h1", ".dc-date", "#dc-batch", ".dc-cards", ".dc-card", ".dc-card-head",
    ".dc-card h2", ".dc-counts", ".dc-storage", ".dc-quota-card", ".dc-quota-foot", ".dc-workbench", ".dc-view-switch",
    ".dc-view-switch button", ".dc-toolbar", ".dc-search-tools", ".dc-search", ".dc-search input", ".dc-table-wrap",
    ".dc-table", ".dc-table th", ".dc-table td", ".dc-asset", ".dc-type-icon", ".dc-row-action", ".dc-view-switch button[aria-pressed=true]", ".dc-table-foot", ".dc-card-head h2", ".dc-quota-card th", ".dc-counts b", ".dc-asset strong",
  ]],
};

// 涨跌和选中颜色取决于数据。比较同一状态的固定样式，数值与曲线由领域和图表回放另行比对。
function sample(selectors) {
  const properties = [
    "color","backgroundColor","fontFamily","fontSize","fontWeight","fontStyle","lineHeight","letterSpacing",
    "textAlign","textTransform","fontVariantNumeric","display","boxSizing","position","alignItems","justifyContent",
    "columnGap","rowGap","borderRadius","borderTop","borderRight","borderBottom","borderLeft","boxShadow",
    "paddingTop","paddingLeft","paddingRight","paddingBottom","minHeight","maxWidth","whiteSpace",
  ];
  return selectors.map(selector => {
    const el = document.querySelector(selector);
    if (!el) return null;
    const style = getComputedStyle(el);
    const values = Object.fromEntries(properties.map(k => [k,style[k]]));
    // CSS Typed OM 能保留 auto，避免把内容长度造成的空白当作固定外边距。
    const css = el.computedStyleMap();
    for (const edge of ["top", "bottom", "left", "right"]) {
      const key = "margin-" + edge;
      values[key] = css.get(key).toString();
    }
    // 居中(auto)的实际空白随字符长短而变。只有固定尺寸的区域检查绝对位置。
    const rect = el.getBoundingClientRect();
    if ([".sidebar", ".brand", ".main", ".sk-shell", ".sk-watchlist", ".metric-table", ".dc-content"].includes(selector)) {
      values.left = rect.x;
      values.width = rect.width;
    }
    if ([".topbar", "#theme-toggle", ".sk-search", ".sk-identity-actions .sk-favorite", ".ma-subchart select", ".ma-settings summary",
         ".etf-field select", ".flow-field select", ".eq-date select", "#observation-window", "#update-button"].includes(selector)) {
      values.btnHeight = rect.height;
      if (selector !== ".topbar") values.btnWidth = rect.width;
    }
    // 窄屏最近浏览记录条数不同会改变列表高度，测列表的高度限制与详情区内的相对位置。
    if (selector === ".sk-watchlist" || selector === "#sk-watch-rows") values.limit = css.get("max-height").toString();
    if (selector === ".sk-price-panel" || selector === ".eq-quotes") {
      values.inContent = rect.y - el.closest(".sk-content").getBoundingClientRect().y;
    }
    if ([".metric-table", ".dc-heading", ".etf-toolbar", ".flow-toolbar"].includes(selector)) {
      values.top = rect.y + window.scrollY;
    }
    return values;
  });
}

async function matchReferenceState(page, reference) {
  // 只改临时原型的示例状态和可变文字。正式页只读，保留两边各自的样式与排版逻辑。
  const state = await page.evaluate(() => {
    const attr = (s,k) => document.querySelector(s)?.getAttribute(k) === "true";
    const direction = selector => {
      const el = document.querySelector(selector);
      if (!el) return null;
      const value = Number.parseFloat(el.querySelector("small,span")?.innerText ?? "");
      return value > 0 ? "up" : value < 0 ? "down" : "flat";
    };
    // 真实的基金名称、交易所及行业会多换一行。给两边同一组文字，才能比较其下方模块的坐标。
    const labels = [".sk-name-line h1", ".sk-name-line code", ".sk-tag", ".sk-identity-subtitle", ".sk-quote-date"];
    const text = labels.map(key => [key, document.querySelector(key)?.textContent]);
    return {text, disabled:document.querySelector("#sk-download-action")?.disabled, selected:attr(".sk-stock-entry","data-current"), saved:attr(".sk-favorite","aria-pressed"),
      favorite:attr(".sk-identity-actions .sk-favorite","aria-pressed"),
      list:direction(".sk-row-price"), detail:direction(".sk-quote-main")};
  });
  await reference.evaluate(({text,selected,saved,favorite,list,detail,disabled}) => {
    for (const [key, value] of text) {
      const el = document.querySelector(key);
      if (el && value) el.textContent = value;
    }
    if (disabled !== undefined) {
      document.querySelector(".sk-demo-controls")?.remove();
      document.querySelector("#sk-download-action").disabled = disabled;
    }
    document.querySelector(".sk-draft")?.remove();
    document.querySelector(".r-draft")?.remove();
    document.querySelector(".flow-demo")?.remove();
    document.querySelector(".top-actions .sample-label")?.remove();
    document.querySelector(".sk-stock-entry")?.setAttribute("data-current",String(selected));
    document.querySelector(".sk-favorite")?.setAttribute("aria-pressed",String(saved));
    // 清单首行与右侧当前标的可以不同。窄屏下一字之差就会让证券名称多换一行。
    const button = document.querySelector(".sk-identity-actions .sk-favorite");
    if (button) {
      button.setAttribute("aria-pressed",String(favorite));
      button.querySelector("span").textContent = favorite ? "已自选" : "加入自选";
    }
    for (const [key,tone] of [[".sk-row-price",list],[".sk-quote-main",detail]]) {
      const el = document.querySelector(key);
      if (el && tone) { el.classList.remove("up","down","flat"); el.classList.add(tone); }
    }
  },state);
}

export async function compareStyles(page, name, widths = [1440, 980, 760, 375]) {
  const [file, suffix, visible, selectors] = layouts[name];
  const reference = await page.context().newPage();
  const viewport = page.viewportSize();
  const original = await page.locator("html").getAttribute("data-theme");
  const pairs = [...shared,...selectors].map(key => typeof key === "string" ? [key,key] : key);
  const differences = [], missing = new Set();
  let groups = 0, checked = 0;
  try {
    await reference.goto(new URL("../../../design/"+file+".html"+suffix, import.meta.url).href);
    await page.locator(visible).first().waitFor({timeout:30000});
    if (name === "console") {
      // 补数完成后首行可以从待补变为已齐备。按实际文案核对状态，再和原型中同状态的行比较。
      const flags = await page.locator("#dc-rows .dc-flag").evaluateAll(elements =>
        elements.map(el => ({label:el.innerText.trim(), warn:el.classList.contains("dc-warn")})));
      assert.ok(flags.length, "已缓存清单应显示资料状态");
      const states = new Set();
      for (const {label,warn} of flags) {
        assert.match(label, /^(已齐备|待补 \d+ 项|更新失败|额度暂停)$/);
        assert.equal(warn, label !== "已齐备", label);
        states.add(warn ? "#dc-rows .dc-flag.dc-warn" : "#dc-rows .dc-flag:not(.dc-warn):not(.dc-neutral)");
      }
      for (const selector of states) pairs.push([selector,selector], [selector+" i",selector+" i"]);
    }
    for (const width of widths) {
      for (const current of [page,reference]) await current.setViewportSize({width,height:1040});
      for (const theme of ["light","dark"]) {
        await Promise.all([page,reference].map(async current => {
          if (await current.locator("html").getAttribute("data-theme") !== theme) {
            await current.locator("#theme-toggle").evaluate(el=>el.click());
          }
          await current.evaluate(() => document.fonts.ready.then(() => {}));
          await current.waitForTimeout(300);
        }));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width,
          [name, width, theme, "内容超出窗口"].join(" "));
        await matchReferenceState(page,reference);
        // 收藏状态改变时有 150 毫秒的背景和边框过渡，取两侧过渡结束后的样式。
        await Promise.all([page,reference].map(current => current.evaluate(async () => {
          const transitions = document.getAnimations().filter(animation => animation instanceof CSSTransition);
          await Promise.allSettled(transitions.map(animation => animation.finished));
        })));
        const [actual, design] = await Promise.all([page,reference].map((current,i) =>
          current.evaluate(sample,pairs.map(p=>p[i]))));
        pairs.forEach(([key],i) => {
          if (!actual[i] || !design[i]) {
            missing.add(key + " " + (!actual[i] ? "app" : "") + (!design[i] ? " design" : ""));
            return;
          }
          groups++;
          for (const [k,made] of Object.entries(actual[i])) {
            checked++;
            if (made !== design[i][k]) differences.push([width,theme,key,k,made,design[i][k]]);
          }
        });
      }
    }
  } finally {
    await reference.close();
    if (viewport) await page.setViewportSize(viewport);
    if (original && await page.locator("html").getAttribute("data-theme") !== original) {
      await page.locator("#theme-toggle").evaluate(el=>el.click());
    }
  }
  return {name,groups,checked,missing:[...missing],differences};
}

async function review() {
  const [stock, etf, ...chosen] = process.argv.slice(2);
  assert.match(stock,/^\d{6}\.(SH|SZ|BJ)$/);
  assert.match(etf,/^\d{6}$/);
  const paths = {overview:"", flow:"?page=fund-flows", stock:"?stock="+stock, etf:"?etf="+etf, console:"?page=data-console"};
  const {chromium} = createRequire(import.meta.url)(process.env.WOLF_PLAYWRIGHT_MODULE);
  const browser = await chromium.launch({executablePath:process.env.WOLF_BROWSER_EXECUTABLE, headless:true,
    args:["--disable-background-networking"]});
  try {
    for (const name of chosen.length ? chosen : Object.keys(paths)) {
      assert.ok(Object.hasOwn(paths,name));
      const context = await browser.newContext({viewport:{width:1440,height:1040}, serviceWorkers:"block"});
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror",err=>errors.push(err.name));
      await context.route("**/*", route => {
        const request = route.request(), u = new URL(request.url());
        return (u.protocol === "file:" || u.hostname === "127.0.0.1" && ["5173","8000"].includes(u.port))
          && ["GET","OPTIONS"].includes(request.method()) ? route.continue() : route.abort();
      });
      await page.goto("http://127.0.0.1:5173/"+paths[name]);
      const result = await compareStyles(page,name);
      assert.equal(await page.locator(".sidebar nav a[aria-disabled=true]:not([href])").count(),6);
      assert.equal(await page.locator("[role=alert]:visible").count(),0);
      await context.close();
      console.log(JSON.stringify({...result,errors}));
      if (result.differences.length || result.missing.length || errors.length) process.exitCode = 1;
    }
  } finally { await browser.close(); }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) await review();
