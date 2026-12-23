'use strict'

/* A student in Chromium who changes the first answer five seconds before the end of a web mock exam
   and then types without a pause, for tests/test_mock_exam_typing_browser.py.

   node <this file> URL [SECONDS]   stops when so many seconds are left, else when the time is up
   Prints what the page showed, every 50 ms. */

const { chromium } = require('playwright')

const [url, stop = '0'] = process.argv.slice(2)
const TEXT = 'learning matters for everyone in a quiet room' // more than fits into five seconds
const states = []

function watch() {
  const label = document.querySelector('#examSavedIndicator')
  const first = () => document.querySelector('[data-id="1"] input:checked, input[data-qid="1"]')
  const second = document.querySelector('input[data-id="2"], input[data-qid="2"]')
  setInterval(() => console.log('STATE ' + JSON.stringify({
    left: Math.round(Date.parse(examContext.deadline_at) - examNow()),
    label: label.textContent,
    answers: { 1: first().value, 2: second.value }
  })), 50)
}

async function type(page) {
  const left = () => page.evaluate(() => Date.parse(examContext.deadline_at) - examNow()).catch(() => 0)
  // The first late request ends the section: the page's own, or a save which came after the end.
  const over = page.waitForResponse(
    reply => reply.url().includes('/submit-') || reply.status() === 409, { timeout: 30000 }
  )
  const listening = url.endsWith('/listening')
  const first = answer => listening
    ? page.locator(`[data-id="1"] input[value="${answer}"]`).check({ force: true })
    : page.locator('input[data-qid="1"]').fill(answer)
  page.on('console', message => {
    if (message.text().startsWith('STATE ')) states.push(JSON.parse(message.text().slice(6)))
  })
  await page.goto(url)
  if (listening) await page.locator('#simulationAudioStart').click() // it goes on, its time is running
  await first('FALSE')
  await page.waitForFunction(() => document.querySelector('#examSavedIndicator').textContent === 'Saved')
  await page.evaluate(watch)
  await page.waitForFunction(() => Date.parse(examContext.deadline_at) - examNow() < 5000)
  await first('TRUE')
  await page.locator('input[data-id="2"], input[data-qid="2"]').focus()
  for (const letter of TEXT) {
    if (await left() <= stop * 1000) break
    await page.keyboard.type(letter)
    await page.waitForTimeout(290)
  }
  await over
}

(async () => {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(8000)
    await type(page)
  } finally {
    await browser.close()
  }
  console.log(JSON.stringify(states))
})()
