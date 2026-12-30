(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
  const span = (name, text) => {
    const node = document.createElement('span');
    node.className = name;
    node.textContent = text;
    return node;
  };
  // The shelf replaces its children on every visit. Never keep a reference
  // to a previous student's button, search, or choice outside that subtree.
  const updates = new WeakMap();

  function attach({ticket, taskResume}, remember, open, button = el('taskResume')) {
    const onDesk = button.id === 'deskTaskResume';
    const free = el('resume').querySelector('small') || el('startReading').querySelector('small');
    const original = free?.textContent;
    let shown;
    function draw(item) {
      if (!item || typeof item.title !== 'string' || !item.title.trim() ||
          typeof item.choice !== 'string' || !item.choice ||
          ![item.round, item.position, item.total].every(n => Number.isSafeInteger(n) && n > 0) ||
          item.position > item.total) {
        const focused = document.activeElement === button;
        if (free) free.textContent = original;
        shown = button.onclick = null;
        button.hidden = true;
        button.replaceChildren();
        if (focused) el(onDesk ? 'deskTasks' : 'search').focus({preventScroll:true});
        return;
      }
      const {choice, round, position, total, title} = item;
      if (shown === choice) return;
      shown = choice;
      if (free) {
        const [action, place] = original.split('·').map(part => part.trim());
        const label = t(action.replace('阅读','自由阅读'), 'Free reading · ' + action.replace('Start reading','Start'));
        free.replaceChildren(span('freeResumeAction', label), ' ', span('freeResumePosition', place));
      }
      // The optional desk labels the supplied ordinal even for a sole
      // assignment. It need not know if there is another one.
      const showRound = window.SageDeskEntry || item.repeated !== false;
      const order = !showRound ? t('任务精读', 'Assigned reading') :
        t('同篇第 ' + round + ' 次布置', 'Assignment ' + round + ' for this text');
      const progress = t('读到第 ' + position + ' / ' + total + ' 句', 'Sentence ' + position + ' of ' + total);
      const copy = span('taskResumeCopy', '');
      const head = span('taskResumeHead', t('续读任务', 'Resume assignment'));
      head.append(span('taskResumePosition', progress));
      const name = span('taskResumeTitle', title);
      name.lang = 'en';
      copy.append(head, name);
      if (showRound) copy.append(span('taskResumeRound', order));
      const arrow = span('arrow', '→');
      arrow.setAttribute('aria-hidden','true');
      button.replaceChildren(copy, arrow);
      button.hidden = false;
      button.onclick = () => open({route:'assignment', fromShelf:true, ticket, choice, position, total,
        location:order, query:el('search').value, place:remember('taskResume', button)});
    }
    updates.set(button, draw);
    draw(taskResume);
  }

  function refresh(access) {
    updates.get(el('taskResume'))?.(access.taskResume);
    if (window.SageDeskEntry) updates.get(el('deskTaskResume'))?.(access.taskResume);
  }

  function reading() {
    const button = el('toShelf');
    button.hidden = false;
    button.textContent = t('← 回书架', '← Bookshelf');
    button.focus({preventScroll:true});
  }

  window.SageTaskResume = {attach, refresh, reading, focus:() => el('taskResume').focus({preventScroll:true})};
})();
