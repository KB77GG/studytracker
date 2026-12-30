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
  assert.equal(classify({status: 'pending', draft: {count: 0, unconfirmed: true}}, '/x'), 'resume');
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

const origin = 'http://127.0.0.1:5010', HOUR = 3600000;
function storage(values = new Map()) {
  return {values, setItem: (k, v) => values.set(k, v), getItem: k => values.get(k) ?? null, removeItem: k => values.delete(k)};
}
test('the return state is used once, by the same student, for the paper which was opened', () => {
  const {remember, recall} = load().DesktopTasks;
  const store = storage(), {values} = store, now = 1e12;
  const path = '/practice/desktop/reading/7/' + paper + '/2', from = origin + path;
  const state = {owner: 'a', path, filter: 'resume', query: '剑雅', id: 7, attempt: null, scroll: 300, review: false};
  const attempt = (owner, referrer, change = {}, later = 0) => {
    assert.equal(remember(store, {...state, ...change}, now), true);
    const result = recall(store, owner, referrer, origin, now + later);
    assert.equal(values.size, 0);
    return result;
  };
  assert.deepEqual(plain(attempt('a', from)), {...state, at: now});
  assert.equal(recall(store, 'a', from, origin, now), null);
  for (const [owner, referrer, change, later] of [['b', from], ['', from, {owner: ''}], ['a', origin + '/login'], ['a', ''], ['a', origin + '/practice/desktop/'],
    ['a', 'http://127.0.0.1:9' + path], ['a', from, {filter: 'constructor'}], ['a', from, {id: '7'}],
    // Another assignment, another paper and another subject of the same student.
    ['a', from.replace('/7/', '/8/')], ['a', from.replace('test1', 'test2')], ['a', origin + '/practice/desktop/words/tasks/7'],
    ['a', from, {path: undefined}], ['a', from, {}, 13 * HOUR], ['a', from, {}, -HOUR]])
    assert.equal(attempt(owner, referrer, change, later), null);
  for (const broken of ['{broken', 'null', '7', '[]', '""']) {
    values.set('desk-return', broken);
    assert.equal(recall(store, 'a', from, origin), null);
    assert.equal(values.size, 0, broken);
  }
  // A note which cannot be written leaves no older one behind.
  values.set('desk-return', 'older');
  assert.equal(remember({...store, setItem() { throw Error('full'); }}, state), false);
  assert.equal(values.size, 0);
});

test('review links need a receipt, and the main button names its assignment', () => {
  const link = fields => load().PracticeDeskV2({tasks: [], recent: [], history: [], today: TODAY, readOnly: true, desktopWords: true,
    selection: {available: [], free: [], next: {...done(7, 9, 1), ...fields}}, track: () => '#', html: v => String(v ?? ''), icon: () => '',
    symbol: () => '', heading: t => t.title, part: (k, n) => 'Passage ' + n}).home([]);
  assert.match(link({}), /id="heroGo" data-task-id="7" href="\/practice\/desktop\/reading\/7\//);
  for (const attempt of [undefined, null, '9', 0, -1])
    assert.doesNotMatch(link({can_start: true, desktop_reading: {material: paper, scope: 2, attempt}}), /heroGo/);
});

// Only what mount() uses: rows inside two foldable sections and the review area.
function board(tasks, saved, referrer, store = storage()) {
  const window = load(), log = [];
  if (saved) store.setItem('desk-return', JSON.stringify({owner: 'a', filter: 'all', query: '', scroll: 0, review: false, attempt: null, at: Date.now(), ...saved}));
  const location = {origin};
  const node = (fields = {}) => {
    const listeners = {};
    return {hidden: false, value: '', textContent: '', dataset: {}, listeners, classList: {toggle() {}}, setAttribute() {}, scrollIntoView() {},
      append(...items) { this.children = items; }, addEventListener(name, fn) { listeners[name] = fn; },
      focus() { log.push(this); }, getBoundingClientRect: () => ({top: 0, bottom: 10}), querySelectorAll: () => [], closest: () => null, matches: () => false, ...fields};
  };
  const context = {window, URL, location, scrollY: 40, innerHeight: 800, scrollTo() {}, document: {createElement: () => node(), referrer}};
  runInNewContext(read('desktop_tasks'), context);
  const helpers = {link: t => t.status === 'done' ? t.desktop_reading.attempt && '/practice/desktop/reading/' + t.id + '/' + paper + '/2'
    : t.can_start ? '/practice/desktop/reading/' + t.id + '/' + paper + '/2' : '', name: t => t.title, meta: () => ''};
  const older = node({open: false}), rowsOf = area => tasks.filter(t => area === 'tasks' || t.status === 'done').map(t => {
    const href = helpers.link(t);
    const row = node({area, dataset: {taskId: String(t.id)}, tabIndex: href ? 0 : undefined});
    row.matches = css => css === 'a' && !!href;
    row.closest = css => css === 'details' ? t.old && area === 'tasks' ? older : null : css === '#deskReviews' ? area === 'reviews' : css === 'a[data-task-id]' ? href && row : null;
    return row;
  });
  const lists = {'#taskResults': rowsOf('tasks'), '#deskReviews': rowsOf('reviews')};
  older.querySelector = () => lists['#taskResults'].find(r => !r.hidden && r.closest('details'));
  const parts = {'#taskSearch': node(), '#taskClear': node(), '#taskMoved': node({hidden: true}), '#taskTools': node(), '#taskCount': node(), '#taskNone': node(),
    '#practiceAssignedTasks': node(), '#taskResults': node({querySelectorAll: css => css === 'details' ? [older] : lists['#taskResults']})};
  const root = node({querySelector(css) {
    const [, area, id] = /^(#\w+) \[data-task-id="(\d+)"\]:not\(\[hidden\]\)$/.exec(css) || [];
    return area ? lists[area].find(r => r.dataset.taskId === id && !r.hidden) ?? null : parts[css] ?? null;
  }});
  const unit = window.DesktopTasks.create({tasks, shown: tasks.filter(t => !t.old), records: [], today: TODAY, helpers, taskRow: () => '', reviewRow: () => '', html: String, icon: () => ''});
  unit.mount(root, {owner: 'a', store, referrer});
  return {parts, lists, older, store, focused: () => log.at(-1), click(row) {
    let stopped = false;
    root.listeners.click({target: row, preventDefault() { stopped = true; }});
    return stopped;
  }};
}
const from = id => ({id, path: '/practice/desktop/reading/' + id + '/' + paper + '/2'});

test('coming back finds the row, also when it is folded or can no longer be opened', () => {
  const at = id => origin + from(id).path;
  const open = [reading(1), reading(2, {old: true}), {...done(3, 9, 1), old: true}];
  for (const t of open) {
    const page = board(open, from(t.id), at(t.id));
    assert.equal(page.focused().dataset.taskId, String(t.id));
    assert.equal(page.older.open, !!t.old);
    assert.equal(page.parts['#taskMoved'].hidden, true);
  }
  // Handed in elsewhere, waiting for the teacher, past its date, or a paper without a receipt.
  for (const now of [{status: 'submitted', can_start: false}, {can_start: false}, {status: 'done', desktop_reading: {material: paper, scope: 2}}]) {
    const page = board([reading(1), reading(2, {old: true, ...now})], from(2), at(2));
    const node = page.focused();
    assert.deepEqual([node.dataset.taskId, node.tabIndex, page.older.open], ['2', -1, true]);
    assert.match(page.parts['#taskMoved'].textContent, /现在是“(待批改|其他|已完成)”/);
    assert.equal(page.parts['#taskMoved'].hidden, false);
    // Outside the chosen filter: explained first, and one press shows the same row.
    const filtered = board([reading(1), reading(2, {old: true, ...now})], {...from(2), filter: 'ready'}, at(2));
    assert.equal(filtered.focused(), filtered.parts['#taskSearch']);
    filtered.parts['#taskMoved'].children[0].onclick();
    assert.equal(filtered.focused().dataset.taskId, '2');
  }
  // Another assignment of the same student does not restore this one.
  assert.equal(board(open, from(1), at(2)).focused(), undefined);
});

test('opening a paper notes where it came from, and a review never opens without its receipt', () => {
  const tasks = [reading(1), done(3, 9, 1)];
  const page = board(tasks), note = () => JSON.parse(page.store.getItem('desk-return'));
  const [ready, finished] = page.lists['#taskResults'], [review] = page.lists['#deskReviews'];
  assert.equal(page.click(ready), false);
  assert.deepEqual([note().id, note().path, note().attempt, note().review], [1, from(1).path, null, false]);
  for (const [row, area] of [[finished, false], [review, true]]) {
    assert.equal(page.click(row), false);
    assert.deepEqual([note().id, note().path, note().attempt, note().review], [3, from(3).path, 9, area]);
  }
  // The main button may open a task which the chosen filter hides. Its row is found again anyway.
  page.parts['#taskTools'].listeners.click({target: {closest: () => ({dataset: {filter: 'done'}})}});
  assert.equal(ready.hidden, true);
  page.click(ready);
  assert.equal(note().filter, 'all');
  page.click(finished);
  assert.equal(note().filter, 'done');
  page.store.setItem = () => { throw Error('full'); };
  assert.equal(page.click(ready), false);
  assert.equal(page.click(review), true);
  assert.match(page.parts['#taskMoved'].textContent, /无法核对/);
  assert.equal(page.store.getItem('desk-return'), null);
});

// The receipt check inside a paper, with the note written by the desk itself.
function receiptPage(attempt, path = from(3).path) {
  const store = storage(), dialogs = [], calls = [], moves = [];
  load().DesktopTasks.remember(store, {owner: 'a', id: 3, path, attempt});
  const element = tag => ({tag, children: [], append(...items) { this.children.push(...items); }, showModal() { dialogs.push(this); }, close() {}});
  const window = {}, server = {latest: 9};
  const context = {window, sessionStorage: store, location: {pathname: from(3).path, replace: url => moves.push(url), reload: () => moves.push('reload')},
    document: {createElement: element, body: element('body'), querySelectorAll: () => []},
    fetch: async (url, options) => {
      const wanted = options.headers?.['X-Practice-Receipt'];
      calls.push(wanted);
      return {status: wanted && Number(wanted) !== server.latest ? 409 : 200};
    }};
  window.PracticeAccount = {owner:'a', request:context.fetch};
  runInNewContext(read('desktop_receipt'), context);
  const open = shown => window.DesktopReceipt.load('/x/submission', {read_only: true, receipt_attempt: shown});
  const press = label => dialogs.at(-1).children.find(b => b.textContent === label).onclick();
  return {window, store, dialogs, calls, moves, server, open, press};
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test('a review shows the receipt which was chosen, or says that there is a newer one', async () => {
  const same = receiptPage(9);
  assert.equal((await same.open(9)).status, 200);
  assert.deepEqual([same.calls, same.dialogs.length], [['9'], 0]);

  // Redone before the page opened: nothing is requested until the student decides.
  const before = receiptPage(7);
  const pending = before.open(9);
  await settle();
  assert.equal(before.calls.length, 0);
  assert.match(before.dialogs[0].children[1].textContent, /#7.*#9/);
  before.press('返回学习桌刷新');
  assert.deepEqual(before.moves, ['/practice/desktop/']);
  before.press('查看最新一次');
  assert.equal((await pending).status, 200);
  assert.deepEqual(before.calls, ['9']);
  assert.equal(before.window.DesktopReceipt.expected(before.store), 9);

  // Redone while the page was open: the server refuses, and the page gets no other round unasked.
  const during = receiptPage(9);
  during.server.latest = 12;
  let arrived = null;
  during.open(9).then(response => { arrived = response.status; });
  await settle();
  assert.deepEqual([arrived, during.dialogs.length, during.calls], [null, 1, ['9']]);
  // The page stays: it might not open again, when the app is paused or has to be updated.
  during.press('查看最新一次');
  await settle();
  assert.deepEqual([arrived, during.calls, during.moves], [200, ['9', undefined], []]);
  assert.equal(during.window.DesktopReceipt.expected(during.store), null);
  assert.equal((await during.open(12)).status, 200);

  // A note about another paper means nothing here. An open assignment is not a review.
  assert.equal((await receiptPage(7, from(4).path).open(9)).status, 200);
  const writable = receiptPage(null);
  await writable.window.DesktopReceipt.load('/x/submission', {read_only: false});
  assert.deepEqual(writable.calls, [undefined]);
});

test('the score-only page names the receipt it shows when another one was chosen', () => {
  const {window, store} = receiptPage(7);
  const node = {dataset: {receipt: '9'}, hidden: true};
  window.DesktopReceipt.label(node, store);
  assert.equal(node.hidden, false);
  assert.match(node.textContent, /#7.*#9/);
  const right = {dataset: {receipt: '7'}, hidden: true};
  window.DesktopReceipt.label(right, store);
  assert.equal(right.hidden, true);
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
