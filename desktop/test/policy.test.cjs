'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { allowRequest, channelHeaders, entry, pageAllowed, partition, validateOrigin } = require('../dist/main/policy');
const { offlinePage } = require('../dist/main/offline');
const origin = 'http://127.0.0.1:56890';

test('only canonical, explicit IPv4 loopback origins on non-privileged ports', () => {
  assert.equal(validateOrigin(origin), origin);
  for (const raw of [
    null, undefined, '', 'http://127.0.0.1', 'http://127.0.0.1:1023', 'http://127.0.0.1:65536',
    'http://127.0.0.1:05689', 'http://localhost:56890', 'http://[::1]:56890', 'http://127.1:56890',
    'http://127.0.0.2:56890', 'http://example.invalid:56890', 'https://127.0.0.1:56890',
    origin + '/', origin + '?', origin + '#', origin + '\n', origin + '@example.invalid',
  ]) assert.throws(() => validateOrigin(raw));
});

test('narrow entry, login return and logout navigation', () => {
  for (const path of [
    entry, '/login', entry + 'logout',
  ]) assert(pageAllowed(origin + path, origin), path);
  for (const path of [
    '/', '/practice/app/', '/practice/app/logout', '/login?next=/practice/app/&entry=qr',
    '/login?entry=qr&next=%2Fpractice%2Fapp%2F', entry + '#settings', '/practice', '/classroom', '/login?next=/admin',
    '/login?next=/practice/app/&entry=qr&entry=another', '/login?entry=qr&next=//example.invalid',
    entry + '?layout=classic', entry + 'logout?next=/admin', '/static/js/desk.js',
    '/api/practice/tasks', '/login/extra', '/%6cogin', '/login%2f..%2f',
  ]) assert.equal(pageAllowed(origin + path, origin), false, path);
});

test('no off-origin, special schemes or URLs with credentials, even for subresources', () => {
  for (const target of [
    'bad url', 'javascript:void(0)', 'file:///login', 'about:blank', 'mailto:nobody@example.invalid',
    'data:text/html,content', 'blob:' + origin + '/login', 'http://127.0.0.1:56891/login',
    'http://127.1:56890/login', 'http://user@127.0.0.1:56890/login', origin + '@example.invalid/login',
    'https://example.invalid/login', 'ws://127.0.0.1:56890/login',
  ]) {
    assert(!pageAllowed(target, origin));
    assert(!allowRequest(origin, target, 'GET', 'mainFrame'));
    assert(!allowRequest(origin, target.replace('/login', '/static/js/desk.js'), 'GET', 'script'));
  }
});

test('only login can write and the desk can read its dependencies', () => {
  const ok = (path, method, type) => allowRequest(origin, origin + path, method, type);
  assert(ok('/login', 'POST', 'mainFrame'));
  assert(ok('/api/practice/tasks', 'GET', 'xhr'));
  assert(ok('/static/js/desk.js?v=pwa2g', 'GET', 'script'));
  assert(!ok(entry + 'manifest.webmanifest', 'HEAD', 'xhr'));
  assert(!ok('/api/practice/library/reading', 'GET', 'xhr'));
  assert(!ok('/api/practice/library/listening', 'GET', 'xhr'));
  assert(!ok('/login', 'POST', 'xhr'));
  assert(!ok(entry, 'GET', 'subFrame'));
  assert(!ok('/api/practice/tasks', 'GET', 'subFrame'));
  for (const path of ['/api/practice/tasks', entry, '/api/practice/qr-login/create', '/static/js/desk.js']) {
    for (const type of ['xhr', 'mainFrame']) assert(!ok(path, 'POST', type));
  }
  for (const path of ['/api/wechat/login', '/api/practice/qr-login/status', '/static/listening/sample.mp3']) {
    assert(!ok(path, 'GET', 'xhr'));
  }
});

test('retry document has one fixed destination, no code or storage', () => {
  const raw = offlinePage(origin);
  assert.equal(pageAllowed(raw, origin), false);
  const html = decodeURIComponent(raw.split(',')[1]);
  assert.match(html, /default-src 'none'/);
  assert.deepEqual([...html.matchAll(/href="([^"]+)"/g)].map(m => m[1]), [origin + entry]);
  assert.doesNotMatch(html, /<(?:script|form|iframe|img)|localStorage|sessionStorage/i);
});

test('temporary identity, lockfile and Forge payload', () => {
  const pkg = require('../package.json');
  const lock = require('../package-lock.json');
  const { packagerConfig, publishers, makers } = require('../forge.config.cjs');
  assert(pkg.private && pkg.productName === 'Sage Path Lab' && !partition.startsWith('persist:'));
  assert.equal(packagerConfig.appBundleId, 'xin.studytracker.sagepath.lab');
  assert.deepEqual(publishers, []);
  assert.deepEqual(makers, []);
  for (const [name, version] of Object.entries(pkg.devDependencies)) {
    assert.match(version, /^\d+\.\d+\.\d+$/);
    assert.equal(lock.packages['node_modules/' + name].version, version);
  }
  for (const path of ['/package.json', '/dist', '/' + pkg.main]) assert(!packagerConfig.ignore.test(path));
  for (const path of ['/src', '/test', '/node_modules', '/dist/test', '/.env', '/out', '/package-lock.json']) {
    assert(packagerConfig.ignore.test(path));
  }
});

test('channel marker replaces any renderer values only on approved requests', () => {
  const { version } = require('../package.json');
  assert.match(version, /^0\.1\.0-d12\.0$/);
  const headers = { 'x-studytracker-client': 'untrusted', 'X-STUDYTRACKER-CLIENT': 'duplicate', Accept: 'text/html' };
  for (const [path, method, type] of [
    [entry, 'GET', 'mainFrame'], ['/login', 'POST', 'mainFrame'],
    [entry + 'logout', 'GET', 'mainFrame'], ['/api/practice/tasks', 'GET', 'xhr'],
  ]) {
    assert.deepEqual(channelHeaders(origin, origin + path, method, type, headers, version),
      { Accept: 'text/html', 'X-StudyTracker-Client': 'desktop/' + version });
  }
  for (const raw of [origin + '/practice/app/', origin + '/classroom', 'http://127.0.0.1:56891' + entry,
    'https://example.invalid' + entry, origin + '/api/practice/qr-login/create']) {
    assert.equal(channelHeaders(origin, raw, 'GET', 'mainFrame', headers, version), undefined);
  }
});
