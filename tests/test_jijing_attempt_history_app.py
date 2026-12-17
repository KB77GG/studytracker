"""Every real jijing submission keeps its own read-only attempt; private-config runner only.

W4.3-6: a jijing submission overwrote the task's single ListeningTestSubmission row and
added one to its attempt count on every HTTP request. Two submissions of a part on one day
showed a count of 2 and only the last answers; a resend of the same request counted again.
The summary row stays (reports, scores and the mini program read it). Each real submission
now also keeps one PracticeSubmissionAttempt with its own answers, results, time and
duration, and a resend of the same round replays its receipt instead of counting again.
"""

import json
import secrets
import sys
import unittest
import uuid
from datetime import datetime
from unittest.mock import patch

from models import (
    ListeningTestSubmission,
    PlanItem,
    PracticeRound,
    PracticeSubmissionAttempt,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    db,
)
from services.task_date_gate import beijing_today

PART = "jijing_10_test_22_part_1_1663"
SUBMIT = f"/api/listening/jijing/{PART}/submit"


class JijingAttemptHistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.module = module
        cls.app = module.app

    def setUp(self):
        suffix = uuid.uuid4().hex[:10]
        self.user_ids, self.task_ids, self.profiles = [], [], []
        with self.app.app_context():
            teacher = self._user("teacher", User.ROLE_TEACHER, suffix)
            student = self._user("student", User.ROLE_STUDENT, suffix)
            other = self._user("other", User.ROLE_STUDENT, suffix)
            profile = StudentProfile(full_name=f"机经历史合成学生{suffix}", user_id=student.id)
            peer = StudentProfile(full_name=f"机经历史同班学生{suffix}", user_id=other.id)
            db.session.add_all([profile, peer])
            db.session.flush()
            self.teacher, self.student, self.other = teacher.id, student.id, other.id
            self.profile, self.peer, self.name = profile.id, peer.id, profile.full_name
            self.profiles = [profile.id, peer.id]
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _user(self, name, role, suffix):
        user = User(
            username=f"jj_hist_{name}_{suffix}",
            password_hash="synthetic-unused",
            role=role,
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        return user

    def assignment(self, *, owner=True, name=None):
        """A teacher's jijing task for today, owned by the student unless ``owner`` is False."""
        with self.app.app_context():
            task = Task(
                student_name=name or self.name,
                category="雅思-听力-机经",
                detail="synthetic assignment",
                date=beijing_today().isoformat(),
                status="pending",
                planned_minutes=15,
                listening_resource_type="jijing",
                listening_exercise_id=PART,
                listening_access_token=secrets.token_urlsafe(16),
                practice_student_id=self.profile if owner else None,
                created_by=self.teacher,
            )
            db.session.add(task)
            db.session.commit()
            self.task_ids.append(task.id)
            return task.id, task.listening_access_token

    def _cleanup(self):
        with self.app.app_context():
            ids = self.task_ids + [
                task.id
                for task in Task.query.filter(Task.practice_student_id.in_(self.profiles)).all()
            ]
            items = [
                task.plan_item
                for task in Task.query.filter(Task.id.in_(ids)).all()
                if task.plan_item
            ]
            PracticeRound.query.filter(PracticeRound.student_id.in_(self.profiles)).delete()
            PracticeSubmissionAttempt.query.filter(
                PracticeSubmissionAttempt.task_id.in_(ids)
            ).delete()
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
            PlanItem.query.filter(PlanItem.id.in_([item.id for item in items])).delete()
            StudyPlan.query.filter(StudyPlan.id.in_({item.plan_id for item in items})).delete()
            StudentProfile.query.filter(StudentProfile.id.in_(self.profiles)).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    def client(self, user=None, *, anonymous=False):
        client = self.app.test_client()
        if not anonymous:
            with client.session_transaction() as session:
                session["_user_id"] = str(user or self.student)
                session["_fresh"] = True
        return client

    def post(self, client, answer, round_id=None, seconds=30, **extra):
        body = {"answers": {"1": answer}, "duration_seconds": seconds, **extra}
        if round_id is not None:
            body["round_id"] = round_id
        reply = client.post(SUBMIT, json=body)
        return reply.status_code, reply.get_json(silent=True) or {}

    def submit(self, client, answer, round_id=None, seconds=30, **extra):
        status, data = self.post(client, answer, round_id, seconds, **extra)
        self.assertEqual(status, 200, data.get("error"))
        self.assertTrue(data.get("synced"))
        return data

    def attempts(self, task_id):
        with self.app.app_context():
            rows = (
                PracticeSubmissionAttempt.query.filter_by(task_id=task_id)
                .order_by(PracticeSubmissionAttempt.attempt_number)
                .all()
            )
            return [
                dict(
                    id=row.id,
                    number=row.attempt_number,
                    kind=row.kind,
                    test=row.test_id,
                    answer=json.loads(row.answers_json or "{}").get("1"),
                    results=row.results_json,
                    seconds=row.duration_seconds,
                    accuracy=row.accuracy,
                    correct=row.correct_count,
                    total=row.total_count,
                    at=row.submitted_at,
                    scope=row.scope_number,
                )
                for row in rows
            ]

    def summary(self, task_id):
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=task_id).one()
            return row.attempt_count, json.loads(row.answers_json).get("1"), row.duration_seconds

    def test_each_real_submission_is_its_own_attempt_and_a_resend_is_not(self):
        client = self.client()
        first = self.submit(client, "A", "round-a", 11)
        task_id = first["task"]["id"]
        snapshot = self.attempts(task_id)
        second = self.submit(client, "B", "round-b", 22)
        resend = self.submit(client, "B", "round-b", 22)
        self.assertTrue(resend.get("replayed"))
        self.assertEqual(resend["attempt_id"], second["attempt_id"])
        self.assertEqual(resend["result"], second["result"])
        third = self.submit(client, "B", "round-c", 33)  # a new round with the same answers
        self.assertEqual({second["task"]["id"], third["task"]["id"]}, {task_id})

        rows = self.attempts(task_id)
        self.assertEqual([row["number"] for row in rows], [1, 2, 3])
        self.assertEqual([row["answer"] for row in rows], ["A", "B", "B"])
        self.assertEqual([row["seconds"] for row in rows], [11, 22, 33])
        self.assertEqual(
            [row["id"] for row in rows],
            [first["attempt_id"], second["attempt_id"], third["attempt_id"]],
        )
        for row in rows:
            self.assertEqual((row["kind"], row["test"], row["scope"]), ("listening", PART, None))
            self.assertTrue(row["results"] and row["at"] and row["total"])
        self.assertEqual(rows[0], snapshot[0], "a later submission never rewrites an attempt")
        self.assertLessEqual(rows[0]["at"], rows[1]["at"])
        # The summary row keeps its meaning: the latest answers, the count, the longest time.
        self.assertEqual(self.summary(task_id), (3, "B", 33))
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            self.assertEqual((task.homework_role, task.practice_student_id), ("self", self.profile))
            rounds = PracticeRound.query.filter_by(student_id=self.profile).all()
            self.assertEqual(sorted(r.attempt_id for r in rounds), [r["id"] for r in rows])
            self.assertTrue(all(r.material_version for r in rounds))

    def test_one_round_is_counted_once_however_it_arrives(self):
        client = self.client()
        first = self.submit(client, "A", "round-a")
        task_id = first["task"]["id"]
        # A different answer under a round that is already recorded is refused, not counted.
        status, data = self.post(client, "CHANGED", "round-a")
        self.assertEqual((status, data.get("error")), (409, "round_conflict"))
        # Two requests at once: the second finds the claim only when it writes.
        import services.jijing_attempts as attempts

        with patch.object(attempts, "_recorded", return_value=None):
            race = self.submit(client, "A", "round-a")
        self.assertTrue(race.get("replayed"))
        self.assertEqual(race["attempt_id"], first["attempt_id"])
        # An old page sends no round: its answers name the round on that day.
        old = self.submit(client, "OLD")
        again = self.submit(client, "OLD")
        self.assertTrue(again.get("replayed"))
        self.assertEqual(again["attempt_id"], old["attempt_id"])
        self.submit(client, "OLD CHANGED")
        status, data = self.post(client, "A", "bad round!")
        self.assertEqual((status, data.get("error")), (400, "invalid_round"))
        self.assertEqual(
            [row["answer"] for row in self.attempts(task_id)], ["A", "OLD", "OLD CHANGED"]
        )
        self.assertEqual(self.summary(task_id)[0], 3)

    def test_assignment_keeps_its_rule_and_resends_replay_it(self):
        task_id, token = self.assignment()
        client = self.client()
        link = dict(task_id=task_id, token=token)
        done = self.submit(client, "HOMEWORK", "round-h", 40, **link)
        self.assertEqual((done["task"]["id"], done["task"]["status"]), (task_id, "done"))
        resend = self.submit(client, "HOMEWORK", "round-h", 40, **link)
        self.assertTrue(resend.get("replayed"))
        self.assertEqual(resend["attempt_id"], done["attempt_id"])
        # A completed assignment still takes no new submission, from a new or an old page.
        for round_id, answer in (("round-i", "AGAIN"), (None, "AGAIN"), (None, "HOMEWORK")):
            status, _data = self.post(client, answer, round_id, **link)
            self.assertNotEqual(status, 200, (round_id, answer))
        self.assertEqual([row["answer"] for row in self.attempts(task_id)], ["HOMEWORK"])
        self.assertEqual(self.summary(task_id)[0], 1)

    def test_a_link_without_an_account_counts_each_round_once(self):
        # The mini program opens the assignment link in a web-view without a site account.
        task_id, token = self.assignment()
        webview = self.client(anonymous=True)
        link = dict(task_id=task_id, token=token)
        first = self.submit(webview, "VIEW", None, **link)  # an old page: no round name
        again = self.submit(webview, "VIEW", None, **link)
        self.assertTrue(again.get("replayed"))
        self.assertEqual(again["attempt_id"], first["attempt_id"])
        with self.app.app_context():
            (row,) = PracticeRound.query.filter_by(attempt_id=first["attempt_id"]).all()
            self.assertEqual(row.student_id, self.profile)

        # A task whose student cannot be told (no binding, no unique name) still takes one
        # submission; the resend finds it done and is not counted again.
        unknown, unknown_token = self.assignment(owner=False, name="未绑定" + uuid.uuid4().hex)
        link = dict(task_id=unknown, token=unknown_token)
        self.submit(webview, "LOOSE", "round-l", **link)
        status, _data = self.post(webview, "LOOSE", "round-l", **link)
        self.assertNotEqual(status, 200)
        self.assertEqual([row["answer"] for row in self.attempts(unknown)], ["LOOSE"])
        self.assertEqual(self.summary(unknown)[0], 1)

    def test_history_is_the_students_own_and_read_only(self):
        client = self.client()
        first = self.submit(client, "A", "round-a", 11)
        second = self.submit(client, "B", "round-b", 22)
        task_id = first["task"]["id"]

        history = client.get("/api/practice/history?limit=10")
        self.assertEqual(history.status_code, 200)
        record = next(r for r in history.json["records"] if r["source_label"] == "听力机经")
        urls = sorted(attempt["url"] for attempt in record["attempts"])
        self.assertEqual(
            urls,
            sorted(
                f"/listening/jijing/{PART}?history_attempt={data['attempt_id']}"
                for data in (first, second)
            ),
        )
        for data, answer in ((first, "A"), (second, "B")):
            one = client.get(f"/api/practice/history/attempt/{data['attempt_id']}")
            self.assertEqual(one.status_code, 200)
            self.assertEqual(one.json["submission"]["answers"], {"1": answer})
            page = client.get(f"/listening/jijing/{PART}?history_attempt={data['attempt_id']}")
            self.assertEqual(page.status_code, 200)
            html = page.get_data(as_text=True)
            self.assertIn("const jijingDraftScope = null;", html)
            self.assertIn(f"const jijingHistoryAttempt = {data['attempt_id']};", html)

        before = (self.attempts(task_id), self.summary(task_id))
        status, data = self.post(client, "C", "round-c", history_attempt=first["attempt_id"])
        self.assertEqual((status, data.get("error")), (403, "read_only"))
        reply = client.post(
            f"{SUBMIT}?history_attempt={first['attempt_id']}",
            json={"answers": {"1": "C"}, "round_id": "round-d"},
        )
        self.assertEqual(reply.status_code, 403)
        self.assertEqual((self.attempts(task_id), self.summary(task_id)), before)

        # Another student, an anonymous visitor and staff see none of it.
        for other in (
            self.client(self.other),
            self.client(anonymous=True),
            self.client(self.teacher),
        ):
            one = other.get(f"/api/practice/history/attempt/{first['attempt_id']}")
            self.assertIn(one.status_code, (401, 404))
            page = other.get(f"/listening/jijing/{PART}?history_attempt={first['attempt_id']}")
            self.assertIn(page.status_code, (403, 404), page.status_code)
            self.assertNotIn(str(first["attempt_id"]) + ";", page.get_data(as_text=True))
        peer = self.client(self.other).get("/api/practice/history?limit=10")
        self.assertEqual([r for r in peer.json["records"] if r["source_label"] == "听力机经"], [])

    def test_old_summary_is_kept_and_overwritten_answers_are_not_invented(self):
        with self.app.app_context():
            task = Task(
                student_name=self.name,
                category="雅思-听力-机经",
                detail="legacy self practice",
                date=beijing_today().isoformat(),
                status="done",
                homework_role="self",
                listening_resource_type="jijing",
                listening_exercise_id=PART,
                listening_access_token=secrets.token_urlsafe(16),
                practice_student_id=self.profile,
                created_by=self.student,
                submitted_at=datetime.utcnow(),
            )
            db.session.add(task)
            db.session.flush()
            db.session.add(
                ListeningTestSubmission(
                    task_id=task.id,
                    student_name=self.name,
                    test_id=PART,
                    attempt_count=3,
                    answers_json=json.dumps({"1": "LAST OF THREE"}),
                    results_json="[]",
                    correct_count=1,
                    total_count=2,
                    accuracy=50.0,
                    duration_seconds=90,
                    submitted_at=datetime.utcnow(),
                )
            )
            db.session.commit()
            task_id = task.id
        self.submit(self.client(), "FOURTH", "round-4", 20)
        rows = self.attempts(task_id)
        self.assertEqual([row["number"] for row in rows], [3, 4])
        self.assertEqual([row["answer"] for row in rows], ["LAST OF THREE", "FOURTH"])
        # The old summary held the longest time of three, not the third one's: unknown.
        self.assertEqual([row["seconds"] for row in rows], [0, 20])
        self.assertEqual(self.summary(task_id), (4, "FOURTH", 90))
        history = self.client().get("/api/practice/history?limit=10").json["records"]
        record = next(r for r in history if r["source_label"] == "听力机经")
        self.assertEqual(record["legacy_missing_attempts"], 2)


if __name__ == "__main__":
    unittest.main()
