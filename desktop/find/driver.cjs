'use strict';
// The only peer of the offline page is an in-process Flask test client over stdio.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D28, T28, P, CHROME, HOME, TMPDIR} = process.env;
assert.equal(D28, path.resolve(__dirname, '../..'));
assert(TMPDIR.startsWith(T28 + '/work/tmp/find.'));
assert.equal(fs.realpathSync(HOME), path.join(TMPDIR, 'home'));
assert.equal(fs.statSync(HOME).mode & 0o777, 0o700);
const GET = ['/', '/reader.js', '/reader.css', '/shelf.js', '/shelf.css',
  '/catalog?scope=free', '/catalog?scope=task'];
const POST = ['/study', '/check', '/change', '/saved', '/review', '/return'];
const island = 'ielts99_test1_p1', garden = 'ielts98_test1_p2', snow = 'ielts98_test2_p1';
const saved = (pid, id) => '#savedList [data-passage="' + pid + '"][data-id="' + id + '"]';
const line = i => '.line[data-index="' + (i-1) + '"]';
const at = i => line(i) + '[aria-current=true]';
const errors = [];

function connect() {
  const child = spawn(P, ['-IB', path.resolve(__dirname,'../shelf/bridge.py')], {stdio:['pipe','pipe','inherit']});
  const stream = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const closed = new Promise(resolve => child.once('exit', resolve));
  let tail = Promise.resolve();
  const send = packet => {
    tail = tail.then(async () => {
      child.stdin.write(JSON.stringify(packet) + '\n');
      const reply = await stream.next();
      assert(!reply.done);
      return JSON.parse(reply.value);
    });
    return tail;
  };
  return {send, async host(control, ...args) {assert.deepEqual(await send({control,args}), {ok:true});},
    async close() {child.stdin.end(); assert.equal(await closed, 0);}};
}

async function desk(browser, pipe, lang) {
  const origin = 'https://' + lang + '.find.invalid';
  const context = await browser.newContext({offline:true, serviceWorkers:'block', viewport:{width:1280,height:850}});
  const page = await context.newPage();
  page.setDefaultTimeout(6200);
  page.on('pageerror', error => errors.push(String(error)));
  const calls = [];
  let gate;
  function hold(endpoint) {
    let release, arrive;
    const received = new Promise(done => {arrive = done;});
    const wait = new Promise(done => {release = done;});
    gate = {endpoint, arrive, wait};
    return {received, release};
  }
  await context.route('**/*', async route => {
    try {
      const req = route.request(), url = new URL(req.url());
      const target = url.pathname + url.search, method = req.method();
      assert.equal(url.origin, origin);
      assert(method === 'GET' ? GET.includes(target) : method === 'POST' && POST.includes(target));
      assert(!req.headers().cookie && !req.headers().authorization);
      const body = req.postDataJSON();
      assert(!JSON.stringify(body)?.includes('PRIVATE_QUERY'));
      if (body) assert(!('query' in body || 'search' in body || 'sentence' in body || 'account' in body));
      calls.push({target, body});
      const response = await pipe.send({path:target, method, lang, body});
      assert.equal(response.headers['cache-control'],'private, no-store');
      assert(!response.body.includes('PRIVATE_SENTINEL'));
      if (gate?.endpoint === target) {
        const current = gate;
        gate = null;
        current.arrive();
        await current.wait;
      }
      await route.fulfill(response);
    } catch (error) {
      if (!page.isClosed()) errors.push(String(error));
      await route.abort().catch(()=>{});
    }
  });
  const click = s => page.locator(s).click();
  const wait = s => page.locator(s).first().waitFor({state:'visible'});
  const input = text => page.fill('#search',text);
  const press = key => page.keyboard.press(key);
  const text = selector => page.locator(selector).innerText();
  const shot = name => page.screenshot({path:path.join(TMPDIR,lang+'-'+name+'.png'),fullPage:true});
  async function purge() {
    assert.equal(await page.locator('.line,[data-book],[data-passage],#points li,#current button,.quote').count(),0);
    assert.equal(await page.inputValue('#search'),'');
    assert.doesNotMatch(await page.locator('body').textContent(),/PRIVATE_QUERY|Island Library|Snow|low tide|来信|山间夜记|Nights in the Hills/);
  }
  async function clean() {await wait('#retry'); await purge();}
  async function close() {
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async () => [localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]),[0,0,0,0]);
    await context.close();
  }
  await page.goto(origin + '/');
  await wait('#search');
  return {lang, page, click, wait, input, press, text, calls, shot, hold, purge, clean, close};
}

async function layout(d, name) {
  for (const [width,height] of [[1440,960],[1280,850],[1024,768],[820,900],[390,844],[320,680]]) {
    await d.page.setViewportSize({width,height});
    const bad = await d.page.evaluate(() => [...document.querySelectorAll(
      'body,header,footer,section,button,.lookup,.findbar,.paper,.source,.quote,.paging,.intro'
    )].filter(n => n.scrollWidth > n.clientWidth + 1 || n.getBoundingClientRect().right > innerWidth+1)
      .map(n => [n.id || n.className,n.scrollWidth,n.clientWidth]));
    assert.deepEqual(bad, [], d.lang + ' ' + name + ' ' + width + ' ' + JSON.stringify(bad));
    if ([1440,390,320].includes(width)) await d.shot(name+'-'+width);
  }
  await d.page.setViewportSize({width:1280,height:850});
}

async function find(d) {
  const {page,input,press,wait,click,text,calls} = d;
  const start = calls.length;
  for (const [query,n] of [['PRIVATE_QUERY',0],['99',0],['low tide',0],['ielts98_test2_p1',0],
    ['  山 间 夜记 ',3],['leTterS from THE coaST',3],['第2册',3],['2-1',2],
    ['第1套第2篇',2],['Letters',4],['玻璃花园',1],['B2T1P2',1],['Book 2 Set 1 Passage 2',1]]) {
    await input(query);
    assert.equal(await page.locator('#results button').count(),n,query);
    assert.equal(await page.isVisible('#noResults'), n === 0);
  }
  await layout(d,'matches');
  await press('Escape');
  await wait('#stacks');
  assert.equal(await page.inputValue('#search'),'');
  for (const query of ['２－２－１','第2册 第2套 第1篇',' B2 t2 P1 ','雪 中来信','LeTters in THE snow','2-2-1']) {
    await input(query);
    assert.equal(await page.locator('#results button').count(),1);
    assert.match(await text('#results'),/Letters in the Snow/);
  }
  assert(calls.slice(start).every(c => c.target === '/check' && !c.body.index));
  assert(!page.url().includes('2-2-1'));
  await press('Enter');
  await wait(at(1));
  await click('#next');
  await wait(at(2));
  const sentence = await text('#current');
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click('#current [data-word="2"]');
  await wait('#current [aria-pressed=true]');
  await click(line(4));
  await wait(at(4));
  await press('Escape');
  await wait('#results button:focus');
  assert.equal(await page.inputValue('#search'),'2-2-1');
  await click('#clearSearch');
  await wait('#resume');
  assert(await page.isVisible('#search:focus'));
  await click('#passages button');
  await wait(at(4));
  await click('#toShelf');
  await input('1-1-1');
  await press('ArrowDown');
  await wait('#results button:focus');
  await press('Enter');
  await wait(at(1));
  await click('#next');
  await wait(at(2));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click('#toShelf');
  await wait('#results button:focus');
  return sentence;
}

async function review(d,sentence) {
  const {page,input,press,wait,click,text} = d;
  const a = saved(island,'A2'), b = saved(snow,'A2');
  await click('#openSaved');
  await wait(b);
  assert.equal(await page.locator('#savedList button').count(),2);
  assert.equal(await text(b+' .quote'),sentence);
  assert.notEqual(await text(a+' .quote'),sentence);
  assert.match(await text(b+' .source'), d.lang === 'en' ? /Book 2 · Set 2 · Passage 1 · Sentence 2/ : /第 2 册 · 第 2 套 · 第 1 篇 · 第 2 句/);
  await layout(d,'saved');
  const quote = page.locator(b+' .quote');
  await quote.evaluate(n=>{n.textContent='Unbroken'.repeat(450);});
  await page.setViewportSize({width:320,height:680});
  assert(await quote.evaluate(n=>n.scrollWidth<=n.clientWidth+1 && document.body.scrollWidth<=innerWidth));
  await quote.evaluate((n,original)=>{n.textContent=original;},sentence);
  await click(b);
  await wait(at(2));
  assert(await page.isVisible(at(2)+':focus'));
  assert.equal(await text('#current'),sentence);
  await wait('#current [data-word="2"][aria-pressed=true]');
  await press('Escape');
  await wait(b+':focus');
  await press('Escape');
  await wait('#openSaved:focus');
  assert.equal(await page.inputValue('#search'),'1-1-1');
  await input('PRIVATE_QUERY');
  await wait('#noResults');
  await click('#clearSearch');
  assert.match(await text('#resume'),/Island Library/);
  await click('#openSaved');
  await click(b);
  await wait(at(2));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=false]');
  await click('#toShelf');
  await wait(a);
  assert.equal(await page.locator(b).count(),0);
  await click('#closeSaved');
  await wait('#resume');
  assert.match(await text('#resume'),/Letters in the Snow/);
  await click('#resume');
  await wait(at(2));
  await wait('#bookmark[aria-pressed=false]');
  await click('#toShelf');
  await page.setViewportSize({width:1280,height:850});
}

async function revoke(zh,en,host) {
  const a=saved(island,'A2');
  await zh.input('雪中来信');
  await zh.press('Enter');
  await zh.wait(at(2));
  const returning = zh.hold('/return');
  await zh.click('#toShelf');
  await returning.received;
  await host('login','zh','b');
  returning.release();
  await zh.clean();
  await host('login','zh','a');
  await zh.click('#retry');
  await zh.wait('#search');
  assert.equal(await zh.page.inputValue('#search'),'');
  await zh.input('PRIVATE_QUERY');
  const late = zh.hold('/saved');
  await zh.click('#openSaved');
  await late.received;
  await host('login','zh','b');
  late.release();
  await zh.clean();
  await zh.click('#retry');
  await zh.click('#openSaved');
  await zh.wait('#savedEmpty');
  await en.click('#openSaved');
  await en.wait(a);
  await host('login','zh','a');
  await zh.clean();
  await zh.click('#retry');
  await zh.input('PRIVATE_QUERY');
  const switched=zh.hold('/saved');
  await zh.click('#openSaved');
  await switched.received;
  await zh.click('#task');
  await zh.wait('#search');
  switched.release();
  await zh.input('雪中来信');
  await zh.wait('#noResults');
  await zh.click('#openSaved');
  await zh.wait('#savedEmpty');
  await zh.click('#closeSaved');
  await zh.click('#clearSearch');
  await zh.click('#passages button');
  await zh.wait(at(1));
  await zh.click('#bookmark');
  await zh.wait('#bookmark[aria-pressed=true]');
  await zh.click('#toShelf');
  await zh.click('#openSaved');
  await zh.wait(saved(island,'A1'));
  await host('publish','translation');
  await en.clean();
  await zh.click(saved(island,'A1'));
  await zh.wait(at(1));
  await zh.wait('#bookmark[aria-pressed=true]');
  await en.click('#retry');
  await en.click('#openSaved');
  await en.wait('#savedEmpty');
  await host('publish','original');
  await en.clean();
  await en.click('#retry');
  await en.click('#openSaved');
  const open=en.hold('/review');
  await en.click(a);
  await open.received;
  await host('permit','a','en','free',island,false);
  open.release();
  await en.clean();
  for (const pid of ['ielts99_test1_p2','ielts99_test2_p1','ielts98_test1_p1',snow]) {
    await host('permit','a','en','free',pid,false);
  }
  await en.click('#retry');
  await en.wait('#search');
  assert.equal(await en.page.locator('#passages button').getAttribute('data-passage'),garden);
  assert.match(await en.text('.caption'), /02/);
  assert.equal(await en.text('.ordinal'),'02');
  await en.input('B2 T1 P2');
  await en.wait('#results button');
  await en.input('Glass Garden');
  await en.wait('#results button');
  await en.input('Island');
  await en.wait('#noResults');
  await en.input('PRIVATE_QUERY');
  await host('exam','a',true);
  await Promise.all([zh.clean(),en.clean()]);
  await host('exam','a',false);
}

async function long(d, host) {
  const {page,click,wait,press,input} = d;
  await host('publish','long');
  await click('#free');
  await input('1-1-1');
  await press('Enter');
  await wait('main.long');
  for (const i of [80,50,12,13,14,15,16]) {
    await click(line(i));
    await wait(at(i));
    await click('#bookmark');
    await wait('#bookmark[aria-pressed=true]');
  }
  await click(line(3));
  await wait(at(3));
  await click('#toShelf');
  await click('#openSaved');
  await wait('#savedNext:enabled');
  await layout(d,'multiple');
  await click('#savedNext');
  const last=saved(island,'T4');
  await wait(last);
  for (const [width,height] of [[1280,850],[390,844]]) {
    await page.setViewportSize({width,height});
    await click(last);
    await wait(at(80));
    await page.waitForFunction(()=>{
      const box = selector=>document.querySelector(selector).getBoundingClientRect();
      const row=box('.line[aria-current=true]'), list=box('#lines');
      return row.top>=Math.max(0,list.top)-1 && row.bottom<=Math.min(innerHeight,list.bottom)+1;
    });
    await d.shot('last-'+width);
    await press('Escape');
    await wait(last+':focus');
  }
  await click(last);
  await wait(at(80));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=false]');
  await click('#toShelf');
  await wait('#savedList button');
  assert.equal(await page.locator('#savedList button').count(),6);
  assert(await page.isHidden('#savedNext'));
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  await d.purge();
  await page.reload();
  await input('PRIVATE_QUERY');
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  await d.purge();
}

async function run() {
  const pipe = connect();
  let browser;
  try {
    browser = await chromium.launch({executablePath:CHROME, headless:true, chromiumSandbox:true,
      args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
        '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
    console.log('Chromium', browser.version(), 'private captures',TMPDIR);
    const desks = await Promise.all(['zh','en'].map(lang=>desk(browser,pipe,lang)));
    const sentences = await Promise.all(desks.map(find));
    console.log('PASS both catalogs, local aliases, stable numbers, no body hits, Enter, Escape and focus');
    await Promise.all(desks.map((d,i)=>review(d,sentences[i])));
    console.log('PASS both collections, six widths, long word, same IDs, return, remove and resume');
    await revoke(...desks,pipe.host);
    console.log('PASS delayed return, list and sentence, swap, other scope, pinned edition, grants and exam');
    await long(desks[0],pipe.host);
    console.log('PASS 80 sentences, pagination, end of list, last-page removal, desktop, phone and pagehide');
    await Promise.all(desks.map(d=>d.close()));
    assert.deepEqual(errors,[]);
    console.log('PASS zero external requests, no browser storage, original images unmodified on bridge exit');
  } finally {
    if (browser) await browser.close();
    await pipe.close();
  }
}
const deadline=setTimeout(()=>{throw new Error('Offline find tests timed out');},90000);
run().catch(e=>{console.error(e);console.error(errors);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
