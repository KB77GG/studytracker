'use strict';
const assert = require('node:assert/strict');
const {spawn,execFileSync} = require('node:child_process');
const {join,resolve} = require('node:path');
const {realpathSync,statSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D37,T37,P,CHROME,TMPDIR,HOME} = process.env;
assert.equal(D37,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T37+'/work/tmp/verify-taskreview.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,490],[360,640],[390,690],[820,700],[844,390],[1024,720],[1280,800],[1440,900]];
const line = n => '.line[data-index="'+(n-1)+'"]';
const current = n => line(n)+'[aria-current=true]';
const star = '#bookmark[aria-pressed=true]';
const word = '#current [data-word="33"]';
const saved = '#saveStatus[data-state="saved"]';
const get = /^\/(?:$|entry$|(?:shelf|reader|marks|contexts|notes|resume|retain|taskdesk|taskreview)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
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
  const origin = 'https://'+lang+'.taskreview.invalid';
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
    for (const id of ['student','saveStatus','retention','clearDialog','guidance','toShelf']) {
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
      if (path===hook?.path && (path!=='/check' || await page.isVisible('#taskReview[aria-busy=true]'))) {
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
const first = item(16,1);
const live = '#taskReview:not([hidden])';
const position = async page => page.evaluate(()=>{
  const target=document.activeElement;
  return [scrollY,document.getElementById('reviewList').scrollTop,target.getBoundingClientRect().top].map(Math.round);
});
const readingPlace = page => page.evaluate(()=>['lines','study'].map(id=>document.getElementById(id).scrollTop));
const settle = page => page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
const browserBack = async page => {await page.goBack(); await settle(page);};

async function learn({page,login,wait,click,act,guest,edits}) {
  await login();
  await click('#keepRecords');
  await wait(kept);
  await click('#startReading');
  await act(line(6),current(6));
  await act('#bookmark',star);
  assert.equal(await page.locator('#taskSaved').count(),0);
  await click('#task');
  await click(task(1));
  await act(line(3),current(3));
  await act('#bookmark',star);
  await click('#toShelf');
  await wait(task(1)+':focus');
  await click(task(9));
  await click('#taskWords');
  await wait('#reviewEmpty');
  assert.equal(await page.locator('.reviewRow').count(),0);
  await click('#reviewSaved');
  await wait('#reviewSaved[aria-pressed=true]');
  await click('#reviewExit');
  await wait('#taskWords:focus');
  // Create long lists solely through the live reader and check every receipt.
  for (const n of [2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,22,24,26,28,32,36]) {
    await act(line(n),current(n));
    await act('#bookmark',star);
    await act('#current [data-word="1"]','#current [data-word="1"][aria-pressed=true]');
    if (n===16) await act(word,word+'[aria-pressed=true]');
  }
  await act(line(21),current(21));
  await wait('#taskSaved');
  assert.match(await page.innerText('#taskSaved'),/25/);
  assert.match(await page.innerText('#taskWords'),/26/);
  await click('#taskWords');
  await click(second);
  await wait(target);
  await click('#logout');
  await guest();
  assert.equal(edits.length,81);
}

async function tour({lang,page,login,click,wait,back,esc,shot,edits,requests}) {
  await login('A','#resume');
  await wait(kept);
  await click('#task');
  await wait(task(9));
  const leave = [click,esc,back,()=>browserBack(page)];
  const count = async n=>assert.equal(await page.locator('.reviewRow').count(),n);
  for (const [i,[width,height]] of sizes.entries()) {
    await page.setViewportSize({width,height});
    await page.locator(task(1)).focus();
    await page.keyboard.press('End');
    await wait(task(9)+':focus');
    const place=await position(page);
    await page.keyboard.press('Enter');
    await wait(current(21)+':focus');
    await fit(page,'#taskSaved','#taskWords','#toShelf','#logout');
    await shot(width+'-reading');
    const start=requests.length;
    if (width<=800) {
      await page.keyboard.press('Enter');
      await wait('#back');
      await [()=>browserBack(page),esc,back][i]();
      await wait(current(21)+':focus');
    }
    await page.evaluate(()=>{
      document.querySelector('#lines').scrollTop-=25;
      document.querySelector('#study').scrollTop=42;
    });
    const reading=await readingPlace(page);
    await click('#taskWords');
    await wait('.reviewRow:focus');
    await count(26);
    await fit(page,'#reviewWords','#reviewSaved','#reviewExit','#reviewFind','#toShelf');
    await page.keyboard.press('End');
    await wait(item(36,1)+':focus');
    await page.keyboard.press('Home');
    await wait(item(2,1)+':focus');
    await page.locator(second).evaluate(b=>{b.scrollIntoView({block:'center'});b.focus({preventScroll:true});});
    await page.keyboard.press('ArrowUp');
    await wait(first+':focus');
    await page.keyboard.press('ArrowDown');
    await wait(second+':focus');
    await fit(page,second);
    assert.match(await page.innerText(second+' .reviewAddress'),/16.*2.*34/);
    const before=await position(page);
    assert(before[1]>0);
    await shot(width+'-words');
    if (i%2) await click(second); else await page.keyboard.press('Enter');
    await wait(target);
    await fit(page,'#toShelf','#reviewBack','#reviewExit',target);
    await shot(width+'-hit');
    assert.equal(await page.locator('.reviewLine').count(),36);
    assert.equal(await page.locator('.targetWord').count(),1);
    assert.equal(await page.innerText(target),'she');
    assert.match(await page.innerText(hit),/When she arranged.*she noticed.*rusty bolt\./s);
    assert.equal(await page.locator('#reviewText button').count(),0);
    await page.keyboard.press('ArrowUp');
    await page.keyboard.press('ArrowDown');
    await page.locator('#reviewText').evaluate(el=>el.scrollTop=el.scrollHeight);
    await leave[i%4]('#reviewBack');
    await wait(second+':focus');
    assert.deepEqual(await position(page),before);
    await click('#reviewSaved');
    await wait('#reviewSaved[aria-pressed=true]');
    await count(25);
    await click(item(24));
    await wait(hit+'[data-index="23"]');
    await fit(page,'#reviewBack','#reviewExit');
    await leave[(i+1)%4]('#reviewBack');
    await wait(item(24)+':focus');
    await click('#reviewWords');
    await wait('#reviewWords[aria-pressed=true]');
    assert.equal((await position(page))[1],before[1]);
    await leave[(i+2)%4]('#reviewExit');
    await wait('#taskWords:focus');
    assert.deepEqual(await readingPlace(page),reading);
    assert(requests.slice(start).every(path=>path==='/check'),requests.slice(start).join(','));
    await wait(current(21));
    await leave[(i+3)%4]('#toShelf');
    await wait(task(9)+':focus');
    assert.deepEqual(await position(page),place);
    assert.match(await page.innerText(task(9)+' .taskProgress'),/21.*36/);
    await click(task(5));
    await wait('#taskSaved');
    await fit(page,'#taskSaved','#taskWords');
    assert(await page.locator('#lines').evaluate(el=>el.clientHeight>=52),'Long title '+width);
    await click('#taskSaved');
    await wait('#reviewEmpty');
    await fit(page,'#reviewEmpty','#reviewExit','#reviewWords');
    await shot(width+'-empty');
    await click('#toShelf');
    await wait(task(5)+':focus');
    console.log('PASS',lang,width,height,'read, occurrence, context, list & task positions, long title');
  }
  await click(task(1));
  await wait(current(3));
  await click('#taskSaved');
  await wait(item(3));
  await count(1);
  await click('#free');
  await wait('#resume');
  await click('#resume');
  await wait(current(6));
  assert.equal(await page.locator('#taskSaved').count(),0);
  await click('#logout');
  assert.deepEqual(edits,[]);
}

function delayed(once, path) {
  let signal, release;
  const started = new Promise(done=>signal=done);
  const held = new Promise(done=>release=done);
  once(path, async()=>{signal();await held;});
  return {started,release};
}

async function oldSteps(page,requests,selector) {
  const url=page.url(), start=requests.length;
  assert(await page.evaluate(()=>navigation.canGoForward));
  await page.goForward();
  await settle(page);
  assert.equal(page.url(),url);
  assert(await page.isVisible(selector));
  await browserBack(page);
  assert.equal(page.url(),url);
  assert(await page.isVisible(selector));
  assert(requests.slice(start).every(path=>path==='/check'),requests.slice(start).join(','));
}

async function access({page,lang,host,login,wait,click,guest,edits,once,requests,back,esc}) {
  await login('A','#resume');
  await click('#task');
  await click(task(9));
  await click('#taskWords');
  await click(second);
  await wait(target);
  await click('#toShelf');
  await wait(task(9)+':focus');
  await click('#logout');
  await guest();
  await oldSteps(page,requests,'#loginA');
  await login('B');
  await click('#startReading');
  await wait(current(1));
  await oldSteps(page,requests,current(1));
  await click('#task');
  await click(task(1));
  await click('#taskSaved');
  await wait('#reviewEmpty');
  await click('#free');
  await wait('#startReading');
  await oldSteps(page,requests,'#startReading');
  await click('#logout');
  await login('A','#resume');
  await click('#task');
  await click(task(9));
  await click('#taskWords');
  await wait(second);
  await page.fill('#reviewFind','16');
  assert.equal(await page.locator('.reviewRow').count(),2);
  const stale=delayed(once,'/check');
  await page.press('#reviewFind','Enter');
  await stale.started;
  assert(await page.isVisible('#reviewFind:focus'));
  await page.fill('#reviewFind','bolt');
  await wait(item(17,1));
  stale.release();
  await settle(page);
  assert(!await page.isVisible('#reviewText'));
  await page.press('#reviewFind','Enter');
  await wait(hit+'[data-index="16"]');
  await esc();
  await wait(item(17,1)+':focus');
  assert.equal(await page.inputValue('#reviewFind'),'bolt');
  await page.fill('#reviewFind','no match');
  await wait('#reviewEmpty');
  await page.fill('#reviewFind','');
  await page.locator('#reviewList').evaluate(el=>el.scrollTop=el.scrollHeight);
  await page.press('#reviewFind','Enter');
  await wait(hit+'[data-index="1"]');
  await esc();
  await wait(item(2,1)+':focus');
  await fit(page,item(2,1));
  await page.fill('#reviewFind','SHE');
  await click(first);
  await wait(hit+' mark.targetWord[data-word="1"]');
  await back();
  await wait(first+':focus');
  await click(second);
  await wait(target);
  await page.setViewportSize({width:320,height:490});
  await settle(page);
  await fit(page,target);
  await browserBack(page);
  await wait(second+':focus');
  await fit(page,second);
  await page.setViewportSize({width:844,height:390});
  await settle(page);
  await click(second);
  await wait(target);
  await click('#reviewExit');
  await wait('#taskWords:focus');
  await fit(page,current(21));
  await click('#taskWords');
  await click(second);
  await wait(target);
  for (const screen of [second+':focus','#taskWords:focus',task(9)+':focus']) {
    await browserBack(page);
    await wait(screen);
  }
  await click(task(9));
  await click('#taskWords');
  await click(second);
  await wait(target);
  await host('assignment',101,'cancelled');
  await click('#toShelf');
  await wait(task(8)+':focus');
  await host('assignment',101,'ready');
  await click('#task');
  await wait(task(9));
  const erased = async()=>{
    await wait('#retry');
    assert.equal(await page.locator('.line,.reviewRow,.reviewLine,.taskRow').count(),0);
    assert.doesNotMatch(await page.content(),/Lantern Pier|Mina found|she noticed/);
  };
  for (const state of ['cancelled','wrong','expired']) {
    await click(task(9));
    await click('#taskWords');
    await click(second);
    await wait(target);
    await host('assignment',102,state);
    if (state==='cancelled') await host('assignment',102,'ready');
    if (state!=='expired') await back();
    await erased();
    await host('assignment',102,'ready');
    await click('#retry');
    await wait(task(9));
  }
  await click(task(9));
  await click('#taskWords');
  await wait(second);
  const late=delayed(once,'/check');
  await click(second);
  await late.started;
  await click('#logout');
  await login('B');
  late.release();
  await settle(page);
  assert(!await page.isVisible(live));
  await click('#logout');
  await page.setViewportSize({width:1024,height:720});
  await login('A','#resume');
  await click('#task');
  await click(task(9));
  await click('#taskSaved');
  await wait(item(2));
  await host('expire',lang);
  await guest();
  await login('A','#resume');
  await click('#task');
  await click(task(9));
  await click('#taskWords');
  await click(second);
  await wait(target);
  await host('exam','a',true);
  await guest();
  assert.deepEqual(edits,[]);
}

async function failures({page,lang,host,login,wait,click,guest,edits,once,act,back}) {
  await login('A','#resume');
  await click('#task');
  await click(task(1));
  await wait(current(3));
  await host('fail',lang,true);
  await click('#bookmark');
  await wait('#retrySave');
  await host('fail',lang,false);
  await click('#retrySave');
  await wait('#bookmark[aria-pressed=false]');
  await click('#taskSaved');
  await wait('#reviewEmpty');
  await back();
  await wait('#taskSaved:focus');
  once('/change',()=> 'drop');
  await click('#current [data-word="1"]');
  await wait('#retrySave');
  await click('#retrySave');
  await wait('#current [data-word="1"][aria-pressed=true]');
  assert.deepEqual(edits,['saved','mark']);
  const pending = delayed(once,'/change');
  await click('#clear');
  await pending.started;
  await click('#taskWords');
  assert(!await page.isVisible(live));
  pending.release();
  await wait('#reviewEmpty');
  await back();
  await wait('#taskWords:focus');
  await host('fail',lang,true);
  await click('#bookmark');
  await wait('#discardExit');
  await click('#discardExit');
  await host('fail',lang,false);
  await login('A','#resume');
  await click('#task');
  await click(task(1));
  await wait('#bookmark[aria-pressed=false]');
  await act(line(7),current(7));
  const finish=delayed(once,'/change');
  await click('#bookmark');
  await finish.started;
  await click('#taskSaved');
  await click('#logout');
  finish.release();
  await guest();
  await login('A','#resume');
  await click('#task');
  await click(task(1));
  await wait(current(7));
  await click('#taskSaved');
  await wait(item(7));
  await click('#free');
  await wait(kept);
  await host('assignment',102,'cancelled');
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(temporary);
  await host('assignment',102,'ready');
  await click('#task');
  await click(task(9));
  await wait(current(1));
  await click('#taskWords');
  await wait('#reviewEmpty');
  await click('#reviewSaved');
  await wait('#reviewSaved[aria-pressed=true]');
  await wait('#reviewEmpty');
  assert.deepEqual(edits,['saved','mark','clear','select','saved']);
  await click('#logout');
  await guest();
}

async function fallback({page,login,act,click,wait,back,esc,edits,guest}) {
  assert.equal(await page.evaluate(()=>typeof window.navigation),'undefined');
  const length = await page.evaluate(()=>history.length);
  await login();
  await click('#task');
  await click(task(9));
  await act(line(16),current(16));
  await act(word,word+'[aria-pressed=true]');
  await act(line(21),current(21));
  for (let i=0;i<2;i++) {
    await wait(current(21));
    await click('#taskWords');
    await click(second);
    await wait(target);
    assert.match(await page.innerText('#reviewTarget'),/16.*2.*34/);
    await esc();
    await wait(second+':focus');
    await back();
    await wait('#taskWords:focus');
    await click('#toShelf');
    await wait(task(9)+':focus');
    await click(task(9));
  }
  await wait(current(21));
  await click('#logout');
  await guest();
  assert.equal(await page.evaluate(()=>history.length),length);
  assert.deepEqual(edits,['select','mark','select']);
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
        for (const test of [learn,tour,access,failures,fallback]) ids.add(await fixture(browser,lang,key,test));
        assert.equal(ids.size,5);
      } finally { device('destroy',key); }
    }
  } finally { await browser.close(); }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},155000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
