"""Scripts of the web exam papers as they were approved with 2G.

The byte-for-byte check in test_exam_integrity_e2e.py puts them back in place of the present ones.
Those have tests of their own: test_exam_hand_in.js, test_exam_last_seconds.js,
test_listening_draft_restore.js and test_exam_reading_restore.js.
"""

# Where a script begins, and what comes after it. A page has one "draft".
PLACES = {
    "draft": [
        ("async function persistAnswers(", "function resultHtml("),
        ("function updateExamSavedIndicator(", "function escapeHtml("),
    ],
    "shell": [
        ("practiceShellController = practiceContext?.embed_review", "initReadingSplitter();\n"),
        (
            "practiceShellController = practiceContext?.embed_review",
            "render();\nif (paperResume) {",
        ),
    ],
    "hand-in": [("  const ctx = window.EXAM_CONTEXT;\n", "})();\n</script>")],
}
APPROVED = {
    "listening": {
        "draft": r"""async function persistAnswers(reason = 'local') {
  if (practiceRedo.resume?.persist && (practiceRedo.resume.blocked() || !practiceRedo.suppressDraftWrites())) {
    try { await practiceRedo.resume.persist(answerSnapshot(), reason, null, Array.from(flaggedQuestions)); }
    catch (_) { return false; }
    refreshAnsweredCount(); syncQuestionNav(latestResults);
    return true;
  }
  if (practiceContext?.read_only || practiceRedo.suppressDraftWrites()) return true;
  const snapshot = answerSnapshot();
  try {
    practiceRedo.resume?.capture();
    localStorage.setItem(storageKey, JSON.stringify(snapshot));
    refreshAnsweredCount();
    syncQuestionNav(latestResults);
  } catch (_error) {
    return false;
  }
  if (!persistenceContext?.draft_url || reason === 'local') return true;
  const indicator = document.getElementById('examSavedIndicator');
  if (indicator) indicator.textContent = 'Saving…';
  try {
    const response = await fetch(persistenceContext.draft_url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      keepalive: reason === 'pagehide' || reason === 'visibilitychange',
      body: JSON.stringify({ answers: snapshot })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      if (data.submitted && data.next_url) window.location.replace(data.next_url);
      throw new Error(data.error || 'draft_save_failed');
    }
    if (indicator) indicator.textContent = 'Saved';
    return true;
  } catch (_error) {
    if (indicator) indicator.textContent = 'Not saved';
    return false;
  }
}

function saveAnswers() {
  if (practiceContext?.read_only) return true;
  const saved = persistAnswers('local');
  if (saved) practiceShellController?.markDirty();
  else practiceShellController?.setStatus('保存失败，点击重试', 'error');
  return saved;
}

function applyAnswerRows(rows) {
  document.querySelectorAll('.answer-unit').forEach(unit => {
    if (unit.dataset.kind === 'text-parts') {
      PracticeRenderers.restoreMultiBlankValue(unit, '');
    } else if (unit.dataset.kind === 'radio' || unit.dataset.kind === 'checkboxes' || unit.dataset.kind === 'checkbox-set') {
      unit.querySelectorAll('input').forEach(input => { input.checked = false; });
    } else {
      unit.value = '';
    }
  });
  document.querySelectorAll('.answer-unit').forEach(unit => {
    const value = rows[unit.dataset.id];
    if (!value) return;
    if (unit.dataset.kind === 'text-parts') {
      PracticeRenderers.restoreMultiBlankValue(unit, value);
    } else if (unit.dataset.kind === 'radio') {
      const input = unit.querySelector(`input[value="${CSS.escape(value)}"]`);
      if (input) input.checked = true;
    } else if (unit.dataset.kind === 'checkboxes' || unit.dataset.kind === 'checkbox-set') {
      splitLetters(value).forEach(letter => {
        const input = unit.querySelector(`input[value="${CSS.escape(letter)}"]`);
        if (input) input.checked = true;
      });
    } else {
      unit.value = value;
    }
  });
  refreshAnsweredCount();
  syncQuestionNav();
}

function restoreAnswers() {
  if (practiceRedo.resume?.outstanding || practiceContext?.read_only) return;
  let rows = {};
  try { rows = JSON.parse(localStorage.getItem(storageKey) || '{}') || {}; } catch (err) { rows = {}; }
  applyAnswerRows(rows);
  if (Object.values(rows).some(value => String(value || '').trim()) && practiceShellController?.markRestored?.()) {
    const indicator = document.getElementById('examSavedIndicator');
    if (indicator) indicator.textContent = 'Restored';
  }
}

async function restoreServerAnswers() {
  if (!persistenceContext?.draft_url || historyAttemptId || practiceRedo.skipRestore()) return;
  try {
    const response = await fetch(persistenceContext.draft_url, { credentials: 'same-origin' });
    const data = await response.json();
    if (!response.ok || !data.ok || !data.answers || practiceRedo.skipRestore()) return;
    const local = JSON.parse(localStorage.getItem(storageKey) || '{}') || {};
    applyAnswerRows({ ...data.answers, ...local });
    if (Object.values(data.answers).some(value => String(value || '').trim()) && practiceShellController?.markRestored?.()) {
      const indicator = document.getElementById('examSavedIndicator');
      if (indicator) indicator.textContent = 'Restored';
    }
  } catch (_error) {
    // Local session draft remains available when server recovery is unreachable.
  }
}

""",
        "shell": r"""practiceShellController = practiceContext?.embed_review ? null : PracticeShell.init({
  fallbackUrl: persistenceContext?.exit_url || "{{ url_for('listening_test_index') }}",
  fallbackMode: isMockExamReview ? 'mock_exam_review' : examContext ? 'mock_exam_process' : practiceContext ? 'task_detail' : 'listening_tests',
  confirmExit: ({ dirty, saving }) => !practiceContext?.read_only && Boolean(
    dirty || saving || (examContext?.started_at && examContext?.deadline_at)
  ),
  initialSaved: false,
  beforeLeave: () => {
    try { paperResume?.capture(); }
    catch (_) { practiceShellController.setStatus('保存失败，点击重试', 'error'); return false; }
  },
  save: persistAnswers
});
""",
        "hand-in": r"""  const ctx = window.EXAM_CONTEXT;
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
    },
    "reading": {
        "draft": r"""function updateExamSavedIndicator(label = "Saved") {
  const indicator = document.getElementById("examSavedIndicator");
  if (indicator) indicator.textContent = label;
}

async function persistExamDraft(reason = "local") {
  if (practiceRedo.resume?.persist && (practiceRedo.resume.blocked() || !practiceRedo.suppressDraftWrites())) {
    try { await practiceRedo.resume.persist(answers, reason, null, Array.from(flaggedQuestions)); }
    catch (_) { return false; }

    return true;
  }
  if (practiceContext?.read_only || practiceRedo.suppressDraftWrites()) return true;
  try {
    practiceRedo.resume?.capture();
    localStorage.setItem(examDraftStorageKey, JSON.stringify(answers));
  } catch (_error) {
    updateExamSavedIndicator("Not saved");
    return false;
  }
  if (!persistenceContext?.draft_url || reason === "local") return true;
  updateExamSavedIndicator("Saving…");
  try {
    const response = await fetch(persistenceContext.draft_url, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      keepalive: reason === "pagehide" || reason === "visibilitychange",
      body: JSON.stringify({ answers })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      if (data.submitted && data.next_url) window.location.replace(data.next_url);
      throw new Error(data.error || "draft_save_failed");
    }
    updateExamSavedIndicator();
    return true;
  } catch (_error) {
    updateExamSavedIndicator("Not saved");
    return false;
  }
}

function restoreExamDraft() {
  if (practiceRedo.resume?.outstanding || practiceContext?.read_only) return;
  try {
    const saved = JSON.parse(localStorage.getItem(examDraftStorageKey) || "{}");
    if (saved && typeof saved === "object" && !Array.isArray(saved)) {
      Object.assign(answers, saved);
      if (Object.values(saved).some(value => String(value || '').trim()) && practiceShellController?.markRestored?.()) {
        updateExamSavedIndicator("Restored");
      }
    }
  } catch (_error) {
    /* A blocked store must not prevent rendering, or erase an existing draft. */
  }
}

{% if exam_context %}function fillReadingExamControl(control, value) {
  if (control.matches(".choice-stack")) {
    const selected = splitLetters(value);
    control.querySelectorAll("input").forEach(input => {
      const checked = input.type === "checkbox"
        ? selected.includes(input.value.trim().toUpperCase())
        : input.value === value;
      if (input.checked !== checked) input.checked = checked;
    });
    return;
  }
  const active = document.activeElement;
  const selection = control.contains(active) && active.selectionStart != null
    ? [active.selectionStart, active.selectionEnd, active.selectionDirection] : null;
  if (control.dataset.kind === "text-parts") {
    PracticeRenderers.restoreMultiBlankValue(control, value);
  } else if (control.value !== value) {
    control.value = value;
  }
  if (selection) active.setSelectionRange(...selection);
}

function mergeReadingExamDraft(remote, panel, composing) {
  // Local restore, input, change and clear all populate answers synchronously.
  // A present key (including "") wins even if writing localStorage failed.
  const added = new Set();
  for (const question of allQuestions()) {
    const id = String(question.id);
    if (Object.hasOwn(answers, id) || typeof remote[id] !== "string") continue;
    answers[id] = remote[id];
    added.add(id);
  }
  if (!added.size) return;
  panel.querySelectorAll("[data-qid]").forEach(control => {
    const id = control.dataset.qid;
    if (!added.has(id)) return;
    const active = document.activeElement;
    if (composing.has(active) && control.contains(active)) {
      // A cancelled composition may produce no input. A committed edit owns the field.
      active.addEventListener("compositionend", event => {
        if (!event.data && !active.value && active.isConnected) fillReadingExamControl(control, answers[id]);
      }, { once: true });
      return;
    }
    fillReadingExamControl(control, answers[id]);
  });
  updateSummary();
  syncQuestionNav();
  // Cache server-only fields for the next synchronous restore. A completed
  // submission removes this key and must never have it recreated by a late GET.
  if (document.getElementById("examFinishBtn")?.disabled) return;
  if (Array.from(added).some(id => answers[id].trim()) && practiceShellController?.markRestored?.()) {
    updateExamSavedIndicator("Restored");
  }
  persistExamDraft();
}

async function restoreReadingExamDraft() {
  if (!examContext.draft_url) return true;
  if (historyAttemptId || practiceRedo.skipRestore()) return false;
  const panel = document.getElementById("questionPanel");
  // Composition can start before the first input event, even on a newly switched passage.
  const composing = new WeakSet();
  const start = event => composing.add(event.target);
  const end = event => composing.delete(event.target);
  panel.addEventListener("compositionstart", start);
  panel.addEventListener("compositionend", end);
  // A stalled read must not leave the manual hand-in waiting indefinitely.
  // Aborting also covers a response whose JSON body has stopped arriving.
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  let data;
  try {
    const response = await fetch(examContext.draft_url, { credentials: "same-origin", signal: controller.signal });
    if (!response.ok) return false;
    data = await response.json();
  } catch (_error) {
    // Keep the live local answers and controls when the read fails.
    return false;
  } finally {
    clearTimeout(timeout);
    panel.removeEventListener("compositionstart", start);
    panel.removeEventListener("compositionend", end);
  }
  if (!data?.ok || !data.answers || Array.isArray(data.answers)
      || typeof data.answers !== "object" || practiceRedo.skipRestore()) return false;
  mergeReadingExamDraft(data.answers, panel, composing);
  return true;
}

// Autosave and manual hand-in share the same in-flight read. A failed read
// can be retried without losing changes or replacing a complete server draft.
let readingExamRestore;
function ensureReadingExamDraft() {
  if (!readingExamRestore) {
    readingExamRestore = restoreReadingExamDraft().then(ready => {
      if (!ready) readingExamRestore = null;
      return ready;
    });
  }
  return readingExamRestore;
}

async function saveReadingExamDraft(reason) {
  // PUT replaces the whole draft. Only remote writes wait for the initial
  // read. Typing and the synchronous local save never wait for it.
  if (!await ensureReadingExamDraft()) {
    updateExamSavedIndicator("Not saved");
    return false;
  }
  if (document.getElementById("examFinishBtn")?.disabled) return false;
  return persistExamDraft(reason);
}

{% endif -%}
async function restoreServerExamDraft() {
  if (!persistenceContext?.draft_url || historyAttemptId || practiceRedo.skipRestore()) return;
  try {
    const response = await fetch(persistenceContext.draft_url, { credentials: "same-origin" });
    const data = await response.json();
    if (!response.ok || !data.ok || !data.answers || practiceRedo.skipRestore()) return;
    const local = JSON.parse(localStorage.getItem(examDraftStorageKey) || "{}") || {};
    Object.assign(answers, data.answers, local);
    renderPassage(testData.passages.find((passage) => passage.id === currentPassageId));
    if (Object.values(data.answers).some(value => String(value || '').trim()) && practiceShellController?.markRestored?.()) {
      updateExamSavedIndicator("Restored");
    }
    updateSummary();
    syncQuestionNav();
  } catch (_error) {
    // Local session draft remains available when server recovery is unreachable.
  }
}

""",
        "shell": r"""{% if exam_context %}function initReadingExamShell(persistExamDraft) {
{% endif %}practiceShellController = practiceContext?.embed_review ? null : PracticeShell.init({
  fallbackUrl: persistenceContext?.exit_url || (rawTestData.source === 'ninefen' ? '/practice/sprint/reading' : rawTestData.source === 'idictation_reading_jijing' ? "{{ url_for('reading_jijing_index') }}" : "{{ url_for('reading_test_index') }}"),
  fallbackMode: isMockExamReview ? 'mock_exam_review' : examContext ? 'mock_exam_process' : practiceContext ? 'task_detail' : (rawTestData.source === 'ninefen' ? 'exam_sprint' : rawTestData.source === 'idictation_reading_jijing' ? 'reading_jijing' : 'reading_tests'),
  confirmExit: ({ dirty, saving }) => !practiceContext?.read_only && Boolean(
    dirty || saving || (examContext?.started_at && examContext?.deadline_at)
  ),
  initialSaved: false,
  beforeLeave: () => {
    try { paperResume?.capture(); }
    catch (_) { practiceShellController.setStatus('保存失败，点击重试', 'error'); return false; }
  },
  save: persistExamDraft
});
{% if exam_context %}}

initReadingExamShell(saveReadingExamDraft);
{% endif %}restoreExamDraft();
{% if exam_context %}ensureReadingExamDraft();
{% else %}restoreServerExamDraft();
{% endif %}""",
        "hand-in": r"""  const ctx = window.EXAM_CONTEXT;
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
    },
    "writing": {
        "hand-in": r"""  const ctx = window.EXAM_CONTEXT;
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
    },
}
