"""Apply/undo this fixed 315-row review journal without importing the application.

The input is a JSON list. Each row has id, book_id, group, before and after;
both snapshots contain all six FIELDS below, including explicit null values.
Only usage_pattern and its display gloss column may change. All rows are checked under
one transaction before any UPDATE. Reports contain identifiers/codes only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

# Normal repository path, plus the existing release convention of copying this
# script beside a minimal services/ + dictation_answers.py package for SSH use.
SOURCE_ROOT = Path(__file__).resolve().parent
if not (SOURCE_ROOT / "services/vocabulary_collocation_glosses.py").is_file():
    SOURCE_ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(SOURCE_ROOT))
from services.vocabulary_collocation_glosses import (  # noqa: E402
    display_items,
    source_hash,
    validate_items,
)

FIELDS = (
    "word",
    "accepted_answers",
    "translation",
    "core_meaning_zh",
    "usage_pattern",
    "usage_pattern_glosses_json",
)
MUTABLE = FIELDS[-2:]
GROUP_COUNTS = {"unchanged_english": 142, "minimal_english_fix": 173}
ENTRY_KEYS = {"id", "book_id", "group", "before", "after"}


class InvalidJSON(ValueError):
    pass


class TransactionConflict(RuntimeError):
    pass


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidJSON("duplicate_json_key")
        result[key] = value
    return result


def _constant(_value):
    raise InvalidJSON("non_finite_json_number")


def _decode(raw):
    return json.loads(raw, object_pairs_hook=_object, parse_constant=_constant)


def _issue(code, *, index=None, row=None):
    result = {"code": code}
    if index is not None:
        result["index"] = index
    if isinstance(row, dict) and type(row.get("id")) is int:
        result["id"] = row["id"]
    return result


def validate_journal(rows):
    """Reject malformed, duplicate, incomplete or out-of-scope fixed journals."""
    issues = []
    if not isinstance(rows, list):
        return [_issue("journal_not_list")]
    if len(rows) != sum(GROUP_COUNTS.values()):
        issues.append(_issue("wrong_total_count"))
    groups = Counter()
    seen = set()
    for index, row in enumerate(rows):
        code = _validate_entry(row)
        if code:
            issues.append(_issue(code, index=index, row=row))
            continue
        groups[row["group"]] += 1
        if row["id"] in seen:
            issues.append(_issue("duplicate_word_id", index=index, row=row))
        seen.add(row["id"])
    if groups != GROUP_COUNTS:
        issues.append(_issue("wrong_group_counts"))
    return issues


def _validate_entry(row):
    if not isinstance(row, dict) or set(row) != ENTRY_KEYS:
        return "invalid_entry_keys"
    if any(type(row[k]) is not int or row[k] <= 0 for k in ("id", "book_id")):
        return "invalid_identity"
    if not isinstance(row["group"], str) or row["group"] not in GROUP_COUNTS:
        return "invalid_group"
    for side in ("before", "after"):
        snap = row[side]
        if not isinstance(snap, dict) or set(snap) != set(FIELDS):
            return "invalid_snapshot_keys"
        if any(value is not None and not isinstance(value, str) for value in snap.values()):
            return "invalid_snapshot_type"
        if not isinstance(snap["word"], str) or not snap["word"]:
            return "invalid_word"
    before, after = row["before"], row["after"]
    if any(before[k] != after[k] for k in FIELDS if k not in MUTABLE):
        return "protected_field_change"
    same_english = before["usage_pattern"] == after["usage_pattern"]
    if same_english != (row["group"] == "unchanged_english"):
        return "group_english_mismatch"
    try:
        record = _decode(after["usage_pattern_glosses_json"])
        if not isinstance(record, dict) or type(record.get("version")) is not int:
            return "invalid_gloss_record"
        if record["version"] != 1 or record.get("review_status") != "reviewed":
            return "unreviewed_gloss_record"
        if record.get("source_sha256") != source_hash(after):
            return "gloss_source_mismatch"
        clean = validate_items(after["usage_pattern"], record.get("items"))
        if clean != record["items"] or display_items(after) != clean:
            return "invalid_display_items"
    except (TypeError, ValueError, KeyError, AttributeError):
        return "invalid_gloss_record"
    return None


def _snapshot(conn, row):
    # Include the book in selection, so a valid word ID in another book cannot
    # be recognized as either an idempotent row or an update candidate.
    found = conn.execute(
        f"SELECT {', '.join(FIELDS)} FROM dictation_word WHERE id = ? AND book_id = ?",
        (row["id"], row["book_id"]),
    ).fetchone()
    return dict(zip(FIELDS, found, strict=True)) if found is not None else None


def _update(conn, row, before, after):
    where = " AND ".join(f"{key} COLLATE BINARY IS ?" for key in FIELDS)
    values = [after[k] for k in MUTABLE]
    values += [row["id"], row["book_id"]]
    values += [before[k] for k in FIELDS]
    cursor = conn.execute(
        f"UPDATE dictation_word SET {MUTABLE[0]} = ?, {MUTABLE[1]} = ? "
        f"WHERE id = ? AND book_id = ? AND {where}",
        values,
    )
    if cursor.rowcount != 1:
        raise TransactionConflict("compare_and_swap_failed")


def transfer(database, rows, *, apply=False, rollback=False):
    """Return a sanitized report. No row is written unless the full batch passes."""
    report = {
        "mode": ("rollback" if rollback else "apply") if apply else "dry-run",
        "direction": "rollback" if rollback else "forward",
        "status": "blocked",
        "committed": False,
        "total": len(rows) if isinstance(rows, list) else 0,
        "counts": {"changed": 0, "unchanged": 0, "conflicts": 0, "invalid": 0},
        "would_change": 0,
        "issues": [],
    }
    issues = validate_journal(rows)
    if issues:
        report["issues"] = issues
        report["counts"]["invalid"] = len(issues)
        return report
    database = Path(database).resolve()
    if not database.is_file():
        report["issues"] = [_issue("database_missing_or_not_file")]
        report["status"] = "error"
        return report
    conn = None
    pending = []
    expected_key, target_key = ("after", "before") if rollback else ("before", "after")
    try:
        mode = "rw" if apply else "ro"
        conn = sqlite3.connect(
            database.as_uri() + f"?mode={mode}", uri=True, isolation_level=None, timeout=5
        )
        if not apply:
            conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        for row in rows:
            current = _snapshot(conn, row)
            if current == row[target_key]:
                report["counts"]["unchanged"] += 1
            elif current == row[expected_key]:
                pending.append(row)
            else:
                code = (
                    "identity_missing_or_book_mismatch" if current is None else "snapshot_conflict"
                )
                report["issues"].append(_issue(code, row=row))
        report["counts"]["conflicts"] = len(report["issues"])
        report["would_change"] = len(pending)
        if report["issues"]:
            conn.rollback()
            return report
        if not apply:
            conn.rollback()
            report["status"] = "ready"
            return report
        for row in pending:
            _update(conn, row, row[expected_key], row[target_key])
        # Also catches an unexpected trigger changing an already-checked row.
        if any(_snapshot(conn, row) != row[target_key] for row in rows):
            raise TransactionConflict("post_update_verification_failed")
        conn.commit()
        report["counts"]["changed"] = len(pending)
        report["committed"] = True
        report["status"] = "rolled_back" if rollback else "applied"
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        report["status"] = "error"
        # Never include SQLite exception text: a trigger can embed content.
        report["issues"].append(
            _issue(
                "transaction_conflict" if isinstance(exc, TransactionConflict) else "database_error"
            )
        )
        if isinstance(exc, TransactionConflict):
            report["counts"]["conflicts"] += 1
    finally:
        if conn is not None:
            conn.close()
    return report


def _write_report(handle, report):
    handle.seek(0)
    json.dump(report, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
    handle.truncate()
    handle.flush()
    os.fsync(handle.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Write; default is read-only preview")
    parser.add_argument(
        "--rollback", action="store_true", help="Reverse direction; writes require --apply"
    )
    args = parser.parse_args(argv)
    # Reserve a new report BEFORE opening a database. O_EXCL refuses existing
    # files and symlinks, including an accidental output==input/database path.
    try:
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        print(json.dumps({"status": "error", "code": "output_must_be_new_writable_path"}))
        return 2
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        report = {"status": "started", "committed": False, "journal_sha256": None}
        _write_report(handle, report)
        try:
            raw = args.input.read_bytes()
            report["journal_sha256"] = hashlib.sha256(raw).hexdigest()
            rows = _decode(raw)
        except (OSError, TypeError, ValueError):
            report.update(
                status="blocked",
                counts={"changed": 0, "unchanged": 0, "conflicts": 0, "invalid": 1},
                issues=[_issue("invalid_input_json")],
            )
        else:
            _write_report(handle, report)
            report.update(transfer(args.database, rows, apply=args.apply, rollback=args.rollback))
        _write_report(handle, report)
    # No paths, lexical contents, translations or student data on stdout.
    print(json.dumps({key: value for key, value in report.items() if key != "issues"}))
    return 0 if report["status"] in {"ready", "applied", "rolled_back"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
