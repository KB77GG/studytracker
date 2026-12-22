'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const js='../../../../static/js/';
const source=name=>readFileSync(require.resolve(js+name+'.js'),'utf8');
const core=require(js+'practice_vocabulary_core.js');

function student() {
  let badge;
  const stage={
    dataset:{}, querySelector:css=>css==='.dv-corrected'?badge:null,
    prepend:el=>{badge=el;el.remove=()=>{badge=null;};},
  };
  const document={body:{hasAttribute:key=>key==='data-desktop-words'},
    createElement:()=>({setAttribute(){}}),getElementById:()=>null,querySelector:()=>({})};
  const window={PracticeVocabularyCore:core};
  for (const name of ['desktop_word_view','desktop_words','practice_vocabulary_recovery','practice_vocabulary_page'])
    runInNewContext(source(name),{window,document});
  const adapter=window.DesktopWordView;
  const statuses=[];
  const app=Object.assign(Object.create(window.PracticeVocabularyPage.prototype),{
    boot:{desktop:true},model:{state:'',data:{},q:null,selected:-1,draft:''},
    timing:{setState(){},observe(){}},events:{transition(){}},player:{stop(){}},
    storage:{get(){},put(){},remove(){}},
    view:{stage,show(model){
      badge=null;
      stage.dataset.studyState=model.state;
      adapter.decorate(stage,{},model);
    },status:text=>statuses.push(text)},
  });
  return {app,statuses,adapter,hasNotice:()=>!!badge};
}

for (const review of [true,false]) for (const radio of [true,false]) {
  test('correction draft restores pending state, no write '+(review?'review':'task')+' '+(radio?'choice':'text'),()=>{
    const {app,statuses}=student();
    const q={correction_required:true,word_id:3,mode:radio?'en_to_zh':'zh_to_en',
      review_item_id:2,learning_question_id:1,question:{options:radio?[{id:'test',label:'合成'}]:[]}};
    const draft=radio?{optionId:'test'}:{text:'sample'};
    const state=review?{stage:'review',review:{session_id:7,items:[q]}}:{stage:'learning',flow:{current_question:q}};
    app.storage.get=key=>key==='draft:'+core.questionKey(q,state.review)?draft:null;
    app.apply(state,false,true);
    assert.equal(app.model.state,review?'review_correction':'correction');
    assert.equal(radio?app.model.selected:app.model.draft,radio?0:'sample');
    assert.deepEqual(statuses,['待提交']);
    app.boot.desktop=false;
    app.show(app.model.state);
    assert.equal(statuses.length,1);
  });
}

test('no pending badge without a draft or with a removed option',()=>{
  const {app,statuses}=student();
  app.storage.get=k=>k.startsWith('draft:')?{optionId:'missing'}:null;
  app.apply({stage:'learning',flow:{current_question:{correction_required:true,mode:'en_to_zh',question:{options:[]}}}});
  assert.equal(app.model.selected,-1);
  assert.deepEqual(statuses,[]);
});

for (const kind of ['corrections','review/corrections']) {
  test(kind+' shows success exactly once and only on confirmed correction',async()=>{
    for(const ok of [undefined,false,true]){
      const {app,hasNotice}=student();
      app.sync=app.claimReview=async()=>app.show('question');
      await app.acceptCorrection(kind,{correction_is_correct:ok},{answer:'x'});
      assert.equal(hasNotice(),ok===true);
      app.show('question');
      assert(!hasNotice());
    }
  });
  test(kind+' drops notices on a failed sync/claim and during failed settlement',async()=>{
    for(const state of ['blocked','save_failed','settle_failed','pending_write','read_only','locked_future']){
      for (const delayed of [false,true]) {
        const {app,hasNotice}=student();
        app.sync=app.claimReview=async()=>app.show(delayed?'review_settling':state);
        await app.acceptCorrection(kind,{correction_is_correct:true},{answer:'x'});
        assert(!hasNotice());
        if(delayed) app.show(state);
        assert(!hasNotice());
        app.show('familiarity');
        assert(!hasNotice());
      }
    }
  });
}

test('transient settlement cannot carry success to a stale session or another model',()=>{
  for(const path of ['normal','stale','switched']){
    const {app,adapter,hasNotice}=student();
    app.show('settling');
    adapter.corrected(app.view,app.model);
    assert(!hasNotice());
    if(path==='stale') app.handleError({code:'stale_response'});
    if(path==='switched') app.model={...app.model};
    app.show('result');
    assert.equal(hasNotice(),path==='normal');
    app.show('result');
    assert(!hasNotice());
  }
});

const window={};
runInNewContext(source('desktop_desk'),{window});
const ui=window.DesktopDesk;
const icon=()=>'', html=s=>String(s).replaceAll('<','&lt;');
test('today is the server day, deduped by id and independent of the available list',()=>{
  const rows=['past','today','today','today','today','future'].map((date,i)=>({
    id:[1,2,2,3,4,5][i], date,status:['done','done','done','submitted','pending','done'][i]
  }));
  assert.match(ui.progress(rows,'today'),/value="1" max="3"/);
  assert.doesNotMatch(ui.progress(rows,'other'),/<progress/);
});
test('server stage controls the exam row even when the overall session is in progress',()=>{
  const base={id:1,status:'in_progress',exam_name:'<test>'};
  for(const [stage,started,expected] of [['listening',false,'考前检查'],['reading',false,'准备阅读'],
    ['listening',true,'听力 · 进行中'],['reading',true,'阅读 · 进行中'],['finished',true,'查看成绩']]){
    const view=ui.schedule([{...base,desktop_exam:stage,desktop_started:started}],false,html,icon);
    assert(view.includes(expected) && view.includes('&lt;test>'));
    if(!started || stage==='finished') assert(!view.includes('进行中'));
    if(stage==='finished') assert(!view.includes('main-action'));
  }
  assert(!ui.schedule([base],false,html,icon).includes('href='));
  assert(!ui.schedule([{...base,desktop_exam:'listening',id:'bad'}],false,html,icon));
});
test('submitted remains awaiting grading with and without can_start',()=>{
  for (const can_start of [true,false]){
    const view=ui.task({t:{id:1,status:'submitted',can_start},name:'<task>',html,icon});
    assert.match(view,/已提交，待批改/);
    assert.doesNotMatch(view,/<task>|href=|待开始|暂不支持/);
  }
});
