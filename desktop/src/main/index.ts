import { app, Menu, type BrowserWindow } from 'electron';
import { lstatSync, readFileSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { installedTarget, validateOrigin, validateSecureOrigin } from './policy';
import { installedSession, labSession } from './session';
import { createWindow } from './window';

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
  Menu.setApplicationMenu(hidden ? null : Menu.buildFromTemplate([
    { label: app.name, submenu: [{ role: 'quit' }] },
    { label: '窗口', submenu: [{ role: 'minimize' }, { role: 'close' }] },
  ]));
  const session = build ? await installedSession(build) : labSession(origin, labCaPem);
  let main: BrowserWindow | undefined;
  let quitting = false;
  function restore() {
    if (quitting) return;
    if (!main) {
      main = createWindow(origin, session, hidden);
      main.once('closed', () => {
        main = undefined;
        if (build) session.flushStorageData();
      });
    } else if (!hidden && !main.isFocused()) {
      if (main.isMinimized()) main.restore();
      main.focus();
    }
  }
  app.on('before-quit', () => { quitting = true; });
  app.on('window-all-closed', () => { /* macOS stays alive until Quit. */ });
  app.on('activate', restore);
  app.on('second-instance', restore);
  restore();
}

export const ready = start().catch(() => {
  console.error('LAB_START_DENIED');
  app.exit(2);
});
