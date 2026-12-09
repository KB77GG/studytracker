"""Reading Study assignment, dedupe and immutable makeup on synthetic SQLite."""

import json
from datetime import timedelta

from models import AuditLogEntry, ReadingPassageAnalysis, Task, db
from models_reading_study_tasks import ReadingStudyTaskAttempt
from services import followup_assign, followup_board, followup_catalog, task_daily_desk
from services import reading_study_task_resources as study
from services import task_daily_resources as adapters
from services.task_assignment_duplicates import (
    check_duplicate_assignments,
    resource_identity_from_payload,
    resource_identity_from_task,
)
from services.task_assignment_history import _repeat_payload, serialize_previous_day_assignments
from services.task_planner_history import HistoryIndex
from services.task_planner_resources import catalog as assignment_catalog
from tests.task_progress_support import NOW
from tests.test_followup import FollowupFixture

PASSAGE_ID = "ielts18_test2_p1"


def payload(passage_id=PASSAGE_ID):
    return {
        "passage_id": passage_id,
        "sentences": [
            {
                "id": "A-01",
                "sentence": "The tree is green.",
                "translation": "PRIVATE_REFERENCE_TRANSLATION",
                "structure": [{"text": "The tree", "role": "subject", "level": 1}],
            },
            {
                "id": "A-02",
                "sentence": "The leaves grow.",
                "translation": "PRIVATE_REFERENCE_TRANSLATION",
                "structure": [{"text": "grow", "role": "verb_phrase", "level": 1}],
            },
        ],
    }


class ReadingStudyTaskResourcesTest(FollowupFixture):
    def setUp(self):
        super().setUp()
        self.analysis = self.analysis_row(PASSAGE_ID)

    def analysis_row(self, passage_id, *, status="ready", document=None):
        row = ReadingPassageAnalysis(
            passage_id=passage_id,
            test_id="ielts18_test2_reading",
            source_kind="reading_test",
            passage_title="Synthetic Tree Passage",
            difficulty="simple",
            sentence_count=99,  # Directory uses the actual authoritative payload count.
            content_hash="synthetic-source",
            status=status,
            payload_json=json.dumps(document if document is not None else payload(passage_id)),
        )
        db.session.add(row)
        db.session.commit()
        return row

    def row(self, *, profile=None, day=None, identifier="study_assignment_0001", **form):
        return {
            "id": identifier,
            "action": "new",
            "student_id": (profile or self.alpha).id,
            "date": (day or NOW.date()).isoformat(),
            "minutes": 30,
            "form": {"source": "reading_study", "passage_id": PASSAGE_ID, **form},
        }

    def publish_row(self, row, *, now=NOW):
        checked = followup_assign.check([row], self.staff_id, now=now)
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = followup_assign.publish(
            [row], {row["id"]: checked[0]["fingerprint"]}, self.staff_id, now=now
        )[0]
        self.assertEqual(result["status"], "published", result)
        return db.session.get(Task, result["task_id"])

    def make_source(self, *, status="pending"):
        day = NOW.date() - timedelta(days=1)
        row = self.row(day=day)
        task = self.publish_row(row, now=NOW - timedelta(days=1))
        task.status = status
        db.session.commit()
        return task

    def makeup(self, task):
        return {
            "id": "study_makeup_0001",
            "action": "makeup",
            "student_id": self.alpha.id,
            "source_task_id": task.id,
            "date": NOW.date().isoformat(),
            "minutes": 30,
        }

    def record_sentences(self, task, *, submitted=2, skipped=0):
        for index, sentence_id in enumerate(study.task_snapshot(task)["sentence_ids"]):
            if index >= submitted + skipped:
                break
            done = index < submitted
            db.session.add(
                ReadingStudyTaskAttempt(
                    task_id=task.id,
                    student_id=self.alpha.id,
                    passage_id=PASSAGE_ID,
                    sentence_id=sentence_id,
                    sentence_index=index,
                    status="submitted" if done else "skipped",
                    attempt_count=int(done),
                    first_score=0 if done else None,
                )
            )
        db.session.commit()

    def test_catalog_only_ready_valid_articles_and_no_reference_data(self):
        self.analysis_row("unpublished", status="draft")
        self.analysis_row("empty", document={"sentences": []})
        repeated = payload("repeated")
        repeated["sentences"][1]["id"] = "A-01"
        self.analysis_row("repeated", document=repeated)
        rows = study.catalog()
        self.assertEqual([r["id"] for r in rows], [PASSAGE_ID])
        self.assertEqual(rows[0]["sentence_count"], 2)
        self.assertEqual(rows[0]["selection"]["form"], self.row()["form"])
        serialized = json.dumps(rows)
        self.assertNotIn("PRIVATE_REFERENCE_TRANSLATION", serialized)
        self.assertNotIn("structure", serialized)
        directory = assignment_catalog("reading_study", {"query": "Synthetic", "limit": 10})
        self.assertEqual(directory["items"], rows)

    def test_new_assignment_freezes_authoritative_payload_and_separate_binding(self):
        forged = {"payload": {"sentences": []}, "sentence_ids": ["forged"]}
        task = self.publish_row(self.row(snapshot=forged, question_ids=json.dumps(forged)))
        snapshot = study.task_snapshot(task)
        self.assertEqual(snapshot["payload"], payload())
        self.assertEqual(snapshot["sentence_ids"], ["A-01", "A-02"])
        self.assertEqual(task.grading_mode, "reading_study")
        self.assertIsNone(task.reading_test_id)
        self.assertIsNone(task.reading_passage_number)
        self.assertEqual(task.plan_item.resource_type, "reading_study")
        self.assertEqual(task.plan_item.resource_id, PASSAGE_ID)
        self.assertEqual(json.loads(task.plan_item.resource_metadata), snapshot)
        self.assertTrue(task.reading_access_token)
        self.assertEqual(task.plan_item.access_token, task.reading_access_token)
        self.assertEqual(task.status, "pending")
        other = self.publish_row(self.row(profile=self.beta, identifier="study_assignment_0002"))
        self.assertNotEqual(other.reading_access_token, task.reading_access_token)

    def test_unavailable_or_malformed_article_rejects_new_assignment(self):
        self.analysis.status = "draft"
        db.session.commit()
        checked = followup_assign.check([self.row()], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "error")
        self.assertIn("尚未发布", checked[0]["message"])
        self.analysis.status = "ready"
        self.analysis.payload_json = "invalid-json"
        db.session.commit()
        checked = followup_assign.check([self.row()], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "error")
        self.assertEqual(Task.query.count(), 0)

    def test_changed_article_between_preview_and_publish_is_rejected(self):
        row = self.row()
        checked = followup_assign.check([row], self.staff_id, now=NOW)
        modified = payload()
        modified["sentences"][0]["sentence"] = "A different source sentence."
        self.analysis.payload_json = json.dumps(modified)
        db.session.commit()
        result = followup_assign.publish(
            [row], {row["id"]: checked[0]["fingerprint"]}, self.staff_id, now=NOW
        )[0]
        self.assertEqual(result["status"], "error", result)
        self.assertIn("已变化", result["message"])
        self.assertEqual(Task.query.count(), 0)

    def test_normal_reading_and_study_do_not_occupy_each_other(self):
        ordinary = self.task(self.alpha, NOW.date(), passage=1, test=2)
        task = self.publish_row(self.row())
        identity = resource_identity_from_task(task)
        self.assertEqual(identity["kind"], "reading_study")
        self.assertEqual(identity["base"], (PASSAGE_ID,))
        study_index = HistoryIndex()
        study_index.records = [(identity, [], "already")]
        normal_prepared = adapters.prepare_form(
            {
                "source": "reading",
                "reading_test_id": ordinary.reading_test_id,
                "reading_passage_number": 1,
            }
        )
        self.assertIsNone(study_index.reason(normal_prepared))
        self.assertEqual(resource_identity_from_task(ordinary)["kind"], "reading")

    def test_pending_study_blocks_duplicate_but_completed_allows_explicit_review(self):
        task = self.publish_row(self.row())
        again = self.row(identifier="study_assignment_0002")
        result = followup_assign.check([again], self.staff_id, now=NOW)[0]
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["can_repeat"])
        task.status = "done"
        db.session.commit()
        result = followup_assign.check([again], self.staff_id, now=NOW)[0]
        self.assertFalse(result["can_repeat"])
        self.record_sentences(task)
        result = followup_assign.check([again], self.staff_id, now=NOW)[0]
        self.assertTrue(result["can_repeat"])
        again["form"].update(confirm_repeat=True, force_reason="复习已完成的精读")
        repeated = self.publish_row(again)
        self.assertNotEqual(repeated.id, task.id)
        self.assertEqual(study.task_snapshot(repeated), study.task_snapshot(task))

    def test_same_batch_duplicate_is_rejected_and_direct_history_knows_study(self):
        rows = [self.row(), self.row(identifier="study_assignment_0002")]
        results = followup_assign.check(rows, self.staff_id, now=NOW)
        self.assertEqual([r["status"] for r in results], ["ok", "error"])
        self.assertEqual(results[1]["code"], "batch_overlap")
        task = self.publish_row(rows[0])
        duplicate = check_duplicate_assignments([self.alpha.full_name], rows[0]["form"])
        self.assertEqual(duplicate["resource"]["kind"], "reading_study")
        self.assertTrue(duplicate["blocking"])
        self.assertEqual(
            resource_identity_from_payload(rows[0]["form"]), resource_identity_from_task(task)
        )

    def test_followup_hides_completed_study_only_and_ordinary_reading_does_not_mark_it(self):
        self.task(self.alpha, NOW.date(), status="completed", passage=1, test=2)
        params = {"student_id": self.alpha.id, "kind": "reading_study", "hide_done": True}
        before = followup_catalog.page(params, self.staff_id, now=NOW)
        self.assertEqual(before["total"], 1)
        self.assertFalse(before["items"][0]["done_full"])
        task = self.publish_row(self.row())
        pending = followup_catalog.page(params, self.staff_id, now=NOW)
        self.assertFalse(pending["items"][0]["done_full"])
        task.status = "done"
        db.session.commit()
        still_pending = followup_catalog.page(params, self.staff_id, now=NOW)
        self.assertEqual(still_pending["total"], 1)
        self.record_sentences(task)
        completed = followup_catalog.page(params, self.staff_id, now=NOW)
        self.assertEqual((completed["total"], completed["hidden"]), (0, 1))

    def test_makeup_preserves_frozen_snapshot_after_source_changes_or_retires(self):
        source = self.make_source()
        source.actual_seconds, source.completion_rate = 240, 50
        db.session.commit()
        original = {column.name: getattr(source, column.name) for column in Task.__table__.columns}
        frozen = study.task_snapshot(source)
        self.analysis.payload_json = json.dumps({"sentences": []})
        self.analysis.status = "draft"
        db.session.commit()
        row = self.makeup(source)
        copy_task = self.publish_row(row)
        self.assertEqual(study.task_snapshot(copy_task), frozen)
        self.assertNotEqual(copy_task.reading_access_token, source.reading_access_token)
        self.assertEqual(copy_task.status, "pending")
        self.assertEqual(copy_task.actual_seconds or 0, 0)
        db.session.refresh(source)
        self.assertEqual(
            {c.name: getattr(source, c.name) for c in Task.__table__.columns}, original
        )
        checked = followup_assign.check([row], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "done")
        result = followup_assign.publish([row], {}, self.staff_id, now=NOW)
        self.assertEqual(result[0]["status"], "done")
        self.assertEqual(Task.query.count(), 2)
        audits = AuditLogEntry.query.filter_by(
            entity_id=copy_task.id, field="assignment_repeat"
        ).all()
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0].metadata_payload["source_task_ids"], [source.id])

    def test_makeup_rejects_genuinely_completed_and_open_tasks(self):
        source = self.make_source(status="submitted")
        self.record_sentences(source)
        result = followup_assign.check([self.makeup(source)], self.staff_id, now=NOW)[0]
        self.assertEqual(result["status"], "error")
        self.assertIn("已完成", result["message"])
        ReadingStudyTaskAttempt.query.delete()
        source.status = "pending"
        source.date = NOW.date().isoformat()
        source.plan_item.plan.plan_date = NOW.date()
        db.session.commit()
        tomorrow = self.makeup(source)
        tomorrow["date"] = (NOW.date() + timedelta(days=1)).isoformat()
        result = followup_assign.check([tomorrow], self.staff_id, now=NOW)[0]
        self.assertEqual(result["status"], "error")
        self.assertIn("仍可继续", result["message"])

    def test_workflow_uses_only_task_attempts_and_keeps_skips_unfinished(self):
        task = self.publish_row(self.row())
        task.status = "done"
        task.completion_rate = 100
        task.plan_item.review_status = "approved"
        db.session.commit()
        self.assertEqual(task_daily_desk.workflow(task, self.alpha), ("pending", "精读已提交0/2句"))
        self.record_sentences(task, submitted=0, skipped=2)
        self.assertEqual(
            task_daily_desk.workflow(task, self.alpha), ("in_progress", "精读已提交0/2句")
        )
        rows = ReadingStudyTaskAttempt.query.order_by(ReadingStudyTaskAttempt.id).all()
        rows[0].attempt_count, rows[0].status = 1, "submitted"
        db.session.commit()
        self.assertEqual(
            task_daily_desk.workflow(task, self.alpha), ("in_progress", "精读已提交1/2句")
        )
        rows[1].attempt_count, rows[1].status = 1, "submitted"
        task.status = "pending"
        task.plan_item.review_status = "rejected"
        db.session.commit()
        before = {c.name: getattr(task, c.name) for c in Task.__table__.columns}
        self.assertEqual(
            task_daily_desk.workflow(task, self.alpha), ("completed", "精读已完成（2/2句）")
        )
        self.assertEqual({c.name: getattr(task, c.name) for c in Task.__table__.columns}, before)
        self.assertEqual(task.plan_item.review_status, "rejected")

    def test_broken_snapshot_or_wrong_profile_cannot_complete(self):
        task = self.publish_row(self.row())
        self.record_sentences(task)
        self.assertEqual(task_daily_desk.workflow(task, self.beta), ("pending", "精读记录待核查"))
        task.question_ids = "{}"
        task.status = "done"
        db.session.commit()
        self.assertEqual(task_daily_desk.workflow(task, self.alpha), ("pending", "精读记录待核查"))

    def test_weekly_board_keeps_reading_study_separate_and_counts_real_completion(self):
        ordinary = self.task(self.alpha, NOW.date(), status="completed", passage=1, test=2)
        task = self.publish_row(self.row())
        self.assertEqual(followup_board.category(task), "精读")
        entries = [(t, *task_daily_desk.workflow(t, self.alpha)) for t in (ordinary, task)]
        self.assertEqual(
            followup_board._week(entries),
            [{"name": "阅读", "done": 1, "total": 1}, {"name": "精读", "done": 0, "total": 1}],
        )
        self.record_sentences(task)
        entries[1] = (task, *task_daily_desk.workflow(task, self.alpha))
        self.assertEqual(followup_board._week(entries)[1], {"name": "精读", "done": 1, "total": 1})

    def test_tampered_frozen_snapshot_is_rejected_and_never_loaded_from_current_source(self):
        source = self.make_source()
        changed = json.loads(source.question_ids)
        changed["payload"]["sentences"][0]["sentence"] = "Tampered."
        source.question_ids = json.dumps(changed)
        db.session.commit()
        with self.assertRaisesRegex(ValueError, "快照损坏"):
            study.task_snapshot(source)
        result = followup_assign.check([self.makeup(source)], self.staff_id, now=NOW)[0]
        self.assertEqual(result["status"], "error")
        self.assertIn("快照损坏", result["message"])

    def test_repeat_form_and_teacher_history_do_not_expose_reference_or_token(self):
        source = self.make_source()
        repeat = _repeat_payload(source)
        self.assertEqual((repeat["source"], repeat["passage_id"]), ("reading_study", PASSAGE_ID))
        self.assertEqual(adapters.form_from_task(source)["passage_id"], PASSAGE_ID)
        rows = serialize_previous_day_assignments([source])[self.alpha.full_name]
        self.assertEqual(rows[0]["resource_kind"], "reading_study")
        serialized = json.dumps(rows)
        self.assertNotIn("PRIVATE_REFERENCE_TRANSLATION", serialized)
        self.assertNotIn(source.reading_access_token, serialized)

    def test_direct_daily_desk_works_without_followup_roster_and_staff_guard_remains(self):
        from models_followup import FollowupStudent

        FollowupStudent.query.filter_by(student_id=self.alpha.id).delete()
        db.session.commit()
        row = self.row()
        checked = task_daily_desk.preview([row], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = task_daily_desk.commit(
            [row], {row["id"]: checked[0]["_fingerprint"]}, self.staff_id, now=NOW
        )
        self.assertEqual(result[0]["status"], "published")
        with self.assertRaises(ValueError):
            task_daily_desk.preview([self.row(profile=self.beta)], self.student_user_id, now=NOW)
