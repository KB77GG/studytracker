'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const core = require('../static/js/practice_vocabulary_core.js');

function page(boot = {}, localStorage, owner = 'alpha') {
  const listeners = {};
  const listen = (name, fn) => (listeners[name] ||= []).push(fn);
  const control = {addEventListener(){},querySelector:()=>control};
  const window = {
    localStorage, PracticeAccount:{owner}, addEventListener:listen, setInterval(){},
    PracticeVocabularyCore:core,
    PracticeVocabularyView:class {
      show() {}
      status() {}
      busy() {}
      audio() {}
      toast() {}
      message() {}
    },
  };
  const document = {getElementById:id=>id==='pv-boot'?null:control,querySelector:()=>({}),
    querySelectorAll:()=>[],addEventListener:listen,visibilityState:'visible'};
  for (const name of ['desktop_words', ...['transport','timing','events','recovery','page'].map(k=>'practice_vocabulary_'+k)]) {
    const path = require.resolve('../static/js/'+name+'.js');
    runInNewContext(readFileSync(path,'utf8'), {window,document,queueMicrotask,clearTimeout,setTimeout:queueMicrotask});
  }
  const app = new window.PracticeVocabularyPage({task_id:9,desktop:true,identity_key:'synthetic',...boot});
  const calls = [];
  const replies = [], bodies = [];
  app.client.fetchOnce = async (kind, body, readOnly) => {
    calls.push([kind,readOnly]);
    bodies.push(body);
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    return reply;
  };
  const emit = (name,event) => listeners[name].forEach(listener=>listener(event));
  const type = value => emit('input',{target:{id:'pv-answer',value},isTrusted:true});
  return {app,calls,replies,bodies,emit,type,adapter:window.DesktopWords};
}

// A new Page has a fresh session and memory. Only the simulated disk survives.
function disk() {
  const records = new Map();
  return {
    getItem:key=>records.get(key) ?? null, setItem:(key,value)=>records.set(key,value),
    removeItem:key=>records.delete(key), dump:()=>JSON.stringify([...records]),
  };
}
const first = {
  learning_question_id:17, queue_item_id:17, question_id:'q17', mode:'en_to_zh',
  word_id:11, sense_id:12, dimension:'meaning',
  question:{prompt:{word:'private-prompt'},options:[
    {id:'meaning_1111111111111111',label:'private-option'},
    {id:'meaning_2222222222222222',label:'second-option'},
  ]},
};
function study(q = first, queue_token = 'private-queue') {
  return {stage:'learning',flow:{phase:'active_recall',queue_token,current_question:q}};
}
async function reopen(local, state = study(), boot, owner) {
  const ui = page(boot,local,owner);
  ui.replies.push(state);
  await ui.app.start();
  assert.deepEqual(ui.calls,[['state',true]]);
  return ui;
}
async function interrupt(ui, kind = 'answer') {
  ui.replies.push(new Error('offline'),new Error('offline'));
  await ui.app.submit(kind);
  await new Promise(setImmediate);
  assert.equal(ui.app.model.state,'save_failed');
  ui.emit('pagehide');
}

test('desktop cold start restores an unsubmitted option by ID for this owner and task only', async () => {
  const local = disk();
  const {app} = await reopen(local);
  app.select('select:0');
  assert.doesNotMatch(local.dump(),/private-queue|private-prompt|private-option|second-option/);
  for (const [boot,owner] of [[{},'beta'],[{identity_key:'other'}],[{task_id:10}]])
    assert.equal((await reopen(local,study(),boot,owner)).app.model.selected,-1);
  const web = page({desktop:false},local);
  web.replies.push(study(),study());
  await web.app.start();
  assert.deepEqual(web.calls.map(call=>call[0]),['state','sync']);
  assert.equal(web.app.model.selected,-1);
  const reordered = {...first,question:{...first.question,options:first.question.options.slice().reverse()}};
  const resumed = await reopen(local,study(reordered));
  assert.equal(resumed.app.model.state,'question');
  assert.equal(resumed.app.model.selected,1);
  assert.equal(resumed.app.storage.get('pending'),null);
  assert.equal((await reopen(local,study({...first,learning_question_id:18}))).app.model.selected,-1);
});

test('offline answer survives exit, waits for confirmation and uses the current queue once', async () => {
  const local = disk(), ui = await reopen(local);
  ui.app.select('select:1');
  await interrupt(ui);
  assert.doesNotMatch(local.dump(),/private-queue|private-prompt|private-option|second-option/);
  assert.equal((await reopen(local,study(),{},'beta')).app.model.state,'question');
  const state = study(first,'fresh-queue');
  const resumed = await reopen(local,state);
  assert.equal(resumed.app.model.state,'pending_write');
  resumed.replies.push(state,{feedback:{is_correct:true}});
  await resumed.app.action('primary');
  assert.deepEqual(resumed.calls.map(call=>call[0]),['state','sync','answers']);
  assert.equal(resumed.bodies[2].attempt_id,ui.bodies[1].attempt_id);
  assert.equal(resumed.bodies[2].answer,first.question.options[1].id);
  assert.equal(resumed.bodies[2].queue_token,'fresh-queue');
  assert.equal(resumed.app.model.state,'feedback');
  resumed.app.saveDraft();
  assert.doesNotMatch(local.dump(),/meaning_2222|fresh-queue/);
  assert.equal((await reopen(local,state)).app.model.selected,-1);
});

test('lost answer receipt is checked by attempt without replaying onto the next question', async () => {
  const local = disk(), ui = await reopen(local);
  ui.app.select('select:1');
  await interrupt(ui);
  const advanced = study({...first,learning_question_id:18});
  const resumed = await reopen(local,advanced);
  assert.equal(resumed.app.model.state,'pending_write');
  resumed.replies.push({...advanced,saved_response:{is_correct:true,learning_question_id:17}});
  await resumed.app.action('primary');
  assert.equal(resumed.bodies[1].attempt_id,ui.bodies[1].attempt_id);
  assert.deepEqual(resumed.calls.map(call=>call[0]),['state','sync']);
  assert.equal(resumed.app.model.state,'feedback');
  assert.equal(resumed.app.model.q.learning_question_id,17);
  assert.equal((await reopen(local,advanced)).app.model.selected,-1);
});

test('desktop restores typed text, persists edits and deletion, and never treats it as a retry or correction', async () => {
  const local = disk(), q = {...first,mode:'zh_to_en'}, state = study(q);
  const ui = await reopen(local,state);
  ui.type('partial text');
  for (const next of [study({...q,retry:true}),study({...q,correction_required:true}),
    study({...q,question_id:'revised'}),study({...q,mode:'context_fill'})])
    assert.equal((await reopen(local,next)).app.model.draft,'');
  const resumed = await reopen(local,state);
  assert.equal(resumed.app.model.draft,'partial text');
  resumed.type('');
  assert.equal((await reopen(local,state)).app.model.draft,'');
  assert.doesNotMatch(local.dump(),/partial text/);
});

test('a correction still awaits verification after two interrupted submissions and cold starts', async () => {
  const local = disk(), q = {...first,mode:'zh_to_en',correction_required:true,correction_count:1};
  const state = study(q), ui = await reopen(local,state);
  ui.type('second try');
  await interrupt(ui);
  const retry = await reopen(local,state);
  assert.equal(retry.app.model.state,'pending_write');
  retry.replies.push({recovered:false},state,new Error('offline'),new Error('offline'));
  await retry.app.action('primary');
  assert.deepEqual(retry.calls.map(call=>call[0]),['state','recover','sync','corrections','corrections']);
  assert.equal(retry.bodies[3].answer,'second try');
  const advanced = study({...q,learning_question_id:19}), again = await reopen(local,advanced);
  assert.equal(again.app.model.state,'pending_write');
  again.replies.push({recovered:true,question:q,feedback:{correction_is_correct:true}},advanced);
  await again.app.action('primary');
  assert.deepEqual(again.calls.map(call=>call[0]),['state','recover','sync']);
  assert.equal(again.bodies[1].attempt_id,ui.bodies[1].attempt_id);
  assert.doesNotMatch(local.dump(),/second try/);
});

test('daily review binds pending forgot to the same batch, rebuilding credentials from the new read', async () => {
  const local = disk(), boot = {review_only:true,task_id:'review',csrf_token:'private-csrf'};
  const q = {...first,review_item_id:19,learning_question_id:undefined};
  const review = (session_id, session_token) => ({stage:'review',
    review:{session_id,session_token,queue_token:'private-queue',items:[q]}});
  const ui = await reopen(local,review(8,'private-session'),boot);
  await interrupt(ui,'forgot');
  assert.doesNotMatch(local.dump(),/private-|queue_token|session_token|csrf_token|prompt|options/);
  assert.equal((await reopen(local,review(9,'other'),boot)).app.model.state,'review_question');
  const state = review(8,'fresh-session'), resumed = await reopen(local,state,boot);
  assert.equal(resumed.app.model.state,'pending_write');
  resumed.replies.push(state,{feedback:{response_kind:'forgot'}});
  await resumed.app.action('primary');
  assert.deepEqual(resumed.calls.map(call=>call[0]),['state','sync','review/answers']);
  assert.equal(resumed.bodies[2].session_token,'fresh-session');
  assert.equal(resumed.bodies[2].answer,'');
  assert.equal(resumed.bodies[2].response_kind,'forgot');
  assert.equal(resumed.app.model.state,'review_feedback');
  assert.doesNotMatch(local.dump(),/private-|fresh-session|forgot/);
});

test('failed receipt check is retried before any write, even if the old option is gone', async () => {
  const local = disk(), ui = await reopen(local);
  ui.app.select('select:1');
  await interrupt(ui);
  const state = study({...first,question:{options:first.question.options.slice(0,1)}});
  const resumed = await reopen(local,state);
  resumed.replies.push(new Error('offline'),new Error('offline'),state);
  await resumed.app.action('primary');
  assert.equal(resumed.app.model.state,'save_failed');
  await resumed.app.retry();
  assert.deepEqual(resumed.calls.map(call=>call[0]),['state','sync','sync','sync']);
  assert.equal(resumed.app.model.state,'question');
  assert.equal(resumed.app.model.selected,-1);
  assert.equal(resumed.app.storage.get('pending'),null);
});

test('completed work and unreadable storage cannot revive an old desktop answer', async () => {
  const local = disk(), ui = await reopen(local);
  ui.app.select('select:1');
  await interrupt(ui);
  const terminal = await reopen(local,{stage:'result',settlement:{accuracy:50}});
  assert.equal(terminal.app.model.state,'result');
  assert.doesNotMatch(local.dump(),/meaning_2222/);
  const broken = await reopen({getItem:()=>'{',setItem:()=>{throw new Error('full');}});
  broken.app.select('select:1');
  assert.equal(broken.app.model.selected,1);
  assert.equal(broken.app.storageWarned,true);
  broken.replies.push(study());
  await broken.app.refresh();
  assert.equal(broken.app.model.selected,1);
});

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
