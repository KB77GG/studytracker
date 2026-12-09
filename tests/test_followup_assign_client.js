const test = require('node:test');
const assert = require('node:assert/strict');
const assign = require('../static/js/followup_assign.js');

const student = { student_id: 7, name: '合成学生甲' };

test('assign mode only for today or later editable days', () => {
  assert.equal(assign.canAssign({ editable: true, date: '2026-12-01', today: '2026-12-01' }), true);
  assert.equal(assign.canAssign({ editable: true, date: '2026-12-03', today: '2026-12-01' }), true);
  assert.equal(assign.canAssign({ editable: true, date: '2026-11-30', today: '2026-12-01' }), false);
  assert.equal(assign.canAssign({ editable: false, date: '2026-12-20', today: '2026-12-01' }), false);
  assert.equal(assign.canAssign(null), false);
});

test('draft ids match the desk id pattern', () => {
  const id = assign.draftId();
  assert.match(id, /^[A-Za-z0-9_-]{12,80}$/);
  assert.notEqual(assign.draftId(), id);
});

test('catalog rows become desk forms', () => {
  assert.deepEqual(assign.formFromCatalog('reading_passage', { selection: { test_id: 'ielts18_test2_reading', passage_number: 3 } }),
    { source: 'reading', reading_test_id: 'ielts18_test2_reading', reading_passage_number: 3 });
  assert.deepEqual(assign.formFromCatalog('listening_test', { selection: { test_id: 'c18t1', section_number: null } }),
    { source: 'listening', listening_resource_type: 'cambridge_test', listening_exercise_id: 'c18t1', listening_section_number: null });
  assert.equal(assign.formFromCatalog('listening_test', { selection: { test_id: 'c18t1', section_number: 2 } }).listening_section_number, 2);
  assert.deepEqual(assign.formFromCatalog('intensive', { selection: { exercise_id: 'lec1', training_mode: 'system' } }),
    { source: 'listening', listening_resource_type: 'intensive', listening_exercise_id: 'lec1', listening_training_mode: 'system' });
  const book = { first_sequence: 1, last_sequence: 40, selection: { book_id: 5, word_start: 1, word_end: 40, vocabulary_goal: 'listening', dictation_mode: 'audio_to_en', dictation_order: 'sequence' } };
  assert.deepEqual(assign.formFromCatalog('dictation', book, { start: 11, end: 30 }), {
    source: 'material', material_id: 'dictation-5', dictation_word_start: 11, dictation_word_end: 30,
    vocabulary_goal: 'listening', dictation_mode: 'audio_to_en', dictation_order: 'sequence',
  });
  assert.throws(() => assign.formFromCatalog('dictation', book, { start: 30, end: 11 }), /词序范围/);
  assert.throws(() => assign.formFromCatalog('dictation', book, { start: 1, end: 41 }), /词序范围/);
  assert.throws(() => assign.formFromCatalog('question_type', {}), /暂不支持/);
});

test('catalog selections retain versioned hot-list ids and ninefen listening sections', () => {
  const reading = { source: 'reading', reading_test_id: 'ninefen_reading_001@2', reading_passage_number: 1 };
  const listening = { source: 'listening', listening_resource_type: 'jijing', listening_exercise_id: 'sprint:ninefen_listening_001_p2' };
  for (const [kind, form] of [['exam_sprint_reading', reading], ['exam_sprint_listening', listening]]) {
    const picked = assign.formFromCatalog(kind, { selection: { form } });
    assert.deepEqual(picked, form);
    assert.notEqual(picked, form);
    const row = assign.toRows([assign.addedPick(student, picked, '7天热榜', 20)], '2026-12-05', {})[0];
    assert.deepEqual(row.form, form);
  }
  assert.deepEqual(assign.formFromCatalog('listening_test', { selection: { test_id: 'jfdr6_test1', section_number: 3 } }), {
    source: 'listening', listening_resource_type: 'cambridge_test', listening_exercise_id: 'jfdr6_test1', listening_section_number: 3,
  });
  assert.deepEqual(assign.formFromCatalog('question_type_listening', { selection: {
    subject: 'listening', standard_type: 'all', group_ids: ['whole_group'], pace: 'training',
  } }), { source: 'question_type', subject: 'listening', standard_type: 'all', group_ids: ['whole_group'], pace: 'training' });
});

test('speaking selections keep a valid explicit phrase range', () => {
  const book = { first_sequence: 3, last_sequence: 41, selection: { form: { source: 'material', material_id: 'speaking-9', speaking_phrase_start: 3, speaking_phrase_end: 41 } } };
  assert.deepEqual(assign.formFromCatalog('speaking', book, { start: 5, end: 12 }), {
    source: 'material', material_id: 'speaking-9', speaking_phrase_start: 5, speaking_phrase_end: 12,
  });
  assert.throws(() => assign.formFromCatalog('speaking', book, { start: 1, end: 12 }), /句序范围/);
  assert.throws(() => assign.formFromCatalog('speaking', book, { start: 5, end: 42 }), /句序范围/);
  assert.throws(() => assign.formFromCatalog('speaking', book, { start: 12, end: 5 }), /句序范围/);
});

// The picker POSTs its filters; tests read them like query parameters.
const params = body => ({ searchParams: new Map(Object.entries(body || {}).map(([k, v]) => [k, String(v)])) });

// Exercise the real picker event handlers without a browser dependency in CI.
async function pickerHarness(catalogRequest, options = {}) {
  class Element {
    constructor(tag, attrs = {}, children = []) {
      this.tag = tag; this.value = ''; this.children = []; this.listeners = {}; this.classList = { toggle() {} };
      Object.assign(this, attrs);
      children.filter(Boolean).forEach(child => this.appendChild(child));
      if (tag === 'select' && !this.value) this.value = this.children[0].value;
    }
    appendChild(child) { this.children.push(child); return child; }
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text || ''; }
    addEventListener(name, fn) { this.listeners[name] = fn; }
    focus() {}
    close() { this.open = false; }
    showModal() { this.open = true; }
    fire(name) { return (this.listeners[name] || this['on' + name] || (() => {}))(); }
  }
  const elements = {}, timers = new Map(), calls = [], notices = [];
  let timerId = 0, drawer;
  const h = (tag, attrs, children) => new Element(tag, attrs, children);
  const $ = id => elements[id] || (elements[id] = h('div'));
  const plan = { ...student, today: [], previous: { date: '2026-12-04', tasks: [] }, next: [], ...options.plan };
  const ui = assign.create({ h, $, win: {
    setTimeout(fn) { timers.set(++timerId, fn); return timerId; }, clearTimeout(id) { timers.delete(id); },
  }, data: () => ({ editable: true, date: '2026-12-05', today: '2026-12-05', rows: [student] }),
  request: async (url, body) => {
    calls.push({ url, body });
    if (url.endsWith('/plan')) return { students: [plan] };
    if (url.endsWith('/preview')) return options.preview ? options.preview(body) : { rows: [] };
    if (url.endsWith('/commit')) return options.commit(body);
    assert.equal(url, '/api/followup/assign/catalog');
    return catalogRequest(params(body));
  }, notify(text, error) { notices.push({ text, error }); }, render() {}, reload: async () => {}, drawer(title, nodes) { drawer = h('div', {}, nodes); } });
  const find = (node, predicate) => {
    if (!node || typeof node !== 'object') return null;
    return predicate(node) ? node : node.children.map(child => find(child, predicate)).find(Boolean);
  };
  const flush = () => new Promise(resolve => setImmediate(resolve));
  $('fuAssignToggle').fire('click');
  await flush();
  find(ui.extraRow(student), n => n.text === '＋ 选内容').fire('click');
  await flush();
  return { calls, $, flush, notices, extraRow: () => ui.extraRow(student), findIn: find, last: () => params(calls.at(-1).body).searchParams,
    find: predicate => find(drawer, predicate),
    type: async value => { const select = find(drawer, n => n.tag === 'select'); select.value = value; select.fire('change'); await flush(); },
    readingMode: async value => { const select = find(drawer, n => n['aria-label'] === '阅读练习类型'); select.value = value; select.fire('change'); await flush(); },
    search: async value => { const input = find(drawer, n => n.type === 'search'); input.value = value; input.fire('input'); },
    debounce: async () => { const pending = Array.from(timers.values()); timers.clear(); pending.forEach(fn => fn()); await flush(); },
  };
}

const catalogItem = (id, label = id) => ({ id, label, selection: { test_id: id, passage_number: 1 } });

test('picker shows the student tag, keeps the hide choice and continues words', async () => {
  const ui = await pickerHarness(() => ({ total: 2, hidden: 1, items: [
    Object.assign(catalogItem('done', '做完的篇章'), { mark: '做过 · 12-01', mark_tone: 'done', done_full: true }),
    Object.assign(catalogItem('open', '没做完的篇章'), { mark: '布置过 · 12-01 未完成', mark_tone: 'open' }),
  ] }));
  assert.ok(ui.find(n => n.text === '做过 · 12-01' && n.className === 'fu-mark fu-mark-done'));
  assert.ok(ui.find(n => n.text === '仍要加入'));
  assert.match(ui.find(n => n.role === 'status').textContent, /已隐藏 1 项做完的/);
  const hide = ui.find(n => n.type === 'checkbox');
  hide.checked = false; hide.fire('change'); await ui.debounce();
  assert.equal(ui.last().get('hide_done'), 'false');
  await ui.type('reading_passage');
  assert.equal(ui.find(n => n.type === 'checkbox').checked, false, 'choice kept for the session');
});

test('picker paginates beyond the first thirty and resets to page one when searching', async () => {
  const ui = await pickerHarness(url => {
    const offset = Number(url.searchParams.get('offset'));
    const searched = url.searchParams.get('query');
    return { total: searched ? 1 : 61, items: Array.from({ length: searched ? 1 : 30 }, (_, i) => catalogItem('test' + (offset + i))) };
  });
  assert.equal(ui.find(n => n.text === '上一页').disabled, true);
  ui.find(n => n.text === '下一页').fire('click'); await ui.flush();
  assert.equal(ui.last().get('offset'), '30');
  assert.equal(ui.last().get('student_id'), String(student.student_id));
  assert.equal(ui.last().get('hide_done'), 'true');
  assert.match(ui.find(n => n.role === 'status').textContent, /31–60/);
  await ui.search('九分达人'); await ui.debounce();
  assert.equal(ui.last().get('offset'), '0');
  assert.equal(ui.last().get('query'), '九分达人');
  assert.equal(ui.find(n => n.text === '下一页').disabled, true);
});

test('stale search and type responses cannot overwrite the current picker', async () => {
  const pending = [];
  const ui = await pickerHarness(url => new Promise((resolve, reject) => pending.push({ url, resolve, reject })));
  await ui.search('九分达人');
  pending[0].resolve({ total: 1, items: [catalogItem('old', '旧搜索')] }); await ui.flush();
  assert.equal(ui.find(n => n.text === '旧搜索'), undefined);
  await ui.debounce();
  await ui.type('exam_sprint_reading');
  pending[2].resolve({ total: 1, items: [catalogItem('hot', '当前热榜')] }); await ui.flush();
  pending[1].reject(new Error('过期的请求出错')); await ui.flush();
  assert.ok(ui.find(n => n.text === '当前热榜'));
  assert.doesNotMatch(ui.find(n => n.role === 'status').textContent, /过期/);
});

test('hot-list picks reach the existing assignment preview with version and resource type intact', async () => {
  const form = { source: 'listening', listening_resource_type: 'jijing', listening_exercise_id: 'sprint:ninefen_listening_001_p2' };
  const ui = await pickerHarness(() => ({ total: 1, items: [{ id: form.listening_exercise_id, label: '7天热榜 · P2', planned_minutes: 10, selection: { form } }] }));
  await ui.type('exam_sprint_listening');
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const row = ui.calls.find(call => call.url.endsWith('/preview')).body.rows[0];
  assert.deepEqual(row.form, form);
  assert.equal(row.minutes, 10);
});

test('reading library study mode reaches daily preview without ordinary reading fields', async () => {
  const form = { source: 'reading_study', passage_id: 'synthetic_p1' };
  const ui = await pickerHarness(() => ({ total: 1, items: [{ id: 'synthetic_p1', label: '阅读精读 · 合成文章', planned_minutes: 30, selection: { form } }] }));
  const type = ui.find(n => n.tag === 'select');
  assert.ok(type.children.some(n => n.text === '阅读题库'));
  assert.equal(type.children.some(n => n.value === 'reading_study'), false, 'study is not a top-level source');
  await ui.readingMode('reading_study');
  assert.equal(ui.last().get('kind'), 'reading_study');
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const row = ui.calls.find(call => call.url.endsWith('/preview')).body.rows[0];
  assert.deepEqual(row.form, form);
  assert.equal(row.minutes, 30);
});

test('reading modes invalidate older catalog responses and ordinary reading remains assignable', async () => {
  const pending = [];
  const ui = await pickerHarness(url => new Promise(resolve => pending.push({ url, resolve })));
  assert.equal(pending[0].url.searchParams.get('kind'), 'reading_passage');
  await ui.readingMode('reading_study');
  assert.equal(pending[1].url.searchParams.get('kind'), 'reading_study');
  pending[1].resolve({ total: 1, items: [{ id: 'study', label: '当前精读', selection: { form: { source: 'reading_study', passage_id: 'study' } } }] });
  await ui.flush();
  pending[0].resolve({ total: 1, items: [catalogItem('old', '过期阅读搜索')] });
  await ui.flush();
  assert.ok(ui.find(n => n.text === '当前精读'));
  assert.equal(ui.find(n => n.text === '过期阅读搜索'), undefined);
  await ui.readingMode('reading_passage');
  pending[2].resolve({ total: 1, items: [catalogItem('normal', '当前阅读做题')] });
  await ui.flush();
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const row = ui.calls.find(call => call.url.endsWith('/preview')).body.rows[0];
  assert.deepEqual(row.form, { source: 'reading', reading_test_id: 'normal', reading_passage_number: 1 });
});

test('question-group picker sends both subject and selected question type', async () => {
  const ui = await pickerHarness(() => ({ total: 0, items: [], types: [{ id: 'matching', label: '匹配题' }] }));
  await ui.type('question_type_listening');
  const questionType = ui.find(n => n['aria-label'] === '题型');
  assert.ok(questionType.children.some(n => n.text === '匹配题'));
  questionType.value = 'matching'; questionType.fire('change'); await ui.debounce();
  assert.equal(ui.last().get('kind'), 'question_type');
  assert.equal(ui.last().get('subject'), 'listening');
  assert.equal(ui.last().get('standard_type'), 'matching');
  assert.match(ui.find(n => n.role === 'status').textContent, /没有找到/);
});

test('custom tasks need a known category and short text', () => {
  assert.deepEqual(assign.customForm('雅思-写作-逻辑链', '  改写第二段 '), { source: 'custom', category: '雅思-写作-逻辑链', detail: '改写第二段' });
  assert.throws(() => assign.customForm('雅思-写作-逻辑链', '  '), /内容/);
  assert.throws(() => assign.customForm('随便写', '改写'), /类别/);
  assert.throws(() => assign.customForm('雅思-写作-逻辑链', 'x'.repeat(201)), /200/);
});

test('suggested picks: previous-day tasks that can be redone, plus every next item', () => {
  const plans = [
    Object.assign({}, student, {
      previous: { date: '2026-11-30', tasks: [
        { task_id: 1, date: '2026-11-30', title: 'P1', minutes: 25, status: 'makeup', can_makeup: true },
        { task_id: 2, date: '2026-11-30', title: 'P2', status: 'partial', can_makeup: false },
        { task_id: 3, date: '2026-11-30', title: 'P3', status: 'makeup', can_makeup: false },
      ] },
      next: [{ kind_label: '阅读', title: 'T3 P1', form: { source: 'reading', reading_test_id: 't3', reading_passage_number: 1 }, minutes: 20 }],
    }),
    { student_id: 8, error: '同名档案' },
  ];
  const picks = assign.suggestedPicks(plans);
  assert.deepEqual(picks.map((p) => [p.action, p.source_task_id || p.form.reading_test_id]), [['makeup', 1], ['new', 't3']]);
  assert.equal(picks[0].minutes, 25);
  assert.equal(picks[0].title, '补做 11-30「P1」');
  assert.deepEqual(assign.summarize(picks), { items: 2, students: 1 });
});

test('rows keep stable draft ids; settle removes done items and keeps failures', () => {
  const makeup = assign.makeupPick(student, { task_id: 1, date: '2026-11-30', title: 'P1' });
  const next = assign.nextPick(student, { kind_label: '词汇', title: 'Day3 11–20', form: { source: 'material', material_id: 'dictation-5' } });
  const added = assign.addedPick(student, { source: 'custom', category: '雅思-写作-逻辑链', detail: '改写' }, '改写', 15);
  const picks = new Map([makeup, next, added].map((p) => [p.key, p]));
  const ids = {};
  const rows = assign.toRows(Array.from(picks.values()), '2026-12-01', ids);
  assert.deepEqual(rows[0], { id: ids[makeup.key], action: 'makeup', student_id: 7, date: '2026-12-01', minutes: 20, source_task_id: 1 });
  assert.equal(rows[1].form.material_id, 'dictation-5');
  assert.equal(rows[2].minutes, 15);
  const again = assign.toRows(Array.from(picks.values()), '2026-12-01', ids);
  assert.deepEqual(again.map((r) => r.id), rows.map((r) => r.id), 'retry reuses ids');
  const outcome = assign.settle(picks, ids, [
    { id: rows[0].id, status: 'published' },
    { id: rows[1].id, status: 'done' },
    { id: rows[2].id, status: 'error', message: '当天已有相同自定义任务' },
    { id: 'unknown_draft_id', status: 'published' },
  ]);
  assert.deepEqual([outcome.published, outcome.done, outcome.failed], [1, 1, 1]);
  assert.deepEqual(Array.from(picks.keys()), [added.key]);
  assert.equal(outcome.errors[added.key], '当天已有相同自定义任务');
  assert.deepEqual(Object.keys(ids), [added.key]);
});

test('word range continues after the words already assigned', () => {
  const book = { first_sequence: 1, last_sequence: 40 };
  assert.deepEqual(assign.wordRange(book), { first: 1, last: 40, start: 1, end: 30 });
  assert.deepEqual(assign.wordRange(Object.assign({ next_word: 31 }, book)), { first: 1, last: 40, start: 31, end: 40 });
  assert.deepEqual(assign.wordRange(Object.assign({ next_word: 99 }, book)), { first: 1, last: 40, start: 1, end: 30 }, 'out of range falls back');
});

test('catalog info says how many rows were hidden as done', () => {
  assert.equal(assign.catalogInfo({ items: [1, 2], total: 2, hidden: 0 }, 0), '共 2 项 · 显示第 1–2 项');
  assert.equal(assign.catalogInfo({ items: [1], total: 31, hidden: 3 }, 30), '共 31 项 · 显示第 31–31 项（已隐藏 3 项做完的）');
  assert.equal(assign.catalogInfo({ items: [], total: 0, hidden: 3 }, 0), '符合条件的 3 项都已做完，已隐藏；取消勾选「隐藏」可以看到');
  assert.equal(assign.catalogInfo({ items: [], total: 0, hidden: 0 }, 0), '没有找到可布置的练习，请换个关键词或类型');
});

test('复习: refused-as-assigned items can be re-sent with the desk repeat confirmation', () => {
  const pick = assign.addedPick(student, { source: 'material', material_id: 'dictation-5', dictation_word_start: 1, dictation_word_end: 10 }, '词书 · 第1–10词', 20);
  const refused = { status: 'error', code: 'repeat_confirmation_required', can_repeat: true, message: '这份内容以前已完成；请确认复习后重新布置' };
  assert.equal(assign.repeatable(pick, refused), true);
  assert.match(assign.resultText(pick, refused), /这份内容以前已完成；请确认复习后重新布置/);
  assert.equal(assign.repeatable(pick, { status: 'error', message: '已经布置过' }), false, 'message text cannot grant repeat permission');
  assert.equal(assign.repeatable(pick, { status: 'error', message: '当天已有相同自定义任务' }), false);
  assert.equal(assign.repeatable(assign.makeupPick(student, { task_id: 3, date: '2026-12-04', title: 'P1' }), refused), true);
  assert.equal(assign.toRows([pick], '2026-12-05', {})[0].form.confirm_repeat, undefined);
  assign.markRepeat(pick); assign.markRepeat(pick);
  assert.equal(pick.title, '词书 · 第1–10词（复习）', 'marked once');
  assert.equal(assign.repeatable(pick, refused), true, 'a failed network recheck can retry the server confirmation');
  const row = assign.toRows([pick], '2026-12-05', {})[0];
  assert.deepEqual([row.form.confirm_repeat, row.form.force_reason, row.form.dictation_word_end], [true, assign.REPEAT_REASON, 10]);
  assert.equal(assign.resultText(pick, { status: 'error', code: 'batch_overlap', can_repeat: false, message: '本批已有相同内容' }), '✗ 词书 · 第1–10词（复习）：本批已有相同内容');
  assert.equal(assign.resultText(pick, { status: 'ok', title: '词书 · 第1–10词' }), '✓ 词书 · 第1–10词（复习）');
  const finished = assign.addedPick(student, { source: 'reading', reading_test_id: 't', reading_passage_number: 1 }, 'P1', 20, true);
  assert.equal(finished.repeat, true, '仍要加入 on a finished row is a 复习');
});

const duplicateMessage = '这份内容以前已完成；请确认后重新布置';
const repeatPreview = rows => ({ rows: rows.map(row => (row.action === 'makeup' ? row.confirm_repeat : row.form.confirm_repeat)
  ? { id: row.id, status: 'ok', title: '已完成的练习', fingerprint: 'repeat-' + row.id }
  : { id: row.id, status: 'error', code: 'repeat_confirmation_required', can_repeat: true, message: duplicateMessage }) });

test('repeat button rechecks and commits the confirmed form with its returned fingerprint', async () => {
  const ui = await pickerHarness(() => ({ total: 1, items: [catalogItem('finished', '已完成的练习')] }), {
    preview: ({ rows }) => repeatPreview(rows),
    commit: ({ rows }) => ({ results: rows.map(row => ({ id: row.id, status: 'published' })) }),
  });
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const first = ui.calls.at(-1).body.rows[0];
  assert.equal(ui.$('fuAssignConfirm').disabled, true);
  const repeat = ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '这是复习，重新布置');
  assert.ok(repeat, 'the duplicate confirmation exposes the repeat action');
  repeat.fire('click'); await ui.flush();
  const second = ui.calls.at(-1).body.rows[0];
  assert.equal(second.id, first.id, 'rechecking retains the draft id');
  assert.equal(second.form.confirm_repeat, true);
  assert.equal(second.form.force_reason, assign.REPEAT_REASON);
  assert.equal(ui.$('fuAssignDialog').open, true);
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 1 项');
  assert.equal(ui.$('fuAssignConfirm').disabled, false);
  await ui.$('fuAssignConfirm').fire('click');
  const committed = ui.calls.find(call => call.url.endsWith('/commit')).body;
  assert.deepEqual(committed.rows, [second]);
  assert.deepEqual(committed.fingerprints, { [second.id]: 'repeat-' + second.id });
  assert.equal(ui.$('fuAssignDialog').open, false);
  assert.match(ui.notices.at(-1).text, /已布置 1 项/);
  assert.equal(ui.$('fuAssignCount').textContent, '还没有勾选');
});

test('a newly unfinished conflict after repeat confirmation stays out of the commit payload', async () => {
  let checks = 0;
  const ui = await pickerHarness(() => ({ total: 1, items: [catalogItem('unfinished', '未完成的练习')] }), {
    preview: ({ rows }) => ++checks === 1 ? repeatPreview(rows) : ({ rows: rows.map(row => ({ id: row.id, status: 'error', code: 'assignment_conflict', can_repeat: false, message: '已有未完成的任务，请先补做' })) }),
  });
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '这是复习，重新布置').fire('click'); await ui.flush();
  assert.equal(ui.calls.at(-1).body.rows[0].form.confirm_repeat, true, 'the click reaches the server');
  assert.equal(ui.$('fuAssignConfirm').disabled, true, 'server refusal still blocks assignment');
  assert.ok(ui.findIn(ui.$('fuAssignDialogBody'), n => /已有未完成的任务/.test(n.textContent)));
  assert.equal(ui.calls.some(call => call.url.endsWith('/commit')), false);
});

test('a second repeat click while checking must not silently mark an unsent confirmation', async () => {
  let resolveCheck, checks = 0;
  const ui = await pickerHarness(() => ({ total: 0, items: [] }), {
    plan: { next: ['one', 'two'].map(id => ({ kind_label: '精听', title: id,
      form: { source: 'listening', listening_resource_type: 'intensive', listening_exercise_id: id } })) },
    preview: ({ rows }) => ++checks === 2
      ? new Promise(resolve => { resolveCheck = () => resolve(repeatPreview(rows)); })
      : repeatPreview(rows),
  });
  ui.$('fuAssignAll').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const body = ui.$('fuAssignDialogBody');
  const first = ui.findIn(body, n => n.tag === 'li' && /one/.test(n.textContent));
  const second = ui.findIn(body, n => n.tag === 'li' && /two/.test(n.textContent));
  ui.findIn(first, n => n.tag === 'button').fire('click');
  assert.equal(ui.$('fuAssignConfirm').disabled, true, 'confirmation is disabled during the recheck');
  assert.equal(ui.findIn(ui.$('fuAssignDialogBody'), n => n.tag === 'button').disabled, true, 'repeat actions show the busy state');
  ui.findIn(second, n => n.tag === 'button').fire('click');
  resolveCheck(); await ui.flush();
  assert.equal(ui.calls.at(-1).body.rows[1].form.confirm_repeat, undefined, 'second confirmation was not sent during the in-flight check');
  const retry = ui.findIn(body, n => n.tag === 'li' && /two/.test(n.textContent));
  assert.doesNotMatch(retry.textContent, /（复习）/, 'ignored busy clicks cannot change the selected item');
  const repeat = ui.findIn(retry, n => n.text === '这是复习，重新布置');
  assert.ok(repeat, 'unsent repeat choice must remain available');
  await repeat.fire('click');
  assert.equal(ui.calls.at(-1).body.rows[1].form.confirm_repeat, true);
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 2 项');
});

test('vocabulary makeup requiring history confirmation keeps its source task through preview and commit', async () => {
  const ui = await pickerHarness(() => ({ total: 0, items: [] }), {
    plan: { previous: { date: '2026-12-04', tasks: [{ task_id: 31, date: '2026-12-04', title: '词汇 Day19', can_makeup: true }] } },
    preview: ({ rows }) => repeatPreview(rows),
    commit: ({ rows }) => ({ results: rows.map(row => ({ id: row.id, status: 'published' })) }),
  });
  ui.$('fuAssignAll').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const first = ui.calls.at(-1).body.rows[0];
  const button = ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '确认补做这份内容');
  assert.ok(button, 'makeup has its own explicit confirmation instead of being a dead end');
  await button.fire('click');
  const repeated = ui.calls.at(-1).body.rows[0];
  assert.deepEqual(repeated, { ...first, confirm_repeat: true, force_reason: assign.MAKEUP_REPEAT_REASON });
  assert.equal(repeated.source_task_id, 31);
  assert.equal(repeated.form, undefined, 'the backend reconstructs the makeup form from its source');
  assert.ok(ui.findIn(ui.$('fuAssignDialogBody'), n => n.tag === 'li' && /补做，从头开始/.test(n.textContent)));
  await ui.$('fuAssignConfirm').fire('click');
  const committed = ui.calls.find(call => call.url.endsWith('/commit')).body;
  assert.deepEqual(committed.rows, [repeated]);
  assert.deepEqual(committed.fingerprints, { [repeated.id]: 'repeat-' + repeated.id });
});

test('a same-batch makeup and new selection exposes the overlap and commits only one task', async () => {
  const ui = await pickerHarness(() => ({ total: 0, items: [] }), {
    plan: {
      previous: { date: '2026-12-04', tasks: [{ task_id: 32, date: '2026-12-04', title: '精听 Section1', can_makeup: true }] },
      next: [{ kind_label: '精听', title: 'Section1', form: { source: 'listening', listening_resource_type: 'intensive', listening_exercise_id: 'section1' } }],
    },
    preview: ({ rows }) => ({ rows: rows.map(row => row.action === 'makeup'
      ? { id: row.id, status: 'ok', title: '精听 Section1', fingerprint: 'single-makeup' }
      : { id: row.id, status: 'error', code: 'batch_overlap', can_repeat: false, message: '本批已勾选相同内容，请只保留一份' }) }),
    commit: ({ rows }) => ({ results: rows.map(row => ({ id: row.id, status: 'published' })) }),
  });
  ui.$('fuAssignAll').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  assert.equal(ui.findIn(ui.$('fuAssignDialogBody'), n => n.tag === 'button'), undefined);
  assert.ok(ui.findIn(ui.$('fuAssignDialogBody'), n => /本批已勾选相同内容/.test(n.textContent)));
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 1 项');
  await ui.$('fuAssignConfirm').fire('click');
  const rows = ui.calls.find(call => call.url.endsWith('/commit')).body.rows;
  assert.equal(rows.length, 1);
  assert.equal(rows[0].source_task_id, 32);
  assert.equal(rows[0].confirm_repeat, undefined);
});

test('a failed repeat recheck keeps the confirmation available for a safe retry', async () => {
  let checks = 0;
  const ui = await pickerHarness(() => ({ total: 1, items: [catalogItem('retry', '复习练习')] }), {
    preview: ({ rows }) => { if (++checks === 2) throw new Error('临时断网'); return repeatPreview(rows); },
  });
  ui.find(n => n.text === '加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  await ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '这是复习，重新布置').fire('click');
  assert.match(ui.notices.at(-1).text, /检查没完成.*临时断网/);
  const retry = ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '这是复习，重新布置');
  assert.equal(retry.disabled, false);
  await retry.fire('click');
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 1 项');
  assert.equal(ui.$('fuAssignConfirm').disabled, false);
});


test('still-add on a finished catalog row reaches preview as an explicit repeat choice', async () => {
  const ui = await pickerHarness(() => ({ total: 1, items: [{ ...catalogItem('done', '已完成篇章'), done_full: true }] }), {
    preview: ({ rows }) => repeatPreview(rows),
  });
  ui.find(n => n.text === '仍要加入').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const row = ui.calls.at(-1).body.rows[0];
  assert.equal(row.form.confirm_repeat, true);
  assert.equal(row.form.force_reason, assign.REPEAT_REASON);
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 1 项');
});

test('a failed recheck cannot leak the newly marked repeat into an older successful commit', async () => {
  let checks = 0;
  const ui = await pickerHarness(() => ({ total: 0, items: [] }), {
    plan: { next: ['new', 'review'].map(id => ({ kind_label: '阅读', title: id,
      form: { source: 'reading', reading_test_id: id, reading_passage_number: 1 } })) },
    preview: ({ rows }) => {
      if (++checks === 2) throw new Error('临时断网');
      return { rows: rows.map(row => row.form.reading_test_id === 'new'
        ? { id: row.id, status: 'ok', title: '新内容', fingerprint: 'first-check' }
        : { id: row.id, status: 'error', code: 'repeat_confirmation_required', can_repeat: true, message: duplicateMessage }) };
    },
    commit: ({ rows }) => ({ results: rows.map(row => ({ id: row.id, status: 'published' })) }),
  });
  ui.$('fuAssignAll').fire('click');
  await ui.$('fuAssignCheck').fire('click');
  const firstRows = ui.calls.at(-1).body.rows;
  await ui.findIn(ui.$('fuAssignDialogBody'), n => n.text === '这是复习，重新布置').fire('click');
  assert.equal(ui.$('fuAssignConfirm').textContent, '确认布置 1 项');
  await ui.$('fuAssignConfirm').fire('click');
  const committed = ui.calls.find(call => call.url.endsWith('/commit')).body;
  assert.deepEqual(committed.rows, [firstRows[0]], 'only the originally approved row is sent');
  assert.deepEqual(committed.fingerprints, { [firstRows[0].id]: 'first-check' });
  assert.equal(ui.$('fuAssignCount').textContent, '已选 1 项（1 名学生）', 'the unchecked repeat remains selected for retry');
  await ui.$('fuAssignCheck').fire('click');
  const retry = ui.calls.at(-1).body.rows[0];
  assert.equal(retry.id, firstRows[1].id);
  assert.equal(retry.form.confirm_repeat, true);
});
