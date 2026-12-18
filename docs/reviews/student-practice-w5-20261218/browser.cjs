'use strict';
const {chromium, webkit} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const input = require('node:readline').createInterface({input: process.stdin});
const lines = input[Symbol.asyncIterator]();
const call = async message => {console.log(JSON.stringify(message)); return JSON.parse((await lines.next()).value);};
const state = options => call({cmd:'state', ...options});
const start = '/practice/app/';
const log = (...args) => console.error(...args);
let boot, ctx;
async function shot(page, name) {
  if (!boot.shots) return;
  fs.mkdirSync(boot.shots, {recursive:true});
  await page.screenshot({path:path.join(boot.shots, boot.browser+'-'+name+'.png')});
}
async function login(who) {
  const r = await ctx.request.post('/login', {
    maxRedirects:0, form:{username:'w4_'+who,password:boot.password,next:start}
  });
  assert.equal(r.status(),302);
}
async function desk(page, name='甲') {
  await page.locator('#content[aria-busy=false]').waitFor();
  assert.ok((await page.locator('h1').textContent()).includes('合成学生'+name));
}
async function current(page) {
  const revision = await page.locator('meta[name=fixture-build]').getAttribute('content');
  assert.equal(new URL(page.url()).pathname,start);
  return revision;
}
async function manifest(page) {
  assert.equal(await page.locator('link[rel=manifest]').getAttribute('crossorigin'), 'use-credentials');
  const data = await page.evaluate(async () => {
    const r = await fetch(document.querySelector('link[rel=manifest]').href);
    return r.json();
  });
  for (const name of ['id','scope','start_url']) assert.equal(data[name],start);
  assert.equal(data.display,'standalone');
  assert.equal(await page.evaluate(async () => (await navigator.serviceWorker?.getRegistrations())?.length || 0),0);
  assert.equal(await page.evaluate(async () => (await window.caches?.keys())?.length || 0),0);
  if (boot.browser === 'chrome') {
    const cdp = await ctx.newCDPSession(page);
    const parsed = await cdp.send('Page.getAppManifest');
    assert.equal(parsed.url, boot.origin+start+'manifest.webmanifest');
    assert.deepEqual(parsed.errors.filter(x => x.critical), []);
    assert.equal(JSON.parse(parsed.data).id, start);
    const check = await cdp.send('Page.getInstallabilityErrors');
    log('Chrome installability', JSON.stringify(check.installabilityErrors.map(e=>e.errorId)));
    assert.deepEqual(check.installabilityErrors, []);
    await cdp.detach();
  }
  log('PASS manifest, identity, narrow scope, no service worker/cache');
}
async function inject(page, outcome) {
  await page.evaluate(outcome => {
    const event = new Event('beforeinstallprompt',{cancelable:true});
    event.prompt = async () => { window.promptCalls = (window.promptCalls || 0)+1; return {outcome}; };
    window.dispatchEvent(event);
    if (!event.defaultPrevented) throw Error('prompt was not captured');
  },outcome);
}
async function ui(page) {
  const link = page.locator('#installLink'), panel = page.locator('#installPanel');
  await link.focus();
  await page.keyboard.press('Enter');
  await panel.waitFor();
  await desk(page);
  await manifest(page);
  assert.equal(await current(page),'one');
  if (boot.browser==='chrome') {
    // No event has been injected yet. This Chrome build offers installation on loopback.
    await page.locator('#installNow').waitFor();
    log('PASS native beforeinstallprompt offered on Chrome');
  } else {
    assert.ok(await page.locator('#installNow').isHidden());
    assert.match(await page.locator('#installHint').textContent(),/Safari|浏览器菜单/);
  }
  await shot(page,'guide');
  await page.keyboard.press('Escape');
  await panel.waitFor({state:'hidden'});
  await page.waitForFunction(()=>document.activeElement===document.getElementById('installLink'));
  await page.setViewportSize({width:320,height:640});
  await link.click();
  await panel.waitFor();
  assert.ok(await panel.evaluate(el=>el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().left >= 0));
  await shot(page,'narrow');
  await page.locator('#installClose').click();
  await page.setViewportSize({width:1280,height:800});
  await shot(page,'window');
  await inject(page,'dismissed');
  assert.equal(await page.evaluate(()=>window.promptCalls || 0),0);
  await link.click();
  await page.locator('#installNow').click();
  await page.getByText(/已取消/).waitFor();
  assert.ok(await page.locator('#installNow').isHidden());
  await inject(page,'accepted');
  await page.locator('#installNow').click();
  await page.getByText(/已确认安装请求/).waitFor();
  assert.equal(await page.evaluate(()=>window.promptCalls),2);
  await page.evaluate(()=>window.dispatchEvent(new Event('appinstalled')));
  await page.getByText(/已安装。下次/).waitFor();
  await page.locator('#installClose').click();
  assert.ok(await link.isHidden());
  log('PASS keyboard, 320 px, simulated dismiss / accept / installed, no automatic prompt');
}
async function network(page) {
  await page.locator('[data-route=words]').click();
  await page.getByText('我的生词').waitFor();
  await page.locator('[data-route=mock]').click();
  await page.getByText('暂无雅思模考场次').waitFor();
  await page.evaluate(()=>{window.sentinel=91;});
  await ctx.setOffline(true);
  await page.locator('#connectionNote[data-weak]').waitFor();
  await ctx.setOffline(false);
  await page.getByText(/连接已恢复/).waitFor();
  assert.equal(await page.evaluate(()=>window.sentinel),91);
  assert.equal(new URL(page.url()).hash,'#mock');
  await page.route('**/manifest.webmanifest',route=>route.fulfill({status:503}));
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.locator('#connectionNote[data-weak]').waitFor();
  await page.unroute('**/manifest.webmanifest');
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.getByText(/连接已恢复/).waitFor();
  assert.equal(await page.evaluate(()=>window.sentinel),91);
  log('PASS vocabulary and mock navigation, offline and 503 recovery without reload');
}
async function useDesk() {
  let page = await ctx.newPage();
  await login('a');
  await page.goto('/practice');
  await desk(page);
  assert.equal(await page.locator('#installLink').count(),0);
  await page.goto(start);
  assert.equal(new URL(page.url()).pathname,'/practice');
  await state({});
  await page.goto('/practice');
  await desk(page);
  await ui(page);
  await network(page);
  await page.close();
  if (boot.browser==='webkit') await mobileGuidance();
  await paperNetwork();
  await state({revision:'two'});
  page = await ctx.newPage();
  await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}));
  await page.goto(start+'#install');
  await desk(page);
  assert.equal(await current(page),'two');
  assert.ok(await page.locator('#installLink').isHidden() && await page.locator('#installPanel').isHidden());
  log('PASS reopen updated HTML, simulated standalone does not prompt');
  await login('b');
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.waitForFunction(()=>document.querySelector('h1')?.textContent.includes('合成学生乙'));
  await desk(page,'乙');
  assert.equal(await page.locator('[data-task-id]').count(),0);
  await page.goto(start);
  await desk(page,'乙');
  await state({users:'a'});
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.waitForURL(url=>url.pathname==='/practice');
  assert.equal(await page.locator('#installLink').count(),0);
  await login('a');
  await page.goto(start);
  await desk(page);
  await state({enabled:false});
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.waitForURL(url=>url.pathname==='/practice');
  await desk(page);
  assert.equal(await page.locator('#installLink').count(),0);
  await state({desk:false});
  await page.goto(start);
  assert.equal(new URL(page.url()).pathname,'/practice');
  assert.equal(await page.locator('#installLink').count(),0);
  log('PASS switched student, removed pilot, install off and desk off');
  await state({});
  await page.goto(start);
  await desk(page);
  await ctx.clearCookies();
  const attempts = [];
  const countStarts = r => {
    if (r.isNavigationRequest() && new URL(r.url()).pathname === start) attempts.push(r);
  };
  page.on('request', countStarts);
  // Finish the pilot check first to exercise concurrent identity and eligibility responses.
  await page.route('**/api/practice/identity', async route => {
    const response = await route.fetch();
    await new Promise(resolve=>setTimeout(resolve,120));
    await route.fulfill({response}).catch(()=>{});
  });
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.waitForURL(url=>url.pathname==='/login');
  await page.unrouteAll({behavior:'wait'});
  assert.equal(attempts.length,1);
  page.off('request',countStarts);
  await page.fill('#username','w4_a');
  await page.fill('#password',boot.password);
  await page.locator('button.primary').click();
  await desk(page);
  assert.equal(await current(page),'two');
  await ctx.clearCookies();
  await page.goto(start);
  await page.locator('#qrLoginToggle').click();
  await page.locator('#qrLoginCode svg').waitFor();
  for (const action of ['scan','confirm']) {
    const phone = await call({cmd:'phone',user:'a',action});
    assert.equal(phone.status,200);
  }
  await page.waitForURL(url=>url.pathname===start);
  await desk(page);
  log('PASS expired session to local password, then simulated WeChat confirmation, both return to app');
  await page.close();
  await installRegressions();
}
async function run() {
  boot = JSON.parse((await lines.next()).value);
  const chrome = boot.browser==='chrome';
  const engine = chrome ? chromium : webkit;
  const home = path.join(boot.scratch,'browser');
  fs.mkdirSync(home);
  const errors = [];
  ctx = await engine.launchPersistentContext(path.join(home,'profile'),{
    ...(chrome ? {channel:'chrome',args:['--no-first-run','--disable-background-networking',
      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']} : {}),
    env:{...process.env, HOME:home, CFFIXED_USER_HOME:home},
    headless:true, baseURL:boot.origin, timezoneId:'Asia/Shanghai', viewport: boot.install ? null : {width:1280,height:800}
  });
  ctx.setDefaultTimeout(9000);
  ctx.on('page',page=>page.on('pageerror',e=>errors.push(e.name+':'+e.message.slice(0,80))));
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===boot.origin ? r.continue() : r.abort());
  try {
    log(boot.browser,ctx.browser()?.version());
    if (boot.install) {await realInstall();await appWindow(home);}
    else await useDesk();
    assert.deepEqual(errors,[]);
  } finally {
    await ctx.close();
  }
  console.log(JSON.stringify({cmd:'finished'}));
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>input.close());

async function realInstall() {
  const app = {manifestId: boot.origin+start};
  await state({});
  await login('a');
  const page = await ctx.newPage();
  await page.goto(start);
  await desk(page);
  await manifest(page);
  const cdp = await ctx.newCDPSession(page);
  const exists = async () => {
    try {await cdp.send('PWA.getOsAppState',app); return true;}
    catch (error) {
      if (/not installed|not found|no web app|unknown web-app manifest id/i.test(error.message)) return false;
      throw error;
    }
  };
  assert.equal(await exists(),false);
  try {
    await cdp.send('PWA.install',app);
    assert.equal(await exists(),true);
    log('PASS Chrome CDP installed in temporary profile');
    async function launch() {
      const [opened] = await Promise.all([ctx.waitForEvent('page'), cdp.send('PWA.launch',app)]);
      await opened.waitForLoadState();
      return opened;
    }
    // Do not invoke a macOS app shim on the host. CDP registration/launch and
    // the real --app window below are separate tests, each with its own profile.
    await new Promise(resolve=>setTimeout(resolve,1100));
    await cdp.send('PWA.changeAppUserSettings',{...app,displayMode:'browser'});
    let win = await launch();
    await desk(win);
    log('window modes', await win.evaluate(()=>['browser','standalone','minimal-ui','window-controls-overlay'].filter(m=>matchMedia('(display-mode: '+m+')').matches)));
    assert.ok(await win.locator('#installPanel').isHidden());
    assert.equal(await current(win),'one');
    await win.close();
    await state({revision:'two'});
    win = await launch();
    await desk(win);
    assert.equal(await current(win),'two');
    await win.close();
    log('PASS installed browser mode, close, update and relaunch');
    await ctx.clearCookies();
    win = await launch();
    await win.locator('#username').waitFor();
    await win.fill('#username','w4_b');
    await win.fill('#password',boot.password);
    await win.locator('button.primary').click();
    await desk(win,'乙');
    await win.close();
    await state({enabled:false});
    win = await launch();
    await desk(win,'乙');
    assert.equal(new URL(win.url()).pathname,'/practice');
    await win.close();
    log('PASS installed expired session, different student and shutdown fallback');
  } finally {
    if (await exists()) {
      await cdp.send('PWA.uninstall',app);
      assert.equal(await exists(),false);
      log('PASS Chrome CDP uninstall and absence');
    }
    await cdp.detach();
  }
}

async function appWindow(home) {
  await state({});
  const context = await chromium.launchPersistentContext(path.join(home,'app-window'),{
    channel:'chrome', args:['--no-first-run','--disable-background-networking',
      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--app='+boot.origin+start],
    env:{...process.env, HOME:home, CFFIXED_USER_HOME:home},
    headless:true, baseURL:boot.origin, viewport:null, timeout:10000
  });
  try {
    await context.route('**/*',r=>new URL(r.request().url()).origin===boot.origin ? r.continue() : r.abort());
    context.setDefaultTimeout(4000);
    const matching = page => page.url().startsWith(boot.origin);
    const page = context.pages().find(matching) || await context.waitForEvent('page',{predicate:matching});
    assert.ok(page);
    await page.fill('#username','w4_a');
    await page.fill('#password',boot.password);
    await page.locator('button.primary').click();
    await desk(page);
    assert.ok(await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
    assert.ok(await page.locator('#installLink').isHidden());
    log('PASS Chrome --app independent standalone window');
  } finally {
    await context.close();
  }
}

async function paperNetwork() {
  const page = await ctx.newPage();
  for (const [url, selector] of [
    ['/reading/test/ielts10_test1_reading?passage=1', 'input[data-qid="1268"]'],
    ['/listening/test/ielts10_test1?section=1', 'input[data-id="1072"]']
  ]) {
    await page.goto(url);
    await page.locator('#spTop').waitFor();
    assert.equal(await page.locator('link[rel=manifest],#installLink').count(),0);
    const field = page.locator(selector);
    await field.fill('fixture');
    const timer = await page.locator('#timerValue').textContent();
    await ctx.setOffline(true);
    await page.locator('#paperConnection').filter({hasText:'已离线'}).waitFor();
    await page.waitForFunction(t=>document.querySelector('#timerValue').textContent!==t,timer);
    assert.equal(await field.inputValue(),'fixture');
    await ctx.setOffline(false);
    await page.getByText('已联网',{exact:true}).waitFor();
    assert.equal(await field.inputValue(),'fixture');
    await page.locator('#submitBtn').click();
    await page.locator('#spConfirm').waitFor();
    await page.locator('#spCheck button[autofocus]').click();
    assert.equal(await field.inputValue(),'fixture');
  }
  await page.close();
  log('PASS reading/listening offline and back, live timer, retained answer and submit confirmation');
}

async function mobileGuidance() {
  for (const [agent, hint] of [
    ['iPhone AppleWebKit Safari', '添加到主屏幕'],
    ['Android Mobile Chrome', '安装应用'],
    ['Android Mobile MicroMessenger', '系统浏览器']
  ]) {
    const page = await ctx.newPage();
    await page.addInitScript(ua=>Object.defineProperty(navigator,'userAgent',{value:ua}),agent);
    await page.setViewportSize({width:375,height:720});
    await page.goto(start+'#install');
    await page.locator('#installPanel').waitFor();
    assert.ok((await page.locator('#installHint').textContent()).includes(hint));
    assert.ok(await page.locator('#installNow').isHidden());
    await page.close();
  }
  log('PASS manual guides with simulated iPhone, Android and WeChat user agents');
}

const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));

async function installRegressions() {
  const failures = [];
  async function sample(name, test) {
    const page = await ctx.newPage();
    try {
      await state({});
      await login('a');
      await test(page);
      log('PASS',name);
    } catch (error) {
      failures.push(name);
      log('FAIL',name,error.stack.slice(0,460));
    } finally {
      await page.close();
    }
  }
  for (const slow of ['identity','manifest']) {
    await sample('pilot switch with slow '+slow, async page=>{
      await page.goto(start);
      await desk(page);
      await login('b');
      const pattern = slow==='identity' ? '**/api/practice/identity' : '**/manifest.webmanifest';
      let starts=0, delayed=false;
      await page.route(pattern,async route=>{
        if (slow==='identity' || route.request().method()==='HEAD') {
          delayed=true;
          await pause(450);
        }
        await route.continue().catch(()=>{});
      });
      page.on('request', r=>{ if (r.isNavigationRequest() && new URL(r.url()).pathname===start) starts++; });
      await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
      await page.waitForFunction(()=>document.querySelector('h1')?.textContent.includes('合成学生乙'));
      await desk(page,'乙');
      await pause(520);
      assert.ok(delayed);
      assert.equal(new URL(page.url()).pathname,start);
      assert.equal(starts,1);
      assert.equal(await page.locator('[data-task-id]').count(),0);
    });
  }
  for (const from of [start,'/practice']) {
    await sample('settings sign out and password return '+from,async page=>{
      await page.goto(from);
      await desk(page);
      await signOut(page);
      assert.equal(await page.locator('#qrLoginToggle').isVisible(),from===start);
      assert.equal(await page.locator('[name=next]').evaluateAll(els=>els[0]?.value||''),from===start?start:'');
      await passwordLogin(page,'b',boot.password);
      await page.waitForURL(url=>url.pathname!=='/login');
      assert.equal(new URL(page.url()).pathname,from===start?start:'/student/today');
      if (from===start) await desk(page,'乙');
    });
  }
  await sample('wrong password then QR from installed login', async page=>{
    await ctx.clearCookies();
    await page.goto(start);
    await passwordLogin(page,'a','synthetic-incorrect');
    await page.locator('.auth-entry__error').waitFor();
    assert.ok(await page.locator('#qrLoginToggle').isVisible());
    await scanReturn(page);
    await signOut(page);
    await scanReturn(page);
    await signOut(page);
    await state({users:'a'});
    await passwordLogin(page,'b',boot.password);
    await page.waitForURL(url=>url.pathname==='/practice');
    assert.equal(await page.locator('#installLink').count(),0);
  });
  for (const from of ['/practice',start]) {
    await sample('no render-blocking installation stylesheet '+from, page=>optionalStyle(page,from));
    for (const blocked of [false,true]) {
      await sample((blocked?'missing':'delayed')+' optional script '+from, page=>optionalScript(page,from,blocked));
    }
  }
  for (const failed of [false,true]) {
    await sample((failed?'failed':'pending')+' tasks survive successful manifest check', page=>taskLoading(page,failed));
  }
  await sample('delayed connection helper does not block reading or listening', latePaperNotice);
  assert.deepEqual(failures,[]);
}

async function signOut(page) {
  await page.locator('a[aria-label="设置"]').click();
  await page.getByText('退出账号',{exact:true}).click();
  await page.locator('#username').waitFor();
}
async function passwordLogin(page,user,password) {
  await page.fill('#username','w4_'+user);
  await page.fill('#password',password);
  await page.locator('button.primary').click();
}
async function scanReturn(page) {
  await page.locator('#qrLoginToggle').click();
  await page.locator('#qrLoginCode svg').waitFor();
  for (const action of ['scan','confirm']) {
    assert.equal((await call({cmd:'phone',user:'a',action})).status,200);
  }
  await page.waitForURL(url=>url.pathname===start);
  await desk(page);
}

async function optionalScript(page,from,blocked) {
  let release;
  const wait = new Promise(resolve=>{release=resolve;});
  await page.route('**/practice_install.js*',async route=>{
    if (blocked) return route.abort();
    await wait;
    await route.continue().catch(()=>{});
  });
  const request = page.waitForRequest('**/practice_install.js*');
  try {
    await page.goto(from,{waitUntil:'commit'});
    await request;
    await page.locator('#content[aria-busy=false] [data-task-id]').first().waitFor({timeout:3200});
    await page.waitForLoadState('domcontentloaded',{timeout:1200});
    await page.getByText('查看全部',{exact:true}).click();
    await page.getByText('查看今日计划',{exact:true}).waitFor();
    assert.ok(await page.locator('#installLink').isHidden());
    if (!blocked && from===start) await inject(page,'dismissed');
  } finally {
    release();
  }
  if (!blocked) {
    await page.locator('#installLink').waitFor();
    if (from===start) {
      await page.locator('#installLink').click();
      await page.locator('#installNow').waitFor();
      assert.equal(await page.evaluate(()=>window.promptCalls||0),0);
    }
  }
}

async function taskLoading(page,failed) {
  let release, requests=0;
  const wait = new Promise(resolve=>{release=resolve;});
  await page.route('**/api/practice/tasks',async route=>{
    requests++;
    if (failed) return route.fulfill({status:503});
    await wait;
    await route.continue().catch(()=>{});
  });
  try {
    await page.goto(start);
    const note = page.locator('#connectionNote');
    await page.locator('#connectionNote[data-weak]').waitFor();
    const check = page.waitForResponse(r=>r.request().method()==='HEAD' && r.url().endsWith('manifest.webmanifest'));
    await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    assert.equal((await check).status(),200);
    await pause(200);
    assert.ok(await note.evaluate(n=>n.hasAttribute('data-weak')));
    assert.doesNotMatch(await note.textContent(),/已恢复/);
    assert.equal(await page.getByText('重试',{exact:true}).isVisible(),failed);
    if (!failed) assert.doesNotMatch(await note.textContent(),/重试/);
    assert.equal(requests,1);
  } finally {
    release();
  }
  if (!failed) {
    await desk(page);
    await page.waitForFunction(()=>!document.querySelector('#connectionNote').hasAttribute('data-weak'));
    assert.equal(requests,1);
  }
}

async function latePaperNotice(page) {
  for (const [url, selector] of [
    ['/reading/test/ielts10_test1_reading?passage=1','input[data-qid="1268"]'],
    ['/listening/test/ielts10_test1?section=1','input[data-id="1072"]']
  ]) {
    let release;
    const wait = new Promise(resolve=>{release=resolve;});
    await page.route('**/paper_connection.js*',async route=>{
      await wait;
      await route.continue().catch(()=>{});
    },{times:1});
    const hit = page.waitForRequest('**/paper_connection.js*');
    const field = page.locator(selector);
    try {
      await page.goto(url,{waitUntil:'commit'});
      await hit;
      await page.waitForLoadState('domcontentloaded',{timeout:3500});
      await page.locator('#spTop').waitFor();
      await field.fill('pending');
      assert.equal(await page.locator('#paperConnection').count(),0);
    } finally {
      release();
    }
    await page.locator('#paperConnection').waitFor({state:'attached'});
    assert.equal(await field.inputValue(),'pending');
  }
}

async function optionalStyle(page,from) {
  let release, requests=0;
  const wait = new Promise(resolve=>{release=resolve;});
  await page.route('**/practice_install.css*',async route=>{
    requests++;
    await wait;
    await route.abort().catch(()=>{});
  });
  try {
    await page.goto(from,{waitUntil:'commit'});
    await page.locator('#content[aria-busy=false] [data-task-id]').first().waitFor({timeout:2400});
    assert.equal(requests,0);
    assert.equal(await page.locator('style[data-install-style]').count(),1);
    await page.locator('style[data-install-style]').evaluate(style=>style.remove());
    assert.ok(await page.locator('#installPanel').isHidden());
    assert.ok(await page.locator('#installNow').isHidden());
    await page.getByText('查看全部',{exact:true}).click();
    await page.getByText('查看今日计划',{exact:true}).waitFor();
  } finally {
    release();
  }
}
