// W6 D1-0 C1: drive the real teacher task page in a browser and read what the attempt
// history modal renders. Driven by tests/test_practice_c1_teacher_web_render_app.py, which
// serves the app on 127.0.0.1 with synthetic data; every other host is unresolvable here.
//
// stdin: {"base", "path", "cookie": {"name", "value"}, "tasks": [task ids], "shots": dir|null}
// stdout: one line "C1_RENDER <json>".
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

function extract() {
  const modal = document.getElementById('attemptHistoryModal');
  const content = document.getElementById('attemptHistoryContent');
  const text = (root, selector) => {
    const node = root.querySelector(selector);
    return node ? node.textContent : null;
  };
  return {
    modalVisible: Boolean(modal) && !modal.classList.contains('hidden'),
    subtitle: text(document, '#attemptHistorySubtitle'),
    state: text(content, '.attempt-history-state'),
    entries: [...content.querySelectorAll('.attempt-history-entry')].map(entry => ({
      title: text(entry, '.attempt-history-entry__title'),
      score: text(entry, '.attempt-history-entry__score'),
      wrong: text(entry, '.attempt-history-entry__wrong'),
      wrongHighlighted: Boolean(entry.querySelector('.attempt-history-entry__wrong.has-wrong')),
      blanks: text(entry, '.attempt-blanks'),
      none: text(entry, '.attempt-history-all-correct'),
      cards: [...entry.querySelectorAll('.attempt-wrong')].map(card => ({
        question: text(card, '.attempt-wrong__question'),
        points: text(card, '.attempt-wrong__head span:nth-child(2)'),
        student: text(card, '.attempt-wrong__answer-value.is-student'),
        correct: text(card, '.attempt-wrong__answer-value.is-correct'),
        visible: card.getBoundingClientRect().height > 0,
      })),
    })),
  };
}

(async () => {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  const browser = await chromium.launch({
    channel: process.env.PRACTICE_BROWSER_CHANNEL || undefined,
    // No proxy (an environment proxy would resolve hosts itself) and no name resolution
    // except loopback; every other request is also aborted in the page below.
    args: ['--no-proxy-server', '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'],
  });
  const problems = [];
  const external = new Set();
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    await context.addCookies([{ name: input.cookie.name, value: input.cookie.value, url: input.base }]);
    await context.route('**/*', route => {
      const url = route.request().url();
      if (url.startsWith(input.base) || url.startsWith('data:') || url.startsWith('blob:')) return route.continue();
      external.add(new URL(url).host);
      return route.abort('blockedbyclient');
    });
    const page = await context.newPage();
    page.on('pageerror', error => problems.push(`pageerror: ${error.message}`));
    page.on('response', response => {
      if (response.url().startsWith(input.base) && response.status() >= 400) {
        problems.push(`http ${response.status()} ${new URL(response.url()).pathname}`);
      }
    });
    const landing = await page.goto(input.base + input.path, { waitUntil: 'domcontentloaded' });
    const out = { status: landing.status(), url: new URL(page.url()).pathname, tasks: {} };
    for (const id of input.tasks) {
      const button = page.locator(`.btn-attempt-history[data-task-id="${id}"]`);
      if ((await button.count()) !== 1) {
        out.tasks[id] = { missingButton: true };
        continue;
      }
      // The row's own action buttons are hidden in this layout: a teacher selects the row,
      // opens 更多操作 in the inspector panel, and clicks 查看学习轨迹 there, which forwards
      // the click to the row's button.
      await page.locator(`tr[data-id="${id}"] td.task-detail`).click({ timeout: 10000 });
      const more = page.locator('details.task-inspector__more');
      if (!(await more.evaluate(node => node.open))) {
        await more.locator('summary').click({ timeout: 10000 });
      }
      const forward = page.locator('#taskInspectorMoreActions [data-forward-class~="btn-attempt-history"]');
      if ((await forward.count()) !== 1 || !(await forward.isVisible())) {
        out.tasks[id] = { hiddenButton: { forwardButtons: await forward.count() } };
        continue;
      }
      const selected = await page.locator('.task-subtable tbody tr.is-selected').getAttribute('data-id');
      if (String(selected) !== String(id)) {
        out.tasks[id] = { wrongRowSelected: selected };
        continue;
      }
      await forward.click({ timeout: 10000 });
      await page.waitForFunction(
        () => !(document.getElementById('attemptHistorySubtitle')?.textContent || '').includes('正在读取'),
        null,
        { timeout: 15000 },
      );
      out.tasks[id] = await page.evaluate(extract);
      out.tasks[id].evidence = await page.locator('#taskInspectorEvidence').innerText();
      if (input.shots) {
        await page.locator('#attemptHistoryModal .card').screenshot({ path: path.join(input.shots, `task-${id}.png`) });
      }
      await page.locator('#attemptHistoryClose').click();
    }
    out.problems = problems;
    out.externalHosts = [...external].sort();
    process.stdout.write(`C1_RENDER ${JSON.stringify(out)}\n`);
  } finally {
    await browser.close();
  }
})().catch(error => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
