"""What shows that a recording is whole. Its sound alone cannot: each half of an MP3 plays well.

Two notes were made while it was whole. The transcript tells when its last sentence ends, and most
encoders write at the start of the file how many frames follow. The check of the originals
(scripts/check_listening_recordings.py) and the exams go by the same rules.
"""

import math
from typing import NamedTuple

from services.exam_sprint_intensive import _frame_header, _skip_id3

SLACK = 1.0  # seconds: the last sentence of a transcript may end a little after the sound
PADDING = 3000  # samples: an encoder adds and counts them at the ends, a decoder leaves them out
# Of data/listening_recordings.json. The first lists took any time in a transcript for that of its
# last sentence. An exam does not go by them until the script has looked at them again.
LIST_VERSION = 2


class Transcript(NamedTuple):
    """What a transcript tells about the length of its recording."""

    until: float = 0  # seconds: somebody speaks as late as this
    whole: bool = False  # this is the end of its last sentence, not only of an earlier one


NOTHING = Transcript()


def transcript(rows, start="start_time", end="end_time", unit=1000):
    """From the sentences in their order. The import writes 0 and 0 for one without times."""
    times = [(_time(row, start, unit), _time(row, end, unit)) for row in rows]
    until = max((end for _start, end in times), default=0)
    began, ended = times[-1] if times else (0, 0)
    return Transcript(until, began < ended and until - ended <= SLACK)


def _time(row, key, unit):
    value = row.get(key) if isinstance(row, dict) else None
    known = type(value) in (int, float) and math.isfinite(value) and value > 0
    return value / unit if known else 0


def together(told):
    """Of a recording which has several transcripts: each of them has to be right."""
    return Transcript(max(one.until for one in told), all(one.whole for one in told))


def counted(raw):
    """The least which the frame count in the header of an MP3 stands for, in seconds, or None."""
    at = _skip_id3(raw)
    header = _frame_header(raw, at)
    if not header:
        return None
    _length, samples, rate = header
    mark = max(raw.find(b"Xing", at, at + 64), raw.find(b"Info", at, at + 64))
    if mark < 0 or len(raw) < mark + 12 or not raw[mark + 7] & 1:
        return None
    return (int.from_bytes(raw[mark + 8 : mark + 12], "big") * samples - PADDING) / rate


def against(seconds, count, spoken, lost=0.0):
    """Why this may be no whole recording, for a teacher. None when a note shows that it is one."""
    if lost > SLACK:
        return f"中间有 {lost:.1f} 秒不能播放"
    if count and seconds < count:
        return f"只有 {seconds:.1f} 秒，文件头记录的是 {count:.1f} 秒"
    if seconds < spoken.until - SLACK:
        return f"只有 {seconds:.1f} 秒，原文说到 {spoken.until:.1f} 秒"
    return None if spoken.whole or count else "没有最后一句的时间，文件头也没有帧数"
