"""Verify two reviews and explicit Codex decisions, then freeze an additive journal."""

import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import record, source_hash, validate_items


def main():
    report = Path(__file__).resolve().parent
    cache = ROOT / "tmp/collocation-recovery-20261203"
    sources = json.loads((cache / "source.json").read_text())
    jobs = json.loads((cache / "jobs.json").read_text())
    decisions = json.loads((report / "agent-decisions.json").read_text())
    excluded = {r["id"]: r["reason"] for r in decisions["excluded"]}
    corrections = {r["en"]: r["zh"] for r in decisions["corrections"]}
    audits = {}
    usage = collections.Counter()
    for job in jobs:
        data = json.loads((cache / "batches" / (job["batch"] + ".json")).read_text())
        assert not data.get("error") and data["ids"] == [r["id"] for r in job["sources"]]
        finals = {r["id"]: r for r in data["final"]}
        assert len(finals) == len(data["final"]) == len(job["sources"])
        assert set(finals) == set(data["ids"])
        first = {r["id"]: r for r in data["first"]["items"]}
        second = {r["id"]: r for r in data["second"]["items"]}
        for phase in ("first", "second"):
            usage.update(
                {k: v for k, v in data[phase].get("usage", {}).items() if isinstance(v, int)}
            )
        for row in job["sources"]:
            final = finals[row["id"]]
            if final["status"] == "approved":
                assert first[row["id"]]["status"] == second[row["id"]]["status"] == "approved"
            audits[source_hash(row)] = final
    candidates = {r["id"] for r in audits.values() if r["status"] == "approved"}
    assert set(decisions["inspected_candidate_ids"]) == candidates
    assert set(excluded) <= candidates
    imported, remaining, corrected = [], [], []
    for row in sources:
        assert row["source_sha256"] == source_hash(row["source"]) and row["before"] is None
        audit = audits[row["source_sha256"]]
        if audit["status"] != "approved" or audit["id"] in excluded:
            remaining.append(
                dict(
                    id=row["id"],
                    book_id=row["book_id"],
                    word=row["source"]["word"],
                    usage_pattern=row["source"]["usage_pattern"],
                    source_sha256=row["source_sha256"],
                    status="source_issue" if audit["id"] in excluded else audit["status"],
                    reason=excluded.get(audit["id"], audit["reason"]),
                )
            )
            continue
        pairs = validate_items(row["source"]["usage_pattern"], audit["pairs"])
        modified = False
        for pair in pairs:
            if pair["en"] in corrections and pair["zh"] != corrections[pair["en"]]:
                pair["zh"] = corrections[pair["en"]]
                modified = True
        if modified:
            corrected.append(row["id"])
        imported.append(
            dict(
                row,
                after=record(
                    row["source"],
                    pairs,
                    reviewed=True,
                    origin="qwen3.6-plus-two-reviews:codex-inspected-recovery-20261203"
                    + (":codex-corrected" if modified else ""),
                ),
            )
        )
    journal = cache / "reviewed-import.json"
    if journal.exists():
        raise SystemExit("Journal already exists; cannot overwrite rollback history")
    journal.write_text(json.dumps(imported, ensure_ascii=False, indent=2) + "\n")
    (report / "remaining-exceptions.json").write_text(
        json.dumps(remaining, ensure_ascii=False, indent=2) + "\n"
    )
    summary = {
        "previous_untranslated": len(sources),
        "batches": len(jobs),
        "new_translations": len(imported),
        "remaining": len(remaining),
        "previous_live_translations": 12593,
        "cumulative_live_after_import": 12593 + len(imported),
        "existing_chinese_note_retained": 2487,
        "books_new": len({r["book_id"] for r in imported}),
        "model_approved_unique_candidates": len(candidates),
        "agent_excluded_unique": len(excluded),
        "agent_corrected_word_ids": corrected,
        "model_usage": dict(usage),
        "journal_sha256": hashlib.sha256(journal.read_bytes()).hexdigest(),
        "semantic_review": "two independent model calls and Codex read-through of every accepted candidate; no teacher review",
        "human_teacher_review": False,
    }
    (report / "coverage.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
