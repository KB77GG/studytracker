(function (root) {
  'use strict';
  const C = root.PracticeVocabularyCore;
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }
  function button(text, action, cls) {
    const node = el('button', cls || 'pv-btn pv-btn--secondary', text);
    node.type = 'button';
    node.dataset.action = action;
    return node;
  }
  function audio(url, large) {
    const node = button('', 'audio', 'pv-audio' + (large ? ' pv-audio--lg' : ''));
    node.dataset.audio = C.resolveAudioUrl(url);
    node.setAttribute('aria-label', '播放音频');
    node.append(el('span', 'ic', '▶'), el('span', 'pv-audio-label', '播放音频'));
    return node;
  }
  function collocations(data) {
    const block = el('section', 'pv-collocations');
    block.setAttribute('aria-label', '常用搭配');
    block.append(el('div', 'pv-label', '常用搭配'));
    const items = Array.isArray(data.usage_pattern_glosses) ? data.usage_pattern_glosses : [];
    const phrases = String(data.usage_pattern || '').split(/[;；\r\n]+/).map(s => s.trim()).filter(Boolean);
    const valid = items.length === phrases.length && items.length > 0 && items.every((item, i) =>
      item && item.en === phrases[i] && typeof item.zh === 'string' && item.zh.trim());
    if (valid) {
      const list = el('dl', 'pv-collocation-list');
      items.forEach(item => {
        const row = el('div', 'pv-collocation-row');
        const en = el('dt', '', item.en), zh = el('dd', '', item.zh);
        en.lang = 'en'; zh.lang = 'zh-CN';
        row.append(en, zh); list.append(row);
      });
      block.append(list);
    } else block.append(el('p', 'pv-colloc', data.usage_pattern));
    return block;
  }
  function material(data, target) {
    const panel = el('aside', 'pv-card pv-material');
    if (data.example_en) {
      const block = el('div');
      block.append(el('div', 'pv-label', '例句'));
      const sentence = el('p', 'pv-example');
      highlight(sentence, data.example_en, target || data.word);
      block.append(sentence);
      if (data.example_zh) block.append(el('p', 'pv-trans', data.example_zh));
      panel.append(block);
    }
    if (data.usage_pattern) panel.append(collocations(data));
    [
      ['usage_note', '用法'],
    ].forEach(([key, label]) => {
      if (data[key]) {
        const block = el('div');
        block.append(
          el('div', 'pv-label', label),
          el('p', 'pv-note', data[key]),
        );
        panel.append(block);
      }
    });
    return panel;
  }
  function highlight(node, value, word) {
    const text = String(value || ''),
      needle = String(word || '');
    const index = needle ? text.toLowerCase().indexOf(needle.toLowerCase()) : -1;
    if (index < 0) {
      node.textContent = text;
      return;
    }
    node.append(
      document.createTextNode(text.slice(0, index)),
      el('b', '', text.slice(index, index + needle.length)),
      document.createTextNode(text.slice(index + needle.length)),
    );
  }
  function stats(items) {
    const node = el('div', 'pv-stats');
    items.forEach(([value, label]) => {
      const item = el('div', 'pv-stat');
      item.append(el('b', '', value), el('span', '', label));
      node.append(item);
    });
    return node;
  }
  function studentAnswer(q, value, correction) {
    if (C.mode(q) !== 'context_choice') return value || '—';
    const answer = String(value == null ? '' : value);
    if (!answer) return '—';
    const option = C.options(q).find(
      (item) => String(item.id) === answer || String(item.label) === answer,
    );
    // A recovered snapshot may no longer contain the saved option. Do not
    // print internal IDs or infer a choice from the revealed correct answer.
    return option ? C.displayAnswer(q, option.label) : correction ? answer : '已保存的选项（当前选项不可用）';
  }
  function feedbackCard(feedback, q) {
    const f = feedback || {},
      card = el('section', 'pv-card pv-q');
    const forgot = f.response_kind === 'forgot',
      correct = f.is_correct === true;
    const replayedCorrection = f.correction_feedback && f.idempotent && f.local_answer_differs;
    const label = replayedCorrection
      ? '此前的订正已保存'
      : f.correction_exhausted
      ? '订正仍未正确 · 已记为待复习'
      : forgot
      ? '已标记为忘了 · 按未掌握记录'
      : correct
        ? '回答正确'
        : q && q.retry
          ? '仍需巩固'
          : '首答错误 · 已记录';
    const verdict = el(
      'div',
      `pv-verdict pv-verdict--${forgot || replayedCorrection ? 'forgot' : correct ? 'ok' : 'bad'}`,
    );
    verdict.append(el('span', 'ic', replayedCorrection ? '↻' : correct ? '✓' : forgot ? '—' : '×'), el('span', '', label));
    card.append(verdict);
    if (f.correction_exhausted)
      card.append(el('p', 'pv-alert', '本题首答成绩不变。请查看正确答案，再点击“继续”。'));
    if (f.idempotent && f.local_answer_differs)
      card.append(el('p', 'pv-alert', replayedCorrection
        ? '这次订正已由另一窗口或此前请求提交，以下是已保存的结果，并非对你当前输入的判分。当前输入已保留；点击“继续”同步进度后，可自行决定是否再次提交。'
        : '这道题已在其他窗口或设备提交，以下是已保存的结果。'));
    const answers = el('dl', 'pv-answers');
    if (f.revealed_answer != null)
      answers.append(el('dt', '', '正确答案'), el('dd', 'correct', C.displayAnswer(q, f.revealed_answer)));
    answers.append(
      el('dt', '', replayedCorrection ? '已保存的答案' : '你的答案'),
      el('dd', '', forgot ? '忘了' : studentAnswer(q, f.student_answer, f.correction_feedback || f.correction_exhausted)),
    );
    if (
      !forgot &&
      !correct &&
      ['zh_to_en', 'audio_to_en', 'context_fill'].includes(C.mode(q)) &&
      f.revealed_answer != null
    ) {
      answers.append(el('dt', '', '拼写比对'));
      const proof = el('dd', 'pv-proof');
      C.spellingDiff(f.student_answer, f.revealed_answer).forEach((part) =>
        proof.append(
          el(
            part.kind === 'same' ? 'span' : part.kind,
            part.kind === 'same' ? '' : 'pd-' + part.kind,
            part.text,
          ),
        ),
      );
      answers.append(proof);
    }
    card.append(answers);
    const d = f.answer_feedback || {};
    if (Object.values(d).some(Boolean)) {
      const panel = el('div', 'pv-fb'),
        top = el('div', 'pv-fb-top');
      if (d.word) top.append(el('span', 'pv-fb-word', d.word));
      if (d.phonetic) top.append(el('span', 'pv-ipa', d.phonetic));
      if (d.audio_tts_url) top.append(audio(d.audio_tts_url));
      if (top.childNodes.length) panel.append(top);
      if (d.core_meaning_zh || d.translation)
        panel.append(el('p', '', d.core_meaning_zh || d.translation));
      if (d.usage_pattern) panel.append(collocations(d));
      if (d.example_en) {
        const sentence = el('p', 'pv-example');
        highlight(sentence, d.example_en, d.word);
        panel.append(sentence);
      }
      if (d.example_zh) panel.append(el('p', 'pv-trans', d.example_zh));
      if (d.usage_note) panel.append(el('p', 'pv-note', d.usage_note));
      card.append(panel);
    }
    return card;
  }
  function result(data) {
    const r = data.settlement || (data.flow || {}).settlement || {},
      wrap = el('div', 'pv-result');
    const card = el('section', 'pv-card pv-score');
    card.append(
      el('div', 'pv-eyebrow', '✓ 本次任务已完成'),
      el('h2', '', '首答正确率'),
      el(
        'p',
        'big',
        `${Number(r.accuracy || 0)
          .toFixed(1)
          .replace(/\.0$/, '')}%`,
      ),
      el(
        'p',
        'frac',
        `${r.correct_count || 0} / ${r.total_count || r.scorable_count || 0} 首答正确`,
      ),
    );
    card.append(
      stats([
        [r.retry_count || 0, '再测完成'],
        [r.deferred_review_count || r.needs_review_count || 0, '仍待复习'],
        [r.skipped_count || 0, data.desktop ? '未出题' : '资料不足跳过'],
      ]),
    );
    if (data.desktop && r.skipped_count > 0) {
      card.append(el('p', 'note', '部分练习因材料不足未出题，不算漏答，也不计入成绩。'));
    }
    card.append(
      el('p', 'note', '首答成绩已记录。再测用于巩固，不改变首答成绩。仍待复习的词会进入后续复习。'),
    );
    if (!data.review_only && data.task_id) {
      const next = el('a', 'pv-review-link', '查看今日错词复习');
      next.href = data.desktop ? data.review_url : '/practice/vocabulary/review?return_to=' + encodeURIComponent('/practice/vocabulary/tasks/' + data.task_id);
      next.setAttribute('data-vocabulary-review', '');
      card.append(el('p', 'note', '今天新答错的词明天进入复习；之前到期的错词现在可以复习。'), next);
    }
    wrap.append(card);
    if ((r.forgot_items || []).length) {
      const list = el('aside', 'pv-card pv-list');
      list.append(el('h3', '', '这次忘了的词'));
      r.forgot_items.forEach((item) => {
        const row = el('div', 'pv-row'),
          text = el('div');
        text.append(
          el('b', '', item.word || item.revealed_answer),
          el('p', '', item.meaning || item.revealed_answer),
        );
        row.append(text);
        if (item.audio_tts_url) row.append(audio(item.audio_tts_url));
        list.append(row);
      });
      wrap.append(list);
    }
    return wrap;
  }
  const desktopSteps = {
    familiarity: '认识单词', active_recall: '选义或拼写',
    context_discrimination: '看提示选择', context_production: '补全空格', retry: '错题再测',
  };
  function rail(data, state) {
    const node = document.getElementById('pv-rail'),
      steps = el('div', 'pv-steps'),
      f = data.flow || {};
    let done = 0,
      total = 0;
    if (state.startsWith('review')) {
      const r = data.review || data.preflight || data.summary || {};
      done = Number(r.answered_count || 0);
      total = C.reviewCount(r);
      steps.append(
        el('span', 'pv-step pv-step--current', state === 'review_home' ? '↻ 今日错词复习' : state === 'review_done' ? '✓ 本批已完成' : `↻ 今日复习 ${done} / ${total}`),
        el('span', 'pv-step', data.review_only ? '→ ' + (data.return_label || '返回任务列表') : '→ 回到本任务'),
      );
    } else {
      const counts = f.phase_counts || {},
        phases = C.PHASES.filter((p) => Number(counts[p]) > 0 || p === f.phase);
      phases.forEach((phase, index) => {
        const current = phase === f.phase,
          passed = state === 'result' || C.PHASES.indexOf(phase) < C.PHASES.indexOf(f.phase);
        const step = el(
          'span',
          `pv-step${current ? ' pv-step--current' : passed ? ' pv-step--done' : ''}`,
        );
        const label = data.desktop ? desktopSteps[phase] || C.LABELS[phase] : C.LABELS[phase];
        step.append(el('i', '', passed ? '✓' : index + 1), el('span', '', label));
        if (current) {
          done =
            phase === 'familiarity'
              ? (f.familiarity || []).filter((w) => w.viewed).length
              : Number(f.phase_index || 0);
          total = Number(counts[phase] || f.group_size || 0);
          step.append(el('small', '', `${done} / ${total}`));
          step.setAttribute('aria-current', 'step');
        }
        steps.append(step);
      });
    }
    if (!steps.childNodes.length) {
      node.textContent = '';
      node.hidden = true;
      return;
    }
    node.hidden = false;
    // Keep the fill mounted while advancing within a phase. Never animate a
    // reset from the previous group's 100% to the new group's first word.
    const phase = state.startsWith('review')
      ? 'review:' + (data.review || {}).session_id
      : [data.task_id, f.group_index, f.phase].join(':');
    const value = state === 'result' ? 100 : Math.min(100, total ? Math.round((done / total) * 100) : 0);
    let bar = node.children[1];
    if (!bar || bar.dataset.phase !== phase) {
      bar = el('div', 'pv-railbar');
      bar.dataset.phase = phase;
      bar.append(el('span'));
      node.textContent = '';
      node.append(steps, bar);
    } else {
      node.children[0].textContent = '';
      node.children[0].append(...steps.childNodes);
    }
    bar.setAttribute('role', 'progressbar');
    bar.setAttribute('aria-label', '当前阶段进度');
    bar.setAttribute('aria-valuemin', '0');
    bar.setAttribute('aria-valuemax', '100');
    bar.setAttribute('aria-valuenow', value);
    if (data.desktop && total) bar.setAttribute('aria-valuetext', `已完成 ${done} / ${total}`);
    bar.children[0].style.width = value + '%';
  }
  root.PracticeVocabularyDetails = {
    el,
    button,
    audio,
    material,
    collocations,
    highlight,
    stats,
    feedbackCard,
    result,
    rail,
  };
})(window);
