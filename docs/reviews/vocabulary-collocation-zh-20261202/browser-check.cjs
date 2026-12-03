const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const out = __dirname;
(async () => {
  const browser = await chromium.launch({headless: true, ...(process.env.QA_CHROME ? {executablePath:process.env.QA_CHROME}: {})});
  const page = await browser.newPage({viewport:{width:1280,height:900}});
  const errors = [], checks = [];
  let flow;
  page.on('pageerror', e=>errors.push(e.message));
  page.on('response', async response=>{
    if(response.url().includes('/api/practice/vocabulary/')) {
      const data=await response.json().catch(()=>({}));
      if(data.flow) flow=data.flow;
    }
  });
  async function shot(name, width) {
    await page.setViewportSize({width,height:900});
    if(name.startsWith('editor')) await page.locator('#collocation-dialog').screenshot({path:path.join(out,name+'.png')});
    else await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(!name.startsWith('editor')) assert(await page.evaluate(()=>[...document.querySelectorAll('.pv-stage,.pv-collocations')].every(n=>n.scrollWidth<=n.clientWidth+1)));
    checks.push(name+': no horizontal overflow');
  }
  await page.goto('http://127.0.0.1:5122/__qa/start/comprehensive');
  await page.locator('.pv-collocation-row').first().waitFor();
  assert.equal(await page.locator('.pv-collocation-row').count(),3);
  await shot('familiarity-desktop',1280);
  await shot('familiarity-mobile',390);
  for(const width of [320,768,1440]) {
    await page.setViewportSize({width,height:900});
    assert(await page.evaluate(()=>[document.documentElement,...document.querySelectorAll('.pv-stage,.pv-collocations')].every(n=>n.scrollWidth<=n.clientWidth+1)));
    checks.push('familiarity width '+width+': no overflow');
  }
  await page.setViewportSize({width:1280,height:900});
  let captured=false, wrong=false, completed=false, corrections=0;
  for(let step=0;step<85;step++) {
    await page.waitForTimeout(180);
    if(await page.locator('.pv-result').count()) {completed=true;break;}
    const primary=page.locator('[data-action="primary"]');
    const label=(await primary.innerText()).trim();
    if(label.startsWith('提交')) {
      const q=flow.current_question;
      const answers=await (await page.request.get('http://127.0.0.1:5122/__qa/answers')).json();
      const expected=answers[q.learning_question_id];
      if(!label.includes('订正')) {
        assert(!JSON.stringify(q).includes('usage_pattern_glosses'));
        assert(!JSON.stringify(q).includes('自然保护区'));
      } else corrections++;
      const makeWrong=!wrong && expected.word==='reserve' && !label.includes('订正');
      if(await page.locator('#pv-answer').count()) {
        await page.locator('#pv-answer').fill(makeWrong?'错误':String(expected.answer));
      } else {
        const options=q.question.options;
        const index=options.findIndex(option=>String(option.id)===String(expected.answer_option_id) || option.label===expected.answer);
        assert(index>=0);
        await page.locator('.pv-opt').nth(makeWrong?(index+1)%options.length:index).click();
      }
      if(makeWrong)wrong=true;
    }
    if(label.startsWith('继续') && !captured && (await page.locator('.pv-fb-word').textContent().catch(()=>''))==='reserve') {
      assert.equal(await page.locator('.pv-collocation-row').count(),3);
      await shot('feedback-desktop',1280);
      await shot('feedback-mobile',390);
      await page.reload();
      await page.locator('.pv-fb-word').waitFor();
      assert.equal(await page.locator('.pv-collocation-row').count(),3);
      captured=true;checks.push('feedback reload preserved all pairs');
      await page.setViewportSize({width:1280,height:900});
    }
    if(label.startsWith('继续')) await page.waitForTimeout(650);
    await primary.click();
  }
  console.log({completed,captured,wrong,corrections});
  assert(completed && captured && wrong && corrections>0);
  checks.push('real comprehensive flow: wrong answer → feedback → reload → correction → completion');
  await page.goto('http://127.0.0.1:5122/__qa/review');
  await page.getByRole('button',{name:'开始复习'}).click();
  await page.locator('#pv-answer').fill('贡献');
  await page.locator('[data-action="primary"]').click();
  await page.locator('.pv-collocation-row').waitFor();
  assert((await page.locator('.pv-collocation-row').innerText()).includes('有助于'));
  await page.reload();
  await page.locator('.pv-collocation-row').waitFor();
  assert((await page.locator('.pv-collocation-row').innerText()).includes('有助于'));
  await shot('review-feedback-desktop',1280);
  await page.waitForTimeout(650);
  await page.locator('[data-action="primary"]').click();
  await page.locator('.pv-headword').waitFor();
  checks.push('review feedback → reload → settlement → task familiarity');
  await page.goto('http://127.0.0.1:5122/__qa/admin');
  await page.locator('[data-review-mode="examples"]').click();
  await page.locator('[data-word-id]').filter({has:page.locator('.word-main', {hasText:/^reserve$/})}).getByRole('button', {name:'搭配中文', exact:true}).click();
  await page.locator('#collocation-dialog[open]').waitFor();
  assert.equal(await page.locator('#collocation-dialog input').count(),3);
  await page.locator('#collocation-dialog input').last().fill('留作备用；以备后用');
  await page.locator('#collocation-dialog [data-action="save"]').click();
  await page.locator('[data-message]').filter({hasText:'已审核保存'}).waitFor();
  await shot('editor-desktop',1280);
  checks.push('actual admin endpoint saved reviewed translations');
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(out,'browser-results.json'),JSON.stringify({checks,pageErrors:errors,completed,corrections},null,2));
  await browser.close();
  console.log(JSON.stringify({checks,pageErrors:errors,completed,corrections}));
})().catch(e=>{console.error(e);process.exit(1)});
