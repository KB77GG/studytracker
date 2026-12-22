// The app window uses the same desk snapshot, draft keys and paper links as home.
(() => {
  'use strict';
  const names = {reading: '阅读', listening: '听力'};
  const seriesNames = {cambridge: '剑桥雅思', jfdr: '9分达人'};
  // Numeric codes are specific to the listening importer (docs/jfdr_import_runbook.md).
  const jfdrTypes = ['', '单选题', '多选题', '表格填空题', '简答题', '笔记填空题', '流程图题', '地图题', '配对题'];
  const positive = n => Number.isSafeInteger(+n) && +n > 0;
  const subject = hash => /^#library-(reading|listening)(?:\?|$)/.exec(hash)?.[1];

  function readState(hash) {
    const p = new URLSearchParams(hash.split('?').slice(1).join('?'));
    return {kind: subject(hash), book: p.get('book'), test: p.get('test'),
      q: (p.get('q') || '').slice(0, 256), at: p.get('at')};
  }

  function fragment({kind, book, test, q, at}) {
    const p = new URLSearchParams();
    if (/^[\w-]+-\d+$/.test(book)) p.set('book', book);
    if (positive(test)) p.set('test', test);
    // Only a search term can accompany the selection. Don't forward pasted assignment URLs.
    if (q.trim() && !/(?:token|task_id|owner_key|practice_identity|student_id|password)\s*=/i.test(q)) p.set('q', q);
    if (/^\d{1,5}$/.test(at)) p.set('at', at);
    return '#library-' + kind + (p.size ? '?' + p : '');
  }

  function returnPath(hash) {
    return subject(hash) && '/practice/app/' + fragment(readState(hash));
  }

  function catalogLink(track, tab) {
    if (/micromessenger|miniprogram/i.test(navigator.userAgent)) return '/toefl/mock';
    // Only the fixed tab goes to the server. Keep searches and selections in the fragment.
    return track('/toefl/mock', '/practice/app/#' + tab);
  }

  function normalize(value) {
    return String(value).normalize('NFKC').toLowerCase().replace(/[^\p{L}\d]/gu, '');
  }

  function searchableUnit(kind, book, test, unit) {
    const raw = Array.isArray(unit.types) ? unit.types : [unit.types];
    const types = raw.filter(Boolean).map(type =>
      kind === 'listening' && book.series === 'jfdr' && positive(type) ? jfdrTypes[type] : type
    ).filter(Boolean);
    const n = +unit.number;
    const prefix = book.series === 'cambridge' ? 'c' : book.series;
    const ref = prefix + book.book + 't' + test.test + (kind === 'reading' ? 'p' : 's') + n;
    return {number: n, title: unit.title || '', total: positive(unit.total) ? +unit.total : 0, types,
      ref, digits: '' + book.book + test.test + n,
      terms: [normalize(unit.title || ''), ...types.map(normalize)]};
  }

  function matches(unit, term) {
    const code = term.replace(/^(?:cambridge(?:ielts)?|剑桥(?:雅思)?|剑雅?|ielts)/, 'c')
      .replace(/^(?:9|九)分达人(?:听力)?/, 'jfdr').replace('test', 't')
      .replace('passage', 'p').replace(/section|part/, 's');
    return unit.ref.includes(code) || unit.digits.includes(term) || unit.terms.some(key => key.includes(term));
  }

  function catalog(kind, rows) {
    const groups = new Map();
    for (const row of rows) {
      if (!positive(row?.book)) continue;
      const series = row.series || 'cambridge';
      const label = row.label || (series === 'cambridge' ? '剑雅 ' : (seriesNames[series] || series) + ' ') + row.book;
      const book = {id: series + '-' + row.book, series, label, book: row.book, tests: []};
      for (const test of row.tests || []) {
        if (!test?.id || !positive(test.test)) continue;
        const units = (test.units || []).filter(u => positive(u?.number))
          .map(u => searchableUnit(kind, book, test, u));
        const count = kind === 'reading' ? test.passage_count : test.section_count;
        const total = units.reduce((sum, u) => sum + u.total, 0);
        const complete = units.length && units.every(u => u.total) && (!count || +count === units.length)
          && (!test.question_count || +test.question_count === total);
        book.tests.push({id: test.id, test: +test.test, units, total: complete ? total : 0});
      }
      if (!book.tests.length) continue;
      if (!groups.has(series)) groups.set(series, []);
      groups.get(series).push(book);
    }
    return [...groups.values()].flatMap(books => books.sort((a,b) => b.book - a.book));
  }

  function resolve(books, state) {
    const book = books.find(b => b.id === state.book) || books.find(b => b.id === 'cambridge-10') || books[0];
    const test = book.tests.find(t => t.test === +state.test) || book.tests[0];
    return {book, test};
  }

  // The desk has already filtered tasks by availability and free drafts by owner and round.
  function actions(kind, {available, free}, recent, tasks, paper) {
    const key = item => item.material + ':' + Number(item.scope);
    const assigned = new Map();
    for (const item of available) {
      if (item.kind !== kind) continue;
      const prior = assigned.get(key(item));
      if (!prior || (item.draft && (!prior.draft || +item.draft.updated > (+prior.draft.updated || 0))))
        assigned.set(key(item), item);
    }
    const byScope = rows => new Map(rows.filter(r => r.kind === kind).map(r => [key(r), r]));
    const drafts = byScope(free), results = byScope(recent);
    const completed = byScope(tasks.filter(t => t.status === 'done'));
    return (material, scope, total) => {
      if (!total) return {state: 'missing', status: '材料暂不可用'};
      const id = key({material, scope});
      const task = assigned.get(id);
      const saved = task ? task.draft : drafts.get(id)?.draft;
      const result = results.get(id);
      const resumeFree = saved && (saved.redo || !result);
      if (!task && !resumeFree && (result || completed.has(id))) {
        const score = result && positive(result.total) && Number.isInteger(result.correct)
          && result.correct >= 0 && result.correct <= result.total;
        return {state: 'done', url: result?.url, label: '复盘',
          status: score ? '答对 ' + result.correct + ' / ' + result.total : result?.url ? '已完成' : '已完成 · 暂无复盘'};
      }
      const active = saved || task?.status === 'in_progress';
      return {state: active ? 'active' : 'new', assigned: !!task, saved,
        url: task?.url || paper(kind, material, scope), label: active ? '继续' : '开始',
        status: saved ? '已答 ' + saved.count + ' / ' + saved.total : active ? '进行中' : '未开始'};
    };
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {subject, readState, fragment, returnPath, normalize, matches, catalog, resolve, actions};
    return;
  }

  const byId = id => document.getElementById(id);
  const catalogBack = byId('deskCatalogBack');
  if (catalogBack) {
    const target = returnPath(location.hash);
    if (target && subject(catalogBack.hash) === subject(location.hash)) catalogBack.href = target;
    return;
  }
  const heading = document.querySelector('.sp-app-header h1');
  const greeting = heading.textContent, pageTitle = document.title;
  const tools = byId('libraryTools'), input = byId('librarySearch');
  let close;

  function route(context) {
    close?.();
    close = null;
    const state = readState(location.hash);
    const {kind} = state;
    heading.textContent = kind ? names[kind] + '题库' : greeting;
    document.querySelector('.sp-app-header time').hidden = !!kind;
    document.title = kind ? names[kind] + '题库 · Sage Path' : pageTitle;
    tools.hidden = !kind;
    if (!kind) {
      input.value = '';
      return false;
    }
    const controller = new AbortController();
    const {signal} = controller;
    close = () => controller.abort();
    const {root, get, html, icon} = context;
    const pilot = kind === 'listening' && document.body.hasAttribute('data-review-v2');
    const jijing = pilot ? context.track('/listening/jijing', '/practice/app/#library-listening') : '/' + kind + '/jijing';
    const tabs = [...document.querySelectorAll('#libTree [data-sub]')].map(link => {
      const id = link.dataset.sub;
      const glyph = {reading:'BookOpen', listening:'Headphones', writing:'PenLine', types:'Layers'}[id];
      return `<a data-kind="${id}" href="${html(link.getAttribute('href'))}"
        ${id === kind ? 'aria-current="page" class="on"' : ''}>${icon(glyph)}${html(link.textContent)}</a>`;
    });
    root.innerHTML = `<section id="library" data-kind="${kind}" aria-label="${names[kind]}题库">
      <div class="lib-top"><nav id="librarySubjects" aria-label="科目">${tabs.join('')}</nav>
        <details id="libraryMore"><summary>更多<span>来源</span>${icon('ChevronDown')}</summary>
          <div><a href="${jijing}">机经</a><a href="/practice/sprint/${kind}">七天热榜</a>
            ${kind === 'listening' ? (pilot ? '<a href="#review-listening">听力复盘</a>' : '<a href="/practices">精听</a>') : '<a href="/reading/tests?layout=classic">精读目录</a>'}
            <a href="${catalogLink(context.track, 'library-' + kind)}">托福</a></div>
        </details>
      </div>
      <div id="libraryBody" aria-busy="true"><p role="status">正在加载${names[kind]}题库…</p></div>
    </section>`;
    input.disabled = true;
    input.value = state.q;
    input.placeholder = kind === 'reading' ? '搜索篇名、题型或 C10T1P2' : '搜索节名、题型或 C10T1S2';
    tools.querySelector('button').hidden = tools.querySelector('kbd').hidden = true;
    const body = byId('libraryBody'), more = byId('libraryMore');
    const toefl = more.querySelector('a[href^="/toefl/mock?"]');
    if (toefl) toefl.hash = fragment(state);
    const dismiss = e => {
      // WebKit focuses the enclosing <main> on pointer down over an anchor.
      // Hiding the link then makes the click land on the Test row beneath it.
      if ((pilot || toefl) && e.type === 'focusin' && e.target.contains(more)) return;
      if (!more.contains(e.target)) more.open = false;
    };
    document.addEventListener('click', dismiss, {signal});
    document.addEventListener('focusin', dismiss, {signal});
    document.addEventListener('keydown', e => {
      if (e.isComposing || e.defaultPrevented || byId('installPanel')?.open || !byId('scrim').hidden) return;
      if (e.key === 'Escape' && more.open) {
        more.open = false;
        more.querySelector('summary').focus();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !input.disabled) {
        e.preventDefault();
        input.focus();
        input.select();
      }
    }, {signal});

    const initialHash = location.hash;
    const current = () => !signal.aborted && body.isConnected && !PracticeAccount.stale && subject(location.hash) === kind;
    const request = new AbortController();
    const timer = setTimeout(() => request.abort(), 15000);
    signal.addEventListener('abort', () => {
      clearTimeout(timer);
      request.abort();
    }, {once:true});
    get('/api/practice/library/' + kind, request.signal).then(data => {
      if (!current() || initialHash !== location.hash) return;
      const books = catalog(kind, data.books);
      if (books.length) browse(context, state, books, body, signal, toefl);
      else body.innerHTML = `<div class="lib-empty" role="status"><h2>暂无${names[kind]}材料</h2>
        <p>可切换科目或从更多来源选择练习。</p><button id="libraryRetry" class="sp-btn">重新加载</button></div>`;
    }).catch(() => {
      if (!current()) return;
      body.innerHTML = `<div class="lib-empty" role="alert"><h2>未能加载${names[kind]}题库</h2>
        <p>请检查网络连接后重试。</p><button id="libraryRetry" class="sp-btn">${icon('RotateCcw')}重试</button></div>`;
    }).finally(() => {
      clearTimeout(timer);
      if (!current()) return;
      body.setAttribute('aria-busy', 'false');
      const retry = byId('libraryRetry');
      if (retry) retry.onclick = () => route(context);
    });
    return true;
  }

  function layout(books, {html, icon}) {
    const groups = [...new Set(books.map(b => b.series))];
    return `<div class="lib-layout">
      <div class="lib-shelf">
        <button type="button" id="libraryExpand" aria-expanded="false" aria-controls="libraryBooks">
          ${icon('Layers')}书册${icon('ChevronDown')}</button>
        <div id="libraryBooks" role="group" aria-label="选择书册">${groups.map(series => {
          const volumes = books.filter(b => b.series === series);
          return `<div class="lib-series"><h2>${icon('BookText')}${html(seriesNames[series] || series)}
            <small>${volumes.length} 册</small></h2>
            <div>${volumes.map(b => `<button type="button" data-book="${html(b.id)}"
              aria-label="${html(b.label)}" title="${html(b.label)}"><span>${html(b.label)}</span>
              <b aria-hidden="true">${html(b.book)}</b></button>`).join('')}</div></div>`;
        }).join('')}</div>
      </div>
      <div class="lib-main"><div id="libraryTests" role="group" aria-label="选择 Test"></div>
        <div id="libraryList"></div>
      </div></div>`;
  }

  function browse(context, state, books, body, signal, toefl) {
    const {html, icon, part, selection, recent, tasks, paper, track} = context;
    const {kind} = state;
    const action = actions(kind, selection, recent, tasks, paper);
    let {book, test} = resolve(books, state);
    body.innerHTML = layout(books, context);
    const shelf = byId('libraryBooks'), expand = byId('libraryExpand');
    const tabs = byId('libraryTests'), list = byId('libraryList');
    const clear = tools.querySelector('button'), shortcut = tools.querySelector('kbd');
    shortcut.textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
    input.disabled = false;
    const units = books.flatMap(b => b.tests.flatMap(t => t.units.map(u => ({b,t,u}))));

    function row(b, t, unit, index, search = false) {
      const whole = !unit, scope = unit?.number || 0, total = whole ? t.total : unit.total;
      const item = action(t.id, scope, total);
      const source = html(b.label) + ' · Test ' + t.test;
      const name = whole ? source : html(unit.title || part(kind, scope));
      const detail = whole ? names[kind] + (total ? ' · ' + t.units.length + (kind === 'reading' ? ' 篇' : ' 节') : ' · 整套')
        : part(kind, scope);
      const info = `${detail}${total ? ' · ' + total + ' 题' : ''}${item.assigned ? ' <em>作业</em>' : ''}`;
      const label = whole ? ({new:'整套练习', active:'继续整套', done:'整套复盘'})[item.state] : item.label;
      const primary = item.state === 'active' || (whole && item.state === 'new');
      const path = '/practice/app/' + fragment({...state, at:index});
      const button = item.url ? `<a class="sp-btn${primary ? ' primary' : ''}" href="${track(item.url, path)}"
        aria-label="${label} · ${source}${whole ? '' : ' · ' + part(kind, scope) + ' · ' + name}">${label}
        ${primary ? icon('ArrowRight') : ''}</a>` : '';
      const meter = item.saved ? `<span class="bar" aria-hidden="true"
        style="--p:${100 * item.saved.count / item.saved.total}%"><i></i></span>` : '';
      return `<article ${whole ? 'id="libraryWhole"' : 'class="sp-unit"'}
        data-material="${html(t.id)}" data-scope="${scope}" data-state="${item.state}" data-index="${index}">
        <div class="lib-copy">
          ${whole ? `<h2>${source}</h2><p>${info}</p>` :
            `<p>${search ? source + ' · ' : ''}${info}</p><h3>${name}</h3>
             <small>${html(unit.types.join(' · '))}</small>`}
        </div>
        <div class="lib-status">${item.state === 'done' ? icon('Check') : ''}${item.status}${meter}</div>
        ${button}
      </article>`;
    }

    function center(button) {
      if (!button) return;
      const box = button.parentElement === tabs ? tabs : shelf;
      if (box.scrollWidth > box.clientWidth) {
        const offset = button.getBoundingClientRect().left - box.getBoundingClientRect().left;
        box.scrollLeft += offset - (box.clientWidth - button.offsetWidth) / 2;
      }
      if (box.scrollHeight > box.clientHeight) {
        const offset = button.getBoundingClientRect().top - box.getBoundingClientRect().top;
        box.scrollTop += offset - (box.clientHeight - button.offsetHeight) / 2;
      }
    }
    function reveal() {
      center(shelf.querySelector('.on'));
      center(tabs.querySelector('.on'));
    }
    const resize = new ResizeObserver(reveal);
    resize.observe(shelf);
    resize.observe(tabs);
    signal.addEventListener('abort', () => resize.disconnect(), {once:true});

    let currentHash = location.hash;
    function sync(method) {
      if (signal.aborted || PracticeAccount.stale || location.hash !== currentHash) return;
      const url = fragment(state);
      if (toefl) toefl.hash = url;
      if (currentHash !== url) {
        window.history[method](window.history.state, '', url);
        currentHash = location.hash;
        // Blur can precede a click on a continuation link. Keep that element in the DOM.
        for (const link of document.querySelectorAll('#rail a[href*="practice_return="]')) {
          const target = new URL(link.href);
          target.searchParams.set('practice_return', '/practice/app/' + url);
          link.href = target.href;
        }
      }
    }

    function render() {
      const query = normalize(input.value);
      state.book = book.id;
      state.test = test.test;
      state.q = input.value;
      clear.hidden = !input.value;
      shortcut.hidden = !clear.hidden;
      tabs.hidden = !!query;
      if (query) {
        const results = units.filter(({u}) => matches(u, query));
        list.innerHTML = `<h2 class="lib-results" role="status">搜索结果 <span>全部书册 · ${results.length} 条</span></h2>` +
          (results.map(({b,t,u}, i) => row(b,t,u,i,true)).join('') ||
            `<div class="lib-empty"><h3>没有找到匹配的练习</h3>
              <p>试试篇名、题型或题号，如 ${kind === 'reading' ? 'C10T1P2' : 'C10T1S2'}。</p>
              <button class="sp-btn" data-reset>清空并返回目录</button></div>`);
      } else {
        tabs.innerHTML = book.tests.map(t => `<button type="button" data-test="${t.test}" class="${t === test ? 'on' : ''}"
          aria-pressed="${t === test}">Test ${t.test}</button>`).join('');
        list.innerHTML = row(book, test, null, 0) + test.units.map((u,i) => row(book, test, u, i+1)).join('') +
          (test.total ? '' : '<p class="lib-warning">本套材料不完整，请选择其他 Test 或联系老师。</p>');
      }
    }

    function select(method) {
      for (const button of shelf.querySelectorAll('[data-book]')) {
        const selected = button.dataset.book === book.id;
        button.setAttribute('aria-pressed', String(selected));
        button.classList.toggle('on', selected);
      }
      expand.setAttribute('aria-expanded', 'false');
      render();
      sync(method);
      reveal();
    }

    let pending;
    function flush() {
      clearTimeout(pending);
      pending = null;
      sync('replaceState');
    }
    function search() {
      state.at = null;
      render();
      // Keep typing out of the Back stack and respect WebKit's History API rate limit.
      if (!pending) {
        flush();
        pending = setTimeout(flush, 350);
      }
      if (!tabs.hidden) reveal();
    }
    function reset() {
      input.value = '';
      search();
      flush();
      input.focus();
    }
    signal.addEventListener('abort', () => clearTimeout(pending), {once:true});
    input.addEventListener('input', search, {signal});
    input.addEventListener('change', flush, {signal});
    input.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !e.isComposing && input.value) {
        e.preventDefault();
        reset();
      }
    }, {signal});
    clear.addEventListener('click', reset, {signal});
    body.onclick = e => {
      const button = e.target.closest('button');
      if (!button) return;
      if (button === expand) {
        expand.setAttribute('aria-expanded', String(expand.getAttribute('aria-expanded') !== 'true'));
        reveal();
      } else if (button.hasAttribute('data-reset')) reset();
      else if (button.dataset.book || button.dataset.test) {
        flush();
        input.value = '';
        state.at = null;
        if (button.dataset.book) {
          book = books.find(b => b.id === button.dataset.book);
          test = book.tests[0];
        } else test = book.tests.find(t => t.test === +button.dataset.test);
        select('pushState');
        (button.dataset.book ? shelf : tabs).querySelector('.on').focus({preventScroll:true});
        if (tabs.getBoundingClientRect().top < 0) tabs.scrollIntoView({block:'start'});
      }
    };
    select('replaceState');
    if (/^\d{1,5}$/.test(state.at)) {
      const row = list.querySelector('[data-index="' + state.at + '"]');
      row?.scrollIntoView({block:'nearest'});
    }
  }

  window.PracticeLibraryV2 = {subject, returnPath, route, catalogLink};
})();
