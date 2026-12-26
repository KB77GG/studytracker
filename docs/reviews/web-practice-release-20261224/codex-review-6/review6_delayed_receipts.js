'use strict'

// Run at the root of an isolated 2f389aa2 export. Uses the actual page scripts,
// synthetic clocks and answers. Only the first two *responses* are delayed.
// The server receives both requests. All later traffic has the usual latency.
const assert = require('node:assert/strict')
const test = require('node:test')
const web = require('./tests/helpers/exam_page')

for (const kind of ['listening', 'reading', 'desktop']) {
  test(kind + ' sends a later edit while two identical drafts await receipts', async () => {
    const app = kind === 'desktop'
    const page = app ? require('./tests/helpers/desktop_exam_page').open() : web.open(kind, { left: 60 })
    await page.pass(55)
    const delayed = []
    page.hold = (request) => {
      if ((app ? request.action === 'save' : request.method === 'PUT') && delayed.length < 2) {
        const receive = request.reply
        request.reply = (...args) => delayed.push(() => receive(...args))
      }
      return false
    }
    page.edit(1, 'NOT GIVEN')
    await page.pass(2)
    assert.equal(page.left(), 3000)
    page.edit(1, 'TRUE')
    await page.pass(4)
    for (const deliver of delayed) deliver()
    await page.settled()
    const reached = page
      .saves()
      .filter((r) => r.left > 0)
      .map((r) => [r.left, r.body.answers[1]])
    const recorded = app ? page.kept : page.handedIn
    assert.equal(recorded[1], 'TRUE', JSON.stringify({ reached, recorded: recorded[1] }))
  })
}
