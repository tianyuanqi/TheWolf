/* 离线原型交互自检；依赖已安装的 Playwright，由环境变量指定，不安装环境。 */
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.WOLF_PLAYWRIGHT_MODULE || 'playwright');
const { execFileSync } = require('node:child_process');
const design = path.resolve(__dirname, '..');
const evidence = path.resolve(process.argv[2]);
fs.mkdirSync(evidence, { recursive: true });
const profile = fs.mkdtempSync(path.join(evidence, 'browser-profile-'));
const report = { tests: [], errors: [], externalRequests: [], pids: [], screenshots: [], cleanup: null };
let context;
function passed(name) { report.tests.push(name); console.log('PASS ' + name); }
(async () => {
  fs.writeFileSync(path.join(evidence, 'processes-before.txt'), execFileSync('ps', ['-axo', 'pid=,ppid=,comm=']));
  context = await chromium.launchPersistentContext(profile, { headless: true, executablePath: process.env.WOLF_BROWSER_EXECUTABLE || undefined, viewport: { width: 1440, height: 1100 }, colorScheme: 'light', offline: true, reducedMotion: 'reduce' });
  const cdp = await context.browser().newBrowserCDPSession();
  report.pids = (await cdp.send('SystemInfo.getProcessInfo')).processInfo.map(item => item.id);
  const page = context.pages()[0];
  page.on('pageerror', error => report.errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
  page.on('request', request => { if (/^https?:/.test(request.url())) report.externalRequests.push(request.url()); });
  await page.goto(pathToFileURL(path.join(design, 'market/fund-flows.html')).href);
  await page.locator('#member-rows tr').first().waitFor();
  const fixture = await page.evaluate(() => ({ config: window.WolfFundPoolConfig, date: window.WolfMock.fundPools[0].asOf }));
  const draft = fixture.config.scenarios.find(item => item.id === fixture.config.initialScenario);
  assert.equal(await page.locator('#scenario').inputValue(), draft.id);
  assert.equal(await page.locator('#replay-mode, [data-mode]').count(), 0);
  assert.equal(await page.locator('#mode-description').innerText(), '按当前观察池回算历史（事后结果）');
  assert.equal(await page.locator('#signal-history, [data-module="fund-flows.12"]').count(), 0);
  const draftMembers = draft.versions[0].members.map(id => fixture.config.members.find(item => item.id === id));
  assert.equal(draftMembers.length, 4);
  assert.equal(draftMembers.filter(item => item.draft).length, 3);
  assert.equal(await page.locator('#member-rows tr').count(), 4);
  const holdersOpen = page.locator('#holders-open');
  assert.equal(await page.getByRole('button', { name: /股东持股明细/ }).count(), 1);
  await page.locator('#single-chart').focus();
  await page.keyboard.press('Home');
  const firstSingleReadout = await page.locator('#single-readout').innerText();
  await page.keyboard.press('End');
  assert.notEqual(await page.locator('#single-readout').innerText(), firstSingleReadout);
  assert.equal(await holdersOpen.isEnabled(), true);
  async function checkSingleFlows() {
    const result = await page.evaluate(() => {
      const config = window.WolfFundPoolConfig;
      const scenario = config.scenarios.find(item => item.id === document.getElementById('scenario').value);
      const pool = window.WolfMock.fundPools.find(item => item.id === scenario.id);
      const fundId = document.querySelector('#member-rows .selected').dataset.memberId;
      const model = window.WolfFundMath.createModel(config, scenario, pool);
      const rows = model.rows.get(fundId).filter(row => row.date <= document.getElementById('observation-date').value);
      return [rows.at(-1)?.flow, ...[5, 20, 60].map(days => {
        const selected = rows.slice(-days);
        return selected.length === days && selected.every(row => Number.isFinite(row.flow)) ? selected.reduce((sum, row) => sum + row.flow, 0) : null;
      })];
    });
    const format = value => { if (!Number.isFinite(value)) return '—'; const large = Math.abs(value) >= 1e8; return (value > 0 ? '+' : value < 0 ? '−' : '') + Math.abs(value / (large ? 1e8 : 1e4)).toFixed(2) + (large ? '亿元' : '万元'); };
    assert.deepEqual(await page.locator('#single-metrics > div > span').allTextContents(), ['总份额', '份额日变化', '同日单位净值', '资金净流入']);
    const actual = [await page.locator('#single-metrics > div').last().locator('strong').innerText(), ...await page.locator('#single-flow-totals b').allTextContents()];
    assert.deepEqual(actual.map(text => text.replaceAll(/\s/g, '')), result.map(format));
    assert.deepEqual(await page.locator('#single-flow-totals > span > span').allTextContents(), ['5日净流入', '20日净流入', '60日净流入']);
  }
  for (const member of draftMembers) {
    const row = page.locator(`[data-member-id="${member.id}"]`);
    await row.locator('td').last().click();
    assert.equal(await page.locator('#single-title').innerText(), member.name);
    await checkSingleFlows();
    assert.equal(await row.locator('[data-fund]').getAttribute('aria-pressed'), 'true');
    const values = await page.evaluate(({ scenarioId, fundId }) => {
      const rows = window.WolfMock.fundPools.find(pool => pool.id === scenarioId).funds.find(fund => fund.id === fundId).rows;
      const series = echarts.getInstanceByDom(document.getElementById('single-chart')).getOption().series;
      return {
        chart: [series[0].data.at(-1), series[1].data.at(-1).value, series[2].data.at(-1)],
        expected: [rows.at(-1).totalShares / 1e8, (rows.at(-1).totalShares - rows.at(-2).totalShares) / 1e8, rows.at(-1).close]
      };
    }, { scenarioId: draft.id, fundId: member.id });
    assert.deepEqual(values.chart, values.expected);
    assert((await page.locator('#single-readout').innerText()).includes(`收盘价 ${values.expected[2].toFixed(2)} 元`));
    await holdersOpen.click();
    assert((await page.locator('#holders-fund').innerText()).includes(member.code));
    await page.locator('#holders-close').click();
  }
  const originalTotals = await page.locator('#single-flow-totals').innerText();
  await page.locator('[data-days="20"]').click();
  assert.equal(await page.locator('#single-flow-totals').innerText(), originalTotals);
  await checkSingleFlows();
  await page.locator('[data-days="60"]').click();
  await page.locator('#observation-date').fill('2026-09-17');
  await page.locator('#observation-date').dispatchEvent('change');
  await checkSingleFlows();
  await page.locator('#observation-date').fill(fixture.date);
  await page.locator('#observation-date').dispatchEvent('change');
  passed('单只当日和5/20/60日净流入复算、成员/日期联动，累计不随绘图窗口截断');
  // 通过实际轴格式化器核对正负及1亿边界；缩放数据仍保持亿份，不改变柱高。
  const unitLabels = await page.locator('#single-chart').evaluate(element => {
    const format = echarts.getInstanceByDom(element).getOption().yAxis[1].axisLabel.formatter;
    return [0, 0.5, -0.5, 0.99999999, 1, -1, 1.23456].map(format);
  });
  assert.deepEqual(unitLabels, ['0.00 万', '+5000.00 万', '−5000.00 万', '+10000.00 万', '+1.00 亿', '−1.00 亿', '+1.23 亿']);
  passed('份额增减万/亿单位按绝对值切换，零、负值、1亿边界与两位小数');
  for (const [name, width, dark] of [['light', 1440, false], ['dark', 1440, true], ['narrow', 768, false]]) {
    await page.setViewportSize({ width, height: 1100 });
    const isDark = await page.evaluate(() => document.documentElement.dataset.theme === 'dark');
    if (isDark !== dark) await page.locator('#theme-toggle').click();
    const tableFits = await page.locator('.flow-member-panel .flow-table-scroll').evaluate(element => element.scrollWidth <= element.clientWidth + 1);
    assert(tableFits, name + ' four ETF rows fit');
    const entryPosition = await holdersOpen.evaluate(button => {
      const entry = button.getBoundingClientRect();
      const row = button.parentElement.getBoundingClientRect();
      const chart = document.getElementById('single-chart').getBoundingClientRect();
      return entry.top >= chart.bottom && Math.abs(entry.right - row.right) < 1;
    });
    assert(entryPosition, name + ' holder entry aligns to the right below the chart');
    const separateAxes = await page.locator('#single-chart').evaluate(element => {
      const { series, yAxis } = echarts.getInstanceByDom(element).getOption();
      const price = series.find(item => item.name === '收盘价');
      const shares = series.find(item => item.name === '总份额');
      const priceAxis = yAxis[price.yAxisIndex];
      return priceAxis.position === 'right' && priceAxis.gridIndex === 0
        && price.lineStyle.color !== shares.lineStyle.color
        && price.lineStyle.color === getComputedStyle(document.documentElement).getPropertyValue('--flow-price').trim();
    });
    assert(separateAxes, name + ' price and shares use distinct colors and axes');
    await page.mouse.move(0, 0);
    assert.equal(await page.locator('#single-subchart-title').innerText(), '份额增减');
    const fits = await page.locator('.flow-single-subhead').evaluate(element => {
      const items = [element.firstElementChild, ...element.querySelectorAll('#single-flow-totals > span')];
      const rects = items.map(item => item.getBoundingClientRect());
      const font = getComputedStyle(items[0]).fontSize;
      return rects.every((rect, index) => rect.right <= element.getBoundingClientRect().right + 1 && (!index || rect.left >= rects[index - 1].right)) && items.every(item => getComputedStyle(item).fontSize === font);
    });
    assert(fits, name + ' cumulative metrics fit and share caption font size');
    const cleanShot = path.join(evidence, `single-inflow-${name}.png`);
    await page.locator('[data-module="fund-flows.10"]').screenshot({ path: cleanShot }); report.screenshots.push(cleanShot);
    await page.locator('#single-chart').scrollIntoViewIfNeeded();
    for (const gridIndex of [0, 1]) {
      const target = await page.locator('#single-chart').evaluate((element, gridIndex) => {
        const chart = echarts.getInstanceByDom(element), option = chart.getOption();
        const index = 25, date = option.xAxis[0].data[index];
        const rect = element.getBoundingClientRect();
        const config = window.WolfFundPoolConfig, pool = window.WolfMock.fundPools.find(item => item.id === config.initialScenario);
        const fundId = document.querySelector('#member-rows .selected').dataset.memberId;
        const model = window.WolfFundMath.createModel(config, config.scenarios.find(item => item.id === config.initialScenario), pool);
        const point = model.rows.get(fundId).find(item => item.date === date);
        return { x: rect.left + chart.convertToPixel({ xAxisIndex: gridIndex }, index), y: rect.top + (gridIndex ? 235 : 65), date: date.replaceAll('-', '.'), flow: point.flow, price: point.close, change: point.change };
      }, gridIndex);
      await page.mouse.move(target.x, target.y);
      const tooltip = page.locator('.flow-single-tooltip');
      await tooltip.waitFor({ state: 'visible' });
      assert.equal(await tooltip.locator('time').innerText(), target.date);
      assert.deepEqual(await tooltip.locator('.flow-tooltip-row > span').allTextContents(), ['总份额', '份额增减', '申购净流入（估算）', '收盘价', '成交额']);
      const texts = await tooltip.locator('.flow-tooltip-row > strong').allTextContents();
      assert(texts.every(text => /^[+−]?\d+\.\d{2} (亿份|万份|亿元|万元|元)$/.test(text)), name + ' all tooltip values have two decimals');
      const signedValue = value => (value > 0 ? '+' : value < 0 ? '−' : '') + Math.abs(value).toFixed(2);
      assert.equal(texts[2], signedValue(target.flow / (Math.abs(target.flow) >= 1e8 ? 1e8 : 1e4)) + (Math.abs(target.flow) >= 1e8 ? ' 亿元' : ' 万元'));
      assert.equal(texts[3], target.price.toFixed(2) + ' 元');
      const large = Math.abs(target.change) >= 1e8;
      assert.equal(texts[1], signedValue(target.change / (large ? 1e8 : 1e4)) + (large ? ' 亿份' : ' 万份'));
      assert(await tooltip.evaluate(element => { const r = element.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight; }), name + ' tooltip fits');
    }
    const hoverShot = path.join(evidence, `single-tooltip-${name}.png`);
    await page.locator('[data-module="fund-flows.10"]').screenshot({ path: hoverShot }); report.screenshots.push(hoverShot);
    const shot = path.join(evidence, `four-etf-${name}.png`);
    await page.locator('.flow-member-detail-grid').screenshot({ path: shot }); report.screenshots.push(shot);
  }
  await page.setViewportSize({ width: 1440, height: 1100 });
  passed('四只ETF逐行切换份额和收盘价，双轴、读数、股东明细与明暗及窄窗位置');
  const initial = fixture.config.scenarios[0];
  await page.locator('#scenario').selectOption(initial.id);
  assert.equal(await page.locator('#member-rows tr').count(), initial.versions[0].members.length);
  assert.deepEqual(await page.locator('.flow-member-panel thead th').allTextContents(), ['ETF / 跟踪指数', '机构持仓占比', '机构份额变化（较上期）']);
  assert.equal(await page.locator('#members-subtitle').innerText(), `${initial.versions[0].members.length} 条配置 · 持有人报告示例`);
  const latestHolding = await page.locator('#member-rows').innerText();
  // 同一期报告内移动观察日，不应将机构指标替换成当日总份额变化。
  await page.locator('#observation-date').fill('2026-10-22');
  await page.locator('#observation-date').dispatchEvent('change');
  assert.equal(await page.locator('#member-rows').innerText(), latestHolding);
  await page.locator('#observation-date').fill(fixture.date);
  await page.locator('#observation-date').dispatchEvent('change');
  assert.equal(await page.locator('[data-module="fund-flows.11"]').count(), 0);
  assert.equal(await page.locator('#holder-content').count(), 0);
  assert.equal(await page.locator('.flow-member-detail-grid .flow-member-panel').count(), 1);
  assert.equal(await page.locator('.flow-member-panel').count(), 1);
  passed('成员模块位于单只明细同区、原披露模块移除、三列表头、机构报告与日度观察时间分离');
  assert.equal(await page.locator('#c2-status').innerText(), '数据不足');
  assert.equal(await page.locator('.flow-sync-in').evaluate(element => element.style.width), '0%');
  assert(!(await page.locator('#metric-day').innerText()).startsWith('—'));
  assert.equal(await page.locator('[data-module="fund-flows.02"]').count(), 0);
  for (const count of ['20', '60', '120', '260']) {
    await page.locator(`[data-days="${count}"]`).click();
    assert.equal(await page.locator(`[data-days="${count}"]`).getAttribute('aria-pressed'), 'true');
    const length = await page.evaluate(() => echarts.getInstanceByDom(document.getElementById('aggregate-chart')).getOption().xAxis[0].data.length);
    assert.equal(length, Number(count));
  }
  await page.locator('[data-days="60"]').click();
  await page.locator('#aggregate-chart').focus();
  await page.keyboard.press('Home');
  const firstReadout = await page.locator('#aggregate-readout').innerText();
  await page.keyboard.press('End');
  assert.notEqual(await page.locator('#aggregate-readout').innerText(), firstReadout);
  await page.locator('[data-view="turnover"]').click();
  assert.equal(await page.locator('[data-view="turnover"]').getAttribute('aria-pressed'), 'true');
  await page.locator('[data-view="shares"]').click();
  passed('首期、四档窗口、图表键盘与副图切换');
  await page.locator('#config-open').click();
  assert.equal(await page.locator('#detail-dialog').evaluate(element => element.open), true);
  for (const key of ['代码', '名称', '管理人', '交易所', '跟踪指数', '所属分组', '启用日期', '停用日期', '加入依据']) assert((await page.locator('#dialog-content').innerText()).includes(key));
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#config-open').evaluate(element => element === document.activeElement), true);
  await page.locator('#config-open').click();
  await page.locator('#dialog-content [data-evidence]').first().click();
  assert((await page.locator('#dialog-content').innerText()).includes('虚构示例'));
  await page.locator('#dialog-close').click();
  await page.locator('#notes-toggle').check();
  assert.equal(await page.locator('main .data-notes:visible').count(), await page.locator('main .data-notes').count());
  await page.locator('#notes-toggle').uncheck();
  passed('九字段配置、版本、证据详情、Esc与焦点返回、逐模块数据说明');
  const ring = page.locator('.flow-holding-ring').first();
  assert.equal(await ring.locator('strong').innerText(), '90%');
  assert.equal(await ring.locator('.flow-ring-value').count(), 1);
  const currentRing = await ring.getAttribute('aria-label');
  await holdersOpen.click();
  assert.equal(await page.locator('#holders-rows tr').count(), 10);
  assert((await page.locator('#holders-summary').innerText()).includes('84.40'));
  for (const status of ['增持', '减持', '新进', '不变']) assert((await page.locator('#holders-rows').innerText()).includes(status));
  assert.equal(await page.locator('#holders-rows .flow-national-tag').count(), 2);
  const holderPeriods = await page.locator('#holders-period option').evaluateAll(elements => elements.map(item => item.value));
  assert.equal(holderPeriods.length, 3);
  const latestPeriod = holderPeriods[0];
  for (const [name, width, height, dark] of [['light', 1440, 1100, false], ['dark', 1440, 1100, true], ['narrow', 768, 1100, false]]) {
    await page.setViewportSize({ width, height });
    // 原生modal阻止操作底层主题按钮，关闭切主题后重开，检验正常用户路径。
    await page.locator('#holders-close').click();
    const isDark = await page.evaluate(() => document.documentElement.dataset.theme === 'dark');
    if (isDark !== dark) await page.locator('#theme-toggle').click();
    await page.locator('.flow-member-panel').scrollIntoViewIfNeeded();
    const memberShot = path.join(evidence, `holders-members-${name}.png`);
    await page.locator('.flow-member-panel').screenshot({ path: memberShot }); report.screenshots.push(memberShot);
    const pair = await page.locator('.flow-member-detail-grid').evaluate(element => {
      const [single, members] = [...element.children].map(child => child.getBoundingClientRect());
      const table = element.querySelector('.flow-table-scroll');
      return { sideBySide: members.left >= single.right && Math.abs(single.top - members.top) < 1, stacked: members.top >= single.bottom, tableFits: table.scrollWidth <= table.clientWidth + 1 };
    });
    assert(width > 1100 ? pair.sideBySide : pair.stacked, name + ' member position');
    assert(pair.tableFits, name + ' three columns fit member panel');
    const pairShot = path.join(evidence, `single-and-members-${name}.png`);
    await page.locator('.flow-member-detail-grid').screenshot({ path: pairShot }); report.screenshots.push(pairShot);

    await holdersOpen.click();
    const shot = path.join(evidence, `holders-dialog-${name}.png`);
    await page.screenshot({ path: shot }); report.screenshots.push(shot);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), name + ' holders page overflow');
    assert(await page.locator('#holders-dialog').evaluate(element => {
      const rect = element.getBoundingClientRect(); return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0 && rect.bottom <= innerHeight;
    }), name + ' dialog fits viewport');
    const colors = await page.evaluate(() => ({
      ring: getComputedStyle(document.querySelector('.flow-ring-value')).stroke,
      name: getComputedStyle(document.querySelector('.flow-holder-name')).color,
      up: getComputedStyle(document.querySelector('#holders-rows .up')).color,
      down: getComputedStyle(document.querySelector('#holders-rows .down')).color
    }));
    assert.equal(colors.ring, colors.name); assert.notEqual(colors.up, colors.down); assert.notEqual(colors.up, colors.ring);
  }
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.locator('#holders-period').selectOption(holderPeriods[1]);
  assert.notEqual(await ring.getAttribute('aria-label'), currentRing);
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => !document.getElementById('holders-dialog').open && document.getElementById('holders-open') === document.activeElement);
  assert.equal(await holdersOpen.evaluate(element => element === document.activeElement), true);
  await holdersOpen.click();
  assert.equal(await page.locator('#holders-period').inputValue(), holderPeriods[1]);
  await page.locator('#holders-period').selectOption(holderPeriods[2]);
  assert.equal(await page.locator('#holders-rows td:last-child').filter({ hasText: '无法比较' }).count(), 10);
  assert(!(await page.locator('#holders-summary').innerText()).includes('0.00%'));
  await page.locator('#holders-period').selectOption(latestPeriod);
  await page.locator('#holders-close').click();
  await page.locator('#observation-date').fill('2026-08-27');
  await page.locator('#observation-date').dispatchEvent('change');
  assert.notEqual(await ring.getAttribute('aria-label'), currentRing);
  await holdersOpen.click();
  assert.equal(await page.locator('#holders-period option').count(), 2);
  assert(!(await page.locator('#holders-period').innerText()).includes('2026年中报'));
  await page.keyboard.press('Escape');
  await page.locator('#observation-date').fill(fixture.date);
  await page.locator('#observation-date').dispatchEvent('change');
  assert.equal(await ring.getAttribute('aria-label'), currentRing);
  passed('单色机构圆环、十大明细与合计、增减状态、切期联动、比较缺失、公开日隔离、弹窗明暗与窄窗');
  const expanded = fixture.config.scenarios.find(item => item.versions.length > 1);
  await page.locator('#scenario').selectOption(expanded.id);
  assert.equal(await page.locator('#member-rows tr').count(), new Set(expanded.versions.flatMap(version => version.members)).size);
  assert((await page.locator('#exclusions').innerText()).includes('历史不足'));
  const stopped = fixture.config.members.find(item => item.disabledAt);
  assert.equal(await page.locator(`[data-fund="${stopped.id}"]`).count(), 1);
  await page.locator('#config-open').click();
  assert((await page.locator('#dialog-content').innerText()).includes(stopped.disabledAt));
  await page.locator('#dialog-close').click();
  const groups = await page.locator('#group option').evaluateAll(elements => elements.map(element => element.value));
  assert(groups.filter(Boolean).length > 1);
  await page.locator('#group').selectOption(groups.at(-1));
  const expected = fixture.config.members.filter(item => item.group === groups.at(-1) && expanded.versions.some(version => version.members.includes(item.id))).length;
  assert.equal(await page.locator('#member-rows tr').count(), expected);
  await page.locator('#group').selectOption('');
  const second = await page.locator('#member-rows [data-fund]').nth(1).getAttribute('data-fund');
  await page.locator('#member-rows [data-fund]').nth(1).click();
  assert.equal(await page.locator('#single-title').innerText(), fixture.config.members.find(item => item.id === second).name);
  const cutoff = expanded.versions.at(-1).effectiveAt;
  const beforeCutoff = await page.evaluate(cutoff => window.WolfMock.fundPools[0].calendar.filter(date => date < cutoff).at(-1), cutoff);
  await page.locator('#observation-date').fill(beforeCutoff);
  await page.locator('#observation-date').dispatchEvent('change');
  const replay = await page.evaluate(({ scenarioId, date }) => {
    const config = window.WolfFundPoolConfig, scenario = config.scenarios.find(item => item.id === scenarioId);
    const data = window.WolfMock.fundPools.find(item => item.id === scenarioId);
    const model = window.WolfFundMath.createModel(config, scenario, data);
    const result = model.evaluate(date, 'current'), points = model.series(date, 60, 'current');
    const chart = echarts.getInstanceByDom(document.getElementById('aggregate-chart')).getOption();
    let total = 0, complete = true;
    const cumulative = points.map(point => {
      if (!Number.isFinite(point.amount) || point.partial) complete = false;
      if (!complete) return null;
      total += point.amount; return total / 1e8;
    });
    const textAmount = value => (value > 0 ? '+' : value < 0 ? '−' : '') + Math.abs(value / 1e8).toFixed(2);
    return {
      version: result.version, expectedVersion: scenario.versions.at(-1).id,
      currentAmount: textAmount(result.amount), originalAmount: textAmount(model.evaluate(date).amount),
      five: textAmount(model.cumulative(date, 5, 'current')), twenty: textAmount(model.cumulative(date, 20, 'current')),
      bars: chart.series[0].data.map(point => point.value), expectedBars: points.map(point => Number.isFinite(point.amount) ? point.amount / 1e8 : null),
      line: chart.series[1].data, expectedLine: cumulative,
      positive: `${result.c2.positiveCount} / ${result.c2.count}`, negative: `${result.c2.negativeCount} / ${result.c2.count}`
    };
  }, { scenarioId: expanded.id, date: beforeCutoff });
  assert.equal(replay.version, replay.expectedVersion);
  assert.equal(await page.locator('#version-badge').innerText(), replay.version);
  assert.notEqual(replay.currentAmount, replay.originalAmount);
  assert((await page.locator('#metric-day').innerText()).startsWith(replay.currentAmount));
  assert((await page.locator('#metric-five').innerText()).startsWith(replay.five));
  assert((await page.locator('#metric-twenty').innerText()).startsWith(replay.twenty));
  assert((await page.locator('#condition-content').innerText()).includes(replay.currentAmount));
  assert((await page.locator('.flow-sync-row').innerText()).includes(replay.positive));
  assert((await page.locator('.flow-sync-row').innerText()).includes(replay.negative));
  assert.deepEqual(replay.bars, replay.expectedBars);
  assert.deepEqual(replay.line, replay.expectedLine);
  assert.equal(await page.locator('#replay-mode, [data-mode]').count(), 0);
  await page.locator('#observation-date').fill('2026-08-27');
  await page.locator('#observation-date').dispatchEvent('change');
  assert((await page.locator('#event-content').innerText()).includes('尚无'));
  await page.locator('#config-open').click();
  await page.locator('#dialog-content [data-evidence]').first().click();
  assert((await page.locator('#dialog-content').innerText()).includes('未在观察日公开'));
  await page.keyboard.press('Escape');
  passed('第二观察池、动态分组及明细、停用保留、历史日期固定当前名单与摘要/趋势/C1/C2一致、披露公开日隔离');
  const waitNav = fixture.config.scenarios.find(item => Object.values(item.overrides || {}).some(value => value.missingLatestNav));
  await page.locator('#scenario').selectOption(waitNav.id);
  const missingFund = Object.entries(waitNav.overrides).find(([, value]) => value.missingLatestNav)[0];
  await page.locator(`[data-fund="${missingFund}"]`).click();
  await checkSingleFlows();
  assert.deepEqual(await page.locator('#single-flow-totals b').allTextContents(), ['—', '—', '—']);
  assert.equal(await page.locator('#day-label').innerText(), '部分成员金额小计');
  assert((await page.locator('#metric-five').innerText()).startsWith('—'));
  assert((await page.locator('#exclusions').innerText()).includes('等待净值'));
  assert((await page.locator('#member-rows tr').last().locator('td').last().innerText()).includes('%')); // 日度净值缺失不抹掉报告机构指标。
  const short = fixture.config.scenarios.find(item => Object.values(item.overrides || {}).some(value => value.historyDays));
  await page.locator('#scenario').selectOption(short.id);
  assert((await page.locator('#signal-summary').innerText()).includes('历史不足'));
  assert((await page.locator('#metric-day').innerText()).startsWith('—'));
  const pending = fixture.config.scenarios.find(item => item.parametersPending);
  await page.locator('#scenario').selectOption(pending.id);
  assert((await page.locator('#signal-summary').innerText()).includes('参数待确认'));
  passed('缺净值、历史不足、参数待确认三种页面状态');
  await page.locator('#scenario').selectOption(short.id);
  await page.locator('#observation-date').fill(await page.locator('#observation-date').getAttribute('min'));
  await page.locator('#observation-date').dispatchEvent('change');
  assert((await page.locator('#single-metrics').innerText()).includes('—'));
  assert(!(await page.locator('#single-metrics').innerText()).includes('0.00'));
  assert.equal(await page.locator('#single-readout .flow-price-value').innerText(), '—');
  await checkSingleFlows();
  assert.deepEqual(await page.locator('#single-flow-totals b').allTextContents(), ['—', '—', '—']);
  const noPrice = await page.locator('#single-chart').evaluate(element => {
    const chart = echarts.getInstanceByDom(element).getOption();
    const price = chart.series.find(item => item.name === '收盘价');
    return price.data.every(value => value === null) && chart.yAxis[price.yAxisIndex].show === false;
  });
  assert(noPrice);
  passed('历史起点前的缺失份额和价格均留空');
  await page.locator('#scenario').selectOption(draft.id);
  await page.evaluate(() => window.scrollTo(0, 0));
  for (const [name, width, height, dark] of [['light', 1440, 1100, false], ['dark', 1440, 1100, true], ['narrow', 768, 1100, false]]) {
    await page.setViewportSize({ width, height });
    const isDark = await page.evaluate(() => document.documentElement.dataset.theme === 'dark');
    if (isDark !== dark) await page.locator('#theme-toggle').click();
    await page.waitForTimeout(200);
    assert(await page.evaluate(() => {
      const expected = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
      return echarts.getInstanceByDom(document.getElementById('aggregate-chart')).getOption().series[1].lineStyle.color === expected;
    }), name + ' chart theme color');
    await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo(0, 0); });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), name + ' page overflow');
    const shot = path.join(evidence, `fund-flows-${name}.png`);
    await page.screenshot({ path: shot, fullPage: true }); report.screenshots.push(shot);
    await page.locator('.flow-member-panel').screenshot({path: path.join(evidence, `institution-members-${name}.png`)});
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  const allModuleStates = await page.locator('[data-module^="fund-flows."]').evaluateAll(elements => elements.map(element => [element.dataset.module, element.dataset.status]));
  const statusByModule = { 'fund-flows.09': '已开发', 'fund-flows.15': '草稿' };
  for (const [id, status] of allModuleStates) {
    assert.equal(status, statusByModule[id] ?? '定稿', id);
  }
  const comparisons = await page.evaluate(() => {
    const pool = window.WolfMock.fundPools.find(pool => pool.id === window.WolfFundPoolConfig.initialScenario);
    return pool.funds.map(fund => {
      const report = fund.holderReports[0], previous = fund.holderReports.find(item => item.id === report.previousId);
      const row = document.querySelector(`[data-member-id="${fund.id}"]`);
      return { points: (report.institutionShares / report.totalShares - previous.institutionShares / previous.totalShares) * 100,
        rate: report.institutionShares / previous.institutionShares - 1,
        pointText: row.querySelector('.flow-holding-delta strong').textContent,
        rateText: row.querySelector('.flow-institution-change strong').textContent,
        pointClass: row.querySelector('.flow-holding-delta strong').className,
        rateClass: row.querySelector('.flow-institution-change strong').className };
    });
  });
  const signed = (v, digits) => { v = Number(v.toFixed(digits)); return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(digits); };
  for (const comparison of comparisons) {
    assert.equal(comparison.pointText, signed(comparison.points, 2));
    assert.equal(comparison.rateText, signed(comparison.rate * 100, 2) + '%');
    assert(comparison.pointClass.includes(Number(comparison.points.toFixed(2)) > 0 ? 'up' : Number(comparison.points.toFixed(2)) < 0 ? 'down' : 'flat'));
    assert(comparison.rateClass.includes(Number((comparison.rate * 100).toFixed(2)) > 0 ? 'up' : Number((comparison.rate * 100).toFixed(2)) < 0 ? 'down' : 'flat'));
  }
  assert(comparisons.some(item => item.points > 0));
  assert(comparisons.some(item => item.points < 0));
  passed('四只机构汇总、百分点与份额变化率及红绿方向核对');
  passed('浅深主题、桌面与窄窗口无整页横向溢出，主表与图表定稿，股东明细按最新要求保持草稿');
  // 真实调用者回归：共用假数据和样式仍可驱动其他设计页。
  await page.goto(pathToFileURL(path.join(design, 'index.html')).href);
  await page.waitForURL('**/market/overview.html');
  assert(await page.locator('h1').count());
  await page.goto(pathToFileURL(path.join(design, 'market/volume-price.html')).href);
  assert(await page.locator('h1').count());
  passed('离线总入口及其他共用文件调用页面可打开');
  assert.deepEqual(report.errors, []);
  assert.deepEqual(report.externalRequests, []);
  passed('无脚本/控制台错误，无外网请求');
})().catch(error => { report.failure = error.stack; console.error(error.stack); process.exitCode = 1; }).finally(async () => {
  if (context) await context.close();
  await new Promise(resolve => setTimeout(resolve, 300));
  const alive = report.pids.filter(pid => { try { process.kill(pid, 0); return true; } catch { return false; } });
  fs.rmSync(profile, { recursive: true });
  report.cleanup = { ownedBrowserPidsAlive: alive, ownedProfileExists: fs.existsSync(profile), originalFilesOrProductionDataModified: false };
  if (alive.length) { process.exitCode = 1; report.failure = (report.failure || '') + '\nOwned browser processes not closed'; }
  fs.writeFileSync(path.join(evidence, 'browser-report.json'), JSON.stringify(report, null, 2));
  console.log('CLEANUP ' + JSON.stringify(report.cleanup));
});
