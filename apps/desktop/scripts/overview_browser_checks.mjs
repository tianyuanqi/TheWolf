/** 只检查真实渲染与读请求，页面不需要为浏览器回放添加提示文案。 */
import assert from "node:assert/strict";

export function overviewChecks(page) {
  const table = page.locator(".metric-table tbody");
  const row = name => table.locator("tr").filter({has:page.getByRole("button",{name:new RegExp(name)})});
  const loaded = () => page.locator('#detail-section[data-state="connected"][aria-busy=false]').waitFor({timeout:90000});
  const chart = page.locator("#detail-chart");
  const readout = page.locator("#chart-readout");
  const activity = readout.locator("strong").last();
  const date = readout.locator(":scope > .numeric").first();
  const averages = page.locator("#overview-ma-readout .ma-readout-row").last();
  const waitDetail = async () => {
    await loaded();
    await page.locator("#detail-chart[data-activity] canvas").waitFor({timeout:90000});
  };
  const waitDate = (name, day) => page.waitForFunction(([name,day]) =>
    [...document.querySelectorAll(".metric-table tbody tr")].some(row =>
      row.querySelector("button")?.textContent.includes(name) && row.dataset.asOf===day),[name,day],{timeout:120000});
  const refresh = async (reconnect = false) => {
    const ready = page.waitForResponse(r => r.url().endsWith("/api/storage/versions") && r.status()===200);
    if (reconnect) await page.evaluate(() => window.dispatchEvent(new Event("online")));
    else await page.locator(".sidebar a[aria-current]").click();
    await ready;
    await loaded();
  };
  const silent = async () => {
    assert.equal(await page.locator('[role="alert"]:visible, .toast:visible').count(), 0);
    assert.doesNotMatch(await page.locator("body").innerText(), /暂无数据|读取失败|未就绪|版本核对失败|正在读取|请先下载|重新连接服务/);
  };
  return {table,row,chart,readout,activity,date,averages,loaded,waitDetail,waitDate,refresh,silent};
}
