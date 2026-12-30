(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const bar = el('record-care'), message = el('care-message'), button = el('care-check');
  const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
  let remember, current, kept, batch = 0, recovering = false;
  const visible = node => node && node.getClientRects().length;
  const next = () => ['search','taskResume','resume','startReading','free'].map(el).find(visible);

  async function problem(reply) {
    const error = Object.assign(new Error('Unavailable'), {status:reply.status});
    if (reply.status === 409 || reply.status === 503) {
      const info = await reply.json().catch(() => null);
      error.rolledBack = reply.status === 503 && info?.error === 'storage' && info.rolledBack === true;
      error.care = info?.care;
    }
    return error;
  }

  function draw(state, task, paused = false, again = false) {
    const text = {
      ok:t('已重新检查。可从下方继续阅读。', 'Checked again. Choose a text below to continue.'),
      local:task ? t('部分任务的本地记录异常。可先读列表里的其他任务，或切换到自由阅读。',
        'Some local assignment records are inconsistent. Choose another assignment or switch to Free reading.') :
        t('部分篇目的本地记录异常，已暂时隐藏这些篇目。其他篇目仍可阅读。',
          'Some local records are inconsistent. Affected texts are hidden for now. You can read other texts.'),
      order:t('本地记录的顺序异常，无法确定上次任务。可从「任务精读」选读。',
        'We can’t tell which assignment came last. The local records are out of order. Open Assignment to choose one.'),
      busy:paused ? t('暂时无法核对学习记录。请重新检查，或稍后再试。',
        'We can’t check your records right now. Check again or try later.') :
        t('暂时无法核对上次任务。可先读其他篇目，或从「任务精读」选读。',
          'We can’t check your last assignment right now. Choose a text or open the assignment list.'),
      refresh:t('记录有变动，请重新检查再选篇。', 'Records changed. Check again before choosing a text.'),
      changed:t('无法确认这次修改。请重新检查进度，再决定是否修改。',
        'This edit could not be confirmed. Check your progress before editing again.')
    };
    if (!Object.hasOwn(text, state)) state = 'busy';
    bar.hidden = false;
    bar.dataset.state = state;
    message.textContent = (again && state !== 'ok' ? t('仍需核对。', 'Still unavailable. ') : '') + text[state];
    button.hidden = state === 'ok';
    button.textContent = button.hidden ? '' : t('重新检查', 'Check again');
  }

  // Capture navigation only. Rechecking never reuses a title, task choice,
  // ticket or reader payload. The closure is discarded when the visit ends.
  function capture(origin) {
    const focus = document.activeElement;
    const restore = {focus:focus.id, y:scrollY};
    if (focus.matches('.taskRow')) {
      restore.row = [...el('taskList').children].indexOf(focus);
      restore.view = window.SageShelf.viewport(focus);
    }
    if (focus === el('search')) restore.range = [focus.selectionStart, focus.selectionEnd];
    if (focus.dataset.test) restore.test = focus.dataset.test;
    const snapshot = {restore};
    if (remember) {
      snapshot.query = el('search').value;
      snapshot.place = remember(focus.id, focus);
      snapshot.previous = focus.dataset.passage;
    } else if (origin) {
      snapshot.query = origin.query;
      snapshot.place = origin.place;
      snapshot.toShelf = origin.fromShelf || origin.toShelf;
      if (origin.restore) snapshot.restore = origin.restore;
      snapshot.previous = origin.previous || origin.passage;
    }
    return snapshot;
  }

  function retry(visit, saved) {
    button.onclick = event => {
      if (button.hidden || event.detail > 1) return;
      const choice = saved || capture();
      button.onclick = null;
      visit({...choice, checked:true});
    };
  }

  function reset(failed, error, origin, visit) {
    const interrupted = failed && (error?.status === 503 || ['refresh','changed'].includes(error?.care));
    const snapshot = interrupted && capture(origin);
    recovering = false;
    current = remember = null;
    button.onclick = null;
    message.textContent = button.textContent = '';
    bar.hidden = button.hidden = true;
    delete bar.dataset.state;
    if (!window.SageResume.active()) kept = undefined;
    if (interrupted) return () => {
      el('gate').hidden = true;
      draw(error.care || 'busy', false, true, !!origin?.checked);
      retry(visit, snapshot);
      button.focus({preventScroll:true});
      window.scrollTo(0,0);
    };
  }

  function prepare(data, access, choice, visit) {
    const task = data.scope === 'task';
    kept = data.retained;
    current = {task, visit, state:access.care};
    // Replace the legacy footer warning, which suggested clearing records.
    data.damaged = false;
    if (task && access.care === 'local') data.unavailable = false;
    if (access.care !== 'ok' || choice.checked) {
      draw(access.care, task, false, choice.checked);
      retry(visit);
    }
  }

  function ready({restore, checked}) {
    if (!restore) return;
    if (current.task && restore.row !== undefined) {
      const rows = el('taskList').children;
      const row = rows[Math.min(restore.row, rows.length-1)];
      if (row) return window.SageShelf.restore(row, restore.view);
    }
    let target = el(restore.focus);
    if (restore.test) target = [...el('tests').children].find(b => b.dataset.test === restore.test);
    if (!visible(target)) target = null;
    if (!target && document.activeElement.matches('[data-passage],#resume,#startReading,#taskResume')) {
      target = document.activeElement;
    }
    if (!target && restore.focus === 'care-check') {
      target = current.task ? el('taskList').firstElementChild :
        (el('search').value ? el('search') : ['taskResume','resume','startReading'].map(el).find(visible));
    }
    target ||= checked ? next() : document.activeElement;
    if (!target || target === document.body) return;
    target.focus({preventScroll:true});
    if (restore.range && target === el('search')) target.setSelectionRange(...restore.range);
    if (visible(target) && target.id !== 'care-check' && !checked) window.scrollTo(0, restore.y);
    if (target === button || target.id === 'taskResume') window.scrollTo(0,0);
    else target.scrollIntoView({block:'nearest'});
  }

  function refresh(access) {
    if (!current || !access.care || current.state === access.care) return;
    const focused = document.activeElement === button;
    current.state = access.care;
    draw(access.care, current.task);
    retry(current.visit);
    if (focused && button.hidden) next()?.focus({preventScroll:true});
  }

  function reload(error, visit) {
    if (!current || error.care !== 'refresh') return false;
    visit(capture());
    return true;
  }

  function describe(event, book, rolledBack) {
    // Retire moves queued behind the failed change. Keep normal arrow
    // sequences ordered, and block all new edits until retry is resolved.
    batch++;
    recovering = true;
    const page = book.state.pages[event.id];
    const n = book.sentences.findIndex(row => row.id === event.id) + 1;
    const word = event.word + 1;
    const action = {
      select:t('更新阅读位置', 'Update reading position'),
      saved:page.saved ? t('取消收藏', 'Remove bookmark') : t('收藏本句', 'Save sentence'),
      mark:page.marks.includes(event.word) ? t('取消标记第 ' + word + ' 个词', 'Unmark word ' + word) :
        t('标记第 ' + word + ' 个词', 'Mark word ' + word),
      clear:t('移除本句标词', 'Remove marks in this sentence'),
      analysis:page.analysis ? t('收起解析', 'Hide notes') : t('展开解析', 'Show notes'),
      translation:page.translation ? t('收起译文', 'Hide translation') : t('查看译文', 'Show translation')
    }[event.action];
    const label = t('第 ' + n + ' 句 · ', 'Sentence ' + n + ' · ') + action;
    const storage = kept ? t('记录保留在这台设备上。', 'Records stay on this device.') :
      t('临时记录只保留到本次演练结束。', 'Temporary records last until this demo ends.');
    const tip = rolledBack ?
      t('重试会先核对记录。现在退出会丢失这次修改。', 'Retry checks first. Signing out now loses this edit.') :
      t('重试会先核对，已保存就不会重复修改。若退出，请重新登录核对进度。',
        'Retry checks first and skips saved edits. If you sign out, sign back in to check.');
    if (rolledBack) el('saveStatus').textContent = t('未保存', 'Not saved');
    el('failureText').textContent = label + '\n' + tip + '\n' + storage;
    el('failure').dataset.state = rolledBack ? 'unsaved' : 'uncertain';
  }

  function dismiss() {
    delete el('failure').dataset.state;
    el('failureText').textContent = el('failureTitle').textContent = '';
  }

  function check(event, access, matched, accepted) {
    if (matched && access.currentRevision === event.revision + 1) return;
    if (!accepted && !access.receipt && access.currentRevision === event.revision) return;
    throw Object.assign(new Error('Record changed'), {status:409, care:'changed'});
  }

  window.SageCare = {reset, prepare, ready, refresh, reload, problem, check, describe, dismiss,
    shelf:fn => { remember = fn; }, batch:() => batch, saved:() => { recovering = false; },
    blocksBack:() => recovering, blocked:(action, pending) => recovering || (pending && action !== 'select'),
    waiting:error => error.status === 503 && (el('failure').open || el('saveStatus').dataset.state === 'saving')};
})();
