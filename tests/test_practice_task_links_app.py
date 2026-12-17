"""Task links opened without a browser session; run only with the private-config runner.

A WeChat web-view opens the jijing link from the mini program with no cookies at all,
so the link itself has to carry the task, while free practice still needs an account.
Staff pages keep their own login redirect, and the shared grammar glossary stays open.
"""

import re
import secrets
import sys
import unittest
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from models import ListeningTestSubmission, StudentProfile, Task, User, db
from services.task_date_gate import beijing_today

PART = "jijing_10_test_22_part_1_1663"
SIGNED_AUDIO = re.compile(rb'"local_path":\s*"(audio/[^"?]+\.mp3)\?play=([\w.-]+)"')


class TaskLinkWithoutSessionTest(unittest.TestCase):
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
        self.token = secrets.token_urlsafe(16)
        with self.app.app_context():
            owner = self._student("link_owner_" + suffix)
            other = self._student("link_other_" + suffix)
            task = Task(
                student_name=owner.full_name,
                category="听力",
                date=beijing_today().isoformat(),
                status="pending",
                listening_resource_type="jijing",
                listening_exercise_id=PART,
                listening_access_token=self.token,
                practice_student_id=owner.id,
            )
            db.session.add(task)
            db.session.commit()
            self.task_id, self.other_user_id = task.id, other.user_id
            self.profile_ids = [owner.id, other.id]
            self.user_ids = [owner.user_id, other.user_id]
        self.addCleanup(self._cleanup)
        self.link = f"/listening/jijing/{PART}?task_id={self.task_id}&token={self.token}"
        self.query = {"task_id": self.task_id, "token": self.token}
        self.webview = self.app.test_client()  # Mini webviews start without browser cookies.

    @staticmethod
    def _student(username):
        user = User(
            username=username,
            password_hash="synthetic-unused",
            role=User.ROLE_STUDENT,
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        profile = StudentProfile(full_name="链接合成学生" + username, user_id=user.id)
        db.session.add(profile)
        db.session.flush()
        return profile

    def _cleanup(self):
        with self.app.app_context():
            ListeningTestSubmission.query.filter_by(task_id=self.task_id).delete()
            Task.query.filter_by(id=self.task_id).delete()
            StudentProfile.query.filter(StudentProfile.id.in_(self.profile_ids)).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    def _set_date(self, offset):
        with self.app.app_context():
            task = db.session.get(Task, self.task_id)
            task.date = (beijing_today() + timedelta(days=offset)).isoformat()
            db.session.commit()

    def test_jijing_webview_link_opens_plays_and_submits(self):
        page = self.webview.get(self.link)
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b'"answer":', page.data)
        match = SIGNED_AUDIO.search(page.data)
        self.assertIsNotNone(match, "the task-link page must sign its audio")
        audio = "/static/listening_jijing/" + match.group(1).decode()
        signed = self.webview.get(audio + "?play=" + match.group(2).decode())
        # The synthetic checkout may not ship the mp3; passing the gate is what matters.
        self.assertIn(signed.status_code, (200, 206, 404))
        self.assertEqual(self.webview.get(audio).status_code, 403)
        self.assertEqual(self.webview.get(audio + "?play=" + "x" * 40).status_code, 403)

        status = self.webview.get(
            f"/api/listening/jijing/{PART}/submission", query_string=self.query
        )
        self.assertEqual(status.status_code, 200, status.json)
        self.assertEqual(status.json["task"]["id"], self.task_id)
        submitted = self.webview.post(
            f"/api/listening/jijing/{PART}/submit",
            json={"answers": {}, "duration_seconds": 30, **self.query},
        )
        self.assertEqual(submitted.status_code, 200, submitted.json)
        with self.app.app_context():
            self.assertEqual(db.session.get(Task, self.task_id).status, "done")

    def test_jijing_link_without_valid_token_or_outside_its_dates_is_refused(self):
        self.assertEqual(self.webview.get(f"/listening/jijing/{PART}").status_code, 403)
        wrong = {"task_id": self.task_id, "token": "not-" + self.token}
        self.assertEqual(
            self.webview.get(f"/listening/jijing/{PART}", query_string=wrong).status_code, 403
        )
        self.assertEqual(
            self.webview.post(
                f"/api/listening/jijing/{PART}/submit", json={"answers": {}, **wrong}
            ).status_code,
            403,
        )
        other_part = "jijing_10_test_22_part_2_1664"
        self.assertEqual(
            self.webview.get(
                f"/listening/jijing/{other_part}", query_string=self.query
            ).status_code,
            403,
        )
        mismatch = self.webview.post(
            f"/api/listening/jijing/{PART}/submit?task_id={self.task_id}&token=other",
            json={"answers": {}, **self.query},
        )
        self.assertEqual(mismatch.status_code, 403)

        other = self.app.test_client()
        with other.session_transaction() as session:
            session["_user_id"] = str(self.other_user_id)
        self.assertEqual(other.get(self.link).status_code, 403)
        for offset in (-10, 3):
            self._set_date(offset)
            self.assertEqual(self.webview.get(self.link).status_code, 403, offset)
        with self.app.app_context():
            self.assertEqual(db.session.get(Task, self.task_id).status, "pending")

    def test_refused_link_page_logs_in_and_returns_to_the_same_link(self):
        stale = f"/listening/jijing/{PART}?task_id={self.task_id}&token=stale"
        page = self.webview.get(stale)
        self.assertEqual(page.status_code, 403)
        links = dict(re.findall(r'href="/(login|classroom)\?([^"]+)"', page.get_data(as_text=True)))
        self.assertEqual(parse_qs(links["login"])["next"], [stale])
        self.assertEqual(parse_qs(links["classroom"])["next"], [stale])

        password = secrets.token_urlsafe(16)
        with self.app.app_context():
            owner = db.session.get(User, self.user_ids[0])
            owner.set_password(password)
            username = owner.username
            db.session.commit()
        login = self.webview.post(
            "/login?" + links["login"], data={"username": username, "password": password}
        )
        self.assertEqual(login.status_code, 302)
        target = urlsplit(login.headers["Location"])
        self.assertEqual(f"{target.path}?{target.query}", stale)
        # Signed in as the owner, the account opens the task even though the token is stale.
        self.assertEqual(self.webview.get(stale).status_code, 200)

    def test_staff_pages_still_redirect_anonymous_visitors_to_login(self):
        for path in (
            "/tasks/question-types",
            f"/tasks/question-types/{self.task_id}/result",
            "/reading/study/review",
        ):
            response = self.webview.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/login", response.headers["Location"], path)
        self.assertEqual(self.webview.get("/api/reading-study/review/students").status_code, 401)

    def test_reading_study_glossary_stays_public_while_catalog_needs_access(self):
        glossary = self.webview.get("/api/reading-study/glossary")
        self.assertEqual(glossary.status_code, 200)
        self.assertIn("concepts", glossary.json)
        self.assertEqual(self.webview.get("/api/reading-study/catalog").status_code, 403)
        self.assertEqual(self.webview.get("/api/reading-study/catalog?task_id=1").status_code, 403)


if __name__ == "__main__":
    unittest.main()
