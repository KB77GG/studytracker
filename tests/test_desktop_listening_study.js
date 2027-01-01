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
const clips = script('desktop_listening_clips'), intensive = script('listening_intensive');

function onlinePaper() {
  const version = 'd'.repeat(64), id = 'ielts12_test8', path = '/practice/desktop/listening/8/'+id+'/2';
  const section = {
    section:2, audio:path+'/audio/'+version,
    groups:[
      {response_layout:'combined_multi',questions:[12,13].map(n => ({
        id:'q'+n,number:n,title:'Pick two places.',answer:'A,C'
      }))},
      {questions:[{id:45,number:14,title:'Where next?',answer:'B',response_kind:'multiple_choice_single'}]},
      {questions:[{id:'q15',number:15,title:'Which pair?',answer:'B,D',response_kind:'multiple_choice_multiple'}]}
    ],
    transcript:[{en:'Earlier.'},{en:'Go now.',cn:'现在出发。'},{en:'Now turn left.',cn:'现在左转。'},
      {en:'We’re here.',cn:'我们到了。'},{en:'Later.'}]
  };
  const paper = {id,sections:[section],material_version:version};
  const original = structuredClone(paper);
  delete original.sections[0].transcript;
  for (const group of original.sections[0].groups) for (const q of group.questions) delete q.answer;
  const one = {kind:'sentence',row_index:3,end_row_index:3,start:4,end:5,duration:9};
  const results = [
    {ids:['q12','q13'],numbers:[12,13],section:1,answer_key:'q12,q13',marks:2,awarded:1,
      status:'partial',correct:false,value:'A,B',answer:'A,C'},
    {ids:['45'],numbers:[14],section:1,answer_key:'45',marks:1,awarded:0,
      status:'incorrect',correct:false,value:'',answer:'B'},
    {ids:['q15'],numbers:[15],section:1,answer_key:'q15',marks:1,awarded:1,
      status:'correct',correct:true,value:'D,B',answer:'B,D'}
  ];
  const receipt = {ok:true,synced:true,material_version:version,attempt_id:27,review:paper,
    submission:{task_id:8,test_id:id,answers:{'q12,q13':'A,B',q15:'D,B'},results},
    answer_clips:{q12:{kind:'passage',start_row_index:1,end_row_index:3,start:1,end:5,duration:9},
      q13:{...one},45:{...one},q15:{...one}}};
  return {paper,section,original,path,src:section.audio,id:'q12',receipt};
}

function openDialog({sentence=false, initialSeek=false, account={stale:false,owner:'synthetic'}, results=null,
  online, manual=false}={}) {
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
  const data = online || sample(), origin = 'https://desk.invalid';
  const src = (online ? origin : 'sage-preview://desk') + data.src;
  const audio = Object.assign(new Element(), {
    src, currentSrc:src, duration:data.duration ?? 9, readyState:4, paused:true, volume:.7, muted:false,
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
    createElement:name=>name==='dialog'?get('dialog'):Object.assign(new Element(),{tag:name}), querySelector:()=>null
  });
  const ctx = vm.createContext({
    document, audio, AbortController, URL, listeningClipPlayer:null,
    location:online ? {protocol:'https:',origin,pathname:data.path} :
      {protocol:sentence?'sage-preview:':'https:',href:'sage-preview://desk/test'},
    currentQuestionId:data.id, rawTest:data.original, test:data.paper, activeSectionIndex:0,
    latestResults:online ? data.receipt.submission.results : results, resultIds:row=>row.ids,
    PracticeAccount:account, practiceContext:{read_only:true,desktop_listening:true,task_id:8},assignedSectionNumber:2,
    setTimeout(fn,ms) { timers.set(++nextTimer,{fn,ms}); return nextTimer; },
    clearTimeout(id) { timers.delete(id); }
  });
  ctx.window = ctx;
  ctx.addEventListener = get('window').addEventListener.bind(get('window'));
  vm.runInContext(engine,ctx);
  vm.runInContext(study,ctx);
  if (online) {
    vm.runInContext(intensive,ctx);
    vm.runInContext(clips,ctx);
    ctx.DesktopListeningClips.bind(data.receipt);
  }
  const question = data.section.groups.flatMap(g=>g.questions).find(q=>String(q.id)===data.id);
  const close = ctx.DesktopListeningStudy.open(get('entry'),data.section,question,manual);
  const click = key => get(key).emit('click');
  const seek = time => { get('seek').value=String(time); get('seek').emit('input'); };
  const rate = speed => { get('rate').value=String(speed); get('rate').emit('change'); };
  const status = () => get('status').textContent;
  const expire = (limit=10000) => {
    assert.equal(timers.size,1);
    const [id,{fn,ms}] = [...timers][0];
    assert(ms > 0 && ms <= limit);
    timers.delete(id);
    fn();
  };
  return {audio, get, click, seek, rate, status, close, ctx, writes, plays, timers, expire, focus:()=>focus};
}

test('a passage plays the entire interval and compares repeated words across sentence boundaries', () => {
  const online = onlinePaper(), d = openDialog({online});
  const {get,click,audio,ctx} = d, study = ctx.DesktopListeningStudy;
  const clip = study.currentClip(online.section);
  assert.equal(get('dialog').dataset.mode,'passage');
  assert.equal(study.title(clip),'答案片段精听');
  assert.equal(study.rowLabel(clip),'原文第 2–4 句');
  assert.match(get('range').textContent,/答案片段 +0:01\.0 – 0:05\.0/);
  assert.equal(get('track').afterNode.textContent,'交卷原答　A,B');
  assert.equal(get('answer').children.length,0);
  click('play'); audio.settle();
  assert.deepEqual(d.plays,[[1,1.25,false]]);
  audio.position=4.1; audio.emit('timeupdate');
  assert(!audio.paused);
  audio.position=5; audio.emit('timeupdate');
  assert(audio.paused);
  get('input').value="Go now turn left we're here";
  get('input').emit('input');
  click('check');
  const shown = get('answer').children;
  assert.deepEqual(shown[0].children.map(group=>group.children[1].textContent),['A,B','A,C']);
  assert.match(shown[1].textContent,/答案片段 · 原文第 2–4 句/);
  assert.match(shown[2].textContent,/匹配 6 \/ 7 词/);
  const lines = shown.filter(el=>el.dataset.line);
  assert.deepEqual(lines.map(el=>el.dataset.line),['02','03','04']);
  const marked = el => el.children.filter(n=>n.tag==='mark').map(n=>n.textContent);
  assert.deepEqual(lines.map(marked),[[],['Now'],[]]);
  assert.deepEqual(marked(shown.at(-1)),[]);
  assert.deepEqual(shown.filter(el=>el.tag==='div').map(el=>el.textContent),['现在出发。','现在左转。','我们到了。']);
  assert.equal(online.receipt.submission.answers['q12,q13'],'A,B');
  d.close();
  assert.equal(get('answer').children.length,0);
  assert.equal(audio.destination,7);
});

test('a full minute at half speed survives the first one-minute timer, longer links stay manual', () => {
  for (const end of [61,61.001]) {
    const online = {...onlinePaper(),duration:70};
    Object.assign(online.receipt.answer_clips.q12,{end,duration:70});
    const d = openDialog({online});
    if (end === 61) {
      assert.equal(d.get('dialog').dataset.mode,'passage');
      d.rate(.5);
      d.click('play');
      d.audio.settle();
      d.audio.emit('playing');
      assert.deepEqual(d.plays,[[1,.5,false]]);
      d.audio.position=31;
      d.expire(60000);
      assert(!d.audio.paused);
      assert.equal(d.timers.size,1);
      d.audio.position=end;
      d.audio.emit('timeupdate');
      assert(d.audio.paused);
      assert.equal(d.timers.size,0);
    } else assert.equal(d.get('dialog').dataset.mode,'manual');
    d.close();
  }
});

test('group and shared evidence use each real question ID while preserving its own score and submission', () => {
  for (const [id,submitted,answer] of [['q13','A,B','A,C'],['45','未作答','B'],['q15','D,B','B,D']]) {
    const online = {...onlinePaper(),id};
    const {get,click,ctx,close} = openDialog({online});
    assert.equal(get('dialog').dataset.mode,'sentence');
    const clip = ctx.DesktopListeningStudy.currentClip(online.section);
    assert.equal(ctx.DesktopListeningStudy.title(clip),'答案句精听');
    assert.equal(clip.start,4);
    assert.equal(clip.endIndex,3);
    get('answer').hidden=true;
    click('reveal');
    const [pair,heading,en,cn] = get('answer').children;
    assert.deepEqual(pair.children.map(group=>group.children[1].textContent),[submitted,answer]);
    assert.equal(heading.textContent,'答案原句');
    assert.equal(en.textContent,'We’re here.');
    assert.equal(cn.textContent,'我们到了。');
    close();
  }
  const online = onlinePaper();
  delete online.receipt.answer_clips.q13;
  const d = openDialog({online});
  const current = id => d.ctx.DesktopListeningClips.current(online.section,id);
  assert.equal(current('q12').kind,'passage');
  for (const missing of ['q13','q12,q13','14','toString']) assert.equal(current(missing),null);
  d.close();
});

test('numeric group IDs stay distinct from question numbers even on blank and perfect submissions', () => {
  for (const [value,awarded] of [['',0],['B,D',0],['A,D',1],['C,A',2]]) {
    const online = {...onlinePaper(),id:'92'};
    for (const section of [online.section,online.original.sections[0]]) {
      section.groups[0].questions.forEach((q,i)=>{q.id=91+i;});
    }
    const {submission,answer_clips:links} = online.receipt;
    links['91']=links['92']=links.q12;
    delete links.q12;
    delete links.q13;
    delete submission.answers['q12,q13'];
    if (value) submission.answers['91,92']=value;
    Object.assign(submission.results[0],{ids:['91','92'],answer_key:'91,92',value,awarded,
      correct:awarded===2,status:['incorrect','partial','correct'][awarded]});
    const d = openDialog({online});
    assert.equal(d.get('dialog').dataset.mode,'passage');
    assert.equal(d.ctx.DesktopListeningClips.current(online.section,'13'),null);
    assert.equal(d.get('track').afterNode?.textContent,awarded===2 || !value ? undefined : '交卷原答　'+value);
    d.get('answer').hidden=true;
    d.click('reveal');
    const pair = d.get('answer').children[0];
    assert.deepEqual(pair.children.map(group=>group.children[1].textContent),[value || '未作答','A,C']);
    d.close();
  }
});

test('older separate group answers are checked in scorer order, never by number or by guessing', () => {
  for (const [answers,mode] of [[{q13:' B ',q12:'A'},'passage'],[{q13:'A',q12:'B'},'manual'],[{12:'A',13:'B'},'manual']]) {
    const online = onlinePaper();
    online.receipt.submission.answers=answers;
    const d = openDialog({online});
    assert.equal(d.get('dialog').dataset.mode,mode);
    d.close();
  }
});

test('manual override and incomplete or ambiguous receipts never borrow a nearby sentence', () => {
  for (const change of [
    null,
    m=>{delete m.kind;}, m=>{delete m.end_row_index;}, m=>{delete m.duration;},
    m=>{m.kind='sentence';}, m=>{m.kind='approximate';}, m=>{m.start_row_index=-1;},
    m=>{m.end_row_index=1;}, m=>{m.end_row_index=5;}, m=>{m.start_row_index='1';},
    m=>{m.row_index=1;},
    m=>{m.start=NaN;}, m=>{m.end=1;}, m=>{m.end=9.1;}, m=>{m.duration=10;},
    (_,o)=>{o.section.transcript[2].en=' ';}, (_,o)=>{o.original.sections[0].groups[0].questions[1].title='changed';},
    (_,o)=>{o.receipt.synced=false;}, (_,o)=>{o.receipt.material_version='f'.repeat(64);},
    (_,o)=>{o.receipt.attempt_id=28;}, (_,o)=>{o.receipt.review_unavailable='material_changed';},
    (_,o)=>{o.path+='/other';}, (_,o)=>{o.section.audio+='/other';},
    (_,o,r)=>{r.ids.reverse();}, (_,o,r)=>{r.numbers[1]=99;}, (_,o,r)=>{r.answer_key='q12';},
    (_,o,r)=>{r.awarded=0;}, (_,o,r)=>{r.value='A,C';}, (_,o,r)=>{r.answer='B,C';},
    (_,o,r)=>{o.receipt.submission.results.push({...r});}
  ]) {
    const online = onlinePaper(), {receipt} = online;
    change?.(receipt.answer_clips.q12,online,receipt.submission.results[0]);
    const d = openDialog({online,manual:!change});
    assert.equal(d.get('dialog').dataset.mode,'manual',String(change));
    assert.deepEqual(d.writes,[]);
    d.seek(1); d.click('a'); d.seek(5); d.click('b');
    assert.match(d.get('range').textContent,/选段 +0:01\.0 – 0:05\.0/);
    d.close();
  }
});

test('old single-row clips still require measured media duration', () => {
  for (const measured of [true,false]) {
    const online = {...onlinePaper(),id:'45'};
    const link = online.receipt.answer_clips['45'];
    delete link.kind;
    delete link.end_row_index;
    if (!measured) delete link.duration;
    const d = openDialog({online});
    assert.equal(d.get('dialog').dataset.mode,measured ? 'sentence' : 'manual');
    d.close();
  }
});

test('changing owner, receipt, media or any transcript row invalidates an in-flight passage', () => {
  for (const change of [
    d=>{d.ctx.PracticeAccount.owner='someone else';}, d=>{d.ctx.PracticeAccount.stale=true;},
    d=>{d.ctx.document.body.dataset.receipt='28';}, d=>{d.ctx.test.material_version='f'.repeat(64);},
    d=>{d.audio.duration=8;}, d=>{d.audio.currentSrc+='/other';},
    d=>{d.ctx.test.sections[0].transcript[2].en='Other.';},
    d=>{d.ctx.test.sections[0].transcript[3].cn='变更';}
  ]) {
    const online = onlinePaper(), d = openDialog({online});
    d.click('play');
    change(d);
    d.audio.settle();
    assert.deepEqual(d.plays,[],String(change));
    assert.equal(d.ctx.DesktopListeningStudy.currentClip(online.section),null);
    d.get('answer').hidden=true;
    d.click('reveal');
    assert.equal(d.get('answer').children.length,0);
    assert(!d.get('dialog').open);
  }
  const online = onlinePaper(), d = openDialog({online});
  d.click('play');
  d.audio.settle();
  d.audio.emit('playing');
  assert(!d.audio.paused);
  online.section.transcript[2].en='Another line.';
  d.audio.emit('timeupdate');
  assert(d.audio.paused);
  assert(!d.get('dialog').open);
  assert.equal(d.timers.size,0);
});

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
