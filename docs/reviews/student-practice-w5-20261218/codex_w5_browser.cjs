// Extra UI checks. Append to the private browser driver in a temporary archive only.
async function reviewInstall() {
  await state({});
  const results = {};
  function record(key, ok, ...args) {
    results[key] = !!ok;
    log('CHECK',key, !!ok, ...args);
  }
  const delay = ms => new Promise(resolve=>setTimeout(resolve,ms));
  async function pilot(path=start) {
    const page = await ctx.newPage();
    await login('a');
    await page.goto(path);
    await desk(page);
    return page;
  }
  // Observe a real "设置 → 退出账号" followed by an ordinary login.
  for (const path of [start, '/practice']) {
    const page = await pilot(path);
    await page.locator('a[aria-label="设置"]').click();
    await page.getByText('退出账号',{exact:true}).click();
    await page.locator('#username').waitFor();
    await page.waitForLoadState('domcontentloaded');
    const next = await page.locator('input[name=next]').evaluateAll(els=>els[0]?.value || '');
    const qr = await page.locator('#qrLoginToggle').isVisible();
    const back = path === start;
    record('logout_'+(back?'app':'ordinary'),back ? next===start && qr : !next && !qr,'QR',qr,'return-app',next===start);
    await page.fill('#username','w4_b');
    await page.fill('#password',boot.password);
    await Promise.all([page.waitForURL(url=>url.pathname!=='/login'),page.locator('button.primary').click()]);
    const actual = new URL(page.url()).pathname;
    record('reentry_'+(back?'app':'ordinary'),actual===(back?start:'/student/today'),actual);
    if (actual===start) await desk(page,'乙');
    await page.close();
  }
  // The login screen must retain its QR option when the web form redisplays a validation error.
  await ctx.clearCookies();
  const form = await ctx.newPage();
  await form.goto(start);
  assert.ok(await form.locator('#qrLoginToggle').isVisible());
  await form.fill('#username','w4_a');
  await form.fill('#password','local-form-validation-example');
  await form.locator('button.primary').click();
  await form.locator('.auth-entry__error').waitFor();
  await form.waitForLoadState('domcontentloaded');
  record('retry_qr',await form.locator('#qrLoginToggle').isVisible());
  await form.close();
  for (const slow of ['identity','manifest']) {
    const page = await pilot();
    await login('b');
    await page.route(slow==='identity'?'**/api/practice/identity':'**/manifest.webmanifest',async r=>{
      if (slow==='identity'||r.request().method()==='HEAD') await delay(450);
      await r.continue().catch(()=>{});
    });
    let starts=0;
    page.on('request',r=>{if(r.isNavigationRequest() && new URL(r.url()).pathname===start) starts++;});
    await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    await page.waitForFunction(()=>document.querySelector('h1')?.textContent.includes('合成学生乙'));
    await desk(page,'乙');
    await delay(520);
    const url = new URL(page.url()).pathname;
    record('slow_'+slow,url===start && starts===1 && !await page.locator('[data-task-id]').count(),url,starts);
    await page.close();
  }
  for(const path of ['/practice',start]){
    const page = await ctx.newPage();
    await login('a');
    let release;
    const hold = new Promise(resolve=>{release=resolve;});
    await page.route('**/practice_install.js*',async r=>{await hold; await r.continue().catch(()=>{});});
    const hit = page.waitForRequest('**/practice_install.js*');
    await page.goto(path,{waitUntil:'commit'});
    await hit;
    await delay(2300);
    const rendered = await page.evaluate(()=>!!document.querySelector('#content[aria-busy=false] [data-task-id]'));
    record('slow_script_'+(path===start?'app':'ordinary'),rendered);
    release();
    await desk(page);
    await page.close();
  }
  for (const path of ['/practice', start]) {
    const page = await ctx.newPage();
    let release;
    const hold = new Promise(resolve=>{release=resolve;});
    await page.route('**/practice_install.css*',async route=>{
      await hold;
      await route.continue().catch(()=>{});
    });
    try {
      await page.goto(path,{waitUntil:'commit'});
      await delay(2400);
      const visible = await page.evaluate(()=> {
        const task = document.querySelector('#content[aria-busy=false] [data-task-id]');
        return Boolean(task?.getClientRects().length) && !document.querySelector('dialog[open]');
      });
      record('slow_style_'+(path===start?'app':'ordinary'),visible);
    } finally {release();}
    await desk(page);
    await page.close();
  }
  const page = await ctx.newPage();
  await login('a');
  let release;
  const hold = new Promise(resolve=>{release=resolve;});
  await page.route('**/api/practice/tasks',async r=>{await hold; await r.continue().catch(()=>{});});
  await page.goto(start);
  await page.locator('#connectionNote[data-weak]').waitFor();
  const probe = page.waitForResponse(r=>r.request().method()==='HEAD' && r.url().includes('manifest.'));
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await probe;
  await delay(200);
  const banner = await page.locator('#connectionNote').textContent();
  record('desk_pending', !banner.includes('已恢复') && await page.locator('#connectionNote[data-weak]').count()>0,banner);
  release();
  await desk(page);
  await page.close();
  log('SUMMARY',boot.browser,JSON.stringify(results));
  assert.deepEqual(Object.keys(results).filter(k=>!results[k]),[]);
}

// The existing driver launches Chrome with --app and an isolated macOS profile.
// This checks the window itself, separately from installation via the browser.
async function reviewWindow(page) {
  await page.locator('[data-route=words]').click();
  await page.getByText('我的生词').waitFor();
  await page.locator('[data-route=mock]').click();
  await page.getByText('暂无雅思模考场次').waitFor();
  await page.locator('[data-route=home]').click();
  await desk(page);
  const ack=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
  await page.locator('[data-task-id]').first().click();
  assert.equal((await ack).status(),200);
  const input = page.locator('input.answer-unit[data-kind=text]').first();
  await input.waitFor();
  await page.waitForFunction(()=>!document.querySelector('#taskCheckBanner').classList.contains('visible'));
  await input.fill('local');
  await page.goBack();
  await desk(page);
  const roundTrip=async name=>{
    assert.equal(new URL(page.url()).pathname,start);
    assert.ok(await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
    assert.ok(await page.locator('#installLink').isHidden());
    await page.locator('a[aria-label="设置"]').click();
    await page.getByText('退出账号',{exact:true}).click();
    await page.locator('#username').waitFor();
    await page.waitForLoadState('domcontentloaded');
    await page.locator('#qrLoginToggle').waitFor();
    if(name==='b'){
      await page.fill('#username','w4_b');
      await page.fill('#password',boot.password);
      await page.locator('button.primary').click();
      await desk(page,'乙');
      assert.equal(await page.locator('[data-task-id]').count(),0);
    }else{
      await page.locator('#qrLoginToggle').click();
      await page.locator('#qrLoginCode svg').waitFor();
      for (const action of ['scan','confirm']) {
        assert.equal((await call({cmd:'phone',user:'a',action})).status,200);
      }
      await page.waitForURL(url=>url.pathname===start);
      await desk(page);
    }
    assert.equal(new URL(page.url()).pathname,start);
    assert.ok(await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
  };
  await roundTrip('b');
  await roundTrip('a');
  await page.locator('[data-task-id]').first().click();
  await input.waitFor();
  await page.waitForFunction(()=>!document.querySelector('#taskCheckBanner').classList.contains('visible'));
  assert.equal(await input.inputValue(),'local');
  log('PASS standalone lesson, words, exam, logout, change via password, QR return, original draft');
}
