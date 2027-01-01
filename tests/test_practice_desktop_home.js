'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync(require.resolve('../static/js/desk_v2.js'), 'utf8');

function snapshot(readOnly, fields = {}) {
  const nodes = {pcard: {}, pring: {}, recent: {}};
  const document = {
    getElementById: id => nodes[id],
    querySelector: () => ({getAttribute: () => '/reading/tests'}),
  };
  const window = {};
  runInNewContext(source, {window, document});
  const go = readOnly ? {} : {url: '/reading/test/example'};
  const task = {...go, id: 17, title: '今日合成练习', status: 'pending', can_start: true, date: 'today', ...fields};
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

test('extra Cambridge 12 listening assignments link to their own section and receipt', () => {
  for (const material of ['ielts12_test5','ielts12_test6','ielts12_test7','ielts12_test8']) {
    const desktop_listening = {material, scope: 3};
    const link = 'href="/practice/desktop/listening/17/' + material + '/3"';
    assert(snapshot(true, {desktop_listening})[0].includes(link));
    assert(!snapshot(true, {desktop_listening, status: 'done'})[0].includes(link));
    desktop_listening.attempt = 2;
    assert(snapshot(true, {desktop_listening, status: 'done'})[0].includes(link));
  }
  for (const material of ['ielts12_test9', 'ielts13_test5', 'ielts12_test5_reading', ['ielts12_test5']]) {
    assert.doesNotMatch(snapshot(true, {desktop_listening: {material, scope: 3}})[0], /href=/);
  }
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
  Object.assign(context, {tasks: [], library: null, appView: true, owner: 'demo', desktop: true, mocks: [], freeDrafts: () => [],
    read: k => JSON.parse(values.get(k) || '{}')});
  const paper = 'ielts10_test1_reading';
  return {
    write(task, version, answers, updated, pending, total = 13) {
      const key = ['paper-v2', 'demo', 'reading', paper, task, 2].join(':');
      const prefix = key + ':round' + task;
      values.set(key, JSON.stringify({id: 'round' + task, version}));
      values.set(prefix + ':answers', JSON.stringify(answers));
      values.set(prefix + ':progress', JSON.stringify({total, updated, question: 'q1'}));
      if (pending) values.set(prefix + ':pending', JSON.stringify({answers}));
    },
    desk(ids, version, status = 'pending') {
      context.queue = {groups: {today: ids.map(id => ({id, title: 'Task ' + id, status, can_start: true, category: '雅思-阅读',
        desktop_reading: {material: paper, scope: 2, version}}))}};
      return runInNewContext(cut('  function draft(', '  function heading(') + cut('  function selection()', '  function home()') +
        cut('    tasks=Object.values(queue', '    books=catalogData') + 'selection();', context);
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

// The whole desk of the app, from the stored round to the words the student reads.
function shownDesk(selected) {
  const window = {}, nodes = {pcard: {}, pring: {}, recent: {}};
  const document = {getElementById: id => nodes[id], querySelector: () => null};
  for (const name of ['desktop_desk', 'desktop_tasks', 'desk_v2'])
    runInNewContext(readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8'), {window, document, URL});
  const view = window.PracticeDeskV2({tasks: selected.available, recent: [], history: [], today: '', readOnly: true, selection: selected,
    track: () => '#', html: v => String(v ?? ''), icon: () => '', symbol: () => '', heading: t => t.title, part: (k, n) => 'Passage ' + n});
  return (view.home([]) + nodes.recent.innerHTML).replace(/\s+/g, ' ');
}

test('an exam which the teacher has stopped is on the desk, without a way in', () => {
  const window = {};
  runInNewContext(readFileSync(require.resolve('../static/js/desktop_desk.js'), 'utf8'), {window});
  const row = (state, started = false) => window.DesktopDesk.schedule(
    [{id: 7, exam_name: '合成模考', desktop_exam: state, desktop_started: started}], false, String, () => '');
  assert.match(row('stopped'), /合成模考.*<small>老师已暂停本场模考</s);
  assert.doesNotMatch(row('stopped') + row(null), /<a\b|href=/);
  assert.match(row(null), /仅支持有效的雅思听读双科场次/);
  for (const [state, started, text] of [['listening', false, '考前检查'], ['reading', false, '继续模考'], ['finished', true, '查看成绩']]) {
    assert.match(row(state, started), new RegExp('href="/practice/desktop/exams/7".*' + text, 's'));
  }
});

test('nothing offers to continue a paper which would open empty', () => {
  for (const [revision, answers] of [['v1', {q1: 'old'}], ['v2', {}], [null]]) {
    const values = new Map(), {write, desk, open} = device(values);
    if (revision) write(1, revision, answers, 1000);
    const page = shownDesk(desk([1], 'v2', 'in_progress'));
    assert.match(page, /开始阅读/);
    assert.doesNotMatch(page, /继续练习|继续阅读|已答|进行中/);
    assert.match(page, /data-filter="ready"[^>]*>可开始 <small>1</);
    if (revision === 'v1') assert.notEqual(open(1, 'v2').payload.round_id, 'round1');
  }
  const values = new Map(), {write, desk} = device(values);
  write(1, 'v2', {q1: 'a'}, 1000);
  assert.match(shownDesk(desk([1], 'v2', 'in_progress')), /继续阅读/);
});

test('a refusal while the desk loads leads back to the entrance, in the app alone', async () => {
  const desk = readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
  const get = desk.slice(desk.indexOf('  const get = async'), desk.indexOf('  const read = k =>'));
  for (const desktop of [true, false]) for (const status of [401, 403, 426, 500, 503]) {
    let left = 0;
    const context = {desktop, appWindow: true, owner: 'synthetic', location: {pathname: '/practice/app/'},
      PracticeAccount: {leaveDesk: () => left++}, fetch: async () => ({status, ok: false})};
    await assert.rejects(runInNewContext(get + 'get("/api/practice/tasks")', context), /load/);
    assert.equal(left, Number(desktop && status < 500), desktop + ' ' + status);
  }
});

test('a blank paper which waits for its receipt says so', () => {
  for (const revision of ['v1', 'v2']) for (const total of [13, null]) {
    const values = new Map(), {write, desk} = device(values);
    write(1, revision, {}, 1000, true, total);
    const selected = desk([1, 2], 'v2');
    assert.equal(selected.next.id, 1);
    const page = shownDesk(selected);
    assert.match(page, /id="heroCount">上次交卷待核对</);
    assert.match(page, /data-task-id="1"[^>]*>.*?<small title="上次交卷待核对/);
    assert.match(page, /data-filter="resume"[^>]*>继续做 <small>1</);
    assert.doesNotMatch(page, /NaN|undefined|已答/);
  }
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
