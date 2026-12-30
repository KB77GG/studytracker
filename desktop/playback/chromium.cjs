'use strict';
// Playwright pipe only. Offline before page creation, no fallback to URL loading.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const playwright = path.join(process.env.NODE_PATH, 'playwright');
const {chromium} = require(playwright);
const origin = 'https://d519.invalid/';
const types = {
  'index.html': 'text/html; charset=utf-8', 'probe.js': 'text/javascript',
  'listening_clip_player.js': 'text/javascript', 'simulation_audio.js': 'text/javascript',
  'pulse.wav': 'audio/wav', 'first.wav': 'audio/wav', 'next.wav': 'audio/wav',
  'seek.mp3': 'audio/mpeg', 'control.mp3': 'audio/mpeg', 'bad.mp3': 'audio/mpeg', 'pulse.m4a': 'audio/mp4'
};
const assets = new Map(Object.keys(types).map(name => [
  origin + name, {name, bytes: fs.readFileSync(path.join(__dirname, 'page', name))}
]));
const requests = new Set();
const flags = ['--headless', '--mute-audio', '--disable-audio-output', '--disable-audio-input',
  '--disable-background-networking', '--disable-sync', '--no-first-run',
  '--enable-automation', '--remote-debugging-pipe', '--user-data-dir=' + path.join(__dirname, 'h/profile')];
const executablePath = process.env.GALLERY_CHROMIUM;
let stage = 'launch';
let unexpected = false;
function check(ok) { if (!ok) throw Error(stage); }

async function serve(route) {
  const req = route.request();
  const asset = assets.get(req.url());
  const range = req.headers().range;
  if (!asset || req.method() !== 'GET' || (range && !/^bytes=\d+-\d*$/.test(range))) {
    unexpected = true;
    return route.abort();
  }
  const {name, bytes} = asset;
  requests.add(name);
  const headers = {'accept-ranges': 'bytes', 'cache-control': 'no-store',
    'permissions-policy': 'microphone=(), camera=(), display-capture=(), geolocation=()'};
  let body = bytes;
  if (range) {
    const [from, to] = range.slice(6).split('-');
    const start = Number(from);
    const end = Math.min(to ? Number(to) : bytes.length - 1, bytes.length - 1);
    if (start > end) {
      return route.fulfill({status: 416, headers: {'content-range': 'bytes */' + bytes.length}});
    }
    headers['content-range'] = 'bytes ' + start + '-' + end + '/' + bytes.length;
    body = bytes.subarray(start, end + 1);
  }
  await route.fulfill({status: range ? 206 : 200, headers, contentType: types[name], body});
}

async function snapshot(cdp) {
  const {arguments: args} = await cdp.send('Browser.getBrowserCommandLine');
  check(flags.every(f => args.includes(f)));
  check(!args.some(a => /(?:no-sandbox|disable-.*sandbox|disable-web-security|remote-debugging-port)/.test(a)));
  const {processInfo} = await cdp.send('SystemInfo.getProcessInfo');
  const files = execFileSync('/usr/sbin/lsof', [
    '-nP', '-a', '-p', processInfo.map(p => p.id).join(','), '-Fptn'
  ], {encoding: 'utf8', timeout: 4000}).split('\n');
  check(files.includes('n' + executablePath));
  const sockets = files.filter(line => /^tIPv[46]$/.test(line)).length;
  check(!sockets);
  return {headless: true, muted: true, chromiumSandbox: true, switchesChecked: true,
    processes: processInfo.length, sockets, executableMapped: true};
}

async function run() {
  const browser = await chromium.launch({
    executablePath, headless: true, chromiumSandbox: true, ignoreDefaultArgs: true,
    args: flags, timeout: 12000
  });
  try {
    stage = 'context';
    const cdp = await browser.newBrowserCDPSession();
    const context = await browser.newContext({offline: true, permissions: [], serviceWorkers: 'block'});
    await context.route('**/*', serve);
    const page = await context.newPage();
    await context.setOffline(true);
    page.on('pageerror', () => { unexpected = true; });
    stage = 'assets';
    await page.goto(origin + 'index.html', {timeout: 8000});
    // Keep network requests intercepted and explicitly put the page's network state offline too.
    const network = await context.newCDPSession(page);
    await network.send('Network.enable');
    await network.send('Network.overrideNetworkState', {
      offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1
    });
    stage = 'offline';
    check(await page.evaluate(() => !navigator.onLine));
    stage = 'page-script';
    check(await page.evaluate(() => typeof runChecks === 'function'));
    stage = 'node-isolation';
    check(await page.evaluate(() => typeof process === 'undefined' && typeof require === 'undefined'));
    stage = 'before';
    const before = await snapshot(cdp);
    stage = 'checks';
    const cases = await page.evaluate(() => runChecks());
    stage = 'after';
    const after = await snapshot(cdp);
    check(await page.evaluate(() => !navigator.onLine));
    check(!unexpected && context.pages().length === 1 && page.url() === origin + 'index.html');
    return {
      runtime: {platform: process.platform, arch: process.arch, chromium: browser.version(),
        offline: true, macOS: execFileSync('/usr/bin/sw_vers', ['-productVersion'], {encoding: 'utf8'}).trim(),
        playwright: require(path.join(playwright, 'package.json')).version, node: process.versions.node},
      before, after, requests: [...requests].sort(), cases
    };
  } finally {
    await browser.close();
  }
}
const timer = setTimeout(() => process.kill(process.pid, 'SIGTERM'), 63000);
run().then(result => fs.writeSync(1, 'D519 ' + JSON.stringify(result) + '\n')).catch(e => {
  const reason = /^[a-z-]{1,40}$/.test(e.message) ? e.message : e.name;
  fs.writeSync(1, 'D519 ' + JSON.stringify({error: stage, reason}) + '\n');
  process.exitCode = 2;
}).finally(() => clearTimeout(timer));
