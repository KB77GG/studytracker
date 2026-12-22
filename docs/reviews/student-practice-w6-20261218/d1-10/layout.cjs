'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {setTimeout:sleep}=require('node:timers/promises');

module.exports=async function layout(win,run,lab,result,step) {
  const checks=result.layout??=[];
  for(const [w,h] of [[1024,700],[1280,840]]){
    win.setSize(w,h);
    await sleep(360);
    const geometry=await run(`(()=>{
      const q=sel=>document.querySelector(sel);
      const visible=el=>el && !!el.getClientRects().length;
      const page=document.documentElement;
      const nodes=['#examSchedule a','#examSchedule .tt b','#examSchedule .tt small','#examSchedule .exam-action',
        '#intro','#sound','#pledge','#prepare','#start','#notice','#player','#tabs','#desk footer','#manual',
        '#blocked','#retry','#receipt .scores'];
      const boxes=Object.fromEntries(nodes.flatMap(sel=>{
        const el=q(sel);
        if(!visible(el))return [];
        const {x,y,width,height}=el.getBoundingClientRect();
        return [[sel,[x,y,width,height,el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight].map(Math.round)]];
      }));
      const target=q('#examSchedule .exam-action') || q('#save');
      const color=sel=>getComputedStyle(q(sel)).color;
      const token=getComputedStyle(page).getPropertyValue('--sage-action').trim();
      return {width:innerWidth,height:innerHeight,overflow:page.scrollHeight-page.clientHeight,boxes,token,
        action:getComputedStyle(target).backgroundColor, horizontal:page.scrollWidth-page.clientWidth,
        notice:q('#notice')?color('#notice'):null, lock:q('#reason')?color('#reason'):null,
        pending:q('#save')?.classList.contains('pending')||false};
    })()`);
    const {width,height,overflow,boxes}=geometry;
    assert.equal(width,w);
    if(geometry.horizontal)console.log("CHECK overflow-"+geometry.horizontal+"-"+await run(`[...document.querySelectorAll("*")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,4).map(e=>e.id||e.tagName).join("-")`));
    assert.equal(geometry.horizontal,0);
    assert.equal(geometry.token,'#006e67');
    if(step==='desk')assert.equal(geometry.action,'rgb(226, 244, 239)');
    if(step==='locked')assert.equal(geometry.lock,'rgb(152, 41, 41)');
    if(step==='offline'||step==='recovering')assert.equal(geometry.notice,'rgb(140, 71, 11)');
    assert(height>=h-34);
    for(const [selector,[x,y,bw,bh,dx,dy]] of Object.entries(boxes)) {
      assert(x>=0 && y>=0 && x+bw<=width+1 && y+bh<=height+1 && bw>0 && bh>0,selector);
      assert(dx<=1 && dy<=1,selector);
    }
    if(boxes['#player'] && boxes['#tabs'])assert(boxes['#player'][0]>boxes['#tabs'][0]+boxes['#tabs'][2]);
    if(boxes['#desk footer'])assert.equal(overflow,0);
    if(step==='desk')assert(boxes['#examSchedule .exam-action'] && boxes['#examSchedule .tt b'][2]>300);
    if(step==='receipt')assert(boxes['#receipt .scores']);
    if(step==='reading-check')assert(!boxes['#sound']);
    if(step==='offline')assert(boxes['#manual'] && boxes['#notice']);
    checks.push({step,width,height,overflow,theme:geometry.token,action:geometry.action,footerBottom:boxes['#desk footer']?boxes['#desk footer'][1]+boxes['#desk footer'][3]:null});
    const shot=await win.webContents.capturePage();
    assert(!shot.isEmpty());
    fs.writeFileSync(path.join(lab,step+'-'+w+'.png'),shot.toPNG());
  }
};
