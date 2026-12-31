import { attachJournal } from './exam-journal';
import { join } from 'node:path';
import { monitor, withinExam } from './exam';
import { app, BrowserWindow, type Session } from 'electron';
import { entry, pageAllowed, passwordPath, title } from './policy';
import { offlinePage } from './offline';
import { beginLogout, secureLab, signingOut } from './session';

export function createWindow(origin: string, session: Session, hidden: boolean) {
  const secure = secureLab(session, origin);
  const win = new BrowserWindow({
    title, width: 1280, height: 840, minWidth: 1024, minHeight: 700,
    backgroundColor: '#101827', show: false, focusable: !hidden,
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
  const recovery = offlinePage(origin, false, 'recovery');
  const retryExit = offlinePage(origin, true);
  const logout = origin + entry + 'logout';
  const home = origin + entry;
  const password = origin + passwordPath;
  const canNavigate = (url: string) => pageAllowed(url, origin, app.isPackaged) &&
    (url !== password || withinExam(session, origin, url, 'mainFrame'));
  let lastPage = home;
  let notice: string | undefined;
  let lastCrash = 0, attempts = 0;
  win.on('page-title-updated', event => event.preventDefault());
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-attach-webview', event => event.preventDefault());
  contents.on('will-frame-navigate', event => {
    if (secure?.page) {
      event.preventDefault();
      if (event.isMainFrame && contents.getURL() === secure.page && event.url === secure.destination())
        void secure.enter(contents);
      return;
    }
    if (!event.isMainFrame || !canNavigate(event.url)) return event.preventDefault();
    if (event.url === logout && withinExam(session, origin, logout, 'mainFrame')) beginLogout(session);
    else if (signingOut(session)) event.preventDefault();
  });
  contents.on('will-redirect', event => {
    // The password form is opened directly, never as a redirect destination.
    if (!event.isMainFrame || !pageAllowed(event.url, origin)) event.preventDefault();
  });
  contents.on('did-navigate', (_event, url) => {
    // Only remember approved, committed pages. Never restore a credential form.
    const local = url === fallback || url === retryExit || url === recovery || url === secure?.page;
    const allowed = canNavigate(url);
    if (notice && allowed) attempts = 0; // A successful manual retry.
    notice = local ? url : undefined;
    lastPage = allowed && url !== logout && url !== origin + '/login' && url !== password ? url : home;
    if (local || allowed) contents.navigationHistory.clear();
  });
  contents.on('render-process-gone', (_event, { reason }) => {
    if (reason === 'clean-exit' || contents.isDestroyed()) return;
    const now = Date.now();
    if (now - lastCrash >= 30000) attempts = 0;
    lastCrash = now;
    // One automatic retry, then a local notice. Stop even if that renderer dies.
    if (++attempts > 2) return;
    const exiting = signingOut(session);
    // Preserve a failed compatibility check or sign-out. No background retry.
    const existing = secure ? secure.page : notice;
    if (existing || attempts > 1) {
      if (secure && !existing) return secure.fail(contents, 'recovery');
      void contents.loadURL(existing ?? (exiting ? retryExit : recovery)).catch(() => {});
      return;
    }
    if (secure && !secure.permitted()) return void secure.enter(contents);
    // The same session keeps the owner-scoped draft and the existing exam lock.
    // loadURL uses GET, even if the renderer died during a write.
    const target = withinExam(session, origin, lastPage, 'mainFrame') ? lastPage : home;
    void contents.loadURL(exiting ? logout : target).catch(() => {});
  });
  contents.on('did-fail-load', (_event, code, _description, url, mainFrame) => {
    // Logout failures are matched by request id in the session, including cancellations.
    if (url === logout || signingOut(session)) return;
    if (mainFrame && code !== -3 && canNavigate(url) && !contents.isDestroyed()) {
      if (secure) return secure.fail(contents);
      void contents.loadURL(fallback).catch(() => {});
    }
  });
  if (!hidden) win.once('ready-to-show', () => {
    win.showInactive();
    // A drag has no completion callback. Confirm only the copy that actually
    // launched from Applications. Opening the mounted image is not an install.
    if (app.isPackaged && process.platform === 'darwin' && app.isInApplicationsFolder()) {
      win.setTitle(app.name + ' · 已安装到「应用程序」');
      const timer = setTimeout(() => win.setTitle(title), 8000);
      win.once('closed', () => clearTimeout(timer));
    }
  });
  if (secure) void secure.enter(contents);
  else void contents.loadURL(signingOut(session) ? logout : origin + entry).catch(() => {});
  return win;
}
