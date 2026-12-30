'use strict';
// No server. The only route destination is a private Flask test client over stdio.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {D29,T29,P,CHROME,HOME,TMPDIR} = process.env;
assert.equal(D29,path.resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T29 + '/work/tmp/catalog.'));
assert.equal(fs.realpathSync(HOME),path.join(TMPDIR,'home'));
assert.equal(fs.statSync(HOME).mode & 0o777,0o700);

const allowed = {
  GET:['/', '/reader.js', '/reader.css', '/shelf.js', '/shelf.css','/catalog?scope=free','/catalog?scope=task'],
  POST:['/study','/check','/change','/saved','/review','/return']
};
const widths = [[1440,960],[1280,780],[1024,768],[820,900],[390,560],[320,660]];
const problems = [];
const island = 'ielts12_test5_p1', pending='ielts18_test2_p2', snow='ielts18_test2_p3',
  radio='reading_jijing_18_test_2_p3', roof='ielts18_test2_p1';
const result = pid => '#results button[data-passage="'+pid+'"]';
const selected = n => '.line[data-index="'+(n-1)+'"][aria-current=true]';
const book = key => '#covers [data-book="'+key+'"]';
const test = n => '#tests [data-test="'+n+'"]';

function connect(profile) {
  const root = profile === 'legacy' ? 'shelf' : 'catalog';
  const args = ['-IB',path.join(D29,'desktop',root,'bridge.py')];
  if (profile === 'large' || profile === 'wide') args.push('--'+profile);
  const child = spawn(P,args,{stdio:['pipe','pipe','inherit']});
  const responses = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const closed = new Promise(done => child.once('exit', done));
  let tail = Promise.resolve();
  function send(packet) {
    tail = tail.then(async () => {
      child.stdin.write(JSON.stringify(packet)+'\n');
      const response = await responses.next();
      assert(!response.done);
      return JSON.parse(response.value);
    });
    return tail;
  }
  return {send, async host(control,...args) {assert.deepEqual(await send({control,args}),{ok:true});},
    async close(){child.stdin.end(); assert.equal(await closed,0);}};
}

async function desk(browser, pipe, lang) {
  const origin = 'https://' + lang + '.catalog.invalid';
  const context = await browser.newContext({offline:true, serviceWorkers:'block',
    viewport:{width:390,height:560}});
  const page = await context.newPage();
  page.setDefaultTimeout(6000);
  page.on('pageerror', e=>problems.push(String(e)));
  const calls = [];
  let gate;
  function hold(target) {
    let release, arrive;
    const received = new Promise(done=>{arrive=done;});
    const wait = new Promise(done=>{release=done;});
    gate = {target,wait,arrive};
    return {received,release};
  }
  await context.route('**/*',async route=>{
    try {
      const req = route.request();
      const url = new URL(req.url());
      const target = url.pathname+url.search;
      const method = req.method();
      assert.equal(url.origin,origin);
      assert(allowed[method]?.includes(target));
      assert(!req.headers().cookie && !req.headers().authorization);
      const body = req.postDataJSON();
      if (body) {
        assert(!/PRIVATE_QUERY|C18T2P3|雪中来信/.test(JSON.stringify(body)));
        assert(!('query' in body || 'account' in body || 'place' in body));
      }
      calls.push({target,body});
      const response = await pipe.send({method,path:target,body,lang});
      assert.equal(response.headers['cache-control'],'private, no-store');
      assert(!response.body.includes('PRIVATE_SENTINEL'));
      if (gate?.target===target) {
        const current=gate;
        gate=null;
        current.arrive();
        await current.wait;
      }
      await route.fulfill(response);
    } catch(e) {
      if (!page.isClosed()) problems.push(String(e));
      await route.abort().catch(()=>{});
    }
  });
  const click = s => page.locator(s).first().click();
  const wait = s => page.locator(s).first().waitFor({state:'visible'});
  const count = s => page.locator(s).count();
  const value = () => page.inputValue('#search');
  const input = x => page.fill('#search',x);
  const text = s => page.locator(s).innerText();
  const press = key => page.keyboard.press(key);
  const back = async () => assert.equal(await page.evaluate(()=>window.SageShelf.back()),true);
  const y = () => page.evaluate(()=>scrollY);
  const shot = name => page.screenshot({path:path.join(TMPDIR,lang+'-'+name+'.png'),fullPage:true});
  async function clean() {
    await wait('#retry');
    assert.equal(await value(),'');
    assert.equal(await count('.line,[data-passage],.pending,#bookPicker,#points li,.quote'),0);
    assert.doesNotMatch(await page.locator('body').textContent(),/PRIVATE_QUERY|Radio|Island Library|Snow|C18T2P3/);
    assert.equal(await page.evaluate(()=>window.SageShelf.back()),false);
  }
  async function close() {
    assert.equal(page.url().split('#')[0],origin+'/');
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async()=>[localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]),[0,0,0,0]);
    await context.close();
  }
  await page.goto(origin+'/');
  await wait('#search');
  return {page,lang,click,wait,count,input,value,text,press,back,y,shot,clean,close,hold,calls};
}

async function layout(d, name, checkFirst=false) {
  const tops=[];
  for (const [width,height] of widths) {
    await d.page.setViewportSize({width,height});
    const [bad, top] = await d.page.evaluate(()=>{
      const elements=[...document.querySelectorAll(
        'body,header,footer,section,main,article,aside,button,select,.source,.story,.summary,.pending,.paper,.quote'
      )];
      const bad=elements.filter(n=>n.scrollWidth>n.clientWidth+1 || n.getBoundingClientRect().right>innerWidth+1)
        .map(n=>[n.id||n.className,n.scrollWidth,n.clientWidth]);
      return [bad,document.querySelector('#passages button')?.getBoundingClientRect().top+scrollY];
    });
    assert.deepEqual(bad,[],d.lang+' '+name+' '+width+' '+JSON.stringify(bad));
    if (checkFirst) {
      assert(top<height-65, name+' '+width+' top='+top);
      tops.push(Math.round(top));
    }
    if ([1280,390,320].includes(width)) await d.shot(name+'-'+width);
  }
  if (checkFirst) console.log('First row top',name,d.lang,tops.join('/'));
  await d.page.setViewportSize({width:390,height:560});
}

async function samePlace(d, selector, action, destination='main') {
  const before = await d.page.locator(selector).first().evaluate(button=>{
    button.scrollIntoView({block:'center'});
    button.focus({preventScroll:true});
    return scrollY;
  });
  await d.press('Enter');
  await d.wait(destination);
  await action();
  await d.wait(selector+':focus');
  assert.equal(await d.y(),before,selector+' did not restore scroll');
  return before;
}

async function navigation(d, legacy) {
  const {page,click,wait,input,press,text,back,y}=d;
  const key=legacy?'hills':'cambridge-18';
  const first=legacy?'1-1-1':'C12T5P1';
  const pid=legacy?'ielts98_test2_p1':snow;
  const row='#passages [data-passage="'+pid+'"]';
  await click('#passages button');
  await wait(selected(1));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click('#toShelf');
  await wait('#resume');
  await click(book(key));
  await click(test(2));
  await wait(row);
  const chosen=async()=>{
    assert(await page.isVisible(book(key)+'[aria-pressed=true]'));
    assert(await page.isVisible(test(2)+'[aria-pressed=true]'));
    assert.match(await text('#resume'),/Island Library/);
  };
  await page.evaluate(()=>scrollTo(0,131));
  const scroll=await y();
  await click('#openSaved');
  await wait('#savedList button');
  await press('Escape');
  await wait('#openSaved:focus');
  await chosen();
  assert.equal(await y(),scroll);
  const before=await y();
  await input(first);
  await press('Enter');
  await wait(selected(1));
  await back();
  await wait('#results button:focus');
  assert.equal(await d.value(),first);
  await click('#clearSearch');
  await chosen();
  assert.equal(await y(),before);
  const at=await samePlace(d,row,()=>press('Escape'));
  await chosen();
  await samePlace(d,row,()=>click('#toShelf'));
  await samePlace(d,row,back);
  await click(row);
  await wait('main');
  await page.setViewportSize({width:1280,height:780});
  await back();
  await wait(row+':focus');
  assert(await page.locator(row).evaluate(n=>n.getBoundingClientRect().bottom>0 && n.getBoundingClientRect().top<innerHeight));
  await page.setViewportSize({width:390,height:560});
  console.log('PASS',legacy?'legacy':'numbered',d.lang,'manual book/test, saved, search clear, same Y, resize',scroll,at);
}

async function legacySwitch(d, pipe) {
  await navigation(d,true);
  await d.click('#passages button');
  await d.wait('main');
  await pipe.host('login',d.lang,'b');
  await d.back();
  await d.wait(book('coast')+'[aria-pressed=true]');
  assert(await d.page.isVisible(test(1)+'[aria-pressed=true]'));
  assert.equal(await d.value(),'');
  assert.equal(await d.count('#passages [data-passage="ielts98_test2_p1"]'),0);
  assert(await d.page.isHidden('#resume'));
  assert.equal(await d.y(),0);
}

async function resumeShift(d) {
  const {page,click,wait,press}=d;
  await page.setViewportSize({width:320,height:600});
  await click(book('cambridge-18'));
  await click(test(2));
  const selector='#passages [data-passage="'+roof+'"]';
  const row=page.locator(selector);
  const before=await row.evaluate(button=>{
    const shift=Math.max(12, Math.ceil(button.getBoundingClientRect().bottom-innerHeight+24));
    window.scrollTo(0,shift);
    return button.getBoundingClientRect().top;
  });
  assert(await row.evaluate(n=>n.getBoundingClientRect().bottom<=innerHeight));
  await click(selector);
  await wait(selected(1));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await press('Escape');
  await wait(selector+':focus');
  const rect=await row.boundingBox();
  assert(rect.y>=0 && rect.y+rect.height<=600 && Math.abs(rect.y-before)<=1,JSON.stringify({before,rect}));
  await d.shot('anchor');
  console.log('PASS first resume',d.lang,before,rect.y);
}

async function search(d) {
  const {page,lang,click,wait,count,input,text,press,calls,back}=d;
  assert.equal(await count('#covers button'),3);
  assert.deepEqual(await page.locator('#tests button').allTextContents(),['Test 5','Test 6','Test 7','Test 8']);
  await layout(d,'catalog',true);
  await navigation(d,false);
  assert.equal(await count('#passages .pending'),1);
  assert.equal(await count('.pending button,button.pending,.pending[data-passage],.pending a'),0);
  await layout(d,'test-two');
  const start=calls.length;
  for (const [query,n,notices=0] of [
    ['剑雅',7,1],['Cambridge IELTS 12',4],['剑桥雅思 12 Test 8',1],['C12T1P1',0],
    ['ielts12_test5_reading',1],['18-2-3',2],['第18册 第2套 第3篇',2],['T2 P3',2],['剑雅阅读18第2套第3篇',1],
    ['阅读机经',1],['机经18',1],['Reading Jijing 18',1],['ZYZ 18 T2 P3',1],['PRIVATE_QUERY',0],
    ['C18T2P2',0,1],['ielts18_test2_p2',0,1],['JJ18T2P2',0]
  ]) {
    await input(query);
    assert.equal(await count('#results button'),n,query);
    assert.equal(await count('#results .pending'),notices,query);
  }
  await input('C18T2P2');
  await press('Enter');
  await wait('#results .pending');
  await d.shot('pending');
  for (const [pid, queries] of [[snow,['剑雅 18 · Test 2 · Passage 3','C18T2P3','JY18T2P3',
    '剑18第2套第3篇','Ｃ１８Ｔ２Ｐ３','ielts18_test2_p3','雪 中 来 信','Letters in the Snow']],
    [radio,['JJ18T2P3','reading_jijing_18_test_2_p3','午夜电台','MIDNIGHT RADIO']]]) {
    for (const query of queries) {
      await input(query);
      assert.equal(await count('#results button'),1,query);
      assert.equal(await count(result(pid)),1,query);
    }
  }
  assert(calls.slice(start).every(c=>c.target==='/check' && !c.body.index));
  await input('剑雅');
  const y=await samePlace(d,result(snow),back);
  assert(y>100);
  await click('#openSaved');
  await wait('#savedList button');
  await back();
  await wait('#openSaved:focus');
  assert.equal(await d.value(),'剑雅');
  await press('Escape');
  await wait(test(2)+'[aria-pressed=true]');
  await input('18-2-3');
  await layout(d,'two-series');
  await click(result(radio));
  await wait(selected(1));
  assert.match(await text('#label'),/18 · Test 2 · Passage 3/);
  assert.match(await text('#label'),lang==='zh'?/阅读机经/:/Reading Jijing/);
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await back();
  await wait(result(radio)+':focus');
  await click(result(snow));
  await wait(selected(1));
  assert.match(await text('#label'),lang==='zh'?/剑雅/:/Cambridge IELTS/);
  assert(await page.isVisible('#bookmark[aria-pressed=false]'));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await press('Escape');
  await input('屋顶雨量站');
  await press('Enter');
  await wait(selected(1));
  await click('#next');
  await wait(selected(2));
  if (lang==='en') assert.match(await text('#points'),/English notes are unavailable/);
  await layout(d,'long');
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click('#toShelf');
  await wait(result(roof)+':focus');
  await click('#openSaved');
  await wait('#savedList button');
  await layout(d,'saved');
  const saved='#savedList button[data-passage="'+snow+'"]';
  assert((await samePlace(d,saved,back))>0);
  await click(saved);
  await wait(selected(1));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=false]');
  await press('Escape');
  await wait('#savedList button:focus');
  assert.equal(await count(saved),0);
  await click('#closeSaved');
  await wait('#openSaved:focus');
  assert.equal(await d.value(),'屋顶雨量站');
  await back();
  await wait('#passages button');
  assert.equal(await page.evaluate(()=>window.SageShelf.back()),false);
}

async function revoke(d,pipe) {
  await d.input('C18T2P3');
  await d.press('Enter');
  await d.wait('main');
  const late=d.hold('/return');
  await d.click('#toShelf');
  await late.received;
  await pipe.host('notice','a',d.lang,pending,false);
  late.release();
  await d.clean();
  await d.click('#retry');
  await d.input('C18T2P2');
  await d.wait('#noResults');
  await d.input('PRIVATE_QUERY');
  await pipe.host('login',d.lang,'b');
  await d.clean();
  await d.click('#retry');
  await d.wait('#search');
  assert.equal(await d.value(),'');
  await d.click('#task');
  await d.wait('#passages button');
  assert.equal(await d.count('#passages button'),1);
  await d.input('C18T2P3');
  await d.wait('#noResults');
  await d.input('PRIVATE_QUERY');
  await pipe.host('exam','b',true);
  await d.clean();
  await pipe.host('exam','b',false);
}

async function wide(d) {
  await d.input('机经11');
  const labels=await d.page.locator('#results .source').allTextContents();
  assert.match(labels[0],/11 · Test 78 · Passage 3/);
  assert.match(labels[1],/11 · Test 103 · Passage 3/);
  for (const key of ['JJ11T103P3','reading_jijing_11_test_103_p3','ZYZ11-103-3','机经11第103套第3篇']) {
    await d.input(key);
    assert.equal(await d.count('#results button'),1,key);
    assert.match(await d.text('#results'),/11 · Test 103 · Passage 3/);
  }
  await d.press('Enter');
  await d.wait('main');
  assert.match(await d.text('#label'),/11 · Test 103 · Passage 3/);
  await d.back();
  await d.wait('#results button:focus');
}

async function large(d) {
  const {page,wait,count,click,press,back,input}=d;
  await wait('#bookPicker');
  assert.equal(await count('#bookPicker option'),59);
  assert.equal(await count('#covers button'),0);
  await layout(d,'large',true);
  await page.focus('#bookPicker');
  await press('End');
  await page.waitForFunction(()=>document.getElementById('bookPicker').value==='jijing-74',null,{timeout:2600});
  await click(test(103));
  await wait('#passages button');
  await layout(d,'large-selected',true);
  await input('JJ19T103P2');
  await press('Enter');
  await wait('main');
  await back();
  await wait('#results button:focus');
  await back();
  await wait(test(103)+'[aria-pressed=true]');
  assert.equal(await page.inputValue('#bookPicker'),'jijing-74');
  await click('#openSaved');
  await wait('#savedEmpty');
  await back();
  await wait('#bookPicker');
  assert.equal(await page.inputValue('#bookPicker'),'jijing-74');
}

async function savedPages(d) {
  const {click,wait,press,input,back,page}=d;
  for (const query of ['C12T5P1','C12T6P2','C12T7P3']) {
    await input(query);
    await press('Enter');
    await wait(selected(1));
    for (let index=1; index<=4; index++) {
      if (index>1) {
        await click('#next');
        await wait(selected(index));
      }
      await click('#bookmark');
      await wait('#bookmark[aria-pressed=true]');
    }
    await back();
    await wait('#results button:focus');
  }
  await click('#openSaved');
  await click('#savedNext');
  await wait('#savedPrev:enabled');
  const row='#savedList [data-passage="ielts12_test7_p3"][data-id="A3"]';
  assert((await samePlace(d,row,()=>press('Escape'),selected(3)))>0);
  assert(await page.isVisible('#savedNext:disabled'));
  await click(row);
  await wait(selected(3));
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=false]');
  await back();
  await wait('#savedList [data-passage="ielts12_test7_p3"][data-id="A4"]:focus');
  assert.equal(await d.count(row),0);
  await back();
  await wait('#openSaved:focus');
  assert.equal(await d.value(),'C12T7P3');
}

async function run(browser,profile) {
  const pipe=connect(profile);
  try {
    const desks=await Promise.all(['zh','en'].map(lang=>desk(browser,pipe,lang)));
    if (profile==='pages') await Promise.all(desks.map(savedPages));
    else if (profile==='shift') await Promise.all(desks.map(resumeShift));
    else if (profile==='legacy') await Promise.all(desks.map(d=>legacySwitch(d,pipe)));
    else if (profile==='wide') await Promise.all(desks.map(wide));
    else if (profile==='large') await Promise.all(desks.map(large));
    else {
      await Promise.all(desks.map(search));
      for (const d of desks) await revoke(d,pipe);
    }
    await Promise.all(desks.map(d=>d.close()));
    assert.deepEqual(problems,[]);
    console.log('PASS',profile,'both languages, no persistent browser storage or external requests');
  } finally {
    await pipe.close();
  }
}

async function main() {
  const browser=await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const profile of ['shift','numbered','wide','large','legacy','pages']) await run(browser,profile);
  } finally {
    await browser.close();
  }
}
const deadline=setTimeout(()=>{throw new Error('Offline catalog tests timed out');},100000);
main().catch(e=>{console.error(e,problems);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
