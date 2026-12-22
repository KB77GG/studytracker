// Observe real HTMLMediaElement time and the released receipt. All state changes
// come from controls, typing through Electron or a normal reload.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {once} = require('node:events');

module.exports = async function listening({
  wc, win, run, wait, element, click, fill, back, sibling, task, pathFor, row, confirm, until, current, mark, lab, sleep,
}) {
  const first = 'input[data-id="q11"]', second = 'input[data-id="q12"]';
  const a = '[data-kind="checkbox-set"] input[value=A]', c = '[data-kind="checkbox-set"] input[value=C]';
  const ready = `!!document.querySelector('body[data-desktop-listening][data-listening-v2][data-review-v2] #spListeningBar') &&
    document.querySelector('#submitBtn')?.dataset.listeningReady === 'true' && document.querySelector('#audio')?.readyState >= 1 &&
    document.querySelector('#spScope')?.textContent.includes('11–14')`;
  const open = async (selector, id) => {
    assert.equal(await run(element(selector) + '.href'), pathFor(id));
    await click(selector);
    await until(() => wc.getURL() === pathFor(id) && !wc.isLoadingMainFrame() && run(ready));
    assert(await run(`!document.querySelector('a[href], #resetBtn, #dictationView, #spWord, #spBookmark, #spExpand') &&
      document.querySelectorAll('audio').length === 1 && document.querySelector('#audio').paused &&
      document.querySelectorAll('#questionNav .q-chip').length === 4 &&
      !document.body.innerText.includes('Hidden topic') &&
      [...document.querySelectorAll('script:not([src])')].every(s=>s.nonce.length===48) &&
      document.querySelector('#spTop').scrollWidth <= innerWidth`));
    current();
  };
  const blank = () => run(`!${element(first)}.value && !${element(second)}.value && !${element(a)}.checked &&
    !${element(c)}.checked && !document.querySelector('.sp-pairs-open') && document.querySelector('audio').currentTime === 0`);
  const ms = () => run('Math.round(document.querySelector("audio").currentTime * 1000)');
  const stable = async t => {
    await sleep(400);
    assert(await run('document.querySelector("audio").paused'));
    assert(Math.abs(await ms() - t) < 60);
  };
  const play = async threshold => {
    await click('#spPlay');
    await wait(`!document.querySelector("audio").paused && document.querySelector("audio").currentTime > ${threshold/1000}`);
  };
  win.setSize(1024,700);
  await open(row(task),task);
  assert(await blank());
  const source = await run('document.querySelector("audio").src');
  assert(source.startsWith(pathFor(task) + '/audio/') && /^[a-f0-9]{64}$/.test(source.split('/').at(-1)));
  assert.equal(await run('document.querySelector("audio").duration'),18);
  mark('assigned-second-section-initially-paused');
  await play(550);
  await click('#spPlay');
  const pausedMs = await ms();
  await stable(pausedMs);
  await play(pausedMs + 450);
  const afterResumeMs = await ms();
  await click('#questionNav [data-id="q12"]');
  await wait('!!document.querySelector("#questionNav .is-current[data-id=q12]")');
  const afterSwitchMs = await ms();
  assert(afterSwitchMs >= afterResumeMs - 20);
  await wait(`document.querySelector("audio").currentTime > ${(afterSwitchMs + 280)/1000}`);
  await click('#spPlay');
  const saved = await ms();
  await stable(saved);
  mark('play-pause-stable-resume-switch-keeps-playing');
  await fill(first,'Monday');
  await click(a);
  await wait('document.querySelector("#answeredCount").textContent === "2"');
  await click('#spOverview');
  await wait('document.querySelector("#spCard[open]")?.textContent.includes("已答 2 / 4")');
  await click('#spReturn');
  await click(c);
  await wait('document.querySelector("#answeredCount").textContent === "3" && !!document.querySelector("[data-practice-save-status][data-tone=saved]")');
  await sleep(500);
  const loaded=once(wc,'did-finish-load');
  wc.reload();
  await loaded;
  await wait(ready);
  await wait(`${element(first)}.value === "Monday" && !${element(second)}.value && ${element(a)}.checked && ${element(c)}.checked &&
    Math.abs(document.querySelector("audio").currentTime - ${saved/1000}) < .1`);
  const restoredMs = await ms();
  await stable(restoredMs);
  assert.equal(await run('document.querySelector("audio").src'),source);
  mark('reload-stable-source-paused-at-saved-time-three-answers');
  fs.writeFileSync(path.join(lab, 'playback'), JSON.stringify({
    version:source.split('/').at(-1), pausedMs, afterResumeMs, afterSwitchMs, restoredMs,
  }));
  await play(restoredMs + 240);
  await click('[data-practice-back]');
  await wait('!!document.querySelector("#practiceExitDialog[open]") && document.querySelector("audio").paused');
  await click('[data-practice-exit-cancel]');
  await wait('!document.querySelector("#practiceExitDialog[open]")');
  await back(true);
  assert(!wc.isCurrentlyAudible());
  assert(await run('document.querySelector("#heroCount").textContent === "已答 3 / 4" && document.querySelector("#heroGo").textContent.includes("继续听力")'));
  await open(row(sibling), sibling);
  assert(await blank());
  assert.notEqual(await run('document.querySelector("audio").src'),source);
  await back(true);
  mark('stop-on-leave-and-separate-sibling-draft-shared-count');
  await open('#heroGo', task);
  assert(await run(`${element(first)}.value === "Monday" && ${element(a)}.checked && ${element(c)}.checked`));
  await fill(second,'museum');
  await click('#submitBtn');
  await wait('document.querySelector("#spCheck[open]")?.textContent.includes("已答 4 / 4")');
  mark('four-printed-slots-three-answer-units');
  await confirm();
  const review = async () => {
    await wait(`document.querySelector('body.result-mode[data-receipt] #spGrade')?.textContent.includes('已收卷')`);
    mark('score-visible');
    await click('#spReview [data-mode=wrong]');
    await wait(`!!document.querySelector('#spReview [data-mode=wrong].on') &&
      document.querySelector('#spReview h2')?.textContent.includes('第 12 题') && !!document.querySelector('.sp-pairs-open')`);
    assert(await run(`document.querySelector('#spGrade').textContent.includes('3 / 4') &&
      document.querySelector('#spGrade').textContent.includes('错题 1') &&
      document.querySelector('.sp-answers .wrong strong').textContent === 'museum' &&
      document.querySelector('.sp-answers .right strong').textContent === 'harbour' &&
      [...document.querySelectorAll('#sectionsRoot input')].every(i=>i.disabled) &&
      !document.querySelector('#spBookmark,#spWord,#resetBtn,#spReview [data-mode=saved]') &&
      !document.querySelector('#submitBtn').getClientRects().length &&
      document.querySelector('#spTop').scrollWidth <= innerWidth && document.documentElement.scrollWidth <= innerWidth`));
    const id = await run('Number(document.body.dataset.receipt)');
    assert(Number.isSafeInteger(id) && id > 0);
    await click('.sp-pairs-open');
    await wait(`document.querySelector('.sp-pairs[open] [data-pair=number]')?.textContent.includes('自主对照')`);
    assert(await run(`document.querySelector('.sp-pairs').scrollWidth <= document.querySelector('.sp-pairs').clientWidth &&
      document.querySelector('.pp-lines').textContent.includes('Board the free shuttle') &&
      !document.querySelector('.pp-lines').textContent.includes('Hidden topic')`));
    return id;
  };
  const receipt = await review();
  const pick = async (area, word) => {
    const pos=await run(`[...document.querySelectorAll('${area} button[data-word]')].findIndex(b=>b.textContent===${JSON.stringify(word)})`);
    assert(pos >= 0);
    await run(`document.querySelectorAll('${area} button[data-word]')[${pos}].click()`);
  };
  await pick('.pp-prompt','catch');
  await pick('.pp-lines','Board');
  await click('[data-pair=check]');
  assert(await run(`document.querySelector('[data-pair=cue]').textContent==='catch' &&
    document.querySelector('[data-pair=phrase]').textContent==='Board' &&
    document.querySelector('.pp-feedback').innerText.includes('自行判断') &&
    document.querySelector('.pp-feedback').innerText.includes('Catch and board') &&
    !document.querySelector('.pp-feedback').innerText.includes('参考对应')`));
  mark('wrong-twelve-selected-catch-board-manual-analysis');
  await click('[data-pair=clear]');
  await click('[data-pair=close]');
  await wait('!document.querySelector(".sp-pairs")');
  await back(false);
  assert(await run(`${element(row(task))}.textContent.includes('得分 3/4 · 听力复盘') &&
    ${element(row(sibling))}.dataset.status !== 'done' && ${element('#heroGo')}.href === ${JSON.stringify(pathFor(sibling))}`));
  await click('#practiceHistory summary');
  await open('#practiceHistoryTasks a[data-task-id="' + task + '"]',task);
  assert.equal(await review(),receipt);
  await click('[data-pair=close]');
  await back(false);
  return receipt;
};
