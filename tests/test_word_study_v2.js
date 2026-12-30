'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const C = require('../static/js/practice_vocabulary_core.js');

// Run the production renderers with a small DOM. No transport, storage or page startup.
function harness({eligible = true, script = true} = {}) {
  class Element {
    constructor(tag) {
      this.tag = tag;
      this.children = [];
      this.attrs = {};
      this.dataset = {};
      this.style = {};
      this.listeners = {};
      this.text = '';
    }
    set textContent(text) { this.text = String(text); this.children = []; }
    get textContent() { return this.text + this.children.map(n => n.textContent).join(''); }
    get childNodes() { return this.children; }
    append(...nodes) { this.children.push(...nodes); }
    prepend(node) {
      if (typeof node === 'string') this.text = node + this.text;
      else this.children.unshift(node);
    }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    focus() { document.activeElement = this; }
    closest() { return null; }
    addEventListener(type, listener) { this.listeners[type] = listener; }
    matches(selector) {
      if (selector.startsWith('.')) return (this.className || '').split(' ').includes(selector.slice(1));
      if (selector.startsWith('#')) return this.id === selector.slice(1);
      if (selector === '[role="radio"][tabindex="0"]') return this.attrs.role === 'radio' && this.tabIndex === 0;
      if (selector === '[aria-checked="true"]') return this.attrs['aria-checked'] === 'true';
      if (selector === '[data-action="primary"]') return this.dataset.action === 'primary';
      return this.tag === selector;
    }
    querySelectorAll(selector) {
      return this.children.flatMap(n => [
        ...(selector.split(', ').some(s => n.matches(s)) ? [n] : []), ...n.querySelectorAll(selector),
      ]);
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  }
  const ids = {};
  for (const name of ['stage','bar','chips','title','rail','save','announcement']) ids['pv-' + name] = new Element('div');
  const document = {
    body: {hasAttribute: name => eligible && name === 'data-word-study-v2'},
    createElement: tag => new Element(tag),
    createTextNode(text) { const n = new Element('#text'); n.textContent = text; return n; },
    getElementById: id => ids[id] || ids['pv-stage'].querySelector('#' + id),
  };
  const window = {PracticeVocabularyCore: C};
  const load = name => vm.runInNewContext(
    fs.readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8'), {window, document},
  );
  for (const name of ['render_details','review','render']) load('practice_vocabulary_' + name);
  const Base = window.PracticeVocabularyView;
  if (script) load('word_study_v2');
  const view = new window.PracticeVocabularyView();
  const show = (state, values = {}) => {
    const model = {state, data: {}, draft: '', selected: -1, busy: false, ...values};
    const before = structuredClone(model);
    view.show(model);
    assert.deepEqual(model, before, 'presentation cannot write to the model');
  };
  const actions = () => view.bar.querySelectorAll('button').map(n => n.dataset.action);
  return {Base, window, document, ids, show, view, actions, stage: view.stage, rail: ids['pv-rail']};
}

const choice = {mode:'en_to_zh', question:{prompt:{word:'leaf'}, options:[
  {id:'a', label:'叶子'}, {id:'b', label:'树干'},
]}};
const writing = {mode:'zh_to_en', question:{prompt:{meaning:'叶子'}}};

test('no marker or missing optional script leaves the original view and controls in use', () => {
  for (const config of [{eligible:false}, {script:false}]) {
    const ui = harness(config);
    assert.equal(ui.view.constructor, ui.Base);
    ui.show('question', {q:writing});
    assert.ok(ui.stage.querySelector('#pv-answer'));
    assert.equal(ui.stage.dataset.studyState, undefined);
    assert.deepEqual(ui.actions(), ['forgot', 'primary']);
  }
});

test('entry distinguishes the visible word from the original viewed count and keeps the meter mounted', () => {
  const {show, stage, ids, rail, view} = harness();
  const flow = {phase:'familiarity', group_number:2, group_count:3, phase_counts:{familiarity:2},
    familiarity:[{word:'leaf', viewed:true}, {word:'root', meaning:'根'}]};
  show('familiarity', {data:{flow}, familiarIndex:1});
  assert.match(ids['pv-chips'].textContent, /第 2 \/ 3 组/);
  assert.match(rail.textContent, /已浏览 1 \/ 2/);
  assert.match(stage.textContent, /当前 2 \/ 2root/);
  const meter = rail.querySelector('.pv-railbar');
  show('familiarity', {data:{flow}, familiarIndex:0});
  assert.equal(rail.querySelector('.pv-railbar'), meter);
  assert.equal(meter.attrs['aria-valuenow'], '50');
  assert.equal(view.bar.querySelector('button').disabled, true);
  assert.equal(stage.querySelectorAll('.pv-tag').length, 1);
});

test('all prompt modes preserve the original disclosure boundary and native focus', () => {
  const {show, stage, document, actions, ids} = harness();
  for (const mode of Object.keys(C.MODE_LABELS)) {
    const q = {...choice, mode, revealed_answer:'NEVER_RENDER', answer_feedback:{word:'NEVER_RENDER'}};
    show('question', {q, feedback:{revealed_answer:'NEVER_RENDER'}});
    assert.equal(stage.querySelector('.ws-round').textContent, '首答');
    assert.equal(stage.querySelector('.ws-resume'), null);
    assert.doesNotMatch(stage.textContent + ids['pv-announcement'].textContent, /NEVER_RENDER/);
    assert.equal(document.activeElement, stage.querySelector(C.choice(q) ? '.pv-opt' : '#pv-answer'));
    assert.deepEqual(actions(), ['forgot', 'primary']);
  }
  show('question', {q:{...choice, context_role:'guide'}});
  assert.match(stage.textContent, /引导练习 · 不计分/);
  assert.doesNotMatch(stage.textContent, /首答/);
});

test('resumed text and radio selections stay editable and retain busy and pending feedback', () => {
  const {show, stage, ids, view, document} = harness();
  show('question', {q:writing, draft:'leef'});
  const input = stage.querySelector('#pv-answer');
  assert.equal(input.value, 'leef');
  assert.match(stage.textContent, /已恢复草稿/);
  assert.doesNotMatch(ids['pv-announcement'].textContent, /leef/);
  view.busy(true);
  assert.equal(input.readOnly, true);
  assert.equal(view.bar.querySelector('[data-action="primary"]').disabled, true);
  view.busy(false);
  assert.equal(input.readOnly, false);
  show('question', {q:choice, selected:1});
  const radio = stage.querySelectorAll('.pv-opt')[1];
  assert.equal(radio, document.activeElement);
  assert.equal(radio.attrs['aria-checked'], 'true');
  assert.match(stage.textContent, /已恢复草稿/);
  view.status('待提交', '');
  assert.match(ids['pv-save'].textContent, /待提交/);
  show('question', {q:choice, draft:'ignored stale text'});
  assert.equal(stage.querySelector('.ws-resume'), null);
});

test('feedback uses its own receipt, then correction and retry preserve the first score', () => {
  const {show, stage, actions, view, document} = harness();
  const feedback = {student_answer:'leef', revealed_answer:'leaf', is_correct:false};
  const data = {flow:{phase:'retry', phase_counts:{retry:1}}};
  show('feedback', {q:writing, data, feedback});
  assert.equal(stage.querySelector('.ws-round').textContent, '首答');
  assert.ok(stage.querySelector('.pv-proof'));
  assert.equal(document.activeElement, view.bar.querySelector('[data-action="primary"]'));
  show('correction', {q:{...writing, correction_required:true, correction_count:1}, feedback});
  assert.equal(stage.querySelector('.ws-round').textContent, '订正');
  assert.match(stage.textContent, /不计分.*第 2 \/ 2 次.*正确答案leaf/);
  assert.deepEqual(actions(), ['primary']);
  show('feedback', {q:writing, feedback:{...feedback, correction_feedback:true, correction_exhausted:true}});
  assert.equal(stage.querySelector('.ws-round').textContent, '订正');
  assert.match(stage.textContent, /已记为待复习/);
  show('retry_intro', {data});
  assert.match(stage.textContent, /1 题.*不改变首答成绩/);
  show('question', {data, q:{...writing, retry:true}, feedback});
  assert.equal(stage.querySelector('.ws-round').textContent, '再测');
  assert.doesNotMatch(stage.textContent, /leaf|leef/);
  assert.equal(stage.querySelector('#pv-answer').value, '');
  assert.deepEqual(actions(), ['forgot','primary']);
});

test('review handles zero, active, restored receipt with unknown progress, recall and completion', () => {
  const {show, stage, rail, actions} = harness();
  const data = {review_only:true, summary:{review_due_count:0}};
  show('review_home', {data});
  assert.equal(rail.hidden, true);
  assert.deepEqual(actions(), ['back','review-refresh']);
  data.summary = {review_due_count:22, optional_available:true};
  show('review_home', {data});
  assert.deepEqual(actions(), ['back','review-optional','review-start']);
  data.review = {session_id:1};
  show('review_feedback', {data, q:writing, feedback:{is_correct:true}});
  assert.equal(rail.hidden, true);
  assert.equal(stage.querySelector('.ws-round').textContent, '复习首答');
  data.review = {session_id:1, total_count:20, answered_count:4};
  show('review_question', {data, q:choice});
  assert.equal(rail.hidden, false);
  assert.equal(rail.querySelector('.pv-railbar').attrs['aria-valuenow'], '20');
  show('review_correction', {data, q:{...choice, revealed_answer:'叶子'}});
  assert.equal(stage.querySelector('.ws-round').textContent, '订正');
  const recall = {index:0, cards:[{recall_cue:'叶子', revealed_answer:'leaf'}]};
  show('review_recall', {data, recall});
  assert.doesNotMatch(stage.textContent, /leaf/);
  show('review_recall', {data, recall:{...recall, revealed:true}});
  assert.match(stage.textContent, /leaf/);
  show('review_done', {data:{...data, settlement:{correct_count:19,total_count:20}}});
  assert.match(stage.textContent, /19 \/ 20首答正确/);
  assert.deepEqual(actions(), ['back','review-optional','review-continue']);
});

test('interruptions keep the original recovery controls and clear stale autosave guidance', () => {
  const {show, stage, view, ids, actions} = harness();
  for (const [state, data, expected] of [
    ['save_failed', {}, '重试保存'], ['save_failed', {review_only:true}, '重试读取'],
    ['settle_failed', {}, '重试结算'],
  ]) {
    view.status('保存失败 · 重试', 'error');
    show(state, {data});
    assert.equal(stage.dataset.studyState, state);
    assert.equal(ids['pv-save'].dataset.tone, 'error');
    assert.ok(stage.querySelector('.ws-caption'));
    assert.deepEqual(actions(), ['primary']);
    assert.equal(view.bar.querySelector('.pv-primary-label').textContent, expected);
    assert.doesNotMatch(view.bar.textContent, /自动保存/);
  }
});

test('result retains the task-scoped review return and the original back action', () => {
  const {show, stage, actions} = harness();
  show('result', {data:{task_id:42, settlement:{accuracy:75, correct_count:3, total_count:4, retry_count:1}}});
  assert.match(stage.textContent, /75%3 \/ 4 首答正确1再测完成/);
  assert.equal(stage.querySelector('.pv-review-link').href,
    '/practice/vocabulary/review?return_to=%2Fpractice%2Fvocabulary%2Ftasks%2F42');
  assert.deepEqual(actions(), ['back']);
});

test('keyboard selection scrolls only obscured targets and does not move focus', () => {
  const {show, stage, window, view, document} = harness();
  show('question', {q:choice});
  let scrolled = 0;
  const radio = stage.querySelectorAll('.pv-opt')[1];
  const onFocus = stage.querySelector('.pv-options').listeners.focusin;
  window.innerHeight = 568;
  view.bar.getBoundingClientRect = () => ({top:501});
  radio.scrollIntoView = () => scrolled++;
  radio.focus();
  for (const bottom of [480,520]) {
    radio.getBoundingClientRect = () => ({top:bottom-46, bottom});
    onFocus({target:radio});
  }
  assert.equal(scrolled, 1);
  assert.equal(document.activeElement, radio);
});

test('moving on from long feedback brings the next word into view', () => {
  const {show, stage, window} = harness();
  const scrolls = [];
  window.scrollTo = (...args) => scrolls.push(args);
  window.scrollY = 440;
  stage.getBoundingClientRect = () => ({top:-180});
  show('familiarity', {data:{flow:{phase:'familiarity', familiarity:[{word:'branch'}]}}, familiarIndex:0});
  assert.deepEqual(scrolls, [[0,0]]);
  assert.match(stage.textContent, /branch/);
});

test('missing optional presentation hooks cannot break the existing stage or action', () => {
  const {show, stage, ids, actions} = harness();
  ids['pv-rail'].querySelector = () => { throw Error('presentation hook unavailable'); };
  show('question', {q:writing});
  assert.equal(stage.dataset.studyState, undefined);
  assert.ok(stage.querySelector('#pv-answer'));
  assert.deepEqual(actions(), ['forgot','primary']);
});

test('desktop task and daily prompts name the operation without revealing an answer', () => {
  for (const state of ['question','review_question']) {
    for (const [mode,kind,label] of [
      ['en_to_zh','','看英文，选词义'], ['zh_to_en','','看中文，写英文'],
      ['audio_to_en','','听录音，写英文'], ['audio_to_zh','','听录音，选词义'],
      ['audio_to_en','numeric','听录音，写数字'], ['context_choice','meaning_choice','看目标词，选词义'],
      ['context_choice','collocation_choice','看目标词，选搭配'],
      ['context_fill','sentence_fill','读句子，填单词'], ['context_fill','collocation_fill','补全搭配'],
      ['context_fill','synonym_recall','写出同义词或词组'],
    ]) {
      const {show, stage, rail} = harness();
      const q = {mode, revealed_answer:'SECRET', question:{kind, answer_type:kind === 'numeric' ? kind : '',
        prompt:{target_word:'leaf'}, options:choice.question.options}};
      const flow = {phase:'active_recall', phase_counts:{active_recall:4,context_discrimination:1,context_production:1}};
      show(state,{q, data:{desktop:true, flow, review_only:state.startsWith('review')}});
      assert.equal(stage.querySelector('.pv-mode').textContent,label);
      assert.doesNotMatch(stage.textContent + rail.textContent,/SECRET|提取|语境产出|语境辨析/);
      if (state === 'question') assert.match(rail.textContent,/选义或拼写.*看提示选择.*补全空格/);
    }
  }
});
