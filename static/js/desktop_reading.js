// The paper still owns answers, receipts, filters, evidence matching and the dialog.
(() => {
  'use strict';
  const root = document.querySelector('body[data-desktop-reading].sp-focus');
  const $ = selector => root?.querySelector(selector);
  const top = $('#spTop');
  const bar = $('#spReadingBar');
  const review = $('#spReview');
  if (!top || !bar || !review || !$('#submitBtn')?.dataset.readingReady) return;

  // Keep tab order aligned with the visible controls. Never recreate a bound button.
  $('.page').before(top);
  $('#spBrand img').outerHTML = '<span class="gallery-name" lang="en">Sage <i>Path</i></span>';
  $('#spTools').append($('#spHint'));
  top.setAttribute('role', 'banner');
  review.setAttribute('role', 'region');
  review.setAttribute('aria-label', '阅读复盘');
  $('#spBottom').setAttribute('role', 'navigation');
  $('#spBottom').setAttribute('aria-label', '题目导航');
  const narrow = matchMedia('(max-width:900px)');
  function toolbar() {
    if (narrow.matches) $('.page').prepend(bar);
    else $('#spTop h1').after(bar);
  }
  toolbar();
  narrow.addEventListener('change', toolbar);

  // paper.js replaces this panel on a filter change or question jump. Only quote
  // the exact mark(s) it located in the released text, including split highlights.
  function presentReview() {
    const box = $('#spEvidence');
    const answer = $('.sp-answers > div');
    if (!box || !answer || box.querySelector('h3')) return;
    const state = document.createElement('span');
    state.className = 'dr-verdict';
    state.textContent = {right:'答对', wrong:'答错', blank:'未作答', partial:'部分正确'}[answer.className] || '';
    $('.sp-card h2').append(state);

    const heading = document.createElement('h3');
    heading.textContent = '原文证据';
    box.prepend(heading);
    const proof = $('#passagePanel .sp-match');
    const quote = Array.from(proof?.querySelectorAll('mark.sp-proof') || [], mark => mark.textContent).join('');
    const excerpt = document.createElement(quote ? 'blockquote' : 'p');
    if (quote) excerpt.lang = 'en';
    excerpt.textContent = quote || '暂无可靠定位，可在原文中自行核对。';
    box.append(excerpt);
    if (quote) box.querySelector('button:not(#spReadDeep)')?.addEventListener('click', () => {
      if (narrow.matches) $('#passagePanel').focus({preventScroll:true});
    });
    if (document.activeElement === root && review.getClientRects().length)
      review.querySelector('nav [aria-pressed=true]')?.focus({preventScroll:true});
  }
  new MutationObserver(presentReview).observe(review, {childList:true});
  presentReview();

  // Delivery reuses an open dialog while checking a receipt. Replacing the
  // contents can leave focus on the document after a failed network request.
  function delivery() {
    const dialog = $('#paperDelivery');
    if (!dialog) return;
    const update = () => {
      const title = dialog.querySelector('strong');
      if (!title || !dialog.open) return;
      title.id = 'drDeliveryTitle';
      title.tabIndex = -1;
      dialog.setAttribute('aria-labelledby', title.id);
      if (!dialog.contains(document.activeElement) || document.activeElement === dialog)
        (dialog.querySelector('button') || title).focus();
    };
    new MutationObserver(update).observe(dialog, {childList:true});
    update();
  }
  new MutationObserver(changes => {
    for (const change of changes) {
      for (const node of change.addedNodes) if (node.id === 'paperDelivery') delivery();
      for (const node of change.removedNodes) {
        if (node.id === 'paperDelivery' && !root.classList.contains('result-mode') &&
            document.activeElement === root && !$('dialog[open]')) $('#submitBtn').focus();
      }
    }
  }).observe(root, {childList:true});
  delivery();
})();
