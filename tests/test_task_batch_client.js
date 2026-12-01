const test = require('node:test');
const assert = require('node:assert/strict');
const widgets = require('../static/js/task_batch_widgets.js');
const generator = require('../static/js/task_batch_generator.js');
const client = require('../static/js/task_batch.js');

const STUDENTS = [
  { id: 1, name: '张小明', pinyin: 'zhangxiaoming', initials: 'zxm', mine: true },
  { id: 2, name: '陈思远', pinyin: 'chensiyuan', initials: 'csy', mine: false },
  { id: 3, name: '赵敏', pinyin: 'zhaomin', initials: 'zm', mine: true },
];

test('students match by name, pinyin prefix or initials, optionally only mine', () => {
  const names = (query, mine) => widgets.filterStudents(STUDENTS, query, mine).map((s) => s.name);
  assert.deepEqual(names('小明'), ['张小明']);
  assert.deepEqual(names('zxm'), ['张小明']);
  assert.deepEqual(names('ZHAO'), ['赵敏']);
  assert.deepEqual(names('z'), ['张小明', '赵敏']);
  assert.deepEqual(names(' c s '), ['陈思远']);
  assert.deepEqual(names('', true), ['张小明', '赵敏']);
  assert.deepEqual(names('xm'), []);
});

test('generator payload and validation', () => {
  const boot = { units: { reading_passage: [{ id: 'all' }], dictation: [{ id: 'words' }] } };
  assert.deepEqual(generator.newItem(boot), { kind: 'reading_passage', unit: 'all', count: 1, minutes: 20, mode: '', note: '', start_id: '', start_label: '' });
  assert.equal(generator.newItem(boot, 'dictation').count, 30);
  const state = { selected: new Set([3, 1]), start: '2026-12-02', end: '', weekdays: [4, 0], items: [Object.assign(generator.newItem(boot), { count: '2', start_id: 'x:1' })] };
  assert.deepEqual(generator.payload(state), {
    student_ids: [3, 1], start_date: '2026-12-02', end_date: '2026-12-02', weekdays: [0, 4],
    items: [{ kind: 'reading_passage', unit: 'all', count: 2, minutes: 20, mode: '', note: '', start_id: 'x:1' }],
  });
  assert.equal(generator.validate(state), '');
  assert.match(generator.validate(Object.assign({}, state, { selected: new Set() })), /勾选学生/);
  assert.match(generator.validate(Object.assign({}, state, { weekdays: [] })), /星期/);
  assert.match(generator.validate(Object.assign({}, state, { items: [] })), /练习/);
});

test('generator warnings are grouped per problem with student names', () => {
  const lines = generator.warningText([
    { student_name: '甲', item: '阅读 · 按篇往下', message: '请选起点' },
    { student_name: '乙', item: '阅读 · 按篇往下', message: '请选起点' },
    { student_name: '甲', item: '词汇 · 按词序往下', message: '排完了' },
  ]);
  assert.deepEqual(lines, ['甲、乙 — 阅读 · 按篇往下：请选起点', '甲 — 词汇 · 按词序往下：排完了']);
});

test('grid rows serialize ids and adopt the server resolution', () => {
  const row = client.newRow(7, { student: '张小明', date: '明天', kind: '阅读', content: '剑18 T2 P1' });
  assert.deepEqual(client.rowPayload(row), {
    row_no: 7, student_id: null, student: '张小明', date: '明天', kind: '阅读', content_id: null,
    content: '剑18 T2 P1', word_start: null, word_end: null, minutes: '20', note: '', mode: '',
  });
  client.adopt(row, { status: 'ok', messages: [], candidates: [], student_id: 1, student_name: '张小明',
    date: '2026-12-02', kind: 'reading_passage', content_id: 'ielts18_test2_reading:1', title: 'Cambridge 18 T2 P1' });
  assert.deepEqual([row.student_id, row.date, row.kind, row.content_id, row.content, row.status],
    [1, '2026-12-02', 'reading_passage', 'ielts18_test2_reading:1', 'Cambridge 18 T2 P1', 'ok']);
  const words = client.newRow(8, { kind: 'dictation', student_id: 1, content_id: '5' });
  client.adopt(words, { status: 'error', messages: ['x'], kind: 'dictation', content_id: '5', title: '四级 · 第1–20词', word_start: 1, word_end: 20 });
  assert.deepEqual([words.word_start, words.word_end, words.messages], [1, 20, ['x']]);
  const unresolved = client.newRow(9, { student: '没这人', content: '剑99' });
  client.adopt(unresolved, { status: 'error', messages: ['找不到'], candidates: [] });
  assert.deepEqual([unresolved.student, unresolved.student_id, unresolved.content], ['没这人', null, '剑99']);
});

test('taken rows feed the generator only for picked content', () => {
  const rows = [client.newRow(1, { student_id: 1, kind: 'dictation', content_id: '5', word_start: 1, word_end: 9 }),
    client.newRow(2, { student_id: 1, kind: 'reading_passage', content: '剑18' })];
  assert.deepEqual(client.takenRows(rows), [{ student_id: 1, kind: 'dictation', content_id: '5', word_start: 1, word_end: 9 }]);
});

test('commit hint and confirmation text', () => {
  assert.equal(client.commitHint(null), '表格为空。');
  const hint = client.commitHint({ ok: 3, choose: 1, error: 1, done: 2, students: 2, first_date: '2026-12-02', last_date: '2026-12-04' });
  assert.equal(hint, '将布置 3 条任务（2 名学生，2026-12-02 至 2026-12-04）。2 行有问题或待选择，不会布置。2 行已经布置过，不会重复。');
  assert.equal(client.commitHint({ ok: 0, choose: 0, error: 1, done: 0 }), '没有可以布置的行。1 行有问题或待选择，不会布置。');
  assert.match(client.confirmText({ ok: 3, students: 2 }), /确认布置 3 条任务给 2 名学生/);
  assert.equal(client.statusLabel('pending'), '检查中');
});

test('CSV decoding, date helper and request errors', async () => {
  assert.equal(widgets.decodeFile(new TextEncoder().encode('﻿学生,日期').buffer), '学生,日期');
  assert.equal(widgets.decodeFile(Uint8Array.from([0xd1, 0xa7, 0xc9, 0xfa]).buffer), '学生');
  assert.equal(widgets.addDays('2026-12-31', 1), '2027-01-01');
  const calls = [];
  const request = widgets.createRequest(async (path, init) => {
    calls.push(init);
    return { ok: false, status: 409, json: async () => ({ ok: false, error: 'preview_changed', message: '有变化', preview: { rows: [] } }) };
  }, () => 'token-1');
  await assert.rejects(request('/api/task-batch/commit', { a: 1 }), (error) => error.code === 'preview_changed' && error.status === 409 && Array.isArray(error.data.preview.rows));
  assert.equal(calls[0].headers['X-CSRF-Token'], 'token-1');
  await assert.rejects(widgets.createRequest(async () => { throw new Error('down'); }, () => '')('/x'), /网络连接失败/);
});
