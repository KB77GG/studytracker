// Mini-program QR login, client side, against a fake transport (no network, no real WeChat).
// The real utils/request.js runs; only wx.request, wx.scanCode and navigation are stand-ins.
const assert = require('node:assert/strict')
const test = require('node:test')

const web = require('../static/js/practice_qr_login.js')

const NONCE = 'Q'.repeat(16) + 'w'.repeat(16)
const CODE = 'sp-qr-login:1:' + NONCE
const app = { globalData: { baseUrl: 'https://fake.invalid/api', token: 'synthetic-token', guestMode: false } }
const calls = { request: [], scan: 0, back: 0, relaunch: [] }
let reply = () => ({ statusCode: 200, data: { ok: true } })
let scanResult = { result: CODE }
const pages = {}
let loading = ''

global.getApp = () => app
global.Page = definition => { pages[loading] = definition }
global.wx = {
    getStorageSync: () => '',
    removeStorageSync: () => {},
    showToast: () => {},
    showModal: () => {},
    navigateTo: () => {},
    navigateBack: options => { calls.back += 1; if (options && options.fail) options.fail() },
    reLaunch: options => { calls.relaunch.push(options.url) },
    scanCode: options => {
        calls.scan += 1
        if (scanResult.fail) options.fail(scanResult.fail)
        else options.success(scanResult)
    },
    request: options => {
        calls.request.push(options)
        const answer = reply(options)
        if (answer === 'offline') options.fail({ errMsg: 'request:fail' })
        else options.success(answer)
    }
}

function load(name, path) {
    loading = name
    require(path)
    return pages[name]
}

const confirmPage = load('confirm', '../miniprogram/pages/student/qr-login/index.js')

function makePage(definition) {
    const page = Object.assign({}, definition)
    page.data = JSON.parse(JSON.stringify(definition.data))
    page.setData = function setData(patch) { Object.assign(this.data, patch) }
    return page
}

function reset() {
    calls.request.length = 0
    calls.relaunch.length = 0
    calls.scan = 0
    calls.back = 0
    app.globalData.guestMode = false
    scanResult = { result: CODE }
    reply = () => ({ statusCode: 200, data: { ok: true } })
}

const settle = () => new Promise(resolve => setImmediate(resolve))

test('web helpers: 2 s polling, capped backoff, local targets only', () => {
    assert.equal(web.nextDelay(2000, false), 2000)
    assert.equal(web.nextDelay(2000, true), 4000)
    assert.equal(web.nextDelay(8000, true), 15000)
    assert.equal(web.nextDelay(15000, true), 15000)
    assert.equal(web.modulesPath(['10', '01']), 'M0 0h1v1h-1zM1 1h1v1h-1z')
    assert.equal(web.localTarget('/practice', '/x'), '/practice')
    assert.equal(web.localTarget('/student/today?d=1', '/x'), '/student/today?d=1')
    for (const bad of ['//evil.example', 'https://evil.example', '/\\evil', 'javascript:alert(1)', '', null]) {
        assert.equal(web.localTarget(bad, '/practice'), '/practice', String(bad))
    }
})

test('web status text: only a cancel on the phone blames the phone', () => {
    assert.match(web.message('cancelled', 'phone'), /已在手机上取消/)
    for (const endedBy of ['server', 'browser', null, undefined, 'unknown']) {
        const text = web.message('cancelled', endedBy)
        assert.match(text, /失效/)
        assert.match(text, /刷新二维码/)
        assert.doesNotMatch(text, /手机|取消/)
    }
    assert.equal(web.message('expired'), web.MESSAGES.expired)
})

test('scan, show the short code and confirm through the Bearer request wrapper', async () => {
    reset()
    reply = options => options.url.endsWith('/scan')
        ? { statusCode: 200, data: { ok: true, state: 'scanned', short_code: 'ACEF', account: '扫***a', expires_in: 120 } }
        : { statusCode: 200, data: { ok: true, state: 'confirmed' } }
    const page = makePage(confirmPage)
    page.onLoad()
    await settle()
    assert.equal(calls.scan, 1)
    assert.equal(page.data.phase, 'confirm')
    assert.equal(page.data.shortCode, 'ACEF')
    assert.equal(page.data.account, '扫***a')
    const [scan] = calls.request
    assert.equal(scan.url, 'https://fake.invalid/api/practice/qr-login/scan')
    assert.equal(scan.method, 'POST')
    assert.deepEqual(scan.data, { code: CODE })
    assert.equal(scan.header.Authorization, 'Bearer synthetic-token')
    // The code never enters page data (and so never a screenshot of data, a URL or storage).
    assert.ok(!JSON.stringify(page.data).includes(NONCE))
    assert.ok(!scan.url.includes(NONCE))

    await page.confirm()
    assert.equal(calls.request[1].url, 'https://fake.invalid/api/practice/qr-login/confirm')
    assert.deepEqual(calls.request[1].data, { code: CODE })
    assert.equal(page.data.phase, 'done')
    page.onUnload()
    assert.equal(calls.request.length, 2, 'a confirmed request is not cancelled on leaving')
})

test('the phone says what it signs in: the website, or the desktop app', async () => {
    const wxml = require('node:fs').readFileSync(
        require('node:path').join(__dirname, '../miniprogram/pages/student/qr-login/index.wxml'), 'utf8')
    assert.ok(wxml.includes('确认在这台电脑登录{{place}}</text>'))
    for (const [client, place, done] of [
        [undefined, '刷题网页', '已确认。请回到电脑，网页会自动进入你的练习。'],
        ['desktop', '桌面端', '已确认。请回到电脑，桌面端会自动进入你的学习桌。'],
        ['other', '刷题网页', '已确认。请回到电脑，网页会自动进入你的练习。']
    ]) {
        const page = await confirmScreen({ client })
        assert.equal(page.data.place, place)
        reply = () => ({ statusCode: 200, data: { ok: true, state: 'confirmed' } })
        await page.confirm()
        assert.equal(page.data.message, done)
        page.onUnload()
    }
})

test('only scanning never confirms; leaving the confirm screen cancels', async () => {
    reset()
    reply = () => ({ statusCode: 200, data: { ok: true, short_code: 'ACEF', account: 'x', expires_in: 120 } })
    const page = makePage(confirmPage)
    page.onLoad()
    await settle()
    assert.deepEqual(calls.request.map(c => c.url.split('/').pop()), ['scan'])
    page.onUnload()
    assert.deepEqual(calls.request.map(c => c.url.split('/').pop()), ['scan', 'cancel'])
})

test('anything but a practice login code is refused without a request or navigation', async () => {
    for (const result of ['https://evil.example/login', 'sp-qr-login:1:short', CODE + '\n', '', undefined]) {
        reset()
        scanResult = { result }
        const page = makePage(confirmPage)
        page.onLoad()
        await settle()
        assert.equal(page.data.phase, 'error', String(result))
        assert.equal(calls.request.length, 0)
        assert.deepEqual(calls.relaunch, [])
    }
})

test('server refusals, cancel, offline confirm and closing the scanner have a way back', async () => {
    reset()
    reply = () => ({ statusCode: 403, data: { ok: false, error: 'not_allowed', message: '当前账号不能用于扫码登录网页' } })
    let page = makePage(confirmPage)
    page.onLoad()
    await settle()
    assert.equal(page.data.phase, 'error')
    assert.equal(page.data.message, '当前账号不能用于扫码登录网页')

    reset()
    scanResult = { fail: { errMsg: 'scanCode:fail cancel' } }
    page = makePage(confirmPage)
    page.onLoad()
    assert.equal(calls.back, 1)
    assert.deepEqual(calls.relaunch, ['/pages/student/home/index'])

    reset()
    reply = () => ({ statusCode: 200, data: { ok: true, short_code: 'ACEF', account: 'x', expires_in: 120 } })
    page = makePage(confirmPage)
    page.onLoad()
    await settle()
    reply = () => 'offline'
    await page.confirm()
    assert.equal(page.data.phase, 'confirm', 'an unknown outcome keeps the choice open')
    assert.match(page.data.message, /网络/)
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    await page.cancel()
    assert.equal(page.data.phase, 'cancelled')
    assert.equal(calls.request.at(-1).url.split('/').pop(), 'cancel')
    page.onUnload()

    reset()
    reply = () => ({ statusCode: 401, data: {} })
    page = makePage(confirmPage)
    page.onLoad()
    await settle()
    assert.deepEqual(calls.relaunch, ['/pages/index/index'], 'an expired mini-program login goes back to sign in')
})

test('demo mode cannot approve a login', () => {
    reset()
    app.globalData.guestMode = true
    const page = makePage(confirmPage)
    page.onLoad()
    assert.equal(calls.scan, 0)
    assert.equal(page.data.phase, 'error')
})

test('the code expires on the phone with the countdown', async () => {
    reset()
    reply = () => ({ statusCode: 200, data: { ok: true, short_code: 'ACEF', account: 'x', expires_in: 1 } })
    const realSet = global.setInterval
    let tick = null
    global.setInterval = fn => { tick = fn; return 1 }
    try {
        const page = makePage(confirmPage)
        page.onLoad()
        await settle()
        tick()
        assert.equal(page.data.phase, 'error')
        assert.match(page.data.message, /过期/)
        await page.confirm()
        assert.deepEqual(calls.request.map(c => c.url.split('/').pop()), ['scan'])
    } finally {
        global.setInterval = realSet
    }
})

test('home entry follows the existing response and hides for old backends and guests', async () => {
    const home = load('home', '../miniprogram/pages/student/home/index.js')
    for (const [payload, expected] of [
        [{ ok: true, tasks: [], practice_qr_login: true }, true],
        [{ ok: true, tasks: [] }, false],
        [{ ok: true, tasks: [], practice_qr_login: 'yes' }, false]
    ]) {
        reset()
        reply = () => ({ statusCode: 200, data: payload })
        const page = makePage(home)
        page.data.currentDate = '2026-12-17'
        await page.fetchTasks()
        assert.equal(page.data.practiceQrLogin, expected, JSON.stringify(payload))
        assert.equal(calls.request.length, 1, 'no extra request for the entry')
    }
    reset()
    const guest = makePage(home)
    guest.data.isGuest = true
    await guest.fetchTasks()
    assert.equal(guest.data.practiceQrLogin, false)
    assert.equal(calls.request.length, 0)
})

// W4.1-5: the phone reports what the server says happened to the request, never more.
function confirmScreen(extra) {
    reset()
    reply = () => ({ statusCode: 200, data: Object.assign({ ok: true, short_code: 'ACEF', account: 'x', expires_in: 120 }, extra || {}) })
    const page = makePage(confirmPage)
    page.onLoad()
    return settle().then(() => page)
}
const lastAction = () => calls.request.at(-1).url.split('/').pop()

test('cancel says cancelled only after the server confirms it', async () => {
    let page = await confirmScreen()
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    await page.cancel()
    assert.equal(page.data.phase, 'cancelled')
    assert.match(page.data.message, /不会登录/)
    page.onUnload()
    assert.equal(lastAction(), 'cancel')
    assert.equal(calls.request.filter(c => c.url.endsWith('/cancel')).length, 1, 'no second cancel on leaving')

    // The confirm answer was lost, the computer finished signing in, then cancel says used.
    page = await confirmScreen()
    reply = () => 'offline'
    await page.confirm()
    assert.equal(page.data.phase, 'confirm')
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'used' } })
    await page.cancel()
    assert.equal(page.data.phase, 'used')
    assert.doesNotMatch(page.data.message, /不会登录/)
    assert.match(page.data.message, /退出登录/)
    page.onUnload()

    // Expired at the server: nothing can sign in with it, and the page says so plainly.
    page = await confirmScreen()
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'expired' } })
    await page.cancel()
    assert.equal(page.data.phase, 'error')
    assert.match(page.data.message, /过期/)
    page.onUnload()
})

test('an unknown cancel outcome asks to check again and can be retried', async () => {
    for (const failure of ['offline', { statusCode: 500, data: {} }, { statusCode: 403, data: { ok: false, error: 'not_allowed', message: 'x' } }, { statusCode: 200, data: { ok: true } }]) {
        const page = await confirmScreen()
        reply = () => failure
        await page.cancel()
        assert.equal(page.data.phase, 'unknown', JSON.stringify(failure))
        assert.doesNotMatch(page.data.message, /不会登录/)
        assert.match(page.data.message, /电脑/)
        // The code is kept for a retry, and leaving the page tries once more.
        reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
        const before = calls.request.length
        page.onUnload()
        assert.equal(calls.request.length, before + 1)
        assert.equal(lastAction(), 'cancel')
    }
    const page = await confirmScreen()
    reply = () => 'offline'
    await page.cancel()
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    await page.retryCancel()
    assert.equal(page.data.phase, 'cancelled')
    page.onUnload()
})

test('a double tap sends one cancel, and leaving mid-cancel sends no other', async () => {
    const page = await confirmScreen()
    let release
    reply = options => (options.url.endsWith('/cancel') ? 'hold' : { statusCode: 200, data: { ok: true } })
    const realRequest = global.wx.request
    global.wx.request = options => {
        calls.request.push(options)
        release = () => options.success({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    }
    try {
        const first = page.cancel()
        const second = page.cancel()
        assert.equal(calls.request.filter(c => c.url.endsWith('/cancel')).length, 1)
        page.onUnload()
        assert.equal(calls.request.filter(c => c.url.endsWith('/cancel')).length, 1)
        release()
        await Promise.all([first, second])
    } finally {
        global.wx.request = realRequest
    }
})

test('expiry after a lost confirm does not claim the computer stayed signed out', async () => {
    const realSet = global.setInterval
    let tick = null
    global.setInterval = fn => { tick = fn; return 1 }
    try {
        const page = await confirmScreen({ expires_in: 1 })
        reply = () => 'offline'
        await page.confirm()
        tick()
        assert.equal(page.data.phase, 'unknown')
        assert.match(page.data.message, /电脑/)
        // Retrying asks the server, which knows whether the computer signed in.
        reply = () => ({ statusCode: 200, data: { ok: true, state: 'used' } })
        await page.retryCancel()
        assert.equal(page.data.phase, 'used')
        page.onUnload()
    } finally {
        global.setInterval = realSet
    }
})

// W4.2-4: the countdown can end while the confirm request is still on its way. The page
// waits for that answer instead of declaring the code expired, so nothing is left dead.
async function expiresWhileConfirming(answer) {
    const realSet = global.setInterval, realRequest = global.wx.request
    let tick = null, held = null
    global.setInterval = fn => { tick = fn; return 1 }
    try {
        const page = await confirmScreen({ expires_in: 1 })
        global.wx.request = options => { calls.request.push(options); held = options }
        const pending = page.confirm()
        tick()
        assert.equal(page.data.phase, 'busy', 'still waiting for the confirm answer')
        global.wx.request = realRequest
        if (answer === 'offline') held.fail({ errMsg: 'request:fail' })
        else held.success(answer)
        await pending
        return page
    } finally {
        global.wx.request = realRequest
        global.setInterval = realSet
    }
}

test('expiry while confirming, then a lost answer: the result is unknown and retry asks', async () => {
    for (const [server, phase] of [['used', 'used'], ['cancelled', 'cancelled'], ['expired', 'error']]) {
        const page = await expiresWhileConfirming('offline')
        assert.equal(page.data.phase, 'unknown')
        assert.match(page.data.message, /暂时无法确认登录结果/)
        assert.doesNotMatch(page.data.message, /不会登录/)
        reply = () => ({ statusCode: 200, data: { ok: true, state: server } })
        const before = calls.request.length
        await page.retryCancel()
        assert.equal(calls.request.length, before + 1, 'retry sends a request')
        assert.equal(lastAction(), 'cancel')
        assert.equal(page.data.phase, phase, server)
        page.onUnload()
    }
    // Leaving instead of retrying still sends one cancel.
    const page = await expiresWhileConfirming('offline')
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    const before = calls.request.length
    page.onUnload()
    assert.equal(calls.request.length, before + 1)
    assert.equal(lastAction(), 'cancel')
})

test('expiry while confirming, then an answer: the answer decides', async () => {
    let page = await expiresWhileConfirming({ statusCode: 200, data: { ok: true, state: 'confirmed' } })
    assert.equal(page.data.phase, 'done')
    page.onUnload()
    assert.notEqual(lastAction(), 'cancel', 'a confirmed login is not cancelled on leaving')

    page = await expiresWhileConfirming({ statusCode: 410, data: { ok: false, error: 'expired', message: '二维码已过期，请在电脑上刷新二维码' } })
    assert.equal(page.data.phase, 'error')
    assert.match(page.data.message, /过期/)
    const before = calls.request.length
    await page.confirm()
    await page.retryCancel()
    page.onUnload()
    assert.equal(calls.request.length, before, 'nothing left to send for a refused code')
})

test('the warning about forwarded codes sits above the confirm button', () => {
    const fs = require('node:fs')
    const path = require('node:path')
    const wxml = fs.readFileSync(path.join(__dirname, '../miniprogram/pages/student/qr-login/index.wxml'), 'utf8')
    const warning = wxml.indexOf('只确认你正在操作的电脑。不要扫描别人发来的登录码。')
    assert.ok(warning > 0)
    assert.ok(warning < wxml.indexOf('bindtap="confirm"'))
})

// W4.3-4: only the server's own answer is definite. A lost or gateway-cut confirm, a 5xx
// or an answer without a state keeps the code and a way to check; "used" names no account.
const USED_TEXT = '此二维码已用于登录，请核对电脑'
const unsure = [
    { statusCode: 504, data: {} },
    { statusCode: 502, data: '<html>Bad Gateway</html>' },
    { statusCode: 500, data: { ok: false, error: 'server_error', message: '服务器错误' } },
    { statusCode: 200, data: { ok: true } },
    { statusCode: 200, data: { ok: true, state: 'pending' } },
    { statusCode: 200, data: 'not json' }
]

test('a second confirm after a lost answer is told the code was already used', async () => {
    const page = await confirmScreen()
    reply = () => 'offline'
    await page.confirm()
    assert.equal(page.data.phase, 'confirm')
    reply = () => ({ statusCode: 410, data: { ok: false, error: 'used', message: '二维码已经用过' } })
    const before = calls.request.length
    await page.confirm()
    assert.equal(calls.request.length, before + 1)
    assert.equal(page.data.phase, 'used')
    assert.ok(page.data.message.includes(USED_TEXT), page.data.message)
    assert.match(page.data.message, /退出登录/)
    assert.doesNotMatch(page.data.message, /不会登录|没有登录|你的账号|学生 x/)
    // The code is spent: leaving sends nothing more.
    const sent = calls.request.length
    page.onUnload()
    assert.equal(calls.request.length, sent)
})

test('a used answer to cancel says the same, without naming an account', async () => {
    const page = await confirmScreen()
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'used' } })
    await page.cancel()
    assert.equal(page.data.phase, 'used')
    assert.ok(page.data.message.includes(USED_TEXT), page.data.message)
    assert.match(page.data.message, /退出登录/)
    assert.doesNotMatch(page.data.message, /不会登录|你的账号/)
    page.onUnload()
})

test('a gateway timeout, 5xx or incomplete confirm answer stays uncertain and checkable', async () => {
    for (const answer of unsure) {
        for (const server of ['used', 'cancelled']) {
            const page = await confirmScreen()
            reply = () => answer
            await page.confirm()
            const label = JSON.stringify(answer) + ' then ' + server
            assert.equal(page.data.phase, 'unknown', label)
            assert.equal(page.code, CODE, 'the code is kept: ' + label)
            assert.match(page.data.message, /没能确认登录结果/, label)
            assert.doesNotMatch(page.data.message, /不会登录|已确认|已取消/, label)
            assert.equal(page.data.canReconfirm, true, label)
            reply = () => ({ statusCode: 200, data: { ok: true, state: server } })
            const before = calls.request.length
            await page.retryCancel()
            assert.equal(calls.request.length, before + 1, label)
            assert.equal(lastAction(), 'cancel')
            assert.equal(page.data.phase, server, label)
            page.onUnload()
        }
    }
})

test('after an uncertain confirm, confirming again asks the server and its answer decides', async () => {
    for (const [answer, phase] of [
        [{ statusCode: 200, data: { ok: true, state: 'confirmed' } }, 'done'],
        [{ statusCode: 410, data: { ok: false, error: 'used', message: 'x' } }, 'used'],
        [{ statusCode: 410, data: { ok: false, error: 'cancelled', message: '电脑已取消这次登录' } }, 'error'],
        [{ statusCode: 504, data: {} }, 'unknown']
    ]) {
        const page = await confirmScreen()
        reply = () => ({ statusCode: 504, data: {} })
        await page.confirm()
        reply = () => answer
        const before = calls.request.length
        await page.confirm()
        assert.equal(calls.request.length, before + 1, phase)
        assert.equal(lastAction(), 'confirm')
        assert.equal(page.data.phase, phase, JSON.stringify(answer))
        if (phase === 'done') {
            page.onUnload()
            assert.equal(lastAction(), 'confirm', 'a confirmed login is not cancelled on leaving')
        } else {
            page.onUnload()
        }
    }
})

test('leaving an uncertain confirm sends one cancel', async () => {
    const page = await confirmScreen()
    reply = () => ({ statusCode: 504, data: {} })
    await page.confirm()
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    const before = calls.request.length
    page.onUnload()
    assert.equal(calls.request.length, before + 1)
    assert.equal(lastAction(), 'cancel')
})

test('an uncertain confirm that then expires only asks, and never confirms again', async () => {
    const realSet = global.setInterval
    let tick = null
    global.setInterval = fn => { tick = fn; return 1 }
    try {
        const page = await confirmScreen({ expires_in: 2 })
        reply = () => ({ statusCode: 504, data: {} })
        await page.confirm()
        assert.equal(page.data.phase, 'unknown')
        tick()
        assert.equal(page.data.phase, 'unknown', 'one second left: still uncertain')
        tick()
        assert.equal(page.data.phase, 'unknown')
        assert.match(page.data.message, /暂时无法确认登录结果/)
        assert.equal(page.data.canReconfirm, false)
        assert.equal(page.code, CODE)
        const before = calls.request.length
        await page.confirm()
        assert.equal(calls.request.length, before, 'no confirm after expiry')
        reply = () => ({ statusCode: 200, data: { ok: true, state: 'used' } })
        await page.retryCancel()
        assert.equal(page.data.phase, 'used')
        page.onUnload()
    } finally {
        global.setInterval = realSet
    }
})

test('expiry while confirming, then a gateway timeout: still uncertain, retry asks', async () => {
    const page = await expiresWhileConfirming({ statusCode: 504, data: {} })
    assert.equal(page.data.phase, 'unknown')
    assert.match(page.data.message, /暂时无法确认登录结果/)
    assert.equal(page.data.canReconfirm, false)
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
    await page.retryCancel()
    assert.equal(page.data.phase, 'cancelled')
    page.onUnload()
})

test('a rate-limited confirm was not processed: the confirm screen stays with its code', async () => {
    const page = await confirmScreen()
    reply = () => ({ statusCode: 429, data: { ok: false, error: 'rate_limited', message: '操作太频繁，请稍后再试' } })
    await page.confirm()
    assert.equal(page.data.phase, 'confirm')
    assert.match(page.data.message, /频繁/)
    assert.equal(page.code, CODE)
    reply = () => ({ statusCode: 200, data: { ok: true, state: 'confirmed' } })
    await page.confirm()
    assert.equal(page.data.phase, 'done')
    page.onUnload()
})

test('definite refusals end the request without a retry', async () => {
    for (const [status, error] of [[410, 'expired'], [410, 'cancelled'], [403, 'not_allowed'], [404, 'disabled'], [409, 'invalid_state'], [401, 'unauthorized']]) {
        const page = await confirmScreen()
        reply = () => ({ statusCode: status, data: { ok: false, error, message: '没有登录：' + error } })
        await page.confirm()
        assert.equal(page.data.phase, 'error', error)
        assert.equal(page.code, '', error)
        const before = calls.request.length
        await page.retryCancel()
        page.onUnload()
        assert.equal(calls.request.length, before, 'nothing left to send: ' + error)
    }
})

test('the re-confirm button shows the short code and the forwarded-code warning', () => {
    const fs = require('node:fs')
    const path = require('node:path')
    const wxml = fs.readFileSync(path.join(__dirname, '../miniprogram/pages/student/qr-login/index.wxml'), 'utf8')
    const card = wxml.slice(wxml.indexOf("phase === 'used' || phase === 'unknown'"))
    const again = card.indexOf('重新确认')
    assert.ok(again > 0, 'a way to confirm again while uncertain')
    const head = card.slice(0, again)
    assert.match(head, /canReconfirm/)
    assert.ok(head.includes('{{shortCode}}'))
    assert.ok(head.includes('只确认你正在操作的电脑。不要扫描别人发来的登录码。'))
    assert.ok(card.indexOf('重试取消') > 0)
})

test('rescan reports used and incomplete or contradictory scans cannot confirm', async () => {
    for (const [statusCode, data, phase] of [
        [410, { ok: false, error: 'used', message: '没有登录' }, 'used'],
        [200, { ok: true, account: 'x', expires_in: 90 }, 'error'],
        [200, { ok: true, account: 'x', short_code: 'ACEF' }, 'error'],
        [200, { ok: true, short_code: 'ACEF', expires_in: 90 }, 'error'],
        [504, { ok: true, account: 'x', short_code: 'ACEF', expires_in: 90 }, 'error']
    ]) {
        reset()
        reply = () => ({ statusCode, data })
        const page = makePage(confirmPage)
        page.onLoad()
        await settle()
        try {
            assert.equal(page.data.phase, phase)
            assert.doesNotMatch(page.data.message, /没有登录/)
            assert.equal(page.code, '')
        } finally { page.onUnload() }
    }
})

test('denial after ambiguous confirmation cannot prove the desktop stayed logged out', async () => {
    for (const [statusCode, error] of [[403, 'not_allowed'], [404, 'disabled'], [410, 'expired']]) {
        const page = await confirmScreen()
        try {
            reply = () => ({ statusCode: 504, data: {} })
            await page.confirm()
            reply = () => ({ statusCode, data: { ok: false, error, message: '没有登录' } })
            await page.confirm()
            assert.equal(page.data.phase, 'unknown')
            assert.doesNotMatch(page.data.message, /没有登录|不会登录/)
            assert.equal(page.code, CODE)
            reply = () => ({ statusCode: 200, data: { ok: true, state: 'used' } })
            await page.retryCancel()
            assert.equal(page.data.phase, 'used')
        } finally { page.onUnload() }
    }
})

test('gateway error with a success body cannot establish confirm or cancel', async () => {
    for (const action of ['confirm', 'cancel']) {
        const page = await confirmScreen()
        try {
            reply = () => ({ statusCode: 504, data: { ok: true, state: action === 'confirm' ? 'confirmed' : 'cancelled' } })
            await page[action]()
            assert.equal(page.data.phase, 'unknown')
            assert.equal(page.code, CODE)
        } finally { page.onUnload() }
    }
})

test('a late scan response after unload cannot revive a code or timer', async () => {
    reset()
    const transport = wx.request
    const page = makePage(confirmPage)
    let pending
    wx.request = options => { pending = options }
    try {
        page.onLoad()
        page.onUnload()
        pending.success({ statusCode: 200, data: { ok: true, short_code: 'ACEF', account: 'x', expires_in: 90 } })
        await settle()
        assert.equal(page.code, '')
        assert.ok(!page.clock)
        assert.notEqual(page.data.phase, 'confirm')
    } finally { wx.request = transport; page.stopClock() }
})

test('a late confirm cannot replace a completed cancellation', async () => {
    const page = await confirmScreen()
    const transport = wx.request
    const pending = []
    wx.request = options => pending.push(options)
    try {
        const first = page.confirm()
        const second = page.cancel()
        pending[1].success({ statusCode: 200, data: { ok: true, state: 'cancelled' } })
        await second
        assert.equal(page.data.phase, 'cancelled')
        pending[0].success({ statusCode: 200, data: { ok: true, state: 'confirmed' } })
        await first
        assert.equal(page.data.phase, 'cancelled')
    } finally { wx.request = transport; page.onUnload() }
})
