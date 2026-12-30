// Progressive controls for the eligible listening paper. Rendering, storage,
// receipts and marking still use the paper's original answer units.
(() => {
  'use strict';

  function highlightPath(account, resume) {
    if (!account?.owner || account.stale || !resume?.persist ||
        resume.payload?.owner_key !== account.owner || !resume.payload.round_id) return null;
    const key = resume.key;
    if (!key?.startsWith('paper-v2:' + account.owner + ':listening:') ||
        !key.endsWith(':' + resume.payload.round_id + ':answers')) return null;
    return key.slice(0, -':answers'.length);
  }

  // Combined multi-select answers have one comma-separated key. Allocate
  // selected slots in printed order without attributing correctness to a slot.
  function filledIds(rows) {
    const ids = new Set();
    for (const [key, value] of Object.entries(rows)) {
      const slots = key.split(',');
      const answer = String(value ?? '').trim();
      if (!answer) continue;
      const count = slots.length === 1 ? 1 : answer.split(',').filter(s => s.trim()).length;
      for (const id of slots.slice(0, count)) ids.add(id);
    }
    return ids;
  }

  function sectionName(section) {
    return (/^Part\b/i.test(section.title) ? 'Part ' : 'Section ') + section.section;
  }

  function questionList(sections, rows, flags) {
    const filled = filledIds(rows);
    return sections.map(section => ({
      label: sectionName(section),
      items: section.groups.flatMap(g => g.questions || []).map(q => {
        const id = String(q.id || q.number);
        return {id, number:String(q.number), answered:filled.has(id), flagged:flags.has(id)};
      })
    }));
  }

  function rewindPosition(time) {
    return Number.isFinite(time) ? Math.max(0, time - 5) : 0;
  }

  const playbackRates = [.5, .75, 1, 1.25, 1.5, 1.75, 2];

  // PracticeResume supplies only the current writable round. Keep preferences
  // in that progress snapshot, alongside the playhead, without starting audio.
  function bindPlayback(media, control, saved, capture) {
    function setRate(value) {
      const speed = playbackRates.includes(value) ? value : 1;
      if (media.defaultPlaybackRate !== speed) media.defaultPlaybackRate = speed;
      if (media.playbackRate !== speed) media.playbackRate = speed;
      control.value = String(speed);
    }
    if (saved?.muted === true) media.muted = true;
    let muted = media.muted;
    setRate(saved?.rate);
    control.onchange = () => {
      setRate(Number(control.value));
      capture();
    };
    // New sources and retries may reset playbackRate. Use the latest choice.
    media.addEventListener('loadedmetadata', () => setRate(Number(control.value)));
    media.addEventListener('volumechange', () => {
      if (media.muted === muted) return;
      muted = media.muted;
      capture();
    });
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {highlightPath, filledIds, questionList, rewindPosition, bindPlayback};
    return;
  }

  const $ = selector => document.querySelector(selector);
  const $$ = selector => [...document.querySelectorAll(selector)];
  if (!window.SagePaper || !$('#listeningV2Style')?.sheet || !$('#spPlayer') || !test.sections.length) return;
  const icon = name => '<svg class="sp-icon" aria-hidden="true"><use href="/static/vendor/lucide/desk.svg#' + name + '"/></svg>';
  const reviewing = () => document.body.classList.contains('result-mode');
  const submit = $('#submitBtn');
  const back = $('[data-practice-back]');
  const questions = $('#sectionsRoot');
  const tabs = $('#sectionTabs');
  const chips = new Map($$('#questionNav .q-chip').map(chip => [chip.dataset.id, chip]));
  const path = highlightPath(window.PracticeAccount, paperResume);

  function remember() {
    if (reviewing()) return;
    try { paperResume?.capture(); }
    catch { practiceShellController.setStatus('保存失败，点击重试', 'error'); }
  }

  function stop() {
    if (listeningClipPlayer) listeningClipPlayer.cancel();
    else audio.pause();
    remember();
  }

  // On iPad keep one media timeline. Only attenuate this page's output.
  // The session is created by a user gesture, never by loading a draft.
  function tabletOutput(media, mute, range, play, capture, message) {
    const pad = /iPad/.test(navigator.userAgent) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!pad || !Context || new URL(media.currentSrc || media.src, location.href).origin !== location.origin)
      return null;
    let context, gain, source;
    let muted = media.muted, level = media.volume || 1;
    const output = {get muted() { return muted; }, get level() { return level; }};
    function unavailable() {
      if (!media.paused) media.pause();
      message.hidden = false;
      message.textContent = '音频输出未就绪，请用设备音量键调节后再点播放。';
    }
    function apply() {
      gain.gain.value = muted ? 0 : level;
      // A restored draft may have been silenced before the controls were ready.
      // Clear native mute only once the zero-gain output has been connected.
      if (media.muted) media.muted = false;
    }
    function connect() {
      try {
        if (!source) {
          context = new Context();
          gain = context.createGain();
          gain.gain.value = muted ? 0 : level;
          gain.connect(context.destination);
          source = context.createMediaElementSource(media);
          source.connect(gain);
        }
        apply();
        if (context.state !== 'running') context.resume().catch(unavailable);
        return true;
      } catch {
        if (!source && context) context.close().catch(() => {});
        unavailable();
        return false;
      }
    }
    function change(nextMute, nextLevel) {
      if (!connect()) return;
      muted = nextMute;
      level = nextLevel;
      apply();
      media.dispatchEvent(new Event('volumechange'));
      capture();
    }
    mute.onclick = () => change(!muted, level);
    range.oninput = () => {
      const v = Number(range.value);
      change(v === 0, v || level);
    };
    play.addEventListener('click', e => {
      if (media.paused && !connect()) e.stopImmediatePropagation();
    }, true);
    // Review clip buttons use the same element and can resume it after backgrounding.
    media.addEventListener('play', () => {
      if (source && context.state !== 'running') context.resume().catch(unavailable);
    });
    addEventListener('pagehide', e => {
      if (!e.persisted && context) context.close().catch(() => {});
    });
    return output;
  }

  function bindPlayer() {
    const player = $('#spPlayer');
    const play = $('#spPlay');
    const [seek, volume] = player.querySelectorAll('input');
    seek.id = 'spSeek';
    volume.id = 'spVolume';
    play.insertAdjacentHTML('afterend', '<button id="spRewind" aria-label="回退 5 秒" title="回退 5 秒">' +
      icon('RotateCcw') + '<span>5</span></button>');
    const mute = $('#spMute');
    mute.insertAdjacentHTML('beforebegin',
      '<select id="spRate" aria-label="播放倍速" title="播放倍速">' +
      playbackRates.map(n => '<option value="' + n + '">' + n + '×</option>').join('') + '</select>');
    const rate = $('#spRate'), retry = $('#spRetry'), status = $('#spAudioStatus');
    const rewind = $('#spRewind');
    bindPlayback(audio, rate, restoredPlayback, remember);
    const outputMessage = document.createElement('span');
    outputMessage.hidden = true;
    outputMessage.setAttribute('role', 'alert');
    const output = tabletOutput(audio, mute, volume, play, remember, outputMessage);
    if (output) {
      SagePaper.tabletVolume = output;
      status.after(outputMessage);
      play.addEventListener('click', () => { outputMessage.hidden = true; });
    }
    rewind.onclick = () => {
      listeningClipPlayer?.cancel({pauseAudio:false});
      audio.currentTime = rewindPosition(audio.currentTime);
    };

    // paper.js continues to draw its waveform, clock, play icon and volume.
    // A retry reloads the same element and waits for an explicit play gesture.
    let source = audio.src, failed = false, buffering = false, attempt = 0;
    let position = audio.currentTime || 0;
    const track = document.body.hasAttribute('data-desktop-listening') &&
      typeof deskTrack !== 'undefined' ? deskTrack : null;
    function update(event) {
      if (source !== audio.src) {
        source = audio.src;
        attempt++;
        failed = buffering = false;
        position = 0;
        $('#audioGuidanceStatus').textContent = '';
      }
      if (event?.type === 'waiting') buffering = true;
      if (audio.paused || audio.readyState >= 3) buffering = false;
      const error = !!failed || !!audio.error || !!track?.timedOut();
      const ready = audio.readyState >= 1 && Number.isFinite(audio.duration) && audio.duration > 0;
      if (!error && ready && !audio.seeking) position = audio.currentTime;
      rewind.disabled = seek.disabled = !ready || error;
      retry.hidden = !error;
      const state = track?.timedOut() ? '音频加载超时' : failed === 'timeout' ? '重试超时' : error ? '加载失败' : !ready ? '加载中' : buffering ? '缓冲中' :
        audio.ended ? '已播完' : !audio.paused ? '播放中' : audio.currentTime > 0 ? '已暂停' : '待播放';
      const text = sectionName(test.sections[activeSectionIndex]) + ' · ' + state;
      if (status.textContent !== text) status.textContent = text;
      status.dataset.error = String(error);
      const pressed = String(output?.muted ?? audio.muted);
      if (mute.getAttribute('aria-pressed') !== pressed) mute.setAttribute('aria-pressed', pressed);
      seek.setAttribute('aria-valuetext', formatClock(audio.currentTime) + ' / ' + (ready ? formatClock(audio.duration) : '--:--'));
    }
    retry.onclick = () => {
      const fallback = track?.retry(position);
      if (fallback) source = audio.src;
      const time = fallback ? fallback.time : position;
      const token = ++attempt;
      listeningClipPlayer?.cancel();
      failed = false;
      $('#audioGuidanceStatus').textContent = '';
      const seekOnLoad = () => {
        if (token === attempt && source === audio.src && Number.isFinite(audio.duration)) {
          audio.currentTime = Math.min(time, audio.duration);
        }
      };
      // A failed phase can leave a native default start position even when
      // the paper was at zero. Explicitly restore zero on the exact reload.
      if (time > 0 || fallback) audio.addEventListener('loadedmetadata', seekOnLoad, {once:true});
      // The desktop retry guard must invalidate the same token as the deferred seek.
      if (document.body.hasAttribute('data-desktop-listening')) SagePaper.onListeningRetry?.(timeout => {
        audio.removeEventListener('loadedmetadata', seekOnLoad);
        if (token !== attempt || source !== audio.src) return;
        attempt++;
        position = time;
        failed = timeout ? 'timeout' : true;
        update();
      });
      audio.load();
      if (fallback) audio.currentTime = time;
      update();
    };
    play.onclick = async () => {
      if (audio.error || failed || track?.timedOut()) return retry.click();
      if (!audio.paused) return audio.pause();
      const token = ++attempt;
      try { await audio.play(); }
      catch (err) {
        if (token !== attempt || err.name === 'AbortError') return;
        if (output && err.name === 'NotAllowedError' && !audio.error) {
          outputMessage.hidden = false;
          outputMessage.textContent = '播放已暂停，请再点一次播放。';
          update();
          return;
        }
        failed = true;
        update();
      }
    };
    for (const name of ['emptied','loadstart','loadedmetadata','durationchange','waiting','canplay','play',
                         'playing','pause','ended','seeked','timeupdate','volumechange','error']) {
      audio.addEventListener(name, update);
    }
    if (track) audio.addEventListener('deskseektimeout',update);
    addEventListener('pagehide', stop);
    document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
    $('#resetBtn')?.addEventListener('click', stop, true);
    update();
    return update;
  }

  function dialog(id, title) {
    const box = document.createElement('dialog');
    box.id = id;
    box.className = 'lv-dialog';
    box.setAttribute('aria-labelledby', id + 'Title');
    box.innerHTML = '<h2 id="' + id + 'Title"></h2>';
    box.firstChild.textContent = title;
    box.onclose = () => box.remove();
    document.body.append(box);
    return box;
  }

  function bindHighlights() {
    if (!path) return;
    window.__SELECTION_HIGHLIGHT_PATH__ = path;
    const script = document.createElement('script');
    script.src = '/static/js/selection-highlight.js';
    script.onload = () => { $('#spHint').hidden = false; };
    document.head.append(script);
    $('#spHint').onclick = () => {
      const box = dialog('spGuide', '划词与高亮');
      box.insertAdjacentHTML('beforeend',
        '<p>选中题目里的文字，再点「高亮」。触屏上可长按选词，拖动选区。</p>' +
        '<p>点已高亮的文字可取消标记。高亮仅保存在本机本轮练习中。</p>' +
        '<footer><button class="lv-primary" autofocus>知道了</button></footer>');
      box.querySelector('button').onclick = () => box.close();
      box.showModal();
    };
    questions.addEventListener('click', event => {
      const label = event.target.closest('label');
      const selection = getSelection();
      if (label && !event.target.matches('input') && selection && !selection.isCollapsed &&
          label.contains(selection.anchorNode)) event.preventDefault();
    }, true);
  }

  function setupBar() {
    const bar = document.createElement('div');
    bar.id = 'spListeningBar';
    $('.page').prepend(bar);
    bar.append(tabs);
    bar.insertAdjacentHTML('beforeend',
      '<span id="spScope"></span><span id="spAudioStatus" role="status"></span>' +
      '<button id="spRetry" hidden>重试</button>' +
      '<button id="spHint" hidden title="划词与高亮" aria-label="划词与高亮">' + icon('Highlighter') + '<span>选词高亮</span></button>');
    // The original transcript and analysis remain independent scroll panes.
    // On phones give each the full width after the paper enters review.
    bar.insertAdjacentHTML('beforeend',
      '<div id="spReviewTabs"><button data-pane="analysis" aria-pressed="true">解析</button>' +
      '<button data-pane="transcript" aria-pressed="false">原文</button></div>');
    $('#spReviewTabs').onclick = event => {
      const pane = event.target.dataset.pane;
      if (!pane || !reviewing()) return;
      document.body.dataset.listeningPane = pane;
      for (const btn of $('#spReviewTabs').children) btn.setAttribute('aria-pressed', String(btn.dataset.pane === pane));
    };
    for (const [i, tab] of [...tabs.children].entries()) {
      const name = sectionName(test.sections[i]);
      tab.title = name + ' · ' + test.sections[i].question_name;
      tab.setAttribute('aria-label', name);
      tab.textContent = name;
      tab.dataset.number = name[0] + test.sections[i].section;
    }
    back.title = pageParams.get('practice_return')?.includes('#library-listening') ? '返回题库' : '返回学习桌';
    back.setAttribute('aria-label', back.title);
    $('#practiceExitDialog p').textContent = '答案、待回看标记和播放进度保存在本机。使用同一账号和浏览器重新打开，可继续答题。';
    if (document.body.hasAttribute('data-desktop-listening')) {
      $('#practiceExitDialog p').textContent = '草稿和播放进度只在这台电脑上，换设备看不到，请在这里做完并交卷。返回学习桌后可以继续作答，完全退出应用会清除草稿。';
    }
    $('#spProgress').append($('#spActions'));
    $('#spActions').prepend('本机');
    $('#spProgress').insertAdjacentHTML('afterend',
      '<button id="spOverview" title="答题卡" aria-label="答题卡">' + icon('List') + '<span>题卡</span></button>');
    $('#spOverview').onclick = () => showCard(false);
    $('#previousQuestion').innerHTML = icon('ChevronLeft') + '<span>上一题</span>';
    $('#nextQuestion').innerHTML = '<span>下一题</span>' + icon('ChevronRight');
    for (const [selector, label] of [['#previousQuestion','上一题'],['#nextQuestion','下一题'],['#toggleQuestionFlag','待回看']]) {
      $(selector).setAttribute('aria-label', label);
      $(selector).title = label;
    }
    for (const panel of [questions, $('#spReview'), $('#transcriptPanel')]) panel.tabIndex = 0;
    questions.setAttribute('aria-label', '听力题目');
  }

  function showCard(checking) {
    if (reviewing() || submit.disabled || $('#spCheck,#spCard') || paperResume?.delivery?.waiting()) return;
    if (checking) stop();
    const groups = questionList(test.sections, answerSnapshot(), flaggedQuestions);
    const items = groups.flatMap(g => g.items);
    const blank = items.filter(q => !q.answered).length;
    const marked = items.filter(q => q.flagged).length;
    const box = dialog(checking ? 'spCheck' : 'spCard',
      checking ? (blank ? '还有 ' + blank + ' 题未答' : '确认交卷？') : '答题卡');
    const summary = document.createElement('p');
    for (const text of ['已答 ' + (items.length - blank) + ' / ' + items.length,
                        '未答 ' + blank, '待回看 ' + marked, '用时 ' + $('#timerValue').textContent]) {
      const label = document.createElement('span');
      label.textContent = text;
      summary.append(label);
    }
    box.append(summary);
    const grid = document.createElement('div');
    grid.className = 'lv-grid';
    for (const group of groups) {
      const heading = document.createElement('h3');
      heading.textContent = group.label;
      grid.append(heading);
      for (const q of group.items) {
        const chip = document.createElement('button');
        chip.dataset.question = q.id;
        chip.textContent = q.number;
        chip.classList.toggle('is-filled', q.answered);
        chip.classList.toggle('is-flagged', q.flagged);
        if (q.id === currentQuestionId) chip.setAttribute('aria-current', 'true');
        chip.setAttribute('aria-label', '第 ' + q.number + ' 题，' +
          (q.answered ? '已答' : '未答') + (q.flagged ? '，待回看' : ''));
        grid.append(chip);
      }
    }
    box.append(grid);
    box.insertAdjacentHTML('beforeend',
      '<div class="lv-key"><span>未答</span><span>已答</span><span>待回看</span></div>' +
      '<footer><button autofocus id="spReturn">' + (checking ? '返回检查' : '继续答题') + '</button>' +
      (checking ? '<button class="lv-primary" id="spConfirm">确认交卷</button>' : '') + '</footer>');
    box.onclick = event => {
      const button = event.target.closest('button');
      if (!button || !box.open) return;
      box.close();
      if (button.dataset.question) chips.get(button.dataset.question)?.click();
      else if (button.id === 'spConfirm') submitListening();
    };
    box.showModal();
  }

  function bindReturn() {
    const exit = $('#practiceExitDialog');
    const url = location.href;
    function requestReturn(event) {
      stop();
      if (reviewing() || !exit.showModal || practiceShellController.context.returning) return;
      if (event.type === 'popstate') {
        if (!event.state?.practiceBase || !history.state?.practiceBase || location.href !== url) return;
        // Re-arm only the just-consumed guard, including after repeated cancels.
        history.pushState({practiceGuard:true}, '', url);
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      $('#spCheck,#spCard,#spGuide')?.close();
      if (!exit.open && !submit.disabled && !paperResume?.delivery?.waiting()) exit.showModal();
    }
    back.addEventListener('click', requestReturn, true);
    SagePaper.listeningBack = requestReturn;

    // A debounce that started before the last edit may still own the shell's
    // in-flight promise. Queue the final snapshot under the original round lock
    // and wait for it before allowing the shell to navigate.
    const confirm = exit.querySelector('[data-practice-exit-confirm]');
    confirm.addEventListener('click', async event => {
      if (reviewing()) return;
      event.stopImmediatePropagation();
      if (confirm.disabled) return;
      confirm.disabled = true;
      try {
        const sent = practiceShellController.version();
        const saved = await persistAnswers('exit');
        if (!saved) {
          practiceShellController.setStatus('保存失败，点击重试', 'error');
          exit.close();
          return;
        }
        if (!exit.open) return;
        practiceShellController.markSaved(sent);
        exit.close();
        await practiceShellController.leave('back');
      } finally {
        confirm.disabled = false;
      }
    }, true);
  }

  function bindNavigation(updatePlayer) {
    const parts = test.id.match(/^(ielts|jfdr)(\d+)_test(\d+)$/);
    const name = (parts[1] === 'ielts' ? '剑雅 ' : '9分达人 ') + parts[2];
    const title = $('#spTop h1');
    title.insertAdjacentHTML('afterend', '<span id="spMaterial"></span>');
    $('#spMaterial').textContent = name + ' · T' + parts[3];
    const byId = new Map();
    // Keep terminal punctuation with the blank even if the line wraps.
    for (const blank of $$('#sectionsRoot .practice-form .inline-answer')) {
      const next = blank.nextSibling;
      if (next?.nodeType !== Node.TEXT_NODE) continue;
      const match = next.data.match(/^\s*([.,!?:;。！？，；：])/);
      if (match) {
        blank.append(match[1]);
        next.deleteData(0, match[0].length);
      }
    }
    for (const unit of $$('#sectionsRoot .answer-unit')) {
      for (const id of unit.dataset.id.split(',')) byId.set(id, unit);
    }

    function updatePosition() {
      const section = test.sections[activeSectionIndex];
      const list = section.groups.flatMap(g => g.questions || []);
      title.textContent = name + '  /  Test ' + parts[3] + '  /  听力' +
        (reviewing() ? '复盘' : ' ' + sectionName(section));
      $('#spScope').textContent = (listeningTaskId ? '作业' : '自主练习') +
        ' · 第 ' + list[0].number + '–' + list[list.length - 1].number + ' 题';
      for (const [index, tab] of [...tabs.children].entries()) {
        tab.setAttribute('aria-pressed', String(activeSectionIndex === index));
      }
      if (reviewing()) {
        $('#nextQuestion').removeAttribute('aria-label');
        $('#nextQuestion').removeAttribute('title');
        return;
      }
      const current = byId.get(currentQuestionId);
      for (const node of $$('#sectionsRoot .lv-current')) node.classList.remove('lv-current');
      current?.classList.add('lv-current');
      const buttons = [...chips.values()];
      $('#previousQuestion').disabled = buttons[0] === chips.get(currentQuestionId);
      $('#nextQuestion').disabled = buttons[buttons.length - 1] === chips.get(currentQuestionId);
    }

    const refresh = SagePaper.refresh;
    let frame;
    SagePaper.refresh = () => {
      updatePlayer();
      refresh();
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(updatePosition);
    };
    // Only a direct tab click needs to choose a question. Jumps from chips
    // already carry a specific ID, including both IDs of shared answers.
    tabs.addEventListener('click', event => {
      const tab = event.target.closest('[data-index]');
      if (!tab || reviewing()) return;
      event.stopPropagation();
      const index = Number(tab.dataset.index);
      if (activeSectionIndex === index) return;
      questionFocusRevision++;
      const first = test.sections[index].groups.flatMap(g => g.questions || [])[0];
      currentQuestionId = String(first.id || first.number);
      switchSection(index, false);
      questions.scrollTop = 0;
      remember();
    }, true);
    // WebKit can change a label's radio/checkbox without focusing it.
    function activate(event) {
      const unit = event.target.closest('.answer-unit');
      if (!unit || reviewing()) return;
      const id = questionIdForFocusedUnit(unit);
      if (id === currentQuestionId) return;
      questionFocusRevision++;
      currentQuestionId = id;
      syncQuestionNav();
    }
    for (const name of ['input','change','click']) questions.addEventListener(name, activate, true);
    $('#toggleQuestionFlag').addEventListener('click', () => practiceShellController.flush('flag'));
    $('#spBottom').addEventListener('click', remember);
    const locate = SagePaper.locate;
    function revealCell() {
      if (reviewing()) return;
      const unit = byId.get(currentQuestionId);
      const wrap = unit?.closest('.table-wrap');
      if (!wrap) return;
      const rect = unit.getBoundingClientRect(), bounds = wrap.getBoundingClientRect();
      if (rect.left < bounds.left || rect.right > bounds.right) {
        wrap.scrollLeft += (rect.left + rect.right - bounds.left - bounds.right) / 2;
      }
    }
    SagePaper.locate = target => {
      locate(target);
      revealCell();
      remember();
    };
    addEventListener('resize', () => {
      SagePaper.refresh();
      requestAnimationFrame(revealCell);
    });
    SagePaper.refresh();
    requestAnimationFrame(revealCell);
  }

  setupBar();
  bindNavigation(bindPlayer());
  bindHighlights();
  bindReturn();
  // Capture above paper.js's incomplete-only prompt, then call the original
  // handler directly on confirmation instead of replaying its click.
  $('#spTop').addEventListener('click', event => {
    if (!submit.contains(event.target)) return;
    event.preventDefault();
    event.stopPropagation();
    showCard(true);
  }, true);
  submit.dataset.listeningReady = 'true';
})();
