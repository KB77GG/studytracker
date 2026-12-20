'use strict';
// PWA-1 browser cases. Started by pwa1_browser.py; reads the boot message (loopback origin,
// synthetic accounts) from stdin and talks to the supervisor in JSON lines. Every case runs in
// its own browser context (an independent profile) unless it tests shared-profile windows.
// Requests to any origin other than the loopback test origin are aborted and counted; a
// blocked document, script, fetch or XHR fails the case. Nothing here prints a password, token
// or QR content: details are redacted with the run's secrets before they leave the process.
const {chromium, webkit} = require('playwright');
const assert = require('node:assert/strict');
const input = require('node:readline').createInterface({input: process.stdin});
const lines = input[Symbol.asyncIterator]();
const send = message => console.log(JSON.stringify(message));
const call = async message => { send(message); const r = JSON.parse((await lines.next()).value); if (!r.ok) throw Error('supervisor: ' + r.error); return r; };
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const START = '/practice/app/';
const MANIFEST = START + 'manifest.webmanifest';
const R = 'ielts10_test1_reading', L = 'ielts10_test1';
let boot, browser, preset = 'F5';
const cases = [];
const CASE_LIMIT = Number(process.env.PRACTICE_CASE_LIMIT_MS || 180000);
const CRITICAL = new Set(['document', 'fetch', 'xhr', 'eventsource', 'websocket', 'manifest', 'other']);

function redact(text) {
  let out = String(text ?? '');
  for (const secret of boot.secrets || []) out = out.split(secret).join('<redacted>');
  return out.replace(/token=[^&\s"']+/g, 'token=<redacted>').replace(/sp-qr-login:1:[\w-]+/g, '<qr>')
    .replace(/Bearer [\w.-]+/g, 'Bearer <redacted>').replace(/\/session\/[^/?#\s"']+/g, '/session/<redacted>')
    .replace(/%2Fsession%2F[^%&?#\s"']+/gi, '%2Fsession%2F<redacted>');
}
function test(id, group, title, fn, {presetName} = {}) { cases.push({id, group, title, fn, presetName}); }
async function use(name) { if (preset !== name) { await call({cmd: 'preset', name}); preset = name; } }

// ---------------------------------------------------------------- contexts and helpers

async function context(options = {}) {
  const ctx = await browser.newContext({baseURL: boot.origin, timezoneId: 'Asia/Shanghai', viewport: {width: 1280, height: 800}, ...options});
  ctx.blocked = [];
  ctx.errors = [];
  await ctx.route('**/*', route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin === boot.origin) return route.continue();
    let from = '';
    try { from = new URL(request.frame().url()).pathname; } catch { from = '?'; }
    ctx.blocked.push({kind: request.resourceType(), host: url.host, from});
    return route.abort();
  });
  ctx.on('page', page => page.on('pageerror', error => ctx.errors.push(error.message.slice(0, 120))));
  ctx.setDefaultTimeout(10000);
  return ctx;
}
// Every request to another origin is aborted. A data request (document, fetch, XHR, socket),
// anything requested by the app entry, or any host outside the public CDNs that the original
// templates on main already load (base.html: Bootstrap, jQuery, Popper, Font Awesome) fails the
// case. Those CDN assets on original pages are pre-existing behaviour: recorded, not failed.
// Taken from 2f3b106 (templates/*.html and static/css/exam.css); pwa1_check verifies that each
// host is referenced there, so the list cannot grow to hide a new dependency.
const LEGACY_CDN = new Set(['cdn.jsdelivr.net', 'cdnjs.cloudflare.com', 'unpkg.com', 'cdn.tailwindcss.com', 'images.unsplash.com']);
const legacySeen = new Set();
function guard(ctx, {errors = true} = {}) {
  const bad = ctx.blocked.filter(b => CRITICAL.has(b.kind) || b.from.startsWith(START) || !LEGACY_CDN.has(b.host));
  assert.equal(bad.length, 0, 'request to a non-test origin was attempted: ' + JSON.stringify(bad.slice(0, 4)));
  for (const b of ctx.blocked) legacySeen.add(b.host + ' ' + b.kind);
  if (errors) assert.deepEqual(ctx.errors, [], 'page errors');
}
const user = key => boot.users[key];
const path = page => new URL(page.url()).pathname;
async function loginForm(page, key, password = boot.password) {
  await page.locator('#username').fill(user(key)?.username || boot.staff[key]);
  await page.locator('#password').fill(password);
  await Promise.all([page.waitForLoadState('load'), page.locator('form.auth-entry__form button[type=submit], form.auth-entry__form button.primary').first().click()]);
}
async function login(ctx, key, next = '') {
  const response = await ctx.request.post('/login', {form: {username: user(key)?.username || boot.staff[key], password: boot.password, ...(next ? {next} : {})}, maxRedirects: 0});
  assert.equal(response.status(), 302, 'password login');
  return new URL(response.headers().location, boot.origin).pathname;
}
async function desk(page, key) {
  await page.locator('body.sp-desk #content[aria-busy=false]').waitFor();
  const heading = await page.locator('main h1').first().textContent();
  if (key) assert.ok(heading.includes(user(key).name), 'desk shows the signed-in student');
  for (const other of ['a', 'b', 'c']) if (other !== key && user(other)) assert.ok(!heading.includes(user(other).name), 'no other student');
}
async function classic(page) {
  await page.locator('#practiceAssignedTasks').waitFor({state: 'attached'});
  assert.equal(await page.locator('body.sp-desk').count(), 0, 'not the W5 desk');
}
async function noInstallSurface(page) {
  assert.equal(await page.locator('link[rel=manifest]').count(), 0, 'no manifest link');
  assert.equal(await page.locator('#installLink').count(), 0, 'no install link');
  assert.equal(await page.locator('#installPanel').count(), 0, 'no install panel');
}
async function goto(page, url) {
  const response = await page.goto(url);
  return response;
}
async function fetchIn(page, url, init = {}) {
  return page.evaluate(async ([url, init]) => {
    const r = await fetch(url, {credentials: 'same-origin', cache: 'no-store', redirect: 'manual', ...init});
    const type = r.headers.get('Content-Type') || '';
    return {status: r.status, type, cache: r.headers.get('Cache-Control') || '', body: type.includes('json') ? await r.text() : ''};
  }, [url, init]);
}
function pngSize(buffer) {
  assert.equal(buffer.toString('ascii', 1, 4), 'PNG');
  return [buffer.readUInt32BE(16), buffer.readUInt32BE(20)];
}
async function phone(key) {
  const api = await require('playwright').request.newContext({baseURL: boot.origin});
  const r = await api.post('/api/wechat/login', {data: {code: 'synthetic-' + (boot.users[key] ? 'pwa1_' + key : key)}});
  const body = await r.json();
  const token = body.token || body.data?.token;
  const headers = token ? {Authorization: 'Bearer ' + token} : {};
  const act = async (action, code) => {
    const res = await api.post('/api/practice/qr-login/' + action, {headers, data: {code}});
    return {status: res.status(), body: await res.json().catch(() => ({}))};
  };
  return {
    token: !!token, status: r.status(),
    scan: code => act('scan', code), confirm: code => act('confirm', code), cancel: code => act('cancel', code),
    today: async () => { const res = await api.get('/api/miniprogram/student/tasks/today', {headers}); return {status: res.status(), body: await res.json().catch(() => ({}))}; },
    get: async url => { const res = await api.get(url, {headers}); return {status: res.status(), body: await res.json().catch(() => ({}))}; },
    close: () => api.dispose(),
  };
}
async function openQr(page) {
  await page.locator('#qrLoginToggle').click();
  await page.locator('#qrLoginCode svg path').waitFor({state: 'attached'});
  await page.waitForFunction(() => /^[A-Z0-9]{4}$/.test(document.getElementById('qrLoginShort').textContent.trim()));
  const d = await page.locator('#qrLoginCode svg path').getAttribute('d');
  const {text} = await call({cmd: 'decode', d});
  return {code: text, short: (await page.locator('#qrLoginShort').textContent()).trim()};
}
async function capability(key) {
  const p = await phone(key);
  const today = await p.today();
  await p.close();
  return today.body.practice_qr_login ?? today.body.data?.practice_qr_login;
}
function countStarts(page) {
  const seen = [];
  page.on('request', r => { if (r.isNavigationRequest() && r.frame() === page.mainFrame()) seen.push(new URL(r.url()).pathname); });
  return seen;
}

// ---------------------------------------------------------------- F: flag matrix (server, page, click path)

async function offLike(name, {deskForA}) {
  // A, C and an anonymous visitor under a preset where installation and QR must be invisible.
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await login(ctx, 'a');
    await goto(page, '/practice');
    if (deskForA) await desk(page, 'a'); else await classic(page);
    await noInstallSurface(page);
    await goto(page, START);
    assert.equal(path(page), '/practice', 'install entry falls back to /practice');
    await noInstallSurface(page);
    assert.equal((await fetchIn(page, MANIFEST)).status, 404, 'manifest unavailable');
    const owner = await page.evaluate(() => window.PracticeAccount?.owner || '');
    assert.equal((await fetchIn(page, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': owner}})).status, 404);
    await goto(page, '/practice?layout=classic');
    await classic(page);
    const anon = await context();
    const anonPage = await anon.newPage();
    for (const next of [START, '/practice']) {
      await anonPage.goto('/login?next=' + encodeURIComponent(next) + '&entry=qr');
      assert.equal(await anonPage.locator('#qrLoginToggle').count(), 0, 'QR hidden ' + next);
    }
    guard(anon);
    await anon.close();
    assert.equal(await capability('a'), false, 'mini program QR capability off');
    const c = await context();
    const cPage = await c.newPage();
    await login(c, 'c');
    await cPage.goto('/practice');
    await classic(cPage);
    await noInstallSurface(cPage);
    guard(c);
    await c.close();
    guard(ctx);
    return {preset: name};
  } finally { await ctx.close(); }
}
test('F0', 'F', 'all off: original web, no install, no QR, classroom works', async () => {
  await use('F0');
  const observed = await offLike('F0', {deskForA: false});
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await page.goto('/classroom');
    await page.locator('input[name=passcode]').fill(boot.classroom);
    await Promise.all([page.waitForLoadState('load'), page.locator('form button[type=submit], form button').first().click()]);
    await page.goto(START);
    assert.equal(path(page), '/practice', 'classroom never launches the app');
    const r = await page.goto('/reading/tests');
    assert.equal(r.status(), 200, 'classroom room opens the library');
    guard(ctx);
  } finally { await ctx.close(); }
  return observed;
});
for (const name of ['F1-desk-off', 'F1-empty-list', 'F1-malformed-list']) {
  test(name, 'F', 'invalid or incomplete enabling stays fully off', async () => { await use(name); return offLike(name, {deskForA: false}); });
}
test('F2', 'F', 'desk only: W5 desk for A, classic link works, no install or QR', async () => { await use('F2'); return offLike('F2', {deskForA: true}); });
test('F3', 'F', 'desk + install: A can open the guide; wrong password keeps the app target; no QR', async () => {
  await use('F3');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await login(ctx, 'a');
    await page.goto('/practice');
    await desk(page, 'a');
    assert.equal(await page.locator('link[rel=manifest]').count(), 0, 'manifest only on the app entry');
    await page.locator('#installLink').waitFor();
    await page.locator('#installLink').click();
    await page.locator('#installPanel[open]').waitFor();
    assert.equal(path(page), START);
    assert.equal(new URL(page.url()).hash, '', '#install consumed');
    assert.equal(await page.locator('link[rel=manifest]').count(), 1);
    await page.locator('#installClose').click();
    await page.locator('#installPanel').waitFor({state: 'hidden'});
    await ctx.clearCookies();
    await page.goto(START);
    assert.equal(path(page), '/login');
    assert.equal(new URL(page.url()).searchParams.get('next'), START);
    assert.equal(await page.locator('#qrLoginToggle').count(), 0, 'entry=qr without Q shows no QR');
    await loginForm(page, 'a', 'synthetic-wrong-password');
    await page.locator('.auth-entry__error').waitFor();
    assert.equal(await page.locator('input[name=next]').inputValue(), START, 'target kept after a wrong password');
    await loginForm(page, 'a');
    assert.equal(path(page), START);
    await desk(page, 'a');
    assert.equal(await capability('a'), false);
    guard(ctx);
  } finally { await ctx.close(); }
});
test('F4', 'F', 'desk + QR without install: designated QR entry works, app entry falls back', async () => {
  await use('F4');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await page.goto('/login?next=' + encodeURIComponent(START) + '&entry=qr');
    assert.equal(await page.locator('#qrLoginToggle').count(), 0, 'no QR on the app login while install is off');
    await page.goto('/login');
    assert.equal(await page.locator('#qrLoginToggle').count(), 0, 'plain login has no QR');
    await page.goto('/login?next=/practice&entry=qr');
    const qr = await openQr(page);
    const p = await phone('a');
    const scan = await p.scan(qr.code);
    assert.equal(scan.status, 200);
    assert.equal(scan.body.short_code, qr.short, 'both screens show the same check code');
    assert.equal((await p.confirm(qr.code)).status, 200);
    await page.waitForURL(url => url.pathname === '/practice', {timeout: 15000});
    await desk(page, 'a');
    await noInstallSurface(page);
    await page.goto(START);
    assert.equal(path(page), '/practice');
    assert.equal(await capability('a'), true);
    await p.close();
    guard(ctx);
  } finally { await ctx.close(); }
});
test('F5', 'F', 'all on for A: install and QR for A only; C and staff see the original web', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await login(ctx, 'a');
    await page.goto(START);
    await desk(page, 'a');
    assert.equal(await page.locator('link[rel=manifest]').count(), 1);
    assert.equal(await capability('a'), true);
    assert.equal(await capability('c'), false);
    for (const key of ['c', 'teacher', 'admin', 'parent']) {
      const other = await context();
      const p = await other.newPage();
      await login(other, key);
      await p.goto(START);
      assert.notEqual(path(p), START, key + ' never stays on the app entry');
      await noInstallSurface(p);
      if (key === 'c') await classic(p);
      guard(other);
      await other.close();
    }
    guard(ctx);
  } finally { await ctx.close(); }
});
test('F6', 'F', 'A and B listed, then revoke A, revoke the list, all off; restore', async () => {
  await use('F6');
  const a = await context(), b = await context();
  try {
    const pa = await a.newPage(), pb = await b.newPage();
    await login(a, 'a'); await login(b, 'b');
    await pa.goto(START); await desk(pa, 'a');
    await pb.goto(START); await desk(pb, 'b');
    await use('F6-revoke-a');
    await pa.evaluate(() => window.dispatchEvent(new Event('focus')));
    await pa.waitForURL(url => url.pathname === '/practice');
    await classic(pa);
    await noInstallSurface(pa);
    await pb.evaluate(() => window.dispatchEvent(new Event('focus')));
    await pause(800);
    assert.equal(path(pb), START, 'B keeps the app');
    await desk(pb, 'b');
    await use('F6-no-list');
    await pb.evaluate(() => window.dispatchEvent(new Event('focus')));
    await pb.waitForURL(url => url.pathname === '/practice');
    await classic(pb);
    await use('F6-all-off');
    await pa.goto(START);
    assert.equal(path(pa), '/practice');
    await classic(pa);
    const fresh = await context();
    const pf = await fresh.newPage();
    await pf.goto('/login');
    await loginForm(pf, 'a');
    assert.equal(path(pf), '/student/today', 'ordinary login keeps its original target');
    guard(fresh); await fresh.close();
    await use('F5');
    await pa.goto(START);
    await desk(pa, 'a');
    guard(a); guard(b);
  } finally { await a.close(); await b.close(); }
});

// ---------------------------------------------------------------- I: install surface and front-end states

async function appPage(ctx, init) {
  const page = await ctx.newPage();
  if (init) await page.addInitScript(init);
  return page;
}
// The manual install guide each platform must show (practice_install.js instructions()). The
// platform is worked out from the page's own state, so Mac Safari's correct "文件 → 添加到程序坞"
// passes, and a guide written for any other platform fails (guideProblem checks both ways).
const INSTALL_GUIDES = {
  wechat: /请用系统浏览器打开学习桌/,
  insecure: /此连接不支持安装/,
  ios: /Safari.*分享.*添加到主屏幕/,
  android: /浏览器菜单.*安装应用.*添加到主屏幕/,
  mac_safari: /Safari.*文件.*添加到程序坞/,
  desktop: /地址栏的安装图标.*浏览器菜单.*安装应用/,
};
function installPlatform({ua, touch, secure}) {
  if (/MicroMessenger|\bwv\b/i.test(ua)) return 'wechat';
  if (!secure) return 'insecure';
  if (/iPhone|iPad|iPod/i.test(ua) || (/Macintosh/.test(ua) && touch > 1)) return 'ios';
  if (/Android/i.test(ua)) return 'android';
  if (/Macintosh.*Version\/.*Safari\//.test(ua)) return 'mac_safari';
  return 'desktop';
}
function guideProblem(text, platform) {
  if (!INSTALL_GUIDES[platform].test(text)) return `${platform}: expected its own guide, got "${text}"`;
  const others = Object.keys(INSTALL_GUIDES).filter(k => k !== platform && INSTALL_GUIDES[k].test(text));
  return others.length ? `${platform}: guide also matches ${others}` : '';
}
async function installGuide(page) {
  const state = await page.evaluate(() => ({ua: navigator.userAgent, touch: navigator.maxTouchPoints, secure: window.isSecureContext}));
  const text = (await page.locator('#installHint').textContent()).trim();
  return {platform: installPlatform(state), text};
}
async function assertInstallGuide(page) {
  const {platform, text} = await installGuide(page);
  const problem = guideProblem(text, platform);
  assert.equal(problem, '', problem);
  return platform;
}
// Stops only the browser's own (trusted) offer, so the cases decide when an offer arrives.
const NO_NATIVE = () => addEventListener('beforeinstallprompt', event => { if (event.isTrusted) event.stopImmediatePropagation(); }, true);
async function inject(page, outcome) {
  await page.evaluate(outcome => {
    const event = new Event('beforeinstallprompt', {cancelable: true});
    event.prompt = async () => { window.promptCalls = (window.promptCalls || 0) + 1; return {outcome}; };
    window.dispatchEvent(event);
    if (!event.defaultPrevented) throw Error('offer was not captured');
  }, outcome);
}
test('I1', 'I', 'manifest, icons, private no-store responses, no service worker or cache', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await login(ctx, 'a');
    const launch = await page.goto(START);
    assert.match(launch.headers()['cache-control'] || '', /no-store/);
    assert.match(launch.headers()['cache-control'] || '', /private/);
    await desk(page, 'a');
    assert.equal(await page.locator('link[rel=manifest]').getAttribute('crossorigin'), 'use-credentials');
    const response = await ctx.request.get(MANIFEST);
    assert.equal(response.status(), 200);
    assert.match(response.headers()['content-type'], /^application\/manifest\+json/);
    assert.match(response.headers()['cache-control'] || '', /private/);
    assert.match(response.headers()['cache-control'] || '', /no-store/);
    const text = await response.text();
    const data = JSON.parse(text);
    for (const key of ['id', 'start_url', 'scope']) assert.equal(data[key], START);
    assert.equal(data.display, 'standalone');
    for (const value of [user('a').username, user('a').name, String(user('a').id), ...Object.values(boot.tasks.a).map(t => String(t.id))]) {
      assert.ok(!text.includes('"' + value + '"') && !text.includes(value + '&') && !text.includes(user('a').name), 'manifest carries nothing personal');
    }
    const sizes = {};
    for (const icon of data.icons) {
      const png = await (await ctx.request.get(icon.src)).body();
      sizes[icon.sizes] = pngSize(png).join('x');
      assert.equal(sizes[icon.sizes], icon.sizes, 'icon real size');
    }
    const apple = await page.locator('link[rel=apple-touch-icon]').getAttribute('href');
    assert.equal(pngSize(await (await ctx.request.get(apple)).body()).join('x'), '180x180');
    const anon = await context();
    const redirect = await anon.request.get(START, {maxRedirects: 0});
    assert.equal(redirect.status(), 302);
    assert.match(redirect.headers()['cache-control'] || '', /no-store/, 'redirect is private too');
    await anon.close();
    assert.equal(await page.evaluate(async () => (await navigator.serviceWorker?.getRegistrations())?.length || 0), 0);
    assert.equal(await page.evaluate(async () => (await window.caches?.keys())?.length || 0), 0);
    guard(ctx);
    return {icons: sizes, apple: '180x180'};
  } finally { await ctx.close(); }
});
test('I2', 'I', 'from /practice through the visible link; keyboard, Escape and focus return', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    await page.goto('/practice');
    await desk(page, 'a');
    await page.locator('#installLink').waitFor();
    await page.locator('#installLink').focus();
    await Promise.all([page.waitForURL(url => url.pathname === START), page.keyboard.press('Enter')]);
    await page.locator('#installPanel[open]').waitFor();
    assert.equal(await page.evaluate(() => document.activeElement?.id), 'installClose', 'focus starts on 关闭');
    await page.keyboard.press('Escape');
    await page.locator('#installPanel').waitFor({state: 'hidden'});
    await page.waitForFunction(() => document.activeElement?.id === 'installLink');
    await page.keyboard.press('Enter');
    await page.locator('#installPanel[open]').waitFor();
    await page.keyboard.press('Tab');
    const order = [await page.evaluate(() => document.activeElement?.tagName + ':' + (document.activeElement?.id || document.activeElement?.textContent.trim()))];
    await page.locator('#installClose').click();
    await page.waitForFunction(() => document.activeElement?.id === 'installLink');
    guard(ctx);
    return {tab_after_open: order};
  } finally { await ctx.close(); }
});
test('I3', 'I', 'no install event: manual guide, no install button, learning continues', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    await page.goto(START + '#install');
    await page.locator('#installPanel[open]').waitFor();
    await desk(page, 'a');
    assert.ok(await page.locator('#installNow').isHidden(), 'no button without an offer');
    const platform = await assertInstallGuide(page);
    await page.locator('#installClose').click();
    const first = page.locator('#practiceAssignedTasks a.practice-task[href]').first();
    const href = await first.getAttribute('href');
    assert.ok(href && href !== '#' && href.startsWith('/'), 'task link is real');
    await Promise.all([page.waitForURL(url => url.pathname !== START), first.click()]);
    assert.ok(/^\/(reading|listening)\//.test(path(page)) || path(page).startsWith('/practice/vocabulary'), 'opened the task');
    guard(ctx);
    return {platform};
  } finally { await ctx.close(); }
});
test('I4', 'I', 'offer arriving before the optional script is kept; one prompt per click', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route('**/practice_install.js*', async route => { await gate; await route.continue().catch(() => {}); });
    await page.goto(START, {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => {
      const event = new Event('beforeinstallprompt', {cancelable: true});
      event.prompt = async () => { window.promptCalls = (window.promptCalls || 0) + 1; return {outcome: 'dismissed'}; };
      window.dispatchEvent(event);
      window.earlyCaptured = event.defaultPrevented;
    });
    assert.equal(await page.evaluate(() => window.earlyCaptured), true, 'early offer captured by the page head');
    release();
    await page.locator('#installLink').waitFor();
    await page.locator('#installLink').click();
    await page.locator('#installNow').waitFor();
    assert.equal(await page.evaluate(() => window.promptCalls || 0), 0, 'no automatic prompt');
    await page.locator('#installNow').click();
    await page.getByText(/已取消/).waitFor();
    assert.equal(await page.evaluate(() => window.promptCalls), 1);
    assert.ok(await page.locator('#installNow').isHidden(), 'a used offer cannot be replayed');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('I5', 'I', 'dismissed, then accepted-but-not-installed, then installed event', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    await page.goto(START);
    await desk(page, 'a');
    await page.locator('#installLink').waitFor();
    await inject(page, 'dismissed');
    await page.locator('#installLink').click();
    await page.locator('#installNow').click();
    await page.getByText(/已取消/).waitFor();
    await inject(page, 'accepted');
    await page.locator('#installNow').waitFor();
    await page.locator('#installNow').click();
    await page.getByText(/已确认安装请求/).waitFor();
    assert.doesNotMatch(await page.locator('#installHint').textContent(), /已安装。/, 'accepting is not installing');
    await page.locator('#installClose').click();
    assert.ok(await page.locator('#installLink').isHidden());
    await page.evaluate(() => window.dispatchEvent(new Event('appinstalled')));
    await page.goto(START + '#install');
    await desk(page, 'a');
    guard(ctx);
    return {prompts: await page.evaluate(() => window.promptCalls || 0)};
  } finally { await ctx.close(); }
});
test('I6', 'I', 'already installed (standalone window or related app): no guide, tasks usable', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const standalone = await appPage(ctx, () => {
      const real = window.matchMedia.bind(window);
      window.matchMedia = query => /display-mode: standalone/.test(query) ? {matches: true, media: query, addEventListener() {}, removeEventListener() {}} : real(query);
    });
    await standalone.goto(START + '#install');
    await desk(standalone, 'a');
    assert.ok(await standalone.locator('#installLink').isHidden());
    assert.ok(await standalone.locator('#installPanel').isHidden());
    const page = await ctx.newPage();
    await page.addInitScript(origin => { navigator.getInstalledRelatedApps = async () => [{platform: 'webapp', url: origin + '/practice/app/manifest.webmanifest'}]; }, boot.origin);
    await page.goto(START);
    await desk(page, 'a');
    await page.waitForFunction(() => document.getElementById('installLink').hidden);
    assert.ok(await page.locator('[data-task-id]').count() > 0);
    guard(ctx);
  } finally { await ctx.close(); }
});
for (const [id, blocked] of [['I7', true], ['I8', false]]) {
  test(id, 'I', (blocked ? 'install script fails' : 'install script delayed 3 s') + ': tasks still load and open', async () => {
    await use('F5');
    const ctx = await context();
    let release;
    try {
      const page = await appPage(ctx, NO_NATIVE);
      await login(ctx, 'a');
      const gate = new Promise(resolve => { release = resolve; });
      await page.route('**/practice_install.js*', async route => {
        if (blocked) return route.abort();
        await gate; await route.continue().catch(() => {});
      });
      setTimeout(() => release(), 3000);
      await page.goto(START, {waitUntil: 'commit'});
      await page.locator('#content[aria-busy=false] [data-task-id]').first().waitFor({timeout: 6000});
      assert.ok(await page.locator('#installLink').isHidden(), 'install link stays hidden until its script runs');
      await page.getByText('查看全部', {exact: true}).click();
      await page.getByText('查看今日计划', {exact: true}).waitFor();
      if (!blocked) await page.locator('#installLink').waitFor({timeout: 6000});
      assert.deepEqual(ctx.errors, []);
    } finally { release?.(); await ctx.close(); }
  });
}
test('I9', 'I', 'WeChat, iPhone and Android browsers get the matching manual guide', async () => {
  await use('F5');
  const observed = {};
  for (const [name, agent, hint] of [
    ['wechat', 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126 Mobile MicroMessenger/8.0', '系统浏览器'],
    ['iphone', 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile Safari/604.1', '添加到主屏幕'],
    ['android', 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126 Mobile Safari/537.36', '安装应用'],
  ]) {
    const ctx = await context({userAgent: agent, viewport: {width: 390, height: 780}});
    try {
      const page = await appPage(ctx, NO_NATIVE);
      await login(ctx, 'a');
      await page.goto(START + '#install');
      await page.locator('#installPanel[open]').waitFor();
      const text = await page.locator('#installHint').textContent();
      assert.ok(text.includes(hint), name + ' guide');
      assert.ok(await page.locator('#installNow').isHidden());
      assert.ok(await page.locator('#installPanel').evaluate(el => el.scrollWidth <= el.clientWidth + 1), 'fits a phone width');
      observed[name] = 'guide shown';
      guard(ctx);
    } finally { await ctx.close(); }
  }
  return observed;
});
test('I10', 'I', 'offline and back: note only, no reload, no navigation, no identity change', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    await page.goto(START);
    await desk(page, 'a');
    await page.evaluate(() => { window.sentinel = 42; });
    const starts = countStarts(page);
    await ctx.setOffline(true);
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await page.locator('#connectionNote[data-weak]').waitFor();
    await ctx.setOffline(false);
    await page.getByText(/连接已恢复/).waitFor();
    assert.equal(await page.evaluate(() => window.sentinel), 42, 'no reload');
    assert.deepEqual(starts, [], 'no navigation');
    await desk(page, 'a');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('I11', 'I', 'manifest reachable but the task list fails: retry button, no false recovery', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    let requests = 0;
    await page.route('**/api/practice/tasks', route => { requests++; return route.fulfill({status: 503, body: '{}'}); });
    await page.goto(START);
    await page.getByText('重试', {exact: true}).waitFor();
    const head = page.waitForResponse(r => r.request().method() === 'HEAD' && r.url().endsWith('manifest.webmanifest'));
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    assert.equal((await head).status(), 200);
    await pause(300);
    assert.ok(await page.locator('#connectionNote').evaluate(n => n.hasAttribute('data-weak')), 'still reported as not loaded');
    assert.doesNotMatch(await page.locator('#connectionNote').textContent(), /已恢复/);
    assert.equal(requests, 1, 'no silent retry');
    await page.unroute('**/api/practice/tasks');
    await Promise.all([page.waitForLoadState('load'), page.getByText('重试', {exact: true}).click()]);
    await desk(page, 'a');
    assert.ok(await page.locator('[data-task-id]').count() > 0, 'real tasks after retry');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('I12', 'I', 'task list slower than 4 s: waiting note, then tasks, one request, no reload', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    let requests = 0;
    await page.route('**/api/practice/tasks', async route => { requests++; await pause(5200); await route.continue().catch(() => {}); });
    await page.goto(START);
    await page.getByText(/仍在加载/).waitFor({timeout: 8000});
    await desk(page, 'a');
    await page.waitForFunction(() => !document.getElementById('connectionNote').hasAttribute('data-weak'));
    assert.equal(requests, 1);
    guard(ctx);
  } finally { await ctx.close(); }
});
test('I13', 'I', 'native install offer on this browser (observation)', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    await login(ctx, 'a');
    await page.goto(START);
    await desk(page, 'a');
    await page.locator('#installLink').waitFor();
    await page.locator('#installLink').click();
    let offered = false;
    try { await page.locator('#installNow').waitFor({timeout: 5000}); offered = true; } catch { offered = false; }
    assert.equal(await page.evaluate(() => window.promptCalls || 0), 0, 'never prompts by itself');
    guard(ctx);
    return {native_offer: offered, note: offered ? 'browser fired beforeinstallprompt on loopback' : 'no native offer: manual guide only'};
  } finally { await ctx.close(); }
});

const SAFARI_MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15';
test('I14', 'I', 'install guide per platform, Mac Safari included; another platform\'s guide fails', async () => {
  await use('F5');
  const platforms = [
    ['mac_safari', {userAgent: SAFARI_MAC}],
    ['ios', {userAgent: 'Mozilla/5.0 (iPad; CPU OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1', hasTouch: true}],
    ['android', {userAgent: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36', hasTouch: true}],
    ['desktop', {userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0'}],
    ['wechat', {userAgent: 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126 Mobile MicroMessenger/8.0', hasTouch: true}],
  ];
  const texts = {};
  for (const [expected, options] of platforms) {
    const ctx = await context(options);
    try {
      const page = await appPage(ctx, NO_NATIVE);
      await login(ctx, 'a');
      await page.goto(START + '#install');
      await page.locator('#installPanel[open]').waitFor();
      const {platform, text} = await installGuide(page);
      assert.equal(platform, expected, 'platform worked out from the page');
      assert.equal(guideProblem(text, platform), '', 'its own guide');
      assert.ok(await page.locator('#installNow').isHidden(), 'no install button without an offer');
      texts[platform] = text;
      guard(ctx);
    } finally { await ctx.close(); }
  }
  // Every real guide is refused for every other platform: a wrong guide cannot pass.
  for (const [shown, text] of Object.entries(texts))
    for (const platform of Object.keys(texts))
      if (platform !== shown) assert.notEqual(guideProblem(text, platform), '', `${shown} guide accepted for ${platform}`);
  // The product giving Mac Safari the desktop guide must fail the same check I3 uses.
  const ctx = await context({userAgent: SAFARI_MAC});
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await page.route('**/static/js/practice_install.js*', async route => {
      const original = await route.fetch();
      const body = (await original.text()).replace(/return '在 Safari 的“文件”菜单中选择“添加到程序坞”。[^']*';/, "return '查看地址栏的安装图标，或在浏览器菜单中找“安装应用”或“将网页安装为应用”。';");
      return route.fulfill({response: original, body});
    });
    await login(ctx, 'a');
    await page.goto(START + '#install');
    await page.locator('#installPanel[open]').waitFor();
    await assert.rejects(assertInstallGuide(page), /mac_safari/, 'a desktop guide on Mac Safari is caught');
    guard(ctx);
  } finally { await ctx.close(); }
  return {platforms: Object.keys(texts), wrong_guide_caught: true};
});

// I15-I19: the first task-list request of the installed app entry hangs (no error, no reply).
// The product gives up after a bounded wait on /practice/app/ only and offers a retry that runs
// in place; every other page keeps its original behaviour. 30 s is the observation window
// from the task book; the cases record the actual times.
const WINDOW_MS = 30000;
async function holdFirstTasks(page) {
  const state = {requests: 0, held: null};
  await page.route('**/api/practice/tasks', route => {
    if (++state.requests === 1) { state.held = route; return undefined; }
    return route.continue();
  });
  return state;
}
async function release(state, how = 'abort') {
  const held = state.held;
  state.held = null;
  if (!held) return 'none';
  try { await (how === 'abort' ? held.abort() : held.continue()); return 'delivered'; } catch { return 'refused: request already ended'; }
}
const shownTasks = page => page.locator('#content [data-task-id]').evaluateAll(nodes => nodes.map(n => n.dataset.taskId));
function writesOf(page) {
  const writes = [];
  page.on('request', r => { if (!['GET', 'HEAD'].includes(r.method())) writes.push(r.method() + ' ' + new URL(r.url()).pathname); });
  return writes;
}
const LATE_REPLY = {groups: {late: [{id: 999999, title: 'late reply', url: '/reading/test/late?passage=1', can_start: true, status: 'pending'}]}};
async function deliverLate(state) {
  const held = state.held;
  state.held = null;
  try { await held.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(LATE_REPLY)}); return 'delivered'; } catch { return 'refused: request already ended'; }
}
async function rewriteDesk(page, from, to) {
  // Counterexample only: serves desk.js with one guard removed, to show the case catches it.
  let applied = false;
  await page.route('**/static/js/desk.js*', async route => {
    const original = await route.fetch();
    const text = await original.text();
    const body = text.replace(from, to);
    applied = body !== text;
    return route.fulfill({response: original, body});
  });
  return () => applied;
}

test('I15', 'I', 'app entry: first task request hangs, back online with manifest 200: retry offered in the window, one retry recovers, two clicks one request, no reload', async () => {
  await use('F5');
  const ctx = await context();
  let state;
  try {
    const page = await appPage(ctx, NO_NATIVE);
    await login(ctx, 'a');
    const writes = writesOf(page);
    state = await holdFirstTasks(page);
    const started = Date.now();
    await page.goto(START);
    await page.evaluate(() => { window.sentinel = 15; });
    const starts = countStarts(page);
    await page.getByText(/仍在加载/).waitFor({timeout: 8000});
    const head = page.waitForResponse(r => r.request().method() === 'HEAD' && r.url().endsWith('manifest.webmanifest'));
    await page.evaluate(() => window.dispatchEvent(new Event('online')));
    assert.equal((await head).status(), 200, 'manifest reachable');
    const retry = page.locator('#content button', {hasText: '重试'});
    await retry.waitFor({timeout: Math.max(1000, WINDOW_MS - (Date.now() - started))});
    const offered = Date.now() - started;
    assert.ok(offered < WINDOW_MS, 'retry offered inside the window: ' + offered);
    assert.equal(state.requests, 1, 'no silent retry before the click');
    assert.match(await page.locator('#connectionNote').textContent(), /未能加载练习记录/);
    // Two clicks in one task: a single new attempt.
    await retry.evaluate(button => { button.click(); button.click(); });
    await desk(page, 'a');
    const recovered = Date.now() - started;
    const ids = await shownTasks(page);
    assert.ok(ids.length > 0, 'real tasks after one retry');
    await pause(500);
    assert.equal(state.requests, 2, 'two clicks, one retry request');
    // The hung first reply ends last: the retry's result stays.
    const late = await deliverLate(state);
    await pause(800);
    assert.deepEqual(await shownTasks(page), ids, 'late first reply does not replace the list');
    assert.equal(await page.locator('[data-task-id="999999"]').count(), 0);
    assert.equal(await page.evaluate(() => window.sentinel), 15, 'no reload');
    assert.deepEqual(starts, [], 'no navigation');
    assert.deepEqual(writes, [], 'read-only: no write request');
    await page.waitForFunction(() => !document.getElementById('connectionNote').hasAttribute('data-weak'));
    await page.locator('#content a[href="#tasks"]').first().click();
    await page.getByText('查看今日计划', {exact: true}).waitFor();
    guard(ctx);
    return {retry_offered_ms: offered, recovered_ms: recovered, task_requests: state.requests, late_first_reply: late};
  } finally { if (state) await release(state); await ctx.close(); }
});

test('I16', 'I', 'app entry: the hung first reply still arrives after the retry (request not cancelled): ignored; removing the guard is caught', async () => {
  await use('F5');
  // The browser here keeps the first request open (signal dropped), so its reply really reaches
  // the page after the retry has rendered. The attempt guard must ignore it.
  const keepOpen = () => {
    const real = window.fetch.bind(window);
    window.fetch = (url, init = {}) => { const {signal, ...rest} = init; return real(url, rest); };
  };
  const run = async mutate => {
    const ctx = await context();
    let state;
    try {
      const page = await appPage(ctx, keepOpen);
      const applied = mutate ? await rewriteDesk(page, 'PracticeAccount.stale || id!==attempt', 'PracticeAccount.stale') : () => false;
      await login(ctx, 'a');
      state = await holdFirstTasks(page);
      await page.goto(START);
      const retry = page.locator('#content button', {hasText: '重试'});
      await retry.waitFor({timeout: WINDOW_MS});
      await retry.click();
      await desk(page, 'a');
      const ids = await shownTasks(page);
      const late = await deliverLate(state);
      await pause(1000);
      const after = await shownTasks(page);
      guard(ctx);
      return {mutated: applied(), late, ids, after};
    } finally { if (state) await release(state); await ctx.close(); }
  };
  const guarded = await run(false);
  assert.equal(guarded.late, 'delivered', 'the late reply reached the page');
  assert.deepEqual(guarded.after, guarded.ids, 'late reply ignored');
  assert.ok(!guarded.after.includes('999999'));
  const broken = await run(true);
  assert.ok(broken.mutated, 'counterexample applied');
  assert.ok(broken.after.includes('999999'), 'without the attempt guard the late reply would replace the list');
  return {late_reply: guarded.late, guard_removed_caught: true};
});

test('I17', 'I', 'non-app pages unchanged: /practice (also in a standalone window) and /reading/tests keep waiting past the app limit, then render; /practice retry still reloads', async () => {
  await use('F5');
  const ctx = await context();
  const states = [];
  try {
    await login(ctx, 'a');
    const standalone = () => {
      const real = window.matchMedia.bind(window);
      window.matchMedia = query => /display-mode: standalone/.test(query) ? {matches: true, media: query, addEventListener() {}, removeEventListener() {}} : real(query);
    };
    const pages = [];
    for (const [url, init] of [['/practice', standalone], ['/reading/tests', null]]) {
      const page = await appPage(ctx, init);
      const state = await holdFirstTasks(page);
      await page.goto(url);
      await page.evaluate(() => { window.sentinel = 17; });
      states.push(state);
      pages.push([url, page, state]);
    }
    await pause(18000); // past the app entry's limit
    for (const [url, page, state] of pages) {
      assert.equal(await page.locator('body[data-app-window]').count(), 0, url + ' is not the app entry');
      assert.equal(await page.locator('#content[aria-busy=true]').count(), 1, url + ' still waiting');
      assert.equal(await page.locator('#content button').count(), 0, url + ' no early retry');
      assert.equal(state.requests, 1, url + ' one request');
    }
    for (const [url, page, state] of pages) {
      assert.equal(await release(state, 'continue'), 'delivered', url + ' original request still open');
      if (url === '/practice') await desk(page, 'a');
      else { await page.locator('body.sp-desk #content[aria-busy=false] [data-book]').first().waitFor(); assert.equal(await page.locator('main h1').first().textContent(), '题库'); }
      assert.equal(await page.evaluate(() => window.sentinel), 17, url + ' same page');
    }
    // The original retry on /practice is a reload.
    const page = await ctx.newPage();
    await page.route('**/api/practice/tasks', route => route.fulfill({status: 503, body: '{}'}));
    await page.goto('/practice');
    await page.locator('#content button', {hasText: '重试'}).waitFor();
    await page.unroute('**/api/practice/tasks');
    const starts = countStarts(page);
    await Promise.all([page.waitForEvent('framenavigated', {predicate: f => f === page.mainFrame()}), page.locator('#content button').click()]);
    await desk(page, 'a');
    assert.deepEqual(starts, ['/practice'], 'original retry reloads the page');
    guard(ctx);
    return {waited_ms: 18000, reload_retry: true};
  } finally { for (const state of states) await release(state); await ctx.close(); }
});

test('I18', 'I', 'app entry: account changes while the retry is shown: the retry leaves for the new account, never shows its tasks under the old name; removing the check is caught', async () => {
  await use('F6');
  const run = async mutate => {
    const ctx = await context();
    let state;
    try {
      const page = await appPage(ctx, NO_NATIVE);
      const applied = mutate ? await rewriteDesk(page, /if \(me && me\.owner_key!==owner\)[^;]*;/, '') : () => false;
      await login(ctx, 'a');
      state = await holdFirstTasks(page);
      const mixed = [];
      await page.exposeFunction('reportMixed', heading => mixed.push(heading));
      await page.goto(START);
      await page.evaluate(() => new MutationObserver(() => {
        if (document.querySelector('#content [data-task-id]')) window.reportMixed(document.querySelector('main h1')?.textContent || '');
      }).observe(document.getElementById('content'), {childList: true, subtree: true}));
      const retry = page.locator('#content button', {hasText: '重试'});
      await retry.waitFor({timeout: WINDOW_MS});
      await login(ctx, 'b'); // the browser now carries B's session; no storage event reaches this window
      if (mutate) {
        await retry.click();
        await page.locator('#content [data-task-id]').first().waitFor().catch(() => {});
        return {mutated: applied(), mixed};
      }
      await Promise.all([page.waitForEvent('framenavigated', {predicate: f => f === page.mainFrame()}), retry.click()]);
      await desk(page, 'b');
      await noDeskShown(page, 'a');
      guard(ctx);
      return {mutated: false, mixed};
    } finally { if (state) await release(state); await ctx.close(); }
  };
  const guarded = await run(false);
  assert.deepEqual(guarded.mixed, [], 'no task rendered under the old name');
  const broken = await run(true);
  assert.ok(broken.mutated, 'counterexample applied');
  assert.ok(broken.mixed.length > 0 && broken.mixed.every(h => h.includes(user('a').name)), 'without the check B\'s tasks would show under A');
  return {left_for: 'b', check_removed_caught: true};
});

test('I19', 'I', 'app entry: after a hung first load and one retry, drafts, the task list, the mock list and listening audio are the same as a normal load', async () => {
  await use('F5');
  const ctx = await context();
  let state;
  try {
    await login(ctx, 'a');
    const task = boot.tasks.a.reading_p1;
    const normal = await ctx.newPage();
    await normal.goto(START); await desk(normal, 'a');
    await openTask(normal, task.id);
    await normal.locator('[data-qid]').first().waitFor();
    const answered = await answerSome(normal, 2);
    await normal.locator('select[data-qid]').first().blur().catch(() => {});
    await pause(2500);
    const views = async page => {
      const out = {};
      for (const hash of ['', '#tasks', '#mock']) {
        await page.evaluate(h => { location.hash = h; }, hash);
        await page.waitForFunction(h => location.hash === h, hash);
        await pause(200);
        out[hash || 'home'] = (await page.locator('#content').innerText()).trim();
      }
      return out;
    };
    const stored = page => page.evaluate(() => Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]));
    await normal.goto(START); await desk(normal, 'a');
    const expected = await views(normal);
    const draftsBefore = await stored(normal);
    await normal.close();
    const page = await appPage(ctx, NO_NATIVE);
    state = await holdFirstTasks(page);
    await page.goto(START);
    const retry = page.locator('#content button', {hasText: '重试'});
    await retry.waitFor({timeout: WINDOW_MS});
    await retry.click();
    await desk(page, 'a');
    const row = await taskRow(page, task.id);
    assert.match(await row.innerText(), new RegExp('进行中\\s*' + answered + '\\s*/'), 'draft progress kept');
    assert.deepEqual(await views(page), expected, 'home, tasks and mock views equal a normal load');
    assert.deepEqual(await stored(page), draftsBefore, 'local drafts untouched');
    await page.evaluate(() => { location.hash = ''; });
    await desk(page, 'a');
    await openTask(page, boot.tasks.a.listening.id);
    const audio = page.locator('audio').first();
    await audio.waitFor({state: 'attached'});
    const played = await audio.evaluate(async a => {
      a.muted = true; await a.play();
      await new Promise(resolve => setTimeout(resolve, 1500));
      const t = a.currentTime; a.pause(); return t;
    });
    assert.ok(played > 0.5, 'audio advanced: ' + played);
    guard(ctx);
    return {draft_answers: answered, played_seconds: Math.round(played * 10) / 10};
  } finally { if (state) await release(state); await ctx.close(); }
});

// ---------------------------------------------------------------- L: sign-in, recovery and old links

async function restart(name = preset) { await call({cmd: 'preset', name}); preset = name; }
const db = async (q, args = {}) => (await call({cmd: 'db', q, args})).rows;
async function identity(page) {
  const r = await fetchIn(page, '/api/practice/identity');
  return JSON.parse(r.body || '{}');
}
async function focus(page) { await page.evaluate(() => window.dispatchEvent(new Event('focus'))); }
async function nextOf(page) { return new URL(page.url()).searchParams.get('next'); }
async function noDeskShown(page, key) {
  // The other student's name never appears in the document, even briefly hidden.
  const html = await page.content();
  assert.ok(!html.includes(user(key).name), 'no trace of ' + key + ' in the page');
}

test('L1a', 'L', 'installed first open: anonymous app entry -> sign-in -> app desk', async () => {
  await use('F5');
  const ctx = await context();
  try {
    const page = await ctx.newPage();
    const starts = countStarts(page);
    await page.goto(START);
    assert.equal(path(page), '/login');
    assert.equal(await nextOf(page), START, 'sign-in keeps the app target');
    assert.equal(new URL(page.url()).searchParams.get('entry'), 'qr');
    assert.equal(await page.locator('#qrLoginToggle').count(), 1, 'QR offered on the app sign-in');
    await loginForm(page, 'a');
    assert.equal(path(page), START);
    await desk(page, 'a');
    assert.equal(await page.locator('link[rel=manifest]').count(), 1);
    guard(ctx);
    return {navigations: starts.length};
  } finally { await ctx.close(); }
});
test('L1b', 'L', 'valid session: app entry opens the desk directly, identity matches', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    const response = await page.goto(START);
    assert.equal(response.status(), 200);
    assert.equal(path(page), START);
    assert.match(response.headers()['cache-control'] || '', /no-store/);
    await desk(page, 'a');
    const who = await identity(page);
    assert.equal(who.verified, true);
    assert.equal(who.owner_key, await page.evaluate(() => window.PracticeAccount.owner), 'page owner = session owner');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('L1c', 'L', 'session gone while the window is open: return -> sign-in with the app target -> back', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START);
    await desk(page, 'a');
    await ctx.clearCookies();
    await focus(page);
    await page.waitForURL(url => url.pathname === '/login', {timeout: 15000});
    assert.equal(await nextOf(page), START);
    await noDeskShown(page, 'a');
    await loginForm(page, 'a');
    assert.equal(path(page), START);
    await desk(page, 'a');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('L1d', 'L', 'sign out from the app: back to the app sign-in; Back does not show the desk', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START);
    await desk(page, 'a');
    await page.goto(START + '#settings');
    const out = page.locator('a[href="/practice/app/logout"]');
    await out.waitFor();
    await Promise.all([page.waitForURL(url => url.pathname === '/login'), out.click()]);
    assert.equal(await nextOf(page), START);
    assert.equal((await identity(page)).verified, false, 'session ended');
    await page.goBack().catch(() => {});
    await page.waitForLoadState('load');
    if (path(page) === START) await page.waitForURL(url => url.pathname === '/login', {timeout: 15000});
    await noDeskShown(page, 'a');
    const crafted = await ctx.request.get('/practice/app/logout?next=https://example.invalid/', {maxRedirects: 0});
    assert.ok(!String(crafted.headers().location || '').includes('example.invalid'), 'logout ignores a destination in the URL');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('L1e', 'L', 'ordinary web sign-out (/logout) from the original pages is unchanged', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'c');
    const page = await ctx.newPage();
    await page.goto('/practice');
    await classic(page);
    await page.goto('/logout');
    assert.equal(path(page), '/login');
    assert.equal(await nextOf(page), null, 'no app target for an ordinary account');
    guard(ctx);
  } finally { await ctx.close(); }
});

test('L2', 'L', 'one profile, two windows: sign-out in one drops the other to sign-in; B never sees A; profile C stays A', async () => {
  await use('F6');
  const shared = await context(), other = await context();
  try {
    await login(shared, 'a');
    await login(other, 'a');
    const one = await shared.newPage(), two = await shared.newPage(), separate = await other.newPage();
    for (const page of [one, two, separate]) { await page.goto(START); await desk(page, 'a'); }
    await two.goto(START + '#settings');
    await Promise.all([two.waitForURL(url => url.pathname === '/login'), two.locator('a[href="/practice/app/logout"]').click()]);
    // The first window learns of the sign-out from the storage event, without a click, and
    // drops A's desk for the app sign-in page.
    await one.waitForURL(url => url.pathname === '/login', {timeout: 15000});
    assert.equal(await nextOf(one), START);
    await noDeskShown(one, 'a');
    await loginForm(two, 'b');
    assert.equal(path(two), START);
    await desk(two, 'b');
    await pause(800);
    assert.equal(path(one), '/login', 'a sign-in page does not follow later sign-ins by itself');
    await noDeskShown(one, 'b');
    await one.goto(START);
    await desk(one, 'b');
    await noDeskShown(one, 'a');
    // An independent profile keeps its own session.
    await focus(separate);
    await pause(800);
    assert.equal(path(separate), START);
    await desk(separate, 'a');
    assert.equal((await identity(separate)).name, user('a').name);
    guard(shared); guard(other);
  } finally { await shared.close(); await other.close(); }
});
test('L2b', 'L', 'old window comes back after another account signed in: 409 -> re-entry as the new account', async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START);
    await desk(page, 'a');
    const ownerA = await page.evaluate(() => window.PracticeAccount.owner);
    // Another tab of this profile signs in as B without the storage event reaching this one
    // (as after sleep): only the session cookie changes.
    await ctx.clearCookies();
    await login(ctx, 'b');
    assert.equal((await fetchIn(page, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': ownerA}})).status, 409);
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await page.waitForFunction(name => document.querySelector('main h1')?.textContent.includes(name), user('b').name, {timeout: 15000});
    await desk(page, 'b');
    await noDeskShown(page, 'a');
    guard(ctx);
  } finally { await ctx.close(); }
});

test('L2c', 'L', 'old window playing listening audio: sign-out in another window pauses it and leaves; no trace of A, only B\'s own desk if it follows', async () => {
  await use('F6');
  const shared = await context();
  try {
    await login(shared, 'a');
    const one = await shared.newPage(), two = await shared.newPage();
    const paused = [];
    one.on('console', message => { if (message.text() === 'PWA1_AUDIO_PAUSED') paused.push(Date.now()); });
    await one.goto(START); await desk(one, 'a');
    await openTask(one, boot.tasks.a.listening.id);
    const paper = path(one);
    const audio = one.locator('audio').first();
    await audio.waitFor({state: 'attached'});
    await audio.evaluate(async a => {
      a.muted = true;
      a.addEventListener('pause', () => console.log('PWA1_AUDIO_PAUSED'));
      await a.play();
    });
    await pause(700);
    assert.equal(await audio.evaluate(a => a.paused), false, 'audio is playing before the sign-out');
    await two.goto(START + '#settings');
    await Promise.all([two.waitForURL(url => url.pathname === '/login'), two.locator('a[href="/practice/app/logout"]').click()]);
    try {
      await one.waitForURL(url => url.pathname !== paper, {timeout: 15000});
    } catch (error) {
      // Booleans only: never the owner key itself.
      const seen = await one.evaluate(() => ({
        audio_paused: document.querySelector('audio')?.paused,
        has_owner: !!window.PracticeAccount?.owner, mode: window.PracticeAccount ? !!document.querySelector('script[data-mode]')?.dataset.mode : null,
        stale: window.PracticeAccount?.stale, stored_equals_owner: localStorage.getItem('practice-owner-v2') === (window.PracticeAccount?.owner || ''),
        stored_empty: localStorage.getItem('practice-owner-v2') === '', visibility: document.visibilityState,
      })).catch(e => ({evaluate_failed: String(e).slice(0, 80)}));
      throw Error('old listening window did not leave after the sign-out: ' + JSON.stringify(seen));
    }
    assert.ok(paused.length >= 1, 'the old window paused its audio before leaving');
    // A paper leaves to the original entry (/practice), which sends a signed-out visitor on to
    // sign-in; either way nothing of A stays on screen.
    await one.waitForLoadState('load');
    await pause(500);
    const landed = path(one);
    assert.ok(['/practice', '/login'].includes(landed), 'old window lands on the original entry: ' + landed);
    await noDeskShown(one, 'a');
    await loginForm(two, 'b'); await desk(two, 'b');
    await pause(1500);
    await noDeskShown(one, 'a');
    // Sign-in is shared inside one browser profile (existing semantics, kept): if the old window
    // follows, it shows B's own desk and nothing of A.
    const followed = (await one.locator('body.sp-desk #content').count()) > 0;
    if (followed) await desk(one, 'b');
    guard(shared);
    return {audio_paused: true, landed, followed_next_sign_in: followed, finally_at: path(one)};
  } finally { await shared.close(); }
});

test('L3', 'L', 'manifest GET/HEAD: 200 own, 409 other owner, 401 signed out, 404 not eligible', async () => {
  await use('F5');
  const a = await context(), anon = await context(), c = await context(), t = await context();
  try {
    await login(a, 'a'); await login(c, 'c'); await login(t, 'teacher');
    const pa = await a.newPage(); await pa.goto(START); await desk(pa, 'a');
    const owner = await pa.evaluate(() => window.PracticeAccount.owner);
    const get = await fetchIn(pa, MANIFEST);
    assert.equal(get.status, 200);
    assert.match(get.type, /^application\/manifest\+json/);
    assert.match(get.cache, /private/); assert.match(get.cache, /no-store/);
    const body = JSON.parse(get.body);
    assert.deepEqual([body.id, body.start_url, body.scope, body.display], [START, START, START, 'standalone']);
    assert.equal((await fetchIn(pa, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': owner}})).status, 200);
    assert.equal((await fetchIn(pa, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': 'synthetic-other'}})).status, 409);
    const pn = await anon.newPage(); await pn.goto('/login');
    assert.equal((await fetchIn(pn, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': owner}})).status, 401);
    assert.equal((await fetchIn(pn, MANIFEST, {method: 'HEAD'})).status, 404);
    assert.equal((await fetchIn(pn, MANIFEST)).status, 404);
    for (const [ctx, label] of [[c, 'c'], [t, 'teacher']]) {
      const p = await ctx.newPage(); await p.goto('/login');
      assert.equal((await fetchIn(p, MANIFEST)).status, 404, label);
      assert.equal((await fetchIn(p, MANIFEST, {method: 'HEAD', headers: {'X-Practice-Owner': owner}})).status, 404, label);
    }
    guard(a); guard(anon); guard(c); guard(t);
  } finally { for (const x of [a, anon, c, t]) await x.close(); }
});
test('L3b', 'L', 'revoke the list / revoke install / classroom: open app window leaves to the original web', async () => {
  const ctx = await context();
  try {
    await use('F5');
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START); await desk(page, 'a');
    await use('F2'); // install switched off, desk stays
    await focus(page);
    await page.waitForURL(url => url.pathname === '/practice', {timeout: 15000});
    await desk(page, 'a');
    await noInstallSurface(page);
    await use('F5');
    await page.goto(START); await desk(page, 'a');
    await use('F6-no-list'); // list revoked: everything off
    await focus(page);
    await page.waitForURL(url => url.pathname === '/practice', {timeout: 15000});
    await classic(page);
    assert.equal((await fetchIn(page, MANIFEST)).status, 404);
    await use('F5');
    const room = await context();
    const rp = await room.newPage();
    await rp.goto('/classroom');
    await rp.locator('input[name=passcode]').fill(boot.classroom);
    await Promise.all([rp.waitForLoadState('load'), rp.locator('form button[type=submit], form button').first().click()]);
    await rp.goto(START);
    assert.equal(path(rp), '/practice', 'classroom never opens the app');
    assert.equal((await fetchIn(rp, MANIFEST)).status, 404);
    guard(room); await room.close();
    guard(ctx);
  } finally { await ctx.close(); }
});

// L4: the real QR chain. The phone side is a separate API client with a Bearer token from the
// simulated WeChat login; the code is read from the drawn QR, never from the server's database.
async function qrPage(ctx, next = START) {
  const page = await ctx.newPage();
  await page.goto('/login?next=' + encodeURIComponent(next) + '&entry=qr');
  return page;
}
const statusText = page => page.locator('#qrLoginStatus').textContent();
async function waitStatus(page, pattern, timeout = 12000) {
  await page.waitForFunction(source => new RegExp(source).test(document.getElementById('qrLoginStatus').textContent), pattern.source, {timeout});
}
test('L4a', 'L', 'QR: scan shows the same check code and a masked name, confirm signs in to the app', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    assert.match(qr.code, /^sp-qr-login:1:/, 'decoded a login code from the drawn QR');
    const scan = await p.scan(qr.code);
    assert.equal(scan.status, 200);
    assert.equal(scan.body.short_code, qr.short);
    assert.ok(scan.body.account && !scan.body.account.includes(user('a').name), 'phone shows a masked name');
    await waitStatus(page, /已扫码/);
    assert.equal((await p.confirm(qr.code)).status, 200);
    await page.waitForURL(url => url.pathname === START, {timeout: 15000});
    await desk(page, 'a');
    const states = await db('qr_states');
    assert.equal(states.at(-1).status, 'consumed');
    const again = await p.cancel(qr.code);
    assert.equal(again.body.state, 'used', 'cancel after sign-in reports used, changes nothing');
    assert.equal((await p.confirm(qr.code)).status, 410);
    guard(ctx);
  } finally { await p.close(); await ctx.close(); }
});
test('L4b', 'L', 'QR: phone cancels after scanning -> page says cancelled on the phone; confirm refused', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    await p.scan(qr.code);
    assert.equal((await p.cancel(qr.code)).body.state, 'cancelled');
    await waitStatus(page, /已在手机上取消/);
    assert.equal((await p.confirm(qr.code)).status, 410);
    assert.equal((await identity(page)).verified, false);
    guard(ctx);
  } finally { await p.close(); await ctx.close(); }
});
test('L4c', 'L', 'QR: cancel after confirm but before the browser finishes -> no sign-in', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    let hold = true;
    await page.route('**/api/practice/qr-login/status*', async route => { while (hold) await pause(100); await route.continue().catch(() => {}); });
    await p.scan(qr.code);
    assert.equal((await p.confirm(qr.code)).status, 200);
    assert.equal((await p.cancel(qr.code)).body.state, 'cancelled');
    hold = false;
    await waitStatus(page, /已在手机上取消/);
    assert.equal(path(page), '/login');
    assert.equal((await identity(page)).verified, false, 'cancelled approval cannot sign in');
    guard(ctx);
  } finally { await p.close(); await ctx.close(); }
});
test('L4d', 'L', 'QR: expiry -> page says expired, phone refused; refresh -> rescan works', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const page = await qrPage(ctx);
    const first = await openQr(page);
    await call({cmd: 'expire_qr'});
    await waitStatus(page, /已过期/);
    assert.equal((await p.scan(first.code)).status, 410);
    await page.locator('#qrLoginRefresh').click();
    await page.waitForFunction(old => document.getElementById('qrLoginShort').textContent.trim() !== old && /^[A-Z0-9]{4}$/.test(document.getElementById('qrLoginShort').textContent.trim()), first.short);
    const d = await page.locator('#qrLoginCode svg path').getAttribute('d');
    const second = (await call({cmd: 'decode', d})).text;
    assert.notEqual(second, first.code);
    assert.equal((await p.scan(second)).status, 200);
    assert.equal((await p.confirm(second)).status, 200);
    await page.waitForURL(url => url.pathname === START, {timeout: 15000});
    await desk(page, 'a');
    guard(ctx);
  } finally { await p.close(); await ctx.close(); }
});
test('L4e', 'L', 'QR: refresh voids the old code (neutral message on the phone); tab replaced', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const one = await qrPage(ctx);
    const first = await openQr(one);
    const two = await qrPage(ctx);
    const second = await openQr(two);
    await waitStatus(one, /其他标签页刷新/);
    const old = await p.scan(first.code);
    assert.equal(old.status, 410);
    assert.equal(old.body.error, 'cancelled');
    assert.doesNotMatch(old.body.message || '', /已取消/, 'a refreshed code is not reported as cancelled by the phone');
    assert.equal((await p.scan(second.code)).status, 200);
    guard(ctx);
  } finally { await p.close(); await ctx.close(); }
});
test('L4f', 'L', 'QR: second phone account cannot take or confirm a scanned code', async () => {
  await use('F6');
  const ctx = await context();
  const pa = await phone('a'), pb = await phone('b');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    assert.equal((await pa.scan(qr.code)).status, 200);
    const taken = await pb.scan(qr.code);
    assert.equal(taken.status, 409); assert.equal(taken.body.error, 'taken');
    assert.equal((await pb.confirm(qr.code)).status, 409);
    assert.equal((await pb.cancel(qr.code)).status, 409);
    assert.equal((await pa.confirm(qr.code)).status, 200);
    await page.waitForURL(url => url.pathname === START, {timeout: 15000});
    await desk(page, 'a');
    await noDeskShown(page, 'b');
    guard(ctx);
  } finally { await pa.close(); await pb.close(); await ctx.close(); }
});
test('L4g', 'L', 'QR: server restart ends open requests; page shows a neutral notice; phone refused', async () => {
  await use('F5');
  const ctx = await context();
  const p = await phone('a');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    await p.scan(qr.code);
    await restart('F5');
    await waitStatus(page, /已失效/, 20000);
    assert.doesNotMatch(await statusText(page), /手机上取消/);
    const after = await p.confirm(qr.code);
    assert.equal(after.status, 410);
    assert.equal((await identity(page)).verified, false);
    guard(ctx, {errors: false}); // the page may log a failed poll while the server restarts
  } finally { await p.close(); await ctx.close(); }
});
test('L4h', 'L', 'QR: back to password sign-in ends the request; account switch on the phone', async () => {
  await use('F6');
  const ctx = await context();
  const pa = await phone('a'), pb = await phone('b');
  try {
    const page = await qrPage(ctx);
    const qr = await openQr(page);
    await page.locator('#qrLoginBack').click();
    await page.locator('#username').waitFor();
    await pause(500);
    assert.equal((await pa.scan(qr.code)).status, 410, 'abandoned code refused');
    // The phone signs in as B: B scans a fresh code and the browser becomes B.
    await page.locator('#qrLoginToggle').click();
    await page.waitForFunction(() => /^[A-Z0-9]{4}$/.test(document.getElementById('qrLoginShort').textContent.trim()));
    const code = (await call({cmd: 'decode', d: await page.locator('#qrLoginCode svg path').getAttribute('d')})).text;
    assert.equal((await pb.scan(code)).status, 200);
    assert.equal((await pb.confirm(code)).status, 200);
    await page.waitForURL(url => url.pathname === START, {timeout: 15000});
    await desk(page, 'b');
    guard(ctx);
  } finally { await pa.close(); await pb.close(); await ctx.close(); }
});

// L5: an old assignment link opened before signing in returns to the same passage after sign-in.
async function answerSome(page, count = 3) {
  const controls = page.locator('select[data-qid], input[data-qid]:not([type=hidden]), [data-qid] input[type=text]');
  const n = Math.min(count, await controls.count());
  for (let i = 0; i < n; i += 1) {
    const control = controls.nth(i);
    if (await control.evaluate(el => el.tagName) === 'SELECT') {
      const values = await control.locator('option').evaluateAll(options => options.map(o => o.value).filter(Boolean));
      if (values.length) await control.selectOption(values[0]);
    } else await control.fill('synthetic');
  }
  return n;
}
async function submitPaper(page) {
  page.once('dialog', dialog => dialog.accept().catch(() => {}));
  await page.locator('#submitBtn').click();
  const confirm = page.locator('#spConfirm');
  try { await confirm.waitFor({timeout: 2000}); await confirm.click(); } catch { /* every question answered or no W5 dialog */ }
  // The status line may be visually hidden by the paper layout; its text is the receipt.
  await page.waitForFunction(() => /已同步/.test(document.getElementById('syncStatus')?.textContent || ''), null, {timeout: 15000});
}
async function passageIds(kind, test, number) {
  return (await call({cmd: 'paper_ids', kind, test, number})).ids;
}
async function shownIds(page) {
  // Reading controls carry data-qid; listening question rows carry data-question-id.
  return (await page.locator('[data-qid], [data-question-id]').evaluateAll(nodes =>
    [...new Set(nodes.map(n => n.dataset.qid || n.dataset.questionId))])).sort();
}
test('L5a', 'L', 'anonymous old Cambridge link -> 403 -> 账号登录 -> same passage; submit once; refresh reads back; teacher sees it', async () => {
  await use('F5');
  const ctx = await context(), teacher = await context();
  try {
    const task = boot.tasks.a.reading;
    const link = `/reading/test/${R}?task_id=${task.id}&token=${encodeURIComponent(task.reading_access_token)}&passage=2`;
    const page = await ctx.newPage();
    const denied = await page.goto(link);
    assert.equal(denied.status(), 403);
    const entry = page.getByRole('link', {name: '账号登录'});
    await Promise.all([page.waitForURL(url => url.pathname === '/login'), entry.click()]);
    assert.equal(await nextOf(page), link, 'sign-in carries the original link');
    await loginForm(page, 'a');
    const back = new URL(page.url());
    assert.equal(back.pathname + back.search, link, 'returned to the original link');
    await page.locator('[data-qid]').first().waitFor();
    const expected = await passageIds('reading', R, 2);
    assert.ok(expected.length > 0);
    assert.deepEqual(await shownIds(page), expected, 'exactly passage 2');
    await answerSome(page);
    await submitPaper(page);
    assert.equal((await db('attempts', {task: task.id})).length, 1);
    await page.reload();
    await page.locator('[data-qid]').first().waitFor({state: 'attached'});
    await page.waitForFunction(() => document.body.classList.contains('result-mode'), null, {timeout: 10000});
    await pause(1500);
    assert.equal((await db('attempts', {task: task.id})).length, 1, 'refresh does not submit again');
    assert.equal((await db('reading_submission', {task: task.id}))[0].attempt_count, 1);
    await login(teacher, 'teacher');
    const history = await teacher.request.get(`/api/staff/tasks/${task.id}/attempt-history`);
    assert.equal(history.status(), 200, 'the task teacher can read the attempt');
    guard(ctx); guard(teacher);
  } finally { await ctx.close(); await teacher.close(); }
});
test('L5b', 'L', "another student cannot open, read back or submit A's old link", async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'b');
    const task = boot.tasks.a.reading;
    const query = `task_id=${task.id}&token=${encodeURIComponent(task.reading_access_token)}&passage=2`;
    const before = await db('counts');
    const page = await ctx.newPage();
    const r = await page.goto(`/reading/test/${R}?${query}`);
    assert.ok([403, 404].includes(r.status()), 'page refused: ' + r.status());
    await noDeskShown(page, 'a');
    const read = await ctx.request.get(`/api/reading/test/${R}/submission?${query}`);
    assert.ok(read.status() >= 400, 'read-back refused: ' + read.status());
    const write = await ctx.request.post(`/api/reading/test/${R}/submit`, {data: {answers: {}, task_id: task.id, token: task.reading_access_token, passage_number: 2}});
    assert.ok(write.status() >= 400, 'submit refused: ' + write.status());
    assert.deepEqual(await db('counts'), before, 'nothing written');
    guard(ctx);
  } finally { await ctx.close(); }
});
test('L5c', 'L', 'stale jijing link: signed in -> recovery page -> current task; anonymous -> sign-in -> recovery', async () => {
  await use('F5');
  const ctx = await context(), anon = await context();
  try {
    const task = boot.tasks.a.jijing;
    const part = boot.jijing_part;
    const stale = `/listening/jijing/${part}?task_id=${task.id}&token=synthetic-stale-token`;
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(stale);
    await page.getByRole('heading', {name: /这个作业链接已失效/}).waitFor();
    const current = page.locator('[data-current-task]');
    await Promise.all([page.waitForURL(url => url.searchParams.get('token') !== 'synthetic-stale-token'), current.click()]);
    const opened = new URL(page.url());
    assert.equal(opened.pathname, `/listening/jijing/${part}`);
    assert.equal(opened.searchParams.get('token'), task.listening_access_token, 'recovery opens the current link');
    const ap = await anon.newPage();
    const denied = await ap.goto(stale);
    assert.equal(denied.status(), 403);
    await Promise.all([ap.waitForURL(url => url.pathname === '/login'), ap.getByRole('link', {name: '账号登录'}).click()]);
    await loginForm(ap, 'a');
    await ap.getByRole('heading', {name: /这个作业链接已失效/}).waitFor();
    guard(ctx); guard(anon);
  } finally { await ctx.close(); await anon.close(); }
});

// L6: who may never get the app or QR sign-in, even when listed by id.
test('L6', 'L', 'unbound, disabled, no profile, deleted profile, off-list, teacher, admin, parent', async () => {
  await use('F5-roles');
  const observed = {};
  for (const key of ['unbound', 'disabled', 'noprofile', 'deleted', 'c', 'teacher', 'admin', 'parent']) {
    const ctx = await context();
    try {
      const page = await ctx.newPage();
      await page.goto('/login?next=' + encodeURIComponent(START) + '&entry=qr');
      await loginForm(page, key);
      const landed = path(page);
      await page.goto(START);
      const app = path(page) === START && (await page.locator('body.sp-desk').count()) > 0;
      const manifest = (await fetchIn(page, MANIFEST)).status;
      const p = await phone(key);
      const scan = p.token ? (await p.scan('sp-qr-login:1:' + 'A'.repeat(32))).status : null;
      const today = p.token ? await p.today() : null;
      await p.close();
      observed[key] = {landed, app, manifest, phone_token: p.token, scan, capability: today ? (today.body.practice_qr_login ?? null) : null};
      if (key === 'unbound') {
        assert.ok(app, 'a listed student without WeChat may still use the app by password');
        assert.equal(manifest, 200);
      } else {
        assert.equal(app, false, key + ' gets no app');
        assert.equal(manifest, 404, key + ' gets no manifest');
      }
      if (key === 'disabled') assert.equal(landed, '/login', 'disabled account cannot sign in');
      if (scan !== null) assert.ok([403, 404].includes(scan), key + ' phone cannot use QR sign-in: ' + scan);
      if (today && ['c', 'unbound'].includes(key)) assert.notEqual(today.body.practice_qr_login, true, key + ' capability not offered');
      // Desk and materials per role: A's assignment links open read-only for staff who may
      // review them (admin, the task's teacher) and for nobody else; nobody but A hands in.
      await page.goto('/practice');
      const deskShown = path(page) === '/practice' && (await page.locator('body.sp-desk').count()) > 0;
      assert.equal(deskShown, key === 'unbound', key + (key === 'unbound' ? ' (listed) gets the desk' : ' gets no desk'));
      const staff = ['teacher', 'admin'].includes(key);
      const material = {};
      for (const [kind, paper, task, scope] of [['reading', R, boot.tasks.a.reading, 'passage'], ['listening', L, boot.tasks.a.listening, 'section']]) {
        const token = task[kind + '_access_token'];
        const query = `task_id=${task.id}&token=${encodeURIComponent(token)}&${scope}=2`;
        const opened = (await ctx.request.get(`/${kind}/test/${paper}?${query}`, {maxRedirects: 0})).status();
        const before = await db('counts');
        const sent = (await ctx.request.post(`/api/${kind}/test/${paper}/submit`, {data: {answers: {}, task_id: task.id, token, [scope + '_number']: 2}, maxRedirects: 0})).status();
        assert.deepEqual(await db('counts'), before, key + ' wrote nothing to ' + kind);
        material[kind] = {opened, sent};
        assert.equal(opened, staff ? 200 : 403, `${key} ${kind} page`);
        assert.ok(sent >= 400, `${key} cannot hand in ${kind}: ${sent}`);
      }
      observed[key].desk = deskShown;
      observed[key].material = material;
      guard(ctx);
    } finally { await ctx.close(); }
  }
  return observed;
});

// ---------------------------------------------------------------- S: study flow through the app window

async function sameOriginLinks(page) {
  return page.locator('a[href]').evaluateAll((nodes, origin) => [...new Set(nodes.map(a => a.href))]
    .filter(href => href.startsWith(origin + '/') && !/\/logout(\?|$)/.test(href)), boot.origin);
}
async function checkLinks(ctx, hrefs) {
  const bad = [];
  for (const href of hrefs) {
    const r = await ctx.request.get(href, {maxRedirects: 0});
    if (!(r.status() < 400 || r.status() === 403 && /\/exam\//.test(href))) bad.push(new URL(href).pathname + ' ' + r.status());
  }
  assert.deepEqual(bad, [], 'every link on the desk opens');
  return hrefs.length;
}
async function taskRow(page, taskId) {
  // The desk home lists at most three tasks (draft first); every open task is one click away
  // under 查看全部 (#tasks). Cases must not depend on which tasks earlier cases finished.
  const row = page.locator(`#content [data-task-id="${taskId}"]`).first();
  try { await row.waitFor({timeout: 3000}); return row; } catch (_) { /* not on the home list */ }
  await page.locator('#content a[href="#tasks"]').first().click();
  await row.waitFor();
  return row;
}
async function openTask(page, taskId) {
  const row = await taskRow(page, taskId);
  const href = await row.getAttribute('href');
  assert.ok(href && href.startsWith('/'), 'task row has a same-origin link');
  await Promise.all([page.waitForURL(url => url.pathname !== START && url.pathname !== '/practice'), row.click()]);
}
function mmss(text) { const m = String(text).match(/(\d+):(\d{2})/); return m ? +m[1] * 60 + +m[2] : NaN; }

test('S1', 'S', 'desk: home, tasks, review, words, mock, settings, library; every link opens; only own tasks', async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START);
    await desk(page, 'a');
    const ids = await page.locator('#content [data-task-id]').evaluateAll(n => n.map(x => +x.dataset.taskId));
    const mine = Object.values(boot.tasks.a).map(t => t.id), theirs = Object.values(boot.tasks.b).map(t => t.id);
    assert.ok(ids.some(id => mine.includes(id)), 'own tasks listed');
    assert.ok(!ids.some(id => theirs.includes(id)), 'no task of B');
    let links = await checkLinks(ctx, await sameOriginLinks(page));
    // Every view through the page's own controls (nav, 查看全部, footer), and 返回首页 back.
    const views = [
      ['tasks', page.locator('#content a[href="#tasks"]').first(), '全部任务', 'home'],
      ['review', page.locator('aside a[data-route=review]'), '练习复盘', 'review'],
      ['words', page.locator('aside a[data-route=words]'), '词汇', 'words'],
      ['mock', page.locator('aside a[data-route=mock]'), '模考', 'mock'],
      ['settings', page.locator('aside footer a[aria-label="设置"]'), '设置', null],
    ];
    for (const [route, control, title, current] of views) {
      await control.click();
      await page.locator('#content h2').filter({hasText: title}).waitFor();
      assert.equal(new URL(page.url()).hash, '#' + route, route + ' opened by its control');
      assert.equal(path(page), START, route + ' stays in the app desk');
      if (current) assert.equal(await page.locator(`aside a[data-route=${current}].on`).count(), 1, route + ' marks ' + current);
      assert.ok((await page.locator('#content').innerText()).trim().length > 0, route + ' renders');
      links += await checkLinks(ctx, await sameOriginLinks(page));
      await page.locator('#content h2 a', {hasText: '返回首页'}).click();
      await page.locator('#practiceAssignedTasks').waitFor();
      assert.equal(path(page) + new URL(page.url()).hash, START, 'back to the app home');
    }
    await page.locator('[data-route=library]').click();
    await page.waitForURL(url => url.pathname === '/reading/tests');
    await page.locator('body.sp-desk[data-subject=reading] .sp-unit').first().waitFor();
    links += await checkLinks(ctx, await sameOriginLinks(page));
    await page.locator('a[data-kind=listening]').click();
    await page.waitForURL(url => url.pathname === '/listening/tests');
    await page.locator('body.sp-desk[data-subject=listening] .sp-unit').first().waitFor();
    guard(ctx);
    return {links_checked: links};
  } finally { await ctx.close(); }
});

async function freePractice(page, number, {from, test = 2}) {
  // Test 1 of Cambridge 10 holds this student's assignments, which the library opens first.
  await page.locator(`[data-test="${test}"]`).click();
  const row = page.locator('.sp-unit').nth(number - 1);
  await row.locator('a.sp-btn').click();
  await page.waitForURL(url => /^\/reading\/test\//.test(url.pathname));
  const url = new URL(page.url());
  const material = decodeURIComponent(url.pathname.split('/').pop());
  assert.match(material, new RegExp('_test' + test + '_reading$'));
  assert.equal(url.searchParams.get('passage'), String(number));
  assert.equal(url.searchParams.get('task_id'), null, 'free practice carries no assignment');
  assert.ok((url.searchParams.get('practice_return') || '').startsWith(from), 'return target is the library');
  await page.locator('[data-qid]').first().waitFor();
  assert.deepEqual(await shownIds(page), await passageIds('reading', material, number));
  await answerSome(page, 2);
  await submitPaper(page);
  // Back by the paper's own button: the same library, the same test tab, with the new score,
  // without clicking the tab again. Landing on the desk home or another tab fails.
  await Promise.all([page.waitForURL(url => !/^\/reading\/test\//.test(url.pathname)), page.locator('[data-practice-back]').first().click()]);
  await libraryReturn(page, from, test, number);
  return material;
}
async function libraryReturn(page, from, test, number) {
  const back = new URL(page.url());
  assert.equal(back.pathname, from, 'back to the library, not ' + back.pathname);
  assert.equal(back.searchParams.get('test'), String(test), 'back on the same test tab');
  await page.locator('.sp-unit').first().waitFor({timeout: 5000});
  assert.equal(await page.locator(`[data-test="${test}"].on`).count(), 1, 'the tab is selected on return');
  await page.locator('.sp-unit').nth(number - 1).filter({hasText: /答对/}).waitFor({timeout: 5000});
}
test('S2', 'S', 'library -> passage -> answer -> submit -> review -> back, from the app and from the ordinary desk', async () => {
  await use('F6');
  const a = await context(), b = await context();
  try {
    await login(a, 'a'); await login(b, 'b');
    const pa = await a.newPage();
    await pa.goto(START); await desk(pa, 'a');
    await pa.locator('[data-route=library]').click();
    await pa.waitForURL(url => url.pathname === '/reading/tests');
    await pa.locator('.sp-unit').first().waitFor();
    const assignedBefore = (await db('attempts', {task: boot.tasks.a.reading_p1.id})).length;
    const material = await freePractice(pa, 1, {from: '/reading/tests'});
    assert.equal((await db('attempts', {task: boot.tasks.a.reading_p1.id})).length, assignedBefore, 'free practice never counts for an assignment');
    assert.equal((await db('task', {task: boot.tasks.a.reading_p1.id}))[0].status, 'pending', 'assignments stay open');
    const selfRows = await db('self_attempts', {name: user('a').name, material});
    assert.ok(selfRows.some(r => r.scope_number === 1), 'recorded as self practice');
    const pb = await b.newPage();
    await pb.goto('/practice'); await desk(pb, 'b');
    await pb.locator('[data-route=library]').click();
    await pb.waitForURL(url => url.pathname === '/reading/tests');
    await pb.locator('.sp-unit').first().waitFor();
    await freePractice(pb, 3, {from: '/reading/tests'});
    guard(a); guard(b);
  } finally { await a.close(); await b.close(); }
});

test('S3', 'S', 'assignment: draft restored after reload, desk shows progress, submit completes, free practice separate, explicit redo', async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'b');
    const task = boot.tasks.b.reading;
    const page = await ctx.newPage();
    await page.goto(START); await desk(page, 'b');
    await openTask(page, task.id);
    assert.equal(new URL(page.url()).searchParams.get('task_id'), String(task.id));
    await page.locator('[data-qid]').first().waitFor();
    assert.deepEqual(await shownIds(page), await passageIds('reading', R, 2));
    const answered = await answerSome(page, 3);
    await page.locator('select[data-qid]').first().blur().catch(() => {});
    await pause(2500);
    const values = await page.locator('select[data-qid]').evaluateAll(n => n.slice(0, 3).map(x => x.value));
    await page.reload();
    await page.locator('[data-qid]').first().waitFor();
    await page.waitForFunction(v => [...document.querySelectorAll('select[data-qid]')].slice(0, v.length).every((x, i) => x.value === v[i]), values, {timeout: 8000});
    await page.goto(START); await desk(page, 'b');
    const row = await taskRow(page, task.id);
    assert.match(await row.innerText(), new RegExp('进行中\\s*' + answered + '\\s*/'), 'desk shows the draft progress');
    await openTask(page, task.id);
    await page.locator('[data-qid]').first().waitFor();
    await submitPaper(page);
    assert.equal((await db('attempts', {task: task.id})).length, 1);
    assert.equal((await db('task', {task: task.id}))[0].status, 'done');
    // Free practice of the same passage afterwards is a separate record.
    await page.goto(`/reading/test/${R}?passage=2`);
    await page.locator('[data-qid]').first().waitFor({state: 'attached'});
    if (await page.locator('body.result-mode').count()) {
      page.once('dialog', d => d.accept().catch(() => {}));
      await page.locator('#resetBtn').click();
    }
    await page.locator('select[data-qid]').first().waitFor();
    await answerSome(page, 1);
    await submitPaper(page);
    assert.equal((await db('attempts', {task: task.id})).length, 1, 'assignment attempts unchanged by free practice');
    // Explicit redo of the assignment: a second numbered attempt on the same task. A finished
    // task leaves the home list and stays under 全部任务.
    await page.goto(START + '#tasks'); await desk(page, 'b');
    await openTask(page, task.id);
    await page.waitForFunction(() => document.body.classList.contains('result-mode'), null, {timeout: 10000});
    page.once('dialog', d => d.accept().catch(() => {}));
    await page.locator('#resetBtn').click();
    await page.locator('select[data-qid]').first().waitFor();
    await answerSome(page, 2);
    await submitPaper(page);
    const attempts = await db('attempts', {task: task.id});
    assert.deepEqual(attempts.map(x => x.attempt_number), [1, 2], 'redo is attempt 2');
    guard(ctx);
    return {attempts: attempts.length};
  } finally { await ctx.close(); }
});

test('S4', 'S', 'two windows on one assignment: the second submit does not overwrite; one attempt', async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const task = boot.tasks.a.reading_p3;
    const link = `/reading/test/${R}?task_id=${task.id}&token=${encodeURIComponent(task.reading_access_token)}&passage=3`;
    const one = await ctx.newPage(), two = await ctx.newPage();
    for (const page of [one, two]) { await page.goto(link); await page.locator('[data-qid]').first().waitFor(); }
    await answerSome(one, 2);
    await submitPaper(one);
    const alerts = [];
    two.on('dialog', d => { alerts.push(d.message()); d.accept().catch(() => {}); });
    await answerSome(two, 3).catch(() => 0);
    await two.locator('#submitBtn').click().catch(() => {});
    const confirm = two.locator('#spConfirm');
    try { await confirm.waitFor({timeout: 2000}); await confirm.click(); } catch { /* none */ }
    await pause(3000);
    const attempts = await db('attempts', {task: task.id});
    assert.equal(attempts.length, 1, 'the stale window added no attempt');
    const panelText = (await two.locator('#paperDelivery').count()) ? (await two.locator('#paperDelivery').innerText()).slice(0, 40) : '';
    const resultMode = await two.evaluate(() => document.body.classList.contains('result-mode'));
    // The second window must tell the student (cross-page panel, alert) or show the receipt.
    assert.ok(panelText || alerts.length || resultMode, 'the second window does not silently accept the submit');
    guard(ctx, {errors: false});
    return {alerts: alerts.map(text => text.slice(0, 60)), panel: panelText, result_mode: resultMode};
  } finally { await ctx.close(); }
});

test('S5', 'S', 'submit lost on the way: the page checks the receipt by round; never reached: one-click resend; no duplicates', async () => {
  await use('F6');
  const observed = {};
  for (const [key, name, mode] of [['a', 'reading_p1', 'response_lost'], ['b', 'reading_p1', 'request_lost']]) {
    const ctx = await context();
    try {
      await login(ctx, key);
      const task = boot.tasks[key][name];
      const page = await ctx.newPage();
      await page.goto(START); await desk(page, key);
      await openTask(page, task.id);
      await page.locator('[data-qid]').first().waitFor();
      await answerSome(page, 2);
      let posts = 0;
      await page.route('**/api/reading/test/*/submit', async route => {
        posts += 1;
        if (posts > 1) return route.continue();
        if (mode === 'response_lost') await route.fetch().catch(() => {});
        return route.abort('connectionreset');
      });
      page.on('dialog', d => d.accept().catch(() => {}));
      await page.locator('#submitBtn').click();
      try { await page.locator('#spConfirm').waitFor({timeout: 2000}); await page.locator('#spConfirm').click(); } catch { /* none */ }
      if (mode === 'request_lost') {
        await page.locator('#paperDelivery').filter({hasText: '暂未查到本轮交卷'}).waitFor({timeout: 20000});
        assert.equal((await db('attempts', {task: task.id})).length, 0, 'nothing recorded yet');
        await page.locator('#paperDelivery button', {hasText: '重试本次交卷'}).click();
      }
      await page.waitForFunction(() => document.body.classList.contains('result-mode'), null, {timeout: 20000});
      assert.equal((await db('attempts', {task: task.id})).length, 1, mode + ': exactly one attempt');
      assert.equal((await db('reading_submission', {task: task.id}))[0].attempt_count, 1);
      await page.reload();
      await page.waitForFunction(() => document.body.classList.contains('result-mode'), null, {timeout: 10000});
      assert.equal((await db('attempts', {task: task.id})).length, 1, mode + ': reload adds nothing');
      observed[mode] = {posts};
      guard(ctx, {errors: false});
    } finally { await ctx.close(); }
  }
  return observed;
});
test('S6', 'S', 'listening assignment: synthetic audio plays; section 2 only; desk link from the app', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const task = boot.tasks.a.listening;
    const page = await ctx.newPage();
    await page.goto(START); await desk(page, 'a');
    await openTask(page, task.id);
    assert.equal(new URL(page.url()).searchParams.get('task_id'), String(task.id));
    const audio = page.locator('audio').first();
    await audio.waitFor({state: 'attached'});
    const src = await audio.evaluate(a => a.currentSrc || a.src || a.querySelector('source')?.src || '');
    assert.match(src, /ielts10_test1_s2\.mp3/, 'section 2 audio');
    const played = await audio.evaluate(async a => {
      a.muted = true;
      await a.play();
      await new Promise(resolve => setTimeout(resolve, 1500));
      const t = a.currentTime; a.pause(); return t;
    });
    assert.ok(played > 0.5, 'audio advanced: ' + played);
    const shown = await shownIds(page);
    const expected = await passageIds('listening', L, 2);
    assert.ok(shown.length > 0 && shown.every(id => expected.includes(id)), 'only section 2 questions: shown ' + shown.join(',') + ' expected ' + expected.join(','));
    // Back: the paper's own back button returns to the app desk (the audio ends with the page).
    await Promise.all([page.waitForURL(url => url.pathname === START), page.locator('[data-practice-back]').first().click()]);
    await desk(page, 'a');
    await taskRow(page, task.id);
    guard(ctx);
    return {played_seconds: Math.round(played * 10) / 10, back_to: path(page)};
  } finally { await ctx.close(); }
});

test('S7', 'S', 'vocabulary task: owner opens it from the desk, learns a word, reload resumes; closed to others', async () => {
  await use('F6');
  const a = await context(), b = await context();
  try {
    await login(a, 'a'); await login(b, 'b');
    const task = boot.tasks.a.vocabulary;
    const page = await a.newPage();
    await page.goto(START); await desk(page, 'a');
    // Reached by clicking only: on the home list, else under 查看全部. A missing entry fails.
    const row = await taskRow(page, task.id);
    const href = await row.getAttribute('href');
    await Promise.all([page.waitForURL(url => url.pathname.startsWith('/practice/vocabulary')), row.click()]);
    assert.ok(path(page).startsWith('/practice/vocabulary/tasks/' + task.id));
    await noDeskShown(page, 'b');
    // Learn: start, mark the first word seen; reload resumes at the first unseen word.
    const primary = page.locator('#pv-bar [data-action="primary"]');
    const label = async () => ((await page.locator('#pv-bar .pv-primary-label').textContent()) || '').trim();
    await primary.waitFor();
    // Opening the page starts the flow on the server (sync): a new task shows the first word,
    // or 开始学习 first on builds that ask for it.
    const startLabel = await label();
    if (startLabel === '开始学习') await primary.click();
    else assert.equal(startLabel, '看过 · 下一词', 'a new synthetic task opens on its first word');
    const at = async n => page.waitForFunction(n => new RegExp('^' + n + ' / \\d+$').test(
      (document.querySelector('#pv-stage .pv-entry .pv-tag')?.textContent || '').trim()), n, {timeout: 15000});
    await at(1);
    const total = Number(((await page.locator('#pv-stage .pv-entry .pv-tag').textContent()) || '').split('/')[1]);
    assert.ok(total >= 2, 'the synthetic book has at least two words: ' + total);
    const first = ((await page.locator('#pv-stage .pv-headword').textContent()) || '').trim();
    assert.equal(await label(), '看过 · 下一词');
    await primary.click();
    await at(2);
    const second = ((await page.locator('#pv-stage .pv-headword').textContent()) || '').trim();
    assert.ok(first && second && first !== second, 'moved to the next word');
    await page.waitForFunction(() => /已保存|✓/.test(document.getElementById('pv-save')?.textContent || ''), null, {timeout: 15000}).catch(() => {});
    await page.reload();
    await at(2);
    assert.equal(((await page.locator('#pv-stage .pv-headword').textContent()) || '').trim(), second, 'reload resumes at the first unseen word');
    const state = await fetchIn(page, `/api/practice/vocabulary/tasks/${task.id}/state`);
    assert.equal(state.status, 200);
    const other = await b.request.get(`/practice/vocabulary/tasks/${task.id}`, {maxRedirects: 0});
    assert.ok(other.status() >= 300, 'B cannot open A\'s vocabulary task: ' + other.status());
    const otherState = await b.request.get(`/api/practice/vocabulary/tasks/${task.id}/state`, {maxRedirects: 0});
    assert.ok(otherState.status() >= 300, 'B cannot read A\'s vocabulary progress: ' + otherState.status());
    guard(a); guard(b);
    return {desk_link: !!href, words: total, resumed_at: 2, first_label: startLabel};
  } finally { await a.close(); await b.close(); }
});

// The mock's own pages enable a section link by script but leave aria-disabled="true" on it
// (original markup, unchanged), which Playwright reads as disabled. The case checks what the
// page itself uses (data-disabled, pointer-events) and then clicks the link with the mouse.
// PWA-1.2: a student who comes back to the overview by the exit gets the page's saved scroll
// position back two animation frames after its script runs (practice_shell.js
// installListContext). Clicking before that let the restore move the link between Playwright's
// scroll and its click ("Element is outside of the viewport", or a click that never navigated:
// 3 of 28 S8 runs on the handoff commit). Wait for the page to finish loading and for frames
// after it, as a person would see it settle. A sync, not a changed assertion.
async function settled(page) {
  await page.waitForLoadState('load');
  await page.evaluate(() => new Promise(done => {
    const timer = setTimeout(done, 2000);
    requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(() => { clearTimeout(timer); done(); })));
  }));
}
async function startSection(page, selector, section) {
  await page.waitForFunction(s => { const a = document.querySelector(s); return a && !a.hasAttribute('data-disabled') && getComputedStyle(a).pointerEvents !== 'none'; }, selector);
  await settled(page);
  await Promise.all([page.waitForURL(url => url.pathname.endsWith('/' + section), {waitUntil: 'commit'}), page.locator(selector).click({force: true})]);
  await page.locator('#examCountdown').waitFor();
}
async function handIn(page, label) {
  // Through the parts with the page's own button, then its final hand-in (one confirm).
  const finish = page.locator('#examFinishBtn');
  for (let i = 0; i < 5 && !/提交并结束/.test(await finish.textContent()); i += 1) { await finish.click(); await pause(300); }
  assert.match(await finish.textContent(), new RegExp('提交并结束 ' + label));
  await Promise.all([page.waitForURL(url => !url.pathname.endsWith('/' + label.toLowerCase())), finish.click()]);
}
const answerOf = (key, n) => String(key.find(k => k.number === n).answer).split('/')[0].trim();
const allBut = (key, right) => key.map(k => k.number).filter(n => !right.includes(n)).sort((a, b) => a - b);
async function awayFor(page, ms) {
  const set = hidden => page.evaluate(h => {
    Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => (h ? 'hidden' : 'visible')});
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => h});
    if (h) window.dispatchEvent(new Event('blur'));
    document.dispatchEvent(new Event('visibilitychange'));
    if (!h) window.dispatchEvent(new Event('focus'));
  }, hidden);
  await set(true);
  await pause(ms);
  await set(false);
}
async function clockSeconds(page) {
  await page.waitForFunction(() => /\d+:\d{2}/.test(document.getElementById('examCountdown')?.textContent || ''), null, {timeout: 15000});
  return mmss(await page.locator('#examCountdown').textContent());
}
test('S8', 'S', 'IELTS mock through its pages: proctor notice, listening answered and handed in, reading answered, leave and return, timer, hand-in, known scores, proctor record; QR refused; no install UI', async () => {
  await use('F5');
  const admin = await context(), ctx = await context();
  const dialogs = [];
  try {
    // Proctor monitoring on for the synthetic exam, through the admin page's own endpoint.
    await login(admin, 'admin');
    const policy = await admin.request.post(`/admin/mock-exams/${boot.exam.id}/integrity/policy`, {data: {mode: 'monitor'}});
    assert.equal(policy.status(), 200);
    assert.equal((await policy.json()).policy.mode, 'monitor');
    const page = await ctx.newPage();
    page.on('dialog', d => { dialogs.push(d.type() + ':' + d.message().slice(0, 40)); d.accept().catch(() => {}); });
    await page.goto(`/exam/${boot.exam.id}`);
    await noInstallSurface(page);
    await page.locator('#examName').fill(user('a').name);
    await page.locator('#btnLogin').click();
    await page.locator('#examPin').fill(boot.exam.pincode);
    await Promise.all([page.waitForURL(url => /\/session\//.test(url.pathname), {timeout: 15000}), page.locator('#btnLogin').click()]);
    await noInstallSurface(page);
    const session = new URL(page.url()).pathname;
    await page.reload();
    assert.equal(new URL(page.url()).pathname, session, 'same session after reload');
    const before = (await db('mock_sessions', {exam: boot.exam.id})).length;
    assert.ok(before >= 1);
    const base = `/api/exam/${boot.exam.id}${session.replace(/^\/exam\/\d+/, '')}`;
    // Proctor notice, pre-test, listening instructions, then the listening section.
    await page.getByText('我已阅读并承诺遵守', {exact: true}).click();
    await page.locator('#btnConfirmPretest').click();
    await page.locator('#cardListening details.exam-collapse > summary').click();
    await page.locator('#btnConfirmListening').click();
    await startSection(page, '#btnStartListening', 'listening');
    await noInstallSurface(page);
    const lkey = (await call({cmd: 'paper_key', kind: 'listening', test: L})).key;
    await page.locator('#simulationAudioStart').click();
    await page.waitForFunction(() => window.__simulationAudioComplete === true, null, {timeout: 90000});
    await page.locator('button', {hasText: 'Section 1 · '}).click();
    await page.locator('input[data-q="1"]').fill(answerOf(lkey, 1));
    await page.locator('input[data-q="2"]').fill('synthetic');
    await page.locator('button', {hasText: 'Section 2 · '}).click();
    for (const value of answerOf(lkey, 11).split(',')) await page.locator(`[data-q="11,12"] input[value="${value}"]`).check();
    await page.locator('button', {hasText: 'Section 3 · '}).click();
    await page.locator(`[data-q="21"] input[value="${answerOf(lkey, 21)}"]`).check();
    await handIn(page, 'Listening');
    const lright = [1, 11, 12, 21];
    await page.locator('#listeningSummary').waitFor();
    assert.match(await page.locator('#listeningSummary').textContent(), new RegExp(`^已完成：${lright.length}/40(，|$)`));
    let score = (await db('mock_scores', {exam: boot.exam.id})).at(-1);
    assert.equal(score.listening_correct, lright.length, 'known listening score');
    assert.equal(score.listening_total, 40);
    assert.deepEqual(JSON.parse(score.listening_wrong_numbers_json), allBut(lkey, lright), 'listening wrong numbers in order');
    assert.equal(score.listening_auto_submitted, 0);
    // A browser in an exam cannot be signed in by QR (F5 offers the QR entry).
    const qr = await ctx.newPage();
    await qr.goto('/login?next=' + encodeURIComponent(START) + '&entry=qr');
    assert.equal(await qr.locator('#qrLoginToggle').count(), 1, 'QR entry offered in F5');
    await qr.locator('#qrLoginToggle').click();
    await waitStatus(qr, /模考/);
    await qr.close();
    // Reading: answer, leave the window, leave the section and come back, hand in.
    await page.bringToFront();
    await startSection(page, '#btnStartReading', 'reading');
    await noInstallSurface(page);
    const rkey = (await call({cmd: 'paper_key', kind: 'reading', test: R})).key;
    const field = n => page.locator(`input[data-qid="${rkey.find(k => k.number === n).id}"]`);
    const typed = {6: answerOf(rkey, 6), 7: answerOf(rkey, 7), 9: 'synthetic'};
    for (const [n, value] of Object.entries(typed)) await field(+n).fill(value);
    await field(9).blur();
    const first = await clockSeconds(page);
    await pause(2500);
    const second = await clockSeconds(page);
    // Away from the window for 3 s. Headless engines do not change visibility when another tab
    // comes forward, so the case plays the browser's part (visibility state, event, blur/focus);
    // the page's own proctor script and the server's rules do the rest. A real window switch is
    // listed in DEVICE_CHECK.md.
    await awayFor(page, 3000);
    await pause(1500);
    // PWA-1.2: a real reload in the middle of the reading section. Same session and page, each
    // answer back in its field, the countdown still running from where it was (never reset), and
    // no new session. The original exit-and-return below then runs unchanged.
    const beforeReload = {path: new URL(page.url()).pathname, seconds: await clockSeconds(page)};
    assert.ok(beforeReload.path.startsWith(session + '/') && beforeReload.path.endsWith('/reading'), 'in the reading section of this session');
    await page.reload();
    await field(9).waitFor();
    assert.equal(new URL(page.url()).pathname, beforeReload.path, 'same session and section after reload');
    for (const [n, value] of Object.entries(typed)) assert.equal(await field(+n).inputValue(), value, 'answer ' + n + ' kept after reload');
    const reloaded = await clockSeconds(page);
    assert.ok(reloaded > 0 && reloaded <= beforeReload.seconds, `countdown resumes after reload, not reset (${beforeReload.seconds} -> ${reloaded})`);
    assert.equal((await db('mock_sessions', {exam: boot.exam.id})).length, before, 'no new session from the reload');
    // Leave the section by the page's own exit (Back is caught by the exam page on purpose).
    await page.locator('[data-practice-exam-exit]').click();
    await page.locator('#practiceExitDialog[open]').waitFor();
    await Promise.all([page.waitForURL(url => url.pathname === session, {waitUntil: 'commit'}), page.locator('[data-practice-exit-confirm]').click()]);
    await startSection(page, '#btnStartReading', 'reading');
    for (const [n, value] of Object.entries(typed)) assert.equal(await field(+n).inputValue(), value, 'answer ' + n + ' kept after leaving');
    const third = await clockSeconds(page);
    const timer = {first, second, before_reload: beforeReload.seconds, after_reload: reloaded, third};
    assert.ok(first > second, 'countdown runs');
    assert.ok(third <= second && third > 0, 'countdown resumes, not reset');
    assert.equal((await db('mock_sessions', {exam: boot.exam.id})).length, before, 'no new session from leaving');
    const during = JSON.parse((await fetchIn(page, base + '/integrity/state?section=reading')).body || '{}');
    assert.equal(during.ok, true, 'integrity state answers');
    assert.notEqual(during.is_locked, true, 'monitoring never locks the exam');
    await handIn(page, 'Reading');
    const rright = [6, 7];
    score = (await db('mock_scores', {exam: boot.exam.id})).at(-1);
    assert.equal(score.status, 'submitted');
    assert.equal(score.reading_correct, rright.length, 'known reading score');
    assert.equal(score.reading_total, 40);
    assert.deepEqual(JSON.parse(score.reading_wrong_numbers_json), allBut(rkey, rright), 'reading wrong numbers in order');
    assert.equal(score.reading_auto_submitted, 0);
    assert.equal((await db('mock_sessions', {exam: boot.exam.id})).length, before, 'still one session');
    // A replayed hand-in is not counted again (duplicate protection, after the real one).
    const again = JSON.parse((await fetchIn(page, base + '/submit-reading', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({answers: {}, duration_seconds: 5})})).body);
    assert.equal(again.already_submitted, true, 'second hand-in is not counted');
    assert.equal((await db('mock_scores', {exam: boot.exam.id})).at(-1).reading_correct, rright.length, 'score unchanged by the replay');
    // No writing part: the finished session goes on from the overview to its result page.
    await page.waitForURL(url => url.pathname === session + '/result');
    await page.locator('.exam-result-band strong').waitFor();
    const band = ((await page.locator('.exam-result-band strong').textContent()) || '').trim();
    assert.notEqual(band, '');
    await noInstallSurface(page);
    const after = JSON.parse((await fetchIn(page, base + '/integrity/state?section=reading')).body || '{}');
    assert.equal(after.mode, 'off', 'a submitted session reports integrity off (existing rule)');
    // Proctor record: each section seen, the window leave in reading recorded, never locked;
    // the only dialogs were the two hand-in confirmations.
    const events = await db('integrity_events', {exam: String(boot.exam.id)});
    const state = (await db('integrity_state', {exam: String(boot.exam.id)})).at(-1);
    const seen = new Set(events.map(e => e.type + ':' + e.section));
    for (const mark of ['ack:process', 'hello:listening', 'hello:reading', 'hidden:reading', 'visible:reading', 'blur:reading']) assert.ok(seen.has(mark), 'proctor record has ' + mark);
    assert.equal(state.leave_count, 1, 'the 3 s window leave counted once; leaving by the exit button is not a leave');
    assert.ok(state.blur_count >= 1, 'blur recorded');
    assert.equal(state.is_locked, 0);
    assert.equal(dialogs.length, 2, 'only the two hand-in confirmations: ' + dialogs.join(' | '));
    assert.ok(dialogs[0].startsWith('confirm:确定提交并结束 Listening') && dialogs[1].startsWith('confirm:确定提交并结束 Reading'), dialogs.join(' | '));
    guard(ctx, {errors: false}); guard(admin);
    return {timer, listening: `${lright.length}/40`, reading: `${rright.length}/40`, band_shown: true, leaves: state.leave_count,
      events: [...seen].sort(), dialogs: dialogs.length};
  } finally { await admin.close(); await ctx.close(); }
});

// Numbers in a result label, as numbers ("Q1" never matches 10; "11-12" gives both).
const labelNumbers = label => (String(label ?? '').match(/\d+/g) || []).map(Number);
async function crossCheck(task, kind, pb, pt) {
  // Structured fields only: the student's and the teacher's mini program views of one task,
  // against what the web stored for it.
  const stored = (await db(kind + '_detail', {task: task.id}))[0];
  const attempts = await db('attempts', {task: task.id});
  assert.ok(stored, 'the web stored a submission');
  const detail = await pb.get(`/api/miniprogram/student/tasks/${task.id}`);
  const result = await pt.get(`/api/miniprogram/teacher/homework/${task.id}/result`);
  assert.equal(detail.status, 200);
  assert.equal(result.status, 200);
  assert.strictEqual(detail.body.task.id, task.id, 'student view is this task');
  assert.strictEqual(result.body.task_id, task.id, 'teacher view is this task');
  assert.equal(detail.body.task.status, 'completed', 'student sees it completed');
  assert.equal((await db('task', {task: task.id}))[0].status, 'done');
  // PWA-1.2: the student's own result, field by field, against the store, the attempt rows and
  // (in the cases) the known answers. Independent of the teacher's view below.
  const own = detail.body.task[kind + '_test_result'];
  assert.ok(own && typeof own === 'object', 'student view has its own ' + kind + ' result');
  assert.strictEqual(own.correct_count, stored.correct_count, 'student correct count');
  assert.strictEqual(own.total_count, stored.total_count, 'student total count');
  assert.strictEqual(own.attempt_count, attempts.length, 'student attempt count');
  assert.deepEqual(own.wrong_numbers, JSON.parse(stored.wrong_numbers_json || '[]'), 'student wrong question numbers, in order');
  const student = {correct: own.correct_count, total: own.total_count, attempts: own.attempt_count, wrong: own.wrong_numbers};
  const score = result.body.practice_result;
  assert.strictEqual(score.correct_count, stored.correct_count, 'correct count');
  assert.strictEqual(score.total_count, stored.total_count, 'total count');
  assert.strictEqual(score.wrong_count, stored.total_count - stored.correct_count, 'wrong count');
  assert.strictEqual(score.attempt_overview.attempt_count, attempts.length, 'attempt count');
  const wrong = score.wrong_details.flatMap(d => labelNumbers(d.question_label));
  assert.deepEqual(wrong, JSON.parse(stored.wrong_numbers_json || '[]'), 'wrong question numbers, in order');
  return {task: task.id, status: detail.body.task.status, correct: score.correct_count, total: score.total_count, wrong, attempts: attempts.length, student};
}
test('S9', 'S', 'published mini program and teacher read the same records the web wrote: per task id, status, score, numbers and order', async () => {
  await use('F6');
  const pb = await phone('b'), pt = await phone('teacher');
  try {
    const today = await pb.today();
    assert.equal(today.status, 200);
    assert.ok(!JSON.stringify(today.body).includes(user('a').name), 'B sees none of A');
    const reading = await crossCheck(boot.tasks.b.reading, 'reading', pb, pt);
    assert.equal(reading.attempts, 2, 'S3 handed in twice (explicit redo)');
    assert.equal(reading.student.attempts, 2, 'the student also reads two hand-ins');
    assert.deepEqual([reading.student.correct, reading.student.total, reading.student.wrong], [reading.correct, reading.total, reading.wrong],
      'student and teacher read the same score and order');
    const other = await pb.get(`/api/miniprogram/student/tasks/${boot.tasks.a.reading.id}`);
    assert.ok(other.status >= 400, 'B cannot read A\'s task in the mini program: ' + other.status);
    return {reading};
  } finally { await pb.close(); await pt.close(); }
});

// S10-S13 run after S6 (which plays A's listening assignment before it is handed in).
test('S10', 'S', 'old Cambridge listening link: 403 -> 账号登录 -> same link; section 2 has all 10 questions incl. grouped; blank hand-in once across refresh; B refused; teacher reads it', async () => {
  await use('F5');
  const ctx = await context(), other = await context(), teacher = await context();
  try {
    const page = await ctx.newPage(), task = boot.tasks.a.listening;
    const query = `task_id=${task.id}&token=${encodeURIComponent(task.listening_access_token)}&section=2`;
    const link = `/listening/test/${L}?${query}`;
    assert.equal((await page.goto(link)).status(), 403);
    await Promise.all([page.waitForURL(url => url.pathname === '/login'), page.getByRole('link', {name: '账号登录'}).click()]);
    assert.equal(await nextOf(page), link, 'sign-in carries the original link');
    await loginForm(page, 'a');
    const back = new URL(page.url());
    assert.equal(back.pathname + back.search, link, 'returned to the original link');
    const audio = page.locator('audio').first();
    await audio.waitFor({state: 'attached'});
    assert.match(await audio.evaluate(a => a.currentSrc || a.src || ''), /ielts10_test1_s2\.mp3/, 'section 2 audio');
    const expected = await passageIds('listening', L, 2);
    assert.equal(expected.length, 10);
    const shown = await page.locator('[data-id][data-q]:visible').evaluateAll(nodes => [...new Set(nodes.flatMap(n => n.dataset.id.split(',')))].sort());
    assert.deepEqual(shown, expected.slice().sort(), 'the whole section, grouped questions included');
    assert.equal((await db('attempts', {task: task.id})).length, 0);
    const sent = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submit') && r.request().method() === 'POST');
    await page.locator('#submitBtn').click();
    await page.locator('#spConfirm').click();
    assert.equal((await sent).status(), 200);
    await page.locator('body.result-mode').waitFor();
    await page.reload();
    await page.locator('body.result-mode').waitFor();
    await pause(1000);
    const attempts = await db('attempts', {task: task.id});
    assert.deepEqual(attempts, [{kind: 'listening', scope_number: 2, attempt_number: 1, correct_count: 0, total_count: 10}], 'one blank hand-in across the refresh');
    assert.equal((await db('listening_submission', {task: task.id}))[0].attempt_count, 1);
    // Another student cannot open, read back or hand in A's link.
    await login(other, 'b');
    const before = await db('counts');
    const op = await other.newPage();
    const refused = await op.goto(link);
    assert.ok([403, 404].includes(refused.status()), 'page refused: ' + refused.status());
    await noDeskShown(op, 'a');
    const read = await other.request.get(`/api/listening/test/${L}/submission?${query}`);
    assert.ok(read.status() >= 400, 'read-back refused: ' + read.status());
    const write = await other.request.post(`/api/listening/test/${L}/submit`, {data: {answers: {}, task_id: task.id, token: task.listening_access_token, section_number: 2}});
    assert.ok(write.status() >= 400, 'hand-in refused: ' + write.status());
    assert.deepEqual(await db('counts'), before, 'nothing written');
    await login(teacher, 'teacher');
    const history = await teacher.request.get(`/api/staff/tasks/${task.id}/attempt-history`);
    assert.equal(history.status(), 200, 'the task teacher reads the attempt');
    const body = await history.json();
    assert.strictEqual(body.task.id, task.id);
    assert.equal(body.task.kind, 'listening');
    assert.strictEqual(body.task.scope_number, 2);
    assert.strictEqual(body.attempt_overview.attempt_count, 1);
    guard(ctx); guard(other); guard(teacher);
    return {shown: shown.length, attempts: attempts.length, refused: refused.status()};
  } finally { await ctx.close(); await other.close(); await teacher.close(); }
});
test('S11', 'S', 'mini program student and teacher read exact values after the blank web listening hand-in (completed, 0/10, wrong 11-20 in order)', async () => {
  const task = boot.tasks.a.listening;
  const pa = await phone('a'), pt = await phone('teacher');
  try {
    const seen = await crossCheck(task, 'listening', pa, pt);
    assert.equal(seen.correct, 0);
    assert.equal(seen.total, 10);
    assert.deepEqual(seen.wrong, [11, 12, 13, 14, 15, 16, 17, 18, 19, 20]);
    assert.equal(seen.attempts, 1);
    assert.deepEqual(seen.student, {correct: 0, total: 10, attempts: 1, wrong: [11, 12, 13, 14, 15, 16, 17, 18, 19, 20]},
      'the student reads 0/10, one hand-in, wrong 11-20 in order');
    return seen;
  } finally { await pa.close(); await pt.close(); }
});
test('S12', 'S', 'listening with real answers from the desk: grouped pair and one blank right, one wrong; known score read back by web, student and teacher', async () => {
  await use('F6');
  const ctx = await context();
  const pb = await phone('b'), pt = await phone('teacher');
  try {
    await login(ctx, 'b');
    const task = boot.tasks.b.listening;
    const page = await ctx.newPage();
    await page.goto('/practice'); await desk(page, 'b');
    await openTask(page, task.id);
    assert.equal(new URL(page.url()).searchParams.get('task_id'), String(task.id));
    const key = (await call({cmd: 'paper_key', kind: 'listening', test: L, number: 2})).key;
    const answer = n => String(key.find(k => k.number === n).answer).split('/')[0].trim();
    await page.locator('[data-q="11,12"]').first().waitFor();
    for (const value of answer(11).split(',')) await page.locator(`[data-q="11,12"] input[value="${value}"]`).check();
    await page.locator('input[data-q="13"]').fill(answer(13));
    await page.locator('input[data-q="14"]').fill('synthetic');
    const sent = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submit') && r.request().method() === 'POST');
    await page.locator('#submitBtn').click();
    await page.locator('#spConfirm').click(); // seven questions are still blank
    assert.equal((await sent).status(), 200);
    await page.locator('body.result-mode').waitFor();
    const right = [11, 12, 13];
    const numbers = key.map(k => k.number).sort((a, b) => a - b);
    const wrongExpected = numbers.filter(n => !right.includes(n));
    const attempts = await db('attempts', {task: task.id});
    assert.deepEqual(attempts, [{kind: 'listening', scope_number: 2, attempt_number: 1, correct_count: right.length, total_count: numbers.length}]);
    await page.reload();
    await page.locator('body.result-mode').waitFor();
    await pause(800);
    assert.equal((await db('attempts', {task: task.id})).length, 1, 'refresh does not hand in again');
    const seen = await crossCheck(task, 'listening', pb, pt);
    assert.deepEqual(seen.wrong, wrongExpected, 'wrong numbers 14-20 in order, 1 never confused with 10');
    assert.deepEqual(seen.student, {correct: right.length, total: numbers.length, attempts: 1, wrong: wrongExpected},
      'the student reads 3/10, one hand-in, wrong 14-20 in order');
    guard(ctx);
    return {correct: seen.correct, total: seen.total, wrong: seen.wrong, student: seen.student};
  } finally { await ctx.close(); await pb.close(); await pt.close(); }
});
test('S13', 'S', 'desk navigation by its own links: words, mock, review; open a review, its back button returns to the review tab, then home', async () => {
  await use('F5');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const page = await ctx.newPage();
    await page.goto(START); await desk(page, 'a');
    for (const [route, label] of [['words', '词汇'], ['mock', '模考'], ['review', '练习复盘']]) {
      await page.locator('aside a[data-route=' + route + ']').click();
      await page.locator('#content h2').filter({hasText: label}).waitFor();
      assert.equal(new URL(page.url()).hash, '#' + route);
      if (route !== 'review') {
        await page.getByRole('link', {name: '返回首页'}).click();
        await desk(page, 'a'); await page.locator('#practiceAssignedTasks').waitFor();
      }
    }
    const review = page.locator('#content a[href*="/listening/test/"]').first();
    await Promise.all([page.waitForURL(url => /^\/listening\/test\//.test(url.pathname)), review.click()]);
    await page.locator('body.result-mode').waitFor();
    assert.equal(new URL(page.url()).searchParams.get('practice_return'), START + '#review', 'review return target');
    await Promise.all([page.waitForURL(url => url.pathname === START), page.locator('[data-practice-back]').first().click()]);
    await page.locator('#content h2').filter({hasText: '练习复盘'}).waitFor();
    assert.equal(new URL(page.url()).hash, '#review', 'back on the review tab, not home');
    await page.getByRole('link', {name: '返回首页'}).click();
    await page.locator('#practiceAssignedTasks').waitFor();
    assert.equal(path(page), START);
    guard(ctx);
    return {roundtrip: true};
  } finally { await ctx.close(); }
});

test('S14', 'S', 'counterexamples for the study-flow checks: missing desk entry, return to the desk home or another tab, 1 read as 10', async () => {
  await use('F6');
  const ctx = await context();
  try {
    await login(ctx, 'a');
    const vocabulary = boot.tasks.a.vocabulary;
    // Entry missing: the task list without the vocabulary task. The click path must fail, not
    // fall back to a typed address.
    const page = await ctx.newPage();
    await page.route('**/api/practice/tasks', async route => {
      const original = await route.fetch();
      const body = await original.json();
      for (const key of Object.keys(body.groups || {})) body.groups[key] = body.groups[key].filter(t => t.id !== vocabulary.id);
      return route.fulfill({response: original, body: JSON.stringify(body)});
    });
    await page.goto(START); await desk(page, 'a');
    await assert.rejects(taskRow(page, vocabulary.id), /Timeout|waiting/, 'a missing entry fails');
    // Wrong return: landing on the desk home, or on another test tab, fails the S2 check.
    const home = await ctx.newPage();
    await home.goto(START); await desk(home, 'a');
    await assert.rejects(libraryReturn(home, '/reading/tests', 2, 1), /back to the library/);
    const tab = await ctx.newPage();
    await tab.goto('/reading/tests?test=1'); await tab.locator('.sp-unit').first().waitFor();
    await assert.rejects(libraryReturn(tab, '/reading/tests', 2, 1), /same test tab/);
    // Numbers are compared as numbers: question 1 never stands for 10 (a prefix match would).
    assert.ok('Q10'.startsWith('Q1'), 'the prefix trap exists');
    assert.throws(() => assert.deepEqual(['Q10'].flatMap(labelNumbers), [1]));
    assert.deepEqual(['Q11-12', 'Question 13'].flatMap(labelNumbers), [11, 12, 13]);
    guard(ctx);
    return {missing_entry: 'caught', wrong_return: 'caught', one_vs_ten: 'caught'};
  } finally { await ctx.close(); }
});

// ---------------------------------------------------------------- runner

// A rejected promise outside a case's await chain (an event handler) fails the running case
// instead of crashing the driver.
const stray = [];
process.on('unhandledRejection', error => stray.push(redact((error && error.message) || String(error)).slice(0, 200)));

async function main() {
  boot = JSON.parse((await lines.next()).value);
  const engine = boot.engine === 'webkit' ? webkit : chromium;
  const options = {headless: true};
  if (boot.engine !== 'webkit') {
    options.channel = process.env.PRACTICE_BROWSER_CHANNEL || 'chromium';
    options.args = ['--no-proxy-server', '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'];
  }
  browser = await engine.launch(options);
  console.error(boot.engine + ' ' + browser.version());
  const only = boot.only || [];
  for (const item of cases) {
    if (only.length && !only.some(prefix => item.id.startsWith(prefix))) continue;
    const started = Date.now();
    let status = 'pass', detail = '', observed = null, timer;
    try {
      const limit = new Promise((_, reject) => { timer = setTimeout(() => reject(Error('case timed out after ' + CASE_LIMIT / 1000 + ' s')), CASE_LIMIT); });
      observed = (await Promise.race([item.fn(), limit])) || null;
    } catch (error) {
      status = 'fail';
      detail = redact((error && error.stack) || String(error)).split('\n').slice(0, 6).join('\n');
      console.error('FAIL ' + item.id + ': ' + detail);
      if (/timed out after/.test(detail)) for (const ctx of browser.contexts()) await ctx.close().catch(() => {});
    } finally { clearTimeout(timer); }
    if (stray.length && status === 'pass') { status = 'fail'; detail = 'unhandled rejection: ' + stray.join(' | '); }
    stray.length = 0;
    await call({cmd: 'result', id: item.id, group: item.group, title: item.title, status, ms: Date.now() - started, detail, observed});
  }
  await browser.close();
  console.error('legacy CDN requests aborted on original pages: ' + [...legacySeen].sort().join(', '));
  send({cmd: 'finished', legacy_cdn: [...legacySeen].sort()});
}
// `node pwa1_browser.cjs --list` prints the declared case ids (pwa1_check compares them with
// what a run reported, so a case that silently never ran fails the check).
if (process.argv.includes('--list')) { console.log(JSON.stringify(cases.map(item => item.id))); process.exit(0); }
main().catch(error => { console.error(redact(error.stack || String(error))); process.exitCode = 1; }).finally(() => input.close());

module.exports = {test, use, context, guard, login, loginForm, desk, classic, noInstallSurface, phone, openQr, capability, call, pause, user, path, fetchIn, countStarts, appPage, NO_NATIVE, START, MANIFEST, R, L, getBoot: () => boot};
