'use strict'

/* A paper of a web mock exam with its own scripts for the draft, the time and handing in, on a
   clock and a network which the test controls. Time passes in steps of 50 ms. */

const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const root = path.join(__dirname, '../..')
const read = name => fs.readFileSync(path.join(root, name), 'utf8')
const shell = require('../../static/js/practice_shell.js')
const settled = () => new Promise(resolve => setImmediate(resolve))
const STEP = 50
const START = Date.parse('2026-12-23T00:00:00Z')
const INIT = 'practiceShellController = practiceContext?.embed_review'
// Where each part of the page's script begins, and what comes after it.
const PAGES = {
  listening: ['listening/test_practice.html', [
    ['function answerSnapshot(', 'function resultHtml('], [INIT, 'render();\n'],
    ['  restoreAnswers();\n', '  switchSection(0, false);\n']
  ]],
  reading: ['reading/test_practice.html', [
    ['function updateExamSavedIndicator(', 'function escapeHtml('],
    ['function handleAnswerChange(', 'function resultForQuestion('], [INIT, 'initReadingSplitter();\n']
  ]],
  writing: ['exam/writing.html', []]
}

function element(id) {
  const handlers = {}, classes = new Set(), watchers = []
  let text = ''
  return {
    id, dataset: { task: id.slice(-1), min: '1' }, value: '', hidden: false, disabled: false, classes, watchers,
    get textContent() { return text },
    set textContent(value) { text = value; watchers.forEach(changed => changed()) },
    classList: { toggle: (name, on) => { classes[on ? 'add' : 'delete'](name) }, add: name => classes.add(name) },
    append() {}, setAttribute() {}, querySelector: () => null, querySelectorAll: () => [],
    addEventListener: (name, run) => { handlers[name] = run },
    fire: (name, event = {}) => handlers[name]?.({ preventDefault() {}, ...event })
  }
}

/* ``left``: seconds until the deadline. ``kept``: the draft on the server. ``here``: what this browser
   has stored. ``lag``: ms for each way. A request which ``hold`` picks waits for its ``reply``. One
   which ``mute`` picks reaches the server, and only the answer waits, for its ``deliver``.
   ``task``: a practice task with a deadline, which has the same page. ``template`` may change the
   page, as for one from before a release. */
function open(kind, {
  left = 60, kept = {}, here = {}, lag = 20, hold = () => false, mute = () => false, task = null, template = text => text
} = {}) {
  const page = {
    kind, now: START, timers: [], started: 0, requests: [], elements: {}, kept, lag, hold, mute, handedIn: null, order: {}, from: null,
    ask: () => true
  }
  const deadline = START + left * 1000
  const get = id => (page.elements[id] ||= element(id))
  const later = (run, ms, every) => {
    page.timers.push({ id: ++page.started, at: page.now + Math.max(0, ms || 0), run, every })
    return page.started
  }
  const cancel = id => page.timers.filter(timer => timer.id === id).forEach(timer => { timer.run = null })
  const units = ['1', '2'].map(id => ({ dataset: { id, qid: id, kind: 'text' }, value: '', closest: () => null, matches: () => false }))
  const store = new Map(Object.entries(here).map(([key, value]) => [key, JSON.stringify(value)]))
  const context = {
    submit_url: '/submit', receipt_url: '/receipt', draft_url: '/draft', next_url: '/process', exit_url: '/process',
    section: kind, section_label: kind, now: new Date(START).toISOString(), started_at: new Date(START).toISOString(),
    deadline_at: new Date(deadline).toISOString()
  }

  const given = () => JSON.stringify(Object.entries(page.kept).filter(([, value]) => value).sort())

  // What the real one does, see test_mock_exam_arrivals.py and test_question_type_drafts.py.
  function serve({ url, method, body }) {
    const late = page.now >= deadline
    if (url === '/submit') {
      page.handedIn ||= late ? page.kept : body.answers || body
      return [200, { ok: true, next_url: '/next' }]
    }
    const known = task ? { version: given(), writer: null } : {}
    if (method === 'GET') return [200, { ok: true, answers: page.kept, submitted: Boolean(page.handedIn), ...known }]
    if (late || page.handedIn) {
      page.handedIn ||= page.kept
      return [409, { ok: false, error: 'time_expired', submitted: true, next_url: '/next' }]
    }
    const older = page.order[body.browser] > body.save
    if (task && body.page && (older || (body.base !== given() && body.page !== page.from))) {
      return [409, { ok: false, error: 'draft_changed', superseded: older, answers: { ...page.kept }, ...known }]
    }
    if (!older) {
      page.order[body.browser] = body.save
      page.kept = body.answers || body
      page.from = body.page
    }
    return [200, { ok: true, ...(task && { version: given() }) }]
  }

  function fetch(url, { method = 'GET', body, signal, cache } = {}) {
    return new Promise((resolve, reject) => {
      const request = { url, method, body: body && JSON.parse(body), cache, left: deadline - page.now, reject }
      request.reply = (status = 200, data = { ok: status < 400 }) => {
        request.done = true
        resolve({ ok: status < 400, status, json: async () => data })
      }
      signal?.addEventListener('abort', () => {
        request.done = request.stopped = true
        reject(new Error('aborted'))
      }, { once: true })
      page.requests.push(request)
      if (page.hold(request)) return
      later(() => {
        const answer = serve(request)
        request.deliver = () => request.reply(...answer)
        if (!page.mute(request)) later(request.deliver, page.lag)
      }, page.lag)
    })
  }

  const events = {}, turned = []
  const sandbox = {
    document: {
      getElementById: get, querySelectorAll: selector => selector === '.answer-unit' ? units : [],
      querySelector: () => null, visibilityState: 'visible', activeElement: null,
      addEventListener: (name, run) => { if (name === 'visibilitychange') turned.push(run) }
    },
    addEventListener: (name, run) => { events[name] = run }, scrollTo() {}, AbortController, console, URL, URLSearchParams,
    MutationObserver: class { constructor(changed) { this.changed = changed } observe(node) { node.watchers.push(this.changed) } },
    location: {
      origin: 'https://example.test', pathname: `/exam/1/session/t/${kind}`, search: '', hash: '',
      assign: url => { page.gone = url }, replace: url => { page.gone = url }
    },
    localStorage: {
      getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: key => store.delete(key)
    },
    Date: class extends Date { static now() { return page.now } }, performance: { now: () => page.now - START },
    setTimeout: later, clearTimeout: cancel, setInterval: (run, ms) => later(run, ms, ms), clearInterval: cancel,
    confirm: () => page.ask(), fetch, navigator: {}, sessionStorage: { getItem: () => null, setItem() {} },
    history: { state: {}, replaceState() {}, pushState() {} },
    examContext: context, practiceContext: task, persistenceContext: context, isMockExamReview: false, rawTestData: {},
    practiceRedo: { skipRestore: () => false, suppressDraftWrites: () => false }, historyAttemptId: '', resultMode: false,
    examDraftStorageKey: 'exam', storageKey: 'exam', noteStorageKey: 'notes', flagStorageKey: 'flags', latestResults: [],
    testData: { passages: [{ id: 'p1' }] }, currentPassageId: 'p1', renderPassage() {}, answers: {}, startedAt: START,
    allQuestions: () => units.map(unit => ({ id: unit.dataset.id })), unitValue: unit => unit.value, splitLetters: () => [],
    refreshAnsweredCount() {}, syncQuestionNav() {}, updateSummary() {}, test: { sections: [{}] }, activeSectionIndex: 0,
    practiceStartedAt: START, __simulationAudioComplete: true, practiceShellController: null
  }
  sandbox.window = sandbox
  sandbox.PracticeShell = {
    numbering: () => shell.numbering(sandbox),
    init: options => { page.shell = shell.init(options, sandbox); return page.shell },
    serverDraft: options => shell.serverDraft(options, sandbox)
  }
  vm.createContext(sandbox)
  const [name, parts] = PAGES[kind]
  // Neither an exam nor a timed student task is a staff preview.
  const source = template(read(`templates/${name}`))
    .replace("{% if staff_preview %}\n  noSaveNotice: '只读预览',{% endif %}", '')
  const run = text => vm.runInContext(text.replace(/\{\{[^}]*\}\}/g, ''), sandbox)
  get('examSavedIndicator').textContent = source.match(/id="examSavedIndicator">([^<]*)</)[1]
  for (const [first, after] of parts) {
    const from = source.indexOf(first), to = source.indexOf(after, from)
    if (from < 0 || to < 0) throw Error(`${name}: ${from < 0 ? first : after}`)
    run(source.slice(from, to))
  }
  for (const file of ['mock_exam_clock.js', 'mock_exam_hand_in.js']) run(read(`static/js/${file}`))
  sandbox.examNow = sandbox.MockExamClock.create({ now: context.now, url: context.receipt_url }, sandbox).now
  const script = [...source.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(found => found[1]).find(text => text.includes('window.EXAM_CONTEXT'))
  run(script.replace('{{ exam_context|tojson }}', JSON.stringify(context)).replace('{{ draft_url|tojson }}', '"/draft"'))

  return Object.assign(page, {
    store, settled, close: () => events.pagehide(), finish: () => get('examFinishBtn').fire('click'), label: () => get('examSavedIndicator').textContent,
    looksSaved: () => !get('examSavedIndicator').classes.has('is-open'),
    // The student comes back to the page from somewhere else.
    front: () => turned.forEach(run => run()),
    left: () => deadline - page.now, saves: () => page.requests.filter(one => one.url === '/draft' && one.method !== 'GET'),
    // What the page would hand in now.
    answers: () => kind === 'writing' ? { essay_task1: get('essayTask1').value, essay_task2: get('essayTask2').value }
      : kind === 'reading' ? { ...sandbox.answers } : sandbox.answerSnapshot(),
    edit(id, value) {
      if (kind === 'writing') {
        get('essayTask' + id).value = value
        return get('essayTask' + id).fire('input')
      }
      const unit = units[id - 1]
      unit.value = value
      return kind === 'reading' ? sandbox.handleAnswerChange({ target: unit }) : sandbox.saveAnswers()
    },
    // ``look`` is called after every step.
    async pass(seconds, look = () => {}) {
      await settled()
      for (const end = page.now + Math.round(seconds * 1000); page.now < end;) {
        page.now += STEP
        for (const timer of [...page.timers].sort((a, b) => a.at - b.at)) {
          if (!timer.run || timer.at > page.now) continue
          const run = timer.run
          if (timer.every) timer.at += timer.every
          else timer.run = null
          run()
          await settled()
        }
        page.timers = page.timers.filter(timer => timer.run)
        look()
      }
    }
  })
}

module.exports = { open }
