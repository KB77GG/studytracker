(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.ReadingStudyMarking = api;
})(typeof window !== "undefined" ? window : null, function () {
  "use strict";

  const COLORS = Object.freeze({
    subject: "#3b6fd8", predicate: "#d0553f",
    object: "#8a5cc7", clause: "#2f8e87", modifier: "#b07a2a"
  });
  const STATUS = Object.freeze({
    matched: { icon: "✓", text: "一致" },
    partial: { icon: "◐", text: "范围不完整或过大" },
    mislabeled: { icon: "⇄", text: "标签不一致" },
    missed: { icon: "✗", text: "漏标" },
    matched_optional: { icon: "★", text: "加分" },
    optional: { icon: "·", text: "选做" },
    context: { icon: "·", text: "参考上下文（不计分）" },
    extra: { icon: "＋", text: "多标" },
    unverified: { icon: "？", text: "未核对" }
  });

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[character]);
  }

  function labelList(labels) {
    return Array.isArray(labels) ? labels : (Array.isArray(labels?.labels) ? labels.labels : []);
  }

  function labelName(key, labels) {
    return labelList(labels).find((label) => label.key === key)?.zh || key || "参考结构";
  }

  function labelColor(key) {
    return Object.prototype.hasOwnProperty.call(COLORS, key) ? COLORS[key] : "#6c7770";
  }

  function statusText(status) {
    return Object.prototype.hasOwnProperty.call(STATUS, status) ? STATUS[status].text : "待核对";
  }

  // This expression must remain identical to the Python TOKEN_RE semantics.
  // start/end here are local UTF-16 offsets; API marks use inclusive word indexes [start, end].
  function tokenize(sentence) {
    return Array.from(String(sentence ?? "").matchAll(/[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu),
      (match, index) => ({ text: match[0], start: match.index, end: match.index + match[0].length, index }));
  }

  function validMark(mark, count) {
    return mark && Number.isInteger(mark.start) && Number.isInteger(mark.end)
      && mark.start >= 0 && mark.end >= mark.start && mark.end < count;
  }

  function markText(sentence, mark) {
    const tokens = tokenize(sentence);
    if (!validMark(mark, tokens.length)) return String(mark?.text ?? "");
    return String(sentence).slice(tokens[mark.start].start, tokens[mark.end].end);
  }

  function renderTokenLine(sentence, marks = [], opts = {}) {
    const text = String(sentence ?? "");
    const tokens = tokenize(text);
    const ranges = (Array.isArray(marks) ? marks : []).filter((mark) => validMark(mark, tokens.length));
    let cursor = 0;
    const content = tokens.map((token) => {
      const punctuation = escapeHtml(text.slice(cursor, token.start));
      cursor = token.end;
      // The widest range sits nearest the baseline; inner ranges stack above it.
      const covers = ranges.filter((mark) => mark.start <= token.index && mark.end >= token.index)
        .sort((a, b) => (b.end - b.start) - (a.end - a.start));
      const layers = covers.slice(0, 4);
      const style = layers.length ? ` style="background-image:${layers.map((mark) =>
        `linear-gradient(${labelColor(mark.label)},${labelColor(mark.label)})`).join(",")};`
        + `background-size:100% 2px;background-repeat:no-repeat;background-position:${layers.map((_, index) =>
          `0 calc(100% - ${index * 4}px)`).join(",")}"` : "";
      const anchor = opts.anchor === token.index;
      const highlight = Array.isArray(opts.highlight) && token.index >= opts.highlight[0]
        && token.index <= opts.highlight[1];
      const classes = `tok${anchor ? " is-anchor" : ""}${highlight ? " is-highlighted" : ""}`;
      const names = covers.map((mark) => labelName(mark.label, opts.labels));
      const description = `${token.text}${names.length ? ` · ${names.join("、")}` : ""}${anchor ? " · 起点" : ""}`;
      const common = `class="${classes}" data-i="${token.index}" data-layers="${layers.length}"`
        + ` title="${escapeHtml(description)}"${style}`;
      if (opts.interactive) {
        return `${punctuation}<button type="button" ${common} aria-pressed="${anchor}">${escapeHtml(token.text)}</button>`;
      }
      return `${punctuation}<span ${common}>${escapeHtml(token.text)}</span>`;
    }).join("");
    return `<div class="rs-token-line${opts.interactive ? " rs-token-line-interactive" : ""}">${content}${escapeHtml(text.slice(cursor))}</div>`;
  }

  function renderMarkList(sentence, marks = [], labels = [], opts = {}) {
    if (!marks.length) return '<p class="rs-empty-marks">还没有标注。先选择标签，再点起始词和结束词。</p>';
    const rows = marks.map((mark, index) => ({ mark, index }))
      .sort((a, b) => a.mark.start - b.mark.start || b.mark.end - a.mark.end);
    return `<ul class="rs-mark-list">${rows.map(({ mark, index }) => `
      <li class="rs-mark-item" data-mark-index="${index}">
        <span class="rs-label-chip" style="--label-color:${labelColor(mark.label)}">${escapeHtml(labelName(mark.label, labels))}</span>
        <span class="rs-mark-text">${escapeHtml(markText(sentence, mark))}</span>
        ${opts.editable === false ? "" : `<button class="rs-mark-remove" type="button" data-remove-mark="${index}" aria-label="删除${escapeHtml(labelName(mark.label, labels))}标注">✕</button>`}
      </li>`).join("")}</ul>`;
  }

  function scoreClass(score) {
    if (score === null || score === undefined || !Number.isFinite(Number(score))) return "rs-score-neutral";
    return Number(score) >= 80 ? "rs-score-good" : Number(score) >= 50 ? "rs-score-mid" : "rs-score-low";
  }

  function groupEntries(config = {}) {
    const names = config.groups || { trunk: "主干", clause: "从句", modifier: "修饰" };
    const order = [...new Set([...labelList(config).map((label) => label.group),
      "trunk", "clause", "modifier", ...Object.keys(names)])];
    return order.filter((key) => Object.prototype.hasOwnProperty.call(names, key)).map((key) => [key, names[key]]);
  }

  function groupProgress(groups = {}, labels = {}) {
    return `<div class="rs-group-progress">${groupEntries(labels).map(([key, name]) => {
      const group = groups[key] || {};
      const required = Number(group.required) || 0;
      if (required <= 0) return "";
      const credit = (Number(group.matched) || 0) + (Number(group.partial) || 0) / 2;
      const percentage = Math.max(0, Math.min(100, credit / required * 100));
      return `<div class="rs-group-row"><span>${escapeHtml(name)}</span><span>${escapeHtml(credit)} / ${escapeHtml(required)}</span>
        <div class="rs-group-track" role="progressbar" aria-label="${escapeHtml(name)}" aria-valuemin="0" aria-valuemax="${escapeHtml(required)}" aria-valuenow="${escapeHtml(Math.min(required, credit))}"><span style="width:${percentage}%"></span></div></div>`;
    }).join("")}</div>`;
  }

  function differenceRow(item, result, sentence, labels) {
    const status = Object.prototype.hasOwnProperty.call(STATUS, item.status) ? item.status : "context";
    const info = STATUS[status];
    const name = labelName(item.label, labels);
    const text = item.text || markText(sentence, item);
    const studentMark = Number.isInteger(item.mark) ? result.marks?.[item.mark] : null;
    const studentText = studentMark?.text || (studentMark ? markText(sentence, studentMark) : "");
    let description;
    switch (status) {
      case "partial":
        description = `${name} · 范围不完整或过大：你标的是「${studentText}」，参考是「${text}」`;
        break;
      case "mislabeled":
        description = `你标成了「${labelName(item.student_label || studentMark?.label, labels)}」，参考是「${name}」：「${text}」`;
        break;
      case "matched_optional": description = `加分 · 你还标对了${name}「${text}」`; break;
      case "missed": description = `漏标 · ${name}「${text}」`; break;
      case "extra": description = `多标 · ${name}「${text}」：参考答案没有这一项`; break;
      case "unverified": description = `未核对 · ${name}「${text}」：在参考主句范围内`; break;
      default: description = `${name} · ${info.text}「${text}」`;
    }
    return `<li class="rs-difference rs-difference-${status}"><span class="rs-status-icon" aria-hidden="true">${info.icon}</span><span>${escapeHtml(description)}</span></li>`;
  }

  function renderComparison(result, sentence, labels = []) {
    if (!result || !result.summary) return '<div class="rs-comparison">暂无对照结果。</div>';
    const summary = result.summary;
    const reference = Array.isArray(result.reference) ? result.reference : [];
    const marks = Array.isArray(result.marks) ? result.marks : [];
    const score = summary.score;
    const optional = reference.filter((item) => item.status === "optional");
    const context = reference.filter((item) => item.status === "context"
      && ["main_clause", "coordinate_clause", "existential_clause", "reporting_clause", "cleft", "inversion"].includes(item.concept));
    const contextText = context.map((item) => item.text || markText(sentence, item)).filter(Boolean).join("；");
    const warning = summary.trunk_verifiable === false ? `<p class="rs-comparison-note">本句参考答案没有细分主干，请对照主句自查。${contextText ? `参考答案只标了整个主句「${escapeHtml(contextText)}」，主谓宾请对照自查。` : ""}</p>` : "";
    return `<section class="rs-comparison" aria-label="标注对照">
      <div class="rs-comparison-head"><h3 class="${scoreClass(score)}">${score == null ? "本句没有可自动核对的项目" : `本句得分 ${escapeHtml(score)}`}</h3></div>
      ${warning}${groupProgress(summary.groups, labels)}
      <div class="rs-comparison-line"><h4>我的标注</h4>${renderTokenLine(sentence, marks, { labels })}</div>
      <div class="rs-comparison-line"><h4>参考答案</h4>${renderTokenLine(sentence, reference.filter((item) => item.label), { labels })}</div>
      <ul class="rs-differences">${reference.filter((item) => !["optional", "context"].includes(item.status))
        .map((item) => differenceRow(item, result, sentence, labels)).join("")}${marks.filter((item) => ["extra", "unverified"].includes(item.status))
        .map((item) => differenceRow(item, result, sentence, labels)).join("")}</ul>
      ${optional.length ? `<details class="rs-optional"><summary>参考答案还细分了 ${optional.length} 处（选做）</summary><ul class="rs-differences">${optional.map((item) => differenceRow(item, result, sentence, labels)).join("")}</ul></details>` : ""}
    </section>`;
  }

  return Object.freeze({
    COLORS, STATUS, escapeHtml, tokenize, labelColor, labelName, statusText,
    markText, renderTokenLine, renderMarkList, scoreClass, groupEntries, groupProgress, renderComparison
  });
});
