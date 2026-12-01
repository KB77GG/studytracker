(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TaskBatchGenerator = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'];

  function newItem(boot, kind) {
    kind = kind || 'reading_passage';
    var units = (boot.units || {})[kind] || [];
    return { kind: kind, unit: units.length ? units[0].id : '', count: kind === 'dictation' ? 30 : 1,
      minutes: 20, mode: '', note: '', start_id: '', start_label: '' };
  }

  function payload(state) {
    return {
      student_ids: Array.from(state.selected),
      start_date: state.start, end_date: state.end || state.start,
      weekdays: state.weekdays.slice().sort(),
      items: state.items.map(function (item) {
        return { kind: item.kind, unit: item.unit, count: Number(item.count), minutes: Number(item.minutes),
          mode: item.mode, note: item.note, start_id: item.start_id || null };
      }),
    };
  }

  function validate(state) {
    if (!state.selected.size) return '请先勾选学生。';
    if (!state.start) return '请选择开始日期。';
    if (!state.weekdays.length) return '请至少选一个星期。';
    if (!state.items.length) return '请至少加一项练习。';
    return '';
  }

  function warningText(warnings) {
    var grouped = {};
    (warnings || []).forEach(function (row) {
      var key = row.item + '：' + row.message;
      (grouped[key] = grouped[key] || []).push(row.student_name);
    });
    return Object.keys(grouped).map(function (key) { return grouped[key].join('、') + ' — ' + key; });
  }

  function mount(doc, win, ctx) {
    var W = ctx.widgets, boot = ctx.boot, el = function (t, a, c) { return W.el(doc, t, a, c); };
    var $ = function (id) { return doc.getElementById(id); };
    var state = { selected: new Set(), weekdays: [0, 1, 2, 3, 4, 5, 6], items: [newItem(boot)],
      start: W.addDays(boot.today, 1), end: W.addDays(boot.today, 1), busy: false };
    var mineCount = boot.students.filter(function (s) { return s.mine; }).length;

    $('genStart').value = state.start;
    $('genEnd').value = state.end;
    $('genStart').min = $('genEnd').min = boot.today;
    $('genOnlyMine').disabled = !mineCount;
    $('genOnlyMine').checked = mineCount > 0;
    if (!mineCount) $('genOnlyMine').parentNode.title = '系统里还没有登记您负责的学生';

    function visibleStudents() { return W.filterStudents(boot.students, $('genStudentSearch').value, $('genOnlyMine').checked); }
    function renderStudents() {
      var list = $('genStudentList'), shown = visibleStudents();
      list.textContent = '';
      if (!shown.length) list.appendChild(el('p', { className: 'tp-help', text: '没有符合条件的学生' }));
      shown.forEach(function (student) {
        var box = el('input', { type: 'checkbox', value: String(student.id) });
        box.checked = state.selected.has(student.id);
        box.addEventListener('change', function () {
          if (box.checked) state.selected.add(student.id); else state.selected.delete(student.id);
          sync();
        });
        list.appendChild(el('label', { className: 'tb-gen-student' + (student.mine ? ' is-mine' : '') }, [box, student.name]));
      });
      sync();
    }
    function renderWeekdays() {
      var box = $('genWeekdays');
      box.textContent = '';
      WEEKDAYS.forEach(function (label, index) {
        var input = el('input', { type: 'checkbox' });
        input.checked = state.weekdays.indexOf(index) !== -1;
        input.addEventListener('change', function () {
          state.weekdays = state.weekdays.filter(function (day) { return day !== index; });
          if (input.checked) state.weekdays.push(index);
          sync();
        });
        box.appendChild(el('label', { className: 'tb-weekday' }, [input, '周' + label]));
      });
    }
    function itemRow(item, index) {
      var kind = el('select', { 'aria-label': '练习类型' }), unit = el('select', { 'aria-label': '范围' });
      var mode = el('select', { 'aria-label': '方式' });
      var count = el('input', { type: 'number', min: '1', max: item.kind === 'dictation' ? '300' : '5', value: String(item.count), 'aria-label': '每天数量' });
      var minutes = el('input', { type: 'number', min: '1', max: '180', value: String(item.minutes), 'aria-label': '分钟' });
      var note = el('input', { type: 'text', maxlength: '200', placeholder: '给学生的说明（选填）', value: item.note });
      var start = el('input', { type: 'text', className: 'tb-input', placeholder: item.kind === 'dictation' ? '起始词书（选填）' : '起点（选填）', value: item.start_label });
      W.options(doc, kind, boot.kinds, item.kind);
      W.options(doc, unit, boot.units[item.kind] || [], item.unit);
      var modes = (boot.modes[item.kind] || []).map(function (m) { return { id: m, label: m }; });
      W.options(doc, mode, [{ id: '', label: '方式：默认' }].concat(modes), item.mode);
      if (!modes.length) mode = el('span', { className: 'tb-muted tb-gen-nomode', text: '—' });
      kind.addEventListener('change', function () { state.items[index] = newItem(boot, kind.value); renderItems(); });
      unit.addEventListener('change', function () { item.unit = unit.value; });
      count.addEventListener('change', function () { item.count = count.value; });
      minutes.addEventListener('change', function () { item.minutes = minutes.value; });
      mode.addEventListener('change', function () { item.mode = mode.value; });
      note.addEventListener('change', function () { item.note = note.value; });
      W.createCombo(doc, win, {
        input: start,
        fetch: function (query) { return ctx.search(item.kind, query, null); },
        label: function (row) { return row.label; },
        onType: function () { item.start_id = ''; item.start_label = ''; },
        onPick: function (row) { item.start_id = row.id; item.start_label = row.label; start.value = row.label; },
      });
      var remove = el('button', { type: 'button', className: 'tp-text-button', text: '删除' });
      remove.addEventListener('click', function () { state.items.splice(index, 1); renderItems(); });
      return el('div', { className: 'tb-gen-item' }, [
        kind, unit,
        el('label', { className: 'tb-gen-count' }, ['每天', count, (boot.count_units || {})[item.kind] || '']),
        start, el('label', { className: 'tb-gen-count' }, [minutes, '分钟']), mode, note, remove,
      ]);
    }
    function renderItems() {
      var box = $('genItems');
      box.textContent = '';
      state.items.forEach(function (item, index) { box.appendChild(itemRow(item, index)); });
      $('genAddItem').disabled = state.items.length >= 6;
      sync();
    }
    function sync() {
      $('genStudentCount').textContent = '已选 ' + state.selected.size + ' 人';
      $('genRun').disabled = state.busy || Boolean(validate(state));
    }
    async function run() {
      var problem = validate(state);
      if (problem) { ctx.notify(problem, true); return; }
      state.busy = true;
      sync();
      $('genRun').textContent = '正在生成…';
      try {
        var body = payload(state);
        body.taken = ctx.takenRows();
        var data = await ctx.request('/api/task-batch/generate', body);
        var warnings = warningText(data.warnings);
        var box = $('genWarnings');
        box.hidden = !warnings.length;
        box.textContent = '';
        if (warnings.length) {
          box.appendChild(el('strong', { text: '以下没有生成内容：' }));
          box.appendChild(el('ul', {}, warnings.map(function (text) { return el('li', { text: text }); })));
        }
        ctx.onRows(data.rows);
        ctx.notify(data.rows.length ? '已生成 ' + data.rows.length + ' 行，请在下方表格核对。' : '没有生成任何行。', !data.rows.length);
      } catch (error) {
        ctx.notify(error.message, true);
      } finally {
        state.busy = false;
        $('genRun').textContent = '生成到表格';
        sync();
      }
    }

    $('genStudentSearch').addEventListener('input', renderStudents);
    $('genOnlyMine').addEventListener('change', renderStudents);
    $('genSelectAll').addEventListener('click', function () { visibleStudents().forEach(function (s) { state.selected.add(s.id); }); renderStudents(); });
    $('genClearStudents').addEventListener('click', function () { state.selected.clear(); renderStudents(); });
    $('genStart').addEventListener('change', function () {
      state.start = $('genStart').value;
      if (!state.end || state.end < state.start) { state.end = state.start; $('genEnd').value = state.end; }
      sync();
    });
    $('genEnd').addEventListener('change', function () { state.end = $('genEnd').value; sync(); });
    $('genAddItem').addEventListener('click', function () { state.items.push(newItem(boot, 'dictation')); renderItems(); });
    $('genRun').addEventListener('click', run);
    renderWeekdays();
    renderStudents();
    renderItems();
    return { state: state };
  }

  return { newItem: newItem, payload: payload, validate: validate, warningText: warningText, mount: mount };
});
