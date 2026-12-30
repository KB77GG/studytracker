'use strict';
const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {native,prevented,origin,home,logout,exam,identity} = require('./native.cjs');
const entry = new URL(home).pathname;
const ok = {Location:[entry]};
const state = value => ({'X-Desktop-Exam':[value]});

test('main-frame scope, CSP, channel and navigation history', async () => {
  const n=await native(), w=n.open();
  assert.equal(w.target(),home);
  assert.throws(()=>n.get('session').labSession(origin));
  const prefs=w.win.options.webPreferences;
  assert(prefs.sandbox && prefs.contextIsolation && prefs.webSecurity);
  assert(!prefs.nodeIntegration && !prefs.webviewTag && !prefs.devTools);
  assert.equal(w.wc.open().action,'deny');
  assert(prevented(w.wc,'will-attach-webview'));
  assert(prevented(n.session,'will-download'));
  assert.equal(n.hooks.PermissionCheck(),false);
  assert(w.frame(home) && !w.frame(home,false));
  for (const url of [home+'#free',home+'?read=1',origin+'/study','https://zh.desk.invalid/']) {
    assert(!w.frame(url));
    assert(!w.begin(url).allowed);
  }
  assert(!w.begin(home,'subFrame').allowed);
  assert(!w.begin(logout,'xhr').allowed);
  assert(!w.begin(logout,'mainFrame','POST').allowed);
  assert(w.begin(origin+'/login','mainFrame','POST').allowed);
  assert(!w.begin(origin+'/login','xhr','POST').allowed);
  const req=w.begin(home);
  assert(req.allowed);
  const csp=req.receive(200).responseHeaders['Content-Security-Policy'][0];
  assert.match(csp,/frame-src 'none'/);
  assert.match(csp,/script-src 'self' 'sha256-/);
  const headers=w.begin(identity,'xhr').headers({'x-studytracker-client':'old'}).requestHeaders;
  assert.deepEqual(Object.keys(headers),['X-StudyTracker-Client']);
  assert.equal(headers['X-StudyTracker-Client'],'desktop/'+require('../package.json').version);
  w.commit(home);
  w.wc.emit('did-navigate-in-page',{},home+'#free');
  assert.equal(w.wc.navigationHistory.count,1);
  w.commit(home+'reading/42/ielts11_test1_reading/1');
  assert.equal(w.wc.navigationHistory.count,2);
  w.wc.emit('did-fail-load',{},-106,'',home,true);
  assert.equal(w.target(),n.get('offline').offlinePage(origin));
});

test('preload shields the real anchor only, ordinary close and close during exit differ', async () => {
  const n=await native(), old=n.open();
  old.commit(home);
  assert(old.close());
  assert(!n.exiting());
  const w=n.open();
  assert.equal(w.target(),home);
  w.commit(home);
  const body={style:{},append(node){this.notice=node;}};
  let capture;
  await w.preload({
    window:{addEventListener(name,handler,early){assert.equal(name,'click');assert(early);capture=handler;}},
    document:{body,createElement:()=>({style:{},setAttribute(){}})}
  });
  const click=(href,options={})=>capture({button:0,target:{closest:()=>({href})},...options});
  click(origin+'/logout');
  click(logout,{defaultPrevented:true});
  click(logout,{metaKey:true});
  assert.equal(body.style.visibility,undefined);
  click(logout);
  assert.equal(body.style.visibility,'hidden');
  assert.match(body.notice.textContent,/正在退出/);
  assert(!n.exiting()); // Changing the DOM does not commit a navigation intent.
  assert(w.frame(logout) && n.exiting());
  assert(w.close());
  assert.equal(n.open().target(),logout);
});

test('8s deadline, old success/error, no follow-up, failure then confirmed retry', async () => {
  const n=await native(), w=n.open();
  w.commit(home);
  assert(w.frame(logout));
  const old=w.begin(logout);
  assert(old.allowed);
  n.clock.fire(8000);
  const fallback=n.get('offline').offlinePage(origin,true);
  assert.equal(w.target(),fallback);
  assert.deepEqual([...decodeURIComponent(fallback).matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[logout]);
  assert(w.begin(fallback).allowed && !w.begin(fallback,'subFrame').allowed);
  assert(!w.begin(home).allowed && !w.begin(identity,'xhr').allowed);
  assert(!w.frame(home) && !w.begin(origin+'/login','mainFrame','POST').allowed);
  const retry=w.begin(logout);
  assert(retry.allowed && old.receive(302,ok).cancel);
  old.fail(); old.redirect(home);
  assert(n.exiting());
  assert.equal(n.clock.count(8000),1);
  assert(!retry.receive(302,ok).cancel && n.exiting());
  retry.fail();
  assert(n.exiting());
  const final=w.begin(logout);
  assert(final.allowed && !final.receive(302,{Location:[home]}).cancel);
  assert(n.exiting());
  final.redirect(home);
  assert(!n.exiting() && w.begin(home).allowed);
  const loads=w.wc.loads.length;
  old.fail(); retry.fail();
  assert(old.receive(302,ok).cancel);
  assert.equal(w.wc.loads.length,loads);
  assert.equal(n.clock.count(8000),0);
});

test('refuse invalid confirmations and journal cleanup failure, retain device on success', async () => {
  const n=await native(), w=n.open();
  const journal=path.join(n.profile,'exam-'+'b'.repeat(64)+'-reading');
  fs.mkdirSync(journal);
  for (const [status,target] of [[200,[entry]],[503,[]],[301,[entry]],[302,['/login']],
    [302,[entry,entry]],[302,[entry+'?x']],[302,[entry]]]) {
    const request=w.begin(logout);
    assert(request.allowed && request.receive(status,{Location:target}).cancel);
    assert(n.exiting());
    assert.equal(w.target(),n.get('offline').offlinePage(origin,true));
  }
  fs.rmdirSync(journal);
  fs.writeFileSync(journal,'{}',{flag:'wx',mode:0o600});
  const request=w.begin(logout);
  assert(request.allowed && !request.receive(302,ok).cancel);
  assert(!fs.existsSync(journal));
  assert(fs.existsSync(path.join(n.profile,'exam-device')));
  request.redirect(home);
  assert(!n.exiting());
});

test('secure response checks are separate from the HTTP lab path', async () => {
  const n=await native(), secure=n.get('secure'), base=origin.replace('http:','https:');
  const marker={'X-StudyTracker-Desktop':['1']};
  const check=(code,headers,type='mainFrame')=>secure.desktopResponse(base,base+entry,type,code,headers);
  assert(!check(200,{}));
  assert(check(200,marker));
  assert(check(302,{...marker,...ok}));
  assert(!check(302,{...marker,...ok},'xhr'));
  assert(!check(307,{...marker,...ok}));
  assert(!check(302,{...marker,Location:['/login']}));
  assert(check(302,{...marker,Location:[entry+'exams/71']}));
});

test('409 is not a native lock. Active headers pin the session until matching finished', async () => {
  const n=await native(), w=n.open(), other=await native();
  w.commit(home);
  assert(!w.begin(identity,'xhr').receive(409,state('active')).cancel);
  assert(w.begin(logout,'xhr').allowed===false && w.begin(identity,'xhr').allowed);
  assert(w.begin(exam).allowed);
  w.begin(exam).receive(200,state('active'));
  assert(!w.begin(identity,'xhr').allowed && !w.begin(logout).allowed);
  assert(!w.close());
  assert(!n.exiting());
  assert(w.begin(home).allowed);
  const peer=other.open();
  assert(peer.begin(identity,'xhr').allowed && peer.close());
  w.commit(exam);
  assert(!w.frame(home) && !w.frame(logout) && w.frame(exam));
  assert(!w.begin(exam+'0').allowed);
  assert(!w.begin(origin+'/static/js/desk.js','script').allowed);
  assert(w.begin(origin+'/static/js/desktop_exam_guard.js','script').allowed);
  assert(prevented(w.wc,'context-menu'));
  assert(prevented(w.wc,'before-input-event',{}, {control:true,meta:true,code:'KeyD'}));
  assert(!w.close());
  assert.equal(w.wc.messages.at(-1)[0],'exam-close');
  w.begin(exam).receive(401,{});
  n.get('exam').observe(n.session,origin,home+'exams/72','finished');
  assert(!w.close() && !n.exiting());
  w.begin(exam).receive(200,state('finished'));
  assert(w.close() && n.clock.count(150)===0);
  assert.equal(n.powerMonitor.listenerCount('resume'),0);
});

test('app quit differs from closing an active exam window', async () => {
  const n=await native(), w=n.open();
  w.begin(exam).receive(200,state('active'));
  w.commit(exam);
  assert(!w.close());
  n.app.emit('before-quit');
  assert(w.close() && !n.exiting());
});

test('desk: account verification, write gate, lost focus and page restoration', async()=>{
  const vm=require('node:vm');
  const n=await native(), w=n.open();
  w.commit(home);
  w.win.emit('blur');
  n.powerMonitor.emit('suspend');
  n.powerMonitor.emit('resume');
  assert.equal(w.wc.messages.length,0);
  const source=fs.readFileSync(path.resolve(__dirname,'../../static/js/practice_account.js'),'utf8');
  function desk() {
    const events={}, storage=new Map(), style={}, visits=[], requests=[], window={};
    const on=(key,fn)=>{events[key]=fn;};
    const store={removeItem:k=>storage.delete(k),setItem:(k,v)=>storage.set(k,v),getItem:k=>storage.get(k)};
    let reply;
    vm.runInNewContext(source,{
      window,localStorage:store,sessionStorage:store,AbortSignal,
      addEventListener:on,setInterval(fn,ms){assert.equal(ms,30000);on('tick',fn);},
      location:{pathname:entry,replace:url=>visits.push(url)},
      document:{currentScript:{dataset:{owner:'fixture'}},documentElement:{style},
        addEventListener:on,hidden:false,querySelectorAll:()=>[]},
      fetch(url,opts){requests.push([url,opts.headers['X-Practice-Owner']]);return reply();}
    });
    return {account:window.PracticeAccount,events,visits,style,storage,requests,set:fn=>{reply=fn;}};
  }
  const d=desk();
  d.set(()=>Response.json({error:'exam_active'},{status:409}));
  const response=await d.account.request('/api/practice/tasks',{method:'GET'});
  assert.equal(response.status,409);
  assert.equal(d.visits.length,0);
  await assert.rejects(d.account.request('/unused',{method:'POST'}),/identity_changed/);
  assert.deepEqual(d.requests,[['/api/practice/tasks','fixture'],['/api/practice/identity','fixture']]);
  assert.deepEqual(d.visits,[entry]);
  assert.equal(d.style.visibility,'hidden');
  assert(!d.storage.has('desktop-reenter'));
  const p=desk(), held=Promise.withResolvers();
  p.set(()=>held.promise);
  const old=p.events.focus();
  p.events.pagehide();
  held.resolve(Response.json({ok:true,owner_key:'fixture'}));
  await old;
  assert.equal(p.style.visibility,'hidden');
  p.set(()=>Response.json({error:'login_required'},{status:401}));
  await p.events.tick();
  assert.deepEqual(p.visits,[entry]);
  assert.equal(p.storage.get('desktop-reenter'),'1');
  const fresh=desk();
  fresh.set(()=>Response.json({error:'down'},{status:503}));
  await fresh.events.tick();
  assert.equal(fresh.style.visibility,undefined);
  assert.equal(fresh.visits.length,0);
});
