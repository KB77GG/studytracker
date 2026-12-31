(async function () {
  'use strict';
  const $ = id=>document.getElementById(id);
  const config = JSON.parse(document.body.dataset.exam);
  const {section,owner} = config;
  const listening = section==='listening';
  const base = location.pathname+'/'+section;
  const storage = owner+':'+base;
  const messages = {
    off:'本场未启用监考，桌面端暂不可考',monitor:'本场仅记录行为，桌面端需要强制监考',
    integrity_unavailable:'暂时无法核验监考状态',device_conflict:'本场已绑定其他设备',
    locked:'阅读已锁定',away:'请返回考试窗口',material_unavailable:'试卷或录音暂不可用',
    prepare_required:'需要重新登记设备并确认承诺',page_changed:'考试页面已变化，请重新核验',
    forbidden:'场次或账号不可用',desktop_not_enabled:'账号暂不可用',login_required:'登录已失效',
    desktop_paused:'桌面端暂停使用，本场还没有开始计时',client_upgrade_required:'请先更新桌面端，本场还没有开始计时',
    exam_inactive:'老师已暂停本场模考'
  };
  if (config.receipt) {
    $('receipt').innerHTML = DesktopExamPaper.receipt(config.receipt);
    $('receipt').hidden = false;
    for (const button of $('receipt').querySelectorAll('[data-check]')) {
      button.onclick=()=>{
        const heading=$('check-'+button.dataset.check);
        heading.focus();
        heading.scrollIntoView({block:'start'});
      };
    }
    return;
  }
  const previous = JSON.parse(sessionStorage.getItem('exam-delivery') || 'null');
  const page = previous?.page || crypto.randomUUID().replaceAll('-','');
  sessionStorage.setItem(storage,page);
  const events = previous?.events || [];
  let last = Math.max(events.at(-1)?.client_ts||0,config.clock||0);
  const clock = DesktopExamGuard.steadyClock(last);
  let active = !!config.started, state=config.guard, proof='', busy=false, done=false;
  let pending = !!previous?.pending, interrupted=!!previous?.dirty;
  let server = Date.parse(config.server), anchor = performance.now(), end = Date.parse(config.deadline);
  let audioEnd=Infinity;
  // Edits are counted as long as the page lives. ``saved``: how many of them the server has.
  let edits=0, saved=0, answers={}, mounted=false, saving, playlist, flushing=false, recovery=false;
  let offline=false, frozen=false, failed=false, loginRequired=false;
  const visit=crypto.randomUUID();  // with a number: which of two saves this page sent later
  let sends=0, writing=[], late=0;  // ``writing``: the saves without an answer yet, the oldest first
  let epoch=0, verifying=false, wakeTimer;
  let lacking=0;  // before the start: when to look again for a paper or recording which is gone
  let stopped=false;  // before the start: the teacher has stopped the exam
  const now = ()=>server+performance.now()-anchor;
  const due = ()=>active && now()>=end;
  function checkpoint() {
    if (failed) return false;
    try {
      sessionStorage.setItem('exam-delivery',JSON.stringify({page,events,pending,dirty:interrupted||saved!==edits}));
      if (!window.dispatchEvent(new Event('exam-checkpoint',{cancelable:true}))) return true;
    } catch { /* No answer writes if we cannot retain monitoring events. */ }
    failed=true;
    stop('integrity_unavailable');
    notice('无法保留监考记录，请联系监考人员。');
    return false;
  }
  function statusText(id,value) {
    const el=$(id);
    if (el.textContent!==value) el.textContent=value;
  }
  function warn(text) { statusText('warning',text); }
  function notice(message='') {
    if (loginRequired) return;
    if (frozen) message='时间已到，已停止作答。'+(offline?'连接中断，恢复后核对收卷结果。':'正在核对收卷结果。');
    else if (verifying && !state.is_locked && !$('desk').hidden) {
      message=offline?'连接中断，联网核验前暂停作答。计时继续，到时只收服务器草稿。':
        watcher.away()?'请返回考试窗口。计时继续，返回后将重新核验。':'正在核对服务器时间和监考状态，计时继续。';
    }
    $('notice').classList.toggle('restored',message.startsWith('连接已恢复') || message.startsWith('已恢复'));
    statusText('notice',message);
    $('notice').hidden=!message;
  }
  function savedLabel(message,dirty=false) {
    if (loginRequired) return;
    if (frozen) { message='等待收卷回执'; dirty=true; }
    $('save').classList.toggle('pending',dirty);
    statusText('save',message);
  }
  function haltAudio() {
    playlist?.destroy();
    playlist=null;
    $('audio').onerror=$('audio').onplaying=null;
    $('audio').pause();
    if ($('audio').hasAttribute('src') && $('audio').readyState===0) {
      // Cancel outstanding metadata before a new playlist can use this node.
      $('audio').removeAttribute('src');
      $('audio').load();
    }
    $('player').hidden=true;
  }
  function stop(reason) {
    $('confirm').close();
    $('intro').hidden=$('desk').hidden=true;
    $('blocked').hidden=false;
    $('blocked').classList.toggle('locked',reason==='locked');
    if (loginRequired) {
      clearTimeout(wakeTimer);
      clearTimeout(saving);
      clearTimeout(late);
      haltAudio();
      $('retry').hidden=$('leave').hidden=$('notice').hidden=true;
      $('reason').textContent=messages.login_required;
      $('help').textContent='请从应用菜单完全退出学习桌，在原设备上用原账号和最新密码重新登录，核对收卷结果。考试计时不会暂停，以服务器已保存的答案为准。';
      statusText('save','尚未确认收卷');
      warn('');
      return;
    }
    if (frozen) return stoppedAtDeadline();
    lacking=reason==='material_unavailable' && !active ? performance.now()+8000 : 0;
    stopped=reason==='exam_inactive';
    if (stopped) $('leave').hidden=false;
    $('reason').textContent=messages[reason] || '无法确认考试状态';
    $('help').textContent=(reason==='locked' ? state.locked_reason+'。请联系监考人员解锁。' :
      reason==='device_conflict' ? '请使用原设备，或联系监考人员重置设备登记。' :
      reason==='login_required' ? '请在原设备重新打开应用，用原账号登录后继续。' :
      stopped ? (listening ? '' : '听力已交卷，阅读')+'还没有开始计时。请联系老师，恢复后这里会自动继续。' :
      lacking ? '还没有开始计时。请告诉监考人员，试卷和录音恢复后这里会自动继续。' : '请稍后重试或联系监考人员。')+
      (active?'考试仍在计时，到时按服务器已保存的答案收卷。':'');
    if (reason==='locked') {
      warn('');
      clearTimeout(saving);
      if (mounted) {
        interrupted ||= saved!==edits;
        saved=edits;
        mounted=false;
        savedLabel(interrupted?'未确认的修改不计入草稿':'以服务器草稿为准',interrupted);
      }
    }
    if (active) haltAudio();
  }
  function report(next) {
    if (!next) return;
    const unlocked=state.is_locked && !next.is_locked;
    state=next;
    if (unlocked) notice('已解除锁定，正在核对服务器草稿。');
    statusText('guard',(state.exempt?'已豁免':state.mode==='enforce'?'强制监考':'等待核验')+
      '　离开 '+Number(state.leave_count||0)+' 次');
    const limit=document.createElement('strong');
    limit.textContent=state.unlock_count?'再次离开或累计再离开 30 秒':
      `${state.max_leaves} 次或 ${state.max_hidden_seconds} 秒`;
    if (state.exempt) $('limits').textContent='监考人员已设置本场豁免。';
    else $('limits').replaceChildren(state.unlock_count?'解锁后':'阅读时每次离开满 2 秒，返回或到时会检查。听读累计达 ',limit,
      state.unlock_count?' 将重锁。':' 就会锁定。','请联系监考人员解锁。禁止复制、剪切、粘贴和拖放。');
    if (state.is_locked) { verifying=false; clearTimeout(wakeTimer); stop('locked'); }
    else if (state.exempt || frozen || !active) warn('');
    else if (state.unlock_count && !listening) warn('已解锁，再次离开将重锁');
    else if (verifying) warn('');
    else if (state.leave_count>0) warn(listening && now()<audioEnd &&
      $('retryAudio').hidden?'离开已记录，听力继续播放':'请保持在考试窗口');
  }
  function enqueue(type,signal,stamp=Date.now()) {
    const age=Math.max(0,Date.now()-stamp);
    if (failed || done || (due() && now()-age>=end)) return;
    last=Math.max(clock()-age,last+1);
    events.push({type,signal,client_ts:last});
    if (checkpoint()) void flush();
  }
  const watcher=DesktopExamGuard.watch({win:window,doc:document,active:()=>active&&!done,exempt:()=>state.exempt,
    warn,send:enqueue,protect});
  const checkGap=DesktopExamGuard.gapDetector(()=>{
    if (active && !done && !frozen) protect({away:watcher.away(),powerEdge:true});
  });
  function guarded(submitting=false) {
    return verifying || watcher.away() || (pending && !submitting) || frozen || failed || done || due() || state.is_locked;
  }
  function protect({away,asleep,powerEdge}) {
    if (done || failed || frozen || loginRequired) return;
    epoch++;
    clearTimeout(wakeTimer);
    clearTimeout(saving);
    $('confirm').close();
    $('desk').inert=true;
    // Ordinary focus loss does not stop the listening timeline. Sleep, lock,
    // clock gaps and returns require a new server position before playback.
    if (!powerEdge && !asleep && away && !verifying) return;
    verifying=true;
    haltAudio();
    warn('');
    notice();
    if (!away && !state.is_locked) wakeTimer=setTimeout(()=>void resume(),80);
  }
  function intercept(event) {
    if (!active) return;
    checkGap();
    if (guarded()) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }
  for (const type of ['keydown','pointerdown','click','beforeinput','input','change']) {
    $('desk').addEventListener(type,intercept,true);
  }
  $('confirm').addEventListener('click',intercept,true);
  window.addEventListener('exam-close',()=>{
    if (active && !done) warn(loginRequired ? '请从应用菜单退出学习桌' : '考试进行中不能关闭窗口');
  });
  window.addEventListener('online',()=>{
    if (active && verifying && !watcher.away() && !state.is_locked) void resume();
  });
  function stoppedAtDeadline() {
    $('reason').textContent='本卷时间已到';
    $('help').textContent='作答已结束。联网后自动核对收卷状态，以服务器最后保存的答案为准。';
    $('retry').hidden=true;
  }
  function freeze() {
    if (frozen) return;
    frozen=true;
    warn('');
    if (!$('blocked').hidden) stoppedAtDeadline();
    $('intro').hidden=true;
    clearTimeout(saving);
    $('desk').inert=true;
    $('confirm').close();
    haltAudio();
    savedLabel();
    notice();
  }
  function replaced(duplicate) {
    done=true;
    epoch++;
    clearTimeout(saving);
    clearTimeout(wakeTimer);
    haltAudio();
    sessionStorage.removeItem(storage);
    sessionStorage.removeItem('exam-delivery');
    $('confirm').close();
    $('intro').hidden=$('desk').hidden=$('retry').hidden=$('notice').hidden=true;
    $('blocked').hidden=false;
    $('blocked').classList.remove('locked');
    for (const link of $('blocked').querySelectorAll('a')) link.hidden=true;
    $('reason').textContent=duplicate ? '这一场是重复的，老师已停用' : '老师已为你更换试卷';
    $('help').textContent=duplicate ? '这一场不计成绩，以另一场为准。正在离开这一场…'
      : '原场不计成绩。准备好后再开始。正在打开新试卷的准备页…';
    warn('');
    for (const id of ['save','clock','mode']) statusText(id,'');
    // The old address leads on to the new preparation page, or to the desk.
    const leave=()=>{ location.reload(); setTimeout(leave,8000); };
    setTimeout(leave,2500);
  }
  let chain=Promise.resolve();
  // One request after the other, except for one which goes out ``beside`` them, until ``quit`` ends it.
  function post(action,payload={},beside=false,quit=null) {
    const generation=epoch;
    async function run() {
      checkGap();
      const sent=performance.now();
      if (loginRequired || done || (generation!==epoch && !['expire','event'].includes(action))) return null;
      if (['save','submit'].includes(action) &&
          (guarded(action==='submit') || events.length || $('desk').hidden)) return null;
      try {
        // Take the snapshot only once earlier requests have settled. Preserve
        // event identities across timeouts, reload, lost replies and relaunch.
        const n=['event','resume','expire'].includes(action)?Math.min(events.length,512):0;
        if (n) {
          const stamp=clock();
          const trail=events.slice(0,n).map(e=>({...e,queued_ms:Math.min(86400000,Math.max(0,stamp-e.client_ts))}));
          if (action==='event') payload=trail.shift();
          if (trail.length) payload.trail=trail;
        }
        if (action==='event' && !payload.type) return null;
        const limit=AbortSignal.timeout(8000);
        const response=await fetch(base+'/'+action,{
          method:'POST',headers:{'Content-Type':'application/json','X-Practice-Owner':owner},
          cache:'no-store', signal:quit?AbortSignal.any([limit,quit.signal]):limit,
          body:JSON.stringify({page,...payload})
        });
        const data=await response.json();
        if (loginRequired || done) return null;
        if (response.status===401 && data.error==='login_required') {
          loginRequired=true;
          epoch++;
          stop(data.error);
          return null;
        }
        if (data.error==='replaced' || data.error==='duplicate') { replaced(data.error==='duplicate'); return null; }
        if (data.error==='not_started' || data.error==='exam_inactive') {
          if (offline) { offline=false; notice('连接已恢复。'); }
          if (data.error==='exam_inactive') stop(data.error);
          else if (stopped) { done=true; location.reload(); }  // the teacher has opened it again
          return null;
        }
        if (data.next) {
          done=true;
          haltAudio();
          sessionStorage.removeItem(storage);
          sessionStorage.removeItem('exam-delivery');
          location.reload();
          return null;
        }
        checkGap();
        // A pre-sleep response can acknowledge delivered events, but cannot
        // confirm the clock, unlock the desk or restart a discarded playlist.
        const stale=generation!==epoch && active;
        if (data.server && !stale) {
          const stamp=Date.parse(data.server);
          server=active?Math.max(now(),stamp):stamp;
          anchor=performance.now();
          end=Date.parse(data.deadline);
          active=!!data.started;
        }
        if (n && (data.ok || data.error==='locked')) {
          events.splice(0,n);
          checkpoint();
        }
        if (stale) return null;
        if (action==='resume' && performance.now()-sent>1500 && data.ok) {
          protect({away:watcher.away(),powerEdge:true});
          return null;
        }
        report(data.guard);
        if (!response.ok || !data.ok) {
          if (data.error==='audio_in_progress') { notice('听力尚未结束，请稍后再试'); return null; }
          if (data.error==='not_expired') return null;
          if (data.error==='away') notice('请返回窗口，正在重新核验');
          else if (data.error==='prepare_required') intro();
          else {
            if (data.error==='locked') verifying=false;
            stop(data.error);
          }
          return null;
        }
        if (offline) {
          offline=false;
          if (mounted && !pending && saved===edits && !frozen) savedLabel('连接已恢复 · 已核验监考状态');
          notice(state.is_locked?'连接已恢复，请等待解锁。':saved!==edits?'连接已恢复，正在核对未确认的修改。':'连接已恢复，计时以服务器为准。');
        } else if (action==='save' || action==='prepare') notice();
        return data;
      } catch {
        if (quit?.signal.aborted) return null;
        offline=true;
        if (active && !frozen && !pending && saved===edits) savedLabel('连接中断 · 以服务器草稿为准',true);
        notice(pending?'连接中断，交卷待确认。恢复后将核对结果，请勿重复提交。':
          active?'监考连接中断，计时继续。'+(saved!==edits?'修改尚未确认，请勿刷新或退出。':'')+'到时只收服务器草稿。':
          action==='start'?'开考结果待确认，服务器可能已开始计时。请重试。':'连接中断，请重试。');
        return null;
      }
    }
    if (beside) return run();
    const result=chain.then(run);
    chain=result.catch(()=>{});
    return result;
  }
  async function flush() {
    if (flushing || !active || done || recovery) return;
    flushing=true;
    try {
      while (events.length && !done && !due()) {
        if (!await post('event')) break;
      }
    } finally { flushing=false; }
  }
  function intro() {
    if (active) haltAudio();
    $('blocked').hidden=$('desk').hidden=true;
    $('intro').hidden=false;
    $('start').hidden=true;
    $('prepare').hidden=false;
    $('heardRow').hidden=$('sound').hidden=!listening;
    guardStart();
  }
  function guardStart() {
    $('prepare').disabled=busy || !$('pledge').checked || (listening&&!$('heard').checked);
    $('start').disabled=$('prepare').disabled || !proof;
  }
  $('heard').onchange=$('pledge').onchange=guardStart;
  $('sound').onclick=async ()=>{
    $('sound').disabled=true;
    try {
      const ctx=new AudioContext();
      await ctx.resume();
      const tone=ctx.createOscillator(), volume=ctx.createGain();
      volume.gain.value=.08;
      tone.connect(volume).connect(ctx.destination);
      tone.start(); tone.stop(ctx.currentTime+.8);
      await new Promise(resolve=>{tone.onended=resolve;});
      await ctx.close();
      $('heard').disabled=false;
      $('sound').textContent='再次试听';
      $('sound').classList.add('done');
    } catch { notice('试听失败，请检查耳机后重试'); }
    $('sound').disabled=false;
  };
  async function prepare() {
    busy=true; guardStart();
    const ok=await post('prepare',{pledge:$('pledge').checked,sound:listening && $('heard').checked});
    busy=false;
    if (ok) {
      if (active) return resume();
      proof=ok.proof;
      $('prepare').hidden=true;
      $('start').hidden=false;
      $('start').textContent=listening?'开始听力并计时':'开始阅读并计时';
      if (lacking) {
        lacking=0;
        $('blocked').hidden=true;
        $('intro').hidden=false;
        notice('试卷和录音已恢复，可以开始了。');
      }
    }
    guardStart();
  }
  $('prepare').onclick=prepare;
  $('start').onclick=async ()=>{
    busy=true; guardStart();
    const ok=await post('start',{proof});
    busy=false; guardStart();
    if (ok) {
      watcher.update();
      if (!watcher.away() && !verifying) open(ok);
    }
  };
  function audio(data) {
    haltAudio();
    if ($('audio').dataset.loaded) {
      const fresh=$('audio').cloneNode(false);
      fresh.removeAttribute('src');
      $('audio').replaceWith(fresh);
    }
    const media=$('audio');
    media.dataset.loaded='1';
    const start=Date.parse(data.started);
    const position=SimulationAudio.timelinePosition(data.durations,Date.parse(data.started),now());
    $('player').hidden=false;
    $('retryAudio').hidden=true;
    function complete() {
      $('playing').textContent='听力已结束，请检查答案';
      if (!done && now()>=audioEnd) void post('complete');
    }
    if (position.complete) return complete();
    const fail=()=>{
      if (done || frozen || playlist!==current) return;
      playlist.destroy();
      media.pause();
      $('playing').textContent='录音中断，计时继续';
      $('retryAudio').hidden=false;
    };
    $('retryAudio').onclick=()=>resume();
    const resources=data.durations.map((duration,i)=>({duration,url:base+'/audio/'+(i+1)}));
    const current=playlist=SimulationAudio.createLockedPlaylist({audio:media,resources,onError:fail,onComplete:complete,
      offsetAtMetadata:i=>{
        checkGap();
        const cursor=SimulationAudio.timelinePosition(data.durations,start,now());
        return !verifying && !due() && !cursor.complete && cursor.sectionIndex===i ? cursor.offsetSeconds : NaN;
      },
      onSectionChange:i=>{
        $('playing').textContent='正在播放 Part '+(i+1);
        if (i!==0 || position.sectionIndex===0) $('tabs').children[i]?.click();
      }});
    media.onerror=fail;
    media.onplaying=()=>{
      // A stalled connection can finish decoding a previous part well after
      // its slot. Stop it and require a fresh server position to recover.
      const part=Number(media.currentSrc.split('/').pop())-1;
      const cursor=start+1000*(data.durations.slice(0,part).reduce((a,b)=>a+b,0)+media.currentTime);
      checkGap();
      if (now()-cursor>1000 || playlist!==current || verifying || due()) fail();
    };
    $('volume').oninput=()=>playlist?.setVolume($('volume').value);
    $('volume').oninput();
    void playlist.loadSection(position.sectionIndex,position.offsetSeconds);
  }
  function open(data) {
    if (state.is_locked || done || failed || frozen || watcher.away() || verifying) return;
    if (due()) return freeze();
    $('desk').inert=false;
    $('blocked').hidden=$('intro').hidden=true;
    $('desk').hidden=false;
    $('mode').textContent=listening?'听力':'阅读';
    $('manual').textContent=listening?'交听力卷':'交阅读卷';
    const keep=mounted && saved!==edits;
    const unchanged=mounted && (keep || (Object.keys(data.answers).length===Object.keys(answers).length &&
      Object.keys(answers).every(key=>data.answers[key]===answers[key])));
    mounted=true;
    if (!unchanged) { saved=edits; answers=data.answers; }
    $('mark').innerHTML='<span></span>'.repeat(16);
    for (const item of $('mark').children) item.textContent=config.mark;
    $('manual').hidden=listening;
    if (listening) audioEnd=Date.parse(data.started)+data.durations.reduce((a,b)=>a+b,0)*1000;
    if (!unchanged) DesktopExamPaper.render(data.units,base,answers,()=>{
      if (edits++===saved) checkpoint();
      savedLabel(offline?'修改未确认，等待重连':'尚未保存',true);
      saveSoon();
    });
    if (keep) savedLabel('保留未保存的输入，等待重试',true);
    else savedLabel(Object.keys(answers).length?'已恢复服务器草稿':'作答后自动保存到服务器');
    if (state.unlock_count && !verifying) notice();
    if (interrupted) {
      notice('已恢复服务器草稿，退出或锁定前未确认的修改请重新核对。');
      interrupted=false;
      checkpoint();
    }
    if (listening) audio(data);
    report(state);
    watcher.update();
    reconcile();
    if (pending) {
      pending=false;
      checkpoint();
      notice('服务器仍显示本卷进行中，请核对答案后再交卷。');
    }
  }
  function reconcile() {
    if (state.hidden_at && !watcher.away() && !events.some(e=>e.type==='visible')) {
      enqueue('visible');
    }
    void flush();
  }
  // Comes back for what is still unsaved while the student types on: every three seconds, and
  // near the end within a quarter of the time which is left. practice_shell.js does the same.
  const quarter=()=>(end-now())/4;
  const near=()=>quarter()<3000;
  function insist() {
    if (late || loginRequired) return;
    late=setTimeout(()=>{
      late=0;
      if (saved===edits || done || failed || due()) return;
      void save();
      insist();
    },Math.max(500,Math.min(3000,quarter())));
  }
  function saveSoon() {
    clearTimeout(saving);
    saving=setTimeout(save,400);
    insist();
  }
  const sheet=()=>({answers:{...answers},browser:visit,save:++sends});
  async function save() {
    // Near the end nothing waits for a save without an answer. The same answers go out once more, as
    // the first save may be lost. Newer ones always go out. They contain what the older saves have,
    // so the oldest of those makes room: a browser opens no more than six connections to a site.
    const beside=near();
    if (guarded() || busy || saved===edits || events.length || $('desk').hidden) return;
    if (writing.length && !beside || writing.filter(one=>one.revision===edits).length>1) return;
    if (writing.length>3) writing[0].quit.abort();
    const revision=edits, quit=new AbortController(), one={revision,quit};
    writing.push(one);
    clearTimeout(late);
    late=0;
    insist();
    savedLabel('正在保存到服务器…',true);
    const result=await post('save',sheet(),beside,quit);
    writing=writing.filter(other=>other!==one);
    if (quit.signal.aborted) return;
    if (done || state.is_locked || frozen || !mounted) return;
    if (result?.saved) saved=Math.max(saved,revision);
    if (pending) return;
    if (saved!==edits) {
      savedLabel('尚未保存，等待重试',true);
      if (result?.saved) saveSoon();  // what was typed meanwhile waits for a pause again
      return;
    }
    if (!result?.saved) return;  // the save beside this one had everything
    checkpoint();
    savedLabel('已保存到服务器 · '+new Date(result.saved).toLocaleTimeString('zh-CN',{hour12:false}));
  }
  $('manual').onclick=()=>{
    $('summary').textContent=$('count').textContent+'。'+(listening?'提交后进入阅读，不能返回听力。':'提交后整场结束。');
    $('confirm').showModal();
  };
  $('cancel').onclick=()=>$('confirm').close();
  $('submit').onclick=async ()=>{
    $('confirm').close();
    if (busy || guarded()) return;
    busy=true;
    $('desk').inert=true;
    await flush();
    if (!events.length && !guarded()) {
      pending=true;
      checkpoint();
      savedLabel('交卷待确认',true);
      await post('submit',sheet(),near());
    } else notice('请等待监考记录同步后再次交卷。');
    busy=false;
    if (!done) {
      $('desk').inert=guarded();
    }
  };
  async function resume() {
    if (recovery || done || failed || frozen || watcher.away() || busy) return;
    clearTimeout(wakeTimer);
    const generation=epoch;
    recovery=true;
    const data=await post('resume');
    recovery=false;
    if (data && generation===epoch) {
      watcher.update();
      reconcile();
      if (generation!==epoch || state.hidden_at || events.length || watcher.away()) return;
      const restored=verifying;
      verifying=false;
      if (restored) notice('已恢复作答，计时以服务器为准。');
      open(data);
      if (saved!==edits) void save();
    } else if (verifying && generation!==epoch && !watcher.away()) {
      clearTimeout(wakeTimer);
      wakeTimer=setTimeout(()=>void resume(),80);
    }
  }
  $('retry').onclick=async ()=>{
    if (active) return resume();
    if (!lacking) return location.reload();
    if (busy) return;
    await prepare();
    if (lacking && !offline) notice('还没有恢复，稍后会自动再试。');
  };
  checkpoint();
  report(state);
  if (failed) stop('integrity_unavailable');
  else if (active) void resume();
  else if (config.stopped) stop('exam_inactive');
  else if (state.mode!=='enforce') stop(state.mode || 'integrity_unavailable');
  else if (state.device_conflict) stop("device_conflict");
  else intro();
  let poll=0, polling=false;
  /* Before the clock runs: tell the server that this page is open, and hear of another paper. */
  async function waiting() {
    if (polling || busy || document.hidden || poll>performance.now()) return;
    polling=true;
    poll=performance.now()+4000;
    try { await post('event',{type:'heartbeat',client_ts:clock(),queued_ms:0}); }
    finally { polling=false; }
  }
  setInterval(async ()=>{
    if (loginRequired) return;
    if (!active && !done && lacking && lacking<performance.now() && !busy && !document.hidden) {
      lacking=performance.now()+8000;
      return await prepare();
    }
    if (!active && !done && (config.watch || stopped)) return await waiting();
    if (!active || done) return;
    checkGap();
    clock();
    const left=Math.max(0,Math.ceil((end-now())/1000));
    $('clock').textContent=[Math.floor(left/60),left%60].map(v=>String(v).padStart(2,'0')).join(':');
    if (listening && mounted && !verifying && now()>=audioEnd) {
      $('manual').hidden=false;
      if (!$('retryAudio').hidden) {
        $('retryAudio').hidden=true;
        $('playing').textContent='录音时段已结束，请检查答案';
      }
    }
    if (!left) freeze();
    if (polling || poll>performance.now() || (failed && left)) return;
    polling=true;
    try {
      poll=performance.now()+3000;
      if (!left) {
        await post('expire');
        return;
      }
      if (!$('intro').hidden || recovery || busy) return;
      if (verifying && !watcher.away() && !state.is_locked) return await resume();
      if (pending || (!mounted && !state.is_locked)) return await resume();
      await flush();
      if (events.length) return;
      const data=await post('event',{type:'heartbeat',client_ts:clock(),queued_ms:0});
      if (data) reconcile();
      if (data && !state.is_locked && (!mounted || !$('blocked').hidden ||
          (listening && !$('retryAudio').hidden && now()<audioEnd))) await resume();
      else if (data && saved!==edits && !pending) await save();
    } finally { polling=false; }
  },250);
})();
