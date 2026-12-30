// Desktop presentation only. The shared page owns drafts, writes and transitions.
(() => {
  'use strict';
  const stage = document.querySelector('[data-desktop-words] #pv-stage');
  if (!stage) return;
  const bar = document.getElementById('pv-bar');
  const save = document.getElementById('pv-save');
  const help = document.getElementById('pv-help-dialog');
  const $ = selector => stage.querySelector(selector);

  // A keyup can arrive before a fast local receipt. Keep the next card from
  // consuming the same burst, even if focus has moved to a native button.
  let advanceAt = -Infinity, revision = 0, previousRevision = 0;
  function resetKeys() { advanceAt = -Infinity; }
  document.addEventListener('pointerdown', resetKeys, true);
  // The engine updates the draft on document; reflect an emptied field afterwards.
  window.addEventListener('input', event => {
    resetKeys();
    if (event.target.id === 'pv-answer' && !event.target.value.trim() && !event.target.readOnly)
      status('未提交');
  });
  document.addEventListener('keydown', event => {
    if (help.open || event.isComposing || event.keyCode === 229 ||
        event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key;
    if ((key === 'PageUp' || key === 'PageDown') && stage.scrollHeight > stage.clientHeight) {
      event.preventDefault();
      stage.scrollBy(0, (key === 'PageUp' ? -1 : 1) * stage.clientHeight * .84);
      return;
    }
    const familiar = stage.dataset.studyState === 'familiarity';
    const advance = (key === 'Enter' && !event.target.closest('a,#pv-help,[data-audio]')) ||
      (familiar && ['ArrowLeft','ArrowRight'].includes(key)) ||
      (key === ' ' && event.target.closest('#pv-bar button'));
    if (!advance) {
      if (!event.repeat && (key === 'Tab' || /^(?:[1-4]|Arrow\w+)$/.test(key))) resetKeys();
      return;
    }
    const now = performance.now();
    const burst = previousRevision !== revision && now - advanceAt < 360;
    advanceAt = now;
    if (event.repeat || burst) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return;
    }
    previousRevision = revision;
  }, true);

  // The shared focus hook compares against the window. Our paper has its own
  // scrollport below the phase meter, including after restoring a draft.
  function reveal(target) {
    if (!target?.matches('#pv-answer,[data-option]') || !stage.contains(target)) return;
    const area = stage.getBoundingClientRect(), rect = target.getBoundingClientRect();
    if (rect.top < area.top + 5 || rect.bottom > area.bottom - 5)
      target.scrollIntoView({block:'nearest'});
  }
  stage.addEventListener('focusin', event => reveal(event.target));

  // A pointer replay should not strand typing on the replay button.
  stage.addEventListener('click', event => {
    if (event.detail && event.target.closest('[data-audio]')) {
      const field = $('#pv-answer, [role=radio][tabindex="0"]');
      (field || stage).focus({preventScroll:true});
    }
  });

  function status(text, tone = '') {
    save.dataset.tone = tone;
    save.textContent = text;
  }
  function actionLabel(text) {
    const button = bar.querySelector('[data-action=primary]');
    const label = button?.querySelector('.pv-primary-label');
    if (label) label.textContent = button.dataset.label = text;
  }
  function summaryCard(hint, {state, data}) {
    const {el} = window.PracticeVocabularyDetails;
    const card = $('.pv-inter');
    if (state === 'not_started') {
      const intro = el('div','dv-intro');
      const guide = el('dl','dv-guide');
      intro.append(el('span','ws-caption','单词任务'),card.querySelector('h2'),card.querySelector('p'));
      guide.append(el('dt','','先认识单词'),el('dd','','看词义，听发音，读例句。用方向键回看或继续。'),
        el('dt','','再凭记忆答题'),el('dd','','按提示选择或拼写。想不起来时点“忘了”，再按提示订正。'));
      card.append(intro, guide);
    }
    if (state !== 'review_home' && state !== 'review_done') return;
    const summary = data.summary;
    const due = summary.review_due_count ?? summary.due_count;
    if (state === 'review_home' && due) {
      const limit = Math.min(20, Number(summary.batch_limit) || 20);
      card.querySelector('h2').replaceChildren('有 ',el('strong','dv-count',due),' 项到期训练');
      card.querySelector('p').textContent = '优先复习错词，也包含到期巩固。每批最多 ' + limit + ' 题。';
    }
    hint.textContent = '';
    if (due) {
      const start = bar.querySelector('[data-action=review-start],[data-action=review-continue]');
      if (start) start.append(el('kbd','','↵'));
      // The shared shortcuts include review_home, but only native activation
      // of the continue button advances from the completion screen.
      if (state === 'review_done' && document.activeElement === document.body)
        start?.focus({preventScroll:true});
    }
  }

  function describe(hint, model) {
    const {state, data, familiarIndex, recall} = model;
    const title = document.getElementById('pv-title');
    title.title = title.textContent;
    const rail = document.getElementById('pv-rail');
    if (state.startsWith('review_')) {
      // The second "step" in the shared rail is a destination, not a link.
      const next = rail.querySelector('.pv-step + .pv-step');
      if (next) next.textContent = data.review_only ? '复习成绩单独记录' : '完成后回到本任务';
    }
    if (/^(result|review_gate|review_recall|read_only|locked_future|blocked|pending_write|ready_to_settle|.*failed)$/.test(state))
      rail.hidden = true;
    if (state.endsWith('question') || state.endsWith('correction')) {
      status('未提交');
      hint.textContent = $('.pv-options') ? '数字键或方向键选择，Enter 提交' : '返回学习桌不会提交本题';
    } else if (state.endsWith('feedback')) {
      status('✓ 已保存','saved');
      hint.textContent = '核对答案后，按 Enter 继续';
    } else if (state === 'familiarity') {
      const items = data.flow.familiarity || [];
      if (familiarIndex === items.length - 1) actionLabel('看过 · 进入练习');
      hint.textContent = '← 回看已浏览的词 · → 继续';
    } else if (state === 'pending_write') status('待核对','saving');
    else if (state === 'ready_to_settle') {
      status('待确认','saving');
      if (data.stage === 'review' && data.review?.items?.some(item => item.recall_cue && item.revealed_answer)) {
        actionLabel('进入回想');
        $('.pv-inter p').textContent = '先回想刚才点过“忘了”的词，再查看本批成绩。';
      }
    } else if (state === 'review_recall') {
      status('作答已保存','saved');
      if (recall.revealed) $('.pv-q > p').before(window.PracticeVocabularyDetails.el('div','pv-label','正确答案'));
    } else if (state === 'result' || state === 'review_done') status('✓ 已完成','saved');
    else if (state === 'read_only') status('只读');
    else if (state === 'locked_future') status('未开放');
    else if (state === 'blocked') status('无法进入','error');
    else if (state === 'save_failed') status(model.readFailed ? '读取失败' : '保存待确认','error');
    else if (state === 'settle_failed') status('结算待确认','error');
    if ($('.pv-inter')) summaryCard(hint, model);
    if (document.activeElement === document.body && ['result','review_done','read_only','blocked','locked_future'].includes(state))
      bar.querySelector('[data-action=back]')?.focus({preventScroll:true});
  }

  // A final correction can render a transient settlement before the next card.
  const pending = new WeakMap();
  const nextCards = new Set([
    'familiarity', 'question', 'review_question', 'review_recall', 'review_done',
    'retry_intro', 'group_done', 'result',
  ]);
  function cancel({stage}) {
    pending.delete(stage);
    stage?.querySelector('.dv-corrected')?.remove();
  }
  function decorate(stage, hint, model) {
    const {state, feedback, correctionError} = model;
    revision++;
    stage.scrollTop = 0;
    describe(hint, model);
    const queued = pending.get(stage);
    pending.delete(stage);
    if (queued === model) corrected({stage}, model);
    const word = $('.pv-headword,.pv-prompt-word');
    if (word?.textContent.length > 12) word.classList.add('dv-long');
    const card = $('.pv-q');
    if (!card) return;
    if ($('.pv-verdict')) {
      const top = $('.pv-fb-top'), answers = $('.pv-answers');
      if (top && answers && $('.pv-fb :is(.pv-example,.pv-note,.pv-collocations)')) {
        const comparison = document.createElement('div');
        comparison.className = 'dv-comparison';
        answers.before(comparison);
        comparison.append(top, answers);
      }
      if (feedback?.correction_required && !feedback.local_answer_differs) {
        hint.textContent = '对照两个答案，下一步订正';
        actionLabel('继续订正');
      }
      return;
    }
    const options = $('.pv-options'), answer = options || $('.pv-line');
    if (!answer) return;
    if (state.endsWith('correction')) {
      hint.textContent = options ? '重新选择后提交，首答成绩不变' : '输入正确答案后提交，首答成绩不变';
      if (correctionError) {
        const message = Array.from(card.querySelectorAll('.pv-status-message:not(:empty)')).at(-1);
        if (message) {
          message.classList.add('dv-again');
          message.setAttribute('role','status');
        }
      }
    }
    // Group only the prompt. Never move or replace the focused answer controls.
    const entry = document.createElement('div');
    entry.className = 'dv-entry';
    const kind = $('.pv-qkind');
    while (kind.nextElementSibling && kind.nextElementSibling !== answer)
      entry.append(kind.nextElementSibling);
    answer.before(entry);
    if (state.endsWith('question') && !model.audioUrl &&
        ['audio_to_en','audio_to_zh'].includes(window.PracticeVocabularyCore.mode(model.q))) {
      entry.prepend(window.PracticeVocabularyDetails.el('p','pv-status-message','未能取得音频，请返回学习桌后重新进入。'));
    }
    if ($('.ws-resume')) requestAnimationFrame(() => reveal(document.activeElement));
  }
  function corrected({stage}, model) {
    if (!stage || !document.body.hasAttribute('data-desktop-words')) return;
    const state = stage.dataset.studyState;
    if (state !== model.state) return;
    if (state === 'settling' || state === 'review_settling') {
      pending.set(stage, model);
      return;
    }
    if (!nextCards.has(state)) return;
    const notice = document.createElement('span');
    notice.className = 'dv-corrected';
    notice.setAttribute('role','status');
    stage.prepend(notice);
    notice.textContent = '订正成功，首答成绩不变';
  }
  // The page starts its first request synchronously before DOMContentLoaded.
  // The static header link works even if the enhancement itself is missing.
  document.addEventListener('DOMContentLoaded', () => {
    if (save.hasAttribute('data-tone') || !$('.pv-inter')) return;
    status('加载失败','error');
    stage.setAttribute('aria-busy','false');
    $('.pv-inter h2').textContent = '学习页面未能完整加载';
    $('.pv-inter p').textContent = '请返回学习桌重新进入。';
    document.getElementById('pv-help').hidden = true;
  }, {once:true});
  window.DesktopWordView = {decorate, corrected, cancel};
})();
