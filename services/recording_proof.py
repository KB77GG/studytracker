"""What shows that a recording is whole. Its sound alone cannot: each half of an MP3 plays well.

Two notes were made while it was whole. The transcript tells when its last sentence ends, and most
encoders write at the start of the file how many frames follow. The check of the originals
(scripts/check_listening_recordings.py) and the exams go by the same rules.
"""

from services.exam_sprint_intensive import _frame_header, _skip_id3

SLACK = 1.0  # seconds: the last sentence of a transcript may end a little after the sound
PADDING = 3000  # samples: an encoder adds and counts them at the ends, a decoder leaves them out


def last(ends):
    """When the last sentence ends. None or 0 for a transcript without times."""
    return max((end for end in ends if isinstance(end, int | float)), default=None)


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


def against(seconds, count, end, lost=0.0):
    """Why this may be no whole recording, for a teacher. None when a note shows that it is one."""
    if lost > SLACK:
        return f"中间有 {lost:.1f} 秒不能播放"
    if count and seconds < count:
        return f"只有 {seconds:.1f} 秒，文件头记录的是 {count:.1f} 秒"
    if end and seconds < end - SLACK:
        return f"只有 {seconds:.1f} 秒，最后一句在 {end:.1f} 秒"
    return None if end or count else "没有原文时间轴，文件头也没有帧数"
