(() => {
  const toggle = document.getElementById('show-passwords');
  if (toggle) {
    toggle.parentElement.hidden = false;
    const fields = document.querySelectorAll('form input[type="password"]');
    toggle.addEventListener('change', () => {
      fields.forEach(field => { field.type = toggle.checked ? 'text' : 'password'; });
    });
  }

  const query = document.getElementById('filter');
  if (query) {
    query.hidden = false;
    document.querySelector('label[for="filter"]').hidden = false;
    const rows = Array.from(document.querySelectorAll('.pw-list li'));
    query.addEventListener('input', () => {
      const value = query.value.trim().toLowerCase();
      rows.forEach(row => { row.hidden = !row.textContent.toLowerCase().includes(value); });
      document.getElementById('no-match').hidden = rows.some(row => !row.hidden);
    });
  }

  const temporary = document.getElementById('temporary-password');
  if (temporary) {
    const copy = document.getElementById('copy-password');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      copy.hidden = false;
      copy.addEventListener('click', async () => {
        const info = document.getElementById('copy-result');
        try {
          await navigator.clipboard.writeText(temporary.textContent);
          info.textContent = '已复制，请单独发给学生本人。';
        } catch {
          info.textContent = '请长按或选中密码手动复制。';
        }
      });
    }
    window.addEventListener('pagehide', () => {
      temporary.textContent = '此密码已隐藏';
      copy.hidden = true;
      document.getElementById('copy-result').textContent = '';
    });
  }
})();
