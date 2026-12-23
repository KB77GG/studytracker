const app = getApp()
const { request } = require('../../../utils/request.js')
const { createReliableAudioPlayer } = require('../../../utils/dictation-audio.js')
const {
    buildMeaningChoiceOptions,
    meaningSubmissionValue
} = require('../../../utils/vocabulary-interaction.js')
const { normalizeAnswerFeedback } = require('../../../utils/vocabulary-feedback.js')

const DIMENSION_LABELS = {
    meaning_recall: '词义提取',
    form_recall: '词形提取',
    audio_form_recall: '听音辨形',
    context_use: '语境运用'
}

// The batch went on, or ended, on another device or in the browser.
const WENT_ON = new Set([
    'review_item_already_answered',
    'review_item_not_in_session',
    'review_question_changed',
    'review_queue_changed',
    'review_session_not_active',
    'review_session_incomplete',
    'review_policy_changed',
    'review_claim_changed'
])

Page({
    data: {
        loading: true,
        loadError: '',
        empty: false,
        sessionId: null,
        sessionToken: '',
        queueToken: '',
        returningToTask: false,
        items: [],
        currentIndex: 0,
        currentItem: null,
        inputValue: '',
        selectedOption: '',
        meaningOptions: [],
        isMeaningChoice: false,
        audioState: 'idle',
        audioButtonLabel: '播放发音',
        currentDimensionLabel: '',
        showResult: false,
        isCorrect: false,
        correctAnswer: '',
        submittedAnswer: '',
        answerFeedback: null,
        submitting: false,
        settling: false,
        finished: false,
        result: null,
        remainingDueCount: 0
    },

    onLoad(options) {
        options = options || {}
        const rawReturnTaskId = String(options.returnTaskId || options.originTaskId || '')
        this.returnTaskId = /^\d+$/.test(rawReturnTaskId) ? rawReturnTaskId : ''
        this.setData({ returningToTask: !!this.returnTaskId })
        this.audioPlayer = createReliableAudioPlayer(wx, {
            onStateChange: (state) => this.setData({
                audioState: state,
                audioButtonLabel: state === 'loading'
                    ? '正在加载…'
                    : (state === 'playing' ? '正在播放' : '播放发音')
            }),
            onError: () => wx.showToast({ title: '音频播放失败，请重试', icon: 'none' })
        })
        this.fetchSession()
    },

    onUnload() {
        if (this.returnTimer) {
            clearTimeout(this.returnTimer)
            this.returnTimer = null
        }
        if (this.audioPlayer) this.audioPlayer.destroy()
        this.audioPlayer = null
    },

    fetchSession() {
        this.setData({ loading: true, loadError: '' })
        const query = this.returnTaskId ? `?origin_task_id=${encodeURIComponent(this.returnTaskId)}` : ''
        request(`/miniprogram/student/vocabulary-review/today${query}`)
            .then((res) => {
                if (!res || !res.ok) throw new Error((res && res.error) || 'review_load_failed')
                const items = Array.isArray(res.items) ? res.items : []
                const firstUnanswered = items.findIndex((item) => !item.first_attempt_id)
                const resumeIndex = firstUnanswered >= 0
                    ? firstUnanswered
                    : Math.max(0, items.length - 1)
                this.setData({
                    loading: false,
                    empty: !!res.empty || items.length === 0,
                    sessionId: res.session_id || null,
                    sessionToken: res.session_token || '',
                    queueToken: res.queue_token || '',
                    items,
                    remainingDueCount: Number(res.remaining_due_count || 0),
                    currentIndex: resumeIndex,
                    finished: false
                }, () => {
                    if (!items.length) return
                    this.showItem(resumeIndex)
                    if (firstUnanswered < 0) this.settle()
                })
            })
            .catch((err) => {
                console.warn('load autonomous vocabulary review failed', err)
                this.setData({ loading: false, loadError: '复习队列加载失败，请重试' })
            })
    },

    // Once for each answer: a batch which cannot be settled must not ask round in circles.
    catchUp(err) {
        if (this.caughtUp || !WENT_ON.has(err && err.message)) return false
        this.caughtUp = true
        wx.showToast({ title: '复习进度已在其他设备更新', icon: 'none' })
        this.fetchSession()
        return true
    },

    showItem(index) {
        const item = this.data.items[index]
        if (!item) return
        const answered = !!item.first_attempt_id
        const isMeaningChoice = ['en_to_zh', 'audio_to_zh'].includes(item.mode)
        const meaningOptions = isMeaningChoice
            ? buildMeaningChoiceOptions(item, [])
            : []
        const answerFeedback = answered
            ? normalizeAnswerFeedback({ answer_feedback: item.answer_feedback })
            : null
        this.setData({
            currentIndex: index,
            currentItem: item,
            inputValue: answered && item.first_answer ? item.first_answer : '',
            selectedOption: answered ? (item.revealed_answer_option_id || '') : '',
            meaningOptions,
            isMeaningChoice,
            currentDimensionLabel: DIMENSION_LABELS[item.dimension] || '词汇复习',
            showResult: answered,
            isCorrect: !!item.first_is_correct,
            correctAnswer: answered ? (item.revealed_answer || '') : '',
            submittedAnswer: answered ? (item.first_answer || '') : '',
            answerFeedback
        }, () => {
            if (String(item.mode || '').indexOf('audio_to_') === 0) this.playAudio()
        })
    },

    onInput(e) {
        if (this.data.showResult) return
        this.setData({ inputValue: (e && e.detail && e.detail.value) || '' })
    },

    selectOption(e) {
        if (this.data.showResult) return
        const optionId = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id
        if (optionId) this.setData({ selectedOption: String(optionId) })
    },

    answerValue() {
        const item = this.data.currentItem || {}
        if (item.mode === 'context_choice') return this.data.selectedOption
        if (this.data.isMeaningChoice) {
            return meaningSubmissionValue(this.data.meaningOptions, this.data.selectedOption)
        }
        return String(this.data.inputValue || '').trim()
    },

    submitAnswer() {
        const item = this.data.currentItem
        if (!item) return
        if (this.data.showResult) {
            this.nextItem()
            return
        }
        if (this.data.submitting) return
        const answer = this.answerValue()
        if (!answer) {
            wx.showToast({
                title: item.mode === 'context_choice' || this.data.isMeaningChoice
                    ? '请选择答案'
                    : '请输入答案',
                icon: 'none'
            })
            return
        }
        this.setData({ submitting: true })
        this.caughtUp = false
        const attemptId = `wx-vocabulary-review:${this.data.sessionId}:${item.review_item_id}`
        request(`/miniprogram/student/vocabulary-review/sessions/${this.data.sessionId}/answers`, {
            method: 'POST',
            timeout: 15000,
            data: {
                session_token: this.data.sessionToken,
                review_item_id: item.review_item_id,
                question_id: item.question_id,
                word_id: item.word_id,
                sense_id: item.sense_id,
                dimension: item.dimension,
                answer,
                attempt_id: attemptId,
                input_mode: 'native'
            }
        }).then((res) => {
            if (!res || !res.ok) throw new Error((res && res.error) || 'review_answer_failed')
            const answerFeedback = normalizeAnswerFeedback({ answer_feedback: res.answer_feedback })
            const nextItems = this.data.items.slice()
            nextItems[this.data.currentIndex] = Object.assign({}, item, {
                first_attempt_id: res.attempt_id,
                first_is_correct: !!res.is_correct,
                first_answer: res.student_answer || answer,
                revealed_answer: res.revealed_answer || '',
                revealed_answer_option_id: res.revealed_answer_option_id || '',
                answer_feedback: res.answer_feedback || null,
                answered: true
            })
            this.setData({
                items: nextItems,
                currentItem: nextItems[this.data.currentIndex],
                submitting: false,
                showResult: true,
                isCorrect: !!res.is_correct,
                correctAnswer: res.revealed_answer || '',
                submittedAnswer: res.student_answer || answer,
                answerFeedback
            })
        }).catch((err) => {
            console.warn('submit autonomous vocabulary review failed', err)
            this.setData({ submitting: false })
            if (!this.catchUp(err)) wx.showToast({ title: '提交失败，请重试', icon: 'none' })
        })
    },

    nextItem() {
        const next = this.data.currentIndex + 1
        if (next < this.data.items.length) {
            this.showItem(next)
            return
        }
        this.settle()
    },

    settle() {
        if (this.data.settling || !this.data.sessionId) return
        this.setData({ settling: true })
        request(`/miniprogram/student/vocabulary-review/sessions/${this.data.sessionId}/settle`, {
            method: 'POST',
            data: {
                session_token: this.data.sessionToken,
                queue_token: this.data.queueToken,
                duration_seconds: 0
            }
        }).then((res) => {
            if (!res || !res.ok) throw new Error((res && res.error) || 'review_settle_failed')
            this.setData({
                settling: false,
                finished: true,
                result: res,
                remainingDueCount: Number(res.remaining_due_count || 0)
            })
            // Return to the task requested by this page instance. A shared
            // active session may have been opened from another tab/task, so
            // the server session's original task is not a safe navigation
            // target for this client.
            if (this.returnTaskId) {
                this.returnTimer = setTimeout(() => {
                    this.returnTimer = null
                    wx.redirectTo({ url: `/pages/student/task/index?id=${this.returnTaskId}&reviewDone=1` })
                }, 500)
            }
        }).catch((err) => {
            console.warn('settle autonomous vocabulary review failed', err)
            this.setData({ settling: false })
            if (!this.catchUp(err)) wx.showToast({ title: '结算失败，请重试', icon: 'none' })
        })
    },

    continueReview() {
        if (this.returnTaskId) return
        if (!this.data.sessionId) return this.fetchSession()
        request(`/miniprogram/student/vocabulary-review/sessions/${this.data.sessionId}/continue`, {
            method: 'POST',
            data: { session_token: this.data.sessionToken }
        }).then((res) => {
            if (!res || !res.ok) throw new Error((res && res.error) || 'review_continue_failed')
            if (!res.items || !res.items.length) {
                this.setData({ empty: true, finished: false, result: res })
                return
            }
            this.setData({
                empty: false,
                finished: false,
                sessionId: res.session_id,
                sessionToken: res.session_token,
                queueToken: res.queue_token || '',
                items: res.items,
                currentIndex: 0,
                remainingDueCount: Number(res.remaining_due_count || 0)
            }, () => this.showItem(0))
        }).catch(() => wx.showToast({ title: '继续复习失败，请重试', icon: 'none' }))
    },

    playAudio() {
        const item = this.data.currentItem || {}
        const prompt = item.question && item.question.prompt
        const feedback = this.data.answerFeedback || {}
        const url = (this.data.showResult && feedback.audio_tts_url)
            || (prompt && prompt.audio_tts_url)
        if (!this.audioPlayer || !url) {
            wx.showToast({ title: '当前单词暂无发音', icon: 'none' })
            return
        }
        this.audioPlayer.play(url, app.globalData.baseUrl)
    },

    retry() {
        this.fetchSession()
    },

    exitPage() {
        if (this.returnTimer) {
            clearTimeout(this.returnTimer)
            this.returnTimer = null
        }
        if (this.returnTaskId) {
            wx.redirectTo({ url: `/pages/student/task/index?id=${this.returnTaskId}&reviewDone=1` })
            return
        }
        wx.switchTab({ url: '/pages/student/home/index' })
    }
})
