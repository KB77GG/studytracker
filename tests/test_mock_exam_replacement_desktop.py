"""One student of the desktop app gets another paper. Runs in the private export, like Exam."""

import json
import re
from datetime import timedelta
from pathlib import Path

from models import (
    ExamIntegrityEvent,
    ExamIntegrityPolicy,
    ExamIntegrityState,
    MockExam,
    MockExamBinding,
    MockExamReplacement,
    MockExamSession,
    db,
)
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

    def replace(self, status=200, **papers):
        ids = SPARE | papers
        page = self.teacher.get(self.base() + "/replace", base_url=WEB)
        page = page.get_data(as_text=True)
        found = re.search(r'data-version="(\w+)" data-request="(\w+)"', page)
        self.assertIsNotNone(found, page)
        form = {f"{k}_source": "existing" for k in ids} | {
            f"{k}_test_id": v for k, v in ids.items()
        }
        order = {"version": found[1], "request_id": found[2], "mode": "choose", "form": form}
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
        self.unreadable_paper_is_refused()  # before the first page of the app is open, too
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

    def test_silence_and_lock_are_not_washed_away(self):
        self.start()
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            state = ExamIntegrityState.query.filter_by(session_ref=str(self.sid)).one()
            row.listening_started_at -= timedelta(seconds=300)
            state.last_seen_at -= timedelta(seconds=200)
            db.session.commit()
        self.replace()
        with self.app.app_context():
            kinds = [e.type for e in ExamIntegrityEvent.query.filter_by(exam_ref=str(self.exam))]
        self.assertEqual(kinds[-2:], ["heartbeat_gap", "replaced"])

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
