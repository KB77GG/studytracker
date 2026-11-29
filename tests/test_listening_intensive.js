const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')

const intensive = require('../static/js/listening_intensive.js')
const clipPlayer = require('../static/js/listening_clip_player.js')

const TEMPLATE = fs.readFileSync(path.resolve(__dirname, '../templates/listening/jijing_part.html'), 'utf8')
const SPRINT = fs.readFileSync(path.resolve(__dirname, '../templates/practice/exam_sprint.html'), 'utf8')
const SOURCE = fs.readFileSync(path.resolve(__dirname, '../static/js/listening_intensive.js'), 'utf8')

class FakeAudio {
  constructor () {
    this.currentTime = 0
    this.duration = 120
    this.readyState = 1
    this.paused = true
    this.playbackRate = 1
    this.listeners = new Map()
    this.pauseCount = 0
    this.playCount = 0
  }

  addEventListener (name, callback, options = {}) {
    const rows = this.listeners.get(name) || []
    rows.push({ callback, once: Boolean(options.once) })
    this.listeners.set(name, rows)
  }

  dispatch (name) {
    const rows = [...(this.listeners.get(name) || [])]
    this.listeners.set(name, rows.filter(row => !row.once))
    rows.forEach(row => row.callback())
  }

  pause () { this.pauseCount += 1; this.paused = true; this.dispatch('pause') }
  play () { this.playCount += 1; this.paused = false; return Promise.resolve() }
}

function fakeTimers () {
  const pending = new Map()
  let id = 0
  return {
    pending,
    set (callback, delay) { id += 1; pending.set(id, { callback, delay }); return id },
    clear (handle) { pending.delete(handle) },
    fire () {
      const rows = [...pending.entries()]
      pending.clear()
      rows.forEach(([, row]) => row.callback())
      return rows.map(([, row]) => row.delay)
    }
  }
}

test('millisecond fields convert explicitly: 0, 500, 1000 and 1500 ms', () => {
  assert.deepEqual([0, 500, 1000, 1500].map(intensive.secondsFromMs), [0, 0.5, 1, 1.5])
  const rows = intensive.fromPageContent([
    { en_text: 'A', start_time: 0, end_time: 500 },
    { en_text: 'B', start_time: 500, end_time: 1000 },
    { en_text: 'C', start_time: 1000, end_time: 1500 }
  ])
  assert.deepEqual(rows.map(r => [r.start, r.end, r.valid]), [[0, 0.5, true], [0.5, 1, true], [1, 1.5, true]])
  assert.doesNotMatch(TEMPLATE, /n > 1000 \? n \/ 1000 : n/)
  assert.match(TEMPLATE, /ListeningIntensive\.secondsFromMs\(value \|\| 0\)/)
})

test('reversed, overlapping-backwards, empty and non-finite rows are marked invalid', () => {
  const rows = intensive.normalizeSentences([
    { text: 'ok', start: 1, end: 2 },
    { text: 'reversed', start: 5, end: 4 },
    { text: 'backwards', start: 0.2, end: 0.9 },
    { text: '', start: 3, end: 4 },
    { text: 'nan', start: 'x', end: 4 },
    { text: 'fine', start: 2.1, end: 3 }
  ])
  assert.deepEqual(rows.map(r => r.valid), [true, false, false, false, false, true])
})

test('playback window pads into silence only, never into a neighbouring sentence', () => {
  const rows = intensive.normalizeSentences([
    { text: 'a', start: 1, end: 2 },
    { text: 'b', start: 2, end: 3 },
    { text: 'c', start: 4, end: 5 }
  ])
  assert.deepEqual(intensive.playbackWindow(rows, 0), { start: 0.92, end: 2 })
  assert.deepEqual(intensive.playbackWindow(rows, 1), { start: 2, end: 3.25 })
  assert.deepEqual(intensive.playbackWindow(rows, 2), { start: 3.92, end: 5.25 })
  assert.equal(intensive.playbackWindow(intensive.normalizeSentences([{ text: 'x', start: 2, end: 1 }]), 0), null)
  // Chromium may report a few hundredths less than the frame count: the pad
  // after a final sentence clipped to the audio end must not exceed it.
  const last = intensive.normalizeSentences([{ text: 'end', start: 427.88, end: 430.056 }])
  assert.deepEqual(intensive.playbackWindow(last, 0, 430.010354), { start: 427.8, end: 430.056 })
  assert.deepEqual(intensive.playbackWindow(rows, 2, 5.1), { start: 3.92, end: 5.1 })
})

test('draft keys isolate identity scope, task and content version', () => {
  const base = { scope: 'abc', taskId: '', targetId: 'ninefen_1_aaaaaaaaaaaa_p1', version: 'v1' }
  const keys = new Set([
    intensive.draftKey(base),
    intensive.draftKey({ ...base, scope: 'def' }),
    intensive.draftKey({ ...base, taskId: '42' }),
    intensive.draftKey({ ...base, version: 'v2' }),
    intensive.draftKey({ ...base, targetId: 'xiahuar_017_p1' })
  ])
  assert.equal(keys.size, 5)
  assert.match(intensive.draftKey({ ...base, taskId: '4"2<x>' }), /task-42x/)
})

test('drafts restore only sane fields and fall back on corruption', () => {
  const raw = JSON.stringify({ v: 1, current: 2, inputs: { 0: 'hello', 9: 'out of range', x: 'bad' }, revealed: [0, 1, 7], rate: 1.25 })
  assert.deepEqual(intensive.parseDraft(raw, 3), { current: 2, inputs: { 0: 'hello' }, revealed: [0, 1], rate: 1.25 })
  assert.deepEqual(intensive.parseDraft('{oops', 3), { current: 0, inputs: {}, revealed: [], rate: 1 })
  assert.deepEqual(intensive.parseDraft(JSON.stringify({ v: 1, current: 9, rate: 3 }), 3).current, 0)
  assert.equal(intensive.parseDraft(JSON.stringify({ v: 1, rate: 3 }), 3).rate, 1)
})

test('storage failures are reported instead of throwing', () => {
  const broken = { getItem () { throw new Error('denied') }, setItem () { throw new Error('quota') } }
  const store = intensive.safeStore(broken)
  assert.deepEqual(store.load('k'), { ok: false, value: null })
  assert.equal(store.save('k', 'v').ok, false)
  assert.equal(intensive.safeStore(null).save('k', 'v').ok, false)
})

test('word comparison credits heard words in order', () => {
  const result = intensive.compareWords("It's open from nine to five.", 'its open nine five')
  assert.equal(result.total, 6)
  assert.equal(result.matched, 3)
  assert.deepEqual(result.tokens.map(t => t.heard), [false, true, false, true, false, true])
})

test('strict windows report errors instead of silently playing another window', () => {
  const audio = new FakeAudio()
  audio.duration = 30
  const statuses = []
  const invalid = []
  const player = clipPlayer.create({ audio, onStatus: (m, t) => statuses.push([m, t]), timers: fakeTimers() })
  player.playWindow({ sectionIndex: 0, start: 40, end: 45, strict: true, onInvalid: r => invalid.push(r) })
  player.playWindow({ sectionIndex: 0, start: 5, end: 6, expectedDuration: 60, strict: true, onInvalid: r => invalid.push(r) })
  assert.deepEqual(invalid, ['window_out_of_range', 'audio_version_mismatch'])
  assert.equal(audio.playCount, 0)
  assert.equal(audio.currentTime, 0)
  assert.ok(statuses.every(([, tone]) => tone === 'error'))
  // Tolerance is explicit: a 0.9 s difference is accepted at tolerance 1.0.
  player.playWindow({ sectionIndex: 0, start: 5, end: 6, expectedDuration: 30.9, tolerance: 1.0, strict: true })
  assert.equal(audio.playCount, 1)
})

test('a timer stops at the sentence end, adjusted for playback rate', () => {
  const audio = new FakeAudio()
  const timers = fakeTimers()
  const player = clipPlayer.create({ audio, timers })
  audio.playbackRate = 0.5
  player.playWindow({ sectionIndex: 0, start: 10, end: 12, strict: true })
  audio.dispatch('playing')
  const [delay] = [...timers.pending.values()].map(row => row.delay)
  assert.equal(delay, 3985)
  audio.currentTime = 11.99
  timers.fire()
  assert.equal(player.state().boundary, null)
  assert.ok(audio.paused)
})

test('rapid sentence switching cancels the previous window and its timer', () => {
  const audio = new FakeAudio()
  audio.readyState = 0
  const timers = fakeTimers()
  const player = clipPlayer.create({ audio, timers })
  player.playWindow({ sectionIndex: 0, start: 10, end: 12, strict: true })
  player.playWindow({ sectionIndex: 0, start: 20, end: 22, strict: true })
  audio.readyState = 1
  audio.dispatch('loadedmetadata')
  assert.equal(audio.currentTime, 20)
  assert.equal(audio.playCount, 1)
  audio.dispatch('playing')
  player.cancel()
  assert.equal(timers.pending.size, 0)
  assert.equal(player.state().boundary, null)
})

test('a learner seeking far outside the sentence takes over playback', () => {
  const audio = new FakeAudio()
  const player = clipPlayer.create({ audio, timers: fakeTimers() })
  player.playWindow({ sectionIndex: 0, start: 10, end: 12, strict: true })
  audio.currentTime = 60
  audio.dispatch('seeked')
  assert.equal(player.state().boundary, null)
})

test('the page mounts the intensive module, cancels on tab/page exit and supports ?view=intensive', () => {
  assert.match(TEMPLATE, /js\/listening_clip_player\.js/)
  assert.match(TEMPLATE, /js\/listening_intensive\.js/)
  assert.match(TEMPLATE, /ListeningIntensive\.mount\(\{/)
  assert.match(TEMPLATE, /intensiveController\?\.deactivate\(\)/)
  assert.match(TEMPLATE, /addEventListener\('pagehide'/)
  assert.match(TEMPLATE, /pageParams\.get\('view'\) === 'intensive'/)
  assert.match(TEMPLATE, /intensiveController\?\.cancelPlayback\(\);/)
  // The old dictation renderer that only seeked to start is gone.
  assert.doesNotMatch(TEMPLATE, /onclick="seekTo\(\$\{Number\(row\.start_time \|\| 0\)\}\)">播放/)
})

test('intensive input is local-only: no network, scoring or task calls', () => {
  assert.doesNotMatch(SOURCE, /fetch\(|XMLHttpRequest|sendBeacon|\/api\//)
  assert.doesNotMatch(SOURCE, /listening_jijing_answers_/)
})

test('the sprint list shows a separate 精听 entry only for verified items', () => {
  assert.match(SPRINT, /\{% if item\.intensive_url %\}/)
  assert.match(SPRINT, /data-intensive-entry/)
  assert.match(SPRINT, /view\.intensive_ready_count/)
})

// A minimal element stub: enough to run mount() without a browser so a missing
// global (the bug real Chromium caught) or wiring regression fails in CI.
function stubDom () {
  const nodes = new Map()
  const handlers = {}
  function element (selector) {
    if (!nodes.has(selector)) {
      nodes.set(selector, {
        selector,
        textContent: '',
        innerHTML: '',
        value: '',
        hidden: false,
        disabled: false,
        dataset: { intensiveAct: (selector.match(/data-intensive-act="([^"]+)"/) || [])[1] },
        tagName: selector.includes('rate') ? 'SELECT' : 'BUTTON',
        attributes: {},
        setAttribute (name, value) { this.attributes[name] = value },
        addEventListener (name, callback) { handlers[`${selector}:${name}`] = callback },
        closest (query) { return query === '[data-intensive-act]' || query === selector ? this : null }
      })
    }
    return nodes.get(selector)
  }
  const container = {
    innerHTML: '',
    querySelector: element,
    addEventListener (name, callback) { handlers[`container:${name}`] = callback }
  }
  return { container, element, handlers }
}

function fakePlayer () {
  const calls = []
  return {
    calls,
    create: () => ({
      playWindow: options => calls.push(['play', options]),
      cancel: options => calls.push(['cancel', options])
    })
  }
}

test('mount wires play, next, input and exit without any browser global', async () => {
  const dom = stubDom()
  const audio = new FakeAudio()
  const storage = new Map()
  const player = fakePlayer()
  const controller = intensive.mount({
    root: dom.container,
    audio,
    data: {
      status: 'ready',
      version: 'abc123',
      timing_source: 'official_sentences',
      duration: 120,
      sentences: [{ text: 'One.', start: 1, end: 2 }, { text: 'Two.', start: 3, end: 4 }]
    },
    clipPlayer: player,
    storage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
    scope: 's1',
    targetId: 'ninefen_1_aaaaaaaaaaaa_p1'
  })
  const click = node => dom.handlers['container:click']({ target: node })
  click(dom.element('[data-intensive-act="play"]'))
  const play = player.calls.find(([kind]) => kind === 'play')[1]
  assert.equal(play.strict, true)
  assert.deepEqual([play.start, play.end, play.expectedDuration], [0.92, 2.25, 120])
  click(dom.element('[data-intensive-act="next"]'))
  assert.equal(controller.state().current, 1)
  assert.equal(player.calls.at(-1)[1].start, 2.92)
  dom.element('[data-intensive-input]').value = 'two'
  dom.handlers['[data-intensive-input]:input']()
  audio.playbackRate = 0.75
  controller.deactivate()
  assert.deepEqual(player.calls.at(-1), ['cancel', { pauseAudio: true }])
  assert.equal(audio.playbackRate, 1)
  const saved = JSON.parse(storage.get(controller.state().key))
  assert.deepEqual([saved.current, saved.inputs[1]], [1, 'two'])
  assert.equal(dom.element('[data-intensive-position]').textContent, '第 2 / 2 句')
})

test('mount shows an explicit unavailable state instead of guessing windows', () => {
  const dom = stubDom()
  const controller = intensive.mount({
    root: dom.container,
    audio: new FakeAudio(),
    data: { status: 'unavailable', message: '本篇逐句精听数据暂未生成' }
  })
  assert.match(dom.container.innerHTML, /暂不能逐句精听/)
  assert.match(dom.container.innerHTML, /本篇逐句精听数据暂未生成/)
  assert.equal(controller.state().available, false)
})
