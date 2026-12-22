// Desktop-only copy and layout. No timers, writes or queue transitions.
(() => {
  'use strict';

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
    const queued = pending.get(stage);
    pending.delete(stage);
    if (queued === model) corrected({stage}, model);
    const card = stage.querySelector('.pv-q');
    if (!card) return;
    const options = card.querySelector('.pv-options');
    const verdict = card.querySelector('.pv-verdict');
    if (verdict) {
      const next = feedback?.correction_required === true && !feedback?.local_answer_differs;
      if (next) {
        hint.textContent = '对照两个答案，下一步订正';
        const action = document.querySelector('#pv-bar .pv-primary-label');
        if (action) action.textContent = '继续订正';
      } else if (feedback?.is_correct && !feedback?.correction_feedback && !feedback?.local_answer_differs) {
        hint.textContent = '核对答案后，按 Enter 继续';
      }
      return;
    }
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
    if (!options || !card.querySelector('.pv-prompt-word,.pv-correction-label')) return;
    // Group the prompt without moving or recreating the focused radios.
    const entry = document.createElement('div');
    entry.className = 'dv-entry';
    const kind = card.querySelector('.pv-qkind');
    while (kind.nextElementSibling && kind.nextElementSibling !== options)
      entry.append(kind.nextElementSibling);
    options.before(entry);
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
  window.DesktopWordView = {decorate, corrected, cancel};
})();
