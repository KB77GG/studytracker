"""Combine explicit per-row reviews into a validated, traceable local package."""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[3]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import source_hash, validate_items  # noqa: E402

DECISIONS = ("原文可用，仅补中文", "需修正英文及中文", "建议移除补充", "仍无法判断")
RESULT_KEYS = ("word_id", "decision", "usage_pattern_after", "glosses", "confidence", "rationale", "references", "change_kind")
OUTPUT = ROOT / "outputs/01a2372f-57bb-7a72-9972-346d75d0f874/repair-20261208"


def read(path):
    return json.loads(path.read_text())


def main():
    original = read(REPORT.parent / "claude-result-20261204/rows.json")
    snapshots = {r["id"]: r for r in read(ROOT / "tmp/collocation-recovery-20261203/source.json")}
    reviewed = []
    inputs = {}
    for filename in ("review-kept.json", "review-edits-a.json", "review-edits-b.json"):
        file = REPORT / filename
        part = read(file)
        if isinstance(part, dict):
            part = part["rows"]
        reviewed.extend(part)
        inputs[filename] = hashlib.sha256(file.read_bytes()).hexdigest()
    assert len(reviewed) == len({r["word_id"] for r in reviewed}) == 353
    decisions = {r["word_id"]: r for r in reviewed}
    assert decisions.keys() == {r["word_id"] for r in original}
    corrections = read(REPORT / "consolidation.json") if (REPORT / "consolidation.json").exists() else []
    for correction in corrections:
        assert correction["word_id"] in decisions
        decisions[correction["word_id"]].update({k: v for k, v in correction.items() if k != "word_id"})
    rows, groups, duplicate_sources = [], defaultdict(list), defaultdict(list)
    for prior in original:
        r = decisions[prior["word_id"]]
        assert set(r) == set(RESULT_KEYS), (r["word_id"], set(r) - set(RESULT_KEYS))
        assert r["decision"] in DECISIONS
        assert r["confidence"] in ("高", "中", "低")
        assert r["rationale"].strip()
        assert all(u.startswith("https://") for u in r["references"])
        raw = snapshots[prior["word_id"]]["source"]
        assert source_hash(raw) == prior["source_sha256"]
        if r["decision"] in DECISIONS[:2]:
            validate_items(r["usage_pattern_after"], r["glosses"])
            english_changed = r["usage_pattern_after"] != prior["usage_pattern_original"]
            assert english_changed == (r["decision"] == DECISIONS[1]), r["word_id"]
            assert r["change_kind"] in ("minimal_english_fix", "editorial_replacement") if english_changed else r["change_kind"] == "unchanged_english"
            group = "english_revision" if english_changed else "display_only"
            proposed = {**raw, "usage_pattern": r["usage_pattern_after"]}
            after_hash = source_hash(proposed)
        else:
            assert r["usage_pattern_after"] is None and r["glosses"] == []
            assert r["change_kind"] == ("pending_source" if r["decision"] == DECISIONS[3] else "remove_proposal")
            group, after_hash = "pending_confirmation", None
        changed = any(r[key] != prior[key] for key in ("decision", "usage_pattern_after", "glosses"))
        row = {
            "word_id": prior["word_id"], "book_id": prior["book_id"], "excel_row": prior["excel_row"],
            "word": prior["word"], "meaning": prior["meaning"],
            "usage_pattern_original": prior["usage_pattern_original"], "source_sha256": prior["source_sha256"],
            "source_fields": raw,
            **{key: r[key] for key in RESULT_KEYS}, "proposed_source_sha256": after_hash,
            "processing_group": group, "changed_from_claude": changed,
            "claude_before": {key: prior[key] for key in ("decision", "usage_pattern_after", "glosses", "rationale", "confidence")},
        }
        rows.append(row)
        groups[group].append(row)
        duplicate_sources[row["source_sha256"]].append(row)
    duplicate_checks = []
    for group in duplicate_sources.values():
        if len(group) > 1:
            signatures = {json.dumps([r["decision"], r["usage_pattern_after"], r["glosses"]], ensure_ascii=False) for r in group}
            assert len(signatures) == 1, [r["word_id"] for r in group]
            duplicate_checks.append([r["word_id"] for r in group])
    summary = {
        "review_date": "2026-12-08", "rows": len(rows),
        "decisions": dict(Counter(r["decision"] for r in rows)),
        "confidence": {d: dict(Counter(r["confidence"] for r in rows if r["decision"] == d)) for d in DECISIONS},
        "groups": {k: len(v) for k, v in groups.items()},
        "change_kinds": dict(Counter(r["change_kind"] for r in rows)),
        "changed_content_rows": sum(r["changed_from_claude"] for r in rows),
        "decision_changes": sum(r["decision"] != r["claude_before"]["decision"] for r in rows),
        "gloss_segments": sum(len(r["glosses"]) for r in rows),
        "duplicate_sources_consistent": duplicate_checks,
        "input_sha256": inputs,
        "production_read_or_write": False,
        "schema_note": "This is a review package, not an executable database import journal.",
    }
    pack = {"summary": summary, "rows": rows}
    (REPORT / "final-review.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n")
    (REPORT / "validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "搭配中文_353条_回修完成.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n")
    headers = ["word_id", "book_id", "word", "meaning", "usage_pattern_original", "source_sha256", "decision", "usage_pattern_after", "glosses", "confidence", "rationale", "references", "change_kind", "processing_group", "changed_from_claude", "proposed_source_sha256"]
    with (OUTPUT / "搭配中文_353条_回修完成.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            value = {k: row[k] for k in headers}
            for key in ("glosses", "references"):
                value[key] = json.dumps(value[key], ensure_ascii=False)
            assert not any(isinstance(v, str) and v.startswith(("=", "+", "@", "\t", "\r")) for v in value.values())
            writer.writerow(value)
    for group, data in groups.items():
        (REPORT / f"{group}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
