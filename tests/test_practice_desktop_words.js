'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const core = require('../static/js/practice_vocabulary_core.js');

function page(boot = {}) {
  const window = {
    PracticeVocabularyCore:core,
    PracticeVocabularyEvents:{install:()=>({transition(){}})},
    PracticeVocabularyView:class {
      show() {}
      status() {}
      busy() {}
      audio() {}
      toast() {}
      message() {}
    },
  };
  const document = {getElementById:()=>null,querySelector:()=>({})};
  for (const name of ['desktop_words', ...['transport','timing','recovery','page'].map(k=>'practice_vocabulary_'+k)]) {
    const path = require.resolve('../static/js/'+name+'.js');
    runInNewContext(readFileSync(path,'utf8'), {window,document,queueMicrotask,clearTimeout});
  }
  const app = new window.PracticeVocabularyPage({task_id:9,desktop:true,identity_key:'synthetic',...boot});
  const calls = [];
  const replies = [];
  app.client.fetchOnce = async (kind, body, readOnly) => {
    calls.push([kind,readOnly]);
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    return reply;
  };
  return {app,calls,replies,adapter:window.DesktopWords};
}

test('desktop trims journal payloads and drops empty sync attempts', () => {
  const {adapter} = page();
  assert.deepEqual({...adapter.body('sync',{attempt_id:''})},{});
  assert.deepEqual({...adapter.body('sync',{attempt_id:'a',score:1})},{attempt_id:'a'});
  const keys = Object.keys(adapter.body('recover',{kind:'review/corrections'}));
  assert.deepEqual(keys.sort(),['attempt_id','kind','review_item_id','session_id','session_token']);
});

test('lost task settlement response recovers from state without any further write', async () => {
  const {app,calls,replies} = page();
  const pending = {kind:'settle',payload:{duration_seconds:33}};
  const receipt = {stage:'result',settlement:{accuracy:50}};
  app.storage.put('pending',pending);
  replies.push(receipt,receipt);
  await app.start();
  assert.equal(app.storage.get('pending'),null);
  assert.equal(app.model.state,'result');
  assert.equal(app.model.data.settlement.accuracy,50);
  // Also cover a concurrent settlement just after seeing the pending prompt.
  app.storage.put('pending',pending);
  await app.recover(pending);
  assert.deepEqual(calls,[['state',true],['state',true]]);
  assert.equal(app.storage.get('pending'),null);
});

test('conflicts while loading the page only retry state, preserving pending work', async () => {
  const {app,calls,replies} = page();
  app.storage.put('pending',{kind:'familiarity'});
  replies.push(Object.assign(new Error(),{status:409,code:'state_conflict',data:{}}),
    {stage:'learning',flow:{phase:'familiarity',familiarity:[]}});
  await app.start();
  assert.equal(app.model.state,'save_failed');
  assert.equal(app.model.readFailed,true);
  await app.retry();
  assert.equal(app.model.state,'pending_write');
  assert.deepEqual(calls,[['state',true],['state',true]]);
});

test('unsettled queues require confirmation after refresh or focus, including a finished review', async () => {
  for (const state of [
    {stage:'learning',flow:{completed:true}},
    {stage:'review',review:{session_id:2,items:[{answered:true}]}},
  ]) {
    const {app,calls,replies} = page({review_only:state.stage==='review'});
    replies.push(state,state);
    await app.start();
    assert.equal(app.model.state,'ready_to_settle');
    await app.refresh();
    assert.equal(app.model.state,'ready_to_settle');
    assert.deepEqual(calls,[['state',true],['state',true]]);
  }
});

test('task entry remains read-only, correction cannot reconstruct a pronunciation URL', async () => {
  const {app,calls,replies} = page();
  replies.push({stage:'not_started'},{stage:'learning',flow:{
    current_question:{word_id:5,mode:'zh_to_en'},correction_required:true,
  }});
  await app.start();
  assert.equal(app.model.state,'not_started');
  await app.refresh();
  assert.equal(app.model.state,'correction');
  assert.equal(app.model.audioUrl,'');
  assert.deepEqual(calls,[['state',true],['state',true]]);
});

test('a new batch which is refused tells why and leaves nothing to repeat', async () => {
  for (const [code, status, reason] of [['desktop_paused', 403, /暂停使用/], ['client_upgrade_required', 426, /需要更新/],
    ['exam_active', 409, /模考正在进行/]]) {
    for (const kind of ['sync', 'review/claim']) {
      const {app,replies} = page();
      replies.push({stage:'not_started'}, Object.assign(new Error(),{status,code,data:{}}));
      await app.start();
      await app.request(kind,{});
      await new Promise(setImmediate);
      assert.equal(app.model.state,'blocked');
      assert.match(app.model.message,reason);
      assert.match(app.model.message,/已保存的进度都在/);
      assert.equal(app.storage.get('pending'),null);
    }
  }
});

function listening(app, mode = 'audio_to_en', url) {
  app.boot.api_base = '/practice/desktop/words/tasks/9';
  const audio = url ?? app.boot.api_base + '/audio/' + 'c'.repeat(64);
  const question = {prompt:{audio_tts_url:audio},options:[{id:'test',label:'合成'}]};
  app.apply({stage:'learning',flow:{phase:'recall',current_question:{learning_question_id:1,mode,question}}});
  return audio;
}

test('an assignment finished on another device opens with its result', async () => {
  const done = () => Object.assign(new Error(),{status:403,code:'task_completed_read_only',data:{}});
  const result = {stage:'result',settlement:{accuracy:50}};
  for (const kind of ['answers','familiarity','settle']) {
    const {app,calls,replies} = page();
    app.model.state = 'question';
    app.storage.put('feedback',{});
    replies.push(done(),result);
    await app.request(kind,{attempt_id:'here'});
    for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(calls,[[kind,undefined],['state',true]]);
    assert.deepEqual([app.model.state,app.model.data.settlement.accuracy],['result',50]);
    assert.deepEqual([app.storage.get('pending'),app.storage.get('feedback')],[null,null]);
  }
});

test('listening requires completed playback for answer and forgot, stale events never unlock', async () => {
  for (const mode of ['audio_to_zh','audio_to_en']) {
    const {app,calls} = page();
    const url = listening(app,mode);
    assert.equal(app.model.audioUrl,url);
    app.model.draft = 'draft';
    app.model.selected = 0;
    app.player.url = url;
    app.player.onEnded({currentTime:0});
    await app.submit('forgot');
    await app.submit('answer');
    assert.deepEqual(calls,[]);
    app.player.onEnded({currentTime:1});
    assert.equal(app.model.awaitingAudio,false);
    app.show('question');
    assert.equal(app.model.awaitingAudio,true);
    app.player.onEnded({currentTime:1});
    assert.equal(app.model.awaitingAudio,true);
    assert.equal(app.model.draft,'draft');
  }
});

test('only local current-scope clips are used and missing optional audio never blocks', () => {
  const {app} = page();
  for (const value of ['','/api/dictation/words/1/tts','https://example.invalid/tts',
    '/practice/desktop/words/tasks/8/audio/'+'a'.repeat(64)]) {
    listening(app,'audio_to_en',value);
    assert.equal(app.model.audioUrl,'');
    assert.equal(app.model.awaitingAudio,true);
    listening(app,'en_to_zh',value);
    assert.equal(app.model.audioUrl,'');
    assert.equal(app.model.awaitingAudio,false);
  }
});

test('legacy nested and dictation mode snapshots also require listening', async () => {
  for (const q of [{dictation_mode:'audio_to_zh'}, {question:{mode:'audio_to_en'}}]) {
    const {app,calls} = page();
    app.apply({stage:'review',review:{session_id:1,items:[{...q,review_item_id:8}]}});
    assert.equal(app.model.awaitingAudio,true);
    await app.submit('forgot');
    assert.deepEqual(calls,[]);
  }
});
