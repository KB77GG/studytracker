// Only mounted on the eligible desk's words route. The task list is the existing desk snapshot.
(() => {
  'use strict';
  const sources = {all: '全部', listening: '听力', reading: '阅读', other: '其他'};
  const positive = n => Number.isSafeInteger(n) && n > 0;
  const percent = n => Number.isFinite(n) && n >= 0 && n <= 100;
  const pageHash = page => page > 1 ? '#words-' + page : '#words';

  function taskPanel({tasks, track, html, icon}, page) {
    const groups = window.PracticeTaskLists.partition(tasks.filter(t => t.category === '词汇'));
    const canOpen = t => t.can_start === true && ['pending', 'in_progress'].includes(t.status) &&
      !['future', 'expired', 'completed'].includes(t.display_status) &&
      positive(t.id) && t.url === '/practice/vocabulary/tasks/' + t.id;
    const available = groups.current.filter(canOpen);
    const history = groups.history.filter(t => t.status === 'done' || t.status === 'submitted');
    // The shared list also puts locked, undated items in history. They are not submissions.
    const unavailable = [...groups.current.filter(t => !canOpen(t)),
      ...groups.history.filter(t => t.status !== 'done' && t.status !== 'submitted')];

    function row(t) {
      const active = t.status === 'in_progress';
      const open = available.includes(t);
      const state = t.task_date_state || t.availability_status || t.display_status;
      const label = t.status === 'done' ? '已完成' : t.status === 'submitted' ? '已提交，待批改'
        : state === 'expired' ? '已截止' : state === 'future' ? '尚未开放'
        : !open ? '暂不可用' : active ? '进行中' : '待开始';
      const by = t.assigned_group === 'teacher' ? '老师布置' : t.assigned_group === 'assistant' ? '助教布置' : '';
      const meta = [by, t.source_label, t.task_date || t.date];
      if (open && t.is_grace_period) meta.push(t.availability_label);
      const progress = [];
      if (percent(t.completion_rate)) progress.push('完成率 ' + t.completion_rate + '%');
      if (t.status === 'done' && percent(t.accuracy)) progress.push('正确率 ' + t.accuracy + '%');
      const tag = open ? 'a' : 'div';
      const attrs = open ? 'href="' + track(t.url, '/practice/app/' + pageHash(page)) + '"' : 'aria-disabled="true"';
      return `<${tag} class="wh-task" data-task-id="${html(t.id)}" data-status="${html(t.status)}" ${attrs}>
        <small>${html(meta.filter(Boolean).join(' · '))}</small>
        <b>${html(t.title || '词汇学习')}</b>
        ${t.note ? `<p>${html(t.note)}</p>` : ''}
        <div class="wh-state"><span>${label}</span>${progress.length ? `<small>${progress.join(' · ')}</small>` : ''}
          ${open ? `<strong>${active ? '继续' : '开始'}学习${icon('ArrowRight')}</strong>` : ''}</div>
      </${tag}>`;
    }

    function fold(name, items) {
      return items.length ? `<details><summary>${name}<span>${items.length}</span>${icon('ChevronDown')}</summary>
        ${items.map(row).join('')}</details>` : '';
    }

    const count = available.length;
    return `<div class="wh-task-list"><div class="wh-heading"><h2 id="wordsTaskTitle">词汇任务</h2>
      ${count ? `<span>${count} 项可学习</span>` : ''}</div>
      ${available.slice(0, 2).map(row).join('') || '<p class="wh-quiet">暂无可学习的词汇任务</p>'}
      ${fold('更多可学习任务', available.slice(2))}
      ${fold('尚未开放', groups.upcoming)}${fold('已提交与已完成', history)}
      ${fold('已截止', groups.expired)}${fold('暂不可用', unavailable)}</div>
      <div id="wordsReview"></div>`;
  }

  function notebook(icon) {
    const filters = Object.entries(sources).map(([key, name]) =>
      `<button type="button" data-word-source="${key}" aria-pressed="${key === 'all'}">${name}</button>`).join('');
    return `<section id="wordsBook" aria-labelledby="wordsBookTitle">
      <div class="wh-book-head">
        <div class="wh-heading"><h2 id="wordsBookTitle">我的生词本</h2><span id="wordsTotal"></span></div>
        <form id="wordsForm" role="search" aria-label="搜索生词">
          <div class="wh-field">${icon('Search')}
            <input id="wordsSearch" type="search" maxlength="80" autocomplete="off" autocapitalize="none"
              enterkeyhint="search" spellcheck="false" placeholder="搜索单词或中文释义" aria-label="搜索单词或中文释义">
            <button type="button" id="wordsClear" aria-label="清空搜索" hidden>${icon('X')}</button>
          </div>
          <button class="sp-btn" type="submit">搜索</button>
        </form>
      </div>
      <div class="wh-tools">
        <div id="wordsSources" role="group" aria-label="收录来源">${filters}</div>
        <p id="wordsStatus" role="status" aria-atomic="true" tabindex="-1"></p>
      </div>
      <div id="wordsResults" aria-busy="true"></div>
    </section>`;
  }

  function results({html, icon}, {words, total, page, pages}) {
    if (!words.length) return total
      ? `<div class="wh-empty"><b>没有匹配的生词</b><p>换个关键词，或试试其他来源。</p>
          <button type="button" class="sp-btn" id="wordsReset">查看全部生词</button></div>`
      : `<div class="wh-empty">${icon('Bookmark')}<b>生词本还是空的</b>
          <p>在听力或阅读复盘时选中生词，加入生词本后就能在这里查看。</p>
          <a class="sp-btn" href="#review">去复盘${icon('ArrowRight')}</a></div>`;
    const rows = words.map(({word, meaning, source}) => {
      const glyph = source === 'listening' ? 'Headphones' : source === 'reading' ? 'BookOpen' : 'Layers';
      const definition = meaning?.trim() ? html(meaning) : '<span class="wh-quiet">暂无释义</span>';
      return `<li data-source="${source}"><b lang="en" dir="auto">${html(word)}</b>
        <span dir="auto">${definition}</span><small>${icon(glyph)}${sources[source]}</small></li>`;
    }).join('');
    const pager = pages > 1 ? `<nav class="wh-pages" aria-label="生词本分页">
      <button type="button" class="sp-btn" data-word-page="${page - 1}" ${page === 1 ? 'disabled' : ''}>
        ${icon('ChevronLeft')}上一页</button><span>第 ${page} / ${pages} 页</span>
      <button type="button" class="sp-btn" data-word-page="${page + 1}" ${page === pages ? 'disabled' : ''}>
        下一页${icon('ChevronRight')}</button></nav>` : '';
    return `<ul id="wordsList" aria-label="生词与释义">${rows}</ul>${pager}`;
  }

  function valid(data) {
    return typeof data.review_enabled === 'boolean' &&
      positive(data.page) && positive(data.pages) && data.page <= data.pages &&
      Number.isSafeInteger(data.total) && Number.isSafeInteger(data.filtered) &&
      data.total >= data.filtered && data.filtered >= 0 &&
      Array.isArray(data.words) && data.words.length <= 20 && data.words.every(w =>
        typeof w?.word === 'string' && (w.meaning == null || typeof w.meaning === 'string') &&
        ['listening', 'reading', 'other'].includes(w.source));
  }

  window.PracticeWordsV2 = context => {
    const {root, owner, get, icon} = context;
    let hash = location.hash;
    const initial = Number(/^#words-([1-9]\d{0,8})$/.exec(hash)?.[1]) || 1;
    const assigned = document.body.hasAttribute('data-words-tasks');
    const panel = assigned ? `<section id="wordsTasks" aria-labelledby="wordsTaskTitle">
      ${taskPanel(context, initial)}</section>` : '';
    document.querySelector('.sp-app-header h1').textContent = '词汇中心';
    document.title = '词汇中心 · Sage Path';
    root.innerHTML = `<div id="wordsHub">${panel}${notebook(icon)}</div>`;

    const hub = root.querySelector('#wordsHub');
    const find = id => hub.querySelector('#' + id);
    const input = find('wordsSearch'), clear = find('wordsClear');
    const list = find('wordsResults'), status = find('wordsStatus');
    const filters = find('wordsSources').querySelectorAll('button');
    let source = 'all', request, debounce, timeout, composing = false, closed = false;
    const current = () => !closed && hub.isConnected && location.hash === hash &&
      !PracticeAccount.stale && PracticeAccount.owner === owner;
    function cancel() {
      clearTimeout(debounce);
      clearTimeout(timeout);
      request?.abort();
    }

    // Only the page number of the complete list belongs in a bookmark or task return link.
    function remember(page) {
      const next = pageHash(page);
      if (hash === next) return;
      window.history.replaceState(window.history.state, '', next);
      hash = next;
      for (const link of hub.querySelectorAll('a[data-task-id]')) {
        const url = new URL(link.href);
        url.searchParams.set('practice_return', '/practice/app/' + next);
        link.href = url.href;
      }
    }

    function show(data, filtered) {
      remember(filtered ? 1 : data.page);
      if (assigned) {
        const tasks = find('wordsTasks'), review = find('wordsReview');
        tasks.hidden = !data.review_enabled;
        if (data.review_enabled && !review.firstElementChild) {
          review.innerHTML = `<a href="/practice/vocabulary/review?return_to=%2Fpractice%2Fapp%2F%23words">${icon('RotateCcw')}今日错词复习${icon('ChevronRight')}</a>`;
        } else if (!data.review_enabled) review.replaceChildren();
      }
      find('wordsTotal').textContent = '共 ' + data.total + ' 个';
      status.textContent = (filtered ? '找到 ' + data.filtered + ' 个' : '按最近收录排序') +
        (data.pages > 1 ? ` · ${data.page} / ${data.pages} 页` : '');
      list.innerHTML = results(context, data);
      list.setAttribute('aria-busy', 'false');
    }

    async function load(page = 1) {
      cancel();
      if (!current()) return;
      const q = Array.from(input.value.replace(/[\p{C}\p{Z}]/gu, ' ').trim()).slice(0, 80).join('');
      const params = new URLSearchParams({page, source});
      if (q) params.set('q', q);
      const controller = request = new AbortController();
      const {signal} = controller;
      list.setAttribute('aria-busy', 'true');
      status.textContent = '正在加载生词…';

      function failed() {
        if (signal.aborted || !current()) return;
        controller.abort();
        status.textContent = '暂时无法读取生词';
        list.innerHTML = '<div class="wh-empty"><button type="button" class="sp-btn" id="wordsRetry">重试</button></div>';
        list.setAttribute('aria-busy', 'false');
        find('wordsRetry').onclick = () => {
          status.focus();
          load(page);
        };
      }

      timeout = setTimeout(failed, 15000);
      try {
        const data = await get('/api/practice/app/words?' + params, signal);
        if (signal.aborted || !current()) return;
        clearTimeout(timeout);
        if (!owner || !data?.owner_key) return failed();
        if (data.owner_key !== owner) return PracticeAccount.leaveDesk();
        if (!valid(data)) return failed();
        show(data, source !== 'all' || !!q);
      } catch {
        if (!signal.aborted) {
          clearTimeout(timeout);
          failed();
        }
      }
    }

    function choose(key) {
      source = key;
      for (const button of filters) button.setAttribute('aria-pressed', String(button.dataset.wordSource === key));
      load();
    }
    for (const button of filters) button.onclick = () => choose(button.dataset.wordSource);

    function typing() {
      clear.hidden = !input.value;
      cancel();
      list.setAttribute('aria-busy', 'true');
      if (!composing) debounce = setTimeout(load, 300);
    }
    input.oncompositionstart = () => { composing = true; cancel(); };
    input.oncompositionend = () => { composing = false; typing(); };
    input.oninput = typing;
    clear.onclick = () => {
      input.value = '';
      clear.hidden = true;
      input.focus();
      load();
    };
    find('wordsForm').onsubmit = event => {
      event.preventDefault();
      if (!composing) load();
    };
    list.onclick = event => {
      const button = event.target.closest('button');
      if (!button || button.disabled || list.getAttribute('aria-busy') === 'true') return;
      if (button.id === 'wordsReset') {
        input.value = '';
        clear.hidden = true;
        choose('all');
      } else if (button.dataset.wordPage) load(Number(button.dataset.wordPage));
      else return;
      status.focus({preventScroll: true});
      find('wordsBook').scrollIntoView({block: 'start'});
    };
    load(initial);
    return () => { closed = true; cancel(); };
  };
})();
