// The isolated runner supplies qr_e2e's original context/login helpers and loopback boot.
async function exercise() {
  const ctx = await context();
  const path = new URL(boot.stale, boot.origin).pathname;
  const answer = page => page.locator('input.answer-unit[data-kind=text]').first();
  const result = page => page.locator('#resultBox');
  async function open(url) {
    const page = await ctx.newPage();
    const read = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submission'));
    await page.goto(url);
    const response = await read;
    assert.equal(response.status(), 200);
    assert.ok(new URL(response.url()).searchParams.has('round_id'));
    await answer(page).waitFor();
    await page.waitForFunction(() => !document.querySelector('#taskCheckBanner').classList.contains('visible'));
    return page;
  }
  async function submit(page, expected) {
    const sent = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submit'));
    // Do not refocus the stale tab: the server must check even before a focus guard runs.
    await page.evaluate(() => document.getElementById('submitBtn').click());
    const response = await sent;
    assert.equal(response.status(), expected);
    const data = await response.json();
    if (expected === 200) {
      assert.ok(data.synced);
      await result(page).getByText(/已同步后台记录/).first().waitFor();
    } else {
      await result(page).getByText(/重新打开/).first().waitFor();
      await sleep(650);
      assert.ok(!(await answer(page).isEditable()));
      assert.ok(await page.locator('#submitBtn').isDisabled());
      assert.ok(await page.locator('#redoBtn').isHidden());
      assert.doesNotMatch(await result(page).innerText(), /可再次提交|已保留/);
      assert.match(await page.locator('[data-practice-save-status]').first().innerText(), /只读/);
    }
    return data;
  }
  await login(ctx, 'w4_a');
  const stale = await ctx.newPage();
  await stale.goto(boot.stale);
  const link = await stale.locator('[data-current-task]').getAttribute('href');
  assert.ok(link);
  await stale.close();
  const first = await open(link);
  const second = await open(link);
  await answer(first).fill('winner');
  const receipt = await submit(first, 200);
  await answer(second).fill('not sent');
  const conflict = await submit(second, 409);
  assert.equal(conflict.error, 'round_conflict');
  assert.equal(await answer(second).inputValue(), 'not sent');
  const record = async id => (await ctx.request.get('/api/practice/history/attempt/' + id)).json();
  const stored = (await record(receipt.attempt_id)).submission;
  assert.equal(stored.attempt_count, 1);
  assert.ok(Object.values(stored.answers).includes('winner'));
  ok('second tab read-only, first attempt intact');
  await first.close();
  await second.close();

  const free = await open(path);
  assert.equal(await answer(free).inputValue(), '');
  await answer(free).fill('repeat');
  let posts = 0;
  free.on('request', r => { if (r.url().endsWith('/submit')) posts++; });
  const initial = await submit(free, 200);
  await free.locator('#submitBtn').click();
  await sleep(650);
  assert.equal(posts, 1);
  await free.locator('#redoBtn').click();
  await answer(free).fill('repeat');
  const redo = await submit(free, 200);
  assert.equal(posts, 2);
  assert.notEqual(initial.attempt_id, redo.attempt_id);
  assert.equal((await record(redo.attempt_id)).submission.attempt_count, 2);
  assert.equal((await record(initial.attempt_id)).submission.attempt_count, 1);
  ok('review sends no POST, identical explicit redo is a separate attempt');

  await free.locator('#redoBtn').click();
  await answer(free).fill('old tab');
  await ctx.clearCookies();
  await login(ctx, 'w4_b');
  const refused = await submit(free, 409);
  assert.equal(refused.error, 'draft_changed');
  assert.ok(!('next_draft_scope' in refused));
  assert.equal((await ctx.request.get('/api' + path + '/submission').then(r => r.json())).submission, null);
  assert.equal((await ctx.request.get('/api/practice/history/attempt/' + redo.attempt_id)).status(), 404);
  assert.ok(await free.evaluate(() => Object.keys(localStorage).some(key =>
    key.startsWith('listening_jijing_draft_v2_') && localStorage.getItem(key).includes('old tab'))));
  ok('switched session refused without a new key or write');
  await ctx.close();

  // A shared page has no draft, but must still be bound to its opening account.
  const shared = await context();
  await login(shared, 'w4_teacher');
  const teacher = await shared.newPage();
  const load = teacher.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submission'));
  await teacher.goto(path);
  const read = await load;
  assert.equal(read.status(), 200);
  const params = new URL(read.url()).searchParams;
  assert.ok(params.has('shared_context') && !params.has('round_id'));
  assert.equal((await read.json()).submission, null);
  await answer(teacher).fill('shared answer');
  async function grade() {
    const response = teacher.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submit'));
    await teacher.evaluate(() => document.getElementById('submitBtn').click());
    return response;
  }
  const local = await grade();
  assert.equal(local.status(), 200);
  assert.equal((await local.json()).synced, false);
  await result(teacher).getByText(/本地判分/).first().waitFor();
  await shared.clearCookies();
  await login(shared, 'w4_b');
  assert.equal((await shared.request.get(read.url())).status(), 409);
  const switched = await grade();
  assert.equal(switched.status(), 409);
  assert.ok(!('next_draft_scope' in await switched.json()));
  await result(teacher).getByText(/重新打开/).first().waitFor();
  assert.ok(!(await answer(teacher).isEditable()));
  assert.equal((await shared.request.get('/api' + path + '/submission').then(r => r.json())).submission, null);
  assert.ok(await teacher.evaluate(() => !Object.keys(localStorage).some(key =>
    key.startsWith('listening_jijing_draft_v2_'))));
  ok('shared teacher page graded locally and denied both read and write after switch');
  await shared.close();
}

(async () => {
  boot = await next();
  browser = process.env.W43_BROWSER === 'webkit'
    ? await require('playwright').webkit.launch()
    : await chromium.launch({channel: 'chrome', args: [
      '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'
    ]});
  try { await exercise(); }
  finally { await browser.close(); }
  console.log(JSON.stringify({result}));
  input.close();
})().catch(error => {
  // Never print browser URLs or task tokens.
  console.error(error.name, (error.stack || '').split('\n').filter(line =>
    /at .*compat\.cjs:\d+/.test(line)).map(line => line.match(/compat\.cjs:\d+/)[0]));
  process.exit(1);
});
