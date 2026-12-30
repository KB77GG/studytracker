'use strict';
const assert = require('node:assert/strict');
const {spawn,execFileSync} = require('node:child_process');
const {join,resolve} = require('node:path');
const {realpathSync,statSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D35,T35,P,CHROME,TMPDIR,HOME} = process.env;
assert.equal(D35,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T35+'/work/tmp/verify-retain.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,490],[360,640],[390,690],[820,700],[844,390],[1024,720],[1280,800],[1440,900]];
const line = n => '.line[data-index="'+(n-1)+'"]';
const current = n => line(n)+'[aria-current=true]';
const star = '#bookmark[aria-pressed=true]';
const word = '#current [data-word="33"]';
const saved = '#saveStatus[data-state="saved"]';
const get = /^\/(?:$|entry$|(?:shelf|reader|marks|contexts|notes|resume|retain)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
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
  const origin = 'https://'+lang+'.retain.invalid';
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

const kept = '#retention[data-kept=true]', temporary = '#retention[data-kept=false]';
const message = '#retentionMessage:not(:empty)';
async function learn({page,click,login,wait,act,guest,shot,edits}) {
  await guest();
  await login();
  await wait(temporary);
  await shot('temporary');
  await click('#startReading');
  await act(line(16),current(16));
  assert.match(await page.innerText('#private'),/退出账号不会清除|Signing out keeps/);
  await act(word,word+'[aria-pressed=true]');
  await act('#bookmark',star);
  await act('#translate','#translation:not([hidden])');
  await act('#explain','#detail[hidden]');
  await click('#logout');
  await login('A','#resume');
  await wait(temporary);
  await click('#keepRecords');
  await wait(kept);
  await wait(message);
  await click('#task');
  await wait('#startReading');
  await click('#startReading');
  await act(line(4),current(4));
  await click('#logout');
  await login('B');
  await wait(temporary);
  await click('#startReading');
  await act(line(7),current(7));
  assert.deepEqual(edits,['select','mark','saved','translation','analysis','select','select']);
}

async function tour({page,lang,click,wait,attached,esc,back,login,shot,edits}) {
  await login('B');
  await wait(temporary);
  await click('#logout');
  await login('A','#resume');
  const focus = () => page.evaluate(()=>document.activeElement.id);
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    await wait(kept);
    assert.match(await page.innerText('#resume'),/16/);
    if (lang==='en') assert.doesNotMatch(await page.innerText('body'),/[\u3400-\u9fff]/);
    await fit(page,'#student','#resume','#logout');
    const top = async q => Math.round((await page.locator(q).boundingBox()).y);
    const before = await top('#resume');
    await shot(width+'-shelf');
    await page.press('#resume','Enter');
    await attached(current(16));
    await wait(star);
    await wait(word+'[aria-pressed=true]');
    await wait('#translation');
    assert(!await page.isVisible('#detail'));
    await fit(page,'#student','#logout',width<=800?'#back':'#toShelf');
    if (width<=800) {
      await esc();
      await wait(current(16));
      await fit(page,'#toShelf');
    }
    await back();
    await wait('#resume');
    assert(Math.abs(await top('#resume')-before)<=1,'Resume moved '+width);
    await fit(page,'#student','#logout','#resume');
    await page.fill('#search','C12T5P1');
    await wait('#results button');
    await page.locator('#clearRecords').focus();
    const y = await top('#clearRecords');
    for (const cancel of [esc, back, ()=>click('#cancelClear')]) {
      await page.keyboard.press('Enter');
      await wait('#cancelClear');
      assert.equal(await focus(),'cancelClear');
      await fit(page,'#cancelClear','#confirmClear');
      await shot(width+'-dialog');
      await cancel();
      assert.equal(await focus(),'clearRecords');
      assert.equal(await page.inputValue('#search'),'C12T5P1');
      assert(Math.abs(await top('#clearRecords')-y)<=1);
    }
    await click('#results button');
    await wait(current(16));
    await esc();
    await wait('#results button');
    assert.equal(await page.inputValue('#search'),'C12T5P1');
    await esc();
    await wait('#resume');
    await page.evaluate(()=>window.scrollTo(0,0));
    console.log('PASS',lang,width,height,'resume / cancel / search / return');
  }
  await page.setViewportSize({width:1024,height:720});
  await click('#task');
  await page.waitForFunction(()=>document.getElementById('resume').innerText.includes(' 4 '));
  await click('#resume');
  await wait(current(4));
  await click('#toShelf');
  await wait(kept);
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(temporary);
  await wait(message);
  assert.match(await page.innerText(message),/已清除|Records cleared/);
  await wait('#startReading');
  assert.deepEqual(edits,[]);
}

async function empty({lang,click,login,wait,guest,host,back,shot}) {
  await login();
  await wait(temporary);
  await click('#task');
  await wait('#startReading');
  await click('#startReading');
  await wait(current(1));
  await back();
  await wait(temporary);
  await click('#clearRecords');
  await wait('#cancelClear');
  await host('expire',lang);
  await guest();
  await shot('expired');
}

async function loss({page,click,login,wait,once,host,guest,act,shot,edits}) {
  await login();
  await click('#startReading');
  await act(line(16),current(16));
  assert.match(await page.innerText('#private'),/退出账号不会清除|Signing out keeps/);
  await click('#toShelf');
  await host('fail','zh',true);
  await click('#keepRecords');
  await wait(message);
  await wait(temporary);
  assert.match(await page.innerText(message),/未能确认/);
  await host('fail','zh',false);
  await click('#keepRecords');
  await wait(kept);
  await click('#resume');
  await wait(current(16));
  await host('fail','zh',true);
  await click('#bookmark');
  await wait('#discardExit');
  await click('#discardExit');
  await guest();
  await login('A','#resume');
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(message);
  assert.match(await page.innerText(message),/未能确认/);
  await wait(kept);
  await shot('failed-clear');
  await host('fail','zh',false);
  await click('#resume');
  await wait(current(16));
  assert(!await page.isVisible(star));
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
  once('/retain',()=> 'drop');
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(temporary);
  await wait(message);
  assert.match(await page.innerText(message),/未能确认/);
  await wait('#startReading');
  assert.deepEqual(edits,['select','select']);
}

function device(...args) {
  return execFileSync(P,['-IB',join(__dirname,'device.py'),...args],{encoding:'utf8'}).trim();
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
        for (const test of [learn,tour,empty]) ids.add(await fixture(browser,lang,key,test));
        assert.equal(ids.size,3);
      } finally { device('destroy',key); }
    }
    const key = device('create');
    try { await fixture(browser,'zh',key,loss); }
    finally { device('destroy',key); }
  } finally { await browser.close(); }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},120000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
