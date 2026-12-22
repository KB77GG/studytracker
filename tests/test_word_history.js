'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const script = fs.readFileSync(require.resolve('../static/js/desk_v2_word_history.js'), 'utf8');
const endpoint = '/api/practice/app/word-history?';
const turn = () => new Promise(resolve => setImmediate(resolve));
const task = (id, extra = {}) => ({
  task_id: id, title: '合成背词 ' + id, at: '2026-12-19 23:59',
  correct: 3, total: 4, accuracy: 75, retries: 1, missed: 1, ...extra
});
const records = (extra = {}) => ({
  ok: true, owner_key: 'one', kind: 'tasks', page: 1, pages: 1, total: 1, items: [task(42)],
  review: {active: false, due: 1, optional: false}, ...extra
});
const details = (extra = {}) => ({
  ok: true, owner_key: 'one', task_id: 42, page: 1, pages: 1, total: 1,
  items: [{word: 'mock', meaning: '模拟的', forgot: true, retry: true}], ...extra
});

// Stub just the preceding words mount and browser primitives. Even an aborted request
// can return JSON here, so late-result tests also exercise the client's own checks.
function desk({hash = '#words', style = true, marker = ' 1 ', enabled = true, original = true, owner = 'one'} = {}) {
  const requests = [], timers = new Set(), handlers = {}, ui = {};
  const account = {owner, stale: false, exits: 0, leaveDesk() { this.stale = true; this.exits++; }};
  const location = {hash};
  const element = (attrs = {}) => ({
    innerHTML: '', textContent: '', dataset: {}, isConnected: true,
    setAttribute(key, val) { this[key] = val; }, removeAttribute(key) { delete this[key]; },
    append(node) { node.parentElement = this; ui[node.id] = node; },
    remove() { this.isConnected = false; delete ui[this.id]; },
    focus() { ui.focused = this; }, scrollIntoView() { ui.scrolled = this; },
    querySelector(key) {
      const id = key.slice(1);
      assert.ok(this.innerHTML.includes('id="' + id + '"'), 'missing ' + id);
      return ui[id] = element({id});
    },
    querySelectorAll(key) {
      assert.equal(key, '[data-history-kind]');
      return ui.tabs = [...this.innerHTML.matchAll(/data-history-kind="(\w+)"/g)]
        .map(([, historyKind]) => element({dataset: {historyKind}}));
    },
    ...attrs
  });
  const tasks = element({innerHTML: 'original tasks and review'});
  const root = element({querySelector: key => key === '#wordsTasks' ? tasks : null});
  let starts = 0, closes = 0;
  const context = {
    owner, root, html: value => String(value).replaceAll('<', '&lt;').replaceAll('>', '&gt;'),
    icon: name => '<svg>' + name + '</svg>',
    get: (url, signal) => new Promise((reply, reject) => requests.push({url, signal, reply, reject}))
  };
  const stylesheet = {
    sheet: {},
    addEventListener(key, callback) { handlers['css-' + key] = callback; },
    removeEventListener(key, callback) {
      if (handlers['css-' + key] === callback) delete handlers['css-' + key];
    }
  };
  const env = {
    getComputedStyle: () => ({
      getPropertyValue: name => name === '--word-history-ready' && style ? marker : ''
    }),
    PracticeAccount: account, URLSearchParams, AbortController, location,
    document: {
      body: {hasAttribute: key => enabled && key === 'data-word-history-v2'},
      querySelector: key => style && key === '#wordHistoryStyle' ? stylesheet : null,
      createElement: () => element()
    },
    PracticeWordsV2: original ? arg => {
      assert.equal(arg, context);
      starts++;
      return () => closes++;
    } : undefined,
    addEventListener: (key, fn) => { handlers[key] = fn; },
    removeEventListener: (key, fn) => { if (handlers[key] === fn) delete handlers[key]; },
    setTimeout: (fn, ms) => { assert.equal(ms, 15000); timers.add(fn); return fn; },
    clearTimeout: fn => timers.delete(fn)
  };
  env.window = env;
  vm.runInNewContext(script, env);
  assert.equal(requests.length, 0);
  const close = env.PracticeWordsV2?.(context);
  const click = button => ui.wordHistory.onclick({target: {closest: () => button}});
  const row = id => {
    assert.ok(ui.wordHistoryList.innerHTML.includes('data-history-task="' + id + '"'));
    return element({dataset: {historyTask: String(id)}, parentElement: element()});
  };
  const page = (n, detail = false) => {
    const target = detail ? ui.wordHistoryDetail : ui.wordHistoryList;
    assert.ok(target.innerHTML.includes('data-' + (detail ? 'detail' : 'history') + '-page="' + n + '"'));
    click(element({dataset: {[detail ? 'detailPage' : 'historyPage']: String(n)}}));
  };
  return {
    ui, requests, timers, handlers, account, tasks, location, click, page, row,
    cssLoaded() { marker = '1'; handlers['css-load']?.(); },
    choose: kind => click(ui.tabs.find(b => b.dataset.historyKind === kind)),
    close() { close?.(); assert.equal(starts, +original); assert.equal(closes, starts); },
    timeout() { for (const fn of [...timers]) fn(); },
    async answer(data = records()) { requests.at(-1).reply(data); await turn(); },
    async fail() { requests.at(-1).reject(Error('synthetic outage')); await turn(); }
  };
}

test('missing assets, disabled flag and other routes leave the original mount alone', () => {
  for (const options of [{original: false}, {style: false}, {enabled: false}, {owner: ''},
    {hash: '#review'}, {hash: '#words-0'}, {hash: '#words-bad'}]) {
    const d = desk(options);
    assert.equal(d.requests.length, 0);
    assert.equal(d.ui.wordHistory, undefined);
    d.close();
  }
});

test('a stylesheet object without the applied readiness marker does not mount or fetch', () => {
  // A 404 with an empty body can leave link.sheet present in Chrome.
  for (const marker of ['', ' ', '0', 'true', '1.0']) {
    const d = desk({style: true, marker});
    assert.equal(d.requests.length, 0);
    assert.equal(d.ui.wordHistory, undefined);
    d.close();
  }
});

test('first history page is independent of notebook paging and never starts a review', async () => {
  const d = desk({hash: '#words-2'});
  const {wordHistoryList: list, wordReviewHint: hint, tabs} = d.ui;
  assert.equal(list.dataset.state, 'loading');
  assert.deepEqual(tabs.map(b => b.dataset.historyKind), ['tasks', 'reviews']);
  d.location.hash = '#words'; // notebook replaceState
  await d.answer();
  assert.deepEqual(d.requests.map(r => r.url), [endpoint + 'kind=tasks&page=1']);
  assert.equal(list.dataset.state, 'ready');
  assert.equal(list['aria-busy'], 'false');
  assert.match(list.innerHTML, /<time>2026-12-19 23:59<\/time>/);
  assert.match(list.innerHTML, /首答正确.*3 \/ 4 · 75%.*再测 1 次/);
  assert.match(list.innerHTML, /首答错 1 题/);
  assert.match(hint.innerHTML, /1 项到期.*开始复习.*新错词.*到期后/);
  assert.equal(d.tasks.innerHTML, 'original tasks and review');
  assert.equal(d.timers.size, 0);
});

test('active batches suppress placeholder counts, optional practice is distinct from due work', async () => {
  for (const [active, due, optional, message] of [
    [true, 1, false, /继续本批复习/], [true, 0, true, /继续本批复习/],
    [false, 0, true, /暂无到期.*自主巩固/], [false, 0, false, /暂无到期的复习/]
  ]) {
    const d = desk();
    await d.answer(records({items: [], total: 0, review: {active, due, optional}}));
    assert.equal(d.ui.wordHistoryList.dataset.state, 'ready');
    assert.match(d.ui.wordHistoryList.innerHTML, /暂无背词任务记录/);
    assert.match(d.ui.wordReviewHint.innerHTML, message);
    assert.doesNotMatch(d.ui.wordReviewHint.innerHTML, /\d|开始复习/);
  }
});

test('legacy scores preserve unknowns, zero scorable questions and unavailable detail', async () => {
  const d = desk();
  await d.answer(records({total: 3, items: [
    task(42, {correct: null, total: null, accuracy: null, retries: null, missed: null}),
    task(43, {correct: 0, total: 0, accuracy: 100, missed: 0}),
    task(44, {correct: 0, total: 0, accuracy: 0, missed: 0})
  ]}));
  const html = d.ui.wordHistoryList.innerHTML;
  assert.match(html, /首答成绩未记录.*再测次数未记录/);
  assert.equal((html.match(/本次无计分题/g) || []).length, 2);
  assert.doesNotMatch(html, /%|0 \/ 0|null|undefined|再测 0 次/);
  d.click(d.row(42));
  await d.answer(details({total: 0, items: []}));
  assert.match(d.ui.wordHistoryDetail.innerHTML, /暂无可查看的首答错词明细/);
  assert.doesNotMatch(d.ui.wordHistoryDetail.innerHTML, /全对|满分/);
});

test('expansion and detail paging preserve the initial score and show only known word fields', async () => {
  const d = desk();
  const long = 'test'.repeat(300);
  await d.answer(records({items: [task(42, {title: '<tag>' + long, missed: 11, total: 14, accuracy: 21.4})]}));
  const list = d.ui.wordHistoryList;
  assert.ok(list.innerHTML.includes('&lt;tag&gt;' + long));
  const button = d.row(42);
  d.click(button);
  assert.equal(button['aria-expanded'], 'true');
  assert.equal(d.requests[1].url, endpoint + 'task_id=42&page=1');
  await d.answer(details({pages: 2, total: 11, items: [
    {word: '<tag>' + long, meaning: '<script>', forgot: true, retry: true, note: 'private'},
    {word: '', meaning: '', forgot: false, retry: null},
    {word: 'test', meaning: long, forgot: false, retry: false}
  ]}));
  const detail = d.ui.wordHistoryDetail;
  assert.equal(detail.dataset.state, 'ready');
  for (const value of ['忘了', '再测答对', '再测答错', '暂无再测记录', '单词未记录', '暂无释义',
    '&lt;tag&gt;' + long, '&lt;script&gt;']) assert.ok(detail.innerHTML.includes(value), value);
  assert.doesNotMatch(detail.innerHTML, /<tag>|<script>|private/);
  d.page(2, true);
  assert.equal(d.ui.focused, detail);
  assert.equal(d.ui.scrolled, detail);
  assert.equal(d.requests[2].url, endpoint + 'task_id=42&page=2');
  await d.answer(details({page: 2, pages: 2, total: 11}));
  assert.match(detail.innerHTML, /mock/);
  assert.match(detail.innerHTML, /data-detail-page="3" disabled/);
  assert.match(list.innerHTML, /首答正确.*3 \/ 14/);
  d.click(button);
  assert.equal(button['aria-expanded'], 'false');
  assert.equal(d.ui.wordHistoryDetail, undefined);
});

test('changing kind drops expanded rows, paginates reviews and discards late results', async () => {
  const d = desk();
  const list = d.ui.wordHistoryList;
  await d.answer();
  d.click(d.row(42));
  d.choose('reviews');
  assert.equal(d.ui.wordHistoryDetail, undefined);
  assert.ok(d.requests[1].signal.aborted);
  assert.equal(d.requests[2].url, endpoint + 'kind=reviews&page=1');
  assert.deepEqual(d.ui.tabs.map(b => b['aria-pressed']), ['false', 'true']);
  await d.answer(records({kind: 'reviews', pages: 2, total: 6, items: [
    {at: '2026-12-20 13:30', correct: 0, total: 2}
  ]}));
  assert.match(list.innerHTML, /2026-12-20 13:30.*首答正确.*0 \/ 2/);
  assert.doesNotMatch(list.innerHTML, /再测|data-history-task/);
  d.page(2);
  assert.equal(d.ui.focused, list);
  assert.equal(d.requests[3].url, endpoint + 'kind=reviews&page=2');
  d.choose('tasks');
  assert.ok(d.requests[3].signal.aborted);
  assert.equal(d.requests[4].url, endpoint + 'kind=tasks&page=1');
  await d.answer();
  d.requests[1].reply(details({owner_key: 'two'}));
  d.requests[3].reply(records({kind: 'reviews', owner_key: 'two'}));
  await turn();
  assert.equal(d.account.exits, 0);
  assert.match(list.innerHTML, /合成背词/);
  assert.equal(d.location.hash, '#words');
});

test('opening another detail cancels the previous request, closing cancels in flight', async () => {
  const d = desk();
  await d.answer(records({items: [task(42), task(43)], total: 2}));
  const first = d.row(42), second = d.row(43);
  d.click(first);
  d.click(second);
  assert.equal(first['aria-expanded'], 'false');
  assert.ok(d.requests[1].signal.aborted);
  assert.equal(d.requests[2].url, endpoint + 'task_id=43&page=1');
  d.requests[1].reply(details({owner_key: 'two'}));
  await turn();
  assert.equal(d.ui.wordHistoryDetail.dataset.state, 'loading');
  d.click(second);
  assert.ok(d.requests[2].signal.aborted);
  d.requests[2].reply(details({owner_key: 'two'}));
  await turn();
  assert.equal(d.ui.wordHistoryDetail, undefined);
  assert.equal(d.account.exits, 0);
});

test('list and detail retry preserve the requested page after timeout and network failure', async () => {
  const d = desk();
  await d.answer(records({pages: 2, total: 6}));
  d.page(2);
  d.timeout();
  assert.ok(d.requests[1].signal.aborted);
  assert.equal(d.ui.wordHistoryList.dataset.state, 'error');
  d.ui.wordHistoryRetry.onclick();
  assert.equal(d.requests[2].url, endpoint + 'kind=tasks&page=2');
  d.requests[1].reply(records({owner_key: 'two'}));
  await d.answer(records({pages: 2, page: 2, total: 6}));
  d.click(d.row(42));
  await d.fail();
  assert.equal(d.ui.wordHistoryDetail.dataset.state, 'error');
  assert.equal(d.ui.wordHistoryList.dataset.state, 'ready');
  d.ui.wordDetailRetry.onclick();
  assert.equal(d.requests[4].url, endpoint + 'task_id=42&page=1');
  await d.answer(details());
  assert.equal(d.ui.wordHistoryDetail.dataset.state, 'ready');
  assert.equal(d.account.exits, 0);
  assert.equal(d.timers.size, 0);
});

test('mismatched owners leave the desk, stale, detached and navigated views ignore replies', async () => {
  for (const mode of ['list', 'detail', 'stale', 'owner', 'hash', 'detached']) {
    const d = desk();
    if (mode === 'detail') {
      await d.answer();
      d.click(d.row(42));
    }
    if (mode === 'stale') d.account.stale = true;
    if (mode === 'owner') d.account.owner = 'two';
    if (mode === 'hash') d.location.hash = '#review';
    if (mode === 'detached') d.ui.wordHistory.isConnected = false;
    const target = d.ui.wordHistoryDetail || d.ui.wordHistoryList;
    await d.answer((mode === 'detail' ? details : records)({owner_key: 'two'}));
    assert.equal(d.account.exits, mode === 'list' || mode === 'detail' ? 1 : 0);
    assert.doesNotMatch(target.innerHTML, /合成背词|mock/);
  }
});

test('page hide clears history, restoration reloads it once and route cleanup closes both modules', async () => {
  const d = desk();
  d.handlers.pageshow();
  assert.equal(d.requests.length, 1);
  await d.answer();
  d.click(d.row(42));
  const old = d.ui.wordHistoryDetail;
  d.handlers.pagehide();
  assert.equal(d.ui.wordHistory, undefined);
  assert.ok(d.requests[1].signal.aborted);
  d.handlers.pageshow();
  assert.equal(d.requests.length, 3);
  d.requests[1].reply(details());
  await turn();
  assert.doesNotMatch(old.innerHTML, /mock/);
  d.close();
  assert.ok(d.requests[2].signal.aborted);
  assert.equal(d.ui.wordHistory, undefined);
  assert.equal(d.timers.size, 0);
  assert.deepEqual(d.handlers, {});
  await d.answer(records({owner_key: 'two'}));
  assert.equal(d.account.exits, 0);
});

test('malformed, unowned or unrelated records never become a row or a review prompt', async () => {
  for (const extra of [
    {ok: false}, {owner_key: ''}, {page: 0}, {pages: -1}, {kind: 'reviews'}, {total: -1},
    {total: 6, items: Array(6).fill(task(42))}, {items: [task('42')]},
    {items: [task(42, {accuracy: 200})]}, {review: {due: 1, active: 'false', optional: false}}
  ]) {
    const d = desk();
    await d.answer(records(extra));
    assert.equal(d.ui.wordHistoryList.dataset.state, 'error');
    assert.doesNotMatch(d.ui.wordHistoryList.innerHTML, /合成背词/);
    assert.equal(d.ui.wordReviewHint.innerHTML, '');
  }
  for (const extra of [{task_id: 43}, {items: [{word: 'mock', forgot: false, retry: 1}]}]) {
    const d = desk();
    await d.answer();
    d.click(d.row(42));
    await d.answer(details(extra));
    assert.equal(d.ui.wordHistoryDetail.dataset.state, 'error');
    assert.doesNotMatch(d.ui.wordHistoryDetail.innerHTML, /mock/);
  }
});

test('a late stylesheet opens only one history view and cannot revive a closed view', () => {
  const d = desk({marker: ''});
  assert.equal(d.requests.length, 0);
  d.cssLoaded();
  d.handlers.pageshow();
  assert.equal(d.requests.length, 1);
  d.close();
  assert.equal(d.handlers['css-load'], undefined);
  const left = desk({marker: ''});
  left.close();
  left.cssLoaded();
  assert.equal(left.requests.length, 0);
});
