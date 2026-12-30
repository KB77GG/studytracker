'use strict';

// Maintenance-only bootstrap copied to a private sibling of a disposable
// client clone. The client itself never loads this file or exposes a test API.
const { app, BrowserWindow, session } = require('electron');
const { pathToFileURL } = require('node:url');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { join } = require('node:path');

app.setActivationPolicy('prohibited');
const root = join(__dirname, '..', 'client');
const leaf = join(root, 'dist/main/preload.js');
const backup = join(__dirname, 'saved');
const guide = join(root, '先读我.html');
const states = [];
let shown = false;
let unexpected = 0;
let ready = false;
let clientWindows = 0;
let guideWindows = 0;
let finished = false;
let problem = false;

function fail(error) {
  if (!problem) console.error('检查失败', states.length, error?.name);
  problem = true;
  app.exit(1);
}

process.on('uncaughtException', fail);
process.on('unhandledRejection', fail);
app.on('web-contents-created', (_event, wc) => {
  const inspect = event => {
    if (!event.url.startsWith('data:text/html;charset=utf-8,') && event.url !== pathToFileURL(guide).href) unexpected++;
  };
  wc.session.webRequest.onCompleted(inspect);
  wc.session.webRequest.onErrorOccurred(inspect);
  wc.on('render-process-gone', fail);
});

let local;
async function checkGuide() {
  // A separate offscreen view opens the exact file a reader would double-click.
  local = session.fromPartition('test-guide', { cache: false });
  local.webRequest.onBeforeRequest(({ url, resourceType }, answer) =>
    answer({ cancel: url !== pathToFileURL(guide).href || resourceType !== 'mainFrame' }));
  const view = new BrowserWindow({
    show: false, focusable: false, width: 1040, height: 850,
    webPreferences: { session: local, sandbox: true, contextIsolation: true, javascript: false,
                      nodeIntegration: false, devTools: false, spellcheck: false },
  });
  const wc = view.webContents;
  wc.setAudioMuted(true);
  await wc.loadFile(guide);
  const run = code => wc.executeJavaScriptInIsolatedWorld(1001, [{code}], true);
  assert.equal(await run('document.querySelector("main").dataset.code'), 'manual');
  assert.equal(await run('document.querySelectorAll("script,iframe,object,form,img,video,[src],a").length'), 0);
  const option = async (selector, text) => {
    await run('document.querySelector("' + selector + '").click()');
    assert.ok((await run('document.querySelector(".outcome").innerText')).includes(text));
    assert.equal(await run('document.documentElement.scrollWidth <= innerWidth'), true);
  };
  await option('input.stop', '先停在这里');
  await option('#apple', '需要 Apple');
  await option('#current', '所选两项符合要求');
  view.setContentSize(390, 790);
  await option('fieldset:nth-of-type(2) .stop', '先停在这里');
  await option('#current', '所选两项符合要求');
  assert.equal(await run('innerWidth'), 390);
  assert.ok(!view.isVisible());
  view.destroy();
}

app.on('browser-window-created', (_event, win) => {
  win.showInactive = () => { ready = true; };
  win.show = win.focus = () => { throw Error(); };
  win.on('show', () => { shown = true; fail(); });
  const wc = win.webContents;
  wc.setAudioMuted(true);
  if (local && local === wc.session) { guideWindows++; return; }
  clientWindows++;
  const run = expression => wc.executeJavaScriptInIsolatedWorld(1001, [{code: expression}], true);
  const press = id => run("document.getElementById('" + id + "').click()").catch(() => {});
  wc.on('did-finish-load', async () => {
    const prefs = wc.getLastWebPreferences();
    assert.ok(prefs.sandbox && prefs.contextIsolation && prefs.webSecurity &&
      !prefs.nodeIntegration && !prefs.devTools && !prefs.javascript && !prefs.preload);
    assert.ok(!wc.session.isPersistent() && !win.isVisible() && wc.isAudioMuted());
    const code = await run('document.querySelector("main").dataset.code');
    assert.equal(code, ['SP-10','SP-13','SP-10','SP-13','SP-10'][states.length]);
    states.push(code);
    assert.equal(await run(`document.querySelectorAll('script,iframe,object,form,input,img,video,[src]').length`), 0);
    assert.equal(await run(`/\\/Users\\/|127\\.0\\.0\\.1|https?:|approved-origin/.test(document.body.innerText)`), false);
    assert.equal(await run('document.documentElement.scrollWidth <= innerWidth'), true);
    switch (states.length) {
      case 1:
        checkPlatforms();
        await checkGuide();
        await run('document.querySelector("summary").click()');
        assert.equal(await run('document.querySelector("details").open'), true);
        await run('document.querySelector("summary").click()');
        fs.renameSync(leaf, backup);
        break;
      case 2:
        fs.renameSync(backup, leaf);
        win.setContentSize(390, 790);
        break;
      case 3:
        fs.renameSync(guide, backup);
        fs.writeFileSync(guide, '<script>throw Error()</script>', { flag: 'wx', mode: 0o600 });
        break;
      case 4:
        fs.unlinkSync(guide);
        fs.renameSync(backup, guide);
        break;
      case 5:
        assert.ok(ready);
        finished = true;
        return press('leave');
    }
    await press('again');
  });
});

app.on('quit', () => {
  if (finished && !problem && !shown && !unexpected && clientWindows === 1 && guideWindows === 1)
    fs.writeFileSync(join(__dirname, 'result.json'), JSON.stringify({states, shown, unexpected, clientWindows, guideWindows}));
});
// Run just the checks against synthetic system facts. Do not monkey-patch
// Electron or the operating system, and never ship a platform override.
function checkPlatforms() {
  const source = fs.readFileSync(join(root, 'main.cjs'), 'utf8');
  const end = source.indexOf('function scratch()');
  assert.ok(end > 0);
  const checks = new (require('node:vm').Script)(source.slice(0, end) + '\nresult().code');
  for (const [arch, translated, version, electron, expected] of [
    ['arm64', false, '13.0', '45.8.2', 'SP-10'],
    ['x64', false, '27.0.1', '45.8.2', 'SP-11'],
    ['arm64', true, '27', '45.8.2', 'SP-11'],
    ['arm64', false, '12.6.1', '45.8.2', 'SP-11'],
    ['arm64', false, 'invalid', '45.8.2', 'SP-11'],
    ['arm64', false, '13.1', '0.0.0', 'SP-12'],
  ]) {
    const code = checks.runInNewContext({
      __dirname: root,
      process: { getuid: () => process.getuid(), platform: 'darwin', arch, versions: { electron },
                 getSystemVersion: () => version },
      require: name => name === 'electron' ? {app: {runningUnderARM64Translation: translated}}
        : require(name.startsWith('./') ? join(root, name) : name),
    });
    assert.equal(code, expected);
  }
}
require(join(root, 'main.cjs'));
