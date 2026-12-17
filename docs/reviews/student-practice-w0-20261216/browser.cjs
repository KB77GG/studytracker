// Browser driver for the disposable W0 fixture. Only reduced observations leave the process.
const { chromium, webkit } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { origin, password, mode } = JSON.parse(fs.readFileSync(0, 'utf8'));
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const report = { mode, errors: [] };
let browser;
let stage = 'launch';
const tablet = ['tablet','portrait'].includes(mode);
const R = { kind: 'reading', id: 1, q: 6, field: 'input[data-qid="1268"]', total: 13 };
const L = { kind: 'listening', id: 2, q: 2, field: 'input[data-id="1072"]', total: 10 };
const wrong = 'w0wrong';
const early = 'w0first';
function marker(value) {
  return ({ w0first: 'early', w0wrong: 'final', w0second: 'redo' })[value] || 'other';
}
function answerMarker(answers) {
  const values = Object.values(answers || {}).filter(Boolean);
  return values.length === 1 ? marker(values[0]) : 'other';
}
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function context() {
  const viewport = mode === 'portrait' ? { width: 768, height: 1024 } : tablet ? { width: 1024, height: 768 } : { width: 1440, height: 900 };
  report.viewport = viewport;
  const c = await browser.newContext({ viewport, hasTouch: tablet, isMobile: tablet,
    baseURL: origin, serviceWorkers: 'block', timezoneId: 'Asia/Shanghai' });
  await c.route('**/*', r => new URL(r.request().url()).origin === origin ? r.continue() : r.abort());
  c.setDefaultTimeout(8000);
  c.on('page', p => p.on('pageerror', e => report.errors.push([stage, e.name])));
  return c;
}

async function click(p, selector) {
  const target = p.locator(selector).first();
  if (tablet) await target.tap();
  else await target.click();
}

async function login(p, role) {
  stage = 'login ' + role;
  await p.goto('/login?next=/practices');
  await p.fill('#username', 'w0_' + role);
  await p.fill('#password', password);
  await click(p, 'button[type=submit]');
  await p.waitForURL(origin + '/practices');
}

async function start(p) {
  await login(p, 'a');
  await p.waitForSelector('a[href*="practiceAssignedTasks"]');
  report.entry = { path: new URL(p.url()).pathname, nameGate: await p.isVisible('#studentName') };
  if (report.entry.nameGate) {
    await p.fill('#studentName', '合成甲');
    await click(p, '#btnVerify');
  }
  await click(p, 'a[href*="practiceAssignedTasks"]');
  await p.waitForURL(u => u.pathname === '/practice');
  await p.waitForSelector('.practice-task');
  report.entry.center = new URL(p.url()).pathname;
  report.entry.taskList = await taskList(p);
}

async function taskList(p) {
  const { groups, name } = await (await p.request.get('/api/practice/tasks')).json();
  assert.equal(name, '合成甲');
  return Object.values(groups).flat().map(t => [t.id, t.status, t.can_start]);
}

const taskLink = s => '.practice-task[href*="task_id=' + s.id + '&"]';
async function open(p, s) {
  stage = 'open ' + s.kind;
  const { groups } = await (await p.request.get('/api/practice/tasks')).json();
  const t = Object.values(groups).flat().find(row => row.id === s.id);
  const expected = new URL(t.url, origin);
  assert.equal(expected.origin, origin);
  await click(p, taskLink(s));
  await p.waitForURL(u => u.pathname === expected.pathname);
  const url = new URL(p.url());
  for (const [key, value] of expected.searchParams) assert.ok(url.searchParams.get(key) === value);
  await p.waitForSelector('#questionNav button');
  await p.waitForLoadState('load');
  await p.waitForTimeout(450);
  const questions = await p.locator('#questionNav button').count();
  assert.equal(questions, s.total);
  return { path: url.pathname, task: s.id, scope: url.searchParams.get(s.kind === 'reading' ? 'passage' : 'section'),
    questions, matchedList: true };
}

async function audio(p) {
  return p.locator('#audio').evaluate(a => ({ time: +a.currentTime.toFixed(2),
    paused: a.paused, duration: +a.duration.toFixed(2), error: a.error?.code || null,
    ready: a.readyState, playingElements: Array.from(document.querySelectorAll('audio')).filter(x=>!x.paused).length,
    message: document.querySelector('#audioGuidanceStatus')?.textContent.trim() }));
}

async function playback(p) {
  stage = 'play';
  await p.waitForFunction(() => document.querySelector('#audio').readyState >= 1);
  const initial = await audio(p);
  await p.locator('#audio').evaluate(a => a.play());
  await p.waitForFunction(t => document.querySelector('#audio').currentTime > t + 1.6, initial.time);
  const playing = await audio(p);
  await p.locator('#audio').evaluate(a => a.pause());
  const paused = await audio(p);
  await wait(430);
  const later = await audio(p);
  assert.ok(!playing.paused && paused.paused && Math.abs(later.time - paused.time) < 0.1);
  return { initial, playing, paused, later };
}

async function state(p, s) {
  const snap = await p.evaluate(({ field, q }) => {
    const el = selector => document.querySelector(selector);
    const buttons = [...document.querySelectorAll('#questionNav button')];
    const panel = el('#passagePanel');
    const rect = el(field).getBoundingClientRect();
    return {
      answered: (el('#scoreSummary') || el('.practice-bottom-score__count')).textContent.replace(/\s+/g,''),
      value: ({ w0first: 'early', w0wrong: 'final' })[el(field).value] || 'other',
      targetFilled: el(field).value !== '',
      targetVisible: rect.top >= 0 && rect.bottom <= innerHeight && !!rect.height,
      flagged: buttons[q-1].classList.contains('is-flagged'),
      current: buttons.find(x => x.classList.contains('is-current'))?.textContent.trim() || null,
      article: panel?.scrollTop, questions: el('#questionPanel')?.scrollTop, page: el('#sectionsRoot')?.scrollTop || scrollY,
      viewport: [innerWidth, innerHeight], widthOverflow: document.documentElement.scrollWidth - innerWidth,
      timer: el('#timerValue')?.textContent,
      save: el('[data-practice-save-status]')?.textContent.replace(/\d\d:\d\d(:\d\d)?/g, '').trim(),
      back: el('[data-practice-back]')?.textContent.trim()
    };
  }, s);
  if (s === L) snap.audio = await audio(p);
  return snap;
}

async function answer(p, s, value = wrong) {
  stage = 'fill ' + s.kind;
  await click(p, '#questionNav button:nth-of-type(' + s.q + ')');
  await wait(650);
  await click(p, s.field);
  await p.fill(s.field, value);
  await p.waitForSelector('[data-practice-save-status][data-tone=saved]', { state: 'attached' });
  await wait(300);
  await click(p, '#toggleQuestionFlag');
  await wait(550);
  if ((await p.getAttribute('#toggleQuestionFlag','aria-pressed')) !== 'true') {
    report.flagSecondTap = (report.flagSecondTap || []).concat(s.kind);
    await click(p, '#toggleQuestionFlag');
    await wait(550);
  }
}

async function scroll(p, s) {
  stage = 'scroll ' + s.kind;
  if (s === R) {
    if (await p.isVisible('[data-reading-pane-button=article]')) await click(p, '[data-reading-pane-button=article]');
    await p.locator('#passagePanel').evaluate(x => {
      if (x.scrollHeight > x.clientHeight) x.scrollBy(0, 430);
      else window.scrollBy(0, 320);
    });
  } else await p.locator('#sectionsRoot').evaluate(x => x.scrollBy(0, 300));
  await wait(580);
}

async function leave(p) {
  stage = 'back';
  await click(p, '[data-practice-back]:visible');
  const dialog = await p.isVisible('[data-practice-exit-confirm]');
  if (dialog) await click(p, '[data-practice-exit-confirm]');
  await p.waitForURL(u => u.pathname === '/practice');
  await p.waitForSelector('.practice-task');
  return { path: new URL(p.url()).pathname, dialog };
}

// Observe the real input, button clicks and local writes. Do not defer writes or change timers.
async function lastEdit(p, s, result) {
  const events = result.lastEdit = [];
  p.on('console', msg => {
    if (msg.text().startsWith('W0:')) events.push(JSON.parse(msg.text().slice(3)));
  });
  await p.evaluate(({field, id}) => {
    const input = document.querySelector(field);
    const qid = input.dataset.qid || input.dataset.id;
    const key = Object.keys(localStorage).find(k => k.startsWith('paper-v2:') && k.includes(':' + id + ':1:') && k.endsWith(':answers'));
    const marker = value => ({ w0first: 'early', w0wrong: 'final' })[value] || 'other';
    let started = null;
    function observe(event) {
      console.info('W0:' + JSON.stringify({ event, ms: started === null ? null : Math.round(performance.now()-started),
        field: marker(input.value), stored: marker(JSON.parse(localStorage.getItem(key) || '{}')[qid]),
        tone: document.querySelector('[data-practice-save-status]').dataset.tone }));
    }
    observe('autosaved');
    input.addEventListener('input', () => { started = performance.now(); observe('edit'); }, true);
    document.addEventListener('click', e => {
      if (e.target.closest('[data-practice-back]')) observe('back');
      if (e.target.closest('[data-practice-exit-confirm]')) observe('confirm');
    }, true);
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = function (...args) {
      const value = original.apply(this, args);
      if (this === localStorage && args[0] === key) observe('write');
      return value;
    };
    window.addEventListener('pagehide', () => observe('hide'));
  }, s);
  await p.fill(s.field, wrong);
}

async function resume(p, s, result) {
  result.route = await open(p, s);
  if (s === L) {
    if (mode === 'missing') {
      await p.waitForFunction(() => document.querySelector('#audio').error);
      result.playFailure = await p.locator('#audio').evaluate(async a => {
        try { await a.play(); return null; } catch (e) { return e.name; }
      });
    } else result.playback = await playback(p);
  }
  await answer(p, s, mode === 'desktop' ? early : wrong);
  await scroll(p, s);
  result.before = await state(p, s);
  if (mode === 'desktop') {
    await lastEdit(p,s,result);
  }
  result.exit = await leave(p);
  if (mode === 'desktop') {
    const trace = result.lastEdit;
    const pressed = trace.findIndex(e => e.event === 'confirm' && e.tone === 'saving' && e.ms < 450);
    const flush = trace[pressed + 1];
    result.explicit = pressed >= 0 && flush?.event === 'write' && flush.stored === 'final'
      && flush.ms < 450 && flush.tone === 'saving';
  }
  result.listShowsCount = /1\s*\/\s*(13|10)/.test(await p.locator(taskLink(s)).innerText());
  const c = p.context();
  await p.close();
  p = await c.newPage();
  await p.goto('/practice#practiceAssignedTasks');
  await open(p, s);
  result.after = await state(p, s);
  return p;
}

async function submit(p, s) {
  stage = 'submit ' + s.kind;
  const [r] = await Promise.all([
    p.waitForResponse(r => r.url().endsWith('/submit') && r.request().method() === 'POST'),
    (async()=>{await click(p, '#submitBtn');
      await p.waitForSelector('#spConfirm');
      assert.match(await p.innerText('#spCheck h2'),new RegExp(String(s.total-1)));
      await click(p,'#spConfirm');})()
  ]);
  const json = await r.json();
  assert.ok(r.request().postDataJSON().round_id);
  assert.equal(json.submission.duration_seconds, r.request().postDataJSON().duration_seconds);
  assert.ok(json.synced && json.task.id === s.id);
  await p.waitForSelector('body.result-mode');
  await wait(500);
  if (mode === 'replay') {
    const post = r.request();
    const again = await p.request.post(post.url(), { headers: { 'Content-Type': 'application/json' },
      data: post.postDataBuffer() });
    const second = await again.json();
    assert.equal(second.replayed, true);
    assert.equal(second.submission?.attempt_count, 1);
    report[s.kind].identicalPost = {replayed: second.replayed, status: again.status(), task: second.task?.id, synced: second.synced,
      count: second.submission?.attempt_count };
  }
  return { requestValue: answerMarker(r.request().postDataJSON().answers),
    receivedValue: answerMarker(json.submission?.answers),
    status: r.status(), synced: json.synced, task: json.task.id, correct: json.result.correct,
    total: json.result.total, wrongCount: json.result.wrong_numbers.length };
}

async function review(p, s) {
  stage = 'review ' + s.kind;
  await click(p, '#questionNav button:nth-of-type(' + s.q + ')');
  await wait(900);
  const card = p.locator('#spReview .sp-card');
  await card.waitFor({ state: 'visible' });
  const result = {
    summary: await p.locator('#reviewSummary .review-summary__stat').allTextContents(),
    cardVisible: await card.isVisible(),
    question: (await card.locator('h2').textContent()).trim(),
    explanation: !(await card.locator('.sp-analysis').textContent()).includes('暂无解析'),
    preservedAnswer: (await card.locator('.sp-answers').textContent()).includes(wrong),
    redoAvailable: await p.isVisible('#resetBtn')
  };
  if (s === L) {
    result.audio = await audio(p);
    if (!result.audio.paused) {
      await wait(650);
      result.advanced = (await audio(p)).time - result.audio.time > 0.25;
      await p.locator('#audio').evaluate(a => a.pause());
    }
  }
  if (mode === 'desktop') {
    await click(p, '#spReview [data-mode=wrong]');
    await p.waitForSelector('#spReview [data-mode=wrong].on');
    assert.ok((await p.innerText('#spPosition')).includes('1 / 1'));
    assert.ok((await p.innerText('#spReview .sp-answers')).includes(wrong));
    await click(p, '#spReview [data-mode=blank]');
    await p.waitForSelector('#spReview .sp-answers .blank');
    await click(p, '#spReview [data-mode=wrong]');
    await p.waitForSelector('#spReview .sp-answers .wrong');
    const selector = s === R ? '#questionPanel input[data-qid]' : '.answer-unit';
    result.wrongFilter = await p.locator(selector).evaluateAll(nodes => {
      const visible = nodes.filter(n => n.getClientRects().length);
      return { visibleInputs: visible.length, blankInputs: visible.filter(n => !n.value).length };
    });
  }
  return result;
}

async function records(p) {
  stage = 'history';
  await p.waitForSelector('#practiceHistory:not([hidden])');
  if (!await p.isVisible('#practiceHistoryTasks')) await click(p, '#practiceHistory summary');
  report.archive = await p.locator('#practiceHistoryTasks .practice-task').evaluateAll(tasks =>
    tasks.map(t => [Number(t.dataset.taskId), t.dataset.status, t.getAttribute('href') !== '#']));

  const history = (await (await p.request.get('/api/practice/history')).json()).records;
  const rows = [];
  for (const row of history) {
    for (const a of row.attempts) {
      const url = new URL(a.url, origin);
      if (!url.pathname.endsWith('test1') && !url.pathname.endsWith('test1_reading')) continue;
      const id = Number(url.searchParams.get('history_attempt'));
      const r = await p.request.get('/api/practice/history/attempt/' + id);
      const { submission: sub } = await r.json();
      if (mode === 'desktop' || mode === 'redo') {
        const view = await p.context().newPage();
        await view.goto(url.href);
        await view.waitForSelector('body.result-mode');
        const field = sub.task_id === 1 ? R.field : L.field;
        assert.equal(await view.inputValue(field), wrong);
        assert.ok(!await view.isEditable(field));
        for (const button of ['#submitBtn', '#resetBtn', '#toggleQuestionFlag']) {
          assert.ok(!await view.isVisible(button) || await view.isDisabled(button));
        }
        if (mode === 'redo' && sub.task_id === 2) {
          const note = view.locator('#note_box_1072 textarea').first();
          assert.equal(await note.inputValue(), a.attempt_number === 1 ? 'synthetic-note' : '');
          assert.ok(await note.evaluate(el => el.readOnly));
          report.listening.notesIsolated = true;
        }
        await view.close();
        report[row.kind].historyReadOnly = true;
      }
      rows.push({ id, task: sub.task_id, kind: row.kind, scope: a.scope, progress: row.scope_label,
        correct: a.correct_count, total: a.total_count, number: a.attempt_number,
        value: answerMarker(sub.answers), values: Object.values(sub.answers).filter(v => !!v).length, matches: sub.total_count === a.total_count &&
          sub.correct_count === a.correct_count && sub.student_name === '合成甲' });
    }
  }
  report.student = rows;
  const tc = await context();
  const teacher = await tc.newPage();
  await login(teacher, 't');
  report.teacher = [];
  if (mode === 'desktop') {
    stage = 'teacher tasks';
    const page = await teacher.goto('/tasks');
    report.teacherPage = { status: page.status(), modals: [] };
  }
  for (const s of [R, L]) {
    stage = 'teacher ' + s.kind;
    const path = '/api/staff/tasks/' + s.id + '/attempt-history';
    let res;
    if (mode === 'desktop') {
      await click(teacher, '#taskRows tr[data-id="' + s.id + '"] .task-student');
      if (!await teacher.isVisible('#taskInspectorMoreActions')) {
        await click(teacher,'.task-inspector__more summary');
      }
      [res] = await Promise.all([
        teacher.waitForResponse(r => r.url() === origin + path),
        click(teacher,'#taskInspectorMoreActions [data-forward-class~="btn-attempt-history"]')
      ]);
      await teacher.waitForSelector('#attemptHistoryContent .attempt-history-entry');
      const values = await teacher.locator('.attempt-wrong__answer-value.is-student').allTextContents();
      report.teacherPage.modals.push({
        task: s.id, attempts: await teacher.locator('.attempt-history-entry').count(),
        score: await teacher.locator('.attempt-history-entry__score').first().innerText(),
        wrong: await teacher.locator('.attempt-history-entry__wrong').first().innerText(),
        blank: values.filter(v => v === '未作答').length, value: marker(values[s.q-1])
      });
      await click(teacher, '#attemptHistoryClose');
    } else res = await teacher.goto(path);
    const data = await res.json();
    assert.equal(data.task.student_name, '合成甲');
    for (const a of data.attempt_overview.attempts) {
      report.teacher.push({ status: res.status(), task: data.task.id, kind: data.task.kind,
        correct: a.correct_count, total: a.total_count, number: a.attempt_number,
        value: marker(a.wrong_details.find(d=>d.question_label === 'Q'+s.q)?.student_answer),
        wrongDetails: a.wrong_details.length,
        filled: a.wrong_details.filter(d => d.student_answer !== '未作答').map(d => d.question_label) });
    }
  }
  await tc.close();
}

async function switchAccount(p) {
  const inspect = async () => {
    await p.waitForTimeout(500);
    const identity = await (await p.request.get('/api/practice/identity')).json();
    const history = await (await p.request.get('/api/practice/history')).json();
    const tasks = await (await p.request.get('/api/practice/tasks')).json();
    const role = name => name?.includes('合成甲') ? 'A' : name?.includes('合成乙') ? 'B' : '-';
    return { label: role(await p.locator('[data-practice-identity-label]').first().textContent()),
      identity: role(identity.name), history: role(history.name), tasks: role(tasks.name),
      account: (await (await p.request.get('/api/practice/me')).json()).is_student };
  };
  const flow = report.switch = {};
  flow.a = await inspect();
  const links = [];
  const c = p.context();
  await p.evaluate(() => {
    localStorage.setItem('listening_student','合成乙');
    localStorage.setItem('question_type_answers_1_ielts10_test1_reading', JSON.stringify({1268:'orphan'}));
    localStorage.setItem('question_type_answers_2_ielts10_test1', JSON.stringify({1072:'orphan'}));
  });
  for (const s of [R,L]) {
    await open(p, s);
    links.push(p.url());
    assert.equal((await state(p,s)).targetFilled, false);
    await answer(p, s);
    await leave(p);
  }
  flow.orphansIgnored = true;
  const stale = await c.newPage();
  await stale.goto(links[0]);
  assert.equal(await stale.inputValue(R.field), wrong);
  await p.goto('/logout');
  await stale.waitForURL(u => u.pathname === '/practice');
  await stale.waitForSelector('.sp-access:visible');
  assert.equal(await stale.locator(R.field).count(), 0);
  flow.staleTabCleared = true;
  await p.goBack();
  await p.waitForSelector('.sp-access:visible');
  assert.equal(await p.locator('.practice-task').count(), 0);
  flow.backCleared = true;
  await p.goto('/practice');
  await p.evaluate(() => localStorage.setItem('listening_student','合成甲'));
  await p.reload();
  flow.afterLogout = await inspect();
  flow.afterLogout.linkCodes = await Promise.all(links.map(async link => (await p.request.get(link)).status()));
  assert.deepEqual(flow.afterLogout.linkCodes, [403,403]);
  await login(p,'a');
  await stale.waitForURL(u => u.pathname === '/practice');
  await stale.waitForSelector(taskLink(R));
  stage = 'switch A listening';
  await stale.goto(links[1]);
  assert.equal(await stale.inputValue(L.field), wrong);
  await login(p,'b');
  await stale.waitForURL(u => u.pathname === '/practice');
  await stale.waitForSelector(taskLink({...R,id:5}));
  assert.equal(await stale.locator(L.field).count(), 0);
  assert.equal(await stale.locator(taskLink(R)).count(), 0);
  flow.crossTabSwitched = true;
  await stale.close();
  flow.bLanding = await inspect();
  await p.goto('/practice');
  await p.waitForSelector('.practice-task');
  flow.bCenter = await inspect();
  for (const s of [R,L]) {
    await open(p, { ...s, id: s.id + 4 });
    const view = await state(p,s);
    flow.bCenter[s.kind + 'OwnDraft'] = view.targetFilled || view.flagged;
    await leave(p);
  }
  flow.oldLinkCodes = [];
  for (const link of links) {
    const res = await p.goto(link);
    flow.oldLinkCodes.push(res.status());
    assert.equal(await p.locator('#questionNav').count(), 0);
  }
  await p.close();
  const other = await context();
  p = await other.newPage();
  const legacy = await p.request.post('/api/listening/verify',{data:{name:'合成乙'}});
  assert.equal(legacy.status(),200);
  assert.equal((await p.request.get('/practices')).status(),403);
  await p.goto('/practice');
  flow.nameB = await inspect();
  await login(p,'a');
  flow.mixedLanding = await inspect();
  await p.goto('/practice');
  await p.waitForSelector('.practice-task');
  flow.mixedCenter = await inspect();
  flow.nameWhileLoggedIn = (await p.request.post('/api/listening/verify', {data:{name:'合成乙'}})).status();
  await p.goto('/logout');
  await p.goto('/practice');
  flow.mixedLogout = await inspect();
  await other.close();
}

async function independentWindows(p) {
  const peer = await context();
  const other = await peer.newPage();
  await login(other, 'a');
  for (const s of [R,L]) {
    const result = report[s.kind] = {};
    result.route = await open(p,s);
    await other.goto(p.url());
    await other.waitForSelector(s.field);
    await wait(480);
    await answer(other,s,early);
    await answer(p,s,wrong);
    const first = p.waitForRequest(r => r.url().endsWith('/submit'));
    result.receipt = await submit(p,s);
    const stale = other.waitForResponse(r => r.url().endsWith('/submit'));
    other.once('dialog', d => d.accept());
    await click(other,'#submitBtn');
    await click(other,'#spConfirm');
    const response = await stale;
    result.staleCode = response.status();
    result.roundsDiffer = response.request().postDataJSON().round_id !== (await first).postDataJSON().round_id;
    await other.waitForFunction(field => document.querySelector(field)?.value === 'w0wrong', s.field);
    await other.waitForSelector('body.result-mode');
    result.staleWindowShowsReceipt = true;
    await leave(p);
  }
  await peer.close();
  await records(p);
}

async function main() {
  browser = tablet ? await webkit.launch() : await chromium.launch({ channel: 'chrome',
    args: ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--disable-background-networking'] });
  report.engine = (tablet ? 'WebKit ' : 'Chrome ') + browser.version();
  const c = await context();
  let p = await c.newPage();
  await start(p);
  if (mode === 'windows') {
    await independentWindows(p);
    await c.close();
    return;
  }
  if (mode === 'switch') {
    await switchAccount(p);
    await c.close();
    return;
  }
  for (const s of (mode === 'missing' ? [L] : [R, L])) {
    const result = report[s.kind] = {};
    if (mode === 'redo' || mode === 'replay') {
      result.route = await open(p, s);
      await answer(p, s);
    } else p = await resume(p, s, result);
    if (mode !== 'missing') {
      result.receipt = await submit(p, s);
      if (mode === 'redo') {
        stage = 'redo ' + s.kind;
        if (s === L) {
          await click(p, '[onclick*="toggleNote(\'1072\')"]');
          await p.locator('#note_box_1072 textarea').first().fill('synthetic-note');
        }
        p.once('dialog', d => d.accept());
        await Promise.all([p.waitForEvent('load'), click(p, '#resetBtn')]);
        await p.waitForSelector(s.field);
        await wait(380);
        const reset = result.reset = await state(p, s);
        result.cleared = !reset.targetFilled && !reset.flagged && reset.timer === '00:00'
          && (!reset.audio || reset.audio.paused && reset.audio.time === 0);
        await answer(p, s, wrong);
        result.second = await submit(p,s);
      } else if (mode !== 'replay') result.review = await review(p, s);
    }
    result.back = await leave(p);
    result.tasks = await taskList(p);
  }
  if (mode !== 'missing') await records(p);
  await c.close();
}

main().catch(e => {
  console.error(stage, e.name, e.message.split('\n')[0].replace(/http\S+|\?\S+/g, '[url]'));
  process.exitCode = 1;
}).finally(async () => {
  await browser?.close();
  console.log(JSON.stringify(report, null, 2));
});
