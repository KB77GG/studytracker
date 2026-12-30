// Mounted between the original desk modules and the D45 exit coordinator.
(() => {
  'use strict';
  const script=document.currentScript, {probe,lang}=script.dataset;
  script.removeAttribute('data-probe');
  const t=(zh,en)=>lang==='en'?en:zh;
  const el=id=>document.getElementById(id);
  const root=document.documentElement, dialog=el('priorityGate'), retry=el('priorityRetry');
  const read=window.fetch.bind(window), home='/practice/desktop/';
  const text={
    exit:t('退出曾中断。请再次确认是否要退出账号。','Sign-out was interrupted. Confirm if you still want to sign out.'),
    checking:t('正在核对本次登录和考试安排…','Checking your current sign-in and exam…'),
    network:t('连接中断，暂时不能学习。请检查网络，再试一次。','Connection lost. Study is paused. Check your connection and try again.'),
    closed:t('学习桌暂不可用。请联系老师确认是否暂停或需要升级，再试一次。',
      'The desk is unavailable. Ask your teacher about a pause or a required update, then try again.'),
    locked:t('退出尚未确认，无法安全进入考试。请立即联系监考老师，不要换人。',
      'Sign-out is pending. The exam cannot open safely. Contact the proctor now. Do not switch accounts.'),
    revised:t('作业或阅读权限已变化。为避免混用，已停用这份内容。请联系老师核对。',
      'This assignment or reading access changed. The previous version is closed. Please check with your teacher.'),
    changed:t('登录已失效或账号已变化。请联系老师核对账号，不要换人。',
      'Your sign-in expired or changed. Ask your teacher to check your account. Do not switch users.'),
    exam:t('学习和退出已暂停，正在返回考试入口…','Study and sign-out paused. Returning to the exam entrance…')
  };
  let epoch=0, blurred=false, frozen=false, offline=false, retired=false, checking=false;
  let pending=0, issue=false, draft=false, resumeFocus, timer;
  let exiting=false, allowExit=false, interruptedExit=false;
  const bindings=new Map(), resumed=new EventTarget();
  const covered=()=>root.hasAttribute('data-priority');
  const away=()=>blurred || frozen || document.hidden;
  const interrupted=()=>new DOMException('Session check interrupted','AbortError');
  const suspended=()=>new Promise(()=>{}); // Retired document, never resume its continuations.
  function front() {
    if (dialog.open) dialog.close();
    dialog.showModal();
    if (!retry.hidden) retry.focus({preventScroll:true});
  }
  function mask(reason) {
    if (!covered()) resumeFocus=document.activeElement;
    root.dataset.priority=reason;
    el('priorityTitle').textContent=t('学习已暂停','Study paused');
    if (root.dataset.exit==='saving') interruptedExit=true;
    const exitPending=exiting || root.hasAttribute('data-exit');
    el('priorityMessage').textContent=text[reason]+(exitPending?
      t(' 尚未确认退出，请勿换人。',' Sign-out is not confirmed. Do not switch users.'):'');
    const warn=pending || issue || el('failure').open || el('saveStatus').dataset.state==='saving';
    el('priorityChanges').textContent=[
      warn?t('刚才的修改或清除可能没有确认，恢复后请核对。','Check your last edit or change to records after reconnecting. You may not have a confirmation.'):'',
      draft?t('试选不会交卷，进入考试后需重新试选。','Trial answers are not submitted. They will clear when the exam opens.'):''
    ].filter(Boolean).join(' ');
    retry.hidden=!['network','closed','exit'].includes(reason) || away();
    retry.textContent=reason==='exit'?t('确认退出','Confirm sign-out'):t('重新核对','Check again');
    if (!dialog.open) front();
    else if (!retry.hidden) retry.focus({preventScroll:true});
  }
  dialog.oncancel=e=>e.preventDefault();
  // If the original save decision opens during an outage, preserve it *under*
  // the gate. It becomes usable only after successful revalidation.
  new MutationObserver(records=>{
    if (covered() && records.some(r=>r.target!==dialog && r.target.open)) front();
  }).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});

  function pause(reason) {
    if (retired) return;
    epoch++;
    checking=false;
    mask(reason);
  }
  function retire(reason) {
    if (retired) return;
    pause(reason);
    retired=true;
    clearInterval(timer);
    if (reason==='exam') location.replace(home);
  }
  function reject(state) {
    if (state==='exam') retire('exam');
    else if (state==='locked') retire('locked');
    else if (state==='closed') pause('closed');
    else retire('changed');
  }

  // Read-only rechecks only. The existing reader and assignment monitors
  // also run their own checks on wake. Never replay a save or a logout here.
  async function verify(force=false,confirmExit=false) {
    if (retired || away() || !force && (covered() || checking)) return;
    const turn=++epoch;
    checking=true;
    if (force) mask('checking');
    const current=()=>turn===epoch && !retired;
    try {
      const headers={'X-Rehearsal':probe};
      const request=(path,opts={})=>read(path,{credentials:'omit',cache:'no-store',redirect:'error',
        signal:AbortSignal.timeout(2500),headers,...opts});
      const response=await request('/priority');
      if (!current()) return;
      const state=response.headers.get('x-fixture-state');
      if (!response.ok || state!=='desk') return reject(state);
      if (!force) return;
      if (exiting) {
        if (!confirmExit) return mask('exit');
        allowExit=true;
        location.replace(home+'logout');
        return;
      }
      for (const [path,body] of bindings) {
        if (path==='/routes/check' && document.body.dataset.surface==='reader') continue;
        const reply=await request(path,{method:'POST',body,headers:{...headers,'Content-Type':'application/json'}});
        if (!current()) return;
        const confirmed=reply.headers.get('x-fixture-state');
        if (confirmed!=='mock') return reject(confirmed);
        if (!reply.ok) {
          if (reply.status>=500) return pause('network');
          return retire('revised');
        }
      }
      if (!current() || away()) return;
      delete root.dataset.priority;
      dialog.close();
      resumed.dispatchEvent(new Event('restored'));
      if (resumeFocus?.isConnected) resumeFocus.focus({preventScroll:true});
    } catch { if (current()) pause('network'); }
    finally { if (current()) checking=false; }
  }

  // D43 clears its in-memory draft on a rejected monitor request. Park
  // only these two read-only checks while paused, then do an actual new
  // read, with its own timeout, after the same login and binding passed.
  function waitForCheck(path,options) {
    return new Promise(resolve=>resumed.addEventListener('restored',()=>
      resolve(transport(path,{...options,signal:AbortSignal.timeout(2500)})),{once:true}));
  }
  async function transport(path,options={}) {
    if (retired) return suspended();
    const check=path==='/check' || path==='/routes/check';
    if (check && covered() && root.dataset.priority!=='checking') return waitForCheck(path,options);
    const edit=path==='/change' || path==='/retain';
    if (covered() && (edit || offline)) throw interrupted();
    if (edit) pending++;
    try {
      const reply=await read(path,options);
      if (retired) return suspended();
      const state=reply.headers.get('x-fixture-state');
      if (state!=='mock' || reply.status===401) {
        if (edit) issue=true;
        reject(state);
        if (retired) return suspended();
        throw interrupted();
      }
      if (reply.ok && check) bindings.set(path,options.body);
      if (path==='/study' || path.startsWith('/catalog') || path==='/retain') bindings.delete('/check');
      if (path==='/routes/paper' || path==='/routes/snapshot') bindings.delete('/routes/check');
      if (edit && !reply.ok) issue=true;
      return reply; // D45 still owns receipts, rollback and decision dialogs.
    } catch (error) {
      if (retired) return suspended();
      if (edit) issue=true;
      if (!covered() || root.dataset.priority==='checking') pause('network');
      if (check) return waitForCheck(path,options);
      throw error;
    } finally { if (edit) pending--; }
  }
  window.fetch=transport;
  // D45 continues to own the click, pending save and decision. Intercept
  // only its final navigation, before the browser (or native) requests OUT.
  window.navigation?.addEventListener('navigate',e=>{
    if (e.destination.url!==location.origin+home+'logout' || !e.cancelable) return;
    if (allowExit) { allowExit=false; return; }
    e.preventDefault();
    if (retired || exiting) return;
    exiting=true;
    pause(offline?'network':'checking');
    if (!offline) void verify(true,!interruptedExit);
  });
  function retryNow() {
    if (retry.hidden || checking || !covered()) return;
    offline=false;
    void verify(true,root.dataset.priority==='exit');
  }
  function consume(e) { e.preventDefault(); e.stopImmediatePropagation(); }
  addEventListener('click',e=>{
    if (!covered()) return;
    consume(e);
    if (e.isTrusted && e.detail<2 && e.target===retry) retryNow();
  },true);
  addEventListener('change',e=>{
    if (!covered() && e.target.matches('[name=trial]')) { draft=true; window.__fixtureExit('trial'); }
  },true);
  addEventListener('keydown',e=>{
    if (!covered()) return;
    // Consume just this modal's trusted activation before the older shield
    // can swallow it. Neither repeat nor a synthetic key may retry.
    consume(e);
    if (e.isTrusted && !e.repeat && e.target===retry && document.activeElement===retry &&
        ['Enter',' '].includes(e.key)) retryNow();
  },true);
  addEventListener('beforeunload',e=>{ if (retired) e.stopImmediatePropagation(); },true);
  const wake=()=>{
    if (retired) return;
    pause(offline?'network':'checking');
    if (!offline && !away()) void verify(true);
  };
  addEventListener('offline',()=>{ offline=true; pause('network'); },true);
  addEventListener('online',()=>{ offline=false; wake(); },true);
  addEventListener('blur',e=>{ if (e.target===window) { blurred=true; pause('checking'); } },true);
  addEventListener('focus',e=>{ if (e.target===window) { blurred=false; wake(); } },true);
  document.addEventListener('visibilitychange',()=>document.hidden?pause('checking'):wake(),true);
  document.addEventListener('freeze',()=>{ frozen=true; pause('checking'); },true);
  document.addEventListener('resume',()=>{ frozen=false; wake(); },true);
  addEventListener('pagehide',()=>{ frozen=true; pause('checking'); },true);
  addEventListener('pageshow',e=>{
    if (e.persisted) {
      e.stopImmediatePropagation();
      pause('checking');
      retired=true;
      location.replace(home);
    }
  },true);
  timer=setInterval(()=>void verify(),1100);
})();
