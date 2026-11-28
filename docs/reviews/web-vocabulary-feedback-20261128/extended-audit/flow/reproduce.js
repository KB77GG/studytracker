// Run from repository root with node. Executes production Page/Recovery methods
// against synthetic API results; does not simulate a real browser or call HTTP.
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const C = require('../../../../../static/js/practice_vocabulary_core.js');
const source = (name) => fs.readFileSync(`static/js/practice_vocabulary_${name}.js`, 'utf8');
function harness() {
  const shown = [], messages = [], writes = [], memory = new Map();
  class Storage {
    get(key) { return memory.get(key) || null; }
    put(key, value) { memory.set(key, value); }
    remove(key) { memory.delete(key); }
  }
  const win = {
    PracticeVocabularyCore: C,
    PracticeVocabularyTransport: {
      Storage, Client: class {}, Player: class { stop() {} },
      Timing: class { setState() {} observe() {} },
    },
    PracticeVocabularyView: class {
      show(model) { shown.push({ state: model.state, error: model.correctionError }); }
      audio() {} toast(message) { messages.push(message); }
    },
    PracticeVocabularyEvents: { install: () => ({ transition() {} }) },
  };
  const context = {
    window: win, Date, queueMicrotask,
    sessionStorage: {},
    document: { getElementById: () => null, querySelector: () => ({}) },
  };
  vm.runInNewContext(source('recovery'), context);
  vm.runInNewContext(source('page'), context);
  const page = new win.PracticeVocabularyPage({ task_id: 1, identity_key: 'synthetic' });
  page.request = async (kind, payload) => {
    writes.push({ kind, payload });
    return page.reply;
  };
  return { page, shown, messages, writes };
}
function question(id = 1, count = 0) {
  return {
    learning_question_id: id, review_item_id: id,
    mode: 'zh_to_en', correction_required: true, correction_count: count,
    revealed_answer: 'penalty', question: { mode: 'zh_to_en', prompt: { meaning: '处罚' } },
  };
}
function groupFlow(q) {
  return { queue_token: 'same-queue', group_index: 0, phase: 'active_recall', phase_index: 0,
    correction_required: !!q.correction_required, current_question: q };
}
async function lostCorrectionFeedback(review) {
  const h = harness(), old = question(1, 1), next = { ...question(2), correction_required: false };
  const oldReview = { session_id: 11, queue_token: 'review-token', items: [old, next] };
  const savedItem = { ...old, answered: true, correction_required: false,
    correction_count: 2, correction_is_correct: false, correction_exhausted: true,
    correction_answer: 'wrong', first_is_correct: false };
  const savedResponse = { correction_is_correct: false, correction_exhausted: true, student_answer: 'wrong' };
  h.page.reply = review
    ? { stage: 'review', review: { ...oldReview, items: [savedItem, next] } }
    : { stage: 'learning', flow: { ...groupFlow(next), saved_response: savedResponse } };
  await h.page.recover({
    kind: review ? 'review/corrections' : 'corrections', attempt_id: 'correction-2',
    payload: { review_item_id: 1, answer: 'wrong' }, context: { q: old },
    position: review ? C.position(null, oldReview) : C.position(groupFlow(old)),
  });
  assert.equal(h.page.model.q.learning_question_id, 2);
  assert.equal(h.shown.some((x) => x.state.endsWith('feedback')), false);
  assert.equal(h.writes.length, 1);
  return { path: review ? 'review' : 'group', state: h.page.model.state,
    feedbackShown: false, questionId: h.page.model.q.learning_question_id,
    messages: h.messages, requests: h.writes.map((x) => x.kind) };
}
async function replayMismatch(review) {
  const h = harness(), old = question(), advanced = question(1, 1);
  h.page.model.q = old;
  h.page.model.state = review ? 'review_correction' : 'correction';
  h.page.model.draft = 'penalty';
  h.page.model.data = review
    ? { stage: 'review', review: { session_id: 11, items: [old] } }
    : { stage: 'learning', flow: groupFlow(old) };
  h.page.reply = { stage: 'learning', flow: groupFlow(advanced) };
  const feedback = { idempotent: true, correction_is_correct: false,
    correction_exhausted: false, correction_count: 1, student_answer: 'wrong',
    correction_answer: 'wrong' };
  await h.page.acceptWrite(review ? 'review/corrections' : 'corrections', {
    feedback,
    ...(review ? { review: { session_id: 11, items: [advanced] } } : {}),
  }, { answer: 'penalty' }, old);
  assert.equal(h.page.model.correctionError, true);
  assert.equal(h.page.model.draft, '');
  assert.deepEqual(h.messages, []);
  assert.equal(h.page.model.feedback?.local_answer_differs, undefined);
  return { path: review ? 'review' : 'group', localCorrectAnswer: 'penalty',
    savedOtherTabAnswer: 'wrong', state: h.page.model.state,
    incorrectWarningShown: true, crossTabExplanationShown: false };
}
(async () => {
  const result = {
    scope: 'Synthetic JavaScript execution; no browser/production/database operations',
    lostExhaustedCorrection: [await lostCorrectionFeedback(false), await lostCorrectionFeedback(true)],
    idempotentCorrectionMismatch: [await replayMismatch(false), await replayMismatch(true)],
  };
  console.log(JSON.stringify(result, null, 2));
})().catch((error) => { console.error(error); process.exitCode = 1; });
