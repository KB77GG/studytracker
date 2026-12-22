'use strict';
const assert=require('node:assert/strict');

// Extra boundary cases exercise the actual formatter. No request stubs or server writes.
function fixture(key) {
  const today='2026-12-21';
  const tasks=[
    {id:1, date:'2026-12-20',status:'pending', title:'上次的阅读任务',can_start:true},
    {id:2, date:today,status:'submitted',title:'已交的练习',can_start:true},
    {id:3, date:today,status:'done',category:'听力',title:'听力 · 已完成'},
    {id:4, date:'2026-12-22',status:'pending',title:'明天的任务'},
    {id:5, date:today,status:'pending',category:'听力',title:'听音练习',desktop_audio_required:true,can_start:true},
    {id:6, date:today,status:'pending',title:'题型练习',can_start:true}
  ].map(t=>({category:'阅读',...t}));
  const exams=[
    {id:1,status:'in_progress',desktop_exam:null,exam_name:'其他模考'},
    {id:2,status:'in_progress',desktop_exam:'listening',desktop_started:false,exam_name:'考前设备检查'},
    {id:3,status:'in_progress',desktop_exam:'reading',desktop_started:false,exam_name:'第二科'},
    {id:4,status:'submitted',desktop_exam:'finished',desktop_started:true,exam_name:'已交卷'},
    {id:5,status:'in_progress',desktop_exam:'reading',desktop_started:true,exam_name:'阅读中'}
  ];
  const text='山间气象站 · A Research Station and the Surrounding Landscape '.repeat(5);
  let rows=tasks, mocks=[];
  if(key==='empty') rows=[];
  if(key==='sessions') {rows=[];mocks=exams;}
  if(key==='long') {
    document.querySelector('h1').textContent='晚上好，'+text;
    tasks[0]={...tasks[0],title:text,kind:'reading',draft:{total:10,count:3},
      desktop_reading:{material:'ielts10_test1_reading',scope:1}};
    mocks=[{...exams[1],exam_name:text}];
  }
  const available=rows.filter(t=>t.can_start);
  const selection={available,next:available[0],running:key==='sessions'?mocks[0]:null,free:[]};
  const helpers={
    html:s=>String(s??'').replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;'),
    symbol:()=> 'BookOpen', heading:t=>t.title, track:()=>'', part:()=> '',
    icon:name=>'<svg class="sp-icon" aria-hidden="true"><use href="/static/vendor/lucide/desk.svg#'+name+'"/></svg>'
  };
  const desk=window.PracticeDeskV2({...helpers,readOnly:true,desktopWords:true,today,selection,tasks:rows,recent:[],history:[]});
  document.querySelector('#content').innerHTML=desk.home(mocks);
  const progress=document.querySelector('.day-count progress');
  return {progress:progress?[progress.value,progress.max]:null,
    main:document.querySelectorAll('#heroGo,.main-action').length,
    labels:[...document.querySelectorAll('#examSchedule .exam-action')].map(el=>el.textContent.trim()),
    names:[...document.querySelectorAll('#practiceAssignedTasks .badge')].map(el=>el.textContent.trim())};
}

module.exports=async ({see,inspect,run,result,click})=>{
  await see('#examSchedule a');
  assert(await run("document.querySelector('#examSchedule .exam-action').textContent.trim()==='考前检查'"));
  await inspect('desk','#examSchedule .exam-action');
  await click('#railToggle');
  assert(await run("document.body.dataset.rail==='closed'"));
  await click('#railToggle');
  const states=result.boundaries={};
  for(const key of ['empty','status','sessions','long']) {
    const view=states[key]=await run('('+fixture+')('+JSON.stringify(key)+')');
    if(key==='empty') {
      assert.equal(view.main,0);
      assert.equal(view.progress,null);
      assert(!await run("!!document.querySelector('#heroGo,#practiceAssignedTasks a')"));
    }
    if(key==='status') {
      assert.deepEqual(view.progress,[1,4]);
      assert(view.names.includes('已提交，待批改') && view.names.includes('桌面端暂不支持'));
      assert(!await run("!!document.querySelector('#heroGo,#practiceAssignedTasks a')"));
    }
    if(key==='sessions'){
      assert.deepEqual(view.labels,['考前检查','继续模考','查看成绩','继续模考']);
      assert.equal(view.main,1);
      assert(!await run("!!document.querySelector('#heroGo')"));
    }
    if(key==='long') {
      assert.equal(view.main,1);
      assert(await run("document.querySelector('#heroGo').getAttribute('href')==='/practice/desktop/reading/1/ielts10_test1_reading/1'"));
    }
    await inspect(key, key==='long'?'#heroGo':key==='sessions'?'.main-action':key==='empty'?'#tasksTitle':'.day-count');
  }
};
