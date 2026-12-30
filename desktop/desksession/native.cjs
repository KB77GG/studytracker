'use strict';
// Read the checked-out TypeScript, never dist/ or the Electron runtime.
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { stripTypeScriptTypes } = require('node:module');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const main = path.resolve(__dirname, '../src/main');
const origin = 'http://127.0.0.1:54400';
const home = origin + '/practice/desktop/';
const logout = home + 'logout', exam = home + 'exams/71';
const identity = origin + '/api/practice/identity';

function timers() {
  const jobs = new Map();
  function add(repeat) {
    return (fn, ms) => {
      const id = {};
      jobs.set(id, { fn, ms, repeat });
      return id;
    };
  }
  const clear = id => jobs.delete(id);
  const list = ms => [...jobs].filter(([, job]) => job.ms === ms);
  return {
    api: {setTimeout:add(false), setInterval:add(true), clearTimeout:clear, clearInterval:clear},
    count: ms => list(ms).length,
    fire(ms) {
      assert.equal(list(ms).length, 1, 'expected one timer of ' + ms + ' ms');
      const [[id, job]] = list(ms);
      if (!job.repeat) clear(id);
      return job.fn();
    }
  };
}

async function load(name, electron, extra = {}) {
  const context = vm.createContext({
    URL, __dirname:main, process:{isMainFrame:true, getuid:process.getuid},
    require(key) {
      assert.equal(key, '../../package.json');
      return {version:require('../package.json').version};
    }, ...extra
  });
  const modules = new Map();
  const dependencies = {
    electron, 'node:fs':fs, 'node:path':path, 'node:crypto':require('node:crypto'),
    'node:https':{request(){throw Error('No network in the harness');}}
  };
  function resolve(key) {
    if (modules.has(key)) return modules.get(key);
    let mod;
    if (Object.hasOwn(dependencies,key)) {
      const api = dependencies[key];
      mod = new vm.SyntheticModule(Object.keys(api), function () {
        for (const k of Object.keys(api)) this.setExport(k, api[k]);
      }, {context, identifier:key});
    } else {
      assert.match(key, /^\.\/[a-z-]+$/);
      const source = fs.readFileSync(path.join(main, key+'.ts'), 'utf8');
      mod = new vm.SourceTextModule(stripTypeScriptTypes(source,{mode:'transform'}), {context,identifier:key});
    }
    modules.set(key,mod);
    return mod;
  }
  const root = resolve('./'+name);
  await root.link(resolve);
  await root.evaluate();
  return {get:key=>modules.get('./'+key).namespace, context};
}

function prevented(target, event, details={}, ...args) {
  const ev = { ...details, preventDefault(){this.defaultPrevented = true;} };
  target.emit(event,ev,...args);
  return !!ev.defaultPrevented;
}

async function native() {
  const temp = fs.realpathSync(process.env.TMPDIR);
  assert.equal(path.dirname(temp), process.env.T44+'/work/tmp');
  assert.match(path.basename(temp), /^verify-desksession\.[A-Za-z0-9]+$/);
  const profile = fs.mkdtempSync(path.join(temp, 'profile-'));
  const clock = timers(), hooks = {}, webRequest = {};
  const app = Object.assign(new EventEmitter(), {
    getPath(key){assert.equal(key,'userData'); return profile;}
  });
  const powerMonitor = new EventEmitter();
  const session = Object.assign(new EventEmitter(), {webRequest});
  for (const key of ['PermissionCheck','PermissionRequest','DevicePermission','DisplayMediaRequest'])
    session['set'+key+'Handler'] = handler => {hooks[key] = handler;};
  for (const key of ['BeforeRequest','BeforeSendHeaders','HeadersReceived','BeforeRedirect','ErrorOccurred'])
    webRequest['on'+key] = handler => {hooks[key] = handler;};
  const renderer = new EventEmitter();
  class BrowserWindow extends EventEmitter {
    constructor(options) {
      super();
      this.options = options;
      this.visible = this.focused = true;
      this.webContents = Object.assign(new EventEmitter(), {
        session:options.webPreferences.session, ipc:new EventEmitter(), mainFrame:{url:''},
        loads:[], messages:[], navigationHistory:{count:0, clear(){this.count++;}},
        getURL(){return this.mainFrame.url;}, isDestroyed(){return !!this.dead;},
        setWindowOpenHandler(handler){this.open=handler;}, isLoadingMainFrame:()=>false,
        async loadURL(url){this.loads.push(url);},
        send(key,...args){this.messages.push([key,...args]); renderer.emit(key,{},...args);}
      });
    }
    isVisible(){return this.visible;}
    isFocused(){return this.focused;}
    isFocusable(){return true;}
    isMinimized(){return false;}
    isDestroyed(){return this.webContents.isDestroyed();}
  }
  const electron = {app, powerMonitor, BrowserWindow, session:{
    fromPartition(name, options) {
      assert.equal(name, 'sage-path-lab');
      assert.equal(options.cache,false);
      return session;
    }
  }};
  const {get} = await load('window', electron, clock.api);
  assert.equal(get('session').labSession(origin), session);
  let seq=0;
  function open() {
    const win = get('window').createWindow(origin,session,true);
    const wc = win.webContents;
    const frame = (url, main=true) => !prevented(wc,'will-frame-navigate',{url,isMainFrame:main});
    function commit(url) {
      wc.mainFrame.url=url;
      wc.emit('did-navigate',{},url);
      wc.emit('did-finish-load');
    }
    function close() {
      if (prevented(win,'close')) return false;
      wc.dead=true;
      wc.emit('destroyed');
      win.emit('closed');
      return true;
    }
    function hook(key, details) {
      let answer;
      hooks[key]({webContents:wc,...details}, result => {answer = result;});
      assert(answer);
      return answer;
    }
    function begin(url, resourceType='mainFrame', method='GET') {
      const details = {url,resourceType,method,id:++seq};
      const {cancel} = hook('BeforeRequest',details);
      return {
        allowed:!cancel,
        headers: requestHeaders=>hook('BeforeSendHeaders',{...details,requestHeaders}),
        receive: (statusCode,responseHeaders={})=>hook('HeadersReceived',{...details,statusCode,responseHeaders}),
        redirect: (redirectURL,statusCode=302)=>hooks.BeforeRedirect({...details,redirectURL,statusCode}),
        fail: ()=>hooks.ErrorOccurred({...details,webContents:wc,error:'net::ERR_INTERNET_DISCONNECTED'})
      };
    }
    function sync(key,...args) {
      const event = {senderFrame:wc.mainFrame};
      wc.ipc.emit(key,event,...args);
      return event.returnValue;
    }
    const preload = globals => load('preload', {ipcRenderer:Object.assign(renderer,{sendSync:sync})},
      {location:new URL(wc.getURL()),Event,CustomEvent,...globals});
    return {win,wc,begin,frame,commit,close,sync,preload,target:()=>wc.loads.at(-1)};
  }
  return {get,app,powerMonitor,session,profile,hooks,clock,open,
    exiting:()=>get('session').signingOut(session)};
}

module.exports = {load, timers, native, prevented, origin, home, logout, exam, identity};
