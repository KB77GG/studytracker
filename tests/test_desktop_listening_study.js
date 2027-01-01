'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {verifiedClip} = require('../static/js/desktop_listening_study.js');

function sample() {
  const section = {
    section:2, audio:'/assigned-track',
    groups:[{questions:[{id:'q12',number:12,title:'Where can you catch the free shuttle?'}]}],
    transcript:[{en:'Board the free shuttle at the harbour.',cn:'在港口乘坐免费接驳车。'}]
  };
  const original = {id:'test',material_version:'original',sections:[structuredClone(section)]};
  const clip = {start:3,end:5,...section.transcript[0],cue:'catch',phrase:'Board'};
  const paper = {...original,sections:[section],offline_listening:{
    version:'original',audio:section.audio,duration:9,clips:{q12:clip}
  }};
  return {original,paper,section,src:section.audio,protocol:'sage-preview:',receipt:'27',duration:9,id:'q12'};
}

test('only an offline submitted clip with matching media, text and question has evidence', () => {
  assert.equal(verifiedClip(sample()).index,0);
  for (const mutate of [
    o => {o.protocol='http:';},
    o => {o.receipt='';},
    o => {o.id='q13';},
    o => {o.id='toString';},
    o => {o.duration=NaN;},
    o => {o.duration=10;},
    o => {o.src='/other-track';},
    o => {o.paper.material_version='other';},
    o => {o.paper.offline_listening.version='other';},
    o => {o.paper.offline_listening.audio='/other-track';},
    o => {o.section.groups[0].questions[0].title='Where do we catch the ferry?';},
    o => {o.section.transcript.push({...o.section.transcript[0]});},
    o => {o.section.transcript=[];}
  ]) {
    const input = sample();
    mutate(input);
    assert.equal(verifiedClip(input),null,String(mutate));
  }
  for (const patch of [
    {start:'3'}, {start:NaN}, {start:-1}, {end:2}, {end:3}, {end:9.1},
    {en:'Another line.'}, {cn:'译文已变。'}, {cue:'missing'}, {phrase:'not present'}
  ]) {
    const input = sample();
    Object.assign(input.paper.offline_listening.clips.q12,patch);
    assert.equal(verifiedClip(input),null,JSON.stringify(patch));
  }
});

test('online review does not read the offline timing extension', () => {
  const input = sample();
  input.protocol='https:';
  Object.defineProperty(input.paper,'offline_listening',{get:() => assert.fail('unexpected timing read')});
  assert.equal(verifiedClip(input),null);
});

// Run the dialog and the real clip engine together. This media double can keep
// reporting the previous position until a seek completes, unlike Chromium.
const fs = require('node:fs');
const vm = require('node:vm');
const script = name => fs.readFileSync(require.resolve('../static/js/'+name+'.js'),'utf8');
const engine = script('listening_clip_player'), study = script('desktop_listening_study');

function openDialog({sentence=false, initialSeek=false, account={stale:false}, results=null}={}) {
  const elements = new Map(), timers = new Map(), writes = [], plays = [];
  let focus, nextTimer = 0;
  class Element extends EventTarget {
    dataset = {};
    classList = {add() {}};
    after(node) { this.afterNode = node; }
    style = {setProperty() {}};
    children = [];
    isConnected = true;
    setAttribute() {}
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren() { this.children.length=0; }
    focus() { focus = this; }
    showModal() { this.open = true; }
    close() { this.open = false; }
    remove() { this.isConnected = false; }
    querySelector(selector) { return get(selector === '.dl-track' ? 'track' : selector.split('"')[1]); }
    emit(type) {
      this.dispatchEvent(new Event(type));
      this['on'+type]?.();
    }
  }
  function get(key) {
    if (!elements.has(key)) elements.set(key,new Element());
    return elements.get(key);
  }
  const data = sample(), src = 'sage-preview://desk'+data.src;
  const audio = Object.assign(new Element(), {
    src, currentSrc:src, duration:9, readyState:4, paused:true, volume:.7, muted:false,
    playbackRate:1.25, seeking:initialSeek, position:7, destination:7,
    play() { this.paused=false; plays.push([this.position,this.playbackRate,this.seeking]); },
    pause() { this.paused=true; },
    settle(at=this.destination) {
      this.position=at;
      this.seeking=false;
      this.emit('timeupdate');
      this.emit('seeked');
    }
  });
  Object.defineProperty(audio,'currentTime',{
    get() { return this.position; },
    set(time) {
      writes.push([time,this.seeking]);
      this.destination=time;
      this.seeking=true;
    }
  });
  const document = Object.assign(new Element(),{
    body:{append() {}, dataset:{receipt:'27'}, classList:{contains:()=>true}},
    createElement:name=>name==='dialog'?get('dialog'):new Element(), querySelector:()=>null
  });
  const ctx = vm.createContext({
    document, audio, AbortController, URL, listeningClipPlayer:null,
    location:{protocol:sentence?'sage-preview:':'https:',href:'sage-preview://desk/test'},
    currentQuestionId:data.id, rawTest:data.original, test:data.paper, activeSectionIndex:0,
    latestResults:results, resultIds:row=>row.ids,
    PracticeAccount:account, practiceContext:{read_only:true},
    setTimeout(fn,ms) { timers.set(++nextTimer,{fn,ms}); return nextTimer; },
    clearTimeout(id) { timers.delete(id); }
  });
  ctx.window = ctx;
  ctx.addEventListener = get('window').addEventListener.bind(get('window'));
  vm.runInContext(engine,ctx);
  vm.runInContext(study,ctx);
  const close = ctx.DesktopListeningStudy.open(get('entry'),data.section,data.section.groups[0].questions[0]);
  const click = key => get(key).emit('click');
  const seek = time => { get('seek').value=String(time); get('seek').emit('input'); };
  const rate = speed => { get('rate').value=String(speed); get('rate').emit('change'); };
  const status = () => get('status').textContent;
  const expire = () => {
    assert.equal(timers.size,1);
    const [id,{fn,ms}] = [...timers][0];
    assert(ms > 0 && ms <= 10000);
    timers.delete(id);
    fn();
  };
  return {audio, get, click, seek, rate, status, close, ctx, writes, plays, timers, expire, focus:()=>focus};
}

test('rapid A/B reads the latest slider intent and plays only once after the final seek', () => {
  const {audio,get,seek,click,rate,writes,plays,timers,status,expire} = openDialog();
  seek(2.4);
  click('a');
  seek(3.1);
  click('b');
  assert.match(get('range').textContent,/0:02\.4 – 0:03\.1/);
  click('play');
  rate(1.5);
  click('replay');
  click('replay');
  audio.emit('pause');
  audio.emit('seeked'); // previous notification, still seeking
  audio.emit('timeupdate');
  assert.equal(get('time').textContent,'0:02.4');
  assert.deepEqual(plays,[]);
  assert.deepEqual(writes,[[2.4,false]]);
  audio.settle();
  audio.emit('playing');
  assert.deepEqual(plays,[[2.4,1.5,false]]);
  assert.deepEqual(writes,[[2.4,false]]);
  assert.equal(timers.size,1);
  assert([...timers.values()][0].ms < 470);
  audio.position=3.09;
  expire();
  assert.equal(timers.size,0);
  assert(audio.paused);
  assert.match(status(),/播完/);
});

test('slow seeks coalesce a drag, keep the final B, and respect pause before completion', () => {
  const {audio,get,seek,click,writes,plays,status} = openDialog({initialSeek:true});
  seek(1); seek(2.4); click('a');
  audio.settle();
  for (let i=0;i<50;i++) seek(3+i/10);
  click('b');
  assert.match(get('range').textContent,/0:02\.4 – 0:07\.9/);
  seek(4); click('play');
  audio.settle();
  assert.deepEqual(writes,[[2.4,false],[4,false]]);
  assert.deepEqual(plays,[]);
  click('play');
  audio.settle();
  assert.deepEqual(plays,[]);
  assert.match(status(),/暂停/);
  click('play');
  audio.emit('playing');
  assert.deepEqual(plays,[[4,1.25,false]]);
  click('loop');
  audio.position=7.9;
  audio.emit('timeupdate');
  audio.emit('pause');
  audio.settle();
  assert.deepEqual(plays,[[4,1.25,false],[2.4,1.25,false]]);
  click('reset');
  assert(audio.paused);
  assert.equal(get('loop').disabled,true);
});

test('a pending play cannot survive invalidation, a failed seek, or a late media event', () => {
  for (const invalidate of [
    d => { d.ctx.currentQuestionId='q13'; },
    d => { d.audio.src='other'; },
    d => { d.audio.currentSrc='other'; },
    d => { d.ctx.PracticeAccount.stale=true; },
    d => { d.ctx.PracticeAccount={stale:false}; },
    d => { delete d.ctx.PracticeAccount; },
    d => { d.ctx.document.hidden=true; d.ctx.document.emit('visibilitychange'); },
    d => { d.get('window').emit('pagehide'); },
    d => { d.audio.emit('emptied'); },
    d => { d.audio.error={code:3}; d.audio.emit('error'); },
    d => { d.audio.settle(.2); },
    d => { d.expire(); }
  ]) {
    const d = openDialog();
    d.seek(2.4); d.click('play');
    invalidate(d);
    d.audio.settle();
    d.audio.emit('seeked');
    assert.deepEqual(d.plays,[],String(invalidate));
    assert.equal(d.timers.size,0,String(invalidate));
    if (d.get('dialog').open) assert.doesNotMatch(d.status(),/正在加载/,String(invalidate));
  }
});

test('a wrong seek landing fails once and an explicit retry can reach A', () => {
  const d = openDialog();
  d.seek(2.4); d.click('a'); d.seek(3.1); d.click('b'); d.click('play');
  d.audio.settle(.2);
  assert.match(d.status(),/定位失败/);
  assert.deepEqual(d.writes,[[2.4,false]]);
  d.click('replay');
  d.audio.settle(2.400001);
  assert.deepEqual(d.writes,[[2.4,false],[2.4,false]]);
  assert.deepEqual(d.plays,[[2.400001,1.25,false]]);
  d.close();
});

test('manual endpoints reject an empty interval and a shortened track invalidates the selection', () => {
  const d = openDialog();
  d.seek(8.9); d.click('a');
  assert.match(d.status(),/结束前/);
  d.seek(3); d.click('a'); d.seek(3.1); d.click('b');
  assert.match(d.status(),/须晚于/);
  assert(d.get('loop').disabled);
  d.seek(4); d.click('b'); d.click('play');
  d.audio.duration=3.9;
  d.audio.emit('durationchange');
  d.audio.settle();
  assert(!d.get('dialog').open);
  assert.deepEqual(d.plays,[]);
  assert.equal(d.timers.size,0);
});

test('a missing or expired identity cannot open study or start positioning', () => {
  for (const account of [null,{stale:true}]) {
    const d = openDialog({sentence:true,account});
    assert.equal(d.close,undefined);
    assert(!d.get('dialog').open);
    assert.deepEqual(d.writes,[]);
  }
});

test('no playing event times out, cancels the boundary and permits explicit retry', () => {
  const d = openDialog();
  d.click('play');
  d.expire();
  assert(d.audio.paused);
  assert.match(d.status(),/超时/);
  d.click('play');
  d.audio.emit('playing');
  assert.match(d.status(),/正在播放/);
  d.close();
  assert.equal(d.timers.size,0);
});

test('close disposes pending actions, restores the paper immediately and clears private input', () => {
  const d = openDialog();
  d.get('input').value='draft';
  d.rate(2); d.click('mute');
  d.seek(2.4); d.audio.settle();
  d.seek(3.1); d.click('replay');
  d.close(); d.close();
  const count=d.writes.length;
  assert.equal(d.audio.destination,7);
  assert.equal(d.audio.playbackRate,1.25);
  assert.equal(d.audio.volume,.7);
  assert.equal(d.audio.muted,false);
  assert.equal(d.get('input').value,'');
  assert.equal(d.focus(),d.get('entry'));
  assert(!d.get('dialog').isConnected);
  d.audio.settle(); d.audio.emit('ended'); d.click('replay'); d.seek(4);
  assert.deepEqual(d.plays,[]);
  assert.equal(d.timers.size,0);
  assert.equal(d.writes.length,count);
});

test('detached controls cannot alter a new playback session or reveal the previous answer', () => {
  for (const sentence of [false,true]) {
    const d = openDialog({sentence});
    const answer = d.get('answer');
    answer.hidden=true;
    d.click('reveal');
    assert(answer.children.length);
    d.click('reveal');
    if (!sentence) { d.seek(2.4); d.click('a'); }
    d.click('close');
    assert.equal(d.audio.destination,7); // readback was still 7 during the first seek
    d.audio.settle();
    d.audio.paused=false;
    d.audio.playbackRate=1.5;
    d.rate(2);
    d.click('mute');
    d.click('reset');
    d.click('reveal');
    d.get('input').emit('input');
    d.click('check');
    assert.equal(d.audio.muted,false);
    assert.equal(d.audio.playbackRate,1.5);
    assert(!d.audio.paused);
    assert.equal(answer.children.length,0);
    assert.equal(d.focus(),d.get('entry'));
  }
});

test('manual and sentence practice keep a submitted mistake or omission separate from dictation', () => {
  for (const sentence of [false,true]) for (const value of ['raft','']) {
    const d = openDialog({sentence,results:[
      {ids:['q11'],status:'incorrect',value:'other',answer:'unrelated'},
      {ids:['q12'],status:'incorrect',value,answer:'harbour'}
    ]});
    const answer = d.get('answer');
    answer.hidden=true;
    d.get('input').value='new dictation';
    d.get('input').emit('input');
    assert.equal(d.get('track').afterNode?.textContent,value ? '交卷原答　'+value : undefined);
    d.click('reveal');
    const comparison = answer.children[0];
    assert.equal(comparison.className,'dl-attempt');
    assert.deepEqual(comparison.children.map(group=>group.children[1].textContent),[value || '未作答','harbour']);
    d.close();
    assert.equal(answer.children.length,0);
  }
});

test('verified sentence opening and replay share one seek, and changed evidence blocks play', () => {
  for (const changed of [false,true]) {
    const d = openDialog({sentence:true});
    assert.equal(d.get('dialog').dataset.mode,'sentence');
    d.click('replay');
    if (changed) d.ctx.test.material_version='changed';
    d.audio.settle();
    assert.deepEqual(d.plays,changed?[]:[[3,1.25,false]]);
    if (!changed) {
      assert.deepEqual(d.writes,[[3,false]]);
      d.audio.emit('playing');
      d.audio.position=5;
      d.audio.emit('timeupdate');
      assert(d.audio.paused);
      assert.match(d.status(),/播完/);
    }
    d.close();
  }
});
