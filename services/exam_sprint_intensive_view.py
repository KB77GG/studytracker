"""Serve only verified intensive data to the listening practice page.

The page receives sentence text and second-based windows for a document that
is still bound to the served practice JSON and audio. Anything else becomes an
explicit unavailable state; the page never guesses windows from long segments.
"""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

from services.exam_sprint import state_directory
from services.exam_sprint_intensive import (
    IntensiveError,
    bound_document,
    intensive_directory,
    read_manifest,
)

REASON_LABELS = {
    "absent": "本篇逐句精听数据暂未生成",
    "target_invalid": "题目版本已更新，精听数据待重新校验",
    "target_missing": "精听数据文件缺失，暂不可用",
    "audio_invalid": "音频版本与精听数据不一致，暂不可用",
    "audio_missing": "音频文件缺失，暂不可用",
}


def _legacy_root(root) -> Path:
    return Path(root) / "static" / "listening_jijing"


def _manifest(root):
    return read_manifest(intensive_directory(state_directory(root)) / "current.json")


def _bound(root, target_id, entry, part_bytes=None):
    return bound_document(
        root,
        _legacy_root(root),
        state_directory(root),
        target_id,
        entry,
        part_bytes=part_bytes,
    )


def page_payload(root, target_id: str, part_bytes: bytes, *, sprint_target: bool) -> dict:
    """``status`` is ready / unavailable / page_content (legacy non-sprint parts)."""
    manifest = _manifest(root)
    entry = (manifest or {}).get("items", {}).get(target_id)
    if entry is None:
        if sprint_target:
            return {"status": "unavailable", "reason": "absent", "message": REASON_LABELS["absent"]}
        return {"status": "page_content"}
    try:
        doc = _bound(root, target_id, entry, part_bytes)
    except (IntensiveError, OSError, ValueError) as exc:
        code = getattr(exc, "code", "target_invalid")
        return {
            "status": "unavailable",
            "reason": code,
            "message": REASON_LABELS.get(code, "精听数据校验失败，暂不可用"),
        }
    return {
        "status": "ready",
        "version": entry["document_sha256"][:16],
        "timing_source": doc["timing"]["source"],
        "duration": doc["audio"]["duration_seconds"],
        "sentences": [
            {"text": row["text"], "cn": row["cn"], "start": row["start"], "end": row["end"]}
            for row in doc["sentences"]
        ],
    }


def available_targets(root, target_ids) -> set[str]:
    """Targets whose intensive documents verify now (for list entry points)."""
    manifest = _manifest(root)
    if not manifest:
        return set()
    ready = set()
    for target_id in target_ids:
        entry = manifest["items"].get(target_id)
        if entry is None:
            continue
        try:
            _bound(root, target_id, entry)
            ready.add(target_id)
        except (IntensiveError, OSError, ValueError):
            continue
    return ready


def draft_scope(secret, identity: str) -> str:
    """Opaque per-identity key prefix; no names or account IDs reach localStorage."""
    key = secret if isinstance(secret, bytes) else str(secret or "").encode("utf-8")
    message = f"listening-intensive-draft:{identity}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:20]


def practice_identity(user, practice_student_name: str, classroom: bool) -> str:
    if getattr(user, "is_authenticated", False):
        return f"user:{getattr(user, 'id', '')}"
    if practice_student_name:
        return f"student:{practice_student_name}"
    return "classroom" if classroom else "guest"


def listening_intensive_context(app, part_id: str, part_bytes: bytes, *, classroom: bool) -> dict:
    """Template variables for the jijing page's 精听 tab (one call from the route)."""
    from flask import session
    from flask_login import current_user

    identity = practice_identity(
        current_user, (session.get("practice_student_name") or "").strip(), classroom
    )
    return {
        "intensive": page_payload(
            app.root_path, part_id, part_bytes, sprint_target=part_id.startswith("ninefen_")
        ),
        "intensive_scope": draft_scope(app.secret_key, identity),
    }
