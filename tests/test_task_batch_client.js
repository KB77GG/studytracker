const test = require('node:test');
const assert = require('node:assert/strict');
const client = require('../static/js/task_batch.js');

test('row and result statuses have Chinese labels', () => {
  assert.equal(client.statusLabel('ok'), '可布置');
  assert.equal(client.statusLabel('choose'), '需选择');
  assert.equal(client.statusLabel('error'), '有问题');
  assert.equal(client.statusLabel('published'), '已布置');
  assert.equal(client.statusLabel('failed'), '未布置');
  assert.equal(client.statusLabel('unknown'), 'unknown');
});

test('problem filter keeps only rows that still need staff action', () => {
  const rows = [{ status: 'ok' }, { status: 'choose' }, { status: 'error' }, { status: 'done' }];
  assert.deepEqual(client.visibleRows(rows, true).map((row) => row.status), ['choose', 'error']);
  assert.equal(client.visibleRows(rows, false).length, 4);
});

test('commit hint states counts, date range and skipped rows', () => {
  const hint = client.commitHint({ ok: 3, choose: 1, error: 1, done: 0, students: 2, first_date: '2026-12-02', last_date: '2026-12-04' });
  assert.match(hint, /将布置 3 条任务（2 名学生，2026-12-02 至 2026-12-04）/);
  assert.match(hint, /2 行有问题或待选择，不会布置/);
  assert.match(client.commitHint({ ok: 1, choose: 0, error: 0, done: 2, students: 1, first_date: '2026-12-02', last_date: '2026-12-02' }), /（1 名学生，2026-12-02）.*2 行本批已经布置过/);
  assert.equal(client.commitHint({ ok: 0, choose: 0, error: 2, done: 0 }), '没有可以布置的行。2 行有问题或待选择，不会布置；改好后重新检查即可。');
});

test('failed rows are copied back as a pasteable table with header', () => {
  const text = client.failedText([
    { status: 'published', cells: { student: '甲' } },
    { status: 'failed', cells: { student: '乙', date: '12/3', kind: '阅读', content: '剑18\tT2', minutes: '', note: 'a\nb', mode: '' } },
    { status: 'choose', cells: { student: '丙', content: '剑18 T2' } },
  ]);
  assert.equal(text, '学生\t日期\t类型\t内容\t分钟\t备注\t方式\n乙\t12/3\t阅读\t剑18 T2\t\ta b\t\n丙\t\t\t剑18 T2\t\t\t');
  assert.equal(client.failedText([{ status: 'published', cells: {} }]), '');
});

test('CSV files decode as UTF-8 with BOM or fall back to GBK', () => {
  const utf8 = new TextEncoder().encode('﻿学生,日期');
  assert.equal(client.decodeFile(utf8.buffer), '学生,日期');
  const gbk = Uint8Array.from([0xd1, 0xa7, 0xc9, 0xfa]);
  assert.equal(client.decodeFile(gbk.buffer), '学生');
});

test('request helper sends CSRF on POST and surfaces server errors with data', async () => {
  const calls = [];
  const fetcher = async (path, init) => {
    calls.push({ path, init });
    return { ok: false, status: 409, json: async () => ({ ok: false, error: 'preview_changed', message: '有变化', preview: { rows: [] } }) };
  };
  const request = client.createRequest(fetcher, () => 'token-1');
  await assert.rejects(request('/api/task-batch/commit', { a: 1 }), (error) => {
    assert.equal(error.code, 'preview_changed');
    assert.equal(error.status, 409);
    assert.deepEqual(error.data.preview, { rows: [] });
    return true;
  });
  assert.equal(calls[0].init.method, 'POST');
  assert.equal(calls[0].init.headers['X-CSRF-Token'], 'token-1');
  assert.equal(calls[0].init.body, '{"a":1}');
  const offline = client.createRequest(async () => { throw new Error('down'); }, () => '');
  await assert.rejects(offline('/x'), /网络连接失败/);
});
