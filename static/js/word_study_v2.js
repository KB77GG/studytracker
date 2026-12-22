// Optional view for the installed vocabulary desk. The original page owns every transition.
(() => {
  'use strict';
  const View = window.PracticeVocabularyView;
  if (!document.body.hasAttribute('data-word-study-v2') || !View) return;

  const captions = {
    group_done: '小组小结',
    retry_intro: '巩固练习',
    review_gate: '任务前复习',
    review_home: '独立复习',
    review_done: '复习小结',
    save_failed: '同步中断',
    settle_failed: '等待结算',
    read_only: '只读记录',
  };

  function label(text, name) {
    const span = document.createElement('span');
    span.className = name;
    span.textContent = text;
    return span;
  }

  function round({state, q, feedback}) {
    // After recovery the flow can already point at a different question.
    // Classify the displayed receipt by its own question and kind only.
    if (state.endsWith('correction') || (state.endsWith('feedback') && feedback?.correction_feedback))
      return '订正';
    if (!q) return '作答';
    if (q.retry || q.correction_phase === 'retry') return '再测';
    if (q.context_role === 'guide') return '引导';
    return state.startsWith('review_') ? '复习首答' : '首答';
  }

  function describeAnswer(stage, model) {
    const kind = round(model);
    const verdict = stage.querySelector('.pv-verdict');
    if (verdict) {
      verdict.append(label(kind === '引导' ? '引导 · 不计分' : kind, 'ws-round'));
      return kind === '订正' || kind === '再测' ? '首答成绩不变' : '核对后继续';
    }
    const row = stage.querySelector('.pv-qkind');
    if (kind !== '引导') row.prepend(label(kind, 'ws-round'));
    const input = stage.querySelector('#pv-answer');
    const options = stage.querySelector('.pv-options');
    if (input?.value || options?.querySelector('[aria-checked="true"]')) {
      row.append(label('已恢复草稿，请核对后提交', 'ws-resume'));
    }
    // The original keyboard handler deliberately uses focus({preventScroll:true}).
    // Reveal later selections and typing if a long prompt pushed them below the bar.
    options?.addEventListener('focusin', keepVisible);
    input?.addEventListener('input', keepVisible, {once:true});
    if (kind === '订正' || kind === '再测') return '不改变首答成绩';
    if (options) return '方向键选择，Enter 提交';
    return '作答后自动保存';
  }

  function keepVisible({target}) {
    const box = target.getBoundingClientRect();
    const bottom = document.getElementById('pv-bar').getBoundingClientRect().top;
    if (box.top < 5 || box.bottom > Math.min(window.innerHeight, bottom) - 5)
      target.scrollIntoView({block:'nearest'});
  }

  function describeProgress({state, data}) {
    const rail = document.getElementById('pv-rail');
    const current = rail.querySelector('.pv-step--current');
    if (!current) return;
    if (state.startsWith('review_')) {
      // A restored review receipt can contain only its session reference.
      const review = data.review || data.preflight || data.summary || {};
      if (state === 'review_home' || state === 'review_done' ||
          !(window.PracticeVocabularyCore.reviewCount(review) > 0)) {
        rail.hidden = true;
        return;
      }
      current.setAttribute('aria-current', 'step');
      return;
    }
    if (state === 'familiarity') current.querySelector('small')?.prepend('已浏览 ');
  }

  function decorate({stage, bar}, model) {
    const { state } = model;
    stage.dataset.studyState = state;
    describeProgress(model);
    const hint = bar.querySelector('.hint');
    if (/(question|correction|feedback)$/.test(state)) {
      hint.textContent = describeAnswer(stage, model);
    } else if (state === 'familiarity') {
      stage.querySelector('.pv-tag')?.prepend('当前 ');
    } else {
      const caption = captions[state];
      if (caption) stage.querySelector('.pv-inter')?.prepend(label(caption, 'ws-caption'));
      // The original generic autosave hint is misleading on summaries and failures.
      hint.textContent = '';
    }
    if (document.body.hasAttribute('data-desktop-words'))
      window.DesktopWordView?.decorate(stage, hint, model);
    const notice = stage.querySelector('.ws-resume') ||
      stage.querySelector('.pv-verdict, .pv-inter h2, .ws-round, .pv-eyebrow');
    document.getElementById('pv-announcement').textContent = notice?.textContent || '';
    if (window.scrollY && stage.getBoundingClientRect().top < 0 &&
        !document.activeElement?.closest('.pv-head, dialog')) {
      window.scrollTo(0, 0);
    }
  }

  // Install between render.js and page.js. Keep all original controls, focus and
  // live regions even if a future renderer omits an expected presentation hook.
  window.PracticeVocabularyView = class extends View {
    show(model) {
      super.show(model);
      try {
        decorate(this, model);
      } catch {
        delete this.stage.dataset.studyState;
      }
    }
  };
})();
