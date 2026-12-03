(function () {
  'use strict';
  const dialog = document.getElementById('collocation-dialog');
  const rows = dialog.querySelector('[data-rows]');
  const message = dialog.querySelector('[data-message]');
  let item, refresh;
  const labels = { missing: '待补充', pending: '待校对', reviewed: '已审核', stale: '原文已变化 · 请重新校对' };
  function render() {
    dialog.querySelector('h2').textContent = item.word + ' · 搭配中文';
    dialog.querySelector('[data-status]').textContent = labels[item.collocations.status] || '待核对';
    rows.replaceChildren();
    item.collocations.items.forEach((pair, index) => {
      const label = document.createElement('label'), en = document.createElement('span');
      const input = document.createElement('input');
      en.textContent = pair.en; en.lang = 'en'; input.value = pair.zh;
      input.maxLength = 160; input.placeholder = '填写这条搭配的中文释义';
      input.dataset.index = index; input.lang = 'zh-CN';
      label.append(en, input); rows.append(label);
    });
    if (!item.collocations.items.length) rows.textContent = '这条词汇尚无英文搭配，请先编辑原内容。';
    message.textContent = '';
  }
  async function action(kind) {
    if (kind === 'clear' && !window.confirm('撤回后学习页仅显示英文搭配，确认撤回中文？')) return;
    const buttons = [...dialog.querySelectorAll('button')];
    buttons.forEach(button => { button.disabled = true; });
    message.textContent = kind === 'generate' ? '正在生成待校对译文…' : '正在保存…';
    const submitted = item;
    try {
      const response = await fetch(`/api/dictation/example/${item.id}/collocations`, {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: kind, source_sha256: item.collocations.source_sha256,
          revision: item.collocations.revision, items: item.collocations.items.map((pair, i) => ({
            en: pair.en, zh: rows.querySelector(`[data-index="${i}"]`).value,
          })),
        }),
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || '保存失败，请重试。');
      if (submitted !== item) return;
      item = data.item; render();
      message.textContent = kind === 'generate' ? '译文已生成。请逐条核对后保存，学生现在还看不到。'
        : kind === 'clear' ? '中文已撤回。' : '中文已审核保存，学习页会使用这版释义。';
      await refresh();
    } catch (error) {
      message.textContent = error.message || '网络异常，输入已保留，请重试。';
    } finally {
      buttons.forEach(button => { button.disabled = false; });
    }
  }
  dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
  dialog.querySelectorAll('[data-action]').forEach(button =>
    button.addEventListener('click', () => action(button.dataset.action)));
  window.CollocationReview = {
    open(value, reload) {
      if (!value || !value.collocations) return;
      item = value; refresh = reload; render(); dialog.showModal();
    },
  };
})();
