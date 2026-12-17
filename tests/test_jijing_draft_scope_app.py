"""Unsubmitted jijing answers stay with one account, task and material; private runner only.

W4.1-1: the page used to keep drafts under the part and an old name field (``guest`` by
default) and restored them before the task was checked, so a draft followed the browser to
another task and to another student. The server now hands the page an opaque key for the
confirmed owner, task (or free-practice round) and material version, or none at all.
W4.2-5: drafts under the old keys stay in the browser untouched and are never restored.
"""

import json
import re
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from models import ListeningTestSubmission, StudentProfile, Task, User, db
from services.task_date_gate import beijing_today
from tests.practice_records_cleanup import remove_practice_records

PART = "jijing_10_test_22_part_1_1663"
SCOPE = re.compile(r"const jijingDraftScope = (null|\"[0-9a-f]{32}\");")
NOTICE = re.compile(r"const jijingNoSaveNotice = (null|\"[^\"]+\");")
STATUS = re.compile(r"<span class=\"practice-shell__save\"[^>]*>([^<]*)</span>")
TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "listening" / "jijing_part.html"


class JijingDraftScopeTest(unittest.TestCase):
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
        self.user_ids, self.profile_ids, self.task_ids = [], [], []
        with self.app.app_context():
            teacher = self._user("teacher", User.ROLE_TEACHER, suffix)
            self.teacher = teacher.id
            self.a, self.a_profile = self._student("a", suffix)
            self.b, self.b_profile = self._student("b", suffix)
            self.a1 = self._task(self.a_profile, teacher.id)
            self.a2 = self._task(self.a_profile, teacher.id)
            self.b1 = self._task(self.b_profile, teacher.id)
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _user(self, name, role, suffix):
        user = User(
            username=f"draft_{name}_{suffix}",
            password_hash="synthetic-unused",
            role=role,
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        return user

    def _student(self, name, suffix):
        user = self._user(name, User.ROLE_STUDENT, suffix)
        profile = StudentProfile(full_name=f"草稿合成学生{name}{suffix}", user_id=user.id)
        db.session.add(profile)
        db.session.flush()
        self.profile_ids.append(profile.id)
        return user.id, profile.id

    def _task(self, profile_id, teacher_id):
        profile = db.session.get(StudentProfile, profile_id)
        task = Task(
            student_name=profile.full_name,
            category="听力",
            detail="synthetic draft",
            date=beijing_today().isoformat(),
            status="pending",
            listening_resource_type="jijing",
            listening_exercise_id=PART,
            listening_access_token=secrets.token_urlsafe(16),
            practice_student_id=profile_id,
            created_by=teacher_id,
        )
        db.session.add(task)
        db.session.flush()
        self.task_ids.append(task.id)
        return task.id

    def _cleanup(self):
        with self.app.app_context():
            ids = remove_practice_records(self.task_ids, self.profile_ids)
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
            StudentProfile.query.filter(StudentProfile.id.in_(self.profile_ids)).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    def client(self, user_id=None):
        client = self.app.test_client()
        if user_id:
            with client.session_transaction() as session:
                session["_user_id"] = str(user_id)
                session["_fresh"] = True
        return client

    def link(self, task_id):
        with self.app.app_context():
            token = db.session.get(Task, task_id).listening_access_token
        return f"/listening/jijing/{PART}?task_id={task_id}&token={token}"

    def scope(self, client, url):
        page = client.get(url)
        self.assertEqual(page.status_code, 200, url)
        match = SCOPE.search(page.get_data(as_text=True))
        self.assertIsNotNone(match, "the page must say which draft it may keep")
        return None if match.group(1) == "null" else match.group(1).strip('"')

    def submit(self, task_id, attempts):
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=task_id).one_or_none()
            if row is None:
                task = db.session.get(Task, task_id)
                row = ListeningTestSubmission(
                    task_id=task_id,
                    student_name=task.student_name,
                    test_id=PART,
                    answers_json="{}",
                    results_json="[]",
                )
                db.session.add(row)
            row.attempt_count = attempts
            db.session.commit()

    def test_a_draft_belongs_to_one_account_task_and_round(self):
        a, b = self.client(self.a), self.client(self.b)
        first = self.scope(a, self.link(self.a1))
        self.assertIsNotNone(first)
        self.assertEqual(self.scope(a, self.link(self.a1)), first, "a reload keeps the draft")
        second_task = self.scope(a, self.link(self.a2))
        other_student = self.scope(b, self.link(self.b1))
        free = self.scope(a, f"/listening/jijing/{PART}")
        self.assertEqual(len({first, second_task, other_student, free}), 4)
        self.assertEqual(self.scope(self.client(self.a), self.link(self.a1)), first)

        # Submitting starts a new round of that task only. W4.3-3: free practice and each
        # assignment keep their own rounds (tests below check both directions).
        self.submit(self.a1, 1)
        redo = self.scope(a, self.link(self.a1))
        self.assertNotIn(redo, {first, None})
        self.assertEqual(self.scope(a, f"/listening/jijing/{PART}"), free)
        self.assertEqual(self.scope(a, self.link(self.a2)), second_task)
        self.submit(self.a1, 2)
        self.assertNotIn(self.scope(a, self.link(self.a1)), {first, redo})

        # The key names nobody: an HMAC, with no name or token in it.
        with self.app.app_context():
            task = db.session.get(Task, self.a1)
            secrets_seen = {task.listening_access_token, task.student_name}
        for value in (first, second_task, other_student, free, redo):
            self.assertRegex(value, r"^[0-9a-f]{32}$")
            for secret in secrets_seen:
                self.assertNotIn(secret, value)

    def _record(self, task_id, attempts, answer, *, day=None):
        """A submitted task, as the summary row and the task show it."""
        self.submit(task_id, attempts)
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            row = ListeningTestSubmission.query.filter_by(task_id=task_id).one()
            row.answers_json = json.dumps({"1": answer})
            row.submitted_at = task.submitted_at = datetime.utcnow()
            task.status = "done"
            if day:
                task.date = day
            db.session.commit()

    def _practice(self, profile_id, *, role="self", creator=None, day=None):
        """A student's own free-practice row: marked self, or a legacy row with no source."""
        with self.app.app_context():
            profile = db.session.get(StudentProfile, profile_id)
            task = Task(
                student_name=profile.full_name,
                category="雅思-听力-机经",
                detail="synthetic free practice",
                date=day or beijing_today().isoformat(),
                status="progress",
                listening_resource_type="jijing",
                listening_exercise_id=PART,
                listening_access_token=secrets.token_urlsafe(16),
                practice_student_id=profile_id,
                homework_role=role,
                created_by=creator if creator is not None else profile.user_id,
            )
            db.session.add(task)
            db.session.commit()
            self.task_ids.append(task.id)
            return task.id

    def free_read(self, client):
        response = client.get(f"/api/listening/jijing/{PART}/submission")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        answers = (data.get("submission") or {}).get("answers") or {}
        return (data.get("task") or {}).get("id"), answers.get("1")

    def test_assignments_and_free_practice_keep_their_own_rounds_and_records(self):
        """W4.3-3: one source never moves the other's round, draft or read-back."""
        a, b = self.client(self.a), self.client(self.b)
        free_url = f"/listening/jijing/{PART}"
        free, k1 = self.scope(a, free_url), self.scope(a, self.link(self.a1))
        k2 = self.scope(a, self.link(self.a2))
        self.assertEqual(self.free_read(a), (None, None))

        # An assignment submitted: its own round moves; free practice keeps its draft key and
        # never reads (so never pre-fills) the homework answers. Other assignments stay.
        self._record(self.a1, 1, "HOMEWORK")
        self.assertNotEqual(self.scope(a, self.link(self.a1)), k1)
        self.assertEqual(self.scope(a, free_url), free)
        self.assertEqual(self.scope(a, self.link(self.a2)), k2)
        self.assertEqual(self.free_read(a), (None, None))
        k1 = self.scope(a, self.link(self.a1))

        # Free practice submitted: only the free round moves, and only it is read back.
        own = self._practice(self.a_profile)
        self._record(own, 1, "FREE")
        moved = self.scope(a, free_url)
        self.assertNotEqual(moved, free)
        self.assertEqual(self.scope(a, self.link(self.a1)), k1)
        self.assertEqual(self.scope(a, self.link(self.a2)), k2)
        self.assertEqual(self.free_read(a), (own, "FREE"))

        # A later assignment of the same part changes nothing on the free side.
        self._record(self.a2, 1, "SECOND HOMEWORK")
        self.assertEqual(self.scope(a, free_url), moved)
        self.assertEqual(self.free_read(a), (own, "FREE"))

        # Another account on the same browser has its own free rounds and reads nothing of A.
        self.assertNotEqual(self.scope(b, free_url), moved)
        self.assertEqual(self.free_read(b), (None, None))

    def test_old_records_count_by_their_source_not_by_name_or_day(self):
        """Legacy rows carry no source. A row the student's own account created is their free
        practice (as production made them); a row a teacher created is an assignment, even
        with the same name, part and day. Earlier days count for free rounds as well."""
        a = self.client(self.a)
        free_url = f"/listening/jijing/{PART}"
        start = self.scope(a, free_url)
        yesterday = (beijing_today() - timedelta(days=1)).isoformat()
        legacy_assignment = self._practice(self.a_profile, role=None, creator=self.teacher)
        self._record(legacy_assignment, 1, "LEGACY HOMEWORK", day=yesterday)
        self.assertEqual(self.scope(a, free_url), start)
        self.assertEqual(self.free_read(a), (None, None))
        legacy_free = self._practice(self.a_profile, role=None)
        self._record(legacy_free, 2, "LEGACY FREE", day=yesterday)
        after = self.scope(a, free_url)
        self.assertNotEqual(after, start)
        self.assertEqual(self.free_read(a), (legacy_free, "LEGACY FREE"))
        # A row with no source and no creator is unknown: neither counted nor read.
        unknown = self._practice(self.a_profile, role=None, creator=0)
        with self.app.app_context():
            db.session.get(Task, unknown).created_by = None
            db.session.commit()
        self._record(unknown, 5, "UNKNOWN")
        self.assertEqual(self.scope(a, free_url), after)
        self.assertEqual(self.free_read(a), (legacy_free, "LEGACY FREE"))

    def post(self, client, answer, round_id, task_id=None):
        body = {"answers": {"1": answer}, "round_id": round_id, "duration_seconds": 5}
        if task_id:
            with self.app.app_context():
                body.update(
                    task_id=task_id, token=db.session.get(Task, task_id).listening_access_token
                )
        return client.post(f"/api/listening/jijing/{PART}/submit", json=body)

    def test_a_submission_names_the_round_that_a_reload_resumes(self):
        """W4.3-2: after a submission the page keeps answering in the next round without a
        reload; the reply names that round's draft key, the one a reload computes."""
        a = self.client(self.a)
        free_url = f"/listening/jijing/{PART}"
        first = self.scope(a, free_url)
        reply = self.post(a, "initial", first)
        self.assertEqual(reply.status_code, 200, reply.json)
        following = reply.json["next_draft_scope"]
        self.assertNotIn(following, {None, first})
        self.assertEqual(self.scope(a, free_url), following)
        # The same request again replays and names the same round; another answer under the
        # recorded round is refused and still names it, so the page can keep that answer.
        again = self.post(a, "initial", first)
        self.assertTrue(again.json.get("replayed"))
        self.assertEqual(again.json["next_draft_scope"], following)
        refused = self.post(a, "changed", first)
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.json["error"], "round_conflict")
        self.assertEqual(refused.json["next_draft_scope"], following)
        # The next round is a new attempt; its reply names the round after it.
        second = self.post(a, "followup", following)
        self.assertEqual(second.status_code, 200)
        self.assertNotIn(second.json["next_draft_scope"], {first, following, None})
        self.assertEqual(self.scope(a, free_url), second.json["next_draft_scope"])

        # A completed assignment takes no more answers: no next round, and it says read-only,
        # with or without a login (the mini program's web-view has none).
        for client, task_id in ((a, self.a1), (self.client(), self.a2)):
            key = self.scope(client, self.link(task_id))
            done = self.post(client, "homework", key, task_id)
            self.assertEqual(done.status_code, 200, done.json)
            self.assertIsNone(done.json["next_draft_scope"])
            self.assertTrue(done.json["task"]["read_only"])
            self.assertEqual(done.json["task"]["id"], task_id)
        # Assignments never moved the free round.
        self.assertEqual(self.scope(a, free_url), second.json["next_draft_scope"])

    def test_shared_or_unconfirmed_pages_keep_no_draft(self):
        # A web-view without cookies holds a checked task link: the draft is the task's.
        link = self.scope(self.client(), self.link(self.a1))
        self.assertIsNotNone(link)
        self.assertNotEqual(link, self.scope(self.client(), self.link(self.b1)))
        # Staff looking at material, and a classroom room, are shared screens.
        self.assertIsNone(self.scope(self.client(self.teacher), f"/listening/jijing/{PART}"))
        self.assertNotEqual(self.client(self.teacher).get(self.link(self.a1)).status_code, 200)
        with patch("services.practice_materials.room_active", return_value=True):
            self.assertIsNone(self.scope(self.client(), f"/listening/jijing/{PART}"))
        # A task number without a confirmed task (not B's, wrong part, unknown) keeps nothing.
        a = self.client(self.a)
        for url in (
            f"/listening/jijing/{PART}?task_id=999999999",
            f"/listening/jijing/{PART}?task_id=not-a-number",
        ):
            page = a.get(url)
            if page.status_code == 200:
                self.assertEqual(SCOPE.search(page.get_data(as_text=True)).group(1), "null")
        self.assertNotEqual(a.get(self.link(self.b1)).status_code, 200)

    def notice(self, client, url):
        page = client.get(url)
        self.assertEqual(page.status_code, 200, url)
        text = page.get_data(as_text=True)
        notice = json.loads(NOTICE.search(text).group(1))
        status = STATUS.search(text).group(1)
        if notice:
            # W4.2-6: the status chip shows the notice from the first paint, never a save.
            self.assertEqual(status, notice)
            self.assertIn("退出后本页答案不会保留", text)
            self.assertNotIn("退出并保存", text)
        else:
            self.assertNotRegex(status, "已保存")
        return notice, SCOPE.search(text).group(1) != "null"

    def test_pages_without_a_draft_say_so_and_pages_with_one_do_not(self):
        free = f"/listening/jijing/{PART}"
        with patch("services.practice_materials.room_active", return_value=True):
            self.assertEqual(self.notice(self.client(), free), ("课堂模式不保存进度", False))
        staff_notice, staff_draft = self.notice(self.client(self.teacher), free)
        self.assertRegex(staff_notice, "不保存")
        self.assertFalse(staff_draft)
        self.assertEqual(self.notice(self.client(self.a), free), (None, True))
        # A checked task link keeps its draft even without a login cookie.
        self.assertEqual(self.notice(self.client(), self.link(self.a1)), (None, True))
        page = self.client(self.a).get(f"/listening/jijing/{PART}?task_id=999999999")
        if page.status_code == 200:
            self.assertRegex(
                json.loads(NOTICE.search(page.get_data(as_text=True)).group(1)), "不保存"
            )

    def test_a_changed_material_does_not_restore_an_old_draft(self):
        from flask_login import login_user

        from services import jijing_draft

        with self.app.test_request_context(f"/listening/jijing/{PART}"):
            login_user(db.session.get(User, self.a))
            before = jijing_draft.scope(PART, b'{"version": 1}')
            self.assertEqual(before, jijing_draft.scope(PART, b'{"version": 1}'))
            self.assertNotEqual(before, jijing_draft.scope(PART, b'{"version": 2}'))

    def test_page_restores_only_after_the_task_check_and_leaves_old_drafts_alone(self):
        script = TEMPLATE.read_text(encoding="utf-8")
        self.assertFalse("listening_student" in script, "no draft key from a name field")
        # W4.2-5: drafts saved under the old name-field keys prove no owner. The page must
        # neither restore nor remove them (tests/test_jijing_page_drafts.js runs the page).
        self.assertNotIn("listening_jijing_answers_", script)
        self.assertNotIn("localStorage.key(", script)
        self.assertNotIn("localStorage.clear(", script)
        init = script[script.index("practiceShellController = PracticeShell.init(") :]
        self.assertNotIn("restoreJijingDraft()", init.split("loadExistingJijingSubmission();")[0])
        loader = script[script.index("async function loadExistingJijingSubmission()") :]
        loader = loader[: loader.index("\nfunction ")]
        restore = loader.index("restoreJijingDraft()")
        self.assertLess(loader.index("taskConfirmed = true"), restore)
        self.assertLess(loader.index("applyTaskDateGate(data.task)"), restore)
        persist = script[script.index("function persistJijingDraft()") :]
        persist = persist[: persist.index("\n}\n")]
        for guard in ("jijingDraftKey", "taskConfirmed", "taskReadOnly"):
            self.assertIn(guard, persist)


if __name__ == "__main__":
    unittest.main()
