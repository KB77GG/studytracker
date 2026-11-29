(function listeningIntensiveModule(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.ListeningIntensive = api;
}(typeof globalThis !== "undefined" ? globalThis : this, function buildListeningIntensive() {
  "use strict";

  // Sentence-by-sentence dictation. Purely local: it never calls the network,
  // never touches the practice answers, task status or scores.
  const DRAFT_VERSION = 1;
  const RATES = [0.75, 0.85, 1, 1.1, 1.25];
  const START_PAD = 0.08;
  const END_PAD = 0.25;
  const DURATION_TOLERANCE = 1.0;
  const LOAD_TIMEOUT_MS = 15000;
  const SOURCE_LABELS = {
    official_sentences: "官方逐句时间轴",
    legacy_part_content: "原题逐句时间轴",
    page_content: "本页原文分段"
  };

  function finite(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  // Practice JSON (jijing parts) always stores integer milliseconds.
  function secondsFromMs(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number / 1000 : NaN;
  }

  function normalizeSentences(rows) {
    const sentences = [];
    let previousEnd = 0;
    for (const [index, row] of (Array.isArray(rows) ? rows : []).entries()) {
      const start = Number(row && row.start);
      const end = Number(row && row.end);
      const text = typeof (row && row.text) === "string" ? row.text.trim() : "";
      const valid = Boolean(text) && finite(start) && finite(end) && start >= 0 && end > start
        && start >= previousEnd - 0.25;
      sentences.push({
        index,
        text,
        cn: row && typeof row.cn === "string" && row.cn.trim() ? row.cn.trim() : "",
        start,
        end,
        valid
      });
      if (valid) previousEnd = Math.max(previousEnd, end);
    }
    return sentences;
  }

  function fromPageContent(content) {
    return normalizeSentences((Array.isArray(content) ? content : []).map(row => ({
      text: row && row.en_text,
      cn: row && row.cn_text,
      start: secondsFromMs(row && row.start_time),
      end: secondsFromMs(row && row.end_time)
    })));
  }

  // Pad into the silence around a sentence, never into a neighbouring sentence,
  // and never past the duration the browser actually reports for this file.
  function playbackWindow(sentences, index, duration = null) {
    const row = sentences[index];
    if (!row || !row.valid) return null;
    const previous = sentences[index - 1];
    const next = sentences[index + 1];
    const before = previous && previous.valid ? Math.max(0, row.start - previous.end) : START_PAD * 2;
    const after = next && next.valid ? Math.max(0, next.start - row.end) : END_PAD * 2;
    const limit = finite(Number(duration)) && Number(duration) > 0 ? Number(duration) : Infinity;
    return {
      start: Math.max(0, row.start - Math.min(START_PAD, before / 2)),
      end: Math.min(row.end + Math.min(END_PAD, after / 2), Math.max(row.end, limit))
    };
  }

  function draftKey({ scope, taskId, targetId, version }) {
    const task = taskId ? `task-${String(taskId).replace(/[^0-9A-Za-z_-]/g, "")}` : "self";
    return ["listening_intensive", `v${DRAFT_VERSION}`, scope || "anon", task, targetId, version].join(":");
  }

  function parseDraft(raw, count) {
    const empty = { current: 0, inputs: {}, revealed: [], rate: 1 };
    let value;
    try { value = JSON.parse(raw); } catch (_error) { return empty; }
    if (!value || value.v !== DRAFT_VERSION || typeof value !== "object") return empty;
    const index = Number(value.current);
    const inputs = {};
    Object.entries(value.inputs && typeof value.inputs === "object" ? value.inputs : {}).forEach(([key, text]) => {
      const position = Number(key);
      if (Number.isInteger(position) && position >= 0 && position < count && typeof text === "string") {
        inputs[position] = text.slice(0, 4000);
      }
    });
    return {
      current: Number.isInteger(index) && index >= 0 && index < count ? index : 0,
      inputs,
      revealed: (Array.isArray(value.revealed) ? value.revealed : [])
        .filter(position => Number.isInteger(position) && position >= 0 && position < count),
      rate: RATES.includes(Number(value.rate)) ? Number(value.rate) : 1
    };
  }

  function safeStore(storage) {
    function attempt(action) {
      try { return { ok: true, value: action() }; } catch (_error) { return { ok: false, value: null }; }
    }
    return {
      load: key => attempt(() => (storage ? storage.getItem(key) : null)),
      save: (key, value) => attempt(() => {
        if (!storage) throw new Error("storage_unavailable");
        storage.setItem(key, value);
        return true;
      })
    };
  }

  function words(text) {
    return String(text || "")
      .toLowerCase()
      .replace(/[‘’]/g, "'")
      .split(/[^a-z0-9']+/)
      .map(word => word.replace(/^'+|'+$/g, ""))
      .filter(Boolean);
  }

  // Longest common subsequence over words: which original words were heard.
  function compareWords(expected, typed) {
    const target = words(expected);
    const input = words(typed);
    const table = Array.from({ length: target.length + 1 }, () => new Array(input.length + 1).fill(0));
    for (let i = target.length - 1; i >= 0; i -= 1) {
      for (let j = input.length - 1; j >= 0; j -= 1) {
        table[i][j] = target[i] === input[j]
          ? table[i + 1][j + 1] + 1
          : Math.max(table[i + 1][j], table[i][j + 1]);
      }
    }
    const matched = new Set();
    for (let i = 0, j = 0; i < target.length && j < input.length;) {
      if (target[i] === input[j]) { matched.add(i); i += 1; j += 1; }
      else if (table[i + 1][j] >= table[i][j + 1]) i += 1;
      else j += 1;
    }
    return {
      total: target.length,
      matched: matched.size,
      tokens: target.map((word, index) => ({ word, heard: matched.has(index) }))
    };
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function unavailableMarkup(message) {
    return `<div class="intensive-empty" role="status"><strong>暂不能逐句精听</strong>`
      + `<p>${escapeHtml(message || "本篇逐句精听数据暂未生成")}</p>`
      + `<p>仍可在“原文”标签查看全文，或在“题目练习”中作答。</p></div>`;
  }

  function shellMarkup(sourceLabel) {
    return `
      <div class="intensive" data-intensive>
        <div class="intensive-head">
          <strong class="intensive-position" data-intensive-position></strong>
          <span class="intensive-source">${escapeHtml(sourceLabel)}</span>
        </div>
        <div class="intensive-controls" role="group" aria-label="逐句播放控制">
          <button type="button" class="small-btn" data-intensive-act="prev">上一句</button>
          <button type="button" class="small-btn intensive-play" data-intensive-act="play">播放本句</button>
          <button type="button" class="small-btn" data-intensive-act="next">下一句</button>
          <label class="intensive-rate">倍速
            <select data-intensive-act="rate" aria-label="播放倍速">
              ${RATES.map(rate => `<option value="${rate}">${rate}×</option>`).join("")}
            </select>
          </label>
        </div>
        <p class="intensive-status" data-intensive-status role="status" aria-live="polite"></p>
        <label class="intensive-input-label" for="intensiveInput">听写本句</label>
        <textarea id="intensiveInput" class="intensive-input" data-intensive-input rows="3"
          autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="边听边写，写完点“核对原文”"></textarea>
        <div class="intensive-actions">
          <button type="button" class="small-btn" data-intensive-act="reveal" aria-expanded="false">核对原文</button>
          <span class="intensive-save" data-intensive-save aria-live="polite"></span>
        </div>
        <div class="intensive-answer" data-intensive-answer hidden></div>
        <nav class="intensive-index" data-intensive-index aria-label="句子列表"></nav>
      </div>`;
  }

  function mount({
    root: container,
    audio,
    data,
    content = [],
    clipPlayer,
    storage = null,
    scope = "anon",
    taskId = "",
    targetId = "",
    timers
  }) {
    if (!container || !audio) throw new Error("intensive_mount_requires_root_and_audio");
    const status = data && data.status;
    if (status !== "ready" && status !== "page_content") {
      container.innerHTML = unavailableMarkup(data && data.message);
      return { activate() {}, deactivate() {}, flush() {}, state: () => ({ available: false }) };
    }
    const sentences = status === "ready" ? normalizeSentences(data.sentences) : fromPageContent(content);
    if (!sentences.length || !sentences.some(row => row.valid)) {
      container.innerHTML = unavailableMarkup("本篇没有可用的逐句时间轴。");
      return { activate() {}, deactivate() {}, flush() {}, state: () => ({ available: false }) };
    }
    const version = status === "ready" ? data.version : `page-${sentences.length}`;
    const expectedDuration = status === "ready" && finite(Number(data.duration)) ? Number(data.duration) : null;
    const key = draftKey({ scope, taskId, targetId, version });
    const store = safeStore(storage);
    const loaded = store.load(key);
    const draft = parseDraft(loaded.value, sentences.length);
    let storageOk = loaded.ok;
    let versionMismatch = false;
    let saveTimer = null;
    const revealed = new Set(draft.revealed);
    const inputs = { ...draft.inputs };
    let current = draft.current;
    let rate = draft.rate;

    container.innerHTML = shellMarkup(SOURCE_LABELS[status === "ready" ? data.timing_source : "page_content"] || "");
    const $ = selector => container.querySelector(selector);
    const statusNode = $("[data-intensive-status]");
    const input = $("[data-intensive-input]");
    const rateSelect = $('[data-intensive-act="rate"]');

    function setStatus(message, tone = "") {
      statusNode.textContent = message || "";
      statusNode.dataset.tone = tone;
    }

    const playerFactory = clipPlayer || globalThis.ListeningClipPlayer;
    if (!playerFactory || typeof playerFactory.create !== "function") {
      container.innerHTML = unavailableMarkup("播放组件加载失败，请刷新页面后重试。");
      return { activate() {}, deactivate() {}, flush() {}, state: () => ({ available: false }) };
    }
    const player = playerFactory.create({
      audio,
      onStatus: (message, tone) => {
        setStatus(message === "定位片段播放完毕。" ? `第 ${current + 1} 句播放完毕。` : message, tone);
      },
      ...(timers ? { timers } : {})
    });

    function persist() {
      saveTimer = null;
      const payload = JSON.stringify({
        v: DRAFT_VERSION,
        current,
        inputs,
        revealed: Array.from(revealed).sort((a, b) => a - b),
        rate,
        saved_at: Date.now()
      });
      storageOk = store.save(key, payload).ok;
      $("[data-intensive-save]").textContent = storageOk
        ? "已保存在本机"
        : "本机保存不可用：刷新后输入不会保留";
      $("[data-intensive-save]").dataset.tone = storageOk ? "" : "warn";
    }

    function scheduleSave() {
      if (saveTimer !== null) clearTimeout(saveTimer);
      saveTimer = setTimeout(persist, 300);
    }

    function flush() {
      if (saveTimer !== null) { clearTimeout(saveTimer); persist(); }
    }

    function renderAnswer() {
      const answer = $("[data-intensive-answer]");
      const row = sentences[current];
      const open = revealed.has(current);
      answer.hidden = !open;
      $('[data-intensive-act="reveal"]').setAttribute("aria-expanded", String(open));
      $('[data-intensive-act="reveal"]').textContent = open ? "隐藏原文" : "核对原文";
      if (!open) { answer.innerHTML = ""; return; }
      const result = compareWords(row.text, inputs[current] || "");
      const typed = (inputs[current] || "").trim();
      answer.innerHTML = `
        <p class="intensive-original">${escapeHtml(row.text)}</p>
        ${typed ? `<p class="intensive-score">听出 ${result.matched} / ${result.total} 个词</p>
        <p class="intensive-diff">${result.tokens.map(token => token.heard
          ? `<span>${escapeHtml(token.word)}</span>`
          : `<mark title="未听出">${escapeHtml(token.word)}</mark>`).join(" ")}</p>` : ""}
        ${row.cn ? `<p class="intensive-cn">${escapeHtml(row.cn)}</p>` : ""}`;
    }

    function renderIndex() {
      $("[data-intensive-index]").innerHTML = sentences.map(row => {
        const classes = ["intensive-dot"];
        if (row.index === current) classes.push("is-current");
        if ((inputs[row.index] || "").trim()) classes.push("is-typed");
        if (revealed.has(row.index)) classes.push("is-revealed");
        if (!row.valid) classes.push("is-invalid");
        return `<button type="button" class="${classes.join(" ")}" data-intensive-go="${row.index}"`
          + ` aria-label="第 ${row.index + 1} 句${row.valid ? "" : "（时间轴异常）"}"`
          + `${row.index === current ? ' aria-current="true"' : ""}>${row.index + 1}</button>`;
      }).join("");
    }

    function render() {
      const row = sentences[current];
      $("[data-intensive-position]").textContent = `第 ${current + 1} / ${sentences.length} 句`;
      input.value = inputs[current] || "";
      rateSelect.value = String(rate);
      $('[data-intensive-act="prev"]').disabled = current === 0;
      $('[data-intensive-act="next"]').disabled = current === sentences.length - 1;
      $('[data-intensive-act="play"]').disabled = !row.valid || versionMismatch;
      if (versionMismatch) setStatus("音频版本与精听数据不一致，已停止逐句播放。", "error");
      else if (!row.valid) setStatus("本句时间轴异常，无法单独播放。", "error");
      renderAnswer();
      renderIndex();
    }

    let request = 0;

    function audioFailed() {
      setStatus("音频加载失败，请检查网络后重试。", "error");
      try { audio.load(); } catch (_error) { /* a later click retries again */ }
    }

    function play() {
      const row = sentences[current];
      const window = playbackWindow(sentences, current, audio.duration);
      if (!row.valid || !window || versionMismatch) { render(); return; }
      // The element may have failed before this module attached its listeners.
      if (audio.error) { audioFailed(); return; }
      audio.playbackRate = rate;
      const ticket = ++request;
      if (audio.readyState >= 1) setStatus(`正在播放第 ${current + 1} 句…`);
      else {
        setStatus("正在加载音频…");
        setTimeout(() => {
          if (ticket !== request || audio.readyState >= 1) return;
          player.cancel({ pauseAudio: true });
          setStatus("音频加载超时，请检查网络后重试。", "error");
        }, LOAD_TIMEOUT_MS);
      }
      player.playWindow({
        sectionIndex: 0,
        start: window.start,
        end: window.end,
        expectedDuration,
        tolerance: DURATION_TOLERANCE,
        label: `第 ${current + 1} 句`,
        strict: true
      });
    }

    function select(index, { autoplay = false } = {}) {
      if (!Number.isInteger(index) || index < 0 || index >= sentences.length) return;
      request += 1;
      player.cancel({ pauseAudio: true });
      current = index;
      setStatus("");
      render();
      scheduleSave();
      if (autoplay) play();
    }

    container.addEventListener("click", event => {
      const go = event.target.closest("[data-intensive-go]");
      if (go) { select(Number(go.dataset.intensiveGo), { autoplay: true }); return; }
      const action = event.target.closest("[data-intensive-act]");
      if (!action || action.tagName === "SELECT") return;
      const name = action.dataset.intensiveAct;
      if (name === "play") play();
      else if (name === "prev") select(current - 1, { autoplay: true });
      else if (name === "next") select(current + 1, { autoplay: true });
      else if (name === "reveal") {
        if (revealed.has(current)) revealed.delete(current);
        else revealed.add(current);
        renderAnswer();
        renderIndex();
        scheduleSave();
      }
    });
    rateSelect.addEventListener("change", () => {
      rate = RATES.includes(Number(rateSelect.value)) ? Number(rateSelect.value) : 1;
      audio.playbackRate = rate;
      scheduleSave();
    });
    input.addEventListener("input", () => {
      inputs[current] = input.value.slice(0, 4000);
      renderIndex();
      scheduleSave();
    });

    function checkDuration() {
      if (expectedDuration === null) return;
      const duration = Number(audio.duration);
      if (finite(duration) && duration > 0 && Math.abs(duration - expectedDuration) > DURATION_TOLERANCE) {
        versionMismatch = true;
        player.cancel({ pauseAudio: true });
        render();
      }
    }
    audio.addEventListener("loadedmetadata", checkDuration);
    if (audio.readyState >= 1) checkDuration();

    render();
    if (!storageOk) {
      $("[data-intensive-save]").textContent = "本机保存不可用：刷新后输入不会保留";
      $("[data-intensive-save]").dataset.tone = "warn";
    }

    return {
      activate() { render(); },
      deactivate() {
        request += 1;
        player.cancel({ pauseAudio: true });
        // The page's own Section player is shared: leave it at normal speed.
        audio.playbackRate = 1;
        flush();
      },
      cancelPlayback() { request += 1; player.cancel({ pauseAudio: false }); },
      flush,
      select,
      state: () => ({
        available: true,
        current,
        rate,
        revealed: Array.from(revealed),
        inputs: { ...inputs },
        storageOk,
        versionMismatch,
        key
      })
    };
  }

  return {
    RATES,
    compareWords,
    draftKey,
    fromPageContent,
    mount,
    normalizeSentences,
    parseDraft,
    playbackWindow,
    safeStore,
    secondsFromMs
  };
}));
