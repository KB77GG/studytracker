'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = name => readFileSync(require.resolve('../static/js/' + name + '.js'), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

function desk() {
  const path = '/practice/desktop/';
  const body = {dataset:{desktopHome:path, subject:''}, hasAttribute:k=>['data-app-window','data-desk-v2'].includes(k)};
  const document = {body, activeElement:body, querySelector:()=>root, querySelectorAll:()=>[]};
  const control = () => ({focus() {document.activeElement = this;}});
  const root = {
    dataset:{}, hero:control(), events:[],
    dispatchEvent(e) {this.events.push(e.type);},
    setAttribute(k,v) {this[k] = v;},
    set textContent(text) {document.activeElement = body; this.text = text;},
    set innerHTML(text) {this.text = text; this.button = control();},
    querySelector(k) {return k === 'button' ? this.button : k === 'p' ? this : this.hero;},
  };
  let fail = 'tasks', timer, identity = {ok:true, owner_key:'demo'};
  const ctx = {
    document, Event, URLSearchParams, AbortController,
    location:{pathname:path, hash:''}, PracticeAccount:{owner:'demo'},
    DesktopDesk:{}, DesktopTasks:{create(){}}, PracticeResume:{standing(){}},
    PracticeDeskV2:()=>({home:()=>'<a>开始</a>'}), addEventListener(){},
    async fetch(url) {
      return {ok:!url.includes(fail), json:async()=>url.endsWith('/identity') ? identity : {groups:{}, records:[]}};
    },
    setTimeout(fn) {timer = fn;}, clearTimeout(){},
  };
  ctx.window = ctx;
  return {root, document, ctx, setIdentity(data){identity=data;fail='none';},
    run:()=>runInNewContext(source('desk'),ctx), timeout:()=>timer(),
    retry(key) {fail = key; root.button.onclick();}};
}

test('unusable first identity response leaves private data hidden and allows a manual retry', async () => {
  for (const response of [{},null,{ok:false,owner_key:'demo'},{ok:true,owner_key:''}]) {
    const page=desk(), privateNode={hidden:true};
    page.document.querySelectorAll=selector=>selector==='[data-desk-private]' ? [privateNode] : [];
    page.ctx.PracticeAccount.leaveDesk=()=>{page.left=true;};
    page.setIdentity(response);
    page.run();
    await flush();
    assert.equal(page.left,undefined);
    assert.equal(privateNode.hidden,true);
    assert.equal(page.root.events.at(-1),'desk-unavailable');
    page.setIdentity({ok:true,owner_key:'demo'});
    page.retry('none');
    await flush();
    assert.equal(privateNode.hidden,false);
    assert.equal(page.root.events.at(-1),'desk-ready');
  }
});

test('each desktop snapshot failure releases busy and refocuses a fresh retry until success', async () => {
  const page = desk(), {root, document} = page;
  page.run();
  for (const next of ['recent', 'history', 'mock-exams', 'identity', 'no-failure']) {
    await flush();
    assert.equal(root['aria-busy'], 'false');
    assert.equal(root.role, 'alert');
    assert.equal(document.activeElement, root.button);
    assert.equal(root.events.at(-1), 'desk-unavailable');
    page.retry(next);
    assert.equal(root['aria-busy'], 'true');
  }
  await flush();
  assert.equal(root.events.at(-1), 'desk-ready');
  assert.equal(document.activeElement, root.hero);
});

test('a late snapshot cannot overwrite a timeout, nor can a retry take focus from the rail', async () => {
  const page = desk();
  page.run();
  await flush();
  page.retry('no-failure');
  page.timeout();
  await flush();
  assert.equal(page.root.events.includes('desk-ready'), false);
  const rail = {};
  page.retry('history');
  page.document.activeElement = rail;
  await flush();
  assert.equal(page.document.activeElement, rail);
});

function screen(kind) {
  const body = {matches:s=>s.includes('data-desktop-' + kind), append(el) {this.dialog = el;}};
  const nodes = {};
  const el = () => ({
    dataset:{}, setAttribute(k,v) {this[k] = v;}, focus() {document.activeElement = this;},
    showModal() {this.open = true;}, querySelector:query,
  });
  const query = name => nodes[name] ??= el();
  const document = {body, createElement:el, querySelector:query, getElementById:query};
  const location = {count:0, reload() {this.count++;}};
  const ctx = {document, location, window:{}};
  function check() {
    runInNewContext(source('desktop_polish'), ctx);
    assert.equal(body.dialog.open, true);
    assert.equal(body.dialog.role, 'alertdialog');
    assert.match(body.dialog.innerHTML, /href="\/practice\/desktop\/">返回学习桌/);
    assert.equal(document.activeElement, query('button'));
    let prevented = false;
    body.dialog.oncancel({preventDefault(){prevented = true;}});
    assert.ok(prevented);
    document.activeElement.onclick();
    assert.equal(location.count, 1);
  }
  return {ctx, check, query};
}

test('expired desktop sign-in points to the same account and saved local work', () => {
  const {ctx, query} = screen('login');
  let flag = '1';
  ctx.sessionStorage = {
    getItem: key => key === 'desktop-reenter' && flag,
    removeItem(key) { assert.equal(key, 'desktop-reenter'); flag = null; },
  };
  runInNewContext(source('desktop_polish'), ctx);
  const message = query('[data-reentry]').textContent;
  assert.match(message, /登录已失效.*原账号.*这台电脑/);
  assert.doesNotMatch(message, /应用未退出|清除草稿/);
  assert.equal(flag, null);
});

for (const kind of ['reading','listening']) {
  test(kind + ' missing delivery never writes, fetches, overwrites or replays an unfinished draft', async () => {
    const {ctx, check, query} = screen(kind);
    const key = 'paper-v2:demo:' + kind + ':paper:7:1';
    const store = new Map([[key,'{"id":"round","version":"v1"}'],
      [key + ':round:answers','{"1":"draft"}'], [key + ':round:pending','{"answers":{"1":"draft"}}']]);
    const before = new Map(store);
    ctx.location.pathname = '/practice/desktop/' + kind + '/7/paper/1';
    ctx.document.body.dataset = kind === 'reading' ? {desktopReading:''} : {desktopListening:''};
    Object.assign(ctx, {
      crypto:require('node:crypto').webcrypto, performance, URLSearchParams, PracticeAccount:{owner:'demo'},
      fetch:assert.fail, localStorage:{getItem:k=>store.get(k), setItem:assert.fail, removeItem:assert.fail},
    });
    ctx.window = ctx;
    runInNewContext(source('practice_resume'),ctx);
    const start = () => ctx.PracticeResume.create(kind,'paper',7,1,{task_type:'assigned_task'},null,'v1');
    for (let i=0; i<2; ++i) {
      const round = ctx.paperResume = start();
      assert.equal(round.persist,null);
      assert.equal(round.suppress(),true);
      assert.equal(round.delivery.check(assert.fail),true);
      assert.equal(await round.delivery.send('/submit',{}),null);
      round.capture();
      round.restore(assert.fail,assert.fail);
      assert.deepEqual(store,before);
    }
    check();
    assert.equal(query('#submitBtn').disabled, true);
    runInNewContext(source('practice_delivery'),ctx);
    ctx.addEventListener = () => {};
    const resumed = start();
    assert.equal(resumed.key,key + ':round:answers');
    assert.equal(resumed.delivery.waiting(),true);
    assert.deepEqual(store,before);
  });
}

for (const review_only of [false,true]) {
  test('missing word recovery stops before storage and transport, review=' + review_only, () => {
    const {ctx, check, query} = screen('words');
    query('pv-boot').textContent = JSON.stringify({desktop:true,review_only});
    runInNewContext(source('practice_vocabulary_page'),ctx);
    check();
    assert.equal(query('#pv-stage')['aria-busy'],'false');
    assert.equal(query('#pv-save').textContent,'加载失败');
  });
}

// Exercise both sides of the actual retry closure with a synthetic media timeline.
function player() {
  const root = {hasAttribute:()=>true}, document = {body:root,activeElement:root};
  const control = () => ({
    dataset:{}, setAttribute(k,v) {this[k] = v;}, getAttribute(k) {return this[k];},
    removeAttribute(k) {delete this[k];}, focus() {document.activeElement = this;},
    click() {if (!this.disabled) this.onclick();},
  });
  const play = control(), retry = control(), status = control(), bar = control();
  const timers = [];
  const audio = Object.assign(new EventTarget(), {
    src:'demo', readyState:0, error:true, currentTime:6, paused:true, duration:NaN,
    load() {Object.assign(this,{readyState:0,currentTime:0,error:null,duration:NaN}); document.activeElement=root;},
    emit(type) {this.dispatchEvent(new Event(type));},
    metadata() {this.readyState=1; this.duration=30; this.emit('loadedmetadata');},
  });
  const ctx = {
    audio, root, document, player:bar, SagePaper:{}, status, rewind:control(), seek:control(),
    output:null, mute:control(), test:{sections:[{}]}, activeSectionIndex:0, sectionName:()=>'Section 1',
    formatClock:String, listeningClipPlayer:null, proof(){},
    $:s=>({'#spPlay':play, '#spRetry':retry, '#audioGuidanceStatus':{}})[s],
    setTimeout(fn,ms) {const t={fn,ms};timers.push(t);return t;}, clearTimeout(t) {t.cleared=true;},
  };
  const common = source('listening_v2'), gallery = source('desktop_listening_gallery');
  const start = common.indexOf('let source = audio.src');
  const end = common.indexOf("addEventListener('pagehide'",start);
  const handlers = common.slice(start,end) + 'update();';
  const guard = gallery.slice(gallery.indexOf("const play = $('#spPlay')"),gallery.indexOf("review.addEventListener('click'"));
  runInNewContext(guard + '\n' + handlers,ctx);
  retry.focus();
  retry.click();
  return {play,retry,audio,bar,status,document,timers};
}

test('stalled retry releases both controls and ignores late metadata, then seeks once on success', () => {
  const {play,retry,audio,bar,status,document,timers} = player();
  assert.ok(play.disabled && retry.disabled);
  assert.equal(bar['aria-busy'],'true');
  assert.equal(timers[0].ms,8000);
  timers[0].fn();
  assert.equal(bar['aria-busy'],undefined);
  assert.ok(!retry.disabled && !retry.hidden && !play.disabled);
  assert.equal(document.activeElement,retry);
  audio.metadata();
  assert.equal(audio.currentTime,0);
  assert.match(status.textContent,/超时/);
  assert.equal(status.dataset.error,'true');
  retry.click();
  timers[0].fn();
  assert.ok(play.disabled);
  audio.metadata();
  assert.equal(audio.currentTime,6);
  audio.emit('seeked');
  assert.equal(document.activeElement,play);
  assert.ok(!play.disabled && retry.hidden && timers[1].cleared);
  timers[1].fn();
  assert.ok(retry.hidden);
});

test('an error or a hung seek is retryable without stealing focus from an answer', () => {
  const {play,retry,audio,document,timers} = player();
  audio.error = true;
  audio.emit('error');
  assert.equal(document.activeElement,retry);
  retry.click();
  audio.seeking = true;
  audio.metadata();
  timers.at(-1).fn();
  assert.ok(play.disabled);
  const answer = document.activeElement = {};
  timers[1].fn();
  assert.equal(document.activeElement,answer);
  assert.ok(!play.disabled && !retry.hidden && !retry.disabled);
});
