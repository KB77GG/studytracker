"""Review and makeup conflicts on isolated synthetic SQLite data."""

import json
from datetime import timedelta

from models import AuditLogEntry, Task, VocabularyTaskSettlement, db
from models_task_planner import TaskPlannerEntry
from services import followup_assign as assign
from services import task_daily_resources as adapters
from services.task_assignment_duplicates import write_repeat_audit
from tests.task_progress_support import NOW
from tests.test_followup_assign import DAY, YESTERDAY, AssignBase


class DailyConflictTest(AssignBase):
    def review(self, task, confirmed=False, draft="synthetic_review_001"):
        form = adapters.form_from_task(task)
        if confirmed:
            form.update(confirm_repeat=True, force_reason="合成明确复习")
        return {
            "id": draft,
            "action": "new",
            "student_id": self.alpha.id,
            "date": DAY.isoformat(),
            "minutes": 20,
            "form": form,
        }

    def check(self, rows):
        return assign.check(rows, self.staff_id, now=NOW)

    def publish(self, rows, checked=None):
        checked = checked or self.check(rows)
        return assign.publish(
            rows, {r["id"]: r.get("fingerprint") for r in checked}, self.staff_id, now=NOW
        )

    def settle(self, task):
        db.session.add(
            VocabularyTaskSettlement(
                student_id=self.alpha.user_id,
                task_id=task.id,
                queue_token=f"synthetic-settlement-{task.id}",
                result_json="{}",
                settled_at=NOW.replace(tzinfo=None),
            )
        )
        db.session.commit()

    def test_completed_makeup_can_be_reviewed_without_changing_unfinished_ancestor(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        completed = self.task(self.alpha, YESTERDAY, "completed", passage=1)
        write_repeat_audit(
            [completed], actor_id=self.staff_id, reason="合成补做", source_task_id=old.id
        )
        db.session.commit()
        before = (old.status, old.actual_seconds, old.plan_item_id, completed.status)
        plain = self.check([self.review(completed)])[0]
        self.assertEqual(
            (plain["code"], plain["can_repeat"]), ("repeat_confirmation_required", True)
        )
        row = self.review(completed, confirmed=True)
        result = self.publish([row])[0]
        self.assertEqual(result["status"], "published", result)
        self.assertEqual(
            (old.status, old.actual_seconds, old.plan_item_id, completed.status), before
        )
        audit = AuditLogEntry.query.filter_by(
            entity_id=result["task_id"], field="assignment_repeat"
        ).one()
        self.assertEqual(audit.metadata_payload["source_task_ids"], [completed.id])
        self.assertEqual(self.publish([row])[0]["status"], "done")
        self.assertEqual(Task.query.count(), 3)

    def test_makeup_over_completed_words_requires_confirmation_and_keeps_both_audits(self):
        old = self.words(self.alpha, 1, 10, YESTERDAY - timedelta(days=1))
        self.settle(old)
        source = self.words(self.alpha, 1, 10, YESTERDAY)
        row = self.makeup_row(source)
        plain = self.check([row])[0]
        self.assertEqual(
            (plain["code"], plain["can_repeat"]), ("repeat_confirmation_required", True)
        )
        row.update(confirm_repeat=True, force_reason="明确复习旧词并补做")
        result = self.publish([row])[0]
        self.assertEqual(result["status"], "published", result)
        task = db.session.get(Task, result["task_id"])
        self.assertEqual((task.dictation_word_start, task.dictation_word_end), (1, 10))
        audits = AuditLogEntry.query.filter_by(
            entity_id=result["task_id"], field="assignment_repeat"
        ).all()
        modes = {a.metadata_payload["mode"]: a.metadata_payload for a in audits}
        self.assertEqual(modes["daily_makeup"]["source_task_id"], source.id)
        self.assertEqual(modes["daily_review"]["source_task_ids"], [old.id])
        self.assertEqual(modes["daily_review"]["reason"], "明确复习旧词并补做")
        self.assertEqual(source.status, "pending")
        self.assertEqual(self.publish([row])[0]["status"], "done")
        self.assertEqual(Task.query.count(), 3)

    def test_unstarted_word_review_can_be_made_up_on_successive_days(self):
        first = self.words(self.alpha, 1, 10, YESTERDAY - timedelta(days=1))
        self.settle(first)
        settlement = VocabularyTaskSettlement.query.filter_by(task_id=first.id).one()
        settlement.settled_at = (NOW - timedelta(days=2)).replace(tzinfo=None)
        db.session.commit()
        review = self.review(first, confirmed=True)
        review["date"] = YESTERDAY.isoformat()

        def publish_at(row, now):
            checked = assign.check([row], self.staff_id, now=now)[0]
            self.assertEqual(checked["status"], "ok", checked)
            fingerprints = {row["id"]: checked["fingerprint"]}
            result = assign.publish([row], fingerprints, self.staff_id, now=now)[0]
            self.assertEqual(result["status"], "published", result)
            retry = assign.publish([row], fingerprints, self.staff_id, now=now)[0]
            self.assertEqual((retry["status"], retry["task_id"]), ("done", result["task_id"]))
            return db.session.get(Task, result["task_id"])

        latest = publish_at(review, NOW - timedelta(days=1))
        for offset in range(3):
            now = NOW + timedelta(days=offset)
            before = {
                column.name: getattr(latest, column.name) for column in Task.__table__.columns
            }
            plan = assign.plan([self.alpha.id], self.staff_id, now.date().isoformat(), now=now)
            previous = plan["students"][0]["previous"]["tasks"]
            self.assertTrue(
                next(task for task in previous if task["task_id"] == latest.id)["can_makeup"]
            )
            self.assertEqual(latest.status, "pending")
            self.assertFalse(latest.actual_seconds)
            # Choosing a new review still conflicts with the unstarted attempt;
            # source-linked makeup is the supported continuation, without a round limit.
            direct = self.review(latest, confirmed=True, draft=f"direct_review_day_{offset}")
            direct["date"] = now.date().isoformat()
            self.assertEqual(assign.check([direct], self.staff_id, now=now)[0]["status"], "error")
            row = self.makeup_row(latest, draft=f"review_makeup_day_{offset}")
            row["date"] = now.date().isoformat()
            next_task = publish_at(row, now)
            self.assertEqual(
                {column.name: getattr(latest, column.name) for column in Task.__table__.columns},
                before,
            )
            latest = next_task
        self.assertEqual(Task.query.count(), 5)

    def test_independent_expired_unfinished_work_blocks_new_but_allows_makeup(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        latest = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        blocked = self.check([self.review(old, confirmed=True)])[0]
        self.assertEqual((blocked["status"], blocked["can_repeat"]), ("error", False))
        before = self.records(old, latest)
        row = self.makeup_row(latest)
        result = self.publish([row])[0]
        self.assertEqual(result["status"], "published", result)
        new = db.session.get(Task, result["task_id"])
        self.assertEqual(self.records(old, latest), before)
        self.assertEqual((new.status, new.actual_seconds), ("pending", 0))
        receipt = AuditLogEntry.query.filter_by(entity_id=new.id, field="daily_desk").one()
        self.assertEqual(receipt.metadata_payload["expired_unfinished_overlap_task_ids"], [old.id])
        audit = AuditLogEntry.query.filter_by(entity_id=new.id, field="assignment_repeat").one()
        self.assertEqual(audit.metadata_payload["source_task_ids"], [latest.id])
        self.assertEqual(self.publish([row])[0]["task_id"], new.id)
        self.assertEqual(Task.query.count(), 3)

    @staticmethod
    def records(*tasks):
        return [
            (
                {c.name: getattr(task, c.name) for c in Task.__table__.columns},
                {c.name: getattr(task.plan_item, c.name) for c in task.plan_item.__table__.columns},
            )
            for task in tasks
        ]

    def test_makeup_of_one_passage_does_not_resolve_old_whole_test(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        old.reading_passage_number = None  # historical whole-test assignment
        db.session.commit()
        source = self.task(self.alpha, YESTERDAY, "pending", passage=2)
        before = self.records(old, source)
        result = self.publish([self.makeup_row(source)])[0]
        self.assertEqual(result["status"], "published", result)
        made = db.session.get(Task, result["task_id"])
        self.assertEqual(made.reading_passage_number, 2)
        self.assertEqual(self.records(old, source), before)
        from services.task_daily_history import ancestors, parent_graph

        self.assertNotIn(old.id, ancestors(made.id, parent_graph(self.alpha.full_name)))
        made.status = "completed"
        db.session.commit()
        new_p1 = self.review(old, confirmed=True)
        new_p1["form"]["reading_passage_number"] = 1
        self.assertEqual(self.check([new_p1])[0]["status"], "error")

    def test_unsettled_word_history_keeps_original_ranges_and_progress(self):
        older = self.words(self.alpha, 1, 10, YESTERDAY - timedelta(days=2))
        old = self.words(self.alpha, 1, 20, YESTERDAY - timedelta(days=1))
        older.status = old.status = "done"  # no settlement, still unfinished
        older.actual_seconds, old.actual_seconds = 45, 180
        source = self.words(self.alpha, 1, 20, YESTERDAY)
        db.session.commit()
        before = self.records(older, old, source)
        result = self.publish([self.makeup_row(source)])[0]
        self.assertEqual(result["status"], "published", result)
        made = db.session.get(Task, result["task_id"])
        self.assertEqual((made.dictation_word_start, made.dictation_word_end), (1, 20))
        self.assertEqual(self.records(older, old, source), before)
        self.assertEqual(VocabularyTaskSettlement.query.count(), 0)

    def test_submitted_overlap_remains_blocked_for_makeup(self):
        self.task(self.alpha, YESTERDAY - timedelta(days=1), "submitted", passage=1)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        result = self.check([self.makeup_row(source)])[0]
        self.assertEqual((result["status"], result["can_repeat"]), ("error", False))
        self.assertIn("等批改", result["message"])

    def test_newer_target_day_and_future_overlap_remain_blocked(self):
        source = self.task(self.alpha, YESTERDAY - timedelta(days=2), "pending", passage=1)
        overlap = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        for day in (YESTERDAY, DAY, DAY + timedelta(days=1)):
            with self.subTest(day=day):
                overlap.date = day.isoformat()
                overlap.plan_item.plan.plan_date = day
                db.session.commit()
                result = self.check([self.makeup_row(source)])[0]
                self.assertEqual((result["status"], result["can_repeat"]), ("error", False))
        self.assertEqual(Task.query.count(), 2)

    def test_historical_overlap_still_under_active_series_is_not_waived(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        self.series(self.alpha, old)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        result = self.check([self.makeup_row(source)])[0]
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(Task.query.count(), 2)

    def test_makeup_overlap_changes_between_check_and_publish_require_recheck(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        row = self.makeup_row(source)
        checked = self.check([row])
        self.assertEqual(checked[0]["status"], "ok", checked)
        old.actual_seconds = 123
        db.session.commit()
        result = self.publish([row], checked)[0]
        self.assertEqual(result["status"], "error", result)
        self.assertIn("变化", result["message"])
        self.assertEqual(Task.query.count(), 2)
        old.status = "submitted"
        db.session.commit()
        self.assertEqual(self.publish([row], checked)[0]["status"], "error")

    def test_same_batch_two_makeups_and_other_source_retry_do_not_duplicate(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        row = self.makeup_row(source, draft="newer_source_makeup")
        older_row = self.makeup_row(old, draft="older_source_makeup")
        checked = self.check([row, older_row])
        self.assertEqual(checked[0]["status"], "ok", checked)
        self.assertEqual((checked[1]["code"], checked[1]["can_repeat"]), ("batch_overlap", False))
        result = self.publish([row, older_row], checked)
        self.assertEqual([r["status"] for r in result], ["published", "error"], result)
        self.assertEqual(self.check([older_row])[0]["status"], "error")
        self.assertEqual(Task.query.count(), 3)

    def test_expired_makeup_does_not_waive_pending_entry(self):
        old = self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        row = self.makeup_row(source)
        checked = self.check([row])
        prepared = adapters.prepare_from_task(old)
        db.session.add(
            TaskPlannerEntry(
                student_id=self.alpha.id,
                target_date=DAY + timedelta(days=1),
                kind=prepared["kind"],
                title=prepared["title"],
                selection_json="{}",
                prepared_json=json.dumps(prepared),
                status="ready",
                created_by=self.staff_id,
                updated_by=self.staff_id,
            )
        )
        db.session.commit()
        self.assertEqual(self.publish([row], checked)[0]["status"], "error")
        self.assertEqual(Task.query.count(), 2)

    def test_makeup_cutoff_remains_three_am_with_older_overlap(self):
        self.task(self.alpha, YESTERDAY - timedelta(days=1), "pending", passage=1)
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        row = self.makeup_row(source)
        for hour, minute, second, expected in (
            (0, 0, 0, "error"),
            (2, 59, 59, "error"),
            (3, 0, 0, "ok"),
        ):
            checked = assign.check(
                [row], self.staff_id, now=NOW.replace(hour=hour, minute=minute, second=second)
            )[0]
            self.assertEqual(checked["status"], expected, checked)

    def test_submitted_and_unsettled_vocabulary_explain_why_review_is_unavailable(self):
        submitted = self.task(self.alpha, YESTERDAY, "submitted", passage=1)
        result = self.check([self.review(submitted)])[0]
        self.assertFalse(result["can_repeat"])
        self.assertIn("等批改", result["message"])
        words = self.words(self.alpha, 1, 10, YESTERDAY)
        words.status = "done"  # modern vocabulary must have a real settlement
        db.session.commit()
        result = self.check([self.review(words, confirmed=True)])[0]
        self.assertFalse(result["can_repeat"])
        self.assertIn("结算", result["message"])
        self.settle(words)
        self.assertTrue(self.check([self.review(words)])[0]["can_repeat"])

    def test_completed_ancestry_does_not_exempt_unfinished_overlapping_words(self):
        old = self.words(self.alpha, 1, 10, YESTERDAY - timedelta(days=1))
        completed = self.words(self.alpha, 1, 10, YESTERDAY)
        write_repeat_audit(
            [completed], actor_id=self.staff_id, reason="合成补做", source_task_id=old.id
        )
        self.settle(completed)
        self.words(self.alpha, 11, 20, YESTERDAY)
        row = self.review(completed, confirmed=True)
        self.assertEqual(self.check([row])[0]["status"], "ok")
        row["form"].update(dictation_word_start=5, dictation_word_end=15)
        blocked = self.check([row])[0]
        self.assertEqual((blocked["status"], blocked["can_repeat"]), ("error", False))

    def test_pending_entry_is_not_waived_and_commit_rechecks_it(self):
        completed = self.task(self.alpha, YESTERDAY, "completed", passage=1)
        row = self.review(completed, confirmed=True)
        checked = self.check([row])
        self.assertEqual(checked[0]["status"], "ok")
        prepared = adapters.prepare_form(row["form"])
        entry = TaskPlannerEntry(
            student_id=self.alpha.id,
            target_date=DAY + timedelta(days=1),
            kind=prepared["kind"],
            title=prepared["title"],
            selection_json="{}",
            prepared_json=json.dumps(prepared),
            status="ready",
            created_by=self.staff_id,
            updated_by=self.staff_id,
        )
        db.session.add(entry)
        db.session.commit()
        for blocked in (self.check([row])[0], self.publish([row], checked)[0]):
            self.assertFalse(blocked["can_repeat"])
            self.assertIn("待", blocked["message"])
        self.assertEqual(Task.query.count(), 1)

    def test_repeat_confirmation_needs_reason_and_completed_status_at_commit(self):
        completed = self.task(self.alpha, YESTERDAY, "completed", passage=1)
        row = self.review(completed, confirmed=True)
        checked = self.check([row])
        row["form"]["force_reason"] = ""
        self.assertTrue(self.check([row])[0]["can_repeat"])
        row["form"]["force_reason"] = "合成明确复习"
        completed.status = "pending"
        db.session.commit()
        blocked = self.publish([row], checked)[0]
        self.assertEqual((blocked["status"], blocked["can_repeat"]), ("error", False))
        self.assertEqual(Task.query.count(), 1)

    def test_batch_overlap_does_not_offer_a_futile_confirmation_in_either_order(self):
        completed = self.task(self.alpha, YESTERDAY, "completed", passage=1)
        confirmed = self.review(completed, confirmed=True, draft="synthetic_confirmed_001")
        candidate = self.review(completed, draft="synthetic_candidate_001")
        candidate["student_id"] = str(self.alpha.id)  # Valid API input is normalized consistently.
        for rows in ([confirmed, candidate], [candidate, confirmed]):
            checked = {row["id"]: row for row in self.check(rows)}
            self.assertEqual(checked[confirmed["id"]]["status"], "ok")
            self.assertEqual(
                (checked[candidate["id"]]["code"], checked[candidate["id"]]["can_repeat"]),
                ("batch_overlap", False),
            )
        candidate["form"].update(confirm_repeat=True, force_reason="合成明确复习")
        checked = self.check([confirmed, candidate])
        self.assertEqual((checked[1]["code"], checked[1]["can_repeat"]), ("batch_overlap", False))

    def test_new_pick_overlaps_selected_makeup_and_explains_the_selected_duplicate(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        makeup, selected = self.makeup_row(source), self.review(source)
        for rows in ([makeup, selected], [selected, makeup]):
            checked = {row["id"]: row for row in self.check(rows)}
            self.assertEqual(checked[makeup["id"]]["status"], "ok")
            conflict = checked[selected["id"]]
            self.assertEqual((conflict["code"], conflict["can_repeat"]), ("batch_overlap", False))
            self.assertIn("本批已选", conflict["message"])

    def test_same_day_completed_review_remains_allowed_but_unfinished_does_not(self):
        completed = self.task(self.alpha, DAY, "completed", passage=1)
        self.assertEqual(self.check([self.review(completed, confirmed=True)])[0]["status"], "ok")
        completed.status = "pending"
        db.session.commit()
        result = self.check([self.review(completed, confirmed=True)])[0]
        self.assertEqual((result["status"], result["can_repeat"]), ("error", False))
