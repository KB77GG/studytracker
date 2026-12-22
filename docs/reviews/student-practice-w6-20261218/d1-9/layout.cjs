'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {setTimeout:sleep}=require('node:timers/promises');

module.exports=async function layout(win,run,lab,result,step) {
  const checks=result.layout??=[];
  for(const [w,h] of [[1024,700],[1280,840]]){
    win.setSize(w,h);
    await sleep(175);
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
      return {width:innerWidth,height:innerHeight,overflow:page.scrollHeight-page.clientHeight,boxes};
    })()`);
    const {width,height,overflow,boxes}=geometry;
    assert.equal(width,w);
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
    checks.push({step,width,height,overflow,footerBottom:boxes['#desk footer']?boxes['#desk footer'][1]+boxes['#desk footer'][3]:null});
    const shot=await win.webContents.capturePage();
    assert(!shot.isEmpty());
    fs.writeFileSync(path.join(lab,step+'-'+w+'.png'),shot.toPNG());
  }
};
