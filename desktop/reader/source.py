"""Read only the source columns needed for the approved edition and assignment."""

import hashlib
import json
import re
import sqlite3
from types import SimpleNamespace

from api.reading_study_glossary import resolve_role
from services.reading_study_task_resources import _snapshot, task_snapshot


class Unavailable(Exception):
    """No part of a failed read should reach the learner."""


def require(condition):
    if not condition:
        raise Unavailable


def unique_fields(raw):
    # Legacy snapshot decoders accept repeated object keys (last wins).
    # SQLite's excerpt projection uses the first. Reject ambiguous source
    # documents, including nested or escaped duplicate keys, before either.
    def checked(pairs):
        fields = dict(pairs)
        require(len(fields) == len(pairs))
        return fields

    require(isinstance(raw, str))
    json.loads(raw, object_pairs_hook=checked)


def text(value, limit=4096):
    require(isinstance(value, str) and value.strip() and len(value) <= limit)
    value.encode("utf-8")
    return value


def content_hash(payload):
    paragraphs = {}
    for row in payload["sentences"]:
        label = text(row["paragraph_label"], 64)
        paragraphs.setdefault(label, []).extend(text(row["sentence"]).split())
    joined = "\n".join(k + "\t" + " ".join(v) for k, v in sorted(paragraphs.items()))
    return hashlib.sha256(joined.encode()).hexdigest()


def structure(part, sentence, language):
    role = text(part["role"], 96)
    require(re.fullmatch("[a-z][a-z0-9_]*", role))
    require(type(part["level"]) is int and part["level"] >= 0)
    require(text(part["text"]) in sentence)
    mapped = resolve_role(role)
    require(part["concept"] == mapped["concept"] != "unknown")
    for lang in ("zh", "en"):
        require(text(part["label_" + lang], 128) == mapped[lang])
    return {"text": part["text"], "role": role, "label": mapped[language]}


def sentence_view(row, index, language, companion):
    identifier = text(row["id"], 64)
    require(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*", identifier))
    require(type(row["sentence_index"]) is int and row["sentence_index"] == index)
    sentence = text(row["sentence"])
    require(isinstance(row["structure"], list) and 1 <= len(row["structure"]) <= 128)
    parts = [structure(part, sentence, language) for part in row["structure"]]
    points = row["difficult_points"]
    require(isinstance(points, list) and 2 <= len(points) <= 4)
    points = [text(p) for p in points]
    if language == "en":
        points = companion.get("notes", {}).get(identifier, [])
        require(isinstance(points, list))
        points = [text(p) for p in points]
    phrases = row["expressions"]
    require(isinstance(phrases, list) and len(phrases) <= 4)
    expressions = []
    for phrase in phrases:
        span = text(phrase["text"])
        meaning = text(phrase["meaning_zh"])
        if language == "en":
            meaning = companion.get("meanings", {}).get(span)
            if meaning is not None:
                text(meaning)
        expressions.append({"text": span, "meaning": meaning})
    return {
        "id": identifier,
        "sentence": sentence,
        "translation": text(row["translation"]),
        "structure": parts,
        "points": points,
        "expressions": expressions,
    }


def project(snapshot, grant, language, notes):
    payload = snapshot["payload"]
    require(type(snapshot["version"]) is int and snapshot["version"] == 1)
    require(snapshot["snapshot_hash"] == grant.version)
    require(snapshot["passage_id"] == grant.passage)
    require(snapshot["source_kind"] in {"reading_test", "reading_jijing"})
    for key in ("passage_id", "test_id", "source_kind", "passage_title"):
        require(text(snapshot[key], 255) == payload[key])
    require(type(payload["schema_version"]) is int and payload["schema_version"] == 1)
    require(payload["generation_standard"] == "reading_study_v1")
    text(payload["difficulty"], 16)
    companion = notes if notes.get("snapshot_hash") == grant.version else {}
    rows = [
        sentence_view(row, i, language, companion) for i, row in enumerate(payload["sentences"], 1)
    ]
    return {"title": snapshot["passage_title"], "sentences": rows}


class Source:
    """The caller supplies a query-only connection. Never open a site DB or a URL."""

    def __init__(self, db, notes):
        require(db.execute("PRAGMA query_only").fetchone()[0] == 1)
        self.db = db
        self.notes = notes

    def _one(self, sql, key):
        rows = self.db.execute(sql, (key,)).fetchmany(2)
        require(len(rows) == 1)
        return SimpleNamespace(**rows[0])

    def _current(self, passage):
        row = self._one(
            """SELECT passage_id, test_id, source_kind, passage_title, payload_json,
                schema_version, generation_standard, difficulty, sentence_count, content_hash, status
                FROM reading_passage_analysis WHERE passage_id = ?""",
            passage,
        )
        require(row.status == "ready")
        unique_fields(row.payload_json)
        current = _snapshot(row)
        payload = current["payload"]
        for field in ("schema_version", "generation_standard", "difficulty"):
            require(getattr(row, field) == payload[field])
        require(row.sentence_count == len(current["sentence_ids"]))
        require(row.content_hash == content_hash(payload))
        return current

    def _assigned(self, grant, now):
        task = self._one(
            """SELECT id, owner, status, cancelled_at, grading_mode, question_ids, expires
                FROM task WHERE id = ?""",
            grant.task,
        )
        require(task.owner == grant.account and task.id == grant.task)
        require(task.status in {"pending", "progress"} and task.cancelled_at is None)
        require(type(task.expires) is int and task.expires > now)
        unique_fields(task.question_ids)
        return task_snapshot(task)

    def read(self, grant, now, current_version):
        try:
            current = self._current(grant.passage)
            require(current["snapshot_hash"] == current_version)
            # Readiness / withdrawal is live. A valid replacement never rebinds homework.
            bound = self._assigned(grant, now) if grant.task else current
            notes = self.notes.get(grant.version, self.notes)
            return project(bound, grant, grant.language, notes)
        except (
            TypeError,
            KeyError,
            AttributeError,
            ValueError,
            RecursionError,
            sqlite3.Error,
        ) as exc:
            raise Unavailable from exc
