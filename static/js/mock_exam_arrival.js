/* Moves an open page on to the sitting which counts: with the paper which the teacher put in place
   of the student's old one, or the one which was kept of several.
   It only asks the server, and it only goes where the server says for this student. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else if (root.document) api.install(root);
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const EVERY = 4000;  // with one short request the notice shows within five seconds
  const LIMIT = 4000;
  const READ = 2500;   // time to read the notice before the page changes
  const REST = 60000;  // this student is in no exam which could be replaced: ask rarely
  const COVER = 'position:fixed;inset:0;z-index:2147483647;display:grid;place-items:center;' +
    'padding:24px;background:#f5f8f7;color:#193331;font:18px/1.7 system-ui,sans-serif;text-align:center';

  async function request(win, url, options) {
    const response = await win.fetch(url, {
      credentials: 'same-origin', cache: 'no-store', signal: win.AbortSignal?.timeout?.(LIMIT), ...options,
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw Object.assign(new Error(data.error), { status: response.status });
    return data;
  }

  function local(win, value) {
    if (typeof value !== 'string') return null;
    const url = new URL(value, win.location.origin);
    return url.origin === win.location.origin ? url.pathname + url.search : null;
  }

  /* Asks while the page is visible, one question at a time, and stops with the first answer.
     ``ask`` returns the address to go to, or null, or REST when there is nothing to expect. */
  function watch(win, ask, moved) {
    const doc = win.document;
    let busy = false, done = false, rest = 0;
    async function check() {
      if (busy || done || doc.visibilityState !== 'visible') return;
      busy = true;
      try {
        const target = await ask();
        rest = target === REST ? win.Date.now() + REST : 0;
        if (typeof target === 'string') { done = true; win.clearInterval(timer); moved(target); }
      } catch { /* No connection, or no answer: the next round asks again. */ }
      finally { busy = false; }
    }
    const timer = win.setInterval(() => { if (win.Date.now() >= rest) void check(); }, EVERY);
    doc.addEventListener('visibilitychange', check);
    for (const type of ['online', 'focus', 'pageshow']) win.addEventListener(type, check);
    return { check };
  }

  const MOVED = ['老师已为你更换试卷', '原场不计成绩。准备好后再开始。', '正在打开新试卷的准备页…'];
  const DUPLICATE = ['这一场是重复的，老师已停用', '这一场不计成绩，以另一场为准。', '正在打开那一场…'];

  function leave(win, target, duplicate) {
    const lines = duplicate ? DUPLICATE : MOVED;
    const doc = win.document;
    const silence = media => { try { media.pause(); } catch { /* Not a player. */ } };
    doc.querySelectorAll('audio,video').forEach(silence);
    doc.addEventListener('play', event => silence(event.target), true);
    const cover = doc.createElement('div');
    cover.setAttribute('role', 'alertdialog');
    cover.setAttribute('aria-label', lines[0]);
    cover.tabIndex = -1;
    cover.style.cssText = COVER;
    const text = doc.createElement('div');
    lines.forEach((line, index) => {
      text.appendChild(doc.createElement(index ? 'p' : 'h1')).textContent = line;
    });
    cover.appendChild(text);
    for (const part of doc.body.children) part.inert = true;
    doc.body.appendChild(cover);
    cover.focus();
    win.setTimeout(() => win.location.replace(target), READ);
  }

  function exam(win, config) {
    let received = !config.received_url;
    if (config.note) {
      const note = win.document.createElement('p');
      note.setAttribute('role', 'status');
      note.style.cssText = 'margin:0 0 16px;padding:14px 18px;border-left:4px solid #006e67;background:#e8f3f1;color:#193331';
      note.textContent = config.note;
      win.document.querySelector('main')?.prepend(note);
    }
    return async () => {
      if (!received) {
        await request(win, config.received_url, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
        }).then(() => { received = true; }, () => { /* Replaced again, or offline: see below. */ });
      }
      const data = await request(win, config.current_url);
      config.duplicate = data.duplicate;
      return data.replaced ? local(win, data.next_url) : null;
    };
  }

  function desk(win) {
    return async () => {
      const { arrival, sessions = [] } = await request(win, '/api/practice/mock-exams')
        .catch(error => { if (error.status === 401) return {}; throw error; });  // nobody is signed in
      if (arrival) return local(win, arrival.url);
      return sessions.some(row => row.status === 'in_progress') ? null : REST;
    };
  }

  function install(win) {
    const node = win.document.getElementById('mock-exam-watch');
    const config = node ? JSON.parse(node.textContent) : {};
    const ask = node ? exam(win, config) : desk(win);
    const watcher = watch(win, ask, target => leave(win, target, config.duplicate));
    void watcher.check();
    return watcher;
  }

  return { install, watch, leave, exam, desk, EVERY, READ };
}));
