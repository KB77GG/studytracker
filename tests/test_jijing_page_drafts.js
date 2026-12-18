// The jijing practice page script, run in a small simulated browser (node:vm).
//
// The page keeps unsubmitted answers in localStorage. These tests run the real inline
// script of templates/listening/jijing_part.html with the real practice shell, a fake DOM
// with text answer units, a fake fetch and a localStorage that survives a "reload".
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const ROOT = path.resolve(__dirname, '..')
const TEMPLATE = fs.readFileSync(path.join(ROOT, 'templates/listening/jijing_part.html'), 'utf8')
const SHELL = fs.readFileSync(path.join(ROOT, 'static/js/practice_shell.js'), 'utf8')
const PART = 'jijing_10_test_22_part_1_1663'
const LEGACY = {
  [`listening_jijing_answers_${PART}_guest`]: JSON.stringify({ 1: 'legacyguest' }),
  [`listening_jijing_answers_${PART}_other`]: JSON.stringify({ 1: 'legacyother' }),
  listening_jijing_answers_jijing_10_test_22_part_3_1665_other: JSON.stringify({ 21: 'legacythird' })
}
const CONTROLS = { [`listening_jijing_draft_v2_${'a'.repeat(32)}`]: '{"1":"control"}', qa_other: 'unchanged' }

// The page's main inline script, with the server's values in place of the Jinja tags.
function pageScript(values) {
  const start = TEMPLATE.indexOf('<script>\nconst pageParams')
  assert.ok(start > 0, 'main page script')
  const body = TEMPLATE.slice(start + '<script>\n'.length, TEMPLATE.indexOf('</script>', start))
  const known = {
    part: JSON.stringify(values.part),
    intensive: JSON.stringify({ status: 'page_content' }),
    intensive_scope: JSON.stringify('anon'),
    jijing_draft_scope: JSON.stringify(values.scope ?? null),
    jijing_shared_context: JSON.stringify(values.shared ?? null),
    jijing_no_save_notice: JSON.stringify(values.notice ?? null),
    jijing_history_attempt: JSON.stringify(values.history ?? null),
    url_for: '/static/x/',
    'part.collection': ''
  }
  return body
    .replace(/\{%[^%]*%\}/g, '')
    .replace(/\{\{\s*([a-z_.]+)(?:(?!\}\}).)*\}\}/g, (tag, name) => {
      assert.ok(name in known, `unhandled template value ${tag}`)
      return known[name]
    })
}

function storage(values, options = {}) {
  const fail = () => { if (options.blocked) throw new Error('SecurityError') }  // read at call time
  return {
    values,
    get length() { fail(); return values.size },
    key: index => { fail(); return Array.from(values.keys())[index] ?? null },
    getItem: key => { fail(); return values.has(key) ? values.get(key) : null },
    setItem: (key, value) => { fail(); values.set(key, String(value)) },
    removeItem: key => { fail(); values.delete(key) }
  }
}

function element(extra = {}) {
  const listeners = {}
  const classes = new Set()
  return {
    dataset: {},
    hidden: false,
    disabled: false,
    textContent: '',
    innerHTML: '',
    value: '',
    style: {},
    classList: {
      add: name => classes.add(name),
      remove: name => classes.delete(name),
      toggle: (name, on) => ((on ?? !classes.has(name)) ? classes.add(name) : classes.delete(name)),
      contains: name => classes.has(name)
    },
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = String(value) },
    addEventListener: (name, callback) => { (listeners[name] ||= []).push(callback) },
    fire(name, event = {}) { (listeners[name] || []).forEach(callback => callback({ target: this, preventDefault() {}, ...event })) },
    append() {},
    replaceChildren() {},
    querySelector: () => null,
    querySelectorAll: () => [],
    matches: selector => selector.includes('input'),
    closest: () => null,
    showModal() {},
    close() {},
    ...extra
  }
}

// One page load. `store` is the browser's localStorage contents, kept across loads.
async function openPage({ store, scope = null, notice = null, url = `/listening/jijing/${PART}`, submission = null, task = null, blocked = false, submit = null, history = null, readError = null, shared = null }) {
  const units = ['1', '2'].map(q => {
    const unit = element({ dataset: { q, kind: 'text', answer: 'x', marks: '1' } })
    return unit
  })
  const ids = { redoBtn: element({ id: 'redoBtn', hidden: true }) }  // hidden in the markup
  const byId = id => (ids[id] ||= element({ id }))
  const status = element()
  const retry = element()
  const back = element()
  const dialog = element({ opened: 0, showModal() { this.opened += 1 } })
  ids.practiceExitDialog = dialog
  const access = { blocked }
  const timers = new Map()
  let timer = 0
  const requests = []
  const location = new URL(url, 'https://practice.test')
  const document = {
    body: element(),
    documentElement: element(),
    visibilityState: 'visible',
    getElementById: byId,
    querySelector: selector => selector.includes('save-status') ? status : selector.includes('save-retry') ? retry : null,
    querySelectorAll: selector => selector === '.answer-unit' ? units : selector === '[data-practice-back]' ? [back] : [],
    addEventListener() {},
    createElement: () => element()
  }
  const context = {
    console,
    URL,
    URLSearchParams,
    JSON,
    Date,
    Math,
    Promise,
    Object,
    Array,
    Number,
    String,
    Set,
    Map,
    Error,
    document,
    location: { pathname: location.pathname, search: location.search, hash: '', origin: location.origin, href: location.href, assign() {} },
    history: { state: {}, replaceState() {}, pushState() {} },
    localStorage: storage(store, access),
    sessionStorage: storage(new Map()),
    addEventListener() {},
    setTimeout: callback => { timers.set(++timer, callback); return timer },
    clearTimeout: id => timers.delete(id),
    PracticeTable: { richText: value => String(value || ''), plainText: value => String(value || '') },
    PracticeScoring: {
      gradeAnswer: () => ({ status: 'incorrect', correct: false, awarded: 0, status_label: '错误' }),
      limitSelection: () => true
    },
    ListeningIntensive: { mount: () => ({ activate() {}, deactivate() {}, flush() {} }) },
    CSS: { escape: value => value },
    fetch: async (target, options = {}) => {
      requests.push({ target: String(target), options })
      if (!String(target).includes('/submit')) {
        if (readError) return { ok: false, status: 409, json: async () => ({ok: false, error: readError}) }
        return { ok: true, status: 200, json: async () => ({ ok: true, submission, task }) }
      }
      // ``submit`` is a reply, or a function of the request body giving one (or a promise of
      // one); an Error is a lost connection, and ``status`` an HTTP status other than 200.
      const reply = await (typeof submit === 'function'
        ? submit(JSON.parse(options.body))
        : (submit || { ok: true, synced: true, result: { correct: 0, total: 2, accuracy: 0, results: [] } }))
      if (reply instanceof Error) throw reply
      const code = reply.status || 200
      return { ok: code >= 200 && code < 300, status: code, json: async () => reply }
    }
  }
  context.window = context
  vm.createContext(context)
  vm.runInContext(SHELL, context)
  vm.runInContext(pageScript({ part: { id: PART, audio: { local_path: 'a.mp3' }, groups: [], content: [] }, scope, notice, history, shared }), context)
  await settle()
  return {
    context,
    units,
    status,
    retry,
    requests,
    body: document.body,
    back,
    dialog,
    unblock() { access.blocked = false },
    block() { access.blocked = true },
    byId,
    async submit() {
      byId('submitBtn').fire('click')
      await settle()
      await settle()
    },
    get statusLabel() { return status.textContent },
    async type(value, index = 0) {
      units[index].value = value
      units[index].fire('input')
      await settle()
    },
    async flushTimers() {
      for (const [id, callback] of Array.from(timers)) {
        timers.delete(id)
        callback()
      }
      await settle()
    }
  }
}

const settle = () => new Promise(resolve => setImmediate(resolve))
const STUDENT = 'b'.repeat(32)
const intact = (store, entries) => Object.entries(entries).every(([key, value]) => store.get(key) === value)
const shown = page => page.units.map(unit => unit.value).join(' ')

for (const [label, setup] of [
  ['a classroom room (no draft)', { scope: null, notice: '课堂模式不保存进度' }],
  ['a signed-in student', { scope: STUDENT }]
]) {
  test(`legacy drafts are left untouched and never shown: ${label}`, async () => {
    const store = new Map(Object.entries({ ...LEGACY, ...CONTROLS }))
    const first = await openPage({ store, ...setup })
    assert.ok(intact(store, LEGACY) && intact(store, CONTROLS), 'opening the page keeps old entries')
    assert.doesNotMatch(shown(first), /legacy/)
    await first.type('probe')
    await first.flushTimers()
    assert.ok(intact(store, LEGACY) && intact(store, CONTROLS), 'typing keeps old entries')
    const again = await openPage({ store, ...setup })
    assert.ok(intact(store, LEGACY) && intact(store, CONTROLS), 'a reload keeps old entries')
    assert.doesNotMatch(shown(again), /legacy/)
    // The student's own new draft still comes back; the room keeps nothing.
    assert.equal(again.units[0].value, setup.scope ? 'probe' : '')
  })
}

test('a draft follows neither another account nor another part, and a task link keeps its own', async () => {
  const store = new Map(Object.entries(LEGACY))
  const a = await openPage({ store, scope: STUDENT })
  await a.type('from a')
  for (const other of ['c'.repeat(32), 'd'.repeat(32)]) {  // student B; or A on another part
    const page = await openPage({ store, scope: other })
    assert.equal(shown(page).trim(), '')
  }
  // A checked task link (also without a login cookie) resumes its own draft after the check.
  const link = { scope: 'e'.repeat(32), url: `/listening/jijing/${PART}?task_id=7&token=t`, task: { id: 7, status: 'pending' } }
  const first = await openPage({ store, ...link })
  assert.equal(shown(first).trim(), '')
  await first.type('task answer')
  assert.equal((await openPage({ store, ...link })).units[0].value, 'task answer')
  assert.equal((await openPage({ store, scope: STUDENT })).units[0].value, 'from a')
  assert.ok(intact(store, LEGACY))
})

test('submitting clears only this round and leaves every other entry', async () => {
  const store = new Map(Object.entries({ ...LEGACY, ...CONTROLS }))
  const page = await openPage({ store, scope: STUDENT })
  await page.type('answer')
  assert.ok(Array.from(store.values()).some(value => value.includes('answer')))
  page.context.document.getElementById('submitBtn').fire('click')
  await settle()
  await settle()
  assert.ok(page.requests.some(request => request.target.endsWith('/submit')))
  assert.ok(!Array.from(store.values()).some(value => value.includes('answer')), 'this round is cleared')
  assert.ok(intact(store, LEGACY) && intact(store, CONTROLS))
})

const CLAIMS = /保存中|已保存|已同步|保存成功|已恢复/

test('a classroom page says it keeps nothing, before and after answering and after a reload', async () => {
  const store = new Map()
  const room = { scope: null, notice: '课堂模式不保存进度' }
  const page = await openPage({ store, ...room })
  const seen = [page.statusLabel]
  await page.type('classroom answer')
  seen.push(page.statusLabel)
  await page.flushTimers()
  seen.push(page.statusLabel)
  page.context.document.getElementById('submitBtn').fire('click')  // graded locally only
  await settle()
  await settle()
  seen.push(page.statusLabel)
  for (const label of seen) {
    assert.equal(label, '课堂模式不保存进度')
    assert.doesNotMatch(label, CLAIMS)
  }
  assert.equal(page.retry.hidden, true, 'no retry for a save that never happens')
  assert.equal(store.size, 0, 'nothing is written to a shared device')
  // Leaving after answering asks first and says the answers are not kept.
  page.back.fire('click')
  assert.equal(page.dialog.opened, 1)
  const again = await openPage({ store, ...room })
  assert.equal(again.statusLabel, '课堂模式不保存进度')
  assert.equal(again.units[0].value, '')
})

test('a student page still reports real saving, failure and a working retry', async () => {
  const store = new Map()
  const page = await openPage({ store, scope: STUDENT })
  await page.type('mine')
  assert.equal(page.statusLabel, '保存中')
  await page.flushTimers()
  assert.match(page.statusLabel, /^已保存 \d{2}:\d{2}$/)
  page.back.fire('click')
  assert.equal(page.dialog.opened, 0, 'a saved draft needs no warning')

  const blocked = await openPage({ store: new Map(), scope: STUDENT, blocked: true })
  await blocked.type('lost?')
  assert.equal(blocked.statusLabel, '保存失败，点击重试')
  assert.equal(blocked.retry.hidden, false)
  blocked.unblock()
  blocked.retry.fire('click')
  await settle()
  assert.match(blocked.statusLabel, /^已保存 \d{2}:\d{2}$/)
})

const HISTORY = {
  answers: { 1: 'initial', 2: 'kept' },
  results: [],
  wrong_numbers: [],
  correct_count: 0,
  total_count: 2,
  accuracy: 0
}

for (const [label, setup] of [
  ['free practice', { scope: STUDENT }],
  ['an assignment', { scope: 'f'.repeat(32), url: `/listening/jijing/${PART}?task_id=7&token=t`, task: { id: 7, status: 'done' } }]
]) {
  test(`after a submission, a new round survives a refresh and the record is only shown: ${label}`, async () => {
    const store = new Map()
    // The server's newest submission is shown as the record of the last round.
    const reopened = await openPage({ store, ...setup, submission: HISTORY })
    assert.deepEqual(reopened.units.map(unit => unit.value), ['initial', 'kept'])
    assert.ok(reopened.body.classList.contains('show-answers'))
    // Typing starts the new round (its own key); a refresh resumes it, not the record.
    await reopened.type('again')
    await reopened.flushTimers()
    const refreshed = await openPage({ store, ...setup, submission: HISTORY })
    assert.deepEqual(refreshed.units.map(unit => unit.value), ['again', 'kept'])
    assert.ok(!refreshed.body.classList.contains('show-answers'), 'a round in progress hides the answers')
    assert.ok(![...reopened.requests, ...refreshed.requests].some(r => r.target.endsWith('/submit')),
      'the record on the server is untouched until the new round is submitted')
  })
}

test('a read-only assignment shows its record and never resumes a draft', async () => {
  const store = new Map()
  const link = { scope: 'f'.repeat(32), url: `/listening/jijing/${PART}?task_id=7&token=t` }
  const open = await openPage({ store, ...link, submission: HISTORY, task: { id: 7, status: 'done' } })
  await open.type('again')
  await open.flushTimers()
  const closed = await openPage({ store, ...link, submission: HISTORY, task: { id: 7, status: 'done', read_only: true } })
  assert.deepEqual(closed.units.map(unit => unit.value), ['initial', 'kept'])
})

test('a kept attempt from the history opens read-only and keeps nothing (W4.3-6)', async () => {
  const store = new Map(Object.entries(CONTROLS))
  const page = await openPage({
    store,
    notice: '历史记录只读，不保存作答',
    history: 5,
    url: `/listening/jijing/${PART}?history_attempt=5`,
    submission: { ...HISTORY, attempt_count: 2 }
  })
  assert.ok(page.requests.some(request => request.target === '/api/practice/history/attempt/5'))
  assert.deepEqual(page.units.map(unit => unit.value), ['initial', 'kept'])
  assert.ok(page.units.every(unit => unit.disabled), 'answers cannot be changed')
  const submit = page.context.document.getElementById('submitBtn')
  assert.equal(submit.disabled, true)
  assert.equal(submit.textContent, '历史记录，只读')
  assert.match(page.context.document.getElementById('resultBox').innerHTML, /第 2 次提交 · 历史记录（只读）/)
  assert.equal(page.statusLabel, '历史记录只读，不保存作答')
  await page.type('changed')
  submit.fire('click')
  await settle()
  assert.ok(!page.requests.some(request => request.target.includes('/submit')), 'nothing is submitted')
  assert.ok(intact(store, CONTROLS) && store.size === Object.keys(CONTROLS).length, 'nothing is kept')
})

test('a page in a browser with blocked storage still opens and answers', async () => {
  const page = await openPage({ store: new Map(Object.entries(LEGACY)), scope: STUDENT, blocked: true })
  await page.type('works')
  assert.equal(page.units[0].value, 'works')
})

// W4.3-2: after a submission the page goes on in the next round, without a reload.
const NEXT = 'c'.repeat(32)
const keyOf = scope => `listening_jijing_draft_v2_${scope}`
const synced = (extra = {}) => ({
  ok: true,
  synced: true,
  result: { correct: 0, total: 2, accuracy: 0, results: [] },
  next_draft_scope: NEXT,
  ...extra
})
const sent = page => page.requests.filter(request => request.target.endsWith('/submit'))
  .map(request => JSON.parse(request.options.body))

test('a redo on the same page survives a refresh, and the record shows until it starts', async () => {
  const store = new Map()
  const page = await openPage({ store, scope: STUDENT, submit: synced() })
  await page.type('initial')
  await page.submit()
  assert.deepEqual(sent(page).map(body => body.round_id), [STUDENT], 'sent under its round')
  assert.ok(page.body.classList.contains('show-answers'), 'the record is shown')
  assert.equal(store.has(keyOf(STUDENT)), false, 'the finished round keeps no draft')
  const redo = page.byId('redoBtn')
  assert.equal(redo.hidden, false, 'a redo is offered')
  redo.fire('click')
  await settle()
  assert.deepEqual(page.units.map(unit => unit.value), ['', ''])
  assert.ok(!page.body.classList.contains('show-answers'))
  await page.type('followup')
  await page.flushTimers()
  assert.match(page.statusLabel, /^已保存 \d{2}:\d{2}$/)
  assert.equal(JSON.parse(store.get(keyOf(NEXT)))['1'], 'followup')
  // The reload's page names the same next round (the server computes it the same way).
  const reloaded = await openPage({ store, scope: NEXT, submission: { ...HISTORY, answers: { 1: 'initial' } } })
  assert.equal(reloaded.units[0].value, 'followup')
  assert.ok(!reloaded.body.classList.contains('show-answers'))

  // Typing straight into the shown record also goes on in the next round.
  const direct = await openPage({ store: new Map(), scope: STUDENT, submit: synced() })
  await direct.type('initial')
  await direct.submit()
  await direct.type('typed on')
  await direct.flushTimers()
  assert.equal((await openPage({ store: direct.context.localStorage.values, scope: NEXT })).units[0].value, 'typed on')
})

test('answers typed while a submission is on its way survive a late reply; a second click waits', async () => {
  const store = new Map()
  let release
  const reply = new Promise(resolve => { release = resolve })
  const page = await openPage({ store, scope: STUDENT, submit: () => reply })
  await page.type('first')
  page.byId('submitBtn').fire('click')
  await settle()
  for (const value of ['n', 'ne', 'new', 'newer']) await page.type(value)  // quick typing
  page.byId('submitBtn').fire('click')  // a double click
  await settle()
  assert.equal(sent(page).length, 1, 'one request at a time')
  assert.equal(sent(page)[0].answers['1'], 'first')
  release(synced())
  await settle()
  await settle()
  assert.equal(page.units[0].value, 'newer', 'nothing on the page is replaced')
  assert.equal(JSON.parse(store.get(keyOf(NEXT)))['1'], 'newer', 'kept as the next round')
  assert.equal(store.has(keyOf(STUDENT)), false)
  assert.equal((await openPage({ store, scope: NEXT })).units[0].value, 'newer')
})

test('a failed submission keeps the answers, and the retry is the same round', async () => {
  const store = new Map()
  const replies = [new Error('offline'), { status: 502, ok: false, error: 'bad_gateway' }, synced()]
  const page = await openPage({ store, scope: STUDENT, submit: () => replies.shift() })
  await page.type('keep me')
  for (const label of ['offline', 'gateway']) {
    await page.submit()
    assert.equal(page.units[0].value, 'keep me', label)
    assert.equal(JSON.parse(store.get(keyOf(STUDENT)))['1'], 'keep me', label)
    assert.match(page.statusLabel, /失败/, label)
    assert.equal(page.byId('submitBtn').disabled, false, 'it can be sent again')
    assert.equal(page.byId('redoBtn').hidden, true)
  }
  assert.equal((await openPage({ store, scope: STUDENT })).units[0].value, 'keep me')
  await page.submit()
  assert.deepEqual(sent(page).map(body => body.round_id), [STUDENT, STUDENT, STUDENT])
  assert.equal(store.has(keyOf(STUDENT)), false)
  assert.equal(page.byId('redoBtn').hidden, false)
})

test('a round already recorded elsewhere keeps this page\'s answers for the next round', async () => {
  const store = new Map()
  const replies = [{ status: 409, ok: false, error: 'round_conflict', next_draft_scope: NEXT }, synced({ next_draft_scope: 'd'.repeat(32) })]
  const page = await openPage({ store, scope: STUDENT, submit: () => replies.shift() })
  await page.type('this window')
  await page.submit()
  assert.equal(page.units[0].value, 'this window')
  assert.match(page.byId('resultBox').innerHTML, /已在其他页面提交过/)
  assert.equal(JSON.parse(store.get(keyOf(NEXT)))['1'], 'this window')
  assert.equal(store.has(keyOf(STUDENT)), false)
  assert.equal((await openPage({ store, scope: NEXT })).units[0].value, 'this window')
  await page.submit()
  assert.deepEqual(sent(page).map(body => body.round_id), [STUDENT, NEXT], 'sent again as a new round')
})

test('when storage fails as the next round begins, the page says so', async () => {
  const store = new Map()
  let release
  const reply = new Promise(resolve => { release = resolve })
  const page = await openPage({ store, scope: STUDENT, submit: () => reply })
  await page.type('first')
  page.byId('submitBtn').fire('click')
  await settle()
  await page.type('second')
  page.block()
  release(synced())
  await settle()
  await settle()
  assert.equal(page.statusLabel, '保存失败，点击重试')
  assert.equal(page.units[0].value, 'second')
  page.unblock()
  page.retry.fire('click')
  await settle()
  assert.equal(JSON.parse(store.get(keyOf(NEXT)))['1'], 'second')
})

test('an assignment that is complete after its submission turns read-only and keeps nothing', async () => {
  const store = new Map()
  const link = { scope: 'f'.repeat(32), url: `/listening/jijing/${PART}?task_id=7&token=t`, task: { id: 7, status: 'pending' } }
  const page = await openPage({
    store,
    ...link,
    submit: synced({ next_draft_scope: null, task: { id: 7, status: 'done', read_only: true, status_label: '已完成' } })
  })
  await page.type('homework')
  await page.submit()
  assert.ok(page.units.every(unit => unit.disabled))
  assert.equal(page.byId('submitBtn').disabled, true)
  assert.equal(page.byId('redoBtn').hidden, true)
  assert.equal(store.size, 0)
  assert.equal(sent(page)[0].task_id, 7)
  assert.equal(sent(page)[0].round_id, 'f'.repeat(32))
})

module.exports = { openPage, STUDENT, PART }

test('review does not submit again, explicit same-answer redo does', async () => {
  const store = new Map()
  const page = await openPage({ store, scope: STUDENT, submit: synced() })
  assert.ok(page.requests.some(r => r.target.includes('round_id=' + STUDENT)))
  await page.type('first')
  await page.submit()
  await page.submit()
  await page.flushTimers()
  assert.equal(sent(page).length, 1)
  assert.ok(!store.has(keyOf(NEXT)))
  page.byId('redoBtn').fire('click')
  await page.type('first')
  await page.submit()
  assert.deepEqual(sent(page).map(b => b.round_id), [STUDENT, NEXT])
  const reopened = await openPage({ store: new Map(), scope: NEXT, submission: HISTORY })
  await reopened.submit()
  assert.equal(sent(reopened).length, 0)
})

for (const assignment of [false, true]) {
  test(assignment ? 'a completed assignment conflict is terminal' : 'a stale free tab never switches owner', async () => {
    const store = new Map()
    const link = assignment ? { url: `/listening/jijing/${PART}?task_id=7&token=t`, task: { id: 7, status: 'pending' } } : {}
    const submit = { status: 409, ok: false, error: assignment ? 'round_conflict' : 'draft_changed', next_draft_scope: null }
    const page = await openPage({ store, scope: STUDENT, ...link, submit })
    await page.type('unsent')
    await page.flushTimers()
    await page.submit()
    await page.flushTimers()
    assert.ok(page.units.every(unit => unit.disabled))
    assert.equal(page.byId('submitBtn').disabled, true)
    assert.equal(page.byId('redoBtn').hidden, true)
    assert.doesNotMatch(page.statusLabel, /已保存|已保留|重试/)
    assert.match(page.statusLabel, /重新打开|只读/)
    assert.equal(page.units[0].value, 'unsent')
    await page.submit()
    assert.equal(sent(page).length, 1)
  })
}

test('reverting a direct edit to the reviewed answer cannot restore the discarded edit', async () => {
  const store = new Map()
  const page = await openPage({ store, scope: STUDENT, submit: synced() })
  await page.type('first')
  await page.submit()
  await page.type('discard')
  await page.type('first')
  await page.flushTimers()
  await page.submit()
  assert.equal(sent(page).length, 1)
  const again = await openPage({ store, scope: NEXT, submission: { ...HISTORY, answers: { 1: 'first' } } })
  assert.equal(again.units[0].value, 'first')
  await again.submit()
  assert.equal(sent(again).length, 0)
})

test('account or edition mismatch on initial read cannot resume or discard a draft', async () => {
  const store = new Map([[keyOf(STUDENT), JSON.stringify({ 1: 'prior' })]])
  const page = await openPage({ store, scope: STUDENT, readError: 'draft_changed' })
  assert.equal(page.units[0].value, '')
  assert.ok(page.units.every(u => u.disabled))
  assert.match(page.statusLabel, /重新打开/)
  assert.ok(store.get(keyOf(STUDENT)).includes('prior'))
  await page.submit()
  assert.equal(sent(page).length, 0)
})

test('a shared practice page sends its own context on both requests and never adopts a student draft', async () => {
  const shared = 'e'.repeat(32)
  const store = new Map()
  const page = await openPage({
    store, shared, notice: '教师查看，不保存作答进度',
    submit: { status: 409, ok: false, error: 'draft_changed' }
  })
  assert.ok(page.requests.some(r => r.target.includes('shared_context=' + shared)))
  await page.type('shared')
  await page.submit()
  assert.equal(sent(page)[0].shared_context, shared)
  assert.equal(sent(page)[0].round_id, undefined)
  assert.equal(store.size, 0)
  assert.ok(page.units.every(unit => unit.disabled))
  assert.match(page.byId('resultBox').textContent, /重新打开/)
  await page.submit()
  assert.equal(sent(page).length, 1)
})
