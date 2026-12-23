"""Sentence-level intensive listening data bound to exact practice/audio versions.

Each document is immutable and content addressed. It is only usable when its
recorded question version (practice JSON SHA), audio SHA and transcript SHA still
match the files a student is served. Timing always uses seconds.

Timeline sources, in order of preference:
1. ``official_sentences``: ``articleJson.segments[].sentences[]`` of the exact
   source version the practice document was imported from (content digest bound).
2. ``legacy_part_content``: a reviewed legacy part's own sentence rows, whose
   millisecond times were produced for that local audio track. Official times
   are only used for a legacy track when its audio bytes are identical.

Nothing here splits text by punctuation, spreads time evenly, runs speech models
or invents translations. A missing or inconsistent timeline is a reported
failure, never a silent fallback.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

SCHEMA_VERSION = 1
BUILDER_VERSION = 1
DOCUMENT_KIND = "listening_intensive"
MANIFEST_KIND = "listening_intensive_manifest"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
DOCUMENT_NAME = re.compile(r"([0-9a-f]{64})\.json\Z")
TARGET_ID = re.compile(r"[A-Za-z0-9_-]{1,120}\Z")
NINEFEN_TARGET = re.compile(r"ninefen_[0-9]{1,30}_[0-9a-f]{12}_p[1-4]\Z")
SPRINT_AUDIO = re.compile(r"/practice/sprint/assets/([0-9a-f]{64})\.mp3\Z")
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_AUDIO_BYTES = 40 * 1024 * 1024
MAX_SENTENCES = 600
MAX_SENTENCE_CHARS = 2000
MAX_SEGMENT_CHARS = 100_000
# Boundary tolerances in seconds. Official ASR windows may touch or overlap by a
# few hundredths; anything larger means the order or version is wrong.
SEGMENT_TOLERANCE = 0.05
OVERLAP_TOLERANCE = 0.25
END_TOLERANCE = 0.25
LONG_SENTENCE_SECONDS = 30.0
MAX_SENTENCE_SECONDS = 90.0
STRETCHED_WORD_SECONDS = 2.0
MIN_CLIPPED_SECONDS = 0.5
WORD_ALLOWANCE = 1.2
UTC = timezone.utc  # noqa: UP017 (Python 3.10 server)

FAILURE_CODES = {
    "target_missing",
    "target_invalid",
    "audio_missing",
    "audio_invalid",
    "source_exam_missing",
    "source_version_mismatch",
    "source_part_missing",
    "official_timeline_missing",
    "official_timeline_invalid",
    "transcript_mismatch",
    "legacy_timeline_invalid",
    "timeline_exceeds_audio",
    "document_conflict",
}


class IntensiveError(ValueError):
    """A timeline or binding cannot be trusted; ``code`` is a closed enum value."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code if code in FAILURE_CODES else "target_invalid"


# --------------------------------------------------------------------------- audio


def _frame_header(raw: bytes, offset: int):
    """Return (frame_bytes, samples, sample_rate) for an MPEG audio Layer III frame."""
    from services.ninefen_assets import _mp3_frame_length

    length = _mp3_frame_length(raw, offset)
    if not length:
        return None
    version = (raw[offset + 1] >> 3) & 3
    frequency = (raw[offset + 2] >> 2) & 3
    sample_rate = (44100, 48000, 32000)[frequency] // {3: 1, 2: 2, 0: 4}[version]
    return length, 1152 if version == 3 else 576, sample_rate


def _skip_id3(raw: bytes) -> int:
    if not raw.startswith(b"ID3") or len(raw) < 10 or any(v & 128 for v in raw[6:10]):
        return 0
    size = sum(v << shift for v, shift in zip(raw[6:10], (21, 14, 7, 0), strict=True))
    return 10 + size + (10 if raw[5] & 0x10 else 0)


def mp3_measure(raw: bytes) -> tuple[float, float]:
    """(duration, how much is missing inside), without decoding, by walking every frame.

    A Xing/Info frame is not audio. Bytes between two frames which belong to neither are a hole,
    as long as frames of that size would play.
    """
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_AUDIO_BYTES:
        raise IntensiveError("audio_invalid")
    offset, frames, seconds, first = _skip_id3(raw), 0, 0.0, True
    size = gap = hole = 0
    limit = len(raw) - 4
    while offset <= limit:
        header = _frame_header(raw, offset)
        if header is None:
            if raw[offset : offset + 3] == b"TAG" and len(raw) - offset == 128:
                break
            offset += 1
            gap += 1
            continue
        length, samples, rate = header
        if offset + length > len(raw):
            break
        body = raw[offset : offset + min(length, 64)]
        if not (first and (b"Xing" in body or b"Info" in body)):
            frames += 1
            seconds += samples / rate
        hole += 0 if first else gap
        gap, size, first = 0, size + length, False
        offset += length
    if frames < 10 or not math.isfinite(seconds) or seconds <= 0:
        raise IntensiveError("audio_invalid")
    return round(seconds, 3), round(hole / size * seconds, 3)


def mp3_duration(raw: bytes) -> float:
    return mp3_measure(raw)[0]


def file_sha256(path: Path) -> str:
    """Digest cached by path/size/mtime/inode, so a same-length rewrite is still seen.

    Shares the sprint asset cache, so a list view never hashes the same audio twice.
    """
    from services.exam_sprint import _asset_digest

    if path.is_symlink() or not path.is_file():
        raise IntensiveError("audio_missing")
    info = path.stat()
    return _asset_digest(str(path), info.st_size, info.st_mtime_ns, info.st_ino)


# ------------------------------------------------------------------------ timelines


def _number(value) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("non-finite time")
    return float(value)


def _plain(value, limit=MAX_SENTENCE_CHARS) -> str:
    from services.ninefen_content import NinefenContentError, _text

    try:
        text = _text(value)
    except NinefenContentError as exc:
        raise ValueError("unsafe text") from exc
    if len(text) > limit:
        raise ValueError("text too long")
    return text


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _compact(text: str) -> str:
    """Whitespace-insensitive but otherwise character-exact transcript comparison."""
    return re.sub(r"\s+", "", text)


def _sentence_words(segment) -> dict:
    """Spoken (non-space) official word windows grouped by sentence index."""
    words = segment.get("words")
    grouped = {}
    if not isinstance(words, list):
        return grouped
    for word in words:
        try:
            if not str(word.get("text") or "").strip():
                continue
            start, end = _number(word.get("start_time")), _number(word.get("end_time"))
            index = word.get("sentence_index")
            if type(index) is int and 0 <= start <= end:
                grouped.setdefault(index, []).append((start, end))
        except (ValueError, TypeError, AttributeError):
            return {}
    return grouped


def _trim_stretched_words(row, words, index, adjustments):
    """ASR sometimes stretches a first/last word across a long silence.

    Only the official word timings are used: a window starts at most
    ``WORD_ALLOWANCE`` before the end of an over-long first word and ends at most
    that long after the start of an over-long last word. Every change is recorded.
    """
    if not words:
        return
    first_start, first_end = words[0]
    if first_end - first_start > STRETCHED_WORD_SECONDS:
        value = round(max(row["start"], first_end - WORD_ALLOWANCE), 3)
        if value > row["start"]:
            adjustments.append(_adjustment(index, "start", row["start"], value, "stretched_word"))
            row["start"] = value
    last_start, last_end = words[-1]
    if last_end - last_start > STRETCHED_WORD_SECONDS:
        value = round(min(row["end"], last_start + WORD_ALLOWANCE), 3)
        if row["start"] < value < row["end"]:
            adjustments.append(_adjustment(index, "end", row["end"], value, "stretched_word"))
            row["end"] = value


def _adjustment(index, field, original, value, reason):
    return {"index": index, "field": field, "from": original, "to": value, "reason": reason}


def _article_segments(part: dict) -> list:
    article = part.get("articleJson")
    if isinstance(article, str):
        article = json.loads(article)
    segments = article.get("segments") if isinstance(article, dict) else None
    if not isinstance(segments, list) or not segments:
        raise IntensiveError("official_timeline_missing")
    return segments


def _segment_sentences(segment, expected_index, adjustments):
    if not isinstance(segment, dict):
        raise ValueError("segment")
    rows = segment.get("sentences")
    if not isinstance(rows, list) or not rows:
        raise IntensiveError("official_timeline_missing")
    seg_start, seg_end = _number(segment.get("start_time")), _number(segment.get("end_time"))
    words = _sentence_words(segment)
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("sentence")
        index = row.get("sentence_index", expected_index)
        if type(index) is not int or index != expected_index:
            raise ValueError("sentence order")
        start, end = _number(row.get("start_time")), _number(row.get("end_time"))
        text = _plain(row.get("text"))
        if not text or not 0 <= start < end:
            raise ValueError("sentence window")
        if start < seg_start - SEGMENT_TOLERANCE or end > seg_end + SEGMENT_TOLERANCE:
            raise ValueError("sentence outside segment")
        item = {"text": text, "start": round(start, 3), "end": round(end, 3)}
        _trim_stretched_words(item, words.get(index), index, adjustments)
        result.append(item)
        expected_index += 1
    if _compact(" ".join(r["text"] for r in result)) != _compact(
        _plain(segment.get("text"), MAX_SEGMENT_CHARS)
    ):
        raise IntensiveError("transcript_mismatch")
    return result


def official_sentences(exam: dict, source_part_id: str, adjustments=None) -> list[dict]:
    """Extract and check the official per-sentence timeline of one source part."""
    adjustments = [] if adjustments is None else adjustments
    data = exam.get("data") if isinstance(exam, dict) else None
    parts = data.get("parts") if isinstance(data, dict) else None
    part = next(
        (p for p in parts or [] if isinstance(p, dict) and p.get("id") == source_part_id), None
    )
    if part is None:
        raise IntensiveError("source_part_missing")
    try:
        rows = []
        for segment in _article_segments(part):
            rows.extend(_segment_sentences(segment, len(rows), adjustments))
    except IntensiveError:
        raise
    except (ValueError, TypeError, AttributeError) as exc:
        raise IntensiveError("official_timeline_invalid") from exc
    _check_order(rows, "official_timeline_invalid")
    return [{**row, "cn": None} for row in rows]


def legacy_sentences(part: dict, adjustments=None) -> list[dict]:
    """Use a reviewed legacy part's own millisecond sentence rows, converted to seconds."""
    adjustments = [] if adjustments is None else adjustments
    rows = part.get("content") if isinstance(part, dict) else None
    if not isinstance(rows, list) or not rows:
        raise IntensiveError("legacy_timeline_invalid")
    result = []
    try:
        for row in rows:
            start_ms, end_ms = row.get("start_time"), row.get("end_time")
            if any(type(v) is not int for v in (start_ms, end_ms)) or not 0 <= start_ms < end_ms:
                raise ValueError("legacy window")
            text = _plain(row.get("en_text"))
            if not text:
                raise ValueError("legacy text")
            chinese = row.get("cn_text")
            chinese = _plain(chinese) if isinstance(chinese, str) and chinese.strip() else None
            result.append(
                {"text": text, "cn": chinese, "start": start_ms / 1000, "end": end_ms / 1000}
            )
    except (ValueError, TypeError, AttributeError) as exc:
        raise IntensiveError("legacy_timeline_invalid") from exc
    _clip_overrunning_ends(result, adjustments)
    _check_order(result, "legacy_timeline_invalid")
    return result


def _clip_overrunning_ends(rows, adjustments):
    """A row ending after the next row starts is clipped to that start, and recorded.

    Starts are never moved, so sentence order and every later window are kept.
    """
    for index, (row, following) in enumerate(zip(rows, rows[1:], strict=False)):
        if row["start"] < following["start"] < row["end"] - OVERLAP_TOLERANCE:
            adjustments.append(
                _adjustment(index, "end", row["end"], following["start"], "overruns_next_start")
            )
            row["end"] = following["start"]


def _check_order(rows: list[dict], code: str) -> None:
    if not rows or len(rows) > MAX_SENTENCES:
        raise IntensiveError(code)
    previous_end = 0.0
    for row in rows:
        if row["start"] < previous_end - OVERLAP_TOLERANCE:
            raise IntensiveError(code)
        if row["end"] - row["start"] > MAX_SENTENCE_SECONDS:
            raise IntensiveError(code)
        previous_end = max(previous_end, row["end"])


def fit_final_legacy_row(rows: list[dict], duration: float, adjustments: list) -> None:
    """Legacy rows were hand-timed: only the *final* row may run past the audio end.

    It is clipped to the measured duration, or dropped when under
    ``MIN_CLIPPED_SECONDS`` of it would remain. Both are recorded; an earlier row
    beyond the audio still fails as a version mismatch.
    """
    if len(rows) < 2 or rows[-1]["end"] <= duration + END_TOLERANCE:
        return
    last, index = rows[-1], len(rows) - 1
    if duration - last["start"] >= MIN_CLIPPED_SECONDS:
        adjustments.append(_adjustment(index, "end", last["end"], duration, "after_audio_end"))
        last["end"] = duration
    else:
        adjustments.append(_adjustment(index, "row", last["text"], None, "after_audio_end"))
        rows.pop()


def check_timeline_against_audio(rows: list[dict], duration: float) -> None:
    if not rows or rows[-1]["end"] > duration + END_TOLERANCE:
        raise IntensiveError("timeline_exceeds_audio")
    if any(row["start"] >= duration for row in rows):
        raise IntensiveError("timeline_exceeds_audio")


def transcript_sha256(rows: list[dict]) -> str:
    encoded = json.dumps([row["text"] for row in rows], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _content_text(part: dict) -> str:
    return _squash(" ".join(str(row.get("en_text") or "") for row in part.get("content") or []))


# ------------------------------------------------------------------------ documents


def canonical_bytes(payload: dict) -> bytes:
    return (
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _target_record(target: dict) -> dict:
    keys = ("target_id", "target_kind", "target_sha256", "source_id", "source_part_id")
    record = {key: target.get(key) for key in keys}
    record["source_content_sha256"] = target.get("source_content_sha256")
    record["subject"] = "listening"
    return record


def choose_timeline(
    target: dict, part: dict, audio_sha256: str, exam=None, official_audio=None, adjustments=None
):
    """Return (rows, timing_source); never mixes a timeline with another audio track."""
    adjustments = [] if adjustments is None else adjustments
    digest_ok = False
    if exam is not None:
        from services.exam_sprint import content_digest

        digest_ok = content_digest(exam) == target["source_content_sha256"]
    if target["target_kind"] == "ninefen":
        if exam is None:
            raise IntensiveError("source_exam_missing")
        if not digest_ok:
            raise IntensiveError("source_version_mismatch")
        rows = official_sentences(exam, target["source_part_id"], adjustments)
        if _compact(" ".join(r["text"] for r in rows)) != _compact(_content_text(part)):
            raise IntensiveError("transcript_mismatch")
        return rows, "official_sentences"
    if digest_ok and official_audio == audio_sha256:
        rows = official_sentences(exam, target["source_part_id"], adjustments)
        return rows, "official_sentences"
    return legacy_sentences(part, adjustments), "legacy_part_content"


def build_document(target: dict, part: dict, audio: dict, *, exam=None, official_audio=None):
    """Pure builder: ``audio`` is ``{path, sha256, byte_count, duration_seconds}``."""
    adjustments = []
    rows, source = choose_timeline(target, part, audio["sha256"], exam, official_audio, adjustments)
    if source == "legacy_part_content":
        fit_final_legacy_row(rows, audio["duration_seconds"], adjustments)
    check_timeline_against_audio(rows, audio["duration_seconds"])
    lengths = [row["end"] - row["start"] for row in rows]
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": DOCUMENT_KIND,
        "builder_version": BUILDER_VERSION,
        "target": _target_record(target),
        "audio": {key: audio[key] for key in ("path", "sha256", "byte_count", "duration_seconds")},
        "timing": {"source": source, "unit": "seconds"},
        "transcript_sha256": transcript_sha256(rows),
        "sentences": [
            {"index": i, "text": r["text"], "cn": r["cn"], "start": r["start"], "end": r["end"]}
            for i, r in enumerate(rows)
        ],
        "adjustments": adjustments,
        "stats": {
            "sentence_count": len(rows),
            "chinese_count": sum(1 for r in rows if r["cn"]),
            "max_sentence_seconds": round(max(lengths), 3),
            "long_sentences": sum(1 for v in lengths if v > LONG_SENTENCE_SECONDS),
            "adjusted_windows": len(adjustments),
        },
    }


def validate_document(doc: dict) -> None:
    """Structural check used before serving or activating a stored document."""
    try:
        if (
            doc.get("schema_version") != SCHEMA_VERSION
            or doc.get("kind") != DOCUMENT_KIND
            or doc["timing"] != {"source": doc["timing"]["source"], "unit": "seconds"}
            or doc["timing"]["source"] not in ("official_sentences", "legacy_part_content")
            or not TARGET_ID.fullmatch(doc["target"]["target_id"])
            or not SHA256.fullmatch(doc["target"]["target_sha256"])
            or not SHA256.fullmatch(doc["audio"]["sha256"])
        ):
            raise ValueError("header")
        rows = []
        for index, row in enumerate(doc["sentences"]):
            start, end = _number(row["start"]), _number(row["end"])
            if row["index"] != index or not isinstance(row["text"], str) or not row["text"]:
                raise ValueError("row")
            if row["cn"] is not None and not isinstance(row["cn"], str):
                raise ValueError("row")
            if not 0 <= start < end:
                raise ValueError("row")
            rows.append({"text": row["text"], "start": start, "end": end})
        _check_order(rows, "target_invalid")
        check_timeline_against_audio(rows, _number(doc["audio"]["duration_seconds"]))
        if transcript_sha256(rows) != doc["transcript_sha256"]:
            raise ValueError("transcript")
    except IntensiveError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise IntensiveError("target_invalid") from exc


def intensive_directory(state_dir: Path) -> Path:
    return Path(state_dir) / "intensive"


def save_document(state_dir: Path, doc: dict) -> str:
    from services.exam_sprint_store import SprintStoreError, _immutable_bytes

    validate_document(doc)
    raw = canonical_bytes(doc)
    digest = hashlib.sha256(raw).hexdigest()
    folder = intensive_directory(state_dir) / "listening"
    if folder.is_symlink() or folder.parent.is_symlink():
        raise IntensiveError("document_conflict")
    try:
        _immutable_bytes(folder / f"{digest}.json", raw)
    except SprintStoreError as exc:
        raise IntensiveError("document_conflict") from exc
    return digest


@lru_cache(maxsize=1024)
def _cached_document(path: str, size: int, modified_ns: int, inode: int, digest: str) -> dict:
    with open(path, "rb") as handle:
        raw = handle.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise IntensiveError("target_invalid")
    doc = json.loads(raw)
    validate_document(doc)
    return doc


def load_document(state_dir: Path, digest: str) -> dict:
    """Return a verified immutable document; callers must treat it as read-only."""
    if not isinstance(digest, str) or not SHA256.fullmatch(digest):
        raise IntensiveError("target_invalid")
    folder = intensive_directory(state_dir) / "listening"
    path = folder / f"{digest}.json"
    if any(p.is_symlink() for p in (folder.parent, folder, path)) or not path.is_file():
        raise IntensiveError("target_missing")
    info = path.stat()
    try:
        return _cached_document(str(path), info.st_size, info.st_mtime_ns, info.st_ino, digest)
    except (OSError, ValueError, TypeError) as exc:
        raise IntensiveError(getattr(exc, "code", "target_invalid")) from exc


# ------------------------------------------------------------------------- bindings


def resolve_target(root: Path, legacy_root: Path, target: dict) -> dict:
    """Read the exact practice JSON and audio file a student would be served."""
    from services.exam_sprint_store import resolve_listening_part_path

    target_id = target.get("target_id")
    if not isinstance(target_id, str) or not TARGET_ID.fullmatch(target_id):
        raise IntensiveError("target_invalid")
    path = resolve_listening_part_path(root, legacy_root, target_id)
    if path is None or path.is_symlink() or not path.is_file():
        raise IntensiveError("target_missing")
    raw = path.read_bytes()
    part = json.loads(raw)
    if not isinstance(part, dict) or part.get("id") != target_id:
        raise IntensiveError("target_invalid")
    local = (part.get("audio") or {}).get("local_path")
    return {"part": part, "sha256": hashlib.sha256(raw).hexdigest(), "audio_path": local}


def audio_file(root: Path, legacy_root: Path, local_path) -> Path:
    from services.exam_sprint import state_directory

    if not isinstance(local_path, str) or not local_path:
        raise IntensiveError("audio_missing")
    match = SPRINT_AUDIO.fullmatch(local_path)
    if match:
        return state_directory(root) / "assets" / f"{match.group(1)}.mp3"
    relative = Path(local_path)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() != ".mp3":
        raise IntensiveError("audio_invalid")
    return Path(legacy_root) / relative


def bound_document(root, legacy_root, state_dir, target_id, entry, *, part_bytes=None) -> dict:
    """Load a manifest entry only if question, audio and transcript versions still match."""
    if not isinstance(entry, dict):
        raise IntensiveError("target_missing")
    doc = load_document(state_dir, entry.get("document_sha256"))
    if doc["target"]["target_id"] != target_id:
        raise IntensiveError("target_invalid")
    if part_bytes is None:
        resolved = resolve_target(Path(root), Path(legacy_root), {"target_id": target_id})
        part_sha, local = resolved["sha256"], resolved["audio_path"]
    else:
        part_sha = hashlib.sha256(part_bytes).hexdigest()
        local = (json.loads(part_bytes).get("audio") or {}).get("local_path")
    if part_sha != doc["target"]["target_sha256"] or entry.get("target_sha256") != part_sha:
        raise IntensiveError("target_invalid")
    if local != doc["audio"]["path"]:
        raise IntensiveError("audio_invalid")
    path = audio_file(Path(root), Path(legacy_root), local)
    if path.stat().st_size != doc["audio"]["byte_count"]:
        raise IntensiveError("audio_invalid")
    if file_sha256(path) != doc["audio"]["sha256"] or entry.get("audio_sha256") != file_sha256(
        path
    ):
        raise IntensiveError("audio_invalid")
    if entry.get("transcript_sha256") != doc["transcript_sha256"]:
        raise IntensiveError("target_invalid")
    return doc


def manifest_entry(digest: str, doc: dict) -> dict:
    return {
        "document_sha256": digest,
        "target_sha256": doc["target"]["target_sha256"],
        "audio_sha256": doc["audio"]["sha256"],
        "audio_path": doc["audio"]["path"],
        "transcript_sha256": doc["transcript_sha256"],
        "sentence_count": doc["stats"]["sentence_count"],
        "timing_source": doc["timing"]["source"],
        "builder_version": doc["builder_version"],
    }


def read_manifest(path: Path) -> dict | None:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
            return None
        payload = json.loads(path.read_bytes())
        validate_manifest(payload)
        return payload
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def validate_manifest(payload: dict) -> None:
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != SCHEMA_VERSION
        or payload.get("kind") != MANIFEST_KIND
        or not isinstance(payload.get("items"), dict)
    ):
        raise ValueError("Invalid intensive manifest")
    for target_id, entry in payload["items"].items():
        if (
            not isinstance(target_id, str)
            or not TARGET_ID.fullmatch(target_id)
            or not isinstance(entry, dict)
            or any(
                not isinstance(entry.get(key), str) or not SHA256.fullmatch(entry[key])
                for key in ("document_sha256", "target_sha256", "audio_sha256", "transcript_sha256")
            )
        ):
            raise ValueError("Invalid intensive manifest entry")


def atomic_json(path: Path, payload: dict, *, raw: bytes | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = raw if raw is not None else canonical_bytes(payload)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()
