/* Handing in a section of a web mock exam: sending, to be repeated, or confirmed.

   Only the server's confirmation is final. After an attempt which was refused, or which got no
   answer, the page first asks whether the section has been handed in, and only then sends it
   again. Once the time is up it does so by itself, a few times, and then leaves it to the student. */
(function (root) {
  'use strict';
  const LIMIT = 20000; // for one request. The server itself waits for a busy database.
  const PAUSES = [5000, 10000, 20000];
  const LOST = '还没有收到交卷回执，请检查网络。点「重新提交」会先核对，不会重复交卷。';

  // A paper has a bar at the bottom. The button belongs into it, not on top of its last step.
  function place(button) { document.querySelector('.bottom-inner')?.append(button); }

  // The page writes there what became of the last save. Only success may look like one.
  function mark(saved) {
    const show = () => {
      saved.classList.toggle('is-open', !['Saved', 'Restored'].includes(saved.textContent));
      saved.classList.toggle('is-failed', saved.textContent === '保存失败');
    };
    new MutationObserver(show).observe(saved, { childList: true });
    show();
  }

  // ``payload`` returns what to send now. ``confirmed`` and ``failed`` tell the page the outcome.
  function create(ctx, { payload, confirmed, failed }) {
    const button = document.getElementById('examFinishBtn');
    const note = document.getElementById('examFinishNote');
    const pauses = [...PAUSES];
    let state = '', over = false, next = 0;
    place(button);
    mark(document.getElementById('examSavedIndicator'));

    async function request(url, options) {
      const control = new AbortController();
      const alarm = setTimeout(() => control.abort(), LIMIT);
      let response, data;
      try {
        response = await fetch(url, { credentials: 'same-origin', signal: control.signal, ...options });
        data = await response.json();
      } catch (_error) {
        throw new Error(LOST);
      } finally { clearTimeout(alarm); }
      if (response.ok && data.ok) return data;
      throw Object.assign(new Error('交卷没有成功：' + (data.message || data.error || '请稍后重试。')), { final: response.status < 500 });
    }

    async function send() {
      if (state === 'sending' || state === 'confirmed') return;
      const again = state === 'failed';
      state = 'sending';
      button.disabled = true;
      button.textContent = '提交中…';
      try {
        let data = again && await request(ctx.receipt_url, { cache: 'no-store' });
        if (!data?.submitted) {
          data = await request(ctx.submit_url, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload())
          });
        }
        state = 'confirmed';
        note.hidden = true;
        try { confirmed?.(); } catch (_error) { /* A blocked store has nothing to clear. */ }
        window.location.href = data.next_url || ctx.next_url;
      } catch (error) { explain(error); }
    }

    function explain(error) {
      state = 'failed';
      const pause = over && !error.final ? pauses.shift() : undefined;
      if (over) next = performance.now() + (pause ?? Infinity);
      button.hidden = button.disabled = false;
      button.textContent = '重新提交';
      note.hidden = false;
      note.textContent = error.message +
        (over ? '时间已到，按时保存的答案不会丢。' + (pause ? '页面会自动重试。' : '请点「重新提交」。') : '');
      failed?.();
    }

    return {
      send,
      begun: () => Boolean(state),
      // The deadline has passed. Called every second from then on.
      due() {
        over = true;
        if (performance.now() >= next) void send();
      }
    };
  }

  root.MockExamHandIn = { create };
}(typeof globalThis !== 'undefined' ? globalThis : this));
