'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');

const read = name => readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8');
function load() {
  const window = {};
  const nodes = {pcard: {}, pring: {}, recent: {}};
  const document = {getElementById: id => nodes[id], querySelector: () => null};
  for (const name of ['desktop_desk', 'desktop_tasks', 'desk_v2']) runInNewContext(read(name), {window, document, URL});
  return window;
}
const plain = value => JSON.parse(JSON.stringify(value));
const TODAY = '2026-12-22', paper = 'ielts11_test1_reading';
const reading = (id, fields = {}) => ({id, title: '剑雅阅读 · Passage 2', kind: 'reading', category: '雅思-阅读', material: paper, scope: 2,
  source_label: '剑雅阅读', date: TODAY, note: '', status: 'pending', can_start: true,
  desktop_reading: {material: paper, scope: 2}, ...fields});
const done = (id, attempt, correct, more = {}) => reading(id, {status: 'done', can_start: false,
  desktop_reading: {material: paper, scope: 2, attempt, correct, total: 2, ...more}});
const record = (id, task, fields = {}) => ({id, task, kind: 'reading', material: paper, scope: 2, wrong: 1, correct: 1, total: 2,
  number: 1, date: TODAY, title: 'A rainfall experiment', ...fields});
const helpers = {link: t => t.can_start || t.status === 'done' ? '/go/' + t.id : '', name: t => t.title, meta: t => [t.source_label, t.date, t.note].join('·')};

test('finished, waiting and closed tasks are never offered to continue, even with a draft', () => {
  const {classify} = load().DesktopTasks;
  const draft = {count: 1, total: 2};
  assert.equal(classify({status: 'done', draft}, '/x'), 'done');
  assert.equal(classify({status: 'submitted', draft}, '/x'), 'waiting');
  assert.equal(classify({status: 'in_progress', draft}, ''), 'other');
  assert.equal(classify({status: 'pending', draft}, '/x'), 'resume');
  assert.equal(classify({status: 'in_progress'}, '/x'), 'resume');
  assert.equal(classify({status: 'pending', draft: {count: 0}}, '/x'), 'ready');
});

test('search covers visible text, case, width and spaces, and nothing else', () => {
  const {rows, select} = load().DesktopTasks;
  const list = rows([
    reading(1, {title: 'Weather Stations', note: '限时 20 分钟', token: 'secret-token', url: '/reading/hidden'}),
    reading(2, {title: '地貌', material: 'ielts17_test1_reading', date: '2026-12-21'})], helpers);
  const ids = query => plain(select(list, 'all', query).map(r => r.id));
  assert.deepEqual(ids(''), [1, 2]);
  assert.deepEqual(ids('   '), [1, 2]);
  assert.deepEqual(ids('ＷＥＡＴＨＥＲ  stations'), [1]);
  assert.deepEqual(ids('剑雅17'), [2]);
  assert.deepEqual(ids('剑雅 17 test 1'), [2]);
  assert.deepEqual(ids('阅读'), [1, 2]);
  assert.deepEqual(ids('限时20分钟'), [1]);
  assert.deepEqual(ids('2026-12-21'), [2]);
  for (const miss of ['secret', 'hidden', '.*', '<b>', '%', 'stations地貌']) assert.deepEqual(ids(miss), [], miss);
});

test('filters intersect with search and split the list without overlap', () => {
  const {rows, select} = load().DesktopTasks;
  const list = rows([reading(1), reading(2, {draft: {count: 1, total: 2}}), done(3, 9, 1), reading(4, {status: 'submitted', can_start: false}),
    reading(5, {can_start: false}), reading(1)], helpers);
  const ids = (filter, query = '') => plain(select(list, filter, query).map(r => r.id));
  assert.deepEqual(['ready', 'resume', 'done', 'waiting', 'other'].map(f => ids(f)), [[1], [2], [3], [4], [5]]);
  assert.deepEqual(ids('all'), [1, 2, 3, 4, 5]);
  assert.deepEqual(ids('done', '听力'), []);
});

test('assignments which look the same stay separate and show their number', () => {
  const {rows, select} = load().DesktopTasks;
  const list = rows([reading(41), reading(42), reading(43, {note: '限时'})], helpers);
  assert.deepEqual(plain(list.map(r => r.mark ?? null)), ['作业 #41', '作业 #42', null]);
  assert.deepEqual(plain(select(list, 'all', '#42').map(r => r.id)), [42]);
});

test('a review belongs to one attempt of one task and is never guessed', () => {
  const {rows, reviews, reviewLabel} = load().DesktopTasks;
  const list = rows([done(41, 7, 1), done(42, 8, 0), done(43, 9, 2), done(44, 10, 1, {score_only: true})], helpers);
  const records = [record(10, 44), record(9, 43, {wrong: 0, correct: 2}), record(8, 42, {wrong: 2, correct: 0}), record(7, 41),
    record(6, 41), record(8, 41), record(99, 500), record(98, 41, {material: 'ielts12_test1_reading'})];
  const {linked, loose} = reviews(list, records);
  assert.deepEqual(plain(linked.map(r => [r.row.id, r.paper.correct, r.wrong, reviewLabel(r)])),
    [[44, 1, 1, '查看回执'], [42, 0, 2, '精读复盘'], [41, 1, 1, '精读复盘']]);
  assert.deepEqual(plain(loose.map(r => [r.id, r.task])), [[6, 41], [8, 41], [99, 500], [98, 41]]);
  assert.deepEqual(plain(reviews(list, []).linked.map(r => r.row.id)), [41, 42, 44]);
  assert.equal(reviews(rows([done(41, undefined, 1)], helpers), [record(7, 41)]).linked.length, 0);
});

test('the return state is used once, by the same student, after a desktop paper', () => {
  const {remember, recall} = load().DesktopTasks;
  const values = new Map();
  const store = {setItem: (k, v) => values.set(k, v), getItem: k => values.get(k) ?? null, removeItem: k => values.delete(k)};
  const origin = 'http://127.0.0.1:5010', from = origin + '/practice/desktop/reading/7/' + paper + '/2';
  const state = {owner: 'a', filter: 'resume', query: '剑雅', id: 7, scroll: 300, review: false};
  const attempt = (owner, referrer, change = {}) => {
    remember(store, {...state, ...change});
    const result = recall(store, owner, referrer, origin);
    assert.equal(values.size, 0);
    return result;
  };
  assert.deepEqual(plain(attempt('a', from)), state);
  assert.equal(recall(store, 'a', from, origin), null);
  for (const [owner, referrer, change] of [['b', from], ['', from, {owner: ''}], ['a', origin + '/login'], ['a', ''], ['a', origin + '/practice/desktop/'],
    ['a', 'http://127.0.0.1:9/practice/desktop/reading/7'], ['a', from, {filter: 'constructor'}], ['a', from, {id: '7'}]])
    assert.equal(attempt(owner, referrer, change), null);
  values.set('desk-return', '{broken');
  assert.equal(recall(store, 'a', from, origin), null);
});

function desk(tasks, records = [], shown = tasks) {
  const window = load();
  const view = window.PracticeDeskV2({tasks, recent: records, records, history: [], today: TODAY, readOnly: true, desktopWords: true,
    selection: {available: shown, free: [], next: shown[0]}, track: () => '#', html: v => String(v ?? ''), icon: () => '', symbol: () => '',
    heading: t => t.title, part: (k, n) => 'Passage ' + n});
  return view.home([]);
}
test('the desk lists every task once and keeps both twins in the review area', () => {
  const tasks = [reading(1), done(41, 7, 1), done(42, 8, 0), {...reading(5, {date: '2026-12-23', can_start: false}), desktop_reading: undefined}];
  const page = desk(tasks, [record(8, 42, {wrong: 2, correct: 0}), record(7, 41)], [tasks[0]]);
  const [list, reviews] = page.split('id="deskReviews"');
  for (const id of [1, 5, 41, 42]) assert.equal(list.split(`class="practice-task task" data-task-id="${id}"`).length, 2, id);
  assert.match(list, /practiceOther[^]*data-task-id="5"/);
  for (const id of [41, 42]) assert.match(reviews, new RegExp(`href="/practice/desktop/reading/${id}/${paper}/2"`));
  assert.doesNotMatch(desk([], []), /taskSearch/);
  assert.match(desk([], []), /暂无待办任务/);
});

test('word tasks are named by what they are, not by who assigned them', () => {
  const word = {id: 3, title: '第 1 单元', category: '词汇', source_label: '老师布置', status: 'pending', can_start: true, date: TODAY, desktop_words: true};
  const page = desk([word]);
  assert.match(page, /开始单词/);
  assert.doesNotMatch(page, /开始老师布置/);
});

test('more than three reviews stay reachable, perfect papers need none', () => {
  const tasks = [1, 2, 3, 4, 5].map(n => done(n, 10 + n, 1)).concat(done(6, 16, 2));
  const reviews = desk(tasks, tasks.map(t => record(10 + t.id, t.id, t.id === 6 ? {wrong: 0, correct: 2} : {}))).split('id="deskReviews"')[1];
  const [first, more] = reviews.split('id="moreReviews"');
  const count = part => part.match(/class="task review-row"/g).length;
  assert.deepEqual([count(first), count(more)], [3, 2]);
  assert.match(more, /<small>2 项<\/small>/);
  assert.doesNotMatch(reviews, /data-task-id="6"/);
});
