# 背单词改为选择中文释义

2026-12-15 · 独立审查分支 `codex/vocabulary-no-zh-input-20261215`

学生用近义表达作答时，系统可能把意思正确的答案判错。本次让学生看英文或听发音后直接点选中文释义，词义订正也改为点选。保留英文拼写、英文搭配、首答记录和延迟再测。单独布置的旧版听写保持原样。

## 从哪里开始

1. **A 组** 包含[后端、网页、仓库内小程序和测试的 22 个文件](https://github.com/KB77GG/studytracker/commit/9d19329755f5831e2b3f0f1ca7e1738cb4a9e9c3)。按提交 `9d19329755f5831e2b3f0f1ca7e1738cb4a9e9c3` 审查，基线为 `5cfb0df536146297346e12a1411c9d53e56f026d`。可从[出题与判分](../../../services/vocabulary_mastery.py)、[中文释义匹配](../../../dictation_answers.py)、[网页交互](../../../static/js/practice_vocabulary_page.js)和[接口测试](../../../tests/test_vocabulary_answer_contracts.py)开始。
2. **B 组** 是下文微信开发者工具固定目录的 10 个文件增量。该目录基于 `d03a2749eb99cde041cdae18305b624956d46e90`，本次开始前已有其他未提交改动。这里仅收录本次改动和相关函数上下文。

审查实际微信交互时，请将 **A 组后端与 B 组小程序** 一起看。两个版本的小程序有同名文件和不同的订正流程。B 组差异供审查，不能直接叠加到 A 组的同名文件，也不能单凭本分支重建完整微信发布目录。

## 审查重点

请优先指出可能导致学生无法作答、误判、错记成绩或无法继续的问题。每项建议标出组别、文件和函数、触发条件、实际后果以及最小修复方案。缺少上下文的推测请单独标注。

1. 词义题初答、重测和订正是否都可用选项完成。英文搭配和拼写是否仍能输入。
2. 旧任务没有选项、词库后来被修改、同词有多个义项或同册只有一个可用词时，是否仍能作答并与原答案一致。
3. 新版点选和旧客户端手输共存时，能否正确区分选项 ID、选项文字、单个合法义项和干扰项。
4. 答错后退出再进入、重复提交、点击上一题的过期选项、点“忘了”时，是否会改写首答或卡住复习。
5. 新增干扰项构建对整本词书的耗时、查询次数和题目歧义有何影响。

## 已有验证

A 组本机 Python 528 项、Node 738 项通过，Chromium 和 WebKit 模拟页面通过。B 组 Node 85 项、Python 20 项及 WXML 编译通过。合成数据覆盖看词和听音的新旧题，已核对 A 组出题和判分与 B 组选项处理。尚未进行微信真机或生产验收。

## B 组 · 微信固定目录的本次增量

```diff
--- a/miniprogram/pages/student/vocabulary-learning/index.js
+++ b/miniprogram/pages/student/vocabulary-learning/index.js
@@ -4,7 +4,9 @@
 const { createReliableAudioPlayer } = require('../../../utils/dictation-audio.js')
 const {
     buildMeaningChoiceOptions,
-    contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
     safeAnswerDisplay,
     selectedOptionLabel
 } = require('../../../utils/vocabulary-interaction.js')
@@ -74,6 +76,7 @@
         correctAnswer: '',
         answerFeedback: null,
         correctionRequired: false,
+        correctionOptions: null,
         correctionCompleted: false,
         correctionInputValue: '',
         correctionPlaceholder: '请重新输入正确答案',
@@ -360,7 +363,7 @@
         const firstUnviewed = familiarity.findIndex((item) => !item.viewed)
         const displayIndex = firstUnviewed >= 0 ? firstUnviewed : Math.max(0, familiarity.length - 1)
         const question = queue.current_question || null
-        const isMeaningChoice = !!question && question.mode === 'audio_to_zh'
+        const isMeaningChoice = isMeaningQuestion(question)
         const meaningOptions = isMeaningChoice
             ? buildMeaningChoiceOptions(question, familiarity)
             : []
@@ -419,6 +422,8 @@
             currentQuestion: question,
             answerRenderEpoch: Number(this.data.answerRenderEpoch || 0) + 1,
             isMeaningChoice,
+            correctionOptions: isMeaningChoice ? meaningOptions
+                : (isMeaningCorrection(question) ? this.answerOptions(question) : null),
             meaningOptions,
             inputValue: '',
             selectedOption: '',
@@ -698,15 +703,14 @@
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
@@ -868,7 +872,19 @@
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
@@ -886,8 +902,10 @@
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
@@ -963,6 +981,7 @@
             || this.data.responseKind === 'forgot'
             || this.data.appealSubmitting
             || this.data.appealSubmitted
+            || this.data.isMeaningChoice
             || question.mode === 'context_choice'
             || !question.word_id
             || !answer
--- a/miniprogram/pages/student/vocabulary-learning/index.wxml
+++ b/miniprogram/pages/student/vocabulary-learning/index.wxml
@@ -102,7 +102,7 @@
         <text class="question-kind">{{phaseLabel}}</text>
         <block wx:if="{{currentQuestion.mode === 'en_to_zh'}}">
           <text class="prompt-word">{{currentQuestion.question.prompt.word}}</text>
-          <text class="mode-copy">看英文 · 写中文释义</text>
+          <text class="mode-copy">看英文 · 选择中文释义</text>
         </block>
         <block wx:elif="{{currentQuestion.mode === 'zh_to_en'}}">
           <text class="prompt-meaning">{{currentQuestion.question.prompt.meaning}}</text>
@@ -117,13 +117,6 @@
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
@@ -146,6 +139,13 @@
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
@@ -165,10 +165,17 @@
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
@@ -181,7 +188,7 @@
           {{correctionExhausted ? '纠正次数已达上限，已标记为待后续复习。' : '正确纠正已记录，不计入正式题；后续会按间隔再次检查。'}}
         </view>
         <button
-          wx:if="{{showResult && responseKind !== 'forgot' && !isCorrect && currentQuestion.mode !== 'context_choice'}}"
+          wx:if="{{showResult && responseKind !== 'forgot' && !isCorrect && !isMeaningChoice && currentQuestion.mode !== 'context_choice'}}"
           class="answer-appeal-btn"
           bindtap="submitAnswerAppeal"
           disabled="{{appealSubmitting || appealSubmitted}}"
--- a/miniprogram/pages/student/vocabulary-review/index.js
+++ b/miniprogram/pages/student/vocabulary-review/index.js
@@ -12,7 +12,9 @@
 } = require('../../../utils/vocabulary-review-submit.js')
 const {
     buildMeaningChoiceOptions,
-    contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
     safeAnswerDisplay,
     selectedOptionLabel
 } = require('../../../utils/vocabulary-interaction.js')
@@ -66,6 +68,7 @@
         responseKind: 'answer',
         answerFeedback: null,
         correctionRequired: false,
+        correctionOptions: null,
         correctionCompleted: false,
         correctionInputValue: '',
         correctionPlaceholder: '请重新输入正确答案',
@@ -391,7 +394,7 @@
         if (!item) return
         const answered = !!item.first_attempt_id
         const correctionRequired = !!item.correction_required
-        const isMeaningChoice = item.mode === 'audio_to_zh'
+        const isMeaningChoice = isMeaningQuestion(item)
         const meaningOptions = isMeaningChoice
             ? buildMeaningChoiceOptions(item, [])
             : []
@@ -408,6 +411,8 @@
             selectedOption: answered ? (item.revealed_answer_option_id || '') : (options.selectedOption || ''),
             meaningOptions,
             isMeaningChoice,
+            correctionOptions: isMeaningChoice ? meaningOptions
+                : (isMeaningCorrection(item) ? this.answerOptions(item) : null),
             currentDimensionLabel: DIMENSION_LABELS[item.dimension] || '词汇复习',
             showResult: answered,
             isCorrect: !!item.first_is_correct,
@@ -460,15 +465,14 @@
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
@@ -551,7 +555,19 @@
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
@@ -880,11 +896,13 @@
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
--- a/miniprogram/pages/student/vocabulary-review/index.wxml
+++ b/miniprogram/pages/student/vocabulary-review/index.wxml
@@ -50,7 +50,7 @@
       <text class="dimension">{{currentDimensionLabel}}</text>
       <block wx:if="{{currentItem.mode === 'en_to_zh'}}">
         <text class="prompt-word">{{currentItem.question.prompt.word}}</text>
-        <text class="mode">看英文 · 写中文释义</text>
+        <text class="mode">看英文 · 选择中文释义</text>
       </block>
       <block wx:elif="{{currentItem.mode === 'zh_to_en'}}">
         <text class="prompt-meaning">{{currentItem.question.prompt.meaning}}</text>
@@ -65,15 +65,6 @@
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
@@ -98,6 +89,15 @@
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
@@ -117,9 +117,18 @@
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
--- a/miniprogram/utils/vocabulary-interaction.js
+++ b/miniprogram/utils/vocabulary-interaction.js
@@ -10,6 +10,27 @@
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
+// The recall API expects a label. Context choices use their original option ID.
+function correctionSubmissionValue(question, value, revealedAnswer, options) {
+    if (!isMeaningCorrection(question)) {
+        return contextCorrectionSubmissionValue(question, value, revealedAnswer)
+    }
+    const label = selectedOptionLabel(options, value)
+    if (!label) return ''
+    return isMeaningQuestion(question) ? label : String(value)
 }

 function buildMeaningChoiceOptions(question, familiarity) {
@@ -147,6 +168,9 @@
     SAFE_UNRESOLVED_OPTION,
     buildMeaningChoiceOptions,
     contextCorrectionSubmissionValue,
+    correctionSubmissionValue,
+    isMeaningCorrection,
+    isMeaningQuestion,
     normalizedEnglish,
     safeAnswerDisplay,
     selectedOptionLabel
--- a/miniprogram/utils/vocabulary-review-normalize.js
+++ b/miniprogram/utils/vocabulary-review-normalize.js
@@ -103,7 +103,7 @@
     if (mode === 'zh_to_en' && !clean(prompt.meaning, MAX_TEXT_LENGTH)) {
         return { item: null, reason: 'missing_meaning_prompt' }
     }
-    if (mode === 'audio_to_zh' && safeQuestion.options.length === 0) {
+    if ((mode === 'audio_to_zh' || mode === 'en_to_zh') && safeQuestion.options.length === 0) {
         return { item: null, reason: 'missing_options' }
     }
     if ((mode === 'audio_to_en' || mode === 'audio_to_zh')
--- a/tests/test_miniprogram_vocabulary_learning.py
+++ b/tests/test_miniprogram_vocabulary_learning.py
@@ -75,6 +75,8 @@
         review_markup = self.read("miniprogram/pages/student/vocabulary-review/index.wxml")
         for markup in (learning_markup, review_markup):
             self.assertIn("听音 · 选择中文释义", markup)
+            self.assertIn("看英文 · 选择中文释义", markup)
+            self.assertNotIn("写中文释义", markup)
             self.assertIn("!isMeaningChoice", markup)
             self.assertIn('class="play-icon"', markup)
             self.assertNotIn("▶ 播放发音", markup)
@@ -215,22 +217,24 @@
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
@@ -448,7 +452,8 @@
         script = self.read("miniprogram/pages/student/vocabulary-learning/index.js")
         styles = self.read("miniprogram/pages/student/vocabulary-learning/index.wxss")

-        self.assertIn("showResult && !isCorrect", markup)
+        self.assertIn("showResult && responseKind !== 'forgot' && !isCorrect && !isMeaningChoice", markup)
+        self.assertIn("|| this.data.isMeaningChoice", script[script.index("submitAnswerAppeal()") :])
         self.assertIn("currentQuestion.mode !== 'context_choice'", markup)
         self.assertIn("判分有疑问？申诉", markup)
         self.assertIn('bindtap="submitAnswerAppeal"', markup)
@@ -459,7 +464,7 @@
         self.assertIn("appealSubmitting: false", script)
         self.assertIn("appealSubmitted: false", script)
         self.assertIn("submitting || finishing || appealSubmitting", markup)
-        self.assertIn("if (this.data.appealSubmitting) return", script)
+        self.assertIn("|| this.data.appealSubmitting) return", script)
         self.assertIn(".answer-appeal-btn", styles)


--- a/tests/test_vocabulary_error_policy_client.js
+++ b/tests/test_vocabulary_error_policy_client.js
@@ -126,10 +126,18 @@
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
--- a/tests/test_vocabulary_learning_client.js
+++ b/tests/test_vocabulary_learning_client.js
@@ -363,8 +363,8 @@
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
@@ -572,8 +572,49 @@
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
--- a/tests/test_vocabulary_review_submit.js
+++ b/tests/test_vocabulary_review_submit.js
@@ -341,6 +341,41 @@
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
@@ -504,6 +539,7 @@
     await testNeverSettlingPostWatchdogRecoversAndIgnoresLateSuccess()
     await testUnloadingPageCancelsPendingDeadline()
     await testHomeAndTaskReturnEntryUrlsUseSamePage()
+    await testResumeMeaningCorrection()
     await testFalseCorrectionStaysCurrentAndUsesNextAttemptId()
     await testContextChoiceCorrectionUsesDedicatedTextInput()
     await testSettlementSendsServerValidatedSkippedItems()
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

// The recall API expects a label. Context choices use their original option ID.
function correctionSubmissionValue(question, value, revealedAnswer, options) {
    if (!isMeaningCorrection(question)) {
        return contextCorrectionSubmissionValue(question, value, revealedAnswer)
    }
    const label = selectedOptionLabel(options, value)
    if (!label) return ''
    return isMeaningQuestion(question) ? label : String(value)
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
    return candidates
        .sort((left, right) => stableHash(`${seed}|order|${left.label}`) - stableHash(`${seed}|order|${right.label}`))
        .slice(0, 4)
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
