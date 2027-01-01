'use strict';
// Local desktop render + real reading scorer. Each page has a new synthetic owner store.
const {chromium} = require('playwright');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const {allowRequest} = require('../../desktop/src/main/policy.ts');
function python(code, input) {
  return JSON.parse(execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', ['-IB', '-c', `
import json, runpy, sys
sys.path.insert(0, ".")
${code}`], {input:JSON.stringify(input)}));
}
const paper = python(`
from practice_tables import normalize_practice_tables
t = runpy.run_path('tests/test_desktop_reading_gallery.py')
sample = t['sample']()
def question(n, answer):
    return dict(id=n+80, number=n, title="", answer=answer, input_mode="text", options=[],
                analysis="Check the weather report.")
sample["passages"][0]["groups"] = [
    dict(type=8, title="Field notes", desc="Questions 1–3\\nWrite ONE WORD ONLY.",
         collect="Measurements began in $81$.\\nThe $82$ came from $83$.",
         questions=[question(1,"April"),question(2,"bowls"),question(3,"town")]),
    dict(type=13, title="Rainfall in the valley", desc="Questions 4–7\\nComplete the table.",
         table=dict(title="Rainfall in the valley", content=[
             ["", "<b>Location</b>", "<b>Equipment</b>", "<b>Hours</b>"],
             ["<b>Northern laboratory</b>", "• Beyond the $84$bridge\\n• Stationary instruments",
              "• At the entrance\\n• They measured rainfall with a $85$", "• $86$before sunrise"],
             ["<b>Southern field station</b>", "• Under trees", "• Bowls made of $87$", ""],
         ]), questions=[question(4,"old"),question(5,"gauge"),question(6,"Start"),question(7,"copper")])
]
sample=normalize_practice_tables(sample)
print(json.dumps(dict(path=t['PATH'],nonce=t['NONCE'], task=t['render'](sample),
                     receipt=t['render'](sample,31),review=t['PAYLOAD']['build_review_payload'](sample,'reading'))))
`);
const origin = 'http://127.0.0.1:52410';
const headers = {'content-security-policy': "default-src 'self'; script-src 'self' 'nonce-" + paper.nonce +
  "'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"};
async function exercise(browser, width, height) {
  const page = await browser.newPage({viewport:{width,height}, serviceWorkers:'block', reducedMotion:'reduce'});
  page.setDefaultTimeout(4000);
  const errors = [];
  let receipt;
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/*', route => {
    const req = route.request(), {pathname} = new URL(req.url());
    const type = {document:'mainFrame',fetch:'xhr'}[req.resourceType()] || req.resourceType();
    if (!allowRequest(origin, req.url(), req.method(), type)) {
      errors.push(pathname);
      return route.abort();
    }
    if (pathname.startsWith('/static/')) return route.fulfill({path:'.' + pathname});
    if (pathname === paper.path) return route.fulfill({headers, contentType:'text/html', body:receipt ? paper.receipt : paper.task});
    if (pathname === '/api/practice/identity') return route.fulfill({json:{ok:true,owner_key:'synthetic'}});
    if (pathname === paper.path + '/submission')
      return route.fulfill({json:receipt || {ok:true,received:false,submission:null}});
    if (pathname === paper.path + '/submit' && !receipt) {
      const {answers} = req.postDataJSON(), {review} = paper;
      const result = python(`
from services.ielts_practice_scoring import grade_reading_test_answers
data=json.load(sys.stdin)
data['payload']['passages'].insert(0, dict(groups=[]))
print(json.dumps(grade_reading_test_answers(**data,passage_number=2)))
`, {payload:review, answers});
      receipt = {ok:true, received:true, synced:true, attempt_id:31, review, result,
        submission:{answers,results:result.results,correct_count:result.correct,total_count:result.total}};
      return route.fulfill({json:receipt});
    }
    errors.push(pathname);
    return route.abort();
  });
  const shot = async name => {
    if (process.env.GALLERY_PICTURES)
      await page.screenshot({path:process.env.GALLERY_PICTURES + '/blanks-' + width + '-' + name + '.png'});
  };
  await page.goto(origin + paper.path);
  await page.waitForSelector('#spHint');
  await page.evaluate(() => document.fonts.ready);
  await page.fill('[data-qid="81"]','April');
  await page.fill('[data-qid="82"]','tins');
  await page.fill('[data-qid="85"]','ruler');
  const fits = async () => assert.deepEqual(await page.evaluate(() => {
    const visible = [...document.querySelectorAll('#questionPanel,.table-wrap,#spReview,.sr-scroll,#spBottom')];
    return visible.filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 1).map(n => n.id || n.className);
  }), []);
  const inspectTable = async () => {
    await fits();
    assert.equal(await page.locator('.practice-table input').count(),4);
    assert.deepEqual(await page.evaluate(() => {
      const failures = [];
      for (const field of document.querySelectorAll('.inline-answer')) {
        const number = field.querySelector('.blank-number').getBoundingClientRect();
        const input = field.querySelector('input').getBoundingClientRect();
        const center = number.top + number.height / 2;
        if (number.right > input.left || center < input.top || center > input.bottom || input.width < 76)
          failures.push(field.dataset.inlineQid);
      }
      for (const cell of document.querySelectorAll('tr:not(:first-child) > :is(th,td)')) {
        const walker = document.createTreeWalker(cell,NodeFilter.SHOW_TEXT);
        while (walker.nextNode()) {
          const node = walker.currentNode;
          for (const word of node.data.matchAll(/[a-z]+/ig)) {
            const range = document.createRange();
            range.setStart(node,word.index);
            range.setEnd(node,word.index + word[0].length);
            if (range.getClientRects().length > 1) failures.push(word[0]);
          }
        }
      }
      return failures;
    }), []);
  };
  for (let id = 84; id <= 87; id++) {
    await page.click('[data-question-nav="' + id + '"]');
    await page.waitForFunction(id => document.activeElement.dataset.qid === String(id), id);
    await page.waitForFunction(() => {
      const rect = document.activeElement.getBoundingClientRect();
      const panel = document.querySelector('#questionPanel').getBoundingClientRect();
      return rect.top >= panel.top && rect.bottom <= panel.bottom;
    });
    if (id === 86) {
      await inspectTable();
      await shot('table');
    }
  }
  if (width === 1280) {
    await page.click('#spSize');
    await page.click('#spSize');
    await inspectTable();
    await page.click('#spSize');
    await page.click('#spSize');
  }
  const check = async (number, stem, mine, key) => {
    await page.waitForSelector('.sp-card h2:text("第 ' + number + ' 题")');
    const prompt = await page.innerText('.sp-card .sp-prompt');
    assert.match(prompt,stem);
    assert.doesNotMatch(prompt,/\$\d+\$/);
    assert.equal(await page.textContent('.sp-prompt .dr-blank'), number + ' ____');
    assert.deepEqual(await page.locator('.sp-card .sp-answers strong').allTextContents(),[mine,key]);
    assert(await page.locator('.sp-card .sp-answers').evaluate(row => {
      const [a,b] = [...row.children].map(el => el.getBoundingClientRect());
      return row.clientWidth < 290 ? a.bottom <= b.top : a.top === b.top && a.right < b.left;
    }));
    await fits();
  };
  const q5 = [5,/Rainfall in the valley.*Equipment.*Northern laboratory[\s\S]*They measured rainfall with a/,'ruler','gauge'];
  await page.click('#submitBtn');
  await page.click('#spConfirm');
  await page.click('#spReview [data-mode=wrong]');
  assert.equal(receipt.result.correct,1);
  assert.deepEqual(receipt.result.blank_numbers,[3,4,6,7]);
  await check(2,/The 2 ____ came from ____/,'tins','bowls');
  await shot('notes');
  await page.click('[data-question-nav="85"]');
  await check(...q5);
  await shot('review');
  await page.click('#spReadDeep');
  assert.match(await page.innerText('#spReadPrompt'),q5[1]);
  assert.match(await page.textContent('#spReadDialog .dr-original'),/ruler/);
  assert.doesNotMatch(await page.innerText('#spReadDialog'),/gauge/);
  await page.fill('#spReadDraft','a separate note');
  await page.click('#spReadCheck');
  assert.deepEqual(await page.locator('.dr-comparison strong').allTextContents(),['ruler','gauge']);
  await fits();
  await shot('study');
  await page.click('#spReadClose');
  await check(...q5);
  await page.click('#spReview [data-mode=blank]');
  await page.click('[data-question-nav="87"]');
  await check(7,/Equipment.*Southern field station[\s\S]*Bowls made of/,'未作答','copper');
  await page.click('#spReadDeep');
  await page.click('#spReadCheck');
  assert.deepEqual(await page.locator('.dr-comparison strong').allTextContents(),['未作答','copper']);
  await page.click('#spReadClose');
  await page.click('#spReview [data-mode=all]');
  for (const [number,stem,mine,key] of [
    [1,/Measurements began in/,'April','April'],[3,/came from 3 ____/,'未作答','town'],
    [4,/Location.*Northern laboratory[\s\S]*bridge/,'未作答','old'],
    [6,/Hours.*Northern laboratory[\s\S]*before sunrise/,'未作答','Start']
  ]) {
    await page.click('[data-question-nav="' + (number + 80) + '"]');
    await check(number,stem,mine,key);
  }
  await page.reload();
  await page.click('#spReview [data-mode=wrong]');
  await page.click('[data-question-nav="85"]');
  await check(...q5);
  if (width === 390) {
    await page.setViewportSize({width:320,height});
    await check(...q5);
  }
  assert.deepEqual(errors, []);
  await page.close();
  console.log('reading blanks',width,height,'ok');
}
(async () => {
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM});
  try {
    for (const [width,height] of [[1280,840],[960,640],[768,600],[390,650]])
      await exercise(browser,width,height);
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
