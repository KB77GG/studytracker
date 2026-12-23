// A page of the mini program is open while the same work is finished on the computer.
// The phone must say so and show the result. Trying the same request again can never succeed.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const ROOT = path.join(__dirname, '../miniprogram')

function open(name, data, replies) {
  const asked = [], modals = [], toasts = [], loaded = {}
  const load = file => {
    if (!loaded[file]) {
      const module = { exports: {} }
      vm.runInNewContext(fs.readFileSync(file, 'utf8'), { ...world, module }, { filename: file })
      loaded[file] = module.exports
    }
    return loaded[file]
  }
  const wx = new Proxy({
    getStorageSync: () => '',
    showModal: options => modals.push(options),
    showToast: ({ title }) => toasts.push(title),
    request: ({ url, method, success }) => {
      asked.push(method + ' ' + url.replace(/\?.*/, ''))
      assert.ok(replies.length, 'one request too many: ' + asked)
      const { status = 200, ...body } = replies.shift()
      setImmediate(() => success({ statusCode: status, data: body }))
    }
  }, { get: (target, key) => target[key] || (() => ({})) })
  let definition
  const world = {
    console: { warn() {}, error(...args) { throw args.at(-1) } }, Date, setTimeout, clearTimeout, setInterval() {}, clearInterval() {},
    wx, getApp: () => ({ globalData: { baseUrl: '', token: 't' } }), Page: value => { definition = value },
    require: file => load(path.join(ROOT, 'utils', path.basename(file)))
  }
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'pages/student', name, 'index.js'), 'utf8'), world)
  const page = { ...definition, data: { ...JSON.parse(JSON.stringify(definition.data)), ...data } }
  page.setData = function (next, done) { Object.assign(this.data, next); if (done) done.call(this) }
  page.playAudio = () => {}
  return { page, asked, modals, toasts, replies }
}
const settle = async () => { for (let i = 0; i < 12; i++) await new Promise(resolve => setImmediate(resolve)) }

// Reading and listening papers.
const PAPERS = [['reading', 'passages', 'selectPassage'], ['listening', 'sections', 'selectSection']]
function paper(kind, select, replies) {
  const opened = open(kind + '/cambridge', { taskId: 8, token: 't', roundId: 'mine', test: { id: 'paper' }, answers: { q1: 'mine' } }, replies)
  opened.page[select] = opened.page.initAudio = () => {}
  return opened
}
const latest = unit => ({ ok: true, test: { id: 'paper', [unit]: [] }, task: { id: 8, status: 'done' },
  submission: { attempt_count: 1, answers: { q1: 'theirs' }, results: [] } })

test('a paper which counts already is not called a failure to try again', async () => {
  for (const [kind, unit, select] of PAPERS) {
    for (const [error, reason] of [['stale_round', /其他设备交过卷/], ['round_conflict', /先收到的答案/], ['task_changed', /调整了这份作业/]]) {
      const { page, asked, modals } = paper(kind, select, [{ status: 409, error }, latest(unit)])
      await page.submitAnswers()
      assert.deepEqual(modals.map(modal => modal.title), ['本次没有提交'])
      assert.match(modals[0].content, reason)
      assert.doesNotMatch(modals[0].content, /重试/)
      modals[0].complete()
      await settle()
      assert.deepEqual(asked, [`POST /${kind}/test/paper/submit`, `GET /miniprogram/student/${kind}/cambridge/8`])
      assert.deepEqual([page.data.submitted, page.data.answers.q1, page.data.submission.attempt_count], [true, 'theirs', 1])
    }
  }
})

test('a paper which failed otherwise can be handed in again, with the answers in place', async () => {
  for (const [kind, , select] of PAPERS) {
    const { page, asked, modals } = paper(kind, select, [{ status: 500, error: 'server_error' }])
    await page.submitAnswers()
    assert.deepEqual([modals[0].title, modals[0].content], ['提交失败', '提交失败，请稍后重试。'])
    modals[0].complete()
    await settle()
    assert.deepEqual([asked.length, page.data.answers.q1], [1, 'mine'])
  }
})

test('a paper whose date has passed opens again to read', async () => {
  for (const [kind, unit, select] of PAPERS) {
    const { page, asked, modals } = paper(kind, select, [{ status: 403, error: 'task_expired', message: '已过期' }, latest(unit)])
    await page.submitAnswers()
    modals[0].complete()
    await settle()
    assert.equal(asked[1], `GET /miniprogram/student/${kind}/cambridge/8`)
  }
})

// Words of an assignment.
const TASK = '/miniprogram/student/tasks/8'
const words = replies => open('vocabulary-learning', { taskId: '8', loading: false, phase: 'active_recall', queueToken: 'q', inputValue: 'mine',
  currentQuestion: { word_id: 1, learning_question_id: 5, mode: 'zh_to_en' } }, replies)

test('words finished on the computer lead to the state of the assignment', async () => {
  for (const error of ['task_completed_read_only', 'task_expired']) {
    const { page, asked, toasts } = words([{ status: 403, error },
      { ok: true, task: { read_only: true, status_label: '已完成' } }])
    page.submitAnswer()
    await settle()
    assert.deepEqual(asked, ['POST /dictation/submit', 'GET ' + TASK])
    assert.deepEqual([page.data.readOnly, page.data.dateStatusText, page.data.loading], [true, '已完成', false])
    assert.deepEqual(toasts.filter(title => /重试/.test(title)), [])
  }
})

test('words answered to the end on the computer are finished here', async () => {
  const done = { ok: true, correct_count: 1, total_count: 2 }
  const { page, asked, toasts } = words([{ status: 409, error: 'task_already_completed' },
    { ok: true, queue_token: 'q', completed: true, familiarity: [], current_question: null }, done])
  page.submitAnswer()
  await settle()
  assert.deepEqual(asked, ['POST /dictation/submit', `GET ${TASK}/vocabulary-queue`, `POST ${TASK}/submit`])
  assert.deepEqual([page.data.finished, page.data.result.correct_count], [true, 1])
  assert.deepEqual(toasts.filter(title => /重试/.test(title)), [])
})

test('words whose request got lost can be sent again', async () => {
  const { page, asked, toasts } = words([{ status: 500, error: 'server_error' }])
  page.submitAnswer()
  await settle()
  assert.deepEqual([asked.length, toasts, page.data.inputValue], [1, ['提交失败，请重试'], 'mine'])
})

// The daily review.
const REVIEW = '/miniprogram/student/vocabulary-review/'
const item = (id, answer) => ({ review_item_id: id, word_id: id, mode: 'zh_to_en', dimension: 'form_recall',
  ...(answer ? { first_attempt_id: 'computer', first_is_correct: true, first_answer: answer, revealed_answer: answer } : {}) })
const review = (items, replies) => {
  const opened = open('vocabulary-review', { loading: false, sessionId: 3, sessionToken: 's', queueToken: 'q', items, inputValue: 'mine',
    currentItem: items[0] }, replies)
  opened.page.returnTaskId = ''
  return opened
}

test('a review which went on elsewhere continues at the next open word', async () => {
  const answered = { status: 409, error: 'review_item_already_answered' }
  const batch = (...items) => ({ ok: true, session_id: 3, session_token: 's', queue_token: 'q', items })
  const { page, asked, toasts } = review([item(1), item(2), item(3)], [answered, batch(item(1, 'theirs'), item(2), item(3)),
    answered, batch(item(1, 'theirs'), item(2, 'theirs'), item(3))])
  for (const next of [1, 2]) {  // and once more: both devices are in use
    page.setData({ inputValue: 'mine' })
    page.submitAnswer()
    await settle()
    assert.deepEqual([page.data.currentIndex, page.data.showResult, page.data.submitting], [next, false, false])
  }
  assert.deepEqual(asked, [1, 2].flatMap(() => [`POST ${REVIEW}sessions/3/answers`, `GET ${REVIEW}today`]))
  assert.deepEqual(toasts, ['复习进度已在其他设备更新', '复习进度已在其他设备更新'])
})

test('a review which ended elsewhere shows that nothing is left', async () => {
  for (const [act, error] of [['submitAnswer', 'review_session_not_active'], ['settle', 'review_queue_changed']]) {
    const { page, asked, toasts } = review([item(1)], [{ status: 409, error }, { ok: true, empty: true, items: [] }])
    page[act]()
    await settle()
    assert.deepEqual([asked.length, asked[1], page.data.empty], [2, `GET ${REVIEW}today`, true])
    assert.deepEqual(toasts, ['复习进度已在其他设备更新'])
  }
})

test('a review never asks round in circles', async () => {
  const same = { ok: true, session_id: 3, session_token: 's', queue_token: 'q', items: [item(1, 'theirs')] }
  const refused = { status: 409, error: 'review_queue_changed' }
  const { page, asked, toasts } = review([item(1, 'theirs')], [refused, same, refused])
  page.settle()
  await settle()
  assert.equal(asked.length, 3)
  assert.deepEqual([toasts.at(-1), page.data.settling], ['结算失败，请重试', false])
})

test('a review whose request got lost can be sent again', async () => {
  for (const error of ['server_error', 'review_answer_in_progress']) {
    const { page, asked, toasts } = review([item(1)], [{ status: 409, error }])
    page.submitAnswer()
    await settle()
    assert.deepEqual([asked.length, toasts, page.data.inputValue], [1, ['提交失败，请重试'], 'mine'])
  }
})
