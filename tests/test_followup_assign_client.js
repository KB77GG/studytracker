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
  assert.equal(assign.catalogInfo({ items: [1, 2], total: 2, hidden: 0 }), '共 2 项');
  assert.equal(assign.catalogInfo({ items: [1], total: 5, hidden: 3 }), '共 5 项，只显示前 1 项，输入关键词缩小范围（已隐藏 3 项做完的）');
  assert.equal(assign.catalogInfo({ items: [], total: 0, hidden: 3 }), '符合条件的 3 项都已做完，已隐藏；取消勾选「隐藏」可以看到');
});
