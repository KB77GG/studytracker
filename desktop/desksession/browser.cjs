'use strict';
// Use the original offline gate unchanged. Compare observed paths at a hypothetical
// approved origin too, to distinguish origin mismatch from path/method mismatch.
const assert=require('node:assert/strict');
const {run}=require('../deskroutes/offline.cjs');
const {student,here}=require('../studyflow/student.cjs');
const {load,origin,home}=require('./native.cjs');
const freeze=page=>page.evaluate(()=>document.dispatchEvent(new Event('freeze')));
const thaw=page=>page.evaluate(()=>document.dispatchEvent(new Event('resume')));
const root='#deskFree';
async function enter(s,who='A') {
  await s.guest();
  await s.click('#login'+who);
  await s.wait(root);
}
async function read(s) {
  await s.click(root);
  await s.wait('#search');
  await s.page.fill('#search','C12T5P1');
  await s.page.press('#search','Enter');
  await s.wait(here(1));
}

async function traffic(f) {
  const s=student(f), {page,click,wait,once}=s;
  const policy=(await load('policy',{})).get('policy');
  const requests=[], icons=[];
  await s.guest();
  page.on('request',req=>{
    const url=new URL(req.url());
    if (req.resourceType()==='other') {
      icons.push([url.pathname,req.method(),url.search]);
      return;
    }
    requests.push([url.pathname+url.search,req.method(),req.resourceType(),!!req.headers()['x-rehearsal']]);
  });
  let snapshot;
  once('/routes/snapshot',result=>{snapshot=JSON.parse(result.body);});
  await click("#loginA"); await wait(root);
  const deskApi=Object.keys(snapshot.api).sort();
  assert.deepEqual(deskApi,['history?limit=10','identity','mock-exams','recent','tasks'].map(k=>'/api/practice/'+k));
  for (const path of deskApi) {
    assert(policy.allowRequest(origin,origin+path,'GET','xhr'));
    assert(!f.calls.includes(path));
  }
  assert(!policy.pageAllowed(page.url(),origin));
  assert(!policy.allowRequest(origin,origin+'/','GET','mainFrame'));
  const assets=[...new Set(f.calls.filter(p=>/\.(css|js)$/.test(p)))];
  assert.equal(assets.length,39);
  const compatible=assets.filter(p=>policy.allowRequest(origin,origin+p,'GET',p.endsWith('css')?'stylesheet':'script'));
  assert.equal(compatible.length,12);
  assert(compatible.every(p=>p.startsWith('/static/')));
  await click('#taskResults [data-task-id="42"]');
  await wait('#paperHeading');
  await click('#paperBack');
  await wait(root);
  await click(root);
  await click('#keepRecords');
  await wait('#retention[data-kept=true]');
  await page.fill('#search','C12T5P1');
  await page.press('#search','Enter');
  await wait(here(1));
  await s.pick(8);
  await page.goBack();
  await wait('#results button:focus');
  await click('#toDesk');
  await wait('#deskResume');
  assert.equal(s.count('/'),1);
  assert.equal(s.count('/login'),1);
  assert.equal(new URL(page.url()).hash,'');
  once('/logout',()=> 'drop'); // The synthetic server committed; discard only the reply.
  await click('.desk-session a');
  await wait('#tryEntry');
  await s.hidden('#desk');
  await s.hidden('#loginB');
  once('/logout',result=>{assert.equal(result.status,401);});
  await click('#tryEntry');
  await enter(s,'B');
  await s.hidden('#deskResume');
  await click('.desk-session a');
  await enter(s);
  await click('#deskResume');
  await wait(here(8));
  await click('#logout');
  await s.guest();
  assert(icons.length>0);
  for (const item of icons) {
    assert.deepEqual(item,['/static/vendor/lucide/desk.svg','GET','']);
    assert(policy.allowRequest(origin,origin+item[0],item[1],'other'));
    assert(!f.calls.includes(item[0])); // no icon payload served by the fixture
  }
  console.log('Separate static other (desk.svg, no payload)',icons.length);
  const paths=new Set(requests.map(r=>r[0]));
  for (const path of ['/login','/catalog?scope=free','/routes/snapshot','/routes/check',
    '/routes/paper','/study','/change','/retain','/return','/logout','/entry']) assert(paths.has(path),path);
  for (const [path,method,type,bound] of requests) {
    assert.equal(type,'fetch',path);
    assert.equal(bound,!['/entry','/login'].includes(path),path);
    assert(!policy.allowRequest(origin,origin+path,method,'xhr'),path);
  }
  console.log('D43 as desktop xhr, all denied:',[...paths].sort().join(' '),
    'compatible static assets',compatible.length+'/'+assets.length);
}

async function interrupt(f) {
  const s=student(f), {page,wait,control,click,count}=s;
  await enter(s);
  await read(s);
  await s.pick(6);
  await freeze(page);
  await wait('html[data-shield]');
  await s.hidden(here(6));
  s.once('/check',()=> 'drop');
  await thaw(page);
  await page.waitForFunction(()=>/重试|Retrying/.test(document.querySelector('#shield').textContent));
  await s.hidden(here(6));
  await wait(here(6));
  await freeze(page);
  await control('exam','a',true);
  await thaw(page);
  await s.guest();
  assert.equal(count('/logout'),0);
  assert.equal(count('/'),1);
  await click('#loginA');
  await wait('#loginA:enabled');
  await s.hidden(root);
  await control('exam','a',false);
  await enter(s);
  await click('#deskResume');
  await wait(here(6));
  await control('expire',s.lang);
  await s.guest();
  assert.equal(count('/logout'),0);
  await enter(s,'B');
  await read(s);
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  await s.hidden(here(1));
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
  await s.guest();
  assert.equal(count('/logout'),0);
  await enter(s);
  await page.reload();
  await s.guest();
  assert.equal(count('/'),2);
  assert.equal(count('/logout'),0);
}

// Install only the actual click callback selected by preload for HOME.
// Chromium stays at .invalid. There is no new origin, IPC or network permission.
async function anchor(f) {
  const s=student(f), {page,click,wait}=s;
  await enter(s);
  let source;
  await load('preload',{ipcRenderer:{}},{location:new URL(home),
    window:{addEventListener(type,fn,early){
      assert.equal(type,'click'); assert(early); source=fn.toString();
    }}});
  assert(source);
  await page.evaluate("window.addEventListener('click',"+source+",true)");
  const before=page.url();
  if (s.narrow) {
    await click('#menuBtn');
    await click('#who');
    await page.press('#whoMenu a','Enter');
  } else await click('.desk-session a');
  await page.waitForFunction(()=>!document.querySelector('#loginA').disabled &&
    !document.querySelector('#signIn').hidden && !window.SageResume.active());
  await wait('body > [role=status]:text("正在退出账号")');
  assert.equal(await page.evaluate(()=>document.body.style.visibility),'hidden');
  await s.hidden('#loginA');
  assert.equal(page.url(),before);
  assert.equal(s.count('/logout'),1);
  assert.equal(s.count('/practice/desktop/logout'),0);
}

run([[traffic,'zh',1280,800],[interrupt,'zh',1280,800],[interrupt,'en',1024,700],
     [anchor,'zh',1280,800],[anchor,'zh',480,560]]).catch(error=>{console.error(error);process.exitCode=1;});
