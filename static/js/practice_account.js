// The server alone chooses the student. The storage event only invalidates stale views.
(() => {
  const owner = document.currentScript.dataset.owner || '';
  const mode = document.currentScript.dataset.mode || '';
  const marker = owner || mode;
  const key = 'practice-owner-v2';
  let stale = false;
  window.PracticeAccount = {owner, scope: document.currentScript.dataset.scope, get stale() { return stale; }};
  const desktop = location.pathname === '/practice/desktop/' || location.pathname?.startsWith('/practice/desktop/reading/') ||
    location.pathname?.startsWith('/practice/desktop/listening/');
  const appEntry = desktop || location.pathname === '/practice/app/';
  // The pilot check and identity refresh can finish in either order. Leave once.
  if (appEntry) window.PracticeAccount.leaveDesk = leave;
  function leave(useOriginal = false) {
    if (stale) return;
    stale = true;
    document.documentElement.style.visibility = 'hidden';
    document.querySelectorAll('audio,video').forEach(media => media.pause());
    if (desktop) return location.replace('/practice/desktop/');
    location.replace(appEntry && !useOriginal ? '/practice/app/' : '/practice');
  }
  try {
    localStorage.removeItem('listening_student');
    sessionStorage.removeItem('listening_student');
    if (localStorage.getItem(key) !== marker) localStorage.setItem(key, marker);
  } catch (_) { /* Revalidate on return even without storage. */ }
  if (location.pathname === '/login') return;
  addEventListener('storage', event => {
    if (event.key !== key || event.newValue === marker) return;
    try { if (localStorage.getItem(key) !== marker) leave(); }
    catch (_) { validate(); }
  });
  let request;
  async function validate() {
    if (request || stale) return;
    try {
      request = fetch('/api/practice/identity', {cache: 'no-store', credentials: 'same-origin'});
      const data = await (await request).json();
      if (!data.ok || (data.owner_key || data.mode || '') !== marker) return leave();
      if (!stale) document.documentElement.style.visibility = '';
    } catch (_) {
      if (document.documentElement.style.visibility === 'hidden') leave();
    } finally { request = null; }
  }
  addEventListener('pagehide', () => { document.documentElement.style.visibility = 'hidden'; });
  addEventListener('pageshow', event => { if (event.persisted) validate(); });
  addEventListener('focus', validate);
  if (marker) setInterval(() => { if (!document.hidden) validate(); }, 30000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) validate(); });
})();
