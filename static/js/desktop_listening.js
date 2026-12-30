// Loaded only by the assigned desktop listening template. All grades come from
// the submitted round, including recovery after a lost response.
function showListeningReceipt(data) {
  const sub = data.submission;
  if (!data.synced || !data.attempt_id || sub?.task_id !== practiceContext.task_id ||
      !sub.results?.length || !sub.answers) throw Error('invalid_receipt');
  window.DesktopListeningClips?.clear();
  audio.pause();
  practiceContext.read_only = true;
  practiceContext.can_write = false;
  practiceRedo.submitted(sub, data.attempt_id);
  lockReadOnlyReviewControls();
  if (paperResume.delivery.summary(data)) return;
  if (!data.review || data.material_version !== test.material_version) throw Error('missing_review');
  document.body.dataset.receipt = String(data.attempt_id);
  Object.assign(test, data.review);
  window.DesktopListeningClips?.bind(data);
  applyAnswerRows(sub.answers);
  applyServerResults(sub.results);
  document.body.classList.add('show-answers', 'result-mode');
  setExperienceMode('review');
  document.getElementById('practiceShellMode').textContent = '复盘';
  document.getElementById('resultBox').innerHTML = resultHtml(
    sub.correct_count, sub.total_count, sub.wrong_numbers || [], '已同步后台');
  openReviewCard(currentQuestionId || allQuestions()[0].id);
  practiceShellController.markSaved();
}

async function loadExistingSubmission(recovered) {
  if (!recovered && (paperResume.delivery.check(loadExistingSubmission) || practiceRedo.skipRestore())) return;
  try {
    const response = recovered || await DesktopReceipt.load(practiceContext.submission_url, practiceContext);
    const data = await response.json();
    if (!response.ok || !data.ok || PracticeAccount.stale) return PracticeAccount.leaveDesk();
    if (data.submission) showListeningReceipt(data);
    else if (practiceContext.read_only) PracticeAccount.leaveDesk();
  } catch (_) {
    if (practiceContext.read_only) PracticeAccount.leaveDesk();
  }
}

async function submitListeningPaper() {
  if (practiceContext.read_only || !experienceCapabilities.canSubmitForScoring ||
      !paperResume?.delivery || !PracticeAccount.owner || PracticeAccount.stale) return;
  practiceRedo.setBusy(true);
  try {
    const response = await paperResume.delivery.send(practiceContext.submit_url, {
      method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({
        ...paperResume.payload, answers:answerSnapshot(), task_id:practiceContext.task_id,
        duration_seconds:Math.round(paperResume.elapsed()/1000), section_number:assignedSectionNumber
      })
    });
    if (!response || PracticeAccount.stale) return;
    const data = await response.json();
    if (!response.ok || !data.ok) {
      if (paperResume.conflict(data.error)) return;
      throw Error('submission_failed');
    }
    showListeningReceipt(data);
  } catch (_) {
    if (practiceContext.read_only) return PracticeAccount.leaveDesk();
    practiceShellController.setStatus('交卷未确认，请重试', 'error');
  } finally {
    practiceRedo.setBusy(false);
  }
}
