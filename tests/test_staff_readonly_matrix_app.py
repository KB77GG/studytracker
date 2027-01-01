"""Verify the task list and the actual destinations with the private-config runner."""

import json
import secrets
import unittest
from html import unescape
from urllib.parse import parse_qs, urlsplit

from models import ListeningTestSubmission, ReadingTestSubmission, Task, User, db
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
        self.addCleanup(self.remove_reading)

    def remove_reading(self):
        with self.app.app_context():
            ReadingTestSubmission.query.filter(
                ReadingTestSubmission.task_id.in_(list(self.task_ids.values()))
            ).delete()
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

    def test_submitted_question_set_and_self_practice_with_borrowed_creator(self):
        tid = self.task_ids["question_type"]
        endpoint = f"/api/question-type-practice/task/{tid}"
        sent = self.client("student").post(
            endpoint + "/submit",
            query_string={"token": self.tokens["question_type"]},
            json={"answers": {}, "duration_seconds": 30},
        )
        self.assertEqual(sent.status_code, 200)
        self.assertTrue(sent.json["synced"])
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertTrue(task.student_submitted)
            task.reading_access_token = None
            task.listening_access_token = None
            db.session.commit()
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

    def test_read_only_rows_cannot_change_grades_or_time(self):
        tid = self.task_ids["question_type"]
        with self.app.app_context():
            item = db.session.get(Task, tid).plan_item_id
        self.assertIsNotNone(item)
        for source in ("other", "self"):
            self.origin(source)
            before = self.state(), self.tokens_now()
            for key, task_id in self.task_ids.items():
                with self.subTest(source=source, kind=key):
                    self.clean_response(
                        self.teacher.get(f"/tasks/{task_id}/review", follow_redirects=True)
                    )
                    for path in (
                        "/api/session/start",
                        f"/teacher/grading/{task_id}/submit",
                        *(
                            f"/api/tasks/{task_id}/{action}"
                            for action in ("review", "plan", "time_reset", "edit", "delete")
                        ),
                    ):
                        reply = self.teacher.post(path, json={"task_id": task_id})
                        self.assertEqual(reply.status_code, 403, path)
            self.assertEqual(
                self.teacher.post(f"/api/plan-items/{item}/review", json={}).status_code, 403
            )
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
