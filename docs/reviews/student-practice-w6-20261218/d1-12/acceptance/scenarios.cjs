'use strict';

async function enterReading(t) {
  await t.shot('desk');
  await t.click('#examSchedule a');
  for (const listening of [true, false]) {
    await t.see('#pledge');
    if (listening) { await t.click('#sound'); await t.until(() => t.run("!document.querySelector('#heard').disabled"), 'sound'); await t.click('#heard'); }
    await t.click('#pledge');
    await t.click('#prepare');
    await t.click('#start');
    await t.see('#desk', 20000);
    if (listening) { await t.see('#manual', 40000); await t.click('#manual'); await t.click('#submit');
      await t.until(() => t.run("document.querySelector('#mode')&&!document.querySelector('#intro').hidden"), 'reading intro', 20000); }
  }
  return t.run(() => ({focus: document.hasFocus(), hidden: document.hidden, guard: document.querySelector('#guard').textContent}));
}
async function absence(t, leave) {
  const before = await enterReading(t);
  before.focused = t.win.isFocused();
  await t.sleep(1500);
  await leave();
  await t.see('#desk', 20000);
  await t.sleep(4000);
  return {before, guard: await t.text('#guard'), blocked: await t.run("!document.querySelector('#blocked').hidden")};
}
// An exam window stays open. Quitting the app still works.
exports.close = async t => {
  const {app} = require('electron'), {assert} = t;
  await enterReading(t);
  const page = t.wc.getURL();
  t.win.close();
  await t.sleep(1500);
  assert.equal(t.win.isDestroyed(), false);
  assert.equal(t.win.isVisible(), true);
  assert.equal(t.wc.getURL(), page);
  const out = {warning: await t.text('#warning'), guard: await t.text('#guard')};
  assert.match(out.warning, /考试进行中不能关闭窗口/);
  await t.shot('close');
  out.quit = await new Promise(done => {
    app.once('will-quit', e => { e.preventDefault(); done(t.win.isDestroyed()); });
    app.quit();
  });
  assert.equal(out.quit, true);
  return out;
};
// The library file is edited, then deleted, while the student is reading.
exports.edited = async t => {
  const fs = require('node:fs'), {assert} = t, out = {};
  await enterReading(t);
  const original = JSON.parse(fs.readFileSync(t.extra.paper, 'utf8'));
  const [first, second] = original.passages[0].groups[0].questions;
  const type = (q, value) => t.call((id, v) => {
    const field = document.querySelector('#desk [data-answer="' + id + '"]');
    field.value = v;
    field.dispatchEvent(new Event('input', {bubbles: true}));
  }, String(q.id), value);
  const saved = () => t.sleep(500).then(() => t.until(async () => /已保存/.test(await t.text('#save')), 'saved'));
  await type(first, first.answer);
  await saved();
  const edited = structuredClone(original);
  Object.assign(edited.passages[0].groups[0].questions[0], {title: 'EDITED QUESTION', answer: 'different'});
  fs.writeFileSync(t.extra.paper, JSON.stringify(edited));
  await type(second, second.answer);
  await saved();
  fs.unlinkSync(t.extra.paper);
  t.win.destroy();
  t.reopen();
  await t.focus();
  await t.until(() => t.run("location.pathname.includes('/exams/')"), 'back');
  await t.see('#desk', 20000);
  out.edited = await t.run("document.querySelector('#desk').textContent.includes('EDITED QUESTION')");
  assert.equal(out.edited, false);
  await t.shot('edited-resumed');
  await t.click('#manual');
  await t.click('#submit');
  await t.see('#receipt', 20000);
  out.receipt = (await t.text('#receipt')).replace(/\s+/g, ' ').slice(0, 300);
  await t.shot('edited-receipt');
  return out;
};
// Page time stays correct across a reopened page and an absence without network.
exports.clock = async t => {
  const {assert, sleep} = t, real = Date.now, hour = 3600000, out = {};
  let moved = 0;
  Date.now = () => real() - moved;
  const patch = () => '(() => { const real = Date.realNow || (Date.realNow = Date.now); Date.now = () => real() - ' + moved + '; })()';
  const away = async ms => { t.win.hide(); await sleep(ms); };
  const back = async () => { t.win.show(); await t.focus(); await t.see('#desk', 20000); await sleep(3500); };
  await enterReading(t);
  await away(600);
  await back();
  out.flap = await t.text('#guard');
  t.win.destroy();
  moved = hour;
  t.reopen();
  t.wc.debugger.attach();
  const cdp = (m, p) => t.wc.debugger.sendCommand(m, p);
  await cdp('Page.enable');
  await cdp('Page.addScriptToEvaluateOnNewDocument', {source: patch()});
  await t.focus();
  await t.until(() => t.run("location.pathname.includes('/exams/')"), 'back');
  // On a quick machine the page is there before its clock has been moved.
  if (!await t.run('!!Date.realNow')) t.wc.reload();
  await t.until(() => t.run('!!Date.realNow'), 'moved clock');
  await t.see('#desk', 20000);
  out.moved = await t.run('Math.round((Date.realNow() - Date.now()) / 1000)');
  assert.equal(out.moved, 3600);
  await sleep(1500);
  await away(6000);
  await back();
  out.reopened = await t.text('#guard');
  assert.match(out.reopened, /离开 1 次/);
  let lose = true;
  t.wc.debugger.on('message', (_e, method, p) => {
    if (method === 'Fetch.requestPaused') cdp(lose ? 'Fetch.failRequest' : 'Fetch.continueRequest', {requestId: p.requestId, ...(lose && {errorReason: 'InternetDisconnected'})}).catch(() => {});
  });
  await cdp('Fetch.enable', {patterns: [{urlPattern: '*'}]});
  await away(3000);
  moved = 2 * hour;
  await t.run(patch());
  await sleep(3000);
  t.win.show();
  await t.focus();
  await sleep(1000);
  lose = false;
  await sleep(5000);
  await t.see('#desk', 20000);
  out.offline = await t.text('#guard');
  assert.match(out.offline, /离开 2 次/);
  Date.now = real;
  return out;
};
/* The teacher works in a browser on the ordinary site, over HTTP and with a session of their own. */
function teacher(t) {
  const http = require('node:http'), {port} = new URL(t.origin);
  let cookie = '';
  const send = (method, path, body, type) => new Promise((done, fail) => {
    const headers = {Host: 'localhost:' + port, Cookie: cookie, ...(body && {'Content-Type': type, 'Content-Length': Buffer.byteLength(body)})};
    const req = http.request({host: '127.0.0.1', port, method, path, headers}, res => {
      const fresh = (res.headers['set-cookie'] || []).map(c => c.split(';')[0]);
      if (fresh.length) cookie = fresh.join('; ');
      let text = '';
      res.on('data', part => { text += part; }).on('end', () => done({status: res.statusCode, text}));
    });
    req.on('error', fail).end(body);
  });
  const at = (exam, sid) => '/admin/mock-exams/' + exam + '/sessions/' + sid;
  return {
    login: () => send('POST', '/login', new URLSearchParams({username: t.input.teacher, password: t.input.password}).toString(), 'application/x-www-form-urlencoded'),
    status: async (exam, sid) => JSON.parse((await send('GET', at(exam, sid) + '/replacement')).text).replacement,
    // The button at the exam stops it, or opens it again.
    toggle: async exam => JSON.parse((await send('POST', '/admin/mock-exams/' + exam + '/toggle-active')).text).is_active,
    async replace(exam, sid, papers) {
      const panel = (await send('GET', at(exam, sid) + '/replace')).text;
      const [, version, request_id] = panel.match(/data-version="(\w+)" data-request="(\w+)"/);
      const form = Object.fromEntries(Object.entries(papers).flatMap(([k, id]) => [[k + '_source', 'existing'], [k + '_test_id', id]]));
      const reply = await send('POST', at(exam, sid) + '/replace', JSON.stringify({version, request_id, mode: 'choose', form}), 'application/json');
      t.assert.equal(reply.status, 200, reply.text);
      return {...JSON.parse(reply.text).replacement, at: Date.now()};
    }
  };
}
async function beginListening(t) {
  await t.see('#pledge');
  await t.click('#sound');
  await t.until(() => t.run("!document.querySelector('#heard').disabled"), 'sound');
  await t.click('#heard'); await t.click('#pledge'); await t.click('#prepare'); await t.click('#start');
  await t.see('#desk', 20000);
}
const onExam = sid => "location.pathname==='/practice/desktop/exams/" + sid + "'&&!document.querySelector('#intro').hidden";
// Another paper while the recording plays, and again while the app is closed.
exports.replaced = async t => {
  const {assert, extra} = t, out = {}, staff = teacher(t);
  await staff.login();
  await t.click('#examSchedule a');
  await beginListening(t);
  await t.until(() => t.run("!document.querySelector('#audio').paused&&document.querySelector('#audio').currentTime>1"), 'playing');
  const first = await staff.replace(extra.shared, extra.exam, extra.spare);
  await t.until(() => t.run("/老师已为你更换试卷/.test(document.querySelector('#reason').textContent)"), 'notice', 9000);
  out.latency = Date.now() - first.at;
  assert(out.latency < 5500, String(out.latency));
  assert.deepEqual(await t.run("[document.querySelector('#audio').paused,document.querySelector('#desk').hidden]"), [true, true]);
  await t.shot('replaced-notice');
  await t.until(() => t.run(onExam(first.session_id)), 'new preparation page', 12000);
  assert.match(await t.text('#intro'), /老师已为你更换试卷，原场不计成绩。准备好后再开始。/);
  assert.equal(await t.text('#clock'), '');
  await t.until(async () => (await staff.status(extra.shared, extra.exam)).state === 'received', 'receipt', 9000);
  await t.shot('replaced-arrived');
  // Nothing runs, so the student may look at the desk and come back.
  await t.click('#intro .actions a');
  await t.until(() => t.run(HOME), 'desk');
  await t.click('#examSchedule a');
  await t.until(() => t.run(onExam(first.session_id)), 'back');
  await beginListening(t);
  assert.equal((await staff.status(extra.shared, extra.exam)).state, 'started');
  // The new exam holds the window like any other.
  t.win.close();
  await t.sleep(500);
  assert.equal(t.win.isDestroyed(), false);
  t.win.destroy();
  const second = await staff.replace(first.exam_id, first.session_id, extra.old);
  await t.sleep(5000);
  assert.equal((await staff.status(first.exam_id, first.session_id)).state, 'waiting');
  t.reopen();
  await t.focus();
  await t.until(() => t.run(onExam(second.session_id)), 'after a restart', 15000);
  await t.until(async () => (await staff.status(first.exam_id, first.session_id)).state === 'received', 'second receipt', 9000);
  await t.shot('replaced-restarted');
  out.failures = t.failures.filter(([, path, code]) => path.includes('/exams/') && code !== 409);
  assert.deepEqual(out.failures, []);
  return out;
};
// The new recording is lost before the start: no clock, and the page goes on once it is back.
exports.lost = async t => {
  const fs = require('node:fs'), {assert, extra} = t, out = {}, staff = teacher(t), away = extra.recording + '.away';
  const lost = () => t.until(() => t.run("!document.querySelector('#blocked').hidden&&document.querySelector('#intro').hidden"), 'blocked');
  const back = () => t.until(() => t.run("document.querySelector('#blocked').hidden&&!document.querySelector('#start').hidden&&!document.querySelector('#start').disabled"), 'recovered', 14000);
  await staff.login();
  await t.click('#examSchedule a');
  await t.see('#pledge');
  const link = await staff.replace(extra.shared, extra.exam, extra.spare);
  await t.until(() => t.run(onExam(link.session_id)), 'new preparation page', 15000);
  await t.click('#sound');
  await t.until(() => t.run("!document.querySelector('#heard').disabled"), 'sound');
  await t.click('#heard'); await t.click('#pledge');
  fs.renameSync(extra.recording, away);
  await t.click('#prepare');
  await lost();
  assert.match(await t.text('#blocked'), /试卷或录音暂不可用.*还没有开始计时。请告诉监考人员，试卷和录音恢复后这里会自动继续。/s);
  assert.match((await staff.status(extra.shared, extra.exam)).trouble, /听力第 1 部分的录音缺失.*学生还没有开始计时/);
  await t.shot('lost-waiting');
  await t.click('#retry');
  await t.until(async () => /还没有恢复，稍后会自动再试/.test(await t.text('#notice')), 'answer to a try by hand');
  fs.renameSync(away, extra.recording);
  const from = Date.now();
  await back();
  out.recovered = Date.now() - from;
  assert.match(await t.text('#notice'), /试卷和录音已恢复，可以开始了。/);
  await t.shot('lost-recovered');
  assert.equal((await staff.status(extra.shared, extra.exam)).trouble, null);
  // Once more, between the check and the start.
  fs.renameSync(extra.recording, away);
  await t.click('#start');
  await lost();
  assert.equal(await t.text('#clock'), '');
  fs.renameSync(away, extra.recording);
  await back();
  await t.click('#start');
  await t.see('#desk', 20000);
  await t.until(() => t.run("!document.querySelector('#audio').paused"), 'playing');
  out.failures = t.failures.filter(([, path, code]) => path.includes('/exams/') && code !== 409);
  assert.deepEqual(out.failures, []);
  return out;
};
// The teacher stops the exam: the section which runs goes on, the next one waits until it is open again.
exports.stopped = async t => {
  const {assert, extra} = t, out = {}, staff = teacher(t);
  const toggle = async active => assert.equal(await staff.toggle(extra.shared), active);
  const waits = () => t.until(async () => /老师已暂停本场模考/.test(await t.text('#reason')) && t.run("!document.querySelector('#blocked').hidden&&document.querySelector('#intro').hidden"), 'told', 9000);
  const held = async () => { t.win.close(); await t.sleep(400); return !t.win.isDestroyed(); };
  await staff.login();
  await t.click('#examSchedule a');
  await beginListening(t);
  await toggle(false);
  await t.sleep(1500);
  assert.equal(await held(), true);
  assert.deepEqual(await t.run("[document.querySelector('#audio').paused,document.querySelector('#desk').hidden]"), [false, false]);
  await t.see('#manual', 40000);
  await t.click('#manual'); await t.click('#submit');
  await waits();
  assert.equal(await t.text('#help'), '听力已交卷，阅读还没有开始计时。请联系老师，恢复后这里会自动继续。');
  assert.equal(await t.text('#clock'), '');
  await t.shot('stopped-waiting');
  // No clock runs, so the student may leave. The desk names the exam and has no way into it.
  await t.click('#leave');
  await t.until(() => t.run(HOME), 'desk');
  assert.match(await t.text('#examSchedule'), /老师已暂停本场模考/);
  assert.equal(await t.run("document.querySelectorAll('#examSchedule a').length"), 0);
  await t.shot('stopped-desk');
  await toggle(true);
  t.wc.reload();
  await t.until(() => t.run(onExam(extra.exam)), 'back in the exam', 12000);
  // Stopped while the student reads the rules: the next step says so, and the page goes on by itself.
  await toggle(false);
  await t.click('#pledge'); await t.click('#prepare');
  await waits();
  await toggle(true);
  await t.until(() => t.run(onExam(extra.exam)), 'open again', 12000);
  await t.click('#pledge'); await t.click('#prepare'); await t.click('#start');
  await t.see('#desk', 20000);
  await toggle(false);
  await t.call(id => {
    const field = document.querySelector('#desk [data-answer]');
    field.value = id;
    field.dispatchEvent(new Event('input', {bubbles: true}));
  }, 'synthetic');
  await t.until(async () => /^已保存到服务器/.test(await t.text('#save')), 'saved');
  assert.equal(await held(), true);
  // The app is closed and opened: the running section comes first.
  t.win.destroy();
  t.reopen();
  await t.focus();
  await t.until(() => t.run("location.pathname.includes('/exams/')&&!document.querySelector('#desk').hidden"), 'the running section', 20000);
  assert.equal(await t.call(() => document.querySelector('#desk [data-answer]').value), 'synthetic');
  await t.click('#manual'); await t.click('#submit');
  await t.see('#receipt', 20000);
  await t.shot('stopped-receipt');
  out.guard = await t.text('#guard');
  out.failures = t.failures.filter(([, path, code]) => path.includes('/exams/') && code !== 409);
  assert.deepEqual(out.failures, []);
  return out;
};
exports.hide = t => absence(t, async () => { t.win.hide(); await t.sleep(12000); t.win.show(); await t.focus(); });

const HOME = "location.pathname==='/practice/desktop/'&&document.querySelector('#content')?.getAttribute('aria-busy')==='false'";
const row = id => '#practiceAssignedTasks [data-task-id="' + id + '"]';
async function toDesk(t, how) { await how(); await t.until(() => t.run(HOME), 'desk'); await t.sleep(150); }
const measure = t => t.run(async () => {
  const from = performance.now();
  const response = await fetch('/api/practice/tasks', {cache: 'no-store', headers: {'X-Practice-Owner': PracticeAccount.owner}});
  const text = await response.text();
  return {ms: Math.round(performance.now() - from), bytes: text.length,
    rows: document.querySelectorAll('.practice-task').length, unique: new Set([...document.querySelectorAll('.practice-task')].map(e => e.dataset.taskId)).size,
    height: document.documentElement.scrollHeight, overflow: document.documentElement.scrollWidth > innerWidth};
});
const reviews = t => t.run(() => [...document.querySelectorAll('.review-row')].map(e => [e.tagName, e.getAttribute('href'), e.textContent.replace(/\s+/g, ' ').trim()]));
exports.HOME = HOME;
exports.baseline100 = async t => { await t.shot('home'); return measure(t); };
exports.baseline = async t => {
  const first = await measure(t);
  await t.shot('home');
  await t.click(row(t.extra.twinA));
  await t.until(() => t.run("location.pathname.includes('/reading/')"), 'paper');
  await t.sleep(1500);
  await t.shot('paper');
  return {first, reviews: await reviews(t), controls: await t.run(() => [...document.querySelectorAll('button,input,a[href]')].filter(e => e.getClientRects().length).map(e => [e.tagName, e.id, e.name, e.dataset.qid, e.textContent.trim().slice(0, 14)]))};
};
// Answers by typing into the paper's own controls and using its own hand-in button.
async function fill(t, answers) {
  for (const [name, value] of Object.entries(answers)) {
    await t.run('document.querySelector(' + JSON.stringify('input[data-qid="' + name + '"]') + ').focus()');
    await t.type(value);
  }
  await t.sleep(500);
}
async function handIn(t) {
  await t.click('#submitBtn');
  await t.sleep(300);
  await t.run("document.querySelector('#spConfirm')?.click()");
  await t.until(() => t.run("document.body.dataset.receipt||document.querySelector('#spReview')?.getClientRects().length>0&&/复盘|答对|得分/.test(document.querySelector('#spReview').textContent)"), 'receipt', 12000);
  await t.sleep(400);
}
const goHome = t => toDesk(t, () => t.run("location.assign('/practice/desktop/')"));
const readRow = (t, id) => t.run('(e=>e&&[e.tagName,e.getAttribute("href"),e.textContent.replace(/\\s+/g," ").trim()])(document.querySelector(\'.practice-task[data-task-id="' + id + '"]\'))');
exports.twins = async t => {
  const {twinA, twinB, listen, tree} = t.extra, seen = {};
  for (const [id, a, b] of [[twinA, 'April', 'steel'], [twinB, 'May', 'iron']]) {
    await t.click(row(id));
    await t.see('input[data-qid="q3"]');
    await fill(t, {q3: a, q4: b});
    await handIn(t);
    seen[id] = await t.run("[location.pathname, document.body.dataset.receipt]");
    await goHome(t);
  }
  seen.reviews = await reviews(t);
  await t.click(row(listen));
  await t.see('#submitBtn');
  await t.until(() => t.run("!!document.querySelector('#practiceView input:not([type=range])')"), 'listening inputs');
  await handIn(t);
  await t.shot('listening-review');
  await goHome(t);
  seen.afterListening = await reviews(t);
  seen.row = await readRow(t, listen);
  await t.shot('twins');
  // The same id now holds a different paper.
  const fs = require('node:fs'), file = tree + '/static/listening_tests/ielts17_test1.json';
  const paper = JSON.parse(fs.readFileSync(file));
  paper.sections[1].groups[0].questions[0].title = 'A changed question';
  fs.writeFileSync(file, JSON.stringify(paper));
  await goHome(t);
  seen.changedRow = await readRow(t, listen);
  await t.click(row(listen));
  await t.until(() => t.run("location.pathname.includes('/listening/')"), 'changed page');
  await t.sleep(300);
  seen.changedPage = (await t.text('main') || await t.text('body')).slice(0, 80);
  return seen;
};

// --- D1.12 -----------------------------------------------------------------------------------
const flat = 's => s.replace(/\\s+/g, " ").trim()';
const board = t => t.run(`(() => { const f = ${flat}, $ = s => document.querySelector(s); return {
  count: f($('#taskCount')?.textContent || ''), filter: $('[data-filter][aria-pressed=true]')?.dataset.filter,
  query: $('#taskSearch')?.value, ids: [...document.querySelectorAll('#taskResults [data-task-id]:not([hidden])')].map(e => +e.dataset.taskId),
  clear: !$('#taskClear')?.hidden, moved: $('#taskMoved')?.hidden ? '' : f($('#taskMoved')?.textContent || ''),
  empty: f($('#practiceAssignedTasks .empty-state:not([hidden])')?.textContent || ''), progress: f($('.day-count')?.textContent || ''),
  hero: $('#heroGo')?.getAttribute('href') || null, exam: f($('#examSchedule')?.textContent || ''),
  focus: document.activeElement.id || document.activeElement.dataset.filter || document.activeElement.dataset.taskId || document.activeElement.tagName,
  scroll: Math.round(scrollY), overflow: document.documentElement.scrollWidth > innerWidth}; })()`);
const setQuery = (t, value) => t.call(v => { const e = document.querySelector('#taskSearch'); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); }, value);
const pick = (t, name) => t.click('[data-filter="' + name + '"]');
const focused = t => t.run("(e=>{const r=e.getBoundingClientRect(),b=document.querySelector('#taskTools').getBoundingClientRect();return {tag:e.tagName,id:e.id||e.dataset.taskId||e.dataset.filter,clear:r.top>=(e.closest('#taskResults')?b.bottom-1:0)&&r.bottom<=innerHeight,ring:getComputedStyle(e).outlineStyle}})(document.activeElement)");
const apiRequests = t => t.requests.filter(r => r[1].startsWith('/')).length;

const PAUSED = 'PRACTICE_DESKTOP_ADMISSION_PAUSED=1', NEWER = 'PRACTICE_DESKTOP_MIN_VERSION=0.1.0';
const closedPage = (t, title) => t.until(() => t.call(name => location.pathname === '/practice/desktop/' && document.querySelector('h1')?.textContent === name, title), title);
async function signIn(t) {
  await t.call((user, pass) => {
    document.querySelector('[name=username]').value = user;
    document.querySelector('[name=password]').value = pass;
    document.querySelector('form button[type=submit]').click();
  }, t.input.username, t.input.password);
}
// The operator pauses the app while an assignment is open: it is handed in, nothing new opens.
exports.paused = async t => {
  const {assert, extra} = t, visit = path => t.call(p => location.assign(p), path);
  const page = id => t.until(() => t.call(i => location.pathname.includes('/reading/' + i + '/'), id), 'paper');
  await t.click(row(extra.twinB));
  await page(extra.twinB);
  const other = new URL(t.wc.getURL()).pathname;
  await goHome(t);
  await t.click(row(extra.twinA));
  await t.see('input[data-qid="q3"]');
  await fill(t, {q3: 'April'});
  await t.restart(PAUSED);
  for (let i = 0; i < 2; i++) { await t.run("dispatchEvent(new Event('focus'))"); await t.sleep(700); }
  await fill(t, {q4: 'steel'});
  await page(extra.twinA);
  await handIn(t);
  await t.shot('paused-handed-in');
  await visit('/practice/desktop/');
  await closedPage(t, '桌面端暂停使用');
  await t.shot('paused');
  await visit(other);
  await t.sleep(500);
  await closedPage(t, '桌面端暂停使用');
  await t.click('a.quiet');
  await t.see('[name=password]');
  await t.shot('paused-signed-out');
  await signIn(t);
  await t.until(() => t.run("!!document.querySelector('a.quiet')"), 'signed in, still paused');
  await t.restart(NEWER);
  await t.click('main a');
  await closedPage(t, '请更新桌面端');
  await t.shot('older-app');
  await t.restart();
  await toDesk(t, () => t.click('main a'));
  const done = await readRow(t, extra.twinA);
  assert.match(done[2], /答对 1\/2/);
  const answers = t.failures.filter(([, path]) => path === '/practice/desktop/').map(([, , code]) => code);
  assert.deepEqual([...new Set(answers)], [503, 426]);
  return {done, answers};
};
// The same during an exam: it runs on, also after the app was quit and has asked for the account.
const examRuns = t => t.until(() => t.run("!document.querySelector('#desk')?.hidden&&/\\d:\\d\\d/.test(document.querySelector('#clock').textContent)"), 'exam', 30000);
exports.pausedexam = async t => {
  await t.click('#examSchedule a');
  await beginListening(t);
  await t.restart(PAUSED);
  const from = t.requests.length;
  await t.until(() => t.requests.slice(from).some(([, path, code]) => path.endsWith('/event') && code === 200), 'heartbeat', 20000);
  await examRuns(t);
  return {clock: await t.text('#clock')};
};
exports.pausedexamagain = async t => {
  const {assert} = t, out = {};
  await closedPage(t, '桌面端暂停使用');
  await t.shot('pausedexam-sign-in');
  await signIn(t);
  await t.until(() => t.run("location.pathname.includes('/exams/')"), 'back in the exam', 20000);
  await examRuns(t);
  out.clock = await t.text('#clock');
  await t.see('#manual', 60000);
  await t.click('#manual');
  await t.click('#submit');
  await t.until(() => t.run("document.querySelector('#mode')&&!document.querySelector('#intro').hidden"), 'reading intro', 20000);
  await t.click('#pledge'); await t.click('#prepare'); await t.click('#start');
  await examRuns(t);
  await t.shot('pausedexam-reading');
  out.failures = t.failures.filter(([, path, code]) => path.includes('/exams/') && code !== 409);
  assert.deepEqual(out.failures, []);
  return out;
};
exports.pausedexamagain.signedOut = true;
// The QR sign-in: the drawn code is read off the window, the phone is a request with a Bearer token.
const code = async t => {
  await t.until(() => t.run("/剩余 \\d+ 秒/.test(document.querySelector('#qrLoginTimer').textContent)"), 'code');
  return require('./qr.cjs')(await t.run("document.querySelector('#qrLoginCode path').getAttribute('d')"));
};
const phone = async (t, who, action, value) => {
  const reply = await fetch(t.origin + '/api/practice/qr-login/' + action, {method: 'POST', body: JSON.stringify({code: value}),
    headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + t.extra.phones[who]}});
  return {status: reply.status, ...await reply.json()};
};
const says = (t, text) => t.until(() => t.call(v => document.querySelector('#qrLoginStatus').textContent.includes(v), text), text, 30000);
exports.qr = async t => {
  const {assert} = t, out = {};
  await t.see('#qrLoginToggle');
  await t.shot('qr-entrance');
  await t.click('#qrLoginToggle');
  const first = await code(t);
  await t.shot('qr-code');
  const other = await phone(t, 'c', 'scan', first);
  assert.deepEqual([other.status, other.error], [403, 'desktop_not_enabled']);
  const scanned = await phone(t, 'b', 'scan', first);
  assert.deepEqual([scanned.status, scanned.short_code], [200, await t.text('#qrLoginShort')]);
  await says(t, '请在手机上点“确认登录”');
  await t.shot('qr-scanned');
  assert.equal((await phone(t, 'b', 'confirm', first)).status, 200);
  await t.until(() => t.run("location.pathname==='/practice/desktop/'&&document.querySelector('#content')?.getAttribute('aria-busy')==='false'"), 'desk');
  out.desk = await t.text('h1');
  await t.shot('qr-desk');
  assert.equal((await phone(t, 'b', 'scan', first)).error, 'used');
  await t.click('#who');
  out.version = await t.text('#whoMenu p');
  assert.match(out.version, /^桌面端 \S+\s*有新版 9\.0\.0，可向老师索取$/);
  await t.shot('account-menu');

  // The operator pauses the app while the next code is on the screen.
  await t.click('#whoMenu a');
  await t.click('#qrLoginToggle');
  const second = await code(t);
  await t.restart(PAUSED);
  await closedPage(t, '桌面端暂停使用');
  assert.equal(await t.run("document.querySelector('#qrLogin')"), null);
  await t.restart();
  out.second = (await phone(t, 'b', 'scan', second)).error;
  assert.equal(out.second, 'cancelled');
  await t.click('a.quiet');
  await t.click('#qrLoginToggle');
  assert.notEqual(await code(t), second);
  await t.click('#qrLoginBack');
  await t.see('#username');
  out.qr = t.requests.filter(([, path]) => path.includes('/qr-login/')).map(([method, path, status]) => [method, path.replace(/^.*qr-login|\d+$/g, ''), status].join(' '));
  out.qr = [...new Set(out.qr)];
  return out;
};
exports.qr.signedOut = true;

// The same assignments are open in the app when the student hands them in on the phone, with the
// protocol of the published mini program: a Bearer token, the token of the task and no round.
const mobile = async (t, path, body) => {
  const reply = await fetch(t.origin.replace('127.0.0.1', 'localhost') + '/api' + path, {method: body ? 'POST' : 'GET',
    body: body && JSON.stringify(body), headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + t.extra.phones.b}});
  return {status: reply.status, ...await reply.json()};
};
exports.crossed = async t => {
  const {assert, extra} = t, out = {};
  const shown = {
    async reading() {
      const text = await t.run("document.querySelector('#spReview').textContent.replace(/\\s/g,'')");
      assert.match(text, /第4题.*我的答案iron/);  // at the question which the student had before
      return text.slice(0, 60);
    },
    async listening() {
      const [value, text] = await t.run("[document.querySelector('#practiceView input:not([type=range])').value, document.querySelector('#resultBox').textContent.replace(/\\s+/g,' ').trim()]");
      assert.equal(value, 'Friday');
      return text;
    }
  };
  const today = await mobile(t, '/miniprogram/student/tasks/today');
  const papers = [['reading', extra.twinA, 'passage_number', {q3: 'April', q4: 'steel'}, {q3: 'May', q4: 'iron'}],
    ['listening', extra.listen, 'section_number', null, {q11: 'Friday'}]];
  for (const [kind, id, scope, mine, theirs] of papers) {
    await goHome(t);
    await t.click(row(id));
    if (kind === 'reading') {
      await t.see('input[data-qid="q3"]');
      await fill(t, mine);
    } else {
      await t.see('#practiceView input:not([type=range])');
      await t.run("document.querySelector('#practiceView input:not([type=range])').focus()");
      await t.type('Monday');
      await t.sleep(500);
    }
    // Leaving tells that nobody finds these answers on another device.
    await t.click('[data-practice-back]');
    await t.until(() => t.run("/换设备看不到/.test(document.querySelector('#practiceExitDialog[open]')?.textContent)"), 'leave');
    await t.shot('crossed-leave-' + kind);
    await t.click('[data-practice-exit-cancel]');
    const card = today.tasks.find(task => task.id === id);
    const {pathname} = new URL(t.wc.getURL());
    const sent = await mobile(t, `/${kind}/test/${pathname.split('/')[5]}/submit`,
      {task_id: id, token: card[kind + '_token'], [scope]: 2, answers: theirs, duration_seconds: 9});
    assert.equal(sent.status, 200, JSON.stringify(sent));
    await t.click('#submitBtn');
    await t.sleep(300);
    await t.run("document.querySelector('#spConfirm')?.click()");
    await t.until(() => t.run("/已经交过卷/.test(document.querySelector('#paperDelivery[open]')?.textContent)"), 'told');
    assert.equal(await t.run('location.pathname'), pathname);
    out[kind] = await t.text('#paperDelivery p');
    await t.shot('crossed-' + kind);
    // The app closes at this moment. The page cannot open again, and still shows the result.
    const [flag, title] = kind === 'reading' ? [PAUSED, '桌面端暂停使用'] : [NEWER, '请更新桌面端'];
    await t.restart(flag);
    await t.call(name => [...document.querySelectorAll('#paperDelivery button')].find(b => b.textContent === name).click(), '查看已交的结果');
    await t.until(() => t.run("!document.querySelector('#paperDelivery')&&!!document.body.dataset.receipt"), 'receipt');
    assert.equal(await t.run('location.pathname'), pathname);
    out[kind + 'Shown'] = await shown[kind](t);
    await t.shot('crossed-receipt-' + kind);
    await t.call(path => location.assign(path), pathname);
    await closedPage(t, title);
    await t.restart();
    await toDesk(t, () => t.click('main a'));
  }
  out.rows = [await readRow(t, extra.twinA), await readRow(t, extra.listen)].map(r => r[2]);
  return out;
};

exports.empty = async t => { const state = await board(t); await t.shot('empty'); t.assert.equal(state.count, ''); t.assert.equal(state.empty, '暂无待办任务');
  t.assert.equal(state.overflow, false); return state; };
exports.single = async t => { const state = await board(t); await t.shot('single'); t.assert.equal(state.ids.length, 1); return state; };

// T01, T02, T03, T11: find rows in a long list with the mouse, the keyboard and an input method.
exports.list = async t => {
  const {assert} = t, out = {}, all = t.extra.all;
  out.first = await board(t);
  out.size = await measure(t);
  await t.shot('list');
  assert.deepEqual([...out.first.ids].sort((a, b) => a - b), [...all].sort((a, b) => a - b), 'each task exactly once');
  assert.equal(out.first.overflow, false);
  const before = apiRequests(t);
  const steady = s => { for (const k of ['progress', 'hero', 'exam']) assert.equal(s[k], out.first[k], k); assert.equal(s.overflow, false); };
  out.filters = {};
  for (const name of ['ready', 'resume', 'done', 'waiting', 'other']) {
    await pick(t, name);
    const s = await board(t);
    steady(s);
    const shown = await t.run("+document.querySelector('[data-filter][aria-pressed=true] small').textContent");
    assert.equal(s.ids.length, shown);
    out.filters[name] = [s.count, s.ids.length];
    for (const q of ['阅读', 'TEST 1', '剑雅17', '第 2 周', '.*', '<img>']) {
      await setQuery(t, q);
      const both = await board(t);
      steady(both);
      assert.ok(both.ids.every(id => s.ids.includes(id)));
      assert.equal(both.count, `显示 ${both.ids.length} / ${all.length} 项`);
      out.filters[name].push(both.ids.length);
    }
    await setQuery(t, '');
  }
  assert.equal(Object.values(out.filters).reduce((n, f) => n + f[1], 0), all.length);
  await setQuery(t, '没有这份作业');
  out.none = await board(t);
  assert.equal(out.none.empty, '没有符合条件的任务');
  await t.shot('none');
  await t.click('#taskClear');
  const cleared = await board(t);
  assert.deepEqual([cleared.ids, cleared.count, cleared.focus, cleared.filter], [out.first.ids, out.first.count, 'taskSearch', 'all']);

  // Composition: the list must wait until the word is committed.
  t.wc.debugger.attach();
  const cdp = (m, p) => t.wc.debugger.sendCommand(m, p);
  await cdp('Input.imeSetComposition', {text: 'ting', selectionStart: 4, selectionEnd: 4});
  await t.sleep(100);
  const composing = await board(t);
  assert.equal(composing.query, 'ting');
  assert.deepEqual(composing.ids, out.first.ids);
  await cdp('Input.insertText', {text: '听力'});
  await t.sleep(100);
  out.composed = await board(t);
  assert.equal(out.composed.query, '听力');
  assert.ok(out.composed.ids.length && out.composed.ids.length < all.length);
  assert.equal(out.composed.focus, 'taskSearch');
  await t.key('Enter');
  assert.deepEqual((await board(t)).ids, out.composed.ids);
  assert.equal(await t.run('location.pathname'), '/practice/desktop/');
  t.wc.debugger.detach();
  await t.shot('search');

  // Keyboard only: search box → clear → filters → first row.
  out.keys = [];
  for (let i = 0; i < 9; i++) { await t.key('Tab'); out.keys.push(await focused(t)); }
  const ids = out.keys.map(k => k.id);
  assert.deepEqual(ids.slice(0, 7), ['taskClear', 'all', 'ready', 'resume', 'done', 'waiting', 'other'], ids.join());
  assert.ok(/^\d+$/.test(ids[7]));
  assert.ok(out.keys.every(k => k.clear && k.ring !== 'none'), JSON.stringify(out.keys));
  await t.run("document.querySelector('[data-filter=ready]').focus()");
  await t.key('Space');
  assert.equal((await board(t)).filter, 'ready');
  assert.equal((await board(t)).focus, 'ready');
  await t.click('#taskClear');

  // Far down the list the toolbar stays in reach and new results start at the top.
  await t.run("[...document.querySelectorAll('#taskResults>.practice-task')].at(-1).scrollIntoView({block:'center'})");
  await t.sleep(100);
  out.sticky = await t.run("(r=>({top:Math.round(r.top),height:Math.round(r.height),scroll:Math.round(scrollY)}))(document.querySelector('#taskTools').getBoundingClientRect())");
  await t.shot('scrolled');
  if (all.length > 20) { assert.ok(out.sticky.scroll > 300); assert.equal(out.sticky.top, 0); }
  await pick(t, 'waiting');
  out.afterScroll = await t.run("(r=>({tools:Math.round(document.querySelector('#taskTools').getBoundingClientRect().bottom),row:Math.round(r.top)}))(document.querySelector('#taskResults [data-task-id]:not([hidden])').getBoundingClientRect())");
  assert.ok(out.afterScroll.row >= out.afterScroll.tools - 1 && out.afterScroll.row < t.input.size.split('x')[1]);
  assert.equal(apiRequests(t), before, 'searching must not ask the server');
  out.stored = await t.run("JSON.stringify([Object.keys(sessionStorage),location.search,Object.keys(localStorage).filter(k=>/听力|desk-return/.test(k))])");
  assert.equal(out.stored, '[[],"",[]]');
  return out;
};
exports.list100 = exports.list;

const back = async (t, wait = true) => {
  await t.click('[data-practice-back]');
  await t.sleep(250);
  await t.run("document.querySelector('#practiceExitDialog')?.open&&document.querySelector('[data-practice-exit-confirm]').click()");
  if (wait) { await t.until(() => t.run(HOME), 'desk'); await t.sleep(250); }
};
const open = (t, css, path) => t.click(css).then(() => t.until(() => t.run("location.pathname===" + JSON.stringify(path) + "&&document.readyState==='complete'"), path)).then(() => t.sleep(500));
const inList = id => '#taskResults a[data-task-id="' + id + '"]';
const inReview = id => '#deskReviews a[data-task-id="' + id + '"]';
const readPath = (id, n = 2) => '/practice/desktop/reading/' + id + '/ielts11_test1_reading/' + n;
const hearPath = id => '/practice/desktop/listening/' + id + '/ielts17_test1/2';

// T04 and T08: two assignments of one paper, a draft only in the second, then back and forth.
exports.resume = async t => {
  const {assert} = t, {twinA, twinB} = t.extra, out = {};
  await t.run(() => { // drafts which belong to nobody here
    for (const [who, task] of [[PracticeAccount.owner, 'free'], ['someone-else', String(document.querySelector('#taskResults a').dataset.taskId)]]) {
      const key = ['paper-v2', who, 'reading', 'ielts11_test1_reading', task, 2].join(':');
      localStorage.setItem(key, '{"id":"x"}');
      localStorage.setItem(key + ':x:progress', '{"total":2,"updated":9999999999999}');
      localStorage.setItem(key + ':x:answers', '{"q3":"foreign"}');
    }
  });
  await goHome(t);
  assert.equal(await t.run("+document.querySelector('[data-filter=resume] small').textContent"), 0);
  await open(t, inList(twinA), readPath(twinA)); // opened, nothing typed
  await back(t);
  out.emptyDraft = await t.run("+document.querySelector('[data-filter=resume] small').textContent");
  assert.equal(out.emptyDraft, 0);
  await open(t, inList(twinB), readPath(twinB));
  await fill(t, {q3: 'iron'});
  await back(t);
  await pick(t, 'resume');
  await setQuery(t, '限时');
  out.resume = await board(t);
  assert.deepEqual(out.resume.ids, [twinB]);
  assert.equal(out.resume.hero, readPath(twinB));
  await t.shot('resume');
  await open(t, inList(twinB), readPath(twinB));
  assert.equal(await t.run("document.querySelector('input[data-qid=q3]').value"), 'iron');
  assert.equal(await t.run('location.search'), '');
  await back(t);
  out.returned = await board(t);
  assert.deepEqual([out.returned.filter, out.returned.query, out.returned.ids, out.returned.focus], ['resume', '限时', [twinB], String(twinB)]);
  assert.equal(await t.run("sessionStorage.getItem('desk-return')"), null);
  // Hand in while the filter still says 继续做.
  await open(t, inList(twinB), readPath(twinB));
  await fill(t, {q4: 'steel'});
  await handIn(t);
  await back(t);
  out.moved = await board(t);
  assert.match(out.moved.moved, /现在是“已完成”/);
  assert.deepEqual(out.moved.ids, []);
  await t.shot('moved');
  await t.click('#taskMoved button');
  out.shown = await board(t);
  assert.deepEqual([out.shown.filter, out.shown.focus], ['all', String(twinB)]);
  // Scroll position and focus deep in the list.
  const deep = await t.run("[...document.querySelectorAll('#taskResults>a.practice-task')].at(-1).dataset.taskId");
  await t.run("document.querySelector('#taskResults a[data-task-id=\"" + deep + "\"]').scrollIntoView({block:'center'})");
  const y = await t.run('Math.round(scrollY)'), height = await t.run('document.documentElement.scrollHeight');
  await t.click(inList(deep));
  await t.until(() => t.run("location.pathname.includes('/" + deep + "/')&&document.readyState==='complete'"), 'deep');
  await t.sleep(500);
  await back(t);
  out.deep = {y, height, now: await t.run('document.documentElement.scrollHeight'), ...(await focused(t)), scroll: await t.run('Math.round(scrollY)')};
  assert.equal(out.deep.id, deep);
  assert.ok(out.deep.clear && Math.abs(out.deep.scroll - y) < 4, JSON.stringify(out.deep));
  // A reload and a new sign-in both start from the plain list.
  await pick(t, 'done');
  t.wc.reload();
  await t.sleep(300);
  await t.until(() => t.run(HOME), 'reload');
  assert.equal((await board(t)).filter, 'all');
  await pick(t, 'done');
  await open(t, inList(twinB), readPath(twinB));
  assert.ok(await t.run("sessionStorage.getItem('desk-return')"));
  await t.run("location.assign('/practice/desktop/logout')");
  await t.login();
  await t.sleep(200);
  out.again = await board(t);
  assert.deepEqual([out.again.filter, out.again.query, out.again.moved], ['all', '', '']);
  assert.equal(await t.run("sessionStorage.getItem('desk-return')"), null);
  return out;
};

// T05, T06 and T07: both twins and one listening section, opened from the review area and the list.
exports.reviews = async t => {
  const {assert} = t, {twinA, twinB, listen, tree} = t.extra, out = {};
  for (const [id, a, b] of [[twinA, 'April', 'steel'], [twinB, 'May', 'iron']]) {
    await open(t, inList(id), readPath(id));
    await fill(t, {q3: a, q4: b});
    await handIn(t);
    await back(t);
  }
  await open(t, inList(listen), hearPath(listen));
  await handIn(t);
  await back(t);
  const writes = () => t.requests.filter(r => r[0] !== 'GET').length;
  const before = writes();
  out.rows = await t.run(`[...document.querySelectorAll('#deskReviews .review-row')].map(e => [e.tagName, +e.dataset.taskId || null, e.getAttribute('href'), (${flat})(e.textContent)])`);
  await t.shot('reviews');
  const link = id => out.rows.filter(r => r[1] === id);
  for (const id of [twinA, twinB]) assert.deepEqual(link(id).map(r => r[2]), [readPath(id)]);
  assert.match(link(twinA)[0][3], /1 \/ 2.*精读复盘/);
  assert.match(link(twinB)[0][3], /0 \/ 2.*精读复盘/);
  assert.match(link(listen)[0][3], /听力复盘/);
  const loose = out.rows.filter(r => r[0] === 'DIV');
  assert.equal(loose.length, 1);
  assert.match(loose[0][3], /旧记录/);
  out.opened = [];
  for (const [id, path] of [[twinA, readPath(twinA)], [twinB, readPath(twinB)], [listen, hearPath(listen)]])
    for (const area of ['review', 'list']) {
      if (area === 'list') await pick(t, 'done');
      await open(t, (area === 'review' ? inReview : inList)(id), path);
      await t.see('#spReview');
      await t.see('#spReview > nav');
      const page = await t.run(`({receipt: document.body.dataset.receipt, wrong: !!document.querySelector('#spReview [data-mode=wrong]'),
        deep: !!document.querySelector('#spReadDeep,.sp-pairs-open'), text: (${flat})(document.querySelector('#spReview').textContent).slice(0, 90)})`);
      out.opened.push([id, area, page]);
      assert.ok(page.receipt && page.wrong && page.deep, JSON.stringify(page));
      if (id === twinA && area === 'review') {
        await t.shot('reading-review');
        await t.click('#spReadDeep');
        await t.see('.sr-scroll');
        await t.key('Escape');
      }
      await back(t);
      const state = await board(t);
      assert.equal(state.focus, String(id));
      assert.equal(await t.run("!!document.activeElement.closest('" + (area === 'review' ? '#deskReviews' : '#taskResults') + "')"), true);
    }
  for (let i = 0; i < 6; i += 2) assert.equal(out.opened[i][2].receipt, out.opened[i + 1][2].receipt);
  assert.equal(new Set(out.opened.map(o => o[2].receipt)).size, 3);
  assert.equal(writes(), before, 'opening a review must not write');

  const fs = require('node:fs'), changes = [];
  const look = async name => {
    await goHome(t);
    const row = await t.run(`(e => e && (${flat})(e.textContent))(document.querySelector('${inReview(listen)}'))`);
    const badge = await t.run(`(${flat})(document.querySelector('${inList(listen)} .badge').textContent)`);
    await open(t, inReview(listen), hearPath(listen));
    const page = await t.run(`({text: (${flat})(document.body.innerText).slice(0, 60), audio: !!document.querySelector('audio')})`);
    changes.push([name, row, badge, page]);
    assert.match(row, /查看回执/);
    assert.match(badge, /查看回执/);
    assert.match(page.text, /原版材料不可用/);
    assert.equal(page.audio, false);
  };
  const audio = tree + '/static/listening/' + JSON.parse(fs.readFileSync(tree + '/static/listening_tests/ielts17_test1.json')).sections[1].audio;
  const clip = fs.readFileSync(audio);
  fs.unlinkSync(audio);
  await look('missing audio');
  await t.shot('receipt-only');
  fs.writeFileSync(audio, clip);
  const file = tree + '/static/listening_tests/ielts17_test1.json', paper = JSON.parse(fs.readFileSync(file));
  paper.sections[1].groups[0].questions[0].title = 'A changed question';
  fs.writeFileSync(file, JSON.stringify(paper));
  await look('new version');
  const book = tree + '/static/reading_tests/ielts11_test1_reading.json', text = JSON.parse(fs.readFileSync(book));
  text.title = 'A revised paper';
  fs.writeFileSync(book, JSON.stringify(text));
  await goHome(t);
  await t.shot('changed');
  for (const id of [twinA, twinB]) assert.match(await t.run(`(${flat})(document.querySelector('${inReview(id)}').textContent)`), /查看回执/);
  await open(t, inReview(twinA), readPath(twinA));
  await t.until(() => t.run("/原版材料不可用/.test(document.body.innerText)"), 'reading receipt');
  out.changes = changes;
  return out;
};

// T08: the teacher withdraws a task while the desk is open; the network drops during a hand-in.
exports.withdrawn = async t => {
  const {assert} = t, {twinA, twinB, db} = t.extra, out = {};
  const {DatabaseSync} = require('node:sqlite');
  const sql = text => { const c = new DatabaseSync(db); c.exec(text); c.close(); };
  await setQuery(t, '剑雅11');
  sql("UPDATE task SET cancelled_at='2026-01-01 00:00:00' WHERE id=" + Number(twinA));
  await t.click(inList(twinA));
  await t.until(() => t.run("/当前无法打开/.test(document.body.innerText)"), 'refused');
  out.page = await t.text('main');
  await t.shot('refused');
  await toDesk(t, () => t.click('main a'));
  await t.sleep(200);
  out.back = await board(t);
  assert.equal(out.back.moved, '刚才的作业已不在清单中。');
  assert.ok(!out.back.ids.includes(twinA));
  await open(t, inList(twinB), readPath(twinB));
  await fill(t, {q3: 'April'});
  // The session's own offline switch does not cover loopback, so requests are failed through CDP.
  let lose = '', lost = 0;
  t.wc.debugger.attach();
  const cdp = (m, p) => t.wc.debugger.sendCommand(m, p);
  t.wc.debugger.on('message', (_e, method, p) => {
    if (method !== 'Fetch.requestPaused') return;
    const answered = 'responseStatusCode' in p || 'responseErrorReason' in p;
    const fail = lose === 'request' ? !answered : lose === 'response' && answered && p.request.url.endsWith('/submit');
    if (fail && lose === 'response') lost++;
    cdp(fail ? 'Fetch.failRequest' : 'Fetch.continueRequest', {requestId: p.requestId, ...(fail && {errorReason: 'InternetDisconnected'})}).catch(() => {});
  });
  await cdp('Fetch.enable', {patterns: [{urlPattern: '*', requestStage: 'Request'}, {urlPattern: '*/submit', requestStage: 'Response'}]});
  const press = name => t.run("[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===" + JSON.stringify(name) + ").click()");
  const says = (words, limit) => t.until(() => t.run(`(${flat})(document.body.innerText).includes(${JSON.stringify(words)})`), words, limit);
  const sendOnce = async () => {
    await t.click('#submitBtn');
    await t.sleep(300);
    await t.run("document.querySelector('#spConfirm')?.click()");
    await says('交卷结果待确认', 20000);
    assert.equal(await t.run('document.body.dataset.receipt'), undefined);
  };
  lose = 'request';
  assert.equal(await t.run("fetch('/api/practice/identity',{cache:'no-store'}).then(()=>true,()=>false)"), false, 'the network must really be down');
  await sendOnce();
  await t.shot('offline');
  lose = '';
  await press('核对回执');
  await says('重试本次交卷');
  await press('重试本次交卷');
  await t.until(() => t.run('!!document.body.dataset.receipt'), 'receipt', 20000);
  out.receipt = await t.run('document.body.dataset.receipt');
  assert.ok(out.receipt);
  await back(t);
  out.done = await t.run(`(${flat})(document.querySelector('${inList(twinB)}')?.textContent || '')`);
  // The server records this one, but its answer never arrives.
  const {listen} = t.extra;
  await t.click('#taskClear');
  await open(t, inList(listen), hearPath(listen));
  lose = 'response';
  const submits = () => t.requests.filter(r => r[0] === 'POST' && r[1].endsWith('/submit')).length;
  const reads = () => t.requests.filter(r => r[0] === 'GET' && r[1].includes('/submission?round_id=')).length;
  const posts = submits(), looked = reads();
  await t.click('#submitBtn');
  await t.sleep(300);
  await t.run("document.querySelector('#spConfirm')?.click()");
  await t.until(() => t.run('!!document.body.dataset.receipt'), 'recovered receipt', 20000);
  out.recovered = await t.run('document.body.dataset.receipt');
  assert.ok(lost === 1 && reads() > looked && submits() - posts <= 1, 'the receipt is read, not sent again');
  await back(t);
  out.heard = await t.run(`(${flat})(document.querySelector('${inList(listen)}')?.textContent || '')`);
  assert.match(out.heard, /听力复盘/);
  return out;
};

// Word tasks keep their own receipt and never show a paper review. The return state works for them too.
exports.words = async t => {
  const {assert} = t, id = t.extra.words, out = {};
  await setQuery(t, '单词');
  out.found = await board(t);
  assert.deepEqual(out.found.ids, [id]);
  out.badge = await t.run(`(${flat})(document.querySelector('${inList(id)} .badge').textContent)`);
  assert.equal(out.badge, '开始单词');
  await t.shot('words');
  await open(t, inList(id), '/practice/desktop/words/tasks/' + id);
  await toDesk(t, () => t.click('[data-practice-back]'));
  await t.sleep(200);
  out.back = await board(t);
  assert.deepEqual([out.back.query, out.back.ids, out.back.focus], ['单词', [id], String(id)]);
  assert.equal(await t.run("document.querySelector('#dailyWords').getAttribute('href')"), '/practice/desktop/words/review');
  return out;
};

// Words and the daily review are open in the app. The student goes on with them on the phone, to the end.
exports.crossedwords = async t => {
  const {assert} = t, id = t.extra.words, home = `/miniprogram/student/tasks/${id}/`, review = '/miniprogram/student/vocabulary-review/';
  const ask = async (path, body) => {
    const reply = await mobile(t, path, body);
    assert.ok(reply.ok, JSON.stringify(reply));
    return reply;
  };
  const queue = () => ask(home + 'vocabulary-queue');
  const answered = (item, wrong) => {
    const {question_id, word_id, sense_id, dimension} = item, {prompt} = item.question;
    const right = {月球的: 'lunar', 晴朗的: 'sunny', lunar: '月球的', sunny: '晴朗的'}[prompt.word || prompt.meaning];
    return {question_id, word_id, sense_id, dimension, answer: wrong ? 'wrong' : right, input_mode: 'native'};
  };
  const answer = async wrong => {
    const flow = await queue(), item = flow.current_question, retry = flow.phase === 'retry';
    const {learning_question_id, queue_item_id} = item;
    return ask('/dictation/submit', {...answered(item, wrong), learning_question_id, queue_item_id, retry, task_id: id,
      queue_token: flow.queue_token, attempt_id: `phone:${learning_question_id}:${retry}`});
  };
  const press = text => t.call(name => [...document.querySelectorAll('button')].find(b => b.textContent.includes(name) && b.getClientRects().length).click(), text);
  const choose = async () => {
    await t.run("document.querySelector('[data-action^=select]').click()");
    await press('提交答案');
  };
  const shows = async (text, name) => {
    await t.until(() => t.call(value => document.body.innerText.replace(/\s+/g, ' ').includes(value), text), text);
    assert.ok(!/保存失败|网络暂时不可用/.test(await t.run('document.body.innerText')));
    if (name) await t.shot('crossedwords-' + name);
  };
  await setQuery(t, '单词');
  await open(t, inList(id), '/practice/desktop/words/tasks/' + id);
  await press('开始学习');
  await shows('认识单词 当前 1 / 2');
  const {familiarity, queue_token} = await queue();
  for (const {word_id} of familiarity) await ask(home + 'vocabulary-learning/familiarity', {queue_token, word_id});
  await press('下一词');
  await shows('选义或拼写 0 / 2');
  await answer(true);
  await choose();
  await shows('选义或拼写 1 / 2');
  await shows('进度已在其他窗口或设备更新，已同步到最新位置', 'synchronised');
  while ((await queue()).current_question) await answer(false);
  const last = await ask(home + 'submit', {queue_token, duration_seconds: 40});
  await choose();
  await shows('这份作业已在其他设备完成', 'finished');
  await shows('首答正确率 50% 1 / 2 首答正确');
  // Both words are due again, and both devices have the batch open.
  const {DatabaseSync} = require('node:sqlite'), con = new DatabaseSync(t.extra.db);
  con.exec("PRAGMA busy_timeout=5000; UPDATE student_vocabulary_mastery SET meaning_recall_stage=0, meaning_recall_next_due_at=datetime('now','-2 days'), meaning_recall_last_answered_at=datetime('now','-3 days')");
  con.close();
  await t.click('[data-practice-back]');
  await t.until(() => t.run("location.pathname==='/practice/desktop/'"), 'desk');
  await t.click('#dailyWords');
  await shows('有 2 项到期训练');
  await press('开始复习');
  await shows('今日复习 0 / 2');
  const batch = await ask(review + 'today'), session = review + `sessions/${batch.session_id}/`, {session_token} = batch;
  for (const [i, item] of batch.items.entries()) {
    const {review_item_id} = item;
    await ask(session + 'answers', {...answered(item), review_item_id, session_token, attempt_id: 'phone-review:' + review_item_id});
    if (i) await ask(session + 'settle', {session_token, queue_token: batch.queue_token, duration_seconds: 5});
    await choose();
    await shows('这道题已在其他窗口或设备提交，以下是已保存的结果', 'review-' + (i + 1));
    // The answer stays on the screen for a moment whatever is pressed.
    await t.until(() => t.run("document.querySelector('[data-action=primary]')?.click(), !/以下是已保存的结果/.test(document.body.innerText)"), 'next');
  }
  await shows('今天暂没有到期的错词', 'review-result');
  return {phone: [last.correct_count, last.total_count]};
};

// Codex D1–D4: a review keeps its own receipt, an old draft stays behind, a changed paper is not sent,
// and coming back finds the row. The second round is written the way a redo on the website leaves it.
function redo(db, task, crypto = require('node:crypto')) {
  const {DatabaseSync} = require('node:sqlite'), con = new DatabaseSync(db);
  const copy = (table, row) => {
    const keys = Object.keys(row);
    return con.prepare(`INSERT INTO ${table} (${keys}) VALUES (${keys.map(() => '?')})`).run(...Object.values(row)).lastInsertRowid;
  };
  try {
    con.exec('BEGIN IMMEDIATE');
    const last = con.prepare('SELECT * FROM practice_submission_attempt WHERE task_id=? ORDER BY attempt_number DESC LIMIT 1').get(task);
    const round = con.prepare('SELECT * FROM practice_round WHERE attempt_id=?').get(last.id);
    const {id, ...rest} = last, key = () => crypto.randomBytes(32).toString('hex');
    const attempt = Number(copy('practice_submission_attempt', {...rest, attempt_number: last.attempt_number + 1, correct_count: 0, answers_json: '{"q3":"LATER ROUND"}'}));
    copy('practice_round', {...round, key: key(), canonical_key: key(), fingerprint: key(), attempt_id: attempt});
    con.prepare('UPDATE reading_test_submission SET attempt_count=attempt_count+1, correct_count=0 WHERE task_id=?').run(task);
    con.exec('COMMIT');
    return {before: Number(id), attempt};
  } finally { con.close(); }
}
exports.bound = async t => {
  const {assert} = t, {twinA, twinB, waiting, db, tree} = t.extra, out = {}, fs = require('node:fs');
  const book = tree + '/static/reading_tests/ielts11_test1_reading.json', shown = () => t.run(`(${flat})(document.body.innerText)`);
  const edit = title => fs.writeFileSync(book, JSON.stringify({...JSON.parse(fs.readFileSync(book)), title}));
  const key = id => t.run(`(k => { const a = JSON.parse(localStorage.getItem(k)); return [k + ':' + a.id, a.version]; })('paper-v2:' + PracticeAccount.owner + ':reading:ielts11_test1_reading:${id}:2')`);
  // D2: the first twin has a newer draft of the old revision.
  await open(t, inList(twinA), readPath(twinA));
  await fill(t, {q3: 'OLD DRAFT'});
  await back(t);
  const [old] = await key(twinA);
  edit('Second revision');
  await goHome(t);
  await open(t, inList(twinB), readPath(twinB));
  await fill(t, {q3: 'April'});
  await back(t);
  await t.call(k => { const p = JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify({...p, updated: Date.now() + 3600000})); }, old + ':progress');
  await goHome(t);
  out.drafts = await board(t);
  assert.equal(out.drafts.hero, readPath(twinB));
  await pick(t, 'resume');
  assert.deepEqual((await board(t)).ids, [twinB]);
  await t.shot('drafts');
  assert.match(await t.call(k => localStorage.getItem(k), old + ':answers'), /OLD DRAFT/);
  // D4: the main button, also when the current filter hides its row.
  await pick(t, 'waiting');
  await open(t, '#heroGo', readPath(twinB));
  assert.equal(await t.run("document.querySelector('input[data-qid=q3]').value"), 'April');
  await back(t);
  out.main = await board(t);
  assert.deepEqual([out.main.filter, out.main.focus, out.main.moved], ['all', String(twinB), '']);
  await open(t, '#heroGo', readPath(twinB));
  await fill(t, {q4: 'steel'});
  await handIn(t);
  await back(t);
  assert.equal(out.first = await t.run('document.activeElement.dataset.taskId'), String(twinB));

  // D1: redone elsewhere while this desk still shows the first receipt.
  const writes = () => t.requests.filter(r => r[0] !== 'GET').length, posted = writes();
  const receipts = () => t.requests.filter(r => r[1].endsWith('/submission')).length;
  const one = redo(db, twinB), looked = receipts();
  await open(t, inReview(twinB), readPath(twinB));
  await t.see('#receiptChanged');
  out.changed = await t.text('#receiptChanged p');
  assert.ok(out.changed.includes('#' + one.before) && out.changed.includes('#' + one.attempt));
  assert.equal(receipts(), looked, 'no receipt is read before the student decides');
  assert.equal(await t.run('document.body.dataset.receipt'), undefined);
  await t.shot('receipt-changed');
  await toDesk(t, () => t.click('#receiptChanged button'));
  await t.sleep(200);
  out.refreshed = await t.run(`(${flat})(document.querySelector('${inReview(twinB)}').textContent)`);
  assert.match(out.refreshed, /0 \/ 2/);
  assert.equal(await t.run('document.activeElement.dataset.taskId'), String(twinB));
  await open(t, inReview(twinB), readPath(twinB));
  await t.see('#spReview');
  assert.equal(await t.run('document.body.dataset.receipt'), String(one.attempt));
  assert.equal(await t.run("!!document.querySelector('#receiptChanged')"), false);
  await back(t);
  // From the finished list, and this time the newer round is chosen on purpose.
  const two = redo(db, twinB);
  await pick(t, 'done');
  await open(t, inList(twinB), readPath(twinB));
  await t.see('#receiptChanged');
  await t.click('#receiptChanged button:last-of-type');
  await t.see('#spReview');
  assert.equal(await t.run('document.body.dataset.receipt'), String(two.attempt));
  await back(t);
  // Redone after the page arrived but before its receipt was read.
  t.wc.debugger.attach();
  const cdp = (m, p) => t.wc.debugger.sendCommand(m, p);
  let three;
  t.wc.debugger.on('message', (_e, method, p) => {
    if (method !== 'Fetch.requestPaused') return;
    three ??= redo(db, twinB);
    cdp('Fetch.continueRequest', {requestId: p.requestId}).catch(() => {});
  });
  await cdp('Fetch.enable', {patterns: [{urlPattern: '*/submission', requestStage: 'Request'}]});
  await open(t, inReview(twinB), readPath(twinB));
  await t.see('#receiptChanged');
  out.during = await t.text('#receiptChanged p');
  assert.match(out.during, /打开期间又交了一次/);
  assert.equal(await t.run('document.body.dataset.receipt'), undefined);
  assert.doesNotMatch(await shown(), /LATER ROUND/);
  assert.deepEqual(t.failures.filter(f => f[2] === 409).length, 1);
  await t.click('#receiptChanged button:last-of-type');
  await t.until(() => t.run('document.body.dataset.receipt'), 'latest receipt');
  assert.equal(await t.run('document.body.dataset.receipt'), String(three.attempt));
  t.wc.debugger.detach();
  await back(t);
  assert.equal(writes(), posted, 'reviews do not write');

  // D3: only the receipt of a changed paper. The score-only page also names another chosen receipt.
  const pages = [];
  t.wc.debugger.attach();
  t.wc.debugger.on('message', (_e, method, p) => { if (method === 'Network.responseReceived' && p.type === 'Document') pages.push(p.requestId); });
  await cdp('Network.enable');
  edit('UNSEEN REVISION');
  await open(t, inReview(twinB), readPath(twinB));
  const {body} = await cdp('Network.getResponseBody', {requestId: pages.at(-1)});
  out.only = (await shown()).slice(0, 80);
  assert.match(out.only, /原版材料不可用/);
  assert.doesNotMatch(body, /UNSEEN REVISION|passagePanel|data-qid|testData/);
  assert.ok(body.includes('#' + three.attempt));
  await t.shot('changed-paper');
  t.wc.debugger.detach();
  await toDesk(t, () => t.click('main a'));
  await t.sleep(200);
  assert.equal(await t.run('document.activeElement.dataset.taskId'), String(twinB));
  const four = redo(db, twinB);
  await open(t, inReview(twinB), readPath(twinB));
  out.named = await t.text('[data-receipt-check]');
  assert.ok(out.named.includes('#' + three.attempt) && out.named.includes('#' + four.attempt));
  await toDesk(t, () => t.click('main a'));

  // D4: a task which can no longer be opened is still found, and damaged notes are removed.
  await t.click('#taskClear');
  await open(t, inList(twinA), readPath(twinA));
  const {DatabaseSync} = require('node:sqlite'), con = new DatabaseSync(db);
  con.exec("UPDATE task SET status='submitted' WHERE id=" + Number(twinA));
  con.close();
  await t.run("document.querySelector('#paperDelivery button')?.click()");
  await back(t);
  out.closed = await board(t);
  assert.equal(await t.run('document.activeElement.tagName + document.activeElement.dataset.taskId'), 'DIV' + twinA);
  assert.match(out.closed.moved, /现在是“待批改”/);
  assert.equal(await t.run("document.activeElement.getClientRects().length > 0"), true);
  await t.shot('closed-row');
  for (const note of ['{broken', '"7"', JSON.stringify({owner: await t.run('PracticeAccount.owner'), path: readPath(twinA), id: waiting, filter: 'done', query: '', scroll: 0, at: 1})]) {
    await t.call(v => sessionStorage.setItem('desk-return', v), note);
    await goHome(t);
    const state = await board(t);
    assert.deepEqual([state.filter, state.moved, await t.run("sessionStorage.getItem('desk-return')")], ['all', '', null]);
  }
  return out;
};
