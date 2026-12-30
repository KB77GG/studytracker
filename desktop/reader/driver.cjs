'use strict';
// Two offline browser contexts. Host commands can only be sent by this driver.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P, CHROME, T26, D26, HOME, TMPDIR} = process.env;
assert.equal(path.resolve(__dirname, '../..'), D26);
assert.equal(fs.realpathSync(HOME), path.join(TMPDIR, 'home'));
assert(TMPDIR.startsWith(T26 + '/work/tmp/run.'));
assert.equal(fs.statSync(HOME).mode & 0o777, 0o700);

function bridge() {
  const child = spawn(P, ['-IB', path.join(__dirname, 'bridge.py')], {stdio:['pipe','pipe','inherit']});
  const stream = createInterface({input: child.stdout})[Symbol.asyncIterator]();
  const done = new Promise(resolve => child.once('exit', resolve));
  let queue = Promise.resolve();
  function ask(packet) {
    queue = queue.then(async () => {
      child.stdin.write(JSON.stringify(packet) + '\n');
      const line = await stream.next();
      assert(!line.done);
      return JSON.parse(line.value);
    });
    return queue;
  }
  return {
    ask,
    async control(control, ...args) { assert.deepEqual(await ask({control, args}), {ok:true}); },
    async close() { child.stdin.end(); assert.equal(await done, 0); }
  };
}

const faults = [];
async function reader(browser, pipe, lang) {
  const origin = 'https://' + lang + '.reader.invalid';
  const context = await browser.newContext({
    viewport:{width:1440, height:960}, serviceWorkers:'block', offline:true
  });
  const page = await context.newPage();
  page.on('pageerror', e => faults.push(e.message));
  page.setDefaultTimeout(4500);
  const wait = selector => page.locator(selector).first().waitFor({state:'visible'});
  const click = selector => page.locator(selector).first().click();
  let hold;
  const denied = [];
  await context.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const target = url.pathname + url.search;
    const paths = method === 'GET'
      ? ['/', '/reader.css', '/reader.js', '/study?scope=free', '/study?scope=task']
      : ['/change', '/check'];
    if (url.origin !== origin || !paths.includes(target) || !['GET','POST'].includes(method)) {
      faults.push('Unexpected request ' + request.url());
      return route.abort();
    }
    try {
      assert(!request.headers().cookie && !request.headers().authorization);
      const body = request.postDataJSON();
      const res = await pipe.ask({lang, path:target, method, body});
      if (res.status !== 200) denied.push([target, res.status]);
      assert.equal(res.headers['cache-control'], 'private, no-store');
      assert(!res.body.includes('PRIVATE_SENTINEL'));
      if (hold && hold.target === target) {
        const pending = hold;
        hold = null;
        pending.arrive();
        await pending.wait;
      }
      await route.fulfill(res);
    } catch (error) {
      if (!page.isClosed()) faults.push(String(error));
      await route.abort().catch(() => {});
    }
  });
  await page.goto(origin + '/');
  await wait('main:not([hidden])');
  const state = () => page.evaluate(() => ({
    lang:document.documentElement.lang,
    scope:document.querySelector('.languages [aria-pressed=true]').id,
    index:document.querySelector('.line[aria-current=true]')?.dataset.index,
    saved:document.querySelectorAll('.badge svg').length,
    marks:[...document.querySelectorAll('#current [aria-pressed=true]')].map(n => n.dataset.word),
    translation:!document.querySelector('#translation').hidden,
    analysis:!document.querySelector('#detail').hidden
  }));
  async function clean() {
    await wait('#retry');
    assert(await page.locator('main').isHidden());
    assert.equal(await page.locator('#current button, .line, .part, #points li').count(), 0);
    assert.doesNotMatch(await page.locator('body').textContent(), /low tide|Island Library|退潮|小径|borrow books/);
  }
  async function retry() {
    await click('#retry');
    await wait('.line[aria-current=true]');
  }
  function delay(target) {
    let release, arrive;
    const wait = new Promise(resolve => { release = resolve; });
    const reached = new Promise(resolve => { arrive = resolve; });
    hold = {target, arrive, wait};
    return {reached, release};
  }
  async function inspect() {
    assert.deepEqual(await context.cookies(), []);
    assert.deepEqual(await page.evaluate(async () => [
      localStorage.length, sessionStorage.length, (await indexedDB.databases()).length,
      (await caches.keys()).length
    ]), [0,0,0,0]);
  }
  return {page, state, click, wait, clean, retry, delay, inspect, denied, close:() => context.close()};
}

const base = {lang:'zh-CN', scope:'free', index:'0', saved:0, marks:[], translation:false, analysis:true};
const english = {...base, lang:'en'};
async function layout(desk, lang) {
  const {page} = desk;
  for (const [width, height] of [[1440,960],[1024,768],[820,900],[390,844],[320,680]]) {
    await page.setViewportSize({width,height});
    assert.deepEqual(await page.evaluate(() => {
      const nodes = [...document.querySelectorAll('header, main, article, aside, .line, .languages, .row, .tool, footer')];
      return nodes.filter(n => n.scrollWidth > n.clientWidth + 1 ||
        n.getBoundingClientRect().right > innerWidth + 1).map(n => n.id || n.className || n.tagName);
    }), [], lang + ' layout ' + width);
    if ([1440,390,320].includes(width)) {
      await page.screenshot({path:path.join(TMPDIR, lang + '-' + width + '.png'), fullPage:true});
    }
  }
  await desk.click('#next');
  await desk.wait('.line[data-index="1"][aria-current=true]');
  await desk.click('#prev');
  await desk.wait('.line[data-index="0"][aria-current=true]');
  await desk.click('#back');
  await page.setViewportSize({width:1440,height:960});
}

async function interactions(zh, en) {
  assert.deepEqual(await zh.state(), base);
  assert.deepEqual(await en.state(), english);
  assert.equal(await en.page.locator('#partsTitle').textContent(), 'Sentence structure');
  assert.equal(await zh.page.locator('#points li').count(), 2);
  assert.equal(await en.page.locator('#points li').count(), 2);
  await Promise.all([zh,en].map(async (desk, i) => {
    await desk.click('#current button[data-word="' + (i + 2) + '"]');
    await desk.click('#bookmark');
    await desk.click('#translate');
    await desk.wait('#translation');
    assert.match(await desk.page.locator('#translation').textContent(), /退潮/);
    await layout(desk, i ? 'en' : 'zh');
  }));
  await zh.click('#explain');
  await zh.wait('#explain[aria-expanded=false]');
  await en.click('#clear');
  await en.wait('#current button[data-word="3"][aria-pressed=false]');
  await en.click('.line[data-index="2"]');
  await en.wait('.line[data-index="2"][aria-current=true]');
  await en.page.keyboard.press('ArrowDown');
  await en.wait('.line[data-index="3"][aria-current=true]');
  assert(await en.page.isDisabled('#next'));
  await en.page.keyboard.press('ArrowUp');
  await en.wait('.line[data-index="2"][aria-current=true]');
  await Promise.all([zh.page.reload(), en.page.reload()]);
  await Promise.all([zh.wait('.line'), en.wait('.line')]);
  assert.deepEqual(await zh.state(), {...base, marks:['2'], translation:true, analysis:false, saved:1});
  assert.deepEqual(await en.state(), {...english, saved:1, index:'2'});
  await zh.click('#task');
  await zh.wait('.line');
  assert.deepEqual(await zh.state(), {...base, scope:'task'});
  await zh.click('#next');
  await zh.wait('.line[data-index="1"][aria-current=true]');
  await zh.page.reload();
  await zh.wait('.line');
  assert.deepEqual(await zh.state(), {...base, scope:'task', index:'1'});
  assert.deepEqual(zh.denied, []);
  assert.deepEqual(en.denied, []);
  console.log('PASS parallel readers, five widths per language, word/notes/bookmark/keyboard/clear, refresh');
}

async function races(zh, en, host) {
  // A successful old response must not replace the page opened in the meantime.
  const old = zh.delay('/change');
  await zh.click('#translate');
  await old.reached;
  await zh.click('#free');
  await zh.wait('.line');
  const current = await zh.state();
  old.release();
  await zh.click('#bookmark');
  await zh.wait('#bookmark[aria-pressed=false]');
  assert.deepEqual(await zh.state(), {...current, saved:0});
  const late = en.delay('/study?scope=task');
  await en.click('#task');
  await late.reached;
  await host('login','en','b');
  late.release();
  await en.clean();
  await en.retry();
  assert.deepEqual(await en.state(), {...english, scope:'task'});
  await en.click('#bookmark');
  await en.wait('#bookmark[aria-pressed=true]');
  await host('login','en','a');
  await en.clean();
  await en.retry();
  assert.deepEqual(await en.state(), {...english, scope:'task'});
  await host('publish','translation');
  await zh.clean();
  assert.equal(await en.page.locator('#points li').count(), 2);
  await zh.retry();
  await zh.click('#translate');
  await zh.wait('#translation');
  assert.match(await zh.page.locator('#translation').textContent(), /潮水/);
  await en.click('#free');
  await en.wait('.line');
  assert.match(await en.page.locator('#points').textContent(), /English notes are unavailable/);
  assert.doesNotMatch(await en.page.locator('main').innerText(), /[\u4e00-\u9fff]/);
  await host('allow','zh',false);
  await zh.click('#bookmark');
  await zh.clean();
  await en.click('#next');
  await en.wait('.line[data-index="1"][aria-current=true]');
  await host('allow','zh',true);
  await zh.retry();
  await host('exam','a',true);
  await Promise.all([zh.clean(), en.clean()]);
  await host('exam','a',false);
  await Promise.all([zh.retry(), en.retry()]);
  assert.equal((await zh.state()).saved, 0);
  assert.equal((await en.state()).index, '1');
  console.log('PASS delayed read/write, account swap, live edition, English fallback, pause and exam purge');
}

async function longStory(desk, host) {
  await host('publish','long');
  await desk.page.setViewportSize({width:1280,height:850});
  await desk.page.reload();
  await desk.wait('main.long .line');
  const {page} = desk;
  assert.equal(await page.locator('.line').count(), 80);
  async function visible(index) {
    await desk.wait('.line[data-index="' + index + '"][aria-current=true]');
    await page.waitForFunction(() => {
      const rect = selector => document.querySelector(selector).getBoundingClientRect();
      const line = rect('.line[aria-current=true]');
      const lines = rect('#lines');
      const current = rect('#current');
      const aside = rect('#study');
      return line.top >= Math.max(0,lines.top) - 1 && line.bottom <= Math.min(innerHeight,lines.bottom) + 1 &&
        current.top >= Math.max(0,aside.top) && current.bottom <= Math.min(innerHeight,aside.bottom);
    });
  }
  await page.locator('.line').last().click();
  await visible(79);
  await page.screenshot({path:path.join(TMPDIR, 'long.png')});
  await desk.click('#bookmark');
  await desk.wait('#bookmark[aria-pressed=true]');
  await page.reload();
  await visible(79);
  assert.equal((await desk.state()).saved, 1);
  await page.keyboard.press('ArrowUp');
  await visible(78);
  await page.setViewportSize({width:820,height:700});
  await visible(78);
  await desk.click('#next');
  await visible(79);
  await page.setViewportSize({width:390,height:844});
  await desk.click('.line[data-index="52"]');
  await desk.wait('.line[data-index="52"][aria-current=true]');
  assert(await page.locator('#current').evaluate(n => {
    const r = n.getBoundingClientRect();
    return r.top >= 0 && r.bottom <= innerHeight;
  }));
  await desk.click('#back');
  assert(await page.locator('.line[aria-current=true]').evaluate(n => {
    const r = n.getBoundingClientRect();
    return r.top >= 0 && r.bottom <= innerHeight;
  }));
  console.log('PASS 80 sentences, last row and notes in view, reload, keyboard, resize and mobile return');
}

async function run() {
  const pipe = bridge();
  let browser;
  try {
    browser = await chromium.launch({
      executablePath:CHROME, headless:true, chromiumSandbox:true,
      args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
        '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']
    });
    console.log('Offline Chromium', browser.version());
    const [zh,en] = await Promise.all(['zh','en'].map(lang => reader(browser,pipe,lang)));
    await interactions(zh,en);
    await races(zh,en,pipe.control);
    await Promise.all([zh.inspect(), en.inspect()]);
    await en.page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
    assert.equal(await en.page.locator('.line').count(), 0);
    await en.close();
    const reopened = await reader(browser,pipe,'en');
    assert.deepEqual(await reopened.state(), {...english, index:'1'});
    await reopened.close();
    await longStory(zh,pipe.control);
    await zh.close();
    assert.deepEqual(faults, []);
    console.log('PASS close/reopen, no browser persistence, zero external requests or page errors');
  } finally {
    if (browser) await browser.close();
    await pipe.close();
  }
}

const deadline = setTimeout(() => { throw new Error('Reader lab timed out'); }, 60000);
run().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => clearTimeout(deadline));
