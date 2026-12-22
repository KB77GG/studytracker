/* A single sequence for native focus, minimize, and document visibility.
   Persist only delivery metadata for the current tab, never copied text. */
(function(root) {
  'use strict';
  function watch({win, doc, active, exempt, send, warn, protect=()=>{}}) {
    let nativeAway=false, invisible=false, away=false, asleep=false;
    function update(stamp, powerEdge=false) {
      if (!active()) return;
      const changed=away !== (nativeAway || invisible);
      away=nativeAway || invisible;
      if (changed || powerEdge || asleep) protect({away, asleep, powerEdge});
      if (changed) {
        if (away) send('blur',undefined,stamp);
        send(away ? 'hidden' : 'visible',undefined,stamp);
      }
    }
    win.addEventListener('exam-focus', e=>{
      const event=typeof e.detail==='boolean' ? {away:e.detail} : parse(e.detail);
      if (!event) return;
      nativeAway=event.away;
      asleep=!!event.asleep;
      update(event.stamp,event.powerEdge);
    });
    function parse(raw) {
      try {
        const data=JSON.parse(raw);
        if (typeof data.away==='boolean' && Number.isSafeInteger(data.stamp)) return data;
      } catch { /* Ignore unrelated DOM events. */ }
    }
    let navigating=false;
    win.addEventListener('pagehide',()=>{navigating=true;});
    win.addEventListener('pageshow',()=>{navigating=false;});
    doc.addEventListener('visibilitychange', ()=>{
      if (navigating) return;
      invisible = doc.hidden;
      update();
    });
    function block(e) {
      if (!active()) return;
      const kind = e.type==='keydown' ? ({c:'copy',v:'paste',x:'cut'})[e.key.toLowerCase()] : e.type;
      if (!kind) return;
      if (!exempt()) {
        e.preventDefault();
        e.stopImmediatePropagation();
        warn('考试期间禁止复制、剪切、粘贴和拖放');
      } else if (e.type==='keydown') return;
      send(['copy','cut'].includes(kind)?'copy_blocked':'paste_blocked',kind);
    }
    for (const type of ['copy','cut','paste','drop']) doc.addEventListener(type,block,true);
    doc.addEventListener('beforeinput',e=>{
      if (/^insertFrom(Paste|Drop)/.test(e.inputType)) block(e);
    },true);
    doc.addEventListener('keydown', e=>{
      if (e.metaKey || e.ctrlKey) block(e);
    },true);
    for (const type of ['contextmenu','dragstart','dragover']) doc.addEventListener(type,e=>{
      if (active() && !exempt()) e.preventDefault();
    },true);
    return {update,away:()=>away,asleep:()=>asleep};
  }

  // A long task / clock discontinuity warrants a check, never a leave.
  function gapDetector(onGap, wall=Date.now, monotonic=()=>performance.now()) {
    let w=wall(), m=monotonic();
    return ()=>{
      const a=wall(), b=monotonic(), elapsed=b-m, drift=Math.abs(a-w-elapsed);
      w=a; m=b;
      if (elapsed>4000 || drift>1200) onGap();
    };
  }

  // Event times never go back. Sleep still counts through the wall clock,
  // because performance.now() may leave it out.
  function steadyClock(floor=0, wall=Date.now, monotonic=()=>performance.now()) {
    let w=wall(), m=monotonic(), ahead=Math.max(0,floor-w);
    return ()=>{
      const a=wall(), b=monotonic(), lost=Math.round(b-m-(a-w));
      if (Math.abs(lost)>1200) {
        ahead+=Math.max(0,lost);
        w=a; m=b;
      }
      return a+ahead;
    };
  }
  root.DesktopExamGuard = {watch,gapDetector,steadyClock};
})(globalThis);
