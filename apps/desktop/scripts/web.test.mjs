/** 仅对临时服务操作，禁止浏览器访问其他网址。总览和原三页各用一份临时库，分别验证重启与跨日。 */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";
import { checkFlowPools, checkFlows } from "./flowChecks.mjs";

const {chromium} = await import(process.env.WOLF_PLAYWRIGHT_MODULE
  ? pathToFileURL(join(process.env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")).href : "playwright");
const root = fileURLToPath(new URL("../../../", import.meta.url));
const temp = await mkdtemp(join(tmpdir(), "wolf-web-"));
let server, browser, origin;
async function launch(day, database = temp, coreStart = "2025-01-02") {
  server = spawn("python/.venv/bin/python", ["-B", "python/tests/web_browser.py", database, day, coreStart],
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
  await launch("6", join(temp,"overview"));
  browser = await chromium.launch({executablePath: process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox: true,
    args: ["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, serviceWorkers: "block"});
  page.setDefaultTimeout(15000);
  const errors = [], calls = [];
  page.on("pageerror", err => errors.push(err.stack || err.message));
  page.on("console", entry => {
    if (entry.type() === "error" && page.url().includes("?page=fund-flows")) errors.push(entry.text());
  });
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
    return response;
  }
  const pill = page.locator(".top-actions .job-pill");
  const summary = pill.locator(".job-summary");
  const dialog = page.getByRole("dialog", {name:"更新任务明细"});
  const toast = page.locator('.toast[role="status"]');
  const headers = ["分项", "标的", "状态", "原因", "麦蕊次数", "证书", "范围"];
  async function finish(status, auto = false) {
    const label = status === "已补入" ? "已补入最新数据" : "数据已是最新，无新增";
    await toast.filter({hasText:label}).waitFor({timeout:60000});
    assert.match(await toast.textContent(), new RegExp("^#\\d+ " + label + "$"));
    assert.equal(await pill.count(), 0);
    assert.equal(await dialog.count(), 0);
    if (!auto) await toast.click();
    await toast.waitFor({state:"detached", timeout:5000});
  }
  async function openDetails() {
    await summary.click();
    await dialog.waitFor();
    assert.equal((await dialog.boundingBox()).width, 860);
    assert.deepEqual(await dialog.locator(".web-scroll th").allTextContents(), headers);
  }
  // 总览单独用临时库，保留其余三页从空库下载观察池的原回归路径。
  await page.goto(origin);
  const cards = page.locator(".idx-card");
  const pin = page.locator(".pin-bar");
  const overviewChart = plot("K 线");
  const chartHost = page.locator(".ov-chart-host");
  // 连空库的画布占位也测量，避免只检查首尾而漏过中间一帧的跳动。
  async function watchOverview() {
    const cardY = (await cards.first().boundingBox()).y;
    const chartY = (await chartHost.boundingBox()).y;
    const monitor = await page.evaluateHandle(({cardY, chartY}) => {
      let frame, mismatch;
      function sample() {
        const card = document.querySelector(".idx-card")?.getBoundingClientRect().y;
        const host = document.querySelector(".ov-chart-host")?.getBoundingClientRect().y;
        const canvas = document.querySelector(".ov-chart-host canvas")?.getBoundingClientRect().y;
        const {scrollHeight, scrollWidth} = document.documentElement;
        if (card !== cardY || host !== chartY || (canvas != null && canvas !== chartY)
            || scrollHeight !== 900 || scrollWidth !== 1440) {
          mismatch ??= {cardY, chartY, card, host, canvas, scrollHeight, scrollWidth};
        }
        frame = requestAnimationFrame(sample);
      }
      sample();
      return () => { cancelAnimationFrame(frame); return mismatch; };
    }, {cardY, chartY});
    return async () => {
      assert.equal((await cards.first().boundingBox()).y - cardY, 0);
      assert.equal((await overviewChart.locator("canvas").first().boundingBox()).y - chartY, 0);
      assert.equal(await page.evaluate(() => document.documentElement.scrollHeight), 900);
      assert.equal(await monitor.evaluate(stop => stop()), undefined);
      await monitor.dispose();
    };
  }
  const period = async name => {
    await click(name);
    await button(name).and(page.locator('[aria-pressed="true"]')).waitFor();
  };
  const assertNavigation = async () => {
    assert.deepEqual(await page.locator(".sidebar nav a").allTextContents(),
      ["行情总览", "大资金动向", "标的查询", "数据控制台"]);
    assert.equal(await page.locator(".sidebar nav a:is([aria-disabled],:not([href]))").count(), 0);
  };
  const assertCopy = async () => {
    assert.doesNotMatch(await page.locator("body").innerText(), /盘后自动|试运行|股东持股明细|验收|示例数据|离线设计稿/);
    assert.equal(await page.locator('[data-status="草稿"],.data-notes').count(), 0);
    await assertNavigation();
  };
  await text("暂无本地数据");
  assert.deepEqual(calls, ["GET /api/health", "GET /api/overview"]);
  assert.deepEqual(await cards.locator(".idx-code").allTextContents(), ["000001.SH","399001.SZ","399006.SZ","000688.SH"]);
  assert.deepEqual(await cards.locator(".idx-close").allTextContents(), Array(4).fill("—"));
  assert.equal(await page.locator(".idx-spark,canvas,.nt-m-bar").count(), 0);
  assert.deepEqual(await page.locator("#pct-asof-tag,#nt-asof-tag").allTextContents(), ["—", "—"]);
  assert.equal(await pill.count(), 0);
  assert.equal(await pin.textContent(), "—");
  assert.equal((await pin.boundingBox()).height, 30);
  await text("无完整样本");
  await text("0/4 只");
  assert.ok(await button("自起点").isDisabled());
  assert.deepEqual(await page.locator(".nt-m-val").allTextContents(), Array(4).fill("—"));
  await assertCopy();
  await page.locator("#notes-toggle").check();
  await text("统一区间与均线");
  await page.locator("#notes-toggle").uncheck();
  await assertCopy();
  await click("自选");
  assert.equal(await page.locator("#pct-start").inputValue(), "");
  assert.equal(await page.locator("#pct-end").inputValue(), "");
  const checkDownload = await watchOverview();
  await click("下载数据");
  await page.locator(".ov-header .job-pill.is-active + #update-button").waitFor();
  assert.equal((await pill.boundingBox()).height, 28);
  await summary.filter({hasText:/^#\d+ 更新中 \d+\/\d+$/}).waitFor();
  await finish("已补入", true);
  await overviewChart.waitFor();
  await checkDownload();
  assert.deepEqual(await page.locator("#pct-asof-tag,#nt-asof-tag").allTextContents(), Array(2).fill("2025-01-06 收盘"));
  assert.equal(await page.locator(".idx-date").count(), 0);
  assert.equal(new Set(await page.locator("#pct-mode button").evaluateAll(nodes => nodes.map(n => n.offsetTop))).size, 1);
  assert.equal(await page.locator("#pct-start").inputValue(), "2024-01-06");
  assert.equal(await page.locator("#pct-end").inputValue(), "2025-01-06");
  await text("4/4 只");
  assert.equal(await page.locator(".nt-m-bar.up,.nt-m-bar.down").count(), 3);
  assert.equal(await page.locator("#nt-5d").textContent(), "—");
  assert.equal(await page.locator("#nt-5d").locator("..").getAttribute("title"), "有效 2/5 日");
  assert.deepEqual(calls.filter(call => call.startsWith("POST")), ["POST /api/overview/update"]);
  const checkUnchanged = await watchOverview();
  await click("更新数据");
  await finish("无新增", true);
  // 提交未被受理时没有任务号，仍在同一位置显示原因，并允许关闭。
  await page.route(origin + "/api/overview/update", route => route.fulfill({
    status:503, json:{detail:"本地服务暂时无法受理更新"},
  }), {times:1});
  await click("更新数据");
  await page.locator('.job-pill.is-warn[role="alert"]').waitFor();
  assert.equal(await pill.getAttribute("title"), "本地服务暂时无法受理更新");
  await summary.click();
  await dialog.getByText("本地服务暂时无法受理更新").waitFor();
  await dialog.getByRole("button", {name:"关闭", exact:true}).click();
  await click("关闭任务提醒");
  await checkUnchanged();
  await assertCopy();
  const response = page.waitForResponse(r => r.url().startsWith(origin + "/api/overview?"));
  await page.reload();
  const data = await (await response).json();
  await overviewChart.waitFor();
  const cockpitCanvas = await overviewChart.locator("canvas").first().elementHandle();
  const windowSpan = page.locator("#chart-window-span");
  async function verifyCards() {
    const [start, end] = (await windowSpan.innerText()).match(/\d{4}-\d\d-\d\d/g);
    for (const [sid, chart] of Object.entries(data.indices)) {
      const card = page.locator(`.idx-card[data-code="${sid}"]`);
      const rows = chart.bars.filter(b => b.date >= start && b.date <= end);
      assert.equal(await card.locator(".idx-win-chg").getAttribute("title"), `与主图同期：${start} 至 ${end}`);
      assert.equal((await card.locator("polyline").getAttribute("points")).split(" ").length, rows.length);
      const delta = (Number(rows.at(-1).close) - Number(rows[0].close)) * 100 / Number(rows[0].close);
      const shown = (await card.locator(".idx-win-chg b").textContent()).replace("−","-").replace("%","");
      assert.equal(Number(shown), Number(delta.toFixed(2)));
    }
  }
  await verifyCards();
  for (const n of ["1月", "3月", "6月"]) {
    await click(n);
    await verifyCards();
  }
  const span = await windowSpan.innerText();
  const box = await overviewChart.boundingBox();
  // 图表主体区域上下滚动不得改变日期区间。
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.4);
  await page.mouse.wheel(0, -300);
  await page.waitForTimeout(120);
  assert.equal(await windowSpan.innerText(), span, "图表主体上下滚轮不得改变日期区间");
  // 左右滑动触控板（横向滚轮）应平移可见日期区间。
  await page.mouse.wheel(-180, 0);
  await page.waitForFunction(old => document.querySelector("#chart-window-span").innerText !== old, span);
  await verifyCards();
  const pannedSpan = await windowSpan.innerText();
  // 触控板双指捏合/张开（ctrlKey + wheel）应以指针为锚点缩放日期区间。
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.4);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -100);
  await page.keyboard.up("Control");
  await page.waitForFunction(old => document.querySelector("#chart-window-span").innerText !== old, pannedSpan);
  await verifyCards();
  const pinchedSpan = await windowSpan.innerText();
  // 鼠标位于底部滑条区域滚动应缩放日期区间。
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height - 13);
  await page.mouse.wheel(0, -300);
  await page.waitForFunction(old => document.querySelector("#chart-window-span").innerText !== old, pinchedSpan);
  await verifyCards();
  await page.locator("#range-custom-label").click();
  await click("全部历史");
  await verifyCards();
  const allDates = await windowSpan.innerText();
  // 全部历史时，底部滑条左把手紧挨绘图区起点。
  await page.mouse.move(box.x + 21, box.y + box.height - 13);
  await page.mouse.down();
  await page.mouse.move(box.x + 115, box.y + box.height - 13, {steps:8});
  await page.mouse.up();
  await page.waitForFunction(old => document.querySelector("#chart-window-span").innerText !== old, allDates);
  await verifyCards();
  await page.locator("#range-custom-label").click();
  await page.getByLabel("开始日期", {exact:true}).fill("2025-01-05");
  await page.getByLabel("结束日期", {exact:true}).fill("2025-01-05");
  await click("应用区间");
  await text("所选区间暂无数据");
  await page.getByLabel("开始日期", {exact:true}).fill("2025-01-06");
  await page.getByLabel("结束日期", {exact:true}).fill("2025-01-06");
  await click("应用区间");
  assert.equal(await cards.locator(".idx-spark").count(), 0);
  assert.deepEqual(await cards.locator(".idx-win-chg b").allTextContents(), Array(4).fill("—"));
  await page.locator('#range-control button[data-range="12"]').click();
  await verifyCards();
  const initial = await overviewChart.boundingBox();
  const railText = await page.locator(".cockpit-rail").innerText();
  const dailyChanges = await cards.locator(".idx-chg").allTextContents();
  for (const dark of [false, true]) {
    if (dark) await page.locator("#theme-toggle").click();
    assert.equal(await page.locator("html").getAttribute("data-theme"), dark ? "dark" : "light");
    assert.deepEqual(await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]), [1440,900]);
    await pick(overviewChart, 0.55);
    await page.locator(".pin-tag").waitFor();
    assert.deepEqual(await overviewChart.boundingBox(), initial);
    assert.equal((await pin.boundingBox()).height, 30);
    assert.equal(await overviewChart.getAttribute("tabindex"), null);
    const pinned = await pin.innerText();
    await overviewChart.hover({position:{x:70, y:100}});
    assert.equal(await pin.innerText(), pinned);
    await page.keyboard.press("ArrowRight");
    assert.notEqual(await pin.innerText(), pinned);
    await page.keyboard.press("ArrowLeft");
    assert.equal(await pin.innerText(), pinned);
    assert.equal(await page.locator(".cockpit-rail").innerText(), railText);
    if (!dark) {
      await pick(overviewChart, 0.55);
      await page.locator(".pin-tag").waitFor({state:"hidden"});
    }
  }
  const lockedDate = (await page.locator(".pin-tag").innerText()).slice(-10);
  await click("设为起点");
  await text("锚点 (1) ▾");
  assert.equal(await cards.locator(".idx-card-anchors span:first-child").filter({hasText:"—"}).count(), 0);
  await page.keyboard.press("Escape");
  assert.deepEqual(await overviewChart.boundingBox(), initial);
  await click("3年");
  await text("近3年分位");
  await click("自起点");
  await text("自" + lockedDate.slice(2) + "起分位");
  await click("自选");
  await page.getByLabel("分位起始日期").fill("2025-01-06");
  await page.getByLabel("分位结束日期").fill("2025-01-03");
  await click("应用");
  await text("起始日期不能晚于结束日期");
  await page.getByLabel("分位起始日期").fill("2025-01-02");
  await click("应用");
  await text("自25-01-02起分位");
  await text("2日");
  await page.locator('#pct-mode button[data-pct="1y"]').click();
  await text("近1年分位");
  await period("周 K");
  await verifyCards();
  const monthlyResponse = page.waitForResponse(r => r.url().startsWith(origin + "/api/overview?") &&
    new URL(r.url()).searchParams.get("period") === "month");
  await period("月 K");
  const monthly = (await (await monthlyResponse).json()).indices["000001.SH"].bars.at(-1);
  await verifyCards();
  assert.deepEqual(await cards.locator(".idx-chg").allTextContents(), dailyChanges);
  await page.locator("#mid-layer").selectOption("index-volume");
  assert.equal(monthly.volume_unit, "手");
  await text("成交量(万手)");
  const volumeMA = (Number(monthly.volume_averages[5]) / 1e4).toLocaleString("zh-CN",
    {minimumFractionDigits: 2, maximumFractionDigits: 2});
  await text("MA5月 " + volumeMA);
  await page.locator(".ma-settings summary").click();
  await text("成交量均线");
  assert.ok(await page.getByLabel("价格 MA250月").isDisabled());
  assert.ok(await page.getByLabel("成交量 MA5月").isChecked());
  await page.keyboard.press("Escape");
  await page.locator("#nt-subchart-toggle").uncheck();
  await page.locator(".ov-chart-host.no-nt").waitFor();
  await pick(overviewChart, 0.45);
  const monthDate = (await page.locator(".pin-tag").innerText()).slice(-10);
  await click("设为高点");
  await text("锚点 (2) ▾");
  assert.ok(await cockpitCanvas.evaluate(el => el.isConnected), "选日、缩放和切周期时应复用画布");
  await page.reload();
  await text("锚点 (2) ▾");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await page.locator("#anchor-summary-label").click();
  assert.equal(await page.getByLabel("起点交易日").inputValue(), lockedDate);
  assert.equal(await page.getByLabel("高点交易日").inputValue(), monthDate);
  await page.locator("#anchor-sync-all").uncheck();
  await page.locator("#anchor-sync-all:not(:checked)").waitFor();
  await page.getByLabel("高点交易日").fill("2025-01-05");
  await text("无收盘价");
  assert.equal(await page.getByLabel("高点交易日").inputValue(), "2025-01-05");
  await page.keyboard.press("Escape");
  await cards.nth(1).click();
  await page.locator("#anchor-summary-label").click();
  assert.equal(await page.getByLabel("高点交易日").inputValue(), monthDate);
  await page.keyboard.press("Escape");
  const beforeLink = calls.filter(c => c === "GET /api/health").length;
  await nav("大资金明细 ↗");
  await page.locator("#summary-strip").filter({hasText:/有效 4\/4/}).waitFor();
  assert.equal(new URL(page.url()).search, "?page=fund-flows");
  assert.equal(calls.filter(c => c === "GET /api/health").length, beforeLink);
  await assertNavigation();
  await page.reload();
  await page.locator("#summary-strip").filter({hasText:/有效 4\/4/}).waitFor();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await page.locator("#theme-toggle").click();
  await nav("行情总览");
  await overviewChart.waitFor();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  assert.equal(await page.evaluate(() => localStorage.getItem("thewolf.theme")), "light");
  await assertNavigation();
  await page.goto("about:blank");
  await stop();
  await launch("7", join(temp,"overview"));
  await page.goto(origin);
  await text("锚点 (2) ▾");
  await text("2025-01-06");
  await page.locator("#anchor-summary-label").click();
  assert.equal(await page.getByLabel("起点交易日").inputValue(), lockedDate);
  assert.equal(await page.getByLabel("高点交易日").inputValue(), "2025-01-05");
  assert.equal(await page.locator("#anchor-sync-all").isChecked(), false);
  assert.equal(await page.locator(".idx-spark").count(), 4);
  await page.keyboard.press("Escape");
  const pendingClose = join(temp, "overview", "pending-close");
  await writeFile(pendingClose, "");
  const lagging = cards.last();
  const previousClose = await lagging.locator(".idx-close").textContent();
  const previousDay = await lagging.locator(".idx-chg").textContent();
  const checkUpdate = await watchOverview();
  await page.locator("#theme-toggle").click();
  await click("更新数据");
  const pendingPill = page.locator(".job-pill.is-muted").filter({hasText:"部分完成"});
  await pendingPill.waitFor();
  assert.equal(await pendingPill.getAttribute("title"), "来源暂无所请求区间的数据");
  await text("2025-01-07");
  assert.deepEqual(await cards.locator(".idx-date").allTextContents(), ["01-06"]);
  assert.equal(await lagging.locator(".idx-date").getAttribute("title"), "截至 2025-01-06 收盘");
  assert.equal(await lagging.locator(".idx-close").textContent(), previousClose);
  assert.equal(await lagging.locator(".idx-chg").textContent(), previousDay);
  assert.deepEqual(await page.locator("#pct-asof-tag,#nt-asof-tag").allTextContents(), Array(2).fill("2025-01-06 收盘"));
  await click("自选");
  assert.equal(await page.locator("#pct-end").getAttribute("max"), "2025-01-06");
  await page.locator('#pct-mode button[data-pct="1y"]').click();
  // 同一取数时间内保存锚点再补齐滞后指数。页头日期不变时也要更新收益。
  await lagging.click();
  await page.locator("#anchor-summary-label").click();
  await page.locator("#pop-low-date").fill("2025-01-06");
  await page.locator("#pop-low-return").getByText("0.00%", {exact:true}).waitFor();
  await page.keyboard.press("Escape");
  await cards.first().click();
  const savedReturn = lagging.locator(".idx-card-anchors b").first();
  assert.equal(await savedReturn.textContent(), "0.00%");
  await openDetails();
  await dialog.locator("p").filter({hasText:"来源暂无所请求区间的数据"}).waitFor();
  await dialog.getByRole("button", {name:"重试"}).click();
  await dialog.locator("h2").filter({hasText:/排队中|更新中/}).waitFor();
  await dialog.locator("h2").filter({hasText:"部分完成"}).waitFor();
  await dialog.locator("tbody tr").filter({hasText:"重试"}).first().waitFor();
  await rm(pendingClose);
  await dialog.getByRole("button", {name:"重试"}).click();
  await finish("已补入");
  await page.locator("#nt-asof-tag").filter({hasText:"2025-01-07 收盘"}).waitFor();
  assert.equal(await page.locator("#pct-asof-tag").textContent(), "2025-01-07 收盘");
  assert.equal(await cards.locator(".idx-date").count(), 0);
  await savedReturn.filter({hasText:"+0.22%"}).waitFor();
  await checkUpdate();
  await nav("大资金动向");
  await checkFlowPools({page, calls, click, nav, finish, database:join(temp, "overview")});
  await page.goto("about:blank");
  await stop();
  calls.length = 0;
  await launch("6", temp, "2023-10-09");
  await page.goto(origin + "/?page=fund-flows");
  await checkFlows({page, calls, click, pick, finish});
  await nav("数据控制台");
  await button("更新").first().waitFor();
  await assertNavigation();
  assert.equal(await button("更新").count(), 4);
  const consoleY = (await page.locator("#dc-main").boundingBox()).y;
  await button("更新").first().click();
  await finish("无新增");
  assert.equal((await page.locator("#dc-main").boundingBox()).y, consoleY);
  await page.getByRole("tab", {name:/更新记录/}).click();
  const history = page.locator("tr.dc-main-row").filter({hasText:"无新增"}).first();
  await history.getByRole("button", {name:"明细", exact:true}).click();
  await page.getByText(/本地已齐备零请求/).waitFor();
  await history.getByRole("button", {name:"收起", exact:true}).click();
  const succeededRec = page.locator("tr.dc-main-row").filter({hasText:"已补入"}).first();
  await succeededRec.getByRole("button", {name:"明细", exact:true}).click();
  await page.locator(".dc-sub-table").waitFor();
  assert.deepEqual(await page.locator(".dc-sub-table th").allTextContents(),
    ["标的", "资料项 / 来源", "请求范围", "状态", "说明 / 原因", "麦蕊 / 证书"]);
  await succeededRec.getByRole("button", {name:"收起", exact:true}).click();
  await page.getByRole("tab", {name:/缓存清单/}).click();
  await click("批量更新");
  const planDialog = page.getByRole("dialog", {name:"更新预览"});
  await planDialog.waitFor();
  await planDialog.getByText(/4 只/).waitFor();
  await planDialog.getByRole("button", {name:"取消", exact:true}).click();
  await planDialog.waitFor({state:"detached"});
  await nav("标的查询");
  await assertNavigation();
  const hold = join(temp, "hold-catalog");
  await writeFile(hold, "");
  const stockY = (await page.locator("#sk-main").boundingBox()).y;
  const cancelPill = pill.getByRole("button", {name:"取消", exact:true});
  const cancelRequests = () => calls.filter(s => /^POST \/api\/updates\/\d+\/cancel$/.test(s)).length;
  // 轮询失败时只重读同一笔任务，不重发写请求。
  await page.route(origin + "/api/updates/*", route => route.fulfill({
    status:503, json:{detail:"暂时无法读取任务进度"},
  }), {times:1});
  await click("更新目录");
  await page.locator('.job-pill.is-warn[role="alert"]').waitFor();
  assert.equal(await pill.getAttribute("title"), "暂时无法读取任务进度");
  assert.equal((await page.locator("#sk-main").boundingBox()).y, stockY);
  await pill.getByRole("button", {name:"重读进度"}).click();
  await summary.filter({hasText:/#\d+ 更新中/}).waitFor();
  assert.equal(calls.filter(s => s === "POST /api/catalog/update").length, 1);
  await openDetails();
  await dialog.getByRole("button", {name:"取消"}).waitFor();
  await dialog.getByRole("button", {name:"关闭"}).click();
  await openDetails();
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"detached"});
  assert.match(await summary.textContent(), /更新中/);
  assert.equal(cancelRequests(), 0);
  await cancelPill.click();
  await summary.filter({hasText:"取消中"}).waitFor();
  assert.equal(await cancelPill.count(), 0);
  assert.equal(await dialog.count(), 0);
  await rm(hold);
  await page.locator(".job-pill.is-muted").filter({hasText:"已取消"}).waitFor();
  await openDetails();
  await dialog.locator("p").filter({hasText:"用户手动取消"}).waitFor();
  await dialog.getByRole("button", {name:"清除提醒"}).click();
  assert.equal(await pill.count(), 0);
  assert.equal((await page.locator("#sk-main").boundingBox()).y, stockY);
  await writeFile(hold, "");
  await click("更新目录");
  await summary.filter({hasText:/#\d+ 更新中/}).waitFor();
  await click("更新目录");
  await summary.filter({hasText:/#\d+ 排队中/}).waitFor();
  await cancelPill.click();
  await page.locator(".job-pill.is-muted").filter({hasText:"已取消"}).waitFor();
  assert.equal(await pill.getAttribute("title"), "用户手动取消");
  await click("关闭任务提醒");
  assert.equal(await pill.count(), 0);
  await nav("数据控制台");
  await page.getByRole("tab", {name:/更新记录/}).click();
  const runningRow = page.locator("tr.dc-main-row").filter({hasText:"更新中"}).first();
  await runningRow.waitFor();
  assert.ok(await runningRow.getByRole("button", {name:"删除", exact:true}).isDisabled());
  assert.ok(await runningRow.locator('input[type="checkbox"]').isDisabled());
  await runningRow.getByRole("button", {name:"取消", exact:true}).click();
  await summary.filter({hasText:/#\d+ 取消中/}).waitFor();
  assert.equal((await page.locator("#dc-main").boundingBox()).y, consoleY);
  await rm(hold);
  await summary.filter({hasText:/#\d+ 已取消/}).waitFor();
  await openDetails();
  await dialog.locator("p").filter({hasText:"用户手动取消"}).waitFor();
  await dialog.getByRole("button", {name:"重试"}).click();
  await finish("已补入");
  assert.equal(cancelRequests(), 3);
  await nav("标的查询");
  await page.getByRole("searchbox").fill("SLKJ");
  await page.getByRole("button", {name:/示例科技/}).click();
  assert.equal(await page.locator("dialog").count(), 0);
  await click("加入自选");
  await button("取消自选").waitFor();
  await click("下载数据");
  await page.locator(".job-pill.is-warn").waitFor();
  assert.equal(await pill.getAttribute("title"), "来源连接或读取超时");
  assert.equal((await page.locator("#sk-main").boundingBox()).y, stockY);
  await openDetails();
  await dialog.locator("p").filter({hasText:"来源连接或读取超时"}).waitFor();
  await dialog.getByText(/已完成 \d+ \/ \d+ 项 · 麦蕊已发送 \d+ 次/).waitFor();
  await dialog.locator("tbody tr").filter({hasText:"来源连接或读取超时"}).first().waitFor();
  await dialog.getByRole("button", {name:"重试"}).click();
  await finish("已补入");
  // R6 单页纵览：6 格指标带、5 个吸顶锚点与全板块同页直达，无需切 Tab
  assert.equal(await page.locator(".sq-kpi-strip .sq-kpi-cell").count(), 6);
  assert.deepEqual(await page.locator(".sq-anchor-links a").allTextContents(),
    ["走势概览", "经营分析", "行业对比", "财务趋势", "估值与股息"]);
  await page.locator(".sq-kpi-val[title='10,000.00 元']").waitFor();
  const date = page.getByLabel("图表选日");
  const chart = plot("K 线");
  const canvas = await chart.locator("canvas").first().elementHandle();
  await afterStockRead(() => pick(chart, 0.25));
  const unzoomed = await date.inputValue();
  await afterStockRead(() => click("回到最新"));
  const kBox = await chart.boundingBox();
  // 图表主体上下滚动不得改变日期区间。
  await page.mouse.move(kBox.x + kBox.width * 0.5, kBox.y + kBox.height * 0.45);
  await page.mouse.wheel(0, -300);
  await afterStockRead(() => pick(chart, 0.25));
  assert.equal(await date.inputValue(), unzoomed, "K 线主体上下滚轮不得改变日期区间");
  await afterStockRead(() => click("回到最新"));
  // 底部滑条区域滚动应改变可见日期区间。
  await page.mouse.move(kBox.x + kBox.width * 0.5, kBox.y + kBox.height - 14);
  for (let i = 0; i < 4; i++) await page.mouse.wheel(0, -300);
  // 滑条中央缩放会移出最新日。回到最新要平移窗口，保留相同根数的 K 线。
  const zoomRead = await afterStockRead(() => pick(chart, 0.25));
  const tradingDays = (await zoomRead.json()).chart.bars.map(b => b.date);
  const stockWindow = page.locator("#sec-overview .sq-chart-foot .numeric");
  const [zoomStart, zoomEnd] = (await stockWindow.innerText()).match(/\d{4}-\d\d-\d\d/g);
  const zoomSpan = tradingDays.indexOf(zoomEnd) - tradingDays.indexOf(zoomStart);
  assert.ok(zoomSpan > 0 && zoomEnd < tradingDays.at(-1));
  await afterStockRead(() => click("回到最新"));
  assert.equal(await stockWindow.innerText(), "窗口：" + tradingDays.at(-1 - zoomSpan) + " 至 " + tradingDays.at(-1));
  assert.equal(await page.locator("#sec-overview .sq-pin-info strong").innerText(), "2025-01-06");
  assert.match(await page.locator("#sec-valuation .sq-card-head-left").innerText(), /最新 2025-01-06/);
  // 窗口已在末端，再次回到最新不改变同一横坐标对应的日期。
  await afterStockRead(() => pick(chart, 0.25));
  const zoomed = await date.inputValue();
  assert.notEqual(zoomed, unzoomed, "底部滑条区域滚动应实际改变可见日期区间");
  await click("设为起点");
  await text("锚点 (1) ▾");
  await afterStockRead(() => click("回到最新"));
  await afterStockRead(() => pick(chart, 0.25));
  assert.equal(await date.inputValue(), zoomed, "选日后同一横坐标应仍对应缩放后的日期");
  await click("1月");
  assert.equal(await date.inputValue(), zoomed, "预设范围内的锁日应保留");
  await afterStockRead(() => date.fill("2024-11-05"));
  await afterStockRead(() => click("1月"));
  assert.equal(await date.inputValue(), "", "切换预设应解除图外锁日");
  assert.equal(await stockWindow.innerText(), "窗口：2024-12-06 至 2025-01-06");
  assert.match(await page.locator("#sec-valuation .sq-card-head-left").innerText(), /最新 2025-01-06/);
  await afterStockRead(() => date.fill("2025-01-03"));
  await text("2025-01-03 停牌");
  // P4 回归：锁定停牌日时，估值卡必须同步显示停牌并留空，绝不回退到最新交易日
  const valLocked = await page.locator("#sec-valuation").innerText();
  assert.match(valLocked, /已锁定 2025-01-03/);
  assert.match(valLocked, /停牌/);
  assert.doesNotMatch(valLocked, /最新 2025-01-06/);
  await afterStockRead(() => date.fill("2025-01-06"));
  await page.getByText(/停牌/).waitFor({state:"detached"});
  // U2 回归：自选日期区间仅包含周末非交易日时，必须拒绝并提示，不得扩窗
  const footBefore = await page.locator("#sec-overview .sq-chart-foot").innerText();
  await page.locator("#sec-overview .range-group summary").click();
  await page.locator("#sec-overview").getByLabel("开始日期").fill("2025-01-04");
  await page.locator("#sec-overview").getByLabel("结束日期").fill("2025-01-05");
  await click("应用区间");
  await page.locator("#sec-overview").getByText("所选日期区间内无有效交易日").waitFor();
  assert.equal(await page.locator("#sec-overview .sq-chart-foot").innerText(), footBefore);
  await page.locator("#sec-overview .range-group button", {hasText:"收起"}).click();
  // B5：检查搜索框与日期框未被全局 .web input 样式撑破，搜索容器固定 30px 不被长列表挤压，且无匹配搜索时顶栏仍保留目录总数
  const inputHeights = await page.evaluate(() => [
    document.querySelector(".sq-search").getBoundingClientRect().height,
    document.querySelector(".sq-search input").getBoundingClientRect().height,
    document.querySelector(".sq-pin-date").getBoundingClientRect().height,
  ]);
  assert.equal(inputHeights[0], 30, "左栏搜索框容器高度应固定 30px 不被列表挤压");
  assert.ok(inputHeights[1] <= 28, "左栏搜索框输入框高度应贴合 30px 容器");
  assert.equal(inputHeights[2], 24, "锁日日期框高度应保持 24px");
  await page.getByRole("searchbox").fill("ZZZNOTFOUND");
  await page.getByText("未找到匹配标的").waitFor();
  assert.doesNotMatch(await page.locator(".sq-header .sq-meta").innerText(), /尚未同步/);
  await page.getByRole("button", {name:"清空搜索"}).click();
  await afterStockRead(() => click("周 K"));
  assert.ok(await canvas.evaluate(el => el.isConnected), "选日、切周期时应复用画布");
  // B1：切周 K 时窗口不得因 keepPrevious 竞态坍缩为单根 K 线
  const weekSpan = await page.locator("#sec-overview .sq-chart-foot").innerText();
  const weekMatch = weekSpan.match(/(\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})/);
  assert.ok(weekMatch && weekMatch[1] < weekMatch[2], "切换周 K 后可见窗口应跨越多个周线区间：" + weekSpan);
  // 估值历史轨迹与逐日股息率/分红送转切换（单页直接展示，无 Tab 切换）
  await click("历史轨迹");
  await plot("估值历史轨迹").waitFor();
  await click("明细");
  await text("暂无逐日股息率数据");
  await page.route(origin + "/api/stocks/000012.SZ?**", async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.dividends = [{item:"edate", kind:"dividends", as_of_date:"2024-12-31", text_value:"2025-01-02"}];
    data.dividend_summary = {
      plans: [],
      yield_series: [
        {date:"2025-01-02", close:"10.00", rolling_send_per_10:"2.00", yield_pct:"2.00", ex_events:["2024年报"]},
        {date:"2025-01-06", close:"10.20", rolling_send_per_10:"2.00", yield_pct:"1.96", ex_events:[]},
      ],
      latest_yield_pct: "1.96",
      latest_rolling_send_per_10: "2.00",
      latest_date: "2025-01-06",
    };
    await route.fulfill({response, json:data});
  }, {times:1});
  await afterStockRead(() => click("日 K"));
  await plot("逐日股息率折线图").waitFor();
  await page.getByRole("button", {name:/^分红送转/}).click();
  await text("股权登记日");
  await button("更新数据").waitFor();
  await page.getByRole("searchbox").fill("600123");
  await page.getByRole("button", {name:/仅目录/}).click();
  await button("下载数据").waitFor();
  assert.equal(await chart.count(), 0, "切换标的不能带出上一只股票的图");
  await text("尚未下载「仅目录」本地研究资料");
  await page.getByRole("searchbox").fill("510123");
  await page.getByRole("button", {name:/合成基金510123/}).click();
  await text("尚未下载「合成基金510123」本地 ETF 资料");
  await click("下载数据");
  await finish("已补入");
  await text("2.100");
  // ETF 单页 5 锚点直达，基金档案同页可见且不含个股下载范围勾选项
  assert.deepEqual(await page.locator(".sq-anchor-links a").allTextContents(),
    ["行情与申赎", "投资组合", "跟踪表现", "持有人与公告", "基金档案"]);
  assert.equal(await page.locator(".sq-header input[type='checkbox']").count(), 1); // 仅数据说明开关
  assert.equal(calls.filter(url => url.endsWith("/reports")).length, 0);
  await text("合成管理人");
  const etfOverview = page.locator("#etf-overview");
  const navLegend = await etfOverview.locator(".sq-ma-strip").innerText();
  assert.match(navLegend, /仅绘 CNY/);
  assert.doesNotMatch(navLegend, /右轴|左轴/);
  await etfOverview.locator("details.sq-fold summary").click();
  await etfOverview.locator("tbody tr").filter({hasText:"0.2800 USD"}).click();
  assert.match(await etfOverview.locator(".sq-pin-info").innerText(), /0\.2800 USD/);
  await etfOverview.getByRole("button", {name:"1月", exact:true}).click();
  assert.equal(await etfOverview.locator("tbody tr.selected").count(), 1);
  await etfOverview.locator(".range-group summary").click();
  await etfOverview.getByLabel("开始日期").fill("2025-01-06");
  await etfOverview.getByRole("button", {name:"应用区间"}).click();
  assert.equal(await etfOverview.locator("tbody tr.selected").count(), 0);
  assert.equal(await etfOverview.locator(".sq-pin-info strong").innerText(), "2025-01-06");
  await etfOverview.locator("details.sq-fold summary").click();
  await click("加载报告");
  await finish("无新增");
  assert.ok(calls.includes("POST /api/etfs/510123.SH/reports"));
  await nav("大资金动向");
  await page.locator("#summary-strip").filter({hasText:/有效 4\/4/}).waitFor();
  await click("加载报告");
  await finish("无新增");
  assert.ok(calls.includes("POST /api/flows/reports"));
  await nav("数据控制台");
  await text("麦蕊证书额度");
  await page.locator(".dc-cal-popover summary").first().click();
  // B2 回归：确认证书表容器未纵向裁切浮层校准面板。
  const calOverflow = await page.evaluate(() => getComputedStyle(document.querySelector(".dc-cert-wrap")).overflowY);
  assert.equal(calOverflow, "visible", "证书容器不得在桌面端触发 overflow-y 裁剪校准浮层");
  const calPanelBox = await page.locator(".dc-cal-popover[open] .dc-popover-panel").boundingBox();
  const calSaveBox = await page.getByRole("button", {name:"保存校准", exact:true}).boundingBox();
  assert.ok(calPanelBox && calSaveBox && calSaveBox.y + calSaveBox.height <= calPanelBox.y + calPanelBox.height + 2);
  await page.getByLabel("甲实际已用").fill("1");
  await click("保存校准");
  await page.getByLabel("甲实际已用").waitFor({state:"hidden"});
  await toast.click();
  await toast.waitFor({state:"detached"});
  await click("5 年");
  await page.locator('button[aria-pressed="true"]').filter({hasText:"5 年"}).waitFor();
  await toast.click();
  await toast.waitFor({state:"detached"});
  await click("3 年");
  await page.locator('button[aria-pressed="true"]').filter({hasText:"3 年"}).waitFor();
  await toast.click();
  await toast.waitFor({state:"detached"});
  // 展开缓存覆盖矩阵并从行内「记录」直达更新记录按代码检索 + 单条与批量删除
  const slkjRow = page.locator("tr.dc-main-row").filter({hasText:"000012.SZ"});
  await slkjRow.getByRole("button", {name:/示例科技/}).click();
  await page.locator(".dc-coverage-grid").waitFor();
  await page.getByRole("button", {name:"查看该标的更新记录 →"}).click();
  await page.getByLabel("搜索更新记录").waitFor();
  assert.equal(await page.getByLabel("搜索更新记录").inputValue(), "000012.SZ");
  await page.locator(".dc-search-banner").filter({hasText:"000012.SZ"}).waitFor();
  await page.getByRole("button", {name:"清空记录搜索"}).click();
  const totalBeforeDel = await page.locator("tr.dc-main-row").count();
  assert.ok(totalBeforeDel >= 3, "删除前应有至少 3 条更新记录");
  // 单条两步安全删除
  const firstRec = page.locator("tr.dc-main-row").first();
  await firstRec.getByRole("button", {name:"删除", exact:true}).click();
  await firstRec.getByRole("button", {name:"确认删除", exact:true}).click();
  await toast.filter({hasText:"已删除 1 条更新日志"}).waitFor();
  await toast.click();
  await toast.waitFor({state:"detached"});
  assert.equal(await page.locator("tr.dc-main-row").count(), totalBeforeDel - 1);
  // 多选批量删除
  await page.locator('tr.dc-main-row input[type="checkbox"]').nth(0).check();
  await page.locator('tr.dc-main-row input[type="checkbox"]').nth(1).check();
  await page.locator(".dc-batch-bar").getByRole("button", {name:"批量删除所选"}).click();
  const delDialog = page.getByRole("dialog", {name:"确认删除更新记录"});
  await delDialog.waitFor();
  await delDialog.getByRole("button", {name:"确认删除", exact:true}).click();
  await delDialog.waitFor({state:"detached"});
  await toast.filter({hasText:"已删除 2 条更新日志"}).waitFor();
  await toast.click();
  await toast.waitFor({state:"detached"});
  assert.equal(await page.locator("tr.dc-main-row").count(), totalBeforeDel - 3);
  assert.doesNotMatch(await page.locator("body").innerText(), /盘后自动|试运行|股东持股明细|验收/);
  await page.goto("about:blank");
  await stop();
  await launch("7", temp, "2023-10-09");
  await page.goto(origin + "/?page=stock-query");
  await click("自选");
  await page.getByRole("button", {name:/示例科技.*2025-01-06/}).waitFor();
  await click("最近浏览");
  await page.getByRole("button", {name:/合成基金510123/}).waitFor();
  await nav("数据控制台");
  await click("批量更新");
  const batchDialog = page.getByRole("dialog", {name:"更新预览"});
  await batchDialog.waitFor();
  await batchDialog.getByText(/6 只/).waitFor();
  await batchDialog.getByRole("button", {name:"确认更新", exact:true}).click();
  await finish("已补入");
  // 验证按 6 位股票代码穿透搜索刚完成的批量更新任务并命中子分项
  await page.getByRole("tab", {name:/更新记录/}).waitFor();
  await page.getByLabel("搜索更新记录").fill("000012");
  await page.locator(".dc-code-chip.is-hit").filter({hasText:"000012.SZ"}).first().waitFor();
  await page.locator(".dc-sub-table tbody tr.is-hit-row").filter({hasText:"000012.SZ"}).first().waitFor();
  await nav("标的查询");
  await click("自选");
  await page.getByRole("button", {name:/示例科技.*2025-01-07/}).waitFor();
  assert.deepEqual(errors, []);
  console.log("已通过四页导航与主题、总览双主题 1440×900 单屏、下载与更新逐帧零位移、盘后错峰日期、胶囊与自动轻提示、轮询重读、七列明细、排队和运行中取消、失败与重试、更新记录、缩放与四卡、万手均线、锁定与锚点、分位日期回填、四页空库、停牌标记、股权登记日、切换标的、独立报告、额度与年限、重启复用和跨日批量增量检查。");
  console.log("大资金动向通过 1440×800 和 1340×800 双主题、无目录下载、择池与首页绑定、图表手势和锁定、休市大事与标星撤销、月份联动、12 列核对表与单只详情跳转检查。");
} finally {
  await browser?.close();
  await stop();
  await rm(temp, {recursive:true, force:true});
}
