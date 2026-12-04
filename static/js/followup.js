(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else {
    root.FollowupBoard = api;
    if (root.document) root.document.addEventListener('DOMContentLoaded', function () { api.mount(root.document, root); });
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var API = '/api/followup';
  var WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  var POLL_MS = 30000;

  function clock(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (!Number.isFinite(date.getTime())) return '';
    return date.toLocaleTimeString('zh-CN', { timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hour12: false });
  }
  function who(flag) {
    if (!flag) return '';
    return [flag.by, clock(flag.at)].filter(Boolean).join(' ');
  }
  function statusTone(label) {
    return { '完成': 'done', '部分完成': 'partial', '未完成': 'todo' }[label] || 'none';
  }
  // Reminding is not resolving: a reminded student who is still unfinished stays in
  // "需要跟进" so the next shift keeps following up.
  function needsAttention(row) {
    var label = row.today && row.today.label;
    return label === '未完成' || label === '部分完成';
  }
  function notReminded(row) {
    return needsAttention(row) && !(row.reminded && row.reminded.value);
  }
  // Past days: what the board showed that day ("当时") vs. now.
  function statusView(summary) {
    var count = function (s) { return s.label + (s.total ? ' ' + s.done + '/' + s.total : ''); };
    if (!summary) return { label: '', text: '', note: '' };
    if (!('seen' in summary)) return { label: summary.label, text: count(summary), note: '' };
    if (!summary.seen) return { label: summary.label, text: count(summary), note: summary.total ? '当天没有查看记录，这是现在的状态' : '' };
    var at = clock(summary.seen.at);
    return {
      label: summary.seen.label,
      text: count(summary.seen),
      note: '当时' + (at ? '（截至 ' + at + '）' : '') + (summary.later ? '；现在 ' + count(summary) + ' · ' + summary.later : ''),
    };
  }
  function matches(row, query) {
    var q = String(query || '').replace(/\s+/g, '').toLowerCase();
    return !q || String(row.name || '').toLowerCase().indexOf(q) !== -1;
  }
  function visibleRows(rows, query, attention) {
    return (rows || []).filter(function (row) { return matches(row, query) && (!attention || needsAttention(row)); });
  }
  function weekText(week) {
    return (week || []).map(function (item) { return item.name + ' ' + item.done + '/' + item.total; }).join(' · ');
  }
  function examBadge(profile) {
    if (!profile) return '';
    if (profile.exam_date && profile.exam_days_left !== null && profile.exam_days_left !== undefined) {
      var parts = profile.exam_date.split('-');
      var left = profile.exam_days_left;
      return Number(parts[1]) + '.' + Number(parts[2]) + ' 考试 · ' + (left > 0 ? '还剩' + left + '天' : left === 0 ? '今天' : '已过');
    }
    return profile.exam_note ? '考试：' + profile.exam_note : '';
  }
  function addDays(iso, amount) {
    var date = new Date(iso + 'T12:00:00Z');
    date.setUTCDate(date.getUTCDate() + amount);
    return date.toISOString().slice(0, 10);
  }
  function createRequest(fetcher, csrf) {
    return async function (path, body) {
      var init = { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: { Accept: 'application/json' } };
      if (body) {
        init.headers['Content-Type'] = 'application/json';
        init.headers['X-CSRF-Token'] = csrf();
        init.body = JSON.stringify(body);
      }
      var response;
      try { response = await fetcher(path, init); } catch (error) { throw new Error('网络连接失败，请检查网络后重试。'); }
      var data;
      try { data = await response.json(); } catch (error) { throw new Error('登录状态可能已过期，请刷新页面或重新登录。'); }
      if (!response.ok || data.ok === false) {
        var failure = new Error(data.message || data.error || '操作失败，请重试。');
        failure.status = response.status;
        failure.code = data.error;
        failure.current = data.current;
        throw failure;
      }
      return data;
    };
  }

  function mount(doc, win) {
    var $ = function (id) { return doc.getElementById(id); };
    function h(tag, attrs, children) {
      var node = doc.createElement(tag);
      Object.keys(attrs || {}).forEach(function (key) {
        var value = attrs[key];
        if (value === null || value === undefined || value === false) return;
        if (key === 'className') node.className = value;
        else if (key === 'text') node.textContent = value;
        else if (key === 'onclick') node.addEventListener('click', value);
        else node.setAttribute(key, value === true ? '' : value);
      });
      (children || []).forEach(function (child) { if (child) node.appendChild(typeof child === 'string' ? doc.createTextNode(child) : child); });
      return node;
    }
    var state = { data: null, csrf: '', date: '', editing: false, busy: false, students: null, preview: null, importPayload: null };
    var request = createRequest(win.fetch.bind(win), function () { return state.csrf; });
    var assign = null; // assign mode (static/js/followup_assign.js), created once the helpers exist

    function notify(text, isError) {
      var box = $('fuMessage');
      box.hidden = !text;
      box.textContent = text || '';
      box.classList.toggle('is-error', Boolean(isError));
    }
    async function load(silent) {
      try {
        var data = await request(API + '/board?date=' + encodeURIComponent(state.date || ''));
        state.csrf = data.csrf_token;
        state.data = data;
        state.date = data.date;
        if (!state.editing) render();
        if (!silent) notify('');
      } catch (error) { if (!silent) notify(error.message, true); }
    }
    // fromEditor: only the open editor's own successful save closes it; a failed save
    // keeps the editor and the typed text (other clicks finishing later never close it).
    // Returns the error, or null on success.
    async function save(path, body, okText, fromEditor) {
      var failure = null;
      try {
        await request(API + path, body);
        if (okText) notify(okText);
        if (fromEditor) state.editing = false;
      } catch (error) {
        failure = error;
        notify(fromEditor ? '没保存成功：' + error.message + '（刚写的内容还在编辑框里）'
          : error.message + (error.code === 'conflict' ? '（已刷新为最新内容）' : ''), true);
      }
      await load(true);
      return failure;
    }

    // ---- top area ----
    function renderTop() {
      var data = state.data, s = data.summary;
      $('fuDate').value = data.date;
      $('fuWeekday').textContent = WEEKDAYS[data.weekday] + (data.date === data.today ? ' · 今天' : '');
      $('fuReadonly').hidden = data.editable;
      var chips = $('fuChips');
      chips.textContent = '';
      [['学生', s.students, ''], ['今日完成', s.done, 'done'], ['未完成', s.unfinished, 'todo'], ['已提醒', s.reminded, ''], ['来机构', s.came, '']]
        .forEach(function (c) { chips.appendChild(h('span', { className: 'fu-chip fu-chip-' + (c[2] || 'plain') }, [c[0] + ' ', h('strong', { text: String(c[1]) })])); });
      var list = $('fuRoutines');
      list.textContent = '';
      data.routines.forEach(function (item) {
        var box = h('input', { type: 'checkbox', 'aria-label': item.title });
        box.checked = Boolean(item.done);
        box.disabled = !data.editable || !item.today;
        box.addEventListener('change', function () { save('/routine/check', { id: item.id, date: data.date, done: box.checked }); });
        list.appendChild(h('li', { className: 'fu-routine' + (item.today ? '' : ' is-off') + (item.done ? ' is-done' : '') }, [
          box, h('span', { className: 'fu-time', text: item.time_label || '' }),
          h('span', { className: 'fu-routine-text', text: item.title }),
          item.done ? h('small', { className: 'fu-who', text: '✓ ' + who(item.done) }) : (!item.today ? h('small', { className: 'fu-who', text: '今天不用' }) : null),
          h('button', { type: 'button', className: 'tp-text-button', text: '编辑', onclick: function () { openRoutine(item); } }),
        ]));
      });
      if (!data.routines.length) list.appendChild(h('li', { className: 'fu-muted', text: '还没有每日事项，可导入在线表格底部的清单。' }));
      var alerts = $('fuAlerts');
      alerts.textContent = '';
      var a = data.alerts;
      alerts.appendChild(alertLine('未完成且未提醒', a.unfinished_not_reminded.join('、') || '无'));
      alerts.appendChild(alertLine('已提醒仍未完成', a.unfinished_reminded.map(function (r) { return r.name + '（' + who(r) + '）'; }).join('、') || '无'));
      alerts.appendChild(alertLine('明天有课', !a.classes_tomorrow ? '暂时读不到明天的排课，请到排课系统确认' :
        (a.classes_tomorrow.map(function (r) { return r.name + ' ' + r.lessons.map(function (l) { return (l.start ? l.start + ' ' : '') + l.course; }).join('、'); }).join('；') || '无')));
      alerts.appendChild(alertLine('15天内考试', a.exams_soon.map(function (r) { return r.name + '（' + (r.days_left === 0 ? '今天' : '还剩' + r.days_left + '天') + '）'; }).join('、') || '无（在学生详情里填考试日期后自动提醒）'));
      var guides = $('fuGuides');
      guides.textContent = '';
      data.guides.forEach(function (item) { guides.appendChild(h('li', {}, [item.title, ' ', h('button', { type: 'button', className: 'tp-text-button', text: '编辑', onclick: function () { openRoutine(item, 'guide'); } })])); });
      $('fuGuideCount').textContent = data.guides.length ? '（' + data.guides.length + '条）' : '';
      var links = $('fuLinks');
      links.textContent = '';
      data.links.forEach(function (item) { links.appendChild(h('a', { href: item.url, target: '_blank', rel: 'noopener', text: item.title })); });
    }
    function alertLine(label, text) { return h('p', {}, [h('strong', { text: label + '：' }), text]); }

    // ---- table ----
    // onSave(text, expected) returns save()'s promise (error or null).
    function editable(row, cell, value, placeholder, onSave, multiline) {
      var text = h('div', { className: 'fu-text' + (value ? '' : ' is-empty'), text: value || placeholder });
      if (!state.data.editable) return text;
      text.tabIndex = 0;
      function open() {
        if (state.editing) return;
        state.editing = true;
        var area = h(multiline ? 'textarea' : 'input', { className: 'fu-editor', rows: multiline ? '4' : null });
        area.value = value || '';
        var saveBtn = h('button', { type: 'button', className: 'tp-button tp-button-primary', text: '保存' });
        var cancel = h('button', { type: 'button', className: 'tp-button', text: '取消' });
        var problem = h('small', { className: 'fu-edit-error', hidden: true });
        var wrap = h('div', { className: 'fu-editing' }, [area, problem, h('div', { className: 'fu-edit-actions' }, [saveBtn, cancel])]);
        cell.replaceChild(wrap, text);
        area.focus();
        var base = value || '';
        async function submit() {
          if (saveBtn.disabled) return;
          saveBtn.disabled = true;
          var error = await onSave(area.value, base);
          saveBtn.disabled = false;
          if (!error) return;
          problem.hidden = false;
          if (error.code === 'conflict' && error.current) {
            // Someone else saved first: show their version; saving again replaces it knowingly.
            base = error.current.value || '';
            problem.textContent = (error.current.by || '别人') + (error.current.at ? ' ' + clock(error.current.at) : '') + ' 已改为：「' + (base || '（空）') + '」。你的内容还在框里，确认无误再点保存会覆盖它。';
          } else {
            problem.textContent = '没保存成功：' + error.message + ' 内容还在，可以再点保存。';
          }
        }
        saveBtn.addEventListener('click', submit);
        cancel.addEventListener('click', function () { state.editing = false; render(); });
        area.addEventListener('keydown', function (event) {
          if (event.key === 'Escape') { state.editing = false; render(); }
          if (event.key === 'Enter' && (event.ctrlKey || event.metaKey || !multiline)) { event.preventDefault(); submit(); }
        });
      }
      text.addEventListener('click', open);
      text.addEventListener('keydown', function (event) { if (event.key === 'Enter') open(); });
      return text;
    }
    function statusCell(summary) {
      var cell = h('td', { className: 'fu-status' }), view = statusView(summary);
      var badge = h('button', { type: 'button', className: 'fu-badge fu-tone-' + statusTone(view.label), text: view.text });
      var list = h('ul', { className: 'fu-task-list', hidden: true }, summary.tasks.map(function (t) { return h('li', {}, [h('span', { className: 'fu-dot fu-tone-' + (t.status === 'completed' || t.status === 'submitted' ? 'done' : t.status === 'pending' ? 'todo' : 'partial') }), t.title + ' · ' + t.status_label]); }));
      badge.disabled = !summary.tasks.length;
      badge.addEventListener('click', function () { list.hidden = !list.hidden; });
      cell.append(badge);
      if (view.note) cell.appendChild(h('small', { className: 'fu-who' + (summary.later ? ' fu-later' : ''), text: view.note }));
      cell.appendChild(list);
      return cell;
    }
    function flagCell(row, field, onText, hint) {
      var flag = row[field], cell = h('td', { className: 'fu-flag' });
      var value = flag ? flag.value : null;
      if (value) {
        cell.appendChild(h('span', { className: 'fu-on', text: onText }));
        cell.appendChild(h('small', { className: 'fu-who', text: who(flag) }));
      }
      if (state.data.editable && value && field === 'reminded' && needsAttention(row)) {
        cell.appendChild(h('button', { type: 'button', className: 'tp-text-button', text: '再提醒', 'aria-label': '记录再次提醒', onclick: function () {
          save('/day', { student_id: row.student_id, date: state.data.date, field: field, value: true, expected: true }, '已记录再次提醒');
        } }));
      }
      if (state.data.editable) {
        var button = h('button', { type: 'button', className: value ? 'tp-text-button' : 'tp-button fu-mark', text: value ? '撤销' : '＋' + onText, 'aria-label': value ? '撤销' + onText : '标记' + onText });
        button.addEventListener('click', function () {
          if (value && !win.confirm('撤销「' + onText + '」？')) return;
          save('/day', { student_id: row.student_id, date: state.data.date, field: field, value: value ? null : true, expected: value });
        });
        cell.appendChild(button);
      }
      if (hint) cell.appendChild(h('small', { className: 'fu-hint', text: hint }));
      return cell;
    }
    function rowNode(row) {
      var nameCell = h('td', { className: 'fu-name' }, [h('strong', { text: row.name })]);
      var exam = examBadge(row.profile);
      if (exam) nameCell.appendChild(h('small', { className: 'fu-exam' + (row.profile.exam_days_left !== null && row.profile.exam_days_left <= 15 && row.profile.exam_days_left >= 0 ? ' is-soon' : ''), text: exam }));
      if (row.lessons_today.length) nameCell.appendChild(h('small', { className: 'fu-hint', text: '今天有课 ' + row.lessons_today.map(function (l) { return (l.start ? l.start + ' ' : '') + l.course; }).join('、') }));
      var ruleCell = h('td', { className: 'fu-rule' });
      ruleCell.appendChild(editable(row, ruleCell, row.profile.rule_text, '＋ 填写常规安排', function (value, expected) {
        return save('/profile', { student_id: row.student_id, field: 'rule_text', value: value, expected: expected }, '已保存', true);
      }, true));
      var noteCell = h('td', { className: 'fu-note' });
      noteCell.appendChild(editable(row, noteCell, row.note.text, '＋ 写当天备注', function (value, expected) {
        return save('/day', { student_id: row.student_id, date: state.data.date, field: 'note', value: value, expected: expected }, '已保存', true);
      }, true));
      if (row.note.text) noteCell.appendChild(h('small', { className: 'fu-who', text: who(row.note) }));
      if (row.previous_note) noteCell.appendChild(h('small', { className: 'fu-prev', text: '上次（' + row.previous_note.day.slice(5) + (row.previous_note.by ? ' ' + row.previous_note.by : '') + '）：' + row.previous_note.text }));
      var longCell = h('td', { className: 'fu-note' });
      longCell.appendChild(editable(row, longCell, row.profile.long_note, '＋ 长期备注', function (value, expected) {
        return save('/profile', { student_id: row.student_id, field: 'long_note', value: value, expected: expected }, '已保存', true);
      }, true));
      var more = h('td', {}, [h('button', { type: 'button', className: 'tp-text-button', text: '详情', onclick: function () { openStudent(row); } })]);
      var tr = h('tr', { className: notReminded(row) ? 'is-attention' : needsAttention(row) ? 'is-reminded' : '' }, [
        nameCell, ruleCell, statusCell(row.yesterday), statusCell(row.today),
        h('td', { className: 'fu-week', text: weekText(row.week) || '—' }),
        flagCell(row, 'reminded', '已提醒'),
        flagCell(row, 'came', '来了', row.lessons_today.length && !(row.came && row.came.value) ? '今天有课' : ''),
        flagCell(row, 'speaking', '已练习', row.speaking_in_system && !(row.speaking && row.speaking.value) ? '系统里有口语练习' : ''),
        noteCell, longCell, more,
      ]);
      return tr;
    }
    function render() {
      if (!state.data) return;
      renderTop();
      var body = $('fuRows');
      body.textContent = '';
      var rows = visibleRows(state.data.rows, $('fuSearch').value, $('fuAttention').checked);
      if (assign) assign.sync(state.data);
      rows.forEach(function (row) {
        body.appendChild(rowNode(row));
        if (assign && assign.isOn()) body.appendChild(assign.extraRow(row));
      });
      $('fuEmpty').hidden = state.data.rows.length > 0;
    }

    // ---- dialogs ----
    function drawer(title, nodes) {
      $('fuDrawerTitle').textContent = title;
      var body = $('fuDrawerBody');
      body.textContent = '';
      nodes.forEach(function (node) { body.appendChild(node); });
      if (!$('fuDrawer').open) $('fuDrawer').showModal();
    }
    async function openStudent(row) {
      var fields = [['goal', '学生目标', false], ['exam_note', '考试大概日期（原文）', false], ['weak_points', '薄弱项及重点练习', true], ['interests', '兴趣', true]];
      var nodes = fields.map(function (f) {
        var input = h(f[2] ? 'textarea' : 'input', { className: 'fu-input', rows: f[2] ? '3' : null, disabled: !state.data.editable });
        input.value = row.profile[f[0]] || '';
        var start = input.value;
        input.addEventListener('change', async function () {
          var error = await save('/profile', { student_id: row.student_id, field: f[0], value: input.value, expected: start }, '已保存');
          if (!error) start = input.value;
          else if (error.code === 'conflict' && error.current) { start = error.current.value || ''; notify((error.current.by || '别人') + ' 已把「' + f[1] + '」改为：' + (start || '（空）') + '。你的内容还在框里，再改动一次即覆盖。', true); }
        });
        return h('label', { className: 'tp-field' }, [f[1], input]);
      });
      var exam = h('input', { type: 'date', className: 'fu-input', disabled: !state.data.editable });
      exam.value = row.profile.exam_date || '';
      var examStart = exam.value;
      exam.addEventListener('change', async function () {
        var error = await save('/profile', { student_id: row.student_id, field: 'exam_date', value: exam.value, expected: examStart }, '已保存');
        if (!error) examStart = exam.value;
        else if (error.code === 'conflict' && error.current) examStart = error.current.value || '';
      });
      nodes.push(h('label', { className: 'tp-field' }, ['确定的考试日期（填了会在考前15天、7天提醒安排模考）', exam]));
      var hist = h('div', { className: 'fu-history' }, [h('p', { className: 'fu-muted', text: '正在读取最近7天记录…' })]);
      nodes.push(hist);
      var remove = h('button', { type: 'button', className: 'tp-button tp-button-danger', text: '移出跟进名单' });
      remove.addEventListener('click', function () {
        if (!win.confirm('把 ' + row.name + ' 移出跟进名单？历史记录会保留，可以再加回来。')) return;
        $('fuDrawer').close();
        save('/roster', { action: 'remove', student_id: row.student_id }, '已移出');
      });
      nodes.push(remove);
      drawer(row.name, nodes);
      try {
        var data = await request(API + '/history/' + row.student_id + '?days=7');
        hist.textContent = '';
        hist.appendChild(h('h3', { text: '最近7天' }));
        var table = h('table', { className: 'fu-mini' }, [h('tr', {}, ['日期', '任务', '盯催', '来机构', '口语', '备注'].map(function (t) { return h('th', { text: t }); }))]);
        data.days.forEach(function (d) {
          var view = statusView(d.tasks);
          table.appendChild(h('tr', {}, [d.date.slice(5), view.text + (view.note ? ' · ' + view.note : ''),
            d.reminded && d.reminded.value ? who(d.reminded) || '✓' : '', d.came && d.came.value ? '来' : '', d.speaking && d.speaking.value ? '✓' : '',
            d.note.text ? d.note.text + (d.note.by ? '（' + d.note.by + '）' : '') : ''].map(function (t) { return h('td', { text: t }); })));
        });
        hist.appendChild(table);
        if (data.changes.length) {
          hist.appendChild(h('h3', { text: '修改记录' }));
          hist.appendChild(h('ul', { className: 'fu-changes' }, data.changes.slice(0, 20).map(function (c) {
            var what = c.field === 'assign' ? ' ' + c.new.slice(0, 120) : ' 改了' + c.label + (c.new ? '：' + c.new.slice(0, 60) : '（清空）');
            return h('li', { text: (c.at ? c.at.slice(5, 10) + ' ' + clock(c.at) : '') + ' ' + (c.by || '') + what });
          })));
        }
      } catch (error) { hist.textContent = error.message; }
    }
    function openRoutine(item, kind) {
      item = item || { title: '', time_label: '', weekdays: [], kind: kind || 'task' };
      var title = h('textarea', { className: 'fu-input', rows: '3' });
      title.value = item.title;
      var time = h('input', { className: 'fu-input', placeholder: '如 17:30，可不填' });
      time.value = item.time_label || '';
      var type = h('select', { className: 'fu-input' }, [h('option', { value: 'task', text: '每日事项（每天要勾）' }), h('option', { value: 'guide', text: '注意事项（只看不勾）' })]);
      type.value = item.kind || kind || (item.id && !('today' in item) ? 'guide' : 'task');
      var days = WEEKDAYS.map(function (label, index) {
        var box = h('input', { type: 'checkbox', value: String(index) });
        box.checked = (item.weekdays || []).indexOf(index) !== -1;
        return h('label', { className: 'fu-check' }, [box, label]);
      });
      var saveBtn = h('button', { type: 'button', className: 'tp-button tp-button-primary', text: '保存' });
      saveBtn.addEventListener('click', function () {
        var weekdays = days.map(function (l) { return l.firstChild; }).filter(function (b) { return b.checked; }).map(function (b) { return Number(b.value); });
        $('fuDrawer').close();
        save('/routine', { id: item.id || null, title: title.value, time_label: time.value, kind: type.value, weekdays: weekdays }, '已保存');
      });
      var nodes = [h('label', { className: 'tp-field' }, ['内容', title]), h('label', { className: 'tp-field' }, ['类型', type]),
        h('label', { className: 'tp-field' }, ['时间', time]), h('div', { className: 'fu-days' }, [h('span', { className: 'fu-muted', text: '哪几天（都不勾 = 每天）' })].concat(days)), saveBtn];
      if (item.id) {
        var remove = h('button', { type: 'button', className: 'tp-button tp-button-danger', text: '删除这条' });
        remove.addEventListener('click', function () { if (!win.confirm('删除这条？')) return; $('fuDrawer').close(); save('/routine', { id: item.id, remove: true }, '已删除'); });
        nodes.push(remove);
      }
      drawer(item.id ? '编辑事项' : '加事项', nodes);
    }
    async function openAddStudent() {
      var search = h('input', { className: 'fu-input', placeholder: '姓名或拼音首字母', autocomplete: 'off' });
      var list = h('ul', { className: 'fu-pick' });
      drawer('加学生到跟进名单', [search, list]);
      if (!state.students) {
        try { state.students = (await request(API + '/students')).students; } catch (error) { list.textContent = error.message; return; }
      }
      var onBoard = new Set(state.data.rows.map(function (r) { return r.student_id; }));
      function draw() {
        var q = search.value.replace(/\s+/g, '').toLowerCase();
        list.textContent = '';
        state.students.filter(function (s) { return !onBoard.has(s.id) && (!q || s.name.toLowerCase().indexOf(q) !== -1 || (s.initials || '').indexOf(q) === 0 || (s.pinyin || '').indexOf(q) === 0); })
          .slice(0, 30).forEach(function (s) {
            list.appendChild(h('li', {}, [s.name, h('button', { type: 'button', className: 'tp-button', text: '加入', onclick: function () { $('fuDrawer').close(); save('/roster', { action: 'add', student_id: s.id }, '已加入 ' + s.name); } })]));
          });
      }
      search.addEventListener('input', draw);
      draw();
      search.focus();
    }

    // ---- import ----
    function importBody() {
      return Object.assign({}, state.importPayload || { text: $('fuImportText').value }, { overwrite: $('fuImportOverwrite').checked });
    }
    var IMPORT_STATUS = { new: '新加入', update: '有更新', unchanged: '无变化' };
    var FIELD_NAMES = { rule_text: '今日任务', long_note: '备注', goal: '目标', exam_note: '考试日期', weak_points: '薄弱项', interests: '兴趣' };
    function renderPreview(p) {
      var box = $('fuImportResult'), s = p.summary;
      box.textContent = '';
      box.appendChild(h('p', { text: '工作表「' + (p.sheet || '粘贴内容') + '」：学生 ' + s.students + ' 行，能对上 ' + s.matched + ' 人（新加入 ' + s.new + '，有更新 ' + s.update + '）；每日事项/注意事项新增 ' + s.routines_new + ' 条，链接新增 ' + s.links_new + ' 个。' }));
      var problems = p.students.filter(function (r) { return ['unmatched', 'ambiguous', 'duplicate'].indexOf(r.status) !== -1; });
      if (problems.length) {
        box.appendChild(h('p', { className: 'fu-warn', text: '以下 ' + problems.length + ' 行不会导入：' }));
        box.appendChild(h('ul', {}, problems.map(function (r) { return h('li', { text: r.name + ' — ' + r.message }); })));
      }
      if (!p.notes_allowed) box.appendChild(h('p', { className: 'fu-muted', text: '工作表日期较早，当天特殊备注不会导入。' }));
      var ready = p.students.filter(function (r) { return IMPORT_STATUS[r.status]; });
      state.importPick = new Set(ready.map(function (r) { return r.student_id; }).filter(function (id) { return !state.importPickPrev || state.importPickPrev.has(id); }));
      if (!ready.length) return;
      var head = h('p', { className: 'fu-pick-head' }, [h('strong', { text: '勾选要导入的学生' }), '（试用建议先选 5–8 人）',
        h('button', { type: 'button', className: 'tp-text-button', text: '全选', onclick: function () { pickAll(true); } }),
        h('button', { type: 'button', className: 'tp-text-button', text: '全不选', onclick: function () { pickAll(false); } })]);
      var boxes = ready.map(function (r) {
        var input = h('input', { type: 'checkbox' });
        input.checked = state.importPick.has(r.student_id);
        input.addEventListener('change', function () { if (input.checked) state.importPick.add(r.student_id); else state.importPick.delete(r.student_id); });
        var changes = (r.changes || []).map(function (k) { return FIELD_NAMES[k] || k; }).join('、');
        return { input: input, node: h('li', {}, [h('label', { className: 'fu-check' }, [input, r.name]), h('small', { className: 'fu-muted', text: IMPORT_STATUS[r.status] + (changes ? '：' + changes : '') + (r.note_import ? ' · 含当天备注' : '') })]) };
      });
      function pickAll(on) { boxes.forEach(function (b) { b.input.checked = on; }); state.importPick = new Set(on ? ready.map(function (r) { return r.student_id; }) : []); }
      box.appendChild(head);
      box.appendChild(h('ul', { className: 'fu-import-list' }, boxes.map(function (b) { return b.node; })));
    }
    async function previewImport() {
      try {
        var data = await request(API + '/import/preview', importBody());
        state.preview = data.preview;
        renderPreview(data.preview);
        $('fuImportCommit').disabled = !data.preview.summary.matched && !data.preview.summary.routines_new && !data.preview.summary.links_new;
      } catch (error) { $('fuImportResult').textContent = error.message; $('fuImportCommit').disabled = true; }
    }
    function importNotice(text) {
      var box = $('fuImportResult'), old = box.querySelector('.fu-import-notice');
      if (old) old.remove();
      box.insertBefore(h('p', { className: 'fu-warn fu-import-notice', text: text }), box.firstChild);
    }
    async function commitImport() {
      if (!state.preview) return;
      try {
        var data = await request(API + '/import/commit', Object.assign(importBody(), { preview_hash: state.preview.preview_hash, only: Array.from(state.importPick || []) }));
        $('fuImport').close();
        notify('已导入：学生 ' + data.applied.students + ' 人，当天备注 ' + data.applied.notes + ' 条，事项 ' + data.applied.routines + ' 条，链接 ' + data.applied.links + ' 个。');
        state.preview = null;
        state.importPickPrev = null;
        await load(true);
      } catch (error) {
        if (error.code === 'preview_changed') {
          // Someone edited after this preview: refresh it (keeping ticks) instead of overwriting.
          state.importPickPrev = state.importPick;
          await previewImport();
          state.importPickPrev = null;
          importNotice('预览后有人改过系统里的内容，已重新预览，请再核对一次后确认。');
        } else {
          importNotice(error.message);
        }
      }
    }

    // ---- wiring ----
    function go(iso) {
      if (assign && !assign.leave()) { $('fuDate').value = state.date; return; }
      state.date = iso; state.editing = false; load();
    }
    $('fuDate').addEventListener('change', function () { go($('fuDate').value); });
    $('fuPrev').addEventListener('click', function () { go(addDays(state.date, -1)); });
    $('fuNext').addEventListener('click', function () { go(addDays(state.date, 1)); });
    $('fuToday').addEventListener('click', function () { go(state.data ? state.data.today : ''); });
    $('fuSearch').addEventListener('input', render);
    $('fuAttention').addEventListener('change', render);
    $('fuAddStudent').addEventListener('click', openAddStudent);
    $('fuRoutineAdd').addEventListener('click', function () { openRoutine(null, 'task'); });
    $('fuImportOpen').addEventListener('click', function () {
      // Reset the picker so choosing the same exported file again still triggers a preview.
      $('fuImportFile').value = '';
      state.importPayload = null;
      state.preview = null;
      state.importPickPrev = null;
      $('fuImportResult').textContent = '';
      $('fuImportCommit').disabled = true;
      $('fuImport').showModal();
    });
    $('fuImportPreview').addEventListener('click', previewImport);
    $('fuImportCommit').addEventListener('click', commitImport);
    $('fuImportText').addEventListener('input', function () { state.importPayload = null; $('fuImportFile').value = ''; $('fuImportCommit').disabled = true; });
    $('fuImportOverwrite').addEventListener('change', function () { $('fuImportCommit').disabled = true; });
    $('fuImportFile').addEventListener('change', function (event) {
      var file = event.target.files && event.target.files[0];
      if (!file) return;
      var reader = new win.FileReader();
      reader.onload = function () { state.importPayload = { file_b64: String(reader.result).split(',')[1] || '' }; $('fuImportCommit').disabled = true; previewImport(); };
      reader.readAsDataURL(file);
    });
    if (win.FollowupAssign) {
      assign = win.FollowupAssign.create({ h: h, $: $, win: win, request: request, notify: notify, drawer: drawer, render: render,
        data: function () { return state.data; }, reload: function () { return load(true); } });
    }
    win.setInterval(function () {
      // Assign mode keeps its ticks on screen; refreshing happens after publishing.
      if (assign && assign.isOn()) return;
      if (!state.editing && doc.visibilityState === 'visible' && !$('fuDrawer').open && !$('fuImport').open) load(true);
    }, POLL_MS);
    load();
  }

  return {
    clock: clock, who: who, statusTone: statusTone, needsAttention: needsAttention, notReminded: notReminded, statusView: statusView, matches: matches,
    visibleRows: visibleRows, weekText: weekText, examBadge: examBadge, addDays: addDays,
    createRequest: createRequest, mount: mount,
  };
});
