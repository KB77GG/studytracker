(() => {
  "use strict";
  const config = window.READING_STUDY_CONFIG || {};
  const marking = window.ReadingStudyMarking;
  const labels = config.marking?.labels || [];
  const passages = config.passages || [];
  let taskState = config.task || null;
  const cache = new Map();
  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = marking.escapeHtml;
  const normalize = (value) => String(value || "").trim().replace(/\s+/g, " ").toLowerCase();
  let glossary = { camps: {}, concepts: {} };
  let passageId = "", sentenceIndex = 0, generation = 0, lookupGeneration = 0;
  let mode = !taskState && storage("rs-mode") === "read" ? "read" : "practice";
  let state = null, marks = [], anchor = null, tool = labels[0]?.key || "";
  let editing = false, summaryOpen = false, busy = false, lookupWord = null;

  function storage(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
    } catch (_error) { /* Private browsing may disable storage; the exercise still works. */ }
    return null;
  }
  async function fetchJson(url, options = {}) {
    const response = await fetch(url, { credentials: "same-origin", ...options });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const error = new Error(data?.message || data?.error || `HTTP ${response.status}`);
      Object.assign(error, { status: response.status, data });
      if (data?.task && taskState) syncTask(data.task);
      throw error;
    }
    return data;
  }
  const jsonOptions = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  function taskFields(fields = {}) {
    return taskState ? { ...fields, task_id: taskState.id, token: config.taskToken || "" } : fields;
  }
  function taskUrl(url) {
    if (!taskState) return url;
    return `${url}${url.includes("?") ? "&" : "?"}${new URLSearchParams(taskFields())}`;
  }
  function taskReadOnly() { return Boolean(taskState && !taskState.can_write); }
  function syncTask(task) {
    if (!taskState || !task || Number(task.id) !== Number(taskState.id)) return;
    if (Number(task.submitted_count || 0) < Number(taskState.submitted_count || 0)) return;
    taskState = { ...taskState, ...task };
    const banner = $("#taskBanner");
    if (!banner) return;
    banner.hidden = false;
    const completed = Number(taskState.submitted_count || 0), total = Number(taskState.total_count || 0);
    $("#taskTitle").textContent = taskState.title || "阅读精读任务";
    $("#taskProgress").textContent = `${taskState.assignment_note || taskState.date || ""} · 已提交 ${completed}/${total} 句`;
    const statusLabel = $("#taskStateLabel");
    if (statusLabel) statusLabel.textContent = taskState.status_label || (completed >= total && total > 0 ? "已完成" : taskState.can_write ? "进行中" : "只读回看");
    const progress = $("#taskProgressBar");
    if (progress) {
      progress.max = Math.max(1, total);
      progress.value = Math.min(Math.max(0, completed), total);
    }
    $("#taskRequirement").textContent = taskState.can_write
      ? "每句自己标注并提交后完成任务，不设分数门槛；看解析或跳过不计完成。"
      : completed >= total && total > 0 ? "本次任务已完成，可以回看记录。" : "本次任务暂不可作答，可以查看已有记录。";
  }
  const currentSentence = () => state?.passage.sentences?.[sentenceIndex];
  const sentenceId = (sentence = currentSentence()) => String(sentence.id);
  const draftKey = (id = sentenceId(), pid = passageId) => taskState
    ? `rs-task-draft:${taskState.id}:${pid}:${id}` : `rs-draft:${pid}:${id}`;
  function readDraft(sentence) {
    try {
      const draft = JSON.parse(storage(draftKey(sentenceId(sentence))) || "null");
      if (!draft || draft.owner !== (state.student?.id || null)) return null;
      const count = marking.tokenize(sentence.sentence).length;
      if (!Array.isArray(draft.marks)) return null;
      return draft.marks.filter((m) => labels.some((l) => l.key === m.label) &&
        Number.isInteger(m.start) && Number.isInteger(m.end) && m.start >= 0 && m.end >= m.start && m.end < count).slice(0, 40);
    } catch (_error) { return null; }
  }
  function saveDraft() {
    storage(draftKey(), JSON.stringify({ owner: state.student?.id || null, marks }));
    updateProgress();
  }
  function notice(message) {
    $("#pageNotice").textContent = message;
    $("#pageNotice").hidden = !message;
  }
  function updateMode() {
    document.querySelectorAll("[data-study-mode]").forEach((button) => {
      const selected = button.dataset.studyMode === mode;
      button.classList.toggle("active", selected);
      button.setAttribute("aria-pressed", String(selected));
    });
  }
  async function loadPassage(id) {
    if (busy) return;
    const ticket = ++generation;
    passageId = id;
    state = null;
    lookupGeneration++;
    $("#summaryButton").disabled = true;
    $("#articleBody").innerHTML = '<div class="loading">正在加载原文与进度…</div>';
    $("#analysisBody").innerHTML = '<div class="loading">正在加载…</div>';
    notice("");
    document.querySelectorAll("[data-passage-id]").forEach((button) => {
      button.classList.toggle("active", button.dataset.passageId === id);
      button.setAttribute("aria-current", String(button.dataset.passageId === id));
    });
    try {
      const passage = cache.get(id) || await fetchJson(taskUrl(`/api/reading-study/passage/${encodeURIComponent(id)}`));
      cache.set(id, passage);
      const query = new URLSearchParams({ passage_id: id });
      const [progress, expressions] = await Promise.allSettled([
        fetchJson(taskUrl(`/api/reading-study/attempts?${query}`)), fetchJson(taskUrl(`/api/reading-study/expressions?${query}`))
      ]);
      if (ticket !== generation) return;
      const loaded = progress.status === "fulfilled";
      if (loaded) syncTask(progress.value.task);
      state = { passage, student: loaded ? progress.value.student : null, progressLoaded: loaded,
        attempts: new Map((loaded ? progress.value.attempts : []).map((a) => [String(a.sentence_id), a])),
        saved: expressions.status === "fulfilled" ? expressions.value.items || [] : [],
        savingExpressions: new Set(),
        savedTexts: new Set(expressions.status === "fulfilled" ? expressions.value.saved || [] : []) };
      $("#identityBanner").hidden = !loaded || Boolean(state.student);
      if (!loaded) notice("进度读取失败，暂不能提交或查看解析。请刷新重试。");
      else if (expressions.status !== "fulfilled") notice("积累本读取失败，请刷新后重试。");
      $("#summaryButton").disabled = false;
      renderArticle();
      selectSentence(0);
    } catch (error) {
      if (ticket !== generation) return;
      $("#articleBody").innerHTML = `<div class="loading">加载失败：${escapeHtml(error.message)}</div>`;
      $("#analysisBody").innerHTML = '<div class="loading">请刷新后重试</div>';
    }
  }
  function badge(sentence) {
    const attempt = state.attempts.get(sentenceId(sentence));
    if (readDraft(sentence) !== null) return '<span class="rs-badge draft">● 草稿</span>';
    if (!attempt) return '<span class="rs-badge neutral">未做</span>';
    if (attempt.status === "skipped") return '<span class="rs-badge neutral">跳过</span>';
    const score = attempt.score;
    return `<span class="rs-badge ${score == null ? "neutral" : score >= 80 ? "good" : score >= 50 ? "warn" : "low"}">${score == null ? "已对照" : `${escapeHtml(score)}分`}</span>`;
  }
  function updateProgress() {
    if (!state) return;
    $("#toolbarNote").textContent = taskState
      ? `已提交 ${taskState.submitted_count || 0}/${taskState.total_count || state.passage.sentences.length} 句`
      : `已提交 ${[...state.attempts.values()].filter((a) => a.attempt_count > 0).length}/${state.passage.sentences.length} 句`;
    document.querySelectorAll("[data-sentence-index]").forEach((button) => {
      button.querySelector(".sentence-status").innerHTML = badge(state.passage.sentences[Number(button.dataset.sentenceIndex)]);
    });
  }
  function renderArticle() {
    const data = state.passage;
    $("#difficultyLabel").textContent = `${config.testId} · ${data.difficulty || ""}`;
    $("#articleTitle").textContent = data.passage_title || "Reading Passage";
    $("#articleMeta").textContent = `${data.sentences.length} sentences · 选择一句开始精读`;
    const groups = new Map();
    data.sentences.forEach((sentence, index) => {
      const label = sentence.paragraph_label || "";
      if (!groups.has(label)) groups.set(label, []);
      groups.get(label).push({ sentence, index });
    });
    $("#articleBody").innerHTML = [...groups].map(([label, rows]) => `<div class="paragraph-group">
      <div class="paragraph-label">${escapeHtml(label)}</div>${rows.map(({ sentence, index }) => `
      <button class="sentence-block" type="button" data-sentence-index="${index}">
      <span class="sentence-status">${badge(sentence)}</span> ${escapeHtml(sentence.sentence)}</button>`).join("")}</div>`).join("");
    updateProgress();
  }
  function selectSentence(index, scroll = false) {
    if (busy || !state?.passage.sentences[index]) return;
    sentenceIndex = index;
    summaryOpen = false;
    anchor = null;
    lookupGeneration++;
    lookupWord = null;
    const sentence = currentSentence(), draft = readDraft(sentence);
    const attempt = state.attempts.get(sentenceId());
    editing = !taskReadOnly() && (draft !== null || !attempt);
    marks = draft || (attempt?.result?.marks || []).map(({ label, start, end }) => ({ label, start, end }));
    document.querySelectorAll("[data-sentence-index]").forEach((button) => {
      const selected = Number(button.dataset.sentenceIndex) === index;
      button.classList.toggle("active", selected);
      button.setAttribute("aria-pressed", String(selected));
    });
    $("#sentenceCounter").textContent = `${index + 1} / ${state.passage.sentences.length}`;
    renderSentence();
    $(".analysis-panel").scrollTo({ top: 0 });
    if (scroll && matchMedia("(max-width: 980px)").matches) $(".analysis-panel").scrollIntoView({ block: "start", behavior: "smooth" });
  }
  function expressionMarkup(expressions, summary = false) {
    if (!expressions.length) return '<div class="empty-expression">暂无积累，遇到好表达可以加入积累本。</div>';
    return expressions.map((item, index) => {
      const saved = state.savedTexts.has(normalize(item.text));
      return `<div class="expression-row"><div><div class="expression-text">${escapeHtml(item.text)}</div>
      <div class="expression-meaning">${escapeHtml(item.meaning_zh)}</div></div>
      <button class="save-expression${saved ? " saved" : ""}" type="button" data-${summary ? "saved" : "expression"}-index="${index}" ${state.savingExpressions.size ? "disabled" : ""}>
      ${summary ? "删除" : saved ? "✓ 已加入" : "＋ 加入表达库"}</button></div>`;
    }).join("");
  }
  function analysisModules(sentence, direct = false) {
    const structure = sentence.structure || [], points = sentence.difficult_points || [];
    const module = (n, title, content) => `<section class="module"><div class="module-label"><span class="module-index">${n}</span>${title}</div>${content}</section>`;
    return (direct ? module(1, "Original Sentence", `<div class="original">${escapeHtml(sentence.sentence)}</div>`) : "") +
      module(2, 'Sentence Breakdown · 句子拆解 <span class="module-hint">点击语法标签看讲解</span>', `<div class="breakdown">${structure.map((part, index) => `
      <div class="breakdown-row" data-level="${Math.min(Number(part.level) || 1, 4)}"><div class="breakdown-text">${escapeHtml(part.text)}</div>
      <button class="role" type="button" data-structure-index="${index}" title="点击查看讲解">${escapeHtml(part.label_en || part.role)} · ${escapeHtml(part.label_zh || "语法成分")}</button></div>`).join("")}</div>`) +
      (direct ? module(3, "Chinese Translation · 中文翻译", `<div class="translation">${escapeHtml(sentence.translation)}</div>`) : "") +
      module(4, "Difficult Points · 难点说明", `<ul class="point-list">${points.map((point) => `<li>${escapeHtml(point)}</li>`).join("")}</ul>`) +
      module(5, "Key Expressions · 重点表达", `<div class="expression-list">${expressionMarkup(sentence.expressions || [])}</div>`);
  }
  async function showDirectAnalysis(sentence) {
    const owner = state, pid = passageId, index = sentenceIndex, id = sentenceId(sentence);
    const stillVisible = () => state === owner && passageId === pid && sentenceIndex === index && mode === "read" && !summaryOpen;
    if (owner.attempts.has(id) || taskReadOnly()) {
      $("#analysisBody").innerHTML = analysisModules(sentence, true);
      return;
    }
    if (!owner.progressLoaded) {
      $("#analysisBody").innerHTML = '<div class="loading">进度读取失败，请刷新后再看解析。</div>';
      return;
    }
    $("#analysisBody").innerHTML = '<div class="loading">正在打开解析…</div>';
    owner.exposures = owner.exposures || new Map();
    if (!owner.exposures.has(id)) {
      const pending = fetchJson("/api/reading-study/attempts", jsonOptions("POST", taskFields({
        passage_id: pid, sentence_id: id, action: "skip", marks: []
      }))).then((data) => {
        syncTask(data.task);
        // A submit may finish while this older exposure response is in flight.
        if (!owner.attempts.has(id)) owner.attempts.set(id, data.attempt || {
          sentence_id: id, status: "skipped", score: null, first_score: null,
          first_result: null, result: null, attempt_count: 0,
          skipped_before_submit: true, saved: false });
        if (state === owner) updateProgress();
      }).finally(() => owner.exposures.delete(id));
      owner.exposures.set(id, pending);
    }
    try {
      await owner.exposures.get(id);
      if (stillVisible()) $("#analysisBody").innerHTML = analysisModules(sentence, true);
    } catch (_error) {
      if (stillVisible()) $("#analysisBody").innerHTML = '<div class="loading">未能记录查看状态，请重试后显示解析。<p><button class="rs-button" type="button" data-action="show-analysis">重试加载解析</button></p></div>';
    }
  }
  function renderSentence() {
    if (!state) return;
    if (taskReadOnly()) editing = false;
    const sentence = currentSentence(), attempt = state.attempts.get(sentenceId());
    if (mode === "read") { showDirectAnalysis(sentence); return; }
    const header = `<section class="module"><div class="module-label">原句 · 参考译文</div>
      <div id="tokenEditor">${marking.renderTokenLine(sentence.sentence, editing ? marks : attempt?.result?.marks || [], { interactive: editing, labels, anchor })}</div>
      <div class="word-popover" id="wordPopover" role="dialog" aria-label="查词结果" hidden></div>
      <div class="translation rs-translation">${escapeHtml(sentence.translation)}</div></section>`;
    let body;
    if (editing) {
      body = `<section class="module"><div class="module-label">找主干 · 标修饰</div>
      <div class="rs-tools" id="toolButtons" role="group" aria-label="标注工具">${$("#markingTools").innerHTML}</div>
      <p class="rs-help" id="markingHint">选择标签，再点起始词和结束词。单词点两次；Esc 取消起点。</p>
      <div id="markList">${marking.renderMarkList(sentence.sentence, marks, labels)}</div>
      <div class="rs-actions"><button class="rs-button primary" type="button" data-action="submit" ${!state.progressLoaded || !labels.length ? "disabled" : ""}>提交并对照</button>
      <button class="rs-button subtle" type="button" data-action="skip" ${!state.progressLoaded ? "disabled" : ""}>不标了，直接看解析</button></div></section>`;
    } else {
      body = `${attempt?.saved === false ? '<p class="rs-notice">未保存：本次结果仅在当前页面可见。</p>' : ""}
      ${attempt?.status === "skipped" ? '<div class="rs-notice">本句跳过了标注</div>' : marking.renderComparison(attempt?.result, sentence.sentence, config.marking)}
      ${analysisModules(sentence)}<div class="rs-actions">${taskReadOnly() ? '<span class="rs-help">本次任务只读</span>' : `<button class="rs-button" type="button" data-action="redo">${attempt?.status === "skipped" ? "开始标注" : "重新标注"}</button>`}
      <button class="rs-button primary" type="button" data-action="next">${sentenceIndex + 1 < state.passage.sentences.length ? "下一句 →" : "查看本篇总结"}</button></div>`;
    }
    $("#analysisBody").innerHTML = header + body;
    updateTools();
  }
  function updateTools() {
    document.querySelectorAll("[data-tool]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.tool === tool));
      button.style.setProperty("--label-color", marking.labelColor(button.dataset.tool));
    });
  }
  function renderEditor(highlight) {
    $("#tokenEditor").innerHTML = marking.renderTokenLine(currentSentence().sentence, marks, { interactive: true, labels, anchor, highlight });
    $("#markList").innerHTML = marking.renderMarkList(currentSentence().sentence, marks, labels);
    $("#markingHint").textContent = anchor === null ? "选择标签，再点起始词和结束词。单词点两次；Esc 取消起点。" : "已选起点，请点结束词（可点同一词）；Esc 取消。";
  }
  function onToken(index) {
    if (busy || taskReadOnly()) return;
    if (tool === "lookup") { lookup(index); return; }
    if (!labels.some((label) => label.key === tool)) return;
    if (anchor === null) anchor = index;
    else {
      if (marks.length >= 40) { notice("每句最多标注 40 条，请先删除多余标注。"); return; }
      marks.push({ label: tool, start: Math.min(anchor, index), end: Math.max(anchor, index) });
      anchor = null;
      saveDraft();
    }
    renderEditor();
  }
  async function submit(action) {
    if (busy || !state.progressLoaded || taskReadOnly()) return;
    if (action === "submit" && !marks.length) { notice("先至少标出主语和谓语"); return; }
    if (action === "skip" && !window.confirm(taskState
      ? "当前跳过不计完成；之后标注并提交可完成，先看解析的标记会保留。"
      : "跳过后会直接看到答案，这句就不算独立完成了")) return;
    busy = true;
    notice("");
    const id = sentenceId(), pid = passageId, previous = state.attempts.get(id);
    document.querySelectorAll("[data-action], [data-tool], [data-remove-mark], .tok, [data-study-mode], [data-passage-id], #summaryButton").forEach((button) => { button.disabled = true; });
    try {
      const data = await fetchJson("/api/reading-study/attempts", jsonOptions("POST", taskFields({ passage_id: pid, sentence_id: id, action, marks })));
      if (taskState && (!data.saved || !data.task)) throw new Error("任务进度未确认保存，请刷新后核对");
      syncTask(data.task);
      const attempt = data.attempt || { sentence_id: id, status: action === "skip" ? "skipped" : "submitted",
        result: data.result, score: data.result?.summary?.score ?? null, attempt_count: (previous?.attempt_count || 0) + (action === "submit" ? 1 : 0),
        skipped_before_submit: Boolean(previous?.skipped_before_submit || (action === "skip" && !previous?.attempt_count) || previous?.status === "skipped"),
        first_score: previous?.attempt_count > 0 ? previous.first_score : data.result?.summary?.score ?? null };
      attempt.saved = data.saved;
      attempt.first_result = attempt.first_result || previous?.first_result || (previous?.attempt_count === 1 ? previous.result : null) || (attempt.attempt_count === 1 ? data.result : null);
      state.attempts.set(id, attempt);
      storage(draftKey(id, pid), null);
      editing = false;
      anchor = null;
      updateProgress();
    } catch (error) { notice(`提交失败，标注已保留：${error.message}`); }
    finally {
      busy = false;
      document.querySelectorAll("[data-study-mode], [data-passage-id], #summaryButton").forEach((button) => { button.disabled = false; });
      renderSentence();
    }
  }
  function syncExpressionButtons() {
    if (summaryOpen) { renderSummary(); return; }
    const saving = state.savingExpressions.size > 0;
    document.querySelectorAll("[data-expression-index]").forEach((button) => {
      const item = currentSentence().expressions[Number(button.dataset.expressionIndex)];
      const normalized = normalize(item.text), saved = state.savedTexts.has(normalized);
      button.classList.toggle("saved", saved);
      button.textContent = saved ? "✓ 已加入" : "＋ 加入表达库";
      button.disabled = saving;
    });
    const lookupButton = $("#saveLookup");
    if (lookupButton && lookupWord) {
      const normalized = normalize(lookupWord.text), saved = state.savedTexts.has(normalized);
      lookupButton.textContent = saved ? "✓ 已加入" : "加入积累本";
      lookupButton.disabled = saved || saving;
    }
  }
  async function toggleExpression(item, button, forceRemove = false) {
    const normalized = normalize(item.text), owner = state, pid = passageId, sentence = currentSentence();
    if (owner.savingExpressions.size > 0) return;
    const removing = forceRemove || owner.savedTexts.has(normalized);
    owner.savingExpressions.add(normalized);
    button.disabled = true;
    syncExpressionButtons();
    try {
      await fetchJson("/api/reading-study/expressions", jsonOptions(removing ? "DELETE" : "POST", taskFields(removing ? { text: item.text } : {
        text: item.text, meaning_zh: item.meaning_zh || "", passage_id: pid,
        sentence_id: sentenceId(sentence), source_kind: config.sourceKind || ""
      })));
      if (removing) {
        owner.savedTexts.delete(normalized);
        owner.saved = owner.saved.filter((entry) => normalize(entry.text) !== normalized);
      } else owner.savedTexts.add(normalized);
      try {
        const query = new URLSearchParams({ passage_id: pid });
        const saved = await fetchJson(taskUrl(`/api/reading-study/expressions?${query}`));
        if (!Array.isArray(saved?.items)) throw new Error("invalid expression list");
        // The unique key is student + text across passages. A successful POST may
        // reuse a word saved elsewhere, so only the server can fill this passage's list.
        owner.saved = saved.items;
        (saved.saved || []).forEach((text) => owner.savedTexts.add(normalize(text)));
      } catch (_error) {
        if (state === owner) notice(`${removing ? "已删除" : "已保存"}，但积累本更新失败，请刷新查看。`);
      }
    } catch (error) {
      if (state === owner) {
        if (error.status === 401 || error.data?.error === "need_student") $("#identityOverlay").hidden = false;
        else notice(`积累本操作失败：${error.message}`);
      }
    } finally {
      owner.savingExpressions.delete(normalized);
      if (state === owner) syncExpressionButtons();
    }
  }
  async function lookup(index) {
    const token = marking.tokenize(currentSentence().sentence)[index];
    if (!token) return;
    const ticket = ++lookupGeneration, popup = $("#wordPopover");
    lookupWord = null;
    popup.hidden = false;
    const wordButton = $("#tokenEditor [data-i=\"" + index + "\"]");
    if (wordButton) {
      popup.style.top = `${wordButton.offsetTop + wordButton.offsetHeight + 6}px`;
    }
    popup.innerHTML = '<span>正在查词…</span>';
    try {
      const data = await fetchJson("/api/practice/word-lookup", jsonOptions("POST", { word: token.text }));
      if (ticket !== lookupGeneration) return;
      if (!data.ok || !data.found) { popup.textContent = "暂时查不到"; return; }
      lookupWord = { text: data.word || token.text, meaning_zh: data.translation || "" };
      const saved = state.savedTexts.has(normalize(lookupWord.text));
      popup.innerHTML = `<button class="word-close" type="button" data-close-word aria-label="关闭查词">×</button>
        <strong>${escapeHtml(lookupWord.text)}</strong> <span>${escapeHtml(data.phonetic || "")}</span>
        <p>${escapeHtml(lookupWord.meaning_zh)}</p><button class="rs-button" type="button" id="saveLookup" ${saved || state.savingExpressions.size ? "disabled" : ""}>${saved ? "✓ 已加入" : "加入积累本"}</button>`;
    } catch (error) {
      if (ticket === lookupGeneration) popup.textContent = error.status === 429 ? "查询太频繁，稍后再试" : "暂时查不到";
    }
  }
  function renderSummary() {
    if (!state || busy) return;
    summaryOpen = true;
    lookupGeneration++;
    const attempts = [...state.attempts.values()], scored = attempts.filter((a) => Number.isFinite(a.first_score));
    const submittedCount = attempts.filter((a) => a.attempt_count > 0).length;
    const average = scored.length ? (scored.reduce((sum, a) => sum + a.first_score, 0) / scored.length).toFixed(1) : "—";
    const groups = Object.fromEntries(marking.groupEntries(config.marking).map(([key]) => [key, { required: 0, matched: 0, partial: 0 }]));
    let missingFirst = false;
    attempts.forEach((a) => {
      const result = a.first_result || (a.attempt_count === 1 ? a.result : null);
      if (!result && a.attempt_count > 0) missingFirst = true;
      Object.entries(result?.summary?.groups || {}).forEach(([key, group]) => {
        if (groups[key]) for (const field of ["required", "matched", "partial"]) groups[key][field] += group[field] || 0;
      });
    });
    const rates = Object.entries(groups).filter(([, g]) => g.required).map(([key, g]) => ({ key, rate: (g.matched + g.partial * .5) / g.required * 100, ...g }));
    const weakest = rates.length && !missingFirst ? [...rates].sort((a, b) => a.rate - b.rate)[0] : null;
    $("#sentenceCounter").textContent = "本篇总结";
    $("#analysisBody").innerHTML = `<section class="module"><div class="module-label">本篇总结 · 首次提交</div>
      <h2 class="summary-score">${average}<small> ${scored.length ? "首次平均分" : "暂无自动分数"}</small></h2>
      <p class="rs-help">${taskState ? `任务已提交 ${taskState.submitted_count || 0}/${taskState.total_count}` : `已提交 ${attempts.filter((a) => a.attempt_count > 0).length}/${state.passage.sentences.length}`} · 仅看解析 ${attempts.filter((a) => a.status === "skipped").length} 句（不计完成） · 先看答案后提交 ${attempts.filter((a) => a.skipped_before_submit && a.attempt_count > 0).length} 句</p>
      ${missingFirst ? '<p class="rs-notice">部分首次明细未返回，暂不显示分类正确率。</p>' : rates.map((g) => `<div class="summary-group"><span>${escapeHtml(config.marking.groups[g.key])}</span><progress max="100" value="${g.rate}"></progress><strong>${Math.round(g.rate)}%</strong><span>${g.matched + g.partial * .5}/${g.required}</span></div>`).join("")}
      ${weakest ? (weakest.rate < 100 ? `<p>本篇最需要练习：<strong>${escapeHtml(config.marking.groups[weakest.key])}</strong></p>` : "<p>本篇已核对项目全部一致。</p>") : ""}</section>
      <section class="module"><div class="module-label">${scored.length ? "回看得分最低的 5 句" : "逐句回看"}</div><div class="summary-sentences">${scored.sort((a, b) => a.first_score - b.first_score).slice(0, 5).map((a) => {
        const index = state.passage.sentences.findIndex((s) => sentenceId(s) === String(a.sentence_id));
        return `<button class="summary-sentence" type="button" data-summary-sentence="${index}"><span class="rs-badge">${escapeHtml(a.first_score)}分</span>${escapeHtml(state.passage.sentences[index]?.sentence)}</button>`;
      }).join("") || `<p class="rs-help">${submittedCount
        ? "已保存逐句标注。这些句子暂无可自动评分的细分答案，请逐句对照解析自查；提交仍计入完成。"
        : "提交标注后，这里会列出值得回看的句子。"}</p>`}</div></section>
      <section class="module"><div class="module-label">本篇积累 · ${state.saved.length}</div><div class="expression-list">${expressionMarkup(state.saved, true)}</div></section>`;
    $(".analysis-panel").scrollTo({ top: 0 });
    if (matchMedia("(max-width: 980px)").matches) $(".analysis-panel").scrollIntoView({ block: "start", behavior: "smooth" });
  }
  function openGlossary(part) {
    const concept = glossary.concepts?.[part.concept] || glossary.concepts?.generic_phrase || {};
    const camp = concept.camp || part.camp || "structure";
    $("#gCamp").textContent = glossary.camps?.[camp] || "结构标记";
    $("#gCamp").dataset.camp = camp;
    $("#gTitle").textContent = `${part.label_zh || concept.zh || "语法成分"} · ${part.label_en || concept.en || part.role || "Structure"}`;
    $("#gDesc").textContent = concept.desc || "这是句子结构中的一个语法成分。";
    $("#gEx").textContent = concept.ex ? `例：${concept.ex}` : "";
    $("#gOverlay").hidden = false;
  }
  function bindEvents() {
    $("#articleBody").addEventListener("click", (event) => {
      const button = event.target.closest("[data-sentence-index]");
      if (button) selectSentence(Number(button.dataset.sentenceIndex), true);
    });
    $("#analysisBody").addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button || button.disabled || busy) return;
      const d = button.dataset, sentence = currentSentence();
      if (d.i !== undefined) onToken(Number(d.i));
      else if (d.tool) { tool = d.tool; anchor = null; lookupGeneration++; $("#wordPopover").hidden = true; updateTools(); renderEditor(); }
      else if (d.removeMark !== undefined) { marks.splice(Number(d.removeMark), 1); saveDraft(); renderEditor(); }
      else if (d.structureIndex !== undefined) openGlossary(sentence.structure[Number(d.structureIndex)]);
      else if (d.expressionIndex !== undefined) toggleExpression(sentence.expressions[Number(d.expressionIndex)], button);
      else if (d.savedIndex !== undefined) toggleExpression(state.saved[Number(d.savedIndex)], button, true);
      else if (d.summarySentence !== undefined) selectSentence(Number(d.summarySentence));
      else if (button.id === "saveLookup" && lookupWord) toggleExpression(lookupWord, button);
      else if (d.closeWord !== undefined) { lookupGeneration++; $("#wordPopover").hidden = true; }
      else if (d.action === "show-analysis") showDirectAnalysis(sentence);
      else if (d.action === "submit" || d.action === "skip") submit(d.action);
      else if (d.action === "redo" && !taskReadOnly()) { editing = true; marks = (state.attempts.get(sentenceId())?.result?.marks || []).map(({ label, start, end }) => ({ label, start, end })); saveDraft(); renderSentence(); }
      else if (d.action === "next") sentenceIndex + 1 < state.passage.sentences.length ? selectSentence(sentenceIndex + 1) : renderSummary();
    });
    $("#analysisBody").addEventListener("mouseover", (event) => {
      const row = event.target.closest("[data-mark-index]");
      if (!editing || !row || !$("#tokenEditor")) return;
      const mark = marks[Number(row.dataset.markIndex)];
      if (mark) $("#tokenEditor").innerHTML = marking.renderTokenLine(currentSentence().sentence, marks, { interactive: true, labels, anchor, highlight: [mark.start, mark.end] });
    });
    $("#analysisBody").addEventListener("mouseout", (event) => {
      if (event.target.closest("[data-mark-index]") && editing && $("#tokenEditor")) $("#tokenEditor").innerHTML = marking.renderTokenLine(currentSentence().sentence, marks, { interactive: true, labels, anchor });
    });
    document.querySelectorAll("[data-passage-id]").forEach((b) => b.addEventListener("click", () => loadPassage(b.dataset.passageId)));
    document.querySelectorAll("[data-study-mode]").forEach((b) => b.addEventListener("click", () => {
      if (busy) return;
      mode = b.dataset.studyMode; storage("rs-mode", mode); updateMode();
      if (state) selectSentence(sentenceIndex);
    }));
    $("#summaryButton").addEventListener("click", renderSummary);
    ["#gOverlay", "#identityOverlay"].forEach((selector) => $(selector).addEventListener("click", (event) => {
      if (event.target === event.currentTarget || event.target.closest(".g-close")) $(selector).hidden = true;
    }));
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      $("#gOverlay").hidden = true; $("#identityOverlay").hidden = true;
      lookupGeneration++;
      if ($("#wordPopover")) $("#wordPopover").hidden = true;
      if (anchor !== null && editing && !busy) { anchor = null; renderEditor(); }
    });
  }
  async function init() {
    bindEvents(); updateMode(); syncTask(taskState);
    try { glossary = await fetchJson("/api/reading-study/glossary"); } catch (_error) { /* Reading remains usable. */ }
    if (passages.length) loadPassage(passages[0].passage_id);
    else $("#articleBody").innerHTML = '<div class="loading">当前 Test 暂无可用解析。</div>';
  }
  init();
})();
