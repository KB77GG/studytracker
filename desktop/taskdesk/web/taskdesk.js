(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const desk = el('taskDesk'), list = el('taskList');
  const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
  const span = (name, text) => {
    const item = document.createElement('span');
    item.className = name;
    item.textContent = text;
    return item;
  };

  function clear() {
    desk.hidden = true;
    list.replaceChildren();
    for (const id of ['taskHeading','taskGuide','taskNotice']) el(id).textContent = '';
  }

  function unavailable() {
    el('message').textContent = t('任务有变动或暂时无法读取，请重新打开任务列表。',
      'An assignment changed or is unavailable. Reopen your list.');
  }

  function row(item, ticket, open) {
    const {title, alias, round, total, position, choice} = item;
    if (!title || !alias || typeof choice !== 'string' || !choice || !Number.isInteger(round) ||
        round < 1 || !Number.isInteger(total) || total < 1 || !Number.isInteger(position) ||
        position < 0 || position > total) throw new Error('Incomplete assignment');
    const button = document.createElement('button');
    button.className = 'taskRow';
    const copy = span('taskCopy', '');
    const order = item.repeated ? t('第 ' + round + ' 次布置',
      round === 1 ? '1st assignment of this text' : '2nd assignment of this text') : t('任务精读', 'Assigned reading');
    const roundLabel = span('taskRound', order);
    if (round > 1) roundLabel.classList.add('repeat');
    const name = span('taskTitle', title);
    name.lang = 'en';
    const meta = span('taskMeta', '');
    if (item.repeated) meta.append(roundLabel);
    if (document.documentElement.lang !== 'en') meta.append(span('taskAlias', alias));
    if (meta.childElementCount) copy.append(meta);
    copy.append(name);
    const progress = position ?
      t('读到第 ' + position + ' / ' + total + ' 句', 'Sentence ' + position + ' of ' + total) :
      t('未开始 · 共 ' + total + ' 句', 'New · ' + total + ' sentences');
    const status = span('taskProgress', progress);
    if (position) status.classList.add('started');
    const arrow = span('arrow', '→');
    arrow.setAttribute('aria-hidden', 'true');
    button.append(copy, status, arrow);
    button.onclick = () => open({route:'assignment', ticket, choice, location:order, position, total,
      place:window.SageShelf.viewport(button)});
    return button;
  }

  function show({lang, items, ticket, retained, selected, unavailable}, origin, open) {
    const target = items.findIndex(item => item.choice === selected);
    if (new Set(items.map(item => item.choice)).size !== items.length ||
        (origin.route === 'return' ? target < 0 : selected !== null)) throw new Error('Missing assignment');
    document.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN';
    window.SageRetain.setting(retained);
    window.SageRetain.footer();
    el('notice').textContent = t('任务精读 · 不提交任务', 'No assignments are submitted');
    el('taskHeading').textContent = t('我的精读任务', 'My reading assignments');
    el('taskGuide').textContent = t('点篇名接着读。同一篇每次布置的进度分开保存。',
      'Choose a title to read. Each assignment keeps its own place.');
    el('taskNotice').textContent = !items.length ?
      t('目前没有可读的任务。可切换到自由阅读。', 'No assignments available. You can switch to Free reading.') :
      unavailable ? t('部分任务已撤回或暂不可读。', 'Some assignments were withdrawn or are unavailable.') : '';
    list.replaceChildren(...items.map(item => row(item, ticket, open)));
    el('gate').hidden = true;
    desk.hidden = document.querySelector('footer').hidden = false;
    if (target >= 0) {
      const button = list.children[target];
      button.classList.add('returned');
      window.SageShelf.restore(button, origin.place);
    } else (list.firstElementChild || el('free')).focus({preventScroll:true});
  }

  list.onkeydown = event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const button = event.target;
    const next = {Home:list.firstElementChild, End:list.lastElementChild,
      ArrowUp:button.previousElementSibling, ArrowDown:button.nextElementSibling};
    if (!Object.hasOwn(next, event.key)) return;
    event.preventDefault();
    next[event.key]?.focus();
  };

  function validate(book, origin) {
    const cursor = Math.max(1, origin.position) - 1;
    if (!origin.choice || origin.choice !== book.choice || !book.passage ||
        origin.total !== book.sentences.length || book.sentences[cursor]?.id !== book.state.current ||
        (book.revision > 0) !== (origin.position > 0)) throw new Error('Assignment changed');
  }

  function reading() {
    el('toShelf').textContent = t('← 回任务', '← Tasks');
    el('toShelf').hidden = false;
  }

  window.SageTaskdesk = {clear, unavailable, show, validate, reading};
})();
