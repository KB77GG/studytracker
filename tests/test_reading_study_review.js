const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../static/js/reading_study_review.js"), "utf8");
const comparisons = [];
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[char]);
const sandbox = {
  module: { exports: {} },
  require: () => ({
    escapeHtml,
    groupEntries: require("../static/js/reading_study_marking.js").groupEntries,
    renderComparison(result, sentence, labels) {
      comparisons.push({ result, sentence, labels });
      return `<div class="comparison">${escapeHtml(result.summary.score)}</div>`;
    }
  })
};
vm.runInNewContext(source, sandbox);
const review = sandbox.module.exports;
const result = (score) => ({ summary: { score }, marks: [] });
const labels = [{ key: "subject", zh: "主语" }];

test("teacher opens the first submission, with a latest toggle only when results differ", () => {
  comparisons.length = 0;
  const first = result(25);
  const latest = result(100);
  const html = review.renderSentences([{
    sentence: "Some birds fly.", translation: "鸟会飞。", paragraph_label: "A",
    attempt: { first_score: 25, first_result: first, result: latest, attempt_count: 2, skipped_before_submit: true }
  }], labels);
  assert.equal(comparisons.length, 1);
  assert.equal(comparisons[0].result, first);
  assert.equal(comparisons[0].labels, labels);
  assert.match(html, /首次 25 分/);
  assert.match(html, /先看答案/);
  assert.match(html, /提交 2 次/);
  assert.match(html, /看最近一次/);
  assert.equal(review.hasLatestResult({ first_result: first, result: JSON.parse(JSON.stringify(first)) }), false);
});

test("unanswered, skipped and submitted without automatic score remain distinct", () => {
  const html = review.renderSentences([
    { sentence: "One", attempt: null },
    { sentence: "Two", attempt: { status: "skipped", attempt_count: 0 } },
    { sentence: "Three", attempt: { first_score: null, first_result: result(null), result: result(null), attempt_count: 1 } }
  ], labels);
  assert.match(html, /未作答/);
  assert.match(html, /已跳过/);
  assert.match(html, /本句跳过了标注/);
  assert.match(html, /首次 暂无自动分数/);
  assert.doesNotMatch(html, /看最近一次/);
});

test("student search filters by name and keeps active selection accessible", () => {
  const html = review.renderStudents([
    { id: 1, name: "Alice", sentence_count: 3, passage_count: 1 },
    { id: 2, name: "Bob", sentence_count: 4, passage_count: 2 }
  ], " ALI ", "1");
  assert.match(html, /Alice/);
  assert.doesNotMatch(html, /Bob/);
  assert.match(html, /aria-pressed="true"/);
  assert.match(html, /3 句 · 1 篇/);
  assert.match(review.renderStudents([], "unknown", null), /没有匹配的学生/);
});

test("naive UTC activity timestamps display Beijing time across the date boundary", () => {
  const html = review.renderStudents([{ id: 1, name: "Example",
    last_activity: "2026-12-09T20:30:00.123456" }], "", null);
  assert.match(html, /最近 2026-12-10 04:30/);
  for (const last_activity of ["2026-12-09T20:30:00Z", "2026-12-10T04:30:00+08:00"]) {
    const explicit = review.renderStudents([{ id: 1, name: "Example", last_activity }], "", null);
    assert.match(explicit, /最近 2026-12-10 04:30/);
  }
});

test("missing or invalid activity timestamps have explicit safe fallbacks", () => {
  assert.match(review.renderStudents([{ id: 1, name: "Example" }], "", null), /暂无活动/);
  const html = review.renderStudents([{ id: 1, name: "Example", last_activity: "<bad date>" }], "", null);
  assert.match(html, /时间未知/);
  assert.doesNotMatch(html, /bad date/);
});

test("all teacher text and identifiers are escaped", () => {
  const unsafe = '<script>alert("x")</script>';
  const html = review.renderStudents([{ id: unsafe, name: unsafe }], "", null)
    + review.renderPassages([{ passage_id: unsafe, title: unsafe, test_id: unsafe,
      groups: { trunk: { required: 1, rate: 50 } } }], { groups: { trunk: unsafe } })
    + review.renderSentences([{ sentence: unsafe, paragraph_label: unsafe, translation: unsafe }], labels)
    + review.renderSaved([{ text: unsafe, meaning_zh: unsafe, sentence_id: unsafe }]);
  assert.doesNotMatch(html, /<script>/);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /data-review-student="<script>/);
});

test("passage summary separates submissions from skipped sentences and uses verifiable group rates", () => {
  const html = review.renderPassages([{
    passage_id: "p1", title: "Title", test_id: "test1", sentence_count: 10,
    submitted: 3, skipped: 2, first_average: 65, saved_count: 4,
    groups: { trunk: { required: 2, rate: 75 }, clause: { required: 0, rate: null } }
  }], { groups: { trunk: "主干", clause: "从句" } });
  assert.match(html, /已提交 3\/10 句/);
  assert.match(html, /仅看解析 2 句 · 不计完成/);
  assert.doesNotMatch(html, /已完成 5\/10/);
  assert.match(html, /首次平均 65 分/);
  assert.match(html, /主干 75%/);
  assert.doesNotMatch(html, /从句/);
  assert.match(html, /积累 4 条/);
});

function documentFixture() {
  const nodes = new Map();
  return {
    querySelector(selector) {
      if (!nodes.has(selector)) nodes.set(selector, {
        innerHTML: "", textContent: "", value: "", listeners: {},
        addEventListener(name, callback) { this.listeners[name] = callback; }
      });
      return nodes.get(selector);
    }
  };
}

test("late student responses cannot overwrite the newly selected student", async () => {
  const document = documentFixture();
  const pending = new Map();
  const fetch = async (url) => {
    if (url.endsWith("/students")) return { ok: true, json: async () => ({ students: [] }) };
    return new Promise((resolve) => pending.set(url, resolve));
  };
  const controller = review.init(document, fetch, { marking: { labels } });
  await controller.ready;
  const one = controller.selectStudent(1);
  const two = controller.selectStudent(2);
  pending.get("/api/reading-study/review/students/2")({ ok: true,
    json: async () => ({ student: { id: 2, name: "Second" }, passages: [] }) });
  await two;
  pending.get("/api/reading-study/review/students/1")({ ok: true,
    json: async () => ({ student: { id: 1, name: "First" }, passages: [] }) });
  await one;
  assert.equal(document.querySelector("#reviewTitle").textContent, "Second · 精读记录");
});

test("a late passage response cannot reveal the previous student's detail", async () => {
  const document = documentFixture();
  let resolvePassage;
  const fetch = async (url) => {
    if (url.endsWith("/students")) return { ok: true, json: async () => ({ students: [] }) };
    if (url.includes("/passages/")) return new Promise((resolve) => { resolvePassage = resolve; });
    return { ok: true, json: async () => ({ student: { id: url.endsWith("/1") ? 1 : 2, name: url.endsWith("/1") ? "First" : "Second" }, passages: [] }) };
  };
  const controller = review.init(document, fetch, { marking: { labels } });
  await controller.ready;
  await controller.selectStudent(1);
  const oldPassage = controller.selectPassage("p1");
  await controller.selectStudent(2);
  resolvePassage({ ok: true, json: async () => ({ student: { id: 1, name: "First" }, passage: { title: "Private old detail" }, sentences: [], saved: [] }) });
  await oldPassage;
  assert.equal(document.querySelector("#reviewTitle").textContent, "Second · 精读记录");
  assert.doesNotMatch(document.querySelector("#reviewBody").innerHTML, /Private old detail/);
});

test("teacher task cards separate each assignment and do not count skipped sentences", () => {
  const html = review.renderTasks([{ id: 42, date: "2026-12-10", title: "<Assigned>",
    total_count: 8, submitted_count: 3, skipped_count: 2, status_label: "进行中" }]);
  assert.match(html, /data-review-task="42"/);
  assert.match(html, /逐句提交 3\/8 句/);
  assert.match(html, /仅看解析 2 句 · 不计完成/);
  assert.match(html, /&lt;Assigned&gt;/);
});

test("teacher chooses an assignment to load its task-scoped detail", async () => {
  const document = documentFixture();
  const urls = [];
  const fetch = async (url) => {
    urls.push(url);
    const data = url.endsWith("/students") ? { students: [] }
      : url.includes("/tasks/") ? { student: { id: 1, name: "Synthetic" }, passage: { title: "Frozen" },
        task: { date: "2026-12-10", submitted_count: 1, total_count: 8 }, sentences: [], saved: [] }
      : { student: { id: 1, name: "Synthetic" }, passages: [], tasks: [] };
    return { ok: true, json: async () => data };
  };
  const controller = review.init(document, fetch, { marking: { labels } });
  await controller.ready;
  await controller.selectStudent(1);
  await controller.selectPassage(null, 42);
  assert.equal(urls.at(-1), "/api/reading-study/review/students/1/tasks/42");
  assert.match(document.querySelector("#reviewSubtitle").textContent, /本次任务已提交 1\/8/);
});

test("task review deep link selects only a visible student's own assignment", async () => {
  const document = documentFixture();
  const urls = [];
  const fetch = async (url) => {
    urls.push(url);
    let data;
    if (url.endsWith("/students")) data = { students: [{ id: 1, name: "First" }, { id: 2, name: "Second" }] };
    else if (url.includes("/tasks/")) data = { student: { id: 2, name: "Second" }, passage: { title: "Chosen task" },
      task: { date: "2026-12-10", submitted_count: 0, total_count: 2 }, sentences: [], saved: [] };
    else data = { student: { id: 2, name: "Second" }, passages: [], tasks: [{ id: 42, total_count: 2 }] };
    return { ok: true, json: async () => data };
  };
  const controller = review.init(document, fetch, { marking: { labels }, studentId: 2, taskId: 42 });
  await controller.ready;
  assert.equal(urls.at(-1), "/api/reading-study/review/students/2/tasks/42");
  assert.match(document.querySelector("#reviewTitle").textContent, /Chosen task/);
  const other = review.init(documentFixture(), fetch, { marking: { labels }, studentId: 999, taskId: 43 });
  await other.ready;
  assert.ok(!urls.some((url) => url.includes("/tasks/43")));
});
