"""Audit checkpoints and prepare a reviewed journal without writing any database."""

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from services.vocabulary_collocation_glosses import record, source_hash, validate_items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve-model-reviewed", action="store_true")
    args = parser.parse_args()
    directory = ROOT / "tmp/collocation-release-20261203"
    report_dir = Path(__file__).resolve().parent
    sources = json.loads((directory / "source.json").read_text())
    unique = {}
    for row in sources:
        assert row["source_sha256"] == source_hash(row["source"])
        unique.setdefault(row["source_sha256"], row)
    ordered = list(unique.values())
    reviews, completed = {}, 0
    for i in range(0, len(ordered), 20):
        group = ordered[i : i + 20]
        path = directory / "batches" / f"{i//20:04d}.json"
        if not path.exists():
            continue
        batch = json.loads(path.read_text())
        digest = hashlib.sha256(json.dumps(group, sort_keys=True).encode()).hexdigest()
        assert batch["source_digest"] == digest
        if not batch.get("review"):
            continue
        by_id = {row["id"]: row for row in batch["review"]}
        assert len(by_id) == len(batch["review"]) and set(by_id) == {r["id"] for r in group}
        for row in group:
            reviews[row["source_sha256"]] = by_id[row["id"]]
        completed += 1
    total_batches = (len(ordered) + 19) // 20
    if args.approve_model_reviewed and completed != total_batches:
        raise SystemExit("Some batches are incomplete; no approval journal created")
    manual = {
        r["id"]: r
        for r in json.loads((report_dir.parent / "reserve-reviewed-sample.json").read_text())
    }
    override_path = directory / "english-recheck.json"
    overrides = json.loads(override_path.read_text()) if override_path.exists() else []
    for override in overrides:
        assert override["source_sha256"] in unique
        reviews[override["source_sha256"]] = override["review"]
    approved, exceptions, retained = [], [], []
    corrections = {
        r["en"]: r["zh"]
        for r in json.loads((report_dir / "agent-corrections.json").read_text())["phrases"]
    }
    correction_counts = collections.Counter()
    corrected_word_ids = set()
    books = collections.defaultdict(collections.Counter)
    by_book_sample = {}
    for row in sources:
        book = books[row["book_id"]]
        book["total"] += 1
        original = row["source"]["usage_pattern"]
        if re.search(r"[\u3400-\u9fff]", original):
            book["existing_chinese_note_retained"] += 1
            retained.append(row["id"])
            continue
        review = reviews.get(row["source_sha256"])
        if row["id"] in manual:
            assert row["source_sha256"] == manual[row["id"]]["source_sha256"]
            ready = manual[row["id"]]
        elif review and review["status"] == "approved":
            pairs = validate_items(original, review["usage_pattern_glosses"])
            for pair in pairs:
                if pair["en"] in corrections and pair["zh"] != corrections[pair["en"]]:
                    pair["zh"] = corrections[pair["en"]]
                    correction_counts[pair["en"]] += 1
                    corrected_word_ids.add(row["id"])
            ready = dict(
                row,
                after=record(
                    row["source"],
                    pairs,
                    reviewed=True,
                    origin=review.get("origin")
                    or "qwen3.6-plus-semantic-review:codex-release-20261203",
                ),
            )
        else:
            book["needs_review"] += 1
            exceptions.append(
                {
                    "id": row["id"],
                    "book_id": row["book_id"],
                    "word": row["source"]["word"],
                    "usage_pattern": original,
                    "status": review["status"] if review else "pending",
                    "reason": review.get("reason", "") if review else "batch_pending",
                    "source_sha256": row["source_sha256"],
                }
            )
            continue
        approved.append(ready)
        book["translated"] += 1
        by_book_sample.setdefault(
            row["book_id"],
            {
                "id": row["id"],
                "book_id": row["book_id"],
                "word": row["source"]["word"],
                "meaning": row["source"]["core_meaning_zh"] or row["source"]["translation"],
                "pairs": json.loads(ready["after"])["items"],
            },
        )
    report = {
        "total_words": len(sources),
        "unique_sources": len(ordered),
        "completed_batches": completed,
        "total_batches": total_batches,
        "translated_candidates": len(approved),
        "existing_chinese_note_retained": len(retained),
        "needs_review": len(exceptions),
        "model": "qwen3.6-plus",
        "human_teacher_review": False,
        "agent_direct_review_words": sum(
            json.loads(r["after"])["origin"].startswith("codex-direct-review") for r in approved
        ),
        "agent_phrase_corrections": dict(correction_counts),
        "agent_corrected_word_ids": sorted(corrected_word_ids),
        "semantic_review": "model semantic review plus Codex samples/corrections; 40 direct Codex reviews after provider arrearage; exceptions excluded",
        "books": {str(key): dict(value) for key, value in sorted(books.items())},
    }
    suffix = "" if args.approve_model_reviewed else "-preview"
    (report_dir / ("coverage" + suffix + ".json")).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    (directory / "exceptions.json").write_text(
        json.dumps(exceptions, ensure_ascii=False, indent=2) + "\n"
    )
    (directory / "book-samples.json").write_text(
        json.dumps(list(by_book_sample.values()), ensure_ascii=False, indent=2) + "\n"
    )
    if args.approve_model_reviewed:
        journal = directory / "reviewed-import.json"
        if journal.exists():
            raise SystemExit(
                "Approval journal already exists; never overwrite before/after history"
            )
        journal.write_text(json.dumps(approved, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "books"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
