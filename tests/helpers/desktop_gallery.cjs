'use strict';
const {chromium} = require('playwright');
// Run from the repository root with Node 22.13+ (--experimental-strip-types on 22) and Playwright.
// Synthetic HTML and APIs only. No server listens. No request continues to the network.
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const {allowRequest, entry} = require('../../desktop/src/main/policy.ts');
const pages = JSON.parse(
  execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', [
    '-B',
    '-I',
    '-c',
    `
import runpy, json
fixture = runpy.run_path("tests/test_desktop_gallery.py")["DesktopGalleryTest"]()
fixture.setUp()
print(json.dumps(dict(desk=fixture.desk(), login=fixture.login(qr=True),
    error=fixture.login(error="用户名或密码不正确，或账号已被停用。", qr=True), plain=fixture.login())))
`,
  ]),
);
// The isolated Electron session pins the inline password toggle, including its whitespace.
const session = require('node:fs').readFileSync('desktop/src/main/session.ts', 'utf8');
const [toggle] = session.match(/'sha256-[^']+'/);
const headers = {'content-security-policy': `default-src 'self'; script-src 'self' ${toggle}; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'`};
const origin = 'http://127.0.0.1:52410';
const go = origin + entry;
const reading = {material: 'ielts11_test1_reading', scope: 2};
const listening = {material: 'ielts17_test1', scope: 2};
const date = '2026-12-26';
const tasks = [
  {
    id: 1,
    date: '2026-12-25',
    title: '剑雅 17 Test 1 听力 · Part 2',
    source_label: '剑雅听力',
    desktop_listening: listening,
    can_start: true,
    status: 'pending',
    note: '注意同义替换',
  },
  {
    id: 2,
    date,
    title: '剑雅 11 Test 1 阅读 · Passage 2',
    source_label: '剑雅阅读',
    desktop_reading: reading,
    can_start: true,
    status: 'pending',
    note: '先读一遍再作答',
  },
  {
    id: 3,
    date,
    title: '听力巩固 · Part 2',
    source_label: '剑雅听力',
    desktop_listening: {...listening, correct: 6, total: 10, attempt: 17},
    status: 'done',
  },
  {id: 4, date, title: '跟读', source_label: '听力', status: 'submitted'},
  ...Array.from({length: 30}, (_, i) => ({
    id: i + 10,
    date,
    title: '课堂精读 ' + (i + 1),
    source_label: '剑雅阅读',
    desktop_reading: reading,
    can_start: true,
    status: 'pending',
  })),
];
const sessions = [
  {id: 1, desktop_exam: 'reading', desktop_started: true, exam_name: '合成模考·第二科'},
  {id: 2, desktop_exam: 'stopped', exam_name: '合成已暂停'},
];
const record = {
  kind: 'listening',
  title: '听力巩固 · Part 2',
  task: 3,
  ...listening,
  date,
  correct: 6,
  total: 10,
  wrong: 4,
  id: 17,
};

(async () => {
  const browser = await chromium.launch({executablePath: process.env.GALLERY_CHROMIUM});
  try {
    const page = await browser.newPage({reducedMotion: 'reduce', serviceWorkers: 'block'});
    page.setDefaultTimeout(3000);
    const errors = [];
    let mode = 'login',
      snapshot = tasks,
      exams = sessions,
      missing = '',
      noNav = false,
      owner = 'synthetic',
      delayTasks,
      deskLoads = 0,
      dataRequests = 0,
      failed = false;
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', message => {
      if (/content security policy/i.test(message.text())) errors.push(message.text());
    });
    await page.route('**/*', async (route) => {
      const request = route.request();
      const {pathname: path} = new URL(request.url());
      const type = {document: 'mainFrame', fetch: 'xhr'}[request.resourceType()] || request.resourceType();
      if (!allowRequest(origin, request.url(), request.method(), type)) {
        errors.push('policy ' + path);
        return route.abort();
      }
      if (path === entry && mode === 'desk') deskLoads++;
      if (path === '/static/js/' + missing || (noNav && path === '/static/js/desktop_desk_nav.js') ||
          (missing === '*' && type === 'script')) return route.abort('failed');
      if (/^\/api\/practice\/(tasks|recent|history|mock-exams)$/.test(path)) {
        dataRequests++;
        assert.equal(request.headers()['x-practice-owner'], owner);
      }
      if (path === entry || path === '/login') {
        const body = owner === 'synthetic' ? pages[mode] :
          pages.desk.replace('data-owner="synthetic"', 'data-owner="other"').replaceAll('合成学生', '新账号');
        return route.fulfill({contentType: 'text/html', headers, body});
      }
      if (path.startsWith('/static/')) return route.fulfill({path: '.' + path});
      if (delayTasks && path.endsWith('/tasks')) await delayTasks;
      if (failed && path.endsWith('/tasks')) return route.fulfill({status: 500, json: {}});
      const json = {
        '/api/practice/tasks': {groups: {today: snapshot}},
        '/api/practice/identity': {ok: true, owner_key: owner},
        '/api/practice/history': {records: snapshot.length ? [record] : []},
        '/api/practice/recent': {records: snapshot.length ? [record] : []},
        '/api/practice/mock-exams': {sessions: exams},
        '/api/practice/qr-login/create': {ticket: 1, ok: true, short_code: '0428', expires_in: 1, qr: ['101', '010', '101']},
        '/api/practice/qr-login/browser/cancel': {ok: true},
      }[path];
      if (!json) errors.push('unexpected ' + path);
      return route.fulfill({json: json || {}});
    });
    const load = async (name) => {
      mode = name;
      await page.goto(go);
      if (name === 'desk') await page.locator(failed ? '#content button' : '#content[aria-busy=false]').waitFor();
      await page.evaluate(() => document.fonts.ready);
      assert.deepEqual(errors, []);
      assert(
        await page.evaluate(() => [...document.fonts].some((f) => f.family.includes('Bodoni') && f.status === 'loaded')),
      );
    };
    const check = async (name, selectors = [], noScroll = false) => {
      const metrics = await page.evaluate((selectors) => {
        const rect = (selector) => document.querySelector(selector).getBoundingClientRect();
        const h = document.documentElement;
        return {
          overflow: h.scrollWidth - innerWidth,
          scroll: h.scrollHeight - innerHeight,
          off: selectors.filter((s) => rect(s).bottom > innerHeight + 1 || rect(s).width < 1 || rect(s).top < 0),
        };
      }, selectors);
      console.log(name);
      if (process.env.GALLERY_PICTURES) await page.screenshot({path: process.env.GALLERY_PICTURES + '/' + name + '.png'});
      assert(metrics.overflow <= 0);
      assert.deepEqual(metrics.off, []);
      if (noScroll) assert.equal(metrics.scroll, 0);
    };
    const size = (width, height) => page.setViewportSize({width, height});
    // Password, error and QR states must be mutually legible in the same space.
    await size(960, 640);
    await load('plain');
    assert.equal(await page.locator('#qrLogin').count(), 0);
    await page.click('#passwordToggle');
    assert.equal(await page.getAttribute('#password', 'type'), 'text');
    await load('error');
    await check('login-error', ['#password', '[role=alert]', '.primary', '#qrLoginToggle'], true);
    await page.fill('#username', 'synthetic');
    await page.fill('#password', 'synthetic');
    await page.click('#passwordToggle');
    assert.equal(await page.getAttribute('#password', 'type'), 'text');
    await page.locator('#qrLoginToggle').press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'qrLoginRefresh');
    assert.equal(await page.locator('.auth-entry__form').isVisible(), false);
    assert.equal(await page.locator('#qrLoginToggle').isVisible(), false);
    await page.waitForSelector('#qrLoginCode.is-stale svg');
    await check('qr-expired', ['#qrLoginRefresh', '#qrLoginBack', '#qrLoginCode'], true);
    assert.match(await page.textContent('#qrLoginStatus'), /过期/);
    await size(720, 560);
    await check('qr-compact', ['#qrLoginRefresh', '#qrLoginBack', '#qrLoginCode'], true);
    await page.locator('#qrLoginBack').press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'username');
    assert.equal(await page.inputValue('#username'), 'synthetic');
    await size(1440, 900);
    await load('login');
    await check('login', ['.primary'], true);
    // Full and compact rails, with a task, a live exam and a closed exam.
    await load('desk');
    assert.equal(await page.locator('#heroGo').evaluate((a) => getComputedStyle(a).transitionDuration), '0s');
    for (const [w, h] of [
      [1440, 900],
      [2560, 1080],
      [960, 640],
    ]) {
      await size(w, h);
      await check('desk-' + w, [
        '#heroGo',
        '#taskSearch',
        '#taskResults .task',
        '.day-count',
        '#examSchedule [data-resume-exam]',
      ]);
      const ratio = await page.evaluate(() => {
        const s = getComputedStyle(document.querySelector('.sp-app-header'), '::before');
        return parseFloat(s.width) / parseFloat(s.height);
      });
      assert(Math.abs(ratio - (1672 / 941) * 1.64) < 0.001);
    }
    assert.equal(await page.textContent('.sp-hero .meta'), '任务日期 2026-12-25 · 注意同义替换');
    assert.equal(await page.locator('#examSchedule a').count(), 1);
    assert.equal(await page.textContent('.day-count b'), '1 / 33');
    await page.click('#railToggle');
    await page.click('.desk-jump[aria-controls=deskReviews]');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'reviewTitle');
    assert.equal(page.url(), go);
    await page.click('.desk-jump[aria-controls=practiceAssignedTasks]');
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'taskSearch');
    await page.fill('#taskSearch', '阅读');
    for (const id of ['taskClear', 'all', 'ready', 'resume', 'done', 'waiting', 'other', '2']) {
      await page.keyboard.press('Tab');
      assert.equal(
        await page.evaluate(() => {
          const a = document.activeElement;
          return a.id || a.dataset.filter || a.dataset.taskId;
        }),
        id,
      );
    }
    await page.click('#taskClear');
    await page.locator('#taskResults .task').last().scrollIntoViewIfNeeded();
    assert.equal((await page.locator('#taskTools').boundingBox()).y, 0);
    await page.click('[data-filter=waiting]');
    assert.equal(await page.locator('#taskResults [data-task-id]:visible').count(), 1);
    await page.click('#who');
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'who');
    const seedDraft = () => page.evaluate(() => {
      const key = 'paper-v2:synthetic:reading:ielts11_test1_reading:2:2';
      localStorage.setItem(key, JSON.stringify({id: 'test'}));
      localStorage.setItem(key + ':test:answers', JSON.stringify({q1: 'a'}));
      localStorage.setItem(key + ':test:progress', JSON.stringify({total: 4, updated: 1}));
    });
    await seedDraft();
    await load('desk');
    assert.equal(await page.textContent('#heroCount'), '已答 1 / 4');
    assert.equal(await page.textContent('.sp-hero .meta'), '今日任务 · 先读一遍再作答');
    await check('draft', ['#heroCount', '#heroGo', '#taskResults .task']);
    // With zoom, opening the overlay makes the rest of the page inert.
    await size(720, 560);
    for (const section of ['examSchedule', 'deskReviews', 'practiceAssignedTasks']) {
      await page.click('#menuBtn');
      await page.locator('.desk-jump[aria-controls=' + section + ']').press('Enter');
      const top = await page.evaluate((id) => {
        const heading = document.getElementById(id).querySelector('h2');
        return document.activeElement === heading ? heading.getBoundingClientRect().top : -1;
      }, section);
      assert(top >= 64 && top < 500, section + ' top: ' + top);
      await check('jump-' + section, ['#' + section + ' h2']);
    }
    await page.locator('#taskResults .task').last().scrollIntoViewIfNeeded();
    assert.equal((await page.locator('#taskTools').boundingBox()).y, 56);
    assert.equal((await page.locator('#appbar').boundingBox()).y, 0);
    await page.click('[data-filter=ready]');
    const tools = await page.locator('#taskTools').boundingBox();
    const first = await page.locator('#taskResults .task:visible').first().boundingBox();
    assert(first.y >= tools.y + tools.height - 1 && first.y < 560);
    await page.click('#menuBtn');
    await page.click('#who');
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'who');
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'menuBtn');
    await size(960, 640);
    await page.evaluate(() => localStorage.clear());
    // Retain the source when a custom title is insufficient. Exercise empty and retry.
    snapshot = [{...tasks[0], title: '很长的标题 Long Title '.repeat(18), note: '<img> '.repeat(20)}];
    exams = [];
    await load('desk');
    assert.match(await page.textContent('.sp-hero .meta'), /Section 2/);
    await check('long', ['#heroGo', '#taskResults .task']);
    snapshot = [];
    await load('desk');
    await check('empty', ['#tasksEmpty', '#deskReviews']);
    assert.equal(await page.locator('#heroGo,.day-count,.desk-jump[aria-controls=examSchedule]:visible').count(), 0);
    failed = true;
    await load('desk');
    assert.equal(await page.locator('.desk-jump:visible').count(), 0);
    failed = false;
    exams = sessions;
    const beforeRetry = deskLoads;
    await page.click('#content button');
    await page.waitForSelector('#examSchedule .main-action');
    assert.equal(deskLoads, beforeRetry);
    await check('exams', ['#examSchedule .main-action']);
    assert.deepEqual(errors, []);

    // Missing scripts require a fresh document. Never treat this as a failed data request.
    snapshot = tasks;
    exams = [];
    await seedDraft();
    const drafts = () => page.evaluate(() => Object.entries(localStorage).filter(([k]) => k.startsWith('paper-v2:')).sort());
    const original = await drafts();
    const critical = ['practice_account.js', 'desktop_tasks.js', 'desk.js', 'practice_resume.js', 'desk_v2.js', 'desktop_desk.js'];
    for (const script of critical) {
      const loads = deskLoads, requests = dataRequests;
      missing = script;
      await page.goto(go);
      const reload = page.getByRole('button', {name: '重新载入学习桌'});
      assert(await reload.isVisible(), script + ' left: ' + await page.innerText('#content'));
      assert(await reload.evaluate(button => button === document.activeElement));
      assert.equal(await page.getAttribute('#content', 'aria-busy'), 'false');
      assert.doesNotMatch(await page.innerText('body'), /加载中|合成学生|剑雅|已答/);
      assert.equal(await page.locator('#who').isVisible(), false);
      assert.deepEqual(errors, []);
      assert.equal(deskLoads, loads + 1);
      assert.equal(dataRequests, requests);
      await check('recover-' + script, ['#content button']);
      missing = '';
      await reload.press('Enter');
      await page.waitForSelector('#heroCount');
      assert.equal(deskLoads, loads + 2);
      assert.equal(dataRequests, requests + 4);
      assert.equal(await page.textContent('#heroCount'), '已答 1 / 4');
      assert.equal(await page.evaluate(() => window.PracticeAccount.owner), 'synthetic');
      assert.deepEqual(await drafts(), original);
      assert.deepEqual(errors, []);
    }
    // Even without the recovery script itself, a native same-page link must work without JS.
    for (const script of [...critical, '*']) {
      const loads = deskLoads, requests = dataRequests;
      missing = script;
      noNav = true;
      await page.goto(go);
      const link = page.getByRole('link', {name: '重新载入学习桌'});
      assert(await link.isVisible(), script + ' + nav left: ' + await page.innerText('#content'));
      assert.equal(await link.getAttribute('href'), entry);
      assert.equal(await page.locator('#content :is(button,a):visible').count(), 1);
      assert.equal(await page.getAttribute('#content', 'aria-busy'), 'false');
      assert.doesNotMatch(await page.innerText('body'), /加载中|合成学生|剑雅|已答/);
      assert.equal(await page.locator('#who').isVisible(), false);
      assert.equal(await page.getByRole('button', {name: /合成学生/}).count(), 0);
      assert.equal(deskLoads, loads + 1);
      assert.equal(dataRequests, requests);
      assert.deepEqual(await drafts(), original);
      assert.deepEqual(errors, []);
      await check('recover-no-nav-' + (script === '*' ? 'all' : script), ['#content a']);
      await page.keyboard.press('Tab');
      assert(await link.evaluate(a => a === document.activeElement));
      missing = '';
      noNav = false;
      await page.keyboard.press('Enter');
      await page.waitForSelector('#heroCount');
      assert.equal(deskLoads, loads + 2);
      assert.equal(dataRequests, requests + 4);
      assert.equal(await page.textContent('#heroCount'), '已答 1 / 4');
      assert.equal(await link.count(), 0);
      assert.equal(await page.evaluate(() => window.PracticeAccount.owner), 'synthetic');
      assert.deepEqual(await drafts(), original);
      assert.deepEqual(errors, []);
    }
    noNav = true;
    await load('desk');
    assert.equal(await page.textContent('#heroCount'), '已答 1 / 4');
    assert.equal(await page.locator('#content a[href="/practice/desktop/"]').count(), 0);
    await check('missing-nav-only', ['#heroCount', '#heroGo']);
    noNav = false;
    // A second failure still waits for a manual reload. Honor the server's current owner on success.
    missing = 'practice_account.js';
    const beforeFailure = deskLoads;
    await page.goto(go);
    const retry = page.getByRole('button', {name: '重新载入学习桌'});
    await retry.click();
    await retry.waitFor();
    assert.equal(deskLoads, beforeFailure + 2);
    missing = '';
    owner = 'other';
    let release;
    delayTasks = new Promise(resolve => { release = resolve; });
    await retry.click();
    await page.waitForLoadState('load');
    assert.equal(await page.innerText('#content'), '加载中…');
    assert.equal(await retry.count(), 0);
    assert.equal(await page.getByRole('link', {name: '重新载入学习桌'}).count(), 0);
    release();
    await page.waitForSelector('#heroGo');
    assert.equal(deskLoads, beforeFailure + 3);
    assert.equal(await page.evaluate(() => window.PracticeAccount.owner), owner);
    assert.match(await page.innerText('#desk h1'), /新账号/);
    assert.doesNotMatch(await page.innerText('body'), /合成学生|已答 1 \/ 4/);
    assert.deepEqual(await drafts(), original);
    await check('recover-owner', ['#heroGo']);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
