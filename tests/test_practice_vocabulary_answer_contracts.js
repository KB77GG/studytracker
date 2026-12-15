const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const C = require('../static/js/practice_vocabulary_core.js');

function choice(kind, label, target = '') {
  return {
    mode: 'context_choice', correction_required: true, revealed_answer: label,
    question: {
      mode: 'context_choice', kind, prompt: { target_word: target },
      options: [{ id: 'correct', label }, { id: 'wrong', label: 'different answer' }],
    },
  };
}

test('revealed meaning correction accepts equivalent width, separator spacing and Chinese whitespace', () => {
  const q = choice('meaning_choice', '可见；看得见');
  for (const text of ['可见;看得见', ' 可见 ; 看得见 ', '可 见；看 得 见', '可见；看得见'])
    assert.equal(C.correctionValue(q, text), 'correct', text);
  for (const text of ['不可见;看得见', '可见', '看得见', '可见；看不见', '我觉得可见；看得见'])
    assert.notEqual(C.correctionValue(q, text), 'correct', text);
});

test('format tolerance preserves lexical punctuation and word boundaries', () => {
  const q = choice('meaning_choice', 'ice cream; dessert');
  assert.equal(C.correctionValue(q, 'ICE CREAM； DESSERT'), 'correct');
  for (const text of ['icecream; dessert', 'ice cream dessert', 'ice cream: dessert'])
    assert.notEqual(C.correctionValue(q, text), 'correct', text);
});

test('normalized meaning mapping requires an explicitly revealed correction', () => {
  for (const changes of [{ correction_required: false }, { revealed_answer: null }]) {
    const q = { ...choice('meaning_choice', '可见；看得见'), ...changes };
    assert.equal(C.correctionValue(q, '可见;看得见'), '可见;看得见');
  }
  const q = choice('meaning_choice', '可见；看得见');
  q.question.options.push({ id: 'collision', label: '可见;看得见' });
  assert.equal(C.correctionValue(q, '可见 ; 看得见'), '可见 ; 看得见');
  assert.equal(C.correctionValue(choice('meaning_choice', ''), '   '), '');
});

test('single displayed slash alternatives are complete accepted collocations', () => {
  const q = choice('collocation_choice', '____ training/care/study', 'intensive');
  for (const text of [
    'intensive', 'intensive training/care/study', '____ training/care/study',
    'intensive training', 'intensive care', 'intensive study', ' INTENSIVE   CARE ',
  ]) assert.equal(C.correctionValue(q, text), 'correct', text);
  for (const text of [
    'training', 'intensive treatment', 'intensive training care', 'intensive training/care',
    'very intensive training', 'intensive study now', 'intensivecare', 'study intensive',
  ]) assert.notEqual(C.correctionValue(q, text), 'correct', text);
});

test('slash alternatives can occur before, after and at multiple tokens around the target', () => {
  const q = choice('collocation_choice', 'paint/draw a/the ____ for/with friends/family', 'portrait');
  for (const verb of ['paint', 'draw'])
    for (const article of ['a', 'the'])
      for (const preposition of ['for', 'with'])
        for (const person of ['friends', 'family'])
          assert.equal(C.correctionValue(q, `${verb} ${article} portrait ${preposition} ${person}`), 'correct');
  assert.notEqual(C.correctionValue(q, 'paint a portrait at school'), 'correct');
  assert.notEqual(C.correctionValue(q, 'paint/the portrait for friends'), 'correct');
});

test('collocation alternatives support multiword targets and typographic apostrophes', () => {
  const q = choice('collocation_choice', 'a ____ system/order', 'civil law');
  assert.equal(C.correctionValue(q, 'a civil law order'), 'correct');
  assert.equal(C.correctionValue(q, 'civil law'), 'correct');
  const apostrophe = choice('collocation_choice', "____ a friend/student's plan", 'support');
  assert.equal(C.correctionValue(apostrophe, 'support a student’s plan'), 'correct');
});

test('hidden or missing collocation answers do not acquire an option mapping', () => {
  for (const changes of [{ correction_required: false }, { revealed_answer: null }]) {
    const q = { ...choice('collocation_choice', '____ training/care/study', 'intensive'), ...changes };
    for (const answer of ['intensive', 'intensive training'])
      assert.equal(C.correctionValue(q, answer), answer);
  }
  const q = choice('collocation_choice', '____ training/care/study', 'intensive');
  q.question.options = [{ id: 'wrong', label: 'other ____' }];
  assert.equal(C.correctionValue(q, 'intensive training'), 'intensive training');
});

test('alternative matching is bounded and does not expand all combinations', () => {
  const q = choice('collocation_choice', '____ ' + Array(20).fill('a/b').join(' '), 'word');
  assert.equal(C.correctionValue(q, 'word ' + Array(20).fill('b').join(' ')), 'correct');
  q.revealed_answer = q.question.options[0].label = '____ ' + Array(100).fill('a/b').join(' ');
  const long = 'word ' + Array(100).fill('b').join(' ');
  assert.equal(C.correctionValue(q, long), long);
});

test('first-answer choices still submit the selected option without correcting it', () => {
  const q = choice('collocation_choice', '____ training/care/study', 'intensive');
  assert.equal(C.answerValue(q, 'intensive', 1), 'wrong');
  assert.equal(C.answerValue(q, 'intensive', -1), '');
});

function renderHarness() {
  class Element {
    constructor(tag) {
      this.tagName = tag.toUpperCase(); this.children = []; this.dataset = {};
      this.style = {}; this.attrs = {}; this._text = '';
    }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(x => x.textContent).join(''); }
    get childNodes() { return this.children; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this._text = ''; this.children = children; }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    focus() {}
    closest() { return null; }
    walk() { return [this, ...this.children.flatMap(x => x.walk())]; }
    querySelectorAll(selector) {
      return this.walk().slice(1).filter(node =>
        selector === 'button' ? node.tagName === 'BUTTON' :
        selector.startsWith('#') ? node.id === selector.slice(1) :
        selector.startsWith('.') ? String(node.className || '').split(' ').includes(selector.slice(1)) : false);
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  }
  const ids = Object.fromEntries(
    ['pv-stage', 'pv-bar', 'pv-chips', 'pv-title', 'pv-rail', 'pv-save', 'pv-toast'].map(id => [id, new Element('div')]),
  );
  const document = {
    activeElement: null, createElement: tag => new Element(tag),
    createTextNode(text) { const node = new Element('#text'); node.textContent = text; return node; },
    getElementById: id => ids[id] || ids['pv-stage'].walk().find(node => node.id === id) || null,
    querySelectorAll: selector => ids['pv-stage'].querySelectorAll(selector),
  };
  const window = { PracticeVocabularyCore: C };
  for (const name of ['render_details', 'render'])
    vm.runInNewContext(fs.readFileSync(require.resolve(`../static/js/practice_vocabulary_${name}.js`), 'utf8'),
      { window, document, clearTimeout, setTimeout });
  return { view: new window.PracticeVocabularyView(), stage: ids['pv-stage'] };
}

test('English-to-Chinese questions show unselected options and no Chinese text field', () => {
  for (const state of ['question', 'review_question']) {
    const { view, stage } = renderHarness();
    const q = { mode: 'en_to_zh', question: { mode: 'en_to_zh', prompt: { word: 'bank' },
      options: [{ id: 'a', label: '银行' }, { id: 'b', label: '温度' }] } };
    view.show({ state, q, data: { task: {}, flow: {} }, draft: '旧草稿', selected: -1 });
    assert.ok(stage.textContent.includes('看词选义'));
    assert.ok(stage.textContent.includes('bank'));
    assert.ok(stage.textContent.includes('银行'));
    assert.equal(stage.querySelectorAll('.pv-opt').length, 2);
    assert.ok(stage.querySelectorAll('.pv-opt').every(node => node.attrs['aria-checked'] === 'false'));
    assert.ok(!stage.walk().some(node => node.tagName === 'INPUT'));
    assert.doesNotMatch(stage.textContent, /填写|旧草稿|正确答案/);
  }
});

test('word, audio and contextual meaning corrections all use options', () => {
  for (const state of ['correction', 'review_correction']) {
    for (const mode of ['en_to_zh', 'audio_to_zh', 'context_choice']) {
      const { view, stage } = renderHarness(), q = choice('meaning_choice', '银行');
      q.mode = q.question.mode = mode;
      view.show({ state, q, data: { task: {}, flow: {} }, draft: '', selected: -1 });
      assert.equal(stage.querySelectorAll('.pv-opt').length, 2);
      assert.match(stage.textContent, /重新选择正确释义/);
      assert.ok(!stage.walk().some(node => node.tagName === 'INPUT'));
    }
  }
});

test('meaning choices always identify the target and treat unaligned examples as reference', () => {
  for (const state of ['question', 'review_question']) {
    for (const word of ['bank', 'run']) {
      const { view, stage } = renderHarness(), q = choice('meaning_choice', '银行', word);
      q.question.prompt.sentence = 'She ran to the station yesterday.';
      q.question.prompt.instruction = '根据句意选择目标词在此处的正确词义';
      view.show({ state, q, data: { task: {}, flow: {} }, draft: '', selected: -1 });
      assert.ok(stage.textContent.includes('目标词：' + word));
      assert.ok(stage.textContent.includes('参考例句'));
      assert.ok(stage.textContent.includes(q.question.prompt.sentence));
      assert.ok(stage.textContent.includes('选择目标词的中文释义。'));
      assert.ok(!stage.textContent.includes('在此处'));
    }
  }
});

test('target labels are literal text and collocation instructions remain intact', () => {
  const { view, stage } = renderHarness(), q = choice('collocation_choice', '____ on', '<img src=x>');
  q.question.prompt.instruction = '选择本词书收录的目标搭配';
  view.show({ state: 'question', q, data: { task: {}, flow: {} }, draft: '', selected: -1 });
  assert.ok(stage.textContent.includes('目标词：<img src=x>'));
  assert.ok(stage.textContent.includes('选择本词书收录的目标搭配'));
  assert.equal(stage.walk().some(node => node.tagName === 'IMG'), false);
});

test('bilingual material and feedback preserve paired order and render content as text', () => {
  const material = {word:'reserve', usage_pattern:'reserve a table/seat; nature reserve; in reserve',
    usage_pattern_glosses:[{en:'reserve a table/seat',zh:'预订餐桌／座位'}, {en:'nature reserve',zh:'自然保护区'}, {en:'in reserve',zh:'留作备用 <img src=x>'}]};
  for (const state of ['familiarity', 'feedback', 'review_feedback']) {
    const {view,stage}=renderHarness();
    view.show({state, q:{mode:'en_to_zh'}, familiarIndex:0,
      feedback:{is_correct:false,student_answer:'wrong',answer_feedback:material},
      data:{task:{}, flow:{phase:'familiarity',familiarity:[material]}}});
    const rows=stage.querySelectorAll('.pv-collocation-row');
    assert.equal(rows.length,3);
    assert.equal(rows[0].children[0].textContent,'reserve a table/seat');
    assert.equal(rows[0].children[1].textContent,'预订餐桌／座位');
    assert.ok(rows[2].textContent.includes('<img src=x>'));
    assert.equal(stage.walk().some(node=>node.tagName==='IMG'),false);
  }
});

test('missing or mismatched Chinese never hides the original English or shows an empty pair', () => {
  for (const glosses of [null, [], [{en:'other phrase',zh:'错误释义'}], [{en:'depend on',zh:''}]]) {
    const {view,stage}=renderHarness();
    view.show({state:'feedback',q:{mode:'en_to_zh'},data:{task:{},flow:{}},
      feedback:{answer_feedback:{word:'depend',usage_pattern:'depend on',usage_pattern_glosses:glosses}}});
    assert.equal(stage.querySelectorAll('.pv-collocation-row').length,0);
    assert.ok(stage.textContent.includes('depend on'));
    assert.ok(!stage.textContent.includes('错误释义'));
  }
});
