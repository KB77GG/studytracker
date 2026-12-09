#!/usr/bin/env python3
"""Compare fixed source with the frozen baseline and reviewed nine-file candidate."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["before", "after"])
    args = parser.parse_args()
    report = Path(__file__).resolve().parent
    baseline = json.loads((report / "baseline.json").read_text())
    private_manifest = Path(baseline["private_manifest"])
    if (
        hashlib.sha256(private_manifest.read_bytes()).hexdigest()
        != baseline["private_manifest_sha256"]
    ):
        raise SystemExit("Private baseline manifest hash mismatch")
    before = json.loads(private_manifest.read_text())
    source = Path(before["source"])

    def git(*arguments):
        return subprocess.check_output(["git", *arguments], cwd=source, text=True)

    def fingerprint(path):
        content = path.read_bytes()
        return {"sha256": hashlib.sha256(content).hexdigest(), "size": len(content)}

    paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    files = {
        path: fingerprint(source / path) for path in paths if path and (source / path).is_file()
    }
    current = {
        "source": str(source),
        "branch": git("branch", "--show-current").strip(),
        "head": git("rev-parse", "HEAD").strip(),
        "status": git("status", "--short", "--branch"),
        "files": files,
    }
    changed = sorted(
        path
        for path in set(files) | set(before["files"])
        if files.get(path) != before["files"].get(path)
    )
    target_files = before["targets"] + ["docs/CODEX_HANDOFF.md", "docs/WORKLOG.md"]
    expected_changed = sorted(target_files) if args.phase == "after" else []
    candidate_mismatches = []
    if args.phase == "after":
        candidate = Path(before["candidate"])
        candidate_mismatches = [
            path for path in target_files if files.get(path) != fingerprint(candidate / path)
        ]
    invariants = {
        "source_path_unchanged": current["source"] == before["source"],
        "branch_unchanged": current["branch"] == before["branch"],
        "head_unchanged": current["head"] == before["head"],
        "status_unchanged": current["status"] == before["status"],
        "file_set_unchanged": set(files) == set(before["files"]),
        "only_expected_paths_changed": changed == expected_changed,
        "candidate_bytes_match": not candidate_mismatches,
    }
    audit = {
        "phase": args.phase,
        "passed": all(invariants.values()),
        "checked_files": len(files),
        "unchanged_files": len(files) - len(changed),
        "changed_paths": changed,
        "candidate_mismatches": candidate_mismatches,
        "invariants": invariants,
    }
    (report / f"{args.phase}-apply-audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n"
    )
    if args.phase == "after":
        private_after = private_manifest.parent / "after.json"
        private_after.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n")
        private_after.chmod(0o600)
        (report / "after-status.txt").write_text(current["status"])
        target_hashes = {
            path: {
                "before": before["files"][path]["sha256"],
                "candidate": fingerprint(Path(before["candidate"]) / path)["sha256"],
                "after": files[path]["sha256"],
            }
            for path in target_files
        }
        (report / "target-sha256.json").write_text(
            json.dumps(target_hashes, ensure_ascii=False, indent=2) + "\n"
        )
        (report / "applied-source.json").write_text(
            json.dumps(
                {
                    "source": current["source"],
                    "branch": current["branch"],
                    "head": current["head"],
                    "private_manifest": str(private_after),
                    "private_manifest_sha256": hashlib.sha256(
                        private_after.read_bytes()
                    ).hexdigest(),
                    "checked_files": len(files),
                    "unchanged_files": len(files) - len(changed),
                    "changed_paths": changed,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    print(json.dumps(audit, ensure_ascii=False))
    raise SystemExit(not audit["passed"])


if __name__ == "__main__":
    main()
