(function () {
  'use strict';
  const pages = [
    ['overview', '行情总览', 'M3 14l5-5 4 3 6-8M15 4h3v3'],
    ['fund-flows', '大资金动向', 'M4 5v14h16M8 15V9m5 6V5m5 10v-4'],
    ['volume-price', '量价分析', 'M4 17V9m5 8V4m5 13v-6m5 6V7'],
    ['themes', '题材概念', 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z'],
    ['stock-query', '标的查询', 'M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0'],
    ['news', '大事新闻', 'M5 4h14v16H5zM8 8h8M8 12h8M8 16h5']
  ];
  const decisions = [
    ['portfolio', '持仓总览', 'M4 20V9l8-5 8 5v11H4zM9 20v-6h6v6'],
    ['thesis', '买入理由与假设记录', 'M5 4h14v16H5zM8 8h8M8 12h8M8 16h5'],
    ['review', '复核清单', 'M4 5h16v15H4zM8 11l3 3 6-7']
  ];
  const current = document.body.dataset.page;
  /** 页路径与主题统一生成，保留证券、事件和记录定位参数。 */
  function pageUrl(page, params = {}) {
    const folder = page === 'data-console' ? 'workspace' : decisions.some(item => item[0] === page) ? 'decision' : 'market';
    const search = new URLSearchParams(params);
    const filename = page === 'stock-query' ? 'stock-query-sketch' : page;
    if (document.documentElement.dataset.theme === 'dark') search.set('theme', 'dark');
    return '../' + folder + '/' + filename + '.html' + (search.size ? '?' + search.toString() : '');
  }
  window.WolfNav = Object.freeze({ url: pageUrl });
  // 旧入口只定位到统一查询页，继续沿用本地文件与主题。
  if (document.body.dataset.redirectPage === 'stock-query') {
    const target = new URL(pageUrl('stock-query'), location.href);
    target.search = location.search;
    target.hash = location.hash;
    if (document.body.dataset.initialKind === 'etf') {
      if (!target.searchParams.has('etf')) target.searchParams.set('etf', '');
      // 部分浏览器按文件隔离 localStorage，旧 ETF 页仅传递本地示例的收藏编号。
      try {
        const ids = JSON.parse(localStorage.getItem('thewolf.design.etf-query.favorites.v1') || '[]');
        if (Array.isArray(ids) && ids.length) target.searchParams.set('legacyEtfFavorites', ids.filter(id => typeof id === 'string').join(','));
      } catch { /* 旧收藏不可读时仍可查看详情。 */ }
    }
    document.getElementById('stock-query-entry').href = target.href;
    location.replace(target.href);
    return;
  }
  const nav = document.getElementById('site-nav');
  // 所有页面共用此模块；数据说明见 shared/navigation.md。
  nav.dataset.module = 'shared.navigation';
  nav.dataset.status = '草稿';
  const icon = path => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
  nav.innerHTML = `
    <a class="brand" href="../market/overview.html" aria-label="TheWolf 行情总览">
      <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6z"/><path d="M8 13l8 10 8-10M16 23v5"/></svg>
      <span>THE WOLF<small>个人研究工作台</small></span>
    </a>
    <p class="nav-group">市场研究</p>
    <nav aria-label="市场研究">${pages.map(([id, name, path]) => `<a href="${pageUrl(id)}"${current === id ? ' aria-current="page"' : ''}>${icon(path)}<span>${name}</span>${current === id ? '<i aria-hidden="true"></i>' : ''}</a>`).join('')}</nav>
    <div class="future-group"><p class="nav-group">持仓与决策</p><nav aria-label="持仓与决策">${decisions.map(([id, name, path]) => `<a href="${pageUrl(id)}"${current === id ? ' aria-current="page"' : ''}>${icon(path)}<span>${name}</span>${current === id ? '<i aria-hidden="true"></i>' : ''}</a>`).join('')}</nav></div>
    <nav class="console-nav" aria-label="工作台"><a href="${pageUrl('data-console')}"${current === 'data-console' ? ' aria-current="page"' : ''}>${icon('M3 4h18v16H3zM3 9h18M9 9v11')}<span>数据控制台</span>${current === 'data-console' ? '<i aria-hidden="true"></i>' : ''}</a></nav>
    <div class="nav-bottom"><span class="status-dot" aria-hidden="true"></span>离线设计稿<span class="nav-version">01</span></div>`;

  const themeButton = document.createElement('button');
  themeButton.id = 'theme-toggle';
  themeButton.type = 'button';
  themeButton.className = 'outline-button';
  themeButton.textContent = '深色模式';
  (document.querySelector('.top-actions') || document.querySelector('.topbar')).append(themeButton);

  /** 默认浅色；主题通过页面 URL 传递，不依赖 file:// 下不稳定的存储或系统主题。 */
  function applyTheme(theme, updateAddress) {
    const dark = theme === 'dark';
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    themeButton.setAttribute('aria-label', '深色备选主题');
    themeButton.setAttribute('aria-pressed', String(dark));
    themeButton.textContent = dark ? '浅色模式' : '深色模式';
    themeButton.title = dark ? '切换到默认浅色主题' : '切换到深色备选主题';
    document.querySelectorAll('a[href]').forEach(link => {
      if (link.getAttribute('href').startsWith('#')) return;
      const url = new URL(link.getAttribute('href'), location.href);
      if (url.protocol !== location.protocol || !url.pathname.endsWith('.html')) return;
      if (dark) url.searchParams.set('theme', 'dark'); else url.searchParams.delete('theme');
      link.href = url.href;
    });
    if (updateAddress) {
      const url = new URL(window.location.href);
      if (dark) url.searchParams.set('theme', 'dark'); else url.searchParams.delete('theme');
      try {
        window.history.replaceState(null, '', url.href);
      } catch (error) {
        // 部分浏览器不允许修改 file URL；当前主题和导航仍生效，刷新则使用原 URL。
        if (error.name !== 'SecurityError') throw error;
      }
    }
    document.dispatchEvent(new Event('wolf-theme-change'));
  }

  themeButton.addEventListener('click', () => {
    applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true);
  });
  applyTheme(new URLSearchParams(window.location.search).get('theme'), false);

  const toggle = document.getElementById('nav-toggle');
  toggle.addEventListener('click', () => {
    const expanded = document.body.classList.toggle('nav-open');
    toggle.setAttribute('aria-expanded', String(expanded));
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.body.classList.contains('nav-open')) {
      document.body.classList.remove('nav-open');
      toggle.setAttribute('aria-expanded', 'false');
      toggle.focus();
    }
  });
  document.getElementById('nav-backdrop').addEventListener('click', () => {
    document.body.classList.remove('nav-open');
    toggle.setAttribute('aria-expanded', 'false');
    toggle.focus();
  });
}());
