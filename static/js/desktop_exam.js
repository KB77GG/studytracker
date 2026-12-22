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
    forbidden:'场次或账号不可用',desktop_not_enabled:'账号暂不可用',login_required:'登录已失效'
  };
  if (config.receipt) {
    $('receipt').innerHTML = DesktopExamPaper.receipt(config.receipt);
    $('receipt').hidden = false;
    return;
  }
  const page = sessionStorage.getItem(storage) || crypto.randomUUID().replaceAll('-','');
  sessionStorage.setItem(storage,page);
  let events = JSON.parse(sessionStorage.getItem(storage+':events')||'[]');
  let last = Math.max(Date.now(),events.at(-1)?.client_ts||0);
  let active = !!config.started, state=config.guard, proof='', busy=false, done=false;
  let pending = sessionStorage.getItem(storage+':pending')==='1';
  let server = Date.parse(config.server), anchor = performance.now(), end = Date.parse(config.deadline);
  let audioEnd=Infinity;
  let edits=0, saved=0, answers={}, mounted=false, saving, playlist, flushing=false, recovery=false;
  const now = ()=>server+performance.now()-anchor;
  const saveQueue = ()=>sessionStorage.setItem(storage+':events',JSON.stringify(events));
  function warn(text) { $('warning').textContent=text; }
  function notice(message='') {
    $('notice').textContent=message;
    $('notice').hidden=!message;
  }
  function savedLabel(message,dirty=false) {
    $('save').classList.toggle('pending',dirty);
    $('save').textContent=message;
  }
  function haltAudio() {
    playlist?.destroy();
    playlist=null;
    $('audio').pause();
    $('player').hidden=true;
  }
  function stop(reason) {
    $('confirm').close();
    $('intro').hidden=$('desk').hidden=true;
    $('blocked').hidden=false;
    $('reason').textContent=messages[reason] || '无法确认考试状态';
    $('help').textContent=(reason==='locked' ? state.locked_reason+'。请联系监考人员解锁。' :
      reason==='device_conflict' ? '请使用原设备，或联系监考人员重置设备登记。' : '请稍后重试或联系监考人员。')+
      (active?'考试仍在计时，到时按服务器已保存的答案收卷。':'');
    if (active) haltAudio();
  }
  function report(next) {
    if (!next) return;
    state=next;
    $('guard').textContent = (state.exempt?'已豁免':state.mode==='enforce'?'强制监考':'等待核验')+
      '　离开 '+Number(state.leave_count||0)+' 次';
    $('limits').textContent=state.exempt?'监考人员已设置本场豁免。':
      state.unlock_count?'解锁后再次离开，或累计再离开 30 秒，将重新锁定。':
      `阅读锁定条件为累计离开 ${state.max_leaves} 次或 ${state.max_hidden_seconds} 秒。考试期间禁止复制、剪切、粘贴和拖放。`;
    if (state.leave_count>0 && !state.exempt) warn(listening?'离开已记录，听力继续播放':'离开已记录，请保持在本窗口');
    if (state.unlock_count && !state.is_locked && !state.exempt && !listening) warn('已解锁，再次离开将重锁');
    if (state.exempt) warn('');
    if (state.is_locked) stop('locked');
  }
  const watcher=DesktopExamGuard.watch({win:window,doc:document,active:()=>active&&!done,exempt:()=>state.exempt,
    warn,send(type,signal) {
      last=Math.max(Date.now(),last+1);
      events.push({type,signal,client_ts:last});
      saveQueue();
      void flush();
    }});
  let chain=Promise.resolve();
  function post(action,payload={}) {
    async function run() {
      if (done) return null;
      try {
        if (action==='event' && payload.type!=='heartbeat') {
          payload.queued_ms=Math.min(86400000,Math.max(0,Date.now()-payload.client_ts));
        }
        const response=await fetch(base+'/'+action,{
          method:'POST',headers:{'Content-Type':'application/json','X-Practice-Owner':owner},
          cache:'no-store', signal:AbortSignal.timeout(8000),
          body:JSON.stringify({page,...payload})
        });
        const data=await response.json();
        if (data.next) {
          done=true;
          haltAudio();
          for (const suffix of ['',':events',':pending']) sessionStorage.removeItem(storage+suffix);
          location.reload();
          return null;
        }
        if (data.server) {
          server=Date.parse(data.server); anchor=performance.now(); end=Date.parse(data.deadline);
          active=!!data.started;
        }
        report(data.guard);
        if (!response.ok || !data.ok) {
          if (data.error==='audio_in_progress') { notice('听力尚未结束，请稍后再试'); return null; }
          if (data.error==='not_expired') return null;
          if (data.error==='away') notice('请返回窗口，正在重新核验');
          else if (data.error==='prepare_required') intro();
          else stop(data.error);
          return null;
        }
        if (!pending) notice();
        return data;
      } catch {
        notice(pending?'交卷待确认，连接恢复后请核对回执。':'监考连接中断，正在重试。计时继续，未保存的答案请勿刷新。');
        return null;
      }
    }
    const result=chain.then(run);
    chain=result.catch(()=>{});
    return result;
  }
  async function flush() {
    if (flushing || !active || done) return;
    flushing=true;
    try {
      while (events.length && !done) {
        const e=events[0];
        const ok=await post('event',{...e});
        if (!ok) break;
        events.shift();
        saveQueue();
        if (e.type==='hidden' && !watcher.away()) reconcile();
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
    } catch { notice('试听失败，请检查耳机后重试'); }
    $('sound').disabled=false;
  };
  $('prepare').onclick=async ()=>{
    busy=true; guardStart();
    const ok=await post('prepare',{pledge:$('pledge').checked,sound:listening && $('heard').checked});
    busy=false;
    if (ok) {
      if (active) return resume();
      proof=ok.proof;
      $('prepare').hidden=true;
      $('start').hidden=false;
      $('start').textContent=listening?'开始听力并计时':'开始阅读并计时';
    }
    guardStart();
  };
  $('start').onclick=async ()=>{
    busy=true; guardStart();
    const ok=await post('start',{proof});
    busy=false; guardStart();
    if (ok) open(ok);
  };
  function audio(data) {
    haltAudio();
    const media=$('audio');
    const position=SimulationAudio.timelinePosition(data.durations,Date.parse(data.started),now());
    $('player').hidden=false;
    $('retryAudio').hidden=true;
    function complete() {
      $('playing').textContent='听力已结束，请检查答案';
      if (!done && now()>=audioEnd) void post('complete');
    }
    if (position.complete) return complete();
    const fail=()=>{
      $('playing').textContent='录音中断，计时继续';
      $('retryAudio').hidden=false;
    };
    $('retryAudio').onclick=()=>resume();
    media.onerror=fail;
    const resources=data.durations.map((duration,i)=>({duration,url:base+'/audio/'+(i+1)}));
    playlist=SimulationAudio.createLockedPlaylist({audio:media,resources,onError:fail,onComplete:complete,
      onSectionChange:i=>{
        $('playing').textContent='正在播放 Part '+(i+1);
        if (i!==0 || position.sectionIndex===0) $('tabs').children[i]?.click();
      }});
    $('volume').oninput=()=>playlist?.setVolume($('volume').value);
    $('volume').oninput();
    void playlist.loadSection(position.sectionIndex,position.offsetSeconds);
  }
  function open(data) {
    if (state.is_locked || done) return;
    $('blocked').hidden=$('intro').hidden=true;
    $('desk').hidden=false;
    $('mode').textContent=listening?'听力':'阅读';
    $('manual').textContent=listening?'交听力卷':'交阅读卷';
    const keep=mounted && saved!==edits;
    mounted=true;
    if (!keep) { edits=saved=0; answers=data.answers; }
    $('mark').innerHTML='<span></span>'.repeat(16);
    for (const item of $('mark').children) item.textContent=config.mark;
    $('manual').hidden=listening;
    if (listening) audioEnd=Date.parse(data.started)+data.durations.reduce((a,b)=>a+b,0)*1000;
    DesktopExamPaper.render(data.units,base,answers,()=>{
      edits++;
      savedLabel('尚未保存',true);
      clearTimeout(saving);
      saving=setTimeout(save,400);
    });
    if (keep) savedLabel('保留未保存的输入，等待重试',true);
    else savedLabel(Object.keys(answers).length?'已恢复服务器草稿':'作答后自动保存');
    if (listening) audio(data);
    watcher.update();
    reconcile();
    if (pending) {
      pending=false;
      sessionStorage.removeItem(storage+':pending');
      notice('服务器尚未收到交卷，请核对答案后重新交卷。');
    }
  }
  function reconcile() {
    if (state.hidden_at && !watcher.away() && !events.some(e=>e.type==='visible')) {
      events.push({type:'visible',client_ts:Date.now()});saveQueue();
    }
    void flush();
  }
  async function save() {
    if (done || busy || saved===edits || watcher.away() || events.length || $('desk').hidden) return;
    const revision=edits;
    savedLabel('正在保存…',true);
    const result=await post('save',{answers:{...answers}});
    if (result?.saved && revision===edits && !pending) {
      saved=revision;
      savedLabel('已保存 · '+new Date(result.saved).toLocaleTimeString('zh-CN',{hour12:false}));
    } else if (!pending) savedLabel('尚未保存，等待重试',true);
  }
  $('manual').onclick=()=>{
    $('summary').textContent=$('count').textContent+'。'+(listening?'提交后进入阅读，不能返回听力。':'提交后整场结束。');
    $('confirm').showModal();
  };
  $('cancel').onclick=()=>$('confirm').close();
  $('submit').onclick=async ()=>{
    $('confirm').close();
    if (busy || state.is_locked || watcher.away()) return;
    busy=true;
    $('desk').inert=true;
    await flush();
    if (!events.length && !state.is_locked) {
      pending=true;
      sessionStorage.setItem(storage+':pending','1');
      savedLabel('交卷待确认',true);
      await post('submit',{answers:{...answers}});
    } else notice('请等待监考记录同步后再次交卷。');
    busy=false;
    if (!done) {
      $('desk').inert=false;
      if (pending) $('manual').textContent='重新确认交卷';
    }
  };
  async function resume() {
    if (recovery || done) return;
    recovery=true;
    const data=await post('resume');
    recovery=false;
    if (data) open(data);
  }
  $('retry').onclick=()=>active ? resume() : location.reload();
  report(state);
  if (active) void resume();
  else if (state.mode!=='enforce') stop(state.mode || 'integrity_unavailable');
  else if (state.device_conflict) stop("device_conflict");
  else intro();
  let poll=0, polling=false;
  setInterval(async ()=>{
    if (!active || done) return;
    const left=Math.max(0,Math.ceil((end-now())/1000));
    $('clock').textContent=[Math.floor(left/60),left%60].map(v=>String(v).padStart(2,'0')).join(':');
    if (listening && mounted && now()>=audioEnd) {
      $('manual').hidden=false;
      if (!$('retryAudio').hidden) {
        $('retryAudio').hidden=true;
        $('playing').textContent='录音时段已结束，请检查答案';
      }
    }
    if (polling || poll>performance.now()) return;
    polling=true;
    try {
    poll=performance.now()+3000;
    if (!left) {
      $('desk').inert=true;
      $('confirm').close();
      savedLabel('时间已到，等待收卷回执',true);
      const data=await post('expire');
      if (!done && !data && now()<end) $('desk').inert=false;
      return;
    }
    if (!$('intro').hidden) return;
    await flush();
    if (events.length) return;
    const data=await post('event',{type:'heartbeat',client_ts:Date.now(),queued_ms:0});
    if (data) reconcile();
    if (data && !state.is_locked && (!mounted || !$('blocked').hidden)) await resume();
    else if (data && saved!==edits && !pending) await save();
    } finally { polling=false; }
  },250);
})();
