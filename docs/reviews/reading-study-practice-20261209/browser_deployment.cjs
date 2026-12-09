// Public deployment check in fresh anonymous contexts. No account, task or dictionary calls.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || '/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const base = 'https://studytracker.xin';
const report = { base, identity: 'anonymous fresh browser contexts', runs: [], databaseWrites: 0 };

(async () => {
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport: { width, height: 1000 }, deviceScaleFactor: 1 });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const response = await page.goto(`${base}/reading/study/ielts16_test2_reading`);
      assert.equal(response.status(), 200);
      await page.locator('#toolButtons').waitFor();
      assert.equal(await page.locator('#identityBanner').isVisible(), true);
      assert.equal(await page.locator('[data-structure-index]').count(), 0);
      await page.locator('[data-tool="subject"]').click();
      const token = page.locator('#tokenEditor button[data-i="0"]');
      await token.click();
      await token.click();
      assert.equal(await page.locator('[data-remove-mark]').count(), 1);
      const received = page.waitForResponse(r => r.url().endsWith('/api/reading-study/attempts') && r.request().method() === 'POST');
      await page.locator('[data-action="submit"]').click();
      const submitted = await received;
      assert.equal(submitted.status(), 200);
      const payload = await submitted.json();
      assert.equal(payload.saved, false);
      assert.equal(payload.attempt, null);
      await page.locator('.rs-comparison').waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
      const filename = `production-${width}.png`;
      await page.screenshot({ path: path.join(__dirname, filename), fullPage: true });
      const teacher = await context.request.get(`${base}/reading/study/review`, { maxRedirects: 0 });
      assert.equal(teacher.status(), 302);
      assert.match(teacher.headers().location, /^\/login(?:\?|$)/);
      report.runs.push({ width, assertions: 11, status: 'passed', saved: false, score: payload.result.summary.score, teacherStatus: 302, pageErrors: [], overflow: false, screenshot: filename });
      await context.close();
    }
    report.status = 'passed';
    report.verifiedAt = new Date().toISOString();
    fs.writeFileSync(path.join(__dirname, 'browser-deployment-results.json'), JSON.stringify(report, null, 2) + '\n');
    console.log(JSON.stringify(report, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
