'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto').webcrypto;
const source = fs.readFileSync(path.join(__dirname, '../static/js/practice_resume.js'), 'utf8');
const redo = require('../static/js/practice_redo.js');

function tab(values, owner = 'profile-a') {
  const listeners = {};
  const controls = {passagePanel: {scrollTop:0}, questionPanel: {scrollTop:0}};
  let now = 0;
  const ctx = {
    crypto, URL, location: {href:'http://localhost/practice'}, PracticeAccount: {owner},
    performance: {now: () => now}, history: {}, scrollY: 0,
    scrollTo({top}) { ctx.scrollY = top; },
    addEventListener(name,fn) { listeners[name] = fn; },
    requestAnimationFrame(fn) { fn(); },
    setInterval() {}, clearInterval() {},
    localStorage: {getItem:key => values.get(key) ?? null, setItem:(key,v) => values.set(key,v)},
    document: {getElementById:name => controls[name], addEventListener(name,fn) { listeners[name] = fn; }}
  };
  ctx.window = ctx;
  vm.runInNewContext(source, ctx);
  return {
    create:ctx.PracticeResume.create, count:ctx.PracticeResume.count, ctx, controls,
    tick(ms) { now += ms; }, fire(name) { listeners[name](); }
  };
}

test('draft pointer never falls through to display name, task, scope, material or another student', () => {
  const values = new Map([['listening_student','old'], ['question_type_answers_8_t1','old']]);
  const a = tab(values);
  const args = ['reading','t1','8',1];
  const active = a.create(...args);
  assert.ok(!values.has(active.key));
  assert.equal(tab(values).create(...args).key,active.key);
  for (const other of [['reading','t2','8',1],['reading','t1','',1],
                      ['listening','t1','8',1],['reading','t1','8',2]]) {
    assert.notEqual(a.create(...other).key, active.key);
  }
  assert.notEqual(tab(values, 'profile-b').create(...args).key,active.key);
  assert.notEqual(tab(values, '').create(...args).key,active.key);
  assert.equal(a.create(...args,{task_type:'question_type_practice'}),null);
  assert.equal(a.create(...args,{task_type:'mock_exam_review'}),null);
});

test('visibility saves both panels and elapsed active time, bfcache cannot save a prior round', () => {
  const values = new Map();
  const args = ['reading','t1','8',1];
  const a = tab(values), draft = a.create(...args);
  draft.restore(() => ({question:'6',total:13}), () => assert.fail());
  a.tick(4200);
  a.ctx.scrollY = 103;
  a.controls.passagePanel.scrollTop = 231;
  a.controls.questionPanel.scrollTop = 814;
  values.set(draft.key, JSON.stringify({'6':'sample'}));
  a.ctx.document.hidden = true;
  a.fire('visibilitychange');
  a.tick(10000);
  assert.equal(draft.elapsed(),4200);
  assert.equal(a.count('/reading/test/t1?task_id=8&passage=1'),'1/13');
  const b = tab(values), next = b.create(...args);
  next.restore(() => ({}), state => assert.equal(state.question,'6'));
  assert.equal(b.controls.passagePanel.scrollTop,231);
  assert.equal(b.controls.questionPanel.scrollTop,814);
  assert.equal(b.ctx.scrollY,103);
  assert.equal(next.elapsed(),4200);
  next.finish({attempt_count:1,task_id:8,duration_seconds:4},21);
  next.restart();
  assert.ok(draft.suppress());
  const redo = b.create(...args);
  assert.notEqual(redo.payload.round_id,next.payload.round_id);
  assert.equal(redo.payload.base_attempt,1);
  assert.equal(redo.payload.base_task_id,8);
  assert.equal(redo.payload.redo,true);
  assert.equal(redo.elapsed(),0);
  assert.ok(redo.skip());
});

test('media position waits for metadata, remains paused, and history sees only its own notes', () => {
  const values = new Map();
  const args = ['listening','t1','2',1];
  const a = tab(values), first = a.create(...args);
  const old = {src:'one', readyState:4, currentTime:8, addEventListener() {}};
  first.restore(() => ({question:'2',section:0}), () => assert.fail(), old);
  a.fire('pagehide');
  const b = tab(values), second = b.create(...args);
  let metadata;
  const media = {src:'one',readyState:0,currentTime:0,duration:64,
    pause() {this.paused = true;},
    addEventListener(name, fn) { if (name === 'loadedmetadata') metadata = fn; }};
  second.restore(() => ({}), () => {}, media);
  assert.equal(media.currentTime,0);
  media.readyState = 1;
  metadata();
  assert.equal(media.currentTime,8);
  assert.ok(media.paused);
  second.finish({task_id:2,attempt_count:1},77);
  second.restart();
  assert.notEqual(second.notes, b.create(...args).notes);
  const before = new Map(values);
  const history = b.create('listening','t1','',1,{read_only:true},'77');
  assert.equal(history.notes,second.notes);
  assert.notEqual(tab(values,'other').create('listening','t1','',1,{read_only:true},'77').notes,second.notes);
  assert.deepEqual(values,before);
});

test('two tabs cannot overwrite saved answers, flags, a pending send or a newer redo', async () => {
  const values = new Map();
  const open = () => tab(values).create('reading','r','1',1,null,null,'v1');
  const a=open(), b=open();
  await a.persist({a:'one'},'local',null,['a']);
  await assert.rejects(b.persist({b:'two'},'local',null,[]), /draft_conflict/);
  assert.deepEqual(JSON.parse(values.get(a.key)),{a:'one'});
  const c=open();
  await a.persist({a:'one'},'local',null,[]);
  await assert.rejects(c.persist({a:'one'},'submit',{answers:{a:'one'}}), /draft_conflict/);
  const d=open();
  await a.persist({a:'one'},'submit',{answers:{a:'one'}});
  await assert.rejects(d.persist({a:'one'},'local'), /draft_conflict/);
  assert.equal(d.restart(),false);
  values.delete(a.key.replace(/answers$/,'pending'));
  a.finish({task_id:1,attempt_count:1},9);
  a.restart();
  const fresh=open();
  assert.equal(d.restart(),false);
  assert.equal(open().key,fresh.key);
});

// The page hands this round to the script for a redo. A copy from before the rounds would only
// empty the answers and go on with the same one, after a receipt too.
test('a redo begins a new round, and a receipt ends the present one', async () => {
  const values = new Map(), left = [];
  const open = () => {
    const page = tab(values), resume = page.create('reading','r','1',1,null,null,'v1');
    return {resume, control: redo.create({
      resume, storage: page.ctx.localStorage, storageKey: resume.key, flagStorageKey: resume.key + ':flags', taskId: '1',
      location: {href:'http://localhost/reading/test/r?task_id=1', replace: url => left.push(url)}, confirm: () => true
    })};
  };
  const first = open();
  await first.resume.persist({a:'one'}, 'local', null, ['a']);
  assert.equal(first.control.restart(), true);
  assert.equal(left.length, 1);
  assert.deepEqual(JSON.parse(values.get(first.resume.key)), {a:'one'}, 'the older round stays');
  const second = open();
  assert.notEqual(second.resume.key, first.resume.key);
  assert.equal(second.control.skipRestore(), true);
  await second.resume.persist({a:'two'}, 'local', null, []);
  assert.equal(second.control.suppressDraftWrites(), false);
  second.control.submitted({task_id:1, attempt_count:2}, 9);
  assert.equal(second.control.suppressDraftWrites(), true);
  await assert.rejects(second.resume.persist({a:'three'}, 'local'), /draft_conflict/);
  assert.ok(!open().control.skipRestore(), 'the receipt is shown again');
});

test('a new material version cannot automatically claim old answers', async () => {
  const values=new Map();
  const open=v=>tab(values).create('listening','s','2',1,null,null,v);
  const a=open('v1');
  await a.persist({q:'old'},'local');
  const b=open('v2');
  assert.notEqual(a.key,b.key);
  assert.equal(values.has(b.key),false);
  assert.equal(JSON.parse(values.get(a.key)).q,'old');
  assert.equal(b.payload.material_version,'v2');
});
