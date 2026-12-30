'use strict';
// Offline renderer with a private stdin pipe, no background server or host routes.
const assert = require('node:assert/strict');
const {realpathSync,statSync} = require('node:fs');
const {spawn} = require('node:child_process');
const {join,resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {P,CHROME,D31,T31,TMPDIR,HOME} = process.env;
assert.equal(D31, resolve(__dirname, '../..'));
assert(TMPDIR.startsWith(T31 + '/work/tmp/marks.'));
assert.equal(realpathSync(HOME), join(TMPDIR, 'home'));
assert.equal(statSync(HOME).mode & 0o777, 0o700);
const allowed = {
  GET:['/', '/reader.css', '/shelf.css', '/marks.css', '/reader.js', '/shelf.js', '/marks.js',
    '/catalog?scope=free','/catalog?scope=task'],
  POST:['/study','/check','/change','/return','/saved','/review','/marks','/locate']
};
const sizes = [[320,600],[390,560],[820,800],[1024,700],[1280,780],[1440,960]];
const clock = 'ielts12_test5_p1', garden = 'ielts18_test1_p2', notebook = 'ielts18_test2_p1';
const hit = (pid, word) => '#markList button[data-passage="'+pid+'"][data-word="'+word+'"]';
const selected = '.line[aria-current=true]';
const target = selected+' mark.targetWord';
const current = '#current .targetWord';
const wordButton = i => '#current button[data-word="'+i+'"]';

function bridge(lang) {
  const child = spawn(P,['-IB',join(__dirname,'bridge.py')],{stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const closed = new Promise(done => child.once('exit',done));
  let queue = Promise.resolve();
  function send(packet) {
    queue = queue.then(async () => {
      child.stdin.write(JSON.stringify({lang,...packet})+'\n');
      const line = await lines.next();
      assert(!line.done);
      return JSON.parse(line.value);
    });
    return queue;
  }
  const host = async (control,...args) => assert.deepEqual(await send({control,args}),{ok:true});
  const api = async (path,body) => {
    const r = await send({path,body,method:body ? 'POST':'GET'});
    assert.equal(r.status,200,path);
    return JSON.parse(r.body);
  };
  return {send,host,api,async close(){child.stdin.end();assert.equal(await closed,0);}};
}

async function seed(api, passage, id, words, resume, saved = false) {
  const scope = 'free';
  const catalog = await api('/catalog?scope=free');
  const book = await api('/study',{scope,ticket:catalog.ticket,passage});
  const edit = async(action,extra={}) => {
    const {ticket,revision,state} = book;
    Object.assign(book,await api('/change',{scope,ticket,revision,id:state.current,action,...extra}));
  };
  if (book.state.current !== id) await edit('select',{id});
  for (const word of words) await edit('mark',{word});
  if (saved) await edit('saved');
  if (resume) await edit('select',{id:resume});
}

async function run(browser,lang,test) {
  const pipe = bridge(lang);
  const context = await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:390,height:560}});
  const page = await context.newPage();
  page.setDefaultTimeout(4500);
  const origin = 'https://'+lang+'.marks.invalid';
  const calls = [], errors = [];
  let intercept;
  page.on('pageerror',error => errors.push(String(error)));
  await context.route('**/*',async route => {
    try {
      const req = route.request(), url = new URL(req.url());
      const method = req.method(), path = url.pathname + url.search, body = req.postDataJSON();
      assert.equal(url.origin,origin);
      assert(allowed[method]?.includes(path),path);
      assert(!req.headers().authorization && !req.headers().cookie);
      if (body) {
        assert(!/account|markPlace|position|sentence|test2_reading|bookTitle|C18T2P3/.test(JSON.stringify(body)));
        assert.equal(Object.hasOwn(body,'query'),path === '/marks');
      }
      calls.push(path);
      const reply = await pipe.send({method,path,body});
      assert.equal(reply.headers['cache-control'],'private, no-store');
      assert(!reply.body.includes('PRIVATE_SENTINEL'));
      if (intercept?.path === path) {
        const {apply} = intercept;
        intercept = null;
        await apply(reply);
      }
      await route.fulfill(reply);
    } catch(error) {
      if (!page.isClosed()) errors.push(String(error));
      await route.abort().catch(()=>{});
    }
  });
  const click = q => page.locator(q).click();
  const wait = q => page.locator(q).waitFor({state:'visible'});
  const key = k => page.keyboard.press(k);
  const shot = file => page.screenshot({path:join(TMPDIR,lang+'-'+file+'.png'),fullPage:true});
  const open = async () => {await page.goto(origin+'/'); await wait('#openMarks');};
  const back = async (button,mode) => {
    if (mode === 0) await click(button);
    else if (mode === 1) await key('Escape');
    else assert.equal(await page.evaluate(()=>window.SageShelf.back()),true);
  };
  const query = async term => {await page.fill('#markSearch',term); await key('Enter');};
  const moved = () => calls.filter(path => path === '/change').length;
  try {
    await test({page,lang,click,wait,key,open,back,query,calls,moved,shot,api:pipe.api,host:pipe.host,
      once(path,apply){intercept={path,apply};}});
    assert.match(page.url().slice(origin.length),/^\/(#(free|task))?$/);
    assert.deepEqual(await context.cookies(),[]);
    assert.deepEqual(await page.evaluate(async()=>[localStorage.length,sessionStorage.length,
      (await indexedDB.databases()).length,(await caches.keys()).length]),[0,0,0,0]);
    assert.deepEqual(errors,[]);
    console.log('PASS',lang,test.name);
  } catch(error) {
    console.log(test.name,errors,await page.locator('body').innerText().then(v=>v.slice(0,250)));
    await shot('failure');
    throw error;
  } finally {
    await context.close();
    await pipe.close();
  }
}

async function fit(page) {
  const bad = await page.evaluate(()=>[...document.querySelectorAll(
    'body,header,footer,article,main,section,button,nav,#markTools,#markList,#study,#lines,#current,.part'
  )].filter(e=>e.scrollWidth>e.clientWidth+1 || e.getBoundingClientRect().right>innerWidth+1)
    .map(e=>[e.id||e.className,e.scrollWidth,e.clientWidth]));
  assert.deepEqual(bad,[]);
}

async function visible(page,selector) {
  const r = await page.locator(selector).evaluate(node=>{
    const a = node.getBoundingClientRect();
    const hit = document.elementFromPoint((a.left+a.right)/2,(a.top+a.bottom)/2);
    return [a.top,a.bottom,innerHeight,node.contains(hit)];
  });
  assert(r[0]>=0 && r[1]<=r[2]+1 && r[3],selector+' clipped '+r);
}

async function samePlace(page,selector,expected) {
  await page.locator(selector+':focus').waitFor();
  const box = await page.locator(selector).boundingBox();
  assert(Math.abs(expected-box.y)<=1,'y '+expected+' -> '+box.y);
}

async function roundTrip({api,open,page,click,wait,back,moved,query,shot,calls}) {
  await seed(api,garden,'A1',[3,6]);
  await seed(api,notebook,'A1',[9]);
  await seed(api,clock,'s16',[3,6,18,22,25,30,38,44],'s33',true);
  await open();
  assert(!calls.some(p=>['/study','/marks','/saved'].includes(p)));
  await click('#covers [data-book="cambridge-18"]');
  await click('#tests [data-test="2"]');
  await page.fill('#search','C18T2P3');
  await click('#openMarks');
  await wait('#markNext');
  for (const [i,[width,height]] of sizes.entries()) {
    await page.setViewportSize({width,height});
    const narrow = width<=800, mode = i%3;
    await fit(page);
    if (i === 0) await click('#markNext');
    const row = hit(clock,44);
    await wait(row);
    await page.locator(row).evaluate(b=>b.scrollIntoView({block:'center'}));
    const y = (await page.locator(row).boundingBox()).y;
    await shot('list-'+width);
    await click(row);
    await wait(target);
    await fit(page);
    assert.equal(await page.locator(target).getAttribute('data-word'),'44');
    assert.equal(await page.textContent(target),'bolt.');
    assert.equal(await page.locator(selected+' mark').count(),8);
    await visible(page,target);
    await shot('text-'+width);
    if (narrow) await click(target);
    await wait(current);
    assert.equal(await page.locator(current).getAttribute('data-word'),'44');
    await visible(page,current);
    await fit(page);
    if (narrow) {
      await shot('notes-'+width);
      await back('#back',mode);
      await wait(target);
      await visible(page,target);
    }
    await back('#toShelf',mode);
    await samePlace(page,row,y);
    assert.equal(await page.isDisabled('#markNext'),true);
    assert.equal(moved(),0);
  }
  await page.fill('#markSearch','roof');
  assert.equal(await page.isVisible('#markList'),false);
  await query('“RoOf.”');
  await wait(hit(garden,6));
  assert.deepEqual(await page.locator('#markList mark').allTextContents(),['roof','roof','roof.']);
  await shot('roof');
  for (const [i,[width,height]] of sizes.entries()) {
    await page.setViewportSize({width,height});
    const row = hit(garden,i%2 ? 3 : 6);
    await page.locator(row).evaluate(b=>b.scrollIntoView({block:'center'}));
    const y = (await page.locator(row).boundingBox()).y;
    await click(row);
    await wait(target);
    await visible(page,target);
    await fit(page);
    assert.equal(await page.locator(selected+' mark').count(),2);
    assert.equal(await page.locator(target).getAttribute('data-word'),i%2?'3':'6');
    if (width<=800) {
      await click(target);
      await wait(current);
      await visible(page,current);
      await back('#back',i%3);
      await wait(target);
    }
    await back('#toShelf',i%3);
    await samePlace(page,row,y);
    assert.equal(await page.inputValue('#markSearch'),'“RoOf.”');
  }
  assert.equal(moved(),0);
  await query('roofs');
  await wait('#markEmpty');
  await back('#clearMark',1);
  await wait('#markNext');
  await back('#closeMarks',2);
  await wait('#openMarks:focus');
  assert.equal(await page.inputValue('#search'),'C18T2P3');
  await back('#clearSearch',0);
  await wait('#covers [data-book="cambridge-18"][aria-pressed=true]');
  await wait('#tests [data-test="2"][aria-pressed=true]');
  assert.match(await page.textContent('#resume'),/33/);
}

async function mutations({page,api,open,click,wait,back,moved,query,shot}) {
  await seed(api,clock,'s16',[3,6,18,22,25,38,44],'s33',true);
  await open();
  await click('#openMarks');
  await wait('#markNext');
  await click('#markNext');
  await wait(hit(clock,44));
  await click(hit(clock,44));
  await wait(target);
  await click(target);
  await wait(current);
  await click(current);
  await wait(wordButton(44)+'[aria-pressed=false]');
  await back('#back',2);
  await wait('main:not(.analyzing) '+selected);
  await back('#toShelf',1);
  await wait(hit(clock,38)+':focus');
  assert.equal(await page.locator('#markList button').count(),6);
  assert.equal(await page.isVisible('#markNext'),false);
  assert.equal(moved(),1);
  await query('water');
  await wait(hit(clock,22));
  await click(hit(clock,22));
  await wait(target);
  await click(target);
  await wait(current);
  await click('#clear');
  await wait(wordButton(22)+'[aria-pressed=false]');
  await back('#back',1);
  await wait('#toShelf');
  await back('#toShelf',0);
  await wait('#markEmpty');
  assert.equal(await page.inputValue('#markSearch'),'water');
  await click('#clearMark');
  await wait('#markSearch:focus');
  assert.equal(await page.inputValue('#markSearch'),'');
  await shot('empty');
  await back('#closeMarks',1);
  await wait('#openMarks:focus');
  assert.match(await page.textContent('#resume'),/16/);
  await click('#openSaved');
  await wait('#savedList [data-id=s16]');
  await back('#closeSaved',0);
  await wait('#openSaved:focus');
  await click('#resume');
  await wait('.line[data-index="15"][aria-current=true]');
  await click(selected);
  await wait('#study');
  await click(wordButton(0));
  await wait(wordButton(0)+'[aria-pressed=true]');
  await back('#back',0);
  await wait('#toShelf');
  await back('#toShelf',2);
  await wait('#openMarks');
  await click('#openMarks');
  await wait(hit(clock,0));
  await click(hit(clock,0));
  await wait(target);
  await click(target);
  await wait(current);
  await click('#next');
  await page.waitForSelector('.line[data-index="16"][aria-current=true]',{state:'attached'});
  assert.equal(await page.locator('#current .targetWord').count(),0);
  await back('#back',2);
  await wait('#toShelf');
  await back('#toShelf',2);
  await wait(hit(clock,0)+':focus');
  await back('#closeMarks',2);
  await wait('#openMarks');
  assert.match(await page.textContent('#resume'),/17/);
  assert.equal(moved(),5);
}

async function isolation({lang,api,open,page,click,wait,once,host,query,back}) {
  await seed(api,clock,'s16',[22,38]);
  const clean = async () => {
    await wait('#retry');
    assert.equal(await page.locator('#markSearch, .line, .targetWord').count(),0);
    assert(!/Lantern|water|boat/.test(await page.locator('body').textContent()));
  };
  const restart = async () => {await click('#retry');await wait('#openMarks');};
  await open();
  once('/marks',()=>host('login',lang,'b'));
  await click('#openMarks');
  await clean();
  await restart();
  await click('#openMarks');
  await wait('#markEmpty');
  await host('login',lang,'a');
  await clean();
  await restart();
  await click('#openMarks');
  await wait(hit(clock,22));
  once('/locate',()=>host('permit','a',lang,'free',clock,false));
  await click(hit(clock,22));
  await clean();
  await host('permit','a',lang,'free',clock,true);
  await restart();
  await click('#openMarks');
  await wait(hit(clock,22));
  await query('water');
  await wait(hit(clock,22));
  await click(hit(clock,22));
  await wait(target);
  once('/marks',()=>host('publish','translation'));
  await back('#toShelf',1);
  await clean();
  await restart();
  await click('#openMarks');
  await wait('#markEmpty');
  await host('publish','original');
  await clean();
  await restart();
  await click('#openMarks');
  await wait(hit(clock,22));
  await click(hit(clock,22));
  await wait(target);
  await host('exam','a',true);
  await clean();
  await host('exam','a',false);
  await restart();
  await click('#openMarks');
  await wait(hit(clock,22));
  let release, notify;
  const held = new Promise(done=>{release=done;});
  const started = new Promise(done=>{notify=done;});
  once('/locate',async()=>{notify();await held;});
  await click(hit(clock,38));
  await started;
  await click('#task');
  await wait('#openMarks');
  release();
  await click('#openMarks');
  await wait('#markEmpty');
  assert.equal(await page.locator('.targetWord').count(),0);
  await click('#free');
  await wait('#openMarks');
  await click('#openMarks');
  await wait(hit(clock,38));
  await page.evaluate(()=>dispatchEvent(new Event('pagehide')));
  assert.equal(await page.locator('#markSearch, .line, #markList').count(),0);
}

async function misaligned({api,open,page,click,wait,once}) {
  await seed(api,clock,'s16',[22,38]);
  await open();
  for (const mutate of [
    data=>{data.word=38;},data=>{data.revision++;},data=>{data.version='other';},
    data=>{data.state.pages.s16.marks=[38];},data=>{data.sentences[15].sentence='Wrong text';},
    data=>{data.state.current='s17';},data=>{delete data.paragraphs;}
  ]) {
    await click('#openMarks');
    await wait(hit(clock,22));
    once('/locate',reply=>{
      const data = JSON.parse(reply.body);
      mutate(data);
      reply.body = JSON.stringify(data);
    });
    await click(hit(clock,22));
    await wait('#retry');
    assert.equal(await page.locator('.line, #markList, .targetWord').count(),0);
    await click('#retry');
    await wait('#openMarks');
  }
}

async function main() {
  const browser = await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
      '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  console.log('Chromium',browser.version(),'private captures',TMPDIR);
  try {
    for (const lang of ['zh','en']) for (const test of [roundTrip,mutations,isolation,misaligned]) await run(browser,lang,test);
  } finally {
    await browser.close();
  }
}
const deadline = setTimeout(()=>{throw new Error('Offline tests timed out');},100000);
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
