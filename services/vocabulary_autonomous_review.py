"""Independent four-dimension vocabulary review sessions.

Teacher vocabulary tasks and autonomous review deliberately use different
tables and settlement code.  A review session can therefore be claimed from
the home page, resumed on another device, or used as a task preflight without
changing the teacher task's score, denominator, or completion state.
"""

from __future__ import annotations

import json
import re
import secrets
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
from functools import lru_cache

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import joinedload

from dictation_answers import (
    canonical_vocabulary_word,
    is_english_answer_correct,
)
from dictation_numeric import classify_numeric_dictation, is_numeric_answer_correct
from models import (
    DictationWord,
    StudentVocabularyMastery,
    Task,
    User,
    VocabularyLearningFlow,
    VocabularyReviewAttempt,
    VocabularyReviewItem,
    VocabularyReviewSession,
    VocabularyReviewSettlement,
    db,
)
from services.dictation_input_policy import resolve_submission_input
from services.dictation_review import SHANGHAI, local_date
from services.task_date_gate import (
    TaskDateGateError,
    active_task_grace_date,
    assert_task_write_allowed,
    task_date,
    task_date_access,
)
from services.vocabulary_collocation_glosses import display_items
from services.vocabulary_context import (
    ContextChoiceAvailability,
    _collocation_fill,
    _example_fill,
    grade_context_answer,
)
from services.vocabulary_due_cache import BULK_USERS_OPTION as DUE_CACHE_BULK_USERS_OPTION
from services.vocabulary_due_cache import cached_due_sense_ids
from services.vocabulary_mastery import (
    DIMENSIONS,
    MAX_ENGLISH_ANSWER_LENGTH,
    REVIEW_INTERVALS_DAYS,
    VocabularyMasteryError,
    _apply_dimension_answer,
    _dimension_due,
    _dimension_stage,
    _mastery_for,
    _question_for,
    _safe_json,
    ensure_mastery,
    grade_meaning_recall,
    is_vocabulary_v2_task,
    public_recall_snapshot,
    resolve_recall_submission,
    utc_naive,
)
from services.vocabulary_remediation import (
    MAX_CORRECTION_ATTEMPTS,
    MAX_REMEDIATION_PER_WORD,
    correction_state,
    dimension_priority,
    related_dimension_for,
    remediation_kind_for_dimension,
    remediation_priority,
)
from services.vocabulary_review_selection import due_metadata_pages
from services.vocabulary_review_timing import (
    due_condition,
    effective_due_at,
    priority_key,
    recent_error_priority,
)
from services.vocabulary_synonyms import build_synonym_question, is_synonym_word

MAX_REVIEW_BATCH = 20
SESSION_TOKEN_MAX_LENGTH = 96
SAFE_ENGLISH_SEPARATORS = [" ", "-", "'"]
VALID_REVIEW_MODES = {
    "en_to_zh",
    "zh_to_en",
    "audio_to_en",
    "audio_to_zh",
    "context_choice",
    "context_fill",
}
VALID_REVIEW_SKIP_REASONS = {
    "invalid_item",
    "invalid_dimension",
    "invalid_question",
    "invalid_time",
    "missing_word",
    "missing_answer",
    "missing_audio",
    "missing_context",
    "missing_meaning_prompt",
    "missing_options",
    "long_text",
}
VALID_RESPONSE_KINDS = {"answer", "forgot"}
_FEEDBACK_HYPHENATOR = None


def _correction_required(item: VocabularyReviewItem) -> bool:
    """A wrong formal answer must be corrected before the session can settle."""

    return bool(
        item.first_attempt_id
        and item.first_is_correct is False
        # Older clients persisted forgotten answers as already deferred.
        # Never reopen a session they have already finished.
        and not (item.first_response_kind == "forgot" and item.deferred_to_review)
        and item.correction_is_correct is not True
        and not item.correction_exhausted
    )


def _resolve_review_submission(item, answer):
    try:
        return resolve_recall_submission(item, answer)
    except VocabularyMasteryError as error:
        raise VocabularyAutonomousReviewError(
            "review_question_changed", 409, current_question=_public_item(item)
        ) from error


def _response_kind(payload: dict) -> str:
    """Keep a missing kind compatible with clients released before Forgot."""

    raw = payload.get("response_kind", "answer")
    if raw is None:
        raw = "answer"
    if not isinstance(raw, str):
        raise VocabularyAutonomousReviewError("invalid_response_kind", 400)
    kind = raw.strip().lower()
    if kind not in VALID_RESPONSE_KINDS:
        raise VocabularyAutonomousReviewError("invalid_response_kind", 400)
    return kind


def _supports_correction(payload: dict, item: VocabularyReviewItem) -> bool:
    """Ordinary corrections predate the opt-in forgot correction screen."""
    if item.first_response_kind == "forgot":
        return payload.get("supports_forgot_correction") is True
    return payload.get("supports_correction", True) is not False


def _bypass_legacy_correction(item: VocabularyReviewItem) -> None:
    """Keep a pre-correction client able to finish without losing its answer."""

    if _correction_required(item):
        item.correction_exhausted = True
        item.deferred_to_review = True


def _candidate_remediation_kind(
    user: User,
    mastery: StudentVocabularyMastery,
    dimension: str,
    now: datetime,
    latest_by_key: dict[tuple[int, str], VocabularyReviewItem] | None = None,
) -> str | None:
    """Classify a due item without creating a second queue.

    A wrong item is re-exposed in the next due cycle as a same-dimension
    remediation. A marker on mastery identifies the single related dimension
    released after that delayed retry; the marker is cleared once answered.
    """

    related_due = getattr(mastery, "review_related_due_at", None)
    if (
        getattr(mastery, "review_related_dimension", None) == dimension
        and related_due is not None
        and related_due <= now
    ):
        return remediation_kind_for_dimension(is_retry=False, is_related=True)
    if latest_by_key is None:
        latest = (
            VocabularyReviewItem.query.filter_by(
                student_id=user.id,
                sense_id=mastery.sense_id,
                dimension=dimension,
            )
            .order_by(VocabularyReviewItem.id.desc())
            .first()
        )
    else:
        latest = latest_by_key.get((mastery.sense_id, dimension))
    if latest and latest.first_is_correct is False and not _correction_required(latest):
        return remediation_kind_for_dimension(is_retry=True)
    return None


class VocabularyAutonomousReviewError(Exception):
    """Safe API error for the independent review flow."""

    def __init__(self, error: str, status_code: int = 400, **details):
        super().__init__(error)
        self.error = error
        self.status_code = status_code
        self.details = details


def _goal_for_dimension(
    dimension: str,
    mastery: StudentVocabularyMastery | None = None,
    word: DictationWord | None = None,
) -> str:
    if dimension == "audio_form_recall":
        return "listening"
    if dimension == "form_recall":
        return "writing"
    if dimension == "context_use":
        return "comprehensive"
    # ``meaning_recall`` uses sound as its cue for listening books and the
    # written form elsewhere. The dimension alone cannot express that cue, so
    # retain the curriculum goal from the mastery row's representative book.
    # Bulk candidate loading joins the book relationship. Prefer it so a
    # count/preflight never falls back to one lazy book query per mastery.
    book = word.book if word is not None else None
    if book is None and mastery:
        book = mastery.representative_book
    if str(getattr(book, "default_vocabulary_goal", "") or "").strip().lower() == "listening":
        return "listening"
    return "reading"


def _word_for_mastery(mastery: StudentVocabularyMastery) -> DictationWord | None:
    if mastery.representative_word:
        return mastery.representative_word
    sense = mastery.sense
    if not sense:
        return None
    return sense.words.order_by(DictationWord.book_id.asc(), DictationWord.sequence.asc()).first()


def _candidate_words(
    word: DictationWord, cache: dict[int, list[DictationWord]], *, prefetch_senses=False
):
    if word.book_id not in cache:
        if prefetch_senses:
            from services.vocabulary_context_catalog import load_question_catalog

            cache[word.book_id] = load_question_catalog(word.book_id)
            return cache[word.book_id]
        query = DictationWord.query.filter_by(book_id=word.book_id)
        cache[word.book_id] = query.order_by(DictationWord.id.asc()).all()
        # A migrated word can have no sense link yet.  Question generation is
        # still allowed to use the catalog, but never invents a distractor.
        for candidate in cache[word.book_id]:
            if candidate.sense_id is None:
                continue
    return cache[word.book_id]


def _latest_review_items_by_key(
    user_id: int,
    sense_ids: set[int] | None = None,
) -> dict[tuple[int, str], VocabularyReviewItem]:
    """Load one latest item per sense/dimension for remediation classification."""

    if sense_ids is not None and not sense_ids:
        return {}
    filters = [VocabularyReviewItem.student_id == user_id]
    if sense_ids is not None:
        filters.append(VocabularyReviewItem.sense_id.in_(sense_ids))
    latest_ids = (
        db.session.query(func.max(VocabularyReviewItem.id).label("item_id"))
        .filter(*filters)
        .group_by(VocabularyReviewItem.sense_id, VocabularyReviewItem.dimension)
        .subquery()
    )
    rows = VocabularyReviewItem.query.join(
        latest_ids,
        VocabularyReviewItem.id == latest_ids.c.item_id,
    ).all()
    return {(item.sense_id, item.dimension): item for item in rows}


def _bulk_representative_words(
    masteries: list[StudentVocabularyMastery],
    *,
    refresh: bool = False,
) -> dict[int, DictationWord]:
    """Resolve representatives without triggering relationship N+1 queries."""

    representative_ids = {
        int(mastery.representative_word_id)
        for mastery in masteries
        if mastery.representative_word_id is not None
    }
    sense_ids = {int(mastery.sense_id) for mastery in masteries}
    if not representative_ids and not sense_ids:
        return {}
    query = DictationWord.query.options(joinedload(DictationWord.book)).filter(
        or_(
            DictationWord.id.in_(representative_ids or {-1}),
            DictationWord.sense_id.in_(sense_ids or {-1}),
        )
    )
    if refresh:
        query = query.options(joinedload(DictationWord.sense)).populate_existing()
    words = query.order_by(
        DictationWord.sense_id.asc(),
        DictationWord.book_id.asc(),
        DictationWord.sequence.asc(),
        DictationWord.id.asc(),
    ).all()
    by_id = {word.id: word for word in words}
    first_by_sense: dict[int, DictationWord] = {}
    for word in words:
        if word.sense_id is not None and word.sense_id not in first_by_sense:
            first_by_sense[word.sense_id] = word
    return {
        mastery.id: by_id.get(mastery.representative_word_id)
        or first_by_sense.get(mastery.sense_id)
        for mastery in masteries
        if by_id.get(mastery.representative_word_id) or first_by_sense.get(mastery.sense_id)
    }


def _context_has_direct_source(word: DictationWord) -> bool:
    """Check context eligibility without building a full choice question."""

    return bool(
        _example_fill(word, f"eligibility:{word.id}")
        or _collocation_fill(word, f"eligibility:{word.id}")
    )


def _candidate_is_eligible(
    word: DictationWord,
    mastery: StudentVocabularyMastery,
    dimension: str,
    catalog_cache: dict[int, list[DictationWord]],
    context_choice_cache: dict[int, ContextChoiceAvailability] | None = None,
) -> bool:
    """Apply cheap field checks before materializing the public question."""

    if is_synonym_word(word):
        return bool(build_synonym_question(word, dimension))
    if dimension == "meaning_recall":
        meaning = str(word.core_meaning_zh or word.translation or "").strip()
        goal = _goal_for_dimension(dimension, mastery, word)
        return bool(
            meaning
            and (goal == "listening" or canonical_vocabulary_word(word.word, word.accepted_answers))
        )
    if dimension in {"form_recall", "audio_form_recall"}:
        meaning = str(word.core_meaning_zh or word.translation or "").strip()
        from services.vocabulary_mastery import _english_word_variants

        if dimension == "audio_form_recall" and classify_numeric_dictation(word.word):
            return True
        return bool(meaning if dimension == "form_recall" else True) and bool(
            _english_word_variants(word)
        )
    if _context_has_direct_source(word):
        return True
    # Choice-based context questions need the catalog, but the catalog is
    # loaded once per book and only for words that lack a direct source.
    if context_choice_cache is None:
        context_choice_cache = {}
    if word.book_id not in context_choice_cache:
        context_choice_cache[word.book_id] = ContextChoiceAvailability(
            _candidate_words(word, catalog_cache)
        )
    goal = _goal_for_dimension(dimension, mastery, word)
    stage = _dimension_stage(mastery, dimension)
    return context_choice_cache[word.book_id].has_question(
        word,
        seed=f"v2:{word.id}:{word.sense_id}:{dimension}:{goal}:{stage}",
    )


def _materialize_due_candidates(
    candidates: list[dict],
    limit: int,
) -> list[dict]:
    """Build public questions only for the finite batch being claimed."""

    candidate_cache: dict[int, list[DictationWord]] = {}
    materialized = []
    for candidate in candidates:
        if len(materialized) >= limit:
            break
        word = candidate["word"]
        question = _question_for(
            word,
            candidate["dimension"],
            _goal_for_dimension(candidate["dimension"], candidate["mastery"], word),
            candidate["stage"],
            _candidate_words(word, candidate_cache),
        )
        if not question:
            continue
        public, answer = question
        item = dict(candidate)
        item["public"] = public
        item["answer"] = answer
        materialized.append(item)
    return materialized


def _answered_senses_on_local_date(user: User, now: datetime) -> set[int]:
    """Return senses with a formal autonomous answer on the local day.

    The answer-attempt table is the durable source for this cooldown, so it
    also works for old sessions and for a request that resumes after a crash.
    Corrections are deliberately excluded: they are not formal questions, but
    the first formal attempt still cools the whole sense for the day.
    """

    review_date = local_date(now)
    day_start = datetime.combine(review_date, time.min, tzinfo=SHANGHAI)
    day_end = datetime.combine(review_date + timedelta(days=1), time.min, tzinfo=SHANGHAI)
    start_utc = day_start.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: UP017
    end_utc = day_end.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: UP017
    rows = (
        db.session.query(
            VocabularyReviewItem.sense_id,
        )
        .join(
            VocabularyReviewAttempt,
            VocabularyReviewAttempt.item_id == VocabularyReviewItem.id,
        )
        .filter(
            VocabularyReviewItem.student_id == user.id,
            VocabularyReviewAttempt.student_id == user.id,
            VocabularyReviewAttempt.is_first_attempt.is_(True),
            VocabularyReviewAttempt.submitted_at >= start_utc,
            VocabularyReviewAttempt.submitted_at < end_utc,
        )
        .all()
    )
    return {int(sense_id) for (sense_id,) in rows if sense_id is not None}


def _due_candidates(user: User, now: datetime | None = None) -> list[dict]:
    """Return at most one qualified due dimension per sense.

    Several dimension timestamps can legitimately be due together after a
    comprehensive first exposure. They are a backlog, not four questions to
    freeze into one batch. Select one dimension per sense using the shared
    calendar-error priority, then remediation/untested priority and stable
    stored scheduling order. The opt-in policy keeps its previous order.
    A formal answer cools the whole sense
    until the next local date, so ``continue`` cannot immediately reopen the
    other dimensions of the same word.
    """

    now = utc_naive(now)
    from services.vocabulary_error_review import enabled

    calendar_errors = not enabled(user, now)
    rows = (
        StudentVocabularyMastery.query.filter(
            StudentVocabularyMastery.student_id == user.id,
            or_(
                *(
                    due_condition(
                        StudentVocabularyMastery, dimension, now, calendar_errors=calendar_errors
                    )
                    for dimension in DIMENSIONS
                )
            ),
        )
        .order_by(StudentVocabularyMastery.sense_id.asc())
        .all()
    )
    if not rows:
        return []
    words_by_mastery = _bulk_representative_words(rows)
    latest_by_key = _latest_review_items_by_key(
        user.id,
        {int(mastery.sense_id) for mastery in rows},
    )
    catalog_cache: dict[int, list[DictationWord]] = {}
    context_choice_cache: dict[int, ContextChoiceAvailability] = {}
    candidates_by_sense: dict[int, list[dict]] = {}
    cooled_senses = _answered_senses_on_local_date(user, now)
    planned_remediation_counts: dict[int, int] = {}
    for mastery in rows:
        word = words_by_mastery.get(mastery.id)
        if not word:
            continue
        if word.sense_id is None:
            # Existing mastery rows should point to a sense.  Avoid writing or
            # guessing during a read-only count if a hand-created row does not.
            continue
        if mastery.sense_id in cooled_senses:
            continue
        for dimension in DIMENSIONS:
            scheduled_due_at = _dimension_due(mastery, dimension)
            due_at = effective_due_at(
                _dimension_stage(mastery, dimension),
                getattr(mastery, f"{dimension}_last_answered_at"),
                scheduled_due_at,
                calendar_errors=calendar_errors,
            )
            if not due_at or due_at > now:
                continue
            if not _candidate_is_eligible(
                word, mastery, dimension, catalog_cache, context_choice_cache
            ):
                continue
            remediation_kind = _candidate_remediation_kind(
                user,
                mastery,
                dimension,
                now,
                latest_by_key,
            )
            existing_remediation_count = (
                int(getattr(mastery, "review_remediation_count", 0) or 0)
                if getattr(mastery, "review_remediation_date", None) == local_date(now)
                else 0
            )
            if remediation_kind and existing_remediation_count >= MAX_REMEDIATION_PER_WORD:
                # Keep the bounded budget explicit. The existing due timestamp
                # remains intact; the next claim after the date boundary can
                # pick it up instead of spinning on the same word today.
                continue
            overdue_seconds = max(0, int((now - due_at).total_seconds()))
            stage = _dimension_stage(mastery, dimension)
            last_answered_at = getattr(
                mastery,
                f"{dimension}_last_answered_at",
                None,
            )
            candidates_by_sense.setdefault(mastery.sense_id, []).append(
                {
                    "word": word,
                    "mastery": mastery,
                    "dimension": dimension,
                    "due_at": due_at,
                    "scheduled_due_at": scheduled_due_at,
                    "stage": stage,
                    "remediation_kind": remediation_kind,
                    "overdue_seconds": overdue_seconds,
                    "last_answered_at": last_answered_at,
                    # Stage 0 also represents a newly unlocked dimension. A
                    # real wrong answer is distinguishable because it records
                    # ``last_answered_at`` before resetting the stage.
                    "error_priority": 1 if stage == 0 and last_answered_at else 0,
                    "recent_error_priority": recent_error_priority(
                        stage, last_answered_at, now, calendar_errors=calendar_errors
                    ),
                    "untested_priority": int(stage == 0 and not last_answered_at),
                    "remediation_priority": remediation_priority(remediation_kind),
                    "dimension_priority": dimension_priority(dimension),
                }
            )

    result = []
    for sense_id, options in candidates_by_sense.items():
        options.sort(
            key=lambda item: (
                *priority_key(item, calendar_errors=calendar_errors),
                item["scheduled_due_at"],
                item["last_answered_at"] or datetime.min,
                item["dimension_priority"],
            )
        )
        selected = None
        for candidate in options:
            if candidate["remediation_kind"]:
                if planned_remediation_counts.get(sense_id, 0) >= MAX_REMEDIATION_PER_WORD:
                    continue
                planned_remediation_counts[sense_id] = (
                    planned_remediation_counts.get(sense_id, 0) + 1
                )
            selected = candidate
            break
        if selected is not None:
            result.append(selected)
    result.sort(
        key=lambda item: (
            *priority_key(item, calendar_errors=calendar_errors),
            item["scheduled_due_at"],
            item["last_answered_at"] or datetime.min,
            item["word"].book_id,
            item["word"].sequence,
            item["word"].id,
            item["dimension_priority"],
        )
    )
    return result


def _iter_due_candidates(user, now, *, only_sense_ids=None, exclude_sense_ids=None):
    """Fresh candidates in the legacy order, with paged eligibility work."""

    catalogs = {}
    from services.vocabulary_error_review import enabled

    calendar_errors = not enabled(user, now)
    context_choices = {}
    seen = set()
    with closing(
        due_metadata_pages(
            user.id,
            now,
            only_sense_ids=only_sense_ids,
            exclude_sense_ids=exclude_sense_ids,
            calendar_errors=calendar_errors,
        )
    ) as pages:
        for rows in pages:
            masteries = {
                row.id: row
                for row in StudentVocabularyMastery.query.filter(
                    StudentVocabularyMastery.id.in_({row.mastery_id for row in rows})
                )
                .populate_existing()
                .all()
            }
            words = {
                row.id: row
                for row in DictationWord.query.options(joinedload(DictationWord.book))
                .filter(DictationWord.id.in_({row.word_id for row in rows}))
                .populate_existing()
                .all()
            }
            for row in rows:
                if row.sense_id in seen:
                    continue
                mastery = masteries.get(row.mastery_id)
                word = words.get(row.word_id)
                if (
                    not mastery
                    or not word
                    or not _candidate_is_eligible(
                        word, mastery, row.dimension, catalogs, context_choices
                    )
                ):
                    continue
                seen.add(row.sense_id)
                due_at = effective_due_at(
                    row.stage, row.last_answered_at, row.due_at, calendar_errors=calendar_errors
                )
                yield {
                    "word": word,
                    "mastery": mastery,
                    "dimension": row.dimension,
                    "due_at": due_at,
                    "scheduled_due_at": row.due_at,
                    "stage": row.stage,
                    "remediation_kind": {3: "related_dimension", 2: "same_dimension"}.get(
                        row.remediation_priority
                    ),
                    "overdue_seconds": max(0, int((now - due_at).total_seconds())),
                    "last_answered_at": row.last_answered_at,
                    "error_priority": row.error_priority,
                    "recent_error_priority": row.recent_error_priority if calendar_errors else 0,
                    "untested_priority": row.untested_priority,
                    "remediation_priority": row.remediation_priority,
                    "dimension_priority": row.dimension_priority,
                }


def _has_due(user, now, *, exclude_sense_ids=None):
    with closing(
        _iter_due_candidates(user, now, exclude_sense_ids=exclude_sense_ids)
    ) as candidates:
        return next(candidates, None) is not None


def _eligible_due_sense_ids(user, now):
    """Exact count membership without choosing/sorting a winning dimension."""

    from services.vocabulary_error_review import enabled

    calendar_errors = not enabled(user, now)
    rows = StudentVocabularyMastery.query.filter(
        StudentVocabularyMastery.student_id == user.id,
        or_(
            *(
                due_condition(
                    StudentVocabularyMastery, dimension, now, calendar_errors=calendar_errors
                )
                for dimension in DIMENSIONS
            )
        ),
    ).all()
    if not rows:
        return frozenset()
    cooled = _answered_senses_on_local_date(user, now)
    rows = [mastery for mastery in rows if mastery.sense_id not in cooled]
    words = _bulk_representative_words(rows)
    today = local_date(now)
    # Remediation affects membership only after its per-day budget is full.
    # Otherwise its kind affects ordering, which a numeric count never needs.
    budget_full = {
        mastery.sense_id
        for mastery in rows
        if mastery.review_remediation_date == today
        and int(mastery.review_remediation_count or 0) >= MAX_REMEDIATION_PER_WORD
    }
    latest = _latest_review_items_by_key(user.id, budget_full) if budget_full else {}
    catalogs = {}
    context_choices = {}
    senses = set()
    for mastery in rows:
        word = words.get(mastery.id)
        if word is None or word.sense_id is None:
            continue
        for dimension in DIMENSIONS:
            due_at = effective_due_at(
                _dimension_stage(mastery, dimension),
                getattr(mastery, f"{dimension}_last_answered_at"),
                _dimension_due(mastery, dimension),
                calendar_errors=calendar_errors,
            )
            if not due_at or due_at > now:
                continue
            if not _candidate_is_eligible(word, mastery, dimension, catalogs, context_choices):
                continue
            if mastery.sense_id in budget_full and _candidate_remediation_kind(
                user, mastery, dimension, now, latest
            ):
                continue
            senses.add(mastery.sense_id)
            break
    return frozenset(senses)


def _due_sense_ids(user, now):
    return cached_due_sense_ids(
        user,
        now,
        lambda: _eligible_due_sense_ids(user, now),
    )


def _due_count(user: User, now: datetime | None = None) -> int:
    return len(_due_sense_ids(user, utc_naive(now)))


def _session_due_counts(
    user: User,
    session: VocabularyReviewSession,
    now: datetime,
    due_sense_ids=None,
) -> tuple[int, int]:
    """Return actionable count and due debt outside the frozen session."""

    from services.vocabulary_error_review import session_due_counts

    policy_counts = session_due_counts(user, session, now)
    if policy_counts is not None:
        return policy_counts

    if due_sense_ids is None:
        due_sense_ids = _due_sense_ids(user, now)
    session_senses = {item.sense_id for item in session.items}
    outside_due = len(due_sense_ids - session_senses)
    unanswered = sum(
        item.first_attempt_id is None or _correction_required(item) for item in session.items
    )
    return unanswered + outside_due, outside_due


def _session_for_user(
    user: User,
    session_id: int,
    session_token: str | None = None,
    *,
    lock: bool = False,
    require_token: bool = False,
) -> VocabularyReviewSession:
    if require_token and not session_token:
        raise VocabularyAutonomousReviewError("review_session_token_required", 400)
    query = VocabularyReviewSession.query.filter_by(id=session_id, student_id=user.id)
    if lock:
        query = query.with_for_update()
    session = query.first()
    if not session:
        raise VocabularyAutonomousReviewError("review_session_not_found", 404)
    if session_token and session.session_token != session_token:
        raise VocabularyAutonomousReviewError("review_session_token_invalid", 404)
    return session


def _active_session_for_date(
    user_id: int,
    review_date,
) -> VocabularyReviewSession | None:
    """Return only the unfinished batch that belongs to this review day."""

    return (
        VocabularyReviewSession.query.filter_by(
            student_id=user_id,
            status=VocabularyReviewSession.STATUS_ACTIVE,
            review_date=review_date,
        )
        .order_by(VocabularyReviewSession.started_at.desc(), VocabularyReviewSession.id.desc())
        .first()
    )


def _expire_stale_active_sessions(user_id: int, now: datetime) -> None:
    """Close batches outside the current and active grace dates.

    Answer rows already recorded in an old batch remain available for audit,
    but the frozen queue must not masquerade as today's review or grant today's
    task clearance. Clearing the claim key allows a fresh daily batch to be
    created without deleting or rewriting the old answers.
    """

    valid_review_dates = {local_date(now)}
    grace_date = active_task_grace_date(now)
    if grace_date is not None:
        valid_review_dates.add(grace_date)

    stale_sessions = (
        VocabularyReviewSession.query.filter(
            VocabularyReviewSession.student_id == user_id,
            VocabularyReviewSession.status == VocabularyReviewSession.STATUS_ACTIVE,
            ~VocabularyReviewSession.review_date.in_(valid_review_dates),
        )
        .order_by(VocabularyReviewSession.started_at.asc(), VocabularyReviewSession.id.asc())
        .all()
    )
    for session in stale_sessions:
        session.status = VocabularyReviewSession.STATUS_EXPIRED
        session.claim_key = None
    if stale_sessions:
        # Keep this update outside the nested insert savepoint below. If two
        # claims race, rolling back the losing insert must not resurrect the
        # stale batch and return it as today's session.
        try:
            db.session.flush()
        except OperationalError:
            # SQLite serializes writers. A second device can reach this lazy
            # rollover while the winning request still owns the write lock;
            # make that a bounded retry instead of leaking a 500 response.
            raise VocabularyAutonomousReviewError(
                "review_claim_in_progress",
                409,
            ) from None


def _validate_origin_task(user: User, task_id) -> Task | None:
    if task_id in (None, ""):
        return None
    try:
        task = Task.query.filter_by(id=int(task_id)).first()
    except (TypeError, ValueError) as error:
        raise VocabularyAutonomousReviewError("invalid_origin_task", 400) from error
    if not task:
        raise VocabularyAutonomousReviewError("task_not_found", 404)
    profile = getattr(user, "student_profile", None)
    if not profile or task.student_name != profile.full_name:
        raise VocabularyAutonomousReviewError("forbidden", 403)
    if not is_vocabulary_v2_task(task):
        raise VocabularyAutonomousReviewError("task_not_vocabulary_v2", 409)
    return task


def _review_date_for_origin_task(task: Task | None, now: datetime):
    """Keep a task-linked review batch attributed to the task's own date."""

    if task is not None and task_date_access(task, now).can_write:
        # Weekly homework can outlive the daily review queue. Use the current
        # review day rather than reclaiming an expired batch from its first day.
        if getattr(task, "homework_role", None) == "teacher":
            return local_date(now)
        assigned_date = task_date(task)
        if assigned_date is not None:
            return assigned_date
    return local_date(now)


def _assert_review_session_write_allowed(
    user: User,
    session: VocabularyReviewSession,
    now: datetime,
    *,
    independent_review: bool = False,
) -> None:
    """Apply review-day and task-day gates to a claimed session.

    ``independent_review`` is a trusted adapter argument, never a payload field.
    Independent entry preserves the source task but cannot write a prior day's batch.
    """

    task = (
        _validate_origin_task(user, session.origin_task_id)
        if session.origin_task_id and not independent_review
        else None
    )
    has_assignment_date = task is not None and task_date(task) is not None
    current_date = local_date(now)
    from services.vocabulary_error_review import session_mode

    policy_session = session_mode(user, session, now) is not None
    if (
        independent_review or policy_session or not has_assignment_date
    ) and session.review_date != current_date:
        future = session.review_date > current_date
        state = "future" if future else "expired"
        raise VocabularyAutonomousReviewError(
            "task_not_open" if future else "task_expired",
            403,
            message=(
                "该复习批次尚未开放，请在所属日期再开始。"
                if future
                else "该复习批次已截止，请重新进入今日复习。"
            ),
            task_date=session.review_date.isoformat(),
            task_date_state=state,
            availability_status=state,
            availability_label="尚未开放" if future else "已截止",
            status_label="尚未开放" if future else "未完成·已截止",
            read_only=True,
            can_start=False,
            can_write=False,
        )

    # Undated legacy tasks retain the review-day check above as well as the
    # original completion/withdrawal gate.
    if task is not None:
        try:
            assert_task_write_allowed(task, now=now)
        except TaskDateGateError as error:
            raise VocabularyAutonomousReviewError(
                error.error,
                error.status_code,
                message=error.message,
                **error.details,
            ) from error


@lru_cache(maxsize=8192)
def _feedback_syllables(value: str) -> str:
    """Return a display-only syllable hint without importing an API module."""

    text = str(value or "").strip()
    if not text:
        return ""

    global _FEEDBACK_HYPHENATOR
    if _FEEDBACK_HYPHENATOR is None:
        try:
            import pyphen

            _FEEDBACK_HYPHENATOR = pyphen.Pyphen(lang="en_US")
        except Exception:
            _FEEDBACK_HYPHENATOR = False
    if not _FEEDBACK_HYPHENATOR:
        return text

    def replace(match):
        token = match.group(0)
        parts = [part for part in _FEEDBACK_HYPHENATOR.inserted(token).split("-") if part]
        return "·".join(parts) if len(parts) > 1 else token

    return re.sub(r"[A-Za-z]+", replace, text)


def _answer_feedback(
    item: VocabularyReviewItem,
    word: DictationWord | None = None,
) -> dict:
    """Build the approved memory aid that is safe only after first answer."""

    word = word or item.word or db.session.get(DictationWord, item.word_id)
    if word is None:
        return {
            "word": "",
            "syllables": "",
            "phonetic": None,
            "core_meaning_zh": None,
            "usage_pattern": None,
            "example_en": None,
            "example_zh": None,
            "usage_note": None,
            "audio_tts_url": None,
        }
    expected = _safe_json(item.answer_payload_json)
    is_numeric = expected.get("answer_type") == "numeric"
    canonical = (
        str(expected.get("answer") or "")
        if is_numeric
        else canonical_vocabulary_word(word.word, word.accepted_answers)
    )
    audio_tts_url = f"/dictation/words/{word.id}/tts"
    if is_numeric:
        snapshot = _safe_json(item.question_snapshot_json)
        audio_tts_url = (snapshot.get("prompt") or {}).get("audio_tts_url") or audio_tts_url
    return {
        "word": canonical,
        "syllables": canonical if is_numeric else _feedback_syllables(canonical),
        "phonetic": word.phonetic,
        "core_meaning_zh": word.core_meaning_zh or word.translation,
        "usage_pattern": word.usage_pattern,
        "usage_pattern_glosses": display_items(word),
        "example_en": word.example_en,
        "example_zh": word.example_zh,
        "usage_note": word.usage_note,
        "audio_tts_url": audio_tts_url,
    }


def _add_recall_cue(payload, item, snapshot):
    """Offer a single, unscored self-check at the end of this batch."""
    if (
        item.first_response_kind != "forgot"
        or not item.correction_count
        or _correction_required(item)
        or not payload.get("revealed_answer")
    ):
        return
    prompt = snapshot.get("prompt") or {}
    feedback = payload["answer_feedback"]
    if snapshot.get("mode") in ("en_to_zh", "audio_to_zh"):
        cue = prompt.get("word") or feedback.get("word")
    elif snapshot.get("mode") in ("zh_to_en", "audio_to_en"):
        cue = prompt.get("meaning") or feedback.get("core_meaning_zh")
    else:
        cue = prompt.get("sentence") or prompt.get("target_word") or feedback.get("word")
    if cue and cue != payload["revealed_answer"]:
        payload["recall_cue"] = cue


def _public_item(
    item: VocabularyReviewItem,
    candidate_cache=None,
    word: DictationWord | None = None,
) -> dict:
    snapshot = public_recall_snapshot(item, candidate_cache)
    answer_payload = _safe_json(item.answer_payload_json)
    english_mode = snapshot.get("mode") in {"audio_to_en", "zh_to_en", "context_fill"}
    payload = {
        "review_item_id": item.id,
        "queue_item_id": item.id,
        "word_id": item.word_id,
        "book_id": item.book_id,
        "sense_id": item.sense_id,
        "dimension": item.dimension,
        "question_id": item.question_id,
        "question": snapshot,
        "mode": snapshot.get("mode"),
        "due_at": item.due_at.isoformat() if item.due_at else None,
        "stage": item.stage_at_claim,
        "answered": item.first_attempt_id is not None,
        "first_attempt_id": item.first_attempt_id,
        "first_is_correct": item.first_is_correct,
        "first_answer": item.first_answer,
        "first_response_kind": item.first_response_kind,
        "correction_required": _correction_required(item),
        "correction_attempt_id": item.correction_attempt_id,
        "correction_is_correct": item.correction_is_correct,
        "correction_answer": item.correction_answer,
        "correction_count": int(item.correction_count or 0),
        "correction_max_attempts": MAX_CORRECTION_ATTEMPTS,
        "correction_retry_allowed": _correction_required(item)
        and int(item.correction_count or 0) < MAX_CORRECTION_ATTEMPTS,
        "correction_exhausted": bool(item.correction_exhausted),
        "remediation_kind": item.remediation_kind,
        "deferred_to_review": bool(item.deferred_to_review),
        # These are only input capabilities.  The answer and its shape remain
        # server-side until this item has been answered.
        "answer_length": MAX_ENGLISH_ANSWER_LENGTH if english_mode else 0,
        "answer_separators": SAFE_ENGLISH_SEPARATORS if english_mode else [],
    }
    if item.first_attempt_id:
        revealed_answer = answer_payload.get("answer")
        revealed_option_id = None
        if answer_payload.get("answer_type") == "option_id":
            revealed_option_id = answer_payload.get("answer_option_id")
            option = next(
                (
                    candidate
                    for candidate in snapshot.get("options") or []
                    if str(candidate.get("id")) == str(revealed_option_id)
                ),
                None,
            )
            revealed_answer = option.get("label") if option else None
        payload["revealed_answer"] = revealed_answer
        payload["revealed_answer_option_id"] = revealed_option_id
        payload["answer_feedback"] = _answer_feedback(item, word)
        _add_recall_cue(payload, item, snapshot)
    return payload


def _session_payload(
    user: User, session: VocabularyReviewSession, now=None, *, due_sense_ids=None
) -> dict:
    now = utc_naive(now)
    candidate_cache = {}
    item_rows = list(session.items)
    words_by_id = {}
    word_ids = {item.word_id for item in item_rows if item.word_id is not None}
    if word_ids:
        words_by_id = {
            word.id: word
            for word in DictationWord.query.options(joinedload(DictationWord.book))
            .filter(DictationWord.id.in_(word_ids))
            .all()
        }
    items = [
        _public_item(item, candidate_cache, words_by_id.get(item.word_id)) for item in item_rows
    ]
    due_count, remaining_due_count = _session_due_counts(user, session, now, due_sense_ids)
    answered_count = sum(item["answered"] and not item["correction_required"] for item in items)
    payload = {
        "ok": True,
        "supports_forgot_response": True,
        "session_id": session.id,
        "session_token": session.session_token,
        "status": session.status,
        "review_date": session.review_date.isoformat(),
        "origin_task_id": session.origin_task_id,
        "batch_limit": session.batch_limit,
        "total_count": len(items),
        "answered_count": answered_count,
        "remaining_count": max(0, len(items) - answered_count),
        "due_count": due_count,
        "remaining_due_count": remaining_due_count,
        # ``words`` keeps the response compatible with the existing miniprogram
        # queue renderer while the session fields make its ownership explicit.
        "items": items,
        "words": items,
        "queue_token": session.queue_token,
        "settlement": _settlement_result(session),
    }
    from services.vocabulary_error_review import decorate_session

    return decorate_session(user, session, payload, now)


def _review_item_skip_reason(item: VocabularyReviewItem) -> str | None:
    """Validate a client-reported unusable frozen item on the server.

    The client may report that a row cannot be rendered, but it cannot decide
    that a valid row is optional. This validator only inspects the frozen
    server snapshot, answer contract, and the referenced word; it never trusts
    a client-supplied answer or skip reason.
    """

    if item is None:
        return "invalid_item"
    if not item.word_id or db.session.get(DictationWord, item.word_id) is None:
        return "missing_word"
    if not item.sense_id:
        return "invalid_item"
    if not item.question_id or not item.question_snapshot_json or not item.answer_payload_json:
        return "invalid_question"
    try:
        snapshot = json.loads(item.question_snapshot_json)
        answer_payload = json.loads(item.answer_payload_json)
    except (TypeError, ValueError, json.JSONDecodeError):
        return "invalid_question"
    if not isinstance(snapshot, dict) or not isinstance(answer_payload, dict):
        return "invalid_question"
    if not isinstance(item.due_at, datetime):
        return "invalid_time"
    meaning = snapshot.get("mode") in ("en_to_zh", "audio_to_zh") and answer_payload.get("answer_type") == "chinese"
    frozen = str(answer_payload.get("answer") or "").strip() if meaning else ""
    label_text = " ".join(frozen.split())
    if len(item.question_snapshot_json) > 12000 + len(label_text) or len(item.answer_payload_json) > 8000 + len(frozen):
        return "long_text"

    dimension = str(item.dimension or "").strip().lower()
    mode = str(snapshot.get("mode") or "").strip().lower()
    prompt = snapshot.get("prompt")
    if dimension not in DIMENSIONS:
        return "invalid_dimension"
    if mode not in VALID_REVIEW_MODES or not isinstance(prompt, dict):
        return "invalid_question"
    if str(snapshot.get("question_id") or "").strip() != str(item.question_id):
        return "invalid_question"

    def text(value, limit=2000):
        if value is None:
            return ""
        value = str(value).strip()
        return value if len(value) <= limit else ""

    prompt_values = (
        prompt.get("word"),
        prompt.get("meaning"),
        prompt.get("sentence"),
        prompt.get("translation"),
        prompt.get("instruction"),
        prompt.get("audio_url"),
        prompt.get("audio_tts_url"),
    )
    if any(value is not None and len(str(value)) > 2000 for value in prompt_values):
        return "long_text"

    options = snapshot.get("options")
    normalized_options = []
    if options is not None:
        if not isinstance(options, list):
            return "missing_options"
        seen = set()
        for option in options:
            if not isinstance(option, dict):
                return "missing_options"
            option_id = text(option.get("id"), 200)
            label = option.get("label")
            if not label_text or label != label_text:
                label = text(label, 500)
            if not option_id or not label or option_id in seen:
                return "missing_options"
            seen.add(option_id)
            normalized_options.append(option_id)

    if mode == "en_to_zh" and not text(prompt.get("word")):
        return "missing_meaning_prompt"
    if mode == "zh_to_en" and not text(prompt.get("meaning")):
        return "missing_meaning_prompt"
    if mode in {"audio_to_en", "audio_to_zh"} and not text(
        prompt.get("audio_url") or prompt.get("audio_tts_url")
    ):
        return "missing_audio"
    if mode == "audio_to_zh" and not normalized_options and not (
        meaning and public_recall_snapshot(item).get("options")
    ):
        return "missing_options"
    if mode == "context_fill" and not text(prompt.get("sentence")):
        return "missing_context"
    if mode == "context_choice":
        if not normalized_options:
            return "missing_options"
        if not text(prompt.get("sentence")) and not text(prompt.get("target_word")):
            return "missing_context"

    answer_type = str(answer_payload.get("answer_type") or "").strip().lower()
    if answer_type == "option_id":
        answer_option_id = text(answer_payload.get("answer_option_id"), 200)
        if not answer_option_id or answer_option_id not in normalized_options:
            return "missing_options"
    elif answer_type in {"chinese", "english", "english_text"}:
        if not frozen and not text(answer_payload.get("answer"), 200):
            return "missing_answer"
    elif answer_type == "numeric":
        if mode != "audio_to_en":
            return "invalid_question"
        if not text(answer_payload.get("answer"), 200):
            return "missing_answer"
    else:
        return "missing_answer"
    return None


def _validated_skipped_items(
    session: VocabularyReviewSession,
    payload: dict,
    items: list[VocabularyReviewItem],
) -> dict[int, str]:
    """Return server-approved deferred rows; reject malicious omissions."""

    raw_skipped = payload.get("skipped_items")
    if raw_skipped in (None, ""):
        return {}
    if not isinstance(raw_skipped, list) or len(raw_skipped) > len(items):
        raise VocabularyAutonomousReviewError("invalid_review_item_skips", 400)
    by_id = {item.id: item for item in items}
    approved: dict[int, str] = {}
    invalid = []
    for entry in raw_skipped:
        if not isinstance(entry, dict):
            raise VocabularyAutonomousReviewError("invalid_review_item_skips", 400)
        try:
            item_id = int(entry.get("review_item_id") or entry.get("queue_item_id"))
        except (TypeError, ValueError) as error:
            raise VocabularyAutonomousReviewError("invalid_review_item_skips", 400) from error
        reason = str(entry.get("reason") or "").strip().lower()
        if item_id not in by_id or reason not in VALID_REVIEW_SKIP_REASONS:
            invalid.append({"review_item_id": item_id, "reason": reason})
            continue
        previous = approved.get(item_id)
        if previous and previous != reason:
            invalid.append({"review_item_id": item_id, "reason": reason})
            continue
        approved[item_id] = reason

    for item_id, supplied_reason in approved.items():
        server_reason = _review_item_skip_reason(by_id[item_id])
        if server_reason != supplied_reason:
            invalid.append(
                {
                    "review_item_id": item_id,
                    "reason": supplied_reason,
                    "server_reason": server_reason or "usable",
                }
            )
    if invalid:
        raise VocabularyAutonomousReviewError(
            "review_item_skip_invalid",
            409,
            invalid_skips=invalid,
        )
    return approved


def _claim_candidate_signature(candidates):
    return [
        {
            **{key: value for key, value in candidate.items() if key not in {"word", "mastery"}},
            "word_id": candidate["word"].id,
            "sense_id": candidate["mastery"].sense_id,
        }
        for candidate in candidates
    ]


def _revalidate_claim_candidates(user, now, candidates, prepared_signature):
    """Recheck only this finite batch after its session insert holds the lock."""

    senses = {candidate["mastery"].sense_id for candidate in candidates}
    with closing(_iter_due_candidates(user, now, only_sense_ids=senses)) as current:
        refreshed = _materialize_due_candidates(current, len(candidates))
    if _claim_candidate_signature(refreshed) != prepared_signature:
        raise VocabularyAutonomousReviewError("review_claim_changed", 409)


def _begin_claim_outer_transaction():
    """Keep the claim SAVEPOINT inside the route's real SQLite transaction."""

    connection = db.session.connection()
    if connection.dialect.name == "sqlite":
        driver = connection.connection.driver_connection
        if not driver.in_transaction:
            # Python's legacy sqlite mode does not BEGIN for SELECT. Without
            # this, releasing the first SAVEPOINT commits the empty session
            # before revalidation, so a later rollback cannot remove it.
            connection.exec_driver_sql("BEGIN")


def claim_today_review(
    user: User,
    *,
    origin_task_id=None,
    now: datetime | None = None,
    optional: bool = False,
) -> dict:
    """Restore one active session or claim the next finite due batch."""

    now = utc_naive(now)
    from services import vocabulary_error_review as error_review

    if error_review.enabled(user, now):
        return error_review.claim_today_review(
            user, origin_task_id=origin_task_id, now=now, optional=optional
        )
    origin_task = _validate_origin_task(user, origin_task_id)
    if origin_task:
        try:
            assert_task_write_allowed(origin_task, now)
        except TaskDateGateError as error:
            raise VocabularyAutonomousReviewError(
                error.error,
                error.status_code,
                message=error.message,
                **error.details,
            ) from error
    review_date = _review_date_for_origin_task(origin_task, now)
    active = _active_session_for_date(user.id, review_date)
    # Display totals are prepared before stale-session updates, attaching an
    # origin task or inserting a claim can acquire SQLite's write lock.
    due_sense_ids = _due_sense_ids(user, now)
    if active:
        _expire_stale_active_sessions(user.id, now)
        if origin_task and active.origin_task_id is None:
            active.origin_task_id = origin_task.id
        return _session_payload(user, active, now, due_sense_ids=due_sense_ids)

    batch_limit = MAX_REVIEW_BATCH
    with closing(_iter_due_candidates(user, now)) as candidates:
        materialized_candidates = _materialize_due_candidates(candidates, batch_limit)
    prepared_signature = _claim_candidate_signature(materialized_candidates)
    _expire_stale_active_sessions(user.id, now)
    if not materialized_candidates:
        return {
            "ok": True,
            "supports_forgot_response": True,
            "empty": True,
            "status": "empty",
            "session_id": None,
            "origin_task_id": origin_task.id if origin_task else None,
            "total_count": 0,
            "due_count": 0,
            "remaining_due_count": 0,
            "items": [],
            "words": [],
        }

    # The mandatory batch size is a server policy. Accepting a client-provided
    # lower limit would let a modified client answer one item and obtain the
    # whole day's task clearance.
    claim_key = f"vocabulary-review:{user.id}:{review_date.isoformat()}"
    session = VocabularyReviewSession(
        student_id=user.id,
        origin_task_id=origin_task.id if origin_task else None,
        review_date=review_date,
        status=VocabularyReviewSession.STATUS_ACTIVE,
        claim_key=claim_key,
        session_token=secrets.token_urlsafe(32)[:SESSION_TOKEN_MAX_LENGTH],
        queue_token=secrets.token_urlsafe(32)[:SESSION_TOKEN_MAX_LENGTH],
        batch_limit=batch_limit,
        started_at=now,
    )
    try:
        # The unique active claim key is the database-level race guard.  A
        # nested transaction preserves an outer request transaction so the
        # winner's session can be returned after a concurrent loser retries.
        _begin_claim_outer_transaction()
        with db.session.begin_nested():
            db.session.add(session)
            db.session.flush()
    except OperationalError:
        raise VocabularyAutonomousReviewError("review_claim_in_progress", 409) from None
    except IntegrityError:
        active = _active_session_for_date(user.id, review_date)
        if active:
            return _session_payload(user, active, now, due_sense_ids=due_sense_ids)
        raise VocabularyAutonomousReviewError("review_claim_conflict", 409) from None

    # Enrollment can commit after the legacy preflight but before this insert.
    # Holding the writer lock here makes activation and old-session creation
    # mutually exclusive. Global OFF still performs no policy-table query.
    if error_review.enabled(user, now):
        raise VocabularyAutonomousReviewError("review_policy_changed", 409, retryable=True)
    _revalidate_claim_candidates(user, now, materialized_candidates, prepared_signature)
    for index, candidate in enumerate(materialized_candidates):
        word = candidate["word"]
        item = VocabularyReviewItem(
            session_id=session.id,
            student_id=user.id,
            book_id=word.book_id,
            word_id=word.id,
            sense_id=candidate["mastery"].sense_id,
            dimension=candidate["dimension"],
            due_at=candidate["due_at"],
            stage_at_claim=candidate["stage"],
            queue_index=index,
            remediation_kind=candidate.get("remediation_kind"),
            question_id=candidate["public"]["question_id"],
            question_snapshot_json=json.dumps(
                candidate["public"], ensure_ascii=False, sort_keys=True
            ),
            answer_payload_json=json.dumps(candidate["answer"], ensure_ascii=False, sort_keys=True),
        )
        db.session.add(item)
    db.session.flush()
    return _session_payload(user, session, now, due_sense_ids=due_sense_ids)


def get_review_session(user: User, session_id: int, session_token: str | None = None) -> dict:
    session = _session_for_user(user, session_id, session_token, require_token=True)
    return _session_payload(user, session)


def _answer_result(item, attempt, *, idempotent=False, settled=False):
    snapshot = _safe_json(item.question_snapshot_json)
    answer_payload = _safe_json(item.answer_payload_json)
    revealed_answer = answer_payload.get("answer")
    revealed_option_id = None
    if answer_payload.get("answer_type") == "option_id":
        revealed_option_id = answer_payload.get("answer_option_id")
        option = next(
            (
                candidate
                for candidate in snapshot.get("options") or []
                if str(candidate.get("id")) == str(revealed_option_id)
            ),
            None,
        )
        revealed_answer = option.get("label") if option else None
    return {
        "ok": True,
        "independent_review": True,
        "is_correct": bool(attempt.is_correct),
        "first_attempt": bool(attempt.is_first_attempt),
        "idempotent": bool(idempotent),
        "settled": bool(settled),
        "attempt_id": attempt.attempt_id,
        "review_item_id": item.id,
        "queue_item_id": item.id,
        "word_id": item.word_id,
        "question_id": item.question_id,
        "dimension": item.dimension,
        "student_answer": attempt.student_answer,
        "response_kind": attempt.response_kind,
        "first_response_kind": item.first_response_kind,
        "attempt_kind": attempt.attempt_kind,
        "correction_required": _correction_required(item),
        "correction_count": int(item.correction_count or 0),
        "correction_max_attempts": MAX_CORRECTION_ATTEMPTS,
        "correction_retry_allowed": _correction_required(item)
        and int(item.correction_count or 0) < MAX_CORRECTION_ATTEMPTS,
        "correction_exhausted": bool(item.correction_exhausted),
        "deferred_to_review": bool(item.deferred_to_review),
        "revealed_answer": revealed_answer,
        "revealed_answer_option_id": revealed_option_id,
        "answer_feedback": _answer_feedback(item),
    }


def _apply_review_item_state(
    user: User,
    item: VocabularyReviewItem,
    is_correct: bool,
    answered_at: datetime,
) -> None:
    """Apply one durable first answer exactly once at answer time."""

    # SQLite ignores SELECT ... FOR UPDATE, and another request can commit a
    # first answer after this session loaded ``item``. Claim the transition in
    # the database before touching mastery; an ORM-cached False is not proof
    # that the answer has not already consumed its remediation budget.
    try:
        claimed = (
            VocabularyReviewItem.query.filter_by(
                id=item.id,
                student_id=user.id,
                state_applied=False,
            )
            .execution_options(**{DUE_CACHE_BULK_USERS_OPTION: (user.id,)})
            .update(
                {VocabularyReviewItem.state_applied: True},
                synchronize_session=False,
            )
        )
    except OperationalError:
        raise VocabularyAutonomousReviewError("review_answer_in_progress", 409) from None
    if claimed != 1:
        db.session.refresh(item)
        return
    mastery = _mastery_for(user.id, item.sense_id)
    if mastery is None:
        mastery = ensure_mastery(user, item.word, item.sense)
    if item.remediation_kind:
        answer_date = local_date(utc_naive(answered_at))
        if getattr(mastery, "review_remediation_date", None) != answer_date:
            mastery.review_remediation_date = answer_date
            mastery.review_remediation_count = 0
        mastery.review_remediation_count = min(
            MAX_REMEDIATION_PER_WORD,
            int(getattr(mastery, "review_remediation_count", 0) or 0) + 1,
        )
    if getattr(mastery, "review_related_dimension", None) == item.dimension:
        mastery.review_related_dimension = None
        mastery.review_related_due_at = None
    _apply_dimension_answer(
        mastery,
        item.dimension,
        bool(is_correct),
        utc_naive(answered_at),
        bootstrap_dimensions=(),
    )
    from services.vocabulary_error_review import record_review_answer

    record_review_answer(user, item, is_correct, utc_naive(answered_at))
    if (
        item.first_response_kind == "forgot"
        and item.deferred_to_review
        and item.remediation_kind == "same_dimension"
        and not is_correct
    ):
        # Only legacy clients skip the immediate correction.
        _schedule_related_dimension(mastery, item.dimension, utc_naive(answered_at))
    item.state_applied = True


def _schedule_related_dimension(
    mastery: StudentVocabularyMastery,
    dimension: str,
    now: datetime,
) -> str | None:
    """Release one related dimension at the normal first review interval."""

    related = related_dimension_for(dimension)
    if not related:
        return None
    due_attr = f"{related}_next_due_at"
    due = now + timedelta(days=REVIEW_INTERVALS_DAYS[0])
    current_due = getattr(mastery, due_attr, None)
    # Pulling an already-later due date forward is allowed for a diagnostic,
    # but the stage and every other dimension remain untouched. Never replace
    # an already-earlier due date.
    if current_due is None or current_due > due:
        setattr(mastery, due_attr, due)
    mastery.review_related_dimension = related
    mastery.review_related_due_at = getattr(mastery, due_attr, due)
    return related


def _restore_first_attempt_state(
    user: User,
    item: VocabularyReviewItem,
    attempt: VocabularyReviewAttempt,
) -> None:
    """Repair an interrupted/idempotent path without grading a second answer."""

    item.first_attempt_id = attempt.attempt_id
    item.first_is_correct = bool(attempt.is_correct)
    item.first_answer = attempt.student_answer[:100]
    item.first_response_kind = attempt.response_kind
    # The persisted deferred flag distinguishes old clients from a current
    # correction. A replay must not change the pending action.
    _apply_review_item_state(
        user,
        item,
        bool(attempt.is_correct),
        attempt.submitted_at,
    )


def submit_review_answer(
    user: User,
    session_id: int,
    payload: dict,
    *,
    session_token: str | None = None,
    now: datetime | None = None,
    independent_review: bool = False,
) -> dict:
    now = utc_naive(now)
    session_token = session_token or str(payload.get("session_token") or "").strip() or None
    session = _session_for_user(
        user,
        session_id,
        session_token,
        lock=True,
        require_token=True,
    )
    _assert_review_session_write_allowed(user, session, now, independent_review=independent_review)
    try:
        item_id = int(payload.get("review_item_id") or payload.get("queue_item_id"))
    except (TypeError, ValueError) as error:
        raise VocabularyAutonomousReviewError("invalid_review_item_id", 400) from error
    item = (
        VocabularyReviewItem.query.filter_by(
            id=item_id,
            session_id=session.id,
            student_id=user.id,
        )
        .with_for_update()
        .first()
    )
    if not item:
        raise VocabularyAutonomousReviewError("review_item_not_in_session", 409)
    supplied_question_id = str(payload.get("question_id") or "").strip()
    supplied_word_id = payload.get("word_id")
    supplied_sense_id = payload.get("sense_id")
    supplied_dimension = str(payload.get("dimension") or "").strip().lower()
    if (
        supplied_question_id != item.question_id
        or str(supplied_word_id) != str(item.word_id)
        or str(supplied_sense_id) != str(item.sense_id)
        or supplied_dimension != item.dimension
    ):
        raise VocabularyAutonomousReviewError("review_question_changed", 409)
    response_kind = _response_kind(payload)
    raw_attempt_id = str(payload.get("attempt_id") or "").strip()
    if len(raw_attempt_id) > SESSION_TOKEN_MAX_LENGTH:
        raise VocabularyAutonomousReviewError(
            "attempt_id_too_long", 400, max_length=SESSION_TOKEN_MAX_LENGTH
        )
    attempt_id = raw_attempt_id or f"vocabulary-review:{session.id}:{item.id}"

    existing_attempt = VocabularyReviewAttempt.query.filter_by(
        student_id=user.id,
        attempt_id=attempt_id,
    ).first()
    if session.status != VocabularyReviewSession.STATUS_ACTIVE:
        if existing_attempt and (
            existing_attempt.item_id != item.id or not existing_attempt.is_first_attempt
        ):
            raise VocabularyAutonomousReviewError("attempt_id_conflict", 409)
        first_attempt = existing_attempt or (
            VocabularyReviewAttempt.query.filter_by(item_id=item.id, is_first_attempt=True)
            .order_by(VocabularyReviewAttempt.id.asc())
            .first()
        )
        if first_attempt:
            return _answer_result(
                item,
                first_attempt,
                idempotent=True,
                settled=session.status == VocabularyReviewSession.STATUS_SETTLED,
            )
        raise VocabularyAutonomousReviewError("review_session_not_active", 409)
    if existing_attempt:
        if existing_attempt.item_id != item.id or not existing_attempt.is_first_attempt:
            raise VocabularyAutonomousReviewError("attempt_id_conflict", 409)
        _restore_first_attempt_state(user, item, existing_attempt)
        if not _supports_correction(payload, item):
            _bypass_legacy_correction(item)
        return _answer_result(item, existing_attempt, idempotent=True)
    if item.first_attempt_id:
        first_attempt = (
            VocabularyReviewAttempt.query.filter_by(
                item_id=item.id,
                is_first_attempt=True,
            )
            .order_by(VocabularyReviewAttempt.id.asc())
            .first()
        )
        if first_attempt:
            # A second tab may submit a stale local answer after the first tab
            # won.  Return the durable first result instead of grading twice.
            _restore_first_attempt_state(user, item, first_attempt)
            if not _supports_correction(payload, item):
                _bypass_legacy_correction(item)
            return _answer_result(item, first_attempt, idempotent=True)
        raise VocabularyAutonomousReviewError("review_item_already_answered", 409)
    answer = str(payload.get("answer") or "").strip()
    selected = False
    if response_kind == "answer":
        answer, selected = _resolve_review_submission(item, answer)
    if (not answer and response_kind == "answer") or (response_kind == "forgot" and len(answer) > 200):
        raise VocabularyAutonomousReviewError("missing_answer", 400)
    if response_kind == "forgot":
        invalid_reason = _review_item_skip_reason(item)
        if invalid_reason:
            raise VocabularyAutonomousReviewError(
                "review_item_invalid", 409, skip_reason=invalid_reason
            )

    snapshot = _safe_json(item.question_snapshot_json)
    try:
        input_mode, input_grant_id = resolve_submission_input(
            user,
            snapshot.get("mode") or "en_to_zh",
            payload.get("input_mode"),
            task_id=session.origin_task_id,
            now=now,
        )
    except ValueError as error:
        raise VocabularyAutonomousReviewError("invalid_input_mode", 400) from error
    expected = _safe_json(item.answer_payload_json)
    if response_kind == "forgot":
        is_correct = False
    elif item.dimension == "context_use":
        is_correct = grade_context_answer(snapshot, expected, answer)
    elif expected.get("answer_type") == "chinese":
        is_correct = grade_meaning_recall(snapshot, expected, answer)
    elif expected.get("answer_type") == "numeric":
        is_correct = is_numeric_answer_correct(
            answer, expected.get("answer") or "", kind=expected.get("numeric_kind")
        )
    else:
        is_correct = is_english_answer_correct(
            answer,
            expected.get("answer") or "",
            accepted_answers=expected.get("accepted_answers") or [],
        )
    attempt = VocabularyReviewAttempt(
        session_id=session.id,
        item_id=item.id,
        student_id=user.id,
        attempt_id=attempt_id,
        question_id=item.question_id,
        student_answer=answer[:100],
        response_kind=response_kind,
        is_correct=is_correct,
        is_first_attempt=True,
        attempt_kind="first",
        input_mode="choice" if selected else input_mode,
        input_grant_id=input_grant_id,
        submitted_at=now,
    )
    from services.vocabulary_error_review import prepare_answer_write

    prepare_answer_write(VocabularyAutonomousReviewError)
    try:
        with db.session.begin_nested():
            db.session.add(attempt)
            db.session.flush()
    except OperationalError:
        raise VocabularyAutonomousReviewError("review_answer_in_progress", 409) from None
    except IntegrityError:
        duplicate = VocabularyReviewAttempt.query.filter_by(
            student_id=user.id,
            attempt_id=attempt_id,
        ).first()
        if duplicate and duplicate.item_id == item.id and duplicate.is_first_attempt:
            _restore_first_attempt_state(user, item, duplicate)
            return _answer_result(item, duplicate, idempotent=True)
        first_attempt = (
            VocabularyReviewAttempt.query.filter_by(
                item_id=item.id,
                is_first_attempt=True,
            )
            .order_by(VocabularyReviewAttempt.id.asc())
            .first()
        )
        if first_attempt:
            _restore_first_attempt_state(user, item, first_attempt)
            return _answer_result(item, first_attempt, idempotent=True)
        raise VocabularyAutonomousReviewError("attempt_id_conflict", 409) from None

    item.first_attempt_id = attempt_id
    item.first_is_correct = is_correct
    item.first_answer = answer[:100]
    item.first_response_kind = response_kind
    if response_kind == "forgot":
        item.deferred_to_review = not _supports_correction(payload, item)
    _apply_review_item_state(user, item, is_correct, now)
    if not _supports_correction(payload, item):
        _bypass_legacy_correction(item)
    return _answer_result(item, attempt)


def submit_review_correction(
    user: User,
    session_id: int,
    payload: dict,
    *,
    session_token: str | None = None,
    now: datetime | None = None,
    independent_review: bool = False,
) -> dict:
    """Record a bounded, non-formal correction for a wrong review answer."""

    now = utc_naive(now)
    session_token = session_token or str(payload.get("session_token") or "").strip() or None
    session = _session_for_user(
        user,
        session_id,
        session_token,
        lock=True,
        require_token=True,
    )
    _assert_review_session_write_allowed(user, session, now, independent_review=independent_review)
    try:
        item_id = int(payload.get("review_item_id") or payload.get("queue_item_id"))
    except (TypeError, ValueError) as error:
        raise VocabularyAutonomousReviewError("invalid_review_item_id", 400) from error
    item = (
        VocabularyReviewItem.query.filter_by(
            id=item_id,
            session_id=session.id,
            student_id=user.id,
        )
        .with_for_update()
        .first()
    )
    if not item:
        raise VocabularyAutonomousReviewError("review_item_not_in_session", 409)
    supplied_identity = (
        str(payload.get("question_id") or "").strip(),
        str(payload.get("word_id") or ""),
        str(payload.get("sense_id") or ""),
        str(payload.get("dimension") or "").strip().lower(),
    )
    expected_identity = (
        item.question_id,
        str(item.word_id),
        str(item.sense_id),
        item.dimension,
    )
    if supplied_identity != expected_identity:
        raise VocabularyAutonomousReviewError("review_question_changed", 409)
    attempt_id = str(payload.get("attempt_id") or "").strip()
    if not attempt_id:
        raise VocabularyAutonomousReviewError("attempt_id_required", 400)
    if len(attempt_id) > SESSION_TOKEN_MAX_LENGTH:
        raise VocabularyAutonomousReviewError(
            "attempt_id_too_long", 400, max_length=SESSION_TOKEN_MAX_LENGTH
        )
    existing = VocabularyReviewAttempt.query.filter_by(
        student_id=user.id,
        attempt_id=attempt_id,
    ).first()
    if existing:
        if existing.item_id != item.id or existing.attempt_kind != "correction":
            raise VocabularyAutonomousReviewError("attempt_id_conflict", 409)
        return _correction_result(item, existing, idempotent=True)
    if not _correction_required(item):
        raise VocabularyAutonomousReviewError("correction_not_required", 409)
    answer, selected = _resolve_review_submission(item, str(payload.get("answer") or "").strip())
    if not answer:
        raise VocabularyAutonomousReviewError("missing_answer", 400)

    snapshot = _safe_json(item.question_snapshot_json)
    try:
        input_mode, input_grant_id = resolve_submission_input(
            user,
            snapshot.get("mode") or "en_to_zh",
            payload.get("input_mode"),
            task_id=session.origin_task_id,
            now=now,
        )
    except ValueError as error:
        raise VocabularyAutonomousReviewError("invalid_input_mode", 400) from error
    expected = _safe_json(item.answer_payload_json)
    if item.dimension == "context_use":
        is_correct = grade_context_answer(snapshot, expected, answer)
    elif expected.get("answer_type") == "chinese":
        is_correct = grade_meaning_recall(snapshot, expected, answer)
    elif expected.get("answer_type") == "numeric":
        is_correct = is_numeric_answer_correct(
            answer, expected.get("answer") or "", kind=expected.get("numeric_kind")
        )
    else:
        is_correct = is_english_answer_correct(
            answer,
            expected.get("answer") or "",
            accepted_answers=expected.get("accepted_answers") or [],
        )
    attempt = VocabularyReviewAttempt(
        session_id=session.id,
        item_id=item.id,
        student_id=user.id,
        attempt_id=attempt_id,
        question_id=item.question_id,
        student_answer=answer[:100],
        is_correct=is_correct,
        is_first_attempt=False,
        attempt_kind="correction",
        input_mode="choice" if selected else input_mode,
        input_grant_id=input_grant_id,
        submitted_at=now,
    )
    try:
        with db.session.begin_nested():
            db.session.add(attempt)
            db.session.flush()
    except OperationalError:
        raise VocabularyAutonomousReviewError("review_correction_in_progress", 409) from None
    except IntegrityError:
        duplicate = VocabularyReviewAttempt.query.filter_by(
            student_id=user.id,
            attempt_id=attempt_id,
        ).first()
        if duplicate and duplicate.item_id == item.id and duplicate.attempt_kind == "correction":
            return _correction_result(item, duplicate, idempotent=True)
        raise VocabularyAutonomousReviewError("attempt_id_conflict", 409) from None

    state = correction_state(item.correction_count, is_correct)
    item.correction_attempt_id = attempt_id
    item.correction_is_correct = is_correct
    item.correction_answer = answer[:100]
    item.correction_count = state["count"]
    item.correction_exhausted = state["exhausted"]
    if state["exhausted"]:
        item.deferred_to_review = True
    if state["completed"] and item.remediation_kind == "same_dimension":
        mastery = _mastery_for(user.id, item.sense_id)
        if mastery is None:
            mastery = ensure_mastery(user, item.word, item.sense)
        if item.first_is_correct is False:
            _schedule_related_dimension(mastery, item.dimension, now)
    return _correction_result(item, attempt)


def _correction_result(
    item: VocabularyReviewItem,
    attempt: VocabularyReviewAttempt,
    *,
    idempotent: bool = False,
) -> dict:
    result = _answer_result(item, attempt, idempotent=idempotent)
    _add_recall_cue(result, item, _safe_json(item.question_snapshot_json))
    result.update(
        {
            "correction_completed": bool(item.correction_is_correct)
            or bool(item.correction_exhausted),
            "correction_required": _correction_required(item),
            "correction_is_correct": item.correction_is_correct,
            "correction_answer": item.correction_answer,
            "correction_attempt_id": item.correction_attempt_id,
            "correction_count": int(item.correction_count or 0),
            "correction_max_attempts": MAX_CORRECTION_ATTEMPTS,
            "correction_retry_allowed": _correction_required(item)
            and int(item.correction_count or 0) < MAX_CORRECTION_ATTEMPTS,
            "correction_exhausted": bool(item.correction_exhausted),
            "deferred_to_review": bool(item.deferred_to_review),
        }
    )
    return result


def _settlement_result(session: VocabularyReviewSession) -> dict | None:
    if not session.result_json:
        return None
    return _safe_json(session.result_json)


def settle_review_session(
    user: User,
    session_id: int,
    payload: dict | None = None,
    *,
    session_token: str | None = None,
    now: datetime | None = None,
    independent_review: bool = False,
) -> dict:
    now = utc_naive(now)
    payload = payload or {}
    session_token = session_token or str(payload.get("session_token") or "").strip() or None
    session = _session_for_user(
        user,
        session_id,
        session_token,
        lock=True,
        require_token=True,
    )
    _assert_review_session_write_allowed(user, session, now, independent_review=independent_review)
    existing = _settlement_result(session)
    if existing:
        return existing
    if session.status != VocabularyReviewSession.STATUS_ACTIVE:
        raise VocabularyAutonomousReviewError("review_session_not_active", 409)
    from services import vocabulary_error_review as error_review

    policy_mode = error_review.session_mode(user, session, now)
    policy_snapshot = error_review.prepare_settlement(user, now) if policy_mode else None
    # Take the (possibly cold) display snapshot before legacy correction
    # updates or the settlement CAS can acquire the database write lock.
    due_sense_ids_before = set() if policy_mode else _due_sense_ids(user, now)
    items = (
        VocabularyReviewItem.query.filter_by(session_id=session.id, student_id=user.id)
        .order_by(VocabularyReviewItem.queue_index.asc())
        .with_for_update()
        .all()
    )
    skipped_items = _validated_skipped_items(session, payload, items)
    skipped_ids = set(skipped_items)
    affected_senses = {item.sense_id for item in items}
    # Settlement only changes this batch's senses. Check the unaffected
    # remainder before taking the write lock; its truth must not come from
    # the short-lived display count cache.
    outside_due_exists = (
        False if policy_mode else _has_due(user, now, exclude_sense_ids=affected_senses)
    )
    for item in items:
        if not _supports_correction(payload, item):
            _bypass_legacy_correction(item)
    missing = [
        item.id
        for item in items
        if item.id not in skipped_ids and (not item.first_attempt_id or _correction_required(item))
    ]
    if missing:
        raise VocabularyAutonomousReviewError(
            "review_session_incomplete",
            409,
            missing_review_item_ids=missing,
            total_count=len(items),
        )
    supplied_queue_token = str(payload.get("queue_token") or "").strip()
    if not supplied_queue_token:
        raise VocabularyAutonomousReviewError("review_queue_token_required", 400)
    if supplied_queue_token != session.queue_token:
        raise VocabularyAutonomousReviewError("review_queue_changed", 409)
    duration = payload.get("duration_seconds")
    try:
        duration = max(0, int(duration)) if duration is not None else None
    except (TypeError, ValueError) as error:
        raise VocabularyAutonomousReviewError("invalid_duration", 400) from error

    # SQLite ignores SELECT ... FOR UPDATE. Claim the state transition with an
    # atomic compare-and-swap so two gthread requests cannot both advance the
    # same dimensions before the unique settlement row is written.
    try:
        claimed = VocabularyReviewSession.query.filter_by(
            id=session.id,
            student_id=user.id,
            status=VocabularyReviewSession.STATUS_ACTIVE,
        ).update(
            {VocabularyReviewSession.status: VocabularyReviewSession.STATUS_SETTLING},
            synchronize_session=False,
        )
    except OperationalError:
        raise VocabularyAutonomousReviewError(
            "review_settlement_in_progress",
            409,
        ) from None
    if claimed != 1:
        existing_settlement = VocabularyReviewSettlement.query.filter_by(
            session_id=session.id,
            student_id=user.id,
        ).first()
        if existing_settlement:
            return _safe_json(existing_settlement.result_json)
        raise VocabularyAutonomousReviewError("review_settlement_in_progress", 409)
    session.status = VocabularyReviewSession.STATUS_SETTLING

    if policy_mode and skipped_ids:
        error_review.mark_skipped(user, skipped_ids, now)

    for item in items:
        if item.id in skipped_ids:
            # This is an explicit quarantine marker, not a mastery result. It
            # makes the frozen row settle-able while the due mastery remains
            # untouched so a later claim can regenerate it after repair.
            item.deferred_to_review = True
            item.state_applied = True
            continue
        if item.state_applied:
            continue
        attempt = (
            VocabularyReviewAttempt.query.filter_by(
                item_id=item.id,
                is_first_attempt=True,
            )
            .order_by(VocabularyReviewAttempt.id.asc())
            .first()
        )
        if not attempt:
            raise VocabularyAutonomousReviewError(
                "review_session_incomplete",
                409,
                missing_review_item_ids=[item.id],
                total_count=len(items),
            )
        _restore_first_attempt_state(user, item, attempt)

    attempts = []
    for item in items:
        attempt = (
            VocabularyReviewAttempt.query.filter_by(
                item_id=item.id,
                is_first_attempt=True,
            )
            .order_by(VocabularyReviewAttempt.id.asc())
            .first()
        )
        if attempt:
            attempts.append((item, attempt))
    correct_count = sum(bool(attempt.is_correct) for _item, attempt in attempts)
    forgot_items = []
    for item, attempt in attempts:
        if attempt.response_kind != "forgot":
            continue
        public = _public_item(item)
        feedback = public.get("answer_feedback") or {}
        forgot_items.append(
            {
                "review_item_id": item.id,
                "word_id": item.word_id,
                "sense_id": item.sense_id,
                "question_id": item.question_id,
                "dimension": item.dimension,
                "mode": public.get("mode"),
                "revealed_answer": public.get("revealed_answer"),
                "revealed_answer_option_id": public.get("revealed_answer_option_id"),
                "correct_spelling": feedback.get("word"),
                "meaning": feedback.get("core_meaning_zh"),
                "audio_tts_url": feedback.get("audio_tts_url"),
                "answer_feedback": feedback,
            }
        )
    by_dimension = {}
    for item, attempt in attempts:
        bucket = by_dimension.setdefault(item.dimension, {"correct": 0, "total": 0})
        bucket["total"] += 1
        bucket["correct"] += int(bool(attempt.is_correct))
    total_count = len(attempts)
    accuracy = round(correct_count / total_count * 100, 1) if total_count else 0.0
    if policy_mode:
        policy_counts = error_review.settlement_counts(user, session, now, policy_snapshot)
        affected_due_senses = set()
        remaining_due_count = policy_counts["remaining_due_count"]
    else:
        with closing(_iter_due_candidates(user, now, only_sense_ids=affected_senses)) as candidates:
            affected_due_senses = {candidate["mastery"].sense_id for candidate in candidates}
        remaining_due_count = len((due_sense_ids_before - affected_senses) | affected_due_senses)
    result = {
        "ok": True,
        "independent_review": True,
        "session_id": session.id,
        "status": VocabularyReviewSession.STATUS_SETTLED,
        "correct_count": correct_count,
        "total_count": total_count,
        "accuracy": accuracy,
        "forgot_count": len(forgot_items),
        "forgot_items": forgot_items,
        "dimensions": by_dimension,
        "queue_token": session.queue_token,
        "origin_task_id": session.origin_task_id,
        "skipped_count": len(skipped_ids),
        "skipped_item_ids": sorted(skipped_ids),
        "remaining_due_count": remaining_due_count,
        "continue_available": outside_due_exists or bool(affected_due_senses),
    }
    if policy_mode:
        result.update(policy_counts)
    session.status = VocabularyReviewSession.STATUS_SETTLED
    # The write gate above guarantees that settlement stays on the batch's
    # validated review day. Keep the original date so a task finished during
    # its after-midnight grace period is still attributed to that task day.
    session.claim_key = None
    session.settled_at = now
    session.duration_seconds = duration
    session.result_json = json.dumps(result, ensure_ascii=False, sort_keys=True)
    settlement = VocabularyReviewSettlement(
        session_id=session.id,
        student_id=user.id,
        session_token=session.session_token,
        result_json=session.result_json,
        settled_at=now,
    )
    try:
        with db.session.begin_nested():
            db.session.add(settlement)
            db.session.flush()
    except OperationalError:
        raise VocabularyAutonomousReviewError("review_settlement_in_progress", 409) from None
    except IntegrityError:
        # The outer transaction still contains the mastery changes. Let the
        # route roll all of them back instead of returning an existing row and
        # accidentally committing a second state transition.
        raise VocabularyAutonomousReviewError("review_settlement_conflict", 409) from None
    return result


def continue_review(
    user: User,
    session_id: int,
    *,
    session_token: str | None = None,
    now: datetime | None = None,
    independent_review: bool = False,
) -> dict:
    session = _session_for_user(user, session_id, session_token, require_token=True)
    if independent_review:
        _assert_review_session_write_allowed(user, session, utc_naive(now), independent_review=True)
    if session.status != VocabularyReviewSession.STATUS_SETTLED:
        raise VocabularyAutonomousReviewError("review_session_not_settled", 409)
    from services.vocabulary_error_review import session_mode

    options = {"optional": True} if session_mode(user, session, now) == "maintenance" else {}
    return claim_today_review(
        user,
        now=now,
        origin_task_id=None if independent_review else session.origin_task_id,
        **options,
    )


def review_preflight(
    user: User,
    task_id: int,
    *,
    now: datetime | None = None,
    gate_only: bool = False,
) -> dict:
    """Tell a task launcher whether one finite autonomous batch is required.

    ``gate_only`` is for callers that only act on ``required`` (every step of an
    in-progress learning task).  Scanning the student's whole due backlog costs
    time proportional to its size, so it is skipped whenever the answer cannot
    depend on it; ``due_count`` is then ``None``.
    """

    now = utc_naive(now)
    from services import vocabulary_error_review as error_review

    if error_review.enabled(user, now):
        return error_review.review_preflight(user, task_id, now=now, gate_only=gate_only)
    task = _validate_origin_task(user, task_id)
    task_flow_started = (
        VocabularyLearningFlow.query.filter_by(
            student_id=user.id,
            task_id=task.id,
        ).first()
        is not None
    )
    review_date = _review_date_for_origin_task(task, now)
    active = _active_session_for_date(user.id, review_date)
    latest_settled = (
        VocabularyReviewSession.query.filter_by(
            student_id=user.id,
            status=VocabularyReviewSession.STATUS_SETTLED,
            review_date=review_date,
        )
        .order_by(VocabularyReviewSession.settled_at.desc(), VocabularyReviewSession.id.desc())
        .first()
    )
    # ``required`` below is False for a started task, and for a task whose day
    # already has a settled batch and no active one, whatever the backlog is.
    backlog_cannot_gate = task_flow_started or (active is None and latest_settled is not None)
    due_count = None if gate_only and backlog_cannot_gate else _due_count(user, now)
    # Display snapshots never authorize entry. Time passing or an external
    # edit may make their count stale within the display-only TTL.
    has_due = False if backlog_cannot_gate or active else _has_due(user, now)
    # A fully settled batch is a student/date-bound clearance, regardless of
    # whether it was entered from Home or from a particular task. This keeps
    # the finite-batch overload guard useful when a student has two tasks in a
    # day. The remaining due count is deliberately still returned so Home can
    # offer the next batch; it is not silently converted into task progress.
    # Review is an entry gate, not an interrupt. A group's queue is fetched
    # after every answer, so applying the due-time check to an existing flow
    # can redirect a student in the middle of a task when a dimension becomes
    # due by a few seconds. Keep Home's review debt/session intact, but let an
    # already-started teacher task resume until its own state machine settles.
    required = bool(not task_flow_started and (active or (has_due and latest_settled is None)))
    return {
        "ok": True,
        "task_id": task.id,
        "required": required,
        "review_required": required,
        "task_flow_started": task_flow_started,
        "due_count": due_count,
        "batch_limit": MAX_REVIEW_BATCH,
        "active_session_id": active.id if active else None,
        "active_session_token": active.session_token if active else None,
        "clearance_session_id": latest_settled.id if latest_settled else None,
        "clearance_review_date": (
            latest_settled.review_date.isoformat() if latest_settled else None
        ),
        "origin_task_id": task.id,
        "remaining_due_count": due_count,
    }


def review_summary(user: User, *, now: datetime | None = None) -> dict:
    now = utc_naive(now)
    from services import vocabulary_error_review as error_review

    if error_review.enabled(user, now):
        return error_review.review_summary(user, now=now)
    active = _active_session_for_date(user.id, local_date(now))
    due_count = _due_count(user, now)
    active_remaining = 0
    if active:
        active_items = VocabularyReviewItem.query.filter_by(
            session_id=active.id,
            student_id=user.id,
        ).all()
        active_remaining = sum(
            item.first_attempt_id is None or _correction_required(item) for item in active_items
        )
    # Even an all-answered session still needs its once-only settlement. Keep
    # Home's entry visible so a crash between the final answer and settle does
    # not leave an invisible gate that blocks every teacher task.
    review_due_count = max(1, active_remaining) if active else due_count
    return {
        "ok": True,
        "due_count": due_count,
        "review_due_count": review_due_count,
        "batch_limit": MAX_REVIEW_BATCH,
        "active_session_id": active.id if active else None,
        "active_session_token": active.session_token if active else None,
        "has_active_session": bool(active),
    }
