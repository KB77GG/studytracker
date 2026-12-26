"""A teacher compares several sittings of one student and voids the extra ones. Synthetic data."""

import json
import re
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy.exc import OperationalError

from api import mock_exam_student as routes
from models import (
    ExamIntegrityEvent,
    ExamIntegrityState,
    MockExamDuplicate,
    MockExamReview,
    MockExamSaveCount,
    MockExamSession,
    StudentProfile,
    User,
    db,
)
from scripts.create_mock_exam_replacement_table import create_tables
from services import exam_integrity as integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_duplicates as duplicates
from services import mock_exam_sitting as sitting
from services.mock_exam_writing import apply_writing_draft
from tests.arrival_race import Race
from tests.test_mock_exam_replacement import FLAG, ReplacementTest

NAME = "Synthetic Student (moved)"
SAME, NEW = {"1": "TRUE"}, {"1": "FALSE"}


class DuplicateTest(ReplacementTest):
    """The student wrote in ``self.s`` and has a second sitting from when names opened new ones."""

    def setUp(self):
        super().setUp()
        self.begin("listening")
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        self.rename(NAME)
        self.first, self.other = self.s.session_id, self.twin(NAME)

    def url(self, number=None, exam=None):
        return f"/admin/mock-exams/{exam or self.s.exam_id}/sessions/{number or self.first}"

    def compare(self, number=None, client=None, exam=None):
        page = (client or self.teacher).get(self.url(number, exam) + "/duplicates")
        self.assertEqual(page.status_code, 200)
        return page.get_data(as_text=True)

    def order(self, keep=None, void=None, reason="entered twice", page=None):
        keep = keep or self.first
        page = page or self.compare(keep)
        version = re.search(rf'name="keep" value="{keep}" data-version="(\w+)"', page)
        self.assertIsNotNone(version, page)
        void = [self.other] if void is None else void
        rows = [{"id": number, "reason": reason} for number in void]
        return {"keep": keep, "version": version[1], "void": rows}

    def send(self, order, status=200, number=None, client=None, exam=None):
        url = self.url(number, exam) + "/duplicates"
        reply = (client or self.teacher).post(url, json=order)
        self.assertEqual(reply.status_code, status, reply.data)
        return reply.json

    def refused(self, code, order, status=409):
        before = self.everything()
        reply = self.send(order, status)
        self.assertEqual(reply["code"], code)
        self.assertIn("没有作废任何场次", reply["error"])
        self.assertEqual(self.everything(), before)
        return reply["error"]

    def facts(self, number):
        with self.s.app.app_context():
            row = db.session.get(MockExamSession, number)
            return {c.name: getattr(row, c.name) for c in MockExamSession.__table__.columns}

    def counted(self):
        with self.s.app.app_context():
            found = db.session.get(MockExamSaveCount, self.first)
            return found.saves if found else 0

    def alter(self, number, **values):
        with self.s.app.app_context():
            row = db.session.get(MockExamSession, number)
            for name, value in values.items():
                setattr(row, name, value)
            db.session.commit()

    def part(self, page, number):
        return re.search(
            rf"<fieldset(?:(?!</fieldset>).)*?场次 {number} .+?</fieldset>", page, re.S
        )[0]


class PanelTest(DuplicateTest):
    def test_offered_only_where_several_count(self):
        page = self.results()
        self.assertEqual(page.count("data-duplicates="), 2)
        panel = self.panel()
        self.assertIn(f'data-duplicates="{self.url()}"', panel)
        self.assertNotIn("data-replace-form", panel)
        self.alter(self.other, status=MockExamSession.STATUS_REPLACED)
        self.assertNotIn("data-duplicates=", self.results())
        panel = self.panel()
        self.assertIn("data-replace-form", panel)  # one step, as ever
        self.assertNotIn("data-duplicates=", panel)
        page = self.compare()
        self.assertIn("只有一个有效场次", page)
        self.assertNotIn("data-duplicates-form", page)

    def test_the_facts_which_tell_them_apart(self):
        self.policy(self.s.exam_id, "enforce")
        now = datetime.utcnow()
        hour = timedelta(hours=1)
        self.alter(
            self.other,
            started_at=datetime(2026, 12, 1, 1, 0),
            listening_started_at=datetime(2026, 12, 1, 1, 5),
            listening_deadline_at=datetime(2026, 12, 1, 1, 37),
            listening_submitted_at=datetime(2026, 12, 1, 1, 30),
            listening_correct=0,
            listening_total=1,
            reading_started_at=datetime(2026, 12, 1, 1, 40),
            reading_deadline_at=now + hour,
            reading_answers_json=json.dumps({"1": "TRUE", "2": ""}),
            current_section="reading",
        )
        page = self.compare()
        ours, other = self.part(page, self.first), self.part(page, self.other)
        for text in ("Synthetic Student", "进行中 · 听力", "已填 1 处", "阅读未开始", "警告并锁定"):
            self.assertIn(text, ours)
        self.assertRegex(ours, r"最近作答</dt><dd>[-\d]+ [:\d]+ 保存答案")
        self.assertIn("学生可能正在这一场作答", ours)
        for text in (
            NAME,
            "进行中 · 阅读",
            "2026-12-01 09:00",
            "2026-12-01 09:05",
            "2026-12-01 09:40 开始阅读，之后保存过答案，时间没有记录",
            "听力已交，0/1",
            "阅读进行中，已填 1 处",
            "写作未开始",
        ):
            self.assertIn(text, other)
        self.assertNotIn("学生可能正在这一场作答", other)
        for number in (self.first, self.other):
            self.assertIn(f'name="keep" value="{number}"', page)
            self.assertIn(f'name="void" value="{number}"', page)
        with self.s.app.app_context():  # stored before anybody counted
            db.session.delete(db.session.get(MockExamSaveCount, self.first))
            db.session.commit()
        self.assertRegex(self.part(self.compare(), self.first), r"开始听力，之后保存过答案")

    def test_the_count_belongs_to_one_sitting(self):
        """SQLite hands out the number of a deleted one again."""
        self.alter(self.first, started_at=datetime.utcnow() + timedelta(seconds=1))
        self.assertRegex(self.part(self.compare(), self.first), r"开始听力，之后保存过答案")

    def test_the_time_is_that_of_the_last_save(self):
        past = datetime.utcnow() - timedelta(minutes=30)
        self.alter(self.first, started_at=past, listening_started_at=past)
        with self.s.app.app_context():
            db.session.get(MockExamSaveCount, self.first).last_at = past + timedelta(minutes=9)
            db.session.commit()
        for busy in (False, True):
            part = self.part(self.compare(), self.first)
            self.assertRegex(part, r"最近作答</dt><dd>[-\d]+ [:\d]+ 保存答案")
            self.assertEqual("学生可能正在这一场作答" in part, busy)
            self.assertEqual(self.draft("listening", NEW), 200)

    def test_essays_under_way_are_counted_as_saved(self):
        now = datetime.utcnow()
        self.alter(
            self.other,
            current_section="writing",
            writing_started_at=now,
            writing_deadline_at=now + timedelta(hours=1),
        )
        with self.s.app.app_context():
            apply_writing_draft(
                db.session.get(MockExamSession, self.other), "", "A quiet room helps."
            )
            db.session.commit()
        part = self.part(self.compare(), self.other)
        self.assertIn("写作进行中，0 + 4 词", part)
        self.assertIn("开始写作，之后保存过答案", part)

    def test_only_for_teachers(self):
        with self.s.app.app_context():
            user = User(username="student", role="student", password_hash="unused")
            db.session.add(user)
            db.session.commit()
            number = user.id
        student, nobody = self.s.app.test_client(), self.s.app.test_client()
        with student.session_transaction() as session:
            session.update(_user_id=str(number), _fresh=True)
        url, order = self.url() + "/duplicates", self.order()
        for client, status in ((student, 403), (nobody, 302)):
            with self.subTest(status):
                self.assertEqual(client.get(url).status_code, status)
                self.assertEqual(client.post(url, json=order).status_code, status)
        self.assertEqual(self.facts(self.other)["status"], "in_progress")
        self.assertEqual(
            self.teacher.get(f"/admin/mock-exams/99/sessions/{self.first}/duplicates").status_code,
            404,
        )


class VoidTest(DuplicateTest):
    def test_keep_one_and_void_the_other(self):
        self.policy(self.s.exam_id, "monitor")
        with self.s.app.app_context():
            integrity.student_state(self.s.exam_id, self.other)
            state = ExamIntegrityState(
                exam_kind=integrity.KIND,
                exam_ref=str(self.s.exam_id),
                session_ref=str(self.other),
                leave_count=2,
            )
            db.session.add(state)
            db.session.commit()
        self.alter(self.other, listening_answers_json=json.dumps({"1": "FALSE"}))
        kept, void = self.facts(self.first), self.facts(self.other)
        self.assertEqual(self.send(self.order()), {"ok": True})
        self.assertEqual(self.facts(self.first), kept)
        self.assertEqual(self.facts(self.other), void | {"status": "replaced"})
        with self.s.app.app_context():
            record = MockExamDuplicate.query.one()
            self.assertEqual(
                (record.void_session_id, record.kept_session_id, record.reason, record.created_by),
                (self.other, self.first, "entered twice", self.s.teacher_id),
            )
            state = ExamIntegrityState.query.filter_by(session_ref=str(self.other)).one()
            self.assertEqual(state.leave_count, 2)
            self.assertEqual(
                [e.type for e in ExamIntegrityEvent.query.filter_by(state_id=state.id)],
                ["duplicate"],
            )
        page = self.results()
        row = re.search(rf'<tr id="session-{self.other}".+?</tr>', page, re.S)[0]
        for text in ("重复场次 · 已作废", "entered twice", f"保留的是场次 {self.first}"):
            self.assertIn(text, row)
        self.assertNotIn("data-replace=", row)
        self.assertIn("共 1 人作答", page)
        self.assertNotIn("data-duplicates=", page)
        detail = self.teacher.get(self.url(self.other)).get_data(as_text=True)
        self.assertIn("重复场次 · 已作废", detail)
        self.assertIn(f"查看保留的场次 {self.first}", detail)
        for number in (self.first, self.other):
            page = self.compare(number)
            self.assertIn("只有一个有效场次", page)
            self.assertIn("entered twice", page)
        self.assertIn("已经作废，不能换卷", self.panel(self.url(self.other)))

    def test_the_paper_can_be_replaced_in_one_step_again(self):
        self.send(self.order())
        order = ReplacementTest.order(self)
        reply = self.teacher.post(self.base + "/replace", json=order)
        self.assertEqual(reply.status_code, 200)
        with self.s.app.app_context():
            found = arrangement.latest(db.session.get(MockExamSession, self.other))
            self.assertEqual(found.id, reply.json["replacement"]["session_id"])

    def test_proctors_see_which_one_is_void(self):
        self.policy(self.s.exam_id, "enforce")
        self.send(self.order())
        base = f"/admin/mock-exams/{self.s.exam_id}/integrity"
        rows = {row["id"]: row for row in self.teacher.get(base + "/data").json["rows"]}
        self.assertEqual(rows.keys(), {self.first, self.other})
        self.assertTrue(rows[self.other]["duplicate"])
        self.assertNotIn("duplicate", rows[self.first])
        reply = self.teacher.post(f"{base}/sessions/{self.other}/exempt", json={})
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "replaced"))

    def test_several_at_once_each_with_its_reason(self):
        third = self.twin("Synthetic Student (third)", current_section="intro")
        order = self.order(void=[self.other, third])
        order["void"][1]["reason"] = "  never started  "
        self.send(order)
        with self.s.app.app_context():
            found = {r.void_session_id: r.reason for r in MockExamDuplicate.query}
        self.assertEqual(found, {self.other: "entered twice", third: "never started"})

    def test_all_of_them_or_none(self):
        third = self.twin("Synthetic Student (third)", status="submitted")
        order = self.order(void=[self.other, third])
        self.assertIn(f"场次 {third} 不能作废：已经交卷", self.refused("submitted", order))
        order = self.order()
        flush = db.session.flush

        def fail(*args):
            flush(*args)
            raise OperationalError("COMMIT", {}, sqlite3.OperationalError("disk I/O error"))

        with patch.object(db.session, "commit", side_effect=fail):
            self.refused("not_saved", order, 503)
        self.send(order)
        page = self.compare()  # the submitted one still counts, and is left to a person
        self.assertIn(f"不能在这里作废：{duplicates.WHY_NOT['submitted']}", self.part(page, third))
        self.assertNotIn(f'name="void" value="{third}"', page)

    def test_a_technician_can_take_it_back(self):
        """The steps of STAGE3_REPLACEMENT.md. Nothing got lost in between."""
        before = self.facts(self.other)
        self.send(self.order())
        with self.s.app.app_context():
            path = db.engine.url.database
        with closing(sqlite3.connect(path)) as database:
            database.executescript(
                f"""BEGIN IMMEDIATE;
                DELETE FROM mock_exam_duplicate WHERE void_session_id = {self.other};
                UPDATE mock_exam_session SET status = 'in_progress'
                WHERE id = {self.other} AND status = 'replaced';
                COMMIT;"""
            )
        self.assertEqual(self.facts(self.other), before)
        self.assertEqual(self.results().count("data-duplicates="), 2)
        self.send(self.order(self.other, [self.first]))  # the other way round this time

    def test_a_request_says_all_of_it(self):
        good = self.order()
        row = good["void"][0]
        for data in (
            {**good, "void": []},
            {**good, "void": [{"id": self.other}]},
            {**good, "void": [{**row, "reason": "  "}]},
            {**good, "void": [{**row, "reason": "x" * 201}]},
            {**good, "void": [row, row]},
            {**good, "void": [{**row, "id": str(self.other)}]},
            {**good, "void": [{**row, "id": True}]},
            {**good, "void": row},
            {**good, "keep": str(self.first)},
            {**good, "version": "0"},
            {**good, "version": None},
            {k: good[k] for k in ("keep", "void")},
        ):
            with self.subTest(data):
                before = self.everything()
                self.assertEqual(
                    self.teacher.post(self.url() + "/duplicates", json=data).status_code, 400
                )
                self.assertEqual(self.everything(), before)
        self.refused("changed", {**good, "void": [{**row, "id": self.first}]})
        self.refused("changed", {**good, "void": [{**row, "id": 9999}]})
        self.refused("changed", {**good, "version": "0" * 24})


class ChangeTest(DuplicateTest):
    def test_news_since_the_teacher_looked(self):
        now = datetime.utcnow()
        for name, change in {
            "answer": {"listening_answers_json": '{"1": "TRUE"}'},
            "essay": {"writing_essay_task1": "Something."},
            "started": {"listening_started_at": now, "current_section": "listening"},
            "name": {"student_name": "Somebody"},
        }.items():
            with self.subTest(name):
                order, before = self.order(), self.facts(self.other)
                self.alter(self.other, **change)
                self.refused("changed", order)
                self.alter(self.other, **before)
        order = self.order()
        third = self.twin("Synthetic Student (third)")
        self.refused("changed", order)
        self.alter(third, status="replaced")
        self.send(order)
        self.refused("changed", order)  # done already, by whomever

    def test_each_save_is_news(self):
        """Also when the answers read the same again in the end."""
        for changes in (("FALSE", "TRUE"), ("TRUE",)):
            with self.subTest(changes):
                order = self.order(self.other, [self.first])
                for value in changes:
                    self.assertEqual(self.draft("listening", {"1": value}), 200)
                self.refused("changed", order)
        self.send(self.order(self.other, [self.first]))
        self.assertEqual(json.loads(self.facts(self.first)["listening_answers_json"]), SAME)

    def test_each_essay_is_news(self):
        self.submit("listening")
        self.page("reading")
        self.submit("reading")
        self.page("writing")
        essays = {"essay_task1": "A quiet room helps.", "essay_task2": ""}
        self.post("save-writing-draft", **essays)
        order = self.order(self.other, [self.first])
        self.post("save-writing-draft", **essays | {"essay_task1": ""})
        self.post("save-writing-draft", **essays)
        self.refused("changed", order)
        self.send(self.order(self.other, [self.first]))
        self.assertEqual(self.facts(self.first)["writing_essay_task1"], essays["essay_task1"])

    def test_the_student_goes_on_in_the_sitting_to_keep(self):
        order = self.order()
        self.assertEqual(self.draft("listening", {"1": "FALSE"}), 200)
        self.send(order)
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        order = {**order, "version": "0" * 24}
        self.refused("changed", order)

    def test_a_section_handed_in_there_is_news(self):
        order = self.order()
        self.submit("listening")
        self.refused("changed", order)

    def test_the_profile_is_taken_away_meanwhile(self):
        order = self.order()
        self.alter(self.first, student_profile_id=None)
        self.refused("changed", order)

    def test_an_answer_which_waits_for_the_writer_too(self):
        """The other sitting changes after the request was read, before it gets its turn."""
        order, replies = self.order(), []
        client = self.s.teacher_client()
        call = threading.Thread(
            target=lambda: replies.append(client.post(self.url() + "/duplicates", json=order))
        )
        with self.s.app.app_context():
            path = db.engine.url.database
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            call.start()
            time.sleep(0.8)
            other.execute(
                "UPDATE mock_exam_session SET listening_answers_json = ? WHERE id = ?",
                ('{"1": "TRUE"}', self.other),
            )
            other.execute("COMMIT")
        call.join(30)
        self.assertEqual((replies[0].status_code, replies[0].json["code"]), (409, "changed"))
        self.assertEqual(self.facts(self.other)["status"], "in_progress")

    def test_two_teachers_with_opposite_choices(self):
        orders = [self.order(), self.order(self.other, [self.first])]
        clients = [self.s.teacher_client(), self.s.teacher_client()]
        replies = self.together(
            *[
                lambda c=c, o=o: c.post(self.url() + "/duplicates", json=o)
                for c, o in zip(clients, orders, strict=True)
            ]
        )
        self.assertEqual(sorted(r.status_code for r in replies), [200, 409])
        states = [self.facts(n)["status"] for n in (self.first, self.other)]
        self.assertEqual(sorted(states), ["in_progress", "replaced"])


class ArrivalTest(Race, DuplicateTest):
    """The student writes in the sitting which the teacher declares void at the same moment."""

    gate = (sitting, "begin_write")

    def setUp(self):
        super().setUp()
        self.early = self.order(self.other, [self.first])
        self.page_of_the_student, self.desk = self.s.app.test_client(), self.s.teacher_client()

    def save(self):
        url = self.s.api_url + "/draft/listening"
        return self.page_of_the_student.put(url, json={"answers": NEW})

    def void(self):
        return self.desk.post(self.url() + "/duplicates", json=self.early)

    def stored(self):
        facts = self.facts(self.first)
        return facts["status"], json.loads(facts["listening_answers_json"])

    def test_answers_which_arrived_first_are_part_of_the_record(self):
        for overtaken in (True, False):
            with self.subTest(overtaken=overtaken):
                saved, voided = self.race(self.save, self.void, overtaken)
                self.assertEqual((saved.status_code, voided.status_code), (200, 409))
                self.assertEqual(voided.json["code"], "changed")
                self.assertEqual(self.stored(), ("in_progress", NEW))
                self.early = self.order(self.other, [self.first])
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.stored(), ("replaced", NEW))

    def test_answers_at_the_door_count_as_well(self):
        """Nobody has looked up yet whose sitting it is: only the address of the page is known."""
        self.gate = (routes, "_runtime_session")
        saved, voided = self.race(self.save, self.void)
        self.assertEqual((saved.status_code, voided.json["code"]), (200, "changed"))
        self.assertEqual(self.stored(), ("in_progress", NEW))

    def test_a_teacher_who_was_first_is_not_overtaken(self):
        voided, saved = self.race(self.void, self.save)
        self.assertEqual((voided.status_code, saved.status_code), (200, 409))
        self.assertEqual(saved.json["code"], "duplicate")
        self.assertEqual(self.stored(), ("replaced", SAME))

    def test_a_sitting_which_was_handed_in_first(self):
        with self.s.app.app_context():
            db.session.get(MockExamSession, self.first).exam.writing_test_id = None
            db.session.commit()
        self.submit("listening")
        self.page("reading")
        self.early = self.order(self.other, [self.first])
        url = self.s.api_url + "/submit-reading"
        handed, voided = self.race(
            lambda: self.page_of_the_student.post(url, json={"answers": SAME}), self.void
        )
        self.assertEqual((handed.status_code, voided.status_code), (200, 409))
        self.assertEqual(self.facts(self.first)["status"], "submitted")

    def test_nobody_waits_for_long(self):
        with patch.object(arrivals, "WAIT", 0.2):
            saved, voided = self.race(self.save, self.void)
        self.assertEqual((saved.status_code, voided.status_code), (200, 503))
        self.assertIn("请过几秒再试。没有作废任何场次。", voided.json["error"])
        self.assertEqual(self.stored(), ("in_progress", NEW))

    def while_busy(self, send):
        busy = OperationalError("", {}, Exception("database is locked"))
        with patch.object(sitting, "begin_write", side_effect=busy):
            self.assertEqual(send().status_code, 503)

    def save_while_busy(self):
        self.while_busy(self.save)

    def test_answers_which_the_database_was_too_busy_to_take(self):
        self.save_while_busy()
        self.assertEqual((self.stored(), self.counted()), (("in_progress", SAME), 1))
        self.assertEqual(self.void().json["code"], "changed")
        # The teacher sees them now, and that something was saved.
        self.assertEqual((self.stored(), self.counted()), (("in_progress", NEW), 2))
        self.early = self.order(self.other, [self.first])
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.stored(), ("replaced", NEW))

    def sent_while_busy(self, *saves):
        """What the page of the student sends now, [(which of its saves it is, the answers)].

        The database takes none of it.
        """
        url = self.s.api_url + "/draft/listening"
        self.sent_before = getattr(self, "sent_before", 0) + 100
        for number, answers in saves:
            save = {"browser": "synthetic", "save": self.sent_before + number}
            body = {"answers": answers, **save}
            self.while_busy(lambda sent=body: self.page_of_the_student.put(url, json=sent))

    def assert_seen_again(self):
        """The teacher's comparison is out of date, once. The answers read as before."""
        before = self.counted()
        self.assertEqual(self.void().json["code"], "changed")
        self.assertEqual((self.stored(), self.counted()), (("in_progress", SAME), before + 1))
        self.assertIn("保存答案", self.part(self.compare(), self.first))
        self.sent_while_busy((1, SAME))
        self.assertEqual(self.void().json["code"], "changed")  # still the old comparison
        self.assertEqual(self.counted(), before + 1, "a repetition is no edit")
        self.early = self.order(self.other, [self.first])

    def test_an_edit_which_was_taken_back_while_the_database_was_busy(self):
        """Another answer for a while, and in the end the old one, which the database has."""
        for how, sent in {
            "at once": [(1, NEW), (2, SAME)],
            "with a repetition": [(1, NEW), (2, SAME), (3, SAME)],
            "with many": [(1, NEW), *((number, SAME) for number in range(2, 30))],
            "the newer one was faster on its way": [(2, SAME), (1, NEW)],
            "the newest one was, and the others come late": [(3, SAME), (1, NEW), (2, SAME)],
        }.items():
            with self.subTest(how):
                self.sent_while_busy(*sent)
                self.assert_seen_again()
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.stored(), ("replaced", SAME))

    def test_the_same_answers_sent_again_are_no_edit(self):
        """The page repeats what it got no receipt for. The teacher's comparison still holds."""
        self.sent_while_busy(*((number, SAME) for number in range(1, 12)))
        before = self.counted()
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual((self.stored(), self.counted()), (("replaced", SAME), before))

    def test_an_edit_stays_on_record_when_the_order_fails(self):
        """The database is too busy for the teacher as well, or breaks before the commit."""
        self.sent_while_busy((1, NEW), (2, SAME))
        self.while_busy(self.void)
        with patch.object(db.session, "commit", side_effect=OperationalError("", {}, Exception())):
            self.assertEqual(self.void().status_code, 503)
        self.assert_seen_again()
        self.assertEqual(self.void().status_code, 200)

    def test_what_the_student_does_in_between_does_not_hide_an_edit(self):
        """The page is loaded again and reads what counts. Then it goes on."""
        url = self.s.api_url + "/draft/listening"
        self.sent_while_busy((1, NEW), (2, SAME))
        reply = self.page_of_the_student.get(url).json
        self.assertEqual(reply["answers"], SAME)
        self.assert_seen_again()
        self.sent_while_busy((3, NEW))
        body = {"answers": SAME, "browser": "synthetic", "save": 4}
        self.assertEqual(self.page_of_the_student.put(url, json=body).status_code, 200)
        self.assertEqual(self.void().json["code"], "changed")

    def test_the_sitting_to_keep_may_change(self):
        """There, one more save asks for no second look. Nothing is lost in it."""
        self.early = self.order(self.first, [self.other])
        self.sent_while_busy((1, NEW), (2, SAME))
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.stored(), ("in_progress", SAME))

    def write(self):
        self.submit("listening")
        self.page("reading")
        self.submit("reading")
        self.page("writing")

    def essays_while_busy(self, action, *essays):
        sent = dict(zip(("essay_task1", "essay_task2"), essays, strict=True))
        url = f"{self.s.api_url}/{action}"
        self.while_busy(lambda: self.page_of_the_student.post(url, json=sent))

    def test_essays_which_the_database_was_too_busy_to_take(self):
        self.write()
        for count, action in enumerate(("save-writing-draft", "submit-writing"), start=1):
            with self.subTest(action):
                before, self.early = self.counted(), self.order(self.other, [self.first])
                self.essays_while_busy(action, "One." * count, "Two words.")
                self.assertEqual(self.void().json["code"], "changed")
                facts = self.facts(self.first)
                self.assertEqual(facts["status"], "in_progress")
                self.assertEqual(facts["writing_essay_task1"], "One." * count)
                self.assertEqual(facts["writing_task2_words"], 2)
                self.assertEqual(self.counted(), before + 1)
        self.early = self.order(self.other, [self.first])
        self.assertEqual(self.void().status_code, 200)

    def test_essays_which_the_database_has(self):
        """Sent again by the page itself, or the same as before: nothing new for the teacher."""
        self.write()
        self.essays_while_busy("save-writing-draft", "One.", "")
        self.post("save-writing-draft", essay_task1="One. And more.")
        self.early = self.order(self.other, [self.first])
        self.essays_while_busy("save-writing-draft", "One. And more. ", "")
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.facts(self.first)["writing_essay_task1"], "One. And more.")

    def test_essays_which_were_changed_and_changed_back(self):
        self.write()
        self.post("save-writing-draft", essay_task1="One.")
        self.early = self.order(self.other, [self.first])
        for first in ("One. And more.", "One.", " One. "):
            self.essays_while_busy("save-writing-draft", first, "")
        before = self.counted()
        self.assertEqual(self.void().json["code"], "changed")
        self.assertEqual(self.facts(self.first)["writing_essay_task1"], "One.")
        self.assertEqual(self.counted(), before + 1)
        self.early = self.order(self.other, [self.first])
        self.assertEqual(self.void().status_code, 200)

    def test_what_was_handed_in_is_not_written_over(self):
        """Another tab still shows the section, and sends its old answers afterwards."""
        self.submit("listening")
        self.save_while_busy()
        self.early = self.order(self.other, [self.first])
        self.assertEqual(self.void().status_code, 200)
        self.assertEqual(self.stored(), ("replaced", SAME))


class NotHereTest(DuplicateTest):
    def refused_with(self, code, text, number=None):
        page = self.compare()
        number = number or self.other
        self.assertIn(text, self.part(page, number))
        self.assertNotIn(f'name="void" value="{number}"', page)
        self.assertIn(text, self.refused(code, self.order(void=[number], page=page)))

    def test_handed_in_or_published(self):
        self.alter(self.other, status="submitted")
        self.refused_with("submitted", "已经交卷")
        with self.s.app.app_context():
            db.session.add(
                MockExamReview(
                    session_id=self.other, status=MockExamReview.STATUS_PUBLISHED, version=1
                )
            )
            db.session.commit()
        self.assertIn("已交卷 · 成绩已发布", self.part(self.compare(), self.other))
        self.refused_with("submitted", "已经交卷")
        self.send(self.order(self.other, [self.first]))  # the finished one is the one to keep
        self.assertEqual(self.facts(self.first)["status"], "replaced")

    def test_time_is_up(self):
        """The student has sat all of it, whether or not the essays were handed in."""
        for minutes in (0, 1, 3, 3000):
            with self.subTest(minutes=minutes):
                past = datetime.utcnow() - timedelta(minutes=minutes)
                self.alter(self.other, writing_started_at=past, writing_deadline_at=past)
                self.refused_with("time_up", "最后一科的时间已到")
        self.alter(self.other, writing_deadline_at=datetime.utcnow() + timedelta(minutes=1))
        self.send(self.order())

    def test_whose_it_is_cannot_be_told(self):
        self.alter(self.other, student_profile_id=None)
        page = self.compare()
        part = self.part(page, self.other)
        self.assertIn("没有绑定学生档案", part)
        self.assertNotIn('name="keep"', part)
        self.assertNotIn('name="void"', part)
        order = self.order(page=page)
        self.assertIn("没有绑定学生档案", self.refused("unbound", order))
        version = re.search(rf'value="{self.first}" data-version="(\w+)"', page)[1]
        with self.s.app.app_context():
            row = db.session.get(MockExamSession, self.first)
            version = duplicates.version(arrangement.in_force(row), self.other)
        order = {
            "keep": self.other,
            "version": version,
            "void": [{"id": self.first, "reason": "x"}],
        }
        self.assertIn("不能保留", self.refused("unbound", order))
        page = self.compare(self.other)  # opened from that sitting itself
        self.assertIn("没有绑定学生档案", page)
        self.assertNotIn("data-duplicates-form", page)

    def test_open_questions_of_the_proctor_come_first(self):
        self.policy(self.s.exam_id, "enforce")
        now = datetime.utcnow()
        with self.s.app.app_context():
            state = ExamIntegrityState(
                exam_kind=integrity.KIND,
                exam_ref=str(self.s.exam_id),
                session_ref=str(self.other),
                is_locked=True,
            )
            db.session.add(state)
            db.session.commit()
            number = state.id
        self.refused_with("locked", "考试已锁定")
        self.assertIn("已锁定", self.part(self.compare(), self.other))
        with self.s.app.app_context():
            state = db.session.get(ExamIntegrityState, number)
            state.is_locked, state.device_conflict_at = False, now
            db.session.commit()
        self.refused_with("device", "设备冲突")
        with self.s.app.app_context():
            db.session.get(ExamIntegrityState, number).device_conflict_at = None
            db.session.add(
                ExamIntegrityEvent(
                    state_id=number,
                    exam_kind=integrity.KIND,
                    exam_ref=str(self.s.exam_id),
                    type="heartbeat_gap",
                    duration_seconds=90,
                    detail_json=integrity.GAP_REVIEW,
                    created_at=now,
                )
            )
            db.session.commit()
        self.refused_with("gap", "待核实的中断记录")

    def test_without_the_switch_or_the_table(self):
        order = self.order()
        self.s.app.config[FLAG] = False
        self.assertNotIn("data-duplicates=", self.results())
        page = self.compare()
        self.assertIn("现在只能查看", page)
        self.assertNotIn('type="submit"', page)
        self.refused("disabled", order, 403)
        self.assertEqual(self.draft("listening", NEW), 200)
        self.assertEqual(self.counted(), 1, "that of setUp, with the switch on")
        self.s.app.config[FLAG] = True
        for table, counted in ((MockExamSaveCount, 0), (MockExamDuplicate, 1)):
            with self.subTest(table.__tablename__):
                with self.s.app.app_context():
                    db.session.remove()
                    table.__table__.drop(db.engine)
                    arrangement._INSTALLED.clear()
                self.assertEqual(self.draft("listening", SAME), 200)
                self.assertEqual(self.results().count("data-duplicates="), 2)
                self.assertEqual(self.send(self.order(), 503)["code"], "not_installed")
                self.assertEqual(self.facts(self.other)["status"], "in_progress")
                with self.s.app.app_context():
                    create_tables(db.engine.url.database)
                self.assertEqual(self.counted(), counted)
        self.send(self.order())


class StudentTest(DuplicateTest):
    """The student has the sitting open which the teacher declares void."""

    def setUp(self):
        super().setUp()
        self.send(self.order(self.other, [self.first]))

    def test_open_page_moves_on(self):
        reply = self.ask()
        self.assertEqual((reply["replaced"], reply["duplicate"]), (True, True))
        page = self.s.client.get(reply["next_url"], follow_redirects=True)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.request.path.endswith("/twin-1"))
        self.assertIsNone(self.watching(page.get_data(as_text=True))["received_url"])
        reply = self.s.client.put(
            f"{self.s.api_url}/draft/listening", json={"answers": {"1": "FALSE"}}
        )
        self.assertEqual((reply.status_code, reply.json["code"]), (409, "duplicate"))
        self.assertIn("重复", reply.json["error"])
        self.assertEqual(
            json.loads(self.facts(self.first)["listening_answers_json"]), {"1": "TRUE"}
        )

    def test_a_browser_which_proves_nothing(self):
        page = self.s.app.test_client().get(self.s.process_url)
        self.assertEqual(page.status_code, 410)
        text = page.get_data(as_text=True)
        self.assertIn("这一场是重复的", text)
        self.assertNotIn("twin-1", text)
        self.assertNotIn("换卷", text)

    def test_name_and_passcode_lead_to_the_one_which_counts(self):
        for client in (self.s.client, self.s.app.test_client()):
            reply = self.enter(client, NAME)
            self.assertEqual(reply.status_code, 200)
            self.assertTrue(reply.json["session_url"].endswith("/twin-1"))
        with self.s.app.app_context():
            StudentProfile.query.filter_by(full_name=NAME).one().full_name = "Synthetic Student"
            db.session.commit()
        reply = self.enter(self.s.app.test_client())  # the name of the void one
        self.assertTrue(reply.json["session_url"].endswith("/twin-1"))
        with self.s.app.app_context():
            self.assertEqual(MockExamSession.query.count(), 2)


class EarlierReplacementTest(DuplicateTest):
    """One of the two has been replaced before, so its new sitting is in an exam of its own."""

    def setUp(self):
        super().setUp()
        self.alter(self.other, status="replaced")
        link = self.teacher.post(self.base + "/replace", json=ReplacementTest.order(self)).json[
            "replacement"
        ]
        self.alter(self.other, status="in_progress")
        self.new, self.exam = link["session_id"], link["exam_id"]

    def test_marked_in_both_lists(self):
        self.assertEqual(self.results().count("data-duplicates="), 1)
        self.assertEqual(self.results(self.exam).count("data-duplicates="), 1)

    def test_keep_the_new_one(self):
        page = self.compare(self.other)
        self.assertIn("换卷后的新场", self.part(page, self.new))
        self.send(self.order(self.new, page=page))
        reply = self.enter(self.s.app.test_client(), NAME)
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "exam_replaced"))
        reply = self.enter(self.s.client, NAME)
        self.assertEqual(reply.status_code, 200)
        self.assertIn(f"/exam/{self.exam}/session/", reply.json["session_url"])
        rows = self.teacher.get(f"/admin/mock-exams/{self.s.exam_id}/integrity/data").json["rows"]
        self.assertEqual(sorted(row["id"] for row in rows), [self.first, self.other, self.new])

    def test_keep_the_one_in_the_shared_exam(self):
        self.send(self.order(self.other, [self.new]), exam=self.s.exam_id)
        self.assertEqual(self.facts(self.new)["status"], "replaced")
        self.assertIn("新场是重复场次，已作废", self.results())
        reply = self.enter(self.s.app.test_client(), NAME)
        self.assertTrue(reply.json["session_url"].endswith("/twin-1"))
        self.assertTrue(self.follow()[0].endswith("/twin-1"))
