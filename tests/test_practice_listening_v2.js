'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {filledIds, questionList, highlightPath, rewindPosition, bindPlayback} = require('../static/js/listening_v2.js');

const group = {
  section: 2, title: 'Section 2',
  groups: [
    {questions: [{id: 1081, number: 11}, {id: 1082, number: 12}]},
    {questions: [{id: 1083, number: 13}]}
  ]
};

test('one selection fills exactly one slot in print order without changing the shared answer', () => {
  for (const [answer, ids] of [
    ['', []], [' ', []], ['B', ['1081']], ['C, ', ['1081']],
    ['B,D', ['1081', '1082']], ['A,C,E', ['1081', '1082']]
  ]) {
    const rows = Object.freeze({'1081,1082': answer});
    assert.deepEqual([...filledIds(rows)], ids);
    const [{items}] = questionList([group], rows, new Set(['1082']));
    assert.deepEqual(items.filter(q => q.answered).map(q => q.id), ids);
    assert.deepEqual(items.filter(q => q.flagged).map(q => q.number), ['12']);
    assert.deepEqual(Object.keys(rows), ['1081,1082']);
  }
});

test('a scoped Section keeps its number and a Part keeps its name', () => {
  const part = {section: 3, title: 'Part 3', groups: [{questions: [{number: 21}, {id: 42, number: 22}]}]};
  const rows = {'1081,1082': 'A,C', 1083: 'a, b', 21: 'D', 42: '  '};
  const result = questionList([group, part], rows, new Set(['21', '42']));
  assert.equal(result[0].label, 'Section 2');
  assert.equal(result[0].items.filter(q => q.answered).length, 3);
  assert.deepEqual(result[1], {
    label: 'Part 3',
    items: [
      {id: '21', number: '21', answered: true, flagged: true},
      {id: '42', number: '22', answered: false, flagged: true}
    ]
  });
  assert.deepEqual(questionList([part], rows, new Set(['21', '42'])), [result[1]]);
});

test('only an owned, writable listening draft can load highlights', () => {
  const account = {owner: 'demo'};
  const draft = {
    key: 'paper-v2:demo:listening:book:free:2:round:answers',
    persist() {},
    payload: {owner_key: 'demo', round_id: 'round'}
  };
  assert.equal(highlightPath(account, draft), 'paper-v2:demo:listening:book:free:2:round');
  for (const a of [null, {}, {owner: 'other'}, {...account, stale: true}]) {
    assert.equal(highlightPath(a, draft), null);
  }
  for (const invalid of [null, {}, {...draft, persist: null}, {...draft, key: '/listening/test/book'},
    {...draft, key: draft.key.replace('round', 'new')}, {...draft, key: draft.key.replace('demo', 'other')},
    {...draft, key: draft.key.replace('listening', 'reading')}]) {
    assert.equal(highlightPath(account, invalid), null);
  }
});

test('highlights do not cross practice rounds, assignments or sections', () => {
  const paths = new Set();
  for (const scope of [0, 2]) for (const task of ['free', '17']) for (const round of ['r1', 'r2']) {
    const key = ['paper-v2', 'demo', 'listening', 'paper', task, scope, round, 'answers'].join(':');
    paths.add(highlightPath({owner: 'demo'}, {key, persist() {}, payload: {owner_key: 'demo', round_id: round}}));
  }
  assert.equal(paths.size, 8);
  assert.ok(!paths.has(null));
});

test('five-second rewind clamps on short recordings', () => {
  assert.equal(rewindPosition(12.25), 7.25);
  for (const time of [4, 0, -1, NaN, Infinity]) assert.equal(rewindPosition(time), 0);
});

function player(saved, capture = () => {}) {
  const audio = Object.assign(new EventTarget(), {
    paused:true, muted:false, volume:1, defaultPlaybackRate:1, playbackRate:1
  });
  const rate = {};
  bindPlayback(audio, rate, saved, capture);
  return {audio, rate};
}

test('restored playback remains paused and keeps the live speed across section loads', () => {
  let captures = 0;
  const {audio, rate} = player({muted:true, rate:1.25}, () => captures++);
  assert.equal(rate.value, '1.25');
  assert.equal(audio.playbackRate, 1.25);
  assert.equal(audio.defaultPlaybackRate, 1.25);
  assert.ok(audio.muted && audio.paused);
  audio.dispatchEvent(new Event('volumechange'));
  assert.equal(captures, 0);
  rate.value = '0.75';
  rate.onchange();
  audio.playbackRate = 1;
  audio.dispatchEvent(new Event('loadedmetadata'));
  assert.equal(audio.playbackRate, 0.75);
  assert.equal(audio.defaultPlaybackRate, 0.75);
  assert.ok(audio.muted && audio.paused);
  audio.muted = false;
  audio.dispatchEvent(new Event('volumechange'));
  assert.equal(captures, 2);
});

test('old or malformed preferences cannot select an unsupported speed or clear a valid mute', () => {
  for (const value of [null, {}, {muted:'yes', rate:'0.75'}, {rate:-1}, {rate:Infinity}, {rate:1.3}]) {
    const {audio, rate} = player(value);
    assert.equal(rate.value, '1');
    assert.equal(audio.playbackRate, 1);
    assert.equal(audio.muted, false);
  }
  const {audio} = player({muted:true, rate:99});
  assert.equal(audio.playbackRate, 1);
  assert.equal(audio.muted, true);
});

test('player settings follow the active PracticeResume draft, never a new owner or finished round', () => {
  const values = new Map();
  const source = fs.readFileSync(require.resolve('../static/js/practice_resume.js'), 'utf8');
  function open(owner, task='17', section=2) {
    const ctx = {
      crypto:require('node:crypto').webcrypto, PracticeAccount:{owner},
      performance:{now: () => 0}, history:{}, scrollY:0, scrollTo() {},
      localStorage:{getItem:k => values.get(k) ?? null, setItem:(k,v) => values.set(k,v)},
      addEventListener() {}, setInterval() {}, requestAnimationFrame:fn => fn(),
      document:{getElementById() {}, addEventListener() {}}
    };
    ctx.window = ctx;
    vm.runInNewContext(source, ctx);
    const draft = ctx.PracticeResume.create('listening','book',task,section);
    let saved;
    draft.restore(() => ({question:'11', playback:{muted:audio.muted, rate:audio.defaultPlaybackRate}}),
      progress => { saved = progress.playback; });
    const {audio, rate} = player(saved, draft.capture);
    return {audio, rate, draft};
  }
  const first = open('A');
  first.audio.muted = true;
  first.audio.dispatchEvent(new Event('volumechange'));
  assert.ok(open('A').audio.muted);
  first.rate.value = '1.5';
  first.rate.onchange();
  const resumed = open('A');
  assert.ok(resumed.audio.muted && resumed.audio.paused);
  assert.equal(resumed.rate.value, '1.5');
  const otherDrafts = [open('A','18'), open('A','17',1), open('B')];
  resumed.draft.finish({attempt_count:1});
  const done = open('A');
  done.draft.restart();
  for (const other of [done, open('A'), ...otherDrafts]) {
    assert.equal(other.audio.muted, false);
    assert.equal(other.rate.value, '1');
  }
});

// Exercise the application's actual draft reader with a synthetic, memory-only round.
const desk = fs.readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
const draftSource = desk.slice(desk.indexOf('function draft('), desk.indexOf('function heading('));
function draftCount(rows, {kind = 'listening', material = 'ielts10_test1', enabled = true,
                           library = true, total = 10} = {}) {
  const data = {
    owner: 'demo', appView: true, kind, material, library,
    document: {body: {hasAttribute: name => name === 'data-listening-count-v2' && enabled}},
    read: key => key.endsWith(':answers') ? rows : key.endsWith(':progress') ? {total} : {id: 'one'}
  };
  return vm.runInNewContext(draftSource + '\ndraft(kind, material, null, 2)?.count', data);
}

test('eligible desk and card agree with partial, full and cleared combined choices', () => {
  for (const material of ['ielts10_test1', 'jfdr6_test1']) {
    for (const answer of ['', 'B', 'A,B', ' , B', 'A,B,D']) {
      const rows = {'1081,1082': answer, 1083: 'a, b', 1084: ' '};
      assert.equal(draftCount(rows, {material}), filledIds(rows).size);
    }
  }
  assert.equal(draftCount({'1081,1082': 'A,B'}, {total: 1}), undefined);
});

test('the old counter still applies outside the enabled listening app', () => {
  const rows = {'1081,1082': 'A,B', 1083: 'trial'};
  for (const options of [{enabled: false}, {library: false}, {kind: 'reading'}, {material: 'sprint_demo'}]) {
    assert.equal(draftCount(rows, options), 2);
  }
});
