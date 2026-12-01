(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else {
    root.TaskBatchClient = api;
    if (root.document) root.document.addEventListener('DOMContentLoaded', function () { api.mount(root.document, root); });
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var API = '/api/task-batch';
  var COLUMNS = ['student', 'date', 'kind', 'content', 'minutes', 'note', 'mode'];
  var HEADER = ['学生', '日期', '类型', '内容', '分钟', '备注', '方式'];
  var ROW_LABELS = { ok: '可布置', choose: '需选择', error: '有问题', done: '本批已布置' };
  var RESULT_LABELS = { published: '已布置', failed: '未布置', done: '之前已布置' };

  function statusLabel(status) { return ROW_LABELS[status] || RESULT_LABELS[status] || status; }

  function isProblem(row) { return row.status === 'error' || row.status === 'choose'; }

  function visibleRows(rows, onlyProblems) {
    return onlyProblems ? rows.filter(isProblem) : rows.slice();
  }

  function commitHint(summary) {
    var skipped = summary.error + summary.choose;
    var parts = [];
    if (summary.ok) {
      var range = summary.first_date === summary.last_date ? summary.first_date : summary.first_date + ' 至 ' + summary.last_date;
      parts.push('将布置 ' + summary.ok + ' 条任务（' + summary.students + ' 名学生，' + range + '）。');
    } else parts.push('没有可以布置的行。');
    if (skipped) parts.push(skipped + ' 行有问题或待选择，不会布置；改好后重新检查即可。');
    if (summary.done) parts.push(summary.done + ' 行本批已经布置过，不会重复。');
    return parts.join('');
  }

  function confirmText(summary) {
    return '确认布置 ' + summary.ok + ' 条任务给 ' + summary.students + ' 名学生？\n确认后立即写入学生任务列表，以后日期的任务到当天才能开始。';
  }

  function tsvCell(value) { return String(value == null ? '' : value).replace(/[\t\r\n]+/g, ' ').trim(); }

  function failedText(results) {
    var failed = (results || []).filter(function (row) { return row.status === 'failed' || row.status === 'error' || row.status === 'choose'; });
    if (!failed.length) return '';
    var lines = [HEADER.join('\t')];
    failed.forEach(function (row) {
      lines.push(COLUMNS.map(function (key) { return tsvCell((row.cells || {})[key]); }).join('\t'));
    });
    return lines.join('\n');
  }

  function decodeFile(buffer) {
    var bytes = new Uint8Array(buffer);
    try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes).replace(/^﻿/, ''); } catch (error) { return new TextDecoder('gbk').decode(bytes); }
  }

  function createRequest(fetcher, csrf) {
    return async function (path, body) {
      var init = { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: { Accept: 'application/json' } };
      if (body) {
        init.headers['Content-Type'] = 'application/json';
        init.headers['X-CSRF-Token'] = csrf();
        init.body = JSON.stringify(body);
      }
      var response;
      try { response = await fetcher(path, init); } catch (error) { throw new Error('网络连接失败，请检查网络后重试。'); }
      var data;
      try { data = await response.json(); } catch (error) { throw new Error('登录状态可能已过期，请刷新页面或重新登录。'); }
      if (!response.ok || data.ok === false) {
        var failure = new Error(data.message || data.error || '操作失败，请重试。');
        failure.status = response.status;
        failure.code = data.error;
        failure.data = data;
        throw failure;
      }
      return data;
    };
  }

  function el(doc, tag, attrs, children) {
    var node = doc.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      if (key === 'className') node.className = attrs[key];
      else if (key === 'text') node.textContent = attrs[key];
      else node.setAttribute(key, attrs[key]);
    });
    (children || []).forEach(function (child) { if (child) node.appendChild(typeof child === 'string' ? doc.createTextNode(child) : child); });
    return node;
  }

  function messageList(doc, messages) {
    if (!messages || !messages.length) return null;
    return el(doc, 'ul', { className: 'tb-messages' }, messages.map(function (text) { return el(doc, 'li', { text: text }); }));
  }

  function mount(doc, win) {
    var $ = function (id) { return doc.getElementById(id); };
    var state = { csrf: '', requestKey: '', choices: {}, preview: null, sentText: null, busy: false, results: null };
    var request = createRequest(win.fetch.bind(win), function () { return state.csrf; });
    var text = $('batchText'), defaultDate = $('batchDefaultDate');

    function notify(message, isError) {
      var box = $('batchMessage');
      box.hidden = !message;
      box.textContent = message || '';
      box.classList.toggle('is-error', Boolean(isError));
    }
    function payload() {
      return { text: text.value, default_date: defaultDate.value, choices: state.choices, request_key: state.requestKey };
    }
    function stale() { return Boolean(state.preview) && (text.value !== state.sentText.text || defaultDate.value !== state.sentText.date); }
    function syncButtons() {
      var summary = state.preview && state.preview.summary;
      $('batchCheck').disabled = state.busy || !text.value.trim() || !state.requestKey;
      $('batchStale').hidden = !stale();
      var commit = $('batchCommit');
      commit.disabled = state.busy || !summary || !summary.ok || stale() || Boolean(state.results);
      commit.textContent = summary && summary.ok ? '布置 ' + summary.ok + ' 条' : '布置';
    }
    async function bootstrap() {
      var data = await request(API + '/bootstrap');
      state.csrf = data.csrf_token;
      state.requestKey = data.request_key;
      defaultDate.min = data.today;
      if (!defaultDate.value) {
        var tomorrow = new Date(data.today + 'T12:00:00Z');
        tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
        defaultDate.value = tomorrow.toISOString().slice(0, 10);
      }
    }

    function candidateSelect(row) {
      var select = el(doc, 'select', { className: 'tb-choice', 'aria-label': '第' + row.row_no + '行选择内容' }, [el(doc, 'option', { value: '', text: '请选择具体内容…' })]);
      row.candidates.forEach(function (item) { select.appendChild(el(doc, 'option', { value: item.id, text: item.label })); });
      select.addEventListener('change', function () {
        if (!select.value) return;
        state.choices[String(row.row_no)] = { content: row.cells.content, id: select.value };
        check();
      });
      return select;
    }
    function contentCell(row) {
      var cell = el(doc, 'td', { className: 'tb-content' });
      if (row.status === 'choose') cell.appendChild(candidateSelect(row));
      else cell.appendChild(el(doc, 'strong', { text: row.title || row.cells.content || '—' }));
      if (row.cells.content && row.cells.content !== row.title) cell.appendChild(el(doc, 'small', { text: '表格写的：' + row.cells.content }));
      if (row.chosen_id) {
        var undo = el(doc, 'button', { className: 'tp-text-button', type: 'button', text: '重新选择' });
        undo.addEventListener('click', function () { delete state.choices[String(row.row_no)]; check(); });
        cell.appendChild(undo);
      }
      return cell;
    }
    function renderPreview() {
      var preview = state.preview, summary = preview.summary;
      $('batchPreview').hidden = false;
      $('batchSummaryText').textContent = '共 ' + summary.total + ' 行';
      var chips = $('batchChips');
      chips.textContent = '';
      ['ok', 'choose', 'error', 'done'].forEach(function (key) {
        if (summary[key]) chips.appendChild(el(doc, 'span', { className: 'tb-chip tb-chip-' + key, text: statusLabel(key) + ' ' + summary[key] }));
      });
      var body = $('batchRows');
      body.textContent = '';
      visibleRows(preview.rows, $('batchOnlyProblems').checked).forEach(function (row) {
        body.appendChild(el(doc, 'tr', { className: 'tb-row tb-row-' + row.status }, [
          el(doc, 'td', { text: String(row.row_no) }),
          el(doc, 'td', { text: row.student_name || row.cells.student || '—' }),
          el(doc, 'td', { text: row.date || row.cells.date || '—' }),
          el(doc, 'td', { text: row.kind_label || row.cells.kind || '—' }),
          contentCell(row),
          el(doc, 'td', { text: row.cells.minutes || '20' }),
          el(doc, 'td', {}, [el(doc, 'span', { className: 'tp-status tb-status-' + row.status, text: statusLabel(row.status) }), messageList(doc, row.status === 'ok' ? [] : row.messages)]),
        ]));
      });
      $('batchCommitHint').textContent = commitHint(summary);
      syncButtons();
    }
    function renderResults(data) {
      state.results = data;
      var summary = data.summary;
      $('batchResult').hidden = false;
      $('batchResultText').textContent = '已布置 ' + summary.published + ' 条' + (summary.failed ? '，未布置 ' + summary.failed + ' 条' : '') + (summary.done ? '，之前已布置 ' + summary.done + ' 条' : '') + (summary.skipped ? '，检查未通过跳过 ' + summary.skipped + ' 行' : '') + '。';
      var body = $('batchResultRows');
      body.textContent = '';
      data.results.forEach(function (row) {
        body.appendChild(el(doc, 'tr', { className: 'tb-row tb-result-' + row.status }, [
          el(doc, 'td', { text: String(row.row_no) }), el(doc, 'td', { text: row.student_name || '—' }),
          el(doc, 'td', { text: row.date || '—' }), el(doc, 'td', { text: row.title || '—' }),
          el(doc, 'td', {}, [el(doc, 'span', { className: 'tp-status tb-status-' + row.status, text: statusLabel(row.status) }), row.status === 'failed' ? messageList(doc, [row.message]) : null]),
        ]));
      });
      var leftovers = data.results.concat((state.preview.rows || []).filter(isProblem));
      $('batchCopyFailed').hidden = !failedText(leftovers);
      $('batchResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
      syncButtons();
    }

    async function check() {
      if (state.busy) return;
      state.busy = true;
      syncButtons();
      notify('');
      try {
        var body = payload();
        var data = await request(API + '/preview', body);
        state.preview = data.preview;
        state.sentText = { text: body.text, date: body.default_date };
        state.results = null;
        $('batchResult').hidden = true;
        renderPreview();
      } catch (error) {
        notify(error.message, true);
      } finally {
        state.busy = false;
        syncButtons();
      }
    }
    async function commit() {
      var summary = state.preview && state.preview.summary;
      if (state.busy || !summary || !summary.ok || stale()) return;
      if (!win.confirm(confirmText(summary))) return;
      state.busy = true;
      syncButtons();
      notify('正在布置，请不要关闭页面…');
      try {
        var body = Object.assign(payload(), { preview_hash: state.preview.preview_hash });
        var data = await request(API + '/commit', body);
        notify('布置完成。');
        renderResults(data);
      } catch (error) {
        if (error.code === 'preview_changed' && error.data && error.data.preview) {
          state.preview = error.data.preview;
          renderPreview();
        }
        notify(error.message, true);
      } finally {
        state.busy = false;
        syncButtons();
      }
    }
    async function copyFailed() {
      var value = failedText(state.results.results.concat(state.preview.rows.filter(isProblem)));
      try { await win.navigator.clipboard.writeText(value); notify('已复制未布置的行，改好后粘贴回上面重新检查。'); } catch (error) {
        text.value = value;
        notify('无法写入剪贴板，已把未布置的行放回上面的表格框。');
        syncButtons();
      }
    }
    async function startNew() {
      state.choices = {};
      state.preview = null;
      state.results = null;
      text.value = '';
      $('batchPreview').hidden = true;
      $('batchResult').hidden = true;
      notify('');
      try { await bootstrap(); } catch (error) { notify(error.message, true); }
      syncButtons();
    }

    text.addEventListener('input', syncButtons);
    defaultDate.addEventListener('change', syncButtons);
    $('batchCheck').addEventListener('click', check);
    $('batchCommit').addEventListener('click', commit);
    $('batchClear').addEventListener('click', startNew);
    $('batchOnlyProblems').addEventListener('change', function () { if (state.preview) renderPreview(); });
    $('batchCopyFailed').addEventListener('click', copyFailed);
    $('batchNew').addEventListener('click', startNew);
    $('batchFile').addEventListener('change', function (event) {
      var file = event.target.files && event.target.files[0];
      if (!file) return;
      file.arrayBuffer().then(function (buffer) { text.value = decodeFile(buffer); syncButtons(); })
        .catch(function () { notify('文件读取失败，请直接复制粘贴表格内容。', true); });
    });
    bootstrap().then(syncButtons).catch(function (error) { notify(error.message, true); });
  }

  return {
    statusLabel: statusLabel, visibleRows: visibleRows, commitHint: commitHint, confirmText: confirmText,
    failedText: failedText, decodeFile: decodeFile, createRequest: createRequest, mount: mount,
  };
});
