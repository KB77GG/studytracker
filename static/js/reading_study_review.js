(function (root, factory) {
  "use strict";
  const api = factory(typeof module === "object" && module.exports
    ? require("./reading_study_marking.js") : root.ReadingStudyMarking);
  if (typeof module === "object" && module.exports) module.exports = api;
  else {
    root.ReadingStudyReview = api;
    api.init(root.document, root.fetch.bind(root), root.READING_STUDY_REVIEW_CONFIG || {});
  }
})(typeof window === "undefined" ? globalThis : window, function (marking) {
  "use strict";
  const escapeHtml = marking.escapeHtml;
  const count = (value) => Math.max(0, Number(value) || 0);
  function timeText(value) {
    if (!value) return "暂无活动";
    const raw = String(value).replace(" ", "T");
    // TimestampMixin stores naive UTC; explicit offsets from future APIs remain respected.
    const date = new Date(/[zZ]$|[+-]\d{2}:?\d{2}$/.test(raw) ? raw : `${raw}Z`);
    if (!Number.isFinite(date.getTime())) return "时间未知";
    const parts = Object.fromEntries(new Intl.DateTimeFormat("zh-CN", {
      timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23"
    }).formatToParts(date).map((part) => [part.type, part.value]));
    return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
  }
  const scoreText = (value) => value == null ? "暂无自动分数" : `${value} 分`;

  function scoreBadge(score, prefix = "首次") {
    const tone = score == null ? "neutral" : Number(score) >= 80 ? "good" : Number(score) >= 50 ? "warn" : "low";
    return `<span class="review-badge ${tone}">${escapeHtml(prefix)} ${escapeHtml(scoreText(score))}</span>`;
  }

  function renderStudents(students, query, selectedId) {
    const search = String(query || "").trim().toLocaleLowerCase();
    const visible = students.filter((student) => String(student.name || "").toLocaleLowerCase().includes(search));
    if (!visible.length) return `<div class="loading">${search ? "没有匹配的学生。" : "暂无可查看的学生记录。"}</div>`;
    return visible.map((student) => `
      <button class="review-student${String(student.id) === String(selectedId) ? " active" : ""}" type="button"
        data-review-student="${escapeHtml(student.id)}" aria-pressed="${String(student.id) === String(selectedId)}">
        <strong>${escapeHtml(student.name)}</strong>
        <span class="review-student-meta">${count(student.sentence_count)} 句 · ${count(student.passage_count)} 篇</span>
        <span class="review-student-meta">最近 ${escapeHtml(timeText(student.last_activity))}</span>
      </button>`).join("");
  }

  function renderGroups(groups, config) {
    return marking.groupEntries(config).map(([key, title]) => {
      const group = groups?.[key];
      if (!group || !count(group.required)) return "";
      const rate = group.rate == null ? "—" : `${Math.round(Number(group.rate))}%`;
      return `<span>${escapeHtml(title)} ${escapeHtml(rate)}</span>`;
    }).join("");
  }

  function renderPassages(passages, config) {
    if (!passages.length) return '<div class="loading">这位学生还没有精读记录。</div>';
    return `<div class="review-passage-grid">${passages.map((passage) => `
      <button class="module review-passage" type="button" data-review-passage="${escapeHtml(passage.passage_id)}">
        <span class="eyebrow">${escapeHtml(passage.test_id)}</span>
        <strong class="review-passage-title">${escapeHtml(passage.title || passage.passage_id)}</strong>
        <span class="review-metrics">
          <span>已提交 ${count(passage.submitted)}/${count(passage.sentence_count)} 句</span>
          <span>仅看解析 ${count(passage.skipped)} 句 · 不计完成</span>
          <span>首次平均 ${escapeHtml(scoreText(passage.first_average))}</span>
          <span>积累 ${count(passage.saved_count)} 条</span>
        </span>
        <span class="review-groups">${renderGroups(passage.groups, config)}</span>
        <span class="review-student-meta">最近 ${escapeHtml(timeText(passage.last_activity))} · 查看逐句记录 →</span>
      </button>`).join("")}</div>`;
  }

  function hasLatestResult(attempt) {
    return Boolean(attempt?.first_result && attempt?.result
      && JSON.stringify(attempt.first_result) !== JSON.stringify(attempt.result));
  }

  function renderTasks(tasks) {
    if (!tasks.length) return "";
    return `<section><h3>按布置任务查看</h3><div class="review-passage-grid">${tasks.map((task) => `
      <button class="module review-passage" type="button" data-review-task="${escapeHtml(task.id)}">
        <span class="eyebrow">${escapeHtml(task.date || "")} · ${escapeHtml(task.status_label || "")}</span>
        <strong class="review-passage-title">${escapeHtml(task.title || "阅读精读")}</strong>
        <span class="review-metrics"><span>逐句提交 ${count(task.submitted_count)}/${count(task.total_count)} 句</span>
          <span>仅看解析 ${count(task.skipped_count)} 句 · 不计完成</span></span>
        <span class="review-student-meta">查看本次任务记录 →</span>
      </button>`).join("")}</div></section><h3>按文章查看累计记录</h3>`;
  }

  function renderSaved(saved) {
    return `<section class="module"><h3 class="module-label">本篇积累 · ${saved.length} 条</h3>
      <div class="expression-list">${saved.length ? saved.map((item) => `
        <div class="expression-row"><div>
          <div class="expression-text">${escapeHtml(item.text)}</div>
          <div class="expression-meaning">${escapeHtml(item.meaning_zh)}</div>
          <div class="review-student-meta">${escapeHtml(item.sentence_id || "")}</div>
        </div></div>`).join("") : '<div class="empty-expression">本篇暂无积累。</div>'}</div></section>`;
  }

  function renderSentences(sentences, labels) {
    return sentences.map((sentence, index) => {
      const attempt = sentence.attempt;
      const firstResult = attempt?.first_result;
      const badge = !attempt ? '<span class="review-badge neutral">未作答</span>'
        : firstResult ? scoreBadge(attempt.first_score)
          : '<span class="review-badge neutral">已跳过</span>';
      return `<details class="module review-sentence" data-review-sentence="${index}">
        <summary>
          <span class="review-sentence-heading"><span class="eyebrow">${escapeHtml(sentence.paragraph_label || "")} · ${index + 1}</span>${badge}</span>
          <span class="original">${escapeHtml(sentence.sentence)}</span>
          <span class="review-sentence-meta">${attempt?.skipped_before_submit ? '<span class="review-badge warn">先看答案</span>' : ""}
            <span>提交 ${count(attempt?.attempt_count)} 次</span><span>展开对照 ▾</span></span>
        </summary>
        <p class="translation">${escapeHtml(sentence.translation)}</p>
        ${hasLatestResult(attempt) ? `<div class="mode-switch review-result-switch" aria-label="选择提交记录">
          <button class="mode active" type="button" data-result-version="first" aria-pressed="true">首次结果</button>
          <button class="mode" type="button" data-result-version="latest" aria-pressed="false">看最近一次</button>
        </div>` : ""}
        <div class="review-result">${firstResult ? marking.renderComparison(firstResult, sentence.sentence, labels)
          : `<p class="review-note">${attempt ? "本句跳过了标注，尚无提交结果。" : "本句尚未作答。"}</p>`}</div>
      </details>`;
    }).join("");
  }

  function init(document, fetch, config) {
    const $ = (selector) => document.querySelector(selector);
    if (!$("#reviewBody")) return;
    const labels = config.marking?.labels || [];
    let students = [];
    let studentId = config.studentId == null ? null : String(config.studentId);
    let initialTaskId = config.taskId;
    let summary = null;
    let detail = null;
    let requestVersion = 0;
    let listVersion = 0;

    async function fetchJson(url) {
      const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
      if (response.status === 401) throw new Error("登录已失效，请重新登录后刷新。");
      if (response.status === 403) throw new Error("没有权限查看这些精读记录。");
      if (!response.ok) throw new Error("记录暂时加载失败，请重试。");
      return response.json();
    }

    function renderStudentList() {
      $("#reviewStudents").innerHTML = renderStudents(students, $("#reviewSearch").value, studentId);
    }

    function showError(error, retry) {
      $("#reviewBody").innerHTML = `<div class="loading" role="alert">${escapeHtml(error.message || "网络暂不可用，请重试。")}
        <p><button class="passage-tab" type="button" data-review-retry>重试</button></p></div>`;
      $("[data-review-retry]").addEventListener("click", retry);
    }

    function showSummary() {
      requestVersion += 1;
      detail = null;
      $("#reviewTitle").textContent = `${summary.student.name} · 精读记录`;
      $("#reviewSubtitle").textContent = "首次正确率按可核对项汇总；先看答案的句子会单独标记。";
      $("#reviewBody").innerHTML = renderTasks(summary.tasks || [])
        + renderPassages(summary.passages || [], config.marking || {});
    }

    async function selectStudent(id) {
      const version = ++requestVersion;
      studentId = String(id);
      summary = null;
      detail = null;
      renderStudentList();
      $("#reviewTitle").textContent = "正在加载精读记录…";
      $("#reviewSubtitle").textContent = "";
      $("#reviewBody").innerHTML = '<div class="loading">正在加载篇章…</div>';
      try {
        const data = await fetchJson(`/api/reading-study/review/students/${encodeURIComponent(id)}`);
        if (version !== requestVersion) return;
        summary = data;
        showSummary();
      } catch (error) {
        if (version === requestVersion) showError(error, () => selectStudent(id));
      }
    }

    async function selectPassage(passageId, taskId = null) {
      const version = ++requestVersion;
      const id = studentId;
      detail = null;
      $("#reviewBody").innerHTML = '<div class="loading">正在加载逐句记录…</div>';
      try {
        const target = taskId == null ? `passages/${encodeURIComponent(passageId)}` : `tasks/${encodeURIComponent(taskId)}`;
        const data = await fetchJson(`/api/reading-study/review/students/${encodeURIComponent(id)}/${target}`);
        if (version !== requestVersion) return;
        detail = data;
        $("#reviewTitle").textContent = `${data.student.name} · ${data.passage.title || data.passage.passage_title || passageId}`;
        $("#reviewSubtitle").textContent = data.task
          ? `${data.task.date} · 本次任务已提交 ${count(data.task.submitted_count)}/${count(data.task.total_count)} 句；看解析或跳过不计完成。`
          : data.passage.test_id || "";
        $("#reviewBody").innerHTML = `<div class="review-actions"><button class="passage-tab" type="button" data-review-back>← 返回篇章列表</button></div>
          ${renderSentences(data.sentences || [], labels)}${renderSaved(data.saved || [])}`;
      } catch (error) {
        if (version === requestVersion) showError(error, () => selectPassage(passageId, taskId));
      }
    }

    async function loadStudents() {
      const version = ++listVersion;
      requestVersion += 1;
      summary = null;
      detail = null;
      students = [];
      $("#reviewStudents").innerHTML = '<div class="loading">正在加载学生…</div>';
      $("#reviewTitle").textContent = "选择学生查看记录";
      $("#reviewSubtitle").textContent = "以首次提交为主，保留最近一次重做结果。";
      $("#reviewBody").innerHTML = '<div class="loading">请从左侧选择一名学生。</div>';
      try {
        const data = await fetchJson("/api/reading-study/review/students");
        if (version !== listVersion) return;
        students = Array.isArray(data.students) ? data.students : [];
        const selected = students.find((student) => String(student.id) === studentId) || students[0];
        studentId = selected ? String(selected.id) : null;
        renderStudentList();
        if (selected) {
          await selectStudent(selected.id);
          if (initialTaskId && studentId === String(config.studentId)
              && String(summary?.student?.id) === studentId
              && summary?.tasks?.some((task) => String(task.id) === String(initialTaskId))) {
            const taskId = initialTaskId;
            initialTaskId = null;
            await selectPassage(null, taskId);
          }
        }
      } catch (error) {
        if (version !== listVersion) return;
        $("#reviewStudents").innerHTML = '<div class="loading">学生列表加载失败。</div>';
        showError(error, loadStudents);
      }
    }

    $("#reviewSearch").addEventListener("input", renderStudentList);
    $("#reviewRefresh").addEventListener("click", loadStudents);
    $("#reviewStudents").addEventListener("click", (event) => {
      const button = event.target.closest("[data-review-student]");
      if (button) selectStudent(button.dataset.reviewStudent);
    });
    $("#reviewBody").addEventListener("click", (event) => {
      const task = event.target.closest("[data-review-task]");
      if (task) return void selectPassage(null, task.dataset.reviewTask);
      const passage = event.target.closest("[data-review-passage]");
      if (passage) return void selectPassage(passage.dataset.reviewPassage);
      if (event.target.closest("[data-review-back]") && summary) return showSummary();
      const toggle = event.target.closest("[data-result-version]");
      if (!toggle || !detail) return;
      const row = toggle.closest("[data-review-sentence]");
      const sentence = detail.sentences[Number(row.dataset.reviewSentence)];
      const latest = toggle.dataset.resultVersion === "latest";
      const result = latest ? sentence.attempt.result : sentence.attempt.first_result;
      row.querySelector(".review-result").innerHTML = marking.renderComparison(result, sentence.sentence, labels);
      row.querySelectorAll("[data-result-version]").forEach((button) => {
        const active = button === toggle;
        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", String(active));
      });
    });
    return { ready: loadStudents(), selectStudent, selectPassage, loadStudents };
  }

  return { init, renderStudents, renderPassages, renderTasks, renderSentences, renderSaved, hasLatestResult };
});
