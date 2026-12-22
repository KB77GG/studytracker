'use strict';
const assert=require('node:assert/strict');
const {EventEmitter}=require('node:events');
const {monitor}=require(process.env.D112_BUILD + '/dist/main/exam');
require(process.cwd()+'/static/js/desktop_exam_guard.js');
function exercise(order,ret){
  const w=new EventEmitter(), wc=w.webContents=new EventEmitter(), power=new EventEmitter();
  const page=new EventTarget(), doc=new EventTarget(), log=[];
  const origin='http://127.0.0.1:36701';
  wc.session={};
  wc.getURL=()=>origin+'/practice/desktop/exams/8';
  wc.isDestroyed=w.isDestroyed=wc.isLoadingMainFrame=w.isVisible=w.isMinimized=()=>false;
  const guard=DesktopExamGuard.watch({doc,win:page,active:()=>true,exempt:()=>false,warn:()=>{},send:k=>log.push(k)});
  wc.send=(name,away,stamp,asleep,powerEdge)=>{
    assert.equal(name,'exam-focus');
    assert(Number.isSafeInteger(stamp));
    page.dispatchEvent(new CustomEvent(name,{detail:JSON.stringify({away,stamp,asleep,powerEdge})}));
  };
  monitor(w,origin,power);
  function step(k,state){
    if(k===5){
      doc.hidden=!state;
      doc.dispatchEvent(new Event('visibilitychange'));
    }else (k<3?w:power).emit((state?['focus','restore','show','resume','unlock-screen']:['blur','minimize','hide','suspend','lock-screen'])[k]);
  }
  for(const k of order) {step(k,0);step(k,0);assert(guard.away())}
  assert.deepEqual(log,['blur','hidden']);
  for (let i=0;i<ret.length;i++){
    step(ret[i],1);step(ret[i],1);
    assert.equal(guard.away(),i!==ret.length-1);
    assert.equal(log.length,i===ret.length-1?3:2);
  }
  assert.deepEqual(log,['blur','hidden','visible']);
  w.emit('closed');wc.emit('destroyed');
  assert.equal(power.eventNames().length,0);
}
let n=0;
function perm(active,rest){
 if(active.length) {
  exercise([...active].sort(), active);
  exercise(active,[...active].sort().reverse());n+=2;
 }
 for (const k of rest) perm([...active,k],rest.filter(v=>v!==k));
}
perm([],[0,1,2,3,4,5]);
assert.equal(n,3912);
console.log('ORDER_CHECKS',n);
