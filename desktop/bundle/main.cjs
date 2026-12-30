'use strict';

// Offline entrance only. The eight client modules retain their original policies.
// This program has no server selection, ticket reader or session admission path.
const { app, BrowserWindow, Menu, session } = require('electron');
const fs = require('node:fs');
const { createHash } = require('node:crypto');
const { join } = require('node:path');
const { tmpdir } = require('node:os');

const disk = require('original-fs');
const pin = 'BUNDLE_REQUIRED';
const guide = 'guide.html';
const hash = raw => createHash('sha256').update(raw).digest('hex');

function check(ok) {
  if (!ok) throw Error();
}

// Detect damage before resolving any client imports. The external verifier is
// still essential: an unsigned application cannot authenticate its own entry.
function files() {
  const archive = join(process.resourcesPath, 'app.asar');
  check(__dirname === archive && app.getAppPath() === archive);
  const st = disk.lstatSync(archive);
  check(st.isFile() && st.nlink === 1 && st.uid === process.getuid() && (st.mode & 0o7777) === 0o600);
  check(!['app', 'app.asar.unpacked', 'default_app.asar'].some(
    name => disk.existsSync(join(process.resourcesPath, name))));
  const read = name => fs.readFileSync(join(archive, name));
  const raw = read('manifest.json');
  check(hash(raw) === pin);
  const expected = JSON.parse(raw.toString('utf8')).files;
  const pending = new Set([...Object.keys(expected), 'manifest.json', 'dist', 'dist/main']);
  let html;
  for (const folder of ['', 'dist', 'dist/main']) {
    for (const name of fs.readdirSync(join(archive, folder))) {
      const key = join(folder, name);
      check(pending.delete(key));
      if (key === 'dist' || key === 'dist/main' || key === 'manifest.json') continue;
      let content = read(key);
      if (key === 'main.cjs') {
        const marker = "const pin = '" + pin + "';";
        const parts = content.toString('utf8').split(marker);
        check(parts.length === 2);
        content = parts.join("const pin = '" + "BUNDLE_REQUIRED" + "';");
      }
      check(hash(content) === expected[key]);
      if (key === guide) html = content.toString('utf8');
    }
  }
  check(pending.size === 0 && html);
  return html;
}

function client() {
  // Resolve the real client's import graph and its route policy without
  // creating a network session, exam journal or practice window.
  const policy = require('./dist/main/policy.js');
  const { createWindow } = require('./dist/main/window.js');
  const { labSession } = require('./dist/main/session.js');
  check(typeof createWindow === 'function' && typeof labSession === 'function');
  check(policy.entry === '/practice/desktop/' && policy.examPath(policy.entry) === undefined);
  check(app.getVersion() === '0.5.11' && require('./package.json').clientVersion === '0.1.0-d17.0');
}

const messages = {
  'SP-10': ['学习服务还没开放', '本机检查已完成。请退出并等待老师通知，无需登录或反复重试。'],
  'SP-11': ['请先核对这台 Mac', '请在苹果菜单的“关于本机”查看芯片和系统版本。需要 Apple 芯片和 macOS 13 或更新版本。请联系老师确认适用的版本。'],
  'SP-12': ['需要配套的应用版本', '这份预检版与当前运行环境不匹配。请退出并联系老师，不用自己下载或替换程序。'],
  'SP-13': ['请检查文件是否完整', '请退出并联系老师核对整份应用。不要单独移动内部文件、修改权限或关闭系统保护。'],
  'SP-14': ['暂时无法完成检查', '请退出并联系老师。无需发送日志、电脑路径或账号信息。'],
};

function result() {
  let html;
  try {
    html = files();
  } catch {
    return { code: 'SP-13' };
  }
  const version = process.getSystemVersion();
  if (process.platform !== 'darwin' || process.arch !== 'arm64' || app.runningUnderARM64Translation ||
      !/^\d+(?:\.\d+){0,2}$/.test(version) || Number(version.split('.')[0]) < 13)
    return { html, code: 'SP-11' };
  if (!app.isPackaged || process.versions.electron !== '45.8.2') return { html, code: 'SP-12' };
  try {
    client();
  } catch {
    return { html, code: 'SP-13' };
  }
  return { html, code: 'SP-10', version };
}

function page({ code, version, html }) {
  const [title, message] = messages[code];
  const status = version ? `
    <div class="line"><strong>这台 Mac</strong><span>Apple 芯片 · macOS ${version}</span></div>
    <div class="line"><strong>客户端文件</strong><span>已核对 · D5.11</span></div>
    <div class="line"><strong>学习服务</strong><span>尚未开放</span></div>` : '';
  const body = `<main data-code="${code}">
    <h1>${title}</h1><p>${message}</p>
    <div>${status}</div>
    <div class="actions"><a id="leave" target="_blank" href="about:blank?leave">退出检查</a>
      <a id="again" target="_blank" href="about:blank?again">重新检查</a></div>
    <small role="status">提示编号 ${code} · 仅检查本机文件和运行环境</small>
    </main>`;
  // Never render a damaged guide. This fallback needs no disk assets at all.
  const document = html ? html.replace(/<!-- BEGIN GUIDE -->[\s\S]*<!-- END GUIDE -->/, body) :
    `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>学习桌 · 本机检查</title>
    <style>body{color:#fbf4e6;background:#101827;margin:10vh auto;width:min(84vw,32em);font:17px/1.8 system-ui}
    h1{font:600 30px "Songti SC",serif}a{display:inline-block;color:#101827;background:#fbf4e6;
    padding:8px 22px;margin:8px 12px 16px 0;border-radius:32px;text-decoration:none}
    b,small{color:#e5c38d}a:focus-visible{outline:3px solid #e5c38d;outline-offset:5px}</style>
    <b>Sage Path · D5.11</b>${body}
    <p>若仍无法打开，请只把版本和提示编号告诉老师，不要发截图、路径或账号。</p></html>`;
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(document);
}

function scratch() {
  // One fresh profile per launch. No profile selector and no sweep of old
  // directories. Chromium may finish writing preferences after 'quit'.
  const root = fs.mkdtempSync(join(tmpdir(), 'sage-path-d511-'));
  for (const key of ['appData', 'userData', 'sessionData', 'downloads', 'crashDumps', 'logs']) {
    const path = join(root, key);
    fs.mkdirSync(path, { mode: 0o700 });
    if (key === 'logs') app.setAppLogsPath(path);
    else app.setPath(key, path);
  }
}

function restrict(profile, permitted) {
  profile.setPermissionCheckHandler(() => false);
  profile.setPermissionRequestHandler((_contents, _permission, answer) => answer(false));
  profile.setDevicePermissionHandler(() => false);
  profile.setDisplayMediaRequestHandler((_request, answer) => answer(null));
  profile.on('will-download', event => event.preventDefault());
  profile.webRequest.onBeforeRequest((details, answer) => answer({ cancel: !permitted(details) }));
}

const fail = () => app.exit(1);
process.on('uncaughtException', fail);
process.on('unhandledRejection', fail);

async function start() {
  const args = process.argv.slice(1);
  const quiet = args.length === 2 && args.includes('--no-startup-window') && args.includes('--mute-audio');
  if (args.length && !quiet) return fail();
  app.setActivationPolicy(quiet ? 'prohibited' : 'regular');
  app.setName('Sage Path 学习桌');
  app.enableSandbox();
  app.commandLine.appendSwitch('disable-background-networking');
  app.commandLine.appendSwitch('host-resolver-rules', 'MAP * ~NOTFOUND');
  app.commandLine.appendSwitch('force-webrtc-ip-handling-policy', 'disable_non_proxied_udp');
  scratch();
  await app.whenReady();
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: app.name, submenu: [{ role: 'quit', label: '退出学习桌' }] },
  ]));
  const isolated = session.fromPartition('sage-preflight', { cache: false });
  let current;
  let code;
  restrict(session.defaultSession, () => false);
  restrict(isolated, ({ url, resourceType, method }) =>
    current && url === current && resourceType === 'mainFrame' && method === 'GET');
  const win = new BrowserWindow({
    title: 'Sage Path 学习桌 · 本机检查 · D5.11',
    width: 1040, height: 820, minWidth: 360, minHeight: 480,
    show: false, backgroundColor: '#101827',
    webPreferences: {
      session: isolated, sandbox: true, contextIsolation: true, webSecurity: true,
      nodeIntegration: false, nodeIntegrationInWorker: false, nodeIntegrationInSubFrames: false,
      javascript: false, devTools: false, webviewTag: false, disableDialogs: true,
      navigateOnDragDrop: false, spellcheck: false, allowRunningInsecureContent: false,
    },
  });
  const wc = win.webContents;
  function refresh() {
    try {
      const state = result();
      code = state.code;
      current = page(state);
    } catch {
      code = 'SP-14';
      current = page({ code });
    }
    wc.loadURL(current).catch(error => {
      if (!wc.isDestroyed() && error.code !== 'ERR_ABORTED') app.exit(1);
    });
  }
  wc.setAudioMuted(true);
  wc.setWindowOpenHandler(({ url }) => {
    if (wc.getURL() === current) {
      if (url === 'about:blank?leave') setImmediate(() => app.quit());
      if (url === 'about:blank?again') setImmediate(refresh);
    }
    return { action: 'deny' };
  });
  wc.on('will-attach-webview', event => event.preventDefault());
  wc.on('will-redirect', event => event.preventDefault());
  wc.on('will-frame-navigate', event => event.preventDefault());
  wc.on('did-finish-load', () => wc.navigationHistory.clear());
  win.on('page-title-updated', event => event.preventDefault());
  wc.on('render-process-gone', fail);
  const painted = new Promise(resolve => win.once('ready-to-show', resolve));
  const loaded = new Promise(resolve => wc.once('did-finish-load', resolve));
  if (quiet) win.on('show', fail);
  app.on('window-all-closed', () => app.quit());
  refresh();
  await Promise.all([painted, loaded]);
  if (win.isDestroyed()) return;
  if (!quiet) return win.show();
  check(wc.getURL() === current && !win.isVisible() && wc.isAudioMuted());
  check(BrowserWindow.getAllWindows().length === 1 && !isolated.isPersistent());
  const status = { code, isPackaged: app.isPackaged, visible: win.isVisible(), muted: wc.isAudioMuted() };
  fs.writeSync(1, JSON.stringify(status) + '\n');
  if (code !== 'SP-10') return fail();
  win.close();
}

start().catch(fail);
