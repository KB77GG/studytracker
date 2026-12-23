/* The server's time on the pages of a web mock exam.

   The clock of a student's computer may be minutes off, or be set during the exam. It must neither
   start the recording in the middle nor hand in early. So a page counts on by itself from the time
   which the server wrote into it. Asleep, that count stands still in some browsers, so the page
   asks the server again once the wall clock and its own count have moved apart. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MockExamClock = api;
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const APART = 2000;
  const AGAIN = 5000;

  function create({ now, url }, win = globalThis) {
    const count = () => win.performance.now();
    const apart = () => win.Date.now() - count();
    const [page] = win.performance.getEntriesByType?.('navigation') ?? [];
    let start = Date.parse(now) - (page?.responseStart || count()); // the server's time at count 0
    let usual = apart(), doubt = false, asking = false, next = 0;

    async function check() {
      if (Math.abs(apart() - usual) > APART) { usual = apart(); doubt = true; next = 0; }
      if (!doubt || asking || count() < next) return;
      asking = true;
      doubt = false;
      const sent = count();
      try {
        const response = await win.fetch(url, {
          credentials: 'same-origin', cache: 'no-store', signal: win.AbortSignal?.timeout?.(AGAIN)
        });
        const found = Date.parse((await response.json()).now);
        if (!found) throw new Error('no time');
        start = found - (sent + count()) / 2;
      } catch (_error) {
        doubt = true; // no connection: count on, and ask again
        next = count() + AGAIN;
      }
      asking = false;
    }

    win.setInterval(check, 1000);
    return { now: () => start + count() };
  }

  return { create };
}));
