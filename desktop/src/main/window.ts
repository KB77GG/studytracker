import { attachJournal } from './exam-journal';
import { join } from 'node:path';
import { monitor } from './exam';
import { app, BrowserWindow, type Session } from 'electron';
import { entry, pageAllowed, title } from './policy';
import { offlinePage } from './offline';

export function createWindow(origin: string, session: Session, hidden: boolean) {
  const win = new BrowserWindow({
    title, width: 1280, height: 840, minWidth: 1024, minHeight: 700,
    backgroundColor: '#f5f8f7', show: false, focusable: !hidden,
    webPreferences: {
      preload: join(__dirname, 'preload.js'), session, sandbox: true, contextIsolation: true, webSecurity: true,
      nodeIntegration: false, nodeIntegrationInWorker: false, nodeIntegrationInSubFrames: false,
      webviewTag: false, allowRunningInsecureContent: false, devTools: false,
      disableDialogs: true, navigateOnDragDrop: false, spellcheck: false,
    },
  });
  monitor(win, origin);
  const contents = win.webContents;
  attachJournal(contents, app.getPath('userData'));
  const fallback = offlinePage(origin);
  win.on('page-title-updated', event => event.preventDefault());
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-attach-webview', event => event.preventDefault());
  contents.on('will-frame-navigate', event => {
    if (!event.isMainFrame || !pageAllowed(event.url, origin)) event.preventDefault();
  });
  contents.on('will-redirect', event => {
    if (!event.isMainFrame || !pageAllowed(event.url, origin)) event.preventDefault();
  });
  contents.on('did-navigate', (_event, url) => {
    if (url === fallback || pageAllowed(url, origin)) contents.navigationHistory.clear();
  });
  contents.on('did-fail-load', (_event, code, _description, url, mainFrame) => {
    if (mainFrame && code !== -3 && pageAllowed(url, origin) && !contents.isDestroyed()) {
      void contents.loadURL(fallback).catch(() => {});
    }
  });
  if (!hidden) win.once('ready-to-show', () => win.showInactive());
  // did-fail-load handles network failures. Canceled navigations must not replace the page.
  void contents.loadURL(origin + entry).catch(() => {});
  return win;
}
