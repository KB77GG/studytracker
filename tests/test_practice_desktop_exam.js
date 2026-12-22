'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
require('../static/js/desktop_exam_guard.js');
require('../static/js/practice_table.js');
require('../static/js/practice_renderers.js');
require('../static/js/desktop_exam_paper.js');

function setup() {
  let active=true, exempt=false;
  const events=[], win=new EventTarget(), doc=new EventTarget();
  const monitor=DesktopExamGuard.watch({win,doc,active:()=>active,exempt:()=>exempt,send:(type,signal)=>events.push([type,signal]),warn:()=>{}});
  const emit=away=>win.dispatchEvent(new CustomEvent('exam-focus',{detail:away}));
  function hide(value){doc.hidden=value;doc.dispatchEvent(new Event('visibilitychange'));}
  return {events,emit,doc,hide,monitor,pause:()=>{active=false;},allow:()=>{exempt=true;}};
}
test('one interval for native loss, minimize, visibility and delayed foreground',()=>{
  const {events,emit,hide,monitor,pause}=setup();
  emit(true); hide(true); emit(true); emit(false);
  assert(monitor.away());
  hide(false); emit(false);
  pause(); hide(true);
  assert.deepEqual(events.map(e=>e[0]),['blur','hidden','visible']);
});
test('native focus without document hide reports a single pair',()=>{
  const {events,emit}=setup();
  emit(true);emit(false);emit(false);
  assert.deepEqual(events.map(e=>e[0]),['blur','hidden','visible']);
});
test('clipboard and drop restrictions use only fixed signals, honoring exemption',()=>{
  const {events,doc,allow}=setup();
  for(const name of ['copy','cut','paste','drop','beforeinput','keydown']) {
    const event=new Event(name,{cancelable:true});
    Object.assign(event,{ctrlKey:true,key:'V',inputType:'insertFromPaste'});
    Object.defineProperty(event,'clipboardData',{get(){throw Error('unexpected read');}});
    assert.equal(doc.dispatchEvent(event),false);
  }
  assert.deepEqual(events.map(e=>e[1]),['copy','cut','paste','drop','beforeinput','paste']);
  allow();
  assert(doc.dispatchEvent(new Event('copy',{cancelable:true})));
});
test('existing combined and exact choice shapes, text, bank, tables and escaped labels',()=>{
  const bank=[{key:'A',text:'<script>'},{key:'B',text:'Second'}];
  const questions=[{id:'a',number:1},{id:'b',number:2}];
  const combined=DesktopExamPaper.groupHtml({bank,questions,response_layout:'combined_multi',max_selections:2},'',{'a,b':'A'});
  assert.match(combined,/data-answer="a,b"/);
  assert.match(combined,/value="A" checked/);
  assert(!combined.includes('<script>'));
  assert.match(combined,/aria-label="Q1, 2 A  &lt;script&gt;"/);
  assert.match(combined,/aria-label="Q1, 2 B  Second"/);
  const group=DesktopExamPaper.groupHtml({bank,questions:[
    {...questions[0],response_kind:'group_select'},
    {...questions[1],options:bank,response_kind:'multiple_choice_multiple',max_selections:2},
    {id:'c',number:3,options:[]}
  ],rows:[[{text:'$a$'}]],collect:'Fill $c$'},'',{a:'A',c:'a"b'});
  for (const pattern of [/<select data-answer="a"/,/<table>/,/data-answer="b"/,/data-answer="c"/,/a&quot;b/]) assert.match(group,pattern);
});
test('a pagehide for internal refresh does not begin a departure',()=>{
  const win=new EventTarget(),doc=new EventTarget(), events=[];
  DesktopExamGuard.watch({win,doc,active:()=>true,exempt:()=>false,send:e=>events.push(e),warn:()=>{}});
  win.dispatchEvent(new Event('pagehide'));
  doc.hidden=true;
  doc.dispatchEvent(new Event('visibilitychange'));
  assert.deepEqual(events,[]);
});
