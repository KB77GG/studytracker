"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const marking = require("../static/js/reading_study_marking.js");

const labels = {
  labels: [
    { key: "subject", zh: "主语", group: "trunk" },
    { key: "predicate", zh: "谓语", group: "trunk" },
    { key: "object", zh: "宾语/表语", group: "trunk" },
    { key: "clause", zh: "从句", group: "clause" },
    { key: "modifier", zh: "修饰成分", group: "modifier" }
  ],
  groups: { trunk: "主干", clause: "从句", modifier: "修饰" }
};

function decodedText(html) {
  return html.replace(/<[^>]*>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
}

// Exact copies of TOKEN_CASES in tests/test_reading_study_scoring.py.
// Change both fixtures together when the shared tokenization contract changes.
const TOKEN_CASES = {
  "The cutting of huge figures or 'geoglyphs' into the earth has taken place.": [
    "The", "cutting", "of", "huge", "figures", "or", "geoglyphs", "into", "the", "earth", "has", "taken", "place"
  ],
  "It's a well-known fact — 3,000 years’ worth of Māori art.": [
    "It's", "a", "well-known", "fact", "3", "000", "years", "worth", "of", "Māori", "art"
  ]
};

test("tokenizer matches the two shared Python TOKEN_CASES exactly", () => {
  for (const [sentence, expected] of Object.entries(TOKEN_CASES)) {
    assert.deepEqual(marking.tokenize(sentence).map((token) => token.text), expected);
  }
});

test("tokenizer keeps apostrophes, hyphens and Unicode letters but splits underscores and punctuation", () => {
  const cases = [
    ["Don't re-enter John’s café, 2026_12.", ["Don't", "re-enter", "John’s", "café", "2026", "12"]],
    ["𐐀nts—蚂蚁 (well-known) aren’t 'lazy'.", ["𐐀nts", "蚂蚁", "well-known", "aren’t", "lazy"]]
  ];
  for (const [sentence, expected] of cases) {
    const tokens = marking.tokenize(sentence);
    assert.deepEqual(tokens.map((token) => token.text), expected);
    assert.deepEqual(tokens.map((token) => token.index), expected.map((_, index) => index));
    for (const token of tokens) assert.equal(sentence.slice(token.start, token.end), token.text);
  }
  assert.equal(marking.tokenize("𐐀nts walked")[1].start, 6);
});

test("token line preserves all punctuation and makes only words interactive", () => {
  const sentence = "Wait, don't re-enter—yet! (OK?)";
  const output = marking.renderTokenLine(sentence, [], { interactive: true });
  assert.equal(decodedText(output), sentence);
  assert.equal((output.match(/<button /g) || []).length, 5);
  assert.match(output, /<\/button>, /);
  assert.match(output, /<\/button>—<button/);
  assert.match(output, /<\/button>! \(<button/);
  assert.doesNotMatch(marking.renderTokenLine(sentence), /<button/);
});

test("nested ranges put outer color below inner color without changing range endpoints", () => {
  const marks = [
    { label: "subject", start: 1, end: 1 },
    { label: "clause", start: 0, end: 3 }
  ];
  const output = marking.renderTokenLine("The students learn quickly.", marks, { labels, interactive: true });
  const students = output.match(/<button[^>]+data-i="1"[^>]*>/)[0];
  assert.match(students, /data-layers="2"/);
  assert.match(students, /linear-gradient\(#2f8e87,#2f8e87\),linear-gradient\(#3b6fd8,#3b6fd8\)/);
  assert.match(students, /background-position:0 calc\(100% - 0px\),0 calc\(100% - 4px\)/);
  assert.match(output.match(/<button[^>]+data-i="3"[^>]*>/)[0], /data-layers="1"/);
  assert.equal(marking.markText("The students learn quickly.", marks[0]), "students");
});

test("underlines cap at four layers; invalid ranges cannot produce styles", () => {
  const marks = Array.from({ length: 6 }, (_, index) => ({ label: "subject", start: 0, end: 6 - index }));
  const output = marking.renderTokenLine("a b c d e f g", marks);
  const first = output.match(/<span[^>]+data-i="0"[^>]*>/)[0];
  assert.match(first, /data-layers="4"/);
  assert.equal((first.match(/linear-gradient/g) || []).length, 4);
  const invalid = marking.renderTokenLine("a b", [
    { label: "subject", start: -1, end: 1 }, { label: "subject", start: 0, end: 2 },
    { label: "subject", start: "0", end: 1 }, { label: "subject", start: 1, end: 0 }
  ]);
  assert.doesNotMatch(invalid, /style=/);
});

test("anchor and hover range have explicit accessible and visual states", () => {
  const output = marking.renderTokenLine("we can learn", [], { interactive: true, anchor: 1, highlight: [1, 2] });
  assert.match(output, /class="tok is-anchor is-highlighted" data-i="1"[^>]*aria-pressed="true"/);
  assert.match(output, /class="tok is-highlighted" data-i="2"/);
  assert.match(output, /can · 起点/);
});

test("mark list is sorted for reading but keeps original indexes for deletion", () => {
  const marks = [{ label: "predicate", start: 2, end: 2 }, { label: "subject", start: 0, end: 1 }];
  const output = marking.renderMarkList("The students learn.", marks, labels);
  assert.ok(output.indexOf('data-mark-index="1"') < output.indexOf('data-mark-index="0"'));
  assert.match(output, /data-remove-mark="1"/);
  assert.match(output, /The students/);
  assert.match(output, /删除主语标注/);
  assert.doesNotMatch(marking.renderMarkList("The students learn.", marks, labels, { editable: false }), /<button/);
  assert.match(marking.renderMarkList("Sentence", []), /还没有标注/);
});

function comparisonFixture() {
  const statuses = ["matched", "partial", "mislabeled", "missed", "matched_optional", "optional"];
  return {
    marks: [
      { label: "subject", start: 0, end: 0, text: "The", status: "partial" },
      { label: "object", start: 1, end: 1, text: "students", status: "mislabeled" },
      { label: "modifier", start: 2, end: 2, text: "learn", status: "extra" },
      { label: "subject", start: 1, end: 1, text: "students", status: "unverified" }
    ],
    reference: statuses.map((status, index) => ({
      index, label: "subject", concept: "subject", text: "The students", start: 0, end: 1,
      status, mark: status === "partial" ? 0 : status === "mislabeled" ? 1 : null,
      student_label: status === "mislabeled" ? "object" : null
    })),
    summary: { score: 70, trunk_verifiable: true, groups: {
      trunk: { required: 2, matched: 1, partial: 1 }, clause: { required: 0, matched: 0 }
    } }
  };
}

test("comparison explains every scored status, optional item and unmatched student item", () => {
  const output = marking.renderComparison(comparisonFixture(), "The students learn.", labels);
  for (const text of ["本句得分 70", "一致", "范围不完整或过大", "你标成了「宾语/表语」", "漏标",
    "加分", "参考答案还细分了 1 处（选做）", "多标", "参考答案没有这一项", "未核对", "在参考主句范围内"]) {
    assert.ok(output.includes(text), text);
  }
  assert.match(output, /你标的是「The」，参考是「The students」/);
  assert.match(output, /<details class="rs-optional">/);
  assert.doesNotMatch(output, /<details[^>]+ open/);
  assert.match(output, /aria-label="主干" aria-valuemin="0" aria-valuemax="2" aria-valuenow="1.5"/);
  assert.match(output, /width:75%/);
  assert.doesNotMatch(output, /aria-label="从句"/);
  assert.ok(output.indexOf("rs-difference-missed") < output.indexOf("rs-difference-extra"));
  assert.doesNotMatch(output, /<button/);
});

test("null score and coarse trunk reference are explained without implying a zero grade", () => {
  const result = { marks: [], reference: [
    { label: null, concept: "main_clause", text: "Ants work.", status: "context" }
  ], summary: { score: null, trunk_verifiable: false, groups: {} } };
  const output = marking.renderComparison(result, "Ants work.", labels);
  assert.match(output, /本句没有可自动核对的项目/);
  assert.match(output, /本句参考答案没有细分主干，请对照主句自查/);
  assert.match(output, /整个主句「Ants work\.」/);
  assert.doesNotMatch(output, /本句得分 0/);
  assert.equal(marking.scoreClass(null), "rs-score-neutral");
  assert.equal(marking.scoreClass(0), "rs-score-low");
  assert.equal(marking.scoreClass(50), "rs-score-mid");
  assert.equal(marking.scoreClass(80), "rs-score-good");
});

test("predicate spans use the actual backend key and inclusive word indexes", () => {
  const sentence = "The cutting of huge figures into the earth has taken place.";
  const marks = [{ label: "predicate", start: 8, end: 10 }];
  const output = marking.renderTokenLine(sentence, marks, { labels });
  for (const index of [8, 9, 10]) {
    const token = output.match(new RegExp(`<span[^>]+data-i="${index}"[^>]*>`))[0];
    assert.match(token, /data-layers="1"/);
    assert.match(token, /谓语/);
    assert.match(token, /#d0553f/);
  }
  assert.equal(marking.markText(sentence, marks[0]), "has taken place");
});

test("optional matches are displayed without recalculating the server score or required groups", () => {
  const result = {
    marks: [{ label: "clause", start: 2, end: 3, text: "who came", status: "matched_optional", ref: 0 }],
    reference: [{ label: "clause", start: 2, end: 3, text: "who came", status: "matched_optional", mark: 0, required: false }],
    summary: { score: 50, bonus: 1, trunk_verifiable: true, groups: { trunk: { required: 2, matched: 1, partial: 0 } } }
  };
  const output = marking.renderComparison(result, "The man who came left.", labels);
  assert.match(output, /本句得分 50/);
  assert.match(output, /加分 · 你还标对了从句「who came」/);
  assert.match(output, /aria-label="主干"[^>]+aria-valuenow="1"/);
  assert.doesNotMatch(output, /aria-label="从句"/);
});

test("sentence, labels, reference and student text never create executable HTML", () => {
  const attack = '<script>alert("x")</script><img src=x onerror="bad()">';
  const customLabels = { labels: [{ key: "subject", zh: attack }], groups: { trunk: attack } };
  const result = comparisonFixture();
  result.reference[0].text = attack;
  result.marks[2].text = attack;
  result.reference.push({ status: "context", concept: "main_clause", label: null, text: attack });
  result.summary.trunk_verifiable = false;
  const output = marking.renderComparison(result, attack, customLabels);
  assert.doesNotMatch(output, /<script|<img|<svg|" onerror="/i);
  assert.match(output, /&lt;script&gt;/);
  const line = marking.renderTokenLine(attack, [{ label: '" onerror="x', start: 0, end: 0 }]);
  assert.equal(decodedText(line), attack);
  assert.doesNotMatch(line, /<script|<img|<svg/i);
  assert.match(line, /#6c7770/);
  assert.doesNotMatch(marking.renderMarkList(attack, [{ label: "subject", start: 0, end: 0 }], customLabels), /<script|<img/i);
});

test("labels come from supplied configuration and status lookup has no prototype fallback", () => {
  const output = marking.renderMarkList("A bird sings", [{ label: "subject", start: 0, end: 1 }], [{ key: "subject", zh: "主体（测试）" }]);
  assert.match(output, /主体（测试）/);
  assert.equal(marking.statusText("constructor"), "待核对");
  assert.equal(marking.labelColor("__proto__"), "#6c7770");
  assert.equal(marking.statusText("context"), "参考上下文（不计分）");
});

test("same pure renderer loads directly in browser without CommonJS", () => {
  const context = { window: {} };
  const source = fs.readFileSync(path.join(__dirname, "../static/js/reading_study_marking.js"), "utf8");
  vm.runInNewContext(source, context);
  assert.equal(context.window.ReadingStudyMarking.tokenize("we learn").length, 2);
  assert.equal(context.window.ReadingStudyMarking.escapeHtml("<"), "&lt;");
});


test("group order follows the learning labels even if JSON object keys were sorted", () => {
  const config = { groups: { clause: "从句", modifier: "修饰", trunk: "主干" },
    labels: [{ key: "subject", group: "trunk" }, { key: "clause", group: "clause" }, { key: "modifier", group: "modifier" }] };
  assert.deepEqual(marking.groupEntries(config).map(([key]) => key), ["trunk", "clause", "modifier"]);
});
