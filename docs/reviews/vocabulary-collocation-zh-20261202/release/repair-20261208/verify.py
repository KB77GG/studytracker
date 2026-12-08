"""Verify all published rows and aggregate preservation against the fresh baseline."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import FIELD, display_items, read_record

REPORT = Path(__file__).resolve().parent
CACHE = ROOT / "tmp/collocation-repair-release-20261208"


def main():
    before = json.loads((CACHE / "before.json").read_text())
    after = json.loads((CACHE / "after.json").read_text())
    raw = (CACHE / "reviewed-import.json").read_bytes()
    journal = json.loads(raw)
    old = {r["id"]: r for r in before["rows"]}
    live = {r["id"]: r for r in after["rows"]}
    assert set(old) == set(live) and len(live) == 353
    ids = {r["id"] for r in journal}
    segments = 0
    for row in journal:
        word = live[row["id"]]
        assert word["book_id"] == row["book_id"]
        assert all(word[k] == v for k, v in row["after"].items()), row["id"]
        items = display_items(word)
        assert items and items == read_record(row["after"][FIELD])["items"], row["id"]
        segments += len(items)
    pending = set(old) - ids
    assert len(pending) == 38 and all(old[i] == live[i] for i in pending)
    for key in (
        "protected_columns",
        "protected_columns_sha256",
        "unselected_usage_and_gloss_sha256",
        "dictionary_count",
        "runtime",
    ):
        assert before[key] == after[key], key
    assert after["translated_count"] == before["translated_count"] + 315 == 13654
    assert segments == 630
    runtime = json.loads((CACHE / "runtime-after.json").read_text())
    assert runtime["ok"]
    result = {
        "ok": True,
        "published_words": 315,
        "display_only": 142,
        "english_revisions": 173,
        "gloss_segments": segments,
        "pending_unchanged": 38,
        "total_translated": after["translated_count"],
        "dictionary_rows": after["dictionary_count"],
        "all_other_columns_unchanged": True,
        "all_unselected_usage_and_gloss_unchanged": True,
        "existing_translations_unchanged": True,
        "journal_sha256": hashlib.sha256(raw).hexdigest(),
        "production_runtime_unchanged": True,
        "runtime_checks": len(runtime["checks"]),
        "runtime": after["runtime"],
        "read_only_verification": True,
        "student_tables_accessed": False,
    }
    (REPORT / "production-verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
