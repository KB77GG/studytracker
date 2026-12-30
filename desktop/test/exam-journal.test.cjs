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
  if (process.platform!=='win32') assert.equal(fs.statSync(file).mode&0o777,0o600);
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

function profile(platform,attrs={}) {
  // Use the compiled device and journal readers; Windows has neither getuid
  // nor meaningful owner-only POSIX mode bits.
  const files=new Map(), modules={};
  const disk={
    existsSync:name=>files.has(name),
    lstatSync:name=>({nlink:1,size:Buffer.byteLength(files.get(name)),isFile:()=>true,
      mode:platform==='win32'?0o666:0o600,uid:platform==='win32'?0:501,...attrs}),
    readFileSync:name=>files.get(name),
    writeFileSync(name,value,opts){
      assert.equal(opts.flag,'wx');
      assert(!files.has(name));
      files.set(name,value);
    },
    renameSync(from,to){files.set(to,files.get(from));files.delete(from);},
  };
  function load(key){
    if(key==='electron')return {app:{getPath:()=>'/profile'}};
    if(key==='node:fs')return disk;
    if(key==='node:path')return require('node:path').posix;
    if(key==='./policy')return require('../dist/main/policy');
    if(!key.startsWith('./'))return require(key);
    if(modules[key])return modules[key];
    const exports=modules[key]={};
    require('node:vm').runInNewContext(fs.readFileSync(require.resolve('../dist/main/'+key.slice(2)),'utf8'),{
      exports,require:load,URL,process:platform==='win32'?{platform}:{platform,getuid:()=>501}
    });
    return exports;
  }
  return {files,device:load('./exam').device,journal:load('./exam-journal')};
}

test('Windows keeps the device id and restores the same server-bound journal without POSIX uid',()=>{
  const {device,journal,files}=profile('win32');
  const id=device();
  assert.match(id,/^[a-f0-9]{32}$/);
  assert.equal(device(),id);
  const session={},ipc=new EventEmitter(),mainFrame={url:base+'5'};
  journal.attachJournal({session,ipc,mainFrame},'/profile');
  journal.bindJournal(session,origin,mainFrame.url,'a'.repeat(32)+'/reading');
  const event={senderFrame:mainFrame};
  ipc.emit('exam-journal',event,raw);
  assert.equal(event.returnValue,true);
  ipc.emit('exam-journal',event);
  assert.equal(event.returnValue,raw);
  files.set('/profile/exam-device','z'.repeat(32));
  assert.throws(device);
});

test('both platforms reject non-regular, linked and oversized profile files; Mac still checks uid and mode',()=>{
  for(const platform of ['win32','darwin']){
    for(const attrs of [{nlink:2},{isFile:()=>false},{size:33}])
      assert.throws(profile(platform,attrs).device);
  }
  assert.throws(profile('darwin',{uid:512}).device);
  assert.throws(profile('darwin',{mode:0o644}).device);
  assert.match(profile('darwin').device(),/^[a-f0-9]{32}$/);
});
