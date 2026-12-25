/** 使用已有的浏览器逐项打开离线地图。禁止网页联网，不访问日常服务。 */
import assert from "node:assert/strict";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { checkMap, loadMap, mapFile } from "./map.mjs";
import { guides, linkChecker } from "./docs.mjs";

const map = loadMap();
const link = linkChecker();
const {hashes} = checkMap(map, link);
const {chromium} = await import(pathToFileURL(join(process.env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")).href);
const browser = await chromium.launch({executablePath:process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox:true,
  args:["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]});
try {
  const page = await browser.newPage({viewport:{width:1360, height:900}, colorScheme:"light"});
  page.setDefaultTimeout(5000);
  const failures = [];
  page.on("pageerror", err => failures.push(err.message));
  await page.route(/^https?:/, route => {
    failures.push("离线文档尝试访问网络");
    return route.abort();
  });
  await page.goto(pathToFileURL(mapFile).href);
  const choose = hash => page.evaluate(key => new Promise(resolve => {
    if (location.hash === "#" + key) return resolve();
    addEventListener("hashchange", () => resolve(), {once:true});
    location.hash = key;
  }), hash);
  for (const [key, {feature}] of map.routes) {
    await choose(key);
    const panel = page.locator(".wi-checks");
    await panel.locator("summary").click();
    assert.ok((await page.locator("#detail-title").innerText()).includes(feature.name), key);
    const targets = await panel.locator("a").evaluateAll(nodes => nodes.map(a=>a.getAttribute("href")));
    for (const other of feature.alsoCheck) assert.ok(targets.includes("#" + other), key + " → " + other);
    for (const test of feature.tests) assert.ok(targets.includes("../../" + map.testFile(test)), test);
    assert.ok(await panel.locator("a").last().isVisible(), "检查链接未展开 " + key);
  }
  await choose("stock-query/etf-shares");
  await page.emulateMedia({colorScheme:"dark"});
  await page.setViewportSize({width:390, height:810});
  await page.locator(".wi-checks summary").click();
  const panel = page.locator(".wi-checks");
  assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1), "窄窗关联检查溢出");
  await panel.locator('a[href="#fund-flows/events"]').click();
  await page.locator("#detail-title").filter({hasText:"事件与折算"}).waitFor();
  await choose("metric/fund-flow/display");
  assert.ok((await page.locator("#detail-title").innerText()).includes("指标溯源"));
  await choose("source/etf-shares/fields/shares");
  assert.ok((await page.locator("#detail-title").innerText()).includes("数据源详情"));
  await choose("overview/index/structure");
  await page.locator(".wm-flow").waitFor();
  await page.setViewportSize({width:1360, height:900});

  // 从目录逐层展开对照组合、更新规则和架构节点，核对生成后的链接。
  for (const guide of guides.slice(1)) {
    await page.goto(pathToFileURL(guide).href);
    const links = await page.evaluate(async () => {
      const visited = new Set([""]);
      const results = new Set();
      for (const hash of visited) {
        if (hash && location.hash !== hash) await new Promise(resolve => {
          addEventListener("hashchange", () => resolve(), {once:true});
          location.hash = hash;
        });
        for (const anchor of document.links) {
          const href = anchor.getAttribute("href");
          if (href.startsWith("#")) {
            if (href.length > 1) visited.add(href);
          }
          else results.add(href);
        }
      }
      return [...results];
    });
    for (const href of links) link(guide, href, hashes);
    assert.ok(links.some(href => href.includes("Project-Map/index.html#")), guide);
  }
  assert.deepEqual(failures, []);
  console.log(`离线地图 ${map.routes.size} 条路径、明暗宽窄抽查、关联跳转和三份配套文档通过`);
} finally {
  await browser.close();
}
