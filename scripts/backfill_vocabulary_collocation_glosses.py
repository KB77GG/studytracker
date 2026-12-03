"""Export, translate, review and conditionally import display translations.

No student tables or application imports. Production writes require separate
authorization. Exported source/before/after values are the rollback journal.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.vocabulary_collocation_glosses import (  # noqa: E402
    FIELD,
    display_items,
    encode,
    read_record,
    record,
    source_hash,
    validate_items,
)

SOURCE_COLUMNS = ("word", "accepted_answers", "translation", "core_meaning_zh", "usage_pattern")


@contextmanager
def connect(database, *, write=False):
    path = Path(database).resolve(strict=True)
    conn = sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def save(path, rows):
    """Atomic local checkpoint; caller chooses a vocabulary-only artifact path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def export_rows(database, *, book_id=None):
    with connect(database) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(dictation_word)")}
        field = f"w.{FIELD}" if FIELD in columns else f"NULL AS {FIELD}"
        sql = f"SELECT w.id,w.book_id,{','.join('w.'+c for c in SOURCE_COLUMNS)},{field} FROM dictation_word w JOIN dictation_book b ON b.id=w.book_id WHERE b.is_deleted=0 AND trim(coalesce(w.usage_pattern,''))<>''"
        rows = conn.execute(
            sql + (" AND w.book_id=?" if book_id else "") + " ORDER BY w.id",
            (book_id,) if book_id else (),
        ).fetchall()
    result = []
    for row in rows:
        value = dict(row)
        if display_items(value):
            continue
        result.append(
            {
                "id": value["id"],
                "book_id": value["book_id"],
                "source": {c: value[c] for c in SOURCE_COLUMNS},
                "source_sha256": source_hash(value),
                "before": value[FIELD],
                "after": None,
            }
        )
    return result


def validate_row(row, *, reviewed=True):
    if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0:
        raise ValueError("invalid_word_id")
    if "before" not in row or (row["before"] is not None and not isinstance(row["before"], str)):
        raise ValueError("invalid_before_value")
    if not isinstance(row.get("after"), str):
        raise ValueError("missing_translation_record")
    if row.get("source_sha256") != source_hash(row["source"]):
        raise ValueError("source_hash_mismatch")
    data = read_record(row.get("after"))
    if data.get("source_sha256") != row["source_sha256"]:
        raise ValueError("translation_source_mismatch")
    if reviewed and data.get("review_status") != "reviewed":
        raise ValueError("translation_not_reviewed")
    return validate_items(row["source"]["usage_pattern"], data.get("items"))


def transfer(database, rows, *, apply=False, rollback=False):
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("duplicate_word_id")
    report = {
        "mode": "apply" if apply else "dry-run",
        "rollback": rollback,
        "changed": [],
        "unchanged": [],
        "conflicts": [],
        "invalid": [],
    }
    with connect(database, write=apply) as conn:
        if apply:
            conn.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(dictation_word)")}
        if FIELD not in columns:
            raise ValueError("run_schema_migration_first")
        for row in rows:
            try:
                validate_row(row)
            except (ValueError, TypeError, KeyError) as error:
                report["invalid"].append({"id": row.get("id"), "reason": str(error)})
                continue
            current = conn.execute(
                f"SELECT id,{','.join(SOURCE_COLUMNS)},{FIELD} FROM dictation_word WHERE id=?",
                (row["id"],),
            ).fetchone()
            if not current or source_hash(dict(current)) != row["source_sha256"]:
                report["conflicts"].append(row["id"])
                continue
            before, after = (
                (row["after"], row["before"]) if rollback else (row["before"], row["after"])
            )
            if current[FIELD] == after:
                report["unchanged"].append(row["id"])
                continue
            if current[FIELD] != before:
                report["conflicts"].append(row["id"])
                continue
            if apply:
                conn.execute(
                    f"UPDATE dictation_word SET {FIELD}=? WHERE id=? AND {FIELD} IS ?",
                    (after, row["id"], before),
                )
            report["changed"].append(row["id"])
    return report


def generate(rows, output, *, batch_size=10):
    from api.qwen import generate_collocation_glosses

    if not 1 <= batch_size <= 20:
        raise ValueError("batch_size_must_be_1_to_20")
    if output.exists():
        previous = json.loads(output.read_text())

        def identity(values):
            return [(r["id"], r["source_sha256"], r["before"]) for r in values]

        if identity(previous) != identity(rows):
            raise ValueError("checkpoint_source_mismatch")
        rows = previous
    cached, pending = {}, {}
    for row in rows:
        if row.get("after"):
            validate_row(row, reviewed=False)
            cached[row["source_sha256"]] = row["after"]
        else:
            pending.setdefault(row["source_sha256"], []).append(row)
    # Reuse only translations of exactly the same word, meaning AND pattern.
    for key in list(pending):
        if key in cached:
            for row in pending.pop(key):
                data = read_record(cached[key])
                row["after"] = record(row["source"], data["items"], origin="qwen-cache")
    groups = list(pending.values())
    for offset in range(0, len(groups), batch_size):
        batch = groups[offset : offset + batch_size]
        supplied = [{"id": group[0]["id"], **group[0]["source"]} for group in batch]
        try:
            results = {item["id"]: item for item in generate_collocation_glosses(supplied)}
            for group in batch:
                candidate = results[group[0]["id"]]["usage_pattern_glosses"]
                for row in group:
                    row["after"] = record(row["source"], candidate, origin="qwen")
                    row.pop("error", None)
        except (RuntimeError, ValueError, KeyError):
            for group in batch:
                for row in group:
                    row["error"] = "translation_failed_or_needs_manual_review"
        save(output, rows)
    save(output, rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export", "generate", "review", "import", "rollback"])
    parser.add_argument("--database", type=Path)
    parser.add_argument("--book-id", type=int)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument(
        "--env-file", type=Path, help="Optional local Qwen configuration; never copied to artifacts"
    )
    parser.add_argument("--ids", help="Explicit IDs whose translations you have checked")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.command in {"export", "import", "rollback"} and not args.database:
        parser.error("--database is required")
    if args.command != "export" and not args.input:
        parser.error("--input is required")
    if args.input and args.input.resolve() == args.output.resolve():
        parser.error("--output must differ from --input (preserve the source journal)")
    if args.output.exists() and args.command != "generate":
        parser.error("--output already exists; choose a new artifact path")
    rows = json.loads(args.input.read_text()) if args.input else []
    if args.command == "export":
        result = export_rows(args.database, book_id=args.book_id)
    elif args.command == "generate":
        if args.env_file:
            from config import _load_env_file

            _load_env_file(str(args.env_file.resolve(strict=True)))
        result = generate(rows, args.output, batch_size=args.batch_size)
    elif args.command == "review":
        if not args.ids:
            parser.error("--ids must name translations you have reviewed")
        ids = {int(value) for value in args.ids.split(",")}
        if not ids <= {row["id"] for row in rows}:
            parser.error("unknown review IDs")
        for row in rows:
            if row["id"] in ids:
                items = validate_row(row, reviewed=False)
                row["after"] = record(
                    row["source"], items, reviewed=True, origin="reviewed-candidate"
                )
        result = rows
    else:
        # Preserve the exact candidate journal before any write; report is supplementary.
        result = transfer(
            args.database, rows, apply=args.apply, rollback=args.command == "rollback"
        )
    save(args.output, result)
    print(
        encode(
            {"output": str(args.output), "rows": len(result)}
            if isinstance(result, list)
            else result
        )
    )


if __name__ == "__main__":
    main()
