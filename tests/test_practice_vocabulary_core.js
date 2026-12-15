const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const C = require('../static/js/practice_vocabulary_core.js');

function key(key, extra = {}) {
  return { key, ...extra };
}
function ctx(extra = {}) {
  return { enterArmed: true, canAudio: true, ...extra };
}
function question(mode = 'zh_to_en', extra = {}) {
  return {
    mode,
    learning_question_id: 17,
    queue_item_id: 17,
    question_id: 'q17',
    word_id: 3,
    sense_id: 8,
    dimension: 'form_recall',
    answer_length: 100,
    question: {
      mode,
      prompt: {},
      options: [
        { id: 'a', label: '含义甲' },
        { id: 'b', label: '含义乙' },
      ],
    },
    ...extra,
  };
}
test('IME, composition-end guard, held Enter and in-flight writes cannot submit', () => {
  for (const event of [
    key('Enter', { isComposing: true }),
    key('Enter', { keyCode: 229 }),
    key('Enter', { repeat: true }),
  ])
    assert.equal(C.routeKey('question', event, ctx()), null);
  for (const extra of [
    { composing: true },
    { compositionGuard: true },
    { enterArmed: false },
    { inFlight: true },
    { dialogOpen: true },
  ])
    assert.equal(C.routeKey('question', key('Enter'), ctx(extra)), null);
  assert.equal(C.routeKey('question', key('Escape'), ctx({ inFlight: true })), 'escape');
  assert.equal(C.routeKey('feedback', key('Enter'), ctx({ feedbackWait: true })), 'wait');
  assert.equal(C.routeKey('feedback', key('Enter'), ctx()), 'primary');
});
test('text input keeps digits, arrow keys and R; option selection uses 1–4 and arrows', () => {
  for (const value of ['1', '2', '3', '4', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'r'])
    assert.equal(C.routeKey('question', key(value), ctx({ inInput: true })), null);
  assert.equal(C.routeKey('question', key('3'), ctx({ isChoice: true })), 'select:2');
  assert.equal(
    C.routeKey('review_question', key('ArrowDown'), ctx({ isChoice: true })),
    'option:next',
  );
  assert.equal(C.routeKey('question', key('ArrowUp'), ctx({ isChoice: true })), 'option:previous');
  assert.equal(C.routeKey('review_correction', key('2'), ctx({ isChoice: true })), 'select:1');
  assert.equal(C.routeKey('familiarity', key('ArrowLeft'), ctx()), 'previous');
});
test('audio shortcuts respect disclosure rules and native controls keep native Enter', () => {
  assert.equal(C.routeKey('question', key('r', { altKey: true }), ctx({ inInput: true })), 'audio');
  assert.equal(C.routeKey('question', key('r', { altKey: true }), ctx({ canAudio: false })), null);
  assert.equal(C.routeKey('question', key('f'), ctx()), null);
  assert.equal(C.routeKey('feedback', key('Enter'), ctx({ nativeControl: true })), null);
  assert.equal(C.routeKey('result', key('Enter'), ctx()), null);
});
test('six modes submit the correct representation without normalizing student text', () => {
  assert.equal(C.answerValue(question('audio_to_zh'), '', 1), '含义乙');
  assert.equal(C.answerValue(question('en_to_zh'), '旧草稿', 1), '含义乙');
  assert.equal(C.answerValue(question('en_to_zh'), '旧草稿', -1), '');
  assert.equal(C.answerValue(question('context_choice'), '', 1), 'b');
  assert.equal(C.answerValue(question('context_choice'), '', -1), '');
  for (const mode of ['zh_to_en', 'audio_to_en', 'context_fill'])
    assert.equal(
      C.answerValue(question(mode), "  12 May / don't-guess 中 文  ", -1),
      "12 May / don't-guess 中 文",
    );
});
test('attempt IDs share the mobile first/retry slots and isolate correction attempts', () => {
  const q = question();
  assert.equal(C.attemptId(10, q), 'vocabulary-group:10:first:17');
  assert.equal(C.attemptId(10, { ...q, retry: true }), 'vocabulary-group:10:retry:17');
  assert.equal(
    C.attemptId(10, { ...q, retry: true, correction_count: 1 }, null, true),
    'vocabulary-group:10:correction:17:retry:2',
  );
  assert.equal(
    C.attemptId(10, { ...q, review_item_id: 20 }, { session_id: 11 }),
    'web-vocabulary-review:11:20',
  );
  assert.equal(
    C.attemptId(10, { ...q, review_item_id: 20 }, { session_id: 11 }, true),
    'web-vocabulary-review-correction:11:20:1',
  );
});
test('copying a revealed context choice label submits its option id for correction', () => {
  const q = question('context_choice');
  assert.equal(C.correctionValue(q, '  含义乙  '), 'b');
  assert.equal(C.correctionValue(q, '写错的答案'), '写错的答案');
  assert.equal(C.correctionValue(question('audio_to_zh'), '含义乙'), '含义乙');
  assert.equal(C.correctionValue(question('zh_to_en'), ' New York '), 'New York');
});
function collocationQuestion(word = 'penalty', frame = 'impose a ____') {
  return question('context_choice', {
    correction_required: true,
    revealed_answer: frame,
    question: {
      kind: 'collocation_choice', mode: 'context_choice',
      prompt: { target_word: word },
      options: [{ id: 'correct-choice', label: frame }, { id: 'wrong-choice', label: 'wrong ____ frame' }],
    },
  });
}
test('revealed collocation corrections accept the target or complete correct phrase for four reported words', () => {
  for (const [word, frame] of [
    ['penalty', 'impose a ____'], ['intensive', '____ training/care/study'],
    ['portrait', 'paint/draw a ____'], ['removal', 'the ____ of waste'],
  ]) {
    const q = collocationQuestion(word, frame), full = frame.replace('____', word);
    for (const answer of [word, full, frame, `  ${word.toUpperCase()}  `, `  ${full.toUpperCase()}  `])
      assert.equal(C.correctionValue(q, answer), 'correct-choice', `${word}: ${answer}`);
    for (const wrong of ['wrongword', `wrong ${word} frame`, 'wrong ____ frame'])
      assert.equal(C.correctionValue(q, wrong), wrong);
  }
});
test('collocation correction matching requires revealed correction state and never changes first-answer choices', () => {
  const q = collocationQuestion();
  for (const hidden of [{ ...q, revealed_answer: undefined }, { ...q, correction_required: false }]) {
    assert.equal(C.correctionValue(hidden, 'penalty'), 'penalty');
    assert.equal(C.correctionValue(hidden, 'impose a penalty'), 'impose a penalty');
  }
  assert.equal(C.answerValue(q, 'penalty', -1), '');
  assert.equal(C.answerValue(q, 'penalty', 0), 'correct-choice');
  assert.equal(C.answerValue(q, 'penalty', 1), 'wrong-choice');
  const meaning = { ...q, question: { ...q.question, kind: 'meaning_choice' } };
  assert.equal(C.correctionValue(meaning, 'penalty'), 'penalty');
  const legacy = { ...q, question: { ...q.question, kind: undefined, context_kind: 'collocation_choice' } };
  assert.equal(C.correctionValue(legacy, 'penalty'), 'correct-choice');
  assert.equal(C.displayAnswer(legacy, q.revealed_answer), 'impose a penalty');
});
test('question identity includes retry and correction slots for safe drafts', () => {
  const q = question();
  assert.notEqual(C.questionKey(q), C.questionKey({ ...q, retry: true }));
  assert.notEqual(
    C.questionKey({ ...q, correction_required: true, correction_count: 0 }),
    C.questionKey({ ...q, correction_required: true, correction_count: 1 }),
  );
  assert.notEqual(
    C.position({ queue_token: 'a', phase: 'retry', current_question: q }),
    C.position({ queue_token: 'b', phase: 'retry', current_question: q }),
  );
});
test('hidden audio is unavailable in spelling/context prompts and safe URLs resolve', () => {
  for (const mode of ['zh_to_en', 'context_fill', 'context_choice']) {
    const q = question(mode);
    q.question.prompt.audio_tts_url = '/dictation/words/3/tts';
    assert.equal(C.audioUrl(q, 'question'), '');
  }
  for (const mode of ['en_to_zh', 'audio_to_en', 'audio_to_zh']) {
    const q = question(mode);
    q.question.prompt.audio_tts_url = '/dictation/words/3/tts';
    assert.equal(C.audioUrl(q, 'question'), '/api/dictation/words/3/tts');
  }
  assert.equal(C.resolveAudioUrl('uploads/audio.mp3'), '/uploads/audio.mp3');
  assert.equal(C.resolveAudioUrl('static/audio.mp3'), '/static/audio.mp3');
  assert.equal(C.resolveAudioUrl('javascript:alert(1)'), '');
  assert.equal(C.resolveAudioUrl('//foreign.test/audio'), '');
});
test('spelling diff exposes text operations whose accepted reading is exactly expected', () => {
  for (const [actual, expected] of [
    ['acomodate', 'accommodate'],
    ['definately', 'definitely'],
    ['abc<svg>', '<script>'],
    ['', 'word'],
    ['more', ''],
    ['中文', '中英'],
  ]) {
    const diff = C.spellingDiff(actual, expected);
    assert.equal(
      diff
        .filter((p) => p.kind !== 'del')
        .map((p) => p.text)
        .join(''),
      expected,
    );
    assert.equal(
      diff
        .filter((p) => p.kind !== 'ins')
        .map((p) => p.text)
        .join(''),
      actual,
    );
  }
});
test('service facts govern the state machine including empty completed review and read-only', () => {
  assert.equal(
    C.decideView({ access: { task_date_state: 'future', read_only: true } }),
    'locked_future',
  );
  assert.equal(
    C.decideView({ access: { read_only: true }, settlement: { accuracy: 80 } }),
    'result',
  );
  assert.equal(C.decideView({ stage: 'learning', flow: { completed: true } }), 'settling');
  assert.equal(
    C.decideView({
      stage: 'learning',
      flow: { phase: 'context_discrimination', current_question: question('context_fill') },
    }),
    'question',
  );
  assert.equal(
    C.decideView({
      stage: 'review',
      review: { items: [{ answered: true, correction_required: true }] },
    }),
    'review_correction',
  );
  assert.equal(
    C.decideView({ stage: 'review', review: { items: [{ answered: true }] } }),
    'review_settling',
  );
});

function loadTransport(fetchImpl, localStorage) {
  const win = { localStorage },
    timers = new Map();
  let id = 0;
  vm.runInNewContext(
    fs.readFileSync(require.resolve('../static/js/practice_vocabulary_transport.js'), 'utf8') + '\n' +
      fs.readFileSync(require.resolve('../static/js/practice_vocabulary_timing.js'), 'utf8'),
    {
      window: win,
      fetch: fetchImpl,
      AbortController,
      setTimeout(fn, ms) {
        const key = ++id;
        timers.set(key, fn);
        if (ms === 1000) queueMicrotask(fn);
        return key;
      },
      clearTimeout(key) {
        timers.delete(key);
      },
    },
  );
  return win.PracticeVocabularyTransport;
}
function memoryStorage() {
  const map = new Map();
  return {
    get length() { return map.size; },
    key: (index) => [...map.keys()][index] || null,
    getItem: (k) => map.get(k) || null,
    setItem: (k, v) => map.set(k, v),
    removeItem: (k) => map.delete(k),
  };
}
test('blocked sessionStorage does not prevent learning', () => {
  const T = loadTransport(),
    storage = new T.Storage(1, 'identity', {
      getItem() {
        throw Error();
      },
      setItem() {
        throw Error();
      },
      removeItem() {
        throw Error();
      },
    });
  assert.doesNotThrow(() => storage.put('pending', { attempt_id: 'a' }));
  assert.equal(storage.get('pending').attempt_id, 'a');
  assert.doesNotThrow(() => storage.remove('pending'));
  assert.equal(storage.get('pending'), null);
});
test('storage failed writes keep isolated serialized values ahead of stale disk data', () => {
  const T = loadTransport(), backing = memoryStorage();
  backing.setItem('pv:1:id:pending', JSON.stringify({ answer: 'old' }));
  const storage = new T.Storage(1, 'id', {
    getItem: backing.getItem,
    setItem() { throw Error('quota'); },
    removeItem: backing.removeItem,
  });
  const input = { answer: 'new', nested: { value: 1 } };
  assert.equal(storage.put('pending', input), false);
  input.nested.value = 99;
  const read = storage.get('pending');
  assert.equal(read.answer, 'new');
  assert.equal(read.nested.value, 1);
  read.nested.value = 88;
  assert.equal(storage.get('pending').nested.value, 1);
});
test('failed removal leaves a tombstone and later successful writes observe other-tab changes', () => {
  const T = loadTransport(), backing = memoryStorage(),
    storage = new T.Storage(1, 'id', {
      getItem: backing.getItem, setItem: backing.setItem,
      removeItem() { throw Error('denied'); },
    });
  storage.put('feedback', { answer: 'old' });
  storage.remove('feedback');
  assert.equal(storage.get('feedback'), null);
  assert.equal(storage.get('feedback'), null);
  assert.ok(backing.getItem('pv:1:id:feedback'), 'stale disk receipt really remains');
  storage.put('feedback', { answer: 'new' });
  backing.setItem('pv:1:id:feedback', JSON.stringify({ answer: 'other-tab' }));
  assert.equal(storage.get('feedback').answer, 'other-tab');
});
test('storage caches reads only as a fallback and resynchronizes after reads recover', () => {
  const T = loadTransport(), backing = memoryStorage();
  let denied = false;
  const storage = new T.Storage(1, 'id', {
    getItem(key) { if (denied) throw Error(); return backing.getItem(key); },
    setItem: backing.setItem, removeItem: backing.removeItem,
  });
  backing.setItem('pv:1:id:timing', JSON.stringify({ seconds: 1 }));
  assert.equal(storage.get('timing').seconds, 1);
  denied = true;
  backing.setItem('pv:1:id:timing', JSON.stringify({ seconds: 2 }));
  assert.equal(storage.get('timing').seconds, 1);
  denied = false;
  assert.equal(storage.get('timing').seconds, 2);
  backing.removeItem('pv:1:id:timing');
  assert.equal(storage.get('timing'), null);
});
test('network retries reuse identical payload, send identity and clear journal only after ok', async () => {
  const calls = [];
  const T = loadTransport(async (url, init) => {
    calls.push({ url, init });
    if (calls.length === 1) throw Error('offline');
    return {
      ok: true,
      status: 200,
      json: async () => ({ ok: true, feedback: { is_correct: true } }),
    };
  });
  const storage = new T.Storage(1, 'id', memoryStorage()),
    client = new T.Client(
      { api_base: '/api/task/1', csrf_token: 'csrf', identity_key: 'id' },
      storage,
    );
  await client.send('answers', { attempt_id: 'a', answer: 'same' }, 'position');
  assert.equal(calls.length, 2);
  assert.equal(calls[0].init.body, calls[1].init.body);
  assert.equal(calls[0].init.headers['X-Practice-Identity'], 'id');
  assert.equal(calls[0].init.headers['X-CSRF-Token'], 'csrf');
  assert.equal(storage.get('pending'), null);
});
test('failed or malformed success preserves the pending answer, including during recovery sync', async () => {
  const T = loadTransport(async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: false, error: 'save_failed' }),
  }));
  const storage = new T.Storage(1, 'id', memoryStorage()),
    client = new T.Client({ api_base: '/api/task/1' }, storage);
  await assert.rejects(client.send('answers', { attempt_id: 'immutable', answer: 'a' }, 'p'));
  assert.equal(storage.get('pending').attempt_id, 'immutable');
  client.fetchOnce = async () => ({ ok: true, stage: 'learning' });
  await client.send('sync', { attempt_id: 'immutable' }, 'p');
  assert.equal(storage.get('pending').attempt_id, 'immutable');
});
test('single-flight and sequence guard reject duplicate writes and obsolete callbacks', async () => {
  let resolve;
  const T = loadTransport(
      () =>
        new Promise((done) => {
          resolve = done;
        }),
    ),
    storage = new T.Storage(1, 'id', memoryStorage()),
    client = new T.Client({ api_base: '/api/task/1' }, storage);
  const first = client.send('answers', { attempt_id: 'a' }, 'p');
  await assert.rejects(
    client.send('answers', { attempt_id: 'b' }, 'p'),
    (error) => error.code === 'request_busy',
  );
  client.seq++;
  resolve({ ok: true, status: 200, json: async () => ({ ok: true }) });
  await assert.rejects(first, (error) => error.code === 'stale_response');
  assert.equal(storage.get('pending').attempt_id, 'a');
});

function pageHarness(
  clock = Date,
  { local = memoryStorage(), session = memoryStorage(), boot = {} } = {},
) {
  const calls = [],
    output = [],
    storage = session,
    node = { textContent: '' };
  const document = {
    getElementById: () => null,
    querySelector: () => node,
    querySelectorAll: () => [],
  };
  class View {
    show(model) {
      output.push(model.state);
    }
    busy() {}
    status() {}
    audio() {}
    toast() {}
    message(text) {
      this.lastMessage = text;
    }
  }
  class Player {
    stop() {}
    play() {}
  }
  const T = loadTransport(undefined, local);
  const win = {
    PracticeVocabularyCore: C,
    PracticeVocabularyTransport: { ...T, Player },
    PracticeVocabularyView: View,
    PracticeVocabularyEvents: { install: () => ({ transition() {} }) },
  };
  vm.runInNewContext(
    fs.readFileSync(require.resolve('../static/js/practice_vocabulary_recovery.js'), 'utf8'),
    { window: win, Date: clock },
  );
  vm.runInNewContext(
    fs.readFileSync(require.resolve('../static/js/practice_vocabulary_page.js'), 'utf8'),
    {
      window: win,
      document,
      sessionStorage: storage,
      queueMicrotask,
      Date: clock,
      location: { assign() {} },
    },
  );
  const page = new win.PracticeVocabularyPage({
    task_id: 10,
    identity_key: 'id',
    task: { title: 'Test' },
    ...boot,
  });
  page.request = async (kind, payload) => {
    calls.push({ kind, payload });
    return page.reply;
  };
  return { page, calls, output, win };
}
test('actual submit includes domain identity tuple and audio choice submits label', async () => {
  const { page, calls } = pageHarness(),
    q = question('audio_to_zh');
  page.model = {
    state: 'question',
    data: { stage: 'learning', flow: { queue_token: 'q' } },
    q,
    selected: 1,
    draft: '',
    busy: false,
  };
  page.reply = { ok: true, feedback: { is_correct: true, student_answer: '含义乙' } };
  await page.submit('answer');
  const sent = calls[0].payload;
  assert.equal(sent.answer, '含义乙');
  assert.equal(sent.sense_id, 8);
  assert.equal(sent.dimension, 'form_recall');
  assert.equal(sent.retry, false);
  assert.equal(page.model.state, 'feedback');
});
test('a resumed meaning choice never substitutes a new option at the same index', () => {
  const { page } = pageHarness();
  const q = question('en_to_zh');
  const load = options => page.apply({ stage: 'learning', flow: { phase: 'active_recall',
    current_question: { ...q, question: { ...q.question, options } } } });
  load(q.question.options);
  page.action('select:1');
  load([...q.question.options].reverse());
  assert.equal(page.model.selected, 0);
  load([{ id: 'new', label: '含义丙' }]);
  assert.equal(page.model.selected, -1);
});
test('forgot opens correction immediately and a single hidden review recall precedes settlement', async () => {
  const { page, calls } = pageHarness();
  const item = question('en_to_zh', { review_item_id: 10, answered: false });
  const review = { session_id: 12, session_token: 's', queue_token: 'q', items: [item] };
  page.apply({ stage: 'review', review });
  const pending = { ...item, answered: true, first_response_kind: 'forgot', correction_required: true,
    revealed_answer: '含义乙' };
  page.reply = { feedback: { response_kind: 'forgot', correction_required: true },
    review: { ...review, items: [pending] } };
  await page.submit('forgot');
  assert.equal(page.model.state, 'review_correction');
  assert.equal(calls[0].payload.supports_correction, true);
  assert.equal(calls[0].payload.supports_forgot_correction, true);
  page.action('select:1');
  page.reply = { feedback: { correction_is_correct: true }, review: { ...review, items: [
    { ...pending, correction_required: false, recall_cue: 'word' }, { answered: true },
  ] } };
  await page.submit('answer');
  assert.equal(page.model.state, 'review_recall');
  assert.equal(page.model.recall.revealed, false);
  assert.equal(page.model.recall.cards.length, 1);
  assert.equal(C.routeKey('review_recall', key('Enter'), ctx()), 'primary');
  page.action('primary');
  assert.equal(page.model.recall.revealed, true);
  assert.equal(calls.length, 2);
  page.reply = undefined;
  await page.action('primary');
  assert.deepEqual(calls.map(call => call.kind), ['review/answers', 'review/corrections', 'review/settle']);
  assert.equal(calls[2].payload.supports_forgot_correction, true);
});
test('group forgot opens the saved correction and generated IDs match the stored label on replay', async () => {
  const { page, calls } = pageHarness();
  const q = question('en_to_zh');
  q.question.options[0] = { id: 'meaning_0123456789abcdef', label: '长释义'.repeat(100) };
  const flow = { phase: 'active_recall', current_question: q };
  page.apply({ stage: 'learning', flow });
  page.reply = { stage: 'learning', flow: { ...flow, correction_required: true, current_question: {
    ...q, first_response_kind: 'forgot', correction_required: true, revealed_answer: '含义乙',
  } } };
  await page.acceptWrite('answers', { feedback: { response_kind: 'forgot', correction_required: true } },
    { answer: '' }, q);
  assert.equal(calls[0].kind, 'sync');
  assert.equal(page.model.state, 'correction');
  const submitted = C.answerValue(q, '', 0);
  assert.equal(submitted, q.question.options[0].id);
  assert.equal(C.sameSavedAnswer(q, q.question.options[0].label.slice(0, 100), submitted), true);
  assert.equal(C.sameSavedAnswer(q, '含义乙', submitted), false);
});
test('meaning corrections only submit an explicit selection in task and review', async () => {
  for (const review of [false, true]) {
    for (const mode of ['en_to_zh', 'audio_to_zh', 'context_choice']) {
      const { page, calls } = pageHarness();
      const q = question(mode, { correction_required: true, revealed_answer: '含义乙' });
      page.model = {
        state: review ? 'review_correction' : 'correction',
        data: review
          ? { stage: 'review', review: { session_id: 4, session_token: 's', queue_token: 'q' } }
          : { stage: 'learning', flow: { queue_token: 'q' } },
        q, selected: -1, draft: '含义乙',
      };
      await page.submit('answer');
      assert.equal(calls.length, 0);
      assert.match(page.view.lastMessage, /选择/);
      page.action('select:1');
      await page.submit('answer');
      assert.equal(calls[0].kind, review ? 'review/corrections' : 'corrections');
      assert.equal(calls[0].payload.answer, mode === 'context_choice' ? 'b' : '含义乙');
    }
  }
});
test('empty answers stay local; forgotten response is explicit and distinct', async () => {
  const { page, calls } = pageHarness();
  page.model = {
    state: 'question',
    data: { stage: 'learning', flow: { queue_token: 'q' } },
    q: question(),
    selected: -1,
    draft: '',
    busy: false,
  };
  await page.submit('answer');
  assert.equal(calls.length, 0);
  page.reply = { feedback: { is_correct: false, response_kind: 'forgot' } };
  await page.submit('forgot');
  assert.equal(calls[0].payload.response_kind, 'forgot');
  assert.equal(page.model.state, 'feedback');
  assert.ok(page.feedbackUntil > Date.now());
});
test('review answer forwards session ownership and correct item fields', async () => {
  const { page, calls } = pageHarness(),
    q = question('context_choice', { review_item_id: 23 });
  page.model = {
    state: 'review_question',
    data: {
      stage: 'review',
      review: { session_id: 4, session_token: 'secret', queue_token: 'queue', items: [q] },
    },
    q,
    selected: 1,
    draft: '',
    busy: false,
  };
  page.reply = {
    stage: 'review_feedback',
    feedback: { is_correct: true },
    review: { session_id: 4, items: [{ ...q, answered: true }] },
  };
  await page.submit('answer');
  assert.equal(calls[0].kind, 'review/answers');
  assert.equal(calls[0].payload.answer, 'b');
  assert.equal(calls[0].payload.session_token, 'secret');
  assert.equal(calls[0].payload.sense_id, 8);
  assert.equal(page.model.data.stage, 'review');
  assert.equal(page.model.state, 'review_feedback');
});
test('recovery displays saved feedback without auto-settling behind it', async () => {
  const { page, calls } = pageHarness(),
    q = question();
  page.reply = {
    stage: 'learning',
    flow: {
      completed: true,
      saved_response: { is_correct: true, student_answer: 'word', revealed_answer: 'word' },
    },
  };
  await page.recover({
    kind: 'answers',
    attempt_id: 'a',
    payload: { answer: 'word' },
    position: 'old',
    context: { q },
  });
  assert.equal(page.model.state, 'feedback');
  assert.deepEqual(
    calls.map((c) => c.kind),
    ['sync'],
  );
});
test('incorrect first answers remain on feedback until a separate continue action', async () => {
  const { page, calls } = pageHarness(), q = collocationQuestion();
  page.model.q = q;
  await page.acceptWrite('answers', { feedback: { is_correct: false, revealed_answer: q.revealed_answer } }, { answer: 'wrong-choice' }, q);
  assert.equal(page.model.state, 'feedback');
  assert.equal(calls.length, 0);
  await page.refresh();
  assert.equal(calls.length, 0);
  page.feedbackUntil = 0;
  page.action('primary');
  assert.equal(calls[0].kind, 'sync');
});
test('exhausted group correction pauses with the rejected answer and correct phrase before continuing', async () => {
  const { page, calls } = pageHarness(), q = collocationQuestion();
  page.model.q = q;
  page.model.state = 'correction';
  const data = { feedback: { correction_exhausted: true, correction_is_correct: false, correction_count: 2 }, flow: { completed: true } };
  await page.acceptWrite('corrections', data, { answer: 'wrongword' }, q);
  assert.equal(page.model.state, 'feedback');
  assert.equal(page.model.q, q);
  assert.equal(page.model.feedback.correction_exhausted, true);
  assert.equal(page.model.feedback.student_answer, 'wrongword');
  assert.equal(page.model.feedback.revealed_answer, 'impose a ____');
  assert.equal(calls.length, 0);
  await page.refresh();
  assert.equal(calls.length, 0);
  page.feedbackUntil = 0;
  page.action('primary');
  assert.equal(calls[0].kind, 'sync');
});
test('exhausted review correction pauses before the next question and explicit continue advances', async () => {
  const { page, calls } = pageHarness(), q = { ...collocationQuestion(), review_item_id: 23 };
  page.model.q = q;
  page.model.state = 'review_correction';
  const next = question('zh_to_en', { review_item_id: 24 });
  const data = {
    feedback: { correction_exhausted: true, correction_is_correct: false, correction_answer: 'wrongword' },
    review: { session_id: 4, items: [{ ...q, answered: true, correction_required: false }, next] },
  };
  await page.acceptWrite('review/corrections', data, { answer: 'wrongword' }, q);
  assert.equal(page.model.state, 'review_feedback');
  assert.equal(page.model.q, q);
  assert.equal(page.model.feedback.student_answer, 'wrongword');
  assert.equal(calls.length, 0);
  await page.refresh();
  assert.equal(page.model.state, 'review_feedback');
  page.feedbackUntil = 0;
  page.reply = { stage: 'review', review: data.review };
  await page.action('primary');
  assert.equal(calls.at(-1).kind, 'review/claim');
  assert.equal(page.model.state, 'review_question');
  assert.equal(page.model.q.review_item_id, 24);
});
test('replayed exhausted correction feedback retains the saved answer instead of a later local value', async () => {
  const { page } = pageHarness(), q = collocationQuestion();
  page.model.q = q;
  await page.acceptWrite('corrections', {
    feedback: { correction_exhausted: true, correction_is_correct: false, idempotent: true, student_answer: 'saved-wrong' },
  }, { answer: 'later-local-value' }, q);
  assert.equal(page.model.feedback.student_answer, 'saved-wrong');
});
test('review recovery reads answered item instead of falsely advancing past missing feedback', async () => {
  const { page, calls } = pageHarness(),
    q = question('zh_to_en', { review_item_id: 23 });
  page.reply = {
    stage: 'review',
    review: {
      session_id: 4,
      items: [
        {
          ...q,
          answered: true,
          first_is_correct: false,
          first_answer: 'wrong',
          revealed_answer: 'word',
        },
      ],
    },
  };
  await page.recover({
    kind: 'review/answers',
    attempt_id: 'a',
    payload: { review_item_id: 23 },
    position: 'old',
    context: { q },
  });
  assert.equal(page.model.state, 'review_feedback');
  assert.equal(page.model.feedback.student_answer, 'wrong');
  assert.deepEqual(
    calls.map((c) => c.kind),
    ['review/claim'],
  );
});

test('old correction replays are explained and keep the new draft without submitting it', async () => {
  for (const review of [false, true]) {
    const { page, calls } = pageHarness(),
      q = { ...collocationQuestion(), ...(review ? { review_item_id: 23 } : {}) },
      kind = review ? 'review/corrections' : 'corrections',
      next = { ...q, correction_count: 1, correction_required: true };
    page.model.q = q;
    page.model.state = review ? 'review_correction' : 'correction';
    page.model.draft = 'penalty';
    page.model.data = review
      ? { stage: 'review', review: { session_id: 4, items: [q] } }
      : { stage: 'learning', flow: { current_question: q } };
    const feedback = {
      idempotent: true,
      correction_is_correct: false,
      correction_count: 1,
      student_answer: 'wrong',
      correction_answer: review ? 'wrong' : undefined,
    };
    await page.acceptWrite(kind, { feedback }, { answer: 'correct-option' }, q);
    assert.equal(page.model.state, review ? 'review_feedback' : 'feedback');
    assert.equal(page.model.feedback.local_answer_differs, true);
    assert.equal(page.model.feedback.correction_feedback, true);
    assert.equal(page.model.draft, 'penalty');
    assert.equal(page.model.correctionError, undefined);
    assert.equal(calls.length, 0);
    page.reply = review
      ? { stage: 'review', review: { session_id: 4, items: [next] } }
      : { stage: 'learning', flow: { correction_required: true, current_question: next } };
    page.feedbackUntil = 0;
    await page.action('primary');
    assert.equal(calls.length, 1);
    assert.equal(calls[0].kind, review ? 'review/claim' : 'sync');
    assert.equal(page.model.state, review ? 'review_correction' : 'correction');
    assert.equal(page.model.draft, 'penalty');
    assert.equal(page.storage.get('feedback'), null);
  }
});

test('correct earlier correction is also held as an old result and never copied into a new question', async () => {
  const { page, calls } = pageHarness(), q = collocationQuestion();
  page.model.q = q;
  page.model.draft = 'my-unsaved-answer';
  await page.acceptWrite('corrections', {
    feedback: { idempotent: true, correction_is_correct: true, student_answer: 'correct-option' },
  }, { answer: 'my-unsaved-answer' }, q);
  assert.equal(page.model.feedback.local_answer_differs, true);
  assert.equal(page.model.feedback.is_correct, true);
  page.reply = { stage: 'learning', flow: { current_question: question('zh_to_en', { learning_question_id: 99 }) } };
  page.feedbackUntil = 0;
  await page.action('primary');
  assert.equal(page.model.state, 'question');
  assert.equal(page.model.draft, '');
  assert.equal(calls.length, 1);
});

test('saved exhausted corrections recover the exact feedback and remain visible across refresh', async () => {
  for (const review of [false, true]) {
    const session = memoryStorage(),
      h = pageHarness(Date, { session }),
      q = { ...collocationQuestion(), ...(review ? { review_item_id: 23 } : {}) },
      kind = review ? 'review/corrections' : 'corrections',
      pending = {
        kind, position: 'before-write',
        payload: { answer: 'wrong', attempt_id: 'exact-correction', session_id: review ? 4 : undefined },
        context: { q: question('zh_to_en', { learning_question_id: 999 }), draft: 'wrong' },
      };
    h.page.storage.put('pending', pending);
    h.page.reply = {
      recovered: true, question: q,
      feedback: {
        correction_is_correct: false, correction_exhausted: true,
        correction_count: 2, idempotent: true, student_answer: 'wrong',
        revealed_answer: q.revealed_answer,
      },
    };
    await h.page.recover(pending);
    assert.deepEqual(h.calls.map(x => x.kind), ['recover']);
    assert.equal(h.calls[0].payload.kind, kind);
    assert.equal(h.calls[0].payload.attempt_id, 'exact-correction');
    assert.equal(h.page.model.q, q, 'use the server answered snapshot, not stale local context');
    assert.equal(h.page.model.state, review ? 'review_feedback' : 'feedback');
    assert.equal(h.page.storage.get('pending'), null);
    assert.ok(h.page.storage.get('feedback'));
    const reload = pageHarness(Date, { session });
    reload.page.reply = { stage: 'in_progress' };
    await reload.page.start();
    assert.deepEqual(reload.calls.map(x => x.kind), ['state']);
    assert.equal(reload.page.model.state, review ? 'review_feedback' : 'feedback');
    assert.equal(reload.page.model.feedback.student_answer, 'wrong');
    assert.equal(reload.page.model.feedback.correction_exhausted, true);
    assert.equal(reload.page.model.q.revealed_answer, q.revealed_answer);
    const next = question('zh_to_en', { learning_question_id: 99, review_item_id: 99 });
    reload.page.reply = review
      ? { stage: 'learning', flow: { current_question: next } }
      : { stage: 'learning', flow: { current_question: next } };
    reload.page.feedbackUntil = 0;
    await reload.page.action('primary');
    assert.equal(reload.page.model.state, 'question', 'review claim may already return the new task');
    assert.equal(reload.page.storage.get('feedback'), null);
    assert.equal(reload.calls.at(-1).kind, review ? 'review/claim' : 'sync');
  }
});

test('normal acknowledged wrong feedback also survives reload until explicit continue', async () => {
  const session = memoryStorage(), h = pageHarness(Date, { session }), q = collocationQuestion();
  h.page.model.q = q;
  await h.page.acceptWrite('answers', {
    feedback: { is_correct: false, student_answer: 'wrong', revealed_answer: q.revealed_answer },
  }, { answer: 'wrong' }, q);
  const reload = pageHarness(Date, { session });
  reload.page.reply = { stage: 'in_progress' };
  await reload.page.start();
  assert.equal(reload.page.model.state, 'feedback');
  assert.equal(reload.calls.length, 1);
});

test('readonly future and settled task states take priority over cached feedback and interrupted corrections', async () => {
  for (const state of [
    { stage: 'read_only', access: { read_only: true } },
    { stage: 'result', settlement: { accuracy: 25 } },
    { access: { task_date_state: 'future' } },
  ]) {
    const { page, calls } = pageHarness();
    page.storage.put('pending', { kind: 'corrections', payload: { attempt_id: 'old' } });
    page.storage.put('feedback', { version: 1, kind: 'corrections', question: collocationQuestion(), feedback: {} });
    page.storage.put('correction-draft', { text: 'private' });
    page.reply = state;
    await page.start();
    assert.deepEqual(calls.map(x => x.kind), ['state']);
    assert.equal(page.storage.get('feedback'), null);
    assert.equal(page.storage.get('pending'), null);
    assert.equal(page.storage.get('correction-draft'), null);
  }
});

test('a missing recovered correction can only retry its unchanged current slot', async () => {
  const { page, calls } = pageHarness(), q = collocationQuestion(),
    flow = { correction_required: true, current_question: q, queue_token: 'queue' },
    pending = { kind: 'corrections', payload: { attempt_id: 'same', answer: 'wrong' },
      position: C.position(flow), context: { q, draft: 'wrong' } };
  page.request = async (kind, payload) => {
    calls.push({ kind, payload });
    if (kind === 'recover') return { recovered: false };
    if (kind === 'sync') return { stage: 'learning', flow };
    return { feedback: { correction_is_correct: false, correction_exhausted: true, student_answer: 'wrong' } };
  };
  await page.recover(pending);
  assert.deepEqual(calls.map(x => x.kind), ['recover', 'sync', 'corrections']);
  assert.equal(calls[2].payload, pending.payload);
  assert.equal(page.model.state, 'feedback');
});

test('recovery lookup preserves the original pending correction on success and failure', async () => {
  const T = loadTransport(), storage = new T.Storage(1, 'id', memoryStorage()),
    client = new T.Client({ api_base: '/api/task/1' }, storage),
    pending = { kind: 'corrections', payload: { attempt_id: 'same', answer: 'wrong' }, position: 'p' };
  storage.put('pending', pending);
  client.fetchOnce = async () => { throw new T.RequestError('forbidden', 403); };
  await assert.rejects(client.send('recover', { attempt_id: 'same' }, 'p'));
  assert.deepEqual(JSON.parse(JSON.stringify(storage.get('pending'))), pending);
  client.fetchOnce = async () => ({ ok: true, recovered: true });
  await client.send('recover', { attempt_id: 'same' }, 'p');
  assert.deepEqual(JSON.parse(JSON.stringify(storage.get('pending'))), pending);
});

test('failed recovery keeps an in-memory original attempt when session storage is unavailable', async () => {
  const badStorage = { getItem() { throw Error(); }, setItem() { throw Error(); }, removeItem() { throw Error(); } },
    { page, calls } = pageHarness(Date, { session: badStorage }), q = collocationQuestion(),
    pending = { kind: 'corrections', payload: { attempt_id: 'original', answer: 'wrong' }, context: { q, draft: 'wrong' } };
  page.request = async (kind, payload) => {
    calls.push({ kind, payload });
    if (calls.length === 1) {
      page.lastFailed = { kind, payload };
      return null;
    }
    page.lastFailed = null;
    return { recovered: true, question: q, feedback: {
      idempotent: true, student_answer: 'wrong', correction_is_correct: false, correction_exhausted: true,
    } };
  };
  await page.recover(pending);
  await page.retry();
  assert.deepEqual(calls.map(x => x.kind), ['recover', 'recover']);
  assert.ok(calls.every(x => x.payload.attempt_id === 'original'));
  assert.equal(page.model.state, 'feedback');
});

test('real submit failure retains raw correction input through recovery and continue with denied storage', async () => {
  for (const review of [false, true]) {
    const blocked = { getItem() { throw Error(); }, setItem() { throw Error(); }, removeItem() { throw Error(); } },
      { page } = pageHarness(Date, { session: blocked }),
      q = { ...collocationQuestion(), ...(review ? { review_item_id: 23 } : {}) }, calls = [];
    delete page.request; // Exercise the actual Page.request and Client.send journal.
    page.model.q = q;
    page.model.state = review ? 'review_correction' : 'correction';
    page.model.draft = 'penalty';
    page.model.data = review
      ? { stage: 'review', review: { session_id: 4, session_token: 'synthetic', queue_token: 'queue' } }
      : { stage: 'learning', flow: { queue_token: 'queue' } };
    page.client.fetchOnce = async (kind, payload) => {
      calls.push({ kind, payload });
      throw Object.assign(new Error('offline'), { code: 'network_error', status: 0 });
    };
    await page.submit('answer');
    await Promise.resolve();
    assert.equal(page.model.state, 'save_failed');
    assert.equal(page.lastFailed.context.draft, 'penalty');
    assert.equal(page.storage.get('pending').context.draft, 'penalty');
    const next = { ...q, correction_count: 1, correction_required: true };
    page.client.fetchOnce = async (kind, payload) => {
      calls.push({ kind, payload });
      if (kind === 'recover') return { ok: true, recovered: true, question: q,
        feedback: { idempotent: true, correction_is_correct: false, student_answer: 'other-tab-wrong' } };
      return review
        ? { ok: true, stage: 'review', review: { session_id: 4, items: [next] } }
        : { ok: true, stage: 'learning', flow: { correction_required: true, current_question: next } };
    };
    await page.retry();
    assert.equal(page.model.state, review ? 'review_feedback' : 'feedback');
    assert.equal(page.model.draft, 'penalty');
    page.feedbackUntil = 0;
    await page.action('primary');
    assert.equal(page.model.state, review ? 'review_correction' : 'correction');
    assert.equal(page.model.draft, 'penalty');
    assert.equal(calls.filter(x => x.kind.endsWith('corrections')).length, 2, 'only the original network retry, no new correction');
    assert.equal(calls.at(-1).kind, review ? 'review/claim' : 'sync');
  }
});

test('feedback receipt only contains the answered item and is isolated by student identity', async () => {
  const session = memoryStorage(), { page } = pageHarness(Date, { session }),
    q = { ...collocationQuestion(), review_item_id: 23 };
  page.model.q = q;
  page.model.data = { stage: 'review', review: { session_id: 4, items: [q, { question: 'UNANSWERED_SECRET' }] } };
  await page.acceptWrite('review/corrections', { feedback: {
    correction_is_correct: false, correction_exhausted: true, student_answer: 'wrong',
  } }, { answer: 'wrong' }, q);
  assert.equal(JSON.stringify(page.storage.get('feedback')).includes('UNANSWERED_SECRET'), false);
  const other = pageHarness(Date, { session, boot: { identity_key: 'different-student' } });
  assert.equal(other.page.storage.get('feedback'), null);
});

test('recovering a saved correct correction cannot erase the new in-flight settlement journal', async () => {
  const { page } = pageHarness(), q = collocationQuestion(),
    pending = { kind: 'corrections', payload: { attempt_id: 'old-correction', answer: 'correct-option' },
      context: { q, draft: 'penalty' } };
  delete page.request;
  page.storage.put('pending', pending);
  let finishSettlement;
  page.client.fetchOnce = async (kind) => {
    if (kind === 'recover') return { ok: true, recovered: true, question: q,
      feedback: { idempotent: true, correction_is_correct: true, student_answer: 'correct-option' } };
    if (kind === 'sync') return { ok: true, stage: 'learning', flow: { completed: true, queue_token: 'q' } };
    assert.equal(kind, 'settle');
    return new Promise(resolve => { finishSettlement = resolve; });
  };
  await page.recover(pending);
  assert.equal(page.model.state, 'settling');
  assert.equal(page.model.busy, true);
  assert.equal(page.storage.get('pending').kind, 'settle');
  assert.equal(page.storage.get('pending').payload.queue_token, 'q');
  finishSettlement({ ok: true, stage: 'result', settlement: { accuracy: 50 } });
  await new Promise(setImmediate);
  assert.equal(page.model.state, 'result');
  assert.equal(page.storage.get('pending'), null);
});

test('identity or session rejection clears cached feedback and retained correction draft', () => {
  for (const error of [{ code: 'identity_changed', status: 409 }, { code: 'csrf', status: 403 }]) {
    const { page } = pageHarness();
    page.storage.put('feedback', { private: 'old' });
    page.storage.put('correction-draft', { text: 'old' });
    page.handleError(error);
    assert.equal(page.model.state, 'blocked');
    assert.equal(page.storage.get('feedback'), null);
    assert.equal(page.storage.get('correction-draft'), null);
  }
});

test('same-session focus refresh preserves review elapsed time and a new session resets it', async () => {
  let now = 1000;
  const { page, calls } = pageHarness({ now: () => now });
  const review = {
    session_id: 4,
    session_token: 'token',
    queue_token: 'queue',
    items: [question('zh_to_en', { review_item_id: 23, answered: false })],
  };
  page.reply = { stage: 'review', review };
  await page.claimReview();
  assert.equal(page.timing.entry(4).windows[0][0], 1000);
  now = 61000;
  await page.refresh();
  assert.equal(page.timing.entry(4).windows[0][0], 1000);
  now = 62000;
  page.reply = null;
  await page.settle(true);
  assert.equal(calls.find((call) => call.kind === 'review/settle').payload.duration_seconds, 61);
  now = 121000;
  page.reply = { stage: 'review', review: { ...review, session_id: 5 } };
  await page.claimReview();
  assert.equal(page.timing.entry(5).windows[0][0], 121000);
});

test('task timer survives reload and reentry, then freezes the successful settlement payload', async () => {
  let now = 1000;
  const local = memoryStorage(),
    clock = { now: () => now };
  const learning = {
    stage: 'learning',
    flow: { phase: 'active_recall', queue_token: 'q', current_question: question() },
  };
  const first = pageHarness(clock, { local });
  first.page.apply(learning, true);
  now = 31000;
  first.page.timing.visibility(false); // Real pagehide persists the final active interval.
  const reloaded = pageHarness(clock, { local });
  reloaded.page.apply(learning, true);
  assert.equal(reloaded.page.timing.entry(null).windows[0][0], 1000);
  now = 61000;
  reloaded.page.reply = { stage: 'result', settlement: { accuracy: 100 } };
  await reloaded.page.settle(false);
  assert.equal(reloaded.calls[0].payload.duration_seconds, 60);
  now = 901000;
  const reentered = pageHarness(clock, { local });
  reentered.page.apply({ stage: 'result', settlement: { accuracy: 100 } });
  assert.equal(reentered.page.timing.snapshot(null), 60);
  assert.equal(reentered.page.timing.entry(null).complete, true);
});

test('unacknowledged settlement retains its snapshot across reload instead of adding retry delay', async () => {
  let now = 1000;
  const local = memoryStorage(),
    clock = { now: () => now };
  const first = pageHarness(clock, { local });
  first.page.apply(
    { stage: 'learning', flow: { phase: 'active_recall', current_question: question() } },
    true,
  );
  now = 21000;
  await first.page.settle(false);
  assert.equal(first.calls[0].payload.duration_seconds, 20);
  now = 121000;
  const reloaded = pageHarness(clock, { local });
  reloaded.page.apply({ stage: 'learning', flow: { completed: true } }, true, true);
  await reloaded.page.settle(false);
  assert.equal(reloaded.calls[0].payload.duration_seconds, 20);
  assert.equal(reloaded.page.timing.entry(null).complete, false);
});

test('correction audio uses the current revealed question rather than stale feedback', () => {
  const old = {
    learning_question_id: 7,
    review_item_id: 7,
    answer_feedback: { audio_tts_url: '/dictation/words/7/tts' },
  };
  const current = question('zh_to_en', {
    learning_question_id: 8,
    word_id: 8,
    correction_required: true,
    revealed_answer: 'current',
  });
  assert.equal(C.audioUrl(current, 'correction', old), '/api/dictation/words/8/tts');
  assert.equal(
    C.audioUrl(
      {
        ...current,
        review_item_id: 8,
        answer_feedback: { audio_tts_url: '/dictation/words/8/tts?current=1' },
      },
      'review_correction',
      old,
    ),
    '/api/dictation/words/8/tts?current=1',
  );
  assert.equal(C.audioUrl({ ...current, revealed_answer: undefined }, 'correction', old), '');
  assert.equal(C.audioUrl(current, 'question', old), '');
});

test('cross-device advancement clears unmatched feedback before rendering a different correction', () => {
  const { page } = pageHarness();
  page.model.q = question('zh_to_en', { learning_question_id: 7, word_id: 7 });
  page.model.feedback = {
    learning_question_id: 7,
    revealed_answer: 'previous',
    answer_feedback: { audio_tts_url: '/dictation/words/7/tts' },
  };
  page.apply(
    {
      stage: 'learning',
      flow: {
        phase: 'active_recall',
        correction_required: true,
        current_question: question('zh_to_en', {
          learning_question_id: 8,
          word_id: 8,
          correction_required: true,
          revealed_answer: 'current',
        }),
      },
    },
    true,
  );
  assert.equal(page.model.feedback, null);
  assert.equal(page.model.state, 'correction');
  assert.equal(page.model.audioUrl, '/api/dictation/words/8/tts');
});

test('review gate displays the bounded batch rather than the entire backlog', () => {
  assert.equal(C.reviewCount({ due_count: 6000, batch_limit: 20 }), 20);
  assert.equal(C.reviewCount({ due_count: 7, batch_limit: 20 }), 7);
  assert.equal(C.reviewCount({ total_count: 0, due_count: 6000 }), 0);
});

function renderHarness() {
  class Element {
    constructor(tag) {
      this.tagName = tag.toUpperCase();
      this.children = [];
      this.dataset = {};
      this.style = {};
      this.attrs = {};
      this._text = '';
    }
    set textContent(value) {
      this._text = String(value);
      this.children = [];
    }
    get textContent() {
      return this._text + this.children.map((child) => child.textContent).join('');
    }
    get childNodes() {
      return this.children;
    }
    append(...children) {
      this.children.push(...children);
    }
    replaceChildren(...children) {
      this._text = '';
      this.children = children;
    }
    setAttribute(key, value) {
      this.attrs[key] = String(value);
    }
    focus() {}
    closest() {
      return null;
    }
    walk() {
      return [this, ...this.children.flatMap((child) => child.walk())];
    }
    querySelectorAll(selector) {
      return this.walk()
        .slice(1)
        .filter((node) => {
          if (selector === 'button') return node.tagName === 'BUTTON';
          if (selector.startsWith('#')) return node.id === selector.slice(1);
          if (selector.startsWith('.'))
            return String(node.className || '')
              .split(' ')
              .includes(selector.slice(1));
          return false;
        });
    }
    querySelector(selector) {
      return this.querySelectorAll(selector)[0] || null;
    }
  }
  const ids = {};
  for (const id of ['pv-stage', 'pv-bar', 'pv-chips', 'pv-title', 'pv-rail', 'pv-save', 'pv-toast'])
    ids[id] = new Element('div');
  const document = {
    activeElement: null,
    createElement: (tag) => new Element(tag),
    createTextNode(value) {
      const node = new Element('#text');
      node.textContent = value;
      return node;
    },
    getElementById: (id) => ids[id] || ids['pv-stage'].walk().find((n) => n.id === id) || null,
    querySelectorAll: (selector) => ids['pv-stage'].querySelectorAll(selector),
  };
  const win = { PracticeVocabularyCore: C };
  const env = { window: win, document, clearTimeout, setTimeout };
  for (const name of ['render_details', 'render'])
    vm.runInNewContext(
      fs.readFileSync(require.resolve(`../static/js/practice_vocabulary_${name}.js`), 'utf8'),
      env,
    );
  return { view: new win.PracticeVocabularyView(), ids };
}
test('all six prompt renderers reject hidden answer fields and treat strings as text', () => {
  for (const mode of Object.keys(C.MODE_LABELS)) {
    const { view, ids } = renderHarness(),
      q = question(mode);
    q.question.prompt = {
      word: 'VISIBLE_WORD',
      phonetic: 'SECRET_PHONETIC',
      meaning: 'VISIBLE_MEANING',
      instruction: 'INSTRUCTION <img src=x onerror=attack()>',
      sentence: 'Safe ____ sentence <img src=x onerror=attack()>',
      translation: 'TRANSLATION',
      target_word: 'SECRET_TARGET',
      audio_tts_url: '/dictation/words/3/tts',
    };
    q.revealed_answer = 'SECRET_ANSWER';
    q.first_answer = 'SECRET_FIRST';
    q.answer_feedback = { word: 'SECRET_FEEDBACK' };
    view.show({
      state: 'question',
      data: { task: { title: 'Test' }, flow: {} },
      q,
      draft: '',
      selected: -1,
      busy: false,
      audioUrl: C.audioUrl(q, 'question'),
    });
    const stage = ids['pv-stage'],
      text = stage.textContent;
    for (const hidden of ['SECRET_ANSWER', 'SECRET_FIRST', 'SECRET_FEEDBACK'])
      assert.equal(text.includes(hidden), false, mode + ' hides ' + hidden);
    if (mode !== 'en_to_zh') assert.equal(text.includes('SECRET_PHONETIC'), false);
    if (mode !== 'en_to_zh') assert.equal(text.includes('VISIBLE_WORD'), false);
    if (mode !== 'zh_to_en') assert.equal(text.includes('VISIBLE_MEANING'), false);
    assert.ok(text.includes('<img src=x onerror=attack()>'));
    assert.equal(
      stage.walk().some((n) => n.tagName === 'IMG'),
      false,
    );
    if (!C.choice(q)) {
      const field = stage.walk().find((n) => n.tagName === 'INPUT');
      assert.equal(field.maxLength, 100);
      assert.equal(field.spellcheck, false);
      assert.equal(field.autocomplete, 'off');
    }
  }
});
test('feedback safely reveals answer only after submission, and correction labels unscored copying', () => {
  const { view, ids } = renderHarness(),
    q = question();
  const model = {
    state: 'feedback',
    data: { task: { title: 'Test' }, flow: {} },
    q,
    draft: '',
    selected: -1,
    busy: false,
    feedback: {
      is_correct: false,
      student_answer: 'accomodate',
      revealed_answer: 'accommodate',
      answer_feedback: { word: '<script>literal</script>' },
    },
  };
  view.show(model);
  assert.ok(ids['pv-stage'].textContent.includes('accommodate'));
  assert.equal(
    ids['pv-stage'].walk().some((n) => n.tagName === 'SCRIPT'),
    false,
  );
  view.show({
    ...model,
    state: 'correction',
    q: { ...q, revealed_answer: 'accommodate', correction_count: 1 },
  });
  assert.ok(ids['pv-stage'].textContent.includes('不计分'));
  assert.ok(ids['pv-stage'].textContent.includes('第 2 / 2 次'));
});

test('task and review choice feedback render saved labels instead of internal option ids', () => {
  for (const state of ['feedback', 'review_feedback']) {
    const { view, ids } = renderHarness();
    const q = question('context_choice');
    q.question.options = [
      { id: 'option_right_123', label: '正确选项的文字' },
      { id: 'option_wrong_456', label: '学生选过的文字 <img src=x>' },
    ];
    view.show({
      state,
      data: { task: { title: 'Test' }, flow: {} },
      q,
      draft: '',
      selected: -1,
      busy: false,
      feedback: {
        is_correct: false,
        student_answer: 'option_wrong_456',
        revealed_answer: '正确选项的文字',
      },
    });
    const stage = ids['pv-stage'];
    assert.ok(stage.textContent.includes('学生选过的文字 <img src=x>'));
    assert.ok(stage.textContent.includes('正确选项的文字'));
    assert.equal(stage.textContent.includes('option_wrong_456'), false);
    assert.equal(
      stage.walk().some((node) => node.tagName === 'IMG'),
      false,
    );
  }
});
test('collocation feedback and correction render the full phrase with an unambiguous input instruction', () => {
  for (const state of ['feedback', 'review_feedback', 'correction', 'review_correction']) {
    const { view, ids } = renderHarness(), q = collocationQuestion();
    view.show({
      state, data: { task: {}, flow: {} }, q, draft: '', selected: -1, busy: false,
      feedback: { is_correct: false, student_answer: 'wrong-choice', revealed_answer: q.revealed_answer },
    });
    assert.ok(ids['pv-stage'].textContent.includes('impose a penalty'), state);
    assert.equal(ids['pv-stage'].textContent.includes('impose a ____'), false, state);
    if (state.endsWith('correction')) {
      assert.ok(ids['pv-stage'].textContent.includes('目标词'));
      assert.ok(ids['pv-stage'].textContent.includes('完整正确搭配'));
    }
  }
});
test('exhausted correction feedback explicitly says pending review rather than first-answer failure', () => {
  for (const state of ['feedback', 'review_feedback']) {
    const { view, ids } = renderHarness(), q = collocationQuestion();
    view.show({
      state, data: { task: {}, flow: {} }, q, draft: '', selected: -1, busy: false,
      feedback: { is_correct: false, correction_exhausted: true, student_answer: 'wrongword', revealed_answer: q.revealed_answer },
    });
    const text = ids['pv-stage'].textContent;
    assert.ok(text.includes('已记为待复习'));
    assert.ok(text.includes('impose a penalty'));
    assert.ok(text.includes('wrongword'));
    assert.equal(text.includes('首答错误'), false);
    assert.ok(ids['pv-bar'].textContent.includes('继续'));
  }
});

test('replayed correction feedback identifies the saved answer instead of blaming the current input', () => {
  for (const state of ['feedback', 'review_feedback']) {
    const { view, ids } = renderHarness();
    view.show({
      state, data: { task: { title: 'Test' }, flow: {} }, q: collocationQuestion(),
      draft: 'penalty', selected: -1, busy: false,
      feedback: { is_correct: false, correction_feedback: true, idempotent: true,
        local_answer_differs: true, student_answer: 'saved-wrong', revealed_answer: 'impose a ____' },
    });
    const text = ids['pv-stage'].textContent;
    assert.ok(text.includes('此前的订正已保存'));
    assert.ok(text.includes('并非对你当前输入的判分'));
    assert.ok(text.includes('已保存的答案'));
    assert.ok(text.includes('saved-wrong'));
    assert.equal(text.includes('首答错误'), false);
    assert.equal(text.includes('还不对'), false);
    const verdict = ids['pv-stage'].walk().find(x => (x.className || '').startsWith('pv-verdict '));
    assert.ok(verdict.className.includes('pv-verdict--forgot'));
  }
});

test('unknown saved option ids use a readable fallback without guessing the answer', () => {
  const { view, ids } = renderHarness();
  view.show({
    state: 'feedback',
    data: { task: { title: 'Test' }, flow: {} },
    q: question('context_choice'),
    draft: '',
    selected: -1,
    busy: false,
    feedback: {
      is_correct: false,
      student_answer: 'option_missing_private',
      revealed_answer: '含义甲',
    },
  });
  const definitions = ids['pv-stage'].walk().filter((node) => node.tagName === 'DD');
  assert.equal(definitions[0].textContent, '含义甲');
  assert.equal(definitions[1].textContent, '已保存的选项（当前选项不可用）');
  assert.equal(ids['pv-stage'].textContent.includes('option_missing_private'), false);
});

test('progress reuses the fill for the same phase only, including on a retry', () => {
  const { view, ids } = renderHarness();
  function render(group, phase, index) {
    const flow = { group_index: group, phase, phase_index: index, phase_counts: { [phase]: 10 } };
    view.show({ state: 'question', data: { flow }, q: question(), draft: '', selected: -1 });
    return ids['pv-rail'].querySelector('.pv-railbar').children[0];
  }
  const first = render(0, 'active_recall', 3);
  assert.equal(first.style.width, '30%');
  assert.equal(render(0, 'active_recall', 4), first);
  assert.equal(first.style.width, '40%');
  const next = render(1, 'active_recall', 0);
  assert.notEqual(next, first);
  const retry = render(1, 'retry', 0);
  assert.notEqual(retry, next);
  assert.equal(render(1, 'retry', 1), retry);
});

test('award follows a fresh vocabulary settlement, never restore, failure, or replay', async () => {
  const { page, win } = pageHarness();
  const awards = [];
  win.PracticeMotion = { complete: (key) => awards.push(key) };
  const result = { stage: 'result', settlement: { accuracy: 80 } };
  page.apply(result);
  await page.settle(false);
  page.reply = { ...result, already_settled: true };
  await page.settle(false);
  assert.deepEqual(awards, []);
  page.reply = result;
  await page.settle(false);
  assert.deepEqual(awards, ['vocab:10']);
});

test('settled task marks stages complete while retaining the pending review count', () => {
  const { view, ids } = renderHarness();
  view.show({
    state: 'result',
    busy: false,
    data: {
      task: { title: 'Test' },
      flow: {
        phase: 'complete',
        completed: true,
        phase_counts: { familiarity: 2, active_recall: 2, context_discrimination: 2 },
      },
      settlement: { accuracy: 50, correct_count: 2, total_count: 4, deferred_review_count: 2 },
    },
  });
  const rail = ids['pv-rail'];
  const steps = rail.walk().filter((node) =>
    String(node.className || '')
      .split(' ')
      .includes('pv-step'),
  );
  assert.equal(steps.length, 3);
  for (const step of steps) {
    assert.ok(step.className.includes('pv-step--done'));
    assert.equal(step.children[0].textContent, '✓');
  }
  assert.equal(
    rail.walk().find((node) => node.attrs.role === 'progressbar').attrs['aria-valuenow'],
    '100',
  );
  assert.ok(ids['pv-stage'].textContent.includes('2仍待复习'));
  assert.equal(ids['pv-stage'].textContent.includes('已掌握'), false);
});

function eventHarness() {
  const listeners = {},
    timers = [],
    actions = [];
  const dialog = {
    open: false,
    showModal() {
      this.open = true;
    },
    close() {
      this.open = false;
    },
    querySelector: () => ({ addEventListener() {} }),
  };
  const document = {
    visibilityState: 'visible',
    addEventListener(name, fn) {
      listeners[name] = fn;
    },
    getElementById: (id) => (id === 'pv-help-dialog' ? dialog : { addEventListener() {} }),
  };
  const win = {
    PracticeVocabularyCore: C,
    addEventListener(name, fn) {
      listeners['window:' + name] = fn;
    },
  };
  vm.runInNewContext(
    fs.readFileSync(require.resolve('../static/js/practice_vocabulary_events.js'), 'utf8'),
    {
      window: win,
      document,
      Date,
      setTimeout(fn) {
        timers.push(fn);
      },
    },
  );
  const app = {
    boot: { task_id: 10 },
    model: { state: 'question', q: question(), audioUrl: '', busy: false },
    player: { stop() {} },
    view: { status() {} },
    saveDraft() {},
    refresh() {},
    action(value) {
      actions.push(value);
      controller.transition();
    },
  };
  const controller = win.PracticeVocabularyEvents.install(app);
  const inputTarget = { closest: (selector) => (selector.includes('input') ? {} : null) };
  function dispatch(name, keyValue, extra = {}) {
    const event = {
      key: keyValue,
      target: inputTarget,
      ...extra,
      prevented: false,
      preventDefault() {
        this.prevented = true;
      },
    };
    listeners[name](event);
    return event;
  }
  return { app, actions, controller, listeners, timers, dispatch };
}
test('real keyboard wiring requires Enter release across state changes', () => {
  const h = eventHarness();
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, ['primary']);
  h.app.model.state = 'feedback';
  h.app.feedbackUntil = 0;
  h.dispatch('keydown', 'Enter', { repeat: true });
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, ['primary']);
  h.dispatch('keyup', 'Enter');
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, ['primary', 'primary']);
});
test('composition-end same-turn Enter stays local, then the next deliberate Enter submits', () => {
  const h = eventHarness();
  h.listeners.compositionstart();
  h.dispatch('keydown', 'Enter');
  h.listeners.compositionend();
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, []);
  h.timers.forEach((fn) => fn());
  h.dispatch('keyup', 'Enter');
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, ['primary']);
});
test('native button repeat is prevented and mouse transitions do not swallow the next Enter', () => {
  const h = eventHarness(),
    buttonTarget = { closest: (selector) => (selector.includes('button') ? {} : null) };
  assert.equal(
    h.dispatch('keydown', 'Enter', { repeat: true, target: buttonTarget }).prevented,
    true,
  );
  h.controller.transition();
  assert.equal(h.controller.state.enterArmed, true);
  h.dispatch('keydown', 'Enter');
  assert.deepEqual(h.actions, ['primary']);
});
