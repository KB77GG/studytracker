"""Freeze a reviewed before/after journal only after exact fresh-source comparison."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import FIELD, record, source_hash

REPORT = Path(__file__).resolve().parent
CACHE = ROOT / "tmp/collocation-repair-release-20261208"
REVIEW = ROOT / "docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/final-review.json"


def main():
    output = CACHE / "reviewed-import.json"
    if output.exists():
        raise SystemExit("Frozen journal exists; refusing replacement")
    reviewed = json.loads(REVIEW.read_text())["rows"]
    snapshot = json.loads((CACHE / "before.json").read_text())
    live = {r["id"]: r for r in snapshot["rows"]}
    journal = []
    for row in reviewed:
        current = live[row["word_id"]]
        assert current["book_id"] == row["book_id"], row["word_id"]
        assert all(current[k] == v for k, v in row["source_fields"].items()), row["word_id"]
        assert source_hash(current) == row["source_sha256"], row["word_id"]
        assert current[FIELD] is None, row["word_id"]
        if row["processing_group"] == "pending_confirmation":
            continue
        before = {**row["source_fields"], FIELD: current[FIELD]}
        after = {**before, "usage_pattern": row["usage_pattern_after"]}
        after[FIELD] = record(
            after, row["glosses"], reviewed=True, origin="codex-review-repair-20261208"
        )
        assert source_hash(after) == row["proposed_source_sha256"]
        journal.append(
            {
                "id": row["word_id"],
                "book_id": row["book_id"],
                "group": row["change_kind"],
                "before": before,
                "after": after,
            }
        )
    assert len(journal) == 315
    raw = (json.dumps(journal, ensure_ascii=False, indent=2) + "\n").encode()
    output.write_bytes(raw)
    output.chmod(0o600)
    result = {
        "fresh_sources_matched": len(reviewed),
        "journal_rows": len(journal),
        "unchanged_english": sum(x["group"] == "unchanged_english" for x in journal),
        "minimal_english_fix": sum(x["group"] == "minimal_english_fix" for x in journal),
        "books": len({x["book_id"] for x in journal}),
        "pending_untouched": 38,
        "review_sha256": hashlib.sha256(REVIEW.read_bytes()).hexdigest(),
        "journal_sha256": hashlib.sha256(raw).hexdigest(),
        "production_baseline": snapshot["runtime"],
    }
    (REPORT / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
