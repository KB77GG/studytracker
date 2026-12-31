// Desktop uses the shared 2F page and journal. Reading a page, including a
// restored one, never replays writes or settles a completed queue by itself.
(function (root) {
  'use strict';
  const session = ['session_id', 'session_token'];
  const review = [...session, 'review_item_id'];
  const task = ['learning_question_id'];
  const attempt = ['attempt_id', 'queue_token', 'answer'];
  const answer = [...attempt, 'response_kind', 'question_id', 'word_id', 'sense_id', 'dimension'];
  const fields = {
    sync: ['attempt_id'],
    familiarity: ['queue_token', 'word_id'],
    answers: [...task, ...answer, 'queue_item_id', 'retry'],
    corrections: [...task, ...attempt],
    settle: ['queue_token', 'duration_seconds'],
    'review/claim': [],
    'review/continue': session,
    'review/answers': [...review, ...answer],
    'review/corrections': [...review, ...answer],
    'review/settle': [...session, 'queue_token', 'duration_seconds'],
  };
  function body(kind, payload) {
    if (kind === 'sync' && !payload.attempt_id) return {};
    const keys = kind === 'recover'
      ? ['attempt_id', 'kind', ...(payload.kind === 'review/corrections' ? review : task)]
      : fields[kind];
    return Object.fromEntries(keys.map(key => [key, payload[key]]));
  }

  // The full journal (tokens, question and feedback) lives only in this window.
  // Keep one small answer per account/task across application restarts.
  class AnswerStorage {
    constructor(boot, sessionStore) {
      this.session = sessionStore;
      this.task = boot.task_id;
      let local;
      try { if (this.task && boot.identity_key && root.PracticeAccount?.owner) local = root.localStorage; }
      catch (_) { /* Session and memory still work when storage is denied. */ }
      this.local = new root.PracticeVocabularyTransport.Storage(this.task, boot.identity_key, local);
      this.key = 'desktop-answer:v1:' + root.PracticeAccount?.owner;
    }
    get(key) { return this.session.get(key); }
    put(key, value) {
      if (key === 'pending' && /^(review\/)?(answers|corrections)$/.test(value.kind)) {
        const {payload, context} = value;
        if (context?.q) this.remember(context, payload);
      }
      return this.session.put(key, value);
    }
    remove(key) {
      if (key === 'pending') {
        const id = this.get(key)?.attempt_id;
        if (id && id === this.local.get(this.key)?.attempt) this.clearAnswer();
      }
      this.session.remove(key);
    }
    clearAnswer() { this.local.remove(this.key); }
    remember(model, payload) {
      const {q, state, draft} = model, C = root.PracticeVocabularyCore;
      if (root.PracticeAccount?.stale || !q || !/(question|correction)$/.test(state)) return;
      const review = model.review || model.data?.review;
      const correction = state.endsWith('correction');
      const attempt = C.attemptId(this.task, q, review, correction);
      const saved = {
        attempt, mode: C.mode(q), question: q.question_id, correction,
        retry: !!q.retry || q.correction_phase === 'retry', count: q.correction_count || 0,
        item: review ? q.review_item_id : q.learning_question_id, session: review?.session_id,
      };
      if (payload) {
        if (payload.attempt_id !== attempt) return;
        saved.response = payload.response_kind || 'answer';
        saved.answer = payload.answer;
      } else if (C.choice(q, correction)) {
        const option = C.options(q)[model.selected];
        if (!option) return;
        if (option.id != null) saved.optionId = option.id;
        else saved.label = option.label;
      } else if (!draft) {
        if (this.local.get(this.key)?.attempt === attempt) this.clearAnswer();
        return;
      }
      if (draft) saved.text = draft;
      return this.local.put(this.key, saved);
    }
    revive(state) {
      const saved = this.local.get(this.key), C = root.PracticeVocabularyCore;
      if (!saved || !Number.isSafeInteger(saved.item) || typeof saved.attempt !== 'string') return;
      const review = state.stage === 'review' ? state.review : null, flow = state.flow;
      if (saved.session !== review?.session_id || (!review && !flow)) return;
      const previous = {
        [review ? 'review_item_id' : 'learning_question_id']: saved.item,
        retry: saved.retry, mode: saved.mode, correction_count: saved.count,
      };
      if (saved.attempt !== C.attemptId(this.task, previous, review, saved.correction)) return;
      let q = review ? C.reviewQuestion(review) : flow.current_question;
      if (q && flow?.phase === 'retry') q = {...q, retry: true};
      const correction = C.decideView(state).endsWith('correction');
      const same = q && saved.question === q.question_id && saved.mode === C.mode(q) &&
        saved.attempt === C.attemptId(this.task, q, review, correction);
      const draft = typeof saved.text === 'string' ? saved.text : '';
      if (!saved.response) {
        if (!same) return;
        const selected = C.options(q).findIndex(option => saved.optionId != null
          ? option.id === saved.optionId : saved.label != null && option.label === saved.label);
        this.session.put('draft:' + C.questionKey(q, review), {text: draft, selected, optionId: saved.optionId});
        return;
      }
      if (!['answer','forgot'].includes(saved.response) || typeof saved.answer !== 'string') return;
      // A receipt may already exist for an earlier question. Look it up by its
      // original attempt, but a changed position must never receive that answer.
      if (!same) q = previous;
      const canRetry = same && (saved.response === 'forgot' || !C.choice(q, correction) ||
        C.options(q).some((_, index) => C.answerValue(q, '', index) === saved.answer));
      const kind = (review ? 'review/' : '') + (saved.correction ? 'corrections' : 'answers');
      const payload = body(kind, {
        ...q, attempt_id: saved.attempt, answer: saved.answer, response_kind: saved.response,
        retry: !!q.retry, queue_token: (review || flow).queue_token,
        session_id: review?.session_id, session_token: review?.session_token,
      });
      const pending = {
        kind, payload, attempt_id: saved.attempt, context: {q, draft},
        position: canRetry ? C.position(flow, review) : null, verifyFirst: true,
      };
      this.session.put('pending', pending);
      return pending;
    }
  }
  function restore(page, state, pending) {
    if (!pending) pending = page.storage.revive(state);
    if (pending && ['sync', 'review/claim', 'review/continue'].includes(pending.kind)) {
      page.storage.remove('pending');
    } else if (pending) {
      page.model.data = {...page.boot, ...state};
      return page.show('pending_write');
    }
    const receipt = page.storage.get('feedback');
    if (receipt?.review && receipt.review.session_id !== state.review?.session_id)
      page.storage.remove('feedback');
    else if (page.restoreFeedback(receipt, state)) return;
    page.apply(state, false, true);
  }
  const notices = {
    desktop_other_task: '另一份作业有未完成的复习，请从学习桌进入今日错词复习。',
    desktop_mandatory_only: '可选巩固已在其他端开始，请先在那里完成。',
    review_session_unavailable: '本批复习已结束，请返回学习桌重新进入。',
    desktop_paused: '桌面端暂停使用，不再开始新的练习。已保存的进度都在，可在网页上继续。',
    client_upgrade_required: '桌面端需要更新，更新前不再开始新的练习。已保存的进度都在，可在网页上继续。',
    exam_active: '模考正在进行，请先完成模考。已保存的进度都在。',
  };
  function blocked(page, error) {
    if (error.code === 'audio_unavailable') {
      page.storage.remove('pending');
      page.view.toast('音频暂不可用，答案未提交。请重试播放。');
      page.player.interacted = false;
      page.start();
      return true;
    }
    // Finished on another device meanwhile. Nothing can be written any more, the result can be read.
    if (error.code === 'task_completed_read_only' && !page.lastFailed?.readOnly) {
      page.storage.remove('pending');
      page.view.toast('这份作业已在其他设备完成，这里显示它的结果。');
      page.start();
      return true;
    }
    if (!Object.hasOwn(notices, error.code)) return false;
    page.storage.remove('pending');
    page.storage.remove('feedback');
    page.model.message = notices[error.code];
    page.show('blocked');
    return true;
  }
  function source(page, familiar) {
    const {state, q, feedback} = page.model;
    if (state !== 'familiarity' && !/(question|feedback|correction)$/.test(state)) return '';
    const url = root.PracticeVocabularyCore.audioUrl(q, state, feedback, familiar);
    const prefix = page.boot.api_base + '/audio/';
    return url.startsWith(prefix) && /^[a-f0-9]{64}$/.test(url.slice(prefix.length)) ? url : '';
  }

  function gate(page, waiting) {
    page.model.awaitingAudio = waiting;
    const bar = page.view.bar;
    if (!bar) return;
    for (const button of bar.querySelectorAll('[data-action=primary], [data-action=forgot]')) {
      button.disabled = waiting || page.model.busy;
      button.dataset.wasDisabled = String(waiting);
    }
    const hint = bar.querySelector('.hint');
    if (hint) hint.textContent = waiting ? '听完音频后可提交' : '可重播，Enter 提交';
  }

  function prepareAudio(page) {
    const {state, q, audioUrl} = page.model;
    page.model.awaitingAudio = false;
    if (state.endsWith('question') && ['audio_to_en', 'audio_to_zh'].includes(root.PracticeVocabularyCore.mode(q))) {
      gate(page, true);
      if (!audioUrl) page.view.message('音频暂不可用，请刷新重试。');
    }
  }

  function installAudio(page) {
    const player = page.player;
    player.onEnded = audio => {
      if (page.model.awaitingAudio && player.url === page.model.audioUrl && audio.currentTime > 0)
        gate(page, false);
    };
    player.changed = state => {
      page.view.audio(state);
      const stage = page.view.stage;
      if (state === 'loading' && stage) {
        player.audio.hidden = true;
        stage.append(player.audio);
      }
      if (state === 'idle' && !player.audio) stage?.querySelector('audio')?.remove();
      if (state === 'error') {
        if (page.model.awaitingAudio) page.view.message('音频暂不可用，请点上方按钮重试。若持续失败，请联系老师核对词条和录音。');
        else page.view.toast('暂时无法播放，可以重试或继续学习。');
      }
      if (state === 'playing' && page.model.awaitingAudio) page.view.message('');
      if (state === 'idle' && player.audio?.ended) {
        const label = page.view.stage?.querySelector('.pv-audio-label');
        if (label) label.textContent = '重新播放';
      }
      const button = stage?.querySelector('[data-audio]');
      if (button) {
        button.setAttribute('aria-label', button.querySelector('.pv-audio-label').textContent);
      }
    };
  }

  root.DesktopWords = {body, AnswerStorage, restore, blocked, source, prepareAudio, installAudio};
})(window);
