'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const clip = require('../static/js/listening_clip_player.js');
const {resolve, answerSentences, playback, showText} = require('../static/js/review_listening.js');
const {compareWords} = require('../static/js/listening_intensive.js');

function fixture() {
  const q = {
    number: 7, start: 2, end: 4,
    audio_review: {
      available: true, start: 0, end: 10, answer_start: 0, answer_end: 5.125,
      expected_duration: 12, timeline_fingerprint: 'fixture',
      evidence: [{text: 'Time to go.'}, {text: 'The last train!', translation: '末班车！'}]
    }
  };
  const section = {
    audio_timeline: {available: true, expected_duration: 12, fingerprint: 'fixture'},
    transcript: [
      {start: 0, end: 1.75, en: 'Time to go.', cn: '该走了。'},
      {start: 1.75, end: 3, en: 'A different question.'},
      {start: 3.25, end: 5.125, en: 'The last train!'},
      {start: 6, end: 7.75, en: 'Time to go.'}
    ]
  };
  return {q, section};
}

test('uses the verified answer intervals, excludes clip padding and unrelated intervening sentences', () => {
  const {q, section} = fixture();
  assert.deepEqual(answerSentences(q, section), {
    expectedDuration: 12, sentences: [
      {start: 0, end: 1.75, en: 'Time to go.', cn: '该走了。'},
      {start: 3.25, end: 5.125, en: 'The last train!', cn: '末班车！'}
    ]
  });
});

test('rejects raw or padded question times, missing or contradictory transcripts, and mismatched versions', () => {
  for (const patch of [
    {available: false}, {answer_start: null}, {answer_start: '0'}, {answer_end: 0},
    {answer_end: undefined}, {answer_end: 5125}, {answer_start: NaN}, {answer_start: -1},
    {start: .1}, {start: '0'}, {end: 5},
    {evidence: []}, {evidence: [{text: 'A different question.'}]},
    {expected_duration: 13}, {timeline_fingerprint: 'different'}
  ]) {
    const {q, section} = fixture();
    Object.assign(q.audio_review, patch);
    assert.ok(answerSentences(q, section).reason, JSON.stringify(patch));
  }
  const {q, section} = fixture();
  assert.ok(answerSentences({start: 0, end: 1.75}, section).reason);
  assert.ok(answerSentences(q, {...section, transcript: null}).reason);
  assert.ok(answerSentences(q, {...section, audio_timeline: {available: false}}).reason);
});

function calibrated() {
  const {q, section} = fixture();
  section.section = 2;
  section.audio = 'ielts10_test1_s2.mp3';
  section.audio_timeline.basis = q.audio_review.basis = 'sidecar_current';
  return {material: 'ielts10_test1', source: 'idictation_xyy', q, section};
}

test('only explicit Cambridge papers with the matching Section audio may open an answer clip', () => {
  const paper = calibrated();
  assert.deepEqual(resolve(paper), answerSentences(paper.q, paper.section));
  const src = '/static/listening/ielts10_test1_s2.mp3?v=test';
  assert.equal(resolve({...paper, audio: {src}}).sentences.length, 2);
  for (const change of [
    {audio: {src: '/static/listening/ielts10_test1_s1.mp3'}}, {audio: {src: ''}},
    {material: 'jfdr6_test1'}, {source: '《9分达人雅思听力真题还原及解析6》'},
    {source: 'jijing'}, {source: undefined}, {material: undefined},
    {material: 'ielts10_test2'}, {material: 'ielts10_test1_s2'},
    {section: {...paper.section, audio: 'jfdr6_test1_s2.mp3'}},
    {section: {...paper.section, section: 1}}, {section: undefined}, {q: undefined}
  ]) {
    assert.deepEqual(resolve({...paper, ...change}).sentences, [], JSON.stringify(change));
  }
});

test('uncertain timelines or unverified evidence always fall back to the full recording', () => {
  const paper = calibrated();
  const timeline = paper.section.audio_timeline;
  const review = paper.q.audio_review;
  timeline.basis = review.basis = 'source_original';
  assert.equal(resolve(paper).sentences.length, 2);
  for (const [timelinePatch, reviewPatch] of [
    [{available: undefined}], [{fingerprint: ''}], [{fingerprint: 'other'}],
    [{basis: 'unknown'}, {basis: 'unknown'}], [{basis: 'sidecar_current'}],
    [{fingerprint: undefined}, {timeline_fingerprint: undefined}],
    [{expected_duration: 4}, {expected_duration: 4}],
    [{}, {start: undefined, end: undefined}], [{}, {evidence: []}], [{}, {answer_end: 2}]
  ]) {
    const result = resolve({...paper,
      section: {...paper.section, audio_timeline: {...timeline, ...timelinePatch}},
      q: {...paper.q, audio_review: {...review, ...reviewPatch}}
    });
    assert.deepEqual(result.sentences, []);
    assert.ok(result.reason);
  }
});

class Media extends EventTarget {
  src = 'fixture.mp3';
  playbackRate = 1.5;
  paused = true;
  currentTime = 9;
  duration = 12;
  readyState = 1;
  starts = [];
  emit(event) { this.dispatchEvent(new Event(event)); }
  play() {
    this.paused = false;
    this.starts.push([this.currentTime, this.playbackRate]);
    this.emit('playing');
    return Promise.resolve();
  }
  pause() { this.paused = true; }
}

function setup(t) {
  const {q, section} = fixture();
  const model = answerSentences(q, section);
  const audio = new Media();
  const player = clip.create({audio});
  const changes = [];
  let enabled = true;
  const session = playback({
    audio, player, clip, sectionIndex: 0, expectedDuration: model.expectedDuration,
    active: () => enabled,
    update: state => changes.push(state)
  });
  t.after(() => session.dispose());
  return {session, audio, changes, sentences: model.sentences, disable() { enabled = false; }};
}

test('single pass, manual repeat, slow loop, stop and restore the original speed on dispose', t => {
  const {session, audio, sentences} = setup(t);
  assert.deepEqual(audio.starts, []);
  session.play(sentences[1]);
  assert.deepEqual(audio.starts, [[3.25, 1]]);
  audio.currentTime = 5.125;
  audio.emit('timeupdate');
  assert.equal(audio.paused, true);
  assert.equal(session.playing, false);
  session.setRate(0.75);
  session.setLoop(true);
  assert.equal(audio.starts.length, 1);
  session.play(sentences[0]);
  audio.currentTime = 1.75;
  audio.emit('timeupdate');
  assert.deepEqual(audio.starts.slice(1), [[0, 0.75], [0, 0.75]]);
  session.stop();
  assert.equal(audio.paused, true);
  session.dispose();
  assert.equal(audio.playbackRate, 1.5);
  audio.currentTime = 1.75;
  audio.emit('timeupdate');
  assert.equal(audio.starts.length, 3);
});

test('a late metadata event cannot resume playback after switching sentence, question or track', t => {
  for (const action of ['stop', 'dispose', 'disable', 'source']) {
    const {session, audio, sentences, disable} = setup(t);
    audio.readyState = 0;
    session.play(sentences[0]);
    if (action === 'source') audio.src = 'another.mp3';
    else if (action === 'disable') disable();
    else session[action]();
    audio.readyState = 1;
    audio.emit('loadedmetadata');
    assert.deepEqual(audio.starts, [], action);
    assert.equal(audio.paused, true);
    assert.equal(audio.currentTime, 9, action);
  }
});

test('system seeking outside an answer stops its loop and keeps the rest of the track silent', t => {
  const {session, audio, sentences} = setup(t);
  session.setLoop(true);
  session.play(sentences[1]);
  audio.currentTime = .25;
  audio.emit('seeked');
  audio.emit('timeupdate');
  assert.equal(audio.paused, true);
  assert.equal(session.playing, false);
  assert.deepEqual(audio.starts, [[3.25, 1]]);
});

test('late first request cannot interrupt the newly selected sentence', t => {
  const {session, audio, sentences} = setup(t);
  audio.readyState = 0;
  session.play(sentences[0]);
  session.stop();
  session.play(sentences[1]);
  audio.readyState = 1;
  audio.emit('loadedmetadata');
  assert.deepEqual(audio.starts, [[3.25, 1]]);
});

test('wrong duration, load failure and rejected play never fall back to full Section', async t => {
  for (const fault of ['version', 'load', 'play']) {
    const {audio, changes, session, sentences} = setup(t);
    if (fault === 'version') audio.duration = 20;
    if (fault === 'load') audio.error = {code: 2};
    if (fault === 'play') audio.play = () => Promise.reject(new Error('blocked'));
    session.setLoop(true);
    session.play(sentences[0]);
    await Promise.resolve();
    assert.equal(audio.paused, true);
    assert.equal(session.playing, false);
    assert.equal(changes.at(-1).error, true);
    assert.deepEqual(audio.starts, []);
  }
});

test('the local check marks missed words, counts extra words, and keeps original case and punctuation', t => {
  class Node {
    constructor(tag) { this.tag = tag; this.children = []; }
    append(...children) { this.children.push(...children); }
  }
  global.document = {createElement: tag => new Node(tag)};
  t.after(() => { delete global.document; });
  const box = new Node('div');
  const line = {en: 'We’ll take the last train!', cn: '坐末班车！'};
  showText(box, line, "we'll take the next train", compareWords);
  const [summary, sentence, translation] = box.children;
  assert.match(summary.textContent, /4 \/ 5.*1 词未匹配/);
  assert.deepEqual(sentence.children.filter(w => w.tag === 'mark').map(w => w.textContent), ['last']);
  assert.equal(sentence.children.map(node => node.textContent ?? node).join(''), line.en);
  assert.equal(translation.textContent, line.cn);
});

test('media failure and duration mismatch leave no verified clip until the same track recovers', () => {
  const paper = calibrated();
  const audio = {src: '/static/listening/' + paper.section.audio, duration:12, readyState:1};
  const resolveCurrent = () => resolve({...paper, audio}).sentences.length;
  assert.equal(resolveCurrent(), 2);
  audio.error = {code:2};
  assert.equal(resolveCurrent(), 0);
  audio.error = null;
  for (const duration of [Infinity,NaN,3,14]) {
    audio.duration = duration;
    assert.equal(resolveCurrent(), 0);
  }
  audio.duration = 12;
  assert.equal(resolveCurrent(), 2);
});

test('missing optional helpers and late audio errors never replace existing text tools', () => {
  const vm = require('node:vm');
  const source = require('node:fs').readFileSync(require.resolve('../static/js/review_listening.js'),'utf8');
  const window = {};
  const document = {createElement() {
    return {dataset:{}, setAttribute(){}, remove(){ this.parentNode?.delete(this);this.parentNode=null; }};
  }};
  const runtime = {window, document, AbortController, HTMLDialogElement:class {showModal(){}}};
  vm.runInNewContext(source,runtime);
  const paper = calibrated();
  const audio = Object.assign(new EventTarget(), {src:'/static/listening/'+paper.section.audio});
  const textTool = {};
  const box = new Set([textTool]);
  box.append = item=>{box.add(item);item.parentNode=box;};
  const mount = () => window.SageListeningReview.mount({...paper,box,player:{},audio});
  assert.equal(mount(), undefined);
  window.ListeningClipPlayer=clip;
  assert.equal(mount(), undefined);
  window.ListeningIntensive={compareWords};
  const dispose = mount();
  assert.equal(box.size,2);
  audio.error={code:2};
  audio.dispatchEvent(new Event('error'));
  assert.deepEqual([...box],[textTool]);
  audio.error=null;
  audio.dispatchEvent(new Event('loadedmetadata'));
  assert.equal(box.size,2);
  dispose();
  audio.dispatchEvent(new Event('loadedmetadata'));
  assert.deepEqual([...box],[textTool]);
});
