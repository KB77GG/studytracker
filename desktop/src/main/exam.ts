import { app, type BrowserWindow, type Session } from 'electron';
import { randomBytes } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { entry, examPath } from './policy';

const current = new WeakMap<Session, string>();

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
  if (state === 'active') current.set(session, origin + path);
  if (state === 'finished' && current.get(session) === origin + path) current.delete(session);
}

export function withinExam(session: Session, origin: string, url: string, type: string) {
  const active = current.get(session);
  if (!active) return true;
  // Reopened window or offline retry goes through a server-side redirect.
  if (type === 'mainFrame') return url === active || url === origin + entry;
  return url.startsWith(active + '/') || (url.startsWith(origin + '/') &&
    /^[/]static[/](?:css[/]desktop_exam[.]css|js[/](?:practice_table|practice_renderers|simulation_audio|desktop_exam(?:_guard|_paper)?)[.]js)$/.test(new URL(url).pathname));
}

export function monitor(win: BrowserWindow, origin: string) {
  const wc = win.webContents;
  let blurred = false, hidden = false;
  function notify() {
    if (wc.isDestroyed() || !wc.getURL().startsWith(origin + entry + 'exams/')) return;
    wc.send('exam-focus', blurred || hidden);
  }
  win.on('blur', () => { blurred = true; notify(); });
  win.on('focus', () => { blurred = false; hidden = false; notify(); });
  const hide = () => { hidden = true; notify(); };
  const show = () => { hidden = false; notify(); };
  win.on('hide', hide);
  win.on('minimize', hide);
  win.on('show', show);
  win.on('restore', show);
  wc.on('did-finish-load', notify);
  wc.on('will-frame-navigate', e => {
    const active = current.get(wc.session);
    if (active && wc.getURL() === active && e.url !== active) e.preventDefault();
  });
  wc.on('before-input-event', (event, input) => {
    if (current.has(wc.session) && input.control && input.meta && input.code === 'KeyD') event.preventDefault();
  });
  wc.on('context-menu', e => { if (current.has(wc.session)) e.preventDefault(); });
}
