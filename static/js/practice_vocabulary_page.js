(function (root) {
  'use strict';
  const C = root.PracticeVocabularyCore,
    T = root.PracticeVocabularyTransport;
  class Page {
    constructor(boot) {
      this.boot = boot;
      this.timing = new T.Timing(boot.task_id, boot.identity_key, () => Date.now());
      let storage;
      try {
        storage = sessionStorage;
      } catch (_) {
        storage = null;
      }
      this.storage = new T.Storage(boot.task_id, boot.identity_key, storage);
      if (boot.desktop) this.storage = new root.DesktopWords.AnswerStorage(boot, this.storage);
      this.client = new T.Client(boot, this.storage);
      this.view = new root.PracticeVocabularyView();
      this.player = new T.Player((state) => this.view.audio(state));
      if (boot.desktop) root.DesktopWords.installAudio(this);
      this.seenRetry = new Set();
      this.model = {
        state: 'booting',
        data: boot,
        busy: false,
        q: null,
        draft: '',
        selected: -1,
        familiarIndex: 0,
      };
      this.feedbackUntil = 0;
      this.lastFailed = null;
      this.stale = false;
      this.events = root.PracticeVocabularyEvents.install(this);
      this.shell = !boot.review_only && root.PracticeShell
        ? root.PracticeShell.init({
            fallbackUrl: '/practice#practiceAssignedTasks',
            initialSaved: true,
          })
        : null;
      const back = document.querySelector('[data-practice-back]');
      back.textContent = '← ' + (boot.return_label || '返回任务列表');
      if (boot.review_only) back.href = boot.return_url || '/practice#practiceAssignedTasks';
    }
    async start() {
      if (this.boot.stage === 'blocked') {
        this.model.error = this.boot.error;
        this.model.message = this.boot.message;
        this.show('blocked');
        return;
      }
      const pending = this.storage.get('pending');
      const state = await this.request('state', {}, true);
      if (!state) return;
      if (
        C.decideView(state) === 'read_only' ||
        state.stage === 'result' ||
        C.decideView(state) === 'locked_future'
      ) {
        this.storage.remove('pending');
        this.storage.remove('feedback');
        this.storage.remove('correction-draft');
        if (this.boot.desktop) this.storage.clearAnswer();
        this.apply(state);
        return;
      }
      if (this.boot.desktop) return root.DesktopWords.restore(this, state, pending);
      if (this.boot.review_only && pending && ['sync', 'review/claim', 'review/continue'].includes(pending.kind)) {
        this.storage.remove('pending');
        this.apply(state);
        return;
      }
      if (pending) {
        await this.recover(pending);
        return;
      }
      if (this.restoreFeedback(this.storage.get('feedback'), state)) return;
      if (this.boot.review_only) this.apply(state);
      else await this.sync();
    }
    saveDraft(edited = false) {
      if (edited && this.boot.desktop && this.storage.remember(this.model) === false && !this.storageWarned) {
        this.storageWarned = true;
        this.view.toast('无法在本机保留草稿，请确认保存成功后再退出。');
      }
      if (this.model.q)
        this.storage.put('draft:' + C.questionKey(this.model.q, this.model.data.review), {
          text: this.model.draft,
          selected: this.model.selected,
          optionId: C.options(this.model.q)[this.model.selected]?.id,
        });
    }
    async request(kind, payload, readOnly) {
      if (this.model.busy || (this.boot.desktop && root.PracticeAccount?.stale)) return null;
      const reading = readOnly || kind === 'recover';
      this.model.busy = true;
      this.view.busy(true);
      this.view.status(reading ? '同步中' : '保存中', 'saving');
      const context = {
        q: this.model.q,
        state: this.model.state,
        draft: this.model.draft,
        review: this.model.data.review ? { session_id: this.model.data.review.session_id } : null,
      };
      try {
        const data = await this.client.send(
          kind,
          payload,
          C.position(this.model.data.flow, this.model.data.review),
          readOnly,
          context,
        );
        if (this.boot.desktop && root.PracticeAccount?.stale) return null;
        if (data.identity_key !== undefined && data.identity_key !== this.boot.identity_key)
          throw new T.RequestError('identity_changed', 409);
        if (this.boot.review_only && ['review_home', 'review_done'].includes(data.stage)
            && root.PracticeVocabularyReview?.validSummary(data) === false)
          throw new T.RequestError('invalid_response', 502);
        this.lastFailed = null;
        this.view.status(reading ? (this.boot.desktop ? '已读取' : '已同步') : '已保存', reading ? '' : 'saved');
        if (!reading && this.broadcast) this.broadcast(C.position(data.flow, data.review));
        return data;
      } catch (error) {
        if (this.boot.desktop && root.PracticeAccount?.stale) return null;
        if (this.boot.desktop && error.code === 'identity_changed') {
          root.PracticeAccount.leaveDesk();
          return null;
        }
        this.lastFailed = { kind, payload, readOnly, context };
        this.view.status(reading ? '读取失败 · 重试' : '保存失败 · 重试', 'error');
        this.pendingError = error;
        return null;
      } finally {
        this.model.busy = false;
        this.view.busy(false);
        if (this.pendingError) {
          const error = this.pendingError;
          this.pendingError = null;
          queueMicrotask(() => this.handleError(error));
        }
      }
    }
    handleError(error) {
      if (this.boot.desktop) root.DesktopWordView?.cancel(this.view);
      if (error.code === 'request_busy' || error.code === 'stale_response') return;
      if (this.boot.desktop && root.DesktopWords.blocked(this, error)) return;
      if (C.BLOCKED.has(error.code) || error.status === 401) {
        this.model.error = error.code;
        this.model.message = '';
        this.storage.remove('pending');
        this.storage.remove('feedback');
        this.storage.remove('correction-draft');
        this.show('blocked');
        return;
      }
      if (this.boot.desktop && this.lastFailed?.readOnly && error.status === 409) {
        this.show('save_failed');
        return;
      }
      if (this.boot.review_only && ['task_expired', 'review_other_mode_active', 'review_policy_changed', 'review_claim_changed'].includes(error.code)) {
        this.storage.remove('pending');
        this.storage.remove('feedback');
        if (this.lastFailed?.kind === 'sync') { this.show('save_failed'); return; }
        this.view.toast('复习状态已更新，正在读取当前进度。');
        this.sync();
        return;
      }
      if (error.code === 'task_expired' || error.code === 'task_not_open') {
        this.model.error = error.code;
        this.storage.remove('pending');
        this.storage.remove('feedback');
        this.storage.remove('correction-draft');
        this.show(error.code === 'task_not_open' ? 'locked_future' : 'read_only');
        return;
      }
      if (C.RESYNC.has(error.code) || error.code === 'task_completed_read_only') {
        if (error.code.endsWith('_incomplete') && this.lastFailed?.kind.endsWith('settle'))
          this.timing.resume(this.lastFailed.payload.session_id);
        if (this.lastFailed && this.lastFailed.kind === 'sync') {
          this.show('save_failed');
          return;
        }
        this.storage.remove('pending');
        this.view.toast('进度已在其他窗口或设备更新，已同步到最新位置');
        this.sync();
        return;
      }
      if (error.status === 400 || error.status === 403 || error.status === 404) {
        this.storage.remove('pending');
        this.storage.remove('feedback');
        this.storage.remove('correction-draft');
        this.model.message =
          error.code === 'csrf'
            ? '页面会话已过期，请返回任务列表重新进入。'
            : '当前请求无法保存，请返回任务列表重新进入。';
        this.show('blocked');
        return;
      }
      this.show(
        this.lastFailed && this.lastFailed.kind.endsWith('settle')
          ? 'settle_failed'
          : 'save_failed',
      );
    }
    async sync(attemptId) {
      const data = await this.request('sync', attemptId ? { attempt_id: attemptId } : {});
      if (data) this.apply(data);
      return data;
    }
    apply(data, skipInterlude, deferAutomatic) {
      const previous = this.model.data.flow,
        oldKey = C.questionKey(this.model.q, this.model.data.review);
      const oldPosition = C.position(this.model.data.flow, this.model.data.review);
      this.saveDraft();
      data = { ...this.boot, ...data };
      this.model.data = data;
      this.timing.observe(data);
      let state = C.decideView(data),
        f = data.flow,
        review = data.stage === 'review' ? data.review : null;
      this.model.q = review ? C.reviewQuestion(review) : f && f.current_question;
      if (this.model.q && f && f.phase === 'retry') this.model.q = { ...this.model.q, retry: true };
      if (!C.sameQuestion(this.model.q, this.model.feedback)) this.model.feedback = null;
      const key = C.questionKey(this.model.q, review),
        saved = this.storage.get('draft:' + key);
      this.model.draft = C.choice(this.model.q, state.endsWith('correction')) ? '' : (saved && saved.text) || '';
      // Resuming an old text question can regenerate its distractors after a catalog edit.
      this.model.selected = saved?.optionId != null
        ? C.options(this.model.q).findIndex(option => option.id === saved.optionId)
        : Number.isInteger(saved?.selected) ? saved.selected : -1;
      if (key !== oldKey) this.model.correctionError = false;
      if (state === 'familiarity') {
        const index = (f.familiarity || []).findIndex((w) => !w.viewed);
        this.model.familiarIndex = Math.max(0, index);
      }
      if (!skipInterlude && f && previous && f.group_index > previous.group_index && !f.completed)
        state = 'group_done';
      else if (!skipInterlude && state === 'question' && f.phase === 'retry') {
        const marker = `${f.group_index}:${f.queue_token}`;
        if (!this.seenRetry.has(marker)) {
          this.seenRetry.add(marker);
          state = 'retry_intro';
        }
      }
      if (this.stale && oldPosition !== C.position(f, review))
        this.view.toast('进度已在其他窗口或设备更新，已同步到最新位置');
      this.stale = false;
      if (this.boot.desktop && deferAutomatic && ['settling', 'review_settling'].includes(state))
        state = 'ready_to_settle';
      this.restoreCorrectionDraft(state);
      this.show(state);
      if (!deferAutomatic && state === 'settling') this.settle(false);
      else if (!deferAutomatic && state === 'review_settling') this.settle(true);
    }
    show(state) {
      this.timing.setState(state);
      this.events.transition();
      this.player.stop();
      this.model.state = state;
      this.model.readFailed = this.boot.desktop && this.lastFailed?.readOnly;
      const familiar = ((this.model.data.flow || {}).familiarity || [])[this.model.familiarIndex];
      this.model.audioUrl = this.boot.desktop
        ? root.DesktopWords.source(this, familiar)
        : C.audioUrl(this.model.q, state, this.model.feedback, familiar);
      this.view.show(this.model);
      if (this.boot.desktop) root.DesktopWords.prepareAudio(this);
      const editable = state.endsWith('question') || (this.boot.desktop && state.endsWith('correction'));
      if (editable && (this.model.draft || this.model.selected >= 0)) {
        this.view.status('待提交', '');
      }
      if (
        state.endsWith('question') &&
        ['audio_to_en', 'audio_to_zh'].includes(C.mode(this.model.q))
      )
        this.player.play(this.model.audioUrl, true);
    }
    action(action, target) {
      if (this.model.busy) return;
      const reviewAction = root.PracticeVocabularyReview?.action(this, action);
      if (reviewAction !== undefined && reviewAction !== false) return reviewAction;
      if (action === 'back') {
        this.saveDraft();
        if (this.boot.review_only || this.boot.desktop) location.assign(this.boot.return_url || '/practice#practiceAssignedTasks');
        else if (this.shell) this.shell.leave('back');
        else location.assign('/practice#practiceAssignedTasks');
        return;
      }
      if (action === 'audio') {
        if (this.boot.desktop) return this.player.play(this.model.audioUrl, false);
        this.player.play((target && target.dataset.audio) || this.model.audioUrl, false);
        return;
      }
      if (action === 'wait') return;
      if (action === 'previous') {
        if (this.model.familiarIndex > 0) {
          this.model.familiarIndex--;
          this.show('familiarity');
        }
        return;
      }
      if (action.startsWith('select:') || action.startsWith('option:')) {
        this.select(action);
        return;
      }
      if (action === 'forgot') {
        this.submit('forgot');
        return;
      }
      if (action !== 'primary') return;
      const state = this.model.state;
      if (this.boot.desktop && state === 'ready_to_settle') return this.settle(this.model.data.stage === 'review');
      if (this.boot.desktop && state === 'pending_write') return this.recover(this.storage.get('pending'));
      if (state === 'review_recall') {
        const recall = this.model.recall;
        if (recall.revealed) recall.index++;
        recall.revealed = !recall.revealed;
        if (recall.index < recall.cards.length) return this.show('review_recall');
        this.show('review_settling');
        return this.settle(true);
      }
      if (state.endsWith('question') || state.endsWith('correction')) this.submit('answer');
      else if (state === 'familiarity') this.nextFamiliar();
      else if (state.endsWith('feedback')) {
        if (Date.now() < this.feedbackUntil) return;
        return this.continueFeedback();
      } else if (state === 'review_gate') this.claimReview();
      else if (state === 'retry_intro' || state === 'group_done') this.apply(this.model.data, true);
      else if (state === 'save_failed' || state === 'settle_failed') this.retry();
      else if (state === 'not_started') this.sync();
    }
    select(action) {
      const count = C.options(this.model.q).length;
      if (!count) return;
      let index = action.startsWith('select:')
        ? Number(action.split(':')[1])
        : (this.model.selected + (action === 'option:next' ? 1 : -1) + count) % count;
      if (index < 0 || index >= count) return;
      this.model.selected = index;
      this.view.message('');
      this.view.status('待提交', '');
      this.saveDraft(true);
      document.querySelectorAll('[data-option]').forEach((node) => {
        const selected = Number(node.dataset.option) === index;
        node.setAttribute('aria-checked', String(selected));
        node.tabIndex = selected ? 0 : -1;
        node.querySelector('.mark').textContent = selected ? (this.boot.desktop ? '已选' : '✓') : '';
        if (selected) node.focus({ preventScroll: true });
      });
    }
    async nextFamiliar() {
      const flow = this.model.data.flow,
        items = flow.familiarity || [],
        index = this.model.familiarIndex,
        item = items[index];
      if (!item) return;
      if (item.viewed) {
        this.model.familiarIndex = Math.min(index + 1, items.length - 1);
        this.show('familiarity');
        return;
      }
      const data = await this.request('familiarity', {
        queue_token: flow.queue_token,
        word_id: item.word_id,
      });
      if (data) this.apply(data);
    }
    async submit(kind) {
      const q = this.model.q;
      if (!q) return;
      if (this.boot.desktop && this.model.awaitingAudio) {
        this.view.toast('请先完整播放本题音频，再提交答案。');
        return;
      }
      const review = this.model.data.stage === 'review' ? this.model.data.review : null,
        correction = this.model.state.endsWith('correction');
      const selecting = C.choice(q, correction);
      const answer = correction && !selecting
        ? C.correctionValue(q, this.model.draft)
        : C.answerValue(q, this.model.draft, this.model.selected);
      if (kind !== 'forgot' && !answer) {
        this.view.message(
          correction
            ? selecting ? '请选择正确释义。' : '请输入正确答案。'
            : selecting ? '请选择一个答案，或点“忘了”。' : '请输入答案，或点“忘了”。',
        );
        return;
      }
      this.saveDraft();
      const flow = this.model.data.flow || {},
        payload = {
          queue_token: review ? review.queue_token : flow.queue_token,
          attempt_id: C.attemptId(this.boot.task_id, q, review, correction),
          answer: kind === 'forgot' ? '' : answer,
          response_kind: kind,
          learning_question_id: q.learning_question_id,
          queue_item_id: q.queue_item_id,
          question_id: q.question_id,
          word_id: q.word_id,
          sense_id: q.sense_id,
          dimension: q.dimension,
          retry: !!q.retry,
          input_mode: 'native',
          supports_correction: true,
          supports_forgot_correction: true,
        };
      if (review)
        Object.assign(payload, {
          session_id: review.session_id,
          session_token: review.session_token,
          review_item_id: q.review_item_id,
        });
      const endpoint = (review ? 'review/' : '') + (correction ? 'corrections' : 'answers');
      const data = await this.request(endpoint, payload);
      if (data) await this.acceptWrite(endpoint, data, payload, q);
    }
    async acceptWrite(kind, data, payload, q) {
      if (kind.endsWith('settle')) this.timing.finish(payload.session_id, payload.duration_seconds);
      if (kind.endsWith('answers')) {
        const feedback = data.feedback || data;
        feedback.local_answer_differs =
          !!feedback.idempotent &&
          !C.sameSavedAnswer(q, feedback.student_answer, payload.answer);
        this.model.feedback = feedback;
        this.model.q = q || this.model.q;
        if (data.review) this.model.data = { ...this.model.data, ...data, stage: 'review' };
        if (feedback.response_kind === 'forgot' && feedback.correction_required) {
          // The correction already shows the answer. Skip the extra "continue"
          // screen and let the server decide which item is still pending.
          this.storage.remove('feedback');
          if (data.review) this.apply({ ...data, stage: 'review' }, true);
          else await this.sync();
          return;
        }
        this.feedbackUntil = feedback.is_correct ? 0 : Date.now() + 500;
        this.rememberFeedback(kind);
        this.show(kind.startsWith('review/') ? 'review_feedback' : 'feedback');
      } else if (kind.endsWith('corrections')) {
        await this.acceptCorrection(kind, data, payload, q);
      } else if (kind === 'review/settle') {
        if (this.boot.review_only) {
          this.apply(data);
          if (data.stage === 'review_done' && data.settlement && payload.session_id)
            root.PracticeMotion?.complete('review:' + payload.session_id, '本批复习完成');
        } else await this.sync();
      } else {
        this.apply(data);
        if (kind === 'settle' && data.stage === 'result' && data.settlement &&
            !data.already_settled && !data.settlement.already_settled)
          root.PracticeMotion?.complete('vocab:' + this.boot.task_id, '背词任务完成');
      }
    }
    async claimReview() {
      const data = await this.request(this.boot.review_only ? 'sync' : 'review/claim', {});
      if (data) {
        this.apply(data);
      }
    }
    async settle(review) {
      if (review) {
        const session = this.model.data.review || {};
        if (!this.model.recall || this.model.recall.session !== session.session_id) {
          const cards = (session.items || []).filter(item => item.recall_cue && item.revealed_answer);
          this.model.recall = { session: session.session_id, cards, index: 0, revealed: false };
        }
        if (this.model.recall.index < this.model.recall.cards.length) return this.show('review_recall');
      }
      const r = this.model.data.review || {},
        f = this.model.data.flow || {},
        payload = {
          queue_token: review ? r.queue_token : f.queue_token,
          duration_seconds: this.timing.snapshot(review ? r.session_id : null),
          supports_correction: true,
          supports_forgot_correction: true,
        };
      if (review)
        Object.assign(payload, { session_id: r.session_id, session_token: r.session_token });
      const kind = review ? 'review/settle' : 'settle',
        data = await this.request(kind, payload);
      if (data) await this.acceptWrite(kind, data, payload);
    }
  }
  Object.assign(Page.prototype, root.PracticeVocabularyRecovery);
  root.PracticeVocabularyPage = Page;
  const node = document.getElementById('pv-boot');
  if (node) {
    const boot = JSON.parse(node.textContent);
    if (boot.desktop && (!root.PracticeAccount?.owner || !root.PracticeAccount.request ||
        typeof root.PracticeVocabularyRecovery?.restoreFeedback !== 'function')) return;
    const page = new Page(boot);
    page.start();
  }
})(window);
