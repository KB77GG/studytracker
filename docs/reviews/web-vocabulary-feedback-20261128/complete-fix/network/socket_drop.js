'use strict';
// Controller/HTTP integration only. No browser engine or computer automation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { webcrypto, createHash } = require('node:crypto');
const root = path.resolve(__dirname, '../../../../..');
const base = new URL(process.env.VOCAB_FIXTURE_URL || 'http://127.0.0.1:5117');
assert.equal(base.hostname, '127.0.0.1', 'this probe is restricted to the disposable local fixture');
const C = require(path.join(root, 'static/js/practice_vocabulary_core.js'));
const trace = [], transitions = [];
const cookies = new Map();
const output = path.join(__dirname, 'socket-drop-result.json');
const startedAt = new Date().toISOString();
function memory() {
  const values = new Map();
  return {
    get length() { return values.size; },
    key: i => [...values.keys()][i] || null,
    getItem: k => values.get(k) || null,
    setItem: (k, v) => values.set(k, v),
    removeItem: k => values.delete(k),
  };
}
const session = memory(), local = memory();
async function http(url, init = {}) {
  const absolute = new URL(url, base);
  assert.equal(absolute.origin, base.origin);
  const headers = { ...init.headers };
  if (cookies.size) headers.Cookie = [...cookies].map(([k, v]) => `${k}=${v}`).join('; ');
  let payload;
  try { payload = JSON.parse(init.body || '{}'); } catch (_) { payload = {}; }
  const row = { method: init.method || 'GET', path: absolute.pathname };
  if (payload.attempt_id) row.attempt_id = payload.attempt_id;
  if (payload.answer !== undefined) row.answer = payload.answer;
  trace.push(row);
  try {
    const response = await fetch(absolute, { ...init, headers, redirect: 'manual' });
    row.status = response.status;
    for (const value of response.headers.getSetCookie()) {
      const first = value.split(';', 1)[0], split = first.indexOf('=');
      cookies.set(first.slice(0, split), first.slice(split + 1));
    }
    return response;
  } catch (error) {
    row.network_error = error.cause?.code || error.name;
    throw error;
  }
}
async function stats() {
  const response = await http('/__qa/stats');
  assert.equal(response.status, 200);
  const result = await response.json();
  assert.equal(result.synthetic_only, true);
  return result;
}
function pageFor(boot) {
  class View {
    show(model) {
      transitions.push({ state: model.state,
        question: model.q?.learning_question_id,
        exhausted: model.feedback?.correction_exhausted || false,
        displayed_answer: model.state.endsWith('feedback')
          ? C.displayAnswer(model.q, model.feedback?.revealed_answer) : undefined });
    }
    busy() {}
    status() {}
    audio() {}
    toast() {}
    message(text) { throw Error(`unexpected input rejection: ${text}`); }
  }
  class Player { stop() {} play() {} }
  const win = { PracticeVocabularyCore: C, PracticeVocabularyView: View,
    PracticeVocabularyEvents: { install: () => ({ transition() {} }) }, localStorage: local, crypto: webcrypto };
  const context = vm.createContext({ window: win, document: {
    getElementById: () => null, querySelector: () => ({ textContent: '' }), querySelectorAll: () => [],
  }, sessionStorage: session, fetch: http, setTimeout, clearTimeout,
  AbortController, Date, queueMicrotask, location: { assign() {} } });
  for (const name of ['transport', 'timing', 'recovery', 'page']) {
    vm.runInContext(fs.readFileSync(path.join(root, `static/js/practice_vocabulary_${name}.js`), 'utf8'), context);
    if (name === 'transport') win.PracticeVocabularyTransport.Player = Player;
  }
  // request(), Client.send(), fetchOnce(), retry timing and Recovery are real.
  return new win.PracticeVocabularyPage(boot);
}
async function waitFor(predicate, label) {
  const deadline = Date.now() + 5000;
  while (!predicate()) {
    assert.ok(Date.now() < deadline, label);
    await new Promise(resolve => setTimeout(resolve, 10));
  }
}
(async () => {
  const start = await http('/__qa/start/drop');
  assert.equal(start.status, 302);
  const entry = await http(start.headers.get('location'));
  assert.equal(entry.status, 200);
  const html = await entry.text();
  const rawBoot = html.match(/<script id="pv-boot" type="application\/json">([\s\S]*?)<\/script>/);
  assert.ok(rawBoot);
  const boot = JSON.parse(rawBoot[1]);
  // Cookies, CSRF and identity stay only in memory and are never reported.
  const before = await stats();
  const page = pageFor(boot);
  await page.start();
  assert.equal(page.model.state, 'question');
  assert.equal(C.mode(page.model.q), 'context_choice');
  const questionId = page.model.q.learning_question_id;
  const initial = before.rows.find(row => row.question === questionId);
  assert.equal(initial.first_answer, null, 'use a fresh disposable drop task');
  page.model.selected = C.options(page.model.q).findIndex(option => option.label !== '____ training/care/study');
  assert.ok(page.model.selected >= 0);
  await page.submit('answer');
  assert.equal(page.model.state, 'feedback');
  assert.equal(page.model.feedback.is_correct, false);
  const firstSaved = await stats();
  assert.equal(firstSaved.records, before.records + 1);
  page.feedbackUntil = 0;
  await page.action('primary');
  assert.equal(page.model.state, 'correction');
  page.model.draft = 'intensiv';
  await page.submit('answer');
  assert.equal(page.model.state, 'correction');
  assert.equal(page.model.q.correction_count, 1);
  page.model.draft = 'inntensive';
  await page.submit('answer');
  await waitFor(() => page.model.state === 'save_failed', 'network error must show save_failed');
  const interrupted = page.storage.get('pending');
  assert.equal(interrupted.kind, 'corrections');
  const dropped = trace.filter(row => row.path.endsWith('/corrections') && row.network_error);
  assert.equal(dropped.length, 2, 'initial response and exact retry are both physically dropped');
  assert.equal(dropped[0].attempt_id, dropped[1].attempt_id);
  const savedBeforeRecovery = await stats();
  const savedRow = savedBeforeRecovery.rows.find(row => row.question === questionId);
  assert.equal(savedRow.correction_count, 2);
  assert.equal(savedRow.correction_correct, false);
  assert.equal(savedRow.first_correct, false);
  assert.equal(savedBeforeRecovery.records, firstSaved.records);
  assert.equal(trace.filter(row => row.path.endsWith('/settle')).length, 0);
  const reload = pageFor(boot), recoveryStart = trace.length;
  await reload.start();
  assert.equal(reload.model.state, 'feedback');
  assert.equal(reload.model.q.learning_question_id, questionId);
  assert.equal(reload.model.feedback.correction_exhausted, true);
  assert.equal(reload.model.feedback.student_answer, 'inntensive');
  assert.equal(C.displayAnswer(reload.model.q, reload.model.feedback.revealed_answer), 'intensive training/care/study');
  assert.deepEqual(trace.slice(recoveryStart).map(row => row.path.split('/').at(-1)), ['state', 'recover']);
  assert.ok(reload.storage.get('feedback'));
  assert.equal(reload.storage.get('pending'), null);
  const reread = pageFor(boot), rereadStart = trace.length;
  await reread.start();
  assert.equal(reread.model.state, 'feedback');
  assert.equal(reread.model.feedback.correction_exhausted, true);
  assert.deepEqual(trace.slice(rereadStart).map(row => row.path.split('/').at(-1)), ['state']);
  assert.equal(trace.filter(row => row.path.endsWith('/settle')).length, 0);
  reread.feedbackUntil = 0;
  await reread.action('primary');
  await waitFor(() => reread.model.state === 'result', 'explicit continue should allow settlement');
  const after = await stats();
  assert.equal(after.records, firstSaved.records);
  assert.equal(after.rows.find(row => row.question === questionId).correction_count, 2);
  assert.equal(after.rows.find(row => row.question === questionId).first_correct, false);
  assert.equal(trace.filter(row => row.path.endsWith('/settle')).length, 1);
  const settled = pageFor(boot);
  await settled.start();
  assert.equal(settled.model.state, 'result');
  assert.equal(trace.filter(row => row.path.endsWith('/settle')).length, 1);
  const result = {
    success: true,
    started_at: startedAt,
    finished_at: new Date().toISOString(),
    source_sha256: Object.fromEntries(['core', 'transport', 'timing', 'recovery', 'page'].map(name => {
      const filename = `static/js/practice_vocabulary_${name}.js`;
      return [filename, createHash('sha256').update(fs.readFileSync(path.join(root, filename))).digest('hex')];
    })),
    scope: 'Node controller + real Core/Page/Client/Recovery + HTTP socket drops + synthetic SQLite. No browser/UI automation.',
    checks: {
      physical_dropped_responses: dropped.length,
      correction_count_after_retries: savedRow.correction_count,
      first_answer_stays_incorrect: savedRow.first_correct === false,
      formal_records_added: after.records - before.records,
      original_question_feedback_recovered: true,
      full_correct_answer: 'intensive training/care/study',
      feedback_survives_second_reload: true,
      settlement_before_continue: 0,
      settlement_requests_after_explicit_continue: 1,
      result_refresh_does_not_resettle: true,
    },
    trace, transitions,
  };
  fs.writeFileSync(output, JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify({ success: true, checks: result.checks, evidence: output }, null, 2));
})().catch(error => {
  fs.writeFileSync(output, JSON.stringify({ success: false, error: error.message, trace, transitions }, null, 2) + '\n');
  console.error(error.stack);
  process.exitCode = 1;
});
