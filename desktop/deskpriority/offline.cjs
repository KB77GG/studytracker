'use strict';
// Fetch interception includes redirect follow-ups, which page.route can miss.
// Browser origin stays .invalid. No browser cookies, proxy, listener or live IPC.
const assert=require('node:assert/strict');
const {join,resolve}=require('node:path');
const {statSync,readFileSync,realpathSync}=require('node:fs');
const {chromium}=require('playwright');
const {create}=require('./host.cjs');
const {init,forward,resource,examResource}=require('./exam.cjs');
const {entry,out}=require('../deskexit/session.cjs');
const {D46,T46,T44,CHROME,HOME,TMPDIR}=process.env;
assert.equal(realpathSync(resolve(__dirname,'../..')),D46);
assert.equal(T44,T46);
assert(realpathSync(TMPDIR).startsWith(T46+'/work/tmp/verify-desksession.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

async function install(context,host,errors) {
  const site='https://'+host.lang+'.desk.invalid';
  const page=await context.newPage(), win=host.gate.win;
  const c=await context.newCDPSession(page);
  page.setDefaultTimeout(6500);
  page.on('pageerror',error=>errors.push(error.stack));
  const id=(await c.send('Page.getFrameTree')).frameTree.frame.id;
  await page.addInitScript({content:init()});
  forward(win,page,errors);
  // Test-only one-way observations, no page-selected target or response.
  await c.send('Runtime.enable');
  await c.send('Runtime.addBinding',{name:'__fixtureExit'});
  c.on('Runtime.bindingCalled',event=>{
    if (event.name==='__fixtureExit' && win===host.gate.win) host.note(event.payload);
  });
  // CDP distinguishes clicking the retry link from reloading its URL.
  let retryLink=false;
  await c.send('Page.enable');
  c.on('Page.frameRequestedNavigation',event=>{
    if (event.frameId===id) retryLink=host.retry && event.reason==='anchorClick' && event.url===site+out;
  });
  await c.send('Fetch.enable',{patterns:[{urlPattern:'*'}]});
  c.on('Fetch.requestPaused',async event=>{
    const {requestId,networkId,redirectedRequestId,request,type=event.resourceType,frameId}=event;
    const {method,postData}=request, url=new URL(request.url), path=url.pathname+url.search;
    const abort=()=>c.send('Fetch.failRequest',{requestId,errorReason:'BlockedByClient'}).catch(()=>{});
    const current=()=>!page.isClosed() && win===host.gate.win;
    try {
      if (!current() || frameId!==id || url.origin!==site || url.username || url.password) return abort();
      const headers=Object.fromEntries(Object.entries(request.headers).map(([k,v])=>[k.toLowerCase(),v]));
      assert(!headers.cookie && !headers.authorization);
      const token=headers['x-rehearsal'];
      let result;
      host.calls.push(path);
      if (type==='Document') {
        if (url.hash || method==='GET' && postData) return abort();
        const fields=new URLSearchParams(postData);
        if (method==='POST' && (fields.size!==2 || !fields.has('sample') || !fields.has('choice'))) return abort();
        const form=postData?Object.fromEntries(fields):undefined;
        const explicitRetry=retryLink && path===out;
        retryLink=false;
        result=await host.document({requestId,networkId,redirectedRequestId,path,method,type,explicitRetry},form);
      } else if (method==='GET' && ['/exit.css','/exit.js','/priority.css','/priority.js'].includes(path)) {
        const base=path.startsWith('/exit.')?'../deskexit':'.';
        result=resource(readFileSync(join(__dirname,base,path.slice(1)),'utf8'),
          path.endsWith('.js')?'text/javascript':'text/css');
      } else if (host.stage) {
        result=await examResource(host,path,type,method,headers,postData?JSON.parse(postData):null);
      } else if (['Stylesheet','Script','Fetch','XHR'].includes(type)) {
        if (host.disconnected && token) return abort();
        const body=postData?JSON.parse(postData):undefined;
        result=await host.mock(path,method,token,body);
        if (result) result.headers['X-Fixture-State']=result.state;
      } else return abort();
      if (!current() || !result) return abort();
      const responseHeaders=Object.entries(result.headers).map(([name,value])=>({name,value}));
      await c.send('Fetch.fulfillRequest',{requestId,responseCode:result.status,responseHeaders,
        body:Buffer.from(result.body).toString('base64')});
    } catch (error) {
      if (current() && !/Invalid InterceptionId|Invalid interception id/.test(error.message)) errors.push(error.stack);
      await abort();
    }
  });
  return {page,site};
}

async function fixture(browser,test,lang,width,height) {
  const context=await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false,
    viewport:{width,height}});
  const host=await create(lang), errors=[];
  const {calls,trace,writes,once,control}=host;
  const f={calls,trace,writes,once,control,lang,narrow:width<=800,host,
    async open(path) {
      const {page,site}=await install(context,host,errors);
      f.page=page;
      await page.goto(site+path);
      return page;
    },
    async reopen(){
      const page=f.page;
      if (!host.gate.close()) return false;
      await page.close();
      host.version++;
      host.next=null;
      host.retry=false;
      host.gate.open();
      // Intercept the simulated shell's automatic logout retry. Only an
      // explicit confirmation may dispatch it, after a fresh admission read.
      return f.open(entry);
    },
    shot:name=>f.page.screenshot({path:join(TMPDIR,lang+'-'+width+'-'+name+'.png')}),
    async verify(){
      assert.deepEqual(errors,[]);
      assert.equal(host.hooks.length,0);
      assert.deepEqual(await context.cookies(),[]);
      const info=await f.page.evaluate(async()=>[window.name,localStorage.length,
        (await indexedDB.databases()).length,(await caches.keys()).length,
        Object.keys(sessionStorage),typeof window.ipcRenderer,typeof window.require]);
      const keys=info.splice(4,1)[0];
      assert.deepEqual(info,['',0,0,0,'undefined','undefined']);
      for (const key of keys) assert(host.stage && (key==='exam-delivery' ||
        /^[a-f0-9]{32}:\/practice\/desktop\/exams\/[1-9]\d*\/(reading|listening)$/.test(key)));
    }};
  try {
    await f.open(entry);
    await test(f);
    await f.verify();
    console.log('PASS',test.name,lang,width,calls.length,'requests',writes.length,'edits',trace.join(' '));
  } catch (error) {
    console.error(test.name,lang,width,calls.slice(-10),trace,errors);
    if (f.page) await f.shot('error').catch(()=>{});
    throw error;
  } finally {
    await context.close();
    await host.child.close();
  }
}

async function run(tests) {
  console.log('Offline evidence',TMPDIR);
  const browser=await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  try {
    console.log('Chromium',browser.version());
    for (const args of tests) await fixture(browser,...args);
  } finally { await browser.close(); }
}
module.exports={run};
