const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const ROOT = path.resolve(__dirname, '..')
const pagePath = path.join(ROOT, 'miniprogram/pages/parent/task-detail/index')
const markup = fs.readFileSync(pagePath + '.wxml', 'utf8')
const plain = value => JSON.parse(JSON.stringify(value))

function loadPage(detail) {
  let definition
  const requests = []
  vm.runInNewContext(fs.readFileSync(pagePath + '.js', 'utf8'), {
    console,
    getApp: () => ({ globalData: { baseUrl: 'https://example.test' } }),
    wx: { stopPullDownRefresh() {} },
    Page: config => { definition = config },
    require: filename => filename.endsWith('/request.js')
      ? { request: async url => { requests.push(url); return { ok: true, detail } } }
      : {},
  })
  const page = { ...definition, data: { ...plain(definition.data), taskId: 7 } }
  page.setData = patch => Object.assign(page.data, patch)
  return { page, requests }
}

function textFor(className, detail) {
  const scope = className === 'section-title' ? markup.slice(markup.indexOf('<view class="section-heading"')) : markup
  const content = scope.match(new RegExp('<text class="' + className + '">([\\s\\S]*?)</text>'))[1]
  return content.replace(/{{(.*?)}}/g, (_match, expression) => vm.runInNewContext(expression, { detail }))
}

test('parent report separates submitted, unsubmitted and analysis-only sentences', async () => {
  const { page, requests } = loadPage({
    kind: 'reading_study', accuracy: 75, accuracy_label: '首次标注得分',
    summary: { assigned_total: 3, attempted_total: 1, pending_total: 2, skipped_total: 1, correct_total: 0, wrong_total: 0 },
    items: [{ id: 'one', result_status: 'submitted' }, { id: 'two', result_status: 'unanswered' }, { id: 'three', result_status: 'unanswered' }],
  })
  await page.fetchDetail()
  assert.deepEqual(requests, ['/miniprogram/parent/tasks/7'])
  assert.deepEqual(plain(page.data.summaryMetrics), [
    { label: '总句数', value: 3 }, { label: '已提交', value: 1 },
    { label: '未提交', value: 2 }, { label: '仅看解析', value: 1 },
  ])
  assert.deepEqual(plain(page.data.filters), [
    { key: 'all', label: '全部', count: 3 }, { key: 'submitted', label: '已提交', count: 1 },
    { key: 'unanswered', label: '未提交', count: 2 },
  ])
  page.setFilter({ currentTarget: { dataset: { filter: 'submitted' } } })
  assert.deepEqual(plain(page.data.visibleItems).map(item => item.id), ['one'])
  page.setFilter({ currentTarget: { dataset: { filter: 'unanswered' } } })
  assert.deepEqual(plain(page.data.visibleItems).map(item => item.id), ['two', 'three'])
  assert.equal(textFor('score-value', page.data.detail), '75分')
  assert.equal(textFor('score-label', page.data.detail), '首次标注得分')
  assert.equal(textFor('section-title', page.data.detail), '逐句记录')
})

test('analysis-only and fully submitted reports never imply teacher grading or correct counts', () => {
  const { page } = loadPage({})
  for (const attempted of [0, 2]) {
    page.applyDetail({ kind: 'reading_study', accuracy: attempted ? 12 : null,
      summary: { assigned_total: 2, attempted_total: attempted, pending_total: 2 - attempted, skipped_total: attempted ? 0 : 2 },
      items: Array.from({ length: 2 }, (_, index) => ({ id: index, result_status: attempted ? 'submitted' : 'unanswered' })),
    })
    assert.equal(page.data.detail.showAccuracy, Boolean(attempted))
    assert.equal(page.data.detail.accuracyLabel, '首次标注得分')
    assert.deepEqual(plain(page.data.summaryMetrics).map(item => item.value), [2, attempted, 2 - attempted, attempted ? 0 : 2])
    assert.equal(page.data.summaryMetrics.some(item => /正确|错误|待批改/.test(item.label)), false)
  }
})

test('ordinary writing, question-type and dictation results retain their metrics and filters', () => {
  const { page } = loadPage({})
  for (const kind of ['writing_typing', 'question_type_practice', 'dictation']) {
    page.applyDetail({ kind, accuracy: 60, summary: { assigned_total: 3, attempted_total: 2, correct_total: 1, wrong_total: 1, pending_total: 1 },
      items: [{ id: 'one', result_status: 'correct' }, { id: 'two', result_status: 'wrong' }, { id: 'three', result_status: 'pending' }],
    })
    assert.deepEqual(plain(page.data.summaryMetrics), [
      { label: kind === 'dictation' ? '应背' : '总题数', value: 3 },
      { label: kind === 'dictation' ? '已测' : '已作答', value: 2 },
      { label: '正确', value: 1 }, { label: '待批改', value: 1 },
    ])
    assert.deepEqual(plain(page.data.filters).map(item => item.key), ['all', 'wrong', 'correct', 'pending'])
    page.setFilter({ currentTarget: { dataset: { filter: 'wrong' } } })
    assert.deepEqual(plain(page.data.visibleItems).map(item => item.id), ['two'])
    assert.equal(textFor('score-value', page.data.detail), '60%')
    assert.equal(textFor('score-label', page.data.detail), kind === 'writing_typing' ? '打字准确率' : '正确率')
    assert.equal(textFor('section-title', page.data.detail), kind === 'dictation' ? '单词记录' : '题目与批改')
  }
})
