const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(require.resolve('../static/js/task_makeup.js'), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

function harness({ stored = new Map(), actor = 7 } = {}) {
  const elements = new Map(), calls = [];
  function element(tag) {
    return {
      tag, value: '', children: [], focus() {}, showModal() { this.open = true; }, close() { this.open = false; },
      replaceChildren(...children) { this.children = children; },
      append(...children) { this.children.push(...children); },
      querySelectorAll(name) {
        return this.children.flatMap(child => child.tag === name ? [child] : child.querySelectorAll(name));
      }
    };
  }
  function el(id) {
    if (!elements.has(id)) elements.set(id, element(id));
    return elements.get(id);
  }
  let mode = 'normal';
  const context = {
    document: { getElementById: el, createElement: element },
    sessionStorage: { getItem: k => stored.get(k), setItem: (k, v) => stored.set(k, v) },
    fetch: async (url, init) => {
      const path = url.split('/').pop();
      const body = init.body && JSON.parse(init.body);
      calls.push({ path, body });
      const data = { ok: true };
      if (path === 'bootstrap') {
        if (mode === 'offline') throw new Error('暂时离线');
        Object.assign(data, { actor_id: actor, csrf_token: 'synthetic', today: '2026-12-02', students: [
          { id: 1, name: '合成学生', initials: 'hcxs' }, { id: 2, name: '合成另一人' }
        ] });
      }
      if (path === 'board') {
        data.students = [{ id: 1, pending_count: 3, pending: [
          { id: 10, date: '2026-10-01', title: '<img src=x>', label: '未完成', minutes: 15, makeup: true },
          { id: 20, date: '2026-09-02', title: '练习', label: '未完成', makeup: true },
          { id: 30, date: '2026-12-01', title: '仍可作答', makeup: false }
        ] }];
      }
      if (path === 'preview') {
        data.rows = body.rows.map((r, i) => ({
          id: r.id, status: mode === 'done' ? 'done' : mode === 'conflict' && i ? 'error' : 'ok',
          fingerprint: 'checked_' + r.id, message: '核对结果'
        }));
      }
      if (path === 'commit') {
        if (mode === 'lost') throw new Error('响应丢失');
        data.results = body.rows.map((r, i) => ({
          id: r.id, status: mode === 'partial' && i ? 'error' : 'published', message: '状态变化'
        }));
      }
      return { ok: true, json: async () => data };
    }
  };
  vm.runInNewContext(code, context);
  const click = async id => { el(id).onclick(); await flush(); };
  const inputs = () => el('makeupItems').querySelectorAll('input');
  const search = async () => {
    el('makeupStudent').value = 'hcxs';
    el('makeupLookup').onsubmit({ preventDefault() {} });
    await flush();
  };
  return {
    el, calls, stored, click, search, inputs, mode: value => { mode = value; },
    start: async () => { await click('openTaskMakeup'); await search(); },
    pick: i => { const box = inputs()[i]; box.checked = true; box.onchange(); }
  };
}

test('the desk and drawer interception are gone, history loads only for the chosen student', async () => {
  const html = fs.readFileSync('templates/tasks.html', 'utf8');
  assert.doesNotMatch(html, /今日处理|task_daily_desk|taskDailyCapture|taskDailyRepeatPreset/);
  assert.match(html, /id="openTaskMakeup".*历史补做/);
  assert.match(html, /href="\/followup"/);
  assert.match(html, /id="openTaskAssignment"/);
  const h = harness();
  assert.deepEqual(h.calls, []);
  await h.click('openTaskMakeup');
  assert.deepEqual(h.calls.map(c => c.path), ['bootstrap']);
  await h.search();
  assert.deepEqual(h.calls[1].body, { student_ids: [1], date: '2026-12-02' });
  assert.equal(h.inputs().length, 2);
  assert.equal(h.el('makeupItems').querySelectorAll('span')[0].textContent, '<img src=x>');
});

test('only fresh eligible picks for the same account and target date are restored, never approval', async () => {
  const h = harness();
  await h.start(); h.pick(0);
  await h.click('makeupPreview');
  assert.equal(h.el('makeupCommit').disabled, false);
  const resumed = harness({ stored: h.stored });
  await resumed.start();
  assert.equal(resumed.inputs()[0].checked, true);
  assert.equal(resumed.el('makeupCommit').disabled, true);
  const other = harness({ stored: h.stored, actor: 8 });
  await other.start();
  assert.equal(other.inputs()[0].checked, false);
  await h.click('makeupBack');
  h.el('makeupDate').value = '2026-12-03';
  h.el('makeupDate').oninput();
  assert.equal(h.inputs().length, 0);
  await h.search();
  assert.equal(h.inputs()[0].checked, false);
  assert.ok(!h.calls.some(c => c.path === 'commit'));
});

test('checks source-linked makeups and only sends explicitly confirmed passing rows', async () => {
  const h = harness();
  await h.start(); h.pick(0); h.pick(1);
  h.mode('conflict');
  await h.click('makeupPreview');
  const rows = h.calls.at(-1).body.rows;
  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0], { id: 'makeup_10_2026-12-02', action: 'makeup', student_id: 1,
    source_task_id: 10, date: '2026-12-02', minutes: 15 });
  assert.ok(!h.calls.some(c => c.path === 'commit'));
  await Promise.all([h.click('makeupCommit'), h.click('makeupCommit')]);
  assert.equal(h.calls.filter(c => c.path === 'commit').length, 1);
  assert.deepEqual(h.calls.at(-1).body, {
    rows: [rows[0]], fingerprints: { [rows[0].id]: 'checked_' + rows[0].id }
  });
  assert.equal(h.inputs()[0].checked, true);
  assert.equal(h.el('makeupCommit').disabled, true);
});

test('lost response requires a fresh check, an existing receipt clears the selection', async () => {
  const h = harness();
  await h.start(); h.pick(0);
  await h.click('makeupPreview');
  h.mode('lost'); await h.click('makeupCommit');
  assert.equal(h.el('makeupCommit').disabled, true);
  assert.match(h.el('makeupMessage').textContent, /重新核对/);
  const attempted = h.calls.at(-1).body.rows;
  h.mode('done'); await h.click('makeupPreview');
  assert.deepEqual(h.calls.at(-1).body.rows, attempted);
  assert.equal(h.el('makeupCommit').disabled, true);
  assert.equal(h.el('makeupPreview').disabled, true);
  assert.match(h.el('makeupMessage').textContent, /无需重复/);
});

test('partial success preserves only the failed row for recheck', async () => {
  const h = harness();
  await h.start(); h.pick(0); h.pick(1);
  await h.click('makeupPreview');
  h.mode('partial'); await h.click('makeupCommit');
  const failed = h.calls.at(-1).body.rows[1];
  assert.match(h.el('makeupMessage').textContent, /剩余 1 项/);
  await h.click('makeupPreview');
  assert.deepEqual(h.calls.at(-1).body.rows, [failed]);
});

test('reopening after a failed directory request does not use stale names or approvals', async () => {
  const h = harness();
  await h.start(); h.pick(0);
  await h.click('makeupPreview'); await h.click('makeupClose');
  h.mode('offline'); await h.click('openTaskMakeup');
  assert.equal(h.el('makeupSearch').disabled, true);
  assert.equal(h.el('makeupCommit').disabled, true);
  assert.equal(h.inputs().length, 0);
  assert.equal(h.el('makeupNames').children.length, 0);
  h.mode('normal'); await h.start();
  assert.equal(h.el('makeupSearch').disabled, false);
});
