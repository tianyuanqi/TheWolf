import assert from "node:assert/strict";
import { rm, writeFile } from "node:fs/promises";
import { join } from "node:path";

/** 复用已经下载了三市与四大指数的总览临时库，目录和池配置都从页面操作。 */
export async function checkFlowPools({page, calls, click, nav, finish, database}) {
  const el = selector => page.locator(selector);
  await el("#summary-strip").filter({hasText:"有效 4/4"}).waitFor();
  const share = await el(".ff-sum-cell").nth(1).locator(".ff-sum-tag").innerText();
  assert.match(share, /^占三市 [\d.]+%$/, "前 20 日样本不足时仅展示当日比重");
  const start = calls.length;
  await click("管理池子");
  assert.ok(await page.getByRole("button", {name:"删除此池"}).isDisabled());
  // 让任务停在已受理、来源尚未返回的阶段，确认弹窗与页头跟踪同一笔更新。
  const hold = join(database, "hold-catalog"), timeout = join(database, "timeout-etf-catalog");
  const dialog = page.getByRole("dialog", {name:"管理观察池"});
  const update = dialog.locator(".ff-mgr-catalog-head button");
  const top = (await el(".ff-chart-host").boundingBox()).y;
  await writeFile(hold, "");
  await writeFile(timeout, "");
  const accepted = page.waitForResponse(r => r.url().endsWith("/api/catalog/update"));
  await click("更新 ETF 目录");
  assert.equal((await accepted).status(), 202);
  await el(".job-summary").filter({hasText:"更新中"}).waitFor();
  assert.equal(await update.innerText(), "更新中…");
  assert.ok(await update.isDisabled());
  assert.equal((await el(".ff-chart-host").boundingBox()).y, top);
  await rm(hold);
  const alert = dialog.getByRole("alert");
  await alert.filter({hasText:"来源连接或读取超时"}).waitFor();
  assert.equal(await alert.innerText(), await el(".job-pill").getAttribute("title"));
  assert.ok(await update.isEnabled());
  await rm(timeout);
  const request = page.waitForRequest(r => r.url().endsWith("/api/catalog/update"));
  await click("更新 ETF 目录");
  assert.deepEqual((await request).postDataJSON(), {kind:"etf"});
  await finish("已补入", true);
  assert.equal(await alert.count(), 0);
  assert.equal((await el(".ff-chart-host").boundingBox()).y, top);
  await el('[data-toggle-sid="159123.SZ"]').waitFor();
  await el("#mgr-new-pool-name").fill("临时池");
  await click("新建");
  await el(".ff-mgr-pool-btn.active").filter({hasText:"临时池"}).waitFor();
  await el("#mgr-edit-name").fill("合成双市场");
  await el("#mgr-edit-name").press("Enter");
  for (const sid of ["159123.SZ", "510300.SH"]) {
    await el("#mgr-search").fill(sid.slice(0, 6));
    const box = el('[data-toggle-sid="' + sid + '"]');
    await box.click();
    await el('[data-toggle-sid="' + sid + '"]:checked').waitFor();
  }
  await click("设为首页绑定池");
  await el(".ff-mgr-pool-btn.active .ff-home-pill").waitFor();
  await click("关闭并查看");
  await el("#summary-strip").filter({hasText:"有效 1/2"}).waitFor();
  assert.equal(await el("#pool-select option:checked").textContent(), "合成双市场 (2只)");
  assert.equal(await el("#update-pool-btn").innerText(), "补齐数据");
  assert.equal(await el(".ff-mr-item").last().getAttribute("data-select-sid"), "159123.SZ");
  await el(".ff-mr-item").last().click();
  await el(".ff-chart-empty").filter({hasText:"当前标的尚未下载"}).waitFor();
  await el("#pool-total-btn").click();
  await nav("行情总览");
  await el("#nt-valid").filter({hasText:"1/2 只"}).waitFor();
  assert.deepEqual((await el(".nt-m-name small").allTextContents()).sort(), ["159123", "510300"]);
  await nav("大资金动向");
  await el("#summary-strip").filter({hasText:"有效 1/2"}).waitFor();
  await el("#main-chart").click({position:{x:(await el("#main-chart").boundingBox()).width - 38, y:80}});
  const locked = await el("#pin-info .pin-tag").textContent();
  await el("#pool-select").selectOption({label:"国家队核心宽基 (4只)"});
  await el("#summary-strip").filter({hasText:"有效 4/4"}).waitFor();
  assert.equal(await el("#pin-info .pin-tag").textContent(), locked);
  assert.deepEqual(calls.slice(start).filter(s => /^POST .*\/(update|reports)$/.test(s)),
    ["POST /api/catalog/update", "POST /api/catalog/update"], "只提交首次目录更新与手动重试");
}

async function checkWindow(page, click, chart) {
  const span = page.locator("#chart-window-span");
  const box = await chart.boundingBox();
  const x = box.x + box.width * .5, slider = box.y + box.height - 13;
  const changed = async action => {
    const before = await span.innerText();
    await action();
    await page.waitForFunction(old => document.querySelector("#chart-window-span").innerText !== old, before);
  };
  await page.locator('#range-control [data-range="6"]').click();
  const before = await span.innerText();
  await page.mouse.move(x, box.y + box.height * .4);
  await page.mouse.wheel(0, -300);
  await page.waitForTimeout(120);
  assert.equal(await span.innerText(), before);
  await changed(() => page.mouse.wheel(-140, 0));
  await page.keyboard.down("Control");
  await changed(() => page.mouse.wheel(0, -100));
  await page.keyboard.up("Control");
  await page.mouse.move(x, slider);
  await changed(() => page.mouse.wheel(0, -250));
  await page.locator("#range-custom-label").click();
  await page.locator("#range-start").fill("2025-01-06");
  await page.locator("#range-end").fill("2025-01-05");
  await click("应用区间");
  await page.getByText("起始日期不能晚于结束日期", {exact:true}).waitFor();
  await click("全部历史");
  await changed(async () => {
    // 滑条距左 32px，手柄中心在轨道内侧 3px。
    await page.mouse.move(box.x + 35, slider);
    await page.mouse.down();
    await page.mouse.move(box.x + 110, slider, {steps:8});
    await page.mouse.up();
  });
  await click("1年");
  await span.filter({hasText:"2024-01-08 至 2025-01-06"}).waitFor();
}

async function checkOlderEventYear(page, click) {
  const el = selector => page.locator(selector);
  await el("#events-title").filter({hasText:"2025年 · 0 条"}).waitFor();
  // 只有往年记录时，默认年份和「最新」都应跟随大事记，独立于 2025 年的行情。
  for (const month of ["02","03","04","06","08","10","12"]) {
    const response = await page.request.post(new URL("/api/market-events", page.url()).href, {data:{
      event_date:"2024-" + month + "-01", title:month + " 月合成记录", tag:"市场观察",
    }});
    assert.ok(response.ok());
  }
  await page.reload();
  const latest = el("#events-title").filter({hasText:"2024年 · 7 条"});
  await latest.waitFor();
  await click("下一年");
  await el(".ff-event-empty").waitFor();
  await click("最新");
  await latest.waitFor();
  await el('[data-month-ym="2024-02"]').click();
  await page.waitForFunction(() => document.querySelector("#event-list").scrollTop > 0);
  await click("最新");
  await el('[data-month-ym="2024-12"].active').waitFor();
  assert.equal(await el("#event-list").evaluate(list => list.scrollTop), 0);
}

async function checkEvents(page, click) {
  const el = selector => page.locator(selector);
  await click("+ 记大事");
  await el("#ev-date").fill("2025-01-05");
  await el("#ev-title").fill("周末的政策记录");
  await el("#ev-url").fill("javascript:alert(1)");
  await click("保存大事记");
  await el("#event-form [role=alert]").waitFor();
  await el("#ev-url").fill("https://example.invalid/notice");
  await el("#ev-note").fill("合成的休市日记录");
  await click("保存大事记");
  const card = el(".ff-event-card").filter({hasText:"周末的政策记录"});
  await card.locator(".ff-event-foot").filter({hasText:"休市 · 顺延至 2025-01-06"}).waitFor();
  assert.equal(await card.locator("a").getAttribute("href"), "https://example.invalid/notice");
  const marker = el('.ff-marker[data-event-date="2025-01-06"]');
  await marker.waitFor();
  await card.locator(".star-btn").click();
  await card.locator('.star-btn[aria-pressed="true"]').waitFor();
  await card.locator(".ff-event-title").click();
  await el("#pin-info .pin-tag").filter({hasText:"2025-01-06"}).waitFor();
  await el(".ff-toolbar-right select").last().selectOption("none");
  assert.equal(await el(".ff-marker").count(), 0);
  await el(".ff-toolbar-right select").last().selectOption("starred");
  assert.equal(await el(".ff-marker").count(), 1);
  await click("上一年");
  await el('[data-month-ym="2024-02"]').click();
  await page.waitForFunction(() => {
    const list = document.querySelector("#event-list");
    return list.scrollTop > 0 && list.scrollHeight - list.clientHeight - list.scrollTop < 2;
  });
  await el('[data-month-ym="2024-02"].active').waitFor();
  await el("#event-list").hover();
  await page.mouse.wheel(0, -1300);
  await el('[data-month-ym="2024-12"].active').waitFor();
  await click("图区间");
  await el('#range-control [data-range="1"]').click();
  await el(".ff-event-empty").waitFor();
  await click("全年");
  await click("1年");
  await marker.click();
  await page.getByRole("dialog", {name:"大事记详情"}).filter({hasText:"2025-01-06 关联大事"}).waitFor();
  await click("关闭");
  await card.locator(".ff-icon-btn").filter({hasText:"编辑"}).click();
  await el("#ev-note").fill("编辑后保留的备注");
  await click("保存大事记");
  await card.filter({hasText:"编辑后保留的备注"}).waitFor();
  await click("删除");
  await card.waitFor({state:"detached"});
  await click("撤销");
  await card.filter({hasText:"编辑后保留的备注"}).waitFor();
  await card.locator('.star-btn[aria-pressed="true"]').waitFor();
  await click("市场观察");
  await el(".ff-event-empty").waitFor();
  await click("全部");
  await click("★ 仅标星");
  await card.waitFor();
  await marker.waitFor();
}

async function layout(page, width, dark) {
  await page.setViewportSize({width, height:800});
  const toggle = page.locator("#theme-toggle");
  if (await toggle.getAttribute("aria-pressed") !== String(dark)) await toggle.click();
  await page.locator(dark ? "html[data-theme=dark]" : "html[data-theme=light]").waitFor();
  const state = await page.evaluate(async () => {
    await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    const box = s => document.querySelector(s).getBoundingClientRect();
    const clipped = [...document.querySelectorAll(".ff-header,.ff-toolbar,.ff-pin-info,.ff-pin-bar,.ff-tag-filters,.ff-event-top,.ff-sum-sub")]
      .filter(el => el.scrollWidth > el.clientWidth).map(el => el.className);
    const tags = [...document.querySelectorAll(".ff-tag-pill")].map(el => el.offsetTop);
    return [document.documentElement.scrollWidth, document.documentElement.scrollHeight, box("#pin-bar").height,
      box(".ff-member-rail").width, box(".ff-events-column").width, tags.length, new Set(tags).size, clipped];
  });
  assert.deepEqual(state, [width, 800, 28, 224, 320, 6, 1, []]);
}

/** 从无目录、无日值的另一份临时库开始，覆盖新工作台与标的查询跳转。 */
export async function checkFlows({page, calls, click, pick, finish}) {
  const el = selector => page.locator(selector);
  const rail = el(".ff-mr-item"), strip = el("#summary-strip"), chart = el("#main-chart");
  await strip.filter({hasText:"有效 0/4"}).waitFor();
  assert.equal(await el("#pool-select option:checked").textContent(), "国家队核心宽基 (4只)");
  assert.equal(await rail.filter({hasText:"未下载"}).count(), 4);
  assert.equal(await el(".ff-chart-empty").innerText(), "暂无本地数据");
  assert.equal(await el(".topbar,#job-bar,#audit-details[open]").count(), 0);
  assert.doesNotMatch(await el("body").innerText(), /示例数据|离线设计稿|盘后自动|试运行|股东持股明细|验收/);
  await layout(page, 1440, false);
  const top = () => el(".ff-chart-host").evaluate(el => el.getBoundingClientRect().top);
  const y = await top();
  await click("下载数据");
  await el(".ff-header .top-actions > .job-pill.is-active:first-child").waitFor();
  assert.equal(await top(), y);
  await finish("已补入");
  await strip.filter({hasText:"有效 4/4"}).waitFor();
  assert.equal(await top(), y);
  assert.deepEqual(calls.filter(s => s.startsWith("POST ")), ["POST /api/flows/update"]);
  assert.equal(await el("#as-of").textContent(), "2025-01-06");
  assert.equal(await el("#update-pool-btn").innerText(), "更新数据");
  assert.equal(await el(".ff-mt-hot").count(), 4);
  assert.equal(await rail.first().getAttribute("data-select-sid"), "512100.SH");
  for (const selector of [".ff-sum-val", ".ff-pt-val", "#audit-summary-meta strong"]) {
    assert.equal(await el(selector).first().textContent(), "−8.00亿");
  }
  assert.match(await el("#pin-info").innerText(), /−8.00亿/);
  await checkOlderEventYear(page, click);
  const canvas = await chart.locator("canvas").first().elementHandle();
  for (const n of [5,20,60]) {
    await click(n + "日");
    assert.equal(await rail.filter({hasText:n + "/" + n + "日"}).count(), 4);
  }
  await click("机构");
  assert.equal(await rail.filter({hasText:"未加载"}).count(), 4);
  await click("当日");
  await el('[aria-label="观察池副图指标"]').selectOption("index-000001.SH");
  await el("#chart-legend").filter({hasText:"上证"}).waitFor();
  await el('[aria-label="观察池副图指标"]').selectOption("turnover-share");
  await pick(chart, .55);
  const date = el("#pin-info .pin-tag");
  const locked = await date.textContent();
  await page.keyboard.press("ArrowLeft");
  assert.notEqual(await date.textContent(), locked);
  await page.keyboard.press("ArrowRight");
  assert.equal(await date.textContent(), locked);
  assert.equal(await top(), y);
  await page.keyboard.press("Escape");
  await el('#pin-bar[data-pinned="false"]').waitFor();
  await checkWindow(page, click, chart);
  await checkEvents(page, click);
  assert.equal(await top(), y);
  await rail.first().click();
  await el("#chart-legend").filter({hasText:"总份额"}).waitFor();
  assert.equal(await page.evaluate(() => scrollY), 0);
  assert.match(await date.textContent(), /2025-01-06/);
  for (const layer of ["turnover","premium","diff","flow"]) await el('[aria-label="单只副图指标"]').selectOption(layer);
  for (const width of [1340,1440]) {
    for (const dark of [true,false]) await layout(page, width, dark);
  }
  await el("#pool-total-btn").click();
  await el("#chart-legend").filter({hasText:"区间累计"}).waitFor();
  assert.match(await date.textContent(), /2025-01-06/);
  assert.ok(await canvas.evaluate(c => c.isConnected), "切换、锁定和缩放应复用画布");
  await el(".ff-audit-summary").click();
  assert.equal(await el(".ff-audit-table thead th").count(), 12);
  assert.equal(await el("#audit-tbody tr").count(), 4);
  assert.match(await el("#audit-date-meta").textContent(), /已锁定 2025-01-06/);
  const row = el("#audit-tbody tr").first();
  assert.equal(await row.getAttribute("data-select-sid"), "512100.SH");
  assert.equal(await row.locator("td").nth(9).textContent(), await rail.first().locator(".ff-mr-num").textContent());
  await row.locator(".ff-row-link").click();
  await el("#sk-main .sq-kpi-strip.etf-5").waitFor();
  assert.equal(new URL(page.url()).search, "?page=stock-query");
  assert.match(await el("#sk-main").innerText(), /512100\.SH/);
  assert.ok(calls.includes("GET /api/etfs/512100.SH"));
  await page.setViewportSize({width:1440,height:900});
}
