"""W6 D1-0 C1: the published teacher / parent mini program contract for unanswered questions.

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

Main's contract, the oracle here (main's own code: wrong = total - correct in marks; every
result row that is not correct, unanswered and partly scored included, is a wrong detail, in
question order, whose student_answer is the raw answer or 未作答 when it is empty), is computed
from the answer key and the submitted answers, not from the code under test. Main's actual
output for the original six cases is compared value by value in d0/compat_baseline.py.

New fields (additive; the teacher web page reads them, the published mini program does not):
``blank_count`` / ``answered_wrong_count`` per attempt and ``is_blank`` / ``order`` per wrong
detail, plus ``blank_details``. "Blank" is decided from the raw submitted answer only (empty or
whitespace, and no mark awarded), never from the display text: a student who types 未作答
answered, and an answer of spaces did not.

Every case submits through the published mini program's own path (Bearer, task_id + token, no
round id) and is checked on all endpoints at once, with the W5 pilot flags off and on (the
student on the W5 list): the count, the question numbers and the detail rows together.

Synthetic users only; run through docs/reviews/practice-web-batch1-20261126/run_tests.py.
"""

from __future__ import annotations

import sys
import unittest
import uuid
from unittest.mock import patch

READING = "ielts10_test1_reading"
LISTENING = "ielts10_test1"
# Main's static papers: reading passage 2 = Q14-26 (question ids 1276-1288), listening
# section 2 = Q11-20 (ids 1081-1090; Q11-12 one "choose two" row worth 2 marks, graded per
# letter: one right letter scores 1/2, more than two letters score 0). The published pages
# key answers by question id.
R_KEY = {14: "viii", 15: "iii", 16: "xi", 17: "i", 18: "v", 19: "x", 20: "ii", 21: "iv",
         22: "T", 23: "F", 24: "NG", 25: "NG", 26: "F"}  # fmt: skip
R_WRONG = {14: "i", 15: "i", 16: "i", 17: "ii", 18: "i", 19: "i", 20: "i", 21: "i",
           22: "F", 23: "T", 24: "T", 25: "F", 26: "T"}  # fmt: skip
L_KEY = {(11, 12): "A,C", (13,): "health problems", (14,): "safety rules", (15,): "plan",
         (16,): "joining", (17,): "free entry", (18,): "peak", (19,): "guests",
         (20,): "photo card / photo cards"}  # fmt: skip
PLACEHOLDER = "未作答"  # main's display text for an empty answer, never a test for "blank"


def rid(number):
    return str(1262 + number)


def lid(number):
    return str(1070 + number)


R_MIXED = {
    **{n: R_KEY[n] for n in (14, 15, 16, 17, 18)},
    **{n: R_WRONG[n] for n in (19, 20, 21, 22)},
    23: "",
}
L_MIXED = {13: "health problems", 14: "safety rules", 15: "plan", 16: "x", 17: "y"}
# Codex D0.1 edge 1: an answer of spaces is blank (counted and listed as blank alike).
R_SPACES = {
    **{n: R_KEY[n] for n in (14, 15, 16, 17, 18)},
    19: "   ",
    20: "\t",
    21: " \n ",
    22: R_WRONG[22],
}
# Codex D0.1 edge 2: a typed 未作答 is an answered, wrong answer; only the empty one is blank.
R_TYPED_PLACEHOLDER = {14: R_KEY[14], 15: PLACEHOLDER, 16: f"  {PLACEHOLDER} ", 17: ""}
# Choose-two partial credit: one right letter (1/2), right + wrong (1/2), three letters (0/2).
L_PARTIAL = {11: "A", 13: "health problems", 14: "x", 15: " "}
L_PARTIAL_REDO = [
    {11: "A", 12: "B", 13: "  "},
    {11: "A", 12: "C", 13: "health problems", 14: PLACEHOLDER},
]
L_OVER_LIMIT = {11: "A,B,C", 16: "joining"}

# case -> (kind, list of submitted answer maps keyed by question number)
CASES = {
    "all_blank": ("reading", [{}]),
    "mixed": ("reading", [R_MIXED]),
    "all_correct": ("reading", [dict(R_KEY)]),
    "all_wrong": ("reading", [dict(R_WRONG)]),
    "redo": ("reading", [{}, R_MIXED]),
    "listening_mixed": ("listening", [L_MIXED]),
    "spaces_are_blank": ("reading", [R_SPACES]),
    "typed_placeholder_is_answered": ("reading", [R_TYPED_PLACEHOLDER]),
    "listening_partial": ("listening", [L_PARTIAL]),
    "listening_partial_redo": ("listening", L_PARTIAL_REDO),
    "listening_over_limit": ("listening", [L_OVER_LIMIT]),
}
W5_STATES = ("w5_off", "w5_on")


def _letters(value):
    parts = [p.strip().upper() for p in str(value or "").replace("/", ",").split(",") if p.strip()]
    return list(dict.fromkeys(parts))


def _is_blank_value(value):
    return not str(value or "").strip()


def legacy_rows(kind, answers):
    """Main's rows for one attempt, in question order: dicts with numbers, label, value (raw),
    key, marks, awarded and state in correct / wrong / blank."""
    rows = []
    if kind == "reading":
        for number, key in R_KEY.items():
            value = answers.get(number, "")
            awarded = 1 if value == key else 0
            rows.append(
                dict(
                    numbers=(number,),
                    label=f"Q{number}",
                    value=value,
                    key=key,
                    marks=1,
                    awarded=awarded,
                )
            )
    else:
        for numbers, key in L_KEY.items():
            if len(numbers) > 1:  # services/ielts_practice_scoring._answer_for_unit (checkbox-set)
                given = [
                    str(answers.get(n, "")).strip()
                    for n in numbers
                    if str(answers.get(n, "")).strip()
                ]
                value = ",".join(given) if given else str(answers.get(numbers[0], ""))
                letters = _letters(value)
                over = len(letters) > len(numbers)
                awarded = 0 if over else min(len(numbers), len(set(letters) & set(_letters(key))))
            else:
                value = answers.get(numbers[0], "")
                alternatives = [part.strip().lower() for part in key.split("/")]
                awarded = 1 if value.strip().lower() in alternatives else 0
            label = "、".join(f"Q{n}" for n in numbers)
            rows.append(
                dict(
                    numbers=numbers,
                    label=label,
                    value=value,
                    key=key,
                    marks=len(numbers),
                    awarded=awarded,
                )
            )
    for row in rows:
        if row["awarded"] == row["marks"]:
            row["state"] = "correct"
        elif row["awarded"] == 0 and _is_blank_value(row["value"]):
            row["state"] = "blank"
        else:
            row["state"] = "wrong"  # answered: wrong, partly right or over the selection limit
        row["shown_answer"] = row["value"] if row["value"] not in (None, "") else PLACEHOLDER
    return rows


def attempt_oracle(kind, answers):
    rows = legacy_rows(kind, answers)
    not_correct = [r for r in rows if r["state"] != "correct"]
    total = sum(r["marks"] for r in rows)
    correct = sum(r["awarded"] for r in rows)
    blank = sum(r["marks"] for r in rows if r["state"] == "blank")
    return {
        "rows": rows,
        "not_correct": not_correct,
        "total": total,
        "correct": correct,
        "wrong": total - correct,  # main: marks not awarded, blanks and partial marks included
        "blank": blank,
        "answered_wrong": total - correct - blank,
        "numbers": sorted(n for r in not_correct for n in r["numbers"]),
        "details": [
            (r["label"], r["shown_answer"], r["key"], r["awarded"], r["marks"]) for r in not_correct
        ],
    }


def expected(case):
    """Main's observation for the published mini program (the legacy contract)."""
    kind, rounds = CASES[case]
    attempts = [attempt_oracle(kind, answers) for answers in rounds]
    first, latest = attempts[0], attempts[-1]
    return {
        "teacher_result": (
            latest["correct"], latest["total"], latest["wrong"], latest["numbers"], latest["details"], len(attempts),
        ),
        # teacher result detail: one legacy practice_result per retained attempt
        "teacher_history_attempts": [(n, a["wrong"], a["details"]) for n, a in enumerate(attempts, 1)],
        "teacher_list": (latest["correct"], latest["total"], latest["wrong"], latest["numbers"]),
        "teacher_attempt_summaries": (first["wrong"], latest["wrong"]),
        "teacher_list_summaries": (first["wrong"], latest["wrong"]),
        "parent_summary": (latest["correct"], latest["wrong"]),
        "parent_attempts": [
            (n, a["correct"], a["total"], a["wrong"], a["details"]) for n, a in enumerate(attempts, 1)
        ],
        "parent_first_latest": (first["wrong"], latest["wrong"]),
    }  # fmt: skip


def expected_new_fields(case):
    """Per attempt: the additive fields every view must carry (from the raw answers)."""
    kind, rounds = CASES[case]
    out = []
    for answers in rounds:
        a = attempt_oracle(kind, answers)
        out.append(
            {
                "wrong_count": a["wrong"],
                "blank_count": a["blank"],
                "answered_wrong_count": a["answered_wrong"],
                "details": [
                    (r["label"], r["state"] == "blank", i) for i, r in enumerate(a["not_correct"])
                ],
                "blank_labels": [r["label"] for r in a["not_correct"] if r["state"] == "blank"],
            }
        )
    return out


def w5_config(state, student_user_id):
    if state == "w5_off":
        return {
            "PRACTICE_DESK_ENABLED": False,
            "PRACTICE_DESK_USER_IDS": "",
            "PRACTICE_INSTALL_ENABLED": False,
            "PRACTICE_QR_LOGIN_ENABLED": False,
        }
    return {
        "PRACTICE_DESK_ENABLED": True,
        "PRACTICE_DESK_USER_IDS": str(student_user_id),
        "PRACTICE_INSTALL_ENABLED": True,
        "PRACTICE_QR_LOGIN_ENABLED": True,
    }


class C1Fixture(unittest.TestCase):
    """Synthetic teacher, student (with profile) and linked parent; tasks created as main does."""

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
                row = User(
                    username=f"c1_{name}_{suffix}",
                    password_hash="synthetic",
                    role=role,
                    is_active=True,
                )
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
            link = ParentStudentLink(
                parent_id=parent.id, student_name=profile.full_name, is_active=True
            )
            db.session.add(link)
            db.session.flush()
            self.created += [(StudentProfile, profile.id), (ParentStudentLink, link.id)]
            self.teacher_id, self.student_id = teacher.id, student.id
            self.student_name, self.profile_id = profile.full_name, profile.id
            self.auth = {
                key: {"Authorization": "Bearer " + issue_token(row)[1]}
                for key, row in (("teacher", teacher), ("student", student), ("parent", parent))
            }
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        import models
        from models import Task, db

        # main has no PracticeRound; the same file then runs on main as the reference.
        practice_round = getattr(models, "PracticeRound", None)
        with self.app.app_context():
            # Rounds first (as tests/test_cambridge_self_practice_app.py does): SQLite reuses
            # deleted ids, and a stale round would otherwise meet the next test's attempt.
            if practice_round is not None:
                practice_round.query.filter_by(student_id=self.profile_id).delete()
            for task in Task.query.filter_by(student_name=self.student_name).all():
                db.session.delete(task)  # ORM cascade: submissions and attempt snapshots
            db.session.flush()
            for model, row_id in reversed(self.created):
                row = db.session.get(model, row_id)
                if row is not None:
                    db.session.delete(row)
            db.session.commit()

    def flags(self, state):
        return patch.dict(self.app.config, w5_config(state, self.student_id))

    def staff_client(self):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.teacher_id)
            session["_fresh"] = True
        return client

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

    def submit_case(self, case):
        """Create the task and submit every round through the published mini program path."""
        kind, rounds = CASES[case]
        task_id, token = self.legacy_task(kind)
        client = self.app.test_client()
        paper, scope, key = (
            (READING, {"passage_number": 2}, rid)
            if kind == "reading"
            else (LISTENING, {"section_number": 2}, lid)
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
        return task_id


class C1LegacyContractTest(C1Fixture):
    def get(self, path, who, **query):
        client = self.staff_client() if who == "staff" else self.app.test_client()
        headers = {} if who == "staff" else self.auth[who]
        response = client.get(
            path, headers={"Accept": "application/json", **headers}, query_string=query
        )
        self.assertEqual(
            response.status_code, 200, f"{path}: {response.get_data(as_text=True)[:300]}"
        )
        return response.get_json()

    def views(self, task_id):
        result = self.get(f"/api/miniprogram/teacher/homework/{task_id}/result", "teacher")
        listing = self.get(
            "/api/miniprogram/teacher/homework",
            "teacher",
            student_name=self.student_name,
            date=self.today,
        )
        row = next(r for r in listing["tasks"] if r["id"] == task_id)["practice_result"]
        parent = self.get(f"/api/miniprogram/parent/tasks/{task_id}", "parent")["detail"]
        staff = self.get(f"/api/staff/tasks/{task_id}/attempt-history", "staff")
        return result, row, parent, staff

    def observe(self, task_id):
        """What the published mini program reads, nothing else."""

        def rows(details):
            return [
                (
                    d["question_label"],
                    d["student_answer"],
                    d["correct_answer"],
                    d["awarded"],
                    d["marks"],
                )
                for d in details or []
            ]

        result, row, parent, _staff = self.views(task_id)
        practice = result["practice_result"]
        history = result.get("attempt_history") or {}
        overview = row.get("attempt_overview") or {}
        p_overview = parent.get("attempt_overview") or {}
        return {
            "teacher_result": (
                practice["correct_count"], practice["total_count"], practice["wrong_count"],
                practice["wrong_numbers"], rows(practice.get("wrong_details")), practice["attempt_count"],
            ),
            "teacher_history_attempts": [
                (a["attempt_number"], a["wrong_count"], rows(a.get("wrong_details"))) for a in history.get("attempts") or []
            ],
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

    def assert_published_contract(self, case, state):
        with self.flags(state):
            self.assertEqual(self.observe(self.submit_case(case)), expected(case))

    def assert_new_fields(self, case, state):
        want = expected_new_fields(case)
        with self.flags(state):
            result, row, parent, staff = self.views(self.submit_case(case))

        def first_latest(overview):  # summaries from the shared reporting service
            first, latest = overview["first_attempt"], overview["latest_attempt"]
            return (
                [first] if latest["attempt_number"] == first["attempt_number"] else [first, latest]
            )

        summaries = {
            # The detail's attempts[] are legacy practice_result rows (checked in the contract
            # test); its first / latest summaries carry the new fields.
            "teacher.attempt_history": first_latest(result["attempt_history"]),
            "teacher.list.attempt_overview": (row.get("attempt_overview") or {}).get("attempts"),
            "parent.attempt_overview": (parent.get("attempt_overview") or {}).get("attempts"),
            "staff.attempt_overview": (staff.get("attempt_overview") or {}).get("attempts"),
        }
        for view, attempts in summaries.items():
            with self.subTest(view=view):
                self.assertEqual(len(attempts or []), len(want))
                for got, exp in zip(attempts, want, strict=True):
                    counts = {
                        k: got.get(k)
                        for k in ("wrong_count", "blank_count", "answered_wrong_count")
                    }
                    self.assertEqual(counts, {k: exp[k] for k in counts})
        for view in ("parent.attempt_overview", "staff.attempt_overview"):  # the detailed views
            with self.subTest(view=view, part="details"):
                for got, exp in zip(summaries[view], want, strict=True):
                    details = got["wrong_details"]
                    self.assertEqual(
                        [(d["question_label"], d["is_blank"], d["order"]) for d in details],
                        exp["details"],
                    )
                    self.assertEqual(
                        sum(d["marks"] for d in details if d["is_blank"]),
                        got["blank_count"],
                        "count == listed blanks",
                    )
                    blanks = got["blank_details"]
                    self.assertEqual([d["question_label"] for d in blanks], exp["blank_labels"])
                    legacy_blanks = [d for d in details if d["is_blank"]]
                    for copy, legacy in zip(blanks, legacy_blanks, strict=True):
                        self.assertEqual(
                            (copy["status"], copy["status_label"]), ("blank", PLACEHOLDER)
                        )
                        self.assertEqual(
                            {k: v for k, v in copy.items() if k not in ("status", "status_label")},
                            {
                                k: v
                                for k, v in legacy.items()
                                if k not in ("status", "status_label")
                            },
                        )


def _add_tests():
    for case in CASES:
        for state in W5_STATES:

            def published(self, case=case, state=state):
                self.assert_published_contract(case, state)

            def new_fields(self, case=case, state=state):
                self.assert_new_fields(case, state)

            published.__doc__ = (
                f"{case}, {state}: count, question numbers and details exactly as main returns them"
            )
            new_fields.__doc__ = (
                f"{case}, {state}: blank / answered-wrong split from the raw answers, in every view"
            )
            setattr(C1LegacyContractTest, f"test_{case}_{state}_published_contract", published)
            setattr(C1LegacyContractTest, f"test_{case}_{state}_new_fields", new_fields)


_add_tests()


class OracleTest(unittest.TestCase):
    """The oracle reproduces main's numbers recorded by the compat run (no app needed)."""

    def test_oracle_matches_main_values(self):
        mixed = expected("mixed")
        self.assertEqual(mixed["teacher_result"][:4], (5, 13, 8, [19, 20, 21, 22, 23, 24, 25, 26]))
        listening = expected("listening_mixed")
        self.assertEqual(listening["teacher_result"][:4], (3, 10, 7, [11, 12, 16, 17, 18, 19, 20]))
        self.assertEqual(listening["teacher_result"][4][0], ("Q11、Q12", PLACEHOLDER, "A,C", 0, 2))
        self.assertEqual([a[3] for a in expected("redo")["parent_attempts"]], [13, 8])

    def test_oracle_edge_cases(self):
        spaces = expected_new_fields("spaces_are_blank")[0]
        self.assertEqual((spaces["blank_count"], spaces["answered_wrong_count"]), (7, 1))
        typed = expected_new_fields("typed_placeholder_is_answered")[0]
        self.assertEqual((typed["blank_count"], typed["answered_wrong_count"]), (10, 2))
        typed_rows = expected("typed_placeholder_is_answered")["teacher_result"][4]
        self.assertEqual(
            [r[1] for r in typed_rows[:3]], [PLACEHOLDER, f"  {PLACEHOLDER} ", PLACEHOLDER]
        )
        partial = expected_new_fields("listening_partial")[0]
        # Q11-12 "A" 1/2 + Q14 wrong = 2 answered-wrong marks; Q15 spaces + Q16-20 = 6 blank.
        self.assertEqual(
            (partial["wrong_count"], partial["blank_count"], partial["answered_wrong_count"]),
            (8, 6, 2),
        )
        redo = expected_new_fields("listening_partial_redo")
        self.assertEqual(
            [(a["blank_count"], a["answered_wrong_count"]) for a in redo], [(8, 1), (6, 1)]
        )
        over = expected_new_fields("listening_over_limit")[0]
        self.assertEqual((over["blank_count"], over["answered_wrong_count"]), (7, 2))


if __name__ == "__main__":
    unittest.main()
