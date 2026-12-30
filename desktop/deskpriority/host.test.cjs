'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {create}=require('./host.cjs');
const {entry,out,origin,home,logout}=require('../deskexit/session.cjs');
const {identity,prevented}=require('../desksession/native.cjs');

async function fixture(t) {
  const host=await create('en');
  t.after(()=>host.child.close());
  let serial=0;
  async function load(path,previous,form,explicitRetry=false) {
    const meta={path,explicitRetry,method:path==='/login'?'POST':'GET',type:'Document',requestId:'r'+(++serial),
      networkId:previous?.meta.networkId || 'n'+serial,redirectedRequestId:previous?.meta.requestId};
    return {meta,result:await host.document(meta,form)};
  }
  const follow=doc=>{
    assert.equal(doc.result.status,302);
    return load(doc.result.headers.Location,doc);
  };
  const first=await load(entry);
  const choice=first.result.body.match(/name="choice" value="([a-f0-9]+)"/)[1];
  await follow(await load('/login',null,{sample:'a',choice}));
  assert(host.token);
  return {host,g:host.gate,w:host.gate.win,load,follow};
}

test('last admission before native intent, including replacement while identity is OK',async t=>{
  const {host,g,load,follow}=await fixture(t);
  const started=Promise.withResolvers(),go=Promise.withResolvers();
  host.once('before-exit',async()=>{
    started.resolve();
    await go.promise;
  });
  const leave=load(out);
  await started.promise;
  assert.equal((await load(out)).result,null);
  assert(!g.n.exiting());
  await host.control('run',8109);
  await host.control('replace',8109,3208);
  assert.deepEqual(await host.send({op:'identity'}),[200,null]);
  go.resolve();
  assert.match((await leave).result.body,/exam entrance/);
  assert(!g.n.exiting());
  const first=await load(entry);
  assert.equal(first.result.headers.Location,entry+'exams/8109');
  const prior=await follow(first);
  await follow(prior);
  assert.equal(host.stage.state,'preparation');
  assert(!g.locked() && !host.trace.includes('native:logout'));
});

test('while signingOut the request filter still blocks everything except logout',async t=>{
  const {host,g,w,load}=await fixture(t);
  assert(w.frame(logout));
  await host.control('run',479);
  assert(g.n.exiting());
  for (const path of [entry,out]) {
    const {result}=await load(path);
    assert.match(result.body,/data-reason="locked"/);
    assert.doesNotMatch(result.body,/loginA|priorityRetry|data-exam=/);
    assert(!w.begin(home).allowed && !w.begin(home+'exams/479').allowed);
    assert(g.n.exiting());
  }
  assert.equal(host.stage,null);
  assert(!host.trace.includes('native:logout'));
  assert.deepEqual(await host.send({op:'identity'}),[409,'exam_active']);
});

test('no arbitrary navigation, formal requests remain limited, no old study after takeover',async t=>{
  const {host,g,w,load,follow}=await fixture(t);
  const token=host.token;
  for (const url of ['/priority','/change','/routes/check','/fixture-journal']) {
    assert(!w.begin(origin+url,'xhr','POST').allowed);
    assert(!w.begin(origin+url,'xhr','GET').allowed);
  }
  assert(!w.win.options.webPreferences.nodeIntegration && w.win.options.webPreferences.contextIsolation);
  await host.control('run',1761);
  const first=await load(entry);
  const elected=first.result.headers.Location;
  for (const path of [elected,elected+'?from=desk',entry+'exams/1762']) {
    assert.equal((await load(path)).result,null);
  }
  assert.equal((await load(elected,{meta:{...first.meta,networkId:'unrelated'}})).result,null);
  const exam=await follow(first);
  assert.match(exam.result.body,/data-desktop-exam/);
  assert(g.locked() && !w.close() && !w.frame(home));
  assert(!w.begin(identity,'xhr').allowed && !w.begin(logout).allowed);
  assert(!w.begin(home+'reading/42/ielts11_test1_reading/1').allowed);
  assert(prevented(w.wc,'context-menu'));
  assert(prevented(w.wc,'before-input-event',{}, {meta:true,control:true,code:'KeyD'}));
  assert.equal((await host.mock('/routes/snapshot','GET',token)).state,'exam');
  assert.equal((await load(out)).result,null);
  assert(!g.n.exiting());
  assert.equal(w.sync('exam-journal',JSON.stringify({answers:{}})),false);
});

test('late finished from the former sitting cannot unlock the successor',async t=>{
  const {host,g,w,load,follow}=await fixture(t);
  await host.control('run',9874);
  const first=await follow(await load(entry));
  const old=first.meta.path;
  assert(g.locked());
  await host.control('replace',9874,119);
  let previous;
  host.once(old,result=>{previous=result.headers['X-Desktop-Exam'][0];});
  const move=await load(old);
  assert.equal(previous,'finished');
  assert(!g.locked());
  const preparation=await follow(move);
  assert.equal(host.stage.state,'preparation');
  await host.control('activate',119);
  await load(preparation.meta.path);
  assert.equal(host.stage.state,'active');
  g.n.get('exam').observe(g.n.session,origin,origin+old,previous);
  assert(g.locked() && !w.close());
  assert(!w.begin(origin+old).allowed);
  assert.equal((await load(old)).result,null);
});

test('exit timeout, reopening and explicit retry keep the native evidence fence',async t=>{
  const {host,g,load,follow}=await fixture(t);
  host.once(out,()=> 'timeout');
  const failure=await load(out);
  assert.match(failure.result.body,/data-reason="exit"/);
  assert(g.n.exiting() && g.pending);
  assert(g.close());
  g.open();
  const reopen=await load(entry);
  assert.match(reopen.result.body,/data-reason="exit"/);
  assert.equal(host.trace.filter(s=>s==='native:logout').length,1);
  assert.match((await load(out)).result.body,/data-reason="exit"/);
  assert.equal(host.trace.filter(s=>s==='native:logout').length,1);
  const retry=await load(out,null,null,true);
  assert(g.n.exiting());
  const landing=await follow(retry);
  assert.match(landing.result.body,/loginB/);
  assert(!g.n.exiting() && !g.pending);
  assert.deepEqual(host.trace.slice(-3),['exit:302','exit:follow','exit:anonymous']);
});

test('drop during departure and closed channel never begin native logout',async t=>{
  const {host,load,g}=await fixture(t);
  host.once('before-exit',()=> 'drop');
  assert.match((await load(out)).result.body,/data-reason="exit"/);
  await host.control('pause',true);
  assert.match((await load(out,null,null,true)).result.body,/data-reason="exit"/);
  await host.control('pause',false);
  await host.control('upgrade',true);
  assert.match((await load(out,null,null,true)).result.body,/data-reason="exit"/);
  assert(!host.trace.includes('native:logout') && !g.n.exiting());
});

test('expiry in the last read cannot turn the old document into an anonymous handoff',async t=>{
  const {host,g,load}=await fixture(t);
  host.once('before-exit',()=>host.control('expire'));
  const result=await load(out);
  assert.match(result.result.body,/data-reason="changed"/);
  assert(!g.n.exiting() && !host.trace.includes('native:logout'));
});

test('an exam GET delayed across a new login must not expose the old examination',async t=>{
  const {host,load,follow}=await fixture(t);
  await host.control('run',772);
  const entryDoc=await load(entry);
  host.once(entryDoc.result.headers.Location,()=>host.control('relogin','a'));
  const result=await follow(entryDoc);
  assert.match(result.result.body,/data-reason="changed"/);
  assert(!host.stage && !result.result.body.includes('data-exam='));
});
