"""Manual catalog rows publish through the existing daily desk on synthetic SQLite."""

import json

from models import MaterialBank, Question, SpeakingBook, SpeakingPhrase, Task, db
from services import task_daily_desk as desk
from services import task_followup_catalog_extra as catalog
from services.exam_sprint_store import resolve_listening_part_path
from services.ielts_practice_scoring import grade_listening_jijing_answers
from services.writing_assignments import assignment_url, snapshot_from_task
from tests.task_progress_support import NOW, ProgressFixture


class FollowupExtraCatalogTest(ProgressFixture):
    def rows(self, kind):
        return catalog.catalog_items(kind, self.root)[0]

    def publish(self, item):
        row = {
            "id": f"extra_catalog_{Task.query.count():05d}",
            "action": "new",
            "student_id": self.alpha.id,
            "date": "2026-12-01",
            "minutes": item["planned_minutes"],
            "form": item["selection"]["form"],
        }
        checked = desk.preview([row], self.staff_id, NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = desk.commit([row], {row["id"]: checked[0]["_fingerprint"]}, self.staff_id, NOW)
        self.assertEqual(result[0]["status"], "published", result)
        return db.session.get(Task, result[0]["task_id"])

    def material(self, title, **flags):
        material = MaterialBank(title=title, type="grammar", **flags)
        db.session.add(material)
        db.session.flush()
        return material

    def question(self, material):
        db.session.add(
            Question(
                material_id=material.id,
                sequence=1,
                question_type="text",
                content="Synthetic question",
                reference_answer="PRIVATE_REFERENCE_ANSWER",
            )
        )

    def test_materials_exclude_unavailable_and_publish_without_leaking_answers(self):
        ready = self.material("合成语法材料")
        for material in (
            ready,
            self.material("停用", is_active=False),
            self.material("删除", is_deleted=True),
        ):
            self.question(material)
        self.material("空材料")
        db.session.commit()
        rows = self.rows("material")
        self.assertEqual([row["id"] for row in rows], [str(ready.id)])
        self.assertNotIn("PRIVATE_REFERENCE_ANSWER", json.dumps(rows))
        task = self.publish(rows[0])
        self.assertEqual(task.material_id, ready.id)
        self.assertEqual(task.grading_mode, "material")
        self.assertEqual(task.plan_item.resource_type, "material")

    def test_speaking_uses_real_phrase_range_and_keeps_its_practice_binding(self):
        ready = SpeakingBook(title="合成跟读", created_by=self.staff_id, phrase_count=99)
        inactive = SpeakingBook(title="停用跟读", created_by=self.staff_id, is_active=False)
        empty = SpeakingBook(title="空跟读", created_by=self.staff_id)
        db.session.add_all([ready, inactive, empty])
        db.session.flush()
        for book in (ready, inactive):
            db.session.add_all(
                SpeakingPhrase(book_id=book.id, sequence=number, phrase=f"Phrase {number}")
                for number in (3, 4)
            )
        db.session.commit()
        rows = self.rows("speaking")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["first_sequence"], rows[0]["last_sequence"]), (3, 4))
        task = self.publish(rows[0])
        self.assertEqual((task.speaking_phrase_start, task.speaking_phrase_end), (3, 4))
        self.assertEqual(task.speaking_book_id, ready.id)
        self.assertEqual(task.plan_item.resource_type, "speaking")

    def test_writing_exercise_and_mother_topic_keep_web_practice_snapshot(self):
        rows = self.rows("writing")
        for kind, prefix in (("exercise", "/writing/"), ("mother_topic", "/writing/topics/")):
            row = next(
                row for row in rows if row["selection"]["form"]["writing_resource_type"] == kind
            )
            task = self.publish(row)
            self.assertEqual(task.grading_mode, "writing_practice")
            snapshot = snapshot_from_task(task)
            self.assertEqual(snapshot["writing_resource_type"], kind)
            self.assertEqual(
                snapshot["writing_resource_id"], row["selection"]["form"]["writing_resource_id"]
            )
            self.assertTrue(assignment_url(task).startswith(prefix))
            self.assertIn(f"task_id={task.id}", assignment_url(task))

    def jijing_fixture(self):
        directory = self.root / "static/listening_jijing"
        (directory / "parts").mkdir(parents=True)
        identifiers = (
            "xiahuar_ready",
            "xiahuar_offline",
            "xiahuar_missing",
            "xiahuar_empty",
            "wrong",
        )
        document = {
            "books": [
                {
                    "collection": "xiahuar",
                    "tests": [
                        {
                            "test_name": "Synthetic Test",
                            "parts": [
                                {"id": identifier, "question_count": 1}
                                for identifier in identifiers
                            ],
                        }
                    ],
                }
            ]
        }
        (directory / "catalog.json").write_text(json.dumps(document))
        (directory / "offline_tests.json").write_text(
            json.dumps(
                {
                    "tests": [{"id": "xiahuar_offline", "status": "offline"}],
                }
            )
        )
        for identifier in identifiers:
            if identifier.endswith("missing"):
                continue
            payload = {
                "id": identifier,
                "collection": "xiahuar" if identifier != "wrong" else "other",
                "test_name": "Synthetic Test",
                "groups": (
                    [
                        {
                            "type": 5,
                            "items": [
                                {
                                    "id": "q1",
                                    "number": 1,
                                    "title": "One word",
                                    "answer": "tree",
                                }
                            ],
                        }
                    ]
                    if not identifier.endswith("empty")
                    else []
                ),
            }
            (directory / "parts" / f"{identifier}.json").write_text(json.dumps(payload))
        return directory

    def test_jijing_rows_publish_canonical_ids_and_use_existing_reader_and_grader(self):
        directory = self.jijing_fixture()
        rows = self.rows("listening_jijing")
        self.assertEqual([row["id"] for row in rows], ["xiahuar_ready"])
        self.assertNotIn('"answer"', json.dumps(rows))
        task = self.publish(rows[0])
        self.assertEqual(task.listening_resource_type, "jijing")
        self.assertEqual(task.listening_exercise_id, "xiahuar_ready")
        self.assertTrue(task.listening_access_token)
        path = resolve_listening_part_path(self.root, directory, task.listening_exercise_id)
        score = grade_listening_jijing_answers(json.loads(path.read_text()), {"1": "tree"})
        self.assertEqual((score["correct"], score["total"]), (1, 1))

    def test_jijing_withdrawn_after_preview_is_rejected_before_write(self):
        directory = self.jijing_fixture()
        item = self.rows("listening_jijing")[0]
        row = {
            "id": "stale_jijing_001",
            "action": "new",
            "student_id": self.alpha.id,
            "date": "2026-12-01",
            "minutes": item["planned_minutes"],
            "form": item["selection"]["form"],
        }
        checked = desk.preview([row], self.staff_id, NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        (directory / "offline_tests.json").write_text(
            json.dumps({"tests": [{"id": "xiahuar_ready", "status": "offline"}]})
        )
        result = desk.commit([row], {row["id"]: checked[0]["_fingerprint"]}, self.staff_id, NOW)
        self.assertEqual(result[0]["status"], "error", result)
        self.assertEqual(Task.query.count(), 0)

    def test_selection_is_rechecked_after_material_deactivation(self):
        material = self.material("即将停用")
        self.question(material)
        db.session.commit()
        item = self.rows("material")[0]
        material.is_active = False
        db.session.commit()
        row = {
            "id": "stale_material_001",
            "action": "new",
            "student_id": self.alpha.id,
            "date": "2026-12-01",
            "minutes": 20,
            "form": item["selection"]["form"],
        }
        checked = desk.preview([row], self.staff_id, NOW)
        self.assertEqual(checked[0]["status"], "error")
        self.assertEqual(Task.query.count(), 0)

    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(ValueError):
            self.rows("unknown")
