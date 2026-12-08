"""Natural-day errors and bounded recent-error selection on synthetic data."""

import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import event

from models import (
    StudentVocabularyMastery,
    VocabularyReviewItem,
    VocabularyReviewPolicyEnrollment,
    VocabularyReviewSession,
    db,
)
from services import vocabulary_autonomous_review as review
from services.vocabulary_mastery import DIMENSIONS
from services.vocabulary_review_selection import due_metadata_pages
from services.vocabulary_review_timing import effective_due_at
from tests.test_vocabulary_review_selection import fixture_module, signature


class ErrorCalendarTest(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module()
        self.app = self.fixture._make_app()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        # Beijing Aug 28 00:01; yesterday's error was at 23:58.
        self.now = datetime(2026, 8, 27, 16, 1)
        self.wrong_at = datetime(2026, 8, 27, 15, 58)

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def seed(self, count):
        self.user, _task = self.fixture._seed(count)
        return StudentVocabularyMastery.query.order_by(StudentVocabularyMastery.id).all()

    def future(self, mastery):
        for dimension in DIMENSIONS:
            setattr(mastery, f"{dimension}_stage", 1)
            setattr(mastery, f"{dimension}_next_due_at", self.now + timedelta(days=2))
            setattr(mastery, f"{dimension}_last_answered_at", None)

    def error(self, mastery, dimension="meaning_recall", when=None):
        when = when or self.wrong_at
        setattr(mastery, f"{dimension}_stage", 0)
        setattr(mastery, f"{dimension}_last_answered_at", when)
        setattr(mastery, f"{dimension}_next_due_at", when + timedelta(days=1))

    def candidates(self, now=None):
        return list(review._iter_due_candidates(self.user, now or self.now))

    def test_old_24h_errors_become_due_at_midnight_without_rewriting_mastery(self):
        rows = self.seed(4)
        for row in rows:
            self.future(row)
        self.error(rows[0])
        rows[1].meaning_recall_last_answered_at = self.wrong_at  # successful consolidation
        rows[1].meaning_recall_next_due_at = self.wrong_at + timedelta(days=1)
        rows[2].meaning_recall_stage = 0  # untested ability has no real wrong answer
        rows[2].meaning_recall_next_due_at = self.wrong_at + timedelta(days=1)
        self.error(rows[3], when=self.now)  # today's new error is not available today
        db.session.commit()
        before = [(r.meaning_recall_next_due_at, r.meaning_recall_stage) for r in rows]
        statements = []

        def trace(_connection, _cursor, sql, _params, _context, _many):
            statements.append(sql.lstrip().split()[0].upper())

        event.listen(db.engine, "before_cursor_execute", trace)
        try:
            before_midnight = datetime(2026, 8, 27, 15, 59, 59)
            self.assertEqual(review.review_summary(self.user, now=before_midnight)["due_count"], 0)
            self.assertEqual(review.review_summary(self.user, now=self.now)["due_count"], 1)
            selected = self.candidates()
            self.assertEqual([r["mastery"].id for r in selected], [rows[0].id])
            self.assertEqual(selected[0]["due_at"], datetime(2026, 8, 27, 16))
            self.assertEqual(len(self.candidates(datetime(2026, 8, 27, 16))), 1)
            self.assertEqual(selected[0]["scheduled_due_at"], self.wrong_at + timedelta(days=1))
            self.assertEqual(
                signature(selected), signature(review._due_candidates(self.user, self.now))
            )
            self.assertEqual(
                [(r.meaning_recall_next_due_at, r.meaning_recall_stage) for r in rows], before
            )
            self.assertFalse(db.session.dirty)
            self.assertTrue(set(statements) <= {"SELECT", "WITH"}, statements)
        finally:
            event.remove(db.engine, "before_cursor_execute", trace)

    def test_yesterday_errors_win_first_batch_over_hundreds_of_old_errors(self):
        rows = self.seed(450)
        for row in rows:
            self.future(row)
            self.error(row, when=self.now - timedelta(days=30))
        recent = rows[-25:]
        for row in recent:
            self.error(row)
        db.session.commit()
        examined = []
        original = review._candidate_is_eligible

        def count(*args, **kwargs):
            examined.append(args[0].id)
            return original(*args, **kwargs)

        with patch.object(review, "_candidate_is_eligible", new=count):
            with closing(review._iter_due_candidates(self.user, self.now)) as candidates:
                selected = review._materialize_due_candidates(candidates, 20)
        self.assertEqual(len(selected), 20)
        self.assertTrue({r["mastery"].id for r in selected} <= {r.id for r in recent})
        self.assertLessEqual(len(examined), 21)
        actual = self.candidates()
        self.assertEqual(signature(actual), signature(review._due_candidates(self.user, self.now)))
        claimed = review.claim_today_review(self.user, now=self.now)
        self.assertEqual(claimed["total_count"], 20)
        self.assertTrue({r["sense_id"] for r in claimed["items"]} <= {r.sense_id for r in recent})

    def test_original_error_ability_precedes_related_exercise_and_untested_ability(self):
        row = self.seed(1)[0]
        self.future(row)
        self.error(row, "form_recall")
        row.context_use_stage = 0
        row.context_use_next_due_at = self.now - timedelta(days=5)
        row.review_related_dimension = "context_use"
        row.review_related_due_at = self.now - timedelta(days=5)
        row.audio_form_recall_stage = 0
        row.audio_form_recall_next_due_at = self.now - timedelta(days=10)
        db.session.commit()
        selected = self.candidates()
        self.assertEqual([r["dimension"] for r in selected], ["form_recall"])
        self.assertEqual(
            signature(selected), signature(review._due_candidates(self.user, self.now))
        )
        self.assertEqual(row.review_related_dimension, "context_use")

    def test_active_frozen_batch_is_not_replaced_by_a_new_recent_error(self):
        rows = self.seed(21)
        last = rows[-1]
        self.future(last)
        db.session.commit()
        claimed = review.claim_today_review(self.user, now=self.now)
        frozen_ids = [r["review_item_id"] for r in claimed["items"]]
        self.error(last)
        db.session.commit()
        restored = review.claim_today_review(self.user, now=self.now)
        self.assertEqual(restored["session_id"], claimed["session_id"])
        self.assertEqual([r["review_item_id"] for r in restored["items"]], frozen_ids)
        self.assertEqual(VocabularyReviewSession.query.count(), 1)
        self.assertEqual(VocabularyReviewItem.query.count(), 20)

    def test_claim_rechecks_error_state_before_freezing(self):
        row = self.seed(1)[0]
        self.future(row)
        self.error(row)
        db.session.commit()
        original = review._materialize_due_candidates
        calls = []

        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            calls.append(1)
            if len(calls) == 1:
                row.meaning_recall_stage = 1
                row.meaning_recall_next_due_at = self.now + timedelta(days=7)
                db.session.flush()
            return result

        with patch.object(review, "_materialize_due_candidates", new=changed):
            with self.assertRaises(review.VocabularyAutonomousReviewError) as caught:
                review.claim_today_review(self.user, now=self.now)
        self.assertEqual(caught.exception.error, "review_claim_changed")
        db.session.rollback()
        self.assertEqual(VocabularyReviewSession.query.count(), 0)
        self.assertEqual(VocabularyReviewItem.query.count(), 0)

    def test_opt_in_policy_and_optional_metadata_keep_original_dates_and_order(self):
        row = self.seed(1)[0]
        self.future(row)
        self.error(row)
        self.app.config["VOCABULARY_ERROR_REVIEW_ENABLED"] = True
        db.session.add(
            VocabularyReviewPolicyEnrollment(
                student_id=self.user.id,
                enabled=True,
                starts_at=self.now - timedelta(days=2),
            )
        )
        db.session.commit()
        self.assertEqual(self.candidates(), [])
        self.assertEqual(review._due_candidates(self.user, self.now), [])
        self.assertEqual(review._eligible_due_sense_ids(self.user, self.now), frozenset())
        with closing(due_metadata_pages(self.user.id, self.now)) as pages:
            self.assertEqual(list(pages), [])
        self.assertEqual(row.meaning_recall_next_due_at, self.wrong_at + timedelta(days=1))

    def test_effective_due_never_delays_existing_due_or_invents_a_missing_schedule(self):
        already_due = self.wrong_at - timedelta(days=3)
        self.assertEqual(effective_due_at(0, self.wrong_at, already_due), already_due)
        self.assertIsNone(effective_due_at(0, self.wrong_at, None))
        future = self.wrong_at + timedelta(days=1)
        self.assertEqual(effective_due_at(0, None, future), future)
        self.assertEqual(effective_due_at(1, self.wrong_at, future), future)
