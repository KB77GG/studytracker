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

// Files which have changed since browsers first kept them: [version, SHA-256]. A page names the
// version which it was made for. Once such a file has changed again, give it a new one on every
// page, and note both here. (js/practice_vocabulary_*.js wait for the first opening of their page.)
const FILES = {
  'js/practice_delivery.js': ['20270101-1', '4269919e30dbf0091b5a305876c61183d48a1854bacfc3179766c7d0c07ce8a2'],
  'js/desktop_words.js': ['20261231-1', 'eb53e6c353b5b51ef8f35ce0386f515b6b87a64195cdd4d731ca883f6357cfb8'],
  'css/practice_shell.css': ['20261226-3', '2c36a2f52afe5c7f099bae00bd586920b7d8aaaf36f106772a6bb93fdb9d0d28'],
  'js/listening_intensive.js': ['20261226-3', '64eeba764e12f573ca2f94dc65d315e8eb93c85d2f90adcc198f9827f5a0b66c'],
  'js/mock_sprint_picker.js': ['20261226-3', 'f103240f34b60be4fdd2b1dcc5af9381178256886821073082605d52ae853e33'],
  'js/practice_motion.js': ['20261226-3', '2692b6732f85597d32811cbaef095acdf68624166c60270e4d4c8aa1d43639ad'],
  'js/practice_redo.js': ['20261226-3', '93da35940c81e8f17220c20290f05df7d95509bb013005083bec7cc3f491c2d2'],
  'js/practice_renderers.js': ['20261226-3', '04b2a7d130bac3a0097b473da4031fcc36437f437dcc0cba2030b765a425620b'],
  'js/practice_shell.js': ['20261231-1', '1a0836d78397b6417745d6f04c2b65227c775aeab8b2bf79ded904514140c189'],
  'js/reading_study.js': ['20261226-3', '91cf520c2b7e35008ff96efbf6572ade7334d145e351a926f34e329fb848539c'],
  'js/simulation_audio.js': ['20261226-3', 'fa560bb31c04da7cc2f6c192147d2c464d126adb5d57f33ae34e003af926d100']
}
// Only the desktop app shows this page. It has a cache of its own, and never had an older one.
const DESKTOP = ['practice/desktop_exam.html']
const pages = fs.readdirSync(path.join(__dirname, '../templates'), { recursive: true })
  .filter(page => page.endsWith('.html') && !DESKTOP.includes(page))

for (const [name, [version, sha256]] of Object.entries(FILES)) {
  test(`${name}: no page gets an older one than it was made for`, () => {
    const now = createHash('sha256').update(read(`static/${name}`)).digest('hex')
    assert.equal(now, sha256, `${name} has changed since version ${version}`)
    const older = pages.flatMap(page => {
      const source = read(`templates/${page}`), right = [`filename='${name}', v='${version}')`, `/static/${name}?v=${version}"`]
      return source.split(name).length - 1 === right.reduce((n, tag) => n + source.split(tag).length - 1, 0) ? [] : [page]
    })
    assert.deepEqual(older, [])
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
