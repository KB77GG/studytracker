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

test('desktop opens the most recent eligible assignment draft even with identical passages', () => {
  const desk = readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
  const fn = desk.slice(desk.indexOf('  function selection()'), desk.indexOf('  function home()'));
  const task = {can_start:true, desktop_reading:{material:'ielts10_test1_reading',scope:2}};
  const tasks = [{...task,id:101}, {...task,id:102,draft:{count:1,updated:2000}},
    {...task,id:103,draft:{updated:4000},status:'done'},
    {...task,id:104,draft:{updated:3000},can_start:false}];
  const context = {tasks, freeDrafts:()=>[], desktop:true, appView:true, mocks:[{status:'in_progress',continue_url:'/mock'}]};
  const select = () => runInNewContext(fn + 'selection()', context);
  assert.equal(select().current.id, 102);
  assert.equal(select().next.id, 102);
  tasks[0].draft = {count:1,updated:1000};
  assert.equal(select().next.id, 102);
  tasks[0].draft = {count:0,updated:4000};
  assert.equal(select().next.id, 102);
  delete tasks[0].draft;
  delete tasks[1].draft;
  assert.equal(select().next.id, 101);
  context.desktop = false;
  assert.equal(select().next.url, '/mock');
});

test('desktop counts printed listening slots per task without enabling the PWA library', () => {
  const desk = readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
  const fn = desk.slice(desk.indexOf('function draft('), desk.indexOf('function heading('));
  for (const [answer, count] of [['',1],['B',2],['A,C',3],['A,B,C',3]]) {
    const context = {
      library: null, appView: true, owner: 'demo',
      read: key => !key.includes(':102:2') ? {} : key.endsWith(':progress') ? {total:3} :
        key.endsWith(':answers') ? {'q1,q2':answer, q3:'some, text'} : {id:'round'}
    };
    const load = id => runInNewContext(fn + "draft('listening','ielts18_test3'," + id + ",2,true)",context);
    assert.equal(load(102).count,count);
    assert.equal(load(101),null);
  }
});
