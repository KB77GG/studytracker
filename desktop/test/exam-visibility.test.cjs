'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {EventEmitter}=require('node:events');
const {monitor,observe}=require('../dist/main/exam');
const origin='http://127.0.0.1:56890';
const page=origin+'/practice/desktop/exams/1';

function setup(t){
  const win=new EventEmitter(), wc=win.webContents=new EventEmitter();
  let visible=false, minimized=false, loading=false, url=page, probes=0;
  const sent=[];
  wc.session={};
  wc.getURL=()=>url;
  wc.isDestroyed=win.isDestroyed=()=>false;
  wc.isLoadingMainFrame=()=>loading;
  const notices=[];
  wc.send=(key,value)=>{if(key==='exam-close') return notices.push(key);assert.equal(key,'exam-focus');sent.push(value);};
  win.isVisible=()=>{probes++;return visible;};
  win.isMinimized=()=>minimized;
  t.mock.timers.enable({apis:['setInterval']});
  const tick=()=>t.mock.timers.tick(500);
  monitor(win,origin);
  wc.emit('did-finish-load');
  const active=()=>observe(wc.session,origin,page+'/listening/start','active');
  const finish=()=>observe(wc.session,origin,page+'/reading/expire','finished');
  return {win,wc,active,finish,tick,sent,notices,probes:()=>probes,
    visible:v=>{visible=v;tick();}, minimized:v=>{minimized=v;tick();},
    loading:v=>{loading=v;}, navigate:v=>{url=v;wc.emit('did-finish-load');}};
}

test('missed macOS hide and return after first display, no synthetic launch absence',t=>{
  const x=setup(t);
  x.active();x.tick();x.tick();
  x.visible(true);
  assert(!x.sent.includes(true));
  x.sent.length=0;
  x.visible(false);x.tick();x.visible(true);x.tick();
  assert.deepEqual(x.sent,[true,false]);
  x.minimized(true);x.minimized(false);
  assert.deepEqual(x.sent,[true,false,true,false]);
});

test('native blur survives visibility recovery until real focus',t=>{
  const x=setup(t);
  x.visible(true);x.active();x.tick();
  x.sent.length=0;
  x.win.emit('blur');
  x.visible(false);x.visible(true);
  x.win.emit('restore');x.tick();
  assert(x.sent.length && x.sent.every(Boolean));
  x.win.emit('focus');
  assert.equal(x.sent.at(-1),false);
});

test('native event and subsequent matching sample do not add an interval',t=>{
  const x=setup(t);
  x.visible(true);x.active();x.tick();
  x.sent.length=0;
  x.win.emit('minimize');x.minimized(true);
  x.win.emit('restore');x.minimized(false);
  assert.deepEqual(x.sent,[true,false]);
});

test('reload skips transient navigation visibility, new document reconciles prior hide',t=>{
  const x=setup(t);
  x.visible(true);x.active();x.tick();
  x.sent.length=0;
  x.loading(true);x.visible(false);x.visible(true);
  x.loading(false);x.navigate(page);
  assert.deepEqual(x.sent,[false]);
  x.visible(false);
  x.loading(true);x.visible(true);
  x.loading(false);x.navigate(page);
  assert.deepEqual(x.sent,[false,true,false]);
});

for(const exit of ['finished','navigation','closed','destroyed']) {
  test('only active exam probes, stops on '+exit,t=>{
    const x=setup(t);
    const before=x.probes();
    x.visible(true);x.tick();
    assert.equal(x.probes(),before);
    x.active();x.tick();
    assert(x.probes()>before);
    if(exit==='finished') x.finish();
    if(exit==='navigation') x.navigate(origin+'/practice/desktop/');
    if(exit==='closed') x.win.emit('closed');
    if(exit==='destroyed') x.wc.emit('destroyed');
    const end=x.probes();
    x.tick();x.tick();
    assert.equal(x.probes(),end);
  });
}

test('the window stays for the whole exam and closes normally around it',t=>{
  const x=setup(t);
  const close=()=>{let kept=false;x.win.emit('close',{preventDefault(){kept=true;}});return kept;};
  assert.equal(close(),false);
  x.active();
  assert.equal(close(),true);
  assert.deepEqual(x.notices,['exam-close']);
  x.navigate(origin+'/offline');
  assert.equal(close(),true);
  assert.equal(x.notices.length,1);
  x.finish();
  assert.equal(close(),false);
});
