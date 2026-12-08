"""Check proposed glosses with the application's own validator, without DB access."""

import json
import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[3]
sys.path.insert(0, str(ROOT))
from services.vocabulary_collocation_glosses import source_hash, validate_items  # noqa: E402

rows = json.loads((REPORT / "rows.json").read_text())
snapshots = {
    row["id"]: row
    for row in json.loads((ROOT / "tmp/collocation-recovery-20261203/source.json").read_text())
}
assert all(source_hash(snapshots[row["word_id"]]["source"]) == row["source_sha256"] for row in rows)
validated = [
    validate_items(row["usage_pattern_after"], row["glosses"])
    for row in rows
    if row["decision"] in ("原文可用，仅补中文", "需修正英文及中文")
]
result = {
    "source_fingerprints_match_local_snapshot": len(rows),
    "proposed_text_passes_application_validator": len(validated),
    "gloss_segments": sum(map(len, validated)),
    "production_revalidated": False,
    "meaning_validation": "Not established by structural checks; see review notes.",
}
(REPORT / "application-validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False))
