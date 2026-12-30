"""The newest answers of a question-type task stay, in whatever order its saves arrive.

Synthetic papers and a database of its own. The pages are in test_question_type_draft_browser.py.
"""

import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from flask import has_request_context, request
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from models import QuestionTypePracticeAttempt, StudentProfile, db
from services import mock_exam_arrivals as arrivals
from services import question_type_drafts as drafts
from services.question_type_assignments import assignment_url, create_assignment
from services.task_date_gate import beijing_today
from tests import test_question_type_practice_routes as base
from tests.exam_integrity_e2e_support import exam_payload


def assign(test, pace="training", subject="reading"):
    """(address of the page, address of its draft) of a task for today."""
    payload = exam_payload(subject)
    [unit] = payload.get("sections") or payload["passages"]
    question = {"id": "2", "number": 2, "answer": "learning matters", "title": "This means ______."}
    unit["groups"].append(
        {"group_id": "g2", "type": 3, "desc": "Write two words.", "questions": [question]}
    )
    for group in unit["groups"]:
        group["question_group_id"] = group["group_id"]
    with test.app.app_context():
        task = create_assignment(
            profile=StudentProfile.query.first(),
            snapshot={
                "task_type": base.TASK_TYPE,
                "subject": subject,
                "standard_type": "judgment",
                "pace": pace,
                "snapshot_hash": "synthetic",
                "group_ids": ["g1", "g2"],
                "question_count": 2,
                "payload": payload,
            },
            creator_id=test.staff_id,
            due_date=beijing_today().isoformat(),
            planned_minutes=15,
        )
        db.session.commit()
        page = assignment_url(task)
        token = page.partition("token=")[2].partition("&")[0]
        return page, f"/api/question-type-practice/task/{task.id}/draft?token={token}"


class Page:
    """What a page in some browser remembers of the draft. ``numbers`` is shared by its tabs."""

    def __init__(self, test, name, browser, numbers):
        self.test, self.name, self.browser, self.numbers = test, name, browser, numbers
        self.client = test.app.test_client()
        self.read()

    def read(self):
        reply = self.client.get(self.test.draft)
        self.test.assertEqual(reply.status_code, 200)
        # Otherwise a browser lets only one request at a time through to this address.
        self.test.assertIn("no-store", reply.headers["Cache-Control"])
        self.base = reply.json["version"]
        return reply.json["answers"]

    def write(self, **answers):
        """The request, to be sent whenever the network gets it through."""
        self.numbers[self.browser] = self.numbers.get(self.browser, 0) + 1
        body = {"answers": answers, "browser": self.browser, "save": self.numbers[self.browser]}
        return {**body, "page": self.name, "base": self.base}

    def send(self, body, receipt=True):
        reply = self.client.put(self.test.draft, json=body)
        if receipt and reply.status_code == 200:
            self.base = reply.json["version"]
        return reply


class DraftTest(base.QuestionTypePracticeRouteTest):
    pace = "training"

    def setUp(self):
        super().setUp()
        drafts._orders.clear()  # every test has an attempt 1
        self.address, self.draft = assign(self, self.pace)
        self.numbers = {}

    def page(self, name, browser="ipad"):
        return Page(self, name, browser, self.numbers)

    def stored(self):
        with self.app.app_context():
            return json.loads(QuestionTypePracticeAttempt.query.one().answers_json)

    def refused(self, reply, superseded):
        self.assertEqual((reply.status_code, reply.json["ok"]), (409, False), reply.json)
        self.assertEqual(reply.json["error"], "draft_changed")
        self.assertIs(reply.json["superseded"], superseded)
        self.assertEqual(reply.json["answers"], self.stored(), "what counts, to go on from")
        self.assertNotIn("submitted", reply.json)
        return reply.json["version"]

    def writer(self):
        found = self.app.test_client().get(self.draft).json["writer"]
        return found and (found["browser"], found["save"])

    def test_an_older_save_of_the_same_browser_replaces_nothing(self):
        first, second = self.page("a"), self.page("b")
        old = first.write(q1="FALSE")
        for answer in ("NOT GIVEN", "TRUE"):
            self.assertEqual(second.send(second.write(q1=answer)).status_code, 200)
        self.refused(first.send(old), True)
        self.assertEqual(self.stored(), {"q1": "TRUE"})
        self.assertEqual(self.page("c", "laptop").read(), {"q1": "TRUE"}, "and on another device")
        self.assertEqual(self.writer(), ("ipad", 3), "so a page can tell what is newer")

    def test_a_page_from_before_the_release_hears_that_its_older_save_is_done_with(self):
        """It would repeat a save which was refused, as the newest one."""
        body = {"answers": {"q1": "FALSE"}, "browser": "ipad", "save": 1}
        newer = {"answers": {"q1": "TRUE"}, "browser": "ipad", "save": 2}
        client = self.app.test_client()
        self.assertEqual(client.put(self.draft, json=newer).status_code, 200)
        reply = client.put(self.draft, json=body)
        self.assertEqual((reply.status_code, reply.json["ok"]), (200, True))
        self.assertIs(reply.json["superseded"], True)
        self.assertEqual(self.stored(), {"q1": "TRUE"})
        # Without a draft to compare with, another browser replaces it, as ever.
        body = {"answers": {"q1": "NOT GIVEN"}, "browser": "laptop", "save": 1}
        self.assertEqual(client.put(self.draft, json=body).status_code, 200)
        self.assertEqual(self.stored(), {"q1": "NOT GIVEN"})
        self.assertIs(client.put(self.draft, json=newer | {"save": 1}).json["superseded"], True)
        self.assertEqual(client.put(self.draft, json={"answers": {"q1": "x"}}).status_code, 200)
        self.assertEqual(self.stored(), {"q1": "x"})

    def test_a_page_which_went_on_from_an_older_draft_gets_the_newer_one(self):
        ipad, laptop = self.page("a"), self.page("b", "laptop")
        self.assertEqual(ipad.send(ipad.write(q1="TRUE")).status_code, 200)
        laptop.base = self.refused(laptop.send(laptop.write(q2="learning")), False)
        self.assertEqual(self.stored(), {"q1": "TRUE"})
        both = laptop.write(q1="TRUE", q2="learning")
        self.assertEqual(laptop.send(both).status_code, 200)
        self.assertEqual(self.stored(), {"q1": "TRUE", "q2": "learning"})
        # The same holds for two windows of one browser, side by side.
        window = self.page("c")
        self.assertEqual(ipad.read(), self.stored())
        self.assertEqual(window.send(window.write(q1="FALSE", q2="learning")).status_code, 200)
        self.refused(ipad.send(ipad.write(q1="TRUE", q2="learning matters")), False)
        self.assertEqual(self.stored(), {"q1": "FALSE", "q2": "learning"})

    def test_a_page_does_not_need_the_receipt_of_its_last_save(self):
        page = self.page("a")
        saves = [page.write(q1=text) for text in ("l", "le", "lea", "lear")]
        self.assertEqual(len({save["base"] for save in saves}), 1)
        self.assertEqual(page.send(saves[0], receipt=False).status_code, 200)
        self.assertEqual(page.send(saves[2], receipt=False).status_code, 200)
        self.refused(page.send(saves[1], receipt=False), True)
        self.assertEqual(self.stored(), {"q1": "lea"})
        # Unless somebody else has written meanwhile.
        laptop = self.page("b", "laptop")
        self.assertEqual(laptop.send(laptop.write(q1="lea", q2="x")).status_code, 200)
        self.refused(page.send(saves[3], receipt=False), False)

    def test_the_same_answers_are_the_same_draft(self):
        ipad, laptop = self.page("a"), self.page("b", "laptop")
        self.assertEqual(ipad.send(ipad.write(q1="TRUE")).status_code, 200)
        laptop.read()
        self.assertEqual(ipad.send(ipad.write(q1="TRUE", q2="")).status_code, 200)
        self.assertEqual(laptop.send(laptop.write(q1="FALSE")).status_code, 200)

    def test_after_a_restart_an_older_save_still_replaces_nothing(self):
        first, second = self.page("a"), self.page("b")
        old = first.write(q1="FALSE")
        self.assertEqual(second.send(second.write(q1="TRUE")).status_code, 200)
        drafts._orders.clear()
        self.assertIsNone(self.writer())
        self.refused(first.send(old), False)
        self.assertEqual(second.send(second.write(q1="TRUE", q2="x")).status_code, 200)

    def test_what_was_changed_without_a_save_belongs_to_nobody(self):
        """Such as an answer which was put right in the database."""
        page = self.page("a")
        self.assertEqual(page.send(page.write(q1="TRUE")).status_code, 200)
        with self.app.app_context():
            QuestionTypePracticeAttempt.query.one().answers_json = '{"q1": "FALSE"}'
            db.session.commit()
        self.assertIsNone(self.writer())
        self.refused(page.send(page.write(q1="TRUE", q2="x")), False)

    def test_the_staff_hears_that_a_task_was_handed_in(self):
        """Students are told so by the check of the date, before this one."""
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"], session["_fresh"] = str(self.staff_id), True
        submit = self.draft.replace("/draft?", "/submit?")
        self.assertEqual(client.post(submit, json={"answers": {"1": "TRUE"}}).status_code, 200)
        for reply in (client.get(self.draft), client.put(self.draft, json={"answers": {"1": "x"}})):
            self.assertEqual((reply.status_code, reply.json["error"]), (409, "already_submitted"))
            self.assertTrue(reply.json["submitted"] and reply.json["next_url"])
        self.assertEqual(self.stored(), {"1": "TRUE"})

    def test_the_memory_for_the_order_has_a_limit(self):
        with patch.multiple(drafts, MOST=2, BROWSERS=2):
            for name in "abc":
                page = self.page(name, name)
                self.assertEqual(page.send(page.write(q1=name)).status_code, 200)
            [order] = drafts._orders.values()
            self.assertEqual(list(order["browsers"]), ["b", "c"])
            for _ in range(2):
                self.address, self.draft = assign(self, self.pace)
                page = self.page("a", "a")
                self.assertEqual(page.send(page.write(q1="x")).status_code, 200)
            self.assertEqual(len(drafts._orders), 2)
            self.assertEqual(self.writer(), ("a", self.numbers["a"]), "the latest ones are kept")

    def test_what_cannot_be_an_order_is_not_one(self):
        client = self.app.test_client()
        newest = {"browser": "ipad", "save": 9}
        self.assertEqual(client.put(self.draft, json={"answers": {}, **newest}).status_code, 200)
        for more in (
            {"browser": "ipad", "save": "1"},
            {"browser": "ipad", "save": True},
            {"browser": "ipad", "save": -1},
            {"browser": ["ipad"], "save": 1},
            {"browser": "", "save": 1, "page": {}, "base": 7},
            {"base": None, "page": None},
        ):
            with self.subTest(more):
                body = {"answers": {"q1": str(more)}, **more}
                self.assertEqual(client.put(self.draft, json=body).status_code, 200)
                self.assertEqual(self.stored(), body["answers"])
        for body in ({"answers": []}, {"answers": None}, [], "x"):
            self.assertEqual(client.put(self.draft, json=body).status_code, 400, body)
        body = {"answers": {"q1": "y"}, "browser": "laptop", "save": 1}
        self.assertEqual(client.put(self.draft, json=body).status_code, 200)
        for name in (None, "", "x" * 41, 7):  # all are pages without a name, and not the same one
            body = {"answers": {"q1": "x"}, "base": "another draft", "page": name}
            reply = client.put(self.draft, json=body)
            self.assertEqual((reply.status_code, reply.json["superseded"]), (200, True), name)

    def test_a_page_which_starts_over_names_no_draft_but_keeps_the_order(self):
        """It has not read any. The answers of the task from before are to go."""
        page, other = self.page("a"), self.page("b")
        self.assertEqual(other.send(other.write(q1="TRUE")).status_code, 200)
        first, second = page.write(q2="old"), page.write(q2="new")
        del first["base"], second["base"]
        self.assertEqual(page.send(second).status_code, 200)
        self.assertEqual(self.stored(), {"q2": "new"})
        self.refused(page.send(first), True)

    def test_a_save_which_fails_does_not_count_as_the_newest(self):
        page = self.page("a")
        first, second = page.write(q1="TRUE"), page.write(q1="FALSE")
        error = OperationalError("COMMIT", {}, Exception("database is locked"))
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        with patch.object(db.session, "commit", side_effect=error):
            self.assertEqual(page.send(second).status_code, 500)
        self.assertIsNone(self.writer())
        self.assertEqual(page.send(first).status_code, 200)
        self.assertEqual(self.stored(), {"q1": "TRUE"})


class BusyTest(DraftTest):
    """Requests which wait for the database at the same time. It serves them in any order."""

    pace = "exam"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "synthetic.db"
        self.database = f"sqlite:///{self.file}"
        super().setUp()
        self.app.wsgi_app = arrivals.Line(self.app.wsgi_app)
        self.assertEqual(self.app.test_client().get(self.address).status_code, 200)

    def while_busy(self, *requests, then=lambda: None):
        """Send them one by one while somebody else writes. ``then`` is before that ends."""
        waiting, replies = threading.Semaphore(0), [None] * len(requests)
        original = arrivals.Place.take

        def queued(place):
            first = not place.at
            original(place)
            if first:
                waiting.release()

        other = sqlite3.connect(self.file, isolation_level=None)
        self.addCleanup(other.close)
        other.execute("BEGIN IMMEDIATE")
        with patch.object(arrivals.Place, "take", queued):
            threads = []
            for index, run in enumerate(requests):

                def answer(index=index, run=run):
                    replies[index] = run()

                threads.append(threading.Thread(target=answer))
                threads[-1].start()
                self.assertTrue(waiting.acquire(timeout=5))
            then()
            other.execute("ROLLBACK")
            for thread in threads:
                thread.join(10)
        return replies

    def test_whichever_is_served_first_the_newest_stays(self):
        page = self.page("a")
        for turn in range(6):
            saves = [page.write(q1=f"{turn} {text}") for text in ("old", "newer", "newest")]
            order = saves if turn % 2 else saves[::-1]
            sent = [lambda save=save: page.send(save, receipt=False) for save in order]
            replies = self.while_busy(*sent)
            self.assertEqual(self.stored(), {"q1": f"{turn} newest"})
            for save, reply in zip(order, replies, strict=True):
                self.assertIn(reply.status_code, (200, 409))
                if save is saves[-1]:
                    self.assertEqual(reply.status_code, 200)
            page.read()

    def test_the_next_one_waits_until_the_order_of_the_last_one_is_noted(self):
        """The database lets it in as soon as that one is stored."""
        client, commit = self.app.test_client(), db.session.commit
        older, newer = ({"answers": {"q1": str(n)}, "browser": "ipad", "save": n} for n in (1, 2))
        stored, replies = threading.Event(), []

        def slow_commit():
            commit()
            if not stored.is_set():
                stored.set()
                time.sleep(0.4)

        def send(body):
            replies.append(self.app.test_client().put(self.draft, json=body).json)

        with patch.object(db.session, "commit", slow_commit):
            first = threading.Thread(target=send, args=(newer,))
            first.start()
            self.assertTrue(stored.wait(5))
            self.assertTrue(client.put(self.draft, json=older).json.get("superseded"))
            first.join(5)
        self.assertEqual((self.stored(), len(replies)), ({"q1": "2"}, 1))

    def test_a_save_which_waited_changes_nothing_that_was_handed_in_meanwhile(self):
        page = self.page("a")
        to = self.draft.replace("/draft?", "/submit?")
        sent, reply = self.while_busy(
            lambda: self.app.test_client().post(to, json={"answers": {"1": "TRUE"}}),
            lambda: page.send(page.write(q1="FALSE")),
        )
        self.assertEqual((sent.status_code, sent.json["result"]["correct"]), (200, 1))
        self.assertEqual((reply.status_code, reply.json["ok"]), (403, False))
        self.assertEqual(self.stored(), {"1": "TRUE"})

    def test_collect_after_an_in_time_save_reads_the_committed_answers(self):
        page = self.page("a")
        self.assertEqual(page.send(page.write(**{"1": "FALSE"})).status_code, 200)
        ready, finish = threading.Event(), threading.Event()
        until = datetime.utcnow() + timedelta(seconds=0.6)
        with self.app.app_context():
            QuestionTypePracticeAttempt.query.one().deadline_at = until
            db.session.commit()

        def updated(session, context):
            if has_request_context() and request.method == "PUT":
                ready.set()
                self.assertTrue(finish.wait(4))

        event.listen(Session, "after_flush", updated)
        self.addCleanup(event.remove, Session, "after_flush", updated)
        with ThreadPoolExecutor(2) as pool:
            save = pool.submit(page.send, page.write(**{"1": "TRUE"}))
            self.assertTrue(ready.wait(2))
            self.assertLess(datetime.utcnow(), until)
            time.sleep(max(0, (until - datetime.utcnow()).total_seconds()) + 0.03)
            to = self.draft.replace("/draft?", "/submit?")
            submit = pool.submit(self.app.test_client().post, to, json={"answers": {"1": "FALSE"}})
            time.sleep(0.1)
            finish.set()
            self.assertEqual(save.result().status_code, 200)
            self.assertEqual(submit.result().json["result"]["correct"], 1)
        with self.app.app_context():
            row = QuestionTypePracticeAttempt.query.one()
            self.assertEqual(json.loads(row.answers_json), {"1": "TRUE"})
            self.assertEqual(row.correct_count, 1)
            self.assertNotIn("g1", json.loads(row.wrong_group_ids_json))
            self.assertEqual(row.task.accuracy, row.accuracy)

    def test_sending_the_body_only_after_the_deadline_does_not_count(self):
        def expire():
            with self.app.app_context():
                QuestionTypePracticeAttempt.query.one().deadline_at = datetime.utcnow()
                db.session.commit()

        class Slow(BytesIO):
            def read(self, *size):
                expire()
                return super().read(*size)

        body = b'{"answers":{"1":"TRUE"}}'
        reply = self.app.test_client().put(
            self.draft,
            input_stream=Slow(body),
            content_length=len(body),
            content_type="application/json",
        )
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "time_expired"))
        self.assertEqual(self.stored(), {})

    def test_a_save_which_was_here_in_time_counts_although_the_database_was_busy(self):
        page = self.page("a")
        with self.app.app_context():
            attempt = QuestionTypePracticeAttempt.query.one()
            attempt.deadline_at = datetime.utcnow() + timedelta(seconds=0.6)
            deadline = attempt.deadline_at
            db.session.commit()

        def pass_the_deadline():
            while datetime.utcnow() <= deadline:
                threading.Event().wait(0.05)

        save = page.write(q1="TRUE")
        [reply] = self.while_busy(lambda: page.send(save), then=pass_the_deadline)
        self.assertEqual((reply.status_code, self.stored()), (200, {"q1": "TRUE"}))
        reply = page.send(page.write(q1="FALSE"))
        self.assertEqual((reply.status_code, reply.json["error"]), (409, "time_expired"))
        self.assertEqual(self.stored(), {"q1": "TRUE"})


for kind in (DraftTest, BusyTest):  # those of the base run in their own module
    for name in dir(kind):
        if name.startswith("test_") and name not in vars(kind):
            setattr(kind, name, None)

if __name__ == "__main__":
    unittest.main()
