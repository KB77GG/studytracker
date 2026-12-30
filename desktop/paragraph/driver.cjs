'use strict';
// Each run uses a new local Flask test host. Only the runner can send controls.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,D30,T30,HOME,CHROME,TMPDIR} = process.env;
assert.equal(D30,path.resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T30 + '/work/tmp/paragraph.'));
assert.equal(fs.realpathSync(HOME),path.join(TMPDIR,'home'));
assert.equal(fs.statSync(HOME).mode & 0o777,0o700);

const allowed = {
  GET:['/', '/reader.js', '/reader.css', '/shelf.js', '/shelf.css','/catalog?scope=free','/catalog?scope=task'],
  POST:['/study','/check','/change','/saved','/review','/return']
};
const sizes = [[320,600],[390,560],[820,800],[1024,700],[1280,780],[1440,960]];
const island = 'ielts12_test5_p1';
const line = n => '.line[data-index="'+(n-1)+'"]';
const selected = n => line(n)+'[aria-current=true]';
const jump = label => '#paragraphs button[data-label="'+label+'"]';

async function run(browser,lang,scenario) {
  const child = spawn(P,['-IB',path.join(__dirname,'bridge.py')],{stdio:['pipe','pipe','inherit']});
  const stream = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const closed = new Promise(done=>child.once('exit',done));
  let pending = Promise.resolve();
  function send(packet) {
    pending = pending.then(async()=>{
      child.stdin.write(JSON.stringify(packet)+'\n');
      const reply = await stream.next();
      assert(!reply.done);
      return JSON.parse(reply.value);
    });
    return pending;
  }
  const host = async(control,...args)=>assert.deepEqual(await send({control,args}),{ok:true});
  const origin = 'https://'+lang+'.paragraph.invalid';
  const errors = [], changes=[];
  const context = await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:390,height:560}});
  const page = await context.newPage();
  page.on('pageerror',e=>errors.push(String(e)));
  page.setDefaultTimeout(4000);
  let intercept;
  await context.route('**/*',async route=>{
    try {
      const request=route.request(), url=new URL(request.url());
      const method=request.method(), target=url.pathname+url.search;
      assert.equal(url.origin,origin);
      assert(allowed[method]?.includes(target));
      assert(!request.headers().authorization && !request.headers().cookie);
      const body=request.postDataJSON();
      if (body) {
        assert(!/Lantern|灯塔|C12T5P1|query|paragraph|place|account/i.test(JSON.stringify(body)));
        if (target==='/change') changes.push(body);
      }
      const response=await send({method,path:target,lang,body});
      assert.equal(response.headers['cache-control'],'private, no-store');
      assert(!response.body.includes('PRIVATE_SENTINEL'));
      if (intercept?.target===target) {
        const {handle}=intercept;
        intercept=null;
        await handle(response);
      }
      await route.fulfill(response);
    } catch(e) {
      if (!page.isClosed()) errors.push(String(e));
      await route.abort().catch(()=>{});
    }
  });
  const click=s=>page.locator(s).first().click();
  const wait=s=>page.locator(s).first().waitFor({state:'visible'});
  const rect=s=>page.locator(s).boundingBox();
  const key=k=>page.keyboard.press(k);
  const back=async()=>assert.equal(await page.evaluate(()=>window.SageShelf.back()),true);
  const shot=name=>page.screenshot({path:path.join(TMPDIR,lang+'-'+name+'.png'),fullPage:true});
  try {
    await page.goto(origin+'/');
    await wait('#search');
    await scenario({page,lang,host,click,wait,key,rect,back,changes,shot,
      once(target,handle){intercept={target,handle};}});
    assert.match(page.url().slice(origin.length),/^\/(#(free|task))?$/);
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async()=>[localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]),[0,0,0,0]);
    assert.deepEqual(errors,[]);
    console.log('PASS',lang,scenario.name);
  } catch(error) {
    await shot('failure');
    console.error(errors);
    throw error;
  } finally {
    await context.close();
    child.stdin.end();
    assert.equal(await closed,0);
  }
}

async function main() {
  const browser=await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const lang of ['zh','en']) for (const test of [routes,isolation,malformed,reading,keysAndResize,tall]) await run(browser,lang,test);
  } finally {
    await browser.close();
  }
}
const deadline=setTimeout(()=>{throw new Error('Offline paragraph tests timed out');},100000);
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>clearTimeout(deadline));

async function selectedNotes(page,n) {
  await page.waitForSelector(selected(n),{state:'attached'});
  await page.waitForSelector('#study',{state:'visible'});
  assert.equal(await page.locator('#study').evaluate(b=>b.scrollTop),0);
  assert.equal(await page.textContent('#current'),await page.textContent(line(n)+' > :nth-child(2)'));
  const label = 'ABCDEFGH'.split('').filter((_,i)=>[1,5,9,13,21,25,29,33][i]<=n).at(-1);
  const num = await page.textContent('#num');
  assert(num.includes(label) && num.includes(n+' ') && num.includes('36'),num);
}

async function visible(page,selector,container) {
  const [top,bottom,edge,end,active] = await page.locator(selector).evaluate((element,parent)=>{
    const r=element.getBoundingClientRect();
    const a=parent ? document.querySelector(parent).getBoundingClientRect() : {top:0,bottom:innerHeight};
    return [r.top,r.bottom,Math.max(0,a.top),Math.min(a.bottom,innerHeight),
      element.contains(document.elementFromPoint(r.left+r.width/2,r.top+5))];
  },container);
  assert(top>=edge-1 && top<end-10 && active,selector+' not visible '+[top,bottom,edge,end,active]);
  if (bottom-top<=end-edge-8) assert(bottom<=end+1,selector+' cut off '+[top,bottom,edge,end]);
}

async function fit(page) {
  const bad=await page.evaluate(()=>[...document.querySelectorAll(
    'body,header,footer,main,article,section,aside,button,nav,#lines,#current,#hint,#points,.part,.controls'
  )].filter(n=>n.scrollWidth>n.clientWidth+1 || n.getBoundingClientRect().right>innerWidth+1)
    .map(n=>[n.id||n.className,n.scrollWidth,n.clientWidth]));
  assert.deepEqual(bad,[]);
  assert.equal(await page.evaluate(()=>scrollY),0);
}

async function bottom(page) {
  const scrolled=await page.locator('#study').evaluate(b=>{
    b.scrollTop=b.scrollHeight;
    return b.scrollTop;
  });
  assert(scrolled>40);
}

async function reading({page,lang,click,wait,key,rect,back,changes,shot}) {
  await click('#passages button');
  await wait('main.paragraphs');
  await wait(selected(1)+':focus');
  for (const [width,height] of sizes) {
    const narrow=width<=800;
    await page.setViewportSize({width,height});
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    const count=changes.length;
    for (const [label,n] of [['D',13],['H',33],['G',29],['A',1],['D',13]]) {
      await click(jump(label));
      await wait(jump(label)+'[aria-pressed=true]');
      await wait(line(n)+':focus');
      await visible(page,line(n),'#lines');
    }
    assert.equal(changes.length,count);
    await fit(page);
    await shot('jump-'+width);
    await page.locator(line(16)).evaluate(b=>b.scrollIntoView({block:'center'}));
    const before=await rect(line(16));
    await click(line(16));
    await selectedNotes(page,16);
    await fit(page);
    await shot('notes-'+width);
    if (lang==='en') {
      assert.match(await page.textContent('#points'),/English notes are unavailable/);
      assert.doesNotMatch(await page.locator('body').innerText(),/[一-龥]/);
    }
    if (narrow) {
      await visible(page,'#back');
      assert(!await page.isVisible('#toShelf'));
      await bottom(page);
      await visible(page,'#back');
      await click('#back');
      await wait(line(16)+':focus');
      const after=await rect(line(16));
      assert(Math.abs(before.y-after.y)<1);
      console.log(lang,width,'long sentence y',before.y,'→',after.y);
      await click(line(16));
      await selectedNotes(page,16);
    }
    await bottom(page);
    await visible(page,'#next');
    await click('#next');
    await selectedNotes(page,17);
    assert.doesNotMatch(await page.textContent('#points'),/unavailable/);
    if (narrow) {
      await back();
      await wait(line(17)+':focus');
    }
    await visible(page,line(17),'#lines');
    await click(line(20));
    await selectedNotes(page,20);
    await click('#next');
    await selectedNotes(page,21);
    if (narrow) {
      await key('Escape');
      await wait(line(21)+':focus');
    }
    await visible(page,line(21),'#lines');
    await click(jump('H'));
    await click(line(36));
    await selectedNotes(page,36);
    assert(await page.isDisabled('#next'));
    if (narrow) await back();
    await visible(page,line(36),'#lines');
    await click(jump('A'));
    await click('#locate');
    await visible(page,line(36),'#lines');
  }
  await key('Escape');
  await wait('#passages button:focus');
  assert.match(await page.textContent('#resume'),/36/);
  await click('#resume');
  await wait(selected(36)+':focus');
  await visible(page,line(36),'#lines');
}

function hold(once,target) {
  let arrive,release;
  const ready=new Promise(done=>{arrive=done;});
  const wait=new Promise(done=>{release=done;});
  once(target,async()=>{arrive();await wait;});
  return {ready,release};
}

async function tall({page,click,wait,changes,key}) {
  await click('#passages button');
  await wait('main.paragraphs');
  for (const [width,height] of [[1440,1024],[768,1024],[1024,1366],[844,390],[800,1280]]) {
    await page.setViewportSize({width,height});
    await frame(page);
    for (const label of ['H','G','F','D','A']) {
      await click(jump(label));
      await frame(page);
      assert.equal(await page.getAttribute('#paragraphs [aria-pressed=true]','data-label'),label);
    }
  }
  assert.equal(changes.length,0);
  await click(jump('G'));
  await key('Enter');
  await selectedNotes(page,29);
  await click('#back');
  await wait(jump('G')+'[aria-pressed=true]');
  await click(jump('H'));
  await click('#locate');
  await wait(jump('G')+'[aria-pressed=true]');
  assert.equal(changes.length,1);
}

const frame = page => page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));

async function keysAndResize({page,click,wait,key,once,changes,back,shot}) {
  await click('#passages button');
  await wait('main.paragraphs');
  await click(jump('D'));
  await page.locator(line(15)).evaluate(b=>{
    const box=document.getElementById('lines');
    box.scrollTop+=b.getBoundingClientRect().bottom-box.getBoundingClientRect().bottom+10;
    b.focus({preventScroll:true});
  });
  await key('ArrowDown');
  await selectedNotes(page,16);
  await back();
  await wait(selected(16)+':focus');
  await visible(page,line(16),'#lines');
  await shot('key-16');
  await click(line(16));
  await selectedNotes(page,16);
  await bottom(page);
  await page.setViewportSize({width:1280,height:720});
  await wait('main.paragraphs:not(.analyzing) #lines');
  await visible(page,line(16),'#lines');
  for (const label of ['D','H','G','D']) {
    await click(jump(label));
    await wait(jump(label)+'[aria-pressed=true]');
  }
  await key('ArrowDown');
  await selectedNotes(page,14);
  const delayed=hold(once,'/change');
  await key('ArrowDown');
  await delayed.ready;
  await key('ArrowDown');
  await key('ArrowDown');
  delayed.release();
  await selectedNotes(page,17);
  assert.deepEqual(changes.slice(-3).map(x=>x.id),['s15','s16','s17']);
  const clicks=hold(once,'/change');
  await click('#next');
  await clicks.ready;
  await click('#next');
  await click('#next');
  clicks.release();
  await selectedNotes(page,20);
  assert.deepEqual(changes.slice(-3).map(x=>x.id),['s18','s19','s20']);
  await page.setViewportSize({width:320,height:560});
  await frame(page);
  await wait('#lines');
  await visible(page,line(20),'#lines');
  await click(line(20));
  await selectedNotes(page,20);
  const late=hold(once,'/change');
  await click('#next');
  await late.ready;
  await back();
  await wait(selected(20)+':focus');
  late.release();
  await wait(selected(21)+':focus');
  await visible(page,line(21),'#lines');
  await click(line(21));
  await selectedNotes(page,21);
  await page.setViewportSize({width:390,height:560});
  await click('#back');
  await visible(page,line(21),'#lines');
  await fit(page);
}

async function routes({page,lang,click,wait,key,back,changes,rect}) {
  const result='#results [data-passage="'+island+'"]';
  const first='#savedList [data-id="s13"]', second='#savedList [data-id="s36"]';
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C12T5P1');
  const hit=await rect(result);
  await key('Enter');
  await wait(selected(1)+':focus');
  await click(jump('D'));
  await key('Enter');
  await selectedNotes(page,13);
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click('#current button');
  await wait('#current [aria-pressed=true]');
  await click('#translate');
  await wait('#translation');
  assert.match(await page.textContent('#translation'),/[一-龥]/);
  await click('#explain');
  await wait('#explain[aria-expanded=false]');
  await click('#back');
  await wait(selected(13)+':focus');
  await wait(jump('D')+'[aria-pressed=true]');
  await click(jump('A'));
  await click('#locate');
  await wait(jump('D')+'[aria-pressed=true]');
  await visible(page,line(13),'#lines');
  await click(jump('H'));
  await click(line(36));
  await selectedNotes(page,36);
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await key('Escape');
  await wait(selected(36)+':focus');
  await back();
  await wait(result+':focus');
  assert(Math.abs((await rect(result)).y-hit.y)<1);
  assert.equal(await page.inputValue('#search'),'C12T5P1');
  const edits=changes.length;
  await click('#openSaved');
  await click(first);
  await wait(selected(13)+':focus');
  await visible(page,line(13),'#lines');
  assert.equal(await page.locator(line(13)+' mark').count(),1);
  assert.match(await page.textContent('#toShelf'),lang==='en'?/Saved/:/收藏/);
  await click(jump('F'));
  await click('#toShelf');
  await wait(first+':focus');
  await key('Escape');
  await wait('#openSaved:focus');
  assert.equal(changes.length,edits);
  await click(result);
  await wait(selected(36)+':focus');
  await back();
  await wait(result+':focus');
  await click('#openSaved');
  await click(first);
  await wait(selected(13)+':focus');
  await click(line(13));
  await wait('#bookmark[aria-pressed=true]');
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=false]');
  await back();
  await key('Escape');
  await wait(second+':focus');
  assert.equal(await page.locator(first).count(),0);
  await click('#closeSaved');
  await wait('#openSaved:focus');
  await back();
  await wait('#tests [data-test="2"][aria-pressed=true]');
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  assert.match(await page.textContent('#resume'),/13/);
  await click('#task');
  await wait('#passages [data-passage="'+island+'"]');
  assert.equal(await page.locator('#passages button').count(),1);
  await click('#passages button');
  await wait(selected(1)+':focus');
  await click(jump('H'));
  await click(line(36));
  await selectedNotes(page,36);
  assert.equal(await page.getAttribute('#bookmark','aria-pressed'),'false');
  await click('#free');
  await wait('#resume');
  await click('#resume');
  await wait(selected(13)+':focus');
  await key('Escape');
  await wait('#resume:focus');
  await click('#tests [data-test="6"]');
  await click('#passages button');
  await wait(selected(1));
  assert.equal(await page.locator('#paragraphs').count(),0);
  await click(line(2));
  await wait(selected(2));
  await key('Escape');
  await wait('#passages button:focus');
}

async function isolation({page,lang,click,wait,key,back,host,once,changes}) {
  async function clean() {
    await wait('#retry');
    assert.equal(await page.locator('#paragraphs,.line,.quote,#points li,#current button,[data-passage]').count(),0);
    assert.doesNotMatch(await page.locator('body').textContent(),/Lantern|kitchen timer|C12T5P1/);
    assert.equal(await page.inputValue('#search'),'');
    assert.equal(await page.evaluate(()=>window.SageShelf.back()),false);
  }
  await page.fill('#search','C12T5P1');
  await key('Enter');
  await wait('main.paragraphs');
  await click(line(1));
  await selectedNotes(page,1);
  const paused=hold(once,'/change');
  await key('ArrowDown');
  await paused.ready;
  await key('ArrowDown');
  await key('ArrowDown');
  await host('login',lang,'b');
  paused.release();
  await clean();
  assert.equal(changes.length,2);
  await click('#retry');
  await click('#passages button');
  await wait(selected(1)+':focus');
  await click(line(1));
  await selectedNotes(page,1);
  await host('exam','b',true);
  await clean();
  await host('exam','b',false);
  await click('#retry');
  await click('#resume');
  await wait(selected(1)+':focus');
  const late=hold(once,'/change');
  await key('ArrowDown');
  await late.ready;
  await key('ArrowDown');
  await back();
  await wait('#resume:focus');
  late.release();
  await click('#resume');
  await wait(selected(2)+':focus');
  assert.equal(changes.length,4);
  const revoke=hold(once,'/change');
  await key('ArrowDown');
  await revoke.ready;
  await key('ArrowDown');
  await host('permit','b',lang,'free',island,false);
  revoke.release();
  await clean();
  assert.equal(changes.length,5);
  await host('permit','b',lang,'free',island,true);
  await click('#retry');
  await wait('#resume');
  const response=hold(once,'/study');
  await click('#resume');
  await response.ready;
  await host('publish','translation');
  response.release();
  await clean();
  await click('#retry');
  await click('#passages button');
  await wait(selected(1)+':focus');
  await click(line(1));
  await selectedNotes(page,1);
  if (lang==='en') assert.match(await page.textContent('#points'),/unavailable/);
  await click('#task');
  await click('#passages button');
  await wait(selected(1)+':focus');
  await click(line(1));
  await selectedNotes(page,1);
  assert.doesNotMatch(await page.textContent('#points'),/unavailable/);
}

async function malformed({click,wait,once,page,changes}) {
  for (const mutate of [
    parts=>{parts[1].label=parts[0].label;},
    parts=>{parts[0].ids.pop();},
    parts=>{parts[0].ids.reverse();},
    parts=>{parts[0].label='<a>';},
    parts=>{parts[1].ids=parts[0].ids;}
  ]) {
    once('/study',response=>{
      const book=JSON.parse(response.body);
      mutate(book.paragraphs);
      response.body=JSON.stringify(book);
    });
    await click('#passages button');
    await wait('#retry');
    assert.equal(await page.locator('#paragraphs,.line,[data-passage]').count(),0);
    assert.equal(await page.locator('#back').count(),1);
    await click('#retry');
    await wait('#passages button');
  }
  assert.equal(changes.length,0);
}
