// Navigation works independently of the desk's first network request.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const body = document.body, rail = byId('rail'), main = byId('desk');
  const toggle = byId('railToggle'), opener = byId('menuBtn'), scrim = byId('scrim');
  const treeToggle = byId('treeToggle'), tree = byId('libTree');
  const account = byId('who'), menu = byId('whoMenu'), tip = byId('railTip');
  const actions = byId('accountActions').content;
  const narrow = matchMedia('(max-width: 1180px)'), phone = matchMedia('(max-width: 760px)');
  let dockedOpen = true;

  function showMenu(open) {
    tip.hidden = true;
    menu.hidden = !open;
    account.setAttribute('aria-expanded', String(open));
    menu.textContent = '';
    if (!open) return;
    menu.append(actions.cloneNode(true));
    menu.querySelector('a').focus();
  }
  account.onclick = () => showMenu(menu.hidden);
  function dismiss(event) {
    if (!menu.hidden && !menu.contains(event.target) && !account.contains(event.target)) showMenu(false);
  }
  document.addEventListener('click', dismiss);
  document.addEventListener('focusin', dismiss);

  if (treeToggle) treeToggle.onclick = () => {
    tree.inert = !tree.inert;
    treeToggle.setAttribute('aria-expanded', String(!tree.inert));
    treeToggle.setAttribute('aria-label', tree.inert ? '展开题库分类' : '收起题库分类');
    tree.querySelectorAll('a').forEach(a => a.tabIndex = tree.inert ? -1 : 0);
  };

  function setRail(open, focus = false) {
    if (!menu.hidden) showMenu(false);
    tip.hidden = true;
    if (!narrow.matches) dockedOpen = open;
    const overlay = open && narrow.matches;
    body.dataset.rail = open ? 'open' : 'closed';
    scrim.hidden = !overlay;
    rail.inert = phone.matches && !open;
    main.inert = byId('appbar').inert = overlay;
    toggle.setAttribute('aria-label', phone.matches ? '关闭导航' : open ? '收起侧栏' : '展开侧栏');
    toggle.setAttribute('aria-expanded', String(open));
    opener.setAttribute('aria-expanded', String(open && phone.matches));
    if (focus) (rail.inert ? opener : toggle).focus({preventScroll: true});
  }
  function resize() {
    const focus = rail.contains(document.activeElement) || document.activeElement === opener;
    setRail(!narrow.matches && dockedOpen, focus);
  }
  resize();
  narrow.addEventListener('change', resize);
  phone.addEventListener('change', resize);
  toggle.onclick = () => setRail(body.dataset.rail !== 'open', true);
  opener.onclick = () => setRail(true, true);
  scrim.onclick = () => setRail(false, true);

  document.addEventListener('keydown', event => {
    if (event.isComposing || event.defaultPrevented || byId('installPanel')?.open) return;
    if (event.key === 'Escape') {
      tip.hidden = true;
      if (!menu.hidden) {
        showMenu(false);
        account.focus();
      } else if (!scrim.hidden) setRail(false, true);
      return;
    }
    if (event.key !== 'Tab' || scrim.hidden) return;
    const stops = [...rail.querySelectorAll('button,a[href]')].filter(el =>
      !el.closest('[inert]') && el.tabIndex >= 0 && el.getClientRects().length);
    const first = stops[0], last = stops[stops.length - 1];
    if (document.activeElement === (event.shiftKey ? first : last)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  });

  function syncRoute() {
    const key = location.hash.slice(1).split('-')[0];
    const kind = window.PracticeLibraryV2?.subject(location.hash);
    const current = kind ? 'library' : ['mock','review','words','settings'].includes(key) ? key : 'home';
    if (window.PracticeLibraryV2) {
      for (const link of tree.querySelectorAll('[data-sub]')) {
        if (link.dataset.sub === kind) link.setAttribute('aria-current','page');
        else link.removeAttribute('aria-current');
      }
    }
    for (const link of rail.querySelectorAll('[data-route]')) {
      if (link.dataset.route === current) {
        link.setAttribute('aria-current','page');
        byId('pageLabel').textContent = key === 'tasks' ? '全部任务' : link.getAttribute('aria-label');
      } else link.removeAttribute('aria-current');
    }
  }
  function leaveRail() {
    if (!menu.hidden) showMenu(false);
    if (!scrim.hidden) setRail(false);
    main.focus({preventScroll: true});
  }
  rail.addEventListener('click', event => {
    if (event.target.closest('a[href]') && !event.metaKey && !event.ctrlKey && !event.shiftKey)
      leaveRail();
  });
  syncRoute();
  addEventListener('hashchange', () => {
    syncRoute();
    leaveRail();
    if (location.hash !== '#practiceAssignedTasks') window.scrollTo(0, 0);
  });
  // A paper can have changed both the local round and its server status while we were frozen.
  addEventListener('pageshow', event => {
    if (event.persisted && !PracticeAccount.stale) location.reload();
  });
  byId('content').addEventListener('desk-unavailable', () => {
    byId('recent').textContent = '暂时无法加载记录';
    byId('pcard').hidden = byId('pring').hidden = true;
  });

  const scroller = rail.querySelector('.rail-body');
  const hint = () => scroller.classList.toggle('more',
    scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop > 4);
  scroller.addEventListener('scroll', hint, {passive: true});
  const observer = new ResizeObserver(hint);
  observer.observe(scroller);
  if (tree) observer.observe(tree);
  observer.observe(byId('recent'));

  function showTip(event) {
    const target = event.target.closest('[aria-label]');
    if (phone.matches || body.dataset.rail !== 'closed' || !menu.hidden ||
        !target?.matches('a,button') || event.pointerType === 'touch') return;
    tip.textContent = target.getAttribute('aria-label');
    tip.hidden = false;
    const rect = target.getBoundingClientRect();
    tip.style.top = Math.max(4, Math.min(innerHeight - tip.offsetHeight - 4,
      rect.top + (rect.height - tip.offsetHeight) / 2)) + 'px';
  }
  rail.addEventListener('pointerover', showTip);
  rail.addEventListener('focusin', showTip);
  for (const name of ['pointerout','focusout','scroll']) {
    rail.addEventListener(name, () => { tip.hidden = true; }, true);
  }
})();
