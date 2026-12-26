'use strict'

/* What the student writes until the end of a web mock exam reaches the server in time, and the bar
   says "Saved" for nothing which the server has not confirmed. The server itself takes no late
   answers: tests/test_mock_exam_last_seconds.py sends it what these pages send. */

const assert = require('node:assert/strict')
const test = require('node:test')
const { open } = require('./helpers/exam_page')

const PAPERS = ['listening', 'reading']
const ALL = [...PAPERS, 'writing']
// A practice task with a deadline has the same pages. Its server also refuses what is older.
const PRACTICE = { task: { task_type: 'question_type_practice' } }
const EVERY = [...ALL.map(kind => [kind, kind, {}]), ...PAPERS.map(kind => [`${kind} practice`, kind, PRACTICE])]
const TEXT = 'learning matters'
const same = (kept, shown) => Object.keys(shown).every(id => (kept[id] || '') === (shown[id] || ''))
const saves = page => page.saves()
const first = page => page.kind === 'writing' ? 'essay_task1' : '1'
const second = page => page.kind === 'writing' ? 'essay_task2' : '2'

// The bar looks at ease only while the server has all which the page shows.
const honest = page => () => {
  if (page.looksSaved()) assert.ok(same(page.kept, page.answers()), `"${page.label()}" with ${page.left()} ms left`)
}

// One letter after the other, without a pause in which the page could save.
async function type(page, text, every = 0.3) {
  for (let i = 1; i <= text.length; i += 1) {
    await page.pass(every, honest(page))
    page.edit(2, text.slice(0, i))
    honest(page)()
  }
}

async function begun(kind, options) {
  const page = open(kind, options)
  await page.pass(0.1)
  page.edit(1, 'FALSE')
  honest(page)()
  await page.pass((kind === 'writing' ? 31 : 1) + page.lag / 100, honest(page))
  assert.equal(page.label(), 'Saved')
  return page
}

for (const [name, kind, more] of EVERY) {
  test(`${name}: typing until the time is up loses neither an earlier change nor more than the last letters`, async () => {
    const page = await begun(kind, { left: 60, ...more })
    await page.pass(page.left() / 1000 - 5, honest(page))
    page.edit(1, 'TRUE')
    await type(page, TEXT)
    const written = TEXT.length
    await page.pass(2, honest(page))
    assert.equal(page.kept[first(page)], 'TRUE')
    const reached = page.kept[second(page)]
    assert.ok(TEXT.startsWith(reached) && reached.length >= written - 2, `"${reached}"`)
    assert.ok(saves(page).filter(one => one.left > 0).length <= 16, `${saves(page).length} saves`)
    assert.equal(page.requests.filter(one => one.url === '/submit').length, 1)
    assert.equal(page.handedIn[first(page)], 'TRUE')
    // A browser which may keep the draft would let the requests to its address through one by one.
    const kept = page.requests.filter(one => one.url === '/draft' && one.cache !== 'no-store')
    assert.equal(kept.length, kind === 'writing' ? saves(page).length : 0)
  })
}

// When the way to the server and back takes longer than the next letter, every save comes back to a
// newer edit. A class which types must not send one save after the other for that.
for (const kind of ALL) {
  for (const lag of [20, 150, 400]) {
    test(`${kind}: typing on over a connection with ${2 * lag} ms sends no save after the other`, async () => {
      const page = await begun(kind, { left: 3600, lag })
      const rate = async (seconds) => {
        const before = saves(page).length
        await type(page, 'x'.repeat(seconds * 5), 0.2)
        return saves(page).length - before
      }
      const sent = await rate(60)
      assert.ok(sent >= 1 && sent <= (kind === 'writing' ? 3 : 21), `${sent} saves in a minute`)
      page.now += page.left() - 12000
      const last = await rate(11)
      assert.ok(last >= 8 && last <= 16, `${last} saves in the last seconds`)
    })
  }
}

// Every save reaches the server at once here, only the receipts take their time. The student goes on.
const isSave = one => one.url === '/draft' && one.method !== 'GET'
const underWay = page => saves(page).filter(one => !one.done)

for (const [name, kind, more] of EVERY) {
  test(`${name}: a later edit goes out although two saves of the one before have no receipt yet`, async () => {
    const page = await begun(kind, { left: 60, ...more })
    await page.pass(page.left() / 1000 - (kind === 'writing' ? 7 : 5), honest(page))
    page.mute = isSave
    page.edit(1, 'NOT GIVEN')
    await page.pass(page.left() / 1000 - 3, honest(page))
    assert.equal(underWay(page).length, 2)
    page.edit(1, 'TRUE')
    await page.pass(0.9, honest(page))
    assert.equal(page.kept[first(page)], 'TRUE')
    // The receipts of the older ones are here first, and say nothing about the newer one.
    const [older, ...rest] = underWay(page)
    older.deliver()
    await page.settled()
    assert.notEqual(page.label(), 'Saved')
    for (const one of rest) one.deliver()
    await page.settled()
    assert.equal(page.label(), 'Saved')
    await page.pass(3)
    assert.equal(page.handedIn[first(page)], 'TRUE')
  })

  test(`${name}: without a single receipt all counts which was written until the last second`, async () => {
    const page = await begun(kind, { left: 60, ...more })
    await page.pass(page.left() / 1000 - 11, honest(page))
    page.mute = isSave
    const before = saves(page).length
    page.edit(1, 'TRUE')
    let written = ''
    while (page.left() > 1100) {
      page.edit(2, written += 'x')
      await page.pass(0.3, () => {
        honest(page)()
        assert.ok(underWay(page).length <= 4, 'a browser opens only six connections')
        assert.notEqual(page.label(), '保存失败', 'a newer save made room for itself')
      })
    }
    await page.pass(3)
    assert.deepEqual([page.handedIn[first(page)], page.handedIn[second(page)]], ['TRUE', written])
    const sent = saves(page).length - before
    assert.ok(sent <= 16, `${sent} saves`)
  })

  test(`${name}: the same answers are on their way twice at most`, async () => {
    const page = await begun(kind, { left: 60, ...more })
    await page.pass(page.left() / 1000 - 11, honest(page))
    page.hold = isSave
    page.edit(1, 'TRUE')
    await page.pass(6, honest(page))
    assert.equal(underWay(page).length, 2)
    // One of them is lost. The other may be lost as well.
    underWay(page)[1].reject(new Error('offline'))
    underWay(page)[1].done = true
    page.hold = () => false
    await page.pass(2, honest(page))
    assert.deepEqual([page.kept[first(page)], page.label()], ['TRUE', 'Saved'])
  })

  test(`${name}: a save which is given up after a newer one was confirmed is no failure`, async () => {
    const page = await begun(kind, { left: 120, ...more })
    await page.pass(page.left() / 1000 - (kind === 'writing' ? 45 : 26))
    let stuck
    page.hold = one => { if (isSave(one)) stuck ||= one; return one === stuck }
    page.edit(1, 'NOT GIVEN')
    await page.pass(kind === 'writing' ? 13 : 3)
    assert.ok(stuck && !stuck.stopped)
    page.edit(1, 'TRUE')
    const labels = new Set()
    await page.pass(page.left() / 1000 - 9, () => { honest(page)(); labels.add(page.label()) })
    assert.ok(stuck.done, 'given up')
    assert.deepEqual([page.kept[first(page)], page.label(), labels.has('保存失败')], ['TRUE', 'Saved', false])
  })
}

for (const kind of PAPERS) {
  test(`${kind}: while the paper is handed in no draft goes out beside it`, async () => {
    const page = await begun(kind, { left: 60 })
    page.hold = one => one.url === '/submit'
    page.edit(1, 'TRUE')
    page.finish()
    await page.pass(1)
    const [handing, ...more] = page.requests.slice(page.requests.findIndex(one => one.url === '/submit'))
    assert.deepEqual([handing.body.answers[1], more], ['TRUE', []])
    page.edit(1, 'FALSE') // too late, it is not in what was handed in
    page.close()
    await page.pass(5)
    assert.deepEqual([saves(page).at(-1).left > handing.left, page.kept[1]], [true, 'TRUE'])
  })

  test(`${kind}: near the end a second look at the draft keeps no edit back`, async () => {
    const page = await begun(kind, { left: 60 })
    await page.pass(page.left() / 1000 - 6, honest(page))
    page.hold = one => one.method === 'GET'
    page.front()
    page.edit(1, 'TRUE')
    await page.pass(5.5, honest(page))
    assert.equal(page.kept[1], 'TRUE')
  })

  test(`${kind}: a page which could not read the draft yet replaces nothing, not even at the end`, async () => {
    const page = open(kind, { left: 8, kept: { 1: 'FALSE', 2: 'written on another computer' }, hold: one => one.method === 'GET' })
    page.edit(1, 'TRUE')
    await page.pass(10)
    assert.equal(saves(page).length, 0)
    assert.deepEqual(page.handedIn, { 1: 'FALSE', 2: 'written on another computer' })
  })
}

for (const [name, kind, more] of EVERY.filter(([, kind]) => kind !== 'writing')) {
  test(`${name}: near the end nothing waits for a save which gets no answer, and the newer one stays`, async () => {
    const page = await begun(kind, { left: 60, ...more })
    await page.pass(page.left() / 1000 - 8)
    let stuck
    page.hold = one => { if (one.method === 'PUT') stuck ||= one; return one === stuck }
    page.edit(1, 'NOT GIVEN')
    await page.pass(2.9, honest(page))
    assert.ok(stuck)
    page.edit(1, 'TRUE')
    await type(page, TEXT.slice(0, 12))
    await page.pass(0.5, honest(page))
    assert.deepEqual([page.kept[1], page.kept[2], page.label()], ['TRUE', TEXT.slice(0, 12), 'Saved'])
    // The older one was held up on the network. It gets there last, and so does its receipt.
    const newest = saves(page).at(-1).body
    assert.ok(stuck.body.browser && stuck.body.browser === newest.browser && stuck.body.save < newest.save)
    stuck.reply()
    await page.settled()
    assert.equal(page.label(), 'Saved')
    assert.equal(JSON.parse(page.store.get('exam:server'))[1], 'TRUE', 'what the server had last')
    await page.pass(3, honest(page))
    assert.deepEqual(page.handedIn, { 1: 'TRUE', 2: TEXT.slice(0, 12) })
  })
}

for (const kind of PAPERS) {
  test(`${kind}: in the middle of the exam no edit waits for longer than three seconds, and few saves are sent`, async () => {
    const page = await begun(kind, { left: 1800 })
    const before = saves(page).length
    let waiting = 0
    for (let i = 0; i < 100; i += 1) {
      page.edit(2, `letter ${i}`)
      await page.pass(0.2, () => {
        honest(page)()
        waiting = same(page.kept, page.answers()) ? 0 : waiting + 50
        assert.ok(waiting <= 3300, `${waiting} ms`) // with the way to the server
      })
    }
    const sent = saves(page).length - before
    assert.ok(sent >= 6 && sent <= 7, `${sent} saves in 20 s`)
  })

  test(`${kind}: the receipt of an older save does not make a newer edit look saved`, async () => {
    const page = await begun(kind, { left: 600 })
    page.hold = one => one.method === 'PUT'
    page.edit(1, 'NOT GIVEN')
    await page.pass(1, honest(page))
    const [old] = saves(page).slice(-1)
    page.edit(1, 'TRUE')
    assert.notEqual(page.label(), 'Saved')
    old.reply()
    page.kept = old.body.answers
    page.hold = () => false
    await page.settled()
    assert.notEqual(page.label(), 'Saved')
    await page.pass(0.6, honest(page))
    assert.equal(page.kept[1], 'TRUE', 'and the edit goes out after a pause')
    assert.equal(page.label(), 'Saved')
  })

  // Once there is a connection again, the newest answers go out after a pause, or after a failure
  // within a quarter of the time which is left.
  for (const [status, within] of [[200, 0.6], [503, 1.6]]) {
    test(`${kind}: at most four saves are on their way, and after ${status} comes the newest`, async () => {
      const page = await begun(kind, { left: 60 })
      await page.pass(page.left() / 1000 - 12)
      page.hold = one => one.method === 'PUT'
      page.edit(1, 'TRUE')
      await type(page, TEXT.slice(0, 12), 0.5)
      const open = underWay(page)
      assert.ok(open.length > 2 && open.length <= 4, `${open.length} saves`)
      page.hold = () => false
      for (const one of open) one.reply(status)
      await page.settled()
      assert.notEqual(page.label(), 'Saved')
      await page.pass(within, honest(page))
      assert.deepEqual([page.kept[1], page.kept[2], page.label()], ['TRUE', TEXT.slice(0, 12), 'Saved'])
    })
  }

  test(`${kind}: a save without an answer is given up after a while, and the newest goes out`, async () => {
    const page = await begun(kind, { left: 1800 })
    let stuck
    page.hold = one => { if (one.method === 'PUT') stuck ||= one; return one === stuck }
    page.edit(1, 'NOT GIVEN')
    await page.pass(2)
    page.edit(1, 'TRUE')
    await page.pass(12, honest(page))
    assert.deepEqual([saves(page).at(-1), page.label()], [stuck, 'Saving…'], 'the server may still wait for its database')
    await page.pass(7, honest(page))
    assert.ok(stuck.stopped)
    assert.deepEqual([page.kept[1], page.label()], ['TRUE', 'Saved'])
  })

  test(`${kind}: nothing is unsaved while the page asks whether to hand in`, async () => {
    const page = await begun(kind, { left: 60 })
    await page.pass(page.left() / 1000 - 3)
    let asked = 0
    page.ask = () => {
      asked += 1
      assert.equal(page.kept[1], 'TRUE')
      page.now += 4000 // no timer runs until the student has answered
      return true
    }
    page.edit(1, 'TRUE')
    page.finish()
    await page.pass(0.4)
    assert.equal(asked, 1)
    await page.pass(1)
    assert.equal(page.handedIn[1], 'TRUE')
    const [draft, last] = [saves(page).at(-1).body, page.requests.at(-1).body]
    assert.deepEqual([last.browser, last.save], [draft.browser, draft.save + 1], 'one order for all')
  })

  test(`${kind}: once the time is up nothing is repeated, whatever became of the last save and the hand-in`, async () => {
    const page = await begun(kind, { left: 20 })
    page.hold = () => true
    page.edit(1, 'TRUE')
    const fail = () => page.requests.forEach(one => { if (!one.done) { one.done = true; one.reject(new Error('offline')) } })
    for (let step = 0; step < 100; step += 1) {
      await page.pass(0.2)
      fail()
    }
    assert.ok(page.left() < 0)
    const sent = saves(page).length
    for (let step = 0; step < 100; step += 1) {
      await page.pass(0.2)
      fail()
    }
    const again = page.requests.filter(one => one.url === '/receipt').length
    assert.ok(again >= 1, 'handing in goes on')
    assert.ok(saves(page).length - sent <= again, `${saves(page).length - sent} saves`)
  })

  test(`${kind}: a save which failed is repeated without another edit`, async () => {
    const page = await begun(kind, { left: 120 })
    page.hold = one => one.method === 'PUT'
    page.edit(1, 'TRUE')
    await page.pass(1)
    saves(page).at(-1).reject(new Error('offline'))
    await page.settled()
    assert.equal(page.label(), '保存失败')
    const tried = saves(page).length
    for (let second = 0; second < 30; second += 1) {
      await page.pass(1, honest(page))
      for (const one of saves(page)) if (!one.done) { one.done = true; one.reject(new Error('offline')) }
      await page.settled()
    }
    const again = saves(page).length - tried
    assert.ok(again >= 3 && again <= 10, `${again} attempts in 30 s`)
    page.hold = () => false
    await page.pass(10, honest(page))
    assert.equal(page.kept[1], 'TRUE')
    assert.equal(page.label(), 'Saved')
  })

  test(`${kind}: what this browser could not send before is sent after a reload`, async () => {
    const here = { exam: { 1: 'TRUE', 2: '' }, 'exam:server': { 1: 'FALSE', 2: '' } }
    const page = open(kind, { left: 60, here, kept: { 1: 'FALSE', 2: '' } })
    honest(page)()
    await page.pass(2, honest(page))
    assert.equal(page.kept[1], 'TRUE')
    assert.equal(page.label(), 'Saved')

    const sent = open(kind, { left: 60, here: { ...here, exam: here['exam:server'] }, kept: { 1: 'FALSE', 2: '' } })
    await sent.pass(5, honest(sent))
    assert.deepEqual([sent.label(), saves(sent).length], ['Restored', 0], 'nothing to send')
  })

  test(`${kind}: a draft which could not be read is read again without an edit`, async () => {
    const here = { exam: { 1: 'TRUE', 2: '' }, 'exam:server': { 1: 'TRUE', 2: '' } }
    const page = open(kind, { left: 60, here, kept: { 1: 'TRUE', 2: 'later' }, hold: () => true })
    page.requests[0].reject(new Error('offline'))
    page.hold = () => false
    await page.pass(6)
    assert.equal(page.answers()[2], 'later')
    honest(page)()
  })
}

test('writing: the bar says when an essay waits, and the last minute is saved more often', async () => {
  const page = await begun('writing', { left: 3600 })
  page.edit(1, 'A first')
  assert.equal(page.label(), 'Not saved')
  const before = saves(page).length
  await type(page, 'x'.repeat(300), 0.2)
  const sent = saves(page).length - before
  assert.ok(sent >= 1 && sent <= 3, `${sent} saves in a minute`)
  honest(page)()
})
