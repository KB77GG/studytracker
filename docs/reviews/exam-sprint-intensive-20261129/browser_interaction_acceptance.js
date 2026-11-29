// Real Chromium interaction acceptance on the local fixture server.
//   node browser_interaction_acceptance.js http://127.0.0.1:5117 out.json screenshots/
const fs = require('node:fs')
const path = require('node:path')
const { chromium, devices } = require('playwright')

const NATIVE = 'ninefen_2068912409113329665_8bc75b9ccc3f_p1'
const LEGACY = 'xiahuar_017_p1'
const OTHER_AUDIO_ITEM = 'ninefen_2016474115835789313_dd1f5bad984b_p1'
const results = []

function check (name, ok, detail = {}) {
  results.push({ name, ok: Boolean(ok), ...detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name} ${JSON.stringify(detail)}`)
}

async function waitMeta (page) {
  await page.waitForFunction(() => document.getElementById('audio').readyState >= 1, null, { timeout: 20000 })
}

async function waitPaused (page, timeout = 30000) {
  await page.waitForFunction(() => {
    const audio = document.getElementById('audio')
    return audio.paused && /播放完毕|已停止|失败/.test(document.querySelector('[data-intensive-status]').textContent)
  }, null, { timeout })
}

async function main () {
  const [base, output, shots] = process.argv.slice(2)
  fs.mkdirSync(shots, { recursive: true })
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(String(error)))

  // 1. List entry, separate counts, desktop screenshot.
  await page.goto(`${base}/practice/sprint/listening`)
  const counts = await page.textContent('.exam-sprint__ready-count')
  check('list shows ordinary and intensive counts separately', /80 \/ 80 篇可练习 · 80 篇可逐句精听/.test(counts), { counts })
  await page.screenshot({ path: path.join(shots, 'desktop-sprint-list.png') })
  await page.click(`a[data-intensive-entry][href*="${NATIVE}"]`)
  await page.waitForURL(new RegExp(`${NATIVE}\\?view=intensive`))
  await waitMeta(page)
  check('精听 entry opens the intensive tab', await page.evaluate(() => document.querySelector('.tab.active').dataset.tab === 'dictation'))
  check('original text hidden by default', await page.evaluate(() => document.querySelector('[data-intensive-answer]').hidden))

  // 2. Rapid switching: only the last requested sentence plays.
  await page.evaluate(() => { for (const i of [3, 4, 5, 6, 7]) document.querySelector(`[data-intensive-go="${i}"]`).click() })
  await waitPaused(page)
  const rapid = await page.evaluate(() => {
    const audio = document.getElementById('audio')
    const row = intensiveData.sentences[7]
    return { current: ListeningIntensive && document.querySelector('[data-intensive-position]').textContent, at: audio.currentTime, start: row.start, end: row.end }
  })
  check('rapid switching keeps only the last sentence', rapid.current === `第 8 / ${await page.evaluate(() => intensiveData.sentences.length)} 句` && rapid.at >= rapid.start && rapid.at <= rapid.end + 0.3, rapid)

  // 3. Rate 1.25 shortens wall time accordingly (on the longest of the first 20 sentences).
  const longest = await page.evaluate(() => intensiveData.sentences.slice(0, 20)
    .reduce((best, row, i, rows) => (row.end - row.start > rows[best].end - rows[best].start ? i : best), 0))
  await page.evaluate(index => document.querySelector(`[data-intensive-go="${index}"]`).click(), longest)
  await waitPaused(page)
  await page.selectOption('[data-intensive-act="rate"]', '1.25')
  const rate = await page.evaluate(async () => {
    const audio = document.getElementById('audio')
    const button = document.querySelector('[data-intensive-act="play"]')
    const t0 = performance.now(); const a0 = audio.currentTime
    button.click()
    await new Promise(resolve => { const id = setInterval(() => { if (audio.paused && performance.now() - t0 > 300) { clearInterval(id); resolve() } }, 10) })
    return { wall: (performance.now() - t0) / 1000, played: audio.currentTime, rate: audio.playbackRate, a0 }
  })
  const span = await page.evaluate(index => { const r = intensiveData.sentences[index]; return r.end - r.start }, longest)
  check('rate 1.25 applies to playback', rate.rate === 1.25 && rate.wall < span / 1.15 + 0.4 && rate.wall > span / 1.4, { ...rate, span, longest })

  // 4. Dictate, reveal, refresh: input, position, reveal and rate restore.
  await page.fill('[data-intensive-input]', 'we are going to talk about the summer camp')
  await page.click('[data-intensive-act="reveal"]')
  await page.waitForTimeout(500)
  await page.screenshot({ path: path.join(shots, 'desktop-intensive-revealed.png') })
  await page.reload()
  await waitMeta(page)
  const restored = await page.evaluate(() => ({
    position: document.querySelector('[data-intensive-position]').textContent,
    input: document.querySelector('[data-intensive-input]').value,
    revealed: !document.querySelector('[data-intensive-answer]').hidden,
    rate: document.querySelector('[data-intensive-act="rate"]').value,
    keys: Object.keys(localStorage).filter(k => k.startsWith('listening_intensive:'))
  }))
  const expectedPosition = `第 ${longest + 1} /`
  check('refresh restores current sentence, input, reveal and rate', restored.position.startsWith(expectedPosition) && restored.input.includes('summer camp') && restored.revealed && restored.rate === '1.25', restored)
  check('practice answer draft is untouched by intensive input', await page.evaluate(() => !Object.keys(localStorage).some(k => k.startsWith('listening_jijing_answers_') && localStorage.getItem(k).includes('summer camp'))))

  // 5. Leaving the tab while playing stops audio.
  await page.click('[data-intensive-act="play"]')
  await page.waitForFunction(() => !document.getElementById('audio').paused)
  await page.click('.tab[data-tab="transcript"]')
  await page.waitForTimeout(200)
  check('switching tab cancels sentence playback', await page.evaluate(() => document.getElementById('audio').paused))

  // 6. Task-scoped drafts are isolated from self-practice drafts.
  await page.goto(`${base}/listening/jijing/${NATIVE}?task_id=999999&token=synthetic&view=intensive`)
  await waitMeta(page)
  const task = await page.evaluate(() => ({ input: document.querySelector('[data-intensive-input]').value, position: document.querySelector('[data-intensive-position]').textContent }))
  check('task drafts are separate from self-practice drafts', task.input === '' && task.position.startsWith('第 1 /'), task)

  // 7. Storage failure is reported, practice continues.
  const blocked = await context.newPage()
  await blocked.addInitScript(() => {
    Storage.prototype.setItem = () => { throw new Error('QuotaExceededError') }
    Storage.prototype.getItem = () => { throw new Error('SecurityError') }
  })
  await blocked.goto(`${base}/listening/jijing/${LEGACY}?view=intensive`)
  await waitMeta(blocked)
  await blocked.fill('[data-intensive-input]', 'hello')
  await blocked.waitForTimeout(500)
  const storage = await blocked.textContent('[data-intensive-save]')
  check('storage failure is shown explicitly', /本机保存不可用/.test(storage), { storage })
  await blocked.click('[data-intensive-act="play"]')
  await waitPaused(blocked)
  check('playback still works without storage', /播放完毕/.test(await blocked.textContent('[data-intensive-status]')))
  await blocked.close()

  // 8. Broken timeline in the served data: explicit error, nothing plays.
  const broken = await context.newPage()
  await broken.route(`**/listening/jijing/${LEGACY}*`, async route => {
    const response = await route.fetch()
    const body = (await response.text()).replace(/^const intensiveData = (.*);$/m, (_m, json) => {
      const data = JSON.parse(json)
      data.sentences[0].end = 99999
      return `const intensiveData = ${JSON.stringify(data)};`
    })
    await route.fulfill({ response, body })
  })
  await broken.goto(`${base}/listening/jijing/${LEGACY}?view=intensive`)
  await waitMeta(broken)
  await broken.click('[data-intensive-act="play"]')
  await broken.waitForTimeout(800)
  const bad = await broken.evaluate(() => ({ status: document.querySelector('[data-intensive-status]').textContent, paused: document.getElementById('audio').paused, time: document.getElementById('audio').currentTime }))
  check('out-of-range timeline is refused with an error', /超出音频长度/.test(bad.status) && bad.paused && bad.time === 0, bad)
  await broken.close()

  // 9. Wrong-version audio (another item's file): mismatch banner, play disabled.
  const wrong = await context.newPage()
  const other = await (await fetch(`${base}/listening/jijing/${OTHER_AUDIO_ITEM}`)).text()
  const otherAudio = other.match(/"local_path": ?"([^"]+)"/)[1]
  await wrong.route('**/practice/sprint/assets/*.mp3', async route => {
    if (route.request().url().endsWith(otherAudio)) return route.continue()
    const response = await route.fetch({ url: base + otherAudio })
    await route.fulfill({ response })
  })
  await wrong.goto(`${base}/listening/jijing/${NATIVE}?view=intensive`)
  await waitMeta(wrong)
  await wrong.waitForTimeout(300)
  const mismatch = await wrong.evaluate(() => ({ status: document.querySelector('[data-intensive-status]').textContent, disabled: document.querySelector('[data-intensive-act="play"]').disabled, browser: document.getElementById('audio').duration, expected: intensiveData.duration }))
  check('wrong-version audio is detected and play is disabled', /不一致/.test(mismatch.status) && mismatch.disabled, mismatch)
  await wrong.screenshot({ path: path.join(shots, 'desktop-wrong-audio.png') })
  await wrong.close()

  // 10. Audio load error is reported.
  const missing = await context.newPage()
  await missing.route('**/static/listening_jijing/audio/*.mp3', route => route.fulfill({ status: 404, body: 'missing' }))
  await missing.goto(`${base}/listening/jijing/${LEGACY}?view=intensive`)
  await missing.click('[data-intensive-act="play"]')
  await missing.waitForTimeout(1500)
  check('audio load failure is reported, not faked', /失败|未就绪/.test(await missing.textContent('[data-intensive-status]')), { status: await missing.textContent('[data-intensive-status]') })
  await missing.close()

  // 11. Ordinary practice and back navigation are unchanged.
  await page.goto(`${base}/practice/sprint/listening`)
  await page.click(`a[data-practice-entry][href$="${LEGACY}"]`)
  await waitMeta(page)
  check('ordinary entry still opens the practice tab', await page.evaluate(() => document.querySelector('.tab.active').dataset.tab === 'practice'))
  await page.evaluate(() => { const unit = document.querySelector('.answer-unit'); if (unit && unit.matches('input')) unit.value = 'test' })
  await page.click('#submitBtn')
  await page.waitForTimeout(800)
  const result = await page.textContent('#resultBox')
  check('practice submission still grades locally', /\/10/.test(result), { result: result.trim().slice(0, 60) })
  await page.click('[data-practice-back]')
  await page.waitForURL(/\/practice\/sprint\/listening/)
  check('back returns to the sprint list', page.url().includes('/practice/sprint/listening'))

  // 12. Non-sprint jijing parts still get end-bounded page sentences.
  await page.goto(`${base}/listening/jijing/jijing_10_test_22_part_1_1663`)
  check('legacy non-sprint parts use the page timeline', /本页原文分段/.test(await page.textContent('#dictationRoot')))

  // 13. Mobile width: no horizontal scroll, controls reachable.
  const phone = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2 })
  const mobile = await phone.newPage()
  mobile.on('pageerror', error => errors.push(String(error)))
  await mobile.goto(`${base}/practice/sprint/listening`)
  await mobile.screenshot({ path: path.join(shots, 'mobile-sprint-list.png') })
  const listOverflow = await mobile.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  await mobile.goto(`${base}/listening/jijing/${LEGACY}?view=intensive`)
  await waitMeta(mobile)
  await mobile.tap('[data-intensive-act="play"]')
  await waitPaused(mobile)
  await mobile.fill('[data-intensive-input]', 'announcer you will hear a number of different recordings')
  await mobile.tap('[data-intensive-act="reveal"]')
  await mobile.waitForTimeout(400)
  const pageOverflow = await mobile.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  await mobile.screenshot({ path: path.join(shots, 'mobile-intensive-revealed.png'), fullPage: false })
  check('mobile width has no horizontal overflow', listOverflow <= 0 && pageOverflow <= 0, { listOverflow, pageOverflow })
  check('mobile playback completes and shows Chinese where present', /播放完毕/.test(await mobile.textContent('[data-intensive-status]')) && await mobile.$('.intensive-cn') !== null)
  await phone.close()

  check('no page errors', errors.length === 0, { errors })
  await browser.close()
  fs.writeFileSync(output, JSON.stringify({ passed: results.filter(r => r.ok).length, total: results.length, results }, null, 1))
  if (results.some(r => !r.ok)) process.exit(1)
}

main().catch(error => { console.error(error); process.exit(1) })
