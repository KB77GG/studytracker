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
process.on("uncaughtException",err=>{console.log("CHECK exception-"+err.name+"-"+(err.stack?.match(/\.c?js:\d+/g)||[]).join("-").replace(/[^0-9-]/g,""));app.exit(1);});
const { origin, other } = input;

let syntheticFocus = false;
function focusEvent(win) { syntheticFocus=true; try { win.emit('focus'); } finally { syntheticFocus=false; } }
let windows = 0, activated = false, second = 0, deniedRedirect = false;
let loginPosts = 0, logoutRequests = 0, taskLists = 0, downloads = 0;
const errors = [];
const home = '/practice/desktop/';
const course = home + (input.subject==='exam'?'exams':input.subject) + '/';
const lesson = id => course + id + '/' + input.material + '/2';
let audioRanges = 0;
const writes = [];
const wordRoot = home + 'words/';
const wordTask = wordRoot + 'tasks/' + input.task;
const wordDaily = wordRoot + 'review';
const marker = 'desktop/' + require(path.join(desktop, 'package.json')).version;
let sent = 0, refusedPages = 0;
const reads = new Set();
let offlinePaper = false, wireAttempts = 0, wireReceipts = 0, accepted = 0;
let stage = 'initial';
const mark = name => { stage=name; console.log('CHECK ' + name); };
const pending = new Set();
let lastRequest = 0;
async function settled() {
  // Let Chromium finish fetching icons and metadata before closing the document
  // or deliberately stopping the server beneath it.
  await sleep(150);
  await until(() => !pending.size && Date.now()-lastRequest>=120);
}
app.on('browser-window-focus', (_e, win) => { if (!syntheticFocus || win?.isFocused()) activated = true; });
app.on('second-instance', () => { second++; });
app.on('browser-window-created', (_event, win) => {
  windows++;
  win.on('show', () => { if (win.isVisible() || input.subject!=='exam') activated = true; });
  const wc = win.webContents;
  // Inspect cancellation after the shell's own listener runs.
  wc.on('will-redirect', event => {
    if (event.url.startsWith(other + '/')) queueMicrotask(() => { deniedRedirect = event.defaultPrevented; });
  });
  if (windows !== 1) return;
  const ses = wc.session;
  wc.on('console-message', (detail) => {
    if (input.subject==='exam' && ((detail.message||"").includes('409') || (detail.message||"").includes('ERR_CONNECTION_REFUSED') || (detail.message||"").includes('ERR_BLOCKED_BY_CLIENT'))) return;
    if (stage === 'expected-missing' && (detail.message||"").includes('404')) return;
    if (detail.level === 'error' && !offlinePaper && wc.getURL().startsWith(origin + course)) {
      errors.push('paper-console-' + detail.lineNumber);
    }
  });
  ses.webRequest.onErrorOccurred(({ id, url, error, resourceType }) => {
    pending.delete(id);
    if (url === origin + '/api/practice/qr-login/status' && error === 'net::ERR_BLOCKED_BY_CLIENT') return;
    if (input.subject==='exam' && (error==='net::ERR_BLOCKED_BY_CLIENT' || error==='net::ERR_ABORTED' || (error==='net::ERR_CONNECTION_REFUSED' && url.startsWith(origin+course)))) return;
    if (input.mode === 'redirect' && error === 'net::ERR_ABORTED') return;
    if (['coldOffline', 'relaunch'].includes(input.mode) && error === 'net::ERR_CONNECTION_REFUSED') return;
    if (offlinePaper && error === 'net::ERR_CONNECTION_REFUSED' && url.startsWith(origin + course)) return;
    const category = url.includes('desk.svg') ? 'lucide' : url.includes('sagepath-mark.png') ? 'brand' : url.startsWith(origin+course) ? 'assignment' : url.startsWith(origin+'/static/') ? 'static' : 'other';
    errors.push(['request',stage,category,resourceType,error.replace(/[^A-Z_]/g,'')].join('-'));
  });
  ses.webRequest.onSendHeaders(({ id, requestHeaders, url, method }) => {
    pending.add(id); lastRequest = Date.now();
    const markers = Object.entries(requestHeaders).filter(([k]) => k.toLowerCase() === 'x-studytracker-client');
    if (url.startsWith(origin + '/')) {
      if (markers.length !== 1 || markers[0][1] !== marker) errors.push('channel-header');
      if (url.includes('/qr-login/') || url.includes('/practice/app/')) errors.push('unexpected-channel');
      if (url.startsWith(origin + course) && url.endsWith('/submit')) wireAttempts++;
      if (url.startsWith(origin + course) && url.includes('/submission?round_id=')) wireReceipts++;
      if (method === 'POST' && url.startsWith(origin + wordRoot)) {
        const base = url.startsWith(origin + wordTask + '/') ? wordTask : wordDaily;
        assert(url.startsWith(origin + base + '/'));
        writes.push(url.slice((origin + base + '/').length));
      }
      sent++;
    } else if (markers.length || !url.startsWith('data:')) errors.push('different-origin');
  });
  ses.on('will-download', event => { if (event.defaultPrevented) downloads++; });
  ses.webRequest.onBeforeRedirect(({ id, url, method }) => {
    pending.delete(id);
    if (url === origin + '/login' && method === 'POST') loginPosts++;
    if (url === origin + '/practice/desktop/logout') logoutRequests++;
  });
  ses.webRequest.onCompleted(({ id, url, statusCode, responseHeaders }) => {
    pending.delete(id);
    const parsed = new URL(url);
    if (url.startsWith(origin + course) && url.includes('/audio/') && statusCode === 206) audioRanges++;
    if (url.endsWith('/submit') && statusCode === 200) accepted++;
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
    if (input.sound && !input.online && stage === 'expected-missing' && statusCode === 404 &&
        url.startsWith(origin+wordDaily+'/audio/')) return;
    if (input.subject==='exam' && url.endsWith('/resume') && statusCode===409) return;
    if (input.subject==="exam" && statusCode>=400) mark("status-"+statusCode+"-"+url.split("/").at(-1).replace(/[^a-z]/g,""));
    if (statusCode >= 400 || (origin && !url.startsWith(origin + '/') && !url.startsWith('data:'))) {
      errors.push(statusCode);
    }
  });
});

async function until(check, timeout = 10000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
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
  // A fresh private server imports the application before announcing readiness.
  await until(() => fs.existsSync(ack), action === 'restart' ? 45000 : 20000);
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
    [...document.querySelectorAll('a[href]')].every(a => a.getAttribute('href') === '/practice/desktop/' ||
      ${JSON.stringify([...input.passages.map(lesson), wordDaily, wordTask])}.includes(a.getAttribute('href'))) &&
    !document.querySelector('#recent a, #pcard a, .review-row[href]') &&
    !!document.querySelector('#dailyWords[href="/practice/desktop/words/review"]') &&
    !!document.querySelector('[data-task-id="${input.task}"][href="${wordTask}"]') &&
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

async function assignment(wc) {
  const win = current();
  const size = win.getContentSize();
  win.setContentSize(1024, 700);
  const run = code => wc.executeJavaScript(code);
  const wait = code => until(() => run(code));
  const element = css => 'document.querySelector(' + JSON.stringify(css) + ')';
  const click = async css => {
    const node = element(css);
    assert(await run(`!!${node}?.getClientRects().length && !${node}.disabled`));
    await run(`${node}.click()`);
  };
  const fill = async (css, value) => {
    await run(`${element(css)}.focus()`);
    await wc.insertText(value);
    await wait(`${element(css)}.value === ${JSON.stringify(value)}`);
  };
  const back = async saving => {
    await settled();
    await click('[data-practice-back]');
    if (saving) {
      await wait('!!document.querySelector("#practiceExitDialog[open]")');
      await click('[data-practice-exit-confirm]');
    }
    await desk(wc);
    await settled();
  };
  if (input.subject === 'words') {
    const network = async online => {
      await settled();
      if (!online) offlinePaper = true;
      await request(online ? 'restart' : 'offline');
      if (online) offlinePaper = false;
    };
    if (input.sound) {
      await require('./sound.cjs')({wc, run, wait, click, fill, back, mark, input, writes, request, settled, sleep});
      assert(audioRanges >= 10);
      mark('word-media-range-' + audioRanges);
      return;
    }
    return require('./words.cjs')({wc, run, wait, click, back, mark, input, writes, network, settled, sleep});
  }
  const ids = await run(`[...document.querySelectorAll('#practiceAssignedTasks a[data-task-id]:not([href^="/practice/desktop/words/"])')].map(a=>+a.dataset.taskId)`);
  assert.deepEqual([...ids].sort(), [...input.passages].sort());
  const [sibling, task] = ids;
  const pathFor = id => origin + lesson(id);
  const row = id => '#practiceAssignedTasks a[data-task-id="' + id + '"]';
  const confirm = async () => {
    await settled();
    if (input.online) {
      await click('#spConfirm');
      mark('online-confirmed');
    } else {
      offlinePaper = true;
      await request('offline');
      await click('#spConfirm');
      await wait(`document.querySelector('#paperDelivery[open] button')?.textContent === '核对回执'`);
      assert(await run(`!document.body.classList.contains('result-mode') &&
        !document.querySelector('body[data-receipt], .sp-pairs-open, #spReadDeep') &&
        !document.querySelector('#spGrade').textContent.trim()`));
      mark('offline-submit-kept-snapshot');
      await request('restart');
      offlinePaper = false;
      mark('service-restarted');
      await click('#paperDelivery button');
      await wait(`document.querySelector('#paperDelivery[open] button')?.textContent === '重试本次交卷'`);
      await click('#paperDelivery button');
      mark('retry-clicked');
    }
  };
  const practice = input.subject === 'reading' ? reading : require('./listening.cjs');
  const receipt = await practice({wc, win, run, wait, element, click, fill, back, sibling, task, pathFor, row, confirm, until, current, mark, lab, sleep});
  if (input.subject === 'listening') {
    assert(audioRanges >= 1);
    mark('versioned-audio-range-no-store');
  }
  assert.equal(accepted, 1);
  if (input.online) assert(wireAttempts === 1 && wireReceipts === 0);
  else assert(wireAttempts >= 1 && wireReceipts >= 2);
  fs.writeFileSync(path.join(lab, 'observed'), JSON.stringify([task,receipt]));
  win.setContentSize(...size);
  mark('same-task-readonly-reopen-and-return');
}

async function reading({wc, run, wait, element, click, fill, back, sibling, task, pathFor, row, confirm}) {
  const open = async (selector, id) => {
    assert.equal(await run(element(selector) + '.href'), pathFor(id));
    await click(selector);
    await until(() => wc.getURL() === pathFor(id) && !wc.isLoadingMainFrame() &&
      run(`!!document.querySelector('body[data-desktop-reading][data-reading-v2][data-review-v2] #spReadingBar')`));
    assert(await run(`!document.querySelector('a[href], #resetBtn, #readingStudyMode, #spWord, #spBookmark') &&
      document.querySelectorAll('input[data-qid]').length === 2 &&
      document.querySelector('#spScope').textContent.includes('3–4') &&
      document.querySelector('#passagePanel').textContent.includes('station 2') &&
      !document.querySelector('#passagePanel').textContent.includes('station 3') &&
      [...document.querySelectorAll('script:not([src])')].every(s=>s.nonce.length===48)`));
    current();
  };
  const q3 = 'input[data-qid=q3]', q4 = 'input[data-qid=q4]';
  const blank = () => run(`!${element(q3)}.value && !${element(q4)}.value && !document.querySelector('#spReadDeep')`);
  await open(row(task), task);
  assert(await blank());
  mark('own-second-assignment-redacted-one-passage');
  await fill(q3, 'April');
  await wait('!!document.querySelector("[data-practice-save-status][data-tone=saved]")');
  const reloaded = once(wc, 'did-finish-load');
  wc.reload();
  await reloaded;
  await wait(`${element(q3)}?.value === 'April' && !${element(q4)}.value && !!document.querySelector('#spReadingBar')`);
  mark('reload-restored-one-answer');
  await back(true);
  assert.equal(await run(element('#heroGo') + '.href'), pathFor(task));
  await open(row(sibling), sibling);
  assert(await blank());
  await back(true);
  mark('sibling-has-no-draft');
  await open('#heroGo', task);
  assert(await run(`${element(q3)}.value === 'April' && !${element(q4)}.value`));
  await fill(q4, 'steel');
  await click('#submitBtn');
  await wait('!!document.querySelector("#spCheck[open] #spConfirm")');
  assert(await run('document.querySelector("#spCheck").textContent.includes("已答 2 / 2")'));
  mark('latest-draft-hero-and-real-confirmation');
  await confirm();
  const review = async () => {
    await wait(`document.querySelector('body.result-mode[data-receipt] #spGrade')?.textContent.includes('已收卷')`);
    mark('score-visible');
    await click('#spReview [data-mode=wrong]');
    // The wrong question may already be selected. Wait for the filter repaint
    // before opening its dialog, since that repaint closes the previous dialog.
    await wait(`!!document.querySelector('#spReview [data-mode=wrong].on') &&
      document.querySelector('#spReview h2')?.textContent.includes('第 4 题') && !!document.querySelector('#spReadDeep')`);
    assert(await run(`document.querySelector('#spGrade').textContent.includes('答对 1 / 2') &&
      document.querySelector('#spGrade').textContent.includes('错题 1') &&
      document.querySelector('.sp-answers .wrong strong').textContent === 'steel' &&
      document.querySelector('.sp-answers .right strong').textContent === 'copper' &&
      [...document.querySelectorAll('input[data-qid]')].every(i=>i.disabled) &&
      !document.querySelector('#spBookmark,#spWord,#resetBtn,#readingStudyMode,#spReview [data-mode=saved]') &&
      !document.querySelector('#submitBtn').getClientRects().length &&
      document.querySelector('#spTop').scrollWidth <= innerWidth`));
    const id = await run('Number(document.body.dataset.receipt)');
    assert(Number.isSafeInteger(id) && id > 0);
    await click('#spReadDeep');
    await wait(`document.querySelector('#spReadDialog[open] #spReadSentence')?.textContent === 'They collected the rain in copper bowls.'`);
    return id;
  };
  const receipt = await review();
  mark('server-receipt-one-right-one-wrong');
  await fill('#spReadDraft', '铜是容器的材料');
  await click('#spReadEvidence');
  assert(await run(`document.querySelector('#spReadSentence').textContent.includes('sunrise') &&
    !document.querySelector('#spReadDraft').value && document.querySelector('#spReadReference').hidden`));
  await click('#spReadEvidence');
  assert(await run(`document.querySelector('#spReadDraft').value === '铜是容器的材料'`));
  await click('#spReadCheck');
  assert(await run(`['他们用铜碗收集雨水。','本题答案','copper','Copper describes the material'].every(
    s=>document.querySelector('#spReadReference').innerText.includes(s))`));
  assert(await run(`(() => {
    const scroll = document.querySelector('#spReadDialog .sr-scroll');
    const {top} = scroll.getBoundingClientRect();
    const visible = selector => {
      const r = document.querySelector(selector).getBoundingClientRect();
      return r.top >= top && r.bottom <= top + scroll.clientHeight;
    };
    return innerWidth === 1024 && innerHeight === 700 && visible('#spReadSentence') && visible('#spReadReference p');
  })()`));
  mark('short-sentence-and-translation-visible-1024x700');
  await click('#spReadClose');
  await wait('!document.querySelector("#spReadDialog")');
  mark('wrong-question-two-evidence-sentences-understanding-translation-answer-analysis');
  await back(false);
  assert(await run(`${element(row(task))}.textContent.includes('答对 1/2 · 精读复盘') &&
    ${element(row(sibling))}.dataset.status !== 'done' && ${element('#heroGo')}.href === ${JSON.stringify(pathFor(sibling))}`));
  await open(row(task), task);
  assert.equal(await review(), receipt);
  await click('#spReadClose');
  await back(false);
  return receipt;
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
  if (input.subject==='exam') {
    await require('./exam.cjs')({win,wc,origin,until,request,mark,current,focusEvent,online:input.online});
    assert(audioRanges>=4);
    mark('media-range-and-receipt');
    return;
  }
  await desk(wc);
  assert(loginPosts === 1 && taskLists === 1 && current() === win);
  assert(await wc.executeJavaScript(`fetch('/api/practice/identity',
    {headers:{'X-StudyTracker-Client':'untrusted'}}).then(r=>r.json()).then(d=>d.owner_key===PracticeAccount.owner)`));
  await until(() => reads.size === 5);
  for (const key of ['tasks', 'identity', 'recent', 'history', 'mock-exams']) assert(reads.has('/api/practice/' + key));
  mark('synthetic-login-desk-v2-own-task-and-identity');
  mark('aligned-header-read-only-home');
  await settled();
  await assignment(wc);
  const deskVisits = taskLists;
  if (input.subject !== 'words') assert.equal(deskVisits, 5);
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
  await settled();
  assert(loginPosts === 1 && taskLists === deskVisits + 1);
  mark('mac-close-activate-session');
  const again = once(reopened, 'closed');
  reopened.close();
  await again;
  await request('second');
  await until(() => second === 2);
  const third = current(), page = third.webContents;
  await desk(page);
  assert(loginPosts === 1 && taskLists === deskVisits + 2 && windows === 3);
  mark('native-reopen-with-no-window');
  await settled();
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
  assert(app.hasSingleInstanceLock() && app.commandLine.hasSwitch('mute-audio'));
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
  for (const m of error.stack?.matchAll(/exam\.cjs:(\d+)/g) || []) mark('exam-' + m[1]);
  for (const m of error.stack?.matchAll(/sound\.cjs:(\d+)/g) || []) mark('sound-' + m[1]);
  for (const m of error.stack?.matchAll(/words\.cjs:(\d+)/g) || []) mark('words-' + m[1]);
  for (const m of error.stack?.matchAll(/listening\.cjs:(\d+)/g) || []) mark('listening-' + m[1]);
  for (const m of error.stack?.matchAll(/driver\.cjs:(\d+)/g) || []) mark('at-' + m[1]);
  mark('counts-' + [wireAttempts,wireReceipts,accepted].join('-'));
  const where = /driver\.cjs:(\d+)/.exec(error.stack)?.[1];
  mark('failed-line-' + where + '-' + error.name.replace(/[^a-zA-Z]/g,''));
  if (errors.length) mark('events-' + errors.join('-'));
  app.exit(1);
});
