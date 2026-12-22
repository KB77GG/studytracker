'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {reviewModel} = require('../static/js/paper.js');

// paper.js looks up the same result row for every question in a shared unit.
// The row identity, not the displayed number or answer, ties the slots together.
function unit(state, numbers, awarded) {
  const row = Object.freeze({awarded, marks: numbers.length});
  return numbers.map(number => Object.freeze({q: {number}, state, row}));
}

test('one partially correct pair counts once and reports its actual points on either slot', () => {
  const pair = unit('partial', [11, 12], 1);
  const [wrong] = unit('wrong', [14], 0);
  const blanks = [13, 15, 16, 17, 18, 19, 20].flatMap(n => unit('blank', [n], 0));
  const items = Object.freeze([...pair, wrong, ...blanks]);
  for (const selected of pair) {
    const result = reviewModel(items, selected);
    assert.deepEqual(result.leads, [pair[0]]);
    assert.equal(result.currentLead, pair[0]);
    assert.equal(result.points, '1/2 分');
    assert.equal(result.note, '第 11–12 题共用一组，得 1/2 分');
  }
  for (const selected of [wrong, blanks[0]]) {
    const result = reviewModel(items, selected);
    assert.equal(result.currentLead, undefined);
    assert.equal(result.points, undefined);
    assert.equal(result.note, '第 11–12 题共用一组，得 1/2 分');
  }
});

test('a whole paper keeps distinct groups in print order and navigates by group', () => {
  const a = unit('partial', [11, 12], 1);
  const b = unit('partial', ['21', '22', '23'], 2);
  const c = unit('partial', [32, 34], 1);
  const items = [...a, ...unit('right', [13], 1), ...b, ...c];
  const result = reviewModel(items, b[1]);
  assert.deepEqual(result.leads, [a[0], b[0], c[0]]);
  assert.equal(result.currentLead, b[0]);
  assert.equal(result.points, '2/3 分');
  assert.equal(result.note, '第 11–12 题共用一组，得 1/2 分。第 21–23 题共用一组，得 2/3 分。第 32、34 题共用一组，得 1/2 分');
});

test('a fully correct pair, a completely wrong pair and a blank do not introduce partial credit', () => {
  const items = [...unit('right', [11, 12], 2), ...unit('wrong', [13, 14], 0), ...unit('blank', [15], 0)];
  for (const selected of items) assert.equal(reviewModel(items, selected), null);
});

test('only filtered saved attempts start with the most relevant non-full-credit category',()=>{
  const {initialReviewFilter} = require('../static/js/paper.js');
  const params = new URLSearchParams({history_attempt:'81',practice_return:'/practice/app/#review-all?needs=1&at=81'});
  const choose=(...states)=>initialReviewFilter(params,states.map(state=>({state})));
  assert.equal(choose('blank','partial','wrong'),'wrong');
  assert.equal(choose('blank','partial','right'),'partial');
  assert.equal(choose('right','blank'),'blank');
  assert.equal(choose('right'),'all');
  params.delete('history_attempt');
  assert.equal(choose('wrong'),'all');
  params.set('history_attempt','81');
  params.set('practice_return','/practice/app/#review-listening?at=81');
  assert.equal(choose('wrong'),'all');
  params.set('filter','wrong');
  assert.equal(choose('blank'),'wrong');
});

test('only unique released quotes are located when the student cannot play audio',()=>{
  const {textEvidence} = require('../static/js/paper.js');
  const section={audio_timeline:{fingerprint:'one'},transcript:[
    {en:'Yes.'},{en:'This is the only time.'},{en:'Yes.'},{en:'Tomorrow.'}
  ]};
  const audio_review={available:true,timeline_fingerprint:'one',
    evidence:['Yes.','Tomorrow.','This is the only time.','Not there.'].map(text=>({text}))};
  assert.deepEqual(textEvidence({audio_review},section),[1,3]);
  for(const extra of [{available:false},{timeline_fingerprint:'changed'},{evidence:null}]){
    assert.deepEqual(textEvidence({audio_review:{...audio_review,...extra}},section),[]);
  }
});
