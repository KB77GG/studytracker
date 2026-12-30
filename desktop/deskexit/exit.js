// Only inserted by the offline fixture, after D43 modules and before reader.mount.
(() => {
  'use strict';
  const el=id=>document.getElementById(id);
  if (document.currentScript.hasAttribute('data-guest')) {
    const form=document.querySelector('#welcome form');
    let submitted=false;
    form.addEventListener('submit',event=>{
      if (submitted) return event.preventDefault();
      submitted=true;
      form.inert=true;
      form.setAttribute('aria-busy','true');
    });
    addEventListener('pageshow',event=>{ if (event.persisted) location.replace('/practice/desktop/'); });
    return;
  }
  const start=JSON.parse(document.currentScript.dataset.start);
  document.currentScript.removeAttribute('data-start');
  const root=document.documentElement, gate=el('exitGate'), retry=el('exitRetry');
  const home='/practice/desktop/', out=home+'logout';
  const api=window.SageResume, failure=el('failure');
  const text=(zh,en)=>start.lang==='en'?en:zh;
  const report=value=>window.__fixtureExit(value);
  const signing=text('正在退出账号…','Signing out…');
  const waiting=text('正在核对最后一次保存…','Checking your last save…');
  const warning=text('最后的修改未确认。退出后请原学员重新登录核对。','Last change unconfirmed. Sign back in to check it.');
  const lost=text('登录或访问权限已变化。请先退出当前账号。','Access changed. Sign out of the current account first.');
  let phase='study', pending=0, retaining=false, issue='', retired=false;
  const busy=()=>pending>0 || retaining;
  const record=()=>{
    if (!['sent','exam'].includes(phase)) report(busy() || issue ? 'uncertain':'settled');
  };
  const gone=()=>Object.assign(Error('Retired document'),{status:403});
  new MutationObserver(()=>{
    if (retired && failure.open) failure.close();
  }).observe(failure,{attributes:true,attributeFilter:['open']});

  function cover(message,action='') {
    // The earlier preload listener may already have appended its status.
    // Keep its shield in force, but give the decision and save dialog priority.
    root.setAttribute('data-exit',phase);
    gate.hidden=false;
    el('exitMessage').textContent=message;
    retry.hidden=!action;
    retry.textContent=action;
    if (!failure.open) (action?retry:gate).focus({preventScroll:true});
  }
  function navigate(anchor=false) {
    phase='sent';
    report('intent');
    cover(signing);
    if (!anchor) location.replace(out);
  }
  function decision() {
    phase='decision';
    cover(issue || warning,text('知晓风险，仍要退出','Sign out anyway'));
  }
  function drain() {
    record();
    if (phase!=='saving' || busy()) return;
    if (issue) decision();
    else navigate();
  }
  function stop(reason) {
    if (retired || phase==='exam' || phase==='sent') return;
    retired=true;
    if (failure.open) failure.close();
    if (reason==='exam') {
      phase='exam';
      cover(text('考试优先，正在返回学习桌入口…','Returning to the exam entrance…'));
      location.replace(home);
      return;
    }
    if (busy() || issue) {
      issue=lost+' '+(issue || warning);
      report('uncertain');
      decision();
    } else {
      phase='blocked';
      cover(lost,text('退出当前账号','Sign out'));
    }
  }

  // Keep the original save/receipt loop. A retry is a real user click on
  // its dialog. Never trigger retry, discard or a second write from here.
  if (api) {
    const {begin,finish,reset,save,records,blocked}=api;
    api.blocked=action=>phase!=='study' || blocked(action);
    api.begin=()=>{ pending++; record(); begin(); };
    api.finish=()=>{ pending=Math.max(0,pending-1); finish(); drain(); };
    api.reset=failed=>{
      if (pending) { issue=warning; pending=0; }
      reset(failed);
      drain();
    };
    api.save=async (...args)=>{
      try { return await save(...args); }
      catch (error) { issue=warning; throw error; }
    };
    api.records=async (...args)=>{
      if (phase!=='study' || busy()) return;
      retaining=true;
      record();
      try { await records(...args); }
      finally { retaining=false; drain(); }
    };
  }

  // The single server-bound sample has already authenticated. Satisfy the
  // inherited module's one-shot startup in memory. There is no second form.
  const read=window.fetch.bind(window);
  let first=true, admitted=false;
  document.addEventListener('DOMContentLoaded',()=>{
    if (el('content').hasAttribute('data-desk-started')) el('bootExit').remove();
  });
  const launch=new MutationObserver(()=>{
    if (!first || el('signIn').hidden || el('loginA').disabled) return;
    first=false;
    launch.disconnect();
    el(start.sample==='a'?'loginA':'loginB').click();
  });
  launch.observe(el('signIn'),{subtree:true,attributes:true,attributeFilter:['hidden','disabled']});
  window.fetch=async (path,opts={})=>{
    if (path==='/entry' && first) return Response.json({lang:start.lang,challenge:'bound',receipts:true});
    if (path==='/login' && !admitted && !first && JSON.parse(opts.body).sample===start.sample) {
      admitted=true;
      return Response.json(start);
    }
    if (['/entry','/login','/logout'].includes(path)) {
      stop('changed');
      throw Error('No sample session transitions');
    }
    if (retired || phase==='sent' || (phase!=='study' && !['/check','/change'].includes(path)))
      throw gone();
    const retain=path==='/retain';
    if (retain) issue=text('保留或清除记录的结果未确认。请原学员重新登录核对。','Keep or clear not confirmed. Sign back in to check.');
    let reply;
    try { reply=await read(path,opts); }
    catch (error) { throw retired ? gone() : error; }
    const state=reply.headers.get('x-fixture-state');
    if (state && state!=='mock' || reply.status===401) stop(state);
    if (retired || phase==='sent') throw gone();
    if (retain && reply.ok) {
      const result=await reply.clone().json();
      if (result.ok===true && result.retained===(JSON.parse(opts.body).action==='keep')) issue='';
    }
    return reply;
  };

  function consume(event) {
    event.preventDefault();
    event.stopImmediatePropagation();
  }
  const plain=e=>e.button===0 && !e.defaultPrevented && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
  addEventListener('click',event=>{
    const button=event.target.closest?.('button,a');
    if (button===retry && !retry.hidden && ['decision','blocked'].includes(phase)) {
      consume(event);
      if (!event.isTrusted || event.detail>1) return;
      report('settled');
      return navigate();
    }
    if (failure.open && button===el('retrySave') && !retired && ['study','saving'].includes(phase)) return;
    const discard=button===el('discardExit') && failure.open && !retired;
    if (discard) {
      consume(event);
      if (!event.isTrusted || event.detail>1) return;
      failure.close();
      report('settled');
      return navigate();
    }
    const anchor=button?.matches('a') && button.href===location.origin+out;
    const exit=anchor || ['logout','paperLogout','routeLogout'].includes(button?.id);
    if (!exit && phase==='study') return;
    if (!exit || phase!=='study' || !plain(event) || !event.isTrusted ||
        button.disabled || root.hasAttribute('data-shield')) return consume(event);
    // Stop D43's document capture. For plain anchors leave the native default
    // alone unless the user still needs to decide what to do about a write.
    event.stopImmediatePropagation();
    if (!anchor || busy() || issue) event.preventDefault();
    if (!busy() && !issue) return navigate(anchor);
    phase='saving';
    report('intent');
    cover(waiting);
    drain();
  },true);
  addEventListener('keydown',event=>{
    if (phase!=='study' && !['Tab','Enter',' '].includes(event.key)) consume(event);
  },true);
  addEventListener('beforeunload',event=>{
    if (phase==='sent' || phase==='exam') event.stopImmediatePropagation();
  },true);
  addEventListener('pageshow',event=>{
    if (event.persisted) {
      event.stopImmediatePropagation();
      location.replace(home);
    }
  },true);
})();
