(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const failure = el('failure');
  const retention = window.SageRetain;
  const care = window.SageCare;
  if (el('retention') && !retention) return;
  let lang, challenge, session, receipts, open, clear;
  let epoch = 0, visit = 0, pending = 0, deferred, waiting, exiting = false;
  const t = (zh, en) => lang === 'en' ? en : zh;
  const name = sample => sample === 'a' ? t('学员甲', 'Student A') : t('学员乙', 'Student B');
  const status = state => {
    const label = {
      idle:t('本机演练', 'Local demo'), saving:t('保存中…', 'Saving…'),
      saved:t('已保存', 'Saved'), failed:t('保存未确认', 'Save unconfirmed')
    };
    el('saveStatus').dataset.state = state;
    el('saveStatus').textContent = retention?.label(state, label[state]) ?? label[state];
  };

  function captions() {
    document.documentElement.lang = t('zh-CN', 'en');
    const copy = {
      edition:t('逐句精读', 'Reading Study'),
      sampleLabel:t('中文端  /  本机演练', 'ENGLISH  /  LOCAL DEMO'),
      welcome:t('选择样例学员', 'Choose a sample student'),
      chooseSample:t('选择后直接进入书架。两位学员的记录各自保存。',
        'Go straight to the library. Each student has a separate reading history.'),
      loginA:name('a'), loginB:name('b'), logout:t('退出账号', 'Sign out'),
      tryEntry:t('重试', 'Try again'),
      term:t('中英文端分别记录。退出账号后可在本次演练中续读。结束演练会清除两位学员的记录。',
        'Chinese and English editions save separately. Sign back in to resume. Ending the demo clears both students’ records.'),
      retrySave:t('重试保存', 'Retry save'), discardExit:t('放弃重试并退出', 'Stop retrying and sign out')
    };
    for (const [id, text] of Object.entries(copy)) el(id).textContent = text;
    el('logout').title = t('退出账号，保留本次演练进度', 'Keep this demo’s progress and sign out');
    retention?.captions();
    window.SageDeskEntry?.captions();
  }

  async function send(path, body, token) {
    const headers = {};
    const options = {cache:'no-store', credentials:'omit', redirect:'error', headers, signal:AbortSignal.timeout(2500)};
    if (body) {
      headers['Content-Type'] = 'application/json';
      Object.assign(options, {method:'POST', body:JSON.stringify(body)});
    }
    if (token) headers['X-Rehearsal'] = token;
    const reply = await fetch(path, options);
    if (!reply.ok && care) throw await care.problem(reply);
    if (!reply.ok) throw Object.assign(new Error('Unavailable'), {status:reply.status});
    return reply.json();
  }

  async function request(path, data) {
    const token = session;
    if (!token) throw new Error('Signed out');
    try {
      const result = await send(path, data, token);
      if (session !== token || (result.lang && result.lang !== lang)) throw new Error('Session changed');
      return result;
    } catch (error) {
      if (session === token && error.status === 401) {
        signOut(true, path === '/retain' && data.action);
      }
      throw error;
    }
  }

  function reset(failed) {
    visit++;
    retention?.reset(!session);
    document.body.classList.remove('leaving');
    deferred = null;
    pending = 0;
    if (waiting) waiting(false);
    if (session && !failed && el('saveStatus').dataset.state === 'saved') status('idle');
    if (session && failed) {
      status(el('saveStatus').dataset.state === 'saving' ? 'failed' : 'idle');
      el('logout').disabled = false;
    }
  }

  function wipe() {
    epoch++;
    challenge = session = null;
    clear();
    el('signIn').hidden = el('account').hidden = true;
    el('student').textContent = el('saveStatus').textContent = el('toShelf').textContent = '';
    el('saveStatus').dataset.state = 'idle';
    el('failureText').textContent = el('failureTitle').textContent = '';
    document.body.classList.add('signedOut');
    document.body.classList.remove('leaving');
    for (const mode of ['task','free']) el(mode).setAttribute('aria-pressed', mode === 'free');
    if (location.hash) history.replaceState(null, '', location.pathname);
    window.scrollTo(0, 0);
  }

  function unavailable(retry, text) {
    captions();
    el('signIn').hidden = false;
    el('samples').hidden = true;
    el('signInMessage').textContent = text;
    el('tryEntry').hidden = false;
    el('tryEntry').onclick = retry;
    el('tryEntry').focus();
  }

  async function entry(message = '') {
    const stamp = ++epoch;
    el('signIn').hidden = true;
    try {
      const data = await send('/entry');
      if (stamp !== epoch) return;
      if (!['zh','en'].includes(data.lang) || !data.challenge) throw new Error('No sample');
      ({lang, challenge, receipts} = data);
      captions();
      el('tryEntry').hidden = true;
      el('tryEntry').onclick = null;
      el('signInMessage').textContent = message;
      el('signIn').hidden = el('samples').hidden = false;
      el('loginA').disabled = el('loginB').disabled = false;
      el('loginA').focus({preventScroll:true});
    } catch {
      if (stamp === epoch) unavailable(() => entry(message), t('暂时无法打开演练。', 'Demo unavailable.'));
    }
  }

  async function login(sample) {
    if (!challenge || session) return;
    const stamp = ++epoch;
    const input = {sample, challenge};
    challenge = null;
    el('loginA').disabled = el('loginB').disabled = true;
    try {
      const response = await send('/login', input);
      if (stamp !== epoch) return;
      if (response.sample !== sample || response.lang !== lang ||
          typeof response.session !== 'string' || !response.session) throw new Error('No session');
      session = response.session;
      el('signInMessage').textContent = '';
      el('student').textContent = name(sample);
      el('logout').disabled = false;
      status('idle');
      el('signIn').hidden = true;
      el('account').hidden = false;
      document.body.classList.remove('signedOut');
      if (window.SageDeskEntry) open({desk:true});
      else open();
    } catch {
      if (stamp === epoch) entry(t('该样例暂无法登录。请重新选择。', 'This sample is unavailable. Choose again.'));
    }
  }

  async function signOut(expired = false, unconfirmed) {
    const token = session;
    const uncertain = pending || el('saveStatus').dataset.state === 'failed';
    wipe();
    const stamp = epoch;
    let notice = expired ? (uncertain ?
      t('登录已失效，最后的修改未确认。', 'Session ended. The last edit was not confirmed.') :
      t('登录已失效，请重新选择学员。', 'Session ended. Choose a student again.')) : '';
    if (unconfirmed) {
      notice = unconfirmed === 'clear' ?
        t('未能确认记录已清除。请原学员重新登录核对。', 'Clearing records was not confirmed. The previous student should sign back in to check.') :
        t('未能确认记录已保留。请原学员重新登录核对。', 'Keeping records was not confirmed. The previous student should sign back in to check.');
    }
    const close = async () => {
      if (stamp !== epoch) return;
      el('signIn').hidden = true;
      if (!expired && token) {
        try {
          if (!(await send('/logout', {}, token)).ok) throw new Error('Unconfirmed');
        } catch (error) {
          if (stamp !== epoch) return;
          if (error.status !== 401) {
            unavailable(close, t('未确认退出，请重试。', 'Sign-out not confirmed. Try again.'));
            return;
          }
        }
      }
      if (stamp === epoch) entry(notice);
    };
    await close();
  }

  function defer(next) {
    if (!pending) return false;
    if (care?.blocksBack()) return true;
    if (!deferred) deferred = next;
    return true;
  }

  function logout() {
    if (!session) return;
    if (!pending) return signOut();
    deferred = signOut;
    el('logout').disabled = true;
    document.body.classList.add('leaving');
  }

  function finish() {
    if (--pending > 0) return;
    const next = deferred;
    deferred = null;
    next?.();
  }

  function retry(rolledBack, event, book) {
    deferred = null;
    el('logout').disabled = false;
    status('failed');
    el('failureTitle').textContent = rolledBack ? t('这次修改未保存', 'Edit not saved') :
      t('暂时无法确认保存', 'Save not confirmed');
    el('failureText').textContent = rolledBack ?
      t('请重试。直接退出会丢失本次未保存的修改。', 'Retry to keep this edit. Signing out now will lose unsaved changes.') :
      t('重试会先核对上次记录。放弃重试后，请重新登录核对进度。', 'Retry checks the last save first. If you leave now, sign back in to check your progress.');
    care?.describe(event, book, rolledBack);
    failure.showModal();
    el('retrySave').focus();
    return new Promise(resolve => {
      waiting = again => {
        waiting = null;
        failure.close();
        care?.dismiss();
        document.body.classList.remove('leaving');
        resolve(again);
      };
    });
  }

  async function save(event, verify, book) {
    const token = session, place = visit;
    const live = () => token === session && place === visit;
    let checking = false, uncertain = false, accepted = false;
    while (token && live()) {
      status('saving');
      let writing = false, attempted = false;
      try {
        // Resolve an ambiguous transport failure before attempting another
        // compare-and-swap. Never turn a lost reply into a second toggle.
        if (care && !receipts) throw Object.assign(new Error('Missing receipt support'), {status:409});
        if (checking && receipts) {
          const access = await verify(event.revision);
          const {receipt} = access;
          if (!live()) throw new Error('Reader closed');
          care?.check(event, access, matches(event, receipt), accepted);
          if (matches(event, receipt)) return confirmed(event, receipt.result);
        }
        attempted = writing = true;
        const result = await request('/change', event);
        writing = false;
        accepted = true;
        if (!live()) throw new Error('Reader closed');
        const access = await verify(receipts ? event.revision : undefined);
        const {receipt} = access;
        if (!live()) throw new Error('Reader closed');
        if (care && access.currentRevision !== event.revision + 1) throw new Error('Unconfirmed revision');
        if (receipts && !matches(event, receipt)) throw new Error('No confirmation');
        return confirmed(event, receipts ? receipt.result : result);
      } catch (error) {
        if (!live() || [400,401,403,409].includes(error.status)) throw error;
        // Keep monitoring live access even while a write is awaiting retry.
        // Only an explicit write rejection guarantees a rollback. A 503
        // from the *confirmation* step may follow a successful commit.
        if (care) {
          if (writing) uncertain = !error.rolledBack;
          else if (attempted) uncertain = true;
        } else uncertain ||= !writing || error.status !== 503;
        if (!await retry(!uncertain, event, book)) throw error;
        checking = true;
      }
    }
    throw new Error('Signed out');
  }

  function matches(event, receipt) {
    return receipt && ['action','id','word','revision'].every(key => receipt[key] === event[key]);
  }
  function confirmed(event, data) {
    if (data.revision !== event.revision + 1 || data.state.current !== event.id ||
        !data.state.pages[event.id]) throw new Error('Unconfirmed change');
    care?.saved();
    status('saved');
    return data;
  }

  function guidance(task) {
    el('guidance').textContent = task ?
      t('任务精读 · 保留布置时的版本和进度', 'Assignment · Original edition and separate progress') :
      t('自由阅读 · 与任务进度分开保存', 'Free reading · Separate from assignments');
  }

  function shelf(data, choice) {
    if (retention) status('idle');
    if (!el('shelf').hidden && !choice.place && !choice.query) {
      const target = ['resume','startReading','search'].map(el).find(b => !b.hidden);
      target.focus({preventScroll:true});
    }
  }

  async function records(event, choice) {
    if (!retention || !session || pending) return;
    // Retire the old view, including its heartbeat, before consuming its ticket.
    clear();
    retention.reset(true);
    status('idle');
    const place = visit;
    pending++;
    const keep = event.action === 'keep';
    el('message').textContent = keep ? t('正在保留…', 'Keeping records…') : t('正在清除…', 'Clearing records…');
    let ok = false;
    try {
      const reply = await request('/retain', event);
      ok = reply.ok === true && reply.retained === keep;
    } catch { /* Re-read current state. Never replay a destructive request. */ }
    if (place !== visit || !session) return;
    // A queued sign-out still wins. Other navigation must not swallow a
    // failed keep/clear or make a shared device look safe to hand over.
    if (!ok && deferred === signOut) deferred = () => signOut(false, event.action);
    else if (!ok || !deferred) deferred = () => open({...choice, result:{keep, ok}});
    finish();
  }

  function mount(show, erase) {
    open = show;
    clear = erase;
    el('loginA').onclick = () => login('a');
    el('loginB').onclick = () => login('b');
    el('logout').onclick = logout;
    el('retrySave').onclick = event => { if (!care || event.detail < 2) waiting?.(true); };
    el('discardExit').onclick = () => signOut();
    failure.oncancel = event => event.preventDefault();
    addEventListener('beforeunload', event => {
      if (pending) { event.preventDefault(); event.returnValue = true; }
    });
    addEventListener('pagehide', () => { exiting = true; wipe(); });
    addEventListener('pageshow', event => { if (event.persisted) { exiting = false; entry(); } });
    document.addEventListener('visibilitychange', () => {
      if (window.SageDeskEntry || exiting || !session || pending) return;
      if (document.hidden) clear();
      else open();
    });
    wipe();
    entry();
  }

  window.SageResume = {mount, records, request, save, guidance, shelf, reset, defer, finish, active:() => !!session,
    blocked:action => !!(waiting || deferred || care?.blocked(action, pending)), begin:() => { pending++; }};
})();
