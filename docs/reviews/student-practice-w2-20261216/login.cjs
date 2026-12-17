// Run with w2 login. Only a disposable loopback fixture can supply the credentials.
const { chromium, webkit } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { origin, out, password } = JSON.parse(fs.readFileSync(0, 'utf8'));
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const data = JSON.parse(fs.readFileSync('static/brand/atlas/schools.json', 'utf8'));
assert.equal(new Set(data.map((s) => s.id)).size, 43);
assert.equal(data.filter((s) => s.uk).length, 12);
for (const s of data) {
  assert.match(s.src, /^schools\/[a-z]+\.(?:ico|jpg|svg|png)$/);
  for (const ed of ['2026', '2027']) assert.match(s.qs[ed], /^=?[1-9]\d*$/);
}
const errors = [];
async function check(browser, width, height, touch) {
  const ctx = await browser.newContext({
    baseURL: origin,
    viewport: { width, height },
    isMobile: touch,
    hasTouch: touch,
    timezoneId: 'Asia/Shanghai',
    serviceWorkers: 'block',
  });
  await ctx.route('**/*', (r) => {
    if (new URL(r.request().url()).origin === origin) return r.continue();
    errors.push('unexpected remote request');
    return r.abort();
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(6000);
  p.on('pageerror', (e) => errors.push(e.message));
  p.on('response', (r) => {
    if (r.status() >= 400) errors.push([r.status(), new URL(r.url()).pathname]);
  });
  const act = (selector) => (touch ? p.locator(selector).tap() : p.locator(selector).click());
  const flight = () => p.getAttribute('#plane', 'transform');
  const school = () => p.textContent('#zh');
  const shot = (name) =>
    p.screenshot({ path: out + '/login-' + width + '-' + name + '.png', fullPage: true });
  await p.goto('/login?next=/practice');
  await p.waitForSelector('.atlas.ready');
  assert.equal(await p.locator('#pins button').count(), 6);
  assert.equal(
    await p.inputValue('#year'),
    String(Math.min(2027, Math.max(2026, new Date().getFullYear()))),
  );
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  if (!touch) {
    const badge = p.locator('[data-id=sta]');
    await badge.hover();
    assert.deepEqual(
      await badge.evaluate((el) => [
        getComputedStyle(el, '::before').animationName,
        getComputedStyle(el.querySelector('.medal'), '::after').animationName,
      ]),
      ['ring', 'gleam'],
    );
  }
  await act('[data-id=sta]');
  await p.selectOption('#year', '2026');
  assert.equal(await school(), '斯坦福大学');
  assert.equal(await p.textContent('#rank'), '世界第 3 名');
  const a = await flight();
  await p.waitForTimeout(width === 1280 ? 2260 : 450);
  assert.notEqual(await flight(), a);
  assert.ok(
    await p.locator('#plane use').evaluate((el) => el.getBBox().width > 10 && el.getBBox().width < 32),
  );
  await shot('flight');
  await act('#toggle');
  const frozen = await flight();
  await p.waitForTimeout(170);
  assert.equal(await flight(), frozen);
  await act('#replay');
  await p.waitForTimeout(110);
  assert.notEqual(await flight(), frozen);
  await act('#all');
  await act('[data-edition="2027"]');
  assert.equal(await p.locator('.rows button').count(), 43);
  await p.waitForTimeout(160);
  await shot('qs');
  if (width === 1280) {
    await p.locator('.rows img').evaluateAll((imgs) =>
      Promise.all(
        imgs.map((img) => {
          img.loading = 'eager';
          return img.decode();
        }),
      ),
    );
    assert.ok(
      await p.locator('.rows img').evaluateAll((imgs) => imgs.every((img) => img.naturalWidth > 0)),
    );
  }
  await act('[data-group=uk]');
  assert.equal(await p.locator('.rows button').count(), 12);
  await act('[data-group=us]');
  assert.equal(await p.locator('.rows button').count(), 31);
  await p.fill('#catalog input', 'Stanford');
  assert.equal(await p.locator('.rows button').count(), 1);
  await act('[data-school=sta]');
  assert.equal(await p.textContent('#rank'), '并列第 2 名');
  assert.equal(await p.inputValue('#year'), '2027');
  await act('#forward');
  assert.notEqual(await school(), '斯坦福大学');
  await act('#back');
  assert.equal(await school(), '斯坦福大学');
  await p.emulateMedia({ reducedMotion: 'reduce' });
  await act('[data-id=ox]');
  assert.equal(await p.getAttribute('#plane', 'opacity'), '0');
  assert.equal(await p.getAttribute('#route', 'stroke-dashoffset'), '0');
  await act('#all');
  await p.fill('#catalog input', '牛津');
  await p.locator('#catalog input').press('Enter');
  assert.equal(await school(), '牛津大学');
  // Exercise all destinations under both editions with a motion-free map.
  const issues = await p.evaluate((schools) => {
    const $ = (s) => document.querySelector(s),
      fail = [];
    for (const ed of ['2026', '2027']) {
      $('#all').click();
      document.querySelector('[data-edition="' + ed + '"]').click();
      const sorted = [...document.querySelectorAll('[data-school]')].map((b) => b.dataset.school);
      const expected = [...schools]
        .sort((a, b) => parseInt(a.qs[ed].replace('=', '')) - parseInt(b.qs[ed].replace('=', '')))
        .map((s) => s.id);
      if (sorted.join() !== expected.join()) fail.push('order');
      for (const s of schools) {
        $('#all').click();
        const row = $('[data-school="' + s.id + '"]'),
          raw = s.qs[ed],
          tie = raw.startsWith('='),
          n = raw.replace('=', '');
        if (row.querySelector('.qs-place').textContent !== (tie ? '并列' : '') + '#' + n)
          fail.push(s.id + ' list');
        row.click();
        if (
          $('#rank').textContent !== (tie ? '并列第 ' : '世界第 ') + n + ' 名' ||
          $('#year').value !== ed ||
          $('#zh').textContent !== s.cn ||
          $('.relay[aria-pressed=true]').dataset.id !== s.id
        )
          fail.push(s.id + ' detail');
        const route = $('#route'),
          end = route.getPointAtLength(route.getTotalLength());
        if (Math.hypot(end.x - s.x, end.y - s.y) > 0.1) fail.push(s.id + ' endpoint');
        const box = (sel) => $(sel).getBoundingClientRect(),
          rank = box('.rank'),
          arrows = box('.browse');
        if (rank.right > arrows.left + 1 && rank.bottom > arrows.top && rank.top < arrows.bottom)
          fail.push(s.id + ' arrows');
        if (
          box('.details').top <
          Math.max(
            ...[...document.querySelectorAll('.relay,.pintext')].map(
              (el) => el.getBoundingClientRect().bottom,
            ),
          )
        )
          fail.push(s.id + ' overlap');
        if (document.documentElement.scrollWidth > innerWidth) fail.push(s.id + ' width');
      }
    }
    return [...new Set(fail)];
  }, data);
  assert.deepEqual(issues, [], width + ' layout or ranks: ' + issues.join(', '));
  if (width === 1280) {
    await p.fill('#username', 'wrong');
    const previous = await school();
    await p.locator('#username').press('ArrowLeft');
    await p.fill('#password', 'invalid');
    await p.locator('#password').press('ArrowRight');
    assert.equal(await school(), previous);
    await act('#passwordToggle');
    assert.equal(await p.getAttribute('#password', 'type'), 'text');
    await act('#passwordToggle');
    assert.equal(await p.getAttribute('#password', 'type'), 'password');
    await act('button[type=submit]');
    await p.waitForSelector('[role=alert]');
    assert.equal(await p.inputValue('[name=next]'), '/practice');
    await p.route('**/schools.json', (r) => r.abort());
    await p.goto('/login?next=/practice');
    await p.waitForFunction(() => document.querySelector('#mapHint').textContent.includes('仍可正常登录'));
    await p.fill('#username', 'w0_a');
    await p.fill('#password', password);
    await act('button[type=submit]');
    await p.waitForSelector('.sp-hero');
    assert.equal(new URL(p.url()).pathname, '/practice');
  }
  console.log(width + 'x' + height, touch ? 'WebKit' : 'Chrome', 'OK, 43 x 2 routes and ranks');
  await ctx.close();
}
(async () => {
  for (const touch of [false, true]) {
    const browser = touch ? await webkit.launch() : await chromium.launch({ channel: 'chrome' });
    try {
      const sizes = touch
        ? [
            [390, 844],
            [768, 1024],
            [1024, 768],
            [320, 600],
          ]
        : [
            [1280, 720],
            [1585, 992],
            [1440, 900],
            [880, 680],
          ];
      for (const [w, h] of sizes) await check(browser, w, h, touch);
    } finally {
      await browser.close();
    }
  }
  assert.deepEqual(errors, []);
  console.log('Login flow, local image decoding, network and error checks passed');
})().catch((e) => {
  console.error(e.message.slice(0, 400));
  process.exitCode = 1;
});
