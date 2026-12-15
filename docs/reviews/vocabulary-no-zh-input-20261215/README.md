# 背单词选中文释义与“忘了”后的订正

2026-12-15 · 独立审查分支 `codex/vocabulary-no-zh-input-20261215` · 尚未上线

学生看英文或听发音后，直接选择中文释义，订正也用点选。英文拼写和英文搭配仍需输入，单独布置的旧版听写保持原样。

## 本轮复核入口

对照 [ee978608](https://github.com/KB77GG/studytracker/commit/ee9786080abf1a532ecce43136b7bfe09c1a9c62)，本轮请看 [A 组接口和回归测试 654c80fd](https://github.com/KB77GG/studytracker/commit/654c80fdefe9394b7550cb12f17024d7ed6375ff) 及 [B 组一行测试增量](wechat-due.patch)。可在审查分支运行 `git diff ee978608 654c80fd`。B 组累计差异已包含该断言，无需重复应用。

### 第四次复审后的兼容接口验证

- **A 组** 的 `GET /miniprogram/student/vocabulary-review/due` 现在和 `/today` 共用 `_review_for_client`。在网页点“忘了”且尚未订正时，用同一学生的同一批次分别读取两个接口。未带标记或传 `supports_forgot_correction=true` 时均隐藏忘词待订正，传 `supports_forgot_correction=1` 时仍可继续订正。旧端只读不清除新端状态。
- [跨设备回归测试](../../../tests/test_vocabulary_autonomous_review.py)逐一校验批次编号、是否需要订正、能否再次订正及已答和剩余数量。修改前只有 `/due` 的两种旧端请求失败，改后全部通过。`POST /continue` 仍要求 JSON 布尔真值。独立的 `/legacy-due` 只返回到期记录，不返回复习批次。
- **B 组** 仅在 `tests/test_vocabulary_forgot_client.js` 增加 `assert.equal(page.data.finished, false)`，确认从上一批继续后退出结算页。当前微信固定目录和仓库小程序均未发现 `/due` 调用。无法从这些文件判断所有已安装旧版的行为，未做真机或生产验证。

### 上一轮审查对照

上一轮基于 [3a28a654](https://github.com/KB77GG/studytracker/commit/3a28a6543cb1cc12837b514a03f803607d2e619b)，包含 [A 组接口和回归测试 c6738cf8](https://github.com/KB77GG/studytracker/commit/c6738cf871997abc06b0fca5f9894dfa173ba922) 与 [B 组两文件增量](wechat-continue.patch)。

### 第三次复审后在 Mac 核对的入口

微信固定树执行 `grep -rn 'vocabulary-review/' miniprogram`。首页摘要、任务预检和页面跳转不读取批次题目。以下四处 GET 原本都带 `supports_forgot_correction=1`。新增的客户端测试在模拟的 `wx.request` 处逐一核对页面和请求封装实际发送的参数。

| 学生操作 | 微信复习页入口 | 接口 |
| --- | --- | --- |
| 加载今日批次 | `fetchSession` | GET today |
| 重开结算结果待确认的页面 | `resumePendingSettlement` | GET sessions/{id} |
| 提交超时后找回原进度 | `requestCurrentSessionSnapshot` | GET sessions/{id} |
| 结算发现有未完成的题 | `recoverIncompleteSettlement` | GET sessions/{id} |
| 从上一批结算页继续复习 | `continueReview` | POST sessions/{id}/continue |

最后一处 POST 也可能返回其他设备已开始的下一批。请按下面的顺序复测。

1. 微信停在第一批的结算页。用网页开始第二批，先答一道，再在中文选择题点“忘了”，暂不订正。
2. 旧微信点“继续复习”。此前这个入口会带回待订正状态。现在服务端只在响应中隐藏忘词订正，并相应更新已答、待答数量。未发送标记、字符串 `"true"`、数字 `1` 都按旧版处理。
3. 再用新版微信从上一批继续。请求体带布尔值 `supports_forgot_correction: true`，应进入第二批待订正题并显示中文选项，跳过前面已完成的题。旧端仅查看不会抹掉新端待订正状态。
4. 见[后端用例](../../../tests/test_vocabulary_autonomous_review.py)的 `test_continue_previous_batch_hides_cross_device_forgot_only_from_old_wechat` 和 B 组的 `test_vocabulary_forgot_client.js`。本机在修复前、后分别复现了旧端错误显示和修复后的新旧端分流。

### 已确认的学习流程和统计口径

- 阅读、听力、写作目标中的中文选择题，选错和“忘了”都保留点选订正。点对一次即可继续，订正仍有原来的两次尝试上限。短组也保留一次主问题再测。首答计分，订正和再测不补分。
- 综合目标中，完成订正的题进入主问题再测，无需等中间再做五题。关联维度补测保留间隔和次数限制。再次忘词、订正机会用完等仍可标为薄弱并安排复习。不会因首次答错就强制标记所有这些词。
- 在同一份一词两题的合成数据上，对比 `a069861c` 和本轮的再测安排。第一题答错并订正，此后均答对。两种情况首答都是 1/2。组末再测从 0 变 1，`deferred_review_count` 从 1 变 0，`weak_word_ids` 的词数从 1 变 0。按切换时间分开比较，待复习和薄弱词数下降不能直接说明首答表现提高。统计代码没有在本轮调整。
- 未改语境题不同干扰项之间的近义筛选。与正确答案重合或相包含的完整义项仍会被排除，缺乏字面重合的近义词仍有局限。

### 前几轮对照

- 上轮 [A 组代码 ce2801b9](https://github.com/KB77GG/studytracker/commit/ce2801b9680516b167464e413f537f7422765d81) 和 [B 组四文件增量](wechat-compat.patch) 以 `a069861c` 为基线，已覆盖此前的选义与忘词订正改动。
- B 组基于微信开发者工具固定树 `d03a2749eb99cde041cdae18305b624956d46e90` 的任务前本地状态。完整候选仍在 Mac。请配对 A 组后端和 B 组微信页面复核，勿将这些补丁套用到 A 组简版小程序，也不要从简版上传。

## 第二次审查后的修复

| 复现场景 | 期望行为和测试入口 |
| --- | --- |
| 旧微信发送 `supports_correction: true` 后点“忘了” | 只声明普通错题订正能力的客户端继续旧流程，不触发新的中文输入框。微信首答新增独立字段 `supports_forgot_correction`，必须为布尔真，字符串不生效。网页适配层主动声明。见[学习接口](../../../tests/test_vocabulary_answer_contracts.py)和[复习测试](../../../tests/test_vocabulary_autonomous_review.py)。 |
| 新客户端点“忘了”后切到旧微信 | 新微信取队列、重进和超时恢复携带 `supports_forgot_correction=1`，复习结算也带布尔标记。旧版学习按兼容流程放行新增的待订正题，旧版自主复习 GET 只隐藏待忘词订正状态，不写库，可在结算时按旧流程完成。 |
| 语境选义出现同词或部分正确的选项 | [共享比较函数](../../../services/vocabulary_meaning_choices.py)用于新建普通及语境选义，排除规范化后同词头、共同义项和至少两字的完整中文义项相包含，例如“重要的”和“至关重要的”。保留“可见”和“不可见”一类直接否定对。语境题可用性预检同步更新。保留既有冻结选项和原判分规则。见[语境测试](../../../tests/test_vocabulary_context_availability.py)。 |
| 分组中选错比承认忘记更省事 | 新版分组学习的选义题选错和点“忘了”都要订正，包含语境选义。短组完成订正后也给一次主问题再测，关联维度另按原间隔处理。仅首答计分。见[分组测试](../../../tests/test_vocabulary_group_learning.py)。 |
| 再测重新订正覆盖第一次记录 | 首轮订正的答案、次数、判定和请求编号保存到已有审计记录的 `first_correction`。微信优先使用题目的 `correction_phase` 区分请求编号，避免把关联题首答当成再测。 |
| 旧页面提交过期的词义选项编号 | 形如 `meaning_` 加 16 位小写十六进制数字的未知编号返回 409 和当前题目。首答不计错，订正不消耗次数。普通文字答题仍兼容。 |
| 退出后重开未结算的复习批次 | 微信回归测试通过实际 `normalizeReviewQueue` 路径验证 `recall_cue` 和 `revealed_answer` 仍在。回想卡先显示提示，点开后再看答案。 |

## 学生点“忘了”后

1. [分组学习](../../../services/vocabulary_group_learning.py)和[自主复习](../../../services/vocabulary_autonomous_review.py)的首答都记为未掌握。单独声明支持忘词订正的新版客户端立即展示正确答案和订正操作。未完成前不能跳题，刷新或恢复同一请求也能找回待订正状态。每次最多订正两次，达到上限仍可往下走。旧客户端未声明支持时保留原流程，不重开历史成绩。
2. 学习组末做一次不改分的再测，短组也能再见到这个词。再测移动中文选项的位置，编号不变。再点“忘了”仍可订正，之后不循环出同一题。
3. 自主复习在本批结算前给有可用提示的忘词显示“再想一次”。先回想，再翻看答案。它不写新答题记录，不增加分数，不替代后续的间隔复习。关闭页面后重进未结算批次可能再次看到这张卡。

## 第一次审查的修复与保留限制

| 风险 | 本轮处理与验证入口 |
| --- | --- |
| 长释义首答或订正失败，结算卡住 | 词义选择优先发送服务端选项编号。兼容旧客户端发送的完整冻结释义及其显示文本。其他超过 200 字的输入仍受限制。见[接口回归](../../../tests/test_vocabulary_answer_contracts.py)。 |
| 同词不同词性、旧听音题无词头 | [出题逻辑](../../../services/vocabulary_mastery.py)比较规范化词头，缺词头时按原词 ID 从本册补齐，只保留原题正确释义。 |
| 干扰项有共同义项 | 按[现有义项拆分规则](../../../dictation_answers.py)排除交集，包含部分交集。没有字面重合的近义表达仍需人工检查。 |
| 小词书只有一两个选项 | 生成选项时先用本册，若合格干扰项不足两项，用内置基础词义补足，目标共四项。未跨班级读取其他词书。已冻结选项的旧题沿用原题。 |
| 旧题选项 ID 判错 | 展示和提交均复用旧题重建逻辑。正确项编号不依赖干扰项排序。首答和订正存可读文字，历史记录不重判。 |
| 点选和手输混在一起 | 后端验证过词义选项编号后将作答方式记为 `choice`。旧客户端只发文字时无法可靠区分点选与手输，保留原方式。跟进台合计、试点统计和任务通过线保持原口径。四选一随机猜中率为 25%，首答正确仍按原规则推进。 |

## 验证和上线顺序

- A 组本机 `../../.venv/bin/python -B -m unittest discover -s tests -p 'test*vocabulary*.py'` 542 项、`node --test tests/test*.js` 740 项及听写答案单测 13 项通过。此前 Chromium、WebKit 的普通和减少动态效果模式均通过合成页面测试，覆盖 320 像素窄屏点“忘了”、订正与隐藏答案后翻看。
- B 组本机 Node 91 项、Python 20 项、本轮复习页 WXML 编译及 JavaScript 未定义变量检查通过。用微信选项处理函数把普通及 700 字释义的首答和订正编号交给 A 组判分，看词和听音的新旧题共八组通过。尚未真机或生产验收。
- 获授权后先部署匹配的后端和网页，确认新旧题均返回选项、长释义提交与订正成功、“忘了”能恢复，并用仅发普通订正标记的旧客户端复核不会弹出新的输入框。再从微信固定目录重新编译、真机核验，获授权后上传、提审、发布。**小程序先于后端发布会造成旧复习题缺选项或旧题编号误判。**
- 尚无生产切换时间。实际发布时分别记录后端上线和微信正式发布的北京时间，跨版本分析时分开看已识别的点选和旧版文字记录。进行中的任务可能跨越两种答题方式。

## B 组 · 微信固定目录的五轮累计差异

```diff
--- a/miniprogram/pages/student/vocabulary-learning/index.js
+++ b/miniprogram/pages/student/vocabulary-learning/index.js
@@ -2,12 +2,15 @@
 const { request } = require('../../../utils/request.js')
 const { pageLoadError } = require('../../../utils/page-load.js')
 const { createReliableAudioPlayer } = require('../../../utils/dictation-audio.js')
 const {
     buildMeaningChoiceOptions,
-    contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
     safeAnswerDisplay,
+    meaningSubmissionValue,
     selectedOptionLabel
 } = require('../../../utils/vocabulary-interaction.js')
 const { normalizeAnswerFeedback } = require('../../../utils/vocabulary-feedback.js')
 const { createVocabularyPerformanceTracker } = require('../../../utils/vocabulary-performance.js')
 const {
@@ -72,10 +75,11 @@
         submittedAnswer: '',
         responseKind: 'answer',
         correctAnswer: '',
         answerFeedback: null,
         correctionRequired: false,
+        correctionOptions: null,
         correctionCompleted: false,
         correctionInputValue: '',
         correctionPlaceholder: '请重新输入正确答案',
         correctionPrompt: '请重新输入正确答案',
         correctionHasInput: false,
@@ -211,11 +215,11 @@
         if (!this._learningDeadlineTimers) return
         Array.from(this._learningDeadlineTimers).forEach((entry) => entry.cancel())
     },

     queueUrl() {
-        return `/miniprogram/student/tasks/${this.data.taskId}/vocabulary-queue?supports_correction=1`
+        return `/miniprogram/student/tasks/${this.data.taskId}/vocabulary-queue?supports_correction=1&supports_forgot_correction=1`
     },

     fetchTaskAccess() {
         const accessVersion = Number(this._learningAccessRequestVersion || 0) + 1
         this._learningAccessRequestVersion = accessVersion
@@ -358,11 +362,11 @@
     applyQueue(queue) {
         const familiarity = Array.isArray(queue.familiarity) ? queue.familiarity : []
         const firstUnviewed = familiarity.findIndex((item) => !item.viewed)
         const displayIndex = firstUnviewed >= 0 ? firstUnviewed : Math.max(0, familiarity.length - 1)
         const question = queue.current_question || null
-        const isMeaningChoice = !!question && question.mode === 'audio_to_zh'
+        const isMeaningChoice = isMeaningQuestion(question)
         const meaningOptions = isMeaningChoice
             ? buildMeaningChoiceOptions(question, familiarity)
             : []
         const isFinished = !!queue.completed
         const isLastFamiliarity = queue.phase === 'familiarity'
@@ -375,10 +379,13 @@
             : baseProgressTotal
         const groupPosition = queue.phase === 'familiarity'
             ? displayIndex + 1
             : Math.min(baseProgressCompleted + 1, Math.max(1, baseProgressTotal))
         const correctionRequired = !!queue.correction_required || !!(question && question.correction)
+        const correctingRetry = correctionRequired && question.correction_phase === 'retry'
+        const correctionKind = correctionRequired && (correctingRetry
+            ? question.retry_response_kind : question.first_response_kind)
         const fallbackFeedback = correctionRequired
             ? normalizeAnswerFeedback({}, this.feedbackFallback(question))
             : null
         if (this._learningTrace) {
             this._learningTrace.setMetric('returned_words', familiarity.length)
@@ -417,21 +424,23 @@
             familiarityConfirming: false,
             familiarityEntering: false,
             currentQuestion: question,
             answerRenderEpoch: Number(this.data.answerRenderEpoch || 0) + 1,
             isMeaningChoice,
+            correctionOptions: isMeaningChoice ? meaningOptions
+                : (isMeaningCorrection(question) ? this.answerOptions(question) : null),
             meaningOptions,
             inputValue: '',
             selectedOption: '',
             showResult: correctionRequired,
             isCorrect: correctionRequired ? !!question.first_is_correct : false,
             submittedAnswer: correctionRequired
-                ? (isForgotResponse({ first_response_kind: question.first_response_kind })
+                ? (correctionKind === 'forgot'
                     ? '忘了'
-                    : safeAnswerDisplay(question.first_answer, this.answerOptions(question)))
+                    : safeAnswerDisplay(correctingRetry ? question.retry_answer : question.first_answer, this.answerOptions(question)))
                 : '',
-            responseKind: correctionRequired && question.first_response_kind === 'forgot' ? 'forgot' : 'answer',
+            responseKind: correctionKind === 'forgot' ? 'forgot' : 'answer',
             correctAnswer: correctionRequired
                 ? safeAnswerDisplay(question.revealed_answer, this.answerOptions(question), '暂无法显示正确答案')
                 : '',
             answerFeedback: fallbackFeedback,
             correctionRequired,
@@ -678,11 +687,11 @@

     answerValue() {
         const question = this.data.currentQuestion || {}
         if (question.mode === 'context_choice') return this.data.selectedOption
         if (this.data.isMeaningChoice) {
-            return selectedOptionLabel(this.data.meaningOptions, this.data.selectedOption)
+            return meaningSubmissionValue(this.data.meaningOptions, this.data.selectedOption)
         }
         return String(this.data.inputValue || '').trim()
     },

     feedbackFallback(question) {
@@ -696,19 +705,18 @@
         const snapshot = question && question.question
         return snapshot && Array.isArray(snapshot.options) ? snapshot.options : []
     },

     correctionPlaceholder(question) {
-        const mode = String(question && question.mode || '')
-        return mode === 'en_to_zh' || mode === 'audio_to_zh'
-            ? '请重新输入正确释义'
+        return isMeaningCorrection(question)
+            ? '请选择正确释义'
             : '请重新输入正确单词'
     },

     correctionPrompt(question) {
         const mode = String(question && question.mode || '')
-        if (mode === 'context_choice') {
+        if (mode === 'context_choice' && !isMeaningCorrection(question)) {
             const prompt = question && question.question && question.question.prompt
             const target = String(prompt && prompt.target_word || '').trim()
             return target ? `请重新输入目标词“${target}”` : '请重新输入目标词'
         }
         return this.correctionPlaceholder(question)
@@ -767,11 +775,11 @@
                 this.setData({ submitting: false })
                 wx.showToast({ title: '本题已保存，先完成今日复习', icon: 'none' })
                 this.redirectToReview()
                 return true
             }
-            if ((queue.completed && queue.settlement) || (!isForgotResponse(saved) && (queue.completed || saved.correction_required))) {
+            if ((queue.completed && queue.settlement) || saved.correction_required || (!isForgotResponse(saved) && queue.completed)) {
                 this.applyQueue(queue)
             } else {
                 this.applyLearningAnswerResult(pending.question, saved, pending.answer)
             }
             wx.showToast({
@@ -833,10 +841,11 @@
             dimension: question.dimension,
             answer,
             attempt_id: attemptId,
             retry,
             supports_correction: true,
+            supports_forgot_correction: true,
             input_mode: 'native'
         }
         if (responseKind === 'forgot') postData.response_kind = 'forgot'
         this.setData({ submitting: true })
         return this.requestWithDeadline(() => request('/dictation/submit', {
@@ -848,10 +857,14 @@
             if (!res || !res.ok) throw (res || new Error('vocabulary_group_answer_failed'))
             this.applyLearningAnswerResult(question, res, answer)
         }).catch((err) => {
             if (err && err.pageUnloaded) return
             console.warn('submit vocabulary group answer failed', err)
+            if (err && err.error === 'question_not_current' && err.state && err.state.current_question) {
+                wx.showToast({ title: '题目已更新，请重新选择', icon: 'none' })
+                return this.fetchQueue()
+            }
             if (shouldRecoverLearningAnswer(err)) return this.recoverLearningAnswer(pending, true)
             if (!this.handleMutationError(err)) wx.showToast({ title: '提交失败，请重试', icon: 'none' })
         }).finally(() => {
             if (this.isLearningPageActive()) this.setData({ submitting: false })
         })
@@ -866,11 +879,23 @@
         if (!matchesAnswerEvent(event, question, 'learningQuestionId',
             question.learning_question_id, this.data.answerRenderEpoch)) return
         return this.fetchQueue()
     },

+    selectCorrectionOption(e) {
+        const question = this.data.currentQuestion
+        if (!question || this.data.readOnly || !this.data.correctionRequired || this.data.correctionSubmitting) return
+        if (!matchesAnswerEvent(e, question, 'learningQuestionId',
+            question.learning_question_id, this.data.answerRenderEpoch)) return
+        const data = e.currentTarget.dataset
+        if (Number(data.count) !== this.data.correctionCount
+            || !selectedOptionLabel(this.data.correctionOptions, data.id)) return
+        this.setData({ correctionInputValue: String(data.id), correctionHasInput: true })
+    },
+
     onCorrectionInput(e) {
+        if (this.data.correctionOptions) return
         if (this.data.readOnly || this.data.correctionCompleted || this.data.correctionSubmitting) return
         const value = (e && e.detail && e.detail.value) || ''
         this.setData({
             correctionInputValue: value,
             correctionHasInput: String(value).trim().length > 0
@@ -884,17 +909,21 @@
             || !this.data.correctionRequired
             || this.data.correctionSubmitting
             || !question.learning_question_id
         ) return
         const typedAnswer = String(this.data.correctionInputValue || '').trim()
-        const answer = contextCorrectionSubmissionValue(question, typedAnswer, this.data.correctAnswer)
-        if (!typedAnswer) {
+        const answer = correctionSubmissionValue(
+            question, typedAnswer, this.data.correctAnswer, this.data.correctionOptions
+        )
+        if (!answer) {
             wx.showToast({ title: '请先完成纠正', icon: 'none' })
             return
         }
         const correctionNumber = Number(question.correction_count || this.data.correctionCount || 0) + 1
-        const attemptId = `vocabulary-group-correction:${this.data.taskId}:${question.learning_question_id}:${correctionNumber}`
+        const slot = question.correction_phase || (question.remediation_kind ? 'first' : this.data.phase)
+        const phase = slot === 'retry' ? 'retry:' : ''
+        const attemptId = `vocabulary-group-correction:${this.data.taskId}:${question.learning_question_id}:${phase}${correctionNumber}`
         this.setData({ correctionSubmitting: true })
         this.requestWithDeadline(() => request(`/miniprogram/student/tasks/${this.data.taskId}/vocabulary-learning/correction`, {
             method: 'POST',
             timeout: LEARNING_MUTATION_TIMEOUT_MS,
             data: this.correctionRequestData(question, answer, attemptId)
@@ -961,10 +990,11 @@
             !this.data.showResult
             || this.data.isCorrect
             || this.data.responseKind === 'forgot'
             || this.data.appealSubmitting
             || this.data.appealSubmitted
+            || this.data.isMeaningChoice
             || question.mode === 'context_choice'
             || !question.word_id
             || !answer
         ) return
         wx.showModal({
--- a/miniprogram/pages/student/vocabulary-learning/index.wxml
+++ b/miniprogram/pages/student/vocabulary-learning/index.wxml
@@ -100,11 +100,11 @@
     <block wx:elif="{{currentQuestion}}">
       <view class="card question-card">
         <text class="question-kind">{{phaseLabel}}</text>
         <block wx:if="{{currentQuestion.mode === 'en_to_zh'}}">
           <text class="prompt-word">{{currentQuestion.question.prompt.word}}</text>
-          <text class="mode-copy">看英文 · 写中文释义</text>
+          <text class="mode-copy">看英文 · 选择中文释义</text>
         </block>
         <block wx:elif="{{currentQuestion.mode === 'zh_to_en'}}">
           <text class="prompt-meaning">{{currentQuestion.question.prompt.meaning}}</text>
           <text class="mode-copy">看中文 · 写英文表达</text>
         </block>
@@ -115,17 +115,10 @@
             </button>
             <text class="audio-label">{{audioButtonLabel}}</text>
           </view>
           <text class="mode-copy">{{currentQuestion.question.answer_type === 'numeric' ? (currentQuestion.question.prompt.instruction || '听音 · 输入数字、日期或号码') : (currentQuestion.mode === 'audio_to_en' ? '听音 · 拼写英文表达' : '听音 · 选择中文释义')}}</text>
           <text class="hint" wx:if="{{currentQuestion.question.answer_type === 'numeric' && currentQuestion.question.prompt.input_hint}}">{{currentQuestion.question.prompt.input_hint}}</text>
-          <view class="options" wx:if="{{isMeaningChoice && !showResult}}">
-            <view wx:for="{{meaningOptions}}" wx:key="id"
-                  class="option {{selectedOption === item.id ? 'selected' : ''}}"
-                  bindtap="selectOption" data-id="{{item.id}}"
-                  data-learning-question-id="{{currentQuestion.learning_question_id}}"
-                  data-question-id="{{currentQuestion.question_id}}" data-render-epoch="{{answerRenderEpoch}}">{{item.label}}</view>
-          </view>
         </block>
         <block wx:elif="{{currentQuestion.mode === 'context_choice'}}">
           <text class="prompt-copy">{{currentQuestion.question.prompt.instruction}}</text>
           <text class="target-word" wx:if="{{currentQuestion.question.prompt.target_word}}">目标词：{{currentQuestion.question.prompt.target_word}}</text>
           <text class="sentence" wx:if="{{currentQuestion.question.prompt.sentence}}">{{currentQuestion.question.prompt.sentence}}</text>
@@ -144,10 +137,17 @@
             <text class="translation-label">{{currentQuestion.question.prompt.translation_label || '中文提示'}}</text>
             <text class="translation">{{currentQuestion.question.prompt.translation}}</text>
           </view>
         </block>

+        <view class="options" wx:if="{{isMeaningChoice && !showResult}}">
+          <view wx:for="{{meaningOptions}}" wx:key="id"
+                class="option {{selectedOption === item.id ? 'selected' : ''}}"
+                bindtap="selectOption" data-id="{{item.id}}"
+                data-learning-question-id="{{currentQuestion.learning_question_id}}"
+                data-question-id="{{currentQuestion.question_id}}" data-render-epoch="{{answerRenderEpoch}}">{{item.label}}</view>
+        </view>
         <input wx:if="{{!showResult && !isMeaningChoice && currentQuestion.mode !== 'context_choice'}}"
                class="answer-input" value="{{inputValue}}" bindinput="onInput"
                bindconfirm="submitAnswer" data-learning-question-id="{{currentQuestion.learning_question_id}}"
                data-question-id="{{currentQuestion.question_id}}" data-render-epoch="{{answerRenderEpoch}}"
                confirm-type="done" placeholder="{{currentQuestion.question.answer_type === 'numeric' ? '输入听到的答案，保留必要符号' : '输入答案'}}"
@@ -158,19 +158,26 @@
             <image wx:else class="result-icon" src="/images/icons/vocabulary-xmark-outline.svg" mode="aspectFit" />
             <text>{{responseKind === 'forgot' ? '已记为未掌握' : (isCorrect ? '答对了' : (phase === 'retry' ? '仍需巩固' : '首答需要加强'))}}</text>
           </view>
           <text class="result-line">你的答案：{{submittedAnswer}}</text>
           <text class="result-line">正确答案：{{correctAnswer}}</text>
-          <text wx:if="{{responseKind === 'forgot'}}" class="result-line">已记为未掌握，后续仍会复习。请看过答案再继续。</text>
+          <text wx:if="{{responseKind === 'forgot'}}" class="result-line">已记为未掌握，后续仍会复习。{{correctionRequired ? '请先订正，订正不改变首答成绩。' : ''}}</text>
         </view>
         <view wx:if="{{showResult && correctionRequired}}" class="correction-panel">
           <text class="correction-title">立即纠正（不计正式题）</text>
           <text class="correction-copy">第 {{(correctionCount || 0) + 1}} / {{correctionMaxAttempts || 2}} 次</text>
-          <text class="correction-copy">{{correctionPrompt}}；纠正不计正式题，之后系统会延迟重测原维度。</text>
+          <text class="correction-copy">稍后会再次考查这道题。</text>
           <text class="correction-wrong" wx:if="{{correctionCount > 0 && correctionIsCorrect === false}}">这次纠正仍不正确，请再试一次；达到上限后会安全转入后续复习。</text>
           <text class="correction-prompt">{{correctionPrompt}}</text>
-          <input class="correction-input" value="{{correctionInputValue}}"
+          <view class="options" wx:if="{{correctionOptions}}">
+            <view wx:for="{{correctionOptions}}" wx:key="id"
+                  class="option {{correctionInputValue === item.id ? 'selected' : ''}}"
+                  bindtap="selectCorrectionOption" data-count="{{correctionCount}}" data-id="{{item.id}}"
+                  data-learning-question-id="{{currentQuestion.learning_question_id}}"
+                  data-question-id="{{currentQuestion.question_id}}" data-render-epoch="{{answerRenderEpoch}}">{{item.label}}</view>
+          </view>
+          <input wx:else class="correction-input" value="{{correctionInputValue}}"
                  bindinput="onCorrectionInput" bindconfirm="submitCorrection"
                  confirm-type="done" placeholder="{{correctionPrompt}}"
                  placeholder-style="color: #9AA3AE;" />
           <button class="primary-btn correction-btn {{correctionSubmitting ? 'is-loading' : ''}}" bindtap="submitCorrection"
                   disabled="{{correctionSubmitting || !correctionHasInput}}">
@@ -179,11 +186,11 @@
         </view>
         <view wx:if="{{showResult && correctionCompleted}}" class="correction-done">
           {{correctionExhausted ? '纠正次数已达上限，已标记为待后续复习。' : '正确纠正已记录，不计入正式题；后续会按间隔再次检查。'}}
         </view>
         <button
-          wx:if="{{showResult && responseKind !== 'forgot' && !isCorrect && currentQuestion.mode !== 'context_choice'}}"
+          wx:if="{{showResult && responseKind !== 'forgot' && !isCorrect && !isMeaningChoice && currentQuestion.mode !== 'context_choice'}}"
           class="answer-appeal-btn"
           bindtap="submitAnswerAppeal"
           disabled="{{appealSubmitting || appealSubmitted}}"
         >
           {{appealSubmitting ? '提交中…' : (appealSubmitted ? '已提交人工审核' : '判分有疑问？申诉')}}
@@ -204,15 +211,15 @@
                 data-learning-question-id="{{currentQuestion.learning_question_id}}" data-question-id="{{currentQuestion.question_id}}"
                 data-render-epoch="{{answerRenderEpoch}}" disabled="{{submitting || finishing || correctionSubmitting}}">
           {{submitting ? '保存中…' : '提交答案'}}
         </button>
       </view>
-      <text wx:if="{{!showResult && supportsForgotResponse}}" class="forgot-note">点“忘了”会显示答案、记为未掌握，并安排后续复习</text>
+      <text wx:if="{{!showResult && supportsForgotResponse}}" class="forgot-note">点“忘了”会记为未掌握，显示答案并提示订正</text>
       <button wx:if="{{showResult}}" class="primary-btn next-question-btn" bindtap="continueAfterResult"
               data-learning-question-id="{{currentQuestion.learning_question_id}}" data-question-id="{{currentQuestion.question_id}}"
               data-render-epoch="{{answerRenderEpoch}}" disabled="{{submitting || finishing || appealSubmitting || correctionRequired}}">
-        {{correctionRequired ? '先完成纠正' : (responseKind === 'forgot' ? '看过答案，继续' : '下一题')}}
+        {{correctionRequired ? '先完成纠正' : (responseKind === 'forgot' && !correctionCompleted ? '看过答案，继续' : '下一题')}}
       </button>
       <text class="hint" wx:if="{{phase === 'retry'}}">错题至少完成一次纠正性重试；再次答错也不会无限循环。</text>
     </block>
   </block>

--- a/miniprogram/pages/student/vocabulary-review/index.js
+++ b/miniprogram/pages/student/vocabulary-review/index.js
@@ -10,12 +10,15 @@
     findReviewItem,
     mergeAnswerResult
 } = require('../../../utils/vocabulary-review-submit.js')
 const {
     buildMeaningChoiceOptions,
-    contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
     safeAnswerDisplay,
+    meaningSubmissionValue,
     selectedOptionLabel
 } = require('../../../utils/vocabulary-interaction.js')
 const { normalizeAnswerFeedback } = require('../../../utils/vocabulary-feedback.js')
 const { createVocabularyPerformanceTracker } = require('../../../utils/vocabulary-performance.js')
 const { normalizeReviewQueue } = require('../../../utils/vocabulary-review-normalize.js')
@@ -64,10 +67,12 @@
         correctAnswer: '',
         submittedAnswer: '',
         responseKind: 'answer',
         answerFeedback: null,
         correctionRequired: false,
+        recallCard: null,
+        correctionOptions: null,
         correctionCompleted: false,
         correctionInputValue: '',
         correctionPlaceholder: '请重新输入正确答案',
         correctionPrompt: '请重新输入正确答案',
         correctionHasInput: false,
@@ -229,11 +234,11 @@
     resumePendingSettlement(marker) {
         const token = encodeURIComponent(marker.sessionToken)
         const url = `/miniprogram/student/vocabulary-review/sessions/${marker.sessionId}?session_token=${token}`
         this.setData({ loading: true, loadError: '', conflictingReviewMode: '' })
         return this.requestWithDeadline(
-            () => request(url, { timeout: REVIEW_LOAD_TIMEOUT_MS }),
+            () => request(url, { timeout: REVIEW_LOAD_TIMEOUT_MS, data: { supports_forgot_correction: 1 } }),
             REVIEW_LOAD_TIMEOUT_MS,
             'review_pending_settlement'
         ).then((res) => {
             if (!this.isReviewPageActive()) return
             if (!res || !res.ok || String(res.session_id) !== String(marker.sessionId)) {
@@ -297,11 +302,11 @@
     fetchSession() {
         this.setData({ loading: true, loadError: '', conflictingReviewMode: '' })
         const url = `/miniprogram/student/vocabulary-review/today${this.sessionQuery()}`
         if (this._reviewTrace) this._reviewTrace.mark('request_start', { endpoint: 'today' })
         return this.requestWithDeadline(
-            () => request(url, { timeout: REVIEW_LOAD_TIMEOUT_MS }),
+            () => request(url, { timeout: REVIEW_LOAD_TIMEOUT_MS, data: { supports_forgot_correction: 1 } }),
             REVIEW_LOAD_TIMEOUT_MS,
             'review_load'
         )
             .then((res) => {
                 if (!this.isReviewPageActive()) return
@@ -344,10 +349,11 @@
                     })
                 }
                 this.setData({
                     loading: false,
                     empty: !!res.empty || items.length === 0,
+                    recallCard: null,
                     sessionId: res.session_id || null,
                     sessionToken: res.session_token || '',
                     queueToken: res.queue_token || '',
                     supportsForgotResponse: res.supports_forgot_response === true,
                     totalCount: items.length,
@@ -389,11 +395,11 @@
         options = options || {}
         const item = this.queueItemAt(index)
         if (!item) return
         const answered = !!item.first_attempt_id
         const correctionRequired = !!item.correction_required
-        const isMeaningChoice = item.mode === 'audio_to_zh'
+        const isMeaningChoice = isMeaningQuestion(item)
         const meaningOptions = isMeaningChoice
             ? buildMeaningChoiceOptions(item, [])
             : []
         const answerFeedback = answered
             ? normalizeAnswerFeedback({ answer_feedback: item.answer_feedback })
@@ -406,10 +412,12 @@
             stageLabel: `阶段 ${Number(item.stage || 0) + 1}`,
             inputValue: answered && item.first_answer ? item.first_answer : (options.inputValue || ''),
             selectedOption: answered ? (item.revealed_answer_option_id || '') : (options.selectedOption || ''),
             meaningOptions,
             isMeaningChoice,
+            correctionOptions: isMeaningChoice ? meaningOptions
+                : (isMeaningCorrection(item) ? this.answerOptions(item) : null),
             currentDimensionLabel: DIMENSION_LABELS[item.dimension] || '词汇复习',
             showResult: answered,
             isCorrect: !!item.first_is_correct,
             correctAnswer: answered
                 ? safeAnswerDisplay(item.revealed_answer_option_id || item.revealed_answer, answerOptions, '暂无法显示正确答案')
@@ -418,11 +426,11 @@
                 ? (isForgotResponse(item) ? '忘了' : safeAnswerDisplay(item.first_answer, answerOptions))
                 : '',
             responseKind: isForgotResponse(item) ? 'forgot' : 'answer',
             answerFeedback,
             correctionRequired,
-            correctionCompleted: answered && !correctionRequired && !isForgotResponse(item),
+            correctionCompleted: answered && !correctionRequired && (!isForgotResponse(item) || item.correction_count > 0),
             correctionInputValue: '',
             correctionPlaceholder: this.correctionPlaceholder(item),
             correctionPrompt: this.correctionPrompt(item),
             correctionHasInput: false,
             correctionSubmitting: false,
@@ -458,19 +466,18 @@
         const snapshot = item && item.question
         return snapshot && Array.isArray(snapshot.options) ? snapshot.options : []
     },

     correctionPlaceholder(item) {
-        const mode = String(item && item.mode || '')
-        return mode === 'en_to_zh' || mode === 'audio_to_zh'
-            ? '请重新输入正确释义'
+        return isMeaningCorrection(item)
+            ? '请选择正确释义'
             : '请重新输入正确单词'
     },

     correctionPrompt(item) {
         const mode = String(item && item.mode || '')
-        if (mode === 'context_choice') {
+        if (mode === 'context_choice' && !isMeaningCorrection(item)) {
             const prompt = item && item.question && item.question.prompt
             const target = String(prompt && prompt.target_word || '').trim()
             return target ? `请重新输入目标词“${target}”` : '请重新输入目标词'
         }
         return this.correctionPlaceholder(item)
@@ -549,11 +556,23 @@
             item.review_item_id, this.data.answerRenderEpoch)) return
         const optionId = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id
         if (optionId) this.setData({ selectedOption: String(optionId) })
     },

+    selectCorrectionOption(e) {
+        const item = this.data.currentItem
+        if (!item || !this.data.correctionRequired || this.data.correctionSubmitting) return
+        if (!matchesAnswerEvent(e, item, 'reviewItemId',
+            item.review_item_id, this.data.answerRenderEpoch)) return
+        const data = e.currentTarget.dataset
+        if (Number(data.count) !== this.data.correctionCount
+            || !selectedOptionLabel(this.data.correctionOptions, data.id)) return
+        this.setData({ correctionInputValue: String(data.id), correctionHasInput: true })
+    },
+
     onCorrectionInput(e) {
+        if (this.data.correctionOptions) return
         if (!this.data.correctionRequired || this.data.correctionSubmitting) return
         const value = (e && e.detail && e.detail.value) || ''
         this.setData({
             correctionInputValue: value,
             correctionHasInput: String(value).trim().length > 0
@@ -562,11 +581,11 @@

     answerValue() {
         const item = this.data.currentItem || {}
         if (item.mode === 'context_choice') return this.data.selectedOption
         if (this.data.isMeaningChoice) {
-            return selectedOptionLabel(this.data.meaningOptions, this.data.selectedOption)
+            return meaningSubmissionValue(this.data.meaningOptions, this.data.selectedOption)
         }
         return String(this.data.inputValue || '').trim()
     },

     correctionValue() {
@@ -596,11 +615,11 @@
                 this.answerOptions(updatedItem),
                 '暂无法显示正确答案'
             ),
             answerFeedback,
             correctionRequired: !!updatedItem.correction_required,
-            correctionCompleted: !updatedItem.correction_required && !isForgotResponse(updatedItem),
+            correctionCompleted: !updatedItem.correction_required && (!isForgotResponse(updatedItem) || updatedItem.correction_count > 0),
             correctionIsCorrect: updatedItem.correction_is_correct === true,
             correctionCount: Number(updatedItem.correction_count || 0),
             correctionMaxAttempts: Number(updatedItem.correction_max_attempts || 2),
             correctionExhausted: !!updatedItem.correction_exhausted
         })
@@ -652,11 +671,11 @@
                     Number(this.reviewRecoveryRequestTimeoutMs) || REVIEW_RECOVERY_REQUEST_TIMEOUT_MS,
                     remainingMs
                 )
             )
             return this.requestWithDeadline(
-                () => request(url, { timeout: requestTimeoutMs }),
+                () => request(url, { timeout: requestTimeoutMs, data: { supports_forgot_correction: 1 } }),
                 remainingMs,
                 'review_recovery'
             )
         }
         if (this.data.sessionId && this.data.sessionToken) {
@@ -759,11 +778,11 @@
                 ? correctedReviewItem(snapshotItems, pending.reviewItemId, pending.attemptId)
                 : answeredReviewItem(snapshotItems, pending.reviewItemId)
             this.applySessionSnapshot(
                 res,
                 pending.reviewItemId,
-                recoveredItem && !savedItem ? {
+                recoveredItem && !savedItem && failure.code !== 'review_question_changed' ? {
                     inputValue: pending.answer,
                     selectedOption: pending.selectedOption
                 } : {}
             )
             if (savedItem) {
@@ -855,10 +874,11 @@
             sense_id: item.sense_id,
             dimension: item.dimension,
             answer,
             attempt_id: attemptId,
             supports_correction: true,
+            supports_forgot_correction: true,
             input_mode: 'native'
         }
         if (responseKind === 'forgot') postData.response_kind = 'forgot'
         return this.requestWithDeadline(() => request(answerRequestUrl, {
             method: 'POST',
@@ -878,15 +898,17 @@

     submitCorrection() {
         const item = this.data.currentItem
         if (!item || !this.data.correctionRequired || this.data.correctionSubmitting) return
         const typedAnswer = this.correctionValue()
-        if (!typedAnswer) {
-            wx.showToast({ title: '请输入纠正答案', icon: 'none' })
+        const answer = correctionSubmissionValue(
+            item, typedAnswer, this.data.correctAnswer, this.data.correctionOptions
+        )
+        if (!answer) {
+            wx.showToast({ title: '请先完成纠正', icon: 'none' })
             return
         }
-        const answer = contextCorrectionSubmissionValue(item, typedAnswer, this.data.correctAnswer)
         const correctionNumber = Number(item.correction_count || this.data.correctionCount || 0) + 1
         const attemptId = buildReviewCorrectionAttemptId(
             this.data.sessionId,
             item.review_item_id,
             correctionNumber
@@ -923,10 +945,11 @@
             const updatedItem = Object.assign({}, item, {
                 correction_required: !!res.correction_required,
                 correction_attempt_id: res.correction_attempt_id || attemptId,
                 correction_is_correct: res.correction_is_correct,
                 correction_answer: res.student_answer || answer,
+                recall_cue: res.recall_cue,
                 correction_count: Number(res.correction_count || correctionNumber),
                 correction_max_attempts: Number(res.correction_max_attempts || 2),
                 correction_retry_allowed: !!res.correction_retry_allowed,
                 correction_exhausted: !!res.correction_exhausted,
                 deferred_to_review: !!res.deferred_to_review
@@ -984,11 +1007,11 @@
         const token = encodeURIComponent(this.data.sessionToken)
         // Recover this frozen batch only. A failed GET must not claim a new
         // batch through /today or silently treat this one as completed.
         return this.requestWithDeadline(() => request(
             `/miniprogram/student/vocabulary-review/sessions/${sessionId}?session_token=${token}`,
-            { timeout: REVIEW_RECOVERY_REQUEST_TIMEOUT_MS }
+            { timeout: REVIEW_RECOVERY_REQUEST_TIMEOUT_MS, data: { supports_forgot_correction: 1 } }
         ), REVIEW_RECOVERY_DEADLINE_MS, 'review_settlement_recovery').then((res) => {
             if (!this.isReviewPageActive()) return
             if (!res || !res.ok || String(res.session_id) !== String(sessionId)) {
                 throw new Error('review_settlement_recovery_failed')
             }
@@ -1005,27 +1028,55 @@
             if (!this.isReviewPageActive() || (err && err.pageUnloaded)) return
             wx.showToast({ title: '复习进度同步失败，请重试', icon: 'none' })
         })
     },

+    showRecallCard(index, revealed) {
+        const cards = this._recallCards
+        const item = cards[index]
+        this.setData({ recallCard: {
+            key: `${this.data.sessionId}:${index}:${Number(revealed)}`,
+            index,
+            total: cards.length,
+            cue: item.recall_cue,
+            answer: revealed ? item.revealed_answer : ''
+        } })
+    },
+
+    advanceRecall(event) {
+        const card = this.data.recallCard
+        if (!card || this.data.settling || event.currentTarget.dataset.key !== card.key) return
+        if (!card.answer) return this.showRecallCard(card.index, true)
+        if (card.index + 1 < card.total) return this.showRecallCard(card.index + 1, false)
+        this._recalledSession = this.data.sessionId
+        this.setData({ recallCard: null })
+        return this.settle()
+    },
+
     settle() {
         if (this.data.submitting || this.data.correctionSubmitting || this.data.settling || this.data.finished || !this.data.sessionId) return
         const pendingIndex = this.queueItems().findIndex((item) => !item.first_attempt_id || item.correction_required)
         if (pendingIndex >= 0) {
             this.showItem(pendingIndex)
             wx.showToast({ title: '还有未完成的词，已为你定位', icon: 'none' })
             return
+        }
+        if (this.data.recallCard) return
+        if (this._recalledSession !== this.data.sessionId) {
+            this._recallCards = this.queueItems().filter(item => item.recall_cue && item.revealed_answer)
+            if (this._recallCards.length) return this.showRecallCard(0, false)
         }
         this.savePendingSettlement()
         this.setData({ settling: true })
         return this.requestWithDeadline(() => request(`/miniprogram/student/vocabulary-review/sessions/${this.data.sessionId}/settle`, {
             method: 'POST',
             timeout: REVIEW_SUBMIT_TIMEOUT_MS,
             data: {
                 session_token: this.data.sessionToken,
                 queue_token: this.data.queueToken,
                 supports_correction: true,
+                supports_forgot_correction: true,
                 skipped_items: this._reviewSkippedItems || [],
                 duration_seconds: 0
             }
         }), REVIEW_SUBMIT_TIMEOUT_MS, 'review_settle').then((res) => {
             if (!this.isReviewPageActive()) return
@@ -1070,39 +1121,26 @@
         if (this.returnTaskId) return
         if (!this.data.sessionId) return this.fetchSession()
         return this.requestWithDeadline(() => request(`/miniprogram/student/vocabulary-review/sessions/${this.data.sessionId}/continue`, {
             method: 'POST',
             timeout: REVIEW_LOAD_TIMEOUT_MS,
-            data: { session_token: this.data.sessionToken }
+            data: { session_token: this.data.sessionToken, supports_forgot_correction: true }
         }), REVIEW_LOAD_TIMEOUT_MS, 'review_continue').then((res) => {
             if (!this.isReviewPageActive()) return
             if (!res || !res.ok) throw new Error((res && res.error) || 'review_continue_failed')
-            this.applyPolicyPresentation(res)
             if (!res.items || !res.items.length) {
+                this.applyPolicyPresentation(res)
                 this._reviewQueue = []
                 this._reviewSkippedItems = []
                 this.setData({ empty: true, finished: false, result: res, totalCount: 0, answeredCount: 0,
                     sessionId: null, sessionToken: '', queueToken: '', currentItem: null,
                     remainingDueCount: Number(res.remaining_due_count || 0) })
                 return
             }
-            const normalized = this.setReviewQueue(res.items)
-            if (!normalized.items.length) throw new Error('review_items_invalid')
-            this.setData({
-                empty: false,
-                finished: false,
-                sessionId: res.session_id,
-                sessionToken: res.session_token,
-                queueToken: res.queue_token || '',
-                supportsForgotResponse: res.supports_forgot_response === true,
-                totalCount: normalized.items.length,
-                answeredCount: normalized.items.filter((item) => item.first_attempt_id && !item.correction_required).length,
-                currentIndex: 0,
-                remainingDueCount: Number(res.remaining_due_count || 0),
-                forgotCount: 0,
-                forgotItems: []
-            }, () => this.showItem(0))
+            // Another device may already have answered part of this batch.
+            this.setData({ forgotCount: 0, forgotItems: [], recallCard: null })
+            this.applySessionSnapshot(res)
         }).catch((err) => {
             if (err && err.pageUnloaded) return
             if (!this.isReviewPageActive()) return
             wx.showToast({ title: '继续复习失败，请重试', icon: 'none' })
         })
--- a/miniprogram/pages/student/vocabulary-review/index.wxml
+++ b/miniprogram/pages/student/vocabulary-review/index.wxml
@@ -23,10 +23,20 @@
     <text class="empty-desc">{{reviewPolicyEnabled ? (remainingDueCount > 0 ? '部分题目暂时无法使用，请继续加载其余题目。' : '可以返回首页继续学习。自选巩固不会阻止新任务。') : '到期词会自动进入这里；老师任务不会被复习词占用。'}}</text>
     <button class="primary-btn" wx:if="{{reviewPolicyEnabled && remainingDueCount > 0}}" bindtap="retry">继续加载</button>
     <button class="primary-btn" bindtap="exitPage">返回</button>
   </view>

+  <view wx:elif="{{recallCard && !finished}}">
+    <view class="card">
+      <text class="dimension">再想一次 · 不计分　{{recallCard.index + 1}} / {{recallCard.total}}</text>
+      <text class="prompt-meaning">{{recallCard.cue}}</text>
+      <text wx:if="{{recallCard.answer}}" class="prompt-meaning">{{recallCard.answer}}</text>
+      <text wx:else class="correct-answer">这是刚才点过“忘了”的词，先回想一下答案。</text>
+    </view>
+    <button class="primary-btn" data-key="{{recallCard.key}}" bindtap="advanceRecall">{{!recallCard.answer ? '查看答案' : (recallCard.index + 1 === recallCard.total ? '完成本批复习' : '下一个')}}</button>
+  </view>
+
   <block wx:elif="{{!finished}}">
     <view class="header">
       <view class="header-copy">
         <text class="header-kicker">{{reviewPolicyEnabled ? (reviewMode === 'maintenance' ? '自选巩固' : '今日必做') : '今日复习'}}</text>
         <text class="header-title">{{reviewPolicyEnabled ? (reviewMode === 'maintenance' ? '轻量巩固，不影响新任务' : '错词复测与记忆抽查') : '今日词汇复习'}}</text>
@@ -48,11 +58,11 @@

     <view class="card" wx:if="{{currentItem}}">
       <text class="dimension">{{currentDimensionLabel}}</text>
       <block wx:if="{{currentItem.mode === 'en_to_zh'}}">
         <text class="prompt-word">{{currentItem.question.prompt.word}}</text>
-        <text class="mode">看英文 · 写中文释义</text>
+        <text class="mode">看英文 · 选择中文释义</text>
       </block>
       <block wx:elif="{{currentItem.mode === 'zh_to_en'}}">
         <text class="prompt-meaning">{{currentItem.question.prompt.meaning}}</text>
         <text class="mode">看中文 · 写英文表达</text>
       </block>
@@ -63,19 +73,10 @@
           </button>
           <text class="audio-label">{{audioButtonLabel}}</text>
         </view>
         <text class="mode">{{currentItem.question.answer_type === 'numeric' ? (currentItem.question.prompt.instruction || '听音 · 输入数字、日期或号码') : (currentItem.mode === 'audio_to_en' ? '听音 · 拼写英文表达' : '听音 · 选择中文释义')}}</text>
         <text class="mode" wx:if="{{currentItem.question.answer_type === 'numeric' && currentItem.question.prompt.input_hint}}">{{currentItem.question.prompt.input_hint}}</text>
-        <view class="options" wx:if="{{isMeaningChoice && !showResult}}">
-          <view wx:for="{{meaningOptions}}" wx:key="id"
-                class="option {{selectedOption === item.id ? 'selected' : ''}}"
-                bindtap="selectOption" data-id="{{item.id}}"
-                data-review-item-id="{{currentItem.review_item_id}}"
-                data-question-id="{{currentItem.question_id}}" data-render-epoch="{{answerRenderEpoch}}">
-            {{item.label}}
-          </view>
-        </view>
       </block>
       <block wx:elif="{{currentItem.mode === 'context_choice'}}">
         <text class="prompt-text">{{currentItem.question.prompt.instruction}}</text>
         <text class="target-word" wx:if="{{currentItem.question.prompt.target_word}}">目标词：{{currentItem.question.prompt.target_word}}</text>
         <text class="sentence" wx:if="{{currentItem.question.prompt.sentence}}">{{currentItem.question.prompt.sentence}}</text>
@@ -96,10 +97,19 @@
           <text class="translation-label">{{currentItem.question.prompt.translation_label || '中文提示'}}</text>
           <text class="translation">{{currentItem.question.prompt.translation}}</text>
         </view>
       </block>

+      <view class="options" wx:if="{{isMeaningChoice && !showResult}}">
+        <view wx:for="{{meaningOptions}}" wx:key="id"
+              class="option {{selectedOption === item.id ? 'selected' : ''}}"
+              bindtap="selectOption" data-id="{{item.id}}"
+              data-review-item-id="{{currentItem.review_item_id}}"
+              data-question-id="{{currentItem.question_id}}" data-render-epoch="{{answerRenderEpoch}}">
+          {{item.label}}
+        </view>
+      </view>
       <input wx:if="{{!showResult && !isMeaningChoice && currentItem.mode !== 'context_choice'}}"
              class="answer-input" value="{{inputValue}}" bindinput="onInput"
              bindconfirm="submitAnswer" data-review-item-id="{{currentItem.review_item_id}}"
              data-question-id="{{currentItem.question_id}}" data-render-epoch="{{answerRenderEpoch}}"
              confirm-type="done" placeholder="{{currentItem.question.answer_type === 'numeric' ? '输入听到的答案，保留必要符号' : '输入答案'}}"
@@ -110,18 +120,27 @@
           <image wx:else class="result-icon" src="/images/icons/vocabulary-xmark-outline.svg" mode="aspectFit" />
           <text>{{responseKind === 'forgot' ? '已记为未掌握' : (isCorrect ? '答对了' : '需要加强')}}</text>
         </view>
         <text class="submitted">你的答案：{{submittedAnswer}}</text>
         <text class="correct-answer">正确答案：{{correctAnswer}}</text>
-        <text wx:if="{{responseKind === 'forgot'}}" class="correct-answer">已记为未掌握，后续仍会复习。请看过答案再继续。</text>
+        <text wx:if="{{responseKind === 'forgot'}}" class="correct-answer">已记为未掌握，后续仍会复习。{{correctionRequired ? '请先订正，订正不改变首答成绩。' : ''}}</text>
       </view>
       <view wx:if="{{showResult && correctionRequired}}" class="correction-panel">
         <text class="correction-title">立即纠正（不计正式题）</text>
         <text class="correction-prompt">第 {{correctionCount + 1}} / {{correctionMaxAttempts}} 次：{{correctionPrompt}}</text>
-        <text class="correction-copy">请完成一次正确纠正；之后系统会按现有间隔延迟重测原维度。</text>
+        <text class="correction-copy">稍后会再次考查这道题。</text>
         <text class="correction-wrong" wx:if="{{correctionCount > 0 && correctionIsCorrect === false}}">这次纠正仍不正确，请再试一次；达到上限后会安全转入后续复习。</text>
-        <input class="correction-input" value="{{correctionInputValue}}"
+        <view class="options" wx:if="{{correctionOptions}}">
+          <view wx:for="{{correctionOptions}}" wx:key="id"
+                class="option {{correctionInputValue === item.id ? 'selected' : ''}}"
+                bindtap="selectCorrectionOption" data-count="{{correctionCount}}" data-id="{{item.id}}"
+                data-review-item-id="{{currentItem.review_item_id}}"
+                data-question-id="{{currentItem.question_id}}" data-render-epoch="{{answerRenderEpoch}}">
+            {{item.label}}
+          </view>
+        </view>
+        <input wx:else class="correction-input" value="{{correctionInputValue}}"
                bindinput="onCorrectionInput" bindconfirm="submitCorrection"
                confirm-type="done" placeholder="{{correctionPrompt}}"
                placeholder-style="color: #9AA3AE;" />
         <button class="primary-btn correction-btn {{correctionSubmitting ? 'is-loading' : ''}}" bindtap="submitCorrection"
                 disabled="{{correctionSubmitting || !correctionHasInput}}">
@@ -147,15 +166,15 @@
               data-review-item-id="{{currentItem.review_item_id}}" data-question-id="{{currentItem.question_id}}"
               data-render-epoch="{{answerRenderEpoch}}" disabled="{{submitting || settling || correctionSubmitting}}">
         {{submitting ? '保存中…' : '提交答案'}}
       </button>
     </view>
-    <text wx:if="{{!showResult && supportsForgotResponse}}" class="forgot-note">点“忘了”会显示答案、记为未掌握，并安排后续复习</text>
+    <text wx:if="{{!showResult && supportsForgotResponse}}" class="forgot-note">点“忘了”会记为未掌握，显示答案并提示订正</text>
     <view wx:if="{{showResult}}" class="bottom-actions">
       <button class="secondary-btn previous-btn" bindtap="previousItem" disabled="{{currentIndex === 0 || submitting || settling || correctionRequired}}">上一词</button>
       <button wx:if="{{showResult}}" class="primary-btn next-question-btn {{settling ? 'is-loading' : ''}}" bindtap="nextItem" data-review-item-id="{{currentItem.review_item_id}}" data-question-id="{{currentItem.question_id}}" data-render-epoch="{{answerRenderEpoch}}" disabled="{{submitting || settling || correctionRequired}}">
-        {{correctionRequired ? '先完成纠正' : (settling ? '结算中…' : (responseKind === 'forgot' ? '看过答案，继续' : (currentIndex + 1 < totalCount ? '下一题' : '完成本批复习')))}}
+        {{correctionRequired ? '先完成纠正' : (settling ? '结算中…' : (responseKind === 'forgot' && !correctionCompleted ? '看过答案，继续' : (currentIndex + 1 < totalCount ? '下一题' : '完成本批复习')))}}
       </button>
     </view>
   </block>

   <view class="summary" wx:elif="{{finished}}">
--- a/miniprogram/utils/vocabulary-interaction.js
+++ b/miniprogram/utils/vocabulary-interaction.js
@@ -8,10 +8,34 @@
     for (let index = 0; index < source.length; index += 1) {
         hash ^= source.charCodeAt(index)
         hash = Math.imul(hash, 16777619)
     }
     return hash >>> 0
+}
+
+function isMeaningQuestion(question) {
+    return !!question && ['en_to_zh', 'audio_to_zh'].includes(question.mode)
+}
+
+function isMeaningCorrection(question) {
+    if (isMeaningQuestion(question)) return true
+    if (!question || question.mode !== 'context_choice') return false
+    const snapshot = question.question || {}
+    return (snapshot.kind || snapshot.context_kind || question.context_kind) === 'meaning_choice'
+}
+
+// Generated IDs identify a click. Older local fallback options still need their label.
+function meaningSubmissionValue(options, id) {
+    const label = selectedOptionLabel(options, id)
+    return label && /^meaning_[a-f0-9]{16}$/.test(id) ? String(id) : label
+}
+function correctionSubmissionValue(question, value, revealedAnswer, options) {
+    if (!isMeaningCorrection(question)) {
+        return contextCorrectionSubmissionValue(question, value, revealedAnswer)
+    }
+    if (isMeaningQuestion(question)) return meaningSubmissionValue(options, value)
+    return selectedOptionLabel(options, value) ? String(value) : ''
 }

 function buildMeaningChoiceOptions(question, familiarity) {
     question = question || {}
     const snapshot = question.question || {}
@@ -46,13 +70,18 @@
             .sort((left, right) => stableHash(`${seed}|pick|${left.label}`) - stableHash(`${seed}|pick|${right.label}`))
             .slice(0, 3)
         return [targetOption, ...distractors]
             .sort((left, right) => stableHash(`${seed}|order|${left.label}`) - stableHash(`${seed}|order|${right.label}`))
     }
-    return candidates
+    const ordered = candidates
         .sort((left, right) => stableHash(`${seed}|order|${left.label}`) - stableHash(`${seed}|order|${right.label}`))
         .slice(0, 4)
+    if (ordered.length > 1 && (question.retry || question.correction_phase === 'retry')) {
+        const offset = 1 + stableHash(`${seed}|retry`) % (ordered.length - 1)
+        return ordered.slice(offset).concat(ordered.slice(0, offset))
+    }
+    return ordered
 }

 function selectedOptionLabel(options, selectedId) {
     const selected = (Array.isArray(options) ? options : []).find(
         (option) => String(option && option.id) === String(selectedId || '')
@@ -145,9 +174,13 @@

 module.exports = {
     SAFE_UNRESOLVED_OPTION,
     buildMeaningChoiceOptions,
     contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
+    meaningSubmissionValue,
     normalizedEnglish,
     safeAnswerDisplay,
     selectedOptionLabel
 }
--- a/miniprogram/utils/vocabulary-review-normalize.js
+++ b/miniprogram/utils/vocabulary-review-normalize.js
@@ -26,18 +26,19 @@
     if (typeof value === 'number') return Number.isFinite(value) ? value : null
     const result = clean(value, max)
     return result || null
 }

-function normalizeOptions(options) {
+function normalizeOptions(options, mode) {
     if (!Array.isArray(options)) return []
     const seenIds = new Set()
     const seenLabels = new Set()
     return options.reduce((result, option) => {
         if (!option || typeof option !== 'object') return result
         const id = clean(option.id, 200)
-        const label = clean(option.label || option.text, 500)
+        const meaning = mode === 'en_to_zh' || mode === 'audio_to_zh'
+        const label = clean(option.label || option.text, meaning ? Infinity : 500)
         if (!id || !label || seenIds.has(id) || seenLabels.has(label)) return result
         seenIds.add(id)
         seenLabels.add(label)
         result.push({ id, label })
         return result
@@ -81,11 +82,11 @@
     if (promptText.some((value) => typeof value === 'string' && value.length > MAX_TEXT_LENGTH)) {
         return { item: null, reason: 'long_text' }
     }
     const safeQuestion = Object.assign({}, question, {
         mode,
-        options: normalizeOptions(question.options),
+        options: normalizeOptions(question.options, mode),
         prompt: Object.assign({}, prompt)
     })
     if (mode === 'context_fill' && !clean(prompt.sentence, MAX_TEXT_LENGTH)) {
         return { item: null, reason: 'missing_context' }
     }
@@ -101,11 +102,11 @@
         return { item: null, reason: 'missing_meaning_prompt' }
     }
     if (mode === 'zh_to_en' && !clean(prompt.meaning, MAX_TEXT_LENGTH)) {
         return { item: null, reason: 'missing_meaning_prompt' }
     }
-    if (mode === 'audio_to_zh' && safeQuestion.options.length === 0) {
+    if ((mode === 'audio_to_zh' || mode === 'en_to_zh') && safeQuestion.options.length === 0) {
         return { item: null, reason: 'missing_options' }
     }
     if ((mode === 'audio_to_en' || mode === 'audio_to_zh')
         && !clean(prompt.audio_url || prompt.audio_tts_url || raw.audio_url || raw.audio_tts_url, MAX_TEXT_LENGTH)) {
         return { item: null, reason: 'missing_audio' }
--- a/tests/test_miniprogram_vocabulary_learning.py
+++ b/tests/test_miniprogram_vocabulary_learning.py
@@ -73,10 +73,12 @@
     def test_listening_meaning_uses_choices_and_reliable_audio(self):
         learning_markup = self.read("miniprogram/pages/student/vocabulary-learning/index.wxml")
         review_markup = self.read("miniprogram/pages/student/vocabulary-review/index.wxml")
         for markup in (learning_markup, review_markup):
             self.assertIn("听音 · 选择中文释义", markup)
+            self.assertIn("看英文 · 选择中文释义", markup)
+            self.assertNotIn("写中文释义", markup)
             self.assertIn("!isMeaningChoice", markup)
             self.assertIn('class="play-icon"', markup)
             self.assertNotIn("▶ 播放发音", markup)
         for page in ("vocabulary-learning", "vocabulary-review"):
             script = self.read(f"miniprogram/pages/student/{page}/index.js")
@@ -213,26 +215,28 @@
             self.assertIn(field, script)
         self.assertIn("vocabulary-learning/correction", script)
         self.assertIn("立即纠正（不计正式题）", markup)
         self.assertIn("先完成纠正", markup)

-    def test_correction_is_a_dedicated_text_input_card_for_every_mode(self):
+    def test_meaning_corrections_use_choices_and_english_still_uses_text(self):
         for page in ("vocabulary-learning", "vocabulary-review"):
             markup = self.read(f"miniprogram/pages/student/{page}/index.wxml")
             styles = self.read(f"miniprogram/pages/student/{page}/index.wxss")
             correction_start = markup.index('class="correction-panel"')
-            correction_end = markup.index('</view>', correction_start)
+            correction_end = markup.index('class="correction-done"', correction_start)
             correction_markup = markup[correction_start:correction_end]
             self.assertTrue(
                 "请重新输入正确" in correction_markup
                 or "placeholder=\"{{correctionPlaceholder}}\"" in correction_markup
                 or "placeholder=\"{{correctionPrompt}}\"" in correction_markup
             )
-            self.assertIn('class="correction-input"', correction_markup)
+            self.assertIn('wx:if="{{correctionOptions}}"', correction_markup)
+            self.assertIn('wx:for="{{correctionOptions}}"', correction_markup)
+            self.assertIn('<input wx:else class="correction-input"', correction_markup)
             self.assertIn('bindtap="submitCorrection"', correction_markup)
             self.assertIn('disabled="{{correctionSubmitting || !correctionHasInput}}"', correction_markup)
-            self.assertNotIn('bindtap="selectCorrectionOption"', correction_markup)
+            self.assertIn('bindtap="selectCorrectionOption"', correction_markup)
             self.assertIn(".correction-input", styles)
             self.assertIn("height: 96rpx", styles)
             self.assertIn("min-height: 96rpx", styles)
             self.assertIn("flex-shrink: 0", styles)

@@ -446,22 +450,23 @@
     def test_wrong_v2_answer_can_be_appealed_for_teacher_review(self):
         markup = self.read("miniprogram/pages/student/vocabulary-learning/index.wxml")
         script = self.read("miniprogram/pages/student/vocabulary-learning/index.js")
         styles = self.read("miniprogram/pages/student/vocabulary-learning/index.wxss")

-        self.assertIn("showResult && !isCorrect", markup)
+        self.assertIn("showResult && responseKind !== 'forgot' && !isCorrect && !isMeaningChoice", markup)
+        self.assertIn("|| this.data.isMeaningChoice", script[script.index("submitAnswerAppeal()") :])
         self.assertIn("currentQuestion.mode !== 'context_choice'", markup)
         self.assertIn("判分有疑问？申诉", markup)
         self.assertIn('bindtap="submitAnswerAppeal"', markup)
         self.assertIn("submitAnswerAppeal()", script)
         self.assertIn("request('/dictation/appeals'", script)
         for field in ("word_id", "task_id", "answer", "mode"):
             self.assertIn(field, script[script.index("submitAnswerAppeal()") :])
         self.assertIn("appealSubmitting: false", script)
         self.assertIn("appealSubmitted: false", script)
         self.assertIn("submitting || finishing || appealSubmitting", markup)
-        self.assertIn("if (this.data.appealSubmitting) return", script)
+        self.assertIn("|| this.data.appealSubmitting) return", script)
         self.assertIn(".answer-appeal-btn", styles)


 if __name__ == "__main__":
     unittest.main()
--- a/tests/test_vocabulary_error_policy_client.js
+++ b/tests/test_vocabulary_error_policy_client.js
@@ -124,14 +124,22 @@
     assert.match(page.data.loadError, /加载失败/)
     page.resumeOtherReview()
     assert.equal(calls.requests.length, 1)
 })

+test('a review without meaning options cannot show a Chinese input or a blank question', () => {
+    const { page } = loadPage('vocabulary-review')
+    const result = page.setReviewQueue([
+        { review_item_id: 1, word_id: 7, sense_id: 7, dimension: 'meaning_recall', mode: 'en_to_zh', question_id: 'q1', question: { prompt: { word: 'sample' } } }
+    ])
+    assert.deepEqual(result.skipped_items, [{ review_item_id: 1, reason: 'missing_options' }])
+})
+
 test('same word different ability questions survive queue normalization', () => {
     const { page } = loadPage('vocabulary-review')
     const result = page.setReviewQueue([
-        { review_item_id: 1, word_id: 7, sense_id: 7, dimension: 'meaning_recall', mode: 'en_to_zh', question_id: 'q1', question: { prompt: { word: 'sample' } } },
+        { review_item_id: 1, word_id: 7, sense_id: 7, dimension: 'meaning_recall', mode: 'en_to_zh', question_id: 'q1', question: { prompt: { word: 'sample' }, options: [{ id: 'a', label: '样本' }, { id: 'b', label: '合约' }] } },
         { review_item_id: 2, word_id: 7, sense_id: 7, dimension: 'form_recall', mode: 'zh_to_en', question_id: 'q2', question: { prompt: { meaning: '样本' } } }
     ])
     assert.equal(result.items.length, 2)
 })

--- a/tests/test_vocabulary_forgot_client.js
+++ b/tests/test_vocabulary_forgot_client.js
@@ -163,10 +163,12 @@
     page.submitForgot()
     await Promise.resolve()
     assert.equal(requests.length, 1)
     assert.equal(requests[0].data.answer, '')
     assert.equal(requests[0].data.response_kind, 'forgot')
+    assert.equal(requests[0].data.supports_correction, true)
+    assert.equal(requests[0].data.supports_forgot_correction, true)
     assert.equal(requests[0].data.attempt_id, 'vocabulary-group:42:first:11')
     pendingPost.success({ statusCode: 200, data: {
         ok: true, response_kind: 'forgot', first_response_kind: 'forgot', is_correct: false, revealed_answer: 'analyze'
     } })
     await saving
@@ -1016,5 +1018,164 @@
         const nextButton = source.match(/<button\b[^>]*class="[^"]*next-question-btn[^"]*"[^>]*>/)[0]
         assert.ok(nextButton.includes('data-question-id='))
         assert.ok(nextButton.includes('data-render-epoch='))
     }
 })
+
+test('forgot meaning requires a click correction, then a hidden unscored recall before review settles', async () => {
+    reset()
+    const id = 'meaning_0123456789abcdef'
+    const label = '很长的中文释义'.repeat(100)
+    const raw = reviewItem(1, {
+        mode: 'en_to_zh', dimension: 'meaning_recall',
+        question: { prompt: { word: 'analyze' }, options: [{ id, label }, { id: 'other', label: '借入' }] }
+    })
+    const { normalizeReviewQueue } = require('../miniprogram/utils/vocabulary-review-normalize')
+    const page = reviewPage(normalizeReviewQueue([raw]).items)
+    const event = optionEvent('review', raw, page.data.answerRenderEpoch, id)
+    page.selectOption(event)
+    assert.equal(page.answerValue(), id)
+    handlers.push(success({
+        ok: true, attempt_id: 'wx-vocabulary-review:7:1', response_kind: 'forgot',
+        is_correct: false, revealed_answer: label, correction_required: true
+    }))
+    await page.submitForgot()
+    assert.equal(requests[0].data.supports_correction, true)
+    assert.equal(requests[0].data.supports_forgot_correction, true)
+    assert.equal(page.data.correctionRequired, true)
+    await page.nextItem(event)
+    assert.equal(requests.length, 1)
+    event.currentTarget.dataset.count = 0
+    page.selectCorrectionOption(event)
+    handlers.push(success({
+        ok: true, correction_is_correct: true, correction_completed: true,
+        correction_required: false, correction_count: 1, recall_cue: 'analyze'
+    }))
+    await page.submitCorrection()
+    assert.equal(requests[1].data.answer, id)
+    await page.nextItem(event)
+    assert.equal(page.data.recallCard.answer, '')
+    const tap = () => ({ currentTarget: { dataset: { key: page.data.recallCard.key } } })
+    const first = tap()
+    page.advanceRecall(first)
+    page.advanceRecall(first)
+    assert.equal(page.data.recallCard.answer, label)
+    assert.equal(requests.length, 2)
+    handlers.push(success({ ok: true, status: 'settled', total_count: 1, correct_count: 0, accuracy: 0 }))
+    await page.advanceRecall(tap())
+    assert.equal(requests[2].data.supports_forgot_correction, true)
+    assert.equal(page.data.finished, true)
+    assert.equal(requests.length, 3)
+    assert.equal(page.data.result.correct_count, 0)
+})
+
+test('learning restored forgotten retry uses its own correction ID and never advances before correction', async () => {
+    reset()
+    const page = pageFor('learning')
+    const id = 'meaning_fedcba9876543210'
+    const q = Object.assign(learningQuestion(11, 'audio_to_zh'), {
+        correction: true, correction_phase: 'retry', retry_response_kind: 'forgot',
+        first_response_kind: 'answer', revealed_answer: '分析'
+    })
+    q.question.options = [{ id, label: '分析' }, { id: 'other', label: '借入' }]
+    page.applyQueue(learningQueue(q, { phase: 'retry', correction_required: true }))
+    assert.equal(page.data.responseKind, 'forgot')
+    const event = optionEvent('learning', q, page.data.answerRenderEpoch, id)
+    page.continueAfterResult(event)
+    assert.equal(requests.length, 0)
+    event.currentTarget.dataset.count = 0
+    page.selectCorrectionOption(event)
+    handlers.push(success({ ok: true, correction_required: false, correction_is_correct: true, correction_completed: true }))
+    await page.submitCorrection()
+    await flushRequestTurns()
+    assert.equal(requests[0].data.answer, id)
+    assert.equal(requests[0].data.attempt_id, 'vocabulary-group-correction:42:11:retry:1')
+})
+
+test('all four batch reads preserve the forgot correction flag through wx.request', async () => {
+    const marker = { sessionId: 7, sessionToken: 'session-token' }
+    for (const action of ['fetchSession', 'resumePendingSettlement', 'requestCurrentSessionSnapshot', 'recoverIncompleteSettlement']) {
+        reset()
+        const page = pageFor('review')
+        handlers.push(success({ ok: true, session_id: 7, session_token: 'session-token',
+            queue_token: 'queue-token', items: [reviewItem(1)] }))
+        await page[action](marker)
+        assert.equal(requests.length, 1, action)
+        assert.equal(requests[0].method, 'GET', action)
+        assert.equal(requests[0].data.supports_forgot_correction, 1, action)
+    }
+})
+
+test('continue from a previous settlement resumes the next batch at its pending choice correction', async () => {
+    reset()
+    const page = pageFor('review')
+    page.setData({ finished: true })
+    const done = reviewItem(1, { first_attempt_id: 'done', first_is_correct: true })
+    const pending = reviewItem(2, {
+        mode: 'en_to_zh', dimension: 'meaning_recall', first_attempt_id: 'on-web',
+        first_response_kind: 'forgot', correction_required: true, revealed_answer: '分析',
+        question: { prompt: { word: 'analyze' }, options: [
+            { id: 'meaning_0123456789abcdef', label: '分析' }, { id: 'other', label: '借入' }
+        ] }
+    })
+    handlers.push(success({ ok: true, status: 'active', session_id: 8, session_token: 'next',
+        queue_token: 'next-queue', items: [done, pending], supports_forgot_response: true }))
+    await page.continueReview()
+    assert.equal(requests.length, 1)
+    assert.match(requests[0].url, /sessions\/7\/continue$/)
+    assert.equal(requests[0].method, 'POST')
+    assert.equal(requests[0].data.supports_forgot_correction, true)
+    assert.equal(page.data.finished, false)
+    assert.equal(page.data.sessionId, 8)
+    assert.equal(page.data.sessionToken, 'next')
+    assert.equal(page.data.queueToken, 'next-queue')
+    assert.equal(page.data.currentIndex, 1)
+    assert.equal(page.data.answeredCount, 1)
+    assert.equal(page.data.correctionRequired, true)
+    assert.equal(page.data.correctionOptions.length, 2)
+})
+
+test('reopening an unsettled batch preserves recall cue and hidden answer through normalization', async () => {
+    reset()
+    const page = pageFor('review')
+    const raw = reviewItem(1, {
+        first_attempt_id: 'first', first_response_kind: 'forgot', first_is_correct: false,
+        correction_count: 1, correction_is_correct: true, correction_required: false,
+        recall_cue: '分析', revealed_answer: 'analyze'
+    })
+    handlers.push(success({ ok: true, status: 'active', session_id: 7, session_token: 's',
+        queue_token: 'q', items: [raw], supports_forgot_response: true }))
+    await page.fetchSession()
+    assert.equal(requests[0].data.supports_forgot_correction, 1)
+    assert.equal(page.data.recallCard.cue, '分析')
+    assert.equal(page.data.recallCard.answer, '')
+    const tap = () => ({ currentTarget: { dataset: { key: page.data.recallCard.key } } })
+    page.advanceRecall(tap())
+    assert.equal(page.data.recallCard.answer, 'analyze')
+    assert.equal(requests.length, 1)
+    handlers.push(success({ ok: true, status: 'settled', total_count: 1, correct_count: 0, accuracy: 0 }))
+    await page.advanceRecall(tap())
+    assert.equal(page.data.finished, true)
+    assert.equal(requests.length, 2)
+})
+
+test('learning stale option reloads available options and clears the old selection', async () => {
+    reset()
+    const page = pageFor('learning')
+    const old = learningQuestion(11, 'en_to_zh')
+    const next = learningQuestion(11, 'en_to_zh')
+    const id = 'meaning_0123456789abcdef'
+    old.question.options = [{ id, label: '旧项' }]
+    next.question.options = [{ id: 'meaning_fedcba9876543210', label: '新项' }]
+    page.applyQueue(learningQueue(old))
+    page.setData({ selectedOption: id })
+    handlers.push(options => options.success({ statusCode: 409, data: {
+        error: 'question_not_current', state: learningQueue(next)
+    } }))
+    handlers.push(success(learningQueue(next)))
+    await page.submitAnswer()
+    assert.equal(requests.length, 2)
+    assert.match(requests[1].url, /supports_forgot_correction=1/)
+    assert.equal(page.data.selectedOption, '')
+    assert.equal(page.data.showResult, false)
+    assert.equal(page.data.meaningOptions[0].label, '新项')
+})
--- a/tests/test_vocabulary_learning_client.js
+++ b/tests/test_vocabulary_learning_client.js
@@ -200,11 +200,11 @@
     assert.strictEqual(page.data.correctionInputValue, '', 'success must clear correction input')
     assert.strictEqual(page.data.queueToken, 'queue-after-correction')

     handlers.push((options) => {
         assert.strictEqual(options.method || 'GET', 'GET')
-        assert.strictEqual(options.url, 'https://studytracker.test/api/miniprogram/student/tasks/42/vocabulary-queue?supports_correction=1')
+        assert.strictEqual(options.url, 'https://studytracker.test/api/miniprogram/student/tasks/42/vocabulary-queue?supports_correction=1&supports_forgot_correction=1')
         options.success({
             statusCode: 200,
             data: makeFamiliarityQueue(familiarityWords(1, true), 1, 1)
         })
     })
@@ -361,12 +361,12 @@
     pendingWords[2].viewed = false
     page.applyQueue(makeFamiliarityQueue(pendingWords, 2, 2))
     assert.strictEqual(page.data.familiarityIndex, 1, 're-entry resumes at the first unviewed word')
     assert.strictEqual(page.data.isLastFamiliarity, false)
     assert.strictEqual(page.data.familiarityConfirming, false)
-    assert.strictEqual(page.correctionPrompt({ mode: 'en_to_zh' }), '请重新输入正确释义')
-    assert.strictEqual(page.correctionPrompt({ mode: 'audio_to_zh' }), '请重新输入正确释义')
+    assert.strictEqual(page.correctionPrompt({ mode: 'en_to_zh' }), '请选择正确释义')
+    assert.strictEqual(page.correctionPrompt({ mode: 'audio_to_zh' }), '请选择正确释义')
     assert.strictEqual(
         page.correctionPrompt({
             mode: 'context_choice',
             question: { prompt: { target_word: 'rotate' } }
         }),
@@ -570,12 +570,53 @@
     ]) {
         assert.strictEqual(page.data[key], false, `${key} must unlock when the task expires`)
     }
 }

+async function testMeaningChoiceAndCorrection() {
+    reset()
+    const page = createPage()
+    const q = Object.assign(correctionQuestion(), {
+        dimension: 'meaning_recall', mode: 'en_to_zh',
+        question: { prompt: { word: 'sample' }, options: [{ id: 'a', label: '样本' }, { id: 'b', label: '合约' }] }
+    })
+    page.applyQueue({ current_question: q, phase: 'active_recall', queue_token: 'initial' })
+    const tap = (id, count = 0) => ({ currentTarget: { dataset: {
+        learningQuestionId: 11, questionId: q.question_id, renderEpoch: page.data.answerRenderEpoch, id, count
+    } } })
+    assert.strictEqual(page.data.isMeaningChoice, true)
+    page.setData({ inputValue: '忽略旧输入' })
+    await page.submitAnswer()
+    assert.strictEqual(requests.length, 0)
+    page.selectOption(tap('b'))
+    handlers.push((request) => request.success({ statusCode: 200, data: {
+        ok: true, is_correct: false, revealed_answer: '样本', correction_required: true
+    } }))
+    await page.submitAnswer()
+    assert.strictEqual(requests[0].data.answer, '合约')
+    assert.strictEqual(page.data.correctionRequired, true)
+    assert.strictEqual(page.data.correctionHasInput, false)
+    page.submitAnswerAppeal()
+    page.onCorrectionInput({ detail: { value: '样本' } })
+    page.selectCorrectionOption(tap('missing'))
+    page.selectCorrectionOption(tap('a', 1))
+    assert.strictEqual(page.data.correctionHasInput, false)
+    page.selectCorrectionOption(tap('a'))
+    handlers.push((request) => request.success({ statusCode: 200, data: {
+        ok: true, correction_completed: true, correction_is_correct: true, correction_count: 1
+    } }))
+    page.submitCorrection()
+    await flush()
+    assert.strictEqual(requests[1].data.answer, '样本')
+    assert.strictEqual(page.data.correctionRequired, false)
+    assert.strictEqual(page.data.isCorrect, false)
+    assert.strictEqual(page.data.submittedAnswer, '合约')
+}
+
 ;(async () => {
     testLegacyCorrectionFactoryFailsBeforeRequest()
+    await testMeaningChoiceAndCorrection()
     await testCorrectionRequestContractAndCanContinue()
     await testCorrectionNetworkFailureRetainsInputAndRetries()
     await testCorrectionDeadlineSyncThrowAndUnloadLateCallback()
     await testLastWordConfirmationAndSingleEntry()
     testReturnToLastWordAndQueueResumeDoNotAutoEnter()
--- a/tests/test_vocabulary_review_submit.js
+++ b/tests/test_vocabulary_review_submit.js
@@ -339,10 +339,45 @@
         options.success({ statusCode: 200, data: sessionPayload(baseItem()) })
     })
     await returnPage.fetchSession()
 }

+async function testResumeMeaningCorrection() {
+    for (const mode of ['en_to_zh', 'audio_to_zh', 'context_choice']) {
+        resetHarness()
+        const item = baseItem({
+            mode, dimension: mode === 'context_choice' ? 'context_use' : 'meaning_recall',
+            question: {
+                kind: 'meaning_choice', prompt: { word: 'sample', target_word: 'sample' },
+                options: [{ id: 'a', label: '样本' }, { id: 'b', label: '合约' }]
+            },
+            first_attempt_id: 'first-wrong', first_answer: '合约', first_is_correct: false,
+            revealed_answer: '样本', correction_required: true, correction_count: 1
+        })
+        const page = setupPage(item)
+        page.showItem(0)
+        const tap = (epoch) => ({ currentTarget: { dataset: {
+            reviewItemId: 13, questionId: 'q-13', renderEpoch: epoch, id: 'a', count: 1
+        } } })
+        assert.strictEqual(page.data.correctionPrompt, '请选择正确释义')
+        page.selectCorrectionOption(tap(page.data.answerRenderEpoch - 1))
+        page.onCorrectionInput({ detail: { value: '样本' } })
+        await page.submitCorrection()
+        assert.strictEqual(requests.length, 0)
+        page.selectCorrectionOption(tap(page.data.answerRenderEpoch))
+        assert.strictEqual(page.data.correctionHasInput, true)
+        handlers.push((request) => request.success({ statusCode: 200, data: {
+            ok: true, correction_is_correct: true, correction_completed: true, correction_count: 2
+        } }))
+        await page.submitCorrection()
+        assert.strictEqual(requests[0].data.answer, mode === 'context_choice' ? 'a' : '样本')
+        assert.strictEqual(requests[0].data.attempt_id, 'wx-vocabulary-review-correction:7:13:2')
+        assert.strictEqual(page.data.correctionRequired, false)
+        assert.strictEqual(page.data.isCorrect, false)
+    }
+}
+
 async function testFalseCorrectionStaysCurrentAndUsesNextAttemptId() {
     resetHarness()
     const wrongItem = baseItem({
         first_attempt_id: 'first-wrong',
         first_is_correct: false,
@@ -502,10 +537,11 @@
     await testConflictRecoversFromServerSnapshot()
     await testUncertainAnswerDoesNotClaimAnotherSession()
     await testNeverSettlingPostWatchdogRecoversAndIgnoresLateSuccess()
     await testUnloadingPageCancelsPendingDeadline()
     await testHomeAndTaskReturnEntryUrlsUseSamePage()
+    await testResumeMeaningCorrection()
     await testFalseCorrectionStaysCurrentAndUsesNextAttemptId()
     await testContextChoiceCorrectionUsesDedicatedTextInput()
     await testSettlementSendsServerValidatedSkippedItems()
     console.log('vocabulary review submit recovery tests passed')
 })().catch((error) => {
```

## 微信客户端相关函数

以下为 B 组改动后的代码，供核对判分参数与点击事件。

### B 组 · miniprogram/utils/vocabulary-interaction.js 的当前内容

```javascript
function text(value) {
    return value === undefined || value === null ? '' : String(value).trim()
}

function stableHash(value) {
    let hash = 2166136261
    const source = String(value || '')
    for (let index = 0; index < source.length; index += 1) {
        hash ^= source.charCodeAt(index)
        hash = Math.imul(hash, 16777619)
    }
    return hash >>> 0
}

function isMeaningQuestion(question) {
    return !!question && ['en_to_zh', 'audio_to_zh'].includes(question.mode)
}

function isMeaningCorrection(question) {
    if (isMeaningQuestion(question)) return true
    if (!question || question.mode !== 'context_choice') return false
    const snapshot = question.question || {}
    return (snapshot.kind || snapshot.context_kind || question.context_kind) === 'meaning_choice'
}

// Generated IDs identify a click. Older local fallback options still need their label.
function meaningSubmissionValue(options, id) {
    const label = selectedOptionLabel(options, id)
    return label && /^meaning_[a-f0-9]{16}$/.test(id) ? String(id) : label
}
function correctionSubmissionValue(question, value, revealedAnswer, options) {
    if (!isMeaningCorrection(question)) {
        return contextCorrectionSubmissionValue(question, value, revealedAnswer)
    }
    if (isMeaningQuestion(question)) return meaningSubmissionValue(options, value)
    return selectedOptionLabel(options, value) ? String(value) : ''
}

function buildMeaningChoiceOptions(question, familiarity) {
    question = question || {}
    const snapshot = question.question || {}
    const serverOptions = Array.isArray(snapshot.options) ? snapshot.options : []
    const candidates = []
    const seen = Object.create(null)

    function add(id, label) {
        label = text(label)
        if (!label || seen[label]) return
        seen[label] = true
        candidates.push({ id: text(id) || `meaning-${candidates.length + 1}`, label })
    }

    serverOptions.forEach((option) => add(option && option.id, option && option.label))
    let targetOption = null
    if (!serverOptions.length) {
        const targetId = String(question.word_id || '')
        const rows = Array.isArray(familiarity) ? familiarity : []
        const target = rows.find((item) => String(item && item.word_id) === targetId)
        if (target) {
            add(`meaning-${target.word_id}`, target.meaning)
            targetOption = candidates[0] || null
        }
        rows.forEach((item) => add(`meaning-${item && item.word_id}`, item && item.meaning))
    }

    const seed = question.question_id || question.learning_question_id || question.word_id || ''
    if (targetOption) {
        const distractors = candidates
            .filter((option) => option !== targetOption)
            .sort((left, right) => stableHash(`${seed}|pick|${left.label}`) - stableHash(`${seed}|pick|${right.label}`))
            .slice(0, 3)
        return [targetOption, ...distractors]
            .sort((left, right) => stableHash(`${seed}|order|${left.label}`) - stableHash(`${seed}|order|${right.label}`))
    }
    const ordered = candidates
        .sort((left, right) => stableHash(`${seed}|order|${left.label}`) - stableHash(`${seed}|order|${right.label}`))
        .slice(0, 4)
    if (ordered.length > 1 && (question.retry || question.correction_phase === 'retry')) {
        const offset = 1 + stableHash(`${seed}|retry`) % (ordered.length - 1)
        return ordered.slice(offset).concat(ordered.slice(0, offset))
    }
    return ordered
}

function selectedOptionLabel(options, selectedId) {
    const selected = (Array.isArray(options) ? options : []).find(
        (option) => String(option && option.id) === String(selectedId || '')
    )
    return selected ? text(selected.label) : ''
}

const SAFE_UNRESOLVED_OPTION = '未能还原原选项'

function normalizedEnglish(value) {
    return String(value || '')
        .trim()
        .toLowerCase()
        .replace(/[’‘]/g, "'")
        .replace(/\.{3,}|…+/g, ' ')
        .replace(/[，,。.!！？?；;：:()（）]/g, ' ')
        .replace(/\s+/g, ' ')
        .trim()
}

function optionList(options) {
    return Array.isArray(options) ? options.filter((option) => option && typeof option === 'object') : []
}

function optionLabelForValue(options, value) {
    const rows = optionList(options)
    if (!rows.length) return ''
    if (value && typeof value === 'object') {
        const direct = text(value.label || value.text || value.display_label)
        if (direct && !looksLikeInternalAnswer(direct)) return direct
        const nested = value.id !== undefined
            ? value.id
            : (value.option_id !== undefined
                ? value.option_id
                : (value.index !== undefined ? value.index : value.option_index))
        if (nested !== undefined && nested !== null) return optionLabelForValue(rows, nested)
        return ''
    }
    const raw = text(value)
    if (!raw) return ''
    const byId = rows.find((option) => String(option.id) === raw)
    if (byId) return text(byId.label || byId.text)
    const numeric = /^\d+$/.test(raw) ? Number(raw) : NaN
    if (Number.isInteger(numeric)) {
        if (rows[numeric]) return text(rows[numeric].label || rows[numeric].text)
        // Some historical records used one-based option indexes.
        if (numeric > 0 && rows[numeric - 1]) return text(rows[numeric - 1].label || rows[numeric - 1].text)
    }
    const byLabel = rows.find((option) => text(option.label || option.text) === raw)
    return byLabel ? text(byLabel.label || byLabel.text) : ''
}

function looksLikeInternalAnswer(value) {
    const raw = text(value)
    return /^(?:option[_-]|uuid[_-]|answer[_-]|choice[_-])/i.test(raw)
        || /^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(raw)
        || /^[0-9a-f]{32}$/i.test(raw)
}

function safeAnswerDisplay(value, options, fallback = SAFE_UNRESOLVED_OPTION) {
    if (value && typeof value === 'object') {
        const direct = text(value.label || value.text || value.display_label)
        if (direct) return direct
    }
    const mapped = optionLabelForValue(options, value)
    if (mapped) return mapped
    const raw = text(value)
    if (!raw || looksLikeInternalAnswer(raw)) return fallback
    // A numeric answer that did not resolve to an option is still an internal
    // index/key in the historical contract and must not reach the learner.
    if (/^\d+$/.test(raw)) return fallback
    return raw
}

function contextCorrectionSubmissionValue(question, typedAnswer, revealedAnswer) {
    const raw = text(typedAnswer)
    if (!question || question.mode !== 'context_choice' || !raw) return raw
    const prompt = question.question && question.question.prompt
    const target = text(prompt && prompt.target_word)
    if (!target || normalizedEnglish(raw) !== normalizedEnglish(target)) return raw
    const options = question.question && question.question.options
    const explicitId = question.revealed_answer_option_id
    if (explicitId) return String(explicitId)
    const expectedLabel = text(revealedAnswer)
    const option = optionList(options).find(
        (candidate) => text(candidate.label || candidate.text) === expectedLabel
    )
    return option ? String(option.id) : raw
}

module.exports = {
    SAFE_UNRESOLVED_OPTION,
    buildMeaningChoiceOptions,
    contextCorrectionSubmissionValue,
    correctionSubmissionValue,
    isMeaningCorrection,
    isMeaningQuestion,
    meaningSubmissionValue,
    normalizedEnglish,
    safeAnswerDisplay,
    selectedOptionLabel
}
```

### B 组 · miniprogram/utils/vocabulary-forgot.js 的点击校验

```javascript
function matchesAnswerEvent(event, item, idKey, itemId, renderEpoch) {
    // Direct calls from page logic do not carry an event. UI events always
    // carry the identity of the question that rendered their control.
    if (!event) return true
    const dataset = event.currentTarget && event.currentTarget.dataset
    if (!dataset || dataset[idKey] === undefined || dataset.questionId === undefined) return false
    if (String(dataset[idKey]) !== String(itemId)) return false
    if (String(dataset.questionId) !== String(item && item.question_id || '')) return false
    // Older injected events may have question identity only. They can match
    // the first render, but never a repeated render of the same question.
    // Real buttons and keyboard confirm controls always carry this epoch.
    if (dataset.renderEpoch === undefined) return Number(renderEpoch) <= 1
    return String(dataset.renderEpoch) === String(renderEpoch)
}
```

### B 组 · miniprogram/utils/vocabulary-review-normalize.js 的恢复逻辑

恢复时先复制原对象，再覆盖下列字段。回想提示和供翻看的答案都随原对象保留。

```javascript
    const item = Object.assign({}, raw, {
        review_item_id: reviewItemId,
        queue_item_id: reviewItemId,
        word_id: wordId,
        sense_id: senseId,
        question_id: questionId,
        dimension,
        mode,
        question: safeQuestion,
        first_answer: clean(raw.first_answer, 200),
        correction_answer: clean(raw.correction_answer, 200)
    })
    return { item, reason: '' }
}

function skippedIdentity(raw) {
    if (!raw || typeof raw !== 'object') return null
    return identity(raw.review_item_id || raw.queue_item_id)
}

function normalizeReviewQueue(rawItems) {
    const items = []
    const reasons = {}
    const skippedItems = []
    const seen = new Set()
    ;(Array.isArray(rawItems) ? rawItems : []).forEach((raw) => {
        const rawId = skippedIdentity(raw)
        const rawDimension = raw && typeof raw === 'object'
            ? clean(raw.dimension, 64).toLowerCase()
            : ''
        const rawKey = rawId !== null && rawDimension ? `${rawId}|${rawDimension}` : ''
        if (rawKey && seen.has(rawKey)) {
            reasons.duplicate = Number(reasons.duplicate || 0) + 1
            return
        }
        const result = normalizeReviewItem(raw)
        if (!result.item) {
            reasons[result.reason] = Number(reasons[result.reason] || 0) + 1
            const reviewItemId = skippedIdentity(raw)
            if (reviewItemId !== null) {
                skippedItems.push({ review_item_id: reviewItemId, reason: result.reason })
            }
            return
        }
        const key = `${result.item.review_item_id}|${result.item.dimension}`
        if (seen.has(key)) {
            reasons.duplicate = Number(reasons.duplicate || 0) + 1
            return
        }
        seen.add(key)
        items.push(result.item)
    })
    return {
        items,
        skipped: Object.values(reasons).reduce((sum, value) => sum + value, 0),
        reasons,
        skipped_items: skippedItems
    }
}
```
