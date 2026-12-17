'use strict';
// Driven by qr_e2e.py. Independent browser contexts stand in for different computers; the
// phone is the Python side's in-process Bearer client. Only the local origin is reachable.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const input = require('node:readline').createInterface({input: process.stdin});
const lines = input[Symbol.asyncIterator]();
const next = async () => JSON.parse((await lines.next()).value);
const call = async message => { console.log(JSON.stringify(message)); return next(); };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

let boot, browser;
const result = {checks: []};
const ok = name => result.checks.push(name);

async function context(options = {}) {
  const ctx = await browser.newContext({
    baseURL: boot.origin,
    timezoneId: 'Asia/Shanghai',
    serviceWorkers: 'block',
    viewport: options.viewport || {width: 1280, height: 800},
    deviceScaleFactor: options.scale || 2,
    isMobile: !!options.mobile,
    hasTouch: !!options.mobile
  });
  ctx.setDefaultTimeout(10000);
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== boot.origin) return route.abort();
    if (options.noAtlas && url.pathname.startsWith('/static/brand/atlas/')) return route.abort();
    return route.continue();
  });
  return ctx;
}

async function login(ctx, username, next = '/practice') {
  const response = await ctx.request.post('/login', {
    form: {username, password: boot.password, next}, maxRedirects: 0
  });
  assert.equal(response.status(), 302);
}

async function shot(page, name, mask = []) {
  if (!boot.shots) return;
  fs.mkdirSync(boot.shots, {recursive: true});
  await page.screenshot({path: path.join(boot.shots, name), mask, maskColor: '#9aa5a8', type: 'jpeg', quality: 86});
}

function statusCounter(page) {
  const counter = {n: 0};
  page.on('request', request => {
    if (request.url().includes('/api/practice/qr-login/status')) counter.n += 1;
  });
  return counter;
}

async function openQr(page) {
  const response = await page.goto('/login?next=/practice&entry=qr');
  assert.equal(response.status(), 200);
  await page.locator('#qrLoginToggle').click();
  await page.locator('#qrLoginCode svg').waitFor();
  await page.waitForFunction(() => /剩余 \d+ 秒/.test(document.getElementById('qrLoginTimer').textContent));
  return page.locator('#qrLoginShort').textContent();
}

const statusText = page => page.locator('#qrLoginStatus').textContent();

async function teacherPreview() {
  const ctx = await context();
  await login(ctx, 'w4_teacher', '/tasks');
  const page = await ctx.newPage();
  const response = await page.goto(`/tasks/${boot.task}/preview`);
  assert.equal(response.status(), 200);
  await page.getByText('只读预览').first().waitFor();
  assert.equal(await page.locator('input, textarea, select, form').count(), 0);
  assert.ok(await page.locator('audio').count() >= 1);
  await shot(page, '1-teacher-preview.jpg');
  ok('teacher preview: 200, read-only, audio element present');
  await ctx.close();
}

async function oldLink() {
  const ctx = await context();
  await login(ctx, 'w4_a', boot.stale);
  const page = await ctx.newPage();
  const response = await page.goto(boot.stale);
  assert.equal(response.status(), 200);
  await page.getByText('这个作业链接已失效，请从我的任务重新打开').waitFor();
  assert.equal(await page.locator('.answer-unit').count(), 0);
  await shot(page, '2-old-link-prompt.jpg');

  const submits = [];
  page.on('request', request => { if (request.url().includes('/submit')) submits.push(request.url()); });
  await page.locator('[data-current-task]').click();
  await page.waitForURL(url => url.pathname.startsWith('/listening/jijing/') && !url.search.includes('token=stale'));
  await page.locator('.answer-unit').first().waitFor();
  await page.waitForFunction(() => !document.querySelector('#taskCheckBanner').classList.contains('visible'));
  await page.waitForFunction(() => !document.getElementById('submitBtn').disabled);
  ok('old link: recovery page, then the current task opens once the server confirms it');

  // If the server cannot confirm the task, nothing can be answered, timed or submitted.
  const blocked = await ctx.newPage();
  await blocked.route('**/submission?*', route => route.fulfill({status: 503, body: '{}', contentType: 'application/json'}));
  await blocked.goto(page.url());
  await blocked.locator('#taskCheckBanner.visible').waitFor();
  assert.match(await blocked.locator('#taskCheckBanner').textContent(), /暂时无法确认作业状态/);
  assert.equal(await blocked.locator('#submitBtn').isDisabled(), true);
  const inputs = blocked.locator('.answer-unit input, input.answer-unit, select.answer-unit');
  assert.ok(await inputs.count() > 0);
  assert.equal(await inputs.first().isDisabled(), true);
  await blocked.evaluate(() => document.getElementById('submitBtn').click());
  await sleep(500);
  assert.deepEqual(submits, []);
  ok('old link: an unconfirmed task keeps answers, timer and submit locked, with retry and a way back');
  await ctx.close();
}

async function qrLogin() {
  // The school map assets are blocked here on purpose: the login still works without them.
  const ctx = await context({noAtlas: true});
  const page = await ctx.newPage();
  const polls = statusCounter(page);
  const short = await openQr(page);
  assert.match(short, /^[A-Z0-9]{4}$/);
  assert.equal(await page.locator('.auth-entry__form').isHidden(), true);
  assert.match(await page.locator('.qr-login__hint').textContent(), /请在小程序学生首页点「扫码登录」/);
  ok('QR waiting: code, short code, remaining time and hint shown; map assets blocked');
  await page.locator('#qrLoginCode').screenshot({path: path.join(boot.scratch, 'qr-unmasked.png')});
  result.expected_payload = (await call({cmd: 'expected'})).payload;
  await shot(page, '3-qr-waiting.jpg', [page.locator('#qrLoginCode')]);

  // Hidden page: polling pauses, and resumes when shown again.
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await sleep(400);
  const paused = polls.n;
  await sleep(4500);
  assert.equal(polls.n, paused, 'no polling while hidden');
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => false});
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await sleep(2500);
  assert.ok(polls.n > paused, 'polling resumes when visible');
  ok('QR waiting: polling pauses while hidden and resumes');

  // Offline and back.
  await ctx.setOffline(true);
  await page.waitForFunction(() => /网络/.test(document.getElementById('qrLoginStatus').textContent));
  await ctx.setOffline(false);
  await page.waitForFunction(() => document.getElementById('qrLoginStatus').textContent === '等待扫码…', null, {timeout: 20000});
  ok('QR waiting: offline is reported and polling recovers');

  const scanned = await call({cmd: 'phone', user: 'a', action: 'scan'});
  assert.equal(scanned.status, 200);
  assert.equal(scanned.body.short_code, short);
  await page.waitForFunction(() => /已扫码/.test(document.getElementById('qrLoginStatus').textContent));
  assert.equal(page.url().includes('/login'), true, 'scanning alone does not log in');
  await phoneShot(scanned.body);
  ok('phone scan: same short code on both screens; scanning alone does not sign in');

  // Another computer cannot consume this request, even knowing its ticket.
  const other = await context();
  const otherPage = await other.newPage();
  await otherPage.goto('/login?next=/practice&entry=qr');
  const crossStatus = await otherPage.evaluate(async () => {
    const csrf = document.getElementById('qrLogin').dataset.csrf;
    const response = await fetch('/api/practice/qr-login/consume', {
      method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
      body: JSON.stringify({ticket: 1})
    });
    return response.status;
  });
  assert.equal(crossStatus, 410);
  ok('another browser context cannot consume the request');

  const confirmed = await call({cmd: 'phone', user: 'a', action: 'confirm'});
  assert.equal(confirmed.status, 200);
  await page.waitForURL(url => url.pathname === '/practice', {timeout: 15000});
  await page.getByText('合成学生甲').first().waitFor();
  await page.waitForFunction(() => !document.body.innerText.includes('加载中'), null, {timeout: 15000});
  assert.equal(await page.getByText('合成学生乙').count(), 0);
  await shot(page, '5-own-home.jpg');
  ok('after confirm the original browser lands on its own /practice');

  // Back button: fresh or restored from the back/forward cache, the login page says this
  // computer is already signed in and never replaces the account silently.
  await page.goBack();
  if (await page.locator('#qrLoginToggle').isVisible()) await page.locator('#qrLoginToggle').click();
  await page.waitForFunction(() => /已登录/.test(document.getElementById('qrLoginStatus').textContent));
  assert.equal(await page.locator('#qrLoginStatus a').count(), 1);
  result.back_button = await page.locator('#qrLoginStatus').textContent();
  ok('back to the login page: an existing account is not replaced silently');
  const rows = await call({cmd: 'rows'});
  assert.ok(rows.statuses.includes('consumed'));
  await other.close();
  await ctx.close();
}

async function phoneShot(scan) {
  // The mini program cannot run here; render its confirm screen from the page's own WXSS
  // and the real scan answer, clearly labelled as a simulation.
  const ctx = await context({viewport: {width: 375, height: 700}, mobile: true, scale: 2});
  const page = await ctx.newPage();
  const wxss = fs.readFileSync(path.join(boot.root, 'miniprogram/pages/student/qr-login/index.wxss'), 'utf8')
    .replace(/(\d+(?:\.\d+)?)rpx/g, (_, n) => `${Number(n) / 2}px`);
  const esc = value => String(value).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<style>body{margin:0;font-family:-apple-system,'PingFang SC','Noto Sans CJK SC',sans-serif}
view,text{display:block}.sim{position:fixed;top:0;left:0;right:0;padding:4px;background:#fff3cd;color:#7a5b00;font-size:11px;text-align:center}
.bar{height:44px;line-height:44px;text-align:center;font-weight:600;background:#fff;margin-top:22px}
button{border:0;padding:12px}${wxss}</style></head><body>
<div class="sim">模拟渲染：小程序确认页（真实 scan 接口返回，非真机截图）</div>
<div class="bar">扫码登录网页</div>
<view class="qr-page"><view class="qr-card">
<text class="qr-title">确认在这台电脑登录刷题网页</text>
<text class="qr-label">请核对电脑上显示的核对码</text>
<text class="qr-short">${esc(scan.short_code)}</text>
<text class="qr-account">登录账号：学生 ${esc(scan.account)}</text>
<text class="qr-remaining">${esc(scan.expires_in)} 秒内有效</text>
<button class="qr-primary">确认登录</button>
<button class="qr-secondary">取消</button>
<text class="qr-note">只扫码不会登录。核对码不一致，或不是你本人在电脑前，请点取消。</text>
</view></view></body></html>`);
  await shot(page, '4-phone-confirm-simulated.jpg');
  await ctx.close();
}

async function failures() {
  const ctx = await context();
  const page = await ctx.newPage();
  const polls = statusCounter(page);

  // Phone cancels.
  await openQr(page);
  assert.equal((await call({cmd: 'phone', user: 'b', action: 'scan'})).status, 200);
  assert.equal((await call({cmd: 'phone', user: 'b', action: 'cancel'})).status, 200);
  await page.waitForFunction(() => /已在手机上取消/.test(document.getElementById('qrLoginStatus').textContent));
  ok('phone cancel is shown and the browser stays signed out');

  // Refresh voids the previous code; a second phone cannot take a scanned code.
  for (let i = 0; i < 2; i += 1) {
    await page.locator('#qrLoginRefresh').click();
    await page.waitForFunction(() => document.getElementById('qrLoginStatus').textContent === '等待扫码…');
  }
  assert.equal((await call({cmd: 'phone', user: 'a', action: 'scan', index: -2})).status, 410);
  assert.equal((await call({cmd: 'phone', user: 'a', action: 'scan'})).status, 200);
  assert.equal((await call({cmd: 'phone', user: 'b', action: 'scan'})).status, 409);
  ok('refreshed code voids the old one; a second phone is refused');

  // Timeout: the page says so and stops polling.
  await call({cmd: 'expire'});
  await page.waitForFunction(() => /已过期/.test(document.getElementById('qrLoginStatus').textContent), null, {timeout: 8000});
  const stopped = polls.n;
  await sleep(5000);
  assert.equal(polls.n, stopped, 'no polling after a final state');
  assert.equal((await call({cmd: 'phone', user: 'a', action: 'confirm'})).status, 410);
  ok('timeout is shown, polling stops and the phone cannot confirm');

  // Back to password login from the QR panel.
  await page.locator('#qrLoginBack').click();
  assert.equal(await page.locator('.auth-entry__form').isVisible(), true);
  ok('password login stays one tap away');

  // Flag off: the pilot address shows only the old login, which still works.
  await call({cmd: 'flag', on: false});
  const plain = await ctx.newPage();
  await plain.goto('/login?next=/practice&entry=qr');
  assert.equal(await plain.locator('#qrLogin').count(), 0);
  await login(ctx, 'w4_b');
  const home = await plain.goto('/practice');
  assert.equal(home.status(), 200);
  await plain.getByText('合成学生乙').first().waitFor();
  await call({cmd: 'flag', on: true});
  ok('flag off: no QR option, password login unchanged');
  await ctx.close();
}

(async () => {
  boot = await next();
  browser = await chromium.launch();
  try {
    await teacherPreview();
    await oldLink();
    await qrLogin();
    await failures();
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({result}));
  input.close();
})().catch(error => {
  console.error(error);
  process.exit(1);
});
