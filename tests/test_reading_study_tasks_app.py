"""Real app route integration; run only with the private-config regression runner."""

import json
import re
import sys
import time
import unittest
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import jwt

from models import (
    AuditLogEntry,
    PlanItem,
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentProfile,
    StudyPlan,
    Task,
    TeacherStudentLink,
    User,
    db,
)
from models_reading_study_tasks import ReadingStudyTaskAttempt
from services.task_date_gate import beijing_today
from tests.test_practice_center_batch1 import Elements


class ReadingStudyTasksAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Never import app/.env on a plain unittest discovery invocation.
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app

    def setUp(self):
        suffix = uuid.uuid4().hex[:12]
        self.passage_id = "synthetic_study_" + suffix + "_p1"
        self.test_id = "synthetic_study_" + suffix
        self.student_name = "精读集成合成学生" + suffix
        self.day = beijing_today().isoformat()
        self.draft_id = "reading_study_integration_" + suffix
        with self.app.app_context():
            staff = User(
                username="study_staff_" + suffix,
                password_hash="synthetic-unused",
                role=User.ROLE_TEACHER,
                is_active=True,
            )
            learner = User(
                username="study_student_" + suffix,
                password_hash="synthetic-unused",
                role=User.ROLE_STUDENT,
                is_active=True,
            )
            db.session.add_all([staff, learner])
            db.session.flush()
            student = StudentProfile(
                full_name=self.student_name, user_id=learner.id, primary_teacher_id=staff.id
            )
            db.session.add(student)
            db.session.flush()
            db.session.add(TeacherStudentLink(teacher_id=staff.id, student_id=student.id))
            payload = {
                "schema_version": 1,
                "passage_id": self.passage_id,
                "passage_title": "Synthetic integrated passage",
                "source_kind": "reading_test",
                "test_id": self.test_id,
                "difficulty": "simple",
                "sentences": [
                    {
                        "id": "A-0" + str(number),
                        "paragraph_label": "A",
                        "sentence_index": number,
                        "sentence": sentence,
                        "translation": "PRIVATE_REFERENCE_TRANSLATION",
                        "structure": [
                            {"text": "The cat", "role": "subject", "level": 1},
                            {"text": verb, "role": "verb_phrase", "level": 1},
                        ],
                        "difficult_points": [],
                        "expressions": [],
                    }
                    for number, sentence, verb in (
                        (1, "The cat sat.", "sat"),
                        (2, "The cat ran.", "ran"),
                    )
                ],
            }
            db.session.add(
                ReadingPassageAnalysis(
                    passage_id=self.passage_id,
                    test_id=self.test_id,
                    source_kind="reading_test",
                    passage_title=payload["passage_title"],
                    difficulty="simple",
                    sentence_count=2,
                    content_hash="synthetic",
                    status="ready",
                    payload_json=json.dumps(payload),
                )
            )
            db.session.commit()
            self.student_id, self.learner_id, self.staff_id = student.id, learner.id, staff.id
        self.staff = self.app.test_client()
        self.student = self.app.test_client()
        for client, account_id in ((self.staff, self.staff_id), (self.student, self.learner_id)):
            with client.session_transaction() as session:
                session["_user_id"] = str(account_id)
                session["_fresh"] = True

    def tearDown(self):
        with self.app.app_context():
            ReadingStudyTaskAttempt.query.filter_by(student_id=self.student_id).delete()
            ReadingStudySentenceAttempt.query.filter_by(student_id=self.student_id).delete()
            AuditLogEntry.query.filter_by(actor_id=self.staff_id).delete()
            Task.query.filter_by(student_name=self.student_name).delete()
            plans = [row.id for row in StudyPlan.query.filter_by(student_id=self.student_id)]
            PlanItem.query.filter(PlanItem.plan_id.in_(plans)).delete(synchronize_session=False)
            StudyPlan.query.filter_by(student_id=self.student_id).delete()
            TeacherStudentLink.query.filter_by(student_id=self.student_id).delete()
            StudentProfile.query.filter_by(id=self.student_id).delete()
            ReadingPassageAnalysis.query.filter_by(passage_id=self.passage_id).delete()
            User.query.filter(User.id.in_([self.staff_id, self.learner_id])).delete(
                synchronize_session=False
            )
            db.session.commit()

    def publish(self):
        catalog = self.staff.get(
            "/api/reading-study/assignment/catalog", query_string={"query": self.passage_id}
        )
        self.assertEqual(catalog.status_code, 200, catalog.json)
        self.assertNotIn("PRIVATE_REFERENCE_TRANSLATION", catalog.get_data(as_text=True))
        choice = next(item for item in catalog.json["items"] if item["id"] == self.passage_id)
        bootstrap = self.staff.get("/api/task-daily/bootstrap")
        self.assertEqual(bootstrap.status_code, 200, bootstrap.json)
        self.assertIn(self.student_id, [item["id"] for item in bootstrap.json["students"]])
        headers = {"X-CSRF-Token": bootstrap.json["csrf_token"]}
        row = {
            "id": self.draft_id,
            "action": "new",
            "student_id": self.student_id,
            "date": self.day,
            "minutes": 30,
            "note": "合成集成测试",
            "form": choice["selection"]["form"],
        }
        preview = self.staff.post("/api/task-daily/preview", json={"rows": [row]}, headers=headers)
        self.assertEqual(preview.status_code, 200, preview.json)
        checked = preview.json["rows"][0]
        self.assertEqual(checked["status"], "ok", checked)
        body = {"rows": [row], "fingerprints": {row["id"]: checked["fingerprint"]}}
        committed = self.staff.post("/api/task-daily/commit", json=body, headers=headers)
        self.assertEqual(committed.status_code, 200, committed.json)
        result = committed.json["results"][0]
        self.assertEqual(result["status"], "published", result)
        self.task_id = result["task_id"]
        with self.app.app_context():
            task = db.session.get(Task, self.task_id)
            self.token, self.item_id = task.reading_access_token, task.plan_item_id
            self.assertEqual(task.grading_mode, "reading_study")
            self.assertFalse(task.reading_test_id)
            self.assertEqual(task.plan_item.access_token, self.token)
        return result

    def submit(self, sentence_id, *, action="submit"):
        response = self.student.post(
            "/api/reading-study/attempts",
            json={
                "task_id": self.task_id,
                "token": self.token,
                "passage_id": self.passage_id,
                "sentence_id": sentence_id,
                "action": action,
                # Intentionally incorrect: completion must not have a score threshold.
                "marks": [{"label": "object", "start": 0, "end": 0}],
            },
        )
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def test_dashboard_retains_only_available_prior_manual_homework(self):
        day = beijing_today() - timedelta(days=6)
        with self.app.app_context():
            plan = StudyPlan(student_id=self.student_id, plan_date=day,
                             created_by=self.staff_id, status=StudyPlan.STATUS_PUBLISHED)
            for title, role, locked in [
                ("仍可作答", "teacher", False),
                ("已锁定", "teacher", True),
                ("助教旧任务", "assistant", False),
                ("旧规则", None, False),
            ]:
                db.session.add(PlanItem(
                    plan=plan, exam_system="IELTS", module="合成任务", task_name=title,
                    locked=locked, homework_role=role,
                ))
            db.session.commit()
        page = self.student.get("/student/today")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("往日老师作业", html)
        self.assertIn("合成任务 · 仍可作答", html)
        self.assertEqual(html.count("合成任务 ·"), 1)
        self.assertIn((day + timedelta(days=7)).strftime("老师布置 · 7 天有效 · %m月%d日 03:00 截止"), html)

    def test_teacher_assignment_student_completion_and_staff_review(self):
        self.publish()
        page = self.staff.get("/tasks", query_string={"task_id": self.task_id})
        self.assertEqual(page.status_code, 200)
        page_html = page.get_data(as_text=True)
        self.assertIn("老师布置 · 7 天有效", page_html)
        self.assertIn((beijing_today() + timedelta(days=7)).isoformat(), page_html)
        source_values = [
            attrs.get("value")
            for _, attrs in Elements(page_html).rows
            if attrs.get("name") == "task_source"
        ]
        self.assertIn("reading", source_values)
        self.assertNotIn("reading_study", source_values)
        self.assertIn('data-reading-mode="study"', page_html)
        self.assertLess(
            page_html.index('id="readingSelectRow"'), page_html.index('id="readingStudyAssignment"')
        )
        self.assertLess(
            page_html.index('id="readingStudyAssignment"'),
            page_html.index('id="readingPassageRow"'),
        )
        row_html = re.search(
            rf'<tr data-id="{self.task_id}"[^>]*>.*?</tr>',
            page.get_data(as_text=True),
            re.S,
        ).group()
        self.assertIn('data-grading-mode="reading_study"', row_html)
        self.assertIn("逐句提交自动记录", row_html)
        self.assertIn("查看精读记录", row_html)
        self.assertIn(
            f"/reading/study/review?student_id={self.student_id}&amp;task_id={self.task_id}",
            row_html,
        )
        controls = Elements(row_html)
        for class_name in ("progress-input", "accuracy-input", "status-select"):
            self.assertIn("disabled", controls.with_class(class_name)[0])
        self.assertEqual(controls.with_class("accuracy-input")[0]["value"], "")
        self.assertFalse(controls.with_class("btn-edit"))
        self.assertFalse(controls.with_class("btn-start"))
        listed = self.student.get("/api/practice/tasks")
        self.assertEqual(listed.status_code, 200, listed.json)
        task = next(
            row
            for group in listed.json["groups"].values()
            for row in group
            if row["id"] == self.task_id
        )
        self.assertEqual(task["category"], "精读")
        target = urlsplit(task["url"])
        self.assertEqual(target.path, "/reading/study/" + self.test_id)
        self.assertEqual(parse_qs(target.query)["task_id"], [str(self.task_id)])
        self.assertEqual(parse_qs(target.query)["token"], [self.token])
        page = self.student.get(target.path + "?" + target.query)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Synthetic integrated passage", page.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(
                ReadingStudyTaskAttempt.query.filter_by(task_id=self.task_id).count(), 0
            )

        skipped = self.submit("A-01", action="skip")
        self.assertEqual(skipped["task"]["submitted_count"], 0)
        self.assertFalse(skipped["task"]["completed"])
        first = self.submit("A-01")
        self.assertEqual(first["result"]["summary"]["score"], 0)
        self.assertEqual(first["task"]["submitted_count"], 1)
        self.assertFalse(first["task"]["completed"])
        final = self.submit("A-02")
        self.assertTrue(final["task"]["completed"])
        self.assertEqual(final["task"]["submitted_count"], 2)
        self.assertFalse(final["task"]["can_write"])
        with self.app.app_context():
            task = db.session.get(Task, self.task_id)
            self.assertEqual((task.status, task.completion_rate, task.accuracy), ("done", 100, 0))
            self.assertTrue(task.student_submitted)
            self.assertEqual(task.plan_item.student_status, PlanItem.STUDENT_SUBMITTED)
            self.assertEqual(task.plan_item.review_status, PlanItem.REVIEW_APPROVED)
            from services.web_practice_reporting import web_practice_task_report

            report = web_practice_task_report(task, include_items=True)
            self.assertTrue(report["completed"])
            self.assertEqual(report["summary"]["attempted_total"], 2)
            self.assertEqual(len(report["items"]), 2)
            self.assertIn("首次提交前看过解析", report["items"][0]["student_answer"])
        detail = self.staff.get(
            f"/api/reading-study/review/students/{self.student_id}/tasks/{self.task_id}"
        )
        self.assertEqual(detail.status_code, 200, detail.json)
        self.assertTrue(detail.json["task"]["completed"])
        self.assertEqual(len(detail.json["sentences"]), 2)
        self.assertTrue(detail.json["sentences"][0]["attempt"]["skipped_before_submit"])
        self.assertNotIn(self.token, detail.get_data(as_text=True))
        completed_page = self.staff.get("/tasks", query_string={"task_id": self.task_id})
        completed_row = re.search(
            rf'<tr data-id="{self.task_id}"[^>]*>.*?</tr>',
            completed_page.get_data(as_text=True),
            re.S,
        ).group()
        self.assertNotIn(f'/tasks/{self.task_id}/review"', completed_row)
        self.assertNotIn(">批改</a>", completed_row)
        self.assertEqual(Elements(completed_row).with_class("accuracy-input")[0]["value"], "0.0")
        self.assertIn('<span class="accuracy-suffix">分</span>', completed_row)

    def test_unscorable_sentences_complete_without_inventing_a_zero_score(self):
        with self.app.app_context():
            passage = ReadingPassageAnalysis.query.filter_by(passage_id=self.passage_id).one()
            payload = json.loads(passage.payload_json)
            for sentence in payload["sentences"]:
                sentence["structure"] = [
                    {"text": sentence["sentence"], "role": "main_clause", "level": 1}
                ]
            passage.payload_json = json.dumps(payload)
            db.session.commit()
        self.publish()
        self.submit("A-01")
        self.submit("A-02")
        with self.app.app_context():
            task = db.session.get(Task, self.task_id)
            self.assertEqual(task.status, "done")
            self.assertEqual(task.completion_rate, 100)
            self.assertIsNone(task.accuracy)
        page = self.staff.get("/tasks", query_string={"task_id": self.task_id})
        row = re.search(
            rf'<tr data-id="{self.task_id}"[^>]*>.*?</tr>', page.get_data(as_text=True), re.S
        ).group()
        self.assertEqual(Elements(row).with_class("accuracy-input")[0]["value"], "")

    def test_generic_staff_routes_cannot_forge_completion(self):
        self.publish()
        attempts = [
            (
                f"/api/tasks/{self.task_id}/edit",
                {"json": {"status": "done", "completion_rate": 100}},
            ),
            (f"/api/tasks/{self.task_id}/review", {"data": {"completion_rate": "100"}}),
            (f"/teacher/grading/{self.task_id}/submit", {"data": {"completion_rate": "100"}}),
            (f"/api/plan-items/{self.item_id}/review", {"json": {"status": "approved"}}),
        ]
        for path, body in attempts:
            with self.subTest(path=path):
                response = self.staff.post(path, **body)
                self.assertEqual(response.status_code, 409, response.get_data(as_text=True))
                self.assertEqual(response.json["error"], "reading_study_managed")
                with self.app.app_context():
                    task = db.session.get(Task, self.task_id)
                    self.assertEqual(task.status, "pending")
                    self.assertFalse(task.student_submitted)
                    self.assertNotEqual(task.plan_item.review_status, PlanItem.REVIEW_APPROVED)
                    self.assertEqual(
                        ReadingStudyTaskAttempt.query.filter_by(task_id=self.task_id).count(), 0
                    )

    def test_same_name_profiles_cannot_read_each_others_study_links(self):
        self.publish()
        with self.app.app_context():
            other_user = User(
                username="same_name_study_" + uuid.uuid4().hex[:12],
                password_hash="synthetic-unused",
                role=User.ROLE_STUDENT,
                is_active=True,
            )
            db.session.add(other_user)
            db.session.flush()
            other_profile = StudentProfile(user_id=other_user.id, full_name=self.student_name)
            db.session.add(other_profile)
            db.session.commit()
            other_user_id, other_profile_id = other_user.id, other_profile.id

        def cleanup_other_identity():
            with self.app.app_context():
                StudentProfile.query.filter_by(id=other_profile_id).delete()
                User.query.filter_by(id=other_user_id).delete()
                db.session.commit()

        self.addCleanup(cleanup_other_identity)
        other = self.app.test_client()
        with other.session_transaction() as session:
            session["_user_id"] = str(other_user_id)
            session["_fresh"] = True
        response = other.get("/api/practice/tasks")
        self.assertEqual(response.status_code, 200, response.json)
        self.assertNotIn(
            self.task_id,
            [row["id"] for group in response.json["groups"].values() for row in group],
        )
        self.assertNotIn(self.token, response.get_data(as_text=True))

        # A logged-in account remains authoritative even with an ambiguous name session.
        with self.student.session_transaction() as session:
            session["practice_student_name"] = self.student_name
        owner = self.student.get("/api/practice/tasks")
        self.assertEqual(owner.status_code, 200, owner.json)
        owned = [row for group in owner.json["groups"].values() for row in group]
        self.assertEqual([row["id"] for row in owned], [self.task_id])
        self.assertIn(self.token, owned[0]["url"])

        anonymous = self.app.test_client()
        with anonymous.session_transaction() as session:
            session["practice_student_name"] = self.student_name
        ambiguous = anonymous.get("/api/practice/tasks")
        self.assertEqual(ambiguous.status_code, 401, ambiguous.json)
        self.assertEqual(ambiguous.json["error"], "not_verified")
        self.assertNotIn(self.token, ambiguous.get_data(as_text=True))

    def test_miniprogram_home_detail_and_webview_keep_capability_and_read_only_dates(self):
        self.publish()
        stamp = int(time.time())
        bearer = jwt.encode(
            {"sub": str(self.learner_id), "iat": stamp, "exp": stamp + 3600},
            self.app.config["SECRET_KEY"],
            algorithm="HS256",
        )
        headers = {"Authorization": f"Bearer {bearer}"}
        task_path = f"/api/miniprogram/student/tasks/{self.task_id}"
        for offset, read_only in ((1, True), (-8, True), (-6, False), (-2, False), (0, False)):
            day = beijing_today() + timedelta(days=offset)
            with self.app.app_context():
                task = db.session.get(Task, self.task_id)
                task.date, task.plan_item.plan.plan_date = day.isoformat(), day
                db.session.commit()
            detail = self.student.get(task_path, headers=headers)
            self.assertEqual(detail.status_code, 200, detail.json)
            payload = detail.json["task"]
            self.assertEqual(payload["web_practice"]["kind"], "reading_study")
            self.assertEqual(payload["read_only"], read_only)
            deadline = day + timedelta(days=7)
            self.assertIn(deadline.strftime("%m月%d日 03:00 截止"), payload["assignment_note"])
            self.assertEqual(payload["task_cutoff_at"], f"{deadline}T03:00:00+08:00")
            self.assertFalse(payload["reading_test_id"])
            self.assertEqual(payload["reading_url"], payload["web_practice"]["url"])
            target = urlsplit(payload["reading_url"])
            self.assertEqual(target.netloc, "studytracker.xin")
            self.assertEqual(target.path, "/reading/study/" + self.test_id)
            self.assertEqual(parse_qs(target.query)["token"], [self.token])
            self.assertEqual(parse_qs(target.query)["task_id"], [str(self.task_id)])
            webview = self.app.test_client()  # Mini webviews start without browser cookies.
            page = webview.get(target.path + "?" + target.query)
            self.assertEqual(page.status_code, 200)
            progress = webview.get(
                "/api/reading-study/attempts?" + target.query + "&passage_id=" + self.passage_id
            )
            self.assertEqual(progress.json["task"]["can_write"], not read_only)

        for action in ("submit", "timer/start"):
            denied = self.student.post(task_path + "/" + action, json={}, headers=headers)
            self.assertEqual(denied.status_code, 409, denied.json)
            self.assertEqual(denied.json["error"], "web_practice_required")
            self.assertEqual(denied.json["web_practice"]["kind"], "reading_study")
        self.submit("A-01")
        self.submit("A-02")
        completed = self.student.get(task_path, headers=headers).json["task"]
        self.assertEqual(completed["status"], "completed")
        self.assertTrue(completed["read_only"])
        self.assertEqual(completed["reading_url"], payload["reading_url"])
        home = self.student.get("/api/miniprogram/student/tasks/today", headers=headers)
        self.assertEqual(home.status_code, 200, home.json)
        listed = next(row for row in home.json["tasks"] if row["id"] == self.task_id)
        self.assertEqual(listed["reading_url"], completed["reading_url"])
        self.assertEqual(listed["web_practice"]["kind"], "reading_study")
        self.assertTrue(listed["read_only"])
