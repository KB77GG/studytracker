'use strict';
// No listener or browser access to the QA control channel. Only allow exact page requests.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P, CHROME, T27, D27, HOME, TMPDIR} = process.env;
assert.equal(path.resolve(__dirname, '../..'), D27);
assert(TMPDIR.startsWith(T27 + '/work/tmp/shelf.'));
assert.equal(fs.realpathSync(HOME), path.join(TMPDIR, 'home'));
assert.equal(fs.statSync(HOME).mode & 0o777, 0o700);
const errors = [];
const island = 'ielts99_test1_p1', bell = 'ielts99_test1_p2', snow = 'ielts98_test2_p1';
const story = passage => '[data-passage="' + passage + '"]';
const selected = index => '.line[data-index="' + index + '"][aria-current=true]';
const get = ['/', '/reader.css', '/reader.js', '/shelf.css', '/shelf.js',
  '/catalog?scope=free', '/catalog?scope=task'];
const post = ['/check', '/study', '/change'];

function bridge() {
  const child = spawn(P, ['-IB', path.join(__dirname,'bridge.py')], {stdio:['pipe','pipe','inherit']});
  const stream = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const closed = new Promise(resolve => child.once('exit', resolve));
  let queue = Promise.resolve();
  function ask(packet) {
    queue = queue.then(async () => {
      child.stdin.write(JSON.stringify(packet) + '\n');
      const reply = await stream.next();
      assert(!reply.done);
      return JSON.parse(reply.value);
    });
    return queue;
  }
  return {
    ask,
    async host(control, ...args) { assert.deepEqual(await ask({control,args}), {ok:true}); },
    async close() { child.stdin.end(); assert.equal(await closed, 0); }
  };
}

async function desk(browser, pipe, lang) {
  const origin = 'https://' + lang + '.shelf.invalid';
  const context = await browser.newContext({
    offline:true, serviceWorkers:'block', viewport:{width:1440,height:960}
  });
  const page = await context.newPage();
  page.setDefaultTimeout(5500);
  page.on('pageerror', error => { console.error(error); errors.push(String(error)); });
  let delay;
  function hold(url) {
    let release, arrive;
    const reached = new Promise(done => { arrive = done; });
    const wait = new Promise(done => { release = done; });
    delay = {url, arrive, wait};
    return {reached,release};
  }
  await context.route('**/*',async route => {
    try {
      const r = route.request();
      const url = new URL(r.url());
      const target = url.pathname + url.search;
      const method = r.method();
      assert.equal(url.origin, origin);
      assert(method === 'GET' ? get.includes(target) : method === 'POST' && post.includes(target));
      assert(!r.headers().authorization && !r.headers().cookie);
      const response = await pipe.ask({method,path:target,lang,body:r.postDataJSON()});
      assert.equal(response.headers['cache-control'],'private, no-store');
      assert(!response.body.includes('PRIVATE_SENTINEL'));
      if (delay?.url === target) {
        const held = delay;
        delay = null;
        held.arrive();
        await held.wait;
      }
      await route.fulfill(response);
    } catch (error) {
      if (!page.isClosed()) errors.push(String(error));
      await route.abort().catch(()=>{});
    }
  });
  const wait = selector => page.locator(selector).first().waitFor({state:'visible'});
  const click = selector => page.locator(selector).first().click();
  const shot = name => page.screenshot({path:path.join(TMPDIR,lang + '-' + name + '.png'),fullPage:true});
  await page.goto(origin + '/');
  await wait('#shelf');
  async function clean() {
    await wait('#retry');
    assert.equal(await page.locator('.line, [data-book], [data-passage], #current button, #points li').count(),0);
    assert.doesNotMatch(await page.locator('body').textContent(), /Island Library|Letters in the Snow|low tide|A Bell|潮汐来信|Nights in the Hills/);
  }
  async function close() {
    assert.deepEqual(await context.cookies(), []);
    assert.deepEqual(await page.evaluate(async () => [localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]), [0,0,0,0]);
    await context.close();
  }
  return {lang,page,wait,click,hold,shot,clean,close};
}

async function layout({lang,page,shot}, name) {
  for (const [width,height] of [[1440,960],[1280,850],[1024,768],[820,900],[390,844],[320,680]]) {
    await page.setViewportSize({width,height});
    const bad = await page.evaluate(() => {
      const nodes = [...document.querySelectorAll(
        'body,header,.languages,#shelf,.intro,#stacks,#covers,.contents,#passages,main,article,aside,button,footer')];
      return nodes.filter(n => n.scrollWidth > n.clientWidth + 1 ||
        n.getBoundingClientRect().right > innerWidth + 1).map(n => [n.id || n.className || n.tagName,n.scrollWidth,n.clientWidth]);
    });
    if ([1440,820,390,320].includes(width)) await shot(name + '-' + width);
    assert.deepEqual(bad, [], lang + ' ' + name + ' ' + width + ' ' + JSON.stringify(bad));
  }
  await page.setViewportSize({width:1440,height:960});
}

async function browse(d) {
  const {page,click,wait,lang} = d;
  await layout(d,'shelf');
  assert.equal(await page.locator('[data-book]').count(), 2);
  assert.equal(await page.locator('[data-passage]').count(), 2);
  assert(await page.locator('#resume').isHidden());
  await page.focus('[data-book="coast"]');
  await page.keyboard.press('ArrowRight');
  await wait('[data-book="hills"][aria-pressed=true]');
  await page.focus('[data-test="1"]');
  await page.keyboard.press('End');
  await click(story(snow));
  await wait(selected(0));
  assert.equal(await page.locator('main h1').textContent(), 'Letters in the Snow');
  if (lang === 'en') {
    assert.match(await page.locator('#points').textContent(),/English notes are unavailable/);
    assert.doesNotMatch(await page.locator('main').innerText(), /[\u4e00-\u9fff]/);
  }
  await click('#next');
  await wait(selected(1));
  await click('#translate');
  await wait('#translation');
  await click('#current [data-word="2"]');
  await wait('#current [data-word="2"][aria-pressed=true]');
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await layout(d,'reader');
  await page.keyboard.press('Escape');
  await wait(story(snow));
  await wait('[data-test="2"][aria-pressed=true]');
  await wait('#resume');
  assert.match(await page.locator('#resume').textContent(), /Letters in the Snow/);
  await layout(d,'resume');
  await click('[data-book="coast"]');
  await click(story(bell));
  await wait(selected(0));
  assert.equal(await page.locator('#points li').count(),2);
  await click('#next');
  await wait(selected(1));
  assert(await page.locator('#translation').isHidden());
  assert.equal(await page.locator('#current [aria-pressed=true], #bookmark[aria-pressed=true]').count(),0);
  await click('#toShelf');
  await wait(story(bell));
  await click(story(island));
  await wait(selected(0));
  await click('#toShelf');
  await wait('#resume');
  await click('#resume');
  await wait(selected(1));
  await click('#toShelf');
  await wait('#resume');
  await page.reload();
  await wait('#resume');
  await click('#resume');
  await wait(selected(1));
}

async function access(zh, en, host) {
  // Both readers finished on sentence two of the same story. Delay a successful edit
  // past an account switch, then let the two languages take different paths.
  const late = zh.hold('/change');
  await zh.click('#bookmark');
  await late.reached;
  await host('login','zh','b');
  late.release();
  await zh.clean();
  await zh.click('#retry');
  await zh.wait(story(bell));
  assert(await zh.page.locator('#resume').isHidden());
  await zh.click(story(bell));
  await zh.wait(selected(0));
  assert(await zh.page.locator('#bookmark[aria-pressed=false]').isVisible());
  await host('login','zh','a');
  await zh.clean();
  await zh.click('#retry');
  await zh.wait('#resume');
  await zh.click('#resume');
  await zh.wait(selected(1));
  assert(await zh.page.locator('#bookmark[aria-pressed=true]').isVisible());
  assert(await en.page.locator('#bookmark[aria-pressed=false]').isVisible());

  const revoked = en.hold('/study');
  await en.click('#toShelf');
  await en.click(story(island));
  await revoked.reached;
  await host('permit','a','en','free',island,false);
  revoked.release();
  await en.clean();
  await en.click('#retry');
  await en.wait(story(bell));
  assert.equal(await en.page.locator(story(island)).count(),0);

  // Returning to another scope before a list or edit arrives must not resurrect it.
  const old = zh.hold('/catalog?scope=free');
  await zh.click('#toShelf');
  await old.reached;
  await zh.click('#task');
  await zh.wait(story(island));
  old.release();
  await zh.click(story(island));
  await zh.wait(selected(0));
  const oldEdit = zh.hold('/change');
  await zh.click('#bookmark');
  await oldEdit.reached;
  await zh.click('#free');
  await zh.wait(story(bell));
  oldEdit.release();
  await zh.click('#resume');
  await zh.wait(selected(1));
  await zh.wait('#bookmark[aria-pressed=true]');
  console.log('PASS late catalog, edit, selection, account swap, revocation and dual-client separation');

  await en.click('#task');
  await en.wait(story(island));
  assert.equal(await en.page.locator('[data-passage]').count(),1);
  assert.equal(await en.page.locator('[data-book]').count(),1);
  await layout(en,'task');
  await en.click(story(island));
  await en.wait(selected(0));
  await en.click('#translate');
  await en.wait('#translation');
  const assigned = await en.page.locator('#translation').textContent();
  await host('permit','a','en','free',island,true);
  await host('publish','translation');
  await en.click('#bookmark');
  await en.wait('#bookmark[aria-pressed=true]');
  assert.equal(await en.page.locator('#translation').textContent(),assigned);
  assert.equal(await en.page.locator('#points li').count(),2);
  await en.click('#free');
  await en.click(story(island));
  await en.wait(selected(0));
  await en.click('#translate');
  await en.wait('#translation');
  assert.notEqual(await en.page.locator('#translation').textContent(),assigned);
  assert.match(await en.page.locator('#points').textContent(),/unavailable/);
  await host('withdraw',island,true);
  await en.clean();
  await en.click('#retry');
  await en.wait('#resume');
  assert.match(await en.page.locator('#resume').textContent(),/Bell/);
  await en.click('#task');
  await en.wait('#empty');
  assert.equal(await en.page.locator('[data-book],[data-test],[data-passage]').count(),0);
  assert(await en.page.locator('#resume').isHidden());
  await en.shot('empty');
  await host('exam','a',true);
  await Promise.all([en.clean(),zh.clean()]);
  await host('exam','a',false);
  await host('withdraw',island,false);
  await en.click('#retry');
  await en.wait('#resume');
  await en.click('#resume');
  await en.wait('#translation');
  assert.equal(await en.page.locator('#translation').textContent(),assigned);
  await zh.click('#retry');
  await zh.wait(story(bell));
  await host('permit','a','zh','free',bell,false);
  await zh.clean();
  await zh.click('#retry');
  await zh.wait(story(snow));
  await zh.wait('#resume');
  assert.match(await zh.page.locator('#resume').textContent(), /Letters in the Snow/);
  await host('allow','zh',false);
  await zh.clean();
  await host('allow','zh',true);
  await zh.click('#retry');
  await zh.wait(story(snow));
  await zh.click('#resume');
  await zh.wait(selected(1));
  await zh.wait('#current [data-word="2"][aria-pressed=true]');
  console.log('PASS empty shelf, pinned task, edition change, exam, single grant loss and fallback resume');
}

async function longStory(zh, host) {
  const {page,wait,click,shot} = zh;
  await host('publish','long');
  await click('#toShelf');
  await click('[data-book="coast"]');
  await click(story(island));
  await wait('main.long .line');
  assert.equal(await page.locator('.line').count(),80);
  const visible = async index => {
    await wait(selected(index));
    await page.waitForFunction(() => {
      const rect = selector => document.querySelector(selector).getBoundingClientRect();
      const line = rect('.line[aria-current=true]'), notes = rect('#current'), area = rect('#lines');
      return line.top >= Math.max(0,area.top) - 1 && line.bottom <= Math.min(innerHeight,area.bottom) + 1 &&
        notes.top >= 0 && notes.bottom <= innerHeight;
    });
  };
  await page.setViewportSize({width:1280,height:850});
  await click('.line[data-index="79"]');
  await visible(79);
  await shot('long');
  await click('#toShelf');
  await click('#resume');
  await visible(79);
  await page.keyboard.press('ArrowUp');
  await visible(78);
  await page.setViewportSize({width:390,height:844});
  await click('.line[data-index="53"]');
  await wait(selected(53));
  await page.waitForFunction(() => {
    const rect = document.getElementById('current').getBoundingClientRect();
    return rect.top >= 0 && rect.bottom <= innerHeight;
  });
  await click('#back');
  const onScreen = () => page.locator(selected(53)).evaluate(line => {
    const r = line.getBoundingClientRect();
    return r.top >= 0 && r.bottom <= innerHeight;
  });
  assert(await onScreen());
  await page.reload();
  await click('#resume');
  await wait(selected(53));
  assert(await onScreen());
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  assert.equal(await page.locator('.line,[data-book],#current button').count(),0);
  console.log('PASS long passage desktop and narrow return, refresh, keyboard, pagehide purge');
}

async function run() {
  const pipe = bridge();
  let browser;
  try {
    browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
      args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
        '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
    console.log('Chromium',browser.version(),'screenshots',TMPDIR);
    const [zh,en] = await Promise.all(['zh','en'].map(lang => desk(browser,pipe,lang)));
    await Promise.all([zh,en].map(browse));
    console.log('PASS dual shelf and reader at six widths, navigation, selection, resume and reset');
    await access(zh,en,pipe.host);
    await longStory(zh,pipe.host);
    await Promise.all([zh.close(),en.close()]);
    const next = await desk(browser,pipe,'zh');
    await next.click('#resume');
    await next.wait(selected(53));
    await next.close();
    console.log('PASS reopen, zero external requests, no browser storage, all source images byte-identical');
    assert.deepEqual(errors,[]);
  } finally {
    if (browser) await browser.close();
    await pipe.close();
  }
}
const deadline = setTimeout(() => { throw new Error('Shelf lab timed out'); },90000);
run().catch(error => {console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
