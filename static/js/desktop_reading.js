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

  // On a narrow pane, repeat the column names beside their values. Keep merged
  // cells in the original scrollable grid rather than guessing their headers.
  const questions = $('#questionPanel');
  function labelTables() {
    for (const table of questions.querySelectorAll('.practice-table')) {
      const [head, ...rows] = table.rows;
      if (!head || !rows.length || head.cells.length < 3 || head.cells[0].textContent.trim() ||
          head.querySelector('.inline-answer') || table.querySelector('table,[rowspan],[colspan]')) continue;
      const columns = [...head.cells].slice(1);
      if (!columns.every(cell => cell.scope === 'col') ||
          !rows.every(row => row.cells.length === head.cells.length && row.cells[0].scope === 'row')) continue;
      for (const row of rows) columns.forEach((column, i) => {
        row.cells[i + 1].dataset.column = column.textContent.trim();
      });
      head.classList.add('dr-columns');
      table.classList.add('dr-labelled');
    }
  }
  new MutationObserver(labelTables).observe(questions, {childList:true});
  labelTables();

  // Completion items often have no title. Use the same question ID and the
  // same normalized cell coordinates as the paper, never a displayed number.
  function completionPrompt(prompt) {
    const q = questionById(currentQuestionId);
    if (!q || String(q.title || '').trim()) return;
    const group = groupForQuestion(q);
    const blank = '$' + q.id + '$';
    const plain = PracticeRenderers.plainText;
    const cells = PracticeTable.layout(group.table).rows.flat();
    const target = cells.find(cell => cell.text.includes(blank));
    const context = [plain(group.table?.title || group.title || group.question_title)];
    let stem;
    if (target) {
      for (const cell of cells) {
        const row = cell.scope === 'row' && cell.column_index < target.column_index &&
          cell.row_index <= target.row_index && cell.row_index + cell.rowspan > target.row_index;
        const column = ['col','colgroup'].includes(cell.scope) && cell.row_index < target.row_index &&
          cell.column_index <= target.column_index && cell.column_index + cell.colspan > target.column_index;
        if (row || column) context.push(plain(cell.text));
      }
      stem = plain(target.text);
    } else {
      stem = plain(group.collect).split('\n').find(line => line.includes(blank));
    }
    if (!stem?.includes(blank)) return;
    const label = document.createElement('span');
    label.className = 'dr-context';
    label.textContent = [...new Set(context.filter(Boolean))].join(' · ').replace(/\$[^$\s]+\$/g, '____');
    prompt.replaceChildren(label);
    prompt.lang = 'en';
    for (const part of stem.split(/(\$[^$\s]+\$)/g)) {
      if (part !== blank) {
        prompt.append(/^\$[^$\s]+\$$/.test(part) ? ' ____ ' : part);
        continue;
      }
      const mark = document.createElement('mark');
      mark.className = 'dr-blank';
      mark.textContent = q.number + ' ____';
      prompt.append(mark);
    }
  }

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
    completionPrompt($('.sp-card .sp-prompt'));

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

  // Keep the submitted value separate from the learner's temporary translation.
  // Reveal the key only when the existing study dialog opens its reference.
  function study(dialog) {
    const prompt = dialog.querySelector('#spReadPrompt');
    const stem = $('.sp-card .sp-prompt:has(.dr-blank)');
    if (stem) {
      prompt.replaceChildren(...stem.cloneNode(true).childNodes);
      prompt.hidden = false;
      prompt.lang = 'en';
    }
    const [mine, key] = [...review.querySelectorAll('.sp-answers > div > strong')].map(el => el.textContent);
    if (!mine || !key) return;
    const original = document.createElement('div');
    original.className = 'dr-original';
    original.textContent = '我的答案　' + mine;
    prompt.after(original);
    const reference = dialog.querySelector('#spReadReference');
    new MutationObserver(() => {
      if (reference.hidden) return;
      const heading = [...reference.querySelectorAll('h4')].find(el => el.textContent === '本题答案');
      const value = heading?.nextElementSibling;
      if (!value?.matches('p')) return;
      const pair = document.createElement('div');
      pair.className = 'dr-comparison';
      for (const [name, answer] of [['我的答案', mine], ['正确答案', key]]) {
        const label = document.createElement('div');
        label.textContent = name;
        const text = document.createElement('strong');
        text.textContent = answer;
        label.append(text);
        pair.append(label);
      }
      heading.replaceWith(pair);
      value.remove();
    }).observe(reference, {attributes:true, attributeFilter:['hidden']});
  }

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
      for (const node of change.addedNodes) {
        if (node.id === 'paperDelivery') delivery();
        if (node.id === 'spReadDialog') study(node);
      }
      for (const node of change.removedNodes) {
        if (node.id === 'paperDelivery' && !root.classList.contains('result-mode') &&
            document.activeElement === root && !$('dialog[open]')) $('#submitBtn').focus();
      }
    }
  }).observe(root, {childList:true});
  delivery();
})();
