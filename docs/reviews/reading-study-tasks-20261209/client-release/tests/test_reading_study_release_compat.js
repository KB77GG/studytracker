const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const test = require('node:test')
const source = fs.readFileSync(path.join(__dirname, '../miniprogram/pages/student/task/index.js'), 'utf8')
const url = 'https://studytracker.xin/reading/study/synthetic?task_id=7&token=synthetic'
const task = { id: 7, status: 'pending', web_practice: { kind: 'reading_study', url } }

function fixture(request) {
  let definition
  const calls = { navigation: [], removed: [], cleared: [] }
  const app = { globalData: { baseUrl: 'https://studytracker.xin', activeTimer: null } }
  vm.runInNewContext(source, {
    console, Date, Promise, setInterval, clearInterval: id => calls.cleared.push(id),
    getApp: () => app, Page: value => { definition = value },
    require: name => name.endsWith('/request.js') ? { request } : require('../miniprogram/utils/page-load.js'),
    wx: { getRecorderManager: () => ({}), createInnerAudioContext: () => ({}),
      removeStorageSync: key => calls.removed.push(key), showToast() {},
      navigateTo: value => calls.navigation.push(value.url) },
  })
  const page = { ...definition, data: { ...definition.data, taskId: 7 } }
  page.setData = values => Object.assign(page.data, values)
  return { page, app, calls }
}

test('study entry preserves the fixed candidate timer cleanup and page loading gate', async () => {
  const { page, app, calls } = fixture(async () => ({ ok: true, task }))
  app.globalData.activeTimer = { taskId: 7, startTime: Date.now() }
  page.data.timerInterval = 77
  await page.fetchTaskDetail()
  assert.equal(page.data.taskLoaded, true)
  assert.equal(page.data.taskLoading, false)
  assert.equal(app.globalData.activeTimer, null)
  assert.ok(calls.removed.includes('activeTimer'))
  assert.ok(calls.cleared.includes(77))
  page.data.taskLoading = true
  page.openReadingStudy()
  assert.equal(calls.navigation.length, 0)
  page.data.taskLoading = false
  page.openReadingStudy()
  assert.equal(decodeURIComponent(calls.navigation[0].split('?url=')[1]), url)
})

test('failed study refresh retains the fixed candidate retry gate and blocks stale entry', async () => {
  let failure = false
  const { page, calls } = fixture(async () => {
    if (failure) throw { statusCode: 403 }
    return { ok: true, task }
  })
  await page.fetchTaskDetail()
  failure = true
  await page.fetchTaskDetail()
  assert.equal(page.data.taskLoaded, false)
  assert.match(page.data.taskLoadError, /暂时无法访问/)
  page.openReadingStudy()
  assert.equal(calls.navigation.length, 0)
  failure = false
  await page.retryTaskLoad()
  page.openReadingStudy()
  assert.equal(calls.navigation.length, 1)
})
