// Test-only environment for the original desktop scripts. The host supplies one
// already authenticated snapshot. No network, DOM cloning or persistent store.
(() => {
  'use strict';
  const memory = () => {
    const values = new Map();
    return {getItem:key=>values.get(key) ?? null, setItem:(key,value)=>values.set(key,String(value)),
      removeItem:key=>values.delete(key), clear:()=>values.clear()};
  };
  window.PracticeAccount = {stale:true};
  const notes = memory();
  (function(localStorage, sessionStorage) {
    /* original practice_resume */
    /* original desktop_polish */
  })(memory(), notes);
  (function(sessionStorage) {
    /* original desktop_tasks */
  })(notes);

  function identity(window, document, location, fetch, localStorage, sessionStorage, addEventListener, setInterval) {
    /* original practice_account */
  }

  function start(window, PracticeAccount, location, fetch, localStorage, addEventListener) {
    /* original desk */
  }

  function expected(window, location, sessionStorage) {
    /* original desktop_receipt */
    return window.DesktopReceipt.expected();
  }

  function launch(snapshot, invalidate) {
    const {owner,api} = snapshot;
    const controller = new AbortController(), {signal} = controller;
    const local = memory();
    const path = document.body.dataset.desktopHome;
    const location = {pathname:path, origin:'https://desk.invalid', href:'https://desk.invalid'+path,
      hash:'', search:'', replace:()=>{ if (!signal.aborted) invalidate(); }};
    const events = (event, fn) => {
      // Hashes belong to the reader only. The desktop remains at its own root.
      if (event !== 'hashchange') window.addEventListener(event, fn, {signal});
    };
    const every = (fn, interval) => {
      const id = window.setInterval(fn, interval);
      signal.addEventListener('abort',()=>clearInterval(id),{once:true});
    };
    const accountDocument = {
      currentScript:{dataset:{owner,mode:'student'}},
      get hidden() { return document.hidden; },
      documentElement:{style:{}},
      querySelectorAll:css=>document.querySelectorAll(css),
      addEventListener:(event,fn)=>document.addEventListener(event,fn,{signal})
    };
    const read = async (url,options) => {
      if (signal.aborted || options.signal?.aborted || options.headers?.['X-Practice-Owner'] !== owner ||
          !Object.hasOwn(api,url) || (options.method && options.method!=='GET')) throw Error('Snapshot unavailable');
      return Response.json(api[url]);
    };
    // The live root survives account changes. Tie only the original board's
    // root listeners to this login, so a previous task can never write a note.
    function view(options) {
      const board = PracticeDeskV2(options);
      return {...board,mount(root,owner) {
        const listen = root.addEventListener;
        root.addEventListener = (name,fn,opts) => listen.call(root,name,fn,{...opts,signal});
        try { board.mount(root,owner); } finally { delete root.addEventListener; }
      }};
    }
    const env = {PracticeDeskV2:view,PracticeResume,DesktopDesk,DesktopTasks};
    identity(env, accountDocument, location, read, local, notes, events, every);
    const account = env.PracticeAccount;
    if (!account || account.owner!==owner) throw Error('Missing desk account');
    const live = {owner, get stale() {return signal.aborted || account.stale;}, leaveDesk:account.leaveDesk};
    window.PracticeAccount = live;
    start(env, live, location, read, local, events);
    return () => {
      controller.abort();
      local.clear();
      notes.clear();
      if (window.PracticeAccount===live) window.PracticeAccount = {stale:true};
    };
  }

  function take(path) {
    try {
      const note = JSON.parse(notes.getItem('desk-return'));
      const receipt = expected({PracticeAccount:window.PracticeAccount}, {pathname:path}, notes);
      if (note && note.attempt===receipt && note.path===path && note.owner===window.PracticeAccount?.owner) return note;
    } finally { notes.clear(); }
  }

  window.SageHost = {launch, take, forget:()=>notes.clear()};
})();
