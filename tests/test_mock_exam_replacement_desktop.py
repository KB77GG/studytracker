"""One student of the desktop app gets another paper. Runs in the private export, like Exam."""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from api import desktop_exam as routes
from models import (
    ExamIntegrityEvent,
    ExamIntegrityPolicy,
    ExamIntegrityState,
    MockExam,
    MockExamBinding,
    MockExamDuplicate,
    MockExamReplacement,
    MockExamSession,
    db,
)
from services import mock_exam_recordings as recordings
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB
from tests.test_practice_desktop_exam_app import Exam

HOME = "/practice/desktop/"
WEB = "http://localhost"  # teachers work on the ordinary site
SPARE = {"listening": "ielts18_test4", "reading": "ielts10_test2_reading"}


def spare(static, papers):
    """The same synthetic papers under other names, told apart by their titles."""
    for kind, paper in papers.items():
        paper = json.loads(json.dumps(paper)) | {"id": SPARE[kind]}
        (static / f"{kind}_tests" / f"{SPARE[kind]}.json").write_text(json.dumps(paper))


class DesktopReplacementTest(Exam):
    def setUp(self):
        super().setUp()
        self.app.config["MOCK_EXAM_REPLACEMENT_ENABLED"] = True
        self.addCleanup(self.app.config.pop, "MOCK_EXAM_REPLACEMENT_ENABLED")
        spare(Path(self.app.static_folder), {"listening": self.l, "reading": self.r})
        self.teacher = self.signed_in("teacher", base=WEB)
        self.addCleanup(self.clean_replacement)

    def clean_replacement(self):
        with self.app.app_context():
            for link in MockExamReplacement.query:
                row = db.session.get(MockExamSession, link.new_session_id)
                for model in (ExamIntegrityEvent, ExamIntegrityState, ExamIntegrityPolicy):
                    model.query.filter_by(exam_ref=str(row.exam_id)).delete()
                MockExamBinding.query.filter_by(session_id=row.id).delete()
                exam = row.exam
                db.session.delete(row)
                db.session.delete(link)
                db.session.flush()
                db.session.delete(exam)
            db.session.commit()

    def base(self, exam=None, sid=None):
        return f"/admin/mock-exams/{exam or self.exam}/sessions/{sid or self.sid}"

    def order(self, **papers):
        ids = SPARE | papers
        page = self.teacher.get(self.base() + "/replace", base_url=WEB)
        page = page.get_data(as_text=True)
        found = re.search(r'data-version="(\w+)" data-request="(\w+)"', page)
        self.assertIsNotNone(found, page)
        form = {f"{k}_source": "existing" for k in ids} | {
            f"{k}_test_id": v for k, v in ids.items()
        }
        return {"version": found[1], "request_id": found[2], "mode": "choose", "form": form}

    def replace(self, status=200, order=None, **papers):
        order = order or self.order(**papers)
        reply = self.teacher.post(self.base() + "/replace", base_url=WEB, json=order)
        self.assertEqual(reply.status_code, status, reply.data)
        return reply.json["replacement"] if status == 200 else reply.json["code"]

    def delivery(self):
        reply = self.teacher.get(self.base() + "/replacement", base_url=WEB)
        return reply.json["replacement"]["state"]

    def get(self, path, client=None):
        return (client or self.client).get(path, base_url=LAB, headers=self.headers)

    def lead(self):
        """The old address hands the window over to the new preparation page."""
        reply = self.get(self.path)
        self.assertEqual(reply.status_code, 302)
        self.assertEqual(reply.headers["X-Desktop-Exam"], "finished")
        return reply.location

    def facts(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            facts = {c.name: getattr(row, c.name) for c in MockExamSession.__table__.columns}
            state = ExamIntegrityState.query.filter_by(session_ref=str(self.sid)).first()
            if state:
                facts["state"] = {
                    c.name: getattr(state, c.name) for c in ExamIntegrityState.__table__.columns
                }
        return facts

    def test_teacher_learns_before_the_exam_that_it_cannot_start(self):
        path = f"/admin/mock-exams/{self.exam}/integrity/"
        hint = "桌面端现在不能开考本场"

        def page():
            return self.teacher.get(path, base_url=WEB).get_data(as_text=True)

        self.assertNotIn(hint, page())
        listed = Path(self.app.static_folder).parent / recordings.LIST
        text = listed.read_text()
        listed.unlink()
        self.assertIn(f"{hint}：听力第 1 部分的录音{recordings.UNCHECKED}", page())
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ENABLED=False):
            self.assertNotIn(hint, page())
        listed.write_text(text)
        self.assertNotIn(hint, page())
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True):
            self.assertIn(f"{hint}：桌面端已暂停使用，已经开考的学生不受影响。", page())
            self.let(False)
            self.assertNotIn(hint, page())  # nobody is to start it now

    def test_from_every_stage_to_a_new_preparation_page(self):
        self.start()
        self.post("save", answers={"q11": "Monday"})
        before = self.facts()
        link = self.replace()
        after = self.facts()
        self.assertEqual(after.pop("status"), "replaced")
        before.pop("status")
        self.assertEqual(before, after)  # the evidence of the proctoring included
        for action, body in (
            ("event", {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}),
            ("resume", {}),
            ("save", {"answers": {"q11": "Late"}}),
            ("submit", {"answers": {"q11": "Late"}}),
            ("complete", {}),
            ("expire", {}),
            ("prepare", {"pledge": True, "sound": True}),
            ("start", {"proof": "x"}),
        ):
            self.assertEqual(self.post(action, 409, **body), {"ok": False, "error": "replaced"})
        self.assertEqual(self.get(self.path + "/listening/audio/1").status_code, 403)
        self.assertEqual({**self.facts(), "status": ""}, {**after, "status": ""})
        target = self.lead()
        self.assertEqual(target, f"{HOME}exams/{link['session_id']}")
        page = self.get(target)
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("X-Desktop-Exam", page.headers)  # nothing runs, nothing is held
        self.assertIn(
            "老师已为你更换试卷，原场不计成绩。准备好后再开始。", page.get_data(as_text=True)
        )
        self.assertEqual(self.delivery(), "waiting")

    def test_new_paper_of_a_running_exam_begins_although_the_app_is_closed(self):
        """The student was in an exam when a pause began, so the new paper is part of it."""
        self.start()
        paused = patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True)
        with paused:
            target = f"{HOME}exams/{self.replace()['session_id']}"
            self.assertEqual(self.get(HOME).location, self.path)
            self.assertEqual(self.lead(), target)
            self.path = target
            self.assertEqual(self.get(target).status_code, 200)
            self.post("event", 409, type="heartbeat", client_ts=1, queued_ms=0)
            self.assertEqual(self.delivery(), "received")
            again = self.get(HOME)  # the app was opened anew
            self.assertEqual(again.status_code, 503)
            self.assertIn(f'href="{target}"', again.get_data(as_text=True))
            self.start()
            self.assertEqual(self.get(HOME).location, target)

    def test_a_student_who_waits_in_a_stopped_exam_gets_another_paper(self):
        self.start()
        self.finish_audio()
        self.post("submit", answers={})
        self.section = "reading"
        self.let(False)
        self.assert_waits()
        target = f"{HOME}exams/{self.replace()['session_id']}"
        beat = {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}
        self.assertEqual(self.post("event", 409, **beat)["error"], "replaced")
        self.assertEqual(self.lead(), target)
        self.path, self.section = target, "listening"
        self.start()

    def test_new_paper_of_an_exam_which_had_not_begun_waits(self):
        order = self.order()
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True):
            target = f"{HOME}exams/{self.replace(order=order)['session_id']}"
            page = self.get(HOME)
            self.assertEqual(page.status_code, 503)
            self.assertNotIn("/exams/", page.get_data(as_text=True))
            for path in (self.path, target):
                self.assertEqual(self.get(path).location, HOME)
            self.path = target
            self.assertEqual(
                self.post("prepare", 403, pledge=True, sound=True)["error"], "desktop_paused"
            )
        self.start()

    def twin(self):
        """A second sitting of the same student, from when a new name still opened one."""

        def forget(number):
            with self.app.app_context():
                MockExamDuplicate.query.filter_by(kept_session_id=number).delete()
                MockExamBinding.query.filter_by(session_id=number).delete()
                MockExamSession.query.filter_by(id=number).delete()
                db.session.commit()

        with self.app.app_context():
            row = MockExamSession(
                exam_id=self.exam,
                student_name="Earlier name",
                student_profile_id=db.session.get(MockExamSession, self.sid).student_profile_id,
                access_token="desktop-twin",
            )
            db.session.add(row)
            db.session.commit()
            self.addCleanup(forget, row.id)
            return row.id

    def void(self, twin):
        """What a teacher sends who has just read the panel, to keep the twin."""
        url = self.base() + "/duplicates"
        page = self.teacher.get(url, base_url=WEB).get_data(as_text=True)
        version = re.search(rf'name="keep" value="{twin}" data-version="(\w+)"', page)[1]
        void = [{"id": self.sid, "reason": "entered twice"}]
        data = {"keep": twin, "version": version, "void": void}
        return lambda: self.teacher.post(url, base_url=WEB, json=data)

    def test_no_save_of_the_app_gets_lost_when_a_sitting_becomes_void(self):
        """Read by the teacher or not: also one which waits for the writer slot already."""
        self.start()
        self.post("save", answers={"q11": "Monday"})
        twin = self.twin()
        void = self.void(twin)
        for answer in ("Friday", "Monday"):
            self.post("save", answers={"q11": answer})
        self.assertEqual(void().json["code"], "changed")
        for gate in (self.gate, (routes, "_resolve")):  # the latter is still at the door
            self.gate, void = gate, self.void(twin)
            saved, voided = self.race(lambda: self.post("save", answers={"q11": "Sunday"}), void)
            self.assertTrue(saved["saved"])
            self.assertEqual((voided.status_code, voided.json["code"]), (409, "changed"))
        self.assertEqual(self.void(twin)().status_code, 200)
        self.assertEqual(json.loads(self.facts()["listening_answers_json"]), {"q11": "Sunday"})

    def test_a_void_duplicate_gives_way_to_the_sitting_which_was_kept(self):
        self.start()
        self.post("save", answers={"q11": "Monday"})
        before, twin = self.facts(), self.twin()
        reply = self.void(twin)()
        self.assertEqual(reply.status_code, 200, reply.data)
        self.assertEqual(self.facts(), before | {"status": "replaced"})
        for action, body in (
            ("event", {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}),
            ("save", {"answers": {"q11": "Late"}}),
            ("submit", {"answers": {"q11": "Late"}}),
        ):
            self.assertEqual(self.post(action, 409, **body), {"ok": False, "error": "duplicate"})
        self.assertEqual(self.lead(), f"{HOME}exams/{twin}")
        page = self.get(f"{HOME}exams/{twin}")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("老师已为你更换试卷", page.get_data(as_text=True))
        self.path = f"{HOME}exams/{twin}"
        self.assertEqual(self.start()["answers"], {})  # nothing is carried over

    def test_receipt_and_a_fresh_start(self):
        self.reading()
        link = self.replace()
        self.path, self.section = self.lead(), "listening"
        beat = {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}
        self.assertEqual(self.post("event", 409, **beat)["error"], "not_started")
        self.assertEqual(self.delivery(), "received")
        data = self.start()
        self.assertEqual((data["section"], data["answers"]), ("listening", {}))
        self.assertEqual(self.delivery(), "started")
        self.assertFalse(data["guard"]["exempt"])
        self.assertEqual((data["guard"]["mode"], data["guard"]["max_leaves"]), ("enforce", 1))
        with self.app.app_context():
            row = db.session.get(MockExamSession, link["session_id"])
            self.assertEqual(row.exam.listening_test_id, SPARE["listening"])
            self.assertIsNone(row.reading_started_at)

    def test_restart_and_desk_lead_to_the_new_paper(self):
        self.start()
        desk = self.signed_in("both")
        link = self.replace()
        # The app opens its home page after a restart, or keeps the old address of the window.
        entry = self.get(HOME)
        self.assertEqual((entry.status_code, entry.location), (302, f"{HOME}exams/{self.sid}"))
        self.assertEqual(self.lead(), f"{HOME}exams/{link['session_id']}")
        listing = self.read(desk, "/api/practice/mock-exams", 200, DESKTOP_MARKERS).json
        self.assertEqual(listing["arrival"]["url"], f"{HOME}exams/{link['session_id']}")
        self.assertNotIn(self.sid, [s["id"] for s in listing["sessions"]])
        self.path = self.lead()
        self.post("event", 409, type="heartbeat", client_ts=1, queued_ms=0)
        self.assertEqual(self.get(HOME).status_code, 200)  # seen: the student may look around
        self.assertNotIn(
            "arrival", self.read(desk, "/api/practice/mock-exams", 200, DESKTOP_MARKERS).json
        )

    def test_unreadable_paper_is_refused_before_anything_changes(self):
        for active in (False, True):  # before the first page of the app is open, too
            self.let(active)
            self.unreadable_paper_is_refused()
        self.start()
        self.unreadable_paper_is_refused()
        self.post("save", answers={"q11": "Monday"})

    def unreadable_paper_is_refused(self):
        before = self.facts()
        for papers, code in (
            ({"listening": "missing"}, "paper"),
            ({"reading": "synthetic-reading"}, "paper"),
        ):
            with self.subTest(papers):
                self.assertEqual(self.replace(409, **papers), code)
        broken = Path(self.app.static_folder) / f"reading_tests/{SPARE['reading']}.json"
        paper = json.loads(broken.read_text())
        # A browser copes with a picture from elsewhere, the app never loads it.
        paper["passages"][0]["groups"][0]["img_url"] = "https://elsewhere.invalid/map.png"
        broken.write_text(json.dumps(paper))
        self.assertEqual(self.replace(409), "channel")
        self.assertEqual(self.facts(), before)

    def shift(self, seconds, **where):
        """Let time pass for what is on record: ``where`` names the fields of the state."""
        back = timedelta(seconds=seconds)
        with self.app.app_context():
            db.session.get(MockExamSession, self.sid).listening_started_at -= back
            state = ExamIntegrityState.query.filter_by(session_ref=str(self.sid)).one()
            state.last_seen_at -= back
            for entry in ExamIntegrityEvent.query.filter_by(state_id=state.id):
                entry.created_at -= back
                detail = json.loads(entry.detail_json or "{}")
                for key in {"from", "to"} & detail.keys():
                    detail[key] = (datetime.fromisoformat(detail[key]) - back).isoformat()
                    entry.detail_json = json.dumps(detail)
            db.session.commit()

    def watch(self, action=None, **body):
        path = f"/admin/mock-exams/{self.exam}/integrity"
        if action:
            path += f"/sessions/{self.sid}/{action}"
            reply = self.teacher.post(path, base_url=WEB, json=body)
            self.assertEqual(reply.status_code, 200, reply.data)
        rows = self.teacher.get(f"/admin/mock-exams/{self.exam}/integrity/data", base_url=WEB)
        return next(r for r in rows.json["rows"] if r["id"] == self.sid)

    def silences(self):
        path = f"/admin/mock-exams/{self.exam}/integrity/sessions/{self.sid}/events"
        events = self.teacher.get(path, base_url=WEB).json["events"]
        return [
            (e["silence"], round(e["duration_seconds"]))
            for e in events
            if e["type"] == "heartbeat_gap"
        ]

    def test_silence_is_judged_before_anything_changes(self):
        self.start()
        self.shift(200)
        order = self.order()
        before = self.facts()
        for _ in range(2):  # trying again does not add to the record
            self.assertEqual(self.replace(409, order), "gap")
            self.assertEqual(self.silences(), [("pending", 200)])
        after = self.facts()
        self.assertEqual({k: v for k, v in before.items() if k != "state"} | after, after)
        self.assertEqual(after["status"], "in_progress")
        page = self.teacher.get(self.base() + "/replace", base_url=WEB).get_data(as_text=True)
        self.assertIn("待核实的中断", page)
        row = self.watch()
        self.assertEqual((row["gap_review"]["count"], row["stale"]), (1, True))
        self.watch("confirm-gap", through=row["gap_review"]["through"])
        self.replace(order=order)
        self.assertEqual(self.silences(), [("confirmed", 200)])
        self.assertFalse(self.watch()["gap_review"]["count"])

    def test_a_confirmed_silence_which_goes_on(self):
        self.start()
        self.shift(200)
        order = self.order()
        self.assertEqual(self.replace(409, order), "gap")
        self.watch("confirm-gap", through=self.watch()["gap_review"]["through"])
        self.shift(400)  # the teacher comes back to it much later
        self.assertEqual(self.replace(409, order), "gap")
        self.assertEqual(self.silences(), [("pending", 400), ("confirmed", 200)])
        self.watch("confirm-gap", through=self.watch()["gap_review"]["through"])
        self.shift(100)  # still the same silence, which was judged a moment ago
        self.replace(order=order)
        self.assertEqual(self.silences()[1:], [("confirmed", 400), ("confirmed", 200)])
        self.assertEqual(self.silences()[0], (None, 100))
        self.assertFalse(self.watch()["gap_review"]["count"])

    def test_confirming_an_earlier_silence_does_not_cover_the_next(self):
        self.start()
        self.shift(200)
        self.post("event", type="heartbeat", client_ts=1, queued_ms=0)
        self.shift(100)
        self.watch("confirm-gap", through=self.watch()["gap_review"]["through"])
        self.assertEqual(self.replace(409), "gap")
        self.assertEqual(self.silences(), [("pending", 100), ("confirmed", 200)])

    def test_student_who_returns_is_not_counted_twice(self):
        self.start()
        self.shift(200)
        self.assertEqual(self.replace(409), "gap")
        self.shift(100)
        self.post("event", type="heartbeat", client_ts=1, queued_ms=0)
        self.assertEqual(self.silences(), [("pending", 100), ("pending", 200)])

    def test_rules_of_the_app_are_part_of_a_usable_paper(self):
        """The app runs exams under strict rules only: a new paper without them cannot start."""
        self.start()
        self.post("save", answers={"q11": "Monday"})
        order = self.order()
        with self.app.app_context():
            ExamIntegrityPolicy.query.filter_by(exam_ref=str(self.exam)).one().mode = "monitor"
            db.session.commit()
        before = self.facts()
        self.assertEqual(self.replace(409, order), "mode")
        self.assertEqual(self.facts(), before)

    def test_page_which_cannot_run_the_paper_is_no_receipt(self):
        self.start()
        link = self.replace()
        self.path, self.section = self.lead(), "listening"
        with self.app.app_context():
            rules = ExamIntegrityPolicy.query.filter_by(exam_ref=str(link["exam_id"])).one()
            rules.mode = "monitor"
            db.session.commit()
        beat = {"type": "heartbeat", "client_ts": 1, "queued_ms": 0}
        self.assertEqual(self.post("event", 409, **beat)["error"], "not_started")
        self.assertEqual(self.delivery(), "waiting")
        with self.app.app_context():
            rules = ExamIntegrityPolicy.query.filter_by(exam_ref=str(link["exam_id"])).one()
            rules.mode = "enforce"
            db.session.commit()
        self.assertEqual(self.post("event", 409, **beat)["error"], "not_started")
        self.assertEqual(self.delivery(), "received")

    def test_locked_sitting_waits_for_the_proctor(self):
        self.start()
        with self.app.app_context():
            ExamIntegrityState.query.filter_by(session_ref=str(self.sid)).one().is_locked = True
            db.session.commit()
        page = self.teacher.get(self.base() + "/replace", base_url=WEB).get_data(as_text=True)
        self.assertIn("已锁定", page)
        self.assertNotIn("data-replace-form", page)

    def test_nobody_else_is_led_on(self):
        self.start()
        self.replace()
        other = self.signed_in("desktop")
        self.assertEqual(self.get(self.path, other).status_code, 403)
        self.assertEqual(self.get(self.path + "?x=1").status_code, 403)
        self.assertEqual(self.client.get(self.path, base_url=LAB).status_code, 404)

    def test_switched_off_later(self):
        self.start()
        link = self.replace()
        self.app.config["MOCK_EXAM_REPLACEMENT_ENABLED"] = False
        self.assertEqual(self.lead(), f"{HOME}exams/{link['session_id']}")
        self.assertEqual(self.post("resume", 409)["error"], "replaced")
        with self.app.app_context():
            self.assertEqual(MockExam.query.filter_by(id=self.exam).one().is_active, True)


for name in [n for n in dir(Exam) if n.startswith("test_")]:  # they run in their own module
    if name not in vars(DesktopReplacementTest):
        setattr(DesktopReplacementTest, name, None)
del Exam
