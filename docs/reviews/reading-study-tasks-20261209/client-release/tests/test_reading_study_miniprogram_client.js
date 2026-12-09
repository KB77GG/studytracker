const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const ROOT = path.resolve(__dirname, '..')
const studyUrl = 'https://studytracker.xin/reading/study/synthetic?task_id=7&token=synthetic%2Btoken'
const rawTask = (extra = {}) => ({ id: 7, task_name: '合成精读', module: '雅思-阅读-精读', planned_minutes: 30, status: 'pending', read_only: false,
  web_practice: { kind: 'reading_study', url: studyUrl }, reading_url: studyUrl, ...extra })

function loadPage(kind, response) {
  let definition
  const calls = { requests: [], navigation: [], toast: [] }
  const app = { globalData: { guestMode: false, activeTimer: null, userInfo: null, baseUrl: 'https://studytracker.xin' } }
  const wx = {
    getStorageSync: () => null, removeStorageSync() {}, setStorageSync() {},
    showLoading() {}, hideLoading() {}, showModal: () => { throw new Error('Generic submission must not open') },
    showToast: payload => calls.toast.push(payload),
    navigateTo: payload => calls.navigation.push(payload), redirectTo: payload => calls.navigation.push(payload),
    getRecorderManager: () => ({}), createInnerAudioContext: () => ({}),
  }
  const sandbox = { console, Date, clearInterval, setInterval, wx, getApp: () => app, Page: value => { definition = value },
    require: requestPath => {
      if (requestPath.endsWith('utils/request.js')) return { request: async (url, options) => { calls.requests.push({ url, options }); return response } }
      if (requestPath.endsWith('utils/subscribe.js')) return { getSubscribeSummary: async () => ({}), requestTemplateSubscribe: async () => ({}) }
      if (requestPath.endsWith('utils/demo-data.js')) return { buildStudentTasks: () => [] }
      if (requestPath.endsWith('utils/page-load.js')) return require('../miniprogram/utils/page-load.js')
      throw new Error('Unexpected require: ' + requestPath)
    },
  }
  const filename = path.join(ROOT, 'miniprogram/pages/student', kind, 'index.js')
  vm.runInNewContext(fs.readFileSync(filename, 'utf8'), sandbox, { filename })
  const page = { ...definition, data: JSON.parse(JSON.stringify(definition.data)) }
  Object.assign(page.data, { taskId: 7, currentDate: '2026-12-09', todayStr: '2026-12-09', isGuest: false })
  page.setData = function (next, callback) { Object.assign(this.data, next); if (callback) callback() }
  return { page, calls }
}

function assertWebview(navigation) {
  assert.equal(navigation.length, 1)
  const prefix = '/pages/student/webview/index?url='
  assert.ok(navigation[0].url.startsWith(prefix))
  assert.equal(decodeURIComponent(navigation[0].url.slice(prefix.length)), studyUrl)
}

test('home opens assigned study in the webview before date or completion routing', async () => {
  for (const fields of [{}, { status: 'completed', read_only: true }, { read_only: true, task_date_state: 'future' }, { read_only: true, task_date_state: 'expired' }]) {
    const { page, calls } = loadPage('home', {})
    page.applyTaskData([rawTask(fields)])
    page.goToTaskDetail({ currentTarget: { dataset: { id: 7 } } })
    assertWebview(calls.navigation)
    assert.equal(page.data.tasks[0].isReadingStudy, true)
    calls.navigation.length = 0
    await page.startTimer({ currentTarget: { dataset: { id: 7 } } })
    assertWebview(calls.navigation)
    assert.equal(calls.requests.length, 0, 'no generic timer or submit request')
  }
})

test('task detail keeps a study entry in writable and all read-only states', async () => {
  for (const fields of [{}, { status: 'completed', read_only: true }, { read_only: true, status_label: '未到任务日期' }, { read_only: true, status_label: '已截止' }]) {
    const { page, calls } = loadPage('task', { ok: true, task: rawTask(fields) })
    await page.fetchTaskDetail()
    assert.equal(page.data.isReadingStudy, true)
    assert.equal(page.data.showAudio, false)
    assert.equal(page.data.readingStudyUrl, studyUrl)
    page.openReadingStudy()
    assertWebview(calls.navigation)
    calls.navigation.length = 0
    await page.submitTask()
    assertWebview(calls.navigation)
    assert.equal(calls.requests.length, 1, 'generic submit is intercepted without a write')
    page.onShow()
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(calls.requests.length, 2, 'returning from webview refreshes completion')
  }
})

test('missing study links stay managed and cannot fall through to ordinary submission', async () => {
  const task = rawTask({ web_practice: { kind: 'reading_study', url: null }, reading_url: null })
  const home = loadPage('home', {})
  home.page.applyTaskData([task])
  home.page.goToTaskDetail({ currentTarget: { dataset: { id: 7 } } })
  assert.equal(home.calls.navigation.length, 0)
  assert.equal(home.calls.toast.length, 1)
  const detail = loadPage('task', { ok: true, task })
  await detail.page.fetchTaskDetail()
  await detail.page.submitTask()
  assert.equal(detail.calls.navigation.length, 0)
  assert.equal(detail.calls.requests.length, 1)
  assert.equal(detail.calls.toast.length, 1)
})

test('writing and question-type tasks retain their existing generic detail route', async () => {
  for (const kind of ['writing_practice', 'question_type_practice']) {
    const task = rawTask({ web_practice: { kind, url: 'https://studytracker.xin/other' }, reading_url: null })
    const home = loadPage('home', {})
    home.page.applyTaskData([task])
    home.page.goToTaskDetail({ currentTarget: { dataset: { id: 7 } } })
    assert.equal(home.page.data.tasks[0].isReadingStudy, false)
    assert.equal(home.calls.navigation[0].url, '/pages/student/task/index?id=7')
    const detail = loadPage('task', { ok: true, task })
    await detail.page.fetchTaskDetail()
    assert.equal(detail.page.data.isReadingStudy, false)
    assert.equal(detail.calls.navigation.length, 0)
  }
})

test('templates retain review buttons while hiding generic study submissions', () => {
  const template = fs.readFileSync(path.join(ROOT, 'miniprogram/pages/student/task/index.wxml'), 'utf8')
  assert.match(template, /bindtap="openReadingStudy"/)
  assert.match(template, /wx:if="{{!task.web_practice && !task.read_only && task.status !== 'submitted' && task.status !== 'completed'}}"/)
  assert.equal((template.match(/class="upload-section" wx:if="{{!task.web_practice}}"/g) || []).length, 2)
})
