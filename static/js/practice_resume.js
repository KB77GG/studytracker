// A pointer to the active round is scoped by account, paper, assignment and passage/section.
// Old unowned keys are deliberately never read. No assignment credentials are stored here.
(() => {
  function read(key) {
    try { return JSON.parse(localStorage.getItem(key)) || {}; }
    catch (_) { return {}; }
  }
  function id() {
    return Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16).padStart(8, '0')).join('');
  }
  function base(kind, material, task, scope) {
    return ['paper-v2', PracticeAccount.owner, kind, material, task || 'free', scope || 0].join(':');
  }
  // The desk and the paper use this one rule, so "continue" never leads to an empty paper.
  // An unfinished round belongs to one revision. Another revision starts a new round and keeps
  // the old one on this device. A submission without a receipt is always checked first.
  function standing(key, active, version) {
    if (!active.id || active.done) return 'none';
    const unconfirmed = Boolean(read(key + ':' + active.id + ':pending').answers);
    if (version && version !== active.version) return unconfirmed ? 'unconfirmed_old' : 'old';
    return unconfirmed ? 'unconfirmed' : 'open';
  }
  function count(url) {
    if (!url || !window.PracticeAccount?.owner) return 0;
    const {pathname, searchParams: p} = new URL(url, location.href);
    const match = pathname.match(/^\/(reading|listening)\/test\/([^/]+)$/);
    if (!match || !p.get('task_id')) return 0;
    const key = base(match[1], match[2], p.get('task_id'), p.get('passage') || p.get('section'));
    const active = read(key);
    if (!active.id || active.done) return '';
    const n = Object.values(read(key + ':' + active.id + ':answers')).filter(a => String(a || '').trim()).length;
    const total = read(key + ':' + active.id + ':progress').total;
    return n && total ? n + '/' + total : '';
  }
  function create(kind, material, task, scope, context, historyId, version) {
    if (!window.PracticeAccount || (context && context.task_type !== 'assigned_task' && !historyId)) return null;
    const owner = PracticeAccount.owner;
    const key = base(kind, material, task, scope);
    // A desktop paper must have its round journal before even creating a new
    // draft pointer. Leave an existing draft (including a pending receipt) intact.
    const body = globalThis.document?.body?.dataset;
    const unavailable = (body?.desktopReading != null || body?.desktopListening != null) &&
      typeof window.PracticeDelivery?.create !== 'function';
    const writable = !unavailable && !!owner && !historyId && !context?.read_only && context?.can_write !== false;
    let previous = {}, inaccessible = false;
    if (writable) {
      try { previous = JSON.parse(localStorage.getItem(key)) || {}; }
      catch (_) { inaccessible = true; }
    }
    const state = standing(key, previous, version);
    const outstanding = state === 'unconfirmed_old';
    const mismatch = state === 'old' || outstanding;
    const active = mismatch && !outstanding ? {} : previous;
    let detached = inaccessible;
    if (!active.id) {
      active.id = id();
      active.version = version;
      if (writable && !inaccessible) {
        try { localStorage.setItem(key, JSON.stringify(active)); } catch (_) { detached = true; }
      }
    }
    const historyKey = attempt => ['paper-history-v2', owner, kind, material, scope || 0, attempt].join(':');
    const prefix = (historyId && owner && read(historyKey(historyId)).prefix) || key + ':' + active.id;
    const metaKey = prefix + ':progress';
    const answersKey = prefix + ':answers';
    const flagsKey = answersKey + ':flags';
    let known = null, knownFlags = null, changedElsewhere = false;
    if (writable) {
      try {
        known = localStorage.getItem(answersKey);
        knownFlags = localStorage.getItem(flagsKey);
      }
      catch (_) { inaccessible = true; }
      addEventListener('storage', event => {
        if ([answersKey, flagsKey, key].includes(event.key)) {
          try {
            changedElsewhere = localStorage.getItem(answersKey) !== known ||
              localStorage.getItem(flagsKey) !== knownFlags;
          }
          catch (_) { changedElsewhere = true; }
        }
      });
    }
    const saved = outstanding ? {} : read(metaKey);
    let snapshot, media, ready = false, changed = false, stopped = false, paused = false;
    let ms = Math.max(0, Number(saved.ms) || 0);
    let since = performance.now();
    const elapsed = () => ms + (since === null ? 0 : performance.now() - since);
    function current() {
      const now = read(key);
      return writable && !stopped && !PracticeAccount.stale && !active.done &&
        ((detached && (!now.id || now.id === previous.id)) || (now.id === active.id && !now.done));
    }
    function capture() {
      if (!writable || stopped || active.done || outstanding) return;
      // A missing or denied pointer is a failed save, not a read-only record.
      // Never reclaim a newer tab's pointer or overwrite an unreadable prior round.
      const stored = JSON.parse(localStorage.getItem(key)) || {};
      if (!current() || (stored.id && stored.id !== active.id && !mismatch))
        throw new Error('draft_unavailable');
      if (detached) {
        localStorage.setItem(key, JSON.stringify(active));
        detached = false;
      }
      if (!ready || changedElsewhere) return;
      const progress = {...snapshot(), ms: Math.round(elapsed()), y: scrollY};
      for (const name of ['passagePanel','questionPanel','transcriptPanel','sectionsRoot']) {
        const node = document.getElementById(name);
        if (node) progress[name] = node.scrollTop;
      }
      if (media) {
        progress.source = media.src;
        progress.time = media.readyState ? media.currentTime : (media.src === saved.source ? saved.time : 0);
      }
      localStorage.setItem(metaKey, JSON.stringify(progress));
    }
    function checkpoint() {
      try { capture(); } catch (_) { /* Explicit saves report failures through PracticeShell. */ }
    }
    function restore(getState, apply, audio) {
      if (!current()) return;
      snapshot = getState;
      media = audio;
      if (saved.question) apply(saved);
      if (media && saved.time > 0 && saved.source === media.src) {
        const seek = () => {
          if (media.src !== saved.source || !current()) return;
          media.pause();
          media.currentTime = Math.min(saved.time, media.duration || saved.time);
        };
        if (media.readyState) seek();
        else media.addEventListener('loadedmetadata', seek, {once:true});
      }
      function position() {
        if (!current() || changed) return;
        for (const name of ['passagePanel','questionPanel','transcriptPanel','sectionsRoot']) {
          const node = document.getElementById(name);
          if (node && saved[name] != null) node.scrollTop = saved[name];
        }
        if (saved.question && saved.questionPanel == null && saved.sectionsRoot == null) {
          window.SagePaper?.locate(document.querySelector('.sp-active'));
        }
        if (saved.y != null) window.scrollTo({top: saved.y, behavior: 'instant'});
      }
      history.scrollRestoration = 'manual';
      requestAnimationFrame(() => requestAnimationFrame(() => { position(); ready = true; }));
      if (saved.question) addEventListener('load', position, {once:true});
      document.addEventListener('input', () => { changed = true; }, true);
      document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
          ms = elapsed(); since = null;
          media?.pause();
          checkpoint();
        } else if (!stopped && !paused) since = performance.now();
      });
      addEventListener('pagehide', checkpoint);
      media?.addEventListener('pause', checkpoint);
      media?.addEventListener('seeked', checkpoint);
      const interval = setInterval(() => current() ? checkpoint() : clearInterval(interval), 1500);
    }
    function finish(submission, attemptId) {
      const seconds = submission?.duration_seconds;
      ms = seconds == null ? elapsed() : seconds * 1000;
      active.base = submission?.attempt_count;
      active.task = submission?.task_id;
      // After a conflict the receipt is that of another round. What was written here is not part of it.
      if (writable && attemptId && !stopped) {
        try { localStorage.setItem(historyKey(attemptId), JSON.stringify({prefix})); } catch (_) {}
      }
      since = null;
      if (current()) {
        try { localStorage.setItem(key, JSON.stringify({id:active.id, version, done:true})); }
        catch (_) { /* A successful server receipt remains authoritative. */ }
      }
      stopped = true;
    }
    function restart() {
      if (writable && (read(key).id !== active.id || localStorage.getItem(prefix + ':pending'))) {
        delivery?.conflict();
        return false;
      }
      if (writable) localStorage.setItem(key, JSON.stringify({
        id: id(), version, redo: true, base: active.base, task: active.task
      }));
      stopped = true;
    }
    function conflict(code) {
      if (!['round_conflict', 'stale_round', 'task_changed', 'identity_changed'].includes(code)) return false;
      // Keep the old draft snapshot but detach its pointer. Reload fetches the latest receipt.
      if (current()) localStorage.removeItem(key);
      stopped = true;
      if (delivery?.explain(code)) return true;
      alert('账号或交卷记录已变化，本页没有覆盖新记录。请重新打开作业，如需另做一次，请点击重做。');
      location.replace(location.href);
      return true;
    }
    // Serialize writers across tabs where available. Re-read under the lock:
    // the storage event can arrive later than an edit, or while a tab is frozen.
    async function persist(answers, reason, pending, flags) {
      const json = JSON.stringify(answers);
      const write = async () => {
        // A queued blur/debounce from this document cannot modify an in-flight
        // snapshot or replace the receipt dialog with a cross-tab warning.
        if (!pending && delivery?.waiting()) return;
        const now = JSON.parse(localStorage.getItem(key)) || {};
        if (!now.id && !detached && reason === 'force') {
          const check = await fetch('/api/practice/identity',{cache:'no-store',credentials:'same-origin'});
          if ((await check.json()).owner_key !== owner || localStorage.getItem(key)) throw Error('account');
          detached = true;
          known = localStorage.getItem(answersKey);
          knownFlags = localStorage.getItem(flagsKey);
        }
        const actual = localStorage.getItem(answersKey);
        if ((!now.id && !detached) || (!now.id && actual && inaccessible)) throw Error('storage');
        if (!current() || (actual !== known && actual !== json) ||
            localStorage.getItem(flagsKey) !== knownFlags || localStorage.getItem(prefix + ':pending')) {
          delivery?.conflict();
          throw Error('draft_conflict');
        }
        changedElsewhere = false;
        capture();
        if (flags !== undefined) {
          const nextFlags = JSON.stringify(flags);
          localStorage.setItem(flagsKey, nextFlags);
          knownFlags = nextFlags;
        }
        localStorage.setItem(answersKey, json);
        if (localStorage.getItem(answersKey) !== json) throw Error('write');
        known = json;
        if (pending) localStorage.setItem(prefix + ':pending', JSON.stringify(pending));
      };
      if (window.navigator?.locks?.request) return navigator.locks.request(key, write);
      return write();
    }
    // Stop automatic receipt lookup and manual submissions until the recovery
    // screen reloads the document. Never use the classic paper's direct POST.
    const delivery = unavailable ? {
      check: () => true, waiting: () => true, send: () => null
    } : window.PracticeDelivery?.create({
      key:prefix, kind, material, scope, version, task, owner, round:active.id,
      current, persist, writable, mismatch, inaccessible, superseded:conflict
    });
    return {
      delivery, outstanding, persist: writable ? persist : null,
      pause(value) {
        ms = elapsed(); paused = value; since = paused || stopped ? null : performance.now();
        checkpoint();
      },
      conflict,
      key: prefix + ':answers', notes: prefix + ':notes', capture, restore, elapsed, finish, restart,
      payload: {round_id:active.id, owner_key:owner, material_version:version, redo:!!active.redo,
                base_attempt:active.base, base_task_id:active.task},
      blocked: () => writable && !stopped && !active.done && !outstanding && !current(),
      suppress: () => unavailable || (writable && (!current() || !!outstanding || Boolean(delivery?.waiting()))),
      skip: () => writable && !stopped && (changed || active.redo || (saved.question && !active.done))
    };
  }
  window.PracticeResume = {create, count, standing};
})();
