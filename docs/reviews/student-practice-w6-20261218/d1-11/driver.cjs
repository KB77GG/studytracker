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
const {origin}=input;
const version = require(path.join(desktop,'package.json')).version;
let win, wc;
const mark = name => console.log('CHECK '+name);
const result = {focus:0,windows:0,manualRequests:0,errors:[],writes:{}};
const write=(name,value)=>fs.writeFileSync(path.join(lab,name),JSON.stringify(value));
function fail(err) {
  for(const m of err.stack?.matchAll(/(\w+)\.cjs:(\d+)/g)||[]) mark(m[1]+'-'+m[2]);
  mark('failed-'+err.name.replace(/[^a-zA-Z]/g,''));
  mark('errors-'+result.errors.join('-'));
  app.exit(1);
}
process.on('uncaughtException',fail);
process.on('unhandledRejection',fail);
app.on('browser-window-focus',()=>{result.focus++;app.exit(1);});
app.on('browser-window-created',(_event,w)=>{
  result.windows++;
  w.on('show',()=>app.exit(1));
  const requests=w.webContents.session.webRequest;
  requests.onSendHeaders(d=>{
    const {url,requestHeaders}=d;
    const client=Object.entries(requestHeaders).filter(([k])=>k.toLowerCase()==='x-studytracker-client');
    if(!url.startsWith(origin+'/') || url.includes('/qr-login/') || url.includes('/practice/app/') ||
       client.length!==1 || client[0][1]!=='desktop/'+version) result.errors.push('channel');
    const kind=url.match(/\/(answers|corrections|familiarity|settle)$/)?.[1];
    if(kind && d.method==='POST') result.writes[kind]=(result.writes[kind]||0)+1;
    if(url.endsWith('/submit')) result.manualRequests++;
  });
  requests.onCompleted(({statusCode})=>{if(statusCode>=400)result.errors.push('http'+statusCode);});
  requests.onErrorOccurred(()=>result.errors.push('network'));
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
async function end(){

  assert(!win.isVisible() && !win.isFocused() && result.focus===0 && result.windows===1);
  assert.deepEqual(result.errors,[]);
  write('result',result);

  console.log('D111_CLIENT_PASS');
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
  await require('./practice.cjs')({win,wc,lab,input,run,click,wait,see,node,result,mark});
  return end();
}
main().catch(fail);
