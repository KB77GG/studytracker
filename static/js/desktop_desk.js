// Presentation only. The server snapshot and PracticeDeskV2 own eligibility and order.
(() => {
  'use strict';
  function counts(tasks, today) {
    const dated = tasks.filter(t => today && t.date === today);
    const unique = new Map(dated.map(t => [t.id, t]));
    return {total: unique.size, done: [...unique.values()].filter(t => t.status === 'done').length};
  }

  function progress(tasks, today) {
    const {done, total} = counts(tasks, today);
    if (!total) return tasks.length ? '<span class="day-count">今日无任务</span>' : '';
    return `<span class="day-count">今日完成 <b>${done} / ${total}</b>
      <progress aria-label="今日任务完成进度" value="${done}" max="${total}"></progress></span>`;
  }

  function rest(tasks, today) {
    const {done, total} = counts(tasks, today);
    const label = total && done === total ? '今日任务已完成' :
      total ? '桌面端暂无可开始的练习' : '今天没有新任务';
    return `<section class="continue sp-hero empty"><div><h2 id="heroTitle">${label}</h2></div></section>`;
  }

  function meta(t, today, material) {
    return [t.source_label || t.category, material, t.date !== today && t.date, t.note].filter(Boolean).join(' · ');
  }

  function task({t, assignment, name, badge, today, html, icon, mark, material}) {
    const kind = t.desktop_reading || /阅读/.test(t.category) ? 'BookOpen'
      : t.desktop_listening || /听/.test(t.category) ? 'Headphones'
      : t.category === '词汇' ? 'BookText' : 'Layers';
    const done = t.status === 'done';
    const state = t.status === 'submitted' ? '已提交，待批改' : done ? '已完成' : t.desktop_audio_required ? '需在其他端听音'
      : t.can_start ? '桌面端暂不支持' : t.availability_label || t.status_label || '暂不可用';
    // The paper is already part of most titles, so name it only when it is missing there.
    const paper = material && !name.replace(/[\s·]/g, '').includes(material.replace(/\s/g, '')) ? material : '';
    const details = [t.draft && !done && assignment && (t.draft.unconfirmed ? '上次交卷待核对' : `已答 ${t.draft.count} / ${t.draft.total}`),
      meta(t, today, paper), mark].filter(Boolean).join(' · ');
    const tag = assignment ? 'a' : 'div';
    return `<${tag} class="practice-task task" data-task-id="${html(t.id)}" data-status="${html(t.status)}"
        ${assignment ? 'href="' + assignment + '"' : 'role="group"'}>
      <i>${icon(kind)}</i><span class="tt"><b title="${html(name)}">${html(name)}</b>
      <small title="${html(details)}">${html(details)}</small></span>
      <span class="badge${done ? ' done' : ''}">${done ? icon('Check') : ''}${html(assignment ? badge : state)}${assignment ? icon('ChevronRight') : ''}</span></${tag}>`;
  }

  function schedule(mocks, hasTask, html, icon) {
    let primary = !hasTask;
    const rows = mocks.filter(m => Number.isSafeInteger(m.id) && m.id > 0).map(m => {
      const finished = m.desktop_exam === 'finished';
      const started = m.desktop_started === true;
      const status = finished ? '听读双科 · 已交卷'
        : m.desktop_exam === 'listening' ? (started ? '听力 · 进行中' : '听力 · 待检查')
        : m.desktop_exam === 'reading' ? (started ? '阅读 · 进行中' : '准备阅读') : '';
      const title = html(m.exam_name || '雅思听读模考');
      const text = `<i>${icon(finished ? 'Check' : 'Monitor')}</i><span class="tt"><b title="${title}">${title}</b>
        <small>${status || (m.desktop_exam === 'stopped' ? '老师已暂停本场模考' : '桌面端仅支持有效的雅思听读双科场次')}</small></span>`;
      if (!status) return `<div class="task">${text}</div>`;
      const resume = !finished && (started || m.desktop_exam === 'reading');
      const action = finished ? '查看成绩' : resume ? '继续模考' : '考前检查';
      const emphasis = primary && !finished ? ' main-action' : '';
      if (emphasis) primary = false;
      return `<a class="task" href="/practice/desktop/exams/${m.id}"${resume ? ' data-resume-exam' : ''}>${text}
        <span class="exam-action${emphasis}">${action}${icon('ArrowRight')}</span></a>`;
    }).join('');
    return rows ? `<section id="examSchedule"><div class="section-h"><h2>模考安排</h2></div>${rows}</section>` : '';
  }

  window.DesktopDesk = {schedule, progress, meta, task, rest};
})();
