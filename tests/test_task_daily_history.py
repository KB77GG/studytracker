"""Legacy makeup ancestry on isolated synthetic data; no production or network."""

from datetime import timedelta

from models import AuditLogEntry, DictationWord, Task, db
from services import task_daily_desk as desk
from services import task_daily_resources as adapters
from services.task_daily_history import ancestors, parent_graph
from tests.task_progress_support import NOW, ProgressFixture


class LegacyWordAncestryTest(ProgressFixture):
    def pair(self):
        prepared = adapters.prepare_form(
            {
                "source": "material",
                "material_id": f"dictation-{self.book.id}",
                "dictation_word_start": 1,
                "dictation_word_end": 40,
            }
        )
        source = adapters.create(
            self.alpha,
            prepared,
            self.staff_id,
            (NOW.date() - timedelta(days=3)).isoformat(),
            20,
            "",
            "synthetic_legacy_source",
        )
        source.dictation_word_end = None  # Old assignments meant the complete book.
        db.session.commit()
        earlier = NOW - timedelta(days=1)
        row = self.row(source, earlier)
        checked = desk.preview([row], self.staff_id, earlier)[0]
        self.assertEqual(checked["status"], "ok", checked)
        result = desk.commit([row], {row["id"]: checked["_fingerprint"]}, self.staff_id, earlier)[0]
        self.assertEqual(result["status"], "published", result)
        return source, db.session.get(Task, result["task_id"])

    def row(self, source, now=NOW):
        return {
            "id": f"synthetic_history_{source.id}",
            "action": "makeup",
            "student_id": self.alpha.id,
            "source_task_id": source.id,
            "date": now.date().isoformat(),
            "minutes": 20,
        }

    def ancestry(self, task):
        return ancestors(task.id, parent_graph(self.alpha.full_name))

    def test_legacy_whole_book_can_be_made_up_again_without_changing_old_tasks(self):
        source, child = self.pair()
        self.assertEqual(self.ancestry(child), {source.id, child.id})
        self.assertEqual((source.dictation_word_end, child.dictation_word_end), (None, 40))
        before = {
            t.id: {c.name: getattr(t, c.name) for c in Task.__table__.columns}
            for t in (source, child)
        }
        row = self.row(child)
        checked = desk.preview([row], self.staff_id, NOW)[0]
        self.assertEqual(checked["status"], "ok", checked)
        result = desk.commit([row], {row["id"]: checked["_fingerprint"]}, self.staff_id, NOW)[0]
        self.assertEqual(result["status"], "published", result)
        latest = db.session.get(Task, result["task_id"])
        self.assertEqual((latest.dictation_word_start, latest.dictation_word_end), (1, 40))
        self.assertIsNone(latest.vocabulary_goal)
        for task_id, snapshot in before.items():
            old = db.session.get(Task, task_id)
            self.assertEqual(
                {c.name: getattr(old, c.name) for c in Task.__table__.columns}, snapshot
            )

    def test_legacy_copy_does_not_infer_history_from_a_growing_book(self):
        source, child = self.pair()
        self.book.word_count = 41
        db.session.add(
            DictationWord(book_id=self.book.id, sequence=41, word="new-word", translation="新词")
        )
        db.session.commit()
        self.assertEqual(self.ancestry(child), {source.id, child.id})
        checked = desk.preview([self.row(child)], self.staff_id, NOW)[0]
        self.assertEqual(checked["status"], "ok", checked)
        self.assertEqual(checked["_prepared"]["fields"]["dictation_word_end"], 40)

    def test_legacy_normalization_needs_key_repeat_audit_and_publish_receipt(self):
        source, child = self.pair()
        repeat = AuditLogEntry.query.filter_by(entity_id=child.id, field="assignment_repeat").one()
        receipt = AuditLogEntry.query.filter_by(entity_id=child.id, field="daily_desk").one()
        cases = [
            (child, "assignment_idempotency_key", "synthetic_unverified_key"),
            (repeat, "metadata_payload", {**repeat.metadata_payload, "mode": "force_repeat"}),
            (receipt, "metadata_payload", {**receipt.metadata_payload, "fingerprint": ""}),
        ]
        for obj, field, invalid in cases:
            with self.subTest(field=field, invalid=invalid):
                original = getattr(obj, field)
                setattr(obj, field, invalid)
                db.session.flush()
                self.assertEqual(self.ancestry(child), {child.id})
                setattr(obj, field, original)
                db.session.flush()
        self.assertEqual(self.ancestry(child), {source.id, child.id})

    def test_legacy_copy_rejects_changed_range_engine_mode_book_or_student(self):
        source, child = self.pair()
        cases = [
            (child, "dictation_word_end", 39),
            (source, "dictation_word_start", 2),
            (source, "dictation_mode", "en_to_cn"),
            (source, "dictation_order", "random"),
            (source, "vocabulary_goal", "reading"),
            (source, "dictation_book_id", self.other_book.id),
            (source, "student_name", self.beta.full_name),
            (source, "date", child.date),
            (child.plan_item, "resource_metadata", "{}"),
        ]
        for obj, field, invalid in cases:
            with self.subTest(field=field):
                original = getattr(obj, field)
                setattr(obj, field, invalid)
                db.session.flush()
                graph = parent_graph(self.alpha.full_name, tasks=[source, child])
                self.assertEqual(ancestors(child.id, graph), {child.id})
                setattr(obj, field, original)
                db.session.flush()
        self.assertEqual(self.ancestry(child), {source.id, child.id})
