// Optional, read-only history for the installed vocabulary desk.
(() => {
  'use strict';
  const words = window.PracticeWordsV2;
  if (typeof words !== 'function' || !document.body.hasAttribute('data-word-history-v2')) return;

  const route = () => /^#words(?:-[1-9]\d{0,8})?$/.test(location.hash);
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const text = s => s == null || typeof s === 'string';
  const percent = n => Number.isFinite(n) && n >= 0 && n <= 100;
  const kinds = {tasks: '背词任务', reviews: '错词复习'};

  function valid(data, kind, task, page) {
    if (data.ok !== true || !count(data.pages) || !data.pages ||
        data.page !== Math.min(page, data.pages) || !count(data.total) ||
        !Array.isArray(data.items) || data.items.length > Math.min(data.total, task ? 10 : 5)) return false;
    if (task) {
      return data.task_id === task && data.items.every(item =>
        item && text(item.word) && text(item.meaning) && typeof item.forgot === 'boolean' &&
        [true, false, null].includes(item.retry));
    }
    const status = data.review;
    return data.kind === kind && count(status?.due) && typeof status.active === 'boolean' &&
      typeof status.optional === 'boolean' && data.items.every(item =>
        item && text(item.at) && [item.correct, item.total].every(n => n == null || count(n)) &&
        (item.correct == null || item.total == null || item.correct <= item.total) &&
        (kind === 'reviews' || (count(item.task_id) && item.task_id > 0 && text(item.title) &&
          (item.accuracy == null || percent(item.accuracy)) &&
          [item.retries, item.missed].every(n => n == null || count(n)))));
  }

  function reviewHint({active, due, optional}) {
    // During an active batch the count can be a settlement placeholder.
    if (active) return '上次复习还没完成，可继续本批复习。';
    if (due) return `今天有 ${due} 项到期，可以开始复习。`;
    return optional ? '今天暂无到期项，可自主巩固。' : '今天暂无到期的复习。';
  }

  function pager({page, pages}, detail) {
    if (pages === 1) return '';
    const key = detail ? 'detail' : 'history';
    return `<nav class="wr-pages" aria-label="${detail ? '首答错词' : '学习记录'}分页">
      <button type="button" data-${key}-page="${page - 1}" ${page === 1 ? 'disabled' : ''}>上一页</button>
      <span>${page} / ${pages}</span>
      <button type="button" data-${key}-page="${page + 1}" ${page === pages ? 'disabled' : ''}>下一页</button>
    </nav>`;
  }

  function historyRows({html, icon}, {kind, items}) {
    if (!items.length) {
      const tip = kind === 'tasks' ? '完成背词任务后，可在这里查看首答成绩和错词。'
        : '每完成一批复习，这里就会显示本批的首答成绩。';
      return `<p class="wr-message"><b>暂无${kinds[kind]}记录</b>${tip}</p>`;
    }
    const rows = items.map(item => {
      const {at, correct, total} = item;
      const when = at?.trim() ? `<time>${html(at)}</time> 完成` : '完成时间未记录';
      const score = [];
      if (count(correct) && total > 0) score.push(`${correct} / ${total}`);
      if (kind === 'tasks' && total !== 0 && percent(item.accuracy)) score.push(item.accuracy + '%');
      const grade = total === 0 ? '本次无计分题' : score.length ? `首答正确 <b>${score.join(' · ')}</b>` : '首答成绩未记录';
      if (kind === 'reviews') {
        return `<li data-history-row><small>${when}</small><span>${grade}</span></li>`;
      }
      const tries = count(item.retries) ? `再测 ${item.retries} 次` : '再测次数未记录';
      const misses = count(item.missed) ? `首答错 ${item.missed} 题` : '查看首答错词';
      return `<li data-history-row>
        <button type="button" data-history-task="${item.task_id}" aria-expanded="false">
          <small>${when}</small>
          <strong>${html(item.title?.trim() || '背词任务')}</strong>
          <span class="wr-score"><span>${grade}</span><span>${tries}</span></span>
          <span class="wr-open">${misses}${icon('ChevronDown')}</span>
        </button>
      </li>`;
    }).join('');
    return `<ul aria-label="${kinds[kind]}记录">${rows}</ul>`;
  }

  function detailRows({html}, {items}) {
    if (!items.length) return '<p class="wr-message">暂无可查看的首答错词明细。</p>';
    const rows = items.map(({word, meaning, forgot, retry}) => {
      const name = word?.trim() ? `<b lang="en" dir="auto">${html(word)}</b>` : '<span>单词未记录</span>';
      const result = retry === null ? '暂无再测记录' : retry ? '再测答对' : '再测答错';
      return `<li data-detail-row>${name}
        <span dir="auto">${html(meaning?.trim() || '暂无释义')}</span>
        <small>${forgot ? '首答选了“忘了” · ' : ''}${result}</small></li>`;
    }).join('');
    return `<ul aria-label="首答错词">${rows}</ul>`;
  }

  function mount(context, panel) {
    const {owner, get} = context;
    panel.innerHTML = `<div id="wordReviewHint" role="status" hidden></div>
      <div class="wr-head"><h2 id="wordHistoryTitle">学习记录</h2>
        <span id="wordHistoryStatus" role="status"></span></div>
      <div class="wr-kinds" role="group" aria-label="学习记录类型">
        <button type="button" data-history-kind="tasks" aria-pressed="true">背词任务</button>
        <button type="button" data-history-kind="reviews" aria-pressed="false">错词复习</button>
      </div>
      <div id="wordHistoryList" tabindex="-1"></div>`;
    const list = panel.querySelector('#wordHistoryList');
    const hint = panel.querySelector('#wordReviewHint');
    const status = panel.querySelector('#wordHistoryStatus');
    const tabs = panel.querySelectorAll('[data-history-kind]');
    let kind = 'tasks', expanded, detail, controller, timer;
    const current = () => panel.isConnected && route() && !PracticeAccount.stale && PracticeAccount.owner === owner;

    // At most one request is useful: a new list drops its detail, and only one row opens at a time.
    function cancel() {
      clearTimeout(timer);
      controller?.abort();
    }

    function collapse() {
      if (!expanded) return;
      cancel();
      expanded.setAttribute('aria-expanded', 'false');
      expanded.removeAttribute('aria-controls');
      detail.remove();
      expanded = detail = null;
    }

    function toggle(button) {
      const close = expanded === button;
      collapse();
      if (close) return;
      expanded = button;
      detail = document.createElement('div');
      detail.id = 'wordHistoryDetail';
      detail.tabIndex = -1;
      button.setAttribute('aria-expanded', 'true');
      button.setAttribute('aria-controls', detail.id);
      button.parentElement.append(detail);
      load(detail);
    }

    function show(data, target, task) {
      if (!task) {
        hint.innerHTML = `<b>${reviewHint(data.review)}</b>新错词按计划到期后才会出现。`;
        hint.hidden = false;
        status.textContent = `共 ${data.total} 条`;
      }
      const rows = task ? detailRows(context, data) : historyRows(context, data);
      target.innerHTML = rows + pager(data, !!task);
      target.dataset.state = 'ready';
      target.setAttribute('aria-busy', 'false');
    }

    async function load(target, page = 1) {
      cancel();
      if (!current()) return;
      const task = target === list ? null : Number(expanded.dataset.historyTask);
      const params = new URLSearchParams(task ? {task_id: task, page} : {kind, page});
      const {signal} = controller = new AbortController();
      const label = task ? '错词明细' : '学习记录';
      target.setAttribute('aria-busy', 'true');
      target.dataset.state = 'loading';
      target.innerHTML = `<p class="wr-message" role="status">正在加载${label}…</p>`;
      if (!task) status.textContent = '';

      function failed() {
        if (signal.aborted || !current()) return;
        cancel();
        const id = task ? 'wordDetailRetry' : 'wordHistoryRetry';
        target.innerHTML = `<div class="wr-message"><p role="status">暂时无法读取${label}</p>
          <button type="button" id="${id}" class="sp-btn">重试</button></div>`;
        target.dataset.state = 'error';
        target.setAttribute('aria-busy', 'false');
        target.querySelector('#' + id).onclick = () => {
          target.focus();
          load(target, page);
        };
      }

      timer = setTimeout(failed, 15000);
      try {
        const data = await get('/api/practice/app/word-history?' + params, signal);
        if (signal.aborted || !current()) return;
        clearTimeout(timer);
        if (!data?.owner_key) return failed();
        if (data.owner_key !== owner) return PracticeAccount.leaveDesk();
        if (!valid(data, kind, task, page)) return failed();
        show(data, target, task);
      } catch {
        failed();
      }
    }

    panel.onclick = event => {
      const button = event.target.closest('button');
      if (!button || button.disabled || !current()) return;
      const {historyKind, historyTask, historyPage, detailPage} = button.dataset;
      if (historyKind && historyKind !== kind) {
        collapse();
        kind = historyKind;
        for (const tab of tabs) tab.setAttribute('aria-pressed', String(tab === button));
        load(list);
      } else if (historyTask) {
        toggle(button);
      } else if (historyPage || detailPage) {
        if (historyPage) collapse();
        const target = detailPage ? detail : list;
        target.focus({preventScroll: true});
        target.scrollIntoView({block: 'start'});
        load(target, Number(detailPage || historyPage));
      }
    };
    load(list);
    return () => {
      cancel();
      panel.onclick = null;
      panel.remove();
    };
  }

  window.PracticeWordsV2 = context => {
    const closeWords = words(context);
    const tasks = context.root.querySelector('#wordsTasks');
    if (!tasks || !context.owner || !route()) return closeWords;
    // WebKit may execute a deferred script before its stylesheet has applied.
    // Only the optional panel waits. The original words view is already usable.
    const style = document.querySelector('#wordHistoryStyle');
    let closeHistory;

    function open() {
      if (closeHistory || !tasks.isConnected || !route() ||
          PracticeAccount.stale || PracticeAccount.owner !== context.owner ||
          getComputedStyle(document.body).getPropertyValue('--word-history-ready').trim() !== '1') return;
      const panel = document.createElement('section');
      panel.id = 'wordHistory';
      panel.setAttribute('aria-labelledby', 'wordHistoryTitle');
      try {
        tasks.append(panel);
        closeHistory = mount(context, panel);
      } catch {
        // An optional enhancement must never replace the notebook or task queue.
        panel.remove();
      }
    }
    function hide() {
      closeHistory?.();
      closeHistory = null;
    }

    style?.addEventListener('load', open);
    open();
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', open);
    return () => {
      style?.removeEventListener('load', open);
      window.removeEventListener('pagehide', hide);
      window.removeEventListener('pageshow', open);
      hide();
      closeWords();
    };
  };
})();
