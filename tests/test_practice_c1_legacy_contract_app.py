"""W6 D0.1 C1: the published teacher / parent mini program contract for unanswered questions.

The published mini program (unchanged since main 675e942) renders, for an IELTS reading or
listening assignment:

* teacher homework list (pages/teacher/homework/index.js:920-937): ``practice_result``
  correct / total / accuracy and ``wrong_numbers`` as "错题：Q.." or "全部答对";
* teacher result detail (index.js:956-975, index.wxml:188-212): the button only when
  ``practice_result.wrong_count > 0``; rows from ``practice_result.wrong_details``
  (question_label, student_answer -> 未作答, correct_answer, awarded / marks);
* parent task detail (pages/parent/task-detail/index.js:40-80, index.wxml:84): for each
  ``attempt_overview.attempts[]`` "错 N 题" from ``wrong_count`` or "全部答对" when it is 0,
  and the rows of ``wrong_details``; first / latest attempt scores; ``summary.wrong_total``.

Main's contract, the oracle here (main's own code: wrong = total - correct; every result row
that is not correct, unanswered included, is a wrong detail whose student_answer is 未作答),
is computed from the answer key and the submitted answers, not from the code under test.
Main's actual output for the same six cases is compared value by value with the candidate in
d0/compat_baseline.py (C1 matrix), which is how this oracle was confirmed.

Every case submits through the published mini program's own path (Bearer, task_id + token, no
round id) and is checked on all three endpoints at once: the count, the question numbers and
the detail rows together.

* ``test_<case>_published_contract`` asserts main's contract exactly. For the cases with an
  unanswered question it fails today because of C1 and is marked ``expectedFailure``; once C1
  is fixed it passes, the marker turns that into an "unexpected success" and the run fails
  until the marker is removed. All-correct and all-wrong cases must pass now.
* ``test_<case>_only_c1_differs`` must pass now and after the fix: the observation equals
  main's contract or, exactly, main's contract with C1 applied (blanks taken out of the
  parent / attempt-summary wrong_count and wrong_details). Any other difference fails.

Synthetic users only; run through docs/reviews/practice-web-batch1-20261126/run_tests.py.
"""

from __future__ import annotations

import sys
import unittest
import uuid

READING = "ielts10_test1_reading"
LISTENING = "ielts10_test1"
# Main's static papers: reading passage 2 = Q14-26 (question ids 1276-1288), listening
# section 2 = Q11-20 (ids 1081-1090; Q11-12 one "choose two" row worth 2 marks). The
# published pages key answers by question id.
R_KEY = {14: "viii", 15: "iii", 16: "xi", 17: "i", 18: "v", 19: "x", 20: "ii", 21: "iv",
         22: "T", 23: "F", 24: "NG", 25: "NG", 26: "F"}  # fmt: skip
R_WRONG = {14: "i", 15: "i", 16: "i", 17: "ii", 18: "i", 19: "i", 20: "i", 21: "i",
           22: "F", 23: "T", 24: "T", 25: "F", 26: "T"}  # fmt: skip
L_KEY = {(11, 12): "A,C", (13,): "health problems", (14,): "safety rules", (15,): "plan",
         (16,): "joining", (17,): "free entry", (18,): "peak", (19,): "guests",
         (20,): "photo card / photo cards"}  # fmt: skip


def rid(number):
    return str(1262 + number)


def lid(number):
    return str(1070 + number)


R_MIXED = {**{n: R_KEY[n] for n in (14, 15, 16, 17, 18)}, **{n: R_WRONG[n] for n in (19, 20, 21, 22)}, 23: ""}
L_MIXED = {13: "health problems", 14: "safety rules", 15: "plan", 16: "x", 17: "y"}
# case -> (kind, list of submitted answer maps keyed by question number)
CASES = {
    "all_blank": ("reading", [{}]),
    "mixed": ("reading", [R_MIXED]),
    "all_correct": ("reading", [dict(R_KEY)]),
    "all_wrong": ("reading", [dict(R_WRONG)]),
    "redo": ("reading", [{}, R_MIXED]),
    "listening_mixed": ("listening", [L_MIXED]),
}
C1_CASES = {"all_blank", "mixed", "redo", "listening_mixed"}  # cases with an unanswered question


def legacy_rows(kind, answers):
    """Main's rows for one attempt: (numbers, label, student_answer, correct_answer, marks,
    state) with state in correct / wrong / blank."""
    rows = []
    if kind == "reading":
        for number, key in R_KEY.items():
            value = answers.get(number, "")
            state = "blank" if not str(value).strip() else ("correct" if value == key else "wrong")
            rows.append(((number,), f"Q{number}", value or "未作答", key, 1, state))
    else:
        for numbers, key in L_KEY.items():
            value = answers.get(numbers[0], "") if len(numbers) == 1 else ""
            correct = value == key or (numbers == (20,) and value in ("photo card", "photo cards"))
            state = "blank" if not str(value).strip() else ("correct" if correct else "wrong")
            label = "、".join(f"Q{n}" for n in numbers)
            rows.append((numbers, label, value or "未作答", key, len(numbers), state))
    return rows


def expected(case, *, c1: bool):
    """Observation main returns (c1=False), or exactly that with C1 applied (c1=True)."""
    kind, rounds = CASES[case]
    attempts = []
    for answers in rounds:
        rows = legacy_rows(kind, answers)
        total = sum(r[4] for r in rows)
        correct = sum(r[4] for r in rows if r[5] == "correct")
        blank = sum(r[4] for r in rows if r[5] == "blank")
        not_correct = [r for r in rows if r[5] != "correct"]
        details = [(r[1], r[2], r[3], 0, r[4]) for r in not_correct]
        shown = [(r[1], r[2], r[3], 0, r[4]) for r in not_correct if not (c1 and r[5] == "blank")]
        attempts.append(
            {
                "total": total,
                "correct": correct,
                "legacy_wrong": total - correct,
                "summary_wrong": total - correct - (blank if c1 else 0),
                "numbers": sorted(n for r in not_correct for n in r[0]),
                "details": details,
                "shown_details": shown,
            }
        )
    first, latest = attempts[0], attempts[-1]
    return {
        # teacher mini program: practice_result (latest), unaffected by C1
        "teacher_result": (
            latest["correct"], latest["total"], latest["legacy_wrong"], latest["numbers"], latest["details"],
            len(attempts),
        ),
        "teacher_list": (latest["correct"], latest["total"], latest["legacy_wrong"], latest["numbers"]),
        # attempt summaries (teacher attempt_history and list attempt_overview): C1 applies
        "teacher_attempt_summaries": (first["summary_wrong"], latest["summary_wrong"]),
        "teacher_list_summaries": (first["summary_wrong"], latest["summary_wrong"]),
        # parent mini program
        "parent_summary": (latest["correct"], latest["legacy_wrong"]),
        "parent_attempts": [
            (n, a["correct"], a["total"], a["summary_wrong"], a["shown_details"])
            for n, a in enumerate(attempts, 1)
        ],
        "parent_first_latest": (first["summary_wrong"], latest["summary_wrong"]),
    }  # fmt: skip


class C1LegacyContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app

    def setUp(self):
        from api.auth_utils import issue_token
        from models import ParentStudentLink, StudentProfile, User, db
        from services.task_date_gate import beijing_today

        suffix = uuid.uuid4().hex[:10]
        self.today = beijing_today().isoformat()
        self.created = []  # (model, id), deleted in reverse order
        with self.app.app_context():

            def user(name, role):
                row = User(username=f"c1_{name}_{suffix}", password_hash="synthetic", role=role, is_active=True)
                db.session.add(row)
                db.session.flush()
                self.created.append((User, row.id))
                return row

            teacher = user("teacher", User.ROLE_TEACHER)
            student = user("student", User.ROLE_STUDENT)
            parent = user("parent", User.ROLE_PARENT)
            profile = StudentProfile(full_name=f"C1合成学生{suffix}", user_id=student.id)
            db.session.add(profile)
            db.session.flush()
            link = ParentStudentLink(parent_id=parent.id, student_name=profile.full_name, is_active=True)
            db.session.add(link)
            db.session.flush()
            self.created += [(StudentProfile, profile.id), (ParentStudentLink, link.id)]
            self.teacher_id, self.student_name, self.profile_id = teacher.id, profile.full_name, profile.id
            self.auth = {
                key: {"Authorization": "Bearer " + issue_token(row)[1]}
                for key, row in (("teacher", teacher), ("student", student), ("parent", parent))
            }
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        from models import PracticeRound, Task, db

        with self.app.app_context():
            # Rounds first (as tests/test_cambridge_self_practice_app.py does): SQLite reuses
            # deleted ids, and a stale round would otherwise meet the next test's attempt.
            PracticeRound.query.filter_by(student_id=self.profile_id).delete()
            for task in Task.query.filter_by(student_name=self.student_name).all():
                db.session.delete(task)  # ORM cascade: submissions and attempt snapshots
            db.session.flush()
            for model, row_id in reversed(self.created):
                row = db.session.get(model, row_id)
                if row is not None:
                    db.session.delete(row)
            db.session.commit()

    def legacy_task(self, kind):
        """A task exactly as main creates it (no W1+ columns set)."""
        import json
        import secrets

        from models import Task, db

        fields = (
            {
                "category": "雅思-阅读-整套",
                "reading_test_id": READING,
                "reading_passage_number": 2,
                "reading_access_token": secrets.token_urlsafe(16),
                "grading_mode": "reading_test",
            }
            if kind == "reading"
            else {
                "category": "雅思-听力-整套",
                "listening_resource_type": "cambridge_test",
                "listening_exercise_id": LISTENING,
                "listening_access_token": secrets.token_urlsafe(16),
                "question_ids": json.dumps({"listening_section_number": 2}),
            }
        )
        with self.app.app_context():
            task = Task(
                student_name=self.student_name,
                date=self.today,
                status="pending",
                created_by=self.teacher_id,
                detail="C1合成作业",
                planned_minutes=30,
                **fields,
            )
            db.session.add(task)
            db.session.commit()
            return task.id, fields.get("reading_access_token") or fields["listening_access_token"]

    def run_case(self, case):
        kind, rounds = CASES[case]
        task_id, token = self.legacy_task(kind)
        client = self.app.test_client()
        paper, scope, key = (
            (READING, {"passage_number": 2}, rid) if kind == "reading" else (LISTENING, {"section_number": 2}, lid)
        )
        for answers in rounds:
            response = client.post(
                f"/api/{kind}/test/{paper}/submit",
                headers=self.auth["student"],
                json={
                    "task_id": task_id,
                    "token": token,
                    "answers": {key(n): v for n, v in answers.items()},
                    "duration_seconds": 60,
                    **scope,
                },
            )
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:300])
        return self.observe(task_id)

    def observe(self, task_id):
        def get(path, who, **query):
            response = self.app.test_client().get(path, headers=self.auth[who], query_string=query)
            self.assertEqual(response.status_code, 200, f"{path}: {response.get_data(as_text=True)[:300]}")
            return response.get_json()

        def rows(details):
            return [
                (d["question_label"], d["student_answer"], d["correct_answer"], d["awarded"], d["marks"])
                for d in details or []
            ]

        result = get(f"/api/miniprogram/teacher/homework/{task_id}/result", "teacher")
        practice = result["practice_result"]
        history = result.get("attempt_history") or {}
        listing = get(
            "/api/miniprogram/teacher/homework", "teacher", student_name=self.student_name, date=self.today
        )
        row = next(r for r in listing["tasks"] if r["id"] == task_id)["practice_result"]
        overview = row.get("attempt_overview") or {}
        parent = get(f"/api/miniprogram/parent/tasks/{task_id}", "parent")["detail"]
        p_overview = parent.get("attempt_overview") or {}
        return {
            "teacher_result": (
                practice["correct_count"], practice["total_count"], practice["wrong_count"],
                practice["wrong_numbers"], rows(practice.get("wrong_details")), practice["attempt_count"],
            ),
            "teacher_list": (row["correct_count"], row["total_count"], row["wrong_count"], row["wrong_numbers"]),
            "teacher_attempt_summaries": (
                history["first_attempt"]["wrong_count"], history["latest_attempt"]["wrong_count"],
            ),
            "teacher_list_summaries": (
                overview["first_attempt"]["wrong_count"], overview["latest_attempt"]["wrong_count"],
            ),
            "parent_summary": (parent["summary"]["correct_total"], parent["summary"]["wrong_total"]),
            "parent_attempts": [
                (a["attempt_number"], a["correct_count"], a["total_count"], a["wrong_count"], rows(a.get("wrong_details")))
                for a in p_overview.get("attempts") or []
            ],
            "parent_first_latest": (
                p_overview["first_attempt"]["wrong_count"], p_overview["latest_attempt"]["wrong_count"],
            ),
        }  # fmt: skip

    # ------------------------------------------------------------------ assertions

    def assert_published_contract(self, case):
        self.assertEqual(self.run_case(case), expected(case, c1=False))

    def assert_only_c1_differs(self, case):
        seen = self.run_case(case)
        legacy, with_c1 = expected(case, c1=False), expected(case, c1=True)
        if seen != legacy:
            self.assertEqual(seen, with_c1, "differs from main by more than C1")
        # The fields the published teacher pages read never change, with or without C1.
        for field in ("teacher_result", "teacher_list", "parent_summary"):
            self.assertEqual(seen[field], legacy[field], field)


def _add_tests():
    for case in CASES:

        def published(self, case=case):
            self.assert_published_contract(case)

        def only_c1(self, case=case):
            self.assert_only_c1_differs(case)

        published.__doc__ = f"{case}: count, question numbers and details exactly as main returns them"
        only_c1.__doc__ = f"{case}: equal to main, or to main with exactly C1 applied, nothing else"
        if case in C1_CASES:
            published = unittest.expectedFailure(published)  # C1; remove once fixed
        setattr(C1LegacyContractTest, f"test_{case}_published_contract", published)
        setattr(C1LegacyContractTest, f"test_{case}_only_c1_differs", only_c1)


_add_tests()


class OracleTest(unittest.TestCase):
    """The oracle reproduces main's numbers recorded by the compat run (no app needed)."""

    def test_oracle_matches_main_values(self):
        mixed = expected("mixed", c1=False)
        self.assertEqual(mixed["teacher_result"][:4], (5, 13, 8, [19, 20, 21, 22, 23, 24, 25, 26]))
        self.assertEqual(expected("mixed", c1=True)["parent_attempts"][0][3], 4)
        listening = expected("listening_mixed", c1=False)
        self.assertEqual(listening["teacher_result"][:4], (3, 10, 7, [11, 12, 16, 17, 18, 19, 20]))
        self.assertEqual(listening["teacher_result"][4][0], ("Q11、Q12", "未作答", "A,C", 0, 2))
        redo = expected("redo", c1=True)
        self.assertEqual([a[3] for a in redo["parent_attempts"]], [0, 4])  # first attempt shows 全部答对
        self.assertEqual(expected("all_correct", c1=False), expected("all_correct", c1=True))
        self.assertEqual(expected("all_wrong", c1=False), expected("all_wrong", c1=True))


if __name__ == "__main__":
    unittest.main()
