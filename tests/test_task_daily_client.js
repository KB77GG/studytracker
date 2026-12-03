const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(require.resolve('../static/js/task_daily_desk.js'), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

async function harness({stored = new Map(), actor=7} = {}) {
  const elements = new Map(), calls=[];
  function el(id) {
    if (!elements.has(id)) elements.set(id, {id, value:'', checked:false, dataset:{}, listeners:{}, textContent:'', innerHTML:'',
      addEventListener(type, fn){this.listeners[type]=fn;}, querySelectorAll(){return [];},
      prepend(){}, click(){ this.listeners.click?.(); }, scrollIntoView(){}});
    return elements.get(id);
  }
  let n=0, mode='normal', confirm=true;
  const context={console, setTimeout, clearTimeout, crypto:{randomUUID:()=>`synthetic_draft_${++n}`},
    document:{getElementById:el,querySelectorAll:()=>[],createElement:()=>el('generated')},
    sessionStorage:{getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)},
    alert:()=>{}, confirm:()=>confirm,
    fetch:async(path,init)=>{
      const body=init.body?JSON.parse(init.body):null;calls.push({path,body});
      let data={ok:true};
      if(path.endsWith('bootstrap'))data={...data,actor_id:actor,csrf_token:'synthetic',today:'2026-12-02',max_rows:100,students:[{id:1,name:'合成学生',mine:true}]};
      if(path.endsWith('board'))data.students=[];
      if(path.endsWith('preview'))data.rows=body.rows.map(r=>({...r,status:'ok',fingerprint:`checked_${r.id}`}));
      if(path.endsWith('commit')){
        if(mode==='lost')throw new Error('响应丢失');
        data.results=body.rows.map((r,i)=>({...r,status:mode==='partial'&&i?'error':'published',message:'待核对'}));
      }
      return {ok:true,json:async()=>data};
    }};
  context.window=context;vm.createContext(context);vm.runInContext(code,context);await flush();
  return {el,calls,stored,context,mode:v=>mode=v,confirm:v=>confirm=v,
    capture:title=>context.taskDailyCaptureForm({student_name:'合成学生',source:'custom',category:'口语',detail:title,date:'2026-12-02'}),
    add:title=>{el('dailyAdd').onclick();return context.taskDailyCaptureForm({student_name:'合成学生',source:'custom',category:'口语',detail:title,date:'2026-12-02'});},
    rows:()=>JSON.parse(stored.get(`studytracker.daily-desk.v1:${actor}`)||'[]'),
    click:id=>el(id).listeners.click()};
}

test('selection queues drafts without publishing; refresh restores only this staff account',async()=>{
  const h=await harness();h.add('口语练习');assert.equal(h.rows().length,1);
  assert.equal(h.calls.some(c=>c.path.endsWith('commit')),false);
  const resumed=await harness({stored:h.stored});assert.equal(resumed.el('dailyCount').textContent,1);assert.equal(resumed.el('dailyCommit').disabled,true);
  const other=await harness({stored:h.stored,actor:8});assert.equal(other.rows().length,0);
});

test('date changes invalidate confirmation; cancel confirmation sends nothing',async()=>{
  const h=await harness();h.add('阅读');await h.click('dailyPreview');assert.equal(h.el('dailyCommit').disabled,false);
  h.confirm(false);await h.click('dailyCommit');assert.equal(h.calls.some(c=>c.path.endsWith('commit')),false);
  h.el('dailyDrafts').listeners.change({target:{dataset:{edit:'date',id:h.rows()[0].id},value:'2026-12-03'}});
  assert.equal(h.rows()[0].date,'2026-12-03');assert.equal(h.el('dailyCommit').disabled,true);
});

test('lost response preserves stable draft ids and requires a new check',async()=>{
  const h=await harness();h.add('听力');const id=h.rows()[0].id;await h.click('dailyPreview');h.mode('lost');await h.click('dailyCommit');
  assert.equal(h.rows()[0].id,id);assert.equal(h.el('dailyCommit').disabled,true);
  assert.match(h.el('dailyMessage').textContent,/重新检查/);
});

test('partial success removes only successful rows and preserves failed draft identity',async()=>{
  const h=await harness();h.add('口语');h.add('写作');const failed=h.rows()[1].id;
  await h.click('dailyPreview');h.mode('partial');await h.click('dailyCommit');
  assert.deepEqual(h.rows().map(r=>r.id),[failed]);assert.match(h.el('dailyMessage').textContent,/已处理1项，剩余1项/);
});

test('captured text is escaped in the review queue',async()=>{
  const h=await harness();h.add('<img src=x onerror=alert(1)>');
  assert.match(h.el('dailyDrafts').innerHTML,/&lt;img/);assert.doesNotMatch(h.el('dailyDrafts').innerHTML,/<img/);
});

test('the ordinary assignment button publishes directly; only desk-opened selections are queued',async()=>{
  const h=await harness();
  h.click('openTaskAssignment');assert.equal(h.capture('普通布置'),false);assert.equal(h.rows().length,0);
  assert.equal(h.add('机动选题'),true);assert.equal(h.rows().length,1);
  h.click('openTaskAssignment');assert.equal(h.capture('再次普通布置'),false);assert.equal(h.rows().length,1);
});
