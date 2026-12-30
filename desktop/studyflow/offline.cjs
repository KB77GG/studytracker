'use strict';
// Browser requests use only the existing taskcare page and its Flask test client.
// Keep synthetic controls and the private device handle out of the renderer.
const assert = require('node:assert/strict');
const {execFileSync, spawn} = require('node:child_process');
const {realpathSync, statSync} = require('node:fs');
const {join, resolve} = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

const {D41, T41, P, CHROME, TMPDIR, HOME} = process.env;
assert.equal(realpathSync(resolve(__dirname, '../..')), D41);
assert(realpathSync(TMPDIR).startsWith(T41 + '/work/tmp/verify-studyflow.'));
assert.equal(realpathSync(HOME), join(TMPDIR, 'home'));
assert.equal(statSync(HOME).mode & 0o777, 0o700);
const device = (...args) => execFileSync(P, ['-IB', join(__dirname, '../retain/device.py'), ...args],
  {encoding:'utf8'}).trim();

function pipe(key) {
  const child = spawn(P, ['-IB', join(__dirname, '../taskcare/bridge.py'), key], {stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const exit = new Promise(done => child.once('exit', done));
  let queue = Promise.resolve();
  function send(packet) {
    return queue = queue.then(async () => {
      child.stdin.write(JSON.stringify(packet) + '\n');
      const line = await lines.next();
      assert(!line.done, 'Flask test client stopped');
      return JSON.parse(line.value);
    });
  }
  return {
    send, pid:child.pid,
    async control(control, ...args) {
      assert.deepEqual(await send({control,args}), {ok:true});
    },
    async stop() {
      try { await queue; } finally {
        child.stdin.end();
        assert.equal(await exit, 0);
      }
    }
  };
}

const read = /^\/(?:entry|catalog\?scope=(?:free|task)|(?:reader|shelf|marks|notes|contexts|resume|retain|taskdesk|taskreview|taskresume|taskcare)\.(?:css|js))?$/;
const post = /^\/(?:login|logout|change|study|check|return|review|retain|marks|saved|locate|context)$/;
async function edition(browser, host, lang, viewport, stage) {
  const origin = 'https://' + lang + '.care.invalid';
  const context = await browser.newContext({viewport, offline:true, serviceWorkers:'block', acceptDownloads:false});
  const page = await context.newPage();
  const errors = [], calls = [], writes = [];
  let hook;
  const once = (path, apply) => { assert(!hook); hook = {path, apply}; };
  const shot = name => page.screenshot({path:join(TMPDIR, [stage, lang, viewport.width, name].join('-') + '.png')});
  page.setDefaultTimeout(6000);
  page.on('pageerror', error => errors.push(error.message));
  await context.route('**/*', async route => {
    try {
      const req = route.request(), url = new URL(req.url());
      const path = url.pathname + url.search, method = req.method(), body = req.postDataJSON();
      assert.equal(url.origin, origin);
      assert(method === 'GET' ? read.test(path) : method === 'POST' && post.test(path), path);
      const headers = req.headers(), session = headers['x-rehearsal'];
      assert(!headers.cookie && !headers.authorization);
      if (path.startsWith('/catalog') || method === 'POST' && path !== '/login') assert(session);
      calls.push(path);
      const result = await host.send({lang, method, path, body, headers:session ? {'X-Rehearsal':session} : {}});
      assert.equal(result.headers['cache-control'], 'private, no-store');
      assert(!result.body.includes('PRIVATE_SENTINEL'));
      if (path === '/check' && body.sessionOnly) {
        assert.deepEqual(body, {sessionOnly:true});
        assert([200,401,503].includes(result.status));
        if (result.status === 200) assert.deepEqual(JSON.parse(result.body), {signedIn:true});
      }
      if (path === '/change') writes.push([body.scope, body.action, result.status]);
      if (path === hook?.path) {
        const {apply} = hook;
        hook = null;
        if (await apply(result) === 'lost') return await route.abort();
      }
      await route.fulfill(result);
    } catch (error) {
      if (!page.isClosed()) errors.push(error.message);
      await route.abort().catch(() => {});
    }
  });
  await page.goto(origin);
  async function verify() {
    assert.deepEqual(errors, []);
    assert(!hook, 'unused fault');
    assert.deepEqual(await context.cookies(), []);
    assert.deepEqual(await page.evaluate(async () => [
      localStorage.length, sessionStorage.length, window.name, history.state,
      (await indexedDB.databases()).length, (await caches.keys()).length
    ]), [0,0,'',null,0,0]);
  }
  return {page, lang, shot, once, writes, calls, verify, control:host.control, narrow:viewport.width <= 800};
}

async function session(key, sizes, stage, test) {
  const host = pipe(key), clients = [];
  let browser;
  try {
    browser = await chromium.launch({executablePath:CHROME, headless:true, chromiumSandbox:true,
      args:['--mute-audio','--disable-audio-input','--disable-audio-output','--disable-background-networking',
        '--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
    for (const lang of ['zh','en']) clients.push(await edition(browser,host,lang,sizes[lang],stage));
    await test(...clients);
    for (const f of clients) {
      await f.verify();
      console.log('PASS', stage, f.lang, sizes[f.lang].width, browser.version(),
        'requests', f.calls.length, 'changes', f.writes.length, 'accepted', f.writes.filter(w=>w[2]===200).length);
    }
    return host.pid;
  } catch (error) {
    for (const f of clients) {
      console.error(stage, f.lang, f.calls.slice(-6), (await f.page.innerText('body')).slice(0,200));
      await f.shot('error');
    }
    throw error;
  } finally {
    try { await browser?.close(); } finally { await host.stop(); }
  }
}

async function rehearse(sizes, first, reopen) {
  const key = device('create');
  try {
    const prior = await session(key, sizes, 'study', first);
    const next = await session(key, sizes, 'reopen', reopen);
    assert.notEqual(next, prior);
  } finally {
    device('destroy', key);
  }
}

console.log('Offline evidence', TMPDIR);
module.exports = {rehearse};
