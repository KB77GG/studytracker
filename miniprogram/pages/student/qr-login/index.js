const { request } = require('../../../utils/request.js')

// 只接受刷题网页登录二维码：固定用途标记 + 一次性随机值，不会打开任何网址。
const CODE = /^sp-qr-login:1:[A-Za-z0-9_-]{32}$/
const HOME = '/pages/student/home/index'
// “已使用”只说明这个码已经被电脑用来登录，不说明是哪个账号，所以提示里不猜账号。
const USED = '此二维码已用于登录，请核对电脑。取消没有生效：如果电脑上不是你在操作，请立即在电脑上点「退出登录」，并告诉老师。'
const USED_ON_CONFIRM = '此二维码已用于登录，请核对电脑：如果电脑上不是你在操作，请立即在电脑上点「退出登录」，并告诉老师。'
const UNKNOWN = '没能确认是否已取消。请点「重试取消」，并看一眼电脑：如果电脑已经进入练习而不是你在操作，请在电脑上退出登录。'
const CONFIRM_UNKNOWN = '没能确认登录结果：确认可能已经送达。请看一眼电脑：已经进入练习就不用再操作；没有进入可点「重新确认」。不想登录请点「取消登录」。'
const EXPIRED_UNKNOWN = '二维码已过期，暂时无法确认登录结果：之前的确认可能已经送达。请点「重试取消」问清结果，并看一眼电脑：如果电脑已经进入练习而不是你在操作，请在电脑上退出登录。'
const BUSY = '操作太频繁，请稍等几秒再点。'

// request 对非 2xx 也会返回响应体。网关错误优先于响应体中的成功字段。
function successful(res) {
    return res && res.ok === true && !res.error &&
        (res.statusCode == null || (res.statusCode >= 200 && res.statusCode < 300))
}

function validScan(res) {
    return successful(res) && (res.state == null || ['scanned', 'confirmed'].includes(res.state)) &&
        typeof res.short_code === 'string' && /^[A-Z0-9]{4}$/.test(res.short_code) &&
        typeof res.account === 'string' && res.account.trim() &&
        Number.isInteger(res.expires_in) && res.expires_in > 0 && res.expires_in <= 120
}

// 确认请求的回答能证明什么。只有服务器自己的回答是确定的：断网、网关超时或 5xx、
// 缺少状态的回答，都可能掩盖一次已经送达的确认，只能当作“不确定”（W4.3-4）。
function confirmOutcome(res) {
    if (!res || typeof res !== 'object') return 'unknown'
    if (res.ok === true) return successful(res) && res.state === 'confirmed' ? 'confirmed' : 'unknown'
    const status = Number(res.statusCode || 0)
    if (status === 429) return 'busy'  // 服务器没有处理这次请求
    if (status === 410 && res.error === 'used') return 'used'
    if (status >= 400 && status < 500 && typeof res.error === 'string' && res.error) return 'refused'
    return 'unknown'
}

Page({
    data: {
        phase: 'scanning', // scanning | busy | confirm | done | cancelled | used | unknown | error
        shortCode: '',
        account: '',
        place: '刷题网页', // 确认后登录到哪里，由服务器说明；旧服务器只有刷题网页
        remaining: 0,
        message: '',
        canReconfirm: false // 确认结果不确定、码还有效时，可以再确认一次
    },

    onLoad() {
        // 扫码内容只保存在页面实例里：不进 data、页面地址或本地存储。
        this.code = ''
        if (getApp().globalData.guestMode) {
            this.fail('演示模式不能扫码登录网页，请先登录学生账号。')
            return
        }
        this.scan()
    },

    onUnload() {
        this.left = true
        this.stopClock()
        // 扫了但没有确认、或取消结果不明就离开：再发一次取消，电脑端会显示已取消。
        const open = this.data.phase === 'confirm' || this.data.phase === 'unknown'
        if (this.code && open && !this.cancelling) {
            request('/practice/qr-login/cancel', { method: 'POST', data: { code: this.code } }).catch(() => {})
        }
        this.code = ''
    },

    scan() {
        if (this.left) return
        const scan = this.scanId = (this.scanId || 0) + 1
        this.stopClock()
        this.code = ''
        this.confirmUnknown = false
        this.confirming = false
        this.expiredWhileConfirming = false
        this.setData({ phase: 'scanning', message: '', canReconfirm: false })
        wx.scanCode({
            onlyFromCamera: true,
            scanType: ['qrCode'],
            success: (res) => this.check(res && res.result, scan),
            fail: (err) => {
                if (this.left || scan !== this.scanId) return
                if (err && /cancel/.test(err.errMsg || '')) {
                    this.goBack()
                    return
                }
                this.fail('没有识别到二维码，请重试。')
            }
        })
    },

    async check(text, scan = this.scanId) {
        if (this.left || scan !== this.scanId) return
        if (!CODE.test(String(text || ''))) {
            this.fail('这不是刷题网页的登录二维码。请在电脑登录页选择「小程序扫码登录」后再扫。')
            return
        }
        this.setData({ phase: 'busy', message: '' })
        try {
            const res = await request('/practice/qr-login/scan', { method: 'POST', data: { code: text } })
            if (this.left || scan !== this.scanId) return
            if (confirmOutcome(res) === 'used') {
                this.setData({ phase: 'used', message: USED_ON_CONFIRM })
                return
            }
            if (!validScan(res)) {
                this.fail((res && res.ok === false && res.statusCode < 500 && res.message) || '无法核对二维码，请查看电脑并重新扫码。')
                return
            }
            this.code = text
            this.confirmUnknown = res.state === 'confirmed'
            this.setData({
                phase: this.confirmUnknown ? 'unknown' : 'confirm',
                message: this.confirmUnknown ? CONFIRM_UNKNOWN : '',
                canReconfirm: this.confirmUnknown,
                shortCode: res.short_code || '',
                account: res.account || '',
                place: res.client === 'desktop' ? '桌面端' : '刷题网页',
                remaining: res.expires_in || 0
            })
            this.startClock()
        } catch (err) {
            if (this.left || scan !== this.scanId) return
            this.fail('网络连接失败，请检查网络后重新扫码。')
        }
    },

    async confirm() {
        const again = this.data.phase === 'unknown' && this.data.canReconfirm
        if ((this.data.phase !== 'confirm' && !again) || !this.code || this.confirming || this.cancelling || this.left) return
        const scan = this.scanId
        const before = { phase: this.data.phase, message: this.data.message }
        this.confirming = true
        this.setData({ phase: 'busy', canReconfirm: false })
        let res = null
        let lost = false
        try {
            res = await request('/practice/qr-login/confirm', { method: 'POST', data: { code: this.code } })
        } catch (err) {
            lost = true
        }
        if (this.left || !this.confirming || scan !== this.scanId) return
        this.confirming = false
        if (lost) {
            // 不确定服务器是否收到：保留扫码内容。倒计时已到就只能问清结果（重试取消），否则可重试确认或取消。
            this.confirmUnknown = true
            if (this.expiredWhileConfirming) this.setData({ phase: 'unknown', message: EXPIRED_UNKNOWN })
            else this.setData({ phase: 'confirm', message: '网络连接失败，请重试确认，或点取消。' })
            return
        }
        const outcome = confirmOutcome(res)
        // 新的名单、开关或身份拒绝只能说明这一次请求，不能否定先前的确认。
        if (outcome === 'refused' && this.confirmUnknown &&
                !(res.statusCode === 410 && res.error === 'cancelled')) {
            this.stopClock()
            this.setData({ phase: 'unknown', canReconfirm: false,
                message: '无法核实先前的确认。请核对电脑，必要时在电脑上退出登录，或点「重试取消」。' })
            return
        }
        if (outcome === 'unknown') {
            // 网关超时、5xx 或回答不完整：保留扫码内容和核实办法，不说成功也不说失败。
            this.confirmUnknown = true
            if (this.expiredWhileConfirming) this.setData({ phase: 'unknown', message: EXPIRED_UNKNOWN })
            else this.setData({ phase: 'unknown', message: CONFIRM_UNKNOWN, canReconfirm: true })
            return
        }
        if (outcome === 'busy') {
            // 这次没有被处理：回到点之前的样子；码已到期就按到期处理。
            if (this.expiredWhileConfirming) this.expire()
            else this.setData({ phase: before.phase, message: BUSY, canReconfirm: again })
            return
        }
        this.stopClock()
        this.code = ''
        if (outcome === 'confirmed') {
            const next = this.data.place === '桌面端' ? '桌面端会自动进入你的学习桌' : '网页会自动进入你的练习'
            this.setData({ phase: 'done', message: `已确认。请回到电脑，${next}。` })
        } else if (outcome === 'used') {
            this.setData({ phase: 'used', message: USED_ON_CONFIRM })
        } else {
            this.fail(res.message || '确认没有成功，请在电脑上刷新二维码后重新扫码。')
        }
    },

    // 只有服务器回答 cancelled 才说“已取消”；电脑可能已经登录时如实提示。
    async cancel() {
        if (this.left || this.cancelling || !this.code) return
        this.confirming = false // 取消之后只看取消结果，忽略在途确认。
        const scan = this.scanId
        const code = this.code
        this.cancelling = true
        this.stopClock()
        this.setData({ phase: 'busy', message: '', canReconfirm: false })
        let res = null
        try {
            res = await request('/practice/qr-login/cancel', { method: 'POST', data: { code } })
        } catch (err) {
            res = null
        }
        this.cancelling = false
        if (this.left || scan !== this.scanId) return
        const state = successful(res) ? res.state : ''
        if (state === 'cancelled') {
            this.code = ''
            this.setData({ phase: 'cancelled', message: '已取消，这台电脑不会登录。' })
        } else if (state === 'used') {
            this.code = ''
            this.setData({ phase: 'used', message: USED })
        } else if (state === 'expired') {
            this.code = ''
            this.fail('二维码已过期，这台电脑不会用它登录。')
        } else {
            // 网络失败或其他回答：保留扫码内容，可重试；离开页面时也会再试一次。
            this.setData({ phase: 'unknown', message: UNKNOWN })
        }
    },

    retryCancel() {
        return this.cancel()
    },

    startClock() {
        this.stopClock()
        this.clock = setInterval(() => {
            if (this.left || !this.clock) return
            const left = Math.max(0, (this.data.remaining || 0) - 1)
            this.setData({ remaining: left })
            if (left <= 0) {
                this.stopClock()
                if (this.confirming) {
                    // 确认请求还没有回答：由它的结果决定，不能先宣布过期、丢掉扫码内容。
                    this.expiredWhileConfirming = true
                    return
                }
                this.expire()
            }
        }, 1000)
    },

    expire() {
        if (this.confirmUnknown) {
            // 之前的确认可能已经送达，不能说电脑没有登录；保留扫码内容，重试取消可问清结果。
            this.setData({ phase: 'unknown', message: EXPIRED_UNKNOWN, canReconfirm: false })
            return
        }
        this.code = ''
        this.fail('二维码已过期，请在电脑上刷新二维码后重新扫码。')
    },

    stopClock() {
        if (this.clock) clearInterval(this.clock)
        this.clock = null
    },

    fail(message) {
        this.setData({ phase: 'error', message, canReconfirm: false })
    },

    goBack() {
        wx.navigateBack({ fail: () => wx.reLaunch({ url: HOME }) })
    }
})
