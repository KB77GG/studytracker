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
      library: null, appView: true, owner: 'demo', PracticeResume: {standing: () => 'open'},
      read: key => !key.includes(':102:2') ? {} : key.endsWith(':progress') ? {total:3} :
        key.endsWith(':answers') ? {'q1,q2':answer, q3:'some, text'} : {id:'round'}
    };
    const load = id => runInNewContext(fn + "draft('listening','ielts18_test3'," + id + ",2,true)",context);
    assert.equal(load(102).count,count);
    assert.equal(load(101),null);
  }
});

// The desk and the paper are both the shipped code here, on one shared store.
function device(values) {
  const context = {crypto: require('node:crypto').webcrypto, URL, location: {href: 'http://localhost/'},
    PracticeAccount: {owner: 'demo'}, performance: {now: () => 0}, addEventListener() {},
    localStorage: {getItem: k => values.get(k) ?? null, setItem: (k, v) => values.set(k, v)}};
  context.window = context;
  const desk = readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
  const cut = (from, to) => desk.slice(desk.indexOf(from), desk.indexOf(to));
  runInNewContext(readFileSync(require.resolve('../static/js/practice_resume.js'), 'utf8'), context);
  Object.assign(context, {library: null, appView: true, owner: 'demo', desktop: true, mocks: [], freeDrafts: () => [],
    read: k => JSON.parse(values.get(k) || '{}')});
  const paper = 'ielts10_test1_reading';
  return {
    write(task, version, answers, updated, pending) {
      const key = ['paper-v2', 'demo', 'reading', paper, task, 2].join(':');
      const prefix = key + ':round' + task;
      values.set(key, JSON.stringify({id: 'round' + task, version}));
      values.set(prefix + ':answers', JSON.stringify(answers));
      values.set(prefix + ':progress', JSON.stringify({total: 13, updated, question: 'q1'}));
      if (pending) values.set(prefix + ':pending', JSON.stringify({answers}));
    },
    desk(ids, version) {
      context.ids = ids;
      context.version = version;
      return runInNewContext(cut('  function draft(', '  function heading(') + cut('  function selection()', '  function home()') + `
        var tasks = ids.map(id => ({id, can_start: true, desktop_reading: {}, draft: draft('reading', '${paper}', id, 2, true, version)}));
        selection();`, context);
    },
    open: (task, version) => context.PracticeResume.create('reading', paper, String(task), 2, {task_type: 'assigned_task', can_write: true}, null, version)
  };
}

test('a newer draft of an old revision never takes over from the draft which would really open', () => {
  const values = new Map(), {write, desk, open} = device(values);
  write(1, 'v2', {q1: 'a', q2: 'b'}, 1000);
  write(2, 'v1', {q1: 'old'}, 9000);
  const {current, next, available} = desk([1, 2], 'v2');
  assert.deepEqual([current.id, next.id], [1, 1]);
  assert.equal(available[1].draft, null);
  // The paper agrees: the first continues, the second starts empty, and the old answers stay on the device.
  assert.equal(open(1, 'v2').payload.round_id, 'round1');
  assert.notEqual(open(2, 'v2').payload.round_id, 'round2');
  assert.equal(values.get('paper-v2:demo:reading:ielts10_test1_reading:2:2:round2:answers'), '{"q1":"old"}');
});

test('an unconfirmed submission stays visible but comes after a draft which can be continued', () => {
  for (const revision of ['v1', 'v2']) {
    const values = new Map(), {write, desk, open} = device(values);
    write(1, 'v2', {q1: 'a'}, 1000);
    write(2, revision, {q1: 'sent'}, 9000, true);
    const {current, available} = desk([1, 2], 'v2');
    assert.equal(current.id, 1);
    assert.equal(available[1].draft.unconfirmed, true);
    assert.equal(desk([2], 'v2').current.id, 2);
    // Opening it checks the same round and discards nothing.
    const before = new Map(values), paper = open(2, 'v2');
    assert.equal(paper.payload.round_id, 'round2');
    assert.equal(Boolean(paper.outstanding), revision === 'v1');
    assert.deepEqual(values, before);
  }
});
