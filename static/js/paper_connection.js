// The paper still owns its timer, draft status and receipts. This label only reports connectivity.
(function bind() {
  const title = document.querySelector('#spTop h1');
  if (!title && document.readyState !== 'complete') {
    // The optional async helper can arrive before the deferred paper UI.
    document.addEventListener('DOMContentLoaded', bind, {once:true});
    return;
  }
  if (!title) return;
  const note = document.createElement('span');
  note.setAttribute('role', 'status');
  note.id = 'paperConnection';
  note.hidden = true;
  note.style.cssText = 'flex:1; min-width:0; font-size:.9em; line-height:1.3; font-weight:600';
  title.after(note);
  let reset;
  function update() {
    clearTimeout(reset);
    const online = navigator.onLine;
    note.style.color = online ? '#006e67' : '#884613';
    note.title = online ? '网络已连接，提交结果请以回执为准。' : '网络已断开，请保留当前页面，联网后核对提交结果。';
    note.setAttribute('aria-label', note.title);
    note.textContent = online ? '已联网' : '已离线';
    title.style.display = 'none';
    note.hidden = false;
    if (online) reset = setTimeout(() => {
      note.hidden = true;
      title.style.removeProperty('display');
    }, 4000);
  }
  addEventListener('offline', update);
  addEventListener('online', update);
  if (!navigator.onLine) update();
})();
