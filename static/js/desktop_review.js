// Presentation and keyboard navigation only. Both dialogs own their short-lived state.
(() => {
  'use strict';
  function label(value, cls) {
    const node = document.createElement('span');
    node.className = cls;
    node.textContent = value;
    return node;
  }

  function reading(dialog, choices, select) {
    // After "定位原句" the article may still be the preferred pane. If the
    // window narrows during study, its return button must remain focusable.
    document.body.dataset.readingPane = 'questions';
    const $ = css => dialog.querySelector(css);
    const article = $('#spReadContext');
    const counter = $('#spReadCounter');
    const draft = $('#spReadDraft');
    const reference = $('#spReadReference');
    const scroll = $('.sr-scroll');
    const meter = document.createElement('progress');
    meter.max = choices.length;
    meter.setAttribute('aria-label', '当前原句位置');
    counter.after(meter);
    draft.rows = 2;
    reference.tabIndex = -1;
    reference.setAttribute('role', 'region');
    reference.setAttribute('aria-label', '参考内容，自行核对');
    article.querySelector('.sr-muted').textContent = '点选原句，或用 ↑ ↓ 键逐句精读';
    $('#spReadPrompt').prepend(label('题干', 'dr-label'));
    $('.sr-head h2').after(label('自主核对 · 不计分', 'dr-note'));
    choices.forEach((button, index) => {
      button.dataset.line = index + 1;
      button.tabIndex = -1;
      const state = label('待看', 'dr-state');
      state.lang = 'zh';
      button.prepend(state);
    });
    let current;
    article.addEventListener('keydown', event => {
      if (event.altKey || event.metaKey || event.ctrlKey || event.shiftKey) return;
      const i = choices.indexOf(event.target);
      const next = {ArrowUp:i-1, ArrowDown:i+1, Home:0, End:choices.length-1}[event.key];
      if (i < 0 || !Number.isInteger(next)) return;
      event.preventDefault();
      if (choices[next]) {
        const inContext = dialog.classList.contains('sr-context');
        select(next);
        // Selecting a sentence normally opens the exercise on narrow screens.
        // Arrow navigation should stay with the sentence list until Enter.
        if (inContext) $('#spReadToggle').click();
        choices[next].focus({preventScroll:true});
      }
    });
    function position(index) {
      if (current) {
        current.tabIndex = -1;
        current.querySelector('.dr-state').textContent = '已看';
      }
      current = choices[index];
      current.tabIndex = 0;
      current.querySelector('.dr-state').textContent = '当前';
      meter.value = index + 1;
      counter.textContent = '第 ' + (index + 1) + ' / ' + choices.length + ' 句';
      // A newly disabled navigation control would otherwise drop keyboard focus.
      const focused = document.activeElement;
      if (focused?.disabled || focused?.hidden || focused === document.body) {
        const target = current.getClientRects().length ? current : $('#spReadToggle');
        target.focus({preventScroll:true});
      }
      const top = $('#spReadSentence').getBoundingClientRect().top - scroll.getBoundingClientRect().top;
      if (top > scroll.clientHeight / 2) scroll.scrollTop = top - 88;
    }
    function compare() {
      const sentence = $('#spReadSentence').getBoundingClientRect();
      const first = reference.querySelector('p')?.getBoundingClientRect();
      const start = first && first.bottom - sentence.top < scroll.clientHeight - 24
        ? sentence.top : reference.getBoundingClientRect().top - 60;
      scroll.scrollTop += start - scroll.getBoundingClientRect().top - 12;
      reference.focus({preventScroll:true});
    }
    return {position, compare};
  }

  function listening(dialog, selected, feedback) {
    const $ = css => dialog.querySelector(css);
    const prompt = $('.pp-prompt');
    const list = $('.pp-lines');
    const count = label('', 'dr-count');
    const resultsLabel = label('', 'dr-results');
    const guidance = label('', 'dr-guidance');
    const progressLabel = $('.pp-left h3:nth-of-type(2)');
    progressLabel.append(count);
    $('.pp-search h3').append(resultsLabel);
    $('.pp-choice small:nth-of-type(2)').textContent = '录音表达';
    $('.pp-guide').after(label('方向键移到相邻词，按 Enter 选词', 'dr-keys'));
    $('[data-pair=clear]').after(guidance);
    guidance.setAttribute('role', 'status');
    feedback.tabIndex = -1;
    const moveTo = word => {
      const area = word.closest('.pp-lines,.pp-prompt');
      for (const old of area.querySelectorAll('button[tabindex="0"]')) old.tabIndex = -1;
      word.tabIndex = 0;
    };
    // Pointer focus and arrow navigation must use the same single tab stop per pane.
    dialog.addEventListener('focusin', e => {
      if (e.target.matches('button[data-word]')) moveTo(e.target);
    });
    function progress() {
      const {cue,phrase} = selected;
      const n = Number(!!cue) + Number(!!phrase);
      count.textContent = '已选 ' + n + ' / 2';
      guidance.textContent = n === 2 ? '两处已选好，可以自行核对'
        : !cue ? '先选题目中的表达' : '再选录音中的对应表达';
      if (!cue && prompt.querySelector('input')) guidance.textContent = '请填入题目关键词';
      if (!cue && phrase && !prompt.querySelector('input')) guidance.textContent = '再选题目中的对应表达';
      for (const el of dialog.querySelectorAll('[aria-pressed=true],.pp-picked'))
        el.setAttribute('aria-pressed', String(el.classList.contains('pp-picked')));
      if (!cue && !phrase) {
        for (const el of dialog.querySelectorAll('[data-word]:not([aria-pressed])')) el.setAttribute('aria-pressed','false');
        const first = prompt.querySelector('button');
        if (first) moveTo(first);
      }
    }
    function results(lines, term) {
      lines.forEach((el,i) => { el.dataset.line = i + 1; });
      const n = lines.filter(el => !el.hidden).length;
      resultsLabel.textContent = term ? n + ' / ' + lines.length + ' 行' : '共 ' + n + ' 行';
    }
    function locate(line) {
      const word = line.querySelector('button');
      if (word) {
        moveTo(word);
        word.focus({preventScroll:true});
      }
    }
    function compare(result) {
      guidance.textContent = result === 'incomplete' ? '还需补全两处表达'
        : result === 'same' ? '试试换一种说法' : '结合上下文对照，不计分';
      feedback.dataset.comparison = result;
      const box = $('.pp-left');
      const block = feedback.offsetHeight > box.clientHeight - 20 ? 'start' : 'nearest';
      feedback.scrollIntoView({block, behavior:'instant'});
      feedback.focus({preventScroll:true});
    }
    function restart() {
      $('.pp-left').scrollTop = 0;
      (prompt.querySelector('input,button[tabindex="0"]') || list).focus();
    }
    return {progress, results, locate, compare, restart};
  }
  window.DesktopReview = {reading, listening};
})();
