"""Staff open task buttons as read-only previews; run only with the private-config runner.

The /tasks buttons used to send teachers into the student's answering page with the
student's token. Teachers may look at the material, its audio and the student's record,
but nothing they open can start, save or submit the student's work.
"""

import json
import re
import secrets
import sys
import tempfile
import unittest
import uuid
from html import unescape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from models import (
    ListeningRepeatResult,
    ListeningSegmentResult,
    ListeningTestSubmission,
    PracticeSubmissionAttempt,
    QuestionTypePracticeAttempt,
    ReadingTestSubmission,
    StudentProfile,
    Task,
    User,
    db,
)
from services.task_date_gate import beijing_today
from tests.practice_records_cleanup import remove_practice_records

PART = "jijing_10_test_22_part_1_1663"
INTENSIVE = "ielts10_test1_s1"
TABLE_PART = "jijing_10_test_22_part_3_1665"
LABELS = ("打开听力题目", "精听明细", "打开专项", "专项记录")
BUTTON = re.compile(r'<a [^>]*href="([^"]+)"[^>]*>(' + "|".join(LABELS) + r")</a>")
ANSWER_CONTROLS = re.compile(r"<(input|textarea|select|form)\b|submitBtn|交卷", re.I)
PAPER_LINK = re.compile(r'<a [^>]*href="([^"]+)"[^>]*>(打开整套|打开阅读)</a>')
CONTEXT = re.compile(r"const practiceContext = (.+?);\n")
PAPER_DATA = re.compile(r"const (?:rawTest|rawTestData) = (.+?);\n")


class StaffTaskPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app

    def setUp(self):
        suffix = uuid.uuid4().hex[:10]
        self.password = secrets.token_urlsafe(16)
        with self.app.app_context():
            users = {
                role: User(
                    username=f"preview_{role}_{suffix}",
                    role=kind,
                    password_hash="synthetic-unused",
                    is_active=True,
                )
                for role, kind in (
                    ("teacher", User.ROLE_TEACHER),
                    ("other", User.ROLE_TEACHER),
                    ("assistant", User.ROLE_ASSISTANT),
                    ("admin", User.ROLE_ADMIN),
                    ("student", User.ROLE_STUDENT),
                )
            }
            users["student"].set_password(self.password)
            db.session.add_all(users.values())
            db.session.flush()
            self.student_name = "预览合成学生" + suffix
            profile = StudentProfile(full_name=self.student_name, user_id=users["student"].id)
            db.session.add(profile)
            db.session.flush()
            tasks = {}
            for kind, details in (
                ("jijing", dict(listening_resource_type="jijing", listening_exercise_id=PART)),
                (
                    "intensive",
                    dict(listening_resource_type="intensive", listening_exercise_id=INTENSIVE),
                ),
            ):
                task = Task(
                    date=beijing_today().isoformat(),
                    category="听力",
                    detail="synthetic preview",
                    student_name=self.student_name,
                    created_by=users["teacher"].id,
                    status="pending",
                    listening_access_token=secrets.token_urlsafe(16),
                    practice_student_id=profile.id,
                    **details,
                )
                db.session.add(task)
                tasks[kind] = task
            db.session.commit()
            self.ids = {role: user.id for role, user in users.items()}
            self.usernames = {role: user.username for role, user in users.items()}
            self.profile_id = profile.id
            self.task_ids = {kind: task.id for kind, task in tasks.items()}
            self.tokens = {kind: task.listening_access_token for kind, task in tasks.items()}
        self.addCleanup(self._cleanup)
        self.teacher = self.client("teacher")
        self.task_ids["question_type"] = self._assign_question_type()

    def _cleanup(self):
        with self.app.app_context():
            ids = list(remove_practice_records(self.task_ids.values(), [self.profile_id]))
            QuestionTypePracticeAttempt.query.filter(
                QuestionTypePracticeAttempt.task_id.in_(ids)
            ).delete()
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            PracticeSubmissionAttempt.query.filter(
                PracticeSubmissionAttempt.task_id.in_(ids)
            ).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
            StudentProfile.query.filter_by(id=self.profile_id).delete()
            User.query.filter(User.id.in_(list(self.ids.values()))).delete()
            db.session.commit()

    def client(self, role=None):
        client = self.app.test_client()
        if role:
            with client.session_transaction() as session:
                session["_user_id"] = str(self.ids[role])
                session["_fresh"] = True
        return client

    def _assign_question_type(self):
        selection = dict(
            student_names=[self.student_name],
            subject="reading",
            standard_type="judgment",
            scope="all",
            count=1,
            pace="training",
            planned_minutes=12,
            due_date=beijing_today().isoformat(),
        )
        api = "/api/question-type-practice/"
        preview = self.teacher.post(api + "preview", json=selection)
        self.assertEqual(preview.status_code, 200, preview.get_json())
        selection["group_ids"] = [row["question_group_id"] for row in preview.get_json()["groups"]]
        assigned = self.teacher.post(api + "assign", json=selection)
        self.assertEqual(assigned.status_code, 200, assigned.get_json())
        with self.app.app_context():
            task = Task.query.filter_by(
                student_name=self.student_name, grading_mode="question_type_practice"
            ).one()
            self.tokens["question_type"] = task.listening_access_token or task.reading_access_token
            return task.id

    def buttons(self, client):
        page = client.get("/tasks?student=" + self.student_name)
        self.assertEqual(page.status_code, 200)
        return {label: unescape(url) for url, label in BUTTON.findall(page.get_data(as_text=True))}

    def state(self):
        with self.app.app_context():
            ids = list(self.task_ids.values())
            tasks = Task.query.filter(Task.id.in_(ids)).order_by(Task.id).all()
            return dict(
                tasks=[
                    (
                        t.status,
                        t.accuracy,
                        t.completion_rate,
                        t.actual_seconds,
                        t.started_at,
                        t.submitted_at,
                    )
                    for t in tasks
                ],
                reading=ReadingTestSubmission.query.filter(
                    ReadingTestSubmission.task_id.in_(ids)
                ).count(),
                listening=ListeningTestSubmission.query.filter(
                    ListeningTestSubmission.task_id.in_(ids)
                ).count(),
                segments=ListeningSegmentResult.query.filter(
                    ListeningSegmentResult.task_id.in_(ids)
                ).count(),
                repeats=ListeningRepeatResult.query.filter(
                    ListeningRepeatResult.task_id.in_(ids)
                ).count(),
                question=QuestionTypePracticeAttempt.query.filter(
                    QuestionTypePracticeAttempt.task_id.in_(ids)
                ).count(),
                attempts=PracticeSubmissionAttempt.query.filter(
                    PracticeSubmissionAttempt.task_id.in_(ids)
                ).count(),
            )

    def test_task_buttons_open_read_only_previews_without_side_effects(self):
        before = self.state()
        links = self.buttons(self.teacher)
        self.assertEqual(set(links), set(LABELS))
        for label in ("打开听力题目", "精听明细", "打开专项"):
            with self.subTest(label=label):
                self.assertNotIn(
                    "token=", links[label], "staff must not be sent a student credential"
                )
                page = self.teacher.get(links[label])
                self.assertEqual(page.status_code, 200)
                html = page.get_data(as_text=True)
                self.assertIn("只读预览", html)
                self.assertIsNone(ANSWER_CONTROLS.search(html), ANSWER_CONTROLS.search(html))
        jijing = self.teacher.get(links["打开听力题目"]).get_data(as_text=True)
        self.assertIn("Hotel Reservation", jijing)
        self.assertIn(
            "August", jijing
        )  # staff see the key, students never get it before submitting
        self.assertRegex(jijing, r'<audio [^>]*src="/static/listening_jijing/audio/')
        intensive = self.teacher.get(links["精听明细"]).get_data(as_text=True)
        self.assertIn("Good morning. World Tours.", intensive)
        self.assertRegex(intensive, r'<audio [^>]*src="/static/listening/')
        self.assertIn(f'href="/tasks/{self.task_ids["intensive"]}/listening"', intensive)
        question = self.teacher.get(links["打开专项"]).get_data(as_text=True)
        self.assertIn("TRUE", question)
        self.assertIn(f"/tasks/question-types/{self.task_ids['question_type']}/result", question)
        record = self.teacher.get(links["专项记录"])
        self.assertEqual(record.status_code, 200)
        self.assertEqual(self.state(), before)

    def test_only_staff_who_may_review_the_task_see_it(self):
        target = f"/tasks/{self.task_ids['jijing']}/preview"
        for role in ("teacher", "other", "assistant", "admin"):
            with self.subTest(role=role):
                client = self.client(role)
                self.assertEqual(client.get(target).status_code, 200)
                question = client.get(f"/tasks/{self.task_ids['question_type']}/preview")
                self.assertEqual(question.status_code, 200)
                self.assertNotRegex(question.get_data(as_text=True), ANSWER_CONTROLS)
        student = self.client("student").get(target)
        self.assertIn(student.status_code, (302, 403))
        self.assertNotIn(b"Hotel Reservation", student.data)
        anonymous = self.client().get(target)
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn("/login", anonymous.headers["Location"])
        self.assertEqual(self.teacher.get("/tasks/999999999/preview").status_code, 404)

    def test_preview_audio_is_for_staff_only(self):
        html = self.teacher.get(f"/tasks/{self.task_ids['jijing']}/preview").get_data(as_text=True)
        audio = re.search(r'<audio [^>]*src="([^"]+)"', html).group(1)
        # The synthetic checkout may not ship the mp3; passing the gate is what matters.
        self.assertIn(self.teacher.get(audio).status_code, (200, 206, 404))
        self.assertEqual(self.client().get(audio).status_code, 403)
        self.assertIn(self.client("other").get(audio).status_code, (200, 206, 404))

    def test_preview_shows_the_students_submitted_answers(self):
        with self.app.app_context():
            db.session.add(
                ListeningTestSubmission(
                    task_id=self.task_ids["jijing"],
                    student_name=self.student_name,
                    test_id=PART,
                    correct_count=1,
                    total_count=10,
                    accuracy=10.0,
                    answers_json='{"16450": "August", "16451": "nineteen"}',
                    results_json="[]",
                )
            )
            db.session.commit()
        before = self.state()
        html = self.teacher.get(f"/tasks/{self.task_ids['jijing']}/preview").get_data(as_text=True)
        self.assertIn("nineteen", html)
        self.assertIn("1/10", html)
        self.assertEqual(self.state(), before)

    def test_staff_still_cannot_answer_through_student_endpoints(self):
        before = self.state()
        jijing = f"/api/listening/jijing/{PART}/submit"
        body = {
            "answers": {},
            "duration_seconds": 30,
            "task_id": self.task_ids["jijing"],
            "token": self.tokens["jijing"],
        }
        task = self.task_ids["question_type"]
        base = f"/api/question-type-practice/task/{task}"
        segment = f"/api/student/listening/task/{self.task_ids['intensive']}/segment/0"
        for role in ("teacher", "other", "assistant", "admin"):
            client = self.client(role)
            self.assertEqual(client.post(jijing, json=body).status_code, 403, role)
            for path in (segment, segment + "/repeat"):
                with self.subTest(path=path, role=role):
                    reply = client.post(path, json={"token": self.tokens["intensive"]})
                    self.assertEqual(reply.status_code, 403)
            for method, path in (
                ("get", f"/practice/question-types/task/{task}"),
                ("post", base + "/start"),
                ("put", base + "/draft"),
                ("post", base + "/audio-complete"),
                ("post", base + "/submit"),
            ):
                with self.subTest(path=path, role=role):
                    response = getattr(client, method)(
                        path,
                        query_string={"token": self.tokens["question_type"]},
                        json={"answers": {}},
                    )
                    self.assertIn(response.status_code, (401, 403))
        self.assertEqual(self.state(), before)

    def tokens_now(self):
        with self.app.app_context():
            ids = list(self.task_ids.values())
            return {
                t.id: (t.listening_access_token, t.reading_access_token)
                for t in Task.query.filter(Task.id.in_(ids)).all()
            }

    def test_second_level_pages_are_read_only_under_the_same_rule(self):
        """W4.1-3: from the preview, the sentence detail and the question-type record follow
        the preview's task-level rule and never create or show a student credential."""
        intensive = self.task_ids["intensive"]
        detail = f"/tasks/{intensive}/listening"
        record = f"/tasks/question-types/{self.task_ids['question_type']}/result"
        for has_token in (False, True):
            with self.subTest(has_token=has_token):
                with self.app.app_context():
                    task = db.session.get(Task, intensive)
                    task.listening_access_token = secrets.token_urlsafe(16) if has_token else None
                    db.session.commit()
                before, tokens = self.state(), self.tokens_now()
                start = self.teacher.get(f"/tasks/{intensive}/preview")
                self.assertEqual(start.status_code, 200)
                self.assertIn(f'href="{detail}"', start.get_data(as_text=True))
                for role in ("teacher", "other", "assistant", "admin"):
                    for url in (detail, record):
                        page = self.client(role).get(url)
                        self.assertEqual(page.status_code, 200, (role, url))
                        html = page.get_data(as_text=True)
                        self.assertIsNone(re.search(r"[?&;]token=", html), (role, url))
                        for value in tokens.values():
                            for token in filter(None, value):
                                self.assertFalse(token in html, (role, url))
                self.assertIn(
                    f'href="/tasks/{intensive}/preview"', self.teacher.get(detail).get_data(True)
                )
                self.assertEqual(self.tokens_now(), tokens, "nothing may issue a credential")
                self.assertEqual(self.state(), before)

        other = self.client("other")
        for url in (f"/tasks/{intensive}/preview", detail, record):
            with self.subTest(url=url):
                self.assertEqual(other.get(url).status_code, 200)
                anonymous = self.client().get(url)
                self.assertEqual(anonymous.status_code, 302)
                self.assertIn("/login", anonymous.headers["Location"])
                self.assertNotEqual(self.client("student").get(url).status_code, 200)
        repush = other.post(
            f"/api/question-type-practice/task/{self.task_ids['question_type']}/repush",
            json={"mode": "same"},
        )
        self.assertEqual(repush.status_code, 403)

    def test_whole_test_detail_issues_no_credential(self):
        with self.app.app_context():
            task = Task(
                date=beijing_today().isoformat(),
                category="听力",
                detail="synthetic whole test",
                student_name=self.student_name,
                created_by=self.ids["teacher"],
                status="pending",
                listening_resource_type="cambridge_test",
                listening_exercise_id="ielts10_test1",
                practice_student_id=self.profile_id,
            )
            db.session.add(task)
            db.session.commit()
            self.task_ids["cambridge"] = task.id
        response = self.teacher.get(f"/tasks/{task.id}/listening")
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("token", response.headers["Location"])
        # W4.2-3: the read-only context of this task, not the free practice page.
        self.assertTrue(
            response.headers["Location"].endswith(
                f"/listening/test/ielts10_test1?task_id={task.id}"
            )
        )
        page = self.teacher.get(response.headers["Location"])
        context = json.loads(CONTEXT.search(page.get_data(as_text=True)).group(1))
        self.assertEqual((context["read_only"], context["can_write"]), (True, False))
        self.assertIsNone(self.tokens_now()[task.id][0])
        colleague = self.client("other").get(f"/tasks/{task.id}/listening")
        self.assertEqual(colleague.status_code, 302)
        self.assertEqual(colleague.headers["Location"], response.headers["Location"])

    def paper_tasks(self):
        """Every Cambridge scope a teacher can open, each with and without a student credential."""
        papers = {}
        with self.app.app_context():
            for kind in ("listening", "reading"):
                for scope in (None, 2):
                    for credential in (True, False):
                        marker = secrets.token_urlsafe(16) if credential else None
                        if kind == "listening":
                            fields = dict(
                                category="听力",
                                listening_resource_type="cambridge_test",
                                listening_exercise_id="ielts10_test1",
                                listening_access_token=marker,
                                question_ids=(
                                    json.dumps({"listening_section_number": scope})
                                    if scope
                                    else None
                                ),
                            )
                        else:
                            fields = dict(
                                category="阅读",
                                reading_test_id="ielts10_test1_reading",
                                reading_access_token=marker,
                                reading_passage_number=scope,
                            )
                        task = Task(
                            date=beijing_today().isoformat(),
                            detail="synthetic paper",
                            student_name=self.student_name,
                            created_by=self.ids["teacher"],
                            status="pending",
                            practice_student_id=self.profile_id,
                            **fields,
                        )
                        db.session.add(task)
                        db.session.flush()
                        self.task_ids[f"paper_{kind}_{scope}_{credential}"] = task.id
                        papers[task.id] = (kind, scope, marker)
            db.session.commit()
        return papers

    def test_cambridge_papers_open_read_only_without_the_student_credential(self):
        """W4.2-3: the four Cambridge entries on /tasks used to carry the student's credential.
        Staff now open the paper with their own session, the task number and the review rule;
        the section or passage comes from the task record."""
        papers = self.paper_tasks()
        markers = [marker for _, _, marker in papers.values() if marker]
        before = self.state()
        listing = self.teacher.get(f"/tasks?student={self.student_name}")
        self.assertEqual(listing.status_code, 200)
        html = listing.get_data(as_text=True)
        self.assertEqual(sum(marker in html for marker in markers), 0, "credential in the list")
        links = {}
        for href, label in PAPER_LINK.findall(html):
            href = unescape(href)
            query = parse_qs(urlsplit(href).query)
            self.assertNotIn("token", query)
            links[int(query["task_id"][0])] = (href, label)
        self.assertEqual(set(links), set(papers))

        for task_id, (href, label) in links.items():
            kind, scope, marker = papers[task_id]
            self.assertEqual(label, "打开整套" if kind == "listening" else "打开阅读")
            for role in ("teacher", "other", "assistant", "admin"):
                page = self.client(role).get(href, follow_redirects=True)
                self.assertEqual(page.status_code, 200, (role, href))
                text = page.get_data(as_text=True)
                for response in (*page.history, page):
                    seen = response.headers.get("Location", "") + response.get_data(as_text=True)
                    self.assertEqual(sum(m in seen for m in markers), 0, "credential on the page")
                context = json.loads(CONTEXT.search(text).group(1))
                self.assertEqual(context["task_id"], task_id)
                self.assertIs(context["read_only"], True)
                self.assertIs(context["can_write"], False)
                self.assertIs(context["can_start"], False)
                self.assertIs(context["staff_view"], True)
                self.assertNotIn('id="timerValue"', text)
                self.assertNotIn("setInterval(updateTimer", text)
                self.assertIn('id="submitBtn" hidden disabled', text)
                self.assertIn("noSaveNotice: '只读预览'", text)
                self.assertNotIn(
                    "localStorage.setItem(storageKey, JSON.stringify(answerSnapshot()));", text
                )
                units = json.loads(PAPER_DATA.search(text).group(1))[
                    "sections" if kind == "listening" else "passages"
                ]
                number = "section" if kind == "listening" else "passage"
                expected = [str(scope)] if scope else [str(n) for n in range(1, len(units) + 1)]
                self.assertEqual([str(unit[number]) for unit in units], expected)
                self.assertGreater(len(units), 0)
                body = {"task_id": task_id, "answers": {"1": "staff"}, "round_id": "staffround"}
                if marker:
                    body["token"] = marker
                api = f"/api{urlsplit(href).path}"
                client = self.client(role)
                receipt = client.get(f"{api}/submission?task_id={task_id}")
                self.assertEqual(receipt.status_code, 200)
                self.assertIs(receipt.json["task"]["read_only"], True)
                self.assertIs(receipt.json["task"]["can_start"], False)
                self.assertIs(receipt.json["task"]["can_write"], False)
                self.assertEqual(client.post(api + "/submit", json=body).status_code, 403, role)
            for role in ("student", None):
                response = self.client(role).get(href)
                self.assertIn(response.status_code, (302, 403), (role, href))
                self.assertNotIn("practiceContext = {", response.get_data(as_text=True))
            # A wrong credential is still refused, even for staff.
            self.assertEqual(self.teacher.get(href + "&token=wrong").status_code, 403)
        self.assertEqual(self.state(), before)

    def test_staff_see_the_students_paper_record_and_still_cannot_answer(self):
        papers = self.paper_tasks()
        task_id = next(i for i, (kind, scope, m) in papers.items() if kind == "listening" and scope)
        with self.app.app_context():
            db.session.add(
                ListeningTestSubmission(
                    task_id=task_id,
                    student_name=self.student_name,
                    test_id="ielts10_test1",
                    attempt_count=1,
                    answers_json=json.dumps({"11": "synthetic student answer"}),
                    results_json="[]",
                )
            )
            db.session.commit()
        record = f"/api/listening/test/ielts10_test1/submission?task_id={task_id}&section=2"
        reply = self.teacher.get(record)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json["submission"]["answers"], {"11": "synthetic student answer"})
        colleague = self.client("other").get(record)
        self.assertEqual(colleague.status_code, 200)
        self.assertEqual(colleague.json, reply.json)
        self.assertEqual(self.client("student").get(record).status_code, 403, "students need it")
        before = self.state()
        for role in ("teacher", "other", "assistant", "admin"):
            answer = self.client(role).post(
                f"/api/listening/test/ielts10_test1/submit?task_id={task_id}&section=2",
                json={"answers": {"11": "staff"}, "task_id": task_id, "round_id": "staffround"},
            )
            self.assertIn(answer.status_code, (400, 403), role)
        self.assertEqual(self.state(), before)

    def synthetic_part(self, edit):
        """A private copy of a real part with synthetic markers; the checkout is untouched."""
        source = Path(self.app.static_folder, "listening_jijing", "parts", TABLE_PART + ".json")
        part = json.loads(source.read_text(encoding="utf-8"))
        edit(part)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name, TABLE_PART + ".json")
        path.write_text(json.dumps(part), encoding="utf-8")
        with self.app.app_context():
            db.session.get(Task, self.task_ids["jijing"]).listening_exercise_id = TABLE_PART
            db.session.commit()
        return part, path

    def test_preview_shows_tables_shared_options_and_images_like_the_student_page(self):
        """W4.1-6: everything the student page shows for a part is in the teacher preview."""
        asset = "/practice/sprint/assets/" + "a" * 64 + ".png"

        def edit(part):
            table, bank, single = part["groups"]
            table["table"]["title"] = "SYNTHETIC_TABLE"
            for index, option in enumerate(bank["collect_options"]["list"]):
                option["content"] = f"SYNTHETIC_OPTION_{index}"
            bank["collect_options"]["list"][0]["content"] += " <script>alert(1)</script>"
            single["img_url"] = asset
            bank["img_url"] = "javascript:alert(1)"
            table["img_url"] = "https://synthetic-bucket.oss-cn-example.aliyuncs.com/"

        part, path = self.synthetic_part(edit)
        before = self.state()
        with patch("services.staff_task_preview.resolve_listening_part_path", return_value=path):
            page = self.teacher.get(f"/tasks/{self.task_ids['jijing']}/preview")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIsNone(ANSWER_CONTROLS.search(html))
        self.assertNotIn("<script", html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn('aliyuncs.com/"', html)
        self.assertEqual(self.state(), before)

        # Q21-23 table: title, every row, merged cells and the numbered blanks.
        table = re.search(r"<table\b.*?</table>", html, re.S).group(0)
        self.assertIn("SYNTHETIC_TABLE", table)
        self.assertIn("Kites in Germany", table)
        self.assertIn("Vehicles in America", table)
        for number in ("[21]", "[22]", "[23]"):
            self.assertIn(number, table)
        # Q24-25 share one list of five options: shown once each, not per question.
        self.assertEqual(html.count("SYNTHETIC_OPTION_"), 5)
        self.assertIn("C. SYNTHETIC_OPTION_2", html)
        self.assertIn("C,E", html)
        # Q26-30 single choice: the options in the source format ({title, content}).
        self.assertIn("A. Most people know very little about renewable energy.", html)
        self.assertIn(f'<img class="figure" src="{asset}"', html)
        # Every question the student answers is listed once with its key.
        numbers = [item["number"] for group in part["groups"] for item in group["items"]]
        for number in numbers:
            self.assertEqual(len(re.findall(rf'<span class="num">{number}</span>', html)), 1)

    def test_preview_covers_every_jijing_part_in_the_bank(self):
        """Every table cell and every option of every jijing part reaches the preview."""
        from practice_tables import normalize_practice_tables
        from services import staff_task_preview as preview

        root = Path(self.app.static_folder, "listening_jijing", "parts")
        checked = 0
        with self.app.test_request_context():
            for path in sorted(root.glob("*.json")):
                part = normalize_practice_tables(json.loads(path.read_text(encoding="utf-8")))
                groups = preview.groups(part, {})
                for source, shown in zip(part.get("groups") or [], groups, strict=True):
                    bank = (source.get("collect_options") or {}).get("list") or []
                    self.assertEqual(len(shown["bank"]), len(bank), path.name)
                    render = (source.get("table") or {}).get("render") or {}
                    cells = sum(len(row) for row in render.get("rows") or [])
                    rendered = sum(len(row) for row in (shown["table"] or {}).get("rows") or [])
                    self.assertEqual(rendered, cells, path.name)
                    for item, question in zip(
                        source.get("items") or [], shown["questions"], strict=True
                    ):
                        self.assertEqual(len(question["options"]), len(item.get("options") or []))
                checked += 1
        self.assertGreater(checked, 300)


if __name__ == "__main__":
    unittest.main()
