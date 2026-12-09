// Assign mode for the follow-up board: per student, the previous day's progress (tick a
// not-started task for 补做), next items and picked content, then one "检查并布置" for
// everyone. Publishing goes through the daily desk's checks on the server; this file only
// collects choices. UMD: pure helpers are exported for `node --test`, the browser gets
// window.FollowupAssign.
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.FollowupAssign = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var API = '/api/followup/assign';
  var PLAN_CHUNK = 30;
  // Sent with an explicit 复习 choice; the desk then lets finished history be assigned again
  // (unfinished or pending work still blocks) and writes its repeat audit.
  var REPEAT_REASON = '复习已做完的内容（每日跟进表格）';
  var MAKEUP_REPEAT_REASON = '确认补做曾完成的内容（每日跟进表格）';
  var TONES = { done: 'done', partial: 'partial', open: 'partial', makeup: 'todo', redone: 'none' };
  var KINDS = [
    ['reading_passage', '阅读题库'],
    ['listening_test', '听力（剑桥 / 九分达人，整套或 Section）'],
    ['intensive', '精听（剑桥 / 九分达人）'],
    ['exam_sprint_reading', '7天热榜 · 阅读'],
    ['exam_sprint_listening', '7天热榜 · 听力'],
    ['listening_jijing', '虾滑听力'],
    ['dictation', '词汇（词书 + 词序范围）'],
    ['writing', '写作练习'],
    ['speaking', '口语材料'],
    ['material', '材料库'],
    ['question_type_reading', '阅读题型专项（完整题组）'],
    ['question_type_listening', '听力题型专项（完整题组）'],
    ['custom', '自定义任务（自己写内容）'],
  ];
  var CATEGORIES = [
    '基础-每日记忆计划', '基础-语法单选练习', '基础-翻译句子练习', '基础-口语素材朗读',
    '雅思-听力-精听', '雅思-阅读-精读', '雅思-口语-常见题库问答', '雅思-写作-句型与语法', '雅思-写作-逻辑链',
    '托福-听力-精听', '托福-阅读-精读', '托福-口语-完整演练', '托福-写作-观点论据',
  ];

  function draftId(random) {
    var next = random || Math.random, text = 'fu_';
    while (text.length < 24) text += Math.floor(next() * 36).toString(36);
    return text;
  }
  function canAssign(data) {
    return Boolean(data && data.editable && data.date >= data.today);
  }
  // Catalog row -> the daily desk's form (same shapes as task_daily_resources.prepare_form).
  function formFromCatalog(kind, item, range) {
    var sel = (item && item.selection) || {};
    if (kind === 'speaking' && range) {
      var phraseStart = Number(range.start), phraseEnd = Number(range.end);
      if (!Number.isInteger(phraseStart) || !Number.isInteger(phraseEnd) || phraseStart < item.first_sequence || phraseEnd > item.last_sequence || phraseStart > phraseEnd) throw new Error('句序范围要在 ' + item.first_sequence + '–' + item.last_sequence + ' 之间，且起点不大于终点');
      return Object.assign({}, sel.form, { speaking_phrase_start: phraseStart, speaking_phrase_end: phraseEnd });
    }
    if (sel.form) return Object.assign({}, sel.form);
    if (kind.indexOf('question_type_') === 0) return Object.assign({ source: 'question_type' }, sel);
    if (kind === 'reading_passage') return { source: 'reading', reading_test_id: sel.test_id, reading_passage_number: sel.passage_number };
    if (kind === 'listening_test') return { source: 'listening', listening_resource_type: 'cambridge_test', listening_exercise_id: sel.test_id, listening_section_number: sel.section_number === undefined ? null : sel.section_number };
    if (kind === 'intensive') return { source: 'listening', listening_resource_type: 'intensive', listening_exercise_id: sel.exercise_id, listening_training_mode: sel.training_mode || 'system' };
    if (kind === 'dictation') {
      var start = Number(range && range.start), end = Number(range && range.end);
      var first = Number(item.first_sequence || sel.word_start || 1), last = Number(item.last_sequence || sel.word_end || start);
      if (!Number.isInteger(start) || !Number.isInteger(end) || start < first || end > last || start > end) throw new Error('词序范围要在 ' + first + '–' + last + ' 之间，且起点不大于终点');
      if (end - start + 1 > 1200) throw new Error('一次最多布置1200个词');
      return { source: 'material', material_id: 'dictation-' + sel.book_id, dictation_word_start: start, dictation_word_end: end,
        vocabulary_goal: sel.vocabulary_goal || 'reading', dictation_mode: sel.dictation_mode || 'audio_to_en', dictation_order: sel.dictation_order || 'sequence' };
    }
    throw new Error('暂不支持这类内容');
  }
  // Default word range for a book: continue after the furthest word already assigned.
  function wordRange(item) {
    var first = Number(item.first_sequence || 1), last = Number(item.last_sequence || first);
    var start = Number(item.next_word) || first;
    if (start < first || start > last) start = first;
    return { first: first, last: last, start: start, end: Math.min(start + 29, last) };
  }
  function catalogInfo(data, offset) {
    if (!data.total) {
      if (data.hidden) return '符合条件的 ' + data.hidden + ' 项都已做完，已隐藏；取消勾选「隐藏」可以看到';
      return '没有找到可布置的练习，请换个关键词或类型';
    }
    var text = '共 ' + data.total + ' 项 · 显示第 ' + (offset + 1) + '–' + (offset + data.items.length) + ' 项';
    return data.hidden ? text + '（已隐藏 ' + data.hidden + ' 项做完的）' : text;
  }
  function customForm(category, detail) {
    var text = String(detail || '').trim();
    if (!text) throw new Error('请写任务内容');
    if (text.length > 200) throw new Error('任务内容最多200字');
    if (CATEGORIES.indexOf(category) === -1) throw new Error('请选择类别');
    return { source: 'custom', category: category, detail: text };
  }
  function makeupPick(student, item) {
    return { key: 'm:' + student.student_id + ':' + item.task_id, action: 'makeup', student_id: student.student_id, student_name: student.name,
      source_task_id: item.task_id, minutes: item.minutes || 20, title: '补做 ' + item.date.slice(5) + '「' + item.title + '」' };
  }
  function nextPick(student, item) {
    return { key: 'n:' + student.student_id + ':' + JSON.stringify(item.form), action: 'new', student_id: student.student_id, student_name: student.name,
      form: item.form, minutes: item.minutes || 20, title: item.kind_label + ' · ' + item.title };
  }
  function addedPick(student, form, title, minutes, repeat) {
    var pick = { key: 'a:' + student.student_id + ':' + JSON.stringify(form), action: 'new', student_id: student.student_id, student_name: student.name,
      form: form, minutes: minutes || 20, title: title, added: true };
    return repeat ? markRepeat(pick) : pick;
  }
  function markRepeat(pick) {
    if (!pick.repeat) { pick.repeat = true; if (pick.action === 'new') pick.title += '（复习）'; }
    return pick;
  }
  // Only the server can determine whether the history can be deliberately repeated.
  function repeatable(pick, result) {
    return result.status === 'error' && result.can_repeat === true;
  }
  function resultText(pick, result) {
    if (result.status === 'ok') return '✓ ' + (result.title || pick.title) + (pick.action === 'makeup' ? '（补做，从头开始）' : '') + (pick.action === 'new' && pick.repeat && result.title ? '（复习）' : '');
    if (result.status === 'done') return '· ' + pick.title + '：已经布置过，不会重复';
    if (repeatable(pick, result)) return '✗ ' + pick.title + '：' + (result.message || '这份内容以前做过，请确认是否再次布置');
    return '✗ ' + pick.title + '：' + (result.message || '不能布置');
  }
  // "勾选全部建议": the previous day's not-started tasks (补做) plus every next item.
  function suggestedPicks(students) {
    var out = [];
    (students || []).forEach(function (s) {
      if (s.error) return;
      s.previous.tasks.forEach(function (t) { if (t.can_makeup) out.push(makeupPick(s, t)); });
      s.next.forEach(function (n) { out.push(nextPick(s, n)); });
    });
    return out;
  }
  function summarize(picks) {
    var students = new Set(picks.map(function (p) { return p.student_id; }));
    return { items: picks.length, students: students.size };
  }
  // Draft ids stay stable per pick until it is settled, so a retry is idempotent.
  function toRows(picks, date, ids, random) {
    return picks.map(function (p) {
      if (!ids[p.key]) ids[p.key] = draftId(random);
      var row = { id: ids[p.key], action: p.action, student_id: p.student_id, date: date, minutes: p.minutes };
      if (p.action === 'makeup') {
        row.source_task_id = p.source_task_id;
        if (p.repeat) { row.confirm_repeat = true; row.force_reason = MAKEUP_REPEAT_REASON; }
      }
      else row.form = p.repeat ? Object.assign({}, p.form, { confirm_repeat: true, force_reason: REPEAT_REASON }) : p.form;
      return row;
    });
  }
  // Published or already-done picks leave the list; failed ones stay with their reason.
  function settle(picks, ids, results) {
    var byId = {};
    Object.keys(ids).forEach(function (key) { byId[ids[key]] = key; });
    var out = { published: 0, done: 0, failed: 0, errors: {} };
    (results || []).forEach(function (r) {
      var key = byId[r.id];
      if (!key) return;
      if (r.status === 'published' || r.status === 'done') {
        out[r.status] += 1;
        picks.delete(key);
        delete ids[key];
      } else if (r.status === 'error') {
        out.failed += 1;
        out.errors[key] = r.message || '没布置成功';
      }
    });
    return out;
  }

  function create(ctx) {
    var h = ctx.h, $ = ctx.$, win = ctx.win;
    var state = { on: false, loading: false, date: '', plans: new Map(), picks: new Map(), ids: {}, errors: {}, checked: null, busy: false };
    var bar = $('fuAssignBar'), toggleBtn = $('fuAssignToggle');

    function list() { return Array.from(state.picks.values()); }
    function isOn() { return state.on; }
    function sync(data) {
      var ok = canAssign(data);
      toggleBtn.disabled = !ok && !state.on;
      toggleBtn.title = ok ? '' : '只能给今天或以后（7天内）布置';
      toggleBtn.textContent = state.on ? '退出布置' : '布置任务';
      toggleBtn.classList.toggle('tp-button-primary', !state.on);
      $('fuAssignIntro').hidden = !state.on;
      bar.hidden = !state.on;
      if (state.on) drawBar();
    }
    function drawBar() {
      var s = summarize(list());
      $('fuAssignCount').textContent = s.items ? '已选 ' + s.items + ' 项（' + s.students + ' 名学生）' : '还没有勾选';
      $('fuAssignCheck').disabled = !s.items || state.busy;
      $('fuAssignClear').disabled = !s.items;
    }
    async function loadPlans(studentIds) {
      state.loading = true;
      ctx.render();
      var failure = null;
      for (var i = 0; i < studentIds.length; i += PLAN_CHUNK) {
        try {
          var data = await ctx.request(API + '/plan', { student_ids: studentIds.slice(i, i + PLAN_CHUNK), date: state.date });
          data.students.forEach(function (s) { state.plans.set(s.student_id, s); });
        } catch (error) { failure = error; }
      }
      state.loading = false;
      if (failure) ctx.notify('有学生的布置建议没读出来：' + failure.message, true);
      ctx.render();
    }
    function start() {
      var data = ctx.data();
      if (!canAssign(data)) return;
      state.on = true;
      state.date = data.date;
      state.plans = new Map();
      ctx.notify('');
      loadPlans(data.rows.map(function (r) { return r.student_id; }));
    }
    // Returns false when the assistant wants to stay (unsent ticks).
    function leave() {
      if (!state.on) return true;
      if (state.picks.size && !win.confirm('还有 ' + state.picks.size + ' 项勾选了但没布置，确定退出？')) return false;
      state.on = false;
      state.picks = new Map();
      state.ids = {};
      state.errors = {};
      ctx.render();
      return true;
    }
    function toggle(pick, on) {
      if (on) state.picks.set(pick.key, pick);
      else { state.picks.delete(pick.key); delete state.ids[pick.key]; delete state.errors[pick.key]; }
      drawBar();
    }
    function choice(pick, text, meta, disabled) {
      var box = h('input', { type: 'checkbox', disabled: disabled });
      box.checked = state.picks.has(pick.key);
      box.addEventListener('change', function () { toggle(pick, box.checked); if (pick.added && !box.checked) ctx.render(); });
      var error = state.errors[pick.key];
      return h('li', {}, [h('label', { className: 'fu-check fu-choice' }, [box, h('span', { text: text })]),
        meta ? h('small', { className: 'fu-muted', text: meta }) : null,
        error ? h('small', { className: 'fu-edit-error', text: '没布置：' + error }) : null]);
    }
    function group(title, items, hint) {
      if (!items.length) return null;
      return h('div', { className: 'fu-assign-group' }, [h('strong', { text: title }), hint ? h('small', { className: 'fu-muted', text: hint }) : null, h('ul', {}, items)]);
    }
    function extraRow(row) {
      var cell = h('td', { colspan: '11', className: 'fu-assign-cell' });
      var plan = state.plans.get(row.student_id);
      if (!plan) cell.appendChild(h('p', { className: 'fu-muted', text: state.loading ? '正在读取布置建议…' : '没读到这名学生的布置建议，可点「退出布置」后重试。' }));
      else if (plan.error) cell.appendChild(h('p', { className: 'fu-edit-error', text: plan.error }));
      else cell.appendChild(planNode(plan));
      return h('tr', { className: 'fu-assign-row' }, [cell]);
    }
    function planNode(plan) {
      var wrap = h('div', { className: 'fu-assign' });
      wrap.appendChild(h('p', { className: 'fu-assign-today' }, [h('strong', { text: state.date.slice(5) + ' 已有：' }),
        plan.today.length ? plan.today.map(function (t) { return t.title + '（' + t.label + '）'; }).join('；') : '还没有任务']));
      var prev = plan.previous;
      var anyMakeup = prev.tasks.some(function (t) { return t.can_makeup; });
      var prevItems = prev.tasks.map(function (t) {
        if (t.can_makeup) return choice(makeupPick(plan, t), '补做「' + t.title + '」', t.label);
        return h('li', { className: 'fu-prev-task' }, [h('span', { className: 'fu-dot fu-tone-' + (TONES[t.status] || 'none') }),
          h('span', { text: t.title + ' · ' + t.label })]);
      });
      wrap.appendChild(h('div', { className: 'fu-assign-group' }, [h('strong', { text: '前一天（' + prev.date.slice(5) + '）' }),
        anyMakeup ? h('small', { className: 'fu-muted', text: '没做的可以勾选补做：完整重做一次，原任务那天照样记“未完成”' }) : null,
        prevItems.length ? h('ul', {}, prevItems) : h('p', { className: 'fu-muted', text: '没有任务' })]));
      [group('下一份', plan.next.map(function (n) { return choice(nextPick(plan, n), n.kind_label + ' · ' + n.title, n.basis); })),
        group('自己加的', list().filter(function (p) { return p.added && p.student_id === plan.student_id; }).map(function (p) { return choice(p, p.title, '取消勾选即移除'); })),
      ].forEach(function (g) { if (g) wrap.appendChild(g); });
      if (!anyMakeup && !plan.next.length) {
        wrap.appendChild(h('p', { className: 'fu-muted fu-assign-empty', text: '没有自动建议（这天已经布置过，或最近没有按教材顺序的练习），可以点「＋ 选内容」或「＋ 自定义」布置。' }));
      }
      wrap.appendChild(h('div', { className: 'fu-assign-actions' }, [
        h('button', { type: 'button', className: 'tp-button', text: '＋ 选内容', onclick: function () { openPicker(plan, 'reading_passage'); } }),
        h('button', { type: 'button', className: 'tp-button', text: '＋ 自定义', onclick: function () { openPicker(plan, 'custom'); } }),
      ]));
      return wrap;
    }

    // ---- picker (inside the shared drawer dialog) ----
    function openPicker(plan, kind) {
      var type = h('select', { className: 'fu-input' }, KINDS.map(function (k) { return h('option', { value: k[0], text: k[1] }); }));
      type.value = kind === 'reading_study' ? 'reading_passage' : kind;
      var readingMode = h('select', { className: 'fu-input', 'aria-label': '阅读练习类型' }, [
        h('option', { value: 'reading_passage', text: '阅读做题（单篇 Passage）' }),
        h('option', { value: 'reading_study', text: '精读逐句' }),
      ]);
      readingMode.value = kind === 'reading_study' ? 'reading_study' : 'reading_passage';
      var readingModes = h('label', { className: 'tp-field' }, ['阅读练习类型', readingMode]);
      var body = h('div', { className: 'fu-picker' });
      var timer = null, revision = 0;
      function add(form, title, minutes, repeat) {
        var pick = addedPick(plan, form, title, minutes, repeat);
        state.picks.set(pick.key, pick);
        $('fuDrawer').close();
        ctx.notify('已给 ' + plan.name + ' 加入「' + title + '」，记得最后点底部「检查并布置」。');
        ctx.render();
      }
      function drawCustom() {
        body.textContent = '';
        var category = h('select', { className: 'fu-input' }, CATEGORIES.map(function (c) { return h('option', { value: c, text: c }); }));
        var detail = h('textarea', { className: 'fu-input', rows: '3', placeholder: '如：作文第二段按批改意见重写' });
        var minutes = h('input', { type: 'number', className: 'fu-input', min: '1', max: '180', value: '20' });
        var problem = h('small', { className: 'fu-edit-error' });
        var button = h('button', { type: 'button', className: 'tp-button tp-button-primary', text: '加入' });
        button.addEventListener('click', function () {
          try { add(customForm(category.value, detail.value), detail.value.trim(), Number(minutes.value) || 20); } catch (error) { problem.textContent = error.message; }
        });
        [h('label', { className: 'tp-field' }, ['类别', category]), h('label', { className: 'tp-field' }, ['任务内容', detail]),
          h('label', { className: 'tp-field' }, ['预计分钟', minutes]), problem, button].forEach(function (n) { body.appendChild(n); });
      }
      function drawCatalog() {
        body.textContent = '';
        var current = type.value === 'reading_passage' ? readingMode.value : type.value;
        var search = h('input', { type: 'search', className: 'fu-input', 'aria-label': '搜索练习', placeholder: '输入书名、Test 编号或关键词，如九分达人', autocomplete: 'off' });
        var results = h('ul', { className: 'fu-pick' });
        var info = h('small', { className: 'fu-muted', role: 'status' });
        var hide = h('input', { type: 'checkbox' });
        hide.checked = state.hideDone !== false;
        var hideLabel = h('label', { className: 'fu-check' }, [hide, ' 隐藏这名学生已做完的']);
        hideLabel.hidden = current === 'dictation' || current === 'speaking';
        var note = h('small', { className: 'fu-muted', text: '「做过」= 已完成或已提交（和表格里的“完成”一样），只认系统里的任务和模考，系统外做的看不到。' });
        var previous = h('button', { type: 'button', className: 'tp-button', text: '上一页', disabled: true });
        var next = h('button', { type: 'button', className: 'tp-button', text: '下一页', disabled: true });
        var offset = 0, limit = 30;
        var specialty = current.indexOf('question_type_') === 0;
        var questionType = specialty ? h('select', { className: 'fu-input', 'aria-label': '题型' }, [h('option', { value: 'all', text: '全部题型' })]) : null;
        body.appendChild(search);
        if (questionType) body.appendChild(questionType);
        body.appendChild(h('div', { className: 'fu-pick-head' }, [hideLabel, info]));
        body.appendChild(note);
        body.appendChild(results);
        body.appendChild(h('div', { className: 'fu-days' }, [previous, next]));
        async function run(pageOffset) {
          var requestRevision = ++revision;
          offset = pageOffset;
          previous.disabled = next.disabled = true;
          results.textContent = '';
          info.textContent = '正在搜索…';
          try {
            var params = { student_id: plan.student_id, kind: specialty ? 'question_type' : current, query: search.value.trim(), hide_done: hide.checked, limit: limit, offset: offset };
            if (specialty) { params.subject = current.slice('question_type_'.length); params.standard_type = questionType.value; }
            var data = await ctx.request(API + '/catalog', params);
            if (requestRevision !== revision) return;
            if (questionType && questionType.children.length === 1) {
              (data.types || []).forEach(function (t) { questionType.appendChild(h('option', { value: t.id, text: t.label })); });
            }
            info.textContent = catalogInfo(data, offset);
            data.items.forEach(function (item) { results.appendChild(resultNode(current, item)); });
            previous.disabled = offset === 0;
            next.disabled = offset + data.items.length >= data.total;
          } catch (error) {
            if (requestRevision !== revision) return;
            info.textContent = error.message;
            previous.disabled = offset === 0;
          }
        }
        function resetSearch() {
          ++revision; // Invalidate in-flight responses before the debounce expires.
          win.clearTimeout(timer);
          previous.disabled = next.disabled = true;
          results.textContent = '';
          info.textContent = '正在搜索…';
          timer = win.setTimeout(function () { run(0); }, 250);
        }
        search.addEventListener('input', resetSearch);
        if (questionType) questionType.addEventListener('change', resetSearch);
        hide.addEventListener('change', function () { state.hideDone = hide.checked; resetSearch(); });
        previous.addEventListener('click', function () { run(Math.max(0, offset - limit)); });
        next.addEventListener('click', function () { run(offset + limit); });
        run(0);
        search.focus();
      }
      function markNode(item) {
        if (!item.mark) return null;
        return h('small', { className: 'fu-mark fu-mark-' + (item.mark_tone || 'open'), text: item.mark });
      }
      function resultNode(current, item) {
        var button = h('button', { type: 'button', className: 'tp-button', text: item.done_full ? '仍要加入' : '加入' });
        var mark = markNode(item);
        if (current !== 'dictation' && current !== 'speaking') {
          // 仍要加入 on a finished row is an explicit 复习.
          button.addEventListener('click', function () { add(formFromCatalog(current, item), item.label, item.planned_minutes || 20, item.done_full); });
          return h('li', {}, [h('span', { className: 'fu-pick-label' }, [h('span', { text: item.label }), mark]), button]);
        }
        var speaking = current === 'speaking', unit = speaking ? '句' : '词';
        var range = wordRange(item), first = range.first, last = range.last;
        var from = h('input', { type: 'number', className: 'fu-input fu-range', min: String(first), max: String(last), value: String(speaking ? first : range.start) });
        var to = h('input', { type: 'number', className: 'fu-input fu-range', min: String(first), max: String(last), value: String(speaking ? last : range.end) });
        var problem = h('small', { className: 'fu-edit-error' });
        button.addEventListener('click', function () {
          try {
            var form = formFromCatalog(current, item, { start: Number(from.value), end: Number(to.value) });
            add(form, item.label + ' · 第' + Number(from.value) + '–' + Number(to.value) + unit, item.planned_minutes || 20);
          } catch (error) { problem.textContent = error.message; }
        });
        return h('li', { className: 'fu-pick-words' }, [h('span', { className: 'fu-pick-label' }, [h('span', { text: item.label + '（第' + first + '–' + last + unit + '）' }), mark]),
          h('span', { className: 'fu-days' }, ['第', from, '到', to, unit, button]), problem]);
      }
      function draw() {
        ++revision;
        win.clearTimeout(timer);
        readingModes.hidden = type.value !== 'reading_passage';
        if (type.value === 'custom') drawCustom(); else drawCatalog();
      }
      type.addEventListener('change', draw);
      readingMode.addEventListener('change', draw);
      ctx.drawer('给 ' + plan.name + ' 加内容（' + state.date.slice(5) + '）', [h('label', { className: 'tp-field' }, ['类型', type]), readingModes, body]);
      draw();
    }

    // ---- check and assign ----
    async function check() {
      var picks = list();
      if (!picks.length || state.busy) return;
      state.busy = true;
      drawBar();
      if (state.checked) drawCheck();
      var rows = toRows(picks, state.date, state.ids);
      try {
        var data = await ctx.request(API + '/preview', { rows: rows });
        state.checked = { rows: rows, results: data.rows, picks: picks };
        state.errors = {};
        if (!$('fuAssignDialog').open) $('fuAssignDialog').showModal();
      } catch (error) {
        ctx.notify('检查没完成：' + error.message, true);
      } finally {
        state.busy = false;
        if (state.checked) drawCheck();
        drawBar();
      }
    }
    function drawCheck() {
      var checked = state.checked, body = $('fuAssignDialogBody');
      body.textContent = '';
      var byStudent = new Map();
      checked.results.forEach(function (r, i) {
        var pick = checked.picks[i];
        if (!byStudent.has(pick.student_id)) byStudent.set(pick.student_id, { name: pick.student_name, lines: [] });
        var li = h('li', { className: r.status === 'error' ? 'fu-edit-error' : '', text: resultText(pick, r) });
        if (repeatable(pick, r)) {
          li.appendChild(h('button', { type: 'button', className: 'tp-button fu-repeat', disabled: state.busy,
            text: pick.action === 'makeup' ? '确认补做这份内容' : '这是复习，重新布置',
            onclick: function () { if (state.busy) return; markRepeat(pick); return check(); } }));
        }
        byStudent.get(pick.student_id).lines.push(li);
      });
      var ok = checked.results.filter(function (r) { return r.status === 'ok'; }).length;
      var bad = checked.results.filter(function (r) { return r.status === 'error'; }).length;
      body.appendChild(h('p', { text: '布置日期 ' + state.date + '。可以布置 ' + ok + ' 项' + (bad ? '；' + bad + ' 项不能布置（下面标 ✗ 的会跳过）' : '') + '。确认后任务立即生效，学生在小程序里能看到。' }));
      byStudent.forEach(function (group) { body.appendChild(h('h3', { text: group.name })); body.appendChild(h('ul', { className: 'fu-check-list' }, group.lines)); });
      var confirm = $('fuAssignConfirm');
      confirm.disabled = state.busy || !ok;
      confirm.textContent = state.busy ? '正在检查…' : (ok ? '确认布置 ' + ok + ' 项' : '没有可布置的项');
    }
    async function commit() {
      var checked = state.checked;
      if (!checked || state.busy) return;
      var rows = [], prints = {};
      checked.results.forEach(function (r, i) { if (r.status === 'ok') { rows.push(checked.rows[i]); prints[r.id] = r.fingerprint; } });
      state.busy = true;
      $('fuAssignConfirm').disabled = true;
      $('fuAssignConfirm').textContent = '正在布置…';
      try {
        var data = await ctx.request(API + '/commit', { rows: rows, fingerprints: prints });
        var skipped = checked.results.filter(function (r) { return r.status !== 'ok'; });
        var outcome = settle(state.picks, state.ids, data.results.concat(skipped));
        state.errors = outcome.errors;
        $('fuAssignDialog').close();
        ctx.notify('已布置 ' + outcome.published + ' 项' + (outcome.done ? '，' + outcome.done + ' 项之前已布置' : '') +
          (outcome.failed ? '；' + outcome.failed + ' 项没布置成功，原因写在对应学生下面' : '') + '。', outcome.failed > 0);
        var touched = Array.from(new Set(checked.picks.map(function (p) { return p.student_id; })));
        await ctx.reload();
        await loadPlans(touched);
      } catch (error) {
        $('fuAssignDialog').close();
        ctx.notify('布置没完成：' + error.message + '（已成功的不会重复，勾选还在，可以再点检查并布置）', true);
      } finally {
        state.busy = false;
        state.checked = null;
        drawBar();
      }
    }

    toggleBtn.addEventListener('click', function () { if (state.on) leave(); else start(); });
    $('fuAssignAll').addEventListener('click', function () {
      suggestedPicks(Array.from(state.plans.values())).forEach(function (p) { state.picks.set(p.key, p); });
      ctx.render();
    });
    $('fuAssignClear').addEventListener('click', function () {
      if (!win.confirm('清空全部勾选？')) return;
      state.picks = new Map(); state.ids = {}; state.errors = {};
      ctx.render();
    });
    $('fuAssignCheck').addEventListener('click', check);
    $('fuAssignConfirm').addEventListener('click', commit);
    $('fuAssignBack').addEventListener('click', function () { $('fuAssignDialog').close(); });
    return { isOn: isOn, sync: sync, leave: leave, extraRow: extraRow, busy: function () { return state.busy || $('fuAssignDialog').open; } };
  }

  return {
    draftId: draftId, canAssign: canAssign, formFromCatalog: formFromCatalog, customForm: customForm, wordRange: wordRange, catalogInfo: catalogInfo,
    markRepeat: markRepeat, repeatable: repeatable, resultText: resultText, REPEAT_REASON: REPEAT_REASON, MAKEUP_REPEAT_REASON: MAKEUP_REPEAT_REASON,
    makeupPick: makeupPick, nextPick: nextPick, addedPick: addedPick, suggestedPicks: suggestedPicks,
    summarize: summarize, toRows: toRows, settle: settle, create: create, CATEGORIES: CATEGORIES,
  };
});
