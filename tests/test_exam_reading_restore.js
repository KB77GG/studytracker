'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const {templateRuntime} = require('./helpers/practice_template_runtime');

const PracticeShell = require('../static/js/practice_shell.js');
const source = fs.readFileSync(path.join(__dirname, '../templates/reading/test_practice.html'), 'utf8');
const script = source.slice(source.indexOf('async function persistExamDraft('), source.indexOf('function escapeHtml('));
function declaration(name) {
  const match = source.match(new RegExp('(?:async )?function ' + name + '\\([\\s\\S]*?\\n\\}'));
  assert.ok(match, name);
  return match[0];
}

function field(id, value = '') {
  const events = {};
  const control = {
    dataset: {qid: String(id)}, value, children: [], isConnected: true,
    contains(node) { return this === node || this.children.includes(node); },
    matches(selector) { return selector === '.choice-stack' && this.choice; },
    closest() { return null; },
    querySelectorAll() { return this.children; },
    addEventListener(name, listener) { events[name] = listener; },
    removeEventListener(name) { delete events[name]; },
    fire(name, data = '', target = this) { events[name]?.({target, data}); },
    setSelectionRange(...range) { this.range = range; }
  };
  return control;
}

function fixture(controls, saved = {}, server = {}) {
  const panel = field('panel');
  panel.children = controls;
  const indicator = {};
  const finish = {};
  const storage = {value: JSON.stringify(saved), server: JSON.stringify(server)};
  const slot = key => key === 'exam:server' ? 'server' : key === 'exam' ? 'value' : key;
  const read = {};
  read.promise = new Promise((resolve, reject) => Object.assign(read, {resolve, reject}));
  const writes = [];
  const status = {dirty: false, syncs: 0};
  const examContext = {draft_url: '/draft/reading'};
  const testData = {passages: [{groups: [{questions: Array.from({length: 10}, (_, id) => ({id}))}]}]};
  const document = {activeElement: null, visibilityState: 'visible', addEventListener() {}, getElementById(id) {
    return {questionPanel: panel, examSavedIndicator: indicator, examFinishBtn: finish}[id];
  }};
  const localStorage = {
    getItem: key => storage[slot(key)],
    setItem(key, value) {
      if (storage.blocked) throw Error('unavailable');
      storage[slot(key)] = value;
    },
    removeItem(key) { storage[slot(key)] = null; }
  };
  const fetch = (url, options) => {
    assert.equal(url, examContext.draft_url);
    if (options.method !== 'PUT') {
      options.signal?.addEventListener('abort', () => read.reject(Error('timeout')), {once:true});
      return read.promise;
    }
    writes.push(JSON.parse(options.body).answers);
    return {ok: true, json: async () => ({ok: true})};
  };
  const win = {
    AbortController, document, localStorage, fetch,
    setTimeout(fn, ms) { read.alarm = fn; read.wait = ms; return 1; },
    clearTimeout() { read.alarm = null; }
  };
  const context = templateRuntime('reading', testData, {
    PracticeShell: {serverDraft: options => PracticeShell.serverDraft(options, win)},
    examContext, persistenceContext: examContext, historyAttemptId: '', examDraftStorageKey: 'exam',
    practiceRedo: {skipRestore: () => false, suppressDraftWrites: () => false},
    resultMode: false, practiceShellController: {
      markDirty() { status.dirty = true; }, markRestored() { status.restored = !status.dirty; }, flush: async () => true
    },
    ...win, updateSummary() {}, syncQuestionNav() { status.syncs++; },
    renderPassage() { status.redrawn = true; }
  });
  for (const name of ['updateExamSavedIndicator', 'allQuestions']) vm.runInContext(declaration(name), context);
  vm.runInContext(script + 'this.serverDraft = serverDraft;', context);
  context.restoreExamDraft();
  const ready = context.serverDraft.read();
  const reply = async answers => {
    read.resolve({ok: true, json: async () => ({ok: true, answers})});
    await ready;
    assert.equal(status.redrawn, undefined);
  };
  function edit(control, value) {
    control.value = value;
    context.handleAnswerChange({target: control});
  }
  return {context, ready, read, reply, edit, panel, status, indicator, storage, finish, writes};
}

test('on upgrade an old reading cache without a receipt cannot overwrite a different server draft', async () => {
  const a = field(6, 'FALSE'), b = field(7, ''), c = field(8, 'old');
  const f = fixture([a, b, c], {6: 'FALSE', 7: '', 8: 'old'}, null);
  await f.reply({6: 'TRUE', 7: 'filled', 8: ''});
  assert.deepEqual([a.value, b.value, c.value], ['TRUE', 'filled', '']);
  assert.deepEqual(JSON.parse(f.storage.value), {6: 'TRUE', 7: 'filled', 8: ''});
  assert.equal(f.status.dirty, false);
  assert.deepEqual(f.writes, []);
});

test('old reading cache: a new edit, a new clear and a local-only field survive a slow first read', async () => {
  const a = field(6), b = field(7), c = field(8);
  const f = fixture([a, b, c], {6: 'old', 7: 'old', 8: 'offline'}, null);
  f.edit(a, 'new');
  f.edit(b, '');
  await f.reply({6: 'other', 7: 'other', 9: 'remote'});
  assert.deepEqual(f.context.answers, {6: 'new', 7: '', 8: 'offline', 9: 'remote'});
  assert.equal(await f.context.saveReadingExamDraft('debounce'), true);
  assert.deepEqual(f.writes, [f.context.answers]);
});

test('empty or identical reads leave the actual focused control and selection alone', async () => {
  for (const incoming of [{}, {6: 'existing'}]) {
    const active = field(6, 'existing');
    const f = fixture([active], {6: 'existing'});
    f.context.document.activeElement = active;
    Object.defineProperty(active, 'value', {get: () => 'existing', set() { f.status.assigned = true; }});
    await f.reply(incoming);
    assert.equal(f.status.assigned, undefined);
    assert.equal(f.status.syncs, 0);
    assert.equal(f.context.document.activeElement, active);
    assert.deepEqual(f.writes, []);
  }
});

test('typing and clearing win even with stale storage, other fields still restore', async () => {
  const a = field(6), b = field(7), c = field(8);
  const f = fixture([a, b, c], {6: 'old', 7: 'previous'});
  f.storage.blocked = true;
  f.edit(a, 'typed');
  f.edit(b, '');
  await f.reply({6: 'late', 7: 'late', 8: 'remote'});
  assert.deepEqual(f.context.answers, {6: 'typed', 7: '', 8: 'remote'});
  assert.deepEqual([a.value, b.value, c.value], ['typed', '', 'remote']);
  assert.equal(await f.context.saveReadingExamDraft('debounce'), true, 'the server saves without the storage of the browser');
  assert.deepEqual(f.writes, [{6: 'typed', 7: '', 8: 'remote'}]);
});

test('an answer which was sent follows the server, one which was not stays', async () => {
  const a = field(6), b = field(7), c = field(8);
  const f = fixture([a, b, c], {6: 'window', 7: 'river', 8: ''}, {6: 'window', 7: 'lake', 8: 'old'});
  await f.reply({6: 'door', 7: 'lake', 8: 'old', 9: 'stone'});
  assert.deepEqual(f.context.answers, {6: 'door', 7: 'river', 8: '', 9: 'stone'});
  assert.equal(a.value, 'door');
  assert.deepEqual(JSON.parse(f.storage.value), f.context.answers);
  assert.equal(await f.context.saveReadingExamDraft('debounce'), true);
  assert.deepEqual(f.writes, [f.context.answers]);
  assert.deepEqual(JSON.parse(f.storage.server), f.context.answers);
});

test('a remote-only answer restores to the focused field in place and survives immediate reload', async () => {
  const a = Object.assign(field(6), {selectionStart: 0, selectionEnd: 0, selectionDirection: 'none'});
  const f = fixture([a]);
  f.context.document.activeElement = a;
  await f.reply({6: 'saved', 9: 'next passage', 55: 'foreign'});
  assert.equal(a.value, 'saved');
  assert.deepEqual(a.range, [0, 0, 'none']);
  assert.equal(f.status.syncs, 1);
  assert.equal(f.status.dirty, false);
  assert.deepEqual(f.writes, []);
  const cache = JSON.parse(f.storage.value);
  assert.deepEqual(cache, {6: 'saved', 9: 'next passage'});
  const fresh = fixture([], cache);
  assert.deepEqual(fresh.context.answers, cache);
  await fresh.reply({});
});

test('composition before the first input defers only that field, including cancellation', async () => {
  for (const commit of [true, false]) {
    const active = field(6), other = field(7);
    const f = fixture([active, other]);
    f.context.document.activeElement = active;
    f.panel.fire('compositionstart', '', active);
    await f.reply({6: 'remote', 7: 'other'});
    assert.equal(active.value, '');
    assert.equal(other.value, 'other');
    if (commit) f.edit(active, '字');
    active.fire('compositionend', commit ? '字' : '');
    assert.equal(active.value, commit ? '字' : 'remote');
    assert.equal(f.context.answers[6], active.value);
  }
});

test('patches only the current passage and updates radio, checkbox, select and split blank metadata', async () => {
  const old = field(6);
  const f = fixture([old]);
  function choices(id, type) {
    return Object.assign(field(id), {choice: true,
      children: ['A', 'B', 'C'].map(value => ({type, value, checked: false}))});
  }
  const radio = choices(1, 'radio'), check = choices(2, 'checkbox'), select = field(3);
  const pair = field(4);
  pair.children = [field('a'), field('b')];
  Object.assign(pair.dataset, {kind: 'text-parts', separator: 'and'});
  f.panel.children = [radio, check, select, pair];
  await f.reply({1: 'B', 2: 'a, C', 3: 'D', 4: 'sun AND moon', 6: 'off screen'});
  assert.equal(old.value, '');
  assert.equal(f.context.answers[6], 'off screen');
  assert.deepEqual(radio.children.map(i => i.checked), [false, true, false]);
  assert.deepEqual(check.children.map(i => i.checked), [true, false, true]);
  assert.equal(select.value, 'D');
  assert.deepEqual(pair.children.map(i => i.value), ['sun', 'moon']);
  assert.equal(f.context.PracticeRenderers.multiBlankValue(pair), 'sun AND moon');
  pair.children[0].value = 'cloud';
  assert.equal(f.context.PracticeRenderers.multiBlankValue(pair), 'cloud and moon');
});

test('unreachable or invalid reads do not wipe local answers or mark a save', async () => {
  for (const invalid of [null, [], 'bad', {6: {}, 7: null}, undefined]) {
    const f = fixture([field(6)], {8: 'local'});
    if (invalid === undefined) { f.read.reject(Error('offline')); await f.ready; }
    else await f.reply(invalid);
    assert.deepEqual(f.context.answers, {8: 'local'});
    assert.equal(f.status.syncs, 0);
    assert.deepEqual(f.writes, []);
  }
});

test('a slow read cannot be overtaken by a partial full-paper PUT', async () => {
  const a = field(6);
  const f = fixture([a, field(7)]);
  f.edit(a, 'first');
  const save = f.context.saveReadingExamDraft('debounce');
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(f.writes, []);
  assert.deepEqual(JSON.parse(f.storage.value), {6: 'first'});
  f.edit(a, 'latest');
  await f.reply({6: 'older', 7: 'remote'});
  assert.equal(await save, true);
  assert.deepEqual(f.writes, [{6: 'latest', 7: 'remote'}]);
});

test('a queued save and a late GET cannot recreate a draft after hand-in', async () => {
  const a = field(6);
  const f = fixture([a]);
  f.edit(a, 'typed');
  const pending = f.context.saveReadingExamDraft('debounce');
  f.finish.disabled = true;
  f.storage.value = null;
  await f.reply({7: 'remote'});
  await pending;
  assert.equal(f.storage.value, null);
  assert.deepEqual(f.writes, []);
});

function handIn(f) {
  const start = source.indexOf('window.EXAM_CONTEXT = examContext;');
  const clock = {now: 1000, confirms: 0, posts: []};
  const countdown = {classList: {toggle() {}}}, note = {};
  const button = f.finish;
  button.classList = {toggle() {}};
  button.addEventListener = (_, fn) => { button.click = fn; };
  Object.assign(f.context.examContext, {
    deadline_at: new Date(5000).toISOString(), submit_url: '/hand-in', section_label: 'reading'
  });
  const get = f.context.document.getElementById;
  f.context.document.getElementById = id => ({examCountdown: countdown, examFinishNote: note})[id] || get(id);
  f.context.document.querySelector = () => ({append(node) { note.placed = node; }});
  f.indicator.classList = {toggle() {}};
  const fetchDraft = f.context.fetch;
  Object.assign(f.context, {
    currentPassageId: 'last', window: {location: {}}, startedAt: 1000,
    Date: {now: () => clock.now, parse: Date.parse}, examNow: () => clock.now, performance: {now: () => clock.now},
    MutationObserver: class { observe() {} },
    setInterval(fn) { clock.tick = fn; },
    confirm() { clock.confirms++; return true; },
    fetch(url, options) {
      if (url !== '/hand-in') return fetchDraft(url, options);
      clock.posts.push(JSON.parse(options.body).answers);
      const ok = !clock.refused;
      const reply = {ok, status: ok ? 200 : 503, json: async () => ({ok, next_url: '/result'})};
      return clock.answered ? clock.answered.then(() => reply) : reply;
    }
  });
  f.context.testData.passages[0].id = 'last';
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/js/mock_exam_hand_in.js'), 'utf8'), f.context);
  vm.runInContext(source.slice(start, source.indexOf('</script>', start)), f.context);
  return clock;
}

test('manual hand-in waits for the merged paper, allows edits and sends only once', async () => {
  const a = field(6);
  const f = fixture([a]);
  const clock = handIn(f);
  const pending = f.finish.click();
  await f.finish.click();
  f.edit(a, 'latest');
  assert.deepEqual(clock.posts, []);
  await f.reply({6: 'old', 7: 'other'});
  await pending;
  assert.equal(clock.confirms, 1);
  assert.deepEqual(clock.posts, [{6: 'latest', 7: 'other'}]);
});

test('deadline sends immediately while a manual hand-in is waiting, no second submission', async () => {
  const f = fixture([field(6)], {6: 'local'});
  const clock = handIn(f);
  const pending = f.finish.click();
  clock.now = 5000;
  clock.tick();
  assert.deepEqual(clock.posts, [{6: 'local'}]);
  await f.reply({7: 'remote'});
  await pending;
  clock.tick();
  assert.equal(clock.posts.length, 1);
  assert.equal(clock.confirms, 0);
  assert.equal(f.storage.value, null);
});

test('a failed initial read cannot send a partial manual paper, another click retries', async () => {
  const f = fixture([field(6)], {6: 'local'});
  const clock = handIn(f);
  const pending = f.finish.click();
  f.read.reject(Error('offline'));
  await pending;
  assert.deepEqual(clock.posts, []);
  assert.match(f.finish.textContent, /重试/);
  f.read.promise = Promise.resolve({ok: true, json: async () => ({ok: true, answers: {7: 'recovered'}})});
  await f.finish.click();
  assert.deepEqual(clock.posts, [{6: 'local', 7: 'recovered'}]);
});

test('a stalled GET releases manual hand-in for retry without overwriting the paper', async () => {
  const active = field(6);
  const f = fixture([active]);
  const clock = handIn(f);
  const pending = f.finish.click();
  f.edit(active, 'live');
  assert.equal(f.read.wait, 10000);
  f.read.alarm();
  await pending;
  assert.equal(f.read.alarm, null);
  assert.deepEqual(clock.posts, []);
  assert.deepEqual(f.writes, []);
  assert.match(f.finish.textContent, /重试/);
  f.read.promise = Promise.resolve({ok: true, json: async () => ({ok: true, answers: {6: 'old', 7:'other'}})});
  await f.finish.click();
  assert.deepEqual(clock.posts, [{6:'live', 7:'other'}]);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(f.read.alarm, null);
});

test('what was edited while a hand-in was on its way is saved once that hand-in has failed', async () => {
  const a = field(6);
  const f = fixture([a], {6: 'sent'});
  const clock = handIn(f);
  clock.refused = true;
  let answer;
  clock.answered = new Promise(resolve => { answer = resolve; });
  f.context.practiceShellController.flush = reason => f.context.saveReadingExamDraft(reason);
  await f.reply({});
  await f.finish.click();
  assert.deepEqual(f.writes.splice(0), [{6: 'sent'}], 'before the page asks whether to hand in');
  assert.deepEqual(clock.posts, [{6: 'sent'}]);
  f.edit(a, 'later');
  assert.equal(await f.context.saveReadingExamDraft('debounce'), null, 'not now, which is no failure');
  assert.deepEqual(f.writes, []);
  answer();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(f.finish.disabled, false);
  assert.deepEqual(f.writes, [{6: 'later'}]);
});

/* Some students still have a browser of 2020: Chrome 84, or an iPad which was never updated. The
   listening page is not in the list, practice_renderers.js and simulation_audio.js already need .at(). */

test('a browser without Object.hasOwn merges, saves and hands in as well', async () => {
  const open = async () => {
    const f = fixture([field(6), field(7)], {6: 'sent'}, {6: 'sent'});
    vm.runInContext('delete Object.hasOwn', f.context);
    f.clock = handIn(f);
    f.edit(f.panel.children[0], 'typed');
    await f.reply({6: 'sent', 7: 'remote'});
    return f;
  };
  const saving = await open(), leaving = await open();
  assert.equal(await saving.context.saveReadingExamDraft('debounce'), true);
  assert.deepEqual(saving.writes, [{6: 'typed', 7: 'remote'}]);
  await leaving.finish.click();
  assert.deepEqual(leaving.clock.posts, [{6: 'typed', 7: 'remote'}]);
});

test('nothing in the exam pages is newer than such a browser, which runs no line of a script with ||=', () => {
  const newer = /(?:\|\||&&|\?\?)=|Object\.hasOwn|\.(?:at|replaceAll|findLast(?:Index)?|to(?:Sorted|Reversed|Spliced))\(|structuredClone\(|AbortSignal\.(?:timeout|any)|Promise\.any|\(\?<[=!]/;
  const root = path.join(__dirname, '..');
  const files = ['practice_shell', 'mock_exam_clock', 'mock_exam_hand_in', 'exam_guard'].map(name => `static/js/${name}.js`)
    .concat('templates/reading/test_practice.html', fs.readdirSync(path.join(root, 'templates/exam')).map(name => `templates/exam/${name}`));
  assert.deepEqual(files.filter(file => newer.test(fs.readFileSync(path.join(root, file), 'utf8'))), []);
});
