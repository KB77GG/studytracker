#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../../.."
node - <<'JS'
const {createLockedPlaylist}=require('./static/js/simulation_audio.js');
const assert=require('node:assert/strict');
(async()=>{
  const out={};
  for (const abort of ['metadata','playing','error','control']) {
    const a=new EventTarget(),log=out[abort]=[];
    let release;
    a.play=()=>{log.push('play');return new Promise(r=>{release=r;});};
    const p=createLockedPlaylist({audio:a,resources:[{url:'synthetic'}],onSectionChange:()=>log.push('part'),onState:s=>log.push(s),onError:()=>log.push('onError')});
    const work=p.loadSection(0,4);
    a.readyState=1;a.duration=10;
    a.dispatchEvent(new Event(abort==='error'?'error':'loadedmetadata'));
    if(abort==='playing'||abort==='control')await Promise.resolve();
    if(abort!=='control')p.destroy();
    await Promise.resolve();release?.();
    const ok=await work;
    log.push(ok);
  }
  console.log(JSON.stringify(out));
  assert.deepEqual(out,{metadata:[false],playing:['part','play',false],error:[false],control:['part','play','playing',true]});
})()
JS
