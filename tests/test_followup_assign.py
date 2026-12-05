"""Assigning from the follow-up board on synthetic data; no production data or network."""

import json
from datetime import date, timedelta

from models import AuditLogEntry, Task, db
from models_followup import FollowupLog, FollowupStudent
from models_task_planner import TaskPlannerEntry, TaskPlannerSeries, TaskPlannerSeriesItem
from services import followup_assign as assign
from services import followup_board as board
from services import task_daily_resources as adapters
from services.task_date_gate import beijing_now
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
    def makeups(self, result):
        return {m["task_id"]: m for m in result["makeup"]}

    def test_all_unfinished_listed_only_not_started_preselected(self):
        # Yesterday: three reading passages; P1 never opened, P2 half done, P3 done.
        untouched = self.task(self.alpha, YESTERDAY, "pending", passage=1)
        half = self.task(self.alpha, YESTERDAY, "pending", passage=2)
        half.actual_seconds = 600
        half.completion_rate = 50
        self.task(self.alpha, YESTERDAY, "completed", passage=3)
        db.session.commit()
        result = self.plan()
        makeups = self.makeups(result)
        self.assertEqual(set(makeups), {untouched.id, half.id})
        fresh, partial = makeups[untouched.id], makeups[half.id]
        self.assertEqual(
            (fresh["label"], fresh["started"], fresh["suggested"]), ("没开始做", False, True)
        )
        self.assertEqual(fresh["blocked"], "")
        # The assistant decides: a partly done task is offered but never pre-selected.
        self.assertTrue(partial["started"])
        self.assertFalse(partial["suggested"])
        self.assertIn("做了一部分", partial["label"])
        self.assertIn("50%", partial["label"])
        self.assertEqual([m["task_id"] for m in result["makeup"]], [untouched.id, half.id])
        self.assertIn("只在提交时记录", fresh["note"])
        self.assertEqual(partial["note"], "", "a recorded partial needs no submit-only caveat")
        # The line continues after the newest item (test 2 P3 done) into test 3.
        self.assertEqual(len(result["next"]), 1, result)
        self.assertEqual(result["next"][0]["form"]["reading_test_id"], "ielts18_test3_reading")
        self.assertEqual(result["next"][0]["form"]["reading_passage_number"], 1)

    def test_single_partly_done_task_gets_next_and_optional_makeup(self):
        half = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        half.actual_seconds = 300
        db.session.commit()
        result = self.plan()
        self.assertEqual(list(self.makeups(result)), [half.id])
        self.assertFalse(result["makeup"][0]["suggested"])
        nxt = result["next"][0]
        self.assertEqual(
            (nxt["form"]["reading_test_id"], nxt["form"]["reading_passage_number"]),
            ("ielts18_test3_reading", 2),
        )
        self.assertIn("做了一部分", nxt["basis"])

    def test_untouched_latest_offers_makeup_instead_of_next(self):
        self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        result = self.plan()
        self.assertEqual(len(result["makeup"]), 1)
        self.assertEqual(result["next"], [])

    def test_vocabulary_partial_continues_words_and_today_skips_line(self):
        self.words(self.alpha, 1, 10, YESTERDAY, seconds=150)
        result = self.plan()
        self.assertTrue(result["makeup"][0]["started"])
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
        self.assertEqual([m["task_id"] for m in result["makeup"]], [task.id])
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
        makeups = self.makeups(self.plan())
        self.assertEqual(set(makeups), {brief, answered, timed})
        self.assertTrue(all(m["started"] and not m["suggested"] for m in makeups.values()))
        self.assertIn("用时 1 分钟", makeups[brief]["label"])
        self.assertIn("完成约 20%", makeups[answered]["label"])
        self.assertIn("用时 5 分钟", makeups[timed]["label"])

    def test_submit_only_reading_makeup_is_flagged_for_judgment(self):
        self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        self.words(self.beta, 1, 10, YESTERDAY)
        self.assertIn("只在提交时记录", self.plan()["makeup"][0]["note"])
        self.assertEqual(self.plan(self.beta)["makeup"][0]["note"], "")

    def test_still_open_task_is_not_makeup_or_next(self):
        # Planning tomorrow at 10:00 today: today's task can still be done until 03:00.
        self.task(self.alpha, DAY, "pending", passage=1, test=3)
        result = self.plan(day=DAY + timedelta(days=1))
        self.assertEqual(result["makeup"], [])
        self.assertEqual(len(result["open"]), 1)
        self.assertEqual(result["next"], [])
        self.assertIn("作答时间内", result["skipped"][0])

    def test_completed_older_makeup_and_window(self):
        self.task(self.beta, YESTERDAY - timedelta(days=2), "pending", passage=2, test=3)
        self.task(self.beta, YESTERDAY, "completed", passage=1, test=2)
        self.task(self.beta, DAY - timedelta(days=20), "pending", passage=3, test=3)
        result = self.plan(self.beta)
        self.assertEqual(len(result["makeup"]), 1)
        self.assertFalse(result["makeup"][0]["suggested"], "not from the last assignment day")
        self.assertEqual(result["older_unfinished"], 1)
        self.assertEqual(result["next"][0]["form"]["reading_passage_number"], 2)

    def test_already_redone_source_is_not_offered_again(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=3)
        row = self.makeup_row(source)
        checked = assign.check([row], self.staff_id, now=NOW)
        assign.publish([row], {row["id"]: checked[0]["fingerprint"]}, self.staff_id, now=NOW)
        result = self.plan()
        self.assertEqual(result["makeup"], [])
        self.assertEqual(len(result["today"]), 1)

    def test_auto_series_blocks_makeup_and_next(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=1)
        done = self.task(self.beta, YESTERDAY, "completed", passage=1, test=1)
        self.series(self.alpha, source)
        self.series(self.beta, done, key="synthetic_line_key_002")
        alpha = self.plan()
        self.assertIn("自动安排", alpha["makeup"][0]["blocked"])
        beta = self.plan(self.beta)
        self.assertEqual(beta["next"], [])
        self.assertIn("自动安排", beta["skipped"][0])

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

    def test_assistant_may_redo_a_partly_done_task(self):
        half = self.task(self.alpha, YESTERDAY, "progress", passage=1)
        half.actual_seconds = 900
        db.session.commit()
        row = self.makeup_row(half)
        checked = assign.check([row], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = assign.publish(
            [row], {row["id"]: checked[0]["fingerprint"]}, self.staff_id, now=NOW
        )
        self.assertEqual(result[0]["status"], "published", result)
        db.session.refresh(half)
        self.assertEqual((half.status, half.actual_seconds), ("progress", 900))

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

    def test_csrf_and_plan_round_trip(self):
        today = beijing_now().date()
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
        self.assertEqual(len(student["makeup"]), 1)
        row = {
            "id": "fu_api_makeup_001",
            "action": "makeup",
            "student_id": self.alpha.id,
            "source_task_id": student["makeup"][0]["task_id"],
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
