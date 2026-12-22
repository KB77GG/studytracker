'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const arrival = require('../static/js/mock_exam_arrival.js');
const panel = require('../static/js/mock_exam_replace.js');

const settle = () => new Promise(resolve => setImmediate(resolve));

/* A page with a clock which only moves on request, and a server which answers from a list. */
function page(answers, { visible = true, note } = {}) {
  let now = 0;
  const timers = new Set(), sent = [], doc = new EventTarget();
  doc.visibilityState = visible ? 'visible' : 'hidden';
  if (note !== undefined) doc.querySelector = () => null;
  const win = Object.assign(new EventTarget(), {
    document: doc, location: { origin: 'https://site.invalid' }, Date: { now: () => now },
    setInterval: (run, every) => { const timer = { run, every, next: now + every }; timers.add(timer); return timer; },
    clearInterval: timer => timers.delete(timer),
    fetch: async (url, options) => {
      sent.push([options.method || 'GET', url]);
      const answer = answers.length > 1 ? answers.shift() : answers[0];
      if (answer instanceof Error) throw answer;
      const { status = 200, ...data } = typeof answer === 'function' ? answer(url, options) : answer;
      return { ok: status < 400, status, json: async () => data };
    },
  });
  async function pass(ms) {
    for (const end = now + ms; now < end;) {
      now += 1000;
      for (const timer of [...timers]) if (now >= timer.next) { timer.next += timer.every; timer.run(); }
      await settle();
    }
  }
  function show(state) { doc.visibilityState = state; doc.dispatchEvent(new Event('visibilitychange')); }
  return { win, sent, pass, show };
}
const quiet = { ok: true, replaced: false };
const moved = { ok: true, replaced: true, next_url: '/practice/mock-exams/7/current' };
const running = { ok: true, sessions: [{ status: 'in_progress' }] };

function start(answers, options, config = { current_url: '/current', received_url: null, note: '' }) {
  const place = page(answers, options), found = [];
  arrival.watch(place.win, config ? arrival.exam(place.win, config) : arrival.desk(place.win), url => found.push(url));
  return { ...place, found };
}

test('an open page notices within five seconds, once, and stops asking', async () => {
  const { sent, pass, found } = start([quiet, quiet, moved]);
  await pass(8000);
  assert.deepEqual(found, []);
  await pass(5000);
  assert.deepEqual(found, ['/practice/mock-exams/7/current']);
  await pass(30000);
  assert.equal(sent.length, 3);
  assert.equal(found.length, 1);
});
test('a lost connection changes nothing, and the first answer afterwards counts', async () => {
  const { win, pass, found } = start([new Error('offline'), { status: 503, ok: false }, quiet, moved]);
  await pass(12000);
  assert.deepEqual(found, []);
  win.dispatchEvent(new Event('online'));
  await settle(); await settle();
  assert.equal(found.length, 1);
});
test('a hidden page neither asks nor confirms, and does both when it is seen', async () => {
  const config = { current_url: '/current', received_url: '/received', note: '' };
  const { sent, pass, show } = start([quiet], { visible: false }, config);
  await pass(60000);
  assert.deepEqual(sent, []);
  show('visible');
  await settle(); await settle();
  assert.deepEqual(sent, [['POST', '/received'], ['GET', '/current']]);
  await pass(8000);
  assert.deepEqual(sent.slice(2), [['GET', '/current'], ['GET', '/current']]);
});
test('a receipt which was refused or lost does not hide a further replacement', async () => {
  const config = { current_url: '/current', received_url: '/received', note: '' };
  const { pass, found } = start([url => (url === '/received' ? { status: 409, ok: false } : moved)], {}, config);
  await pass(4000);
  assert.equal(found.length, 1);
});
test('only addresses of this site are followed', async () => {
  for (const next_url of ['https://elsewhere.invalid/x', '//elsewhere.invalid/x', 'javascript:alert(1)', 7, null]) {
    const { pass, found } = start([{ ok: true, replaced: true, next_url }]);
    await pass(8000);
    assert.deepEqual(found, [], String(next_url));
  }
});
test('a desk asks often during an exam and rarely otherwise', async () => {
  for (const [answer, least, most] of [[running, 14, 15], [{ ok: true, sessions: [] }, 1, 1], [{ status: 401, ok: false }, 1, 1]]) {
    const { sent, pass } = start([answer], {}, null);
    await pass(60000);
    assert(sent.length >= least && sent.length <= most, JSON.stringify([answer, sent.length]));
  }
  const { pass, found } = start([{ ...running, arrival: { url: '/practice/desktop/exams/9' } }], {}, null);
  await pass(4000);
  assert.deepEqual(found, ['/practice/desktop/exams/9']);
});
test('the notice tells another paper from a void duplicate, silences the page and moves on', async () => {
  for (const [duplicate, first] of [[undefined, '老师已为你更换试卷'], [true, '这一场是重复的，老师已停用']]) {
    const { win, pass } = page([{ ...moved, duplicate }]), doc = win.document, lines = [], player = { paused: false, pause() { this.paused = true; } };
    const node = tag => ({ tag, style: {}, setAttribute() {}, focus() {}, appendChild(child) { if (/^(h1|p)$/.test(child.tag)) lines.push(child); return child; } });
    Object.assign(doc, {
      getElementById: () => ({ textContent: JSON.stringify({ current_url: '/current', received_url: null, note: '' }) }),
      createElement: node, querySelectorAll: () => [player], body: Object.assign(node('body'), { children: [{}] }),
    });
    const gone = [];
    win.location.replace = url => gone.push(url);
    win.setTimeout = (run, ms) => { assert.equal(ms, arrival.READ); gone.push('later'); run(); };
    arrival.install(win);
    await pass(1000);
    assert.equal(lines[0].textContent, first);
    assert.equal(lines.length, 3);
    assert.match(lines[1].textContent, /不计成绩/);
    assert(player.paused && doc.body.children[0].inert);
    assert.deepEqual(gone, ['later', moved.next_url]);
  }
});
test('without an answer the teacher learns what became of this very request', async () => {
  const ask = replacement => async () => ({ replacement });
  assert.equal((await panel.outcome(ask(null), 'a')).kind, 'none');
  assert.equal((await panel.outcome(ask({ request_id: 'a' }), 'a')).kind, 'mine');
  assert.equal((await panel.outcome(ask({ request_id: 'b' }), 'a')).kind, 'other');
});
test('a refusal of the server is told apart from a lost answer', async () => {
  const refusal = { status: 409, ok: false, code: 'changed', error: 'text' };
  await assert.rejects(panel.call(page([refusal]).win, '/x', {}), error => error instanceof panel.Answered && error.code === 'changed');
  await assert.rejects(panel.call(page([new Error('offline')]).win, '/x', {}), error => !(error instanceof panel.Answered));
  assert.deepEqual(await panel.call(page([{ ok: true, a: 1 }]).win, '/x', {}), { ok: true, a: 1 });
});
