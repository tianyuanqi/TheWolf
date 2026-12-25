/** 仅对临时服务操作，禁止浏览器访问其他网址。两个进程共用本次临时库来验证重启与跨日。 */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";

const {chromium} = await import(process.env.WOLF_PLAYWRIGHT_MODULE
  ? pathToFileURL(join(process.env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")).href : "playwright");
const root = fileURLToPath(new URL("../../../", import.meta.url));
const temp = await mkdtemp(join(tmpdir(), "wolf-web-"));
let server, browser, origin;
async function launch(day) {
  server = spawn("python/.venv/bin/python", ["-B", "python/tests/web_browser.py", temp, day],
    {cwd: root, env: {...process.env, PYTHONPATH: "python/src"}, stdio: ["ignore", "pipe", "inherit"]});
  const out = createInterface({input: server.stdout});
  const line = await out[Symbol.asyncIterator]().next();
  assert.match(line.value, /^http:\/\/127\.0\.0\.1:\d+$/);
  origin = line.value;
}
async function stop() {
  if (server?.exitCode == null && server?.signalCode == null && server?.kill("SIGTERM")) await once(server, "exit");
}
try {
  await launch("6");
  browser = await chromium.launch({executablePath: process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox: true,
    args: ["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  const page = await browser.newPage({viewport: {width: 1440, height: 950}, serviceWorkers: "block"});
  page.setDefaultTimeout(15000);
  const errors = [], calls = [];
  page.on("pageerror", err => errors.push(err.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) { errors.push("页面外连"); return route.abort(); }
    if (url.pathname.startsWith("/api/")) calls.push(route.request().method() + " " + url.pathname);
    return route.continue();
  });
  const button = name => page.getByRole("button", {name, exact:true});
  const click = name => button(name).click();
  const nav = name => page.getByRole("link", {name, exact:true}).click();
  const text = value => page.getByText(value, {exact:true}).first().waitFor();
  const plot = name => page.getByRole("img", {name, exact:true});
  async function pick(chart, fraction) {
    const {width, height} = await chart.boundingBox();
    await chart.click({position: {x: width * fraction, y: height * 0.4}});
  }
  async function afterStockRead(action) {
    const response = page.waitForResponse(r => r.url().startsWith(origin + "/api/stocks/000012.SZ?"));
    await action();
    await (await response).finished();
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  }
  async function finish(status) {
    await page.locator(".web-result").getByText(status, {exact:false}).first().waitFor({timeout:60000});
    await click("关闭");
  }
  await page.goto(origin);
  await button("下载数据").waitFor();
  await page.locator(".metric-table").waitFor();
  assert.deepEqual(calls, ["GET /api/health", "GET /api/overview"]);
  await click("下载数据");
  await finish("已补入");
  await page.getByRole("img", {name:"K 线"}).waitFor();
  await click("周 K");
  await click("月 K");
  // 尚未取目录时，四只核心 ETF 可独立下载，控制台也可逐只或批量接续。
  await nav("大资金动向");
  await click("下载数据");
  await finish("已补入");
  await page.getByText(/有效 4\/4/).waitFor();
  const flowChart = plot("净申赎估算（元）");
  const flowCanvas = await flowChart.locator("canvas").first().elementHandle();
  await pick(flowChart, 0.2);
  await page.getByRole("heading", {name:/有效 0\/4/}).waitFor();
  assert.ok(await flowCanvas.evaluate(el => el.isConnected));
  await click("回到最新");
  await page.getByText(/有效 4\/4/).waitFor();
  await nav("数据控制台");
  await button("更新数据").first().waitFor();
  assert.equal(await button("更新数据").count(), 4);
  await button("更新数据").first().click();
  await finish("无新增");
  await click("缓存与额度");
  await click("批量更新");
  await click("预览");
  await page.getByText(/4 只标的/).waitFor();
  await click("取消");
  await nav("标的查询");
  const hold = join(temp, "hold-catalog");
  await writeFile(hold, "");
  const top = page.locator(".web-result");
  await click("更新目录");
  await top.getByText(/#\d+ 更新中/).waitFor();
  await click("更新目录");
  await top.getByText(/#\d+ 排队中/).waitFor();
  await top.getByRole("button", {name:"取消", exact:true}).click();
  await finish("已取消");
  await nav("数据控制台");
  await click("更新记录");
  await page.locator(".web-record").filter({hasText:"更新中"}).getByRole("button", {name:"取消", exact:true}).click();
  await top.getByText(/#\d+ 取消中/).waitFor();
  assert.equal(await top.getByRole("button", {name:"重试"}).count(), 0);
  await rm(hold);
  await top.getByText(/#\d+ 已取消/).waitFor();
  await top.getByText("用户手动取消").waitFor();
  await top.getByRole("button", {name:"重试"}).click();
  await finish("已补入");
  assert.equal(calls.filter(s => /^POST \/api\/updates\/\d+\/cancel$/.test(s)).length, 2);
  await nav("标的查询");
  await page.getByRole("searchbox").fill("SLKJ");
  await page.getByRole("button", {name:/示例科技/}).click();
  assert.equal(await page.locator("dialog").count(), 0);
  await click("加入自选");
  await button("取消自选").waitFor();
  await click("下载数据");
  await text("来源连接或读取超时");
  await click("查看明细");
  await text("来源连接或读取超时");
  await click("重试");
  await finish("已补入");
  await text("10,000.00");
  const date = page.getByLabel("图表选日");
  const chart = plot("K 线");
  const canvas = await chart.locator("canvas").first().elementHandle();
  await afterStockRead(() => pick(chart, 0.25));
  const unzoomed = await date.inputValue();
  await afterStockRead(() => click("回到最新"));
  await chart.hover();
  for (let i = 0; i < 4; i++) await page.mouse.wheel(0, -300);
  await afterStockRead(() => pick(chart, 0.25));
  const zoomed = await date.inputValue();
  assert.notEqual(zoomed, unzoomed, "滚轮应实际改变可见日期区间");
  await afterStockRead(() => click("回到最新"));
  await afterStockRead(() => pick(chart, 0.25));
  assert.equal(await date.inputValue(), zoomed, "选日后同一横坐标应仍对应缩放后的日期");
  await afterStockRead(() => date.fill("2025-01-03"));
  await text("2025-01-03 停牌");
  await afterStockRead(() => date.fill("2025-01-06"));
  await page.getByText(/停牌/).waitFor({state:"detached"});
  await afterStockRead(() => click("周 K"));
  assert.ok(await canvas.evaluate(el => el.isConnected), "选日、切周期时应复用画布");
  await page.route(origin + "/api/stocks/000012.SZ?**", async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.dividends = [{item:"edate", kind:"dividends", as_of_date:"2024-12-31", text_value:"2025-01-02"}];
    await route.fulfill({response, json:data});
  }, {times:1});
  await click("财务趋势");
  await afterStockRead(() => click("单季"));
  await text("股权登记日");
  await button("更新数据").waitFor();
  await page.getByRole("searchbox").fill("600123");
  await page.getByRole("button", {name:/仅目录/}).click();
  await button("下载数据").waitFor();
  assert.equal(await chart.count(), 0, "切换标的不能带出上一只股票的图");
  await page.getByRole("searchbox").fill("510123");
  await page.getByRole("button", {name:/合成基金510123/}).click();
  await click("下载数据");
  await finish("已补入");
  await text("2.100");
  assert.equal(await page.locator("#sk-main select").count(), 0);
  assert.equal(calls.filter(url => url.endsWith("/reports")).length, 0);
  await page.getByRole("tab", {name:"基金档案"}).click();
  await text("合成管理人");
  await click("加载报告");
  await finish("无新增");
  assert.ok(calls.includes("POST /api/etfs/510123.SH/reports"));
  await nav("大资金动向");
  await page.getByText(/有效 4\/4/).waitFor();
  await click("加载报告");
  await finish("无新增");
  assert.ok(calls.includes("POST /api/flows/reports"));
  await nav("数据控制台");
  await text("今日已用（本机记录值）");
  await page.getByText("校准用量", {exact:true}).first().click();
  await page.getByLabel("甲实际已用").fill("1");
  await click("保存");
  await page.getByLabel("甲实际已用").waitFor({state:"hidden"});
  await click("5 年");
  await page.locator('button[aria-pressed=true]').filter({hasText:"5 年"}).waitFor();
  await click("3 年");
  await page.locator('button[aria-pressed=true]').filter({hasText:"3 年"}).waitFor();
  assert.doesNotMatch(await page.locator("body").innerText(), /盘后自动|试运行|股东持股明细|验收/);
  await page.goto("about:blank");
  await stop();
  await launch("7");
  await page.goto(origin + "/?page=stock-query");
  await click("自选");
  await page.getByRole("button", {name:/示例科技.*2025-01-06/}).waitFor();
  await click("最近浏览");
  await page.getByRole("button", {name:/合成基金510123/}).waitFor();
  await nav("数据控制台");
  await click("批量更新");
  await click("预览");
  await page.getByText(/6 只标的/).waitFor();
  await click("确认更新");
  await finish("已补入");
  await text("更新记录");
  await nav("标的查询");
  await click("自选");
  await page.getByRole("button", {name:/示例科技.*2025-01-07/}).waitFor();
  assert.deepEqual(errors, []);
  console.log("已通过四页空库、目录前观察池更新、排队与运行中取消、下载与重试、缩放选日、停牌标记、股权登记日、切换标的、独立报告、额度与年限、重启复用和跨日批量增量检查。");
} finally {
  await browser?.close();
  await stop();
  await rm(temp, {recursive:true, force:true});
}
