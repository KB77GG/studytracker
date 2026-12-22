"""Whether a listening recording is whole, told by a list of recordings which were checked.

The file alone cannot show that its end is missing: a cut MP3 decodes without an error, and its
header may give no length or a wrong one. scripts/check_listening_recordings.py checks the
originals and lists their digests and measured lengths. A recording is whole when it is one of
these, byte for byte. Any other one waits for a check, and nothing is guessed from it.

Only desktop exams and replacements ask for this. An exam in the browser starts as it always did.
"""

import json
import wave
from functools import lru_cache
from pathlib import Path

from flask import current_app

from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services.exam_sprint import _asset_digest, state_directory
from services.exam_sprint_intensive import mp3_duration

LIST = "data/listening_recordings.json"
UNCHECKED = "待核，没有核验过的原件可以比对，不能确定是否完整"


class Unproven(ValueError):
    """The end of a sentence about the recording, for a teacher."""


@lru_cache(maxsize=4)
def _read(path, modified):
    """{name below static/: {digest: (seconds, bytes)}}"""
    recordings = json.loads(Path(path).read_text(encoding="utf-8"))["recordings"]
    return {
        name: {row["sha256"]: (float(row["seconds"]), int(row["bytes"])) for row in rows}
        for name, rows in recordings.items()
    }


def _checked():
    path = Path(current_app.static_folder).parent / LIST
    try:
        return _read(str(path), path.stat().st_mtime_ns)
    except (AttributeError, LookupError, OSError, TypeError, ValueError):
        return {}


def _imported(path):
    """Imported ones are named after their content once the download was complete."""
    return path.parent == state_directory(current_app.root_path) / "assets"


def _name(path):
    try:
        return path.relative_to(current_app.static_folder).as_posix()
    except ValueError:
        return ""


@lru_cache(maxsize=256)
def _measured(path, size, modified):
    """How long the sound lasts which is in the file, whatever its header says."""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as sound:
            return sound.getnframes() / sound.getframerate()
    return mp3_duration(path.read_bytes())


def seconds(path, running=False):
    """How long the recording lasts, or Unproven. OSError and ValueError for an unusable file.

    What already runs goes on with the file which is there.
    """
    stat = path.stat()
    digest = _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino)
    known = _checked().get(_name(path), {})
    if digest in known:
        return known[digest][0]
    whole = _imported(path) and path.stem == digest
    if not (whole or running):
        changed = known or _imported(path)
        raise Unproven("和核验过的原件不一致" if changed else UNCHECKED)
    return _measured(path, stat.st_size, stat.st_mtime_ns)


def flaw(found):
    """Why these papers cannot be sat as far as files go, or None: all there, every part whole."""
    for section, paper in found.items():
        if reason := media.lost_image(section, paper):
            return reason
    parts = found["listening"].get("sections") or [{}] if "listening" in found else []
    for number, part in enumerate(parts, 1):
        reason, (_here, path) = "缺失", media.sound(part)
        try:
            if path and seconds(path):
                continue
        except Unproven as error:
            reason = str(error)
        except (EOFError, OSError, ValueError, wave.Error):
            reason = "不能播放"
        return f"听力第 {number} 部分的录音{reason}"
    return None if all(media.fingerprint(found.values()).values()) else "有文件缺失"


def obstacle(exam, library):
    """What keeps a sitting from starting with the present papers of this exam, or None."""
    try:
        return flaw(papers.current(exam, library))
    except papers.Unavailable as error:
        return error.reason or "试卷暂时读不到"


def unchecked(paper):
    """Whether this listening paper waits for a check, seen from names and sizes alone.

    For a list of many papers. ``flaw`` reads the files and decides.
    """
    known = _checked()
    for part in paper.get("sections") or []:
        _here, path = media.sound(part)
        if not path:
            return True
        sizes = {size for _seconds, size in known.get(_name(path), {}).values()}
        if not _imported(path) and path.stat().st_size not in sizes:
            return True
    return False
