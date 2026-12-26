"""Two requests for one sitting: the order in which they arrived decides, not the database."""

import json
import threading
import unittest
from datetime import datetime, timedelta
from io import BytesIO
from unittest.mock import patch

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from models import ExamIntegrityEvent, ExamIntegrityState, MockExamSession, db
from services import exam_integrity as integrity
from services import mock_exam_arrivals as arrivals
from services import mock_exam_sitting as sitting
from tests.arrival_race import Race
from tests.test_mock_exam_paper_copy import WebPaperTest

IN_TIME, OLD = {"1": "TRUE"}, {"1": "FALSE"}
BUSY = OperationalError("", {}, Exception("database is locked"))


class ArrivalTest(Race, WebPaperTest):
    gate = (sitting, "begin_write")

    def send(self, section, how, answers=OLD):
        """(status, body) of one request of its own browser tab."""
        client = self.s.app.test_client()
        if how == "page":
            return client.get(f"{self.s.process_url}/{section}").status_code, None
        if how == "draft":
            reply = client.put(f"{self.s.api_url}/draft/{section}", json={"answers": answers})
        else:
            reply = client.post(f"{self.s.api_url}/submit-{section}", json={"answers": answers})
        return reply.status_code, reply.get_json()

    def begun(self, section):
        """A running section with an old wrong answer."""
        self.fresh_sitting()
        self.begin(section)
        self.assertEqual(self.draft(section, OLD), 200)

    def end(self, section="reading"):
        """The deadline, which is now."""
        self.s.expire(section, 0)

    def kept(self, section):
        with self.s.app.app_context():
            row = self.row()
            return (
                json.loads(getattr(row, section + "_answers_json")),
                getattr(row, section + "_auto_submitted"),
            )

    def test_answers_in_time_are_not_overtaken_by_a_late_hand_in(self):
        for section in ("listening", "reading"):
            for how, status in (("submit", 200), ("page", 302), ("draft", 409)):
                for overtaken in (True, False):
                    with self.subTest(section, how=how, overtaken=overtaken):
                        self.begun(section)
                        saved, late = self.race(
                            lambda s=section: self.send(s, "draft", IN_TIME),
                            lambda s=section, h=how: self.send(s, h),
                            overtaken,
                            lambda s=section: self.end(s),
                        )
                        self.assertEqual((saved[0], late[0]), (200, status))
                        if how == "submit":
                            self.assertTrue(late[1]["auto_submitted"])
                        self.assertEqual(self.score(section), (1, 1))
                        self.assertEqual(self.kept(section), (IN_TIME, True))

    def test_hand_in_in_time_is_not_overtaken_by_the_collection(self):
        for how, status in (("submit", 200), ("page", 302), ("draft", 409)):
            for overtaken in (True, False):
                with self.subTest(how, overtaken=overtaken):
                    self.begun("reading")
                    mine, late = self.race(
                        lambda: self.send("reading", "submit", IN_TIME),
                        lambda h=how: self.send("reading", h),
                        overtaken,
                        self.end,
                    )
                    self.assertEqual((mine[0], late[0]), (200, status))
                    self.assertFalse(mine[1]["auto_submitted"])
                    if how == "submit":
                        self.assertEqual(late[1], {"ok": True, "already_submitted": True})
                    self.assertEqual(self.score("reading"), (1, 1))
                    self.assertEqual(self.kept("reading"), (IN_TIME, False))

    def test_late_answers_never_count_in_any_order(self):
        for first in ("draft", "submit", "page"):
            for second in ("draft", "submit"):
                for overtaken in (True, False):
                    with self.subTest(first, second=second, overtaken=overtaken):
                        self.begun("reading")
                        self.end()
                        self.race(
                            lambda how=first: self.send("reading", how, IN_TIME),
                            lambda how=second: self.send("reading", how, IN_TIME),
                            overtaken,
                        )
                        self.assertEqual(self.score("reading"), (0, 1))
                        self.assertEqual(self.kept("reading"), (OLD, True))

    def test_newest_answers_win_however_slow_the_older_ones_are(self):
        for overtaken in (True, False):
            with self.subTest(overtaken=overtaken):
                self.begun("reading")
                self.race(
                    lambda: self.send("reading", "draft", {"1": "NOT GIVEN"}),
                    lambda: self.send("reading", "draft", IN_TIME),
                    overtaken,
                )
                self.end()
                self.page("reading", 302)
                self.assertEqual(self.score("reading"), (1, 1))

    def test_place_is_taken_before_anything_is_read(self):
        """A request which arrived in time may wait for the database even to find its sitting."""
        from api import mock_exam_student as routes

        find, held, free = routes._runtime_session, threading.Event(), threading.Event()

        def slow(*args):
            if threading.current_thread().name == "early":
                held.set()
                free.wait(20)
            return find(*args)

        self.begun("reading")
        replies = []
        early = threading.Thread(
            name="early", target=lambda: replies.append(self.send("reading", "draft", IN_TIME))
        )
        late = threading.Thread(target=lambda: self.send("reading", "submit"))
        with patch.object(routes, "_runtime_session", slow):
            early.start()
            self.assertTrue(held.wait(10))
            self.end()
            late.start()
            late.join(0.3)
            free.set()
            early.join(30)
            late.join(30)
        self.assertEqual(replies[0][0], 200)
        self.assertEqual(self.score("reading"), (1, 1))

    def test_answers_announced_in_time_and_sent_later_are_late(self):
        outer = self

        class Slow(BytesIO):
            def read(self, *size):
                outer.end()
                return super().read(*size)

            def readinto(self, buffer):
                outer.end()
                return super().readinto(buffer)

        body = json.dumps({"answers": IN_TIME}).encode()
        for largest in (arrivals.LARGEST, 1):
            with self.subTest(largest), patch.object(arrivals, "LARGEST", largest):
                self.begun("reading")
                reply = self.s.client.put(
                    self.s.api_url + "/draft/reading",
                    input_stream=Slow(body),
                    content_length=len(body),
                    content_type="application/json",
                )
                self.assertEqual(reply.status_code, 409)
                self.assertEqual(self.kept("reading"), (OLD, True))

    def test_every_address_which_changes_a_sitting_has_a_place(self):
        values = {"exam_id": 1, "token": "t", "section": "reading"}
        found = set()
        for rule in self.s.app.url_map.iter_rules():
            exam = rule.endpoint.startswith(("api_mock_exam_", "mock_exam_student."))
            if exam and rule.methods & {"POST", "PUT"} and "token" in rule.arguments:
                address = rule.build(values, append_unknown=False)[1]
                self.assertTrue(arrivals.ADDRESS.fullmatch(address), address)
                found.add(rule.endpoint)
        self.assertEqual(len(found), 7, found)

    def test_other_students_do_not_wait(self):
        self.begun("reading")
        with self.s.app.app_context():
            mine = self.row()
            same = ("exam_id", "current_section", "listening_submitted_at")
            same += ("reading_started_at", "reading_deadline_at")
            other = MockExamSession(student_name="Another Student", access_token="another")
            for name in same:
                setattr(other, name, getattr(mine, name))
            db.session.add(other)
            db.session.commit()
        url = self.s.api_url.replace(self.s.token, "another") + "/draft/reading"
        _mine, theirs = self.race(
            lambda: self.send("reading", "draft", IN_TIME),
            lambda: self.s.app.test_client().put(url, json={"answers": OLD}).status_code,
        )
        self.assertEqual(theirs, 200)
        self.assertEqual(self.done, ["second", "first"])

    def test_proctoring_record_is_the_same_in_both_orders(self):
        def record():
            return [
                {c.name: getattr(row, c.name) for c in model.__table__.columns}
                for model in (ExamIntegrityState, ExamIntegrityEvent)
                for row in db.session.scalars(select(model))
            ]

        for overtaken in (True, False):
            with self.subTest(overtaken=overtaken):
                self.begun("reading")
                with self.s.app.app_context():
                    integrity.set_policy(self.s.exam_id, "enforce")
                    for kind in ("ack", "hello", "hidden"):
                        event = {
                            "type": kind,
                            "section": "reading",
                            "device_id": "device-alpha",
                            "page_id": "page-alpha",
                            "client_ts": 1,
                        }
                        integrity.record_event(
                            self.s.exam_id, self.s.session_id, event, current_section="reading"
                        )
                    before = record()
                self.assertGreater(len(before), 3)
                self.race(
                    lambda: self.send("reading", "draft", IN_TIME),
                    lambda: self.send("reading", "submit"),
                    overtaken,
                    self.end,
                )
                with self.s.app.app_context():
                    self.assertEqual(record(), before)
                self.assertEqual(self.score("reading"), (1, 1))

    def busy(self, section, how, answers):
        """The database stays occupied for longer than one request waits."""
        with patch.object(sitting, "begin_write", side_effect=BUSY):
            status, reply = self.send(section, how, answers)
        self.assertEqual(status, 503)
        if how != "page":
            self.assertEqual(reply["code"], "not_saved")

    def test_answers_in_time_outlast_a_busy_database(self):
        for section in ("listening", "reading"):
            for how in ("draft", "submit"):
                for then in ("page", "submit", "draft"):
                    with self.subTest(section, how=how, then=then):
                        self.begun(section)
                        self.busy(section, how, IN_TIME)
                        self.end(section)
                        self.busy(section, then, OLD)  # the collection may fail as well
                        self.send(section, then, OLD)
                        self.assertEqual(self.score(section), (1, 1))
                        self.assertEqual(self.kept(section), (IN_TIME, True))

    def test_only_the_newest_answers_in_time_are_remembered(self):
        def saved():
            self.assertEqual(self.send("reading", "draft", IN_TIME)[0], 200)

        for then in (saved, lambda: self.busy("reading", "draft", IN_TIME)):
            with self.subTest(then):
                self.begun("reading")
                self.busy("reading", "draft", {"1": "NOT GIVEN"})
                then()
                self.end()
                self.busy("reading", "submit", {"1": "NOT GIVEN"})  # too late
                self.page("reading", 302)
                self.assertEqual(self.kept("reading"), (IN_TIME, True))

    def test_no_answers_at_all_are_answers_as_well(self):
        """The student has taken everything back, and loads the page again."""
        self.begun("reading")
        self.busy("reading", "draft", {})
        reply = self.s.client.get(self.s.api_url + "/draft/reading").get_json()
        self.assertEqual(reply["answers"], {})
        self.end()
        self.page("reading", 302)
        self.assertEqual(self.kept("reading"), ({}, True))

    def test_receipt_tells_what_became_of_a_hand_in(self):
        def receipt(section, status=200):
            reply = self.s.client.get(f"{self.s.api_url}/receipt/{section}")
            self.assertEqual(reply.status_code, status)
            data = reply.get_json()
            if status == 200:  # pages set their countdown by it
                shown = datetime.fromisoformat(data.pop("now").removesuffix("Z"))
                self.assertLess(abs(datetime.utcnow() - shown), timedelta(seconds=5))
            return data

        for section, after in (("listening", ""), ("reading", ""), ("writing", "/result")):
            with self.subTest(section):
                self.fresh_sitting()
                self.begin(section)
                self.busy(section, "submit", IN_TIME)
                address = self.s.process_url + after
                known = {"ok": True, "submitted": False, "next_url": address}
                self.assertEqual(receipt(section), known)
                self.assertEqual(self.send(section, "submit", IN_TIME)[0], 200)
                self.assertEqual(receipt(section), {**known, "submitted": True})
                again = {"ok": True, "already_submitted": True}
                self.assertEqual(self.send(section, "submit", OLD), (200, again))
        self.assertEqual(receipt("speaking", 404)["error"], "unsupported_section")
        self.change(lambda row: setattr(row, "status", MockExamSession.STATUS_REPLACED))
        self.assertEqual(receipt("writing", 409)["code"], "replaced")

    def test_unusable_answers_are_not_remembered(self):
        self.begun("reading")
        for answers in (["TRUE"], {"1": "x" * 200_000}, None):
            self.busy("reading", "draft", answers)
        self.end()
        self.page("reading", 302)
        self.assertEqual(self.kept("reading"), (OLD, True))

    def test_collection_never_passes_answers_which_still_wait(self):
        """It gives up after a while instead. The page asks again."""
        self.begun("reading")
        with patch.object(arrivals, "WAIT", 0.1):
            saved, late = self.race(
                lambda: self.send("reading", "draft", IN_TIME),
                lambda: self.send("reading", "submit"),
                between=self.end,
            )
        self.assertEqual((saved[0], late[0], late[1]["code"]), (200, 503, "not_saved"))
        self.assertTrue(self.send("reading", "submit")[1]["auto_submitted"])
        self.assertEqual(self.score("reading"), (1, 1))


if __name__ == "__main__":
    unittest.main()
