// Standalone Reading Study in the existing direct-assignment drawer.
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else {
    root.ReadingStudyAssignment = api;
    api.mount(root, root.document);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var REPEAT_REASON = '老师确认重新练习已完成的阅读精读';

  function studentId(students, name) {
    var matches = students.filter(function (row) { return row.name === String(name || '').trim(); });
    if (matches.length !== 1) throw new Error(matches.length ? '存在同名学生，请先在学生管理中区分姓名' : '请先选择已有且有效的学生档案');
    return matches[0].id;
  }
  function makeRow(input, students, id) {
    var minutes = input.minutes === '' || input.minutes == null ? 30 : Number(input.minutes);
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 180) throw new Error('预计用时须为1至180分钟');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(input.date || '')) throw new Error('请选择任务日期');
    if (!input.passageId) throw new Error('请先选择一篇精读文章');
    var form = { source: 'reading_study', passage_id: input.passageId };
    if (input.repeat) { form.confirm_repeat = true; form.force_reason = REPEAT_REASON; }
    return { id: id, action: 'new', student_id: studentId(students, input.studentName), date: input.date,
      minutes: minutes, note: String(input.note || ''), form: form };
  }
  function create(options) {
    var state = { busy: false, loading: false, items: [], total: 0, offset: 0, limit: 30, message: '', error: false, canRepeat: false };
    var context = null, bootstrap = null, revision = 0, drafts = new Map();
    var changed = function () { if (options.onState) options.onState(state); };
    function init() {
      if (!bootstrap) bootstrap = options.request('/api/task-daily/bootstrap').then(function (data) {
        context = data;
        return data;
      }).catch(function (error) { bootstrap = null; throw error; });
      return bootstrap;
    }
    function savedId(row) {
      var key = 'reading-study-assignment:' + context.actor_id + ':' + JSON.stringify(row);
      var value = drafts.get(key);
      if (!value && options.storage) {
        try { value = options.storage.getItem(key); } catch (_error) { /* Private mode. */ }
      }
      if (!/^[A-Za-z0-9_-]{12,80}$/.test(String(value || ''))) {
        value = options.newId();
        if (options.storage) { try { options.storage.setItem(key, value); } catch (_error) { /* Private mode. */ } }
      }
      drafts.set(key, value);
      return value;
    }
    function invalidateCatalog() {
      ++revision;
      state.items = []; state.total = 0; state.offset = 0;
      state.loading = true; state.message = '正在读取精读文章…'; state.error = false;
      changed();
    }
    async function load(query, offset) {
      var current = ++revision;
      state.loading = true; state.message = '正在读取精读文章…'; state.error = false; changed();
      try {
        var data = await options.request('/api/reading-study/assignment/catalog?' + new URLSearchParams({ query: query || '', offset: offset || 0, limit: state.limit }));
        if (current !== revision) return;
        state.items = data.items || []; state.total = data.total; state.offset = data.offset || 0;
        state.message = state.total ? '' : '没有找到已准备好的精读文章，请换个关键词';
      } catch (error) {
        if (current !== revision) return;
        state.items = []; state.total = 0; state.message = '文章读取失败：' + error.message; state.error = true;
      } finally {
        if (current === revision) { state.loading = false; changed(); }
      }
    }
    async function publish(input) {
      if (state.busy || state.loading) return;
      state.busy = true; state.message = '正在核对并布置精读任务…'; state.error = false; changed();
      try {
        await init();
        var row = makeRow(input, context.students || [], '');
        row.id = savedId(row);
        var checked = await options.request('/api/task-daily/preview', { rows: [row] }, context.csrf_token);
        var result = (checked.rows || []).find(function (item) { return item.id === row.id; });
        state.canRepeat = Boolean(input.repeat || (result && result.can_repeat));
        if (!result) throw new Error('服务器未返回这项任务的核对结果');
        if (result.status === 'done') {
          if (!result.task_id) throw new Error('已处理结果缺少任务编号，请在任务列表核对');
          state.message = '这项任务已经布置，无需重复添加';
          if (options.onSuccess) options.onSuccess(result);
          return result;
        }
        if (result.status !== 'ok' || !result.fingerprint) throw new Error(result.message || '这项任务暂不能布置');
        var fingerprints = {}; fingerprints[row.id] = result.fingerprint;
        var published = await options.request('/api/task-daily/commit', { rows: [row], fingerprints: fingerprints }, context.csrf_token);
        result = (published.results || []).find(function (item) { return item.id === row.id; });
        state.canRepeat = Boolean(input.repeat || (result && result.can_repeat));
        if (!result || !['published', 'done'].includes(result.status) || !result.task_id) throw new Error((result && result.message) || '未确认布置结果，请重试核对，不会重复创建');
        state.message = '精读任务已布置';
        if (options.onSuccess) options.onSuccess(result);
        return result;
      } catch (error) {
        state.message = error.message; state.error = true;
      } finally { state.busy = false; changed(); }
    }
    return { state: state, init: init, invalidateCatalog: invalidateCatalog, load: load, publish: publish };
  }

  function mount(win, doc) {
    var $ = function (id) { return doc.getElementById(id); };
    var panel = $('readingStudyAssignment'), form = $('taskForm');
    if (!panel || !form) return;
    var search = $('readingStudyAssignmentSearch'), select = $('readingStudyAssignmentPassage');
    var mode = $('readingAssignmentMode'), practice = $('readingPracticeAssignment');
    var modeButtons = Array.from(doc.querySelectorAll('[data-reading-mode]'));
    var repeat = $('readingStudyAssignmentRepeatCheck'), previous = $('readingStudyAssignmentPrevious'), next = $('readingStudyAssignmentNext');
    var selected = null, renderedItems = null, timer = null, activated = false, lockedSubmit = false, storage = null;
    try { storage = win.sessionStorage; } catch (_error) { /* Storage may be unavailable. */ }
    function active() { return doc.querySelector('input[name="task_source"]:checked')?.value === 'reading' && mode.value === 'study'; }
    function syncSubmit(state) {
      var disabled = state.busy || (active() && state.loading);
      if (active() || lockedSubmit) form.querySelectorAll('button[type="submit"]').forEach(function (button) { button.disabled = disabled; });
      lockedSubmit = disabled;
      modeButtons.forEach(function (button) { button.disabled = state.busy; });
    }
    function selection() {
      $('readingStudyAssignmentSelection').textContent = selected ? selected.label : '';
    }
    var ui = create({
      storage: storage,
      newId: function () { return 'rs_' + (win.crypto?.randomUUID?.() || (Date.now().toString(36) + Math.random().toString(36).slice(2))).replace(/[^A-Za-z0-9_-]/g, '_'); },
      request: async function (url, body, csrf) {
        var response = await win.fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(body) } : { credentials: 'same-origin' });
        var data = await response.json().catch(function () { return {}; });
        if (!response.ok || !data.ok) throw new Error(data.message || data.error || '请求失败，请稍后重试');
        return data;
      },
      onState: function (state) {
        $('readingStudyAssignmentStatus').textContent = state.message;
        $('readingStudyAssignmentStatus').classList.toggle('is-error', state.error);
        $('readingStudyAssignmentRepeat').hidden = !state.canRepeat;
        if (renderedItems !== state.items) {
          renderedItems = state.items;
          select.replaceChildren();
          var placeholder = doc.createElement('option'); placeholder.value = ''; placeholder.textContent = '请选择一篇文章'; select.appendChild(placeholder);
          state.items.forEach(function (item) {
            var option = doc.createElement('option'); option.value = item.id; option.textContent = item.label; select.appendChild(option);
          });
          var current = selected && state.items.find(function (item) { return String(item.id) === String(selected.id); });
          if (selected && !current) { selected = null; resetRepeat(); }
          selected = current || null;
          select.value = selected ? selected.id : '';
          selection();
        }
        select.disabled = state.busy || state.loading || !state.items.length;
        search.disabled = state.busy;
        previous.disabled = state.busy || state.loading || state.offset === 0;
        next.disabled = state.busy || state.loading || state.offset + state.items.length >= state.total;
        $('readingStudyAssignmentCount').textContent = state.total ? '共' + state.total + '篇 · 第' + (state.offset + 1) + '–' + (state.offset + state.items.length) + '篇' : '';
        syncSubmit(state);
      },
      onSuccess: function (result) { win.location.assign('/tasks?task_id=' + encodeURIComponent(result.task_id)); },
    });
    function resetRepeat() {
      repeat.checked = false; ui.state.canRepeat = false; $('readingStudyAssignmentRepeat').hidden = true; selection();
    }
    $('taskStudent').addEventListener('input', resetRepeat);
    $('taskStudent').addEventListener('change', resetRepeat);
    select.addEventListener('change', function () {
      selected = ui.state.items.find(function (item) { return String(item.id) === select.value; }) || null;
      resetRepeat();
      if (!$('taskPlanned').value && selected) $('taskPlanned').value = selected.planned_minutes || 30;
    });
    search.addEventListener('input', function () {
      win.clearTimeout(timer);
      selected = null; select.value = ''; resetRepeat();
      ui.invalidateCatalog();
      timer = win.setTimeout(function () { ui.load(search.value, 0); }, 200);
    });
    previous.addEventListener('click', function () { ui.load(search.value, Math.max(0, ui.state.offset - ui.state.limit)); });
    next.addEventListener('click', function () { ui.load(search.value, ui.state.offset + ui.state.limit); });
    function activate(source) {
      var study = source === 'reading' && mode.value === 'study';
      panel.hidden = !study;
      practice.hidden = mode.value === 'study';
      if (study) $('readingPassageRow').style.display = 'none';
      modeButtons.forEach(function (button) {
        var chosen = button.dataset.readingMode === mode.value;
        button.classList.toggle('is-active', chosen); button.setAttribute('aria-pressed', String(chosen));
      });
      syncSubmit(ui.state);
      if (study && !activated) { activated = true; ui.load('', 0); }
    }
    function setMode(value) {
      if (ui.state.busy) return;
      mode.value = value === 'study' ? 'study' : 'practice';
      var source = doc.querySelector('input[name="task_source"]:checked')?.value;
      if (source === 'reading' && mode.value === 'practice') win.handleReadingExerciseChange?.();
      activate(source);
      win.__clearLegacyHistory?.();
      if (!active()) win.__scheduleLegacyHistory?.();
    }
    modeButtons.forEach(function (button) { button.addEventListener('click', function () { setMode(button.dataset.readingMode); }); });
    win.readingStudyAssignment = {
      activate: activate,
      setMode: setMode,
      isActive: active,
      preset: async function (passageId) {
        setMode('study');
        selected = null; resetRepeat();
        if (!passageId) throw new Error('旧精读任务缺少文章编号');
        win.clearTimeout(timer);
        search.value = String(passageId);
        await ui.load(search.value, 0);
        if (ui.state.error) throw new Error(ui.state.message);
        selected = ui.state.items.find(function (item) { return String(item.id) === String(passageId); }) || null;
        select.value = selected ? selected.id : '';
        selection();
        if (!selected) throw new Error('原精读文章当前不可布置，请从每日跟进核对补做任务');
      },
      publish: function () {
        if (!active()) return;
        var current = ui.state.items.find(function (item) { return String(item.id) === select.value; }) || null;
        if ((selected && selected.id) !== (current && current.id)) { selected = current; resetRepeat(); }
        return ui.publish({ studentName: $('taskStudent').value, date: $('taskDate').value, passageId: current && current.id, minutes: $('taskPlanned').value, note: $('taskNote').value, repeat: repeat.checked && ui.state.canRepeat });
      },
    };
    activate(doc.querySelector('input[name="task_source"]:checked')?.value);
  }
  return { create: create, mount: mount, makeRow: makeRow, studentId: studentId };
});
