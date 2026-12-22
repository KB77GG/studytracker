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
  function restore(page, state, pending) {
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
    desktop_audio_required: '本批含听音题，请在支持发音的设备上完成。学习进度已保留。',
    desktop_other_task: '另一份作业有未完成的复习，请从学习桌进入今日错词复习。',
    desktop_mandatory_only: '可选巩固已在其他端开始，请先在那里完成。',
    review_session_unavailable: '本批复习已结束，请返回学习桌重新进入。',
  };
  function blocked(page, error) {
    if (!Object.hasOwn(notices, error.code)) return false;
    page.storage.remove('pending');
    page.storage.remove('feedback');
    page.model.message = notices[error.code];
    page.show('blocked');
    return true;
  }
  root.DesktopWords = {body, restore, blocked};
})(window);
