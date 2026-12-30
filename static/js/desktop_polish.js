// Loaded last, only on the desktop gallery. No action here can send answers.
(() => {
  'use strict';
  const body = document.body;
  const paper = body.matches('[data-desktop-reading],[data-desktop-listening]');
  const words = body.matches('.pv[data-desktop-words]');
  const $ = selector => document.querySelector(selector);
  const note = $('[data-reentry]');
  if (note) {
    try {
      if (sessionStorage.getItem('desktop-reenter') === '1') {
        sessionStorage.removeItem('desktop-reenter');
        if (note.hidden) note.hidden = false;
        else note.textContent = '登录已失效，请重新登录。应用未退出时，用原账号可继续本机已保存的听读草稿。';
      }
    } catch (_) { /* No storage is needed to sign in or switch accounts. */ }
  }

  function recovery(title) {
    const dialog = document.createElement('dialog');
    dialog.id = 'desktopRecovery';
    dialog.setAttribute('role', 'alertdialog');
    dialog.setAttribute('aria-labelledby', 'recoveryTitle');
    dialog.setAttribute('aria-describedby', 'recoveryNote');
    dialog.innerHTML = '<h2 id="recoveryTitle"></h2>' +
      '<p id="recoveryNote">已保存的草稿仍在本机。请重新加载，或返回学习桌后再次打开。</p>' +
      '<div><button type="button" autofocus>重新加载</button>' +
      '<a href="/practice/desktop/">返回学习桌</a></div>';
    dialog.querySelector('h2').textContent = title;
    const retry = dialog.querySelector('button');
    retry.onclick = () => location.reload();
    dialog.oncancel = event => event.preventDefault();
    body.append(dialog);
    dialog.showModal();
    retry.focus();
  }

  if (paper && (typeof window.PracticeDelivery?.create !== 'function' ||
      typeof paperResume === 'undefined' || !paperResume?.delivery)) {
    if ($('#submitBtn')) $('#submitBtn').disabled = true;
    return recovery('交卷功能未能加载');
  }
  if (words && (!window.PracticeAccount?.owner || !window.PracticeAccount.request ||
      typeof window.PracticeVocabularyRecovery?.restoreFeedback !== 'function')) {
    $('#pv-stage').setAttribute('aria-busy', 'false');
    $('#pv-save').dataset.tone = 'error';
    $('#pv-save').textContent = '加载失败';
    $('#pv-help').hidden = true;
    $('.pv-inter h2').textContent = '练习未能加载';
    $('.pv-inter p').textContent = '请重新加载后继续。';
    return recovery('未能加载学习进度');
  }
  if (!paper) return;
  const back = $('#spBrand [data-practice-back]');
  if (back) {
    const label = document.createElement('span');
    label.textContent = '返回学习桌';
    back.append(label);
    back.setAttribute('aria-label', label.textContent);
    back.title = label.textContent;
  }
  const size = $('#spSize');
  if (size) {
    // Keep the existing scale cycle and saved preference. Name the active scale.
    function describeSize() {
      const scale = Number(body.style.getPropertyValue('--sp-scale')) || 1;
      size.title = '切换字号，当前 ' + Math.round(scale * 100) + '%';
      size.setAttribute('aria-label', size.title);
    }
    size.addEventListener('click', describeSize);
    describeSize();
  }
})();
