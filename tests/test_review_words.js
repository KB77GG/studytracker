const test = require('node:test');
const assert = require('node:assert/strict');
const {words} = require('../static/js/review_words.js');
test('sentence order, contractions, punctuation and case-insensitive deduplication', () => {
  assert.deepEqual(words("I can’t go. Well-known, well-known — can't we?"), ["can't", "go", "well-known", "we"]);
});
test('skip unsupported sizes and non-English text', () => {
  assert.deepEqual(words('123 日期 - ' + 'a'.repeat(41)), []);
  assert.deepEqual(words(null), []);
});
