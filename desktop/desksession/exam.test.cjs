'use strict';
// Native callbacks -> preload -> real guard & exam page -> Flask test client.
// No socket, browser engine, user profile, timed exam or paper is needed.
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {join} = require('node:path');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const {native, timers, origin, home, exam, logout, identity} = require('./native.cjs');

function fixture(t,w) {
  const py=spawn(process.env.P,['-IB',join(__dirname,'channel.py')],{stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:py.stdout})[Symbol.asyncIterator]();
  const end=new Promise(resolve=>py.once('exit',resolve));
  t.after(async()=>{py.stdin.end();assert.equal(await end,0);});
  let queue=Promise.resolve();
  function send(packet) {
    return queue=queue.then(async()=>{
      py.stdin.write(JSON.stringify(packet)+'\n');
      const line=await lines.next();
      assert(!line.done,'Flask fixture ended');
      return JSON.parse(line.value);
    });
  }
  async function request(url,type='mainFrame',method='GET',headers={},data=null) {
    const call=w.begin(url,type,method);
    assert(call.allowed);
    const actual=call.headers(headers).requestHeaders;
    assert(actual);
    if (url.startsWith(exam)) assert.match(actual['X-Desktop-Device'],/^[a-f0-9]{32}$/);
    const response=await send([new URL(url).pathname,method,actual,data]);
    assert(!call.receive(response.status,response.headers).cancel);
    if (response.status===302) call.redirect(new URL(response.headers.Location[0],origin).href);
    return response;
  }
  async function enter() {
    assert((await request(home)).login);
    const login=await request(origin+'/login','mainFrame','POST');
    assert.equal(login.status,302);
    assert.equal(origin+login.headers.Location[0],home);
    assert((await request(home)).desk);
    w.commit(home);
    const me=await request(identity,'xhr');
    assert.equal(me.status,200);
    return me.body.owner_key;
  }
  return {send,request,enter};
}

test('channel confirmation, account invalidation and guest landing are separate assertions', async t=>{
  const n=await native(), w=n.open(), f=fixture(t,w);
  await f.enter();
  assert(w.frame(logout) && n.exiting());
  assert.equal((await f.request(logout)).status,302);
  assert(!n.exiting());
  assert.equal((await f.request(identity,'xhr')).status,401);
  assert((await f.request(home)).login);
});

async function seat(f,w) {
  const owner=await f.enter();
  await f.send('run');
  const denial=await f.request(identity,'xhr');
  assert.equal(denial.body.error,'exam_active');
  assert.equal(denial.status,409);
  assert.equal(w.wc.getURL(),home);
  const next=await f.request(home);
  assert.equal(next.status,302);
  assert.equal(origin+next.headers.Location[0],exam);
  const page=await f.request(exam);
  assert.equal(page.headers['X-Desktop-Exam'][0],'active');
  assert.equal(page.body.owner,owner);
  assert.equal(page.body.section,'reading');
  w.commit(exam);
  assert(!w.close() && !w.begin(logout).allowed);
  return page.body;
}

test('server resolves the old sitting, finished releases the pin before the new preparation', async t=>{
  const n=await native(), w=n.open(), f=fixture(t,w);
  await seat(f,w);
  await f.send('replace');
  assert(!w.begin(identity,'xhr').allowed);
  assert(!w.begin(home+'exams/72').allowed);
  const onward=await f.request(exam);
  assert.equal(onward.status,302);
  assert.equal(onward.headers['X-Desktop-Exam'][0],'finished');
  assert.equal(origin+onward.headers.Location[0],home+'exams/72');
  assert(w.begin(home+'exams/72').allowed && w.close());
});

function dom(config) {
  const nodes = new Map();
  function element() {
    return Object.assign(new EventTarget(),{
      children:[],hidden:true,dataset:{},style:{},textContent:'',
      classList:{toggle(){},remove(){}}, replaceChildren(){}, close(){}, pause(){}, hasAttribute:()=>false
    });
  }
  const get=id=>{
    if (!nodes.has(id)) nodes.set(id,element());
    return nodes.get(id);
  };
  const body=element();
  body.dataset.exam=JSON.stringify(config);
  const document=Object.assign(new EventTarget(),{body,createElement:element,getElementById:get,hidden:false});
  const window=new EventTarget(), storage=new Map();
  const sessionStorage={
    getItem:key=>storage.get(key)??null, removeItem:key=>storage.delete(key),
    setItem:(key,value)=>storage.set(key,value)
  };
  return {document,window,sessionStorage,get};
}

async function render(w,f,config) {
  const view=dom(config), jobs=timers(), calls=[], failures=[];
  const transport={offline:false};
  async function fetch(path, options) {
    const data=JSON.parse(options.body);
    const action=path.split('/').at(-1);
    calls.push({action,data});
    if (transport.offline) throw Error('Disconnected');
    try {
      const reply=await f.request(origin+path,'xhr',options.method,{...options.headers,Origin:origin},data);
      assert.equal(reply.status,200,action+' '+reply.body?.error);
      const block=transport.block;
      if (block && action==='resume') {
        transport.block=null;
        block.arrived.resolve();
        await block.release.promise;
      }
      return Response.json(reply.body);
    } catch (error) {failures.push(error);throw error;}
  }
  const {context}=await w.preload({...view, ...jobs.api, crypto, performance, AbortSignal, fetch,
    DesktopExamPaper:{render(units){assert.equal(units.length,0);}}});
  for (const name of ['desktop_exam_guard','desktop_exam']) {
    const path=join(__dirname,'../../static/js',name+'.js');
    await vm.runInContext(readFileSync(path,'utf8'),context,{filename:name+'.js'});
  }
  const until=async predicate=>{
    const end=Date.now()+4000;
    while (!predicate()) {
      if (failures.length) throw failures[0];
      if (Date.now()>=end) assert.fail(JSON.stringify([String(predicate),calls.map(c=>[c.action,c.data.type,c.data.trail?.length]),view.get('notice').textContent,view.get('reason').textContent,view.get('desk').inert,jobs.count(80),events().map(e=>e.type)]));
      await new Promise(done=>setTimeout(done,5));
    }
    assert.deepEqual(failures,[]);
  };
  const ready=()=>!view.get('desk').hidden && !view.get('desk').inert;
  const events=()=>JSON.parse(w.sync('exam-journal')).events;
  await until(ready);
  return {...view,ready,events,transport,jobs,calls,until};
}

test('native focus and power edges, offline journal, stale resume and real proctor counters', async t=>{
  const n=await native(), w=n.open(), f=fixture(t,w);
  const config=await seat(f,w);
  const prepare=await f.request(exam+'/reading/prepare','xhr','POST',
    {Origin:origin,'X-Practice-Owner':config.owner},{pledge:true,sound:false,page:'a'.repeat(32)});
  assert.equal(prepare.status,200,prepare.body?.error);
  assert(prepare.body.guard.acked && prepare.body.guard.device_bound);
  const v=await render(w,f,config);
  assert.equal(v.calls[0].action,'resume');
  assert(!w.close());
  assert.match(v.get('warning').textContent,/不能关闭/);
  v.transport.offline=true;
  w.win.emit('blur');
  v.document.hidden=true;
  v.document.dispatchEvent(new Event('visibilitychange'));
  assert(!v.ready());
  await v.until(()=>v.get('notice').textContent.includes('连接中断'));
  n.powerMonitor.emit('suspend');
  n.powerMonitor.emit('lock-screen');
  w.win.emit('focus');
  n.powerMonitor.emit('resume');
  assert(!v.ready());
  n.powerMonitor.emit('unlock-screen');
  assert(!v.ready());
  assert.deepEqual(v.events().map(e=>e.type),['blur','hidden']);
  for (const name of ['copy','paste']) {
    assert(!v.document.dispatchEvent(new Event(name,{cancelable:true})));
  }
  v.document.hidden=false;
  v.document.dispatchEvent(new Event('visibilitychange'));
  await new Promise(done=>setImmediate(done)); // settle rejected sends before restoring transport
  const log=v.events();
  assert.deepEqual(log.map(e=>e.type),['blur','hidden','copy_blocked','paste_blocked','visible']);
  assert(log.every((e,i)=>!i || log[i-1].client_ts<e.client_ts));
  assert(!v.ready());
  const block=v.transport.block={arrived:Promise.withResolvers(),release:Promise.withResolvers()};
  v.transport.offline=false;
  v.jobs.fire(80);
  await v.until(()=>!v.transport.block);
  await block.arrived.promise;
  assert(!v.ready());
  n.powerMonitor.emit('suspend');
  block.release.resolve();
  await v.until(()=>v.events().length===2);
  assert(!v.ready());
  n.powerMonitor.emit('resume');
  v.jobs.fire(80);
  await v.until(()=>v.ready() && v.events().length===0);
  assert(v.calls.some(c=>c.action==='resume' && c.data.trail?.length===5));
  assert.deepEqual(await f.send('counts'),[2,1,1,0,false]);
  w.win.visible=false;
  n.clock.fire(150);
  assert(!v.ready());
  w.win.visible=true;
  n.clock.fire(150);
  v.jobs.fire(80);
  await v.until(()=>v.ready() && !v.events().length);
  assert.deepEqual(await f.send('counts'),[3,1,1,0,false]);
  assert.equal(w.sync('exam-journal',JSON.stringify({...JSON.parse(w.sync('exam-journal')),answers:{}})),false);
  const peer=await native(), other=peer.open(), call=other.begin(exam+'/reading/resume','xhr','POST');
  assert(call.allowed);
  const h=call.headers({Origin:origin,'X-Practice-Owner':config.owner}).requestHeaders;
  const conflict=await f.send([new URL(exam).pathname+'/reading/resume','POST',h,{page:'b'.repeat(32)}]);
  assert.equal(conflict.status,409);
  assert.equal(conflict.body.error,'device_conflict');
  assert.deepEqual(await f.send('counts'),[3,1,1,1,false]);
  n.app.emit('before-quit');
  assert(w.close());
});
