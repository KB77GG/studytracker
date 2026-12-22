// Jijing keeps full-track playback. Only a server-verified personal receipt may
// supply questions, answers and transcript lines for a comparison.
(() => {
  'use strict';

  const root = document.getElementById('analysisRoot');
  const tab = document.querySelector('.tab[data-tab="analysis"]');
  if (!root || !tab || !document.body.hasAttribute('data-jijing-pairs')) return;

  const dispose = [];
  function clear(showTab) {
    for (const remove of dispose.splice(0)) {
      try { remove(); } catch (_) { /* A broken panel must not interrupt a submission. */ }
    }
    if (tab.classList.contains('active')) showTab('practice');
    tab.hidden = true;
    root.replaceChildren();
  }

  function setCurrent(current) {
    tab.hidden = !current || !root.childElementCount;
  }

  function open(showTab) {
    if (tab.hidden) return false;
    showTab('analysis');
    window.scrollTo({top: 0}); // The full-track player stays pinned above the tabs.
    return true;
  }

  function append(parent, tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text != null) element.textContent = text;
    parent.append(element);
    return element;
  }

  function show(data, material, historyId, showTab) {
    clear(showTab);
    const review = data?.review;
    // practice_feedback.receipt releases review only after checking the stored
    // material version. A legacy summary has neither a version nor raw evidence.
    if (window.PracticeAccount?.stale || !data?.ok || !review || data.review_unavailable ||
        data.synced === false || typeof data.material_version !== 'string' ||
        !Number.isSafeInteger(data.attempt_id) || data.attempt_id < 1 ||
        (historyId != null && historyId !== data.attempt_id) ||
        !/^[0-9a-f]{16}$/.test(data.material_version) ||
        data.submission?.test_id !== material || review.id !== material ||
        !Array.isArray(review.groups)) return;

    const lines = Array.isArray(review.content)
      ? review.content.map(row => row?.en_text).filter(line => typeof line === 'string' && line.trim())
      : [];
    for (const group of review.groups) {
      if (!Array.isArray(group?.items)) continue;
      for (const q of group.items) {
        if (!q?.number) continue;
        const item = append(root, 'div', 'analysis-item');
        append(item, 'h3', '', 'Q' + q.number + ' ' + (q.title || ''));
        append(item, 'div', 'analysis-answer', '答案：' + (q.answer || ''));
        if (lines.length && window.SageListeningPairs?.mount) {
          const box = append(item, 'div');
          try {
            const remove = window.SageListeningPairs.mount({
              box, q, group, lines, material,
              onOpen: () => document.getElementById('audio')?.pause()
            });
            if (typeof remove === 'function') dispose.push(remove);
          } catch (_) {
            box.remove(); // Optional practice must never turn a recorded submission into a retry.
          }
        }
        if (q.analysis) append(item, 'div', 'analysis-text', q.analysis);
      }
    }
    tab.textContent = dispose.length ? '解析与同义替换' : '解析';
    setCurrent(true);
    if (historyId) open(showTab);
  }

  window.SageJijingReview = {clear, setCurrent, open, show};
})();
