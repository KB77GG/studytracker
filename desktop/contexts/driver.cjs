'use strict';
// One sandboxed offline browser. Every route goes over stdin to a test client.
const assert = require('node:assert/strict');
const {realpathSync,statSync} = require('node:fs');
const {spawn} = require('node:child_process');
const {join, resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,CHROME,D32,T32,TMPDIR,HOME} = process.env;
assert.equal(D32,resolve(__dirname,'../..'));
assert(TMPDIR.startsWith(T32+'/work/tmp/contexts.'));
assert.equal(realpathSync(HOME),join(TMPDIR,'home'));
assert.equal(statSync(HOME).mode & 0o777,0o700);

const sizes = [[320,566],[390,560],[820,710],[1024,700],[1280,780],[1440,960]];
const clock = 'ielts12_test5_p1', bell = 'ielts12_test6_p2', ferry = 'ielts12_test7_p3';
const garden = 'ielts18_test1_p2', notebook = 'ielts18_test2_p1';
const target = '.line[aria-current=true] mark.targetWord', note = '#current button.targetWord';
const row = (pid,id,word) => '#markList button[data-passage="'+pid+'"][data-id="'+id+'"][data-word="'+word+'"]';
const entry = row(bell,'A2',9);
const first = row(clock,'s10',8);
const get = /^\/(?:$|(?:shelf|reader|marks|contexts)\.(?:css|js)$|catalog\?scope=(?:free|task)$)/;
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
  const origin = 'https://'+lang+'.contexts.invalid';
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
  const count = (n,total=8) => page.waitForFunction(([i,t])=>
    document.querySelector('#contextCount')?.textContent===i+' / '+t,[n,total]);
  return {page,lang,api,open,calls,wait,click,shot,back,search,count,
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

async function seed(api) {
  const scope = 'free';
  for (const [passage,marks] of [
    [bell,{A1:[9],A2:[9],A3:[9]}], [ferry,{A3:[2]}], [garden,{A1:[3,6]}],
    [notebook,{A1:[1,9],A2:[32]}],
    [clock,{s01:[10,14],s06:[4],s07:[2],s09:[4],s10:[8],s16:[22,38,44],
      s18:[1],s19:[8],s22:[1],s23:[7],s24:[15],s28:[9],s31:[10]}]
  ]) {
    const catalog = await api('/catalog?scope=free');
    const book = await api('/study',{scope,ticket:catalog.ticket,passage});
    const edit = async (action,extra={}) => Object.assign(book,await api('/change',
      {scope,ticket:book.ticket,revision:book.revision,id:book.state.current,action,...extra}));
    for (const [id,words] of Object.entries(marks)) {
      if (book.state.current!==id) await edit('select',{id});
      for (const word of words) await edit('mark',{word});
    }
    if (passage===clock) {await edit('saved');await edit('select',{id:'s33'});}
  }
}

async function fit(page,...selectors) {
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll(
    'body,header,footer,article,main,section,button,nav,#contextInfo,#markTools,#markList,#study,#lines,#current'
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

async function roundTrip({api,open,wait,click,back,page,calls,search,shot,count,lang}) {
  await seed(api);
  await open();
  assert(!calls.some(p=>['/marks','/locate','/study','/context'].includes(p)));
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C18T2P3');
  await click('#openMarks');
  await wait('#markSearch:focus');
  await page.fill('#markSearch','boa');
  assert(!await page.isVisible('#markList'));
  assert.equal(calls.filter(p=>p==='/marks').length,1);
  await click('#findMark');
  await wait(row(clock,'s09',4));
  await click('#markExact');
  await wait('#markEmpty');
  assert(await page.isChecked('#markExact'));
  await click('#clearMark');
  await wait('#markSearch:focus');
  assert(!await page.isChecked('#markExact'));
  for (const [query,expected] of [['bour',['harbour','harbour.','neighbours']],['hand',['hand.','hand']],
    ['clock',['clock','clock']],['water',['water','water','water.','water']]]) {
    await search(query);
    assert.deepEqual(await page.locator('#markList mark').allTextContents(),expected);
  }
  await search('oat',false);
  await wait(row(clock,'s09',4));
  await click(row(clock,'s09',4));
  await wait(target);
  assert.equal(await page.locator('#contextNav').count(),0);
  await back('#toShelf',1);
  await wait(row(clock,'s09',4)+':focus');
  await search('“ＢoＡＴ.”');
  await wait(first);
  assert.equal(await page.locator('#markList [data-exact=true]').count(),6);
  await click('#markNext');
  await wait(entry);
  assert.equal(await page.locator('#markList [data-exact=false]').count(),1);
  await shot('ranked');
  await click('#markExact');
  await wait(first);
  await click('#markNext');
  await wait(entry);
  for (const [i,[width,height]] of sizes.entries()) {
    await page.setViewportSize({width,height});
    await fit(page,'#markExact','#findMark','#markSearch');
    await page.locator(entry).evaluate(e=>e.scrollIntoView({block:'center'}));
    const before = await page.locator(entry).boundingBox();
    await click(entry);
    await count(7);
    await click('#contextNext');
    await count(8);
    assert(await page.isDisabled('#contextNext'));
    await wait('.line[aria-current=true]:focus');
    await click('#contextPrev');
    await count(7);
    await wait('#contextPrev:focus');
    await page.evaluate(()=>{ for (let i=0;i<5;i++) document.querySelector('#contextPrev').click(); });
    await count(2);
    await wait('.line[data-index="15"][aria-current=true]');
    assert.equal(await page.getAttribute(target,'data-word'),'38');
    await fit(page,target,'#contextPrev','#contextNext','#toShelf');
    await shot('line-'+width);
    if (width<=800) await click(target);
    await wait(note);
    await fit(page,note,'#contextNext','#prev','#next');
    await click('#contextPrev');
    await count(1);
    assert(await page.isDisabled('#contextPrev'));
    await click('#contextNext');
    await count(2);
    await fit(page,note,'#contextNext','#prev','#next');
    await shot('notes-'+width);
    if (width<=800) {
      await back('#back',i%3);
      await wait(target);
      await fit(page,target);
    }
    await back('#toShelf',i%3);
    await wait(entry+':focus');
    assert(await page.isChecked('#markExact'));
    assert.equal(await page.inputValue('#markSearch'),'“ＢoＡＴ.”');
    assert(await page.isDisabled('#markNext'));
    assert(Math.abs((await page.locator(entry).boundingBox()).y-before.y)<=1);
    console.log('PASS',lang,width,'page 2 → 7/8 → 8 → 7 → 2 → 1 → 2 → page 2');
  }
  await click('#clearMark');
  await wait('#markSearch:focus');
  await search('roo');
  await wait(row(garden,'A1',3));
  await click(row(garden,'A1',3));
  await count(1,3);
  await click('#contextNext');
  await count(2,3);
  assert.equal(await page.getAttribute(target,'data-word'),'6');
  await click('#contextNext');
  await count(3,3);
  assert.equal(await page.getAttribute(target,'data-word'),'9');
  await fit(page,target,note);
  await back('#toShelf',2);
  await wait(row(garden,'A1',3)+':focus');
  assert(!calls.includes('/change'));
  await click('#closeMarks');
  await wait('#openMarks:focus');
  assert.equal(await page.inputValue('#search'),'C18T2P3');
  await click('#clearSearch');
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  await wait('#tests [data-test="2"][aria-pressed=true]');
  assert.match(await page.textContent('#resume'),/33/);
}

async function edits({page,api,open,wait,click,search,count,back,calls}) {
  await seed(api);
  await open();
  await click('#openMarks');
  await search('boat');
  await click('#markExact');
  await wait(first);
  await click('#markNext');
  await wait(entry);
  await click(entry);
  await count(7);
  await click('#contextPrev');
  await count(6);
  await click(target);
  await wait(note);
  await click(note);
  await wait('#current [data-word="10"][aria-pressed=false]');
  assert(!await page.isVisible('#contextNav'));
  await back('#back',1);
  await back('#toShelf',2);
  await wait(entry+':focus');
  assert(await page.isDisabled('#markPrev'));
  assert(await page.isChecked('#markExact'));
  await fit(page,entry);
  await click('#markNext');
  const last = row(ferry,'A3',2);
  await wait(last);
  await click(last);
  await count(7,7);
  await click(target);
  await wait(note);
  // Enqueue a change and return immediately, before it has been acknowledged.
  await page.evaluate(()=>{
    document.querySelector('#clear').click();
    window.SageShelf.back();
    window.SageShelf.back();
  });
  await wait(entry+':focus');
  assert(!await page.isVisible('#markNext'));
  assert.equal(await page.locator('#markList button').count(),6);
  await click(first);
  await count(1,6);
  await click(target);
  await wait(note);
  await click('#next');
  await page.waitForSelector('.line[aria-current=true][data-index="10"]',{state:'attached'});
  await click('#contextNext');
  await count(2,6);
  await wait(note);
  await back('#back',2);
  await back('#toShelf',0);
  await wait(first+':focus');
  assert.equal(calls.filter(path=>path==='/change').length,3);
  await click('#closeMarks');
  await wait('#openMarks:focus');
  assert.match(await page.textContent('#resume'),/11/);
  await click('#openSaved');
  await wait('#savedList [data-id=s31]');
  await back('#closeSaved',0);
  await wait('#openMarks');
  await click('#openMarks');
  await search('bolt');
  await click(row(clock,'s16',44));
  await wait(target);
  await click(target);
  await wait(note);
  await click(note);
  await wait('#current [data-word="44"][aria-pressed=false]');
  await back('#back',0);
  await back('#toShelf',1);
  await wait('#markEmpty');
  assert.equal(await page.inputValue('#markSearch'),'bolt');
}

function delayed(once) {
  let release, arrived;
  const pending = new Promise(done=>{release=done;});
  const start = new Promise(done=>{arrived=done;});
  once('/context',async()=>{arrived();await pending;});
  return {start,release};
}

async function race({page,api,open,wait,click,search,count,back,once,calls}) {
  await seed(api);
  await open();
  await click('#openMarks');
  await search('boat');
  await click(first);
  await count(1);
  let slow = delayed(once);
  await click('#contextNext');
  await slow.start;
  await page.evaluate(()=>{
    const next = document.getElementById('contextNext');
    for (let i=0;i<3;i++) next.click();
  });
  slow.release();
  await count(5);
  await click(target);
  await wait(note);
  slow = delayed(once);
  await click('#contextNext');
  await slow.start;
  await back('#back',2);
  slow.release();
  await count(6);
  await wait(target);
  assert(!await page.isVisible(note));
  slow = delayed(once);
  await click('#contextNext');
  await slow.start;
  await click('#contextNext');
  await back('#toShelf',1);
  slow.release();
  await wait(first+':focus');
  assert.equal(calls.filter(path=>path==='/context').length,6);
  assert(!calls.includes('/change'));
  await click(first);
  await count(1);
  slow = delayed(once);
  await click('#contextNext');
  await slow.start;
  await click('#task');
  await wait('#openMarks');
  slow.release();
  await click('#openMarks');
  await wait('#markEmpty');
  assert(!await page.isVisible('#contextNav'));
  assert.equal(await page.inputValue('#markSearch'),'');
}

async function isolation({page,lang,api,open,wait,click,search,count,once,host}) {
  await seed(api);
  await open();
  const clean = async () => {
    await wait('#retry');
    assert.equal(await page.locator('.line,.targetWord,#contextNav,#markList,#markSearch').count(),0);
    assert(!/Lantern|boat|harbour/.test(await page.locator('body').textContent()));
  };
  const prepare = async () => {
    await click('#openMarks');
    await search('boat');
    await click(first);
    await count(1);
  };
  const restart = async () => {await click('#retry');await wait('#openMarks');};
  for (const [control,bad,restore] of [
    ['login',[lang,'b'],[lang,'a']], ['publish',['translation'],['original']],
    ['permit',['a',lang,'free',bell,false],['a',lang,'free',bell,true]],
    ['exam',['a',true],['a',false]]
  ]) {
    await prepare();
    once('/context',()=>host(control,...bad));
    await click('#contextNext');
    await clean();
    await host(control,...restore);
    await restart();
  }
  for (const patch of [
    data=>{data.word=22;}, data=>{data.version='bad';}, data=>{data.revision++;},
    data=>{data.context.index++;}, data=>{data.context.previous.id='s09';},
    data=>{data.state.current='s10';}, data=>{data.source.position=15;},
    data=>{data.sentences[15].sentence=data.sentences[15].sentence.replace('boat','boatbuilder');}
  ]) {
    await prepare();
    once('/context',reply=>{
      const data = JSON.parse(reply.body);
      patch(data);
      reply.body = JSON.stringify(data);
    });
    await click('#contextNext');
    await clean();
    await restart();
  }
  await prepare();
  await host('exam','a',true);
  await clean();
  await host('exam','a',false);
  await restart();
  await prepare();
  await page.evaluate(()=>dispatchEvent(new Event('pagehide')));
  assert.equal(await page.locator('.line,.targetWord,#contextNav,#markSearch').count(),0);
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
    for (const lang of ['zh','en']) for (const test of [roundTrip,edits,race,isolation]) await run(browser,lang,test);
  } finally {await browser.close();}
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},110000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
