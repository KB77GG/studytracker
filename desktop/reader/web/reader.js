(() => {
  'use strict';

  const el = id => document.getElementById(id);
  const main = document.querySelector('main');
  const footer = document.querySelector('footer');
  const blank = main.cloneNode(true);
  const narrow = matchMedia('(max-width:800px)');
  const node = (tag, value = '') => {
    const item = document.createElement(tag);
    item.textContent = value;
    return item;
  };
  // Paths and captions are constants. All material is rendered with textContent.
  const icon = (path, fill = false) =>
    '<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="' +
    (fill ? 'currentColor' : 'none') +
    '" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    path + '"/></svg>';
  const marker = on => icon('M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1Z', on);
  const words = row => row.sentence.trim().split(/\s+/u);
  let lang = '';
  const t = (zh, en) => lang === 'en' ? en : zh;
  const text = (id, zh, en) => { el(id).textContent = t(zh, en); };

  // The numbered long-story lab supplies a reviewed table of contents. Focus
  // and scrolling are local to one visit. Only change() can move the bookmark.
  function paragraphReader({paragraphs, sentences}) {
    const lines = el('lines'), study = el('study'), back = el('back');
    const nav = node('nav'), locate = node('button');
    const labels = [];
    const sections = [];
    let last = 0, numeric, selected, anchor, jump;
    // A short word review uses the same two panes with no paragraph controls.
    const single = paragraphs === undefined;
    if (single) paragraphs = [{label:'A', ids:sentences.map(row => row.id)}];
    else if (!Array.isArray(paragraphs) || paragraphs.length < 2) throw new Error('Missing paragraphs');
    nav.hidden = single;
    nav.id = 'paragraphs';
    nav.setAttribute('aria-label', t('跳到段落', 'Go to paragraph'));
    locate.id = 'locate';
    lines.before(nav);
    lines.onscroll = () => track();
    back.onclick = returnToLine;
    study.tabIndex = -1;
    el('num').setAttribute('aria-live', 'polite');

    for (const {label, ids} of paragraphs) {
      const digit = typeof label === 'string' && /^[1-9][0-9]?$/.test(label);
      const order = digit ? Number(label) : typeof label === 'string' && /^[A-Z]$/.test(label) ? label.charCodeAt(0) : 0;
      if (order <= last || (last && digit !== numeric) || !Array.isArray(ids) || !ids.length) {
        throw new Error('Invalid paragraph');
      }
      last = order;
      numeric = digit;
      const start = labels.length;
      for (const id of ids) {
        if (typeof id !== 'string' || !id || id !== sentences[labels.length]?.id) {
          throw new Error('Misplaced sentence');
        }
        labels.push(label);
      }
      const section = node('section');
      const tab = node('button', label);
      const name = t(label + ' 段', 'Paragraph ' + label);
      const range = (start + 1) + '–' + labels.length;
      tab.dataset.label = label;
      tab.setAttribute('aria-label', name + t('，第 ', ', sentences ') + range + t(' 句', ''));
      tab.onclick = () => {
        lines.scrollTop += section.getBoundingClientRect().top - lines.getBoundingClientRect().top - 4;
        section.querySelector('.line').focus({preventScroll:true});
        track(section);
      };
      nav.append(tab);
      const title = node('h2', name);
      title.lang = lang;
      title.hidden = single;
      title.append(node('span', range));
      section.append(title);
      sections.push({section, tab, start, end:labels.length});
    }
    if (labels.length !== sentences.length || new Set(sentences.map(row => row.id)).size !== labels.length) {
      throw new Error('Incomplete paragraphs');
    }
    lines.replaceChildren(...sections.map(item => item.section));
    back.hidden = true;
    el('toShelf').before(back);
    main.classList.add('paragraphs');
    locate.onclick = () => reveal(true);

    function track(target) {
      if (!lines.clientHeight) return;
      // Several targets can share one scroll position near the end. Keep
      // the explicit destination until the reader actually scrolls away.
      if (target) jump = {tab:sections.find(item => item.section === target).tab, y:lines.scrollTop};
      if (jump && jump.y !== lines.scrollTop) jump = null;
      const edge = lines.getBoundingClientRect().top + 32;
      const atEnd = lines.scrollTop > 0 && lines.scrollHeight - lines.scrollTop <= lines.clientHeight + 1;
      const here = atEnd ? sections.at(-1) :
        sections.findLast(item => item.section.getBoundingClientRect().top <= edge) || sections[0];
      const current = jump?.tab || here.tab;
      for (const {tab} of sections) tab.setAttribute('aria-pressed', tab === current);
    }

    function reveal(focus = false, row = lines.querySelector('.line[aria-current=true]')) {
      if (!lines.clientHeight) return;
      if (focus) row.focus({preventScroll:true});
      const area = lines.getBoundingClientRect();
      let rect = row.getBoundingClientRect();
      // On a short viewport the end of a sentence can be a screen below its start.
      const target = row.querySelector('.targetWord');
      if (target && rect.height > area.height) rect = target.getBoundingClientRect();
      if (rect.top < area.top || rect.bottom > area.bottom) {
        lines.scrollTop += rect.top - area.top - Math.max(4, (area.height - rect.height) / 2);
      }
      track(row.parentElement);
    }

    function showNotes(show) {
      main.classList.toggle('analyzing', show);
      el('toShelf').hidden = show;
      back.hidden = !show;
    }

    function returnToLine() {
      notesUI?.reset();
      showNotes(false);
      if (anchor && anchor.id === selected && anchor.width === innerWidth && anchor.height === innerHeight) {
        lines.scrollTop = anchor.y;
        const original = lines.querySelector('.line[aria-current=true]');
        original.focus({preventScroll:true});
        track(original.parentElement);
      } else reveal(true);
      anchor = null;
    }

    function draw(buttons, i, selecting) {
      selected = i;
      const summary = single ? t('第 ' + (i+1) + ' 句', 'Sentence ' + (i+1)) :
        t(labels[i] + ' 段 · 第 ' + (i + 1) + ' 句', '¶ ' + labels[i] + ' · Sentence ' + (i + 1));
      el('num').textContent = summary + ' / ' + labels.length;
      locate.textContent = t('定位 ', 'Find ') + (single ? summary : t(summary, labels[i] + ' · ' + (i + 1)));
      el('hint').replaceChildren(node('span', t('点句看解析', 'Tap a sentence for notes')), locate);
      text('back', '← 回原文', '← Back to text');
      for (const {section, start, end} of sections) {
        section.replaceChildren(section.firstChild, ...buttons.slice(start, end));
      }
      if (!selecting) return;
      if (narrow.matches && !main.classList.contains('analyzing')) {
        const view = lines.getBoundingClientRect(), rect = buttons[i].getBoundingClientRect();
        anchor = selecting === 'pick' && rect.bottom > view.top && rect.top < view.bottom ?
          {id:i, width:innerWidth, height:innerHeight, y:lines.scrollTop} : null;
        showNotes(true);
      }
      study.scrollTop = 0;
      const paging = document.activeElement.closest('.controls');
      if (!narrow.matches) reveal(!paging);
      else if (!paging) back.focus({preventScroll:true});
    }

    function resize() {
      if (!narrow.matches && main.classList.contains('analyzing')) returnToLine();
      else if (!main.classList.contains('analyzing')) {
        const active = document.activeElement;
        reveal(narrow.matches && study.contains(active), active.closest('.line') || undefined);
      }
    }

    return {draw, reveal, resize, destroy() { back.remove(); main.classList.remove('paragraphs', 'analyzing'); }};
  }

  let flow;
  function targetWord(row, index) {
    return origin?.route === 'locate' && origin.id === row.id && origin.word === index;
  }

  function revealWord() {
    const target = el('current').querySelector('.targetWord');
    const study = el('study');
    if (!target || !study.clientHeight) return;
    const top = study.getBoundingClientRect().top;
    const bottom = Math.min(study.getBoundingClientRect().bottom,
      study.querySelector('.controls').getBoundingClientRect().top);
    const rect = target.getBoundingClientRect();
    if (rect.top < top || rect.bottom > bottom - 6) {
      study.scrollTop += (rect.top + rect.bottom - top - bottom) / 2;
    }
  }

  function renderLines(rows, state, selected, selecting) {
    const buttons = rows.map((row, i) => {
      const line = node('button');
      line.className = 'line';
      line.dataset.index = i;
      line.setAttribute('aria-current', row.id === state.current);
      const number = node('span', String(i + 1).padStart(2, '0'));
      number.className = 'number';
      const badge = node('span');
      badge.className = 'badge';
      const page = state.pages[row.id];
      if (page.saved) {
        badge.innerHTML = marker(true);
        badge.setAttribute('aria-label', t('已收藏', 'Saved'));
      }
      const sentence = node('span');
      words(row).forEach((word, index) => {
        if (index) sentence.append(' ');
        const marked = page.marks.includes(index);
        const linked = notesUI && i === selected;
        if (!marked && !linked) return sentence.append(word);
        const mark = node(marked ? 'mark' : 'span', word);
        if (linked) mark.dataset.token = index;
        if (marked && targetWord(row, index)) {
          mark.className = 'targetWord';
          mark.dataset.word = index;
        }
        sentence.append(mark);
      });
      line.append(number, sentence, badge);
      return line;
    });
    if (flow) flow.draw(buttons, selected, selecting);
    else el('lines').replaceChildren(...buttons);
  }

  function renderWords(row, page) {
    el('current').replaceChildren();
    words(row).forEach((word, i) => {
      const button = node('button', word);
      button.dataset.word = i;
      if (targetWord(row, i) && page.marks.includes(i)) {
        button.className = 'targetWord';
        button.setAttribute('aria-label', word + t('，定位词，第 ' + (i+1) + ' 词', ', located word ' + (i+1)));
      }
      button.setAttribute('aria-pressed', page.marks.includes(i));
      if (i) el('current').append(' ');
      el('current').append(button);
    });
    const n = page.marks.length;
    text('markStatus', n ? '已标注 ' + n + ' 个词' : '点选单词即可标注',
      n ? n + (n === 1 ? ' word marked' : ' words marked') : 'Select a word to highlight it.');
    el('clear').hidden = !n;
    text('clear', '清除标注', 'Clear marks');
    el('bookmark').setAttribute('aria-pressed', page.saved);
    el('bookmark').innerHTML = marker(page.saved) +
      (page.saved ? t('已收藏', 'Saved') : t('收藏本句', 'Save'));
  }

  function renderNotes(row, page) {
    el('translation').textContent = page.translation ? row.translation : '';
    el('translation').hidden = !page.translation;
    el('translate').setAttribute('aria-expanded', page.translation);
    el('translate').innerHTML = icon('M3 5h12M8 2v3m4 0c-1 6-5 10-9 12M5 9l6 6m1 6 5-12 5 12m-8-4h6') +
      (page.translation ? t('收起译文', 'Hide Chinese') : t('查看译文', 'Show Chinese'));
    el('detail').hidden = !page.analysis;
    el('explain').setAttribute('aria-expanded', page.analysis);
    el('explain').innerHTML = icon('M12 6Q9 3 2 4v14q7-1 10 2 3-3 10-2V4q-7-1-10 2Zm0 0v14') +
      (page.analysis ? t('收起解析', 'Hide notes') : t('查看解析', 'Show notes'));
    text('partsTitle', '句子结构', 'Sentence structure');
    text('notesTitle', '句中难点', 'Reading notes');
    text('phraseTitle', '重点表达', 'Key expressions');
    if (notesUI) return notesUI.draw(row, page, t, node);
    el('structure').replaceChildren(...row.structure.map(part => {
      const box = node('div');
      box.className = 'part';
      box.dataset.role = part.role;
      const word = node('b', part.text);
      word.lang = 'en';
      box.append(word, node('span', part.label));
      return box;
    }));
    const fallback = t('当前版本暂无讲解。', 'English notes are unavailable for this edition.');
    el('points').replaceChildren(...(row.points.length ? row.points : [fallback]).map(p => node('li', p)));
    el('phraseTitle').hidden = !row.expressions.length;
    el('expression').replaceChildren(...row.expressions.map(phrase => {
      const pair = node('span');
      pair.append(node('b', phrase.text));
      if (phrase.meaning) pair.append(node('span', phrase.meaning));
      return pair;
    }));
  }

  function revealLine() {
    if (narrow.matches || !main.classList.contains('long') || main.hidden) return;
    const lines = el('lines');
    const row = lines.querySelector('[aria-current=true]');
    if (!row) return;
    const area = lines.getBoundingClientRect();
    const rect = row.getBoundingClientRect();
    if (rect.top < area.top + 4 || rect.bottom > area.bottom - 4) {
      lines.scrollTop += rect.top - area.top - Math.max(4, (area.height - rect.height) / 2);
    }
  }

  function render(book, selecting = false) {
    const {sentences: rows, state, scope} = book;
    const i = rows.findIndex(row => row.id === state.current);
    const page = state.pages[state.current];
    const saved = Object.values(state.pages).filter(p => p.saved).length;
    const focus = document.activeElement.dataset;
    const moved = main.hidden || el('lines').querySelector('[aria-current=true]')?.dataset.index !== String(i);
    main.classList.toggle('long', rows.length > 4);
    lang = book.lang;
    document.documentElement.lang = t('zh-CN', 'en');
    text('edition', '逐句精读', 'Reading Study');
    text('free', '自由阅读', 'Free reading');
    text('task', '任务精读', 'Assignment');
    if (origin?.location) {
      el('label').textContent = t('模拟 · ', 'Demo · ') + origin.location;
      el('label').classList.add('numbered');
    } else text('label', '原创短篇  /  中文端', 'SHORT STORY  /  EN');
    text('saved', '已收藏 ' + saved + ' 句', saved + ' saved');
    if (!flow) text('hint', '点选任一句，或用方向键 ↑ ↓ 切换。', 'Select a sentence or use the ↑ and ↓ keys.');
    if (!flow) text('num', '第 ' + (i + 1) + ' 句  /  共 ' + rows.length + ' 句', 'SENTENCE ' + (i + 1) + ' OF ' + rows.length);
    if (window.SageRetain) window.SageRetain.footer();
    else text('private', '两端进度分别保存在本机测试库。', 'Each edition saves its place separately in this local demo.');
    text('notice', scope === 'task' ? '布置时的版本 · 不提交任务' : '当前版本 · 不同步到原站',
      scope === 'task' ? 'Assigned version · No submission' : 'Current version · No syncing');
    main.querySelector('h1').textContent = book.title;
    if (origin?.route === 'locate') contexts?.draw(main, book, origin, moveContext, t);
    renderLines(rows, state, i, selecting);
    if (origin?.route === 'assignment') taskReview?.reading(book, origin.location, t, words, verify, clear, flow.reveal);
    renderWords(rows[i], page);
    renderNotes(rows[i], page);
    el('prev').disabled = i === 0;
    el('next').disabled = i === rows.length - 1;
    el('prev').innerHTML = icon('M20 12H4m7-7-7 7 7 7') + t('上一句', 'Previous');
    el('next').innerHTML = t('下一句', 'Next') + icon('M4 12h16m-7-7 7 7-7 7');
    if (rows.length > 10) {
      const progress = node('progress');
      progress.max = rows.length;
      progress.value = i + 1;
      el('count').replaceChildren(progress);
    } else {
      el('count').replaceChildren(...rows.map((_, j) => {
        const dot = node('i');
        if (j === i) dot.className = 'active';
        return dot;
      }));
    }
    if (!flow) text('back', '返回原文 ↑', 'Back to story ↑');
    el('gate').hidden = true;
    main.hidden = footer.hidden = false;
    if (moved) el('study').scrollTop = 0;
    if (origin?.route === 'locate' && (moved || selecting)) revealWord();
    if (!flow) {
      revealLine();
      if (focus.index !== undefined) el('lines').children[i].focus({preventScroll:true});
    }
    if (focus.word !== undefined && !(flow && selecting)) el('current').children[focus.word]?.focus({preventScroll:true});
  }

  // The host alone selects the account, endpoint, language, assignment and edition.
  const shelf = window.SageShelf;
  const rehearsal = window.SageResume;
  const entry = el('desk') && window.SageDeskEntry;
  const desk = window.SageTaskdesk;
  const taskReview = window.SageTaskReview;
  const taskResume = window.SageTaskResume;
  const care = window.SageCare;
  const contexts = window.SageContexts;
  const notesUI = window.SageNotes;
  const needsNotes = !!el('missingNotes');
  let leaving = false;
  let generation = 0;
  let book = null;
  let origin = null;
  let pulse;
  let queue = Promise.resolve();
  const scope = () => location.hash === '#task' ? 'task' : 'free';
  const binding = b => ({scope: b.scope, ticket: b.ticket});
  async function request(path, data) {
    if (rehearsal) return rehearsal.request(path, data);
    const options = {cache:'no-store', credentials:'omit', redirect:'error', signal:AbortSignal.timeout(2500)};
    if (data) Object.assign(options, {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    });
    const result = await fetch(path, options);
    if (!result.ok) throw new Error('Unavailable');
    return result.json();
  }

  async function verify(b, revision) {
    if (needsNotes && !notesUI) throw new Error('Missing notes module');
    if (notesUI && b.passage) await notesUI.validate(b);
    const access = await request('/check', {...binding(b), revision});
    if (!access.ok || (b.choice && b.choice !== access.choice) || (notesUI && b.passage && ['lang','passage','version'].some(k => b[k] !== access[k]))) {
      throw new Error('Access lost');
    }
    return access;
  }

  function clear(failed = false, error, choice) {
    const recover = care?.reset(failed, error, choice || origin, visit);
    entry?.reset(failed);
    rehearsal?.reset(failed);
    generation++;
    leaving = false;
    clearTimeout(pulse);
    queue = Promise.resolve();
    book = null;
    origin = null;
    notesUI?.reset();
    flow?.destroy();
    flow = null;
    shelf?.clear();
    desk?.clear();
    taskReview?.clear();
    main.hidden = footer.hidden = true;
    main.replaceChildren(...blank.cloneNode(true).children);
    el('gate').hidden = false;
    el('retry').hidden = !failed;
    el('message').textContent = failed
      ? (lang ? t('阅读已暂停，请重新打开。', 'Reading paused. Reopen to check access.')
        : '暂时无法阅读 · Reading unavailable')
      : 'Sage Path ···';
    if (failed && scope() === 'task') desk?.unavailable();
    if (error?.status === 503) window.SageRetain?.storageError();
    recover?.();
    el('retry').textContent = lang ? t('重新打开', 'Reopen') : '重试 · Retry';
    if (failed && care && rehearsal?.active()) monitor(generation, null);
  }

  function monitor(epoch, current) {
    // Resume checks the current grant, including a task choice, before
    // exposing any part of the suspended page (even a save dialog).
    entry?.watch(epoch, () => current ? verify(current) : request('/check', {sessionOnly:true}), current);
    const timer = pulse = setTimeout(async () => {
      if (epoch !== generation) return;
      if (entry?.shielded()) return monitor(epoch, current);
      const turn = entry?.turn();
      if (!current) {
        // A 401 signs out through the usual session guard. Never fetch or
        // restore a catalogue while the learner is on a paused screen.
        try { await request('/check', {sessionOnly:true}); }
        catch { /* Storage may still be unavailable. */ }
        if (epoch === generation && pulse === timer) monitor(epoch, null);
        return;
      }
      try {
        const access = await verify(current);
        if (epoch !== generation || pulse !== timer) return;
        if (turn !== entry?.turn()) return monitor(epoch, current);
        taskResume?.refresh(access);
        care?.refresh(access);
        monitor(epoch, current);
      } catch (error) {
        if (epoch !== generation || pulse !== timer) return;
        if (turn !== entry?.turn()) return monitor(epoch, current);
        if (care?.waiting(error)) return monitor(epoch, current);
        if (care?.reload(error, visit)) return;
        clear(true, error);
      }
    }, 1200);
  }

  const open = () => visit();
  if (shelf) el('toShelf').onclick = () => {
    if (!book || rehearsal?.defer(() => el('toShelf').click())) return;
    if (origin.quick) return visit({desk:true, route:'return', toShelf:!!origin.fromShelf, ticket:book.ticket});
    if (origin.fromShelf) return visit({route:'return', toShelf:true, ticket:book.ticket,
      query:origin.query, place:origin.place});
    if (desk && book.scope === 'task') return visit({route:'return', ticket:book.ticket, place:origin.place});
    if (origin.route === 'locate') {
      const leave = () => visit(window.SageMarks.returning(origin, book.ticket));
      if (!contexts) return leave();
      // A step already sent consumes the old ticket. Wait for the new ticket
      // without showing its content or replaying any queued steps.
      if (leaving) return;
      leaving = true;
      const epoch = generation;
      return queue.then(() => { if (epoch === generation) leave(); });
    }
    const {query, page, id, place, savedPlace, location} = origin;
    const route = id ? 'saved' : query || location ? 'return' : 'catalog';
    visit({route, ticket:book.ticket, previous:book.passage, query, page, id, place, savedPlace});
  };

  function load(mode, choice) {
    const {route, ticket, passage, id, page} = choice;
    const key = {scope:mode, ticket};
    if (route === 'marks' || route === 'locate') return window.SageMarks.load(request, key, choice);
    if (route === 'saved') return request('/saved', {...key, page});
    if (route === 'review') return request('/review', {...key, passage, id});
    if (route === 'return') return request('/return', choice.toShelf ? {scope:'task', ticket} : key);
    if (desk && route === 'assignment') return request('/study', {...key, choice:choice.choice});
    if (route === 'study') return request('/study', {...key, passage});
    return request((shelf ? '/catalog' : '/study') + '?scope=' + mode);
  }

  async function visit(choice = {}) {
    if (rehearsal && (!rehearsal.active() || rehearsal.defer(() => visit(choice)))) return;
    if (entry) entry.start(choice);
    else if (choice.fromShelf || choice.toShelf) history.replaceState(null, '', choice.fromShelf ? '#task' : '#free');
    clear();
    if (document.hidden && !entry) return;
    const epoch = generation;
    const mode = scope();
    for (const id of ['task', 'free']) el(id).setAttribute('aria-pressed', mode === id);
    try {
      const catalog = shelf && (!choice.route || ['catalog','return'].includes(choice.route));
      if (choice.route === 'catalog') {
        // Only the legacy, unfiltered shelf returns via a fresh GET. A changed
        // session may start over, but cannot carry the former selection.
        try { await verify({scope:mode, ticket:choice.ticket}); }
        catch { choice = {}; }
        if (epoch !== generation) return;
      }
      const data = await load(mode, choice);
      if (epoch !== generation) return;
      if (data.scope !== mode || !['zh', 'en'].includes(data.lang)) throw new Error('Unavailable');
      const assigned = desk && mode === 'task';
      if (catalog && !assigned) {
        const result = await request('/check', {...binding(data), index:true});
        if (epoch !== generation) return;
        if (!result.ok || !result.index) throw new Error('Unavailable');
        data.items = data.items.map(item => ({...item, ...result.index[item.passage]}));
        data.pending = result.pending;
      }
      const access = await verify(data);
      if (epoch !== generation) return;
      if (taskResume && catalog && !assigned) data.taskResume = access.taskResume;
      lang = data.lang;
      if (shelf) window.scrollTo(0, 0);
      if (catalog || choice.route === 'saved' || choice.route === 'marks') {
        if (catalog) care?.prepare(data, access, choice, visit);
        const show = entry && choice.desk ? entry.show : catalog ? (assigned ? desk.show : shelf.show) : choice.route === 'marks' ? shelf.marks : shelf.collection;
        show(data, choice, next => {
          if (epoch === generation) visit(next);
        });
        if (catalog) rehearsal?.shelf(data, choice);
        if (catalog && assigned) entry?.filter(data, choice);
        if (!choice.desk && taskResume && data.taskResume && !choice.place) taskResume.focus();
        if (catalog) care?.ready(choice);
        monitor(epoch, binding(data));
        return;
      }
      if (assigned) desk.validate(data, choice);
      else if (shelf && data.passage !== choice.passage) throw new Error('Wrong passage');
      if (choice.route === 'review' && (data.state.current !== choice.id ||
          data.sentences[choice.position - 1]?.id !== choice.id ||
          !data.state.pages[choice.id]?.saved)) throw new Error('Wrong sentence');
      const wordReview = choice.route === 'locate';
      if (wordReview) {
        window.SageMarks.validate(data, choice);
        contexts?.validate(data, choice);
      }
      origin = choice;
      book = data;
      if (shelf && (notesUI || Object.hasOwn(data, 'paragraphs') || wordReview)) flow = paragraphReader(data);
      render(book);
      if (choice.quick) entry.reading();
      else if (assigned && !choice.fromShelf) desk.reading();
      else if (choice.fromShelf) taskResume.reading();
      else shelf?.reading(choice);
      if (flow) {
        flow.reveal(true);
        if (rehearsal && narrow.matches && choice.route === 'study' && choice.place?.target === 'resume') {
          render(book, 'pick');
        }
      } else if (narrow.matches && book.revision > 0 && (main.classList.contains('long') || choice.id)) {
        main.querySelector('.line[aria-current=true]').scrollIntoView({block:'center'});
      }
      monitor(epoch, assigned && taskReview ? data : binding(data));
    } catch (error) {
      if (epoch === generation) clear(true, error, choice);
    }
  }

  function moveContext(step) {
    if (!book || leaving || rehearsal?.defer(() => moveContext(step))) return;
    const epoch = generation;
    queue = queue.then(async () => {
      if (epoch !== generation || leaving || !book.context) return;
      if (!(step === 1 ? book.context.next : book.context.previous)) return;
      clearTimeout(pulse);
      pulse = null;
      const data = await request('/context', {...binding(book), direction:step});
      if (epoch !== generation) return;
      const choice = contexts.destination(data, book, origin, step);
      await verify(data);
      if (epoch !== generation) return;
      origin = choice;
      book = data;
      if (leaving) return;
      // Read the pane *after* the response. Back may already have closed notes.
      const notes = main.classList.contains('analyzing') && narrow.matches;
      const control = document.activeElement.closest('#contextNav button')?.id;
      flow.destroy();
      main.replaceChildren(...blank.cloneNode(true).children);
      el('study').scrollTop = 0;
      flow = paragraphReader(data);
      render(book);
      shelf.reading(choice);
      flow.reveal(true);
      if (notes) render(book, 'pick');
      else revealWord();
      if (control && !el(control).disabled) el(control).focus({preventScroll:true});
      monitor(epoch, binding(book));
    }).catch(error => {
      if (epoch === generation) clear(true, care && error);
    });
  }

  function change(action, extra = {}) {
    if (!book || leaving || rehearsal?.blocked(action) || taskReview?.locked()) return;
    rehearsal?.begin();
    const issuedTicket = book.ticket;
    const batch = care?.batch();
    const epoch = generation;
    const original = book.state.current;
    const fromNotes = main.classList.contains('analyzing');
    const issued = book.revision;
    queue = queue.then(async () => {
      if (epoch !== generation || book.ticket !== issuedTicket || batch !== care?.batch()) return;
      const {sentences, state, revision} = book;
      let id = original;
      if (action === 'select') {
        const index = sentences.findIndex(row => row.id === state.current);
        // A paragraph jump can focus a line without saving it. Start there
        // once, then apply each queued key to the previous acknowledged move.
        const base = issued === revision ? extra.base ?? index : index;
        id = sentences[extra.index ?? base + extra.delta]?.id;
        if (!id) return;
        // Opening notes on the current line is a preview, including saved reviews.
        if ((notesUI || origin?.route === 'locate') && id === state.current) {
          render(book, 'pick');
          return;
        }
      } else if (state.current !== original) return;
      const event = {...binding(book), id, revision, action};
      if (action === 'mark') event.word = extra.word;
      const next = rehearsal ? await rehearsal.save(event, revision => verify(book, revision), book) : await request('/change', event);
      if (epoch !== generation) return;
      if (next.revision !== revision + 1) throw new Error('Outdated progress');
      if (!rehearsal) await verify(book);
      if (epoch !== generation) return;
      book.revision = next.revision;
      book.state = next.state;
      if (contexts && origin.route === 'locate') {
        book.context = next.context;
        if (book.context) contexts.validate(book, origin);
      }
      if (flow && next.state.current !== id) throw new Error('Wrong sentence');
      // A slow Next must not reopen notes after the student already went back.
      const returned = fromNotes && !main.classList.contains('analyzing');
      const selection = extra.index === undefined ? 'step' : 'pick';
      render(book, action === 'select' && !returned && selection);
      if (flow && returned) flow.reveal(true);
      if (!flow && action === 'select' && narrow.matches) el('study').scrollIntoView();
    }).catch(error => {
      if (epoch === generation) clear(true, care && error);
    }).finally(() => { if (epoch === generation) rehearsal?.finish(); });
  }

  const actions = {bookmark:'saved', translate:'translation', explain:'analysis', clear:'clear'};
  main.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!book || !button) return;
    const {word, index} = button.dataset;
    const id = button.id;
    if (care && event.detail > 1 && (word !== undefined || actions[id])) return;
    if (word !== undefined) change('mark', {word:Number(word)});
    else if (index !== undefined) change('select', {index:Number(index)});
    else if (id === 'prev' || id === 'next') change('select', {delta:id === 'next' ? 1 : -1});
    else if (id === 'back') {
      const line = main.querySelector('.line[aria-current=true]');
      line.focus({preventScroll:true});
      line.scrollIntoView({block:'center'});
    }
    else if (actions[id]) change(actions[id]);
  });
  document.addEventListener('keydown', event => {
    if (shelf && event.key === 'Escape' && !event.isComposing && shelf.back()) {
      event.preventDefault();
      return;
    }
    if (taskReview?.locked() || !book || !['ArrowDown','ArrowUp'].includes(event.key) ||
      event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    const delta = event.key === 'ArrowDown' ? 1 : -1;
    const line = flow && event.target.closest('.line');
    change('select', line ? {base:Number(line.dataset.index), delta} : {delta});
  });
  for (const mode of ['free', 'task']) {
    el(mode).onclick = () => {
      if (origin?.fromShelf && !origin.quick && mode === 'free') return el('toShelf').click();
      if ((book?.scope === mode && !origin?.fromShelf) || rehearsal?.defer(() => el(mode).click())) return;
      history.replaceState(null, '', '#' + mode);
      open();
    };
  }
  el('retry').onclick = open;
  addEventListener('resize', () => {
    if (flow) flow.resize();
    else revealLine();
    if (origin?.route === 'locate') revealWord();
  });
  addEventListener('hashchange', event => {
    // A released task back step may already have restored the new mode.
    if (!entry && (!taskReview || event.newURL === location.href)) open();
  });
  if ((el('taskDesk') && !desk) || (el('taskReview') && !taskReview)) return;
  if (el('taskResume') && !taskResume) return;
  if (el('record-care') && !care) return;
  if (el('desk') && !entry) return;
  entry?.mount(visit, clear);
  if (rehearsal) return rehearsal.mount(visit, clear);
  if (el('signIn')) return;
  addEventListener('pagehide', () => clear());
  addEventListener('pageshow', event => { if (event.persisted && !document.hidden) open(); });
  document.addEventListener('visibilitychange', () => document.hidden ? clear() : open());
  open();
})();
