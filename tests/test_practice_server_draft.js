'use strict';

/* PracticeShell.serverDraft: when a page reads the draft which the server keeps, and which of the
   answers it shows count more than those. */

const assert = require('node:assert/strict');
const test = require('node:test');
const {numbering, serverDraft} = require('../static/js/practice_shell.js');

const turn = () => new Promise(resolve => setImmediate(resolve));

function open({stored = {}, skip = () => false, shown, merge, submitting, label} = {}) {
  const store = new Map(Object.entries(stored).map(([key, value]) => [key, JSON.stringify(value)]));
  const reads = [], merges = [], said = [], listeners = {}, timers = new Map();
  const win = {
    AbortController,
    document: {visibilityState: 'visible', addEventListener: (name, run) => { listeners[name] = run; }},
    localStorage: {
      getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: key => store.delete(key)
    },
    setTimeout: (run, ms) => { timers.set(ms, run); return ms; },
    clearTimeout: id => timers.delete(id),
    fetch: (url, {signal}) => new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(Error('aborted')));
      reads.push({
        url, fail: () => reject(Error('offline')),
        reply: (answers, status = 200, more = {}) => resolve({
          ok: status < 400, status, json: async () => ({ok: status < 400, answers, ...more})
        })
      });
    })
  };
  const page = {markDirty: () => said.push('dirty'), markRestored: () => said.push('restored')};
  const draft = serverDraft({
    url: '/draft', key: 'paper', skip, shown, submitting, label, shell: () => page,
    merge: merge || ((answers, known) => merges.push([answers, known]))
  }, win);
  return {draft, reads, merges, said, store, timers, win, known: () => JSON.parse(store.get('paper:server') || 'null'), show: () => listeners.visibilitychange()};
}

function upgrade(stored = {paper: {1: 'local'}}, label) {
  const answers = {...stored.paper};
  const f = open({
    stored, label, shown: () => answers, submitting: () => f.busy,
    merge(remote, before) {
      for (const [id, value] of Object.entries(remote)) {
        if (!(id in answers) || answers[id] === before[id]) answers[id] = value;
      }
    }
  });
  f.answers = answers;
  f.win.document.querySelector = () => ({append(box) { f.notice = box; }});
  f.win.document.createElement = () => ({
    style: {}, dataset: {}, children: [], append(...nodes) { this.children.push(...nodes); },
    addEventListener(name, fn) { this[name] = fn; }, remove() { f.notice = null; }
  });
  f.restore = () => f.notice.children.at(-1).click();
  return f;
}

test('an undecided conflict survives closing the tab, and restore reads other answers again first', async () => {
  const f = upgrade();
  const first = f.draft.read();
  f.reads[0].reply({1: 'server', 2: 'one'});
  assert.equal(await first, true);
  assert.deepEqual(f.answers, {1: 'server', 2: 'one'});
  assert.ok(f.store.has('paper:choice'));
  const g = upgrade({paper: f.answers, 'paper:server': f.known(), 'paper:choice': JSON.parse(f.store.get('paper:choice'))});
  const reopen = g.draft.read();
  g.reads[0].reply(f.answers);
  await reopen;
  const pick = g.restore();
  g.reads[1].reply({1: 'server', 2: 'other device'});
  await pick;
  assert.deepEqual(g.answers, {1: 'local', 2: 'other device'});
  assert.equal(g.store.has('paper:choice'), false);
  assert.equal(g.said.at(-1), 'dirty');
});

test('a difference is named by the number on the paper, not by the key of the answer', async () => {
  const f = upgrade({paper: {515: 'local', 516: 'old'}}, id => ({515: 1})[id]);
  const first = f.draft.read();
  f.reads[0].reply({515: 'server', 516: ''});
  await first;
  assert.deepEqual(f.notice.children[1].children.map(item => item.textContent), [
    '题号 1　服务器 server　原本机 local', '题号 516　服务器 （空）　原本机 old'
  ]);
});

test('restoring is blocked during submission and a failed refresh never accepts stale answers', async () => {
  const f = upgrade();
  const first = f.draft.read();
  f.reads[0].reply({1: 'server'});
  await first;
  f.busy = true;
  await f.restore();
  assert.equal(f.reads.length, 1);
  assert.equal(f.answers[1], 'server');
  f.busy = false;
  const offline = f.restore();
  f.reads[1].fail();
  await offline;
  assert.equal(f.answers[1], 'server');
  assert.ok(f.notice);
  const retry = f.restore();
  f.reads[2].reply({1: 'newer'});
  await retry;
  assert.equal(f.answers[1], 'newer');
  assert.ok(!f.said.includes('dirty'));
  f.draft.forget();
  assert.equal(f.store.has('paper:choice'), false);
  assert.equal(f.notice, null);
});

test('a change back to the previous receipt during a refresh is still a new edit', async () => {
  const f = upgrade({paper: {1: 'edited'}, 'paper:server': {1: 'previous'}});
  const read = f.draft.read();
  f.answers[1] = 'previous';
  f.reads[0].reply({1: 'edited'});
  await read;
  assert.deepEqual(f.answers, {1: 'previous'});
  assert.ok(f.said.includes('dirty'));
});

test('all callers wait for one read, and it is not repeated', async () => {
  const f = open();
  const both = Promise.all([f.draft.read(), f.draft.read(), f.draft.refresh()]);
  f.reads[0].reply({1: 'a'});
  assert.deepEqual(await both, [true, true, true]);
  assert.equal(await f.draft.read(), true);
  assert.equal(f.reads.length, 1);
  assert.deepEqual(f.merges, [[{1: 'a'}, {}]]);
  assert.deepEqual(f.known(), {1: 'a'});
});

test('a read which failed, stalled or brought no answers is repeated by the next caller', async () => {
  const f = open();
  const endings = [
    read => read.fail(), read => read.reply({1: 'a'}, 502), read => read.reply(null), read => read.reply([]),
    read => read.reply('answers'), () => f.timers.get(10000)()
  ];
  for (const [count, end] of endings.entries()) {
    const read = f.draft.read();
    assert.equal(f.reads.length, count + 1);
    end(f.reads[count]);
    assert.equal(await read, false);
    assert.equal(f.timers.size, 0);
  }
  assert.deepEqual([f.merges, f.known()], [[], null]);
  const read = f.draft.read();
  f.reads.at(-1).reply({});
  assert.equal(await read, true);
});

test('what was known when the read began decides, not a save which was confirmed meanwhile', async () => {
  // The save left when the page was hidden, the read when it came back at once and got there first.
  const f = open({stored: {'paper:server': {1: 'old'}}});
  const read = f.draft.read();
  f.draft.sent({1: 'new'});
  f.reads[0].reply({1: 'old'});
  assert.equal(await read, true);
  assert.deepEqual(f.merges, [[{1: 'old'}, {1: 'old'}]], 'the page takes its "new" for not sent yet, and keeps it');
  assert.deepEqual(f.known(), {1: 'new'}, 'the receipt is newer than what was read');
});

test('the page reads again when it is in front again, but not while it is hidden or reading', async () => {
  const f = open();
  f.draft.read();
  f.show();
  assert.equal(f.reads.length, 1);
  f.reads[0].reply({1: 'a'});
  await turn();
  f.win.document.visibilityState = 'hidden';
  f.show();
  assert.equal(f.reads.length, 1);
  f.win.document.visibilityState = 'visible';
  f.show();
  const save = f.draft.read();
  f.reads[1].reply({1: 'b'});
  assert.equal(await save, true, 'a save waits for it');
  assert.deepEqual(f.merges, [[{1: 'a'}, {}], [{1: 'b'}, {1: 'a'}]]);
});

test('a section which was handed in elsewhere: nothing to merge, the next save is told so', async () => {
  const f = open();
  const read = f.draft.read();
  f.reads[0].reply(undefined, 409);
  assert.equal(await read, true);
  assert.deepEqual([f.merges, f.known()], [[], null]);
});

test('once handed in, or started over, nothing comes back', async () => {
  const f = open({stored: {'paper:server': {1: 'a'}}});
  const late = f.draft.read();
  f.draft.forget();
  f.reads[0].reply({1: 'b'});
  assert.equal(await late, true);
  f.draft.sent({1: 'c'});
  f.show();
  assert.deepEqual([f.merges, f.known(), f.reads.length], [[], null, 1]);

  let over = false;
  const g = open({skip: () => over});
  const read = g.draft.read();
  over = true;
  g.reads[0].reply({1: 'a'});
  assert.equal(await read, true);
  assert.equal(await g.draft.refresh(), true);
  assert.deepEqual([g.merges, g.known(), g.reads.length], [[], null, 1]);
});

test('what the server lacks goes out after a read, and only what it has is called restored', async () => {
  const page = {1: 'a', 2: ''};
  for (const [answers, more, said] of [
    [{1: 'a'}, {}, ['restored']], [{1: 'a', 2: 'b'}, {}, ['dirty']], [{1: 'old'}, {}, ['dirty']], [{}, {}, ['dirty']],
    [{1: 'a'}, {confirmed: true}, ['restored']], [{1: 'a'}, {confirmed: false}, ['dirty']]
  ]) {
    const f = open({shown: () => page});
    const read = f.draft.read();
    f.reads[0].reply(answers, 200, more);
    assert.equal(await read, true);
    assert.deepEqual([answers, f.said], [answers, said]);
  }
  // The page comes back to the front: "saved" stays unless something new was read.
  const f = open({shown: () => page});
  f.draft.sent({1: 'a'});
  for (const [answers, said] of [[{1: 'a'}, []], [{1: 'a', 3: 'elsewhere'}, ['restored']]]) {
    page[3] = undefined;
    f.merges.push = () => { page[3] = answers[3]; };
    const read = f.draft.refresh();
    f.reads.at(-1).reply(answers);
    await read;
    assert.deepEqual(f.said, said);
  }
  const blank = open({shown: () => ({1: ''})});
  const read = blank.draft.read();
  blank.reads[0].reply({});
  await read;
  assert.deepEqual(blank.said, []);
});

test('an answer which the draft of an exam lacks stays in the page and goes out again', async () => {
  // Only the draft of a practice task names its version, and can tell that another page removed it.
  const answers = {1: 'a', 2: 'b'};
  const f = upgrade({paper: answers, 'paper:server': answers});
  const read = f.draft.read();
  f.reads[0].reply({1: 'a'});
  assert.equal(await read, true);
  assert.deepEqual([f.answers, f.said], [answers, ['dirty']]);
});

test('the receipt of an older save, which was held up, does not undo what is known', () => {
  const f = open();
  const [older, newer] = [f.draft.number(), f.draft.number()];
  f.draft.sent({1: 'newer'}, newer);
  f.draft.sent({1: 'older'}, older);
  assert.deepEqual([f.known(), f.draft.has({1: 'newer'}), f.draft.has({1: 'older'})], [{1: 'newer'}, true, false]);
  f.draft.sent({1: 'handed in'});
  assert.deepEqual(f.known(), {1: 'handed in'});
});

test('a browser counts what all of its pages send, and a page without storage counts for itself', () => {
  const store = new Map();
  const localStorage = {getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, value)};
  const [one, other] = [numbering({localStorage}), numbering({localStorage})];
  const sent = [one(), one(), other(), one(), numbering({localStorage})()];
  store.clear();
  sent.push(other(), one());
  assert.deepEqual(sent.map(number => number.save), [1, 2, 3, 4, 5, 4, 5]);
  assert.equal(new Set(sent.map(number => number.browser)).size, 1);
  const blocked = {getItem() { throw Error('blocked'); }, setItem() { throw Error('blocked'); }};
  const [first, second] = [numbering({localStorage: blocked}), numbering({localStorage: blocked})];
  assert.deepEqual([first().save, first().save, second().save], [1, 2, 1]);
  assert.notEqual(first().browser, second().browser);
});
