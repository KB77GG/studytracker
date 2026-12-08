"""Prepare the 353 unresolved dictionary rows, without querying production."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import source, source_hash  # noqa: E402

REPORT = Path(__file__).resolve().parent
CACHE = ROOT / "tmp/collocation-recovery-20261203"
WORK = ROOT / "tmp/claude-review-353-20261203"
RECOVERY = REPORT.parent / "release/recovery-20261203"


def read(path):
    return json.loads(path.read_text())


def main():
    remaining = read(RECOVERY / "remaining-exceptions.json")
    snapshots = {row["id"]: row for row in read(CACHE / "source.json")}
    excluded = {row["id"] for row in read(RECOVERY / "agent-decisions.json")["excluded"]}
    candidates = {}
    for path in sorted((CACHE / "batches").glob("*.json")):
        for row in read(path)["final"]:
            candidates[snapshots[row["id"]]["source_sha256"]] = row.get("pairs", [])
    assert len(remaining) == len({row["id"] for row in remaining}) == 353
    rows = []
    for row in remaining:
        raw = snapshots[row["id"]]["source"]
        effective = source(raw)
        assert source_hash(raw) == row["source_sha256"]
        assert raw["usage_pattern"] == row["usage_pattern"]
        assert snapshots[row["id"]]["book_id"] == row["book_id"]
        rows.append({
            "word_id": row["id"], "book_id": row["book_id"],
            "word_display": effective["word"], "meaning_current": effective["meaning"],
            "usage_pattern_original": raw["usage_pattern"],
            "prior_concern_unverified": row["reason"],
            "prior_status": row["status"],
            "concern_origin": "Codex复核待定" if row["id"] in excluded else "Qwen复核待定",
            "word_raw": raw["word"], "translation_raw": raw["translation"],
            "core_meaning_zh_raw": raw["core_meaning_zh"],
            "accepted_answers_raw": raw["accepted_answers"],
            "previous_candidate_unadopted": candidates.get(row["source_sha256"], []),
            "source_sha256": row["source_sha256"],
        })
    stats = {
        "snapshot_date": "2026-12-03", "rows": len(rows),
        "books": len({row["book_id"] for row in rows}),
        "distinct_sources": len({row["source_sha256"] for row in rows}),
        "prior_statuses_unverified": dict(Counter(row["prior_status"] for row in rows)),
        "normalized_word_differs_from_raw": sum(row["word_display"] != row["word_raw"] for row in rows),
        "source_fingerprints_verified": len(rows),
        "source_files": {
            str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (RECOVERY / "remaining-exceptions.json", CACHE / "source.json", RECOVERY / "agent-decisions.json")
        },
        "production_read_or_write": False,
    }
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "build-data.json").write_text(json.dumps({"stats": stats, "rows": rows}, ensure_ascii=False, indent=2) + "\n")
    (REPORT / "source-validation.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
