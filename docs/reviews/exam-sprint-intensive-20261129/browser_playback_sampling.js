// Real Chromium + real audio: play first/middle/last sentence of sampled items at
// 1.0x through the page's own buttons and record where playback starts/stops.
//   node browser_playback_sampling.js http://127.0.0.1:5117 out.json id1 id2 ...
const fs = require('node:fs')
const { chromium } = require('playwright')

async function playSentence (page, index) {
  return page.evaluate(async position => {
    const audio = document.getElementById('audio')
    const rows = intensiveData.sentences
    const target = rows[position]
    const next = rows[position + 1]
    const button = document.querySelector(`[data-intensive-go="${position}"]`)
    const windowed = ListeningIntensive.playbackWindow(
      ListeningIntensive.normalizeSentences(rows), position, audio.duration
    )
    const observed = { started_at: null, paused_at: null, max_time: 0 }
    const sample = () => {
      if (!audio.paused && observed.started_at === null) observed.started_at = audio.currentTime
      observed.max_time = Math.max(observed.max_time, audio.currentTime)
    }
    const timer = setInterval(sample, 10)
    const wall = performance.now()
    button.click()
    await new Promise(resolve => {
      const deadline = setTimeout(resolve, (target.end - target.start) * 1000 + 8000)
      const check = setInterval(() => {
        if (observed.started_at !== null && audio.paused) {
          clearInterval(check); clearTimeout(deadline); resolve()
        }
      }, 10)
    })
    clearInterval(timer)
    observed.paused_at = audio.currentTime
    return {
      index: position,
      text: target.text.slice(0, 90),
      start: target.start,
      end: target.end,
      next_start: next ? next.start : null,
      started_at: observed.started_at,
      paused_at: observed.paused_at,
      window_start: windowed.start,
      window_end: windowed.end,
      overshoot: observed.paused_at - target.end,
      stop_error_vs_window: observed.paused_at - Math.min(windowed.end, audio.duration),
      leaked_into_next: next ? observed.max_time > next.start + 0.05 : false,
      wall_seconds: (performance.now() - wall) / 1000,
      status: document.querySelector('[data-intensive-status]').textContent
    }
  }, index)
}

async function main () {
  const [base, output, ...ids] = process.argv.slice(2)
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(String(error)))
  const items = []
  for (const id of ids) {
    await page.goto(`${base}/listening/jijing/${id}?view=intensive`)
    await page.waitForFunction(() => document.getElementById('audio').readyState >= 1, null, { timeout: 20000 })
    const meta = await page.evaluate(() => ({
      id: part.id, part: part.part_title || part.part_number, source: intensiveData.timing_source,
      count: intensiveData.sentences.length, duration: document.getElementById('audio').duration
    }))
    const picks = [...new Set([0, Math.floor(meta.count / 2), meta.count - 1])]
    const plays = []
    for (const index of picks) plays.push(await playSentence(page, index))
    items.push({ ...meta, plays })
    console.log(id, plays.map(p => `${p.index}:${p.stop_error_vs_window.toFixed(3)}`).join(' '))
  }
  await browser.close()
  const plays = items.flatMap(item => item.plays)
  const summary = {
    items: items.length,
    plays: plays.length,
    all_started_within_window: plays.every(p => p.started_at !== null && p.started_at >= p.window_start - 0.05 && p.started_at <= p.window_start + 0.3),
    max_abs_stop_error_vs_window: Math.max(...plays.map(p => Math.abs(p.stop_error_vs_window))),
    failed_status: plays.filter(p => !/播放完毕/.test(p.status)).length,
    max_overshoot_seconds: Math.max(...plays.map(p => p.overshoot)),
    min_overshoot_seconds: Math.min(...plays.map(p => p.overshoot)),
    leaked_into_next: plays.filter(p => p.leaked_into_next).length,
    page_errors: errors
  }
  fs.writeFileSync(output, JSON.stringify({ summary, items }, null, 1))
  console.log(JSON.stringify(summary))
}

main().catch(error => { console.error(error); process.exit(1) })
