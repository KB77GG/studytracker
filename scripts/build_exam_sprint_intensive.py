#!/usr/bin/env python3
"""Build or reuse sentence-level intensive documents for the current listening week.

Reads the local snapshot, practice JSON, audio and exact-version public exams.
Only new or changed targets are rebuilt; finished documents are immutable, so an
interrupted run resumes from what is already on disk. Item failures are reported
and retried later; they never alter questions, snapshots or student data.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.exam_sprint import state_directory, validate_snapshot  # noqa: E402
from services.exam_sprint_intensive_pipeline import build_candidate  # noqa: E402


def event(name, *, stream=None, **fields):
    print(json.dumps({"diagnostic_version": 1, "event": name, **fields}), file=stream, flush=True)


def summary_event(summary, *, dry_run=False):
    """A bounded, closed summary line for the weekly runner's log filter."""
    codes = Counter(summary["failed"].values())
    event(
        "sprint_intensive_built",
        dry_run=dry_run,
        targets=summary["targets"],
        ready=summary["ready"],
        reused=summary["reused"],
        built=summary["built"],
        failed=len(summary["failed"]),
        failure_codes=dict(sorted(codes.items())),
        candidate_changed=summary["candidate_changed"],
    )


def progress(index, target_id, action):
    event("sprint_intensive_progress", processed=index, action=action, target_id=target_id)


def run(state_dir: Path, *, legacy_root=None, fetch_missing=False, dry_run=False):
    snapshot = json.loads((state_dir / "current.json").read_text(encoding="utf-8"))
    validate_snapshot(snapshot)
    fetch = None
    if fetch_missing:
        from services.ninefen_source import fetch_public_exam

        fetch = fetch_public_exam
    # A dry run may leave immutable, unreferenced documents (like the sync dry
    # run's reusable caches) but never writes a candidate or build state.
    return build_candidate(
        ROOT,
        state_dir,
        snapshot,
        fetch=fetch,
        legacy_root=legacy_root,
        progress=progress,
        write=not dry_run,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=state_directory(ROOT))
    parser.add_argument(
        "--legacy-root", type=Path, help="Defaults to <root>/static/listening_jijing"
    )
    parser.add_argument(
        "--fetch-missing-exams",
        action="store_true",
        help="Anonymous public GET for exact source versions missing from the local cache",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate without a new candidate")
    args = parser.parse_args(argv)
    state_dir = args.state_dir.absolute()
    try:
        lock_file = (state_dir / ".sync.lock").open("a")
    except OSError:
        event("sprint_intensive_failed", stream=sys.stderr, stage="local_setup")
        return 1
    with lock_file as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            event("sprint_sync_busy", stream=sys.stderr)
            return 1
        try:
            summary = run(
                state_dir,
                legacy_root=args.legacy_root,
                fetch_missing=args.fetch_missing_exams,
                dry_run=args.dry_run,
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            event("sprint_intensive_failed", stream=sys.stderr, stage="build")
            return 1
    summary_event(summary, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
