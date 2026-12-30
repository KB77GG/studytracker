(() => {
  'use strict';

  const el = id => document.getElementById(id);
  const create = (tag, id, text = '') => {
    const element = document.createElement(tag);
    if (id) element.id = id;
    element.textContent = text;
    return element;
  };

  function attach(t, enter) {
    const button = create('button', 'openMarks', t('标过的词', 'Marked words'));
    button.onclick = () => enter(button);
    el('openSaved').after(button);
  }

  function back() {
    const close = el('closeMarks');
    if (!close) return false;
    const clear = el('clearMark');
    (clear.hidden ? close : clear).click();
    return true;
  }

  function load(request, key, choice) {
    const {route, page, term, passage, id, word, version, revision} = choice;
    if (route === 'marks') {
      const options = window.SageContexts ? {exact:!!choice.whole} : {};
      return request('/marks', {...key, page, query:term, ...options});
    }
    return request('/locate', {...key, passage, id, word, version, revision});
  }

  function returning({term, page, place, query, markPlace, whole}, ticket) {
    return {route:'marks', ticket, term, page, place, query, markPlace, whole};
  }

  function validate(data, choice) {
    const {position, id, word, version, revision, sentence, title} = choice;
    const row = data.sentences[position - 1];
    if (data.word !== word || data.version !== version || data.revision !== revision ||
        data.state.current !== id || row?.id !== id || row.sentence !== sentence ||
        data.title !== title || !data.state.pages[id]?.marks.includes(word) ||
        (data.sentences.length > 4 && !data.paragraphs)) throw new Error('Wrong word');
  }

  function hit(item, t, source, english, arrow) {
    const {passage, id, word, position, version, revision, sentence} = item;
    const words = sentence.trim().split(/\s+/u);
    if (!passage || !id || !version || !Number.isSafeInteger(word) || !words[word] ||
        !Number.isSafeInteger(position) || position < 1 || !Number.isSafeInteger(revision) ||
        revision < 1) throw new Error('Invalid occurrence');
    const button = create('button');
    Object.assign(button.dataset, {passage, id, word});
    const copy = create('span');
    const ref = source(item, t, true);
    const title = english(item.title);
    title.title = item.title;
    const ordinal = t('第 ' + (word+1) + ' 词', 'Word ' + (word+1));
    const key = value => value.toLowerCase().replace(/^\p{P}+|\p{P}+$/gu, '');
    if (words.filter(token => key(token) === key(words[word])).length > 1) {
      const number = create('span', null, ordinal);
      number.className = 'wordNo';
      ref.append(' · ', number);
    }
    const quote = create('span');
    quote.className = 'quote';
    quote.lang = 'en';
    const start = words.length <= 16 ? 0 : Math.max(0, word-5);
    const end = words.length <= 16 ? words.length : Math.min(words.length, word+6);
    if (start) quote.append('… ');
    for (let i = start; i < end; i++) {
      if (i > start) quote.append(' ');
      quote.append(i === word ? create('mark', null, words[i]) : words[i]);
    }
    if (end < words.length) quote.append(' …');
    copy.append(ref, title, quote);
    button.setAttribute('aria-label', [words[word], ordinal, item.title, ref.textContent, quote.textContent].join(' · '));
    button.append(copy, arrow());
    return button;
  }

  function show({lang, scope, items, page, pages, ticket}, choice, open, ui) {
    const {heading, source, english, arrow, locationOf, viewport, restore} = ui;
    const {term, query, place, markPlace, whole = false} = choice;
    const {t, label} = heading(lang, scope);
    const shelf = el('shelf');
    shelf.classList.add('numbered');
    el('stacks').hidden = shelf.querySelector('.findbar').hidden = true;
    label('roomTitle', '标过的词', 'Marked words');
    label('guidance', '点一句回原文。只回看会保留续读位置。', 'Open a word in context without losing your reading place.');
    const tools = create('div', 'markTools');
    const close = create('button', 'closeMarks', query ? t('← 回结果','← Results') : t('← 回书架','← Library'));
    close.onclick = () => open({route:'return', ticket, place, query});
    const lookup = create('div');
    lookup.className = 'lookup';
    lookup.setAttribute('role', 'search');
    const input = create('input', 'markSearch');
    input.setAttribute('aria-label', t('按完整单词查找', 'Find a whole word'));
    input.setAttribute('aria-controls','markList');
    input.setAttribute('autocorrect','off');
    Object.assign(input, {value:term, placeholder:t('输入完整单词', 'Whole word'), autocomplete:'off',
      autocapitalize:'off', maxLength:120, enterKeyHint:'search', spellcheck:false});
    const clear = create('button', 'clearMark', t('清空','Clear'));
    const find = create('button', 'findMark', t('查找','Find'));
    lookup.append(input, clear);
    tools.append(close, lookup, find);
    const paper = create('div');
    paper.className = 'paper';
    const list = create('div', 'markList');
    const empty = create('p', 'markEmpty');
    empty.setAttribute('role', 'status');
    paper.append(list, empty);
    const controls = create('div');
    controls.className = 'paging';
    const prev = create('button', 'markPrev', t('← 上一页', '← Previous'));
    const counter = create('span', 'markPage', t('第 ' + page + ' / ' + pages + ' 页', 'Page ' + page + ' of ' + pages));
    counter.setAttribute('role', 'status');
    const next = create('button', 'markNext', t('下一页 →', 'Next →'));
    controls.append(prev, counter, next);
    shelf.append(tools, paper, controls);

    const go = (page, term, focusSearch = false, exact = whole) =>
      open({route:'marks', place, query, page, ticket, term, focusSearch, whole:exact});
    window.SageContexts?.lookup({tools, input, whole, go, t, label});
    const align = () => {
      // An edited input is a draft. Never offer the previous hits under it.
      const dirty = input.value !== term;
      clear.hidden = !input.value && !term && !whole;
      list.hidden = dirty;
      controls.hidden = dirty || pages <= 1;
      empty.hidden = !dirty && !!items.length;
      empty.textContent = dirty ? t('按回车或点「查找」更新结果。', 'Press Enter or Find to update the results.') :
        term ? t('没有匹配的标词。试试其他单词，或清空查看全部。', 'No matches. Try another word or clear your search.') :
        t('还没有标词。阅读时点开一句，在解析里点单词即可标注。', 'No marked words yet. Open a sentence and tap a word in the notes to mark it.');
    };
    input.oninput = align;
    input.onkeydown = event => {
      if (event.isComposing) return;
      if (event.key === 'Enter') find.click();
      if (event.key === 'ArrowDown' && !list.hidden && list.firstChild) {
        event.preventDefault();
        list.firstChild.focus();
      }
    };
    find.onclick = () => go(1, input.value.trim());
    clear.onclick = () => {
      if (term || whole) return go(1, '', true, false);
      input.value = '';
      align();
      input.focus();
    };
    prev.disabled = page === 1;
    next.disabled = page === pages;
    prev.onclick = () => go(page-1, term);
    next.onclick = () => go(page+1, term);

    items.forEach((item, index) => {
      const button = hit(item, t, source, english, arrow);
      window.SageContexts?.identify(button, item, term, whole, t);
      button.onclick = () => {
        if (input.value !== term) return;
        const {passage, id, word} = item;
        open({...item, route:'locate', ticket, page, term, whole, query, place, location:locationOf(item),
          markPlace:{passage, id, word, page, index, view:viewport(button)}});
      };
      list.append(button);
    });
    align();
    if (markPlace && items.length) {
      const same = items.findIndex(item => item.passage === markPlace.passage &&
        item.id === markPlace.id && item.word === markPlace.word);
      const fallback = page === markPlace.page ? Math.min(items.length-1, markPlace.index) : items.length-1;
      const button = list.children[same < 0 ? fallback : same];
      restore(button, markPlace.view);
      const rect = button.getBoundingClientRect();
      if (rect.bottom <= tools.getBoundingClientRect().bottom) button.scrollIntoView({block:'center'});
    } else if (choice.focusSearch || !items.length || choice.start) {
      input.focus({preventScroll:true});
    } else {
      const first = list.firstChild;
      first.focus({preventScroll:true});
      // A short landscape window can focus a result below the fold. Keep
      // the original list-return anchor above intact and reveal the hit.
      const hit = first.querySelector('mark');
      if (hit.getBoundingClientRect().bottom > innerHeight) {
        first.scrollIntoView({block:'nearest'});
        const box = hit.getBoundingClientRect();
        const top = tools.getBoundingClientRect().bottom;
        if (box.bottom > innerHeight || box.top < top) {
          window.scrollBy(0, (box.top + box.bottom - top - innerHeight) / 2);
        }
      }
    }
  }

  window.SageMarks = {attach, show, load, back, returning, validate};
})();
