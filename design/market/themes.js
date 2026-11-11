(function () {
  'use strict';
  const ui = window.WolfUI, { $, data, escape: e } = ui;
  const themes = data.themes.map(t => ({ ...t }));
  let current = ui.selectedId('concept', themes);
  let query = '', filter = '';
  const stances = ['持续研究', '暂不参与', '待了解'];
  $('theme-catalog').innerHTML = `<div class="r-filter"><label class="r-search">查找概念<input id="theme-search" type="search" placeholder="输入概念或业务关键词"></label><label>我的关注<select id="theme-filter">${ui.selectOptions([['', '全部'], ...stances.map(s => [s, s])], '')}</select></label></div><div class="r-grid r-grid-two" id="theme-cards"></div>`;

  function renderCards() {
    const visible = themes.filter(t => (t.name + t.summary).includes(query) && (!filter || t.stance === filter));
    $('theme-cards').innerHTML = visible.length ? visible.map(t => `<button class="r-card r-card-button ${t.id === current ? 'r-card-selected' : ''}" data-concept="${t.id}" aria-pressed="${t.id === current}"><span class="r-eyebrow">RESEARCH THEME / ${t.id}</span><h3>${e(t.name)}</h3><p class="r-muted">${e(t.summary)}</p><div class="r-action"><span class="r-pill">${e(t.stance)}</span><span class="r-small">${t.stockIds.length}家公司 · 查看业务依据 →</span></div></button>`).join('') : '<p class="r-empty">没有符合条件的概念，可清空关键词或调整关注状态。</p>';
  }

  function renderDetail() {
    const theme = themes.find(t => t.id === current);
    $('theme-business').innerHTML = `<div class="r-selection"><h2>${e(theme.name)}</h2><span class="r-small">业务 → 证据 → 尚未证明的部分</span></div><div class="r-grid r-grid-two">${theme.links.map(item => `<article class="r-card"><div class="r-pills"><span class="r-pill">${e(item.stage)}</span><span class="r-pill">${e(item.business)}</span></div><h3>${ui.stockLink(item.stockId)}</h3><p>${e(item.claim)}</p><p class="r-callout"><strong>还不知道什么</strong>${e(item.gap)}</p><p class="r-small">依据：${ui.evidence(item.evidenceId)}</p></article>`).join('')}</div>`;
    $('theme-stance').innerHTML = `<div class="r-grid r-grid-two"><form class="r-form" id="stance-form"><label>我的关注状态<select name="stance">${ui.selectOptions(stances.map(s => [s, s]), theme.stance)}</select></label><label>我为什么这样选择<textarea name="reason" required>${e(theme.reason)}</textarea></label><div class="r-action"><button class="r-primary">模拟保存取舍</button><span class="r-disclosure">刷新恢复示例</span></div><p class="r-status" id="stance-status" role="status"></p></form><div class="r-card"><p class="r-eyebrow">MY RESEARCH</p><h3>把取舍接到具体判断</h3><div class="r-list">${theme.thesisIds.map(id => `<div>${ui.link('thesis', ui.thesis(id).title, { thesis: id })}<p class="r-small">${ui.stock(ui.thesis(id).stockId).name} · ${ui.thesis(id).decision}</p></div>`).join('')}</div><p class="r-muted">手工记录个人偏好；不会因为市场关注度上升而自动改变你的取舍。</p></div></div>`;
    $('stance-form').addEventListener('submit', event => {
      event.preventDefault(); const form = new FormData(event.target);
      theme.stance = form.get('stance'); theme.reason = form.get('reason').trim();
      if (!theme.reason) { $('stance-status').textContent = '请填写取舍理由。'; return; }
      renderCards(); $('stance-status').textContent = '已在本页模拟保存，刷新恢复示例。';
    });
  }
  $('theme-search').addEventListener('input', event => { query = event.target.value.trim(); renderCards(); });
  $('theme-filter').addEventListener('change', event => { filter = event.target.value; renderCards(); });
  $('theme-cards').addEventListener('click', event => {
    const button = event.target.closest('[data-concept]'); if (!button) return;
    current = button.dataset.concept; renderCards(); renderDetail();
    $('theme-cards').querySelector(`[data-concept="${current}"]`)?.focus({ preventScroll: true });
  });
  renderCards(); renderDetail();
}());
