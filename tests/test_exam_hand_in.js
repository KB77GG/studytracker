'use strict'

// Handing in a section of a web mock exam: sending, to be repeated, or confirmed.

const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const read = name => fs.readFileSync(path.join(__dirname, '../templates', name), 'utf8')
const shell = require('../static/js/practice_shell.js')
const PAPERS = {
  listening: 'listening/test_practice.html', reading: 'reading/test_practice.html', writing: 'exam/writing.html'
}
const SHARED = ['mock_exam_clock.js', 'mock_exam_hand_in.js'].map(name => path.join(__dirname, '../static/js', name))
const settled = () => new Promise(resolve => setImmediate(resolve))
const scripts = source => [...source.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(found => found[1])

function element(id) {
  const handlers = {}, classes = new Set(), watchers = []
  let text = ''
  return {
    id, dataset: { task: id.slice(-1), min: '1' }, value: '', hidden: false, disabled: false, classes, watchers,
    get textContent() { return text },
    set textContent(value) { text = value; watchers.forEach(changed => changed()) },
    classList: { toggle: (name, on) => { classes[on ? 'add' : 'delete'](name) }, add: name => classes.add(name) },
    setAttribute() {}, querySelector: () => null,
    addEventListener: (name, run) => { handlers[name] = run },
    fire: (name, event = {}) => handlers[name]?.({ preventDefault() {}, ...event })
  }
}

// The hand-in part of the real page on a clock and a network which the test controls.
// ``wrong``: how many ms the clock of the student's computer is ahead of the real time.
function open(kind, seconds = 60, { absent = [], wrong = 0 } = {}) {
  const start = Date.parse('2026-12-22T00:00:00Z')
  const page = {
    kind, now: start, timers: [], requests: [], asked: 0, alerts: [], elements: {}, events: {}, draft: async () => true
  }
  const get = id => absent.includes(id) ? null : (page.elements[id] ||= element(id))
  const context = {
    submit_url: `/submit-${kind}`, receipt_url: `/receipt/${kind}`, draft_url: `/draft/${kind}`,
    next_url: '/process', exit_url: '/process', section: kind, section_label: kind, now: new Date(start).toISOString(),
    deadline_at: new Date(start + seconds * 1000).toISOString()
  }
  const later = (run, ms, every) => {
    page.timers.push({ id: page.timers.length + 1, at: page.now + ms, run, every })
    return page.timers.length
  }
  const cancel = id => { page.timers.filter(timer => timer.id === id).forEach(timer => { timer.run = null }) }
  const parts = [{ id: 'p1' }, { id: 'p2' }]
  const sandbox = {
    document: { getElementById: get, querySelectorAll: () => [], querySelector: () => null, addEventListener() {} },
    addEventListener: (name, run) => { page.events[name] = run }, scrollTo() {}, AbortController, console, URL,
    MutationObserver: class { constructor(changed) { this.changed = changed } observe(node) { node.watchers.push(this.changed) } },
    location: { origin: 'https://example.test', pathname: '/exam/1/session/t/' + kind, search: '', hash: '', assign: url => { page.left = url } },
    localStorage: { removeItem() {}, getItem: () => null, setItem() {} },
    Date: class extends Date { static now() { return page.now + wrong } },
    performance: { now: () => page.now - start },
    setTimeout: later, clearTimeout: cancel, setInterval: (run, ms) => later(run, ms, ms), clearInterval: cancel,
    confirm: () => { page.asked += 1; return true },
    alert: text => page.alerts.push(text),
    fetch: (url, options = {}) => new Promise((resolve, reject) => {
      const reply = (status, data) => resolve({ ok: status < 400, status, json: async () => data })
      options.signal?.addEventListener('abort', () => reject(new Error('aborted')), { once: true })
      page.requests.push({ url, method: options.method || 'GET', body: options.body && JSON.parse(options.body), reply, reject })
    }),
    PracticeShell: { numbering: () => () => ({}), init: options => { page.shell = shell.init(options, sandbox); return page.shell } },
    navigator: {}, sessionStorage: { getItem: () => null, setItem() {} },
    history: { state: {}, replaceState() {}, pushState() {} },
    examContext: context, examDraftStorageKey: 'exam', storageKey: 'exam', noteStorageKey: 'notes', flagStorageKey: 'flags',
    testData: { passages: parts }, currentPassageId: 'p2', renderPassage() {}, answers: { 1: 'TRUE' }, startedAt: start,
    serverDraft: { refresh: () => page.draft(), forget() { page.forgotten = true }, number: () => ({}) }, practiceShellController: { flush: async () => true },
    test: { sections: parts }, activeSectionIndex: 1, answerSnapshot: () => ({ 1: 'TRUE' }), practiceStartedAt: start,
    __simulationAudioComplete: true
  }
  sandbox.window = sandbox
  vm.createContext(sandbox)
  for (const file of SHARED) if (fs.existsSync(file)) vm.runInContext(fs.readFileSync(file, 'utf8'), sandbox)
  sandbox.examNow = sandbox.MockExamClock?.create({ now: context.now, url: context.receipt_url }, sandbox).now
  const script = scripts(read(PAPERS[kind])).find(text => text.includes('window.EXAM_CONTEXT'))
  vm.runInContext(script.replace('{{ exam_context|tojson }}', JSON.stringify(context))
    .replace('{{ draft_url|tojson }}', JSON.stringify(context.draft_url)), sandbox)
  page.button = get('examFinishBtn')
  page.note = get('examFinishNote')
  page.press = async () => { page.button.fire('click'); await settled() }
  page.pass = async seconds => {
    for (const end = page.now + seconds * 1000; page.now < end;) {
      page.now += 1000
      for (const timer of [...page.timers]) {
        if (!timer.run || timer.at > page.now) continue
        const run = timer.run
        if (timer.every) timer.at += timer.every
        else timer.run = null
        run()
        await settled()
      }
    }
  }
  page.reply = async (status, data = { ok: status < 400 }) => {
    page.requests.at(-1).reply(status, data)
    await settled()
  }
  page.sent = () => page.requests.filter(request => request.url === context.submit_url).length
  page.gone = () => sandbox.location.href
  return page
}

for (const kind of Object.keys(PAPERS)) {
  for (const wrong of [90000, -90000]) {
    test(`${kind}: hands in when the time is up, with the student's clock ${wrong / 1000} s off`, async () => {
      const page = open(kind, 60, { wrong })
      await page.pass(50)
      assert.equal(page.elements.examCountdown.textContent, '00:10')
      assert.equal(page.requests.length, 0)
      await page.pass(11)
      assert.equal(page.sent(), 1)
      assert.equal(page.elements.examCountdown.textContent, '00:00')
    })
  }
}

const BUSY = [503, { ok: false, error: '暂时无法保存，答案还在这个页面上。请稍后重试。', code: 'not_saved' }]

for (const kind of Object.keys(PAPERS)) {
  test(`${kind}: a refused hand-in can be sent again, after a look at the receipt`, async () => {
    const page = open(kind)
    await page.press()
    assert.equal(page.sent(), 1)
    assert.equal(page.button.disabled, true)
    await page.press()
    assert.equal(page.sent(), 1, 'one attempt at a time')
    await page.reply(...BUSY)
    assert.equal(page.button.disabled, false)
    assert.equal(page.button.textContent, '重新提交')
    assert.match(page.note.textContent, /暂时无法保存/)
    assert.equal(page.gone(), undefined)

    await page.press()
    assert.equal(page.requests.at(-1).url, `/receipt/${kind}`)
    await page.reply(200, { ok: true, submitted: false })
    assert.equal(page.sent(), 2)
    assert.equal(page.asked, 1, 'the student has already confirmed')
    await page.reply(200, { ok: true, next_url: '/next' })
    assert.equal(page.gone(), '/next')
    assert.equal(page.forgotten, kind === 'writing' ? undefined : true, 'and no draft comes back')
    await page.press()
    await page.pass(120)
    assert.equal(page.sent(), 2, 'confirmed is final')
    assert.deepEqual(page.alerts, [])
  })

  test(`${kind}: without a reply the receipt decides, and nothing is sent twice`, async () => {
    const page = open(kind, 600)
    await page.press()
    await page.pass(40) // the server took it, but its reply was lost
    assert.equal(page.button.disabled, false, 'no attempt waits for ever')
    await page.press()
    page.requests.at(-1).reject(new Error('offline'))
    await settled()
    assert.equal(page.sent(), 1, 'no receipt, no second attempt')
    await page.press()
    await page.reply(200, { ok: true, submitted: true, next_url: '/next' })
    assert.equal(page.sent(), 1)
    assert.equal(page.gone(), '/next')
  })

  test(`${kind}: at the deadline it is sent by itself, again a few times and not for ever`, async () => {
    const page = open(kind, 5)
    await page.pass(6)
    assert.equal(page.sent(), 1)
    assert.equal(page.asked, 0)
    for (let round = 0; round < 30; round += 1) {
      if (page.requests.at(-1).method === 'GET') await page.reply(200, { ok: true, submitted: false })
      if (page.button.disabled) await page.reply(...BUSY)
      await page.pass(20)
    }
    const attempts = page.sent()
    assert.ok(attempts >= 3 && attempts <= 5, `${attempts} attempts`)
    assert.equal(page.button.textContent, '重新提交')
    assert.match(page.note.textContent, /时间已到/)
    await page.press()
    await page.reply(200, { ok: true, submitted: true, next_url: '/next' })
    assert.equal(page.gone(), '/next')
  })

  test(`${kind}: a hand-in on its way at the deadline is not doubled`, async () => {
    const page = open(kind, 5)
    await page.press()
    await page.pass(10)
    assert.equal(page.sent(), 1)
    await page.reply(...BUSY)
    await page.pass(20) // the time is up, so it goes on by itself
    assert.equal(page.requests.at(-1).url, `/receipt/${kind}`)
    await page.reply(200, { ok: true, submitted: false })
    await page.reply(200, { ok: true, next_url: '/next' })
    assert.equal(page.gone(), '/next')
    assert.equal(page.sent(), 2)
  })

  test(`${kind}: a refusal which stays the same is not repeated by itself`, async () => {
    const page = open(kind, 5)
    await page.pass(6)
    await page.reply(409, { ok: false, code: 'replaced', error: '老师已为你更换试卷。' })
    await page.pass(300)
    assert.equal(page.sent(), 1)
    assert.match(page.note.textContent, /更换试卷/)
  })
}

for (const kind of ['listening', 'reading']) {
  test(`${kind}: the button waits for the answers saved on another computer, the deadline does not`, async () => {
    const page = open(kind)
    page.draft = async () => false
    await page.press()
    assert.deepEqual([page.asked, page.sent(), page.button.textContent], [0, 0, '草稿读取失败，点击重试'])
    let read
    page.draft = () => new Promise(resolve => { read = resolve })
    await page.press()
    await page.press()
    assert.deepEqual([page.asked, page.sent(), page.button.textContent], [0, 0, '正在核对草稿…'])
    read(true)
    await settled()
    assert.deepEqual([page.asked, page.sent()], [1, 1])

    const late = open(kind, 3)
    late.draft = () => new Promise(resolve => { read = resolve })
    await late.press()
    await late.pass(4)
    assert.equal(late.sent(), 1)
    read(true)
    await settled()
    assert.deepEqual([late.asked, late.sent()], [0, 1])
  })
}

test('reading: a refusal by code is explained in words', async () => {
  const page = open('reading')
  await page.press()
  await page.reply(403, { ok: false, error: 'task_expired', message: '任务已截止。' })
  assert.equal(page.note.textContent, '交卷没有成功：任务已截止。')
})

test('writing: the newest text is saved although an older save is slow, and leaving waits for it', async () => {
  const page = open('writing', 3600)
  const write = text => { page.elements.essayTask1.value = text; page.elements.essayTask1.fire('input') }
  const texts = () => page.requests.map(request => request.body.essay_task1)
  write('old')
  assert.equal(page.elements.examSavedIndicator.textContent, 'Not saved')
  await page.pass(31)
  write('latest')
  const left = page.shell.leave()
  await settled()
  assert.deepEqual(texts(), ['old'])
  await page.reply(200)
  assert.deepEqual(texts(), ['old', 'latest'])
  assert.notEqual(page.elements.examSavedIndicator.textContent, 'Saved')
  assert.equal(page.left, undefined)
  await page.reply(200)
  assert.equal(await left, true)
  assert.equal(page.elements.examSavedIndicator.textContent, 'Saved')
  assert.ok(page.left)
})

test('writing: only a finished save looks like one, and only a failed one like a failure', async () => {
  const page = open('writing', 3600), saved = page.elements.examSavedIndicator
  const looks = (text, ...classes) => {
    assert.equal(saved.textContent, text)
    assert.deepEqual([...saved.classes], classes)
  }
  saved.textContent = 'Not saved' // as the papers with questions begin
  looks('Not saved', 'is-open')
  page.elements.essayTask1.value = 'text'
  page.elements.essayTask1.fire('input')
  await page.pass(30)
  looks('Saving…', 'is-open')
  await page.reply(...BUSY)
  looks('保存失败', 'is-open', 'is-failed')
  await page.pass(30)
  looks('Saving…', 'is-open')
  await page.reply(200)
  looks('Saved')
})

test('writing: typing without a pause is still saved every half minute, and a closing page sends at once', async () => {
  const page = open('writing', 3600)
  const write = text => { page.elements.essayTask2.value = text; page.elements.essayTask2.fire('input') }
  for (let second = 0; second < 65; second += 1) {
    write(`text ${second}`)
    await page.pass(1)
    if (page.requests.length) await page.reply(200)
  }
  assert.ok(page.requests.length >= 2 && page.requests.length <= 4, `${page.requests.length} saves`)
  write('the end')
  page.events.pagehide()
  assert.equal(page.requests.at(-1).body.essay_task2, 'the end')
})

test('writing: a paper with one task can be written and handed in', async () => {
  const page = open('writing', 60, { absent: ['essayTask1'] })
  page.elements.essayTask2.value = 'only essay'
  await page.press()
  assert.deepEqual(page.requests.at(-1).body.essay_task2, 'only essay')
})
