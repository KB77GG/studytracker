/* The teacher's replacement panel, opened from the results and from the proctoring page alike.
   A button carries data-replace="/admin/mock-exams/<exam>/sessions/<sitting>", or data-duplicates
   for the panel which compares several sittings of the same student. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else if (root.document) api.install(root);
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const LIMIT = 20000;
  const PANELS = {
    replace: { path: '/replace', name: '换卷' },
    duplicates: { path: '/duplicates', name: '核对重复场次' },
  };
  const OUTDATED = ['changed', 'already_replaced', 'request_used', 'submitted', 'time_up'];

  class Answered extends Error {}  // the server decided; anything else leaves the outcome open

  async function call(win, url, body) {
    const options = { credentials: 'same-origin', cache: 'no-store', signal: win.AbortSignal?.timeout?.(LIMIT) };
    if (body !== undefined) {
      Object.assign(options, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    }
    const response = await win.fetch(url, options);
    const data = await response.json();
    if (response.ok && data.ok) return data;
    throw Object.assign(new Answered(data.error || '请求未完成'), { code: data.code });
  }

  function fields(win, form) {
    const result = {};
    for (const [name, value] of new win.FormData(form)) {
      if (name === 'replace_mode') continue;
      if (name.endsWith('_sprint_part')) (result[name] ||= []).push(value);
      else result[name] = value;
    }
    return result;
  }

  /* "mine": done by this request. "other": somebody else was first. "none": nothing happened. */
  async function outcome(ask, request) {
    const { replacement } = await ask();
    if (!replacement) return { kind: 'none' };
    return { kind: replacement.request_id === request ? 'mine' : 'other', replacement };
  }

  function install(win) {
    const doc = win.document;
    let dialog, timer, changed = false;
    const element = (tag, text, attributes = {}) => {
      const node = doc.createElement(tag);
      if (text) node.textContent = text;
      for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
      return node;
    };

    function shell() {
      dialog = element('dialog', '', { class: 'replace-dialog' });
      doc.body.appendChild(dialog);
      dialog.addEventListener('close', () => {
        win.clearInterval(timer);
        if (changed) doc.dispatchEvent(new win.CustomEvent('mock-exam-replaced'));
        changed = false;
      });
      dialog.addEventListener('click', event => {
        if (event.target.closest('[data-replace-close]') && !dialog.dataset.busy) dialog.close();
      });
      dialog.addEventListener('cancel', event => { if (dialog.dataset.busy) event.preventDefault(); });
    }

    async function open(base, page = PANELS.replace, note = '') {
      if (!dialog) shell();
      win.clearInterval(timer);
      dialog.setAttribute('aria-label', page.name);
      dialog.replaceChildren(element('p', '正在读取…', { style: 'padding:24px' }));
      if (!dialog.open) dialog.showModal();
      try {
        const response = await win.fetch(base + page.path, { credentials: 'same-origin', cache: 'no-store' });
        if (!response.ok) throw new Error();
        dialog.innerHTML = await response.text();
        if (page === PANELS.replace) wire(base); else compare(base, note);
      } catch {
        const close = element('button', '关闭', { type: 'button', class: 'btn btn-outline', 'data-replace-close': '' });
        dialog.replaceChildren(element('p', page.name + '面板暂时打不开，原场不受影响。', { style: 'padding:24px 24px 8px' }), close);
        close.style.margin = '0 24px 24px';
      }
    }

    /* One sitting is kept, then each of the others is confirmed on its own, with a reason. */
    function compare(base, note) {
      const error = dialog.querySelector('[data-replace-error]');
      const say = text => { error.textContent = text; error.hidden = !text; };
      say(note);
      const form = dialog.querySelector('[data-duplicates-form]');
      const button = form?.querySelector('[type=submit]');
      if (!button) return;
      const chosen = () => form.querySelector('[name=keep]:checked');
      function sync() {
        const keep = chosen()?.value;
        let some = false;
        for (const part of form.querySelectorAll('[data-void]')) {
          const box = part.querySelector('[name=void]'), reason = part.querySelector('[data-void-reason]');
          part.hidden = !keep || box.value === keep;
          if (part.hidden) box.checked = false;
          reason.hidden = reason.querySelector('input').disabled = !box.checked;
          some = some || box.checked;
        }
        button.disabled = !some;
      }
      form.addEventListener('change', sync);
      sync();
      form.addEventListener('submit', async event => {
        event.preventDefault();
        if (dialog.dataset.busy) return;
        const keep = chosen();
        const body = {
          keep: Number(keep.value), version: keep.dataset.version,
          void: [...form.querySelectorAll('[name=void]:checked')].map(box => ({
            id: Number(box.value), reason: box.closest('[data-void]').querySelector('[data-void-reason] input').value,
          })),
        };
        say('');
        button.disabled = true;
        button.textContent = '正在作废…';
        dialog.dataset.busy = '1';
        let result = '';
        try { await call(win, base + PANELS.duplicates.path, body); changed = true; }
        catch (problem) {
          result = problem instanceof Answered ? problem.message
            : '没有收到答复，不确定刚才有没有作废。下面是重新读取的最新情况，请看清再继续。';
          changed = changed || !(problem instanceof Answered);
        }
        delete dialog.dataset.busy;
        void open(base, PANELS.duplicates, result);  // what counts now, whatever became of the request
      });
    }

    function wire(base) {
      const $ = name => dialog.querySelector('[data-replace-' + name + ']');
      const form = $('form'), error = $('error'), status = $('status');
      const fail = (text, action) => {
        error.replaceChildren(text);
        if (action) {
          const button = element('button', action[0], { type: 'button', class: 'btn btn-outline' });
          button.addEventListener('click', action[1]);
          error.append(' ', button);
        }
        error.hidden = !text;
      };

      function show(link) {
        if (form) form.hidden = true;
        fail('');
        const actions = element('div', '', { class: 'replace-actions' });
        const times = ['发出 ' + link.sent_at + (link.sent_count > 1 ? '（第 ' + link.sent_count + ' 次）' : '')];
        if (link.received_at) times.push('收到 ' + link.received_at);
        if (link.started_at) times.push('开始 ' + link.started_at);
        status.replaceChildren(element('p', link.text, { class: 'replace-state' }), element('p', times.join(' · ')));
        if (link.trouble) status.append(element('p', link.trouble, { class: 'replace-alert', role: 'alert' }));
        if (link.state === 'waiting') {
          status.append(element('p', '学生打开的考试页或学习桌会自动进入新卷准备页。已离线的学生重新打开后先看到新安排。'));
          const again = element('button', '重发通知', { type: 'button', class: 'btn btn-outline' });
          again.addEventListener('click', async () => {
            again.disabled = true;
            try { show((await call(win, base + '/replacement/resend', {})).replacement); }
            catch (problem) { fail(problem instanceof Answered ? problem.message : '网络中断，没有重发。'); refresh(); }
          });
          actions.append(again);
        }
        if (link.entry_url && ['waiting', 'received'].includes(link.state)) {
          const copy = element('button', '复制新入口', { type: 'button', class: 'btn btn-outline' });
          copy.addEventListener('click', async () => {
            const address = new URL(link.entry_url, win.location.origin).href;
            try { await win.navigator.clipboard.writeText(address); copy.textContent = '已复制'; }
            catch { fail('不能自动复制。新入口：' + address); }
          });
          actions.append(copy);
          status.append(element('p', '人工备用：学生打开新入口后，还要输入姓名和口令 ' + link.pincode + '。入口只对这名学生有效，口令请当面告诉。'));
        }
        if (link.results_url) actions.append(element('a', '新场成绩', { class: 'btn btn-outline', href: link.results_url }));
        if (link.monitor_url) actions.append(element('a', '新场监考', { class: 'btn btn-outline', href: link.monitor_url }));
        status.append(actions);
        status.hidden = false;
        win.clearInterval(timer);
        if (['waiting', 'received'].includes(link.state)) timer = win.setInterval(refresh, 3000);
      }

      async function refresh() {
        try {
          const { replacement } = await call(win, base + '/replacement');
          if (replacement && dialog.open) show(replacement);
        } catch { /* The next round asks again; the last known state stays. */ }
      }

      if (status.dataset.link) return show(JSON.parse(status.dataset.link));
      if (!form) return;

      const template = form.querySelector('#replaceTemplate'), papers = $('papers'), history = $('history');
      const mode = () => form.elements.replace_mode.value;
      let known = {};
      const hint = (section, id) => known[section]?.[id];
      function list() {
        const chosen = JSON.parse(template.selectedOptions[0]?.dataset.papers || '[]');
        papers.replaceChildren(...chosen.map(item => element('li', ({ listening: '听力', reading: '阅读', writing: '写作' })[item.section] +
          '：' + item.label + ' · ' + item.minutes + ' 分钟' + (hint(item.section, item.id) ? '（' + hint(item.section, item.id) + '）' : ''))));
      }
      function switchMode() {
        const own = mode() === 'choose';
        // A disabled fieldset neither holds up the form nor sends anything.
        $('choose').hidden = $('choose').disabled = !own;
        $('template').hidden = own;
        template.required = !own;
      }
      form.querySelectorAll('[data-sprint-picker]').forEach(picker => win.MockSprintPicker?.install(picker));
      form.querySelectorAll('[name=replace_mode]').forEach(option => option.addEventListener('change', switchMode));
      template.addEventListener('change', list);
      switchMode();
      list();

      win.fetch(base + '/replace/history', { credentials: 'same-origin' }).then(r => r.json()).then(data => {
        known = data.papers || {};
        for (const section of ['listening', 'reading']) {
          for (const option of form.querySelectorAll('[name=' + section + '_test_id] option')) {
            if (hint(section, option.value)) option.textContent += '（' + hint(section, option.value) + '）';
          }
        }
        const count = Object.values(known).reduce((sum, found) => sum + Object.keys(found).length, 0);
        history.textContent = count ? '本系统里有记录的试卷已标出做过或打开过的日期。没有标出的只表示暂无记录。' : '本系统暂无这名学生做过试卷的记录。';
        list();
      }).catch(() => { history.textContent = '暂时查不到做题记录，不影响换卷。'; });

      const button = form.querySelector('[type=submit]');
      const request = form.dataset.request;
      function busy(on) {
        button.disabled = on;
        if (on) dialog.dataset.busy = '1'; else delete dialog.dataset.busy;
        button.textContent = on ? '正在换卷…' : '换卷并推送';
      }

      /* No answer is not a "no": look what became of this very request before anything else. */
      async function settle() {
        busy(true);
        fail('没有收到答复，正在核对刚才的换卷是否成功…');
        for (let round = 0; round < 3; round += 1) {
          try {
            const result = await outcome(() => call(win, base + '/replacement'), request);
            busy(false);
            if (result.kind === 'none') return fail('这次没有换成，原场继续。可以再点一次「换卷并推送」。');
            changed = true;
            return show(result.replacement);
          } catch { await new Promise(resolve => win.setTimeout(resolve, 2000)); }
        }
        busy(false);
        button.disabled = true;
        fail('网络中断，还不知道有没有换成。请先不要重复操作。', ['核对结果', settle]);
      }

      form.addEventListener('submit', async event => {
        event.preventDefault();
        if (dialog.dataset.busy) return;
        fail('');
        const own = mode() === 'choose';
        const body = {
          request_id: request, version: form.dataset.version, mode: mode(),
          reason: form.querySelector('#replaceReason').value,
          ...(own ? { form: fields(win, form) } : { template: Number(template.value) }),
        };
        busy(true);
        try {
          const { replacement } = await call(win, base + '/replace', body);
          busy(false);
          changed = true;
          show(replacement);
        } catch (problem) {
          if (!(problem instanceof Answered)) return settle();
          busy(false);
          fail(problem.message, OUTDATED.includes(problem.code) ? ['重新打开', () => open(base)] : null);
        }
      });
    }

    doc.addEventListener('click', event => {
      const button = event.target.closest?.('[data-replace],[data-duplicates]');
      if (!button) return;
      const { replace, duplicates } = button.dataset;
      if (replace) void open(replace); else void open(duplicates, PANELS.duplicates);
    });
    return { open };
  }

  return { install, call, fields, outcome, Answered };
}));
