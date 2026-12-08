/** 在隔离服务上核对正式页面。仅向同一个本机前后端发请求。 */
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const { chromium } = await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE, "index.mjs")));
const origin = process.env.WOLF_UI_ORIGIN;
const backend = process.env.WOLF_CONSOLE_BACKEND;
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(backend, /^http:\/\/127\.0\.0\.1:\d+$/);

const browser = await chromium.launch({ executablePath: process.env.WOLF_BROWSER_EXECUTABLE, chromiumSandbox: true });
try {
  const page = await browser.newPage({ viewport: { width: 1330, height: 850 } });
  const problems = [];
  const requests = [];
  page.on("pageerror", error => problems.push(error.message));
  await page.route("**/*", route => {
    const request = route.request();
    const url = new URL(request.url());
    if ([origin, backend].includes(url.origin)) {
      requests.push([request.method(), url.pathname]);
      return route.continue();
    }
    problems.push("非隔离请求 " + url.origin);
    return route.abort();
  });
  await page.goto(origin + "/?page=data-console");
  await page.getByRole("heading", { name: "数据控制台", exact: true }).waitFor();
  await page.getByText("本地数据占用", { exact: true }).waitFor();
  const stock = page.getByRole("row").filter({ hasText: "澄野储能" });
  await stock.getByRole("button", { name: "待补 1 项" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText("2026-11-30、2026-12-03", { exact: true }).waitFor();
  assert.equal(Math.round((await dialog.boundingBox()).width), 560);
  await dialog.getByRole("button", { name: "关闭" }).click();
  await stock.getByRole("button", { name: "更新", exact: true }).click();
  assert.equal(await dialog.getByRole("radio", { name: "日常补缺" }).isChecked(), true);
  await dialog.getByText("更早待补", { exact: false }).waitFor();
  await dialog.getByRole("radio", { name: "补齐历史" }).check();
  await dialog.getByText(/2023-12-04 至 2026-12-03/).waitFor();
  assert.equal(await dialog.getByText("更早待补", { exact: false }).count(), 0);
  await dialog.getByRole("button", { name: "取消" }).click();

  const fund = page.getByRole("row").filter({ hasText: "临江科技ETF" });
  await fund.getByRole("button", { name: "待补 2 项" }).click();
  await dialog.getByText("2026 三季报（期末 2026-09-30）").waitFor();
  await dialog.getByRole("button", { name: "关闭" }).click();

  const search = page.getByRole("searchbox", { name: "搜索名称或代码" });
  await search.fill("临江");
  await page.getByRole("button", { name: "更新全部已缓存标的", exact: true }).click();
  await dialog.getByText("8 只", { exact: true }).waitFor();
  await dialog.getByText("0 次", { exact: true }).waitFor();
  await dialog.getByLabel("股票财报").check();
  await dialog.getByText("26 次", { exact: true }).waitFor();
  await dialog.getByText("24 次", { exact: true }).waitFor();
  await dialog.getByText(/本次证书可用额度不足/).waitFor();
  await dialog.getByRole("button", { name: "取消" }).click();
  assert.equal(await search.inputValue(), "临江");
  assert.equal(requests.filter(([method]) => method === "POST").length, 0);

  await page.setViewportSize({ width: 320, height: 680 });
  await fund.getByRole("button", { name: "待补 2 项" }).click();
  await dialog.getByText("2026 三季报（期末 2026-09-30）").waitFor();
  assert.ok((await dialog.boundingBox()).width < 320);
  await dialog.getByRole("button", { name: "关闭" }).click();
  await page.getByRole("button", { name: "深色模式" }).click();
  assert.equal(await page.locator(".dc-app").getAttribute("data-theme"), "dark");
  await page.setViewportSize({ width: 1330, height: 850 });

  await fund.getByRole("button", { name: "更新", exact: true }).click();
  await dialog.getByLabel("ETF 净值").uncheck();
  await dialog.getByLabel("ETF 持仓").uncheck();
  await dialog.getByText("1 只", { exact: true }).waitFor();
  await dialog.getByRole("button", { name: "开始更新" }).click();
  await page.getByText("隔离来源暂未返回份额").waitFor();
  await page.getByRole("button", { name: "只重试未完成项", exact: true }).click();
  await page.getByText("已补 2026-12-03", { exact: true }).waitFor();
  await page.getByRole("button", { name: "缓存清单" }).click();
  await fund.getByRole("button", { name: "待补 1 项" }).click();
  await dialog.getByText("ETF 持仓", { exact: true }).waitFor();
  assert.equal(await dialog.getByText("ETF 份额", { exact: true }).count(), 0);
  assert.equal(requests.filter(([method]) => method === "POST").length, 2);
  assert.deepEqual(problems, []);
  console.log("正式 React 页面与隔离服务：四个定稿样例、560px 与窄屏、深色、部分失败、重试、清单同步通过");
} finally {
  await browser.close();
}
