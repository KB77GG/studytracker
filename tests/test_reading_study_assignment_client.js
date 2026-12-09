const test = require('node:test');
const assert = require('node:assert/strict');
const assignment = require('../static/js/reading_study_assignment.js');

const students = [{ id: 7, name: '合成学生甲' }, { id: 8, name: '合成学生乙' }];
const input = { studentName: '合成学生甲', passageId: 'synthetic_p1', date: '2026-12-10', minutes: '25', note: '逐句提交' };
const flush = () => new Promise(resolve => setImmediate(resolve));

function harness(overrides = {}) {
  const calls = [], success = [];
  let sequence = 0;
  const ui = assignment.create({
    newId: () => 'study_synthetic_' + (++sequence),
    onSuccess: result => success.push(result),
    request: async (url, body, csrf) => {
      calls.push({ url, body, csrf });
      if (url.endsWith('/bootstrap')) return { actor_id: 3, csrf_token: 'synthetic-csrf', students };
      if (url.endsWith('/preview')) return overrides.preview ? overrides.preview(body) : { rows: body.rows.map(row => ({ id: row.id, status: 'ok', fingerprint: 'checked-' + row.id })) };
      if (url.endsWith('/commit')) return overrides.commit ? overrides.commit(body) : { results: body.rows.map(row => ({ id: row.id, status: 'published', task_id: 42 })) };
      return overrides.catalog(url);
    },
  });
  return { ui, calls, success };
}

test('direct assignment resolves one exact existing student and validates required choices', () => {
  const row = assignment.makeRow({ ...input, studentName: ' 合成学生甲 ' }, students, 'study_synthetic_1');
  assert.deepEqual(row, { id: 'study_synthetic_1', action: 'new', student_id: 7, date: input.date, minutes: 25, note: input.note, form: { source: 'reading_study', passage_id: 'synthetic_p1' } });
  assert.throws(() => assignment.makeRow({ ...input, studentName: '不存在' }, students, ''), /已有且有效/);
  assert.throws(() => assignment.makeRow(input, [...students, { id: 9, name: students[0].name }], ''), /同名/);
  assert.throws(() => assignment.makeRow({ ...input, passageId: '' }, students, ''), /选择一篇/);
  assert.throws(() => assignment.makeRow({ ...input, minutes: '181' }, students, ''), /1至180/);
  assert.equal(assignment.makeRow({ ...input, minutes: '' }, students, '').minutes, 30);
});

test('direct flow previews before commit, carrying CSRF and the exact returned fingerprint', async () => {
  const { ui, calls, success } = harness();
  await ui.publish(input);
  assert.deepEqual(calls.map(call => call.url), ['/api/task-daily/bootstrap', '/api/task-daily/preview', '/api/task-daily/commit']);
  const row = calls[1].body.rows[0];
  assert.equal(row.student_id, 7);
  assert.equal(row.date, input.date);
  assert.deepEqual(calls[2].body.rows, [row]);
  assert.deepEqual(calls[2].body.fingerprints, { [row.id]: 'checked-' + row.id });
  assert.equal(calls[1].csrf, 'synthetic-csrf');
  assert.equal(calls[2].csrf, 'synthetic-csrf');
  assert.equal(success[0].task_id, 42);
});

test('unknown students and rejected previews never reach commit', async () => {
  const { ui, calls, success } = harness({ preview: ({ rows }) => ({ rows: [{ id: rows[0].id, status: 'error', message: '尚有未完成的同篇精读' }] }) });
  await ui.publish({ ...input, studentName: '未知' });
  assert.equal(calls.length, 1);
  await ui.publish(input);
  assert.equal(calls.filter(call => call.url.endsWith('/commit')).length, 0);
  assert.equal(success.length, 0);
  assert.match(ui.state.message, /未完成/);
});

test('lost responses retain row IDs and repeated clicks cannot publish twice', async () => {
  let resolveCommit;
  const { ui, calls } = harness({ commit: () => new Promise(resolve => { resolveCommit = resolve; }) });
  const first = ui.publish(input);
  await flush();
  await ui.publish(input);
  assert.equal(calls.filter(call => call.url.endsWith('/commit')).length, 1);
  resolveCommit({ results: [] });
  await first;
  assert.equal(ui.state.error, true);
  const retry = ui.publish(input);
  await flush();
  const ids = calls.filter(call => call.url.endsWith('/preview')).map(call => call.body.rows[0].id);
  assert.equal(ids[0], ids[1]);
  resolveCommit({ results: [{ id: ids[1], status: 'done', task_id: 42 }] });
  await retry;
  assert.equal(ui.state.error, false);
});

test('a completed preview is a verified retry and skips commit', async () => {
  const { ui, calls, success } = harness({ preview: ({ rows }) => ({ rows: [{ id: rows[0].id, status: 'done', task_id: 51 }] }) });
  await ui.publish(input);
  assert.equal(calls.length, 2);
  assert.equal(success[0].task_id, 51);
});

test('repeat confirmation survives a failed commit so retries remain identical', async () => {
  const { ui, calls } = harness({
    preview: ({ rows }) => ({ rows: rows.map(row => row.form.confirm_repeat ? { id: row.id, status: 'ok', fingerprint: 'repeat' } : { id: row.id, status: 'error', can_repeat: true, message: '请确认复习' }) }),
    commit: () => { throw new Error('连接中断'); },
  });
  await ui.publish(input);
  assert.equal(ui.state.canRepeat, true);
  await ui.publish({ ...input, repeat: true });
  assert.equal(ui.state.canRepeat, true);
  await ui.publish({ ...input, repeat: true });
  const rows = calls.filter(call => call.url.endsWith('/commit')).map(call => call.body.rows[0]);
  assert.deepEqual(rows[0], rows[1]);
  assert.equal(rows[0].form.confirm_repeat, true);
});

test('older catalog requests cannot replace the latest searched results', async () => {
  const pending = [];
  const { ui } = harness({ catalog: url => new Promise(resolve => pending.push({ url, resolve })) });
  const first = ui.load('old', 0), second = ui.load('new', 30);
  pending[1].resolve({ items: [{ id: 'new' }], total: 31, offset: 30 });
  await second;
  pending[0].resolve({ items: [{ id: 'old' }], total: 100, offset: 0 });
  await first;
  assert.equal(ui.state.items[0].id, 'new');
  assert.equal(ui.state.offset, 30);
  assert.equal(new URL(pending[1].url, 'http://local').searchParams.get('query'), 'new');
});

function mountedHarness(catalog, { manualTimers = false, initialMode = 'study', initialSource = 'reading' } = {}) {
  class Element {
    constructor() { this.value = ''; this.listeners = {}; this.children = []; this.style = {}; this.classList = { toggle() {} }; this.dataset = {}; }
    addEventListener(event, fn) { this.listeners[event] = fn; }
    appendChild(child) { this.children.push(child); }
    replaceChildren() { this.children = []; }
    fire(event) { return this.listeners[event]?.(); }
    querySelectorAll() { return [submit]; }
    setAttribute(key, value) { this[key] = value; }
  }
  const elements = {}, submit = new Element(), calls = [], locations = [], timers = new Map();
  let timerId = 0;
  const source = { value: initialSource };
  const modeButtons = ['practice', 'study'].map(value => { const button = new Element(); button.dataset.readingMode = value; return button; });
  const doc = { getElementById: id => elements[id] || (elements[id] = new Element()), querySelector: () => source,
    querySelectorAll: () => modeButtons, createElement: () => new Element() };
  doc.getElementById('readingAssignmentMode').value = initialMode;
  const win = {
    handleReadingExerciseChange: () => { doc.getElementById('readingPassageRow').style.display = 'flex'; },
    location: { assign: url => locations.push(url) },
    setTimeout: callback => {
      const id = ++timerId;
      if (manualTimers) timers.set(id, callback); else callback();
      return id;
    },
    clearTimeout: id => timers.delete(id),
    fetch: async (url, options) => {
      calls.push({ url, options });
      const body = options.body && JSON.parse(options.body);
      let data;
      if (url.includes('/catalog?')) data = catalog ? await catalog(new URL(url, 'http://local').searchParams) : { items: [{ id: 'synthetic_p1', label: '合成文章 · 2句', sentence_count: 2, planned_minutes: 30 }], total: 1 };
      else if (url.endsWith('/bootstrap')) data = { actor_id: 3, csrf_token: 'synthetic-csrf', students };
      else if (url.endsWith('/preview')) data = { rows: [{ id: body.rows[0].id, status: 'ok', fingerprint: 'checked' }] };
      else data = { results: [{ id: body.rows[0].id, status: 'published', task_id: 71 }] };
      return { ok: true, json: async () => ({ ok: true, ...data }) };
    },
  };
  Object.defineProperty(win, 'sessionStorage', { get() { throw new Error('Storage unavailable'); } });
  assignment.mount(win, doc);
  const runTimers = () => { const callbacks = [...timers.values()]; timers.clear(); callbacks.forEach(callback => callback()); };
  return { win, doc, elements, submit, calls, locations, runTimers, modeButtons, source };
}

test('reading-library modes keep ordinary practice as the default and publish study only in study mode', async () => {
  const { win, doc, elements, calls, modeButtons } = mountedHarness(undefined, { initialMode: 'practice' });
  assert.equal(calls.length, 0, 'ordinary reading does not fetch the study catalog');
  assert.equal(elements.readingStudyAssignment.hidden, true);
  assert.equal(elements.readingPracticeAssignment.hidden, false);
  assert.equal(win.readingStudyAssignment.isActive(), false);
  modeButtons[1].fire('click');
  await flush();
  assert.equal(elements.readingStudyAssignment.hidden, false);
  assert.equal(elements.readingPracticeAssignment.hidden, true);
  assert.equal(elements.readingPassageRow.style.display, 'none');
  assert.equal(modeButtons[1]['aria-pressed'], 'true');
  elements.readingStudyAssignmentPassage.value = 'synthetic_p1';
  elements.readingStudyAssignmentPassage.fire('change');
  elements.taskStudent.value = students[0].name;
  doc.getElementById('taskDate').value = input.date;
  modeButtons[0].fire('click');
  assert.equal(elements.readingPracticeAssignment.hidden, false);
  assert.equal(elements.readingPassageRow.style.display, 'flex');
  await win.readingStudyAssignment.publish();
  assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);
  modeButtons[1].fire('click');
  await win.readingStudyAssignment.publish();
  const row = JSON.parse(calls.find(call => call.url.endsWith('/preview')).options.body).rows[0];
  assert.deepEqual(row.form, { source: 'reading_study', passage_id: 'synthetic_p1' });
});

test('leaving study while its catalog loads releases ordinary publishing and late responses cannot lock it', async () => {
  let resolveCatalog;
  const { win, elements, submit, source } = mountedHarness(() => new Promise(resolve => { resolveCatalog = resolve; }));
  assert.equal(submit.disabled, true);
  win.readingStudyAssignment.setMode('practice');
  assert.equal(submit.disabled, false);
  source.value = 'listening';
  win.readingStudyAssignment.activate('listening');
  resolveCatalog({ items: [{ id: 'late_article', label: '晚到文章' }], total: 1 });
  await flush();
  assert.equal(submit.disabled, false);
  assert.equal(elements.readingStudyAssignment.hidden, true);
  assert.equal(win.readingStudyAssignment.isActive(), false);
});

test('old study preset selects study inside the reading library', async () => {
  const { win, elements, source } = mountedHarness(undefined, { initialMode: 'practice' });
  await win.readingStudyAssignment.preset('synthetic_p1');
  assert.equal(source.value, 'reading');
  assert.equal(elements.readingAssignmentMode.value, 'study');
  assert.equal(elements.readingStudyAssignment.hidden, false);
  assert.equal(elements.readingStudyAssignmentPassage.value, 'synthetic_p1');
});

test('mounted drawer reads current student/date and opens the created task in the original list', async () => {
  const { win, doc, elements, submit, calls, locations } = mountedHarness();
  await flush();
  elements.readingStudyAssignmentPassage.value = 'synthetic_p1';
  elements.readingStudyAssignmentPassage.fire('change');
  assert.equal(elements.readingStudyAssignmentPassage.children[1].textContent, '合成文章 · 2句');
  assert.equal(elements.readingStudyAssignmentSelection.textContent, '合成文章 · 2句');
  elements.taskStudent.value = '合成学生乙';
  doc.getElementById('taskDate').value = '2026-12-11';
  elements.taskPlanned.value = '35';
  await win.readingStudyAssignment.publish();
  const row = JSON.parse(calls.find(call => call.url.endsWith('/preview')).options.body).rows[0];
  assert.deepEqual([row.student_id, row.date, row.minutes], [8, '2026-12-11', 35]);
  assert.deepEqual(locations, ['/tasks?task_id=71']);
  assert.equal(submit.disabled, false);
  await win.readingStudyAssignment.preset('synthetic_p1');
  assert.equal(elements.readingStudyAssignmentPassage.value, 'synthetic_p1');
  assert.match(calls.at(-1).url, /query=synthetic_p1/);
  await assert.rejects(() => win.readingStudyAssignment.preset('unavailable'), /当前不可布置/);
  await win.readingStudyAssignment.publish();
  assert.equal(locations.length, 1, 'failed preset clears previous choice instead of silently assigning it');
});

test('searching or paging away clears the old article and cannot silently assign it', async () => {
  for (const change of ['search', 'next']) {
    let resolveCatalog;
    const { win, doc, elements, submit, calls } = mountedHarness(params => {
      if (params.get('query') || Number(params.get('offset'))) {
        return new Promise(resolve => { resolveCatalog = resolve; });
      }
      return { items: [{ id: 'article_A', label: '文章 A' }], total: 31 };
    });
    await flush();
    elements.readingStudyAssignmentPassage.value = 'article_A';
    elements.readingStudyAssignmentPassage.fire('change');
    elements.taskStudent.value = students[0].name;
    doc.getElementById('taskDate').value = input.date;
    elements.readingStudyAssignmentRepeatCheck.checked = true;
    if (change === 'search') {
      elements.readingStudyAssignmentSearch.value = 'B';
      elements.readingStudyAssignmentSearch.fire('input');
    } else elements.readingStudyAssignmentNext.fire('click');
    assert.equal(submit.disabled, true, 'assignment waits until the catalog has settled');
    await win.readingStudyAssignment.publish();
    assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);
    resolveCatalog({ items: [{ id: 'article_B', label: '文章 B' }], total: 31, offset: change === 'next' ? 30 : 0 });
    await flush();
    assert.equal(elements.readingStudyAssignmentPassage.value, '');
    assert.equal(elements.readingStudyAssignmentSelection.textContent, '');
    assert.equal(elements.readingStudyAssignmentRepeatCheck.checked, false);
    await win.readingStudyAssignment.publish();
    assert.match(elements.readingStudyAssignmentStatus.textContent, /选择一篇/);
    assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);
    elements.readingStudyAssignmentPassage.value = 'article_B';
    elements.readingStudyAssignmentPassage.fire('change');
    await win.readingStudyAssignment.publish();
    const published = calls.find(call => call.url.endsWith('/commit'));
    assert.equal(JSON.parse(published.options.body).rows[0].form.passage_id, 'article_B');
  }
});

test('publishing rechecks the visible selection even if change was not fired', async () => {
  const { win, doc, elements, calls } = mountedHarness();
  await flush();
  elements.readingStudyAssignmentPassage.value = 'synthetic_p1';
  elements.readingStudyAssignmentPassage.fire('change');
  elements.taskStudent.value = students[0].name;
  doc.getElementById('taskDate').value = input.date;
  elements.readingStudyAssignmentPassage.value = '';
  await win.readingStudyAssignment.publish();
  assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);
  assert.equal(elements.readingStudyAssignmentSelection.textContent, '');
  assert.match(elements.readingStudyAssignmentStatus.textContent, /选择一篇/);
});

test('typing immediately clears selection and blocks publishing throughout debounce and stale responses', async () => {
  const pending = [];
  const { win, doc, elements, submit, calls, runTimers } = mountedHarness(params => {
    if (!params.get('query')) return { items: [{ id: 'article_A', label: '文章 A' }], total: 1 };
    return new Promise(resolve => pending.push({ query: params.get('query'), resolve }));
  }, { manualTimers: true });
  await flush();
  elements.readingStudyAssignmentPassage.value = 'article_A';
  elements.readingStudyAssignmentPassage.fire('change');
  elements.taskStudent.value = students[0].name;
  doc.getElementById('taskDate').value = input.date;
  elements.readingStudyAssignmentRepeatCheck.checked = true;

  elements.readingStudyAssignmentSearch.value = 'old';
  elements.readingStudyAssignmentSearch.fire('input');
  assert.equal(pending.length, 0, 'the debounce timer has not fired');
  assert.equal(elements.readingStudyAssignmentPassage.value, '');
  assert.equal(elements.readingStudyAssignmentSelection.textContent, '');
  assert.equal(elements.readingStudyAssignmentRepeatCheck.checked, false);
  assert.equal(elements.readingStudyAssignmentPassage.disabled, true);
  assert.equal(submit.disabled, true);
  await win.readingStudyAssignment.publish();
  assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);

  runTimers();
  assert.equal(pending[0].query, 'old');
  elements.readingStudyAssignmentSearch.value = 'new';
  elements.readingStudyAssignmentSearch.fire('input');
  pending[0].resolve({ items: [{ id: 'article_A', label: '过时文章 A' }], total: 1 });
  await flush();
  assert.equal(submit.disabled, true, 'an older response cannot unlock the newer debounce window');
  assert.equal(elements.readingStudyAssignmentPassage.children.length, 1, 'old options stay cleared');
  await win.readingStudyAssignment.publish();
  assert.equal(calls.filter(call => call.url.endsWith('/preview')).length, 0);

  runTimers();
  assert.equal(pending[1].query, 'new');
  pending[1].resolve({ items: [{ id: 'article_B', label: '文章 B' }], total: 1 });
  await flush();
  assert.equal(submit.disabled, false);
  assert.equal(elements.readingStudyAssignmentPassage.value, '');
  elements.readingStudyAssignmentPassage.value = 'article_B';
  elements.readingStudyAssignmentPassage.fire('change');
  await win.readingStudyAssignment.publish();
  assert.equal(JSON.parse(calls.find(call => call.url.endsWith('/commit')).options.body).rows[0].form.passage_id, 'article_B');
});
