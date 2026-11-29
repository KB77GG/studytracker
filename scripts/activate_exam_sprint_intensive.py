#!/usr/bin/env python3
"""Verify an uploaded intensive manifest on the serving machine, then activate it.

Every entry is re-checked against this machine's practice JSON, audio bytes and
immutable intensive document. Verified entries are merged over the still-valid
active ones; a rejected entry keeps the previous version. The active manifest
is replaced atomically and archived. Questions and snapshots are never touched.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.exam_sprint_intensive_pipeline import (  # noqa: E402
    activate_manifest,
    prepare_directories,
    rollback_manifest,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--prepare-directories", action="store_true")
    parser.add_argument(
        "--rollback-to", help="File name in intensive/history to restore (all entries must verify)"
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    state = args.state_dir or root / "instance" / "exam_sprint"
    if args.prepare_directories and (args.manifest or args.expected_sha256 or args.dry_run):
        parser.error("--prepare-directories cannot be combined with activation")
    if args.rollback_to and (args.manifest or args.expected_sha256 or args.prepare_directories):
        parser.error("--rollback-to cannot be combined with activation")
    if not (args.prepare_directories or args.rollback_to) and not (
        args.manifest and args.expected_sha256
    ):
        parser.error("--manifest and --expected-sha256 are required")
    try:
        if args.prepare_directories:
            prepare_directories(state)
            result = {"prepared": True}
        elif args.rollback_to:
            result = rollback_manifest(root, state, args.rollback_to, dry_run=args.dry_run)
        else:
            result = activate_manifest(
                root, state, args.manifest, args.expected_sha256, dry_run=args.dry_run
            )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print(
            "Intensive activation failed validation; previous manifest retained.", file=sys.stderr
        )
        return 1
    print(json.dumps({"ok": True, **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
