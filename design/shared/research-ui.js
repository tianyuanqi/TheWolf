/* 研究草稿的共用展示函数；编辑只在页面内存，不使用持久存储。 */
(function () {
  'use strict';
  const data = window.WolfMock;
  const $ = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
  const number = (value, digits = 2) => Number.isFinite(value) ? value.toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits }) : '—';
  const pct = value => Number.isFinite(value) ? (value > 0 ? '+' : value < 0 ? '−' : '') + number(Math.abs(value) * 100) + '%' : '—';
  const tone = value => !Number.isFinite(value) || value === 0 ? 'flat' : value > 0 ? 'up' : 'down';
  const stock = id => data.stocks.find(s => s.id === id);
  const thesis = id => data.theses.find(t => t.id === id);
  const link = (page, label, params = {}) => `<a class="r-link" href="${escape(window.WolfNav.url(page, params))}">${escape(label)}</a>`;
  const stockLink = id => link('stock-query', stock(id).name, { stock: id });
  const evidence = id => {
    const doc = data.documents.find(d => d.id === id);
    return doc ? `<button type="button" class="r-inline-button" data-evidence="${escape(id)}">${escape(doc.title)} ↗</button>` : '<span class="r-muted">材料缺失</span>';
  };
  const pills = values => `<div class="r-pills">${values.map(v => `<span class="r-pill">${escape(v)}</span>`).join('')}</div>`;
  const selectOptions = (values, current) => values.map(([value, name]) => `<option value="${escape(value)}" ${value === current ? 'selected' : ''}>${escape(name)}</option>`).join('');

  /** 只接受已知对象ID，URL不能成为HTML或原始数据的来源。 */
  function selectedId(key, items) {
    const requested = new URLSearchParams(location.search).get(key);
    return items.some(item => item.id === requested) ? requested : items[0].id;
  }

  function docCard(doc) {
    const origin = doc.originId ? data.documents.find(d => d.id === doc.originId) : null;
    return `<p class="r-small">虚构资料 · ${escape(doc.kind)}</p><h3>${escape(doc.title)}</h3><dl class="r-doc-meta"><dt>发布方</dt><dd>${escape(doc.publisher)}</dd><dt>所属期间</dt><dd>${escape(doc.period)}</dd><dt>发布／获取</dt><dd>${escape(doc.publishedAt)} ／ ${escape(doc.acquiredAt)}</dd><dt>版本／定位</dt><dd>${escape(doc.version)} · ${escape(doc.location)}</dd></dl><blockquote class="r-quote">${escape(doc.excerpt)}</blockquote><p class="r-callout">${escape(doc.supports)}</p>${origin ? `<p class="r-small">转引自：${evidence(origin.id)}；属于同一来源链。</p>` : ''}`;
  }

  /** 单一人民币快照计算；任何价格、数量、成本缺失均保留未知，不把缺数当零。 */
  function positionValue(position) {
    const s = stock(position.stockId), bar = s?.bars.find(b => b.date === data.portfolio.asOf);
    const valid = bar && Number.isFinite(bar.close) && bar.close > 0 && Number.isFinite(position.quantity) && position.quantity >= 0 && Number.isFinite(position.unitCost) && position.unitCost > 0;
    const marketValue = valid ? position.quantity * bar.close : null;
    const cost = valid ? position.quantity * position.unitCost : null;
    const pnl = valid ? marketValue - cost : null;
    return { ...position, stock: s, price: bar?.close ?? null, marketValue, cost, pnl, rate: cost > 0 ? pnl / cost : null };
  }

  document.querySelectorAll('[data-as-of]').forEach(el => { el.textContent = data.asOf; el.dateTime = data.asOf; });
  $('notes-toggle')?.addEventListener('change', event => {
    document.querySelectorAll('.data-notes').forEach(note => { note.hidden = !event.target.checked; });
    window.dispatchEvent(new Event('resize'));
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-evidence]');
    if (!button) return;
    const doc = data.documents.find(d => d.id === button.dataset.evidence);
    if (!doc) return;
    $('evidence-content').innerHTML = docCard(doc);
    if (!$('evidence-dialog').open) $('evidence-dialog').showModal();
  });
  $('evidence-close')?.addEventListener('click', () => $('evidence-dialog').close());
  window.WolfUI = Object.freeze({ data, $, escape, number, pct, tone, stock, thesis, link, stockLink, evidence, pills, selectOptions, selectedId, docCard, positionValue });
}());
