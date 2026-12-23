"""Shared by the reading and listening suites: a review shows the receipt of its own card."""

import json
from unittest.mock import patch
from uuid import uuid4

from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB

CLOSED = (  # settings which stop everything new in the app, and what its data then answers
    ({"PRACTICE_DESKTOP_ADMISSION_PAUSED": True}, "desktop_paused", 403),
    ({"PRACTICE_DESKTOP_MIN_VERSION": "0.1.1"}, "client_upgrade_required", 426),
)


def damaged(node, path=()):
    """Every copy of this paper in which one part has another shape."""
    nested = isinstance(node, (dict, list))
    for other in (None, 7, "x", {}, [None], ["x"]) if nested else (None, {}):
        yield path, other
    if nested:
        for key, value in node.items() if isinstance(node, dict) else enumerate(node):
            yield from damaged(value, (*path, key))


def replaced(paper, path, other):
    if not path:
        return other
    paper = json.loads(json.dumps(paper))
    node = paper
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = other
    return paper


class ReceiptCases:
    kind = ""

    @property
    def info(self):
        return "desktop_" + self.kind

    def redo_on_the_web(self, answers):
        """A second round of the same assignment, submitted outside the desktop."""
        from datetime import datetime

        from models import PracticeRound, PracticeSubmissionAttempt, Task, db

        with self.app.app_context():
            task = db.session.get(Task, self.task)
            sub = getattr(task, self.kind + "_test_submission")
            old = PracticeSubmissionAttempt.query.filter_by(
                task_id=self.task, attempt_number=sub.attempt_count
            ).one()
            row = PracticeRound.query.filter_by(attempt_id=old.id).one()
            sub.attempt_count += 1
            copied = {
                c.key: getattr(old, c.key)
                for c in PracticeSubmissionAttempt.__table__.columns
                if c.key not in {"id", "attempt_number", "correct_count", "answers_json"}
            }
            new = PracticeSubmissionAttempt(
                **copied,
                attempt_number=sub.attempt_count,
                correct_count=0,
                answers_json=json.dumps(answers),
            )
            new.submitted_at = datetime.utcnow()
            db.session.add(new)
            db.session.flush()
            db.session.add(
                PracticeRound(
                    **{
                        c.key: getattr(row, c.key)
                        for c in PracticeRound.__table__.columns
                        if c.key not in {"id", "key", "canonical_key", "attempt_id", "fingerprint"}
                    },
                    key=uuid4().hex,
                    canonical_key=uuid4().hex,
                    fingerprint=uuid4().hex,
                    attempt_id=new.id,
                )
            )
            db.session.commit()
            return new.id

    def test_review_is_bound_to_the_receipt_of_its_card(self):
        first = self.send()["attempt_id"]
        card = self.summary()[self.task][self.info]
        self.assertEqual(card["attempt"], first)

        def receipt(number):
            return self.client.get(
                self.path + "/submission",
                base_url=LAB,
                headers={**DESKTOP_MARKERS, "X-Practice-Receipt": str(number)},
            )

        with self.readonly():
            self.assertEqual(receipt(first).json["attempt_id"], first)
            page = self.read(self.client, self.path).get_data(as_text=True)
            self.assertIn(f'"receipt_attempt": {first}', page)
        second = self.redo_on_the_web({"q3": "SECOND-ROUND"})
        with self.readonly():
            # The card still names the first receipt. It is refused, not replaced.
            stale = receipt(first)
            self.assertEqual((stale.status_code, stale.json["error"]), (409, "receipt_changed"))
            self.assertNotIn(b"SECOND-ROUND", stale.data)
            self.assertTrue(stale.cache_control.no_store)
            for bad in ("", "0", "x", f"{second} ", str(second + 1)):
                self.assertEqual(receipt(bad).status_code, 409, bad)
            page = self.read(self.client, self.path).get_data(as_text=True)
            self.assertIn(f'"receipt_attempt": {second}', page)
            self.assertEqual(receipt(second).json["attempt_id"], second)
            self.assertEqual(self.summary()[self.task][self.info]["attempt"], second)
        # An assignment which is still open has no receipt to ask for.
        other = self.client.get(
            self.route(self.sibling) + "/submission",
            base_url=LAB,
            headers={**DESKTOP_MARKERS, "X-Practice-Receipt": str(first)},
        )
        self.assertEqual(other.status_code, 409)

    def test_open_page_is_handed_in_while_nothing_new_begins(self):
        receipt = self.path + "/submission?round_id=" + self.body["round_id"]
        for settings, reason, status in CLOSED:
            with self.subTest(reason), patch.dict(self.app.config, settings):
                for path in (self.path, self.route(self.sibling)):
                    page = self.read(self.client, path, 302)
                    self.assertEqual(page.location, "/practice/desktop/")
                desk = self.read(self.client, "/api/practice/tasks", status)
                self.assertEqual(desk.json["error"], reason)
                # The page which is open asks who is signed in, plays and hands in.
                self.read(self.client, "/api/practice/identity")
                if self.kind == "listening":
                    self.read(self.client, self.media)
                first = self.send()  # the second time it is the same round again
                saved = self.read(self.client, receipt).json
                self.assertEqual(saved["attempt_id"], first["attempt_id"])
        self.assertEqual(self.summary()[self.task][self.info]["attempt"], first["attempt_id"])

    def test_open_assignments_name_the_revision_which_would_open(self):
        rows = self.summary()
        for task in (self.task, self.sibling):
            self.assertEqual(rows[task][self.info]["version"], self.version)
        self.send()
        self.assertNotIn("version", self.summary()[self.task][self.info])

    def test_damaged_paper_closes_itself_only(self):
        """The desk, the other assignments and every old receipt stay as they were."""
        whole = json.loads(self.file.read_text())
        self.addCleanup(self.file.write_text, json.dumps(whole))
        receipt = self.send()
        score = self.summary()[self.task][self.info]
        for path, other in damaged(whole):
            if len(path) > 2 and path[1] != 1:  # both assignments are the second part
                continue
            self.file.write_text(json.dumps(replaced(whole, path, other)))
            with self.subTest(path=path, other=other), self.readonly():
                library = "/api/practice/library/" + self.kind
                found = self.client.get(library, base_url=LAB, headers=DESKTOP_MARKERS)
                self.assertEqual(found.status_code, 200)
                rows = self.summary()
                self.assertLessEqual({self.task, self.sibling}, rows.keys())
                self.assertEqual(
                    {**rows[self.task][self.info], **score}, rows[self.task][self.info]
                )
                page = self.client.get(
                    self.route(self.sibling), base_url=LAB, headers=DESKTOP_MARKERS
                )
                self.assertIn(page.status_code, (200, 403))
                if page.status_code == 403:  # nothing offers what cannot be opened
                    self.assertNotIn(self.info, rows[self.sibling])
                page = self.client.get(self.path, base_url=LAB, headers=DESKTOP_MARKERS)
                self.assertEqual(page.status_code, 200)
                kept = self.read(self.client, self.path + "/submission").json
                self.assertEqual(kept["attempt_id"], receipt["attempt_id"])
                self.assertEqual(kept["result"]["correct"], receipt["result"]["correct"])
