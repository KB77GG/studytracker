"""Whether a listening recording is whole.

The file alone cannot show that its end is missing: a cut MP3 decodes without an error, and its
header may give no length or a wrong one. scripts/check_listening_recordings.py checks the
originals and lists their digests and measured lengths. A recording is whole when it is one of
these, byte for byte.

Weekly parts are new every week and not on the list. Their name is the digest of what was
downloaded, which tells that the file has not changed since, not that the download was complete.
So the transcript which came with the part, with a time for its last sentence, or the count of the
encoder has to agree with it, too.

Any other recording waits for a check, and nothing is guessed from it. Only desktop exams and
replacements ask for this. An exam in the browser starts as it always did.
"""

import json
import wave
from functools import lru_cache
from pathlib import Path

from flask import current_app

from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services import recording_proof as proof
from services.exam_sprint import _asset_digest, state_directory
from services.exam_sprint_intensive import mp3_measure

LIST = "data/listening_recordings.json"
UNCHECKED = "待核，没有核验过的原件可以比对，不能确定是否完整"
CHANGED = "和核验过的原件不一致"
HEAD = 256 * 1024  # bytes, in which an MP3 has its tags and the first frame


class Unproven(ValueError):
    """The end of a sentence about the recording, for a teacher."""


@lru_cache(maxsize=4)
def _read(path, modified):
    """{name below static/: {digest: (seconds, bytes)}}"""
    content = json.loads(Path(path).read_text(encoding="utf-8"))
    if content["schema_version"] != proof.LIST_VERSION:
        raise ValueError("made by other rules")
    return {
        name: {row["sha256"]: (float(row["seconds"]), int(row["bytes"])) for row in rows}
        for name, rows in content["recordings"].items()
    }


def _checked():
    path = Path(current_app.static_folder).parent / LIST
    try:
        return _read(str(path), path.stat().st_mtime_ns)
    except (AttributeError, LookupError, OSError, TypeError, ValueError):
        return {}


def _imported(path):
    """The weekly parts, each named after its content at the time of the import."""
    return path.parent == state_directory(current_app.root_path) / "assets"


def _name(path):
    for folder in (current_app.static_folder, state_directory(current_app.root_path)):
        if path.is_relative_to(folder):
            return path.relative_to(folder).as_posix()
    return ""


@lru_cache(maxsize=256)
def _measured(path, size, modified):
    """(how long the sound lasts which is in the file, what is missing inside, what was counted)"""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as sound:
            return sound.getnframes() / sound.getframerate(), 0, None
    raw = path.read_bytes()
    return *mp3_measure(raw), proof.counted(raw)


def spoken(part):
    """What the transcript of a part tells. Weekly ones have one."""
    rows = part.get("transcript")
    return proof.transcript(rows if isinstance(rows, list) else [])


def seconds(path, told=proof.NOTHING, running=False):
    """How long the recording lasts, or Unproven. OSError and ValueError for an unusable file.

    ``told`` is what its transcript tells. What already runs goes on with the file which is there.
    """
    stat = path.stat()
    digest = _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino)
    known, imported = _checked().get(_name(path), {}), _imported(path)
    if digest in known:
        return known[digest][0]
    if not running and (known or imported and path.stem != digest):
        raise Unproven(CHANGED)
    if not (running or imported):
        raise Unproven(UNCHECKED)
    length, lost, counted = _measured(path, stat.st_size, stat.st_mtime_ns)
    if not running and (reason := proof.against(length, counted, told, lost)):
        raise Unproven("待核，" + reason)
    return length


def flaw(found):
    """Why these papers cannot be sat as far as files go, or None: all there, every part whole."""
    for section, paper in found.items():
        if reason := media.lost_image(section, paper):
            return reason
    parts = found["listening"].get("sections") or [{}] if "listening" in found else []
    for number, part in enumerate(parts, 1):
        reason, (_here, path) = "缺失", media.sound(part)
        try:
            if path and seconds(path, spoken(part)):
                continue
        except Unproven as error:
            reason = str(error)
        except (EOFError, OSError, ValueError, wave.Error):
            reason = "不能播放"
        return f"听力第 {number} 部分的录音{reason}"
    return None if all(media.fingerprint(found).values()) else "有文件缺失"


def obstacle(exam, library):
    """What keeps a sitting from starting with the present papers of this exam, or None."""
    try:
        return flaw(papers.current(exam, library))
    except papers.Unavailable as error:
        return error.reason or "试卷暂时读不到"


def unchecked(paper):
    """Whether this listening paper waits for a check, seen from names, sizes and notes alone.

    For a list of many papers. ``flaw`` reads the files and decides.
    """
    known = _checked()
    for part in paper.get("sections") or []:
        _here, path = media.sound(part)
        if not path:
            return True
        sizes = {size for _seconds, size in known.get(_name(path), {}).values()}
        noted = _imported(path) and (spoken(part).whole or _counted(path))
        if not noted and path.stat().st_size not in sizes:
            return True
    return False


def _counted(path):
    with path.open("rb") as file:
        return proof.counted(file.read(HEAD))
