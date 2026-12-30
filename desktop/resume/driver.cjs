'use strict';
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {join,resolve} = require('node:path');
const {realpathSync,statSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D34,T34,P,CHROME,TMPDIR,HOME} = process.env;
assert.equal(D34,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T34+'/work/tmp/resume.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,490],[360,640],[390,690],[820,700],[844,390],[1024,720],[1280,800],[1440,900]];
const line = n => '.line[data-index="'+(n-1)+'"]';
const current = n => line(n)+'[aria-current=true]';
const clock = 'ielts12_test5_p1';
const star = '#bookmark[aria-pressed=true]';
const word = '#current [data-word="33"]';
const saved = '#saveStatus[data-state="saved"]';
const get = /^\/(?:$|entry$|(?:shelf|reader|marks|contexts|notes|resume)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
const post = /^\/(?:login|logout|check|study|marks|locate|context|saved|return|review|change)$/;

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
  const child = pipe('bridge.py',...(key ? [key] : []));
  const context = await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false,
    viewport:{width:1024,height:720}});
  const page = await context.newPage();
  const origin = 'https://'+lang+'.resume.invalid';
  const errors = [], edits = [];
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
    assert.equal(await page.locator('.line,[data-passage],#current button,.quote,.pending').count(),0);
    assert.equal(await page.inputValue('#search'),'');
    await fit(page,'#loginA','#loginB');
  };
  const login = async (user='A',where='#startReading') => {
    await guest();
    await page.press('#login'+user,'Enter');
    await wait(where);
    assert.equal(await page.innerText('#student'),lang==='en'?'Student '+user:user==='A'?'学员甲':'学员乙');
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
      const headers = req.headers(), session = headers['x-rehearsal'];
      assert(!headers.cookie && !headers.authorization);
      if (path==='/catalog?scope=free' || (method==='POST' && path!=='/login')) assert(session);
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
    await test({page,lang,click,wait,attached,esc,back,guest,login,act,host,shot,edits,once});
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
    'html,body,main,header,article,aside,button,#signIn,#student,#account,#shelf,#saveStatus,#lines,#current'
  )].filter(el=>el.scrollWidth>el.clientWidth+1 || el.getBoundingClientRect().right>innerWidth+1)
    .map(el=>[el.id||el.className,el.scrollWidth,el.clientWidth])),[]);
  for (const id of ids) {
    assert(await page.locator(id).evaluate(el=>{
      const {left,right,top,bottom} = el.getBoundingClientRect();
      return top>=-1 && bottom<=innerHeight+1 && el.contains(document.elementFromPoint((left+right)/2,(top+bottom)/2));
    }),'Clipped '+id);
  }
}

async function learn({page,lang,click,wait,guest,login,act,shot,edits}) {
  await guest();
  await shot('sign-in');
  await login();
  await shot('first');
  await page.press('#startReading','Enter');
  await wait(current(1));
  await act(line(16),current(16));
  await act(word,word+'[aria-pressed=true]');
  await act('#bookmark',star);
  await act('#translate','#translation:not([hidden])');
  await click('#structure [data-role="subject"]');
  await wait(word+'.partFocus');
  await shot('subject');
  await act('#explain','#detail[hidden]');
  await click('#logout');
  await login('B');
  await click('#startReading');
  await wait(current(1));
  assert.equal(await page.locator(star+',#current [aria-pressed=true]').count(),0);
  await act(line(7),current(7));
  await click('#logout');
  await login('A','#resume');
  await click('#task');
  await wait('#startReading');
  await click('#startReading');
  await wait(current(1));
  await act(line(4),current(4));
  assert.deepEqual(edits,['select','mark','saved','translation','analysis','select','select']);
  if (lang==='en') assert.doesNotMatch(await page.innerText('body'),/[\u3400-\u9fff]/);
  // Close the host while still signed in to an assignment.
}

async function resume({page,lang,click,wait,attached,esc,back,login,guest,shot,edits}) {
  await login('A','#resume');
  assert.match(await page.innerText('#resume'),/16/);
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    await fit(page,'#student','#resume','#logout');
    const top = async () => Math.round((await page.locator('#resume').boundingBox()).y);
    const before = await top();
    await shot(width+'-shelf');
    await page.press('#resume','Enter');
    await attached(current(16));
    await wait('#study');
    await wait(star);
    await wait(word+'[aria-pressed=true]');
    await wait('#translation');
    assert(!await page.isVisible('#detail'));
    await fit(page,'#student','#logout',width<=800?'#back':'#toShelf');
    await shot(width+'-resume');
    if (width<=800) {
      await back();
      await fit(page,'#toShelf');
      await wait(current(16));
      assert(await page.locator(current(16)).evaluate(el=>{
        const area = document.getElementById('lines').getBoundingClientRect();
        const row = el.getBoundingClientRect();
        return row.top < area.bottom && row.bottom > area.top;
      }));
    }
    await back();
    await wait('#resume');
    assert(Math.abs(await top()-before)<=1,'Resume moved '+width);
    await fit(page,'#student','#logout');
    console.log('PASS',lang,width,height,'resume / return');
  }
  await click('#task');
  await page.waitForFunction(()=>document.getElementById('resume').innerText.includes(' 4 '));
  await click('#resume');
  await wait(current(4));
  assert(!await page.isVisible(star));
  await click('#free');
  await wait('#resume');
  await click('#openSaved');
  await wait('#savedList button');
  await click('#savedList button');
  await wait(current(16));
  await esc();
  await wait('#savedList button');
  await esc();
  await wait('#resume');
  await page.fill('#search','C12T5P1');
  await click('#results button');
  await wait(current(16));
  await esc();
  await wait('#results button');
  assert.equal(await page.inputValue('#search'),'C12T5P1');
  await esc();
  await wait('#resume');
  await click('#logout');
  await guest();
  await login('B','#resume');
  await click('#resume');
  await wait(current(7));
  assert(!await page.isVisible(star));
  assert.deepEqual(edits,[]);
}

async function loss({page,click,wait,once,host,login,guest,act,edits,shot}) {
  await login();
  await click('#startReading');
  await act(line(16),current(16));
  await host('fail','zh',true);
  await click('#bookmark');
  await wait('#retrySave');
  assert.match(await page.innerText('#failureTitle'),/未保存/);
  await shot('rollback');
  await host('fail','zh',false);
  await click('#retrySave');
  await wait(star);
  await wait(saved);
  once('/change',()=> 'drop');
  await click('#translate');
  await wait('#retrySave');
  assert.match(await page.innerText('#failureTitle'),/无法确认/);
  await click('#retrySave');
  await wait('#translation');
  await wait(saved);
  once('/change',()=>{once('/check',reply=>{reply.status=503;});});
  await click('#explain');
  await wait('#retrySave');
  assert.match(await page.innerText('#failureTitle'),/无法确认/);
  await click('#retrySave');
  await wait('#explain[aria-expanded=false]');
  await wait(saved);
  assert.deepEqual(edits,['select','saved','translation','analysis']);
  await host('fail','zh',true);
  await click(word);
  await wait('#discardExit');
  await click('#discardExit');
  await guest();
  await host('fail','zh',false);
  await login('A','#resume');
  await click('#resume');
  await wait(current(16));
  assert.equal(await page.locator('#current [aria-pressed=true]').count(),0);
  await wait(star);
  await wait('#translation');
  assert(!await page.isVisible('#detail'));
  let release;
  const hold = new Promise(done=>{release=done;});
  once('/change',async()=>{await hold;});
  await click('#next');
  await wait('#saveStatus[data-state=saving]');
  await click('#logout');
  assert(!await page.isVisible('#loginA'));
  release();
  await guest();
  await login('A','#resume');
  assert.match(await page.innerText('#resume'),/17/);
}

async function access({page,click,wait,once,host,login,guest,act,edits,shot}) {
  await page.setViewportSize({width:320,height:490});
  await login();
  await click('#startReading');
  await act(line(16),current(16));
  await act('#current [data-word="38"]','#current [data-word="38"][aria-pressed=true]');
  await click('#back');
  await click('#toShelf');
  await click('#openMarks');
  await page.fill('#markSearch','boat');
  await page.press('#markSearch','Enter');
  await click('#markList button');
  await wait('.line .targetWord');
  await fit(page,'.line .targetWord','#toShelf');
  await shot('boat');
  await page.keyboard.press('Escape');
  await wait('#markList button');
  await click('#logout');
  await login('A','#resume');
  once('/study',async()=>host('permit','a','en','free',clock,false));
  await click('#resume');
  await wait('#retry');
  assert.doesNotMatch(await page.content(),/Lantern Pier|On her first morning/);
  await click('#retry');
  await wait('#search');
  assert(!await page.isVisible('#startReading') && !await page.isVisible('#resume'));
  await host('expire','en');
  await guest();
  await login('B');
  await click('#startReading');
  await wait(current(1));
  await host('exam','b',true);
  await guest();
  await host('exam','b',false);
  await host('permit','a','en','free',clock,true);
  await login('A','#resume');
  let release,arrive;
  const hold = new Promise(resolve=>{release=resolve;});
  const held = new Promise(resolve=>{arrive=resolve;});
  once('/study',async()=>{arrive();await hold;});
  await click('#resume');
  await held;
  await click('#logout');
  await login('B');
  release();
  await click('#startReading');
  await wait(current(1));
  assert.equal(await page.locator('mark').count(),0);
  assert.deepEqual(edits,['select','mark']);
}

async function main() {
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const lang of ['zh','en']) {
      const owner = pipe('owner.py');
      try {
        const key = await owner.next();
        const first = await fixture(browser,lang,key,learn);
        const second = await fixture(browser,lang,key,resume);
        assert.notEqual(first,second);
      } finally { await owner.stop(); }
    }
    await fixture(browser,'zh',undefined,loss);
    await fixture(browser,'en',undefined,access);
  } finally { await browser.close(); }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},100000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
