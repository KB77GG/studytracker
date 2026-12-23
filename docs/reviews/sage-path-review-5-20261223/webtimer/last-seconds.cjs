'use strict'
// Probe for c03a0c42. Run from an isolated export of the release tree.
// Reuse the repository's controlled clock and fetch harness with 50 ms steps.
// The template functions, debounce delay, countdown and hand-in logic remain unchanged.
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const {createRequire} = require('node:module')
const harness = path.resolve('tests/test_exam_hand_in.js')
const definitions = fs.readFileSync(harness, 'utf8').split('for (const kind of Object.keys(PAPERS))')[0]
  .replace('page.now += 1000', 'page.now += 50')
  .replace('  return page\n}', '  page.sandbox = sandbox; return page\n}')
assert.ok(definitions.includes('page.now += 50') && definitions.includes('page.sandbox = sandbox'))
const open = new Function('require', '__dirname', definitions + '\nreturn open')(createRequire(harness), path.dirname(harness))
const source = fs.readFileSync('templates/reading/test_practice.html', 'utf8')
function body(from, to) {
  const start = source.indexOf('function ' + from + '(')
  const stop = source.indexOf('function ' + to + '(', start + 1)
  assert.ok(start >= 0 && stop > start)
  const prefix = source.slice(start - 6, start) === 'async ' ? 'async ' : ''
  return prefix + source.slice(start, stop)
}

async function run() {
  const p = open('reading', 6), s = p.sandbox
  Object.assign(s, {
    persistenceContext: s.examContext, practiceContext: null,
    practiceRedo: {suppressDraftWrites: () => false}, resultMode: false,
    updateSummary() {}, syncQuestionNav() {}
  })
  // Initial draft GET has completed with no answers. No network problems.
  s.serverDraft.read = async () => true
  s.serverDraft.sent = () => {}
  vm.runInContext([
    body('updateExamSavedIndicator', 'restoreExamDraft'),
    body('saveReadingExamDraft', 'escapeHtml'),
    body('handleAnswerChange', 'resultForQuestion')
  ].join('\n'), s)
  s.practiceShellController = s.PracticeShell.init({
    initialSaved: false, save: s.saveReadingExamDraft, fallbackUrl: '/process', fallbackMode: 'mock_exam_process'
  })
  const edit = (qid, value) => s.handleAnswerChange({target: {
    value, dataset: {qid}, type: qid === '1' ? 'radio' : 'text',
    closest: selector => selector === '.choice-stack' ? {dataset: {qid}} : null,
    matches: selector => qid === '1' && selector === '.choice-stack input'
  }})
  const log = []
  function snapshot() {
    log.push({clock: p.elements.examCountdown.textContent, status: p.elements.examSavedIndicator.textContent,
      requests: p.requests.map(r => ({method: r.method, answers: r.body?.answers}))})
  }
  edit('1', 'FALSE')
  await p.pass(1)
  assert.equal(p.requests[0].method, 'PUT')
  await p.reply(200)
  snapshot()
  edit('1', 'TRUE')
  const text = 'learning matters'
  for (let i = 1; i <= 16; i++) {
    await p.pass(.3)
    edit('2', text.slice(0, i))
    if (i === 12) snapshot()
  }
  await p.pass(.2)
  snapshot()
  console.log(JSON.stringify(log))
  assert.equal(log[1].status, 'Saved')
  assert.deepEqual(log[2].requests.map(r => [r.method, r.answers['1']]), [['PUT','FALSE'],['POST','TRUE']])
  assert.equal(log[2].clock, '00:00')
}
run().catch(err => {console.error(err);process.exitCode = 1})
