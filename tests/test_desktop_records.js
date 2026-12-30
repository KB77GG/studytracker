'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');

const preview = 'sage-preview://local/practice/desktop/';
const today = '2026-12-26';
const word = {id: 3, title: '海港与花园', category: '词汇', desktop_words: true,
  date: today, status: 'done', note: '首答正确 99/99', desktop_word_score: {correct: 5, total: 6},
  desktop_daily_score: {correct: 2, total: 3}};
const reading = {material: 'ielts11_test1_reading', scope: 2, attempt: 17, correct: 1, total: 2};
const read = (id, fields = {}) => ({id, date: today, title: '同一篇', status: 'done',
  desktop_reading: {...reading, ...fields}});
const listen = {id: 2, date: today, title: '一段听力', status: 'done',
  desktop_listening: {material: 'ielts17_test1', scope: 1, attempt: 18, correct: 0, total: 6}};
const recent = {...reading, kind: 'reading', task: 1, id: 17, wrong: 1, title: '最近提交'};
const page = (href = preview, owner = 'offline') => {
  const window = {PracticeAccount: {owner}}, location = new URL(href);
  const document = {getElementById: () => ({})};
  for (const name of ['desktop_desk', 'desktop_records', 'desktop_tasks', 'desk_v2']) {
    const file = require.resolve('../static/js/' + name + '.js');
    runInNewContext(readFileSync(file, 'utf8'), {window, document, URL, location});
  }
  return window;
};
function render(tasks, records = [], {window = page(), desktopWords = true} = {}) {
  const view = window.PracticeDeskV2({tasks, records, recent: [], history: [], today,
    readOnly: true, desktopWords, selection: {available: [], free: []}, track: () => '#',
    html: v => String(v ?? '').replaceAll('<', '&lt;').replaceAll('"', '&quot;'),
    icon: () => '', symbol: () => '', heading: t => t.title, part: () => ''});
  return view.home().split('id="recordBook"')[1];
}
const text = value => value.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
const totals = html => [...html.matchAll(/<dd>(.*?)<\/dd>/g)].map(m => text(m[1]));
const links = html => [...html.matchAll(/<a class="task review-row" data-task-id="(\d+)" href="([^"]+)"/g)]
  .map(m => [Number(m[1]), m[2]]);

test('subject totals add valid points and denominators once, including blanks, partial credit and perfect papers', () => {
  const tasks = [read(1), read(1), read(4, {attempt: 19, correct: 7, total: 7}), listen,
    {...listen, id: 5, desktop_listening: {...listen.desktop_listening, attempt: 20, correct: 1.5, total: 3}}, word];
  const blank = {...listen.desktop_listening, task: 2, id: 18, kind: 'listening', wrong: 0};
  const html = render(tasks, [recent, recent, blank]);
  assert.deepEqual(totals(html), ['1.5 / 9', '8 / 9', '5 / 6']);
  assert.deepEqual(links(html).map(r => r[0]), [1, 4, 2, 5, 3]);
  assert.match(text(html), /全部 5 需复盘 4/);
  assert.match(text(html), /得分 0 \/ 6 听力复盘/);
  assert.match(text(html), /答对 7 \/ 7 · 满分 精读复盘/);
  assert.equal(html.match(/答错/g).length, 1);
  assert.doesNotMatch(html, /99\/99|总分|平均分/);
  assert.match(html, /id="moreReviews"/);
});

test('only task and receipt pairs link, with distinct ids, score-only actions and read-only history', () => {
  const older = {...recent, id: 12, title: '旧记录', url: 'https://invalid.example/'};
  const twin = read(4, {attempt: 19, correct: 0, score_only: true});
  const html = render([read(1), twin, word], [recent, older, older]);
  assert.deepEqual(links(html), [
    [1, '/practice/desktop/reading/1/ielts11_test1_reading/2'],
    [4, '/practice/desktop/reading/4/ielts11_test1_reading/2'],
    [3, '/practice/desktop/words/tasks/3'],
  ]);
  assert.match(text(html), /作业 #1.*答对 1 \/ 2.*精读复盘.*作业 #4.*答对 0 \/ 2.*查看回执.*查看学习回执/);
  assert.match(text(html), /其他练习记录.*仅供查看.*旧记录/);
  assert.doesNotMatch(html.split('id="recordOther"')[1], /href|data-task-id/);
  assert.equal(text(html).match(/旧记录/g).length, 1);
  assert.deepEqual(totals(html), ['—', '1 / 4', '5 / 6']);
});

test('stale, ambiguous or mismatched archive rows cannot supply a wrong count or a score', () => {
  for (const change of [{task: 4}, {scope: '2'}, {material: 'other'}, {kind: 'listening'},
    {correct: 0}, {total: 3}, {wrong: 2}, {wrong: true}, {id: 33}]) {
    const html = render([read(1)], [{...recent, ...change}]);
    assert.doesNotMatch(html, /答错/);
    assert.deepEqual(totals(html), ['—', '1 / 2', '—']);
  }
  assert.doesNotMatch(render([read(1)], [recent, {...recent, wrong: 0}]), /答错/);
  assert.doesNotMatch(render([read(1, {correct: 0})], []), /答错/);
});

test('conflicts and invalid assignments fail closed, valid repeated tasks collapse', () => {
  const bad = [
    [read(1), read(1, {attempt: 18})], [read(1), read(2)],
    [read(1), {...read(1), status: 'pending'}], [{...read(1), desktop_listening: listen.desktop_listening}],
    [{...listen, desktop_words: true}], [read('1')], [read(0)], [read(1e15)],
    [read(1, {scope: 5})], [read(1, {material: 'unlisted'})], [read(1, {attempt: '17'})],
    [{...read(1), status: 'submitted'}], [{...word, desktop_words: 1}], [{...word, category: '其他'}],
    [read(1, {correct: false})], [read(1, {correct: 1.5})], [read(1, {correct: -1})],
    [read(1, {correct: 3})], [read(1, {total: 0})], [read(1, {correct: NaN})], [read(1, {total: Infinity})]
  ];
  for (const tasks of bad) {
    const html = render(tasks);
    assert.deepEqual(links(html), []);
    assert.deepEqual(totals(html), ['—', '—', '—']);
  }
  assert.equal(links(render([read(1), read(1)])).length, 1);
});

test('a due batch has no bearing on homework even with no finished assignments and cannot appear on the web', () => {
  const pending = {...word, status: 'pending', can_start: true};
  const html = render([pending]);
  assert.deepEqual(links(html), []);
  assert.deepEqual(totals(html), ['—', '—', '—']);
  assert.match(text(html), /暂无作业成绩.*今日复习 · 首答 2 \/ 3 不计入作业/);
  assert.doesNotMatch(render([word], [], {desktopWords: false}), /dailyScore|查看学习回执/);
  for (const window of [page(preview, 'other'), page('https://local/practice/desktop/'),
    page(preview.replace('local', 'remote'))]) assert.doesNotMatch(render([word], [], {window}), /dailyScore/);
});

test('a missing or malformed word score leaves only its receipt, and no full mark is invented', () => {
  for (const value of [null, {}, {correct: '5', total: 6}, {correct: 1.5, total: 2},
    {correct: 0, total: 0}, {correct: true, total: 2}, {correct: 9, total: 4}]) {
    const html = render([{...word, desktop_word_score: value}]);
    assert.deepEqual(totals(html), ['—', '—', '—']);
    assert.match(text(html), /需复盘 0.*成绩见回执.*查看学习回执/);
    assert.doesNotMatch(html, /满分|99\/99/);
  }
  const html = render([{...word, desktop_word_score: {correct: 6, total: 6}}]);
  assert.match(text(html), /均满分.*需复盘 0/);
});

const now = 2e12;
const note = {id: 1, owner: 'offline', review: true, filter: 'done', query: '海港与花园',
  recordFilter: 'review', scroll: 170, path: '/practice/desktop/reading/1/ielts11_test1_reading/2', attempt: 17};
function restored({href = preview, owner = 'offline', from = '', change = {}, age = 0, task = read(1)} = {}) {
  const {remember, recall} = page(href, owner).DesktopTasks;
  const values = new Map();
  const store = {setItem: (k, v) => values.set(k, v), getItem: k => values.get(k), removeItem: k => values.delete(k)};
  const state = {...note, ...change};
  const rows = new Map([[task.id, {t: task, link: task.desktop_words ? '/practice/desktop/words/tasks/3' : note.path, state: task.status}]]);
  remember(store, state, now);
  const restore = () => recall(store, owner, from, new URL(href).origin, now + age, rows);
  const result = restore();
  assert.equal(values.size, 0);
  assert.equal(restore(), null);
  return result && JSON.parse(JSON.stringify(result));
}

test('no-referrer recovery is one-shot, bound to the exact preview desk, owner, path, id and receipt', () => {
  assert.deepEqual(restored(), {...note, at: now});
  assert.equal(restored({task: word, change: {id: 3, attempt: null, path: '/practice/desktop/words/tasks/3'}}).id, 3);
  assert.equal(restored({change: {review: false, attempt: null}}).id, 1);
  for (const opts of [{owner: 'other'}, {owner: 'other', change: {owner: 'other'}}, {change: {id: 3}},
    {change: {attempt: 90}}, {change: {attempt: null}}, {task: read(1, {attempt: 90})},
    {change: {path: note.path.replace('/1/', '/2/')}}, {age: -1}, {age: 43200001},
    {from: 'https://local/other'}, {href: preview + '?extra'}, {href: preview + 'logout'},
    {href: preview.replace('local', 'local.test')}, {href: preview.replace('local', 'local:8888')},
    {href: preview.replace('sage-preview', 'http')}, {href: preview.replace('sage-preview', 'https')}])
    assert.equal(restored(opts), null, JSON.stringify(opts));
});

test('ordinary desktop returns still require an exact same-origin referrer', () => {
  const href = 'http://127.0.0.1:52410/practice/desktop/', from = new URL(href).origin + note.path;
  assert.deepEqual(restored({href, from}), {...note, at: now});
  for (const wrong of ['', 'not a URL', from.replace('52410', '52411'), from + '/submit'])
    assert.equal(restored({href, from: wrong}), null);
});
