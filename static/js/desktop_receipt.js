// A review opened from the learning desk belongs to the receipt shown on its card.
// The desk notes that receipt in this window. The paper checks it when it opens, and the server
// checks it again before it returns any answers. A newer round is never shown in its place
// without the student choosing it.
(() => {
  'use strict';
  const KEY = 'desk-return';
  const HOME = '/practice/desktop/';

  function noted(store) {
    try {
      const saved = JSON.parse(store.getItem(KEY));
      const account = window.PracticeAccount;
      return account?.owner && !account.stale && saved?.owner === account.owner &&
        saved.path === location.pathname ? saved : null;
    } catch { return null; }
  }

  // Null when nothing was noted for this paper, for example after signing in again.
  function expected(store = sessionStorage) {
    const saved = noted(store);
    return Number.isSafeInteger(saved?.attempt) && saved.attempt > 0 ? saved.attempt : null;
  }

  function accept(attempt, store = sessionStorage) {
    const saved = noted(store);
    if (!saved) return;
    // Without this note the next check would only ask the same question again.
    try { store.setItem(KEY, JSON.stringify({...saved, attempt})); } catch { store.removeItem(KEY); }
  }

  function notice(message, latest) {
    const box = document.createElement('dialog');
    box.id = 'receiptChanged';
    box.className = 'receipt-changed';
    box.oncancel = event => event.preventDefault();
    const title = document.createElement('strong');
    title.textContent = '这份作业有了新的交卷记录';
    const text = document.createElement('p');
    text.textContent = message;
    box.append(title, text);
    for (const [label, action] of [['返回学习桌刷新', () => location.replace(HOME)], ['查看最新一次', latest]]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.onclick = () => { box.close(); action(); };
      box.append(button);
    }
    document.body.append(box);
    box.showModal();
  }

  // Resolves only with the receipt this page was opened for.
  async function load(url, context) {
    const shown = context.receipt_attempt;
    const read = headers => window.PracticeAccount.request(url, {cache:'no-store', credentials:'same-origin', headers});
    if (!context.read_only || !shown) return read();
    const wanted = expected();
    if (wanted && wanted !== shown) await new Promise(resolve => {
      notice(`学习桌上选的是回执 #${wanted}，之后又交了一次，最新是回执 #${shown}。`, () => {
        accept(shown);
        resolve();
      });
    });
    const response = await read({'X-Practice-Receipt': String(shown)});
    if (response.status !== 409) return response;
    return new Promise(resolve => {
      notice(`本页打开的是回执 #${shown}，打开期间又交了一次。`, () => {
        accept(null);
        // This page may not open again just now, when the app is paused or has to be updated.
        resolve(read());
      });
    });
  }

  // The score-only page has no paper to protect. It says which receipt it shows.
  function label(node, store = sessionStorage) {
    const wanted = expected(store), shown = Number(node.dataset.receipt);
    if (!wanted || wanted === shown) return;
    node.textContent = `学习桌上选的是回执 #${wanted}，之后又交了一次。本页是最新的回执 #${shown}。`;
    node.hidden = false;
  }

  window.DesktopReceipt = {KEY, expected, accept, load, label};
  for (const node of document.querySelectorAll('[data-receipt-check]')) label(node);
})();
