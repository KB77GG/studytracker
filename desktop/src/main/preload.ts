// Sandboxed, one-way delivery only. No DOM-to-main bridge.
import { ipcRenderer } from 'electron';

if (process.isMainFrame && /^\/practice\/desktop\/exams\/[1-9]\d{0,14}$/.test(location.pathname)) {
  ipcRenderer.on('exam-focus', (_event, away) => {
    if (typeof away === 'boolean') window.dispatchEvent(new CustomEvent('exam-focus', { detail: away }));
  });
}
