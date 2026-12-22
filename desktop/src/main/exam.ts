import { app, powerMonitor, type BrowserWindow, type Session } from 'electron';
import { randomBytes } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { entry, examPath } from './policy';

const current = new WeakMap<Session, string>();
const refreshMonitor = new WeakMap<Session, () => void>();

export function device() {
  // The supervisor creates a private profile. No machine ID or global state.
  const path = join(app.getPath('userData'), 'exam-device');
  if (!existsSync(path)) writeFileSync(path, randomBytes(16).toString('hex'), { flag: 'wx', mode: 0o600 });
  const stat = lstatSync(path);
  if (!stat.isFile() || (stat.mode & 0o077) || stat.uid !== process.getuid?.()) throw new Error();
  const id = readFileSync(path, 'ascii');
  if (!/^[a-f0-9]{32}$/.test(id)) throw new Error();
  return id;
}

export function observe(session: Session, origin: string, url: string, state?: string) {
  if (!url.startsWith(origin + '/')) return;
  const path = examPath(new URL(url).pathname);
  if (!path) return;
  const before = current.get(session);
  if (state === 'active') current.set(session, origin + path);
  if (state === 'finished' && current.get(session) === origin + path) current.delete(session);
  if (before !== current.get(session)) refreshMonitor.get(session)?.();
}

export function withinExam(session: Session, origin: string, url: string, type: string) {
  const active = current.get(session);
  if (!active) return true;
  // Reopened window or offline retry goes through a server-side redirect.
  if (type === 'mainFrame') return url === active || url === origin + entry;
  return url.startsWith(active + '/') || (url.startsWith(origin + '/') &&
    /^[/]static[/](?:css[/]desktop_(?:exam|theme)[.]css|js[/](?:practice_table|practice_renderers|simulation_audio|desktop_exam(?:_guard|_paper)?)[.]js)$/.test(new URL(url).pathname));
}

export function monitor(win: BrowserWindow, origin: string, power = powerMonitor) {
  const wc = win.webContents, session = wc.session;
  let blurred = false, hidden = false, minimized = false, sleeping = false, locked = false, quitting = false;
  function notify(powerEdge = false) {
    if (wc.isDestroyed() || !wc.getURL().startsWith(origin + entry + 'exams/')) return;
    // Timestamp before IPC. A sleeping renderer can receive both edges on wake.
    wc.send('exam-focus', blurred || hidden || minimized || sleeping || locked,
      Date.now(), sleeping || locked, powerEdge);
  }
  win.on('blur', () => { blurred = true; notify(); });
  win.on('focus', () => { blurred = false; notify(); });
  win.on('hide', () => { hidden = true; notify(); });
  win.on('show', () => { hidden = false; notify(); });
  win.on('minimize', () => { minimized = true; notify(); });
  win.on('restore', () => { minimized = false; notify(); });
  // Resume and unlock can arrive independently, including without an observed
  // suspend. Recheck the clock even when there is no new absence to report.
  const suspend = () => { sleeping = true; notify(true); };
  const resume = () => { sleeping = false; notify(true); };
  const lock = () => { locked = true; notify(true); };
  const unlock = () => { locked = false; notify(true); };
  power?.on('suspend', suspend);
  power?.on('resume', resume);
  power?.on('lock-screen', lock);
  power?.on('unlock-screen', unlock);
  // The page is what reports to the server, so the window stays for the whole
  // exam. Quitting the app still works and shows up as a gap for the proctor.
  const quit = () => { quitting = true; };
  app?.on('before-quit', quit);
  win.on('close', event => {
    if (quitting || !current.has(session)) return;
    event.preventDefault();
    if (!wc.isDestroyed() && wc.getURL() === current.get(session)) wc.send('exam-close');
  });

  // On macOS, hide()/showInactive() can change visibility without either
  // window events or a document visibilitychange. Only sample a running exam.
  let timer: NodeJS.Timeout | undefined;
  let displayed = false;
  function stop() {
    clearInterval(timer);
    timer = undefined;
  }
  function reconcile(initial = false) {
    if (wc.isDestroyed() || win.isDestroyed()) return stop();
    const active = current.get(session);
    if (!active || wc.getURL() !== active) {
      stop();
      displayed = false;
      if (initial) notify();
      return;
    }
    if (!timer) timer = setInterval(reconcile, 150);
    if (wc.isLoadingMainFrame()) return;
    const visible = win.isVisible(), mini = win.isMinimized();
    if (visible && !mini) displayed = true;
    const before = hidden || minimized || blurred;
    if (displayed) {
      hidden = !visible;
      minimized = mini;
      if (visible && !mini && win.isFocusable?.()) blurred = !win.isFocused();
    }
    const changed = before !== (hidden || minimized || blurred);
    if (initial || changed) notify();
  }
  const refresh = () => reconcile();
  refreshMonitor.set(session, refresh);
  wc.on('did-finish-load', () => reconcile(true));
  function cleanup() {
    power?.removeListener('suspend', suspend);
    power?.removeListener('resume', resume);
    power?.removeListener('lock-screen', lock);
    power?.removeListener('unlock-screen', unlock);
    app?.removeListener('before-quit', quit);
    stop();
    if (refreshMonitor.get(session) === refresh) refreshMonitor.delete(session);
  }
  win.once('closed', cleanup);
  wc.once('destroyed', cleanup);
  wc.on('will-frame-navigate', e => {
    const active = current.get(wc.session);
    if (active && wc.getURL() === active && e.url !== active) e.preventDefault();
  });
  wc.on('before-input-event', (event, input) => {
    if (current.has(wc.session) && input.control && input.meta && input.code === 'KeyD') event.preventDefault();
  });
  wc.on('context-menu', e => { if (current.has(wc.session)) e.preventDefault(); });
}
