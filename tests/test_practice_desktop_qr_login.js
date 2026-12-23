// The QR sign-in on the entrance of the desktop app, and what stays as it was on the website.
// The real script runs against a small stand-in for the page; the server is a list of replies.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const test = require('node:test')
const {runInNewContext} = require('node:vm')

const source = readFileSync(require.resolve('../static/js/practice_qr_login.js'), 'utf8')
const HOME = '/practice/desktop/'
const CREATED = {ok: true, ticket: 7, next: HOME, qr: ['10', '01'], short_code: 'ACEF', expires_in: 120}

function element(attributes = {}) {
  const events = {}, classes = new Set()
  return {
    attributes, children: [], hidden: false, textContent: '',
    getAttribute: name => attributes[name] ?? null,
    setAttribute(name, value) { attributes[name] = value },
    appendChild(child) { this.children.push(child) },
    replaceChildren(...children) { this.children = children },
    addEventListener: (name, listener) => { events[name] = listener },
    click: () => events.click(),
    classList: {add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c),
      toggle: (c, on) => { on ? classes.add(c) : classes.delete(c) }}
  }
}

function page(attributes, replies) {
  const ids = Object.fromEntries(['Toggle', 'Panel', 'Code', 'Short', 'Timer', 'Status', 'Refresh', 'Back']
    .map(name => ['qrLogin' + name, element()]))
  ids.qrLogin = element(attributes)
  const calls = [], went = [], later = []
  const window = {
    document: {
      hidden: false, getElementById: id => ids[id], querySelector: () => element(),
      createElement: () => element(), createElementNS: () => element(),
      createTextNode: text => ({textContent: text}), addEventListener() {}
    },
    location: {assign: path => went.push(path)}, addEventListener() {},
    setTimeout: run => later.push(run), clearTimeout() {}, setInterval: () => 1, clearInterval() {},
    fetch: async (path, options) => {
      calls.push([options.method || 'GET', path.replace('/api/practice/qr-login', ''), JSON.parse(options.body || '{}')])
      const {status = 200, ...data} = replies.shift()
      return {ok: status < 400, status, json: async () => data}
    }
  }
  runInNewContext(source, {window, Date, Math, String, Error, JSON, encodeURIComponent})
  const settle = () => new Promise(resolve => setImmediate(resolve))
  return {
    ids, calls, went, later, settle,
    async open() { ids.qrLoginToggle.click(); await settle() },
    async poll() { later.pop()(); await settle(); await settle() },
    get said() { return ids.qrLoginStatus.textContent },
    get link() { return ids.qrLoginStatus.children.find(c => c.href)?.href }
  }
}
const desktop = replies => page({'data-csrf': 'c', 'data-next': HOME, 'data-logout': HOME + 'logout'}, replies)

test('a confirmed code signs in and opens the desk', async () => {
  const p = desktop([CREATED, {state: 'scanned'}, {state: 'confirmed'}, {ok: true, redirect: HOME}])
  assert.equal(p.ids.qrLogin.hidden, false)
  await p.open()
  await p.poll()
  assert.match(p.said, /确认登录/)
  assert.deepEqual(p.went, [])
  await p.poll()
  assert.deepEqual(p.went, [HOME])
  assert.deepEqual(p.calls, [['POST', '/create', {next: HOME}], ['GET', '/status?ticket=7', {}],
    ['GET', '/status?ticket=7', {}], ['POST', '/consume', {ticket: 7}]])
})

test('a closed channel leads to the entrance, which says why', async () => {
  for (const reason of ['desktop_paused', 'client_upgrade_required']) {
    const refused = {status: 403, ok: false, error: reason, message: 'x'}
    for (const replies of [[refused], [CREATED, {state: reason}], [CREATED, {state: 'confirmed'}, refused]]) {
      const p = desktop([...replies])
      await p.open()
      if (replies.length > 1) await p.poll()
      assert.deepEqual(p.went, [HOME], reason + replies.length)
      assert.equal(p.calls.length, replies.length)
      assert.equal(p.later.length, 0)
    }
  }
})

test('a sign-in by QR code which was switched off meanwhile leaves the account form', async () => {
  const p = desktop([CREATED, {status: 404}])
  await p.open()
  await p.poll()
  assert.match(p.said, /扫码登录已关闭，请改用账号密码登录/)
  assert.deepEqual(p.went, [])
  assert.equal(p.later.length, 0)
})

test('a computer which is signed in already is offered the sign-out of its own channel', async () => {
  const busy = () => [{status: 409, ok: false, error: 'signed_in', message: 'x'}]
  let p = desktop(busy())
  await p.open()
  assert.equal(p.link, HOME + 'logout')
  p = page({'data-csrf': 'c', 'data-next': '/practice'}, busy())
  await p.open()
  assert.equal(p.link, '/logout')
})
