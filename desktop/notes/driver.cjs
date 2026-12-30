'use strict';
// One sandboxed offline browser. Every route goes over stdin to a test client.
const assert = require('node:assert/strict');
const {realpathSync,statSync} = require('node:fs');
const {spawn} = require('node:child_process');
const {join, resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,CHROME,D33,T33,TMPDIR,HOME} = process.env;
assert.equal(D33,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T33+'/work/tmp/notes.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,566],[390,560],[820,710],[1024,700],[1280,780],[1440,960]];
const clock = 'ielts12_test5_p1', bell = 'ielts12_test6_p2';
const line = n => '.line[data-index="'+(n-1)+'"]';
const subject = '#structure .part[data-role="subject"]';
const active = '#current .partFocus';
const current = n => line(n)+'[aria-current=true]';
const result = '#results button[data-passage="'+clock+'"]';
const target = '#current button.targetWord';
const changes = f => f.calls.filter(p=>p==='/change').length;
const get = /^\/(?:$|(?:shelf|reader|marks|contexts|notes)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
const post = /^\/(?:check|study|marks|locate|context|saved|return|review|change)$/;

async function fixture(browser,lang) {
  const context = await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:390,height:560}});
  const page = await context.newPage();
  page.setDefaultTimeout(4500);
  const child = spawn(P,['-IB',join(__dirname,'bridge.py')],{stdio:['pipe','pipe','inherit']});
  const ended = new Promise(done=>child.once('exit',done));
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  let queue = Promise.resolve();
  const send = packet => {
    queue = queue.then(async()=>{
      child.stdin.write(JSON.stringify({lang,...packet})+'\n');
      const line = await lines.next();
      assert(!line.done);
      return JSON.parse(line.value);
    });
    return queue;
  };
  const api = async (path,body) => {
    const reply = await send({method:body?'POST':'GET',path,body});
    assert.equal(reply.status,200,path);
    return JSON.parse(reply.body);
  };
  const origin = 'https://'+lang+'.notes.invalid';
  const calls = [], errors = [];
  let intercept;
  page.on('pageerror',e=>errors.push(String(e)));
  await context.route('**/*',async route=>{
    try {
      const req = route.request(), url = new URL(req.url());
      const method = req.method(), path = url.pathname + url.search, body = req.postDataJSON();
      assert.equal(url.origin,origin);
      assert(method==='GET' ? get.test(path) : method==='POST' && post.test(path),path);
      assert(!req.headers().cookie && !req.headers().authorization);
      if (body) {
        assert.equal(Object.hasOwn(body,'query'),path==='/marks');
        assert(!/account|markPlace|sentence|position|versionHash|bookTitle/.test(JSON.stringify(body)));
        if (path==='/context') assert.deepEqual(Object.keys(body).sort(),['direction','scope','ticket']);
      }
      calls.push(path);
      const reply = await send({method,path,body});
      assert.equal(reply.headers['cache-control'],'private, no-store');
      assert(!reply.body.includes('PRIVATE_SENTINEL'));
      if (path===intercept?.path) {
        const {apply} = intercept;
        intercept = null;
        await apply(reply);
      }
      await route.fulfill(reply);
    } catch(e) {
      if (!page.isClosed()) errors.push(String(e));
      await route.abort().catch(()=>{});
    }
  });
  const wait = q => page.locator(q).waitFor({state:'visible'});
  const click = q => page.locator(q).click();
  const open = async () => {await page.goto(origin+'/'); await wait('#openMarks');};
  const shot = name => page.screenshot({path:join(TMPDIR,lang+'-'+name+'.png'),fullPage:true});
  const back = async (button,mode) => {
    if (mode===0) await click(button);
    if (mode===1) await page.keyboard.press('Escape');
    if (mode===2) assert(await page.evaluate(()=>window.SageShelf.back()));
  };
  const search = async (term,enter=true) => {
    await page.fill('#markSearch',term);
    if (enter) await page.press('#markSearch','Enter');
    else await click('#findMark');
    await wait('#markSearch');
  };
  return {page,lang,api,open,calls,wait,click,shot,back,search,
    host:async (control,...args)=>assert.deepEqual(await send({control,args}),{ok:true}),
    once(path,apply){intercept={path,apply};},
    async verify(){
      assert.match(page.url().slice(origin.length),/^\/(#(task|free))?$/);
      assert.deepEqual(await context.cookies(),[]);
      assert.deepEqual(await page.evaluate(async()=>[localStorage.length,sessionStorage.length,
        (await indexedDB.databases()).length,(await caches.keys()).length]),[0,0,0,0]);
      assert.deepEqual(errors,[]);
    },
    async close(){await context.close();child.stdin.end();assert.equal(await ended,0);}
  };
}

async function fit(page,...selectors) {
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll(
    'body,header,footer,article,main,section,button,nav,#structure,#points,#expression,#partGuide,#contextInfo,#markTools,#markList,#study,#lines,#current'
  )].filter(e=>e.scrollWidth>e.clientWidth+1 || e.getBoundingClientRect().right>innerWidth+1)
    .map(e=>[e.id||e.className,e.scrollWidth,e.clientWidth])),[]);
  for (const q of selectors) {
    const bounds = await page.locator(q).evaluate(node=>{
      const {top,bottom,left,right} = node.getBoundingClientRect();
      const hit = document.elementFromPoint((left+right)/2,(top+bottom)/2);
      return [top,bottom,innerHeight,node.contains(hit)];
    });
    assert(bounds[0]>=0 && bounds[1]<=bounds[2]+1 && bounds[3],q+' clipped '+bounds);
  }
}

async function read(f,code='C12T5P1') {
  await f.page.fill('#search',code);
  await f.click('#results button');
  await f.wait('main');
}
async function language({page,lang}) {
  if (lang==='en') assert.doesNotMatch(await page.locator('body').innerText(),/[\u3400-\u9fff]/);
}
async function openLine(f,n,width) {
  await f.click(line(n));
  await f.page.waitForSelector(current(n),{state:'attached'});
  await f.wait('#study');
  if(width<=800) await f.wait('#back');
}
async function expectPart(f,start,end,width) {
  const {page} = f;
  await page.waitForSelector('#structure [aria-pressed=true][data-start="'+start+'"]',{state:'attached'});
  const expected = Array.from({length:end-start},(_,i)=>i+start);
  assert.deepEqual(await page.locator(active).evaluateAll(words=>words.map(w=>+w.dataset.word)),expected);
  assert.deepEqual(await page.locator('.line .partFocus').evaluateAll(words=>words.map(w=>+w.dataset.token)),expected);
  await fit(page,'#partLabel','#prev','#next','#current [data-word="'+start+'"]',
    '#current [data-word="'+(end-1)+'"]',...(width<=800 ? ['#back'] : ['#toShelf','.line [data-token="'+start+'"]']));
}
async function layouts(f) {
  const {open,page,wait,click,lang,back,shot} = f;
  await open();
  for (const [index,[width,height]] of sizes.entries()) {
    const narrow = width<=800;
    await page.setViewportSize({width,height});
    const before = changes(f);
    await read(f);
    await openLine(f,1,width);
    await language(f);
    await shot(width+'-start');
    await page.press('#jumpParts','Enter');
    await wait('#structure .part:first-child:focus');
    await page.keyboard.press('Space');
    await expectPart(f,0,7,width);
    await page.keyboard.press('ArrowRight');
    await expectPart(f,7,8,width);
    await page.keyboard.press('Enter');
    await wait(subject+':focus');
    assert.equal(await page.locator(active).count(),0);
    assert.equal(changes(f),before);
    if (narrow) await back('#back',index);
    await click('#paragraphs [data-label=D]');
    await openLine(f,16,width);
    const place = await page.locator('#lines').evaluate(box=>box.scrollTop);
    assert.equal(await page.locator('#current button').count(),45);
    assert.equal(await page.locator('#points li').count(),lang==='en'?0:4);
    assert.equal(await page.isVisible('#missingNotes'),lang==='en');
    await language(f);
    await fit(page,'#prev','#next','#bookmark','#jumpParts');
    await shot(width+'-long');
    assert.equal(await page.textContent(subject+' b'),'she');
    await click(subject);
    await expectPart(f,33,34,width);
    assert.equal(await page.locator(active).textContent(),'she');
    await shot(width+'-subject');
    await page.keyboard.press('ArrowLeft');
    await expectPart(f,14,33,width);
    await page.keyboard.press('End');
    await expectPart(f,39,45,width);
    await click('#partLabel');
    await wait('.part:last-child:focus');
    await shot(width+'-structure');
    await click(subject);
    assert.equal(changes(f),before+1);
    if (narrow) {
      await back('#back',index);
      await wait(current(16)+':focus');
      assert.equal(await page.locator(active).count(),0);
      await openLine(f,16,width);
    } else {
      assert(Math.abs(place-await page.locator('#lines').evaluate(box=>box.scrollTop))<=1);
    }
    await click('#next');
    await page.waitForSelector(current(17),{state:'attached'});
    assert.equal(await page.locator(active).count(),0);
    assert.equal(await page.locator('#current button').count(),4);
    await click('#translate');
    await wait('#translation');
    assert.match(await page.textContent('#translation'),/螺栓/);
    await click('#translate');
    await page.waitForSelector('#translation',{state:'hidden'});
    await click('#explain');
    await page.waitForSelector('#detail',{state:'hidden'});
    assert(!await page.isVisible('#jumpParts'));
    await click('#explain');
    await wait('#detail');
    await language(f);
    if (narrow) await back('#back',2);
    await back('#toShelf',index%3);
    await wait(result+':focus');
    await page.fill('#search','');
    // Leave the first sentence current in this language for the next size.
    const menu = await f.api('/catalog?scope=free');
    const book = await f.api('/study',{scope:'free',ticket:menu.ticket,passage:clock});
    assert.equal(book.state.current,'s17');
    await f.api('/change',{scope:'free',ticket:book.ticket,revision:book.revision,id:'s01',action:'select'});
    await open();
  }
}

async function availability(f) {
  const {open,page,host,wait,click,shot,lang,back} = f;
  await host('publish','gaps');
  await open();
  const flags = async (translation,structure,notes,expressions=false) => {
    for (const [name,expected] of Object.entries({
      translate:translation,translation:false,explain:structure||notes||expressions,
      detail:structure||notes||expressions,jumpParts:structure,partsTitle:structure,
      structure,points:notes,notesTitle:notes,phraseTitle:expressions,expression:expressions,
      missingNotes:!translation||!structure||!notes
    })) assert.equal(await page.isVisible('#'+name),expected,name);
    await language(f);
    await fit(page,'#prev','#next');
  };
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    await read(f);
    await openLine(f,1,width);
    await flags(false,true,lang==='zh');
    await click('#next');
    await wait('#translate');
    await flags(true,false,lang==='zh');
    await click('#next');
    await page.waitForSelector(current(3),{state:'attached'});
    await flags(false,false,false);
    assert.equal(await page.locator('#detail button,#points li,#expression b').count(),0);
    await shot(width+'-empty');
    await click('#next');
    await wait('#translate');
    await flags(true,false,false);
    await click('#next');
    await page.waitForSelector(current(5),{state:'attached'});
    await flags(true,false,lang==='zh');
    await click('#task');
    await wait('#passages button');
    await click('#passages button');
    await openLine(f,1,width);
    await flags(true,true,true);
    await click('#free');
    await wait('#openMarks');
    await read(f,'C12T6P2');
    await openLine(f,1,width);
    await flags(true,true,true,true);
    assert.equal(await page.textContent('#expression b'),'a brass bell');
    await page.locator('#expression').scrollIntoViewIfNeeded();
    await shot(width+'-expression');
    if(width<=800) await back('#back',1);
    await back('#toShelf',2);
    await wait('#results button:focus');
    assert.equal(await page.inputValue('#search'),'C12T6P2');
  }
  await host('publish','translation');
  await open();
  await read(f);
  await openLine(f,1,1440);
  await flags(true,true,lang==='zh');
  await click('#translate');
  await wait('#translation');
  assert.match(await page.textContent('#translation'),/初到灯塔码头/);
  await host('publish','original');
  await wait('#retry');
  await click('#retry');
  await read(f);
  await openLine(f,1,1440);
  await flags(true,true,true);
}

async function seed(api) {
  const scope='free';
  const menu=await api('/catalog?scope=free');
  const book=await api('/study',{scope,ticket:menu.ticket,passage:clock});
  const edit=async(action,extra={})=>Object.assign(book,await api('/change',{
    scope,ticket:book.ticket,revision:book.revision,id:book.state.current,action,...extra
  }));
  await edit('select',{id:'s10'});
  await edit('mark',{word:8});
  await edit('select',{id:'s16'});
  for (const word of [22,33,38]) await edit('mark',{word});
  await edit('saved');
  await edit('select',{id:'s21'});
  return book;
}

async function reviews(f) {
  const {api,open,page,click,wait,shot,back,search} = f;
  const seeded=await seed(api);
  const saved='#savedList [data-id=s16]';
  const entry='#markList [data-id=s16][data-word="38"]';
  await open();
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C18T2P3');
  await click('#openSaved');
  await click(saved);
  await wait(current(16)+':focus');
  await openLine(f,16,390);
  await click(subject);
  await expectPart(f,33,34,390);
  await back('#back',1);
  await wait(current(16)+':focus');
  await back('#toShelf',2);
  await wait(saved+':focus');
  await click('#closeSaved');
  await wait('#openSaved:focus');
  await click('#openMarks');
  await search('oat');
  await wait(entry);
  for (const [i,[width,height]] of [...sizes,[844,390],[320,480]].entries()) {
    await page.setViewportSize({width,height});
    await page.locator(entry).evaluate(e=>e.scrollIntoView({block:'center'}));
    const before=await page.locator(entry).boundingBox();
    await click(entry);
    await wait(current(16));
    if (width<=800) await click(current(16)+' mark.targetWord');
    await wait(target);
    await fit(page,target,'#next','#contextPrev','#contextNext');
    await click(subject);
    await expectPart(f,33,34,width);
    assert.equal(await page.getAttribute(active,'aria-pressed'),'true');
    assert.equal(await page.getAttribute(target,'data-word'),'38');
    await page.keyboard.press('ArrowRight');
    await expectPart(f,34,35,width);
    // There must be no text strip between the scroller edge and a stuck guide.
    assert(await page.evaluate(()=>{
      const pane=document.querySelector('#study'), guide=document.querySelector('#partGuide');
      if (!pane.scrollTop) return true;
      const edge=pane.getBoundingClientRect().top;
      const first=document.querySelector('#current button').getBoundingClientRect().top;
      return first>=edge || guide.getBoundingClientRect().top<=edge+1;
    }));
    await shot(width+'x'+height+'-guide');
    await page.keyboard.press('Enter');
    await wait('.part[data-role=verb]:focus');
    await fit(page,'.part[data-role=verb]');
    await click('.part[data-role=object]');
    await expectPart(f,35,39,width);
    await fit(page,target);
    await click('#contextPrev');
    await page.waitForSelector(current(10),{state:'attached'});
    assert.equal(await page.locator('#partGuide,.partFocus').count(),0);
    await click('#contextNext');
    await page.waitForSelector(current(16),{state:'attached'});
    await fit(page,target);
    if (width<=800) {
      await back('#back',i%3);
      await wait(current(16)+':focus');
      await fit(page,current(16)+' mark.targetWord');
    }
    await back('#toShelf',i%3);
    await wait(entry+':focus');
    assert.equal(await page.inputValue('#markSearch'),'oat');
    assert(Math.abs((await page.locator(entry).boundingBox()).y-before.y)<=1);
  }
  await click('#closeMarks');
  await wait('#openMarks:focus');
  assert.equal(await page.inputValue('#search'),'C18T2P3');
  await click('#clearSearch');
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  await wait('#tests [data-test="2"][aria-pressed=true]');
  await click('#resume');
  await wait(current(21)+':focus');
  assert.equal(changes(f),0);
  const scope='free';
  const menu=await api('/catalog?scope=free');
  const after=await api('/study',{scope,ticket:menu.ticket,passage:clock});
  assert.equal(after.revision,seeded.revision);
  assert.deepEqual(after.state,seeded.state);
}

async function editAndResize(f) {
  const {page,open,click,wait,back,api} = f;
  await open();
  await read(f);
  await click('#paragraphs [data-label=D]');
  await openLine(f,16,390);
  await click(subject);
  await expectPart(f,33,34,390);
  await page.setViewportSize({width:1024,height:700});
  await wait(current(16)+':focus');
  assert.equal(await page.locator('#partGuide,.partFocus').count(),0);
  await click(subject);
  await expectPart(f,33,34,1024);
  await page.setViewportSize({width:390,height:560});
  await wait(current(16)+':focus');
  assert.equal(await page.locator('#partGuide,.partFocus').count(),0);
  await openLine(f,16,390);
  await click(subject);
  await expectPart(f,33,34,390);
  assert.equal(changes(f),1);
  await click(active);
  await wait('#current [data-word="33"][aria-pressed=true]');
  assert.equal(await page.getAttribute('#current [data-word="1"]','aria-pressed'),'false');
  await click('#bookmark');
  await wait('#bookmark[aria-pressed=true]');
  await click(subject);
  await expectPart(f,33,34,390);
  await back('#back',1);
  await wait(current(16)+':focus');
  await back('#toShelf',2);
  await wait(result+':focus');
  assert.equal(changes(f),3);
  const scope='free', menu=await api('/catalog?scope=free');
  const book=await api('/study',{scope,ticket:menu.ticket,passage:clock});
  assert.equal(book.state.current,'s16');
  assert.deepEqual(book.state.pages.s16,{saved:true,marks:[33],analysis:true,translation:false});
}

async function isolation(f) {
  const {api,open,page,click,wait,host,once,lang}=f;
  await seed(api);
  await open();
  const clear=async()=>{
    await wait('#retry');
    assert.equal(await page.locator('.line,.part,#partGuide,.targetWord,#current button,#points li,#expression b,[data-passage]').count(),0);
    assert(!await page.textContent('#translation'));
    assert(!await page.textContent('#missingNotes'));
    assert(!await page.inputValue('#search'));
    await click('#retry');
  };
  for(const patch of [
    d=>d.sentences[15].structure[2].start=1,
    d=>d.sentences[0].points=d.sentences[1].points,
    d=>d.sentences[0].translation=d.sentences[1].translation,
    d=>d.sentences[0].expressions.push({text:'in',meaning:'misplaced'}),
    d=>d.version='other',
    d=>d.lang=lang==='zh'?'en':'zh',
    d=>delete d.notesHash
  ]) {
    once('/study',reply=>{
      const data=JSON.parse(reply.body);
      patch(data);
      reply.body=JSON.stringify(data);
    });
    await page.fill('#search','C12T5P1');
    await click(result);
    await clear();
    await wait('#openMarks');
  }
  for(const [control,bad,restore] of [
    ['login',[lang,'b'],[lang,'a']],['publish',['gaps'],['original']],
    ['permit',['a',lang,'free',clock,false],['a',lang,'free',clock,true]],
    ['exam',['a',true],['a',false]]
  ]) {
    await click('#openSaved');
    once('/review',()=>host(control,...bad));
    await click('#savedList [data-id=s16]');
    await wait('#retry');
    await host(control,...restore);
    await clear();
    await wait('#openMarks');
  }
  // A delayed study must not overwrite the next scope, even with valid data.
  let release,respond;
  const hold=new Promise(r=>{release=r;});
  const sent=new Promise(r=>{respond=r;});
  once('/study',async()=>{respond();await hold;});
  await page.fill('#search','C12T5P1');
  await click(result);
  await sent;
  await click('#task');
  await wait('#passages button');
  release();
  await click('#passages button');
  await wait(current(1));
  assert.equal(await page.getAttribute('#task','aria-pressed'),'true');
  await openLine(f,1,390);
  await click(subject);
  await host('exam','a',true);
  await wait('#retry');
  await host('exam','a',false);
  await clear();
  await wait('#openMarks');
  await click('#free');
  await wait('#resume');
  await click('#resume');
  await wait(current(21));
  await openLine(f,21,390);
  await click(subject);
  await page.evaluate(()=>dispatchEvent(new Event('pagehide')));
  assert.equal(await page.locator('.line,.part,.partFocus,#partGuide,#current button').count(),0);
  assert.equal(changes(f),0);
}
async function run(browser,lang,test) {
  const f = await fixture(browser,lang);
  try {
    await test(f);
    await f.verify();
    console.log('PASS',test.name,lang);
  } catch(error) {
    console.log(test.name,lang,f.calls.slice(-10), (await f.page.locator('body').innerText()).slice(0,350));
    await f.shot('failure');
    throw error;
  } finally {await f.close();}
}

async function main() {
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const lang of ['zh','en']) for (const test of [editAndResize,reviews,availability,isolation,layouts]) await run(browser,lang,test);
  } finally {await browser.close();}
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},110000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
