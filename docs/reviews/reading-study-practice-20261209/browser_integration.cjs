// Real local HTTP integration. No route interception, fake scores or attempt/review APIs.
// Accounts and normalized passage are synthetic; ONLY the external dictionary is stubbed.
let assertionCount = 0;
const assert = new Proxy(require('node:assert/strict'), {
  get(target, key) {
    const method = Reflect.get(target, key);
    return typeof method === 'function' ? (...args) => {
      assertionCount += 1;
      return method(...args);
    } : method;
  }
});
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || '/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');

const base = process.env.READING_STUDY_INTEGRATION_URL || 'http://127.0.0.1:5018';
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/, 'integration must stay on loopback');
const output = path.join(__dirname, 'integration-screenshots');
const resultsFile = path.join(__dirname, 'browser-integration-results.json');
fs.mkdirSync(output, { recursive: true });
const pid = 'integration_reading_p1';
const perfect = [
  { label: 'subject', start: 0, end: 5 },
  { label: 'clause', start: 3, end: 5 },
  { label: 'predicate', start: 6, end: 6 },
  { label: 'object', start: 7, end: 8 },
  { label: 'modifier', start: 9, end: 9 }
];
const report = {
  scope: 'Actual reading_study + reading_study_practice blueprints, scoring, SQLite migration, persistence and role checks',
  fixtures: 'Synthetic accounts, normalized three-sentence passage; fixed local dictionary only (external provider unverified)',
  historicalPreview: 'browser-preview-results.json and screenshots/ remain historical synthetic-contract evidence',
  runs: []
};

async function json(response) {
  assert.equal(response.ok(), true, `${response.status()} ${response.url()}`);
  return response.json();
}

(async () => {
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport: { width, height: 1000 }, deviceScaleFactor: 1 });
      const page = await context.newPage();
      const errors = [];
      const run = { width, checks: [], screenshots: [], status: 'running' };
      const initialAssertions = assertionCount;
      report.runs.push(run);
      page.on('pageerror', (error) => errors.push(error.message));
      page.on('dialog', (dialog) => dialog.accept());
      await json(await context.request.post(`${base}/__integration__/reset`));
      const metadata = await json(await context.request.get(`${base}/__integration__/meta`));
      report.migration = metadata.migration;
      assert.equal(metadata.migration.quick_check, 'ok');
      assert.equal(metadata.migration.attempt_index_count, 5);
      run.checks.push('standard-library migration dry-run/apply/repeat, file SQLite quick_check=ok');
      await page.goto(`${base}/__integration__/identity/student`);
      await page.locator('#toolButtons').waitFor();

      const shot = async (name) => {
        await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true,
          `no page overflow at ${width}: ${name}`);
        const filename = `${width}-${name}.png`;
        await page.screenshot({ path: path.join(output, filename), fullPage: true });
        run.screenshots.push(filename);
      };
      const mark = async (label, start, end) => {
        await page.locator(`[data-tool="${label}"]`).click();
        await page.locator(`#tokenEditor button[data-i="${start}"]`).click();
        await page.locator(`#tokenEditor button[data-i="${end}"]`).click();
      };
      const submit = async (action = 'submit') => {
        const received = page.waitForResponse((response) => response.url().endsWith('/api/reading-study/attempts')
          && response.request().method() === 'POST');
        await page.locator(`[data-action="${action}"]`).click();
        const response = await received;
        assert.equal(response.ok(), true);
        const result = await response.json();
        await page.locator('[data-action="redo"]').waitFor();
        return result;
      };
      const attempts = async () => (await json(await context.request.get(`${base}/api/reading-study/attempts?passage_id=${pid}`))).attempts;
      const getAttempt = async (id) => (await attempts()).find((attempt) => attempt.sentence_id === id);

      assert.equal(await page.locator('[data-structure-index]').count(), 0);
      assert.match(await page.locator('.rs-translation').textContent(), /研究/);
      assert.equal(await page.locator('#identityBanner').isVisible(), false);
      await shot('unanswered');
      run.checks.push('identified student sees translation immediately; explanations hidden before answer');
      for (const item of perfect.slice(0, 3)) await mark(item.label, item.start, item.end);
      assert.equal(await page.locator('#tokenEditor [data-i="3"]').getAttribute('data-layers'), '2');
      await shot('nested-draft');
      await page.reload();
      await page.locator('#toolButtons').waitFor();
      assert.equal(await page.locator('[data-remove-mark]').count(), 3);
      run.checks.push('three nested annotations, predicate key, local draft restored after refresh');

      await page.locator('[data-tool="lookup"]').click();
      await page.locator('#tokenEditor button[data-i="2"]').click();
      await page.locator('#saveLookup').waitFor();
      await shot('lookup');
      await page.locator('#saveLookup').click();
      await page.waitForFunction(() => document.querySelector('#saveLookup')?.textContent.includes('已加入'));
      let saved = await json(await context.request.get(`${base}/api/reading-study/expressions?passage_id=${pid}`));
      assert.equal(saved.items.length, 1);
      assert.equal(saved.items[0].text, 'researcher');
      await page.locator('[data-close-word]').click();
      await page.locator('#tokenEditor button[data-i="9"]').click();
      await page.waitForFunction(() => document.querySelector('#wordPopover')?.textContent.includes('查询太频繁'));
      await page.keyboard.press('Escape');
      run.checks.push('dictionary fixture renders/saves through real expressions API; 429 message handled');

      for (const item of perfect.slice(3)) await mark(item.label, item.start, item.end);
      const first = await submit();
      assert.equal(first.saved, true);
      assert.equal(first.result.summary.score, 100);
      assert.equal(first.attempt.attempt_count, 1);
      assert.equal(first.attempt.skipped_before_submit, false);
      assert.equal(await page.locator('[data-structure-index]').count(), 5);
      await shot('submitted');
      await page.reload();
      await page.locator('.rs-comparison').waitFor();
      assert.equal(await page.locator('#toolButtons').count(), 0);
      assert.equal((await getAttempt('A-01')).first_result.summary.score, 100);
      run.checks.push('actual reference scoring=100, saved:true, explanations unlocked, SQLite progress refresh');

      await page.locator('[data-action="redo"]').click();
      while (await page.locator('[data-remove-mark]').count()) await page.locator('[data-remove-mark]').first().click();
      await mark('subject', 2, 2);
      const redo = await submit();
      assert.equal(redo.result.summary.score, 10);
      assert.equal(redo.result.summary.partial, 1);
      assert.equal(redo.attempt.first_score, 100);
      assert.equal(redo.attempt.attempt_count, 2);
      assert.equal(redo.attempt.skipped_before_submit, false);
      assert.match(await page.locator('#analysisBody').textContent(), /范围不完整/);
      await page.reload();
      await page.locator('.rs-comparison').waitFor();
      const restored = await getAttempt('A-01');
      assert.equal(restored.score, 10);
      assert.deepEqual(restored.first_result, first.result);
      assert.equal(restored.attempt_count, 2);
      await page.locator('#summaryButton').click();
      assert.match(await page.locator('.summary-score').textContent(), /100\.0/);
      assert.equal(await page.locator('.summary-group strong').allTextContents().then((values) => values.every((value) => value === '100%')), true);
      assert.doesNotMatch(await page.locator('#analysisBody').textContent(), /首次明细未返回/);
      run.checks.push('core-only subject produces actual partial score10; redo/reload retain first100 and first group rates');

      await page.locator('[data-sentence-index="1"]').click();
      const skipped = await submit('skip');
      assert.equal(skipped.saved, true);
      assert.equal(skipped.attempt.status, 'skipped');
      assert.equal(skipped.attempt.attempt_count, 0);
      assert.equal(skipped.attempt.skipped_before_submit, true);
      assert.match(await page.locator('#analysisBody').textContent(), /本句跳过了标注/);
      await shot('skipped');
      await page.locator('#summaryButton').click();
      assert.match(await page.locator('#analysisBody').textContent(), /跳过 1 句/);
      assert.match(await page.locator('#analysisBody').textContent(), /先看答案后提交 0 句/);
      assert.match(await page.locator('#analysisBody').textContent(), /researcher/);
      await shot('summary');
      await page.locator('[data-saved-index="0"]').click();
      await page.waitForFunction(() => !document.querySelector('[data-saved-index]'));
      saved = await json(await context.request.get(`${base}/api/reading-study/expressions?passage_id=${pid}`));
      assert.equal(saved.items.length, 0);
      run.checks.push('actual skip persisted, summary weakest/first/low-sentence/saved content, deletion read back');

      await page.locator('[data-sentence-index="1"]').click();
      await page.locator('[data-action="redo"]').click();
      for (const item of [ ['subject', 0, 1], ['predicate', 2, 2], ['object', 3, 4] ]) await mark(...item);
      const afterSkip = await submit();
      assert.equal(afterSkip.result.summary.score, 100);
      assert.equal(afterSkip.attempt.skipped_before_submit, true);
      assert.equal(afterSkip.attempt.attempt_count, 1);
      await page.locator('[data-sentence-index="2"]').click();
      await mark('subject', 0, 1);
      const unverifiable = await submit();
      assert.equal(unverifiable.result.summary.score, null);
      assert.equal(unverifiable.result.summary.trunk_verifiable, false);
      assert.equal(unverifiable.result.marks[0].status, 'unverified');
      assert.match(await page.locator('#analysisBody').textContent(), /没有可自动核对/);
      assert.match(await page.locator('#analysisBody').textContent(), /主干.*自查/);
      run.checks.push('skip then submit keeps preview flag; real null score/unverified trunk shown without fabricated zero');

      await page.locator('[data-study-mode="read"]').click();
      await page.locator('[data-sentence-index="0"]').click();
      assert.equal(await page.locator('#analysisBody > .module').count(), 5);
      await page.locator('[data-structure-index="0"]').click();
      assert.equal(await page.locator('#gOverlay').isVisible(), true);
      await page.keyboard.press('Escape');
      await page.locator('[data-expression-index="0"]').click();
      await page.waitForFunction(() => document.querySelector('[data-expression-index]')?.textContent.includes('已加入'));
      const viewedAfterSubmit = await getAttempt('A-01');
      assert.equal(viewedAfterSubmit.skipped_before_submit, false);
      assert.equal(viewedAfterSubmit.attempt_count, 2);
      run.checks.push('direct mode retains five modules/glossary/real saves; viewing after submission does not alter first independence');
      await page.locator('[data-study-mode="practice"]').click();

      // Create the unbound student's attempt via the real API, then test real role filters.
      const other = await browser.newContext();
      await other.request.get(`${base}/__integration__/identity/other`);
      const otherAttempt = await json(await other.request.post(`${base}/api/reading-study/attempts`, {
        data: { passage_id: pid, sentence_id: 'A-01', action: 'submit', marks: perfect }
      }));
      assert.equal(otherAttempt.saved, true);
      await other.close();
      await page.goto(`${base}/__integration__/identity/teacher`);
      await page.locator('[data-review-student]').waitFor();
      assert.equal(await page.locator('[data-review-student]').count(), 1);
      assert.equal((await context.request.get(`${base}/api/reading-study/review/students/${metadata.student_ids.other}`)).status(), 403);
      assert.equal((await context.request.get(`${base}/api/reading-study/review/students/${metadata.student_ids.other}/passages/${pid}`)).status(), 403);
      await page.locator('[data-review-passage]').first().click();
      await page.locator('.review-sentence > summary').first().click();
      assert.match(await page.locator('.review-sentence').first().locator('.rs-comparison-head').textContent(), /100/);
      await page.locator('.review-sentence').first().locator('[data-result-version="latest"]').click();
      assert.match(await page.locator('.review-sentence').first().locator('.rs-comparison-head').textContent(), /得分 10\b/);
      await page.locator('.review-sentence').first().locator('[data-result-version="first"]').click();
      assert.match(await page.locator('.review-sentence').nth(1).textContent(), /先看答案/);
      await shot('teacher');
      run.checks.push('real teacher sees only bound student; unbound detail/summary403; first100/latest10 toggle and preview badge');

      for (const [role, expected] of [['assistant', 1], ['outsider', 0], ['admin', 2]]) {
        await context.request.get(`${base}/__integration__/identity/${role}`);
        const list = await json(await context.request.get(`${base}/api/reading-study/review/students`));
        assert.equal(list.students.length, expected, `${role} allowed student count`);
      }
      await context.request.get(`${base}/__integration__/identity/student_account`);
      assert.equal((await context.request.get(`${base}/api/reading-study/review/students`)).status(), 403);
      assert.equal((await getAttempt('A-01')).first_score, 100);
      run.checks.push('assistant binding, outsider empty, admin all, student403 and logged-in student profile resolution');

      await page.goto(`${base}/__integration__/identity/anonymous`);
      await page.locator('#toolButtons').waitFor();
      assert.equal(await page.locator('#identityBanner').isVisible(), true);
      const beforeAnonymous = (await json(await context.request.get(`${base}/__integration__/meta`))).attempt_count;
      await mark('subject', 2, 2);
      const anonymous = await submit();
      assert.equal(anonymous.saved, false);
      assert.equal(anonymous.attempt, null);
      assert.equal(anonymous.result.summary.score, 10);
      assert.match(await page.locator('#analysisBody').textContent(), /未保存/);
      const afterAnonymous = (await json(await context.request.get(`${base}/__integration__/meta`))).attempt_count;
      assert.equal(afterAnonymous, beforeAnonymous);
      assert.equal((await context.request.get(`${base}/api/reading-study/review/students`)).status(), 401);
      await page.reload();
      await page.locator('#toolButtons').waitFor();
      run.checks.push('anonymous actual scoring saved:false, no SQLite write, refresh remains unanswered and review401');

      // Direct-view first must be persisted as a preview before later independent-looking marks.
      await page.goto(`${base}/__integration__/identity/other`);
      await page.locator('.rs-comparison').waitFor();
      await page.locator('[data-study-mode="read"]').click();
      await page.locator('[data-sentence-index="1"]').click();
      await page.waitForFunction(() => document.querySelector('#analysisBody')?.textContent.includes('Her notebook'));
      await page.waitForFunction(async (passageId) => {
        const data = await fetch(`/api/reading-study/attempts?passage_id=${passageId}`).then((response) => response.json());
        return data.attempts.some((attempt) => attempt.sentence_id === 'A-02' && attempt.skipped_before_submit);
      }, pid);
      await page.locator('[data-study-mode="practice"]').click();
      await page.locator('[data-action="redo"]').click();
      for (const item of [ ['subject', 0, 1], ['predicate', 2, 2], ['object', 3, 4] ]) await mark(...item);
      const afterDirect = await submit();
      assert.equal(afterDirect.attempt.skipped_before_submit, true);
      assert.equal(afterDirect.attempt.attempt_count, 1);
      assert.equal(afterDirect.result.summary.score, 100);
      run.checks.push('direct view before any submission persists preview flag, retained through practice submission');

      assert.deepEqual(errors, []);
      assert.equal(run.screenshots.length, 7);
      run.checks.push('zero browser page errors; no horizontal overflow in all seven screenshots');
      run.status = 'passed';
      run.assertions = assertionCount - initialAssertions;
      await context.close();
    }
    report.status = 'passed';
  } catch (error) {
    report.status = 'failed';
    report.failure = error.stack;
    throw error;
  } finally {
    report.assertions = assertionCount;
    fs.writeFileSync(resultsFile, JSON.stringify(report, null, 2) + '\n');
    await browser.close();
  }
  console.log(JSON.stringify(report));
})().catch((error) => { console.error(error); process.exitCode = 1; });
