'use strict';
const {setTimeout:sleep}=require('node:timers/promises');
const assert=require('node:assert/strict');

module.exports=({win,run,wait,native,result,until})=>{
  async function begin(){
    assert(!native);
  }
  async function quiet(){}
  async function leave(count,ms,transient=false,offline=false){
    assert(!native);
    win.emit('hide');
    win.emit('minimize');
    await sleep(ms);
    win.emit('restore');
    win.emit('show');
    if (transient) await sleep(650);
    if (!offline) await wait("document.querySelector('#guard').textContent.includes('离开 "+count+" 次')",75000);
  }
  return {begin,quiet,leave};
};
