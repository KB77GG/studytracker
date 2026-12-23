'use strict';

/* PracticeShell.serverDraft: when a page reads the draft which the server keeps, and which of the
   answers it shows count more than those. */

const assert = require('node:assert/strict');
const test = require('node:test');
const {serverDraft} = require('../static/js/practice_shell.js');

const turn = () => new Promise(resolve => setImmediate(resolve));

function open({stored = {}, skip = () => false} = {}) {
  const store = new Map(Object.entries(stored).map(([key, value]) => [key, JSON.stringify(value)]));
  const reads = [], merges = [], listeners = {}, timers = new Map();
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
        reply: (answers, status = 200) => resolve({ok: status < 400, status, json: async () => ({ok: status < 400, answers})})
      });
    })
  };
  const draft = serverDraft({url: '/draft', key: 'paper', skip, merge: (answers, known) => merges.push([answers, known])}, win);
  return {draft, reads, merges, store, timers, win, known: () => JSON.parse(store.get('paper:server') || 'null'), show: () => listeners.visibilitychange()};
}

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
