"""One student gets another paper: real routes, isolated databases, synthetic papers and people."""

import hashlib
import json
import re
import sqlite3
import tempfile
import threading
import time
import unittest
import wave
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.schema import CreateIndex, CreateTable

from models import (
    ExamIntegrityEvent,
    ExamIntegrityPolicy,
    ExamIntegrityState,
    MockExam,
    MockExamBinding,
    MockExamDuplicate,
    MockExamPaperCopy,
    MockExamReplacement,
    MockExamReview,
    MockExamSaveCount,
    MockExamSession,
    StudentProfile,
    Task,
    User,
    db,
)
from scripts.create_mock_exam_replacement_table import create_tables
from services import exam_integrity as integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_history as history
from services import mock_exam_paper_check as check
from services import mock_exam_recordings as recordings
from services import mock_exam_sitting as sitting
from services.recording_proof import LIST_VERSION, Transcript
from tests.arrival_race import Race
from tests.desktop_exam_fixture import checked
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_check import CASES, DAMAGE, damaged
from tests.test_mock_exam_paper_copy import STEM, WebPaperTest

NEW_STEM = "The other room has a window."
FLAG = "MOCK_EXAM_REPLACEMENT_ENABLED"
FRAME = b"\xff\xfb\x90\x00" + bytes(413)  # of an MP3 with 128 kbit/s: 1152 samples at 44100 Hz
FACTS = [c.name for c in MockExamSession.__table__.columns]


class ReplacementTest(WebPaperTest):
    """Student A sits the shared exam in a browser of their own, and so does student B."""

    def setUp(self):
        super().setUp()
        self.s.app.config[FLAG] = True
        self.s.app.static_folder = str(self.s.root / "static")
        self.recording = self.s.root / "static/listening/recording.wav"
        self.recording.parent.mkdir(parents=True)
        with wave.open(str(self.recording), "wb") as sound:
            sound.setparams((1, 2, 8000, 0, "NONE", ""))
            sound.writeframes(bytes(16000))
        checked(self.s.root / "static", self.recording.name)
        self.add_paper("listening", id="synthetic-listening", title=STEM, answer="TRUE")
        for kind in ("listening", "reading"):
            self.add_paper(kind)
        with self.s.app.app_context():
            db.session.add(StudentProfile(full_name="Synthetic Neighbour"))
            template = MockExam(
                name="Prepared spare",
                pincode="SPARE",
                listening_test_id="other-listening",
                reading_test_id="other-reading",
                writing_test_id="synthetic-writing",
                listening_minutes=31,
                reading_minutes=59,
                writing_minutes=58,
            )
            db.session.add(template)
            db.session.commit()
            self.template = template.id
        self.teacher = self.s.teacher_client()
        self.base = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"

    def add_paper(self, kind, id=None, title=NEW_STEM, answer="FALSE", **unit_data):
        paper = exam_payload(kind) | {"id": id or "other-" + kind}
        unit = paper["sections" if kind == "listening" else "passages"][0]
        unit.update({"audio": "recording.wav", **unit_data})
        unit["groups"][0]["questions"][0].update(title=title, answer=answer)
        self.s.paper(kind).with_name(paper["id"] + ".json").write_text(json.dumps(paper))

    def neighbour(self):
        client = self.s.app.test_client()
        reply = self.enter(client, "Synthetic Neighbour")
        self.assertEqual(reply.status_code, 200)
        url = reply.json["session_url"]
        return client, url, int(self.sitting(url.rsplit("/", 1)[1])["id"])

    def enter(self, client, name="Synthetic Student", exam=None, code="TEST1"):
        return client.post(
            f"/api/exam/{exam or self.s.exam_id}/start", json={"name": name, "pincode": code}
        )

    def sitting(self, token):
        with self.s.app.app_context():
            row = MockExamSession.query.filter_by(access_token=token).one()
            return {name: getattr(row, name) for name in FACTS}

    def old(self):
        return self.sitting(self.s.token)

    def panel(self, base=None, client=None):
        page = (client or self.teacher).get((base or self.base) + "/replace")
        self.assertEqual(page.status_code, 200)
        return page.get_data(as_text=True)

    def order(self, base=None, **data):
        page = self.panel(base)
        found = re.search(r'data-version="(\w+)" data-request="(\w+)"', page)
        self.assertIsNotNone(found, page)
        data = {"mode": "template", "template": self.template, "reason": "wrong paper", **data}
        return {"version": found[1], "request_id": found[2], **data}

    def send(self, order, status=200, base=None, client=None, **kwargs):
        reply = (client or self.teacher).post(
            (base or self.base) + "/replace", json=order, **kwargs
        )
        self.assertEqual(reply.status_code, status, reply.data)
        return reply.json

    def replace(self, base=None, **data):
        return self.send(self.order(base, **data), base=base)["replacement"]

    def refused(self, code, status=409, order=None):
        before = self.everything()
        reply = self.send(order or self.order(), status)
        self.assertEqual(reply["code"], code)
        self.assertEqual(self.everything(), before)
        return reply["error"]

    def everything(self):
        """All rows which a replacement could touch, and the composed papers on disk."""
        with self.s.app.app_context():
            tables = (
                MockExam,
                MockExamSession,
                MockExamReplacement,
                MockExamDuplicate,
                MockExamReview,
                ExamIntegrityPolicy,
                ExamIntegrityState,
                ExamIntegrityEvent,
            )
            rows = {
                model.__tablename__: db.session.execute(db.select(model.__table__)).all()
                for model in tables
            }
        return rows, sorted((self.s.root / "state").rglob("*.json"))

    def results(self, exam=None):
        page = self.teacher.get(f"/admin/mock-exams/{exam or self.s.exam_id}/sessions")
        self.assertEqual(page.status_code, 200)
        return page.get_data(as_text=True)

    def status(self, base=None):
        return self.teacher.get((base or self.base) + "/replacement").json["replacement"]

    def ask(self, client=None, api=None):
        return (client or self.s.client).get((api or self.s.api_url) + "/current").json

    def policy(self, exam, mode, leaves=3, seconds=60):
        with self.s.app.app_context():
            integrity.set_policy(exam, mode, max_leaves=leaves, max_hidden_seconds=seconds)

    def watching(self, page):
        found = re.search(r'id="mock-exam-watch">(.+?)</script>', page)
        return json.loads(found[1]) if found else None

    def assertAnnounced(self, page):
        config = self.watching(page)
        self.assertEqual(config["note"], "老师已为你更换试卷，原场不计成绩。准备好后再开始。")
        self.assertTrue(config["received_url"].endswith("/received"))

    def follow(self, client=None):
        """Where the browser of the student ends up from the old address."""
        page = (client or self.s.client).get(self.s.process_url, follow_redirects=True)
        return page.request.path, page.get_data(as_text=True), page.status_code

    def rename(self, name="Synthetic Student (moved)", again=False):
        with self.s.app.app_context():
            StudentProfile.query.filter_by(full_name="Synthetic Student").one().full_name = name
            if again:
                db.session.add(StudentProfile(full_name="Synthetic Student"))
            db.session.commit()
        return name

    def twin(self, name="Synthetic Student (moved)", bound=True, **facts):
        """A second sitting of the same student: entered under a new name, before profiles counted."""
        with self.s.app.app_context():
            old = db.session.get(MockExamSession, self.s.session_id)
            row = MockExamSession(
                exam_id=old.exam_id,
                student_name=name,
                student_profile_id=old.student_profile_id if bound else None,
                access_token=f"twin-{MockExamSession.query.count()}",
                **facts,
            )
            db.session.add(row)
            db.session.commit()
            return row.id

    def together(self, *calls):
        gate, results = threading.Barrier(len(calls)), [None] * len(calls)

        def run(index, call):
            gate.wait()
            results[index] = call()

        threads = [threading.Thread(target=run, args=pair) for pair in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        return results

    def counts(self, exams, sittings, records):
        with self.s.app.app_context():
            self.assertEqual(MockExam.query.count(), exams)
            self.assertEqual(MockExamSession.query.count(), sittings)
            self.assertEqual(MockExamReplacement.query.count(), records)

    def post_order(self, order):
        client = self.s.teacher_client()
        return lambda: client.post(self.base + "/replace", json=order)


class TransactionTest(ReplacementTest):
    def test_only_this_student_moves(self):
        client, url, other = self.neighbour()
        started = client.get(url + "/listening").get_data(as_text=True)
        context = json.loads(re.search(r"const examContext = (.+);", started)[1])
        self.assertEqual(client.post(context["start_url"], json={}).status_code, 200)
        self.begin("listening")
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        before, neighbour = self.old(), self.sitting(url.rsplit("/", 1)[1])
        link = self.replace()
        after = self.old()
        self.assertEqual(after.pop("status"), "replaced")
        self.assertEqual({k: v for k, v in before.items() if k != "status"}, after)
        self.assertEqual(self.sitting(url.rsplit("/", 1)[1]), neighbour)
        self.assertIn(STEM, client.get(url + "/listening").get_data(as_text=True))
        with self.s.app.app_context():
            shared, exam = (
                db.session.get(MockExam, self.s.exam_id),
                db.session.get(MockExam, link["exam_id"]),
            )
            row = db.session.get(MockExamSession, link["session_id"])
            self.assertEqual(shared.listening_test_id, "synthetic-listening")
            self.assertTrue(shared.is_active and shared.pincode == "TEST1")
            self.assertEqual(
                (exam.listening_test_id, exam.reading_test_id, exam.writing_test_id),
                ("other-listening", "other-reading", "synthetic-writing"),
            )
            self.assertEqual((exam.listening_minutes, exam.reading_minutes), (31, 59))
            self.assertEqual(exam.name, "Synthetic Integrity Exam（换卷）")
            self.assertNotIn(exam.pincode, ("TEST1", "SPARE"))
            self.assertEqual(row.student_profile_id, before["student_profile_id"])
            self.assertNotEqual(row.access_token, self.s.token)
            self.assertEqual((row.status, row.current_section), ("in_progress", "intro"))
            for section in ("listening", "reading", "writing"):
                self.assertIsNone(getattr(row, section + "_started_at"))
            record = MockExamReplacement.query.one()
            self.assertEqual(
                (record.old_session_id, record.new_session_id, record.created_by, record.reason),
                (self.s.session_id, row.id, self.s.teacher_id, "wrong paper"),
            )
            papers = json.loads(record.papers_json)
            self.assertEqual(papers["old"]["ids"]["listening"], "synthetic-listening")
            self.assertEqual(papers["new"]["ids"]["listening"], "other-listening")
            self.assertEqual(set(papers["old"]["papers"]), {"listening", "reading", "writing"})
            self.assertEqual(set(papers["new"]["papers"]), {"listening", "reading", "writing"})

    def test_same_request_and_double_click_replace_once(self):
        order = self.order()
        first = self.send(order)["replacement"]
        self.assertEqual(self.send(order)["replacement"], first)
        self.assertEqual(self.send({**order, "version": "0" * 24})["replacement"], first)
        self.assertEqual(self.status(), first)
        self.assertEqual(
            self.send({**order, "request_id": "0" * 32}, 409)["code"], "already_replaced"
        )
        base = f"/admin/mock-exams/{first['exam_id']}/sessions/{first['session_id']}"
        self.assertEqual(self.send(order, 409, base=base)["code"], "request_used")
        self.counts(exams=3, sittings=2, records=1)

    def test_two_teachers_and_repeated_clicks_at_the_same_time(self):
        one, two = self.order(), self.order()
        replies = self.together(*[self.post_order(o) for o in (one, one, two, two)])
        won = {r.json["replacement"]["session_id"] for r in replies if r.status_code == 200}
        self.assertEqual(len(won), 1, [r.data for r in replies])
        for reply in replies:
            if reply.status_code != 200:
                self.assertEqual(reply.json["code"], "already_replaced")
        self.counts(exams=3, sittings=2, records=1)

    def test_hand_in_and_replacement_at_the_same_time(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        order = self.order()
        essay = {"essay_task1": "First.", "essay_task2": "Second."}
        handed, replaced = self.together(
            lambda: self.s.client.post(self.s.api_url + "/submit-writing", json=essay),
            self.post_order(order),
        )
        self.assertNotEqual(handed.status_code == 200, replaced.status_code == 200)
        row = self.old()
        if handed.status_code == 200:
            self.assertIn(replaced.json["code"], ("submitted", "changed"))
            self.assertEqual(row["status"], "submitted")
            self.counts(exams=2, sittings=1, records=0)
        else:
            self.assertEqual(handed.json["code"], "replaced")
            self.assertEqual(row["status"], "replaced")
            self.assertIsNone(row["writing_submitted_at"])
            self.counts(exams=3, sittings=2, records=1)

    def test_progress_since_the_panel_was_opened(self):
        self.begin("listening")
        order = self.order()
        self.submit("listening")
        self.refused("changed", order=order)
        self.assertIn("听力已经交卷，换卷后这部分也不计成绩，需要整场重考。", self.panel())

    def test_nothing_remains_of_a_failed_attempt(self):
        """Every single write fails once: the old sitting goes on, and the retry succeeds."""
        order, failures = self.order(), 0
        with self.s.app.app_context():
            engine = db.engine
        for step in range(40):
            seen = []

            def fail(_conn, _cursor, statement, *_args, seen=seen, step=step):
                if statement.split()[0] in ("INSERT", "UPDATE"):
                    seen.append(statement)
                    if len(seen) == step + 1:
                        raise OperationalError(statement, {}, Exception("disk full"))

            before = self.everything()
            event.listen(engine, "before_cursor_execute", fail)
            try:
                reply = self.teacher.post(self.base + "/replace", json=order)
            finally:
                event.remove(engine, "before_cursor_execute", fail)
            if reply.status_code == 200:
                break
            failures += 1
            self.assertEqual((reply.status_code, reply.json["code"]), (503, "not_saved"))
            self.assertEqual(self.everything(), before)
        self.assertEqual(reply.status_code, 200)
        self.assertGreaterEqual(failures, 4)
        self.counts(exams=3, sittings=2, records=1)

    def test_commit_fails(self):
        order = self.order()
        before = self.everything()
        error = OperationalError("COMMIT", {}, Exception("locked"))
        with patch.object(db.session, "commit", side_effect=error):
            self.assertEqual(self.send(order, 503)["code"], "not_saved")
        self.assertEqual(self.everything(), before)
        self.assertIn(STEM, self.page("listening"))
        self.send(order)

    def test_replaced_again_and_again(self):
        first = self.replace()
        base = f"/admin/mock-exams/{first['exam_id']}/sessions/{first['session_id']}"
        self.refuse_unused(base)
        second = self.replace(base, mode="choose", form=self.form(listening="synthetic-listening"))
        self.assertEqual(self.status()["text"], "已再次换卷")
        self.assertTrue(second["exam_name"].endswith("（换卷 2）"))
        path, page, _status = self.follow()
        self.assertIn(f"/exam/{second['exam_id']}/session/", path)
        self.assertAnnounced(page)
        self.assertEqual(self.ask()["replaced"], True)

    def refuse_unused(self, base):
        """A dedicated exam is nobody's template."""
        exam = int(base.split("/")[3])
        self.assertNotIn(f'<option value="{exam}"', self.panel(base))
        reply = self.send(self.order(base, template=exam), 409, base=base)
        self.assertEqual(reply["code"], "paper")

    def form(self, listening="other-listening", reading="synthetic-reading", **extra):
        return {
            "listening_source": "existing",
            "listening_test_id": listening,
            "reading_source": "existing",
            "reading_test_id": reading,
            "writing_test_id": "synthetic-writing",
            "listening_minutes": "30",
            "reading_minutes": "60",
            "writing_minutes": "60",
            **extra,
        }

    def test_single_subject_with_the_rest_kept(self):
        form = self.form(reading_source="keep")
        form.pop("reading_test_id")
        link = self.replace(mode="choose", form=form)
        with self.s.app.app_context():
            exam = db.session.get(MockExam, link["exam_id"])
            self.assertEqual(exam.listening_test_id, "other-listening")
            self.assertEqual(exam.reading_test_id, "synthetic-reading")

    def test_unusable_choices(self):
        cases = {
            "same_papers": {"mode": "choose", "form": self.form(listening="synthetic-listening")},
            "sections": {"mode": "choose", "form": self.form(writing_test_id="")},
            "paper": {"mode": "choose", "form": self.form(listening="missing")},
        }
        for code, choice in cases.items():
            with self.subTest(code):
                self.refused(code, order=self.order(**choice))
        self.refused("paper", order=self.order(template=99))
        self.s.paper("reading").with_name("other-reading.json").unlink()
        self.refused("paper")
        for data in (
            {"mode": "other"},
            {"mode": "choose", "form": []},
            {"mode": "choose", "form": {"listening_source": {"a": 1}}},
            {"reason": "x" * 201},
            {"request_id": "../x"},
            {"version": None},
        ):
            with self.subTest(data):
                self.assertEqual(
                    self.teacher.post(
                        self.base + "/replace", json={**self.order(), **data}
                    ).status_code,
                    400,
                )

    def test_new_paper_can_be_shown_whole_and_marked(self):
        """The teacher learns which paper and what is wrong; the old sitting goes on."""
        for section, name in CASES:
            if section == "writing":
                continue
            with self.subTest(section=section, damage=name):
                path = self.s.paper(section).with_name(f"other-{section}.json")
                whole, paper = path.read_text(), damaged(section, name)
                self.addCleanup(path.write_text, whole)
                path.write_text(json.dumps(paper))
                chosen = self.form(**{section: f"other-{section}"})
                for order in ({}, {"mode": "choose", "form": chosen}):
                    error = self.refused("paper", order=self.order(**order))
                    self.assertIn("原场继续，没有任何改动", error)
                    self.assertIn(check.problem(section, paper) or "题图缺失", error)
                path.write_text(whole)
        self.replace()

    def test_new_essay_questions_can_be_shown(self):
        path = self.s.paper("writing").with_name("other-writing.json")
        for name in DAMAGE["writing"]:
            with self.subTest(name):
                path.write_text(json.dumps(damaged("writing", name)))
                form = self.form(writing_test_id="other-writing")
                self.refused("paper", order=self.order(mode="choose", form=form))

    def test_new_paper_has_every_recording_and_picture(self):
        self.begin("listening")
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        whole = self.recording.read_bytes()
        unserved = self.s.root / "state/assets/recording.wav"
        unserved.parent.mkdir(parents=True)
        unserved.write_bytes(whole)
        for name, damage in {
            "missing": self.recording.unlink,
            "empty": lambda: self.recording.write_bytes(b""),
            "no sound": lambda: self.recording.write_bytes(b"<html>404</html>" * 99),
            "cut off": lambda: self.recording.write_bytes(whole[: len(whole) // 2]),
        }.items():
            with self.subTest(name):
                damage()
                self.refused("paper")
                self.recording.write_bytes(whole)
        [group] = exam_payload("listening")["sections"][0]["groups"]
        for unit in (
            {"audio": ""},
            {"audio": None},
            {"audio": "https://elsewhere.invalid/a.mp3"},
            {"audio": "/elsewhere/a.mp3"},
            {"audio": "/practice/sprint/assets/recording.wav"},  # there, but not served
            {"groups": [group | {"img_local": "listening_tests/images/not-there.png"}]},
        ):
            with self.subTest(unit):
                self.add_paper("listening", **unit)
                self.refused("paper")
        self.add_paper("listening")
        self.assertEqual(self.draft("listening", {"1": "FALSE"}), 200)
        self.replace()

    def test_new_paper_can_only_start_where_papers_are_kept(self):
        order = self.order()
        for model in (MockExamPaperCopy, MockExamBinding):
            with self.subTest(model.__tablename__):
                with self.s.app.app_context():
                    model.__table__.drop(db.engine)
                self.refused("not_ready", 503, order=order)
                with self.s.app.app_context():
                    model.__table__.create(db.engine)
        self.send(order)

    def test_time_which_runs_out_while_waiting_for_the_writer(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        order = self.order()
        with self.s.app.app_context():
            path = db.engine.url.database
        self.s.expire("writing", 1)
        before, replies = self.everything(), []
        call = self.post_order(order)
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            thread = threading.Thread(target=lambda: replies.append(call()))
            thread.start()
            time.sleep(1.6)
            other.execute("ROLLBACK")
        thread.join(30)
        self.assertEqual((replies[0].status_code, replies[0].json["code"]), (409, "collecting"))
        self.assertEqual(self.everything(), before)
        self.post("submit-writing", essay_task1="First.", essay_task2="Second.")
        self.assertEqual(self.old()["status"], "submitted")

    def test_sittings_which_cannot_be_replaced(self):
        order = self.order()

        def unbind(row):
            row.student_profile_id = None

        self.change(unbind)
        self.refused("unbound", order=order)
        self.assertIn("没有绑定学生档案", self.panel())
        with self.s.app.app_context():
            profile = StudentProfile.query.filter_by(full_name="Synthetic Student").one().id
        self.change(lambda row: setattr(row, "student_profile_id", profile))
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        order = self.order()
        self.s.expire("writing")
        self.refused("collecting", order=order)
        self.post("submit-writing", essay_task1="First.", essay_task2="Second.")
        self.refused("submitted", order=order)
        self.assertIn("已经整场交卷", self.panel())

    def test_essays_which_never_arrived_do_not_block_it(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        self.s.expire("writing", -121)
        self.replace()
        reply = self.s.client.post(
            self.s.api_url + "/submit-writing", json={"essay_task1": "Late."}
        )
        self.assertEqual((reply.status_code, reply.json["code"]), (409, "replaced"))
        self.assertIsNone(self.old()["writing_submitted_at"])

    def test_time_is_up_in_an_exam_without_writing(self):
        with self.s.app.app_context():
            for number in (self.s.exam_id, self.template):
                db.session.get(MockExam, number).writing_test_id = None
            db.session.commit()
        self.begin("reading")
        order = self.order()
        self.s.expire("reading", -3600)
        self.refused("time_up", order=order)  # nothing is collected on the way
        self.assertIn("按已保存的答案收卷", self.panel())
        self.page("reading", 302)
        self.assertEqual(self.old()["status"], "submitted")
        self.refused("submitted", order=order)

    def test_permissions(self):
        order = self.order()
        with self.s.app.app_context():
            student = User(username="synthetic-pupil", role="student", password_hash="unused")
            db.session.add(student)
            db.session.commit()
            uid = student.id
        client = self.s.app.test_client()
        self.assertIn(client.get(self.base + "/replace").status_code, (302, 401))
        self.assertIn(client.post(self.base + "/replace", json=order).status_code, (302, 401))
        with client.session_transaction() as session:
            session.update(_user_id=str(uid), _fresh=True)
        for method, path in (
            ("get", "/replace"),
            ("get", "/replace/history"),
            ("post", "/replace"),
            ("get", "/replacement"),
            ("post", "/replacement/resend"),
        ):
            kwargs = {"json": order} if method == "post" else {}
            reply = getattr(client, method)(self.base + path, **kwargs)
            self.assertEqual(reply.status_code, 403, path)
        self.send(order, 403, headers={"Origin": "https://elsewhere.invalid"})
        reply = self.teacher.post(self.base + "/replace", data=order)
        self.assertEqual(reply.status_code, 415)
        wrong = self.base.replace(f"/{self.s.exam_id}/", f"/{self.template}/")
        self.assertEqual(self.teacher.get(wrong + "/replace").status_code, 404)
        self.counts(exams=2, sittings=1, records=0)


class ArrivalTest(Race, ReplacementTest):
    """What the student sent first is done first, whomever the database would serve first."""

    gate = (sitting, "begin_write")

    def setUp(self):
        super().setUp()
        self.begin("listening")
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        self.replacing = self.post_order(self.order())

    def save(self):
        url = self.s.api_url + "/draft/listening"
        return self.s.app.test_client().put(url, json={"answers": {"1": "FALSE"}})

    def answers(self):
        with self.s.app.app_context():
            row = db.session.get(MockExamSession, self.s.session_id)
            return row.status, json.loads(row.listening_answers_json)["1"]

    def test_answers_which_arrived_first_are_part_of_the_record(self):
        saved, replaced = self.race(self.save, self.replacing)
        self.assertEqual((saved.status_code, replaced.status_code), (200, 200))
        self.assertEqual(self.answers(), ("replaced", "FALSE"))

    def test_a_replacement_which_was_first(self):
        replaced, saved = self.race(self.replacing, self.save)
        self.assertEqual((replaced.status_code, saved.status_code), (200, 409))
        self.assertEqual(saved.json["code"], "replaced")
        self.assertEqual(self.answers(), ("replaced", "TRUE"))

    def test_a_second_click_which_had_to_wait(self):
        """Nothing was replaced yet when it arrived. It gets the outcome of the first one."""
        replies = self.race(self.replacing, self.replacing)
        self.assertEqual([reply.status_code for reply in replies], [200, 200])
        self.assertEqual(replies[0].json, replies[1].json)
        self.counts(exams=3, sittings=2, records=1)

    def test_an_exam_which_was_handed_in_first(self):
        self.submit("listening")
        self.page("reading")
        self.submit("reading")
        self.page("writing")
        url, essays = self.s.api_url + "/submit-writing", {"essay_task1": "One.", "essay_task2": ""}
        client, order = self.s.app.test_client(), self.post_order(self.order())
        handed, replaced = self.race(lambda: client.post(url, json=essays), order)
        self.assertEqual((handed.status_code, replaced.status_code), (200, 409))
        self.assertEqual(self.answers()[0], "submitted")

    def test_nobody_waits_for_long(self):
        before = self.everything()
        with patch.object(arrivals, "WAIT", 0.2):
            saved, replaced = self.race(self.save, self.replacing)
        self.assertEqual((saved.status_code, replaced.status_code), (200, 503))
        self.assertEqual(replaced.json["code"], "not_saved")
        self.assertEqual(self.answers(), ("in_progress", "FALSE"))
        self.assertEqual(self.everything()[1], before[1])
        self.assertEqual(self.replacing().status_code, 200)

    def test_answers_which_the_database_was_too_busy_to_take(self):
        busy = OperationalError("", {}, Exception("database is locked"))
        with patch.object(sitting, "begin_write", side_effect=busy):
            self.assertEqual(self.save().status_code, 503)
        self.assertEqual(self.answers(), ("in_progress", "TRUE"))
        self.assertEqual(self.replacing().status_code, 200)
        self.assertEqual(self.answers(), ("replaced", "FALSE"))

    def test_essays_which_the_database_was_too_busy_to_take(self):
        self.submit("listening")
        self.page("reading")
        self.submit("reading")
        self.page("writing")
        order = self.post_order(self.order())
        url, essays = self.s.api_url + "/save-writing-draft", {"essay_task2": "Two words."}
        busy = OperationalError("", {}, Exception("database is locked"))
        with patch.object(sitting, "begin_write", side_effect=busy):
            self.assertEqual(self.s.client.post(url, json=essays).status_code, 503)
        self.assertEqual(order().status_code, 200)
        old = self.old()
        self.assertEqual((old["status"], old["writing_essay_task2"]), ("replaced", "Two words."))


class RecordingTest(ReplacementTest):
    """The new paper takes a recording only when it is one which was checked, byte for byte."""

    def refuses(self, reason):
        clock = self.clock()
        error = self.refused("paper")
        self.assertIn("听力第 1 部分的录音" + reason, error)
        self.assertIn("原场继续，没有任何改动", error)
        self.assertEqual(self.old()["status"], "in_progress")
        self.assertEqual(self.clock(), clock)
        self.assertEqual(self.draft("listening", {"1": "FALSE"}), 200)

    def test_cut_or_exchanged_recording_keeps_the_old_sitting(self):
        """An MP3 without a frame count: each half of it is a valid recording of its own."""
        raw = FRAME * 200
        song = self.recording.with_name("plain.mp3")
        song.write_bytes(raw)
        self.add_paper("listening", audio=song.name)
        self.begin("listening")
        self.refuses(recordings.UNCHECKED)
        self.listed(song, len(raw))
        for name, other in {
            "second half is missing": FRAME * 100,
            "last frame is missing": FRAME * 199,
            "one byte is different": raw[:-1] + b"1",
            "another recording": self.recording.read_bytes(),
        }.items():
            with self.subTest(name):
                song.write_bytes(other)
                self.refuses("和核验过的原件不一致")
        song.write_bytes(raw)
        self.replace()

    def listed(self, path, size, seconds=5.2):
        row = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        row |= {"bytes": size, "seconds": seconds}
        content = {"schema_version": LIST_VERSION}
        content["recordings"] = {"listening/" + path.name: [row]}
        (self.s.root / recordings.LIST).write_text(json.dumps(content))

    def test_without_a_list_nothing_is_taken_for_whole(self):
        path = self.s.root / recordings.LIST
        whole = path.read_text()
        content = json.loads(whole)
        self.begin("listening")
        for name, damage in {
            "lost": path.unlink,
            "unreadable": lambda: path.write_text("{"),
            "another shape": lambda: path.write_text(json.dumps(content | {"recordings": [1]})),
            "empty": lambda: path.write_text(json.dumps(content | {"recordings": {}})),
            "by earlier rules": lambda: path.write_text(
                json.dumps(content | {"schema_version": 1})
            ),
        }.items():
            with self.subTest(name):
                damage()
                self.refuses(recordings.UNCHECKED)
                path.write_text(whole)
        self.replace()

    def test_imported_recording_is_checked_by_its_name(self):
        """Weekly parts are named after the content of the download. See also
        test_mock_exam_imported_recordings."""
        raw = FRAME * 200
        folder = self.s.root / "state/assets"
        folder.mkdir(parents=True)
        song = folder / (hashlib.sha256(raw).hexdigest() + ".mp3")
        song.write_bytes(raw[: len(raw) // 2])
        spoken = [{"en_text": "Synthetic.", "start_time": 0, "end_time": 5000}]
        self.add_paper("listening", audio="/practice/sprint/assets/" + song.name, transcript=spoken)
        self.begin("listening")
        self.refuses("和核验过的原件不一致")
        song.write_bytes(raw)
        with self.s.app.app_context():
            length = recordings.seconds(song, Transcript(5, True))
            self.assertAlmostEqual(length, 200 * 1152 / 44100, places=2)
        self.replace()

    def test_panel_marks_papers_which_wait_for_a_check(self):
        """The teacher sees it before choosing. Nothing has to be sent and refused first."""
        self.add_paper("listening", id="waiting-listening", audio="waiting.wav")
        self.recording.with_name("waiting.wav").write_bytes(self.recording.read_bytes())
        ids = ("other-listening", "waiting-listening")
        catalog = {
            "listening": lambda: [{"id": name, "label": "Paper " + name} for name in ids],
            "reading": list,
            "writing": list,
        }
        self.s.app.extensions["mock_exam_catalog"] = catalog
        self.begin("listening")
        hint = "核验前不能用来换卷"
        panel = self.panel()
        self.assertIn("Paper waiting-listening · 录音待核<", panel)
        self.assertIn("Paper other-listening<", panel)
        self.assertIn(hint, panel)
        checked(self.s.root / "static", "waiting.wav")
        panel = self.panel()
        self.assertNotIn("录音待核", panel)
        self.assertNotIn(hint, panel)


class StudentTest(ReplacementTest):
    def test_open_pages_learn_of_it_and_lead_on(self):
        for section in ("process", "listening", "reading"):
            with self.subTest(section):
                self.assertEqual(self.ask(), {"ok": True, "replaced": False})
        self.begin("reading")
        page = self.page("reading")
        self.assertEqual(
            self.watching(page),
            {"current_url": self.s.api_url + "/current", "received_url": None, "note": ""},
        )
        self.replace()
        answer = self.ask()
        self.assertTrue(answer["replaced"])
        self.assertEqual(answer["next_url"], f"/practice/mock-exams/{self.s.session_id}/current")
        path, page, status = self.follow()
        self.assertEqual(status, 200)
        self.assertNotIn(self.s.token, path)
        self.assertAnnounced(page)
        new = self.sitting(path.rsplit("/", 1)[1])
        self.assertEqual((new["current_section"], new["listening_started_at"]), ("intro", None))
        self.assertEqual(self.status()["state"], "waiting")  # a page served is not a page seen

    def statements(self, call):
        seen = []

        def note(_conn, _cursor, statement, *_args):
            seen.append(statement)

        with self.s.app.app_context():
            engine = db.engine
        event.listen(engine, "before_cursor_execute", note)
        try:
            self.assertEqual(call().status_code, 200)
        finally:
            event.remove(engine, "before_cursor_execute", note)
        return seen

    def test_every_page_of_an_exam_asks_and_that_is_cheap(self):
        def watched(url):
            page = self.s.client.get(url).get_data(as_text=True)
            return self.watching(page)["current_url"] == self.s.api_url + "/current"

        self.assertTrue(watched(self.s.process_url))
        self.begin("listening")
        self.assertTrue(watched(self.s.process_url + "/listening"))
        self.submit("listening")
        for section in ("", "/reading"):
            self.assertTrue(watched(self.s.process_url + section), section)
        self.submit("reading")
        self.assertTrue(watched(self.s.process_url + "/writing"))
        asked = self.statements(lambda: self.s.client.get(self.s.api_url + "/current"))
        self.assertEqual(len(asked), 1, asked)
        self.assertTrue(asked[0].startswith("SELECT"))

    def test_old_pages_and_late_requests_change_nothing(self):
        self.begin("reading")
        self.replace()
        before = self.everything()
        for path in ("", "/listening", "/reading", "/writing", "/result", "/review"):
            reply = self.s.client.get(self.s.process_url + path)
            self.assertIn(reply.status_code, (302, 404), path)
            self.assertNotIn(b"synthetic", reply.data)
        self.assertEqual(self.draft("reading", {"1": "TRUE"}), 409)
        for path, data in (
            ("start-listening", {}),
            ("submit-listening", {"answers": {"1": "TRUE"}}),
            ("submit-reading", {"answers": {"1": "TRUE"}}),
            ("save-writing", {"essay_task1": "Late."}),
            ("submit-writing", {"essay_task1": "Late."}),
        ):
            reply = self.s.client.post(f"{self.s.api_url}/{path}", json=data)
            self.assertIn(reply.status_code, (404, 405, 409), path)
        self.s.expire("reading")  # the clock of a void sitting collects nothing either
        self.s.client.get(self.s.process_url + "/reading")
        self.assertIsNone(self.old()["reading_submitted_at"])
        with self.s.app.app_context():
            row = db.session.get(MockExamSession, self.s.session_id)
            row.reading_deadline_at = next(
                r.reading_deadline_at
                for r in before[0]["mock_exam_session"]
                if r.id == self.s.session_id
            )
            db.session.commit()
        self.assertEqual(self.everything(), before)

    def test_new_sitting_runs_from_listening_to_the_end(self):
        self.begin("reading")
        self.replace()
        path = self.follow()[0]
        self.s.process_url, self.s.token = path, path.rsplit("/", 1)[1]
        self.s.api_url = f"/api{path}"
        self.s.session_id = self.sitting(self.s.token)["id"]
        self.assertIn(NEW_STEM, self.page("listening"))
        self.start()
        self.assertEqual(self.post("submit-listening", answers={"1": "FALSE"})["ok"], True)
        self.assertIn(NEW_STEM, self.page("reading"))
        self.post("submit-reading", answers={"1": "FALSE"})
        self.page("writing")
        self.post("submit-writing", essay_task1="First.", essay_task2="Second.")
        self.assertEqual((self.score("listening"), self.score("reading")), ((1, 1), (1, 1)))
        self.assertEqual(self.sitting(self.s.token)["status"], "submitted")

    def test_received_only_once_the_page_reports_it(self):
        self.replace()
        path = self.follow()[0]
        api = f"/api{path}"
        self.assertEqual(self.status()["text"], "已换卷，等待学生接收")
        sent = self.teacher.post(self.base + "/replacement/resend", json={}).json["replacement"]
        self.assertEqual((sent["sent_count"], sent["state"]), (2, "waiting"))
        self.assertEqual(self.s.client.post(self.s.api_url + "/received", json={}).status_code, 409)
        self.assertEqual(self.status()["state"], "waiting")
        self.assertEqual(self.s.client.post(api + "/received", json={}).status_code, 200)
        first = self.status()
        self.assertEqual(first["text"], "学生已收到")
        self.assertTrue(first["received_at"])
        self.assertEqual(self.s.client.post(api + "/received", json={}).status_code, 200)
        self.assertEqual(self.status(), first)
        reply = self.teacher.post(self.base + "/replacement/resend", json={})
        self.assertEqual(reply.status_code, 409)
        context = self.s.client.get(path + "/listening").get_data(as_text=True)
        start = json.loads(re.search(r"const examContext = (.+);", context)[1])["start_url"]
        self.assertEqual(self.s.client.post(start, json={}).status_code, 200)
        self.assertEqual(self.status()["text"], "已开始")

    def test_teacher_sees_that_the_new_paper_cannot_start(self):
        """The recording was there when the paper was replaced, and is lost before the start."""
        self.assertIsNone(self.replace()["trouble"])
        self.assertIsNone(self.status()["trouble"])
        whole = self.recording.read_bytes()
        for damage in (self.recording.unlink, lambda: self.recording.write_bytes(whole[:99])):
            damage()
            trouble = self.status()["trouble"]
            self.assertRegex(trouble, "听力第 1 部分的录音(缺失|和核验过的原件不一致)")
            self.assertIn("还没有开始计时", trouble)
            self.assertIn(json.dumps(trouble), self.panel())
            self.recording.write_bytes(whole)
        self.assertIsNone(self.status()["trouble"])
        path = self.s.paper("listening").with_name("other-listening.json")
        text = path.read_text()
        path.unlink()
        self.assertIn("还没有开始计时", self.status()["trouble"])
        path.write_text(text)
        process = self.follow()[0]
        page = self.s.client.get(process + "/listening").get_data(as_text=True)
        start = json.loads(re.search(r"const examContext = (.+);", page)[1])["start_url"]
        self.recording.unlink()
        reply = self.s.client.post(start, json={})
        self.assertEqual((reply.status_code, reply.json["code"]), (503, "recording_missing"))
        self.recording.write_bytes(whole)
        self.assertEqual(self.s.client.post(start, json={}).status_code, 200)
        self.recording.unlink()
        self.assertIsNone(self.status()["trouble"])  # it runs, and the proctoring page takes over

    def test_knowing_the_old_address_or_the_class_passcode_is_not_enough(self):
        self.begin("listening")
        link = self.replace()
        stranger = self.s.app.test_client()
        path, page, status = self.follow(stranger)
        self.assertEqual((path, status), (self.s.process_url, 410))
        self.assertIn("这一场已经换卷", page)
        with self.s.app.app_context():
            new = db.session.get(MockExamSession, link["session_id"])
            secrets = (new.access_token, new.exam.pincode)
        answer = self.ask(stranger)
        self.assertEqual(answer["next_url"], self.s.process_url)
        for secret in secrets:
            self.assertNotIn(secret, page + json.dumps(answer))
        reply = stranger.get(f"/practice/mock-exams/{self.s.session_id}/current")
        self.assertNotIn("/exam/", reply.location)
        reply = self.enter(stranger)
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "exam_replaced"))
        # The student's own browser proved itself when it entered the old sitting.
        reply = self.enter(self.s.client)
        self.assertEqual(reply.status_code, 200)
        self.assertIn(secrets[0], reply.json["session_url"])

    def test_dedicated_entry_is_for_this_student_only(self):
        link = self.replace()
        client = self.s.app.test_client()
        for name in ("Synthetic Neighbour",):
            reply = self.enter(client, name, link["exam_id"], link["pincode"])
            self.assertEqual((reply.status_code, reply.json["error"]), (409, "exam_reserved"))
        reply = self.enter(client, exam=link["exam_id"], code=link["pincode"])
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(
            self.sitting(reply.json["session_url"].rsplit("/", 1)[1])["id"], link["session_id"]
        )
        with self.s.app.app_context():
            self.assertEqual(MockExamSession.query.filter_by(exam_id=link["exam_id"]).count(), 1)

    def sittings(self, exam):
        with self.s.app.app_context():
            return MockExamSession.query.filter_by(exam_id=exam).count()

    def test_a_new_name_does_not_open_a_second_sitting(self):
        link, name = self.replace(), self.rename()
        reply = self.enter(self.s.app.test_client(), name)
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "exam_replaced"))
        reply = self.enter(self.s.client, name)
        self.assertEqual(reply.status_code, 200)
        token = reply.json["session_url"].rsplit("/", 1)[1]
        self.assertEqual(self.sitting(token)["id"], link["session_id"])
        reply = self.enter(self.s.app.test_client(), name, link["exam_id"], link["pincode"])
        self.assertEqual(reply.json["session_url"].rsplit("/", 1)[1], token)
        self.assertEqual((self.sittings(self.s.exam_id), self.sittings(link["exam_id"])), (1, 1))

    def test_a_new_name_keeps_an_ordinary_sitting(self):
        name = self.rename(again=True)
        reply = self.enter(self.s.app.test_client(), name)
        self.assertEqual(reply.json["session_url"], self.s.process_url)
        # Whoever is called so now is not handed the sitting of the other student.
        reply = self.enter(self.s.app.test_client())
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "student_name_taken"))
        self.assertEqual(self.sittings(self.s.exam_id), 1)
        self.assertIn("student_name_taken:", self.s.client.get(f"/exam/{self.s.exam_id}").text)

    def test_a_second_sitting_from_before_is_not_the_one_which_counts(self):
        link, name = self.replace(), self.rename()
        self.twin(name)
        reply = self.enter(self.s.client, name)
        token = reply.json["session_url"].rsplit("/", 1)[1]
        self.assertEqual(self.sitting(token)["id"], link["session_id"])

    def test_several_sittings_in_force_are_left_to_the_teacher(self):
        """P1-3: replacing one of them would leave two which count."""
        self.begin("listening")
        self.assertEqual(self.draft("listening", {"1": "TRUE"}), 200)
        order, name = self.order(), self.rename()
        for status in ("in_progress", "submitted"):
            with self.subTest(status):
                number = self.twin(name, status=status)
                error = self.refused("several", order=order)
                for part in (
                    "2 个有效场次",
                    f"Synthetic Student（场次 {self.s.session_id}，进行中）",
                    f"{name}（场次 {number}，{'进行中' if status == 'in_progress' else '已交卷'}）",
                    "原场继续，没有任何改动",
                ):
                    self.assertIn(part, error)
                page = self.panel()
                self.assertIn(error, page)
                self.assertNotIn("data-replace-form", page)
                base = f"/admin/mock-exams/{self.s.exam_id}/sessions/{number}"
                self.assertNotIn("data-replace-form", self.panel(base))
                self.assertEqual(self.results().count("同一学生还有另一个有效场次"), 2)
                self.assertEqual(self.draft("listening", {"1": "FALSE"}), 200)
                with self.s.app.app_context():
                    db.session.delete(db.session.get(MockExamSession, number))
                    db.session.commit()
        self.assertNotIn("同一学生还有另一个有效场次", self.results())
        self.replace()

    def test_second_sitting_which_appears_while_waiting_for_the_writer(self):
        order = self.order()
        call, replies = self.post_order(order), []
        with self.s.app.app_context():
            path = db.engine.url.database
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            thread = threading.Thread(target=lambda: replies.append(call()))
            thread.start()
            time.sleep(1.2)
            names = [c[1] for c in other.execute("PRAGMA table_info(mock_exam_session)")]
            new = {"id": "NULL", "student_name": "'Renamed'", "access_token": "'twin'"}
            values = ", ".join(new.get(name, name) for name in names)
            other.execute(
                f"INSERT INTO mock_exam_session SELECT {values} FROM mock_exam_session WHERE id = ?",
                (self.s.session_id,),
            )
            before = self.everything()
            other.execute("COMMIT")
        thread.join(30)
        self.assertEqual((replies[0].status_code, replies[0].json["code"]), (409, "several"))
        after = self.everything()
        self.assertEqual(self.old()["status"], "in_progress")
        self.assertEqual(len(after[0]["mock_exam_session"]), 2)
        for table in ("mock_exam", "mock_exam_replacement"):
            self.assertEqual(before[0][table], after[0][table])
        self.assertEqual(before[1], after[1])

    def test_an_earlier_replacement_counts_among_them(self):
        """The new sitting is in an exam of its own. The leftover one is still the same student's."""
        link, name = self.replace(), self.rename()
        number = self.twin(name)
        for exam, one in ((self.s.exam_id, number), (link["exam_id"], link["session_id"])):
            with self.subTest(exam=exam):
                page = self.panel(f"/admin/mock-exams/{exam}/sessions/{one}")
                self.assertIn("2 个有效场次", page)
                self.assertNotIn("data-replace-form", page)

    def test_a_sitting_without_profile_under_the_present_name_is_not_ignored(self):
        name = self.rename()
        order = self.order()
        number = self.twin(name, bound=False)
        self.assertIn(
            f"{name}（场次 {number}，进行中，未绑定档案）", self.refused("several", order=order)
        )

    def test_replaced_sittings_and_other_students_do_not_count(self):
        self.neighbour()
        link = self.replace()
        base = f"/admin/mock-exams/{link['exam_id']}/sessions/{link['session_id']}"
        self.assertIn("data-replace-form", self.panel(base))

    def test_present_name_leads_to_the_sitting_entered_under_it(self):
        """As before profiles counted: whoever wrote in the second sitting goes on there."""
        name = self.rename()
        number = self.twin(name)
        reply = self.enter(self.s.app.test_client(), name)
        self.assertEqual(self.sitting(reply.json["session_url"].rsplit("/", 1)[1])["id"], number)
        self.assertEqual(self.sittings(self.s.exam_id), 2)

    def test_first_entries_at_the_same_time_share_one_sitting(self):
        entries = [
            lambda c=self.s.app.test_client(): self.enter(c, "Synthetic Neighbour")
            for _ in range(4)
        ]
        replies = self.together(*entries)
        self.assertEqual([r.status_code for r in replies], [200] * 4)
        self.assertEqual(len({r.json["session_url"] for r in replies}), 1)

    def test_same_name_later_is_somebody_else(self):
        link = self.replace()
        self.rename(again=True)
        client = self.s.app.test_client()
        reply = self.enter(client, exam=link["exam_id"], code=link["pincode"])
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "exam_reserved"))
        reply = self.enter(client)
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "student_name_taken"))

    def test_desk_announces_it_until_it_arrives(self):
        self.assertNotIn("arrival", self.s.client.get("/api/practice/mock-exams").json)
        self.replace()
        listing = self.s.client.get("/api/practice/mock-exams").json
        self.assertEqual(
            listing["arrival"]["url"], f"/practice/mock-exams/{self.s.session_id}/current"
        )
        page = self.s.client.get(listing["arrival"]["url"], follow_redirects=True)
        self.assertEqual(page.status_code, 200)
        self.s.client.post(f"/api{page.request.path}/received", json={})
        self.assertNotIn("arrival", self.s.client.get("/api/practice/mock-exams").json)
        self.assertNotIn(
            "arrival", self.s.app.test_client().get("/api/practice/mock-exams").json or {}
        )

    def test_without_the_switch_pages_do_not_ask_but_void_stays_void(self):
        self.replace()
        self.s.app.config[FLAG] = False
        self.assertEqual(self.send(self.order_unchecked(), 403)["code"], "disabled")
        path, page, _status = self.follow()
        self.assertAnnounced(page)  # still needed for the receipt
        self.assertIn("已换卷 · 不计成绩", self.results())
        client, url, number = self.neighbour()
        self.assertNotIn("mock-exam-watch", client.get(url).get_data(as_text=True))
        own = re.search(rf'<tr id="session-{number}".+?</tr>', self.results(), re.S)[0]
        self.assertNotIn("data-replace=", own)

    def order_unchecked(self):
        return {
            "mode": "template",
            "template": self.template,
            "version": "0" * 24,
            "request_id": "1" * 32,
        }


class RecordTest(ReplacementTest):
    """What the teacher sees, and what no longer counts."""

    def test_void_sitting_is_in_no_statistic(self):
        self.begin("reading")
        self.submit("reading")
        link = self.replace()
        page = self.results()
        self.assertIn("共 0 人作答", page)
        self.assertIn("已换卷 · 不计成绩", page)
        self.assertNotRegex(page, r"\d/\d")
        index = self.teacher.get("/admin/mock-exams").get_data(as_text=True)
        self.assertIn("换卷专用：Synthetic Student", index)
        detail = self.teacher.get(self.base).get_data(as_text=True)
        self.assertIn("已换卷 · 不计成绩。", detail)
        self.assertIn(STEM, detail)  # kept for the record
        new = self.teacher.get(link["results_url"] + f"/{link['session_id']}")
        self.assertIn("这是换卷后的新场", new.get_data(as_text=True))
        with self.s.app.app_context():
            self.assertEqual(MockExamReview.query.count(), 0)

    def test_paper_without_a_record_is_not_marked_afterwards(self):
        self.begin("listening")
        self.lose_record()
        self.edit("listening")
        self.submit("listening")
        self.replace()
        row = self.old()
        self.assertIsNone(row["listening_total"])
        self.assertNotIn("待确认试卷", self.results())
        reply = self.teacher.post(self.base + "/paper/listening", json={"version": "x"})
        self.assertNotEqual(reply.status_code, 200)
        self.assertEqual(self.old(), row)

    def test_hints_tell_done_opened_and_unknown_apart(self):
        self.begin("reading")  # listening handed in, reading open
        self.replace()
        papers = self.teacher.get(self.base + "/replace/history").json["papers"]
        self.assertIn("synthetic-listening", papers["listening"])
        self.assertNotIn("曾打开", papers["listening"]["synthetic-listening"])
        self.assertIn("曾打开", papers["reading"]["synthetic-reading"])
        self.assertNotIn("other-reading", papers["reading"])

    def test_hints_never_come_from_a_namesake(self):
        """Another student of the same name did the spare papers, in a mock exam and as homework."""
        with self.s.app.app_context():
            twin = StudentProfile(full_name="Synthetic Student")
            db.session.add(twin)
            db.session.flush()
            homework = {"student_name": twin.full_name, "category": "synthetic", "status": "done"}
            for number, owner in enumerate((twin.id, None)):  # and one which names nobody
                db.session.add(
                    Task(
                        date="2026-12-0" + str(number + 1),
                        practice_student_id=owner,
                        reading_test_id="other-reading",
                        **homework,
                    )
                )
                exam = MockExam(
                    name="Earlier",
                    pincode="EARLY",
                    listening_test_id="other-listening",
                    reading_test_id="other-reading",
                )
                db.session.add(exam)
                db.session.flush()
                db.session.add(
                    MockExamSession(
                        exam_id=exam.id,
                        student_name=twin.full_name,
                        student_profile_id=owner,
                        access_token="earlier" + str(number),
                        listening_submitted_at=datetime(2026, 12, 1),
                        reading_submitted_at=datetime(2026, 12, 1),
                    )
                )
            db.session.commit()
            number = twin.id
        self.begin("reading")
        papers = self.teacher.get(self.base + "/replace/history").json["papers"]
        self.assertEqual(set(papers["listening"]), {"synthetic-listening"})
        self.assertEqual(set(papers["reading"]), {"synthetic-reading"})
        with self.s.app.app_context():
            known = history.contacts(db.session.get(StudentProfile, number))
        self.assertEqual(set(known["reading"]), {"other-reading"})


class ProctorTest(ReplacementTest):
    def test_rules_get_stricter_never_looser(self):
        self.policy(self.s.exam_id, "enforce", leaves=2, seconds=50)
        self.policy(self.template, "monitor", leaves=1, seconds=5)
        self.s.login()
        link = self.replace()
        with self.s.app.app_context():
            policy = integrity.read_policy(link["exam_id"])
            self.assertEqual(
                (policy["mode"], policy["max_leaves"], policy["max_hidden_seconds"]),
                ("enforce", 2, 50),
            )
            self.assertEqual(integrity.read_policy(self.s.exam_id)["max_leaves"], 2)

    def state(self, **values):
        with self.s.app.app_context():
            row = ExamIntegrityState.query.filter_by(session_ref=str(self.s.session_id)).first()
            if row is None:
                row = ExamIntegrityState(
                    exam_kind=integrity.KIND,
                    exam_ref=str(self.s.exam_id),
                    session_ref=str(self.s.session_id),
                )
                db.session.add(row)
            for name, value in values.items():
                setattr(row, name, value)
            db.session.commit()
            return row.id

    def test_open_questions_come_first(self):
        self.policy(self.s.exam_id, "enforce")
        now = datetime.utcnow()
        order = self.order()
        self.state(is_locked=True)
        self.refused("locked", order=order)
        self.assertIn("已锁定", self.panel())
        self.state(is_locked=False, device_conflict_at=now)
        self.refused("device", order=order)
        number = self.state(device_conflict_at=None)
        with self.s.app.app_context():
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
        self.refused("gap", order=order)
        self.state(exempt=True)
        link = self.send(order)["replacement"]
        with self.s.app.app_context():  # an exemption was for the old sitting
            states = integrity.admin_states(link["exam_id"], [link["session_id"]])
            self.assertFalse(states.get(str(link["session_id"]), {}).get("exempt"))

    def test_an_absence_under_way_is_counted_first(self):
        self.policy(self.s.exam_id, "enforce", leaves=2)
        self.begin("reading")
        page = "web-page"
        away = datetime.utcnow() - timedelta(seconds=20)
        self.state(
            current_page_id=page,
            current_section="reading",
            hidden_at=away,
            hidden_page_id=page,
            hidden_section="reading",
            last_seen_at=away,
            leave_count=1,
        )
        order = self.order()
        self.assertEqual(self.send(order, 409)["code"], "locked")
        self.assertEqual(self.old()["status"], "in_progress")
        old = f"/admin/mock-exams/{self.s.exam_id}/integrity"
        row = self.teacher.get(old + "/data").json["rows"][0]
        self.assertEqual((row["leave_count"], row["is_locked"]), (2, True))
        events = self.teacher.get(f"{old}/sessions/{row['id']}/events").json["events"]
        self.assertEqual([e["type"] for e in events[:2]], ["locked", "leave"])
        self.assertEqual(round(events[1]["duration_seconds"]), 20)
        self.assertEqual(self.send(order, 409)["code"], "locked")  # and nothing twice
        again = self.teacher.get(f"{old}/sessions/{row['id']}/events").json["events"]
        self.assertEqual(again, events)
        reply = self.teacher.post(f"{old}/sessions/{row['id']}/unlock", json={})
        self.assertEqual(reply.status_code, 200)
        self.send(order)

    def test_a_short_absence_under_way_stays_on_record(self):
        self.policy(self.s.exam_id, "enforce", leaves=3)
        self.begin("reading")
        away = datetime.utcnow() - timedelta(seconds=20)
        self.state(
            current_page_id="web-page",
            current_section="reading",
            hidden_at=away,
            hidden_page_id="web-page",
            hidden_section="reading",
            last_seen_at=away,
        )
        self.replace()
        old = f"/admin/mock-exams/{self.s.exam_id}/integrity"
        row = self.teacher.get(old + "/data").json["rows"][-1]
        self.assertEqual((row["status"], row["leave_count"]), ("replaced", 1))
        self.assertIsNone(row["hidden_at"])

    def test_proctor_keeps_the_student_in_sight(self):
        self.policy(self.s.exam_id, "enforce")
        self.state(leave_count=1)
        before = self.everything()[0]["exam_integrity_event"]
        self.neighbour()
        link = self.replace()
        data = self.teacher.get(f"/admin/mock-exams/{self.s.exam_id}/integrity/data").json
        self.assertTrue(data["replacing"])
        rows = {row["id"]: row for row in data["rows"]}
        self.assertEqual(data["rows"][-1]["id"], self.s.session_id)
        self.assertEqual(rows[self.s.session_id]["status"], "replaced")
        self.assertEqual(rows[self.s.session_id]["leave_count"], 1)
        moved = rows[link["session_id"]]
        self.assertEqual(moved["base"], f"/admin/mock-exams/{link['exam_id']}/integrity")
        self.assertEqual(moved["mode"], "enforce")
        reply = self.teacher.post(moved["base"] + f"/sessions/{moved['id']}/exempt", json={})
        self.assertEqual(reply.status_code, 200)
        old = f"/admin/mock-exams/{self.s.exam_id}/integrity/sessions/{self.s.session_id}"
        for action in ("unlock", "exempt", "reset-device", "confirm-gap"):
            self.assertEqual(self.teacher.post(f"{old}/{action}", json={}).status_code, 409)
        events = self.teacher.get(old + "/events").json["events"]
        self.assertEqual(len(events), len(before) + 1)
        self.assertEqual(events[0]["type"], "replaced")

    def test_no_reports_for_a_void_sitting(self):
        self.policy(self.s.exam_id, "enforce")
        self.begin("listening")
        self.replace()
        before = self.everything()
        for path in ("/integrity/state", "/integrity/event"):
            method = self.s.client.get if path.endswith("state") else self.s.client.post
            method(self.s.api_url + path, **({} if path.endswith("state") else {"json": {}}))
        self.assertEqual(self.everything(), before)


class InstallationTest(ReplacementTest):
    def test_before_the_migration_and_with_it(self):
        with self.s.app.app_context():
            db.session.remove()
            MockExamReplacement.__table__.drop(db.engine)
            arrangement._INSTALLED.clear()
            path = Path(db.engine.url.database)
        self.begin("reading")
        self.assertIn(STEM, self.page("reading"))
        self.assertEqual(self.enter(self.s.client).status_code, 200)
        self.assertEqual(self.s.client.get("/api/practice/mock-exams").status_code, 200)
        self.assertEqual(self.ask()["replaced"], False)
        for url in ("/admin/mock-exams", f"/admin/mock-exams/{self.s.exam_id}/sessions", self.base):
            self.assertEqual(self.teacher.get(url).status_code, 200, url)
        order = self.order()
        self.assertEqual(self.send(order, 503)["code"], "not_installed")
        create_tables(path)
        create_tables(path)
        self.send(order)

    def test_script_matches_the_models(self):
        table, *others = (
            model.__table__ for model in (MockExamReplacement, MockExamDuplicate, MockExamSaveCount)
        )
        with self.s.app.app_context():
            wanted = [CreateTable(table), *map(CreateIndex, table.indexes)]
            wanted += map(CreateTable, others)
            wanted = [str(ddl.compile(db.engine)).strip() for ddl in wanted]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "app.db"
            with self.assertRaises(ValueError):
                create_tables(path)
            self.assertFalse(path.exists())
            made = create_tables(path, dry_run=True)
            self.assertFalse(path.exists())
            self.assertEqual([s.replace("IF NOT EXISTS ", "") for s in made], wanted)
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE keep (id INTEGER)")
            create_tables(path)
            with closing(sqlite3.connect(path)) as conn:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        self.assertLessEqual({"keep", table.name, *(other.name for other in others)}, names)
