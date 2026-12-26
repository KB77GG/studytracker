'use strict'

/* The teacher stops an exam before the student has begun the next section. No clock runs, so the
   page says so, lets the student leave, and goes on by itself when the exam is open again. What the
   server does: tests/test_practice_desktop_exam_app.py. */

const assert = require('node:assert/strict')
const test = require('node:test')
const { open } = require('./helpers/desktop_exam_page')

const POLL = 4.5
const before = options => open({ running: false, ...options })
const shows = (page, id) => page.elements[id] ? !page.elements[id].hidden : false

function assertStopped(page) {
  assert.equal(page.elements.reason.textContent, '老师已暂停本场模考')
  assert.equal(page.elements.help.textContent, '听力已交卷，阅读还没有开始计时。请联系老师，恢复后这里会自动继续。')
  assert.deepEqual([shows(page, 'blocked'), shows(page, 'leave'), shows(page, 'intro')], [true, true, false])
}

async function assertGoesOn(page) {
  page.stopped = false
  assert.equal(page.loads, 0)
  await page.pass(POLL)
  assert.equal(page.loads, 1, 'the page of the section')
  const sent = page.requests.length
  await page.pass(2 * POLL)
  assert.deepEqual([page.loads, page.requests.length], [1, sent], 'once')
}

test('a page which is opened while the exam is stopped waits, and goes on', async () => {
  for (const watch of [true, false]) {
    const page = before({ stopped: true, watch })
    await page.pass(5 * POLL)
    assertStopped(page)
    assert.ok(page.requests.every(one => one.action === 'event' && one.body.type === 'heartbeat'))
    assert.ok(page.requests.length >= 4 && page.requests.length <= 6, `${page.requests.length} questions`)
    await assertGoesOn(page)
  }
})

test('the teacher stops the exam while the student reads the rules', async () => {
  const page = before({ watch: true })
  await page.pass(POLL)
  assert.deepEqual([shows(page, 'intro'), shows(page, 'blocked'), shows(page, 'leave')], [true, false, false])
  page.stopped = true
  await page.pass(POLL)
  assertStopped(page)
  await assertGoesOn(page)
})

test('a page which asks nobody learns of it from its buttons', async () => {
  for (const button of ['prepare', 'start']) {
    const page = before()
    await page.pass(POLL)
    page.elements.pledge.checked = true
    if (button === 'start') {
      page.elements.prepare.onclick()
      await page.pass(1)
      assert.ok(shows(page, 'start'))
    }
    page.stopped = true
    page.elements[button].onclick()
    await page.pass(1)
    assertStopped(page)
    await assertGoesOn(page)
  }
})

test('without a connection the page still says why it waits', async () => {
  const page = before({ stopped: true })
  await page.pass(1)
  page.hold = () => true
  await page.pass(POLL)
  page.requests.at(-1).fail()
  await page.pass(1)
  assertStopped(page)
  assert.match(page.notice(), /连接中断/)
  page.hold = () => false
  await page.pass(POLL)
  assertStopped(page)
  assert.equal(page.notice(), '连接已恢复。')
  await assertGoesOn(page)
})

test('a page of an exam which is open asks only when it has to', async () => {
  const page = before()
  await page.pass(2 * POLL)
  assert.deepEqual([page.requests.length, shows(page, 'intro')], [0, true])
})
