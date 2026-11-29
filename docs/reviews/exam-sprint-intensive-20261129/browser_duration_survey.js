// Real Chromium: browser-reported audio duration vs the intensive document for
// every listed sprint item, plus any page errors. Usage:
//   node browser_duration_survey.js http://127.0.0.1:5117 out.json
const fs = require('node:fs')
const { chromium } = require('playwright')

async function main () {
  const [base, output] = process.argv.slice(2)
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(String(error)))
  await page.goto(`${base}/practice/sprint/listening`)
  const links = await page.$$eval('[data-intensive-entry]', nodes => nodes.map(node => node.getAttribute('href')))
  const rows = []
  for (const href of links) {
    await page.goto(base + href)
    const row = await page.evaluate(async () => {
      const audio = document.getElementById('audio')
      if (!(audio.readyState >= 1)) {
        await new Promise((resolve, reject) => {
          audio.addEventListener('loadedmetadata', resolve, { once: true })
          audio.addEventListener('error', () => reject(new Error('audio error')), { once: true })
          setTimeout(() => reject(new Error('metadata timeout')), 20000)
        })
      }
      return {
        id: part.id,
        status: intensiveData.status,
        source: intensiveData.timing_source,
        sentences: (intensiveData.sentences || []).length,
        expected: intensiveData.duration,
        browser: audio.duration,
        activeTab: document.querySelector('.tab.active').dataset.tab,
        statusText: document.querySelector('[data-intensive-status]')?.textContent || ''
      }
    })
    row.diff = Math.abs(row.browser - row.expected)
    rows.push(row)
  }
  await browser.close()
  const summary = {
    pages: rows.length,
    ready: rows.filter(r => r.status === 'ready').length,
    max_duration_diff: Math.max(...rows.map(r => r.diff)),
    opened_on_intensive_tab: rows.filter(r => r.activeTab === 'dictation').length,
    version_mismatch_messages: rows.filter(r => /不一致/.test(r.statusText)).length,
    page_errors: errors
  }
  fs.writeFileSync(output, JSON.stringify({ summary, rows }, null, 1))
  console.log(JSON.stringify(summary))
}

main().catch(error => { console.error(error); process.exit(1) })
