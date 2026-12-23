// What a student is told when another round of the same paper counts already, on the website and
// in the desktop app. Both shipped scripts run here; the server is a list of replies.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const test = require('node:test');
const {runInNewContext} = require('node:vm');

const [resume, delivery] = ['practice_resume', 'practice_delivery'].map(name =>
  readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8'));
const WEB = '/reading/test/ielts11_test1_reading', DESKTOP = '/practice/desktop/reading/8/ielts11_test1_reading/2';
const MINE = {q3: 'April', q4: 'steel'};

function open(path, replies, stored = new Map()) {
  let dialog = null, sounds = 1;
  const alerts = [], went = [], asked = [];
  const element = tag => ({tag, children: [], style: {}, textContent: '', open: false,
    append(...nodes) { this.children.push(...nodes); }, replaceChildren() { this.children = []; },
    showModal() { this.open = true; }, remove() { dialog = null; }});
  const location = {pathname: path, search: '?token=t', href: 'http://localhost' + path,
    replace: to => went.push(to), reload: () => went.push('reload')};
  const context = {
    URL, URLSearchParams, AbortController, location, crypto: require('node:crypto').webcrypto,
    setTimeout: () => 0, clearTimeout() {}, addEventListener() {}, performance: {now: () => 0},
    alert: text => alerts.push(text), PracticeAccount: {owner: 'demo', leaveDesk: () => went.push('desk')},
    localStorage: {getItem: k => stored.get(k) ?? null, setItem: (k, v) => stored.set(k, v), removeItem: k => stored.delete(k)},
    document: {createElement: element, getElementById: id => (id === 'paperDelivery' ? dialog : null),
      querySelectorAll: () => [{pause: () => { sounds = 0; }}], body: {append(node) { dialog = node; }}},
    fetch: async (url, options) => {
      asked.push(options.method || 'GET');
      const {status = 200, ...data} = replies.shift();
      if (!status) throw new TypeError('offline');
      return {ok: status < 400, status, json: async () => data};
    }
  };
  context.window = context;
  runInNewContext(delivery + resume, context);
  const paper = context.PracticeResume.create('reading', 'ielts11_test1_reading', '8', 2,
    {task_type: 'assigned_task', can_write: true}, null, 'v1');
  const settle = () => new Promise(resolve => setImmediate(resolve));
  return {
    paper, stored, alerts, went, asked, settle, sounds: () => sounds,
    pending: () => [...stored.keys()].filter(key => key.endsWith(':pending')),
    said: () => dialog && dialog.children.map(node => node.textContent),
    press(label) { dialog.children.find(node => node.textContent === label).onclick(); return settle(); },
    // As the pages do: whatever is not a receipt goes to the paper's own rule first.
    async submit() {
      const body = JSON.stringify({...paper.payload, answers: MINE, duration_seconds: 9});
      const response = await paper.delivery.send(path + '/submit', {method: 'POST', body});
      return response && !response.ok ? paper.conflict((await response.json()).error) : response;
    }
  };
}

test('the app says that another round counts, and waits for the student', async () => {
  for (const error of ['stale_round', 'round_conflict']) {
    const p = open(DESKTOP, [{status: 409, error}]);
    assert.equal(await p.submit(), true);
    assert.equal(p.said()[0], '这份作业已经交过卷');
    assert.match(p.said()[1], /本页的作答没有提交，也不计入成绩/);
    assert.deepEqual(p.went, [], 'the answers stay in sight until the student goes on');
    assert.equal(p.sounds(), 0);
    assert.deepEqual([p.alerts, p.pending()], [[], []]);
    await p.press('查看已交的结果');
    await p.press('返回学习桌');
    assert.deepEqual(p.went, ['reload', '/practice/desktop/']);
    assert.equal(p.stored.has('paper-v2:demo:reading:ielts11_test1_reading:8:2'), false, 'no draft is offered again');
  }
});

test('the app does not claim a result when the assignment itself was changed', async () => {
  const p = open(DESKTOP, [{status: 409, error: 'task_changed'}]);
  assert.equal(await p.submit(), true);
  assert.deepEqual([p.said()[0], p.said().slice(2)], ['作业已有变化', ['返回学习桌']]);
});

test('the website goes on with its own message and opens the latest receipt', async () => {
  const p = open(WEB, [{status: 409, error: 'stale_round'}]);
  assert.equal(await p.submit(), true);
  assert.match(p.alerts[0], /本页没有覆盖新记录.*请点击重做/);
  assert.deepEqual([p.said(), p.went], [null, ['http://localhost' + WEB]]);
});

test('an answer which was lost, and handed in elsewhere since, is not asked for again and again', async () => {
  for (const path of [WEB, DESKTOP]) {
    const unknown = {ok: true, received: false};
    const p = open(path, [{status: 0}, unknown, unknown, {status: 409, error: 'stale_round'}]);
    assert.equal(await p.submit(), null);
    assert.equal(p.said()[0], '暂未查到本轮交卷');
    assert.equal(p.pending().length, 1);
    await p.press('重试本次交卷');
    await p.settle();
    await p.settle();
    assert.deepEqual([p.asked, p.pending()], [['POST', 'GET', 'GET', 'POST'], []]);
    assert.equal(path === WEB ? p.alerts.length : p.said()[0], path === WEB ? 1 : '这份作业已经交过卷');
    const later = open(path, [], p.stored);
    assert.equal(later.paper.delivery.check(() => {}), false, 'the paper opens as usual');
    assert.equal(later.said(), null);
  }
});

test('a mock exam which has begun comes first, and the answers stay for later', async () => {
  const busy = {status: 409, error: 'exam_active'};
  const p = open(DESKTOP, [busy]);
  assert.equal(await p.submit(), null, 'the page shows no error code');
  assert.deepEqual([p.went, p.pending()], [['desk'], []]);
  assert.ok([...p.stored.values()].some(value => value === JSON.stringify(MINE)), 'the draft is kept');
  // It may have been received before the exam began: that is asked again afterwards.
  const lost = open(DESKTOP, [{status: 0}, busy]);
  await lost.submit();
  assert.deepEqual([lost.went, lost.pending().length], [['desk'], 1]);
});

test('a wrong account keeps the answers which were not received', async () => {
  const p = open(DESKTOP, [{status: 409, error: 'identity_changed'}]);
  await p.submit();
  assert.equal(p.said()[0], '需要重新核实权限');
  assert.equal(p.pending().length, 1);
});
