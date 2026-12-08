(function () {
  'use strict';
  const demo = window.WolfConsoleSketch;
  const assets = structuredClone(demo.assets);
  const history = structuredClone(demo.history);
  const byCode = new Map(assets.map(asset => [asset.code, asset]));
  const cached = assets.filter(asset => Object.keys(asset.materials).length);
  const openRuns = new Set([history[0].id]);
  const certificates = new Map(demo.mairui.certificates.map(certificate => [certificate.id, { ...certificate }]));
  const updateCertificate = certificates.get(demo.mairui.updateCertificateId);
  const $ = id => document.getElementById(id);
  const scopeNames = {
    market: ['行情和份额', '日行情、ETF 份额按缺少的交易日补齐'],
    finance: ['股票财报', '核对麦蕊报表，已完成的补缺项跳过'],
    nav: ['ETF 净值', '只补缺少的净值日期'],
    holdings: ['ETF 持仓', '按已披露的报告期补齐']
  };
  const statusText = {
    queued: '排队中', running: '更新中', updated: '已补入', current: '无新增', failed: '失败', paused: '额度暂停'
  };
  const timeFormat = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
  });
  const stamp = value => timeFormat.format(new Date(value));
  const icon = id => `<svg aria-hidden="true"><use href="#dc-${id}"/></svg>`;
  const escape = value => String(value).replace(/[&<>"']/g, char => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]
  ));
  const pending = part => part.gaps.length > 0 || Boolean(part.issue);
  const needsAttention = asset => Object.values(asset.materials).some(pending);
  let clock = Date.parse(demo.clockAt);
  let filter = 'cached';
  let expanded = null;
  let activeRun = null;
  let planAssets = [];
  let planChoices = new Set();

  function tick() {
    clock += 12000;
    return new Date(clock).toISOString();
  }
  function quotaLeft(certificate) {
    return certificate ? Math.max(0, certificate.limit - certificate.used) : 0;
  }
  function certificateLabel(certificate) {
    return certificate.account + ' / ' + certificate.name;
  }
  function renderCertificates() {
    let totalLimit = 0, totalUsed = 0, totalLeft = 0;
    const rows = [];
    for (const certificate of certificates.values()) {
      const left = quotaLeft(certificate);
      totalLimit += certificate.limit;
      totalUsed += certificate.used;
      totalLeft += left;
      rows.push(`<tr data-certificate="${escape(certificate.id)}">
        <th scope="row"><strong>${escape(certificate.name)}</strong>${certificate === updateCertificate ? '<span class="dc-cert-current">当前</span>' : ''}<small>${escape(certificate.account)}</small></th>
        <td>${certificate.limit}</td><td>${certificate.used}</td><td><b>${left}</b></td></tr>`);
    }
    $('dc-certificates').innerHTML = rows.join('') || '<tr><td colspan="4">尚未配置麦蕊证书</td></tr>';
    $('dc-quota-totals').hidden = rows.length === 0;
    $('dc-total-limit').textContent = totalLimit.toLocaleString('zh-CN');
    $('dc-total-used').textContent = totalUsed.toLocaleString('zh-CN');
    $('dc-total-left').textContent = totalLeft.toLocaleString('zh-CN');
  }
  function renderSummary() {
    $('dc-stock-count').textContent = cached.filter(asset => asset.type === 'stock').length;
    $('dc-etf-count').textContent = cached.filter(asset => asset.type === 'etf').length;
    $('dc-attention-count').textContent = cached.filter(needsAttention).length;
    $('dc-catalog-count').textContent = assets.length - cached.length;
    renderCertificates();
    $('dc-run-count').textContent = history.length;
    $('dc-batch').disabled = Boolean(activeRun);
  }
  function flag(label, tone = '') {
    return `<span class="dc-flag ${tone}"><i aria-hidden="true"></i>${escape(label)}</span>`;
  }
  function missingMaterials(asset) {
    return Object.entries(asset.materials).filter(([, part]) => part.gaps.length > 0);
  }
  function assetStatus(asset) {
    const parts = Object.values(asset.materials);
    if (!parts.length) return flag('仅有目录', 'dc-neutral');
    const count = missingMaterials(asset).length;
    let label = count ? '待补 ' + count + ' 项' : '已齐备';
    if (parts.some(part => part.issueType === 'paused')) label = '额度暂停';
    else if (parts.some(part => part.issue)) label = '更新失败';
    if (!count) return flag(label, label === '已齐备' ? '' : 'dc-warn');
    return `<button type="button" class="dc-flag dc-warn dc-gap-trigger" data-gaps="${escape(asset.code)}"
      aria-haspopup="dialog" aria-controls="dc-gaps" aria-label="${escape(label)}，查看${escape(asset.name)}的待补明细">
      <i aria-hidden="true"></i>${escape(label)}${icon('arrow')}</button>`;
  }
  function renderGaps(asset) {
    const missing = missingMaterials(asset);
    $('dc-gaps-owner').textContent = asset.name + ' · ' + asset.code;
    $('dc-gaps-rows').innerHTML = missing.map(([kind, part]) => {
      const dates = part.gaps.map(gap => {
        const end = demo.reportPeriodEnds[gap];
        return `<li>${escape(gap)}${end ? `<small>期末 <time datetime="${escape(end)}">${escape(end)}</time></small>` : ''}</li>`;
      }).join('');
      const issue = part.issue ? `<small>${escape(part.issue)}</small>` : '';
      return `<tr><th scope="row">${escape(demo.materials[kind].label)}${issue}</th><td><ul>${dates}</ul></td></tr>`;
    }).join('');
    $('dc-gaps-table').hidden = missing.length === 0;
    $('dc-gaps-empty').hidden = missing.length > 0;
  }
  function coverage(asset) {
    if (!Object.keys(asset.materials).length) return '<p class="dc-detail-empty">本地仅存名称和代码，尚无行情或报告。</p>';
    return `<dl class="dc-materials">${Object.entries(asset.materials).map(([kind, part]) => {
      const missing = part.gaps.length ? '待补 ' + part.gaps.join('、') : '';
      const note = [missing, part.issue].filter(Boolean).join(' · ') || '覆盖完整';
      return `<div><dt>${demo.materials[kind].label}</dt><dd>${escape(part.first)} — ${escape(part.last)}</dd>
        <dd class="${pending(part) ? 'dc-issue' : 'dc-muted'}">${escape(note)}</dd></div>`;
    }).join('')}</dl>`;
  }
  function visibleAssets() {
    const term = $('dc-search').value.trim().toLocaleLowerCase();
    const group = filter === 'catalog' ? assets.filter(a => !Object.keys(a.materials).length) : cached;
    return group.filter(asset => (filter !== 'stock' && filter !== 'etf' || asset.type === filter)
      && (!$('dc-pending').checked || needsAttention(asset))
      && (asset.code + ' ' + asset.name).toLocaleLowerCase().includes(term));
  }
  function renderRows() {
    const rows = visibleAssets();
    $('dc-rows').innerHTML = rows.map(asset => {
      const price = asset.materials.price;
      const open = expanded === asset.code;
      const code = escape(asset.code);
      const type = asset.type === 'stock' ? '股票' : 'ETF';
      const range = price ? `<time>${price.first}</time><span class="dc-dash">—</span><time>${price.last}</time>` : '—';
      return `<tr class="${open ? 'dc-selected' : ''}">
        <td><button type="button" class="dc-asset" data-expand="${code}" aria-expanded="${open}" aria-controls="detail-${code}">
          <span class="dc-type-icon ${asset.type === 'etf' ? 'dc-fund' : ''}">${icon(asset.type + '-icon')}</span>
          <span><strong>${escape(asset.name)}</strong><small>${type} · ${code}</small></span>
          <span class="dc-chevron">${icon('arrow')}</span></button></td>
        <td class="dc-range">${range}</td><td>${assetStatus(asset)}</td>
        <td class="dc-time">${asset.savedAt ? stamp(asset.savedAt) : '—'}</td>
        <td>${price ? `<button class="dc-row-action" data-update="${code}" aria-label="更新${escape(asset.name)}" ${activeRun ? 'disabled' : ''}>更新</button>` : '<span class="dc-muted">—</span>'}</td></tr>
        <tr id="detail-${code}" class="dc-detail-row" ${open ? '' : 'hidden'}><td colspan="5">${open ? coverage(asset) : ''}</td></tr>`;
    }).join('');
    $('dc-empty').hidden = rows.length > 0;
    if ($('dc-gaps').open) renderGaps(byCode.get($('dc-gaps').dataset.code));
    $('dc-visible').textContent = `共 ${rows.length} 只${filter === 'catalog' ? ' · 仅有目录的标的单独统计' : ' · 点击标的名称查看各类资料的覆盖和缺口'}`;
  }
  function showView(view) {
    $('dc-assets-panel').hidden = view !== 'assets';
    $('dc-runs-panel').hidden = view !== 'runs';
    document.querySelectorAll('[data-view]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.view === view)));
  }
  function changeFilter(value) {
    filter = value;
    $('dc-pending').disabled = value === 'catalog';
    if (value === 'catalog') $('dc-pending').checked = false;
    document.querySelectorAll('[data-filter]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.filter === value)));
    renderRows();
  }
  function estimate(asset, kind) {
    return asset.materials[kind].remainingCalls ?? demo.materials[kind].calls ?? 0;
  }
  function selectedTasks() {
    return planAssets.flatMap(asset => Object.keys(asset.materials)
      .filter(kind => planChoices.has(demo.materials[kind].group))
      .map(kind => ({ code: asset.code, kind })));
  }
  function renderEstimate() {
    const tasks = selectedTasks();
    const cost = tasks.reduce((sum, task) => sum + estimate(byCode.get(task.code), task.kind), 0);
    const balance = quotaLeft(updateCertificate);
    $('dc-plan-assets').textContent = new Set(tasks.map(task => task.code)).size + ' 只';
    $('dc-plan-calls').textContent = cost + ' 次';
    $('dc-plan-source').hidden = cost === 0;
    $('dc-plan-certificate').textContent = updateCertificate ? certificateLabel(updateCertificate) : '尚未配置';
    $('dc-plan-balance').textContent = cost > 0 && updateCertificate ? balance + ' 次' : '—';
    $('dc-start').disabled = !tasks.length;
    $('dc-plan-note').classList.toggle('dc-shortfall', cost > balance);
    if (!tasks.length) $('dc-plan-note').textContent = '请至少勾选一类资料。';
    else if (cost > 0 && !updateCertificate) $('dc-plan-note').textContent = '尚未配置更新用的麦蕊证书。其他来源仍可更新。';
    else if (cost > balance) $('dc-plan-note').textContent = '预计请求超过本次证书的余量。用完后暂停麦蕊项目，其他来源继续更新。';
    else $('dc-plan-note').textContent = planAssets.length === 1 ? '只更新当前标的。已齐备的行情直接复用。' : '按勾选的资料更新适用的已缓存标的。清单筛选只影响查看。';
  }
  function preview(code) {
    if (activeRun) return;
    planAssets = code ? [byCode.get(code)] : cached;
    const available = new Set(planAssets.flatMap(asset => Object.keys(asset.materials).map(kind => demo.materials[kind].group)));
    planChoices = code ? new Set(available) : new Set(['market']);
    $('dc-plan-title').textContent = code ? '更新' + byCode.get(code).name : '更新全部已缓存标的';
    $('dc-options').innerHTML = Object.entries(scopeNames).filter(([group]) => available.has(group)).map(([group, labels]) => {
      const [title, subtitle] = group === 'market' && code && byCode.get(code).type === 'stock'
        ? ['日行情', '按缺少的交易日补齐'] : labels;
      return `<label class="dc-option"><input type="checkbox" value="${group}" ${planChoices.has(group) ? 'checked' : ''}>
        <span><strong>${title}</strong><small>${subtitle}</small></span></label>`;
    }).join('');
    renderEstimate();
    $('dc-plan').showModal();
  }

  function unresolved(run) {
    return run.tasks.filter(task => ['failed', 'paused'].includes(task.status)
      && byCode.get(task.code).materials[task.kind].issueRun === run.id);
  }
  function runnable(task, certificate) {
    return estimate(byCode.get(task.code), task.kind) === 0 || quotaLeft(certificate) > 0;
  }
  function runLabel(run) {
    if (!run.doneAt) return '进行中';
    const outstanding = run.tasks.filter(task => ['failed', 'paused'].includes(task.status));
    if (!outstanding.length) return run.tasks.some(task => task.status === 'updated') ? '更新完成' : '无新增';
    return outstanding.length === run.tasks.length ? '未完成' : '部分完成';
  }
  function renderRuns() {
    $('dc-runs').innerHTML = history.map(run => {
      const open = openRuns.has(run.id);
      const done = run.tasks.filter(task => !['queued','running'].includes(task.status)).length;
      const used = run.tasks.reduce((sum, task) => sum + task.used, 0);
      const certificate = certificates.get(run.certificateId);
      const outstanding = unresolved(run);
      const available = outstanding.filter(task => runnable(task, certificate)).length;
      const warn = run.tasks.some(task => ['failed', 'paused'].includes(task.status));
      const details = !open ? '' : `<div class="dc-run-detail" id="run-${run.id}">
        <div class="dc-run-meter"><span>已处理 ${done} / ${run.tasks.length} 项</span><progress value="${done}" max="${run.tasks.length}" aria-label="本次更新进度"></progress>
        ${run.certificateId || used ? `<span>麦蕊证书 · ${certificate ? escape(certificateLabel(certificate)) : '证书信息不可用'}</span>` : ''}
        ${outstanding.length && run.doneAt ? `<button class="dc-row-action" data-retry="${run.id}" ${!available || activeRun ? 'disabled' : ''}>只重试未完成项</button>` : ''}</div>
        ${outstanding.length && !available ? `<p class="dc-wait-quota">${certificate ? '这张证书的今日额度已用完。' : '本次更新缺少可用的证书。'}剩余报表待处理。</p>` : ''}
        <ul class="dc-task-list">${run.tasks.map(task => `<li><span>${escape(byCode.get(task.code).name)}<small>${demo.materials[task.kind].label}</small></span>
          <span class="dc-task-note">${escape(task.note || '等待处理')}</span><span>麦蕊 ${task.used} 次</span>
          ${flag(statusText[task.status], ['failed','paused'].includes(task.status) ? 'dc-warn' : '')}</li>`).join('')}</ul></div>`;
      return `<article class="dc-run"><button class="dc-run-head" data-run="${run.id}" aria-expanded="${open}">
        <span class="dc-chevron">${icon('arrow')}</span><span><strong>${escape(run.title)}</strong><small>${stamp(run.at)} 发起</small></span>
        <span class="dc-run-count">${run.tasks.length} 项资料 · 麦蕊 ${used} 次</span>${flag(runLabel(run), warn ? 'dc-warn' : '')}</button>${details}</article>`;
    }).join('');
  }
  function execute(run, task) {
    const asset = byCode.get(task.code);
    const part = asset.materials[task.kind];
    const certificate = certificates.get(run.certificateId);
    let remaining = estimate(asset, task.kind);
    function stop(status, reason) {
      part.issue = reason;
      part.issueType = status;
      part.issueRun = run.id;
      task.status = status;
      task.note = reason;
      if (remaining) part.remainingCalls = remaining;
    }
    function sourceFailed() {
      if (!part.failNext) return false;
      stop('failed', part.failNext);
      delete part.failNext;
      return true;
    }
    while (remaining > 0) {
      if (!certificate) return stop('failed', `未配置本次使用的麦蕊证书，余 ${remaining} 张表待核对`);
      if (quotaLeft(certificate) === 0) return stop('paused', `${certificate.name} 今日额度已用完，余 ${remaining} 张表待核对`);
      certificate.used += 1;
      task.used += 1;
      if (sourceFailed()) return;
      remaining -= 1;
    }
    if (part.gaps.length && sourceFailed()) return;
    if (part.gaps.length) {
      task.status = 'updated';
      task.note = '已补入 ' + part.gaps.join('、');
      part.last = demo.materials[task.kind].target;
      part.gaps = [];
      asset.savedAt = new Date(clock).toISOString();
    } else {
      task.status = 'current';
      task.note = task.used ? '已核对报表，现有资料无新增' : '本地覆盖已齐，复用已有资料';
    }
    delete part.issue;
    delete part.issueType;
    delete part.issueRun;
    delete part.remainingCalls;
  }
  async function startRun(title, selection, certificateId) {
    if (activeRun || !selection.length) return;
    const at = tick();
    const usesMairui = selection.some(task => estimate(byCode.get(task.code), task.kind) > 0);
    const run = { id: 'demo-' + clock, title, at, certificateId: usesMairui ? certificateId : null,
      tasks: selection.map(({ code, kind }) => ({ code, kind, used: 0, status: 'queued' })) };
    activeRun = run;
    history.unshift(run);
    openRuns.clear();
    openRuns.add(run.id);
    showView('runs');
    renderSummary();
    renderRows();
    const tab = document.querySelector('[data-view="runs"]');
    tab.focus({ preventScroll: true });
    tab.scrollIntoView({ block: 'nearest' });
    for (const task of run.tasks) {
      task.status = 'running';
      task.note = '正在核对';
      renderRuns();
      await new Promise(resolve => setTimeout(resolve, 190));
      tick();
      execute(run, task);
      renderSummary();
      renderRows();
    }
    activeRun = null;
    run.doneAt = tick();
    renderSummary();
    renderRows();
    renderRuns();
    $('dc-announcement').textContent = run.title + '，' + runLabel(run);
  }

  document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));
  document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => changeFilter(button.dataset.filter)));
  $('dc-search').addEventListener('input', renderRows);
  $('dc-pending').addEventListener('change', renderRows);
  $('dc-clear').addEventListener('click', () => {
    $('dc-search').value = '';
    $('dc-pending').checked = false;
    changeFilter('cached');
    $('dc-search').focus();
  });
  $('dc-catalog-link').addEventListener('click', () => {
    $('dc-search').value = '';
    showView('assets');
    changeFilter('catalog');
    document.querySelector('[data-filter="catalog"]').focus();
  });
  $('dc-rows').addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.gaps) {
      const dialog = $('dc-gaps');
      dialog.dataset.code = button.dataset.gaps;
      renderGaps(byCode.get(button.dataset.gaps));
      dialog.showModal();
      return;
    }
    if (button.dataset.update) preview(button.dataset.update);
    if (button.dataset.expand) {
      expanded = expanded === button.dataset.expand ? null : button.dataset.expand;
      renderRows();
      document.querySelector(`[data-expand="${button.dataset.expand}"]`).focus({ preventScroll: true });
    }
  });
  $('dc-gaps').addEventListener('close', () => {
    const code = CSS.escape($('dc-gaps').dataset.code);
    const target = document.querySelector(`[data-gaps="${code}"]`) || document.querySelector(`[data-expand="${code}"]`) || $('dc-pending');
    target.focus({ preventScroll: true });
  });
  $('dc-batch').addEventListener('click', () => preview());
  $('dc-options').addEventListener('change', event => {
    const option = event.target;
    if (option.checked) planChoices.add(option.value);
    else planChoices.delete(option.value);
    renderEstimate();
  });
  for (const id of ['dc-dismiss', 'dc-cancel']) $(id).addEventListener('click', () => $('dc-plan').close());
  $('dc-plan-form').addEventListener('submit', event => {
    event.preventDefault();
    const tasks = selectedTasks();
    if (!tasks.length || activeRun) return;
    $('dc-plan').close();
    void startRun(planAssets.length === 1 ? '单只更新 · ' + planAssets[0].name : '批量更新', tasks, demo.mairui.updateCertificateId);
  });
  $('dc-runs').addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.run) {
      const id = button.dataset.run;
      if (openRuns.has(id)) openRuns.delete(id);
      else openRuns.add(id);
      renderRuns();
      document.querySelector(`[data-run="${id}"]`).focus({ preventScroll: true });
    }
    if (button.dataset.retry && !activeRun) {
      const run = history.find(item => item.id === button.dataset.retry);
      const certificate = certificates.get(run.certificateId);
      void startRun('重试未完成项', unresolved(run).filter(task => runnable(task, certificate)), run.certificateId);
    }
  });
  $('dc-notes').addEventListener('change', event => {
    document.querySelectorAll('.dc-notes').forEach(note => { note.hidden = !event.target.checked; });
  });
  $('dc-day').textContent = '示例日期 ' + demo.day.replace(/-/g, '.');
  $('dc-storage-value').textContent = demo.storageGB + ' / ' + demo.softLimitGB + ' GB';
  $('dc-storage-bar').max = demo.softLimitGB;
  $('dc-storage-bar').value = demo.storageGB;
  renderSummary();
  renderRows();
  renderRuns();
}());
