'use strict';
const assert = require('node:assert/strict');

// Real controls and media element only. Never replace Audio, alter the model,
// inspect the answer payload or change system audio settings.
module.exports = async function sound({
  wc, run, wait, click, fill, back, mark, input, writes, request, settled,
}) {
  const task = '[data-task-id="' + input.task + '"]';
  const primary = '#pv-bar [data-action=primary]';
  const button = '[data-action=audio]';
  const media = 'document.querySelector("audio")';
  const label = 'document.querySelector(".pv-audio-label")?.textContent';
  const locked = 'document.querySelector("#pv-bar [data-action=primary]")?.disabled';
  const state = async name => {
    await wait('document.querySelector("#pv-stage")?.dataset.studyState===' + JSON.stringify(name));
    assert(await run(`document.documentElement.scrollWidth<=innerWidth+1 &&
      [...document.querySelectorAll('[data-audio]')].every(n=>n.dataset.audio.startsWith(location.pathname+'/audio/') &&
      /^[a-f0-9]{64}$/.test(n.dataset.audio.split('/').at(-1)))`));
    mark(name);
  };
  const go = async name => { await click(primary); await state(name); };
  const refresh = async name => {
    await settled();
    const count = writes.length;
    await new Promise(resolve => { wc.once('did-finish-load',resolve); wc.reload(); });
    await state(name);
    await settled();
    assert.equal(writes.length,count);
    mark('refresh-read-only-' + name);
  };
  const hear = async (tag, force=false) => {
    if (force || !await run('!!'+media)) await click(button);
    await wait(media+'?.currentTime>0.08 && !'+media+'.paused');
    const early = await run(media+'.currentTime');
    await wait(media+'?.ended && '+label+'==="重新播放"');
    const end = await run(media+'.currentTime');
    assert(end > early + .2);
    mark(tag+'-ms-'+Math.round(1000*early)+'-'+Math.round(1000*end));
    return end;
  };
  const type = async value => {
    await run('document.querySelector("#pv-answer").select()');
    await fill('#pv-answer',value);
  };
  const review = 'review_question';
  await click('#practiceAssignedTasks '+task);
  await state('review_gate');
  assert.equal(writes.length,0);
  if (input.online) await go(review);
  else {
    await back(false);
    await click('#dailyWords');
    await state('review_home');
    assert.equal(writes.length,0);
    mark('expected-missing');
    await click('[data-action=review-start]');
    await wait(label+'?.includes("重试")');
    assert(await run(locked+' && document.querySelector("[data-action=forgot]").disabled'));
    await type('draft');
    await run('document.querySelector("#pv-answer").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}))');
    await settled();
    assert.deepEqual(writes,['review/claim']);
    assert(await run(locked));
    await request('restore');
    mark('missing-no-answers-no-score-manual-retry');
  }
  const due = await hear('due',!input.online);
  assert(!await run(locked));
  const again = await hear('replay',true);
  assert.equal(due,again);
  await type('derivee');
  await refresh(review);
  assert(await run(locked+' && document.querySelector("#pv-answer").value==="derivee"'));
  await hear('due-restored');
  await go('review_feedback');
  assert(await run('document.querySelector("dd.correct").textContent.trim()==="derive"'));
  await hear('after-wrong');
  await go('review_correction');
  await type('derive');
  await refresh('review_correction');
  assert(await run('document.querySelector("#pv-answer").value==="derive"'));
  await hear('correction');
  await go(input.online ? 'familiarity' : 'review_done');
  if (!input.online) {
    assert(await run('document.querySelector(".pv-review-summary").textContent.includes("0 / 1")'));
    await back(false);
    await click('#practiceAssignedTasks '+task);
    await state('not_started');
    await go('familiarity');
  }
  assert(await run('document.querySelector(".pv-headword").textContent==="abandon"'));
  const word = await hear('bound');
  await click(button);
  await wait(media+'?.currentTime>0.1');
  // Hold only an observation reference across a real card change.
  await run('void (window.__observedClip = document.querySelector("audio"))');
  await click(primary);
  await wait('document.querySelector(".pv-headword")?.textContent==="£12.50"');
  assert(await run('window.__observedClip.paused && !window.__observedClip.getAttribute("src") && !window.__observedClip.isConnected'));
  mark('previous-playback-stopped');
  const amount = await hear('currency');
  assert.equal(new Set([due,word,amount]).size,3);
  await go('question');
  const choose = async right => {
    const labels = await run('[...document.querySelectorAll(".pv-option-label")].map(n=>n.textContent.trim())');
    const idx = labels.findIndex(text => (text==='放弃')===right);
    assert(idx>=0);
    await click('[data-option="'+idx+'"]');
    return idx;
  };
  const seen = [];
  for (let n=0;n<3;n++) {
    const kind = await run('document.querySelector(".pv-mode").textContent');
    const numeric = kind === '数字听写', choice = kind === '听音选义';
    assert(numeric || choice || kind === '听音拼写');
    assert(!seen.includes(kind));
    seen.push(kind);
    assert(await run('!document.querySelector("#pv-stage").innerText.includes("abandon") && !document.querySelector("#pv-stage").innerText.includes("£12.50")'));
    assert.equal(await hear(numeric?'numeric':choice?'choice':'spell'),numeric?amount:word);
    if (choice) {
      const idx = await choose(input.online);
      await refresh('question');
      assert.equal(await run('+document.querySelector("[aria-checked=true]").dataset.option'),idx);
    } else {
      const draft = numeric?'£12.50':input.online?'abandn':'abandon';
      if (numeric) assert(await run('document.querySelector("#pv-answer").placeholder==="按提示输入答案"'));
      await type(draft);
      await refresh('question');
      assert.equal(await run('document.querySelector("#pv-answer").value'),draft);
    }
    assert(await run(locked));
    await hear('after-refresh');
    await go('feedback');
    const wrong = !numeric && (choice !== input.online);
    assert(await run('!!document.querySelector(".pv-verdict--'+(wrong?'bad':'ok')+'")'));
    if (wrong) {
      await refresh('feedback');
      await hear('wrong-replay');
      if (choice) {
        await go('correction');
        await hear('word-correction');
        await choose(true);
      }
    }
    await go(n===2?'retry_intro':'question');
  }
  await go('question');
  assert.equal(await hear('retry'),word);
  if (input.online) await type('abandon'); else await choose(true);
  await go('feedback');
  await hear('retry-feedback');
  await go('result');
  const receipt = () => run('document.querySelector(".pv-score .big").textContent==="66.7%" && document.querySelector(".pv-score .frac").textContent.includes("2 / 3")');
  assert(await receipt());
  await refresh('result');
  const count = writes.length;
  await back(false);
  await click('#practiceHistory summary');
  await click('#practiceHistoryTasks '+task);
  await state('result');
  assert(await receipt());
  await back(false);
  assert.equal(count,writes.length);
  for (const op of ['settle','review/settle','review/answers','review/corrections'])
    assert.equal(writes.filter(k=>k===op).length,1);
  assert.equal(writes.filter(k=>k==='corrections').length,input.online?0:1);
  assert.equal(writes.filter(k=>k==='answers').length,4);
  mark('receipt-2-of-3-reopen-no-repeat');
};
