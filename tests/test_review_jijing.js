'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require.resolve('../static/js/review_jijing.js'), 'utf8');

function receipt() {
  return {
    ok: true, attempt_id: 42, material_version: 'f'.repeat(16),
    submission: {test_id: 'demo'},
    review: {
      id: 'demo',
      content: [{en_text: 'Find the park.', cn_text: '不传中文'}, {en_text: ''}, {}],
      groups: [{items: [{number: 1, title: 'Locate the park', analysis: 'A'},
                        {number: 2, title: 'Locate the station', analysis: 'B'}]}]
    }
  };
}

function setup() {
  function element() {
    return {
      children: [], append(item) { this.children.push(item); },
      set textContent(value) { this.children = []; },
      get childElementCount() { return this.children.length; },
      remove() {}
    };
  }
  const views = [], calls = [], disposed = [];
  const tab = {hidden: true, classList: {contains: () => views.at(-1) === 'analysis'}};
  const root = element();
  const document = {
    getElementById: () => root, querySelector: () => tab,
    body: {hasAttribute: () => true}, createElement: element
  };
  const window = {scrollTo() {}, PracticeAccount: {stale: false}, SageListeningPairs: {
    mount(options) { calls.push(options); return () => disposed.push(options); }
  }};
  vm.runInNewContext(source, {document, window});
  const review = window.SageJijingReview;
  const showTab = name => views.push(name);
  const show = (data, historyId) => review.show(data, 'demo', historyId, showTab);
  return {window, tab, root, show, showTab, calls, disposed, review, views};
}

test('only verified personal results pass the original question, group and English lines', () => {
  const {show, tab, root, calls, views} = setup();
  const data = receipt();
  show(data, 42);
  assert.deepEqual(views, ['analysis']);
  assert.equal(tab.hidden, false);
  assert.equal(root.childElementCount, 2);
  assert.equal(calls.length, 2);
  assert.notEqual(calls[0].box, calls[1].box);
  calls.forEach(({q, group, lines, material}, i) => {
    assert.equal(q, data.review.groups[0].items[i]);
    assert.equal(group, data.review.groups[0]);
    assert.deepEqual(Array.from(lines), ['Find the park.']);
    assert.equal(material, 'demo');
  });
});

test('unknown edition, other materials, other attempts, shared grading and stale accounts close review', () => {
  const {window, show, tab, calls, root} = setup();
  for (const changes of [
    {ok: false}, {review: null}, {review_unavailable: 'version_unverified'}, {synced: false},
    {material_version: null}, {material_version: 'bad'}, {attempt_id: null}, {attempt_id: 0},
    {attempt_id: 43}, {submission: {test_id: 'other'}}, {review: {...receipt().review, id: 'other'}}
  ]) {
    show({...receipt(), ...changes}, 42);
    assert.equal(tab.hidden, true);
  }
  window.PracticeAccount.stale = true;
  show(receipt(), 42);
  assert.equal(root.childElementCount, 0);
  assert.equal(calls.length, 0);
});

test('a new submission stays on the score, edits hide its entry, redo disposes all questions', () => {
  const {show, showTab, tab, review, views, disposed, root} = setup();
  show({...receipt(), synced: true}, null);
  assert.deepEqual(views, []);
  review.setCurrent(false);
  assert.equal(tab.hidden, true);
  assert.equal(review.open(showTab), false);
  review.setCurrent(true);
  assert.equal(review.open(showTab), true);
  review.clear(showTab);
  assert.deepEqual(views, ['analysis', 'practice']);
  assert.equal(tab.hidden, true);
  assert.equal(disposed.length, 2);
  assert.equal(root.childElementCount, 0);
});

test('a missing transcript or unavailable optional component still allows ordinary analysis', () => {
  for (const mode of ['empty', 'missing', 'throws']) {
    const {window, show, root, tab, calls} = setup();
    const data = receipt();
    if (mode === 'empty') data.review.content = [];
    if (mode === 'missing') delete window.SageListeningPairs;
    if (mode === 'throws') window.SageListeningPairs.mount = () => {throw Error('optional');};
    show(data, 42);
    assert.equal(calls.length, 0);
    assert.equal(tab.textContent, '解析');
    assert.equal(root.childElementCount, 2);
  }
});

test('broken optional cleanup cannot prevent a later submission', () => {
  const {window, show, showTab, review, root, tab} = setup();
  window.SageListeningPairs.mount = () => () => { throw Error('cleanup'); };
  show(receipt(), 42);
  review.clear(showTab);
  assert.equal(root.childElementCount, 0);
  assert.equal(tab.hidden, true);
});
