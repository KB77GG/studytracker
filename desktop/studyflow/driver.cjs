'use strict';
const assert = require('node:assert/strict');
const {rehearse} = require('./offline.cjs');
const {student,freeReading,freeReview,assignments,reread,here,word,first,second,pressed,star} = require('./student.cjs');

async function delayed(s, path, start, during) {
  let release, notify, timer;
  const held = new Promise(resolve=>release=resolve);
  const arrived = new Promise(resolve=>notify=resolve);
  s.once(path, async reply => { notify(reply.status); await held; });
  try {
    await start();
    const limit = new Promise((_,reject) => {
      timer = setTimeout(()=>reject(new Error('Missing response for ' + path)),6000);
    });
    await during(await Promise.race([arrived,limit]));
  } finally {
    clearTimeout(timer);
    release();
  }
}

// Actual SQLite rollback. Sign-out and navigation are student clicks made
// between the server decision and delivery of that decision to the page.
async function retention(s) {
  const {lang,control,click,wait,text,count,narrow,zh} = s;
  const before = count('/retain');
  await control('fail',lang,true);
  await delayed(s,'/retain',()=>click('#keepRecords'),async status => {
    assert.equal(status,503);
    await click('#task');
  });
  await wait('#retentionMessage');
  assert.match(await text('#retentionMessage'),zh ? /未能确认/ : /unconfirmed/);
  await s.home(false);
  await control('fail',lang,false);
  if (narrow) {
    await click('#keepRecords');
    await s.home(true);
    await click('#clearRecords');
    await wait('#confirmClear');
  }
  await control('fail',lang,true);
  await delayed(s,'/retain',()=>click(narrow ? '#confirmClear' : '#keepRecords'),async status => {
    assert.equal(status,503);
    await click('#logout');
  });
  await s.guest();
  const notice = await text('#signInMessage');
  assert.match(notice, narrow ? /清除|Clearing/ : /保留|Keeping/);
  assert.match(notice,/重新登录核对|sign back in to check/);
  assert.doesNotMatch(notice,/学员[甲乙]|Student [AB]|Lantern Pier/);
  await s.fit('#signInMessage');
  assert.equal(count('/retain')-before, narrow ? 3 : 2);
  await control('fail',lang,false);
  await s.login('B');
  assert.equal(await s.page.textContent('#signInMessage'),'');
  await s.empty();
}

async function landscape(s) {
  const {page,click,wait,pick,edit,original,fit,lang} = s;
  const initial = page.viewportSize();
  await click('#startReading');
  for (const [n,index] of [[9,4],[10,8],[16,38],[18,1],[19,8],[22,1],[31,10]]) {
    await pick(n);
    await edit(word(index),word(index)+pressed,'mark');
    await original(n);
  }
  await click('#toShelf');
  await wait('#resume');
  const before = s.writes.length;
  for (const [width,height] of [[568,320],[640,360],[1280,800]]) {
    await page.setViewportSize({width,height});
    await click('#openMarks');
    await page.fill('#markSearch','boat');
    await page.press('#markSearch','Enter');
    const item = '#markList button:first-child';
    for (const exact of [true,false]) {
      const focus = item+'[data-exact='+exact+']:focus';
      if (!exact) await click('#markNext');
      await wait(focus);
      const hit = focus+' mark';
      assert.match(await s.text(hit),exact ? /^boat\.?$/i : /^boatbuilder$/i);
      await fit(hit);
      await fit('#markSearch');
      const y = (await page.locator(hit).boundingBox()).y;
      if (width===1280) assert.equal(await page.evaluate(()=>scrollY),0);
      if (width===568) await s.shot(exact ? 'search' : 'next');
      await click(item);
      await wait(here(exact ? 10 : 9)+' mark.targetWord');
      await s.back();
      await wait(focus);
      await fit(hit);
      assert(Math.abs((await page.locator(hit).boundingBox()).y-y)<=1,lang+' lost mark position');
    }
    await click('#closeMarks');
    await wait('#openMarks:focus');
  }
  await page.setViewportSize(initial);
  assert.equal(s.writes.length,before);
  assert.match(await s.text('#resume'), s.position(31));
}

async function signOutDuringSave(s) {
  const {click,wait,edit,writes} = s;
  await click('#resume');
  if (!s.narrow) await wait(here(31));
  await wait(word(10)+pressed);
  await edit(word(10),word(10)+'[aria-pressed=false]','mark');
  await edit('#bookmark',star,'saved');
  const before = writes.length;
  await delayed(s,'/change',()=>click('#bookmark'),async status => {
    assert.equal(status,200);
    await click('#logout');
    await s.hidden('main');
    await s.hidden('#loginA');
  });
  await s.guest();
  await s.login('B',false);
  await click('#resume');
  await wait('#bookmark[aria-pressed=false]');
  await wait(word(10)+'[aria-pressed=false]');
  await s.attached(here(31));
  assert.deepEqual(writes.slice(before),[['free','saved',200]]);
  await s.logout();
}

async function learn(s) {
  await s.login();
  await freeReading(s);
  await freeReview(s);
  await assignments(s);
  await retention(s);
  await landscape(s);
  await signOutDuringSave(s);
  await s.login('A',false);
  await reread(s,s.narrow);
}

async function paused(s, selector) {
  await s.wait(selector);
  await s.hidden('main');
  await s.hidden('#shelf');
  assert.equal(await s.page.locator('.line,.reviewLine,.taskRow,.reviewRow,[data-passage]').count(),0);
  assert.equal(await s.page.inputValue('#search'),'');
}

async function withdrawal(a,b) {
  // Withdrawal applies to both editions. Expiry applies to one.
  await a.page.fill('#search','C12T5');
  await a.control('fault',a.lang,'read');
  await paused(a,'#care-check');
  await b.click('#taskResume');
  await b.click('#taskWords');
  await b.click('.reviewRow');
  await b.wait('.reviewLine[aria-current=true]');
  await b.control('assignment',102,'cancelled');
  await paused(b,'#retry');
  const start = [a.calls.length,b.calls.length];
  await a.page.waitForTimeout(1550);
  for (const s of [a,b]) {
    const traffic = s.calls.slice(start.shift());
    assert(traffic.length>0 && traffic.every(path=>path==='/check'), 'paused screen must check only the session');
  }
  await a.control('expire',a.lang);
  await a.guest();
  await b.control('exam','a',true);
  await b.guest();
  await a.control('fault',a.lang,'restore');
  await a.click('#loginA');
  await a.wait('#signInMessage');
  await a.guest();
  await b.control('exam','a',false);
  for (const s of [a,b]) {
    await s.login('A',false);
    await s.hidden('#taskResume');
    await s.click('#task');
    await s.wait(first);
    assert.equal(await s.page.locator('.taskRow').count(),8);
    assert.match(await s.text(first),s.position(s.one));
    await s.hidden(second);
    await s.logout();
  }
  await b.control('assignment',102,'ready');
}

async function exam(a,b) {
  await a.login('A',false);
  await a.home(a.narrow);
  await b.login('A',false);
  await b.home(b.narrow);
  await b.click('#taskResume');
  await b.click('#taskSaved');
  await b.click('.reviewRow');
  await b.wait('.reviewLine[aria-current=true]');
  await a.click('#taskResume');
  await a.wait(here(a.two));
  await a.control('fail',a.lang,true);
  await a.click('.line[data-index="28"]');
  await a.wait('#failure[open][data-state=unsaved]');
  await a.control('exam','a',true);
  await Promise.all([a.guest(),b.guest()]);
  await a.control('fail',a.lang,false);
  await a.control('exam','a',false);
}

async function lateCheck(a) {
  await a.login('A',false);
  await a.home(a.narrow);
  await a.control('fault',a.lang,'read');
  await paused(a,'#care-check');
  await a.control('fault',a.lang,'restore');
  // Release an old session's result only after B has a new shelf.
  const expire = a.zh;
  let delivered;
  await delayed(a,'/check',async()=>{
    if (expire) await a.control('expire',a.lang);
  },async status => {
    assert.equal(status,expire ? 401 : 200);
    await a.logout();
    await a.login('B',false);
    delivered = a.page.waitForResponse(r => r.url().endsWith('/check') && r.request().postDataJSON().sessionOnly);
  });
  const response = await delivered;
  assert.equal(response.status(),expire ? 401 : 200);
  // An interrupted 401 can lack a Playwright body-finished event. The
  // application acts on the HTTP status, then B must still own the page.
  await a.page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  assert.match(await a.text('#resume'),a.position(31));
  await a.hidden('#taskResume');
  await a.hidden('#record-care');
  await a.click('#resume');
  await a.attached(here(31));
  await a.logout();
}

async function study(zh,en) {
  const a = student(zh), b = student(en);
  await learn(a);
  await learn(b);
  await a.home(a.narrow);
  const [kept, temporary] = a.narrow ? [a,b] : [b,a];
  await withdrawal(kept,temporary);
  await exam(kept,temporary);
  await lateCheck(kept);
}

async function reopen(...editions) {
  for (const f of editions) {
    const s = student(f);
    await s.login('B');
    await s.empty();
    await s.logout();
    await s.login('A',!s.narrow);
    if (s.narrow) await reread(s,true);
    else await s.empty();
    assert.equal(s.writes.length,0);
    assert.equal(s.count('/retain'),0);
    await s.logout();
  }
}

async function main() {
  const phone = {width:320,height:490}, desk = {width:1280,height:800};
  for (const sizes of [{zh:phone,en:desk},{zh:desk,en:phone}]) await rehearse(sizes,study,reopen);
}

const timeout = setTimeout(()=>{ throw new Error('Offline test timed out'); },180000);
main().catch(error=>{console.error(error); process.exitCode=1;}).finally(()=>clearTimeout(timeout));
