'use strict';
// Check every post-submission link through the actual desktop receipt client in memory.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const readline = require('node:readline');
const script = new vm.Script(fs.readFileSync('static/js/desktop_listening_clips.js','utf8'));
let verified = 0;
function check({safe, review, links, submission, duration}) {
  const section = review.sections[0];
  const origin = 'https://desktop.invalid', src = origin + section.audio;
  const path = '/practice/desktop/listening/1/' + review.id + '/' + section.section;
  const context = {
    window:{addEventListener(){}, PracticeAccount:{owner:'fixture'}},
    document:{body:{dataset:{receipt:'1'},classList:{contains:k=>k==='result-mode'}}},
    location:{origin,pathname:path,protocol:'https:'},
    practiceContext:{desktop_listening:true,read_only:true,task_id:1},
    rawTest:safe, test:review, assignedSectionNumber:section.section,activeSectionIndex:0,
    audio:{src,currentSrc:src,duration,readyState:1}
  };
  script.runInNewContext(context);
  const api = context.window.DesktopListeningClips;
  api.bind({answer_clips:links,submission,attempt_id:1,synced:true,ok:true,material_version:safe.material_version});
  for(const q of section.groups.flatMap(g=>g.questions)){
    const clip=api.current(section,String(q.id));
    assert.equal(clip?.kind, links[q.id]?.kind,path+' Q'+q.number);
    if (clip) verified++;
  }
  api.clear();
}
const lines = readline.createInterface({input:process.stdin});
lines.on('line',row=>check(JSON.parse(row)));
lines.on('close',()=>{ assert(verified>=2861);console.log('Desktop client accepted',verified,'automatic clips'); });
