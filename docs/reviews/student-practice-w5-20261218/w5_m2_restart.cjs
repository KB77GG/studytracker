// Called only from the archived M2 driver. Use the same private profile across
// Chrome exits. No cookie import, session restoration flags or new registrations.
async function coldInstalled(home){
  const app={manifestId:boot.origin+start};
  const sleep=ms=>new Promise(done=>setTimeout(done,ms));
  let cdp,submits=0;
  const attached=async()=> {
    try {await cdp.send('PWA.getOsAppState',app);return true;}
    catch(e){if(/not installed|not found|no web app|unknown web-app manifest id/i.test(e.message))return false;throw e;}
  };
  async function reset(registered=true){
    await ctx.close();
    ctx=await chromium.launchPersistentContext(path.join(home,'profile'),{
      channel:'chrome',args:['--no-default-browser-check','--no-first-run','--disable-background-networking',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'],
      env:{...process.env, HOME:home,CFFIXED_USER_HOME:home}, headless:false,
      baseURL:boot.origin,timezoneId:'Asia/Shanghai',viewport:null,timeout:18000
    });
    ctx.setDefaultTimeout(10500);
    await ctx.route('**/*',r=>new URL(r.request().url()).origin===boot.origin?r.continue():r.abort());
    observe();
    cdp=await ctx.newCDPSession(ctx.pages()[0] || await ctx.newPage());
    assert.equal(await attached(),registered);
    log('OK: restart, registered',registered);
  }
  function observe(){
    ctx.on('request',r=>{if(new URL(r.url()).pathname.endsWith('/submit')&&r.method()==='POST')submits++;});
  }
  const inApp=p=>p.evaluate(()=>matchMedia('(display-mode: standalone)').matches);
  async function open(n){
    const ready=ctx.waitForEvent('page');
    await cdp.send('PWA.launch',app);
    const win=await ready;
    if(n===3){
      await win.locator('body.sp-access').waitFor();
      assert.equal(new URL(win.url()).pathname,'/practice');
      assert.equal(await win.locator('[data-task-id],#installLink').count(),0);
      await win.getByRole('link',{name:'账号登录'}).click();
      log('OK: disabled and logged out, original account login link');
    }
    await win.locator('#username,#content[aria-busy=false]').first().waitFor();
    const auth=await win.locator('#username').isVisible();
    log('window cold',n,'requires login',auth,'standalone at launch',await inApp(win));
    if(auth){
      assert.equal(await win.locator('[data-task-id]').count(),0);
      if(n===1){
        await win.locator('#qrLoginToggle').click();
        await mini(win,'confirm');
        await win.waitForURL(u=>u.pathname===start);
      } else {
        await win.fill('#username','w4_a');
        await win.fill('#password',boot.password);
        await win.locator('button.primary').click();
      }
    }
    await desk(win);
    if(n===3){
      assert.equal(new URL(win.url()).pathname,'/practice');
      assert.equal(await win.locator('#installLink').count(),0);
      return win;
    }
    assert.equal(await current(win),n===0?'one':n===1?'two':'three');
    if(!await inApp(win)){
      const handle=await ctx.newCDPSession(win);
      await handle.send('PWA.openCurrentPageInApp',app);
      await sleep(1800);
      await handle.detach();
    }
    assert.ok(await inApp(win));
    assert.equal(await win.evaluate(async()=> (await navigator.serviceWorker.getRegistrations()).length),0);
    assert.equal(await win.evaluate(async()=> (await caches.keys()).length),0);
    const media=win.waitForResponse(r=>new URL(r.url()).pathname.endsWith('.mp3'));
    const read=win.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
    await win.locator('[data-task-id]').first().click();
    assert.equal((await read).status(),200);
    const box=win.locator('input.answer-unit[data-kind=text]').first();
    await box.waitFor();
    await win.waitForFunction(()=>!document.querySelector('#taskCheckBanner').classList.contains('visible'));
    const audioReply=await media;
    assert.ok([200,206].includes(audioReply.status()));
    assert.equal(new URL(audioReply.url()).origin,boot.origin);
    assert.match(audioReply.headers()['cache-control']||'',/private|no-store/);
    log('OK: local sound response',audioReply.status(),'private',/private|no-store/.test(audioReply.headers()['cache-control']||''));
    assert.equal(await box.inputValue(),n?'fixture-'+n:'');
    assert.ok(await inApp(win));
    if(n<2){
      await box.fill('fixture-'+(n+1));
      const sound=win.locator('audio#audio');
      await sound.evaluate(a=>{a.muted=true;return a.play();});
      await win.waitForFunction(()=>document.querySelector('audio#audio').currentTime>0.5);
      const total=await sound.evaluate(a=>a.duration);
      assert.ok(total>=11.9&&total<12.3);
      await ctx.setOffline(true);
      try{
        await win.waitForFunction(()=>document.querySelector('audio#audio').currentTime>1.6);
        assert.equal(await box.inputValue(),'fixture-'+(n+1));
      }finally{await ctx.setOffline(false);}
      await sound.evaluate(a=>{a.pause();a.currentTime=7;});
      await sound.evaluate(a=>a.play());
      await win.waitForFunction(()=>document.querySelector('audio#audio').currentTime>7.6);
      await sound.evaluate(a=>a.pause());
      log('OK: muted synthetic 12 s audio playback, buffered progress during offline, seek and resume',n);
    }
    assert.equal(submits,0);
    log('OK: revision, draft, standalone after open-in-app and no automatic submit',n);
    return win;
  }
  await state({users:'a',revision:'one'});
  await login('a');
  const admin=await ctx.newPage();
  await admin.goto(start);
  await desk(admin);
  await manifest(admin);
  observe();
  cdp=await ctx.newCDPSession(admin);
  assert.ok(!await attached());
  await cdp.send('PWA.install',app);
  try {
    await sleep(1400);
    assert.ok(await attached());
    let win=await open(0);
    await state({users:'a',revision:'two'});
    await reset();
    win=await open(1);
    await state({users:'a',revision:'three'});
    await reset();
    // No offline login or question package is expected. Check what an installed
    // launch actually shows with the app server unavailable before retrying.
    await call({cmd:'transport',down:true});
    const opened=ctx.waitForEvent('page');
    await cdp.send('PWA.launch',app);
    const disconnected=await opened;
    await sleep(1800);
    const offlineResult=await call({cmd:'transport',down:true});
    log('OK: offline test dropped loopback requests',offlineResult.dropped);
    assert.ok(offlineResult.dropped>0);
    assert.ok(!disconnected.isClosed());
    const observed=await disconnected.evaluate(()=>{
      const has=selector=>!!document.querySelector(selector);
      return {generic:has('#content'), browserMessage:has('#main-frame-error,.neterror,#offline-resources,.interstitial-wrapper'),
          tasks:has('[data-task-id]'), paper:has('input.answer-unit'),qr:has('#qrLoginCode'),desk:has('#content[aria-busy],#practiceAssignedTasks,[data-route="home"]'),
          localInput:document.body.innerText.includes('fixture-'),student:document.body.innerText.includes('合成学生')};
    });
    log('window offline indicators',JSON.stringify(observed));
    assert.ok(!observed.tasks&&!observed.paper&&!observed.qr&&!observed.desk&&!observed.localInput&&!observed.student);
    assert.ok(!observed.generic||observed.browserMessage);
    log('OK: simulated disconnected launch, no local task, answer or login QR; no automatic submit');
    await disconnected.close();
    await call({cmd:'transport',down:false});
    win=await open(2);
    await win.close();
    await state({users:'a',enabled:false});
    await reset();
    win=await open(3);
    await win.close();
    assert.equal(submits,0);
    log('OK: cold after feature off, ordinary student flow');
  }finally{
    if(await attached())await cdp.send('PWA.uninstall',app);
    assert.ok(!await attached());
    log('OK: removed from isolated profile');
  }
  await reset(false);
  await login('a');
  const normal=await ctx.newPage();
  await normal.goto('/practice');
  await desk(normal);
  assert.equal(await normal.locator('#installLink').count(),0);
  assert.equal(submits,0);
  log('PASS uninstalled after full restart, ordinary webpage still usable');
}
