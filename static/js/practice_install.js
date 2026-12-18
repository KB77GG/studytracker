// Loaded only on a pilot desk. No service worker, client-side install flag or offline queue.
(() => {
  'use strict';
  const start = '/practice/app/';
  const manifest = start + 'manifest.webmanifest';
  const scoped = location.pathname === start;
  const standalone = matchMedia('(display-mode: standalone), (display-mode: window-controls-overlay)');
  const inWindow = () => standalone.matches || navigator.standalone === true;
  let offer, installed = false, busy = false, outcome = '', render = () => {};

  if (scoped) {
    const early = window.earlyPracticeInstall;
    if (early) {
      removeEventListener('beforeinstallprompt', early);
      removeEventListener('appinstalled', early);
      installed = !!early.installed;
      offer = installed ? null : early.offer;
      delete window.earlyPracticeInstall;
    }
    addEventListener('beforeinstallprompt', event => {
      if (typeof event.prompt !== 'function') return;
      event.preventDefault();
      offer = event;
      outcome = '';
      render();
    });
  }
  addEventListener('appinstalled', () => {
    installed = true;
    offer = null;
    render();
  });

  function instructions() {
    const ua = navigator.userAgent;
    if (/MicroMessenger|\bwv\b/i.test(ua)) return '请用系统浏览器打开学习桌，登录后再查看安装选项。';
    if (!window.isSecureContext) return '此连接不支持安装。请通过安全连接打开学习桌。';
    if (/iPhone|iPad|iPod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) {
      return '在 Safari 中点“分享”，选择“添加到主屏幕”。如有“作为网页 App 打开”，请开启。';
    }
    if (/Android/i.test(ua)) return '打开浏览器菜单，选择“安装应用”或“添加到主屏幕”。若没有此选项，可继续用网页版。';
    if (/Macintosh.*Version\/.*Safari\//.test(ua)) return '在 Safari 的“文件”菜单中选择“添加到程序坞”。若没有此选项，可继续用网页版。';
    return '查看地址栏的安装图标，或在浏览器菜单中找“安装应用”或“将网页安装为应用”。若没有此选项，可继续用网页版。';
  }

  function init() {
    const byId = id => document.getElementById(id);
    const link = byId('installLink'), panel = byId('installPanel');
    const action = byId('installNow'), hint = byId('installHint'), note = byId('connectionNote');
    const content = byId('content');
    if (!link || !note || !content) return;
    let allowed = true, weak = false, checking = false, sequence = 0, recovery;
    let unreachable = !navigator.onLine, delayed = false;
    render = () => {
      const done = inWindow() || installed;
      link.hidden = !allowed || done || outcome === 'accepted';
      if (!panel) return;
      action.disabled = checking;
      action.hidden = done || !allowed || weak || busy || !offer;
      hint.textContent = done ? '已安装。下次可以从设备图标打开学习桌。'
        : weak ? '连接不稳定，请在网络恢复后再试。'
        : busy ? '请在浏览器中确认或取消。'
        : outcome === 'accepted' ? '已确认安装请求，请在设备上查看安装结果。'
        : offer ? '点“安装”，再在浏览器中确认。'
        : (outcome === 'dismissed' ? '已取消，本次可继续用网页版。' : '') + instructions();
    };
    // A manifest probe cannot certify that the task list has loaded.
    function showConnection() {
      const pending = content.getAttribute('aria-busy') === 'true';
      const failed = pending && !!content.querySelector('button');
      const bad = unreachable || failed || (pending && (delayed || weak));
      note.toggleAttribute('data-weak', bad);
      if (bad) {
        clearTimeout(recovery);
        note.textContent = failed ? '未能加载练习记录，请检查网络后点“重试”。'
          : pending ? '练习记录仍在加载，请保持页面打开。'
          : '连接不稳定，请先保持页面打开。联网后再进入练习或核对提交结果。';
      } else if (weak) {
        note.textContent = '连接已恢复。';
        recovery = setTimeout(() => { note.textContent = ''; }, 6000);
      }
      weak = bad;
      render();
    }
    function connection(bad) {
      checking = false;
      unreachable = bad;
      showConnection();
    }
    async function check() {
      const id = ++sequence;
      checking = true;
      render();
      if (!navigator.onLine) return connection(true);
      const slow = setTimeout(() => { if (id === sequence) connection(true); }, 4000);
      try {
        const response = await fetch(manifest, {
          method: 'HEAD', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
          headers: {'X-Practice-Owner': window.PracticeAccount.owner}
        });
        if (id !== sequence || window.PracticeAccount.stale) return;
        if ([401, 403, 404, 409].includes(response.status)) {
          allowed = false;
          offer = null;
          render();
          if (panel?.open) closePanel();
          // 409 means the new account is still a pilot. Re-enter through its own guard.
          if (scoped) {
            const original = response.status === 403 || response.status === 404;
            if (window.PracticeAccount.leaveDesk) window.PracticeAccount.leaveDesk(original);
            else location.replace(original ? '/practice' : start);
          }
          return;
        }
        connection(!response.ok || !response.headers.get('Content-Type')?.includes('application/manifest+json'));
      } catch {
        if (id === sequence) connection(true);
      } finally {
        clearTimeout(slow);
      }
    }

    function closePanel() {
      if (panel.close) panel.close();
      else {
        panel.removeAttribute('open');
        panel.hidden = true;
      }
    }
    if (panel) {
      const open = () => {
        if (link.hidden || panel.open) return;
        panel.hidden = false;
        if (panel.showModal) panel.showModal();
        else panel.setAttribute('open', '');
        check();
      };
      link.addEventListener('click', event => { event.preventDefault(); open(); });
      byId('installClose').onclick = closePanel;
      panel.addEventListener('close', () => {
        if (!panel.open) {
          panel.hidden = true;
          if (!link.hidden) link.focus();
        }
      });
      action.onclick = async () => {
        if (!offer || busy || checking || action.hidden || window.PracticeAccount.stale) return;
        const event = offer;
        offer = null; // Each event can be consumed exactly once, including cancellation.
        busy = true;
        render();
        try {
          const result = await event.prompt();
          outcome = (result || await event.userChoice)?.outcome || '';
        } catch {
          outcome = '';
        } finally {
          busy = false;
          render();
        }
      };
      if (location.hash === '#install') {
        history.replaceState(null, '', start);
        render();
        open();
      }
    }
    render();
    if (navigator.getInstalledRelatedApps) {
      navigator.getInstalledRelatedApps().then(apps => {
        if (apps.some(app => app.platform === 'webapp' && app.url === location.origin + manifest)) {
          installed = true;
          render();
        }
      }).catch(() => {});
    }
    standalone.addEventListener?.('change', render);
    addEventListener('offline', check);
    addEventListener('online', check);
    addEventListener('pageshow', event => { if (event.persisted) check(); });
    addEventListener('focus', check);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
    content.addEventListener('desk-unavailable', showConnection);
    content.addEventListener('desk-ready', showConnection);
    showConnection(); // May already be complete or failed when this async script arrives.
    setTimeout(() => {
      if (content.getAttribute('aria-busy') !== 'true') return;
      delayed = true;
      showConnection();
    }, 4000);
    if (scoped) setInterval(() => { if (!document.hidden) check(); }, 60000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true});
  else init();
})();
