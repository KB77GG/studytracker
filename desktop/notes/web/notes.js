(() => {
  'use strict';

  const el = id => document.getElementById(id);
  const visible = (id, show) => { el(id).hidden = !show; };

  // Confirm the authorized projection arrived together, including sentence
  // order and both languages' optional fields. Exclude mutable reader state.
  async function validate(book) {
    const {lang, passage, version, title, paragraphs, sentences, notesHash} = book;
    const sorted = (_, value) => value && typeof value === 'object' && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map(k => [k, value[k]])) : value;
    const input = JSON.stringify({lang, passage, version, title, paragraphs, sentences}, sorted);
    const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(input));
    const hash = Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2,'0')).join('');
    if (hash !== notesHash) throw new Error('Mixed reading data');
  }

  function availability(row, page, t) {
    const translation = !!row.translation;
    const structure = !!row.structure.length;
    const points = !!row.points.length;
    const expressions = !!row.expressions.length;
    const analysis = structure || points || expressions;
    visible('translate', translation);
    visible('translation', translation && page.translation);
    visible('explain', analysis);
    visible('detail', analysis && page.analysis);
    visible('partsTitle', structure);
    visible('structure', structure);
    visible('notesTitle', points);
    visible('points', points);
    visible('phraseTitle', expressions);
    visible('expression', expressions);
    const missing = [];
    if (!translation) missing.push(t('译文', 'Chinese translation'));
    if (!analysis) missing.push(t('解析', 'notes'));
    else {
      if (!structure) missing.push(t('结构', 'sentence structure'));
      if (!points) missing.push(t('难点讲解', 'English reading notes'));
    }
    el('missingNotes').textContent = missing.length
      ? t('本句暂无' + missing.join('和') + '。', 'No ' + missing.join(' or ') + ' for this sentence.') : '';
    visible('missingNotes', missing.length > 0);
  }

  function reset() {
    for (const word of document.querySelectorAll('.partFocus')) word.classList.remove('partFocus');
    el('structure')?.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed', 'false');
    el('partGuide')?.remove();
  }

  function showRange(pane, items, ceiling, floor) {
    if (!pane.clientHeight || !items.length) return;
    const first = items[0].getBoundingClientRect().top;
    const last = items.at(-1).getBoundingClientRect().bottom;
    if (first < ceiling || last > floor) {
      pane.scrollTop += first - ceiling - Math.max(0, (floor - ceiling - last + first) / 2);
    }
  }

  function range(part, t) {
    const first = part.start + 1;
    return first === part.end ? t('第 ' + first + ' 词', 'Word ' + first)
      : t('第 ', 'Words ') + first + '–' + part.end + t(' 词', '');
  }

  function drawParts(parts, t, node) {
    const structure = el('structure'), current = el('current'), study = el('study');
    el('partsTitle').append(node('small', t('点成分看原句', 'Select a part')));
    const lines = el('lines'), words = [...current.children];
    const original = [...lines.querySelectorAll('[aria-current=true] [data-token]')];
    const guide = node('nav'), previous = node('button','←'), next = node('button','→');
    const label = node('button');
    guide.id = 'partGuide';
    guide.setAttribute('aria-label', t('对照句子结构', 'Compare sentence parts'));
    previous.setAttribute('aria-label', t('上一个成分', 'Previous part'));
    next.setAttribute('aria-label', t('下一个成分', 'Next part'));
    label.id = 'partLabel';
    label.setAttribute('aria-live', 'polite');
    guide.append(previous, label, next);
    let selected = -1;
    const list = parts.map((part, index) => {
      const button = node('button');
      button.className = 'part';
      Object.assign(button.dataset, {role:part.role, start:part.start, end:part.end});
      button.setAttribute('aria-pressed', 'false');
      button.setAttribute('aria-controls', 'current');
      const phrase = node('b', part.text);
      phrase.lang = 'en';
      const role = node('span', part.label);
      button.append(role, node('small', range(part,t)), phrase);
      button.onclick = () => button.getAttribute('aria-pressed') === 'true' ? leave() : select(index);
      button.onkeydown = step;
      return button;
    });
    structure.replaceChildren(...list);

    function returnTo(button) {
      button.focus({preventScroll:true});
      showRange(study, [button], study.getBoundingClientRect().top + 8, bottom());
    }

    function bottom() {
      return study.querySelector('.controls').getBoundingClientRect().top - 8;
    }

    function leave() {
      const button = list[selected];
      selected = -1;
      reset();
      returnTo(button);
    }

    function select(index) {
      if (!list[index]) return;
      reset();
      selected = index;
      const part = parts[index];
      const focus = words.slice(part.start, part.end);
      const left = original.slice(part.start, part.end);
      for (const word of [...focus, ...left]) word.classList.add('partFocus');
      list[index].setAttribute('aria-pressed','true');
      previous.disabled = !index;
      next.disabled = index === list.length - 1;
      label.replaceChildren(node('strong', part.label), node('small', range(part,t)),
        node('span', t('回结构 ↓', 'Parts ↓')));
      current.before(guide);
      const bounds = lines.getBoundingClientRect();
      showRange(lines, left, bounds.top + 5, bounds.bottom - 5);
      const edge = study.getBoundingClientRect().top;
      const top = edge + guide.offsetHeight + 8;
      const visible = current.offsetHeight <= bottom() - top ? words : focus;
      showRange(study, visible, top, bottom());
      if (study.scrollTop > 0) {
        // Snap to a line boundary so neither a half button nor a strip of
        // cropped text appears at the top of the comparison on short panes.
        const start = words.find(word => word.getBoundingClientRect().bottom > top);
        const shift = start ? start.getBoundingClientRect().top - top : 0;
        const spare = bottom() - focus.at(-1).getBoundingClientRect().bottom;
        study.scrollTop += Math.max(-spare, shift);
      }
      // Keep keyboard focus with the comparison. The middle button
      // takes the reader straight back to the selected row.
      label.focus({preventScroll:true});
    }

    function step(event) {
      if (event.altKey || event.ctrlKey || event.shiftKey || event.metaKey) return;
      const index = guide.contains(event.target) ? selected : list.indexOf(event.currentTarget);
      const moves = {ArrowLeft:index-1, ArrowRight:index+1, Home:0, End:list.length-1};
      if (!Object.hasOwn(moves, event.key)) return;
      event.preventDefault();
      select(moves[event.key]);
    }
    previous.onclick = () => select(selected - 1);
    next.onclick = () => select(selected + 1);
    label.onclick = leave;
    guide.onkeydown = step;
    // A keyboard route past the 45 independent mark controls on the long line.
    const jump = node('button', t('对照结构 ↓', 'See parts ↓'));
    jump.id = 'jumpParts';
    jump.onclick = () => {
      selected = -1;
      reset();
      returnTo(list[0]);
    };
    el('num').after(jump);
  }

  function draw(row, page, t, node) {
    reset();
    el('jumpParts')?.remove();
    availability(row, page, t);
    el('structure').replaceChildren();
    if (page.analysis && row.structure.length) drawParts(row.structure, t, node);
    el('points').replaceChildren(...row.points.map(point => node('li', point)));
    el('expression').replaceChildren(...row.expressions.map(item => {
      const pair = node('span');
      const phrase = node('b', item.text);
      phrase.lang = 'en';
      pair.append(phrase);
      if (item.meaning) pair.append(node('span', item.meaning));
      return pair;
    }));
  }

  matchMedia('(max-width:800px)').addEventListener('change', ({matches}) => {
    // When the right pane disappears the browser may already have blurred
    // its active control. Keep keyboard users at the line they were comparing.
    const active = document.activeElement;
    if (matches && el('partGuide') && (active === document.body || el('study').contains(active))) {
      el('lines').querySelector('.line[aria-current=true]')?.focus({preventScroll:true});
    }
    reset();
  });
  window.SageNotes = {validate, draw, reset};
})();
