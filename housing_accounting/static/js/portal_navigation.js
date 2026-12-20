(function () {
  const keyFor = (menu) => `society-portal-tab:${menu}`;

  function syncHeaderOffset() {
    const header = document.querySelector('.main-header');
    if (!header) return;
    document.documentElement.style.setProperty('--portal-header-height', `${Math.ceil(header.getBoundingClientRect().height)}px`);
  }

  function activateTab(tab, focus) {
    const list = tab.closest('[data-portal-tabs]');
    if (!list) return;
    const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
    tabs.forEach((item) => {
      const active = item === tab;
      item.classList.toggle('is-active', active);
      item.setAttribute('aria-selected', String(active));
      item.tabIndex = active ? 0 : -1;
    });
    sessionStorage.setItem(keyFor(list.dataset.menu), tab.dataset.portalTab);
    tab.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
    if (focus) tab.focus();
  }

  function initialize(root = document) {
    root.querySelectorAll('[data-portal-tabs]').forEach((list) => {
      if (list.dataset.initialized) return;
      list.dataset.initialized = 'true';
      const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
      if (!tabs.length) return;
      const remembered = sessionStorage.getItem(keyFor(list.dataset.menu));
      const currentPath = window.location.pathname;
      const matchingRoute = tabs
        .filter((tab) => {
          const path = new URL(tab.href).pathname;
          return path === currentPath || (path !== '/' && currentPath.startsWith(path));
        })
        .sort((left, right) => new URL(right.href).pathname.length - new URL(left.href).pathname.length)[0];
      const selected = matchingRoute || tabs.find((tab) => tab.dataset.portalTab === remembered) || tabs.find((tab) => tab.getAttribute('aria-selected') === 'true') || tabs[0];
      activateTab(selected, false);
      list.addEventListener('keydown', (event) => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        event.preventDefault();
        const current = tabs.indexOf(document.activeElement);
        const step = event.key === 'ArrowRight' ? 1 : -1;
        const next = tabs[(Math.max(0, current) + step + tabs.length) % tabs.length];
        activateTab(next, true);
        next.click();
      });
      list.addEventListener('click', (event) => {
        const tab = event.target.closest('[role="tab"]');
        if (tab) activateTab(tab, false);
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    syncHeaderOffset();
    initialize();
    if ('ResizeObserver' in window) new ResizeObserver(syncHeaderOffset).observe(document.querySelector('.main-header'));
    window.addEventListener('resize', syncHeaderOffset, { passive: true });
  });
  document.addEventListener('htmx:afterSwap', (event) => initialize(event.target));
  document.addEventListener('htmx:afterSettle', () => initialize());
})();
