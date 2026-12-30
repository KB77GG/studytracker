'use strict';
const assert=require('node:assert/strict');
const {run}=require('./offline.cjs');
const {student,second,here}=require('../studyflow/student.cjs');
const {entry,out}=require('./session.cjs');
const row=id=>'#taskResults [data-task-id="'+id+'"]';
const desk='.desk-session a', trial='[name=trial][value="1"]', review='#deskReviews [data-task-id="43"]';
const proof=['exit:302','exit:follow','exit:anonymous'];

async function enter(f,sample='A') {
  const s=student(f);
  await s.click('#login'+sample);
  await s.wait('#deskFree');
  await s.hidden('#loginA');
  assert.match(await s.text('#desk h1'),sample==='A'?/学员甲/:/学员乙/);
  assert.equal(new URL(f.page.url()).pathname,entry);
  return s;
}
async function anonymous(f) {
  const s=student(f);
  await s.wait('#welcome #loginB');
  assert.equal(new URL(s.page.url()).pathname,entry);
  assert.deepEqual(s.trace.slice(-3),proof);
  assert.equal(s.count('/logout'),0);
  assert.equal(s.count('/entry'),0);
  assert.doesNotMatch(await s.page.content(),/Lantern Pier|On her first morning|demo-a|试答|data-start/);
  assert.equal(await s.page.locator('dialog, #student, .taskRow, .line, [data-task-id]').count(),0);
}
async function read(s) {
  await s.click('#deskFree');
  await s.wait('#search');
  await s.page.fill('#search','C12T5P1');
  await s.page.press('#search','Enter');
  await s.wait(here(1));
}
function hold(f,path,action) {
  const wait=Promise.withResolvers(), release=Promise.withResolvers();
  f.once(path,async()=>{
    wait.resolve();
    await release.promise;
    return action;
  });
  return {wait:()=>Promise.race([wait.promise,new Promise((_,reject)=>
    setTimeout(()=>reject(Error('Missing '+path)),4000).unref())]),release:release.resolve};
}

async function header(f) {
  const s=await enter(f), p=f.page;
  assert.equal(s.count('/login'),1);
  assert(!f.calls.some(k=>/submission|submit/.test(k)));
  const anchor=s.narrow?'#whoMenu a':desk;
  if (s.narrow) {
    await s.click('#menuBtn');
    await s.click('#who');
  }
  const captures=[];
  p.on('console',msg=>{if (msg.text().startsWith('capture:')) captures.push(msg.text());});
  await p.evaluate(()=>{
    const guard=new MutationObserver(()=>{
      const root=document.documentElement;
      if (root.dataset.exit!=='sent') return;
      guard.disconnect();
      console.log('capture:'+JSON.stringify([document.body.style.visibility,
        !!document.querySelector('body > [role=status]:last-child'),
        getComputedStyle(document.getElementById('deskFree')).visibility]));
    });
    guard.observe(document.documentElement,{attributes:true});
  });
  if (s.narrow) await p.press(anchor,'Enter');
  else await p.locator(anchor).dblclick();
  assert.deepEqual(captures,['capture:["hidden",true,"hidden"]']);
  await anonymous(f);
  assert.equal(s.count(out),1);
  assert.equal(s.count(entry),3);
}

async function routes(f) {
  const s=await enter(f), {page,click,wait}=s;
  await page.fill('#taskSearch','Lantern');
  await click('[data-filter=ready]');
  await click(row(42)); await click(trial);
  await click('#paperBack'); await wait(row(42)+':focus');
  await click('[data-record-filter=review]');
  await click('#deskFree');
  await click('#keepRecords');
  await wait('#retention[data-kept=true]');
  await page.fill('#search','C12T5P1');
  await page.press('#search','Enter'); await wait(here(1));
  await s.pick(8);
  await click('#toDesk'); await click('#deskTasks');
  await page.fill('#deskQuery','lantern');
  await click(second); await wait(here(1)); await s.pick(6);
  await click('#toShelf'); await wait(second+':focus');
  assert.equal(await page.inputValue('#deskQuery'),'lantern');
  await click('#toDesk'); await click('#deskResume'); await wait(here(8));
  await click('#toDesk'); await click('#deskTaskResume'); await wait(here(6));
  await click('#toDesk'); await wait('[data-record-filter=review][aria-pressed=true]');
  assert.equal(await page.inputValue('#taskSearch'),'Lantern');
  await wait('[data-filter=ready][aria-pressed=true]');
  await click(row(42)); await wait(trial+':checked');
  await click('#paperLogout'); await anonymous(f);
  await enter(f,'B'); await s.hidden('#deskResume'); await s.hidden('#deskTaskResume');
  await s.hidden(row(42)); await click('#deskFree'); await wait('#retention[data-kept=false]');
  await click('#logout'); await anonymous(f);
  await enter(f);
  assert.equal(await page.inputValue('#taskSearch'),'');
  await click(row(42)); await wait(trial); await s.hidden(trial+':checked');
  await click('#paperBack'); await click('#deskResume'); await wait(here(8));
  await click('#toDesk'); await click('#deskTaskResume'); await wait(here(6));
  await click('#toDesk'); await click('#deskFree'); await wait('#retention[data-kept=true]');
  await click('#toDesk'); await click(review); await wait('#myAnswer');
  await click('#paperLogout'); await anonymous(f);
  assert.equal(s.count(out),3);
  assert.equal(s.count('/login'),3);
  assert.equal(s.writes.length,2);
}
async function errors(f) {
  const s=await enter(f);
  s.once('/routes/paper',r=>{r.status=503; r.body='{}';});
  await s.click(row(42)); await s.wait('#routeRetry'); await s.click('#routeLogout');
  await anonymous(f);
  await enter(f);
  s.once('/catalog?scope=free',r=>{r.status=503;r.body='{}';});
  await s.click('#deskFree');
  await s.wait('#logout');
  await s.click('#logout');
  await anonymous(f);
}

async function saving(f) {
  const s=await enter(f), p=s.page;
  await read(s);
  // Stress the original anchor under a pending reader save. D43 usually
  // hides the desk when reading. Move just the real link for this probe.
  if (s.narrow) await p.evaluate(()=>{
    const link=document.querySelector('.desk-session a');
    document.querySelector('#logout').after(link);
    link.id='anchorProbe';
  });
  const exit=s.narrow?'#anchorProbe':'#logout';
  if (s.narrow) await s.click(here(1));
  const drop=s.zh;
  if (!drop) await s.control('fail',s.lang,true);
  const gate=hold(s,'/change',drop?'drop':undefined);
  await s.click('#bookmark'); await gate.wait();
  if (s.narrow && !s.zh) await p.press(exit,'Enter');
  else await s.click(exit);
  await s.wait('#exitGate');
  assert.equal(s.count(out),0);
  await s.hidden(here(1));
  if (s.narrow) assert.equal(await p.evaluate(()=>document.body.style.visibility),'hidden');
  gate.release();
  await s.wait('#failure[open]');
  await s.fit('#retrySave'); await s.fit('#discardExit');
  assert.equal(s.count(out),0);
  await s.shot('decision');
  if (drop) {
    await s.click('#retrySave');
  } else {
    await s.control('fail',s.lang,false);
    await p.press('#discardExit','Enter');
  }
  await anonymous(f);
  assert.equal(s.count(out),1);
  assert.equal(s.writes.length,1);
  await enter(f); await read(s);
  if (s.narrow) await s.click(here(1));
  await s.wait('#bookmark[aria-pressed="'+drop+'"]');
}
async function inFlight(f) {
  const s=await enter(f);
  await read(s);
  const gate=hold(f,'/change');
  await s.click('.line[data-index="6"]');
  await gate.wait();
  await s.page.press('#logout','Enter');
  await s.wait('#exitGate');
  assert.equal(s.count(out),0);
  gate.release();
  await anonymous(f);
  await enter(f);
  await s.click('#deskResume'); await s.wait(here(7));
  assert.equal(s.writes.length,1);
}
async function retention(f) {
  const s=await enter(f);
  await s.click('#deskFree');
  if (!s.zh) { await s.click('#keepRecords'); await s.wait('#retention[data-kept=true]'); }
  const gate=hold(f,'/retain','drop');
  if (s.zh) await s.click('#keepRecords');
  else {
    await s.fit('#clearRecords');
    await s.click('#clearRecords');
    await s.wait('#clearDialog[open] #cancelClear:focus');
    await s.fit('#cancelClear');
    await s.fit('#confirmClear');
    await s.click('#confirmClear');
  }
  await gate.wait();
  await s.click('#logout'); await s.wait('#exitGate');
  gate.release();
  await s.wait('#exitRetry');
  assert.equal(s.count(out),0);
  await s.click('#exitRetry');
  await anonymous(f);
  assert.equal(s.count('/retain'),s.zh?1:2);
}
async function interrupted(f) {
  const s=await enter(f), {click,wait,once,hidden,control}=s;
  const retry=async (link,op)=>{
    once(out,op);
    await click(link);
    await wait('#exitRetry');
    await hidden('#loginB'); await hidden('#deskFree');
    assert(!s.trace.includes('exit:anonymous'));
    await s.fit('#exitRetry');
    assert.equal(await s.page.locator('html').getAttribute('lang'),s.zh?'zh-CN':'en');
  };
  await retry(desk,r=>{r.status=401;});
  await retry('#exitRetry',()=> 'timeout');
  await retry('#exitRetry',()=> 'noFollow');
  await retry('#exitRetry',r=>{r.headers.Location=[entry,entry];});
  await retry('#exitRetry',r=>{r.status=503;});
  await retry('#exitRetry',()=> 'drop');
  once(entry,r=>{r.status=503;});
  await retry('#exitRetry',()=>{});
  // A pristine 302 does not prove anonymity. Simulate a same-id sign-in
  // between this exit and its landing, then require an explicit new click.
  await retry('#exitRetry',()=>control('relogin','a'));
  await click('#exitRetry');
  await anonymous(f);
  assert.equal(s.count(out),9);
}

async function reopen(f) {
  const s=await enter(f);
  await s.click(row(42)); await s.click(trial);
  await f.reopen();
  const w=student(f);
  await w.wait('#deskFree');
  assert.equal(w.count('/login'),1); assert.equal(w.count(out),0);
  const gate=hold(w,out);
  const click=w.page.locator(desk).click({noWaitAfter:true}).catch(()=>{});
  await gate.wait();
  try { await f.reopen(); } finally { gate.release(); }
  await click;
  await anonymous(f);
  assert.equal(w.count(out),2);
  assert.equal(w.trace.filter(x=>x==='exit:anonymous').length,1);
}

async function closeSaving(f) {
  const s=await enter(f); await read(s);
  const gate=hold(f,'/change');
  await s.click('#bookmark'); await gate.wait();
  await s.click('#logout'); await s.wait('#exitGate');
  try { await f.reopen(); } finally { gate.release(); }
  const w=student(f);
  await w.wait('#exitRetry'); await w.hidden('#loginA'); await w.hidden('#deskFree');
  assert.match(await w.text('#exitGate'),/未确认|unconfirmed/i);
  assert.equal(w.count(out),0);
  await w.click('#exitRetry'); await anonymous(f);
  assert.equal(w.count(out),1); assert.equal(w.writes.length,1);
}

async function expire(f) {
  const s=await enter(f);
  const kind=s.zh?'expire':'readerExpired';
  await s.control(kind);
  await s.wait('#exitRetry'); await s.hidden('#loginA'); await s.hidden('#deskFree');
  assert.equal(s.count(out),0);
  await s.click('#exitRetry'); await anonymous(f);
}
async function relogin(f) {
  const s=await enter(f);
  const gate=hold(f,'/routes/paper');
  await s.click(row(42)); await gate.wait();
  await s.control('relogin',s.zh?'a':'b');
  gate.release();
  await s.wait('#exitRetry'); await s.hidden('#paperHeading'); await s.hidden('#loginB');
  await s.click('#exitRetry');
  if (await s.page.isVisible('#exitRetry')) await s.click('#exitRetry');
  await anonymous(f);
}
async function changedSave(f) {
  const s=await enter(f);
  await read(s);
  const gate=hold(f,'/change');
  await s.click('#bookmark'); await gate.wait();
  await s.click('#logout'); await s.wait('#exitGate');
  await s.control('expire'); gate.release();
  await s.wait('#exitRetry');
  await s.hidden('#loginA'); await s.hidden('#failure');
  await s.click('#exitRetry');
  await anonymous(f); assert.equal(s.writes.length,1);
}
async function admission(f) {
  const s=await enter(f);
  await s.control(s.zh?'pause':'upgrade',true);
  await s.wait('#exitRetry'); await s.hidden('#deskFree'); await s.hidden('#loginB');
  await s.click('#exitRetry');
  await s.wait('#exitRetry');
  assert(!s.trace.includes('exit:anonymous'));
  await s.control(s.zh?'pause':'upgrade',false);
  await s.click('#exitRetry'); await anonymous(f);
}
async function priority(f) {
  const s=await enter(f);
  await s.control('run');
  if (s.zh) await s.click(desk);
  else await s.control('replace');
  await s.wait('#examGate'); await s.hidden('#loginA'); await s.hidden('#deskFree');
  await s.hidden('#exitRetry');
  await s.page.waitForURL('**'+entry);
  assert(s.trace.includes('home:exam'));
  assert(!s.trace.includes('exit:302'));
  assert(!s.host.gate.n.exiting());
  assert(!s.calls.some(path=>path.includes('/exams/')));
}
async function bootFailure(f) {
  const s=student(f);
  s.once('/reader.js',()=> 'drop');
  await s.click('#loginA');
  await s.wait('#bootExit a');
  await s.hidden('#loginB');
  await s.click('#bootExit a');
  await anonymous(f);
}

async function confirmedRollback(f) {
  const s=await enter(f);
  await read(s);
  await f.control('fail',s.lang,true);
  const change=hold(f,'/change');
  await s.click('#bookmark'); await change.wait();
  await s.click('#logout');
  change.release();
  await s.wait('#failure[data-state=unsaved]');
  await s.page.evaluate(()=>document.dispatchEvent(new Event('freeze')));
  await s.hidden('#retrySave');
  await s.page.evaluate(()=>document.dispatchEvent(new Event('resume')));
  await s.wait('#retrySave');
  await s.fit('#retrySave');
  await f.control('fail',s.lang,false);
  await s.page.press('#retrySave','Enter');
  await anonymous(f);
  assert.deepEqual(f.writes.map(w=>w[2]),[503,200]);
}

async function examDuringWrite(f) {
  const s=await enter(f);
  await read(s);
  const change=hold(f,'/change');
  await s.click('#bookmark'); await change.wait();
  await s.click('#logout'); await s.wait('#exitGate');
  await s.control('run');
  change.release();
  await s.wait('#examGate');
  assert.equal(s.count(out),0);
  assert(s.trace.includes('home:exam') && !s.host.gate.n.exiting());
  await s.hidden('#failure');
}

async function lostLanding(f) {
  const s=await enter(f);
  f.once(entry,()=> 'drop');
  await s.click(desk);
  await s.wait('#exitRetry');
  assert(!f.host.gate.n.exiting() && f.host.gate.pending);
  await s.hidden('#loginB');
  await f.reopen();
  await anonymous(f);
  assert.equal(s.count(out),2);
}

async function doubleSelection(f) {
  const s=student(f);
  await f.page.locator('#loginA').dblclick();
  await s.wait('#deskFree');
  assert.equal(s.count('/login'),1);
  await s.hidden('#loginB');
  await s.hidden(row(51));
  await s.click(desk);
  await anonymous(f);
}

const cases=[
  [doubleSelection,'zh',1280,800],[bootFailure,'en',480,640],[confirmedRollback,'zh',1024,700],
  [examDuringWrite,'zh',1280,800],[lostLanding,'en',1024,700],
  [interrupted,'en',1024,700],[interrupted,'zh',480,640],[reopen,'zh',1280,800],
  [closeSaving,'en',1024,700],[expire,'zh',1280,800],[expire,'en',1024,700],
  [relogin,'zh',1280,800],[relogin,'en',1024,700],[changedSave,'zh',1280,800],
  [admission,'zh',1280,800],[admission,'en',1024,700],[priority,'zh',1280,800],[priority,'en',1024,700],
  [header,'zh',1280,800],[header,'en',480,560],[routes,'zh',1280,800],[errors,'zh',1280,800],
  [saving,'zh',1280,800],[saving,'zh',480,650],[saving,'en',480,650],[inFlight,'en',1024,700],
  [retention,'zh',1280,800],[retention,'en',1024,700]
];
run(cases.filter(([fn])=>!process.argv[2] || fn.name===process.argv[2])).catch(error=>{
  console.error(error); process.exitCode=1;
});
