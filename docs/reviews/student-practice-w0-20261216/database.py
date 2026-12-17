"""Read the fixture's own SQLite file independently. Raw rows never leave memory."""

import json
import sqlite3
from contextlib import closing

TABLES = (
    "task",
    "reading_test_submission",
    "listening_test_submission",
    "practice_submission_attempt",
    "score_record",
    "listening_segment_result",
)


def snapshot(tmp):
    with closing(sqlite3.connect(tmp / "w0.sqlite")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = 1")
        return {
            table: [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
            for table in TABLES
        }


def marker(row):
    labels = {"w0wrong": "final", "w0first": "early", "w0second": "redo"}
    values = [a for a in json.loads(row["answers_json"]).values() if a]
    return labels.get(values[0], "other") if len(values) == 1 else "other"


def detail(after, report, kind, task, total, count):
    (sub,) = [r for r in after[kind + "_test_submission"] if r["task_id"] == task]
    attempts = [a for a in after["practice_submission_attempt"] if a["task_id"] == task]
    (score,) = [
        r for r in after["score_record"] if r["assessment_name"].endswith(f"（任务 #{task}）")
    ]
    components = json.loads(score["component_scores"])
    assert score["student_id"] == 1 and not score["is_deleted"] and kind in components
    assert components["total_questions"] == total and components["raw_score"] == 0
    assert len(attempts) == sub["attempt_count"] == count
    assert sub["answers_json"] == attempts[-1]["answers_json"]
    assert sub["correct_count"] == 0 and sub["total_count"] == total
    assert sub["student_name"] == "合成甲"
    assert (
        after["task"][task - 1]["status"] == "done" and after["task"][task - 1]["student_submitted"]
    )
    questions = ["Q6"] if kind == "reading" else ["Q2"]
    for n, attempt in enumerate(attempts, 1):
        assert attempt["duration_seconds"] > 0
        assert attempt["scope_number"] == 1 and attempt["student_name"] == "合成甲"
        assert attempt["kind"] == kind and attempt["attempt_number"] == n
        assert attempt["total_count"] == total and attempt["correct_count"] == 0
        assert marker(attempt) in {"early", "final", "redo"}
        for viewer in ("teacher", "student"):
            (row,) = [r for r in report[viewer] if r["task"] == task and r["number"] == n]
            assert row["total"] == total and row["correct"] == 0 and row["kind"] == kind
            assert row["value"] == marker(attempt)
            if viewer == "student":
                assert row["matches"] and row["values"] == 1 and row["id"] == attempt["id"]
                assert row["scope"] == 1
            else:
                assert row["status"] == 200 and row["filled"] == questions
    return dict(
        task=task,
        submission=sub["id"],
        score=score["id"],
        profile=score["student_id"],
        scope=attempts[-1]["scope_number"],
        total=total,
        correct=0,
        submissionValue=marker(sub),
        attemptValues=[marker(a) for a in attempts],
        attempts=[a["id"] for a in attempts],
        seconds=[a["duration_seconds"] for a in attempts],
        sameAnswers=(
            attempts[0]["answers_json"] == attempts[-1]["answers_json"] if count > 1 else None
        ),
    )


def verify(before, after, report):
    mode = report["mode"]
    no_write = mode in ("switch", "missing")
    count = 2 if mode == "redo" else 1
    before_counts = {k: len(v) for k, v in before.items()}
    delta = {k: len(after[k]) - v for k, v in before_counts.items()}
    for table in TABLES:
        for old, new in zip(before[table], after[table], strict=False):
            if no_write or table != "task" or old["id"] not in (1, 2):
                assert old == new, (table, old["id"])
    assert list(delta.values()) == ([0] * 6 if no_write else [0, 1, 1, 2 * count, 2, 0]), delta
    rows = (
        []
        if no_write
        else [
            detail(after, report, *item, count)
            for item in (("reading", 1, 13), ("listening", 2, 10))
        ]
    )
    return dict(before=before_counts, delta=delta, controlsUnchanged=True, results=rows)
