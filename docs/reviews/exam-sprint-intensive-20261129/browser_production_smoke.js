// GET-only production smoke after deploy: no login, no POST, no submissions.
//   node browser_production_smoke.js https://studytracker.xin out.json screenshots/
const fs = require('node:fs')
const path = require('node:path')
const { chromium, devices } = require('playwright')

async function main () {
  const [base, output, shots] = process.argv.slice(2)
  fs.mkdirSync(shots, { recursive: true })
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  const page = await context.newPage()
  const errors = []
  const posts = []
  page.on('pageerror', error => errors.push(String(error)))
  page.on('request', request => { if (request.method() !== 'GET') posts.push(request.url()) })
  // Block any accidental submission before it leaves the browser.
  await page.route('**/api/**', route => (route.request().method() === 'GET' ? route.continue() : route.abort()))
  await page.goto(`${base}/practice/sprint/listening`)
  const list = {
    counts: await page.textContent('.exam-sprint__ready-count'),
    intensive_links: await page.locator('[data-intensive-entry]').count(),
    pending_labels: await page.locator('.exam-sprint__intensive-pending').count()
  }
  await page.screenshot({ path: path.join(shots, 'production-sprint-list.png') })
  const samples = await page.$$eval('a[data-practice-entry]:not([data-intensive-entry])', nodes => nodes.map(n => n.getAttribute('href')))
  const picks = [samples[0], samples[25], samples[45], samples[65], samples.find(h => h.includes('xiahuar_'))]
  const pages = []
  for (const href of picks) {
    await page.goto(`${base}${href}?view=intensive`)
    await page.waitForFunction(() => document.getElementById('audio').readyState >= 1, null, { timeout: 30000 })
    pages.push(await page.evaluate(() => ({
      id: part.id,
      status: intensiveData.status,
      tab: document.querySelector('.tab.active').dataset.tab,
      panel: document.getElementById('dictationRoot').innerText.slice(0, 80),
      duration: document.getElementById('audio').duration,
      practice_controls: document.querySelectorAll('.answer-unit').length
    })))
  }
  await page.screenshot({ path: path.join(shots, 'production-intensive-pending.png') })
  // A non-sprint jijing part uses its own page timeline: play one sentence and stop.
  await page.goto(`${base}/listening/jijing/jijing_10_test_22_part_1_1663?view=intensive`)
  await page.waitForFunction(() => document.getElementById('audio').readyState >= 1, null, { timeout: 30000 })
  const nonSprint = await page.evaluate(async () => {
    const audio = document.getElementById('audio')
    document.querySelector('[data-intensive-go="1"]').click()
    const started = performance.now()
    await new Promise(resolve => {
      const id = setInterval(() => {
        if ((audio.paused && performance.now() - started > 500) || performance.now() - started > 30000) { clearInterval(id); resolve() }
      }, 20)
    })
    const rows = ListeningIntensive.fromPageContent(part.content)
    const w = ListeningIntensive.playbackWindow(rows, 1, audio.duration)
    return { status: document.querySelector('[data-intensive-status]').textContent, paused_at: audio.currentTime, window: w }
  })
  const phone = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2 })
  const mobile = await phone.newPage()
  mobile.on('pageerror', error => errors.push(String(error)))
  await mobile.goto(`${base}/practice/sprint/listening`)
  const overflow = await mobile.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  await mobile.screenshot({ path: path.join(shots, 'production-mobile-list.png') })
  await browser.close()
  const report = { list, pages, nonSprint, mobile_overflow: overflow, page_errors: errors, non_get_requests: posts }
  fs.writeFileSync(output, JSON.stringify(report, null, 1))
  console.log(JSON.stringify({
    list,
    statuses: pages.map(p => `${p.id}:${p.status}:${p.tab}`),
    nonSprint: { status: nonSprint.status, stop_error: nonSprint.paused_at - nonSprint.window.end },
    mobile_overflow: overflow,
    errors: errors.length,
    non_get_requests: posts.length
  }))
}

main().catch(error => { console.error(error); process.exit(1) })
