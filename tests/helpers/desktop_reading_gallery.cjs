'use strict';
// Local Jinja + actual desktop scripts. No listener, external requests or application imports.
const {chromium} = require('playwright');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const {allowRequest, entry} = require('../../desktop/src/main/policy.ts');
const pages = JSON.parse(execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', ['-B','-I','-c',`
import runpy, json
desk = runpy.run_path("tests/test_desktop_gallery.py")["DesktopGalleryTest"]()
desk.setUp()
t = runpy.run_path("tests/test_desktop_reading_gallery.py")
def paper(long):
    sample = t['sample'](long)
    return dict(task=t["render"](sample), receipt=t["render"](sample, 31),
                review=t["PAYLOAD"]["build_review_payload"](sample, "reading"))
print(json.dumps(dict(path=t["PATH"], nonce=t["NONCE"], desk=desk.desk(),
                      short=paper(False), long=paper(True))))
`]));
const origin = 'http://127.0.0.1:52410';
const url = origin + pages.path;
const headers = {'content-security-policy': "default-src 'self'; script-src 'self' 'nonce-" + pages.nonce +
  "'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"};

async function exercise(browser, long = false) {
  const paper = long ? pages.long : pages.short;
  const page = await browser.newPage({viewport:{width:960,height:640}, reducedMotion:'reduce', serviceWorkers:'block'});
  page.setDefaultTimeout(3500);
  const errors = [], sent = [], expected = [];
  let result, offline = false;
  page.on('pageerror', err => errors.push(err.message));
  page.on('console', message => { if (/content security policy/i.test(message.text())) errors.push(message.text()); });
  await page.route('**/*', route => {
    const req = route.request(), {pathname:path,search} = new URL(req.url());
    const type = {document:'mainFrame', fetch:'xhr'}[req.resourceType()] || req.resourceType();
    if (!allowRequest(origin, req.url(), req.method(), type)) {
      errors.push('policy: ' + path);
      return route.abort();
    }
    if (path.startsWith('/static/')) return route.fulfill({path:'.' + path});
    if (path === entry || path === pages.path) return route.fulfill({contentType:'text/html', headers,
      body:path === entry ? pages.desk : result ? paper.receipt : paper.task});
    if (path === pages.path + '/submit') {
      const {answers} = req.postDataJSON();
      sent.push(req.postDataJSON());
      if (offline) return route.abort();
      const results = paper.review.passages[0].groups.flatMap(g => g.questions).map(({id,answer}) => ({
        id, answer, status:id === 'q3' ? 'correct' : answers[id] ? 'incorrect' : 'unanswered'
      }));
      result = {ok:true, received:true, synced:true, attempt_id:31, review:paper.review,
        submission:{answers, results, correct_count:1, total_count:results.length}, result:{correct:1,results}};
      return route.fulfill({json:result});
    }
    if (path === pages.path + '/submission') {
      if (offline && search) return route.abort();
      if (result) expected.push(req.headers()['x-practice-receipt']);
      return route.fulfill({json:result || {ok:true, received:false, submission:null}});
    }
    const reading = {material:'ielts10_test1_reading',scope:2,attempt:31,correct:1,total:long?12:2};
    const date = '2026-12-26', title = '剑雅 10 Test 1 阅读';
    const records = [{id:31,task:8,kind:'reading',wrong:1,title,date,...reading}];
    const json = {
      '/api/practice/tasks': {groups:{today:[{id:8,title,date,desktop_reading:reading,status:'done'}]}},
      '/api/practice/history': {records}, '/api/practice/recent': {records},
      '/api/practice/mock-exams': {sessions:[]}, '/api/practice/identity': {ok:true,owner_key:'synthetic'}
    }[path];
    if (!json) errors.push('unexpected: ' + path);
    return route.fulfill({json:json || {}});
  });
  const test = async (name, selectors = []) => {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    if (process.env.GALLERY_PICTURES)
      await page.screenshot({path:process.env.GALLERY_PICTURES + '/' + name + '.png'});
    const bad = await page.evaluate(selectors => {
      const els = [document.documentElement,...document.querySelectorAll(
        '#spTop,#spTimer,#spGrade,#spBottom,#spProgress,#spActions,#passagePanel,#questionPanel,#spReview,dialog[open],#spReadContext,.sr-scroll')];
      return els.filter(n => n.getClientRects().length && n.scrollWidth > n.clientWidth + 1)
        .map(n => n.id || n.className || n.tagName).concat(selectors.filter(selector => {
          const rect = document.querySelector(selector)?.getBoundingClientRect();
          return !rect?.width || !rect.height || rect.y < 0 || rect.bottom > innerHeight + 1 || rect.x < 0 || rect.right > innerWidth + 1;
        }));
    }, selectors);
    assert.deepEqual(errors, []);
    assert.deepEqual(bad, [], name);
    console.log(name);
  };
  const size = (width,height) => page.setViewportSize({width,height});
  const press = (sel,key='Enter') => page.locator(sel).press(key);
  const focus = async sel => assert(await page.locator(sel).evaluate(el => el === document.activeElement), sel);
  const visible = sel => page.locator(sel).waitFor({state:'visible'});
  const q3 = 'input[data-qid=q3]', q4 = 'input[data-qid=q4]';
  await page.goto(url);
  await visible('#spHint');
  await page.keyboard.press('Tab');
  await focus('[data-practice-back]');
  await press('[data-practice-back]');
  await visible('#practiceExitDialog[open]');
  await page.keyboard.press('Escape');
  await focus('[data-practice-back]');
  await press('#spPause');
  await visible('.sp-dialog[open]');
  await page.keyboard.press('Escape');
  await focus('#spPause');
  await press('#spHint');
  await visible('#spGuide[open]');
  await page.keyboard.press('Escape');
  await focus('#spHint');
  await test(long?'long':'task', ['#spTop .gallery-name','#submitBtn','#spProgress','#spReadingBar','#readingSplitter',q3]);
  assert(await page.evaluate(() => document.fonts.check('24px "Bodoni Moda"')));
  await page.evaluate(() => {
    const text = document.querySelector('#passagePanel .paragraph').lastChild;
    const i = text.data.indexOf('rain in copper');
    getSelection().setBaseAndExtent(text,i,text,i+4);
  });
  await page.click('.ex-hl-primary');
  await visible('#passagePanel .ex-hl');
  if (long) {
    await page.evaluate(() => {
      const write = Storage.prototype.setItem;
      window.blockDraft = true;
      Storage.prototype.setItem = function(key,value) {
        if (window.blockDraft && key.endsWith(':answers')) throw Error('storage');
        write.call(this,key,value);
      };
    });
  }
  await page.fill(q3,'April');
  await page.fill(q4,'iron');
  if (long) {
    await visible('[data-practice-save-status][data-tone=error]');
    await test('save-error', ['[data-practice-save-retry]']);
    await press('#submitBtn');
    await press('#spConfirm');
    await visible('#paperDelivery button');
    assert.match(await page.textContent('#paperDelivery'),/未能保存答卷/);
    assert.equal(sent.length,0);
    await press('#paperDelivery button');
    await focus('#submitBtn');
    await visible('[data-practice-save-retry]');
    await page.evaluate(() => { window.blockDraft = false; });
    await page.locator('[data-practice-save-retry]').focus();
    await focus('[data-practice-save-retry]');
    await press('[data-practice-save-retry]');
  }
  await visible('[data-practice-save-status][data-tone=saved]');
  await size(1440,900);
  await test(long?'long-wide':'wide', [q4]);
  await size(960,640);
  if (long) {
    await press('#readingSplitter','ArrowRight');
    assert.equal(await page.getAttribute('#readingSplitter','aria-valuenow'),'52');
    for (let i=0;i<5;i++) await page.keyboard.press('ArrowRight');
    await press('#spSize');
    await press('#spSize');
    await test('large-type',['#spTop','#spBottom']);
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--sp-scale')),'1.3');
    await press('#readingSplitter','Home');
    assert.equal(await page.getAttribute('#readingSplitter','aria-valuenow'),'50');
    await press('#spSize');
    await press('#spSize');
    await page.evaluate(() => { document.querySelector('#passagePanel').scrollTop = 240; });
    await page.check('[data-qid=q5] input[value=B]');
    await press('#toggleQuestionFlag');
    await visible('.q-chip.is-flagged[data-question-nav=q5]');
    await test('radio',['[data-qid=q5] input:checked']);
    assert.equal(await page.locator('#passagePanel').evaluate(el=>el.scrollTop),240);
    assert(await page.locator('#questionPanel').evaluate(el=>el.scrollTop>0));
    await press('#spOverview');
    await visible('#spCard .is-flagged[data-question=q5]');
    await press('#spCard [data-question=q4]');
    await page.waitForFunction(() => document.activeElement.dataset.qid === 'q4');
    await visible('[data-practice-save-status][data-tone=saved]');
  }
  await page.reload();
  await visible('#passagePanel .ex-hl');
  assert.equal(await page.inputValue(q3),'April');
  assert.equal(await page.inputValue(q4),'iron');
  if (long) {
    assert(await page.isChecked('[data-qid=q5] input[value=B]'));
    await visible('.q-chip.is-flagged[data-question-nav=q5]');
    await size(768,512);
    await press('[data-reading-pane-button=article]');
    await test('zoom-article',['#passagePanel','#submitBtn']);
    await press('[data-reading-pane-button=questions]');
    await test('zoom-questions',['#questionPanel','#submitBtn']);
    await size(960,640);
  }
  await press('#submitBtn');
  await focus('#spReturn');
  await page.keyboard.press('Escape');
  await page.locator('#spCheck').waitFor({state:'detached'});
  await focus('#submitBtn');
  assert.equal(sent.length,0);
  await press('#submitBtn');
  await test(long?'incomplete':'confirm', ['#spConfirm']);
  assert.match(await page.textContent('#spCheckTitle'),long?/9 题未答/:/确认交卷/);
  offline = long;
  await press('#spConfirm');
  if (long) {
    const action = '#paperDelivery button:first-of-type';
    await visible(action);
    await page.keyboard.press('Escape');
    await test('pending',[action]);
    await focus(action);
    assert.match(await page.textContent('#paperDelivery'),/交卷结果待确认/);
    offline = false;
    await press(action);
    await page.waitForSelector('#paperDelivery button:text("重试本次交卷")');
    await focus(action);
    assert.equal(sent.length,1);
    await press(action);
    await visible('#spReview > nav');
    assert.equal(sent.length,2);
    assert.deepEqual(sent[1],sent[0]);
  }
  await visible('#spReview > nav');
  await press('#spReview [data-mode=wrong]');
  await visible('#spReview [data-mode=wrong][aria-pressed=true]');
  await focus('#spReview [data-mode=wrong]');
  await test(long?'review-long':'review', ['#spReadDeep','#spEvidence blockquote']);
  assert.equal((await page.textContent('.sp-answers')).replace(/\s/g,''),'我的答案iron正确答案copper');
  assert.equal(await page.textContent('#spEvidence blockquote'),'They collected the rain in copper bowls.');
  assert.equal(await page.textContent('.dr-verdict'),'答错');
  await press('#spEvidence button:first-of-type');
  await test(long?'proof-long':'proof',['mark.sp-proof:first-of-type']);
  await press('#spReadDeep');
  await test(long?'dialog-long':'dialog',['#spReadDraft','#spReadClose']);
  const current = '#spReadContext [aria-current=true]';
  const move = async (key,line) => {
    await press(current,key);
    await focus(current);
    assert.equal(await page.getAttribute(current,'data-line'),String(line));
    assert.equal(await page.locator('#spReadContext button[tabindex="0"]').count(),1);
  };
  await page.fill('#spReadDraft','他们用铜碗收集雨水。');
  await page.keyboard.press('ArrowUp');
  assert.equal(await page.getAttribute(current,'data-line'),'2');
  await move('ArrowDown',3);
  assert.deepEqual((await page.locator('.dr-state').allTextContents()).slice(0,3),['待看','已看','当前']);
  await move('Home',1);
  await press('#spReadEvidence');
  assert.equal(await page.inputValue('#spReadDraft'),'他们用铜碗收集雨水。');
  await press('#spReadCheck');
  await focus('#spReadReference');
  await test(long?'check-long':'check',['#spReadReference p:first-of-type']);
  assert.match(await page.textContent('#spReadReference'),/参考译文.*他们用铜碗收集雨水。.*本题解析/);
  await press('#spReadCheck');
  assert(await page.locator('#spReadReference').isHidden());
  if (long) {
    await size(720,560);
    await press('#spReadToggle');
    await move('ArrowDown',3);
    await test('context-compact',[current]);
    await press(current);
    await focus('#spReadToggle');
    await test('study-compact',['#spReadDraft']);
  } else {
    await press('#spReadNext');
    await focus(current);
  }
  await page.keyboard.press('Escape');
  await page.locator('#spReadDialog').waitFor({state:'detached'});
  await focus('#spReadDeep');
  await press('#spReadDeep');
  assert.equal(await page.inputValue('#spReadDraft'),'');
  assert.equal(await page.textContent('[data-line="3"] .dr-state'),'待看');
  await press('#spReadClose');
  await focus('#spReadDeep');
  await size(1440,900);
  await test(long?'review-long-wide':'review-wide');
  if (long) {
    await size(768,512);
    await press('#spEvidence button:first-of-type');
    await focus('#passagePanel');
    await press('[data-reading-pane-button=questions]');
    await size(1440,900);
    await press('#nextQuestion');
    await page.waitForSelector('.sp-card h2:text("第 5 题")');
    assert.equal(await page.locator('#spEvidence blockquote').count(),0);
    assert.match(await page.textContent('.sp-answers'),/我的答案B · New equipment/);
    await press('#spReview [data-mode=blank]');
    await visible('#spReview [data-mode=blank][aria-pressed=true]');
    assert.equal(await page.textContent('.dr-verdict'),'未作答');
    await test('blank',['#spReadDeep']);
    await size(720,560);
    await test('receipt-compact',['#spGrade','#spReadDeep']);
    await size(480,320);
    await test('receipt-zoom',['#spGrade','#spBottom','#spReview']);
    await size(2560,1080);
    await test('receipt-wide',['#spGrade','#spBottom','#spReadDeep']);
  } else {
    await press('[data-practice-back]');
    const link = '#deskReviews a[data-task-id="8"]';
    await visible(link);
    await press(link);
    await visible('#spReview > nav');
    assert.deepEqual(expected,['31']);
    assert.equal(await page.locator('#submitBtn').isVisible(),false);
    await test('reopened',['#spReadDeep','#spGrade']);
    await press('#spReview [data-mode=wrong]');
    await visible('#spEvidence blockquote');
    assert.equal((await page.innerText('#nextQuestion')).trim(),'返回学习桌');
    await press('#nextQuestion');
    await visible(link);
    await page.waitForSelector(link + ':focus');
    assert.equal(sent.length,1);
  }
  assert.deepEqual(errors,[]);
  await page.close();
}
(async () => {
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM});
  try { await exercise(browser); await exercise(browser,true); }
  finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
