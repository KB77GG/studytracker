'use strict';
// Render one snapshot of the existing desk. No additional requests or saved state.
window.PracticeDeskV2 = function ({tasks, recent, history, today, selection, track, html, icon, symbol, heading, part, readOnly = false, desktopWords = false, records = recent}) {
  const desk = readOnly && window.DesktopDesk;
  const {next, current, available, running, free} = selection;
  const draft = next?.draft;
  const library = readOnly ? '' : document.querySelector('[data-route="library"]').getAttribute('href');
  const nav = link => readOnly ? '' : link;
  const href = next ? track(next.url) : library;
  const title = draft?.title || next?.title || (next ? heading(next) || next.material : '没有进行中的练习');
  const continuing = draft || next?.status === 'in_progress';
  const label = readOnly ? (running ? '模考进行中' : '今日练习') : running ? '继续模考' : continuing ? '继续练习' : next ? '今日练习' : '继续练习';
  const answered = d => d.unconfirmed ? '上次交卷待核对' : '已答 ' + d.count + ' / ' + d.total;
  const count = draft && answered(draft);
  const percent = draft && (100 * draft.count / draft.total) + '%';
  const join = (...fields) => fields.filter(Boolean).join(' · ');
  // Word tasks have no kind. On the desk their source label is not a subject.
  const verb = item => desk && item.desktop_words ? '单词' : subject(item);
  const subject = item => item.kind === 'reading' ? '阅读' : item.kind === 'listening' ? '听力' : item.source_label;
  const itemIcon = item => icon(symbol(item.kind === 'intensive' || item.category?.includes('听') ? 'listening' : item.kind));
  const meta = item => join(subject(item), item.scope && part(item.kind, item.scope), item.date);
  const action = running ? '继续模考' : !next ? '去题库' : continuing ? '继续' : '开始';

  // A review always names the receipt it belongs to.
  const openable = (t, paper) => t.status === 'done'
    ? Number.isSafeInteger(paper.attempt) && paper.attempt > 0 : t.can_start;
  function assignmentLink(t) {
    if (readOnly && desktopWords && t?.desktop_words === true && !t.desktop_reading && !t.desktop_listening &&
        t.category === '词汇' && Number.isSafeInteger(t.id) && t.id > 0 && t.id < 1e15 &&
        (t.can_start || t.status === 'done')) return '/practice/desktop/words/tasks/' + t.id;
    if (readOnly && t?.desktop_listening && !t.desktop_reading) {
      const {material, scope} = t.desktop_listening;
      if (!Number.isSafeInteger(t.id) || t.id < 1 || t.id >= 1e15 || typeof material !== 'string' ||
          !/^(?:ielts[1-9][0-9]?_test[1-4]|ielts12_test[5-8])$/.test(material) ||
          ![1,2,3,4].includes(scope) || !openable(t, t.desktop_listening)) return '';
      return '/practice/desktop/listening/' + t.id + '/' + material + '/' + scope;
    }
    const paper = t?.desktop_reading;
    if (!readOnly || !paper || !Number.isSafeInteger(t.id) || t.id < 1 ||
        !/^ielts[1-9][0-9]?_test[1-4]_reading$/.test(paper.material) ||
        ![1, 2, 3].includes(paper.scope) || !openable(t, paper)) return '';
    return '/practice/desktop/reading/' + t.id + '/' + paper.material + '/' + paper.scope;
  }

  function bar() {
    if (!draft.total) return '';
    return `<div class="bar" role="progressbar" aria-label="答题进度" aria-valuemin="0"
      aria-valuemax="${draft.total}" aria-valuenow="${draft.count}" style="--p:${percent}"><i></i></div>`;
  }

  function renderCard() {
    const card = document.getElementById('pcard');
    const ring = document.getElementById('pring');
    const name = join(action, next && title, count);
    card.hidden = false;
    card.innerHTML = `<div class="pc-k">${label}${draft ? `<span>${draft.count}/${draft.total}</span>` : ''}</div>
      <p class="pc-t" title="${html(title)}">${next ? html(title) : '暂无进行中的练习'}</p>
      ${draft ? bar() : ''}
      <div class="pc-m">${count || ''}${nav(`<a id="pcGo" class="sp-btn sm ${next ? 'primary' : ''}"
        href="${href}" aria-label="${html(name)}">${action}</a>`)}</div>`;
    ring.hidden = readOnly || !draft;
    if (!readOnly && draft) {
      ring.setAttribute('href', card.querySelector('a').getAttribute('href'));
      ring.setAttribute('aria-label', name);
      ring.style.setProperty('--p', percent);
      ring.innerHTML = `<span>${draft.count}</span>`;
    }
  }

  function renderRecent() {
    const rows = [...available, ...free].filter(t => t.draft).map(t => ({
      item: t, time: Number(t.draft.updated) || 0,
      text: join(subject(t), answered(t.draft))
    }));
    // History includes intensive listening. Its naive submission times are UTC.
    for (const item of history.length ? history : recent) {
      if (!readOnly && (!item.url || item.url === '#')) continue;
      const stamp = item.submitted_at;
      const utc = stamp && !/Z|[+-]\d\d:\d\d$/.test(stamp) ? stamp + 'Z' : stamp;
      rows.push({item, time: Date.parse(utc || item.date + 'T00:00:00+08:00') || 0,
        text: join(subject(item), item.date)});
    }
    document.getElementById('recent').innerHTML = rows.sort((a,b) => b.time - a.time)
      .slice(0, 2).map(({item, text}) => {
        const name = item.draft?.title || item.title || heading(item) || item.material;
        const row = readOnly ? 'div' : 'a';
        const attrs = readOnly ? 'class="recent-entry"' : `href="${track(item.url)}"`;
        return `<${row} ${attrs} title="${html(join(name, text))}">${itemIcon(item)}
          <b>${html(name)}</b><small>${html(text)}</small></${row}>`;
      }).join('') || '<p>还没有学习记录</p>';
  }

  function hero() {
    if (desk && !assignmentLink(next)) return '';

    let description = readOnly ? '今天的任务和最近的学习记录会显示在这里。' : '从今日任务或题库开始新的一篇。';
    if (next) {
      const source = heading(next);
      description = html(join(source && source !== title ? source : subject(next),
        next.scope && part(next.kind, next.scope), draft && !next.id && '自主练习'));
      if (next.date && next.date !== today)
        description += ` <span class="meta-date">${description ? '· ' : ''}${html(next.date)}</span>`;
    }
    let button = !next ? action : continuing || running ? label : '开始练习';
    // The paper restores the saved question. A scoped paper need not start with question 1.
    if (draft && draft.count === draft.total) button = '检查答案';
    else if (draft && /^[1-9]\d*$/.test(draft.number)) button = '继续第 ' + draft.number + ' 题';
    return `<section class="continue sp-hero${next ? '' : ' empty'}" aria-labelledby="heroTitle">
      <div><p class="kicker">${running ? icon('Monitor') : next ? itemIcon(next) : icon('BookOpen')}${desk ? continuing ? '继续练习' : '当前练习' : label}</p>
      <h2 id="heroTitle"${desk ? ` title="${html(title)}"` : ''}>${html(title)}</h2><p class="meta">${description}</p>
      ${draft ? `<div class="sp-meter">${bar()}<span id="heroCount">${count}</span></div>` : ''}
      ${readOnly ? assignmentLink(next)
        ? `<div class="actions"><a class="sp-btn primary" id="heroGo" data-task-id="${html(next.id)}" href="${assignmentLink(next)}">${(continuing ? '继续' : '开始') + html(verb(next))}${icon('ArrowRight')}</a></div>`
        : '<p class="meta">可在这里完成单篇剑雅阅读和单节听力，交卷后回看原文和解析。</p>' : `<div class="actions"><a class="sp-btn primary" id="heroGo" href="${href}">${button}${icon('ArrowRight')}</a>
      ${next ? `<a class="sp-btn quiet" href="${library}">查看题库</a>` : ''}</div>`}</div>
      ${draft && !desk ? progressSummary() : ''}</section>`;
  }

  // Counts only. The draft doesn't contain a mapping from question IDs to printed numbers.
  function progressSummary() {
    const {total, count} = draft;
    const columns = Math.ceil(total / Math.ceil(total / 15));
    const blocks = total <= 50 ? `<div class="blocks${total > 20 ? ' dense' : ''}" style="--cols:${columns}" aria-hidden="true">
      ${'<i class="filled"></i>'.repeat(count)}${'<i></i>'.repeat(total - count)}</div>` : '';
    return `<figure class="qmap">${blocks}
      <figcaption>已答 ${count} · 未答 ${total - count}</figcaption></figure>`;
  }

  function assignmentBadge(t, active) {
    const paper = t.desktop_listening || t.desktop_reading;
    if (t.status !== 'done') {
      return (active || t.status === 'in_progress' ? '继续' : '开始') + verb(t);
    }
    if (t.desktop_words) return '查看学习回执';
    const score = paper.correct + '/' + paper.total;
    if (t.desktop_listening) return '得分 ' + score + (paper.score_only ? ' · 查看回执' : ' · 听力复盘');
    return '答对 ' + score + (paper.score_only ? ' · 查看回执' : ' · 精读复盘');
  }

  const taskName = t => t.title || heading(t) || t.category;

  function taskRow(t, mark = '', material = '') {
    const done = t.status === 'done';
    const link = (t.can_start || done) && (readOnly || (t.url && track(t.url)));
    const active = link && !done && t.draft;
    const state = done ? 'done' : active ? 'active' : !link ? 'locked' : '';
    const status = done ? '已完成' : active ? '进行中 ' + active.count + '/' + active.total
      : link && t.status === 'pending' ? '待开始' : !readOnly && !t.url && t.can_start ? '材料暂不可用'
      : t.status_label || (link && t.status === 'in_progress' ? '进行中' : t.availability_label || '暂不可用');
    const name = taskName(t);
    const sub = join(t.source_label || subject(t), t.date, t.note);
    const assignment = assignmentLink(t);
    const badge = assignment ? assignmentBadge(t, active)
      : readOnly && t.desktop_audio_required ? '需在其他端听音' : status;
    if (desk) return desk.task({t, assignment, name, badge, today, html, icon, mark, material});
    const tag = assignment || (link && !readOnly) ? 'a' : 'div';
    return `<${tag} class="practice-task task" data-task-id="${html(t.id)}" data-status="${html(t.status)}"
        ${assignment ? 'href="' + assignment + '"' : readOnly ? 'role="group"' : link ? 'href="' + link + '"' : 'aria-disabled="true" role="group"'}>
      <i>${itemIcon(t)}</i><span class="tt"><b title="${html(name)}">${html(name)}</b>
      <small title="${html(sub)}">${html(sub)}</small></span>
      <span class="badge ${state}">${done ? icon('Check') : !link ? icon('Clock') : ''}${html(badge)}</span></${tag}>`;
  }

  function reviewRow(r) {
    const name = r.title || heading(r) || r.material;
    const row = readOnly ? 'div' : 'a';
    return `<${row} class="task review-row" ${nav(`href="${track(r.url)}"`)}><i>${itemIcon(r)}</i>
      <span class="tt"><b title="${html(name)}">${html(name)}</b><small>${html(meta(r))}</small>
      <span class="badges">${r.wrong ? `<span class="badge wrong">${icon('X')}答错 ${html(r.wrong)}</span>` : ''}
      <span class="badge">答对 ${html(r.correct)} / ${html(r.total)}</span></span></span></${row}>`;
  }

  let board;
  function home(mocks = []) {
    const shown = [...new Set([current, ...available, ...tasks.filter(t => t.date === today)].filter(Boolean))];
    const completed = tasks.filter(t => t.status === 'done');
    const pending = recent.filter(r => (readOnly || r.url) && (r.wrong > 0 || r.correct < r.total));
    board = desk && window.DesktopTasks?.create({tasks, shown, records, today, taskRow, reviewRow, html, icon,
      helpers: {link: assignmentLink, name: taskName, meta: t => desk.meta(t, today)}});
    const schedule = desk ? desk.schedule(mocks, !!assignmentLink(next), html, icon) : '';
    const lead = hero() || (desk && !schedule ? desk.rest(tasks, today) : '');
    return schedule + lead + `<div class="home-grid">
      <section id="practiceAssignedTasks" aria-labelledby="tasksTitle">
        <div class="section-h"><h2 id="tasksTitle">${desk ? '任务清单' : '今日任务'}</h2>${desk ? desk.progress(tasks,today) : ''}${nav(`<a href="#tasks">查看全部${icon('ChevronRight')}</a>`)}</div>
        ${board ? board.tasks() : (readOnly ? shown : shown.slice(0, 6)).map(taskRow).join('') || `<div class="empty-state" id="tasksEmpty"><b>${desk ? '暂无待办任务' : '今天没有待办任务'}</b>
          ${nav(`<a class="sp-btn sm" href="${library}">打开题库</a>`)}</div>`}</section>
      <section${board ? ' id="deskReviews"' : ''} aria-labelledby="reviewTitle">
        <div class="section-h"><h2 id="reviewTitle">待复盘</h2>${readOnly && desktopWords
          ? '<a id="dailyWords" href="/practice/desktop/words/review">今日错词复习' + icon('ArrowRight') + '</a>' : ''}${nav(`<a href="#review">去复盘${icon('ArrowRight')}</a>`)}</div>
        ${board ? board.reviews() : pending.slice(0, 3).map(reviewRow).join('') || '<div class="empty-state"><b>暂无待复盘记录</b></div>'}</section>
      </div>${!board && completed.length ? `<details id="practiceHistory"><summary>已完成任务</summary>
        <div id="practiceHistoryTasks">${completed.map(taskRow).join('')}</div></details>` : ''}`;
  }

  if (!desk) renderCard();
  renderRecent();
  return {home, mount: (root, owner) => board?.mount(root, {owner})};
};
