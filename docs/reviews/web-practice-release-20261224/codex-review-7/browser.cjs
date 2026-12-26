'use strict'
const {chromium} = require('playwright')
const url = process.argv[2]
const waitFor = (page,method) => page.waitForResponse(r => r.request().method() === method && r.url().includes('/draft?'))
async function open(page) {
  page.setDefaultTimeout(6000)
  await Promise.all([waitFor(page,'GET'),page.goto(url)])
  await page.waitForTimeout(150)
}
async function answer(page, value) {
  const choice = page.locator('[data-id="1"] input[value="'+value+'"]')
  if (await choice.count()) await choice.check({force:true})
  else await page.locator('input[data-qid="1"]').fill(value)
}

async function run(browser) {
  const context = await browser.newContext()
  await context.route('**/*',r => r.request().url().startsWith('http://127.0.0.1:') ? r.continue() : r.abort())
  const a = await context.newPage()
  await open(a)
  if (process.argv[3] === "close") return reopen(context, a)
  if (process.argv[3] === "repeat") return repeatedValue(browser, a)
  throw new Error('Unknown case')
}

async function reopen(context, a) {
  await Promise.all([waitFor(a,'PUT'),answer(a,'FALSE')])
  const b = await context.newPage()
  await open(b)
  await Promise.all([waitFor(b,'PUT'),answer(b,'TRUE')])
  await b.waitForTimeout(200)
  await a.locator('input[data-id="2"],input[data-qid="2"]').fill('learning matters')
  const again = await context.newPage()
  await a.close()
  await open(again)
  await again.waitForTimeout(1250)
  return {choice:await again.locator('[data-draft-choice]').count()}
}

async function repeatedValue(browser, a) {
  const other = await browser.newContext()
  await other.route('**/*',r => r.request().url().startsWith('http://127.0.0.1:') ? r.continue() : r.abort())
  const b = await other.newPage()
  await open(b)
  await Promise.all([waitFor(b,'PUT'),answer(b,'TRUE')])
  await Promise.all([waitFor(a,'PUT'),answer(a,'FALSE')])
  await a.locator('[data-draft-choice]').waitFor()
  await Promise.all([waitFor(b,'PUT'),answer(b,'FALSE')])
  await Promise.all([waitFor(a,'PUT'),a.locator('input[data-id="2"],input[data-qid="2"]').fill('learning matters')])
  await a.waitForTimeout(800)
  return {choice:await a.locator('[data-draft-choice]').count()}
}

;(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined})
  try { console.log(JSON.stringify(await run(browser))) } finally { await browser.close() }
})().catch(e=>{console.error(e.name,e.message.replace(/http[^ ]+/g,'URL').slice(0,280));process.exitCode=1})
