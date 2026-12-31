import { app, Menu, type BrowserWindow, type MenuItemConstructorOptions } from 'electron';
import { lstatSync, readFileSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { examPath, installedTarget, pageAllowed, validateOrigin, validateSecureOrigin } from './policy';
import { installedSession, labSession } from './session';
import { createWindow } from './window';
import { withinExam } from './exam';

// The supervisor owns the entire directory and removes it after Electron exits.
// Never infer a server from an argument, environment variable or saved preferences.
function approval() {
  const home = process.env.HOME ?? '';
  const profile = app.commandLine.getSwitchValue('user-data-dir');
  if (app.isPackaged || process.platform !== 'darwin' ||
      !/^\/private\/tmp\/spd17\.[a-zA-Z0-9]+\/home$/.test(home) ||
      profile !== join(home, 'profile') || realpathSync(profile) !== profile) throw new Error();
  const ticket = join(dirname(home), 'approved-origin');
  for (const path of [dirname(home), home, profile, ticket]) {
    const file = lstatSync(path);
    if (path === ticket && ((file.mode & 0o7777) !== 0o600 || file.size > 32768 || file.nlink !== 1))
      throw new Error();
    if (file.uid !== process.getuid?.() || (file.mode & 0o077) ||
        !(path === ticket ? file.isFile() : file.isDirectory())) throw new Error();
  }
  const approved = JSON.parse(readFileSync(ticket, 'utf8'));
  if (approved.parent !== process.ppid) throw new Error();
  const { labCaPem } = approved;
  const origin = labCaPem === undefined ? validateOrigin(approved.origin) : validateSecureOrigin(approved.origin);
  app.setName('Sage Path Lab');
  app.setPath('appData', home);
  app.setPath('userData', profile);
  app.setPath('sessionData', join(home, 'session'));
  app.setPath('downloads', join(home, 'downloads'));
  app.setPath('crashDumps', join(home, 'crashes'));
  app.setAppLogsPath(join(home, 'logs'));
  return { origin, labCaPem };
}

// Keep native text editing in the focused field. Do not install a clipboard
// bridge or expose extra macOS services, navigation or developer shortcuts.
function menu(edit: boolean) {
  const items: MenuItemConstructorOptions[] = [];
  if (process.platform === 'darwin') items.push({ label: app.name, submenu: [{ role: 'quit' }] });
  if (edit) items.push({ label: '编辑', submenu: [
    { role: 'undo', label: '撤销' }, { role: 'redo', label: '重做' }, { type: 'separator' },
    { role: 'cut', label: '剪切' }, { role: 'copy', label: '复制' }, { role: 'paste', label: '粘贴' },
    { role: 'selectAll', label: '全选' },
  ] });
  if (process.platform === 'darwin') items.push({ label: '窗口', submenu: [{ role: 'minimize' }, { role: 'close' }] });
  return items.length ? Menu.buildFromTemplate(items) : null;
}

async function start() {
  const build = app.isPackaged ? installedTarget(require('./target.json')) : undefined;
  const hidden = !build && app.commandLine.hasSwitch('lab-hidden');
  if (process.platform === 'darwin' && hidden) app.setActivationPolicy('prohibited');
  const { origin, labCaPem } = build ? {origin: build.origin, labCaPem: undefined} : approval();
  app.enableSandbox();
  app.commandLine.appendSwitch('disable-background-networking');
  if (build?.kind !== 'release') {
    app.commandLine.appendSwitch('host-resolver-rules', 'MAP * ~NOTFOUND, EXCLUDE 127.0.0.1');
    app.commandLine.appendSwitch('proxy-server', 'http://127.0.0.1:1');
    app.commandLine.appendSwitch('proxy-bypass-list', '<-loopback>;' + new URL(origin).host);
  }
  app.commandLine.appendSwitch('force-webrtc-ip-handling-policy', 'disable_non_proxied_udp');
  if (!app.requestSingleInstanceLock()) return app.quit();

  await app.whenReady();
  const standard = hidden ? null : menu(false);
  const editing = build ? menu(true) : null;
  Menu.setApplicationMenu(standard);
  // macOS already offers a full quit. Windows needs it only if the server
  // refuses the original session while the exam still owns this window.
  let expiredMenu: Menu | undefined;
  const expiredExam = () => {
    if (process.platform !== 'win32' || expiredMenu) return;
    expiredMenu = Menu.buildFromTemplate([
      { label: '应用', submenu: [{ role: 'quit', label: '退出学习桌' }] },
    ]);
    Menu.setApplicationMenu(expiredMenu);
  };
  const session = build ? await installedSession(build, expiredExam) : labSession(origin, labCaPem);
  let main: BrowserWindow | undefined;
  let quitting = false;
  function restore() {
    if (quitting) return;
    if (!main) {
      main = createWindow(origin, session, hidden);
      if (editing) main.webContents.on('did-navigate', (_event, url) => {
        // Keep the existing restricted menu throughout every exam document.
        const editable = pageAllowed(url, origin, app.isPackaged) && !examPath(new URL(url).pathname) &&
          withinExam(session, origin, origin + '/login', 'mainFrame');
        Menu.setApplicationMenu(expiredMenu ?? (editable ? editing : standard));
      });
      main.once('closed', () => {
        main = undefined;
        if (editing) Menu.setApplicationMenu(standard);
        if (build) session.flushStorageData();
      });
    } else if (!hidden && !main.isFocused()) {
      if (main.isMinimized()) main.restore();
      main.focus();
    }
  }
  app.on('before-quit', () => { quitting = true; });
  // A protected exam can veto close. Quit only after the last window actually closed.
  app.on('window-all-closed', () => {
    if (process.platform === 'win32' && !quitting) app.quit();
  });
  app.on('activate', restore);
  app.on('second-instance', restore);
  restore();
}

export const ready = start().catch(() => {
  console.error('LAB_START_DENIED');
  app.exit(2);
});
