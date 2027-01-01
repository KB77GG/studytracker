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

// `browser` is what a newer one adds to an element: a dialog, for instance.
const DIALOG = {open: false, showModal() { this.open = true; }};
function open(path, replies, stored = new Map(), browser = DIALOG, options = {}) {
  let dialog = null, sounds = 1;
  const alerts = [], went = [], asked = [], urls = [];
  const element = tag => ({tag, children: [], style: {}, text: '', ...browser,
    set textContent(value) { this.text = value; this.children = []; }, get textContent() { return this.text; },
    append(...nodes) { this.children.push(...nodes); }, remove() { dialog = null; }});
  const location = {pathname: path, search: options.search ?? '?token=t', href: 'http://localhost' + path,
    replace: to => went.push(to), reload: () => went.push('reload')};
  const reset = { click() { went.push('redo'); } };
  const context = {
    URL, URLSearchParams, AbortController, location, crypto: require('node:crypto').webcrypto,
    setTimeout: () => 0, clearTimeout() {}, addEventListener() {}, performance: {now: () => 0},
    alert: text => alerts.push(text), PracticeAccount: {owner: 'demo', leaveDesk: () => went.push('desk')},
    localStorage: {getItem: k => stored.get(k) ?? null, setItem: (k, v) => stored.set(k, v), removeItem: k => stored.delete(k)},
    document: {createElement: element, getElementById: id => (id === 'paperDelivery' ? dialog : id === 'resetBtn' ? reset : null),
      querySelectorAll: () => [{pause: () => { sounds = 0; }}], body: {append(node) { dialog = node; }}},
    fetch: async (url, options) => {
      asked.push(options.method || 'GET');
      urls.push(url);
      const {status = 200, ...data} = replies.shift();
      if (!status) throw new TypeError('offline');
      return {ok: status < 400, status, json: async () => data};
    }
  };
  context.PracticeAccount.request = context.fetch;
  context.window = context;
  runInNewContext(delivery + resume, context);
  const paper = context.PracticeResume.create(options.kind || 'reading', options.material || (options.free ? 'sample' : 'ielts11_test1_reading'), options.free ? null : '8', options.scope ?? 2,
    {task_type: 'assigned_task', can_write: !options.readOnly}, options.history, 'v1');
  const settle = () => new Promise(resolve => setImmediate(resolve));
  return {
    paper, stored, alerts, went, asked, urls, settle, sounds: () => sounds, account: context.PracticeAccount,
    pending: () => [...stored.keys()].filter(key => key.endsWith(':pending')),
    said: () => dialog && dialog.children.map(node => node.textContent), style: () => dialog.style.cssText,
    press(label) { dialog.children.find(node => node.textContent === label).onclick(); return settle(); },
    // As the pages do: whatever is not a receipt goes to the paper's own rule first.
    async submit() {
      const body = JSON.stringify({...paper.payload, answers: MINE, duration_seconds: 9});
      const response = await paper.delivery.send(path + '/submit', {method: 'POST', body});
      return response && !response.ok ? paper.conflict((await response.json()).error) : response;
    }
  };
}

const SUMMARY = '?history_summary=8&history_number=3', RETURN = '/practice/app/#review-all?needs=1';
function oldPaper(kind, material, scope, search = SUMMARY, update = {}) {
  const receipt = {
    ok: true, kind, scope_number: scope, current_review_version: 'v1', review: {id: material},
    submission: {task_id: 8, attempt_count: 3, test_id: material, answers: MINE,
      results: [{numbers: [3], value: 'April', answer: 'May'}], correct_count: 1, total_count: 2},
    ...update
  };
  return open('/' + kind + '/test/' + material, [receipt], new Map(), DIALOG,
    {kind, material, scope, search, history:'summary', free:true, readOnly:true});
}

test('older summaries and attempts open the exact checked paper without a draft or a submission version', async () => {
  for (const [kind, material, scope] of [['reading','ielts11_test1_reading',2],
    ['listening','ielts11_test1',0], ['listening','jfdr6_test1',1]]) {
    const unit = scope ? '&' + (kind === 'reading' ? 'passage' : 'section') + '=' + scope : '';
    for (const [query, path] of [[SUMMARY,'summary/8/3/' + kind], ['?history_attempt=42','attempt/42']]) {
      const p = oldPaper(kind, material, scope, query + unit);
      const data = await (await p.paper.delivery.readHistory()).json();
      assert.equal(data.material_version, undefined);
      assert.equal(p.paper.delivery.summary(data), false);
      assert.equal(data.submission.answers.q3, 'April');
      assert.equal(data.submission.results[0].answer, 'May');
      p.paper.finish(data.submission, data.attempt_id);
      assert.deepEqual([p.asked, p.urls, p.stored.size, p.said()], [['GET'], ['/api/practice/history/' + path], 0, null]);
    }
  }
});

test('an old score remains visible if verification failed or the paper changed while the page was open', async () => {
  for (const kind of ['reading','listening']) {
    for (const update of [{review_unavailable:'legacy_unavailable', review:null}, {current_review_version:'v2'}]) {
      const p = oldPaper(kind, 'sample', 0, SUMMARY + '&practice_return=' + encodeURIComponent(RETURN), update);
      const data = await (await p.paper.delivery.readHistory()).json();
      for (const view of [p, open('/' + kind + '/test/sample', [], new Map(), DIALOG, {kind})]) {
        assert.equal(view.paper.delivery.summary(data), true);
        assert.equal(view.said()[0], '成绩已保存');
        assert.match(view.said()[1], /这份旧作业暂时不能看解析，请联系老师。第 3 次作答/);
        assert.ok(view.said()[1].includes(kind === 'reading' ? '答对 1 / 2 题' : '得分 1 / 2 分'));
        assert.deepEqual(view.said().slice(2), [view === p ? '返回练习记录' : '返回练习']);
        assert.equal(view.sounds(), 0);
      }
      await p.press('返回练习记录');
      assert.deepEqual([p.went, p.stored.size], [[RETURN], 0]);
    }
  }
});

test('missing, duplicate and conflicting history keys never open today’s submission', async () => {
  for (const query of ['?history_summary=8','?history_number=3','?history_attempt=', '?history_attempt=1&history_attempt=2',
    '?history_summary=0&history_number=3','?history_summary=8&history_number=03','?history_summary=8&history_number=9007199254740992',
    ...['history_attempt=2','history_summary=8','history_number=3','task_id=8','token=t','passage=1','section=2'].map(extra => SUMMARY + '&' + extra)]) {
    const p = oldPaper('reading', 'sample', 2, query);
    assert.equal(await p.paper.delivery.readHistory(), null, query);
    assert.deepEqual([p.asked, p.stored.size, p.said()[0]], [[], 0, '无法打开这条练习记录']);
  }
});

test('a different account, task, sitting, paper or section never supplies the review', async () => {
  const sub = {task_id:8, attempt_count:3, test_id:'sample', answers:MINE, results:[{}]};
  for (const update of [{status:0}, {status:404}, {kind:'listening'}, {scope_number:0}, {review:{id:'other'}},
    ...[{task_id:2}, {attempt_count:2}, {test_id:'other'}, {results:[]}].map(change => ({submission:{...sub, ...change}}))]) {
    const p = oldPaper('reading', 'sample', 2, SUMMARY, update);
    assert.equal(await p.paper.delivery.readHistory(), null);
    assert.deepEqual([p.asked, p.stored.size, p.said()[0]], [['GET'], 0, '无法打开这条练习记录']);
  }
  const p = oldPaper('reading', 'sample', 2);
  const answer = p.paper.delivery.readHistory();
  p.account.stale = true;
  assert.equal(await answer, null);
  assert.deepEqual([p.asked, p.stored.size, p.said()], [['GET'], 0, null]);
});

test('an old free submission keeps its score and can start again with the current paper', async () => {
  const report = {review_unavailable:'version_unverified', submission:{attempt_count:1, correct_count:1, total_count:2}};
  for (const kind of ['reading', 'listening']) {
    const p = open('/' + kind + '/test/sample', [], new Map(), DIALOG, {kind, free:true});
    assert.equal(p.paper.delivery.summary(report), true);
    assert.match(p.said()[1], /1 \/ 2/);
    assert.deepEqual(p.said().slice(2), ['用当前题目重做', '返回练习']);
    assert.deepEqual(p.went, []);
    await p.press('用当前题目重做');
    assert.deepEqual(p.went, ['redo']);
    assert.deepEqual(p.asked, []);
  }
});

test('an unavailable historical, read-only or assigned paper offers no new attempt', () => {
  for (const [path, options] of [[WEB, {free:true, history:'8'}], [WEB, {free:true, readOnly:true}],
    [WEB, {}], [DESKTOP, {free:true}]]) {
    const p = open(path, [], new Map(), DIALOG, options);
    assert.equal(p.paper.delivery.summary({review_unavailable:'version_unverified', submission:{}}), true);
    assert.deepEqual(p.said().slice(2), [path === WEB ? '返回练习' : '返回学习桌']);
  }
});

test('the app says that another round counts, and waits for the student', async () => {
  for (const error of ['stale_round', 'round_conflict']) {
    const p = open(DESKTOP, [{status: 409, error}]);
    assert.equal(await p.submit(), true);
    assert.equal(p.said()[0], '这份作业已经交过卷');
    assert.match(p.said()[1], /本页的作答没有提交，也不计入成绩/);
    assert.deepEqual(p.went, [], 'the answers stay in sight until the student goes on');
    assert.equal(p.sounds(), 0);
    assert.deepEqual([p.alerts, p.pending()], [[], []]);
    await p.press('返回学习桌');
    assert.deepEqual(p.went, ['/practice/desktop/']);
    assert.equal(p.stored.has('paper-v2:demo:reading:ielts11_test1_reading:8:2'), false, 'no draft is offered again');
  }
});

// Opening the page anew would lead to the entrance while the app is paused or has to be updated.
const THEIRS = {ok: true, received: true, attempt_id: 31, material_version: 'v1',
  submission: {task_id: 8, attempt_count: 1, answers: {q3: 'May', q4: 'iron'}}};
async function refused(...replies) {
  const p = open(DESKTOP, [{status: 409, error: 'stale_round'}, ...replies]);
  p.shown = [];
  p.paper.delivery.check(async response => {
    const data = await response.json();
    p.shown.push(data);
    p.paper.finish(data.submission, data.attempt_id);
  });
  await p.submit();
  await p.press('查看已交的结果');
  await p.settle();
  return p;
}

test('the result which counts is shown by the page which is open', async () => {
  const p = await refused(THEIRS);
  assert.deepEqual([p.shown, p.said(), p.went], [[THEIRS], null, []]);
  assert.deepEqual([p.asked, p.urls[1]], [['POST', 'GET'], DESKTOP + '/submission'], 'the latest one, not that of this round');
  assert.ok([...p.stored.values()].includes(JSON.stringify(MINE)), 'what was written here is kept');
  assert.equal([...p.stored.keys()].some(key => key.startsWith('paper-history')), false, 'and does not belong to that receipt');
});

test('a result which cannot be read right now is asked for again', async () => {
  for (const failure of [{status: 0}, {status: 503, error: 'integrity_unavailable'}]) {
    const p = await refused(failure, failure, THEIRS);
    for (let i = 0; i < 2; i++) {
      assert.deepEqual([p.said()[0], p.said().slice(2)], ['暂时打不开已交的结果', ['再试一次', '返回学习桌']]);
      assert.match(p.said()[1], /成绩已经收到/);
      await p.press('再试一次');
      await p.settle();
    }
    assert.deepEqual([p.shown.length, p.said(), p.went], [1, null, []]);
  }
});

test('the page says what else may have happened meanwhile', async () => {
  const exam = await refused({status: 409, error: 'exam_active'});
  assert.deepEqual([exam.shown, exam.went], [[], ['desk']]);
  const other = await refused({status: 403, error: 'desktop_not_enabled'});
  assert.deepEqual([other.shown, other.said()[0]], [[], '需要重新核实权限']);
  const taken = await refused({ok: true, received: false, submission: null});
  assert.deepEqual([taken.shown, taken.said()[0]], [[], '作业已有变化']);
});

test('nothing is shown once another account has signed in', async () => {
  const p = open(DESKTOP, [{status: 409, error: 'stale_round'}, THEIRS]);
  let shown = 0;
  p.paper.delivery.check(() => { shown++; });
  await p.submit();
  p.account.stale = true;
  await p.press('查看已交的结果');
  await p.settle();
  assert.deepEqual([shown, p.asked], [0, ['POST', 'GET']]);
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

test('an iPad which has no dialogs hands in as well, with the words laid over the paper', async () => {
  const received = {...THEIRS, submission: {task_id: 8, attempt_count: 1, answers: MINE}};
  const p = open(WEB, [received], new Map(), {});
  const response = await p.submit();
  assert.deepEqual([(await response.json()).attempt_id, p.said(), p.pending()], [31, null, []]);

  const lost = open(WEB, [{status: 0}, {status: 0}, received], new Map(), {}), shown = [];
  lost.paper.delivery.check(async reply => shown.push((await reply.json()).attempt_id));
  await lost.submit();
  assert.deepEqual([lost.said()[0], lost.pending().length], ['交卷结果待确认', 1]);
  for (const edge of ['top', 'right', 'bottom', 'left']) assert.match(lost.style(), new RegExp(`;${edge}:0`));
  await lost.press('核对回执');
  await lost.settle();
  assert.deepEqual([shown, lost.said(), lost.pending()], [[31], null, []]);
});
