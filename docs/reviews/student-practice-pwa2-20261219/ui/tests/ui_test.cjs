#!/usr/bin/env node
/*
 * Sage Path UI Prototype 1.0 — rerunnable interaction test.
 *
 *   node docs/reviews/student-practice-pwa2-20261219/ui/tests/ui_test.cjs [--no-shots]
 *
 * Needs only Node and Playwright (require('playwright')) with a Chromium build.
 * Opens ../index.html over file://, never starts a server, never touches the
 * product code. Writes:
 *   tests/results.json      machine-readable results
 *   screenshots/*.png       HD (deviceScaleFactor 2) evidence
 *   keyframes/*.png         capsule switch at 0 / 100 / 200 ms
 * Exit code 0 only when every Chromium check passes. WebKit is attempted and
 * reported separately (BLOCKED when not installed).
 */
'use strict';
const path = require('path');
const fs = require('fs');
const { chromium, webkit } = require('playwright');

const UI = path.resolve(__dirname, '..');
const URL = 'file://' + path.join(UI, 'index.html');
const SHOTS = path.join(UI, 'screenshots');
const FRAMES = path.join(UI, 'keyframes');
const NO_SHOTS = process.argv.includes('--no-shots');
const VIEWPORTS = [[1585, 992], [1440, 900], [1280, 720], [1180, 820], [820, 1180], [390, 844]];
const ROUTES = ['home', 'library', 'reading', 'listening', 'review', 'words', 'mock', 'mock-run', 'settings'];

const results = [];
const sleep = ms => new Promise(r => setTimeout(r, ms));
function assert(cond, msg) { if (!cond) throw new Error(msg); }
function eq(a, b, msg) { if (a !== b) throw new Error(`${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); }

let browser;
async function open(opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ...opts });
  const page = await ctx.newPage();
  page._errors = [];
  page._requests = [];
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') page._errors.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', e => page._errors.push('pageerror: ' + e.message));
  page.on('request', r => { if (!/^(file|data):/.test(r.url())) page._requests.push(r.url()); });
  await page.goto(URL);
  await page.waitForSelector('#rail .nav-item', { state: 'attached' });
  return page;
}
async function close(page) {
  const errs = [...page._errors, ...page._requests.map(u => 'external request: ' + u)];
  await page.context().close();
  if (errs.length) throw new Error(errs.join(' | '));
}
async function test(id, name, fn) {
  const t0 = Date.now();
  try { const detail = await fn(); results.push({ id, name, status: 'PASS', ms: Date.now() - t0, detail: detail || '' }); console.log(`PASS ${id} ${name}${detail ? ' — ' + detail : ''}`); }
  catch (e) { results.push({ id, name, status: 'FAIL', ms: Date.now() - t0, detail: e.message }); console.log(`FAIL ${id} ${name} — ${e.message}`); }
}
const go = (page, hash) => page.evaluate(h => { location.hash = h; }, hash).then(() => sleep(60));
const text = (page, sel) => page.$eval(sel, el => el.textContent.replace(/\s+/g, ' ').trim());
const attr = (page, sel, a) => page.$eval(sel, (el, a) => el.getAttribute(a), a);
const focusedId = page => page.evaluate(() => document.activeElement && (document.activeElement.id || document.activeElement.closest('[id]')?.id || ''));
async function shot(page, name, opts = {}) { if (NO_SHOTS) return; fs.mkdirSync(SHOTS, { recursive: true }); await sleep(260); await page.screenshot({ path: path.join(SHOTS, name + '.png'), ...opts }); }

/** Counts shown by every surface that reads the shared progress selector. */
async function surfaces(page) {
  await go(page, 'home');
  const home = await text(page, '#heroCount').catch(() => 'none');
  const hero = await text(page, '#heroGo');
  const task = await text(page, '#task-reading .badge').catch(() => 'none');
  const card = await text(page, '#pcard .pc-k .num').catch(() => 'none');
  const ring = await page.$eval('#pring', el => el.hidden ? 'hidden' : el.textContent.trim());
  const recent = await text(page, '#recent-reading small').catch(() => 'none');
  await go(page, 'library/reading');
  await page.click('[data-seg="test"] [data-v="2"]');
  const row = await text(page, '[data-key="reading-A-2-3"] .u-s').catch(() => 'none');
  return { home, hero, task, card, ring, recent, row };
}

/* ======================================================================== */
async function run() {
  browser = await chromium.launch();
  const version = browser.version();
  console.log(`Chromium ${version}\n${URL}\n`);

  await test('T01', '离线隔离：无外部请求、无 Service Worker、无存储、CSP', async () => {
    const page = await open();
    for (const r of ROUTES) { await go(page, r); await sleep(80); }
    const env = await page.evaluate(async () => ({
      sw: await (async () => { if (!('serviceWorker' in navigator)) return 'n/a'; if (navigator.serviceWorker.controller) return 'controlled'; try { return (await navigator.serviceWorker.getRegistrations()).length; } catch (e) { return 'unavailable on file://'; } })(),
      ls: (() => { try { return localStorage.length; } catch (e) { return 'blocked'; } })(),
      ss: (() => { try { return sessionStorage.length; } catch (e) { return 'blocked'; } })(),
      cookie: document.cookie,
      csp: document.querySelector('meta[http-equiv="Content-Security-Policy"]')?.content || '',
      ext: [...document.querySelectorAll('[src],[href]')].map(e => e.getAttribute('src') || e.getAttribute('href')).filter(u => /^(https?:)?\/\//.test(u)),
    }));
    const src = fs.readFileSync(path.join(UI, 'index.html'), 'utf8');
    for (const banned of ['serviceWorker.register', 'fetch(', 'XMLHttpRequest', 'localStorage', 'sessionStorage', 'indexedDB', 'WebSocket', 'EventSource', 'sendBeacon', 'import(']) assert(!src.includes(banned), 'source contains ' + banned);
    assert(env.sw === 0 || env.sw === 'n/a' || env.sw === 'unavailable on file://', 'service worker: ' + env.sw);
    assert(env.ls === 0 || env.ls === 'blocked', 'localStorage used');
    assert(env.ss === 0 || env.ss === 'blocked', 'sessionStorage used');
    eq(env.cookie, '', 'cookie');
    assert(/default-src 'none'/.test(env.csp) && /connect-src 'none'/.test(env.csp) && /worker-src 'none'/.test(env.csp), 'CSP missing');
    eq(env.ext.length, 0, 'external src/href');
    await close(page);
    return `9 路由 0 外部请求；SW=${env.sw}；storage=${env.ls}/${env.ss}；CSP default/connect/worker 'none'`;
  });

  await test('T02', '进度同源：首页、侧栏卡片、窄栏圆环、最近记录、今日任务、题库均为 8/13', async () => {
    const page = await open();
    const s = await surfaces(page);
    eq(s.home, '已答 8 / 13', 'home'); eq(s.hero, '继续第 9 题', 'hero'); eq(s.task, '进行中 8/13', 'task');
    eq(s.card, '8/13', 'rail card'); eq(s.ring, '8', 'ring'); assert(s.recent.includes('8/13'), 'recent ' + s.recent); eq(s.row, '8 / 13', 'library row');
    await close(page);
    return JSON.stringify(s);
  });

  await test('T03', '阅读主流程：从第 9 题续答 → 9/13；改答不重复计数；清除回 8/13；再进入定位第 10 题', async () => {
    const page = await open();
    await go(page, 'library/reading');
    await page.click('[data-seg="test"] [data-v="2"]');
    await page.click('#act-reading-A-2-3');
    await page.waitForSelector('#focus.reading');
    await sleep(120);
    eq(await focusedId(page), 'q-9', 'focus on entry');
    eq(await attr(page, '.chip[data-n="9"]', 'aria-current'), 'step', 'current chip');
    eq(await text(page, '#count'), '已答 8 / 13', 'count before');
    await page.click('#q-9 .opt:nth-child(2)');
    eq(await text(page, '#count'), '已答 9 / 13', 'after Q9');
    await page.click('#q-9 .opt:nth-child(3)');
    await page.click('#q-9 .opt:nth-child(2)');
    eq(await text(page, '#count'), '已答 9 / 13', 're-edit must not double count');
    await page.click('#back');
    await sleep(120);
    let s = await surfaces(page);
    eq(s.home, '已答 9 / 13', 'home 9'); eq(s.hero, '继续第 10 题', 'hero 10'); eq(s.card, '9/13', 'card 9'); eq(s.ring, '9', 'ring 9'); eq(s.row, '9 / 13', 'row 9'); eq(s.task, '进行中 9/13', 'task 9');
    await go(page, 'home');
    await page.click('#heroGo');
    await page.waitForSelector('#focus.reading'); await sleep(120);
    eq(await focusedId(page), 'q-10', 're-entry focus');
    const pos = await page.evaluate(() => { const r = document.getElementById('q-10').getBoundingClientRect(), pane = document.getElementById('qpane'), p = pane.getBoundingClientRect();
      return { top: Math.round(r.top - p.top), inView: r.top >= p.top && r.bottom <= p.bottom, atEnd: pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 2 }; });
    assert(pos.inView && (pos.top < 80 || pos.atEnd), 'Q10 not positioned: ' + JSON.stringify(pos));
    await page.click('[data-clear="9"]');
    eq(await text(page, '#count'), '已答 8 / 13', 'clear -> 8');
    await page.fill('#q-10 input', 'biscuit tins');
    eq(await text(page, '#count'), '已答 9 / 13', 'blank typed counts');
    await page.fill('#q-10 input', '');
    eq(await text(page, '#count'), '已答 8 / 13', 'blank emptied');
    await page.click('#back'); await sleep(100);
    s = await surfaces(page);
    eq(s.home, '已答 8 / 13', 'home back to 8'); eq(s.hero, '继续第 9 题', 'hero back to 9'); eq(s.row, '8 / 13', 'row back to 8');
    await close(page);
    return '8→9→9（改答）→ 回到首页/侧栏/题库 9/13 → 再进入第 10 题 → 清除 8/13；填空输入与清空同样计数';
  });

  await test('T04', '返回恢复：原试卷、搜索词、滚动位置与焦点', async () => {
    const page = await open({ viewport: { width: 1280, height: 720 } });
    await go(page, 'library/reading');
    await page.click('[data-seg="test"] [data-v="2"]');
    await page.$eval('#view', v => { v.scrollTop = 160; });
    const before = await page.$eval('#view', v => v.scrollTop);
    await page.click('#act-reading-A-2-3');
    await page.waitForSelector('#focus.reading');
    await page.click('#q-9 .opt:nth-child(2)');
    await page.click('#back'); await sleep(150);
    eq(await page.evaluate(() => location.hash), '#library/reading', 'returned hash');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '2', 'test restored');
    eq(await page.$eval('#view', v => v.scrollTop), before, 'scroll restored');
    eq(await focusedId(page), 'act-reading-A-2-3', 'focus restored');
    // with a search query
    await page.click('#q');
    await page.keyboard.type('seeds');
    await sleep(80);
    assert((await text(page, '#rows')).includes('A Library of Seeds'), 'search result');
    await page.click('#act-reading-A-2-3');
    await page.waitForSelector('#focus.reading');
    await page.click('#back'); await sleep(150);
    eq(await page.$eval('#q', i => i.value), 'seeds', 'query restored');
    assert(await page.$eval('#searchBox', b => b.classList.contains('has-value')), 'clear button shown');
    eq(await focusedId(page), 'act-reading-A-2-3', 'focus restored after search');
    // clearing restores the filter that was active before searching
    await page.click('#qClear'); await sleep(80);
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '2', 'filter restored after clear');
    eq(await page.$eval('#q', i => i.value), '', 'query cleared');
    eq(await focusedId(page), 'q', 'focus back in search');
    await close(page);
    return `Test 2 / scrollTop ${before} / 焦点回到「继续」按钮；搜索 “seeds” 返回后保留；清空恢复 Test 2`;
  });

  await test('T05', '学生甲/乙隔离与一键重置', async () => {
    const page = await open();
    const sw = async who => { await page.click('#who'); await page.click(`#whoMenu [data-who="${who}"]`); await sleep(120); };
    await sw('yi');
    eq(await text(page, '#heroTitle'), '没有进行中的练习', 'yi hero');
    assert(await page.$('#tasksEmpty'), 'yi tasks empty');
    eq(await page.$eval('#pring', r => r.hidden), true, 'yi ring hidden');
    assert((await text(page, '#pcard')).includes('暂无进行中的练习'), 'yi card');
    eq(await page.$('#recent-reading'), null, 'yi recent has no reading');
    const railHome = await page.evaluate(() => document.getElementById('rail').innerText + document.getElementById('view').innerText);
    assert(!/已答|8\/13|8 \/ 13|学生甲/.test(railHome), 'yi sees jia data: ' + railHome.slice(0, 120));
    await go(page, 'review');
    assert(await page.$('#reviewEmpty'), 'yi review empty');
    await go(page, 'library/reading');
    await page.click('[data-seg="test"] [data-v="2"]');
    eq(await text(page, '[data-key="reading-A-2-3"] .u-s'), '未开始', 'yi row not started');
    await page.click('#act-reading-A-2-3'); await page.waitForSelector('#focus.reading'); await sleep(80);
    eq(await text(page, '#count'), '已答 0 / 13', 'yi starts empty');
    eq(await focusedId(page), 'q-1', 'yi starts at Q1');
    eq(await page.$$eval('#qpane input:checked', l => l.length), 0, 'no jia answers in yi paper');
    await page.click('#q-1 .opt:nth-child(1)');
    await page.click('#back'); await sleep(80);
    await sw('jia');
    let s = await surfaces(page);
    eq(s.home, '已答 8 / 13', 'jia restored'); eq(s.hero, '继续第 9 题', 'jia hero');
    await go(page, 'home');
    await sw('yi');
    eq(await text(page, '#heroCount'), '已答 1 / 13', 'yi keeps own draft in memory');
    await page.click('#who'); await page.click('#whoMenu [data-reset]'); await sleep(120);
    eq(await text(page, '#who b'), '学生甲', 'reset to jia');
    s = await surfaces(page);
    eq(s.home, '已答 8 / 13', 'reset jia 8');
    await go(page, 'home');
    await sw('yi');
    eq(await text(page, '#heroTitle'), '没有进行中的练习', 'reset yi empty');
    await close(page);
    return '乙看不到甲的草稿/进度/记录；切回甲恢复 8/13；乙的 1/13 只属于乙；重置后回到初始';
  });

  await test('T06', '任务状态：进行中、待开始、已完成、材料缺失、锁定、已失效，空态', async () => {
    const page = await open();
    const states = await page.$$eval('#view .task .badge', l => l.map(b => b.className.replace('badge', '').trim() + ':' + b.textContent.trim()));
    for (const k of ['active:进行中', 'done:已完成', 'missing:材料缺失', 'locked:12月20日', 'expired:已失效']) assert(states.some(s => s.startsWith(k.split(':')[0]) && s.includes(k.split(':')[1])), 'missing state ' + k);
    const disabled = await page.$$eval('#view .task[aria-disabled="true"]', l => l.map(e => e.tagName));
    assert(disabled.length >= 3 && disabled.every(t => t !== 'A'), 'disabled tasks must not be links');
    await go(page, 'library/writing');
    await page.click('[data-seg="test"] [data-v="2"]');
    eq(await page.$eval('#act-writing-A-2-1', b => b.disabled), true, 'missing material disabled in library');
    await go(page, 'library/types');
    assert((await text(page, '#rows')).includes('完成今日任务后开放'), 'locked type');
    await close(page);
    return states.join(' / ');
  });

  await test('T07', '侧栏：展开/收起/窄栏/提示，题库文字跳转、箭头只展开', async () => {
    const page = await open();
    const w = () => page.$eval('#rail', r => Math.round(r.getBoundingClientRect().width));
    const open1 = await w();
    await go(page, 'home');
    await page.click('#treeToggle');
    eq(await attr(page, '#treeToggle', 'aria-expanded'), 'false', 'arrow collapses');
    eq(await page.evaluate(() => location.hash), '#home', 'arrow must not navigate');
    await page.click('#treeToggle');
    eq(await attr(page, '#treeToggle', 'aria-expanded'), 'true', 'arrow expands');
    await page.click('#rail .nav-item[data-route="library"] > a');
    await sleep(60);
    eq(await page.evaluate(() => location.hash), '#library', 'text navigates');
    eq(await attr(page, '#treeToggle', 'aria-expanded'), 'true', 'text keeps tree state');
    await page.click('#libTree a[data-sub="writing"]'); await sleep(60);
    eq(await page.evaluate(() => location.hash), '#library/writing', 'sub entry');
    eq(await attr(page, '#subjects a.on', 'data-sub'), 'writing', 'subject tab follows');
    assert(await page.$eval('#libTree a[data-sub="writing"]', a => a.classList.contains('on')), 'tree marks subject');
    // keyboard toggles the tree
    await page.focus('#treeToggle'); await page.keyboard.press('Enter');
    eq(await attr(page, '#treeToggle', 'aria-expanded'), 'false', 'keyboard toggle');
    eq(await page.$eval('#libTree a', a => a.tabIndex), -1, 'collapsed links leave tab order');
    await page.keyboard.press('Enter');
    await page.click('#railToggle'); await sleep(320);
    const closed = await w();
    eq(closed, 72, 'collapsed width');
    eq(await attr(page, '#railToggle', 'aria-expanded'), 'false', 'toggle state');
    await page.hover('#rail .nav-item[data-route="review"] a'); await sleep(200);
    eq(await text(page, '#tip'), '复盘', 'tooltip');
    assert(await page.$eval('#tip', t => t.classList.contains('show')), 'tooltip visible');
    eq(await page.$eval('#pring', r => getComputedStyle(r).display), 'grid', 'progress ring on narrow rail');
    await page.click('#railToggle'); await sleep(320);
    eq(await w(), open1, 'expanded again');
    await close(page);
    return `展开 ${open1}px ↔ 收起 ${closed}px；文字跳转 #library，箭头只切换 aria-expanded`;
  });

  await test('T08', '平板窄栏覆盖层与手机抽屉：遮罩、Esc、焦点圈定与归还', async () => {
    const page = await open({ viewport: { width: 1180, height: 820 } });
    eq(await page.$eval('#rail', r => Math.round(r.getBoundingClientRect().width)), 72, 'tablet starts narrow');
    await page.click('#railToggle'); await sleep(280);
    assert(await page.$eval('#rail', r => r.getBoundingClientRect().width) > 200, 'overlay opened');
    eq(await page.$eval('#scrim', s => getComputedStyle(s).display), 'block', 'scrim');
    eq(await page.$eval('#view', v => v.inert), true, 'content inert');
    await page.keyboard.press('Escape'); await sleep(250);
    eq(await page.$eval('#rail', r => Math.round(r.getBoundingClientRect().width)), 72, 'Esc closes overlay');
    await page.setViewportSize({ width: 390, height: 844 }); await sleep(200);
    assert(await page.$eval('#appbar', a => getComputedStyle(a).display !== 'none'), 'app bar on phone');
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'hidden', 'drawer hidden');
    await page.click('#menuBtn'); await sleep(300);
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'visible', 'drawer open');
    eq(await attr(page, '#menuBtn', 'aria-expanded'), 'true', 'menu expanded');
    assert(await page.evaluate(() => document.getElementById('rail').contains(document.activeElement)), 'focus moved into drawer');
    for (let i = 0; i < 40; i++) await page.keyboard.press('Tab');
    assert(await page.evaluate(() => document.getElementById('rail').contains(document.activeElement)), 'focus trapped in drawer');
    await page.keyboard.press('Escape'); await sleep(260);
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'hidden', 'Esc closes drawer');
    eq(await focusedId(page), 'menuBtn', 'focus returned');
    await page.click('#menuBtn'); await sleep(260);
    await page.mouse.click(370, 400); await sleep(260);
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'hidden', 'scrim click closes');
    await page.click('#menuBtn'); await sleep(260);
    await page.click('#rail .nav-item[data-route="words"] a'); await sleep(260);
    eq(await page.evaluate(() => location.hash), '#words', 'drawer link navigates');
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'hidden', 'drawer closes after navigation');
    await close(page);
  });

  await test('T09', '试卷胶囊：快速连续切换、可打断、立即生效、键盘', async () => {
    const page = await open();
    await go(page, 'library/reading');
    const seq = [1, 4, 2, 3, 1, 4, 3, 2, 4, 1, 3];
    const immediate = [];
    for (const v of seq) {
      await page.click(`[data-seg="test"] [data-v="${v}"]`, { delay: 0 });
      immediate.push(await page.evaluate(() => [document.querySelector('[data-seg="test"] [aria-checked="true"]').dataset.v, document.getElementById('listTitle').textContent]));
      await sleep(25);
    }
    for (let i = 0; i < seq.length; i++) { eq(immediate[i][0], String(seq[i]), 'selection immediate #' + i); assert(immediate[i][1].includes('Test ' + seq[i]), 'list immediate #' + i); }
    // mid-flight retarget: pill never needs to finish before moving to a new target
    await page.click('[data-seg="test"] [data-v="1"]'); await sleep(260);
    const pos = await page.evaluate(async () => {
      const el = document.querySelector('[data-seg="test"]'), pill = el.querySelector('.seg-pill');
      const x = () => new DOMMatrix(getComputedStyle(pill).transform).m41;
      el.querySelector('[data-v="4"]').click();
      await new Promise(r => setTimeout(r, 45));
      const mid = x();
      el.querySelector('[data-v="2"]').click();
      await new Promise(r => setTimeout(r, 40));
      const retarget = x();
      await new Promise(r => setTimeout(r, 320));
      return { mid, retarget, end: x(), target: el.querySelector('[data-v="2"]').offsetLeft, t4: el.querySelector('[data-v="4"]').offsetLeft, t1: el.querySelector('[data-v="1"]').offsetLeft };
    });
    assert(pos.mid > pos.t1 + 2 && pos.mid < pos.t4 - 2, 'pill not mid-flight ' + JSON.stringify(pos));
    assert(Math.abs(pos.end - pos.target) < 1, 'pill settles on target ' + JSON.stringify(pos));
    // keyboard
    await page.focus('[data-seg="test"] [aria-checked="true"]');
    await page.keyboard.press('ArrowRight');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '3', 'ArrowRight');
    await page.keyboard.press('End');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '4', 'End');
    await page.keyboard.press('Home');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '1', 'Home');
    eq(await page.$$eval('[data-seg="test"] button', l => l.filter(b => b.tabIndex === 0).length), 1, 'roving tabindex');
    // the text never scales with the background
    const scale = await page.$eval('[data-seg="test"] [aria-checked="true"]', b => getComputedStyle(b).transform);
    assert(scale === 'none' || scale === 'matrix(1, 0, 0, 1, 0, 0)', 'label transformed at rest');
    await close(page);
    return `${seq.length} 次 25ms 间隔点击全部即时生效；中途改向 mid=${Math.round(pos.mid)} → 终点 ${Math.round(pos.end)}=${pos.target}`;
  });

  await test('T10', '搜索：输入、清空、Esc 恢复原筛选、⌘/Ctrl+K、中文输入法组合', async () => {
    const page = await open();
    await go(page, 'library/reading');
    await page.click('[data-seg="test"] [data-v="3"]');
    await page.$eval('#view', v => { v.scrollTop = 80; });
    await page.keyboard.press('Control+k');
    eq(await focusedId(page), 'q', 'Ctrl+K focuses search');
    await page.keyboard.type('test 1 p2');
    await sleep(60);
    assert((await text(page, '#rows')).includes('The Bridge That Learned to Sway'), 'token search');
    assert(await page.$eval('[data-seg="test"]', s => s.classList.contains('dim')), 'capsule dimmed while searching');
    await page.keyboard.press('Escape'); await sleep(60);
    eq(await page.$eval('#q', i => i.value), '', 'Esc clears');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '3', 'Esc restores Test 3');
    // IME: composition must not filter until committed
    await page.click('#q');
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Input.imeSetComposition', { text: 'pan', selectionStart: 3, selectionEnd: 3 });
    await sleep(60);
    const during = await page.evaluate(() => ({ title: document.getElementById('listTitle').textContent, hasNote: !!document.querySelector('.search-note') }));
    assert(!during.hasNote && during.title.includes('Test 3'), 'filtered during composition ' + JSON.stringify(during));
    await cdp.send('Input.imeSetComposition', { text: '判断', selectionStart: 2, selectionEnd: 2 });
    await cdp.send('Input.insertText', { text: '判断' });
    await sleep(80);
    const note = await text(page, '.search-note');
    assert(note.includes('判断'), 'commit filters: ' + note);
    const n = await page.$$eval('#rows .unit', l => l.length);
    assert(n > 0, 'IME results');
    await page.click('#qClear'); await sleep(60);
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '3', 'clear restores');
    await close(page);
    return `“test 1 p2” 命中；Esc 恢复 Test 3；组合中不筛选，上屏“判断”后 ${n} 条`;
  });

  await test('T11', '阅读专注：双栏独立滚动、顶栏与题号栏固定、输入法填空、窄屏单栏切换保留位置', async () => {
    const page = await open();
    await go(page, 'reading'); await sleep(150);
    const bars = () => page.evaluate(() => [document.querySelector('.f-top').getBoundingClientRect().top, Math.round(document.querySelector('.f-bottom').getBoundingClientRect().bottom)]);
    const b0 = await bars();
    const q0 = await page.$eval('#qpane', p => p.scrollTop);
    await page.$eval('#ppane', p => { p.scrollTop = 500; });
    eq(await page.$eval('#qpane', p => p.scrollTop), q0, 'question pane independent');
    await page.$eval('#qpane', p => { p.scrollTop = 0; });
    eq(await page.$eval('#ppane', p => p.scrollTop), 500, 'passage pane independent');
    eq(JSON.stringify(await bars()), JSON.stringify(b0), 'bars fixed');
    eq(b0[1], 900, 'bottom bar at viewport bottom');
    // IME in a blank
    await page.click('[data-n="10"].chip'); await sleep(80);
    eq(await focusedId(page), 'q-10', 'chip jumps');
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Input.imeSetComposition', { text: 'zhong', selectionStart: 5, selectionEnd: 5 });
    eq(await text(page, '#count'), '已答 8 / 13', 'composition not counted');
    await cdp.send('Input.insertText', { text: '饼干罐' });
    await sleep(40);
    eq(await text(page, '#count'), '已答 9 / 13', 'commit counted');
    await page.fill('#q-10 input', '');
    // narrow: one column at a time, positions kept
    await page.setViewportSize({ width: 390, height: 844 }); await sleep(200);
    const vis = () => page.evaluate(() => ['ppane', 'qpane'].map(id => getComputedStyle(document.getElementById(id)).visibility));
    eq(JSON.stringify(await vis()), '["hidden","visible"]', 'narrow shows questions');
    const qs = await page.$eval('#qpane', p => { p.scrollTop = 900; return p.scrollTop; });
    await page.click('[data-seg="pane"] [data-v="passage"]'); await sleep(60);
    eq(JSON.stringify(await vis()), '["visible","hidden"]', 'passage only');
    await page.$eval('#ppane', p => { p.scrollTop = 700; });
    await page.click('[data-seg="pane"] [data-v="questions"]'); await sleep(60);
    eq(await page.$eval('#qpane', p => p.scrollTop), qs, 'question position kept');
    await page.click('[data-seg="pane"] [data-v="passage"]'); await sleep(60);
    eq(await page.$eval('#ppane', p => p.scrollTop), 700, 'reading position kept');
    // leave and come back: passage position persists in the draft
    await page.click('#back'); await sleep(100);
    await go(page, 'reading'); await sleep(150);
    await page.click('[data-seg="pane"] [data-v="passage"]'); await sleep(60);
    eq(await page.$eval('#ppane', p => p.scrollTop), 700, 'reading position persists across visits');
    // submit dialog lists unanswered questions
    await page.setViewportSize({ width: 1440, height: 900 }); await sleep(150);
    await page.click('#submit');
    const dlg = await text(page, 'dialog.dlg');
    assert(dlg.includes('还有 5 题未答') && dlg.includes('不生成成绩'), 'submit dialog ' + dlg);
    await page.click('dialog.dlg [data-n="11"]'); await sleep(80);
    eq(await focusedId(page), 'q-11', 'dialog chip jumps');
    await close(page);
    return '左右各自滚动；顶/底栏不动；输入法组合不计数、上屏计数；390 宽单栏切换各自保留 900/700 滚动位置并跨进入保留';
  });

  await test('T12', '精听：模拟时间轴标识、悬停预览、拖动 ×1.15、Esc/离轨取消、键盘、触摸拖动与取消', async () => {
    const page = await open({ hasTouch: true });
    await go(page, 'listening'); await sleep(120);
    assert((await text(page, '.sim')).includes('模拟时间轴'), 'simulated label');
    const box = await page.$eval('#seek', s => { const r = s.getBoundingClientRect(); return { x: r.left, y: r.top + r.height / 2, w: r.width }; });
    const val = () => page.$eval('#seek', s => Number(s.getAttribute('aria-valuenow')));
    eq(await val(), 72, 'start at 01:12');
    await page.mouse.move(box.x + box.w * 0.5, box.y); await sleep(160);
    const tip = await text(page, '#seek .s-tip');
    assert(/^02:0[56]/.test(tip), 'hover preview ' + tip);
    assert(await page.$eval('#seek', s => s.classList.contains('hovering')), 'hover state');
    await page.mouse.down(); await sleep(150);
    const sc = await page.$eval('#seek .s-thumb', t => new DOMMatrix(getComputedStyle(t).transform).a);
    assert(Math.abs(sc - 1.15) < 0.01, 'thumb scale ' + sc);
    await page.mouse.move(box.x + box.w * 0.75, box.y, { steps: 4 });
    eq(await text(page, '#now'), '03:09', 'live preview while dragging');
    await page.mouse.up(); await sleep(60);
    eq(await val(), 189, 'drag commits');
    // Esc cancels a drag
    await page.mouse.move(box.x + box.w * 0.2, box.y); await page.mouse.down();
    await page.mouse.move(box.x + box.w * 0.9, box.y, { steps: 3 });
    await page.keyboard.press('Escape'); await page.mouse.up(); await sleep(60);
    eq(await val(), 189, 'Esc restores');
    // dragging off the track cancels on release
    await page.mouse.move(box.x + box.w * 0.3, box.y); await page.mouse.down();
    await page.mouse.move(box.x + box.w * 0.3, box.y + 120, { steps: 3 });
    eq(await text(page, '#seek .s-tip'), '松开以取消', 'off-track hint');
    await page.mouse.up(); await sleep(60);
    eq(await val(), 189, 'off-track release cancels');
    // keyboard
    await page.focus('#seek'); await page.keyboard.press('ArrowRight'); await page.keyboard.press('PageDown');
    eq(await val(), 164, 'keyboard +5 -30');
    // touch drag through CDP touch events → pointer events
    const cdp = await page.context().newCDPSession(page);
    const tp = (type, x) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' || type === 'touchCancel' ? [] : [{ x, y: box.y }] });
    await tp('touchStart', box.x + box.w * 0.1); await tp('touchMove', box.x + box.w * 0.3); await tp('touchMove', box.x + box.w * 0.4); await tp('touchEnd'); await sleep(60);
    const touched = await val();
    assert(Math.abs(touched - 100.8) < 2, 'touch drag commits ' + touched);
    await tp('touchStart', box.x + box.w * 0.2); await tp('touchMove', box.x + box.w * 0.8); await tp('touchCancel'); await sleep(60);
    eq(await val(), touched, 'touchcancel restores');
    // switches and speed capsule
    await page.click('#veilSw'); eq(await attr(page, '#veilSw', 'aria-checked'), 'true', 'veil switch');
    assert(await page.$eval('#script', s => s.classList.contains('veil')), 'veil applied');
    await page.click('[data-seg="speed"] [data-v="1.25"]'); eq(await attr(page, '[data-seg="speed"] [aria-checked="true"]', 'data-v'), '1.25', 'speed');
    await page.click('#play'); await sleep(1300); await page.click('#play');
    const after = await val();
    assert(after >= touched + 1, `simulated clock advances ${touched} -> ${after}`);
    eq(await attr(page, '#play', 'aria-label'), '播放', 'paused again');
    await close(page);
    return `悬停 ${tip.slice(0, 5)}；按住 thumb scale=${sc.toFixed(2)}；拖到 03:09 提交；Esc/离轨/触摸取消均回到原值；触摸拖动至 ${clockS(touched)}`;
  });

  await test('T13', '复盘：独立已完成记录，对错/未答区分，点击定位并高亮原文证据', async () => {
    const page = await open();
    await go(page, 'review'); await sleep(100);
    const sum = await text(page, '.rv-sum');
    assert(sum.includes('答对 9') && sum.includes('答错 3') && sum.includes('未答 1'), 'summary ' + sum);
    assert((await text(page, '#rq-3 .state')).includes('答错'), 'wrong label');
    assert((await text(page, '#rq-9 .state')).includes('未答'), 'unanswered label');
    eq(await text(page, '#rq-9 .mine strong'), '未作答', 'unanswered answer text');
    assert(await page.$eval('#rq-3 .mine', e => e.classList.contains('wrong')), 'wrong styling');
    assert(await page.$eval('#rq-9 .mine', e => e.classList.contains('skipped')), 'skipped styling');
    await page.click('#rq-12'); await sleep(500);
    assert(await page.$eval('#ev-12', m => m.classList.contains('on')), 'evidence highlighted');
    const inView = await page.evaluate(() => { const m = document.getElementById('ev-12').getBoundingClientRect(), p = document.getElementById('rvPassage').getBoundingClientRect(); return m.top >= p.top && m.bottom <= p.bottom; });
    assert(inView, 'evidence scrolled into view');
    eq(await page.$$eval('mark.ev.on', l => l.length), 1, 'only one evidence lit');
    eq(await page.$eval('#ev-12', m => getComputedStyle(m, '::before').content), '"12"', 'evidence number tag');
    await page.click('[data-seg="rvfilter"] [data-v="wrong"]'); await sleep(60);
    eq(JSON.stringify(await page.$$eval('#rvList .rq', l => l.map(e => e.dataset.n))), '["3","7","12"]', 'wrong filter');
    await page.click('[data-seg="rvfilter"] [data-v="skipped"]'); await sleep(60);
    eq(JSON.stringify(await page.$$eval('#rvList .rq', l => l.map(e => e.dataset.n))), '["9"]', 'unanswered filter');
    // keyboard reaches the locate button
    await page.focus('#loc-9'); await page.keyboard.press('Enter'); await sleep(400);
    assert(await page.$eval('#ev-9', m => m.classList.contains('on')), 'keyboard locate');
    // narrow screens switch to the passage
    await page.setViewportSize({ width: 390, height: 844 }); await sleep(150);
    await page.click('[data-seg="rvfilter"] [data-v="all"]');
    await page.click('[data-seg="rvpane"] [data-v="questions"]'); await sleep(60);
    await page.click('#rq-6'); await sleep(450);
    eq(await page.$eval('#rvPassage', p => getComputedStyle(p).visibility), 'visible', 'narrow switches to passage');
    assert(await page.$eval('#ev-6', m => m.classList.contains('on')), 'narrow evidence');
    await close(page);
    return sum;
  });

  await test('T14', '词汇开关：显示释义/例句、隐藏已掌握、筛选、键盘', async () => {
    const page = await open();
    await go(page, 'words');
    eq(await page.$$eval('.word .mean.hide', l => l.length), 0, 'meanings shown');
    await page.click('#swMeaning'); eq(await attr(page, '#swMeaning', 'aria-checked'), 'false', 'switch off');
    eq(await page.$$eval('.word .mean.hide', l => l.length), 8, 'meanings hidden');
    await sleep(200);
    const knob = await page.$eval('#swExample .knob', k => new DOMMatrix(getComputedStyle(k).transform).m41);
    eq(knob, 16, 'knob position on');
    await page.focus('#swExample'); await page.keyboard.press('Space');
    eq(await attr(page, '#swExample', 'aria-checked'), 'false', 'keyboard switch');
    await page.click('#swHide');
    eq(await page.$('[data-word="elegant"]'), null, 'mastered hidden');
    await page.click('[data-word="damper"]');
    eq(await page.$('[data-word="damper"]'), null, 'newly mastered hidden');
    await page.click('[data-seg="vfilter"] [data-v="mastered"]');
    eq(await page.$$eval('.word', l => l.length), 2, 'mastered filter');
    await close(page);
  });

  await test('T15', '模考专注：隐藏日常侧栏/进度卡/浮层/非必要动画，退出确认', async () => {
    const page = await open();
    await go(page, 'mock');
    await page.click('#mockGo'); await sleep(120);
    const q = await page.evaluate(() => ({
      quiet: document.documentElement.hasAttribute('data-quiet'),
      rail: getComputedStyle(document.getElementById('rail')).display,
      card: !!document.querySelector('#pcard') && document.querySelector('#pcard').offsetParent !== null,
      appbar: getComputedStyle(document.getElementById('appbar')).display,
      dur: getComputedStyle(document.querySelector('.q')).transitionDuration,
    }));
    eq(q.quiet, true, 'quiet'); eq(q.rail, 'none', 'rail hidden'); eq(q.card, false, 'progress card hidden'); eq(q.appbar, 'none', 'appbar hidden');
    assert(q.dur.split(',').every(d => d.trim() === '0s'), 'animations not suppressed: ' + q.dur);
    await page.evaluate(() => document.querySelector('[data-seg="mpane"] button').click());
    await page.evaluate(() => { const b = document.createElement('button'); b.dataset.toast = 'x'; document.body.append(b); b.click(); b.remove(); });
    eq(await page.$eval('#toast', t => t.classList.contains('show')), false, 'toast suppressed');
    await page.click('#q-1 .opt:nth-child(2)');
    eq(await text(page, '#mcount'), '已答 1 / 4', 'mock count');
    await page.click('#mockExit');
    await page.click('dialog.dlg [value="stay"]'); await sleep(60);
    eq(await page.evaluate(() => location.hash), '#mock-run', 'stay');
    await page.click('#mockExit'); await page.click('dialog.dlg [value="end"]'); await sleep(120);
    eq(await page.evaluate(() => location.hash), '#mock', 'ended');
    eq(await page.evaluate(() => document.documentElement.hasAttribute('data-quiet')), false, 'quiet removed');
    eq(await focusedId(page), 'mockGo', 'focus returned');
    await close(page);
  });

  await test('T16', '减少动态：系统偏好与样板内预览开关', async () => {
    const page = await open({ reducedMotion: 'reduce' });
    eq(await attr(page, 'html', 'data-motion'), 'reduced', 'system reduce honoured');
    await go(page, 'library/reading');
    eq(await page.$eval('.seg-pill', p => getComputedStyle(p).transitionDuration.split(',')[0].trim()), '0s', 'pill instant');
    await go(page, 'settings');
    await page.click('[data-seg="motion"] [data-v="full"]');
    eq(await attr(page, 'html', 'data-motion'), 'full', 'preview standard');
    await page.click('[data-seg="motion"] [data-v="system"]');
    eq(await attr(page, 'html', 'data-motion'), 'reduced', 'follow system');
    await page.close();
    const p2 = await open({ reducedMotion: 'no-preference' });
    eq(await attr(p2, 'html', 'data-motion'), 'full', 'no preference');
    await go(p2, 'settings');
    await p2.click('[data-seg="motion"] [data-v="reduced"]');
    eq(await attr(p2, 'html', 'data-motion'), 'reduced', 'preview reduced');
    await go(p2, 'library/reading');
    eq(await p2.$eval('.seg-pill', p => getComputedStyle(p).transitionDuration.split(',')[0].trim()), '0s', 'preview pill instant');
    eq(await p2.$eval('.seg-pill', p => getComputedStyle(p).transitionDuration.split(',')[0].trim()), '0s', 'durations zero');
    await close(p2);
  });

  await test('T17', '纯键盘：跳过链接、继续练习、单选组方向键作答、返回', async () => {
    const page = await open();
    await page.keyboard.press('Tab');
    eq(await focusedId(page), 'skip', 'skip link first');
    await page.keyboard.press('Enter');
    eq(await focusedId(page), 'view', 'skip to main');
    let guard = 0;
    while ((await focusedId(page)) !== 'heroGo' && guard++ < 30) await page.keyboard.press('Tab');
    eq(await focusedId(page), 'heroGo', 'reach continue');
    await page.keyboard.press('Enter'); await sleep(150);
    eq(await focusedId(page), 'q-9', 'reading focus');
    await page.keyboard.press('Tab');
    await page.keyboard.press('ArrowDown');
    eq(await text(page, '#count'), '已答 9 / 13', 'arrow selects');
    await page.focus('#back'); await page.keyboard.press('Enter'); await sleep(150);
    eq(await focusedId(page), 'heroGo', 'focus returns to the button that opened it');
    eq(await text(page, '#heroGo'), '继续第 10 题', 'progress after keyboard answer');
    await page.focus('#who'); await page.keyboard.press('Enter');
    assert(await page.evaluate(() => document.activeElement.closest('#whoMenu') !== null), 'menu focus');
    await page.keyboard.press('Escape');
    eq(await focusedId(page), 'who', 'menu Esc returns focus');
    await close(page);
  });

  await test('T18', '触摸：抽屉、胶囊、作答（hasTouch + isMobile）', async () => {
    const page = await open({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
    await page.tap('#menuBtn'); await sleep(260);
    eq(await page.$eval('#rail', r => getComputedStyle(r).visibility), 'visible', 'tap opens drawer');
    await page.tap('#libTree a[data-sub="reading"]'); await sleep(260);
    eq(await page.evaluate(() => location.hash), '#library/reading', 'tap sub entry');
    await page.tap('[data-seg="test"] [data-v="2"]');
    eq(await attr(page, '[data-seg="test"] [aria-checked="true"]', 'data-v'), '2', 'tap capsule');
    await page.tap('#act-reading-A-2-3'); await page.waitForSelector('#focus.reading'); await sleep(150);
    eq(await focusedId(page), 'q-9', 'coarse pointer focuses the row (no keyboard pop-up)');
    await page.tap('#q-9 .opt:nth-child(4)');
    eq(await text(page, '#count'), '已答 9 / 13', 'tap answer');
    const sizes = await page.$$eval('.chip, .f-bottom .btn, .opt', l => Math.min(...l.map(e => e.getBoundingClientRect().height)));
    assert(sizes >= 38, 'touch targets ' + sizes);
    await close(page);
    return `最小触控高度 ${Math.round(sizes)}px`;
  });

  await test('T19', '六种视口 + 横屏：无横向溢出、关键控件可见、无错误', async () => {
    const out = [];
    for (const [w, h] of [...VIEWPORTS, [844, 390]]) {
      const page = await open({ viewport: { width: w, height: h } });
      for (const r of ROUTES) {
        await go(page, r); await sleep(80);
        const bad = await page.evaluate(() => {
          const W = document.documentElement.clientWidth, H = innerHeight, res = [];
          if (document.documentElement.scrollWidth > W) res.push('document scrolls horizontally');
          for (const el of document.querySelectorAll('#view *, .focus *')) {
            const cs = getComputedStyle(el);
            if (cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) === 0) continue;
            const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
            if (r.right <= W + 1 && r.left >= -1) continue;
            let a = el.parentElement, clipped = false;
            while (a && a !== document.body) { const s = getComputedStyle(a); if (/(auto|hidden|scroll|clip)/.test(s.overflowX)) { const ar = a.getBoundingClientRect(); if (ar.right <= W + 1 && ar.left >= -1) { clipped = true; break; } } a = a.parentElement; }
            if (!clipped) res.push(`${el.tagName.toLowerCase()}.${String(el.className.baseVal ?? el.className).split(' ')[0]} ${Math.round(r.left)}..${Math.round(r.right)}`);
          }
          const need = { home: '#heroGo', reading: '.f-bottom', 'mock-run': '.f-bottom', library: '#q' }[location.hash.slice(1)];
          if (need) { const r = document.querySelector(need).getBoundingClientRect(); if (r.bottom > H + 1 || r.right > W + 1) res.push(need + ' off-screen'); }
          return res.slice(0, 3);
        });
        if (bad.length) out.push(`${w}x${h} ${r}: ${bad.join('; ')}`);
      }
      if (!NO_SHOTS) { fs.mkdirSync(path.join(SHOTS, 'viewports'), { recursive: true }); for (const r of ['home', 'reading']) { await go(page, r); await sleep(200); await page.screenshot({ path: path.join(SHOTS, 'viewports', `${w}x${h}-${r}.png`) }); } }
      await close(page);
    }
    assert(!out.length, out.join(' | '));
    return `${VIEWPORTS.length + 1} 个视口 × ${ROUTES.length} 个页面`;
  });

  await test('T20', '200% 缩放（1440×900 与 1280×720 的 CSS 像素减半，DPR 2）', async () => {
    const out = [];
    for (const [w, h] of [[720, 450], [640, 360]]) {
      const page = await open({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
      for (const r of ['home', 'library', 'reading', 'review', 'settings']) {
        await go(page, r); await sleep(80);
        const ok = await page.evaluate(() => ({ x: document.documentElement.scrollWidth <= document.documentElement.clientWidth, bottom: !document.querySelector('.f-bottom') || document.querySelector('.f-bottom').getBoundingClientRect().bottom <= innerHeight + 1 }));
        if (!ok.x || !ok.bottom) out.push(`${w}x${h} ${r} ${JSON.stringify(ok)}`);
      }
      await go(page, 'reading'); await page.click('.chip[data-n="12"]');
      eq(await focusedId(page), 'q-12', 'zoomed chip nav');
      if (!NO_SHOTS) { fs.mkdirSync(path.join(SHOTS, 'zoom200'), { recursive: true }); await sleep(200); await page.screenshot({ path: path.join(SHOTS, 'zoom200', `${w * 2}x${h * 2}-reading.png`) }); await go(page, 'home'); await sleep(200); await page.screenshot({ path: path.join(SHOTS, 'zoom200', `${w * 2}x${h * 2}-home.png`) }); }
      await close(page);
    }
    assert(!out.length, out.join(' | '));
    return '720×450 / 640×360 下无横向滚动，题号栏在视口内';
  });

  await test('T21', '旋转：820×1180 ↔ 1180×820、390×844 ↔ 844×390，作答位置保持', async () => {
    const page = await open({ viewport: { width: 820, height: 1180 } });
    await go(page, 'reading'); await sleep(150);
    eq(await page.$eval('.f-switch', s => getComputedStyle(s).display), 'flex', 'portrait single column');
    await page.setViewportSize({ width: 1180, height: 820 }); await sleep(200);
    eq(await page.$eval('.f-switch', s => getComputedStyle(s).display), 'none', 'landscape dual pane');
    eq(await attr(page, '.chip[aria-current="step"]', 'data-n'), '9', 'current kept');
    await page.setViewportSize({ width: 390, height: 844 }); await sleep(150);
    await page.setViewportSize({ width: 844, height: 390 }); await sleep(150);
    const fb = await page.$eval('.f-bottom', b => b.getBoundingClientRect().bottom);
    assert(fb <= 391, 'landscape phone bottom bar visible');
    await close(page);
  });

  await test('T22', '动效参数：按压 80–120ms、选中背景 160–220ms、开关约 160ms、滑块 1.15', async () => {
    const page = await open();
    const v = await page.evaluate(() => { const s = getComputedStyle(document.documentElement); return ['--d-press', '--d-slide', '--d-switch', '--thumb-scale'].map(k => s.getPropertyValue(k).trim()); });
    eq(JSON.stringify(v), '["100ms","200ms","160ms","1.15"]', 'tokens');
    await go(page, 'library/reading');
    const pill = await page.$eval('.seg-pill', p => { const cs = getComputedStyle(p); return cs.transitionProperty + ' = ' + cs.transitionDuration; });
    assert(/^transform, width, opacity = 0\.2s, 0\.2s, 0\.14s$/.test(pill), 'pill ' + pill);
    const press = await page.$eval('.seg button', b => getComputedStyle(b).transitionDuration);
    assert(press.includes('0.1s'), 'press ' + press);
    await go(page, 'words');
    const knob = await page.$eval('.switch .knob', k => getComputedStyle(k).transitionDuration.split(',')[0].trim());
    eq(knob, '0.16s', 'switch');
    await close(page);
    return v.join(' / ');
  });

  if (!NO_SHOTS) await test('S01', 'HD 截图（DPR 2）与胶囊切换三帧', async () => {
    fs.mkdirSync(FRAMES, { recursive: true });
    const page = await open({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    await shot(page, '01-home-1440');
    await page.hover('#libTree a[data-sub="reading"]');
    await shot(page, '02-sidebar-expanded-1440', { clip: { x: 0, y: 0, width: 300, height: 900 } });
    await page.mouse.move(900, 40);
    await go(page, 'library/reading'); await page.click('[data-seg="test"] [data-v="2"]');
    await shot(page, '03-library-1440');
    // keyframes: Test 2 → Test 4, frozen at 0 / 40 / 100 / 200 ms of the 200 ms move (pointer parked away so no hover tint)
    await page.mouse.move(700, 860); await sleep(200);
    const seg = await page.$eval('[data-seg="test"]', el => { const r = el.getBoundingClientRect(); return { x: r.left - 12, y: r.top - 12, width: r.width + 24, height: r.height + 24 }; });
    await page.evaluate(() => {
      document.querySelector('[data-seg="test"] [data-v="4"]').click();
      getComputedStyle(document.querySelector('[data-seg="test"] .seg-pill')).transform;
      window.__anims = document.getAnimations().filter(a => a.effect && a.effect.target && a.effect.target.classList.contains('seg-pill'));
      window.__anims.forEach(a => { a.pause(); a.currentTime = 0; });
    });
    const n = await page.evaluate(() => window.__anims.length);
    assert(n >= 1, 'no capsule animation found');
    for (const [t, label] of [[0, 'start'], [40, 'travel'], [100, 'middle'], [200, 'end']]) {
      const x = await page.evaluate(t => { window.__anims.forEach(a => { a.currentTime = t; }); return new DOMMatrix(getComputedStyle(document.querySelector('[data-seg="test"] .seg-pill')).transform).m41; }, t);
      await page.screenshot({ path: path.join(FRAMES, `capsule-${String(t).padStart(3, '0')}ms-${label}.png`), clip: seg });
      results.push({ id: 'S01.' + label, name: `胶囊 ${t}ms`, status: 'INFO', detail: `pill x=${x.toFixed(1)}` });
    }
    await page.evaluate(() => window.__anims.forEach(a => a.finish()));
    await go(page, 'reading'); await sleep(150);
    await shot(page, '04-reading-1440');
    await page.click('#back'); await sleep(100);
    await go(page, 'review'); await sleep(150);
    await page.click('#rq-7'); await sleep(950);
    await shot(page, '05-review-1440');
    await go(page, 'listening'); await sleep(100);
    const sb = await page.$eval('#seek', s => { const r = s.getBoundingClientRect(); return { x: r.left, y: r.top + r.height / 2, w: r.width }; });
    await page.mouse.move(sb.x + sb.w * .55, sb.y); await page.mouse.down(); await page.mouse.move(sb.x + sb.w * .6, sb.y);
    await shot(page, '06-listening-drag-1440');
    await page.mouse.up();
    await go(page, 'words'); await shot(page, '07-words-1440');
    await go(page, 'mock'); await page.click('#mockGo'); await shot(page, '08-mock-focus-1440');
    await page.close();
    const big = await open({ viewport: { width: 1585, height: 992 }, deviceScaleFactor: 2 });
    await shot(big, '09-home-1585');
    await big.click('#railToggle'); await big.hover('#rail .nav-item[data-route="library"] a'); await shot(big, '10-rail-collapsed-1585');
    await big.close();
    const yi = await open({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    await yi.click('#who'); await yi.click('#whoMenu [data-who="yi"]'); await yi.mouse.move(900, 40);
    await shot(yi, '11-home-student-yi-1440');
    await yi.close();
    const m = await open({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true });
    await shot(m, '12-mobile-home');
    await m.tap('#menuBtn'); await shot(m, '13-mobile-drawer');
    await m.keyboard.press('Escape');
    await go(m, 'reading'); await shot(m, '14-mobile-reading-questions');
    await m.tap('[data-seg="pane"] [data-v="passage"]'); await shot(m, '15-mobile-reading-passage');
    await m.tap('#back'); await go(m, 'review'); await m.tap('#rq-3'); await sleep(900); await shot(m, '16-mobile-review-evidence');
    await m.close();
    const t = await open({ viewport: { width: 820, height: 1180 }, deviceScaleFactor: 2 });
    await shot(t, '17-tablet-home'); await t.click('#railToggle'); await shot(t, '18-tablet-rail-overlay');
    await t.close();
    return `${n} 个胶囊过渡被冻结并截图`;
  });

  await browser.close();

  // WebKit is optional; record whether it could run at all.
  let wk = { status: 'BLOCKED', detail: '' };
  try {
    const b = await webkit.launch();
    const p = await b.newPage(); await p.goto(URL); await p.waitForSelector('#rail .nav-item');
    const c = await p.$eval('#heroCount', e => e.textContent);
    wk = { status: 'PASS', detail: 'WebKit smoke: ' + c + ' ' + b.version() };
    await b.close();
  } catch (e) { wk.detail = String(e.message).split('\n')[0]; }
  results.push({ id: 'W01', name: 'WebKit 冒烟', ...wk });
  console.log(`${wk.status} W01 WebKit — ${wk.detail}`);

  const fail = results.filter(r => r.status === 'FAIL');
  const pass = results.filter(r => r.status === 'PASS');
  const summary = { when: new Date().toISOString(), chromium: version, url: path.relative(process.cwd(), path.join(UI, 'index.html')), pass: pass.length, fail: fail.length, webkit: wk.status, results };
  fs.writeFileSync(path.join(__dirname, 'results.json'), JSON.stringify(summary, null, 2));
  console.log(`\n${pass.length} PASS · ${fail.length} FAIL · WebKit ${wk.status}`);
  process.exit(fail.length ? 1 : 0);
}
function clockS(s) { s = Math.round(s); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); }
run().catch(e => { console.error(e); process.exit(2); });
