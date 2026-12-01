(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TaskBatchWidgets = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function norm(value) { return String(value == null ? '' : value).replace(/\s+/g, '').toLowerCase(); }

  // Name substring, or pinyin / initials prefix: "张小明" ← "小明", "zxm", "zhangx".
  function matchStudent(student, query) {
    var q = norm(query);
    if (!q) return true;
    return norm(student.name).indexOf(q) !== -1 ||
      String(student.initials || '').indexOf(q) === 0 ||
      String(student.pinyin || '').indexOf(q) === 0;
  }

  function filterStudents(students, query, onlyMine) {
    return (students || []).filter(function (student) {
      return (!onlyMine || student.mine) && matchStudent(student, query);
    });
  }

  function el(doc, tag, attrs, children) {
    var node = doc.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      var value = attrs[key];
      if (value === null || value === undefined || value === false) return;
      if (key === 'className') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key === 'value') node.value = value;
      else node.setAttribute(key, value === true ? '' : value);
    });
    (children || []).forEach(function (child) {
      if (child) node.appendChild(typeof child === 'string' ? doc.createTextNode(child) : child);
    });
    return node;
  }

  function options(doc, select, items, selected) {
    select.textContent = '';
    items.forEach(function (item) {
      var option = el(doc, 'option', { value: item.id, text: item.label });
      if (String(item.id) === String(selected)) option.selected = true;
      select.appendChild(option);
    });
  }

  // Search-as-you-type dropdown attached to one input. fetch(query) → items.
  function createCombo(doc, win, config) {
    var input = config.input;
    var list = el(doc, 'div', { className: 'tb-combo-list', role: 'listbox' });
    list.hidden = true;
    doc.body.appendChild(list);
    var items = [], active = -1, sequence = 0, timer = null, pickOnLoad = false;

    function close() { list.hidden = true; active = -1; }
    function place() {
      var rect = input.getBoundingClientRect();
      list.style.left = Math.max(8, Math.min(rect.left, win.innerWidth - 340)) + 'px';
      list.style.top = (rect.bottom + 2) + 'px';
      list.style.minWidth = Math.max(rect.width, 240) + 'px';
    }
    function pick(item) {
      close();
      config.onPick(item);
    }
    function render() {
      list.textContent = '';
      if (!items.length) {
        list.appendChild(el(doc, 'div', { className: 'tb-combo-empty', text: config.emptyText || '没有找到，换个关键词试试' }));
        return;
      }
      items.forEach(function (item, index) {
        var detail = config.detail ? config.detail(item) : '';
        var option = el(doc, 'div', {
          className: 'tb-combo-option' + (index === active ? ' is-active' : '') + (detail ? ' is-muted' : ''),
          role: 'option', 'aria-selected': index === active ? 'true' : 'false',
        }, [el(doc, 'span', { text: config.label(item) }), detail ? el(doc, 'small', { text: detail }) : null]);
        option.addEventListener('mousedown', function (event) { event.preventDefault(); pick(item); });
        list.appendChild(option);
      });
    }
    function open(query) {
      var mine = ++sequence;
      Promise.resolve(config.fetch(query)).then(function (result) {
        if (mine !== sequence || doc.activeElement !== input) return;
        items = result || [];
        active = items.length ? 0 : -1;
        if (pickOnLoad) { pickOnLoad = false; if (items.length) { pick(items[0]); return; } }
        render();
        place();
        list.hidden = false;
      }).catch(function () { close(); });
    }
    input.setAttribute('autocomplete', 'off');
    input.addEventListener('focus', function () { open(input.value); });
    input.addEventListener('input', function () {
      if (config.onType) config.onType(input.value);
      sequence++;  // results for the previous text are stale now
      items = [];
      close();
      win.clearTimeout(timer);
      timer = win.setTimeout(function () { open(input.value); }, config.delay || 200);
    });
    input.addEventListener('blur', function () { win.setTimeout(close, 120); });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' && (list.hidden || !items.length) && input.value.trim()) {
        event.preventDefault();
        pickOnLoad = true;
        win.clearTimeout(timer);
        open(input.value);
        return;
      }
      if (list.hidden || !items.length) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        active = (active + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
        render();
      } else if (event.key === 'Enter' && active >= 0) {
        event.preventDefault();
        pick(items[active]);
      } else if (event.key === 'Escape') { event.preventDefault(); close(); }
    });
    win.addEventListener('scroll', function (event) {
      if (list.hidden || list.contains(event.target)) return;
      var rect = input.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > win.innerHeight) close(); else place();
    }, true);
    return { close: close, destroy: function () { list.remove(); } };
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

  function addDays(iso, amount) {
    var date = new Date(iso + 'T12:00:00Z');
    date.setUTCDate(date.getUTCDate() + amount);
    return date.toISOString().slice(0, 10);
  }

  return {
    norm: norm, matchStudent: matchStudent, filterStudents: filterStudents, el: el, options: options,
    createCombo: createCombo, decodeFile: decodeFile, createRequest: createRequest, addDays: addDays,
  };
});
