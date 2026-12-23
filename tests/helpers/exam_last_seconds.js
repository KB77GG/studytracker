'use strict'

/* What a paper sends while a student changes the first answer five seconds before the end and then
   types until the time is up, for tests/test_mock_exam_last_seconds.py. ``node <this file> reading`` */

const { open } = require('./exam_page')

async function send(kind) {
  const page = open(kind, { left: 60 })
  await page.pass(0.1)
  page.edit(1, 'FALSE')
  await page.pass(page.left() / 1000 - 5)
  page.edit(1, 'TRUE')
  for (let i = 1; i <= 16; i += 1) {
    await page.pass(0.3)
    page.edit(2, 'learning matters'.slice(0, i))
  }
  await page.pass(2)
  return page.requests.filter(one => one.method !== 'GET').map(({ url, method, body, left }) => ({ url, method, body, left }))
}

send(process.argv[2]).then(requests => console.log(JSON.stringify(requests)))
