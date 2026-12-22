"""Shared by the reading and listening suites: a review shows the receipt of its own card."""

import json
from uuid import uuid4

from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB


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

    def test_open_assignments_name_the_revision_which_would_open(self):
        rows = self.summary()
        for task in (self.task, self.sibling):
            self.assertEqual(rows[task][self.info]["version"], self.version)
        self.send()
        self.assertNotIn("version", self.summary()[self.task][self.info])
