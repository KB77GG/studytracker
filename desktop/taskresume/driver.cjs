'use strict';
const assert = require('node:assert/strict');
const {spawn,execFileSync} = require('node:child_process');
const {join,resolve} = require('node:path');
const {realpathSync,statSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D38,T38,P,CHROME,TMPDIR,HOME} = process.env;
assert.equal(D38,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T38+'/work/tmp/verify-taskresume.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,490],[360,640],[390,690],[820,700],[844,390],[1024,720],[1280,800],[1440,900]];
const line = n => '.line[data-index="'+(n-1)+'"]';
const current = n => line(n)+'[aria-current=true]';
const star = '#bookmark[aria-pressed=true]';
const word = '#current [data-word="33"]';
const saved = '#saveStatus[data-state="saved"]';
const get = /^\/(?:$|entry$|(?:shelf|reader|marks|contexts|notes|resume|retain|taskdesk|taskreview|taskresume)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
const post = /^\/(?:login|logout|check|study|marks|locate|context|saved|return|review|change|retain)$/;

function pipe(script,...args) {
  const proc = spawn(P,['-IB',join(__dirname,script),...args],{stdio:['pipe','pipe','inherit']});
  const exit = new Promise(done => proc.once('exit',done));
  const lines = createInterface({input:proc.stdout})[Symbol.asyncIterator]();
  const next = async () => {
    const reply = await lines.next();
    assert(!reply.done);
    return reply.value;
  };
  let queue = Promise.resolve();
  return {next,pid:proc.pid,send(packet) {
    return queue = queue.then(async () => {
      proc.stdin.write(JSON.stringify(packet)+'\n');
      return JSON.parse(await next());
    });
  }, async stop() {
    await queue.finally(()=>proc.stdin.end());
    assert.equal(await exit,0);
  }};
}

async function fixture(browser,lang,key,test) {
  const child = pipe('bridge.py',key);
  const context = await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false,
    viewport:{width:1024,height:720}});
  const page = await context.newPage();
  if (test===fallback) await page.addInitScript(()=>Object.defineProperty(window,'navigation',{value:undefined}));
  const origin = 'https://'+lang+'.taskresume.invalid';
  const errors = [], edits = [], requests = [];
  let hook;
  const once = (path,fn) => { hook = {path,fn}; };
  const host = async (control,...args) => assert.deepEqual(await child.send({control,args}),{ok:true});
  const click = q => page.locator(q).click();
  const wait = q => page.locator(q).waitFor({state:'visible'});
  const attached = q => page.locator(q).waitFor({state:'attached'});
  const shot = name => page.screenshot({path:join(TMPDIR,lang+'-'+name+'.png')});
  const esc = () => page.keyboard.press('Escape');
  const back = async () => assert(await page.evaluate(()=>window.SageShelf.back()));
  const guest = async () => {
    await wait('#loginA');
    assert.doesNotMatch(await page.content(),/Lantern Pier|灯塔码头|On her first morning/);
    assert.equal(await page.locator('.line,[data-passage],#current button,.quote,.pending,.taskRow,.reviewRow,.reviewLine').count(),0);
    assert.equal(await page.inputValue('#search'),'');
    assert.equal(await page.inputValue('#reviewFind'),'');
    assert.equal((await page.textContent('#taskReview')).trim(),'');
    assert.equal(await page.locator('[data-kept],dialog[open]').count(),0);
    for (const id of ['student','saveStatus','retention','clearDialog','guidance','toShelf','taskResume']) {
      assert.equal((await page.textContent('#'+id)).trim(),'');
    }
    await fit(page,'#loginA','#loginB');
  };
  const login = async (user='A',where='#startReading') => {
    await guest();
    await page.press('#login'+user,'Enter');
    await wait(where);
    assert.equal(await page.innerText('#student'),lang==='en'?'Student '+user:user==='A'?'学员甲':'学员乙');
    assert.match(await page.innerText('#private'),/退出账号不会清除|Signing out keeps/);
    await fit(page,'#student','#logout',where);
  };
  const act = async (button,after) => {
    await click(button);
    await attached(after);
    await wait(saved);
  };
  page.setDefaultTimeout(5200);
  page.on('pageerror',error=>errors.push(error.message));
  await context.route('**/*',async route=>{
    try {
      const req = route.request(), url = new URL(req.url()), method = req.method();
      const path = url.pathname+url.search, body = req.postDataJSON();
      assert.equal(url.origin,origin);
      assert(method==='GET' ? get.test(path) : method==='POST' && post.test(path),path);
      requests.push(path);
      const headers = req.headers(), session = headers['x-rehearsal'];
      assert(!headers.cookie && !headers.authorization);
      if (path.startsWith('/catalog') || (method==='POST' && path!=='/login')) assert(session);
      const reply = await child.send({lang,path,method,body,headers:session?{'X-Rehearsal':session}:{}});
      assert.equal(reply.headers['cache-control'],'private, no-store');
      assert(!reply.body.includes('PRIVATE_SENTINEL'));
      if (path==='/change' && reply.status===200) edits.push(body.action);
      if (path==='/check' && body.revision===undefined) assert(!reply.body.includes('"receipt"'));
      if (path===hook?.path) {
        const apply = hook.fn;
        hook = null;
        if (await apply(reply,body)==='drop') return route.abort();
      }
      await route.fulfill(reply);
    } catch (err) {
      if (!page.isClosed()) errors.push(String(err));
      await route.abort().catch(()=>{});
    }
  });
  try {
    await page.goto(origin+'/');
    await test({page,lang,click,wait,attached,esc,back,guest,login,act,host,shot,edits,once,requests});
    assert.deepEqual(errors,[]);
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async()=>[localStorage.length,sessionStorage.length,window.name,
      (await indexedDB.databases()).length,(await caches.keys()).length,history.state]),[0,0,'',0,0,null]);
    console.log('PASS',test.name,lang,edits.length,'acknowledged writes');
    return child.pid;
  } catch (error) {
    console.error(errors,edits,(await page.locator('body').innerText()).slice(0,330));
    await shot('failure');
    throw error;
  } finally {
    await context.close();
    await child.stop();
  }
}

async function fit(page,...ids) {
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll(
    'html,body,main,header,article,aside,button,#signIn,#student,#account,#shelf,#taskDesk,#taskList,#saveStatus,#lines,#current,#taskReview,#reviewList,#reviewText,.reviewLine,#reviewTools'
  )].filter(el=>el.scrollWidth>el.clientWidth+1 || el.getBoundingClientRect().right>innerWidth+1)
    .map(el=>[el.id||el.className,el.scrollWidth,el.clientWidth])),[]);
  for (const id of ids) {
    assert(await page.locator(id).evaluate(el=>{
      const {left,right,top,bottom} = el.getBoundingClientRect();
      return top>=-1 && bottom<=innerHeight+1 && el.contains(document.elementFromPoint((left+right)/2,(top+bottom)/2));
    }),'Clipped '+id);
  }
}

const kept = '#retention[data-kept=true]', temporary = '#retention[data-kept=false]';
const task = n => '#taskList > .taskRow:nth-child(' + n + ')';
const item = (n,word) => '.reviewRow[data-index="' + (n-1) + '"]' +
  (word===undefined?'':'[data-word="'+word+'"]');
const hit = '.reviewLine[aria-current=true]';
const target = hit+' mark.targetWord[data-word="33"]';
const second = item(16,33);
const settle = page => page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
const browserBack = async page => {await page.goBack(); await settle(page);};

const card = '#taskResume';
async function learn({page,login,wait,click,act,guest,edits}) {
  await login();
  assert.equal(await page.isVisible(card),false);
  await click('#keepRecords');
  await wait(kept);
  await click('#startReading');
  await act(line(6),current(6));
  await click('#task');
  await click(task(1));
  await act(line(36),current(36));
  await click('#toShelf');
  await wait(task(1)+':focus');
  await click(task(9));
  await act(line(16),current(16));
  await act('#bookmark',star);
  await act(word,word+'[aria-pressed=true]');
  await act(line(21),current(21));
  await click('#toShelf');
  await wait(task(9)+':focus');
  await click('#free');
  await wait(card);
  await click('#resume');
  await wait(current(6));
  await act(line(7),current(7));
  await click('#logout');
  await guest();
  assert.equal(edits.length,7);
}

async function tour({page,lang,login,click,wait,esc,back,edits,shot,requests}) {
  await login('A',card+':focus');
  for (const [i,[width,height]] of sizes.entries()) {
    await page.setViewportSize({width,height});
    await page.evaluate(()=>scrollTo(0,0));
    await settle(page);
    await fit(page,card,'#resume');
    assert.match(await page.innerText('#resume'),/(继续自由阅读|Free reading.*Resume).*7.*36/s);
    assert.match(await page.innerText(card+' .taskResumePosition'),/21.*36/);
    assert.match(await page.innerText(card+' .taskResumeTitle'),/Lantern Pier/);
    assert.match(await page.innerText(card+' .taskResumeRound'),/2/);
    await shot('home-'+width);
    const begin=requests.length;
    await click(card);
    await wait(current(21));
    await fit(page, '#toShelf','#taskWords',current(21));
    assert.equal(await page.innerText('#toShelf'),lang==='en'?'← Bookshelf':'← 回书架');
    await click('#taskWords');
    await click(second);
    await wait(target);
    for (const [step,q] of [[second+':focus','#reviewBack'],['#taskWords:focus','#reviewExit'],[card+':focus','#toShelf']]) {
      await [()=>click(q),esc,back,()=>browserBack(page)][i%4]();
      await wait(step);
    }
    assert(!requests.slice(begin).some(path=>path.startsWith('/catalog')));
    assert.equal(requests.slice(begin).filter(path=>path==='/study').length,1);
    assert.equal(requests.slice(begin).filter(path=>path==='/return').length,1);
    console.log('PASS',lang,width,height,'direct, context, return');
  }
  await click(card);
  await wait(current(21));
  await click('#task');
  await wait(task(1));
  await click(task(1));
  await wait(current(36));
  await click('#toShelf');
  await wait(task(1)+':focus');
  await click('#free');
  await wait(card);
  await click(card);
  await wait(current(21));
  await click('#free');
  await wait(card+':focus');
  assert.deepEqual(edits,[]);
}

function delayed(once, path) {
  let signal, release;
  const started = new Promise(done=>signal=done);
  const held = new Promise(done=>release=done);
  once(path, async()=>{signal();await held;});
  return {started,release};
}

async function places({page,login,click,wait,esc,back,edits}) {
  await login('A',card);
  await page.setViewportSize({width:320,height:490});
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C12T5');
  await wait('#results button');
  await page.evaluate(()=>scrollTo(0,72));
  await settle(page);
  const before = await page.evaluate(()=>scrollY);
  assert(before>0);
  await click(card);
  await wait(current(21));
  await click(current(21));
  await wait('main.analyzing');
  await esc();
  await wait(current(21)+':focus');
  await back();
  await wait(card+':focus');
  assert.equal(await page.inputValue('#search'),'C12T5');
  await wait('#results button');
  assert(Math.abs((await page.evaluate(()=>scrollY))-before)<=1);
  await esc();
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  await wait('#tests [data-test="2"][aria-pressed=true]');
  await click(card);
  await wait(current(21));
  await page.setViewportSize({width:844,height:390});
  await browserBack(page);
  await wait(card+':focus');
  await fit(page,card);
  await click('#resume');
  await wait(current(7));
  await click('#toShelf');
  await wait('#resume:focus');
  await wait('#tests [data-test="2"][aria-pressed=true]');
  await click(card);
  await wait(current(21));
  await click('#taskSaved');
  await wait(item(16));
  await click('#toShelf');
  await wait(card+':focus');
  assert.deepEqual(edits,[]);
}

async function access({page,lang,login,click,wait,guest,host,edits,once,shot}) {
  let free;
  once('/catalog?scope=free',reply=>{free=JSON.parse(reply.body).items.map(i=>i.passage);});
  await login('A',card);
  await click('#logout');
  await guest();
  for (const pid of free) await host('permit','a',lang,'free',pid,false);
  await page.setViewportSize({width:320,height:490});
  await login('A',card);
  await wait('#empty');
  await fit(page,card);
  await shot('task-only');
  await host('assignment',101,'cancelled');
  await click(card);
  await wait(current(21));
  await host('assignment',101,'ready');
  await click('#toShelf');
  await wait(card+':focus');
  await host('assignment',102,'expired');
  await page.waitForSelector(card,{state:'hidden'});
  assert.equal(await page.textContent(card),'');
  assert.doesNotMatch(await page.content(),/Lantern Pier|灯塔码头/);
  await wait('#empty');
  await host('assignment',102,'ready');
  await wait(card);
  // A revoke/restore between polls must not resurrect a button's old choice.
  await host('assignment',102,'cancelled');
  await host('assignment',102,'ready');
  await click(card);
  await wait('#retry');
  await click('#free');
  await wait(card);
  await click(card);
  await wait(current(21));
  await click('#taskWords');
  await click(second);
  await wait(target);
  await host('assignment',102,'wrong');
  await wait('#retry');
  assert.equal(await page.locator('.line,.reviewRow,.reviewLine,.taskRow').count(),0);
  assert.doesNotMatch(await page.content(),/Lantern Pier|灯塔码头/);
  await host('assignment',102,'ready');
  await click('#retry');
  await wait(task(9));
  await click('#free');
  await wait(card);
  await click(card);
  await wait(current(21));
  await host('exam','a',true);
  await guest();
  await host('exam','a',false);
  await login('A',card);
  await host('expire',lang);
  await guest();
  assert.deepEqual(edits,[]);
}

async function late({page,login,click,wait,once,guest,host,edits}) {
  await login('A',card);
  const revoked = delayed(once,'/study');
  await click(card);
  await revoked.started;
  await host('assignment',102,'cancelled');
  revoked.release();
  await wait('#retry');
  assert.equal(await page.locator('.line').count(),0);
  await click('#free');
  await wait('#resume');
  assert(!await page.isVisible(card));
  await click('#resume');
  await wait(current(7));
  await host('assignment',102,'ready');
  await click('#toShelf');
  await wait(card);
  for (const path of ['/study','/return','/check']) {
    if (path==='/return') {
      await click(card);
      await wait(current(21));
    }
    const held = delayed(once,path);
    if (path!=='/check') await click(path==='/return'?'#toShelf':card);
    await held.started;
    await click('#logout');
    await login('B');
    held.release();
    await settle(page);
    assert(!await page.isVisible(card));
    assert.equal(await page.textContent(card),'');
    assert.equal(await page.locator('.line,.reviewRow,.taskRow').count(),0);
    await click('#startReading');
    await wait(current(1));
    assert.equal(await page.locator('#taskWords').count(),0);
    if (await page.evaluate(()=>navigation.canGoForward)) {
      await page.goForward();
      await settle(page);
      await wait(current(1));
    }
    await click('#logout');
    await guest();
    await login('A',card);
  }
  assert.deepEqual(edits,[]);
}

async function fallback({page,login,click,wait,back,esc,edits}) {
  await login('A',card);
  const length=await page.evaluate(()=>history.length);
  await page.press(card,'Enter');
  await wait(current(21));
  await click('#taskWords');
  await click(second);
  await wait(target);
  await back();
  await wait(second+':focus');
  await esc();
  await wait('#taskWords:focus');
  await back();
  await wait(card+':focus');
  assert.equal(await page.evaluate(()=>history.length),length);
  assert.deepEqual(edits,[]);
}

async function saves({page,lang,login,click,wait,once,host,edits,guest}) {
  await login('A',card);
  await click('#task');
  await click(task(1));
  await wait(current(36));
  await host('fail',lang,true);
  await click('#bookmark');
  await click('#discardExit');
  await host('fail',lang,false);
  await login('A',card);
  await click(card);
  await wait(current(21));
  once('/change',()=> 'drop');
  await click('#bookmark');
  await click('#retrySave');
  await wait(star);
  assert.deepEqual(edits,['saved']);
  const held=delayed(once,'/change');
  await click(line(8));
  await held.started;
  await click('#toShelf');
  assert(!await page.isVisible(card));
  held.release();
  await wait(card+':focus');
  assert.match(await page.innerText('.taskResumePosition'),/8.*36/);
  await click(card);
  await wait(current(8));
  const last=delayed(once,'/change');
  await click(line(9));
  await last.started;
  await click('#free');
  await click('#logout');
  last.release();
  await guest();
  await login('A',card);
  assert.match(await page.innerText('.taskResumePosition'),/9.*36/);
  assert.deepEqual(edits,['saved','select','select']);
}

async function longTitle({page,login,click,wait,act,shot,edits}) {
  await login('A',card);
  await click('#task');
  await click(task(5));
  await act('#bookmark',star);
  await click('#free');
  await wait(card);
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    await page.evaluate(()=>scrollTo(0,0));
    await settle(page);
    await fit(page,card,'#resume');
    assert.match(await page.innerText('.taskResumeTitle'),/A Notebook Above the City.*Their Street/s);
    assert.equal(await page.locator('.taskResumeRound').count(),0);
    assert(await page.locator('.taskResumeTitle').evaluate(el=>el.scrollHeight<=el.clientHeight+1));
    await shot('long-'+width);
    await click(card);
    await wait(current(1));
    await fit(page,'#taskSaved','#taskWords');
    await click('#toShelf');
    await wait(card+':focus');
    console.log('PASS long title',width,height);
  }
  assert.deepEqual(edits,['saved']);
}

async function clear({page,login,click,wait,host,guest,act,edits}) {
  await login('A',card);
  await host('assignment',106,'expired');
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(temporary);
  await host('assignment',106,'ready');
  await click('#free');
  await wait('#startReading');
  assert.equal(await page.textContent(card),'');
  assert(!await page.isVisible('#resume'));
  await click('#task');
  await click(task(9));
  await wait(current(1));
  await act(line(36),current(36));
  await click('#free');
  await wait(card);
  assert.match(await page.innerText('.taskResumePosition'),/36.*36/);
  assert.doesNotMatch(await page.innerText(card),/完成|提交|completed|submitted/i);
  assert.match(await page.innerText('#startReading'),/开始自由阅读|Free reading.*Start/s);
  await click('#logout');
  await guest();
  assert.deepEqual(edits,['select']);
}

async function reopen({page,login,wait,click,edits}) {
  await login();
  assert.equal(await page.textContent(card),'');
  await click('#task');
  await wait(task(9));
  assert.equal(await page.locator('.started').count(),0);
  assert.deepEqual(edits,[]);
}

function device(...args) {
  return execFileSync(P,['-IB',join(__dirname,'../retain/device.py'),...args],{encoding:'utf8'}).trim();
}

async function main() {
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const lang of ['zh','en']) {
      const key = device('create');
      try {
        const ids = new Set();
        const tests=[learn,tour,places,access,late,fallback,saves,longTitle,clear,reopen];
        for (const test of tests) ids.add(await fixture(browser,lang,key,test));
        assert.equal(ids.size,tests.length);
      } finally { device('destroy',key); }
    }
  } finally { await browser.close(); }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},155000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
