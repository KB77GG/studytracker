'use strict';
const assert=require('node:assert/strict');
const {run}=require('./offline.cjs');
const {entry,out}=require('../deskexit/session.cjs');
const {student,here}=require('../studyflow/student.cjs');

const path=id=>entry+'exams/'+id;
const trial='[name=trial][value="1"]', task='#taskResults [data-task-id="42"]';
const trigger=(page,name)=>page.evaluate(event=>{
  const target=['freeze','resume','visibilitychange'].includes(event)?document:window;
  target.dispatchEvent(event==='pageshow'?new PageTransitionEvent(event,{persisted:true}):new Event(event));
},name);
function hold(f,path,action) {
  const start=Promise.withResolvers(), release=Promise.withResolvers();
  f.once(path,async()=>{start.resolve();await release.promise;return action;});
  return {wait:()=>Promise.race([start.promise,new Promise((_,fail)=>
    setTimeout(()=>fail(Error('Not seen: '+path)),4500).unref())]),release:release.resolve};
}

async function enter(f) {
  const s=student(f);
  await s.click('#loginA');
  await s.wait('#deskFree');
  return s;
}
async function read(s,n=1) {
  await s.click('#deskFree');
  await s.wait('#search');
  await s.page.fill('#search','C12T5P1');
  await s.page.press('#search','Enter');
  await s.wait(here(1));
  if (n!==1) await s.pick(n);
}
async function active(f,id) {
  const {page,host}=f;
  await page.waitForSelector('body[data-desktop-exam]');
  await page.waitForSelector('#intro:not([hidden]),#desk:not([hidden])');
  assert.equal(new URL(page.url()).pathname,path(id));
  assert.equal(host.stage.state,'active');
  assert(host.gate.locked() && !host.gate.n.exiting());
  assert.equal(await f.reopen(),false);
  assert.equal(await page.locator('#deskFree,#study,#loginA,[name=trial],#paperLogout').count(),0);
  assert(!f.trace.includes('native:logout'));
}
async function cover(s) {
  await s.wait('#priorityGate[open]');
  for (const selector of ['#deskFree','#student','#study','#paperContent','#retrySave','#loginB'])
    await s.hidden(selector);
}
async function access(f) {
  const s=await enter(f);
  await read(s,8);
  await s.original(8);
  await trigger(s.page,'offline');
  await cover(s); await s.fit('#priorityRetry');
  await f.shot('offline');
  await s.click('#priorityRetry');
  await s.wait(here(8));
  await trigger(s.page,'freeze');
  await cover(s);
  await trigger(s.page,'resume');
  await s.wait(here(8));
  await s.click('#logout');
  await s.wait('#welcome #loginB');
  assert.deepEqual(f.trace.slice(-4),['native:logout','exit:302','exit:follow','exit:anonymous']);
}
async function reading(f) {
  const s=await enter(f);
  await read(s);
  await f.control('run',6235);
  await active(f,6235);
  await f.shot('exam');
  if (!await s.page.isVisible('#desk')) {
    await s.click('#pledge');
    await s.click('#prepare');
  }
  await s.wait('#units .unit');
  await s.wait('#clock');
  assert.equal(await s.text('#count'),'已答 0 / 1');
}
async function keyboard(f) {
  const s=await enter(f), {page}=s;
  if (s.zh) await read(s); else { await s.click(task); await s.click(trial); }
  await trigger(page,'freeze');
  await cover(s);
  f.once('/check',()=> 'drop');
  await trigger(page,'resume');
  await s.wait('html[data-shield][data-priority=network] #priorityRetry');
  await s.fit('#priorityRetry');
  const n=s.count('/priority');
  await page.keyboard.press(s.zh?'Enter':'Space');
  await s.wait(s.zh?here(1):trial+':checked');
  assert(s.count('/priority')>n);
  assert(!s.writes.length && !s.count(out));
}
async function admission(f) {
  const s=await enter(f);
  await s.click(task); await s.click(trial);
  for (const reason of ['pause','upgrade']) {
    await f.control(reason,true);
    assert.deepEqual(await f.host.send({op:'identity'}),[200,null]);
    await trigger(s.page,'blur'); await cover(s);
    await trigger(s.page,'focus');
    await s.wait('html[data-priority=closed] #priorityRetry');
    await f.control(reason,false);
    await s.click('#priorityRetry');
    await s.wait(trial+':checked');
  }
  await f.control('relogin',s.zh?'a':'b');
  await trigger(s.page,'online');
  await s.wait('html[data-priority=changed] #priorityGate');
  await cover(s);
  await s.hidden('#priorityRetry');
  assert.equal(s.count(out),0);
}
async function returnPage(f) {
  const s=await enter(f);
  await read(s);
  const prior=f.host.token;
  await trigger(s.page,'pageshow');
  await s.wait('#deskFree');
  assert.notEqual(f.host.token,prior);
  await f.control('expire');
  await trigger(s.page,'pageshow');
  await s.wait('#priorityBlocked[data-reason=changed]');
  await s.hidden('#study');await s.hidden('#loginA');
  assert(!s.count(out));
}
async function retryExit(f) {
  const s=await enter(f);
  await read(s);
  f.once('/priority',()=> 'drop');
  await s.click('#logout');
  await s.wait('#priorityRetry'); await cover(s);
  assert.match(await s.text('#priorityMessage'),s.zh?/请勿换人/:/Do not switch users/);
  assert.equal(s.count(out),0);
  await trigger(s.page,'online');
  await s.wait('html[data-priority=exit] #priorityRetry');
  assert.equal(s.count(out),0);
  await s.fit('#priorityRetry');
  if (s.zh) {
    await f.control('run',3173);
    await s.page.press('#priorityRetry','Enter');
    await active(f,3173);
    assert.equal(s.count(out),0);
    return;
  }
  await s.click('#priorityRetry');
  await s.wait('#welcome #loginA');
  assert.equal(s.count(out),1);
}
async function cutExit(f) {
  const s=await enter(f);
  f.once('before-exit',async()=>f.control('run',2139));
  await s.page.locator('.desk-session a').dblclick();
  await active(f,2139);
  assert.equal(s.count(out),1); // intercepted browser navigation, no native dispatch
}
async function clicked(f) {
  const s=await enter(f);
  await s.click(task); await s.click(trial);
  await f.control('run',2078);
  await s.click('#paperLogout');
  await active(f,2078);
  await s.wait('#priorityNotice');
  assert.equal(s.count(out),0);
}
async function locked(f) {
  const s=await enter(f), g=f.host.gate;
  assert(g.win.frame(require('../desksession/native.cjs').logout));
  assert(g.n.exiting());
  await f.control('run',2851);
  await trigger(s.page,'online');
  await s.wait('html[data-priority=locked] #priorityGate');
  await s.hidden('#priorityRetry'); await s.hidden('#loginB');
  assert(!f.host.stage && g.n.exiting());
  await f.reopen();
  await f.page.waitForSelector('#priorityBlocked[data-reason=locked]');
  assert(g.n.exiting() && !s.count(out));
}
async function delayed(f) {
  const s=await enter(f);
  const old=hold(f,'/routes/paper');
  await s.click(task); await old.wait();
  await f.control('run',4784); await f.control('replace',4784,6302);
  assert.deepEqual(await f.host.send({op:'identity'}),[200,null]);
  await trigger(s.page,'online');
  await s.wait('#intro');
  old.release();
  assert.deepEqual(f.trace.slice(-4),['home:exam','finished:'+path(4784),'exam:next','preparation:'+path(6302)]);
  assert(!f.host.gate.locked());
  assert.equal(new URL(s.page.url()).pathname,path(6302));
  await f.control('activate',6302);
  await s.page.reload();
  await active(f,6302);
}
async function interrupted(f) {
  const s=await enter(f);
  if (s.zh) await read(s);
  else {
    await s.click('#deskFree');
    await s.click('#keepRecords'); await s.wait('#retention[data-kept=true]');
    await s.click('#clearRecords'); await s.wait('#cancelClear:focus');
  }
  const req=hold(f,s.zh?'/change':'/retain');
  await s.click(s.zh?'#bookmark':'#confirmClear');
  await req.wait();
  await s.click('#logout');
  await s.wait('#exitGate');
  await f.control('run',6210);
  req.release();
  await active(f,6210);
  await s.wait('#priorityNotice');
  assert.match(await s.text('#priorityNotice'),s.zh?/清除/:/pending save/);
  assert.equal(s.count(out),0);
  assert.equal(s.count(s.zh?'/change':'/retain'),s.zh?1:2);
}
async function retrySeat(f) {
  const s=await enter(f), {page}=s;
  await f.control('run',4217);
  await trigger(page,'online');
  await active(f,4217);
  const g=f.host.gate;
  for (const action of ['same','replace']) {
    f.once(path(4217),()=> 'drop');
    await page.reload();
    await s.wait('#priorityBlocked[data-reason=exam] #priorityRetry');
    assert.equal(await page.getAttribute('#priorityRetry','href'),path(4217));
    assert(g.locked() && !g.close());
    if (action==='replace') await f.control('replace',4217,661);
    await s.click('#priorityRetry');
    if (action==='same') await active(f,4217);
    else {
      await s.wait('#intro');
      assert(!g.locked());
      assert.equal(f.host.stage.state,'preparation');
      assert.deepEqual(f.trace.slice(-3),['finished:'+path(4217),'exam:next','preparation:'+path(661)]);
    }
  }
}
async function stale(f) {
  const s=await enter(f), {page}=s;
  await read(s,7);
  const first=hold(f,'/priority');
  await trigger(page,'online'); await first.wait();
  await trigger(page,'offline'); await cover(s);
  first.release();
  await s.wait('html[data-priority=network] #priorityRetry');
  await f.control('run',986);
  await trigger(page,'online'); await active(f,986);
  assert.equal(s.writes.length,1);
}
async function monitoring(f) {
  await reading(f);
  const {page,host}=f,{win,n}=host.gate;
  const ready=()=>page.waitForSelector('#desk:not([inert]) #manual');
  const blocked=()=>page.waitForSelector('#desk[inert]');
  const journal=()=>JSON.parse(win.sync('exam-journal'));
  await ready();
  await page.click('#manual');
  await page.waitForSelector('#confirm[open]');
  host.disconnected=true;
  const clock=await page.innerText('#clock');
  n.powerMonitor.emit('lock-screen');
  await blocked();
  await page.waitForSelector('#confirm[open]',{state:'hidden'});
  assert.equal(f.calls.filter(x=>x.endsWith('/submit')).length,0);
  assert.deepEqual(await page.evaluate(()=>['copy','paste','contextmenu'].map(type=>
    document.dispatchEvent(new Event(type,{cancelable:true})))),[false,false,false]);
  n.powerMonitor.emit('suspend'); n.powerMonitor.emit('resume');
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('连接中断'));
  await page.waitForFunction(value=>document.querySelector('#clock').textContent!==value,clock);
  assert((await page.innerText('#clock'))<clock);
  assert.deepEqual(journal().events.map(e=>e.type),['blur','hidden','copy_blocked','paste_blocked']);
  n.powerMonitor.emit('unlock-screen');
  await page.waitForFunction(()=>JSON.parse(sessionStorage.getItem('exam-delivery')).events.length===5);
  await blocked();
  const stale=hold(f,path(6235)+'/reading/resume');
  host.disconnected=false;
  await trigger(page,'online'); await stale.wait();
  n.powerMonitor.emit('suspend');
  await page.waitForFunction(()=>JSON.parse(sessionStorage.getItem('exam-delivery')).events.length>=7);
  stale.release();
  await page.waitForFunction(()=>JSON.parse(sessionStorage.getItem('exam-delivery')).events.length===2);
  await blocked();
  n.powerMonitor.emit('resume');
  await ready();
  assert.deepEqual(journal().events,[]);
  assert.deepEqual(await host.send({op:'counts'}),[2,1,1,0,false]);
  assert(!win.close());
  await page.waitForFunction(()=>document.querySelector('#warning').textContent.includes('不能关闭'));
}
async function submission(f) {
  await reading(f);
  const {page,host}=f;
  await page.click('#manual');
  await page.click('#submit');
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('交卷待确认'));
  const journal=()=>JSON.parse(host.gate.win.sync('exam-journal'));
  assert(journal().pending);
  await page.waitForSelector('#desk[inert]');
  await page.reload();
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('进行中'));
  assert(!journal().pending && host.gate.locked());
  assert.equal(f.calls.filter(x=>x.endsWith('/submit')).length,1);
}
async function lostLogout(f) {
  const s=await enter(f), {page}=s;
  f.once(out,()=> 'drop');
  await s.click('.desk-session a');
  const retry='#priorityBlocked[data-reason=exit] #priorityRetry';
  await s.wait(retry);
  assert(f.host.gate.n.exiting());
  await page.reload();
  await s.wait(retry);
  assert.equal(f.trace.filter(e=>e==='native:logout').length,1);
  await s.click(retry);
  await s.wait('#welcome #loginB');
  assert.equal(f.trace.filter(e=>e==='native:logout').length,2);
}
async function prolonged(f) {
  const s=await enter(f);
  await s.click(task); await s.click(trial);
  f.host.disconnected=true;
  await s.wait('html[data-priority=network] #priorityRetry');
  await s.page.waitForTimeout(1450); // outlast both original heartbeat periods
  await cover(s);
  await s.click('#priorityRetry');
  await s.wait('html[data-priority=network] #priorityRetry');
  if (s.zh) await f.control('paper',42,'replace');
  f.host.disconnected=false;
  await s.click('#priorityRetry');
  if (s.zh) {
    await s.wait('html[data-priority=revised] #priorityGate');
    await cover(s);
    await s.page.reload();
    await s.click(task);
    await s.wait(trial);
    await s.hidden(trial+':checked');
  } else await s.wait(trial+':checked');
  assert(!s.count(out) && !f.writes.length);
}
async function droppedSave(f) {
  const s=await enter(f);
  await read(s);
  f.once('/change',()=> 'drop');
  await s.click('.line[data-index="6"]');
  await s.wait('#priorityRetry');
  await cover(s);
  assert.match(await s.text('#priorityChanges'),/edit/);
  await s.click('#priorityRetry');
  await s.wait('#retrySave');
  await s.click('#retrySave');
  await s.wait('#saveStatus[data-state=saved]');
  assert.equal(s.count('/change'),1);
}
const cases=[[access,'zh',1280,820],[access,'en',480,700],
  [keyboard,'zh',320,490],[keyboard,'en',320,490],
  [admission,'zh',1280,820],[admission,'en',480,720],[returnPage,'zh',1024,768],
  [retryExit,'en',375,604],[retryExit,'zh',375,604],[lostLogout,'en',1280,800],[cutExit,'zh',1280,820],[clicked,'en',480,760],[locked,'en',1024,720],
  [prolonged,'zh',1280,820],[prolonged,'en',320,490],[droppedSave,'en',480,700],
  [delayed,'zh',1280,820],[interrupted,'zh',1024,768],[interrupted,'en',1024,780],
  [retrySeat,'zh',1280,820],[stale,'en',1280,820],[monitoring,'zh',1280,820],[submission,'en',1280,820]];
const chosen=cases.filter(([test])=>process.argv.length===2 || process.argv.slice(2).includes(test.name));
assert(chosen.length);
run(chosen).catch(e=>{console.error(e);process.exitCode=1;});
