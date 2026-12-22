'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {highlightPath, questionList} = require('../static/js/reading_v2.js');

function draft(owner, paper, task, scope, round) {
  return {
    key: ['paper-v2', owner, 'reading', paper, task, scope, round, 'answers'].join(':'),
    persist() {},
    payload: {owner_key: owner, round_id: round}
  };
}

test('highlights follow the draft round across reload and keep every scope separate', () => {
  const base = ['reader', 'book', 'free', 0, 'r1'];
  const variants = [base, ...['other', 'paper', '13', 2, 'r2'].map((value, i) => {
    const v = base.slice();
    v[i] = value;
    return v;
  })];
  const paths = variants.map(v => highlightPath({owner: v[0]}, draft(...v)));
  assert.equal(new Set(paths).size, variants.length);
  assert.ok(paths.every(Boolean));
  assert.equal(paths[0], 'paper-v2:reader:reading:book:free:0:r1');
  assert.equal(paths[0], highlightPath({owner: 'reader'}, draft(...base)));
});

test('no unowned, stale, read-only, mismatched or legacy highlight store', () => {
  const resume = draft('reader', 'book', 'free', 0, 'r1');
  const account = {owner: 'reader'};
  for (const invalid of [null, {}, {owner: ''}, {owner: 'other'}, {...account, stale: true}]) {
    assert.equal(highlightPath(invalid, resume), null);
  }
  for (const invalid of [null, {}, {...resume, persist: null}, {...resume, key: '/reading/test/book'},
    {...resume, key: resume.key.replace('r1', 'r2')}, {...resume, key: resume.key.replace('reader', 'other')}]) {
    assert.equal(highlightPath(account, invalid), null);
  }
});

test('card preserves passage, raw numbers, partial answers and review marks independently', () => {
  const paper = [
    {passage: 2, groups: [{questions: [{id: 3, number: 22}]}, {questions: [{id: 4, number: '23-24'}]}]},
    {passage: 3, groups: [{questions: [{id: 9, number: 27}]}]}
  ];
  const result = questionList(paper, {3: ' A ', 4: ' ', 9: 'B,C'}, new Set(['3', '4']));
  assert.deepEqual(result, [
    {passage: 2, items: [
      {id: '3', number: '22', answered: true, flagged: true},
      {id: '4', number: '23-24', answered: false, flagged: true}
    ]},
    {passage: 3, items: [{id: '9', number: '27', answered: true, flagged: false}]}
  ]);
});
