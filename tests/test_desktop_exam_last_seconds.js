'use strict'

/* What the student writes until the end of a desktop exam reaches the server in time, and the page
   calls nothing saved which the server has not confirmed. The server itself takes no late answers:
   tests/test_desktop_exam_last_seconds.py sends it what this page sends. */

const assert = require('node:assert/strict')
const test = require('node:test')
const { open } = require('./helpers/desktop_exam_page')

const TEXT = 'learning matters'
const same = (kept, shown) => Object.keys(shown).every(id => (kept[id] || '') === (shown[id] || ''))

const isSave = one => one.action === 'save'
const underWay = page => page.saves().filter(one => !one.done)

const honest = page => () => {
  if (page.looksSaved()) assert.ok(same(page.kept, page.answers), `"${page.label()}" with ${page.left()} ms left`)
}

// One letter after the other, without a pause in which the page could save.
async function type(page, text, every = 0.3) {
  for (let i = 1; i <= text.length; i += 1) {
    await page.pass(every, honest(page))
    page.edit(2, text.slice(0, i))
    honest(page)()
  }
}

async function begun(options) {
  const page = open(options)
  await page.pass(0.1 + page.lag / 100)
  page.edit(1, 'FALSE')
  honest(page)()
  await page.pass(1 + page.lag / 100, honest(page))
  assert.match(page.label(), /^已保存到服务器/)
  return page
}

test('typing until the time is up loses neither an earlier change nor more than the last letters', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 5, honest(page))
  page.edit(1, 'TRUE')
  await type(page, TEXT)
  await page.pass(2)
  assert.equal(page.kept[1], 'TRUE')
  assert.ok(TEXT.startsWith(page.kept[2]) && page.kept[2].length >= TEXT.length - 2, `"${page.kept[2]}"`)
  assert.ok(page.saves().length <= 18, `${page.saves().length} saves`)
  assert.ok(page.saves().every(one => one.left > 0), 'nothing late')
  assert.equal(page.loads, 1, 'on to the result')
})

test('typing on sends no save after the other, however slow the connection is', async () => {
  for (const lag of [20, 150, 400]) {
    const page = await begun({ left: 3600, lag })
    const rate = async seconds => {
      const before = page.saves().length
      await type(page, 'x'.repeat(seconds * 5), 0.2)
      return page.saves().length - before
    }
    const sent = await rate(60)
    assert.ok(sent >= 15 && sent <= 21, `${sent} saves in a minute`)
    page.now += page.left() - 12000
    const last = await rate(11)
    assert.ok(last >= 8 && last <= 16, `${last} saves in the last seconds`)
  }
})

test('in the middle of the exam no edit waits for longer than three seconds', async () => {
  const page = await begun({ left: 1800 })
  let waiting = 0
  for (let i = 0; i < 100; i += 1) {
    page.edit(2, `letter ${i}`)
    await page.pass(0.2, () => {
      honest(page)()
      waiting = same(page.kept, page.answers) ? 0 : waiting + 50
      assert.ok(waiting <= 3300, `${waiting} ms`) // with the way to the server
    })
  }
})

test('the receipt of an older save does not make a newer edit look saved', async () => {
  // The edit goes out after a pause, whenever the page happens to ask the server for news.
  for (const begin of [0, 0.5, 1, 1.5, 2, 2.5]) {
    const page = await begun({ left: 600 })
    await page.pass(begin)
    page.hold = one => one.action === 'save'
    page.edit(1, 'NOT GIVEN')
    await page.pass(0.5, honest(page))
    const [old] = page.saves().slice(-1)
    page.edit(1, 'TRUE')
    await page.pass(0.5, honest(page))
    assert.equal(page.saves().at(-1), old, 'one save at a time')
    page.hold = () => false
    page.kept = old.body.answers
    old.reply(200, { ok: true, saved: '2026-12-23T00:00:03Z' })
    await page.settled()
    assert.equal(page.looksSaved(), false)
    await page.pass(0.6, honest(page))
    assert.equal(page.kept[1], 'TRUE', `${begin} s`)
    assert.ok(page.looksSaved())
  }
})

test('near the end nothing waits for a save which gets no answer, and the newer one stays', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 8)
  let stuck
  page.hold = one => { if (one.action === 'save') stuck ||= one; return one === stuck }
  page.edit(1, 'NOT GIVEN')
  await page.pass(2.9, honest(page))
  assert.ok(stuck)
  page.edit(1, 'TRUE')
  await type(page, TEXT.slice(0, 12))
  await page.pass(0.6, honest(page))
  assert.deepEqual([page.kept[1], page.kept[2], page.looksSaved()], ['TRUE', TEXT.slice(0, 12), true])
  // The older one was held up on the network. It gets there last, and so does its receipt.
  const newest = page.saves().at(-1).body
  assert.ok(stuck.body.browser && stuck.body.browser === newest.browser && stuck.body.save < newest.save)
  stuck.reply(200, { ok: true, saved: '2026-12-23T00:00:55Z' })
  await page.settled()
  assert.ok(page.looksSaved())
})

// Every save reaches the server at once here, only the receipts take their time. The student goes on.
test('a later edit goes out although two saves of the one before have no receipt yet', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 5, honest(page))
  page.mute = isSave
  page.edit(1, 'NOT GIVEN')
  await page.pass(page.left() / 1000 - 3, honest(page))
  assert.equal(underWay(page).length, 2)
  page.edit(1, 'TRUE')
  await page.pass(0.9, honest(page))
  assert.equal(page.kept[1], 'TRUE')
  // The receipts of the older ones are here first, and say nothing about the newer one.
  const [older, ...rest] = underWay(page)
  older.deliver()
  await page.settled()
  assert.equal(page.looksSaved(), false)
  for (const one of rest) one.deliver()
  await page.settled()
  assert.ok(page.looksSaved())
  await page.pass(3)
  assert.deepEqual([page.kept[1], page.loads], ['TRUE', 1])
})

test('without a single receipt all counts which was written until the last second', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 8, honest(page)) // none is given up before the end
  page.mute = isSave
  const before = page.saves().length
  page.edit(1, 'TRUE')
  let written = ''
  while (page.left() > 1100) {
    page.edit(2, written += 'x')
    await page.pass(0.3, () => {
      honest(page)()
      assert.ok(underWay(page).length <= 4, 'a browser opens only six connections')
      assert.doesNotMatch(page.label() + page.notice(), /等待重试|连接中断/, 'a newer save made room for itself')
    })
  }
  await page.pass(3)
  assert.deepEqual([page.kept[1], page.kept[2]], ['TRUE', written])
  const sent = page.saves().length - before
  assert.ok(sent <= 16, `${sent} saves`)
})

test('what makes room for a newer save has reached the server already, also over a slow connection', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 12, honest(page))
  page.lag = 1500
  page.edit(1, 'TRUE')
  const typed = []
  while (page.left() > 300) {
    page.edit(2, 'x'.repeat(typed.push(page.left())))
    await page.pass(0.3, honest(page))
  }
  await page.pass(5)
  assert.ok(page.requests.some(one => one.stopped))
  // On its way for a second and a half, after the half second between two saves.
  const intime = typed.filter(left => left > 2200).length
  assert.deepEqual([page.kept[1], page.kept[2].length >= intime], ['TRUE', true], `${page.kept[2].length} of ${intime}`)
})

test('the same answers are on their way twice at most', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 11, honest(page))
  page.hold = isSave
  page.edit(1, 'TRUE')
  await page.pass(6, honest(page))
  assert.equal(underWay(page).length, 2)
  // One of them is lost. The other may be lost as well.
  underWay(page)[1].fail()
  page.hold = () => false
  await page.pass(2, honest(page))
  assert.deepEqual([page.kept[1], page.looksSaved()], ['TRUE', true])
})

// Then the newest answers go out: after a receipt with the next pause, without a connection within a
// quarter of the time which is left, and when the server was busy as soon as it answers again.
for (const [outcome, within] of [['receipt', 0.6], ['no connection', 1.6], ['busy', 3.6]]) {
  test(`at most four saves are on their way, and after ${outcome} comes the newest`, async () => {
    const page = await begun({ left: 60 })
    await page.pass(page.left() / 1000 - 11)
    page.hold = one => one.action === 'save'
    page.edit(1, 'TRUE')
    await type(page, TEXT.slice(0, 12), 0.5)
    const waiting = underWay(page)
    assert.ok(waiting.length > 2 && waiting.length <= 4, `${waiting.length} saves`)
    page.hold = () => false
    for (const one of waiting) {
      if (outcome === 'receipt') one.reply(200, { ok: true, saved: '2026-12-23T00:00:50Z' })
      if (outcome === 'busy') one.reply(503, { ok: false, error: 'integrity_unavailable' })
      if (outcome === 'no connection') one.fail()
    }
    await page.settled()
    assert.equal(page.looksSaved(), false)
    await page.pass(within, honest(page))
    assert.deepEqual([page.kept[1], page.kept[2]], ['TRUE', TEXT.slice(0, 12)])
  })
}

test('a save without an answer is given up after a while, and the newest goes out', async () => {
  const page = await begun({ left: 1800 })
  let stuck
  page.hold = one => { if (one.action === 'save') stuck ||= one; return one === stuck }
  page.edit(1, 'NOT GIVEN')
  await page.pass(2)
  page.edit(1, 'TRUE')
  await page.pass(5, honest(page))
  assert.equal(page.saves().at(-1), stuck)
  await page.pass(5, honest(page))
  assert.ok(stuck.stopped)
  assert.deepEqual([page.kept[1], page.looksSaved()], ['TRUE', true])
})

test('handing in near the end does not wait for a save without an answer, and has the newest number', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 12.6)
  page.hold = one => one.action === 'save'
  page.edit(1, 'NOT GIVEN')
  await page.pass(5.5)
  assert.ok(page.saves().some(one => !one.done))
  page.edit(1, 'TRUE')
  page.submit()
  await page.pass(0.2)
  const last = page.requests.at(-1)
  assert.deepEqual([last.action, last.body.answers[1], page.kept[1]], ['submit', 'TRUE', 'TRUE'])
  assert.ok(last.left > 5000, `${last.left} ms left`)
  assert.ok(page.saves().every(one => one.body.browser === last.body.browser && one.body.save < last.body.save))
  assert.equal(page.loads, 1)
})

test('once the time is up nothing more is saved, and the page asks for the result', async () => {
  const page = await begun({ left: 20 })
  page.hold = one => one.action === 'save'
  page.edit(1, 'TRUE')
  await page.pass(page.left() / 1000 + 0.3, honest(page))
  assert.equal(page.label(), '等待收卷回执')
  const sent = page.saves().length
  await page.pass(10)
  assert.equal(page.saves().length, sent)
  assert.equal(page.loads, 1)
})

test('a save which failed is repeated without another edit', async () => {
  const page = await begun({ left: 300 })
  let tried = 0
  page.hold = one => {
    if (one.action !== 'save') return false
    tried += 1
    setImmediate(one.fail)
    return true
  }
  page.edit(1, 'TRUE')
  await page.pass(30, honest(page))
  assert.ok(tried >= 5 && tried <= 22, `${tried} attempts in 30 s`)
  assert.equal(page.looksSaved(), false)
  page.hold = () => false
  await page.pass(10, honest(page))
  assert.deepEqual([page.kept[1], page.looksSaved()], ['TRUE', true])
})

test('a refusal is shown as what it is, also when the save goes out beside another request', async () => {
  for (const left of [600, 9]) {
    for (const [refusal, text] of [
      ['device_conflict', '本场已绑定其他设备'], ['material_unavailable', '试卷或录音暂不可用'],
      ['integrity_unavailable', '暂时无法核验监考状态'], ['login_required', '登录已失效']
    ]) {
      const page = await begun({ left })
      page.refusal = refusal
      page.edit(1, 'TRUE')
      await page.pass(0.6, honest(page))
      assert.deepEqual([page.elements.blocked.hidden, page.elements.reason?.textContent], [false, text])
      assert.doesNotMatch(page.notice() + page.label(), /连接/)
    }
  }
})

test('an expired session at collection keeps the lock and stops automatic retries', async () => {
  const page = await begun({ left: 9 })
  page.hold = one => {
    if (one.action !== 'expire') return false
    one.reply(401, { ok: false, error: 'login_required' })
    return true
  }
  await page.pass(35)
  assert.equal(page.requests.filter(one => one.action === 'expire').length, 1)
  assert.equal(page.loads, 0)
  assert.equal(page.elements.reason.textContent, '登录已失效')
  assert.match(page.elements.help.textContent, /完全退出学习桌.*最新密码.*核对收卷/)
  assert.equal(page.label(), '尚未确认收卷')
  assert.equal(page.elements.leave.hidden, true)
  assert.equal(page.elements.retry.hidden, true)
  assert.equal(page.elements.notice.hidden, true)
  assert.equal(page.elements.desk.hidden, true)
  assert.equal(page.kept[1], 'FALSE')
})

test('what was sent before the page took over the draft of the server confirms no later edit', async () => {
  const page = await begun({ left: 60 })
  await page.pass(page.left() / 1000 - 11.5)
  let stuck
  page.hold = one => { if (one.action === 'save') stuck ||= one; return one === stuck }
  page.edit(1, 'NOT GIVEN')
  page.edit(1, 'TRUE')
  page.edit(1, 'NOT GIVEN')
  await page.pass(0.6)
  assert.ok(stuck)
  page.locked = true
  await page.pass(3.2)
  assert.equal(page.label(), '未确认的修改不计入草稿')
  page.locked = false
  await page.pass(3.2)
  assert.equal(page.answers[1], 'FALSE', 'as the server has it')
  page.hold = one => one.action === 'save'
  for (const letters of ['a', 'ab', 'abc', 'abcd']) page.edit(2, letters) // as many as there were before
  stuck.reply(200, { ok: true, saved: '2026-12-23T00:00:55Z' })
  await page.pass(0.2)
  assert.equal(page.looksSaved(), false)
  page.hold = () => false
  await page.pass(1.5, honest(page))
  assert.equal(page.kept[2], 'abcd')
})
