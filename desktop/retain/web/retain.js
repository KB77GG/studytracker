(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const dialog = el('clearDialog');
  const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
  let kept, submit, anchor;

  function captions() {
    el('term').textContent = t(
      '退出账号后，本次演练内可续读。关闭演练会丢弃临时记录。想在这台模拟设备上跨次续读，请登录后在书架选择保留。中英文端分开保存，也可分别清除。',
      'Sign out and resume during this demo. Closing the demo discards temporary records. To keep them on this simulated device, choose Keep on the shelf. Keep or clear each language separately.');
    el('logout').title = t('退出账号，不清除学习记录', 'Sign out without clearing records');
  }

  function footer() {
    el('private').textContent = t('中英文端分别记录，退出账号不会清除。', 'Editions save separately. Signing out keeps your records.');
  }

  function storageError() {
    el('message').textContent = t('暂时无法核对学习记录，请重新打开。', 'Unable to check study records. Reopen to try again.');
  }

  function label(state, fallback) {
    if (kept === undefined) return fallback;
    if (state === 'saved') return kept ? t('已存到本机', 'Saved on device') : t('已存 · 仅本次', 'Saved for demo');
    if (state !== 'idle') return fallback;
    return kept ? t('本机保留 · 中文', 'On device · EN') : t('仅本次 · 中文', 'This demo · EN');
  }

  function reset(signedOut) {
    if (signedOut) {
      kept = undefined;
      el('private').textContent = el('notice').textContent = '';
    }
    anchor = submit = null;
    if (dialog.open) dialog.close();
    for (const id of ['clearTitle','clearImpact','clearScope','cancelClear','confirmClear']) {
      el(id).textContent = '';
    }
  }

  function cancel() {
    if (!dialog.open) return false;
    const spot = anchor;
    reset(false);
    if (spot?.button.isConnected) {
      spot.button.focus({preventScroll:true});
      window.scrollTo(0, spot.y);
    }
    return true;
  }

  function ask(button, who, apply) {
    if (dialog.open) return;
    anchor = {button, y:scrollY};
    submit = apply;
    el('clearTitle').textContent = t('清除' + who + '的中文端记录？', 'Clear English records for ' + who + '?');
    el('clearImpact').textContent = t(
      '这台模拟设备上的自由阅读和任务精读记录都会清除，包括旧版和已撤回篇目的进度、标词、收藏、解析和译文设置。',
      'This removes progress, marked words, saved sentences and display settings for free reading and assignments on this simulated device, including older and withdrawn texts.');
    el('clearScope').textContent = t(
      '清除后无法在应用内恢复，之后默认只存本次。任务和原文不变，不影响英文端或其他学员。',
      'This cannot be undone in the app. New records will be temporary. Assignments, source texts, the Chinese edition and other students are unaffected.');
    el('cancelClear').textContent = t('取消', 'Cancel');
    el('confirmClear').textContent = t('确认清除', 'Clear records');
    dialog.showModal();
    dialog.scrollTop = 0;
    el('cancelClear').focus({preventScroll:true});
  }

  dialog.oncancel = event => { event.preventDefault(); cancel(); };
  el('cancelClear').onclick = cancel;
  el('confirmClear').onclick = () => {
    if (!dialog.open || !submit) return;
    const apply = submit;
    reset(false);
    apply();
  };

  function message(result) {
    if (!result) return '';
    if (!result.ok || result.keep !== kept) return t(
      '未能确认操作结果。请核对当前保留状态和学习记录。', 'Action unconfirmed. Check the current setting and records.');
    return kept ? t('已保留本次和今后的记录。', 'Current and future records will be kept.') :
      t('本端记录已清除，之后仅存本次。', 'Records cleared. New records are temporary.');
  }

  function setting(retained) {
    if (typeof retained !== 'boolean') throw new Error('Missing storage setting');
    kept = retained;
  }

  function attach({retained, damaged, scope, ticket}, choice, remember) {
    setting(retained);
    const panel = el('retention'), keep = el('keepRecords'), clear = el('clearRecords');
    const who = el('student').textContent;
    const owner = who + t(' · 中文端', ' · English');
    panel.dataset.kept = String(kept);
    panel.hidden = false;
    el('retentionState').textContent = owner + (kept ?
      t(' · 本机保留，关闭演练后仍可续读', ' · Kept on this device across demos') :
      t(' · 关闭演练后清空', ' · Discarded when this demo ends'));
    keep.hidden = kept;
    keep.textContent = t('在本机保留', 'Keep on device');
    clear.textContent = t('清除记录', 'Clear records');
    el('damagedRecords').textContent = damaged ? t(
      '部分记录损坏，相关篇目已暂停读取。清除会一并移除这些记录。',
      'Some records are damaged. Affected texts are paused. Clearing also removes these records.') : '';
    el('retentionMessage').textContent = message(choice.result);
    const apply = (action, button) => window.SageResume.records({scope,ticket,action}, {
      place:remember('retentionMessage', button), query:el('search').value
    });
    keep.onclick = () => apply('keep', keep);
    clear.onclick = () => ask(clear, who, () => apply('clear', clear));
  }

  window.SageRetain = {captions, footer, storageError, label, reset, cancel, attach, setting};
})();
