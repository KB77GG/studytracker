'use strict';
const {setTimeout:sleep} = require('node:timers/promises');
const assert = require('node:assert/strict');
module.exports = async function({win,wc,origin,until,request,mark,current,focusEvent,online}) {
  win.setSize(1024,700);
  const run = code=>Promise.race([wc.executeJavaScript(code,true),sleep(3500).then(()=>{throw Error("renderer timeout");})]);
  const node = css=>'document.querySelector('+JSON.stringify(css)+')';
  const wait = (code,timeout)=>until(async()=>!wc.isLoadingMainFrame() && run(code).catch(()=>false),timeout);
  const see = css=>wait('!!'+node(css)+'?.getClientRects().length');
  const click = async css=>{
    await wait('!!'+node(css)+'?.getClientRects().length && !'+node(css)+'.disabled');
    await run(node(css)+'.click()');
  };
  async function fill(key,value) {
    const target=node('[data-answer="'+key+'"]');
    await run(target+'.focus()');
    await wc.insertText(value);
    await wait(target+'.value==='+JSON.stringify(value));
    await wait("document.querySelector('#save').textContent.startsWith('已保存')");
  }
  async function start(listening) {
    await see('#intro');
    assert(await run("document.querySelector('#prepare').getBoundingClientRect().bottom<=innerHeight"));
    mark('minimum-window-preparation-visible');
    assert(await run("document.querySelector('#prepare').disabled && !document.querySelector('[data-answer]')"));
    if (listening) {
      await click('#sound');
      await click('#heard');
      mark('tone-finished-no-premature-start');
    }
    await click('#pledge');
    await click('#prepare');
    await click('#start');
    await see('#desk');
  }
  async function leave(n) {
    win.emit('blur');
    if (n===2) { win.emit('hide'); win.emit('minimize'); }
    await sleep(2340);
    if (n===2) { win.emit('restore'); win.emit('show'); }
    focusEvent(win);
    await wait("document.querySelector('#guard').textContent.includes('离开 "+n+" 次')");
    current();
  }
  const submit=async()=>{await click('#manual');await click('#submit');};
  await click('#examSchedule a');
  await start(true);
  await wait("document.querySelector('#audio').currentTime>0.12");
  assert(await run("document.querySelector('#manual').hidden && !document.querySelector('#audio').controls"));
  await leave(1);
  await wait("document.querySelector('#warning').textContent.includes('继续播放')");
  await wait("document.querySelector('#playing').textContent.includes('Part 2')");
  await fill('q11','Monday');
  mark('native-blur-only-listening-warning-no-interruption');
  const before=await run("document.querySelector('#audio').currentTime");
  wc.reload();
  await see('#desk');
  await wait("document.querySelector('#audio').currentTime>0.1");
  assert(await run("document.querySelector('[data-answer=q11]').value==='Monday'"));
  assert(await run("!document.querySelector('#audio').src.endsWith('/1') && (!document.querySelector('#audio').src.endsWith('/2') || document.querySelector('#audio').currentTime>="+before+")"));
  await click('#tabs button:nth-child(2)');
  assert(await run(`document.querySelector('.unit:not([hidden]) article').getBoundingClientRect().bottom <
    document.querySelector('footer').getBoundingClientRect().top`));
  mark('answer-pane-above-footer');
  await click('[data-answer="q13,q14"][value=A]');
  await click('[data-answer="q13,q14"][value=C]');
  await wait("document.querySelector('#save').textContent.startsWith('已保存')");
  mark('resume-locked-playlist-combined-choice');
  await wait("!document.querySelector('#manual').hidden",20000);
  await submit();
  await start(false);
  await fill('q1','April');
  assert(await run("!document.querySelector('#mark').hidden && document.querySelectorAll('#mark span').length>1"));
  assert(await run(`['copy','cut','paste','drop'].every(type=>!document.dispatchEvent(new CustomEvent(type,{cancelable:true,detail:'private-value'})))`));
  assert(await run("window.open('/practice/desktop/')===null"));
  assert(await run("fetch('/api/practice/tasks').then(()=>false,()=>true)"));
  const here=wc.getURL();
  await run("location.assign('/practice/desktop/')");
  await sleep(180);
  assert.equal(wc.getURL(),here);
  win.emit('blur'); await sleep(140); focusEvent(win);
  await sleep(650);
  mark('clipboard-drop-blocked-transient-blur-navigation-denied');
  await leave(2);
  await see('#blocked');
  assert(await run("document.querySelector('#desk').hidden && document.querySelector('#reason').textContent.includes('锁定')"));
  wc.reload();
  await see('#blocked');
  mark('deduplicated-blur-hide-minimize-reading-lock-reload');
  await request('unlock');
  await see('#desk');
  assert(await run("document.querySelector('[data-answer=q1]').value==='April'"));
  mark('admin-unlock-saved-answer');
  if (!online) {
    await request('offline');
    await submit();
    await wait("document.querySelector('#notice').textContent.includes('待确认')");
    await request('restart');
    wc.reload();
    await see('#desk');
    await wait("document.querySelector('#notice').textContent.includes('尚未收到')");
    mark('lost-submit-offline-restart-receipt-recovery');
    await leave(3);
    await see('#blocked');
    await request('expire');
    mark('relocked-shortened-fixture-deadline');
  } else await submit();
  await see('#receipt');
  assert(await run("document.querySelector('#receipt').textContent.includes('April') && document.querySelector('#receipt').textContent.includes('3 / 7')"));
  wc.reload();
  await see('#receipt');
  await click('#receipt a');
  await click('#examSchedule a');
  await see('#receipt');
  mark('completed-receipt-read-only-reopen');
};
