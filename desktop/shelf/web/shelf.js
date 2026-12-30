(() => {
  'use strict';

  const el = id => document.getElementById(id);
  const shelf = el('shelf');
  const blank = shelf.cloneNode(true);
  const node = (tag, content, name) => {
    const result = document.createElement(tag);
    if (name) result.className = name;
    if (content) result.textContent = content;
    return result;
  };
  const english = title => {
    const span = node('span', title, 'story');
    span.lang = 'en';
    return span;
  };
  const arrow = () => {
    const span = node('span', '→', 'arrow');
    span.setAttribute('aria-hidden', 'true');
    return span;
  };
  const unique = (items, key) => [...new Set(items.map(item => item[key]))];
  const digits = number => String(number).padStart(2, '0');

  function clear() {
    shelf.hidden = el('toShelf').hidden = true;
    shelf.classList.remove('numbered');
    el('search').value = '';
    shelf.replaceChildren(...blank.cloneNode(true).children);
  }

  function reading(choice) {
    el('toShelf').hidden = false;
    const en = document.documentElement.lang === 'en';
    el('toShelf').textContent = choice.route === 'locate' ? (en ? '← Words' : '← 回标词') :
      choice.id ? (en ? '← Saved' : '← 回收藏') :
      choice.query ? (en ? '← Results' : '← 回结果') : (en ? '← Bookshelf' : '← 回书架');
    if (choice.book === 'hills') {
      const landscape = el('hillsPanorama').content.cloneNode(true);
      document.querySelector('main .sea').replaceWith(landscape);
    }
    if (choice.id) focus(document.querySelector('main .line[aria-current=true]'));
    else el('toShelf').focus({preventScroll:true});
  }

  function keys(event) {
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
    const buttons = [...event.currentTarget.children];
    const index = buttons.indexOf(event.target);
    if (index < 0) return;
    event.preventDefault();
    const move = {Home:0, End:buttons.length - 1, ArrowRight:index + 1, ArrowLeft:index - 1};
    const next = buttons[(move[event.key] + buttons.length) % buttons.length];
    next.focus();
    next.click();
  }

  function heading(lang, scope, saved = false) {
    const t = (zh, en) => lang === 'en' ? en : zh;
    const label = (id, zh, en) => { el(id).textContent = t(zh, en); };
    const task = scope === 'task';
    document.documentElement.lang = t('zh-CN', 'en');
    label('edition', '逐句精读', 'Reading Study');
    label('free', '自由阅读', 'Free reading');
    label('task', '任务精读', 'Assignment');
    label('roomTitle', '暮色书廊', 'Twilight Library');
    if (saved) {
      label('roomTitle', '我的收藏', 'Saved sentences');
      label('guidance', '点开一句，回到原文。只回看不会改变续读位置。',
        'Open a sentence in context. Just looking keeps your reading place.');
    } else if (task) {
      label('guidance', '这里列出分配给你的篇目，保留布置时的版本。', 'Your assigned passages stay in their original editions.');
    } else {
      label('guidance', '选一本样书，或按册、套、篇编号查找。', 'Choose a sample book or search by book, set and passage.');
    }
    if (window.SageRetain) window.SageRetain.footer();
    else label('private', '两端进度分别保存在本机测试库。', 'Each edition saves its place separately in this local demo.');
    label('notice', task ? '任务精读 · 不提交任务' : '原创文章 · 不同步到原站',
      task ? 'No assignments are submitted' : 'Original stories · No syncing');
    el('gate').hidden = true;
    shelf.hidden = el('private').closest('footer').hidden = false;
    return {t, label, task};
  }

  // Capture before the reader clears the DOM. Never save titles, DOM nodes or
  // tickets in this state. It travels only with the current authenticated trip.
  function viewport(button) {
    const {top, bottom} = button.getBoundingClientRect();
    return {y:scrollY, width:innerWidth, height:innerHeight, top, bottom};
  }

  function restore(button, view) {
    if (!view || !button) return focus(button);
    button.focus({preventScroll:true});
    const sameSize = view.width === innerWidth && view.height === innerHeight;
    const visible = view.top < view.height && view.bottom > 0;
    const rect = button.getBoundingClientRect();
    // Adding or changing the resume card can move a previously visible row.
    // Restore the row's screen position, even when its document offset changed.
    const offset = rect.top + scrollY - view.top;
    window.scrollTo(0, sameSize && visible ? offset : view.y);
    const {top, bottom, height} = button.getBoundingClientRect();
    if (sameSize && visible && Math.abs(top - view.top) <= 1 &&
        (bottom <= innerHeight || view.bottom > view.height)) return;
    if (top < 0 || bottom > innerHeight) {
      button.scrollIntoView({block:height > innerHeight ? 'start' : 'nearest'});
    }
  }

  function back() {
    if (window.SageCare?.blocksBack()) return true;
    if (document.hidden) return false;
    if (window.SageRetain?.cancel()) return true;
    if (window.SageTaskReview?.back()) return true;
    if (document.querySelector('main.analyzing')) {
      el('back').click();
      return true;
    }
    if (window.SageMarks?.back()) return true;
    for (const id of ['toShelf', 'closeSaved', 'clearSearch']) {
      const button = el(id);
      if (!button.hidden && (id === 'toShelf' || !shelf.hidden)) {
        button.click();
        return true;
      }
    }
    return false;
  }

  function compare(a, b) {
    return Number(a.book.startsWith('jijing-')) - Number(b.book.startsWith('jijing-')) ||
      a.number - b.number || a.test - b.test || a.part - b.part;
  }

  function locationOf(item) {
    if (/^(cambridge|jijing)-/.test(item.book)) {
      return item.bookTitle + ' · Test ' + item.test + ' · Passage ' + item.part;
    }
  }

  function pendingRow(item, t) {
    const row = node('div', '', 'pending');
    row.append(node('span', locationOf(item), 'source'),
      node('span', t('精读暂未就绪', 'Reading study is not ready yet.')));
    return row;
  }

  function show(data, choice, open) {
    let {lang, scope, items, ticket, resume, pending} = data;
    const {t, label, task} = heading(lang, scope);
    const {previous, query = '', place} = choice;
    const numbered = Array.isArray(pending);
    if (numbered) {
      shelf.classList.add('numbered');
      label('roomTitle', '精读目录', 'Reading library');
      label('guidance', task ? '模拟任务 · 只读布置时的版本。' : '模拟书目 · 原创文章，按原书编号查找。',
        task ? 'Sample assignment · Your assigned edition.' : 'Demo catalogue · Original stories under sample book numbers.');
      items = [...items, ...pending].sort(compare);
    }
    window.SageResume?.guidance(task);
    const books = unique(items, 'book');
    const last = items.find(item => item.passage && item.passage === resume);
    const restored = previous && items.find(item => item.passage === previous);
    const tests = new Map(place?.tests);
    let selected = place?.book;
    let manual = place?.manual || false;
    // The original demo followed the last search hit until a book was chosen.
    const stay = place && (numbered || manual || !query || !restored);
    const start = (stay && items.find(item => item.book === selected)) || restored || last || items[0];
    const remember = (target, button) => ({book:selected, tests:[...tests], manual, target, view:viewport(button),
      beforeSearch:beforeSearch()});
    const choose = (item, target, button) => open({route:'study', ticket, passage:item.passage,
      book:item.book, location:locationOf(item), place:remember(target, button),
      query:el('matches').hidden ? '' : el('search').value});
    const position = item => t('第 ' + item.position + ' / ' + item.total + ' 句',
      'Sentence ' + item.position + ' of ' + item.total);
    const testName = n => numbered ? 'Test ' + n : t('第 ' + n + ' 套', 'Set ' + n);
    el('covers').setAttribute('aria-label', t('选册', 'Books'));
    el('tests').setAttribute('aria-label', t('选择套题', 'Sets'));
    const many = numbered && books.length > 4;
    if (!many) el('covers').onkeydown = keys;
    el('tests').onkeydown = keys;

    function story(item) {
      if (!item.passage) return pendingRow(item, t);
      const button = node('button');
      button.dataset.passage = item.passage;
      const copy = node('span', '', 'summary');
      const info = item.position ? position(item) : t('共 ' + item.total + ' 句',
        item.total + (item.total === 1 ? ' sentence' : ' sentences'));
      if (numbered) copy.append(source(item, t, false));
      copy.append(english(item.title), node('small', info));
      const action = node('span', item.position ? t('继续', 'Resume') : t('开始', 'Read'), 'read');
      action.append(arrow());
      if (!numbered) button.append(node('span', digits(item.part), 'ordinal'));
      button.append(copy, action);
      button.onclick = () => choose(item, 'passage', button);
      return button;
    }

    function selectTest(book, test) {
      tests.set(book, test);
      for (const tab of el('tests').children) {
        tab.setAttribute('aria-pressed', tab.dataset.test === String(test));
      }
      const passages = items.filter(item => item.book === book && item.test === test);
      el('passages').replaceChildren(...passages.map(story));
    }

    function selectBook(book) {
      selected = book;
      if (many) el('bookPicker').value = book;
      for (const cover of el('covers').querySelectorAll('button')) {
        cover.setAttribute('aria-pressed', cover.dataset.book === book);
      }
      const contents = items.filter(item => item.book === book);
      const sets = unique(contents, 'test');
      const n = contents.filter(item => item.passage).length;
      label('volumeLabel', '目 录   /   ' + n + ' 篇', 'CONTENTS   /   ' + n + (n === 1 ? ' STORY' : ' STORIES'));
      if (numbered) label('volumeLabel', '选择套题', 'CHOOSE A TEST');
      el('volumeTitle').textContent = contents[0].bookTitle;
      el('tests').replaceChildren(...sets.map(test => {
        const tab = node('button', testName(test));
        tab.dataset.test = test;
        tab.onclick = () => { manual = true; selectTest(book, test); };
        return tab;
      }));
      selectTest(book, sets.includes(tests.get(book)) ? tests.get(book) : sets[0]);
    }

    function picker() {
      const title = node('label', t('选册', 'Book'));
      const select = node('select');
      select.id = title.htmlFor = 'bookPicker';
      const names = new Map(items.map(item => [item.book, item.bookTitle]));
      for (const book of books) select.add(new Option(names.get(book), book));
      select.onchange = () => { manual = true; selectBook(select.value); };
      // macOS may scroll the document for Home / End on a closed select.
      select.onkeydown = event => {
        if (event.isComposing || !['Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        select.selectedIndex = event.key === 'Home' ? 0 : books.length - 1;
        select.onchange();
      };
      el('covers').replaceChildren(title, select);
    }

    function cover(book) {
      const button = node('button');
      button.dataset.book = book;
      const {bookTitle:title, number} = items.find(item => item.book === book);
      button.onclick = () => { manual = true; selectBook(book); };
      if (numbered) {
        button.textContent = title;
        return button;
      }
      const art = el(book === 'hills' ? 'hillsArt' : 'coastArt');
      const cover = node('span', '', 'binding');
      cover.append(art.content.cloneNode(true), node('span', title, 'coverTitle'),
        node('span', 'SAGE  PATH', 'publisher'));
      const caption = node('span', t('第 ' + digits(number) + ' 册', 'Book ' + digits(number)), 'caption');
      button.append(cover, caption);
      return button;
    }

    if (last) {
      const button = el('resume');
      const copy = node('span');
      copy.append(node('small', t('继续阅读', 'Resume') + '   ·   ' + position(last)), english(last.title));
      if (numbered) copy.insertBefore(node('small', locationOf(last)), copy.lastChild);
      button.append(copy, arrow());
      button.hidden = false;
      button.onclick = () => choose(last, 'resume', button);
    }
    if (!last && window.SageResume) {
      const first = items.find(item => item.passage && item.book === 'cambridge-12' && item.test === 5 && item.part === 1);
      if (first) {
        const button = el('startReading');
        const copy = node('span');
        copy.append(node('small', t('开始阅读', 'Start reading') + '  ·  C12T5P1'), english(first.title));
        button.append(copy, arrow());
        button.hidden = false;
        button.onclick = () => choose(first, 'startReading', button);
      }
    }
    if (start) {
      if (!stay) tests.set(start.book, start.test);
      if (many) picker();
      else el('covers').replaceChildren(...books.map(cover));
      selectBook(start.book);
    } else {
      el('stacks').hidden = true;
      el('guidance').hidden = !numbered;
      el('empty').hidden = false;
      label('empty', task ? '暂时没有可读的任务篇目。' : '书架暂时是空的。',
        task ? 'No assigned passages are available yet.' : 'Your bookshelf is empty for now.');
    }
    const beforeSearch = search(items, t, choose, last, query, numbered, place?.beforeSearch);
    el('openSaved').querySelector('span').textContent = t('我的收藏', 'Saved');
    el('openSaved').onclick = () => open({route:'saved', page:1, ticket, query:el('search').value,
      place:remember('openSaved', el('openSaved'))});
    window.SageMarks?.attach(t, button => open({route:'marks', ticket, page:1, term:'', start:true,
      query:el('search').value, place:remember('openMarks', button)}));
    window.SageRetain?.attach(data, choice, remember);
    window.SageTaskResume?.attach(data, remember, open);
    window.SageCare?.shelf(remember);
    if (!place) return;
    const list = el('matches').hidden ? el('passages') : el('results');
    const row = [...list.children].find(button => previous && button.dataset.passage === previous);
    const button = place.target === 'taskResume' && !el('taskResume').hidden ? el('taskResume') :
      ['openSaved', 'openMarks', 'retentionMessage'].includes(place.target) ? el(place.target) :
      ['resume','startReading'].includes(place.target) && last ? el('resume') :
      place.target === 'startReading' && el('startReading') && !el('startReading').hidden ? el('startReading') : row || el('search');
    restore(button, place.view);
  }

  const compact = text => text.normalize('NFKC').toLowerCase().replace(/\s+/gu, '');
  function matches(item, key) {
    if (locationOf(item)) {
      const cambridge = item.book.startsWith('cambridge-');
      const prefix = key.match(/^(cambridgeielts|cambridge|ielts|剑桥雅思|剑桥|剑雅阅读|剑雅|剑|c|jy|reading_?jijing|jijing|阅读机经|机经阅读|机经|zyz阅读|zyz|jj)(?=[0-9第btp_.·-]|$)/u);
      if (prefix) {
        if (cambridge !== /^(c|ielts|剑|jy)/u.test(prefix[0])) return false;
        key = key.slice(prefix[0].length).replace(/^[-_.·]/u, '');
        if (!key) return true;
      }
      key = key.replace(/_reading$/, '').replace(/[_·]/g, '');
      if (!key) return false;
    }
    const address = key.match(/^(\d+)(?:[-./](\d+)(?:[-./](\d+))?)?$/) ||
      key.match(/^(?:(?:b|book)?(\d+))?(?:(?:t|test|set)(\d+))?(?:(?:p|passage)(\d+))?$/) ||
      key.match(/^(?:第?(\d+)(?:册|(?=第)))?(?:第?(\d+)套)?(?:第?(\d+)篇)?$/);
    if (address) return [item.number, item.test, item.part]
      .every((n, i) => address[i + 1] === undefined || n === Number(address[i + 1]));
    return [item.title, item.alias, item.zh, item.en].some(name => name && compact(name).includes(key));
  }

  function focus(button) {
    button?.focus({preventScroll:true});
    button?.scrollIntoView({block:'nearest'});
  }

  function source(item, t, saved) {
    const {bookTitle, number, test, part, position} = item;
    const location = t('第 ' + number + ' 册 · 第 ' + test + ' 套 · 第 ' + part + ' 篇',
      'Book ' + number + ' · Set ' + test + ' · Passage ' + part);
    const row = node('span', locationOf(item) || bookTitle + '   /   ' + location, 'source');
    if (saved) row.append(' · ', node('span', t('第 ' + position + ' 句', 'Sentence ' + position), 'sentenceNo'));
    return row;
  }

  function search(items, t, choose, last, query, numbered, before) {
    const input = el('search');
    const results = el('results');
    input.setAttribute('aria-label', t('按册、套、篇编号或标题检索', 'Find by book, set, passage or title'));
    input.placeholder = t('编号或标题，如 2-2-1', '2-2-1 or a title');
    if (numbered) {
      input.placeholder = t('剑雅18 / C18T2P3 / 篇名', 'C18T2P3 or title');
      input.setAttribute('aria-label', t('按系列、册套篇编号或标题查找', 'Find by series, book, test, passage or title'));
    }
    el('clearSearch').textContent = t('清除', 'Clear');
    el('noResults').textContent = t('没有找到篇目。试试只输入册号，或清除搜索。',
      'No matches. Try a book number or clear your search.');
    function filter() {
      const key = compact(input.value);
      if (key && el('matches').hidden && !before) before = viewport(input);
      const hits = key ? items.filter(item => matches(item, key)) : [];
      el('clearSearch').hidden = !input.value;
      el('matches').hidden = !key;
      el('stacks').hidden = !!key || !items.length;
      el('empty').hidden = !!key || !!items.length;
      el('resume').hidden = !!key || !last;
      el('noResults').hidden = !key || !!hits.length;
      el('resultCount').textContent = t('检索结果 · ' + hits.length + ' 篇',
        hits.length + (hits.length === 1 ? ' result' : ' results'));
      if (numbered) el('resultCount').textContent = t('查找结果', 'Search results');
      results.replaceChildren(...hits.map(item => {
        if (!item.passage) return pendingRow(item, t);
        const button = node('button');
        button.dataset.passage = item.passage;
        const copy = node('span');
        copy.append(source(item, t, false), english(item.title));
        button.append(copy, arrow());
        button.onclick = () => choose(item, 'result', button);
        return button;
      }));
      if (!key && before) {
        restore(input, before);
        before = null;
      }
    }
    input.value = query;
    input.oninput = filter;
    input.onkeydown = event => {
      const first = results.querySelector('button');
      if (event.isComposing || !first) return;
      if (event.key === 'Enter') first.click();
      else if (event.key === 'ArrowDown') {
        event.preventDefault();
        focus(first);
      }
    };
    el('clearSearch').onclick = () => {
      input.value = '';
      filter();
      input.focus({preventScroll:true});
    };
    filter();
    return () => before;
  }

  function collection({lang, scope, items, ticket, page, pages}, choice, open) {
    const {query, previous, id, place, savedPlace} = choice;
    const {t, label} = heading(lang, scope, true);
    el('stacks').hidden = shelf.querySelector('.findbar').hidden = true;
    el('collection').hidden = el('closeSaved').hidden = false;
    if (query) label('closeSaved', '← 回结果', '← Results');
    else label('closeSaved', '← 回书架', '← Bookshelf');
    el('closeSaved').onclick = () => open({route:'return', ticket, query, place});
    const list = el('savedList');
    list.replaceChildren(...items.map((item, index) => {
      const {passage, book, id, position} = item;
      const button = node('button');
      button.dataset.passage = passage;
      button.dataset.id = id;
      const copy = node('span');
      const title = english(item.title);
      const quote = node('span', item.sentence, 'quote');
      quote.lang = 'en';
      copy.append(source(item, t, true), title, quote);
      button.append(copy, arrow());
      button.onclick = () => open({route:'review', ticket, page, passage, book, id, position, query,
        location:locationOf(item), place, savedPlace:{view:viewport(button), index, page}});
      return button;
    }));
    el('savedEmpty').hidden = !!items.length;
    label('savedEmpty', '这里还没有收藏。阅读时点「收藏本句」，就能在这里回看。',
      'No saved sentences here yet. Choose Save while reading to revisit a sentence here.');
    shelf.querySelector('.paging').hidden = pages <= 1;
    label('savedPrev', '← 上一页', '← Previous');
    label('savedNext', '下一页 →', 'Next →');
    label('savedPage', '第 ' + page + ' / ' + pages + ' 页', 'Page ' + page + ' of ' + pages);
    el('savedPrev').disabled = page === 1;
    el('savedNext').disabled = page === pages;
    el('savedPrev').onclick = () => open({route:'saved', ticket, page:page-1, query, place});
    el('savedNext').onclick = () => open({route:'saved', ticket, page:page+1, query, place});
    const row = [...list.children].find(b => b.dataset.passage === previous && b.dataset.id === id);
    const neighbour = savedPlace?.page === page && list.children[Math.min(savedPlace.index, items.length-1)];
    const target = row || neighbour || list.firstChild || el('closeSaved');
    if (row) restore(row, savedPlace?.view);
    else focus(target);
  }

  function marks(data, choice, open) {
    window.SageMarks.show(data, choice, open, {heading, source, english, arrow, locationOf, viewport, restore});
  }

  window.SageShelf = {show, collection, marks, reading, clear, back, locationOf, viewport, restore};
})();
