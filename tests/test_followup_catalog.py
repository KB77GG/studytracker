"""Follow-up picker marks what a student already did; synthetic data, no network."""

import json
from datetime import datetime

from models import MockExam, MockExamSession, Task, db
from services import followup_catalog as catalog
from services import task_planner as planner
from tests.task_progress_support import NOW
from tests.test_followup import DAY, FollowupFixture
from tests.test_followup_assign import YESTERDAY

LISTENING = "ielts18_test1"


class CatalogTest(FollowupFixture):
    def setUp(self):
        super().setUp()
        static = self.root / "static"
        sections = []
        for section in range(1, 5):
            audio = f"{LISTENING}_s{section}.mp3"
            (static / "listening" / audio).write_bytes(b"synthetic-audio")
            questions = [
                {
                    "id": f"q{n}",
                    "number": n,
                    "title": "The name is ____.",
                    "answer": "Alex",
                    "start": 0,
                }
                for n in range((section - 1) * 10 + 1, section * 10 + 1)
            ]
            sections.append(
                {
                    "section": section,
                    "audio": audio,
                    "groups": [
                        {
                            "group_id": f"s{section}",
                            "type": 4,
                            "desc": "Complete the sentences.",
                            "questions": questions,
                        }
                    ],
                }
            )
        (static / "listening_tests" / f"{LISTENING}.json").write_text(
            json.dumps({"id": LISTENING, "title": "Cambridge 18 Test 1", "sections": sections}),
            encoding="utf-8",
        )

    def page(self, kind, profile=None, **data):
        body = dict(data, student_id=(profile or self.alpha).id, kind=kind)
        return catalog.page(body, self.staff_id, now=NOW)

    def row(self, data, item_id):
        return next(row for row in data["items"] if str(row["id"]) == str(item_id))

    def test_assigned_passage_is_marked_for_that_student_only(self):
        self.task(self.alpha, YESTERDAY, "completed", test=2, passage=1)
        self.task(self.alpha, YESTERDAY, "pending", test=2, passage=2).cancelled_at = datetime(
            2026, 11, 30
        )
        db.session.commit()
        data = self.page("reading_passage")
        done = self.row(data, "ielts18_test2_reading:1")
        self.assertTrue(done["done_full"])
        self.assertEqual(len(done["done"]), 1)
        self.assertTrue(done["done"][0].startswith("11-30 布置过 · "), done["done"])
        self.assertEqual(self.row(data, "ielts18_test2_reading:2")["done"], [], "cancelled")
        self.assertEqual(self.row(data, "ielts18_test2_reading:3")["done"], [])
        other = self.page("reading_passage", profile=self.beta)
        self.assertEqual(self.row(other, "ielts18_test2_reading:1")["done"], [])

    def test_hide_done_drops_fully_done_rows_and_counts_them(self):
        self.task(self.alpha, YESTERDAY, "pending", test=2, passage=1)
        shown = self.page("reading_passage")
        hidden = self.page("reading_passage", hide_done=True)
        self.assertEqual((shown["total"], shown["hidden"]), (8, 0))
        self.assertEqual((hidden["total"], hidden["hidden"]), (7, 1))
        self.assertNotIn("ielts18_test2_reading:1", [row["id"] for row in hidden["items"]])
        narrow = self.page("reading_passage", hide_done=True, query="test2", limit=1)
        self.assertEqual((narrow["total"], narrow["hidden"], len(narrow["items"])), (2, 1, 1))

    def test_mock_exam_sections_mark_every_passage_of_that_test(self):
        exam = MockExam(
            name="十二月模考",
            listening_test_id=LISTENING,
            reading_test_id="ielts18_test3_reading",
            pincode="0000",
        )
        db.session.add(exam)
        db.session.flush()
        db.session.add(
            MockExamSession(
                exam_id=exam.id,
                student_name=self.alpha.full_name,
                student_profile_id=self.alpha.id,
                access_token="synthetic-token",
                reading_submitted_at=datetime(2026, 11, 20, 17, 0),  # UTC -> 11-21 Beijing
            )
        )
        db.session.commit()
        data = self.page("reading_passage")
        for passage in (1, 2, 3):
            row = self.row(data, f"ielts18_test3_reading:{passage}")
            self.assertEqual(row["done"], ["11-21 模考做过（十二月模考）"])
            self.assertTrue(row["done_full"])
        listening = self.page("listening_test")
        self.assertEqual(self.row(listening, f"{LISTENING}:all")["done"], [], "not submitted")

    def test_question_type_practice_is_partial_and_never_hidden(self):
        task = self.task(self.alpha, YESTERDAY, "completed", test=2, passage=3)
        task.grading_mode = "question_type_practice"
        task.question_ids = json.dumps(
            {
                "subject": "reading",
                "group_refs": [
                    {
                        "test_id": "ielts18_test2_reading",
                        "unit_number": 3,
                        "question_group_id": "g3",
                    }
                ],
            }
        )
        db.session.commit()
        row = self.row(self.page("reading_passage", hide_done=True), "ielts18_test2_reading:3")
        self.assertEqual(row["done"], ["11-30 题型练习做过其中部分题"])
        self.assertFalse(row["done_full"])

    def test_listening_section_marks_section_and_whole_test_without_piling_up(self):
        self.assign(
            self.alpha,
            "listening_test",
            {"test_id": LISTENING, "section_number": 2},
            YESTERDAY.isoformat(),
            "listening-s2",
        )
        history = catalog.StudentHistory(self.alpha, NOW)
        for _ in range(2):  # the same history serves many rows; marks must not pile up
            data = {"items": []}
            items, _extra = catalog.resources.catalog_items("listening_test", {"scope": "all"})
            data["items"] = [history.annotate("listening_test", row) for row in items]
            section = self.row(data, f"{LISTENING}:2")
            whole = self.row(data, f"{LISTENING}:all")
            self.assertTrue(section["done_full"])
            self.assertEqual(len(section["done"]), 1)
            self.assertFalse(whole["done_full"])
            self.assertEqual(len(whole["done"]), 1)
            self.assertTrue(whole["done"][0].startswith("Section 2：11-30 布置过"), whole)
            self.assertEqual(self.row(data, f"{LISTENING}:1")["done"], [])

    def test_dictation_shows_ranges_and_continues_after_the_furthest_word(self):
        self.words_task(1, 30, YESTERDAY)
        self.words_task(31, 35, DAY)
        row = self.row(self.page("dictation", hide_done=True), self.book.id)
        self.assertEqual(row["done"], ["12-01 布置过第31–35词", "11-30 布置过第1–30词"])
        self.assertEqual((row["next_word"], row["done_full"]), (36, False))
        self.words_task(36, 40, DAY, key="rest")
        row = self.row(self.page("dictation", hide_done=True), self.book.id)
        self.assertEqual((row["next_word"], row["done_full"]), (None, True))
        fresh = self.row(self.page("dictation"), self.next_book.id)
        self.assertEqual((fresh["done"], fresh["next_word"]), ([], None))

    def test_many_assignments_are_capped(self):
        for day in range(20, 26):
            self.task(self.alpha, YESTERDAY.replace(day=day), "completed", test=1, passage=1)
        row = self.row(self.page("reading_passage"), "ielts18_test1_reading:1")
        self.assertEqual(len(row["done"]), catalog.MAX_MARKS + 1)
        self.assertTrue(row["done"][0].startswith("11-25"))
        self.assertEqual(row["done"][-1], "等共 6 次")

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            self.page("speaking")
        with self.assertRaises(planner.TaskPlannerError):
            catalog.page({"student_id": 999999, "kind": "reading_passage"}, self.staff_id)
        with self.assertRaises(planner.TaskPlannerError):
            catalog.page(
                {"student_id": self.alpha.id, "kind": "reading_passage"}, self.student_user_id
            )

    def test_route_needs_staff_and_csrf(self):
        from flask import g

        body = {"student_id": self.alpha.id, "kind": "reading_passage", "hide_done": True}
        url = "/api/followup/assign/catalog"
        self.assertEqual(self.client.post(url, json=body).status_code, 401)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.staff_id)
            session["_fresh"] = True
        g.pop("_login_user", None)
        self.assertEqual(self.client.post(url, json=body).get_json()["error"], "csrf")
        token = self.client.get("/api/followup/board").get_json()["csrf_token"]
        data = self.client.post(url, json=body, headers={"X-CSRF-Token": token}).get_json()
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["total"], 8)

    def words_task(self, start, end, day, key=None):
        return self.assign(
            self.alpha,
            "dictation",
            self.words(self.book, start, end),
            day.isoformat(),
            key or f"w-{start}-{end}",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
