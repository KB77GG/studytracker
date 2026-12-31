const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function storage() {
  const values = new Map();
  return { get length() { return values.size; }, key: i => [...values.keys()][i],
    getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key) };
}

// Real renderer + delegated DOM listeners + Page + transport, with an isolated HTTP peer.
function harness(respond, { boot = {}, session = storage(), local = storage() } = {}) {
  let now = 100000;
  const calls = [], navigations = [], listeners = {}, ids = {};
  class Element {
    constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.dataset = {}; this.style = {}; this.attrs = {}; this.listeners = {}; this.disabled = false; this._text = ''; }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
    get childNodes() { return this.children; }
    append(...children) { children.forEach(child => { child.parent = this; this.children.push(child); }); }
    setAttribute(key, value) { this.attrs[key] = String(value); if (key.startsWith('data-')) this.dataset[key.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = String(value); }
    matches(selector) {
      return selector.split(',').some(raw => {
        const value = raw.trim();
        if (value.startsWith('#')) return this.id === value.slice(1);
        if (value.startsWith('.')) return String(this.className || '').split(' ').includes(value.slice(1));
        if (value.startsWith('[')) {
          const match = /^\[([^=\]]+)(?:="([^"]*)")?\]/.exec(value);
          if (!match) return false;
          const key = match[1], actual = key.startsWith('data-')
            ? this.dataset[key.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] : this.attrs[key];
          return match[2] === undefined ? actual !== undefined : actual === match[2];
        }
        return this.tagName === value.toUpperCase();
      });
    }
    closest(selector) { return this.matches(selector) ? this : this.parent?.closest(selector) || null; }
    walk() { return [this, ...this.children.flatMap(child => child.walk())]; }
    querySelectorAll(selector) { return this.walk().slice(1).filter(node => node.matches(selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    addEventListener(name, fn) { (this.listeners[name] ||= []).push(fn); }
    focus() { document.activeElement = this; }
    showModal() { this.open = true; }
    close() { this.open = false; }
  }
  for (const id of ['pv-stage', 'pv-bar', 'pv-chips', 'pv-title', 'pv-rail', 'pv-save', 'pv-toast', 'pv-announcement', 'pv-help', 'pv-help-dialog']) {
    ids[id] = new Element('div'); ids[id].id = id;
  }
  const close = new Element('button'); close.setAttribute('data-help-close', ''); ids['pv-help-dialog'].append(close);
  const back = new Element('a'); back.setAttribute('data-practice-back', ''); ids.back = back;
  const entry = new Element('a'); entry.setAttribute('data-vocabulary-review', ''); entry.href = '/practice/vocabulary/review?return_to=%2Fpractice%2Fvocabulary%2Ftasks%2F10'; ids.entry = entry;
  const all = () => Object.values(ids).flatMap(node => node.walk());
  const document = {
    activeElement: null, visibilityState: 'visible', createElement: tag => new Element(tag),
    createTextNode(text) { const node = new Element('#text'); node.textContent = text; return node; },
    getElementById: id => all().find(node => node.id === id) || null,
    querySelector: selector => all().find(node => node.matches(selector)) || null,
    querySelectorAll: selector => all().filter(node => node.matches(selector)),
    addEventListener(name, fn) { (listeners[name] ||= []).push(fn); },
  };
  const win = { PracticeVocabularyCore: require('../static/js/practice_vocabulary_core.js'), localStorage: local, addEventListener() {}, setInterval() {}, crypto: { randomUUID: () => 'synthetic-page' } };
  const env = { window: win, document, sessionStorage: session, location: { assign: url => navigations.push(url) },
    Date: class extends Date { static now() { return now; } }, AbortController, queueMicrotask,
    setTimeout(fn, delay) { if (delay <= 1000) queueMicrotask(fn); return 1; }, clearTimeout() {},
    fetch: async (url, init) => {
      const call = { kind: url.slice(url.indexOf('/review/') + 8), url, method: init.method, payload: init.body ? JSON.parse(init.body) : null, headers: init.headers };
      calls.push(call);
      const result = await respond(call, calls);
      return { ok: result.ok !== false, status: result.status || (result.ok === false ? 503 : 200), json: async () => result };
    },
  };
  for (const name of ['transport', 'timing', 'render_details', 'review', 'render', 'events', 'recovery', 'page'])
    vm.runInNewContext(fs.readFileSync(require.resolve(`../static/js/practice_vocabulary_${name}.js`), 'utf8'), env);
  const page = new win.PracticeVocabularyPage({
    review_only: true, task_id: 'review', identity_key: 'synthetic-user', csrf_token: 'synthetic-csrf',
    api_base: '/api/practice/vocabulary/review', task: { title: '今日错词复习' },
    return_url: '/practice/vocabulary/tasks/10', return_label: '返回原任务', ...boot,
  });
  const flush = async () => { for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve)); };
  function dispatch(name, target) {
    const event = { target, detail: 1, isTrusted: true, prevented: false, preventDefault() { this.prevented = true; } };
    for (const listener of listeners[name] || []) listener(event);
    return event;
  }
  return { page, calls, ids, session, local, navigations, flush, advance: ms => { now += ms; },
    click: async action => { const node = all().find(n => n.dataset.action === action); assert.ok(node, `button ${action} exists`); assert.equal(node.disabled, false); dispatch('click', node); await flush(); },
    input: value => { const node = document.getElementById('pv-answer'); assert.ok(node); node.value = value; dispatch('input', node); },
    followEntry: () => dispatch('click', entry),
  };
}
const home = (count = 2, extra = {}) => ({ ok: true, stage: 'review_home', summary: { review_due_count: count, due_count: count, batch_limit: 20, ...extra } });
const question = (id = 1) => ({ review_item_id: id, question_id: 'q' + id, word_id: id, sense_id: id, dimension: 'form_recall',
  mode: 'zh_to_en', question: { mode: 'zh_to_en', prompt: { meaning: '合成词义' } } });
const review = (items, id = 9) => ({ ok: true, stage: 'review', review: { session_id: id, session_token: 'token-' + id, queue_token: 'queue-' + id, total_count: items.length, items } });

test('independent review runs real clicks, input, correction, settlement and explicit next batch', async () => {
  let current = home(30), nextClaim = 9;
  const ui = harness(call => {
    if (['state', 'sync'].includes(call.kind)) return current;
    if (['review/claim', 'review/continue'].includes(call.kind)) return (current = review([question()], nextClaim++));
    if (call.kind === 'review/answers') {
      const q = { ...question(), answered: true, first_is_correct: false, first_answer: call.payload.answer,
        correction_required: true, revealed_answer: 'synthetic', correction_count: 0 };
      current = review([q]);
      return { ...current, feedback: { is_correct: false, student_answer: call.payload.answer, revealed_answer: 'synthetic' } };
    }
    if (call.kind === 'review/corrections') {
      current = review([{ ...question(), answered: true, correction_required: false }]);
      return { ...current, feedback: { correction_is_correct: true } };
    }
    if (call.kind === 'review/settle') return (current = { ...home(29), stage: 'review_done', review: { session_id: 9, session_token: 'token-9' }, settlement: { correct_count: 0, total_count: 1 } });
    throw Error(call.kind);
  });
  await ui.page.start();
  assert.deepEqual(ui.calls.map(c => c.kind), ['state'], 'loading the summary never claims');
  assert.match(ui.ids['pv-stage'].textContent, /30 项到期训练，每批最多 20/);
  await ui.click('review-start');
  assert.equal(ui.page.model.state, 'review_question');
  ui.input('my original wrong answer'); ui.advance(12000);
  await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_feedback');
  assert.match(ui.ids['pv-stage'].textContent, /my original wrong answer/);
  ui.advance(501); await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_correction');
  ui.input('synthetic'); await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_done');
  assert.match(ui.ids['pv-stage'].textContent, /本批复习完成/);
  const answer = ui.calls.find(c => c.kind === 'review/answers');
  assert.equal(answer.payload.supports_correction, true);
  assert.equal(answer.payload.session_token, 'token-9');
  assert.equal(answer.payload.answer, 'my original wrong answer');
  assert.ok(ui.calls.find(c => c.kind === 'review/settle').payload.duration_seconds >= 12);
  assert.equal(ui.calls.filter(c => c.kind === 'review/claim').length, 1, 'feedback refresh does not claim a batch');
  assert.equal(ui.calls.some(c => c.kind === 'review/continue'), false, 'completion does not auto-start another batch');
  await ui.click('review-continue');
  assert.equal(ui.page.model.data.review.session_id, 10);
  const next = ui.calls.find(c => c.kind === 'review/continue');
  assert.equal(next.payload.session_id, 9);
  assert.equal(next.payload.session_token, 'token-9');
  await ui.page.action('back');
  assert.deepEqual(ui.navigations, ['/practice/vocabulary/tasks/10']);
});

test('failed summary stays an error and retry is a read, while a real zero remains usable', async () => {
  let failed = true;
  const ui = harness(() => failed ? { ok: false, error: 'network_error' } : home(0));
  await ui.page.start(); await ui.flush();
  assert.equal(ui.page.model.state, 'save_failed');
  assert.match(ui.ids['pv-stage'].textContent, /复习状态读取失败/);
  assert.doesNotMatch(ui.ids['pv-stage'].textContent, /没有到期/);
  failed = false; await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_home');
  assert.match(ui.ids['pv-stage'].textContent, /今天暂没有到期/);
  assert.equal(ui.calls.some(c => c.kind === 'review/claim'), false);
  await ui.click('review-refresh');
  assert.equal(ui.calls.at(-1).kind, 'sync');
});

test('task entry saves the current draft and refuses to interrupt an in-flight answer', async () => {
  const session = storage();
  const ui = harness(() => { throw Error('navigation must not write'); }, { session,
    boot: { review_only: false, task_id: 10 } });
  const q = { ...question(), learning_question_id: 31 };
  delete q.review_item_id;
  ui.page.apply({ stage: 'learning', flow: { current_question: q, phase: 'active_recall' } });
  ui.input('unfinished task answer');
  assert.equal(ui.followEntry().prevented, false);
  const draftKey = [...Array(session.length)].map((_, i) => session.key(i))
    .find(key => key.includes(':draft:') && session.getItem(key).includes('unfinished task answer'));
  assert.ok(draftKey?.startsWith('pv:10:synthetic-user:'));
  ui.page.model.busy = true;
  assert.equal(ui.followEntry().prevented, true);
  assert.equal(ui.calls.length, 0);
  const independent = harness(() => home(0), { session });
  assert.equal(independent.page.storage.get(draftKey.slice('pv:10:synthetic-user:'.length)), null, 'review storage is isolated');
  const returned = harness(() => { throw Error('restoring a local draft does not write'); }, { session,
    boot: { review_only: false, task_id: 10 } });
  returned.page.apply({ stage: 'learning', flow: { current_question: q, phase: 'active_recall' } });
  assert.equal(returned.page.model.draft, 'unfinished task answer', 'returning to the same question restores the draft');
  for (const stage of ['not_started', 'read_only', 'result']) {
    ui.page.model.busy = false;
    ui.page.apply({ stage, task_id: 10, ...(stage === 'result' ? { settlement: { total_count: 1 } } : {}) });
    assert.equal(ui.followEntry().prevented, false, `${stage} keeps the entrance usable`);
  }
  assert.match(ui.ids['pv-stage'].textContent, /查看今日错词复习/);
  assert.match(ui.ids['pv-stage'].textContent, /今天新答错的词明天进入复习/);
});

test('the desktop distinguishes missing practice material from unanswered questions', () => {
  const ui = harness(() => { throw Error('render must not write'); });
  const display = (desktop, skipped_count) => {
    ui.page.apply({ stage: 'result', desktop, task_id: 10,
      settlement: { total_count: 2, correct_count: 1, accuracy: 50, skipped_count } });
    return ui.ids['pv-stage'].textContent;
  };
  assert.match(display(true, 2), /1 \/ 2 首答正确.*2未出题.*不算漏答，也不计入成绩/);
  assert.doesNotMatch(display(true, 0), /不算漏答/);
  assert.match(display(false, 2), /2资料不足跳过/);
});

test('an active review restores the pending correction using shared renderers without a new claim', async () => {
  const current = review([{ ...question(), answered: true, correction_required: true, revealed_answer: 'synthetic' }]);
  const ui = harness(() => current);
  await ui.page.start();
  assert.equal(ui.page.model.state, 'review_correction');
  assert.match(ui.ids['pv-stage'].textContent, /synthetic/);
  assert.deepEqual(ui.calls.map(c => c.kind), ['state']);
});

test('lost settlement response replays the same session and never claims the next batch on reload', async () => {
  const session = storage();
  session.setItem('pv:review:synthetic-user:pending', JSON.stringify({ kind: 'review/settle',
    payload: { session_id: 9, session_token: 'token-9', queue_token: 'queue-9', duration_seconds: 12 } }));
  const ui = harness(call => call.kind === 'review/settle'
    ? { ...home(20), stage: 'review_done', review: { session_id: 9, session_token: 'token-9' }, settlement: { correct_count: 1, total_count: 1, already_settled: true } }
    : home(20), { session });
  await ui.page.start(); await ui.flush();
  assert.equal(ui.page.model.state, 'review_done');
  assert.deepEqual(ui.calls.map(c => c.kind), ['state', 'sync', 'review/settle']);
  assert.equal(ui.calls.at(-1).payload.session_id, 9);
  assert.equal(ui.calls.at(-1).payload.duration_seconds, 12);
});

test('optional maintenance is an explicit action and a lost claim resumes through read-only state', async () => {
  const ui = harness(call => call.kind === 'review/claim' ? review([question()]) : home(0, { optional_available: true }));
  await ui.page.start(); await ui.click('review-optional');
  assert.equal(ui.calls.at(-1).payload.mode, 'maintenance');
  const session = storage();
  session.setItem('pv:review:synthetic-user:pending', JSON.stringify({ kind: 'review/claim', payload: {}, position: 'old' }));
  const reload = harness(() => home(10), { session });
  await reload.page.start();
  assert.deepEqual(reload.calls.map(c => c.kind), ['state']);
  assert.equal(reload.page.model.state, 'review_home');
});

test('an expired review refreshes to today without becoming an expired teacher task or auto-claiming', async () => {
  let expired = false;
  const ui = harness(call => {
    if (call.kind === 'review/answers') { expired = true; return { ok: false, status: 403, error: 'task_expired' }; }
    return expired ? home(4) : review([question()]);
  });
  await ui.page.start(); ui.input('synthetic');
  await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_home');
  assert.match(ui.ids['pv-stage'].textContent, /4 项到期训练/);
  assert.equal(ui.calls.at(-1).kind, 'sync');
  assert.equal(ui.calls.some(c => c.kind === 'review/claim'), false);
});

test('an interrupted first answer restores its saved feedback and correction without creating a batch', async () => {
  const session = storage();
  const q = question(), answered = { ...q, answered: true, first_is_correct: false, first_answer: 'saved wrong',
    correction_required: true, revealed_answer: 'synthetic', correction_count: 0 };
  session.setItem('pv:review:synthetic-user:pending', JSON.stringify({ kind: 'review/answers',
    payload: { session_id: 9, session_token: 'token-9', review_item_id: 1, answer: 'saved wrong' },
    context: { q }, position: 'old' }));
  const ui = harness(() => review([answered]), { session });
  await ui.page.start();
  assert.equal(ui.page.model.state, 'review_feedback');
  assert.match(ui.ids['pv-stage'].textContent, /saved wrong/);
  ui.advance(501); await ui.click('primary');
  assert.equal(ui.page.model.state, 'review_correction');
  assert.deepEqual(ui.calls.map(c => c.kind), ['state', 'sync', 'sync']);
});

test('a malformed successful summary cannot be rendered as zero due items', async () => {
  const ui = harness(() => ({ ok: true, stage: 'review_home' }));
  await ui.page.start(); await ui.flush();
  assert.equal(ui.page.model.state, 'save_failed');
  assert.match(ui.ids['pv-stage'].textContent, /复习状态读取失败/);
  assert.doesNotMatch(ui.ids['pv-stage'].textContent, /没有到期/);
});

test('after optional maintenance, a remaining mandatory queue starts the mandatory mode explicitly', async () => {
  const ui = harness(call => call.kind === 'review/claim' ? review([question()]) : home(3));
  ui.page.apply({ ...home(3), stage: 'review_done',
    review: { session_id: 9, session_token: 'token-9', session_mode: 'maintenance' },
    settlement: { correct_count: 1, total_count: 1 } });
  assert.match(ui.ids['pv-bar'].textContent, /开始到期复习/);
  await ui.click('review-start');
  assert.deepEqual(ui.calls[0].payload, {});
  assert.equal(ui.calls[0].kind, 'review/claim');
});

test('reload restores feedback only for the current active independent review session', async () => {
  for (const [state, expected] of [[home(4), 'review_home'], [review([question(2)], 10), 'review_question'], [review([question()], 9), 'review_feedback']]) {
    const session = storage();
    session.setItem('pv:review:synthetic-user:feedback', JSON.stringify({ version: 1,
      kind: 'review/answers', question: question(), review: { session_id: 9 }, draft: 'yesterday answer',
      feedback: { is_correct: false, student_answer: 'yesterday answer', revealed_answer: 'synthetic' } }));
    const ui = harness(() => state, { session });
    await ui.page.start(); await ui.flush();
    assert.equal(ui.page.model.state, expected);
    assert.deepEqual(ui.calls.map(call => call.kind), ['state'], 'restoring a page never claims a batch');
    if (expected === 'review_feedback') {
      assert.match(ui.ids['pv-stage'].textContent, /yesterday answer/);
      assert.notEqual(session.getItem('pv:review:synthetic-user:feedback'), null, 'current feedback still needs acknowledgement');
    } else {
      assert.doesNotMatch(ui.ids['pv-stage'].textContent, /yesterday answer/);
      assert.equal(session.getItem('pv:review:synthetic-user:feedback'), null);
      if (expected === 'review_home') assert.match(ui.ids['pv-stage'].textContent, /4 项到期训练/);
      else assert.equal(ui.page.model.data.review.session_id, 10);
    }
  }
});

test('initial state binds its identity header and blocks a mismatched response before rendering or saving', async () => {
  const ui = harness(() => ({ ...review([question(18)], 18), identity_key: 'switched-user' }));
  await ui.page.start(); await ui.flush();
  assert.equal(ui.calls[0].method, 'GET');
  assert.equal(ui.calls[0].headers['X-Practice-Identity'], 'synthetic-user');
  assert.equal(ui.page.model.state, 'blocked');
  assert.equal(ui.page.model.error, 'identity_changed');
  assert.equal(ui.page.model.q, null);
  assert.equal(ui.page.model.data.identity_key, 'synthetic-user');
  assert.equal(ui.session.length, 0, 'foreign state creates no draft or feedback');
  assert.equal(ui.local.length, 0, 'foreign state creates no review timer');
  assert.deepEqual(ui.calls.map(call => call.kind), ['state']);
});

test('sync after a student switch blocks foreign state and preserves the original student draft', async () => {
  const ui = harness(call => ({ ...review([question(call.kind === 'state' ? 1 : 18)], call.kind === 'state' ? 9 : 18),
    identity_key: call.kind === 'state' ? 'synthetic-user' : 'switched-user' }));
  await ui.page.start(); ui.input('original student draft');
  const stored = () => [...Array(ui.session.length)].map((_, i) => [ui.session.key(i), ui.session.getItem(ui.session.key(i))]);
  const beforeDrafts = stored().filter(([key]) => key.includes(':draft:'));
  assert.ok(beforeDrafts.length > 0);
  await ui.page.sync(); await ui.flush();
  assert.equal(ui.page.model.state, 'blocked');
  assert.equal(ui.page.model.error, 'identity_changed');
  assert.equal(ui.page.model.data.identity_key, 'synthetic-user');
  assert.equal(ui.page.model.data.review.session_id, 9);
  assert.equal(ui.page.model.q.review_item_id, 1);
  assert.deepEqual(stored().filter(([key]) => key.includes(':draft:')), beforeDrafts);
  assert.equal(stored().some(([, value]) => value.includes('switched-user') || value.includes('token-18')), false);
  assert.equal(ui.page.storage.get('pending'), null);
  const calls = ui.calls.length;
  ui.page.action('primary'); await ui.flush();
  assert.equal(ui.calls.length, calls, 'blocked state cannot submit');
});
