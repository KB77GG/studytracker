// The server alone chooses the student. The storage event only invalidates stale views.
(() => {
  const owner = document.currentScript.dataset.owner || '';
  const mode = document.currentScript.dataset.mode || '';
  const marker = owner || mode;
  const key = 'practice-owner-v2';
  let stale = false;
  window.PracticeAccount = {owner, scope: document.currentScript.dataset.scope, get stale() { return stale; }};
  const desktop = location.pathname === '/practice/desktop/' || location.pathname?.startsWith('/practice/desktop/reading/') ||
    location.pathname?.startsWith('/practice/desktop/listening/') || location.pathname?.startsWith('/practice/desktop/words/');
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
  function reenter() {
    if (desktop && !stale) {
      try { sessionStorage.setItem('desktop-reenter', '1'); } catch (_) {}
    }
    leave();
  }
  try {
    localStorage.removeItem('listening_student');
    sessionStorage.removeItem('listening_student');
    if (localStorage.getItem(key) !== marker) localStorage.setItem(key, marker);
  } catch (_) { /* Revalidate on return even without storage. */ }
  if (location.pathname === '/login') return;
  addEventListener('storage', event => {
    if (event.key !== key || event.newValue === marker) return;
    try { if (localStorage.getItem(key) !== marker) reenter(); }
    catch (_) { validate(); }
  });
  // The desktop server checks this owner again on the actual request. A check
  // before a write is never shared with an earlier focus event or retried POST.
  const bound = options => ({...options, headers:{...options.headers, 'X-Practice-Owner':owner}});
  let generation = 0;
  async function verify(signal, start) {
    const response = await fetch('/api/practice/identity', bound({cache:'no-store', credentials:'same-origin', signal}));
    if (response.status >= 500) throw Error('identity_unavailable');
    const data = response.ok && await response.json();
    if (start !== undefined && start !== generation) throw Error('page_changed');
    if (response.status === 401) return reenter();
    if (!response.ok) return leave();
    if (data?.ok !== true || typeof data.owner_key !== 'string' || !data.owner_key.trim())
      throw Error('identity_unavailable');
    if (data.owner_key !== owner) reenter();
  }
  if (desktop) {
    const rejected = new Set(['login_required','desktop_owner_changed','desktop_not_enabled',
      'desktop_students_only','desktop_client_required','identity_changed','identity_missing',
      'student_account_missing','student_account_unlinked','staff_mode','csrf']);
    window.PracticeAccount.request = async (url, options) => {
      if (!stale && options.method === 'POST') await verify(options.signal);
      if (stale) throw Error('identity_changed');
      const response = await fetch(url, bound(options));
      if (response.status === 401) reenter();
      if ([403,409].includes(response.status)) {
        const data = await response.clone().json().catch(() => ({}));
        if (rejected.has(data?.error)) reenter();
      }
      if (stale) throw Error('identity_changed');
      return response;
    };
  }
  let request;
  async function validate() {
    if (request || stale) return;
    const start = generation;
    try {
      if (desktop) {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 10000);
        request = verify(controller.signal, start);
        try { await request; } finally { clearTimeout(timeout); }
      } else {
        request = fetch('/api/practice/identity', {cache: 'no-store', credentials: 'same-origin'});
        const data = await (await request).json();
        if (!data.ok || (data.owner_key || data.mode || '') !== marker) return leave();
      }
      if (start === generation && !stale) document.documentElement.style.visibility = '';
    } catch (_) {
      if (start === generation && document.documentElement.style.visibility === 'hidden') leave();
    } finally { if (start === generation) request = null; }
  }
  addEventListener('pagehide', () => {
    if (desktop) { generation++; request = null; }
    document.documentElement.style.visibility = 'hidden';
  });
  addEventListener('pageshow', event => { if (event.persisted) validate(); });
  addEventListener('focus', validate);
  if (marker) setInterval(() => { if (!document.hidden) validate(); }, 30000);
  document.addEventListener('visibilitychange', () => {
    // Only retire a background identity read. Writes have their own signal.
    if (desktop) { generation++; request = null; }
    if (!document.hidden) validate();
  });
})();
