#!/usr/bin/env python3
"""Upload verified intensive documents, then ask the server to activate the manifest.

Only ``intensive/listening/<sha256>.json`` documents referenced by the frozen
candidate are transfer inputs (explicit allowlist), plus the candidate itself
into ``intensive/incoming``. Existing remote documents are never overwritten.
The server re-verifies every entry before atomically replacing its manifest;
a failure at any step leaves the previous questions and intensive data in place.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.publish_exam_sprint import ALLOWED_HOST, ALLOWED_REMOTE_ROOT  # noqa: E402
from services.exam_sprint_intensive import (  # noqa: E402
    DOCUMENT_NAME,
    SHA256,
    atomic_json,
    intensive_directory,
    now_iso,
)
from services.exam_sprint_intensive_pipeline import (  # noqa: E402
    read_incoming,
    verify_manifest_locally,
)


def event(name, *, stream=None, **fields):
    print(json.dumps({"diagnostic_version": 1, "event": name, **fields}), file=stream, flush=True)


def intensive_public_files(state_dir: Path, manifest: dict) -> list[str]:
    """Referenced immutable documents only; never the local build state or exams."""
    folder = intensive_directory(state_dir) / "listening"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Intensive document directory is required")
    names = set()
    for entry in manifest["items"].values():
        name = f"{entry['document_sha256']}.json"
        path = folder / name
        if not DOCUMENT_NAME.fullmatch(name) or path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected intensive transfer input")
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["document_sha256"]:
            raise ValueError("Intensive document changed before upload")
        names.add(name)
    return sorted(names)


def build_commands(state_dir: Path, host: str, remote_root: str, digest: str, staged: Path):
    if host != ALLOWED_HOST or remote_root != ALLOWED_REMOTE_ROOT:
        raise ValueError("Remote host/root is outside the configured StudyTracker deployment")
    if not SHA256.fullmatch(digest):
        raise ValueError("Invalid manifest fingerprint")
    remote_state = f"{remote_root}/instance/exam_sprint"
    remote_folder = f"{remote_state}/intensive"
    script = [
        f"{remote_root}/.venv/bin/python",
        f"{remote_root}/scripts/activate_exam_sprint_intensive.py",
    ]
    ssh = ["ssh", "-o", "BatchMode=yes", host]
    rsync = [
        "rsync",
        "--times",
        "--ignore-existing",
        "--safe-links",
        "--chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r",
        "-e",
        "ssh -o BatchMode=yes",
    ]
    return [
        [*ssh, shlex.join([*script, "--root", remote_root, "--prepare-directories"])],
        [
            *rsync,
            "--from0",
            "--files-from=-",
            "--",
            f"{(intensive_directory(state_dir) / 'listening').resolve()}/",
            f"{host}:{remote_folder}/listening/",
        ],
        [*rsync, "--", str(staged), f"{host}:{remote_folder}/incoming/{digest}.json"],
        [
            *ssh,
            shlex.join(
                [
                    *script,
                    "--root",
                    remote_root,
                    "--manifest",
                    f"{remote_folder}/incoming/{digest}.json",
                    "--expected-sha256",
                    digest,
                ]
            ),
        ],
    ]


def _activation_result(stdout: bytes) -> dict:
    """Parse the server's own bounded JSON summary; anything else is a failure."""
    lines = [line for line in (stdout or b"").splitlines() if line.strip()]
    if not lines or len(lines[-1]) > 65536:
        raise ValueError("Missing activation summary")
    result = json.loads(lines[-1])
    if result.get("ok") is not True or result.get("activated") is not True:
        raise ValueError("Activation was not confirmed")
    if not isinstance(result.get("rejected"), dict) or not SHA256.fullmatch(
        str(result.get("active_sha256"))
    ):
        raise ValueError("Invalid activation summary")
    return result


def publish(
    state_dir: Path,
    host: str,
    remote_root: str,
    *,
    expected_sha256=None,
    root=ROOT,
    dry_run=False,
    runner=None,
):
    state = Path(state_dir).absolute()
    build_commands(state, host, remote_root, "0" * 64, state / "unused.json")
    candidate = intensive_directory(state) / "candidate.json"
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError("Pending intensive candidate changed; rebuild before publishing")
    manifest, raw = read_incoming(candidate, digest)
    verified = verify_manifest_locally(root, state, manifest)
    if verified["failures"]:
        raise ValueError("Candidate no longer verifies locally")
    files = intensive_public_files(state, manifest)
    report = {"dry_run": dry_run, "candidate_sha256": digest, "documents": len(files)}
    if dry_run:
        return report
    run = runner or subprocess.run
    with tempfile.TemporaryDirectory(prefix="exam-sprint-intensive-") as temporary:
        staged = Path(temporary) / f"{digest}.json"
        staged.write_bytes(raw)
        commands = build_commands(state, host, remote_root, digest, staged)
        for index, command in enumerate(commands):
            payload = ("\0".join(files) + "\0").encode() if index == 1 and files else b""
            completed = run(command, input=payload, check=True, capture_output=index == 3)
        result = _activation_result(completed.stdout)
    record = {
        "schema_version": 1,
        "published_at": now_iso(),
        "candidate_sha256": digest,
        "active_sha256": result["active_sha256"],
        "accepted": result.get("accepted"),
        "active_items": result.get("active_items"),
        "rejected": result["rejected"],
    }
    atomic_json(intensive_directory(state) / "last-publication.json", record)
    return {**report, **record}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--host", default=ALLOWED_HOST)
    parser.add_argument("--remote-root", default=ALLOWED_REMOTE_ROOT)
    parser.add_argument("--expected-sha256", help="Frozen pending candidate fingerprint")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = publish(
            args.state_dir,
            args.host,
            args.remote_root,
            expected_sha256=args.expected_sha256,
            dry_run=args.dry_run,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        subprocess.CalledProcessError,
    ):
        event("sprint_intensive_publish_failed", stream=sys.stderr)
        return 1
    rejected = report.get("rejected") or {}
    event(
        "sprint_intensive_published",
        dry_run=args.dry_run,
        documents=report["documents"],
        accepted=report.get("accepted") or 0,
        rejected=len(rejected),
        rejected_codes=dict(sorted(Counter(rejected.values()).items())),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
