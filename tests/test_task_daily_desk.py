"""Daily desk contracts on synthetic SQLite; never imports the production app."""

import copy
import json
from datetime import date

from flask import g

from api.task_daily_desk import task_daily_desk_bp
from models import AuditLogEntry, PlanItem, Task, db
from models_task_planner import TaskPlannerEntry, TaskPlannerSeries, TaskPlannerSeriesItem
from services import task_daily_desk as desk
from services import task_daily_resources as adapters
from tests.task_progress_support import NOW, ProgressFixture


class DailyDeskTest(ProgressFixture):
    def setUp(self):
        super().setUp()
        self.app.register_blueprint(task_daily_desk_bp)

    def source(self, profile=None, day="2026-11-27", status="pending"):
        task = self.assign(
            profile or self.alpha,
            "reading_passage",
            self.reading(1, 1),
            day,
            "source-" + str(Task.query.count()),
        )
        task.status = status
        db.session.commit()
        return task

    def makeup(self, task, **kw):
        return dict(
            id="makeup_synthetic_001",
            action="makeup",
            student_id=self.alpha.id,
            source_task_id=task.id,
            date="2026-12-01",
            minutes=20,
            **kw,
        )

    def custom(self, **kw):
        row = dict(
            id="new_synthetic_001",
            action="new",
            student_id=self.alpha.id,
            date="2026-12-01",
            minutes=15,
            form={"source": "custom", "category": "口语练习", "detail": "课堂讨论准备"},
        )
        row.update(kw)
        return row

    def check(self, rows):
        return desk.preview(rows, self.staff_id, now=NOW)

    def publish(self, rows, preview=None):
        checked = preview or self.check(rows)
        return desk.commit(
            rows, {r["id"]: r.get("_fingerprint") for r in checked}, self.staff_id, now=NOW
        )

    def test_makeup_preserves_source_scores_and_links_new_plan(self):
        source = self.source()
        source.actual_seconds = 125
        source.accuracy = 30
        source.feedback_text = "保留历史反馈"
        db.session.commit()
        row = self.makeup(source)
        before = (
            source.status,
            source.actual_seconds,
            source.accuracy,
            source.feedback_text,
            source.plan_item_id,
        )
        checked = self.check([row])
        self.assertEqual(checked[0]["status"], "ok")
        result = self.publish([row], checked)
        self.assertEqual(result[0]["status"], "published", result)
        new = db.session.get(Task, result[0]["task_id"])
        self.assertEqual(
            (
                source.status,
                source.actual_seconds,
                source.accuracy,
                source.feedback_text,
                source.plan_item_id,
            ),
            before,
        )
        self.assertEqual(new.status, "pending")
        self.assertFalse(new.student_submitted)
        self.assertEqual(new.actual_seconds, 0)
        self.assertNotEqual(new.plan_item_id, source.plan_item_id)
        self.assertNotEqual(new.reading_access_token, source.reading_access_token)
        audit = AuditLogEntry.query.filter_by(entity_id=new.id, field="assignment_repeat").one()
        self.assertEqual(audit.metadata_payload["source_task_id"], source.id)

    def test_lost_response_retry_and_other_browser_do_not_duplicate(self):
        source = self.source()
        row = self.makeup(source)
        first = self.publish([row])
        row["id"] = "different_browser_002"
        second = self.publish([row])
        self.assertEqual(second[0]["status"], "done")
        self.assertEqual(first[0]["task_id"], second[0]["task_id"])
        self.assertEqual(Task.query.count(), 2)

    def test_new_task_retry(self):
        row = self.custom()
        a = self.publish([row])
        b = self.publish([row])
        self.assertEqual(a[0]["status"], "published", a)
        self.assertEqual(b[0]["status"], "done")
        self.assertEqual(Task.query.count(), 1)

    def test_changed_source_after_preview_rejected(self):
        source = self.source()
        row = self.makeup(source)
        before = self.check([row])
        source.status = "done"
        db.session.commit()
        result = self.publish([row], before)
        self.assertEqual(result[0]["status"], "error")
        self.assertEqual(Task.query.count(), 1)

    def test_changed_content_or_minutes_after_preview_rejected(self):
        row = self.custom()
        checked = self.check([row])
        row["minutes"] = 55
        result = self.publish([row], checked)
        self.assertEqual(result[0]["status"], "error")
        self.assertEqual(Task.query.count(), 0)

    def test_submitted_completed_current_and_future_are_not_makeup(self):
        for state, day in [
            ("submitted", "2026-11-27"),
            ("done", "2026-11-27"),
            ("pending", "2026-12-01"),
            ("pending", "2026-12-02"),
        ]:
            source = self.source(day=day, status=state)
            self.assertEqual(self.check([self.makeup(source)])[0]["status"], "error")

    def test_source_student_mismatch_rejected(self):
        source = self.source(profile=self.beta)
        self.assertEqual(self.check([self.makeup(source)])[0]["status"], "error")

    def test_other_independent_overlap_is_not_exempt(self):
        source = self.source()
        self.source(day="2026-11-28")
        result = self.check([self.makeup(source)])
        self.assertEqual(result[0]["status"], "error")
        self.assertIn("已经布置", result[0]["message"])

    def test_new_selection_cross_type_whole_reading_overlap(self):
        self.source()
        row = self.custom(form={"source": "reading", "reading_test_id": "ielts18_test1_reading"})
        self.assertEqual(self.check([row])[0]["status"], "error")

    def test_custom_and_new_reading_same_batch(self):
        row = self.custom()
        read = self.custom(
            id="new_reading_002",
            form={
                "source": "reading",
                "reading_test_id": "ielts18_test2_reading",
                "reading_passage_number": 2,
            },
        )
        result = self.publish([row, read])
        self.assertEqual([r["status"] for r in result], ["published", "published"], result)
        self.assertEqual(Task.query.count(), 2)
        self.assertEqual(PlanItem.query.count(), 2)

    def test_duplicate_in_batch_and_failure_isolation(self):
        row = self.custom(
            form={
                "source": "reading",
                "reading_test_id": "ielts18_test2_reading",
                "reading_passage_number": 2,
            }
        )
        other = copy.deepcopy(row)
        other["id"] = "duplicate_read_003"
        result = self.publish([row, other])
        self.assertEqual([r["status"] for r in result], ["published", "error"], result)
        self.assertEqual(Task.query.count(), 1)

    def line(self, source):
        line = TaskPlannerSeries(
            student_id=self.alpha.id,
            name="合成精读线",
            kind="reading_passage",
            start_date=date(2026, 11, 27),
            end_date=date(2026, 12, 3),
            weekday_counts_json="{}",
            definition_json="{}",
            status="ready",
            request_key="synthetic_line_key_001",
            request_hash="x",
            preview_hash="x",
            created_by=self.staff_id,
            updated_by=self.staff_id,
        )
        db.session.add(line)
        db.session.flush()
        entries = []
        for i, day in enumerate([date(2026, 11, 27), date(2026, 12, 2)]):
            prepared = adapters.prepare_form(
                {
                    "source": "reading",
                    "reading_test_id": "ielts18_test1_reading",
                    "reading_passage_number": 1 if i == 0 else 2,
                }
            )
            entry = TaskPlannerEntry(
                student_id=self.alpha.id,
                target_date=day,
                kind="reading_passage",
                title=prepared["title"],
                selection_json=json.dumps(prepared["selection"]),
                prepared_json=json.dumps(prepared),
                status="published" if i == 0 else "ready",
                published_task_id=source.id if i == 0 else None,
                created_by=self.staff_id,
                updated_by=self.staff_id,
            )
            db.session.add(entry)
            db.session.flush()
            entries.append(entry)
            db.session.add(
                TaskPlannerSeriesItem(
                    series_id=line.id, entry_id=entry.id, order_index=i, unit_count=1
                )
            )
        db.session.commit()
        return line, entries

    def test_manual_takeover_explicit_preview_and_atomic_makeup(self):
        source = self.source()
        line, entries = self.line(source)
        row = self.makeup(source)
        self.assertEqual(self.check([row])[0]["status"], "error")
        row["manual_series_confirmed"] = True
        self.assertEqual(self.check([row])[0]["status"], "error")
        manual = dict(
            id="manual_synthetic_003", action="manual", student_id=self.alpha.id, series_id=line.id
        )
        checked = self.check([row, manual])
        self.assertEqual([r["status"] for r in checked], ["ok", "ok"], checked)
        self.assertEqual(len(checked[1]["impacts"]), 1)
        result = self.publish([row, manual], checked)
        self.assertTrue(all(r["status"] == "published" for r in result), result)
        self.assertEqual(entries[0].status, "published")
        self.assertEqual(entries[1].status, "cancelled")
        self.assertEqual(line.status, "cancelled")
        self.assertEqual(source.status, "pending")

    def test_takeover_changed_after_preview_does_not_cancel(self):
        source = self.source()
        line, entries = self.line(source)
        row = dict(
            id="manual_synthetic_003", action="manual", student_id=self.alpha.id, series_id=line.id
        )
        checked = self.check([row])
        entries[1].version += 1
        db.session.commit()
        result = self.publish([row], checked)
        self.assertEqual(result[0]["status"], "error")
        self.assertEqual(entries[1].status, "ready")

    def test_board_old_unfinished_and_new_makeup_not_both_actionable(self):
        source = self.source(day="2026-10-01")
        row = self.makeup(source)
        before = desk.board([self.alpha.id], self.staff_id, "2026-12-01", NOW)["students"][0]
        self.assertEqual(before["pending_count"], 1)
        self.publish([row])
        after = desk.board([self.alpha.id], self.staff_id, "2026-12-01", NOW)["students"][0]
        self.assertEqual(after["pending_count"], 0)
        self.assertEqual(len(after["today"]), 1)

    def test_partial_review_overrides_old_submitted_state(self):
        source = self.source(status="submitted")
        source.plan_item.review_status = "partial"
        db.session.commit()
        self.assertEqual(desk.workflow(source, self.alpha)[0], "partial")
        self.assertEqual(self.check([self.makeup(source)])[0]["status"], "ok")

    def test_legacy_words_do_not_switch_to_vocabulary_v2(self):
        prepared = adapters.prepare_form(
            {
                "source": "material",
                "material_id": f"dictation-{self.book.id}",
                "dictation_word_start": 1,
                "dictation_word_end": 10,
                "vocabulary_goal": "",
            }
        )
        self.assertEqual(prepared["fields"]["vocabulary_goal"], None)
        task = adapters.create(
            self.alpha, prepared, self.staff_id, "2026-12-01", 20, "", "legacy_words_daily"
        )
        self.assertIsNone(task.vocabulary_goal)

    def test_preview_has_no_writes_or_credentials(self):
        source = self.source()
        count = db.session.connection().exec_driver_sql("SELECT total_changes()").scalar()
        result = self.check([self.makeup(source)])
        self.assertEqual(
            db.session.connection().exec_driver_sql("SELECT total_changes()").scalar(), count
        )
        payload = json.dumps([desk.public(r) for r in result])
        self.assertNotIn(source.reading_access_token, payload)
        self.assertNotIn("reference_answer", payload)

    def login(self, user_id=None):
        g.pop("_login_user", None)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id or self.staff_id)
            session["_fresh"] = True

    def test_auth_csrf_and_no_store(self):
        self.assertEqual(self.client.get("/api/task-daily/bootstrap").status_code, 401)
        self.login(self.student_user_id)
        self.assertEqual(self.client.get("/api/task-daily/bootstrap").status_code, 403)
        self.login()
        boot = self.client.get("/api/task-daily/bootstrap")
        self.assertIn("no-store", boot.headers["Cache-Control"])
        self.assertEqual(
            self.client.post("/api/task-daily/preview", json={"rows": [self.custom()]}).status_code,
            403,
        )
        csrf = boot.json["csrf_token"]
        self.assertEqual(
            self.client.post(
                "/api/task-daily/preview",
                json={"rows": [self.custom()]},
                headers={"X-CSRF-Token": csrf, "Origin": "https://other.invalid"},
            ).status_code,
            403,
        )

    def test_suggestion_uses_completed_source_and_preserves_one_passage(self):
        from services.task_daily_suggestions import suggest

        source = self.source(status="done")
        result = suggest(
            {"student_id": self.alpha.id, "source_task_id": source.id, "date": "2026-12-01"},
            self.staff_id,
            NOW,
        )
        self.assertEqual(result["form"]["reading_passage_number"], 2)
        self.assertEqual(result["form"]["reading_test_id"], "ielts18_test1_reading")
        self.assertEqual(Task.query.count(), 1)

    def test_suggestion_refuses_unfinished_and_newer_assignment(self):
        from services.task_daily_suggestions import suggest

        source = self.source()
        with self.assertRaises(ValueError):
            suggest(
                {"student_id": self.alpha.id, "source_task_id": source.id, "date": "2026-12-01"},
                self.staff_id,
                NOW,
            )
        source.status = "done"
        db.session.commit()
        self.assign(
            self.alpha, "reading_passage", self.reading(1, 2), "2026-12-02", "later_assignment"
        )
        with self.assertRaises(ValueError):
            suggest(
                {"student_id": self.alpha.id, "source_task_id": source.id, "date": "2026-12-01"},
                self.staff_id,
                NOW,
            )

    def test_new_key_content_mismatch_is_not_reported_as_success(self):
        row = self.custom()
        self.publish([row])
        row["form"]["detail"] = "另一个课堂任务"
        self.assertEqual(self.check([row])[0]["status"], "error")
        self.assertEqual(Task.query.count(), 1)

    def test_completed_repeat_allowed_with_reason_but_pending_never_waived(self):
        source = self.source(status="done")
        form = adapters.form_from_task(source)
        row = self.custom(form=form)
        self.assertEqual(self.check([row])[0]["status"], "error")
        form.update(confirm_repeat=True, force_reason="完整复训")
        self.assertEqual(self.check([row])[0]["status"], "ok")
        source.status = "pending"
        db.session.commit()
        self.assertEqual(self.check([row])[0]["status"], "error")

    def test_malformed_rows_and_non_staff_cannot_publish(self):
        for rows in [[None], ["x"], [{}], [], [self.custom(), self.custom()]]:
            with self.assertRaises(ValueError):
                self.check(rows)
        from services.task_planner import TaskPlannerError

        with self.assertRaises(TaskPlannerError):
            desk.preview([self.custom()], self.student_user_id, NOW)

    def test_speaking_and_material_are_native_tasks(self):
        from models import MaterialBank, Question, SpeakingBook, SpeakingPhrase

        book = SpeakingBook(title="合成口语", phrase_count=2, created_by=self.staff_id)
        material = MaterialBank(title="合成翻译", type="translation", created_by=self.staff_id)
        db.session.add_all([book, material])
        db.session.flush()
        db.session.add_all(
            [
                SpeakingPhrase(book_id=book.id, sequence=1, phrase="hello"),
                SpeakingPhrase(book_id=book.id, sequence=2, phrase="world"),
            ]
        )
        q = Question(
            material_id=material.id,
            sequence=1,
            question_type="text",
            content="Translate",
            reference_answer="Hello",
        )
        db.session.add(q)
        db.session.commit()
        rows = [
            self.custom(
                form={
                    "source": "material",
                    "material_id": f"speaking-{book.id}",
                    "speaking_phrase_start": 1,
                    "speaking_phrase_end": 2,
                }
            ),
            self.custom(
                id="material_draft_002",
                form={
                    "source": "material",
                    "material_id": str(material.id),
                    "question_ids": json.dumps([q.id]),
                },
            ),
        ]
        results = self.publish(rows)
        self.assertEqual([r["status"] for r in results], ["published", "published"], results)
        self.assertEqual(
            {t.plan_item.resource_type for t in Task.query.all()}, {"speaking", "material"}
        )

    def test_audited_old_reassignments_are_ancestors_only_for_identical_content(self):
        from services.task_assignment_duplicates import write_repeat_audit

        old = self.source(day="2026-11-25")
        newer = self.source(day="2026-11-27")
        write_repeat_audit([newer], actor_id=self.staff_id, reason="补做", source_task_id=old.id)
        db.session.commit()
        self.assertEqual(desk._ancestry(newer), {old.id, newer.id})
        self.assertEqual(self.check([self.makeup(newer)])[0]["status"], "ok")
        newer.reading_passage_number = 2
        db.session.commit()
        self.assertEqual(desk._ancestry(newer), {newer.id})

    def test_cutoff_at_0300_and_independent_subjects(self):
        from datetime import datetime

        from services.task_date_gate import SHANGHAI

        source = self.source(day="2026-11-30")
        row = self.makeup(source)
        early = datetime(2026, 12, 1, 2, 59, 59, tzinfo=SHANGHAI)
        cutoff = datetime(2026, 12, 1, 3, 0, 0, tzinfo=SHANGHAI)
        self.assertEqual(desk.preview([row], self.staff_id, early)[0]["status"], "error")
        self.assertEqual(desk.preview([row], self.staff_id, cutoff)[0]["status"], "ok")
        self.assertEqual(
            [r["status"] for r in self.publish([row, self.custom()])], ["published", "published"]
        )

    def test_concurrent_same_source_commits_create_exactly_one_task(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        row = self.makeup(self.source())
        checked = self.check([row])
        expected = {checked[0]["id"]: checked[0]["_fingerprint"]}
        staff_id, barrier = self.staff_id, Barrier(2)
        db.session.remove()

        def worker():
            with self.app.app_context():
                barrier.wait(timeout=5)
                return desk.commit([row], expected, staff_id, NOW)[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(lambda _: worker(), range(2)))
        self.assertEqual(sorted(r["status"] for r in result), ["done", "published"], result)
        self.assertEqual(Task.query.count(), 2)

    def test_failed_takeover_also_blocks_makeup(self):
        source = self.source()
        line, entries = self.line(source)
        manual = dict(
            id="manual_synthetic_003", action="manual", student_id=self.alpha.id, series_id=line.id
        )
        rows = [self.makeup(source), manual]
        checked = self.check(rows)
        entries[1].version += 1
        db.session.commit()
        result = self.publish(rows, checked)
        self.assertTrue(all(r["status"] == "error" for r in result), result)
        self.assertEqual(Task.query.count(), 1)

    def test_intensive_zero_based_sentences_and_writing_roundtrip(self):
        from services.writing_assignments import catalog_options

        payload = {
            "id": "ielts10_test1_s1",
            "title": "合成精听",
            "audio": "synthetic.mp3",
            "parts": [{"segments": [{"text": "One"}, {"text": "Two"}]}],
        }
        (self.root / "static/listening/ielts10_test1_s1.json").write_text(json.dumps(payload))
        (self.root / "static/listening/synthetic.mp3").write_bytes(b"synthetic-audio")
        option = catalog_options()[0]
        forms = [
            {
                "source": "listening",
                "listening_exercise_id": "ielts10_test1_s1",
                "listening_resource_type": "intensive",
                "question_ids": "[0]",
                "listening_training_mode": "system",
            },
            {
                "source": "writing",
                "writing_resource_type": option["resource_type"],
                "writing_resource_id": option["id"],
            },
        ]
        rows = [self.custom(id=f"adapter_draft_{i:04d}", form=f) for i, f in enumerate(forms)]
        results = self.publish(rows)
        self.assertEqual([r["status"] for r in results], ["published", "published"], results)
        tasks = [db.session.get(Task, r["task_id"]) for r in results]
        self.assertEqual(json.loads(tasks[0].question_ids), [0])
        self.assertEqual(adapters.form_from_task(tasks[1])["writing_resource_id"], option["id"])
        self.assertEqual(tasks[1].plan_item.resource_type, "writing_exercise")
