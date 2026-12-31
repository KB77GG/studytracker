(function (root) {
  'use strict';
  const C = root.PracticeVocabularyCore;
  // Recovery uses the exact journaled write, while visibility sync only reads
  // the current domain position. Keep both paths separate from new answers.
  class Recovery {
    discardRecoveredPending(pending) {
      const current = this.storage.get('pending');
      // Applying the recovered position can start an automatic settlement.
      // Never clear that newer write's journal while acknowledging the old one.
      if (current && current.kind === pending.kind &&
          JSON.stringify(current.payload || {}) === JSON.stringify(pending.payload || {}))
        this.storage.remove('pending');
    }
    rememberFeedback(kind) {
      // Keep only the answered question, never the next live question returned
      // in a flow/review payload. Acknowledgement is explicit and survives F5.
      this.storage.put('feedback', {
        version: 1,
        kind,
        question: this.model.q,
        feedback: this.model.feedback,
        draft: this.model.draft,
        review: kind.startsWith('review/')
          ? { session_id: (this.model.data.review || {}).session_id }
          : null,
      });
    }
    restoreFeedback(receipt, state) {
      if (
        !receipt || receipt.version !== 1 || !receipt.question || !receipt.feedback ||
        !['answers', 'review/answers', 'corrections', 'review/corrections'].includes(receipt.kind)
      ) {
        this.storage.remove('feedback');
        return false;
      }
      const review = receipt.kind.startsWith('review/');
      if (this.boot.review_only && (!review || state.stage !== 'review' ||
          !state.review?.session_id || state.review.session_id !== receipt.review?.session_id)) {
        this.storage.remove('feedback');
        return false;
      }
      this.model.data = { ...this.boot, ...state, stage: review ? 'review' : 'learning' };
      if (review) this.model.data.review = receipt.review;
      this.model.q = receipt.question;
      this.model.feedback = receipt.feedback;
      this.model.draft = receipt.draft || '';
      this.timing.observe(this.model.data);
      this.feedbackUntil = Date.now() + 500;
      this.show(review ? 'review_feedback' : 'feedback');
      return true;
    }
    async continueFeedback() {
      const review = this.model.state === 'review_feedback';
      if (this.model.feedback?.correction_feedback && this.model.feedback.local_answer_differs)
        this.storage.put('correction-draft', {
          question: this.model.q,
          review,
          text: this.model.draft || '',
        });
      this.storage.remove('feedback');
      // Always ask for the current position. Another tab may already have
      // advanced, and a restored receipt deliberately contains no next item.
      if (review) await this.claimReview();
      else await this.sync();
    }
    restoreCorrectionDraft(state) {
      const saved = this.storage.get('correction-draft');
      if (!saved || !this.model.q) return;
      if (
        state.endsWith('correction') &&
        saved.review === state.startsWith('review_') &&
        C.sameQuestion(this.model.q, saved.question)
      ) {
        this.model.draft = saved.text;
        this.saveDraft();
      }
      // Never place an old answer into a new question or automatically submit it.
      this.storage.remove('correction-draft');
    }
    async acceptCorrection(kind, data, payload, q) {
      const feedback = data.feedback || data,
        wrong = feedback.correction_is_correct === false,
        savedAnswer = feedback.correction_answer ?? feedback.student_answer ?? payload.answer ?? '',
        differs = !!feedback.idempotent && !C.sameSavedAnswer(q || this.model.q, savedAnswer, payload.answer);
      if ((wrong && feedback.correction_exhausted) || differs) {
        const current = q || this.model.q;
        this.model.feedback = {
          ...feedback,
          is_correct: feedback.correction_is_correct === true,
          correction_feedback: true,
          local_answer_differs: differs,
          response_kind: 'answer',
          student_answer: savedAnswer,
          revealed_answer: feedback.revealed_answer ?? current.revealed_answer,
        };
        this.model.q = current;
        if (data.review) this.model.data = { ...this.model.data, ...data, stage: 'review' };
        this.feedbackUntil = Date.now() + 500;
        this.rememberFeedback(kind);
        this.show(kind.startsWith('review/') ? 'review_feedback' : 'feedback');
        return;
      }
      this.model.draft = '';
      this.saveDraft();
      if (data.review) this.apply({ ...data, stage: 'review' }, true);
      else if (kind.startsWith('review/')) await this.claimReview();
      else await this.sync();
      if (this.boot.desktop && !this.lastFailed && feedback.correction_is_correct === true)
        root.DesktopWordView?.corrected(this.view, this.model);
      if (this.model.state.endsWith('correction') && wrong) {
        this.model.correctionError = true;
        this.show(this.model.state);
      }
    }
    async retry() {
      if (this.boot.desktop && this.lastFailed?.readOnly) return this.start();
      const pending = this.storage.get('pending') || this.recoveryPending || this.lastFailed;
      if (!pending) {
        await this.sync();
        return;
      }
      if (pending.kind.endsWith('corrections') || (this.boot.desktop && pending.verifyFirst)) {
        // Recover a saved attempt before replaying its write, including when
        // browser storage was unavailable and only the in-memory journal remains.
        await this.recover(pending);
        return;
      }
      const data = await this.request(pending.kind, pending.payload || {}, pending.readOnly);
      if (data)
        await this.acceptWrite(
          pending.kind,
          data,
          pending.payload || {},
          pending.context && pending.context.q,
        );
    }
    async recover(pending) {
      if (this.boot.desktop && pending.kind === 'settle') {
        const state = await this.request('state', {}, true);
        if (!state) return;
        if (state.stage === 'result') {
          this.discardRecoveredPending(pending);
          return this.apply(state);
        }
      }
      const review = pending.kind.startsWith('review/');
      if (pending.kind.endsWith('corrections')) {
        this.recoveryPending = pending;
        const result = await this.request('recover', { ...pending.payload, kind: pending.kind });
        if (!result) return;
        if (result.recovered) {
          this.model.draft = pending.context?.draft || '';
          if (review)
            this.model.data = {
              ...this.model.data,
              stage: 'review',
              review: { session_id: pending.payload.session_id },
            };
          await this.acceptCorrection(pending.kind, result, pending.payload, result.question);
          // Commit the visible receipt before discarding the interrupted write.
          // If the subsequent position sync failed, its original journal still
          // permits another safe read of this exact saved correction.
          if (this.model.state.endsWith('feedback') || !this.lastFailed) {
            this.discardRecoveredPending(pending);
            this.recoveryPending = null;
          }
          return;
        }
      }
      const data = await this.request(
        review && !this.boot.review_only ? 'review/claim' : 'sync',
        review ? {} : { attempt_id: pending.attempt_id || '' },
      );
      if (!data) return;
      this.recoveryPending = null;
      const recovered = (data.flow || {}).saved_response || data.saved_response;
      if (recovered && pending.kind.endsWith('answers')) {
        this.apply(data, true, true);
        this.storage.remove('pending');
        if (recovered.response_kind === 'forgot' && this.model.state === 'correction') return;
        this.model.feedback = recovered;
        this.model.q = pending.context && pending.context.q;
        this.feedbackUntil = recovered.is_correct ? 0 : Date.now() + 500;
        this.rememberFeedback(pending.kind);
        this.show('feedback');
        return;
      }
      const savedItem =
        review &&
        ((data.review || {}).items || []).find(
          (item) => item.review_item_id === pending.payload.review_item_id && item.answered,
        );
      if (savedItem && pending.kind === 'review/answers') {
        this.apply(data, true, true);
        this.storage.remove('pending');
        if (savedItem.first_response_kind === 'forgot' && this.model.state === 'review_correction') return;
        this.model.q = pending.context && pending.context.q;
        this.model.feedback = {
          ...savedItem,
          is_correct: savedItem.first_is_correct,
          student_answer: savedItem.first_answer,
          response_kind: savedItem.first_response_kind,
        };
        this.feedbackUntil = savedItem.first_is_correct ? 0 : Date.now() + 500;
        this.rememberFeedback(pending.kind);
        this.show('review_feedback');
        return;
      }
      this.apply(data, true, true);
      const current = C.position(data.flow, data.review);
      if (current === pending.position || pending.kind.endsWith('settle')) {
        const result = await this.request(pending.kind, pending.payload);
        if (result)
          await this.acceptWrite(
            pending.kind,
            result,
            pending.payload,
            pending.context && pending.context.q,
          );
      } else {
        this.storage.remove('pending');
        this.view.toast('已同步到最新进度，未重复提交旧答案。');
        if (this.model.state === 'settling') this.settle(false);
        else if (this.model.state === 'review_settling') this.settle(true);
      }
    }
    async refresh() {
      if (
        this.model.busy ||
        [
          'booting',
          'blocked',
          'save_failed',
          'settle_failed',
          'feedback',
          'review_feedback',
          'review_recall',
          'result',
          'review_done',
          'read_only',
          'locked_future',
        ].includes(this.model.state)
      )
        return;
      this.saveDraft();
      if (this.boot.desktop) return this.start();
      this.stale = true;
      if (this.model.data.stage === 'review') await this.claimReview();
      else await this.sync();
    }
  }
  root.PracticeVocabularyRecovery = {
    discardRecoveredPending: Recovery.prototype.discardRecoveredPending,
    rememberFeedback: Recovery.prototype.rememberFeedback,
    restoreFeedback: Recovery.prototype.restoreFeedback,
    continueFeedback: Recovery.prototype.continueFeedback,
    restoreCorrectionDraft: Recovery.prototype.restoreCorrectionDraft,
    acceptCorrection: Recovery.prototype.acceptCorrection,
    retry: Recovery.prototype.retry,
    recover: Recovery.prototype.recover,
    refresh: Recovery.prototype.refresh,
  };
})(window);
