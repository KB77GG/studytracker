"""Assigning from the follow-up board on synthetic data; no production data or network."""

import json
from datetime import date, timedelta
from unittest.mock import patch

from models import AuditLogEntry, Task, db
from models_followup import FollowupLog, FollowupStudent
from models_task_planner import (
    TaskPlannerEntry,
    TaskPlannerSeries,
    TaskPlannerSeriesItem,
    TaskPlannerStudent,
)
from services import followup_assign as assign
from services import followup_board as board
from services import task_daily_resources as adapters
from tests.task_progress_support import NOW
from tests.test_followup import DAY, FollowupFixture

YESTERDAY = DAY - timedelta(days=1)


class AssignBase(FollowupFixture):
    def plan(self, profile=None, day=DAY):
        data = assign.plan([(profile or self.alpha).id], self.staff_id, day.isoformat(), now=NOW)
        return data["students"][0]

    def words(self, profile, start, end, day, seconds=0, key=None):
        task = self.assign(
            profile,
            "dictation",
            super().words(self.book, start, end),
            day.isoformat(),
            key or f"w-{profile.id}-{start}-{day}",
        )
        task.actual_seconds = seconds
        db.session.commit()
        return task

    def makeup_row(self, source, profile=None, draft="fu_makeup_draft_01"):
        return {
            "id": draft,
            "action": "makeup",
            "student_id": (profile or self.alpha).id,
            "source_task_id": source.id,
            "date": DAY.isoformat(),
            "minutes": 20,
        }

    def series(self, profile, task, key="synthetic_line_key_001"):
        line = TaskPlannerSeries(
            student_id=profile.id,
            name="合成精读线",
            kind="reading_passage",
            start_date=YESTERDAY,
            end_date=DAY + timedelta(days=3),
            weekday_counts_json="{}",
            definition_json="{}",
            status="ready",
            request_key=key,
            request_hash="x",
            preview_hash="x",
            created_by=self.staff_id,
            updated_by=self.staff_id,
        )
        db.session.add(line)
        db.session.flush()
        prepared = adapters.form_from_task(task)
        entry = TaskPlannerEntry(
            student_id=profile.id,
            target_date=date.fromisoformat(task.date),
            kind="reading_passage",
            title=task.detail,
            selection_json=json.dumps(prepared),
            prepared_json="{}",
            status="published",
            published_task_id=task.id,
            created_by=self.staff_id,
            updated_by=self.staff_id,
        )
        db.session.add(entry)
        db.session.flush()
        db.session.add(
            TaskPlannerSeriesItem(series_id=line.id, entry_id=entry.id, order_index=0, unit_count=1)
        )
        db.session.commit()


class AssignPlanTest(AssignBase):
    def previous(self, result):
        return {t["task_id"]: t for t in result["previous"]["tasks"]}

    def test_previous_day_progress_and_only_untouched_can_be_redone(self):
        # Yesterday: three reading passages; P1 never opened, P2 half done, P3 done.
        untouched = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        half = self.task(self.alpha, YESTERDAY, "pending", passage=2)
        half.actual_seconds = 600
        half.completion_rate = 50
        done = self.task(self.alpha, YESTERDAY, "completed", passage=3)
        db.session.commit()
        result = self.plan()
        self.assertEqual(result["previous"]["date"], YESTERDAY.isoformat())
        tasks = self.previous(result)
        self.assertEqual(list(tasks), [untouched.id, half.id, done.id])
        self.assertEqual(
            {tid: (t["status"], t["can_makeup"]) for tid, t in tasks.items()},
            {
                untouched.id: ("makeup", True),
                half.id: ("partial", False),
                done.id: ("done", False),
            },
        )
        self.assertEqual(tasks[untouched.id]["label"], "没做")
        self.assertEqual(tasks[half.id]["label"], "做了一部分（完成约 50%，用时 10 分钟）")
        for gone in ("makeup", "open", "older_unfinished", "skipped"):
            self.assertNotIn(gone, result)
        # The line continues after the newest item (test 2 P3 done) into test 3.
        self.assertEqual(len(result["next"]), 1, result)
        self.assertEqual(result["next"][0]["form"]["reading_test_id"], "ielts18_test3_reading")
        self.assertEqual(result["next"][0]["form"]["reading_passage_number"], 1)

    def test_next_skips_a_test_done_in_a_mock_exam_but_it_can_still_be_assigned(self):
        from datetime import datetime

        from models import MockExam, MockExamSession

        self.task(self.alpha, YESTERDAY, "completed", passage=2, test=1)
        nxt = self.plan()["next"][0]["form"]
        self.assertEqual(nxt["reading_test_id"], "ielts18_test2_reading")
        exam = MockExam(
            name="合成模考",
            listening_test_id="ielts18_test2",
            reading_test_id="ielts18_test2_reading",
            pincode="0000",
        )
        db.session.add(exam)
        db.session.flush()
        db.session.add(
            MockExamSession(
                exam_id=exam.id,
                student_name=self.alpha.full_name,
                student_profile_id=self.alpha.id,
                access_token="synthetic-mock-token",
                reading_submitted_at=datetime(2026, 11, 20, 3, 0),
            )
        )
        db.session.commit()
        skipped = self.plan()["next"][0]["form"]
        self.assertEqual(
            (skipped["reading_test_id"], skipped["reading_passage_number"]),
            ("ielts18_test3_reading", 1),
        )
        row = {
            "id": "fu_mock_draft_001",
            "action": "new",
            "student_id": self.alpha.id,
            "date": DAY.isoformat(),
            "minutes": 20,
            "form": nxt,
        }
        self.assertEqual(assign.check([row], self.staff_id, now=NOW)[0]["status"], "ok")

    def test_review_of_finished_words_needs_explicit_repeat_and_is_audited(self):
        from datetime import datetime

        from models import VocabularyTaskSettlement

        done = self.words(self.alpha, 1, 10, YESTERDAY)
        self.words(self.alpha, 11, 20, YESTERDAY)  # assigned, never finished
        db.session.add(
            VocabularyTaskSettlement(
                student_id=self.alpha.user_id,
                task_id=done.id,
                queue_token="synthetic-review",
                result_json="{}",
                settled_at=datetime(2026, 11, 30, 12, 0),
            )
        )
        db.session.commit()

        def row(start, end, repeat=False, draft="fu_review_draft_01"):
            form = {
                "source": "material",
                "material_id": f"dictation-{self.book.id}",
                "dictation_word_start": start,
                "dictation_word_end": end,
                "vocabulary_goal": "reading",
                "dictation_mode": "audio_to_en",
                "dictation_order": "sequence",
            }
            if repeat:  # what the table sends after 「这是复习，重新布置」
                form.update(confirm_repeat=True, force_reason="复习已做完的内容（每日跟进表格）")
            return {
                "id": draft,
                "action": "new",
                "student_id": self.alpha.id,
                "date": DAY.isoformat(),
                "minutes": 20,
                "form": form,
            }

        plain = assign.check([row(1, 10)], self.staff_id, now=NOW)[0]
        self.assertEqual(plain["status"], "error")
        self.assertIn("已经布置过", plain["message"])
        unfinished = assign.check([row(11, 20, True)], self.staff_id, now=NOW)[0]
        self.assertEqual(unfinished["status"], "error", "unfinished words still go through 补做")
        self.assertIn("已经布置过", unfinished["message"])
        review = row(1, 10, True)
        checked = assign.check([review], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = assign.publish(
            [review], {review["id"]: checked[0]["fingerprint"]}, self.staff_id, now=NOW
        )
        self.assertEqual(result[0]["status"], "published", result)
        new = db.session.get(Task, result[0]["task_id"])
        self.assertEqual(
            (new.dictation_word_start, new.dictation_word_end, new.date), (1, 10, DAY.isoformat())
        )
        audit = AuditLogEntry.query.filter_by(field="assignment_repeat", entity_id=new.id).one()
        self.assertEqual(audit.metadata_payload["source_task_ids"], [done.id])
        self.assertEqual(audit.metadata_payload["reason"], "复习已做完的内容（每日跟进表格）")

    def test_partly_done_task_gets_next_and_no_makeup(self):
        half = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        half.actual_seconds = 300
        db.session.commit()
        result = self.plan()
        self.assertEqual(
            [(t["status"], t["can_makeup"]) for t in result["previous"]["tasks"]],
            [("partial", False)],
        )
        nxt = result["next"][0]
        self.assertEqual(
            (nxt["form"]["reading_test_id"], nxt["form"]["reading_passage_number"]),
            ("ielts18_test3_reading", 2),
        )
        self.assertTrue(nxt["basis"].startswith("接着 "), nxt["basis"])

    def test_untouched_latest_offers_makeup_instead_of_next(self):
        self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        result = self.plan()
        self.assertTrue(result["previous"]["tasks"][0]["can_makeup"])
        self.assertEqual(result["next"], [])

    def test_vocabulary_partial_continues_words_and_today_skips_line(self):
        self.words(self.alpha, 1, 10, YESTERDAY, seconds=150)
        result = self.plan()
        self.assertEqual(result["previous"]["tasks"][0]["status"], "partial")
        nxt = result["next"][0]
        self.assertEqual(
            (nxt["form"]["dictation_word_start"], nxt["form"]["dictation_word_end"]), (11, 20)
        )
        self.assertEqual(nxt["kind_label"], "词汇")
        self.words(self.alpha, 11, 20, DAY)
        again = self.plan()
        self.assertEqual(again["next"], [])
        self.assertEqual([t["title"] for t in again["today"]], ["四级词汇 Day3 · 第11–20词"])

    def test_untouched_vocabulary_is_makeup(self):
        task = self.words(self.alpha, 1, 10, YESTERDAY)
        result = self.plan()
        self.assertEqual(
            [(t["task_id"], t["can_makeup"]) for t in result["previous"]["tasks"]],
            [(task.id, True)],
        )
        self.assertEqual(result["next"], [])

    def test_any_recorded_progress_counts_as_partly_done(self):
        def started(passage, seconds=0, rate=None, item_seconds=0):
            task = self.task(self.alpha, YESTERDAY, "progress", passage=passage, test=2)
            task.actual_seconds, task.completion_rate = seconds, rate
            task.plan_item.actual_seconds = item_seconds
            db.session.commit()
            return task.id

        brief = started(1, seconds=30)
        answered = started(2, rate=20)
        timed = started(3, item_seconds=300)  # mini-program timer rolled up to the plan item
        tasks = self.previous(self.plan())
        self.assertTrue(
            all(t["status"] == "partial" and not t["can_makeup"] for t in tasks.values())
        )
        self.assertIn("用时 1 分钟", tasks[brief]["label"])
        self.assertIn("完成约 20%", tasks[answered]["label"])
        self.assertIn("用时 5 分钟", tasks[timed]["label"])

    def test_planning_tomorrow_while_today_is_open_offers_next(self):
        # Planning tomorrow at 10:00 today: today's task can still be done until 03:00,
        # so it is not 补做, but the line continues after it.
        self.task(self.alpha, DAY, "pending", passage=1, test=3)
        result = self.plan(day=DAY + timedelta(days=1))
        self.assertEqual(result["previous"]["date"], DAY.isoformat())
        shown = result["previous"]["tasks"][0]
        self.assertEqual((shown["status"], shown["can_makeup"]), ("open", False))
        self.assertIn("03:00", shown["label"])
        nxt = result["next"][0]
        self.assertEqual(
            (nxt["form"]["reading_test_id"], nxt["form"]["reading_passage_number"]),
            ("ielts18_test3_reading", 2),
        )

    def test_unexpected_errors_stay_inside_one_line_or_one_student(self):
        self.task(self.alpha, YESTERDAY, "completed", passage=1, test=3)
        with patch.object(assign.suggestions, "line_of", side_effect=RuntimeError("odd data")):
            result = self.plan()
        self.assertEqual(len(result["previous"]["tasks"]), 1)
        self.assertEqual(result["next"], [])
        with patch.object(assign, "_student_plan", side_effect=RuntimeError("odd data")):
            data = assign.plan(
                [self.alpha.id, self.beta.id], self.staff_id, DAY.isoformat(), now=NOW
            )
        self.assertEqual(
            [s["error"] for s in data["students"]], ["读取布置建议出错，请稍后重试"] * 2
        )

    def test_only_the_previous_day_is_shown(self):
        self.task(self.beta, YESTERDAY - timedelta(days=2), "pending", passage=2, test=3)
        done = self.task(self.beta, YESTERDAY, "completed", passage=1, test=2)
        self.task(self.beta, DAY - timedelta(days=20), "pending", passage=3, test=3)
        result = self.plan(self.beta)
        self.assertEqual(list(self.previous(result)), [done.id])
        self.assertEqual(result["next"][0]["form"]["reading_passage_number"], 2)

    def test_nothing_on_the_previous_day(self):
        self.task(self.beta, YESTERDAY - timedelta(days=1), "pending", passage=1, test=3)
        result = self.plan(self.beta)
        self.assertEqual(result["previous"], {"date": YESTERDAY.isoformat(), "tasks": []})

    def test_already_redone_source_is_marked_and_not_offered_again(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        row = self.makeup_row(source)
        checked = assign.check([row], self.staff_id, now=NOW)
        assign.publish([row], {row["id"]: checked[0]["fingerprint"]}, self.staff_id, now=NOW)
        result = self.plan()
        shown = result["previous"]["tasks"][0]
        self.assertEqual(
            (shown["status"], shown["label"], shown["can_makeup"]), ("redone", "已补做", False)
        )
        self.assertEqual(len(result["today"]), 1)

    def test_auto_series_blocks_makeup_and_next(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=1)
        done = self.task(self.beta, YESTERDAY, "completed", passage=1, test=1)
        self.series(self.alpha, source)
        self.series(self.beta, done, key="synthetic_line_key_002")
        shown = self.plan()["previous"]["tasks"][0]
        self.assertFalse(shown["can_makeup"])
        self.assertIn("自动安排", shown["label"])
        self.assertEqual(self.plan(self.beta)["next"], [])

    def test_paused_auto_entries_are_labelled_and_do_not_hide_next(self):
        self.task(self.beta, YESTERDAY, "completed", passage=1, test=2)
        db.session.add(
            TaskPlannerEntry(
                student_id=self.beta.id,
                target_date=DAY,
                kind="reading_passage",
                title="合成待发阅读",
                selection_json="{}",
                prepared_json="{}",
                status="ready",
                created_by=self.staff_id,
                updated_by=self.staff_id,
            )
        )
        db.session.commit()
        paused = self.plan(self.beta)
        self.assertEqual(
            [t["label"] for t in paused["today"]], ["自动安排已暂停，不会发"], paused["today"]
        )
        self.assertEqual(len(paused["next"]), 1)
        db.session.add(
            TaskPlannerStudent(student_id=self.beta.id, enabled=True, updated_by=self.staff_id)
        )
        db.session.commit()
        running = self.plan(self.beta)
        self.assertEqual([t["label"] for t in running["today"]], ["自动安排待发"])
        self.assertEqual(running["next"], [])

    def test_plan_rejects_past_days_and_students_off_board(self):
        with self.assertRaises(board.FollowupError):
            assign.plan([self.alpha.id], self.staff_id, YESTERDAY.isoformat(), now=NOW)
        FollowupStudent.query.filter_by(student_id=self.beta.id).first().active = False
        db.session.commit()
        with self.assertRaises(board.FollowupError):
            assign.plan([self.beta.id], self.staff_id, DAY.isoformat(), now=NOW)


class AssignPublishTest(AssignBase):
    def test_publish_makeup_and_next_keeps_yesterday_unfinished_and_logs(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        done = self.task(self.alpha, YESTERDAY, "completed", passage=1, test=3)
        result = self.plan()
        rows = [
            self.makeup_row(source),
            {
                "id": "fu_next_draft_0001",
                "action": "new",
                "student_id": self.alpha.id,
                "date": DAY.isoformat(),
                "minutes": 25,
                "form": result["next"][0]["form"],
            },
            {
                "id": "fu_custom_draft_01",
                "action": "new",
                "student_id": self.alpha.id,
                "date": DAY.isoformat(),
                "minutes": 15,
                "form": {
                    "source": "custom",
                    "category": "雅思-写作-逻辑链",
                    "detail": "改写作文第二段",
                },
            },
        ]
        checked = assign.check(rows, self.staff_id, now=NOW)
        self.assertEqual([r["status"] for r in checked], ["ok", "ok", "ok"], checked)
        prints = {r["id"]: r["fingerprint"] for r in checked}
        published = assign.publish(rows, prints, self.staff_id, now=NOW)
        self.assertEqual([r["status"] for r in published], ["published"] * 3, published)
        db.session.refresh(source)
        self.assertEqual(source.status, "pending")
        view = self.row(board.board(DAY.isoformat(), self.staff_id, now=NOW), self.alpha)
        self.assertEqual(view["yesterday"]["label"], "部分完成")
        self.assertEqual((view["today"]["done"], view["today"]["total"]), (0, 3))
        log = FollowupLog.query.filter_by(field="assign").one()
        self.assertTrue(log.new_value.startswith("布置 3 项："), log.new_value)
        self.assertEqual(
            AuditLogEntry.query.filter_by(field="daily_desk").count(), 3, "desk audit reused"
        )
        # Retrying the same drafts is idempotent: nothing is added twice.
        again = assign.publish(rows, prints, self.staff_id, now=NOW)
        self.assertEqual([r["status"] for r in again], ["done"] * 3, again)
        self.assertEqual(Task.query.filter_by(date=DAY.isoformat()).count(), 3)
        self.assertEqual(FollowupLog.query.filter_by(field="assign").count(), 1)
        self.assertIsNotNone(done)

    def test_rows_must_be_board_students_and_simple_actions(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        with self.assertRaises(board.FollowupError):
            assign.check([dict(self.makeup_row(source), action="manual")], self.staff_id, now=NOW)
        with self.assertRaises(board.FollowupError):
            assign.check(
                [dict(self.makeup_row(source), date=YESTERDAY.isoformat())], self.staff_id, now=NOW
            )
        FollowupStudent.query.filter_by(student_id=self.alpha.id).first().active = False
        db.session.commit()
        with self.assertRaises(board.FollowupError):
            assign.check([self.makeup_row(source)], self.staff_id, now=NOW)

    def test_completed_source_check_reports_desk_reason_unchanged(self):
        # The desk still decides; a stale or tampered draft gets its normal error.
        source = self.task(self.alpha, YESTERDAY, "completed", passage=1)
        checked = assign.check([self.makeup_row(source)], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "error")
        self.assertIn("已完成", checked[0]["message"])


class AssignApiTest(FollowupFixture):
    def login(self):
        from flask import g

        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.staff_id)
            session["_fresh"] = True
        g.pop("_login_user", None)

    @patch("services.task_date_gate._local_now", return_value=NOW)
    def test_csrf_and_plan_round_trip(self, _clock):
        # Makeup is available after the 03:00 cutoff, not just after midnight.
        # Freeze the API's shared clock as well as the fixture assignment date.
        today = DAY
        self.task(self.alpha, today - timedelta(days=1), "pending", passage=1)
        body = {"student_ids": [self.alpha.id], "date": today.isoformat()}
        self.assertEqual(self.client.post("/api/followup/assign/plan", json=body).status_code, 401)
        self.login()
        self.assertEqual(
            self.client.post("/api/followup/assign/plan", json=body).get_json()["error"], "csrf"
        )
        token = self.client.get("/api/followup/board").get_json()["csrf_token"]
        headers = {"X-CSRF-Token": token}
        data = self.client.post("/api/followup/assign/plan", json=body, headers=headers).get_json()
        self.assertTrue(data["ok"], data)
        student = data["students"][0]
        offered = [t for t in student["previous"]["tasks"] if t["can_makeup"]]
        self.assertEqual(len(offered), 1, student)
        row = {
            "id": "fu_api_makeup_001",
            "action": "makeup",
            "student_id": self.alpha.id,
            "source_task_id": offered[0]["task_id"],
            "date": today.isoformat(),
        }
        checked = self.client.post(
            "/api/followup/assign/preview", json={"rows": [row]}, headers=headers
        ).get_json()
        self.assertEqual(checked["rows"][0]["status"], "ok", checked)
        done = self.client.post(
            "/api/followup/assign/commit",
            json={"rows": [row], "fingerprints": {row["id"]: checked["rows"][0]["fingerprint"]}},
            headers=headers,
        ).get_json()
        self.assertEqual(done["results"][0]["status"], "published", done)

    @patch("services.task_date_gate._local_now", return_value=NOW)
    def test_previous_day_makeup_opens_at_0300_not_midnight(self, clock):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        self.login()
        token = self.client.get("/api/followup/board").get_json()["csrf_token"]
        headers = {"X-CSRF-Token": token}
        body = {"student_ids": [self.alpha.id], "date": DAY.isoformat()}
        row = {
            "id": "fu_cutoff_makeup_001",
            "action": "makeup",
            "student_id": self.alpha.id,
            "source_task_id": source.id,
            "date": DAY.isoformat(),
        }
        for hour, minute, second, allowed in ((0, 0, 0, False), (2, 59, 59, False), (3, 0, 0, True)):
            with self.subTest(beijing_time=f"{hour:02}:{minute:02}:{second:02}"):
                clock.return_value = NOW.replace(hour=hour, minute=minute, second=second)
                data = self.client.post("/api/followup/assign/plan", json=body, headers=headers).get_json()
                self.assertTrue(data["ok"], data)
                previous = data["students"][0]["previous"]["tasks"]
                self.assertEqual(len(previous), 1)
                self.assertEqual(previous[0]["task_id"], source.id)
                self.assertEqual(previous[0]["can_makeup"], allowed)
                self.assertEqual(previous[0]["status"], "makeup" if allowed else "open")
                checked = self.client.post(
                    "/api/followup/assign/preview", json={"rows": [row]}, headers=headers
                ).get_json()["rows"][0]
                self.assertEqual(checked["status"], "ok" if allowed else "error", checked)
                if not allowed:
                    self.assertIn("原任务仍可继续", checked["message"])
                self.assertEqual(Task.query.count(), 1, "planning/preview must not create a makeup task")
