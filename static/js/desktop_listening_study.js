// Online links belong only to a verified receipt. Preview clips use their own
// protocol and manual selections live for one dialog.
(() => {
  'use strict';
  const clean = text => typeof text === 'string' ? text.trim() : '';
  const clock = seconds => {
    const tenths = Math.round(seconds * 10);
    return Math.floor(tenths / 600) + ':' + String(Math.floor(tenths / 10) % 60).padStart(2, '0') + '.' + tenths % 10;
  };
  function verifiedClip({protocol, receipt, original, paper, section, id, src, duration}) {
    if (protocol !== 'sage-preview:' || !receipt || !id || !section ||
        !original?.material_version || original.material_version !== paper?.material_version ||
        original.id !== paper.id || !Number.isFinite(duration) || duration <= 0) return null;
    const meta = paper.offline_listening;
    const originalSection = original.sections?.find(s => s.section === section.section);
    if (!meta || meta.version !== original.material_version || !clean(meta.audio) || src !== meta.audio ||
        meta.audio !== section.audio || meta.audio !== originalSection?.audio ||
        !Number.isFinite(meta.duration) || meta.duration <= 0 || Math.abs(meta.duration - duration) > 0.75 ||
        !Object.hasOwn(meta.clips || {}, id)) return null;
    const clip = meta.clips[id];
    if (!clip || !Number.isFinite(clip.start) || !Number.isFinite(clip.end) ||
        clip.start < 0 || clip.start >= clip.end || clip.end > Math.min(duration, meta.duration) ||
        ![clip.en,clip.cn,clip.cue,clip.phrase].every(clean) || !clip.en.includes(clip.phrase)) return null;
    const question = s => s.groups.flatMap(g => g.questions || []).find(q => String(q.id) === id);
    const q = question(section), initial = question(originalSection);
    if (!q || !initial || initial.number !== q.number || initial.title !== q.title ||
        !clean(q.title).includes(clip.cue)) return null;
    const matches = (section.transcript || []).filter(line => clean(line?.en) === clean(clip.en));
    if (matches.length !== 1 || (matches[0].cn && clean(matches[0].cn) !== clean(clip.cn))) return null;
    return {...clip, index:section.transcript.indexOf(matches[0]), expectedDuration:meta.duration};
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {verifiedClip};
    return;
  }

  let dismiss;
  function currentClip(section) {
    if (location.protocol === 'https:')
      return window.DesktopListeningClips?.current(section,String(currentQuestionId),
        typeof deskTrack === 'undefined' ? null : deskTrack) ?? null;
    if (location.protocol !== 'sage-preview:' || audio.error || !audio.readyState ||
        !practiceContext.read_only || !document.body.classList.contains('result-mode')) return null;
    if (!clean(section?.audio)) return null;
    const url = URL.parse(section.audio, location.href)?.href;
    if (url !== audio.src || (audio.currentSrc && url !== audio.currentSrc)) return null;
    return verifiedClip({protocol:location.protocol, receipt:document.body.dataset.receipt,
      original:rawTest, paper:test, section, id:String(currentQuestionId), src:section.audio,
      duration:audio.duration});
  }

  const icon = name => '<svg class="sp-icon" aria-hidden="true"><use href="/static/vendor/lucide/desk.svg#' + name + '"/></svg>';
  const passage = clip => !!clip?.receipt && clip.kind === 'passage';
  const title = clip => passage(clip) ? '答案片段精听' : clip?.receipt ? '答案句精听' : clip ? '精听答案句' : '手动选段精听';
  const rowLabel = clip => '原文第 ' + (clip.index + 1) + (passage(clip) ? '–' + (clip.endIndex + 1) : '') + ' 句';

  function createDialog(clip) {
    const exact = !!clip, online = !!clip?.receipt;
    const dialog = document.createElement('dialog');
    dialog.className = 'dl-study';
    dialog.dataset.lr = 'dialog';
    dialog.dataset.mode = passage(clip) ? 'passage' : exact ? 'sentence' : 'manual';
    dialog.setAttribute('aria-labelledby','dlTitle');
    dialog.innerHTML = `
      <header><h2 id="dlTitle">${title(clip)}</h2>
        <span data-lr="position"></span>
        <button data-lr="mute"></button>
        <button data-lr="close" aria-label="关闭精听，返回原题">${icon('X')}<span>返回原题</span></button></header>
      <div class="dl-work">
        <section class="dl-write">
          <div class="dl-track">
            <div class="dl-clock"><strong data-lr="time"></strong><span data-lr="range"></span></div>
            <input data-lr="seek" type="range" step="0.1" aria-label="精听播放位置">
            <div class="dl-controls">
              <button data-lr="play" autofocus></button>
              <button data-lr="replay" title="从头重听">${icon('RotateCcw')}重听</button>
              <button data-lr="loop" aria-pressed="false">循环</button>
              <select data-lr="rate" aria-label="精听倍速">
                ${[0.5,0.75,0.85,1,1.25,1.5,1.75,2].map(rate => '<option value="'+rate+'">'+rate+'×</option>').join('')}
              </select>
            </div>
            ${exact ? '' : `<div class="dl-points"><button data-lr="a">设起点 A</button>
              <button data-lr="b">设终点 B</button><button data-lr="reset">清除选段</button></div>`}
            <div data-lr="status" role="status"></div>
          </div>
          <label for="dlInput">听写${passage(clip) ? '本段' : exact ? '本句' : '选段'}<small>关闭后清除 · 不计分</small></label>
          <textarea id="dlInput" data-lr="input" maxlength="1200" autocomplete="off" lang="en"
            autocorrect="off" spellcheck="false" placeholder="写下听到的英文"></textarea>
          <div class="dl-controls">${exact && window.ListeningIntensive?.compareWords ? '<button data-lr="check" disabled>逐词核对</button>' : ''}
            <button data-lr="reveal" aria-expanded="false" aria-controls="dlAnswer">显示原文</button>
          </div>
        </section>
        <section class="dl-read" aria-label="原文自查">
          <div class="dl-blind">${icon('Headphones')}<strong>原文已隐藏</strong>
            <span>${online ? '听写后可逐词核对，再对照交卷时的作答和正确答案。' : exact ? '听写后可对照原句、译文和同义替换。' : '设置起点 A 和终点 B 后，可循环复听并打开本节原文核对。'}</span></div>
          <div id="dlAnswer" data-lr="answer" tabindex="0" hidden></div>
        </section>
      </div>`;
    document.body.append(dialog);
    return dialog;
  }

  function showAnswer(box, clip, rows, typed, result) {
    function add(tag, value) {
      const node = document.createElement(tag);
      node.textContent = value;
      box.append(node);
      return node;
    }
    if (result) {
      const pair = add('dl','');
      pair.className = 'dl-attempt';
      const original = result.value?.trim() ? result.value : '未作答';
      for (const [title,value] of [['交卷原答',original],['正确答案',result.answer]]) {
        const group = document.createElement('div');
        const label = document.createElement('dt'), word = document.createElement('dd');
        label.textContent = title;
        word.textContent = value;
        group.append(label,word);
        pair.append(group);
      }
      if (isMiss(result)) pair.classList.add('dl-miss');
    }
    if (!clip) {
      add('h3','本节原文 · 自行核对');
      for (const line of rows) {
        add('p',line.en).lang = 'en';
        if (line.cn) add('div',line.cn);
      }
      return;
    }
    function marked(text, heard) {
      const line = add('p','');
      line.lang = 'en';
      let end = 0;
      for (const match of text.matchAll(/[a-z0-9]+(?:['‘’]+[a-z0-9]+)*/gi)) {
        line.append(text.slice(end,match.index));
        const word = document.createElement(heard(match[0]) ? 'span' : 'mark');
        word.textContent = match[0];
        line.append(word);
        end = match.index + match[0].length;
      }
      line.append(text.slice(end));
      return line;
    }
    add('h3',passage(clip) ? '答案片段 · ' + rowLabel(clip) : '答案原句');
    let tokens;
    if (typed) {
      const compare = ListeningIntensive.compareWords;
      const comparison = compare(clip.en,typed);
      const {matched,total} = comparison;
      tokens = comparison.tokens;
      const extra = compare(typed, '').total - matched;
      add('strong', '匹配 ' + matched + ' / ' + total + ' 词' + (extra ? ' · 另有 ' + extra + ' 词未匹配' : '') +
        (matched < total ? ' · 标黄处再听一次' : ''));
    }
    // Compare once across the whole interval. A repeated word in another
    // sentence must not consume the same word in the learner's dictation.
    let next = 0;
    const lines = clip.receipt && clip.rows ? clip.rows : [clip];
    lines.forEach((row,i) => {
      const line = typed ? marked(row.en,() => tokens[next++]?.heard) : add('p',row.en);
      line.lang = 'en';
      if (passage(clip)) line.dataset.line = String(clip.index + i + 1).padStart(2,'0');
      if (row.cn) add('div',row.cn);
    });
    if (clip.receipt) {
      if (typed) {
        add('h3','你的听写');
        // Keep the same matched subsequence on both sides, even for repeated words.
        const heard = tokens.filter(token => token.heard);
        let i = 0;
        marked(typed,word => {
          if (word.toLowerCase().replace(/[‘’]/g,"'") !== heard[i]?.word) return false;
          i++;
          return true;
        }).className = 'dl-dictation';
      }
      return;
    }
    add('h3','题干与录音中的同义替换');
    add('p',clip.cue + ' → ' + clip.phrase).lang = 'en';
  }

  function isMiss(result) {
    return ['incorrect','partial'].includes(result?.status) && !!result.value?.trim();
  }

  function open(entry, section, q, manual = false) {
    const account = window.PracticeAccount, questionId = String(q.id || q.number);
    if (!account || account.stale || questionId !== currentQuestionId || !audio.readyState || audio.error || !window.ListeningClipPlayer ||
        !Number.isFinite(audio.duration) || audio.duration <= 0 || document.querySelector('dialog[open]')) return;
    listeningClipPlayer?.cancel();
    audio.pause();
    const clip = manual ? null : currentClip(section);
    const dialog = createDialog(clip);
    const result = (clip?.receipt && clip.result) || latestResults?.find(row => resultIds(row).includes(questionId));
    if (isMiss(result)) {
      const original = document.createElement('div');
      original.className = 'dl-original';
      original.textContent = '交卷原答　' + result.value;
      dialog.querySelector('.dl-track').after(original);
    }
    const get = key => dialog.querySelector('[data-lr="'+key+'"]');
    const status = get('status'), seek = get('seek'), input = get('input'), answer = get('answer');
    const saved = {source:audio.src, time:audio.currentTime, rate:audio.playbackRate, muted:audio.muted, volume:audio.volume};
    let duration = audio.duration;
    const events = new AbortController();
    const on = (target,name,fn) => target.addEventListener(name,fn,{signal:events.signal});
    let a = clip?.start, b = clip?.end, loop = false, active = false, closed = false;
    let finished = false, target, issued, timeout;
    const start = () => a ?? 0;
    const end = () => b ?? duration;
    const position = () => target ?? audio.currentTime;
    const at = time => Math.abs(audio.currentTime - time) < .001;
    const track = typeof deskTrack === 'undefined' ? null : deskTrack;
    const sameSource = () => track ? track.same(saved.source) :
      audio.src === saved.source && (!audio.currentSrc || audio.currentSrc === saved.source);
    const receipt = document.body.dataset.receipt, owner = account.owner;
    const samePaper = () => window.PracticeAccount === account && !account.stale && account.owner === owner &&
      currentQuestionId === questionId && document.body.dataset.receipt === receipt;
    const valid = () => !closed && dialog.open && !document.hidden && samePaper() && sameSource();
    const control = (key,fn,name='click') => on(get(key),name,() => valid() ? fn() : close());
    function sameClip() {
      if (!clip) return true;
      const current = currentClip(section);
      if (clip.receipt) return current === clip;
      return current && ['start','end','index','en','cn','cue','phrase','expectedDuration'].every(key => current[key] === clip[key]);
    }
    // The existing clip engine owns the media boundary and rate-adjusted timer.
    // Its event handlers expire together, even when the window navigates away.
    const media = {
      addEventListener:(name,fn) => on(audio,name,event => {
        if (name === 'ended' && (!audio.ended || target != null)) return;
        fn(event);
      }),
      pause:() => { if (sameSource()) audio.pause(); },
      play:() => { if (valid()) return audio.play(); },
      get readyState() { return audio.readyState; },
      get duration() { return audio.duration; },
      get paused() { return audio.paused; },
      get playbackRate() { return audio.playbackRate; },
      get currentTime() { return audio.currentTime; },
      // playWindow validates the window after positioning. Never start a
      // second native seek here (including for sub-millisecond rounding).
      set currentTime(time) {
        if (audio.seeking || !at(time)) throw new Error('position_not_ready');
      }
    };
    const player = ListeningClipPlayer.create({audio:media, onStatus(message,tone) {
      if (!active) return;
      if (tone === 'error') return stop(message);
      if (player.state().boundary) return;
      if (loop && valid()) return play(start());
      finished = true;
      stop('已播完，可从头重听。');
    }});
    function paint() {
      const time = position();
      get('time').textContent = clock(time);
      seek.value = time;
      seek.style.setProperty('--played', 100 * (seek.value - seek.min) / (seek.max - seek.min) + '%');
      seek.setAttribute('aria-valuetext', clock(time));
      const label = active ? '暂停' : passage(clip) ? '播放本段' : clip ? '播放本句' : b != null ? '播放选段' : '播放';
      if (get('play').textContent !== label) get('play').innerHTML = icon(active ? 'Pause' : 'Play') + label;
    }
    function boundaries() {
      get('range').textContent = (passage(clip) ? '答案片段  ' : clip ? '答案句  ' : b != null ? '选段  ' : '本节  ') +
        clock(b != null ? start() : 0) + ' – ' + clock(end());
      get('loop').disabled = b == null;
      if (b == null) loop = false;
      get('loop').setAttribute('aria-pressed',String(loop));
      if (clip) return;
      get('a').setAttribute('aria-label','设置起点 A' + (a == null ? '' : '，当前 ' + clock(a)));
      get('b').setAttribute('aria-label','设置终点 B' + (b == null ? '' : '，当前 ' + clock(b)));
      get('a').textContent = a == null ? '设起点 A' : 'A  ' + clock(a);
      get('b').textContent = b == null ? '设终点 B' : 'B  ' + clock(b);
      get('b').disabled = get('reset').disabled = a == null;
    }
    function stop(message) {
      active = false;
      target = undefined;
      if (!audio.seeking) issued = undefined;
      clearTimeout(timeout);
      player.cancel();
      status.textContent = message;
      paint();
    }
    // While Chromium is seeking, currentTime may already report the requested
    // time. Keep the latest slider/A/B intent separately until seeked, and
    // start the clip engine only after that position is actually available.
    function locate(time, autoplay = false) {
      player.cancel();
      finished = false;
      active = autoplay;
      target = time;
      clearTimeout(timeout);
      timeout = setTimeout(() => stop('音频加载超时，请关闭精听后重试。'), 8000);
      if (active) status.textContent = '正在加载…';
      advance();
      paint();
    }
    function advance(completed) {
      if (target == null) return;
      if (track?.pending() && valid()) return;
      if (!valid() || audio.error || !audio.readyState || !sameClip() ||
          !Number.isFinite(target) || target < 0 || target > audio.duration)
        return stop('请关闭精听并重试音频。');
      if (audio.seeking || issued != null) return;
      if (!at(target)) {
        // A completed seek to the wrong position must not spin or play.
        if (completed === target) return stop('音频定位失败，请重试。');
        issued = target;
        try { audio.currentTime = target; }
        catch { issued = undefined; stop('音频定位失败，请重试。'); }
        return;
      }
      const time = target;
      target = undefined;
      if (!active) return clearTimeout(timeout);
      player.playWindow({start:time, end:end(), expectedDuration:clip?.expectedDuration ?? duration, strict:true});
    }
    function play(time) { locate(time,true); }
    function close() {
      if (closed) return;
      closed = true;
      dismiss = null;
      events.abort();
      clearTimeout(timeout);
      active = false;
      target = undefined;
      player.cancel();
      input.value = '';
      answer.hidden = true;
      answer.replaceChildren();
      if (sameSource() && samePaper()) {
        audio.playbackRate = saved.rate;
        audio.muted = saved.muted;
        audio.volume = saved.volume;
        // Synchronously hand back the paper. No delayed dialog callback may
        // reposition the shared track after the learner has resumed it.
        const returning = audio.seeking && issued != null ? issued === saved.time : at(saved.time);
        if (track?.pending() || track?.timedOut() || (track && audio.error) ||
            (audio.readyState && !audio.error && !returning)) {
          try {
            if (track) track.restore(saved.source,saved.time);
            else audio.currentTime = saved.time;
          }
          catch { /* A disappearing source must not prevent dialog teardown. */ }
        }
      }
      if (!samePaper() || document.hidden) track?.cancelSwitch();
      if (dialog.open) dialog.close();
      dialog.remove();
      if (entry.isConnected && samePaper() && !document.hidden) entry.focus();
    }
    get('position').textContent = '第 ' + q.number + ' 题';
    const silent = () => audio.muted || !audio.volume;
    function volume() {
      const button = get('mute');
      button.title = silent() ? '取消静音' : '静音';
      button.setAttribute('aria-label',button.title);
      button.innerHTML = icon(silent() ? 'VolumeX' : 'Volume2');
      if (active && target == null && !audio.paused) status.textContent = silent() ? '已静音' : '正在播放';
    }
    control('mute',() => {
      audio.muted = !silent();
      if (!audio.volume) audio.volume = saved.volume || 1;
      volume();
    });
    volume();
    get('rate').value = String(saved.rate);
    control('rate',() => { audio.playbackRate = Number(get('rate').value); },'change');
    control('play',() => {
      if (active) {
        if (target == null) return stop('已暂停');
        active = false;
        status.textContent = '已暂停';
        return paint();
      }
      const t = position();
      play(finished || t < start() || t >= end() - .03 ? start() : t);
    });
    control('replay',() => play(start()));
    control('loop',() => { loop = !loop; boundaries(); });
    seek.min = clip?.start ?? 0;
    seek.max = clip?.end ?? duration;
    control('seek',() => {
      status.textContent = '已定位，点击播放。';
      locate(Number(seek.value));
    },'input');
    if (!clip) {
      control('a',() => {
        if (position() >= duration - .1) return stop('请在录音结束前设起点。');
        a = position();
        b = undefined;
        // After replacing a previous selection let the track continue beyond
        // its old B. The engine's ended listener stays attached for natural end.
        if (active && target == null) player.cancel({pauseAudio:false});
        boundaries();
        status.textContent = '听到选段末尾或拖动播放位置，再设终点 B。';
      });
      control('b',() => {
        if (a == null || position() <= a + .1) return stop('终点 B 须晚于起点 A。');
        b = position();
        status.textContent = '已选好，点击播放选段。';
        boundaries();
        locate(a);
      });
      control('reset',() => {
        a = b = undefined;
        stop('选段已清除，可重新设置起点。');
        boundaries();
        get('a').focus();
      });
    }
    function reveal(show, typed) {
      if (show && !sameClip()) return close();
      get('reveal').textContent = show ? '隐藏原文' : '显示原文';
      get('reveal').setAttribute('aria-expanded',String(show));
      answer.hidden = !show;
      answer.replaceChildren();
      if (!show) return;
      showAnswer(answer,clip,section.transcript,typed,result);
      answer.scrollTop = 0;
      answer.focus();
    }
    control('reveal',() => reveal(answer.hidden));
    get('reveal').disabled = !section.transcript?.some(row => clean(row.en));
    if (get('check')) {
      control('check',() => reveal(true,input.value.trim()));
      control('input',() => { get('check').disabled = !input.value.trim(); reveal(false); },'input');
    }
    on(get('close'),'click',close);
    on(dialog,'cancel',close);
    on(dialog,'close',close);
    on(audio,'timeupdate',() => {
      if (!samePaper() || !sameSource()) return close();
      if (clip?.receipt && active && target == null && !sameClip()) return close();
      paint();
    });
    on(audio,'playing',() => {
      if (target != null || audio.paused) return;
      if (!valid() || !active) return stop('已暂停');
      clearTimeout(timeout);
      status.textContent = silent() ? '已静音' : '正在播放';
    });
    on(audio,'pause',() => { if (active && target == null && audio.paused && !audio.ended) stop('已暂停'); });
    on(audio,'error',() => { if (target != null) stop('音频加载失败，请关闭精听后重试。'); });
    on(audio,'seeked',() => {
      if (audio.seeking) return;
      const completed = issued;
      issued = undefined;
      if (target != null) return advance(completed);
      if (active && (!valid() || audio.currentTime < start() - .05 || audio.currentTime > end()))
        stop('已离开选段，请重听。');
    });
    on(audio,'deskseektimeout',() => stop('音频加载超时，请关闭精听后重试。'));
    on(audio,'emptied',() => { if (!track?.pending() && !track?.timedOut()) close(); });
    on(audio,'loadedmetadata',() => {
      if (!track || !valid()) return;
      audio.playbackRate = Number(get('rate').value);
      if (!audio.seeking && target != null) {
        issued = undefined;
        advance();
      }
    });
    on(audio,'durationchange',() => {
      if (track?.pending() || track?.timedOut()) return;
      // Decoding the final MP3 frame can refine a duration by a few milliseconds.
      if (clip ? !sameClip() : !Number.isFinite(audio.duration) ||
          audio.duration <= 0 || (b != null && b > audio.duration)) return close();
      duration = audio.duration;
      seek.max = clip?.end ?? duration;
      boundaries();
      paint();
    });
    on(document,'visibilitychange',() => { if (document.hidden) stop('已暂停'); });
    on(window,'pagehide',close);
    status.textContent = passage(clip) ? rowLabel(clip) + '，请听完整个片段。' :
      clip ? '先盲听，再写下听到的内容。' : '播放或拖动到选段开头，设起点 A。';
    dismiss = close;
    dialog.showModal();
    boundaries();
    if (clip) locate(clip.start);
    else paint();
    return close;
  }
  window.DesktopListeningStudy = {currentClip, open, clock, title, rowLabel, dismiss:() => dismiss?.()};
})();
