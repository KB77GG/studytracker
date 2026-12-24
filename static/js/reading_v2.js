// Only mounted on an eligible Cambridge paper, after paper.js builds its controls.
(() => {
  'use strict';

  // Use the exact owned draft round. Never give the legacy highlighter an empty
  // path (it would fall back to the URL shared by every reader of this paper).
  function highlightPath(account, resume) {
    if (!account?.owner || account.stale || !resume?.persist ||
        resume.payload?.owner_key !== account.owner || !resume.payload.round_id) return null;
    const key = resume.key;
    if (!key?.startsWith('paper-v2:' + account.owner + ':reading:') ||
        !key.endsWith(':' + resume.payload.round_id + ':answers')) return null;
    return key.slice(0, -':answers'.length);
  }

  function questionList(passages, values, flags) {
    return passages.map(p => ({
      passage: p.passage,
      items: p.groups.flatMap(g => g.questions || []).map(q => ({
        id: String(q.id), number: String(q.number),
        answered: !!String(values[q.id] || '').trim(), flagged: flags.has(String(q.id))
      }))
    }));
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {highlightPath, questionList};
    return;
  }

  const $ = selector => document.querySelector(selector);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const icon = name => '<svg class="sp-icon" aria-hidden="true"><use href="/static/vendor/lucide/desk.svg#' + name + '"/></svg>';
  if (!window.SagePaper || !$('#readingV2Style')?.sheet) return;
  const submit = $('#submitBtn');
  const questions = $('#questionPanel');
  const tabs = $('#passageTabs');
  const panes = $('.reading-workspace-toggle');
  const back = $('[data-practice-back]');
  const flag = $('#toggleQuestionFlag');
  const path = highlightPath(window.PracticeAccount, paperResume);
  const groups = () => questionList(testData.passages, answers, flaggedQuestions);
  const active = id => String(currentQuestionId) === id;

  function bindHighlights() {
    if (!path) return;
    window.__SELECTION_HIGHLIGHT_PATH__ = path;
    const script = document.createElement('script');
    script.src = '/static/js/selection-highlight.js';
    script.onload = () => { $('#spHint').hidden = false; };
    document.head.append(script);
    // Selecting text inside a label must not also check its radio/checkbox.
    questions.addEventListener('click', event => {
      const label = event.target.closest('.choice-option');
      if (!label || event.target.matches('input')) return;
      const selection = getSelection();
      if (selection && !selection.isCollapsed && label.contains(selection.anchorNode)) event.preventDefault();
    }, true);
  }

  function dialog(id, title) {
    const box = document.createElement('dialog');
    box.className = 'rv-dialog';
    box.id = id;
    box.setAttribute('aria-labelledby', id + 'Title');
    box.innerHTML = '<h2 id="' + id + 'Title"></h2>';
    box.firstChild.textContent = title;
    box.onclose = () => box.remove();
    document.body.append(box);
    return box;
  }

  function guide() {
    const box = dialog('spGuide', '划词与高亮');
    box.insertAdjacentHTML('beforeend',
      '<p>在原文或题目里选中文字，点「高亮」。触屏上可长按选词，再拖动选区。</p>' +
      '<p>点已高亮的文字，选择「取消高亮」。本轮标记只保存在本机。</p>' +
      '<button type="button" class="rv-primary" autofocus>知道了</button>');
    box.querySelector('button').onclick = () => box.close();
    box.showModal();
  }

  function setupBar() {
    const bar = document.createElement('div');
    bar.id = 'spReadingBar';
    $('.page').prepend(bar);
    const home = pageParams.get('practice_return')?.startsWith('/practice/app/#library-') ? '返回题库' : '返回学习桌';
    back.title = home;
    back.setAttribute('aria-label', home);
    $('#spTop h1').insertAdjacentHTML('afterend', '<span id="spMaterial"></span>');
    $('#spMaterial').textContent = '剑雅 ' + testData.book + ' · T' + testData.test;
    const study = $('#readingStudyMode');
    if (study) {
      study.title = 'Reading Study · 精读';
      study.setAttribute('aria-label', study.title);
      study.innerHTML = icon('BookOpen') + '<span>精读</span>';
    }
    bar.append(tabs);
    for (const [i, tab] of $$('[data-passage-tab]').entries()) {
      const number = testData.passages[i].passage;
      tab.title = tab.textContent.trim();
      tab.setAttribute('aria-label', tab.title);
      tab.innerHTML = '<span>Passage </span><b>P</b>' + escapeHtml(String(number));
    }
    const range = allQuestions();
    const scope = document.createElement('span');
    scope.id = 'spScope';
    scope.textContent = (readingTaskId ? '作业' : '自主练习') + ' · 第 ' + range[0].number +
      '–' + range[range.length - 1].number + ' 题';
    bar.append(scope, panes);
    bar.insertAdjacentHTML('beforeend', '<button id="spHint" hidden title="划词与高亮" aria-label="划词与高亮">' +
      icon('Highlighter') + '<span>选词高亮</span></button>');
    $('#spHint').onclick = guide;
    if (study) bar.append(study);
    $('#spProgress').append($('#spActions'));
    $('#spActions').prepend('本机');
    $('#spProgress').insertAdjacentHTML('afterend',
      '<button id="spOverview" title="答题卡" aria-label="答题卡">' + icon('List') + '<span>题卡</span></button>');
    $('#spOverview').onclick = () => showCard(false);
    $('#previousQuestion').innerHTML = icon('ChevronLeft') + '<span>上一题</span>';
    $('#previousQuestion').setAttribute('aria-label', '上一题');
    $('#nextQuestion').innerHTML = '<span>下一题</span>' + icon('ChevronRight');
    $('#nextQuestion').setAttribute('aria-label', '下一题');
    flag.title = '待回看';
    flag.setAttribute('aria-label', '待回看');
    $('#practiceExitDialog p').textContent = document.body.hasAttribute('data-desktop-reading')
      ? '草稿只在这台电脑上，换设备看不到，请在这里做完并交卷。返回学习桌后可以继续作答，完全退出应用会清除草稿。'
      : '答案、待回看标记和用时会保存在本机。用同一账号和浏览器重新打开，即可继续作答。';
    $('#readingSplitter').title = '拖动或按左右方向键调整宽度，双击或按 Home 键还原';
    $('#passagePanel').setAttribute('aria-label', '阅读原文');
    questions.setAttribute('aria-label', '阅读题目');
    for (const panel of [$('#passagePanel'), questions, $('#spReview')]) panel.tabIndex = 0;
  }

  // Use native question controls for jumps, so passage switching, panel scroll,
  // explicit navigation priority and review filters all follow the same path.
  function showCard(checking) {
    if (resultMode || submit.disabled || $('#spCheck,#spCard')) return;
    const sections = groups();
    const items = sections.flatMap(g => g.items);
    const blank = items.filter(q => !q.answered).length;
    const marked = items.filter(q => q.flagged).length;
    const title = checking ? (blank ? '还有 ' + blank + ' 题未答' : '确认交卷？') : '答题卡';
    const box = dialog(checking ? 'spCheck' : 'spCard', title);
    const summary = document.createElement('p');
    summary.textContent = '已答 ' + (items.length - blank) + ' / ' + items.length + '　待回看 ' + marked +
      '　用时 ' + $('#timerValue').textContent;
    box.append(summary);
    const grid = document.createElement('div');
    grid.className = 'rv-grid';
    for (const section of sections) {
      const heading = document.createElement('h3');
      heading.textContent = 'Passage ' + section.passage;
      grid.append(heading);
      for (const q of section.items) {
        const chip = document.createElement('button');
        chip.textContent = q.number;
        chip.dataset.question = q.id;
        chip.classList.toggle('is-filled', q.answered);
        chip.classList.toggle('is-flagged', q.flagged);
        if (active(q.id)) chip.setAttribute('aria-current', 'true');
        chip.setAttribute('aria-label', '第 ' + q.number + ' 题，' +
          (q.answered ? '已答' : '未答') + (q.flagged ? '，待回看' : ''));
        grid.append(chip);
      }
    }
    box.append(grid);
    box.insertAdjacentHTML('beforeend',
      '<div class="rv-key"><span>未答</span><span>已答</span><span>待回看</span></div>' +
      '<footer><button autofocus id="spReturn">' + (checking ? '返回检查' : '继续答题') + '</button>' +
      (checking ? '<button class="rv-primary" id="spConfirm">确认交卷</button>' : '') + '</footer>');
    box.onclick = event => {
      const btn = event.target.closest('button');
      if (!box.open || !btn) return;
      box.close();
      if (btn.dataset.question) {
        const chip = $$('#questionNav button').find(c => c.dataset.questionNav === btn.dataset.question);
        chip?.click();
      } else if (btn.id === 'spConfirm' && !resultMode && !submit.disabled && !PracticeAccount.stale) {
        // submitAnswers disables synchronously and hands off to the existing
        // round receipt protocol. Never synthesize a second submit click.
        submitAnswers();
      }
    };
    box.showModal();
  }

  function bindReturn() {
    // Ask even after autosave. PracticeShell already binds cancel and confirm
    // to this dialog, including the save/retry path and original return URL.
    const exit = $('#practiceExitDialog');
    const paperUrl = location.href;
    function requestReturn(event) {
      if (resultMode || !exit.showModal || practiceShellController.context.returning) return;
      if (event.type === 'popstate') {
        if (!event.state?.practiceBase || !history.state?.practiceBase || location.href !== paperUrl) return;
        // Back consumed the shell guard. Replace that one forward entry while
        // the paper is still active, even if the user cancels or saving fails.
        history.pushState({practiceGuard:true}, '', paperUrl);
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!exit.open && !paperResume?.delivery?.waiting()) exit.showModal();
    }
    back.addEventListener('click', requestReturn, true);
    SagePaper.readingBack = requestReturn;
  }

  function remember() {
    if (resultMode) return;
    try { paperResume.capture(); }
    catch { practiceShellController.setStatus('保存失败，点击重试', 'error'); }
  }

  function syncPane() {
    for (const btn of panes.children) {
      const on = document.body.dataset.readingPane === btn.dataset.readingPaneButton;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', String(on));
    }
  }

  function bindNavigation() {
    const lastInPassage = new Map();
    const chips = $$('#questionNav button');
    function updatePosition() {
      lastInPassage.set(currentPassageId, currentQuestionId);
      for (const tab of tabs.children) {
        const selected = tab.dataset.passageTab === currentPassageId;
        tab.classList.toggle('active', selected);
        tab.setAttribute('aria-pressed', String(selected));
      }
      for (const chip of chips) {
        if (active(chip.dataset.questionNav)) chip.setAttribute('aria-current', 'step');
        else chip.removeAttribute('aria-current');
      }
      for (const row of $$('#questionPanel [data-question-id],#questionPanel [data-inline-qid]')) {
        const id = row.dataset.questionId || row.dataset.inlineQid;
        row.classList.toggle('rv-current', active(id));
        row.classList.toggle('rv-flagged', flaggedQuestions.has(id));
      }
      if (resultMode) {
        $('#nextQuestion').removeAttribute('aria-label');
        $('[data-reading-pane-button="questions"]').textContent = '解析';
      } else {
        $('#previousQuestion').disabled = active(chips[0].dataset.questionNav);
        $('#nextQuestion').disabled = active(chips[chips.length - 1].dataset.questionNav);
      }
      syncPane();
    }
    // One refresh per frame, including restores, review and native row bookmarks.
    const refresh = SagePaper.refresh;
    let frame;
    SagePaper.refresh = () => {
      refresh();
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(updatePosition);
    };
    updatePosition();

    // Tables scroll locally. Reveal the selected cell without panning the whole paper.
    function revealCell(target) {
      const wrap = target?.closest('.table-wrap');
      if (!wrap) return;
      const cell = target.getBoundingClientRect();
      const bounds = wrap.getBoundingClientRect();
      if (cell.left < bounds.left || cell.right > bounds.right) {
        wrap.scrollLeft += (cell.left + cell.right - bounds.left - bounds.right) / 2;
      }
    }
    const locate = SagePaper.locate;
    SagePaper.locate = target => {
      locate(target);
      revealCell(target);
    };
    const revealCurrent = () => revealCell(questions.querySelector('.rv-current'));
    requestAnimationFrame(revealCurrent);
    panes.addEventListener('click', revealCurrent);

    // WebKit may activate a radio via its label without focusing the field.
    // Select the answer before the existing input listener saves its snapshot.
    function activate(event) {
      if (resultMode) return;
      const id = event.target.closest('[data-qid]')?.dataset.qid;
      if (!id || active(id)) return;
      questionNavigationRevision++;
      currentQuestionId = id;
      syncQuestionNav();
    }
    questions.addEventListener('input', activate, true);
    questions.addEventListener('change', event => {
      if (event.target.matches('select,[type=radio],[type=checkbox]')) activate(event);
    }, true);
    questions.addEventListener('click', event => {
      if (event.target.matches('input[type=radio],input[type=checkbox]')) activate(event);
      if (event.target.closest('.sp-mark')) questionNavigationRevision++;
      remember();
    });

    tabs.addEventListener('click', event => {
      const tab = event.target.closest('[data-passage-tab]');
      if (!tab) return;
      // goToQuestion has already selected its own destination before clicking
      // the tab. Only a direct passage change needs a new current question.
      if (passageForQuestion(currentQuestionId)?.id !== currentPassageId) {
        questionNavigationRevision++;
        const unit = testData.passages.find(p => p.id === currentPassageId);
        currentQuestionId = lastInPassage.get(currentPassageId) || String(unit.groups[0].questions[0].id);
      }
      syncQuestionNav();
      requestAnimationFrame(remember);
    });
    $('#spBottom').addEventListener('click', () => requestAnimationFrame(remember));
    panes.addEventListener('click', () => { syncPane(); remember(); });
    new MutationObserver(syncPane).observe(document.body, {attributes:true, attributeFilter:['data-reading-pane']});
    addEventListener('resize', () => {
      SagePaper.refresh();
      requestAnimationFrame(revealCurrent);
    });
  }

  setupBar();
  bindHighlights();
  bindNavigation();
  bindReturn();
  // Capture on the parent before paper.js's legacy incomplete-only prompt.
  $('#spTop').addEventListener('click', event => {
    if (!submit.contains(event.target)) return;
    event.preventDefault();
    event.stopPropagation();
    showCard(true);
  }, true);
  submit.dataset.readingReady = 'true';
})();
