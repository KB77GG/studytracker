'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const { create } = require('../static/js/mock_exam_clock.js');

const NINE = Date.parse('2026-12-22T09:00:00Z');
const settled = () => new Promise(resolve => setImmediate(resolve));

/* The real time and the two clocks of a browser, which may be wrong or stop. */
function browser({ wrong = 0, arrived = 100 } = {}) {
  const world = { now: NINE, wrong, asleep: 0, sent: [] };
  let tick;
  const win = {
    Date: { now: () => world.now + world.wrong },
    performance: { now: () => world.now - NINE - world.asleep, getEntriesByType: () => [{ responseStart: arrived }] },
    setInterval: run => { tick = run; },
    fetch: (url, options) => new Promise((resolve, reject) => {
      world.sent.push(url);
      assert.equal(options.cache, 'no-store');
      world.answer = data => { resolve({ json: async () => data }); return settled(); };
      world.fail = () => { reject(new Error('offline')); return settled(); };
    }),
  };
  world.pass = async ms => {
    for (let gone = 0; gone < ms; gone += 1000) { world.now += Math.min(1000, ms - gone); tick(); await settled(); }
  };
  world.sleep = ms => { world.now += ms; world.asleep += ms; };
  world.time = () => ({ now: new Date(world.now).toISOString() });
  world.now += 100;  // the page arrives 100 ms after it was asked for
  const page = { now: world.time().now, url: '/receipt' };
  world.now += 700;  // and its scripts run later
  world.clock = create(page, win);
  world.error = () => world.clock.now() - world.now;
  return world;
}

for (const wrong of [0, 180000, -180000]) {
  test(`a computer whose clock is ${wrong / 1000} s ahead shows the time of the server`, async () => {
    const world = browser({ wrong });
    assert.equal(world.error(), 0);
    await world.pass(3600000);
    assert.equal(world.error(), 0);
    assert.deepEqual(world.sent, []);
  });
}

test('setting the clock during the exam changes nothing, and is checked once', async () => {
  const world = browser();
  await world.pass(5000);
  world.wrong = 3600000;
  await world.pass(3000);
  assert.equal(world.error(), 0);
  assert.deepEqual(world.sent, ['/receipt']);
  await world.answer(world.time());
  assert(Math.abs(world.error()) <= 1000, 'half of the time which the answer took');
  await world.pass(60000);
  assert.equal(world.sent.length, 1);
});

test('after sleep the server tells the time, as soon as it can be reached', async () => {
  const world = browser();
  world.sleep(600000);
  assert.equal(world.error(), -600000);
  await world.pass(1000);
  await world.fail();
  await world.pass(4000);
  assert.equal(world.sent.length, 1);
  await world.pass(1000);
  assert.equal(world.sent.length, 2);
  await world.answer(world.time());
  assert.equal(world.error(), 0);
});

test('an answer without the time is none, and sleep during the question is noticed', async () => {
  const world = browser();
  world.wrong = 10000;
  await world.pass(1000);
  await world.answer({ ok: false });
  assert.equal(world.error(), 0);
  await world.pass(5000);
  const early = world.time();
  world.sleep(60000);
  await world.answer(early);
  await world.pass(1000);
  assert.equal(world.sent.length, 3);
  await world.answer(world.time());
  assert.equal(world.error(), 0);
});
