/* A single sequence for native focus, minimize, and document visibility.
   Persist only delivery metadata for the current tab, never copied text. */
(function(root) {
  'use strict';
  function watch({win, doc, active, exempt, send, warn}) {
    let nativeAway = false, invisible = false, away = false;
    function update() {
      if (!active() || away === (nativeAway || invisible)) return;
      away = nativeAway || invisible;
      if (away) send('blur');
      send(away ? 'hidden' : 'visible');
    }
    win.addEventListener('exam-focus', e=>{
      nativeAway = e.detail === true;
      update();
    });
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
    return {update,away:()=>away};
  }
  root.DesktopExamGuard = {watch};
})(globalThis);
