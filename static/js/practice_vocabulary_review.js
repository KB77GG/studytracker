(function (root) {
  'use strict';
  // Independent review uses the shared question, feedback and recovery flow.
  // Only its summary, completion screen and explicit batch actions differ.
  const D = root.PracticeVocabularyDetails;
  const { el, button } = D;
  const HOME = 'review_home', DONE = 'review_done';
  function validSummary(data) {
    const summary = data.summary || {};
    const count = summary.review_due_count ?? summary.due_count;
    return Number.isInteger(count) && count >= 0;
  }
  function due(data) {
    const summary = data.summary || {};
    return Math.max(0, Number(summary.review_due_count ?? summary.due_count ?? 0));
  }
  function primary(model) {
    if (model.state === HOME && due(model.data))
      return ['开始复习', 'review-start'];
    if (model.state === DONE && due(model.data))
      return (model.data.review || {}).session_mode === 'maintenance'
        ? ['开始到期复习', 'review-start'] : ['继续下一批', 'review-continue'];
    return null;
  }
  function render(model) {
    if (![HOME, DONE].includes(model.state)) return null;
    const data = model.data, summary = data.summary || {}, count = due(data);
    const card = el('section', 'pv-card pv-inter pv-review-summary');
    if (model.state === DONE) {
      const result = data.settlement || {};
      card.append(el('h2', '', '本批复习完成'));
      card.append(D.stats([
        [`${result.correct_count || 0} / ${result.total_count || 0}`, '首答正确'],
        [count, data.desktop ? '剩余待复习' : '仍到期'],
      ]));
      card.append(el('p', '', count
        ? '本批已完成，可以先返回学习，也可以继续下一批。'
        : '今天到期的复习已完成，可以返回学习。'));
    } else {
      card.append(el('h2', '', count ? '今天的错词复习' : '今天暂没有到期的错词'));
      card.append(el('p', '', count
        ? `有 ${count} 项到期训练，每批最多 ${Math.min(20, Number(summary.batch_limit) || 20)} 题；优先复习错词，也包含到期巩固。`
        : '新产生的错词会按复习计划进入这里。'));
    }
    card.append(el('p', 'pv-review-note', '复习进度单独保存，原任务的学习进度和成绩保留。'));
    return card;
  }
  function controls(model, left, right, hint) {
    if (![HOME, DONE].includes(model.state)) return false;
    const summary = model.data.summary || {}, next = primary(model);
    hint.textContent = '每批最多 20 题';
    left.append(button(model.data.return_label || '返回任务列表', 'back', 'pv-btn pv-btn--ghost'));
    if (summary.optional_available)
      right.append(button(summary.optional_active_session_id ? '继续可选巩固' : '可选巩固', 'review-optional'));
    if (next) right.append(button(next[0], next[1], 'pv-btn pv-btn--primary'));
    else right.append(button('刷新复习状态', 'review-refresh', 'pv-btn pv-btn--secondary'));
    return true;
  }
  async function open(page, action) {
    if (action === 'review-refresh') return page.sync();
    const optional = action === 'review-optional';
    const previous = page.model.data.review || {};
    const payload = optional ? { mode: 'maintenance' } : {};
    const continuation = action === 'review-continue';
    if (continuation) Object.assign(payload, {
      session_id: previous.session_id, session_token: previous.session_token,
      ...(previous.session_mode === 'maintenance' ? { mode: 'maintenance' } : {}),
    });
    const data = await page.request(continuation ? 'review/continue' : 'review/claim', payload);
    if (data) page.apply(data);
  }
  function action(page, value) {
    if (!page.boot.review_only) return false;
    if (value === 'primary') value = (primary(page.model) || [])[1];
    if (!['review-start', 'review-continue', 'review-optional', 'review-refresh'].includes(value)) return false;
    return open(page, value);
  }
  root.PracticeVocabularyReview = { render, controls, action, validSummary };
})(window);
