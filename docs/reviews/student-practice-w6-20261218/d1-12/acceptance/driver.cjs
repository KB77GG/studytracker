'use strict';
// Linux laboratory entry. Uses the compiled session, window, preload, policy and monitor unchanged.
// Only index.ts approval(), which is limited to the original macOS supervisor, is replaced.
const {app, BrowserWindow} = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {setTimeout: sleep} = require('node:timers/promises');
const input = JSON.parse(fs.readFileSync(process.env.D112_INPUT, 'utf8'));
const {origin, extra, out} = input;
const [width, height] = input.size.split('x').map(Number);
const main = path.join(input.build, 'dist/main');
app.setPath('userData', path.join(process.env.HOME, 'profile'));
app.commandLine.appendSwitch('host-resolver-rules', 'MAP * ~NOTFOUND, EXCLUDE 127.0.0.1');
app.commandLine.appendSwitch('proxy-server', 'http://127.0.0.1:1');
app.commandLine.appendSwitch('proxy-bypass-list', '<-loopback>;' + new URL(origin).host);
const requests = [], failures = [], consoleErrors = [];
let session, win, wc;
const fail = err => { console.log('DRIVER_FAILED', err.stack); console.log(JSON.stringify({requests: requests.slice(-8), failures, consoleErrors})); app.exit(1); };
process.on('uncaughtException', fail);
process.on('unhandledRejection', fail);
app.on('window-all-closed', () => {});
function open() {
  win = require(path.join(main, 'window.js')).createWindow(origin, session, false);
  win.setContentSize(width, height);
  wc = win.webContents;
  wc.on('console-message', e => { if (e.level === 'error') consoleErrors.push(e.message); });
}
const run = code => wc.executeJavaScript(typeof code === 'function' ? '(' + code + ')()' : code, true);
const call = (fn, ...args) => wc.executeJavaScript('(' + fn + ')(...' + JSON.stringify(args) + ')', true);
async function until(check, name = String(check), timeout = 15000) {
  const end = performance.now() + timeout;
  do {
    const value = !wc.isLoadingMainFrame() && await Promise.resolve().then(check).catch(() => false);
    if (value) return value;
    await sleep(60);
  } while (performance.now() < end);
  throw Error('timeout: ' + name + ' at ' + wc.getURL());
}
async function focus() {
  await until(() => { win.show(); win.focus(); return win.isFocused(); }, 'window focus');
}
const see = (css, timeout) => until(() => call(s => !!document.querySelector(s)?.getClientRects().length, css), css, timeout);
const text = css => call(s => document.querySelector(s)?.textContent.replace(/\s+/g, ' ').trim() ?? null, css);
async function click(css) {
  await until(() => call(s => { const e = document.querySelector(s); return !!e?.getClientRects().length && !e.disabled; }, css), 'click ' + css);
  await call(s => document.querySelector(s).click(), css);
}
// Real key events, through the same path as a keyboard.
async function key(keyCode, modifiers = []) {
  wc.sendInputEvent({type: 'keyDown', keyCode, modifiers});
  if (keyCode.length === 1) wc.sendInputEvent({type: 'char', keyCode, modifiers});
  wc.sendInputEvent({type: 'keyUp', keyCode, modifiers});
  await sleep(40);
}
async function type(value) { for (const c of value) await key(c); }
async function shot(name) {
  await sleep(250);
  const image = await wc.capturePage();
  fs.writeFileSync(path.join(out, name + '-' + input.size + '.png'), image.toPNG());
}
// The service stops and comes back with these settings, on the same port and database.
async function restart(...flags) {
  const file = path.join(path.dirname(process.env.D112_INPUT), 'restart.json');
  fs.writeFileSync(file + '.part', JSON.stringify(flags));
  fs.renameSync(file + '.part', file);
  await until(() => !fs.existsSync(file), 'restart', 60000);
}
async function login() {
  await see('#username');
  await call((user, pass) => {
    document.querySelector('#username').value = user;
    document.querySelector('#password').value = pass;
    document.querySelector('form.auth-entry__form button[type=submit]').click();
  }, input.username, input.password);
  await until(() => run(() => location.pathname === '/practice/desktop/' && document.querySelector('#content')?.getAttribute('aria-busy') === 'false'), 'desk');
}
app.whenReady().then(async () => {
  session = require(path.join(main, 'session.js')).labSession(origin);
  session.webRequest.onCompleted(d => {
    requests.push([d.method, d.url.replace(origin, ''), d.statusCode]);
    if (d.statusCode >= 400) failures.push([d.method, d.url.replace(origin, ''), d.statusCode]);
  });
  const scenario = require('./scenarios.cjs')[process.argv.at(-1)];
  open();
  if (!scenario.signedOut) await login();
  await focus();
  const ctx = {assert, sleep, run, call, until, see, text, click, key, type, shot, login, focus, restart, requests, failures, consoleErrors,
    extra, origin, input, reopen: open, get win() { return win; }, get wc() { return wc; }};
  const result = await scenario(ctx);
  fs.writeFileSync(path.join(out, process.argv.at(-1) + '-' + input.size + '.json'), JSON.stringify(result ?? {}, null, 1));
  console.log('DRIVER_OK', process.argv.at(-1), JSON.stringify(result ?? {}));
  app.exit(0);
}).catch(fail);
