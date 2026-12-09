#!/usr/bin/env python3
"""Reproduce the Reading Study corpus scoring check without touching data or a DB.

Run from the repository root with the project's Python environment:
    .venv/bin/python docs/reviews/reading-study-practice-20261209/check_corpus.py \
        --output docs/reviews/reading-study-practice-20261209/corpus-verification.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from api.reading_study_glossary import resolve_role  # noqa: E402
from api.reading_study_scoring import SCORING_VERSION, score_sentence  # noqa: E402


def check_corpus() -> dict:
    counts: Counter = Counter()
    failures = []
    source_hash = hashlib.sha256()
    for path in sorted((ROOT / "data" / "reading_study").glob("*.json")):
        source = path.read_bytes()
        data = json.loads(source)
        if not isinstance(data, dict) or "sentences" not in data:
            continue
        source_hash.update(path.name.encode("utf-8") + b"\0" + source + b"\0")
        counts["passages"] += 1
        for sentence in data["sentences"]:
            # Apply the importer's concept mapping in memory only.
            for part in sentence.get("structure", []):
                part["concept"] = resolve_role(part["role"])["concept"]
            blank = score_sentence(sentence, [])
            counts["sentences"] += 1
            counts["trunk_unverifiable"] += not blank["summary"]["trunk_verifiable"]
            counts["no_required"] += blank["summary"]["required"] == 0
            cases = {"blank": blank}
            for case, references in (
                ("required_reference", [item for item in blank["reference"] if item["required"]]),
                ("all_reference", [item for item in blank["reference"] if item["label"]]),
            ):
                marks = [
                    {key: item[key] for key in ("label", "start", "end")} for item in references
                ]
                cases[case] = score_sentence(sentence, marks)
            for case, result in cases.items():
                score = result["summary"]["score"]
                counts[f"{case}_{'null' if score is None else score}"] += 1
                expected = (
                    None if blank["summary"]["required"] == 0 else 0 if case == "blank" else 100
                )
                if score != expected:
                    failures.append(
                        {
                            "passage": path.stem,
                            "sentence": sentence["id"],
                            "case": case,
                            "expected": expected,
                            "actual": score,
                        }
                    )
    return {
        "scoring_version": SCORING_VERSION,
        "corpus_sha256": source_hash.hexdigest(),
        "counts": dict(counts),
        "failures": failures,
        "passed": counts["sentences"] > 0 and not failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Optional JSON evidence file; source data stays read-only"
    )
    args = parser.parse_args()
    result = check_corpus()
    serialized = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
