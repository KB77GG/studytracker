(() => {
  'use strict';

  const el = id => document.getElementById(id);
  const make = (tag, id, text) => {
    const node = document.createElement(tag);
    node.id = id;
    if (text) node.textContent = text;
    return node;
  };

  function lookup({tools, input, whole, go, t, label}) {
    label('guidance', '记得几个字母就能查。点一句回原文，保留续读位置。',
      'Find a word by any part of its spelling. Open the sentence without losing your place.');
    input.placeholder = t('输入部分或完整拼写', 'Part or all of a word');
    input.setAttribute('aria-label', input.placeholder);
    const option = make('label', 'wholeOption');
    const check = make('input', 'markExact');
    check.type = 'checkbox';
    check.checked = whole;
    check.setAttribute('aria-controls', 'markList');
    check.onchange = () => go(1, input.value.trim(), false, check.checked);
    option.append(check, t('仅整词', 'Whole word'));
    tools.append(option);
  }

  // Matching and ranking belong to the host. This mirrors English punctuation
  // only to check display consistency, never to choose a destination.
  function spelling(token) {
    const normalized = token.normalize('NFKC').toLowerCase().replaceAll('’', "'");
    return normalized.replace(/^\p{P}+|\p{P}+$/gu, '') || normalized;
  }
  const token = item => item.sentence.trim().split(/\s+/u)[item.word];

  function identify(button, item, term, whole, t) {
    if (!term) return;
    const word = spelling(token(item));
    const key = spelling(term);
    if (!word.includes(key) || item.exact !== (key === word) || (whole && !item.exact)) {
      throw new Error('Mismatched result');
    }
    button.dataset.exact = item.exact;
    const name = document.createElement('strong');
    name.lang = 'en';
    name.textContent = word;
    button.querySelector('.source').prepend(name, ' · ');
    if (item.exact && !whole) name.title = t('完整匹配', 'Whole word');
  }

  const valid = n => Number.isSafeInteger(n) && n > 0;
  const fields = ['passage', 'id', 'position', 'word', 'version', 'revision'];
  const same = (a,b) => fields.every(k => a[k] === b[k]);

  function validate(book, item) {
    const {index, total, previous, next} = book.context;
    if (!valid(index) || !valid(total) || index > total ||
        ['book','bookTitle','number','test','part','position'].some(k => book.source[k] !== item[k])) {
      throw new Error('Invalid context');
    }
    for (const [ref,edge] of [[previous,index===1],[next,index===total]]) {
      if (edge && ref === null) continue;
      if (edge || !ref || !valid(ref.position) || !valid(ref.word + 1) || !valid(ref.revision) ||
          ![ref.passage,ref.id,ref.version].every(v => typeof v === 'string' && v) || same(ref,item)) {
        throw new Error('Invalid neighbor');
      }
    }
  }

  function destination(data, before, origin, step) {
    const {index,total,previous,next} = before.context;
    const expected = step === 1 ? next : previous;
    const back = step === 1 ? data.context.previous : data.context.next;
    if (data.lang !== before.lang || data.scope !== before.scope || data.ticket === before.ticket ||
        data.passage !== expected.passage || data.source.position !== expected.position ||
        data.context.index !== index + step || data.context.total !== total ||
        !same(back, {...origin, revision:before.revision})) throw new Error('Stale context');
    const choice = {...origin, ...data.source, ...expected, title:data.title,
      sentence:data.sentences[expected.position-1].sentence, location:window.SageShelf.locationOf(data.source)};
    window.SageMarks.validate(data, choice);
    validate(data, choice);
    if (spelling(token(choice)) !== spelling(token(origin))) throw new Error('Wrong spelling');
    return choice;
  }

  function draw(main, book, origin, move, t) {
    let nav = el('contextNav');
    if (!book.context || book.context.total === 1) {
      nav?.remove();
      return;
    }
    if (!nav) {
      nav = make('nav', 'contextNav');
      nav.setAttribute('aria-label', t('这个词的其他标注', 'Other marks of this word'));
      const previous = make('button', 'contextPrev', t('← 上一处', '← Previous use'));
      const next = make('button', 'contextNext', t('下一处 →', 'Next use →'));
      previous.onclick = () => move(-1);
      next.onclick = () => move(1);
      const word = make('strong', 'contextWord');
      word.lang = 'en';
      const info = make('span', 'contextInfo');
      info.setAttribute('role', 'status');
      info.append(word, make('span', 'contextCount'));
      nav.append(previous, info, next);
      main.prepend(nav);
    }
    const {index,total} = book.context;
    el('contextPrev').disabled = index === 1;
    el('contextNext').disabled = index === total;
    const word = spelling(token(origin));
    el('contextWord').textContent = word;
    el('contextWord').title = word;
    el('contextCount').textContent = index + ' / ' + total;
  }

  window.SageContexts = {lookup, identify, validate, destination, draw};
})();
