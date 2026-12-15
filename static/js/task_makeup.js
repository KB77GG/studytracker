// Historical makeups only. Regular assignments and the follow-up board publish independently.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const dialog = $('taskMakeup');
  if (!dialog) return;
  const student = $('makeupStudent'), date = $('makeupDate'), list = $('makeupItems');
  const preview = $('makeupPreview'), commit = $('makeupCommit'), back = $('makeupBack');
  let boot, person, tasks = [], checked = null, busy = false;
  let picks = new Set();

  function tell(text, error = false) {
    $('makeupMessage').textContent = text;
    $('makeupMessage').className = error ? 'makeup-error' : '';
  }

  async function request(path, body) {
    const response = await fetch('/api/task-daily/' + path, {
      method: body ? 'POST' : 'GET', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': boot?.csrf_token || '' },
      body: body ? JSON.stringify(body) : undefined
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) throw new Error(data.message || '请求失败，请刷新后重试。');
    return data;
  }

  // Restore only IDs still eligible in a fresh query. Never restore an approval.
  const storageKey = () => 'task-makeup:' + [boot.actor_id, person.id, date.value].join(':');
  function save() {
    try { sessionStorage.setItem(storageKey(), JSON.stringify([...picks])); }
    catch (_) { /* The selection still works in memory. */ }
  }

  function controls() {
    for (const field of [student, date, $('makeupSearch')]) field.disabled = !boot || busy || !!checked;
    for (const input of list.querySelectorAll('input')) input.disabled = busy || !!checked;
    preview.hidden = !!checked;
    preview.disabled = busy || !picks.size;
    preview.textContent = picks.size ? '检查所选 ' + picks.size + ' 项' : '检查所选任务';
    back.hidden = commit.hidden = !checked;
    back.disabled = busy;
    $('makeupReload').disabled = busy;
    const count = checked?.rows.length || 0;
    commit.disabled = busy || !count;
    commit.textContent = '确认布置 ' + count + ' 项';
  }

  async function run(action) {
    if (busy) return;
    busy = true;
    controls();
    try { await action(); }
    catch (error) {
      checked = null;
      render();
      tell(error.message + (boot ? ' 请重新核对后再试。' : ' 请关闭后重新打开。'), true);
    } finally {
      busy = false;
      controls();
    }
  }

  const rowId = task => 'makeup_' + task.id + '_' + date.value;
  function removePublished(results) {
    const done = new Set(results.filter(r => ['published', 'done'].includes(r.status)).map(r => r.id));
    if (done.size) {
      for (const task of tasks) if (done.has(rowId(task))) picks.delete(task.id);
      tasks = tasks.filter(t => !done.has(rowId(t)));
      save();
      $('makeupReload').hidden = false;
    }
    return done.size;
  }

  function render(results = []) {
    list.replaceChildren();
    for (const task of tasks) {
      if (checked && !picks.has(task.id)) continue;
      const result = results.find(r => r.id === rowId(task));
      const label = document.createElement('label');
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.checked = picks.has(task.id);
      input.onchange = () => {
        if (input.checked) picks.add(task.id);
        else picks.delete(task.id);
        save();
        controls();
      };
      const text = document.createElement('span');
      text.textContent = result?.title || task.title;
      const info = document.createElement('small');
      const progress = task.progress || {};
      const percent = progress.completion == null ? '' : ' · 已完成 ' + progress.completion + '%';
      info.textContent = task.date + ' · ' + task.label + percent + ' · 计划 ' + (task.minutes || 20) + ' 分钟';
      text.append(info);
      if (result) {
        const status = document.createElement('small');
        if (result.status === 'error') status.className = 'makeup-error';
        status.textContent = result.message;
        text.append(status);
      }
      label.append(input, text);
      list.append(label);
    }
    list.scrollTop = 0;
  }

  function reset() {
    checked = person = null;
    tasks = [];
    picks.clear();
    list.replaceChildren();
    tell('');
    controls();
  }

  $('openTaskMakeup').onclick = () => {
    dialog.showModal();
    if (busy) return;
    boot = null;
    reset();
    $('makeupNames').replaceChildren();
    student.value = $('filterStudent').value.trim();
    run(async () => {
      tell('正在读取学生名单…');
      boot = await request('bootstrap');
      date.min = date.value = boot.today;
      $('makeupNames').replaceChildren(...boot.students.map(s => {
        const option = document.createElement('option');
        option.value = s.name;
        option.label = [s.pinyin, s.initials].filter(Boolean).join(' ');
        return option;
      }));
      tell('');
    }).then(() => { if (dialog.open && boot) student.focus(); });
  };
  $('makeupClose').onclick = () => dialog.close();
  $('makeupReload').onclick = () => window.location.reload();
  student.oninput = date.oninput = reset;
  $('makeupLookup').onsubmit = event => {
    event.preventDefault();
    if (busy || checked || !boot) return;
    reset();
    const name = student.value.trim().toLowerCase();
    const matches = boot.students.filter(s => name && [s.name.toLowerCase(), s.pinyin, s.initials].includes(name));
    if (matches.length !== 1) {
      tell(matches.length ? '匹配到多名学生，请核对完整姓名。' : '请从名单中选择学生。', true);
      return;
    }
    person = matches[0];
    student.value = person.name;
    run(async () => {
      tell('正在查询…');
      const data = await request('board', { student_ids: [person.id], date: date.value });
      const record = data.students.find(s => s.id === person.id);
      if (!record || record.error) throw new Error(record?.error || '未找到学生。');
      tasks = record.pending.filter(t => t.makeup);
      let ids = [];
      try { ids = JSON.parse(sessionStorage.getItem(storageKey()) || '[]'); } catch (_) {}
      picks = new Set(tasks.filter(t => Array.isArray(ids) && ids.includes(t.id)).map(t => t.id));
      const limit = record.pending_count > record.pending.length ? '仅检查最近 30 项未完成记录。' : '';
      tell(limit + (tasks.length ? '请按学习安排选择需要补做的任务。' : '没有可补做的任务。'));
      render();
    });
  };

  preview.onclick = () => {
    if (!picks.size || checked) return;
    run(async () => {
      const rows = tasks.filter(t => picks.has(t.id)).map(task => ({
        id: rowId(task), action: 'makeup', student_id: person.id, source_task_id: task.id,
        date: date.value, minutes: task.minutes || 20
      }));
      tell('正在检查所选任务…');
      const data = await request('preview', { rows });
      const fingerprints = Object.fromEntries(data.rows
        .filter(r => r.status === 'ok' && r.fingerprint).map(r => [r.id, r.fingerprint]));
      const done = removePublished(data.rows);
      if (!picks.size) {
        render();
        tell('已布置，无需重复。');
        return;
      }
      checked = { rows: rows.filter(r => fingerprints[r.id]), fingerprints };
      render(data.rows);
      const skipped = done ? '已跳过 ' + done + ' 项已布置任务。' : '';
      tell(person.name + ' · ' + date.value + ' · ' + skipped + '仅布置检查通过的任务。');
    });
  };
  back.onclick = () => {
    checked = null;
    tell('请重新选择并检查。');
    render();
    controls();
  };
  commit.onclick = () => {
    if (!checked?.rows.length) return;
    run(async () => {
      tell('正在布置…');
      const { results } = await request('commit', checked);
      const done = removePublished(results);
      checked = null;
      render(results);
      tell('已处理 ' + done + ' 项。' + (picks.size ? '剩余 ' + picks.size + ' 项请重新检查。' : ''));
    });
  };
})();
