'use strict';
const assert = require('node:assert/strict');

// Only visible labels and the known synthetic glossary determine our choices.
module.exports = async function words({wc, run, wait, click, back, mark, input, writes, network, settled, sleep}) {
  const glossary = {abandon:'放弃', benefit:'益处', derive:'得到'};
  const row = '[data-task-id="' + input.task + '"]';
  const primary = '#pv-bar [data-action=primary]';
  const state = async name => {
    await wait('document.querySelector("#pv-stage")?.dataset.studyState === ' + JSON.stringify(name) +
      ' && !document.querySelector("#pv-bar [aria-busy=true]")');
    assert(await run(`document.body.hasAttribute("data-word-study-v2") &&
      document.documentElement.scrollWidth<=innerWidth+1 &&
      !document.querySelector('audio,[src*="/dictation/"],[data-audio*="/dictation/"]') &&
      [...document.querySelectorAll('[data-audio]')].every(button=>button.dataset.audio.startsWith(location.pathname+'/audio/')) &&
      [...document.querySelectorAll('a')].every(a=>['/practice/desktop/','/practice/desktop/words/review'].includes(a.getAttribute('href')))`));
    mark(name);
  };
  const refresh = async name => {
    await settled();
    const n = writes.length;
    await new Promise(resolve => { wc.once('did-finish-load',resolve); wc.reload(); });
    await state(name);
    await settled();
    assert.equal(writes.length,n);
    mark('refresh-read-only-' + name);
  };
  const select = async (right, correction=false) => {
    const prompt = await run('document.querySelector(".pv-prompt-word,.pv-prompt-zh").textContent.trim()');
    const value = correction ? prompt : glossary[prompt];
    assert(Object.values(glossary).includes(value));
    const labels = await run('[...document.querySelectorAll(".pv-option-label")].map(n=>n.textContent.trim())');
    const idx = labels.findIndex(label => (label === value) === right);
    assert(idx >= 0);
    await click('[data-option="'+idx+'"]');
    return idx;
  };
  const go = async name => { await click(primary); await state(name); };
  const score = async () => {
    await state('result');
    assert(await run(`document.querySelector('.pv-score .big').textContent==='50%' &&
      document.querySelector('.pv-score .frac').textContent.includes('1 / 2') &&
      !document.querySelector('[data-option], #pv-answer, [data-action=primary]')`));
  };
  assert.equal(writes.length,0);
  await click('#practiceAssignedTasks '+row);
  await state('review_gate');
  await refresh('review_gate');
  assert.equal(writes.length,0);
  if (input.online) {
    await go('review_question');
  } else {
    await back(false);
    await click('#dailyWords');
    await state('review_home');
    await refresh('review_home');
    assert.equal(writes.length,0);
    await click('[data-action=review-start]');
    await state('review_question');
  }
  await refresh('review_question');
  assert.deepEqual(writes,['review/claim']);
  assert.equal(await run('document.querySelector(".pv-prompt-word").textContent'),'derive');
  await select(false);
  await go('review_feedback');
  await sleep(550);
  await go('review_correction');
  await select(true,true);
  await go(input.online ? 'familiarity' : 'review_done');
  if (!input.online) {
    assert(await run('document.querySelector(".pv-review-summary").textContent.includes("0 / 1")'));
    await back(false);
    await click('#practiceAssignedTasks '+row);
    await state('not_started');
    await refresh('not_started');
    assert(!writes.includes('sync') || writes.filter(k=>k==='sync').length===1);
    await go('familiarity');
  }
  mark(input.online ? 'preflight-cleared-to-assignment' : 'independent-due-settled');
  assert.equal(await run('document.querySelector(".pv-headword").textContent'),'abandon');
  if (!input.online) {
    await network(false);
    await go('save_failed');
    await network(true);
    await refresh('pending_write');
    mark('familiarity-offline-explicit-retry');
  }
  await click(primary);
  await wait('document.querySelector(".pv-headword")?.textContent==="benefit"');
  await refresh('familiarity');
  assert.equal(await run('document.querySelector(".pv-headword").textContent'),'benefit');
  await go('question');
  const idx = await select(true);
  await refresh('question');
  assert.equal(+await run('document.querySelector("[aria-checked=true]").dataset.option'),idx);
  mark('draft-restored');
  await go('feedback');
  await go('question');
  await select(false);
  if (!input.online) {
    await network(false);
    await go('save_failed');
    assert(await run('!document.querySelector(".pv-score,.pv-verdict")'));
    await network(true);
    await refresh('pending_write');
    mark('offline-explicit-retry');
  }
  await go('feedback');
  await refresh('feedback');
  await sleep(550);
  await go('correction');
  await refresh('correction');
  await select(true,true);
  await go('retry_intro');
  await go('question');
  await select(true);
  await go('feedback');
  if (!input.online) {
    // A fresh read after final feedback sees an uncommitted settlement.
    await back(false);
    await click('#practiceAssignedTasks '+row);
    await state('feedback');
    await sleep(550);
  }
  await click(primary);
  await score();
  await refresh('result');
  const n = writes.length;
  await back(false);
  await click('#practiceHistory summary');
  await click('#practiceHistoryTasks '+row);
  await score();
  await back(false);
  await click('#dailyWords');
  await state('review_home');
  assert(await run(`document.querySelector('.pv-review-summary').textContent.includes('没有到期') &&
    !document.querySelector('[data-action=review-start],[data-action=review-optional]')`));
  await refresh('review_home');
  await back(false);
  assert.equal(n,writes.length);
  for (const op of ['settle','review/settle','review/answers','review/corrections','corrections'])
    assert.equal(writes.filter(k=>k===op).length,1);
  mark('original-receipt-empty-daily-no-new-claim');
};
