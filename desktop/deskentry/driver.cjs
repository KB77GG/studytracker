'use strict';

const assert = require('node:assert/strict');
const {run} = require('./offline.cjs');
const {student,first,second,here,star,word,pressed} = require('../studyflow/student.cjs');
const settled = page => page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
const hash = page => new URL(page.url()).hash;
const saved = '#saveStatus[data-state=saved]';
const failed = '#failure[open][data-state=unsaved]';
const masked = 'html[data-shield]';
const desk = '#deskFree';
const task = '#deskTaskResume';
const free = '#deskResume';
const firstLabel = /第 1 次|Assignment 1|1st assignment/;
const secondLabel = /第 2 次|Assignment 2|2nd assignment/;
const y = async (page,selector) => (await page.locator(selector).boundingBox()).y;
const hold = (s,path) => {
  let release, arrive;
  const wait = new Promise(done=>release=done);
  const started = new Promise(done=>arrive=done);
  s.once(path,async (reply,body)=>{ arrive({status:reply.status,body}); await wait; });
  return {release,async arrived(status=200) {
    let timer;
    try {
      const result = await Promise.race([started,new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(new Error('Missing '+path)),4000);
      })]);
      assert.equal(result.status,status);
      return result.body;
    } finally { clearTimeout(timer); }
  }};
};

function learner(f) {
  const s = student(f);
  const {page,wait,hidden,click,fit,text,guest,count} = s;
  async function signedOut() {
    await guest();
    await hidden('#desk');
    await hidden('#toDesk');
    await hidden('#deskTools');
    for (const id of [free,task]) assert.equal(await page.textContent(id),'');
  }
  async function enter(who='A') {
    await signedOut();
    await click('#login'+who);
    await wait(desk);
    await fit(desk);
    await fit('#deskTasks');
    await fit('#logout');
    assert.equal(hash(page),'');
    await hidden('#shelf');
    await hidden('#gate');
    await hidden('#toDesk');
    assert.equal(await text('#student'),s.zh ? (who==='A'?'学员甲':'学员乙') : 'Student '+who);
    assert.equal(count('/desktop_desk_nav.js'),1);
    assert.equal(count('/desktop_tasks.js'),1);
  }
  async function suspend(event='freeze') {
    await page.evaluate(name=>{
      if (name==='hidden') {
        Object.defineProperty(document,'hidden',{value:true,configurable:true});
        document.dispatchEvent(new Event('visibilitychange'));
      } else (name==='blur'?window:document).dispatchEvent(new Event(name));
    },event);
    await wait(masked);
    await covered();
  }
  async function resume(event='resume') {
    await page.evaluate(name=>{
      if (name==='visible') {
        delete document.hidden;
        document.dispatchEvent(new Event('visibilitychange'));
      } else (name==='focus'?window:document).dispatchEvent(new Event(name));
    },event);
  }
  async function covered() {
    await settled(page);
    assert(await page.evaluate(() => document.documentElement.hasAttribute('data-shield') &&
      [...document.querySelectorAll('#student,#saveStatus,#failure,#clearDialog,#desk,#shelf,main,#taskDesk,#taskReview,#loginA')]
        .every(node=>getComputedStyle(node).visibility==='hidden' || !node.getClientRects().length)));
  }
  return {...s,enter,signedOut,suspend,resume,covered};
}

async function routes(f) {
  const s = learner(f);
  const {page,zh,click,wait,hidden,fit,text,esc,pick,original,back,edit,writes,shot,count,calls} = s;
  await s.enter();
  await hidden(free);
  await hidden(task);
  assert.equal(count('/catalog?scope=task'),0);
  await shot('desk');
  await click(desk);
  await wait('#startReading');
  assert.equal(hash(page),'#free');
  await fit('#toDesk');
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C12T5P1');
  await page.press('#search','Enter');
  await wait(here(1));
  await pick(8);
  await original(8);
  await page.goBack();
  await wait('#results button:focus');
  assert.equal(await page.inputValue('#search'),'C12T5P1');
  await click('#toDesk');
  await wait(desk+':focus');
  await wait(free);
  await click(desk);
  await wait('#results button');
  assert.equal(await page.inputValue('#search'),'C12T5P1');
  await esc();
  await wait('#tests [data-test="2"][aria-pressed=true]');
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  await back();
  await wait(desk+':focus');
  await click('#deskTasks');
  await wait(first);
  assert.equal(hash(page),'#task');
  assert.equal(await page.locator('.taskRow').count(),9);
  await fit('#deskQuery');
  await page.fill('#deskQuery','Ｌａｎｔｅｒｎ  pier');
  assert.equal(await page.locator('.taskRow:visible').count(),2);
  await page.press(first,'ArrowDown');
  await wait(second+':focus');
  for (const [row,round] of [[second,secondLabel],[first,firstLabel]]) {
    await click(row);
    await wait(here(1));
    await fit('#toDesk');
    assert.match(await text('#label'),round);
    await pick(5);
    await edit('#bookmark',star,'saved');
    await original(5);
    await click('#toShelf');
    await wait(row+':focus');
    assert.equal(await page.inputValue('#deskQuery'),'Ｌａｎｔｅｒｎ  pier');
    assert.match(await text(row),s.position(5));
  }
  await page.selectOption('#deskFilter','resume');
  await page.goBack();
  await wait('#deskTasks:focus');
  await wait(task);
  assert.match(await text(task),firstLabel);
  assert.match(await text(task),s.position(5));
  await shot('both');
  if (!s.narrow) {
    await click('#rail [aria-controls=deskRecent]');
    await wait('#deskRecent h2:focus');
    await click('#rail [aria-controls=deskReading]');
    await wait('#deskReading h2:focus');
  }
  await click('#deskTasks');
  await wait(first);
  assert.equal(await page.inputValue('#deskFilter'),'resume');
  assert.equal(await page.inputValue('#deskQuery'),'Ｌａｎｔｅｒｎ  pier');
  assert.equal(await page.locator('.taskRow:visible').count(),2);
  await click('#toDesk');
  await wait('#deskTasks:focus');
  const before = writes.length;
  await page.locator(task).scrollIntoViewIfNeeded();
  const top = await y(page,task);
  const start = calls.length;
  await click(task);
  await wait(here(5));
  assert.equal(calls.slice(start).filter(path=>path.startsWith('/catalog')).length,0);
  assert.equal(calls.slice(start).filter(path=>path==='/study').length,1);
  assert.match(await text('#label'),firstLabel);
  await fit('#taskSaved');
  await click('#taskSaved');
  await wait('.reviewRow');
  assert.match(await text('#reviewMode'),firstLabel);
  await click('.reviewRow');
  await wait('.reviewLine[aria-current=true]');
  await page.goBack();
  await wait('.reviewRow:focus');
  await esc();
  await wait('#taskSaved:focus');
  await back();
  await wait(task+':focus');
  assert(Math.abs(await y(page,task)-top)<=1,'desk position');
  await click(free);
  await wait(here(8));
  await fit('#toDesk');
  await page.goBack();
  await wait(free+':focus');
  await click(desk);
  await wait('#taskResume');
  assert.match(await text('#taskResume .taskResumeRound'),firstLabel);
  await click('#taskResume');
  await wait(here(5));
  await click('#taskSaved');
  await wait('.reviewRow');
  assert.match(await text('#reviewMode'),firstLabel);
  await back();
  await wait('#taskSaved:focus');
  await esc();
  await wait('#taskResume:focus');
  await esc();
  await wait(desk+':focus');
  assert.equal(writes.length,before);
  assert.equal(count('/login'),1);
  assert.equal(count('/logout'),0);
  await click('#logout');
  await s.enter('B');
  await hidden(free);
  await hidden(task);
  await click('#deskTasks');
  await wait(first);
  assert.equal(await page.inputValue('#deskFilter'),'all');
  assert.equal(await page.inputValue('#deskQuery'),'');
  assert.equal(await page.locator('.taskRow').count(),3);
  assert.match(await text(first),zh?/未开始/:/New/);
  await click('#logout');
  await s.signedOut();
}

async function interrupted(f) {
  const s = learner(f);
  const {page,control,click,wait,hidden,covered,suspend,resume,lang,writes,count,text} = s;
  await s.signedOut();
  const login = hold(s,'/login');
  await click('#loginA');
  await login.arrived();
  await suspend('hidden');
  login.release();
  await s.attached('#desk:not([hidden])');
  await covered();
  const confirm = hold(s,'/check');
  await resume('visible');
  assert.equal((await confirm.arrived()).scope,'free');
  await covered();
  confirm.release();
  await wait(desk);
  await click('#deskTasks');
  await click(first);
  await wait(here(1));
  assert.equal(await text('#free'),s.zh?'自由阅读':'Free reading');
  assert.equal(await text('#task'),s.zh?'任务精读':'Assignment');
  const before = count('/study');
  await control('fail',lang,true);
  const rollback = hold(s,'/change');
  await click('.line[data-index="4"]');
  await rollback.arrived(503);
  await suspend();
  rollback.release();
  await s.attached(failed);
  await covered();
  await control('fail',lang,false);
  const recheck = hold(s,'/check');
  await resume();
  assert.equal((await recheck.arrived()).scope,'task');
  await covered();
  recheck.release();
  await wait(failed);
  await s.esc();
  await wait(failed);
  assert.equal(writes.length,1);
  await click('#retrySave');
  await wait(saved);
  await s.original(5);
  assert.equal(count('/study'),before);
  assert.deepEqual(writes,[['task','select',503],['task','select',200]]);

  await suspend('blur');
  await control('fault',lang,'read');
  const busy = hold(s,'/check');
  await resume('focus');
  await busy.arrived(503);
  busy.release();
  await covered();
  await control('fault',lang,'restore');
  await wait(here(5));
  assert.equal(writes.length,2);
  // A success for an earlier wake must not unlock a later suspension.
  await suspend();
  const stale = hold(s,'/check');
  await resume();
  await stale.arrived();
  await suspend();
  await control('assignment',101,'cancelled');
  stale.release();
  await covered();
  const revoke = hold(s,'/check');
  await resume();
  await revoke.arrived(409); // The withdrawn task retired its ticket (shelf._active).
  await covered();
  revoke.release();
  await wait('#retry');
  assert.equal(await page.locator('.line').count(),0);
  assert.doesNotMatch(await page.content(),/Lantern Pier/);
  await click('#toDesk');
  await wait('#deskTasks:focus');
  await hidden(task);
  await click('#deskTasks');
  await wait(first);
  assert.equal(await page.locator('.taskRow').count(),8);
  await click('.taskRow:last-child');
  await wait(here(1));
  assert.match(await text('#label'),secondLabel);
  await control('fail',lang,true);
  await click('.line[data-index="4"]');
  await wait(failed);
  await suspend('hidden');
  await control('exam','a',true);
  const denied = hold(s,'/check');
  await resume('visible');
  await denied.arrived(401);
  await covered();
  denied.release();
  await s.signedOut();
  assert.match(await text('#signInMessage'),/未确认|not confirmed/);
  await click('#loginA');
  await wait('#loginA:enabled');
  await s.signedOut();
  assert.equal(writes.length,3);
  await control('fail',lang,false);
  await control('exam','a',false);
  await s.enter('B');
  await hidden(task);
  await hidden(free);
  await suspend('blur');
  await control('expire',lang);
  await resume('focus');
  await s.signedOut();
}

async function delayed(f) {
  const s = learner(f);
  const {page,control,click,wait,hidden,count,lang,text,writes} = s;
  await s.enter();
  await page.evaluate(()=>document.getElementById('content').dispatchEvent(new Event('desk-unavailable')));
  await wait('#retry');
  await hidden(desk);
  assert.equal(await page.locator('#rail button:not([hidden])').count(),0);
  await click('#toDesk');
  await wait(desk);
  await page.evaluate(()=>{ const b=document.getElementById('deskFree'); b.click(); b.click(); });
  await wait('#startReading');
  assert.equal(count('/catalog?scope=free'),3);
  await click('#startReading');
  await wait(here(1));
  const pause = hold(s,'/change');
  await click('.line[data-index="7"]');
  await pause.arrived();
  await page.evaluate(()=>{ const b=document.getElementById('toDesk'); b.click(); b.click(); });
  await wait('#saveStatus[data-state=saving]');
  await hidden(desk);
  await s.suspend('hidden');
  pause.release();
  await s.attached('#desk:not([hidden])');
  await s.covered();
  await s.resume('visible');
  await wait(free);
  assert.match(await text(free),s.position(8));
  assert.equal(count('/catalog?scope=free'),4);
  assert.equal(writes.length,1);
  await click(free);
  await wait(here(8));
  await control('fail',lang,true);
  const rejected = hold(s,'/change');
  await click('.line[data-index="10"]');
  await rejected.arrived(503);
  await click('#toDesk');
  rejected.release();
  await wait(failed);
  await hidden(desk);
  await control('fail',lang,false);
  await click('#retrySave');
  await wait(saved);
  await wait(here(11));
  await hidden('#toShelf');
  await s.fit('#toDesk');
  await click('#toDesk');
  await wait(free+':focus');
  assert.match(await text(free),s.position(11));
  const reading = hold(s,'/study');
  await click(free);
  await reading.arrived();
  await click('#logout');
  await s.enter('B');
  const delivered = page.waitForResponse(r=>r.url().endsWith('/study'));
  reading.release();
  assert.equal((await delivered).status(),200);
  await settled(page);
  await wait(desk);
  await hidden(free);
  assert.doesNotMatch(await page.content(),/Lantern Pier|On her first morning/);
  assert.equal(count('/logout'),1);
  assert.equal(count('/login'),2);
  assert.deepEqual(writes.map(w=>w[2]),[200,503,200]);
  await click('#logout');
  await s.signedOut();
}

async function contexts(f) {
  const s = learner(f);
  const {page,click,pick,wait,edit,original,writes,back} = s;
  await s.enter();
  await click(desk);
  await click('#startReading');
  await wait(here(1));
  await pick(10);
  await edit(word(8),word(8)+pressed,'mark');
  await original(10);
  await pick(16);
  s.once('/change',()=>'drop');
  await click(word(38));
  await wait('#failure[open][data-state=uncertain]');
  await s.suspend();
  await s.resume();
  await wait('#retrySave');
  await click('#retrySave');
  await wait(word(38)+pressed);
  await wait(saved);
  await original(16);
  assert.equal(writes.length,4);
  await click('#toShelf');
  await click('#openMarks');
  await page.fill('#markSearch','boat');
  await page.press('#markSearch','Enter');
  const hit = '#markList button:first-child';
  await wait(hit+':focus');
  await click(hit);
  await wait(here(10)+' .targetWord');
  await click('#contextNext');
  await wait(here(16)+' .targetWord');
  await s.suspend();
  await s.resume();
  await wait(here(16)+' .targetWord');
  // The server has rotated the ticket, but its /context reply is not
  // visible yet. A late denial for the old ticket must not erase the new one.
  const moving = hold(s,'/context');
  await click('#contextPrev');
  await moving.arrived();
  await s.suspend();
  const obsolete = hold(s,'/check');
  await s.resume();
  await obsolete.arrived(409);
  moving.release();
  await wait(here(10)+' .targetWord');
  const delivered = page.waitForResponse(r=>r.url().endsWith('/check') && r.status()===409);
  obsolete.release();
  await delivered;
  await settled(page);
  await wait(here(10)+' .targetWord');
  await back();
  await wait(hit+':focus');
  assert.equal(await page.inputValue('#markSearch'),'boat');
  assert.equal(writes.length,4);
  await click('#toDesk');
  await wait(desk+':focus');
  await click('#logout');
  await s.signedOut();
}

async function recovery(f) {
  const s = learner(f);
  const {page,control,lang,click,wait,hidden,writes,original,pick} = s;
  await s.enter();
  await click('#deskTasks');
  await click(first);
  await wait(here(1));
  await pick(8);
  await original(8);
  await click('#toDesk');
  await wait(task);
  for (const fault of ['order','read']) {
    await control('fault',lang,fault);
    await wait('#care-check');
    await hidden(task);
    if (fault==='order') await wait(desk);
    else await hidden(desk);
    await control('fault',lang,'restore');
    await click('#care-check');
    await wait(task);
    await hidden('#shelf');
    assert.equal(hash(page),'');
    await click(task);
    await wait(here(8));
    await click('#toDesk');
    await wait(task+':focus');
  }
  for (const [entry,selector] of [[desk,'#shelf'],['#deskTasks','#taskDesk']]) {
    await click(entry);
    await wait(selector);
    await control('fault',lang,'read');
    await wait('#care-check');
    await hidden(selector);
    await control('fault',lang,'restore');
    await click('#care-check');
    await wait(selector);
    await hidden(desk);
    await click('#toDesk');
    await wait(entry+':focus');
  }
  assert.equal(writes.length,1);
  await click('#logout');
  await s.signedOut();
}

async function layout(f) {
  const s = learner(f);
  const {page,click,wait,fit,shot,zh,text,hidden} = s;
  await s.enter();
  await click('#deskTasks');
  await wait(first);
  assert.equal(await text('#free'),zh?'自由阅读':'Free reading');
  assert.equal(await text('#task'),zh?'任务精读':'Assignment');
  await page.fill('#deskQuery','ＬＡＮＴＥＲＮ  pier');
  await page.selectOption('#deskFilter','ready');
  assert(await page.locator('#deskQuery').evaluate(input=>input.scrollWidth<=input.clientWidth+1));
  await shot('filtered');
  await page.fill('#deskQuery','');
  const row = '.taskRow:nth-child(5)';
  await click(row);
  await wait(here(1));
  await click('.line[data-index="0"]');
  await wait('#bookmark');
  await s.edit('#bookmark',star,'saved');
  await s.original(1);
  await click('#toShelf');
  await wait(row+':focus');
  await fit(row);
  assert.equal(await page.inputValue('#deskFilter'),'all');
  await click('#toDesk');
  await wait(task);
  assert.match(await text(task),/A Notebook Above the City.*Their Street/s);
  for (const [width,height] of [[320,490],[390,690],[568,320],[640,360],[801,600],[844,390],[1280,800]]) {
    await page.setViewportSize({width,height});
    await page.evaluate(()=>scrollTo(0,0));
    await settled(page);
    await fit('#logout');
    await fit('#deskTasks');
    await page.locator(task).scrollIntoViewIfNeeded();
    await fit(task);
    const top = await y(page,task);
    await click(task);
    await wait(here(1));
    await fit('#logout');
    await fit('#toDesk');
    await fit('#taskWords');
    await hidden('#toShelf');
    await click('#toDesk');
    await wait(task+':focus');
    assert(Math.abs(await y(page,task)-top)<=1,'long-title desk restore '+width);
  }
  assert.equal(s.writes.length,1);
  await click('#logout');
  await s.signedOut();
}

async function slow(f) {
  const s = learner(f);
  const {page,click,wait,covered,count} = s;
  await s.enter();
  await click(desk);
  await click('#startReading');
  await wait(here(1));
  const before = count('/study');
  await s.suspend('blur');
  // Delay longer than one idle interval. Each request still falls through
  // to the same strict offline interceptor and the local Flask client.
  const delay = async route => {
    await new Promise(done=>setTimeout(done,1480));
    await route.fallback();
  };
  await page.route('**/check',delay);
  await s.resume('focus');
  await page.waitForTimeout(1250);
  await covered();
  await wait(here(1));
  await page.unroute('**/check',delay);
  assert.equal(count('/study'),before);
  assert.equal(s.writes.length,0);
  await click('#logout');
  await s.signedOut();
}

async function unavailable(f) {
  const s = learner(f);
  const {page,wait,hidden,count,click} = s;
  const resources = ['/deskentry.css','/deskentry.js','/reader.js','/desktop_desk_nav.js','/desktop_tasks.js'];
  await s.signedOut();
  for (const path of resources) {
    const before = count('/entry');
    s.once(path,()=>'drop');
    await page.reload();
    await wait('#deskUnavailable a');
    await hidden('#gate');
    await hidden('#loginA');
    await hidden('#student');
    assert.equal(count('/entry'),before);
    await click('#deskUnavailable a');
    await s.signedOut();
    assert.equal(count('/entry'),before+1);
  }
  console.log('Blocked individual missing resources',resources.length);
}

const cases = [[slow,'zh',390,690],[unavailable,'zh',320,490]];
for (const lang of ['zh','en']) {
  cases.push([contexts,lang,320,490],[recovery,lang,lang==='zh'?320:1280,lang==='zh'?490:800],[layout,lang,320,490],[interrupted,lang,320,490],[delayed,lang,1280,800]);
  for (const [width,height] of [[320,490],[1280,800]]) cases.push([routes,lang,width,height]);
}
run(cases).catch(error=>{ console.error(error); process.exitCode=1; });
