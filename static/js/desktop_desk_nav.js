// Local jumps keep the current filters, focus order and URL. No new page routes.
(() => {
  'use strict';
  const content = document.getElementById('content');
  // desk.js is the last deferred script. At DOMContentLoaded even a slow data request
  // has started, while a missing script can only be recovered with a new document.
  document.addEventListener('DOMContentLoaded', () => {
    if (content.hasAttribute('data-desk-started')) return;
    const title = document.querySelector('#desk h1');
    title.textContent = '学习桌';
    title.removeAttribute('title');
    document.getElementById('who').hidden = true;
    content.dispatchEvent(new Event('desk-unavailable'));
    content.innerHTML = '<p role="alert">学习桌未能完整加载，请检查网络后重新载入。</p>' +
      '<button type="button" class="sp-btn">重新载入学习桌</button>';
    content.setAttribute('aria-busy', 'false');
    const reload = content.querySelector('button');
    reload.addEventListener('click', () => location.reload());
    reload.focus();
  }, {once: true});
  for (const button of document.querySelectorAll('#rail .desk-jump')) {
    const target = () => document.getElementById(button.getAttribute('aria-controls'));
    content.addEventListener('desk-ready', () => { button.hidden = !target(); });
    content.addEventListener('desk-unavailable', () => { button.hidden = true; });
    button.addEventListener('click', () => {
      const section = target();
      if (!section) return;
      // Use the existing rail controller to release the overlay's focus trap.
      if (!document.getElementById('scrim').hidden) document.getElementById('railToggle').click();
      const heading = section.querySelector('h2');
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      section.scrollIntoView({block: 'start'});
    });
  }
})();
