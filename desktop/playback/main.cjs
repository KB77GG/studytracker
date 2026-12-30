'use strict';
const {app, BrowserWindow, session} = require('electron');
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

app.setActivationPolicy('prohibited');
app.enableSandbox();
app.setPath("crashDumps", path.join(__dirname, "h/crashes"));
app.setAppLogsPath(path.join(__dirname, "h/logs"));
const local = name => path.join(__dirname, name);
const page = name => local('page/' + name);
const url = name => pathToFileURL(page(name)).href;
const allowed = new Map([
  'index.html', 'probe.js', 'listening_clip_player.js', 'simulation_audio.js',
  'pulse.wav', 'seek.mp3', 'control.mp3', 'pulse.m4a', 'first.wav', 'next.wav', 'bad.mp3'
].map(name => [url(name), name]));
const requests = new Set();
let win;
let done = false;
function finish(result, code) {
  if (done) return;
  done = true;
  fs.writeSync(1, 'D519 ' + JSON.stringify(result) + '\n');
  if (win && !win.isDestroyed()) win.destroy();
  app.exit(code);
}
const stop = reason => finish({error: reason}, 2);
const ensure = (ok, reason) => { if (!ok) throw new Error(reason); };
process.on('uncaughtException', () => stop('uncaught'));
process.on('unhandledRejection', () => stop('unhandled'));
setTimeout(() => stop('watchdog'), 65000);
app.on('browser-window-created', (_, w) => {
  if (win) stop('second-window');
  w.on('show', () => stop('visible'));
  w.on('focus', () => stop('focused'));
});

function isolate(s) {
  s.enableNetworkEmulation({offline: true});
  s.setPermissionCheckHandler(() => false);
  s.setPermissionRequestHandler((_wc, _perm, reply) => reply(false));
  s.setDisplayMediaRequestHandler((_req, reply) => reply({}));
  s.on('will-download', event => { event.preventDefault(); stop('download'); });
  s.webRequest.onBeforeRequest(({url: target, method}, reply) => {
    const asset = allowed.get(target);
    const block = !asset || method !== 'GET';
    reply({cancel: block});
    if (block) stop('unexpected-request');
    else requests.add(asset);
  });
}

function snapshot(wc) {
  ensure(!win.isVisible() && !win.isFocused() && wc.isAudioMuted(), 'window');
  const metrics = app.getAppMetrics();
  const renderer = metrics.find(p => p.pid === wc.getOSProcessId());
  ensure(renderer?.sandboxed === true, 'renderer-sandbox');
  // Sample only this Electron instance. Mappings do not identify the decoder used.
  const files = execFileSync('/usr/sbin/lsof', [
    '-nP', '-a', '-p', metrics.map(p => p.pid).join(','), '-Fptn'
  ], {encoding: 'utf8', timeout: 4000}).split('\n');
  const base = local('dist/Electron.app/Contents/');
  const framework = base + 'Frameworks/Electron Framework.framework/Versions/A/';
  const mapped = [base + 'MacOS/Electron', framework + 'Electron Framework',
    framework + 'Libraries/libffmpeg.dylib'].map(p => files.includes('n' + p));
  const sockets = files.filter(line => /^tIPv[46]$/.test(line)).length;
  ensure(!sockets, 'internet-socket');
  ensure(mapped.every(Boolean), 'missing-runtime-map');
  return {hidden: true, muted: true, sandboxed: renderer.sandboxed,
    processes: metrics.length, sockets, mapped};
}

async function main() {
  const required = ['mute-audio', 'disable-audio-output', 'disable-audio-input', 'disable-background-networking'];
  ensure(required.every(flag => app.commandLine.hasSwitch(flag)), 'switches');
  ensure(process.execPath === local('dist/Electron.app/Contents/MacOS/Electron') &&
    process.env.HOME === local('h') && process.env.TMPDIR === local('t') &&
    app.getPath('userData') === local('h/profile'), 'paths');
  const isolated = session.fromPartition('d519', {cache: false});
  isolate(isolated);
  win = new BrowserWindow({
    show: false, focusable: false, skipTaskbar: true,
    webPreferences: {
      session: isolated, sandbox: true, nodeIntegration: false, contextIsolation: true,
      webSecurity: true, devTools: false, backgroundThrottling: false,
      webviewTag: false, allowRunningInsecureContent: false
    }
  });
  const wc = win.webContents;
  wc.setAudioMuted(true);
  wc.setWindowOpenHandler(() => ({action: 'deny'}));
  for (const event of ['will-navigate', 'will-redirect', 'will-attach-webview']) {
    wc.on(event, e => { e.preventDefault(); stop('navigation'); });
  }
  wc.on('render-process-gone', () => stop('renderer-exit'));
  await wc.loadFile(page('index.html'));
  ensure(wc.getURL() === url('index.html') && await wc.executeJavaScript(
    'typeof require==="undefined" && typeof process==="undefined" && !navigator.onLine && typeof runChecks==="function"'
  ), 'page-isolation');
  const before = snapshot(wc);
  const cases = await wc.executeJavaScript('runChecks()', true);
  const after = snapshot(wc);
  const {electron, chrome, node, v8, modules} = process.versions;
  finish({
    runtime: {platform: process.platform, arch: process.arch, electron, chrome, node, v8, modules,
      macOS: process.getSystemVersion()},
    before, after, requests: [...requests].sort(), cases
  }, 0);
}

app.whenReady().then(main).catch(e =>
  stop(/^[a-z-]{1,40}$/.test(e.message) ? e.message : 'host-failure'));
