// Find, filter and resume assignments on the desktop learning desk.
// Works on the snapshot the desk already holds. It never decides whether a task may be opened:
// a row is actionable only when PracticeDeskV2 built a link for it.
(() => {
  'use strict';
  const FILTERS = [['all', '全部'], ['ready', '可开始'], ['resume', '继续做'], ['done', '已完成'],
    ['waiting', '待批改'], ['other', '其他']];
  const LABEL = Object.fromEntries(FILTERS);
  const KEY = 'desk-return';
  const PAPER = /^\/practice\/desktop\/(?:reading|listening|words)\//;
  const MAX_AGE = 12 * 60 * 60 * 1000;
  const previewDesk = owner => owner === 'offline' && location.protocol === 'sage-preview:' &&
    location.hostname === 'local' && location.href === 'sage-preview://local/practice/desktop/';

  const fold = value => String(value ?? '').normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
  const squash = value => value.replace(/ /g, '');
  const kindOf = t => t.desktop_reading ? 'reading' : t.desktop_listening ? 'listening' : t.kind;
  const subject = t => t.desktop_words || t.category === '词汇' ? '单词'
    : {reading: '阅读', listening: '听力'}[kindOf(t)] || '';
  function material(t) {
    const [, book, number] = /^ielts(\d+)_test(\d+)/.exec(t.material || '') || [];
    return book ? `剑雅 ${book} Test ${number}` : '';
  }

  // Finished, waiting and unavailable come first, so an old draft can never revive a task.
  function classify(t, link) {
    if (t.status === 'done') return 'done';
    if (t.status === 'submitted') return 'waiting';
    if (!link) return 'other';
    return t.draft?.count > 0 || t.draft?.unconfirmed || t.status === 'in_progress' ? 'resume' : 'ready';
  }

  // Only what the student can read on the desk. Newlines keep fields apart when spaces are ignored.
  const partOf = t => t.scope ? (kindOf(t) === 'reading' ? 'Passage ' : 'Part ') + t.scope : '';
  function searchable(t, name) {
    const part = partOf(t);
    const section = t.scope && kindOf(t) === 'listening' && 'Section ' + t.scope;
    return [name, material(t), part, section, subject(t), t.source_label, t.category, t.date, t.note]
      .filter(Boolean).map(fold).join('\n');
  }

  function matches(text, query) {
    const tight = squash(text);
    return fold(query).split(' ').every(word => text.includes(word) || tight.includes(word));
  }

  // One row per assignment id. Rows which look alike also show their number.
  function rows(tasks, {link, name, meta}) {
    const list = [...new Map(tasks.map(t => [t.id, t])).values()].map(t => {
      const title = name(t), href = link(t);
      return {t, id: t.id, name: title, link: href, state: classify(t, href),
        look: fold(title) + '\n' + fold(meta(t)), text: searchable(t, title)};
    });
    const looks = new Map();
    for (const r of list) looks.set(r.look, (looks.get(r.look) || 0) + 1);
    for (const r of list) if (looks.get(r.look) > 1) {
      r.mark = '作业 #' + r.id;
      r.text += '\n' + fold(r.mark);
    }
    return list;
  }

  const select = (list, filter, query) =>
    list.filter(r => (filter === 'all' || r.state === filter) && matches(r.text, query));

  // A record belongs to an assignment only through its attempt number and its task id.
  function reviews(list, records) {
    const papers = new Map();
    for (const r of list) {
      const paper = r.t.desktop_reading || r.t.desktop_listening;
      if (r.state === 'done' && r.link && paper?.attempt) papers.set(paper.attempt, {row: r, paper});
    }
    const used = new Set(), linked = [], loose = [];
    for (const record of records) {
      const hit = papers.get(record.id);
      const same = hit && record.task === hit.row.id && record.kind === kindOf(hit.row.t) &&
        record.material === hit.paper.material && Number(record.scope) === hit.paper.scope;
      if (same) used.add(record.id);
      if (!(record.wrong > 0 || record.correct < record.total)) continue;
      if (same) linked.push({...hit, wrong: record.wrong});
      else loose.push(record);
    }
    for (const [attempt, hit] of papers)
      if (!used.has(attempt) && hit.paper.correct < hit.paper.total) linked.push({...hit, wrong: 0});
    return {linked, loose};
  }

  const reviewLabel = r => r.paper.score_only ? '查看回执'
    : kindOf(r.row.t) === 'listening' ? '听力复盘' : '精读复盘';

  // Per window, used once. Written only when a paper is opened, never on the way out of the account.
  // The paper itself also reads the receipt which was chosen here, see desktop_receipt.js.
  function remember(store, state, now = Date.now()) {
    try {
      store.setItem(KEY, JSON.stringify({...state, at: now}));
      return true;
    } catch {
      // An older note would belong to another paper.
      try { store.removeItem(KEY); } catch { /* The desk opens on its default view. */ }
      return false;
    }
  }
  // Returned only for the paper which was opened from this desk. The note goes away in every case,
  // so a damaged, old or unrelated one is not found again.
  function recall(store, owner, referrer, origin, now = Date.now(), previewRows) {
    let saved;
    try {
      const note = store.getItem(KEY);
      store.removeItem(KEY);
      saved = JSON.parse(note);
      if (!owner || saved?.owner !== owner) return null;
      if (referrer === '' && previewRows && previewDesk(owner)) {
        // This custom scheme strips the referrer. Only the same canonical link in the
        // new snapshot can stand in for it. A writable task may have just been submitted.
        const task = previewRows.get(saved.id);
        if (!task?.link || task.link !== saved.path || !PAPER.test(saved.path) ||
            typeof saved.review !== 'boolean' || (saved.review && task.state !== 'done')) return null;
        const paper = task.t.desktop_reading || task.t.desktop_listening;
        if (((saved.review && paper) || saved.attempt !== null) &&
            (!paper || task.state !== 'done' || saved.attempt !== paper.attempt)) return null;
      } else {
        const from = new URL(referrer);
        if (from.origin !== origin || !PAPER.test(from.pathname) || from.pathname !== saved.path) return null;
      }
    } catch { return null; }
    if (!Number.isFinite(saved.at) || saved.at > now || now - saved.at > MAX_AGE) return null;
    if (!Object.hasOwn(LABEL, saved.filter) || typeof saved.query !== 'string' ||
        !Number.isSafeInteger(saved.id) || !Number.isFinite(saved.scroll)) return null;
    return saved;
  }

  // Keep the original material description unless the visible title names this exact paper and part.
  function describeLead(root, byId, today) {
    const id = root.querySelector('#heroGo')?.dataset.taskId;
    const row = byId.get(Number(id));
    if (!row || !row.t.date || !material(row.t) || !partOf(row.t)) return;
    const {t, mark} = row;
    if (!t.desktop_listening && !t.desktop_reading) return;
    const simple = text => fold(text).replace(/[ ·]/g, '');
    const title = simple(root.querySelector('#heroTitle').textContent);
    const full = simple(material(t) + subject(t) + partOf(t));
    if (title !== full && !(t.desktop_listening && title === full.replace('part', 'section'))) return;
    const meta = root.querySelector('.sp-hero .meta');
    const date = t.date === today ? '今日任务' : '任务日期 ' + t.date;
    meta.title = meta.textContent = [date, t.note, mark].filter(Boolean).join(' · ');
  }

  function create({tasks, shown, records, today, helpers, taskRow, reviewRow, html, icon}) {
    const list = rows(tasks, helpers);
    const ledger = window.DesktopRecords?.create({tasks, list, records, today, html, reviewLabel, fold,
      offline: previewDesk(window.PracticeAccount?.owner)});
    const byId = new Map(list.map(r => [r.id, r]));
    const first = [...new Map(shown.map(t => [t.id, byId.get(t.id)])).values()];
    const rest = list.filter(r => !first.includes(r));
    // A long title is cut after two lines, which hides the part at its end.
    const draw = r => taskRow(r.t, r.mark, material(r.t) + (r.name.length > 48 && partOf(r.t) ? ' ' + partOf(r.t) : ''));
    const count = n => `<small>${n} 项</small>`;
    const folded = (id, title, items) => items.length ? `<details id="${id}"><summary>${title} ${count(items.length)}</summary>
      <div>${items.map(draw).join('')}</div></details>` : '';

    // Drawn once. Filtering only hides rows: new icons would each ask the server for the sprite again.
    function resultsHtml() {
      return (first.map(draw).join('') || '<div class="empty-state" id="taskToday"><b>今天没有待办任务</b></div>') +
        '<div class="empty-state" id="taskNone" hidden><b>没有符合条件的任务</b></div>' +
        folded('practiceOther', '未到日期、已过期和其他任务', rest.filter(r => r.state !== 'done')) +
        folded('practiceHistory', '更早完成的任务', rest.filter(r => r.state === 'done'));
    }

    function tasksHtml() {
      if (!list.length) return '<div class="empty-state" id="tasksEmpty"><b>暂无待办任务</b></div>';
      return `<div id="taskTools" class="task-tools">
        <div class="task-search"><label for="taskSearch">${icon('Search')}查找作业</label>
          <input id="taskSearch" type="search" maxlength="100" autocomplete="off" spellcheck="false" placeholder="标题、材料、科目或备注">
          <p id="taskCount" role="status">共 ${list.length} 项</p>
          <button id="taskClear" type="button" hidden>${icon('X')}清除</button></div>
        <div class="task-filters" role="group" aria-label="按状态筛选">${FILTERS.map(([key, label]) =>
          `<button type="button" data-filter="${key}" aria-pressed="${key === 'all'}">${label} ${
            `<small>${key === 'all' ? list.length : list.filter(r => r.state === key).length}</small>`}</button>`).join('')}</div>
        <p id="taskMoved" role="status" hidden></p></div>
        <div id="taskResults">${resultsHtml()}</div>`;
    }

    function reviewsHtml() {
      const {linked, loose} = reviews(list, records);
      const entry = r => {
        const {t, name, mark} = r.row, {correct, total} = r.paper;
        const meta = [subject(t), t.date !== today && t.date, t.note, mark].filter(Boolean).join(' · ');
        return `<a class="task review-row" data-task-id="${html(t.id)}" href="${r.row.link}">
          <i>${icon(kindOf(t) === 'listening' ? 'Headphones' : 'BookOpen')}</i>
          <span class="tt"><b title="${html(name)}">${html(name)}</b><small title="${html(meta)}">${html(meta)}</small>
          <span class="badges">${r.wrong ? `<span class="badge wrong">${icon('X')}答错 ${html(r.wrong)}</span>` : ''}
          <span class="badge">${kindOf(t) === 'listening' ? '得分' : '答对'} ${html(correct)} / ${html(total)}</span>
          <span class="review-go">${reviewLabel(r)}${icon('ChevronRight')}</span></span></span></a>`;
      };
      if (!linked.length && !loose.length) return '<div class="empty-state"><b>暂无待复盘记录</b></div>';
      const more = linked.slice(3);
      return (linked.length ? '<h3>作业复盘</h3>' + linked.slice(0, 3).map(entry).join('') : '') +
        (more.length ? `<details id="moreReviews"><summary>其余作业复盘 ${count(more.length)}</summary>${more.map(entry).join('')}</details>` : '') +
        (loose.length ? '<h3>其他练习记录 <small>仅供查看</small></h3>' + loose.slice(0, 3).map(reviewRow).join('') : '');
    }

    function mount(root, {owner, store = sessionStorage, referrer = document.referrer} = {}) {
      describeLead(root, byId, today);
      const saved = recall(store, owner, referrer, location.origin, Date.now(), byId);
      const $ = css => root.querySelector(css);
      const title = $('#reviewTitle');
      if (title) title.textContent = '学习记录';
      ledger?.mount(root, saved);
      const input = $('#taskSearch'), results = $('#taskResults');
      if (!input) return;
      const clear = $('#taskClear'), moved = $('#taskMoved'), tools = $('#taskTools');
      const items = [...results.querySelectorAll('[data-task-id]')];
      const folds = [...results.querySelectorAll('details')];
      let filter = 'all', flat = false, opened = [];

      function flatten(active) {
        if (active === flat) return;
        if (active) opened = folds.filter(box => box.open);
        flat = active;
        results.classList.toggle('is-flat', active);
        for (const box of folds) box.open = active || opened.includes(box);
      }
      function update() {
        const active = filter !== 'all' || !!fold(input.value);
        const found = new Set(select(list, filter, input.value).map(r => r.id));
        for (const b of tools.querySelectorAll('[data-filter]'))
          b.setAttribute('aria-pressed', String(b.dataset.filter === filter));
        $('#taskCount').textContent = active ? `显示 ${found.size} / ${list.length} 项` : `共 ${list.length} 项`;
        clear.hidden = !active;
        moved.hidden = true;
        for (const row of items) row.hidden = !found.has(Number(row.dataset.taskId));
        for (const box of folds) box.hidden = !box.querySelector('[data-task-id]:not([hidden])');
        flatten(active);
        $('#taskNone').hidden = found.size > 0;
        if ($('#taskToday')) $('#taskToday').hidden = active;
        // A shorter list must not end up above the toolbar that produced it.
        if (results.getBoundingClientRect().top < tools.getBoundingClientRect().bottom - 1)
          $('#practiceAssignedTasks').scrollIntoView({block: 'start', behavior: 'instant'});
      }
      function reset() {
        filter = 'all';
        input.value = '';
        update();
      }
      // A finished review and a closed task may be rows without a link. They can still be found.
      const row = (id, area) => $(`${area} [data-task-id="${id}"]:not([hidden])`);
      function reveal(node, scroll) {
        const box = node.closest('details');
        if (box) box.open = true;
        if (!node.matches('a')) node.tabIndex = -1;
        if (scroll !== undefined) scrollTo({top: scroll, behavior: 'instant'});
        node.focus({preventScroll: true});
        const {top, bottom} = node.getBoundingClientRect();
        const covered = node.closest('#taskResults') ? tools.getBoundingClientRect().bottom
          : document.getElementById?.('appbar')?.offsetHeight || 0;
        if (top < covered || bottom > innerHeight) node.scrollIntoView({block: 'center', behavior: 'instant'});
      }

      let composing = false;
      input.addEventListener('compositionstart', () => { composing = true; });
      input.addEventListener('compositionend', () => { composing = false; update(); });
      input.addEventListener('input', event => { if (!composing && !event.isComposing) update(); });
      clear.addEventListener('click', () => { reset(); input.focus({preventScroll: true}); });
      tools.addEventListener('click', event => {
        const button = event.target.closest('[data-filter]');
        if (!button) return;
        filter = button.dataset.filter;
        update();
      });
      root.addEventListener('click', event => {
        const opened = event.target.closest('a[data-task-id]');
        const task = opened && byId.get(Number(opened.dataset.taskId));
        if (!task) return;
        const paper = task.t.desktop_reading || task.t.desktop_listening;
        const attempt = task.state === 'done' && paper?.attempt || null;
        // The main button may open a task which the current filter hides.
        const review = !!opened.closest('#deskReviews');
        const listed = review || !!row(task.id, '#taskResults');
        const kept = remember(store, {owner, id: task.id, path: task.link, attempt, scroll: scrollY,
          filter: listed ? filter : 'all', query: listed ? input.value : '', review,
          recordFilter: ledger?.filter()});
        if (kept || !attempt) return;
        // Without the note the paper could not tell which receipt was meant.
        event.preventDefault();
        moved.hidden = false;
        moved.textContent = '本机暂时无法核对要复盘的回执，请重新打开学习桌后再试。';
        moved.scrollIntoView({block: 'center', behavior: 'instant'});
      });

      if (!saved) return;
      filter = saved.filter;
      input.value = saved.query;
      update();
      const task = byId.get(saved.id);
      const node = row(saved.id, saved.review ? '#deskReviews' : '#taskResults') || row(saved.id, '#taskResults');
      if (node?.matches('a')) return reveal(node, saved.scroll);
      moved.hidden = false;
      moved.textContent = task ? `“${task.name}”现在是“${LABEL[task.state]}”。` : '刚才的作业已不在清单中。';
      if (node) return reveal(node, saved.scroll);
      if (task) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = '在全部中查看';
        button.onclick = () => {
          reset();
          const found = row(task.id, '#taskResults');
          if (found) reveal(found);
          else input.focus();
        };
        moved.append(button);
      }
      input.focus({preventScroll: true});
      tools.scrollIntoView({block: 'nearest', behavior: 'instant'});
    }

    return {tasks: tasksHtml, reviews: ledger?.render || reviewsHtml, mount};
  }

  window.DesktopTasks = {fold, classify, rows, select, reviews, reviewLabel, remember, recall, create};
})();
