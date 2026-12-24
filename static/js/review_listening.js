// Only the submitted paper supplies the answer timing and transcript. Seconds
// here refer to the served Section audio, never raw question times or ms.
(() => {
  'use strict';

  const text = value => typeof value === 'string' ? value.trim() : '';
  const interval = (start, end) => Number.isFinite(start) && Number.isFinite(end) && start >= 0 && end > start;
  const rows = list => Array.isArray(list) ? list : [];
  const unavailable = reason => ({reason, sentences: []});

  // Both the contextual clip and the sentence tool require the same paper,
  // Section track and calibrated timeline. A plausible range alone is not enough.
  function resolve({material, source, section, q, audio} = {}) {
    const timeline = section?.audio_timeline;
    const review = q?.audio_review;
    const number = section?.section;
    if (source !== 'idictation_xyy' || typeof material !== 'string' ||
        !/^ielts[1-9]\d*_test[1-9]\d*$/.test(material) ||
        ![1, 2, 3, 4, '1', '2', '3', '4'].includes(number) ||
        section.audio !== material + '_s' + number + '.mp3' ||
        (audio && !text(audio.src).split(/[?#]/, 1)[0].endsWith('/' + section.audio)) ||
        timeline?.available !== true || review?.available !== true ||
        !['sidecar_current', 'source_original'].includes(timeline.basis) ||
        timeline.basis !== review.basis || !text(timeline.fingerprint) ||
        timeline.fingerprint !== review.timeline_fingerprint ||
        !interval(review.start, review.end)) {
      return unavailable('本题暂无可靠的答案句定位，可在原文中核对。');
    }
    const model = answerSentences(q, section);
    if (audio?.error || (audio?.readyState >= 1 && (!Number.isFinite(audio.duration) ||
        review.answer_end > audio.duration || (model.expectedDuration != null &&
        Math.abs(audio.duration - model.expectedDuration) > 0.75)))) {
      return unavailable('请重试音频或查看原文。');
    }
    return model;
  }

  function answerSentences(q, section) {
    const review = q?.audio_review;
    const timeline = section?.audio_timeline;
    if (review?.available !== true || timeline?.available === false) {
      return unavailable('本题暂无可靠的答案句定位，可在原文中核对。');
    }
    const {answer_start: start, answer_end: end, timeline_fingerprint: fingerprint} = review;
    const expectedDuration = review.expected_duration ?? timeline?.expected_duration ?? null;
    if ((fingerprint && timeline?.fingerprint && fingerprint !== timeline.fingerprint) ||
        (review.basis && timeline?.basis && review.basis !== timeline.basis) ||
        (expectedDuration !== null && (!Number.isFinite(expectedDuration) || expectedDuration <= 0 || end > expectedDuration)) ||
        (timeline?.expected_duration != null && timeline.expected_duration !== expectedDuration)) {
      return unavailable('本题定位与当前音轨版本不符，暂不能精听。');
    }
    if (!interval(start, end) || ((review.start != null || review.end != null) &&
        (!interval(review.start, review.end) || review.start > start || review.end < end))) {
      return unavailable('只有题目片段，缺少准确的答案句起止时间。');
    }
    // An answer may span several disjoint rows. Both bounds AND the mapped
    // evidence must agree. Never include a neighbouring sentence in a gap.
    const evidence = new Map();
    for (const item of rows(review.evidence)) {
      if (text(item?.text)) evidence.set(text(item.text), text(item.translation));
    }
    const sentences = rows(section?.transcript)
      .filter(r => interval(r?.start, r?.end) && r.start >= start && r.end <= end && evidence.has(text(r.en)))
      .map(r => ({start: r.start, end: r.end, en: text(r.en), cn: text(r.cn) || evidence.get(text(r.en))}))
      .sort((a, b) => a.start - b.start);
    if (!sentences.length || sentences[0].start !== start || sentences[sentences.length - 1].end !== end ||
        new Set(sentences.map(r => r.en)).size !== evidence.size) {
      return unavailable('本题原文与答案句时间未对齐，可在原文中核对。');
    }
    return {sentences, expectedDuration};
  }

  // Reuse the paper's element and the strict clip engine. The temporary
  // controller has its own status channel and detaches all its listeners on
  // close. It never calls switchSection(), which would redraw the review.
  function playback({audio, player, sectionIndex, expectedDuration, clip, update, active}) {
    const savedRate = audio.playbackRate;
    const source = audio.src;
    const events = new AbortController();
    const on = (name, fn, options) => audio.addEventListener(name, fn, {...options, signal: events.signal});
    let current, loop = false, speed = 1, timer, disposed = false;
    player.cancel();
    const media = {
      addEventListener: on,
      pause: () => audio.pause(),
      play() {
        if (!valid()) return stop();
        audio.playbackRate = speed;
        return audio.play();
      },
      get currentTime() { return audio.currentTime; },
      set currentTime(value) { if (valid()) audio.currentTime = value; },
      get readyState() { return audio.readyState; },
      get paused() { return audio.paused; },
      get duration() { return audio.duration; },
      get playbackRate() { return audio.playbackRate; }
    };
    const valid = () => !disposed && active() && source === audio.src;
    const controller = clip.create({audio: media, onStatus(message, tone) {
      if (!current || disposed) return;
      if (tone === 'error') return stop(message, true);
      if (!controller.state().boundary) {
        if (loop && valid()) return play(current);
        stop('本句已播完，可以重听。');
      }
    }});
    function stop(message = '', error = false) {
      clearTimeout(timer);
      current = null;
      controller.cancel();
      update({playing: false, message, error});
    }
    function play(sentence) {
      if (!valid()) return stop('音轨已切换，请重新进入精听。', true);
      if (audio.error) return stop('音频加载失败，请关闭精听并重试音频。', true);
      clearTimeout(timer);
      current = sentence;
      update({playing: true, message: '正在加载本句…'});
      timer = setTimeout(() => stop('音频加载超时，请重试。', true), 15000);
      controller.playWindow({...sentence, sectionIndex, expectedDuration, strict: true, label: '答案句'});
    }
    on('playing', () => {
      if (!current) return;
      if (!valid()) return stop();
      clearTimeout(timer);
      update({playing: true, message: loop ? '正在循环本句' : '正在播放本句'});
    });
    on('emptied', () => { if (current) stop('音轨已变化，请重新进入精听。', true); });
    on('seeked', () => {
      // A headset or system media control can still seek behind a modal.
      if (current && (!valid() || audio.currentTime < current.start - .05 || audio.currentTime > current.end)) {
        stop('已离开本句范围，请点击重听。');
      }
    });
    on('pause', () => {
      if (current && audio.paused && !audio.ended && controller.state().boundary) stop('本句已停止。');
    });
    return {
      play, stop,
      setLoop(value) { loop = value; },
      setRate(value) { speed = value; audio.playbackRate = speed; },
      get playing() { return !!current; },
      dispose() {
        if (disposed) return;
        disposed = true;
        events.abort();
        stop();
        audio.playbackRate = savedRate;
      }
    };
  }

  const icon = name => '<svg aria-hidden="true" class="sp-icon"><use href="/static/vendor/lucide/desk.svg#' + name + '"/></svg>';
  const clock = seconds => {
    const tenth = Math.round(seconds * 10);
    return Math.floor(tenth / 600) + ':' + String(Math.floor(tenth / 10) % 60).padStart(2, '0') + '.' + tenth % 10;
  };

  function markup() {
    return '<div class="lr-title"><h2 id="lrTitle">精听答案句</h2><button data-lr="close" aria-label="关闭精听">' + icon('X') + '</button></div>' +
      '<div class="lr-track">' +
        '<div class="lr-row"><strong data-lr="position"></strong><span data-lr="range"></span></div>' +
        '<progress data-lr="progress" max="1" value="0" aria-label="本句播放进度"></progress>' +
        '<div class="lr-controls"><button data-lr="play" autofocus></button>' +
          '<button data-lr="loop" aria-pressed="false">' + icon('RotateCcw') + '循环</button>' +
          '<select data-lr="rate" aria-label="精听倍速"><option value="0.5">0.5×</option><option value="0.75">0.75×</option>' +
          '<option value="0.85">0.85×</option><option value="1" selected>1×</option><option value="1.25">1.25×</option></select></div>' +
        '<div data-lr="status" role="status"></div></div>' +
      '<label class="lr-label" for="lrInput">听写本句</label>' +
      '<textarea id="lrInput" data-lr="input" rows="3" maxlength="1200" autocomplete="off" spellcheck="false" autocorrect="off" autocapitalize="off" placeholder="先盲听，再写下听到的英文"></textarea>' +
      '<div class="lr-actions"><button data-lr="check">逐词核对</button><button data-lr="reveal" aria-expanded="false">显示原文</button></div>' +
      '<div data-lr="answer" role="status" hidden></div>' +
      '<div class="lr-footer"><small>听写仅在本次精听中保留</small><div><button data-lr="prev">上一句</button><button data-lr="next">下一句</button></div></div>';
  }

  function showText(box, sentence, typed, compare) {
    const original = document.createElement('p');
    original.lang = 'en';
    if (!typed) {
      original.textContent = sentence.en;
    } else {
      const {total, matched, tokens} = compare(sentence.en, typed);
      const extras = compare(typed, '').total - matched;
      const summary = document.createElement('strong');
      summary.textContent = '匹配 ' + matched + ' / ' + total + ' 词' +
        (extras ? ' · 输入中有 ' + extras + ' 词未匹配' : '') + (matched < total ? ' · 标黄处再听一次' : '');
      box.append(summary);
      // Preserve the original punctuation and case while marking missed words.
      let end = 0, index = 0;
      for (const match of sentence.en.matchAll(/[a-z0-9]+(?:['‘’]+[a-z0-9]+)*/gi)) {
        original.append(sentence.en.slice(end, match.index));
        const word = document.createElement(tokens[index++]?.heard ? 'span' : 'mark');
        word.textContent = match[0];
        original.append(word);
        end = match.index + match[0].length;
      }
      original.append(sentence.en.slice(end));
    }
    box.append(original);
    if (sentence.cn) {
      const translation = document.createElement('div');
      translation.textContent = sentence.cn;
      box.append(translation);
    }
  }

  function openDialog({q, audio, player, sectionIndex, addWords}, model) {
    const dialog = document.createElement('dialog');
    dialog.className = 'lr-dialog';
    dialog.dataset.lr = 'dialog';
    dialog.setAttribute('aria-labelledby', 'lrTitle');
    dialog.innerHTML = markup();
    document.body.append(dialog);
    const get = name => dialog.querySelector('[data-lr="' + name + '"]');
    const input = get('input'), answer = get('answer'), {sentences} = model;
    const drafts = [];
    let index = 0, closed = false, played = false;
    const active = () => dialog.open && !document.hidden && !window.PracticeAccount?.stale;
    const session = playback({
      audio, player, sectionIndex, expectedDuration: model.expectedDuration, active,
      clip: window.ListeningClipPlayer,
      update({playing, message, error}) {
        get('play').innerHTML = playing ? icon('Pause') + '停止' : icon('Play') + (played ? '重听本句' : '播放本句');
        get('status').textContent = playing && (audio.muted || audio.volume === 0)
          ? '播放器已静音，请先关闭精听并调整音量。' : message;
        get('status').classList.toggle('lr-error', !!error);
      }
    });
    function reveal(show, typed) {
      answer.textContent = '';
      answer.hidden = !show;
      get('reveal').textContent = show ? '隐藏原文' : '显示原文';
      get('reveal').setAttribute('aria-expanded', String(show));
      if (show) {
        showText(answer, sentences[index], typed, window.ListeningIntensive.compareWords);
        addWords?.(answer, sentences[index].en);
      }
    }
    function select(i) {
      if (!sentences[i]) return;
      drafts[index] = input.value;
      index = i;
      played = false;
      session.stop('先听录音，原文已隐藏。');
      input.value = drafts[i] || '';
      reveal(false);
      const sentence = sentences[i];
      get('progress').value = 0;
      get('position').textContent = '第 ' + q.number + ' 题 · 第 ' + (i + 1) + ' / ' + sentences.length + ' 句';
      get('range').textContent = clock(sentence.start) + ' – ' + clock(sentence.end);
      get('prev').parentElement.hidden = sentences.length === 1;
      get('prev').disabled = i === 0;
      get('next').disabled = i === sentences.length - 1;
      get('check').disabled = !input.value.trim();
    }
    function progress() {
      if (!session.playing) return;
      const {start, end} = sentences[index];
      get('progress').value = (audio.currentTime - start) / (end - start);
    }
    function pauseHidden() { if (document.hidden) session.stop('已暂停，请点击重听。'); }
    function close() {
      if (closed) return;
      closed = true;
      session.dispose();
      audio.removeEventListener('timeupdate', progress);
      document.removeEventListener('visibilitychange', pauseHidden);
      window.removeEventListener('pagehide', close);
      if (dialog.open) dialog.close();
      dialog.remove();
    }
    get('play').onclick = () => {
      if (session.playing) return session.stop('本句已停止。');
      played = true;
      get('progress').value = 0;
      session.play(sentences[index]);
    };
    get('loop').onclick = event => {
      const loop = event.currentTarget.getAttribute('aria-pressed') !== 'true';
      event.currentTarget.setAttribute('aria-pressed', String(loop));
      session.setLoop(loop);
      if (session.playing) get('status').textContent = loop ? '正在循环本句' : '本句结束后停止';
    };
    get('rate').onchange = event => session.setRate(Number(event.target.value));
    get('prev').onclick = () => select(index - 1);
    get('next').onclick = () => select(index + 1);
    input.oninput = () => { reveal(false); get('check').disabled = !input.value.trim(); };
    get('check').onclick = () => reveal(true, input.value.trim());
    get('reveal').onclick = () => reveal(answer.hidden);
    get('close').onclick = close;
    dialog.oncancel = close;
    dialog.onclose = close;
    audio.addEventListener('timeupdate', progress);
    document.addEventListener('visibilitychange', pauseHidden);
    window.addEventListener('pagehide', close);
    select(0);
    dialog.showModal();
    return close;
  }

  function mount(options) {
    const {box, q, sectionIndex, audio, player} = options;
    if (!audio?.src || !player || typeof window.ListeningClipPlayer?.create !== 'function' ||
        typeof window.ListeningIntensive?.compareWords !== 'function' ||
        typeof globalThis.HTMLDialogElement?.prototype?.showModal !== 'function' ||
        (q.sectionIndex != null && q.sectionIndex !== sectionIndex)) return;
    // The optional button can return after a successful retry. Keep text study intact.
    const {reason} = resolve({...options, audio: undefined});
    const notice = document.createElement('span');
    if (reason) {
      notice.dataset.lr = 'fallback';
      notice.textContent = reason;
      box.append(notice);
      return () => notice.remove();
    }
    let close;
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.lr = 'open';
    button.innerHTML = icon('Headphones') + '精听答案句';
    button.setAttribute('aria-haspopup', 'dialog');
    button.onclick = () => {
      if (window.PracticeAccount?.stale) return;
      close?.();
      const current = resolve(options);
      if (current.reason) {
        notice.dataset.lr = 'fallback';
        notice.textContent = current.reason;
        button.replaceWith(notice);
        return;
      }
      close = openDialog(options, current);
    };
    function sync() {
      if (resolve(options).sentences.length) {
        if (!button.parentNode) box.append(button);
        notice.remove();
      } else button.remove();
    }
    const events = new AbortController();
    for (const type of ['error', 'loadedmetadata', 'durationchange']) {
      audio.addEventListener(type, sync, {signal: events.signal});
    }
    sync();
    return () => { events.abort(); close?.(); button.remove(); notice.remove(); };
  }

  if (typeof module === 'object' && module.exports) module.exports = {resolve, answerSentences, playback, showText};
  else window.SageListeningReview = {mount, resolve};
})();
