const { request } = require('../../../utils/request.js')

// 只接受刷题网页登录二维码：固定用途标记 + 一次性随机值，不会打开任何网址。
const CODE = /^sp-qr-login:1:[A-Za-z0-9_-]{32}$/
const HOME = '/pages/student/home/index'

Page({
    data: {
        phase: 'scanning', // scanning | busy | confirm | done | cancelled | error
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
        // 扫了但没有确认就离开：作废这次请求，电脑端会显示已取消。
        if (this.code && this.data.phase === 'confirm') {
            request('/practice/qr-login/cancel', { method: 'POST', data: { code: this.code } }).catch(() => {})
        }
        this.code = ''
    },

    scan() {
        this.stopClock()
        this.code = ''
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
        this.setData({ phase: 'busy' })
        try {
            const res = await request('/practice/qr-login/confirm', { method: 'POST', data: { code: this.code } })
            this.stopClock()
            this.code = ''
            if (!res || !res.ok) {
                this.fail((res && res.message) || '确认没有成功，请在电脑上刷新二维码后重新扫码。')
                return
            }
            this.setData({ phase: 'done', message: '已确认。请回到电脑，网页会自动进入你的练习。' })
        } catch (err) {
            // 不确定服务器是否收到：保留扫码内容，让学生重试或取消。
            this.setData({ phase: 'confirm', message: '网络连接失败，请重试确认，或点取消。' })
        }
    },

    async cancel() {
        const code = this.code
        this.stopClock()
        this.code = ''
        this.setData({ phase: 'cancelled', message: '已取消，这台电脑不会登录。' })
        if (!code) return
        try {
            await request('/practice/qr-login/cancel', { method: 'POST', data: { code } })
        } catch (err) {
            this.setData({ message: '已取消。网络恢复前，电脑上的二维码会在到期后自动失效。' })
        }
    },

    startClock() {
        this.stopClock()
        this.clock = setInterval(() => {
            const left = Math.max(0, (this.data.remaining || 0) - 1)
            this.setData({ remaining: left })
            if (left <= 0) {
                this.stopClock()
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
