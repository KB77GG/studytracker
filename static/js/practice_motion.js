// Presentational only. No animation participates in navigation, grading or saves.
(function () {
  'use strict';
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  const shown = new Set();

  function enter(node) {
    if (!node || reduced.matches || !window.MotionMini || !node.animate) return;
    try {
      window.MotionMini.animate(node, {
        opacity: [0.72, 1],
        transform: ['translateY(4px)', 'none'],
      }, { duration: 0.18, ease: 'easeOut' });
    } catch (_) { /* Keep the final, interactive DOM even without WAAPI. */ }
  }

  // Only remember the last opened task, never names, answers or access URLs.
  // This also covers a return to a newly loaded /practice instead of BFCache.
  const lastTask = 'practice:last-opened-status';
  function bindTasks(section) {
    section.addEventListener('click', (event) => {
      const card = event.target.closest('.practice-task[data-task-id]:not([aria-disabled])');
      if (!card || !card.dataset.taskId) return;
      try {
        sessionStorage.setItem(lastTask, JSON.stringify([card.dataset.taskId, card.dataset.status]));
      } catch (_) { /* Storage may be disabled. */ }
    });
    section.querySelectorAll('details').forEach((archive) => {
      archive.addEventListener('toggle', () => {
        if (archive.open) {
          archive.querySelector('summary').classList.remove('practice-updated');
          enter(archive.querySelector('.practice-task-list'));
        }
      });
    });
  }

  function tasksLoaded(section) {
    try {
      const previous = sessionStorage.getItem(lastTask);
      if (!previous) return;
      sessionStorage.removeItem(lastTask);
      const [id, status] = JSON.parse(previous);
      const card = Array.from(section.querySelectorAll('[data-task-id]'))
        .find((item) => item.dataset.taskId === id);
      if (!card || status === card.dataset.status) return;
      const summary = card.closest('details')?.querySelector('summary');
      const target = summary || card.querySelector('.practice-task__status');
      target.classList.add('practice-updated');
      enter(target);
    } catch (_) { /* An unavailable or malformed hint never affects the list. */ }
  }

  // The completion mark is inline SVG animated by practice_motion.css: no
  // player or network request, so it is complete even offline. Its resting
  // state is the finished check, which is all that reduced motion shows.
  const sparks = [0, 45, 90, 135, 180, 225, 270, 315]
    .map((angle) => `<g transform="rotate(${angle} 24 24)"><line x1="24" y1="7" x2="24" y2="4"/></g>`)
    .join('');
  const awardIcon = '<svg class="practice-award__icon" viewBox="0 0 48 48" aria-hidden="true" focusable="false">'
    + `<g class="practice-award__sparks">${sparks}</g>`
    + '<circle class="practice-award__ring" cx="24" cy="24" r="13"/>'
    + '<circle class="practice-award__disc" cx="24" cy="24" r="13"/>'
    + '<path class="practice-award__check" pathLength="1" d="M18.5 24.5l4 4 7.5-8"/></svg>';

  function complete(key, label) {
    if (!key || shown.has(key)) return;
    // Anchor each receipt to a status row, never over an answer or a control.
    const title = document.querySelector('.pv-score .pv-eyebrow, .pv-review-summary h2');
    const row = title || document.querySelector('.practice-reading-page.result-mode .crumb, .app .sidebar-header');
    if (!row) return;
    shown.add(key);
    const toast = document.createElement('span');
    toast.className = 'practice-award';
    toast.setAttribute('role', 'status');
    toast.innerHTML = awardIcon;
    const text = document.createElement('span');
    text.className = 'practice-award__label';
    text.textContent = label;
    toast.append(text);
    // Vocabulary already has a completion caption. Restore it on dismissal.
    const caption = title?.textContent;
    if (title) title.replaceChildren(toast);
    else row.append(toast);
    enter(toast);

    function close() {
      clearTimeout(timer);
      window.removeEventListener('pagehide', close);
      document.removeEventListener('pointerdown', close, true);
      document.removeEventListener('keydown', close, true);
      if (title && toast.parentNode === title) title.textContent = caption;
      else toast.remove();
    }
    const timer = setTimeout(close, 2300);
    window.addEventListener('pagehide', close);
    document.addEventListener('pointerdown', close, true);
    document.addEventListener('keydown', close, true);
  }

  function locate(id) {
    const panel = document.getElementById('questionPanel');
    const q = CSS.escape(String(id));
    const target = panel?.querySelector(`[data-question-id="${q}"], [data-row-qid="${q}"], [data-inline-qid="${q}"]`);
    if (!target) return false;
    // Wait for the previous explanation to close and this one to expand.
    requestAnimationFrame(() => {
      if (!target.isConnected || !document.querySelector(`.q-chip.is-current[data-question-nav="${q}"]`)) return;
      const row = target.getBoundingClientRect();
      const bounds = panel.getBoundingClientRect();
      const offset = Math.max(16, (panel.clientHeight - row.height) / 2);
      const behavior = reduced.matches ? 'instant' : 'smooth';
      panel.scrollBy({ top: row.top - bounds.top - offset, behavior });
      const footer = document.querySelector('.bottom-bar').getBoundingClientRect();
      if (bounds.top > footer.top - 120) panel.scrollIntoView({ block: 'center', behavior });
    });
    return true;
  }

  function followQuestion(nav) {
    let previous;
    function sync() {
      const current = nav.querySelector('.q-chip.is-current');
      if (!current || current === previous) return;
      previous?.removeAttribute('aria-current');
      current.setAttribute('aria-current', 'step');
      previous = current;
      // Scroll only the number strip, preserving the reader's place in the passage.
      const bounds = nav.getBoundingClientRect();
      const chip = current.getBoundingClientRect();
      if (chip.left < bounds.left + 4 || chip.right > bounds.right - 4) {
        nav.scrollBy({ left: chip.left - bounds.left - (bounds.width - chip.width) / 2,
          behavior: reduced.matches ? 'instant' : 'smooth' });
      }
    }
    sync();
    new MutationObserver(sync).observe(nav, { subtree: true, childList: true, attributeFilter: ['class'] });
  }

  const nav = document.querySelector('.practice-reading-page #questionNav');
  if (nav) followQuestion(nav);
  const tasks = document.getElementById('practiceAssignedTasks');
  if (tasks) bindTasks(tasks);
  window.PracticeMotion = {
    enter, tasksLoaded, complete, locate,
    scrollBehavior: () => reduced.matches ? 'instant' : 'smooth',
  };
})();
