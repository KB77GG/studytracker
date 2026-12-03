const test = require('node:test');
const assert = require('node:assert/strict');
const board = require('../static/js/followup.js');

test('times and authors render in Beijing time', () => {
  assert.equal(board.clock('2026-12-01T06:20:00Z'), '14:20');
  assert.equal(board.clock(''), '');
  assert.equal(board.clock('nonsense'), '');
  assert.equal(board.who({ by: '杨思梦', at: '2026-12-01T01:05:00Z' }), '杨思梦 09:05');
  assert.equal(board.who({ by: null, at: '2026-12-01T01:05:00Z' }), '09:05');
  assert.equal(board.who(null), '');
});

test('attention means unfinished today and not yet reminded', () => {
  const row = (label, reminded) => ({ name: '甲', today: { label }, reminded: reminded ? { value: true } : null });
  assert.equal(board.needsAttention(row('未完成', false)), true);
  assert.equal(board.needsAttention(row('部分完成', false)), true);
  assert.equal(board.needsAttention(row('未完成', true)), false);
  assert.equal(board.needsAttention(row('完成', false)), false);
  assert.equal(board.needsAttention(row('无任务', false)), false);
  const rows = [row('未完成', false), Object.assign(row('完成', false), { name: '乙' })];
  assert.deepEqual(board.visibleRows(rows, '', true).map((r) => r.name), ['甲']);
  assert.deepEqual(board.visibleRows(rows, ' 乙 ', false).map((r) => r.name), ['乙']);
});

test('status tones, weekly text and exam badges', () => {
  assert.equal(board.statusTone('完成'), 'done');
  assert.equal(board.statusTone('部分完成'), 'partial');
  assert.equal(board.statusTone('未完成'), 'todo');
  assert.equal(board.statusTone('无任务'), 'none');
  assert.equal(board.weekText([{ name: '听力', done: 1, total: 2 }, { name: '写作', done: 1, total: 1 }]), '听力 1/2 · 写作 1/1');
  assert.equal(board.weekText([]), '');
  assert.equal(board.examBadge({ exam_date: '2026-12-14', exam_days_left: 11, exam_note: '' }), '12.14 考试 · 还剩11天');
  assert.equal(board.examBadge({ exam_date: '2026-12-01', exam_days_left: 0 }), '12.1 考试 · 今天');
  assert.equal(board.examBadge({ exam_date: '', exam_days_left: null, exam_note: '11月中旬' }), '考试：11月中旬');
  assert.equal(board.examBadge({ exam_date: '', exam_days_left: null, exam_note: '' }), '');
  assert.equal(board.addDays('2026-12-31', 1), '2027-01-01');
});

test('request helper sends CSRF and keeps conflict details', async () => {
  const calls = [];
  const request = board.createRequest(async (path, init) => {
    calls.push(init);
    return { ok: false, status: 409, json: async () => ({ ok: false, error: 'conflict', message: '助教乙刚刚修改了这一格', current: { value: true, by: '助教乙' } }) };
  }, () => 'token-1');
  await assert.rejects(request('/api/followup/day', { a: 1 }), (error) => error.code === 'conflict' && error.current.by === '助教乙');
  assert.equal(calls[0].headers['X-CSRF-Token'], 'token-1');
});
