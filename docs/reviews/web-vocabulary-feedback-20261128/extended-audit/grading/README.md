# Expanded vocabulary grading audit — 2026-11-28

Scope: current uncommitted feedback candidate at `/private/tmp/studytracker-web-vocabulary-feedback-20261128`, branch `codex/web-vocabulary-feedback-20261128`, HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`. Read-only product audit; no production access, student data, commit, push, deployment, or handoff edits by this subagent. Only synthetic reproduction artifacts added in this directory. Root maintains canonical handoffs.

## Confirmed findings

### G1 — P1: a wrong listening meaning choice can be saved as a correct first answer

With the real generated `audio_to_zh` question, expected meaning **可见**, and options **可见 / 不可见 / 空的 / 明亮**, selecting **不可见** goes through actual browser `C.answerValue`, actual web HTTP route and SQLite and returns `is_correct=true`; persisted `first_is_correct=true`. Independently reproduced for both ordinary group learning and autonomous review. This affects the formal first score, not only correction feedback. No production frequency or affected student count is claimed.

Cause chain:

- `static/js/practice_vocabulary_core.js:67–70`: audio choice sends its label rather than option ID.
- `services/vocabulary_mastery.py:286–327`: meaning choice builder excludes duplicate strings only; opposite meanings that contain one another can become distinct displayed options.
- `services/vocabulary_group_learning.py:1642–1643` and `services/vocabulary_autonomous_review.py:1688–1689`: label is graded by free-text Chinese matcher.
- `dictation_answers.py:201–204`: either-direction substring acceptance turns **不可见** into a match for **可见**. Corrections use the same rule.

This is a pre-existing shared matcher/choice contract problem, not introduced by the pending collocation patch. Permitting partial Chinese free-text answers was existing behavior; treating an explicitly different selected option as the correct one is a correctness defect, not a harmless accommodation.

Minimum repair direction: give web listening multiple choice an explicit selection contract (frozen option identity and frozen correct option), and validate that identity server-side. Keep first-score idempotency and old snapshots in scope; do not trust a client correctness flag. Do not silently change all free-text Chinese grading or mini program compatibility in this hotfix. If old clients submit labels, a compatibility adapter must resolve against the frozen choices with strict full-label equivalence; sending the wrong label on to the old substring matcher would leave the defect intact. Add wrong-overlapping-option tests for group, review, correction and retry, plus old snapshots/legacy clients.

Related policy exposure: free text `不合理` vs `合理`, `不可见` vs `可见`, and `不知道` vs `知道` also return true today. Repairing broad Chinese grading deserves a separate explicit rule and regression matrix; merely banning a few negative prefixes is insufficient.

### G2 — P2: equivalent punctuation in Chinese context-choice correction is marked wrong

Real `meaning_choice` builder gives revealed **可见；看得见**. Browser conversion and the real context grader accept exact displayed text but reject **可见;看得见** (only a full-width/half-width semicolon difference). `static/js/practice_vocabulary_core.js:101–102` maps labels to option IDs only by exact trimmed equality; server option-ID grader then rejects unmapped text (`services/vocabulary_context.py:476–483`). Both group/review use this browser mapping. This is separate from collocation repair and remains in the candidate.

Minimum repair: comparison of correction text should normalize harmless full/half-width punctuation and whitespace before resolving the *revealed correct option*. Do not use fuzzy substring matching or accept arbitrary wrong-option text. Preserve the requirement to copy the full displayed meaning; entering just one meaning is not classified as a defect here because the approved UI explicitly asks to copy the correct answer.

## Positive checks and boundaries

- Six presentation modes covered with canonical correct values: `en_to_zh`, `zh_to_en`, `audio_to_en`, `audio_to_zh`, `context_choice`, `context_fill`.
- Four context subtypes covered separately: meaning choice, collocation choice, example fill, collocation fill.
- All canonical correct inputs passed. English wrong-word rejection, capitalization, approved variants and rejection of unapproved regional variants passed.
- Current collocation fix already covers group and review, and exact canonical mapping succeeds; these findings demonstrate additional contracts outside that narrow fix.
- Existing route tests often construct correct payloads directly from private answer snapshots. Those tests are useful for state/record behavior but cannot prove the displayed-choice-to-wire-value contract. The reproduction here invokes actual browser core first and then submits its output.
- No browser, input-method, production corpus, production learning-record or complete property-based linguistic audit performed. No claim that all possible bad answers are ruled out.

## Reproduce

Run from the worktree root:

```bash
PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/extended-audit/grading/reproduce.py
PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python docs/reviews/web-vocabulary-feedback-20261128/extended-audit/grading/reproduce.py
```

`result.json` and `result-py310.json` retain successful output; assertions intentionally assert the observed defects so exit 0 means the finding was reproduced, **not that the product passed acceptance**. Native Python 3.10 uses no compatibility alias. Initial draft synthetic fixture changed the lemma without updating its usage phrase; context builder correctly returned `None`; fixed only the fixture by providing valid matching English collocations before final reproduction. Python 3.13 emits the existing-style `datetime.utcnow` deprecation warning; no network or product changes were needed.
