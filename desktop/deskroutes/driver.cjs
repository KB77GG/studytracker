'use strict';
const assert = require('node:assert/strict');
const {run} = require('./offline.cjs');
const {student,first,second,here} = require('../studyflow/student.cjs');
const row=id=>'#taskResults [data-task-id="'+id+'"]';
const receipt=id=>'#deskReviews [data-task-id="'+id+'"]';
const free='#deskFree', tasks='#deskTasks';
const trial='[name="trial"]';
const frame=page=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
async function enter(s,who='A') {
  await s.guest();
  await s.click('#login'+who);
  await s.wait(free);
  await s.fit(free);
  await s.fit(tasks);
  await s.fit('.desk-session a');
  await s.hidden('#gate');
  await s.hidden('[data-reentry]');
  assert.match(await s.text('#desk h1'),who==='A'?/学员甲/:/学员乙/);
  assert.equal(await s.page.locator('#taskResults [data-task-id]').count(),who==='A'?4:2);
  assert.equal(await s.page.locator('iframe').count(),0);
  assert.equal(await s.page.evaluate(()=>document.querySelectorAll('[id]').length-new Set(
    [...document.querySelectorAll('[id]')].map(n=>n.id)).size),0);
}
async function routes(f) {
  const s=student(f);
  const {page,click,shot,wait,fit,text,esc,back,guest,writes}=s;
  await enter(s);
  assert.equal(await page.title(),'学习桌 · Sage Path');
  assert.doesNotMatch(await text('#desk'),/剑雅|ielts11/);
  assert.match(await page.textContent('#recent'),/作业 #43.*作业 #44/s);
  await shot('desk');
  const jump=async name=>{
    if (await page.isVisible('#menuBtn')) await click('#menuBtn');
    await click('#rail .desk-jump[aria-controls="'+name+'"]');
    await wait('#'+name+' h2:focus');
    await s.hidden('#scrim');
  };
  await jump('practiceAssignedTasks');
  await page.fill('#taskSearch','Ｌａｎｔｅｒｎ');
  await click('[data-filter=ready]');
  assert.equal(await page.locator('#taskResults a:visible').count(),2);
  await shot('filter');
  await page.locator(row(42)).evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
  const before=await page.locator(row(42)).boundingBox();
  await page.press(row(42),'Enter');
  await wait(trial+'[value="1"]');
  await click(trial+'[value="1"]');
  await wait(trial+':checked');
  await shot('answer');
  await fit('#paperBack');
  await fit('#paperLogout');
  await esc();
  await wait(row(42)+':focus');
  await fit(row(42));
  const after=await page.locator(row(42)).boundingBox();
  assert(Math.abs(before.y-after.y)<=1,JSON.stringify({before,after}));
  assert.match(await text(row(42)),/继续试答/);
  await click(row(41));
  await wait('#paperHeading');
  assert.equal(await page.locator(trial+':checked').count(),0);
  await back();
  await wait(row(41)+':focus');
  await click(row(42));
  await wait(trial+'[value="1"]:checked');
  await page.goBack();
  await wait(row(42)+':focus');
  await jump('deskReviews');
  await click('[data-record-filter=review]');
  await s.hidden(receipt(44));
  await click(receipt(43));
  await wait('#myAnswer');
  await shot('review');
  assert.match(await text('#myAnswer'),/without hands/);
  await click('#paperBack');
  await wait(receipt(43)+':focus');
  assert.equal(await page.inputValue('#taskSearch'),'Ｌａｎｔｅｒｎ');
  assert.equal(writes.length,0);
  await click(tasks);
  await wait(first);
  await page.fill('#deskQuery','lantern');
  await click(second);
  await wait(here(1));
  await s.pick(6);
  await s.original(6);
  await click('#toShelf');
  await wait(second+':focus');
  await click('#toDesk');
  await wait(tasks+':focus');
  await wait('#deskTaskResume');
  await shot('resume');
  await click('#deskTaskResume');
  await wait(here(6));
  await click('#toDesk');
  await wait('#deskTaskResume:focus');
  await click(free);
  await wait('#search');
  await page.fill('#search','C12T5P1');
  await page.press('#search','Enter');
  await wait(here(1));
  await s.pick(8);
  await click('#toDesk');
  await wait(free+':focus');
  await wait('#deskResume');
  await shot('both');
  await click('#deskResume');
  await wait(here(8));
  await click('#toDesk');
  await wait('#deskResume:focus');
  await wait('[data-record-filter=review][aria-pressed=true]');
  assert.equal(await page.inputValue('#taskSearch'),'Ｌａｎｔｅｒｎ');
  await wait('[data-filter=ready][aria-pressed=true]');
  await click(row(42));
  await wait(trial+'[value="1"]:checked');
  await click('#paperBack');
  await wait(row(42)+':focus');
  assert.equal(s.count('/login'),1);
  assert.equal(writes.length,2);
  await click('.desk-session a');
  await guest();
  await enter(s,'B');
  await click(row(51));
  await wait('#paperHeading');
  await click('#paperLogout');
  await guest();
}

const check='/routes/check', paper='/routes/paper', snapshot='/routes/snapshot';
const change=fn=>async result=>{
  const data=JSON.parse(result.body);
  fn(data);
  result.body=JSON.stringify(data);
};
const busy=result=>{
  result.status=503;
  result.body=JSON.stringify({error:'storage'});
};
function hold(s,path,alter=()=>{}) {
  const started=Promise.withResolvers(), gate=Promise.withResolvers();
  s.once(path,async result=>{
    await alter(result);
    started.resolve();
    await gate.promise;
  });
  return {release:gate.resolve,async wait(){
    let timer;
    try {
      await Promise.race([started.promise,new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(Error('Missing delayed '+path)),4500);
      })]);
    } finally { clearTimeout(timer); }
  }};
}
async function shield(s) {
  await s.page.evaluate(()=>document.dispatchEvent(new Event('freeze')));
  await s.wait('html[data-shield]');
  for (const sel of ['#desk','#student','#paperOwner','#paperHeading','#myAnswer','#taskSearch','#paperBack'])
    await s.hidden(sel);
}
const thaw=s=>s.page.evaluate(()=>document.dispatchEvent(new Event('resume')));
const restored=s=>s.page.locator('html[data-shield]').waitFor({state:'detached'});

async function storage(f) {
  const s=student(f);
  const {page,wait,click,guest,verify}=s;
  await enter(s);
  await click('[data-filter=resume]');
  await wait('#taskNone');
  await click('[data-filter=ready]');
  assert.equal(await page.locator('#taskResults a:visible').count(),2);
  await click('#heroGo');
  await wait('#paperHeading');
  assert.equal(await page.locator(trial+':checked').count(),0);
  await click(trial+'[value="2"]');
  await click('#paperBack');
  await wait('#heroGo:focus');
  assert.match(await s.text('#heroGo'),/继续试答/);
  if (await page.isVisible('#menuBtn')) await click('#menuBtn');
  await click('#who');
  await click('#whoMenu a');
  await guest();
  await enter(s);
  await click(row(41));
  await wait('#paperHeading');
  assert.equal(await page.locator(trial+':checked').count(),0);
  await click('#paperLogout');
  await guest();
  await verify();
}

async function malformed(f) {
  const s=student(f);
  const {wait,click,guest,once,hidden,page}=s;
  const rejected=async()=>{
    await wait('#routeRetry');
    await hidden('#paper');
    await hidden('#desk');
    assert.equal(await page.locator('#content [data-task-id],#myAnswer,[name=trial]').count(),0);
    assert.doesNotMatch(await page.innerText('body'),/Lantern|Wrong data/);
    await click('#routeLogout');
    await guest();
  };
  await guest();
  for (const alter of [
    d=>delete d.api['/api/practice/recent'],
    d=>d.api['/api/practice/history?limit=10'].records[0].task=52,
    d=>d.api['/api/practice/identity'].owner_key='changed',
    d=>d.api['/api/practice/mock-exams'].sessions.push({status:'in_progress'}),
    d=>d.api['/api/practice/tasks'].groups.today[2].desktop_reading.attempt=85
  ]) {
    once(snapshot,change(alter));
    await click('#loginA');
    await rejected();
  }
  for (const alter of [d=>d.answer=d.correct,d=>d.round++,d=>d.binding.attempt=85,d=>d.title='Wrong data']) {
    await enter(s);
    once(paper,change(alter));
    await click(receipt(43));
    await rejected();
  }
  assert.deepEqual(s.writes,[]);
}

async function stale(f) {
  const s=student(f);
  const {page,click,wait,once,control}=s;
  await enter(s);
  await click(row(42));
  await click(trial+'[value="1"]');
  for (const suspended of [true,false]) {
    if (suspended) await shield(s);
    const old=hold(s,check,busy);
    try {
      if (suspended) await thaw(s);
      await old.wait();
      await shield(s);
      await thaw(s);
      await restored(s);
      await wait(trial+':checked');
      const late=page.waitForResponse(r=>r.url().endsWith(check) && r.status()===503);
      old.release();
      await late;
      await frame(page);
      await wait(trial+':checked');
    } finally { old.release(); }
  }
  await shield(s);
  once(check,busy);
  await thaw(s);
  await wait('#routeRetry');
  await s.hidden('#paper');
  await click('#routeRetry');
  await click(row(42));
  await wait(trial+'[value="1"]:checked');
  await click('#paperBack');
  await wait(row(42)+':focus');
  once(paper,busy);
  await click(row(41));
  await wait('#routeRetry');
  await control('paper',42,'replace');
  await click('#routeRetry');
  await click(row(42));
  await wait('#paperHeading');
  assert.equal(await page.locator(trial+':checked').count(),0);
  await control('paper',42,'withdraw');
  await wait('#routeRetry');
  await click('#routeRetry');
  await wait(free);
  assert.equal(await page.locator(row(42)).count(),0);
  await click(receipt(43));
  await wait('#myAnswer');
  await shield(s);
  await control('paper',43,'next');
  await thaw(s);
  await wait('#routeRetry');
  assert.equal(await page.locator('#myAnswer').count(),0);
  await click('#routeRetry');
  await click(receipt(43));
  await wait('#myAnswer');
  assert.match(await s.text('#paperContent'),/第 3 次提交 · 回执 #88/);
  assert.deepEqual(s.writes,[]);
}

async function delayed(f) {
  const s=student(f);
  const {page,click,wait,control,guest,count}=s;
  await guest();
  const pending=hold(s,snapshot);
  try {
    await click('#loginA');
    await pending.wait();
    await s.hidden('#desk');
    await s.hidden(free);
    await click('#routeLogout');
    await enter(s,'B');
    pending.release();
    await frame(page);
    await wait(row(51));
    await s.hidden(row(41));
  } finally { pending.release(); }
  await click('.desk-session a');
  await enter(s);
  const slow=hold(s,paper);
  try {
    await page.locator(row(42)).evaluate(el=>{ el.click(); el.click(); });
    await slow.wait();
    await s.hidden('#desk');
    await s.back();
    await wait(row(42)+':focus');
    assert.equal(count(paper),1);
    await click(receipt(43));
    await wait('#myAnswer');
    slow.release();
    await frame(page);
    await wait('#myAnswer');
    await s.hidden(trial);
  } finally { slow.release(); }
  await shield(s);
  await control('exam','a',true);
  await thaw(s);
  await guest();
  await click('#loginA');
  await wait('#loginA:enabled');
  await s.hidden('#desk');
  await enter(s,'B');
  await click(row(51));
  await wait('#paperHeading');
  await control('expire',s.lang);
  await guest();
  assert.equal(s.writes.length,0);
}

async function crossed(f) {
  const s=student(f);
  const {wait,click,control,page}=s;
  await s.guest();
  const before=hold(s,check);
  try {
    await click('#loginA');
    await before.wait();
    await shield(s);
    await control('paper',42,'withdraw');
    await thaw(s);
    await restored(s);
    await s.hidden(free);
    before.release();
    await wait('#routeRetry');
    assert.equal(await page.locator('[data-task-id]').count(),0);
    await click('#routeRetry');
    await wait(free);
    assert.equal(await page.locator(row(42)).count(),0);
    await click(row(41));
    await click(trial+'[value="0"]');
    await click('#paperBack');
    await wait(row(41)+':focus');
    s.once(paper,busy);
    await click(receipt(43));
    await wait('#routeRetry');
    await click('#routeRetry');
    await wait(row(41));
    assert.match(await s.text(row(41)),/继续试答/);
    await click(row(41));
    await wait(trial+'[value="0"]:checked');
    await click('#paperLogout');
    await s.guest();
  } finally { before.release(); }
}

async function missing(f) {
  const s=student(f);
  await s.wait('#deskUnavailable a');
  await s.hidden('#loginA');
  await s.hidden('#desk');
  assert.equal(s.count('/entry'),0);
  assert.equal(s.count('/routes/snapshot'),0);
}

const tests=[[routes,'zh',1280,800],[routes,'en',320,490],[routes,'zh',844,390],
  [routes,'en',1024,680],[routes,'zh',360,640],[routes,'en',667,375],
  [crossed,'zh',480,560],[storage,'zh',1280,800],[storage,'en',320,490],[malformed,'zh',360,600],
  [stale,'zh',1280,800],[stale,'en',320,490],[delayed,'zh',360,640],[delayed,'en',844,390]];
for (const path of ['/host.js','/deskroutes.js','/deskroutes.css','/static/js/desk_v2.js',
  '/static/js/desktop_desk_nav.js','/static/css/desktop_desk.css','/reader.css','/reader.js','/deskentry.css']) {
  const test=Object.assign(async function outage(f){await missing(f);},{omit:path});
  tests.push([test,'zh',320,490]);
}
run(tests).catch(e=>{console.error(e);process.exitCode=1;});
