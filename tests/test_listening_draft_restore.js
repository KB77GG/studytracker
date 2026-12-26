'use strict';

/* The draft of a listening paper: a save replaces all of it on the server, so what another
   computer saved has to be known first. The script is that of the page. */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const {templateRuntime} = require('./helpers/practice_template_runtime');

const source = fs.readFileSync(path.join(__dirname, '../templates/listening/test_practice.html'), 'utf8');
const script = source.slice(source.indexOf('async function persistAnswers('), source.indexOf('function resultHtml('));
const PracticeShell = require('../static/js/practice_shell.js');

function open({here = {}, server, blocked} = {}) {
  const units = [2, 3, 4, 5].map(id => {
    const unit = {dataset: {id: String(id), q: String(id + 10), kind: 'text'}, assigned: 0, text: ''};
    Object.defineProperty(unit, 'value', {get: () => unit.text, set(value) { unit.text = value; unit.assigned += 1; }});
    return unit;
  });
  const status = {dirty: 0, restored: 0}, writes = [], reads = [];
  let label;
  const stored = new Map([['key', JSON.stringify(here)], ...(server ? [['key:server', JSON.stringify(server)]] : [])]);
  const guard = () => { if (blocked) throw Error('storage is off'); };
  const localStorage = {
    getItem(key) { guard(); return stored.get(key) ?? null; }, setItem(key, value) { guard(); stored.set(key, value); }
  };
  const visible = {};
  const document = {
    querySelectorAll: () => units, querySelector: () => null, getElementById: () => null, visibilityState: 'visible',
    addEventListener: (name, run) => { visible[name] = run; }
  };
  const fetch = async (_url, options) => {
    if (options.method === 'PUT') {
      writes.push(JSON.parse(options.body).answers);
      return {ok: !page.down, json: async () => ({ok: !page.down})};
    }
    const answers = await new Promise((resolve, reject) => reads.push({resolve, reject}));
    return {ok: true, json: async () => ({ok: true, answers})};
  };
  const win = {document, localStorage, fetch, AbortController, setTimeout, clearTimeout};
  const page = templateRuntime('listening', {sections: []}, {
    PracticeShell: {serverDraft(options) { ({label} = options); return PracticeShell.serverDraft(options, win); }}, document, localStorage, fetch,
    persistenceContext: {draft_url: '/draft/listening'}, historyAttemptId: '', storageKey: 'key', latestResults: [],
    practiceRedo: {skipRestore: () => Boolean(page.redone), suppressDraftWrites: () => false},
    practiceShellController: {markRestored() { status.restored += 1; }, markDirty() { status.dirty += 1; }},
    window: {}, refreshAnsweredCount() {}, syncQuestionNav() {}
  });
  vm.runInContext(script + 'this.serverDraft = serverDraft;', page);
  const type = (id, value) => { units[id - 2].text = value; return page.persistAnswers('local'); };
  const shown = () => units.map(unit => unit.text);
  const turn = () => new Promise(resolve => setImmediate(resolve));
  page.restoreAnswers();
  page.serverDraft.read();
  return {
    page, units, status, writes, reads, stored, type, shown, turn, label,
    save: () => page.persistAnswers('debounce'), comesBack: () => visible.visibilitychange()
  };
}
const all = (...values) => Object.fromEntries(values.map((value, i) => [i + 2, value]));

test('nothing is sent before the draft has been read, then both computers count', async () => {
  const f = open();
  await f.type(4, 'orchard');
  const save = f.save();
  await f.turn();
  assert.deepEqual(f.writes, []);
  f.reads[0].resolve(all('window', 'river'));
  assert.equal(await save, true);
  assert.deepEqual(f.shown(), ['window', 'river', 'orchard', '']);
  assert.deepEqual(f.writes, [all('window', 'river', 'orchard', '')]);
});

test('a read which failed is repeated by the next save, which sends nothing without it', async () => {
  const f = open();
  f.reads[0].reject(Error('restarting'));
  await f.turn();
  await f.type(4, 'orchard');
  const first = f.save();
  await f.turn();
  f.reads[1].reject(Error('restarting'));
  assert.equal(await first, false);
  assert.deepEqual(f.writes, []);
  const second = f.save();
  await f.turn();
  f.reads[2].resolve(all('window'));
  assert.equal(await second, true);
  assert.deepEqual(f.writes, [all('window', '', 'orchard', '')]);
});

test('the first computer shows what was changed elsewhere since it sent its answers', async () => {
  const f = open({here: all('window', 'river', '', ''), server: all('window', 'river', '', '')});
  assert.deepEqual(f.shown(), ['window', 'river', '', '']);
  f.reads[0].resolve(all('door', '', 'orchard', ''));
  await f.turn();
  assert.deepEqual(f.shown(), ['door', '', 'orchard', '']);
  assert.equal(f.status.dirty, 0, 'the server has all of it');
  await f.type(5, 'stone');
  assert.equal(await f.save(), true);
  assert.deepEqual(f.writes, [all('door', '', 'orchard', 'stone')]);
});

test('what this computer has not sent yet stays, also an answer which was cleared', async () => {
  const f = open({here: all('', 'lake', '', ''), server: all('window', 'river', '', '')});
  f.reads[0].resolve(all('window', 'river', 'orchard', ''));
  await f.turn();
  assert.deepEqual(f.shown(), ['', 'lake', 'orchard', '']);
  assert.equal(f.status.dirty, 1, 'and is sent now');
});

test('on upgrade an old listening answer needs an explicit choice to replace a different server answer', async () => {
  const f = open({here: all('window', '', '', '')});
  f.reads[0].resolve(all('door', 'river', '', ''));
  await f.turn();
  assert.deepEqual(f.shown(), ['door', 'river', '', '']);
  assert.equal(f.status.dirty, 0);
  assert.deepEqual(f.writes, []);
  assert.equal(f.label('2'), '12', 'the number on the paper');
});

test('old listening cache: a clear and typing during a slow retry win, and a local-only answer survives', async () => {
  const f = open({here: all('window', 'old', 'old', 'local')});
  f.reads[0].reject(Error('offline'));
  await f.turn();
  await f.type(3, '');
  const save = f.save();
  await f.type(4, 'typed');
  f.reads[1].resolve(all('door', 'river', 'orchard'));
  assert.equal(await save, true);
  assert.deepEqual(f.writes, [all('door', '', 'typed', 'local')]);
});

test('an empty but confirmed receipt means this is a new unsent edit, not a legacy cache', async () => {
  const f = open({here: all('offline'), server: {}});
  f.reads[0].resolve(all('door'));
  await f.turn();
  assert.equal(f.shown()[0], 'offline');
  assert.equal(f.status.dirty, 1);
});

test('the answer being written is left alone', async () => {
  const f = open();
  await f.type(4, 'orch');
  const before = f.units[2].assigned;
  f.reads[0].resolve(all('window', '', 'old', ''));
  await f.turn();
  assert.deepEqual([f.units[2].text, f.units[2].assigned], ['orch', before]);
});

test('only a confirmed save counts as sent', async () => {
  const f = open();
  f.reads[0].resolve({});
  f.page.down = true;
  await f.type(4, 'orchard');
  assert.equal(await f.save(), false);
  assert.deepEqual(JSON.parse(f.stored.get('key:server')), {});
  f.page.down = false;
  assert.equal(await f.save(), true);
  assert.deepEqual(JSON.parse(f.stored.get('key:server')), all('', '', 'orchard', ''));
});

test('a page left open takes over what was saved elsewhere when it is in front again', async () => {
  const f = open({here: all('window', 'river', '', ''), server: all('window', 'river', '', '')});
  f.reads[0].resolve(all('window', 'river', '', ''));
  await f.turn();
  await f.type(5, 'stone');
  f.comesBack();
  const save = f.save();
  f.reads[1].resolve(all('door', 'river', 'orchard', ''));
  assert.equal(await save, true);
  assert.deepEqual(f.shown(), ['door', 'river', 'orchard', 'stone']);
  assert.deepEqual(f.writes, [all('door', 'river', 'orchard', 'stone')]);
  assert.deepEqual(JSON.parse(f.stored.get('key')), all('door', 'river', 'orchard', 'stone'));
});

test('a browser without storage still saves on the server', async () => {
  const f = open({blocked: true});
  await f.type(4, 'orchard');
  const save = f.save();
  await f.turn();
  f.reads[0].resolve(all('window'));
  assert.equal(await save, true);
  assert.deepEqual(f.writes, [all('window', '', 'orchard', '')]);
});

test('a paper which is done again does not get the earlier answers back', async () => {
  const f = open();
  f.page.redone = true;
  f.reads[0].resolve(all('window'));
  await f.type(4, 'orchard');
  assert.equal(await f.save(), true);
  assert.deepEqual(f.writes, [all('', '', 'orchard', '')]);
});
