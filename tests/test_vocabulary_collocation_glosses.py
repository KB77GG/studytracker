import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from models import DictationWord, User, VocabularyLearningFlow, db
from scripts.backfill_vocabulary_collocation_glosses import export_rows, transfer
from scripts.migrate_vocabulary_collocation_glosses import migrate
from services import vocabulary_collocation_glosses as gloss
from services.task_planner_resources import _prepare_dictation
from services.vocabulary_context import build_context_question
from tests import test_practice_vocabulary_routes as fixture


def source_word():
    return dict(
        word="reserve",
        accepted_answers=None,
        translation="预订；保留；储备",
        core_meaning_zh="预订；保留；储备",
        usage_pattern="reserve a table/seat; nature reserve; in reserve",
    )


PAIRS = [
    {"en": "reserve a table/seat", "zh": "预订餐桌／座位"},
    {"en": "nature reserve", "zh": "自然保护区"},
    {"en": "in reserve", "zh": "留作备用"},
]


class CollocationGlossTest(unittest.TestCase):
    def test_pending_invalid_and_changed_sources_fall_back(self):
        word = source_word()
        for raw in (None, "bad-json", "[]", gloss.record(word, PAIRS)):
            word[gloss.FIELD] = raw
            self.assertEqual(gloss.display_items(word), [])
        word[gloss.FIELD] = gloss.record(word, PAIRS, reviewed=True)
        self.assertEqual(gloss.display_items(word), PAIRS)
        frozen = dict(
            word=word["word"], meaning=word["core_meaning_zh"], usage_pattern=word["usage_pattern"]
        )
        self.assertEqual(gloss.display_items(word, snapshot=frozen), PAIRS)
        word["core_meaning_zh"] = "不同义项"
        self.assertEqual(gloss.display_items(word, snapshot=frozen), [])

    def test_exact_order_slashes_and_chinese_required(self):
        self.assertEqual(
            gloss.fragments("reserve a table/seat； nature reserve\nin reserve"),
            [p["en"] for p in PAIRS],
        )
        for pairs in (PAIRS[::-1], PAIRS[:2], [{"en": p["en"], "zh": "reserve"} for p in PAIRS]):
            with self.assertRaises(ValueError):
                gloss.validate_items(source_word()["usage_pattern"], pairs)

    def test_real_questions_and_ids_do_not_change(self):
        fields = dict(source_word(), id=1, sense_id=1, sense=None, example_en=None, example_zh=None)
        words = [SimpleNamespace(**fields)]
        for index, (word, pattern) in enumerate(
            (("make", "make a decision"), ("take", "take a break"), ("keep", "keep a promise")), 2
        ):
            words.append(
                SimpleNamespace(
                    **{
                        **fields,
                        "id": index,
                        "sense_id": index,
                        "word": word,
                        "usage_pattern": pattern,
                    }
                )
            )
        for kind in ("collocation_choice", "collocation_fill"):
            before = build_context_question(words[0], words, seed="same-seed", allowed_kinds={kind})
            self.assertIsNotNone(before)
            setattr(words[0], gloss.FIELD, gloss.record(words[0], PAIRS, reviewed=True))
            self.assertEqual(
                before,
                build_context_question(words[0], words, seed="same-seed", allowed_kinds={kind}),
            )

    def test_translation_provider_is_bound_to_original_english_and_never_approves(self):
        from api.qwen import generate_collocation_glosses

        word = source_word()
        fake = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"items": [{"id": 1, "usage_pattern_glosses": PAIRS}]}
                        )
                    }
                }
            ]
        }
        with (
            patch("api.qwen._api_key", return_value="synthetic-test-key"),
            patch("api.qwen.requests.post") as post,
            patch("api.qwen.time.sleep"),
        ):
            post.return_value.json.return_value = fake
            result = generate_collocation_glosses([{"id": 1, **word}])[0]
            self.assertEqual(result["usage_pattern_glosses"], PAIRS)
            generated = gloss.generated_record(word, result)
            self.assertEqual(gloss.read_record(generated)["review_status"], "pending")
            fake["choices"][0]["message"]["content"] = json.dumps(
                {"items": [{"id": 1, "usage_pattern_glosses": PAIRS[::-1]}]}
            )
            with self.assertRaises(RuntimeError):
                generate_collocation_glosses([{"id": 1, **word}])

    def test_generation_deduplicates_exact_sources_and_resumes_without_requests(self):
        from scripts.backfill_vocabulary_collocation_glosses import generate

        word = source_word()
        rows = [
            {
                "id": i,
                "source": word.copy(),
                "source_sha256": gloss.source_hash(word),
                "before": None,
                "after": None,
            }
            for i in (1, 2)
        ]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch(
                "api.qwen.generate_collocation_glosses",
                return_value=[{"id": 1, "usage_pattern_glosses": PAIRS}],
            ) as provider,
        ):
            output = Path(folder) / "candidates.json"
            generated = generate(rows, output, batch_size=10)
            self.assertEqual(len(provider.call_args.args[0]), 1)
            self.assertTrue(
                all(
                    gloss.read_record(row["after"])["review_status"] == "pending"
                    for row in generated
                )
            )
            provider.reset_mock()
            resumed = generate(rows, output)
            provider.assert_not_called()
            self.assertEqual(generated, resumed)

    def test_migration_import_idempotency_conflict_and_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.db"
            with sqlite3.connect(path) as conn:
                conn.execute(
                    "CREATE TABLE dictation_book (id INTEGER PRIMARY KEY, is_deleted BOOLEAN)"
                )
                conn.execute("INSERT INTO dictation_book VALUES (1,0)")
                conn.execute(
                    "CREATE TABLE dictation_word (id INTEGER PRIMARY KEY, book_id INTEGER, word TEXT, accepted_answers TEXT, translation TEXT, core_meaning_zh TEXT, usage_pattern TEXT)"
                )
                word = source_word()
                conn.execute(
                    "INSERT INTO dictation_word VALUES (1,1,?,?,?,?,?)", tuple(word.values())
                )
            self.assertEqual(migrate(path), {"needs_migration": True, "applied": False})
            self.assertTrue(migrate(path, apply=True)["applied"])
            self.assertFalse(migrate(path, apply=True)["needs_migration"])
            rows = export_rows(path)
            rows[0]["after"] = gloss.record(word, PAIRS, reviewed=True)
            self.assertEqual(transfer(path, rows)["changed"], [1])
            self.assertEqual(len(export_rows(path)), 1)  # dry-run did not write
            self.assertEqual(transfer(path, rows, apply=True)["changed"], [1])
            self.assertEqual(transfer(path, rows, apply=True)["unchanged"], [1])
            self.assertEqual(export_rows(path), [])
            self.assertEqual(transfer(path, rows, apply=True, rollback=True)["changed"], [1])
            transfer(path, rows, apply=True)
            with sqlite3.connect(path) as conn:
                conn.execute(f"UPDATE dictation_word SET {gloss.FIELD}=?", ("teacher-newer-edit",))
            self.assertEqual(transfer(path, rows, apply=True, rollback=True)["conflicts"], [1])
            with sqlite3.connect(path) as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT word,accepted_answers,translation,core_meaning_zh,usage_pattern FROM dictation_word"
                    ).fetchone(),
                    tuple(word.values()),
                )


class CollocationHttpTest(unittest.TestCase):
    setUp = fixture.VocabularyWebRoutesTest.setUp
    tearDown = fixture.VocabularyWebRoutesTest.tearDown
    _task = fixture.VocabularyWebRoutesTest._task
    _post = fixture.VocabularyWebRoutesTest._post
    _view = fixture.VocabularyWebRoutesTest._view
    _question_payload = fixture.VocabularyWebRoutesTest._question_payload

    def _set_translation(self, text="依赖于", reviewed=True):
        with self.app.app_context():
            word = DictationWord.query.order_by(DictationWord.id).first()
            word.usage_pattern_glosses_json = gloss.record(
                word, [{"en": "depend on", "zh": text}], reviewed=reviewed
            )
            db.session.commit()

    def test_old_flow_hydrates_latest_without_changing_frozen_material_or_hash(self):
        flow = self._post("sync")["flow"]
        self.assertEqual(flow["familiarity"][0]["usage_pattern_glosses"], [])
        with self.app.app_context():
            frozen = VocabularyLearningFlow.query.one().groups_json
            word = DictationWord.query.first()
            selection = dict(
                book_id=word.book_id, word_start=1, word_end=1, vocabulary_goal="reading"
            )
            before_hash = _prepare_dictation(selection)["content_hash"]
        for text in ("依赖于", "依靠"):
            self._set_translation(text)
            fresh = self._post("sync")["flow"]
            self.assertEqual(fresh["familiarity"][0]["usage_pattern_glosses"][0]["zh"], text)
        self._set_translation(reviewed=False)
        self.assertEqual(self._post("sync")["flow"]["familiarity"][0]["usage_pattern_glosses"], [])
        with self.app.app_context():
            self.assertEqual(VocabularyLearningFlow.query.one().groups_json, frozen)
            self.assertEqual(_prepare_dictation(selection)["content_hash"], before_hash)

    def test_answer_feedback_and_exact_attempt_recovery_only_after_answer(self):
        self._set_translation()
        flow = self._view()
        self.assertNotIn("依赖于", json.dumps(flow, ensure_ascii=False))
        payload = self._question_payload(flow, wrong=True)
        result = self._post("answers", payload)
        self.assertEqual(
            result["feedback"]["answer_feedback"]["usage_pattern_glosses"][0]["zh"], "依赖于"
        )
        # Same HTTP attempt returns saved first-answer semantics and the same aid.
        repeated = self._post("answers", payload)
        self.assertEqual(
            repeated["feedback"]["answer_feedback"]["usage_pattern_glosses"],
            result["feedback"]["answer_feedback"]["usage_pattern_glosses"],
        )

    def test_admin_review_source_revision_and_student_permission(self):
        with self.app.app_context():
            word = DictationWord.query.order_by(DictationWord.id).first()
            word_id = word.id
            value = gloss.admin_payload(word)
            teacher_id = User.query.filter_by(role=User.ROLE_TEACHER).one().id
            student_id = User.query.filter_by(role=User.ROLE_STUDENT).one().id
        url = f"/api/dictation/example/{word_id}/collocations"
        data = {**value, "action": "save", "items": [{"en": "depend on", "zh": "依赖于"}]}
        with self.client.session_transaction() as session:
            session["_user_id"] = str(student_id)
            session["_fresh"] = True
        self.assertEqual(self.client.post(url, json=data).status_code, 403)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(teacher_id)
        response = self.client.post(url, json=data)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["item"]["collocations"]["status"], "reviewed")
        self.assertEqual(self.client.post(url, json=data).status_code, 409)
        new_data = {**response.json["item"]["collocations"], "action": "generate"}
        with patch(
            "api.qwen.generate_collocation_glosses",
            return_value=[{"id": word_id, "usage_pattern_glosses": data["items"]}],
        ):
            pending = self.client.post(url, json=new_data)
        self.assertEqual(pending.status_code, 200)
        with self.app.app_context():
            self.assertEqual(gloss.display_items(db.session.get(DictationWord, word_id)), [])
        # The legacy approval endpoint must not silently approve unseen Chinese.
        self.client.post(f"/api/dictation/example/{word_id}/approve", json={})
        with self.app.app_context():
            self.assertEqual(gloss.display_items(db.session.get(DictationWord, word_id)), [])
