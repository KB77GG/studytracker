'use strict';
// Offline browser -> stdio -> Flask test client. No loopback listener.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {allowRequest} = require('../src/main/policy.ts');
const {CHROME,HOME,P,TREE,TMPDIR,T25} = process.env;
const origin = 'https://127.0.0.1:19472';
const paper = '/practice/desktop/listening/8/ielts18_test3/2';
const mode = process.argv[2] || 'short';
assert(['short','lost','resend','manual','long','timeout'].includes(mode));
const long = ['long','timeout'].includes(mode);
const flags = ['--headless','--mute-audio','--disable-audio-input','--disable-audio-output',
  '--disable-background-networking','--disable-sync','--no-first-run','--enable-automation',
  '--remote-debugging-pipe','--user-data-dir=' + path.join(HOME,'profile')];
assert.equal(path.resolve(__dirname,'../..'),TREE);
assert.equal(path.dirname(HOME),TMPDIR);
assert.equal(fs.realpathSync(HOME),HOME);
assert(HOME.startsWith(T25+'/work/tmp/run.'));
assert.equal(fs.statSync(HOME).mode & 0o777,0o700);
assert.equal(createHash('sha256').update(fs.readFileSync(CHROME)).digest('hex'),
  '11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3');

function bridge() {
  const child = spawn(P,['-IB',path.join(__dirname,'bridge.py'),long?'long':mode],
    {stdio:['pipe','pipe','inherit'],cwd:TREE});
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const done = new Promise(resolve=>child.once('exit',resolve));
  let tail = Promise.resolve();
  return {
    ask(packet) {
      const next = tail.then(async()=>{
        child.stdin.write(JSON.stringify(packet)+'\n');
        const record = await lines.next();
        assert(!record.done,'in-process fixture exited');
        return JSON.parse(record.value);
      });
      tail = next;
      return next;
    },
    async close() { child.stdin.end(); assert.equal(await done,0); }
  };
}

async function run(browser,desk) {
  const page = await browser.newPage({offline:true,permissions:[],serviceWorkers:'block',
    acceptDownloads:false,viewport:{width:1280,height:820}});
  page.setDefaultTimeout(5500);
  const errors=[], receipts=[], sent=[], media=new Set(), held=[];
  let hold=false, recovered=false, reopened=false;
  page.on('pageerror',e=>{ errors.push(e.message); console.error(e.message); });
  await page.route('**/*',async route=>{
    const req=route.request(), url=new URL(req.url()), key=url.pathname;
    const type=({document:'mainFrame',fetch:'xhr'})[req.resourceType()] || req.resourceType();
    try {
      assert(allowRequest(origin,req.url(),req.method(),type),'denied '+key);
      if (key.startsWith('/static/')) return await route.fulfill({path:path.join(TREE,key)});
      if (key===paper+'/submit') {
        const body=req.postDataJSON();
        assert(!('answer_clips' in body));
        assert.equal(body.answers.q12,'pier');
        sent.push(body);
        if (mode==='resend' && sent.length===1) return await route.abort();
      }
      const packet={url:key+url.search,method:req.method(),body:req.postData(),headers:req.headers()};
      const result=await desk.ask(packet);
      const body=Buffer.from(result.body,'base64');
      assert([200,206].includes(result.status),key+' '+result.status);
      if (key===paper) {
        assert(!/answer_clips|row_index|harbour|Monday|synthetic-timing/.test(body.toString()));
      } else if (type==='media') {
        media.add(key);
        if (long) assert.equal(result.headers['x-studytracker-audio'],'indexed-mp4');
        if (hold) { held.push(()=>route.fulfill({...result,body})); return; }
      } else if (key!== '/api/practice/identity') {
        const data=JSON.parse(body);
        if (data.submission) {
          const snapshot = [data.attempt_id,data.material_version,data.submission,data.review,data.answer_clips];
          if (receipts.length) assert.deepEqual(snapshot,receipts[0]);
          receipts.push(snapshot);
          if (mode==='lost' && key===paper+'/submit') return await route.abort();
          if (url.searchParams.has('round_id')) recovered=true;
          if (packet.headers['x-practice-receipt']===String(data.attempt_id)) reopened=true;
        } else assert(!data.answer_clips && !data.review);
      }
      await route.fulfill({...result,body});
    } catch(e) { console.error(e.message); errors.push(key); await route.abort().catch(()=>{}); }
  });
  const click=sel=>page.click(sel);
  const lr=key=>'[data-lr='+key+']';
  const press=key=>click(lr(key));
  const wait=(condition,arg)=>page.waitForFunction(condition,arg);
  const settled=time=>wait(t=>audio.paused && audio.readyState>=2 && !audio.seeking &&
    Math.abs(audio.currentTime-t)<.035,time);
  const select=async id=>{
    await click('.q-chip[data-id='+id+']');
    await wait(id=>currentQuestionId===id && audio.paused &&
      document.querySelector('.sp-card h2')?.textContent.includes('第 '+id.slice(1)+' 题') &&
      document.querySelector('[data-lr=open]:enabled'),id);
  };
  await page.goto(origin+paper);
  const cdp=await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.overrideNetworkState',{offline:true,latency:0,downloadThroughput:-1,uploadThroughput:-1});
  await wait(()=>audio.readyState>=2 && !navigator.onLine);
  assert.equal(await page.locator(lr('open')).count(),0);
  await page.fill('.answer-input[data-id=q11]','Tuesday');
  await page.fill('.answer-input[data-id=q12]','pier');
  for (const value of ['A','B']) await page.check('input[type=checkbox][value='+value+']');
  await click('#submitBtn');
  await click('#spConfirm');
  if (mode==='resend') await click('#paperDelivery button:text("重试本次交卷")');
  await page.waitForSelector('#spReview > nav');
  assert.equal(sent.length,mode==='resend'?2:1);
  if (sent.length===2) assert.deepEqual(sent[0],sent[1]);
  if (mode==='lost') assert(recovered);
  await select('q12');
  assert.match(await page.textContent('.sp-answers'),/pier.*harbour/s);
  const label = mode==='manual'?'手动选段精听':'答案句精听';
  assert.equal(await page.innerText(lr('open')),label);
  if (mode!=='manual') {
    await press('open');
    await settled(long?30.1:4.8);
    await press('reveal');
    assert.deepEqual(await page.locator('.dl-attempt dd').allTextContents(),['pier','harbour']);
    await press('close');
  }
  await page.reload();
  await page.waitForSelector('#spReview > nav');
  await select('q12');
  assert(reopened && receipts.length>=2);
  assert.equal(await page.innerText(lr('open')),label);
  assert.equal(await desk.ask('count'),1);
  assert.equal(await page.locator('audio').count(),1);
  if (mode==='manual') {
    assert.equal(receipts[0][4],undefined);
    assert.equal(await page.locator('.dl-proof').count(),0);
    await manual(page);
  } else {
    assert.deepEqual(Object.keys(receipts[0][4]).sort(),['q11','q12','q13','q14']);
    assert.match(await page.innerText('.dl-proof'),/Board the free shuttle/);
    await click('.dl-locate');
    await page.evaluate(()=>{audio.currentTime=9.3; audio.volume=.65; audio.muted=true; audio.playbackRate=1.25;});
    await settled(9.3);
    if (mode==='timeout') {
      await select('q11');
      hold=true;
      await press('open');
      await press('play');
      await page.waitForFunction(()=>audio.paused && !audio.hasAttribute('src') &&
        !document.querySelector('#spRetry').hidden,null,{timeout:11000});
      assert(held.length);
      hold=false;
      for (const send of held) await send();
      await page.waitForTimeout(200);
      assert(await page.evaluate(()=>audio.paused && audio.readyState===0));
      await press('close');
      await click('#spRetry');
      await settled(9.3);
      assert.equal(await page.evaluate(()=>audio.src),origin+paper+'/audio/'+receipts[0][1]);
      assert.equal(await page.innerText(lr('open')),label);
    } else {
      await press('open');
      await settled(long?30.1:4.8);
      await compare(page);
      await page.keyboard.press('Escape');
      await settled(9.3);
      assert(await page.evaluate(()=>audio.muted && audio.volume===.65 && audio.playbackRate===1.25));
      await select('q11');
      await press('open');
      await settled(long?15.1:0);
      assert.equal(await page.inputValue(lr('input')),'');
      await press('play');
      await wait(()=>!audio.paused);
      // Force a navigation while the dialog owns focus to exercise late event disposal.
      await page.evaluate(()=>document.querySelector('.q-chip[data-id=q12]').click());
      await wait(()=>audio.paused && currentQuestionId==='q12' && !document.querySelector('.dl-study'));
      await page.waitForTimeout(200);
      assert(await page.evaluate(()=>audio.paused));
      await press('open');
      await settled(long?30.1:4.8);
      await press('close');
      await select('q13');
      assert.equal(await page.innerText(lr('open')),'答案句精听');
      assert.equal(await page.locator('.dl-proof').count(),1);
      if (long) assert.equal(media.size,2);
    }
  }
  assert.equal(await desk.ask('count'),1);
  assert.deepEqual(errors,[]);
  console.log(mode,'PASS',browser.version(),sent.length,'send(s)',receipts.length,'receipt(s)',media.size,'media URL(s)');
}

async function compare(page) {
  const click=key=>page.click('[data-lr='+key+']');
  assert(await page.isHidden('#dlAnswer'));
  await page.selectOption('[data-lr=rate]','2');
  await page.evaluate(()=>{
    window.starts=0;
    audio.addEventListener('playing',()=>window.starts++);
  });
  await click('loop');
  await click('play');
  await page.waitForFunction(()=>window.starts>=2 && !audio.paused);
  await click('play');
  await page.waitForFunction(()=>audio.paused);
  await page.fill('#dlInput','Board the cheap shuttle at the pier.');
  await click('check');
  assert.deepEqual(await page.locator('#dlAnswer p mark').allTextContents(),['free','harbour','cheap','pier']);
  assert.deepEqual(await page.locator('.dl-attempt dd').allTextContents(),['pier','harbour']);
  assert.equal(await page.inputValue('#dlInput'),'Board the cheap shuttle at the pier.');
  assert.equal(await page.inputValue('.answer-input[data-id=q12]'),'pier');
  assert(!await page.evaluate(()=>[JSON.stringify(localStorage),JSON.stringify(sessionStorage)]
    .some(s=>/cheap shuttle|answer_clips|row_index/.test(s))));
  assert.equal(await page.locator('audio').count(),1);
  if (mode==='short') {
    for (const width of [1280,768,390]) {
      await page.setViewportSize({width,height:820});
      assert(await page.evaluate(()=>['.dl-study','#dlAnswer','.dl-attempt'].every(s=>{
        const el=document.querySelector(s);
        return el.scrollWidth<=el.clientWidth+1;
      })));
      await page.screenshot({path:path.join(HOME,'review-'+width+'.png')});
    }
    await page.setViewportSize({width:1280,height:820});
  }
}

async function manual(page) {
  const click=key=>page.click('[data-lr='+key+']');
  await click('open');
  assert.equal(await page.locator('[data-lr=check]').count(),0);
  await click('a');
  await page.evaluate(()=>{
    const seek=document.querySelector('[data-lr=seek]');
    seek.value=2;
    seek.dispatchEvent(new Event('input'));
  });
  await click('b');
  await click('play');
  await page.waitForFunction(()=>!audio.paused);
  await click('reveal');
  assert.match(await page.innerText('#dlAnswer'),/Monday.*harbour.*guide/s);
  await click('close');
  await page.waitForFunction(()=>audio.paused);
}

(async()=>{
  const env={HOME,TMPDIR:HOME,CFFIXED_USER_HOME:HOME,LANG:'en_US.UTF-8',PATH:'/usr/bin:/bin:/usr/sbin:/sbin'};
  const browser=await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:flags,ignoreDefaultArgs:true,env,timeout:12000});
  const desk=bridge();
  try {
    const cdp=await browser.newBrowserCDPSession();
    const {arguments:args}=await cdp.send('Browser.getBrowserCommandLine');
    assert(flags.every(f=>args.includes(f)));
    assert(!args.some(a=>/no-sandbox|disable-.*sandbox|disable-web-security|remote-debugging-port/.test(a)));
    await run(browser,desk);
  } finally { await browser.close(); await desk.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
