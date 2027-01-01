'use strict';
// Run from the repo root with GALLERY_PYTHON and GALLERY_CHROMIUM.
// Optional GALLERY_PICTURES is a private output directory. No socket or library recording.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const {allowRequest, entry} = require('../../desktop/src/main/policy.ts');
const origin = 'https://127.0.0.1:19472';
const fixture = body => JSON.parse(execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python',
  ['-IB','tests/desktop_listening_locate_fixture.py', ...(body ? ['grade'] : [])],
  {input:body && JSON.stringify(body), maxBuffer:2*1024*1024}));
const pages = fixture();
const recording = Buffer.from(pages.recording,'base64');
const headers = {'content-security-policy':"default-src 'self'; script-src 'self' 'nonce-" + pages.nonce +
  "'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'none'; object-src 'none'; " +
  "worker-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"};
const names = {sentence:'答案句精听', passage:'答案片段精听', manual:'手动选段精听'};
const lr = name => '[data-lr="'+name+'"]';
const chip = n => '.q-chip[data-id="q'+n+'"]';

async function run(browser) {
  const page = await browser.newPage({viewport:{width:1280,height:840}, permissions:[],offline:true,
    serviceWorkers:'block',acceptDownloads:false,reducedMotion:'reduce'});
  page.setDefaultTimeout(6000);
  const errors=[];
  let receipt, posts=0, reopens=0;
  const task = {id:8,title:'Community garden workshop',date:'2026-12-26',source_label:'听力',
    status:'done', desktop_listening:{material:pages.test_id,scope:2,attempt:27,correct:4,total:10}};
  page.on('pageerror', error=>errors.push(error.message));
  page.on('console', message=>{if (/content security policy/i.test(message.text())) errors.push(message.text());});
  await page.route('**/*', async route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    const type=({document:'mainFrame',fetch:'xhr'})[req.resourceType()] || req.resourceType();
    try {
      assert(allowRequest(origin,req.url(),req.method(),type,true),path);
      if (path.startsWith('/static/')) return await route.fulfill({path:'.'+path});
      if (path===entry) return await route.fulfill({contentType:'text/html',body:pages.home});
      const api = {
        '/api/practice/identity':{ok:true,owner_key:'synthetic'},
        '/api/practice/tasks':{groups:{today:[task]}}, '/api/practice/mock-exams':{sessions:[]},
        '/api/practice/recent':{records:[]}, '/api/practice/history':{records:[]},
      }[path];
      if (api) return await route.fulfill({json:api});
      if (path===pages.path) {
        const body=receipt ? pages.receipt : pages.task;
        assert.doesNotMatch(body,/answer_clips|row_index|inside the greenhouse|全.*由花园提供|seedling/);
        return await route.fulfill({headers,body,contentType:'text/html'});
      }
      if (path===pages.path+'/audio/'+pages.version) {
        const start=Number(req.headers().range?.match(/bytes=(\d+)/)?.[1] || 0);
        const range='bytes '+start+'-'+(recording.length-1)+'/'+recording.length;
        return await route.fulfill({status:206,contentType:'audio/wav',body:recording.subarray(start),
          headers:{'accept-ranges':'bytes','content-range':range}});
      }
      if (path===pages.path+'/submit') {
        assert.equal(++posts,1);
        const data=req.postDataJSON();
        assert.deepEqual(data.answers,{q11:'orchard',q12:'','q13,q14':'A,B',q15:'pond',q16:'',
          q17:'A,C',q18:'A',q19:'pot',q20:'flower'});
        receipt=fixture(data);
        assert.deepEqual(receipt.submission.answers,data.answers);
        assert.deepEqual(receipt.result.blank_numbers,[12,16]);
        assert.equal(receipt.result.correct,4);
        assert.equal(receipt.result.total,10);
        assert.equal(receipt.result.results[2].status,'partial');
        assert.equal(receipt.result.results[2].awarded,1);
        assert.doesNotMatch(JSON.stringify(receipt.review),/"(audio_review|audio_timeline|img_local|start|end)":/);
        assert.deepEqual(Object.keys(receipt.answer_clips).sort(),
          ['q11','q12','q13','q14','q15','q16','q17','q18','q19']);
        for (const [n,i,j] of [[11,1,1],[12,2,4],[13,5,7],[15,8,8],[17,9,10],[18,11,11],[19,12,12]]) {
          const clip=cue(n);
          assert.deepEqual([clip.kind,clip.row_index ?? clip.start_row_index,clip.end_row_index],
            [i===j?'sentence':'passage',i,j]);
        }
        assert.deepEqual(cue(13),cue(14));
        assert.deepEqual(cue(15),cue(16));
        return await route.fulfill({json:receipt});
      }
      if (path===pages.path+'/submission') {
        if (receipt) {
          assert.equal(req.headers()['x-practice-receipt'],'27');
          reopens++;
        }
        return await route.fulfill({json:receipt || {ok:true,received:false,submission:null}});
      }
      throw Error('unexpected route '+path);
    } catch (error) {
      errors.push(error.message);
      console.error(path,error.message);
      await route.abort().catch(()=>{});
    }
  });

  const click = sel=>page.locator(sel).click();
  const wait = sel=>page.locator(sel).waitFor({state:'visible'});
  const diagram = async image=>image.evaluate(async img=>{
    await img.decode();
    return [img.src.startsWith('data:image/png;base64,'),img.naturalWidth,img.naturalHeight];
  });
  const cue = n=>receipt.answer_clips['q'+n];
  const pauseAt = time=>page.waitForFunction(t=>audio.paused && !audio.seeking &&
    Math.abs(audio.currentTime-t)<.05,time);
  const seek = (time,selector=lr('seek'))=>page.locator(selector).evaluate((el,t)=>{
    el.value=String(t);
    el.dispatchEvent(new Event('input',{bubbles:true}));
  },time);
  const layout = async name=>{
    await page.evaluate(()=>document.fonts.ready);
    const bad=await page.evaluate(()=>{
      const elements = [document.documentElement,...document.querySelectorAll(
        '#spBottom,#spReview,#spEvidence,.sp-answers,.dl-study,.dl-track,.dl-controls,#dlAnswer,.dl-attempt')];
      return elements.filter(el=>el.clientWidth && el.scrollWidth>el.clientWidth+1)
        .map(el=>el.id || el.className || el.tagName);
    });
    assert.deepEqual(bad,[],name);
    for (const action of ['close','play']) {
      const rect=await page.locator(lr(action)).boundingBox();
      assert(rect && rect.x>=0 && rect.y>=0 && rect.x+rect.width<=page.viewportSize().width+1 &&
        rect.y+rect.height<=page.viewportSize().height+1,action);
    }
    if (name && process.env.GALLERY_PICTURES)
      await page.screenshot({path:process.env.GALLERY_PICTURES+'/'+name+'.png'});
    assert.deepEqual(errors,[]);
  };

  async function select(n) {
    await click(chip(n));
    await wait('.sp-card h2:text("第 '+n+' 题")');
    await wait(lr('open')+':enabled');
    const clip=cue(n);
    const figure='.sp-prompt + details.dl-figure';
    if ([15,16].includes(n)) {
      await click(figure+' summary:text("查看题图")');
      await wait(figure+'[open] img');
      assert.deepEqual(await diagram(page.locator(figure+' img')),[true,32,16]);
    } else {
      assert.equal(await page.locator('details.dl-figure').count(),0);
    }
    assert.equal(await page.innerText(lr('open')),names[clip?.kind || 'manual'],'question '+n);
    assert.equal(await page.isVisible(lr('manual')),!!clip);
    const proof=await page.locator('#transcriptPanel .dl-proof').evaluateAll(rows=>rows.map(r=>+r.dataset.line));
    const numbers=[];
    if (clip) for(let i=clip.row_index ?? clip.start_row_index;i<=clip.end_row_index;i++) numbers.push(i+1);
    assert.deepEqual(proof,numbers,'transcript rows q'+n);
    if (clip) {
      const range=numbers.length===1 ? String(numbers[0]) : numbers[0]+'–'+numbers.at(-1);
      assert.match(await page.innerText('.dl-proof-info strong'),new RegExp('第 '+range+' 句'));
    }
  }

  async function listen(n,{override=false,picture=false,play=false}={}) {
    await select(n);
    const clip=override ? null : cue(n), mode=clip?.kind || 'manual';
    const opener=lr(override?'manual':'open');
    const before=await page.evaluate(()=>({time:audio.currentTime,rate:audio.playbackRate}));
    const answers=await page.locator('.sp-answers strong').allTextContents();
    const unit=receipt.submission.results.find(r=>r.ids.includes('q'+n));
    const submitted=unit.value || '未作答';
    assert.deepEqual(answers.map(a=>a.split(' · ')[0]),[submitted,unit.answer]);
    await click(opener);
    await wait('dialog.dl-study[open][data-mode="'+mode+'"]');
    assert.equal(await page.innerText('#dlTitle'),names[mode]);
    assert.equal(await page.isVisible('#dlAnswer'),false);
    const start=clip?.start ?? 45.5, end=clip?.end ?? 48.5;
    if (clip) {
      assert((await page.innerText(lr('range'))).startsWith(mode==='sentence'?'答案句':'答案片段'));
      assert.equal(await page.locator(lr('a')).count(),0);
      assert.equal(+await page.getAttribute(lr('seek'),'min'),start);
      assert.equal(+await page.getAttribute(lr('seek'),'max'),end);
    } else {
      await seek(start); await click(lr('a'));
      await seek(end); await click(lr('b'));
      assert.match(await page.innerText(lr('range')),/0:45.5 – 0:48.5/);
    }
    await pauseAt(start);
    if (play) {
      await click(lr('play'));
      await page.waitForFunction(t=>!audio.paused && audio.currentTime>t+.12,start);
      await click(lr('play'));
      await page.selectOption(lr('rate'),'0.75');
      assert.equal(await page.evaluate(()=>audio.playbackRate),.75);
      await seek(end-.6); await pauseAt(end-.6);
      await click(lr('play'));
      await wait(lr('status')+':text("已播完")').catch(async error=>{
        console.error(n,await page.innerText(lr('status')),await page.evaluate(()=>({
          time:audio.currentTime, paused:audio.paused, seeking:audio.seeking, rate:audio.playbackRate
        })));
        throw error;
      });
      assert(await page.evaluate(t=>audio.paused && Math.abs(audio.currentTime-t)<.15,end));
      await click(lr('loop'));
      await seek(end-.6); await pauseAt(end-.6);
      await click(lr('play'));
      await page.waitForFunction(t=>!audio.paused && audio.currentTime>=t && audio.currentTime<t+1,start);
      await click(lr('play'));
      await seek(start); await pauseAt(start);
    }
    if (picture && mode==='sentence') {
      await page.fill('#dlInput',"We'll meet inside the garden at nine.");
      await click(lr('check'));
      assert.deepEqual(await page.locator('#dlAnswer mark').allTextContents(),['greenhouse','garden']);
    } else {
      if (picture && mode==='passage') await page.fill('#dlInput',
        'The garden will supply all the seeds. Please bring your own boots. You can borrow a pair of glasses from us.');
      if (picture && mode==='manual') await page.fill('#dlInput','Before you leave, choose a seedling to take home.');
      await click(lr('reveal'));
    }
    assert.deepEqual(await page.locator('.dl-attempt dd').allTextContents(),[submitted,unit.answer]);
    if (unit.value && !unit.correct) assert((await page.innerText('.dl-original')).includes(unit.value));
    const text=await page.innerText('#dlAnswer');
    const rows=receipt.review.sections[0].transcript;
    for (const [i,row] of rows.entries()) {
      const included=!clip || (i>=(clip.row_index ?? clip.start_row_index) && i<=clip.end_row_index);
      assert.equal(text.includes(row.en),included,'English row '+i+' q'+n);
      assert.equal(text.includes(row.cn),included,'Chinese row '+i+' q'+n);
    }
    await layout(picture ? mode : null);
    if (picture && mode==='passage') {
      await click(lr('check'));
      assert.deepEqual(await page.locator('#dlAnswer mark').allTextContents(),['gloves','glasses']);
    }
    if (!clip) {
      await click(lr('reset'));
      assert(await page.isDisabled(lr('loop')));
      assert.match(await page.innerText(lr('range')),/^本节/);
    }
    await click(lr('close'));
    await pauseAt(before.time);
    assert.equal(await page.evaluate(()=>audio.playbackRate),before.rate);
    assert.equal(await page.evaluate(()=>currentQuestionId),'q'+n);
    assert.deepEqual(await page.locator('.sp-answers strong').allTextContents(),answers);
    assert(await page.locator(opener).evaluate(el=>document.activeElement===el));
    assert.equal(await page.locator('.dl-study').count(),0);
    console.log('review',n,mode,page.viewportSize().width);
  }

  await page.goto(origin+pages.path);
  await wait('#spHint');
  await page.waitForFunction(()=>audio.readyState>=1 && audio.duration===54);
  assert.equal(await page.locator(lr('open')).count(),0);
  assert.deepEqual(await diagram(page.locator('#sectionsRoot .group:has([data-id=q15]) img')),[true,32,16]);
  await page.fill('input.answer-unit[data-id=q11]','orchard');
  for (const k of ['A','B']) await page.check('[data-kind=checkbox-set] input[value='+k+']');
  await page.fill('input.answer-unit[data-id=q15]','pond');
  for (const k of ['A','C']) await page.check('[data-id=q17] input[value='+k+']');
  await page.check('[data-id=q18] input[value=A]');
  await page.fill('input.answer-unit[data-id=q19]','pot');
  await page.fill('input.answer-unit[data-id=q20]','flower');
  await click('#submitBtn'); await click('#spConfirm'); await wait('#spReview > nav');
  await click('#spReview [data-mode=all]');
  await seek(9,'#spSeek'); await pauseAt(9);
  for (let n=11;n<=20;n++) {
    const picture=[11,13,20].includes(n);
    await listen(n,{picture,play:picture});
  }
  await listen(11,{override:true});
  await listen(13,{override:true});
  await click('#spReview [data-mode=wrong]'); await select(11);
  for (const n of [18,20]) {
    await click('#nextQuestion');
    await wait('.sp-card h2:text("第 '+n+' 题")');
    await wait('.sp-answers .wrong');
  }
  await wait('#nextQuestion[data-review-exit]');
  await click('#spReview [data-mode=blank]'); await wait('.sp-answers .blank');
  await click('#spReview [data-mode=partial]'); await wait('.sp-answers .partial');
  await click('#nextQuestion[data-review-exit]');
  await click('#taskResults a[data-task-id="8"]');
  await wait('#spReview > nav');
  assert.equal(reopens,1);
  await click('#spReview [data-mode=all]');
  for (const [width,height] of [[1024,700],[768,600]]) {
    await page.setViewportSize({width,height});
    for (const n of [11,12,20]) await listen(n);
  }
  // One graded group can have separate evidence by printed question ID.
  const shared=receipt.answer_clips.q14;
  receipt.answer_clips.q14={...shared,kind:'sentence',row_index:7,start:24.5};
  delete receipt.answer_clips.q14.start_row_index;
  await page.reload(); await wait('#spReview > nav');
  await listen(13); await listen(14);
  delete receipt.answer_clips.q14;
  await page.reload(); await wait('#spReview > nav');
  await listen(13); await listen(14);
  assert.equal(posts,1);
  assert.equal(reopens,3);
  assert.deepEqual(errors,[]);
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM,
    args:['--mute-audio','--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND']});
  try { await run(browser); } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
