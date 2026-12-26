"""Editing the library around a web mock exam: real routes and loaders, synthetic papers."""

import json
import sqlite3
import threading
import time
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy.exc import OperationalError

from models import (
    MockExam,
    MockExamBinding,
    MockExamPaperCopy,
    MockExamSession,
    StudentProfile,
    db,
)
from services import cambridge_answer_corrections as corrections
from services import mock_exam_paper_copy as papers
from services import mock_exam_sitting as sitting
from services.ielts_practice_scoring import grade_listening_test_answers
from tests.exam_integrity_e2e_support import IntegritySandbox, exam_payload

STEM = "A quiet room helps students."
HOW = ("manual", "late submit", "late page", "late draft")


class WebPaperTest(unittest.TestCase):
    def setUp(self):
        self.s = IntegritySandbox(library=True)
        self.addCleanup(self.s.close)
        self.s.login()

    def page(self, section, status=200, client=None):
        response = (client or self.s.client).get(f"{self.s.process_url}/{section}")
        self.assertEqual(response.status_code, status)
        return response.get_data(as_text=True)

    def post(self, path, status=200, **data):
        response = self.s.client.post(f"{self.s.api_url}/{path}", json=data)
        self.assertEqual(response.status_code, status, response.data)
        return response.get_json()

    def submit(self, section, status=200):
        return self.post("submit-" + section, status, answers={"1": "TRUE"})

    def start(self, url=None, status=200, client=None):
        response = self.s.start_listening(client, url)
        self.assertEqual(response.status_code, status, response.data)
        return response.get_json()

    def begin(self, section):
        self.assertIn(STEM, self.page("listening"))
        self.start()
        if section != "listening":
            self.submit("listening")
            self.assertIn(STEM, self.page("reading"))
        if section == "writing":
            self.submit("reading")
            self.page("writing")

    def draft(self, section, answers):
        url = f"{self.s.api_url}/draft/{section}"
        return self.s.client.put(url, json={"answers": answers}).status_code

    def edit(self, section, title="EDITED"):
        """Another question and another answer."""
        path = self.s.paper(section)
        paper = json.loads(path.read_text())
        if section == "writing":
            paper["tasks"][0]["prompt"] = title
        else:
            unit = paper["sections" if section == "listening" else "passages"][0]
            unit["groups"][0]["questions"][0].update(title=title, answer="FALSE")
        path.write_text(json.dumps(paper))

    def restore(self, section):
        self.s.paper(section).write_text(json.dumps(exam_payload(section)))

    def row(self):
        db.session.expire_all()
        return db.session.get(MockExamSession, self.s.session_id)

    def change(self, action):
        with self.s.app.app_context():
            action(self.row())
            db.session.commit()

    def lose_record(self):
        self.change(lambda row: db.session.delete(db.session.get(MockExamBinding, row.id)))

    def damage_copy(self, section):
        def damage(row):
            kept = db.session.get(MockExamPaperCopy, papers.versions(row)[section])
            kept.content = "{}"

        self.change(damage)

    def score(self, section):
        with self.s.app.app_context():
            row = self.row()
            self.assertIsNotNone(getattr(row, section + "_submitted_at"))
            return getattr(row, section + "_correct"), getattr(row, section + "_total")

    def clock(self, section="listening"):
        with self.s.app.app_context():
            row = self.row()
            return getattr(row, section + "_started_at"), getattr(row, section + "_deadline_at")

    def fresh_sitting(self):
        with self.s.app.app_context():
            MockExamSession.query.delete()
            db.session.commit()
        for section in papers.SECTIONS:
            self.restore(section)
        self.s.login()

    def collect(self, section, how):
        if how != "manual":
            self.s.expire(section)
        if how == "late page":
            self.page(section, 302)
        elif how == "late draft":
            self.assertEqual(self.draft(section, {"1": "FALSE"}), 409)
        else:
            self.submit(section)


class FixedPaperTest(WebPaperTest):
    def test_edited_or_deleted_paper_is_marked_with_the_original_answers(self):
        for section in ("listening", "reading"):
            for deleted in (False, True):
                for how in HOW:
                    with self.subTest(section=section, deleted=deleted, how=how):
                        self.fresh_sitting()
                        self.begin(section)
                        self.assertEqual(self.draft(section, {"1": "TRUE"}), 200)
                        self.edit(section)
                        if deleted:
                            self.s.paper(section).unlink()
                        reloaded = self.page(section)
                        self.assertIn(STEM, reloaded)
                        self.assertNotIn("EDITED", reloaded)
                        self.collect(section, how)
                        self.assertEqual(self.score(section), (1, 1))

    def test_all_papers_stay_once_listening_begins(self):
        self.begin("listening")
        self.edit("reading")
        self.edit("writing")
        self.submit("listening")
        self.assertIn(STEM, self.page("reading"))
        self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))
        self.assertNotIn("EDITED", self.page("writing"))
        self.s.paper("writing").unlink()
        self.assertIn("quiet room", self.page("writing"))

    def test_next_student_gets_the_edited_paper(self):
        self.begin("listening")
        self.edit("listening")
        with self.s.app.app_context():
            db.session.add(StudentProfile(full_name="Second Student"))
            exam = db.session.get(MockExam, self.s.exam_id)
            login = {"name": "Second Student", "pincode": exam.pincode}
            db.session.commit()
        url = self.s.client.post(f"/api/exam/{self.s.exam_id}/start", json=login).get_json()
        page = self.s.client.get(url["session_url"] + "/listening").get_data(as_text=True)
        self.assertIn("EDITED", page)
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_record_names_no_student_or_token(self):
        self.begin("listening")
        with self.s.app.app_context():
            record = db.session.get(MockExamBinding, self.s.session_id)
            stored = " ".join(str(getattr(record, c.name)) for c in record.__table__.columns)
            stored += " ".join(kept.content for kept in MockExamPaperCopy.query)
            self.assertEqual(MockExamPaperCopy.query.count(), 3)
        self.assertNotIn(self.s.token, stored)
        self.assertNotIn("Synthetic Student", stored)

    def test_reused_row_id_does_not_inherit_a_record(self):
        self.begin("listening")
        self.fresh_sitting()  # SQLite hands out the same id again
        self.edit("listening")
        with self.s.app.app_context():
            self.assertIsNotNone(db.session.get(MockExamBinding, self.s.session_id))
            self.assertEqual(papers.versions(self.row()), {})
        self.assertIn("EDITED", self.page("listening"))
        self.start()
        self.submit("listening")
        self.assertEqual(self.score("listening"), (0, 1))

    def test_handing_in_needs_a_started_section(self):
        self.assertEqual(self.submit("listening", 409)["code"], "section_not_active")
        self.begin("listening")
        self.assertEqual(self.submit("reading", 409)["code"], "section_not_active")
        self.submit("listening")
        self.assertTrue(self.submit("listening")["already_submitted"])


class InactiveExamTest(WebPaperTest):
    """Stopping admission closes even old links without interrupting a running clock."""

    def activate(self, active):
        self.change(lambda row: setattr(row.exam, "is_active", active))

    def test_only_a_new_section_needs_the_exam_to_be_open(self):
        ready = self.s.listening_context()["start_url"]
        self.activate(False)
        self.assertIn("暂停", self.page("listening", 403))
        self.assertEqual(self.start(ready, status=403)["code"], "exam_inactive")
        self.assertEqual(self.clock(), (None, None))
        with self.s.app.app_context():
            self.assertFalse(papers.versions(self.row()))
        self.activate(True)
        self.start(ready)
        for section, following in (("listening", "reading"), ("reading", "writing")):
            before = self.clock(section)
            self.activate(False)
            self.assertIn(STEM, self.page(section))
            if section == "listening":
                self.start(ready)
            self.assertEqual(self.clock(section), before)
            self.assertEqual(self.draft(section, {"1": "TRUE"}), 200)
            self.submit(section)
            self.assertEqual(self.score(section), (1, 1))
            self.assertIn("暂停", self.page(following, 403))
            self.assertEqual(self.clock(following), (None, None))
            self.activate(True)
            self.page(following)
        self.activate(False)
        self.page("writing")
        essays = {"essay_task1": "First.", "essay_task2": "Second."}
        self.post("save-writing-draft", **essays)
        self.post("submit-writing", **essays)
        self.page("result")

    def test_pause_committed_while_waiting_is_seen_under_the_writer_lock(self):
        begin = sitting.begin_write

        def pause_then_lock():
            with closing(sqlite3.connect(db.engine.url.database)) as other, other:
                other.execute("UPDATE mock_exam SET is_active = 0")
            begin()

        ready = self.s.listening_context()["start_url"]
        with patch.object(sitting, "begin_write", pause_then_lock):
            self.assertEqual(self.start(ready, status=403)["code"], "exam_inactive")
        self.assertEqual(self.clock(), (None, None))
        self.activate(True)
        self.start(ready)
        self.submit("listening")
        for section in ("reading", "writing"):
            with patch.object(sitting, "begin_write", pause_then_lock):
                self.assertIn("暂停", self.page(section, 403))
            self.assertEqual(self.clock(section), (None, None))
            self.activate(True)
            self.page(section)
            if section == "reading":
                self.submit(section)


class WaitingTest(WebPaperTest):
    """Another request holds the writer slot. That time is not the student's."""

    def while_busy(self, call, seconds=0.9):
        """(result, when the slot was free again)."""
        with self.s.app.app_context():
            path, replies = db.engine.url.database, []
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            thread = threading.Thread(target=lambda: replies.append(call()))
            thread.start()
            time.sleep(seconds)
            self.assertEqual(replies, [])
            free = datetime.utcnow()
            other.execute("ROLLBACK")
        thread.join(30)
        return replies[0], free

    def test_no_clock_runs_before_the_page_can_open(self):
        self.begin("listening")
        self.submit("listening")
        for section in ("reading", "writing"):
            with self.subTest(section):
                page, free = self.while_busy(lambda section=section: self.page(section))
                self.assertIn(STEM if section == "reading" else "Task 1", page)
                started, deadline = self.clock(section)
                self.assertGreaterEqual(started, free)
                self.assertEqual(deadline - started, timedelta(minutes=60))
                if section == "reading":
                    self.submit("reading")

    def test_answers_which_arrived_in_time_count(self):
        for section in ("listening", "reading"):
            for how in ("submit", "save"):
                with self.subTest(section, how=how):
                    self.fresh_sitting()
                    self.begin(section)
                    self.assertEqual(self.draft(section, {"1": "FALSE"}), 200)
                    self.s.expire(section, 0.5)
                    if how == "submit":
                        reply, _free = self.while_busy(lambda s=section: self.submit(s))
                        self.assertFalse(reply["auto_submitted"])
                    else:
                        reply = self.while_busy(lambda s=section: self.draft(s, {"1": "TRUE"}))
                        self.assertEqual(reply[0], 200)
                        self.assertEqual(self.draft(section, {"1": "FALSE"}), 409)  # too late
                    self.assertEqual(self.score(section), (1, 1))
                    with self.s.app.app_context():
                        late = getattr(self.row(), section + "_auto_submitted")
                        self.assertEqual(late, how == "save")

    def test_answers_which_arrived_late_do_not(self):
        self.begin("reading")
        self.assertEqual(self.draft("reading", {"1": "FALSE"}), 200)
        self.s.expire("reading")
        reply, _free = self.while_busy(lambda: self.submit("reading"))
        self.assertTrue(reply["auto_submitted"])
        self.assertEqual(self.score("reading"), (0, 1))

    def test_essays_which_arrived_in_time_are_not_marked_as_late(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        self.s.expire("writing", -4.5)  # five seconds are allowed for sending them
        essays = {"essay_task1": "First.", "essay_task2": "Second."}
        reply, _free = self.while_busy(lambda: self.post("submit-writing", **essays))
        self.assertFalse(reply["auto_submitted"])


class UnreadablePaperTest(WebPaperTest):
    """A section starts with a paper which can be shown, or its clock does not run."""

    def before(self, section):
        self.begin("listening")
        self.submit("listening")
        if section == "writing":
            self.page("reading")
            self.submit("reading")

    def test_clock_waits_for_a_readable_paper(self):
        for section in ("reading", "writing"):
            with self.subTest(section):
                self.fresh_sitting()
                self.before(section)
                self.damage_copy(section)
                self.edit(section)
                for _ in range(2):
                    self.assertIn("还没有开始计时", self.page(section, 503))
                    self.assertEqual(self.clock(section), (None, None))
                self.s.client.get(self.s.process_url)
                with self.s.app.app_context():
                    self.assertIsNone(getattr(self.row(), section + "_submitted_at"))
                self.restore(section)
                self.assertIn("quiet room", self.page(section))
                self.assertIsNotNone(self.clock(section)[0])

    def test_listening_waits_for_its_recording(self):
        """The page looked at the recordings before. They may be gone when it starts."""
        self.s.app.static_folder = str(self.s.root / "static")
        sound = self.s.root / "static/listening/part-1.mp3"
        sound.parent.mkdir(parents=True)
        path = self.s.paper("listening")
        paper = json.loads(path.read_text())
        paper["sections"][0]["audio"] = sound.name
        path.write_text(json.dumps(paper))
        sound.write_bytes(b"sound")
        url = self.s.listening_context()["start_url"]
        for damage in (sound.unlink, lambda: sound.write_bytes(b"")):
            damage()
            reply = self.start(url, 503)
            self.assertEqual(reply["code"], "recording_missing")
            self.assertIn("还没有开始计时", reply["error"])
            self.assertEqual(self.clock(), (None, None))
            with self.s.app.app_context():
                self.assertEqual(papers.versions(self.row()), {})
            sound.write_bytes(b"sound")
        self.start(url)  # the page which waited goes on
        sound.unlink()
        self.start(url)  # a running section never stops for it

    def test_copy_is_whole_again_once_the_section_starts(self):
        self.before("reading")
        self.damage_copy("reading")
        self.assertIn(STEM, self.page("reading"))  # the library still has this revision
        self.edit("reading")
        self.assertIn(STEM, self.page("reading"))
        self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))

    def test_failed_start_of_reading_keeps_no_clock(self):
        self.before("reading")
        with patch.object(db.session, "commit", side_effect=OperationalError("", {}, Exception())):
            self.page("reading", 503)
        self.assertEqual(self.clock("reading"), (None, None))
        self.page("reading")


class UnprovenPaperTest(WebPaperTest):
    """W1: whatever is lost, answers are never marked against a paper which may be another one."""

    def test_answers_without_a_record_wait_for_a_teacher(self):
        for section in ("listening", "reading"):
            for how in HOW:
                with self.subTest(section=section, how=how):
                    self.fresh_sitting()
                    self.begin(section)
                    self.assertEqual(self.draft(section, {"1": "TRUE"}), 200)
                    self.lose_record()
                    self.edit(section)
                    self.collect(section, how)
                    self.assertEqual(self.score(section), (None, None))
                    with self.s.app.app_context():
                        kept = json.loads(getattr(self.row(), section + "_answers_json"))
                    self.assertEqual(kept, {"1": "TRUE"})
                    # The exam goes on.
                    self.page("reading" if section == "listening" else "writing")

    def detail(self):
        url = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
        page = self.s.teacher_client().get(url)
        self.assertEqual(page.status_code, 200)
        return page.get_data(as_text=True)

    def test_sections_after_a_lost_record_are_one_paper_each_and_the_teacher_knows(self):
        """Listening had fixed all papers. Without that record each later section fixes its own."""
        note = "单独固定"
        self.begin("listening")
        self.assertNotIn(note, self.detail())
        self.lose_record()
        for section in papers.SECTIONS:
            self.edit(section, "SECOND")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (None, None))  # not marked with the second one
        self.assertIn("SECOND", self.page("reading"))
        for section in ("reading", "writing"):
            self.edit(section, "THIRD")
        self.assertNotIn("THIRD", self.page("reading"))
        self.assertIn(note, self.detail())
        self.post("submit-reading", answers={"1": "FALSE"})
        self.assertEqual(self.score("reading"), (1, 1))  # as it was shown
        self.assertIn("THIRD", self.page("writing"))
        self.edit("writing", "FOURTH")
        self.assertNotIn("FOURTH", self.page("writing"))
        self.post("submit-writing", essay_task1="First.", essay_task2="Second.")
        with self.s.app.app_context():
            self.assertEqual(set(papers.versions(self.row())), {"reading", "writing"})
        page = self.detail()
        self.assertIn(note, page)
        self.assertIn('data-paper-check="listening"', page)

    def test_an_ordinary_sitting_has_no_such_note(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        self.assertNotIn("单独固定", self.detail())

    def test_lost_copy(self):
        for section in ("listening", "reading"):
            with self.subTest(section=section):
                self.fresh_sitting()
                self.begin(section)
                self.damage_copy(section)
                self.assertIn(STEM, self.page(section))  # the library still has this revision
                started = self.clock(section)
                self.edit(section)
                self.assertIn("已保存的答案和截止时间不变", self.page(section, 503))
                self.assertEqual(self.draft(section, {"1": "TRUE"}), 200)
                self.assertEqual(self.clock(section), started)
                self.assertTrue(self.submit(section)["pending_check"])
                self.assertEqual(self.score(section), (None, None))

    def test_lost_copy_is_still_marked_while_the_library_has_the_same_revision(self):
        self.begin("listening")
        self.damage_copy("listening")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_clock_does_not_start_when_the_papers_cannot_be_recorded(self):
        busy = OperationalError("INSERT", {}, Exception("database is locked"))
        for name, failure in (
            ("write", patch("services.mock_exam_paper_copy.bind", side_effect=busy)),
            ("binding", None),
            ("copies", None),
        ):
            with self.subTest(name):
                table = {"binding": MockExamBinding, "copies": MockExamPaperCopy}.get(name)
                url = self.s.listening_context()["start_url"]
                if table:
                    with self.s.app.app_context():
                        table.__table__.drop(db.engine)
                with failure or patch("builtins.id", id), self.assertLogs(level="ERROR"):
                    self.assertEqual(self.start(url, 503)["code"], "paper_not_kept")
                self.assertEqual(self.clock(), (None, None))
                with self.s.app.app_context():
                    self.assertEqual(self.row().current_section, "intro")
                    if table:
                        table.__table__.create(db.engine)
        self.start()
        self.edit("listening")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_reading_clock_waits_for_its_record_too(self):
        self.begin("listening")
        self.submit("listening")
        self.lose_record()
        busy = OperationalError("INSERT", {}, Exception("database is locked"))
        with patch("services.mock_exam_paper_copy.bind", side_effect=busy):
            with self.assertLogs(level="ERROR"):
                self.assertIn("还没有开始计时", self.page("reading", 503))
        self.assertEqual(self.clock("reading"), (None, None))
        self.assertIn(STEM, self.page("reading"))
        self.edit("reading")
        self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))

    def test_busy_database_is_not_taken_for_a_sitting_without_a_record(self):
        self.begin("listening")
        busy = OperationalError("SELECT", {}, Exception("database is locked"))
        with patch("services.mock_exam_paper_copy.binding", side_effect=busy):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(self.submit("listening", 503)["code"], "not_saved")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_teacher_checks_the_paper_and_marks_the_kept_answers(self):
        self.begin("reading")
        self.lose_record()
        self.submit("reading")
        teacher = self.s.teacher_client()
        detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
        url = detail + "/papers/reading/confirm"
        shown = teacher.get(detail).get_data(as_text=True)
        self.assertIn("阅读已交卷，还没有判分", shown)
        version = shown.split('data-version="')[1].split('"')[0]
        self.assertEqual(self.s.client.post(url, json={"version": version}).status_code, 302)
        self.edit("reading")  # not what the teacher looked at
        self.assertEqual(teacher.post(url, json={"version": version}).status_code, 409)
        self.assertEqual(self.score("reading"), (None, None))
        self.restore("reading")
        result = teacher.post(url, json={"version": version})
        self.assertEqual(result.get_json(), {"ok": True, "correct": 1, "total": 1})
        self.assertEqual(teacher.post(url, json={"version": version}).status_code, 409)
        self.edit("reading")
        shown = teacher.get(detail).get_data(as_text=True)
        self.assertIn(STEM, shown)
        self.assertNotIn("EDITED", shown)
        self.assertNotIn("还没有判分", shown)

    def rename(self, section, name):
        """The same question under another id, as after a new import of the paper."""
        path = self.s.paper(section)
        paper = json.loads(path.read_text())
        unit = paper["sections" if section == "listening" else "passages"][0]
        unit["groups"][0]["questions"][0]["id"] = name
        path.write_text(json.dumps(paper))
        return papers.digest(paper)

    def test_answers_under_another_name_are_not_taken_for_blank_ones(self):
        """The right answer used to be marked as an empty one: 0/1."""
        for section in ("listening", "reading"):
            with self.subTest(section=section):
                self.fresh_sitting()
                self.begin(section)
                self.lose_record()
                renamed = self.rename(section, "q1")
                self.submit(section)
                page = self.detail()
                self.assertNotIn("js-confirm-paper", page)
                self.assertIn("学生的 1 条作答记录里，有 1 条和现行试卷对不上", page)
                self.assertIn("作答「TRUE」存在题目标识「1」下，现行试卷没有这个标识", page)
                self.assertIn("现行试卷里没有作答记录的题：第 1 题", page)
                detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
                url, teacher = f"{detail}/papers/{section}/confirm", self.s.teacher_client()
                self.assertEqual(teacher.post(url, json={"version": renamed}).status_code, 409)
                self.assertEqual(self.score(section), (None, None))
                self.restore(section)
                page = self.detail()
                self.assertNotIn("对不上", page)
                version = page.split('data-version="')[1].split('"')[0]
                reply = teacher.post(url, json={"version": version}).get_json()
                self.assertEqual(reply, {"ok": True, "correct": 1, "total": 1})

    def test_teacher_is_not_offered_a_known_other_revision(self):
        self.begin("reading")
        self.damage_copy("reading")
        self.edit("reading")
        self.submit("reading")
        teacher = self.s.teacher_client()
        detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
        shown = teacher.get(detail).get_data(as_text=True)
        self.assertIn("请先在题库恢复原来的试卷", shown)
        self.assertNotIn("js-confirm-paper", shown)
        with self.s.app.app_context():
            wrong = papers.digest(json.loads(self.s.paper("reading").read_text()))
        url = detail + "/papers/reading/confirm"
        self.assertEqual(teacher.post(url, json={"version": wrong}).status_code, 409)
        self.restore("reading")
        self.assertIn("js-confirm-paper", teacher.get(detail).get_data(as_text=True))


class StartVersionTest(WebPaperTest):
    """W2 and W5: the clock starts for exactly the papers which the page displays."""

    def test_page_of_an_older_paper_cannot_start(self):
        for section in papers.SECTIONS:
            with self.subTest(section):
                self.fresh_sitting()
                url = self.s.listening_context()["start_url"]
                self.edit(section)
                refusal = self.start(url, 409)
                self.assertEqual(refusal["code"], "paper_changed")
                self.assertIn("还没有开始计时", refusal["error"])
                self.assertEqual(self.clock(), (None, None))
                self.start()
                self.submit("listening")
                self.assertEqual(self.score("listening"), (int(section != "listening"), 1))

    def test_start_without_a_version_is_refused(self):
        self.page("listening")
        self.assertEqual(self.post("start-listening", 409)["code"], "paper_changed")
        self.assertEqual(self.clock(), (None, None))

    def test_edit_before_listening_begins_is_used(self):
        self.page("listening")
        self.edit("listening")
        self.edit("reading")
        self.assertIn("EDITED", self.page("listening"))
        self.start()
        self.submit("listening")
        self.assertEqual(self.score("listening"), (0, 1))
        self.assertIn("EDITED", self.page("reading"))

    def test_second_page_of_another_version_does_not_change_a_started_sitting(self):
        older = self.s.listening_context()["start_url"]
        self.edit("listening")
        newer = self.s.listening_context()["start_url"]
        self.start(newer)
        clock = self.clock()
        self.assertEqual(self.start(older, 409)["code"], "page_outdated")
        self.start(newer)
        self.assertEqual(self.clock(), clock)
        self.submit("listening")
        self.assertEqual(self.score("listening"), (0, 1))

    def test_preview_that_finishes_late_changes_nothing(self):
        """Its request began before another page started the sitting with newer papers."""
        load, late = self.s.module._load_listening_test_payload, self.s.app.test_client()
        done = []

        def slow(test_id):
            paper = load(test_id)
            if not done:
                done.append(True)
                self.edit("listening")
                self.start()
            return paper

        with patch.object(self.s.module, "_load_listening_test_payload", side_effect=slow):
            self.assertIn(STEM, self.page("listening", client=late))
        self.submit("listening")
        self.assertEqual(self.score("listening"), (0, 1))

    def test_simultaneous_starts_fix_the_papers_once(self):
        url, results = self.s.listening_context()["start_url"], []
        gate = threading.Barrier(4)

        def run():
            client = self.s.app.test_client()
            gate.wait()
            results.append(client.post(url, json={}))

        threads = [threading.Thread(target=run) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual({r.status_code for r in results}, {200})
        self.assertEqual(len({r.get_json()["deadline_at"] for r in results}), 1)
        with self.s.app.app_context():
            self.assertEqual(MockExamBinding.query.count(), 1)

    def test_paper_withdrawn_after_the_preview(self):
        for section in papers.SECTIONS:
            with self.subTest(section):
                self.fresh_sitting()
                url = self.s.listening_context()["start_url"]
                self.s.paper(section).unlink()
                self.assertNotIn(STEM, self.page("listening", 404))
                self.assertEqual(self.start(url, 404)["code"], "paper_unavailable")
                self.assertEqual(self.clock(), (None, None))


class AnswerCorrectionTest(WebPaperTest):
    """W3: the corrections of the day are part of the paper, once and for all."""

    @staticmethod
    def corrected(answer):
        rules = {"synthetic-listening": {"questions": {"1": {"answer": answer}}}} if answer else {}
        return patch.object(corrections, "_load_answer_corrections", return_value=rules)

    def test_later_corrections_do_not_change_a_started_sitting(self):
        for before, after, expected in ((None, "FALSE", 1), ("FALSE", None, 0)):
            for how in HOW:
                with self.subTest(before=before, how=how):
                    self.fresh_sitting()
                    with self.corrected(before):
                        self.begin("listening")
                        self.draft("listening", {"1": "TRUE"})
                    with self.corrected(after):
                        self.collect("listening", how)
                        self.assertEqual(self.score("listening"), (expected, 1))

    def test_correction_between_page_and_start(self):
        with self.corrected(None):
            url = self.s.listening_context()["start_url"]
        with self.corrected("FALSE"):
            self.assertEqual(self.start(url, 409)["code"], "paper_changed")

    def test_ordinary_practice_uses_the_current_corrections(self):
        paper = exam_payload("listening")
        for answer, expected in ((None, 1), ("FALSE", 0)):
            with self.corrected(answer):
                self.assertEqual(
                    grade_listening_test_answers(paper, {"1": "TRUE"})["correct"], expected
                )
        self.assertEqual(paper, exam_payload("listening"))


if __name__ == "__main__":
    unittest.main()
