const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {origin,out,answers,viewport,password}=JSON.parse(fs.readFileSync(0,'utf8'));
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
const [width,height]=viewport.split('x').map(Number);
const tablet=width<=1024;
const errors=[];
let browser;
async function run(){
  browser=tablet? await webkit.launch() : await chromium.launch({channel:'chrome',
    args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']});
  const ctx=await browser.newContext({viewport:{width,height},isMobile:tablet,hasTouch:tablet,baseURL:origin,
    timezoneId:'Asia/Shanghai',serviceWorkers:'block'});
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  ctx.setDefaultTimeout(7000);
  const p=await ctx.newPage();
  p.on('pageerror',e=>{console.error(e.name,e.message.slice(0,90));errors.push(e.name);});
  const act=selector=>tablet?p.locator(selector).first().tap():p.locator(selector).first().click();
  const logs={viewport,engine:(tablet?'WebKit ':'Chrome ')+browser.version(),screens:[]};
  const dir=out+'/'+viewport;
  fs.mkdirSync(dir,{recursive:true});
  async function shot(name){
    await p.waitForTimeout(480);
    const state=await p.evaluate(()=>{
      const rect=s=>{const r=document.querySelector(s)?.getBoundingClientRect();return r?[r.x,r.y,r.width,r.height].map(Math.round):null;};
      return {overflow:document.documentElement.scrollWidth-innerWidth,top:rect('#spTop'),bottom:rect('#spBottom'),
        panel:rect('#passagePanel'),current:rect('.q-chip.is-current')};
    });
    console.log(name,state.overflow);
    logs.screens.push({name,...state});
    await p.screenshot({path:dir+'/'+name+'.png',animations:'disabled'});
    assert.equal(state.overflow,0);
  }
  await p.goto('/w0');
  await act('form button');
  await p.waitForSelector('.sp-hero');
  assert.match(await p.innerText('.sp-hero'),/Stepwells/);
  const originalTask = await p.getAttribute('.sp-hero a', 'href');
  async function campus(id) {
    const photo = p.locator('.sp-campus[data-campus="'+id+'"] img');
    await photo.waitFor({state:'visible'});
    await photo.evaluate(img=>img.decode());
    assert.ok(await photo.evaluate(img=>img.naturalWidth>0));
    assert.equal(await p.getAttribute('.sp-hero a','href'),originalTask);
    assert.match(await p.innerText('.sp-hero a'),/继续第 6 题/);
    const tag = await p.locator('.sp-campus figcaption').boundingBox();
    const cta = await p.locator('.sp-hero a').boundingBox();
    assert.ok(tag.x >= cta.x+cta.width || tag.y >= cta.y+cta.height);
  }
  await campus('cam');
  await shot('01-home');
  for (const id of ['radcliffe','hoover','kings','cam']) {
    await act('.sp-campus [data-step="1"]');
    await campus(id);
    if (viewport === '1585x992') {
      await p.locator('.sp-hero').screenshot({path:dir+'/campus-'+id+'.png'});
    }
  }
  await act('.sp-campus [data-step="-1"]');
  await campus('kings');
  await p.reload();
  await campus('kings');
  await act('.sp-campus [data-step="1"]');
  await campus('cam');
  await act('[data-route=library]');
  await p.waitForSelector('.sp-unit a');
  await shot('02-library');
  assert.match(await p.innerText('.sp-book'),/剑雅真题/);
  await act('[data-test="2"]');
  const repeat=p.locator('.sp-unit').first();
  assert.match(await repeat.innerText(),/未开始/);
  assert.equal(await repeat.locator('a').innerText(),'开始');
  assert.match(await repeat.locator('a').getAttribute('href'),/task_id=/);
  logs.freshAssignment=true;
  await p.fill('#search','剑10 T1 P1');
  assert.match(await p.innerText('.sp-list'),/Stepwells/);
  await p.fill('#search','Stepwells');
  await act('.sp-unit a');
  await p.waitForSelector('#spTop');
  const chips=p.locator('#questionNav button');
  assert.equal(await chips.count(),13);
  assert.equal((await p.innerText('.q-chip.is-current')).trim(),'6');
  await chips.nth(5).click();
  await p.waitForTimeout(450);
  await shot('03-reading');
  await act('#submitBtn');
  assert.match(await p.innerText('#spCheck h2'),/8 题未答/);
  assert.equal(await p.evaluate(()=>document.activeElement.textContent),'返回检查');
  await p.keyboard.press('Enter');
  await p.waitForSelector('#spCheck',{state:'detached'});
  assert.equal(await p.locator('.sp-card').count(),0);
  for(const [id,value] of Object.entries(answers).slice(5)){
    const target=p.locator('input[data-qid="'+id+'"]');
    await target.first().fill(value);
  }
  await chips.nth(5).click();
  const submission=p.waitForResponse(r=>r.url().endsWith('/submit'));
  await act('#submitBtn');
  const receipt=await (await submission).json();
  logs.reading=[receipt.result.correct,receipt.result.total,receipt.result.wrong_numbers.length];
  assert.deepEqual(logs.reading,[10,13,3]);
  await p.waitForSelector('.sp-card');
  await act('#spReview [data-mode=wrong]');
  await chips.nth(5).click();
  await p.waitForSelector('mark.sp-proof');
  assert.match(await p.innerText('#spPosition'),/2 \/ 3/);
  await shot('05-review');
  await act('#spBookmark');
  await p.waitForSelector('#spReview [data-mode=saved]');
  assert.equal(await p.getAttribute('#spBookmark','aria-pressed'),'true');
  await act('#spReview [data-mode=saved]');
  await p.waitForFunction(()=>document.querySelector('#spPosition').textContent.includes('收藏 1 / 1'));
  await act('#spReview [data-mode=wrong]');
  await p.waitForFunction(()=>document.querySelector('#spPosition').textContent.includes('错题 2 / 3'));
  await act('#spWord');
  await p.waitForFunction(()=>document.querySelector('#spWord').textContent.includes('已加入'));
  await act('#nextQuestion');
  await p.waitForFunction(()=>document.querySelector('.q-chip.is-current').textContent.trim()==='11');
  await act('[data-practice-back]');
  await p.waitForSelector('.sp-list');
  assert.equal(await p.inputValue('#search'),'Stepwells');
  await act('[data-route=home]');
  await act('.practice-task[href*="/listening/test/"]');
  await p.waitForSelector('#spPlay');
  await p.fill('input[data-id="1071"]','Ardleigh');
  await p.locator('#audio').evaluate(a=>a.currentTime=134);
  await act('#spPlay');
  await p.waitForFunction(()=>document.querySelector('#audio').currentTime>134.6);
  await act('input[data-id="1072"]');
  await shot('04-listening');
  logs.fields=await p.evaluate(()=>[...document.querySelectorAll('input.answer-unit')].slice(0,2).map(field=>{
    const r=el=>Math.round(el.getBoundingClientRect().width);
    return [r(field),r(field.parentElement),r(field.parentElement.parentElement)];
  }));
  console.log('fields',logs.fields);
  await act('#spPlay');
  assert.equal(await p.locator('#spPlayer .sp-wave').count(),1);
  assert.ok(await p.locator('#submitBtn').evaluate(el=>el.offsetWidth<165));
  assert.equal(await p.locator('#resetBtn').isVisible(),false);
  await act('#submitBtn');
  await p.waitForSelector('#spConfirm');
  assert.match(await p.innerText('#spCheck h2'),/9 题未答/);
  await act('#spConfirm');
  await p.waitForSelector('#spEvidence button');
  await act('#spEvidence button');
  await p.waitForTimeout(600);
  logs.clip=await p.locator('#audio').evaluate(a=>({playing:!a.paused,t:Math.floor(a.currentTime)}));
  assert.ok(logs.clip.playing);
  await p.goto('/practice#words');
  await p.waitForSelector('.sp-panel p strong');
  assert.match(await p.innerText('.sp-panel'),/pavilions/i);
  await act('[data-route=mock]');
  await p.waitForSelector('.sp-panel a[href="/toefl/mock"]');
  if (width===1585) {
    await p.goto('/logout');
    await p.goto('/login?next=/practice');
    await p.fill('#username','w0_d2');
    await p.fill('#password',password);
    await act('button[type=submit]');
    await p.waitForSelector('.sp-hero');
    logs.whole=[];
    for (const [subject,selector] of [['reading','input[data-qid="1268"]'],['listening','input[data-id="1072"]']]) {
      await p.goto('/'+subject+'/tests');
      await act('.sp-list h2 a');
      await p.waitForSelector('#spTop');
      assert.equal(await p.locator('#questionNav .q-chip').count(),40);
      await p.fill(selector,'sample');
      await act('[data-practice-back]');
      if (await p.isVisible('[data-practice-exit-confirm]')) await act('[data-practice-exit-confirm]');
      await p.waitForSelector('.sp-unit');
      await act('[data-route=home]');
      await p.waitForSelector('.sp-hero');
      assert.match(await p.innerText('.sp-hero'),/整套/);
      await act('.sp-hero a');
      await p.waitForSelector('#spTop');
      assert.ok(new URL(p.url()).pathname.startsWith('/'+subject+'/test/'));
      assert.ok(!/([?&])(passage|section)=/.test(p.url()));
      assert.equal(await p.inputValue(selector),'sample');
      logs.whole.push(subject);
    }
    await p.goto('/reading/test/ielts10_test1_reading?passage=1');
    await p.fill('input[data-qid="1268"]','free');
    await act('[data-practice-back]');
    if (await p.isVisible('[data-practice-exit-confirm]')) await act('[data-practice-exit-confirm]');
    await p.waitForURL(url=>!url.pathname.includes('/test/'));
    await p.goto('/reading/tests');
    await p.waitForSelector('.sp-unit');
    assert.match(await p.locator('.sp-unit').first().innerText(),/继续/);
    logs.free=true;
  }
  assert.deepEqual(errors,[]);
  fs.writeFileSync(dir+'/checks.json',JSON.stringify(logs,null,2)+'\n');
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0].replace(/http\S+/g,'[url]'));console.error(e.stack.split('\n').filter(x=>x.includes('browser.cjs:')).join('\n'));process.exitCode=1;}).finally(async()=>{await browser?.close();});
