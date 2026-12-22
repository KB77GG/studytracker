'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {EventEmitter}=require('node:events');
const {monitor,observe,withinExam}=require(process.env.D112_BUILD + '/dist/main/exam');
require(process.cwd()+'/static/js/desktop_exam_guard.js');

function fixture(){
  const power=new EventEmitter(), win=new EventEmitter(), wc=win.webContents=new EventEmitter();
  const origin='http://127.0.0.1:32844', path=origin+'/practice/desktop/exams/4';
  wc.session={};
  wc.getURL=()=>path;
  wc.isDestroyed=win.isDestroyed=wc.isLoadingMainFrame=()=>false;
  win.isVisible=win.isMinimized=()=>false;
  const doc=new EventTarget(),page=new EventTarget(),events=[],guards=[],stamps=[];
  const watcher=DesktopExamGuard.watch({doc,win:page,active:()=>true,exempt:()=>false,
    warn:()=>{},send:(kind,_signal,stamp)=>{events.push(kind);stamps.push(stamp);},protect:event=>guards.push(event)});
  wc.send=(channel,away,stamp,asleep,powerEdge)=>{
    assert.equal(channel,'exam-focus');
    page.dispatchEvent(new CustomEvent(channel,{detail:JSON.stringify({away,stamp,asleep,powerEdge})}));
  };
  monitor(win,origin,power);
  const visible=hidden=>{doc.hidden=hidden;doc.dispatchEvent(new Event('visibilitychange'));};
  return {power,win,wc,events,guards,stamps,watcher,visible,path,origin};
}
for(const order of [['resume','unlock-screen','focus'],['unlock-screen','focus','resume'],['focus','resume','unlock-screen']]){
  test('only final foreground closes a departure '+order.join('/'),()=>{
    const {power,win,wc,watcher,visible,events,stamps}=fixture();
    win.emit('blur');win.emit('minimize');win.emit('hide');visible(true);
    power.emit('lock-screen');power.emit('suspend');power.emit('suspend');
    win.emit('restore');win.emit('show');visible(false);
    for(const edge of order){
      assert(watcher.away());
      (edge==='focus'?win:power).emit(edge);
    }
    assert(!watcher.away());
    power.emit('resume');power.emit('unlock-screen');
    assert.deepEqual(events,['blur','hidden','visible']);
    assert(stamps.every(Number.isSafeInteger));
    win.emit('closed');wc.emit('destroyed');
    assert.deepEqual(power.eventNames(),[]);
    power.emit('lock-screen');assert(!watcher.away());
  });
}
test('resume without a recorded departure protects, never invents a leave',()=>{
  const {guards,events,power}=fixture();
  power.emit('resume');
  assert.deepEqual(guards,[{away:false,asleep:false,powerEdge:true}]);
  assert.deepEqual(events,[]);
});
test('focus alone cannot erase simultaneous hide, minimize or document visibility',()=>{
  const {win,visible,events}=fixture();
  win.emit('minimize');win.emit('hide');win.emit('focus');win.emit('restore');visible(true);win.emit('show');
  assert.deepEqual(events,['blur','hidden']);
  visible(false);
  assert.deepEqual(events,['blur','hidden','visible']);
});
test('timer gap, frozen monotonic clock and backwards wall jump each demand re-check',()=>{
  let w=0,m=0,calls=0;
  const check=DesktopExamGuard.gapDetector(()=>calls++,()=>w,()=>m);
  w+=1000;m+=1000;check();assert.equal(calls,0);
  w+=4001;m+=4001;check();check();assert.equal(calls,1);
  w+=70000;check();assert.equal(calls,2);
  w-=90000;m+=10;check();assert.equal(calls,3);
});
test('active exam CSS whitelist remains exact',()=>{
  const {wc,win,path,origin}=fixture();
  observe(wc.session,origin,path+'/listening/start','active');
  try{
    const allow=file=>withinExam(wc.session,origin,origin+'/static/css/'+file,'stylesheet');
    assert(allow('desktop_theme.css')&&allow('desktop_exam.css'));
    assert(!allow('desktop.css')&&!allow('desktop_theme.css.js')&&!allow('desk_v2.css'));
  } finally {win.emit('closed');}
});
