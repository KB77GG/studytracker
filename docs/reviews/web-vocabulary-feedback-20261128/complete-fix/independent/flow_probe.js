// Actual Page + Transport + Recovery with synthetic responses; no browser/network.
'use strict';
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const ROOT = path.resolve(__dirname, '../../../../..');
const C = require(path.join(ROOT, 'static/js/practice_vocabulary_core.js'));
function makeStorage(deny) {
  const values = new Map();
  return {
    getItem(key) { if (deny) throw Error('storage denied'); return values.get(key) ?? null; },
    setItem(key, value) { if (deny) throw Error('storage denied'); values.set(key, String(value)); },
    removeItem(key) { if (deny) throw Error('storage denied'); values.delete(key); },
  };
}
function harness(deny = false) {
  const win = { PracticeVocabularyCore: C }, states = [], calls = [];
  const env = {
    window: win, Date, queueMicrotask, sessionStorage: makeStorage(deny),
    document: { getElementById: () => null, querySelector: () => ({}) },
    setTimeout: fn => setTimeout(fn, 0), clearTimeout, AbortController,
  };
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'static/js/practice_vocabulary_transport.js'), 'utf8'), env);
  const T = win.PracticeVocabularyTransport;
  T.Player = class { stop() {} };
  T.Timing = class { setState() {} observe() {} snapshot() { return 5; } finish() {} resume() {} };
  win.PracticeVocabularyView = class {
    show(model) { states.push(model.state); }
    audio() {} busy() {} status() {} toast() {} message() {}
  };
  win.PracticeVocabularyEvents = { install: () => ({ transition() {} }) };
  for (const name of ['recovery', 'page'])
    vm.runInNewContext(fs.readFileSync(path.join(ROOT, `static/js/practice_vocabulary_${name}.js`), 'utf8'), env);
  const page = new win.PracticeVocabularyPage({ task_id: 1, identity_key: 'synthetic' });
  const q = { learning_question_id: 1, word_id: 1, question_id: 'q', correction_required: true,
    correction_count: 0, mode: 'zh_to_en', revealed_answer: 'penalty',
    question: { mode: 'zh_to_en', prompt: { meaning: '处罚' } } };
  const flow = { current_question: q, correction_required: true, queue_token: 'same', phase: 'active_recall' };
  page.model.q = q;
  page.model.state = 'correction';
  page.model.draft = 'penalty';
  page.model.data = { stage: 'learning', flow };
  return { page, q, flow, states, calls, T };
}
const tick = () => new Promise(resolve => setImmediate(resolve));

async function deniedStorageDraft() {
  const h = harness(true);
  h.page.client.fetchOnce = async (kind, payload) => {
    h.calls.push(kind);
    if (kind === 'corrections') throw new h.T.RequestError('network_error', 0);
    if (kind === 'recover') return { ok: true, recovered: true, question: h.q,
      feedback: { idempotent: true, correction_is_correct: false, correction_count: 1,
        student_answer: 'wrong', correction_exhausted: false, revealed_answer: 'penalty' } };
    if (kind === 'sync') return { ok: true, stage: 'learning', flow: {
      ...h.flow, current_question: { ...h.q, correction_count: 1 } } };
    throw Error(kind);
  };
  await h.page.submit('answer');
  await tick();
  const failed = { state: h.page.model.state, draft: h.page.model.draft };
  await h.page.retry();
  const recovered = { state: h.page.model.state, draft: h.page.model.draft };
  h.page.feedbackUntil = 0;
  await h.page.action('primary');
  return { failed, recovered, afterContinue: { state: h.page.model.state, draft: h.page.model.draft }, calls: h.calls };
}

async function settleJournal(review = false) {
  const h = harness();
  if (review) {
    h.q.review_item_id = 9;
    h.page.model.state = 'review_correction';
    h.page.model.data = { stage: 'review', review: {
      session_id: 4, session_token: 'synthetic', queue_token: 'same', items: [h.q],
    } };
  }
  let finishSettle;
  h.page.client.fetchOnce = async (kind, payload) => {
    h.calls.push(kind);
    if (kind.endsWith('corrections')) throw new h.T.RequestError('network_error', 0);
    if (kind === 'recover') return { ok: true, recovered: true, question: h.q,
      feedback: { idempotent: true, correction_is_correct: true, correction_count: 1,
        student_answer: 'penalty', correction_exhausted: false, revealed_answer: 'penalty' } };
    if (kind === 'review/claim') return { ok: true, stage: 'review', review: {
      session_id: 4, session_token: 'fresh-synthetic', queue_token: 'same', items: [],
    } };
    if (kind === 'sync') return review
      ? { ok: true, stage: 'learning', flow: { phase: 'familiarity', familiarity: [] } }
      : { ok: true, stage: 'learning', flow: { completed: true, queue_token: 'same' } };
    if (kind.endsWith('settle')) return new Promise(resolve => { finishSettle = resolve; });
    throw Error(kind);
  };
  await h.page.submit('answer');
  await tick();
  await h.page.retry();
  const state = h.page.model.state, busy = h.page.model.busy;
  const pending = h.page.storage.get('pending');
  finishSettle({ ok: true, stage: 'result', settlement: { accuracy: 0 } });
  await tick();
  return { stateWhileSettlePending: state, busy, pendingKind: pending?.kind ?? null,
    pendingReviewSession: pending?.payload?.session_id ?? null,
    pendingReviewToken: pending?.payload?.session_token ?? null,
    finalState: h.page.model.state, calls: h.calls };
}

(async () => {
  const result = { deniedStorage: await deniedStorageDraft(), settleJournal: await settleJournal(),
    reviewSettleJournal: await settleJournal(true) };
  result.allPassed = result.deniedStorage.recovered.draft === 'penalty' &&
    result.deniedStorage.afterContinue.draft === 'penalty' && result.settleJournal.pendingKind === 'settle' &&
    result.reviewSettleJournal.pendingKind === 'review/settle' &&
    result.reviewSettleJournal.pendingReviewSession === 4 &&
    result.reviewSettleJournal.pendingReviewToken === 'fresh-synthetic' &&
    result.settleJournal.calls.filter(x => x.endsWith('settle')).length === 1 &&
    result.reviewSettleJournal.calls.filter(x => x.endsWith('settle')).length === 1;
  console.log(JSON.stringify(result, null, 2));
  if (!result.allPassed) process.exitCode = 1;
})().catch(error => { console.error(error); process.exitCode = 1; });
