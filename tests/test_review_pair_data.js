'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const {build, buildVerified} = require('../static/js/review_pair_data.js');
const jfdr = require('../static/listening_tests/jfdr6_test1.json');
const jijing = require('../static/listening_jijing/parts/jijing_10_test_22_part_2_1664.json');
const cambridge = require('../static/listening_tests/ielts10_test2.json');

function pageLines(section) {
  const values = section.transcript ? section.transcript.map(row => row.en) : section.content.map(row => row.en_text);
  return values.filter(line => typeof line === 'string' && line.trim());
}

function released(data, number) {
  for (const section of data.sections || [data]) {
    const lines = pageLines(section);
    for (const group of section.groups) {
      const q = (group.questions || group.items).find(item => Number(item.number) === number);
      if (q) return {q, group, lines, material: data.id};
    }
  }
  assert.fail('missing fixture');
}

for (const [data, number, expectedCue, expectedPhrase] of [
  [jfdr, 10, 'next to', 'beside'],
  [jijing, 14, 'unemployed', 'without a job'],
  [cambridge, 8, 'parking places for bicycles', 'places to leave your bikes']
]) {
  test(data.id + ' Q' + number + ' shows literal evidence from both sides', async () => {
    const input = released(data, number);
    const original = JSON.stringify(input);
    assert.deepEqual(build(input).pairs, []);
    const {prompt, pairs} = await buildVerified(input);
    assert.equal(pairs.length, 1);
    const [{cue, phrase, line}] = pairs;
    assert.equal(cue, expectedCue);
    assert.equal(phrase, expectedPhrase);
    assert.ok(prompt.includes(cue));
    assert.ok(input.lines.includes(line) && line.includes(phrase));
    assert.equal(JSON.stringify(input), original);
  });
}

test('requires the reviewed material, question and explicit explanation', async () => {
  const input = released(jfdr, 10);
  const {q} = input;
  for (const changes of [
    {material: undefined},
    {material: 'another_test'},
    {q: {...q, number: 9}},
    {q: {...q, analysis: ''}},
    {q: {...q, analysis: q.analysis.replace('替换了', '不等于')}},
    {q: {...q, analysis: '不是同义：' + q.analysis}}
  ]) {
    assert.deepEqual((await buildVerified({...input, ...changes})).pairs, []);
  }
});

test('does not match missing, partial, repeated or unrelated transcript lines', async () => {
  const input = released(jfdr, 10);
  for (const lines of [[], ['besides'], ['next to'], ['beside', 'beside another place'], [null]]) {
    assert.deepEqual((await buildVerified({...input, lines})).pairs, []);
  }
});

test('context includes the complete correct choice and never a distractor', async () => {
  const input = released(jijing, 14);
  const {q} = input;
  const {prompt} = build(input);
  assert.ok(prompt.includes(q.title));
  for (const o of q.options) assert.equal(prompt.includes(o.content), o.title === q.answer);
  const changed = await buildVerified({...input, q: {...q, answer: 'B'}});
  assert.ok(!changed.prompt.includes('unemployed'));
  assert.deepEqual(changed.pairs, []);
});

test('retains only unambiguous shared choices for manual comparison', () => {
  const q = {number: 1, answer: 'A,C', analysis: 'quiet 和 silent 是同义词'};
  const group = {question_title: 'Which TWO?', collect_option: {list: [
    {title: 'A', content: 'a quiet room'}, {title: 'B', content: 'discard'},
    {title: 'C', content: 'a view'}
  ]}};
  assert.deepEqual(build({q, group, lines: ['silent']}), {
    prompt: 'Which TWO?\na quiet room\na view', pairs: []
  });
  group.collect_option.list.push({title: 'A', content: 'duplicate'});
  assert.equal(build({q, group}).prompt, 'Which TWO?\na view');
});

test('limits table prompts to the relevant cell and headings', () => {
  const group = {table: {render: {version: 1, rows: [
    [{text: 'Place', is_header: true, column_index: 0}, {text: 'Cost', is_header: true, column_index: 1}],
    [{text: 'Museum', column_index: 0}, {text: 'Adults: $4$', column_index: 1}],
    [{text: 'Gallery', column_index: 0}, {text: 'Children: $5$', column_index: 1}]
  ]}}};
  const {prompt} = build({q: {id: 4}, group});
  assert.equal(prompt, 'Cost\nMuseum\nAdults: 【 】');
});

test('only a marked heading can supply context to a blank-only bullet', () => {
  const q = {id: 42};
  const group = {collect: '<b>Facilities:</b>\n• Parking\n• $42$'};
  assert.equal(build({q, group}).prompt, 'Facilities:\n• 【 】');
  assert.equal(build({q, group: {collect: '• Parking\n• $42$'}}).prompt, '');
  assert.deepEqual(build({q, group: {img_url: 'image'}}), {prompt: '', pairs: []});
});

test('same-length edits and an unrelated line with the same phrase require a new review', async () => {
  const input = released(jfdr, 10);
  const {q} = input;
  const analysis = q.analysis.replace('此处替换较简单', '这个替换是错的');
  assert.notEqual(analysis, q.analysis);
  assert.equal(analysis.length, q.analysis.length);
  const changed = await buildVerified({...input, q: {...q, analysis}});
  assert.deepEqual(changed, build(input));
  const moved = await buildVerified({...input, lines: ['A garden beside the school.']});
  assert.deepEqual(moved, build(input));
});

test('title, correct choice and other choices must still match their approved versions', async () => {
  const input = released(jijing, 14);
  const {q} = input;
  for (const key of ['title', 'A', 'B']) {
    const question = {...q};
    if (key === 'title') question.title += '?';
    else question.options = q.options.map(o => o.title === key ? {...o, content: o.content + '!'} : o);
    const change = {...input, q: question};
    assert.deepEqual(await buildVerified(change), build(change));
  }
});

test('Web Crypto is required for automatic pairs, optional for manual comparison', async () => {
  const script = fs.readFileSync(require.resolve('../static/js/review_pair_data.js'), 'utf8');
  const input = released(jfdr, 10);
  const webcrypto = require('node:crypto').webcrypto;
  for (const crypto of [undefined, {subtle: {digest: async () => {throw Error('unavailable');}}}, webcrypto]) {
    const window = {PracticeTable: require('../static/js/practice_table.js')};
    vm.runInNewContext(script, {window, TextEncoder, crypto});
    const model = await window.SagePairData.buildVerified(input);
    assert.equal(model.prompt, build(input).prompt);
    assert.equal(model.pairs.length, crypto === webcrypto ? 1 : 0);
  }
});

test('reviewed corpus retains its evidence with both paper and audio sidecar transcripts', async t => {
  const sources = [
    ['listening_tests', /^jfdr\d+_test\d+\.json$/, 84, 100],
    ['listening_jijing/parts', /\.json$/, 26, 27],
    ['listening_tests', /^ielts\d+_test\d+\.json$/, 51, 51]
  ];
  for (const [folder, pattern, expectedQuestions, expectedPairs] of sources) {
    const directory = path.resolve(__dirname, '../static', folder);
    let count = 0, missing = 0, linked = 0, total = 0;
    for (const file of fs.readdirSync(directory).filter(name => pattern.test(name))) {
      const data = JSON.parse(fs.readFileSync(path.join(directory, file), 'utf8'));
      for (const section of data.sections || [data]) {
        const lines = pageLines(section);
        let alternate;
        if (section.transcript) {
          const file = path.join(directory, '../listening', section.audio.replace(/\.mp3$/, '.json'));
          const sidecar = JSON.parse(fs.readFileSync(file, 'utf8'));
          alternate = sidecar.parts.flatMap(part => part.segments).map(row => row.text?.trim()).filter(Boolean);
        }
        for (const group of section.groups) {
          for (const q of group.questions || group.items) {
            const input = {q, group, lines, material: data.id};
            const {prompt, pairs} = await buildVerified(input);
            if (alternate && pairs.length) {
              const other = await buildVerified({...input, lines: alternate});
              assert.equal(other.pairs.length, pairs.length, data.id + '#' + q.number);
              for (const pair of other.pairs) assert.ok(alternate.includes(pair.line));
            }
            count++;
            if (!prompt) missing++;
            if (pairs.length) linked++;
            for (const {cue, phrase, line} of pairs) {
              const label = data.id + '#' + q.number;
              assert.ok(prompt.includes(cue), label);
              assert.ok(lines.includes(line) && line.includes(phrase), label);
              assert.notEqual(cue.toLowerCase(), phrase.toLowerCase(), label);
              total++;
            }
          }
        }
      }
    }
    t.diagnostic(pattern + ' questions=' + count + ' withoutPrompt=' + missing +
      ' linked=' + linked + ' pairs=' + total);
    assert.equal(linked, expectedQuestions);
    assert.equal(total, expectedPairs);
  }
});
