"""Only run in the private D1.7 export with the synthetic correction index."""

import html
import json
import re
import sqlite3
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from api import desktop_exam as routes
from models import (
    ExamIntegrityEvent,
    ExamIntegrityPolicy,
    ExamIntegrityState,
    MockExam,
    MockExamBinding,
    MockExamPaperCopy,
    MockExamReview,
    MockExamSession,
    StudentProfile,
    db,
)
from services import desktop_exam_guard as guard
from services import exam_integrity as service
from services import mock_exam_paper_copy as copies
from services import mock_exam_recordings as recordings
from tests import desktop_exam_fixture as fixture
from tests.arrival_race import Race
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB, _DesktopCase


class Exam(Race, _DesktopCase):
    gate = (routes, "begin_write")

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(self.app.config, self.config("desktop_keys")))
        self.l, self.r = fixture.papers(Path(self.app.static_folder))
        with self.app.app_context():
            student = StudentProfile.query.filter_by(user_id=self.ids["both"]).one()
            self.exam, self.sid = fixture.seed(student.id)
            self.engine = db.engine
        self.addCleanup(self.clean_exam)
        self.path = "/practice/desktop/exams/" + str(self.sid)
        self.client = self.signed_in("both")
        self.owner = self.read(self.client, "/api/practice/identity").json["owner_key"]
        self.headers = {
            **DESKTOP_MARKERS,
            "Origin": LAB,
            "X-Practice-Owner": self.owner,
            "X-Desktop-Device": "a" * 32,
        }
        self.section = "listening"

    def clean_exam(self):
        with self.app.app_context():
            for model in (ExamIntegrityEvent, ExamIntegrityState, ExamIntegrityPolicy):
                model.query.filter_by(exam_ref=str(self.exam)).delete()
            MockExamReview.query.filter_by(session_id=self.sid).delete()
            MockExamBinding.query.filter_by(session_id=self.sid).delete()
            MockExamSession.query.filter_by(id=self.sid).delete()
            MockExam.query.filter_by(id=self.exam).delete()
            db.session.commit()

    def post(self, action, status=200, headers=None, client=None, **body):
        res = (client or self.client).post(
            f"{self.path}/{self.section}/{action}",
            json={"page": "b" * 32, **body},
            base_url=LAB,
            headers=headers or self.headers,
        )
        self.assertEqual(res.status_code, status, (action, res.json and res.json.get("error")))
        return res.json

    def prepare(self, **kwargs):
        return self.post("prepare", pledge=True, sound=self.section == "listening", **kwargs)

    def start(self):
        proof = self.prepare()["proof"]
        return self.post("start", proof=proof)

    def finish_audio(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.listening_started_at -= timedelta(seconds=49)
            db.session.commit()
        self.post("complete")

    def reading(self):
        self.start()
        self.finish_audio()
        self.post("submit", answers={"q11": "Monday", "q13,q14": "A,C"})
        self.section = "reading"
        return self.start()

    def send(self, kind, t, delay=0, **extra):
        return self.post("event", type=kind, client_ts=t, queued_ms=delay, **extra)["guard"]

    def test_read_only_device_owner_channel_and_stage(self):
        sql = []

        def record(_conn, _cursor, statement, *args):
            sql.append(statement.split()[0].upper())

        event.listen(self.engine, "before_cursor_execute", record)
        try:
            self.read(self.client, "/api/practice/mock-exams")
            self.read(self.client, self.path, 200, self.headers)
            self.read(self.client, self.path, 403)
            self.read(self.client, self.path + "?x", 403, self.headers)
            self.read(
                self.signed_in("desktop"),
                self.path,
                403,
                {**DESKTOP_MARKERS, "X-Desktop-Device": "a" * 32},
            )
            self.assertEqual(self.client.get(self.path, headers=self.headers).status_code, 404)
        finally:
            event.remove(self.engine, "before_cursor_execute", record)
        self.assertFalse(set(sql) & {"INSERT", "DELETE", "UPDATE", "REPLACE"})
        self.post("start", 409, proof="none")
        self.post("prepare", 400, sound=False, pledge=True)
        self.post("prepare", 400, sound=True, pledge=False)
        self.prepare(status=400, headers={**self.headers, "Origin": "https://invalid.invalid"})
        self.prepare(status=403, headers={**self.headers, "X-Practice-Owner": "changed"})
        self.section = "reading"
        self.prepare(status=409)
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)

    def test_policy_media_and_projection(self):
        for mode in ("off", "monitor", "enforce"):
            with self.app.app_context():
                service.set_policy(self.exam, mode)
            if mode != "enforce":
                self.assertEqual(self.prepare(status=409)["error"], mode)
        audio = self.path + "/listening/audio/"
        self.read(self.client, audio + "1", 403, self.headers)
        p = Path(self.app.static_folder) / "listening/synth-4.wav"
        raw = p.read_bytes()
        p.unlink()
        self.prepare(status=409)
        p.write_bytes(raw)
        proof = self.prepare()["proof"]
        self.post("start", 409, proof=proof + "x")
        start = self.post("start", proof=proof)
        self.assertEqual(self.post("start", proof=proof)["deadline"], start["deadline"])
        self.assertEqual(self.post("resume")["started"], start["started"])
        for forbidden in (
            "answer_sentences",
            "transcript",
            "analysis",
            "Monday",
            "harbour",
            "private",
            "access_token",
            "pincode",
            "April",
        ):
            self.assertNotIn(forbidden, json.dumps(start))
        self.read(self.client, audio + "2", 403, self.headers)
        self.read(self.client, audio + "1", 403, {**self.headers, "X-Desktop-Device": "d" * 32})
        response = self.read(self.client, audio + "1", 206, {**self.headers, "Range": "bytes=0-3"})
        self.assertEqual(response.data, b"RIFF")
        response.close()
        self.post("complete", 409)
        self.assertEqual(self.post("submit", 409, answers={})["error"], "audio_in_progress")
        self.post("save", 409, answers={"unknown": "a"})
        self.post("save", 409, answers={"q11": True})
        self.read(self.client, "/api/practice/tasks", 409)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS=""):
            self.post("submit", 403, answers={})
            self.read(self.client, audio + "1", 403, self.headers)

    # -- the teacher stops the exam ----------------------------------------------------------
    def let(self, active):
        """What the button at the exam does. False: the teacher stops it."""
        with self.app.app_context():
            db.session.get(MockExam, self.exam).is_active = active
            db.session.commit()

    def shown(self):
        """(what the app holds its window by, whether the exam is stopped, the section)."""
        page = self.read(self.client, self.path, 200, self.headers)
        text = re.search(r"data-exam='([^']*)'", page.get_data(as_text=True))[1]
        data = json.loads(html.unescape(text))
        return page.headers.get("X-Desktop-Exam"), data.get("stopped", False), data["section"]

    def on_the_desk(self):
        found = self.read(self.client, "/api/practice/mock-exams").json["sessions"]
        return next(row["desktop_exam"] for row in found if row["id"] == self.sid)

    def entrance(self):
        page = self.client.get("/practice/desktop/", base_url=LAB, headers=DESKTOP_MARKERS)
        return page.location or page.status_code

    def assert_goes_on(self, answers):
        """The section which runs, with all that belongs to it. Nothing else is open meanwhile."""
        self.assertEqual(self.shown(), ("active", False, self.section))
        self.assertEqual(self.post("resume")["section"], self.section)
        self.assertFalse(self.send("heartbeat", 1)["is_locked"])
        self.assertIn("saved", self.post("save", answers=answers))
        self.assertEqual(self.entrance(), self.path)
        self.read(self.client, "/api/practice/tasks", 409)

    def assert_waits(self):
        """The section which comes next. Its clock does not start, and the student may leave."""
        self.assertEqual(self.shown(), ("finished", True, self.section))
        for action, body in (
            ("prepare", {"pledge": True, "sound": self.section == "listening"}),
            ("start", {"proof": "none"}),
            ("event", {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}),
        ):
            self.assertEqual(self.post(action, 409, **body)["error"], "exam_inactive")
        self.assertEqual(self.on_the_desk(), "stopped")
        self.assertEqual(self.entrance(), 200)
        self.read(self.client, "/api/practice/tasks")
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertIsNone(getattr(row, self.section + "_started_at"))

    def test_a_stopped_exam_goes_on_with_the_section_which_runs(self):
        """As in the browser. The next one waits until the teacher opens the exam again."""
        self.start()
        self.let(False)
        self.assert_goes_on({"q11": "Monday"})
        self.read(self.client, self.path + "/listening/audio/1", 200, self.headers).close()
        self.finish_audio()
        done = self.post("submit", answers={"q11": "Monday", "q13,q14": "A,C"})
        self.assertEqual((done["next"], done["auto"]), ("reading", False))
        self.section = "reading"
        self.assert_waits()
        page = self.read(self.client, self.path, 200, self.headers).get_data(as_text=True)
        self.assertIn('<a id="leave" href="/practice/desktop/" hidden>', page)  # until it is told
        self.let(True)
        self.assertEqual(self.shown(), ("active", False, "reading"))
        self.assertEqual(self.entrance(), self.path)
        self.start()
        self.let(False)
        self.assert_goes_on({"q1": "April"})
        self.assertEqual(self.post("submit", answers={"q1": "April"})["next"], "finished")
        self.assertEqual(self.shown(), ("finished", False, "finished"))
        self.assertEqual(self.on_the_desk(), "finished")
        self.assertEqual(self.reading_score(), 1)

    def test_a_stopped_exam_is_collected_at_the_deadline(self):
        self.reading()
        self.post("save", answers={"q1": "April"})
        self.let(False)
        self.pass_deadline()
        self.assertEqual(self.entrance(), self.path)  # also when the app was closed meanwhile
        self.assertEqual(self.shown()[0], "active")
        self.assertEqual(self.post("expire"), {"ok": True, "next": "finished", "auto": True})
        self.assertEqual(self.reading_score(), 1)
        self.assertEqual(self.entrance(), 200)

    def password_forms(self):
        """Use the same student and sitting as the installed app."""
        from uuid import uuid4

        from models import AuditLogEntry, User
        from tests.test_student_passwords import Form

        student_id, staff_id = self.ids["both"], self.ids["teacher"]
        original, new, staff = (uuid4().hex for _ in range(3))
        with self.app.app_context():
            student = db.session.get(User, student_id)
            student.set_password(original)
            db.session.get(User, staff_id).set_password(staff)
            student.student_profile.primary_teacher_id = staff_id
            profile = student.student_profile.id
            db.session.commit()

        def clean():
            with self.app.app_context():
                AuditLogEntry.query.filter_by(
                    entity_type="student_web_password", entity_id=student_id
                ).delete()
                db.session.commit()

        self.addCleanup(clean)
        web = self.signed_in("both", base="http://localhost")
        teacher = self.signed_in("teacher", base="http://localhost")
        change = "/student/password"
        reset = f"/teacher/student-passwords/{profile}/reset"
        mine = dict(Form(web.get(change)).hidden, current_password=original,
                    new_password=new, confirm_password=new)
        theirs = dict(Form(teacher.get(reset)).hidden, current_password=staff)
        return (lambda: web.post(change, data=mine),
                lambda: teacher.post(reset, data=theirs))

    def test_password_changes_wait_for_collection_without_disturbing_saves(self):
        from services import student_passwords

        change, reset = self.password_forms()
        self.start()
        self.let(False)
        for request in (change, reset):
            refused = request()
            self.assertEqual(refused.status_code, 409)
            self.assertIn("请在收卷后重试", refused.text)
        self.let(True)
        self.post("save", answers={"q11": "Monday"})
        self.finish_audio()
        self.post("submit", answers={"q11": "Monday"})
        self.assertEqual(reset().status_code, 409)
        self.section = "reading"
        self.start()
        self.post("save", answers={"q1": "April"})
        self.pass_deadline()
        self.assertEqual(change().status_code, 409)
        with self.app.app_context():
            self.assertEqual(student_passwords.latest(self.ids["both"]), (0, None))
            self.assertIsNone(db.session.get(MockExamSession, self.sid).reading_submitted_at)
        self.post("expire")
        self.assertEqual(self.reading_score(), 1)
        self.assertEqual(change().status_code, 302)

    def test_admin_reset_cannot_interrupt_a_live_desktop_paper(self):
        from uuid import uuid4

        from models import User

        self.start()
        with self.app.app_context():
            db.session.get(User, self.ids["teacher"]).role = User.ROLE_ADMIN
            db.session.commit()
        admin = self.signed_in("teacher", base="http://localhost")
        response = admin.post(f"/api/users/{self.ids['both']}/password",
                              json={"new_password": uuid4().hex})
        self.assertEqual(response.status_code, 409)
        self.assertIn("请在收卷后重试", response.json["error"])
        self.post("save", answers={"q11": "Monday"})

    def test_abandoned_expired_paper_allows_recovery_without_auto_collection(self):
        from tests.test_student_passwords import Form

        _, reset = self.password_forms()
        self.reading()
        self.pass_deadline()
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at -= timedelta(hours=1)
            row.reading_started_at -= timedelta(hours=1)
            db.session.commit()
        self.assertTrue(Form(reset()).temporary)
        refused = self.client.post(
            self.path + "/reading/expire", json={"page": "b" * 32}, base_url=LAB, headers=self.headers
        )
        self.assertEqual(refused.status_code, 401)
        self.assertEqual(refused.json["error"], "login_required")
        self.assertEqual(refused.headers.get("X-Desktop-Exam"), "login_required")
        reopened = self.read(self.client, self.path, 401, self.headers)
        self.assertEqual(reopened.headers.get("X-Desktop-Exam"), "login_required")
        self.assertIn("完全退出学习桌", reopened.text)
        self.assertNotIn("data-exam=", reopened.text)
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).reading_submitted_at)

    def test_reset_wins_if_it_commits_before_the_start_takes_the_writer(self):
        _, reset = self.password_forms()
        proof, begin = self.prepare()["proof"], routes.begin_write

        def after_reset():
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertEqual(pool.submit(reset).result(timeout=10).status_code, 200)
            return begin()

        with patch.object(routes, "begin_write", after_reset):
            self.post("start", 403, proof=proof)
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)

    def test_a_stopped_exam_does_not_begin(self):
        proof = self.prepare()["proof"]
        self.let(False)
        self.assert_waits()
        self.assertEqual(self.post("start", 409, proof=proof)["error"], "exam_inactive")
        self.let(True)
        self.post("start", proof=proof)

    def test_stopped_while_the_start_waits_for_the_database(self):
        """The teacher was first."""
        proof, begin = self.prepare()["proof"], routes.begin_write

        def after_the_teacher():
            with closing(sqlite3.connect(self.engine.url.database)) as other:
                other.execute("UPDATE mock_exam SET is_active = 0 WHERE id = ?", (self.exam,))
                other.commit()
            return begin()

        with patch.object(routes, "begin_write", after_the_teacher):
            self.assertEqual(self.post("start", 409, proof=proof)["error"], "exam_inactive")
        self.assert_waits()

    def test_reject_writing_inactive_and_invalid(self):
        for field, value, status in (
            ("writing_test_id", "any", 403),
            ("is_active", False, 409),
            ("listening_test_id", "toefl_1", 403),
        ):
            with self.app.app_context():
                row = db.session.get(MockExam, self.exam)
                previous = getattr(row, field)
                setattr(row, field, value)
                db.session.commit()
            self.prepare(status=status)
            with self.app.app_context():
                row = db.session.get(MockExam, self.exam)
                setattr(row, field, previous)
                db.session.commit()

    def test_listening_warning_reading_lock_unlock_relock_exempt(self):
        self.start()
        # Give synthetic queued events real room inside the subject clock.
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.listening_started_at -= timedelta(seconds=5)
            db.session.commit()
        self.send("hidden", 1, 3000)
        self.assertFalse(self.send("visible", 2)["is_locked"])
        self.finish_audio()
        self.post("submit", answers={})
        self.section = "reading"
        self.start()
        self.offline(12)
        self.send("blur", 3)
        self.send("hidden", 4, 80)
        self.assertFalse(self.send("visible", 5)["is_locked"])
        self.send("copy_blocked", 6, signal="cut")
        self.send("paste_blocked", 7, signal="drop")
        self.post(
            "event",
            400,
            type="paste_blocked",
            signal="paste",
            text="test",
            client_ts=8,
            queued_ms=0,
        )
        self.send("hidden", 9, 3200)
        self.post("save", 409, answers={})
        state = self.send("visible", 10)
        self.assertTrue(state["is_locked"])
        self.assertEqual(self.send("visible", 10)["leave_count"], 2)
        self.post("resume", 409)
        self.post("submit", 409, answers={"q1": "April"})
        with self.app.app_context():
            service.admin_action(self.exam, self.sid, "unlock")
        self.post("resume")
        self.send("hidden", 11, 3200)
        self.assertTrue(self.send("visible", 12)["is_locked"])
        with self.app.app_context():
            service.admin_action(self.exam, self.sid, "exempt")
        self.assertTrue(self.post("resume")["guard"]["exempt"])
        self.post("save", answers={"q1": "April"})
        self.send("hidden", 13, 3100)
        self.assertFalse(self.send("visible", 14)["is_locked"])

    def test_reset_conflict_and_rebind(self):
        self.start()
        other = {**self.headers, "X-Desktop-Device": "c" * 32}
        for action in ("save", "submit"):
            self.assertEqual(
                self.post(action, 409, headers=other, answers={})["error"], "device_conflict"
            )
        with self.app.app_context():
            self.assertEqual(service.student_state(self.exam, self.sid)["device_conflict_count"], 2)
            service.admin_action(self.exam, self.sid, "reset-device")
        self.post("resume", 409, headers=other)
        self.prepare(headers=other)
        self.post("resume", headers=other)
        self.post("resume", 409)

    def test_expire_locked_collect_only_saved(self):
        self.reading()
        self.post("save", answers={"q1": "April"})
        self.offline(6)
        self.send("hidden", 10, 3000)
        self.send("visible", 11)
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_started_at = datetime.utcnow() - timedelta(minutes=61)
            row.reading_deadline_at = datetime.utcnow() - timedelta(seconds=1)
            db.session.commit()
        self.assertTrue(self.post("submit", answers={"q2": "copper"})["auto"])
        self.post("expire")
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(json.loads(row.reading_answers_json), {"q1": "April"})
            self.assertEqual((row.listening_correct, row.reading_correct), (3, 1))
            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(), 1)

    def test_late_requests_are_readonly_receipt_probes(self):
        self.start()
        self.finish_audio()
        for section, destination in (("listening", "reading"), ("reading", "finished")):
            self.section = section
            if section == "reading":
                self.start()
            self.post("submit", answers={})
            for action, body in [
                ("event", dict(type="heartbeat", client_ts=1, queued_ms=0)),
                ("resume", {}),
                ("save", dict(answers={"q1": "April"})),
            ]:
                self.assertEqual(self.post(action, **body), dict(ok=True, next=destination))

    def test_concurrent_submission_one_grade(self):
        from services import mock_exam_runtime as runtime

        self.reading()
        clients = [self.signed_in("both") for _ in range(4)]

        def send(c):
            return self.post("submit", client=c, answers={"q1": "April"})["next"]

        with (
            patch.object(
                runtime, "grade_objective_section", wraps=runtime.grade_objective_section
            ) as count,
            ThreadPoolExecutor(4) as pool,
        ):
            self.assertEqual(list(pool.map(send, clients)), ["finished"] * 4)
            self.assertEqual(count.call_count, 1)
        self.post("submit", answers={})
        with self.app.app_context():
            self.assertEqual(db.session.get(MockExamSession, self.sid).reading_correct, 1)
            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(), 1)
        self.assertIn(b"April", self.read(self.client, self.path, 200, self.headers).data)

    def test_disable_missing_tables_and_temporary_failure(self):
        with patch.dict("os.environ", EXAM_INTEGRITY_DISABLED="1"):
            self.assertEqual(self.prepare(status=409)["error"], "off")
        with patch(
            "services.exam_integrity._append_events",
            side_effect=OperationalError("unavailable", {}, None),
        ):
            self.assertEqual(self.prepare(status=503)["error"], "integrity_unavailable")
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)
            self.assertFalse(ExamIntegrityState.query.filter_by(session_ref=str(self.sid)).count())
        proof = self.prepare()["proof"]
        with self.app.app_context():
            service.set_policy(self.exam, "monitor")
        self.assertEqual(self.post("start", 409, proof=proof)["error"], "monitor")
        with self.app.app_context():
            service.set_policy(self.exam, "enforce")
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)
        self.start()

    def test_figures_and_changed_revision(self):
        path = Path(self.app.static_folder) / "reading_tests" / (self.r["id"] + ".json")
        asset = path.parent / "images" / "synthetic.png"
        asset.parent.mkdir()
        asset.write_bytes(b"synthetic-only-asset")
        self.r["passages"][0]["content"]["images"] = [
            dict(url="reading_tests/images/synthetic.png", after_paragraph=0)
        ]
        path.write_text(json.dumps(self.r))
        data = self.reading()
        self.assertEqual(data["units"][0]["figures"], [{"index": 1, "after_paragraph": 0}])
        response = self.read(self.client, self.path + "/reading/image/1", 200, self.headers)
        self.assertEqual(response.data, asset.read_bytes())
        response.close()
        # A later edit, even one which drops the figure, never reaches this sitting.
        asset.unlink()
        self.edit_reading()
        self.read(self.client, self.path + "/reading/image/1", 403, self.headers)
        self.post("save", answers={"q1": "April"})
        resumed = self.post("resume")
        self.assertEqual(resumed["units"], data["units"])
        self.assertEqual(resumed["answers"], {"q1": "April"})
        self.assertEqual(self.post("submit", answers={"q1": "April"})["next"], "finished")
        self.assertEqual(self.reading_score(), 1)

    def figure(self, where="figure"):
        """The reading paper needs one image, in its text or in a question group."""
        folder = Path(self.app.static_folder) / "reading_tests"
        asset = folder / "images" / "synthetic.png"
        asset.parent.mkdir(exist_ok=True)
        self.addCleanup(asset.unlink, missing_ok=True)
        asset.write_bytes(b"synthetic-only-asset")
        passage, name = self.r["passages"][0], "reading_tests/images/synthetic.png"
        if where == "figure":
            passage["content"]["images"] = [dict(url=name, after_paragraph=0)]
        else:
            passage["groups"][0]["img_local"] = name
        (folder / (self.r["id"] + ".json")).write_text(json.dumps(self.r))
        return asset

    def reading_waits(self, action="prepare", **body):
        reply = self.post(action, 409, **body)
        self.assertEqual(reply["error"], "material_unavailable")
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual((row.reading_started_at, row.reading_deadline_at), (None, None))

    def test_every_section_looks_for_its_resources_before_its_first_start(self):
        """P1-4: listening fixed both papers, and an image of the second one is gone since."""
        for where in ("figure", "group"):
            with self.subTest(where):
                asset = self.figure(where)
                self.start()
                self.finish_audio()
                self.post("submit", answers={})
                self.section = "reading"
                whole = asset.read_bytes()
                asset.unlink()
                pledge = {"pledge": True, "sound": False}
                self.reading_waits(**pledge)
                asset.write_bytes(b"")
                self.reading_waits(**pledge)
                asset.write_bytes(whole)
                proof = self.prepare()["proof"]
                asset.unlink()
                self.reading_waits("start", proof=proof)
                asset.write_bytes(whole)
                self.post("start", proof=proof)
                response = self.read(self.client, self.path + "/reading/image/1", 200, self.headers)
                response.close()
                # From here on the clock runs, and nothing may hold back the answers.
                asset.unlink()
                self.post("resume")
                self.post("submit", answers={"q1": "April"})
                self.assertEqual(self.reading_score(), 1)
                self.again()

    def again(self):
        self.clean_exam()
        with self.app.app_context():
            student = StudentProfile.query.filter_by(user_id=self.ids["both"]).one()
            self.exam, self.sid = fixture.seed(student.id)
        self.l, self.r = fixture.papers(Path(self.app.static_folder))
        self.path = "/practice/desktop/exams/" + str(self.sid)
        self.section = "listening"

    def test_kept_paper_which_cannot_be_marked_does_not_start(self):
        self.start()
        self.finish_audio()
        self.post("submit", answers={})
        self.section = "reading"
        broken = json.loads(json.dumps(self.r))
        broken["passages"][2]["groups"][0]["questions"][0]["title"] = ""
        broken["passages"][2]["groups"][0].update(collect="", table=None)
        with self.app.app_context():  # as fixed before papers were inspected
            version = copies.keep("reading", broken)
            db.session.get(MockExamBinding, self.sid).reading_version = version
            db.session.commit()
        self.reading_waits(pledge=True, sound=False)

    def test_paper_whose_answers_this_page_cannot_send_does_not_start(self):
        """The check of the web page, and the same one for the controls of this page."""

        def numbered(options):  # this page sends the key, the web page the title
            for number, option in enumerate(options, 1):
                option["key"] = str(number)

        def groups(number):
            return self.l["sections"][number - 1]["groups"]

        damages = {
            "one question is lost": lambda: groups(4)[-1]["questions"].pop(),
            "only this page sends the keys": lambda: numbered(
                groups(2)[1]["collect_option"]["list"]
            ),
            "options of a reading paper": lambda: groups(2)[0]["questions"][0].update(
                answer="A", options=[{"key": k, "text": "Choice " + k} for k in "ABC"]
            ),
            "image is an object": lambda: groups(1)[0].update(img_local={"source": "map.png"}),
            "same id twice": lambda: groups(1)[0]["questions"][0].update(id="q11"),
        }
        path = Path(self.app.static_folder) / f"listening_tests/{self.l['id']}.json"
        for name, damage in damages.items():
            with self.subTest(name):
                self.l, self.r = fixture.papers(Path(self.app.static_folder))
                self.prepare()
                damage()
                path.write_text(json.dumps(self.l))
                self.assertEqual(self.prepare(status=409)["error"], "material_unavailable")
                with self.app.app_context():
                    row = db.session.get(MockExamSession, self.sid)
                    self.assertIsNone(row.listening_started_at)

    def test_recording_which_is_not_the_checked_one_does_not_start_but_goes_on(self):
        path = Path(self.app.static_folder) / "listening/synth-4.wav"
        whole, longer = path.read_bytes(), fixture.tone(4, 20)
        path.write_bytes(longer)  # whole as well, but nobody has checked it
        self.assertEqual(self.prepare(status=409)["error"], "material_unavailable")
        path.write_bytes(whole)
        started = self.start()
        path.write_bytes(longer)
        self.assertEqual(self.post("resume")["durations"], [*started["durations"][:3], 20])
        path.write_bytes(whole)
        (path.parents[2] / recordings.LIST).unlink()
        self.assertEqual(self.post("resume")["durations"], started["durations"])

    def test_unchecked_recordings_do_not_start(self):
        (Path(self.app.static_folder).parent / recordings.LIST).unlink()
        self.assertEqual(self.prepare(status=409)["error"], "material_unavailable")
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)

    def while_busy(self, call, seconds=0.9):
        """(result, when the slot was free again). Another request holds the writer slot."""
        path, replies = self.engine.url.database, []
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

    def nearly_over(self, seconds=0.5):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_started_at = datetime.utcnow() - timedelta(minutes=2)
            row.reading_deadline_at = datetime.utcnow() + timedelta(seconds=seconds)
            state = ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            state.last_seen_at = datetime.utcnow()
            db.session.commit()

    def test_waiting_for_the_writer_takes_no_exam_time(self):
        for how in ("submit", "save"):
            with self.subTest(how):
                proof = self.prepare()["proof"]
                _reply, free = self.while_busy(lambda proof=proof: self.post("start", proof=proof))
                with self.app.app_context():
                    row = db.session.get(MockExamSession, self.sid)
                    self.assertGreaterEqual(row.listening_started_at, free)
                self.finish_audio()
                self.post("submit", answers={})
                self.section = "reading"
                self.start()
                self.post("save", answers={"q1": "wrong"})
                self.nearly_over()
                reply, _free = self.while_busy(
                    lambda how=how: self.post(how, answers={"q1": "April"})
                )
                if how == "submit":
                    self.assertFalse(reply["auto"])
                else:
                    self.assertTrue(reply["saved"])
                    # What comes later is late, as ever.
                    self.assertTrue(self.post("submit", answers={"q1": "wrong"})["auto"])
                self.assertEqual(self.reading_score(), 1)
                self.again()

    def test_answers_in_time_are_not_overtaken_by_the_collection(self):
        """In either order of the writer slot, and the proctoring record is that of a quiet exam."""
        other = self.signed_in("both")
        ways = {"submit": {"answers": {"q1": "wrong"}}, "save": {"answers": {"q1": "wrong"}}}
        for first in ("save", "submit"):
            for second in ("submit", "save", "expire", "resume"):
                for overtaken in (True, False):
                    with self.subTest(first, second=second, overtaken=overtaken):
                        self.again()
                        self.reading()
                        self.post("save", answers={"q1": "wrong"})
                        mine, _late = self.race(
                            lambda how=first: self.post(how, answers={"q1": "April"}),
                            lambda how=second: self.post(how, client=other, **ways.get(how, {})),
                            overtaken,
                            lambda: self.nearly_over(0),
                        )
                        self.assertEqual("saved" in mine, first == "save")
                        self.assertEqual(self.reading_score(), 1)
                        self.assertEqual(self.proctored(), (False, 0, 0))
                        with self.app.app_context():
                            row = db.session.get(MockExamSession, self.sid)
                            self.assertEqual(row.reading_auto_submitted, first == "save")

    def test_page_left_open_in_the_browser_does_not_overtake_the_app(self):
        """One sitting, whichever way it is addressed."""
        for overtaken in (True, False):
            with self.subTest(overtaken=overtaken):
                self.again()
                self.reading()
                self.post("save", answers={"q1": "wrong"})
                with self.app.app_context():
                    row = db.session.get(MockExamSession, self.sid)
                    url = f"/api/exam/{row.exam_id}/session/{row.access_token}/submit-reading"
                mine, late = self.race(
                    lambda: self.post("save", answers={"q1": "April"}),
                    lambda url=url: self.app.test_client().post(url, json={"answers": {}}).json,
                    overtaken,
                    lambda: self.nearly_over(0),
                )
                self.assertTrue(mine["saved"] and late["auto_submitted"])
                self.assertEqual(self.reading_score(), 1)

    def proctored(self):
        with self.app.app_context():
            state = ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            silences = ExamIntegrityEvent.query.filter_by(state_id=state.id, type="heartbeat_gap")
            return state.is_locked, state.leave_count, silences.count()

    def test_recordings_are_read_before_the_writer_slot(self):
        """Every other student who saves an answer waits for that slot."""
        read, held = recordings._asset_digest.__wrapped__, []

        def slow(*file):
            held.append(db.session.connection().connection.driver_connection.in_transaction)
            return read(*file)

        with patch.object(recordings, "_asset_digest", lru_cache(slow)):
            self.start()
        self.assertEqual(held, [False] * 4)

    def edit_reading(self, answer="different"):
        """The library file after a teacher edits it: another first question and answer."""
        question = self.r["passages"][0]["groups"][0]["questions"][0]
        question.update(answer=answer, title="An edited question ______")
        self.r["passages"][0]["content"].pop("images", None)
        path = Path(self.app.static_folder) / "reading_tests" / (self.r["id"] + ".json")
        path.write_text(json.dumps(self.r))
        return path

    def reading_score(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(row.status, "submitted")
            return row.reading_correct

    def pass_deadline(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_started_at = datetime.utcnow() - timedelta(minutes=61)
            row.reading_deadline_at = datetime.utcnow() - timedelta(seconds=1)
            db.session.commit()

    def test_edited_paper_is_collected_at_the_deadline(self, deleted=False):
        self.reading()
        self.post("save", answers={"q1": "April"})
        path = self.edit_reading()
        if deleted:
            path.unlink()
        self.pass_deadline()
        self.assertTrue(self.post("expire")["auto"])
        self.assertEqual(self.reading_score(), 1)

    def test_deleted_paper_is_collected_at_the_deadline(self):
        self.test_edited_paper_is_collected_at_the_deadline(deleted=True)

    def test_listening_is_collected_after_its_paper_and_audio_are_gone(self):
        self.start()
        self.post("save", answers={"q11": "Monday"})
        static = Path(self.app.static_folder)
        for unit in self.l["sections"]:
            (static / "listening" / unit["audio"]).unlink()
        (static / "listening_tests" / (self.l["id"] + ".json")).unlink()
        self.post("save", answers={"q11": "Monday"})
        self.post("resume", 409)  # nothing to play, but the answers are safe
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.listening_started_at = datetime.utcnow() - timedelta(minutes=33)
            row.listening_deadline_at = datetime.utcnow() - timedelta(seconds=1)
            db.session.commit()
        self.assertEqual(self.post("expire"), dict(ok=True, next="reading", auto=True))
        with self.app.app_context():
            self.assertEqual(db.session.get(MockExamSession, self.sid).listening_correct, 1)

    def test_both_papers_are_fixed_when_listening_starts(self):
        self.start()
        self.edit_reading()
        self.finish_audio()
        self.post("submit", answers={"q11": "Monday"})
        self.section = "reading"
        self.assertNotIn("An edited question", json.dumps(self.start()["units"]))
        self.post("submit", answers={"q1": "April"})
        self.assertEqual(self.reading_score(), 1)

    def web(self, path, status=200, **data):
        """The browser exam page and its API, by the token of the same sitting."""
        with self.app.app_context():
            token = db.session.get(MockExamSession, self.sid).access_token
        url = f"/exam/{self.exam}/session/{token}/{path}"
        if path in {"listening", "reading"}:
            response = self.client.get(url)
        else:
            response = self.client.post("/api" + url, json=data)
        self.assertEqual(response.status_code, status, response.data[:300])
        return response.get_data(as_text=True)

    def start_in_browser(self):
        page = self.web("listening")
        context = json.loads(re.search(r"const examContext = (.+);", page)[1])
        response = self.client.post(context["start_url"], json={})
        self.assertEqual(response.status_code, 200, response.data)

    def test_sitting_begun_in_the_browser_keeps_its_paper_on_the_desktop(self):
        self.start_in_browser()
        self.edit_reading()
        self.web("submit-listening", answers={"q11": "Monday"})
        self.section = "reading"
        self.assertNotIn("An edited question", json.dumps(self.start()["units"]))
        self.post("submit", answers={"q1": "April"})
        self.assertEqual(self.reading_score(), 1)

    def test_sitting_begun_on_the_desktop_keeps_its_paper_in_the_browser(self):
        self.reading()
        self.edit_reading()
        self.assertNotIn("An edited question", self.web("reading"))
        self.web("submit-reading", answers={"q1": "April"})
        self.assertEqual(self.reading_score(), 1)

    def test_page_left_open_in_the_browser_does_not_bind_a_desktop_start(self):
        self.web("listening")
        self.edit_reading()
        self.assertIn("An edited question", json.dumps(self.reading()["units"]))

    def test_next_sitting_gets_the_edited_paper(self):
        self.reading()
        self.post("submit", answers={"q1": "April"})
        self.again()
        self.edit_reading()
        self.assertIn("An edited question", json.dumps(self.reading()["units"]))
        self.post("submit", answers={"q1": "different"})
        self.assertEqual(self.reading_score(), 1)

    def test_lost_copy_never_falls_back_to_an_edited_paper(self):
        self.reading()
        self.post("save", answers={"q1": "April"})
        for damage in (lambda kept: setattr(kept, "content", "{}"), db.session.delete):
            with self.app.app_context():
                row = db.session.get(MockExamSession, self.sid)
                damage(db.session.get(MockExamPaperCopy, guard.pinned(row, "reading")))
                db.session.commit()
            self.post("save", answers={"q1": "April"})  # same revision in the library
        self.edit_reading()
        self.post("resume", 409)  # nothing to show
        self.post("save", answers={"q1": "April"})
        self.assertEqual(self.post("submit", answers={"q1": "April"})["next"], "finished")
        self.assertIsNone(self.reading_score())  # kept, and left to a teacher
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(json.loads(row.reading_answers_json), {"q1": "April"})
        page = self.read(self.client, self.path, 200, self.headers)
        self.assertIsNone(
            json.loads(html.unescape(page.text.split("data-exam='")[1].split("'")[0]))["receipt"][
                "reading"
            ]["total"]
        )

    def test_both_channels_use_the_one_record_of_the_sitting(self):
        """Without the record neither channel knows the paper: no older trace may decide."""
        self.reading()
        with self.app.app_context():
            db.session.delete(db.session.get(MockExamBinding, self.sid))
            db.session.commit()
            row = db.session.get(MockExamSession, self.sid)
            self.assertIsNone(guard.pinned(row, "reading"))
        self.post("submit", answers={"q1": "April"})
        self.assertIsNone(self.reading_score())

    def test_answers_are_kept_when_only_another_paper_is_left(self):
        """Without the record, the questions of the library say nothing about the ones answered."""
        self.reading()
        question = self.r["passages"][0]["groups"][0]["questions"][0]
        self.assertEqual(question["id"], "q1")
        with self.app.app_context():
            db.session.delete(db.session.get(MockExamBinding, self.sid))
            db.session.commit()
        question["id"] = "renumbered"
        self.edit_reading()
        self.post("save", answers={"q1": "April"})
        self.post("save", 409, answers={"q 1": "April"})
        self.post("submit", answers={"q1": "April"})
        self.assertIsNone(self.reading_score())
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(json.loads(row.reading_answers_json), {"q1": "April"})

    def test_exam_does_not_start_without_a_kept_paper(self):
        proof = self.prepare()["proof"]
        error = OperationalError("disk I/O error", {}, Exception("disk I/O error"))
        with patch.object(copies, "bind", side_effect=error):
            self.assertEqual(self.post("start", 503, proof=proof)["error"], "integrity_unavailable")
        with self.app.app_context():
            self.assertIsNone(db.session.get(MockExamSession, self.sid).listening_started_at)
        self.post("start", proof=proof)

    def offline(self, elapsed, late=0):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_started_at = datetime.utcnow() - timedelta(seconds=elapsed)
            if late:
                row.reading_deadline_at = datetime.utcnow() - timedelta(seconds=late)
            state = ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            state.last_seen_at = row.reading_started_at
            db.session.commit()

    def default_policy(self):
        with self.app.app_context():
            service.set_policy(self.exam, "enforce", max_leaves=3, max_hidden_seconds=60)

    def test_reconnect_gap_before_events_and_replay_once(self):
        self.default_policy()
        self.reading()
        self.offline(75)
        trail = [
            dict(type="blur", client_ts=1, queued_ms=66000),
            dict(type="hidden", client_ts=2, queued_ms=66000),
            dict(type="visible", client_ts=3, queued_ms=4000),
        ]
        for _ in range(2):
            g = self.post("resume", 409, trail=trail)["guard"]
            self.assertEqual((g["leave_count"], g["hidden_seconds"], g["is_locked"]), (1, 62, True))
        with self.app.app_context():
            for kind in ("heartbeat_gap", "leave", "blur", "locked"):
                self.assertEqual(
                    ExamIntegrityEvent.query.filter_by(exam_ref=str(self.exam), type=kind).count(),
                    1,
                )
        self.post("save", 409, answers={})
        self.post("submit", 409, answers={})

    def test_disconnect_alone_never_charges_leave(self):
        self.default_policy()
        first = self.reading()
        self.offline(77)
        again = self.post("resume")
        self.assertEqual(again["deadline"], first["deadline"])
        self.assertEqual(again["guard"]["leave_count"], 0)
        with self.app.app_context():
            self.assertEqual(
                ExamIntegrityEvent.query.filter_by(
                    exam_ref=str(self.exam), type="heartbeat_gap"
                ).count(),
                1,
            )

    def test_expired_hidden_count_stops_at_deadline(self):
        self.default_policy()
        self.reading()
        self.post("save", answers={"q1": "April"})
        self.offline(85, 9)
        self.send_at_expiry()
        self.assertEqual(self.post("expire")["next"], "finished")
        with self.app.app_context():
            state = ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            self.assertEqual((state.leave_count, state.hidden_at, state.is_locked), (1, None, True))
            self.assertAlmostEqual(state.hidden_seconds, 63, delta=0.5)
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(json.loads(row.reading_answers_json), {"q1": "April"})
            self.assertTrue(row.reading_auto_submitted)
            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(), 1)

    def send_at_expiry(self):
        self.assertTrue(self.post("event", type="hidden", client_ts=12, queued_ms=72000)["auto"])

    def test_queued_events_validated_and_bound(self):
        self.default_policy()
        self.reading()
        self.offline(80)
        hidden = dict(type="hidden", client_ts=1, queued_ms=68000)
        for invalid in (
            [],
            None,
            [True],
            [dict(hidden, text="x")],
            [hidden] * 513,
            [dict(hidden, queued_ms=-1)],
        ):
            self.post("expire", 400, trail=invalid)
        self.post(
            "resume", 409, headers={**self.headers, "X-Desktop-Device": "e" * 32}, trail=[hidden]
        )
        self.assertFalse(self.post("resume")["guard"]["hidden_at"])

    def test_bounded_queue_does_not_precede_start(self):
        self.default_policy()
        self.reading()
        self.offline(17)
        for i, delay in enumerate((40000, 4000)):
            result = self.post(
                "resume",
                trail=[
                    dict(type="hidden", client_ts=i * 2 + 1, queued_ms=79000),
                    dict(type="visible", client_ts=i * 2 + 2, queued_ms=delay),
                ],
            )
            g = result["guard"]
            self.assertEqual(g["leave_count"], i)
            self.assertFalse(g["is_locked"])
            self.assertAlmostEqual(g["hidden_seconds"], 13 * i, delta=0.4)

    def test_exact_threshold_with_both_ends_clamped(self):
        self.default_policy()
        self.reading()
        self.offline(80)
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at = row.reading_started_at + timedelta(seconds=60)
            db.session.commit()
        self.assertTrue(
            self.post(
                "expire",
                trail=[
                    dict(type="hidden", client_ts=1, queued_ms=90000),
                    dict(type="visible", client_ts=2, queued_ms=1000),
                ],
            )["auto"]
        )
        with self.app.app_context():
            state = ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            self.assertEqual(
                (state.leave_count, state.hidden_seconds, state.is_locked), (1, 60, True)
            )

    def integrity_state(self):
        return ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()

    def test_page_time_that_restarts_still_counts(self):
        self.default_policy()
        self.reading()
        self.offline(900)
        later, earlier = 10_000_000_000, 9_996_400_000
        self.send("hidden", later, 1000)
        self.send("visible", later + 1000)
        self.post("resume")
        self.assertEqual(self.config_clock(), later + 1000)
        self.send("blur", earlier, 300_000)
        self.send("hidden", earlier + 1, 300_000)
        guard = self.send("visible", earlier + 300_000)
        self.assertEqual((guard["leave_count"], guard["is_locked"]), (1, True))
        self.assertAlmostEqual(guard["hidden_seconds"], 300, delta=1)
        # Delivered again after a lost reply: nothing is counted twice.
        guard = self.post(
            "resume",
            409,
            trail=[
                dict(type="hidden", client_ts=earlier + 1, queued_ms=300_500),
                dict(type="visible", client_ts=earlier + 300_000, queued_ms=501),
            ],
        )["guard"]
        self.assertEqual(guard["leave_count"], 1)

    def config_clock(self):
        page = self.read(self.client, self.path, 200, self.headers).get_data(as_text=True)
        return json.loads(html.unescape(re.search(r"data-exam='([^']*)'", page)[1]))["clock"]

    def test_return_is_accepted_after_page_time_restarts(self):
        self.default_policy()
        self.reading()
        self.offline(900)
        self.assertTrue(self.send("hidden", 10_000_000_000, 5000)["hidden_at"])
        guard = self.send("visible", 9_996_400_000)
        self.assertEqual((guard["hidden_at"], guard["leave_count"]), (None, 1))
        self.post("save", answers={"q1": "April"})

    def test_late_events_are_still_ignored(self):
        self.default_policy()
        self.reading()
        self.offline(900)
        self.send("hidden", 5000, 1000)
        self.send("visible", 6000)
        # An older interval that arrives late was sent by a page whose clock is ahead of it.
        self.assertIsNone(self.send("hidden", 4000, 9000)["hidden_at"])

    def review(self):
        with self.app.app_context():
            return service.admin_states(self.exam, [self.sid])[str(self.sid)]["gap_review"]

    def test_long_silence_waits_for_a_person(self):
        self.default_policy()
        self.reading()
        self.offline(59)
        self.post("resume")
        self.assertEqual(self.review(), {"count": 0, "seconds": 0, "through": None})
        self.offline(600)
        guard = self.post("resume")["guard"]
        self.assertEqual((guard["leave_count"], guard["is_locked"]), (0, False))
        self.assertNotIn("gap_review", guard)
        pending = self.review()
        self.assertEqual(pending["count"], 1)
        self.assertAlmostEqual(pending["seconds"], 600, delta=2)
        with self.app.app_context():
            for _ in range(2):
                service.admin_action(
                    self.exam, self.sid, "confirm-gap", actor=1, through=pending["through"]
                )
            self.assertFalse(self.integrity_state().exempt)
            query = ExamIntegrityEvent.query.filter_by(exam_ref=str(self.exam), type="confirm-gap")
            self.assertEqual(query.count(), 1)
        self.assertEqual(self.review()["count"], 0)
        self.offline(70)
        self.post("resume")
        self.assertEqual(self.review()["count"], 1)

    def test_timeline_tells_how_much_of_a_silence_is_open(self):
        self.default_policy()
        self.reading()
        self.offline(300)
        self.send("hidden", 1000, 200_000)
        with self.app.app_context():
            state = self.integrity_state()
            state.last_seen_at -= timedelta(seconds=200)
            state.hidden_at = datetime.utcnow() - timedelta(seconds=200)
            db.session.commit()
        self.send("visible", 300_000)
        with self.app.app_context():
            events = service.event_timeline(self.sid)
        pending = self.review()
        self.assertEqual(pending["count"], 1)
        found = {e["silence"]: e for e in events}
        self.assertEqual(set(found), {None, "pending", "explained"})
        self.assertEqual(round(found["pending"]["duration_seconds"]), 300)
        self.assertEqual(round(found["pending"]["silence_seconds"]), 100)
        self.assertAlmostEqual(found["pending"]["silence_seconds"], pending["seconds"], delta=0.01)
        self.assertEqual(found["explained"]["silence_seconds"], 0)
        self.assertIsNone(found[None]["silence_seconds"])

    def test_recorded_leave_needs_no_second_review(self):
        self.default_policy()
        self.reading()
        self.offline(300)
        self.send("hidden", 1000, 200_000)
        with self.app.app_context():
            state = self.integrity_state()
            state.last_seen_at -= timedelta(seconds=200)
            state.hidden_at = datetime.utcnow() - timedelta(seconds=200)
            db.session.commit()
        before = self.review()["count"]
        self.assertTrue(self.send("visible", 300_000)["is_locked"])
        self.assertEqual(self.review()["count"], before)

    def silences(self):
        with self.app.app_context():
            events = service.event_timeline(self.sid)
            return [e["silence"] for e in events if e["type"] == "heartbeat_gap"]

    AWAY = [
        dict(type="hidden", client_ts=2, queued_ms=295_000),
        dict(type="visible", client_ts=3, queued_ms=5_000),
    ]

    def assert_explained_as_departure(self):
        guard = self.post("resume", 409, trail=self.AWAY)["guard"]
        self.assertEqual((guard["leave_count"], guard["is_locked"]), (1, True))
        self.assertEqual(self.review()["count"], 0)
        self.assertEqual(self.silences(), ["explained"])

    def test_departure_reported_with_the_silence_is_its_only_explanation(self):
        self.default_policy()
        self.reading()
        self.offline(300)
        self.assert_explained_as_departure()

    def test_departure_reported_after_the_silence_is_its_only_explanation(self):
        self.default_policy()
        self.reading()
        self.offline(300)
        self.post("event", type="heartbeat", client_ts=1, queued_ms=0)
        self.assertEqual(self.review()["count"], 1)
        self.assert_explained_as_departure()

    def test_only_the_rest_of_a_silence_is_left_to_a_person(self):
        self.default_policy()
        self.reading()
        self.offline(600)
        away = [
            dict(type="hidden", client_ts=2, queued_ms=590_000),
            dict(type="visible", client_ts=3, queued_ms=500_000),
        ]
        self.assertTrue(self.post("resume", 409, trail=away)["guard"]["is_locked"])
        pending = self.review()
        self.assertEqual(pending["count"], 1)
        self.assertAlmostEqual(pending["seconds"], 500, delta=2)
        self.assertEqual(self.silences(), ["pending"])

    def silence_beyond_deadline(self, within):
        self.default_policy()
        self.reading()
        self.offline(900)
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            seen = self.integrity_state().last_seen_at
            row.reading_deadline_at = seen + timedelta(seconds=within)
            db.session.commit()
        self.assertEqual(self.post("expire")["next"], "finished")
        return self.review()

    def test_silence_ends_with_the_exam_time(self):
        pending = self.silence_beyond_deadline(200)
        self.assertEqual(pending["count"], 1)
        self.assertAlmostEqual(pending["seconds"], 200, delta=1)

    def test_silence_after_the_exam_time_does_not_count(self):
        self.assertEqual(self.silence_beyond_deadline(59)["count"], 0)

    def test_confirmation_covers_what_the_teacher_saw(self):
        self.default_policy()
        self.reading()
        self.offline(100)
        self.post("resume")
        seen = self.review()["through"]
        self.offline(200)
        self.post("resume")
        with self.app.app_context():
            with self.assertRaises(service.StaleView):
                service.admin_action(self.exam, self.sid, "confirm-gap", through=seen)
        latest = self.review()
        self.assertEqual(latest["count"], 2)
        with self.app.app_context():
            service.admin_action(self.exam, self.sid, "confirm-gap", through=latest["through"])
        self.assertEqual(self.review()["count"], 0)
        self.assertEqual(self.silences(), ["confirmed", "confirmed"])
