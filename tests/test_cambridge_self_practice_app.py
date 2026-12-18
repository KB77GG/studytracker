"""Cambridge free practice keeps its own record; private-config runner only.

W4.3-5: a free Cambridge submission (listening whole test or section, reading whole test or
passage; no task link) reused the student's newest same-day task of that paper and scope,
whoever created it. Practising from the library on the day a teacher assigned the same
paper therefore completed the assignment: status, score, timing, plan item and attempt
count all changed, and the student's later submission through the assignment link was
refused as a stale round. The rule is now: only a submission through a valid assignment
link counts for that assignment; free practice always writes to the student's own record.
"""

import json
import secrets
import sys
import unittest
import uuid
from unittest.mock import patch

from models import (
    ListeningTestSubmission,
    PlanItem,
    PracticeRound,
    PracticeSubmissionAttempt,
    ReadingTestSubmission,
    ScoreRecord,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    db,
)
from services.task_date_gate import beijing_today

PAPERS = {"listening": "ielts10_test1", "reading": "ielts10_test1_reading"}
SCOPES = [(kind, scope) for kind in ("listening", "reading") for scope in (None, 2)]


def field(kind):
    return "section" if kind == "listening" else "passage"


class CambridgeSelfPracticeTest(unittest.TestCase):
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
            profile = StudentProfile(full_name=f"剑桥自主合成学生{suffix}", user_id=student.id)
            peer = StudentProfile(full_name=f"剑桥同班合成学生{suffix}", user_id=other.id)
            db.session.add_all([profile, peer])
            db.session.flush()
            self.teacher, self.student, self.other = teacher.id, student.id, other.id
            self.profile, self.peer, self.name = profile.id, peer.id, profile.full_name
            self.profiles = [profile.id, peer.id]
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _user(self, name, role, suffix):
        user = User(
            username=f"cam_self_{name}_{suffix}",
            password_hash="synthetic-unused",
            role=role,
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        return user

    def assignment(self, kind, scope, *, status="pending", submitted=None, plan=False, role=None):
        """A teacher's Cambridge task for today; ``role=None`` as every assignment carries it."""
        with self.app.test_request_context("/"):
            token = secrets.token_urlsafe(16)
            if kind == "listening":
                fields = dict(
                    category="雅思-听力-整套",
                    listening_resource_type="cambridge_test",
                    listening_exercise_id=PAPERS[kind],
                    listening_access_token=token,
                    question_ids=(
                        json.dumps({"listening_section_number": scope}) if scope else None
                    ),
                )
            else:
                fields = dict(
                    category="雅思-阅读-整套",
                    reading_test_id=PAPERS[kind],
                    reading_passage_number=scope,
                    reading_access_token=token,
                    grading_mode="reading_test",
                )
            task = Task(
                student_name=self.name,
                detail="synthetic assignment",
                date=beijing_today().isoformat(),
                status=status,
                homework_role=role,
                planned_minutes=30,
                actual_seconds=120,
                practice_student_id=self.profile,
                created_by=self.teacher,
                **fields,
            )
            db.session.add(task)
            db.session.flush()
            self.task_ids.append(task.id)
            if submitted is not None:
                task.accuracy, task.completion_rate, task.student_submitted = 50.0, 100.0, True
                model = ListeningTestSubmission if kind == "listening" else ReadingTestSubmission
                db.session.add(
                    model(
                        task_id=task.id,
                        student_name=self.name,
                        test_id=PAPERS[kind],
                        attempt_count=1,
                        answers_json=json.dumps(submitted),
                        results_json="[]",
                        correct_count=1,
                        total_count=2,
                        accuracy=50.0,
                    )
                )
            if plan:
                self.module._sync_plan_item_from_task(task)
            db.session.commit()
            return task.id

    def snapshot(self, task_id):
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            item = db.session.get(PlanItem, task.plan_item_id) if task.plan_item_id else None
            model = ReadingTestSubmission if task.reading_test_id else ListeningTestSubmission
            rows = model.query.filter_by(task_id=task_id).all()
            return {
                "task": [
                    task.status,
                    task.accuracy,
                    task.completion_rate,
                    task.actual_seconds,
                    task.started_at,
                    task.submitted_at,
                    task.student_submitted,
                    task.student_note,
                    task.plan_item_id,
                    task.homework_role,
                    task.created_by,
                    task.practice_student_id,
                ],
                "plan": (
                    [item.student_status, item.submitted_at, item.actual_seconds] if item else None
                ),
                "submissions": [
                    (row.attempt_count, row.answers_json, row.accuracy, row.submitted_at)
                    for row in rows
                ],
                "attempts": PracticeSubmissionAttempt.query.filter_by(task_id=task_id).count(),
            }

    def own_tasks(self, profile=None):
        with self.app.app_context():
            rows = Task.query.filter(
                Task.practice_student_id == (profile or self.profile),
                Task.id.notin_(self.task_ids),
            )
            return [(t.id, t.homework_role, t.created_by) for t in rows.order_by(Task.id)]

    def _cleanup(self):
        with self.app.app_context():
            ids = [
                task.id
                for task in Task.query.filter(Task.practice_student_id.in_(self.profiles)).all()
            ] + self.task_ids
            items = [
                task.plan_item
                for task in Task.query.filter(Task.id.in_(ids)).all()
                if task.plan_item
            ]
            plans = {item.plan_id for item in items}
            PracticeRound.query.filter(PracticeRound.student_id.in_(self.profiles)).delete()
            PracticeSubmissionAttempt.query.filter(
                PracticeSubmissionAttempt.task_id.in_(ids)
            ).delete()
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            ReadingTestSubmission.query.filter(ReadingTestSubmission.task_id.in_(ids)).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
            PlanItem.query.filter(PlanItem.id.in_([item.id for item in items])).delete()
            StudyPlan.query.filter(StudyPlan.id.in_(plans)).delete()
            ScoreRecord.query.filter(ScoreRecord.student_id.in_(self.profiles)).delete()
            StudentProfile.query.filter(StudentProfile.id.in_(self.profiles)).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    def client(self, user=None):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(user or self.student)
            session["_fresh"] = True
        return client

    def post(
        self,
        client,
        kind,
        scope,
        answer,
        *,
        round_id=None,
        task_id=None,
        legacy=False,
        redo_of=None,
    ):
        body = {"answers": {"1": answer}, "duration_seconds": 31}
        if redo_of:
            # The page's own "redo" after a result: it names the attempt it starts from.
            body.update(redo=True, base_task_id=redo_of[0], base_attempt=redo_of[1])
        if not legacy:
            body["round_id"] = round_id or secrets.token_hex(12)
        if scope:
            body[field(kind) + "_number"] = scope
        if task_id:
            with self.app.app_context():
                task = db.session.get(Task, task_id)
                body["task_id"] = task_id
                body["token"] = task.listening_access_token or task.reading_access_token
        reply = client.post(f"/api/{kind}/test/{PAPERS[kind]}/submit", json=body)
        return reply.status_code, reply.get_json(silent=True) or {}, body

    def submit(self, client, kind, scope, answer, **options):
        status, data, body = self.post(client, kind, scope, answer, **options)
        self.assertEqual(status, 200, (kind, scope, data.get("error")))
        self.assertTrue(data.get("synced"), (kind, scope))
        return data["task"]["id"], data.get("attempt_id"), body

    def free_read(self, client, kind, scope):
        query = {field(kind): scope} if scope else {}
        reply = client.get(f"/api/{kind}/test/{PAPERS[kind]}/submission", query_string=query)
        self.assertEqual(reply.status_code, 200)
        data = reply.get_json()
        return (data.get("task") or {}).get("id"), (data.get("submission") or {}).get("answers")

    def test_free_practice_never_completes_a_same_day_assignment(self):
        for kind, scope in SCOPES:
            with self.subTest(kind=kind, scope=scope):
                assigned = self.assignment(kind, scope, plan=True)
                before = self.snapshot(assigned)
                self.assertIsNotNone(before["plan"], "the assignment has a linked plan item")
                client = self.client()
                own, attempt, body = self.submit(client, kind, scope, "FREE")
                self.assertNotEqual(own, assigned)
                self.assertEqual(self.snapshot(assigned), before, "the assignment must not change")
                with self.app.app_context():
                    task = db.session.get(Task, own)
                    self.assertEqual(task.homework_role, "self")
                    self.assertEqual(task.practice_student_id, self.profile)
                    self.assertEqual(task.created_by, self.student)
                    self.assertEqual(task.status, "done")
                    attempts = PracticeSubmissionAttempt.query.filter_by(task_id=own).all()
                    self.assertEqual([row.scope_number for row in attempts], [scope])

                # The same request again (a lost reply, a double click) is one attempt only.
                again = client.post(f"/api/{kind}/test/{PAPERS[kind]}/submit", json=body)
                self.assertEqual(again.status_code, 200)
                self.assertTrue(again.json.get("replayed"))
                self.assertEqual(again.json["attempt_id"], attempt)
                self.assertEqual(again.json["task"]["id"], own)
                self.assertEqual(self.snapshot(assigned), before)
                with self.app.app_context():
                    self.assertEqual(
                        PracticeSubmissionAttempt.query.filter_by(task_id=own).count(), 1
                    )

                # Free read-back shows the student's own record, never the assignment's.
                self.assertEqual(self.free_read(client, kind, scope), (own, {"1": "FREE"}))

                # Afterwards the assignment link completes the assignment normally.
                linked, _, _ = self.submit(client, kind, scope, "ASSIGNED", task_id=assigned)
                self.assertEqual(linked, assigned)
                state = self.snapshot(assigned)
                self.assertEqual(state["task"][0], "done")
                self.assertEqual(state["attempts"], 1)
                self.assertEqual(state["submissions"][0][0], 1)
                self.assertEqual(self.free_read(client, kind, scope), (own, {"1": "FREE"}))

    def test_several_or_submitted_assignments_of_the_day_stay_as_they_are(self):
        for kind, scope in SCOPES:
            with self.subTest(kind=kind, scope=scope):
                pending = [self.assignment(kind, scope), self.assignment(kind, scope)]
                done = self.assignment(kind, scope, status="done", submitted={"1": "TEACHER"})
                before = {task_id: self.snapshot(task_id) for task_id in pending + [done]}
                client = self.client()
                first, _, _ = self.submit(client, kind, scope, "ONE")
                # A redo the same day, as the page sends it, then an old client.
                second, _, _ = self.submit(client, kind, scope, "TWO", redo_of=(first, 1))
                old_client, _, _ = self.submit(client, kind, scope, "OLD", legacy=True)
                for task_id, state in before.items():
                    self.assertEqual(self.snapshot(task_id), state)
                self.assertEqual({first, second, old_client}, {first})
                self.assertNotIn(first, before)
                with self.app.app_context():
                    self.assertEqual(
                        PracticeSubmissionAttempt.query.filter_by(task_id=first).count(), 3
                    )

    def test_a_round_already_claimed_by_an_assignment_replays_and_new_rounds_stay_free(self):
        """Before W4.3 a free round could end on an assignment. Its retry still replays the
        recorded receipt (no second attempt, no change); a new round goes to free practice.
        Stored rows are left exactly as they are."""
        kind, scope = "listening", 2
        assigned = self.assignment(kind, scope)
        client = self.client()

        def old_rule(*args, **kwargs):
            return db.session.get(Task, assigned)

        with patch.object(self.module, "_upsert_listening_self_task", old_rule):
            claimed, attempt, body = self.submit(client, kind, scope, "OLD RULE")
        self.assertEqual(claimed, assigned)
        before = self.snapshot(assigned)

        again = client.post(f"/api/{kind}/test/{PAPERS[kind]}/submit", json=body)
        self.assertEqual(again.status_code, 200)
        self.assertTrue(again.json.get("replayed"))
        self.assertEqual(again.json["attempt_id"], attempt)
        self.assertEqual(self.snapshot(assigned), before)
        self.assertEqual(self.own_tasks(), [])

        own, _, _ = self.submit(client, kind, scope, "NEW ROUND")
        self.assertNotEqual(own, assigned)
        self.assertEqual(self.snapshot(assigned), before)
        self.assertEqual(self.own_tasks(), [(own, "self", self.student)])

    def test_old_rows_count_by_their_source_not_by_name_or_day(self):
        """Rows from before the self mark: the student's own account created their free
        practice; a row a teacher created, or one with no creator, is never reused."""
        kind, scope = "reading", None
        with self.app.app_context():
            fields = dict(
                student_name=self.name,
                category="雅思-阅读-整套",
                detail="synthetic legacy row",
                date=beijing_today().isoformat(),
                status="progress",
                reading_test_id=PAPERS[kind],
                reading_access_token=secrets.token_urlsafe(16),
                practice_student_id=self.profile,
            )
            unknown = Task(created_by=None, **fields)
            teacher = Task(created_by=self.teacher, **fields)
            db.session.add_all([unknown, teacher])
            db.session.commit()
            self.task_ids += [unknown.id, teacher.id]
            legacy = [unknown.id, teacher.id]
        before = {task_id: self.snapshot(task_id) for task_id in legacy}
        client = self.client()
        own, _, _ = self.submit(client, kind, scope, "FREE")
        self.assertNotIn(own, legacy)
        for task_id, state in before.items():
            self.assertEqual(self.snapshot(task_id), state)

        # A legacy free-practice row (created by the student's own account) is still reused.
        with self.app.app_context():
            db.session.get(Task, own).homework_role = None
            db.session.commit()
        again, _, _ = self.submit(client, kind, scope, "FREE AGAIN", redo_of=(own, 1))
        self.assertEqual(again, own)
        self.assertEqual(self.free_read(client, kind, scope), (own, {"1": "FREE AGAIN"}))

    def test_free_records_are_each_students_own(self):
        kind, scope = "listening", None
        own, _, _ = self.submit(self.client(), kind, scope, "MINE")
        peer = self.client(self.other)
        self.assertEqual(self.free_read(peer, kind, scope), (None, None))
        theirs, _, _ = self.submit(peer, kind, scope, "THEIRS")
        self.assertNotEqual(theirs, own)
        self.assertEqual(self.own_tasks(self.peer), [(theirs, "self", self.other)])
        self.assertEqual(self.free_read(self.client(), kind, scope), (own, {"1": "MINE"}))

    def test_assignment_and_partial_practice_do_not_mark_whole_free_paper(self):
        client = self.client()

        def marked(kind):
            with self.app.app_context():
                profile = db.session.get(StudentProfile, self.profile)
                statuses = getattr(self.module, f"_{kind}_practice_status_map")(profile)
                done = PAPERS[kind] in statuses
            with patch.dict(self.app.config, PRACTICE_DESK_ENABLED=False):
                html = client.get(f"/{kind}/tests")
            self.assertEqual(html.status_code, 200)
            head, card, _ = html.text.partition(f'data-test-id="{PAPERS[kind]}"')
            self.assertTrue(card)
            self.assertEqual("is-done" in head.rsplit("<", 1)[-1], done)
            return done

        for kind in PAPERS:
            assigned = self.assignment(kind, 2)
            self.submit(client, kind, 2, "homework", task_id=assigned)
            with self.subTest(kind=kind, source="assigned"):
                self.assertFalse(marked(kind))
            self.submit(client, kind, 2, "part")
            with self.subTest(kind=kind, source="part"):
                self.assertFalse(marked(kind))
            self.submit(client, kind, None, "whole")
            self.assertTrue(marked(kind))


if __name__ == "__main__":
    unittest.main()
