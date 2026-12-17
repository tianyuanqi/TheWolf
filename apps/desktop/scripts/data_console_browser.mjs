/** 在隔离服务上核对正式页面。仅向同一个本机前后端发请求。 */
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import path from "node:path";
import { compareStyles } from "./design_parity.mjs";
import { pathToFileURL } from "node:url";

const { chromium } = await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")));
const origin = process.env.WOLF_UI_ORIGIN;
const backend = process.env.WOLF_CONSOLE_BACKEND;
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(backend, /^http:\/\/127\.0\.0\.1:\d+$/);

const browser = await chromium.launch({ executablePath: process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox: true });
async function checkConsole() {
  const context = await browser.newContext({ viewport: { width: 1330, height: 850 }, serviceWorkers:"block" });
  const page = await context.newPage();
  page.setDefaultTimeout(9000);
  const problems = [];
  const requests = [];
  page.on("pageerror", error => problems.push(error.message));
  let stale = true, drop = true, busy = true, uncertain = true;
  let first = true, release;
  const nextRead = new Promise(done => { release = done; });
  const attempts = [];
  const accepted = new Set();
  let rejected = 0;
  page.on("response", response => {
    if (response.request().method() !== "POST") return;
    if (response.status() === 409) rejected++;
    if (response.status() === 202) accepted.add(response.request().headers()["x-wolf-request-id"]);
  });
  await page.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if ([origin, backend].includes(url.origin)) {
      requests.push([request.method(), url.pathname]);
      if (first && request.method() === "GET" && url.pathname === "/api/data-console") {
        if (url.searchParams.get("quick") !== "1") await nextRead;
      }
      if (busy && request.method() === "GET" && url.pathname === "/api/data-console/preview") {
        busy = false;
        const response = await route.fetch();
        assert.equal(response.status(), 200);
        return route.fulfill({response, status:409, json:{detail:{code:"console_busy", message:"隔离盘点繁忙"}}});
      }
      if (request.method() === "POST") attempts.push(request.headers()["x-wolf-request-id"]);
      if (request.method() === "POST" && stale) {
        stale = false;
        // 保持意图和真实服务校验，模拟页面持有过期的签名。
        return route.continue({ postData: JSON.stringify({ ...request.postDataJSON(), preview_id: "0".repeat(64) }) });
      }
      if (request.method() === "POST" && drop) {
        drop = false;
        const original = await route.fetch();
        assert.equal(original.status(), 202);
        accepted.add(request.headers()["x-wolf-request-id"]);
        return route.abort();
      }
      if (request.method() === "POST" && uncertain) {
        uncertain = false;
        const response = await route.fetch();
        assert.equal(response.status(), 202);
        accepted.add(request.headers()["x-wolf-request-id"]);
        return route.fulfill({response, status:409, json:{detail:{code:"stock_store_unavailable", message:"隔离提交结果不明"}}});
      }
      return route.continue();
    }
    problems.push("非隔离请求 " + url.origin);
    return route.abort();
  });
  await page.goto(origin + "/?page=data-console");
  await page.getByRole("heading", { name: "数据控制台", exact: true }).waitFor();
  await page.getByText("本地数据占用", { exact: true }).waitFor();
  assert.equal(await page.locator('[role="alert"]').count(), 0);
  assert.equal(await page.locator(".sidebar [aria-disabled=true]").count(), 6);
  await page.locator("#dc-rows tr").first().waitFor();
  assert.equal(await page.locator("#dc-rows tr").count(), 4);
  assert.deepEqual(await page.locator(".dc-counts b").allTextContents(), ["—","—","—"]);
  assert.equal(await page.locator("#dc-batch").isDisabled(), true);
  assert.equal(await page.locator("#dc-rows .dc-row-action:enabled").count(), 0);
  const initial = await page.locator("#dc-rows tr").allInnerTexts();
  first = false;
  release();
  await page.locator("#dc-batch:enabled").waitFor();
  assert.deepEqual((await page.locator("#dc-rows tr").allInnerTexts()).slice(0, 4), initial);
  const stock = page.getByRole("row").filter({ hasText: "澄野储能" });
  await stock.getByRole("button", { name: "待补 1 项" }).click();
  const dialog = page.getByRole("dialog");
  assert.deepEqual(await dialog.locator(".dc-gap-table li").allTextContents(), ["2026-11-30","2026-12-03"]);
  assert.equal(Math.round((await dialog.boundingBox()).width), 560);
  await dialog.getByRole("button", { name: "关闭" }).click();
  await stock.getByRole("button", { name: "更新澄野储能", exact: true }).click();
  await dialog.getByRole("button", { name: "行情日期范围和缺口", exact: true }).click();
  assert.equal(await dialog.getByRole("radio", { name: "日常补缺" }).isChecked(), true);
  await dialog.getByText("更早待补", { exact: false }).waitFor();
  await dialog.getByRole("radio", { name: "补齐历史" }).check();
  await dialog.getByText(/2023-12-04 至 2026-12-03/).waitFor();
  assert.equal(await dialog.getByText("更早待补", { exact: false }).count(), 0);
  await dialog.getByRole("button", { name: "取消" }).click();

  await page.getByRole("button", { name: "更新519999.SH", exact: true }).click();
  await dialog.getByText(/519999\.SH.*不在当前挂牌目录/).waitFor();
  await dialog.getByText("0 只", { exact: true }).waitFor();
  assert.equal(await dialog.getByRole("button", {name: "开始更新"}).isDisabled(), true);
  await dialog.getByRole("button", { name: "取消" }).click();

  const fund = page.getByRole("row").filter({ hasText: "临江科技ETF" });
  await fund.getByRole("button", { name: "待补 2 项" }).click();
  await dialog.locator(".dc-gap-table li").filter({hasText:"2026 三季报"}).getByText("2026-09-30").waitFor();
  await dialog.getByRole("button", { name: "关闭" }).click();

  const search = page.getByRole("searchbox", { name: "搜索名称或代码" });
  await search.fill("临江");
  await page.getByRole("button", { name: "更新全部已缓存标的", exact: true }).click();
  await dialog.getByText("8 只", { exact: true }).waitFor();
  await dialog.getByText("0 次", { exact: true }).waitFor();
  await dialog.getByText(/519999\.SH.*不在当前挂牌目录/).waitFor();
  assert.equal(await dialog.getByRole("button", { name: "开始更新" }).isEnabled(), true);
  await dialog.getByRole("checkbox", {name:"股票财报", exact:true}).check();
  await dialog.getByText("26 次", { exact: true }).waitFor();
  await dialog.getByRole("button", {name:"股票财报范围"}).click();
  await dialog.getByText("更新范围与跳过说明", { exact: true }).click();
  await dialog.getByText(/519999\.SH.*不在当前挂牌目录/).waitFor();
  await dialog.getByText(/长风电池 .*财报截至 2026-12-03 .*每股指标.*分红/).waitFor();
  await dialog.getByText("24 次", { exact: true }).waitFor();
  await dialog.getByText(/预计请求超过本次证书的余量/).waitFor();
  await dialog.getByRole("button", { name: "取消" }).click();
  assert.equal(await search.inputValue(), "临江");
  assert.equal(requests.filter(([method]) => method === "POST").length, 0);

  await page.setViewportSize({ width: 320, height: 680 });
  await fund.getByRole("button", { name: "待补 2 项" }).click();
  await dialog.locator(".dc-gap-table li").filter({hasText:"2026 三季报"}).getByText("2026-09-30").waitFor();
  assert.ok((await dialog.boundingBox()).width < 320);
  await dialog.getByRole("button", { name: "关闭" }).click();
  await page.locator("#theme-toggle").click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await page.setViewportSize({ width: 1330, height: 850 });

  await fund.getByRole("button", { name: "更新临江科技ETF", exact: true }).click();
  await dialog.getByRole("checkbox", {name:"ETF 净值", exact:true}).uncheck();
  await dialog.getByRole("checkbox", {name:"ETF 持仓", exact:true}).uncheck();
  await dialog.getByText("1 只", { exact: true }).waitFor();
  await dialog.getByRole("button", { name: "开始更新" }).click();
  await dialog.getByText(/预览范围已变化，请核对本次明细/).waitFor();
  assert.equal(await dialog.locator("details[open]").count()>0,true);
  assert.equal(attempts.length, 1, "过期后只刷新预览，等待再次确认");
  await dialog.getByRole("button", { name: "开始更新" }).click();
  await page.getByText("隔离来源暂未返回份额").waitFor();
  await page.getByRole("button", { name: "只重试未完成项", exact: true }).click();
  await page.locator(".dc-task-note").filter({hasText:"已补 2026-12-03"}).first().waitFor();
  await page.getByRole("button", { name: "缓存清单" }).click();
  await fund.getByRole("button", { name: "待补 1 项" }).click();
  await dialog.getByText("ETF 持仓", { exact: true }).waitFor();
  assert.equal(await dialog.getByText("ETF 份额", { exact: true }).count(), 0);
  assert.equal(attempts.length, 3);
  assert.equal(new Set(attempts).size, 3);
  assert.equal(rejected, 2);
  assert.equal(busy || uncertain || drop, false);
  assert.equal(await page.getByText(/隔离盘点繁忙|隔离提交结果不明/).count(), 0);
  assert.deepEqual([...accepted], attempts.slice(1), "只有重新确认后的更新和手动重试可被受理");
  assert.equal(accepted.size, 2);
  const countReads = () => requests.filter(([method, path]) => method === "GET" && path === "/api/data-console").length;
  const initialReads = countReads();
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable:true, value:true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.waitForFunction(() => document.hidden);
  const fresh = page.waitForResponse(r => r.request().method()==="GET" && new URL(r.url()).pathname==="/api/data-console");
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  assert.equal((await fresh).status(), 200);
  assert.equal(countReads(),initialReads + 1, "回到控制台只重读一次");
  assert.equal(attempts.length, 3, "回到前台不重新提交");

  const catalog = await (await fresh).json();
  const empty = catalog.assets.find(asset => asset.kind === "stock" && !asset.cached);
  assert.ok(empty);
  await page.goto(origin + "/?stock=" + empty.id);
  await page.getByRole("heading", {name:"尚未下载数据", exact:true}).waitFor();
  assert.deepEqual(await page.locator(".sk-download-scopes dt").allTextContents(), ["日行情","财务资料","经营分析"]);
  assert.equal(await page.locator("[role=alert]").count(), 0);
  const report = await compareStyles(page, "download");
  assert.deepEqual(report.missing, []);
  assert.deepEqual(report.differences, []);
  assert.equal(attempts.length, 3, "查看未下载的股票只读本地");
  assert.deepEqual(problems, []);
  console.log("未下载股票与设计稿", report.groups, "组", report.checked, "项");
  console.log("正式 React 页面与隔离服务：四个定稿样例、560px 与窄屏、深色、盘点忙、回执丢失、提交不明、手动重试、清单同步通过");
}

/** 控制台一次提交后打开标的查询，旧股本不能用于新市值。 */
async function checkPublication(root, sid, name, day) {
  assert.match(root, /^\/private\/tmp\/wolf-console-browser-[a-zA-Z0-9_-]+$/);
  const page = await browser.newPage({ viewport:{width:1440, height:1040}, serviceWorkers:"block" });
  page.setDefaultTimeout(17000);
  const errors = [];
  let posts = 0;
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400) errors.push([response.status(), new URL(response.url()).pathname]);
  });
  await page.route("**/*", async route => {
    const req = route.request(), url = new URL(req.url());
    if ([origin, backend].includes(url.origin)) {
      if (["GET", "OPTIONS"].includes(req.method())) return route.continue();
      if (req.method() === "POST" && url.pathname === "/api/data-console/update" && posts++ === 0) {
        const intent = req.postDataJSON();
        assert.equal(intent.asset, sid);
        assert.deepEqual(intent.kinds, ["price"]);
        assert.equal(intent.price_scope, "daily");
        return route.continue();
      }
    }
    errors.push([req.method(), url.pathname]);
    return route.abort();
  });
  const consoleUrl = origin + "/?page=data-console";
  await page.goto(consoleUrl);
  await page.locator("#dc-batch:enabled").waitFor();
  await page.getByRole("button", {name:"更新" + name, exact:true}).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("checkbox", {name:"股票财报"}).uncheck();
  await dialog.getByText("0 次", {exact:true}).waitFor();
  await dialog.getByRole("button", {name:"开始更新"}).click();
  await page.locator(".dc-task-note").filter({hasText:"已补 " + day}).waitFor();

  await page.goto(origin + "/?stock=" + sid);
  await page.locator(".sk-quote-main strong").filter({hasText:"11.00"}).waitFor();
  const cap = page.locator(".sk-quote-facts div").filter({hasText:"总市值"}).locator("dd");
  assert.equal(await cap.innerText(), "—");
  await page.locator("#sk-top-action button").filter({hasText:"下载中"}).click();
  assert.ok(await page.locator("#sk-download-action").isDisabled());
  // 下载范围随当前日期滚动。已提交任务的收盘日和待补股本日期在下载明细里。
  const details = page.locator("#sk-download-message");
  await details.locator("summary").click();
  await details.getByText("目标收盘日 " + day + " 已入库").waitFor();
  await details.getByText(day + " 收盘的交易所总股数", {exact:true}).waitFor();
  assert.ok((await page.locator(".sk-quote-date").innerText()).includes(day));
  assert.equal(await page.locator("[role=alert]").count(), 0);
  writeFileSync(path.join(root, "next"), "resume", {flag:"wx"});
  await cap.filter({hasText:"33.00 亿元"}).waitFor();
  await page.locator("#sk-download-action:enabled").waitFor();
  assert.ok((await page.locator(".sk-quote-date").innerText()).includes(day));
  await details.getByText("交易所总股数 · 已就绪", {exact:true}).waitFor();
  assert.equal(await page.locator("[role=alert]").count(), 0);

  await page.goto(consoleUrl);
  await page.locator("#dc-batch:enabled").waitFor();
  await page.locator(".dc-view-switch button").nth(1).click();
  await page.getByText("已完成", {exact:true}).waitFor();
  assert.equal(await page.locator(".dc-run").count(), 1);
  assert.equal(posts, 1);
  assert.deepEqual(errors, []);
}

try {
  if (process.argv[2]) await checkPublication(...process.argv.slice(2));
  else await checkConsole();
} finally {
  await browser.close();
}
