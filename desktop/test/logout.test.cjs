'use strict';
// Run the compiled main-process handlers with a synthetic session. No Electron launch.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {entry} = require('../dist/main/policy');
const origin = 'http://127.0.0.1:52345';
const home = origin + entry, logout = home + 'logout';

function lab() {
  const hooks = {}, webRequest = {}, timers = new Map();
  for (const name of ['onBeforeRequest', 'onBeforeSendHeaders', 'onHeadersReceived', 'onBeforeRedirect','onErrorOccurred'])
    webRequest[name] = listener => { hooks[name] = listener; };
  const session = Object.assign(new EventEmitter(), {webRequest});
  for (const name of ['PermissionCheck','PermissionRequest','DevicePermission','DisplayMediaRequest'])
    session['set' + name + 'Handler'] = () => {};
  const exam = {active:false, device:()=>'synthetic', monitor(){}, observe(){},
    withinExam:(_session, _origin, url)=>!exam.active || url === home};
  const journal = {attachJournal(){}, bindJournal(){}, clearJournals(){journal.clear?.();}};
  class BrowserWindow extends EventEmitter {
    constructor() {
      super();
      this.webContents = Object.assign(new EventEmitter(), {
        session, setWindowOpenHandler(){}, isDestroyed:()=>false, navigationHistory:{clear(){}},
        async loadURL(url) { this.target = url; },
      });
    }
  }
  const modules = {electron:{BrowserWindow, app:{getPath:()=>''}, session:{fromPartition:()=>session}},
    './exam':exam, './exam-journal':journal, '../../package.json':{version:'0.1.0'}};
  function load(name) {
    const file = require.resolve('../dist/main/' + name);
    const exports = modules['./' + name] = {};
    runInNewContext(readFileSync(file,'utf8'), {__dirname:'', exports, URL, setImmediate,
      setTimeout(fn,ms){timers.set(fn,ms);return fn;}, clearTimeout(fn){timers.delete(fn);},
      require:key=>modules[key] || require(key.startsWith('./') ? '../dist/main/' + key.slice(2) : key)});
    return exports;
  }
  load('session').labSession(origin);
  const {createWindow} = load('window');
  const open = () => createWindow(origin, session, true).webContents;
  const wc = open();
  function run(name, details) {
    let result;
    hooks[name]({webContents:wc, resourceType:'mainFrame', method:'GET', id:1, ...details}, v=>{result=v;});
    return result;
  }
  const request = (url, options) => run('onBeforeRequest', {url,...options});
  const headers = (statusCode, location = entry, id = 1) =>
    run('onHeadersReceived', {url:logout, statusCode, responseHeaders:{Location:[location]}, id});
  const follow = (id = 1) => hooks.onBeforeRedirect?.({resourceType:'mainFrame', method:'GET', id,
    url:logout, statusCode:302, redirectURL:home});
  const click = (url = logout) => {
    let prevented = false;
    wc.emit('will-frame-navigate', {url, isMainFrame:true, preventDefault(){prevented=true;}});
    return !prevented;
  };
  const fail = id => hooks.onErrorOccurred?.({webContents:wc, resourceType:'mainFrame',url:logout,id});
  return {wc, request, headers, follow, click, open, exam, journal, timers, fail};
}

function checkOffline(url, target) {
  assert.match(url, /^data:text\/html;charset=utf-8,/);
  const page = decodeURIComponent(url.slice(url.indexOf(',') + 1));
  assert.deepEqual([...page.matchAll(/href="([^"]+)"/g)].map(m=>m[1]), [target]);
  assert.match(page, /default-src 'none'/);
  assert.doesNotMatch(page, /<(script|form|img|iframe)|url\(|#006e67|localStorage|sessionStorage/i);
  assert.match(page, /:focus-visible/);
  if (target === logout) assert.match(page, /重试退出账号/);
}

test('disconnect at sign-out retries only sign-out, including on a replacement window', () => {
  const x = lab();
  assert.equal(x.wc.target, home);
  assert.ok(x.click());
  assert.equal(x.open().target, logout, 'even a close before the network request retains intent');
  assert.ok(!x.request(logout).cancel);
  x.fail(1);
  x.wc.emit('did-fail-load', {}, -106, '', logout, true);
  checkOffline(x.wc.target, logout);
  assert.ok(!x.request(x.wc.target).cancel);
  assert.ok(x.request(x.wc.target + 'x').cancel);
  assert.ok(x.request(x.wc.target, {resourceType:'subFrame'}).cancel);
  assert.ok(x.request(home).cancel);
  assert.ok(x.request(origin + '/login', {method:'POST'}).cancel);
  assert.equal(x.open().target, logout);
  assert.ok(!x.request(logout, {id:2}).cancel);
  x.headers(302, entry, 2);
  x.follow(2);
  assert.ok(!x.request(home).cancel);
  assert.equal(x.open().target, home);
});

test('HTTP failures, wrong redirects, abandoned requests and cleanup failures cannot confirm exit', () => {
  for (const [status, path, broken] of [[200,entry],[503,entry],[301,entry],[302,'/login'],[302,entry+'?x'],[302,entry,true]]) {
    const x = lab();
    x.request(logout);
    if (broken) x.journal.clear = () => {throw Error();};
    assert.ok(x.headers(status,path).cancel);
    assert.equal(x.open().target, logout);
    checkOffline(x.wc.target, logout);
  }
  const x = lab();
  x.request(logout);
  x.request(logout,{id:2});
  x.headers(302);
  x.follow();
  assert.equal(x.open().target, logout);
  x.headers(302, home, 2);
  x.follow(2);
  assert.equal(x.open().target, home);
});

test('ordinary failure, rejected URL, secondary frame and active exam keep the usual entry', () => {
  const x = lab();
  assert.equal(x.click(logout+'?next=/'), false);
  assert.ok(x.request(logout, {resourceType:'xhr'}).cancel);
  assert.ok(x.request(logout, {method:'POST'}).cancel);
  x.wc.emit('did-fail-load', {}, -3, '', home, true);
  assert.equal(x.wc.target, home);
  x.wc.emit('did-fail-load', {}, -106, '', home, true);
  checkOffline(x.wc.target, home);
  x.exam.active = true;
  x.click();
  assert.ok(x.request(logout).cancel);
  assert.equal(x.open().target, home);
});

test('an aborted sign-out has an exit-only recovery link, including after a 302 with no follow-up', () => {
  const x = lab();
  x.request(logout);
  x.headers(302);
  x.fail(1);
  x.wc.emit('did-fail-load', {}, -3, '', logout, true);
  checkOffline(x.wc.target, logout);
  assert.equal(x.open().target, logout);
});

test('stalled exit expires, a late reply cannot release the retry or navigate the next student', () => {
  const x = lab();
  x.request(logout);
  const [[expire,ms]] = x.timers;
  assert.ok(ms > 0 && ms <= 8000);
  expire();
  checkOffline(x.wc.target,logout);
  assert.ok(x.headers(302).cancel);
  x.follow();
  assert.ok(x.request(home).cancel);
  x.request(logout,{id:2});
  x.fail(1);
  x.headers(302,entry,2);
  x.follow(2);
  assert.equal(x.timers.size,0);
  x.wc.target = home;
  expire();
  x.fail(1);
  x.wc.emit('did-fail-load',{},-106,'',logout,true);
  assert.equal(x.wc.target,home);
  assert.equal(x.open().target,home);
});

test('native mouse and Enter sign-out shield the old page even without any desk scripts', () => {
  for (const detail of [0,1]) {
    let click;
    const document = {body:{style:{},append(node){this.notice=node;}},
      createElement:()=>({setAttribute(){},style:{}})};
    const location = new URL(home);
    runInNewContext(readFileSync(require.resolve('../dist/main/preload'),'utf8'),{
      document, location, process:{isMainFrame:true}, require:()=>({}), exports:{},
      window:{addEventListener(name,fn){if(name==='click')click=fn;}},
    });
    const press = href => click({detail,button:0,target:{closest:()=>({href})}});
    press(home);
    assert.equal(document.body.style.visibility,undefined);
    press(logout);
    assert.equal(document.body.style.visibility,'hidden');
    assert.match(document.body.notice.textContent,/正在退出/);
  }
});
