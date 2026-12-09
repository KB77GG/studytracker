"""Trusted, immutable Reading Study assignments and answer-free teacher choices.

New assignments snapshot a ready analysis from the database. Makeup reads only
the original Task snapshot, never a client-supplied payload or a newer analysis.
"""

from __future__ import annotations

import hashlib
import json

from models import ReadingPassageAnalysis

KIND = "reading_study"
VERSION = 1


def _encoded(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _digest(value):
    return hashlib.sha256(_encoded(value).encode("utf-8")).hexdigest()


def _sentence_ids(payload):
    if not isinstance(payload, dict):
        raise ValueError("精读解析内容无效")
    sentences = payload.get("sentences")
    if not isinstance(sentences, list) or not sentences or len(sentences) > 1000:
        raise ValueError("精读解析没有有效句子")
    ids = []
    for sentence in sentences:
        if not isinstance(sentence, dict):
            raise ValueError("精读解析句子无效")
        identifier = sentence.get("id")
        if (
            not isinstance(identifier, str)
            or not identifier.strip()
            or len(identifier) > 64
            or not isinstance(sentence.get("sentence"), str)
            or not sentence["sentence"].strip()
        ):
            raise ValueError("精读解析句子标识或原文无效")
        ids.append(identifier)
    if len(ids) != len(set(ids)):
        raise ValueError("精读解析含重复句子标识")
    return ids


def _snapshot(row):
    try:
        payload = json.loads(row.payload_json)
        ids = _sentence_ids(payload)
        if payload.get("passage_id") not in (None, row.passage_id):
            raise ValueError("精读解析文章不匹配")
        result = {
            "version": VERSION,
            "kind": KIND,
            "passage_id": row.passage_id,
            "test_id": row.test_id,
            "source_kind": row.source_kind,
            "passage_title": row.passage_title,
            "sentence_ids": ids,
            "payload": payload,
        }
        result["snapshot_hash"] = _digest(result)
        return result
    except (TypeError, ValueError) as exc:
        raise ValueError("精读解析不可用于布置，请检查文章数据") from exc


def build_snapshot(passage_id):
    """Freeze the current ready passage; the caller cannot provide its contents."""
    identifier = str(passage_id or "").strip()
    if not identifier or len(identifier) > 64:
        raise ValueError("请选择有效的精读文章")
    row = ReadingPassageAnalysis.query.filter_by(passage_id=identifier, status="ready").first()
    if row is None:
        raise ValueError("精读文章尚未发布或已停用，请重新选择")
    return _snapshot(row)


def task_snapshot(task):
    """Validate a server-stored task snapshot without consulting mutable source data."""
    if getattr(task, "grading_mode", None) != KIND:
        raise ValueError("这不是阅读精读任务")
    try:
        snapshot = json.loads(task.question_ids or "{}")
        if not isinstance(snapshot, dict):
            raise ValueError("invalid snapshot")
        stored_hash = snapshot.get("snapshot_hash")
        data = {key: value for key, value in snapshot.items() if key != "snapshot_hash"}
        if (
            snapshot.get("version") != VERSION
            or snapshot.get("kind") != KIND
            or not isinstance(snapshot.get("passage_id"), str)
            or not snapshot["passage_id"]
            or not isinstance(stored_hash, str)
            or stored_hash != _digest(data)
            or snapshot.get("sentence_ids") != _sentence_ids(snapshot.get("payload"))
            or snapshot["payload"].get("passage_id") not in (None, snapshot["passage_id"])
        ):
            raise ValueError("invalid snapshot")
        return snapshot
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("精读任务快照损坏，请联系老师核对") from exc


def prepare_snapshot(snapshot):
    """Convert a trusted build_snapshot/task_snapshot result to the desk adapter shape."""
    passage_id = snapshot["passage_id"]
    return {
        "kind": "daily_generic",
        "title": f"阅读精读 · {snapshot['passage_title']}",
        "fields": {
            "category": "雅思-阅读-精读",
            "grading_mode": KIND,
            "question_ids": _encoded(snapshot),
        },
        "binding": [KIND, passage_id, snapshot],
        "duplicate_payload": {"source": KIND, "passage_id": passage_id},
        "coverage_units": [],
        "content_hash": snapshot["snapshot_hash"],
    }


def catalog():
    """Ready, structurally usable articles; contains titles/counts but no reference answers."""
    choices = []
    rows = ReadingPassageAnalysis.query.filter_by(status="ready").order_by(
        ReadingPassageAnalysis.test_id, ReadingPassageAnalysis.passage_id
    )
    for row in rows:
        try:
            snapshot = _snapshot(row)
        except ValueError:
            continue
        count = len(snapshot["sentence_ids"])
        choices.append(
            {
                "id": row.passage_id,
                "label": f"{row.passage_title} · {count}句",
                "passage_title": row.passage_title,
                "test_id": row.test_id,
                "source_kind": row.source_kind,
                "sentence_count": count,
                "planned_minutes": 30,
                "search_terms": f"{row.test_id} {row.passage_id}",
                "selection": {"form": {"source": KIND, "passage_id": row.passage_id}},
            }
        )
    return choices
