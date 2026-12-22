'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync(require.resolve('../static/js/desk_v2.js'), 'utf8');

function snapshot(readOnly) {
  const nodes = {pcard: {}, pring: {}, recent: {}};
  const document = {
    getElementById: id => nodes[id],
    querySelector: () => ({getAttribute: () => '/reading/tests'}),
  };
  const window = {};
  runInNewContext(source, {window, document});
  const go = readOnly ? {} : {url: '/reading/test/example'};
  const task = {...go, id: 17, title: '今日合成练习', status: 'pending', can_start: true, date: 'today'};
  const review = {...go, title: '合成复盘', kind: 'reading', wrong: 1, correct: 1, total: 2};
  const desk = window.PracticeDeskV2({
    tasks: [task], recent: [review], history: [review], today: 'today', readOnly,
    selection: {available: [task], free: [], next: task}, track: url => url || '#',
    html: value => String(value), icon: () => '', symbol: () => '', heading: item => item.title,
  });
  return [desk.home(), nodes.recent.innerHTML, nodes.pcard.innerHTML];
}

test('desktop shows tasks, history and review as plain content without launch links', () => {
  const [home, recent, card] = snapshot(true);
  assert.match(home, /今日合成练习/);
  assert.match(home, /待开始/);
  assert.match(home, /<div class="task review-row"[^>]*>.*合成复盘/s);
  assert.match(recent, /<div class="recent-entry".*合成复盘/s);
  assert.doesNotMatch(home + recent + card, /<a\b|href=|材料暂不可用/);
});

test('the ordinary app retains working links in the same components', () => {
  const [home, recent, card] = snapshot(false);
  for (const section of [home, recent, card]) assert.match(section, /href="\/reading\/test\/example"/);
  assert.match(home, /<a class="task review-row"/);
  assert.match(recent, /<a href=/);
});
