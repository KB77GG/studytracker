'use strict';
// From the repo root, use GALLERY_PYTHON and GALLERY_CHROMIUM as in desktop_listening_gallery.
// Render the real player with synthetic exercises. All requests stay inside Playwright.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const cloze = require('../../static/js/listening-cloze');
const html = execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', ['-IB', '-c', [
  'from jinja2 import Environment, FileSystemLoader',
  'template = Environment(loader=FileSystemLoader("templates"), autoescape=True).get_template("listening/player.html")',
  'def link(endpoint, filename="", **kw): return "/static/" + filename if filename else "/" + endpoint',
  'print(template.render(url_for=link, exercise_id="sample", progress_owner="synthetic"))'
].join('\n')], {encoding:'utf8'});
const origin = 'https://127.0.0.1';
const sentence = 'The train leaves on Friday at seven from platform eleven.';
const exercise = {title:'精听练习', audio:'sample.mp3', parts:[{name:'Part 1', segments:[
  {text:sentence, start:0, end:3, assigned_training_level:'standard'},
  {text:'Bring your ticket.', start:3, end:6, assigned_training_level:'standard'}
]}]};

async function run(browser, mode) {
  const task = mode !== 'free';
  const challenge = mode.startsWith('challenge');
  const failed = mode.endsWith('failed');
  const level = challenge ? 'challenge' : mode === 'basic' ? 'basic' : 'standard';
  const sample = structuredClone(exercise);
  sample.parts[0].segments[0].assigned_training_level = level;
  const page = await browser.newPage({viewport:{width:1152, height:850}, serviceWorkers:'block', reducedMotion:'reduce'});
  page.setDefaultTimeout(4500);
  const errors = [], posts = [], progress = {};
  page.on('pageerror', err => errors.push(err.message));
  page.on('dialog', d => { errors.push(d.message()); return d.dismiss(); });
  await page.addInitScript(() => { HTMLMediaElement.prototype.play = async () => {}; });
  await page.route('**/*', route => {
    const req = route.request();
    const {origin:site, pathname} = new URL(req.url());
    assert.equal(site, origin);
    if (pathname === '/listening/sample') return route.fulfill({contentType:'text/html',body:html});
    if (pathname === '/static/listening/sample.mp3') return route.fulfill({status:204});
    if (pathname.startsWith('/static/')) return route.fulfill({path:'.' + pathname});
    if (pathname === '/api/practice/identity') return route.fulfill({json:{ok:true,owner_key:'synthetic'}});
    if (pathname === '/api/listening/sample') return route.fulfill({json:exercise});
    if (pathname === '/api/student/listening/task/7') {
      return route.fulfill({json:{ok:true, exercise:sample, progress,
        task:{listening_training_policy:{locked:true,initial_mode:'dictation'}}}});
    }
    if (pathname === '/api/student/listening/task/7/segment/0' && req.method() === 'POST') {
      const row = req.postDataJSON();
      posts.push(row);
      if (failed) return route.fulfill({status:503, json:{ok:false}});
      const grade = cloze.gradeAnswers(row.segment_text, row.hidden_word_indices, row.answers);
      // Some older results have a judgment but store the submission only in answers_json.
      if (mode === 'basic') delete grade.results[0].rawAnswer;
      const segment = {...row, answers_json:row.answers, is_completed:true,
        results:grade.results, accuracy:grade.accuracy};
      progress[0] = segment;
      return route.fulfill({json:{ok:true, segment}});
    }
    errors.push(pathname);
    return route.abort();
  });
  try {
    await page.goto(origin + '/listening/sample' + (task ? '?task_id=7' : ''));
    const dictate = () => page.click('[data-mode="dictation"]');
    const submit = () => page.click('#btnSubmitDictation');
    const firstSubmit = async () => {
      await submit();
      if (failed) await page.getByText('保存失败，点击重试', {exact:true}).first().waitFor({state:'attached'});
      else await page.locator('#scoreCaption').filter({hasText:'已保存'}).waitFor();
    };
    const field = page.locator('#dictationArea input[data-blank-index]');
    const raw = page.locator('.word-submitted');
    const label = page.locator('.word-result-label');
    if (!task) await dictate();
    else assert(await page.isDisabled('#btnShowText'));
    await page.click('.dictation-start-btn');
    assert.equal(await label.count(), 0);
    if (challenge) {
      const draft = 'The  tram leaves on Friday at seven\nfrom platform eleven please';
      const box = page.locator('.challenge-input');
      await box.fill(draft);
      await firstSubmit();
      assert.equal(await box.inputValue(), draft);
      const checkSentence = async () => {
        assert.equal((await box.inputValue()).split(/\s+/).join(' '), draft.split(/\s+/).join(' '));
        const wrong = await page.locator('.challenge-result.incorrect').allTextContents();
        assert.deepEqual(wrong, ['tram → 正解 train', 'please · 多写']);
      };
      await checkSentence();
      await page.locator('.sentence-item').nth(1).click();
      await page.locator('.sentence-item').first().click();
      await checkSentence();
      if (!failed) {
        await page.reload();
        await page.locator('.sentence-item').first().click();
        await checkSentence();
        await page.click('#btnRetry');
        await box.fill('The train');
        await submit();
        assert.equal(await box.inputValue(), 'The train');
        assert.equal(await page.locator('.challenge-result.incorrect').first().innerText(), '未填 → 正解 leaves');
      }
      assert.equal(posts.length,1);
      assert.deepEqual(posts[0].answers, draft.split(/\s+/));
      assert.deepEqual(errors,[]);
      console.log('PASS',mode);
      return;
    }
    assert(await field.count() >= (level === 'basic' ? 1 : 2));
    const targets = await field.evaluateAll(nodes => nodes.map(n => n.dataset.displayAnswer));
    const answers = targets.map((word,i) => i === 0 ? 'Fryday' : i === 1 ? '' : word.toUpperCase());
    for (const [i,value] of answers.entries()) await field.nth(i).fill(value);
    await firstSubmit();
    const checkWords = async () => {
      assert.deepEqual(await field.evaluateAll(nodes => nodes.map(n => n.value)), answers);
      assert.deepEqual(await raw.allTextContents(), answers.map(a => a || '未填'));
      assert.deepEqual(await label.allTextContents(), targets.map((t,i) => i < 2 ? '正解 ' + t : '正确'));
      assert(await raw.first().isVisible() && await label.first().isVisible());
    };
    await checkWords();
    const firstScore = await page.innerText('#scoreValue');
    if (task) assert.deepEqual(posts[0].answers,answers);
    if (!failed) await page.click('#btnShowText');
    await checkWords();
    await page.locator('.sentence-item').nth(1).click();
    assert.equal(await label.count(),0);
    await page.locator('.sentence-item').first().click();
    await checkWords();
    if (failed) {
      assert(!await page.isVisible('#btnRetry'));
    } else {
      await page.reload();
      if (!task) await dictate();
      await page.locator('.sentence-item').first().click();
      await checkWords();
      await page.click('#btnRetry');
      assert.equal(await label.count(),0);
      assert.equal(await field.first().inputValue(),'');
      const long = '<b>draft</b>' + 'z'.repeat(75);
      await field.first().fill(long);
      await submit();
      assert.equal(await raw.first().innerText(),long);
      assert.equal(await raw.locator('b').count(),0);
      await page.click('#btnShowText');
      await page.click('#btnShowTrans');
      assert.equal(await raw.first().innerText(),long);
      assert.match(await page.innerText('#scoreCaption'),/仅本地/);
      for (const width of [390,320]) {
        await page.setViewportSize({width,height:800});
        assert(await page.locator('.dictation-box, #dictationArea, #scoreBar').evaluateAll(
          nodes => nodes.every(n => n.scrollWidth <= n.clientWidth+1)));
      }
      await page.reload();
      if (!task) await dictate();
      await page.locator('.sentence-item').first().click();
      await checkWords();
      assert.equal(await page.innerText('#scoreValue'), firstScore);
    }
    assert.equal(posts.length, task ? 1 : 0);
    assert.deepEqual(errors,[]);
    console.log('PASS',mode);
  } finally { await page.close(); }
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM, chromiumSandbox:true,
    args:['--mute-audio','--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND']});
  try { for (const mode of ['free','basic','task','failed','challenge','challenge-failed']) await run(browser,mode); }
  finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
