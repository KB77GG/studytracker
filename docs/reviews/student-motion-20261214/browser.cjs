// Run from the worktree root. Only synthetic pages and local static files are served.
const { chromium, webkit } = require('playwright');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const dir = process.env.OUTPUT;
const pages = JSON.parse(execFileSync(process.env.PYTHON || '.venv/bin/python', ['-B', '-c', `
import json
from jinja2 import Environment, FileSystemLoader
from tests.test_practice_center_batch1 import render_practice
from types import SimpleNamespace
env = Environment(loader=FileSystemLoader('templates'), autoescape=True)
env.globals.update(url_for=lambda endpoint, **kw: '/static/' + kw['filename'] if endpoint=='static' else '/'+endpoint,
    config={}, session={}, get_flashed_messages=lambda: [])
def render(name, **kw):
    return env.get_template(name+'.html').render(**kw)
questions = [
  dict(id='1',number=1,title='What led the council to start the trial?',options=[dict(key='A',text='Rising summer temperatures'),dict(key='B',text='Storm damage')],answer='A',analysis='第一段提到，连续几年的夏季高温促使市议会启动试验。'),
  dict(id='2',number=2,title='How did the researchers measure success?',options=[dict(key='A',text='By counting the number of trees'),dict(key='B',text='By comparing surface temperatures')],answer='B',analysis='研究者比较了两条街道的路面温度。')]
test=dict(id='sample',title='Reading Practice',source='cambridge',passages=[dict(id='p1',passage=1,title='A cooler city',question_name='Multiple choice',content=dict(paragraphs=[
dict(label='A',text='After several unusually hot summers, the city council began an experiment. Two streets of similar width, lined with the same red brick houses, were selected for the trial. On just one of them, the council planted a row of young trees.'),
dict(label='B',text='For the next five years, researchers measured the temperature of the pavement on both streets. The difference was small at first. But as the trees grew, the ground beneath their branches became noticeably cooler.')]),groups=[dict(title='Questions 1–2',desc='Choose the correct letter, A or B.',questions=questions)])])
boot=dict(task_id=12,identity_key='demo',api_base='/vocab',task={'title':'雅思核心词汇 · 城市与环境'})
item=dict(id=1, student_status='pending', review_status='pending', STUDENT_SUBMITTED='submitted', STUDENT_IN_PROGRESS='in_progress',
    REVIEW_PENDING='pending',planned_minutes=15,module='阅读',task_name='摘录两句长难句',evidence=[])
today=render('student_today',plan=SimpleNamespace(plan_date='2026-12-14',student=SimpleNamespace(full_name='示例'),items=[item]),
    earlier_items=[],current_user=SimpleNamespace(is_authenticated=True,role='student',username='demo',display_name='示例'),
    request=SimpleNamespace(path='/student/today',endpoint='student_today'),assignment_note=lambda item:'老师布置')
print(json.dumps({'/practice':render_practice(),'/today':today,'/words':render('practice/vocabulary_task',boot_data=boot),
    '/listen':render('listening/player',exercise_id='demo'),'/read':render('reading/test_practice',test=test),
    '/mock':render('reading/test_practice',test=test,practice_context={'embed_review':True,'task_type':'mock_exam_review'})}))
`], {encoding:'utf8', maxBuffer:4e6}));
assert.doesNotMatch(pages['/mock'], /practice_motion|MotionMini|PracticeMotion|practice-award/);
const base = 'https://practice.test';
const viewport = {width:1280, height:800};
const makeQuestion = n => ({learning_question_id:n+1, mode:'zh_to_en', question:{prompt:{meaning:['环境','温度'][n]}}});
const learning = n => ({ok:true, stage:'learning', flow:{group_index:0,group_count:1,group_number:1,phase:'active_recall',phase_index:n,
  phase_counts:{active_recall:2},completed:n===2,queue_token:'example',current_question:n===2?null:makeQuestion(n)}});
const done = {ok:true,stage:'result',settlement:{accuracy:50,correct_count:1,total_count:2}};
const lines = ['This street used to be much warmer in summer.', 'The trees now provide shade throughout the day.'];
const exercise = {title:'City life · Urban trees',audio:'sample.wav',parts:[{name:'Part 1',segments:
  lines.map((text,i)=>({text,start:i*1.4,end:(i+1)*1.4}))}]};
const task = (id,title,status,status_label) => ({id,title,status,status_label,assigned_group:'teacher',date:'2026-12-14',
  task_cutoff_at:'2026-12-21T03:00:00+08:00',task_date_state:status==='done'?'completed':'today',url:'/words',source_label:'日常练习'});
function wav() {
  const data = Buffer.alloc(44+4*16000);
  data.write('RIFF'); data.writeUInt32LE(data.length-8,4); data.write('WAVEfmt ',8);
  data.writeUInt32LE(16,16); data.writeUInt16LE(1,20); data.writeUInt16LE(1,22);
  data.writeUInt32LE(8000,24); data.writeUInt32LE(16000,28); data.writeUInt16LE(2,32);
  data.writeUInt16LE(16,34); data.write('data',36); data.writeUInt32LE(data.length-44,40);
  return data;
}

async function checkWordEntry(page, shot) {
  await page.waitForFunction(() => !document.querySelector('.pv-qwrap').getAnimations().some(a => a.playState === 'running'));
  for (const size of [viewport, {width:768,height:600}, {width:390,height:844}, {width:320,height:568}]) {
    await page.setViewportSize(size);
    const box = await page.locator('#pv-answer').evaluate(field => {
      const rect = selector => document.querySelector(selector).getBoundingClientRect();
      const input = field.getBoundingClientRect(), hint = rect('.pv-linehint'), action = rect('#pv-bar [data-action="primary"]');
      return {
        focused: field === document.activeElement, width: document.documentElement.scrollWidth,
        upper: input.top - rect('.pv-input-label').bottom, lower: hint.top - input.bottom,
        fieldHeight: input.height, font: parseFloat(getComputedStyle(field).fontSize),
        actionY: action.top, actionBottom: action.bottom, hintBottom: hint.bottom,
      };
    });
    assert.equal(box.focused,true);
    assert.equal(box.width,size.width);
    assert.ok(box.upper >= 10 && box.lower >= 10, 'focus halo must leave both lines clear');
    assert.ok(box.fieldHeight >= 48 && box.font >= 16 && box.font <= 24);
    assert.ok(box.actionY > box.hintBottom && box.actionBottom <= size.height, 'action fits below the hint');
    await shot('word-'+size.width);
  }
  const button = page.locator('#pv-bar [data-action="primary"]');
  const before = await button.boundingBox();
  await page.keyboard.press('Enter');
  await page.waitForSelector('#pv-input-message:not(:empty)');
  assert.equal(await page.locator('#pv-input-hint').isVisible(),false);
  assert.deepEqual(await button.boundingBox(),before);
  await page.fill('#pv-answer','environment');
  assert.equal(await page.textContent('#pv-input-message'),'');
  assert.equal(await page.locator('#pv-input-hint').isVisible(),true);
  assert.deepEqual(await button.boundingBox(),before, 'typing on narrow screens must not move the actions');
  await page.setViewportSize(viewport);
}

// Check the actual completion receipt against controls and study content while it is visible.
async function checkAwardLayout(page, id, shot) {
  const sizes = [viewport, {width:768,height:600}, {width:390,height:844},
    {width:375,height:667}, {width:320,height:568}];
  for (const size of sizes) {
    await page.setViewportSize(size);
    const conflict = await page.locator('.practice-award').evaluate(mark => {
      const box = mark.getBoundingClientRect();
      if (box.top < 0 || box.left < 0 || box.bottom > innerHeight || box.right > innerWidth)
        return 'mark outside the viewport';
      if (['absolute','fixed'].includes(getComputedStyle(mark).position)) return 'floating mark';
      const panel = document.querySelector('.result-mode #questionPanel');
      if (panel && panel.getBoundingClientRect().bottom > document.querySelector('.bottom-bar').getBoundingClientRect().top + 1)
        return 'score bar covers review panel';
      const targets = document.querySelectorAll([
        '.pv-stat', '.pv-score h2', '.pv-score .big', '.pv-review-link', '.question-text',
        '.review-summary__stat', '#practiceTitle', '#passageTabs', '#exerciseTitle', '#exerciseSubtitle',
        '.dictation-area', 'a', 'button', 'input', 'select', 'textarea',
      ].join(','));
      for (const el of targets) {
        // Scrollable content outside its clipping pane isn't painted over the mark.
        const r = el.getBoundingClientRect();
        const pane = el.closest('.main, .question-card, .sentence-list')?.getBoundingClientRect();
        const left = Math.max(r.left, box.left, pane?.left ?? 0);
        const top = Math.max(r.top, box.top, pane?.top ?? 0);
        if (Math.min(r.right, box.right, pane?.right ?? innerWidth) > left &&
            Math.min(r.bottom, box.bottom, pane?.bottom ?? innerHeight) > top)
          return el.id || el.className || el.tagName;
      }
      return null;
    });
    assert.equal(conflict,null,id+' at '+size.width+' overlaps '+conflict);
    if (size.width === 390 || size.width === 320) await shot(id+'-'+size.width);
  }
  await page.setViewportSize(viewport);
}

async function check(browser, reduce) {
  const name = browser.browserType().name()+(reduce?'-reduce':'');
  const context = await browser.newContext({viewport, reducedMotion:reduce?'reduce':'no-preference',locale:'zh-CN'});
  const page = await context.newPage();
  page.setDefaultTimeout(4700);
  const errors = [], awards = [];
  page.on('pageerror', error=>{errors.push(error.message); console.error(error.message);});
  const shot = async id => {
    if (dir) await page.screenshot({path:path.join(dir,name+'-'+id+'.png')});
  };
  const go = url=>page.goto(base+url,{waitUntil:'load'});
  let n=0, saved=false, archived=false, failed=false;
  await page.exposeFunction('reportAward',label=>awards.push(label));
  await page.addInitScript(()=>{
    new MutationObserver(changes=>{
      for(const change of changes) for(const node of change.addedNodes)
        if(node.classList?.contains('practice-award')) window.reportAward(node.textContent);
    }).observe(document,{subtree:true,childList:true});
  });
  await page.route('**/*',async route=>{
    const {pathname:url,origin} = new URL(route.request().url());
    const json = obj=>route.fulfill({json:obj});
    if(origin!==base) return route.abort();
    if(pages[url]) return route.fulfill({contentType:'text/html; charset=utf-8',body:pages[url]});
    if(url==='/static/listening/sample.wav'){
      const body=wav(), range=route.request().headers().range;
      if(!range) return route.fulfill({body,contentType:'audio/wav'});
      const [from,end] = range.slice(6).split('-'), a=+from, b=Math.min(+end||body.length-1,body.length-1);
      return route.fulfill({body:body.subarray(a,b+1),status:206,contentType:'audio/wav',
        headers:{'accept-ranges':'bytes','content-range':'bytes '+a+'-'+b+'/'+body.length}});
    }
    if(url.startsWith('/static/') && fs.existsSync('.'+url)) return route.fulfill({path:'.'+url});
    if(url.endsWith('/identity')) return json({ok:true,verified:true,name:'示例学生'});
    if(url==='/api/practice/tasks') return json({ok:true,groups:{teacher:[
      archived? task(12,'雅思核心词汇 · 城市与环境','done','已完成'): {...task(12,'雅思核心词汇 · 城市与环境','in_progress','进行中'),completion_rate:40},
      task(13,'剑桥雅思阅读 · Passage 1','pending','未开始'),task(4,'精听练习 · Urban trees','done','已完成')]}});
    if(url==='/vocab/answers'){
      const answer=route.request().postDataJSON().answer;
      const expected=['environment','temperature'][n++];
      return json({ok:true,feedback:{learning_question_id:n,student_answer:answer,revealed_answer:expected,is_correct:answer===expected}});
    }
    if(url==='/vocab/settle') { saved=true; return json(done); }
    if(url.startsWith('/vocab/')) return json(saved?done:learning(n));
    if(url.endsWith('/timer/start')) return json({ok:true,session_id:2});
    if(url.startsWith('/api/student/plan-items/')) return json({ok:true,item:{student_status:url.endsWith('submit')?'submitted':'pending',review_status:'pending'}});
    if(url==='/api/student/listening/task/45') return json({ok:true,exercise,task:{listening_training_policy:{review_only:true,locked:true,initial_mode:'listen'}},progress:{0:{is_completed:true,segment_text:lines[0]}}});
    if(url.endsWith('/review')) return json({ok:true,segment:{is_completed:true,segment_text:lines[1]},task:{status:'done'}});
    if(url.endsWith('/submit')) return failed?json({ok:false,error:'暂时无法保存'}):json({ok:true,synced:true,newly_completed:true,task:{id:13,status:'done'}});
    return json({ok:true});
  });
  try {
    const count = css=>page.locator(css).count();
    const active = css=>page.locator(css).first().evaluate(el=>el.getAnimations().length);
    async function award(id){
      await page.waitForSelector('.practice-award .practice-award__check');
      const entering = await page.locator('.practice-award').evaluate(el=>
        el.getAnimations({subtree:true}).filter(a=>a.animationName!=='practice-leave').length);
      assert.equal(entering>0,!reduce);
      if(!reduce) await page.waitForTimeout(900);
      // At rest, and at once under reduced motion, the check is fully drawn.
      assert.equal(await page.locator('.practice-award__check').evaluate(el=>
        parseFloat(getComputedStyle(el).strokeDashoffset)),0);
      await shot(id);
      assert.equal(await count('.practice-award'),1);
      await checkAwardLayout(page,id,shot);
    }
    await go('/practice');
    await page.waitForSelector('[data-task-id="12"]');
    await page.locator('[data-task-id="12"]').hover();
    await page.click('#practiceHistory summary');
    await page.waitForTimeout(230);
    await shot('home');
    await page.click('[data-task-id="12"]');
    await page.waitForSelector('#pv-answer');
    await checkWordEntry(page,shot);
    await page.evaluate(()=>{window.firstFill=document.querySelector('.pv-railbar span')});
    await page.fill('#pv-answer','enviroment');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.pv-proof .pd-ins');
    await page.waitForTimeout(540);
    await shot('proof');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#pv-answer');
    assert.ok(await page.evaluate(()=>document.querySelector('.pv-railbar span')===window.firstFill));
    assert.equal(await active('.pv-railbar span')>0,!reduce);
    assert.equal(await page.getAttribute('[role="progressbar"]','aria-valuenow'),'50');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'pv-answer');
    await page.fill('#pv-answer','temperature');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.pv-verdict--ok');
    assert.equal(await count('.practice-award'),0);
    await page.keyboard.press('Enter');
    await award('complete');
    await page.waitForSelector('.practice-award',{state:'detached'});
    assert.match(await page.textContent('.pv-score .pv-eyebrow'),/本次任务已完成/);
    await page.reload();
    await page.waitForSelector('.pv-result');
    assert.equal(await count('.practice-award'),0);
    archived=true;
    await go('/practice');
    await page.waitForSelector('#practiceHistory summary.practice-updated');
    assert.equal(await page.locator('#practiceHistoryCount').textContent(),'2');
    await page.click('#practiceHistory summary');
    assert.equal(await count('#practiceHistory [data-status="done"]'),2);
    console.log(name,'home, vocabulary, completion OK');

    await go('/listen?task_id=45');
    await page.waitForSelector('.sentence-item.active');
    await page.click('#btnPrev');
    await page.keyboard.press(']');
    assert.equal(await page.textContent('.sentence-item[aria-current] .sent-label'),'第2句');
    assert.equal(await page.isDisabled('#btnShowText'),true);
    await page.click('#btnPlay');
    await page.waitForSelector('#btnPlay[data-state="playing"]');
    await page.evaluate(()=>document.querySelector('audio').dispatchEvent(new Event('waiting')));
    assert.equal(await page.getAttribute('#btnPlay','data-state'),'waiting');
    await page.evaluate(()=>document.querySelector('audio').dispatchEvent(new Event('playing')));
    await page.waitForTimeout(180);
    await shot('listen');
    await page.waitForSelector('#btnPlay[data-state="paused"]');
    await page.click('#btnShowText');
    assert.equal(await count('#originalText.visible'),0);
    await page.click('#dictationArea button:enabled');
    await award('listened');
    console.log(name,'playback and listening receipt OK');

    await go('/read?task_id=13');
    await page.click('[data-question-nav="2"]');
    await page.waitForSelector('[data-qid="2"] input:focus');
    await page.click('[data-qid="2"] input[value="B"]');
    await page.click('[data-qid="1"] input[value="A"]');
    await page.waitForTimeout(240);
    await shot('read');
    failed=true;
    await page.click('#submitBtn');
    await page.waitForSelector('#syncStatus.error');
    assert.equal(await count('.practice-award'),0);
    failed=false;
    await page.click('#submitBtn');
    await award('read-done');
    await page.click('[data-review-action="expand"]');
    assert.equal(await count('.review-card.is-open'),2);
    await page.click('[data-review-action="current"]');
    assert.equal(await count('.review-card.is-open'),1);
    await page.setViewportSize({width:390,height:844});
    await page.click('[data-question-nav="2"]');
    await page.waitForSelector('.review-card.is-open[data-review-question="2"]');
    await page.waitForTimeout(500);
    assert.equal(await page.getAttribute('[data-question-nav="2"]','aria-current'),'step');
    const selected = await page.locator('[data-row-qid="2"] .question-text').boundingBox();
    const panel = await page.locator('#questionPanel').boundingBox();
    await shot('mobile');
    assert.ok(selected.y >= panel.y && selected.y < panel.y + panel.height, 'active question title visible');
    assert.deepEqual(awards,['背词任务完成','精听任务完成','阅读任务完成']);
    console.log(name,'reading, failed submit, review and reduced motion OK');
    await go('/today');
    page.on('dialog',dialog=>dialog.accept());
    await page.click('.btn-start');
    await page.waitForSelector('.status-footer .progress');
    await page.click('.submit-form button');
    await page.waitForSelector('.status-footer .submitted');
    await page.click('.btn-reset');
    await page.waitForSelector('.status-footer .pending');
    await go('/words');
    await page.waitForSelector('.pv-score .pv-eyebrow');
    await page.evaluate(()=> {
      window.PracticeMotion.complete('repeat', '完成');
      window.PracticeMotion.complete('repeat', '重复回执');
    });
    assert.equal(await count('.practice-award'),1);
    await page.keyboard.press('Escape');
    assert.equal(await count('.practice-award'),0);
    assert.match(await page.textContent('.pv-score .pv-eyebrow'),/本次任务已完成/);
    // Render the independent review receipt, which uses a heading instead of an eyebrow.
    await page.evaluate(() => {
      const summary = window.PracticeVocabularyReview.render({state:'review_done', data:{
        settlement:{correct_count:4,total_count:4}, summary:{review_due_count:0},
      }});
      document.getElementById('pv-stage').replaceChildren(summary);
      window.PracticeMotion.complete('review:sample', '本批复习完成');
    });
    await award('review-done');
    await page.keyboard.press('Escape');
    assert.equal(await page.textContent('.pv-review-summary h2'),'本批复习完成');
    const reverse = learning(0);
    reverse.flow.current_question = {learning_question_id:3,mode:'en_to_zh',
      question:{prompt:{word:'environment',phonetic:'/ɪnˈvaɪrənmənt/',instruction:'看英文，选择中文释义',audio_tts_url:'/dictation/words/3/tts'},
        options:['树木','环境','温度','建筑物'].map((label,i)=>({id:String(i),label}))}};
    await page.route('**/vocab/**', route=>route.fulfill({json:reverse}));
    await page.setViewportSize({width:320,height:568});
    await go('/words');
    await page.waitForSelector('.pv-opt');
    assert.equal(await count('#pv-answer'),0);
    assert.equal(await count('.pv-opt'),4);
    await page.waitForFunction(()=>!document.querySelector('.pv-qwrap').getAnimations().some(a=>a.playState==='running'));
    assert.ok(await page.locator('.pv-prompt-word').evaluate(el=>el.offsetHeight <= Math.ceil(parseFloat(getComputedStyle(el).lineHeight))));
    await page.keyboard.press('2');
    assert.match(await page.textContent('.pv-opt[aria-checked="true"]'),/环境/);
    const checkChoiceLayout = async () => {
      const button = await page.locator('#pv-bar [data-action="primary"]').boundingBox();
      const last = await page.locator('.pv-opt').last().boundingBox();
      assert.ok(last.y + last.height < button.y && button.y + button.height <= 568, JSON.stringify({last,button}));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
    };
    await checkChoiceLayout();
    await shot('word-meaning');
    reverse.flow.correction_required = true;
    Object.assign(reverse.flow.current_question,{correction_required:true,revealed_answer:'环境'});
    await go('/words');
    await page.waitForSelector('.pv-opt');
    assert.equal(await count('#pv-answer'),0);
    assert.equal(await count('.pv-opt[aria-checked="true"]'),0);
    await page.waitForFunction(()=>!document.querySelector('.pv-qwrap').getAnimations().some(a=>a.playState==='running'));
    await checkChoiceLayout();
    await page.locator('.pv-opt').nth(1).click();
    assert.match(await page.textContent('.pv-opt[aria-checked="true"]'),/环境/);
    await shot('word-meaning-correction');
    const review = {session_id:9,session_token:'demo',queue_token:'demo',items:[{
      ...reverse.flow.current_question,review_item_id:3,answered:false,correction_required:false,
      revealed_answer:null,question_id:'sample',
    }]};
    const item = review.items[0];
    let settlements = 0;
    await page.route('**/vocab/**', route=>{
      const url = new URL(route.request().url()).pathname;
      const reply = {ok:true,stage:'review',review};
      if (url.endsWith('/review/answers')) {
        assert.equal(route.request().postDataJSON().response_kind,'forgot');
        Object.assign(item,{answered:true,correction_required:true,first_response_kind:'forgot',revealed_answer:'环境'});
        reply.feedback = {response_kind:'forgot',correction_required:true};
      } else if (url.endsWith('/review/corrections')) {
        Object.assign(item,{correction_required:false,correction_count:1,recall_cue:'environment'});
        reply.feedback = {correction_is_correct:true};
      } else if (url.endsWith('/review/settle')) settlements++;
      return route.fulfill({json:reply});
    });
    await go('/words');
    await page.click('[data-action="forgot"]');
    await page.getByText('已记为未掌握', {exact:false}).waitFor();
    await page.locator('.pv-opt').nth(1).click();
    await page.click('#pv-bar [data-action="primary"]');
    await page.getByText('再想一次', {exact:false}).waitFor();
    assert.doesNotMatch(await page.textContent('#pv-stage'),/环境/);
    assert.equal(settlements,0);
    await shot('word-forgot-recall');
    await page.click('#pv-bar [data-action="primary"]');
    assert.match(await page.textContent('#pv-stage'),/环境/);
    assert.equal(settlements,0);
    assert.deepEqual(errors,[]);
  } catch(error) {
    console.log(page.url(), (await page.locator('body').innerText()).slice(0,500));
    await shot('error');
    throw error;
  } finally { await context.close() }
}
(async()=>{
  const engine=process.env.WEBKIT?webkit:chromium;
  const browser=await engine.launch({executablePath:process.env.BROWSER_PATH,headless:true});
  try {
    for(const reduced of [false,true]) await check(browser,reduced);
  } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1});
