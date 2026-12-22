'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {setTimeout:sleep}=require('node:timers/promises');

module.exports=async function practice({win,wc,lab,input,run,click,wait,see,node,result,mark}){
  const start=performance.now(),{mode}=input,read=mode==='reading';
  result.checks=[];
  async function inspect(step,selector) {
    mark(step);
    for(const [width,height] of [[1024,700],[1280,840]]) {
      win.setSize(width,height);
      await sleep(300);
      const ui=await run(`(()=>{
        const root=document.documentElement;
        const action=${node(selector)};
        const r=action.getBoundingClientRect();
        const css=getComputedStyle(action);
        const control=['#spTimer','#spTop','#spBottom','#spProgress','#spActions','#pv-save','#spPlay','#spGrade','#pv-bar'];
        return {width:innerWidth,height:innerHeight,token:getComputedStyle(root).getPropertyValue('--sage-action').trim(),
          scrollX:root.scrollWidth-root.clientWidth,scrollY:root.scrollHeight-root.clientHeight,
          edge:[r.x,r.y,r.right,r.bottom].map(Math.round),
          overflow:control.filter(s=>{const e=document.querySelector(s);if(!e?.getClientRects().length)return false;
            const box=e.getBoundingClientRect();return box.x<0||box.right>innerWidth+1||e.scrollWidth>e.clientWidth+1;}),
          radius:css.borderTopLeftRadius,ink:css.color,background:css.backgroundColor,
          outline:css.outline,actionHeight:r.height};
      })()`);
      assert.equal(ui.width,width);
      assert(ui.height>=height-34);
      assert.equal(ui.scrollX,0);
      assert.equal(ui.token,'#006e67');
      if(ui.overflow.length) mark('overflow-'+ui.overflow.map(s=>s.slice(1)).join('-'));
      assert.deepEqual(ui.overflow,[]);
      const [x,y,right,bottom]=ui.edge;
      assert(x>=0 && right<=width+1 && right>x && bottom>y);
      if(['paper','review'].includes(step))assert(y>=0 && bottom<=ui.height+1);
      if(['paper','study'].includes(step))assert.equal(ui.radius,'9px');
      if(['choice','review'].includes(step))assert.equal(ui.background,'rgb(226, 244, 239)');
      if(step==='review')assert(ui.outline.includes('rgb(180, 115, 17)'));
      result.checks.push({step,...ui});
      if(input.visual){
        const shot=await wc.capturePage();
        assert(!shot.isEmpty());
        fs.writeFileSync(path.join(lab,step+'-'+width+'.png'),shot.toPNG());
      }
    }
  }
  const link='#practiceAssignedTasks a[href^="/practice/desktop/'+mode+'/"]';
  await see(link);
  assert(await run("!!document.querySelector('body[data-desktop-home]') && !document.querySelector('link[rel=manifest]')"));
  await click(link);
  if(mode==='words'){
    const stage=name=>wait(node('#pv-stage')+'?.dataset.studyState==="'+name+'" && !document.querySelector("#pv-bar [aria-busy=true]")');
    const primary='#pv-bar [data-action=primary]';
    await stage('review_gate');
    await click(primary);
    await stage('review_question');
    const choose=async correct=>{
      const index=await run(`[...document.querySelectorAll('.pv-option-label')].findIndex(el=>(el.textContent.trim()==='得到')===${correct})`);
      assert(index>=0);
      await click('[data-option="'+index+'"]');
    };
    await choose(false);
    await inspect('choice','.pv-opt[aria-checked=true]');
    await click(primary);
    await stage('review_feedback');
    await inspect('feedback',primary);
    await click(primary);
    await stage('review_correction');
    await choose(true);
    await click(primary);
    await stage('familiarity');
    await inspect('study',primary);
    await click(primary);
    await wait(node('.pv-headword')+"?.textContent==='benefit'");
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
    await click(read?'#spReadDeep':'.sp-pairs-open');
    await see(read?'#spReadDialog[open]':'dialog.sp-pairs[open]');
    await inspect('detail',read?'#spReadClose':'.sp-pairs[open] button');
  }
  result.elapsed=(performance.now()-start)/1000;
};
