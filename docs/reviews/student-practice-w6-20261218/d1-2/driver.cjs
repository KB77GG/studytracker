// Runs in the actual Electron main process, outside the Forge package.
// No DevTools transport, renderer bridge, screen capture or synthesized OS input.
'use strict';
const { app, BrowserWindow, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { once } = require('node:events');
const { setTimeout: sleep } = require('node:timers/promises');
const assert = require('node:assert/strict');
const lab = path.dirname(process.env.HOME);
const desktop = path.resolve(__dirname, '../../../../desktop');
const { ready } = require(desktop);
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const { origin, other } = input;

let windows = 0, activated = false, second = 0, deniedRedirect = false;
let loginPosts = 0, logoutRequests = 0, taskLists = 0, downloads = 0;
const errors = [];
const home = '/practice/desktop/';
const marker = 'desktop/' + require(path.join(desktop, 'package.json')).version;
let sent = 0, refusedPages = 0;
const reads = new Set();
const mark = name => console.log('CHECK ' + name);
app.on('browser-window-focus', () => { activated = true; });
app.on('second-instance', () => { second++; });
app.on('browser-window-created', (_event, win) => {
  windows++;
  win.on('show', () => { activated = true; });
  const wc = win.webContents;
  // Inspect cancellation after the shell's own listener runs.
  wc.on('will-redirect', event => {
    if (event.url.startsWith(other + '/')) queueMicrotask(() => { deniedRedirect = event.defaultPrevented; });
  });
  if (windows !== 1) return;
  const ses = wc.session;
  ses.webRequest.onErrorOccurred(({ url, error }) => {
    if (url === origin + '/api/practice/qr-login/status' && error === 'net::ERR_BLOCKED_BY_CLIENT') return;
    if (input.mode === 'redirect' && error === 'net::ERR_ABORTED') return;
    if (['coldOffline', 'relaunch'].includes(input.mode) && error === 'net::ERR_CONNECTION_REFUSED') return;
    errors.push('request-failed');
  });
  ses.webRequest.onSendHeaders(({ requestHeaders, url }) => {
    const markers = Object.entries(requestHeaders).filter(([k]) => k.toLowerCase() === 'x-studytracker-client');
    if (url.startsWith(origin + '/')) {
      if (markers.length !== 1 || markers[0][1] !== marker) errors.push('channel-header');
      if (url.includes('/qr-login/') || url.includes('/practice/app/')) errors.push('unexpected-channel');
      sent++;
    } else if (markers.length || !url.startsWith('data:')) errors.push('different-origin');
  });
  ses.on('will-download', event => { if (event.defaultPrevented) downloads++; });
  ses.webRequest.onBeforeRedirect(({ url, method }) => {
    if (url === origin + '/login' && method === 'POST') loginPosts++;
    if (url === origin + '/practice/desktop/logout') logoutRequests++;
  });
  ses.webRequest.onCompleted(({ url, statusCode, responseHeaders }) => {
    const parsed = new URL(url);
    if (url.startsWith(origin + '/') && !parsed.pathname.startsWith('/static/')) {
      const cache = Object.entries(responseHeaders).find(([k]) => k.toLowerCase() === 'cache-control');
      if (!cache?.[1].join().includes('no-store')) errors.push('cache');
    }
    if (input.mode === 'refused' && statusCode === 403 && url === origin + home) {
      refusedPages++;
      return;
    }
    if (url.startsWith(origin + '/api/practice/') && statusCode === 200) reads.add(parsed.pathname);
    if (url === origin + '/api/practice/tasks' && statusCode === 200) taskLists++;
    if (statusCode >= 400 || (origin && !url.startsWith(origin + '/') && !url.startsWith('data:'))) {
      errors.push(statusCode);
    }
  });
});

async function until(check) {
  for (let n = 0; n < 200; n++) {
    if (await check()) return;
    await sleep(50);
  }
  throw new Error('timeout');
}
async function request(action) {
  const file = path.join(lab, 'request');
  fs.writeFileSync(file + '.tmp', action);
  fs.renameSync(file + '.tmp', file);
  const ack = path.join(lab, 'ack');
  await until(() => fs.existsSync(ack));
  fs.unlinkSync(ack);
}
function current() {
  const all = BrowserWindow.getAllWindows();
  assert.equal(all.length, 1);
  const win = all[0];
  assert(!win.isVisible() && !win.isFocused() && !activated);
  return win;
}
async function login(wc) {
  await until(() => wc.getURL() === origin + home && !wc.isLoadingMainFrame() &&
    wc.executeJavaScript(`!!document.querySelector('form.auth-entry__form[action="/login"] #username') &&
      !!document.querySelector('#password') && !document.querySelector('#qrLogin, #qrLoginToggle, [data-csrf]') &&
      document.querySelector('input[name=next]').value === '/practice/desktop/'`));
  assert(await wc.executeJavaScript(`!/教师|家长|扫码|二维码|托福|安装/.test(document.body.innerText) &&
    !document.querySelector('script[src*="practice_qr_login"],a[href*="/classroom"]')`));
}
async function desk(wc) {
  await until(() => wc.getURL() === origin + home && !wc.isLoadingMainFrame() &&
    wc.executeJavaScript(`!!document.querySelector(
      'body[data-app-window][data-desk-v2][data-desktop-home] #content[aria-busy=false] #heroTitle')`));
  assert(await wc.executeJavaScript(`!!window.PracticeAccount?.owner && !window.PracticeAccount.stale &&
    document.querySelector('#who [data-practice-identity-label]').textContent === ${JSON.stringify(input.name)} &&
    !!document.querySelector('#practiceAssignedTasks [data-task-id="${Number(input.task)}"]') &&
    !document.querySelector('[data-task-id="${Number(input.otherTask)}"], #installPanel, #installLink, link[rel="manifest"]') &&
    !/教师|家长|扫码|托福|安装/.test(document.body.innerText) &&
    [...document.querySelectorAll('a[href]')].every(a => a.pathname === '/practice/desktop/') &&
    !document.querySelector('#content a, #recent a, #pcard a') &&
    !document.getElementById('practiceAssignedTasks').textContent.includes('材料暂不可用')`));
  assert(await wc.executeJavaScript(`(() => {
    const header = document.querySelector('#desk .sp-app-header');
    const date = header.querySelector('time').getBoundingClientRect();
    const title = header.querySelector('h1').getBoundingClientRect();
    const rect = header.getBoundingClientRect();
    return rect.height >= 84 && date.left > title.right && Math.abs(date.right - rect.right) < 1 &&
      Math.abs((date.top + date.bottom) - (title.top + title.bottom)) < 2;
  })()`));
}
async function submit(wc) {
  const fields = JSON.stringify([input.username, input.password]);
  await wc.executeJavaScript(`{
    const [user, password] = ${fields};
    document.querySelector('#username').value = user;
    document.querySelector('#password').value = password;
    document.querySelector('form.auth-entry__form button[type=submit]').click();
  }`);
}
async function refused(wc) {
  await login(wc);
  await submit(wc);
  await until(() => refusedPages === 1 && wc.getURL() === origin + home && !wc.isLoadingMainFrame() &&
    wc.executeJavaScript(`!!document.querySelector('a[href="/practice/desktop/logout"]')`));
  assert(await wc.executeJavaScript(`document.body.innerText.includes('尚未开通') &&
    !document.querySelector('#desk, form, [data-owner], [data-task-id], script')`));
  assert(loginPosts === 1 && !taskLists && !reads.size);
  mark('pwa-only-student-refused-no-data');
  await wc.executeJavaScript(`document.querySelector('a[href="/practice/desktop/logout"]').click()`);
  await login(wc);
  assert(logoutRequests === 1 && !wc.navigationHistory.canGoBack());
  mark('closed-page-logout');
}

async function boundaries(wc) {
  assert(await wc.executeJavaScript(`typeof process === 'undefined' && typeof require === 'undefined' &&
    typeof window.electron === 'undefined' && !customElements.get('webview')`));
  assert.equal(await wc.executeJavaScript("window.open('/login') === null"), true);
  mark('popup-denied');
  const before = wc.getURL();
  for (const url of [other + '/login', origin + '/classroom', origin + '/practice/app/', origin + '/practice', origin + '/toefl/mock', 'https://example.invalid/']) {
    let denied = false;
    wc.once('will-frame-navigate', event => { denied = event.defaultPrevented; });
    await wc.executeJavaScript(`void location.assign(${JSON.stringify(url)})`);
    await until(() => denied);
    assert.equal(wc.getURL(), before);
  }
  mark('navigation-denied');
  assert(await wc.executeJavaScript(`fetch('/api/practice/qr-login/status').then(() => false, () => true)`));
  assert(await wc.executeJavaScript(`fetch(${JSON.stringify(other)}).then(() => false, () => true)`));
  mark('requests-denied');
  assert.equal(await wc.executeJavaScript('Notification.requestPermission()'), 'denied');
  mark('permission-denied');
  wc.downloadURL(origin + '/static/brand/sagepath-mark.png');
  await until(() => downloads === 1);
  mark('download-canceled');
}

async function journey(win, wc) {
  await login(wc);
  assert.deepEqual(win.getMinimumSize(), [1024, 700]);
  assert.equal(app.getPath('userData'), path.join(process.env.HOME, 'profile'));
  assert.equal(app.getPath('sessionData'), path.join(process.env.HOME, 'session'));
  assert(!wc.session.isPersistent() && wc.session !== session.defaultSession);
  assert.equal(win.getTitle(), 'Sage Path Lab · 隔离测试版');
  assert.equal(app.getAppMetrics().find(p => p.pid === wc.getOSProcessId())?.sandboxed, true);
  assert.equal(await wc.executeJavaScript("document.querySelector('#passwordToggle').click(); document.querySelector('#password').type"), 'text');
  await wc.executeJavaScript("document.querySelector('#passwordToggle').click()");
  mark('real-login-hidden-sandbox');
  await boundaries(wc);
  await submit(wc);
  await desk(wc);
  assert(loginPosts === 1 && taskLists === 1 && current() === win);
  assert(await wc.executeJavaScript(`fetch('/api/practice/identity',
    {headers:{'X-StudyTracker-Client':'untrusted'}}).then(r=>r.json()).then(d=>d.owner_key===PracticeAccount.owner)`));
  await until(() => reads.size === 5);
  for (const key of ['tasks', 'identity', 'recent', 'history', 'mock-exams']) assert(reads.has('/api/practice/' + key));
  mark('synthetic-login-desk-v2-own-task-and-identity');
  mark('aligned-header-read-only-home');
  mark('marker-overwrite-five-reads-no-store');
  await request('second');
  await until(() => second === 1);
  assert(current() === win && windows === 1);
  mark('native-second-instance');
  const closed = once(win, 'closed');
  win.close();
  await closed;
  assert.equal(BrowserWindow.getAllWindows().length, 0);
  app.emit('activate', {}, false);
  const reopened = current();
  assert(reopened !== win && windows === 2);
  await desk(reopened.webContents);
  assert(loginPosts === 1 && taskLists === 2);
  mark('mac-close-activate-session');
  const again = once(reopened, 'closed');
  reopened.close();
  await again;
  await request('second');
  await until(() => second === 2);
  const third = current(), page = third.webContents;
  await desk(page);
  assert(loginPosts === 1 && taskLists === 3 && windows === 3);
  mark('native-reopen-with-no-window');
  await page.executeJavaScript("document.querySelector('#who').click()");
  await page.executeJavaScript(`document.querySelector('#whoMenu a[href="/practice/desktop/logout"]').click()`);
  await login(page);
  assert(logoutRequests === 1 && !page.navigationHistory.canGoBack());
  await page.loadURL(origin + '/practice/desktop/');
  await login(page);
  assert(current() === third && windows === 3);
  await page.executeJavaScript("localStorage.setItem('lab-restart', 'present')");
  mark('logout-and-reopen-anonymous');
}

async function relaunch(wc) {
  await login(wc);
  assert.equal(await wc.executeJavaScript("localStorage.getItem('lab-restart')"), null);
  mark('cold-restart-empty-partition');
  await request('offline');
  await wc.loadURL(origin + '/practice/desktop/').catch(() => {});
  await recover(wc);
}

async function recover(wc) {
  await until(() => wc.getURL().startsWith('data:text/html') && !wc.isLoadingMainFrame());
  assert(await wc.executeJavaScript(`document.querySelector('#retry').textContent === '重试' &&
    !document.querySelector('form, script, iframe')`));
  mark('server-offline');
  await request('restart');
  await wc.executeJavaScript("document.querySelector('#retry').click()");
  await login(wc);
  mark('manual-retry-login');
}

async function run() {
  await ready;
  const win = current(), wc = win.webContents;
  assert.equal(process.versions.electron, require(path.join(desktop, 'package.json')).devDependencies.electron);
  assert(app.hasSingleInstanceLock());
  mark('native-lock');
  switch (input.mode) {
    case 'refused': await refused(wc); break;
    case 'journey': await journey(win, wc); break;
    case 'redirect':
      await until(() => deniedRedirect);
      assert(!wc.getURL().startsWith(other + '/'));
      mark('redirect-denied');
      break;
    case 'coldOffline': await recover(wc); break;
    case 'relaunch': await relaunch(wc); break;
    default: throw new Error('unknown mode');
  }
  current();
  if (errors.length) mark('unexpected-errors-' + errors.join('-'));
  assert.deepEqual(errors, []);
  assert(sent > 0);
  mark('marker-only-approved-source');
  mark('no-focus-or-http-errors');
  console.log('LAB_PASS');
  app.quit();
}
run().catch(error => {
  const where = /driver\.cjs:(\d+)/.exec(error.stack)?.[1];
  mark('failed-line-' + where + '-' + error.name.replace(/[^a-zA-Z]/g,''));
  if (errors.length) mark('events-' + errors.join('-'));
  app.exit(1);
});
