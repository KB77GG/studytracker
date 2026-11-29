"""Incremental build, local candidate and server activation of intensive manifests.

The candidate manifest only lists documents that verified locally. Activation
re-verifies every entry against the serving machine's practice JSON and audio,
carries forward still-valid older entries and atomically replaces the active
manifest; a rejected entry never removes the previous valid version.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

from services.exam_sprint_intensive import (
    BUILDER_VERSION,
    MANIFEST_KIND,
    MAX_AUDIO_BYTES,
    MAX_MANIFEST_BYTES,
    SCHEMA_VERSION,
    SHA256,
    IntensiveError,
    atomic_json,
    audio_file,
    bound_document,
    build_document,
    canonical_bytes,
    intensive_directory,
    manifest_entry,
    mp3_duration,
    now_iso,
    read_manifest,
    resolve_target,
    save_document,
    validate_manifest,
)

UNIT_ID = r"[0-9]{1,30}"


@contextmanager
def scoped_state(state_dir):
    """Resolve practice JSON/audio under this command's explicit state directory."""
    previous = os.environ.get("EXAM_SPRINT_STATE_DIR")
    os.environ["EXAM_SPRINT_STATE_DIR"] = str(state_dir)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("EXAM_SPRINT_STATE_DIR", None)
        else:
            os.environ["EXAM_SPRINT_STATE_DIR"] = previous


def snapshot_targets(snapshot: dict) -> list[dict]:
    """Every source-open, practice-ready listening row (imported or reused/legacy)."""
    targets, seen = [], set()
    for group in snapshot["subjects"]["listening"]:
        for row in group["items"]:
            mapping = row.get("mapping")
            if (
                row.get("source_available") is not True
                or row.get("entry_mode") != "exam"
                or row.get("unavailable_reason")
                or not isinstance(mapping, dict)
                or mapping.get("target_id") in seen
            ):
                continue
            seen.add(mapping.get("target_id"))
            targets.append(
                {
                    "target_id": mapping.get("target_id"),
                    "target_kind": (
                        "ninefen" if mapping.get("target_kind") == "ninefen" else "legacy"
                    ),
                    "target_sha256": mapping.get("target_sha256"),
                    "source_id": mapping.get("source_id"),
                    "source_part_id": mapping.get("source_part_id"),
                    "source_content_sha256": mapping.get("source_content_sha256"),
                    "part": group["part"],
                    "rank": row.get("rank"),
                    "title": row.get("title"),
                }
            )
    return targets


class ExamVersions:
    """Find the exact source version; the per-unit sync cache may have moved on."""

    def __init__(self, state_dir: Path, exams=None, fetch=None):
        self.state = Path(state_dir)
        self.exams = exams or {}
        self.fetch = fetch
        self.fetched = set()

    def _matches(self, exam, unit, digest):
        from services.exam_sprint import content_digest

        try:
            return exam["data"]["id"] == unit and content_digest(exam) == digest
        except (KeyError, TypeError, ValueError, AttributeError):
            return False

    def _read(self, path: Path):
        if path.is_symlink() or not path.is_file():
            return None
        try:
            return json.loads(path.read_bytes())
        except (OSError, ValueError):
            return None

    def get(self, unit: str, digest: str):
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            return None
        versioned = self.state / "exams" / "versions" / f"{digest}.json"
        candidates = [
            lambda: self.exams.get(unit),
            lambda: self._read(versioned),
            lambda: self._read(self.state / "exams" / f"{unit}.json"),
        ]
        if self.fetch and unit not in self.fetched:
            candidates.append(lambda: self._fetch(unit))
        for load in candidates:
            exam = load()
            if exam is not None and self._matches(exam, unit, digest):
                if not versioned.is_file():
                    atomic_json(versioned, exam, raw=json.dumps(exam, ensure_ascii=False).encode())
                return exam
        return None

    def _fetch(self, unit):
        self.fetched.add(unit)
        try:
            return self.fetch(unit)
        except (OSError, ValueError):
            return None

    def official_audio_sha256(self, exam, source_part_id):
        """Official audio SHA only from a verified hash-bound media manifest."""
        from services.ninefen_assets import verified_media_manifest

        try:
            unit = exam["data"]["id"]
            part = next(p for p in exam["data"]["parts"] if p.get("id") == source_part_id)
            url = part.get("audioUrl") or part.get("exAudioUrl")
            manifest = verified_media_manifest(
                exam, self.state / "media" / f"{unit}.json", self.state / "assets"
            )
            filename = (manifest or {}).get("media_map", {}).get(url, "").rsplit("/", 1)[-1]
            return filename.split(".", 1)[0] if SHA256.fullmatch(filename[:64]) else None
        except (KeyError, TypeError, StopIteration, AttributeError, ValueError):
            return None


def _audio_record(root, legacy_root, local_path) -> dict:
    path = audio_file(root, legacy_root, local_path)
    if path.is_symlink() or not path.is_file():
        raise IntensiveError("audio_missing")
    if path.stat().st_size > MAX_AUDIO_BYTES:
        raise IntensiveError("audio_invalid")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    sprint = local_path.startswith("/practice/sprint/assets/")
    if sprint and not local_path.endswith(f"/{digest}.mp3"):
        raise IntensiveError("audio_invalid")
    return {
        "path": local_path,
        "sha256": digest,
        "byte_count": len(raw),
        "duration_seconds": mp3_duration(raw),
    }


def build_target(root, legacy_root, state_dir, target, versions, previous=None):
    """Return ("reused"|"built", entry); raise IntensiveError with a closed code."""
    resolved = resolve_target(Path(root), Path(legacy_root), target)
    if target.get("target_sha256") != resolved["sha256"]:
        raise IntensiveError("target_invalid")
    if isinstance(previous, dict) and previous.get("builder_version") == BUILDER_VERSION:
        try:
            bound_document(root, legacy_root, state_dir, target["target_id"], previous)
            return "reused", previous
        except (IntensiveError, OSError, ValueError):
            pass
    audio = _audio_record(Path(root), Path(legacy_root), resolved["audio_path"])
    exam = versions.get(target.get("source_id"), target.get("source_content_sha256"))
    official_audio = None
    if exam is not None and target["target_kind"] != "ninefen":
        official_audio = versions.official_audio_sha256(exam, target["source_part_id"])
    doc = build_document(
        {**target, "target_sha256": resolved["sha256"]},
        resolved["part"],
        audio,
        exam=exam,
        official_audio=official_audio,
    )
    return "built", manifest_entry(save_document(state_dir, doc), doc)


def _paths(state_dir):
    folder = intensive_directory(state_dir)
    return folder / "candidate.json", folder / "build-state.json", folder / "build-progress.json"


def _manifest(items, **extra):
    return {"schema_version": SCHEMA_VERSION, "kind": MANIFEST_KIND, **extra, "items": items}


def _build_items(context, targets, items, resume, progress_path, progress):
    """Build or reuse each target; finished entries are checkpointed for resume."""
    root, legacy_root, state_dir, versions = context
    counts, failures = {"reused": 0, "built": 0}, {}
    for index, target in enumerate(targets, 1):
        target_id = target["target_id"]
        previous = items.get(target_id) or resume.get(target_id)
        try:
            action, entry = build_target(root, legacy_root, state_dir, target, versions, previous)
            items[target_id] = entry
            counts[action] += 1
            if progress_path is not None and resume.get(target_id) != entry:
                resume[target_id] = entry
                atomic_json(progress_path, _manifest(dict(sorted(resume.items()))))
        except (IntensiveError, OSError, ValueError, TypeError, KeyError) as exc:
            action = "failed"
            failures[target_id] = getattr(exc, "code", "target_invalid")
        if progress:
            progress(index, target_id, action)
    return counts, failures


def _build_candidate(
    root,
    state_dir,
    snapshot,
    *,
    exams=None,
    fetch=None,
    legacy_root=None,
    progress=None,
    write=True,
):
    """Build/reuse every target; write a candidate only when its items change."""
    root, state_dir = Path(root), Path(state_dir)
    legacy_root = Path(legacy_root or root / "static" / "listening_jijing")
    candidate_path, state_path, progress_path = _paths(state_dir)
    previous = read_manifest(candidate_path)
    items = dict(previous["items"]) if previous else {}
    resume = dict((read_manifest(progress_path) or {}).get("items", {}))
    targets = snapshot_targets(snapshot)
    context = (root, legacy_root, state_dir, ExamVersions(state_dir, exams=exams, fetch=fetch))
    counts, failures = _build_items(
        context, targets, items, resume, progress_path if write else None, progress
    )
    changed = previous is None or items != previous["items"]
    if changed and write:
        atomic_json(
            candidate_path,
            _manifest(
                items, generated_at=now_iso(), snapshot_fetched_at=snapshot.get("fetched_at")
            ),
        )
    summary = {
        "schema_version": 1,
        "last_build_at": now_iso(),
        "snapshot_fetched_at": snapshot.get("fetched_at"),
        "targets": len(targets),
        "ready": len(targets) - len(failures),
        **counts,
        "failed": dict(sorted(failures.items())),
        "candidate_changed": changed,
        "candidate_sha256": (
            hashlib.sha256(candidate_path.read_bytes()).hexdigest()
            if candidate_path.is_file()
            else None
        ),
    }
    if write:
        atomic_json(state_path, summary)
        progress_path.unlink(missing_ok=True)
    return summary


def _verify_manifest_locally(root, state_dir, manifest, legacy_root=None) -> dict:
    """Every candidate entry must verify before any upload is attempted."""
    legacy_root = Path(legacy_root or Path(root) / "static" / "listening_jijing")
    documents, failures = [], {}
    for target_id, entry in manifest["items"].items():
        try:
            bound_document(root, legacy_root, state_dir, target_id, entry)
            documents.append(f"listening/{entry['document_sha256']}.json")
        except (IntensiveError, OSError, ValueError) as exc:
            failures[target_id] = getattr(exc, "code", "target_invalid")
    return {"documents": sorted(set(documents)), "failures": failures}


def read_incoming(path: Path, expected_sha256: str) -> tuple[dict, bytes]:
    if not isinstance(expected_sha256, str) or not SHA256.fullmatch(expected_sha256):
        raise ValueError("Invalid manifest SHA256")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Invalid incoming manifest")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Incoming manifest fingerprint differs")
    payload = json.loads(raw)
    validate_manifest(payload)
    return payload, raw


def _valid_entries(root, legacy_root, state_dir, items):
    accepted, rejected = {}, {}
    for target_id, entry in items.items():
        try:
            bound_document(root, legacy_root, state_dir, target_id, entry)
            accepted[target_id] = entry
        except (IntensiveError, OSError, ValueError) as exc:
            rejected[target_id] = getattr(exc, "code", "target_invalid")
    return accepted, rejected


def _activate_manifest(
    root, state_dir, incoming, expected_sha256, *, legacy_root=None, dry_run=False
):
    """Merge verified entries into the active manifest under an exclusive lock."""
    root, state_dir = Path(root), Path(state_dir)
    legacy_root = Path(legacy_root or root / "static" / "listening_jijing")
    folder = intensive_directory(state_dir)
    expected = folder / "incoming" / f"{expected_sha256}.json"
    if ".." in Path(incoming).parts or Path(incoming).resolve() != expected.resolve():
        raise ValueError("Incoming manifest must be inside the intensive incoming directory")
    if any(p.is_symlink() for p in (folder, folder / "incoming", folder / "history")):
        raise ValueError("Intensive directories must not be symlinks")
    candidate, _raw = read_incoming(Path(incoming), expected_sha256)
    lock_path = folder / ".activate.lock"
    if lock_path.is_symlink():
        raise ValueError("Invalid activation lock")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = read_manifest(folder / "current.json")
        kept, _stale = _valid_entries(
            root, legacy_root, state_dir, (current or {}).get("items", {})
        )
        accepted, rejected = _valid_entries(root, legacy_root, state_dir, candidate["items"])
        items = {**kept, **accepted}
        active = {
            "schema_version": SCHEMA_VERSION,
            "kind": MANIFEST_KIND,
            "generated_at": now_iso(),
            "activated_from_sha256": expected_sha256,
            "items": dict(sorted(items.items())),
            "rejected": dict(sorted(rejected.items())),
        }
        raw = canonical_bytes(active)
        digest = hashlib.sha256(raw).hexdigest()
        if not dry_run:
            stamp = active["generated_at"].replace(":", "").replace("-", "")[:15]
            atomic_json(folder / "history" / f"{stamp}-{digest[:12]}.json", active, raw=raw)
            atomic_json(folder / "current.json", active, raw=raw)
    return {
        "activated": not dry_run,
        "active_items": len(items),
        "candidate_items": len(candidate["items"]),
        "accepted": len(accepted),
        "rejected": dict(sorted(rejected.items())),
        "active_sha256": digest,
    }


def _rollback_manifest(root, state_dir, history_name: str, *, legacy_root=None, dry_run=False):
    """Restore an archived active manifest only if *every* entry still verifies.

    Unlike activation there is no merge: the result is exactly that version. The
    restore itself is archived, so it can be rolled forward again the same way.
    """
    root, state_dir = Path(root), Path(state_dir)
    legacy_root = Path(legacy_root or root / "static" / "listening_jijing")
    folder = intensive_directory(state_dir)
    if (
        not isinstance(history_name, str)
        or "/" in history_name
        or not history_name.endswith(".json")
    ):
        raise ValueError("History entry must be a file name inside intensive/history")
    source = folder / "history" / history_name
    if source.is_symlink() or not source.is_file():
        raise ValueError("Unknown history entry")
    target = read_manifest(source)
    if target is None:
        raise ValueError("Invalid history manifest")
    lock_path = folder / ".activate.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        accepted, rejected = _valid_entries(root, legacy_root, state_dir, target["items"])
        if rejected:
            raise ValueError("History manifest no longer verifies; refusing a partial rollback")
        restored = {
            "schema_version": SCHEMA_VERSION,
            "kind": MANIFEST_KIND,
            "generated_at": now_iso(),
            "restored_from": history_name,
            "items": dict(sorted(accepted.items())),
            "rejected": {},
        }
        raw = canonical_bytes(restored)
        digest = hashlib.sha256(raw).hexdigest()
        if not dry_run:
            stamp = restored["generated_at"].replace(":", "").replace("-", "")[:15]
            atomic_json(folder / "history" / f"{stamp}-{digest[:12]}.json", restored, raw=raw)
            atomic_json(folder / "current.json", restored, raw=raw)
    return {"rolled_back": not dry_run, "active_items": len(accepted), "active_sha256": digest}


def prepare_directories(state_dir: Path) -> None:
    folder = intensive_directory(state_dir)
    for directory in (folder, folder / "listening", folder / "incoming", folder / "history"):
        if directory.is_symlink():
            raise ValueError("Intensive upload destination must not be a symlink")
        directory.mkdir(parents=True, exist_ok=True)


def build_candidate(root, state_dir, snapshot, **kwargs):
    with scoped_state(state_dir):
        return _build_candidate(root, state_dir, snapshot, **kwargs)


def verify_manifest_locally(root, state_dir, manifest, legacy_root=None):
    with scoped_state(state_dir):
        return _verify_manifest_locally(root, state_dir, manifest, legacy_root)


def activate_manifest(root, state_dir, incoming, expected_sha256, **kwargs):
    with scoped_state(state_dir):
        return _activate_manifest(root, state_dir, incoming, expected_sha256, **kwargs)


def rollback_manifest(root, state_dir, history_name, **kwargs):
    with scoped_state(state_dir):
        return _rollback_manifest(root, state_dir, history_name, **kwargs)
