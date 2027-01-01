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

test('only login can post a navigation and the desk can read its dependencies', () => {
  const ok = (path, method, type) => allowRequest(origin, origin + path, method, type);
  assert(ok('/login', 'POST', 'mainFrame'));
  assert(ok('/api/practice/tasks', 'GET', 'xhr'));
  assert(ok('/static/js/desk.js?v=pwa2g', 'GET', 'script'));
  assert(ok('/static/vendor/lucide/desk.svg#BookOpen', 'GET', 'image'));
  assert(!ok('/static/js/desk.js#BookOpen', 'GET', 'script'));
  assert(!ok('/api/practice/history?limit=10#other', 'GET', 'xhr'));
  assert(!ok(entry + 'manifest.webmanifest', 'HEAD', 'xhr'));
  assert(!ok('/api/practice/library/reading', 'GET', 'xhr'));
  assert(!ok('/api/practice/library/listening', 'GET', 'xhr'));
  assert(!ok('/login', 'POST', 'xhr'));
  assert(!ok(entry, 'GET', 'subFrame'));
  assert(!ok('/api/practice/tasks', 'GET', 'subFrame'));
  for (const path of ['/api/practice/tasks', entry, '/static/js/desk.js']) {
    for (const type of ['xhr', 'mainFrame']) assert(!ok(path, 'POST', type));
  }
  for (const path of ['/api/wechat/login', '/api/practice/qr-login/status', '/static/listening/sample.mp3']) {
    assert(!ok(path, 'GET', 'xhr'));
  }
});

test('the sign-in by QR code may be started, asked for and finished, and nothing else', () => {
  const api = '/api/practice/qr-login/';
  const ok = (path, method, type = 'xhr') => allowRequest(origin, origin + api + path, method, type);
  for (const path of ['create', 'consume', 'browser/cancel']) {
    assert(ok(path, 'POST'), path);
    for (const method of ['GET', 'HEAD', 'PUT']) assert(!ok(path, method), method + path);
    assert(!ok(path + '?next=/admin', 'POST'), path);
    assert(!ok(path, 'POST', 'mainFrame'), path);
  }
  assert(ok('status?ticket=81', 'GET'));
  for (const path of ['status', 'status?ticket=', 'status?ticket=x', 'status?ticket=01', 'status?ticket=1&x=1',
    'status?ticket=1&ticket=1', 'status?ticket=1#x', 'status/?ticket=1']) assert(!ok(path, 'GET'), path);
  assert(!ok('status?ticket=81', 'POST'));
  assert(!ok('status?ticket=81', 'GET', 'mainFrame'));
  // The phone's part is never sent from the app.
  for (const path of ['scan', 'confirm', 'cancel', '', 'create/', 'CREATE', 'browser%2fcancel']) assert(!ok(path, 'POST'), path);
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
  assert.match(version, /^0\.1\.0-d17\.0$/);
  const headers = { 'x-studytracker-client': 'untrusted', 'X-STUDYTRACKER-CLIENT': 'duplicate',
    'X-STUDYTRACKER-LISTENING': 'untrusted', Accept: 'text/html' };
  for (const [path, method, type] of [
    [entry, 'GET', 'mainFrame'], ['/login', 'POST', 'mainFrame'],
    [entry + 'logout', 'GET', 'mainFrame'], ['/api/practice/tasks', 'GET', 'xhr'],
  ]) {
    assert.deepEqual(channelHeaders(origin, origin + path, method, type, headers, version),
      { Accept: 'text/html', 'X-StudyTracker-Client': 'desktop/' + version,
        ...(path === '/api/practice/tasks' ? {'X-StudyTracker-Listening': '1'} : {}) });
  }
  for (const raw of [origin + '/practice/app/', origin + '/classroom', 'http://127.0.0.1:56891' + entry,
    'https://example.invalid' + entry, origin + '/api/practice/qr-login/create']) {
    assert.equal(channelHeaders(origin, raw, 'GET', 'mainFrame', headers, version), undefined);
  }
});

test('assigned desktop passage, submission and round receipt have distinct methods and parameters', () => {
  const page = origin + entry + 'reading/81/ielts10_test1_reading/2';
  assert(pageAllowed(page, origin));
  assert(allowRequest(origin, page, 'GET', 'mainFrame'));
  assert(allowRequest(origin, page + '/submit', 'POST', 'xhr'));
  for (const suffix of ['/submission','/submission?round_id=yZ0-_']) {
    assert(allowRequest(origin, page + suffix, 'GET', 'xhr'));
    assert(!allowRequest(origin, page + suffix, 'GET', 'mainFrame'));
    assert(!allowRequest(origin, page + suffix, 'POST', 'xhr'));
  }
  for (const target of [page + '?token=x', page + '#library', page + '/submit?score=1',
    page + '/submission?round_id=x&round_id=x', page + '/submission?task_id=81',
    page + '/submission?round_id=', page.replace('81','081'), page.replace('/2','/4'),
    page.replace('ielts','jijing'), origin + '/reading/test/ielts10_test1_reading',
    origin + '/api/reading/test/ielts10_test1_reading/submit', origin + '/api/practice/history?limit=11',
    origin + '/api/practice/tasks?task_id=81', origin + '/api/practice/save-word']) {
    for (const type of ['mainFrame','xhr']) for (const method of ['GET','POST','PUT']) {
      assert(!allowRequest(origin, target, method, type), target);
    }
  }
  assert(!allowRequest(origin, page + '/submit','GET','xhr'));
  assert(!allowRequest(origin, page + '/submit','POST','mainFrame'));
  assert(!allowRequest(origin, page + '/submit','POST','subFrame'));
});

test('desktop listening allows one section page, its receipt and versioned media', () => {
  const page = origin + entry + 'listening/31/ielts18_test3/2';
  const media = page + '/audio/' + 'a'.repeat(64);
  assert(allowRequest(origin, page, 'GET', 'mainFrame'));
  assert(allowRequest(origin, page + '/submit', 'POST', 'xhr'));
  assert(allowRequest(origin, page + '/submission?round_id=r-1', 'GET', 'xhr'));
  for (const method of ['GET','HEAD']) assert(allowRequest(origin, media, method, 'media'));
  for (const url of [media, page, page + '/submission', page + '/submit']) {
    for (const type of ['mainFrame','xhr','media','image','subFrame','script']) {
      for (const method of ['GET','POST','HEAD','PUT']) {
        const expected = url === media ? type === 'media' && ['GET','HEAD'].includes(method) :
          url === page ? type === 'mainFrame' && method === 'GET' :
          type === 'xhr' && method === (url.endsWith('/submit') ? 'POST' : 'GET');
        assert.equal(allowRequest(origin, url, method, type), expected);
        for (const bad of [url+'?token=x', url+'#other', url.replace('/31/', '/031/'), url.replace('test3/2','test3/5'),
          url.replace('ielts','jfdr'), url.replace('ielts','%69elts'), media+'x', media.slice(0,-1),
          page+'/submission?round_id=r&round_id=r', origin+'/static/listening/example.wav']) {
          assert(!allowRequest(origin, bad, method, type));
        }
      }
    }
  }
});

test('only Cambridge 12 assigned listening also uses tests 5 through 8', () => {
  for (const book of [11,12,13]) for (const number of [5,6,7,8,9]) {
    const id = 'ielts' + book + '_test' + number;
    const page = origin + entry + 'listening/31/' + id + '/3';
    const yes = book === 12 && number <= 8;
    assert.equal(pageAllowed(page, origin), yes);
    assert.equal(allowRequest(origin, page + '/submit', 'POST', 'xhr'), yes);
    assert.equal(allowRequest(origin, page + '/submission', 'GET', 'xhr'), yes);
    assert.equal(allowRequest(origin, page + '/audio/' + 'a'.repeat(64), 'GET', 'media'), yes);
    assert(!allowRequest(origin, page + '/image/1', 'GET', 'image'));
    assert(!allowRequest(origin, origin + '/static/listening_tests/images/map.png', 'GET', 'image'));
    assert(!pageAllowed(origin + entry + 'reading/31/' + id + '_reading/3', origin));
  }
});

test('word workbench separates assigned tasks, daily review, and same-origin writes', () => {
  const root = origin + entry + 'words/';
  const task = root + 'tasks/15', daily = root + 'review';
  for (const base of [task,daily]) {
    const writes = ['sync','recover','review/claim','review/answers','review/corrections','review/settle',
      ...(base === task ? ['familiarity','answers','corrections','settle'] : ['review/continue'])];
    for (const suffix of ['', '/state', ...writes.map(action => '/' + action)]) {
      const url = base + suffix;
      assert.equal(pageAllowed(url, origin), !suffix);
      for (const type of ['mainFrame','xhr','media','script','subFrame']) {
        for (const method of ['GET','POST','HEAD','OPTIONS']) {
          const expected = type === (suffix ? 'xhr' : 'mainFrame') &&
            method === (!suffix || suffix === '/state' ? 'GET' : 'POST');
          assert.equal(allowRequest(origin, url, method, type), expected);
          for (const bad of [url+'?token=x',url+'#x',url+'/',url.replace('words','vocabulary'),
            url.replace('/desktop/','/'), root+'tasks/01'+suffix, root+'tasks/0'+suffix,
            root+'tasks/1.0'+suffix, root+'tasks/1000000000000000'+suffix,
            task+'/review/continue',daily+'/answers',daily+'/settle',daily+'/summary',
            origin+'/dictation/words/15/tts',origin+'/api/practice/vocabulary/review/state']) {
            assert(!allowRequest(origin,bad,method,type));
          }
        }
      }
    }
  }
});

test('pronunciation is media only, within an assigned or daily route', () => {
  const root = origin + entry + 'words/';
  for (const base of [root + 'review', root + 'tasks/15']) {
    const url = base + '/audio/' + 'a'.repeat(64);
    for (const method of ['GET','HEAD','POST','PUT','OPTIONS']) {
      for (const type of ['mainFrame','subFrame','xhr','media','script','image']) {
        const ok = type === 'media' && ['GET','HEAD'].includes(method);
        assert.equal(allowRequest(origin,url,method,type),ok);
        for (const bad of [url+'?word=a',url+'?',url+'#a',url+'/',url+'b',url.slice(0,-1),
          base+'/audio/1',root+'audio/'+ 'a'.repeat(64),origin+'/api/dictation/words/1/tts',
          origin+'/api/dictation/tts?word=audio',origin+'/uploads/tts_cache/audio.mp3',
          url.replace('/audio/', '/%61udio/'), url.replace('/audio/', '/other/../audio/')])
          assert(!allowRequest(origin,bad,method,type));
      }
    }
  }
});

test('IELTS desktop mock allows only a session, fixed objective actions and media',()=>{
  const base=origin+entry+'exams/9';
  assert(pageAllowed(base,origin));
  for(const raw of [base+'?token=value',base+'#x',base+'/reading',base.replace('9','09'),base+'/../9']) assert(!pageAllowed(raw,origin));
  for (const kind of ['reading','listening']) {
    for (const action of ['prepare','start','resume','event','save','submit','expire']) {
      const url=base+'/'+kind+'/'+action;
      assert(allowRequest(origin,url,'POST','xhr'));
      for(const [method,type] of [['GET','xhr'],['PUT','xhr'],['POST','mainFrame']]) assert(!allowRequest(origin,url,method,type));
      assert(!allowRequest(origin,url+'?x=1','POST','xhr'));
    }
  }
  assert(!allowRequest(origin,base+'/writing/submit','POST','xhr'));
  assert(allowRequest(origin,base+'/listening/audio/2','GET','media'));
  assert(!allowRequest(origin,base+'/listening/audio/2','GET','xhr'));
  assert(!allowRequest(origin,base+'/reading/audio/2','GET','media'));
});
