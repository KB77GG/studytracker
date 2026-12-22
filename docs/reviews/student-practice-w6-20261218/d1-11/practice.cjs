'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {setTimeout:sleep}=require('node:timers/promises');

module.exports=async function practice({win,wc,lab,input,run,click,wait,see,node,result,mark}){
  const start=performance.now(),{mode}=input,read=mode==='reading';
  const key=async value=>run(`{
    for (const name of ['keydown','keyup'])
      document.activeElement.dispatchEvent(new KeyboardEvent(name,{key:${JSON.stringify(value)},cancelable:true,bubbles:true}));
  }`);
  const focus=async css=>run(node(css)+'.focus({focusVisible:true})');
  result.checks=[];
  async function inspect(step,selector) {
    mark(step);
    for(const [width,height] of [[1024,700],[1280,840]]) {
      win.setSize(width,height);
      await wait('window.innerWidth==='+width);
      await sleep(360);
      await run('Promise.all(document.getAnimations().filter(a=>a.effect.getTiming().iterations===1).map(a=>a.finished.catch(()=>{}))).then(()=>true)');
      await sleep(160); // let the hidden compositor present the final frame
      const ui=await run(`(()=>{
        const root=document.documentElement;
        const action=${node(selector)};
        const r=action.getBoundingClientRect();
        const css=getComputedStyle(action);
        const control=['.sp-hero','.section-h','.day-count','.pv-opt','#spReadContext','.sr-scroll','.pp-left','.pp-lines','.pp-choice','.sp-pairs footer','#spTimer','#spTop','#spBottom','#spProgress','#spActions','#pv-save','#spPlay','#spGrade','#pv-bar'];
        const rail=document.querySelector('#rail');
        const head=document.querySelector('#desk h1');
        const bounds=el=>el.getBoundingClientRect();
        const collision=!!(rail && head && (
          bounds(rail).right>bounds(head).left || bounds(head).right>bounds(document.querySelector('time')).left ||
          bounds(rail.querySelector('.brand')).right>bounds(rail.querySelector('#railToggle')).left &&
          bounds(rail.querySelector('.brand')).bottom>bounds(rail.querySelector('#railToggle')).top));
        const reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
        const motion=[...document.querySelectorAll('#heroGo,.pv-opt,.pv-opt .mark,.pv-verdict .ic,.dv-corrected,.dv-again,.pv-btn')].some(el=>{
          const s=getComputedStyle(el);
          return s.animationName!=='none'||s.transitionDuration.split(',').some(t=>parseFloat(t)>0);
        });
        return {reduce,motion,collision,width:innerWidth,height:innerHeight,token:getComputedStyle(root).getPropertyValue('--sage-action').trim(),
          scrollX:root.scrollWidth-root.clientWidth,scrollY:root.scrollHeight-root.clientHeight,
          edge:[r.x,r.y,r.right,r.bottom].map(Math.round),
          overflow:control.filter(s=>{const e=document.querySelector(s);if(!e?.getClientRects().length)return false;
            const box=e.getBoundingClientRect();return box.x<0||box.right>innerWidth+1||e.scrollWidth>e.clientWidth+1;}),
          radius:css.borderTopLeftRadius,ink:css.color,background:css.backgroundColor,
          outline:css.outline,actionHeight:r.height};
      })()`);
      assert(!ui.collision);
      if(input.reduced) assert(ui.reduce);
      if(ui.reduce) assert(!ui.motion);
      if(!ui.reduce && step==='choice') assert(ui.motion);
      assert.equal(ui.width,width);
      assert(ui.height>=height-34);
      assert.equal(ui.scrollX,0);
      assert.equal(ui.token,'#006e67');
      if(ui.overflow.length) mark('overflow-'+ui.overflow.map(s=>s.slice(1)).join('-'));
      assert.deepEqual(ui.overflow,[]);
      const [x,y,right,bottom]=ui.edge;
      assert(x>=0 && right<=width+1 && right>x && bottom>y);
      assert(y>=0 && bottom<=ui.height+1);
      if(['paper','study'].includes(step))assert.equal(ui.radius,'9px');
      if(['choice','review'].includes(step))assert.equal(ui.background,'rgb(226, 244, 239)');
      if(step==='review')assert(ui.outline.includes('rgb(180, 115, 17)'));
      result.checks.push({step,...ui});
      if(input.visual){
        if(mode==='words') {
          // Hidden macOS windows can keep the first compositor frame after a resize.
          // Invalidate only this hidden surface after the CSS transition has finished.
          await wc.capturePage();
          wc.invalidate();
          await sleep(400);
          await wait(`(()=>{
            const bar=document.querySelector('.pv-railbar');
            return !bar || Math.abs(100*bar.firstElementChild.offsetWidth/bar.offsetWidth - Number(bar.getAttribute('aria-valuenow'))) < .5;
          })()`);
        }
        const shot=await wc.capturePage();
        assert(!shot.isEmpty());
        fs.writeFileSync(path.join(lab,step+'-'+width+'.png'),shot.toPNG());
      }
    }
  }
  const helpers={input,read,run,click,node,see,inspect,wait,focus,key,wc,result,mark};
  if(mode==='desk'){
    await require('./desk.cjs')(helpers);
    result.elapsed=(performance.now()-start)/1000;
    return;
  }
  const link='#practiceAssignedTasks a[href^="/practice/desktop/'+mode+'/"]';
  await see(link);
  assert(await run("!!document.querySelector('body[data-desktop-home]') && !document.querySelector('link[rel=manifest]')"));
  if(read) await inspect('home','#heroGo');
  await click(link);
  if(mode==='words'){
    await require('./words.cjs')(helpers);
  } else {
    await see(read?'#spReadingBar':'#spListeningBar');
    const first=read?'input[data-qid=q3]':'input[data-id=q11]';
    const second=read?'input[data-qid=q4]':'input[data-id=q12]';
    if(!read){
      await wait(node('#submitBtn')+".dataset.listeningReady==='true'");
      await click('#spPlay');
      await wait(node('#audio')+'.currentTime>0.5');
      await click('#spPlay');
      for(const k of ['A','C'])await click('[data-kind="checkbox-set"] input[value='+k+']');
    }
    await run(`{
      const status=document.querySelector('#spProgress #spActions [data-practice-save-status]');
      window.tones={};
      new MutationObserver(()=>{window.tones[status.dataset.tone]=getComputedStyle(status).color;})
        .observe(status,{attributes:true,childList:true});
    }`);
    for(const [css,value] of [[first,read?'April':'Monday'],[second,read?'steel':'museum']]){
      await run(node(css)+'.focus()');
      await wc.insertText(value);
      await wait(node(css)+'.value==='+JSON.stringify(value));
    }
    await wait("!!window.tones.saved");
    result.tones=await run('window.tones');
    assert.equal(result.tones.saving,'rgb(140, 71, 11)');
    assert.equal(result.tones.saved,'rgb(0, 85, 79)');
    assert(await run(node('#spActions')+".innerText.includes('本机')"));
    await inspect('paper','#submitBtn');
    await click('#submitBtn');
    await click('#spConfirm');
    await wait("document.querySelector('body.result-mode[data-receipt] #spGrade')?.textContent.includes('已收卷')");
    assert(await run(node('#spGrade')+".textContent.includes('"+(read?'1 / 2':'3 / 4')+"')"));
    const wrong='#spReview [data-mode=wrong]';
    for(const filter of ['all','wrong']){
      const sel='#spReview [data-mode='+filter+']';
      await run(node(sel)+'.focus({focusVisible:true})');
      await click(sel);
      await wait(node(sel)+".getAttribute('aria-pressed')==='true' && document.activeElement==="+node(sel));
      assert.equal(await run("document.querySelectorAll('#spReview [aria-pressed=true]').length"),1);
    }
    await inspect('review',wrong);
    await require('./review.cjs')(helpers);
  }
  result.elapsed=(performance.now()-start)/1000;
};
