'use strict';
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const [port, out] = process.argv.slice(2), base = 'http://127.0.0.1:' + port;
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

async function main() {
  for (let i = 0; ; i += 1) { try { await get('/__t/state'); break; } catch (e) { if (i > 60) throw e; await sleep(200); } }
  browser = await chromium.launch({executablePath: process.env.D112_CHROMIUM || undefined, args: ['--autoplay-policy=no-user-gesture-required']});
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
const limit = new Promise((_done, fail) => setTimeout(() => fail(new Error('took too long after: ' + step)), 80000));
Promise.race([main(), limit]).then(() => console.log('WEB_OK', JSON.stringify(report)), async error => { console.log('WEB_FAILED', error, JSON.stringify({...report, dialogs})); process.exitCode = 1; await browser?.contexts().at(0)?.pages()[0]?.screenshot({path: out + '/failed.png'}).catch(() => {}); })
  .finally(async () => { await browser?.close(); process.exit(); });
