'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {buildReading, questionText, substitutions, sentenceRows} = require('../static/js/review_reading.js');

const passage = (...lines) => ({
  content: {paragraphs: lines.map((text, i) => ({label: String.fromCharCode(65 + i), text}))}
});
const paper = passage('Dr. Finch took notes. The birds returned. The lake was quiet.', 'No nests were found.');
const ref = {sentence: 'The birds returned.', translation: '鸟儿回来了。', target_para: 9, index: 990};

test('finds the literal evidence with both neighbours, ignoring stale source offsets', () => {
  const q = {central_sentences: [ref]};
  const before = JSON.stringify({paper, q});
  const {rows, evidence} = buildReading(q, paper);
  assert.deepEqual(evidence, [1]);
  assert.deepEqual(rows.map(row => row.line), [
    'Dr. Finch took notes.', 'The birds returned.', 'The lake was quiet.', 'No nests were found.'
  ]);
  assert.equal(rows[1].location, 'A 段 · 第 2 句');
  assert.equal(rows[1].refs[0].translation, ref.translation);
  assert.equal(rows[2].refs.length, 0);
  assert.equal(JSON.stringify({paper, q}), before);
});

test('multiple evidence sentences retain annotation order without duplicates', () => {
  const extra = {sentence: 'No nests were found.', translation: '没有发现鸟巢。'};
  const q = {central_sentences: {sentences: ['A missing line.'], central_sentences: [extra, ref, extra]}};
  const {rows, evidence} = buildReading(q, paper);
  assert.deepEqual(evidence, [3, 1]);
  assert.equal(rows[3].refs.length, 1);
  assert.equal(rows[3].refs[0].translation, extra.translation);
});

test('typed quotes and spacing can differ without replacing the original English', () => {
  const original = '“Listen,” said the keeper. That’s all.';
  const q = {central_sentences: {sentences: ['"Listen,"    said the keeper.', "That's all."]}};
  const {rows, evidence} = buildReading(q, passage(original));
  assert.deepEqual(evidence, [0, 1]);
  assert.equal(rows.map(r => r.line).join(' '), original);
  assert.ok(rows.every(r => !r.refs[0].translation));
});

test('never guesses a sentence on missing, nonliteral, repeated or partial-word annotations', () => {
  for (const value of [undefined, 'bad', {}, [null], [123], [{sentence: 'The birds remained.'}],
    [{sentence: 'turn'}], [{sentence: 'The'}], {sentences: 'bad'}]) {
    const model = buildReading({central_sentences: value}, paper);
    assert.deepEqual(model.evidence, []);
    assert.equal(model.rows.length, 4);
  }
  for (const p of [passage(ref.sentence, ref.sentence), passage(ref.sentence + ' ' + ref.sentence)]) {
    assert.deepEqual(buildReading({central_sentences: [ref]}, p).evidence, []);
  }
  assert.deepEqual(buildReading({central_sentences: [ref]}, {}).rows, []);
});

test('a translation spanning two sentences stays tied to the full quoted passage', () => {
  const quote = 'The birds returned. The lake was quiet.';
  const {rows, evidence} = buildReading({central_sentences: [{sentence: quote, translation: '两句的译文'}]}, paper);
  assert.deepEqual(evidence, [1, 2]);
  for (const index of evidence) {
    assert.deepEqual(rows[index].refs, [{quote, translation: '两句的译文'}]);
  }
});

test('does not silently choose between conflicting translations', () => {
  const model = buildReading({central_sentences: [ref, {...ref, translation: '另一种译法'}]}, paper);
  assert.equal(model.rows[1].refs[0].translation, '');
});

test('uses the current question in notes and tables and conceals other blanks', () => {
  const q = {id: 42};
  assert.equal(questionText(q, {collect: 'The $41$ flew.\n<b>The $42$</b> and $43$ vanished.'}),
    'The 【　】 and ____ vanished.');
  assert.equal(questionText(q, {table: {content: [['Date', 'Result'], ['August', '$42$ birds']]}}),
    'August · 【　】 birds');
  assert.equal(questionText({...q, title: 'A &amp; B'}, {title: 'Ignored'}), 'A & B');
  assert.equal(questionText(q, {desc: 'Select a heading'}), 'Select a heading');
});

test('pairs have to match the selected sentence even when two sentences share a keyword', () => {
  const pair = {synonym: 'birds', target_sen: [{target_sen: ref.sentence}]};
  const q = {locating_words: [{locating_word: 'wildlife', syn_ary: [pair, pair, {synonym: 'fish'}]}]};
  assert.deepEqual(substitutions(q, {line: ref.sentence}), ['wildlife → birds']);
  assert.deepEqual(substitutions(q, {line: 'The birds flew.'}), []);
});

test('fallback segmentation preserves titles, decimal numbers and context without Intl.Segmenter', () => {
  const rows = sentenceRows('Dr. Smith found 1.5 kg. Where? At the river.', null);
  assert.deepEqual(rows.map(r => r.line), ['Dr. Smith found 1.5 kg.', 'Where?', 'At the river.']);
});

test('only typographic spacing and dash variants may differ, while source text and offsets stay exact', () => {
  const line = 'A team – at sea – collected samples, twice.';
  const annotation = {sentence: 'A team-at sea-collected samples,twice.', translation: '两次采样'};
  const q = {central_sentences: [annotation]};
  const matched = buildReading(q, passage('One. ' + line + ' Three.'));
  assert.deepEqual(matched.evidence, [1]);
  assert.equal(matched.rows[1].refs[0].quote, line);
  assert.deepEqual(buildReading(q, passage(line, annotation.sentence)).evidence, []);
  for (const different of [line.replace('twice','once'), line.replace(',',''), line.replace('team','Team')]) {
    assert.deepEqual(buildReading(q, passage(different)).evidence, []);
  }
  assert.deepEqual(buildReading({central_sentences:['1.2 metres']}, passage('1. 2 metres')).evidence, []);
});
