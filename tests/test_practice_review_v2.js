'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const {readState, fragment, select, render} = require('../static/js/desk_v2_review.js');

// Exercise the real desk URL builder and HTML escaping without booting the app.
const desk = fs.readFileSync(require.resolve('../static/js/desk.js'), 'utf8');
const origin = 'http://127.0.0.1';
const helpers = vm.runInNewContext(desk.slice(desk.indexOf('const html ='), desk.indexOf('const firstLoadLimit')) +
  '({track,html,icon,symbol,part})', {URL, subject:'', location:new URL('/practice/app/', origin)});
const listen = (id, number = 1, extra = {}) => ({
  id, task:7, kind:'listening', material:'jfdr6_test1', scope:2, date:'2026-12-20', number,
  total:10, correct:8, wrong:0, url:`/listening/test/jfdr6_test1?history_attempt=${id}&section=2`, ...extra
});
const reading = {
  id:15, task:9, kind:'reading', material:'ielts10_test1_reading', scope:1, date:'2026-12-19',
  number:1, total:13, correct:0, wrong:0, url:'/reading/test/ielts10_test1_reading?history_attempt=15&passage=1'
};
const history = [{
  kind:'listening', source_label:'听力机经', title:'机经', scope_label:'整套',
  correct_count:3, total_count:6, date:'2026-12-18', url:'/listening/jijing/demo?history_summary=3&history_number=2'
}, {
  kind:'intensive', source_label:'精听', title:'合成精听', scope_label:'已完成 3 句',
  correct_count:3, total_count:3, date:'2026-12-16', url:'/listening/demo?task_id=3'
}];
const context = (records, older = []) => ({records, history:older, library:true, ...helpers});
const view = (records, hash = '#review', older) => render(context(records, older), readState(hash));
const link = (markup, id) => new URL(markup.match(new RegExp(`data-review-attempt="${id}" href="([^"]+)"`))[1]
  .replaceAll('&amp;', '&'), origin);

test('return fragments admit only a known subject, score filter and positive attempt', () => {
  for (const hash of ['#review', '#review-all?at=7', '#review-reading?needs=1&at=10', '#review-listening']) {
    assert.equal(fragment(readState(hash)), hash);
  }
  for (const at of ['-2', '0', '12a', '1.2', '9'.repeat(22)]) {
    assert.equal(fragment(readState('#review-app?token=demo&at=' + at)), '#review');
  }
  assert.equal(fragment(readState('#review-listening?needs=1&at=8&task_id=4&owner_key=demo')),
    '#review-listening?needs=1&at=8');
});

test('needs review includes blanks and partial credit without reclassifying them as wrong', () => {
  const rows = [listen(21, 3, {correct:10}), listen(20, 2, {correct:9}), reading, listen(9, 1, {total:0, correct:0})];
  const all = select(rows, history, readState('#review'));
  assert.equal(all.count, 6);
  assert.equal(all.needCount, 3);
  const filtered = select(rows, history, readState('#review-listening?needs=1'));
  assert.equal(filtered.count, 2);
  assert.deepEqual(filtered.groups.flat().map(item => item.row.id), [20]);
  const html = view(rows, '#review-reading?needs=1');
  assert.match(html, /未满分/);
  assert.match(html, /答对 <b>0<\/b> \/ 13/);
  assert.doesNotMatch(html, /答错|错题|答案句精听/);
  assert.match(view(rows), /暂无成绩/);
});

test('group repeats newest first within one task, material, subject and scope only', () => {
  const rows = [listen(7, 3), listen(6, 1, {task:8}), listen(5, 2), listen(4, 1, {scope:1}),
    listen(3, 1, {material:'ielts10_test3'}), listen(2), reading];
  assert.deepEqual(select(rows, [], readState('#review')).groups.map(group => group.map(i => i.row.id)),
    [[7,5,2], [6], [4], [3], [15]]);
  const html = view(rows, '#review-all?at=5');
  assert.match(html, /<details open>/);
  assert.match(html, /此前 2 次作答/);
  assert.match(html, /第 2 次 · 2026-12-20/);
  assert.equal((html.match(/data-review-attempt=/g) || []).length, rows.length);
  assert.doesNotMatch(view(rows), /<details open>/);
});

test('specific reading and listening attempts preserve scope, source and safe app return path', () => {
  for (const [row, key, action, series] of [
    [reading, 'passage', '原文精读', 'cambridge-10'], [listen(12), 'section', '听力复盘', 'jfdr-6'],
    [listen(7, 1, {material:'ielts10_test1',url:'/listening/test/ielts10_test1?history_attempt=7&section=2'}), 'section', '听力复盘', 'cambridge-10']
  ]) {
    const html = view([row], '#review-' + row.kind + '?needs=1&token=sample');
    const url = link(html, row.id);
    assert.equal(url.origin, origin);
    assert.equal(url.pathname, '/' + row.kind + '/test/' + row.material);
    assert.equal(url.searchParams.get(key), String(row.scope));
    assert.equal(url.searchParams.get('history_attempt'), String(row.id));
    assert.equal(url.searchParams.get('practice_source'), 'practice_library');
    assert.equal(url.searchParams.get('practice_return'), `/practice/app/#review-${row.kind}?needs=1&at=${row.id}`);
    assert.equal(url.searchParams.has('filter'), false);
    assert.ok(html.includes('class="rh-open">' + action));
    assert.doesNotMatch(html, /精听/);
    if (row.kind === 'listening') assert.match(html, /同义替换/);
    assert.ok(html.includes(`#library-${row.kind}?book=${series}&amp;test=1&amp;at=${row.scope}`));
    assert.doesNotMatch(html, /sample|redo|reset/);
  }
});

test('an older test needs a unique task and sitting to open as history', () => {
  for (const path of ['/reading/test/ielts10_test1_reading', '/listening/test/jfdr6_test1']) {
    const older = query => [{kind:path.split('/')[1], url:path + query, total_count:3, correct_count:1}];
    const query = '?history_summary=3&history_number=2';
    const entry = view([], '#review', older(query));
    assert.ok(entry.includes(path + '?history_summary=3&amp;history_number=2'));
    assert.ok(entry.includes('practice_return='));
    for (const bad of ['', '?history_number=2', '?history_summary=3', query + '&history_attempt=9',
      query + '&task_id=3', query + '&history_summary=3', query + '&history_number=2']) {
      assert.equal(select([], older(bad), readState('#review')).other.length, 0);
    }
  }
});

test('a grouped day retains each older part, without duplicating a split whole sitting or recent records', () => {
  const latest = listen(52, 3);
  const saved = (task, section) => ({
    url:'/listening/test/jfdr6_test1?history_summary=' + task + '&history_number=2&section=' + section,
    label:'Section ' + section, attempt_number:2, correct_count:7, total_count:10
  });
  const a = saved(3, 1), b = saved(4, 2);
  const grouped = {kind:'listening', title:'Book', url:latest.url, attempts:[a, b, {url:latest.url}]};
  const html = view([latest], '#review', [grouped]);
  for (const key of ['history_summary=3', 'history_summary=4', 'history_attempt=52']) {
    assert.equal(html.split(key).length, 2);
  }
  assert.ok(html.includes('Book · Section 1') && html.includes('Book · Section 2'));
  const url = '/listening/test/jfdr6_test1?history_summary=3&history_number=2';
  const whole = {...grouped, url, correct_count:27, total_count:40, attempts:[{...a, url}, {...b, url}]};
  const entries = select([], [whole], readState('#review')).other;
  assert.deepEqual(entries.map(item => [item.target.url, item.correct, item.total]), [[url, 27, 40]]);
  const combined = {...grouped, attempts:[{url:latest.url}, ...whole.attempts.map(part => (
    {...part, whole_score:{correct_count:12, total_count:40}}
  ))]};
  const mixed = select([latest], [combined], readState('#review')).other;
  assert.deepEqual(mixed.map(item => [item.row.scope_label, item.correct, item.total]), [['整套',12,40]]);
});

test('jijing and other history keep their own routes without repeating archived entries', () => {
  const part = listen(2, 1, {material:'demo', title:'练习 <B>', url:'/listening/jijing/demo?history_attempt=2'});
  const html = view([part], '#review', [...history, {kind:'listening', url:part.url}]);
  assert.match(html, /练习 &lt;B&gt;/);
  assert.equal(link(html, 2).pathname, '/listening/jijing/demo');
  assert.match(html, /history_summary=3&amp;history_number=2/);
  assert.match(html, /\/listening\/demo\?task_id=3/);
  assert.equal((html.match(/history_attempt=2/g) || []).length, 1);
  assert.match(html, /class="rh-open">听力复盘/);
  assert.match(html, /同义替换/);
  assert.doesNotMatch(html, /class="rh-open">答案句精听|原文精读|去题库/);
  assert.match(view([], '#review-reading', history), /暂无符合条件的记录/);
  assert.match(view([]), /还没有练习记录/);
});

test('missing, mismatched and off-site attempt links cannot open a live paper', () => {
  for (const url of [null, '#', '/listening/test/demo', '/listening/test/demo?history_attempt=99',
    '/listening/test/demo?history_attempt=7&history_attempt=8', 'https://external.invalid/test?history_attempt=7',
    '//external.invalid/test', '/listening/..//external.invalid/test?history_attempt=7']) {
    const html = view([listen(7, 1, {url})]);
    assert.match(html, /暂无复盘/);
    assert.doesNotMatch(html, /data-review-attempt|external\.invalid|答案句精听/);
  }
});

test('opening a previous round and coming back restores its expansion, focus and scroll target', () => {
  const events = [];
  let click;
  const hub = {addEventListener: (event, handler) => { if (event === 'click') click = handler; },
    querySelector: key => {
      events.push(key);
      return {focus: () => events.push('focus'), scrollIntoView: () => events.push('scroll')};
    }};
  const root = {querySelector: () => hub};
  const location = {hash:'#review-listening?needs=1'};
  const window = {history:{replaceState: (_a, _b, hash) => { location.hash = hash; }}};
  const document = {querySelector: () => ({})};
  vm.runInNewContext(fs.readFileSync(require.resolve('../static/js/desk_v2_review.js'), 'utf8'),
    {window, document, location, URL, URLSearchParams});
  const data = {...context([listen(2,2), listen(1)]), root};
  window.PracticeReviewV2(data);
  const target = {closest: () => ({dataset:{reviewAttempt:'1'}})};
  click({target, metaKey:true});
  assert.equal(location.hash, '#review-listening?needs=1');
  click({target});
  assert.equal(location.hash, '#review-listening?needs=1&at=1');
  window.PracticeReviewV2(data);
  assert.match(root.innerHTML, /<details open>/);
  assert.deepEqual(events, ['[data-review-attempt="1"]', 'focus', 'scroll']);
});
