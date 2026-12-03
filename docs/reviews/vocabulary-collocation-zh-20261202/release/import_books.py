"""Import a fixed reviewed journal in short per-book transactions; no app import."""

import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent
if not (SOURCE_ROOT / "scripts").exists():
    SOURCE_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(SOURCE_ROOT))
from scripts.backfill_vocabulary_collocation_glosses import transfer


def digest_existing_fields(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        columns = [
            r[1]
            for r in conn.execute("PRAGMA table_info(dictation_word)")
            if r[1] != "usage_pattern_glosses_json"
        ]
        digest = hashlib.sha256()
        for row in conn.execute("SELECT " + ",".join(columns) + " FROM dictation_word ORDER BY id"):
            digest.update(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
            digest.update(b"\n")
        return digest.hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Output already exists; choose a new report path")
    raw = args.input.read_bytes()
    rows = json.loads(raw)
    assert len({row["id"] for row in rows}) == len(rows)
    groups = collections.defaultdict(list)
    for row in rows:
        groups[row["book_id"]].append(row)
    before = digest_existing_fields(args.database)
    result = {
        "mode": "apply" if args.apply else "dry-run",
        "journal_sha256": hashlib.sha256(raw).hexdigest(),
        "total_words": len(rows),
        "books": {},
        "counts": {"changed": 0, "unchanged": 0, "conflicts": 0, "invalid": 0},
    }
    # The fixed input journal is persisted before this script starts. Each checkpoint
    # makes partial progress inspectable; reruns compare old/after values safely.
    for book, items in sorted(groups.items()):
        report = transfer(args.database, items, apply=args.apply)
        result["books"][str(book)] = report
        for key in result["counts"]:
            result["counts"][key] += len(report[key])
        temp = args.output.with_suffix(".tmp")
        temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        temp.replace(args.output)
    after = digest_existing_fields(args.database)
    result.update(
        {
            "original_fields_before": before,
            "original_fields_after": after,
            "original_fields_unchanged": before == after,
        }
    )
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "books"}, ensure_ascii=False))
    if result["counts"]["conflicts"] or result["counts"]["invalid"] or before != after:
        raise SystemExit(2)
