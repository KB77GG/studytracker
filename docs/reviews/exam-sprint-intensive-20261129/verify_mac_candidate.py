#!/usr/bin/env python3
"""Read-only: compare the Mac runtime's intensive candidate with the cloud build.

The builder is deterministic; identical practice JSON, audio and source exams
give identical document SHAs. A differing SHA is reported with which binding
(question, audio or transcript) differs. No network, no writes.

  /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B \
    docs/reviews/exam-sprint-intensive-20261129/verify_mac_candidate.py \
    --state-dir "/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint/instance/exam_sprint"
"""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--expected", type=Path, default=HERE / "expected-documents.json")
    args = parser.parse_args(argv)
    expected = json.loads(args.expected.read_text())
    candidate = json.loads((args.state_dir / "intensive" / "candidate.json").read_text())["items"]
    build = json.loads((args.state_dir / "intensive" / "build-state.json").read_text())
    report = {
        "identical": [],
        "different": {},
        "missing": [],
        "build_failed": build.get("failed", {}),
    }
    for target, want in sorted(expected.items()):
        got = candidate.get(target)
        if got is None:
            report["missing"].append(target)
        elif got["document_sha256"] == want["document_sha256"]:
            report["identical"].append(target)
        else:
            report["different"][target] = [
                key
                for key in ("target_sha256", "audio_sha256", "transcript_sha256")
                if got[key] != want[key]
            ]
    print(
        json.dumps(
            {
                "identical": len(report["identical"]),
                "different": report["different"],
                "missing": report["missing"],
                "build_failed": report["build_failed"],
                "build_ready": build.get("ready"),
                "build_targets": build.get("targets"),
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0 if len(report["identical"]) == len(expected) else 1


if __name__ == "__main__":
    raise SystemExit(main())
