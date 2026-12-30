// The desk supplies the current, authorized assignments and their links. The archive
// is optional, may be truncated and can contain older rounds of the same assignment.
(() => {
  'use strict';
  const subjects = [
    ['listening', '听力', '得分'], ['reading', '阅读', '答对'], ['words', '单词', '首答']
  ];
  const positive = n => Number.isSafeInteger(n) && n > 0;
  function score(value, kind) {
    const {correct, total} = value || {};
    if (!positive(total) || !Number.isFinite(correct) || correct < 0 || correct > total ||
        (kind !== 'listening' && !Number.isInteger(correct))) return null;
    return {correct, total};
  }

  // Exact repeats count once. Conflicting task revisions or a receipt claimed by
  // two different assignments cannot be disambiguated by title, date or list order.
  function conflicts(tasks) {
    const seen = new Map(), claims = new Map(), bad = new Set();
    for (const t of tasks) {
      const paper = t.desktop_reading || t.desktop_listening;
      const fields = [t.status, t.category, !!t.desktop_reading, !!t.desktop_listening, t.desktop_words,
        paper?.material, paper?.scope, paper?.attempt, paper?.score_only,
        paper?.correct, paper?.total, t.desktop_word_score?.correct, t.desktop_word_score?.total];
      if (seen.has(t.id) && seen.get(t.id).some((v, i) => v !== fields[i])) bad.add(t.id);
      seen.set(t.id, fields);
      if (!positive(paper?.attempt)) continue;
      if (claims.has(paper.attempt) && claims.get(paper.attempt) !== t.id) {
        bad.add(t.id);
        bad.add(claims.get(paper.attempt));
      }
      claims.set(paper.attempt, t.id);
    }
    return {bad, claims};
  }

  function collect(tasks, list, records, offline) {
    const {bad, claims} = conflicts(tasks);
    const archive = new Map();
    for (const r of records) {
      if (!positive(r?.id)) continue;
      const old = archive.get(r.id);
      if (!archive.has(r.id)) archive.set(r.id, r);
      else if (old && ['task','kind','material','scope','correct','total','wrong'].some(k => old[k] !== r[k]))
        archive.set(r.id, null);
    }

    const entries = [], daily = [];
    for (const row of list) {
      const {id, t, link, state} = row;
      if (!positive(id) || id >= 1e15 || bad.has(id) || !link) continue;
      const paper = t.desktop_reading || t.desktop_listening;
      if (t.desktop_words === true && !paper && t.category === '词汇') {
        // A due batch is independent of the task, including before the first hand-in.
        if (offline && t.desktop_daily_score) daily.push(score(t.desktop_daily_score, 'words'));
        if (state === 'done') entries.push({row, kind: 'words', points: score(t.desktop_word_score, 'words')});
        continue;
      }
      if (state !== 'done' || !paper || t.desktop_words || (t.desktop_reading && t.desktop_listening) ||
          !positive(paper.attempt) || typeof paper.material !== 'string' ||
          (paper.score_only !== undefined && typeof paper.score_only !== 'boolean')) continue;
      const kind = t.desktop_reading ? 'reading' : 'listening';
      const points = score(paper, kind);
      if (!points) continue;
      const r = archive.get(paper.attempt);
      const exact = r && r.task === id && r.kind === kind && r.material === paper.material &&
        r.scope === paper.scope && r.correct === points.correct && r.total === points.total;
      // A listening selection may carry partial credit. Missing points are never a wrong count.
      const wrong = exact && kind === 'reading' && positive(r.wrong) &&
        r.wrong <= points.total - points.correct ? r.wrong : 0;
      entries.push({row, kind, paper, points, wrong});
    }
    const loose = [];
    for (const r of archive.values()) {
      if (!r || claims.has(r.id) || !['reading','listening'].includes(r.kind) ||
          !score(r, r.kind) || r.correct === r.total) continue;
      loose.push(r);
      if (loose.length === 3) break;
    }
    return {entries, loose, daily: daily.length === 1 ? daily[0] : null};
  }

  function create({tasks, list, records, today, html, reviewLabel, fold, offline}) {
    const {entries, loose, daily} = collect(tasks, list, records, offline);
    const names = new Map();
    const needs = e => e.points && e.points.correct < e.points.total;
    const count = entries.filter(needs).length;
    const scored = entries.filter(e => e.points);
    for (const {row} of entries) {
      const name = fold(row.name);
      names.set(name, (names.get(name) || 0) + 1);
    }
    const fraction = s => s.correct + ' / ' + s.total;
    const labels = kind => subjects.find(([key]) => key === kind);
    function column([kind, label, unit]) {
      const group = scored.filter(e => e.kind === kind);
      const total = group.reduce((n, e) => n + e.points.total, 0);
      const correct = group.reduce((n, e) => n + e.points.correct, 0);
      const value = positive(total)
        ? `<strong>${Number.isInteger(correct) ? correct : Number(correct.toPrecision(15))}</strong> / ${total}`
        : '<span aria-label="暂无成绩">—</span>';
      return `<div data-record-subject="${kind}"><dt>${label}${unit}</dt><dd>${value}</dd></div>`;
    }

    function entry(e) {
      const {row, points, kind, wrong} = e, {t, name} = row;
      const [, label, unit] = labels(kind);
      const mark = names.get(fold(name)) > 1 ? '作业 #' + row.id : row.mark;
      const meta = [label, mark, t.date === today ? '今天' : t.date].filter(Boolean).join(' · ');
      const result = points ? unit + ' ' + fraction(points) : '成绩见回执';
      const detail = wrong ? '答错 ' + wrong : points && !needs(e) ? '满分' : '';
      const action = kind === 'words' ? '查看学习回执' : reviewLabel(e);
      return `<a class="task review-row" data-task-id="${row.id}" href="${html(row.link)}"
          data-record-state="${needs(e) ? 'review' : 'done'}">
        <span class="record-meta" title="${html(meta)}">${html(meta)}</span>
        <b title="${html(name)}">${html(name)}</b>
        <span class="record-result">${result}${detail ? ' · ' + detail : ''}</span>
        <span class="review-go">${action}</span></a>`;
    }

    function other(r) {
      const [, label, unit] = labels(r.kind);
      const title = r.title || r.material || label;
      return `<div class="task review-row"><span class="record-meta">${html([label, r.date].filter(Boolean).join(' · '))}</span>
        <b title="${html(title)}">${html(title)}</b><span class="record-result">${unit} ${fraction(r)}</span></div>`;
    }

    function render() {
      const more = entries.slice(3);
      const summary = !scored.length ? '暂无作业成绩' : count ? '清单内已计分作业' : '清单内已计分作业均满分';
      return `<div id="recordBook">
        <h3>成绩总览<small>${summary}</small></h3>
        <dl class="record-scores">${subjects.map(column).join('')}</dl>
        ${daily ? `<p id="dailyScore">今日复习 · 首答 ${fraction(daily)} <small>不计入作业</small></p>` : ''}
        ${entries.length ? `<div class="record-filters" role="group" aria-label="筛选作业记录">
          <button type="button" data-record-filter="all" aria-pressed="true">全部 <small>${entries.length}</small></button>
          <button type="button" data-record-filter="review" aria-pressed="false">需复盘 <small>${count}</small></button>
        </div>
        ${count ? '' : `<p id="recordEmpty" role="status" hidden>${scored.length ? '已计分作业全部满分。' : '暂无可复盘的成绩。'}切回「全部」可查看记录。</p>`}
        ${entries.slice(0, 3).map(entry).join('')}
        ${more.length ? `<details id="moreReviews"><summary>更多学习记录 <small>${more.length} 项</small></summary>${more.map(entry).join('')}</details>` : ''}`
        : '<p id="recordEmpty">完成作业后，可在这里回看。</p>'}
        ${loose.length ? `<div id="recordOther"><h3>其他练习记录 <small>仅供查看</small></h3>${loose.map(other).join('')}</div>` : ''}
      </div>`;
    }

    let filter = 'all';
    function mount(root, saved) {
      const book = root.querySelector('#recordBook');
      if (!book || !entries.length) return;
      const buttons = book.querySelectorAll('[data-record-filter]');
      const rows = book.querySelectorAll('[data-record-state]');
      const more = book.querySelector('#moreReviews');
      let expanded = false;
      function apply(next) {
        if (next === filter) return;
        filter = next;
        const review = next === 'review';
        for (const button of buttons)
          button.setAttribute('aria-pressed', String(button.dataset.recordFilter === next));
        for (const row of rows) row.hidden = review && row.dataset.recordState !== 'review';
        if (more) {
          if (review) expanded = more.open;
          more.open = review || expanded;
          more.querySelector('summary').hidden = review;
          more.hidden = review && !more.querySelector('[data-record-state="review"]');
        }
        if (!count) book.querySelector('#recordEmpty').hidden = !review;
        const other = book.querySelector('#recordOther');
        if (other) other.hidden = review;
      }
      for (const button of buttons) button.addEventListener('click', () => apply(button.dataset.recordFilter));
      if (saved?.recordFilter === 'review') apply('review');
    }
    return {render, mount, filter: () => filter};
  }

  window.DesktopRecords = {create};
})();
