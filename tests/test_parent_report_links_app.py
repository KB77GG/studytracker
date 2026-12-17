"""The web weekly report is for reading: no answering entry and no student credential.

W4.3-1: the guardian link to /parent/report/<token> listed every task of the week with an
"打开" link. Listening links carried the student's assignment credential, so whoever held
the report could open the student's page, start the timer and answer in the student's
name; reading links pointed at an answering page that a guardian cannot open. The report
keeps its summary, task table, scores and evidence; only those entries go. Teachers keep
their own read-only entries in their copy of the report. Run with the private-config
runner (docs/reviews/practice-web-batch1-20261126/run_tests.py).
"""

import re
import secrets
import sys
from datetime import date, datetime
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from models import (
    ListeningTestSubmission,
    ReadingTestSubmission,
    StudentProfile,
    Task,
    TeacherStudentLink,
    db,
)
from services.task_date_gate import beijing_today
from tests import test_staff_task_preview_app as preview

HREF = re.compile(r"""\b(?:href|src|action)\s*=\s*["']([^"']+)["']""", re.I)
# Pages where a student answers, starts a timer or submits; none of them belongs in a report.
ANSWERING = re.compile(
    r"^/(?:listening/|reading/test/|reading/study/|practice/question-types/task/|practice/)"
)
STAFF_ENTRY = re.compile(r"^/(?:tasks/\d+/preview|listening/test/[^/?]+|reading/test/[^/?]+)$")


class _ReportDay(date):
    """The fixture dates its tasks by the Beijing day; the report's week ends on the
    server's own ``date.today()``. On a UTC machine the two differ from 00:00 to 08:00
    Beijing time, so the report is pinned to the fixture's day while it is read."""

    @classmethod
    def today(cls):
        return beijing_today()


def read_report(client, path):
    with patch.object(sys.modules["app"], "date", _ReportDay):
        return client.get(path)


class ParentReportLinksTest(preview.StaffTaskPreviewTest):
    def setUp(self):
        super().setUp()
        self.papers = self.paper_tasks()
        self.guardian = secrets.token_urlsafe(16)
        with self.app.app_context():
            db.session.get(StudentProfile, self.profile_id).guardian_view_token = self.guardian
            reading = next(
                tid for tid, (kind, scope, marker) in self.papers.items() if kind == "reading"
            )
            listening = next(
                tid for tid, (kind, scope, marker) in self.papers.items() if kind == "listening"
            )
            now = datetime.utcnow()
            common = dict(
                student_name=self.student_name,
                answers_json='{"1": "SYNTHETIC"}',
                results_json="[]",
                correct_count=7,
                total_count=10,
                accuracy=70,
                attempt_count=1,
                submitted_at=now,
            )
            db.session.add(
                ListeningTestSubmission(task_id=listening, test_id="ielts10_test1", **common)
            )
            db.session.add(
                ReadingTestSubmission(task_id=reading, test_id="ielts10_test1_reading", **common)
            )
            db.session.add(
                TeacherStudentLink(teacher_id=self.ids["teacher"], student_id=self.profile_id)
            )
            db.session.commit()
            self.marked = (listening, reading)
        self.addCleanup(self._cleanup_report)

    def _cleanup_report(self):
        with self.app.app_context():
            ids = list(self.task_ids.values())
            ReadingTestSubmission.query.filter(ReadingTestSubmission.task_id.in_(ids)).delete()
            TeacherStudentLink.query.filter_by(student_id=self.profile_id).delete()
            db.session.commit()

    def credentials(self):
        with self.app.app_context():
            rows = Task.query.filter(Task.id.in_(list(self.task_ids.values()))).all()
            values = [
                value
                for row in rows
                for value in (row.listening_access_token, row.reading_access_token)
                if value
            ]
            profile = db.session.get(StudentProfile, self.profile_id)
            return sorted(values), profile.guardian_view_token

    def links(self, html):
        return [unescape(value) for value in HREF.findall(html)]

    def test_the_guardian_report_reads_without_answering_entries_or_credentials(self):
        before = self.state()
        tokens_before = self.credentials()
        tokens = tokens_before[0]
        self.assertGreaterEqual(len(tokens), 6, "the fixture must hold student credentials")
        response = read_report(self.client(), "/parent/report/" + self.guardian)
        self.assertEqual(response.status_code, 200)
        html = unescape(response.get_data(as_text=True))
        # Still a report: the student, the week's tasks, their status and the scores.
        self.assertIn(self.student_name, html)
        self.assertIn("学习周报", html)
        self.assertIn("synthetic preview", html)
        self.assertIn("synthetic paper", html)
        self.assertIn("未开始", html)
        self.assertIn("听力整套", html)
        self.assertIn("阅读整套", html)
        self.assertIn("7/10", html)
        # No credential anywhere in the page and no entry where an answer could start.
        self.assertEqual(sum(token in html for token in tokens), 0, "student credential")
        for href in self.links(html):
            path = urlsplit(href).path
            self.assertIsNone(ANSWERING.match(path), "answering entry in the guardian report")
            self.assertFalse(path.startswith("/tasks/"), "staff entry in the guardian report")
        # Reading changes nothing: no task, timer, record or credential.
        self.assertEqual(self.state(), before)
        self.assertEqual(self.credentials(), tokens_before)

    def test_the_guardian_report_still_reads_after_the_student_submits(self):
        student = self.client("student")
        task_id, token = self.task_ids["jijing"], self.tokens["jijing"]
        reply = student.post(
            "/api/listening/jijing/jijing_10_test_22_part_1_1663/submit",
            json={
                "answers": {"1": "STUDENT"},
                "task_id": task_id,
                "token": token,
                "duration_seconds": 30,
            },
        )
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:200])
        before = self.state()
        html = unescape(
            read_report(self.client(), "/parent/report/" + self.guardian).get_data(True)
        )
        self.assertIn("已完成", html)
        self.assertEqual(sum(value in html for value in self.credentials()[0]), 0)
        self.assertEqual([h for h in self.links(html) if ANSWERING.match(urlsplit(h).path)], [])
        self.assertEqual(self.state(), before)

    def test_unknown_or_cleared_guardian_links_open_nothing(self):
        self.assertEqual(self.client().get("/parent/report/" + "x" * 22).status_code, 404)
        with self.app.app_context():
            db.session.get(StudentProfile, self.profile_id).guardian_view_token = None
            db.session.commit()
        self.assertEqual(self.client().get("/parent/report/" + self.guardian).status_code, 404)

    def test_the_teachers_copy_keeps_read_only_entries_without_credentials(self):
        before = self.state()
        tokens = self.credentials()[0]
        response = read_report(self.teacher, f"/teacher/report/{self.profile_id}")
        self.assertEqual(response.status_code, 200)
        html = unescape(response.get_data(as_text=True))
        self.assertIn("家长查看链接", html)
        self.assertEqual(sum(token in html for token in tokens), 0, "student credential")
        # The dashboard layout around the report has its own staff navigation; the
        # entries checked here are those of the report body.
        body = html[html.index('class="report-header"') :]
        entries = {}
        for href in self.links(body):
            parts = urlsplit(href)
            if parts.path.startswith("/static/") or not (
                ANSWERING.match(parts.path) or parts.path.startswith("/tasks/")
            ):
                continue
            self.assertRegex(parts.path, STAFF_ENTRY)
            query = parse_qs(parts.query)
            self.assertNotIn("token", query)
            entries[href] = query
        self.assertGreaterEqual(len(entries), 8, "every reviewable task keeps an entry")
        for href in entries:
            page = self.teacher.get(href)
            self.assertEqual(page.status_code, 200, href)
            body = page.get_data(as_text=True)
            self.assertTrue('"read_only": true' in body or "只读" in body, href)
        # Another teacher of the same student sees the report but no entry to tasks that
        # are not theirs to review (those would only answer 403).
        with self.app.app_context():
            db.session.add(
                TeacherStudentLink(teacher_id=self.ids["other"], student_id=self.profile_id)
            )
            db.session.commit()
        other = read_report(self.client("other"), f"/teacher/report/{self.profile_id}")
        other = unescape(other.get_data(as_text=True))
        self.assertIn(self.student_name, other)
        other = other[other.index('class="report-header"') :]
        self.assertEqual([h for h in self.links(other) if STAFF_ENTRY.match(urlsplit(h).path)], [])
        self.assertEqual(self.state(), before)


# Reuse the fixture only: the preview tests run in their own module.
for _name in vars(preview.StaffTaskPreviewTest):
    if _name.startswith("test_") and _name not in vars(ParentReportLinksTest):
        setattr(ParentReportLinksTest, _name, None)
