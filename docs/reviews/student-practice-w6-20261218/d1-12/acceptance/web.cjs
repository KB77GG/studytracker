'use strict';
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const [port, out, part] = process.argv.slice(2), base = 'http://127.0.0.1:' + port;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const get = async path => (await fetch(base + path)).json();
const report = {}, refused = new Set(), dialogs = [];
let browser, step = 'start';

async function window(size = {width: 1280, height: 840}) {
  const context = await browser.newContext({viewport: size, locale: 'zh-CN'});
  context.setDefaultTimeout(8000);
  await context.route(url => url.host !== '127.0.0.1:' + port, route => { refused.add(new URL(route.request().url()).hostname); return route.abort(); });
  const page = await context.newPage();
  page.on('dialog', dialog => { dialogs.push(dialog.type() + ' ' + dialog.message()); void dialog.accept(); });
  page.on('pageerror', error => dialogs.push('ERROR ' + error));
  return page;
}
const shot = (page, name) => (step = name) && page.screenshot({path: out + '/' + name + '.png'});
const text = page => page.evaluate(() => document.body.innerText);

async function enter(page, name) {
  await page.goto(base + '/exam/1');
  await page.fill('#examName', name);
  await page.click('#btnLogin');
  await page.fill('#examPin', 'TEST1');
  await page.click('#btnLogin');
  await page.waitForURL(/session/);
  const url = page.url().split('?')[0];
  await page.click('text=我已阅读并承诺遵守');
  return url;
}
/* The server decides about starting; here the page itself is of interest, not its rules. */
async function begin(page, url) {
  await page.goto(url + '/listening');
  assert(page.url().endsWith('/listening'), page.url());
  const started = await page.evaluate(async () => {
    const context = JSON.parse(document.documentElement.outerHTML.match(/const examContext = (.+);/)[1]);
    const response = await fetch(context.start_url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    return response.status;
  });
  assert.equal(started, 200);
  await page.goto(url + '/listening');
  await sleep(500);
  return page.evaluate(async () => {
    const audio = document.querySelector('audio');
    audio.muted = true;
    await Promise.race([audio.play().catch(() => {}), new Promise(done => setTimeout(done, 2000))]);
    return !audio.paused;
  });
}
/* Milliseconds until the student reads the notice, counted from the answer to the teacher. */
async function notice(page, from) {
  await page.waitForSelector('[role=alertdialog]', {timeout: 9000});
  const ms = Date.now() - from;
  const quiet = await page.evaluate(() => [...document.querySelectorAll('audio')].every(a => a.paused));
  assert(quiet, 'the old recording is silent');
  return ms;
}
async function arrive(page, old) {
  await page.waitForURL(url => /[/]session[/][^/]+$/.test(url.pathname) && !url.href.startsWith(old), {timeout: 9000});
  await page.waitForSelector('main [role=status]');
  assert.match(await text(page), /老师已为你更换试卷，原场不计成绩。准备好后再开始。/);
  return page.url();
}

async function choose(teacher, id) {
  await teacher.click('#session-' + id + ' [data-replace]');
  await teacher.waitForSelector('[data-replace-form]');
  await teacher.waitForFunction(() => !/正在核对/.test(document.querySelector('[data-replace-history]').textContent));
  await teacher.selectOption('#replaceTemplate', {index: 1});
}
async function confirm(teacher) {
  const answer = teacher.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith('/replace'));
  await teacher.click('[data-replace-form] [type=submit]');
  assert.equal((await answer).status(), 200);
  return Date.now();
}
const delivery = (teacher, state) => teacher.waitForFunction(s => document.querySelector('.replace-state')?.textContent === s, state, {timeout: 9000});

/* No control of a paper lies under another one or outside its card, whatever the size of the window. */
async function reachable(page, name) {
  const before = page.viewportSize();
  for (const [width, height] of [[1280, 840], [1024, 768], [768, 1024], [390, 844]]) {
    await page.setViewportSize({width, height});
    await sleep(150);
    const covered = await page.evaluate(() => [...document.querySelectorAll('.practice-bottom-nav__step, .exam-finish-btn, .exam-mode-shell__exit')]
      .filter(b => b.offsetParent && !b.disabled).filter(b => {
        const box = b.getBoundingClientRect(), found = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
        return !b.contains(found) || box.left < 0 || box.right > innerWidth || box.bottom > innerHeight;
      }).map(b => b.id || b.textContent)
      .concat([...document.querySelectorAll('.question-row .answer-control')].filter(b =>
        b.getBoundingClientRect().right > b.closest('.question-row').getBoundingClientRect().right + 1).map(b => 'answer ' + b.dataset.qid)));
    await shot(page, `student-${name}-${width}`);
    assert.deepEqual(covered, [], `${name} at ${width}x${height}`);
  }
  await page.setViewportSize(before);
}

/* Slow saves, a hand-in which is refused and one whose answer is lost: nothing gets lost or sent twice. */
async function saving() {
  const page = await window(), url = await enter(page, 'Synthetic Writer'), api = url.replace('/exam/', '/api/exam/');
  const row = async () => (await get('/__t/state')).rows.find(r => url.endsWith(r.access_token));
  await begin(page, url);
  await page.request.post(api + '/submit-listening', {data: {answers: {}}});
  const saves = [], sent = [];
  await page.route('**/draft/reading*', async route => {
    if (route.request().method() !== 'PUT') return route.continue();
    saves.push(route.request().postDataJSON().answers['1']);
    if (saves.length === 1) await sleep(1200);
    return route.continue();
  });
  await page.route('**/submit-reading*', route => sent.push('reading') > 1 ? route.continue()
    : route.fulfill({status: 503, json: {ok: false, code: 'not_saved', error: '暂时无法保存，答案还在这个页面上。请稍后重试。'}}));
  await page.goto(url + '/reading');
  await shot(page, 'student-reading');
  const saved = () => page.waitForFunction(() => document.querySelector('#examSavedIndicator').textContent === 'Saved');
  const note = async pattern => { await page.waitForSelector('#examFinishNote:not([hidden])'); assert.match(await page.innerText('#examFinishNote'), pattern); };
  await page.fill('#questionPanel [data-qid="1"]', 'FALSE');
  await sleep(700);                                          // the first save is under way
  await page.fill('#questionPanel [data-qid="1"]', 'TRUE');
  await sleep(700);
  assert.deepEqual(saves, ['FALSE']);
  await saved();
  assert.deepEqual(saves, ['FALSE', 'TRUE']);
  await page.click('#examFinishBtn');
  await note(/^交卷没有成功：暂时无法保存，答案还在这个页面上。请稍后重试。$/);
  await shot(page, 'student-hand-in-again');
  await reachable(page, 'reading');
  await page.click('#examFinishBtn');
  await page.waitForURL(address => address.pathname.endsWith(url.split('/').pop()));
  assert.deepEqual([sent.length, (await row()).reading_correct], [2, '1']);

  await page.goto(url + '/writing');
  await page.fill('#essayTask2', 'A quiet room.');
  await page.click('[data-practice-exam-exit]');
  await page.waitForURL(address => address.pathname.endsWith(url.split('/').pop()));
  assert.equal((await row()).writing_essay_task2, 'A quiet room.');
  await page.goto(url + '/writing');
  await page.fill('#essayTask2', 'A quiet room helps.');
  await page.route('**/submit-writing*', async route => { sent.push('writing'); await route.fetch(); return route.abort('connectionreset'); });
  await page.click('#examFinishBtn');                        // taken, but the answer got lost
  await note(/^还没有收到交卷回执/);
  await shot(page, 'student-writing-no-receipt');
  await page.click('#examFinishBtn');
  await page.waitForURL(address => address.pathname.endsWith('/result'));
  assert.deepEqual(sent, ['reading', 'reading', 'writing']);
  assert.equal((await row()).writing_essay_task2, 'A quiet room helps.');
  assert.equal(dialogs.splice(0).filter(text => /^confirm 确定提交/.test(text)).length, 2);
}

/* The student goes on at another computer, and later at the first one again. */
async function moving() {
  const one = await window(), two = await window(), url = await enter(one, 'Synthetic Mover');
  await begin(one, url);
  for (const [section, field] of [['listening', 'data-id'], ['reading', 'data-qid']]) {
    const box = n => `[${field}="more${n}"]`, shown = (page, ...numbers) => Promise.all(numbers.map(n => page.inputValue(box(n))));
    const open = async page => { await page.goto(url + '/' + section); if (section === 'listening') await page.click('text=恢复 Listening'); };
    const write = async (page, n, value) => {
      const saved = page.waitForResponse(reply => reply.request().method() === 'PUT' && reply.url().includes('/draft/' + section) && reply.ok());
      await page.fill(box(n), value);
      return (await saved).request().postDataJSON().answers;
    };
    step = section + ', one computer';
    await open(one);
    await write(one, 2, 'window');
    await write(one, 3, 'river');
    step = section + ', another computer';
    const reads = [];
    await two.route('**/draft/' + section + '*', async route => {
      if (route.request().method() === 'PUT') return route.continue();
      if (reads.push('GET') === 1) return route.fulfill({status: 502, body: 'restarting'});
      await sleep(1200);
      return route.continue();
    });
    await open(two);
    let sent = await write(two, 4, 'orchard');
    assert.deepEqual([sent.more2, sent.more3, sent.more4], ['window', 'river', 'orchard']);
    assert.deepEqual(await shown(two, 2, 3, 4), ['window', 'river', 'orchard']);
    await write(two, 3, '');
    await write(two, 2, 'door');
    const now = (page, n, value) => page.waitForFunction(([field, want]) => document.querySelector(field).value === want, [box(n), value]);
    step = section + ', the page which was left open on the first computer';
    await one.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await now(one, 4, 'orchard');
    report[section] = [await shown(one, 2, 3, 4)];
    step = section + ', the first computer after a reload';
    await write(two, 2, 'gate');
    await open(one);
    await now(one, 2, 'gate');
    report[section].push(await shown(one, 2, 3, 4));
    sent = await write(one, 5, 'stone');
    assert.deepEqual([sent.more2, sent.more3, sent.more4, sent.more5], ['gate', '', 'orchard', 'stone']);
    await one.request.post(url.replace('/exam/', '/api/exam/') + '/submit-' + section, {data: {answers: sent}});
  }
  const seen = [['door', '', 'orchard'], ['gate', '', 'orchard']];
  assert.deepEqual(report, {listening: seen, reading: seen});
}

async function replacement() {
  const teacher = await window(), a = await window(), b = await window(), c = await window(), d = await window();

  const urlA = await enter(a, 'Synthetic Student'), urlB = await enter(b, 'Synthetic Neighbour'), urlC = await enter(c, 'Synthetic Offline');
  report.playing = await begin(a, urlA);
  await begin(b, urlB);
  await begin(c, urlC);
  const second = await a.context().newPage();
  await second.goto(urlA);                                   // another window of the same student
  const neighbour = (await get('/__t/state')).rows[1];

  // The teacher, from the results. Keyboard, facts and warning first.
  await teacher.goto(base + '/__t/login/teacher?next=/admin/mock-exams/1/sessions');
  await choose(teacher, 1);
  await shot(teacher, 'teacher-panel');
  const panel = await teacher.innerText('[data-replace-panel]');
  for (const part of ['换卷 · Synthetic Student', '听力', '仅替换这名学生的本次模考。旧场不计成绩，新卷从听力开始。', '仅记录']) assert(panel.includes(part), part);
  const from = await confirm(teacher);
  await teacher.waitForSelector('.replace-state');
  report.first = await teacher.innerText('.replace-state');
  report.latency = await notice(a, from);
  await shot(a, 'student-notice');
  const newA = await arrive(a, urlA);
  await delivery(teacher, '学生已收到');
  await shot(teacher, 'teacher-received');
  await shot(a, 'student-arrived');
  assert(report.latency < 5500, report.latency);
  await second.bringToFront();
  await arrive(second, urlA);
  const states = await get('/__t/state');
  assert.deepEqual(states.rows[1], neighbour);               // the other student is untouched
  assert.equal(states.rows[0].status, 'replaced');
  assert.equal(states.rows.at(-1).listening_started_at, 'None');
  await a.bringToFront();

  // The class goes on: the neighbour's page never moved.
  assert.equal(b.url(), urlB + '/listening');
  assert.equal(await b.locator('[role=alertdialog]').count(), 0);

  // The old address, a reload and going back all end at the new page.
  await a.goto(urlA + '/listening');
  assert.equal(a.url(), newA);
  await a.goBack().catch(() => {});
  await sleep(500);
  assert(!a.url().startsWith(urlA));

  // Without a connection nothing is claimed. The answer to the teacher gets lost as well.
  await c.context().setOffline(true);
  await teacher.keyboard.press('Escape');
  await teacher.waitForLoadState('load');
  await teacher.waitForSelector('#session-3 [data-replace]');
  await choose(teacher, 3);
  await teacher.route('**/sessions/3/replace', async route => {
    if (route.request().method() !== 'POST') return route.continue();
    await route.fetch();
    return route.abort('connectionreset');
  });
  await teacher.dblclick('[data-replace-form] [type=submit]');
  await delivery(teacher, '已换卷，等待学生接收');
  await sleep(4500);
  assert.equal(await teacher.innerText('.replace-state'), '已换卷，等待学生接收');
  await teacher.click('text=重发通知');
  await teacher.waitForFunction(() => /第 2 次/.test(document.querySelector('[data-replace-status]').textContent));
  await shot(teacher, 'teacher-waiting');
  assert.equal((await get('/__t/state')).links.length, 2);
  const online = Date.now();
  await c.context().setOffline(false);
  report.reconnect = await notice(c, online);
  const newC = await arrive(c, urlC);
  await delivery(teacher, '学生已收到');

  // The new recording gets lost before the start. No clock runs, and the page goes on by itself.
  const gate = pattern => c.waitForFunction(p => new RegExp(p).test(document.querySelector('#simulationAudioGateState').textContent), pattern, {timeout: 14000});
  const row = async () => (await get('/__t/state')).rows.find(r => newC.endsWith(r.access_token));
  await get('/__t/recording/gone');
  await teacher.waitForSelector('[data-replace-status] .replace-alert');
  assert.match(await teacher.innerText('[data-replace-status] .replace-alert'), /新卷现在不能正常开考：听力第 1 部分的录音缺失.*学生还没有开始计时/);
  await shot(teacher, 'teacher-recording-lost');
  await c.goto(newC + '/listening');
  await gate('录音暂时不能播放，正在自动重试。还没有开始计时，请告诉老师。');
  await shot(c, 'student-recording-lost');
  assert.equal((await row()).listening_started_at, 'None');
  await get('/__t/recording/back');
  const back = Date.now();
  await gate('音频已准备');
  report.recording = Date.now() - back;
  await teacher.waitForSelector('[data-replace-status] .replace-alert', {state: 'detached'});
  // Lost once more, after the page has looked at it: the server does not start the clock.
  await get('/__t/recording/gone');
  await c.click('#simulationAudioStart');
  await gate('无法开始：听力录音暂时不能播放，还没有开始计时');
  assert.equal((await row()).listening_started_at, 'None');
  await get('/__t/recording/back');
  await gate('音频已准备');
  await c.click('#simulationAudioStart');
  await c.waitForFunction(() => document.querySelector('#simulationAudioGate').hidden);
  assert.notEqual((await row()).listening_started_at, 'None');

  // The study desk of an account, and the proctoring page of the teacher on a phone.
  await d.goto(base + '/exam/1');
  await enter(d, 'Synthetic Account');
  const phone = await window({width: 390, height: 844});
  await d.goto(base + '/__t/login/account?next=/practice');
  await sleep(1000);
  await phone.goto(base + '/__t/login/teacher?next=/admin/mock-exams/1/integrity/');
  await phone.waitForSelector('.integrity-student');
  const card = phone.locator('.integrity-student', {hasText: 'Synthetic Account'});
  await card.locator('text=换卷').click();
  await phone.waitForSelector('[data-replace-form]');
  await phone.check('[name=replace_mode][value=choose]');
  await phone.selectOption('[name=listening_source]', 'existing');
  await phone.selectOption('[name=listening_test_id]', 'other-listening');
  await phone.selectOption('[name=reading_source]', 'keep');
  await sleep(300);
  await shot(phone, 'phone-panel');
  report.phoneOverflow = await phone.evaluate(() => { const box = document.querySelector('.replace-dialog'); return box.scrollWidth - box.clientWidth; });
  assert.equal(report.phoneOverflow, 0);
  const moment = await confirm(phone);
  report.desk = await notice(d, moment);
  await arrive(d, base + '/exam/1/');
  await delivery(phone, '学生已收到');
  await phone.keyboard.press('Escape');
  await phone.waitForFunction(() => /换卷后的新场/.test(document.body.innerText) && /已换卷 · 不计成绩/.test(document.body.innerText));
  await shot(phone, 'phone-integrity');

  // The new paper runs like any other.
  await a.goto(newA);
  assert.equal(await begin(a, newA), true);
  assert.match(await text(a), /The other room has a window/);
  const last = await get('/__t/state');
  assert.notEqual(last.rows.find(r => newA.endsWith(r.access_token)).listening_started_at, 'None');
  await teacher.goto(base + '/admin/mock-exams/1/sessions');
  await shot(teacher, 'teacher-results');
  const results = await text(teacher);
  assert.match(results, /共 1 人作答/);

  report.queries = Object.fromEntries(Object.entries(await get('/__t/queries')).filter(([k]) => /replacement|student_mock_exams|exam_integrity.dashboard_data/.test(k)));
  report.refusedHosts = [...refused];
  report.dialogs = dialogs;
  assert.deepEqual(dialogs, []);
}
/* Two sittings of the same student. The teacher compares, keeps one and gives a reason for the other. */
async function duplicates() {
  const student = await window(), url = await enter(student, 'Synthetic Twice'), api = url.replace('/exam/', '/api/exam/');
  await begin(student, url);
  const answer = value => student.request.put(api + '/draft/listening', {data: {answers: {1: value}}});
  assert.equal((await answer('TRUE')).status(), 200);
  const row = async token => (await get('/__t/state')).rows.find(r => r.access_token === token);
  const first = Number((await row(url.split('/').pop())).id), other = (await get('/__t/twin')).id;
  const teacher = await window();
  await teacher.goto(base + '/__t/login/teacher?next=/admin/mock-exams/1/sessions');
  assert.equal(await teacher.locator('[data-duplicates]').count(), 2);
  const submit = '[data-duplicates-form] [type=submit]', choose = async size => {
    assert(await teacher.isDisabled(submit));
    assert.equal(await teacher.locator('[data-void]:visible').count(), 0);
    await teacher.check(`[name=keep][value="${other}"]`);
    assert(await teacher.isDisabled(submit), 'nothing is chosen for the teacher');
    await teacher.check(`[name=void][value="${first}"]`);
    if (size) await shot(teacher, size);
  };
  // First from the panel which refuses another paper, on a phone.
  await teacher.setViewportSize({width: 390, height: 844});
  await teacher.click(`#session-${first} [data-replace]`);
  await teacher.click('.replace-dialog [data-duplicates]');
  await teacher.waitForSelector('[data-duplicates-form]');
  await choose('phone-duplicates');
  assert.equal(await teacher.evaluate(() => { const box = document.querySelector('.replace-dialog'); return box.scrollWidth - box.clientWidth; }), 0);
  await teacher.keyboard.press('Escape');
  await teacher.setViewportSize({width: 1280, height: 840});
  await teacher.click(`#session-${other} [data-duplicates]`);
  await teacher.waitForSelector('[data-duplicates-form]');
  const page = await teacher.innerText('[data-replace-panel]');
  for (const part of ['Synthetic Twice (moved)', '2 个有效场次', '已填 1 处', '保存答案', '听力未开始', '进行中 · 章节页', '仅记录']) assert(page.includes(part), part);
  await choose();
  const sent = [];
  teacher.on('request', r => { if (r.method() === 'POST') sent.push(r.url()); });
  await teacher.click(submit);                               // a reason is missing
  await sleep(300);
  assert.deepEqual(sent, []);
  assert.match(await teacher.innerText('[data-void]:visible'), /学生可能正在这一场作答/);
  await teacher.fill('[data-void-reason]:visible input', '改名前误开的一场');
  await teacher.locator('[data-void]:visible').scrollIntoViewIfNeeded();
  await shot(teacher, 'teacher-duplicates');
  assert.equal((await answer('FALSE')).status(), 200);       // the student writes on meanwhile
  await teacher.click(submit);
  await teacher.waitForSelector('[data-replace-error]:not([hidden])');
  assert.match(await teacher.innerText('[data-replace-error]'), /刚刚有变化.*没有作废任何场次/);
  assert.equal((await row(url.split('/').pop())).status, 'in_progress');
  await choose();
  await teacher.fill('[data-void-reason]:visible input', '改名前误开的一场');
  await teacher.route('**/duplicates', async route => {      // done, but the answer gets lost
    if (route.request().method() !== 'POST') return route.continue();
    await route.fetch();
    return route.abort('connectionreset');
  });
  const from = Date.now();
  await teacher.click(submit);
  await teacher.waitForFunction(() => /只有一个有效场次/.test(document.querySelector('.replace-dialog').innerText));
  assert.match(await teacher.innerText('.replace-dialog'), new RegExp(`场次 ${first}.+当时保留场次 ${other} · 原因：改名前误开的一场`));
  assert.match(await teacher.innerText('[data-replace-error]'), /没有收到答复/);
  assert(await teacher.locator('[data-replace-error]').evaluate(e => e.getBoundingClientRect().bottom < e.nextElementSibling.getBoundingClientRect().top), 'above what it speaks of');
  await shot(teacher, 'teacher-duplicates-done');
  report.moved = await notice(student, from);
  assert.match(await text(student), /这一场是重复的，老师已停用/);
  await shot(student, 'student-duplicate');
  await student.waitForURL(address => address.pathname.endsWith('/session/twin'));
  assert.deepEqual([(await row('twin')).status, (await row(url.split('/').pop())).status], ['in_progress', 'replaced']);
  await teacher.keyboard.press('Escape');                    // the list reads itself again
  await teacher.waitForFunction(id => /已作废/.test(document.querySelector('#session-' + id)?.innerText), first);
  assert.match(await teacher.innerText(`#session-${first}`), /重复场次 · 已作废[^]+改名前误开的一场[^]+保留的是场次/);
  assert.equal(await teacher.locator('[data-duplicates]').count(), 0);
  await shot(teacher, 'teacher-duplicates-results');
}
/* The clock of the student's computer is wrong by ``ms``. Only the server's time may count. */
async function wrongClock(name, ms) {
  const page = await window(), exact = Date.now;
  await page.addInitScript(ms => {
    const right = Date, shift = () => ms + (window.clockMoved || 0);
    window.Date = class extends right { constructor(...args) { super(...(args.length ? args : [right.now() + shift()])); } static now() { return right.now() + shift(); } };
  }, ms);
  const url = await enter(page, name), row = async () => (await get('/__t/state')).rows.find(r => url.endsWith(r.access_token));
  const left = () => page.evaluate(() => { const [m, s] = document.querySelector('#examCountdown').textContent.split(':').map(Number); return m * 60 + s; });
  const right = async section => (Date.parse((await row())[section + '_deadline_at'].replace(' ', 'T') + 'Z') - exact()) / 1000;
  const close = async (section, what) => { const [shown, real] = [await left(), await right(section)]; assert(Math.abs(shown - real) < 2.5, `${name} ${what}: shows ${shown}, really ${real}`); };
  await page.goto(url + '/listening');
  await page.waitForFunction(() => /音频已准备/.test(document.querySelector('#simulationAudioGateState').textContent));
  await page.click('#simulationAudioStart');
  await page.waitForFunction(() => document.querySelector('#simulationAudioGate').hidden);
  await page.waitForFunction(() => { const a = document.querySelector('audio'); return !a.paused && a.currentTime > 0; });
  const from = await page.evaluate(() => document.querySelector('audio').currentTime);
  assert(from < 4, `${name}: the recording begins at ${from} s`);
  await sleep(1200);
  await close('listening', 'listening');
  await page.evaluate(() => { window.__simulationAudioComplete = true; window.dispatchEvent(new CustomEvent('simulation:audio-complete')); });
  if (ms > 0) await reachable(page, 'listening');
  await page.request.post(url.replace('/exam/', '/api/exam/') + '/submit-listening', {data: {answers: {}}});
  await page.goto(url + '/reading');
  await sleep(1100);
  await close('reading', 'reading');
  // Somebody sets the clock an hour ahead now. Nothing is handed in, and the time stays right.
  await page.evaluate(() => { window.clockMoved = 3600000; });
  await sleep(2600);
  await close('reading', 'reading, clock moved');
  assert.equal((await row()).reading_submitted_at, 'None');
}
async function clock() {
  await Promise.all([wrongClock('Synthetic Early', 90000), wrongClock('Synthetic Late', -90000)]);
}
async function main() {
  for (let i = 0; ; i += 1) { try { await get('/__t/state'); break; } catch (e) { if (i > 60) throw e; await sleep(200); } }
  browser = await chromium.launch({executablePath: process.env.D112_CHROMIUM || undefined, args: ['--autoplay-policy=no-user-gesture-required']});
  await {replacement, saving, moving, duplicates, clock}[part]();
  assert.deepEqual(dialogs, []);
}
const limit = new Promise((_done, fail) => setTimeout(() => fail(new Error('took too long after: ' + step)), 80000));
Promise.race([main(), limit]).then(() => console.log('WEB_OK', part, JSON.stringify(report)), async error => { console.log('WEB_FAILED', part, error, JSON.stringify({...report, dialogs})); process.exitCode = 1; await browser?.contexts().at(0)?.pages()[0]?.screenshot({path: out + '/failed.png'}).catch(() => {}); })
  .finally(async () => { await browser?.close(); process.exit(); });
