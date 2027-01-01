"""Verify the task list and the actual destinations with the private-config runner."""

import json
import secrets
import unittest
from datetime import datetime
from html import unescape
from urllib.parse import parse_qs, urlsplit

from models import (
    ListeningTestSubmission,
    PlanItem,
    PlanReviewLog,
    ReadingTestSubmission,
    Task,
    TeacherStudentLink,
    User,
    db,
)
from services.question_type_practice import snapshot_from_task
from services.question_type_review import review_question_index
from services.task_date_gate import beijing_today
from tests import test_staff_task_preview_app as preview

STAFF = ("teacher", "other", "assistant", "admin")
PAPERS = {
    "listening": "ielts10_test1",
    "reading": "ielts10_test1_reading",
    "reading_jijing": "reading_jijing_10_test_78",
}


class StaffReadOnlyMatrix(preview.StaffTaskPreviewTest):
    def setUp(self):
        super().setUp()
        with self.app.app_context():
            parent = User(
                username="parent_" + secrets.token_hex(6),
                role=User.ROLE_PARENT,
                password_hash="unused",
            )
            db.session.add(parent)
            db.session.flush()
            self.ids["parent"] = parent.id
            for key, material in PAPERS.items():
                marker = secrets.token_urlsafe(16)
                fields = (
                    dict(
                        category="听力",
                        listening_resource_type="cambridge_test",
                        listening_exercise_id=material,
                        listening_access_token=marker,
                    )
                    if key == "listening"
                    else dict(
                        category="阅读", reading_test_id=material, reading_access_token=marker
                    )
                )
                task = Task(
                    date=beijing_today().isoformat(),
                    student_name=self.student_name,
                    practice_student_id=self.profile_id,
                    detail="Synthetic staff review",
                    status="pending",
                    created_by=self.ids["teacher"],
                    **fields,
                )
                db.session.add(task)
                db.session.flush()
                self.task_ids[key] = task.id
                self.tokens[key] = marker
            db.session.commit()
        self.addCleanup(self.remove_matrix_records)

    def remove_matrix_records(self):
        with self.app.app_context():
            ids = list(self.task_ids.values())
            tasks = Task.query.filter(Task.id.in_(ids))
            items = [task.plan_item_id for task in tasks if task.plan_item_id]
            ReadingTestSubmission.query.filter(ReadingTestSubmission.task_id.in_(ids)).delete()
            TeacherStudentLink.query.filter_by(student_id=self.profile_id).delete()
            PlanReviewLog.query.filter(PlanReviewLog.plan_item_id.in_(items)).delete()
            tasks.update({Task.plan_item_id: None}, synchronize_session=False)
            PlanItem.query.filter(PlanItem.id.in_(items)).delete()
            db.session.commit()

    def origin(self, source):
        with self.app.app_context():
            for key, tid in self.task_ids.items():
                task = db.session.get(Task, tid)
                task.homework_role = "self" if source == "self" else "teacher"
                if source == "self":
                    # The question set generator can use the primary teacher as creator.
                    task.created_by = self.ids["teacher"] if key == "question_type" else None
                else:
                    task.created_by = self.ids[source]
            db.session.commit()

    def clean_response(self, response):
        self.assertEqual(response.status_code, 200)
        for part in (*response.history, response):
            text = part.get_data(as_text=True) + part.headers.get("Location", "")
            self.assertNotRegex(text, r"[?&;]token=")
            for marker in filter(None, self.tokens.values()):
                self.assertFalse(marker in text, "a student credential was exposed to staff")
        return response.get_data(as_text=True)

    def open_listed_tasks(self, client):
        listing = self.clean_response(client.get("/tasks?student=" + self.student_name))
        links = {}
        for href, _ in preview.PAPER_LINK.findall(listing):
            url = unescape(href)
            links[int(parse_qs(urlsplit(url).query)["task_id"][0])] = url
        self.assertEqual(set(links), {self.task_ids[key] for key in PAPERS})
        for tid in self.task_ids.values():
            row = self.task_row(listing, tid)
            self.assertNotIn("data-task-grade", row)
            self.assertNotIn(">批改</a>", row)
        for url in links.values():
            html = self.clean_response(client.get(url, follow_redirects=True))
            context = json.loads(preview.CONTEXT.search(html)[1])
            self.assertTrue(context["staff_view"] and context["read_only"])
            self.assertFalse(context["can_write"] or context["can_start"])
            self.assertNotIn('id="timerValue"', html)
            self.assertNotIn("setInterval(updateTimer", html)
        for key in ("jijing", "intensive", "question_type"):
            path = f"/tasks/{self.task_ids[key]}/preview"
            self.assertIn(f'href="{path}"', listing)
            html = self.clean_response(client.get(path))
            self.assertIn("只读预览", html)
            self.assertNotRegex(html, preview.ANSWER_CONTROLS)
        self.clean_response(client.get(f"/tasks/{self.task_ids['intensive']}/listening"))
        self.clean_response(
            client.get(f"/tasks/question-types/{self.task_ids['question_type']}/result")
        )

    def test_open_and_manage_are_independent(self):
        for source in ("teacher", "other", "self"):
            self.origin(source)
            before = self.state(), self.tokens_now()
            for role in (*STAFF, "student", "parent"):
                with self.subTest(source=source, role=role):
                    client = self.client(role)
                    if role in STAFF:
                        self.open_listed_tasks(client)
                    else:
                        for key in ("jijing", "intensive", "question_type"):
                            page = client.get(f"/tasks/{self.task_ids[key]}/preview")
                            self.assertIn(page.status_code, (302, 403))
                        for key, material in PAPERS.items():
                            kind = "listening" if key == "listening" else "reading"
                            path = f"/{kind}/test/{material}?task_id={self.task_ids[key]}"
                            self.assertIn(client.get(path).status_code, (302, 403))
                    manager = role in ("assistant", "admin") or role == source
                    # Nobody is reassigned and no new task is created even on the allowed path.
                    edit = client.post(
                        f"/api/tasks/{self.task_ids['reading']}/edit",
                        json={"student_name": self.student_name + "_missing"},
                    )
                    self.assertEqual(edit.status_code, 409 if manager else 403)
                    repush = client.post(
                        f"/api/question-type-practice/task/{self.task_ids['question_type']}/repush",
                        json={"mode": "wrong"},
                    )
                    self.assertEqual(repush.status_code, 404 if manager else 403)
                    if manager:
                        self.assertEqual(repush.json["error"], "result_not_found")
                    self.assertEqual((self.state(), self.tokens_now()), before)

    def submit_question_set(self):
        tid = self.task_ids["question_type"]
        endpoint = f"/api/question-type-practice/task/{tid}"
        with self.app.app_context():
            snapshot = snapshot_from_task(db.session.get(Task, tid))
            answers = {next(iter(review_question_index(snapshot))): "FALSE"}
        sent = self.client("student").post(
            endpoint + "/submit",
            query_string={"token": self.tokens["question_type"]},
            json={"answers": answers, "duration_seconds": 30},
        )
        self.assertEqual(sent.status_code, 200)
        self.assertTrue(sent.json["synced"])
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertTrue(task.student_submitted)
            self.assertEqual(json.loads(task.question_type_attempt.answers_json), answers)
            task.reading_access_token = None
            task.listening_access_token = None
            db.session.commit()
        return tid, endpoint

    def test_submitted_question_set_and_self_practice_with_borrowed_creator(self):
        tid, endpoint = self.submit_question_set()
        for source in ("teacher", "other", "self", "legacy"):
            self.origin("self" if source == "legacy" else source)
            if source == "legacy":
                with self.app.app_context():
                    task = db.session.get(Task, tid)
                    task.homework_role = None
                    task.note = "学生自主题型专项"
                    task.assignment_idempotency_key = None
                    db.session.commit()
            before = self.state(), self.tokens_now()
            for role in STAFF:
                with self.subTest(source=source, role=role):
                    client = self.client(role)
                    listing = self.clean_response(client.get("/tasks?student=" + self.student_name))
                    self.assertIn(f'href="/tasks/{tid}/preview"', listing)
                    page = self.clean_response(client.get(f"/tasks/question-types/{tid}/result"))
                    manager = role in ("assistant", "admin") or source == role
                    self.assertEqual('data-repush="wrong"' in page, manager)
                    reply = client.post(
                        endpoint + "/repush",
                        json={"mode": "wrong", "student_names": [self.student_name + "_missing"]},
                    )
                    self.assertEqual(reply.status_code, 400 if manager else 403)
                    if manager:
                        self.assertEqual(reply.json["error"], "student_not_found")
                    self.assertEqual((self.state(), self.tokens_now()), before)

    def assert_management_locked(self, tid):
        for path, body in (
            ("/api/session/start", {"task_id": tid}),
            (f"/api/tasks/{tid}/plan", {"planned_minutes": 18}),
            (f"/api/tasks/{tid}/time_reset", {}),
            (f"/api/tasks/{tid}/edit", {"detail": "changed"}),
            (f"/api/tasks/{tid}/edit", {"student_name": self.student_name + "_missing"}),
            (f"/api/tasks/{tid}/delete", {}),
        ):
            self.assertEqual(self.teacher.post(path, json=body).status_code, 403, path)

    def listing(self):
        return self.clean_response(self.teacher.get("/tasks?student=" + self.student_name))

    def task_row(self, listing, tid):
        start = listing.index(f'<tr data-id="{tid}"')
        return listing[start : listing.index("</tr>", start)]

    def grade_and_check(self, tid, field, text):
        data = {field: text, "accuracy": "82.5", "completion_rate": "90"}
        if field == "note":
            reply = self.teacher.post(f"/api/tasks/{tid}/review", data=data)
            self.assertEqual(reply.status_code, 200)
            self.assertTrue(reply.json["ok"])
            page = f"/tasks/{tid}/review"
        else:
            page = f"/teacher/grading/{tid}"
            reply = self.teacher.post(page + "/submit", data=data)
            self.assertEqual(reply.status_code, 302)
            self.assertEqual(urlsplit(reply.location).path, "/teacher/grading")
        self.assertIn(text, self.clean_response(self.teacher.get(page)))
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertEqual((task.status, task.accuracy, task.completion_rate), ("done", 82.5, 90))
            self.assertEqual(getattr(task, field), text)
            self.assertEqual(task.actual_seconds, 0)
            self.assertIsNone(task.started_at)
        self.assert_management_locked(tid)
        self.assertNotIn(f'data-item-id="{tid}" data-review-type="legacy_task"', self.listing())
        self.assertNotIn(
            f'href="/teacher/grading/{tid}"',
            self.clean_response(self.teacher.get("/teacher/grading")),
        )

    def test_grading_is_separate_from_preview_and_management(self):
        for source in ("other", "self"):
            self.origin(source)
            with self.app.app_context():
                for tid in self.task_ids.values():
                    task = db.session.get(Task, tid)
                    task.status = "submitted"
                    task.student_submitted = True
                    task.submitted_at = datetime.utcnow()
                db.session.commit()
            before = self.state(), self.tokens_now()
            listing = self.listing()
            for marker in (
                'id="taskInspectorProgress"',
                'id="taskInspectorGrade"',
                "打开作业（只读）",
            ):
                self.assertTrue(marker in listing, marker)
            queue = self.clean_response(self.teacher.get("/teacher/grading"))
            for key, tid in self.task_ids.items():
                with self.subTest(source=source, kind=key):
                    row = self.task_row(listing, tid)
                    self.assertIn('data-practice-view-only="true"', row)
                    self.assertIn(f'data-review-url="/tasks/{tid}/review"', row)
                    self.assertNotRegex(row, r'class="btn-(?:start|pause|stop|edit|delete)"')
                    self.assertRegex(
                        row, rf'<a data-task-grade [^>]*href="/tasks/{tid}/review"[^>]*>批改</a>'
                    )
                    self.assertTrue(
                        f'data-item-id="{tid}" data-review-type="legacy_task"' in listing
                    )
                    self.assertIn(f'href="/teacher/grading/{tid}"', queue)
                    review = self.clean_response(self.teacher.get(f"/tasks/{tid}/review"))
                    self.assertIn('id="note"', review)
                    self.assertIn(f"/api/tasks/{tid}/review", review)
                    detail = self.clean_response(self.teacher.get(f"/teacher/grading/{tid}"))
                    self.assertIn(f'action="/teacher/grading/{tid}/submit"', detail)
                    self.assertIn('name="feedback_text"', detail)
                    self.assert_management_locked(tid)
            self.assertEqual((self.state(), self.tokens_now()), before)

            self.grade_and_check(self.task_ids["reading"], "note", f"Reading review {source}")
            self.grade_and_check(
                self.task_ids["intensive"], "feedback_text", f"Listening review {source}"
            )
            self.assertEqual(self.tokens_now(), before[1])

    @staticmethod
    def submission_state(task):
        attempt = task.question_type_attempt
        return (
            attempt.answers_json,
            attempt.results_json,
            attempt.duration_seconds,
            attempt.submitted_at,
            task.started_at,
            task.actual_seconds,
            task.created_by,
            task.student_name,
        )

    def test_legacy_self_practice_stays_personal_when_grading_replaces_note(self):
        tid, endpoint = self.submit_question_set()
        self.origin("self")
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertEqual(task.created_by, self.ids["teacher"])
            task.homework_role = task.plan_item.homework_role = None
            task.note = "学生自主题型专项"
            task.assignment_idempotency_key = None
            db.session.commit()
            before = self.submission_state(task)
        original = self.tokens_now()
        reply = self.teacher.post(f"/api/tasks/{tid}/review", data={"note": "Check the evidence."})
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.json["ok"])
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertEqual(task.note, "Check the evidence.")
            self.assertEqual((task.homework_role, task.plan_item.homework_role), ("self", "self"))
            self.assertTrue(self.submission_state(task) == before, "grading changed the submission")
        self.assert_management_locked(tid)
        row = self.task_row(self.listing(), tid)
        self.assertIn('data-practice-view-only="true"', row)
        result = self.clean_response(self.teacher.get(f"/tasks/question-types/{tid}/result"))
        self.assertNotIn('data-repush="wrong"', result)
        denied = self.teacher.post(
            endpoint + "/repush",
            json={"mode": "wrong", "student_names": [self.student_name + "_missing"]},
        )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.tokens_now(), original)

    def test_plan_queue_and_review_keep_the_student_link_rule(self):
        tid, _ = self.submit_question_set()
        with self.app.app_context():
            item_id = db.session.get(Task, tid).plan_item_id
            db.session.add(
                TeacherStudentLink(teacher_id=self.ids["teacher"], student_id=self.profile_id)
            )
            db.session.commit()
        path = f"/api/plan-items/{item_id}/review"
        selector = f'data-item-id="{item_id}" data-review-type="plan_item"'
        for source in ("other", "self"):
            self.origin(source)
            for role in ("teacher", "assistant", "admin"):
                with self.subTest(source=source, role=role):
                    with self.app.app_context():
                        item = db.session.get(PlanItem, item_id)
                        item.student_status = PlanItem.STUDENT_SUBMITTED
                        item.review_status = PlanItem.REVIEW_PENDING
                        item.locked = False
                        db.session.commit()
                    self.assertTrue(selector in self.listing(), selector)
                    data = {"status": PlanItem.REVIEW_APPROVED, "comment": f"{role} {source}"}
                    # Even the assigning teacher needs a student link for this endpoint.
                    denied = self.client("other").post(path, json=data)
                    self.assertEqual(denied.status_code, 403)
                    reply = self.client(role).post(path, json=data)
                    self.assertEqual(reply.status_code, 200)
                    self.assertTrue(reply.json["ok"])
                    with self.app.app_context():
                        item = db.session.get(PlanItem, item_id)
                        self.assertEqual(item.review_status, data["status"])
                        self.assertEqual(item.review_by, self.ids[role])
                        self.assertEqual(item.review_comment, data["comment"])
                        log = PlanReviewLog.query.filter_by(
                            plan_item_id=item_id, comment=data["comment"]
                        ).one()
                        self.assertEqual(log.reviewer_id, self.ids[role])
                        self.assertEqual(log.from_status, PlanItem.REVIEW_PENDING)
                    self.assertNotIn(selector, self.listing())

    def test_student_and_parent_cannot_grade(self):
        tid = self.task_ids["question_type"]
        with self.app.app_context():
            item_id = db.session.get(Task, tid).plan_item_id
        before = self.state(), self.tokens_now()
        for role in ("student", "parent"):
            client = self.client(role)
            headers = {"Accept": "application/json"}
            for page in ("/teacher/grading", f"/teacher/grading/{tid}", f"/tasks/{tid}/review"):
                self.assertIn(client.get(page, headers=headers).status_code, (302, 403))
            for path in (f"/api/tasks/{tid}/review", f"/teacher/grading/{tid}/submit"):
                reply = client.post(
                    path, data={"accuracy": "99", "note": "blocked"}, headers=headers
                )
                self.assertEqual(reply.status_code, 403)
            review = client.post(
                f"/api/plan-items/{item_id}/review", json={"status": "approved"}, headers=headers
            )
            self.assertEqual(review.status_code, 403)
            self.assertEqual((self.state(), self.tokens_now()), before)

    def test_history_for_assigned_and_personal_work(self):
        records = {**PAPERS, "jijing": preview.PART}
        with self.app.app_context():
            for key, material in records.items():
                tid = self.task_ids[key]
                db.session.get(Task, tid).status = "done"
                model = (
                    ReadingTestSubmission if key.startswith("reading") else ListeningTestSubmission
                )
                db.session.add(
                    model(
                        task_id=tid,
                        student_name=self.student_name,
                        test_id=material,
                        total_count=10,
                        correct_count=3,
                        answers_json="{}",
                        results_json="[]",
                    )
                )
            db.session.commit()
        for source in ("teacher", "other", "self"):
            self.origin(source)
            before = self.state(), self.tokens_now()
            for role in (*STAFF, "student", "parent"):
                client = self.client(role)
                for key in records:
                    with self.subTest(source=source, role=role, kind=key):
                        tid = self.task_ids[key]
                        response = client.get(f"/api/staff/tasks/{tid}/attempt-history")
                        if role in STAFF:
                            self.clean_response(response)
                            self.assertEqual(response.json["task"]["id"], tid)
                            self.assertEqual(
                                response.json["task"]["source"],
                                "self" if source == "self" else "assigned",
                            )
                            self.assertTrue(response.json["attempt_overview"])
                        else:
                            self.assertEqual(response.status_code, 403)
                            self.assertNotIn("attempt_overview", response.json)
            self.assertEqual((self.state(), self.tokens_now()), before)


def load_tests(loader, tests, pattern):
    # Inherit the private fixture without running the original suite a second time.
    return unittest.TestSuite(
        StaffReadOnlyMatrix(name) for name in vars(StaffReadOnlyMatrix) if name.startswith("test_")
    )
