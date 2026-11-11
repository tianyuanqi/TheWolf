(function () {
  'use strict';
  const ui = window.WolfUI, { $, data, escape: e, number: n } = ui;
  const snapshot = JSON.parse(JSON.stringify(data.portfolio));
  let message = '';

  /** 按同一截至日、人民币和手填成本计算本页快照；不模拟历史账户收益。 */
  function render() {
    const rows = snapshot.positions.map(ui.positionValue);
    const complete = rows.every(r => Number.isFinite(r.marketValue) && Number.isFinite(r.cost)) && Number.isFinite(snapshot.cash);
    const value = complete ? rows.reduce((sum, r) => sum + r.marketValue, 0) : null;
    const cost = complete ? rows.reduce((sum, r) => sum + r.cost, 0) : null;
    const total = complete ? value + snapshot.cash : null;
    const pnl = complete ? value - cost : null;
    $('portfolio-summary').innerHTML = `<div class="r-grid"><div class="r-card"><p class="r-small">总资产 · 人民币</p><p class="r-stat r-hero-stat">${n(total)} <small>元</small></p><p class="r-muted">现金与持仓市值之和</p></div><div class="r-card"><p class="r-small">持仓市值</p><p class="r-stat">${n(value)} <small>元</small></p><p class="r-muted">现金 ${n(snapshot.cash)} 元 · ${total > 0 ? n(snapshot.cash / total * 100) + '%' : '占比未知'}</p></div><div class="r-card"><p class="r-small">持仓浮动盈亏</p><p class="r-stat ${ui.tone(pnl)}">${pnl > 0 ? '+' : ''}${n(pnl)} <small>元</small></p><p class="r-muted">相对手填成本 <span class="${ui.tone(pnl)}">${ui.pct(cost > 0 ? pnl / cost : null)}</span></p></div></div><p class="r-callout">手工快照截至 ${snapshot.asOf}。浮动盈亏未计分红、税费与历史已实现盈亏。</p>
      <details class="r-details"><summary>试填持仓快照</summary><form class="r-form" id="snapshot-form"><div class="r-grid">${snapshot.positions.map((p, i) => `<div class="r-card"><h3>${e(ui.stock(p.stockId).name)}</h3><label>数量（股）<input name="quantity-${i}" type="number" min="0" step="1" required value="${p.quantity}"></label><label>手填单位成本（元）<input name="cost-${i}" type="number" min="0.01" step="0.01" required value="${p.unitCost}"></label></div>`).join('')}<label>现金（元）<input type="number" min="0" step="0.01" name="cash" required value="${snapshot.cash}"></label></div><div class="r-action"><button class="r-primary">模拟更新快照</button><span class="r-disclosure">只用于演示，刷新还原</span></div></form></details><p id="snapshot-status" class="r-status" role="status">${e(message)}</p>`;
    $('portfolio-positions').innerHTML = `<div class="r-table-wrap"><table class="r-table"><caption class="sr-only">模拟持仓、浮动盈亏与原理由</caption><thead><tr><th>公司／持有时间</th><th class="r-numeric">股数／现价</th><th class="r-numeric">市值／资产占比</th><th class="r-numeric">浮动盈亏／成本</th><th>当前理由与决定</th></tr></thead><tbody>${rows.map(r => {
      const t = ui.thesis(r.thesisId), days = Math.floor((Date.parse(snapshot.asOf + 'T00:00:00Z') - Date.parse(r.firstBoughtAt + 'T00:00:00Z')) / 86400000);
      const weight = total > 0 ? r.marketValue / total : null;
      return `<tr><td>${ui.stockLink(r.stockId)}<small>${e(r.stock.code)} · ${days}自然日</small><small>首次买入 ${r.firstBoughtAt}</small></td><td class="r-numeric">${n(r.quantity, 0)} 股<small>${n(r.price)} 元</small></td><td class="r-numeric">${n(r.marketValue)} 元<small>${weight === null ? '—' : n(weight * 100) + '%'}</small><div class="r-weight"><i style="width:${weight === null ? 0 : weight * 100}%"></i></div></td><td class="r-numeric"><span class="${ui.tone(r.pnl)}">${r.pnl > 0 ? '+' : ''}${n(r.pnl)} 元</span><small class="${ui.tone(r.rate)}">${ui.pct(r.rate)}</small><small>单位成本 ${n(r.unitCost)} 元</small></td><td>${ui.link('thesis', t.title, { thesis: t.id })}<small>${e(t.decision)} · ${e(t.confidence)}</small><small>最新记录 ${t.versions.at(-1).date}</small></td></tr>`;
    }).join('')}</tbody></table></div>`;
    const ids = new Set(snapshot.positions.filter(p => p.quantity > 0).map(p => p.stockId));
    const reviews = data.reviews.filter(r => ids.has(ui.thesis(r.thesisId).stockId)).slice().sort((a, b) => a.due.localeCompare(b.due));
    $('portfolio-attention').innerHTML = `<div class="r-grid r-grid-two"><article class="r-card"><p class="r-eyebrow">REVIEW NEXT</p><h3>下一次检查什么</h3><div class="r-list">${reviews.map(r => `<div class="r-list-row"><div>${ui.link('review', ui.thesis(r.thesisId).title, { review: r.id })}<p class="r-small">${r.due} · ${e(r.question)}</p></div><span class="r-pill ${r.due <= data.asOf ? 'r-pill-attention' : ''}">${r.due <= data.asOf ? '已到期' : '待到期'}</span></div>`).join('') || '<p class="r-muted">当前快照没有正数量持仓。</p>'}</div></article><article class="r-card"><p class="r-eyebrow">RELATED EVENTS</p><h3>持仓相关材料</h3><div class="r-list">${data.events.filter(v => ids.has(v.stockId)).map(v => `<div>${ui.link('news', v.title, { event: v.id })}<p class="r-small">${v.publishedAt} · ${ui.stock(v.stockId).name}</p></div>`).join('') || '<p class="r-muted">暂无关联事件。</p>'}</div></article></div>`;
    $('snapshot-form').addEventListener('submit', event => {
      event.preventDefault(); const form = new FormData(event.target);
      const positions = snapshot.positions.map((p, i) => ({ ...p, quantity: Number(form.get('quantity-' + i)), unitCost: Number(form.get('cost-' + i)) }));
      const cash = Number(form.get('cash'));
      if (!Number.isFinite(cash) || cash < 0 || positions.some(p => !Number.isInteger(p.quantity) || p.quantity < 0 || !Number.isFinite(p.unitCost) || p.unitCost <= 0)) { $('snapshot-status').textContent = '请填写有效的非负整数股数、正数成本和非负现金。'; return; }
      snapshot.positions = positions; snapshot.cash = cash; message = '已在本页模拟更新；切页或刷新后恢复示例。'; render();
    });
  }
  render();
}());
