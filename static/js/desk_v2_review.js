// Reuse the owner-checked desk snapshot. A return link carries only the filter and attempt id.
(() => {
  'use strict';
  const labels = {all: '全部记录', listening: '听力', reading: '阅读'};
  const paperCode = /^(ielts|jfdr)(\d+)_test(\d+)(_reading)?$/;
  const positive = value => /^[1-9]\d*$/.test(value) && Number.isSafeInteger(+value);
  const join = (...fields) => fields.filter(Boolean).join(' · ');

  function readState(hash) {
    const [key, query] = hash.split('?');
    const kind = /^#review-(reading|listening)$/.exec(key)?.[1] || 'all';
    const p = new URLSearchParams(query);
    return {kind, needs: p.get('needs') === '1', at: positive(p.get('at')) ? +p.get('at') : null};
  }

  function fragment({kind, needs, at}) {
    if (kind === 'all' && !needs && !at) return '#review';
    const p = new URLSearchParams();
    if (needs) p.set('needs', '1');
    if (positive(at)) p.set('at', at);
    return '#review-' + kind + (p.toString() ? '?' + p : '');
  }

  // The two APIs also include legacy part summaries and intensive exercises. Do not
  // manufacture attempt links for those entries or turn a missing id into a fresh paper.
  function destination(row, legacy) {
    if (typeof row.url !== 'string' || !/^\/[^/\\]/.test(row.url)) return null;
    const u = new URL(row.url, 'https://desk.invalid');
    if (u.origin !== 'https://desk.invalid' || !/^\/(?:reading|listening|practice)\//.test(u.pathname)) return null;
    const params = u.searchParams, ids = params.getAll('history_attempt');
    if (legacy) {
      if (ids.length) return null;
      const sprint = u.pathname.startsWith('/practice/sprint/reading/');
      if (/^\/(reading|listening)\/(test|jijing)\//.test(u.pathname) || sprint) {
        const subject = sprint ? 'reading' : u.pathname.split('/')[1];
        if (subject !== row.kind || params.has('task_id') || params.has('token'))
          return null;
        for (const name of ['history_summary', 'history_number']) {
          if (params.getAll(name).length !== 1 || !positive(params.get(name))) return null;
        }
        if (row.number != null && +params.get('history_number') !== row.number) return null;
        return {url: row.url, summary:[row.kind, params.get('history_summary'), params.get('history_number')].join(':')};
      }
      return {url: row.url};
    }
    if (ids.length !== 1 || !positive(ids[0]) || +ids[0] !== row.id ||
        params.has('history_summary') || params.has('history_number')) return null;
    const standard = u.pathname === '/' + row.kind + '/test/' + row.material;
    const book = standard && paperCode.exec(row.material);
    const part = row.kind === 'listening' && u.pathname === '/listening/jijing/' + row.material;
    let deep = '';
    if (part || (book && row.kind === 'listening' && !book[4])) deep = '听力复盘';
    else if (book && row.kind === 'reading' && book[1] === 'ielts') deep = '原文精读';
    return {url: row.url, id: row.id, deep, book};
  }

  function entry(row, legacy) {
    const kind = row.kind === 'intensive' ? 'listening' : row.kind;
    const total = legacy ? row.total_count : row.total;
    const correct = legacy ? row.correct_count : row.correct;
    const scored = Number.isSafeInteger(total) && total > 0 && Number.isSafeInteger(correct) && correct >= 0 && correct <= total;
    return {row, kind, target: destination(row, legacy), total, correct, scored, needs: scored && correct < total};
  }

  // /history groups a day's submissions by paper. Its main link can be a
  // newer archived attempt, while an older part survives only in attempts[].
  function olderEntries(row) {
    const main = entry(row, true);
    const saved = new Map();
    for (const part of row.attempts || []) {
      const item = entry({...row, ...part, ...part.whole_score,
        scope_label:part.whole_score ? '整套' : part.label, number:part.attempt_number}, true);
      if (!item.target?.summary) continue;
      saved.set(item.target.summary, item);
    }
    // A whole-paper score can have several split rows, all with one link.
    if (!saved.size) return [main];
    if (saved.size === 1 && saved.has(main.target?.summary) &&
        row.attempts.every(part => part.url === row.url) && !row.attempts[0].whole_score) return [main];
    if (main.target && !saved.has(main.target.summary)) return [main, ...saved.values()];
    return [...saved.values()];
  }

  function select(records, history, state) {
    // /recent is newest first. Keep separate homework and free-practice rounds distinct
    // even if they happen to share the same material and section.
    const matches = item => state.kind === 'all' || item.kind === state.kind;
    const entries = records.map(row => entry(row, false)).filter(matches);
    const other = history.flatMap(olderEntries).filter(item => item.target && matches(item));
    const needCount = [...entries, ...other].filter(item => item.needs).length;
    const visible = item => !state.needs || item.needs;
    const groups = new Map();
    for (const item of entries.filter(visible)) {
      const {task, kind, material, scope} = item.row;
      const key = task && material ? JSON.stringify([task, kind, material, scope || 0]) : item;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    return {groups: [...groups.values()], other: other.filter(visible),
      count: state.needs ? needCount : entries.length + other.length, needCount};
  }

  function render({records, history, track, html, icon, symbol, part, library}, state) {
    const {groups, other, count, needCount} = select(records, history, state);
    const to = change => html(fragment({...state, at: null, ...change}));
    const tabs = Object.entries(labels).map(([kind, name]) =>
      `<a data-review-kind="${kind}" href="${to({kind})}"${kind === state.kind ? ' aria-current="page"' : ''}>
        ${kind === 'all' ? '' : icon(symbol(kind))}${name}</a>`).join('');

    function record(item, legacy = false) {
      const {row, kind, total, correct, scored, needs, target} = item;
      const book = paperCode.exec(row.material);
      const title = book ? `${book[1] === 'ielts' ? '剑雅' : '9分达人'} ${book[2]} · Test ${book[3]}`
        : row.title || row.material || '练习记录';
      const scope = legacy ? row.scope_label : part(kind, row.scope);
      const round = positive(row.number) && `第 ${row.number} 次`;
      const desc = join(legacy ? row.source_label : labels[kind], round, row.date);
      const score = scored ? `<span>${kind === 'listening' ? '得分' : '答对'} <b>${correct}</b> / ${total}</span><small>${needs ? '未满分' : '满分'}</small>`
        : '<small>暂无成绩</small>';
      const action = target?.deep || (legacy ? '查看记录' : '查看复盘');
      const attr = target?.id ? ` data-review-attempt="${target.id}"` : '';
      const back = '/practice/app/' + fragment({...state, at: target?.id});
      const content = `<i>${icon(symbol(kind))}</i>
        <span class="rh-name"><b>${html(join(title, scope))}</b><small>${html(desc)}</small></span>
        <span class="rh-score${needs ? ' partial' : ''}">${score}</span>
        <span class="rh-open">${target ? action + icon('ChevronRight') : '暂无复盘'}</span>`;
      return target ? `<a class="rh-entry"${attr} href="${track(target.url, back)}">${content}</a>`
        : `<div class="rh-entry" aria-disabled="true">${content}</div>`;
    }

    const guide = {
      all: '听力找同义替换，阅读精读原文。',
      listening: '对照题目和录音原文，找出同义替换。',
      reading: '回到原文定位依据，逐句精读。'
    };
    const rows = groups.map(([first, ...earlier]) => {
      let browse = '';
      if (library && first.target?.deep && first.target.book) {
        const [,series, number, test] = first.target.book;
        const book = (series === 'ielts' ? 'cambridge' : 'jfdr') + '-' + number;
        const at = positive(first.row.scope) ? first.row.scope : 0;
        const href = `#library-${first.kind}?book=${book}&test=${test}&at=${at}`;
        browse = `<a class="rh-library" href="${html(href)}">去题库</a>`;
      }
      const open = earlier.some(item => item.target?.id === state.at);
      const details = earlier.length ? `<details${open ? ' open' : ''}><summary>${icon('ChevronDown')}
        查看此前 ${earlier.length} 次${state.needs ? '未满分' : ''}作答</summary>
        ${earlier.map(item => record(item)).join('')}</details>` : '';
      return `<article><div class="rh-line">${record(first)}${browse}</div>${details}</article>`;
    }).join('');
    const more = other.length ? `<h2>其他练习记录</h2><div class="rh-list">${other.map(item => record(item, true)).join('')}</div>` : '';
    const filtered = state.kind !== 'all' || state.needs;
    const empty = `<div class="empty-state"><b>${filtered ? '暂无符合条件的记录' : '还没有练习记录'}</b>
      <a class="sp-btn" href="${filtered ? '#review' : library ? '#library-reading' : '/reading/tests'}">
        ${filtered ? '查看全部记录' : '去题库练习'}</a></div>`;
    return `<section id="reviewHub" aria-label="复盘中心">
      ${library ? '' : '<h2>复盘中心</h2>'}
      <div class="rh-tools"><nav aria-label="复盘科目">${tabs}</nav>
        <a data-review-needs href="${to({needs: !state.needs})}"${state.needs ? ' aria-current="true"' : ''}>
          ${icon(state.needs ? 'Check' : 'Filter')}需复盘 <span>${needCount}</span></a></div>
      <p class="rh-info" role="status"><strong>${count} 条记录</strong>
        ${state.needs ? '只显示未满分的作答，含部分得分和未答题。' : ''}${guide[state.kind]}</p>
      ${rows ? `<div class="rh-list">${rows}</div>` : ''}${more}${count ? '' : empty}
    </section>`;
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {readState, fragment, select, render};
    return;
  }

  window.PracticeReviewV2 = context => {
    const {root, library} = context;
    // The library router restores the original header when leaving this view.
    if (library) {
      document.querySelector('.sp-app-header h1').textContent = '复盘中心';
      document.title = '复盘中心 · Sage Path';
    }
    const state = readState(location.hash);
    root.innerHTML = render(context, state);
    const hub = root.querySelector('#reviewHub');
    if (state.at) {
      const row = hub.querySelector(`[data-review-attempt="${state.at}"]`);
      row?.focus({preventScroll: true});
      row?.scrollIntoView({block: 'nearest'});
    }
    // Keep the same round expanded on browser Back as well as the paper's explicit return.
    hub.addEventListener('click', event => {
      const link = event.target.closest('a[data-review-attempt]');
      if (!link || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      window.history.replaceState(window.history.state, '', fragment({...state, at: link.dataset.reviewAttempt}));
    });
  };
})();
