(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const main = document.querySelector('main'), panel = el('taskReview');
  const blank = panel.cloneNode(true);
  const node = (tag, text = '', name = '') => {
    const item = document.createElement(tag);
    item.className = name;
    item.textContent = text;
    return item;
  };
  const focus = button => button.focus({preventScroll:true});
  const fold = word => word.toLowerCase().replace(/^\p{P}+|\p{P}+$/gu, '');
  let active, pending, armed = false, releasing = false;
  let restingURL;
  const steps = new Set();
  const nav = window.navigation;
  const canTrack = nav?.currentEntry?.key && typeof nav.entries === 'function' &&
    typeof nav.addEventListener === 'function';
  // A released history entry can still be reached with Forward. Preserve
  // the live screen in either direction, including after a change of student.
  if (canTrack) nav.addEventListener('navigate', event => {
    restingURL = !armed && event.navigationType === 'traverse' &&
      steps.has(event.destination.key) ? location.href : null;
  });

  // A single same-URL back step serves the live reader. History never holds
  // content, identity, a ticket, or even a sentence number.
  function arm() {
    if (window.SageDeskEntry || !canTrack || !active || armed || releasing || location.hash !== '#task') return;
    const previous = nav.currentEntry?.key;
    if (!previous) return;
    try {
      history.scrollRestoration = 'manual';
      history.pushState(null, '');
    } catch {
      // Sandboxed hosts may prohibit history changes. Keep in-page Back.
      return;
    }
    if (!nav.currentEntry?.key || nav.currentEntry.key === previous) return;
    const entries = nav.entries();
    for (const key of steps) if (!entries.some(e => e.key === key)) steps.delete(key);
    steps.add(previous);
    steps.add(nav.currentEntry.key);
    armed = true;
  }
  addEventListener('popstate', () => {
    if (releasing || restingURL) {
      releasing = false;
      // The browser may finish the back step after a synchronous sign-out.
      const mode = el('task').getAttribute('aria-pressed') === 'true' ? '#task' : '#free';
      const fallback = location.pathname + location.search + (window.SageResume.active() ? mode : '');
      history.replaceState(null, '', restingURL || fallback);
      restingURL = null;
      arm();
      return;
    }
    if (!armed) return;
    armed = false;
    if (!active || location.hash !== '#task') return;
    window.SageShelf.back();
    arm();
  });

  function resetPanel() {
    panel.hidden = true;
    panel.removeAttribute('aria-busy');
    panel.replaceChildren(...blank.cloneNode(true).children);
  }

  function clear() {
    pending = active = null;
    resetPanel();
    if (armed) {
      armed = false;
      releasing = true;
      history.back();
    }
  }

  function back() {
    if (!active) return false;
    if (!panel.hidden) {
      el(el('reviewText').hidden ? 'reviewExit' : 'reviewBack').click();
      return true;
    }
    // Back during an entry check cancels it before anything is displayed.
    if (!pending) return false;
    pending = null;
    panel.removeAttribute('aria-busy');
    return true;
  }

  function reading(book, locationLabel, t, words, verify, fail, reveal) {
    if (active) return active.update();
    const opener = node('div', '', 'taskLinks');
    const saved = node('button'), marked = node('button');
    saved.id = 'taskSaved';
    marked.id = 'taskWords';
    opener.append(saved, marked);
    el('saved').hidden = true;
    el('saved').after(opener);

    // Each transition uses the current ticket. A superseded or signed-out
    // visit cannot paint a late success or erase a new visit on failure.
    async function checked(show) {
      if (active !== visit) return;
      const step = pending = {};
      panel.setAttribute('aria-busy','true');
      try {
        await verify(book);
        if (pending !== step) return;
        pending = null;
        panel.removeAttribute('aria-busy');
        show();
      } catch (error) {
        if (active === visit) fail(true, error);
      }
    }

    function update() {
      const pages = Object.values(book.state.pages);
      const count = pages.filter(page => page.saved).length;
      const total = pages.reduce((n,page) => n + page.marks.length, 0);
      saved.textContent = t('收藏 ', 'Saved ') + count;
      marked.textContent = t('标词 ', 'Words ') + total;
      saved.title = t('回看本次任务收藏的句子', 'Review saved sentences in this assignment');
      marked.title = t('回看本次任务标过的词', 'Review marked words in this assignment');
      for (const button of [saved, marked]) {
        button.setAttribute('aria-label', button.title + ' · ' + button.textContent);
      }
    }

    function enter(from) {
      if (active !== visit || !panel.hidden || main.classList.contains('analyzing')) return;
      if (window.SageResume.defer(() => enter(from))) return;
      checked(() => {
        const place = {from, width:innerWidth, height:innerHeight,
          lines:el('lines').scrollTop, study:el('study').scrollTop, x:el('paragraphs').scrollLeft};
        const exit = () => checked(() => {
          resetPanel();
          main.hidden = false;
          if (place.width === innerWidth && place.height === innerHeight) {
            el('lines').scrollTop = place.lines;
            el('study').scrollTop = place.study;
            el('paragraphs').scrollLeft = place.x;
          } else reveal();
          focus(place.from);
        });
        main.hidden = true;
        panel.hidden = false;
        const index = book.sentences.findIndex(row => row.id === book.state.current);
        el('reviewMode').textContent = locationLabel + t(' · 只读回看', ' · Read only');
        el('reviewTitle').textContent = book.title;
        el('reviewExit').textContent = t('回阅读 · 第 ' + (index+1) + ' 句', 'Resume at ' + (index+1));
        el('reviewExit').onclick = exit;
        review(book, from === marked, t, words, checked);
      });
    }

    const visit = active = {update};
    saved.onclick = () => enter(saved);
    marked.onclick = () => enter(marked);
    update();
    arm();
  }

  // Build an ephemeral index of positions only. No second progress model.
  function review(book, useWords, t, words, checked) {
    const list = el('reviewList'), text = el('reviewText'), search = el('reviewFind');
    const sentences = book.sentences, saved = [], marks = [];
    sentences.forEach((row, index) => {
      const page = book.state.pages[row.id];
      if (page.saved) saved.push({index});
      for (const word of page.marks) marks.push({index, word});
    });
    const tabs = [
      {button:el('reviewSaved'), hits:saved, label:t('收藏句', 'Saved'), query:'', y:0},
      {button:el('reviewWords'), hits:marks, label:t('标词', 'Words'), query:'', y:0}
    ];
    let tab;
    const sentenceNo = index => t('第 ' + (index+1) + ' 句', 'Sentence ' + (index+1));

    function address({index, word}) {
      const label = sentenceNo(index);
      if (word === undefined) return label;
      const tokens = words(sentences[index]).map(fold);
      const match = token => token === tokens[word];
      const count = tokens.filter(match).length;
      const nth = tokens.slice(0,word+1).filter(match).length;
      const repeat = count > 1 ? t(' · 第 ' + nth + ' 个 ' + tokens[word],
        ' · ' + tokens[word] + ' (' + nth + ' of ' + count + ')') : '';
      return label + repeat + t(' · 第 ' + (word+1) + ' 词', ' · Word ' + (word+1));
    }

    function context(hit, button) {
      const y = list.scrollTop, width = innerWidth, height = innerHeight;
      const location = el('reviewLocation');
      function toggle(show) {
        list.hidden = el('reviewTools').hidden = show;
        text.hidden = location.hidden = !show;
      }
      el('reviewTarget').textContent = address(hit);
      el('reviewBack').textContent = t('← 回', '← ') + tab.label;
      el('reviewBack').onclick = () => checked(() => {
        toggle(false);
        text.replaceChildren();
        list.scrollTop = y;
        focus(button);
        // Enter in the search field can open the first hit while the list
        // is scrolled below it. Never restore focus outside the visible pane.
        const pane = list.getBoundingClientRect(), row = button.getBoundingClientRect();
        if (width !== innerWidth || height !== innerHeight || row.bottom <= pane.top || row.top >= pane.bottom) {
          button.scrollIntoView({block:'nearest'});
        }
      });
      text.replaceChildren(...sentences.map((row, index) => {
        const line = node('p', '', 'reviewLine');
        line.dataset.index = index;
        const copy = node('span');
        const selected = index === hit.index;
        const marks = book.state.pages[row.id].marks;
        words(row).forEach((word, i) => {
          if (i) copy.append(' ');
          if (!marks.includes(i)) return copy.append(word);
          const mark = node('mark', word, selected && i === hit.word ? 'targetWord' : '');
          mark.dataset.word = i;
          copy.append(mark);
        });
        if (selected) {
          line.setAttribute('aria-current','true');
          line.tabIndex = -1;
        }
        line.append(node('span', String(index+1).padStart(2,'0'), 'reviewNumber'), copy);
        return line;
      }));
      toggle(true);
      const current = text.querySelector('[aria-current=true]');
      focus(current);
      centerTarget();
    }

    function row(hit) {
      const {index, word} = hit;
      const button = node('button', '', 'reviewRow');
      const copy = node('span'), quote = node('span', '', 'reviewQuote');
      const tokens = words(sentences[index]);
      quote.lang = 'en';
      button.dataset.index = index;
      if (word !== undefined) button.dataset.word = word;
      const start = word === undefined ? 0 : Math.max(0, word-5);
      const end = Math.min(tokens.length, word === undefined ? 18 : word+6);
      if (start) quote.append('… ');
      for (let i = start; i < end; i++) {
        if (i > start) quote.append(' ');
        quote.append(i === word ? node('mark',tokens[i]) : tokens[i]);
      }
      if (end < tokens.length) quote.append(' …');
      copy.append(node('span',address(hit),'reviewAddress'),quote);
      const arrow = node('span','→','arrow');
      arrow.setAttribute('aria-hidden','true');
      button.append(copy, arrow);
      button.onclick = () => checked(() => {
        if (button.isConnected && !list.hidden) context(hit, button);
      });
      return button;
    }

    function filter() {
      const q = search.value.trim().toLowerCase();
      const hits = !q ? tab.hits : tab.hits.filter(({index,word}) => {
        if (/^\d+$/.test(q)) return index+1 === Number(q);
        const sentence = sentences[index];
        const phrase = word === undefined ? sentence.sentence : words(sentence)[word];
        return phrase.toLowerCase().includes(q);
      });
      el('reviewEmpty').hidden = !!hits.length;
      el('reviewEmpty').textContent = hits.length ? '' : q ?
        t('没找到。试试其他词或句子编号。', 'No matches. Try another word or sentence number.') :
        tab === tabs[1] ? t('本次任务还没有标词。阅读时点原句，再点一个词即可标记。',
          'No marked words in this assignment. While reading, select a sentence, then a word.') :
        t('本次任务还没有收藏。阅读时选一句，点「收藏本句」。',
          'No saved sentences in this assignment. Select a sentence while reading and choose Save.');
      list.replaceChildren(...hits.map(row));
      list.scrollTop = 0;
    }

    function select(next) {
      if (tab) Object.assign(tab, {query:search.value, y:list.scrollTop});
      tab = next;
      for (const {button} of tabs) button.setAttribute('aria-pressed',button === tab.button);
      search.hidden = tab.hits.length < 2;
      search.placeholder = tab === tabs[1] ? t('查标词或输入句子编号', 'Word or sentence number') :
        t('查原文或输入句子编号', 'Text or sentence number');
      search.setAttribute('aria-label',search.placeholder);
      search.value = tab.query;
      list.setAttribute('aria-label',tab.label);
      filter();
      list.scrollTop = tab.y;
      focus(tab.y ? tab.button : list.firstElementChild || tab.button);
    }
    for (const item of tabs) {
      item.button.textContent = item.label + ' ' + item.hits.length;
      item.button.onclick = () => { if (item !== tab) checked(() => select(item)); };
    }
    search.oninput = () => {
      // Editing a query supersedes Enter on an old row, even if that row
      // would still match. Its delayed authorization must not reopen it.
      pending = null;
      panel.removeAttribute('aria-busy');
      filter();
    };
    search.onkeydown = event => {
      if (event.isComposing || !list.firstElementChild) return;
      if (event.key === 'Enter' || event.key === 'ArrowDown') {
        event.preventDefault();
        if (event.key === 'Enter') list.firstElementChild.click();
        else list.firstElementChild.focus();
      }
    };
    list.onkeydown = event => {
      if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const button = event.target;
      const next = {Home:list.firstElementChild, End:list.lastElementChild,
        ArrowUp:button.previousElementSibling, ArrowDown:button.nextElementSibling};
      if (!Object.hasOwn(next,event.key)) return;
      event.preventDefault();
      next[event.key]?.focus();
    };
    select(tabs[Number(useWords)]);
  }

  function centerTarget() {
    const text = el('reviewText');
    if (!text.clientHeight) return;
    const current = text.querySelector('[aria-current=true]');
    const target = current.querySelector('.targetWord') || current;
    const box = target.getBoundingClientRect();
    text.scrollTop += box.top - text.getBoundingClientRect().top - Math.max(0,(text.clientHeight-box.height)/2);
  }

  addEventListener('resize', () => {
    if (panel.hidden) return;
    if (!el('reviewText').hidden) centerTarget();
    else panel.querySelector('.reviewRow:focus')?.scrollIntoView({block:'nearest'});
  });

  window.SageTaskReview = {reading, back, clear, locked:() => !!pending || !panel.hidden};
})();
