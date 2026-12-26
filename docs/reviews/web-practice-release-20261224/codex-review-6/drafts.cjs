const assert = require('node:assert/strict')
const { chromium } = require(process.env.PW)
const { spawn } = require('node:child_process')
const readline = require('node:readline')
const origin = 'http://127.0.0.1:33458'
async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROME,
    args: [
      '--no-default-browser-check',
      '--disable-background-networking',
      '--disable-sync',
      '--disable-component-update',
    ],
  })
  const context = await browser.newContext({
    serviceWorkers: 'block',
    viewport: { width: 1340, height: 865 },
  })
  let page = await context.newPage()
  page.setDefaultTimeout(3200)
  console.log('Chromium', browser.version())
  const child = spawn(
    process.env.PY,
    [
      '-IB',
      'docs/reviews/practice-web-batch1-20261126/run_tests.py',
      'tests.test_migration.Migration.test_migration',
    ],
    { stdio: ['pipe', 'pipe', 'inherit'] },
  )
  const action = process.env.CONTROL
  const legacy = action !== 'order'
  let draft, first, release, seen
  const writes = []
  const paused = new Promise((resolve) => {
    seen = resolve
  })
  const readyToDeliver = new Promise((resolve) => {
    release = resolve
  })
  const sent = []
  const queue = []
  let ready
  const init = new Promise((resolve) => (ready = resolve))
  queue.push(ready)
  const closed = new Promise((resolve) => child.on('close', resolve))
  const send = (data) =>
    new Promise((resolve) => {
      queue.push(resolve)
      child.stdin.write(JSON.stringify(data) + '\n')
    })
  readline.createInterface({ input: child.stdout }).on('line', (line) => {
    if (line.startsWith('BRIDGE ')) queue.shift()(JSON.parse(line.slice(7)))
    else if (line.startsWith('PRIVATE_CONFIG')) console.log(line)
  })
  const timeout = setTimeout(() => {
    console.error('timeout')
    child.kill()
    browser.close()
  }, 22000)
  try {
    await context.route('**/*', async (route) => {
      const req = route.request(),
        u = new URL(req.url())
      if (u.origin !== origin) return route.abort()
      const url = u.pathname + u.search,
        method = req.method(),
        body = req.postData()
      if (method === 'PUT' && u.pathname.endsWith('/draft')) {
        const snap = JSON.parse(body)
        if (!legacy && !first) {
          first = snap
          seen()
          await readyToDeliver
        }
        sent.push(snap)
      }
      const resp = await send({ url, method, body, type: req.headers()['content-type'] })
      if (u.pathname.endsWith('/draft')) {
        draft = url
        if (method === 'PUT') writes.push([resp.status, JSON.parse(body).answers])
      }
      const headers = resp.location ? { location: resp.location } : {}
      await route.fulfill({
        status: resp.status,
        contentType: resp.type,
        headers,
        body: Buffer.from(resp.body, 'base64'),
      })
    })
    page.on('pageerror', (err) => console.log('Page error', err.name))
    const r = await init
    const old = action !== 'current'
    await send({ old })
    await page.goto(origin + r.path)
    const listening = process.env.SUBJECT === 'listening'
    let input = page.locator(listening ? '[data-id="1"] input' : '#questionPanel input').first()
    async function setAnswer(answer) {
      if (listening)
        await page.locator('[data-id="1"] input[value="' + answer + '"]').check({ force: true })
      else await input.fill(answer)
    }
    const visible = () =>
      listening ? page.locator('[data-id="1"] input:checked').inputValue() : input.inputValue()
    if (!legacy) {
      await setAnswer('FALSE')
      await paused
      await send({ old: false })
      const other = await context.newPage()
      other.setDefaultTimeout(4000)
      await other.goto(origin + r.path)
      await other.waitForTimeout(1100)
      const field = other.locator(listening ? '[data-id="1"] input' : '#questionPanel input').first()
      if (listening) await other.locator('[data-id="1"] input[value="TRUE"]').check({ force: true })
      else await field.fill('TRUE')
      await other.waitForTimeout(1100)
      assert.equal((await send({ result: true })).answers['1'], 'TRUE')
      const latest = sent.at(-1)
      assert.equal(first.browser, latest.browser)
      assert.ok(first.save < latest.save)
      release()
      await other.waitForTimeout(850)
      const server = (await send({ result: true })).answers['1']
      // Same synthetic account on a clean browser, with no local receipt to repair the database.
      await other.evaluate(() => localStorage.clear())
      await other.reload()
      await other.waitForTimeout(850)
      const visible = await (listening ? other.locator('[data-id="1"] input:checked') : field).inputValue()
      console.log(
        'SUBJECT',
        process.env.SUBJECT,
        'arrival sequence',
        sent.map((r) => r.save),
        'latest received before delay: TRUE',
        'stored:',
        server,
        'reopened:',
        visible,
        'choice:',
        await other.locator('[data-draft-choice]').count(),
      )
      assert.equal(server, 'TRUE')
      assert.equal(visible, 'TRUE')
      return
    }
    await setAnswer('FALSE')
    await page.waitForTimeout(800)
    const keys = await page.evaluate(() =>
      Object.keys(localStorage).filter((k) => k.startsWith('question_type_answers_')),
    )
    assert.equal(
      keys.some((k) => k.endsWith(':server')),
      !old,
    )
    console.log('case', process.env.SUBJECT, action)
    assert.equal(writes.at(-1)[1]['1'], 'FALSE')
    await page.goto('about:blank')
    await send({
      url: draft,
      method: 'PUT',
      body: JSON.stringify({ answers: { 1: 'TRUE' } }),
      type: 'application/json',
    })
    const second = await send({ result: true })
    assert.equal(second.answers['1'], 'TRUE')
    console.log('secondDevice', second)
    writes.length = 0
    await send({ old: false })
    await page.goto(origin + r.path)
    await page.waitForTimeout(950)
    const result = await send({ result: true })
    console.log('reopenedWithoutEditing', 'candidate', await visible(), writes, result)
    assert.equal(result.answers['1'], 'TRUE')
    assert.equal(writes.length, 0)
    let notice = page.locator('[data-draft-choice]')
    if (old) {
      assert.equal(await visible(), 'TRUE')
      assert.equal(await notice.count(), 1)
      if (action === 'keep') {
        await page.close()
        page = await context.newPage()
        page.setDefaultTimeout(3200)
        page.on('pageerror', (err) => console.log('Page error', err.name))
        await page.goto(origin + r.path)
        input = page.locator(listening ? '[data-id="1"] input' : '#questionPanel input').first()
        notice = page.locator('[data-draft-choice]')
      } else await page.reload()
      await notice.locator('summary').click()
      assert.match(await notice.innerText(), /TRUE.*FALSE/)
      if (action === 'edit') await setAnswer(listening ? 'NOT GIVEN' : 'edited')
      if (action === 'keep') await notice.getByText('保留当前答案').click()
      else await notice.getByText('恢复本机旧答案').click()
      await page.waitForTimeout(950)
      const expected =
        action === 'keep' ? 'TRUE' : action === 'restore' ? 'FALSE' : listening ? 'NOT GIVEN' : 'edited'
      assert.equal((await send({ result: true })).answers['1'], expected)
      assert.equal(await visible(), expected)
      assert.equal(writes.length, action === 'keep' ? 0 : 1)
      assert.equal(await notice.count(), 0)
      console.log('afterChoice', action, writes)
      await page.reload()
      await page.waitForTimeout(400)
      assert.equal(await notice.count(), 0)
      assert.equal(await visible(), expected)
    } else assert.equal(await notice.count(), 0)
  } finally {
    child.stdin.end('{"stop":true}\n')
    await browser.close()
    clearTimeout(timeout)
    assert.equal(await closed, 0)
  }
}
run().catch((err) => {
  console.error('Run failed', err.name, err.code || 'check browser and assertions')
  process.exitCode = 1
})
