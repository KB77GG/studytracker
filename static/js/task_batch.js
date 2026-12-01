(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else {
    root.TaskBatchClient = api;
    if (root.document) root.document.addEventListener('DOMContentLoaded', function () { api.mount(root.document, root); });
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var API = '/api/task-batch';
  var STATUS_LABELS = { ok: '可布置', choose: '需选择', error: '有问题', done: '本批已布置', pending: '检查中' };
  var ISO = /^\d{4}-\d{2}-\d{2}$/;
  var FIELDS = ['student_id', 'student', 'date', 'kind', 'content_id', 'content', 'word_start', 'word_end', 'minutes', 'mode', 'note', 'basis'];

  function statusLabel(status) { return STATUS_LABELS[status] || status; }

  function newRow(uid, fields) {
    var row = { uid: uid, status: 'pending', messages: [], candidates: [], rev: 0 };
    FIELDS.forEach(function (key) { row[key] = fields && fields[key] != null ? fields[key] : (key === 'minutes' ? '20' : ''); });
    ['student_id', 'content_id', 'word_start', 'word_end'].forEach(function (key) { if (row[key] === '') row[key] = null; });
    return row;
  }

  function rowPayload(row) {
    return {
      row_no: row.uid, student_id: row.student_id || null, student: row.student || '', date: row.date || '',
      kind: row.kind || '', content_id: row.content_id || null, content: row.content || '',
      word_start: row.word_start || null, word_end: row.word_end || null,
      minutes: row.minutes == null ? '' : String(row.minutes), note: row.note || '', mode: row.mode || '',
    };
  }

  // Take the server's resolution of names/keywords so cells show what was matched.
  function adopt(row, server) {
    row.status = server.status;
    row.messages = server.messages || [];
    row.candidates = server.candidates || [];
    if (server.student_id) { row.student_id = server.student_id; row.student = server.student_name; }
    if (server.date) row.date = server.date;
    if (server.kind) row.kind = server.kind;
    if (server.content_id) {
      row.content_id = server.content_id;
      row.content = server.title;
      if (server.kind === 'dictation') { row.word_start = server.word_start; row.word_end = server.word_end; }
    }
    return row;
  }

  function takenRows(rows) {
    return rows.filter(function (row) { return row.student_id && row.content_id; }).map(function (row) {
      return { student_id: row.student_id, kind: row.kind, content_id: row.content_id,
        word_start: row.word_start || null, word_end: row.word_end || null };
    });
  }

  function commitHint(summary) {
    if (!summary) return '表格为空。';
    var skipped = summary.error + summary.choose;
    var parts = [];
    if (summary.ok) {
      var range = summary.first_date === summary.last_date ? summary.first_date : summary.first_date + ' 至 ' + summary.last_date;
      parts.push('将布置 ' + summary.ok + ' 条任务（' + summary.students + ' 名学生，' + range + '）。');
    } else parts.push('没有可以布置的行。');
    if (skipped) parts.push(skipped + ' 行有问题或待选择，不会布置。');
    if (summary.done) parts.push(summary.done + ' 行已经布置过，不会重复。');
    return parts.join('');
  }

  function confirmText(summary) {
    return '确认布置 ' + summary.ok + ' 条任务给 ' + summary.students + ' 名学生？\n确认后立即写入学生任务列表，以后日期的任务到当天才能开始。';
  }

  function mount(doc, win) {
    var W = win.TaskBatchWidgets, G = win.TaskBatchGenerator;
    var $ = function (id) { return doc.getElementById(id); };
    var el = function (tag, attrs, children) { return W.el(doc, tag, attrs, children); };
    var state = { boot: null, csrf: '', rows: [], nextUid: 1, version: 0, checkedVersion: -1, preview: null,
      checking: false, again: false, timer: null, committing: false, selected: new Set() };
    var views = new Map();
    var request = W.createRequest(win.fetch.bind(win), function () { return state.csrf; });
    var kindIds = {};

    function notify(message, isError) {
      var box = $('batchMessage');
      box.hidden = !message;
      box.textContent = message || '';
      box.classList.toggle('is-error', Boolean(isError));
    }
    function tomorrow() { return W.addDays(state.boot.today, 1); }
    function search(kind, query, studentId) {
      if (!kindIds[kind]) return Promise.resolve([]);
      var qs = 'kind=' + encodeURIComponent(kind) + '&q=' + encodeURIComponent(query || '') + (studentId ? '&student_id=' + studentId : '');
      return request(API + '/search?' + qs).then(function (data) { return data.items; });
    }
    function byUid(uid) { return state.rows.find(function (row) { return row.uid === uid; }); }

    // ---- editing ----
    function edited(row) {
      row.rev++;
      state.version++;
      row.status = 'pending';
      row.messages = [];
      updateStatus(row);
      scheduleCheck(700);
      syncSummary();
    }
    function addRows(list) {
      list.forEach(function (fields) { state.rows.push(newRow(state.nextUid++, fields)); });
      state.version++;
      render();
      scheduleCheck(0);
    }

    // ---- cells ----
    function input(attrs, value, onInput) {
      var node = el('input', Object.assign({ className: 'tb-cell-input' }, attrs));
      node.value = value == null ? '' : value;
      node.addEventListener('input', function () { onInput(node.value); });
      return node;
    }
    function studentCell(row, view) {
      var node = input({ type: 'text', placeholder: '姓名/拼音', 'aria-label': '学生' }, row.student, function (value) {
        row.student = value; row.student_id = null; edited(row);
      });
      view.combos.push(W.createCombo(doc, win, {
        input: node,
        fetch: function (query) { return W.filterStudents(state.boot.students, query, false).slice(0, 30); },
        label: function (s) { return s.name; },
        onPick: function (s) { row.student_id = s.id; row.student = s.name; node.value = s.name; edited(row); },
      }));
      view.student = node;
      return el('td', { className: 'tb-cell-student' }, [node]);
    }
    function dateCell(row, view) {
      var node = el('input', { type: 'date', className: 'tb-cell-input', 'aria-label': '日期', min: state.boot.today });
      node.value = ISO.test(row.date) ? row.date : '';
      if (row.date && !ISO.test(row.date)) node.title = '表格写的：' + row.date;
      node.addEventListener('change', function () { row.date = node.value; edited(row); });
      view.date = node;
      return el('td', {}, [node]);
    }
    function kindCell(row, view) {
      var node = el('select', { className: 'tb-cell-input', 'aria-label': '类型' });
      var kinds = [{ id: '', label: '选择类型' }].concat(state.boot.kinds);
      if (row.kind && !kindIds[row.kind]) kinds.push({ id: row.kind, label: row.kind });
      W.options(doc, node, kinds, row.kind);
      node.addEventListener('change', function () {
        row.kind = node.value; row.content_id = null; row.content = ''; row.mode = ''; row.word_start = row.word_end = null;
        fillContent(row, view); fillMode(row, view); edited(row);
      });
      view.kind = node;
      return el('td', {}, [node]);
    }
    function fillContent(row, view) {
      var td = view.content;
      view.combos.splice(1).forEach(function (combo) { combo.destroy(); });
      td.textContent = '';
      view.start = view.end = null;
      view.contentInput = null;
      view.choosing = row.status === 'choose' && row.candidates.length > 0;
      view.contentMode = view.choosing ? 'choose' : (row.content_id && !view.editing ? 'label' : 'input');
      view.contentText = row.content;
      if (view.contentMode === 'choose') {
        var select = el('select', { className: 'tb-cell-input tb-choice', 'aria-label': '选择具体内容' });
        W.options(doc, select, [{ id: '', label: '对应多项，请选择…' }].concat(row.candidates), '');
        select.addEventListener('change', function () {
          var picked = row.candidates.find(function (item) { return item.id === select.value; });
          if (!picked) return;
          row.content_id = picked.id; row.content = picked.label; row.candidates = [];
          row.status = 'pending'; fillContent(row, view); edited(row);
        });
        td.appendChild(select);
      } else if (view.contentMode === 'label') {
        var change = el('button', { type: 'button', className: 'tp-text-button', text: '更换' });
        change.addEventListener('click', function () {
          view.editing = true;
          fillContent(row, view);
          view.contentInput.focus();
          view.contentInput.select();
        });
        td.appendChild(el('div', { className: 'tb-picked' }, [el('span', { text: row.content }), change]));
      } else {
        var node = input({ type: 'text', placeholder: kindIds[row.kind] ? '输入关键词搜索，如 剑18 T2 P1' : '先选类型', 'aria-label': '内容' }, row.content, function (value) {
          row.content = value; row.content_id = null; edited(row);
        });
        node.addEventListener('blur', function () {
          win.setTimeout(function () {
            if (view.editing && row.content_id && !view.content.contains(doc.activeElement)) { view.editing = false; fillContent(row, view); }
          }, 160);
        });
        view.combos.push(W.createCombo(doc, win, {
          input: node,
          fetch: function (query) { return search(row.kind, query, row.student_id); },
          label: function (item) { return item.label; },
          detail: function (item) { return item.used ? '已布置过' : ''; },
          emptyText: kindIds[row.kind] ? '没有找到，换个关键词试试' : '请先选择类型',
          onPick: function (item) {
            row.content_id = item.id; row.content = item.label; view.editing = false;
            if (row.kind === 'dictation') { row.word_start = item.selection.word_start; row.word_end = item.selection.word_end; }
            fillContent(row, view);
            edited(row);
          },
        }));
        view.contentInput = node;
        td.appendChild(node);
      }
      if (row.kind === 'dictation') {
        var range = function (key, label) {
          return input({ type: 'number', min: '1', className: 'tb-cell-input tb-range', 'aria-label': label, placeholder: label }, row[key], function (value) {
            row[key] = value ? Number(value) : null; edited(row);
          });
        };
        view.start = range('word_start', '起始词序');
        view.end = range('word_end', '结束词序');
        td.appendChild(el('div', { className: 'tb-range-row' }, ['第', view.start, '–', view.end, '词']));
      }
      if (row.basis) td.appendChild(el('small', { className: 'tb-basis', text: row.basis }));
    }
    function fillMode(row, view) {
      var td = view.mode;
      td.textContent = '';
      var modes = (state.boot.modes[row.kind] || []).map(function (m) { return { id: m, label: m }; });
      if (row.mode && !modes.some(function (m) { return m.id === row.mode; })) modes.push({ id: row.mode, label: row.mode });
      if (!modes.length) { td.appendChild(el('span', { className: 'tb-muted', text: '—' })); return; }
      var node = el('select', { className: 'tb-cell-input', 'aria-label': '方式' });
      W.options(doc, node, [{ id: '', label: '默认' }].concat(modes), row.mode);
      node.addEventListener('change', function () { row.mode = node.value; edited(row); });
      td.appendChild(node);
    }
    function buildRow(row) {
      var view = { combos: [], content: el('td', { className: 'tb-content' }), mode: el('td', {}), status: el('td', { className: 'tb-cell-status' }) };
      var check = el('input', { type: 'checkbox', 'aria-label': '选中第' + row.uid + '行' });
      check.checked = state.selected.has(row.uid);
      check.addEventListener('change', function () {
        if (check.checked) state.selected.add(row.uid); else state.selected.delete(row.uid);
        syncToolbar();
      });
      var minutes = input({ type: 'number', min: '1', max: '180', className: 'tb-cell-input tb-minutes', 'aria-label': '分钟' }, row.minutes, function (value) { row.minutes = value; edited(row); });
      var note = input({ type: 'text', maxlength: '200', placeholder: '选填', 'aria-label': '备注' }, row.note, function (value) { row.note = value; edited(row); });
      var copy = el('button', { type: 'button', className: 'tp-text-button', text: '复制' });
      copy.addEventListener('click', function () {
        var index = state.rows.indexOf(row);
        var clone = newRow(state.nextUid++, row);
        clone.basis = '';
        state.rows.splice(index + 1, 0, clone);
        state.version++; render(); scheduleCheck(0);
      });
      var remove = el('button', { type: 'button', className: 'tp-text-button tb-danger', text: '删除' });
      remove.addEventListener('click', function () { removeRows([row.uid]); });
      view.tr = el('tr', { className: 'tb-row' }, [
        el('td', {}, [check]), el('td', { className: 'tb-uid', text: String(row.uid) }),
        studentCell(row, view), dateCell(row, view), kindCell(row, view), view.content,
        el('td', {}, [minutes]), view.mode, el('td', {}, [note]), view.status,
        el('td', { className: 'tb-row-actions' }, [copy, remove]),
      ]);
      fillContent(row, view);
      fillMode(row, view);
      views.set(row.uid, view);
      updateStatus(row);
      return view.tr;
    }
    function updateStatus(row) {
      var view = views.get(row.uid);
      if (!view) return;
      view.status.textContent = '';
      view.status.appendChild(el('span', { className: 'tp-status tb-status-' + row.status, text: statusLabel(row.status) }));
      if (row.messages.length && row.status !== 'ok') {
        view.status.appendChild(el('ul', { className: 'tb-messages' }, row.messages.map(function (text) { return el('li', { text: text }); })));
      }
      view.tr.className = 'tb-row tb-row-' + row.status;
      view.tr.hidden = $('gridOnlyProblems').checked && (row.status === 'ok' || row.status === 'done');
    }
    function syncInputs(row) {
      var view = views.get(row.uid), active = doc.activeElement;
      if (!view) return;
      if (view.student !== active) view.student.value = row.student || '';
      if (view.date !== active && ISO.test(row.date)) view.date.value = row.date;
      if (view.kind !== active && kindIds[row.kind] && view.kind.value !== row.kind) {
        W.options(doc, view.kind, [{ id: '', label: '选择类型' }].concat(state.boot.kinds), row.kind);
        fillMode(row, view);
      }
      var wantMode = row.status === 'choose' && row.candidates.length > 0 ? 'choose' : (row.content_id && !view.editing ? 'label' : 'input');
      if (!view.content.contains(active) && (wantMode !== view.contentMode || view.contentText !== row.content ||
          (row.kind === 'dictation') !== Boolean(view.start) ||
          (view.start && (String(view.start.value) !== String(row.word_start || '') || String(view.end.value) !== String(row.word_end || ''))))) fillContent(row, view);
    }
    function render() {
      views.forEach(function (view) { view.combos.forEach(function (combo) { combo.destroy(); }); });
      views.clear();
      var body = $('gridRows');
      body.textContent = '';
      state.rows.forEach(function (row) { body.appendChild(buildRow(row)); });
      $('gridEmpty').hidden = state.rows.length > 0;
      state.selected.forEach(function (uid) { if (!byUid(uid)) state.selected.delete(uid); });
      syncToolbar();
      syncSummary();
    }
    function removeRows(uids) {
      state.rows = state.rows.filter(function (row) { return uids.indexOf(row.uid) === -1; });
      uids.forEach(function (uid) { state.selected.delete(uid); });
      state.version++;
      render();
      scheduleCheck(0);
    }

    // ---- checking & committing ----
    function scheduleCheck(delay) {
      win.clearTimeout(state.timer);
      state.timer = win.setTimeout(check, delay);
    }
    async function check() {
      if (state.checking) { state.again = true; return; }
      if (!state.rows.length) { state.preview = null; state.checkedVersion = state.version; syncSummary(); return; }
      state.checking = true;
      var sentVersion = state.version, revs = {};
      state.rows.forEach(function (row) { revs[row.uid] = row.rev; });
      syncCommit();
      try {
        var data = await request(API + '/preview', { rows: state.rows.map(rowPayload), request_key: state.boot.request_key });
        applyPreview(data.preview, revs);
        state.checkedVersion = sentVersion;
      } catch (error) {
        notify(error.message, true);
      } finally {
        state.checking = false;
        if (state.again || state.version !== state.checkedVersion) { state.again = false; scheduleCheck(300); }
        syncSummary();
      }
    }
    function applyPreview(preview, revs) {
      state.preview = preview;
      preview.rows.forEach(function (server) {
        var row = byUid(server.row_no);
        if (!row || (revs && revs[row.uid] !== row.rev)) return;
        adopt(row, server);
        updateStatus(row);
        syncInputs(row);
      });
    }
    function syncSummary() {
      var summary = state.preview && state.preview.summary;
      var chips = $('gridChips');
      chips.textContent = '';
      if (summary && state.rows.length) {
        ['ok', 'choose', 'error', 'done'].forEach(function (key) {
          if (summary[key]) chips.appendChild(el('span', { className: 'tb-chip tb-chip-' + key, text: statusLabel(key) + ' ' + summary[key] }));
        });
      }
      $('gridCommitHint').textContent = state.rows.length ? (state.checking || state.version !== state.checkedVersion ? '正在检查…' : commitHint(summary)) : '表格为空。';
      $('gridRemoveDone').hidden = !state.rows.some(function (row) { return row.status === 'done'; });
      syncCommit();
    }
    function ready() {
      var summary = state.preview && state.preview.summary;
      return !state.checking && !state.committing && state.rows.length && state.version === state.checkedVersion && summary && summary.ok > 0;
    }
    function syncCommit() {
      var button = $('gridCommit'), summary = state.preview && state.preview.summary;
      button.disabled = !ready();
      button.textContent = ready() ? '布置 ' + summary.ok + ' 条' : '布置';
    }
    function syncToolbar() {
      var any = state.selected.size > 0;
      $('gridDeleteSelected').disabled = !any;
      $('gridBulkDateApply').disabled = !any || !$('gridBulkDate').value;
      $('gridDeleteSelected').textContent = any ? '删除选中（' + state.selected.size + '）' : '删除选中';
    }
    async function commit() {
      if (!ready()) return;
      var summary = state.preview.summary;
      if (!win.confirm(confirmText(summary))) return;
      state.committing = true;
      syncCommit();
      notify('正在布置，请不要关闭页面…');
      try {
        var data = await request(API + '/commit', { rows: state.rows.map(rowPayload), request_key: state.boot.request_key, preview_hash: state.preview.preview_hash });
        var s = data.summary;
        notify('已布置 ' + s.published + ' 条' + (s.failed ? '，' + s.failed + ' 条未布置（见状态列原因）' : '') + (s.done ? '，' + s.done + ' 条之前已布置' : '') + '。可以点「移除已布置的行」继续排下一批。', Boolean(s.failed));
      } catch (error) {
        if (error.code === 'preview_changed' && error.data && error.data.preview) applyPreview(error.data.preview, null);
        notify(error.message, true);
      } finally {
        state.committing = false;
        state.version++;
        syncSummary();
        scheduleCheck(0);
      }
    }

    // ---- toolbar ----
    async function importPaste(text) {
      if (!text.trim()) { notify('请先粘贴表格内容。', true); return; }
      try {
        var data = await request(API + '/parse', { text: text });
        if (!data.rows.length) { notify('没有读到任何表格行。', true); return; }
        addRows(data.rows.map(function (row) { return Object.assign({}, row, { date: row.date || tomorrow() }); }));
        $('gridPasteText').value = '';
        notify('已导入 ' + data.rows.length + ' 行，正在检查。');
      } catch (error) { notify(error.message, true); }
    }
    function bindToolbar() {
      $('gridAddRow').addEventListener('click', function () {
        var last = state.rows[state.rows.length - 1];
        addRows([last ? { student_id: last.student_id, student: last.student, date: last.date, kind: last.kind, minutes: last.minutes } : { date: tomorrow(), kind: 'reading_passage' }]);
      });
      $('gridPasteToggle').addEventListener('click', function () {
        var panel = $('gridPaste');
        panel.hidden = !panel.hidden;
        $('gridPasteToggle').setAttribute('aria-expanded', String(!panel.hidden));
        if (!panel.hidden) $('gridPasteText').focus();
      });
      $('gridPasteImport').addEventListener('click', function () { importPaste($('gridPasteText').value); });
      $('gridPasteFile').addEventListener('change', function (event) {
        var file = event.target.files && event.target.files[0];
        if (!file) return;
        file.arrayBuffer().then(function (buffer) { $('gridPasteText').value = W.decodeFile(buffer); })
          .catch(function () { notify('文件读取失败，请直接复制粘贴表格内容。', true); });
      });
      $('gridDeleteSelected').addEventListener('click', function () { removeRows(Array.from(state.selected)); });
      $('gridBulkDate').addEventListener('change', syncToolbar);
      $('gridBulkDateApply').addEventListener('click', function () {
        var value = $('gridBulkDate').value;
        state.rows.forEach(function (row) { if (state.selected.has(row.uid)) { row.date = value; row.rev++; } });
        state.version++; render(); scheduleCheck(0);
      });
      $('gridRemoveDone').addEventListener('click', function () {
        removeRows(state.rows.filter(function (row) { return row.status === 'done'; }).map(function (row) { return row.uid; }));
      });
      $('gridClear').addEventListener('click', function () {
        if (state.rows.length && !win.confirm('清空表格里的 ' + state.rows.length + ' 行？已布置的任务不受影响。')) return;
        removeRows(state.rows.map(function (row) { return row.uid; }));
      });
      $('gridCheckAll').addEventListener('change', function () {
        var on = $('gridCheckAll').checked;
        state.rows.forEach(function (row) { if (on) state.selected.add(row.uid); else state.selected.delete(row.uid); });
        render();
      });
      $('gridOnlyProblems').addEventListener('change', function () { state.rows.forEach(updateStatus); });
      $('gridCommit').addEventListener('click', commit);
    }

    async function start() {
      try {
        var boot = await request(API + '/bootstrap');
        state.boot = boot;
        state.csrf = boot.csrf_token;
        boot.kinds.forEach(function (kind) { kindIds[kind.id] = true; });
        $('gridBulkDate').min = boot.today;
        bindToolbar();
        G.mount(doc, win, {
          widgets: W, boot: boot, request: request, notify: notify, search: search,
          takenRows: function () { return takenRows(state.rows); },
          onRows: function (rows) { addRows(rows); },
        });
        render();
      } catch (error) {
        notify(error.message, true);
      }
    }
    start();
  }

  return {
    statusLabel: statusLabel, newRow: newRow, rowPayload: rowPayload, adopt: adopt, takenRows: takenRows,
    commitHint: commitHint, confirmText: confirmText, mount: mount,
  };
});
