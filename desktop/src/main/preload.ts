import { ipcRenderer } from 'electron';

// Shield the outgoing page in the click event itself, including Enter on a
// plain link when the desk scripts failed. Leave navigation to the native link.
// Sandboxed preloads cannot import arbitrary files. Packaging embeds the
// same exact origin as the main process here, including the trial port.
const bakedOrigin = '__SAGE_INSTALL_ORIGIN__';
const trustedPage = bakedOrigin.startsWith('https://') ? location.origin === bakedOrigin :
  (location.protocol === 'http:' || location.protocol === 'https:') && location.hostname === '127.0.0.1';
if (process.isMainFrame && trustedPage &&
    (location.pathname === '/practice/desktop/' || location.pathname === '/login')) {
  window.addEventListener('click', event => {
    if (event.button !== 0 || event.defaultPrevented || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey) return;
    const link = (event.target as Element | null)?.closest?.('a');
    if (link?.href !== location.origin + '/practice/desktop/logout') return;
    document.body.style.visibility = 'hidden';
    const notice = document.createElement('div');
    notice.setAttribute('role', 'status');
    notice.style.cssText = 'position:fixed;inset:0;z-index:2147483647;display:grid;place-items:center;' +
      'visibility:visible;color:#fbf4e6;background:#101827;font:18px system-ui';
    notice.textContent = '正在退出账号…';
    document.body.append(notice);
  }, true);
}

if (process.isMainFrame && trustedPage && /^\/practice\/desktop\/exams\/[1-9]\d{0,14}$/.test(location.pathname)) {
  ipcRenderer.on('exam-focus', (_event, away, stamp, asleep, powerEdge) => {
    if (typeof away !== 'boolean' || !Number.isSafeInteger(stamp)) return;
    const detail = JSON.stringify({away, stamp, asleep: !!asleep, powerEdge: !!powerEdge});
    window.dispatchEvent(new CustomEvent('exam-focus', { detail }));
  });
  ipcRenderer.on('exam-close', () => { window.dispatchEvent(new Event('exam-close')); });
  // No generic IPC or renderer API. Only the in-memory partition's fixed
  // delivery record is exchanged, synchronously before the network send.
  const key = 'exam-delivery';
  const saved = ipcRenderer.sendSync('exam-journal');
  sessionStorage.removeItem(key);
  if (typeof saved === 'string') {
    if (saved) sessionStorage.setItem(key, saved);
    window.addEventListener('exam-checkpoint', e => {
      const raw = sessionStorage.getItem(key);
      if (raw && raw.length <= 64000 && ipcRenderer.sendSync('exam-journal', raw) === true) e.preventDefault();
    });
  }
}
