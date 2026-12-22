'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const turn = () => new Promise(resolve => setImmediate(resolve));
const api = '/api/practice/app/words';
const origin = 'https://desk.invalid';
const task = (id, extra = {}) => ({
  id, category: '词汇', status: 'pending', task_date_state: 'today', date: '2026-12-20',
  title: '练习 ' + id, source_label: '阅读词汇', can_start: true, can_write: true,
  url: '/practice/vocabulary/tasks/' + id, ...extra
});
const response = (extra = {}) => ({
  owner_key: 'one', page: 1, pages: 1, total: 1, filtered: 1, review_enabled: true,
  words: [{word: 'revision', meaning: '复习', source: 'reading'}], ...extra
});

// Run the actual task partition, desk bootstrap, hash router, track and words client.
// Only the surrounding UI and HTTP responses are simulated. A pending request may
// answer even after abort, as it can when the JSON conversion is already in flight.
async function desk({hash = '#words', tasks = [], skip = '', disabled = []} = {}) {
  const flags = new Set(['app-window', 'desk-v2', 'library-v2', 'words-v2', 'words-tasks']);
  for (const key of disabled) flags.delete(key);
  const listeners = {}, timers = new Map(), requests = [], calls = [];
  const location = new URL('/practice/app/' + hash, origin);
  const account = {owner: 'one', stale: false, left: 0, leaveDesk() { this.left++; this.stale = true; }};
  const ui = {};
  const node = (attrs = {}) => ({
    value: '', innerHTML: '', textContent: '', dataset: {}, isConnected: true,
    setAttribute(key, value) { this[key] = value; }, getAttribute(key) { return this[key]; },
    focus() { ui.focused = this; }, scrollIntoView() { ui.scrolled = this; },
    replaceChildren() { this.innerHTML = ''; }, ...attrs
  });
  const root = node({
    dispatchEvent() {},
    querySelector(selector) {
      assert.equal(selector, '#wordsHub');
      assert.ok(this.innerHTML.includes('id="wordsHub"'));
      const filters = [...this.innerHTML.matchAll(/data-word-source="(\w+)"/g)]
        .map(([, wordSource]) => node({dataset: {wordSource}}));
      const links = [...this.innerHTML.matchAll(/<a class="wh-task"[^>]+href="([^"]+)"/g)]
        .map(([, href]) => ({href: new URL(href.replaceAll('&amp;', '&'), origin).href}));
      ui.filters = filters;
      ui.links = links;
      for (const [, id] of this.innerHTML.matchAll(/id="(words\w+)"/g)) ui[id] = node();
      ui.wordsSources.querySelectorAll = () => filters;
      ui.wordsHub.querySelectorAll = () => links;
      ui.wordsHub.querySelector = key => {
        if (key === '#wordsRetry' && ui.wordsResults.innerHTML.includes('id="wordsRetry"')) {
          ui.wordsRetry = node();
        }
        assert.ok(ui[key.slice(1)], 'missing UI element ' + key);
        return ui[key.slice(1)];
      };
      return ui.wordsHub;
    }
  });
  Object.defineProperty(root, 'firstElementChild', {get: () => node()});
  const title = node();
  const document = {
    body: {dataset: {subject: ''}, hasAttribute: key => flags.has(key.slice(5))},
    querySelector: selector => selector === '#content' ? root : title, querySelectorAll: () => []
  };
  const context = vm.createContext({
    URL, URLSearchParams, AbortController, Event, location, document, PracticeAccount: account,
    PracticeDeskV2: () => ({home: () => 'home'}),
    PracticeLibraryV2: {route() { title.textContent = 'home'; return false; }, returnPath() {}},
    history: {replaceState(_state, _title, value) { location.hash = value; }},
    addEventListener(type, listener) { listeners[type] = listener; },
    setTimeout(fn, ms) { timers.set(fn, ms); return fn; },
    clearTimeout(key) { timers.delete(key); },
    async fetch(url, options) {
      calls.push({url, options});
      if (url.startsWith(api + '?')) {
        return new Promise((resolve, reject) => requests.push({
          url, signal: options.signal, reject,
          reply(data = response()) { resolve({ok: true, json: () => data}); }
        }));
      }
      const data = url === '/api/practice/tasks' ? {groups: {teacher: tasks}}
        : url.startsWith('/api/practice/saved-words?') ? {words: [{word: 'legacy'}]}
        : {records: [], sessions: []};
      return {ok: true, json: () => data};
    }
  });
  context.window = context;
  for (const name of ['practice_task_lists', 'desk_v2_words', 'desk']) {
    if (name !== skip) vm.runInContext(fs.readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8'),
      context, {filename: name + '.js'});
  }
  await turn();
  const select = key => ui.filters.find(f => f.dataset.wordSource === key).onclick();
  const click = (id, page) => ui.wordsResults.onclick({
    target: {closest: () => ({id, dataset: {wordPage: page}})}
  });
  return {
    root, ui, title, account, calls, location, requests, select, click,
    route(to) { location.hash = to; listeners.hashchange(); },
    tick(ms) {
      for (const [fn, wait] of [...timers]) if (ms === wait) { timers.delete(fn); fn(); }
    }
  };
}

test('desk waits for the words route and cancels loads on exit or re-entry', async () => {
  const d = await desk({hash: ''});
  assert.equal(d.root.innerHTML, 'home');
  assert.equal(d.requests.length, 0);
  d.route('#words-2');
  assert.equal(d.title.textContent, '词汇中心');
  assert.equal(d.requests[0].url, api + '?page=2&source=all');
  const old = d.ui.wordsResults;
  d.route('#settings');
  assert.ok(d.requests[0].signal.aborted);
  d.requests[0].reply(response({owner_key: 'different'}));
  await turn();
  assert.equal(d.account.left, 0);
  assert.equal(old.innerHTML, '');
  assert.match(d.root.innerHTML, /设置/);
  d.route('#words');
  assert.equal(d.requests[1].url, api + '?page=1&source=all');
  d.requests[1].reply();
  await turn();
  assert.match(d.ui.wordsResults.innerHTML, /revision/);
  assert.equal(d.calls.length, 6); // four original requests and two on-demand pages
  for (const {url, options} of d.calls) {
    assert.ok(url.startsWith('/api/practice/'));
    assert.equal(options.cache, 'no-store');
    assert.equal(options.method ?? 'GET', 'GET');
    assert.equal(options.body, undefined);
  }
});

test('older desks, disabled pilot or unavailable scripts keep legacy saved words and page links', async () => {
  for (const opt of [{skip: 'desk_v2_words'}, {skip: 'practice_task_lists'},
    ...['app-window', 'desk-v2', 'library-v2', 'words-v2'].map(key => ({disabled: [key]}))]) {
    const d = await desk({hash: '#words-2', ...opt});
    assert.equal(d.requests.length, 0);
    assert.equal(d.calls.at(-1).url, '/api/practice/saved-words?page=2');
    assert.match(d.root.innerHTML, /legacy/);
    assert.match(d.root.innerHTML, /href="#words-1"/);
  }
});

test('only open vocabulary assignments link to the original task via track; retain date gates and real percentages', async () => {
  const tasks = [
    task(1, {category: '阅读', title: 'wrong category'}),
    task(2, {completion_rate: 0, assigned_group: 'teacher'}), task(3, {status: 'in_progress', completion_rate: 4.5,
      assigned_group: 'assistant',
      date: '2026-12-19', is_grace_period: true, availability_label: '宽限期内·03:00 截止',
      title: '<练习>', note: '<i>text</i>'}),
    task(4, {task_date_state: 'future'}), task(5, {task_date_state: 'expired'}),
    task(6, {can_start: false, read_only: true, task_date_state: 'completed',
      status: 'done', accuracy: 92.1, completion_rate: 100}),
    task(7, {status: 'submitted'}), task(8, {can_start: false}), task(9, {can_write: false}),
    task(10, {url: '/practice/vocabulary/tasks/11'}), task(11, {url: 'https://else.invalid/'}),
    task(12, {url: null}), task(13, {url: '/practice/vocabulary/tasks/13?extra=1'}),
    task(14, {read_only: true, completion_rate: 105}), task(15, {can_start: undefined})
  ];
  const d = await desk({tasks, hash: '#words-2'});
  const html = d.root.innerHTML;
  assert.doesNotMatch(html, /wrong category|105%|null%|undefined%|else\.invalid|<练习>|<i>text/);
  assert.match(html, /老师布置 · 阅读词汇/);
  assert.match(html, /助教布置 · 阅读词汇/);
  assert.match(html, /已提交与已完成<span>2<\/span>/);
  assert.match(html, /暂不可用<span>8<\/span>/);
  for (const text of ['&lt;练习&gt;', '&lt;i&gt;text', '宽限期内·03:00 截止', '2026-12-19', '开始学习', '继续学习',
    '完成率 4.5%', '完成率 0%', '正确率 92.1%', '已完成', '已提交，待批改', '尚未开放', '已截止']) assert.ok(html.includes(text), text);
  assert.equal(d.ui.links.length, 2);
  for (const [index, link] of d.ui.links.entries()) {
    const url = new URL(link.href);
    assert.equal(url.origin, origin);
    assert.equal(url.pathname, '/practice/vocabulary/tasks/' + [3, 2][index]);
    assert.equal(url.searchParams.get('practice_source'), 'practice_library');
    assert.equal(url.searchParams.get('practice_return'), '/practice/app/#words-2');
  }
  d.requests[0].reply();
  await turn();
  assert.equal(new URL(d.ui.links[0].href).searchParams.get('practice_return'), '/practice/app/#words');
});

test('legacy vocabulary switch controls tasks and daily review independently of notebook access', async () => {
  const off = await desk({tasks: [task(1)], disabled: ['words-tasks']});
  off.requests[0].reply(response({review_enabled: false}));
  await turn();
  assert.doesNotMatch(off.root.innerHTML, /wordsTasks|wordsReview|practice\/vocabulary/);
  assert.match(off.ui.wordsResults.innerHTML, /revision/);

  const on = await desk();
  assert.match(on.root.innerHTML, /暂无可学习的词汇任务/);
  assert.equal(on.ui.wordsReview.innerHTML, '');
  on.requests[0].reply(response({total: 0, filtered: 0, words: []}));
  await turn();
  const href = on.ui.wordsReview.innerHTML.match(/href="([^"]+)"/)[1];
  assert.equal(href, '/practice/vocabulary/review?return_to=%2Fpractice%2Fapp%2F%23words');
  assert.equal(new URL(href, origin).searchParams.get('return_to'), '/practice/app/#words');
  assert.match(on.ui.wordsResults.innerHTML, /href="#review"/);
  on.select('listening');
  on.requests[1].reply(response({review_enabled: false}));
  await turn();
  assert.equal(on.ui.wordsReview.innerHTML, '');
  assert.equal(on.ui.wordsTasks.hidden, true);
});

test('display only the word, meaning and known source, including long words and blank glosses', async () => {
  const d = await desk();
  const long = 'phrase'.repeat(80);
  d.requests[0].reply(response({total: 3, filtered: 3, words: [
    {word: '<a>&', meaning: null, source: 'listening', note: 'hidden note'},
    {word: long, meaning: '  ', source: 'other', source_ref: 'hidden ref'},
    {word: 'reading', meaning: '<script>alert(1)</script>', source: 'reading'}
  ]}));
  await turn();
  const html = d.ui.wordsResults.innerHTML;
  assert.equal(d.ui.wordsTotal.textContent, '共 3 个');
  assert.equal((html.match(/暂无释义/g) || []).length, 2);
  for (const text of [long, '&lt;a&gt;&amp;', '&lt;script&gt;', '听力', '阅读', '其他']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /hidden note|hidden ref|<script>|data-word-page/);
  assert.deepEqual(d.ui.filters.map(f => f.dataset.wordSource), ['all', 'listening', 'reading', 'other']);
});

test('typing cancels older HTTP results, respects IME composition and never stores search terms in the URL', async () => {
  const d = await desk({hash: '#words-2', tasks: [task(1)]});
  const {wordsSearch: input, wordsForm: form, wordsClear: clear} = d.ui;
  input.oncompositionstart();
  input.value = '中';
  input.oninput();
  d.tick(300);
  assert.equal(d.requests.length, 1);
  input.value = '  中文 & a+b %  ';
  input.oncompositionend();
  d.tick(300);
  assert.equal(d.requests.length, 2);
  assert.ok(d.requests[0].signal.aborted);
  assert.equal(new URL(d.requests[1].url, origin).searchParams.get('q'), '中文 & a+b %');
  d.requests[1].reply(response({total: 52}));
  d.requests[0].reply(response({owner_key: 'stale'}));
  await turn();
  assert.equal(d.account.left, 0);
  assert.equal(d.location.hash, '#words');
  assert.equal(new URL(d.ui.links[0].href).searchParams.get('practice_return'), '/practice/app/#words');
  assert.match(d.ui.wordsStatus.textContent, /找到 1 个/);
  assert.equal(input.value, '  中文 & a+b %  ');
  assert.equal(clear.hidden, false);

  input.value = 'a'.repeat(82);
  input.oninput();
  let prevented = false;
  form.onsubmit({preventDefault() { prevented = true; }});
  assert.ok(prevented);
  d.tick(300);
  assert.equal(d.requests.length, 3);
  assert.equal(new URL(d.requests[2].url, origin).searchParams.get('q'), 'a'.repeat(80));
  clear.onclick();
  assert.equal(input.value, '');
  assert.equal(d.ui.focused, input);
  assert.equal(d.requests[3].url, api + '?page=1&source=all');
  d.requests[3].reply();
  await turn();
  d.requests[2].reply(response({words: [{word: 'old', source: 'other'}]}));
  await turn();
  assert.match(d.ui.wordsResults.innerHTML, /revision/);
  assert.doesNotMatch(d.ui.wordsResults.innerHTML, />old</);
});

test('filtered pages retain the search and source, no matches can reset, unrestricted pages are bookmarkable', async () => {
  const d = await desk();
  const page = response({
    words: Array.from({length: 20}, (_, i) => ({word: 'sample' + i, source: 'reading'})),
    total: 43, filtered: 21, pages: 2
  });
  d.ui.wordsSearch.value = 'sample';
  d.select('reading');
  assert.equal(d.requests[1].url, api + '?page=1&source=reading&q=sample');
  assert.equal(d.ui.filters[2]['aria-pressed'], 'true');
  d.requests[1].reply(page);
  await turn();
  assert.match(d.ui.wordsResults.innerHTML, /data-word-page="0" disabled/);
  d.click('', '2');
  assert.equal(d.ui.focused, d.ui.wordsStatus);
  assert.equal(d.ui.scrolled, d.ui.wordsBook);
  assert.equal(d.requests[2].url, api + '?page=2&source=reading&q=sample');
  d.requests[2].reply(response({total: 43, filtered: 21, page: 2, pages: 2}));
  await turn();
  assert.equal(d.location.hash, '#words');
  assert.match(d.ui.wordsResults.innerHTML, /data-word-page="3" disabled/);
  d.select('other');
  assert.equal(d.requests[3].url, api + '?page=1&source=other&q=sample');
  d.requests[3].reply(response({words: [], total: 43, filtered: 0}));
  await turn();
  assert.match(d.ui.wordsResults.innerHTML, /没有匹配的生词/);
  d.click('wordsReset');
  assert.equal(d.ui.wordsSearch.value, '');
  assert.equal(d.requests[4].url, api + '?page=1&source=all');
  d.requests[4].reply({...page, total: 21});
  await turn();
  d.click('', '2');
  assert.equal(d.requests[5].url, api + '?page=2&source=all');
  d.requests[5].reply(response({total: 21, filtered: 21, page: 2, pages: 2}));
  await turn();
  assert.equal(d.location.hash, '#words-2');
});

test('a failed or timed-out page retries in place, keeps assignments and ignores the late response', async () => {
  const d = await desk({hash: '#words-2', tasks: [task(1)]});
  d.requests[0].reject(new Error('synthetic outage'));
  await turn();
  assert.equal(d.ui.wordsResults['aria-busy'], 'false');
  assert.match(d.ui.wordsResults.innerHTML, /wordsRetry/);
  assert.equal(d.ui.links.length, 1);
  d.ui.wordsRetry.onclick();
  assert.equal(d.requests[1].url, d.requests[0].url);
  d.tick(15000);
  assert.ok(d.requests[1].signal.aborted);
  assert.match(d.ui.wordsResults.innerHTML, /wordsRetry/);
  d.ui.wordsRetry.onclick();
  d.requests[2].reply();
  await turn();
  d.requests[1].reply(response({owner_key: 'outdated'}));
  await turn();
  assert.equal(d.account.left, 0);
  assert.equal(d.ui.wordsResults['aria-busy'], 'false');
  assert.match(d.ui.wordsResults.innerHTML, /revision/);
});

test('mismatched owner exits the desk, stale or detached views ignore results before rendering', async () => {
  for (const change of ['mismatch', 'stale', 'owner', 'detached', 'hash']) {
    const d = await desk();
    if (change === 'stale') d.account.stale = true;
    if (change === 'owner') d.account.owner = 'two';
    if (change === 'detached') d.ui.wordsHub.isConnected = false;
    if (change === 'hash') d.location.hash = '#review';
    d.requests[0].reply(response({owner_key: 'two'}));
    await turn();
    assert.equal(d.account.left, change === 'mismatch' ? 1 : 0);
    assert.equal(d.ui.wordsResults.innerHTML, '');
    assert.equal(d.ui.wordsReview.innerHTML, '');
  }
});

test('missing owner or malformed responses never become a word row or a review link', async () => {
  for (const extra of [{owner_key: ''}, {review_enabled: 'false'}, {page: -1},
    {words: [{word: 'hidden', source: 'other" extra="1'}]}, {words: Array(21).fill({word: 'hidden', source: 'other'})}]) {
    const d = await desk({hash: '#words-' + '9'.repeat(10)});
    assert.equal(d.requests[0].url, api + '?page=1&source=all');
    d.requests[0].reply(response(extra));
    await turn();
    assert.match(d.ui.wordsResults.innerHTML, /wordsRetry/);
    assert.doesNotMatch(d.ui.wordsResults.innerHTML, /hidden|revision/);
    assert.equal(d.ui.wordsReview.innerHTML, '');
  }
});
