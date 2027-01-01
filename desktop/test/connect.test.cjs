'use strict';
// The actual compiled supervisor, session and window handlers, with no Electron,
// filesystem tickets, sockets, credentials or certificate material.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const policy = require('../dist/main/policy');
const {version} = require('../package.json');
const origin = 'https://127.0.0.1:45555';
const home = origin + policy.entry, logout = home + 'logout';
const protocol = 'X-StudyTracker-Desktop';
const ca = '-----BEGIN CERTIFICATE-----\nY2E=\n-----END CERTIFICATE-----\n';
const approved = {parent:42, origin, labCaPem:ca};
const state = {protocol:1, channel:'desktop', version, status:'ready'};
const tick = () => new Promise(resolve => setImmediate(resolve));

function lab({ticket=approved, mode=0o600, packaged=false, target, platform='darwin', vault} = {}) {
  const hooks = {}, timers = new Map(), requests = [], windows = [];
  const webRequest = {};
  for (const key of ['onBeforeRequest','onBeforeSendHeaders','onHeadersReceived','onBeforeRedirect','onErrorOccurred'])
    webRequest[key] = fn => { hooks[key] = fn; };
  const session = Object.assign(new EventEmitter(), {webRequest, setCertificateVerifyProc(fn){this.verify=fn;}});
  for (const name of ['PermissionCheck','PermissionRequest','DevicePermission','DisplayMediaRequest'])
    session['set' + name + 'Handler'] = () => {};
  session.clearStorageData=async ({storages})=>{session.cleared=[...storages];};
  session.cookies={
    async get({url,name}) {
      assert.equal(url,policy.serviceOrigin+policy.entry);
      assert.equal(name,'session');
      return vault.rows;
    },
    async set(cookie){session.restored={...cookie};}
  };
  session.flushes=0;
  session.flushStorageData=()=>{session.flushes++;};
  const profile = '/private/tmp/spd17.synthetic/home';
  const app = Object.assign(new EventEmitter(), {
    name:'Sage Path Trial', isInApplicationsFolder:()=>false,
    isPackaged:packaged, commandLine:{getSwitchValue:()=>profile+'/profile', hasSwitch:()=>true, appendSwitch(){}},
    setName(){}, setPath(){}, setAppLogsPath(){}, getPath:()=>'', requestSingleInstanceLock:()=>true,
    quit(){app.emit('before-quit');app.emit('will-quit');app.quits=(app.quits||0)+1;},
    setActivationPolicy(){}, enableSandbox(){}, async whenReady(){}, exit(code){app.code=code;},
  });
  class BrowserWindow extends EventEmitter {
    showInactive(){}
    setTitle(text){this.webContents.title=text;}
    constructor(options) {
      super();
      this.webContents = Object.assign(new EventEmitter(), {
        session, options, window:this, loads:[], getURL(){return this.loads.at(-1);}, setWindowOpenHandler(){},
        isDestroyed(){return !!this.destroyed;}, navigationHistory:{clear(){}},
        async loadURL(url){this.loads.push(url);},
      });
      windows.push(this.webContents);
    }
  }
  class X509Certificate {
    constructor(data) {
      if (![ca.trim(), 'leaf', 'other', 'expired', 'early', 'wrong-ip'].includes(data.trim())) throw Error();
      this.ca = data.trim() === ca.trim();
      this.raw = Buffer.from(data.trim());
      this.validFromDate = new Date(Date.now() + (data === 'early' ? 60000 : -60000));
      this.validToDate = new Date(Date.now() + (data === 'expired' ? -60000 : 60000));
      this.checkIP = ip => data === 'wrong-ip' ? undefined : ip;
      this.toString = () => data;
    }
  }
  const https = {request(url, options, reply) {
    const req = Object.assign(new EventEmitter(), {url, options, end(){}, destroy(){this.destroyed=true;},
      reply({body=JSON.stringify(state), code=200, header=['1'], type=['application/json'], leaf='leaf',
             authorized=true, extra={}}={}) {
        const res = Object.assign(new EventEmitter(), {statusCode:code, complete:true,
          headersDistinct:{'content-type':type, [protocol.toLowerCase()]:header, ...extra},
          socket:{authorized, getPeerX509Certificate:()=>new X509Certificate(leaf)}});
        reply(res);
        res.emit('data', Buffer.from(body));
        res.emit('end');
      }});
    requests.push(req);
    return req;
  }};
  const modules = {
    './target.json':target, 'node:path':require('node:path').posix,
    electron:{BrowserWindow, app, safeStorage:vault, Menu:{setApplicationMenu(menu){app.menu=menu;},buildFromTemplate:items=>items},
      session:{fromPartition(name){session.partition=name;return session;}}},
    'node:crypto':{X509Certificate}, 'node:https':https, '../../package.json':{version},
    'node:fs':{
      existsSync:p=>p==='desktop-login.v1' ? !!vault?.file : !!vault?.spent,
      renameSync(from,to) {
        assert.equal(from,'desktop-login.v1');
        assert.equal(to,from+'.spent');
        if (vault.noMove) throw Error();
        vault.spent=vault.file;
        delete vault.file;
      },
      unlinkSync(p) {
        if (vault.noDelete) throw Error();
        if (p==='desktop-login.v1') delete vault.file;
        else {
          assert.equal(p,'desktop-login.v1.spent');
          delete vault.spent;
        }
      },
      writeFileSync(p,content,options) {
        assert.equal(p,'desktop-login.v1');
        assert.deepEqual({...options},{flag:'wx',mode:0o600});
        assert(!vault.file);
        vault.file=content;
      },
      realpathSync:p=>p, readFileSync:()=>JSON.stringify(ticket), lstatSync:p=>({
      uid:100, mode:p.endsWith('approved-origin') ? mode : 0o700, size:300, nlink:1,
      isDirectory:()=>!p.endsWith('approved-origin'), isFile:()=>p.endsWith('approved-origin'),
    })},
    './exam':{device:()=>'synthetic', monitor(){}, observe(){},
      withinExam:(_session,base,url)=>!session.examination || url===base+policy.entry || url===session.examination},
    './exam-journal':{attachJournal(){}, bindJournal(){}, clearJournals(){},
      readProfileFile:p=>{assert.equal(p,'desktop-login.v1.spent'); return vault.spent;} },
  };
  function load(key) {
    if (modules[key]) return modules[key];
    if (!key.startsWith('./')) return require(key);
    const exports = modules[key] = {};
    runInNewContext(readFileSync(require.resolve('../dist/main/'+key.slice(2)),'utf8'), {
      exports, __dirname:'', URL, Buffer, setImmediate, require:load, console:{error(){}},
      process:{ppid:42, platform, env:{HOME:profile}, getuid:platform==='win32'?undefined:()=>100},
      setTimeout(fn,ms){timers.set(fn,ms);return fn;}, clearTimeout(fn){timers.delete(fn);},
    });
    return exports;
  }
  const start = () => load('./index').ready;
  const create = () => load('./session').labSession(origin, ca);
  const open = () => load('./window').createWindow(origin, session, true).webContents;
  function run(name, details) {
    let answer;
    hooks[name]({webContents:windows.at(-1), method:'GET', url:home, id:1, resourceType:'mainFrame',
      statusCode:200, responseHeaders:{[protocol]:['1']}, ...details}, result=>{answer=result;});
    return answer;
  }
  function verify(data='leaf', hostname='127.0.0.1') {
    let result;
    session.verify({hostname, certificate:{data}}, value=>{result=value;});
    return result;
  }
  function click(url=home) {
    let blocked=false;
    windows.at(-1).emit('will-frame-navigate', {isMainFrame:true, url, preventDefault(){blocked=true;}});
    return blocked;
  }
  return {create, open, run, app, session, windows, requests, timers, verify, click, start};
}

function local(wc, reason, target=home) {
  const url = wc.getURL();
  assert.match(url, /^data:text\/html;charset=utf-8,/);
  const body = decodeURIComponent(url.slice(url.indexOf(',')+1));
  assert(body.includes('data-reason="'+reason+'"'));
  assert.match(body,/id="retry"/);
  assert.deepEqual([...body.matchAll(/href="([^"]+)"/g)].map(m=>m[1]), [target]);
  assert.doesNotMatch(body, /<script|<form|<img|storage|ERR_|PEM|synthetic|url\(/i);
  if (target===logout) assert.match(body,/重试退出账号/);
}

test('only a private unpackaged supervisor approval opts into a separate HTTPS loopback origin', async () => {
  assert.throws(()=>policy.validateOrigin(origin));
  assert.equal(policy.validateSecureOrigin(origin),origin);
  for (const raw of [origin+'/',origin+'?',origin+'#',origin+'\n',origin.replace('https','http'),
    origin.replace('127.0.0.1','localhost'),origin.replace('127.0.0.1','127.1'),origin.replace('127.0.0.1','[::1]'),
    ...['1023','01024','65536'].map(p=>origin.replace('45555',p))]) assert.throws(()=>policy.validateSecureOrigin(raw));
  for (const bad of [{parent:0},{origin:origin+'/'},{origin:origin.replace('https','http')},
    {labCaPem:undefined},{labCaPem:''},{labCaPem:'bad'},{labCaPem:ca+ca}]) {
    const x=lab({ticket:{...approved,...bad}});
    await x.start();
    assert.equal(x.app.code,2);
    assert.equal(x.requests.length,0);
  }
  for (const bad of [{mode:0o400},{mode:0o640},{packaged:true}]) {
    const x=lab(bad);
    await x.start();
    assert.equal(x.app.code,2);
    assert.equal(x.requests.length,0);
  }
  const x=lab();
  await x.start();
  assert.equal(x.windows.length,1);
  assert.equal(x.requests.length,1);
});

test('packaged startup rejects missing or mismatched destinations without a lab fallback', async () => {
  const trial = {kind:'trial',origin,ca};
  for (const target of [
    {...trial,origin:origin.replace('https','http')}, {...trial,origin:policy.serviceOrigin},
    {...trial,origin:origin+'/'}, {...trial,ca:''}, {...trial,ca:'invalid'}, {...trial,override:origin},
    {kind:'release',origin}, {kind:'release',origin:policy.serviceOrigin,ca},
    {kind:'release',origin:policy.serviceOrigin+'.example.org'}, {kind:'other',origin},
  ]) {
    const x=lab({packaged:true,target});
    await x.start();
    assert.equal(x.app.code,2);
    assert.equal(x.requests.length,0);
    assert.equal(x.windows.length,0);
    assert.throws(()=>x.create());
  }
});

test('installed trial preserves draft storage across quit, clears cookies and pins loopback TLS', async () => {
  const x=lab({packaged:true,target:{kind:'trial',origin,ca}});
  await x.start();
  assert.equal(x.session.partition,'persist:sage-path-trial');
  assert.deepEqual(x.session.cleared,['cookies']);
  assert.equal(x.windows[0].options.focusable,true);
  assert.equal(x.windows[0].options.webPreferences.sandbox,true);
  assert.equal(x.requests[0].options.ca,ca);
  assert.equal(x.verify(),-2);
  x.requests[0].reply();
  await tick();
  assert.deepEqual(x.windows[0].loads,[home]);
  assert.equal(x.verify(),0);
  assert(x.run('onBeforeRequest',{url:policy.serviceOrigin+policy.entry}).cancel);
  x.app.emit('will-quit');
  assert.equal(x.session.flushes,1);
});

test('Windows opens a Chinese offline page, retries and exits only after window close', async ()=>{
  const x=lab({packaged:true,platform:'win32',target:{kind:'trial',origin,ca}});
  await x.start();
  const wc=x.windows[0];
  x.requests[0].emit('error',new Error());
  await tick();
  local(wc,'connection');
  assert.match(decodeURIComponent(wc.getURL()),/暂时无法连接学习桌/);
  assert(x.click());
  x.requests[1].reply(); await tick();
  assert.equal(wc.getURL(),home);
  assert.equal(x.app.quits,undefined);
  wc.window.emit('closed');
  assert.equal(x.session.flushes,1);
  x.app.emit('window-all-closed');
  assert.equal(x.app.quits,1);
  assert.equal(x.session.flushes,2);
  const labOnWindows=lab({platform:'win32'});
  await labOnWindows.start();
  assert.equal(labOnWindows.app.code,2);
  const mac=lab({packaged:true,target:{kind:'trial',origin,ca}});
  await mac.start();
  mac.windows[0].window.emit('closed');
  mac.app.emit('window-all-closed');
  assert.equal(mac.app.quits,undefined);
});

test('a verified expired Windows exam can quit the app without releasing the window or editing', async ()=>{
  const x=lab({packaged:true,platform:'win32',target:{kind:'trial',origin,ca}});
  await x.start(); x.requests[0].reply(); await tick();
  const wc=x.windows[0], exam=home+'exams/1';
  const reply={
    url:exam+'/reading/expire',statusCode:401,resourceType:'xhr',method:'POST',
    responseHeaders:{[protocol]:['1'],'X-Desktop-Exam':['login_required']},
  };
  wc.emit('did-navigate',{},exam);
  const expire=extra=>x.run('onHeadersReceived',{...reply,...extra});
  expire({});
  assert.equal(x.app.menu,null);
  x.session.examination=exam;
  expire({url:home+'exams/2/reading/expire'});
  expire({statusCode:503});
  expire({responseHeaders:{[protocol]:['1']}});
  assert(expire({responseHeaders:{'X-Desktop-Exam':['login_required']}}).cancel);
  assert.equal(x.app.menu,null);
  expire({});
  wc.emit('did-navigate',{},exam);
  assert.equal(x.app.menu.length,1);
  assert.equal(x.app.menu[0].submenu.length,1);
  assert.equal(x.app.menu[0].submenu[0].role,'quit');
  assert.equal(x.app.quits,undefined);
  assert(x.run('onBeforeRequest',{url:origin+'/login',method:'POST'}).cancel);
  assert(x.run('onBeforeRequest',{url:home+'password'}).cancel);
});

test('installed Mac and Windows menus allow native login editing but never add exam commands', async ()=>{
  for (const platform of ['darwin','win32']) {
    const x=lab({packaged:true,platform,target:{kind:'trial',origin,ca}});
    await x.start(); x.requests[0].reply(); await tick();
    const wc=x.windows[0];
    const edit=()=>x.app.menu?.find(item=>item.label==='编辑');
    const go=url=>wc.emit('did-navigate',{},url);
    for (const page of [home,origin+'/login',home+'password',home+'words/review']) {
      go(page);
      const roles=Array.from(edit().submenu,item=>item.role).filter(Boolean);
      assert.deepEqual(roles,['undo','redo','cut','copy','paste','selectAll']);
    }
    const exam=home+'exams/1';
    for (const page of [exam,'data:text/html,offline','https://example.invalid/']) {
      go(page); assert(!edit());
    }
    x.session.examination=exam; go(home); assert(!edit());
    x.session.examination=null; go(home); assert(edit());
    wc.window.emit('closed'); assert(!edit());
  }
});

test('a renderer restart keeps the same paper, partition and trial trust without a reload loop', async ()=>{
  for (const target of [{kind:'trial',origin,ca},{kind:'release',origin:policy.serviceOrigin}]) {
    const x=lab({packaged:true,target});
    await x.start(); x.requests[0]?.reply(); await tick();
    const wc=x.windows[0], desk=target.origin+policy.entry, paper=desk+'reading/1/ielts11_test1_reading/2';
    const gone=reason=>wc.emit('render-process-gone',{}, {reason});
    const commit=url=>wc.emit('did-navigate',{},url);
    commit(paper);
    gone('clean-exit');
    assert.deepEqual(wc.loads,[desk]);
    gone('crashed');
    assert.deepEqual(wc.loads,[desk,paper]);
    assert.strictEqual(wc.session,x.session);
    assert.deepEqual(x.session.cleared,['cookies']);
    assert(!x.run('onBeforeRequest',{url:paper}).cancel);
    if (target.ca) assert.equal(x.verify(),0);
    commit(paper);
    gone('oom');
    local(wc,'recovery',desk);
    assert(!x.run('onBeforeRequest',{url:wc.getURL()}).cancel);
    assert(x.run('onBeforeRequest',{url:wc.getURL()+'x'}).cancel);
    commit(wc.getURL());
    gone('killed');
    assert.equal(wc.loads.length,3);
    if (target.ca) {
      assert.equal(x.verify(),-2);
      assert(x.click(desk)); x.requests[1].reply(); await tick();
      assert.equal(x.verify(),0);
    } else await wc.loadURL(desk);
    commit(desk); commit(paper);
    gone('crashed'); assert.equal(wc.getURL(),paper);
  }
});

test('renderer recovery never replays login, untrusted locations or a blocked exam detour', async ()=>{
  for (const page of [origin+'/login',home+'password',home+'logout','https://example.invalid/',home+'words/review']) {
    const x=lab({packaged:true,target:{kind:'trial',origin,ca}});
    await x.start(); x.requests[0].reply(); await tick();
    const wc=x.windows[0];
    wc.emit('did-navigate',{},page);
    if (page.endsWith('review')) x.session.examination=home+'exams/1';
    wc.emit('render-process-gone',{}, {reason:'crashed'});
    assert.deepEqual(wc.loads,[home,home]);
    wc.destroyed=true;
    wc.emit('render-process-gone',{}, {reason:'crashed'});
    assert.equal(wc.loads.length,2);
  }
});

test('renderer recovery respects a disabled service and an unconfirmed logout', async ()=>{
  const x=lab({packaged:true,target:{kind:'trial',origin,ca}});
  await x.start();
  x.requests[0].reply({body:JSON.stringify({...state,status:'disabled'})}); await tick();
  const wc=x.windows[0];
  wc.emit('did-navigate',{},wc.getURL());
  wc.emit('render-process-gone',{}, {reason:'crashed'});
  local(wc,'disabled');
  assert.equal(x.requests.length,1);
  assert(x.click()); x.requests[1].reply(); await tick();
  wc.emit('did-navigate',{},home);
  assert(!x.click(logout));
  wc.emit('render-process-gone',{}, {reason:'crashed'});
  assert.equal(wc.getURL(),logout);
  wc.emit('render-process-gone',{}, {reason:'crashed'});
  local(wc,'recovery',logout);
  assert(x.run('onBeforeRequest').cancel);
});

test('installed names and connection instructions match the chosen service', async ()=>{
  for (const target of [{kind:'trial',origin,ca},{kind:'release',origin:policy.serviceOrigin}]) {
    const x=lab({packaged:true,target});
    await x.start(); x.requests[0]?.emit('error',Error()); await tick();
    const wc=x.windows[0];
    if (!target.ca) wc.emit('did-fail-load',{},-106,'',target.origin+policy.entry,true);
    local(wc,'connection',target.origin+policy.entry);
    const page=decodeURIComponent(wc.getURL());
    assert.doesNotMatch(wc.options.title+page,/隔离测试|本机测试服务|Lab/);
    if (target.ca) assert.match(page,/试用版.*这台电脑/);
    else { assert.match(page,/检查网络/); assert.doesNotMatch(page,/试用|本机/); }
    wc.emit('did-navigate',{},wc.getURL());
    wc.emit('render-process-gone',{}, {reason:'crashed'});
    assert.equal(decodeURIComponent(wc.getURL()),page);
  }
});

test('the Mac window confirms only an installed copy and clears the temporary title', async () => {
  for (const installed of [true,false]) {
    const x=lab({packaged:true,target:{kind:'trial',origin,ca}});
    x.app.isInApplicationsFolder=()=>installed;
    await x.start();
    const wc=x.windows[0];
    wc.window.emit('ready-to-show');
    const timer=[...x.timers].find(([,ms])=>ms===8000)?.[0];
    if (installed) {
      assert.match(wc.title,/已安装到「应用程序」/);
      timer();
      assert.equal(wc.title,policy.title);
      wc.window.emit('closed');
      assert(!x.timers.has(timer));
    } else {
      assert.equal(wc.title,undefined);
      assert.equal(timer,undefined);
    }
  }
});

test('installed release uses system TLS and one fixed HTTPS origin, separate from trial and lab', async () => {
  const target={kind:'release',origin:policy.serviceOrigin};
  const url=target.origin+policy.entry;
  const x=lab({packaged:true,target});
  await x.start();
  assert.equal(x.session.partition,'persist:sage-path');
  assert.deepEqual(x.session.cleared,['cookies']);
  assert.equal(x.requests.length,0);
  assert.equal(x.session.verify,undefined);
  assert.deepEqual(x.windows[0].loads,[url]);
  assert(!x.run('onBeforeRequest',{url}).cancel);
  for (const bad of [home,url.replace('https','http'),url.replace('desk.',''),target.origin+'/practice/app/'])
    assert(x.run('onBeforeRequest',{url:bad}).cancel);
  assert(!x.run('onHeadersReceived',{url}).cancel);
  assert(x.run('onHeadersReceived',{url,responseHeaders:{}}).cancel);
  const original=lab();
  await original.start();
  assert.equal(original.session.partition,policy.partition);
  assert(!original.session.partition.startsWith('persist:'));
  assert.equal(original.session.cleared,undefined);
});

test('same allowlist, never HTTP downgrade, other ports or renderer preflight',()=>{
  for (const path of [policy.entry,'/login',policy.entry+'exams/9',policy.entry+'words/review'])
    assert(policy.pageAllowed(origin+path,origin));
  for (const url of [home.replace('https','http'),home.replace('45555','45556'),home+'compat',home+'?x',
    origin+'/practice/app/',origin+'/api/practice/library/reading']) {
    for (const type of ['xhr','mainFrame','script']) assert(!policy.allowRequest(origin,url,'GET',type));
  }
});

test('preflight is a single bounded credential-free request before Chromium is trusted', async ()=>{
  for (const status of ['ready','desktop_paused','client_upgrade_required']) {
    const x=lab(); x.create(); const wc=x.open();
    assert.equal(x.requests.length,1);
    const req=x.requests[0];
    assert.equal(String(req.url),home+'compat');
    assert.equal(req.options.ca,ca);
    assert.equal(req.options.agent,false);
    assert.equal(req.options.rejectUnauthorized,true);
    assert.deepEqual({...req.options.headers},{'X-StudyTracker-Client':'desktop/'+version,Accept:'application/json'});
    assert.equal(wc.loads.length,0);
    assert.equal(x.verify(),-2);
    assert(x.run('onBeforeRequest').cancel);
    req.reply({body:JSON.stringify({...state,status})}); await tick();
    assert.deepEqual(wc.loads,[home]);
    assert.equal(x.verify(),0);
    for (const bad of ['other','bad','expired']) assert.equal(x.verify(bad),-2);
    assert.equal(x.verify('leaf','localhost'),-2);
    assert(!x.run('onBeforeRequest').cancel);
    assert(x.run('onBeforeRequest',{url:home.replace('https','http')}).cancel);
    assert(!x.run('onHeadersReceived',{statusCode:status==='ready'?200:status==='desktop_paused'?503:426}).cancel);
    assert.equal(x.timers.size,0);
  }
});

test('preflight fails closed on TLS, legacy service, redirects, wrong media type, protocol or version', async ()=>{
  for (const bad of [{authorized:false},{leaf:'expired'},{leaf:'early'},{leaf:'wrong-ip'},{leaf:ca},
    {code:302},{code:404},{type:['text/html']},{header:[]},{header:['1','1']},{header:['2']},
    {extra:{'set-cookie':['synthetic']}},{body:'{}'},{body:'<'},{body:' '.repeat(4096)+JSON.stringify(state)},
    ...[{protocol:'1'},{channel:'web'},{version:'0.1.0'},{status:'unknown'},{extra:true}]
      .map(values=>({body:JSON.stringify({...state,...values})}))]) {
    const x=lab(); x.create(); const wc=x.open();
    x.requests[0].reply(bad); await tick();
    local(wc,bad.leaf || bad.authorized===false ? 'connection':'incompatible');
    assert.equal(x.requests.length,1);
    assert.equal(x.verify(),-2);
    assert(x.run('onBeforeRequest').cancel);
  }
});

test('disabled and timeout pages need manual retry, no stale result or business navigation', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  const [[expire,ms]]=x.timers;
  assert(ms>0 && ms<=5000);
  expire(); await tick();
  assert(x.requests[0].destroyed);
  local(wc,'connection');
  assert(x.click('/login'));
  assert.equal(x.requests.length,1);
  assert(x.click());
  assert.equal(x.requests.length,2);
  x.requests[1].reply({body:JSON.stringify({...state,status:'disabled'})}); await tick();
  local(wc,'disabled');
  assert.equal(x.verify(),-2);
  assert(x.click());
  x.requests[2].reply(); await tick();
  assert.equal(wc.getURL(),home);
  assert.equal(x.verify(),0);
});

test('a failed subrequest never navigates the paper or disarms the trusted session', async ()=>{
  const x=lab({packaged:true,target:{kind:'trial',origin,ca}});
  await x.start(); x.requests[0].reply(); await tick();
  const wc=x.windows[0], paper=home+'reading/1/ielts11_test1_reading/2';
  await wc.loadURL(paper);
  for (const [url,resourceType,method] of [
    [paper+'/submit','xhr','POST'],
    [paper+'/submission?round_id='+'a'.repeat(32),'xhr','GET'],
    [origin+'/api/practice/identity','xhr','GET'],
    [home+'listening/2/ielts11_test1/2/audio/'+'a'.repeat(64),'media','GET'],
    [home+'exams/8/reading/save','xhr','POST'],
    [origin+'/static/css/desktop_login.css','stylesheet','GET'],
  ]) {
    const details={url,resourceType,method};
    assert(!x.run('onBeforeRequest',details).cancel);
    for (const failure of ['CONNECTION_RESET','INTERNET_DISCONNECTED','TIMED_OUT','CERT_INVALID','FAILED']) {
      x.run('onErrorOccurred',{...details,error:'net::ERR_'+failure});
      wc.emit('did-fail-load',{},-106,'synthetic',url,false);
      assert.deepEqual(wc.loads,[home,paper]);
      assert.equal(x.verify(),0);
      assert(!x.run('onBeforeRequest',details).cancel);
    }
  }
  assert.equal(x.verify('other'),-2);
  x.run('onErrorOccurred',{url:home,error:'net::ERR_CONNECTION_REFUSED'});
  local(wc,'connection');
  assert.equal(x.verify(),-2);
});

test('untrusted subresources are still rejected, even when no window was supplied', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  const details={resourceType:'xhr',url:origin+'/api/practice/identity',webContents:null};
  assert(x.run('onBeforeRequest',details).cancel);
  x.requests[0].reply(); await tick();
  assert(x.run('onHeadersReceived',{...details,responseHeaders:{}}).cancel);
  x.run('onErrorOccurred',{...details,error:'net::ERR_FAILED'});
  assert.deepEqual(wc.loads,[home]);
  assert.equal(x.verify(),0);
});

test('even a marked 5xx on a receipt or resend stays retryable in both packaged modes', async ()=>{
  for (const target of [{kind:'trial',origin,ca},{kind:'release',origin:policy.serviceOrigin}]) {
    const x=lab({packaged:true,target});
    await x.start(); x.requests[0]?.reply(); await tick();
    for (const path of ['reading/1/ielts11_test1_reading/2','listening/2/ielts11_test1/2']) {
      const wc=x.windows[0], paper=target.origin+policy.entry+path;
      await wc.loadURL(paper);
      for (const [suffix,method] of [['/submit','POST'],['/submission?round_id='+'a'.repeat(32),'GET']]) {
        const request={resourceType:'xhr',url:paper+suffix,method};
        assert(!x.run('onBeforeRequest',request).cancel);
        for (const statusCode of [500,502,503,504]) {
          assert(x.run('onHeadersReceived',{...request,statusCode}).cancel);
          x.run('onErrorOccurred',{...request,error:'net::ERR_FAILED'});
          assert.equal(wc.getURL(),paper);
        }
        for (const statusCode of [200,401,403,409])
          assert(!x.run('onHeadersReceived',{...request,statusCode}).cancel);
      }
    }
  }
});

test('unmarked runtime response is blocked before display, redirect, exam or submission handling', async ()=>{
  for (const response of [{},{statusCode:404},{statusCode:302,responseHeaders:{Location:[policy.entry]}},
    {responseHeaders:{[protocol]:['1','1']}},{responseHeaders:{[protocol]:['0']}},
    {url:origin+'/api/practice/identity',resourceType:'xhr'},
    {url:home+'reading/1/ielts10_test1_reading/2/submit',resourceType:'xhr',method:'POST'}]) {
    const x=lab(); x.create(); const wc=x.open();
    x.requests[0].reply(); await tick();
    assert(!x.run('onHeadersReceived',{url:origin+'/static/css/desktop_theme.css',
      resourceType:'stylesheet',responseHeaders:{}}).cancel);
    assert(x.run('onHeadersReceived',{responseHeaders:{},...response}).cancel);
    await tick();
    if (response.resourceType==='xhr') {
      assert.deepEqual(wc.loads,[home]);
      assert.equal(x.verify(),0);
      continue;
    }
    local(wc,'incompatible');
    assert(x.run('onBeforeRequest').cancel);
    assert.equal(x.requests.length,1);
    assert(x.click());
    x.requests[1].reply(); await tick();
    assert.equal(wc.getURL(),home);
    assert.equal(x.requests.length,2);
    assert(wc.loads.every(url=>url===home || url.startsWith('data:')));
  }
});

test('leaf stays fixed across a retry or window replacement, destroyed windows cannot unlock it', async ()=>{
  const x=lab(); x.create(); const old=x.open();
  old.destroyed=true;
  const wc=x.open();
  x.requests.at(-1).reply(); await tick();
  assert.equal(wc.getURL(),home);
  assert.equal(x.verify(),0);
  wc.emit('did-fail-load',{},-106,'synthetic',home,true);
  await tick(); local(wc,'connection');
  assert(x.click());
  x.requests.at(-1).reply({leaf:'other'}); await tick();
  local(wc,'connection');
  assert.equal(x.verify('other'),-2);
  const reopened=x.open();
  x.requests.at(-1).reply({leaf:'other'}); await tick();
  local(reopened,'connection');
  assert.throws(x.create);
});

test('an unconfirmed HTTPS logout stays exit-only through an incompatible service and retry', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  x.requests.at(-1).reply(); await tick();
  assert(!x.click(logout));
  assert(!x.run('onBeforeRequest',{url:logout}).cancel);
  assert(x.run('onHeadersReceived',{url:logout,statusCode:302,responseHeaders:{Location:[policy.entry]}}).cancel);
  await tick(); local(wc,'incompatible',logout);
  assert(x.click(home));
  assert.equal(x.requests.length,1);
  assert(x.click(logout));
  x.requests.at(-1).reply(); await tick();
  assert.equal(wc.getURL(),logout);
  assert(x.run('onBeforeRequest').cancel);
  assert(!x.run('onBeforeRequest',{url:logout,id:2}).cancel);
  assert(!x.run('onHeadersReceived',{url:logout,id:2,statusCode:302,
    responseHeaders:{Location:[policy.entry],[protocol]:['1']}}).cancel);
  x.run('onBeforeRedirect',{url:logout,id:2,statusCode:302,redirectURL:home});
  assert(!x.run('onBeforeRequest').cancel);
});

test('only installed sessions announce the password form on the desk and the form itself', async ()=>{
  const marker='X-StudyTracker-Password';
  const requestHeaders={Accept:'text/html',[marker]:'spoof', [marker.toLowerCase()]:'duplicate'};
  for (const target of [undefined,{kind:'trial',origin,ca},{kind:'release',origin:policy.serviceOrigin}]) {
    const x=lab({packaged:!!target,target});
    await x.start(); x.requests[0]?.reply(); await tick();
    const base=target?.origin || origin, desk=base+policy.entry, password=desk+'password';
    const wc=x.windows[0];
    for (const [url,method,resourceType,expected] of [
      [desk,'GET','mainFrame',!!target], [base+'/login','POST','mainFrame',false],
      [desk+'logout','GET','mainFrame',false], [desk+'exams/1','GET','mainFrame',false],
      [base+'/api/practice/tasks','GET','xhr',false], [base+'/static/js/student_passwords.js','GET','script',false],
      [password,'GET','mainFrame',!!target], [password,'POST','mainFrame',!!target],
    ]) {
      const details={url,method,resourceType,requestHeaders};
      const sent=x.run('onBeforeSendHeaders',details);
      if (!target && url===password) {
        assert(x.run('onBeforeRequest',details).cancel && sent.cancel);
        continue;
      }
      const headers=sent.requestHeaders;
      assert.equal(headers.Accept,'text/html');
      assert.equal(headers['X-StudyTracker-Client'],'desktop/'+version);
      assert.deepEqual(Object.keys(headers).filter(key=>key.toLowerCase()===marker.toLowerCase()),
        expected ? [marker] : []);
      if (expected) assert.equal(headers[marker],'1');
    }
    assert.equal(x.click(password),!target);
    for (const url of [password+'?',password+'#',password+'?source=practice',password+'#form',
      password+'/',password+'/reset',base+'/student/password',base+'/teacher/student-passwords']) {
      assert(x.click(url));
      for (const method of ['GET','POST']) assert(x.run('onBeforeRequest',{url,method}).cancel);
    }
    let blocked=0;
    wc.emit('will-frame-navigate',{url:password,isMainFrame:false,preventDefault(){blocked++;}});
    wc.emit('will-redirect',{url:password,isMainFrame:true,preventDefault(){blocked++;}});
    assert.equal(blocked,2);
    for (const method of ['GET','POST','HEAD','PUT']) {
      for (const resourceType of ['mainFrame','subFrame','xhr','script']) {
        const allowed=!!target && resourceType==='mainFrame' && ['GET','POST'].includes(method);
        assert.equal(!x.run('onBeforeRequest',{url:password,method,resourceType}).cancel,allowed);
      }
    }
    x.session.examination=desk+'exams/1';
    assert(x.click(password));
    assert(x.run('onBeforeRequest',{url:password,method:'POST'}).cancel);
    wc.emit('did-fail-load',{},-20,'',password,true);
    assert.deepEqual(wc.loads,[desk]);
  }
});

test('installed password notices stay in the form, recovery always returns to the desk', async ()=>{
  for (const target of [{kind:'trial',origin,ca},{kind:'release',origin:policy.serviceOrigin}]) {
    const x=lab({packaged:true,target});
    await x.start(); x.requests[0]?.reply(); await tick();
    const wc=x.windows[0], desk=target.origin+policy.entry, url=desk+'password';
    assert(x.run('onHeadersReceived',{url,resourceType:'xhr',statusCode:429}).cancel);
    for (const statusCode of [200,400,409,429,503,302]) {
      const responseHeaders={[protocol]:['1']};
      if (statusCode===302) responseHeaders.Location=[policy.entry];
      const result=x.run('onHeadersReceived',{url,method:'POST',statusCode,responseHeaders});
      assert(!result.cancel);
      assert.match(result.responseHeaders['Content-Security-Policy'].join(' '),/form-action 'self'/);
    }
    assert.deepEqual(wc.loads,[desk]);
    wc.emit('did-fail-load',{},-106,'',url,true);
    local(wc,'connection',desk);
  }
});

test('a marked login retry notice stays on the login page', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  x.requests[0].reply(); await tick();
  const reply = {url:origin+'/login', resourceType:'mainFrame', method:'POST',
    statusCode:429, responseHeaders:{[protocol]:['1']}};
  assert(!x.run('onHeadersReceived',reply).cancel);
  assert.deepEqual(wc.loads,[home]);
  assert(x.run('onHeadersReceived',{...reply,url:home}).cancel);
});

test('lab approvals never accept an installed password form response', async ()=>{
  const x=lab();
  await x.start(); x.requests[0].reply(); await tick();
  assert(x.run('onHeadersReceived',{url:home+'password'}).cancel);
});

test('a desktop marker never authorizes a cross-channel redirect or a replay of a POST', async ()=>{
  for (const [code,target,type] of [[302,home.replace('https:', 'http:')],[302,'/practice/app/'],
      [302,policy.entry+'logout'],[302,'//127.0.0.1:45555/login'],[307,home],[308,home],
      [302,home,'xhr'],[500,null],[204,null]]) {
    const x=lab(); x.create(); const wc=x.open();
    x.requests[0].reply(); await tick();
    const xhr = type==='xhr';
    const headers = {[protocol]:['1']};
    if (target) headers.Location=[target];
    assert(x.run('onHeadersReceived',{statusCode:code, responseHeaders:headers, method:'POST',
      url:xhr ? home+'reading/1/ielts10_test1_reading/2/submit' : origin+'/login',
      resourceType:type || 'mainFrame'}).cancel);
    if (xhr) assert.deepEqual(wc.loads,[home]);
    else local(wc,'incompatible');
    assert.equal(x.requests.length,1);
  }
  const x=lab(); x.create(); x.open(); x.requests[0].reply(); await tick();
  for (const target of [policy.entry, home, policy.entry+'exams/23']) {
    assert(!x.run('onHeadersReceived',{statusCode:302,
      responseHeaders:{[protocol]:['1'],Location:[target]}}).cancel);
  }
});

test('no conflicting JSON fields, retry loops, leaked errors or cross-window preflight results', async ()=>{
  const x=lab(); x.create(); const old=x.open();
  old.destroyed=true;
  const wc=x.open();
  x.requests.at(-1).reply({body:'{"protocol":2,'+JSON.stringify(state).slice(1)}); await tick();
  local(wc,'incompatible');
  x.requests[0].reply(); await tick();
  assert.equal(x.verify(),-2);
  local(wc,'incompatible');
  x.click(); x.click();
  assert.equal(x.requests.length,3);
  x.requests.at(-1).emit('error', Error('synthetic')); await tick();
  local(wc,'connection');
  assert.equal(x.timers.size,0);
  assert.equal(x.requests.length,3);
});

test('HTTPS approval keeps native sign-out shielding and a failed exit never opens the desk', async ()=>{
  let click;
  const document={body:{style:{},append(node){this.notice=node;}},createElement:()=>({setAttribute(){},style:{}})};
  runInNewContext(readFileSync(require.resolve('../dist/main/preload'),'utf8'),{
    exports:{}, require:()=>({}), document, location:new URL(home), process:{isMainFrame:true},
    window:{addEventListener(name,fn){if(name==='click')click=fn;}},
  });
  click({button:0,detail:0,target:{closest:()=>({href:logout})}});
  assert.equal(document.body.style.visibility,'hidden');
  assert.match(document.body.notice.textContent,/正在退出/);
  const x=lab(); x.create(); const wc=x.open();
  x.requests[0].reply(); await tick();
  x.click(logout);
  x.run('onBeforeRequest',{url:logout});
  const [[expire,ms]]=x.timers;
  assert.equal(ms,8000);
  expire();
  local(wc,'connection',logout);
  assert(x.run('onHeadersReceived',{url:logout,statusCode:302,
    responseHeaders:{Location:[policy.entry],[protocol]:['1']}}).cancel);
  const reopened=x.open();
  x.requests.at(-1).reply(); await tick();
  assert.equal(reopened.getURL(),logout);
  assert(x.run('onBeforeRequest').cancel);
});

for (const statusCode of [502,503,504]) {
  test('temporary '+statusCode+' during preflight needs a manual retry, without exposing the gateway', async ()=>{
    const x=lab(); x.create(); const wc=x.open();
    x.requests[0].reply({code:statusCode,header:[],type:['text/html'],body:'<h1>synthetic gateway</h1>'});
    await tick();
    local(wc,'connection');
    assert.match(decodeURIComponent(wc.getURL()),/暂时无法连接学习桌/);
    assert.equal(x.verify(),-2);
    assert(x.run('onBeforeRequest').cancel);
    assert.equal(x.requests.length,1);
    assert.equal(x.timers.size,0);
    assert(x.click());
    x.requests[1].reply(); await tick();
    assert.equal(wc.getURL(),home);
  });

  test('unmarked '+statusCode+' after preflight stays blocked, including a pending submission', async ()=>{
    for (const details of [{},{url:home+'reading/1/ielts10_test1_reading/2/submit',method:'POST',resourceType:'xhr'}]) {
      const x=lab(); x.create(); const wc=x.open();
      x.requests[0].reply(); await tick();
      assert(x.run('onHeadersReceived',{...details,statusCode,responseHeaders:{}}).cancel);
      await tick();
      if (details.resourceType==='xhr') {
        assert.deepEqual(wc.loads,[home]);
        assert(!x.run('onBeforeRequest',details).cancel);
        continue;
      }
      local(wc,'connection');
      assert.equal(x.requests.length,1);
      assert(x.run('onBeforeRequest',details).cancel);
      assert(x.click());
      x.requests[1].reply(); await tick();
      assert.equal(wc.getURL(),home);
      assert(wc.loads.every(url=>url===home || url.startsWith('data:')));
    }
  });
}

test('marked pause and upgrade keep their pages, unrelated rejections keep their original category', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  x.requests[0].reply(); await tick();
  for (const statusCode of [503,426]) {
    assert(!x.run('onHeadersReceived',{statusCode}).cancel);
    assert.deepEqual(wc.loads,[home]);
  }
  for (const statusCode of [404,500]) {
    const y=lab(); y.create(); const page=y.open();
    y.requests[0].reply({code:statusCode,header:[]}); await tick();
    local(page,'incompatible');
    assert(y.click());
    y.requests[1].reply(); await tick();
    assert(y.run('onHeadersReceived',{statusCode,responseHeaders:{}}).cancel);
    local(page,'incompatible');
  }
});

test('a temporary outage at sign-out only retries exit, late errors cannot replace a newer attempt', async ()=>{
  const x=lab(); x.create(); const wc=x.open();
  x.requests[0].reply(); await tick();
  assert(!x.click(logout));
  assert(!x.run('onBeforeRequest',{url:logout,id:2}).cancel);
  const outage = {statusCode:503,responseHeaders:{}};
  assert(x.run('onHeadersReceived',outage).cancel);
  x.run('onErrorOccurred',{error:'net::ERR_FAILED'});
  wc.emit('did-fail-load',{},-106,'synthetic',home,true);
  assert.deepEqual(wc.loads,[home]);
  assert(x.run('onHeadersReceived',{...outage,url:logout,id:2}).cancel);
  local(wc,'connection',logout);
  assert(x.click(home));
  assert.equal(x.requests.length,1);
  assert(x.click(logout));
  x.requests[1].reply({code:502,header:[]}); await tick();
  local(wc,'connection',logout);
  assert(x.click(logout));
  x.requests[2].reply(); await tick();
  assert(!x.run('onBeforeRequest',{url:logout,id:3}).cancel);
  assert(x.run('onHeadersReceived',{...outage,url:logout,id:2}).cancel);
  x.run('onErrorOccurred',{url:logout,id:2,error:'net::ERR_FAILED'});
  assert.equal(wc.getURL(),logout);
  assert(x.run('onBeforeRequest').cancel);
  assert(!x.run('onHeadersReceived',{url:logout,id:3,statusCode:302,
    responseHeaders:{Location:[policy.entry],[protocol]:['1']}}).cancel);
  x.run('onBeforeRedirect',{url:logout,id:3,statusCode:302,redirectURL:home});
  assert(!x.run('onBeforeRequest').cancel);
});

// The OS keychain and disk are test doubles shared across simulated launches.
// All windows, networking hooks, the supervisor and quit handlers are the build.
const release = {kind:'release', origin:policy.serviceOrigin};
const desk = release.origin+policy.entry;
const postLogin = {url:release.origin+'/login', method:'POST', id:31};
const mark = 'X-Desktop-Resume';
const capability = 'X-StudyTracker-Resume';
function fakeVault() {
  return {
    rows:[{name:'session',domain:new URL(release.origin).hostname,httpOnly:true,hostOnly:true,
      path:'/',session:true,sameSite:'lax',value:'.mock-session.example'}],
    async isAsyncEncryptionAvailable(){return true;},
    async encryptStringAsync(value){this.privateData=value;return Buffer.from('opaque');},
    async decryptStringAsync(data){
      assert.equal(data.toString(),'opaque');
      return {result:this.privateData,shouldReEncrypt:false};
    },
  };
}
async function launch(vault, options={}) {
  const x=lab({packaged:true,target:release,vault,...options});
  await x.start();
  assert.equal(x.app.code,undefined);
  assert.equal(x.windows.length,1);
  return x;
}
function approve(x, {requested=['requested'], admitted=['admitted'], id=postLogin.id}={}) {
  assert(!x.run('onBeforeRequest', postLogin).cancel);
  assert(!x.run('onHeadersReceived', {...postLogin,id,statusCode:302,
    responseHeaders:{[protocol]:['1'],Location:[policy.entry],[mark]:requested}}).cancel);
  assert(!x.run('onHeadersReceived', {url:desk,statusCode:200,
    responseHeaders:{[protocol]:['1'],[mark]:admitted}}).cancel);
}

test('only the capable release announces optional persistence on the password login and home', async ()=>{
  for (const [target, available] of [[release,true],[release,false],[{kind:'trial',origin,ca},true]]) {
    const vault = fakeVault();
    vault.isAsyncEncryptionAvailable=async()=>available;
    const x=await launch(vault,{target});
    x.requests[0]?.reply(); await tick();
    for (const [path,method,resourceType] of [
      [policy.entry,'GET','mainFrame'], ['/login','POST','mainFrame'],
      [policy.entry+'password','POST','mainFrame'], [policy.entry+'logout','GET','mainFrame'],
      ['/api/practice/identity','GET','xhr'],[policy.entry+'exams/1','GET','mainFrame'],
    ]) {
      const headers=x.run('onBeforeSendHeaders',{url:target.origin+path,method,resourceType,
        requestHeaders:{[capability]:'fake',[capability.toLowerCase()]:'duplicate'}}).requestHeaders;
      const enabled=target===release && available && [policy.entry,'/login'].includes(path);
      assert.equal(headers[capability],enabled?'1':undefined);
      assert.equal(headers[capability.toLowerCase()],undefined);
    }
  }
});

test('opted-in login is sealed only on normal exit and restored once per launch on Mac and Windows', async ()=>{
  for (const platform of ['darwin','win32']) {
    const vault=fakeVault();
    const x=await launch(vault,{platform});
    approve(x); await tick();
    assert.equal(vault.file,undefined);
    x.app.quit();
    assert.equal(vault.file,Buffer.from('opaque').toString('base64'));
    const saved=JSON.parse(vault.privateData);
    assert.deepEqual(Object.keys(saved).sort(),['at','origin','value']);
    const y=await launch(vault,{platform});
    assert.equal(vault.file,undefined);
    assert.deepEqual(y.session.cleared,['cookies']);
    assert.deepEqual(y.session.restored,{url:release.origin,name:'session',path:'/',value:vault.rows[0].value,
      httpOnly:true,secure:true,sameSite:'lax'});
    assert.deepEqual(y.windows[0].loads,[desk]);
    y.app.quit();
    assert.equal(JSON.parse(vault.privateData).at,saved.at);
    await launch(vault,{platform});
    // Lost power before orderly shutdown. No on-disk ticket survives.
    assert.equal((await launch(vault,{platform})).session.restored,undefined);
  }
});

test('shared computer, missing admission, stale requests, malformed or unprotected cookies save nothing', async ()=>{
  for (const opts of [{requested:[]},{requested:['requested','requested']},{admitted:[]},{id:10},
                       {requested:['admitted']},{admitted:['requested']}]) {
    const vault=fakeVault(), x=await launch(vault);
    approve(x,opts); await tick(); x.app.quit();
    assert.equal(vault.file,undefined);
  }
  for (const change of [{domain:'other.invalid'},{httpOnly:false},{hostOnly:false},{session:false},
                        {path:'/login'},{sameSite:'no_restriction'},{value:''}]) {
    const vault=fakeVault(), x=await launch(vault);
    Object.assign(vault.rows[0],change);
    approve(x); await tick(); x.app.quit();
    assert.equal(vault.file,undefined);
  }
  for (const fail of ['missing','denied','unavailable','duplicate']) {
    const vault=fakeVault();
    if (fail==='missing') vault.rows=[];
    if (fail==='denied') vault.encryptStringAsync=async()=>{throw Error();};
    if (fail==='unavailable') vault.isAsyncEncryptionAvailable=async()=>false;
    if (fail==='duplicate') vault.rows.push(vault.rows[0]);
    const x=await launch(vault);
    approve(x); await tick(); x.app.quit();
    assert.equal(vault.file,undefined);
  }
});

test('logout intent, offline sign-out, expired identity and account changes all retire a saved login', async ()=>{
  for (const action of [
    x=>x.click(desk+'logout'),
    x=>{
      x.run('onBeforeRequest',{url:desk+'logout',id:52});
      x.run('onErrorOccurred',{url:desk+'logout',id:52,error:'net::ERR_INTERNET_DISCONNECTED'});
      assert(x.run('onBeforeRequest',{url:desk}).cancel);
    },
    x=>{
      x.run('onBeforeRequest',{url:desk+'logout',id:55});
      x.run('onHeadersReceived',{url:desk+'logout',id:55,statusCode:302,
        responseHeaders:{Location:[policy.entry],[protocol]:['1']}});
      x.run('onBeforeRedirect',{url:desk+'logout',id:55,statusCode:302,redirectURL:desk});
      assert(!x.run('onBeforeRequest',{url:desk}).cancel);
    },
    x=>x.run('onHeadersReceived',{url:desk,statusCode:200}),
    x=>x.run('onHeadersReceived',{url:desk,statusCode:403}),
    x=>x.run('onHeadersReceived',{url:desk,statusCode:404,responseHeaders:{}}),
    x=>{x.session.examination=desk+'exams/9';},
    x=>x.run('onHeadersReceived',{url:desk+'exams/9',statusCode:401}),
    x=>x.run('onBeforeRequest',{url:desk+'password',method:'POST'}),
    x=>x.run('onBeforeRequest',{url:release.origin+'/api/practice/qr-login/consume',resourceType:'xhr',method:'POST'}),
    x=>approve(x,{requested:[]}),
  ]) {
    const vault=fakeVault(), x=await launch(vault);
    approve(x); await tick(); x.app.quit();
    const y=await launch(vault);
    assert(y.session.restored);
    action(y);
    await tick(); y.app.quit();
    assert.equal((await launch(vault)).session.restored,undefined);
  }
});

test('late encryption cannot rearm account retention after sign-out', async ()=>{
  const vault=fakeVault(), x=await launch(vault);
  let done;
  vault.encryptStringAsync=()=>new Promise(resolve=>{done=resolve;});
  approve(x); await tick();
  x.run('onBeforeRequest',{url:desk+'logout',id:55});
  x.run('onHeadersReceived',{url:desk+'logout',id:55,statusCode:302,
    responseHeaders:{Location:[policy.entry],[protocol]:['1']}});
  x.run('onBeforeRedirect',{url:desk+'logout',id:55,statusCode:302,redirectURL:desk});
  done(Buffer.from('obsolete')); await tick(); x.app.quit();
  assert.equal(vault.file,undefined);
});

test('expired, future, foreign or unreadable records and unavailable OS protection return to login',async()=>{
  for (const change of [{at:Date.now()-7*86400000},{at:Date.now()+3600000},{origin},
                        {value:'a\nb'},'corrupt','unavailable','locked']) {
    const vault=fakeVault(), x=await launch(vault);
    approve(x); await tick(); x.app.quit();
    if (change==='corrupt') vault.privateData='{';
    else if (change==='unavailable') vault.isAsyncEncryptionAvailable=async()=>false;
    else if (change==='locked') vault.decryptStringAsync=async()=>{throw Error();};
    else vault.privateData=JSON.stringify({...JSON.parse(vault.privateData),...change});
    const y=await launch(vault);
    assert.equal(y.session.restored,undefined);
    y.app.quit();
    assert.equal(vault.file,undefined);
  }
});

test('profile cleanup failures reopen at login without reusing a spent record',async()=>{
  for (const cause of ['noMove','noDelete']) {
    const vault=fakeVault(), x=await launch(vault);
    approve(x); await tick(); x.app.quit();
    vault[cause]=true;
    const y=await launch(vault);
    assert.equal(y.session.restored,undefined);
    assert.equal(vault.file,undefined);
    assert.equal(y.run('onBeforeSendHeaders',{url:desk,requestHeaders:{}}).requestHeaders[capability],undefined);
    y.app.quit();
    vault[cause]=false;
    const z=await launch(vault);
    assert.equal(z.session.restored,undefined);
    assert.equal(vault.spent,undefined);
  }
  // A fully immutable active record could otherwise revive after permissions
  // change. No account may start before the previous record can be retired.
  const vault=fakeVault(), x=await launch(vault);
  approve(x); await tick(); x.app.quit();
  vault.noMove=vault.noDelete=true;
  const blocked=lab({packaged:true,target:release,vault});
  await blocked.start();
  assert.equal(blocked.app.code,2);
  assert.equal(blocked.session.restored,undefined);
  assert.equal(blocked.windows.length,0);
});
