'use strict'

/* Pages with the same practice task, in one browser or on two devices, whose saves get to the server
   in any order. What the student wrote last stays, and what a page has to give up can be restored. */

const assert = require('node:assert/strict')
const test = require('node:test')
const { serverDraft } = require('../static/js/practice_shell.js')

const settled = () => new Promise(resolve => setImmediate(resolve))
const given = answers => Object.fromEntries(Object.entries(answers).filter(([, value]) => value).sort())

// What services/question_type_drafts.py does, see test_question_type_drafts.py.
function practice(kept = {}) {
  const task = {
    kept, browsers: {}, writer: null, page: null,
    version: () => JSON.stringify(given(task.kept)),
    state: () => ({ answers: { ...task.kept }, version: task.version(), writer: task.writer }),
    restart: () => Object.assign(task, { browsers: {}, writer: null, page: null }),
    serve(method, body) {
      if (method === 'GET') return [200, { ok: true, ...task.state() }]
      const superseded = task.browsers[body.browser] > body.save
      const knows = !('base' in body) || body.base === task.version() || (task.writer && task.page === body.page)
      if (superseded || !knows) return [409, { ok: false, error: 'draft_changed', superseded, ...task.state() }]
      task.kept = body.answers
      task.browsers[body.browser] = body.save
      task.writer = { browser: body.browser, save: body.save }
      task.page = body.page
      return [200, { ok: true, version: task.version() }]
    }
  }
  return task
}

/* ``store``: what the browser keeps, pages of one browser share it. ``go`` lets a request get to the
   server, ``reply`` brings the answer back. */
async function open(task, store = new Map(), { read = true } = {}) {
  const answers = JSON.parse(store.get('paper') || '{}')
  const requests = [], events = {}
  const keep = () => store.set('paper', JSON.stringify(page.draft.local(answers)))
  const win = {
    AbortController, setTimeout: () => 0, clearTimeout() {}, location: { replace: url => { page.gone = url } },
    localStorage: {
      getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: key => store.delete(key)
    },
    document: {
      visibilityState: 'visible', addEventListener: (name, run) => { events[name] = run },
      querySelector: () => ({ append: box => { page.notice = box } }),
      createElement: () => ({
        style: {}, dataset: {}, children: [], append(...nodes) { this.children.push(...nodes) },
        addEventListener(name, run) { this[name] = run }, remove() { page.notice = null }
      })
    },
    fetch: (url, { method = 'GET', body } = {}) => new Promise((resolve, reject) => {
      const request = {
        method, body: body && JSON.parse(body), lose: () => reject(Error('offline')),
        go() { request.answer = task.serve(method, request.body); return request },
        async reply([status, data] = request.answer) {
          resolve({ ok: status < 400, status, json: async () => data })
          await settled()
        }
      }
      requests.push(request)
    })
  }
  const page = {
    store, answers, requests, busy: false, dirty: 0, notice: null, over: false,
    last: () => requests[requests.length - 1],
    edit(id, value) { answers[id] = value; keep() },
    // The student leaves the page alone until it has sent everything.
    async all(saving = page.draft.save()) {
      for (let answered = requests.length - 1; answered < requests.length; answered += 1) {
        await requests[answered].go().reply()
      }
      return saving
    },
    async front() { events.visibilitychange(); await page.last().go().reply() },
    offers: () => (page.notice ? JSON.parse(store.get('paper:choice')) : []).map(({ id, local, remote }) => [id, local, remote]),
    async restore() {
      const done = page.notice.children[page.notice.children.length - 1].click()
      await page.last().go().reply()
      return done
    }
  }
  page.draft = serverDraft({
    url: '/draft', key: 'paper', skip: () => page.over, submitting: () => page.busy, shown: () => answers,
    shell: () => ({ markDirty: () => { page.dirty += 1 }, markRestored() {} }),
    merge(found, known) { // as in the reading page
      for (const [id, value] of Object.entries(found)) if (!(id in answers) || answers[id] === known[id]) answers[id] = value
      keep()
    }
  }, win)
  if (read) {
    const reading = page.draft.read()
    await page.last().go().reply()
    assert.equal(await reading, true)
  }
  return page
}

test('an older save, which another tab has overtaken, changes nothing, and its page follows', async () => {
  const task = practice(), browser = new Map()
  const old = await open(task, browser)
  old.edit(1, 'FALSE')
  const saving = old.draft.save(), held = old.last()
  const other = await open(task, browser)
  for (const answer of ['NOT GIVEN', 'TRUE']) {
    other.edit(1, answer)
    assert.equal(await other.all(), true)
  }
  assert.ok(held.body.browser === other.last().body.browser && held.body.save < other.last().body.save)
  await held.go().reply()
  assert.equal(await saving, true, 'nothing is unsaved')
  assert.deepEqual([task.kept, old.answers, old.requests.length], [{ 1: 'TRUE' }, { 1: 'TRUE' }, 2])
  assert.deepEqual(old.offers(), [['1', 'FALSE', 'TRUE']])
  // It goes on from there.
  old.edit(2, 'learning')
  assert.equal(await old.all(), true)
  assert.deepEqual(task.kept, { 1: 'TRUE', 2: 'learning' })
  const again = await open(task, browser)
  assert.deepEqual([again.answers, again.dirty], [task.kept, 0])
})

test('the student can take back the answer which was given up', async () => {
  const task = practice(), page = await open(task)
  page.edit(1, 'FALSE')
  const saving = page.draft.save(), held = page.last()
  const laptop = await open(task)
  laptop.edit(1, 'TRUE')
  await laptop.all()
  await held.go().reply()
  assert.equal(await saving, true)
  await page.restore()
  assert.deepEqual([page.answers, page.dirty, page.notice], [{ 1: 'FALSE' }, 1, null])
  assert.equal(await page.all(), true)
  assert.deepEqual(task.kept, { 1: 'FALSE' })
})

test('two devices: answers to different questions come together, for the same one the newer page gives way', async () => {
  const task = practice({ 1: 'learn', 2: '' }), ipad = await open(task), laptop = await open(task)
  ipad.edit(2, 'quiet')
  ipad.edit(3, 'room')
  await ipad.all()
  laptop.edit(1, 'learning')
  laptop.edit(3, 'place')
  const before = laptop.requests.length
  assert.equal(await laptop.all(), true)
  assert.deepEqual(task.kept, { 1: 'learning', 2: 'quiet', 3: 'room' })
  assert.deepEqual([laptop.answers, laptop.requests.length - before], [task.kept, 2])
  assert.deepEqual(laptop.offers(), [['3', 'place', 'room']])
})

test('what is written after a save is newer than whatever was refused with it', async () => {
  const task = practice(), page = await open(task), other = await open(task)
  page.edit(1, 'learning ma')
  const saving = page.draft.save(), held = page.last()
  other.edit(1, 'learned')
  await other.all()
  page.edit(1, 'learning matters')
  await held.go().reply()
  await page.last().go().reply()
  assert.equal(await saving, true)
  assert.deepEqual([task.kept, page.offers()], [{ 1: 'learning matters' }, []])
})

test('one browser: the later answer counts, also of a page which did not know the other one', async () => {
  const task = practice(), browser = new Map()
  const first = await open(task, browser), second = await open(task, browser)
  second.edit(1, 'FALSE')
  second.edit(2, 'room')
  await second.all()
  first.edit(1, 'TRUE')
  assert.equal(await first.all(), true)
  assert.deepEqual([task.kept, first.offers()], [{ 1: 'TRUE', 2: 'room' }, []])
})

test('an answer which is sent again is as old as the first time', async () => {
  const task = practice(), browser = new Map()
  const first = await open(task, browser), second = await open(task, browser)
  first.edit(1, 'FALSE')
  for (let attempt = 0; attempt < 12; attempt += 1) {
    const saving = first.draft.save()
    first.last().lose()
    assert.equal(await saving, false)
    if (attempt) continue
    second.edit(1, 'TRUE')
    await second.all()
  }
  assert.equal(await first.all(), true)
  assert.deepEqual([task.kept, first.offers()], [{ 1: 'TRUE' }, [['1', 'FALSE', 'TRUE']]])
})

test('an answer is as old as its first save also when others were sent with it later', async () => {
  const task = practice(), browser = new Map()
  const first = await open(task, browser), second = await open(task, browser)
  first.edit(1, 'FALSE')
  first.draft.save()
  second.edit(1, 'TRUE')
  await second.all()
  first.edit(2, 'room')
  assert.equal(await first.all(), true)
  assert.deepEqual([task.kept, first.offers()], [{ 1: 'TRUE', 2: 'room' }, [['1', 'FALSE', 'TRUE']]])
})

test('an answer which the student came back to is as old as that', async () => {
  const task = practice(), browser = new Map()
  const first = await open(task, browser), second = await open(task, browser)
  for (const answer of ['TRUE', 'FALSE']) {
    first.edit(1, answer)
    first.draft.save()
  }
  second.edit(1, 'NOT GIVEN')
  await second.all()
  first.edit(1, 'TRUE')
  assert.equal(await first.all(), true)
  assert.deepEqual([task.kept, first.offers()], [{ 1: 'TRUE' }, []])
})

test('a receipt says nothing about the saves after it', async () => {
  const task = practice(), page = await open(task)
  page.edit(1, 'TRUE')
  const saving = page.draft.save(), older = page.last()
  page.edit(1, 'FALSE')
  page.draft.save()
  const newer = page.last()
  await older.go().reply()
  assert.equal(await saving, true)
  newer.go() // its receipt is lost
  page.edit(1, 'TRUE')
  await page.front()
  assert.deepEqual([page.answers, page.offers()], [{ 1: 'TRUE' }, []])
})

test('an answer of another device is no echo of one which was confirmed here long ago', async () => {
  const task = practice(), page = await open(task)
  page.edit(1, 'TRUE')
  await page.all()
  const other = await open(task)
  other.edit(1, 'FALSE')
  await other.all()
  await page.front()
  assert.equal(page.answers[1], 'FALSE')
  other.edit(1, 'TRUE')
  await other.all()
  page.edit(1, 'NOT GIVEN')
  assert.equal(await page.all(), true)
  assert.deepEqual([task.kept, page.offers()], [{ 1: 'TRUE' }, [['1', 'NOT GIVEN', 'TRUE']]])
})

test('a page which comes back to the front shows what was saved later elsewhere', async () => {
  for (const same of [true, false]) {
    const task = practice(), browser = new Map()
    const page = await open(task, browser)
    page.edit(1, 'FALSE')
    page.edit(2, 'room')
    const saving = page.draft.save(), lost = page.last()
    const other = await open(task, same ? browser : new Map())
    other.edit(1, 'TRUE')
    await other.all()
    await page.front()
    assert.deepEqual([page.answers[1], page.offers()], ['TRUE', [['1', 'FALSE', 'TRUE']]], `one browser: ${same}`)
    lost.lose()
    assert.equal(await saving, false)
    assert.equal(await page.all(), true)
    assert.deepEqual(task.kept, { 1: 'TRUE', 2: 'room' })
  }
})

test('after a reload the newest answers of this browser stay, but not against another device', async () => {
  for (const [who, kept, offers] of [
    ['this browser', 'learning matters', []], ['another device', 'learned', [['1', 'learning matters', 'learned']]],
    ['nobody knows', 'learning matters', []]
  ]) {
    const task = practice(), browser = new Map(), page = await open(task, browser)
    page.edit(1, 'learning ma')
    if (who === 'this browser') {
      page.draft.save()
      page.last().go() // the page is closed before the receipt is here
    } else {
      const laptop = await open(task)
      laptop.edit(1, 'learned')
      await laptop.all()
    }
    if (who === 'nobody knows') task.restart()
    page.edit(1, 'learning matters')
    page.edit(2, 'room')
    const again = await open(task, browser)
    assert.deepEqual([again.answers, again.offers(), again.dirty], [{ 1: kept, 2: 'room' }, offers, 1], who)
    assert.equal(await again.all(), true)
    assert.deepEqual(task.kept, { 1: kept, 2: 'room' })
  }
})

test('closing an older tab preserves the confirmed answer and the new local edit on reopen', async () => {
  const task = practice(), store = new Map(), first = await open(task, store)
  first.edit(1, 'FALSE')
  await first.all()
  const second = await open(task, store)
  second.edit(1, 'TRUE')
  await second.all()
  first.edit(2, 'learning matters')
  first.draft.save()
  first.last().go() // the page closed before the refusal arrived
  const reopened = await open(task, store)
  assert.deepEqual(reopened.answers, {1: 'TRUE', 2: 'learning matters'})
  await reopened.all()
  assert.deepEqual(task.kept, reopened.answers)
})

test('a lost receipt followed by a newer answer in another tab survives close and auto-save', async () => {
  const task = practice(), store = new Map()
  const first = await open(task, store), second = await open(task, store)
  first.edit(1, 'FALSE')
  const sent = first.draft.save()
  first.last().go().lose()
  assert.equal(await sent, false)
  second.edit(1, 'TRUE')
  assert.equal(await second.all(), true)
  assert.deepEqual(task.kept, {1: 'TRUE'})

  first.edit(2, 'learning')
  first.edit(2, 'learning matters')
  first.draft.save('pagehide')
  first.last().go() // the refusal does not reach the closing page
  const reopened = await open(task, store)
  assert.deepEqual(reopened.answers, {1: 'TRUE', 2: 'learning matters'})
  assert.equal(reopened.dirty, 1)
  assert.equal(await reopened.all(), true)
  assert.deepEqual(task.kept, reopened.answers)
  assert.deepEqual(reopened.offers(), [['1', 'FALSE', 'TRUE']])
  await reopened.restore()
  assert.deepEqual(reopened.answers, {1: 'FALSE', 2: 'learning matters'})
  assert.equal(reopened.notice, null)
})

test('a genuine edit made after the other tab saved is not an older unconfirmed answer', async () => {
  const task = practice(), store = new Map()
  const first = await open(task, store), second = await open(task, store)
  second.edit(1, 'TRUE')
  await second.all()
  first.edit(1, 'NOT GIVEN')
  const saving = first.draft.save()
  first.last().lose()
  assert.equal(await saving, false)
  first.edit(2, 'learning matters')
  const reopened = await open(task, store)
  assert.deepEqual(reopened.offers(), [])
  assert.equal(await reopened.all(), true)
  assert.deepEqual(task.kept, {1: 'NOT GIVEN', 2: 'learning matters'})
})

test('an answer changed back to the initial version survives a closing PUT and repeated offline retries', async () => {
  for (const retries of [0, 12]) {
    const task = practice({1: 'TRUE'}), store = new Map(), first = await open(task, store)
    first.edit(1, 'FALSE')
    const sent = first.draft.save()
    first.last().go().lose()
    assert.equal(await sent, false)
    const second = await open(task, store)
    assert.equal(second.answers[1], 'FALSE')
    second.edit(1, 'TRUE')
    await second.all()
    for (let n = 0; n < retries; n++) {
      first.edit(2, 'learning matters'.slice(0, n + 1))
      const retry = first.draft.save()
      first.last().lose()
      assert.equal(await retry, false)
    }
    first.edit(2, 'learning matters')
    first.draft.save('pagehide')
    first.last().go()
    assert.deepEqual(task.kept, {1: 'TRUE', 2: 'learning matters'})
    const reopened = await open(task, store)
    assert.deepEqual(reopened.answers, task.kept)
    assert.deepEqual(reopened.offers(), [['1', 'FALSE', 'TRUE']])
  }
})

test('an earlier refusal is not a receipt when a second device later chooses that value', async () => {
  const task = practice(), first = await open(task), other = await open(task)
  other.edit(1, 'TRUE')
  await other.all()
  first.edit(1, 'FALSE')
  await first.all()
  assert.deepEqual(first.offers(), [['1', 'FALSE', 'TRUE']])
  other.edit(1, 'FALSE')
  await other.all()
  first.edit(2, 'learning matters')
  await first.all()
  assert.deepEqual(task.kept, {1: 'FALSE', 2: 'learning matters'})
  assert.deepEqual(first.offers(), [])
})

test('a page is not its own rival when a receipt is lost, not even after a restart of the server', async () => {
  for (const restart of [false, true]) {
    for (const way of ['save', 'front']) {
      const task = practice(), page = await open(task)
      page.edit(1, 'learn')
      await page.all()
      page.edit(1, 'learning')
      const saving = page.draft.save()
      page.last().go().lose()
      assert.equal(await saving, false)
      if (restart) task.restart()
      page.edit(1, 'learn') // as the server had it, as far as the page knows
      if (way === 'front') await page.front()
      assert.equal(page.answers[1], 'learn')
      assert.equal(await page.all(), true)
      assert.deepEqual([task.kept, page.offers()], [{ 1: 'learn' }, []], `${way}, restart: ${restart}`)
    }
  }
})

test('saves of one page beside each other: whichever comes first, the newest stays', async () => {
  for (const order of [[0, 1, 2], [2, 1, 0], [1, 2, 0]]) {
    for (const back of [[0, 1, 2], [2, 1, 0]]) {
      const task = practice(), page = await open(task), saving = []
      for (const text of ['l', 'le', 'lea']) {
        page.edit(1, text)
        saving.push(page.draft.save())
      }
      const saves = page.requests.slice(-3)
      for (const index of order) saves[index].go()
      for (const index of back) await saves[index].reply()
      assert.deepEqual(await Promise.all(saving), [true, true, true])
      assert.deepEqual([task.kept, page.answers, page.requests.length], [{ 1: 'lea' }, { 1: 'lea' }, 4])
      page.edit(1, 'le')
      assert.equal(await page.all(), true)
      assert.deepEqual([task.kept, page.requests.length], [{ 1: 'le' }, 5], 'the page knows the newest draft')
    }
  }
})

test('what another page took away stays away', async () => {
  const task = practice({ 1: 'TRUE', 2: 'room' }), page = await open(task), other = await open(task)
  other.over = true // the student starts over there
  Object.keys(other.answers).forEach(id => { delete other.answers[id] })
  other.edit(3, 'new')
  await other.all()
  page.edit(4, 'more')
  assert.equal(await page.all(), true)
  assert.deepEqual([given(task.kept), given(page.answers), page.offers()], [{ 3: 'new', 4: 'more' }, { 3: 'new', 4: 'more' }, []])
})

test('an answer which was cleared before it was sent does not hide the one of another device', async () => {
  const task = practice(), page = await open(task), other = await open(task)
  page.edit(1, 'x')
  page.edit(1, '')
  page.edit(2, 'room')
  other.edit(1, 'TRUE')
  await other.all()
  assert.equal(await page.all(), true)
  assert.deepEqual(task.kept, { 1: 'TRUE', 2: 'room' })
})

test('offers which wait for a decision are kept when more come', async () => {
  const task = practice(), page = await open(task), other = await open(task)
  for (const id of [1, 2]) {
    page.edit(id, 'mine')
    const saving = page.draft.save(), held = page.last()
    other.edit(id, 'theirs')
    await other.all()
    await held.go().reply()
    if (page.last() !== held) await page.last().go().reply()
    assert.equal(await saving, true)
  }
  assert.deepEqual(page.offers(), [['1', 'mine', 'theirs'], ['2', 'mine', 'theirs']])
})

test('a save is not confirmed when it failed, was refused again and again, or while the paper is handed in', async () => {
  const task = practice(), page = await open(task)
  page.edit(1, 'TRUE')
  for (const answer of [[500, { ok: false }], [409, { ok: false, error: 'draft_changed' }], [200, { ok: false }], [403, { ok: false, error: 'task_expired' }]]) {
    const saving = page.draft.save()
    await page.last().reply(answer)
    assert.equal(await saving, false)
  }
  const before = page.requests.length, saving = page.draft.save()
  for (let turn = 1; turn <= 3; turn += 1) {
    await page.last().reply([409, { ok: false, error: 'draft_changed', answers: { 9: `${turn}` }, version: `${turn}` }])
  }
  assert.deepEqual([await saving, page.requests.length - before], [false, 3])
  const last = page.draft.save()
  page.busy = true
  await page.last().reply([409, { ok: false, error: 'draft_changed', answers: {}, version: '4' }])
  assert.equal(await last, null)
  const over = page.draft.save()
  await page.last().reply([409, { ok: false, error: 'time_expired', submitted: true, next_url: '/result' }])
  assert.deepEqual([await over, page.gone, page.answers[1]], [null, '/result', 'TRUE'])
})
