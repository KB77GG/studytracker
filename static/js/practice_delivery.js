// Shared by the classic and trial papers. Keep the answer snapshot, never the task token.
(() => {
  function panel(title, message, actions = []) {
    const box = document.getElementById('paperDelivery') || document.createElement('dialog');
    box.id = 'paperDelivery';
    box.style.cssText = 'max-width:min(30rem,88vw);padding:22px;border:1px solid #d4ded8;border-radius:16px;color:#183e34;background:#fffefb;line-height:1.65';
    box.oncancel = e => e.preventDefault();
    box.textContent = '';
    for (const [tag, text] of [['strong', title], ['p', message]]) {
      const el = document.createElement(tag);
      el.textContent = text;
      box.append(el);
    }
    for (const [label, click] of actions) {
      const button = document.createElement('button');
      button.textContent = label;
      button.style.cssText = 'cursor:pointer;padding:10px 14px;margin:4px;border:0;border-radius:8px;background:#215a49;color:white';
      button.onclick = click;
      box.append(button);
    }
    if (!box.open) {
      document.body.append(box);
      if (box.showModal) box.showModal();
      // An iPad before iPadOS 15.4 has no dialogs. The words cover the paper there.
      else box.style.cssText += ';position:fixed;top:0;right:0;bottom:0;left:0;z-index:999;max-width:none;border-radius:0;overflow:auto';
    }
  }
  function close() { document.getElementById('paperDelivery')?.remove(); }
  const desktop = globalThis.location?.pathname?.startsWith('/practice/desktop/reading/') ||
    globalThis.location?.pathname?.startsWith('/practice/desktop/listening/');
  const home = desktop ? ['返回学习桌', () => location.replace('/practice/desktop/')] : ['返回练习', () => location.replace('/practice')];
  async function timed(url, options) {
    const controller = new AbortController();
    const cancel = setTimeout(() => controller.abort(), 18000);
    try {
      const request = desktop ? PracticeAccount.request : fetch;
      const response = await request(url, {...options, signal:controller.signal, cache:'no-store'});
      const data = await response.json();
      return {ok:response.ok, status:response.status, json:async () => data, data};
    } finally { clearTimeout(cancel); }
  }
  function create({key, kind, material, scope, version, task, owner, round, current, persist, writable, mismatch, inaccessible, superseded}) {
    const pendingKey = key + ':pending';
    const path = desktop ? location.pathname : '/api/' + kind + '/test/' + encodeURIComponent(material);
    const unit = kind === 'reading' ? 'passage' : 'section';
    const params = new URLSearchParams({round_id:round});
    if (!desktop && task) {
      params.set('task_id', task);
      params.set('token', new URLSearchParams(location.search).get('token') || '');
    }
    if (!desktop && scope) params.set(unit, scope);
    let pending, restore;
    try { pending = writable && JSON.parse(localStorage.getItem(pendingKey)); } catch (_) {}
    function clear() {
      pending = null;
      try { localStorage.removeItem(pendingKey); } catch (_) {}
      close();
    }
    function outdated() {
      panel('材料已更新', '旧草稿已单独保留，未提交。请重新打开新版题目，核对后再作答。', [
        ['重新打开', () => location.reload()], home
      ]);
    }
    function backToHistory(query) {
      const target = query?.get('practice_return') || '';
      return !desktop && target.startsWith('/practice/app/#')
        ? ['返回练习记录', () => location.replace(target)] : home;
    }
    // Records preceding the per-attempt archive are keyed by BOTH the task
    // and the saved submission number. Never fall back to today's submission.
    async function readHistory() {
      const query = new URLSearchParams(location.search);
      const one = name => {
        const values = query.getAll(name);
        return values.length === 1 && /^[1-9]\d*$/.test(values[0]) && Number.isSafeInteger(+values[0])
          ? +values[0] : null;
      };
      const summary = query.has('history_summary') || query.has('history_number');
      const id = one(summary ? 'history_summary' : 'history_attempt'), number = one('history_number');
      const account = window.PracticeAccount;
      const unavailable = () => {
        if (account && !account.stale && account === window.PracticeAccount)
          panel('无法打开这条练习记录', '请返回练习记录重新打开。如果仍然打不开，请联系老师。', [backToHistory(query)]);
        return null;
      };
      if (desktop || writable || !owner || account?.owner !== owner || account.stale ||
          !id || (summary && (!number || query.has('history_attempt'))) ||
          query.has('task_id') || query.has('token') || query.has(kind === 'reading' ? 'section' : 'passage') ||
          (query.has(unit) && one(unit) !== scope) ||
          !['reading','listening'].includes(kind)) return unavailable();
      try {
        const path = summary ? 'summary/' + id + '/' + number + '/' + kind : 'attempt/' + id;
        const response = await timed('/api/practice/history/' + path,
          {credentials:'same-origin', headers:{'X-Practice-Owner':owner}});
        if (account.stale || account !== window.PracticeAccount || account.owner !== owner) return null;
        const {data} = response, saved = data?.submission;
        if (!response.ok || data?.ok !== true || data.kind !== kind ||
            (summary && (saved?.task_id !== id || saved.attempt_count !== number)) ||
            (!summary && data.attempt_id != null && data.attempt_id !== id) ||
            saved?.test_id !== material || !saved.answers ||
            data.scope_number !== scope) return unavailable();
        if (!data.review_unavailable && (data.review?.id !== material ||
            !Array.isArray(saved.results) || !saved.results.length))
          return unavailable();
        return response;
      } catch (_) { return unavailable(); }
    }
    function summary(response) {
      const params = new URLSearchParams(globalThis.location?.search);
      const reviewHistory = !desktop && (params.has('history_summary') || params.has('history_attempt'));
      // Verification identifies the material checked now, not a version saved at hand-in.
      const legacyUnavailable = !desktop && (response.review_unavailable === 'legacy_unavailable' ||
        ('current_review_version' in response &&
         (!version || response.current_review_version !== version || !response.review)));
      const unavailable = legacyUnavailable || response.review_unavailable || (reviewHistory && !response.review);
      if (!unavailable && (!response.material_version || response.material_version === version)) return false;
      const sub = response.submission;
      const actions = [reviewHistory ? backToHistory(params) : home];
      // A free paper can have a score from before material versions were recorded.
      // Use its existing redo control so confirmation and round checks still apply.
      if (writable && !task && !desktop && !reviewHistory && response.review_unavailable) {
        const redo = document.getElementById('resetBtn');
        if (redo && !redo.hidden) actions.unshift(['用当前题目重做', () => redo.click()]);
      }
      document.querySelectorAll('audio').forEach(a => a.pause());
      if (legacyUnavailable) {
        const score = (kind === 'listening' ? '得分 ' : '答对 ') + sub.correct_count + ' / ' + sub.total_count +
          (kind === 'listening' ? ' 分' : ' 题');
        panel('成绩已保存', '这份旧作业暂时不能看解析，请联系老师。第 ' +
          (sub.attempt_count || 1) + ' 次作答，' + score + '。', actions);
        return true;
      }
      panel('成绩已保留 · 原版材料不可用',
        '第 ' + sub.attempt_count + ' 次作答，' + (reviewHistory && kind === 'listening' ? '得分 ' : '答对 ') +
        sub.correct_count + ' / ' + sub.total_count + (reviewHistory && kind === 'listening' ? ' 分' : ' 题') +
        '。无法核实原版题目，已停止展示题面和解析，成绩未重算。', actions);
      return true;
    }
    let warned = false;
    function conflict() {
      if (warned) return;
      warned = true;
      panel('另一页已更新本次练习', '当前编辑仍留在本页，尚未保存或交卷。请先核对另一页的答案，重新打开会放弃本页未保存的编辑。',
        [['保留本页', close], ['放弃本页编辑并重开', () => location.reload()]]);
    }
    function denied() {
      panel('需要重新核实权限', '本页未覆盖原答卷。请使用原账号重新登录并打开原作业，或向老师核实权限。', [home]);
    }
    // A mock exam has begun meanwhile. The entrance of the app leads to it, the draft is kept.
    function examining(response) {
      if (!desktop || response.data.error !== 'exam_active') return false;
      PracticeAccount.leaveDesk();
      return true;
    }
    // This page may not open again just now, when the app is paused or has to be updated.
    // Its receipt can always be read, so the result is shown here.
    async function received() {
      panel('正在打开已交的结果', '请稍候。');
      let response;
      try {
        response = await timed(path + '/submission', {credentials:'same-origin'});
        if (response.status >= 500) throw Error();
      } catch (_) {
        return panel('暂时打不开已交的结果', '成绩已经收到，不受影响。请检查网络后再试。',
          [['再试一次', received], home]);
      }
      if (!response.ok) return examining(response) || denied();
      if (!response.data.attempt_id || !response.data.submission) return explain('task_changed');
      if (PracticeAccount.stale) return;
      close();
      await restore(response);
    }
    // The desktop app shows no alerts, and an assignment is handed in only once there.
    function explain(code) {
      const told = {
        task_changed: ['作业已有变化', '老师可能调整了这份作业。本页的作答没有提交。', [home]]
      };
      told.stale_round = told.round_conflict = ['这份作业已经交过卷',
        '成绩以已收到的那次为准，它可能来自手机或网页。本页的作答没有提交，也不计入成绩。',
        [['查看已交的结果', received], home]];
      if (!desktop || !told[code]) return false;
      document.querySelectorAll('audio').forEach(a => a.pause());
      panel(...told[code]);
      return true;
    }
    function retryPanel(checked) {
      panel(checked ? '暂未查到本轮交卷' : '交卷结果待确认',
        checked ? '本机已保留原答案。可重试本次交卷，不会另记一次。' : '请检查网络。恢复后先核对回执，再决定是否重发。',
        [[checked ? '重试本次交卷' : '核对回执', () => recover(checked)], home]);
    }
    async function recover(resend = false) {
      panel('正在核对本次交卷', '请稍候，正在查找原轮次的回执。');
      let response;
      try {
        response = await timed(path + '/submission?' + params, {credentials:'same-origin'});
        if (!response.ok) return examining(response) || denied();
        if (!response.data.received) {
          if (pending.material_version !== version) { clear(); return outdated(); }
          if (!resend) return retryPanel(true);
          if (!current()) return denied();
          const body = {...pending, round_id:round, owner_key:owner};
          if (task) Object.assign(body, {task_id:Number(task), token:desktop ? undefined : params.get('token')});
          if (scope) body[unit + '_number'] = scope;
          response = await timed(path + '/submit', {method:'POST', credentials:'same-origin',
            headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
        }
      } catch (_) { return retryPanel(false); }
      if (response.data.error === 'material_changed') return outdated();
      // Another round counts by now. Asking for this one again could never succeed.
      if (['stale_round', 'round_conflict', 'task_changed'].includes(response.data.error)) {
        clear();
        return superseded(response.data.error);
      }
      if (!response.ok || !response.data.attempt_id || !response.data.submission) return examining(response) || denied();
      if (PracticeAccount.stale) return;
      clear();
      await restore(response);
    }
    async function send(url, options) {
      if (desktop && (!writable || PracticeAccount.stale)) return null;
      if (!writable) return fetch(url, options);
      if (pending) return null;
      pending = true;
      const {answers, duration_seconds, material_version, redo, base_task_id, base_attempt} = JSON.parse(options.body);
      const snapshot = {answers, duration_seconds, material_version, redo, base_task_id, base_attempt};
      try {
        await persist(answers, 'submit', snapshot);
      } catch (err) {
        pending = null;
        if (err.message === 'draft_conflict') { warned = false; conflict(); return null; }
        panel('未能保存答卷', '浏览器存储不可用，本次没有发送。请保留本页，恢复存储后再交卷。', [['返回答题', close]]);
        return null;
      }
      pending = snapshot;
      panel('正在交卷', '正在等待老师端接收。');
      let response;
      try {
        response = await timed(url, options);
        if (response.status >= 500 || (response.ok && !response.data.attempt_id)) throw Error();
      } catch (_) {
        if (!desktop || !PracticeAccount.stale) await recover();
        return null;
      }
      if (desktop && PracticeAccount.stale) return null;
      if (response.data.error === 'material_changed') { clear(); outdated(); return null; }
      if ([401,403].includes(response.status) || response.data.error === 'identity_changed') return denied();
      clear();
      return examining(response) ? null : response;
    }
    return {
      send, summary, readHistory, conflict, explain, waiting: () => Boolean(pending),
      check(callback) {
        restore = callback;
        if (pending) { recover(); return true; }
        if (inaccessible && writable) {
          panel('浏览器存储不可用', '无法读取本机草稿。请先允许网站存储并重新打开，或留在本页核对保存状态。', [['留在本页',close],home]);
        }
        if (mismatch) {
          panel('材料已更新', '旧草稿的版本与本次题目无法匹配。旧草稿已隔离，不会自动提交。', [['打开本次练习', close], home]);
        }
        return false;
      }
    };
  }
  window.PracticeDelivery = {create};
})();
