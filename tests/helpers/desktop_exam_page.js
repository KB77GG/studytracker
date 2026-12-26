'use strict'

/* The reading section of a desktop exam: static/js/desktop_exam.js as it is, on a clock and a
   network which the test controls. Time passes in steps of 50 ms. */

const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const source = fs.readFileSync(path.join(__dirname, '../../static/js/desktop_exam.js'), 'utf8')
const settled = () => new Promise(resolve => setImmediate(resolve))
const STEP = 50
const START = Date.parse('2026-12-23T00:00:00Z')
const GUARD = { mode: 'enforce', max_leaves: 3, max_hidden_seconds: 60, leave_count: 0 }

function element() {
  let text = ''
  const node = {
    hidden: true, inert: false, disabled: false, children: [], dataset: {}, classes: new Set(),
    get textContent() { return text },
    set textContent(value) { text = String(value) },
    classList: { toggle: (name, on) => { node.classes[on ? 'add' : 'delete'](name) }, add() {}, remove() {} },
    addEventListener() {}, setAttribute() {}, removeAttribute() {}, hasAttribute: () => false, append() {},
    replaceChildren() {}, querySelectorAll: () => [], pause() {}, load() {}, close() { node.open = false },
    showModal() { node.open = true }
  }
  return node
}

/* ``left``: seconds until the deadline. ``kept``: the draft on the server. ``lag``: ms for each way.
   A request which ``hold`` picks waits for its ``reply``. One which ``mute`` picks reaches the
   server, and only the answer waits, for its ``deliver``. ``running: false``: the clock has not
   started. Then ``stopped`` says whether the teacher has stopped the exam, and ``watch`` whether
   the page asks the server for news. */
function open({
  left = 60, kept = { 1: 'FALSE', 2: '' }, lag = 20, hold = () => false, mute = () => false,
  running = true, stopped = false, watch = false
} = {}) {
  const page = {
    now: START, timers: [], started: 0, requests: [], elements: {}, kept, lag, hold, mute, order: {}, over: false,
    away: false, locked: false, refusal: '', loads: 0, stopped
  }
  const deadline = START + left * 1000
  const get = id => (page.elements[id] ||= element())
  const later = (run, ms, every) => {
    page.timers.push({ id: ++page.started, at: page.now + Math.max(0, ms || 0), run, every })
    return page.started
  }
  const cancel = id => page.timers.filter(timer => timer.id === id).forEach(timer => { timer.run = null })
  const stamp = ms => new Date(ms).toISOString()
  const guard = () => ({ ...GUARD, is_locked: page.locked, locked_reason: '' })

  // What the real one does, see tests/test_desktop_exam_last_seconds.py.
  function serve({ action, body }) {
    if (!running) {
      if (page.stopped) return [409, { ok: false, error: 'exam_inactive' }]
      if (action !== 'prepare') return [409, { ok: false, error: 'not_started' }]
      return [200, { ok: true, server: stamp(page.now), started: null, deadline: null, guard: guard(), proof: 'proof' }]
    }
    if (page.over || page.now >= deadline) {
      page.over = true
      return [200, { ok: true, next: 'finished', auto: true }]
    }
    const info = {
      server: stamp(page.now), started: stamp(START - 60000), deadline: stamp(deadline), guard: guard()
    }
    if (action === 'expire') return [409, { ok: false, error: 'not_expired', ...info }]
    if (page.refusal) return [409, { ok: false, error: page.refusal }]
    if (page.locked && action !== 'event') return [409, { ok: false, error: 'locked', ...info }]
    if (action === 'resume') return [200, { ok: true, ...info, units: [], durations: [], answers: { ...page.kept } }]
    if (action === 'save' || action === 'submit') {
      if (!(page.order[body.browser] > body.save)) {
        page.order[body.browser] = body.save
        page.kept = body.answers
      }
      if (action === 'submit') {
        page.over = true
        return [200, { ok: true, next: 'finished', auto: false }]
      }
      return [200, { ok: true, ...info, saved: stamp(page.now) }]
    }
    return [200, { ok: true, ...info }]
  }

  function fetch(url, { body, signal }) {
    return new Promise((resolve, reject) => {
      const request = { action: url.split('/').pop(), body: JSON.parse(body), left: deadline - page.now }
      request.reply = (status, data) => {
        if (request.done) return
        request.done = true
        resolve({ ok: status < 400, status, json: async () => data })
      }
      request.fail = () => {
        if (request.done) return
        request.done = true
        reject(new Error('offline'))
      }
      signal.addEventListener('abort', () => {
        request.stopped = !request.done
        request.fail()
      })
      page.requests.push(request)
      if (page.hold(request)) return
      later(() => {
        if (request.stopped) return // given up on the way
        const answer = serve(request)
        request.deliver = () => request.reply(...answer)
        if (!page.mute(request)) later(request.deliver, page.lag)
      }, page.lag)
    })
  }

  const store = new Map()
  const config = {
    section: 'reading', owner: 'owner', started: running ? stamp(START - 60000) : null, server: stamp(START),
    deadline: running ? stamp(deadline) : null, guard: guard(), clock: 0, mark: '', stopped, watch
  }
  const events = {}
  const sandbox = {
    document: { getElementById: get, body: { dataset: { exam: JSON.stringify(config) } }, createElement: element, hidden: false },
    location: { pathname: '/practice/desktop/exams/1', reload() { page.loads++ } },
    sessionStorage: {
      getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, value),
      removeItem: key => store.delete(key)
    },
    crypto: { randomUUID: () => `visit-${++page.started}` },
    Date: class extends Date { static now() { return page.now } },
    performance: { now: () => page.now - START },
    setTimeout: later, clearTimeout: cancel, setInterval: (run, ms) => later(run, ms, ms), clearInterval: cancel,
    AbortController, AbortSignal: { any: signals => AbortSignal.any(signals), timeout: ms => {
      const stop = new AbortController()
      later(() => stop.abort(), ms)
      return stop.signal
    } },
    addEventListener: (name, run) => { events[name] = run },
    dispatchEvent: () => false, // the app keeps the monitoring events
    Event: class {}, fetch, console,
    DesktopExamGuard: {
      watch: () => ({ away: () => page.away, update() {}, asleep: () => false }),
      gapDetector: () => () => {}, steadyClock: () => () => page.now
    },
    DesktopExamPaper: {
      render: (_units, _base, answers, onEdit) => Object.assign(page, { answers, onEdit })
    },
    SimulationAudio: {}
  }
  sandbox.window = sandbox
  vm.createContext(sandbox)
  vm.runInContext(source, sandbox)

  return Object.assign(page, {
    settled, left: () => deadline - page.now,
    label: () => get('save').textContent,
    looksSaved: () => get('save').textContent.startsWith('已保存'),
    notice: () => get('notice').textContent,
    saves: () => page.requests.filter(one => one.action === 'save'),
    edit(id, value) {
      page.answers[id] = value
      page.onEdit()
    },
    submit() {
      get('manual').onclick()
      get('submit').onclick()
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
