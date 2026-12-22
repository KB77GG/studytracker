'use strict';
// The synthetic inputs go into Electron emitters. Keep production IPC, preload,
// clock, network, media, journal and server decisions in the loop.
const {powerMonitor,app}=require('electron');
const {setTimeout:sleep}=require('node:timers/promises');
const assert=require('node:assert/strict');

module.exports=function lifecycle({win,wc,systemFocus,run,wait,result,offline,restart,clock,audioSample,capture,mark,change}) {
  const log=result.lifecycle??=[];
  const edge=name=>{
    assert(!win.isVisible() && !win.isFocusable() && !win.isFocused());
    const target=['suspend','resume','lock-screen','unlock-screen'].includes(name)?powerMonitor:win;
    if(name==='focus'){
      // Electron's own focus relay emits app.browser-window-focus. Never
      // synthesize app activation. Call only the newly attached listeners.
      const local=win.listeners('focus').filter(fn=>!systemFocus.has(fn));
      assert.equal(local.length,2);
      for (const handler of local) handler.call(win);
    } else assert(target.emit(name));
    log.push(name);
  };
  const protectedUI="document.querySelector('#desk').inert && document.querySelector('#audio').paused && !document.querySelector('#confirm').open";
  const playing="!document.querySelector('#desk').inert && !document.querySelector('#audio').paused && document.querySelector('#audio').currentTime>0";
  const count=n=>wait("document.querySelector('#guard').textContent.includes('离开 "+n+" 次')");
  async function pauseRenderer(ms) {
    const pid=wc.getOSProcessId();
    assert(pid>1 && app.getAppMetrics().some(m=>m.pid===pid && m.type==='Tab' && m.sandboxed));
    process.kill(pid,'SIGSTOP');
    try { await sleep(ms); } finally { process.kill(pid,'SIGCONT'); }
    log.push({rendererPausedMs:ms});
  }
  async function wake(){
    const initial=await audioSample(), before=await clock();
    assert.equal(initial.part,1);
    await offline();
    edge('blur');edge('minimize');edge('hide');edge('lock-screen');edge('suspend');
    await wait(protectedUI);
    await pauseRenderer(7100);
    edge('resume');edge('resume');edge('restore');edge('show');
    await sleep(180);
    assert(await run(protectedUI));
    edge('unlock-screen');
    await sleep(200);
    assert(await run(protectedUI));
    edge('focus');
    await wait(protectedUI+" && document.querySelector('#notice').textContent.includes('联网核验')");
    await capture('recovering');
    const n=result.ranges.length;
    await restart();
    await wait(playing);
    const after=await audioSample(), left=await clock();
    assert(after.part>=2 && after.offset>0 && after.rate===1 && before-left>=7);
    assert(!result.ranges.slice(n).includes(1));
    await count(1);
    log.push({initial,before,after,left});
    mark('checked-wake');
    // A response from before the second suspension may not release the gate.
    await run(`{
      const normal=window.fetch;
      window.fetch=async (...args)=>{
        const response=await normal(...args);
        if(!String(args[0]).endsWith('/resume'))return response;
        window.fetch=normal;
        return new Promise(resolve=>{window.releaseWake=()=>resolve(response);});
      };
      void 0;
    }`);
    edge('resume');
    await wait("!!window.releaseWake");
    edge('suspend');
    await sleep(100);
    await run('window.releaseWake()');
    await sleep(2250);
    assert(await run(protectedUI));
    edge('resume');
    await wait(playing);
    await count(2);
    mark('stale-reply-held');
    edge('blur');
    await sleep(280);
    edge('focus');
    await sleep(250);
    await wait(playing);
    await count(2);
    edge('blur');
    await sleep(2350);
    assert(await run("!document.querySelector('#audio').paused && document.querySelector('#desk').inert"));
    edge('focus');
    await wait(playing);
    await count(3);
    assert(await run("document.querySelector('#blocked').hidden && document.querySelector('#warning').textContent.includes('继续播放')"));
    mark('listening-warning-only');
  }
  async function lock(){
    await count(3);
    const before=await clock();
    await pauseRenderer(4500);
    await wait("document.querySelector('#notice').textContent.includes('已恢复作答') && !document.querySelector('#desk').inert");
    await count(3);
    assert(before-await clock()>=4);
    mark('gap-alone-no-lock');
    edge('lock-screen');edge('blur');edge('suspend');
    await wait(protectedUI);
    await sleep(2150);
    edge('unlock-screen');edge('focus');
    await sleep(250);
    assert(await run(protectedUI));
    edge('resume');
    await count(4);
  }
  async function sleepPastDeadline() {
    await offline();
    await change();
    await run("document.querySelector('#manual').click()");
    await wait("document.querySelector('#confirm').open");
    (result.edges??=[]).push(Date.now());
    edge('suspend');edge('lock-screen');
    await wait(protectedUI);
    const left=await clock();
    assert(left>8);
    await pauseRenderer(left*1000+1000);
    edge('resume');
    await wait(protectedUI+" && document.querySelector('#clock').textContent==='00:00'");
    edge('unlock-screen');
    await sleep(400);
    assert(await run(protectedUI));
    result.freezes=(result.freezes||0)+1;
    await restart();
  }
  return {wake,lock,sleepPastDeadline};
};
