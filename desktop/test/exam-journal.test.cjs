'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const fs = require('node:fs');
const {join} = require('node:path');
const {bindJournal,attachJournal,clearJournals} = require('../dist/main/exam-journal');
const origin='http://127.0.0.1:52400';
const base=origin+'/practice/desktop/exams/';
const state={page:'b'.repeat(32),dirty:true,pending:false,events:[{type:'hidden',client_ts:100}]};
const raw=JSON.stringify(state);

function setup(t){
  const root=fs.mkdtempSync(join(require('node:os').tmpdir(),'exam-journal-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const session={}, ipc=new EventEmitter(), frame={url:base+'1'};
  attachJournal({session,ipc,mainFrame:frame},root);
  function bind(id='1',owner='a',section='listening'){
    frame.url=base+id;
    bindJournal(session,origin,frame.url,owner.repeat(32)+'/'+section);
  }
  function send(value,senderFrame=frame){
    const event={senderFrame};
    ipc.emit('exam-journal',event,value);
    return event.returnValue;
  }
  return {root,session,send,bind,frame};
}

test('a server-bound subject only, never a different frame, student or session',t=>{
  const {root,session,bind,send,frame}=setup(t);
  assert.equal(send(raw),false);
  bind();
  assert.equal(send(raw,{url:frame.url}),false);
  assert.equal(send(raw),true);
  const file=join(root,fs.readdirSync(root)[0]);
  assert.equal(fs.statSync(file).mode&0o777,0o600);
  assert.equal(send(),raw);
  bind('1','c'); assert.equal(send(),'');
  bind('2'); assert.equal(send(),'');
  bind(); assert.equal(send(),raw);
  frame.url=base+'3';
  assert.equal(send(),false);
  bindJournal(session,origin,frame.url);
  assert.equal(send(),false);
  bind('1','a','reading');
  assert.equal(send(),'');
  assert(!fs.existsSync(file));
  assert.equal(send(raw),true);
  bind('1','a','finished');
  assert.equal(send(),'');
  assert.equal(send(raw),false);
  assert.deepEqual(fs.readdirSync(root),[]);
});

test('bounded typed metadata with atomic replacement, no text or answer fields',t=>{
  const {bind,send}=setup(t);bind();
  assert.equal(send(raw),true);
  for (const item of [{...state,answers:{}},{...state,dirty:1},{...state,page:'invalid'},
    ...[[{type:'hidden',client_ts:1,text:'ignored'}], [{type:'paste_blocked',client_ts:1,signal:'foreign'}],
        [{type:'copy_blocked',client_ts:1}], [...state.events,...state.events],
        Array.from({length:513},(_,i)=>({type:'blur',client_ts:i+1}))].map(events=>({...state,events}))]){
    assert.equal(send(JSON.stringify(item)),false);
    assert.equal(send(),raw);
  }
  assert.equal(send('x'.repeat(64001)),false);
  assert.equal(send(JSON.stringify({...state,events:[]})),true);
  assert.deepEqual(JSON.parse(send()).events,[]);
});

test('logout clears only exam delivery files, including abandoned temp writes',t=>{
  const {root,bind,send}=setup(t);bind();
  send(raw);bind('2');send(raw);
  for(const name of ['exam-device','exam-other-listening','exam-'+'a'.repeat(64)+'-reading-0123456789abcdef']) {
    fs.writeFileSync(join(root,name),'');
  }
  clearJournals(root);
  assert.deepEqual(fs.readdirSync(root).sort(),['exam-device','exam-other-listening']);
});

