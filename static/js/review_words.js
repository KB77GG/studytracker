// A receipt can suggest spelling, never guess a student's vocabulary.
(() => {
  'use strict';
  function words(sentence) {
    const found = String(sentence || '').replace(/[‘’]/g, "'").match(/[A-Za-z]+(?:[-'][A-Za-z]+)*/g) || [];
    return [...new Set(found.filter(w => w.length > 1 && w.length <= 40).map(w => w.toLowerCase()))];
  }

  function mount(container, sentence, kind, material) {
    const choices = words(sentence);
    if (!choices.length || !material || !['reading', 'listening'].includes(kind)) return;
    const row = document.createElement('div');
    row.className = 'sp-review-words';
    const select = document.createElement('select');
    select.setAttribute('aria-label', '选择本句生词');
    select.add(new Option('选择本句生词', ''));
    for (const value of choices) select.add(new Option(value, value));
    const button = document.createElement('button');
    button.type = 'button';
    button.disabled = true;
    button.textContent = '加入生词';
    button.setAttribute('aria-live', 'polite');
    select.onchange = () => {
      button.disabled = !select.value;
      button.textContent = '加入生词';
    };
    button.onclick = async () => {
      const word = select.value;
      if (!word || !row.isConnected || window.PracticeAccount?.stale || button.disabled) return;
      button.disabled = select.disabled = true;
      try {
        const response = await fetch('/api/practice/save-word', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({word, source_kind: kind + '_test', source_ref: material})
        });
        if (!response.ok || !(await response.json()).ok) throw Error();
        button.textContent = '已加入生词';
      } catch {
        button.textContent = '重试加入';
        button.disabled = false;
      } finally { select.disabled = false; }
    };
    row.append(select, button);
    container.append(row);
  }
  if (typeof module === 'object' && module.exports) module.exports = {words};
  else window.SageReviewWords = {mount};
})();

