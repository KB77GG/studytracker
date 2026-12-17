'use strict';
const {chromium, webkit} = require('playwright');
const assert = require('node:assert/strict');
const input = require('node:readline').createInterface({input:process.stdin});
const messages = input[Symbol.asyncIterator]();
const next = async () => (await messages.next()).value;
async function control(name) {
  console.log(name);
  assert.equal(await next(), 'done');
}
let origin, password, mode, links, browser, stage = 'startup';
const specs = [
  {kind:'reading', id:1, test:'ielts10_test1_reading', unit:'passage', selector:'input[data-qid="1268"]', q:'1268', total:13},
  {kind:'listening', id:2, test:'ielts10_test1', unit:'section', selector:'input[data-id="1072"]', q:'1072', total:10}
];
const api = s => '/api/'+s.kind+'/test/'+s.test;
const params = (s, free=false) => new URLSearchParams(free?{[s.unit]:1}:links[s.id]);
const url = (s, free=false) => api(s).slice(4)+'?'+params(s, free);
const errors = [];
async function context(touch=false) {
  const ctx = await browser.newContext({
    baseURL:origin, timezoneId:'Asia/Shanghai', serviceWorkers:'block',
    viewport:touch?{width:768,height:1024}:{width:1280,height:720}, hasTouch:touch, isMobile:touch
  });
  ctx.setDefaultTimeout(9000);
  ctx.on('page', p=>p.on('pageerror', e=>{errors.push(e.name);console.error('pageerror',e.name);}));
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  return ctx;
}
async function login(ctx, role) {
  const res = await ctx.request.post('/login', {form:{username:'w0_'+role,password,next:'/practice'},maxRedirects:0});
  assert.equal(res.status(),302);
}
async function paper(p,s,free=false,classic=false) {
  const r = await p.goto(url(s,free));
  assert.equal(r.status(),200);
  await p.waitForSelector('#submitBtn',{state:'attached'});
  if (!classic) await p.waitForSelector('#spTop');
  else assert.equal(await p.locator('#spTop').count(),0);
}
async function focus(p,s) {
  if(s.id===1 && await p.locator('[data-reading-pane-button=questions]').first().isVisible())
    await p.locator('[data-reading-pane-button=questions]').first().click();
  await p.locator('#questionNav button').nth(s.id===1?5:1).click();
  await p.locator(s.selector).first().waitFor();
}
async function status(p,tone) {
  await p.waitForFunction(t=>document.querySelector('[data-practice-save-status]').dataset.tone===t,tone);
}
async function stored(p,s) {
  return p.evaluate(q=>JSON.parse(localStorage.getItem(paperResume.key)||'{}')[q] || '',s.q);
}
async function storage(ctx,s) {
  stage = 'quota '+s.kind;
  const blocked = await ctx.newPage();
  await blocked.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){
    throw new DOMException('Blocked','SecurityError');
  }}));
  await paper(blocked,s);
  assert.equal(await blocked.locator('#questionNav button').count(),s.total);
  assert.match(await blocked.innerText('#paperDelivery'),/存储不可用/);
  await blocked.close();
  const p = await ctx.newPage();
  await p.addInitScript(()=>{
    window.fail = true;
    const local = window.localStorage;
    Object.defineProperty(window,'localStorage',{get(){
      if (window.blockSite) throw new DOMException('Blocked','SecurityError');
      return local;
    }});
    const read = Storage.prototype.getItem;
    Storage.prototype.getItem = function(k) {
      if(window.denyRead && k.startsWith('paper-v2:')) throw new DOMException('Denied','SecurityError');
      return read.call(this,k);
    };
    const native = Storage.prototype.setItem;
    Storage.prototype.setItem = function(k,v) {
      if((window.fail && k.startsWith('paper-v2:')) || (window.noPending && k.endsWith(':pending'))) throw new DOMException('No space','QuotaExceededError');
      return native.call(this,k,v);
    };
  });
  await paper(p,s);
  await focus(p,s);
  const field=p.locator(s.selector).first();
  for(const value of ['first','second','third','site','clear']) {
    const prior=await stored(p,s);
    await p.evaluate(value=>{
      window.fail=value!=='clear';
      window.denyRead=value==='third';
      window.blockSite=value==='site';
      if (value==='clear') localStorage.clear();
    },value);
    await field.fill(value);
    await status(p,'error');
    assert.equal(await field.inputValue(),value);
    await p.evaluate(()=>{window.denyRead=false;window.blockSite=false;});
    assert.equal(await stored(p,s),value==='clear'?'':prior);
    await p.evaluate(()=>window.fail=false);
    await p.locator('[data-practice-save-retry]').click();
    await status(p,'saved');
    assert.equal(await stored(p,s),value);
  }
  await p.evaluate(()=>window.noPending=true);
  let writes=0;
  p.on('request',r=>{if (r.method()==='POST') writes++;});
  await p.click('#submitBtn');
  await p.click('#spConfirm');
  await p.waitForSelector('#paperDelivery');
  assert.match(await p.innerText('#paperDelivery'),/未能保存/);
  assert.equal(writes,0);
  await p.close();
  const fresh=await ctx.newPage();
  await paper(fresh,s);
  assert.equal(await fresh.locator(s.selector).first().inputValue(),'clear');
  await fresh.close();
}
async function delivery(ctx, staff, s, free) {
  const entry=free?'self':'assigned';
  stage = 'submit '+entry+' '+s.kind;
  const p=await ctx.newPage();
  await paper(p,s,free);
  await focus(p,s);
  const peer=await ctx.newPage();
  await paper(peer,s,free);
  let peerWrites=0;
  peer.on('request',r=>{if(r.method()==='POST')peerWrites++;});
  await p.locator(s.selector).first().fill('w3trial');
  await status(p,'saved');
  const different=peer.locator(s.id===1?'input[data-qid]:not([data-qid="1268"])':'input[data-id]:not([data-id="1072"])').first();
  await different.fill('peer');
  await peer.waitForSelector('#paperDelivery');
  assert.match(await peer.innerText('#paperDelivery'),/另一页/);
  assert.equal(await different.inputValue(),'peer');
  await status(peer,'error');
  await peer.getByRole('button',{name:'保留本页'}).click();
  await peer.click('#submitBtn');
  await peer.click('#spConfirm');
  await peer.waitForSelector('#paperDelivery');
  assert.match(await peer.innerText('#paperDelivery'),/另一页/);
  assert.equal(peerWrites,0);
  assert.equal(await stored(p,s),'w3trial');
  await peer.reload();
  assert.equal(await peer.locator(s.selector).first().inputValue(),'w3trial');
  const posts=[];
  let received;
  await p.route('**/submit', async r=>{
    posts.push(r.request().postDataJSON());
    if (posts.length===2) {
      const res=await r.fetch();
      assert.equal(res.status(),200);
      received=await res.json();
    }
    await r.abort('failed');
  });
  let firstLookup=true;
  await p.route('**/submission?*', r=>{
    if (firstLookup || received) {firstLookup=false;return r.abort('failed');}
    return r.continue();
  });
  await p.click('#submitBtn');
  await p.click('#spConfirm');
  await p.getByRole('button',{name:'核对回执'}).waitFor();
  await p.waitForTimeout(1100);
  assert.match(await p.innerText('#paperDelivery'),/交卷结果待确认/);
  await p.reload();
  await p.getByRole('button',{name:'重试本次交卷'}).waitFor();
  await p.waitForTimeout(1100);
  assert.match(await p.innerText('#paperDelivery'),/暂未查到/);
  assert.equal(posts.length,1);
  assert.equal(await stored(p,s),'w3trial');
  const poll = ()=>ctx.request.get(api(s)+'/submission?'+params(s,free)+'&round_id='+posts[0].round_id).then(r=>r.json());
  assert.equal((await poll()).received,false);
  await p.getByRole('button',{name:'重试本次交卷'}).click();
  await p.getByRole('button',{name:'核对回执'}).waitFor();
  await p.waitForTimeout(1100);
  assert.match(await p.innerText('#paperDelivery'),/交卷结果待确认/);
  assert.equal(posts.length,2);
  assert.ok(JSON.stringify(posts[0].answers)===JSON.stringify(posts[1].answers));
  assert.equal(posts[0].round_id,posts[1].round_id);
  assert.equal(posts[0].duration_seconds,posts[1].duration_seconds);
  assert.ok(received.attempt_id);
  assert.equal((await poll()).attempt_id,received.attempt_id);
  assert.ok(await p.evaluate(()=>!localStorage.getItem(paperResume.key.replace(/answers$/,'pending')).includes('token')));
  stage = 'recover '+entry+' '+s.kind;
  if(s.id===2) await control('classic');
  await p.close();
  const fresh=await ctx.newPage();
  let writes=0;
  fresh.on('request',r=>{if (r.method()==='POST') writes++;});
  await paper(fresh,s,free,s.id===2);
  await fresh.waitForSelector('body.result-mode');
  assert.equal(writes,0);
  assert.equal(await fresh.locator(s.selector).first().inputValue(),'w3trial');
  assert.equal(await fresh.locator('#paperDelivery').count(),0);
  await fresh.close();
  if(s.id===2) await control('trial');
  await different.fill('late');
  await status(peer,'error');
  assert.match(await peer.innerText('#paperDelivery'),/另一页/);
  await peer.close();
  assert.equal(peerWrites,0);
  const task=received.task.id;
  const history=await (await ctx.request.get('/api/practice/history/attempt/'+received.attempt_id)).json();
  assert.ok(history.review);
  assert.equal(history.submission.answers[s.q],'w3trial');
  const r=await staff.request.get('/api/staff/tasks/'+task+'/attempt-history');
  assert.equal(r.status(),200);
  const detail=await r.json();
  assert.equal(detail.task.source,entry);
  assert.equal(detail.task.scope_number,1);
  const attempts=detail.attempt_overview.attempts;
  assert.equal(attempts.length,1);
  const row=attempts[0];
  assert.deepEqual([row.correct_count,row.wrong_count,row.blank_count],[0,1,s.total-1]);
  return {entry,kind:s.kind,question:s.q,task,attempt:received.attempt_id,total:s.total,
    sends:posts.length,delivered:1,stalePeerWrites:peerWrites,reopenWrites:writes,restoredIn:s.id===2?'classic':'trial',
    staff:free?'assistant':'teacher',scope:detail.task.scope_label,wrong:row.wrong_count,blank:row.blank_count};
}
async function isolation(ctx) {
  stage='expiry';
  const s=specs[1];
  let p=await ctx.newPage();
  await paper(p,s);
  await focus(p,s);
  await p.locator(s.selector).first().fill('private');
  await status(p,'saved');
  await p.click('#spPlay');
  await p.waitForFunction(()=>document.querySelector('audio').currentTime>0.3);
  await ctx.clearCookies();
  await p.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await p.waitForURL(origin+'/practice');
  assert.equal(await p.locator('audio').count(),0);
  await login(ctx,'b');
  assert.equal((await ctx.request.get(url(s))).status(),403);
  assert.equal((await ctx.request.get('/api/practice/recent')).status(),403);
  await p.goBack();
  assert.equal(await p.locator(s.selector).count(),0);
  await p.close();
  await login(ctx,'a');
  p=await ctx.newPage();
  await paper(p,s);
  assert.equal(await p.locator(s.selector).first().inputValue(),'private');
  await control('classic');
  await p.reload();
  assert.equal(await p.locator('#spTop').count(),0);
  assert.equal(await p.locator(s.selector).first().inputValue(),'private');
  await control('trial');
  await p.reload();
  await p.waitForSelector('#spPlay');
  await control('revoke');
  await p.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await p.waitForURL(origin+'/practice');
  assert.equal((await ctx.request.get('/static/listening/ielts10_test1_s1.mp3',{headers:{Range:'bytes=0-15'}})).status(),403);
  await control('activate');
  await p.close();
  await login(ctx,'a');
}
async function flows() {
  const a=await context(), staff=await context();
  await login(a,'a');
  await login(staff,'t');
  for (const s of specs) await storage(a,s);
  await isolation(a);
  const rows=[];
  for(const free of [false,true]) {
    if(free) { await login(a,'d2'); await login(staff,'staff'); }
    for (const s of specs) rows.push(await delivery(a,staff,s,free));
  }
  return {engine:browser.version(),quota:'both subjects, initial, mid-edit, denied reads, blocked site, cleared storage, pending write failure',expiry:true,revocation:true,back:true,flows:rows};
}
async function run() {
  ({origin,password,mode,links}=JSON.parse(await next()));
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
  const result={};
  for (const engine of mode==='devices'?['Chrome','WebKit']:['Chrome']) {
    browser=engine==='Chrome'?await chromium.launch({channel:'chrome',args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']}):await webkit.launch();
    try {
      result[engine]=mode==='devices'?await devices():await flows();
    } finally {await browser.close();}
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify(mode==='devices'?result:result.Chrome));
}
run().catch(e=>{console.error(stage,e.name,String(e.message).replace(/http[^ ]+/g,'[local]').slice(0,200),e.stack.split('\n').filter(l=>l.includes('browser.cjs')).join(' '));process.exitCode=1;}).finally(()=>input.close());

async function devices() {
  const ctx=await context(true);
  const isChrome=browser.browserType().name()==='chromium';
  await login(ctx,'a');
  const rows=[];
  for(const s of specs) {
    const p=await ctx.newPage();
    const cdp=isChrome?await ctx.newCDPSession(p):null;
    await paper(p,s);
    const row={kind:s.kind,shapes:[]};
    for(const [width,height] of [[768,1024],[1024,768],[600,768],[414,720]]) {
      stage=s.kind+' '+width+'x'+height;
      await p.setViewportSize({width,height});
      if (width===600) {
        await p.tap('#spSize'); await p.tap('#spSize');
      }
      await focus(p,s);
      const target=p.locator(s.selector).first();
      await target.tap();
      await target.fill('test'+width);
      await status(p,'saved');
      assert.equal(await stored(p,s),'test'+width);
      const info=await p.evaluate(()=>({
        size:document.body.style.getPropertyValue('--sp-scale'),
        overflow:document.documentElement.scrollWidth-innerWidth,
        submit:document.querySelector('#submitBtn').getBoundingClientRect().right<=innerWidth+1
      }));
      assert.ok(info.submit && info.overflow<=1,JSON.stringify(info));
      row.shapes.push({width,height,...info});
    }
    stage=s.kind+' reduced viewport';
    const target=p.locator(s.selector).first();
    await target.focus();
    await p.setViewportSize({width:414,height:395});
    await p.keyboard.press('End');
    await p.keyboard.type('k');
    await status(p,'saved');
    assert.ok((await stored(p,s)).includes('k'));
    const visible=async()=>target.evaluate(el=>{
      const bar=s=>document.querySelector(s)?.getBoundingClientRect();
      const rect=el.getBoundingClientRect(), view=visualViewport;
      const high=Math.max((bar('#spPlayer')||bar('#spTop')).bottom,view.offsetTop);
      const low=Math.min(bar('#spBottom').top,view.offsetTop+view.height);
      const hit=document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2);
      return {visible:rect.top>=high-1&&rect.bottom<=low+1&&document.activeElement===el&&hit===el,
        first:Math.round(rect.top),last:Math.round(rect.bottom),high:Math.round(high),low:Math.round(low)};
    });
    row.keyboard=await visible();
    assert.ok(row.keyboard.visible,JSON.stringify(row.keyboard));
    await p.setViewportSize({width:768,height:1024});
    if (cdp) {
      await cdp.send('Emulation.setPageScaleFactor',{pageScaleFactor:1.25});
      await p.waitForFunction(()=>visualViewport.scale>=1.24);
      row.pinch=await p.evaluate(()=>visualViewport.scale);
      await cdp.send('Emulation.setPageScaleFactor',{pageScaleFactor:1});
    }
    stage=s.kind+' visibility';
    if(s.id===2) {
      await p.tap('#spPlay');
      await p.waitForFunction(()=>document.getElementById('audio').currentTime>0.6);
      row.audio=await p.evaluate(()=>document.querySelectorAll('audio').length);
      assert.equal(row.audio,1);
    }
    const elapsed=await p.evaluate(()=>{
      Object.defineProperty(document,'hidden',{configurable:true,value:true});
      document.dispatchEvent(new Event('visibilitychange'));
      return paperResume.elapsed();
    });
    await p.waitForTimeout(330);
    assert.ok(await p.evaluate(t=>paperResume.elapsed()===t && [...document.querySelectorAll('audio')].every(a=>a.paused),elapsed));
    await p.evaluate(()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));});
    await p.waitForFunction(t=>paperResume.elapsed()>t+90,elapsed);
    row.visibility='simulated, paused and resumed';
    await p.reload();
    await p.waitForSelector('#spTop');
    assert.ok((await target.inputValue()).includes('k'));
    if (s.id===2) await p.waitForFunction(()=>{const a=document.getElementById('audio');return a.paused&&a.currentTime>=0.5;});
    await p.close();
    rows.push(row);
  }
  return {version:browser.version(),rows};
}
