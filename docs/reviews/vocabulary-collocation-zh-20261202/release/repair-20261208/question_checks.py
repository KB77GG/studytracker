"""Read-only catalog export and isolated question/HTTP checks for the repair journal."""

from __future__ import annotations

import copy
import hashlib
import importlib.abc
import io
import json
import re
import subprocess
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[5]
REPORT = Path(__file__).resolve().parent
CACHE = ROOT / "tmp/collocation-repair-release-20261208"
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from services import vocabulary_collocation_glosses as gloss  # noqa: E402
from services import vocabulary_context as context  # noqa: E402

KINDS = ("example_fill", "collocation_fill", "meaning_choice", "collocation_choice")
READ_FIELDS = (
    "id",
    "book_id",
    "sense_id",
    "word",
    "accepted_answers",
    "translation",
    "core_meaning_zh",
    "usage_pattern",
    "example_en",
    "example_zh",
)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def fetch_catalog(journal):
    """Export dictionary-only fields once, never opening a local production database."""
    target = CACHE / "question-catalog-before.json"
    if not target.exists():
        books = sorted({row["book_id"] for row in journal})
        script = """
import json, sqlite3
books = __BOOKS__
with sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro', uri=True) as conn:
 conn.row_factory=sqlite3.Row
 conn.execute('PRAGMA query_only=ON')
 conn.execute('BEGIN')
 def guard(action, table, column, database, trigger):
  if action == sqlite3.SQLITE_READ and table not in {'dictation_word','vocabulary_sense'}:
   return sqlite3.SQLITE_DENY
  return sqlite3.SQLITE_OK
 conn.set_authorizer(guard)
 fields = __FIELDS__
 sql='SELECT '+','.join('w.'+f for f in fields)+',s.part_of_speech AS sense_pos,s.canonical_key AS sense_key FROM dictation_word w LEFT JOIN vocabulary_sense s ON s.id=w.sense_id WHERE w.book_id IN ('+','.join('?' for _ in books)+') ORDER BY w.id'
 rows=[dict(row) for row in conn.execute(sql,books)]
print(json.dumps({'read_only':True,'tables':['dictation_word','vocabulary_sense'],'fields':list(fields)+['sense_pos','sense_key'],'book_ids':books,'rows':rows},ensure_ascii=False))
"""
        result = subprocess.run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                "aliyun-server",
                "/root/apps/studytracker/.venv/bin/python3 -",
            ],
            input=script.replace("__BOOKS__", repr(books)).replace("__FIELDS__", repr(READ_FIELDS)),
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(result.stdout)
        assert data["read_only"] and len(data["rows"]) >= 315
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        target.chmod(0o600)
    return json.loads(target.read_text())


def as_word(row):
    values = dict(row)
    pos, key = values.pop("sense_pos", None), values.pop("sense_key", None)
    values["sense"] = SimpleNamespace(part_of_speech=pos, canonical_key=key) if pos or key else None
    return SimpleNamespace(**values)


def unavailable_reason(word):
    phrase = context._text(word.usage_pattern)
    if not phrase:
        return "empty_pattern"
    if len(phrase) > 100:
        return "whole_pattern_exceeds_100_characters"
    # The actual frame function is authoritative. These diagnostics explain its filters.
    failures = []
    for raw in re.split(r"[;；\n]+", phrase):
        fragment = context._text(raw)
        for old, new in (("’", "'"), ("‘", "'"), ("‐", "-"), ("‑", "-"), ("–", "-"), ("—", "-")):
            fragment = fragment.replace(old, new)
        fragment = re.sub(r"\s*/\s*", "/", fragment)
        if not fragment or len(fragment) > 80 or len(fragment.split()) > 12:
            failures.append("fragment_empty_or_over_80_characters_or_12_tokens")
        elif any(
            not (
                context._COLLOCATION_TOKEN_RE.fullmatch(token)
                or context._COLLOCATION_ALT_TOKEN_RE.fullmatch(token)
            )
            for token in fragment.split()
        ):
            failures.append("non_standalone_english_tokens")
        else:
            failures.append("no_exact_headword_variant_in_fragment")
    return "/".join(sorted(set(failures)))


def grade_frozen(pair):
    if pair is None:
        return 0
    frozen = copy.deepcopy(pair)
    public, expected = frozen
    answer = expected.get("answer_option_id") or expected.get("answer")
    assert answer and context.grade_context_answer(public, expected, answer)
    wrong = next(
        (o["id"] for o in public.get("options", []) if o["id"] != answer),
        "zzq_invalid_answer_987654",
    )
    assert not context.grade_context_answer(public, expected, wrong)
    for alternate in expected.get("accepted_answers", []):
        assert context.grade_context_answer(public, expected, alternate)
    assert pair == frozen
    return 1


def pure_checks(journal, catalog):
    raw_by_id = {row["id"]: row for row in catalog["rows"]}
    changes = {row["id"]: row for row in journal}
    before, after = {}, {}
    books_before, books_after = defaultdict(list), defaultdict(list)
    for word_id, raw in raw_by_id.items():
        revised = {**raw, **changes[word_id]["after"]} if word_id in changes else raw
        before[word_id], after[word_id] = as_word(raw), as_word(revised)
        books_before[raw["book_id"]].append(before[word_id])
        books_after[raw["book_id"]].append(after[word_id])
    counts, details, frame_losses, frame_gains, new_question_losses = Counter(), [], [], [], []
    for row in journal:
        word_id = row["id"]
        old, new = before[word_id], after[word_id]
        for key, value in row["before"].items():
            if key != gloss.FIELD:
                assert getattr(old, key) == value, (word_id, "fresh_catalog_changed", key)
        candidates_old, candidates_new = books_before[row["book_id"]], books_after[row["book_id"]]
        old_snapshot = gloss.source(row["before"])
        new_items = gloss.read_record(row["after"][gloss.FIELD])["items"]
        assert gloss.display_items(row["after"]) == new_items
        snapshot_items = gloss.display_items(row["after"], snapshot=old_snapshot)
        unchanged = row["group"] == "unchanged_english"
        assert snapshot_items == (new_items if unchanged else [])
        counts[
            (
                "old_snapshot_matching_translations"
                if unchanged
                else "old_snapshot_rejects_new_english_glosses"
            )
        ] += 1
        old_frame, new_frame = context._first_collocation_frame(
            old
        ), context._first_collocation_frame(new)
        availability = {}
        for kind in KINDS:
            seed = f"repair-check:{word_id}"
            prior = context.build_context_question(
                old, candidates_old, seed=seed, allowed_kinds={kind}
            )
            current = context.build_context_question(
                new, candidates_new, seed=seed, allowed_kinds={kind}
            )
            availability[kind] = {
                "before": bool(prior),
                "after": bool(current),
                "changed": prior != current,
            }
            counts[f"{kind}_before"] += bool(prior)
            counts[f"{kind}_after"] += bool(current)
            counts[f"{kind}_changed"] += prior != current
            counts["frozen_pairs_graded"] += grade_frozen(prior)
            counts["new_pairs_graded"] += grade_frozen(current)
            if unchanged:
                # Hold the English catalog constant: this isolates the display-only column.
                only_translation = context.build_context_question(
                    new, candidates_old, seed=seed, allowed_kinds={kind}
                )
                assert only_translation == prior, (
                    word_id,
                    kind,
                    "display_translation_changed_question",
                )
                counts["display_only_exact_question_comparisons"] += 1
                counts["display_only_new_choice_changed_by_other_catalog_edits"] += prior != current
        for rotation in range(4):
            prior = context.build_context_question(
                old, candidates_old, seed=f"repair-rotate:{word_id}", rotation=rotation
            )
            current = context.build_context_question(
                new, candidates_new, seed=f"repair-rotate:{word_id}", rotation=rotation
            )
            counts["rotation_before_available"] += bool(prior)
            counts["rotation_after_available"] += bool(current)
            if unchanged:
                assert prior == context.build_context_question(
                    new, candidates_old, seed=f"repair-rotate:{word_id}", rotation=rotation
                )
                counts["display_only_exact_question_comparisons"] += 1
            counts["frozen_pairs_graded"] += grade_frozen(prior)
            counts["new_pairs_graded"] += grade_frozen(current)
        detail = {
            "word_id": word_id,
            "group": row["group"],
            "word": old.word,
            "normalized_pattern_length_before": len(context._text(old.usage_pattern)),
            "normalized_pattern_length_after": len(context._text(new.usage_pattern)),
            "frame_before": old_frame,
            "frame_after": new_frame,
            "frame_unavailable_reason_after": None if new_frame else unavailable_reason(new),
            "question_kinds": availability,
        }
        details.append(detail)
        if old_frame and not new_frame:
            frame_losses.append(detail)
        elif new_frame and not old_frame:
            frame_gains.append(word_id)
        if any(x["before"] for x in availability.values()) and not any(
            x["after"] for x in availability.values()
        ):
            new_question_losses.append(word_id)
    assert len(journal) == 315 and counts["old_snapshot_matching_translations"] == 142
    assert counts["old_snapshot_rejects_new_english_glosses"] == 173
    return {
        "counts": dict(counts),
        "frame_losses": frame_losses,
        "frame_gain_ids": frame_gains,
        "all_context_question_loss_ids": new_question_losses,
        "rows": details,
    }


def isolate_runtime():
    violations = []

    class RejectProductionImports(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname.split(".")[0] in {
                "app",
                "config",
                "whisper",
                "kokoro",
                "torch",
                "transformers",
            }:
                violations.append({"kind": "import", "name": fullname})
                raise RuntimeError(f"Disallowed production/heavy import: {fullname}")
            return None

    sys.meta_path.insert(0, RejectProductionImports())

    def audit(event, args):
        if event == "sqlite3.connect" and args[0] != ":memory:":
            violations.append({"kind": "database", "target": str(args[0])})
            raise RuntimeError("Only in-memory synthetic SQLite is allowed")
        if event in {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"}:
            violations.append({"kind": "external_operation", "event": event})
            raise RuntimeError(f"External operation blocked during tests: {event}")

    sys.addaudithook(audit)
    return violations


def http_checks(journal, catalog):
    from models import DictationWord, VocabularyLearningFlow, VocabularyLearningQuestion, db
    from tests import test_practice_vocabulary_routes as fixture
    from tests.test_vocabulary_collocation_glosses import CollocationHttpTest

    source = next(row for row in journal if row["id"] == 7130)

    class RepairHttpTest(unittest.TestCase):
        setUp = fixture.VocabularyWebRoutesTest.setUp
        tearDown = fixture.VocabularyWebRoutesTest.tearDown
        _task = fixture.VocabularyWebRoutesTest._task
        _post = fixture.VocabularyWebRoutesTest._post
        _view = fixture.VocabularyWebRoutesTest._view
        _question_payload = fixture.VocabularyWebRoutesTest._question_payload

        def seed_original(self):
            with self.app.app_context():
                assert str(db.engine.url) == "sqlite:///:memory:"
                word = DictationWord.query.order_by(DictationWord.id).first()
                for key, value in source["before"].items():
                    setattr(word, key, value)
                # Force the real collocation-choice path in this synthetic fixture.
                # Production examples remain intact and are covered in pure_checks.
                word.example_en, word.example_zh = None, None
                db.session.commit()
            return self._task("comprehensive")

        def freeze(self, task_id):
            with self.app.app_context():
                flow = VocabularyLearningFlow.query.filter_by(task_id=task_id).one()
                questions = (
                    VocabularyLearningQuestion.query.filter_by(flow_id=flow.id)
                    .order_by(VocabularyLearningQuestion.id)
                    .all()
                )
                return (
                    flow.groups_json,
                    [
                        (q.id, q.question_id, q.question_snapshot_json, q.answer_payload_json)
                        for q in questions
                    ],
                )

        def apply_local(self):
            with self.app.app_context():
                word = DictationWord.query.order_by(DictationWord.id).first()
                for key, value in source["after"].items():
                    setattr(word, key, value)
                db.session.commit()

        def test_started_familiarity_stays_frozen_and_new_flow_gets_revision(self):
            task_id = self.seed_original()
            old = self._post("sync", task_id=task_id)["flow"]
            frozen = self.freeze(task_id)
            self.apply_local()
            current = self._post("sync", task_id=task_id)["flow"]
            self.assertEqual(self.freeze(task_id), frozen)
            self.assertEqual(current["queue_token"], old["queue_token"])
            self.assertEqual(
                current["familiarity"][0]["usage_pattern"], source["before"]["usage_pattern"]
            )
            self.assertEqual(current["familiarity"][0]["usage_pattern_glosses"], [])
            new_task = self._task("comprehensive")
            fresh = self._post("sync", task_id=new_task)["flow"]
            self.assertEqual(
                fresh["familiarity"][0]["usage_pattern"], source["after"]["usage_pattern"]
            )
            self.assertEqual(
                fresh["familiarity"][0]["usage_pattern_glosses"],
                gloss.read_record(source["after"][gloss.FIELD])["items"],
            )
            self.assertEqual(self.freeze(task_id), frozen)

        def test_inflight_context_question_and_old_answer_remain_valid(self):
            task_id = self.seed_original()
            flow = self._view(task_id)
            for _ in range(20):
                if flow["current_question"]["question"].get("kind") == "collocation_choice":
                    break
                self._post("answers", self._question_payload(flow, task_id), task_id)
                flow = self._post("sync", task_id=task_id)["flow"]
            else:
                self.fail("Fixture did not generate a collocation-choice question")
            old_question = copy.deepcopy(flow["current_question"])
            old_answer = self._question_payload(flow, task_id)
            frozen = self.freeze(task_id)
            self.apply_local()
            current = self._post("sync", task_id=task_id)["flow"]
            self.assertEqual(current["current_question"], old_question)
            self.assertEqual(current["queue_token"], flow["queue_token"])
            self.assertEqual(self.freeze(task_id), frozen)
            result = self._post("answers", old_answer, task_id)
            self.assertTrue(result["feedback"]["is_correct"])
            repeated = self._post("answers", old_answer, task_id)
            self.assertTrue(repeated["feedback"]["is_correct"])
            self.assertEqual(self.freeze(task_id), frozen)

    suite = unittest.TestSuite(
        [
            CollocationHttpTest(
                "test_old_flow_hydrates_latest_without_changing_frozen_material_or_hash"
            ),
            CollocationHttpTest(
                "test_answer_feedback_and_exact_attempt_recovery_only_after_answer"
            ),
            RepairHttpTest("test_started_familiarity_stays_frozen_and_new_flow_gets_revision"),
            RepairHttpTest("test_inflight_context_question_and_old_answer_remain_valid"),
        ]
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    return {
        "tests_run": result.testsRun,
        "successful": result.wasSuccessful(),
        "log": stream.getvalue(),
        "failures": len(result.failures),
        "errors": len(result.errors),
        "fixture": "synthetic SQLite :memory: only",
    }


def main():
    journal_path = CACHE / "reviewed-import.json"
    journal = json.loads(journal_path.read_text())
    catalog = fetch_catalog(journal)
    violations = isolate_runtime()
    pure = pure_checks(journal, catalog)
    http = http_checks(journal, catalog)
    decreased_ids = [row["word_id"] for row in pure["frame_losses"]]
    length_loss_ids = [
        row["word_id"]
        for row in pure["frame_losses"]
        if row["normalized_pattern_length_after"] > 100
    ]
    indirect_ids = [
        row["word_id"]
        for row in pure["rows"]
        if row["group"] == "unchanged_english"
        and row["question_kinds"]["collocation_choice"]["changed"]
    ]
    output = {
        "journal_sha256": hashlib.sha256(journal_path.read_bytes()).hexdigest(),
        "catalog_rows": len(catalog["rows"]),
        "catalog_books": len(catalog["book_ids"]),
        "catalog_sha256": digest(catalog),
        "production_read_only_dictionary_export": True,
        "production_student_table_access": False,
        "production_writes": False,
        "pure_checks": pure,
        "http_checks": http,
        "isolation_violations": violations,
        "release_summary": {
            "display_only_words_exact": 142,
            "revised_words_old_snapshot_isolated": 173,
            "frame_loss_ids": decreased_ids,
            "frame_loss_count": len(decreased_ids),
            "frame_losses_due_to_100_character_limit": length_loss_ids,
            "all_context_question_loss_ids": pure["all_context_question_loss_ids"],
            "default_four_rotation_availability_before": pure["counts"][
                "rotation_before_available"
            ],
            "default_four_rotation_availability_after": pure["counts"]["rotation_after_available"],
            "unchanged_english_targets_with_new_distractor_changes": indirect_ids,
            "existing_frozen_question_and_answer_contracts_unchanged": http["successful"],
        },
        "notes": [
            "Translation-only invariance holds with the English candidate catalog fixed; revised English can change new distractor options even for unchanged-English targets.",
            "All old frozen public/answer pairs are graded directly without rebuilding them; HTTP additionally checks a started flow and in-flight context answer.",
            "Old familiarity snapshots reject translations whose revised English source no longer matches. Answer feedback intentionally uses the current English together with its matching current Chinese.",
            "No production student/flow/answer rows are read. HTTP exercises synthetic accounts in memory only.",
        ],
    }
    (REPORT / "question-checks.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                "catalog_rows": output["catalog_rows"],
                "counts": pure["counts"],
                "frame_loss_ids": [r["word_id"] for r in pure["frame_losses"]],
                "frame_gain_ids": pure["frame_gain_ids"],
                "all_context_question_loss_ids": pure["all_context_question_loss_ids"],
                "http": http,
                "isolation_violations": violations,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not http["successful"] or violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
