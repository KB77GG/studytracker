// Review the current paper only. The separate Reading Study task writes its own progress.
(() => {
  'use strict';

  const list = value => Array.isArray(value) ? value : [];
  const text = value => typeof value === 'string' ? value.trim() : '';
  const compact = value => text(value).replace(/\s+/g, ' ');
  // Preserve offsets and case. Typographic quote variants are common across editions.
  const fold = value => value.replace(/[‘’`]/g, "'").replace(/[“”]/g, '"');
  const table = typeof module === 'object' && module.exports ? require('./practice_table.js') : window.PracticeTable;
  const plain = value => table?.plainText(text(value)) || compact(value);

  function questionText(q, group) {
    if (text(q.title)) return plain(q.title);
    const blank = '$' + q.id + '$';
    const lines = text(group?.collect).split(/\n|<br\s*\/?>/i);
    for (const row of list(group?.table?.content)) {
      lines.push(list(row).map(cell => text(cell?.text || cell)).join(' · '));
    }
    const line = lines.find(line => line.includes(blank));
    if (line) return plain(line).replace(/\$[^$\s]+\$/g, match => match === blank ? '【　】' : '____');
    return plain(group?.question_title || group?.title || group?.desc);
  }

  function sentenceRows(source, segmenter) {
    const chunks = segmenter ? Array.from(segmenter.segment(source), part => part.segment)
      : source.replace(/([.!?]["’”')\]]*)\s+(?=[A-Z“"‘'])/g, '$1\n').split('\n');
    const rows = [];
    let cursor = 0;
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line) continue;
      const start = source.indexOf(line, cursor);
      cursor = start + line.length;
      const last = rows.at(-1);
      if (last && /\b(?:Mr|Mrs|Ms|Dr|Prof|St|e\.g|i\.e|U\.S|U\.K)\.$/.test(last.line)) {
        last.line = source.slice(last.start, cursor);
      } else rows.push({line, start, refs: []});
    }
    return rows;
  }

  // Ignore spacing around punctuation and normalize curly quotes and dashes.
  // Preserve every letter, digit and punctuation mark, including decimal points.
  function comparable(line) {
    const source = fold(line).replace(/[‐‑–—]/g, '-');
    const offsets = [];
    const value = source.replace(/./g, (ch, i) => {
      if (ch === ' ' && !/\d/.test(source[i - 1] + source[i + 1]) && /[.,:;!?()"'\-]/.test(source[i - 1] + source[i + 1])) return '';
      offsets.push(i);
      return ch;
    });
    return {value, offsets};
  }

  // Old annotations have inconsistent paragraph identifiers. Require a unique
  // occurrence in this passage and return offsets into the student's own text.
  function locate(paragraphs, quote) {
    const {value: needle} = comparable(quote);
    if (!/[\p{L}\p{N}]/u.test(needle)) return null;
    let match;
    for (const p of paragraphs) {
      const {value: source, offsets} = comparable(p.source);
      for (let i = source.indexOf(needle); i >= 0; i = source.indexOf(needle, i + 1)) {
        const end = i + needle.length;
        if ((/\w/.test(source[i - 1] || '') && /^\w/.test(needle)) ||
            (/\w/.test(source[end] || '') && /\w$/.test(needle))) continue;
        if (match) return null;
        match = {p, start: offsets[i], end: offsets[end - 1] + 1};
      }
    }
    return match;
  }

  function references(q) {
    const raw = q.central_sentences;
    const values = Array.isArray(raw) ? raw :
      list(raw?.central_sentences).length ? raw.central_sentences : list(raw?.sentences);
    const refs = new Map();
    for (const item of values) {
      const quote = compact(item?.sentence || item);
      if (!quote) continue;
      const translation = text(item?.translation);
      const previous = refs.get(quote);
      if (!previous) refs.set(quote, {quote, translation});
      else if (translation && translation !== previous.translation) previous.translation = '';
    }
    return [...refs.values()];
  }

  function buildReading(q, passage) {
    const segmenter = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter('en', {granularity: 'sentence'}) : null;
    const paragraphs = list(passage?.content?.paragraphs).map((para, index) => {
      const source = compact(para?.text);
      const label = text(para?.label);
      const name = label === 'pre-A' ? '引言' : label ? label + ' 段' : '第 ' + (index + 1) + ' 段';
      const rows = sentenceRows(source, segmenter);
      rows.forEach((row, i) => { row.location = name + ' · 第 ' + (i + 1) + ' 句'; });
      return {name, source, rows};
    }).filter(p => p.rows.length);
    const rows = paragraphs.flatMap(p => p.rows);
    const evidence = [];
    for (const ref of references(q)) {
      const found = locate(paragraphs, ref.quote);
      if (!found) continue;
      const {p, start, end} = found;
      for (const row of p.rows) {
        if (row.start >= end || row.start + row.line.length <= start) continue;
        if (!row.refs.length) evidence.push(rows.indexOf(row));
        row.refs.push({quote: p.source.slice(start, end), translation: ref.translation});
      }
    }
    return {paragraphs, rows, evidence};
  }

  function substitutions(q, row) {
    const pairs = new Set();
    for (const entry of list(q.locating_words)) {
      const cue = compact(entry?.locating_word);
      for (const pair of list(entry?.syn_ary)) {
        const phrase = compact(pair?.synonym);
        if (!cue || !phrase || cue === phrase || !locate([{source: row.line}], phrase)) continue;
        const targets = list(pair.target_sen);
        if (!targets.length && !row.refs?.length) continue;
        if (targets.length && !targets.some(item => {
          const sentence = compact(item?.target_sen);
          return sentence && fold(row.line).includes(fold(sentence));
        })) continue;
        pairs.add(cue + ' → ' + phrase);
      }
    }
    return [...pairs];
  }

  function element(tag, label, className) {
    const node = document.createElement(tag);
    node.textContent = label;
    if (className) node.className = className;
    return node;
  }

  function renderReference(box, current, q, result) {
    box.replaceChildren();
    const section = (title, body) => box.append(element('h4', title), element('p', body));
    for (const ref of current.refs) {
      if (fold(ref.quote) !== fold(current.line)) section('本题定位片段', ref.quote);
      if (ref.translation) section(fold(ref.quote) === fold(current.line) ? '参考译文' : '片段译文', ref.translation);
    }
    if (!current.refs.some(ref => ref.translation)) {
      box.append(element('p', '本句暂无译文。试着找出主语和谓语，再结合前后句核对句意。', 'sr-muted'));
    }
    const pairs = substitutions(q, current);
    if (pairs.length) section('题干与原文的对应表达', pairs.join('\n'));
    const answer = result?.answer || q.answer;
    if (answer) section('本题答案', String(answer));
    section('本题解析', text(q.analysis) || text(q.explanation) || text(q.central_sentences?.analysis) || '暂无解析');
  }

  function createDialog(q, group, passage, reading) {
    const dialog = document.createElement('dialog');
    dialog.id = 'spReadDialog';
    dialog.setAttribute('aria-labelledby', 'spReadHeading');
    dialog.innerHTML = `
      <div class="sr-head">
        <h2 id="spReadHeading"></h2>
        <button type="button" id="spReadToggle" aria-controls="spReadContext" aria-expanded="false">上下文</button>
        <button type="button" id="spReadClose" autofocus>返回原题</button>
      </div>
      <div class="sr-body">
        <aside id="spReadContext" aria-label="上下文">
          <h3></h3><p class="sr-muted">选择原文中的任意一句开始精读</p>
        </aside>
        <div class="sr-practice">
          <div class="sr-nav">
            <button type="button" id="spReadPrev">上一句</button>
            <span id="spReadCounter" aria-live="polite"></span>
            <button type="button" id="spReadNext">下一句</button>
          </div>
          <div class="sr-scroll">
            <div id="spReadPrompt"></div>
            <div class="sr-anchor"><span id="spReadLocation"></span><button type="button" id="spReadEvidence"></button></div>
            <p id="spReadSentence" lang="en"></p>
            <label for="spReadDraft">我的理解</label>
            <textarea id="spReadDraft" rows="3" autocomplete="off" spellcheck="false" maxlength="2000"
              placeholder="试译这句话，或写下你认为它与题干有关的地方。"></textarea>
            <div class="sr-controls"><span class="sr-muted">仅本次精读可见，关闭即清除</span>
              <button type="button" id="spReadCheck" aria-expanded="false" aria-controls="spReadReference">核对理解</button>
            </div>
            <div id="spReadReference" hidden></div>
          </div>
        </div>
      </div>`;
    dialog.querySelector('h2').textContent = '精读原文 · 第 ' + q.number + ' 题';
    dialog.querySelector('h3').textContent = text(passage.content?.title) || text(passage.title) || '阅读原文';
    const prompt = dialog.querySelector('#spReadPrompt');
    prompt.textContent = questionText(q, group);
    prompt.hidden = !prompt.textContent;
    const article = dialog.querySelector('#spReadContext');
    for (const p of reading.paragraphs) {
      article.append(element('h4', p.name));
      for (const row of p.rows) {
        const button = element('button', row.line);
        button.type = 'button';
        button.lang = 'en';
        if (row.refs.length) button.prepend(element('span', '定位句'));
        article.append(button);
      }
    }
    return dialog;
  }

  function bindDialog(dialog, reading, q, result, addWords) {
    const {rows, evidence} = reading;
    const $ = selector => dialog.querySelector(selector);
    const choices = [...dialog.querySelectorAll('#spReadContext button')];
    const toggle = $('#spReadToggle'), anchor = $('#spReadEvidence'), scroll = $('.sr-scroll');
    const check = $('#spReadCheck'), reference = $('#spReadReference'), draft = $('#spReadDraft');
    const notes = new Map();
    let index = evidence[0] ?? 0;
    function context(show) {
      dialog.classList.toggle('sr-context', show);
      toggle.setAttribute('aria-expanded', String(show));
      toggle.textContent = show ? '回到精读' : '上下文';
      choices[index].scrollIntoView({block: 'center', behavior: 'instant'});
    }
    function reveal(show) {
      check.textContent = show ? '收起对照' : '核对理解';
      check.setAttribute('aria-expanded', String(show));
      reference.hidden = !show;
      if (show) {
        renderReference(reference, rows[index], q, result);
        addWords?.(reference, rows[index].line);
        if (document.body.hasAttribute('data-desktop-reading')) {
          const sentence = $('#spReadSentence').getBoundingClientRect();
          const translation = reference.querySelector('p')?.getBoundingClientRect();
          if (translation && translation.bottom - sentence.top <= scroll.clientHeight - 16) {
            scroll.scrollTop += sentence.top - scroll.getBoundingClientRect().top - 8;
            return;
          }
        }
        scroll.scrollTop += Math.max(0, check.getBoundingClientRect().top - scroll.getBoundingClientRect().top - 80);
      } else reference.replaceChildren();
    }
    function select(next) {
      if (!rows[next]) return;
      choices[index].removeAttribute('aria-current');
      index = next;
      choices[index].setAttribute('aria-current', 'true');
      context(false);
      const row = rows[index], rank = evidence.indexOf(index);
      $('#spReadPrev').disabled = !index;
      $('#spReadNext').disabled = index === rows.length - 1;
      $('#spReadCounter').textContent = (index + 1) + ' / ' + rows.length;
      $('#spReadLocation').textContent = row.location + (!evidence.length ? ' · 暂无可靠定位，可自行选句' :
        rank < 0 ? ' · 上下文' : ' · 定位句 ' + (rank + 1) + '/' + evidence.length);
      anchor.hidden = !evidence.length || (rank === 0 && evidence.length === 1);
      anchor.textContent = rank < 0 ? '回到定位句' : '下一定位句';
      anchor.onclick = () => select(evidence[(rank + 1) % evidence.length]);
      $('#spReadSentence').textContent = row.line;
      draft.value = notes.get(index) || '';
      reveal(false);
      scroll.scrollTop = 0;
    }
    choices.forEach((button, i) => {
      button.onclick = () => {
        const narrow = dialog.classList.contains('sr-context');
        select(i);
        if (narrow) toggle.focus({preventScroll: true});
      };
    });
    draft.oninput = () => notes.set(index, draft.value);
    check.onclick = () => reveal(reference.hidden);
    toggle.onclick = () => context(!dialog.classList.contains('sr-context'));
    $('#spReadPrev').onclick = () => select(index - 1);
    $('#spReadNext').onclick = () => select(index + 1);
    $('#spReadClose').onclick = () => dialog.close();
    select(index);
  }

  function mount({box, q, row, passage, group, addWords, reading = buildReading(q, passage)}) {
    if (!box || !q || !passage) return;
    const entry = element('button', '精读原文');
    entry.type = 'button';
    entry.id = 'spReadDeep';
    entry.setAttribute('aria-haspopup', 'dialog');
    if (!reading.rows.length) {
      entry.disabled = true;
      entry.textContent = '暂无精读原文';
    }
    let dialog;
    entry.onclick = () => {
      if (dialog?.open || window.PracticeAccount?.stale ||
          !entry.isConnected || !document.body.classList.contains('result-mode')) return;
      const view = createDialog(q, group, passage, reading);
      dialog = view;
      view.onclose = () => {
        view.remove();
        if (dialog === view) {
          dialog = null;
          if (entry.isConnected) entry.focus({preventScroll: true});
        }
      };
      document.body.append(view);
      view.showModal();
      bindDialog(view, reading, q, row, addWords);
    };
    box.append(entry);
    return () => {
      entry.remove();
      if (dialog?.open) dialog.close();
      dialog?.remove();
      dialog = null;
    };
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {buildReading, questionText, substitutions, sentenceRows};
  } else window.SageReadingReview = {mount, buildReading};
})();
