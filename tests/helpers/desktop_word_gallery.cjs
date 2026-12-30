'use strict';
// No server. Every document, clip and response is synthetic; no request goes through.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const {entry, allowRequest} = require('../../desktop/src/main/policy.ts');
const [task, daily] = JSON.parse(execFileSync(process.env.GALLERY_PYTHON, ['-IB','-c',`
import json, runpy
render = runpy.run_path('tests/test_desktop_word_gallery.py')['render']
print(json.dumps([render(),render(True)]))
`]));
const origin = 'http://127.0.0.1:53963';
const base = entry + 'words/tasks/7', review = entry + 'words/review';
const audio = base + '/audio/' + 'c'.repeat(64);
const word = {
  word_id:1, word:'estuary', phonetic:'/ˈes.tʃu.ə.ri/', core_meaning_zh:'河口，入海口',
  example_en:'A narrow path leads from the cliffs to the estuary.',
  example_zh:'一条小路从悬崖通往河口。', audio_tts_url:audio,
  usage_pattern:'a tidal estuary;at the mouth of an estuary',
  usage_pattern_glosses:[{en:'a tidal estuary',zh:'潮汐河口'},{en:'at the mouth of an estuary',zh:'在河口处'}],
  usage_note:'常用来指河水与海水相汇的水域。'
};
const options = ['海岸线','河口，入海口','浅滩','海峡'].map((label,i) => ({id:String(i),label}));
const prompt = {word:word.word,phonetic:word.phonetic,audio_tts_url:audio};
const choice = {learning_question_id:1,mode:'en_to_zh',question:{prompt,options}};
const spelling = {learning_question_id:2,mode:'zh_to_en',question:{prompt:{meaning:word.core_meaning_zh}}};
const taskInfo = {title:'沿海地貌 · 第 1–6 词',goal_label:'词汇学习'};
const study = (q,extra={}) => ({stage:'learning',task:taskInfo,flow:{
  phase:'active_recall',group_number:1,group_count:2,group_index:0,phase_index:0,current_question:q,
  phase_counts:{familiarity:6,active_recall:8,context_discrimination:2,context_production:1,retry:1},...extra
}});
const right = {is_correct:true,student_answer:options[1].label,revealed_answer:options[1].label,answer_feedback:word};
const clip = Buffer.alloc(4044);
clip.write('RIFF');
clip.writeUInt32LE(clip.length-8,4);
clip.write('WAVEfmt ',8);
clip.writeUInt32LE(16,16);
clip.writeUInt16LE(1,20);
clip.writeUInt16LE(1,22);
clip.writeUInt32LE(8000,24);
clip.writeUInt32LE(16000,28);
clip.writeUInt16LE(2,32);
clip.writeUInt16LE(16,34);
clip.write('data',36);
clip.writeUInt32LE(clip.length-44,40);
const primary = '[data-action=primary]', back = '[data-practice-back]';
const small = {width:1024,height:668}, large = {width:1480,height:900};
async function run(browser) {
  const page = await browser.newPage({viewport:small,reducedMotion:'reduce',serviceWorkers:'block'});
  let failAudio = false;
  const errors = [], calls = [], replies = [];
  page.setDefaultTimeout(3500);
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (/content security policy/i.test(m.text())) errors.push(m.text()); });
  const headers = {'content-security-policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; worker-src 'none'; object-src 'none'; base-uri 'none'"};
  await page.route('**/*', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    const type = {document:'mainFrame',fetch:'xhr'}[req.resourceType()] || req.resourceType();
    if (!allowRequest(origin, req.url(), req.method(), type)) {
      errors.push(path);
      return route.abort();
    }
    if (path.startsWith('/static/')) return route.fulfill({path:'.'+path});
    if (path === entry) return route.fulfill({contentType:'text/html',body:'<h1>Desk</h1>'});
    if (path === base || path === review) return route.fulfill({contentType:'text/html',headers,body:path===base?task:daily});
    if (path === audio) return failAudio ? route.abort() : route.fulfill({contentType:'audio/wav',body:clip});
    const action = path.slice((path.startsWith(base)?base:review).length+1);
    calls.push([action,req.postDataJSON()]);
    const [expected,reply] = replies.shift() || [];
    if (action !== expected) {
      errors.push('unexpected '+action+', wanted '+expected);
      return route.abort();
    }
    if (typeof reply === 'function') return reply(route);
    return route.fulfill({json:{ok:true,...reply}});
  });
  const show = async state => {
    try { await page.waitForSelector('#pv-stage[data-study-state='+state+']'); }
    catch(e) { console.error(state, errors, await page.locator('body').innerText()); throw e; }
  };
  const load = async (data,state,path=base) => {
    replies.push(['state',data]);
    await page.goto(origin+path);
    await show(state);
  };
  const press = key => page.keyboard.press(key || 'Enter');
  const focus = async selector => assert.ok(await page.locator(selector).evaluate(el=>document.activeElement===el),selector);
  const check = async (name,...selectors) => {
    await page.evaluate(()=>document.fonts.ready);
    if (process.env.GALLERY_PICTURES) await page.screenshot({path:process.env.GALLERY_PICTURES+'/'+name+'.png'});
    const failures = await page.evaluate(selectors=>{
      const view = document.querySelector('#pv-stage').getBoundingClientRect();
      const bad = selectors.filter(s=>{
        const el = document.querySelector(s), rect = el?.getBoundingClientRect();
        if (!rect?.width || !rect.height || rect.y<0 || rect.bottom>innerHeight+1 || rect.x<0 || rect.right>innerWidth+1) return true;
        return el.closest('#pv-stage') && (rect.top<view.top-1 || rect.bottom>view.bottom+1);
      });
      for (const el of [document.documentElement,...document.querySelectorAll('.pv-head,#pv-bar,#pv-stage,.pv-q,.pv-desk')])
        if (el.scrollWidth > el.clientWidth+1) bad.push(el.id || el.className || el.tagName);
      for (const el of document.querySelectorAll('.pv-material > *, .pv-fb > *, .dv-entry > *, .dv-comparison > *')) {
        const parent = el.parentElement.getBoundingClientRect(), rect = el.getBoundingClientRect();
        if (rect.top < parent.top-1 || rect.bottom > parent.bottom+1) bad.push('overflow: '+el.parentElement.className);
      }
      return bad;
    },[back,...selectors]);
    assert.deepEqual(failures,[],name);
    assert.deepEqual(errors,[]);
    console.log(name);
  };

  await load(study(choice),'question');
  await press('2');
  replies.push(['answers',{feedback:right}]);
  await press();
  await show('feedback');
  await press();
  for (let i=0;i<5;i++) {
    await page.waitForTimeout(93);
    await press();
  }
  assert.deepEqual(calls.map(c=>c[0]),['state','answers'],'rapid Enter skipped the answer receipt');
  await check('right',primary,'.pv-answers');
  await page.waitForTimeout(500);
  replies.push(['sync',study(spelling,{phase_index:1})]);
  await press();
  await show('question');
  await focus('#pv-answer');
  assert.match(await page.innerText('#pv-save'),/未提交/);
  await page.fill('#pv-answer','estu');
  assert.match(await page.innerText('#pv-save'),/待提交/);
  await page.click(back);
  await page.waitForURL(origin+entry);
  await load(study(spelling),'question');
  assert.equal(await page.inputValue('#pv-answer'),'estu');
  await check('restored','#pv-answer',primary);
  const resize = size => page.setViewportSize(size);
  const clear = () => page.evaluate(()=>sessionStorage.clear());
  const click = (sel=primary) => page.click(sel);
  const settled = {accuracy:75,correct_count:6,total_count:8,retry_count:2,deferred_review_count:1,
    skipped_count:0,forgot_items:[{word:'estuary',meaning:'河口，入海口'},{word:'inlet',meaning:'小湾'}]};
  const wrong = {learning_question_id:2,is_correct:false,correction_required:true,
    revealed_answer:'estuary',student_answer:'estury',answer_feedback:word};
  const correction = {...spelling,correction_required:true,revealed_answer:'estuary'};
  await page.fill('#pv-answer','');
  assert.match(await page.innerText('#pv-save'),/未提交/);
  await page.fill('#pv-answer','estury');
  await page.locator('#pv-answer').dispatchEvent('compositionstart');
  await press();
  await page.locator('#pv-answer').dispatchEvent('compositionend');
  await page.waitForTimeout(25);
  await show('question');
  replies.push(['answers',{feedback:wrong}]);
  await page.keyboard.down('Enter');
  await show('feedback');
  await page.keyboard.down('Enter');
  await page.keyboard.up('Enter');
  await check('wrong',primary,'.pv-proof','.pv-trans','.pv-note');
  assert.match(await page.innerText(primary),/继续订正/);
  await page.waitForTimeout(520);
  replies.push(['sync',study(correction)]);
  await press();
  await show('correction');
  await check('correct',primary,'#pv-answer','.pv-prompt-zh');
  await page.fill('#pv-answer','estura');
  replies.push(['corrections',{feedback:{correction_is_correct:false}}],
    ['sync',study({...correction,correction_count:1})]);
  await press();
  await page.waitForSelector('.dv-again');
  await check('again',primary,'#pv-answer','.dv-again');
  assert.equal(await page.inputValue('#pv-answer'),'');
  await page.fill('#pv-answer','estuary');
  replies.push(['corrections',{feedback:{correction_is_correct:true}}],
    ['sync',study(choice,{phase:'retry'})]);
  await press();
  await show('retry_intro');
  await check('retry',primary,'.dv-corrected');
  await click();
  await show('question');
  await press('ArrowDown');
  await press('ArrowDown');
  await focus('[data-option="1"]');
  await check('chosen',primary,'.pv-options');
  await resize(large);
  await check('chosen-wide',primary,'.pv-options');
  replies.push(['answers',{feedback:right}]);
  await press();
  await show('feedback');
  await check('right-wide',primary,'.pv-answers');
  replies.push(['sync',study(null,{completed:true})],['settle',{stage:'result',settlement:settled}]);
  await click();
  await show('result');
  await check('result-wide','[data-action=back]','.pv-score .pv-review-link');
  await resize(small);
  await check('result','[data-action=back]','.pv-score .pv-review-link');
  await clear();

  const familiar = (viewed=false, first=word) => study(null,{phase:'familiarity',familiarity:[
    {...first,viewed},{...word,word_id:2,word:'inlet',core_meaning_zh:'小湾',example_en:'We crossed the inlet.',example_zh:'我们穿过了小湾。',
      usage_pattern:'',usage_note:''},...Array.from({length:4},(_,i)=>({word_id:i+3,viewed:false}))
  ]});
  await load({stage:'not_started',task:taskInfo},'not_started');
  await check('begin',primary);
  replies.push(['sync',familiar()]);
  await click();
  await show('familiarity');
  await check('entry',primary,'.pv-headword','.pv-dots','.pv-note');
  await resize(large);
  await check('entry-wide',primary,'.pv-headword','.pv-dots','.pv-note');
  await resize(small);
  replies.push(['familiarity',familiar(true)]);
  await press('ArrowRight');
  await page.waitForSelector('.pv-headword:text("inlet")');
  await press('ArrowRight');
  await page.waitForTimeout(450);
  await show('familiarity');
  await press('ArrowLeft');
  assert.equal(await page.innerText('.pv-headword'),'estuary');
  await click('#pv-help');
  await check('help','[data-help-close]');
  await press('Escape');
  await focus('#pv-help');

  const home = {stage:'review_home',summary:{review_due_count:3,batch_limit:20}};
  const item = {...choice,review_item_id:8,question:{options,prompt:{word:'estuary'}}};
  const session = q=>({session_id:61,session_token:'fixture',items:[q],total_count:1,answered_count:q.answered && !q.correction_required?1:0});
  const batch = q=>({stage:'review',review:session(q)});
  const answered = {...item,answered:true,first_response_kind:'forgot',revealed_answer:options[1].label,
    recall_cue:'estuary',correction_required:true};
  const done = {stage:'review_done',review:session({...answered,correction_required:false}),
    summary:{review_due_count:2},settlement:{correct_count:0,total_count:1}};
  await load(home,'review_home',review);
  await check('daily','[data-action=review-start]');
  await resize(large);
  await check('daily-wide','[data-action=review-start]');
  await resize(small);
  replies.push(['review/claim',batch(item)]);
  await press();
  await show('review_question');
  await check('daily-choose',primary,'.pv-options');
  replies.push(['review/answers',{...batch(answered),feedback:{response_kind:'forgot',correction_required:true}}]);
  await click('[data-action=forgot]');
  await show('review_correction');
  await check('daily-correct',primary,'.pv-options','.pv-correction-label');
  await press('2');
  replies.push(['review/corrections',{...batch({...answered,correction_required:false}),feedback:{correction_is_correct:true}}]);
  await press();
  await show('review_recall');
  await check('recall','.dv-corrected',primary);
  assert.doesNotMatch(await page.innerText('#pv-stage'),/入海口/);
  await page.waitForTimeout(400);
  await press();
  await press();
  await check('reveal',primary,'.pv-q > p');
  assert.match(await page.innerText('#pv-stage'),/入海口/);
  replies.push(['review/settle',done]);
  await click();
  await show('review_done');
  await check('daily-done','[data-action=review-continue]');
  replies.push(['review/continue',batch({...item,review_item_id:9})]);
  await focus('[data-action=review-continue]');
  await press();
  await show('review_question');
  replies.push(['review/answers',{...batch({...item,review_item_id:9,answered:true}),
    feedback:{...right,answer_feedback:{...word,audio_tts_url:''}}}]);
  await press('2');
  await press();
  await show('review_feedback');
  await check('daily-feedback',primary,'.pv-answers');
  await click(back);
  await page.waitForURL(origin+entry);
  await load(batch({...item,review_item_id:9,answered:true}),'review_feedback',review);
  await page.waitForTimeout(520);
  replies.push(['sync',batch({...item,review_item_id:9,answered:true})],['review/settle',{...done,summary:{due_count:0}}]);
  await press();
  await show('review_done');
  await check('daily-complete','[data-action=review-refresh]');
  await load({stage:'review_home',summary:{due_count:0}},'review_home',review);
  await check('daily-clear','[data-action=review-refresh]');
  await clear();

  await load({stage:'review_gate',preflight:{required_count:2}},'review_gate');
  await check('gate',primary);
  await load({stage:'read_only',flow:{group_index:1,base_progress_completed:8,base_progress_total:10}},'read_only');
  await check('closed','[data-action=back]');
  await load({access:{state:'future',task_date:'2030-03-07'}},'locked_future');
  await check('future','[data-action=back]');
  await load({stage:'learning',flow:{completed:true}},'ready_to_settle');
  await check('settle-pending',primary);
  await clear();
  // No audio reaches the speaker. A short silent WAV exercises the actual ended event.
  const listening = (mode='audio_to_en',url=audio) => study({...choice,mode,question:{
    prompt:{audio_tts_url:url,instruction:'听完发音后作答。'},options
  }});
  await load(listening(),'question');
  const forgot = '[data-action=forgot]';
  assert(await page.isDisabled(forgot) && await page.isDisabled(primary));
  await page.fill('#pv-answer','estuary');
  await press();
  await check('listen-gated','#pv-answer',primary,'.pv-audio');
  failAudio = true;
  await click('.pv-audio');
  await page.waitForSelector('[data-audio][data-state=error]');
  await focus('#pv-answer');
  await check('listen-failed','#pv-input-message','.pv-audio',primary);
  failAudio = false;
  await click('.pv-audio');
  await page.waitForSelector(primary+':enabled');
  await check('listen-retry','#pv-answer','.pv-audio',primary);
  await clear();
  await load(listening('audio_to_zh'),'question');
  await press('r');
  await page.waitForSelector(primary+':enabled');
  await press('3');
  await check('listen-choose',primary,'.pv-options','.pv-audio');
  await clear();
  await load(listening('audio_to_en',''),'question');
  await check('listen-missing',primary,'#pv-input-message');
  assert(await page.isDisabled(forgot) && await page.isDisabled(primary));

  const ctx = {mode:'context_choice',learning_question_id:4,question:{options,prompt:{
    target_word:'estuary',sentence:word.example_en
  }}};
  await load(study(ctx,{phase:'context_discrimination'}),'question');
  await check('context',primary,'.pv-options','.dv-entry');
  const fill = {mode:'context_fill',learning_question_id:5,question:{prompt:{
    sentence:'A narrow path leads from the cliffs to the ____.',translation:word.example_zh,
    instruction:'请补全句子。'
  }}};
  await load(study(fill,{phase:'context_production'}),'question');
  await check('sentence',primary,'.pv-transbox','#pv-answer');
  const phrase = {mode:'context_choice',learning_question_id:6,correction_required:true,revealed_answer:'a tidal ____',
    question:{kind:'collocation_choice',options:[{id:'c1',label:'a tidal ____'}],prompt:{target_word:'estuary'}}};
  await load(study(phrase),'correction');
  await check('phrase',primary,'.pv-prompt-zh','#pv-answer');
  await page.fill('#pv-answer','estuary');
  replies.push(['corrections',{feedback:{correction_is_correct:true}}],['sync',study(choice,{
    group_index:1,group_number:2,group_results:[{correct_count:2,scorable_count:4,retry_count:2,weak_word_ids:[1]}]})]);
  await press();
  await show('group_done');
  assert.equal(calls.at(-2)[1].answer,'c1');
  await check('group',primary,'.pv-stats','.dv-corrected');
  await clear();

  const longWord = {...word,word:'interdisciplinary',example_en:word.example_en.repeat(14),
    example_zh:word.example_zh.repeat(14),usage_note:'用法提示。'.repeat(9)};
  await load({...familiar(false,longWord),task:{...taskInfo,title:'Vocabulary '.repeat(15)}},'familiarity');
  await check('long-entry',primary,'.pv-headword','.pv-meaning','.pv-material .pv-label');
  for (let i=0;i<6;i++) await press('PageDown');
  await check('long-entry-end',primary,'.pv-note');
  const longChoice = {...choice,question:{prompt,options:options.map(op=>({...op,label:op.label.repeat(26)}))}};
  await load(study(longChoice),'question');
  await press('4');
  await check('long-choice',primary,'[data-option="3"]');
  await press('1');
  await check('long-choice-first',primary,'[data-option="0"]');
  await clear();
  await load(study({...fill,question:{prompt:{...fill.question.prompt,sentence:word.example_en.repeat(15)}}}),'question');
  await page.fill('#pv-answer','a');
  await check('long-fill',primary,'#pv-answer');
  await clear();
  await resize({width:1280,height:768});
  await load(study(spelling),'question');
  await page.fill('#pv-answer','estury');
  replies.push(['answers',{feedback:{...wrong,answer_feedback:longWord}}]);
  await press();
  await show('feedback');
  await check('long-feedback',primary,'.pv-verdict','.pv-proof','.pv-fb > p:first-child');
  for (let i=0;i<6;i++) await press('PageDown');
  await check('long-feedback-end',primary,'.pv-note');
  await clear();
  await resize({width:1600,height:960});
  await load(study(choice),'question');
  await check('wide',primary,'.pv-options');
  await resize({width:780,height:544});
  await press('4');
  await check('narrow',primary,'[data-option="3"]');
  await clear();
  await resize(small);

  let finishRead;
  replies.push(['state',route=>new Promise(resolve=>{finishRead=()=>resolve(route.fulfill({status:409,json:{ok:false,error:'state_conflict'}}));})]);
  await page.goto(origin+base);
  await check('loading','.pv-inter');
  finishRead();
  await show('save_failed');
  await check('read-failed',primary);
  assert.match(await page.innerText(primary),/重试读取/);
  replies.push(['state',study(choice)]);
  await click();
  await show('question');
  await press('2');
  const fail = route=>route.fulfill({status:422,json:{ok:false,error:'save_failed'}});
  replies.push(['answers',fail]);
  await press();
  await show('save_failed');
  await check('save-failed',primary);
  await click(back);
  await page.waitForURL(origin+entry);
  await load(study(choice),'pending_write');
  assert.match(await page.innerText('#pv-save'),/待核对/);
  await check('pending',primary);
  const before = calls.length;
  replies.push(['sync',{...study(spelling),saved_response:right}]);
  await click();
  await show('feedback');
  assert.deepEqual(calls.slice(before).map(c=>c[0]),['sync']);
  await clear();
  await load({stage:'learning',flow:{completed:true}},'ready_to_settle');
  replies.push(['settle',fail]);
  await click();
  await show('settle_failed');
  await check('settle-failed',primary);
  replies.push(['settle',{stage:'result',settlement:{...settled,forgot_items:[]}}]);
  await click();
  await show('result');
  await check('settle-success','[data-action=back]','.pv-review-link');
  await load(route=>route.fulfill({status:403,json:{ok:false,error:'desktop_paused'}}),'blocked');
  await check('blocked','[data-action=back]');
  await load({stage:'review_home',summary:{}},'save_failed',review);
  assert.doesNotMatch(await page.innerText('#pv-stage'),/没有到期/);
  await check('daily-failed',primary);
  await page.route('**/static/js/practice_vocabulary_page.js', route=>route.abort());
  await page.goto(origin+base);
  assert.match(await page.innerText('#pv-save'),/加载失败/);
  await check('script-missing','.pv-inter h2');
  await page.focus(back);
  await press();
  await page.waitForURL(origin+entry);
  assert.deepEqual(replies,[]);
  await page.close();
}
(async()=>{
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM,headless:true,
    args:['--disable-background-networking','--no-proxy-server','--mute-audio','--host-resolver-rules=MAP * ~NOTFOUND']});
  try { await run(browser); } finally { await browser.close(); }
})().catch(error=>{ console.error(error); process.exitCode=1; });
