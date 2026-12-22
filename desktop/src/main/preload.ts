import { ipcRenderer } from 'electron';

if (process.isMainFrame && /^\/practice\/desktop\/exams\/[1-9]\d{0,14}$/.test(location.pathname)) {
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
