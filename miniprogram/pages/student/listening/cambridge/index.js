const app = getApp()
const { request, isTaskDateGateError } = require('../../../../utils/request.js')
const { tableLayout: buildPracticeTableLayout } = require('../../../../utils/practice-table.js')
const { countedAlready } = require('../../../../utils/practice-round.js')

const SPEED_OPTIONS = [
    { label: '0.75x', value: 0.75 },
    { label: '1.0x', value: 1 },
    { label: '1.25x', value: 1.25 }
]

Page({
    data: {
        taskId: null,
        token: '',
        loading: true,
        submitting: false,
        task: {},
        readOnly: false,
        dateStatusText: '',
        test: {},
        sections: [],
        sectionTabs: [],
        sectionNumber: null,
        sectionLocked: false,
        activeSectionIndex: 0,
        activeSection: null,
        activeGroups: [],
        answers: {},
        answerUnits: [],
        audioBaseUrl: '',
        audioReady: false,
        audioPlaying: false,
        currentTimeText: '00:00',
        durationText: '00:00',
        speedOptions: SPEED_OPTIONS,
        speedIndex: 1,
        startedAt: 0,
        progress: {
            answeredCount: 0,
            totalCount: 0,
            percent: 0
        },
        submitted: false,
        result: null,
        submission: null,
        resultDisplay: null,
        resultMap: {},
        wrongKeys: [],
        retryingWrong: false
    },

    onLoad(options) {
        const taskId = parseInt(options.taskId, 10)
        const token = options.token ? decodeURIComponent(options.token) : ''
        const initialSection = options.section ? parseInt(options.section, 10) : null
        this.initialSection = initialSection
        this.setData({
            taskId,
            token,
            roundId: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2),
            startedAt: Date.now()
        })
        this.fetchCambridgeTask()
    },

    onHide() {
        this.pauseAudio()
    },

    onUnload() {
        this.destroyAudio()
    },

    async fetchCambridgeTask() {
        wx.showLoading({ title: '加载中...' })
        try {
            const token = await this.ensureTaskToken()
            if (!token) {
                wx.showModal({
                    title: '无法打开任务',
                    content: '任务缺少访问令牌，请从首页重新打开。',
                    showCancel: false
                })
                return
            }
            const res = await request(
                `/miniprogram/student/listening/cambridge/${this.data.taskId}?token=${encodeURIComponent(token)}&render=rich_v2`,
                { timeout: 90000 }
            )
            if (!res.ok) {
                wx.showModal({
                    title: '加载失败',
                    content: res.error === 'invalid_token' ? '任务令牌已失效，请回到首页重新打开。' : '剑雅听力任务加载失败。',
                    showCancel: false
                })
                return
            }

            const test = res.test || {}
            const sections = test.sections || []
            const sectionNumber = res.section_number || null
            const preferredSection = sectionNumber || this.initialSection
            let activeIndex = 0
            if (preferredSection) {
                const found = sections.findIndex(section => Number(section.section_number) === Number(preferredSection))
                activeIndex = found >= 0 ? found : 0
            }
            const answerUnits = this.buildAnswerUnits(sections)
            const submission = res.submission || null
            const loadedAnswers = this.normalizeAnswerMap(submission && submission.answers)
            const reviewState = this.buildReviewState(submission, null)
            const progress = this.buildProgress(loadedAnswers, answerUnits)

            this.setData({
                task: res.task || {},
                readOnly: !!(res.task && res.task.read_only),
                dateStatusText: (res.task && (res.task.status_label || res.task.task_status_label || res.task.availability_label)) || '',
                test,
                sections,
                sectionTabs: sections.map(section => ({
                    sectionIndex: section.section_index,
                    sectionNumber: section.section_number,
                    title: `S${section.section_number}`
                })),
                sectionNumber,
                sectionLocked: !!sectionNumber || sections.length <= 1,
                audioBaseUrl: res.audio_base_url || `${this.getRootUrl()}/static/listening/`,
                answerUnits,
                answers: loadedAnswers,
                progress,
                submission,
                submitted: !!submission,
                resultMap: reviewState.resultMap,
                wrongKeys: reviewState.wrongKeys,
                retryingWrong: false,
                resultDisplay: this.buildResultDisplay(submission, null),
                loading: false
            }, () => {
                this.selectSection(activeIndex, false)
            })
        } catch (err) {
            console.error('fetch cambridge listening failed', err)
            wx.showToast({ title: '网络错误', icon: 'none' })
        } finally {
            wx.hideLoading()
        }
    },

    async ensureTaskToken() {
        if (this.data.token) return this.data.token
        const detail = await request(`/miniprogram/student/tasks/${this.data.taskId}`)
        if (detail.ok && detail.task && detail.task.listening_token) {
            this.setData({ token: detail.task.listening_token })
            return detail.task.listening_token
        }
        return ''
    },

    getRootUrl() {
        return (app.globalData.baseUrl || '').replace(/\/api\/?$/, '')
    },

    // Refresh only playback. Never reload the form or overwrite answers on a media error.
    async renewAudio() {
        const ctx = this.audioCtx
        if (!ctx || this.renewing === ctx) return
        if (this.refreshed === ctx) return this.audioError()
        this.refreshed = ctx
        this.renewing = ctx
        const position = ctx.currentTime || this.lastAudioTime || 0
        try {
            const token = await this.ensureTaskToken()
            if (!token) throw Error()
            const result = await request(
                `/miniprogram/student/listening/cambridge/${this.data.taskId}?token=${encodeURIComponent(token)}&render=rich_v2`,
                { timeout: 90000 }
            )
            const section = result.ok && result.test && result.test.sections[this.data.activeSectionIndex]
            const track = section && section.audio
            const before = this.data.activeSection.audio
            const base = this.data.audioBaseUrl.replace(/\/?$/, '/')
            if (ctx !== this.audioCtx) return
            if (!track || track.split('?')[0] !== before.split('?')[0]) throw Error()
            ctx.startTime = position
            ctx.src = base + track
        } catch (_) {
            if (ctx === this.audioCtx) this.audioError()
        } finally {
            if (this.renewing === ctx) this.renewing = null
        }
    },

    audioError() {
        wx.showModal({
            title: '音频暂时无法播放',
            content: '已尝试更新播放链接，当前页面的答案仍保留。请检查网络，提交前请勿关闭页面。若任务失效，请联系老师。',
            showCancel: false
        })
    },

    initAudio() {
        this.lastAudioTime = 0
        wx.setInnerAudioOption({
            obeyMuteSwitch: false,
            speakerOn: true
        })
        this.audioCtx = wx.createInnerAudioContext()
        this.audioCtx.obeyMuteSwitch = false
        this.audioCtx.autoplay = false
        this.audioCtx.playbackRate = this.data.speedOptions[this.data.speedIndex].value
        this.audioCtx.onCanplay(() => {
            this.setData({ audioReady: true })
        })
        this.audioCtx.onPlay(() => {
            this.setData({ audioPlaying: true })
        })
        this.audioCtx.onPause(() => {
            this.setData({ audioPlaying: false })
        })
        this.audioCtx.onStop(() => {
            this.setData({ audioPlaying: false })
        })
        this.audioCtx.onEnded(() => {
            this.setData({ audioPlaying: false })
        })
        this.audioCtx.onTimeUpdate(() => {
            this.lastAudioTime = this.audioCtx.currentTime || 0
            const current = this.audioCtx.currentTime || 0
            const duration = this.audioCtx.duration || 0
            this.setData({
                currentTimeText: this.formatTime(current),
                durationText: this.formatTime(duration)
            })
        })
        const player = this.audioCtx
        player.onError(() => {
            if (this.audioCtx !== player) return
            this.setData({ audioReady: false, audioPlaying: false })
            this.renewAudio()
        })
    },

    destroyAudio() {
        if (!this.audioCtx) return
        try {
            this.audioCtx.stop()
            this.audioCtx.destroy()
        } catch (err) {
            console.warn('destroy audio failed', err)
        }
        this.audioCtx = null
    },

    resetAudio(section) {
        this.destroyAudio()
        this.initAudio()
        const audio = section && section.audio ? section.audio : ''
        if (audio) {
            const base = this.data.audioBaseUrl.endsWith('/') ? this.data.audioBaseUrl : `${this.data.audioBaseUrl}/`
            this.audioCtx.src = `${base}${audio}`
        }
        this.setData({
            audioReady: false,
            audioPlaying: false,
            currentTimeText: '00:00',
            durationText: '00:00'
        })
    },

    selectSection(index, scrollTop = true) {
        const sections = this.data.sections || []
        const section = sections[index]
        if (!section) return
        const groups = this.applyAnswerState(
            this.buildGroups(section),
            this.data.answers,
            this.data.resultMap,
            this.data.submitted
        )
        this.setData({
            activeSectionIndex: index,
            activeSection: section,
            activeGroups: groups
        })
        this.resetAudio(section)
        if (scrollTop) {
            wx.pageScrollTo({ scrollTop: 0, duration: 180 })
        }
    },

    onSectionTap(e) {
        const index = Number(e.currentTarget.dataset.index || 0)
        if (index === this.data.activeSectionIndex) return
        this.selectSection(index)
    },

    buildGroups(section) {
        return (section.groups || []).map((group, groupIndex) => {
            const renderedKeys = {}
            const questions = (group.questions || []).map(question => this.decorateQuestion(question, group))
            const questionMap = {}
            questions.forEach(question => {
                questionMap[String(question.key)] = question
            })
            const tableLayout = this.buildTableLayout(group, questionMap, renderedKeys)
            const collectChunks = group.collect
                ? this.splitReferenceText(group.collect, questionMap, renderedKeys)
                : []
            const renderQuestions = questions.filter(question => !renderedKeys[question.key] && !group.combined_multi)
            const combined = group.combined_multi ? {
                key: group.combined_key,
                number: (group.combined_numbers || [])[0] || '',
                numbersLabel: (group.combined_numbers || []).join(', '),
                control: 'checkbox',
                options: this.normalizeOptions((group.collect_option || {}).list || []),
                selectedLabel: '',
                checkedMap: {},
                showControl: true
            } : null

            return {
                groupIndex,
                groupId: group.group_id || groupIndex,
                type: group.type,
                titleHtml: this.richText(group.title || ''),
                descHtml: this.richText(group.desc || ''),
                questionTitleHtml: this.richText(group.question_title || ''),
                imageUrl: group.image_url || '',
                collectChunks,
                tableCells: tableLayout.cells,
                tableStyle: tableLayout.tableStyle,
                tableLabel: group.table?.title || group.title || group.question_title || 'Question table',
                optionBank: this.normalizeOptions((group.collect_option || {}).list || []),
                showOptionBank: !!(((group.collect_option || {}).list || []).length && !group.combined_multi),
                combined,
                questions: renderQuestions
            }
        })
    },

    decorateQuestion(question, group) {
        const key = String(question.id || question.number)
        const bankOptions = ((group.collect_option || {}).list || [])
        const ownOptions = question.options || []
        let control = 'text'
        let sourceOptions = []
        if (ownOptions.length) {
            control = question.is_multi_answer || group.type === 9 ? 'checkbox' : 'radio'
            sourceOptions = ownOptions
        } else if (bankOptions.length && group.type !== 2) {
            control = question.is_multi_answer || group.type === 9 ? 'checkbox' : 'select'
            sourceOptions = bankOptions
        }
        const decorated = {
            key,
            number: question.number,
            title: question.title || '',
            start: question.start,
            end: question.end,
            control,
            options: this.normalizeOptions(sourceOptions),
            selectedLabel: '',
            titleChunks: [],
            showControl: true
        }
        decorated.disabled = !!this.data.readOnly
        decorated.titleChunks = this.splitQuestionTitle(decorated)
        return decorated
    },

    normalizeOptions(options) {
        return (options || []).map(option => {
            const value = String(option.key || option.title || '').trim()
            const content = String(option.text || option.content || '').trim()
            const displayContent = this.stripOptionKeyPrefix(value, content)
            return {
                value,
                label: displayContent ? `${value}. ${displayContent}` : value,
                checked: false
            }
        }).filter(option => option.value)
    },

    stripOptionKeyPrefix(key, text) {
        const escaped = String(key || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        return String(text || '').trim().replace(new RegExp(`^\\s*${escaped}\\s*[.．、)]\\s*`, 'i'), '')
    },

    splitQuestionTitle(question) {
        const raw = question.title || ''
        if (!raw) return []
        const canInline = question.control === 'text' || question.control === 'select'
        const parts = []
        let last = 0
        let found = false
        raw.replace(/【\s*】|_{3,}/g, (match, offset) => {
            const before = raw.slice(last, offset)
            if (before) parts.push(this.textChunk(before, `${question.key}_${parts.length}`))
            if (canInline) {
                question.showControl = false
                parts.push({
                    kind: 'blank',
                    chunkKey: `${question.key}_blank_${parts.length}`,
                    question: this.inlineQuestionControl(question),
                    showNumber: false
                })
                found = true
            } else {
                parts.push(this.textChunk('____', `${question.key}_blank_text_${parts.length}`))
            }
            last = offset + match.length
            return match
        })
        const tail = raw.slice(last)
        if (tail) parts.push(this.textChunk(tail, `${question.key}_${parts.length}`))
        return found || parts.length ? parts : [this.textChunk(raw, `${question.key}_title`)]
    },

    buildTableLayout(group, questionMap, renderedKeys) {
        const layout = buildPracticeTableLayout(group.table || {})
        return {
            ...layout,
            cells: layout.cells.map(cell => ({
                ...cell,
                chunks: this.splitReferenceText(String(cell.text || ''), questionMap, renderedKeys)
            }))
        }
    },

    splitReferenceText(raw, questionMap, renderedKeys) {
        const chunks = []
        let last = 0
        raw.replace(/\$([^$\s]+)\$/g, (match, id, offset) => {
            const before = raw.slice(last, offset)
            if (before) chunks.push(this.textChunk(before, `text_${chunks.length}_${offset}`))
            const question = questionMap[String(id)]
            if (question && !renderedKeys[question.key]) {
                renderedKeys[question.key] = true
                const inlineQuestion = {
                    ...question,
                    control: question.options.length && question.control !== 'checkbox' ? 'select' : question.control,
                    showControl: false
                }
                chunks.push({
                    kind: 'blank',
                    chunkKey: `blank_${question.key}_${offset}`,
                    question: this.inlineQuestionControl(inlineQuestion),
                    showNumber: true
                })
            } else {
                chunks.push(this.textChunk('____', `ghost_${id}_${offset}`))
            }
            last = offset + match.length
            return match
        })
        const tail = raw.slice(last)
        if (tail) chunks.push(this.textChunk(tail, `text_${chunks.length}_${raw.length}`))
        return chunks
    },

    inlineQuestionControl(question) {
        return {
            key: question.key,
            number: question.number,
            title: question.title || '',
            start: question.start,
            end: question.end,
            control: question.control,
            options: question.options || [],
            selectedLabel: question.selectedLabel || '',
            disabled: !!this.data.readOnly,
            showControl: false
        }
    },

    textChunk(text, key) {
        return {
            kind: 'text',
            chunkKey: key,
            html: this.richText(text)
        }
    },

    decodeHtmlEntities(value) {
        return String(value || '')
            .replace(/&nbsp;/gi, ' ')
            .replace(/&#160;/gi, ' ')
            .replace(/&amp;/gi, '&')
            .replace(/&lt;/gi, '<')
            .replace(/&gt;/gi, '>')
            .replace(/&quot;/gi, '"')
            .replace(/&#39;/gi, "'")
    },

    richText(value) {
        return this.decodeHtmlEntities(value)
            .replace(/\u00a0/g, ' ')
            .replace(/<\s*divider\s*\/?\s*>/gi, '\n')
            .replace(/<\s*br\s*\/?\s*>/gi, '\n')
            .replace(/[ \t]{3,}/g, '  ')
            .replace(/\n{3,}/g, '\n\n')
            .trim()
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/&lt;b&gt;/g, '<b>')
            .replace(/&lt;\/b&gt;/g, '</b>')
            .replace(/&lt;i&gt;/g, '<i>')
            .replace(/&lt;\/i&gt;/g, '</i>')
            .replace(/&lt;bc&gt;/g, '<b>')
            .replace(/&lt;\/bc&gt;/g, '</b>')
            .replace(/&lt;iu&gt;/g, '<i>')
            .replace(/&lt;\/iu&gt;/g, '</i>')
            .replace(/\n/g, '<br/>')
    },

    applyAnswerState(groups, answers, resultMap = this.data.resultMap, submitted = this.data.submitted) {
        return (groups || []).map(group => {
            const nextGroup = { ...group }
            if (nextGroup.combined) {
                nextGroup.combined = this.decorateChoiceState(
                    nextGroup.combined,
                    answers[nextGroup.combined.key],
                    resultMap[nextGroup.combined.key],
                    submitted
                )
            }
            nextGroup.questions = (nextGroup.questions || []).map(question => (
                this.decorateChoiceState(question, answers[question.key], resultMap[question.key], submitted)
            ))
            nextGroup.collectChunks = this.decorateChunks(nextGroup.collectChunks, answers, resultMap, submitted)
            nextGroup.tableCells = (nextGroup.tableCells || []).map(cell => ({
                ...cell,
                chunks: this.decorateChunks(cell.chunks, answers, resultMap, submitted)
            }))
            return nextGroup
        })
    },

    decorateChunks(chunks, answers, resultMap = this.data.resultMap, submitted = this.data.submitted) {
        return (chunks || []).map(chunk => {
            if (chunk.kind !== 'blank' || !chunk.question) return chunk
            return {
                ...chunk,
                question: this.decorateChoiceState(
                    chunk.question,
                    answers[chunk.question.key],
                    resultMap[chunk.question.key],
                    submitted
                )
            }
        })
    },

    decorateChoiceState(question, value, resultRow = null, submitted = this.data.submitted) {
        const values = this.splitAnswerValue(value)
        const correctValues = resultRow ? this.splitAnswerValue(resultRow.answer) : []
        const options = (question.options || []).map(option => ({
            ...option,
            checked: values.indexOf(option.value) >= 0,
            isCorrectOption: !!(submitted && resultRow && correctValues.indexOf(option.value) >= 0),
            isUserWrong: !!(submitted && resultRow && !resultRow.correct && values.indexOf(option.value) >= 0)
        }))
        const selected = options.filter(option => option.checked).map(option => option.label)
        const reviewClass = submitted && resultRow ? (resultRow.correct ? 'correct' : 'wrong') : ''
        return {
            ...question,
            options,
            selectedLabel: selected.join('，'),
            reviewClass,
            reviewAnswerText: submitted && resultRow ? this.formatAnswerText(resultRow.answer) : ''
        }
    },

    splitAnswerValue(value) {
        return String(value || '').split(',').map(item => item.trim()).filter(Boolean)
    },

    formatAnswerText(value) {
        return String(value || '').trim()
    },

    normalizeAnswerMap(answers) {
        const normalized = {}
        Object.keys(answers || {}).forEach(key => {
            const value = answers[key]
            if (value !== undefined && value !== null && String(value).trim()) {
                normalized[String(key)] = String(value).trim()
            }
        })
        return normalized
    },

    buildReviewState(submission, result) {
        const source = (submission && Array.isArray(submission.results) && submission.results.length)
            ? submission
            : (result || submission || {})
        const rows = Array.isArray(source.results) ? source.results : []
        const resultMap = {}
        const wrongKeys = []
        rows.forEach(row => {
            const ids = (row.ids || []).map(id => String(id))
            const key = ids.join(',')
            if (!key) return
            const normalized = {
                ...row,
                ids,
                key,
                answer: this.formatAnswerText(row.answer),
                value: String(row.value || ''),
                correct: !!row.correct
            }
            resultMap[key] = normalized
            ids.forEach(id => {
                resultMap[id] = normalized
            })
            if (!normalized.correct) {
                wrongKeys.push(key)
            }
        })
        return {
            resultMap,
            wrongKeys: Array.from(new Set(wrongKeys))
        }
    },

    buildAnswerUnits(sections) {
        const units = []
        ;(sections || []).forEach(section => {
            ;(section.groups || []).forEach(group => {
                if (group.combined_multi && group.combined_key) {
                    units.push({
                        key: group.combined_key,
                        marks: Math.max(1, (group.combined_numbers || []).length)
                    })
                    return
                }
                ;(group.questions || []).forEach(question => {
                    units.push({
                        key: String(question.id || question.number),
                        marks: 1
                    })
                })
            })
        })
        return units
    },

    buildProgress(answers, units = this.data.answerUnits) {
        const totalCount = (units || []).reduce((sum, unit) => sum + Number(unit.marks || 1), 0)
        const answeredCount = (units || []).reduce((sum, unit) => {
            return this.isAnswered(answers[unit.key]) ? sum + Number(unit.marks || 1) : sum
        }, 0)
        return {
            answeredCount,
            totalCount,
            percent: totalCount ? Math.round(answeredCount * 100 / totalCount) : 0
        }
    },

    isAnswered(value) {
        return String(value || '').trim().length > 0
    },

    setAnswer(key, value, refreshGroups = false) {
        const answers = { ...this.data.answers }
        const normalized = Array.isArray(value) ? value.join(',') : String(value || '').trim()
        if (normalized) {
            answers[key] = normalized
        } else {
            delete answers[key]
        }
        const data = {
            answers,
            progress: this.buildProgress(answers)
        }
        if (refreshGroups) {
            data.activeGroups = this.applyAnswerState(
                this.buildGroups(this.data.activeSection),
                answers,
                this.data.resultMap,
                this.data.submitted
            )
        }
        this.setData(data)
    },

    onTextInput(e) {
        if (this.data.readOnly) return
        this.setAnswer(String(e.currentTarget.dataset.key), e.detail.value, false)
    },

    onRadioChange(e) {
        if (this.data.readOnly) return
        this.setAnswer(String(e.currentTarget.dataset.key), e.detail.value, true)
    },

    onCheckboxChange(e) {
        if (this.data.readOnly) return
        this.setAnswer(String(e.currentTarget.dataset.key), e.detail.value || [], true)
    },

    onPickerChange(e) {
        if (this.data.readOnly) return
        const key = String(e.currentTarget.dataset.key)
        const question = this.findQuestionByKey(key)
        const index = Number(e.detail.value || 0)
        const option = question && question.options ? question.options[index] : null
        this.setAnswer(key, option ? option.value : '', true)
    },

    findQuestionByKey(key) {
        for (const group of this.data.activeGroups || []) {
            if (group.combined && group.combined.key === key) return group.combined
            for (const question of group.questions || []) {
                if (question.key === key) return question
            }
            const fromCollect = this.findQuestionInChunks(group.collectChunks, key)
            if (fromCollect) return fromCollect
            for (const cell of group.tableCells || []) {
                const found = this.findQuestionInChunks(cell.chunks, key)
                if (found) return found
            }
        }
        return null
    },

    findQuestionInChunks(chunks, key) {
        for (const chunk of chunks || []) {
            if (chunk.kind === 'blank' && chunk.question && chunk.question.key === key) {
                return chunk.question
            }
        }
        return null
    },

    togglePlay() {
        if (!this.audioCtx) return
        if (this.data.audioPlaying) {
            this.pauseAudio()
            return
        }
        try {
            this.audioCtx.playbackRate = this.data.speedOptions[this.data.speedIndex].value
            this.audioCtx.play()
        } catch (err) {
            console.warn('play cambridge audio failed', err)
        }
    },

    pauseAudio() {
        if (!this.audioCtx) return
        try {
            this.audioCtx.pause()
        } catch (err) {
            console.warn('pause cambridge audio failed', err)
        }
    },

    seekAudio(e) {
        if (!this.audioCtx) return
        const offset = Number(e.currentTarget.dataset.offset || 0)
        const target = Math.max(0, Number(this.audioCtx.currentTime || 0) + offset)
        this.audioCtx.seek(target)
    },

    seekToQuestion(e) {
        if (!this.audioCtx) return
        const start = Number(e.currentTarget.dataset.start || 0)
        if (!start) return
        this.audioCtx.seek(Math.max(0, start - 1))
        this.audioCtx.play()
    },

    onSpeedChange(e) {
        const speedIndex = Number(e.detail.value || 0)
        this.setData({ speedIndex })
        if (this.audioCtx) {
            this.audioCtx.playbackRate = this.data.speedOptions[speedIndex].value
        }
    },

    async submitAnswers() {
        if (this.data.readOnly) {
            wx.showToast({ title: this.data.dateStatusText || this.data.task?.status_label || this.data.task?.task_status_label || '当前仅可查看', icon: 'none' })
            return
        }
        if (this.data.submitting) return
        if (this.data.progress.answeredCount < this.data.progress.totalCount) {
            const ok = await this.confirmSubmitPartial()
            if (!ok) return
        }
        this.setData({ submitting: true })
        wx.showLoading({ title: '提交中...' })
        try {
            const duration = Math.max(0, Math.round((Date.now() - this.data.startedAt) / 1000))
            const body = {
                task_id: this.data.taskId,
                round_id: this.data.roundId,
                redo: this.data.retryingWrong,
                base_attempt: this.data.baseAttempt,
                base_task_id: this.data.taskId,
                token: this.data.token,
                answers: this.data.answers,
                duration_seconds: duration
            }
            if (this.data.sectionNumber) {
                body.section_number = this.data.sectionNumber
            }
            const res = await request(`/listening/test/${encodeURIComponent(this.data.test.id)}/submit`, {
                method: 'POST',
                header: { 'Content-Type': 'application/json' },
                data: body,
                timeout: 90000
            })
            if (!res.ok) {
                if (isTaskDateGateError(res)) {
                    const locked = this.buildReadOnlyTaskState(res, '当前仅可查看')
                    this.setData(locked)
                    wx.showModal({
                        title: '当前不可提交',
                        content: res.message || locked.dateStatusText,
                        showCancel: false,
                        complete: () => this.fetchCambridgeTask()
                    })
                    return
                }
                const counted = countedAlready(res)
                wx.showModal({
                    title: counted ? '本次没有提交' : '提交失败',
                    content: counted || (res.error === 'invalid_token' ? '任务令牌已失效，请从首页重新打开。' : '提交失败，请稍后重试。'),
                    showCancel: false,
                    complete: () => counted && this.fetchCambridgeTask()
                })
                return
            }
            const submission = res.submission || null
            const loadedAnswers = this.normalizeAnswerMap((submission && submission.answers) || this.data.answers)
            const reviewState = this.buildReviewState(submission, res.result)
            const activeGroups = this.data.activeSection
                ? this.applyAnswerState(this.buildGroups(this.data.activeSection), loadedAnswers, reviewState.resultMap, true)
                : this.data.activeGroups
            const nextTask = Object.assign({}, this.data.task || {}, res.task || {})
            this.setData({
                task: nextTask,
                readOnly: !!nextTask.read_only,
                dateStatusText: nextTask.status_label || nextTask.task_status_label || this.data.dateStatusText,
                submitted: true,
                result: res.result || null,
                submission,
                answers: loadedAnswers,
                progress: this.buildProgress(loadedAnswers),
                resultMap: reviewState.resultMap,
                wrongKeys: reviewState.wrongKeys,
                retryingWrong: false,
                activeGroups,
                resultDisplay: this.buildResultDisplay(submission, res.result)
            })
            wx.pageScrollTo({ scrollTop: 0, duration: 180 })
            wx.showToast({ title: '已提交', icon: 'success' })
        } catch (err) {
            console.error('submit cambridge listening failed', err)
            wx.showToast({ title: '网络错误', icon: 'none' })
        } finally {
            wx.hideLoading()
            this.setData({ submitting: false })
        }
    },

    buildReadOnlyTaskState(payload = {}, fallbackLabel = '当前仅可查看') {
        const responseTask = payload.task || {}
        const label = responseTask.status_label
            || responseTask.task_status_label
            || payload.taskStatusLabel
            || payload.status_label
            || payload.task_status_label
            || payload.availabilityLabel
            || payload.availability_label
            || payload.message
            || fallbackLabel
        return {
            task: Object.assign({}, this.data.task || {}, responseTask, {
                read_only: true,
                can_start: false,
                can_write: false,
                status_label: label,
                task_status_label: label
            }),
            readOnly: true,
            dateStatusText: label
        }
    },

    confirmSubmitPartial() {
        return new Promise(resolve => {
            wx.showModal({
                title: '还有题目未答',
                content: `已答 ${this.data.progress.answeredCount}/${this.data.progress.totalCount} 题，确定提交吗？`,
                confirmText: '提交',
                cancelText: '继续答题',
                success: res => resolve(!!res.confirm),
                fail: () => resolve(false)
            })
        })
    },

    goBack() {
        wx.navigateBack()
    },

    redoWrong() {
        if (this.data.readOnly) return
        const wrongKeys = this.data.wrongKeys || []
        if (!wrongKeys.length) {
            wx.showToast({ title: '没有错题', icon: 'none' })
            return
        }
        const answers = { ...this.data.answers }
        wrongKeys.forEach(key => {
            delete answers[key]
            const row = this.data.resultMap[key]
            ;(row && row.ids ? row.ids : []).forEach(id => {
                delete answers[String(id)]
            })
        })
        const targetIndex = this.findSectionIndexForKey(wrongKeys[0])
        this.setData({
            answers,
            progress: this.buildProgress(answers),
            submitted: false,
            result: null,
            submission: null,
            resultDisplay: null,
            resultMap: {},
            wrongKeys: [],
            retryingWrong: true,
            baseAttempt: this.data.submission?.attempt_count,
            roundId: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2),
            startedAt: Date.now()
        }, () => {
            this.selectSection(targetIndex >= 0 ? targetIndex : this.data.activeSectionIndex, false)
            wx.pageScrollTo({ scrollTop: 0, duration: 180 })
            wx.showToast({ title: '已进入错题重做', icon: 'none' })
        })
    },

    findSectionIndexForKey(targetKey) {
        const target = String(targetKey || '')
        const sections = this.data.sections || []
        for (let sectionIndex = 0; sectionIndex < sections.length; sectionIndex += 1) {
            for (const group of sections[sectionIndex].groups || []) {
                const combinedKey = group.combined_key || ''
                if (combinedKey && combinedKey === target) return sectionIndex
                for (const question of group.questions || []) {
                    const key = String(question.id || question.number)
                    if (key === target || target.split(',').indexOf(key) >= 0) {
                        return sectionIndex
                    }
                }
            }
        }
        return -1
    },

    buildResultDisplay(submission, result) {
        const source = submission || result
        if (!source) return null
        const correct = source.correct_count !== undefined ? source.correct_count : source.correct
        const total = source.total_count !== undefined ? source.total_count : source.total
        const wrongNumbers = source.wrong_numbers || []
        return {
            correct,
            total,
            accuracy: source.accuracy || 0,
            ieltsScore: source.ielts_score,
            hasWrong: wrongNumbers.length > 0,
            wrongText: wrongNumbers.map(number => `Q${number}`).join('、')
        }
    },

    formatTime(seconds) {
        const safe = Math.max(0, Math.floor(Number(seconds) || 0))
        const mins = Math.floor(safe / 60)
        const secs = safe % 60
        return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
    }
})
