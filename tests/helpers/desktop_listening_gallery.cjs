'use strict';
// Render the actual template and run the paper scripts under the desktop request
// policy. Use an explicitly supplied synthetic MP3, never a library recording.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const {randomInt} = require('node:crypto');
const {chromium} = require('playwright');
const {allowRequest} = require('../../desktop/src/main/policy.ts');
const pages = JSON.parse(execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', ['-IB','-c',`
import json, runpy
t = runpy.run_path("tests/test_desktop_listening_gallery.py")
def paper(long):
    sample = t["sample"](long)
    return dict(task=t["render"](sample), receipt=t["render"](sample, 27), review=t["payload"](sample, True))
print(json.dumps(dict(path=t["PATH"], nonce=t["NONCE"], version=t["VERSION"], short=paper(False), long=paper(True))))
`]));
const origin = 'http://127.0.0.1:' + randomInt(49152,65536);
const headers = {'content-security-policy': "default-src 'self'; script-src 'self' 'nonce-" + pages.nonce +
  "'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"};
const recording = fs.readFileSync(process.env.GALLERY_SYNTHETIC_MP3);

// Keep native MP3 seeking, playback and events. A fast sequence can leave
// currentTime at A indefinitely even though the play button says "暂停".
async function exerciseSelection(page) {
  await page.evaluate(async () => {
    const get = key => document.querySelector('[data-lr="'+key+'"]');
    const click = key => get(key).click();
    const seek = time => {
      get('seek').value = time;
      get('seek').dispatchEvent(new Event('input',{bubbles:true}));
    };
    const sleep = ms => new Promise(resolve => setTimeout(resolve,ms));
    const check = (condition,step) => {
      if (!condition) throw Error([step,audio.currentTime,audio.seeking,audio.paused,get('status')?.textContent].join(' '));
    };
    async function until(condition,step) {
      for (let i=0;i<200 && !condition();i++) await sleep(10);
      check(condition(),step);
    }
    const idle = () => !audio.seeking && audio.paused;
    await until(idle,'open');
    const original = audio.currentTime, rate = audio.playbackRate;
    for (const delay of [140,55,16,0]) {
      let completed = 0;
      const count = () => completed++;
      audio.addEventListener('seeked',count);
      seek(2.4);
      if (delay) await sleep(delay);
      click('a');
      seek(3.1);
      if (delay) await sleep(delay);
      click('b');
      check(get('range').textContent.includes('0:02.4 – 0:03.1'),'selected '+delay);
      await until(() => completed>0 && idle() && Math.abs(audio.currentTime-2.4)<.08,'return A '+delay);
      audio.removeEventListener('seeked',count);
      if (!delay) check(completed===1,'expected a single seek, got '+completed);
      click('play');
      await sleep(350);
      check(!audio.paused && !audio.seeking && audio.currentTime>2.55,'advance '+delay);
      await until(idle,'stop '+delay);
      check(Math.abs(audio.currentTime-3.1)<.14 && get('status').textContent.includes('播完'),'end B '+delay);
      click('reset');
    }
    // No yield between the drag, marks, replay and speed change.
    for (let i=0;i<36;i++) seek(1+i/10);
    click('a');
    seek(5.6);
    click('b');
    click('play');
    click('replay');
    click('replay');
    get('rate').value='1.5';
    get('rate').dispatchEvent(new Event('change'));
    check(get('range').textContent.includes('0:04.5 – 0:05.6'),'drag range');
    await until(() => !audio.paused && !audio.seeking && audio.currentTime>4.65,'drag replay');
    check(audio.playbackRate===1.5 && audio.currentTime<5.6,'replay rate');
    await until(idle,'replay stop');
    check(Math.abs(audio.currentTime-5.6)<.14,'drag B');
    check(get('answer').hidden && !get('answer').textContent,'blind');
    for (let i=0;i<4;i++) {
      const old = get('dialog');
      seek(2.4);
      click('play');
      click('close');
      old.querySelector('[data-lr=mute]').click();
      old.querySelector('[data-lr=reveal]').click();
      check(!audio.muted && !old.querySelector('[data-lr=answer]').textContent,'retired controls');
      check(!get('dialog') && audio.paused && audio.playbackRate===rate &&
        Math.abs(audio.currentTime-original)<.08 && document.activeElement===get('open'),'restore');
      click('open');
    }
    await until(idle,'reopen');
    check(Math.abs(audio.currentTime-original)<.08 && document.activeElement===get('play'),'restored time');
  });
}

async function exercise(browser, long) {
  const paper = long ? pages.long : pages.short;
  const page = await browser.newPage({offline:true,permissions:[],viewport:{width:1024,height:668},
    reducedMotion:'reduce',serviceWorkers:'block'});
  page.setDefaultTimeout(4200);
  const errors = [], sent = [], expected = [];
  let result, offline = false, mediaMode = 'pass', pending, requests = 0;
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', msg => { if (/content security policy/i.test(msg.text())) errors.push(msg.text()); });
  await page.route('**/*', async route => {
    const req = route.request(), {pathname:path,search} = new URL(req.url());
    const type = {document:'mainFrame', fetch:'xhr'}[req.resourceType()] || req.resourceType();
    if (!allowRequest(origin, req.url(), req.method(), type)) {
      errors.push('policy: ' + path);
      return route.abort();
    }
    if (path.startsWith('/static/')) return route.fulfill({path:'.' + path});
    if (path === pages.path) return route.fulfill({contentType:'text/html',headers,body:result ? paper.receipt : paper.task});
    if (path === pages.path + '/audio/' + pages.version) {
      requests++;
      if (mediaMode === 'fail') return route.abort();
      if (mediaMode === 'wait') await new Promise(resolve => { pending = resolve; });
      const start = Number(req.headers().range?.match(/bytes=(\d+)/)?.[1] || 0);
      return route.fulfill({status:206,contentType:'audio/mpeg',body:recording.subarray(start),
        headers:{'accept-ranges':'bytes','content-range':'bytes '+start+'-'+(recording.length-1)+'/'+recording.length}});
    }
    if (path === pages.path + '/submit') {
      const {answers} = req.postDataJSON();
      sent.push(req.postDataJSON());
      if (offline) return route.abort();
      const results = Object.entries(answers).map(([id,value]) => ({
        id, value, answer:id==='q11'?'Monday':id==='q12'?'harbour':id.includes(',')?'A,C':'A',
        status:!value?'unanswered':id.includes(',')?'partial':id==='q11'?'correct':'incorrect',
        marks:id.includes(',')?2:1, awarded:Number(id.includes(',')||id==='q11')
      }));
      result = {ok:true,received:true,synced:true,attempt_id:27,material_version:pages.version,
        review:paper.review,submission:{task_id:8,answers,results,correct_count:2,total_count:long?10:4,attempt_count:1}};
      return route.fulfill({json:result});
    }
    if (path === pages.path + '/submission') {
      if (offline && search) return route.abort();
      if (result) expected.push(req.headers()['x-practice-receipt']);
      return route.fulfill({json:result || {ok:true,received:false,submission:null}});
    }
    if (path === '/api/practice/identity') return route.fulfill({json:{ok:true,owner_key:'synthetic'}});
    errors.push('unexpected: ' + path);
    return route.abort();
  });
  async function check(name,selectors=[]) {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    if (process.env.GALLERY_PICTURES) await page.screenshot({path:process.env.GALLERY_PICTURES+'/'+name+'.png'});
    const bad = await page.evaluate(selectors => {
      const els = [document.documentElement,...document.querySelectorAll(
        '#spTop,#spPlayer,#spGrade,#spActions,#spBottom,#sectionsRoot,#transcriptPanel,#spReview,dialog[open],.dl-track,.pp-main')];
      return els.filter(n => n.getClientRects().length && n.scrollWidth > n.clientWidth + 1)
        .map(n => n.id || n.className || n.tagName).concat(selectors.filter(selector => {
          const rect = document.querySelector(selector)?.getBoundingClientRect();
          return !rect?.width || !rect.height || rect.y < 0 || rect.bottom > innerHeight+1 || rect.x < 0 || rect.right > innerWidth+1;
        }));
    }, selectors);
    assert.deepEqual(await page.locator('button[hidden]:visible,[data-lr][hidden]:visible').evaluateAll(
      nodes => nodes.map(el => el.id || el.className || el.tagName)), []);
    assert.deepEqual(errors, []);
    assert.deepEqual(bad, [], name);
    console.log(name);
  }
  const size = (width,height) => page.setViewportSize({width,height});
  const press = (sel,key='Enter') => page.locator(sel).press(key);
  const focus = async sel => assert(await page.locator(sel).evaluate(el => el === document.activeElement), sel);
  const visible = async sel => {
    try { await page.locator(sel).waitFor({state:'visible'}); }
    catch(e) {
      console.log(errors,sent.length,await page.evaluate(() => document.body.innerText.slice(-360)));
      throw e;
    }
  };
  const wait = expression => page.waitForFunction(expression);
  const seek = (sel,t) => page.locator(sel).evaluate((el,value) => {
    el.value=value;
    el.dispatchEvent(new Event('input',{bubbles:true}));
  },t);
  const show = key => '[data-lr="'+key+'"]';
  const q11 = '.answer-input[data-id=q11]', q12 = '.answer-input[data-id=q12]';
  const controls = ['#spPlay','#spRate','#spSeek','#spTop .gallery-name','#spBottom','#submitBtn'];
  await page.goto(origin + pages.path);
  await visible('#spHint');
  await wait(() => audio.readyState >= 1 && audio.duration > 10);
  await page.keyboard.press('Tab');
  await focus('[data-practice-back]');
  await press('[data-practice-back]');
  await visible('#practiceExitDialog[open]');
  await page.keyboard.press('Escape');
  await focus('[data-practice-back]');
  await check(long?'task-long':'task',[...controls,q11]);
  await page.selectOption('#spRate','1.25');
  await seek('#spSeek',6);
  await wait(() => !audio.seeking && audio.currentTime >= 5.99);
  if (!long) {
    for (const trigger of ['#spRetry','#spPlay']) {
      mediaMode = 'fail';
      await page.evaluate(() => audio.load());
      await visible('#spRetry');
      if (trigger === '#spPlay') {
        await press('#spRetry');
        await wait(() => !!audio.error && !document.querySelector("#spPlay").disabled);
      }
      await check('failed-'+trigger.slice(1),['#spRetry']);
      mediaMode = 'wait';
      pending = null;
      const before = requests;
      await press(trigger);
      for (let i=0; !pending && i<100; i++) await page.waitForTimeout(20);
      assert(pending);
      assert(await page.isDisabled('#spPlay'));
      await page.evaluate(() => document.querySelector('#spPlay').click());
      assert.equal(requests,before+1);
      mediaMode = 'pass';
      pending();
      await wait(() => audio.readyState >= 2 && !audio.seeking && !document.querySelector("#spPlay").disabled);
      assert(await page.evaluate(() => audio.currentTime >= 5.9 && audio.paused && audio.playbackRate === 1.25));
    }
  }
  await press('#spPlay');
  await wait(() => !audio.paused && audio.currentTime > 6.1);
  await press('.q-chip[data-id=q12]');
  await wait(() => document.activeElement.dataset.id==="q12");
  assert(await page.evaluate(() => !audio.paused && audio.currentTime>6));
  await press('#spPlay');
  await press('#spRewind');
  await wait(() => audio.paused && !audio.seeking && audio.currentTime < 4);
  await page.fill(q11,'Monday');
  await page.fill(q12,'pier');
  await press('#toggleQuestionFlag');
  await visible('.q-chip.is-flagged[data-id=q12]');
  await press('#spOverview');
  await check(long?'card-long':'card',['#spReturn']);
  await page.keyboard.press('Escape');
  await focus('#spOverview');
  await page.check('input[type=checkbox][value=A]');
  if (long) {
    await size(1280,800);
    await page.check('[data-id=q15] input[value=B]');
    await check('radio',['[data-id=q15] input:checked']);
    await press('#spSize'); await press('#spSize');
    await size(768,512);
    await check('zoom',controls);
    await size(480,320);
    await check('zoom-small',['#spPlay','#spRate','#spBottom','#submitBtn']);
    await size(1024,668);
    await press('#spSize'); await press('#spSize');
  }
  await seek('#spSeek',7);
  await press('#spMute');
  await visible('[data-practice-save-status][data-tone=saved]');
  await wait(() => !audio.seeking && audio.currentTime >= 6.99);
  await page.reload();
  await visible('.q-chip.is-flagged[data-id=q12]');
  await wait(() => audio.readyState && audio.paused && audio.muted && audio.playbackRate===1.25 && audio.currentTime >= 6.9);
  assert.equal(await page.inputValue(q12),'pier');
  assert(await page.isChecked('input[type=checkbox][value=A]'));
  await press('#spMute');
  await size(1680,940);
  await check(long?'wide-long':'wide',controls);
  await size(1024,668);
  await press('#submitBtn');
  await check(long?'confirm-long':'confirm',['#spConfirm']);
  await page.keyboard.press('Escape');
  await focus('#submitBtn');
  await page.locator('#spCheck').waitFor({state:'detached'});
  offline = long;
  await press('#submitBtn');
  await visible('#spCheck[open] #spConfirm');
  await press('#spConfirm');
  if (long) {
    const action = '#paperDelivery button:first-of-type';
    await visible(action);
    await focus(action);
    assert.match(await page.textContent('#paperDelivery'),/交卷结果待确认/);
    offline = false;
    await press(action);
    await visible('#paperDelivery button:text("重试本次交卷")');
    await focus(action);
    assert.equal(sent.length,1);
    await press(action);
    await visible('#spReview > nav');
    assert.deepEqual(sent[1],sent[0]);
  }
  await visible('#spReview > nav');
  await press('#spReview [data-mode=wrong]');
  await visible('#spReview [data-mode=wrong][aria-pressed=true]');
  await focus('#spReview [data-mode=wrong]');
  assert.equal((await page.innerText('#nextQuestion')).trim(),'返回学习桌');
  if (long) {
    // The restored Q15 is the last mistake. Selecting the first is now explicit.
    await press('.q-chip[data-id=q12]');
    await wait(() => currentQuestionId==='q12' && document.querySelector('.sp-answers')?.textContent.includes('pier'));
    assert.equal((await page.innerText('#nextQuestion')).trim(),'下一道错题');
    await press('#nextQuestion');
    await visible('#nextQuestion[data-review-exit]');
    assert.equal(await page.evaluate(() => currentQuestionId),'q15');
    await press('.q-chip[data-id=q12]');
    await visible('#nextQuestion:not([data-review-exit])');
  }
  assert.match(await page.textContent('.sp-answers'),/pier.*harbour/s);
  await check(long?'review-long':'review',[show('open'),'.sp-pairs-open']);
  assert.match(await page.textContent(show('open')),/手动/);
  assert.equal(await page.locator('.dl-proof').count(),0);
  await press('#spPlay');
  await wait(() => !audio.paused);
  await press('.q-chip[data-id=q13]');
  await wait(() => audio.paused);
  await visible('.sp-answers .partial');
  await check(long?'partial-long':'partial');
  await press('.q-chip[data-id=q12]');
  await visible('.sp-answers .wrong');
  await press('.sp-pairs-open');
  await visible('.sp-pairs[open]');
  await check(long?'pairs-long':'pairs',['[data-pair=check]']);
  await page.fill('[data-pair=search]','shuttle');
  await page.getByRole('button',{name:'catch',exact:true}).click();
  await page.locator('.pp-lines p:visible [data-word]').first().click();
  await press('[data-pair=check]');
  await focus('.pp-feedback');
  assert.match(await page.textContent('.pp-feedback'),/自行判断/);
  await check(long?'feedback-long':'feedback');
  await page.keyboard.press('Escape');
  await wait(() => document.activeElement.matches('.sp-pairs-open'));
  const time = await page.evaluate(() => audio.currentTime);
  await press(show('open'));
  await focus(show('play'));
  await check(long?'manual-long':'manual',[show('a'),show('b'),show('reveal')]);
  if (long) {
    await size(768,512);
    await check('manual-zoom',[show('a'),show('b'),show('play')]);
    await size(1024,668);
  }
  await exerciseSelection(page);
  assert.match(await page.textContent('.sp-answers'),/pier.*harbour/s);
  console.log(long?'rapid-long':'rapid');
  await page.selectOption(show('rate'),'1.5');
  await press(show('mute'));
  assert(await page.evaluate(() => audio.muted));
  await press(show('play'));
  await wait(() => !audio.paused);
  await press(show('a'));
  assert(await page.evaluate(() => !audio.paused));
  await press(show('play'));
  await wait(() => audio.paused);
  await seek(show('seek'),9);
  await press(show('b'));
  await press(show('loop'));
  await press(show('play'));
  await wait(() => !audio.paused && audio.currentTime >= 6.9);
  if (!long) {
    await wait(() => !audio.paused && audio.currentTime > 8.6);
    await wait(() => !audio.paused && audio.currentTime < 7.65);
  }
  await page.fill(show('input'),'test draft');
  await press(show('reveal'));
  await focus(show('answer'));
  assert.deepEqual(await page.locator('.dl-attempt dd').allTextContents(),['pier','harbour']);
  assert.equal(await page.inputValue(show('input')),'test draft');
  await check(long?'compare-long':'compare',[show('answer')]);
  await page.keyboard.press('Escape');
  await focus(show('open'));
  await wait(() => audio.paused && !audio.muted && audio.playbackRate === 1.25);
  assert(Math.abs(await page.evaluate(() => audio.currentTime)-time)<.1);
  await press(show('open'));
  assert.equal(await page.inputValue(show('input')),'');
  if (!long) {
    await seek(show('seek'),await page.evaluate(() => audio.duration-2.0));
    await press(show('play'));
    await wait(() => !audio.paused);
    await press(show('a'));
    await wait(() => audio.paused && audio.ended).catch(async error => {
      console.log(await page.evaluate(() => [audio.paused,audio.ended,audio.currentTime,audio.duration,audio.readyState,audio.seeking,audio.buffered.end(0),document.querySelector('.dl-track')?.innerText]));
      throw error;
    });
    assert.match(await page.textContent(show('status')),/播完/);
  }
  await press(show('close'));
  await page.reload();
  await visible('#spReview > nav');
  assert.equal(expected.at(-1),'27');
  await size(1280,800);
  await check(long?'receipt-long':'receipt',['#spGrade',show('open')]);
  await size(720,560);
  await press('[data-pane=transcript]');
  await check(long?'transcript-long':'transcript',['#transcriptPanel']);
  await press('[data-pane=analysis]');
  await check(long?'narrow-long':'narrow',['#spReview']);
  if (long) {
    await size(480,320);
    await check('review-compact',['#spReview','#spPlay','#spGrade']);
    await press(show('open'));
    await check('manual-compact',[show('play')]);
    await press(show('reveal'));
    await focus(show('answer'));
    await page.keyboard.press('Escape');
    await focus(show('open'));
  }
  assert.equal(sent.length,long?2:1);
  await page.close();
}

(async()=>{
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-output','--disable-audio-input','--disable-background-networking',
      '--host-resolver-rules=MAP * ~NOTFOUND']});
  try { for (const long of [false,true]) await exercise(browser,long); }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode=1; });
