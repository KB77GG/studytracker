'use strict';
// The test may show its own nonfocusable, click-through window. It cannot activate the app.
const {setTimeout:sleep}=require('node:timers/promises');
const assert=require('node:assert/strict');

module.exports=({win,run,wait,native,result,until})=>{
  assert(native && !win.isFocusable() && !win.isVisible());
  win.setIgnoreMouseEvents(true);
  win.setSize(1024,700);
  const epoch=performance.now();
  const trace=result.nativeTrace=[];
  result.renderer=[];
  function snapshot(event) {
    trace.push({ms:Math.round(performance.now()-epoch),event,
      visible:win.isVisible(),minimized:win.isMinimized(),focused:win.isFocused()});
    console.log('CHECK '+[event,Number(win.isVisible()),Number(win.isMinimized()),Number(win.isFocused())].join('-'));
    assert(!win.isFocused());
  }
  for(const name of ['show','hide','minimize','restore','blur','focus']){
    win.on(name,()=>snapshot(name));
  }
  snapshot('initial');
  async function begin(){
    await run(`(()=>{
      const signals=window.d18Signals=[];
      const start=performance.now();
      const record=(source,away)=>signals.push({ms:Math.round(performance.now()-start),source,away});
      window.addEventListener('exam-focus',e=>record('preload',e.detail));
      document.addEventListener('visibilitychange',()=>record('document',document.hidden));
    })()`);
    win.setOpacity(.27);
    if(!win.isVisible()) win.showInactive();
    await until(()=>win.isVisible()&&!win.isMinimized(),4000);
    snapshot('shown');
    await sleep(450);
  }
  async function quiet(){
    win.setOpacity(0);
    result.renderer.push(await run('window.d18Signals'));
  }
  async function leave(count,ms,transient=false,offline=false){
    const minimize=count===2 && ms<60000;
    const start=trace.length;
    const offset=await run('window.d18Signals.length');
    snapshot(minimize?'call-minimize':'call-hide');
    if(minimize) win.minimize();
    else win.hide();
    await until(()=>minimize?win.isMinimized():!win.isVisible(),4000);
    snapshot('away');
    await sleep(ms);
    snapshot(minimize?'call-restore':'call-showInactive');
    if(minimize) win.restore();
    else win.showInactive();
    await until(()=>win.isVisible()&&!win.isMinimized(),4000);
    snapshot('returned');
    await sleep(500);
    for(const t of await run('window.d18Signals')) console.log('CHECK '+t.source+'-'+Number(t.away));
    const observed=trace.slice(start).map(t=>t.event);
    if(minimize) assert(observed.includes('minimize') && observed.includes('restore'));
    const ipc=await run('window.d18Signals.slice('+offset+').filter(e=>e.source==="preload").map(e=>e.away)');
    assert(ipc.includes(true) && ipc.at(-1)===false);
    if(transient || offline) await sleep(600);
    if(!offline) await wait("document.querySelector('#guard').textContent.includes('离开 "+count+" 次')",10000);
  }
  return {begin,quiet,leave};
};
