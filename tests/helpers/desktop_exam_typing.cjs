'use strict'

/* A student in the desktop exam who changes the first answer some seconds before the end and then
   types without a pause, for tests/test_desktop_exam_typing_browser.py.

   node <this file> '{"url", "cookie", "headers", "start", "stop"}'   in seconds before the end
   Prints what the page showed, every 50 ms. */

const { chromium } = require('playwright')

const { url, cookie, headers, start, stop } = JSON.parse(process.argv[2])
const TEXT = 'copper bowls which were emptied at sunrise' // more than fits into eight seconds
const states = []

function watch() {
  const { server, deadline } = JSON.parse(document.body.dataset.exam)
  const [page] = performance.getEntriesByType('navigation')
  const start = Date.parse(server) - page.responseStart
  window.timeLeft = () => Math.round(Date.parse(deadline) - start - performance.now())
  const answer = name => document.querySelector(`[data-answer="${name}"]`).value
  setInterval(() => console.log('STATE ' + JSON.stringify({
    left: window.timeLeft(), label: document.querySelector('#save').textContent,
    answers: { q1: answer('q1'), q2: answer('q2') }
  })), 50)
}

async function type(page) {
  const left = () => page.evaluate(() => window.timeLeft()).catch(() => 0)
  page.on('console', message => {
    if (message.text().startsWith('STATE ')) states.push(JSON.parse(message.text().slice(6)))
  })
  await page.goto(url)
  await page.locator('#desk').waitFor()
  await page.evaluate(watch)
  await page.waitForFunction(ms => window.timeLeft() < ms, start * 1000)
  await page.locator('[data-answer="q1"]').fill('April')
  await page.locator('[data-answer="q2"]').focus()
  for (const letter of TEXT) {
    if (await left() <= stop * 1000) break
    await page.keyboard.type(letter)
    await page.waitForTimeout(290)
  }
  await page.locator('#receipt h1').waitFor({ timeout: 15000 })
}

(async () => {
  const browser = await chromium.launch()
  try {
    const context = await browser.newContext({ userAgent: headers['User-Agent'], extraHTTPHeaders: headers })
    await context.addCookies([{ name: 'session', value: cookie, url: new URL(url).origin }])
    // As the app does it when it keeps the monitoring events of the page.
    await context.addInitScript(() => window.addEventListener('exam-checkpoint', event => event.preventDefault()))
    const page = await context.newPage()
    page.setDefaultTimeout(9000)
    await type(page)
  } finally {
    await browser.close()
  }
  console.log(JSON.stringify(states))
})()
