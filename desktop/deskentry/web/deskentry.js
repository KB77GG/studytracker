(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const desk = el('desk'), content = el('content'), shelf = window.SageShelf;
  const session = window.SageResume, tasks = window.DesktopTasks;
  const routes = window.SageRoutes;
  if (document.body.hasAttribute('data-routes') && !routes) return;
  if (!desk || !session || !shelf || !tasks || !window.SageTaskResume) return;
  // Keep the native reload link until the mask and actual rail controller
  // are both present. Probe the unavailable event while the desk is hidden.
  if (getComputedStyle(desk).getPropertyValue('--desk-shield').trim() !== 'ready') return;
  const jump = el('rail').querySelector('.desk-jump');
  jump.hidden = false;
  content.dispatchEvent(new Event('desk-unavailable'));
  if (!jump.hidden) return;
  const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
  const visible = target => target && !target.hidden && target.getClientRects().length;
  const innerBack = shelf.back;
  let visit, clear, anchor, filters, library, quick, home, deskOrigin, hash = '', armed = false;
  let probe, turn = 0, frozen = false, blurred = false, target, checking;
  const shielded = () => !el('shield').hidden;

  function captions() {
    el('chooseSample').textContent = t('选一位学员进入学习桌。两位学员的记录各自保存。',
      'Open the study desk. Each sample student has a separate history.');
    el('free').textContent = t('自由阅读', 'Free reading');
    el('task').textContent = t('任务精读', 'Assignment');
    el('toDesk').textContent = t('回学习桌', 'Study desk');
    el('toDesk').title = t('回到学习桌，保持登录', 'Return to the study desk and stay signed in');
    if (routes) return routes.captions();
    el('deskHeading').textContent = t('学习桌', 'Study desk');
    el('deskNote').textContent = t('本机演练 · 仅含精读，不交卷。换人请先退出账号。',
      'Local reading demo · No submissions. Sign out before switching students.');
    el('deskFree').textContent = t('自由阅读 · 选篇', 'Free reading');
    el('deskTasks').textContent = t('我的精读任务', 'My assignments');
    el('rail').setAttribute('aria-label', t('学习导航', 'Study navigation'));
    for (const [id, name] of [['deskReading', t('逐句精读', 'Reading study')],
      ['deskRecent', t('最近学习', 'Continue reading')]]) {
      el(id).querySelector('h2').textContent = name;
      el('rail').querySelector('[aria-controls='+id+']').textContent = name;
    }
  }

  // Use the real in-page rail controller. It focuses a section, never grants
  // access. Only the current, verified listing can supply working actions.
  function recent() {
    el('deskRecent').hidden = el('deskResume').hidden && el('deskTaskResume').hidden;
    if (!routes) el('rail').hidden = el('deskRecent').hidden;
  }

  function leave(button, next, open) {
    if (desk.hidden || shielded()) return;
    anchor = {id:button.id, view:shelf.viewport(button)};
    open(next);
  }

  function show(data, choice, open) {
    if (data.scope !== 'free' || !home) throw new Error('Missing desk snapshot');
    window.SageRetain.setting(data.retained);
    window.SageRetain.footer();
    el('notice').textContent = '';
    el('deskFree').onclick = () => leave(el('deskFree'), {mode:'free', ...library}, open);
    el('deskTasks').onclick = () => leave(el('deskTasks'), {mode:'task'}, open);
    const last = data.items.find(row => row.passage && row.passage === data.resume);
    if (last && last.position > 0) {
      const button = el('deskResume');
      const label = document.createElement('small'), title = document.createElement('span');
      label.textContent = t('自由阅读 · 读到第 '+last.position+' / '+last.total+' 句',
        'Free reading · Sentence '+last.position+' of '+last.total);
      title.lang = 'en';
      title.textContent = last.title;
      button.replaceChildren(label, title);
      button.hidden = false;
      button.onclick = () => leave(button, {route:'study', mode:'free', quick:true, ticket:data.ticket,
        passage:last.passage, book:last.book, location:shelf.locationOf(last)}, open);
    }
    const task = el('deskTaskResume');
    window.SageTaskResume.attach(data, () => null, next => leave(task, {...next, quick:true}, open), task);
    recent();
    if (routes) return routes.present(() => restore());
    restore();
  }

  function restore() {
    el('gate').hidden = true;
    desk.hidden = false;
    document.querySelector('footer').hidden = !!routes;
    content.setAttribute('aria-busy','false');
    if (!routes) content.dispatchEvent(new Event('desk-ready'));
    const source = anchor && el(anchor.id);
    const button = visible(source) ? source :
      el(anchor?.id === 'deskTaskResume' ? 'deskTasks' : 'deskFree');
    if (anchor) shelf.restore(button, anchor.view);
    else button.focus({preventScroll:true});
  }

  // Keep only navigation preferences across trips. Do not retain a row,
  // title, grant, or ticket. Reapply filters against the new authorized list.
  function remember() {
    if (el('shelf').hidden || !el('collection').hidden || el('closeMarks')) return;
    const book = el('bookPicker')?.value || el('covers').querySelector('[aria-pressed=true]')?.dataset.book;
    const test = Number(el('tests').querySelector('[aria-pressed=true]')?.dataset.test);
    library = {query:el('search').value, place:{book, manual:true, target:'search',
      tests:book && test ? [[book,test]] : []}};
  }

  function filter(data, choice) {
    const list = el('taskList');
    if (!list.children.length) return;
    const tools = document.createElement('div'), input = document.createElement('input');
    const select = document.createElement('select'), feedback = document.createElement('span');
    tools.id = 'deskTools';
    input.id = 'deskQuery';
    input.type = 'search';
    input.autocomplete = 'off';
    input.maxLength = 120;
    input.placeholder = t('按篇名找任务', 'Find a title');
    input.setAttribute('aria-label',input.placeholder);
    select.id = 'deskFilter';
    select.setAttribute('aria-label',t('阅读进度', 'Reading progress'));
    select.add(new Option(t('全部', 'All'), 'all'));
    select.add(new Option(t('读过', 'Started'), 'resume'));
    select.add(new Option(t('未读', 'New'), 'ready'));
    feedback.setAttribute('role', 'status');
    tools.append(input, select, feedback);
    list.before(tools);
    const rows = [...list.children].map((button,i) => ({button,
      state:data.items[i].position ? 'resume' : 'ready',
      text:tasks.fold(button.querySelector('.taskCopy').innerText)}));
    const update = () => {
      filters = {query:input.value, filter:select.value};
      const matches = new Set(tasks.select(rows, filters.filter, filters.query));
      for (const row of rows) row.button.hidden = !matches.has(row);
      feedback.textContent = matches.size ? '' : t('没有匹配的任务，请更改筛选。', 'No matches. Change your filters.');
    };
    input.oninput = select.onchange = update;
    input.onkeydown = event => {
      if (event.key === 'Enter' && !event.isComposing) list.querySelector('button:not([hidden])')?.click();
    };
    input.value = filters?.query || '';
    select.value = filters?.filter || 'all';
    update();
    const returned = list.querySelector('.returned');
    if (returned?.hidden) {
      // A first edit can move the selected row out of New.
      select.value = 'all';
      update();
    }
    if (returned) shelf.restore(returned, choice.place);
    else (list.querySelector('button:not([hidden])') || input).focus({preventScroll:true});
    // Skip filtered-out buttons while retaining the list's DOM and click handlers.
    list.onkeydown = event => {
      if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const buttons = [...list.querySelectorAll('button:not([hidden])')];
      const at = buttons.indexOf(event.target);
      const dest = {ArrowDown:at+1, ArrowUp:at-1, Home:0, End:buttons.length-1};
      if (!Object.hasOwn(dest,event.key)) return;
      event.preventDefault();
      buttons[dest[event.key]]?.focus();
    };
  }

  function address(value) {
    hash = value;
    history.replaceState(null, '', location.pathname + hash);
  }

  function start(choice) {
    // The desk and shelf share a free listing. A desk recheck must not
    // default to the shelf, including after a full-page read failure.
    if (deskOrigin && !choice.mode && !choice.route && !location.hash) choice.desk = true;
    deskOrigin = home = !!choice.desk;
    quick = !!choice.quick;
    const mode = choice.fromShelf ? 'task' : choice.toShelf ? 'free' : choice.mode;
    address(home ? '' : mode ? '#'+mode : location.hash);
    if (!home && !armed) arm();
  }

  function reset(failed) {
    const active = session.active();
    if (active && !failed) remember();
    probe = checking = null;
    el('deskTools')?.remove();
    el('taskList').onkeydown = null;
    desk.hidden = true;
    content.setAttribute('aria-busy','true');
    if (routes) routes.reset(active, failed);
    else content.dispatchEvent(new Event('desk-unavailable'));
    for (const id of ['deskFree','deskTasks','deskResume','deskTaskResume']) {
      const button = el(id);
      button.onclick = null;
      if (id.endsWith('Resume')) {
        const fresh = button.cloneNode(false);
        fresh.hidden = true;
        button.replaceWith(fresh);
      }
    }
    recent();
    if (failed) quick = home = false;
    document.body.toggleAttribute('data-quick', active && quick);
    el('toDesk').hidden = !active || home;
    document.querySelector('.languages').hidden = !active || home;
    if (!active) {
      filters = library = anchor = null;
      deskOrigin = quick = home = false;
      hash = '';
      release();
    }
  }

  function reading() {
    el('toShelf').textContent = el('toDesk').textContent;
    el('toShelf').hidden = true;
    el('toDesk').focus({preventScroll:true});
  }

  function toDesk() {
    if (!session.active() || home || shielded() || window.SageCare.blocksBack()) return;
    if (quick && (!document.querySelector('main').hidden || !el('taskReview').hidden)) el('toShelf').click();
    else visit({desk:true});
  }

  function back() {
    if (routes?.back()) return true;
    if (!session.active() || home) return false;
    if (shielded() || innerBack()) return true;
    toDesk();
    return true;
  }

  // One same-document step, independent of the number of inner screens.
  // Re-arm only when needed. Never store learner state in browser history.
  function arm() {
    try {
      history.scrollRestoration = 'manual';
      history.pushState(null, '');
      armed = true;
    } catch { /* Sandboxed hosts can still use Esc and the buttons. */ }
  }

  function mount(open, erase) {
    visit = open;
    clear = erase;
    content.setAttribute('data-desk-started','');
    el('deskUnavailable').remove();
    el('toDesk').onclick = toDesk;
    shelf.back = back;
    routes?.mount(() => { if (!armed) arm(); }, () => visit({desk:true}));
    new MutationObserver(recent).observe(el('deskRecent').querySelector('.deskOptions'), {subtree:true, attributes:true, attributeFilter:['hidden'], childList:true});
    new MutationObserver(wake).observe(el('signIn'), {subtree:true, attributes:true, attributeFilter:['disabled','hidden']});
    content.addEventListener('desk-unavailable', () => {
      if (!desk.hidden) clear(true);
    });
    addEventListener('popstate', () => {
      address(session.active() ? hash : '');
      if (!armed) return;
      armed = false;
      if (back() && !home) arm();
    });
    addEventListener('keydown', event => {
      if (shielded() || (event.key === 'Escape' && event.repeat)) {
        event.stopImmediatePropagation();
        event.preventDefault();
      }
    }, true);
    document.addEventListener('visibilitychange', () => document.hidden ? pause() : wake());
    document.addEventListener('freeze', () => { frozen = true; pause(); });
    document.addEventListener('resume', () => { frozen = false; wake(); });
    addEventListener('blur', () => { blurred = true; pause(); });
    addEventListener('focus', () => { blurred = false; wake(); });
    addEventListener('pagehide', () => { blurred = frozen = false; });
  }

  function pause() {
    turn++;
    checking = null;
    if (!shielded()) target = document.activeElement;
    // The inline DOM property also applies if the stylesheet is detached
    // after initialization. Keep the top-layer dialogs covered as well.
    for (const child of document.body.children) {
      if (child.id !== 'shield') child.style.visibility = 'hidden';
    }
    document.documentElement.setAttribute('data-shield','');
    el('shield').textContent = t('正在核对访问权限…', 'Checking access…');
    el('shield').hidden = false;
  }

  function release() {
    turn++;
    checking = null;
    if (shielded()) for (const child of document.body.children) child.style.removeProperty('visibility');
    document.documentElement.removeAttribute('data-shield');
    el('shield').hidden = true;
    if (target?.isConnected && visible(target)) target.focus({preventScroll:true});
    target = null;
  }

  function watch(epoch, check, binding) {
    // Only a new visit or binding supersedes a pending check. The idle
    // timer reuses its binding, whereas moving to another word rotates it.
    if (probe?.epoch === epoch && probe.binding === binding) return;
    checking = null;
    probe = {epoch, binding, check};
    wake();
  }

  async function wake() {
    if (document.hidden || frozen || blurred || checking || !shielded()) return;
    if (!session.active()) {
      if (!el('loginA').disabled || !el('signIn').hidden && !el('tryEntry').hidden) release();
      return;
    }
    if (!probe) return; // Login, catalog rotation or a keep/clear in flight.
    const step = checking = {};
    try {
      const access = await probe.check();
      if (checking === step && routes) await routes.verify();
      if (checking !== step) return;
      if (access.signedIn !== true && access.ok !== true) throw new Error('Access not confirmed');
      window.SageTaskResume.refresh(access);
      window.SageCare.refresh(access);
      recent();
      release();
    } catch (error) {
      if (checking !== step) return;
      if (!error.status || error.status === 503) {
        el('shield').textContent = t('无法核对权限，正在重试…', 'Unable to confirm access. Retrying…');
        setTimeout(() => {
          if (checking === step) { checking = null; wake(); }
        }, 1200);
        return;
      }
      clear(true,error);
    }
  }

  window.SageDeskEntry = {mount, captions, watch, turn:() => turn, shielded, reset, start, show, filter, reading};
})();
