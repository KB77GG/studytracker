'use strict';
const assert = require('node:assert/strict');
const {execFileSync,spawn} = require('node:child_process');
const {realpathSync,statSync} = require('node:fs');
const {join,resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,CHROME,TMPDIR,HOME,D40,T40} = process.env;
assert.equal(resolve(__dirname,'../..'), D40);
assert(TMPDIR.startsWith(T40+'/work/tmp/verify-taskcare.'));
assert.equal(realpathSync(HOME), join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777, 0o700);

const device = (...args) => execFileSync(P,['-IB',join(__dirname,'../retain/device.py'),...args],{encoding:'utf8'}).trim();
const line = n => '.line[data-index="'+(n-1)+'"]';
const here = n => line(n)+'[aria-current=true]';
const state = kind => '#record-care[data-state='+kind+']';
const saved = '#saveStatus[data-state=saved]';
const unsaved = '#failure[open][data-state=unsaved]';
const uncertain = '#failure[open][data-state=uncertain]';
const last = '#taskList .taskRow:nth-child(9)';
const star = '#bookmark[aria-pressed=true]';
const marked = '#current [data-word="33"]';
const api = /^\/(?:login|logout|change|study|check|return|review|retain|marks|saved|locate|context)$/;
const read = /^\/(?:entry|catalog\?scope=(?:free|task)|(?:reader|shelf|marks|notes|contexts|resume|retain|taskdesk|taskreview|taskresume|taskcare)\.(?:css|js))?$/;

function host(key) {
  const child = spawn(P,['-IB',join(__dirname,'bridge.py'),key],{stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const exit = new Promise(resolve => child.once('exit',resolve));
  let queue = Promise.resolve();
  return {
    send(packet) {
      return queue = queue.then(async () => {
        child.stdin.write(JSON.stringify(packet)+'\n');
        const reply = await lines.next();
        assert(!reply.done);
        return JSON.parse(reply.value);
      });
    },
    async stop() {
      await queue.finally(()=>child.stdin.end());
      assert.equal(await exit,0);
    }
  };
}

async function run(browser, lang, width, height) {
  const key = device('create');
  const lab = host(key);
  const origin = 'https://'+lang+'.care.invalid';
  const context = await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false,viewport:{width,height}});
  const page = await context.newPage();
  const errors = [], changes = [], calls = [];
  const prefix = lang+'-'+width+'-';
  const shot = name => page.screenshot({path:join(TMPDIR,prefix+name+'.png')});
  const control = async (control,...args) => assert.deepEqual(await lab.send({control,args}), {ok:true});
  const fault = name => control('fault',lang,name);
  const fail = enabled => control('fail',lang,enabled);
  const click = selector => page.locator(selector).click();
  const wait = selector => page.locator(selector).waitFor({state:'visible'});
  const enter = selector => page.press(selector,'Enter');
  const text = selector => page.innerText(selector);
  const hidden = async selector => assert(!await page.isVisible(selector),selector);
  const fit = async (...selectors) => {
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    for (const selector of selectors) {
      assert(await page.locator(selector).evaluate(node=>{
        const {top,bottom,left,right} = node.getBoundingClientRect();
        return top>=-1 && bottom<=innerHeight+1 && left>=-1 && right<=innerWidth+1 &&
          node.contains(document.elementFromPoint((left+right)/2,(top+bottom)/2));
      }),selector+' clipped');
    }
  };
  const guest = async () => {
    await wait('#loginA');
    assert(!/Lantern Pier|On her first morning/.test(await page.content()));
    assert.equal(await page.locator('dialog[open],.line,.taskRow,.reviewRow,[data-passage]').count(),0);
    for (const q of ['#failureTitle','#failureText','#care-message','#taskResume','#student']) {
      assert.equal(await page.textContent(q),'');
    }
    assert.equal(await page.inputValue('#search'),'');
  };
  const check = async kind => {
    await enter('#care-check');
    await wait(state(kind));
  };
  const notes = async n => {
    if (width===320 && !await page.isVisible('#bookmark')) await click(here(n));
    await wait('#bookmark');
  };
  const edit = async (selector,result) => {
    await click(selector);
    await page.locator(result).waitFor({state:'attached'});
    await wait(saved);
  };
  let intercept, loseBeforeWrite = false;
  const once = (when,apply) => { assert(!intercept); intercept = {when,apply}; };
  async function holdWrite(start, during) {
    let release, arrived;
    const waiting = new Promise(resolve=>release=resolve);
    const captured = new Promise(resolve=>arrived=resolve);
    once(path=>path==='/change', async()=>{ arrived(); await waiting; });
    await start();
    await captured;
    try { await during(); } finally { release(); }
  }
  const arrow = () => page.keyboard.press('ArrowDown');
  page.setDefaultTimeout(6500);
  page.on('pageerror',error=>errors.push(error.message));
  await context.route('**/*',async route=>{
    try {
      const req = route.request(), url = new URL(req.url());
      const path = url.pathname+url.search, method = req.method(), body = req.postDataJSON();
      assert.equal(url.origin,origin);
      assert(method==='GET' ? read.test(path) : method==='POST' && api.test(path),path);
      const headers = req.headers(), session = headers['x-rehearsal'];
      assert(!headers.cookie && !headers.authorization);
      const packet = {lang,method,path,body,headers:session?{'X-Rehearsal':session}:{}};
      calls.push(path);
      if (loseBeforeWrite && path==='/change') {
        loseBeforeWrite = false;
        return route.abort();
      }
      const reply = await lab.send(packet);
      assert.equal(reply.headers['cache-control'],'private, no-store');
      if (path==='/change') changes.push([body.action,reply.status]);
      if (intercept?.when(path,body)) {
        const {apply} = intercept;
        intercept = null;
        if (await apply(reply)==='lost') return route.abort();
      }
      await route.fulfill(reply);
    } catch(error) {
      if (!page.isClosed()) errors.push(String(error));
      await route.abort().catch(()=>{});
    }
  });
  try {
    await page.goto(origin);
    await guest();
    await enter('#loginA');
    await wait('#startReading');
    await hidden('#record-care');
    if (width===844) {
      await click('#keepRecords');
      await wait('#retention[data-kept=true]');
    }
    await click('#startReading');
    await edit(line(7),here(7));
    await notes(7);
    await edit('#bookmark',star);
    await click('#task');
    await click('.taskRow:first-child');
    await wait(here(1));
    await holdWrite(arrow, async()=>{ await arrow(); await arrow(); });
    await page.locator(here(4)).waitFor({state:'attached'});
    await wait(saved);
    await notes(4);
    const first = changes.length;
    await holdWrite(()=>click('#bookmark'), ()=>click('#bookmark'));
    await wait(star);
    await wait(saved);
    assert.equal(changes.length,first+1);
    loseBeforeWrite = true;
    await click('#bookmark');
    await wait(uncertain);
    await enter('#retrySave');
    await wait('#bookmark[aria-pressed=false]');
    await wait(saved);
    assert.equal(changes.length,first+2);
    if (width===320) await page.keyboard.press('Escape');
    await click('#toShelf');
    await click(last);
    await wait(here(1));
    await fail(true);
    await holdWrite(()=>click(line(16)), async()=>{ await arrow(); await arrow(); });
    await wait(unsaved);
    await fit('#failureText','#retrySave','#discardExit');
    assert.match(await text('#failureText'),lang==='zh'?/第 16 句.*位置/:/Sentence 16.*position/);
    assert.match(await text('#failureText'),width===320?/临时|Temporary/:/设备|device/);
    await shot('rollback');
    await page.keyboard.press('Escape');
    await page.keyboard.press('ArrowDown');
    assert(await page.evaluate(()=>window.SageShelf.back()));
    await page.goBack();
    await wait(unsaved+' #retrySave:focus');
    await enter('#retrySave');
    await wait(unsaved+' #retrySave:focus');
    await fail(false);
    once((path,b)=>path==='/check' && b.revision===0 && changes.at(-1)[1]===200,()=> 'lost');
    await enter('#retrySave');
    await wait(uncertain);
    await fit('#failureText','#retrySave','#discardExit');
    await shot('uncertain');
    const afterWrite = changes.length;
    await fault('read');
    await enter('#retrySave');
    await wait(uncertain);
    await page.waitForTimeout(1440);
    await wait(uncertain);
    await fault('restore');
    await enter('#retrySave');
    await wait(saved);
    assert.equal(changes.length,afterWrite);
    await notes(16);
    assert.equal(changes.length,first+5);
    once(path=>path==='/change',()=> 'lost');
    await click(marked);
    await wait(uncertain);
    assert.match(await text('#failureText'),/34/);
    await enter('#retrySave');
    await wait(marked+'[aria-pressed=true]:focus');
    assert.equal(changes.filter(([name])=>name==='mark').length,1);
    await edit('#bookmark',star);
    if (width===320) await page.keyboard.press('Escape');
    await click('#taskSaved');
    await wait('.reviewRow');
    await enter('.reviewRow');
    await wait('.reviewLine[aria-current=true]');
    await page.keyboard.press('Escape');
    await wait('.reviewRow:focus');
    await page.keyboard.press('Escape');
    await wait('#taskSaved:focus');
    await click('#free');
    await wait('#taskResume');
    const baseline = changes.length;
    await click('#covers [data-book="cambridge-18"]');
    await click('#tests [data-test="2"]');
    await page.fill('#search','C12T5');
    await wait('#results button');
    await fault('read');
    await wait(state('busy')+' #care-check');
    await fit('#care-message','#care-check');
    await hidden('#shelf');
    await shot('blocked');
    await check('busy');
    await fault('restore');
    await check('ok');
    await wait('#search:focus');
    assert.equal(await page.inputValue('#search'),'C12T5');
    await wait('#results button');
    await page.keyboard.press('Escape');
    await wait('#tests [data-test="2"][aria-pressed=true]');
    await fault('free');
    await wait(state('local'));
    await hidden('#clearRecords');
    await hidden('#resume');
    await wait('#taskResume');
    await page.evaluate(()=>scrollTo(0,0));
    await fit('#care-check','#taskResume');
    await shot('local');
    await check('local');
    await wait('#care-check:focus');
    await fault('restore');
    await check('ok');
    await wait('#resume');
    await wait('#tests [data-test="2"][aria-pressed=true]');
    await click('#taskResume');
    await wait(here(16));
    await fault('busy');
    await click('#toShelf');
    await wait(state('busy'));
    await wait('#resume');
    await hidden('#taskResume');
    await fault('restore');
    await check('ok');
    await wait('#taskResume:focus');
    await fault('order');
    await wait(state('order'));
    await hidden('#taskResume');
    await wait('#resume');
    await fit('#care-check','#resume');
    await shot('order');
    await fault('restore');
    await check('ok');
    await wait('#taskResume');
    await fault('task');
    await click('#task');
    await wait(state('local'));
    assert.equal(await page.locator('.taskRow').count(),8);
    await fit('#care-check');
    await shot('task');
    await fault('restore');
    await check('ok');
    await wait(last);
    assert.match(await text(last),/16/);
    assert.equal(changes.length,baseline);
    await click('#free');
    await click('#openSaved');
    await click('#savedList button');
    await notes(7);
    await fail(true);
    await click('#bookmark');
    await wait(unsaved);
    assert.match(await text('#failureText'),lang==='zh'?/第 7 句.*取消收藏/:/Sentence 7.*Remove bookmark/);
    await fail(false);
    await enter('#retrySave');
    await wait('#bookmark[aria-pressed=false]:focus');
    if (width===320) await page.keyboard.press('Escape');
    await click('#toShelf');
    await wait('#closeSaved');
    await click('#closeSaved');
    await click('#taskResume');
    await notes(16);
    await fail(true);
    await click('#bookmark');
    await wait(unsaved);
    await control('assignment',102,'cancelled');
    await wait('#retry');
    await hidden('#failure');
    assert.equal(await page.textContent('#failureText'),'');
    await fail(false);
    await click('#free');
    await wait('#resume');
    await hidden('#record-care');
    await hidden('#taskResume');
    await fault('read');
    await wait('#care-check');
    await fault('restore');
    let release, started;
    const held = new Promise(resolve=>release=resolve), pending = new Promise(resolve=>started=resolve);
    once(path=>path==='/catalog?scope=free',async()=>{started();await held;});
    await click('#care-check');
    await pending;
    await click('#logout');
    await guest();
    await enter('#loginB');
    await wait('#startReading');
    release();
    await page.waitForTimeout(100);
    await hidden('#taskResume');
    await hidden('#record-care');
    await control('exam','b',true);
    await guest();
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async()=>[history.state,localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]),[null,0,0,0,0]);
    assert.deepEqual(errors,[]);
    assert.equal(intercept,null);
    console.log('PASS',prefix,'writes',changes.length,'requests',calls.length);
  } catch(error) {
    console.error(prefix,errors,changes,calls.slice(-8), (await page.innerText('body')).slice(0,300));
    await shot('failure');
    throw error;
  } finally {
    await context.close();
    await lab.stop();
    device('destroy',key);
  }
}

async function main() {
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),TMPDIR);
  try {
    for (const lang of ['zh','en']) {
      for (const [width,height] of [[320,490],[844,390]]) await run(browser,lang,width,height);
    }
  } finally {
    await browser.close();
  }
}
const timeout=setTimeout(()=>{ throw new Error('Offline test timed out'); },165000);
main().catch(error=>{console.error(error); process.exitCode=1;}).finally(()=>clearTimeout(timeout));
