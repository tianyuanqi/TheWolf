(function () {
  'use strict';
  const ui = window.WolfUI, { $, data, escape: e } = ui;
  const records = JSON.parse(JSON.stringify(data.theses));
  let current = ui.selectedId('thesis', records);
  function render() {
    const t = records.find(t => t.id === current), stock = ui.stock(t.stockId);
    $('thesis-original').innerHTML = `<div class="r-filter"><label class="r-search">选择研究记录<select id="thesis-select">${ui.selectOptions(records.map(t => [t.id, ui.stock(t.stockId).name + ' · ' + t.title]), current)}</select></label><span>${ui.stockLink(stock.id)}</span></div><div class="r-grid r-grid-two"><div><p class="r-small">${t.createdAt} · ${e(t.provenance)} · ${e(t.confidence)}</p><h2 class="r-selection">${e(t.title)}</h2><blockquote class="r-quote">${e(t.original)}<footer>原话保留；后续修改作为补充记录追加。</footer></blockquote></div><div class="r-form"><label>这次补充的想法（可空）<textarea id="thesis-addition" placeholder="哪些想法发生变化，为什么？"></textarea></label><label>预期持有／观察时间<input id="thesis-horizon" value="${e(t.horizon)}" maxlength="80"></label><p class="r-small">随下方决定一起模拟保存。事后回忆不会变成当时记录。</p></div></div>`;
    $('thesis-hypotheses').innerHTML = `<div class="r-grid r-grid-two">${t.hypotheses.map((h, i) => `<article class="r-card"><p class="r-eyebrow">HYPOTHESIS ${i + 1} / 个人假设</p><h3>${e(h.text)}</h3><p class="r-small">当时依据：${ui.evidence(h.support)}</p><p class="r-callout"><strong>反证与未知</strong>${e(h.counter)}</p><p class="r-muted">要观察：${e(h.watch)}</p></article>`).join('')}</div><p class="r-callout"><strong>什么情况下重新考虑</strong>${e(t.reconsider)}</p>`;
    $('thesis-decision').innerHTML = `<div class="r-grid r-grid-two"><form class="r-form" id="decision-form"><label>这次决定<select name="decision">${ui.selectOptions(['买入', '继续持有', '不买', '继续研究', '卖出'].map(s => [s, s]), t.decision)}</select></label><label>决定的理由<textarea name="reason" required>${e(t.decisionReason)}</textarea></label><label>下次复核日期<input type="date" name="next" required value="${t.reviewAt}" min="${data.asOf}"></label><div class="r-action"><button class="r-primary">模拟保存决定</button><span class="r-disclosure">仅记录，不执行交易</span></div><p class="r-status" id="decision-status" role="status"></p></form><article class="r-card"><p class="r-eyebrow">DECISION HISTORY</p><h3>决定如何变化</h3><div class="r-timeline" id="decision-timeline"></div><div class="r-action">${ui.link('review', '对照资料进行复核 →', { review: data.reviews.find(r => r.thesisId === t.id).id })}</div></article></div>`;
    function timeline() {
      $('decision-timeline').innerHTML = t.versions.map(v => `<div><time>${v.date}</time><p><strong>${e(v.decision)}</strong> · ${e(v.note)}</p>${v.addition ? `<p class="r-muted">补充：${e(v.addition)}</p>` : ''}${v.horizon ? `<p class="r-small">观察时间：${e(v.horizon)} · 下次复核 ${e(v.next)}</p>` : ''}</div>`).join('');
    }
    timeline();
    $('thesis-select').addEventListener('change', event => { current = event.target.value; render(); $('thesis-select').focus(); });
    $('decision-form').addEventListener('submit', event => {
      event.preventDefault(); const form = new FormData(event.target), reason = form.get('reason').trim(), next = form.get('next');
      if (!reason || next <= data.asOf) { $('decision-status').textContent = '请填写理由，并选择晚于示例截至日的复核日期。'; return; }
      t.decision = form.get('decision'); t.decisionReason = reason; t.reviewAt = next; t.horizon = $('thesis-horizon').value.trim();
      t.versions.push({ date: data.asOf, decision: t.decision + '（本页模拟）', note: reason, addition: $('thesis-addition').value.trim(), horizon: t.horizon, next });
      timeline(); $('thesis-addition').value = ''; $('decision-status').textContent = '已追加本页模拟记录，原话与旧版本保留；刷新恢复示例。';
    });
  }
  render();
}());
