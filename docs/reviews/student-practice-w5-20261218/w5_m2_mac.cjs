// App-window verification only. Loaded into an archived W5 driver, never the product.
// QR frame bytes are piped in memory. The mobile SDK and transport are simulated.
async function m2(home) {
  const sleep=ms=>new Promise(done=>setTimeout(done,ms));
  const app = {manifestId: boot.origin+start};
  await state({enabled:false, users:'a'});
  await login('a');
  const admin = await ctx.newPage();
  await admin.goto(start);
  await desk(admin);
  assert.equal(new URL(admin.url()).pathname,'/practice');
  assert.equal(await admin.locator('#installLink').count(),0);
  log('OK: install off, ordinary flow');
  await state({enabled:true,users:'a'});
  await admin.goto(start);
  await desk(admin);
  await manifest(admin);
  const cdp = await ctx.newCDPSession(admin);
  const installed=async()=>{try{await cdp.send('PWA.getOsAppState',app);return true;}catch(e){
    if(/not installed|not found|no web app|unknown web-app manifest id/i.test(e.message))return false;
    throw e;
  }};
  assert.equal(await installed(),false);
  let submits=0;
  ctx.on('request',r=>{if(new URL(r.url()).pathname.endsWith('/submit') && r.method()==='POST') submits++;});
  try {
    await cdp.send('PWA.install', app);
    assert.equal(await installed(),true);
    log('OK: installed and registered');
    await sleep(1800);
    const extra=ctx.pages().filter(p=>p!==admin&&!p.isClosed()&&p.url().startsWith(boot.origin));
    for(const p of extra)await p.close();
    const countApps=dir=>fs.existsSync(dir)?fs.readdirSync(dir,{recursive:true}).filter(s=>s.endsWith('.app')).length:0;
    log('temporary native bundles',countApps(path.join(home,'Applications')));
    async function launch(n){
      const pages=new Set(ctx.pages());
      const opened=[];
      function observe(p){opened.push(p);p.on('close',()=>log('window closed',n));}
      ctx.on('page',observe);
      try{
        const request=await cdp.send('PWA.launch',app);
        log('launch acknowledged',n,!!request.targetId);
        for(let i=0;i<65;i++){
          await sleep(150);
          const possible=ctx.pages().filter(p=>!pages.has(p)&&!p.isClosed()&&p.url().startsWith(boot.origin));
          for(const p of possible){
            if(await p.locator('#username,#content[aria-busy=false]').count()){
              await sleep(350);
              if(p.isClosed())continue;
              log('window',n,'standalone',await standalone(p),'login',await p.locator('#username').isVisible());
              if(n<4){
                if(!await standalone(p)){
                  const host=await ctx.newCDPSession(p);
                  await host.send('PWA.openCurrentPageInApp',app);
                  await sleep(1300);
                  assert.ok(!p.isClosed());
                  await host.detach();
                }
                assert.ok(await standalone(p));
                log('OK: open in installed application',n);
              }
              return p;
            }
          }
        }
        throw Error('no stable app window, observed='+opened.length+' stillOpen='+opened.filter(p=>!p.isClosed()).length);
      }finally{ctx.off('page',observe);}
    }
    async function standalone(p){return p.evaluate(()=>matchMedia('(display-mode: standalone)').matches);}
    async function openDraft(p){
      const read=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
      await p.locator('[data-task-id]').first().click();
      assert.equal((await read).status(),200);
      const box=p.locator('input.answer-unit[data-kind=text]').first();
      await box.waitFor();
      await p.waitForFunction(()=>!document.querySelector('#taskCheckBanner').classList.contains('visible'));
      assert.ok(await standalone(p));
      log('OK: exercise remained in standalone');
      return box;
    }
    let win=await launch(1);
    await desk(win);
    assert.equal(await current(win),'one');
    assert.equal(await win.locator('#installLink').isVisible(),false);
    await win.evaluate(()=>{window.sentinel=91;});
    await ctx.setOffline(true);
    await win.locator('#connectionNote[data-weak]').waitFor();
    await ctx.setOffline(false);
    await win.getByText(/连接已恢复/).waitFor();
    assert.equal(await win.evaluate(()=>window.sentinel),91);
    log('OK: offline then online in installed app, no reload');
    await win.locator('[data-route=words]').click();
    await win.getByText('我的生词').waitFor();
    await win.getByText('island',{exact:true}).waitFor();
    assert.ok(await standalone(win));
    log('OK: saved word present');
    await win.locator('[data-route=mock]').click();
    const exam=win.getByRole('link',{name:/M2 synthetic exam/});
    await exam.waitFor();
    await exam.click();
    await win.locator('#cardPretest').waitFor();
    assert.ok(new URL(win.url()).pathname.startsWith('/exam/'));
    assert.ok(await standalone(win));
    log('OK: exam pre-test remained in standalone');
    await win.goBack();
    await win.locator('[data-route=home]').click();
    await desk(win);
    if(await standalone(win)){
      await m2Papers(win);
      await win.goto(start);
      await desk(win);
      assert.ok(await standalone(win));
    }
    let field=await openDraft(win);
    assert.equal(await field.inputValue(),'');
    await field.fill('synthetic-draft');
    await win.waitForTimeout(1500);
    await win.close();
    await state({users:'a',revision:'two'});
    win=await launch(2);
    await desk(win);
    assert.equal(await current(win),'two');
    field=await openDraft(win);
    assert.equal(await field.inputValue(),'synthetic-draft');
    assert.equal(submits,0);
    log('OK: same-profile app reopen, revision and draft; no submit');
    await win.close();
    win=await launch(3);
    await desk(win);
    await win.locator('a[aria-label="设置"]').click();
    await win.getByText('退出账号',{exact:true}).click();
    await win.locator('#username').waitFor();
    assert.ok(await standalone(win));
    log('OK: login in installed window');
    await win.locator('#qrLoginToggle').click();
    await win.locator('#qrLoginCode svg').waitFor();
    await mini(win,'cancel');
    await win.waitForFunction(()=>/已在手机上取消/.test(document.getElementById('qrLoginStatus').textContent));
    assert.equal(await win.locator('[data-task-id]').count(),0);
    await win.locator('#qrLoginRefresh').click();
    await win.waitForFunction(()=>document.getElementById('qrLoginStatus').textContent==='等待扫码…');
    await mini(win,'confirm');
    await win.waitForURL(u=>u.pathname===start);
    await desk(win);
    assert.ok(await standalone(win));
    log('OK: explicit logout, simulated mobile cancel -> refresh -> simulated confirm -> own desk');
    field=await openDraft(win);
    assert.equal(await field.inputValue(),'synthetic-draft');
    assert.equal(submits,0);
    await win.close();
    await state({users:'a',enabled:false});
    win=await launch(4);
    await desk(win);
    assert.equal(new URL(win.url()).pathname,'/practice');
    assert.equal(await win.locator('#installLink').count(),0);
    assert.equal(submits,0);
    await win.close();
    log('OK: disabled fallback');
  } finally {
    if(await installed())await cdp.send('PWA.uninstall',app);
    assert.equal(await installed(),false);
    await cdp.detach();
    log('OK: temporary app removed');
  }
  log('PASS: local installed application path only');
}
async function mini(page,action) {
  await page.locator('#qrLoginCode:not(.is-stale) svg').waitFor();
  await page.waitForFunction(()=>document.getElementById('qrLoginShort').textContent!=='----');
  const picture = await page.locator('#qrLoginCode').screenshot({type:'png'});
  const scan=await call({cmd:'decode',image:picture.toString('base64')});
  log('OK: decoder observation (macOS Vision, OpenCV)',scan.apple,scan.cv);
  assert.ok(scan.result && scan.result.startsWith('sp-qr-login:1:'),'QR pixels could not be decoded');
  const code=await page.locator('#qrLoginShort').textContent();
  assert.ok(code.length===4 && code!=='----');
  let definition;
  const origin=boot.origin+'/api';
  global.getApp=()=>({globalData:{baseUrl:origin,guestMode:false,token:''}});
  global.Page=spec=>{definition=spec;};
  let pending;
  const actions=[];
  global.wx={
    getStorageSync:()=>'',
    removeStorageSync:()=>{},
    showToast:()=>{},
    navigateBack:()=>{},
    reLaunch:()=>{},
    scanCode:o=>{assert.ok(o.onlyFromCamera); pending=o.success(scan);},
    request:async o=>{
      const op=o.url.split('/').pop();
      assert.ok(['scan','confirm','cancel'].includes(op));
      assert.ok(o.url===origin+'/practice/qr-login/'+op && o.method==='POST');
      actions.push(op);
      const result=await call({cmd:'mini',action:op,data:o.data});
      o.success(result);
    }
  };
  const target=require.resolve('../../..'+'/miniprogram/pages/student/qr-login/index.js');
  delete require.cache[target];
  require(target);
  const mobile={...definition,data:structuredClone(definition.data),
    setData(change){Object.assign(this.data,change);}};
  try {
    mobile.onLoad();
    await pending;
    assert.equal(mobile.data.phase,'confirm');
    assert.ok(mobile.data.shortCode===code,'device codes differ');
    await page.waitForFunction(()=>/已扫码/.test(document.getElementById('qrLoginStatus').textContent));
    assert.equal(await page.locator('[data-task-id]').count(),0);
    await mobile[action]();
    assert.equal(mobile.data.phase,action==='confirm'?'done':'cancelled');
    assert.deepEqual(actions,['scan',action]);
    log('OK: rendered QR pixels, matching codes, mini-program page',action);
  } finally {mobile.onUnload();}
}
async function m2Papers(page) {
  for (const [url, selector] of [
    ['/reading/test/ielts10_test1_reading?passage=1', 'input[data-qid="1268"]'],
    ['/listening/test/ielts10_test1?section=1', 'input[data-id="1072"]']
  ]) {
    await page.goto(url);
    assert.ok(await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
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

  log('PASS installed reading/listening offline and back, live timer, retained answer and submit confirmation');
}

async function controlProbe(home){
  const pathOnly='/m2-control/';
  const admin=await ctx.newPage();
  await admin.goto(pathOnly);
  await admin.locator('h1').waitFor();
  const app={manifestId:boot.origin+pathOnly};
  const cdp=await ctx.newCDPSession(admin);
  const {installabilityErrors}=await cdp.send('Page.getInstallabilityErrors');
  assert.equal(installabilityErrors.length,0);
  const parsed=await cdp.send('Page.getAppManifest');
  assert.equal(JSON.parse(parsed.data).id, pathOnly);
  await cdp.send('PWA.install',app);
  try {
    await cdp.send('PWA.getOsAppState',app);
    await new Promise(r=>setTimeout(r,1400));
    log('control registered');
    for(const mode of ['standalone','browser']){
      await cdp.send('PWA.changeAppUserSettings',{...app,displayMode:mode});
      const p=ctx.waitForEvent('page',{timeout:6500}).catch(()=>null);
      await cdp.send('PWA.launch',app);
      const w=await p;
      await new Promise(r=>setTimeout(r,2000));
      log('control',mode,'opened',!!w,'alive',!!(w&&!w.isClosed()));
      if(w&&!w.isClosed()){
        log('control page present',await w.locator('h1').count());
        await w.close();
      }
    }
  } finally{
    await cdp.send('PWA.uninstall',app);
    await cdp.detach();
    await admin.close();
    log('control removed');
  }
}

async function directProbe(home){
  await controlProbe(home);
  await state({users:'a'});
  await login('a');
  const p=await ctx.newPage();
  await p.goto(start);
  await desk(p);
  await manifest(p);
  const cdp=await ctx.newCDPSession(p);
  const target={manifestId:boot.origin+start};
  await cdp.send('PWA.install',target);
  try {
    await cdp.send('PWA.getOsAppState',target);
    await new Promise(r=>setTimeout(r,1800));
    await cdp.send('PWA.changeAppUserSettings',{...target,displayMode:'standalone'});
    const opened=ctx.waitForEvent('page',{timeout:6500}).catch(()=>null);
    await cdp.send('PWA.launch',target);
    const w=await opened;
    await new Promise(r=>setTimeout(r,3200));
    log('direct standalone opened',!!w,'alive',!!(w&&!w.isClosed()));
    assert.ok(w&&!w.isClosed());
    await desk(w);
    assert.ok(await w.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
    await w.close();
  } finally {
    await cdp.send('PWA.uninstall',target);
    await cdp.detach();
    log('direct temporary app removed');
  }
}
