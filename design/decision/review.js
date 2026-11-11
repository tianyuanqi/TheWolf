(function () {
  'use strict';
  const ui = window.WolfUI, { $, data, escape: e } = ui;
  const records = data.reviews.map(r => ({ ...r, saved: null }));
  let current = ui.selectedId('review', records), filter = '';
  $('review-list').innerHTML = `<div class="r-filter"><label>复核状态<select id="review-filter">${ui.selectOptions([['', '全部'], ['due', '已到期'], ['future', '未到期'], ['done', '本页已复核']], '')}</select></label><p class="r-small">到期判断基于示例截至日 ${data.asOf} · ${records.length}条示例</p></div><div class="r-grid" id="review-cards"></div>`;
  function renderList() {
    const rows = records.filter(r => !filter || (filter === 'done' ? r.saved : !r.saved && (filter === 'due' ? r.due <= data.asOf : r.due > data.asOf))).sort((a, b) => a.due.localeCompare(b.due));
    $('review-cards').innerHTML = rows.length ? rows.map(r => `<button class="r-card r-card-button ${r.id === current ? 'r-card-selected' : ''}" data-review="${r.id}" aria-pressed="${r.id === current}"><span class="r-pill ${!r.saved && r.due <= data.asOf ? 'r-pill-attention' : ''}">${r.saved ? '本页已复核' : r.due <= data.asOf ? '已到期' : '未到期'}</span><h3>${e(ui.stock(ui.thesis(r.thesisId).stockId).name)}</h3><p>${e(ui.thesis(r.thesisId).title)}</p><p class="r-small">${r.due} · ${e(r.trigger)}</p></button>`).join('') : '<p class="r-empty">这个筛选条件下没有复核事项。</p>';
  }

  function renderDetail() {
    const r = records.find(r => r.id === current), t = ui.thesis(r.thesisId), stock = ui.stock(t.stockId);
    const then = stock.bars.findLast(b => b.date <= t.createdAt), now = stock.bars.find(b => b.date === data.asOf);
    const priceChange = then && now ? now.close / then.close - 1 : null;
    $('review-compare').innerHTML = `<div class="r-selection"><h2>${e(t.title)}</h2>${ui.stockLink(stock.id)}${ui.link('thesis', '完整原记录 →', { thesis: t.id })}</div><div class="r-grid r-grid-two"><article class="r-card"><p class="r-eyebrow">THEN / 当时</p><h3>${t.createdAt} · ${e(t.provenance)}</h3><blockquote class="r-quote">${e(t.original)}</blockquote><p class="r-muted">${e(r.prior)}</p><p class="r-small">当时材料：${ui.evidence(t.hypotheses[0].support)}</p></article><article class="r-card"><p class="r-eyebrow">NOW / 本次检查</p><h3>${e(r.outcome)} <span class="r-pill">个人判断示例</span></h3><p>${e(r.current)}</p><p class="r-callout"><strong>还需要回答</strong>${e(r.question)}</p><div class="r-list">${r.evidenceIds.map(id => `<div>${ui.evidence(id)}</div>`).join('')}</div></article></div><div class="r-callout"><strong>价格结果与判断兑现分别看</strong>从记录参考日 ${then?.date ?? '未知'} 的 ${ui.number(then?.close)} 元，到 ${data.asOf} 的 ${ui.number(now?.close)} 元，价格变化 <span class="${ui.tone(priceChange)}">${ui.pct(priceChange)}</span>。这只是价格比较；不是实际账户收益，也不能据此证明当时的理由正确。</div>`;
    const saved = r.saved;
    $('review-conclusion').innerHTML = `<form class="r-form" id="review-form"><div class="r-grid r-grid-two"><div class="r-form"><label>我的复核结论<select name="result" required>${ui.selectOptions([['', '请选择你的结论'], ...['维持判断', '修改判断', '放弃判断'].map(s => [s, s])], saved?.result ?? '')}</select></label><label>为什么做出这个结论<textarea name="reason" required placeholder="哪些证据改变或维持了你的判断？">${e(saved?.reason ?? '')}</textarea></label></div><div class="r-form"><label>仍未知的事项／下一次观察条件<textarea name="unknown" placeholder="允许未知，不必强行得到答案">${e(saved?.unknown ?? r.question)}</textarea></label><label>下次复核日期<input name="next" type="date" min="${data.asOf}" required value="${e(saved?.next ?? '')}"></label></div></div><div class="r-action"><button class="r-primary">模拟保存本次复核</button><span class="r-disclosure">切页或刷新恢复待复核示例</span></div><p class="r-status" id="review-status" role="status">${saved ? '已在本页模拟保存，下次复核 ' + e(saved.next) + '。' : ''}</p></form><div id="review-saved"></div>`;
    $('review-form').addEventListener('submit', event => {
      event.preventDefault(); const form = new FormData(event.target);
      const reason = form.get('reason').trim(), next = form.get('next');
      if (!form.get('result') || !reason || next <= data.asOf) { $('review-status').textContent = '请选择结论、填写理由，并选择晚于示例截至日的下次复核日期。'; return; }
      r.saved = { result: form.get('result'), reason, unknown: form.get('unknown').trim(), next };
      renderList(); $('review-status').textContent = '已在本页模拟保存，下次复核 ' + next + '；刷新恢复示例。';
      $('review-saved').innerHTML = `<div class="r-callout"><strong>${e(r.saved.result)} · 本页模拟记录</strong>${e(reason)}<p>仍未知／观察条件：${e(r.saved.unknown || '未填写')}</p></div>`;
    });
  }
  $('review-filter').addEventListener('change', event => { filter = event.target.value; renderList(); });
  $('review-cards').addEventListener('click', event => { const b = event.target.closest('[data-review]'); if (!b) return; current = b.dataset.review; renderList(); renderDetail(); $('review-cards').querySelector(`[data-review="${current}"]`)?.focus({ preventScroll: true }); });
  renderList(); renderDetail();
}());
