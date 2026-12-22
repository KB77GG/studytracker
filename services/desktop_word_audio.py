"""Bind opaque media URLs to the current 2F position, never to a caller-supplied word."""

import hmac
import json
from dataclasses import dataclass

from flask import current_app, session

from dictation_answers import canonical_vocabulary_word, is_english_answer_correct
from dictation_numeric import classify_numeric_dictation, is_numeric_answer_correct
from models import (
    DictationWord,
    VocabularyLearningQuestion,
    VocabularyReviewAttempt,
    db,
)
from services import desktop_word_media as media
from services import desktop_words as scope
from services import practice_vocabulary_web as web
from services import vocabulary_autonomous_review as review
from services import vocabulary_group_learning as learning
from services.dictation_review import local_date
from services.practice_vocabulary_web import PracticeVocabularyError as Refuse
from services.task_date_gate import task_date_access

LISTEN = {"audio_to_en", "audio_to_zh"}


@dataclass(frozen=True)
class Slot:
    kind: str
    index: int
    word_id: int
    book_id: int
    numeric: bool
    position: tuple
    reference: str
    alternatives: tuple = ()
    numeric_kind: str | None = None

    def url(self, base, student):
        secret = current_app.secret_key
        if isinstance(secret, str):
            secret = secret.encode()
        raw = json.dumps(
            [
                "desktop-word",
                base,
                student.identity_key,
                session.get("practice_vocabulary_csrf"),
                self.kind,
                self.index,
                self.word_id,
                self.book_id,
                self.numeric,
                self.position,
            ]
        ).encode()
        return base + "/audio/" + hmac.digest(secret, raw, "sha256").hex()

    def read(self):
        word = db.session.get(DictationWord, self.word_id)
        if not word or word.book_id != self.book_id or not self.reference:
            return None
        # A catalog row can be edited in place while the queue is frozen.
        # Check the source BEFORE considering even a bound recording.
        if self.numeric_kind or classify_numeric_dictation(self.reference):
            matches = is_numeric_answer_correct(word.word, self.reference, self.numeric_kind)
        else:
            actual = canonical_vocabulary_word(word.word) or word.word
            matches = actual == self.reference or is_english_answer_correct(
                actual, self.reference, accepted_answers=self.alternatives
            )
        if matches:
            return media.recording(word, self.numeric)


def _numeric(prompt, word_id):
    # Preserve legacy URLs without opt-in. Never dereference a snapshot URL.
    return prompt.get("audio_tts_url") == f"/dictation/words/{word_id}/tts?numeric=1"


def _question(row, position, kind):
    snapshot = web.json_value(row.question_snapshot_json, {})
    prompt = snapshot.get("prompt") or {}
    if kind == "prompt" and snapshot.get("mode") not in LISTEN | {"en_to_zh"}:
        return None
    if isinstance(row, VocabularyLearningQuestion):
        if (
            row.book_id != row.flow.book_id
            or row.student_id != row.flow.student_id
            or row.task_id != row.flow.task_id
        ):
            raise Refuse("task_changed", 403)
        groups = web.json_value(row.flow.groups_json, [])
        if (
            not 0 <= row.group_index < len(groups)
            or row.word_id not in groups[row.group_index]["word_ids"]
        ):
            raise Refuse("task_changed", 403)
    expected = web.json_value(row.answer_payload_json, {})
    mode = snapshot.get("mode")
    if mode in {"audio_to_en", "zh_to_en"}:
        reference = expected.get("answer")
        alternatives = tuple(expected.get("accepted_answers") or ())
    else:
        reference = prompt.get("word")
        alternatives = ()
        if not reference and isinstance(row, VocabularyLearningQuestion):
            reference = next(
                (
                    w["word"]
                    for w in groups[row.group_index]["familiarity"]
                    if w["word_id"] == row.word_id
                ),
                None,
            )
        if not reference and row.sense:
            reference = row.sense.lemma
    return Slot(
        kind,
        row.id,
        row.word_id,
        row.book_id,
        _numeric(prompt, row.word_id),
        (*position, row.question_id),
        reference,
        alternatives,
        expected.get("numeric_kind"),
    )


def _current(flow):
    if flow.pending_correction_question_id:
        return VocabularyLearningQuestion.query.filter_by(
            flow_id=flow.id, id=flow.pending_correction_question_id
        ).first()
    return learning._current_question(flow)


def _study(flow):
    position = (flow.queue_token, flow.state_version, flow.phase, flow.phase_index)
    if flow.phase == learning.PHASE_FAMILIARITY:
        group = learning._group_payload(flow)
        viewed = set(web.json_value(flow.viewed_word_ids_json, []))
        for word_id, item in zip(group["word_ids"], group["familiarity"], strict=True):
            if item["word_id"] != word_id:
                return
            yield Slot(
                "study",
                word_id,
                word_id,
                flow.book_id,
                _numeric(item, word_id),
                position,
                item.get("word"),
            )
            if word_id not in viewed:
                break
    current = _current(flow)
    if current and current.flow_id == flow.id:
        yield _question(
            current, position, "correction" if flow.pending_correction_question_id else "prompt"
        )
    saved = learning._last_saved_response(flow)
    if saved:
        row = db.session.get(VocabularyLearningQuestion, saved["learning_question_id"])
        yield _question(row, position, "feedback")


def _next(batch):
    return next(
        (i for i in batch.items if not i.first_attempt_id or review._correction_required(i)), None
    )


def _daily(student, task):
    now = review.utc_naive()
    day = review._review_date_for_origin_task(task, now) if task else local_date(now)
    batch = review._active_session_for_date(student.user.id, day)
    if not batch and day != local_date(now):
        batch = review._active_session_for_date(student.user.id, local_date(now))
    if not batch or (task and batch.origin_task_id != task.id):
        return
    scope.check_session(student, task, dict(session_id=batch.id, session_token=batch.session_token))
    last = (
        VocabularyReviewAttempt.query.filter_by(session_id=batch.id, student_id=student.user.id)
        .order_by(VocabularyReviewAttempt.id.desc())
        .first()
    )
    position = (batch.id, batch.queue_token, last.id if last else None)
    current = _next(batch)
    if current and current.student_id == student.user.id:
        yield _question(current, position, "correction" if current.first_attempt_id else "prompt")
    if last:
        for item in batch.items:
            if (
                item.id == last.item_id
                and item.student_id == student.user.id
                and item.first_attempt_id
            ):
                yield _question(item, position, "feedback")


def _slots(student, task, flow):
    if task and not task_date_access(task).can_write:
        return
    rows = _study(flow) if flow else _daily(student, task)
    yield from filter(None, rows)


def play(student, task, flow, base, path):
    for slot in _slots(student, task, flow):
        if hmac.compare_digest(slot.url(base, student), path):
            clip = slot.read()
            if clip:
                return media.response(clip)
            raise Refuse("audio_unavailable", 404)
    raise Refuse("audio_out_of_scope", 403)


def check_answer(op, flow, batch, body):
    # Never score a new listening answer (including "forgot") if the media
    # disappeared. A saved attempt must still be recoverable without the clip.
    if op == "review/answers":
        row = next((i for i in batch.items if i.id == body["review_item_id"]), None)
        if row and row.first_attempt_id:
            return
        if not row or row.student_id != batch.student_id or row != _next(batch):
            raise Refuse("review_question_changed", 409)
    elif op == "answers":
        row = _current(flow)
        if (
            not row
            or row.id != body["learning_question_id"]
            or flow.pending_correction_question_id
            or body["attempt_id"].strip() in {row.first_attempt_id, row.retry_attempt_id}
        ):
            return
    else:
        return
    if web.json_value(row.question_snapshot_json, {}).get("mode") in LISTEN:
        if not _question(row, (), "prompt").read():
            raise Refuse("audio_unavailable", 409)


def project(data, student, task, base):
    result = scope.project(data)
    study = result.get("flow") or {}
    batch = result.get("review") or {}
    if not (study or batch or result.get("feedback")):
        return result
    flow = web.learning_flow(student.user, task) if task else None
    links = {
        (slot.kind, slot.index): slot.url(base, student) for slot in _slots(student, task, flow)
    }

    def decorate(item, key):
        if not item:
            return
        index = item.get(key)
        for kind in ("prompt", "correction"):
            if (kind, index) in links and item.get("question"):
                item["question"]["prompt"]["audio_tts_url"] = links[kind, index]
        if ("feedback", index) in links and item.get("answer_feedback"):
            item["answer_feedback"]["audio_tts_url"] = links["feedback", index]

    for item in study.get("familiarity", []):
        key = ("study", item["word_id"])
        if key in links:
            item["audio_tts_url"] = links[key]
        elif study.get("phase") == learning.PHASE_FAMILIARITY:
            word_id = item["word_id"]
            item.clear()
            item.update(word_id=word_id, viewed=False)
    decorate(study.get("current_question"), "learning_question_id")
    decorate(study.get("saved_response"), "learning_question_id")
    decorate(result.get("feedback"), "review_item_id" if not flow else "learning_question_id")
    if batch:
        visible = []
        for item in batch.get("items", []):
            decorate(item, "review_item_id")
            visible.append(item)
            if not item["answered"] or item["correction_required"]:
                break
        batch["words"] = batch["items"] = visible
    return result
