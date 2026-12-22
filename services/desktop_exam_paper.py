"""A narrow, presentation-only projection of assigned IELTS papers."""

import hashlib
import json
import math
import re
import subprocess
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from flask import current_app

from practice_tables import normalize_practice_table
from services.exam_sprint import _asset_digest, state_directory
from services.exam_sprint_store import _immutable_bytes
from services.ielts_exam_payload import build_simulation_payload
from services.ielts_practice_scoring import _reading_shared_expected
from services.practice_library_offline import load_offline_test_ids

PATTERNS = {
    "listening": re.compile(
        r"(?:ielts[1-9][0-9]?_test[1-4]|jfdr[1-9][0-9]?_test[1-9][0-9]?|sprint_listening_[a-f0-9]{24})"
    ),
    "reading": re.compile(
        r"(?:ielts[1-9][0-9]?_test[1-4]_reading|reading_jijing_[1-9][0-9]*_test_[1-9][0-9]*|sprint_reading_[a-f0-9]{24})"
    ),
}


class Unavailable(ValueError):
    pass


def supported(exam):
    return (
        exam
        and exam.is_active
        and not exam.writing_test_id
        and all(
            PATTERNS[k].fullmatch(getattr(exam, k + "_test_id") or "")
            and getattr(exam, k + "_minutes") > 0
            for k in PATTERNS
        )
    )


def _file(value, audio=False):
    if not isinstance(value, str):
        raise Unavailable
    if value.startswith("/practice/sprint/assets/"):
        suffix = r"mp3" if audio else r"png|jpg|jpeg|webp|gif"
        match = re.fullmatch(r"/practice/sprint/assets/([a-f0-9]{64})\.(?:" + suffix + ")", value)
        if not match:
            raise Unavailable
        path = state_directory(current_app.root_path) / "assets" / Path(value).name
        if path.resolve() != path or not path.is_file():
            raise Unavailable
        stat = path.stat()
        if _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino) != match[1]:
            raise Unavailable
        return path
    if audio and "/" not in value:
        value = "listening/" + value
    value = value.removeprefix("/static/")
    ext = r"mp3|wav|m4a|ogg" if audio else r"jpg|jpeg|png|webp|gif"
    if not re.fullmatch(
        r"(?:listening|listening_tests|reading_tests|reading_jijing|listening_jijing)/(?:[\w.-]+/)*[\w.-]+\.(?:"
        + ext
        + ")",
        value,
        re.I,
    ):
        raise Unavailable
    path = Path(current_app.static_folder) / value
    if path.resolve() != path or not path.is_file() or not path.stat().st_size:
        raise Unavailable
    return path


@lru_cache(maxsize=128)
def _duration(path, size, modified):
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            if frames * wav.getnchannels() * wav.getsampwidth() > size:
                raise Unavailable
            duration = frames / wav.getframerate()
    else:
        # Local media only. Restrict the demuxer as well as the protocol.
        fmt = {".mp3": "mp3", ".ogg": "ogg", ".m4a": "mov"}[path.suffix.lower()]
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-f",
                fmt,
                "-show_entries",
                "format=duration:stream=codec_type",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=4,
        )
        info = json.loads(probe.stdout)
        if not any(s.get("codec_type") == "audio" for s in info["streams"]):
            raise Unavailable
        duration = float(info["format"]["duration"])
    if not math.isfinite(duration) or not 0 < duration <= 7200:
        raise Unavailable
    return duration


def _fields(data, keys):
    return {key: data[key] for key in keys.split() if isinstance(data.get(key), (str, int, float))}


def _options(items):
    return [_fields(option, "key title text content") for option in items or []]


def _group(group, images, shared, find):
    row = _fields(group, "type title desc question_title collect response_layout max_selections")
    image = group.get("img_local") or group.get("img_url")
    if image and not re.fullmatch(r"https?://[\w.-]+\.aliyuncs\.com/?", image):
        images.append(find(image))
        row["image"] = len(images)
    if group.get("table"):
        layout = normalize_practice_table(group["table"])["render"]
        row["rows"] = [
            [_fields(cell, "rowspan colspan is_header text") for cell in cells]
            for cells in layout["rows"]
        ]
    bank = group.get("collect_option") or {}
    row["bank"] = _options(bank.get("list"))
    row["bankTitle"] = _fields(bank, "title").get("title")
    row["questions"] = []
    for q in group["questions"]:
        item = _fields(q, "id number title response_kind max_selections")
        item["id"] = str(item.get("id") or item["number"])
        if not re.fullmatch(r"[\w.-]{1,128}", item["id"]) or item["id"] in {
            "__proto__",
            "constructor",
            "prototype",
        }:
            raise Unavailable
        item["options"] = _options(q.get("options"))
        if shared:
            item["response_kind"] = "group_select" if row["bank"] else "multiple_choice_single"
        row["questions"].append(item)
    if not row["questions"]:
        raise Unavailable
    return row


@dataclass
class Paper:
    raw: dict
    units: list
    keys: set
    clips: list
    durations: list
    images: list
    version: str


def _canonical(raw):
    return json.dumps(raw, sort_keys=True).encode()


def _copy(version):
    return state_directory(current_app.root_path) / "started" / f"{version}.json"


def keep(paper):
    """Store the revision a sitting starts with. Later edits are for later sittings."""
    _immutable_bytes(_copy(paper.version), _canonical(paper.raw))


def _kept(version):
    try:
        data = _copy(version).read_bytes()
    except FileNotFoundError:
        return None
    if hashlib.sha256(data).hexdigest() != version:
        raise Unavailable
    return json.loads(data)


def load(exam, section, *, media=True, version=None):
    """The current paper, or exactly the given revision."""
    try:
        return _load(exam, section, media, version)
    except (
        AttributeError,
        LookupError,
        TypeError,
        ValueError,
        OSError,
        EOFError,
        wave.Error,
        subprocess.SubprocessError,
    ) as exc:
        raise Unavailable from exc


def _load(exam, section, media, version):
    ref = getattr(exam, section + "_test_id")
    raw = version and _kept(version)
    kept = bool(raw)
    if not kept:
        if ref.startswith("reading_jijing_") and ref in load_offline_test_ids(
            Path(current_app.static_folder) / "reading_jijing"
        ):
            raise Unavailable
        raw = current_app.extensions["practice_loaders"][section](ref)[0]
    listening = section == "listening"
    container = "sections" if listening else "passages"
    if (
        not raw
        or raw.get("id") != ref
        or len(raw[container]) != (4 if listening else 3)
        or raw.get("subject", section) != section
    ):
        raise Unavailable

    def find(image):
        try:
            return _file(image)
        except Unavailable:
            if not kept:
                raise
            return None  # an image removed since the start must not hold back the answers

    safe = build_simulation_payload(raw, section)
    clips, images, units, keys, durations = [], [], [], [], []
    for index, unit in enumerate(safe[container], 1):
        source = raw[container][index - 1]
        if (
            str(unit.get("section" if listening else "passage", index)) != str(index)
            or not unit["groups"]
        ):
            raise Unavailable
        item = _fields(unit, "title question_name")
        if listening and media:
            path = _file(unit["audio"], True)
            stat = path.stat()
            durations.append(_duration(path, stat.st_size, stat.st_mtime_ns))
            clips.append(path)
        elif not listening:
            content = unit["content"]
            item.update(_fields(content, "title"))
            item["figures"] = []
            for figure in content.get("images") or []:
                images.append(find(figure["url"]))
                item["figures"].append(
                    dict(index=len(images), **_fields(figure, "after_paragraph"))
                )
            item["paragraphs"] = [_fields(p, "label text") for p in content["paragraphs"]]
            if not any(p.get("text") for p in item["paragraphs"]):
                raise Unavailable
        item["groups"] = []
        for i, group in enumerate(unit["groups"]):
            original = source["groups"][i]
            if not all(str(q.get("answer") or "").strip() for q in original["questions"]):
                raise Unavailable
            projected = _group(
                group, images, not listening and _reading_shared_expected(original), find
            )
            if (
                not listening
                and not projected["bank"]
                and re.search(
                    r"which\s+(?:paragraph|section)\s+contains",
                    " ".join(
                        str(projected.get(k, "")) for k in ("title", "desc", "question_title")
                    ),
                    re.I,
                )
            ):
                labels = dict.fromkeys(p.get("label", "").upper() for p in item["paragraphs"])
                projected["bank"] = [
                    dict(key=k, text="Paragraph " + k) for k in labels if re.fullmatch("[A-Z]", k)
                ]
                if projected["bank"]:
                    for q in projected["questions"]:
                        q["response_kind"] = "group_select"
            ids = [q["id"] for q in projected["questions"]]
            keys.extend(ids)
            if projected.get("response_layout") == "combined_multi":
                keys.append(",".join(ids))
            item["groups"].append(projected)
        units.append(item)
    if not keys or len(keys) != len(set(keys)):
        raise Unavailable
    digest = version if kept else hashlib.sha256(_canonical(raw)).hexdigest()
    if version and digest != version:
        raise Unavailable
    return Paper(raw, units, set(keys), clips, durations, images, digest)
