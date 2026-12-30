'use strict';
const assert = require('node:assert/strict');
const {spawn,execFileSync} = require('node:child_process');
const {join,resolve} = require('node:path');
const {realpathSync,statSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D36,T36,P,CHROME,TMPDIR,HOME} = process.env;
assert.equal(D36,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T36+'/work/tmp/verify-taskdesk.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,490],[360,640],[390,690],[820,700],[844,390],[1024,720],[1280,800],[1440,900]];
const line = n => '.line[data-index="'+(n-1)+'"]';
const current = n => line(n)+'[aria-current=true]';
const star = '#bookmark[aria-pressed=true]';
const word = '#current [data-word="33"]';
const saved = '#saveStatus[data-state="saved"]';
const get = /^\/(?:$|entry$|(?:shelf|reader|marks|contexts|notes|resume|retain|taskdesk)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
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
  const origin = 'https://'+lang+'.taskdesk.invalid';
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
    assert.equal(await page.locator('.line,[data-passage],#current button,.quote,.pending,.taskRow').count(),0);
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
    'html,body,main,header,article,aside,button,#signIn,#student,#account,#shelf,#taskDesk,#taskList,#saveStatus,#lines,#current'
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

const row = n => '#taskList > .taskRow:nth-child(' + n + ')';
const cursor = '.line[aria-current=true]';
const place = page => page.evaluate(() => {
  const target = document.activeElement;
  return {y:scrollY, top:target.getBoundingClientRect().top,
    index:[...document.querySelectorAll('.taskRow')].indexOf(target)+1};
});

async function learn({page,login,wait,act,click,back,edits,guest}) {
  await login();
  await click('#task');
  await wait(row(9));
  await click(row(1));
  await act(line(7),current(7));
  await click('#toShelf');
  await wait(row(1)+':focus');
  await click(row(9));
  await wait(current(1));
  await act(line(16),current(16));
  await act(word,word+'[aria-pressed=true]');
  await act('#bookmark',star);
  await act('#translate','#translation:not([hidden])');
  await back();
  await wait(row(9)+':focus');
  await click('#free');
  await wait('#startReading');
  await click('#startReading');
  await act(line(4),current(4));
  await back();
  await wait('#resume');
  await click('#keepRecords');
  await wait(kept);
  await click('#logout');
  await guest();
  await login('B');
  await click('#task');
  await wait(row(3));
  assert.equal(await page.locator('.taskRow').count(),3);
  assert.equal(await page.locator('.taskProgress.started').count(),0);
  await click('#logout');
  await guest();
  assert.deepEqual(edits,['select','select','mark','saved','translation','select']);
}

async function tour({lang,page,login,click,wait,back,esc,shot,edits}) {
  await login('A','#resume');
  await wait(kept);
  await click('#task');
  await wait(row(9));
  assert.equal(await page.locator('.taskProgress.started').count(),2);
  assert.equal(await page.locator('.taskRound').count(),2);
  assert.match(await page.innerText(row(1)+' .taskRound'),/1/);
  assert.match(await page.innerText(row(9)+' .taskRound'),/2/);
  for (const [i,width,height] of sizes.map(([w,h],i)=>[i,w,h])) {
    await page.setViewportSize({width,height});
    await page.locator(row(1)).focus();
    await page.evaluate(()=>scrollTo(0,0));
    await fit(page,'#free','#task',row(1));
    await shot(width+'-tasks');
    assert.match(await page.innerText(row(1)+' .taskProgress'),/7.*36/);
    assert.match(await page.innerText(row(9)+' .taskProgress'),/16.*36/);
    const title = await page.innerText(row(1)+' .taskTitle');
    assert.equal(await page.innerText(row(9)+' .taskTitle'),title);
    await page.keyboard.press('End');
    await wait(row(9)+':focus');
    await fit(page,row(9));
    const before = await place(page);
    assert(before.y>0);
    if (i%2) await click(row(9)); else await page.keyboard.press('Enter');
    await wait(current(16)+':focus');
    assert.match(await page.innerText('#label'),/2/);
    assert.equal(await page.innerText('main h1'),title);
    await fit(page,'#toShelf','#logout');
    await shot(width+'-reading');
    const y = await page.locator('#lines').evaluate(el=>el.scrollTop);
    if (width<=800) {
      await page.keyboard.press('Enter');
      await wait('#back');
    }
    await wait(star);
    await wait(word+'[aria-pressed=true]');
    await wait('#translation');
    if (width<=800) {
      if (i===0) await click('#back'); else if (i===1) await esc(); else await back();
      await wait(current(16)+':focus');
      assert.equal(await page.locator('#lines').evaluate(el=>el.scrollTop),y);
    }
    if (i%3===0) await click('#toShelf'); else if (i%3===1) await esc(); else await back();
    await wait(row(9)+':focus');
    const after = await place(page);
    for (const key of ['top','y']) assert(Math.abs(after[key]-before[key])<=1,
      JSON.stringify({width,key,before,after}));
    await shot(width+'-returned');
    await page.keyboard.press('Home');
    for (let j=1;j<5;j++) await page.keyboard.press('ArrowDown');
    await wait(row(5)+':focus');
    await page.keyboard.press('Enter');
    await wait(current(1)+':focus');
    await fit(page,'#toShelf');
    assert(await page.locator('#lines').evaluate(el=>el.clientHeight>=52),'Long title '+width);
    await shot(width+'-long');
    await esc();
    await wait(row(5)+':focus');
    console.log('PASS',lang,width,height,'first/last assignment, long title, return offset',after.top-before.top);
  }
  await page.setViewportSize({width:1024,height:720});
  await click(row(1));
  await wait(current(7));
  assert(!await page.isVisible(star));
  await click('#free');
  await wait('#resume');
  await click('#resume');
  await wait(current(4));
  await back();
  await wait(kept);
  await click('#clearRecords');
  await click('#confirmClear');
  await wait(temporary);
  await wait(message);
  assert.deepEqual(edits,[]);
}

async function access({page,host,login,wait,click,guest,shot,edits,back,once}) {
  await login();
  await click('#task');
  await wait(row(9));
  assert.equal(await page.locator('.taskProgress.started').count(),0);
  for (const [id,status] of [[103,'cancelled'],[101,'wrong']]) {
    await click(row(9));
    await wait(current(1));
    await host('assignment',id,status);
    await back();
    await wait(row(8)+':focus');
    assert.match(await page.innerText(row(8)+' .taskRound'),/2/);
    await wait('#taskNotice');
    await host('assignment',id,'ready');
    await click('#task');
    await wait(row(9));
  }
  await click(row(9));
  await wait(current(1));
  await host('assignment',102,'expired');
  await wait('#retry');
  assert.equal(await page.locator(cursor+',.taskRow').count(),0);
  await click('#retry');
  await wait('#taskNotice');
  await shot('withdrawn');
  assert.equal(await page.locator('.taskRound').count(),0);
  assert.equal(await page.locator('.taskRow').count(),8);
  once('/study',reply=>{
    const data=JSON.parse(reply.body);
    data.choice='stale';
    reply.body=JSON.stringify(data);
  });
  await click(row(1));
  await wait('#retry');
  assert.equal(await page.locator(cursor).count(),0);
  await click('#retry');
  await wait(row(1));
  let signal, release;
  const pending = new Promise(done=>{signal=done;});
  const hold = new Promise(done=>{release=done;});
  once('/study',async()=>{signal(); await hold;});
  await click(row(1));
  await pending;
  await click('#logout');
  await guest();
  await login('B');
  release();
  await click('#task');
  await wait(row(3));
  assert.equal(await page.locator('.taskRow').count(),3);
  await host('exam','b',true);
  await guest();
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
        for (const test of [learn,tour,access]) ids.add(await fixture(browser,lang,key,test));
        assert.equal(ids.size,3);
      } finally { device('destroy',key); }
    }
  } finally { await browser.close(); }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},120000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
