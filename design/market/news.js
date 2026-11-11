(function () {
  'use strict';
  const ui = window.WolfUI, { $, data, escape: e } = ui;
  let current = ui.selectedId('event', data.events);
  $('news-list').innerHTML = `<div class="r-filter"><label class="r-search">事件关键词<input id="news-search" type="search" placeholder="查找经营进展或消息"></label><label>关联公司<select id="news-stock">${ui.selectOptions([['', '全部公司'], ...data.stocks.map(s => [s.id, s.name])], '')}</select></label><label>材料情况<select id="news-status">${ui.selectOptions([['', '全部'], ['存在冲突', '存在冲突'], ['有原始材料', '有原始材料']], '')}</select></label></div><div class="r-list" id="event-list"></div>`;
  function renderList() {
    const query = $('news-search').value.trim(), stock = $('news-stock').value, status = $('news-status').value;
    const rows = data.events.filter(v => (!query || (v.title + v.summary).includes(query)) && (!stock || v.stockId === stock) && (!status || v.status === status));
    $('event-list').innerHTML = rows.length ? rows.map(v => `<button class="r-event" data-event="${v.id}" aria-pressed="${v.id === current}"><time>${v.publishedAt}<br><span class="r-small">发布</span></time><div><h3>${e(v.title)}</h3><p class="r-muted">${e(v.summary)}</p><p class="r-small">${e(ui.stock(v.stockId).name)} · ${e(v.type)}</p></div><span class="r-pill ${v.status === '存在冲突' ? 'r-pill-attention' : ''}">${e(v.status)}</span></button>`).join('') : '<p class="r-empty">没有符合筛选条件的事件。</p>';
  }
  function renderDetail() {
    const item = data.events.find(v => v.id === current), theme = data.themes.find(t => t.id === item.themeId);
    $('news-sources').innerHTML = `<div class="r-selection"><h2>${e(item.title)}</h2><span class="r-pill">${e(item.status)}</span></div><p class="r-muted">事件发生 ${item.date} · ${ui.stockLink(item.stockId)} · ${ui.link('themes', theme.name, { concept: theme.id })}</p><div class="r-callout">把“材料说了什么”和“材料能够证明什么”放在一起；同源转载只作为一条来源链。</div><div class="r-grid">${item.documentIds.map(id => { const doc = data.documents.find(d => d.id === id); return `<article class="r-card"><p class="r-eyebrow">${e(doc.kind)}</p><h3>${e(doc.publisher)}</h3><p class="r-small">发布 ${doc.publishedAt} · ${e(doc.version)}</p><p>${e(doc.excerpt)}</p><p class="r-callout">${e(doc.supports)}</p>${doc.originId ? `<p class="r-small">同源转引：${ui.evidence(doc.originId)}</p>` : ''}<div class="r-action">${ui.evidence(id)}</div></article>`; }).join('')}</div>`;
    $('news-impact').innerHTML = `<div class="r-grid r-grid-two"><div><p class="r-eyebrow">MY INTERPRETATION / 个人解读</p><blockquote class="r-quote">${e(item.interpretation)}</blockquote><p class="r-callout"><strong>下一步要查</strong>${e(item.question)}</p></div><article class="r-card"><p class="r-eyebrow">RELATED THESIS</p><h3>${e(ui.thesis(item.thesisId).title)}</h3><p class="r-muted">事件与原理由一起检查，是否改变决定由自己记录。</p><div class="r-action">${ui.link('thesis', '查看当时理由 →', { thesis: item.thesisId })}${ui.link('review', '进入对应复核 →', { review: data.reviews.find(r => r.thesisId === item.thesisId).id })}</div></article></div>`;
  }
  ['news-search', 'news-stock', 'news-status'].forEach(id => $(id).addEventListener(id === 'news-search' ? 'input' : 'change', renderList));
  $('event-list').addEventListener('click', event => { const button = event.target.closest('[data-event]'); if (!button) return; current = button.dataset.event; renderList(); renderDetail(); $('event-list').querySelector(`[data-event="${current}"]`)?.focus({ preventScroll: true }); });
  renderList(); renderDetail();
}());
