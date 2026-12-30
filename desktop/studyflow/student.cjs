'use strict';
const assert = require('node:assert/strict');

const line = n => '.line[data-index="' + (n-1) + '"]';
const here = n => line(n) + '[aria-current=true]';
const word = i => '#current button[data-word="' + i + '"]';
const saved = '#saveStatus[data-state=saved]';
const star = '#bookmark[aria-pressed=true]';
const first = '#taskList .taskRow:first-child';
const second = '#taskList .taskRow:nth-child(9)';
const book = '#covers [data-book="cambridge-18"]';
const test = '#tests [data-test="2"]';
const pressed = '[aria-pressed=true]';
const clock = 'The Clock at Lantern Pier';

function student(f) {
  const {page, lang, writes, calls, narrow} = f;
  const zh = lang === 'zh';
  const read = zh ? 17 : 18, one = zh ? 7 : 9, two = zh ? 21 : 23;
  const click = selector => page.locator(selector).click();
  const wait = selector => page.locator(selector).waitFor({state:'visible'});
  const attached = selector => page.locator(selector).waitFor({state:'attached'});
  const hidden = async selector => assert(!await page.isVisible(selector),selector);
  const text = selector => page.innerText(selector);
  const esc = () => page.keyboard.press('Escape');
  const back = async () => assert(await page.evaluate(() => window.SageShelf.back()));
  const count = path => calls.filter(v=>v===path).length;
  const position = n => zh ? new RegExp('第 ' + n + ' / 36 句') : new RegExp('Sentence ' + n + ' of 36');
  const fit = async selector => {
    assert(await page.locator(selector).evaluate(node => {
      const {top,bottom,left,right} = node.getBoundingClientRect();
      return top >= -1 && bottom <= innerHeight + 1 && left >= -1 && right <= innerWidth + 1 &&
        document.documentElement.scrollWidth <= innerWidth + 1 &&
        node.contains(document.elementFromPoint((left+right)/2, (top+bottom)/2));
    }), 'clipped or obscured ' + selector);
  };

  async function guest() {
    await wait('#loginA');
    assert.doesNotMatch(await page.content(), /Lantern Pier|On her first morning|PRIVATE_SENTINEL/);
    assert.equal(await page.locator('dialog[open],.line,.taskRow,.reviewRow,.reviewLine,[data-kept],[data-passage],#markSearch,.targetWord').count(),0);
    for (const id of ['student','taskResume','saveStatus','care-message','failureText','failureTitle','toShelf','taskReview','retention']) {
      assert.equal((await page.textContent('#'+id)).trim(), '', id);
    }
    assert.deepEqual(await page.locator('input').evaluateAll(inputs=>inputs.map(i=>i.value).filter(Boolean)), []);
    assert.equal(new URL(page.url()).hash, '');
    await f.verify();
  }

  async function login(who='A', fresh=true) {
    await guest();
    await click('#login' + who);
    await wait(fresh ? '#startReading' : '#resume');
    assert.equal(await text('#student'), zh ? (who==='A' ? '学员甲' : '学员乙') : 'Student ' + who);
    await hidden('#record-care');
    if (fresh) {
      await hidden('#taskResume');
      await hidden('#resume');
      await wait('#retention[data-kept=false]');
    }
  }

  async function logout() {
    await click('#logout');
    await guest();
  }

  async function edit(button, result, action) {
    const before = writes.length;
    await click(button);
    await attached(result);
    await wait(saved);
    assert.equal(writes.length, before+1, button);
    assert.deepEqual(writes.at(-1).slice(1), [action,200]);
  }

  async function pick(n) {
    await edit(line(n), here(n), 'select');
    await wait('#study');
  }

  async function original(n) {
    if (narrow && await page.isVisible('#back')) await esc();
    await wait(here(n));
    await wait('#toShelf');
  }

  async function home(kept) {
    await wait('#retention[data-kept='+kept+']');
    await wait('#taskResume');
    assert.match(await text('#resume'), position(read));
    assert.match(await text('#taskResume'), position(two));
    assert.equal(await text('#taskResume .taskResumeTitle'), clock);
    assert.match(await text('.taskResumeRound'), zh ? /第 2 次/ : /Assignment 2/);
    await hidden('#record-care');
  }

  async function empty() {
    await click('#openSaved');
    await wait('#savedEmpty');
    await click('#closeSaved');
    await click('#openMarks');
    await wait('#markEmpty');
    await click('#closeMarks');
    await click('#task');
    await wait(first);
    assert.equal(await page.locator('.taskProgress.started').count(),0);
    await click('#free');
    await wait('#startReading');
  }

  return {...f,zh,read,one,two,click,wait,attached,hidden,text,esc,back,count,position,fit,
    guest,login,logout,edit,pick,original,home,empty};
}

async function freeReading(s) {
  const {page,zh,click,wait,text,edit,pick,original,fit,read,position,writes} = s;
  await click(book);
  await click(test);
  await wait('#passages .pending');
  assert.equal(await page.locator('#passages .pending button').count(),0);
  await click('#passages button:first-child');
  await wait(here(1));
  assert.notEqual(await text('main h1'), clock);
  await s.back();
  await wait('#passages button:focus');
  await wait(test + pressed);
  assert.equal(writes.length,0);
  await page.fill('#search','C12T5P1');
  await page.press('#search','Enter');
  await wait(here(1));
  assert.equal(await text('main h1'),clock);
  await pick(10);
  assert.equal(await text(word(8)),'boat');
  await edit(word(8), word(8)+pressed, 'mark');
  await original(10);
  await click('#paragraphs [data-label=D]');
  await pick(16);
  assert.equal(await page.locator('#current button').count(),45);
  assert.equal(await page.locator('#points li').count(),zh ? 4 : 0);
  assert.equal(await page.isVisible('#missingNotes'),!zh);
  if (!zh) assert.doesNotMatch(await text('body'), /[\u3400-\u9fff]/);
  await edit('#translate','#translation:not([hidden])','translation');
  assert.match(await text('#translation'),/螺栓/);
  await edit('#explain','#detail[hidden]','analysis');
  await edit('#explain','#detail:not([hidden])','analysis');
  const prior = writes.length;
  await click('#structure [data-start="33"]');
  await fit('#partLabel');
  assert.equal(await text('#current .partFocus'),'she');
  assert.equal(await page.getAttribute('.line .partFocus','data-token'),'33');
  await click('#partLabel');
  assert.equal(writes.length,prior);
  await edit(word(38),word(38)+pressed,'mark');
  await edit('#bookmark',star,'saved');
  await edit('#next',here(17),'select');
  await s.hidden('#translation');
  if (!zh) await edit('#next',here(18),'select');
  await original(read);
  await click('#toShelf');
  await wait('#results button:focus');
  assert.equal(await page.inputValue('#search'),'C12T5P1');
  await s.esc();
  await wait(book+pressed);
  await wait(test+pressed);
  assert.match(await text('#resume'),position(read));
}

async function freeReview(s) {
  const {page,click,wait,read,position,original,back,fit,writes} = s;
  const before = writes.length;
  await click(book);
  await click(test);
  await page.fill('#search','C12T5');
  await click('#openSaved');
  await wait('#savedList button');
  assert.equal(await page.locator('#savedList button').count(),1);
  await click('#savedList button');
  await wait(here(16));
  await click(here(16));
  await wait('#translation');
  await wait(star);
  await wait(word(38)+pressed);
  await original(16);
  await back();
  await wait('#savedList button:focus');
  await click('#closeSaved');
  await wait('#openSaved:focus');
  assert.equal(await page.inputValue('#search'),'C12T5');
  await click('#openMarks');
  await page.fill('#markSearch','boat');
  await page.press('#markSearch','Enter');
  const hit = '#markList button:first-child';
  await wait(hit+':focus');
  await fit(hit+' mark');
  assert.deepEqual(await page.locator('#markList mark').allTextContents(), ['boat','boat']);
  await click(hit);
  await wait(here(10)+' mark.targetWord[data-word="8"]');
  await click('#contextNext');
  await wait(here(16)+' mark.targetWord[data-word="38"]');
  await fit(here(16)+' .targetWord');
  await back();
  await wait(hit+':focus');
  assert.equal(await page.inputValue('#markSearch'),'boat');
  await s.esc();
  await wait('#markSearch:focus');
  await back();
  await wait('#openMarks:focus');
  assert.equal(await page.inputValue('#search'),'C12T5');
  await click('#clearSearch');
  await wait(test+pressed);
  await wait(book+pressed);
  assert.match(await s.text('#resume'),position(read));
  assert.equal(writes.length,before);
}


async function reviewTask(s) {
  const {page,click,wait,text,two,fit,writes,zh} = s;
  const before = writes.length;
  await wait(here(two));
  await fit('#taskWords');
  await click('#taskWords');
  const hit = '.reviewRow[data-index="15"][data-word="33"]';
  await wait(hit+':focus');
  assert.equal(await page.locator('.reviewRow').count(),1);
  assert.match(await text(hit+' .reviewAddress'),zh ? /第 2 个 she.*第 34 词/ : /she \(2 of 2\).*Word 34/);
  await click(hit);
  const current = '.reviewLine[aria-current=true][data-index="15"]';
  await wait(current+' .targetWord');
  await fit(current+' .targetWord');
  assert.equal(await text(current+' .targetWord'),'she');
  await page.goBack();
  await wait(hit+':focus');
  await click('#reviewSaved');
  await click('.reviewRow[data-index="15"]');
  await wait(current);
  assert.equal(await page.locator('.reviewLine').count(),36);
  await s.esc();
  await wait('.reviewRow:focus');
  await s.back();
  await wait('#taskWords:focus');
  await wait(here(two));
  assert.equal(writes.length,before);
}

async function assignments(s) {
  const {page,click,wait,zh,lang,one,two,pick,edit,original,text,position,writes,control} = s;
  await click('#task');
  await wait(second);
  assert.equal(await s.page.locator('.taskRow').count(),9);
  for (const row of [first,second]) {
    assert.equal(await text(row+' .taskTitle'),clock);
    assert.match(await text(row),zh ? /未开始/ : /New/);
  }
  assert.match(await text(first+' .taskRound'),/第 1 次|1st/);
  assert.match(await text(second+' .taskRound'),/第 2 次|2nd/);
  await click(first);
  await wait(here(1));
  await pick(one);
  await edit(word(0),word(0)+pressed,'mark');
  await original(one);
  await click('#toShelf');
  await wait(first+':focus');
  assert.match(await text(first),position(one));
  await click(second);
  await wait(here(1));
  await pick(16);
  await wait('#bookmark[aria-pressed=false]');
  await s.hidden('#translation');
  assert.equal(await page.locator('#current [aria-pressed=true]').count(),0);

  const base = writes.length;
  await control('fail',lang,true);
  await click('#bookmark');
  await wait('#failure[open][data-state=unsaved]');
  await control('fail',lang,false);
  await click('#retrySave');
  await wait(star);
  await wait(saved);
  s.once('/change',()=>'lost');
  await click(word(33));
  await wait('#failure[open][data-state=uncertain]');
  await click('#retrySave');
  await wait(word(33)+pressed);
  await wait(saved);
  assert.deepEqual(writes.slice(base),[['task','saved',503],['task','saved',200],['task','mark',200]]);
  await original(16);
  await pick(two);
  await original(two);
  await reviewTask(s);
  await click('#toShelf');
  await wait(second+':focus');
  await s.fit(second);
  assert.match(await text(second),position(two));
  await click('#free');
  await s.home(false);
}

async function reread(s, kept) {
  const {page,click,wait,attached,text,original,one,read,writes} = s;
  const before = writes.length;
  await s.home(kept);
  await click('#taskResume');
  await reviewTask(s);
  await click('#toShelf');
  await wait('#taskResume:focus');
  await click('#resume');
  await attached(here(read));
  await original(read);
  await click('#toShelf');
  await wait('#resume:focus');
  await click('#task');
  await click(first);
  await wait(here(one));
  assert.match(await text('#taskWords'),/1$/);
  assert.match(await text('#taskSaved'),/0$/);
  assert.equal(await page.locator('.line mark').count(),1);
  await attached(word(0)+pressed);
  await click('#free');
  await s.home(kept);
  await freeReview(s);
  await s.home(kept);
  assert.equal(writes.length,before);
}

module.exports = {student,freeReading,freeReview,assignments,reread,here,word,star,first,second,pressed};
