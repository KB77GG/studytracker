"""The script behind the hand-in button of the web exam papers as it was approved with 2G.

The byte-for-byte check in test_exam_integrity_e2e.py puts it back in place of the present one.
"""

APPROVED = {
    "listening": r"""  const ctx = window.EXAM_CONTEXT;
  let deadlineMs = ctx.deadline_at ? Date.parse(ctx.deadline_at) : 0;
  const countdown = document.getElementById('examCountdown');
  const finishBtn = document.getElementById('examFinishBtn');
  const sectionLabel = ctx.section_label || '本部分';
  let submitted = false;

  function lastPartIndex() {
    return (typeof test !== 'undefined' && test.sections) ? test.sections.length - 1 : 0;
  }
  function isLastPart() {
    return (typeof activeSectionIndex === 'undefined') || activeSectionIndex >= lastPartIndex();
  }
  function updateFinishBtn() {
    if (submitted) return;
    if (ctx.section === 'listening' && !window.__simulationAudioComplete) {
      finishBtn.hidden = true;
      return;
    }
    finishBtn.hidden = false;
    const last = isLastPart();
    finishBtn.textContent = last ? `提交并结束 ${sectionLabel}` : '下一部分 →';
    finishBtn.classList.toggle('is-final', last);
  }
  window.__onExamSectionChange = updateFinishBtn;
  window.addEventListener('simulation:audio-complete', updateFinishBtn);
  window.addEventListener('simulation:started', (event) => {
    deadlineMs = Date.parse(event.detail.deadline_at);
    tick();
  });
  window.addEventListener('simulation:deadline', (event) => {
    deadlineMs = Date.parse(event.detail.deadline_at);
    tick();
  });

  function fmt(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
  }

  function tick() {
    if (!deadlineMs) { countdown.textContent = '--:--'; return; }
    const remaining = deadlineMs - Date.now();
    countdown.textContent = fmt(remaining);
    countdown.classList.toggle('is-warning', remaining <= 10 * 60_000);
    countdown.classList.toggle('is-critical', remaining <= 5 * 60_000);
    if (remaining <= 0 && !submitted) {
      submitted = true;
      forceSubmit();
    }
  }

  async function forceSubmit() {
    const finishBtn = document.getElementById('examFinishBtn');
    if (finishBtn) { finishBtn.disabled = true; finishBtn.textContent = '提交中...'; }
    const answers = (typeof answerSnapshot === 'function') ? answerSnapshot() : {};
    const startedAt = (typeof practiceStartedAt !== 'undefined') ? practiceStartedAt : Date.now();
    try {
      const resp = await fetch(ctx.submit_url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          answers,
          duration_seconds: Math.max(0, Math.round((Date.now() - startedAt) / 1000))
        })
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || 'submit_failed');
      localStorage.removeItem(storageKey);
      localStorage.removeItem(noteStorageKey);
      localStorage.removeItem(flagStorageKey);
      window.location.href = data.next_url || ctx.next_url;
    } catch (err) {
      if (finishBtn) { finishBtn.disabled = false; finishBtn.textContent = 'Finish section'; }
      alert('提交失败：' + (err.message || err) + '\n请检查网络后重试。');
    }
  }

  finishBtn.addEventListener('click', () => {
    if (submitted) return;
    if (!isLastPart()) {
      switchSection(activeSectionIndex + 1);
      return;
    }
    if (!confirm(`确定提交并结束 ${sectionLabel}？提交后无法修改，进入下一科目。`)) return;
    submitted = true;
    forceSubmit();
  });

  updateFinishBtn();
  setInterval(tick, 1000);
  tick();
""",
    "reading": r"""  const ctx = window.EXAM_CONTEXT;
  const deadlineMs = ctx.deadline_at ? Date.parse(ctx.deadline_at) : 0;
  const countdown = document.getElementById('examCountdown');
  const finishBtn = document.getElementById('examFinishBtn');
  const sectionLabel = ctx.section_label || '本部分';
  let submitted = false;

  function passageList() {
    return (typeof testData !== 'undefined' && testData.passages) ? testData.passages : [];
  }
  function currentPassageIndex() {
    return passageList().findIndex((p) => p.id === currentPassageId);
  }
  function isLastPassage() {
    const list = passageList();
    return list.length === 0 || currentPassageIndex() >= list.length - 1;
  }
  function gotoPassage(id) {
    currentPassageId = id;
    document.querySelectorAll('[data-passage-tab]').forEach((item) => item.classList.toggle('active', item.dataset.passageTab === id));
    renderPassage(passageList().find((p) => p.id === id));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function updateFinishBtn() {
    if (submitted) return;
    const last = isLastPassage();
    finishBtn.textContent = last ? `提交并结束 ${sectionLabel}` : '下一部分 →';
    finishBtn.classList.toggle('is-final', last);
  }
  window.__onExamPassageChange = updateFinishBtn;

  function fmt(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
  }

  function tick() {
    if (!deadlineMs) { countdown.textContent = '--:--'; return; }
    const remaining = deadlineMs - Date.now();
    countdown.textContent = fmt(remaining);
    countdown.classList.toggle('is-warning', remaining <= 10 * 60_000);
    countdown.classList.toggle('is-critical', remaining <= 5 * 60_000);
    if (remaining <= 0 && !submitted) {
      submitted = true;
      forceSubmit();
    }
  }

  async function forceSubmit() {
    const finishBtn = document.getElementById('examFinishBtn');
    if (finishBtn) { finishBtn.disabled = true; finishBtn.textContent = '提交中...'; }
    const startedAtLocal = (typeof startedAt !== 'undefined') ? startedAt : Date.now();
    try {
      const resp = await fetch(ctx.submit_url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          answers,
          duration_seconds: Math.floor((Date.now() - startedAtLocal) / 1000)
        })
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || 'submit_failed');
      if (examDraftStorageKey) localStorage.removeItem(examDraftStorageKey);
      window.location.href = data.next_url || ctx.next_url;
    } catch (err) {
      if (finishBtn) { finishBtn.disabled = false; finishBtn.textContent = 'Finish section'; }
      alert('提交失败：' + (err.message || err) + '\n请检查网络后重试。');
    }
  }

  let checkingDraft = false;
  finishBtn.addEventListener('click', async () => {
    if (submitted) return;
    if (!isLastPassage()) {
      const next = passageList()[currentPassageIndex() + 1];
      if (next) gotoPassage(next.id);
      return;
    }
    // Only manual hand-in waits. The deadline can take ownership while the
    // draft is in flight, in which case no confirmation or second POST follows.
    if (checkingDraft) return;
    checkingDraft = true;
    finishBtn.textContent = '正在核对草稿…';
    const ready = await ensureReadingExamDraft();
    checkingDraft = false;
    if (submitted || !isLastPassage()) return;
    if (!ready) {
      finishBtn.textContent = '草稿读取失败，点击重试';
      return;
    }
    updateFinishBtn();
    if (!confirm(`确定提交并结束 ${sectionLabel}？提交后无法修改，进入下一科目。`)) return;
    submitted = true;
    forceSubmit();
  });

  updateFinishBtn();
  setInterval(tick, 1000);
  tick();
""",
    "writing": r"""  const ctx = window.EXAM_CONTEXT;
  const deadlineMs = ctx.deadline_at ? Date.parse(ctx.deadline_at) : 0;
  const startedAt = Date.now();
  const countdown = document.getElementById('examCountdown');
  const saved = document.getElementById('examSavedIndicator');
  const ta1 = document.getElementById('essayTask1');
  const ta2 = document.getElementById('essayTask2');
  let submitted = false;
  let dirty = false;

  function wordCount(text) {
    const m = (text || '').trim().match(/\S+/g);
    return m ? m.length : 0;
  }

  function updateCount(ta) {
    const n = wordCount(ta.value);
    const el = document.getElementById('countTask' + ta.dataset.task);
    const min = parseInt(el.dataset.min || '0', 10);
    el.textContent = n + ' 词';
    el.classList.toggle('is-ok', n >= min);
    el.classList.toggle('is-under', n < min);
  }

  function markDirty() { dirty = true; }

  [ta1, ta2].forEach((ta) => {
    updateCount(ta);
    ta.addEventListener('input', () => { updateCount(ta); markDirty(); });
  });

  function payload() {
    return { essay_task1: ta1.value, essay_task2: ta2.value };
  }

  async function saveDraft() {
    if (submitted || !dirty) return;
    dirty = false;
    saved.textContent = 'Saving…';
    try {
      const resp = await fetch(DRAFT_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(payload()),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || 'save_failed');
      saved.textContent = 'Saved';
    } catch (err) {
      dirty = true;
      saved.textContent = '保存失败';
    }
  }

  function fmt(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
  }

  function tick() {
    if (!deadlineMs) { countdown.textContent = '--:--'; return; }
    const remaining = deadlineMs - Date.now();
    countdown.textContent = fmt(remaining);
    if (remaining < 60000) countdown.classList.add('is-warning');
    if (remaining <= 0 && !submitted) {
      submitted = true;
      forceSubmit();
    }
  }

  async function forceSubmit() {
    const btn = document.getElementById('examFinishBtn');
    btn.disabled = true;
    btn.textContent = '提交中…';
    try {
      const resp = await fetch(ctx.submit_url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(Object.assign(payload(), {
          duration_seconds: Math.max(0, Math.round((Date.now() - startedAt) / 1000)),
        })),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || 'submit_failed');
      window.location.href = data.next_url || ctx.next_url;
    } catch (err) {
      submitted = false;
      btn.disabled = false;
      btn.textContent = 'Submit Writing';
      alert('提交失败：' + (err.message || err) + '\n请检查网络后重试。');
    }
  }

  document.getElementById('examFinishBtn').addEventListener('click', () => {
    if (submitted) return;
    if (!confirm('确定提交写作？提交后无法修改。')) return;
    submitted = true;
    forceSubmit();
  });

  setInterval(saveDraft, 30000);
  setInterval(tick, 1000);
  tick();
  PracticeShell.init({
    fallbackUrl: ctx.exit_url,
    fallbackMode: 'mock_exam_process',
    confirmExit: true,
    initialSaved: true,
    save: async () => {
      if (!dirty) return true;
      await saveDraft();
      return !dirty;
    }
  });
""",
}
