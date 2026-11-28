const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const path=require('node:path');
const root=process.cwd();
const C=require(path.join(root,'static/js/practice_vocabulary_core.js'));
const source=fs.readFileSync(path.join(root,'tests/test_practice_vocabulary_core.js'),'utf8');
const harness=source.slice(source.indexOf('function renderHarness()'),source.indexOf("test('all six prompt renderers"));
const env={C,fs,vm,require:require('node:module').createRequire(path.join(root,'tests/test_practice_vocabulary_core.js')),setTimeout,clearTimeout};
vm.runInNewContext(harness,env);
let input=''; process.stdin.on('data',x=>input+=x);process.stdin.on('end',()=>{
const cases=JSON.parse(input), matrix=[], boundary=[], missingTargets=[];
for(const item of cases){
  const q=item.q, render=[];
  const revealed=C.displayAnswer(q,q.revealed_answer);
  for (const state of ['question','review_question','feedback','review_feedback','correction','review_correction']){
    const {view,ids}=env.renderHarness();
    const initial=state.endsWith('question');
    const model={state,q:initial?item.hidden:q,data:{task:{title:'Synthetic'},flow:{}},
      feedback:{is_correct:false,student_answer:'wrong',revealed_answer:q.revealed_answer},
      draft:'',selected:-1,busy:false,audioUrl:C.audioUrl(q,state)};
    view.show(model);
    const text=ids['pv-stage'].textContent;
    if(initial && (item.name.includes('inflected-target') || item.name.includes('missing-target'))) missingTargets.push({state,target:q.question.prompt.target_word,sentence:q.question.prompt.sentence,rendered_text:text,target_visible:text.includes(q.question.prompt.target_word)});
    if(!initial) assert.ok(text.includes(revealed),item.name+' '+state+' missing correct answer');
    if(initial) for(const k of ['revealed_answer','answer_feedback','first_answer']) assert.equal(k in item.hidden,false);
    const field=ids['pv-stage'].walk().find(x=>x.tagName==='INPUT');
    if(field && !initial) assert.ok(revealed.length<=field.maxLength,item.name+' answer longer than input limit');
    render.push({state,shown_correct:!initial&&text.includes(revealed),input_max:field?.maxLength||null});
  }
  let correctIndex=C.options(q).findIndex(x=>String(x.label)===String(q.revealed_answer));
  matrix.push({name:item.name,mode:C.mode(q),kind:q.question.kind,revealed,
    first_wire:C.answerValue(q,q.revealed_answer,correctIndex),correction_wire:C.correctionValue(q,revealed),render});
  if(item.name==='collocation_choice') for(const text of ['intensive','intensive training/care/study','intensive training','intensive care','intensive study'])
    boundary.push({text,wire:C.correctionValue(q,text)});
}
console.log(JSON.stringify({matrix,boundary,missingTargets}));
});
