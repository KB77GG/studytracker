"""Answers of the desktop exam which arrive in time while the database is busy.

Runs in the private export, like Exam. "Busy" is another connection which holds the writer slot
for longer than a request waits, as in the counterexample of the fifth review (DEV-1).
"""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from models import MockExamReview, MockExamSession, db
from services import exam_integrity as service
from services import mock_exam_arrivals as arrivals
from services import mock_exam_saves as saves
from services import mock_exam_web as web
from tests import test_practice_desktop_exam_app as base

OLD, IN_TIME, LATE = {"q1": "wrong"}, {"q1": "April"}, {"q1": "late"}
OTHER = "c" * 32


class DesktopLastSecondsTest(base.Exam):
    """``begun``: the reading section runs, and the database has the answers OLD."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(arrivals._unsaved, clear=True))
        self.enterContext(patch.dict(arrivals._newest, clear=True))

        def impatient(connection, _record, _proxy):
            connection.execute("PRAGMA busy_timeout=60")

        event.listen(self.engine, "checkout", impatient)
        self.addCleanup(self.engine.dispose)  # the connections would stay as they are now
        self.addCleanup(event.remove, self.engine, "checkout", impatient)

    def begun(self, left=60):
        self.again()
        self.reading()
        self.post("save", answers=OLD)
        self.nearly_over(left)

    def busy(self, *steps):
        """What the steps answer while somebody else writes for longer than they wait."""
        path = self.engine.url.database
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            try:
                return [step() for step in steps]
            finally:
                other.execute("ROLLBACK")

    def lost(self, action="save", answers=None, **more):
        """An answer in time which the database could not take."""
        [reply] = self.busy(lambda: self.post(action, 503, answers=answers or IN_TIME, **more))
        self.assertEqual(reply["error"], "integrity_unavailable")

    def end(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at = datetime.utcnow()
            db.session.commit()

    def draft(self):
        with self.app.app_context():
            return json.loads(db.session.get(MockExamSession, self.sid).reading_answers_json)

    def assert_collected(self, answers):
        self.end()
        self.assertEqual(self.post("expire"), dict(ok=True, next="finished", auto=True))
        self.assertEqual(self.draft(), answers)
        self.assertEqual(self.reading_score(), int(answers == IN_TIME))

    def beat(self, status=200, **more):
        body = dict(type="heartbeat", client_ts=1, queued_ms=0) | more
        return self.post("event", status, **body)

    # -- they count ------------------------------------------------------------------------
    def test_answers_in_time_outlast_a_busy_database(self):
        """Saved or handed in, and whatever the page sends next, before or after the deadline."""
        late = {"save": dict(answers=LATE), "submit": dict(answers=LATE)}
        for how in ("save", "submit"):
            for then in ("expire", "resume", "event", "save", "submit"):
                with self.subTest(how, then=then):
                    self.begun()
                    self.lost(how)
                    self.assertEqual(self.draft(), OLD)
                    self.end()
                    if then == "event":
                        reply = self.beat()
                    else:
                        reply = self.post(then, **late.get(then, {}))
                    self.assertEqual(reply, dict(ok=True, next="finished", auto=True))
                    self.assertEqual((self.draft(), self.reading_score()), (IN_TIME, 1))

    def test_the_next_request_stores_them(self):
        """The page asks again every three seconds. A restart of the server loses nothing then."""
        for then in ("event", "resume"):
            with self.subTest(then):
                self.begun()
                self.lost()
                reply = self.beat() if then == "event" else self.post("resume")
                self.assertEqual(self.draft(), IN_TIME)
                self.assertEqual(reply.get("answers", IN_TIME), IN_TIME)
                self.assertEqual(arrivals._unsaved, {})
                self.assert_collected(IN_TIME)

    def test_listening_and_its_shorter_deadline(self):
        """The end of the recording brings the deadline forward."""
        self.start()
        self.post("save", answers={"q11": "wrong"})
        self.lost(answers={"q11": "Monday"})
        self.finish_audio()
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual(json.loads(row.listening_answers_json), {"q11": "Monday"})
            row.listening_deadline_at = datetime.utcnow()
            db.session.commit()
        self.assertEqual(self.post("expire"), dict(ok=True, next="reading", auto=True))
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            self.assertEqual((row.listening_correct, row.reading_answers_json), (1, None))

    def test_failures_after_the_writer_slot(self):
        """Nothing of the request is stored then, so its answers are remembered all the same."""

        def locked(*_args):
            raise OperationalError("COMMIT", {}, sqlite3.OperationalError("database is locked"))

        for how in ("save", "submit"):
            with self.subTest(how):
                self.begun()
                event.listen(self.engine, "commit", locked)
                try:
                    self.post(how, 503, answers=IN_TIME)
                finally:
                    event.remove(self.engine, "commit", locked)
                self.assertEqual(self.draft(), OLD)
                self.assert_collected(IN_TIME)

    def test_waiting_in_line_for_too_long(self):
        self.begun()
        with patch.object(arrivals, "WAIT", 0.2):
            slow, quick = self.race(
                lambda: self.post("save", answers=OLD),
                lambda: self.post("save", 503, answers=IN_TIME),
            )
        self.assertTrue(slow["saved"])
        self.assertEqual(quick["error"], "integrity_unavailable")
        self.assert_collected(IN_TIME)

    def test_a_browser_which_collects_the_section(self):
        self.begun()
        self.lost()
        self.end()
        self.web("submit-reading", answers=LATE)
        self.assertEqual((self.draft(), self.reading_score()), (IN_TIME, 1))

    # -- their order -----------------------------------------------------------------------
    def test_the_newest_counts(self):
        self.begun()
        self.lost(answers=LATE)
        self.lost()
        self.assert_collected(IN_TIME)

    def test_what_is_saved_later_replaces_them(self):
        for how in ("save", "submit"):
            with self.subTest(how):
                self.begun()
                self.lost(answers=LATE)
                self.post(how, answers=IN_TIME)
                self.assertEqual(self.draft(), IN_TIME)
                if how == "save":
                    self.assertTrue(self.beat()["ok"])
                    self.assert_collected(IN_TIME)
                self.assertEqual(arrivals._unsaved, {})

    def test_an_older_save_does_not_replace_a_newer_one(self):
        """The two went out side by side, and the network held up the first one."""
        first, second = ({"browser": "page-alpha", "save": n} for n in (1, 2))
        self.begun()
        self.post("save", answers=IN_TIME, **second)
        self.assertTrue(self.post("save", answers=LATE, **first)["saved"])
        self.assertEqual(self.draft(), IN_TIME)
        self.begun()
        self.lost(**second)
        self.lost(answers=LATE, **first)
        self.assertTrue(self.post("save", answers=LATE, **first)["saved"])
        self.assertEqual(self.draft(), IN_TIME)
        self.post("save", answers=LATE, browser="page-beta", save=1)
        self.assertEqual(self.draft(), LATE, "another page counts for itself")

    def test_numbers_are_checked(self):
        self.begun()
        for wrong in (
            dict(save=1),
            dict(browser="page-alpha"),
            dict(browser="page-alpha", save=0),
            dict(browser="page-alpha", save=True),
            dict(browser="page-alpha", save="1"),
            dict(browser="p" * 41, save=1),
            dict(browser="page-alpha", save=1, more=1),
        ):
            with self.subTest(wrong):
                self.post("save", 400, answers=IN_TIME, **wrong)
        self.post("resume", 400, browser="page-alpha", save=1)
        self.assertEqual(self.draft(), OLD)

    # -- they do not count -----------------------------------------------------------------
    def test_late_answers_never_count(self):
        for how in ("save", "submit"):
            with self.subTest(how):
                self.begun(left=0)
                self.lost(how, LATE)
                self.assertEqual(arrivals._unsaved, {})
                self.assert_collected(OLD)

    def test_the_deadline_under_the_writer_slot_decides(self):
        """It may have moved since the request was read."""
        self.begun()
        self.lost(answers=LATE)
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at = datetime.utcnow() - timedelta(seconds=5)
            db.session.commit()
        self.assertTrue(self.post("expire")["auto"])
        self.assertEqual(self.draft(), OLD)

    def test_nothing_changes_once_it_is_handed_in(self):
        self.begun()
        self.lost(answers=LATE)
        with self.app.app_context(), patch.object(arrivals, "catch_up"):
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at = datetime.utcnow()
            db.session.commit()
            web.collect_expired(row, "reading", None)
        for action, body in (("expire", {}), ("resume", {}), ("submit", dict(answers=LATE))):
            self.assertEqual(self.post(action, **body), dict(ok=True, next="finished"))
        self.assertEqual(self.draft(), OLD)
        with self.app.app_context():
            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(), 1)

    def test_answers_which_would_be_refused_are_refused_later(self):
        """Another device, another page, a locked or a hidden one, and unusable answers."""
        other = {"headers": {**self.headers, "X-Desktop-Device": OTHER}}

        def lock():
            self.offline(12)
            self.send("hidden", 1, 3200)
            self.assertTrue(self.send("visible", 2)["is_locked"])

        cases = {
            "another device": (None, other),
            "another page": (None, {"page": "e" * 32}),
            "locked": (lock, {}),
            "hidden": (lambda: self.send("hidden", 5), {}),
            "unknown question": (None, {"answers": {"unknown": "x"}}),
            "no text": (None, {"answers": {"q1": 1}}),
            "too much": (None, {"answers": {"q1": "x" * 1025}}),
            "far too much": (None, {"answers": {"q1": "x" * 100_001}}),
        }
        for name, (before, more) in cases.items():
            for then in ("expire", "event"):
                with self.subTest(name, then=then):
                    self.begun()
                    if before:
                        before()
                    self.lost(**{"answers": LATE, **more})
                    if name == "far too much":
                        self.assertEqual(arrivals._unsaved, {}, "not worth the room")
                    if then == "event":
                        self.beat()
                        self.assertEqual(self.draft(), OLD)
                    self.assert_collected(OLD)

    def test_what_the_teacher_allows_later_does_not_reach_back(self):
        """Unlocked, or another device registered: that holds from then on."""
        self.begun()
        self.offline(12)
        self.send("hidden", 1, 3200)
        self.assertTrue(self.send("visible", 2)["is_locked"])
        self.lost(answers=LATE)
        with self.app.app_context():
            service.admin_action(self.exam, self.sid, "unlock")
        self.assertEqual(self.post("resume")["answers"], OLD)
        other = {**self.headers, "X-Desktop-Device": OTHER}
        self.lost(answers=LATE, headers=other)
        with self.app.app_context():
            service.admin_action(self.exam, self.sid, "reset-device")
        self.prepare(headers=other)
        self.assertEqual(self.post("resume", headers=other)["answers"], OLD)

    def test_another_device_does_not_push_them_out(self):
        self.begun()
        self.lost()
        other = {**self.headers, "X-Desktop-Device": OTHER}
        self.lost(answers=LATE, headers=other)
        self.assertEqual(self.post("resume")["answers"], IN_TIME)

    # -- a teacher who compares sittings ---------------------------------------------------
    def saves(self):
        with self.app.app_context():
            return saves.of(db.session.get(MockExamSession, self.sid))[0]

    def test_an_edit_is_on_record_although_the_answers_are_the_old_ones_again(self):
        """See ``mock_exam_duplicates``. Only what may count is an edit, a repetition is none."""
        self.app.config["MOCK_EXAM_REPLACEMENT_ENABLED"] = True
        self.addCleanup(self.app.config.pop, "MOCK_EXAM_REPLACEMENT_ENABLED")
        mine, other = {}, {"page": "e" * 32}
        many = [(OLD, mine)] * arrivals.FEW
        for name, sent, more in (
            ("changed and changed back", [(IN_TIME, mine), (OLD, mine)], 1),
            ("the old ones are repeated", [(OLD, mine), (OLD, mine)], 0),
            ("a page which may not write", [(IN_TIME, other), (OLD, mine)], 0),
            ("more than are remembered", [(IN_TIME, mine), *many], 1),
            ("repeated more often than that", [(OLD, mine), *many], 0),
            ("really changed", [(OLD, mine), (IN_TIME, mine)], 1),
        ):
            with self.subTest(name):
                self.begun()
                before = self.saves()
                for answers, page in sent:
                    self.lost(answers=answers, **page)
                self.assertLessEqual(max(map(len, arrivals._unsaved.values())), arrivals.FEW)
                self.assertEqual(self.saves(), before)
                self.beat()
                self.assertEqual(self.saves(), before + more)
                self.assertEqual(self.draft(), sent[-1][0])
                self.assertEqual(arrivals._unsaved, {})
                self.beat()
                self.assertEqual(self.saves(), before + more)

    # -- the proctoring record -------------------------------------------------------------
    def test_a_departure_which_is_reported_later_does_not_undo_them(self):
        """They were sent before it. The departure itself counts as ever."""
        for then in ("resume", "expire"):
            with self.subTest(then):
                self.begun()
                self.offline(30)
                self.lost()
                if then == "expire":
                    self.end()
                away = [
                    dict(type=kind, client_ts=n, queued_ms=ms)
                    for n, (kind, ms) in enumerate(
                        [("hidden", 25000), ("visible", 20000), ("hidden", 15000)], 1
                    )
                ]
                back = dict(type="visible", client_ts=4, queued_ms=10000)
                self.post(then, 409 if then == "resume" else 200, trail=[*away, back])
                self.assertEqual(self.draft(), IN_TIME)
                locked, leaves, _silences = self.proctored()
                self.assertEqual((locked, leaves), (True, 2))

    def test_the_record_is_that_of_a_quiet_exam(self):
        self.begun()
        self.lost()
        self.assert_collected(IN_TIME)
        self.assertEqual(self.proctored(), (False, 0, 0))

    def test_reading_the_draft_elsewhere_records_nothing(self):
        """The browser page shows what counts, by the same rules, and changes nothing."""
        for page, answers in (("b" * 32, IN_TIME), ("e" * 32, OLD)):
            with self.subTest(page=page):
                self.begun()
                self.lost(page=page)
                with self.app.app_context():
                    row = db.session.get(MockExamSession, self.sid)
                    url = f"/api/exam/{row.exam_id}/session/{row.access_token}/draft/reading"
                reply = self.app.test_client().get(url)
                self.assertEqual(reply.json["answers"], answers)
                self.assertEqual(self.draft(), OLD)


for name in dir(DesktopLastSecondsTest):  # those of the base run in their own module
    if name.startswith("test_") and name not in vars(DesktopLastSecondsTest):
        setattr(DesktopLastSecondsTest, name, None)

if __name__ == "__main__":
    unittest.main()
