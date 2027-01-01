// Progressive presentation on the assigned desktop paper. Keep the original
// media, answer controls, navigation, round and receipt controllers intact.
(() => {
  'use strict';
  const root = document.querySelector('body[data-desktop-listening].sp-focus');
  const $ = selector => root?.querySelector(selector);
  const top = $('#spTop'), player = $('#spPlayer'), review = $('#spReview');
  const transcript = $('#transcriptPanel'), study = window.DesktopListeningStudy;
  if (!top || !player || !review || !$('#submitBtn')?.dataset.listeningReady) return;
  const reviewing = () => root.classList.contains('result-mode');
  function node(tag, cls, text) {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  }
  function region(el, label, role = 'region') {
    el.setAttribute('role',role);
    el.setAttribute('aria-label',label);
  }

  $('.page').before(top,player);
  $('#spBrand img').outerHTML = '<span class="gallery-name" lang="en">Sage <i>Path</i></span>';
  $('#spTop h1').after($('#spScope'));
  $('#spTools').append($('#spHint'));
  $('#spPlay').after($('#spListeningBar'));
  $('.page').prepend($('#spReviewTabs'));
  top.setAttribute('role','banner');
  region(player,'听力播放');
  region(transcript,'录音原文');
  region(review,'听力复盘');
  region($('#spBottom'),'题目导航','navigation');
  region($('#spReviewTabs'),'切换复盘内容','group');
  if (location.protocol === 'sage-preview:') {
    // The preview follows the assigned-paper route but is an original exercise.
    const title = node('div','dl-title',rawTest.title);
    title.setAttribute('role','heading');
    title.setAttribute('aria-level','1');
    $('#spTop h1').after(title);
    root.classList.add('dl-preview');
  }
  for (const group of $('#sectionsRoot').querySelectorAll('.group')) {
    const units = [...group.querySelectorAll('.answer-unit[data-q]')];
    const numbers = units.flatMap(unit => unit.dataset.q.split(','));
    if (!numbers.length || /^Questions?\s+\d/i.test(group.querySelector('.desc')?.textContent.trim())) continue;
    group.prepend(node('div','dl-kicker',numbers.length > 1
      ? 'Questions ' + numbers[0] + ' – ' + numbers.at(-1) : 'Question ' + numbers[0]));
  }

  // Use the real seek range for both pointer and keyboard positioning.
  const seek = $('#spSeek');
  seek.addEventListener('input', () => listeningClipPlayer?.cancel({pauseAudio:false}), true);
  const stop = () => { listeningClipPlayer?.cancel(); audio.pause(); };
  root.addEventListener('click', event => {
    if (reviewing() && event.target.closest('#questionNav .q-chip,#previousQuestion,#nextQuestion,#spReview [data-mode]')) stop();
  },true);

  // The common player uses one attempt counter for reload and play. A play
  // during retry would invalidate its deferred seek. Leave first load alone.
  const play = $('#spPlay'), retry = $('#spRetry');
  let restoring;
  SagePaper.onListeningRetry = expire => {
    const request = {expire, source:audio.src, focus:[play,retry].includes(document.activeElement)};
    restoring = request;
    play.disabled = retry.disabled = true;
    player.setAttribute('aria-busy','true');
    request.timer = setTimeout(() => finish(request, true), 8000);
  };
  function finish(request, timeout = false) {
    if (!request || restoring !== request) return;
    const changed = request.source !== audio.src;
    if (!changed && !timeout && !audio.error &&
        (audio.readyState < 1 || audio.seeking || !(audio.duration > 0))) return;
    clearTimeout(request.timer);
    restoring = null;
    if (changed || timeout || audio.error) request.expire(timeout);
    play.disabled = retry.disabled = false;
    player.removeAttribute('aria-busy');
    if (request.focus && document.activeElement === root && !$('dialog[open]'))
      (retry.hidden ? play : retry).focus();
    proof();
  }
  audio.addEventListener('loadedmetadata', () => {
    // Wait for the common player's deferred seek, without settling a newer retry.
    const request = restoring;
    if (request) setTimeout(() => finish(request), 0);
  });
  for (const event of ['seeked','canplay','error','emptied'])
    audio.addEventListener(event, () => finish(restoring));
  review.addEventListener('click',event => {
    if (restoring && event.target.closest('#spEvidence button:not(.sp-pairs-open,.dl-locate)'))
      event.stopImmediatePropagation();
  },true);

  const compact = matchMedia('(max-width:740px)');
  const pane = name => $('#spReviewTabs [data-pane="'+name+'"]');
  let dispose;
  function paintTranscript(target) {
    const rows = [...transcript.querySelectorAll('.transcript-row')];
    const title = transcript.querySelector('h3');
    if (!title) return;
    const clip = study?.currentClip(test.sections[activeSectionIndex]);
    transcript.querySelector('.transcript-timeline-warning')?.remove();
    title.textContent = '录音原文';
    title.prepend(node('span','dl-kicker','Transcript'));
    title.append(node('small','',rows.length + ' 句'));
    if (!rows.length && !transcript.querySelector('.dl-empty'))
      transcript.append(node('p','dl-empty','本节暂无原文。'));
    rows.forEach((row,i) => {
      row.dataset.line = String(i+1).padStart(2,'0');
      row.classList.toggle('dl-proof',!!clip && i >= clip.index && i <= (clip.endIndex ?? clip.index));
      row.querySelector('.transcript-en').lang = 'en';
    });
    if (clip && target) rows[clip.index]?.scrollIntoView({block:clip.kind === 'passage' ? 'start' : 'center',behavior:'instant'});
  }
  function proof() {
    const section = test.sections[activeSectionIndex];
    const entry = $('[data-lr=open]');
    if (!entry) return;
    const clip = study.currentClip(section);
    const ready = !restoring && retry.hidden && !audio.error && audio.readyState >= 1 && Number.isFinite(audio.duration) && audio.duration > 0;
    entry.disabled = !ready;
    entry.textContent = study.title(clip);
    const manual = $('[data-lr=manual]');
    if (manual) {
      manual.hidden = !clip;
      manual.disabled = !ready;
    }
    const summary = $('.dl-proof-info');
    summary.replaceChildren();
    if (clip) {
      const locate = node('button','dl-locate','定位原文');
      locate.onclick = () => {
        if (compact.matches) pane('transcript').click();
        transcript.focus({preventScroll:true});
        paintTranscript(true);
      };
      summary.append(node('strong','',study.rowLabel(clip)),
        node('span','',study.clock(clip.start) + ' – ' + study.clock(clip.end)),locate);
    } else {
      summary.append(node('span','',!retry.hidden || audio.error ? '音频加载失败，可在播放条重试。' :
        !ready ? '正在读取录音时长…' : '暂无可靠的答案句定位，可手动选段复听。'));
    }
    paintTranscript(true);
  }
  // Review JSON carries no images. Only reuse the approved inline figure
  // from this question's original assigned group, never a URL from a receipt.
  function presentFigure(q) {
    if (location.protocol !== 'https:' || !practiceContext.desktop_listening || !practiceContext.read_only ||
        !root.dataset.receipt || !window.PracticeAccount?.owner || PracticeAccount.stale ||
        !rawTest.material_version || rawTest.material_version !== test.material_version || rawTest.id !== test.id) return;
    const original = rawTest.sections.find(s => s.section === assignedSectionNumber);
    const groups = original?.groups.filter(g => g.questions?.some(item =>
      item.id != null && item.id === q.id && item.number === q.number));
    if (groups?.length !== 1) return;
    const src = imageSrc(groups[0]);
    if (!/^data:image\/(?:png|jpeg);base64,/.test(src)) return;
    const figure = node('details','dl-figure',''), summary = node('summary','','查看题图');
    const image = document.createElement('img');
    image.alt = '第 ' + q.number + ' 题所在题组的原图';
    image.src = src;
    figure.append(summary,image);
    figure.ontoggle = () => { summary.textContent = figure.open ? '收起题图' : '查看题图'; };
    $('.sp-card .sp-prompt')?.after(figure);
  }
  function presentReview() {
    dispose?.();
    dispose = null;
    if (!reviewing()) return;
    stop();
    if (root.dataset.listeningPane === 'transcript') pane('analysis').click();
    const box = $('#spEvidence'), answer = $('.sp-answers > div');
    if (box && answer) {
      const state = {right:'答对',wrong:'答错',blank:'未作答',partial:'本组部分得分'}[answer.className];
      $('.sp-card h2').append(node('span','dl-verdict',state));
      const q = questionForId(currentQuestionId);
      if (q) presentFigure(q);
      if (study && window.ListeningClipPlayer && q && root.dataset.receipt) {
        const entry = node('button','dl-open','');
        entry.dataset.lr = 'open';
        entry.setAttribute('aria-haspopup','dialog');
        entry.onclick = () => { dispose = study.open(entry, test.sections[activeSectionIndex], q); };
        const manual = node('button','dl-manual','手动选段精听');
        manual.dataset.lr = 'manual';
        manual.setAttribute('aria-haspopup','dialog');
        manual.onclick = () => { dispose = study.open(manual, test.sections[activeSectionIndex], q, true); };
        box.prepend(node('div','dl-proof-info',''),entry,manual);
        box.append(...box.querySelectorAll('.sp-pairs-open'));
        proof();
      }
    } else {
      transcript.querySelectorAll('.dl-proof').forEach(row => row.classList.remove('dl-proof'));
    }
    if (document.activeElement === root && !$('dialog[open]'))
      review.querySelector('nav [aria-pressed=true]')?.focus({preventScroll:true});
  }
  new MutationObserver(presentReview).observe(review,{childList:true});
  new MutationObserver(() => {
    if (reviewing()) paintTranscript(false);
  }).observe(transcript,{childList:true});
  for (const event of ['loadedmetadata','durationchange','error','emptied']) audio.addEventListener(event,proof);
  compact.addEventListener('change',() => {
    if (!reviewing() || $('dialog[open]')) return;
    if (review.contains(document.activeElement)) pane('analysis').click();
    else if (transcript.contains(document.activeElement)) pane('transcript').click();
    else if (!compact.matches && $('#spReviewTabs').contains(document.activeElement)) review.focus();
  });
  presentReview();

  // The existing delivery dialog replaces all its children on every retry.
  function watchDelivery(dialog) {
    function focus() {
      const title = dialog.querySelector('strong');
      if (!title || !dialog.open) return;
      title.id = 'dlDeliveryTitle';
      title.tabIndex = -1;
      dialog.setAttribute('aria-labelledby',title.id);
      if (!dialog.contains(document.activeElement) || document.activeElement === dialog)
        (dialog.querySelector('button') || title).focus();
    }
    new MutationObserver(focus).observe(dialog,{childList:true});
    focus();
  }
  new MutationObserver(changes => {
    for (const change of changes) {
      for (const el of change.addedNodes) if (el.id === 'paperDelivery') watchDelivery(el);
      for (const el of change.removedNodes) {
        if (el.id === 'paperDelivery' && !reviewing() && document.activeElement === root && !$('dialog[open]'))
          $('#submitBtn').focus();
      }
    }
  }).observe(root,{childList:true});
  if ($('#paperDelivery')) watchDelivery($('#paperDelivery'));
})();
