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
const full = mode==='full';
const {monitor,outage,handover,playbackProven,ranged}=require('./wire.cjs');
const native = mode==='native'||mode==='seconds';
const version = require(path.join(desktop,'package.json')).version;
let win, wc, wire, disconnected=false;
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
  for (const m of err.stack?.matchAll(/(?:driver|signals|native)\.cjs:(\d+)/g)||[]) mark('line-'+m[1]);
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
    if(statusCode===409 && row.method==='POST' && row.resource==='xhr' &&
       ((row.route==='reading-resume' && result.reloadingLock) || (row.route==='reading-save' && result.testingLock))) return;
    if(statusCode>=400) result.errors.push('http'+statusCode);
  });
  requests.onErrorOccurred(d=>{
    const row=wire.terminal(d,true);
    if(outage(row)) result.offlineFailures++;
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
async function start(listening) {
  await see('#intro',full?2050000:130000,500);
  assert(await run("document.querySelector('#limits').textContent.includes('3 次或 60 秒')"));
  if(listening) {
    await click('#sound');
    await click('#heard');
    await run(`(()=>{
      const audio=document.querySelector('#audio');
      const tracks=window.d18=[];
      window.d18Errors=[];
      audio.addEventListener('error',()=>window.d18Errors.push({part:tracks.at(-1)?.part||0,ms:t(),position:ms(),code:audio.error?.code||0}));
      const t=()=>Math.round(performance.now());
      const ms=()=>Math.round(audio.currentTime*1000);
      audio.addEventListener('playing',()=>{
        const part=Number(audio.currentSrc.split('/').pop());
        if (tracks.at(-1)?.part===part) return;
        tracks.push({part,first:ms(),last:ms(),started:t(),duration:audio.duration,updates:0,rateChanges:0,midpoint:0});
      });
      audio.addEventListener('timeupdate',()=>{
        const item=tracks.at(-1);
        if(!item || item.ended) return;
        item.updates++;
        if(ms()>=audio.duration*500 && !item.midpoint) item.midpoint=ms();
        if(audio.playbackRate!==1 || ms()+50<item.last) item.rateChanges++;
        item.last=ms();
      });
      audio.addEventListener('ended',()=>{
        const item=tracks.at(-1);
        item.ended=t();item.last=ms();
      },true);
    })()`);
  }
  await click('#pledge');
  await click('#prepare');
  await click('#start');
  await see('#desk');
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
  mark('all-answers-persisted');
}
async function observeTracks() {
  for(let i=1;i<=4;i++){
    await until(async()=>{
      const tracks=await run("window.d18");
      const track=tracks[i-1];
      result.tracks=tracks;
      result.mediaErrors=await run('window.d18Errors');
      if(result.mediaErrors.length) {snapshot();throw Error('media');}
      return track?.ended;
    },(seconds+40)*1000,full?2000:200);
    mark('ended-'+i);
  }
  await wait("!document.querySelector('#manual').hidden && document.querySelector('#playing').textContent.includes('检查答案')");
  result.tracks=await run("window.d18");
  result.checkClock=await run("document.querySelector('#clock').textContent");
  assert.deepEqual(result.tracks.map(t=>t.part),[1,2,3,4]);
  for(const t of result.tracks){
    assert(t.duration===seconds && t.first<1000 && t.last===seconds*1000 && t.updates>seconds && t.midpoint>=500*seconds && t.midpoint<seconds*800 && !t.rateChanges);
    assert(Math.abs((t.ended-t.started)/1000-seconds)<5);
  }
  if(full) {
    const remaining=await clock();
    assert(remaining>=105 && remaining<=122);
    result.reviewSeconds=remaining;
  }
  mark('four-tracks-check-period');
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
async function listening(signals) {
  await start(true);
  await wait("document.querySelector('#audio').currentTime>0.1");
  await fill(true);
  await signals.begin();
  const before=await run("document.querySelector('#audio').currentTime");
  await signals.leave(1,2450);
  await wait("document.querySelector('#warning').textContent.includes('继续播放')");
  const after=await run("(()=>{const a=document.querySelector('#audio');return (Number(a.currentSrc.split('/').pop())-1)*"+seconds+"+a.currentTime})()");
  result.warningProgress=+(after-before).toFixed(2);
  assert(result.warningProgress>2);
  await signals.quiet();
  await observeTracks();
}
async function reading(signals) {
  await start(false);
  await fill(false);
  if(full) await sleep(1780000);
  await signals.begin();
  await signals.leave(1,240,true);
  mark('transient');
  await signals.leave(2,mode==='seconds'?61000:2450);
  if(mode!=='seconds'){
    disconnected=true;
    await request('offline');
    const before=await clock();
    await signals.leave(3,3200,false,true);
    await wait("document.querySelector('#notice').textContent.includes('中断')");
    await request('restart');
    disconnected=false;
    await wait("document.querySelector('#guard').textContent.includes('离开 3 次')",75000);
    result.offlineClockDrop=before-await clock();
    assert(result.offlineClockDrop>0 && result.offlineFailures>0);
  }
  await see('#blocked');
  await signals.quiet();
  mark('first-lock');
  const locked=await clock();
  result.reloadingLock=true;
  await lockedSave();
  await sleep(2200);
  result.lockedClockDrop=locked-await clock();
  assert(result.lockedClockDrop>0);
  const loaded=new Promise(resolve=>wc.once('did-finish-load',resolve));
  wc.reload();
  await loaded;
  await see('#blocked');
  await wait("document.querySelector('#reason').textContent.includes('锁定')");
  await lockedSave();
  mark('reload-locked');
  await request('unlock');
  await see('#desk',90000);
  result.reloadingLock=false;
  assert(await run("[...document.querySelectorAll('[data-answer]')].filter((el,i)=>el.value===(i<35?'orchard':'wrong')).length===40"));
  await signals.begin();
  await signals.leave(mode==='seconds'?3:4,2500);
  await see('#blocked');
  await signals.quiet();
  await lockedSave();
  await request('relocked');
  mark('second-lock');
}
async function finish() {
  await see('#receipt',full?3800000:190000,500);
  async function receipt(){
    assert(await run(`(()=>{
      const el=document.querySelector('#receipt');
      return ['7.5','30 / 40','35 / 40'].every(s=>el.textContent.includes(s)) &&
        el.textContent.split('到时收卷').length===3 && el.querySelectorAll('td:first-child').length===80;
    })()`));
  }
  await receipt();
  const loaded=new Promise(resolve=>wc.once('did-finish-load',resolve));
  wc.reload();
  await loaded;
  await see('#receipt');
  await receipt();
  result.receipt=true;
  await wire.drain();
  snapshot();
  assert(playbackProven(result.tracks,seconds,result.mediaErrors));
  result.handovers=[];
  for(const row of result.network){
    if(!row.error || outage(row)) continue;
    if(handover(row,result.network,result.tracks,seconds,result.mediaErrors)) result.handovers.push(row.part);
    else result.errors.push(row.error);
  }
  for(const part of [1,2,3,4]) assert(result.network.some(r=>r.part===part && ranged(r) && !r.error));
  assert.deepEqual(result.ranges,[1,2,3,4]);
  assert(result.saves>=2 && result.lockedWritesDenied===3 && result.manualRequests===0);
  assert(result.acceptedEvents.listening>=10 && result.acceptedEvents.reading>=10);
  assert(result.windows===1 && !win.isFocused() && result.focus===0);
  if(!native) assert(!win.isVisible());
  if(mode==='bulk') assert(result.network.some(r=>outage(r) && r.error==='ERR_CONNECTION_RESET'));
  assert.deepEqual(result.errors,[]);
  write('result',result);
  console.log('D18_CLIENT_PASS');
  app.quit();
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
  await click('#examSchedule a');
  const ticker=setInterval(snapshot,10000);
  ticker.unref();
  const signals=require(native?'./native.cjs':'./signals.cjs')({win,run,wait,native,result,until});
  await listening(signals);
  await reading(signals);
  await finish();
  clearInterval(ticker);
}
main().catch(fail);
