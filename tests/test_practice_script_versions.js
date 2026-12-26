'use strict'

/* A browser may still have an older script under the same address, and a page from before a release
   may get the newer one. */

const assert = require('node:assert/strict')
const { createHash } = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const { open } = require('./helpers/exam_page')

const read = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8')

// These pages need the newest script, so its address names a version. Once the script has changed,
// give it a new one in all of them, and note both here.
const SCRIPTS = {
  'js/practice_shell.js': {
    version: '20261226-3',
    sha256: 'febcab0552abeed5d34ccbd2001dc75977a1cb6d9a940b282c29f15094680ee0',
    pages: ['exam/writing', 'listening/player', 'listening/test_practice', 'reading/test_practice']
  }
}

for (const [name, { version, sha256, pages }] of Object.entries(SCRIPTS)) {
  test(`${name}: no page gets an older one than it was made for`, () => {
    const now = createHash('sha256').update(read(`static/${name}`)).digest('hex')
    assert.equal(now, sha256, `${name} has changed since version ${version}`)
    for (const page of pages) {
      const tags = [...read(`templates/${page}.html`).matchAll(/filename='([^']+)'([^)]*)\)/g)].filter(tag => tag[1] === name)
      assert.deepEqual(tags.map(tag => tag[2]), [`, v='${version}'`], page)
    }
  })
}

// How the pages sent their answers until 2026-12-26. A browser may show such a page again from its
// memory, and asks for the script then: whatever the version, it gets the present one.
const ORDERED = ['  ordered: Boolean(examContext)\n', '  ordered: Boolean(examContext && !practiceContext) // practice tasks take saves as they come\n']
const BEFORE = {
  listening: [ORDERED, [`  if (!await serverDraft.read(reason)) return false;
  if (document.getElementById('examFinishBtn')?.disabled) return null; // handing in sends them all
  return serverDraft.save(reason, signal);
`, `  try {
    if (!await serverDraft.read()) return false;
    if (document.getElementById('examFinishBtn')?.disabled) return null; // handing in sends them all
    const snapshot = answerSnapshot();
    const number = serverDraft.number();
    const response = await fetch(persistenceContext.draft_url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      keepalive: reason === 'pagehide' || reason === 'visibilitychange',
      signal,
      body: JSON.stringify({ answers: snapshot, ...number })
    });
    const data = await response.json();
    if (data.submitted && data.next_url) {
      window.location.replace(data.next_url);
      return null;
    }
    if (!response.ok || !data.ok) return false;
    serverDraft.sent(snapshot, number);
    return true;
  } catch (_error) {
    return false;
  }
`]],
  reading: [ORDERED, ['  if (!await serverDraft.read(reason)) return false;\n', '  if (!await serverDraft.read()) return false;\n'], [
    '  return serverDraft.save(reason, signal);\n', `  const sent = { ...answers };
  const number = serverDraft.number();
  try {
    const response = await fetch(persistenceContext.draft_url, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      keepalive: reason === "pagehide" || reason === "visibilitychange",
      signal,
      body: JSON.stringify({ answers: sent, ...number })
    });
    const data = await response.json();
    if (data.submitted && data.next_url) {
      window.location.replace(data.next_url);
      return null;
    }
    if (!response.ok || !data.ok) return false;
    serverDraft.sent(sent, number);
    return true;
  } catch (_error) {
    return false;
  }
`]]
}

for (const [kind, parts] of Object.entries(BEFORE)) {
  for (const task of [null, { task_type: 'question_type_practice' }]) {
    test(`${kind}${task ? ' practice' : ''}: a page from before the release goes on with the new script`, async () => {
      const template = text => parts.reduce((page, [now, before]) => {
        assert.equal(page.split(now).length, 2, now)
        return page.replace(now, () => before)
      }, text)
      const page = open(kind, { left: 60, kept: { 2: 'learning' }, task, template })
      const honest = () => {
        const { 1: first = '', 2: second = '' } = page.kept
        if (page.looksSaved()) assert.deepEqual([first, second], [page.answers()[1] || '', page.answers()[2]])
      }
      await page.pass(0.2, honest)
      assert.equal(page.answers()[2], 'learning', 'it has read the draft')
      page.edit(1, 'FALSE')
      await page.pass(2, honest)
      assert.deepEqual([page.kept, page.label()], [{ 1: 'FALSE', 2: 'learning' }, 'Saved'])
      // One gets no answer. In a practice task these pages sent one save after the other.
      let stuck
      page.hold = one => { if (one.method === 'PUT') stuck ||= one; return one === stuck }
      page.edit(1, 'NOT GIVEN')
      await page.pass(15, honest)
      page.edit(1, 'TRUE')
      if (task) stuck.reply()
      await page.pass(page.left() / 1000 - 0.5, honest)
      assert.deepEqual([page.kept, page.label()], [{ 1: 'TRUE', 2: 'learning' }, 'Saved'])
      stuck.reply()
      await page.settled()
      const sent = page.saves().map(one => one.body)
      assert.ok(sent.every((body, i) => body.browser === sent[0].browser && !body.page && (!i || body.save > sent[i - 1].save)))
      assert.equal(JSON.parse(page.store.get('exam:server'))[1], 'TRUE', 'what the server has had last')
      await page.pass(1)
      assert.deepEqual(page.handedIn, { 1: 'TRUE', 2: 'learning' })
    })
  }
}
