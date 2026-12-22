'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const {
  subject, readState, fragment, returnPath, catalog, resolve, normalize, matches, actions,
} = require('../static/js/desk_v2_library.js');

const unit = {number: 2, title: 'An Unusual Journey', types: ['句子填空题', '判断题'], total: 13};
const sample = (book, series = 'cambridge', test = 1) => ({
  series, book, tests: [{id: series + book + '_' + test, test, units: [unit]}]
});

test('only app library routes are handled and only library fields travel back', () => {
  for (const hash of ['', '#review-reading', '#library-reading-x', '#library-teacher', '#mock']) {
    assert.equal(subject(hash), undefined);
    assert.equal(returnPath(hash), undefined);
  }
  const hash = '#library-listening?book=jfdr-6&test=3&q=Map+%26+Plan&at=14';
  assert.equal(fragment(readState(hash)), hash);
  const dirty = hash + '&token=sample&owner_key=sample&task_id=123&practice_identity=demo';
  assert.equal(returnPath(dirty), '/practice/app/' + hash);
  assert.equal(returnPath('#library-reading?q=task_id%3D1%26token%3Dsample'), '/practice/app/#library-reading');
  assert.equal(readState('#library-reading?q=' + 'a'.repeat(300)).q.length, 256);
});

test('series and Test use catalog keys, including sparse sets and invalid deep links', () => {
  const books = catalog('listening', [
    {book: 4, tests: []}, sample(6), sample(10), sample(6, 'jfdr', 5), sample(7, 'jfdr'),
  ]);
  assert.deepEqual(books.map(b => b.id), ['cambridge-10','cambridge-6','jfdr-7','jfdr-6']);
  const selected = resolve(books, {book: 'jfdr-6', test: '999'});
  assert.equal(selected.book.label, '9分达人 6');
  assert.equal(selected.test.test, 5);
  assert.equal(resolve(books, {book: 'bogus'}).book.id, 'cambridge-10');
  assert.equal(resolve(books.slice(1), {book: '4'}).book.id, 'cambridge-6');
  assert.deepEqual(catalog('reading', []), []);
});

test('search understands book codes, spacing, case, titles and question types', () => {
  const passage = catalog('reading', [sample(10)])[0].tests[0].units[0];
  for (const query of [' C 10 T 1 p2 ', 'Ｃ１０Ｔ１Ｐ２', '10T1P2', '10-1-2',
    'Cambridge IELTS 10 Test 1 Passage 2', '剑 雅 10 T1 P2', 'An UnuSual  Journey', '句 子填 空']) {
    assert.ok(matches(passage, normalize(query)), query);
  }
  for (const query of ['C10T1S2', 'C10T1P1', '单选题']) assert.ok(!matches(passage, normalize(query)));
  const book = sample(6, 'jfdr');
  book.tests[0].units = [{...unit, types: [3, 5, 7, 8]}];
  const section = catalog('listening', [book])[0].tests[0].units[0];
  for (const q of ['JFDR 6 Test 1 Part 2', '9分达人听力6 T1 Section 2', '九分达人 6T1S2', '地图题', '配对题']) {
    assert.ok(matches(section, normalize(q)), q);
  }
  assert.ok(!matches(section, normalize('C6T1S2')));
});

test('unavailable units and incomplete totals never launch a full paper', () => {
  const book = {book: 10, tests: [
    {test: 1, id: 'one', units: []},
    {test: 2, id: 'two', units: [unit], passage_count: 3},
    {test: 3, id: 'three', units: [unit], question_count: 40},
    {test: 4, id: 'four', units: [unit, {number: 3, total: 0}]},
    {test: 5, id: 'five', units: [unit], question_count: 13},
  ]};
  assert.deepEqual(catalog('reading', [book])[0].tests.map(t => t.total), [0,0,0,0,13]);
  const missing = choose()('same', 2, 0);
  assert.equal(missing.state, 'missing');
  assert.equal(missing.url, undefined);
});

const ref = {kind: 'reading', material: 'same', scope: 2};
const saved = {count: 8, total: 13, updated: 100};
const task = {...ref, id: 4, url: '/reading/test/same?passage=2&task_id=4&token=sample'};
const result = {...ref, correct: 0, total: 13, url: '/reading/test/same?passage=2&history_attempt=5'};
const paper = (kind,id,scope) => [kind,id,scope].join('/');
function choose(available = [], free = [], records = [], tasks = []) {
  return actions('reading', {available, free}, records, tasks, paper);
}

test('a matching assignment draft wins by latest save, preserving its own URL and round', () => {
  const active = {...task, draft: saved};
  const others = [
    {...task, id: 5, url: 'not-started'},
    {...task, draft: {...saved, updated: 99}, url: 'earlier'},
    {...task, draft: {...saved, updated: 101}, kind: 'listening', url: 'other-subject'},
    {...task, draft: {...saved, updated: 101}, material: 'other', url: 'other-paper'},
    {...task, draft: {...saved, updated: 101}, scope: 0, url: 'whole'},
  ];
  for (const queue of [[...others, active], [active, ...others]]) {
    const pick = choose(queue, [{...ref, draft: saved}], [result]);
    const row = pick('same', 2, 13);
    assert.equal(row.url, task.url);
    assert.equal(row.state, 'active');
    assert.equal(row.status, '已答 8 / 13');
    assert.equal(pick('same', 0, 40).url, 'whole');
    assert.equal(pick('same', 1, 13).url, 'reading/same/1');
  }
});

test('a new assigned round supersedes an old receipt and never borrows free progress', () => {
  const pick = choose([task], [{...ref, draft: saved}], [result]);
  assert.equal(pick('same', 2, 13).url, task.url);
  assert.equal(pick('same', 2, 13).state, 'new');
  assert.equal(pick('same', 2, 13).saved, undefined);
  const started = choose([{...task, status: 'in_progress'}])('same', 2, 13);
  assert.equal(started.label, '继续');
  assert.equal(started.status, '进行中');
});

test('only an explicit new free round can supersede a result, whole and units stay separate', () => {
  const free = [{...ref, draft: saved}];
  const pick = choose([], free, [result, {...result, kind: 'listening', scope: 0}]);
  assert.equal(pick('same', 2, 13).url, result.url);
  assert.equal(pick('same', 2, 13).status, '答对 0 / 13');
  assert.equal(pick('same', 0, 40).state, 'new');
  const redo = choose([], [{...ref, draft: {...saved, redo: true}}], [result]);
  assert.equal(redo('same', 2, 13).state, 'active');
  assert.equal(redo('same', 2, 13).url, 'reading/same/2');
  const full = choose([], free, [{...result, scope: 0}]);
  assert.equal(full('same', 0, 40).label, '复盘');
  assert.equal(full('same', 2, 13).state, 'active');
  const expired = choose([], [], [], [{...task, status: 'done'}])('same', 2, 13);
  assert.equal(expired.state, 'done');
  assert.equal(expired.url, undefined);
});
