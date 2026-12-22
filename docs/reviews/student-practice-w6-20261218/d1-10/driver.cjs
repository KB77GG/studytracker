'use strict';
// The normal compiled sandbox, preload and server policy remain in charge.
const {app, BrowserWindow, session} = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {setTimeout:sleep} = require('node:timers/promises');
const lab = path.dirname(process.env.HOME);
const desktop = path.resolve(__dirname, '../../../../desktop');
const {ready} = require(desktop);
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const {origin, mode, seconds} = input;
const full=false, native=false;
const {monitor}=require('./wire.cjs');
const {phase}=input;
const version = require(path.join(desktop,'package.json')).version;
let win, wc, wire, disconnected=false, systemFocus;
const mark = name => console.log('CHECK '+name);
const result = {native,focus:0,windows:0,signals:[],ranges:[],acceptedEvents:{listening:0,reading:0},
  offlineFailures:0,saves:0,manualRequests:0,lockedWritesDenied:0,errors:[]};

function write(name,value) {
  const file=path.join(lab,name);
  fs.writeFileSync(file+'.tmp',JSON.stringify(value));
  fs.renameSync(file+'.tmp',file);
}
function snapshot(){
  write('progress',{errors:result.errors,tracks:result.tracks,acceptedEvents:result.acceptedEvents,network:result.network,
    mediaErrors:result.mediaErrors,offlineFailures:result.offlineFailures,lockedWritesDenied:result.lockedWritesDenied,
    checkClock:result.checkClock,receipt:result.receipt});
}
function fail(err) {
  snapshot();
  for (const m of err.stack?.matchAll(/(?:driver|practice|lifecycle|layout|signals|native)\.cjs:(\d+)/g)||[]) mark('line-'+m[1]);
  mark('failed-'+err.name.replace(/[^a-zA-Z]/g,''));
  mark('events-'+result.signals.join('-'));
  mark('errors-'+result.errors.join('-'));
  app.exit(1);
}
process.on('uncaughtException',fail);
process.on('unhandledRejection',fail);
app.on('browser-window-focus',()=>{result.focus++;app.exit(1);});
app.on('browser-window-created',(_event,w)=>{
  result.windows++;
  systemFocus=new Set(w.listeners('focus'));
  for(const name of ['show','hide','minimize','restore','focus','blur']) w.on(name,()=>{
    if(!native && w.isVisible()) app.exit(1);
    result.signals.push(name);
  });
  const requests=w.webContents.session.webRequest;
  wire=monitor(origin,w.webContents,()=>disconnected,result,snapshot);
  requests.onResponseStarted(wire.response);
  requests.onSendHeaders(d=>{
    wire.sent(d);
    const {url,requestHeaders}=d;
    const client=Object.entries(requestHeaders).filter(([k])=>k.toLowerCase()==='x-studytracker-client');
    if(!url.startsWith(origin+'/') || url.includes('/qr-login/') || url.includes('/practice/app/') ||
       client.length!==1 || client[0][1]!=='desktop/'+version) result.errors.push('channel');
    if(url.endsWith('/submit')) result.manualRequests++;
  });
  requests.onCompleted(d=>{
    const row=wire.terminal(d);
    const {url,statusCode}=d;
    const part=url.match(/\/audio\/([1-4])$/);
    if(part && statusCode===206 && !result.ranges.includes(Number(part[1]))) result.ranges.push(Number(part[1]));
    const event=url.match(/\/(listening|reading)\/event$/);
    if(event && statusCode===200) result.acceptedEvents[event[1]]++;
    if(url.endsWith('/save') && statusCode===200) result.saves++;
    if(statusCode===409 && row.route==='reading-resume' && ['crash','locked','wake'].includes(mode)) return;
    if(statusCode===409 && ['reading-resume','reading-save','reading-submit'].includes(row.route) &&
       (result.testingLock || phase>=2)) return;
    if(statusCode>=400) result.errors.push('http'+statusCode);
  });
  requests.onErrorOccurred(d=>{
    const row=wire.terminal(d,true);
    if (row.planned && row.plannedSend && row.sent!==null && row.status===null &&
        row.resource==='xhr' && row.method==='POST' &&
        /^(reading|listening)-(event|expire|save|submit|resume)$/.test(row.route) &&
        ['ERR_CONNECTION_REFUSED','ERR_CONNECTION_RESET'].includes(row.error)) result.offlineFailures++;
    else result.errors.push(row.error);
  });
});

async function until(check, timeout=15000, interval=80) {
  const deadline=performance.now()+timeout;
  do {
    if(await check()) return;
    await sleep(interval);
  } while(performance.now()<deadline);
  throw Error('timeout');
}
const run=code=>wc.executeJavaScript(code,true);
const wait=(code,timeout,interval)=>until(()=>!wc.isLoadingMainFrame() && run(code).catch(()=>false),timeout,interval);
const node=css=>'document.querySelector('+JSON.stringify(css)+')';
const see=(css,timeout,interval)=>wait('!!'+node(css)+'?.getClientRects().length',timeout,interval);
async function click(css) {
  await wait('!!'+node(css)+'?.getClientRects().length && !'+node(css)+'.disabled');
  await run(node(css)+'.click()');
}
async function request(action) {
  const file=path.join(lab,'request');
  fs.writeFileSync(file+'.tmp',action);
  fs.renameSync(file+'.tmp',file);
  const ack=path.join(lab,'ack');
  await until(()=>fs.existsSync(ack),100000);
  fs.unlinkSync(ack);
}
async function capture(step){
  if (input.visual && (mode==='online' || ['offline','locked','expired','recovering'].includes(step))) {
    mark('layout-'+step);
    await require('./layout.cjs')(win,run,lab,result,step);
  }
}
async function start(listening) {
  await see('#intro',full?2050000:130000,500);
  assert(await run("document.querySelector('#limits').textContent.includes('3 次或 60 秒')"));
  await capture(listening?'check':'reading-check');
  if(listening) {
    await click('#sound');
    await click('#heard');
  }
  await click('#pledge');
  await click('#prepare');
  await capture(listening?'ready':'reading-ready');
  await click('#start');
  await see('#desk',5000);
  mark(listening?'listening':'reading');
}

async function fill(listening) {
  const sizes=listening?[10,10,10,10]:[13,13,14];
  const expected=listening?30:35;
  assert.deepEqual(await run("[...document.querySelectorAll('#units .unit')].map(u=>u.querySelectorAll('[data-answer]').length)"),sizes);
  let n=0;
  for(const [i,count] of sizes.entries()){
    await click('#tabs button:nth-child('+(i+1)+')');
    for(let j=0;j<count;j++){
      const el=node('[data-answer="'+(++n)+'"]');
      assert(await run(el+".focus();document.activeElement==="+el));
      await wc.insertText(n<=expected?'orchard':'wrong');
    }
  }
  await wait("document.querySelector('#count').textContent==='已答 40 / 40' && document.querySelector('#save').textContent.startsWith('已保存')");
  await request(listening?'listening':'reading');
  await capture(listening?'listening':'reading');
  mark('all-answers-persisted');
}
const clock=async()=>run("document.querySelector('#clock').textContent.split(':').reduce((a,x)=>60*a+Number(x),0)");
async function lockedSave() {
  result.testingLock=true;
  const denied=await run(`(async()=>{
    const {owner}=JSON.parse(document.body.dataset.exam);
    const base=location.pathname+'/reading';
    const page=sessionStorage.getItem(owner+':'+base);
    const response=await fetch(base+'/save',{method:'POST',headers:{'Content-Type':'application/json','X-Practice-Owner':owner},
      body:JSON.stringify({page,answers:{1:'ignored'}})});
    return response.status===409 && (await response.json()).error==='locked';
  })()`);
  result.testingLock=false;
  assert(denied);
  result.lockedWritesDenied++;
}
async function offline(){
  disconnected=true;
  await request('offline');
}
async function restart(){
  await request('restart');
  disconnected=false;
}
async function away(ms){
  win.emit('hide');win.emit('minimize');
  await sleep(ms);
  win.emit('restore');win.emit('show');
  await sleep(250);
}
async function change(){
  await click('#tabs button');
  const el=node('[data-answer="1"]');
  await run(el+'.focus();'+el+'.select()');
  await wc.insertText('changed');
  await wait(node('#notice')+".textContent.includes('中断') && "+node('#save')+".classList.contains('pending')");
  assert.equal(await run(el+'.value'),'changed');
  if(phase===1 || mode==='long') await capture('offline');
}
async function verifyDraft(){
  await see('#desk');
  assert(await run("[...document.querySelectorAll('[data-answer]')].length===40 && [...document.querySelectorAll('[data-answer]')].every((el,i)=>el.value===(i<"+(phase===1?30:35)+"?'orchard':'wrong'))"));
  assert(await run(node('#save')+".textContent.includes('恢复')"));
}
async function submit(){
  await click('#manual');
  await click('#submit');
}
async function cutoff(){
  await offline();
  await change();
  await click('#manual');
  await see('#confirm');
  await away(2450);
  assert(await run("!document.querySelector('#confirm').open && document.querySelector('#desk').inert"));
  await wait(node('#clock')+".textContent==='00:00'",75000,100);
  assert(await run(node('#desk')+'.inert && !'+node('#confirm')+'.open && '+node('#notice')+".textContent.includes('时间已到')"));
  result.freezes=(result.freezes||0)+1;
  await sleep(3800);
  await restart();
}
async function checkLock(){
  await see('#blocked');
  await wait(node('#reason')+".textContent.includes('锁定')");
  assert(await run(node('#desk')+'.hidden'));
  await capture('locked');
  await lockedSave();
  await request('locked');
}
async function end(crash=false){
  await wire.drain();
  assert(!win.isVisible() && !win.isFocused() && result.focus===0 && result.windows===1);
  assert.deepEqual(result.errors,[]);
  write('result',result);
  if (crash) return request('crash');
  console.log('D110_CLIENT_PASS');
  app.quit();
}
async function receipt(){
  for(let i=0;i<2;i++){
    if(i){
      const loaded=new Promise(resolve=>wc.once('did-finish-load',resolve));
      wc.reload();
      await loaded;
    }
    await see('#receipt');
    const received=await run(`(()=>{
      const el=document.querySelector('#receipt');
      return {count:el.querySelectorAll('td:first-child').length,
      scores:['7.5','30 / 40','${mode==='long'?'34':'35'} / 40'].every(s=>el.textContent.includes(s)),
      auto:el.textContent.split('到时收卷').length-1};
    })()`);
    assert.equal(received.count,80);
    assert(received.scores);
    assert.equal(received.auto,['deadline','cutoff'].includes(mode)?2:mode==='locked'?1:0);
    result.receipt=received;
    if(!i) {
      await capture('receipt');
      for (const key of ['reading','listening']) {
        await click('[data-check="'+key+'"]');
        assert(await run("document.activeElement.id==='check-"+key+"' && document.activeElement.getBoundingClientRect().top<80"));
      }
      await run('window.scrollTo(0,0)');
    }
  }
  await end();
}

async function main(){
  await ready;
  [win]=BrowserWindow.getAllWindows();
  wc=win.webContents;
  assert(!win.isVisible() && !win.isFocusable() && app.hasSingleInstanceLock() && app.commandLine.hasSwitch('mute-audio'));
  assert(!wc.session.isPersistent() && wc.session!==session.defaultSession);
  assert.equal(app.getPath('userData'),path.join(process.env.HOME,'profile'));
  await see('#username');
  assert.equal(wc.getURL(),origin+'/practice/desktop/');
  assert.equal(app.getAppMetrics().find(p=>p.pid===wc.getOSProcessId())?.sandboxed,true);
  await run(`{
    const [user,pass]=${JSON.stringify([input.username,input.password])};
    document.querySelector('#username').value=user;
    document.querySelector('#password').value=pass;
    document.querySelector('form.auth-entry__form button[type=submit]').click();
  }`);
  if(['words','reading','listening'].includes(mode)){
    await require('./practice.cjs')({win,wc,lab,input,run,click,wait,see,node,result,mark});
    return end();
  }
  const lifecycle=require('./lifecycle.cjs')({win,wc,systemFocus,run,wait,result,offline,restart,clock,audioSample,capture,mark,change});
  if(!phase){
    await see('#examSchedule a');
    await capture('desk');
    await click('#examSchedule a');
    await start(true);
    await wait(node('#audio')+'.currentTime>0.1');
    await fill(true);
    if(mode==='wake') await lifecycle.wake();
    if(mode==='crash'){
      await away(2350);
      await wait(node('#warning')+".textContent.includes('继续播放')");
      await offline();
      await change();
      await away(2550);
      result.beforeKill=await audioSample();
      assert(result.beforeKill.paused);
      return end(true);
    }
  } else {
    await wait("!!document.body.dataset.exam");
    assert.equal(await run('JSON.parse(document.body.dataset.exam).section'),phase===1?'listening':'reading');
    result.reauthenticated=true;
    if(phase===1){
      await verifyDraft();
      await wait(node('#audio')+'.currentTime>0.1 && !'+node('#audio')+'.paused');
      result.restarted=await audioSample();
      await request('resumed');
    } else {
      await checkLock();
      if(phase===2) return end(true);
      await request('unlock');
      await verifyDraft();
      await submit();
      return receipt();
    }
  }
  await see('#manual',52000);
  await wait(node('#playing')+".textContent.includes('检查答案')");
  await sleep(250);
  if(mode==='cutoff') await lifecycle.sleepPastDeadline();
  else if(mode==='deadline') await cutoff(); else await submit();
  await start(false);
  await fill(false);
  if(mode==='wake'){
    await lifecycle.lock();
    await checkLock();
    await request('unlock');
    await verifyDraft();
    await submit();
  } else if(mode==='cutoff'){
    await lifecycle.sleepPastDeadline();
  } else if(mode==='deadline'){
    await cutoff();
  } else if(mode==='crash'){
    await offline();
    await change();
    await away(2600);
    return end(true);
  } else if(mode==='locked'){
    for(let i=0;i<2;i++) await away(2400);
    await wait(node('#guard')+".textContent.includes('离开 2 次')");
    await offline();
    await away(2600);
    await wait(node('#notice')+".textContent.includes('中断')");
    await restart();
    await checkLock();
    await request('unlock');
    await verifyDraft();
    assert(await run("!document.querySelector('#notice').textContent.includes('等待解锁')"));
    result.unlocked=true;
    await away(2400);
    await see('#blocked');
    await lockedSave();
    await request('relocked');
    await offline();
    await wait(node('#notice')+".textContent.includes('中断')");
    await wait(node('#clock')+".textContent==='00:00'",75000,100);
    assert(await run(node('#retry')+'.hidden && '+node('#reason')+".textContent.includes('时间已到') && !"+node('#help')+".textContent.includes('解锁')"));
    result.freezes=1;
    await capture('expired');
    await sleep(3000);
    await restart();
  } else if(mode==='long'){
    await offline();
    await change();
    await sleep(62500);
    await restart();
    await wait(node('#save')+".textContent.startsWith('已保存')");
    assert.equal(await run(node('[data-answer="1"]')+'.value'),'changed');
    await request('changed');
    await submit();
  } else await submit();
  return receipt();
}
async function audioSample(){
  return await run(`(()=>{const a=document.querySelector('#audio');return {part:Number(a.currentSrc.split('/').pop()),offset:a.currentTime,rate:a.playbackRate,paused:a.paused}})()`);
}
main().catch(fail);
