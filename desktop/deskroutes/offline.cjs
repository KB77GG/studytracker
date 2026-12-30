'use strict';
// Independent host for the desk. Do not widen the original D5.42 request list.
const assert = require('node:assert/strict');
const {execFileSync,spawn} = require('node:child_process');
const {realpathSync,statSync} = require('node:fs');
const {join,resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,CHROME,D43,T43,HOME,TMPDIR} = process.env;
assert.equal(realpathSync(resolve(__dirname,'../..')),D43);
assert(realpathSync(TMPDIR).startsWith(T43+'/work/tmp/verify-deskroutes.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);
const device = (...args) => execFileSync(P,['-IB',join(__dirname,'../retain/device.py'),...args],{encoding:'utf8'}).trim();
const read = /^\/(?:entry|catalog\?scope=(?:free|task)|routes\/snapshot|host\.js|static\/js\/(?:desk_v2_rail|desk_v2|desktop_desk|desktop_records|desktop_desk_nav)\.js|static\/css\/(?:desk_v2|desktop_theme|desktop_gallery|desktop_desk|desktop_records|desktop_tasks|desktop_polish)\.css|(?:reader|shelf|marks|notes|contexts|resume|retain|taskdesk|taskreview|taskresume|taskcare|deskentry|deskroutes)\.(?:css|js))?$/;
const post = /^\/(?:routes\/(?:paper|check)|login|logout|change|study|check|return|review|retain|marks|saved|locate|context)$/;

async function fixture(browser,lang,viewport,test) {
  const key = device('create');
  const child = spawn(P,['-IB',join(__dirname,'bridge.py'),key],{stdio:['pipe','pipe','inherit']});
  const stream = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const exit = new Promise(done=>child.once('exit',done));
  let queue = Promise.resolve();
  const send = packet => queue = queue.then(async () => {
    child.stdin.write(JSON.stringify(packet)+'\n');
    const result = await stream.next();
    assert(!result.done);
    return JSON.parse(result.value);
  });
  const control = async (control,...args) => assert.deepEqual(await send({control,args}),{ok:true});
  const context = await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false,viewport});
  const planted = test.name==='storage';
  const fake = 'paper-v2:demo-a-zh:reading:ielts11_test1_reading:41:2';
  if (planted) await context.addInitScript(key=>{
    sessionStorage.setItem('desktop-reenter','1');
    sessionStorage.setItem('desk-return','foreign');
    localStorage.setItem('practice-owner-v2','previous');
    localStorage.setItem(key,JSON.stringify({id:'existing',version:1}));
    localStorage.setItem(key+':existing:progress',JSON.stringify({total:1}));
    localStorage.setItem(key+':existing:answers',JSON.stringify({'1':'B'}));
  },fake);
  const page = await context.newPage();
  const calls = [], writes = [], errors = [], hooks = [];
  const once = (path,fn) => hooks.push({path,fn});
  const origin = 'https://'+lang+'.desk.invalid';
  const shot = name => page.screenshot({path:join(TMPDIR,lang+'-'+viewport.width+'-'+name+'.png')});
  const verify = async () => {
    assert.deepEqual(errors,[]);
    assert.equal(hooks.length,0);
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async () => [history.state,window.name,localStorage.length,
      sessionStorage.length,(await indexedDB.databases()).length,(await caches.keys()).length]),[null,'',planted?4:0,planted?2:0,0,0]);
    if (planted) assert.deepEqual(await page.evaluate(key=>[sessionStorage['desktop-reenter'],
      sessionStorage['desk-return'],localStorage['practice-owner-v2'],localStorage[key],
      localStorage[key+':existing:answers'],localStorage[key+':existing:progress']],fake),
      ['1','foreign','previous','{"id":"existing","version":1}','{"1":"B"}','{"total":1}']);
  };
  page.setDefaultTimeout(4800);
  page.on('pageerror',error=>errors.push(error.stack));
  await context.route('**/*',async route => {
    try {
      const req = route.request(), url = new URL(req.url()), method = req.method();
      const path = url.pathname+url.search, body = req.postDataJSON(), headers = req.headers();
      assert.equal(url.origin,origin);
      assert(method==='GET' ? read.test(path) : method==='POST' && post.test(path),path);
      assert(!headers.cookie && !headers.authorization);
      const session = headers['x-rehearsal'];
      if (path.startsWith('/catalog') || path.startsWith('/routes/') || method==='POST' && path!=='/login') assert(session);
      calls.push(path);
      const result = await send({lang,path,method,body,headers:session?{'X-Rehearsal':session}:{}});
      assert.equal(result.headers['cache-control'],'private, no-store');
      assert(!result.body.includes('PRIVATE_SENTINEL'));
      if (path==='/change') writes.push([body.scope,body.action,result.status]);
      if (path==='/check' && body.revision===undefined) assert(!result.body.includes('"receipt"'));
      const index = hooks.findIndex(h=>h.path===path);
      if (index!==-1 && await hooks.splice(index,1)[0].fn(result,body)==='drop') return await route.abort();
      await route.fulfill(result);
    } catch (error) {
      if (!page.isClosed()) errors.push(error.stack);
      await route.abort().catch(()=>{});
    }
  });
  try {
    if (test.omit) once(test.omit,async ()=>'drop');
    await page.goto(origin);
    await test({page,lang,control,shot,verify,once,writes,calls,narrow:viewport.width<=800});
    await verify();
    console.log('PASS',test.name,lang,viewport.width,viewport.height,calls.length,'requests',writes.length,'edits');
  } catch (error) {
    console.error(test.name,lang,viewport.width,calls.slice(-8),errors,(await page.innerText('body')).slice(0,200));
    await shot('error');
    console.error(await page.evaluate(()=>[document.body.dataset.surface,document.activeElement.id]));
    throw error;
  } finally {
    await context.close();
    try {
      await queue.finally(()=>child.stdin.end());
      assert.equal(await exit,0);
    } finally { device('destroy',key); }
  }
}

async function run(tests) {
  console.log('Offline evidence',TMPDIR);
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version());
  try {
    for (const [test,lang,width,height] of tests) await fixture(browser,lang,{width,height},test);
  } finally { await browser.close(); }
}
module.exports = {run};
