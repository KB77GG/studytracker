/*
 * Mini-program QR login on the pilot login page (/login?next=/practice&entry=qr) and on the
 * entrance of the desktop app.
 *
 * The server decides everything: this script only draws the code it is given, polls the
 * read-only status every 2 s (paused while the page is hidden, backing off on errors,
 * stopping at a final state or the deadline) and asks the server to finish once the phone
 * has confirmed. The code and the browser proof never touch the URL or local storage.
 */
(function (root) {
  'use strict';

  var API = '/api/practice/qr-login';
  var POLL_MS = 2000;
  var MAX_BACKOFF_MS = 15000;
  var FINAL = { cancelled: 1, expired: 1, used: 1, replaced: 1, disabled: 1 };
  var MESSAGES = {
    waiting: '等待扫码…',
    scanned: '已扫码，请在手机上点“确认登录”',
    confirmed: '已确认，正在登录…',
    cancelled: '已在手机上取消。需要的话请刷新二维码重新扫码。',
    revoked: '二维码已失效，请刷新二维码重新扫码。',
    expired: '二维码已过期，请刷新二维码。',
    used: '这个二维码已经用过了，请刷新二维码。',
    replaced: '二维码已在其他标签页刷新，请使用最新的页面，或在这里刷新。',
    disabled: '扫码登录已关闭，请改用账号密码登录。'
  };

  function nextDelay(previous, failed) {
    if (!failed) return POLL_MS;
    return Math.min(Math.max(previous || POLL_MS, POLL_MS) * 2, MAX_BACKOFF_MS);
  }

  function modulesPath(rows) {
    var parts = [];
    rows.forEach(function (row, y) {
      for (var x = 0; x < row.length; x += 1) {
        if (row.charAt(x) === '1') parts.push('M' + x + ' ' + y + 'h1v1h-1z');
      }
    });
    return parts.join('');
  }

  // A cancelled request names who ended it. Only the phone's own cancel says so; a restart,
  // a switch-off or a missing reason reads as a code that is no longer valid.
  function message(state, endedBy) {
    if (state === 'cancelled' && endedBy !== 'phone') return MESSAGES.revoked;
    return MESSAGES[state];
  }

  function localTarget(value, fallback) {
    var text = String(value || '');
    return /^\/(?!\/)[^\\\s]*$/.test(text) ? text : fallback;
  }

  var api = {
    nextDelay: nextDelay,
    modulesPath: modulesPath,
    localTarget: localTarget,
    message: message,
    MESSAGES: MESSAGES
  };
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
    return;
  }

  var doc = root.document;
  var box = doc.getElementById('qrLogin');
  if (!box || typeof root.fetch !== 'function') return;
  var toggle = doc.getElementById('qrLoginToggle');
  var panel = doc.getElementById('qrLoginPanel');
  var code = doc.getElementById('qrLoginCode');
  var shortCode = doc.getElementById('qrLoginShort');
  var timer = doc.getElementById('qrLoginTimer');
  var status = doc.getElementById('qrLoginStatus');
  var form = doc.querySelector('.auth-entry__form');
  var csrf = box.getAttribute('data-csrf') || '';
  var next = box.getAttribute('data-next') || '/practice';
  var logout = box.getAttribute('data-logout') || '/logout';
  var ticket = null;
  var deadline = 0;
  var delay = POLL_MS;
  var pollHandle = null;
  var clockHandle = null;
  var finishing = false;
  var active = false;

  function say(text, isError, link) {
    status.textContent = text || '';
    status.classList.toggle('is-error', !!isError);
    if (link) {
      var a = doc.createElement('a');
      a.href = link.href;
      a.textContent = link.text;
      status.appendChild(doc.createTextNode(' '));
      status.appendChild(a);
    }
  }

  function stopTimers() {
    root.clearTimeout(pollHandle);
    root.clearInterval(clockHandle);
    pollHandle = null;
    clockHandle = null;
  }

  function stale() {
    code.classList.add('is-stale');
    timer.textContent = '';
  }

  function draw(rows) {
    var ns = 'http://www.w3.org/2000/svg';
    var size = rows.length + 8;
    var svg = doc.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '-4 -4 ' + size + ' ' + size);
    svg.setAttribute('shape-rendering', 'crispEdges');
    svg.setAttribute('aria-hidden', 'true');
    var bg = doc.createElementNS(ns, 'rect');
    bg.setAttribute('x', '-4');
    bg.setAttribute('y', '-4');
    bg.setAttribute('width', String(size));
    bg.setAttribute('height', String(size));
    bg.setAttribute('fill', '#fff');
    var dark = doc.createElementNS(ns, 'path');
    dark.setAttribute('d', modulesPath(rows));
    dark.setAttribute('fill', '#142d39');
    svg.appendChild(bg);
    svg.appendChild(dark);
    code.textContent = '';
    code.appendChild(svg);
    code.classList.remove('is-stale');
  }

  function tick() {
    var left = Math.max(0, Math.round((deadline - Date.now()) / 1000));
    timer.textContent = left > 0 ? '剩余 ' + left + ' 秒' : '';
    if (left <= 0) {
      stopTimers();
      stale();
      say(MESSAGES.expired, true);
    }
  }

  function send(path, body) {
    return root.fetch(API + path, {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        data.httpStatus = response.status;
        return data;
      });
    });
  }

  function busyLink(error) {
    if (error === 'signed_in' || error === 'classroom' || error === 'exam') {
      return { href: logout, text: '退出当前会话' };
    }
    return null;
  }

  // The desktop app takes no sign-in for now: its entrance says why and what to do instead.
  function shut(reason) {
    if (reason !== 'desktop_paused' && reason !== 'client_upgrade_required') return false;
    stopTimers();
    root.location.assign(next);
    return true;
  }

  function schedule(ms) {
    root.clearTimeout(pollHandle);
    if (!active || doc.hidden) return;
    pollHandle = root.setTimeout(poll, ms);
  }

  function show(state, endedBy) {
    if (state === 'waiting' || state === 'scanned') say(MESSAGES[state]);
    if (FINAL[state]) {
      stopTimers();
      stale();
      say(message(state, endedBy), state !== 'disabled' && state !== 'cancelled');
    }
  }

  function poll() {
    if (!active || finishing || !ticket) return;
    if (root.navigator && root.navigator.onLine === false) {
      say('网络已断开，恢复后会继续等待。', true);
      delay = nextDelay(delay, true);
      schedule(delay);
      return;
    }
    root.fetch(API + '/status?ticket=' + encodeURIComponent(ticket), {
      credentials: 'same-origin',
      cache: 'no-store'
    }).then(function (response) {
      if (response.status === 404) return { state: 'disabled' };
      if (!response.ok) throw new Error('status ' + response.status);
      return response.json();
    }).then(function (data) {
      if (shut(data.state)) return;
      delay = nextDelay(delay, false);
      if (data.state === 'confirmed') return finish();
      if (data.signed_in && FINAL[data.state]) {
        // Typically back from the practice page after signing in here.
        stopTimers();
        stale();
        say('这台电脑已登录。', false, { href: localTarget(next, '/practice'), text: '进入练习' });
        return;
      }
      show(data.state, data.ended_by);
      if (!FINAL[data.state]) schedule(delay);
    }).catch(function () {
      delay = nextDelay(delay, true);
      say('网络不稳定，正在重试…', true);
      schedule(delay);
    });
  }

  function finish() {
    if (finishing) return;
    finishing = true;
    stopTimers();
    say(MESSAGES.confirmed);
    send('/consume', { ticket: ticket }).then(function (data) {
      if (data.ok) {
        say('登录成功，正在进入…');
        root.location.assign(localTarget(data.redirect, '/practice'));
        return;
      }
      if (shut(data.error)) return;
      finishing = false;
      stale();
      say(data.message || '登录未完成，请刷新二维码重新扫码。', true, busyLink(data.error));
    }).catch(function () {
      // The answer was lost: the server may already have signed this browser in.
      root.fetch(API + '/status?ticket=' + encodeURIComponent(ticket), {
        credentials: 'same-origin',
        cache: 'no-store'
      }).then(function (response) { return response.json(); }).then(function (data) {
        if (data.signed_in) {
          root.location.assign(localTarget(next, '/practice'));
          return;
        }
        throw new Error('not signed in');
      }).catch(function () {
        finishing = false;
        stale();
        say('登录没有完成，请检查网络后刷新二维码重新扫码。', true);
      });
    });
  }

  function create() {
    stopTimers();
    finishing = false;
    ticket = null;
    delay = POLL_MS;
    stale();
    shortCode.textContent = '----';
    say('正在生成二维码…');
    send('/create', { next: next }).then(function (data) {
      if (!data.ok) {
        if (shut(data.error)) return;
        say(data.message || '暂时无法生成二维码，请改用账号密码登录。', true, busyLink(data.error));
        return;
      }
      ticket = data.ticket;
      next = localTarget(data.next, next);
      draw(data.qr || []);
      shortCode.textContent = data.short_code || '----';
      deadline = Date.now() + (data.expires_in || 0) * 1000;
      tick();
      clockHandle = root.setInterval(tick, 1000);
      say(MESSAGES.waiting);
      schedule(POLL_MS);
    }).catch(function () {
      say('网络连接中断，请检查网络后点“刷新二维码”。', true);
    });
  }

  function open() {
    active = true;
    panel.hidden = false;
    if (form) form.hidden = true;
    toggle.setAttribute('aria-expanded', 'true');
    toggle.hidden = true;
    create();
  }

  function close() {
    var held = ticket;
    active = false;
    stopTimers();
    ticket = null;
    panel.hidden = true;
    if (form) form.hidden = false;
    toggle.hidden = false;
    toggle.setAttribute('aria-expanded', 'false');
    say('');
    if (held) send('/browser/cancel', { ticket: held }).catch(function () {});
  }

  box.hidden = false;
  toggle.addEventListener('click', open);
  doc.getElementById('qrLoginRefresh').addEventListener('click', create);
  doc.getElementById('qrLoginBack').addEventListener('click', close);
  doc.addEventListener('visibilitychange', function () {
    if (doc.hidden) root.clearTimeout(pollHandle);
    else schedule(0);
  });
  root.addEventListener('online', function () { schedule(0); });
  root.addEventListener('offline', function () { say('网络已断开，恢复后会继续等待。', true); });
  root.addEventListener('pageshow', function (event) {
    // Back/forward cache: the old code may have expired while the page was away.
    if (event.persisted && active && ticket) {
      finishing = false;
      poll();
    }
  });
})(typeof window !== 'undefined' ? window : globalThis);
