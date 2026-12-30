'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs'), path=require('node:path');
const {native}=require('../desksession/native.cjs');
const {Exit,entry,out,origin,home,logout,exam}=require('./session.cjs');
const {create}=require('./host.cjs');
const start=id=>({type:'Document',path:out,method:'GET',requestId:id+'.0',networkId:String(id)});
const next=id=>({...start(id),path:entry,requestId:id+'.1',redirectedRequestId:id+'.0'});
const ok={status:302,headers:{Location:[entry]}};
const guest={status:200,state:'guest'};
const mounted={state:'guest',choice:'only-after-confirmation'};
const newExit=async()=>new Exit(await native());

test('production policy rejects mock/bootstrap traffic and non-document exits',async()=>{
  const g=await newExit(), w=g.win;
  for (const [method,type] of [['GET','xhr'],['GET','subFrame'],['POST','mainFrame']])
    assert(!w.begin(logout,type,method).allowed);
  for (const route of ['/exit.js','/reader.js','/host.js','/deskentry.js','/exit.css'])
    assert(!w.begin(origin+route,route.endsWith('css')?'stylesheet':'script').allowed);
  for (const route of ['/catalog?scope=free','/routes/snapshot','/entry'])
    assert(!w.begin(origin+route,'xhr').allowed);
  for (const route of ['/login','/logout','/check','/change','/retain','/study','/routes/paper'])
    assert(!w.begin(origin+route,'xhr','POST').allowed);
  for (const url of [home+'#free',logout+'?x',origin+'/logout']) assert(!w.frame(url));
  assert(!g.begin({...start(1),method:'POST'}) && !g.n.exiting());
  assert(!g.begin({...start(1),type:'Fetch'}) && !g.n.exiting());
  assert(w.begin(origin+'/api/practice/identity','xhr').allowed);
});

test('latest exact native request, no unpaired redirect or early handover',async()=>{
  const g=await newExit(), t=g.begin(start(1));
  assert(t && !g.begin(start(2)));
  assert(!g.follow(t,next(1)) && g.n.exiting());
  assert(g.receive(t,ok));
  assert(!g.finish(t,guest,mounted));
  for (const diff of [{networkId:'2'},{redirectedRequestId:'2.0'},{path:entry+'?q'},
    {method:'POST'},{type:'XHR'}]) assert(!g.follow(t,{...next(1),...diff}));
  assert(!g.win.begin(home).allowed);
  assert(g.follow(t,next(1)) && !g.n.exiting() && g.pending);
  assert(g.win.begin(home).allowed && !g.follow(t,next(1)));
  assert(g.finish(t,guest,mounted) && !g.pending);
  assert(!g.finish(t,guest,mounted));
});

test('loss before and after the 302, late hooks, retry and close before landing',async()=>{
  const g=await newExit();
  let id=0;
  for (const gotHeaders of [false,true]) {
    const a=g.begin(start(++id));
    if (gotHeaders) assert(g.receive(a,ok));
    g.n.clock.fire(8000);
    assert(!g.follow(a,next(id)));
    assert(g.pending && g.n.exiting());
    assert(!g.receive(a,ok));
    g.fail(a);
    const b=g.begin(start(++id));
    a.req.redirect(home); a.req.fail();
    assert(!g.receive(a,ok));
    assert(g.receive(b,ok));
    assert(g.follow(b,next(id)));
    assert(g.close() && g.open()===out);
    assert(!g.finish(b,guest,mounted) && g.pending);
  }
  const now=g.begin(start(++id));
  assert(g.receive(now,ok) && g.follow(now,next(id)) && g.finish(now,guest,mounted));
});

test('reject malformed redirect, journal cleanup failure, wrong or absent anonymous landing',async()=>{
  const g=await newExit();
  let id=0;
  for (const result of [
    ...[200,301,303,401,503].map(status=>({...ok,status})),
    ...[[],[entry,entry],['/login'],[home+'#free'],[entry+'?x']].map(Location=>({status:302,headers:{Location}})),
    {status:302,headers:{Location:[entry],location:[entry]}}
  ]) {
    const t=g.begin(start(++id));
    assert(!g.receive(t,result) && !g.follow(t,next(id)) && g.n.exiting());
  }
  const journal=path.join(g.n.profile,'exam-'+'a'.repeat(64)+'-reading');
  fs.mkdirSync(journal);
  assert(!g.receive(g.begin(start(++id)),ok));
  fs.rmdirSync(journal);
  for (const [landing,mount] of [[guest,{}],[guest,{state:'desk'}],[{status:200,state:'desk'},mounted],
      ...[401,403,409,426,503].map(status=>[{status,state:'guest'},mounted])]) {
    const t=g.begin(start(++id));
    assert(g.receive(t,{status:302,headers:{location:[home]}}) && g.follow(t,next(id)));
    assert(!g.finish(t,landing,mount) && g.pending);
  }
});

test('ordinary close, decision before navigation, and close after intent',async()=>{
  const g=await newExit();
  assert(g.close() && g.open()===entry);
  g.note('uncertain'); g.note('intent');
  assert(!g.begin(start(1)) && !g.n.exiting());
  assert(g.close() && g.open()===entry && g.unresolved);
  g.note('settled');
  assert(g.close() && g.open()===out);
  assert(g.begin(start(2)) && g.n.exiting());
  assert(g.close() && g.open()===out);
  assert.equal(g.win.target(),logout);
});

test('real exam lock wins, no synthetic finish, late takeover stays blocked',async()=>{
  const g=await newExit();
  const active=g.win.begin(exam);
  active.receive(200,{'X-Desktop-Exam':['active']});
  assert(g.locked() && !g.begin(start(1)) && !g.n.exiting());
  assert(!g.close() && g.win.begin(home).allowed);
  assert.equal(g.takeover(),entry);
  assert(g.locked());
  const late=await newExit();
  const t=late.begin(start(1));
  assert(late.receive(t,ok));
  late.takeover();
  assert(late.n.exiting() && !late.win.frame(home));
  assert(!late.follow(t,next(1)) && !late.finish(t,guest,mounted));
});

test('the same Flask client receives native headers, fresh home GET, and exam preflight',async()=>{
  const host=await create('zh');
  try {
    const doc=await host.document({...start(1),path:entry});
    const choice=doc.body.match(/name="choice" value="([0-9a-f]+)"/)[1];
    const login=await host.document({...start(2),path:'/login',method:'POST'},{choice,sample:'a'});
    assert.equal(login.status,302);
    assert((await host.document(next(2))).body.includes('id="deskFree"'));
    await host.control('run');
    const answer=await host.document(start(3));
    assert(answer.body.includes('examGate'));
    assert(!host.gate.n.exiting());
    assert.equal((await host.send({op:'access'})).state,'exam');
    await host.document({...start(4),path:entry});
    assert(host.trace.includes('home:exam'));
  } finally { await host.child.close(); }
});
