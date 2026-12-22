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
