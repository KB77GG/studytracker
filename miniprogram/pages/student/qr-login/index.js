const { request } = require('../../../utils/request.js')

// 只接受刷题网页登录二维码：固定用途标记 + 一次性随机值，不会打开任何网址。
const CODE = /^sp-qr-login:1:[A-Za-z0-9_-]{32}$/
const HOME = '/pages/student/home/index'
const USED = '这台电脑已经用你的账号登录，取消没有生效。请到电脑上核对：如果不是你在操作，请立即点「退出登录」，并告诉老师。'
const UNKNOWN = '没能确认是否已取消。请点「重试取消」，并看一眼电脑：如果电脑已经进入练习而不是你在操作，请在电脑上退出登录。'
const EXPIRED_UNKNOWN = '二维码已过期，暂时无法确认登录结果：之前的确认可能已经送达。请点「重试取消」问清结果，并看一眼电脑：如果电脑已经进入练习而不是你在操作，请在电脑上退出登录。'

Page({
    data: {
        phase: 'scanning', // scanning | busy | confirm | done | cancelled | used | unknown | error
        shortCode: '',
        account: '',
        remaining: 0,
        message: ''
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
        this.stopClock()
        // 扫了但没有确认、或取消结果不明就离开：再发一次取消，电脑端会显示已取消。
        const open = this.data.phase === 'confirm' || this.data.phase === 'unknown'
        if (this.code && open && !this.cancelling) {
            request('/practice/qr-login/cancel', { method: 'POST', data: { code: this.code } }).catch(() => {})
        }
        this.code = ''
        this.left = true
    },

    scan() {
        this.stopClock()
        this.code = ''
        this.confirmUnknown = false
        this.confirming = false
        this.expiredWhileConfirming = false
        this.setData({ phase: 'scanning', message: '' })
        wx.scanCode({
            onlyFromCamera: true,
            scanType: ['qrCode'],
            success: (res) => this.check(res && res.result),
            fail: (err) => {
                if (err && /cancel/.test(err.errMsg || '')) {
                    this.goBack()
                    return
                }
                this.fail('没有识别到二维码，请重试。')
            }
        })
    },

    async check(text) {
        if (!CODE.test(String(text || ''))) {
            this.fail('这不是刷题网页的登录二维码。请在电脑登录页选择「小程序扫码登录」后再扫。')
            return
        }
        this.setData({ phase: 'busy', message: '' })
        try {
            const res = await request('/practice/qr-login/scan', { method: 'POST', data: { code: text } })
            if (!res || !res.ok) {
                this.fail((res && res.message) || '暂时无法扫码登录，请稍后重试。')
                return
            }
            this.code = text
            this.setData({
                phase: 'confirm',
                shortCode: res.short_code || '',
                account: res.account || '',
                remaining: res.expires_in || 0
            })
            this.startClock()
        } catch (err) {
            this.fail('网络连接失败，请检查网络后重新扫码。')
        }
    },

    async confirm() {
        if (this.data.phase !== 'confirm' || !this.code) return
        this.confirming = true
        this.setData({ phase: 'busy' })
        let res = null
        let lost = false
        try {
            res = await request('/practice/qr-login/confirm', { method: 'POST', data: { code: this.code } })
        } catch (err) {
            lost = true
        }
        this.confirming = false
        if (lost) {
            // 不确定服务器是否收到：保留扫码内容。倒计时已到就只能问清结果（重试取消），否则可重试确认或取消。
            this.confirmUnknown = true
            if (this.expiredWhileConfirming) this.setData({ phase: 'unknown', message: EXPIRED_UNKNOWN })
            else this.setData({ phase: 'confirm', message: '网络连接失败，请重试确认，或点取消。' })
            return
        }
        this.stopClock()
        this.code = ''
        if (!res || !res.ok) {
            this.fail((res && res.message) || '确认没有成功，请在电脑上刷新二维码后重新扫码。')
            return
        }
        this.setData({ phase: 'done', message: '已确认。请回到电脑，网页会自动进入你的练习。' })
    },

    // 只有服务器回答 cancelled 才说“已取消”；电脑可能已经登录时如实提示。
    async cancel() {
        if (this.cancelling || !this.code) return
        const code = this.code
        this.cancelling = true
        this.stopClock()
        this.setData({ phase: 'busy', message: '' })
        let res = null
        try {
            res = await request('/practice/qr-login/cancel', { method: 'POST', data: { code } })
        } catch (err) {
            res = null
        }
        this.cancelling = false
        if (this.left) return
        const state = res && res.ok ? res.state : ''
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
            const left = Math.max(0, (this.data.remaining || 0) - 1)
            this.setData({ remaining: left })
            if (left <= 0) {
                this.stopClock()
                if (this.confirming) {
                    // 确认请求还没有回答：由它的结果决定，不能先宣布过期、丢掉扫码内容。
                    this.expiredWhileConfirming = true
                    return
                }
                if (this.confirmUnknown) {
                    // 之前的确认可能已经送达，不能说电脑没有登录；保留扫码内容，重试取消可问清结果。
                    this.setData({ phase: 'unknown', message: EXPIRED_UNKNOWN })
                    return
                }
                this.code = ''
                this.fail('二维码已过期，请在电脑上刷新二维码后重新扫码。')
            }
        }, 1000)
    },

    stopClock() {
        if (this.clock) clearInterval(this.clock)
        this.clock = null
    },

    fail(message) {
        this.setData({ phase: 'error', message })
    },

    goBack() {
        wx.navigateBack({ fail: () => wx.reLaunch({ url: HOME }) })
    }
})
