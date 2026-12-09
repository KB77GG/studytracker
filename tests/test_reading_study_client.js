const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const marking = require("../static/js/reading_study_marking.js");

const clientSource = fs.readFileSync(path.join(__dirname, "../static/js/reading_study.js"), "utf8");
// Expose the real client functions only inside this VM; the shipped script needs no test hooks.
const source = clientSource.replace(/\n  init\(\);\n\}\)\(\);\s*$/, `
  window.testClient = {
    toggleExpression, submit, selectSentence, renderSummary, showDirectAnalysis,
    loadPassage, saveDraft, draftKey, syncTask,
    getTask() { return taskState; }, getMode() { return mode; },
    setMode(value) { mode = value; },
    setState(value) { state = value; passageId = value.passage.passage_id; sentenceIndex = 0;
      marks = [{ label: "subject", start: 0, end: 0 }]; editing = true; },
    getState() { return state; }
  };
})();`);
assert.notEqual(source, clientSource, "client entry point must be replaced for isolated tests");

function button() {
  const classes = new Set();
  return { id: "", dataset: { expressionIndex: "0" }, disabled: false, textContent: "＋ 加入表达库",
    classList: { toggle(name, active) { active ? classes.add(name) : classes.delete(name); } },
    setAttribute() {}, style: { setProperty() {} }, classes };
}

function fixture(fetch, task = null, mobile = false) {
  const nodes = new Map();
  let liveButtons = [];
  const document = {
    querySelector(selector) {
      if (selector === "#saveLookup") return null;
      if (!nodes.has(selector)) nodes.set(selector, {
        innerHTML: "", textContent: "", hidden: false, disabled: false,
        scrollTo() {}, scrollIntoView() { this.scrolledIntoView = true; }, addEventListener() {}
      });
      return nodes.get(selector);
    },
    querySelectorAll(selector) {
      return selector === "[data-expression-index]" ? liveButtons : [];
    },
    addEventListener() {}
  };
  const window = { ReadingStudyMarking: marking, confirm: () => true,
    READING_STUDY_CONFIG: { sourceKind: "reading_test", passages: [], task, taskToken: task ? "task-secret" : "", marking: {
      labels: [{ key: "subject", zh: "主语", group: "trunk" }], groups: { trunk: "主干" }
    } } };
  const storage = new Map([["rs-mode", task ? "read" : "practice"]]);
  vm.runInNewContext(source, { window, document, fetch, URLSearchParams,
    localStorage: { getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value), removeItem: (key) => storage.delete(key) },
    matchMedia: () => ({ matches: mobile }) });
  const item = { text: "Birds", meaning_zh: "鸟" };
  const state = {
    passage: { passage_id: "p1", sentences: [
      { id: "s1", sentence: "Birds sing.", translation: "鸟儿鸣唱。", paragraph_label: "A",
        structure: [{ text: "Birds", role: "subject", concept: "subject", level: 1,
          label_zh: "主语", label_en: "Subject" }], difficult_points: ["sing 是谓语。"], expressions: [item] },
      { id: "s2", sentence: "Birds fly.", translation: "鸟儿飞翔。", paragraph_label: "A",
        structure: [{ text: "fly", role: "verb_phrase", concept: "verb_phrase", level: 1,
          label_zh: "谓语", label_en: "Predicate" }], difficult_points: ["fly 是谓语。"], expressions: [item] }
    ] }, student: null, progressLoaded: true, attempts: new Map(), saved: [],
    savedTexts: new Set(), savingExpressions: new Set()
  };
  window.testClient.setState(state);
  return { client: window.testClient, state, item, document, storage,
    setLiveButtons(buttons) { liveButtons = buttons; } };
}

const response = (data) => ({ ok: true, json: async () => data });
const savedItems = () => response({ saved: ["birds"], items: [
  { text: "Birds", normalized_text: "birds", meaning_zh: "鸟", sentence_id: "s1" }
] });

test("saving while changing sentence updates the live expression button", async () => {
  let resolveSave;
  const page = fixture((url, options) => options.method === "POST"
    ? new Promise((resolve) => { resolveSave = resolve; }) : Promise.resolve(savedItems()));
  const oldButton = button();
  page.setLiveButtons([oldButton]);
  const pending = page.client.toggleExpression(page.item, oldButton);
  assert.equal(oldButton.disabled, true);
  page.client.selectSentence(1);
  const currentButton = button();
  page.setLiveButtons([currentButton]);
  resolveSave(response({ saved: true }));
  await pending;
  assert.equal(page.state.savedTexts.has("birds"), true);
  assert.equal(currentButton.textContent, "✓ 已加入");
  assert.equal(currentButton.classes.has("saved"), true);
  assert.equal(currentButton.disabled, false);
  assert.equal(page.state.saved[0].sentence_id, "s1", "save keeps its original source sentence");
});

test("same-expression clicks from different views share one in-flight request", async () => {
  let resolveSave;
  let requests = 0;
  const page = fixture((url, options) => {
    if (options.method !== "POST") return Promise.resolve(savedItems());
    requests += 1;
    return new Promise((resolve) => { resolveSave = resolve; });
  });
  const original = button();
  const repeated = button();
  page.setLiveButtons([original]);
  const pending = page.client.toggleExpression(page.item, original);
  page.client.selectSentence(1);
  page.setLiveButtons([repeated]);
  await page.client.toggleExpression(page.item, repeated);
  assert.equal(requests, 1);
  resolveSave(response({ saved: true }));
  await pending;
  assert.equal(page.state.saved.length, 1);
  assert.equal(repeated.textContent, "✓ 已加入");
});

test("a failed save re-enables the current button and preserves saved state", async () => {
  let rejectSave;
  const page = fixture(() => new Promise((_resolve, reject) => { rejectSave = reject; }));
  const original = button();
  const pending = page.client.toggleExpression(page.item, original);
  page.client.selectSentence(1);
  const current = button();
  page.setLiveButtons([current]);
  rejectSave(new Error("offline"));
  await pending;
  assert.equal(current.disabled, false);
  assert.equal(current.textContent, "＋ 加入表达库");
  assert.equal(page.state.saved.length, 0);
  assert.equal(page.state.savingExpressions.size, 0);
  assert.match(page.document.querySelector("#pageNotice").textContent, /操作失败/);
});

test("all mutations wait for the authoritative list, including another expression", async () => {
  let resolveList;
  let requests = 0;
  const page = fixture(async (url, options) => {
    if (options.method === "POST") { requests += 1; return response({ saved: true }); }
    assert.match(url, /passage_id=p1/);
    return new Promise((resolve) => { resolveList = resolve; });
  });
  const pending = page.client.toggleExpression(page.item, button());
  await new Promise((resolve) => setImmediate(resolve));
  await page.client.toggleExpression({ text: "Flocks", meaning_zh: "鸟群" }, button());
  assert.equal(requests, 1, "another mutation cannot invalidate the pending list response");
  assert.equal(page.state.savingExpressions.size, 1);
  resolveList(savedItems());
  await pending;
  assert.equal(page.state.savingExpressions.size, 0);
  assert.equal(page.state.saved.length, 1);
});

test("a word saved in another passage is not invented in this passage's summary", async () => {
  const requests = [];
  const page = fixture(async (url, options) => {
    requests.push({ url, method: options.method || "GET" });
    return options.method === "POST" ? response({ saved: true }) : response({ saved: [], items: [] });
  });
  const current = button();
  page.setLiveButtons([current]);
  await page.client.toggleExpression(page.item, current);
  assert.equal(requests.length, 2);
  assert.equal(requests[1].url, "/api/reading-study/expressions?passage_id=p1");
  assert.equal(page.state.saved.length, 0);
  assert.equal(page.state.savedTexts.has("birds"), true, "the known global save still shows joined");
  assert.equal(current.textContent, "✓ 已加入");
  page.client.renderSummary();
  assert.match(page.document.querySelector("#analysisBody").innerHTML, /本篇积累 · 0/);
});

test("failed list refresh after a successful save preserves prior items and reports partial success", async () => {
  const page = fixture(async (url, options) => {
    if (options.method === "POST") return response({ saved: true });
    throw new Error("offline");
  });
  const existing = { text: "flock", meaning_zh: "鸟群", sentence_id: "s2" };
  page.state.saved = [existing];
  await page.client.toggleExpression(page.item, button());
  assert.equal(page.state.saved.length, 1);
  assert.equal(page.state.saved[0], existing);
  assert.equal(page.state.savedTexts.has("birds"), true);
  assert.equal(page.state.savingExpressions.size, 0);
  const notice = page.document.querySelector("#pageNotice").textContent;
  assert.equal(notice, "已保存，但积累本更新失败，请刷新查看。");
  assert.doesNotMatch(notice, /操作失败/);
});

test("successful delete removes the known local item even if its list refresh fails", async () => {
  const page = fixture(async (url, options) => {
    if (options.method === "DELETE") return response({ saved: false });
    throw new Error("offline");
  });
  const retained = { text: "flock", meaning_zh: "鸟群" };
  page.state.saved = [page.item, retained];
  page.state.savedTexts.add("birds");
  await page.client.toggleExpression(page.item, button(), true);
  assert.equal(page.state.saved.length, 1);
  assert.equal(page.state.saved[0], retained);
  assert.equal(page.state.savedTexts.has("birds"), false);
  assert.equal(page.document.querySelector("#pageNotice").textContent,
    "已删除，但积累本更新失败，请刷新查看。");
});

test("the old passage's save and refresh do not change the new passage's view", async () => {
  let resolveSave;
  const page = fixture((url, options) => options.method === "POST"
    ? new Promise((resolve) => { resolveSave = resolve; }) : Promise.resolve(savedItems()));
  const pending = page.client.toggleExpression(page.item, button());
  const nextState = { ...page.state, passage: { ...page.state.passage, passage_id: "p2" },
    saved: [], savedTexts: new Set(), savingExpressions: new Set() };
  page.client.setState(nextState);
  const current = button();
  page.setLiveButtons([current]);
  resolveSave(response({ saved: true }));
  await pending;
  assert.equal(page.state.saved.length, 1);
  assert.equal(nextState.saved.length, 0);
  assert.equal(nextState.savedTexts.size, 0);
  assert.equal(current.textContent, "＋ 加入表达库");
});

test("anonymous redo preserves a null first score and its original result", async () => {
  const first = { summary: { score: null, groups: {} }, marks: [] };
  const latest = { summary: { score: 100, groups: { trunk: { required: 1, matched: 1 } } }, marks: [] };
  const page = fixture(async () => response({ saved: false, result: latest, attempt: null }));
  page.state.attempts.set("s1", { sentence_id: "s1", status: "submitted", attempt_count: 1,
    first_score: null, score: null, result: first });
  await page.client.submit("submit");
  const attempt = page.state.attempts.get("s1");
  assert.equal(attempt.first_score, null);
  assert.equal(attempt.first_result, first);
  assert.equal(attempt.score, 100);
  assert.equal(attempt.attempt_count, 2);
  assert.equal(attempt.saved, false);
});

test("redo and summary retain the first score and first group accuracy", async () => {
  const first = { summary: { score: 0, groups: { trunk: { required: 1, matched: 0 } } }, marks: [] };
  const latest = { summary: { score: 100, groups: { trunk: { required: 1, matched: 1 } } }, marks: [] };
  const page = fixture(async () => response({ saved: false, result: latest, attempt: null }));
  page.state.attempts.set("s1", { sentence_id: "s1", status: "submitted", attempt_count: 1,
    first_score: 0, score: 0, result: first });
  await page.client.submit("submit");
  page.client.renderSummary();
  const html = page.document.querySelector("#analysisBody").innerHTML;
  assert.match(html, /summary-score">0\.0/);
  assert.match(html, /<strong>0%<\/strong>/);
  assert.doesNotMatch(html, /<strong>100%<\/strong>/);
});

test("reload with only latest result does not falsely label it as first accuracy", () => {
  const page = fixture(async () => response({}));
  page.state.attempts.set("s1", { sentence_id: "s1", status: "submitted", attempt_count: 2,
    first_score: 0, score: 100, result: { summary: { score: 100,
      groups: { trunk: { required: 1, matched: 1 } } }, marks: [] } });
  page.client.renderSummary();
  const html = page.document.querySelector("#analysisBody").innerHTML;
  assert.match(html, /部分首次明细未返回/);
  assert.doesNotMatch(html, /<strong>100%<\/strong>/);
});

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

const skippedAttempt = (id = "s1") => ({ sentence_id: id, status: "skipped", score: null,
  first_score: null, attempt_count: 0, skipped_before_submit: true, result: null });
const analysisHtml = (page) => page.document.querySelector("#analysisBody").innerHTML;
const flush = () => new Promise((resolve) => setImmediate(resolve));

test("direct analysis records skip before revealing reference modules", async () => {
  const request = deferred();
  const requests = [];
  const page = fixture((url, options) => {
    requests.push({ url, ...options });
    return request.promise;
  });
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, "/api/reading-study/attempts");
  assert.equal(requests[0].method, "POST");
  assert.deepEqual(JSON.parse(requests[0].body), { passage_id: "p1", sentence_id: "s1", action: "skip", marks: [] });
  assert.match(analysisHtml(page), /正在打开解析/);
  assert.doesNotMatch(analysisHtml(page), /句子拆解|sing 是谓语|重点表达/);
  const attempt = skippedAttempt();
  request.resolve(response({ saved: true, result: null, attempt }));
  await pending;
  assert.equal(page.state.attempts.get("s1"), attempt);
  for (const expected of ["Original Sentence", "句子拆解", "中文翻译", "难点说明", "重点表达"]) {
    assert.ok(analysisHtml(page).includes(expected), expected);
  }
  assert.match(analysisHtml(page), /鸟儿鸣唱/);
});

test("submitted or already skipped sentences open direct analysis without another write", async () => {
  for (const status of ["submitted", "skipped"]) {
    let requests = 0;
    const page = fixture(async () => { requests += 1; return response({}); });
    const attempt = { ...skippedAttempt(), status, attempt_count: status === "submitted" ? 1 : 0 };
    page.state.attempts.set("s1", attempt);
    page.client.setMode("read");
    await page.client.showDirectAnalysis(page.state.passage.sentences[0]);
    assert.equal(requests, 0);
    assert.equal(page.state.attempts.get("s1"), attempt);
    assert.match(analysisHtml(page), /句子拆解/);
  }
});

test("anonymous direct analysis records a local skip and later submission retains prior exposure", async () => {
  const actions = [];
  const page = fixture(async (_url, options) => {
    const body = JSON.parse(options.body);
    actions.push(body.action);
    return response({ saved: false, attempt: null,
      result: body.action === "submit" ? { summary: { score: 100, groups: {} }, marks: [] } : null });
  });
  page.client.setMode("read");
  await page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  const skipped = page.state.attempts.get("s1");
  assert.equal(skipped.saved, false);
  assert.equal(skipped.status, "skipped");
  assert.equal(skipped.skipped_before_submit, true);
  assert.equal(skipped.attempt_count, 0);
  page.client.setMode("practice");
  await page.client.submit("submit");
  const submitted = page.state.attempts.get("s1");
  assert.equal(submitted.status, "submitted");
  assert.equal(submitted.saved, false);
  assert.equal(submitted.skipped_before_submit, true);
  assert.equal(submitted.first_score, 100);
  assert.equal(submitted.attempt_count, 1);
  assert.deepEqual(actions, ["skip", "submit"]);
});

test("failed exposure remains hidden and retry can record before showing answers", async () => {
  let requests = 0;
  const page = fixture(async () => {
    requests += 1;
    if (requests === 1) throw new Error("offline");
    return response({ saved: true, attempt: skippedAttempt() });
  });
  page.client.setMode("read");
  await page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  assert.equal(page.state.attempts.size, 0);
  assert.equal(page.state.exposures.size, 0);
  assert.match(analysisHtml(page), /未能记录查看状态/);
  assert.match(analysisHtml(page), /data-action="show-analysis"/);
  assert.doesNotMatch(analysisHtml(page), /句子拆解|sing 是谓语|重点表达/);
  await page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  assert.equal(requests, 2);
  assert.match(analysisHtml(page), /句子拆解/);
});

test("unavailable progress does not expose analysis or assume the sentence was unattempted", async () => {
  let requests = 0;
  const page = fixture(async () => { requests += 1; return response({}); });
  page.state.progressLoaded = false;
  page.client.setMode("read");
  await page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  assert.equal(requests, 0);
  assert.equal(page.state.attempts.size, 0);
  assert.match(analysisHtml(page), /进度读取失败/);
  assert.doesNotMatch(analysisHtml(page), /句子拆解|sing 是谓语|重点表达/);
});

test("repeated direct-analysis openings of one sentence share its in-flight exposure", async () => {
  let requests = 0;
  const request = deferred();
  const page = fixture(() => { requests += 1; return request.promise; });
  page.client.setMode("read");
  const first = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  const second = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  assert.equal(requests, 1);
  assert.equal(page.state.exposures.size, 1);
  request.resolve(response({ saved: true, attempt: skippedAttempt() }));
  await Promise.all([first, second]);
  assert.equal(page.state.attempts.size, 1);
  assert.equal(page.state.exposures.size, 0);
  assert.match(analysisHtml(page), /句子拆解/);
});

test("a delayed previous sentence exposure cannot replace the selected sentence's analysis", async () => {
  const first = deferred(), second = deferred();
  const page = fixture((_url, options) => JSON.parse(options.body).sentence_id === "s1" ? first.promise : second.promise);
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  page.client.selectSentence(1);
  second.resolve(response({ saved: true, attempt: skippedAttempt("s2") }));
  await flush();
  assert.match(analysisHtml(page), /Birds fly/);
  first.resolve(response({ saved: true, attempt: skippedAttempt("s1") }));
  await pending;
  assert.match(analysisHtml(page), /Birds fly/);
  assert.doesNotMatch(analysisHtml(page), /Birds sing/);
  assert.equal(page.state.attempts.size, 2);
});

test("a delayed old-passage exposure cannot populate the new passage or overwrite its view", async () => {
  const request = deferred();
  const page = fixture(() => request.promise);
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  const nextState = { ...page.state, passage: { ...page.state.passage, passage_id: "p2" },
    attempts: new Map(), exposures: new Map(), saved: [], savedTexts: new Set(), savingExpressions: new Set() };
  page.client.setState(nextState);
  page.document.querySelector("#analysisBody").innerHTML = "NEW PASSAGE";
  request.resolve(response({ saved: true, attempt: skippedAttempt() }));
  await pending;
  assert.equal(page.state.attempts.size, 1);
  assert.equal(nextState.attempts.size, 0);
  assert.equal(analysisHtml(page), "NEW PASSAGE");
});

test("switching back to practice keeps the editor visible when the exposure resolves", async () => {
  const request = deferred();
  const page = fixture(() => request.promise);
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  page.client.setMode("practice");
  page.client.selectSentence(0);
  assert.match(analysisHtml(page), /找主干 · 标修饰/);
  request.resolve(response({ saved: true, attempt: skippedAttempt() }));
  await pending;
  assert.match(analysisHtml(page), /找主干 · 标修饰/);
  assert.doesNotMatch(analysisHtml(page), /句子拆解|sing 是谓语|重点表达/);
});

test("opening the passage summary prevents a pending exposure from replacing the summary", async () => {
  const request = deferred();
  const page = fixture(() => request.promise);
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  page.client.renderSummary();
  const summary = analysisHtml(page);
  request.resolve(response({ saved: true, attempt: skippedAttempt() }));
  await pending;
  assert.equal(analysisHtml(page), summary);
  assert.match(analysisHtml(page), /本篇总结 · 首次提交/);
});

test("a late skip response never replaces a newer submitted result for the same sentence", async () => {
  const skip = deferred();
  const result = { summary: { score: 100, groups: {} }, marks: [] };
  const submitted = { sentence_id: "s1", status: "submitted", score: 100, first_score: 100,
    first_result: result, result, attempt_count: 1, skipped_before_submit: true };
  const page = fixture((_url, options) => JSON.parse(options.body).action === "skip"
    ? skip.promise : Promise.resolve(response({ saved: true, result, attempt: submitted })));
  page.client.setMode("read");
  const pending = page.client.showDirectAnalysis(page.state.passage.sentences[0]);
  page.client.setMode("practice");
  await page.client.submit("submit");
  assert.equal(page.state.attempts.get("s1").attempt_count, 1);
  skip.resolve(response({ saved: true, attempt: skippedAttempt() }));
  await pending;
  const latest = page.state.attempts.get("s1");
  assert.equal(latest.status, "submitted");
  assert.equal(latest.attempt_count, 1);
  assert.equal(latest.score, 100);
  assert.equal(latest.first_result, result);
  assert.match(analysisHtml(page), /本句得分 100/);
});

const taskFixture = (extra = {}) => ({ id: 42, title: "Assigned passage", date: "2026-12-10",
  total_count: 2, submitted_count: 0, skipped_count: 0, can_write: true, ...extra });

test("task progress meter counts only submitted sentences and reflects completed read-only state", () => {
  const page = fixture(async () => response({}), taskFixture());
  page.client.syncTask(taskFixture({ submitted_count: 1, skipped_count: 1 }));
  const meter = page.document.querySelector("#taskProgressBar");
  assert.equal(meter.max, 2);
  assert.equal(meter.value, 1, "looking at the other sentence does not fill the progress meter");
  assert.match(page.document.querySelector("#taskProgress").textContent, /1\/2/);
  page.client.syncTask(taskFixture({ submitted_count: 2, can_write: false, status_label: "已完成" }));
  assert.equal(meter.value, 2);
  assert.equal(page.document.querySelector("#taskStateLabel").textContent, "已完成");
  page.client.syncTask(taskFixture({ submitted_count: 1 }));
  assert.equal(meter.value, 2, "an old response cannot rewind confirmed completion");
});

test("assigned study starts in practice mode and isolates drafts from lifelong study", () => {
  const page = fixture(async () => response({}), taskFixture());
  assert.equal(page.client.getMode(), "practice");
  page.client.saveDraft();
  assert.equal(page.client.draftKey(), "rs-task-draft:42:p1:s1");
  assert.equal(page.storage.has("rs-draft:p1:s1"), false);
});

test("assigned passage and progress requests keep task identity on all reads", async () => {
  const urls = [];
  let page;
  page = fixture(async (url) => {
    urls.push(url);
    if (url.includes("/passage/")) return response(page.state.passage);
    if (url.includes("/attempts?")) return response({ student: { id: 3 }, attempts: [], task: taskFixture() });
    return response({ saved: [], items: [] });
  }, taskFixture());
  await page.client.loadPassage("p1");
  assert.equal(urls.length, 3);
  for (const url of urls) {
    assert.match(url, /task_id=42/);
    assert.match(url, /token=task-secret/);
  }
  assert.equal(page.client.getState().student.id, 3);
});

test("skip is sent with task identity but never advances submitted progress", async () => {
  let body;
  const page = fixture(async (_url, options) => {
    body = JSON.parse(options.body);
    return response({ saved: true, attempt: skippedAttempt(), task: taskFixture({ skipped_count: 1 }) });
  }, taskFixture());
  await page.client.submit("skip");
  assert.equal(body.task_id, 42);
  assert.equal(body.token, "task-secret");
  assert.equal(page.client.getTask().submitted_count, 0);
  assert.match(page.document.querySelector("#toolbarNote").textContent, /已提交 0\/2/);
});

test("last submission makes the task read-only and late responses cannot undo completion", async () => {
  let requests = 0;
  const page = fixture(async (_url, options) => {
    requests++;
    assert.equal(JSON.parse(options.body).task_id, 42);
    const result = { summary: { score: 0, groups: {} }, marks: [] };
    return response({ saved: true, result, attempt: { sentence_id: "s1", status: "submitted",
      attempt_count: 1, first_score: 0, score: 0, result },
      task: taskFixture({ submitted_count: 2, can_write: false, completed: true }) });
  }, taskFixture({ submitted_count: 1 }));
  await page.client.submit("submit");
  page.client.syncTask(taskFixture({ skipped_count: 1 }));
  await page.client.submit("submit");
  assert.equal(requests, 1);
  assert.equal(page.client.getTask().submitted_count, 2);
  assert.match(page.document.querySelector("#taskRequirement").textContent, /本次任务已完成/);
  assert.doesNotMatch(analysisHtml(page), /data-action="redo"/);
});

test("cutoff rejection freezes editing and preserves the student's draft", async () => {
  const page = fixture(async () => ({ ok: false, status: 409, json: async () => ({
    message: "任务已截止", task: taskFixture({ can_write: false })
  }) }), taskFixture());
  page.client.saveDraft();
  await page.client.submit("submit");
  assert.equal(page.client.getTask().can_write, false);
  assert.equal(page.storage.has("rs-task-draft:42:p1:s1"), true);
  assert.match(page.document.querySelector("#pageNotice").textContent, /任务已截止/);
  assert.doesNotMatch(analysisHtml(page), /data-action="redo"/);
});

test("assigned expression saves and refreshes carry the task token", async () => {
  const requests = [];
  const page = fixture(async (url, options) => {
    requests.push({ url, body: options.body && JSON.parse(options.body) });
    return options.method === "POST" ? response({ saved: true }) : savedItems();
  }, taskFixture());
  await page.client.toggleExpression(page.item, button());
  assert.equal(requests[0].body.task_id, 42);
  assert.equal(requests[0].body.token, "task-secret");
  assert.match(requests[1].url, /task_id=42&token=task-secret/);
});

test("self-study progress never labels skipped sentences as completed submissions", async () => {
  const page = fixture(async () => response({ saved: true, attempt: skippedAttempt() }));
  await page.client.submit("skip");
  assert.match(page.document.querySelector("#toolbarNote").textContent, /已提交 0\/2 句/);
  page.client.renderSummary();
  const html = analysisHtml(page);
  assert.match(html, /已提交 0\/2/);
  assert.match(html, /仅看解析 1 句（不计完成）/);
  assert.doesNotMatch(html, /已完成 1\/2/);
});

test("a fully submitted unscored passage explains saved results instead of asking for submission", () => {
  const page = fixture(async () => response({}), taskFixture({submitted_count:2,can_write:false}), true);
  for (const id of ['s1','s2']) page.state.attempts.set(id, { sentence_id:id, attempt_count:1,
    first_score:null, first_result:{summary:{score:null,groups:{}}}, status:'submitted' });
  page.client.renderSummary();
  const html = analysisHtml(page);
  assert.match(html, /暂无自动分数/);
  assert.match(html, /已保存逐句标注/);
  assert.match(html, /提交仍计入完成/);
  assert.doesNotMatch(html, /提交标注后，这里/);
  assert.doesNotMatch(html, /回看得分最低/);
  assert.equal(page.document.querySelector('.analysis-panel').scrolledIntoView, true);
});
