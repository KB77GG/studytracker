"""Ordinary paper versions. Never reconstruct an old version from today's test."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from flask import current_app
from sqlalchemy import text

from models import db


def upgrade(inspector, tables):
    if "practice_round" in tables and not any(
        c["name"] == "material_version" for c in inspector.get_columns("practice_round")
    ):
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE practice_round ADD COLUMN material_version VARCHAR(64)"))


@lru_cache(maxsize=256)
def _audio_digest(path, stamp, size):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(262144), b""):
            h.update(chunk)
    return h.hexdigest()


def _audio_id(root, name):
    if not name or Path(name).name != name:
        return None
    path = root / name
    try:
        stat = path.stat()
        return _audio_digest(path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def prepared(payload, kind):
    if kind != "listening":
        return payload
    root = Path(current_app.static_folder)
    return current_app.extensions["practice_loaders"]["audio"](
        payload, static_root=root, audio_root=root / "listening"
    )


def desktop_listening_section(payload, scope):
    """Align and version only the assigned section, including on submission and replay."""
    try:
        units = payload["sections"].copy()
        unit = units[scope - 1]
        if unit.get("section") != scope:
            return None, None
        rows = unit.get("transcript", [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            return None, None
        selected = prepared({**payload, "sections": [unit]}, "listening")
        # The reviewed clip matcher still addresses a section by its original position.
        units[scope - 1] = selected["sections"][0]
        data = {**selected, "sections": units}
        return data, version(data, "listening", scope)
    except (
        LookupError,
        AttributeError,
        ValueError,
        TypeError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        return None, None


def version(data, kind, scope):
    """Hash the same scoped, pre-redaction document in rendering, grading and review."""
    units, field = ("passages", "passage") if kind == "reading" else ("sections", "section")
    selected = [u for u in data.get(units, []) if not scope or str(u.get(field)) == str(scope)]
    media = []
    if kind == "listening":
        root = Path(current_app.static_folder) / "listening"
        media = [_audio_id(root, u.get("audio")) for u in selected]
    payload = [kind, scope or 0, {**data, units: selected}, media]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
