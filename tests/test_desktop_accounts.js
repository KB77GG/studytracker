'use strict';
// Browser-free synthetic sessions. No sockets, credentials, audio or persistent profile.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const core = require('../static/js/practice_vocabulary_core');
const HOME = '/practice/desktop/', ID = '/api/practice/identity';
const flush = () => new Promise(resolve => setImmediate(resolve));
const reply = (data, status = 200) => Response.json(data, {status});

function session(path, owner = 'alpha', saved = new Map()) {
  const events = {}, calls = [], moves = [], media = {paused:false, pause(){this.paused=true;}};
  const listen = (name, fn) => (events[name] ||= []).push(fn);
  const storage = {getItem:k=>saved.get(k) ?? null, setItem:(k,v)=>saved.set(k,v), removeItem:k=>saved.delete(k)};
  const document = {
    currentScript:{dataset:{owner}}, documentElement:{style:{}}, hidden:false,
    querySelectorAll:s=>s.includes('audio') ? [media] : [], addEventListener:listen,
    querySelector:()=>({}), getElementById:()=>null, body:{append(){}},
    createElement:()=>({style:{}, append(){}, showModal(){}, remove(){}}),
  };
  const state = {identity:()=>reply({ok:true, owner_key:owner}), answer:()=>reply({ok:true})};
  const ctx = {
    document, location:{pathname:path, replace:url=>moves.push(url)}, localStorage:storage, sessionStorage:storage,
    setTimeout, clearTimeout, AbortController, AbortSignal, URLSearchParams, queueMicrotask,
    addEventListener:listen, setInterval(fn, ms){if(ms===30000) listen('poll',fn);},
    async fetch(url, options) {
      calls.push({url,options});
      return url === ID ? state.identity() : state.answer();
    },
  };
  ctx.window = ctx;
  function load(...scripts) {
    for (const script of scripts)
      runInNewContext(readFileSync(require.resolve('../static/js/'+script+'.js'),'utf8'),ctx);
  }
  load('practice_account');
  function words(daily) {
    Object.assign(ctx, {PracticeVocabularyCore:core, PracticeVocabularyEvents:{install:()=>({transition(){}})},
      PracticeVocabularyView:class {show(){} status(){} busy(){} audio(){} message(){} toast(){}}});
    load('desktop_words','practice_vocabulary_transport','practice_vocabulary_timing',
      'practice_vocabulary_recovery','practice_vocabulary_page');
    return new ctx.PracticeVocabularyPage({desktop:true, api_base:path, task_id:daily?'review':7,
      identity_key:owner+'-vocabulary', review_only:daily, csrf_token:'synthetic'});
  }
  const emit = (event, data={}) => (events[event] || []).forEach(fn=>fn(data));
  return {ctx,state,saved,calls,moves,emit,load,words,media};
}

for (const daily of [false,true]) {
  const path = HOME + (daily ? 'words/review' : 'words/tasks/7');
  test(path + ' checks the account even on feedback, recall, blocked and settled pages', async () => {
    for (const phase of ['feedback','review_feedback','review_recall','result','review_done','read_only','blocked','save_failed']) {
      const s = session(path), app = s.words(daily);
      app.model.state = phase;
      app.storage.put('feedback',{version:1});
      app.storage.put('pending',{kind:'settle'});
      s.state.identity = () => reply({ok:false,error:'desktop_not_enabled'},403);
      s.emit('focus');
      await app.refresh();
      await flush();
      assert.deepEqual(s.moves,[HOME],phase);
      assert.ok(s.media.paused && s.ctx.PracticeAccount.stale);
      assert.equal(app.storage.get('pending').kind,'settle');
      assert.equal(app.storage.get('feedback').version,1);
      assert.deepEqual(s.calls.map(c=>c.url),[ID]);
    }
  });
  test(path + ' changed session cannot submit or auto-retry, same account keeps its journal', async () => {
    const s = session(path), app = s.words(daily);
    app.storage.put('correction-draft',{text:'synthetic'});
    s.state.identity = () => reply({ok:true,owner_key:'beta'});
    await app.request(daily?'review/claim':'sync',{});
    await app.request('sync',{});
    await flush();
    assert.deepEqual(s.moves,[HOME]);
    assert.deepEqual(s.calls.map(c=>c.url),[ID]);
    const other = session(path,'beta',s.saved).words(daily);
    assert.equal(other.storage.get('correction-draft'),null);
    assert.equal(session(path,'alpha',s.saved).words(daily).storage.get('correction-draft').text,'synthetic');
  });
  test(path + ' binds both identities and preserves a pending answer if access changes during a write', async () => {
    const s = session(path), app = s.words(daily);
    s.state.answer = () => reply({ok:false,error:'desktop_owner_changed'},403);
    await app.request(daily?'review/answers':'answers',{attempt_id:'synthetic'});
    await flush();
    assert.deepEqual(s.moves,[HOME]);
    const [check,write] = s.calls;
    assert.equal(check.url,ID);
    assert.equal(write.options.headers['X-Practice-Owner'],'alpha');
    assert.equal(write.options.headers['X-Practice-Identity'],'alpha-vocabulary');
    assert.equal(app.storage.get('pending').attempt_id,'synthetic');
  });
}

test('receipt labels never reuse another student’s attempt, even at the same path', () => {
  const path = HOME+'reading/7/ielts11_test1_reading/2', s = session(path);
  s.saved.set('desk-return',JSON.stringify({owner:'beta', path, attempt:42}));
  s.load('desktop_receipt');
  assert.equal(s.ctx.DesktopReceipt.expected(),null);
  s.saved.set('desk-return',JSON.stringify({owner:'alpha', path, attempt:43}));
  assert.equal(s.ctx.DesktopReceipt.expected(),43);
});

test('desk, score-only and both papers invalidate once on restore and remain hidden on a late reply', async () => {
  for (const suffix of ['', 'reading/7/ielts11_test1_reading/2','listening/8/ielts11_test1/1','words/review']) {
    const s = session(HOME + suffix);
    s.state.identity = () => reply({ok:false,error:'login_required'},401);
    s.emit('pagehide'); s.emit('pageshow',{persisted:true});
    await flush();
    s.emit('focus'); s.emit('poll');
    assert.deepEqual(s.moves,[HOME]);
    assert.equal(s.ctx.document.documentElement.style.visibility,'hidden');
    assert.equal(s.calls[0].options.headers['X-Practice-Owner'],'alpha');
  }
});

test('a prior receipt or unconfirmed submission cannot cross accounts', async () => {
  const path = HOME + 'listening/8/ielts11_test1/1';
  const s = session(path);
  s.load('desktop_receipt','practice_delivery');
  await s.ctx.DesktopReceipt.load(path+'/submission',{read_only:true,receipt_attempt:8});
  assert.equal(s.calls[0].options.headers['X-Practice-Owner'],'alpha');
  assert.equal(s.calls[0].options.headers['X-Practice-Receipt'],'8');
  s.calls.length = 0;
  const key='paper-v2:alpha:listening:paper:8:1:round';
  const delivery = s.ctx.PracticeDelivery.create({key,owner:'alpha',kind:'listening',scope:1,round:'round',
    task:8, writable:true, current:()=>true, persist:async (_,__,snapshot)=>s.saved.set(key+':pending',JSON.stringify(snapshot))});
  s.state.identity = () => reply({ok:true,owner_key:'beta'});
  await delivery.send(path+'/submit',{method:'POST',body:JSON.stringify({answers:{1:'test'}})});
  assert.deepEqual(s.moves,[HOME]);
  assert.deepEqual(s.calls.map(c=>c.url),[ID]);
  assert.ok(s.saved.has(key+':pending'));
});

test('no desktop request wrapper or owner header on the ordinary web or PWA', async () => {
  for (const path of ['/practice','/practice/app/','/reading/test/ielts11_test1_reading']) {
    const s = session(path);
    assert.equal(s.ctx.PracticeAccount.request,undefined);
    s.emit('focus');
    await flush();
    assert.equal(s.calls[0].options.headers,undefined);
    assert.deepEqual(s.moves,[]);
  }
});

test('a read-only paper has no direct fetch fallback for submission', async () => {
  const path = HOME+'reading/7/ielts11_test1_reading/2', s = session(path);
  s.load('practice_delivery');
  const delivery = s.ctx.PracticeDelivery.create({key:'receipt', kind:'reading', writable:false});
  assert.equal(await delivery.send(path+'/submit',{method:'POST',body:'{}'}),null);
  assert.deepEqual(s.calls,[]);
});

test('focus before hiding cannot certify a restored page for a different owner', async () => {
  const s = session(HOME+'words/review');
  let first;
  s.state.identity = () => new Promise(resolve=>{first=resolve;});
  s.emit('focus');
  s.emit('pagehide');
  s.state.identity = () => reply({ok:true,owner_key:'beta'});
  s.emit('pageshow',{persisted:true});
  first(reply({ok:true,owner_key:'alpha'}));
  await flush();
  assert.deepEqual(s.moves,[HOME]);
  assert.equal(s.ctx.document.documentElement.style.visibility,'hidden');
});

test('a refused write does not remove an unconfirmed journal on a mismatched success envelope', async () => {
  const s = session(HOME+'words/tasks/7'), app = s.words(false);
  s.state.answer = () => reply({ok:true, identity_key:'beta-vocabulary'});
  await app.request('answers',{attempt_id:'first'});
  assert.deepEqual(s.moves,[HOME]);
  assert.equal(app.storage.get('pending').attempt_id,'first');
});

test('valid student can write during admission pause, a refused new batch keeps the existing policy message', async () => {
  const s = session(HOME+'words/review'), app = s.words(true);
  s.state.answer = () => reply({ok:true,identity_key:'alpha-vocabulary'});
  assert.equal((await app.request('review/answers',{})).ok,true);
  s.state.answer = () => reply({ok:false,error:'desktop_paused'},403);
  await app.request('review/claim',{});
  await flush();
  assert.equal(app.model.state,'blocked');
  assert.match(app.model.message,/暂停/);
  assert.deepEqual(s.moves,[]);
  assert.deepEqual(s.calls.map(c=>c.url),[ID,HOME+'words/review/review/answers',ID,HOME+'words/review/review/claim']);
});

test('minimizing invalidates a pending focus check, while a valid in-flight write still settles', async () => {
  const s = session(HOME+'words/review');
  let first;
  s.state.identity = () => new Promise(resolve=>{first=resolve;});
  s.emit('focus');
  s.ctx.document.hidden = true;
  s.emit('visibilitychange');
  s.state.identity = () => reply({ok:true,owner_key:'beta'});
  s.ctx.document.hidden = false;
  s.emit('visibilitychange');
  await flush();
  first(reply({ok:true,owner_key:'alpha'}));
  await flush();
  assert.deepEqual(s.moves,[HOME]);
  const valid = session(HOME+'words/tasks/7'), app = valid.words(false);
  let post;
  valid.state.answer = () => new Promise(resolve=>{post=resolve;});
  const result = app.request('sync',{});
  await flush();
  valid.ctx.document.hidden = true;
  valid.emit('visibilitychange');
  valid.ctx.document.hidden = false;
  valid.emit('visibilitychange');
  post(reply({ok:true}));
  assert.equal((await result).ok,true);
  assert.equal(valid.calls.filter(c=>c.options.method==='POST').length,1);
});
