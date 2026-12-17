"""Task links opened without a browser session; run only with the private-config runner.

A WeChat web-view opens the jijing link from the mini program with no cookies at all,
so the link itself has to carry the task, while free practice still needs an account.
Staff pages keep their own login redirect, and the shared grammar glossary stays open.
"""

import html
import re
import secrets
import sys
import unittest
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from models import ListeningTestSubmission, StudentProfile, Task, User, db
from services.task_date_gate import beijing_today
from tests.practice_records_cleanup import remove_practice_records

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
            ids = remove_practice_records([self.task_id], self.profile_ids)
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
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
        # Signed in as the owner, the stale link explains itself before anything is answered.
        recovery = self.webview.get(stale)
        self.assertEqual(recovery.status_code, 200)
        self.assertIn("no-store", recovery.headers["Cache-Control"])
        body = recovery.get_data(as_text=True)
        self.assertIn("这个作业链接已失效，请从我的任务重新打开", body)
        self.assertNotIn("questionRoot", body)
        self.assertNotIn('"answer":', body)
        current = html.unescape(re.search(r'href="([^"]+)" data-current-task', body).group(1))
        self.assertEqual(current, self.link)
        # The stale token still reads back and submits nothing.
        stale_query = {"task_id": self.task_id, "token": "stale"}
        self.assertEqual(
            self.webview.get(
                f"/api/listening/jijing/{PART}/submission", query_string=stale_query
            ).status_code,
            403,
        )
        self.assertEqual(
            self.webview.post(
                f"/api/listening/jijing/{PART}/submit", json={"answers": {}, **stale_query}
            ).status_code,
            403,
        )

        # The current link is the task itself: read back, answer once, and review.
        self.assertEqual(self.webview.get(current).status_code, 200)
        readback = self.webview.get(
            f"/api/listening/jijing/{PART}/submission", query_string=self.query
        )
        self.assertEqual(readback.status_code, 200, readback.json)
        self.assertFalse(readback.json["task"].get("read_only"))
        payload = {"answers": {}, "duration_seconds": 30, **self.query}
        first = self.webview.post(f"/api/listening/jijing/{PART}/submit", json=payload)
        self.assertEqual(first.status_code, 200, first.json)
        # W4.3-6: the same request again (a lost reply) replays its receipt and counts
        # nothing; a different submission to the completed assignment is still refused.
        again = self.webview.post(f"/api/listening/jijing/{PART}/submit", json=payload)
        self.assertEqual(again.status_code, 200, again.json)
        self.assertTrue(again.json.get("replayed"))
        self.assertEqual(again.json["attempt_id"], first.json["attempt_id"])
        changed = dict(payload, answers={"1": "another answer"})
        refused = self.webview.post(f"/api/listening/jijing/{PART}/submit", json=changed)
        self.assertNotEqual(refused.status_code, 200)
        with self.app.app_context():
            rows = ListeningTestSubmission.query.filter_by(task_id=self.task_id).all()
            self.assertEqual([row.attempt_count for row in rows], [1])
            self.assertEqual(db.session.get(Task, self.task_id).status, "done")
        review = self.webview.get(
            f"/api/listening/jijing/{PART}/submission", query_string=self.query
        )
        self.assertEqual(review.status_code, 200)
        self.assertTrue(review.json["submission"])

        # Once submitted, the old link offers the submission, never a fresh attempt.
        done = self.webview.get(stale).get_data(as_text=True)
        self.assertIn("查看我的提交", done)
        self.assertNotIn("打开当前作业", done)

    def test_stale_link_recovery_is_only_for_the_owner_of_an_open_task(self):
        stale = f"/listening/jijing/{PART}?task_id={self.task_id}&token=stale"
        other = self.app.test_client()
        with other.session_transaction() as session:
            session["_user_id"] = str(self.other_user_id)
        refused = other.get(stale)
        self.assertEqual(refused.status_code, 403)
        # The stale link never hands another account the current token.
        self.assertNotIn(self.token, refused.get_data(as_text=True))
        self.assertEqual(other.get(self.link).status_code, 403)
        self.assertEqual(
            other.post(
                f"/api/listening/jijing/{PART}/submit", json={"answers": {}, **self.query}
            ).status_code,
            403,
        )

        owner = self.app.test_client()
        with owner.session_transaction() as session:
            session["_user_id"] = str(self.user_ids[0])
        # A link to another part or an expired task keeps the existing refusal.
        wrong_part = (
            f"/listening/jijing/jijing_10_test_22_part_2_1664?task_id={self.task_id}&token=stale"
        )
        self.assertEqual(owner.get(wrong_part).status_code, 403)
        self._set_date(-10)
        expired = owner.get(stale)
        self.assertEqual(expired.status_code, 403)
        self.assertNotIn(self.token, expired.get_data(as_text=True))
        self._set_date(0)
        with self.app.app_context():
            self.assertEqual(db.session.get(Task, self.task_id).status, "pending")
            self.assertEqual(
                ListeningTestSubmission.query.filter_by(task_id=self.task_id).count(), 0
            )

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
