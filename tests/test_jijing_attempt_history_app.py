"""Every real jijing submission keeps its own read-only attempt; private-config runner only.

W4.3-6: a jijing submission overwrote the task's single ListeningTestSubmission row and
added one to its attempt count on every HTTP request. Two submissions of a part on one day
showed a count of 2 and only the last answers; a resend of the same request counted again.
The summary row stays (reports, scores and the mini program read it). Each real submission
now also keeps one PracticeSubmissionAttempt with its own answers, results, time and
duration, and a resend of the same round replays its receipt instead of counting again.
"""

import json
import re
import secrets
import sys
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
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
from services import jijing_attempts
from services.task_date_gate import beijing_today

PART = "jijing_10_test_22_part_1_1663"
SUBMIT = f"/api/listening/jijing/{PART}/submit"
READ = f"/api/listening/jijing/{PART}/submission"
FORM_PART = "xiahuar_009_p3"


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

    def post(self, client, answer, round_id=None, seconds=30, part_id=PART, **extra):
        body = {"answers": {"1": answer}, "duration_seconds": seconds, **extra}
        if round_id is not None:
            body["round_id"] = round_id
        reply = client.post(f"/api/listening/jijing/{part_id}/submit", json=body)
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
        client = self.client()
        old = client.get("/api/practice/history?limit=10").json["records"][0]["url"]
        self.assertIn("LAST OF THREE", client.get(old).text)
        self.submit(client, "FOURTH", "round-4", 20)
        snapshot = client.get(old)
        self.assertIn("LAST OF THREE", snapshot.text)
        self.assertNotIn("FOURTH", snapshot.text)
        self.assertNotIn('id="submitBtn"', snapshot.text)
        rows = self.attempts(task_id)
        self.assertEqual([row["number"] for row in rows], [3, 4])
        self.assertEqual([row["answer"] for row in rows], ["LAST OF THREE", "FOURTH"])
        # The old summary held the longest time of three, not the third one's: unknown.
        self.assertEqual([row["seconds"] for row in rows], [0, 20])
        self.assertEqual(self.summary(task_id), (4, "FOURTH", 90))
        history = self.client().get("/api/practice/history?limit=10").json["records"]
        record = next(r for r in history if r["source_label"] == "听力机经")
        self.assertEqual(record["legacy_missing_attempts"], 2)

    def _page_round(self, client, **params):
        page = client.get(f"/listening/jijing/{PART}", query_string=params)
        self.assertEqual(page.status_code, 200)
        return re.search(r'const jijingDraftScope = "([0-9a-f]{32})";', page.text)[1]

    def test_assignment_web_and_anonymous_link_race(self):
        tid, token = self.assignment()
        link = dict(task_id=tid, token=token)
        clients = [self.client(), self.client(anonymous=True)]
        rounds = [self._page_round(c, **link) for c in clients]
        self.assertNotEqual(*rounds)
        barrier = Barrier(2, timeout=8)
        recorded = jijing_attempts._recorded

        def simultaneous(key):
            value = recorded(key)
            barrier.wait()
            return value

        with (
            ThreadPoolExecutor(2) as pool,
            patch.object(jijing_attempts, "_recorded", simultaneous),
        ):
            jobs = [
                pool.submit(self.post, c, str(i), rounds[i], **link) for i, c in enumerate(clients)
            ]
            results = [job.result() for job in jobs]
        self.assertEqual(sum(status == 200 for status, _ in results), 1)
        winner = next(i for i, (status, _) in enumerate(results) if status == 200)
        code, denied = results[1 - winner]
        self.assertEqual((code, denied.get("error")), (403, "task_completed_read_only"))
        with self.app.app_context():
            self.assertEqual(PracticeRound.query.filter_by(student_id=self.profile).count(), 1)
        again = self.submit(clients[winner], str(winner), rounds[winner], **link)
        self.assertTrue(again["replayed"])
        self.assertEqual(again["attempt_id"], results[winner][1]["attempt_id"])
        self.assertEqual(self.summary(tid)[:2], (1, str(winner)))
        self.assertEqual(len(self.attempts(tid)), 1)

    def test_free_page_cannot_read_or_submit_after_switch(self):
        a, b = self.client(), self.client(self.other)
        old = self._page_round(a)
        self.submit(b, "B", self._page_round(b))
        new = self._page_round(b)
        api = f"/api/listening/jijing/{PART}/submission"
        with self.subTest("read"):
            read = b.get(api, query_string={"round_id": old})
            self.assertEqual(read.status_code, 409)
            self.assertNotIn("submission", read.json)
        status, refused = self.post(b, "A", old)
        self.assertEqual(status, 409)
        self.assertNotIn("next_draft_scope", refused)
        self.assertEqual(self._page_round(b), new)
        self.assertEqual(b.get(api).json["submission"]["answers"], {"1": "B"})

    def test_part_drift_never_grades_an_old_draft_or_enriches_an_old_receipt(self):
        client = self.client()
        first = self._page_round(client)
        stored = self.submit(client, "first", first)
        current = self._page_round(client)
        detail = f"/api/practice/history/attempt/{stored['attempt_id']}"
        self.assertTrue(client.get(detail).json["review"])
        original = Path.read_bytes

        def changed(path):
            data = original(path)
            if path.name != PART + ".json":
                return data
            payload = json.loads(data)
            payload["groups"][0]["items"][0]["answer"] = "DIFFERENT-EDITION"
            return json.dumps(payload).encode()

        tid, token = self.assignment()
        link = dict(task_id=tid, token=token)
        assigned = self._page_round(client, **link)
        with patch.object(Path, "read_bytes", changed):
            view = client.get(f"/listening/jijing/{PART}?history_attempt={stored['attempt_id']}")
            self.assertIn("只读", view.text)
            self.assertIn("first", view.text)
            self.assertNotIn("DIFFERENT-EDITION", view.text)
            self.assertNotIn('id="submitBtn"', view.text)
            self.assertEqual(self.post(client, "assigned", assigned, **link)[0], 409)
            self.assertFalse(self.attempts(tid))
            for route in ("detail", "latest", "replay"):
                with self.subTest(route=route):
                    if route == "replay":
                        data = self.submit(client, "first", first)
                        self.assertTrue(data["replayed"])
                        self.assertFalse(data.get("next_draft_scope"))
                    else:
                        data = client.get(detail if route == "detail" else READ).json
                    self.assertTrue(data.get("review") is None)
                    self.assertEqual(data.get("review_unavailable"), "material_changed")
                    self.assertEqual(data["submission"]["results"], stored["submission"]["results"])
            self.assertEqual(client.get(READ, query_string={"round_id": current}).status_code, 409)
            self.assertEqual(self.post(client, "second", current)[0], 409)
        self.assertEqual(self.summary(stored["task"]["id"])[0], 1)
        self.submit(client, "second", current)

    def test_old_assignment_summary_has_its_own_authenticated_read_only_view(self):
        a = self.client()
        tid, token = self.assignment()
        with self.app.app_context():
            task = db.session.get(Task, tid)
            task.status = "done"
            task.submitted_at = datetime.utcnow()
            db.session.add(
                ListeningTestSubmission(
                    task_id=tid,
                    student_name=self.name,
                    test_id=PART,
                    attempt_count=3,
                    answers_json='{"1":"OLD-HOMEWORK"}',
                    results_json="[]",
                    correct_count=1,
                    total_count=2,
                    accuracy=50,
                    submitted_at=task.submitted_at,
                )
            )
            db.session.commit()
        record = next(
            r
            for r in a.get("/api/practice/history?limit=10").json["records"]
            if r["source_label"] == "听力机经"
        )
        url = record["attempts"][0]["url"]
        self.assertNotEqual(url, f"/listening/jijing/{PART}")
        self.assertFalse(self.attempts(tid))
        self.assertEqual(
            a.get(url.replace("history_number=3", "history_number=1")).status_code, 404
        )
        self.assertEqual(self.post(a, "blocked", history_summary=tid)[0], 403)
        self.assertEqual(
            a.get(READ, query_string={"task_id": tid, "token": token}).json["review_unavailable"],
            "version_unverified",
        )
        self.submit(a, "FREE-OTHER", self._page_round(a))
        for enabled in (False, True):
            with patch.dict(self.app.config, PRACTICE_DESK_ENABLED=enabled):
                view = a.get(url)
                self.assertEqual(view.status_code, 200)
                self.assertIn("OLD-HOMEWORK", view.text)
                self.assertIn("只读", view.text)
                self.assertNotIn("FREE-OTHER", view.text)
                self.assertNotIn('id="submitBtn"', view.text)
                self.assertIn("no-store", view.cache_control)
                self.assertIn(self.client(self.other).get(url).status_code, (403, 404))
                self.assertIn(self.client(anonymous=True).get(url).status_code, (403, 404))
        self.assertFalse(self.attempts(tid))
        self.assertEqual(self.summary(tid)[:2], (3, "OLD-HOMEWORK"))
        with patch.object(self.module, "resolve_listening_part_path", return_value=None):
            self.assertIn("OLD-HOMEWORK", a.get(url).text)
            self.assertEqual(a.get(f"/listening/jijing/{PART}").status_code, 404)
            self.assertEqual(self.client(self.other).get(url).status_code, 404)

    def test_legacy_payload_is_still_graded_only_for_authorized_clients(self):
        payload = dict(answers={}, correct=999, total=999, results=[{"q": "forged"}])
        url = "/api/listening/jijing/xiahuar_009_p3/submit"
        self.assertEqual(self.client(anonymous=True).post(url, json=payload).status_code, 403)
        client = self.client()
        reply = client.post(url, json=payload)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json["result"]["correct"], 0)
        self.assertEqual(reply.json["result"]["total"], 10)
        self.assertEqual(reply.json["result"]["results"][0]["value"], "")
        again = client.post(url, json=payload)
        self.assertTrue(again.json["replayed"])
        self.assertEqual(again.json["attempt_id"], reply.json["attempt_id"])

    def test_only_free_jijing_sets_free_catalog_status(self):
        a = self.client()
        tid, token = self.assignment()
        self.submit(a, "assignment", "homework", task_id=tid, token=token)

        def marked():
            with self.app.app_context():
                profile = db.session.get(StudentProfile, self.profile)
                done = PART in self.module._listening_jijing_status_map(profile)
            html = a.get("/listening/jijing")
            self.assertEqual(html.status_code, 200)
            _, link, tail = html.text.partition(f'href="/listening/jijing/{PART}"')
            self.assertTrue(link)
            self.assertEqual("已刷 · " in tail.split("</a>", 1)[0], done)
            return done

        self.assertFalse(marked())
        self.submit(a, "free", self._page_round(a))
        self.assertTrue(marked())

    def test_shared_context_rechecks_mode_identity_edition_and_never_writes(self):
        teacher = self.client(self.teacher)
        room = self.client(anonymous=True)
        with patch.dict(self.app.config, CLASSROOM_PASSCODE="isolated-room"):
            self.assertEqual(
                room.post("/classroom", data={"passcode": "isolated-room"}).status_code, 302
            )
        self.addCleanup(room.get, "/logout")
        student = self.client()
        self.submit(student, "PRIVATE", self._page_round(student))

        def shared(client):
            page = client.get(f"/listening/jijing/{PART}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("const jijingDraftScope = null;", page.text)
            match = re.search(r'const jijingSharedContext = "([a-f0-9]{32})";', page.text)
            self.assertIsNotNone(match)
            return {"shared_context": match[1]}

        original = Path.read_bytes

        def changed(path):
            return original(path) + (b" " if path.name == PART + ".json" else b"")

        for client, different in ((teacher, room), (room, teacher)):
            fields = shared(client)
            self.assertIsNone(client.get(READ, query_string=fields).json["submission"])
            status, scored = self.post(client, "LOCAL", **fields)
            self.assertEqual(status, 200)
            self.assertFalse(scored["synced"])
            self.assertGreater(scored["result"]["total"], 0)
            for wrong in (different, student):
                read = wrong.get(READ, query_string=fields)
                self.assertEqual(read.status_code, 409)
                self.assertNotIn("submission", read.json)
                code, refused = self.post(wrong, "LOCAL", **fields)
                self.assertEqual(code, 409)
                self.assertNotIn("next_draft_scope", refused)
            with patch.object(Path, "read_bytes", changed):
                self.assertEqual(client.get(READ, query_string=fields).status_code, 409)
                self.assertEqual(self.post(client, "LOCAL", **fields)[0], 409)
        # A different teacher and another grant in the same classroom mode are distinct.
        with self.app.app_context():
            other = self._user("other_teacher", User.ROLE_TEACHER, uuid.uuid4().hex[:10])
            other_id = other.id
            db.session.commit()
        staff_fields = shared(teacher)
        self.assertEqual(self.post(self.client(other_id), "OTHER", **staff_fields)[0], 409)
        room_fields = shared(room)
        room.get("/logout")
        with patch.dict(self.app.config, CLASSROOM_PASSCODE="isolated-room"):
            self.assertEqual(
                room.post("/classroom", data={"passcode": "isolated-room"}).status_code, 302
            )
        self.assertNotEqual(shared(room), room_fields)
        self.assertEqual(room.get(READ, query_string=room_fields).status_code, 409)
        self.assertEqual(student.get(READ).json["submission"]["answers"], {"1": "PRIVATE"})
        self.assertEqual(student.get(READ).json["submission"]["attempt_count"], 1)
        self.assertFalse(self.post(teacher, "OLD-LOCAL")[1]["synced"])

    def _teacher_form(self):
        teacher = self.client(self.teacher)
        reply = teacher.post(
            "/tasks",
            data=dict(
                date=beijing_today().isoformat(),
                student_name=self.name,
                task_source="listening",
                listening_resource_type="jijing",
                listening_exercise_id=FORM_PART,
                status="pending",
            ),
            headers={"Accept": "application/json"},
        )
        self.assertEqual(reply.status_code, 200)
        with self.app.app_context():
            task = Task.query.filter_by(created_by=self.teacher, student_name=self.name).one()
            self.task_ids.append(task.id)
            self.assertIsNone(task.practice_student_id)
            self.assertEqual(task.plan_item.plan.student_id, self.profile)
            return task.id, task.listening_access_token

    def _change_student(self, tid):
        with self.app.app_context():
            name = db.session.get(StudentProfile, self.peer).full_name
        return self.client(self.teacher).post(
            f"/api/tasks/{tid}/edit",
            json={"student_name": name, "status": "pending", "note": "new assignment"},
        )

    def test_real_form_completed_assignment_cannot_move(self):
        self._completed_jijing_cannot_move(self._teacher_form(), FORM_PART)

    def test_legacy_unbound_assignment_cannot_move_after_submission(self):
        self._completed_jijing_cannot_move(self.assignment(owner=False))

    def _completed_jijing_cannot_move(self, link, part_id=PART):
        tid, token = link
        client = self.client()
        saved = self.submit(client, "ORIGINAL", "owned", task_id=tid, token=token, part_id=part_id)
        reply = self._change_student(tid)
        self.assertEqual(
            (reply.status_code, reply.json.get("error")), (409, "paper_reassignment_blocked")
        )
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertEqual(
                (task.student_name, task.status, task.plan_item.plan.student_id),
                (self.name, "done", self.profile),
            )
            self.assertEqual(task.listening_access_token, token)
        detail = f"/api/practice/history/attempt/{saved['attempt_id']}"
        self.assertEqual(client.get(detail).json["submission"]["answers"], {"1": "ORIGINAL"})
        self.assertEqual(self.client(self.other).get(detail).status_code, 404)
        self.assertEqual(self.summary(tid)[:2], (1, "ORIGINAL"))

    def test_real_form_unstarted_can_move_with_plan_and_new_link(self):
        tid, token = self._teacher_form()
        self.assertEqual(self._change_student(tid).status_code, 200)
        with self.app.app_context():
            task = db.session.get(Task, tid)
            self.assertEqual(task.plan_item.plan.student_id, self.peer)
            self.assertEqual(task.practice_student_id, self.peer)
            self.assertEqual(task.student_name, task.plan_item.plan.student.full_name)
            self.assertEqual(task.note, "new assignment")
            new = task.listening_access_token
            self.assertNotEqual(token, new)
        guest = self.client(anonymous=True)
        self.assertEqual(
            guest.get(
                READ.replace(PART, FORM_PART), query_string=dict(task_id=tid, token=token)
            ).status_code,
            403,
        )
        self.submit(guest, "NEW", task_id=tid, token=new, part_id=FORM_PART)
        self.assertEqual(self.summary(tid)[:2], (1, "NEW"))

    def test_summary_only_blocks_transfer_even_if_task_flags_are_stale(self):
        tid, token = self.assignment(owner=False)
        with self.app.app_context():
            db.session.add(
                ListeningTestSubmission(
                    task_id=tid,
                    student_name=self.name,
                    test_id=PART,
                    answers_json='{"1":"OLD-ROW"}',
                    attempt_count=1,
                    submitted_at=datetime.utcnow(),
                )
            )
            db.session.commit()
        self.assertEqual(self._change_student(tid).status_code, 409)
        self.assertEqual(self.summary(tid)[:2], (1, "OLD-ROW"))
        link = dict(task_id=tid, token=token)
        self.assertEqual(
            self.client().get(READ, query_string=link).json["submission"]["answers"],
            {"1": "OLD-ROW"},
        )
        with self.app.app_context():
            db.session.get(Task, tid).student_name = db.session.get(
                StudentProfile, self.peer
            ).full_name
            db.session.commit()
        for client in (self.client(self.other), self.client(anonymous=True)):
            self.assertEqual(client.get(READ, query_string=link).status_code, 403)

    def test_inconsistent_round_blocks_detail_summary_history_and_anonymous_link(self):
        tid, token = self._teacher_form()
        link = dict(task_id=tid, token=token)
        saved = self.submit(self.client(), "KEEP-PRIVATE", "only", part_id=FORM_PART, **link)
        with self.app.app_context():
            task = db.session.get(Task, tid)
            task.student_name = db.session.get(StudentProfile, self.peer).full_name
            task.plan_item.plan.student_id = self.peer
            db.session.commit()
        peer = self.client(self.other)
        for client in (peer, self.client(anonymous=True)):
            read = client.get(READ.replace(PART, FORM_PART), query_string=link)
            self.assertIn(read.status_code, (403, 404))
            self.assertNotIn("KEEP-PRIVATE", read.text)
        detail = f"/api/practice/history/attempt/{saved['attempt_id']}"
        self.assertEqual(peer.get(detail).status_code, 404)
        self.assertEqual(peer.get("/api/practice/history?limit=10").json["records"], [])
        with patch.dict(
            self.app.config, PRACTICE_DESK_ENABLED=True, PRACTICE_DESK_USER_IDS=str(self.other)
        ):
            self.assertEqual(peer.get("/api/practice/recent").json["records"], [])
        self.assertEqual(self.summary(tid)[:2], (1, "KEEP-PRIVATE"))


if __name__ == "__main__":
    unittest.main()
