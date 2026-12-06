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
async function pickerHarness(catalogRequest) {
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
  const elements = {}, timers = new Map(), calls = [];
  let timerId = 0, drawer;
  const h = (tag, attrs, children) => new Element(tag, attrs, children);
  const $ = id => elements[id] || (elements[id] = h('div'));
  const plan = { ...student, today: [], previous: { date: '2026-12-04', tasks: [] }, next: [] };
  const ui = assign.create({ h, $, win: {
    setTimeout(fn) { timers.set(++timerId, fn); return timerId; }, clearTimeout(id) { timers.delete(id); },
  }, data: () => ({ editable: true, date: '2026-12-05', today: '2026-12-05', rows: [student] }),
  request: async (url, body) => {
    calls.push({ url, body });
    if (url.endsWith('/plan')) return { students: [plan] };
    if (url.endsWith('/preview')) return { rows: [] };
    assert.equal(url, '/api/followup/assign/catalog');
    return catalogRequest(params(body));
  }, notify() {}, render() {}, drawer(title, nodes) { drawer = h('div', {}, nodes); } });
  const find = (node, predicate) => {
    if (!node || typeof node !== 'object') return null;
    return predicate(node) ? node : node.children.map(child => find(child, predicate)).find(Boolean);
  };
  const flush = () => new Promise(resolve => setImmediate(resolve));
  $('fuAssignToggle').fire('click');
  await flush();
  find(ui.extraRow(student), n => n.text === '＋ 选内容').fire('click');
  await flush();
  return { calls, $, flush, last: () => params(calls.at(-1).body).searchParams,
    find: predicate => find(drawer, predicate),
    type: async value => { const select = find(drawer, n => n.tag === 'select'); select.value = value; select.fire('change'); await flush(); },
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
  const refused = { status: 'error', message: '已经布置过；请核对已有任务/待发安排，不会自动重复添加' };
  assert.equal(assign.repeatable(pick, refused), true);
  assert.match(assign.resultText(pick, refused), /以前布置过。如果是复习，点「这是复习，重新布置」/);
  assert.equal(assign.repeatable(pick, { status: 'error', message: '当天已有相同自定义任务' }), false);
  assert.equal(assign.repeatable(assign.makeupPick(student, { task_id: 3, date: '2026-12-04', title: 'P1' }), refused), false);
  assert.equal(assign.toRows([pick], '2026-12-05', {})[0].form.confirm_repeat, undefined);
  assign.markRepeat(pick); assign.markRepeat(pick);
  assert.equal(pick.title, '词书 · 第1–10词（复习）', 'marked once');
  assert.equal(assign.repeatable(pick, refused), false);
  const row = assign.toRows([pick], '2026-12-05', {})[0];
  assert.deepEqual([row.form.confirm_repeat, row.form.force_reason, row.form.dictation_word_end], [true, assign.REPEAT_REASON, 10]);
  assert.match(assign.resultText(pick, refused), /还没完成.*不能当复习再布置/);
  assert.equal(assign.resultText(pick, { status: 'ok', title: '词书 · 第1–10词' }), '✓ 词书 · 第1–10词（复习）');
  const finished = assign.addedPick(student, { source: 'reading', reading_test_id: 't', reading_passage_number: 1 }, 'P1', 20, true);
  assert.equal(finished.repeat, true, '仍要加入 on a finished row is a 复习');
});
