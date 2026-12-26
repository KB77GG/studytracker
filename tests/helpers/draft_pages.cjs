'use strict'

/* A practice task in two pages of Chromium: the student changes the first answer in the older one,
   whose save the network holds up, and then once more in the other one. For
   tests/test_question_type_draft_browser.py.

   node <this file> URL tab|device     The other page is in the same browser or on another device.
   Prints what the older page shows, step by step. */

const { chromium } = require('playwright')

const [url, where] = process.argv.slice(2)
const FIRST = 'input[name="answer-1"], [data-id="1"] input, input[data-qid="1"]'
const SECOND = 'input[data-id="2"], input[data-qid="2"]'

const stored = page => page.waitForResponse(reply => reply.request().method() === 'PUT')
const read = page => page.waitForResponse(reply => reply.request().method() === 'GET' && reply.url().includes('/draft?'))

async function open(page) {
  page.setDefaultTimeout(8000)
  await Promise.all([read(page), page.goto(url)])
  const start = page.locator('#simulationAudioStart')
  if (await start.count()) await start.click()
  await page.waitForTimeout(100) // it shows what it has read
}

async function answer(page, value) {
  const choice = page.locator(`[data-id="1"] input[value="${value}"]`)
  if (await choice.count()) await choice.check({ force: true })
  else await page.locator('input[data-qid="1"]').fill(value)
}

const look = page => page.evaluate(([one, two]) => {
  const fields = [...document.querySelectorAll(one)]
  const first = fields.find(field => field.type === 'radio') ? fields.find(field => field.checked) : fields[0]
  const notice = document.querySelector('[data-draft-choice]')
  const box = notice?.getBoundingClientRect()
  const covered = [...document.querySelectorAll('.exam-mode-shell *, .topbar *')].filter(node => {
    const { left, right, top, bottom } = node.getBoundingClientRect()
    return box && !notice.contains(node) && left < box.right && right > box.left && top < box.bottom && bottom > box.top
  })
  return {
    covered: covered.map(node => node.id || node.className || node.tagName),
    inView: !box || (box.width > 200 && box.left >= 0 && box.right <= innerWidth && box.top > 0 && box.bottom <= innerHeight),
    answers: [first ? first.value : '', document.querySelector(two).value],
    label: (document.querySelector('[data-practice-save-status]') || document.querySelector('#examSavedIndicator'))
      .textContent.replace(/\d\d:\d\d/, 'HH:MM'),
    offers: notice ? [...notice.querySelectorAll('div > div')].map(row => row.textContent) : null
  }
}, [FIRST, SECOND])

async function run(browser) {
  const seen = {}, context = await browser.newContext(where === 'tab' ? {} : { viewport: { width: 390, height: 844 } })
  const older = await context.newPage()
  await open(older)
  const held = stored(older)
  await answer(older, 'FALSE')
  await older.waitForTimeout(700) // the save is on its way
  const other = await (where === 'tab' ? context : await browser.newContext()).newPage()
  await open(other)
  await other.waitForTimeout(700) // another tab first saves what the browser had kept of FALSE
  const newer = stored(other)
  await answer(other, 'TRUE')
  await newer
  seen.held = (await held).status()
  await older.waitForSelector('[data-draft-choice]')
  seen.followed = await look(older)
  if (process.env.SHOT) await older.screenshot({ path: process.env.SHOT })
  if (where === 'device') {
    // This time the student wants the own one.
    await older.locator('[data-draft-choice] summary').click()
    await Promise.all([stored(older), older.getByText('恢复本机旧答案').click()])
    await older.waitForTimeout(100)
    seen.restored = await look(older)
    return seen
  }
  await Promise.all([stored(older), older.locator(SECOND).fill('learning')])
  await older.waitForTimeout(100)
  seen.went_on = await look(older)
  await Promise.all([read(older), older.reload()])
  await older.waitForTimeout(100)
  seen.reloaded = await look(older)
  await older.evaluate(() => localStorage.clear())
  await Promise.all([read(older), older.reload()])
  await older.waitForTimeout(600)
  seen.cleared = await look(older)
  return seen
}

(async () => {
  const browser = await chromium.launch()
  try {
    console.log(JSON.stringify(await run(browser)))
  } finally {
    await browser.close()
  }
})()
